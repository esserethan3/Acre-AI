#!/usr/bin/env python3
"""
growth_bulk — population growth and jobs, written onto every parcel, no API key.

    python3 platform/bulk/growth_bulk.py --county Wise [--dry-run]
    python3 platform/bulk/growth_bulk.py --all

Three free files and one polygon join, all stdlib:
  1. Census Population Estimates (PEP) county totals CSV — county population
     2020-2024 and the five-year change
  2. Census TIGERweb tract polygons for the county (one paged query)
  3. LEHD LODES 8 Texas Workplace Area Characteristics (jobs by census
     block) + the LODES crosswalk (block -> tract), summed to the tract
  4. ACS tract median household income, ONLY if CENSUS_API_KEY is set — the
     Census API now refuses keyless calls, so income is absent otherwise and
     the field says so by not existing

Written per parcel:
    parcel.tract_geoid            11-digit census tract
    parcel.county_pop_2024        PEP estimate
    parcel.county_growth_5yr_pct  2020 -> 2024 change, per cent (four years of
                                  estimates; the field name keeps the horizon
                                  the scoring model already expects)
    parcel.tract_jobs             LODES workplace jobs in the parcel's tract
    parcel.tract_jobs_per_sqmi    the same per square mile of tract
    parcel.area_income            ACS tract median household income (key only)
    parcel.growth_score           0-100: county growth (0-50) + tract job
                                  density (0-50); the same shape as
                                  census_growth_batch, now without geopandas
    parcel.county_net_migration_per_1k
                                  households the county gained on net per 1,000
                                  residents in the IRS's latest filing pair — the
                                  whole migration record (people, income, where
                                  they came from) stays in data/migration and is
                                  read by the county brief rather than copied onto
                                  twelve million parcels
    parcel.county_permits_per_1k  housing units permitted in the county in the
                                  latest Building Permits Survey year per 1,000
                                  residents (build_permits); absent where the
                                  county has no permit-issuing place in the
                                  survey — not covered, not zero

What it is not: a forecast. PEP is an estimate series that the Bureau revises;
LODES lags two to three years; and a tract is a Census convenience, not a
market. The location sub-score treats these as context, not as a claim that
this parcel will appreciate.
"""
from __future__ import annotations
import argparse, csv, glob, gzip, io, json, math, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import _in_geom                                   # noqa: E402  (kept for the fallback)
from polytree import PolyTree                                     # noqa: E402

PEP = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/counties/totals/co-est2024-alldata.csv"
TIGER = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/0/query")
LODES_WAC = "https://lehd.ces.census.gov/data/lodes/LODES8/tx/wac/tx_wac_S000_JT00_2022.csv.gz"
LODES_XWALK = "https://lehd.ces.census.gov/data/lodes/LODES8/tx/tx_xwalk.csv.gz"
ACS = "https://api.census.gov/data/2023/acs/acs5"
_CA = "/root/.ccr/ca-bundle.crt"


def _open(url: str, timeout: int = 300):
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-growth)"})
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def _cached(cad_dir: str, name: str, fetch):
    p = os.path.join(cad_dir, name)
    if os.path.exists(p):
        with open(p) as fh:
            return json.load(fh)
    v = fetch()
    with open(p, "w") as fh:
        json.dump(v, fh, separators=(",", ":"))
    return v


def pep_counties() -> dict:
    """'48161' -> {'pop2020':..., 'pop2024':..., 'growth_pct':...}"""
    with _open(PEP) as r:
        text = r.read().decode("latin-1")
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        if row.get("STATE") != "48" or row.get("SUMLEV") != "050":
            continue
        fips = "48" + row["COUNTY"].zfill(3)
        p20 = float(row.get("POPESTIMATE2020") or 0); p24 = float(row.get("POPESTIMATE2024") or 0)
        name = (row.get("CTYNAME") or "").replace(" County", "").strip()
        out[fips] = {"name": name, "pop2020": int(p20), "pop2024": int(p24),
                     "growth_pct": round((p24 - p20) / p20 * 100, 2) if p20 else None}
    return out


def tracts(fips: str) -> list:
    """[(geoid, geometry, bbox, area_sqmi)]"""
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    out, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"where": f"STATE='48' AND COUNTY='{fips[2:]}'", "outFields": "GEOID,AREALAND",
                                    "returnGeometry": "true", "outSR": "4326", "geometryPrecision": "5",
                                    "resultOffset": offset, "resultRecordCount": 1000, "f": "geojson"})
        req = urllib.request.Request(f"{TIGER}?{q}", headers={"User-Agent": "Mozilla/5.0 (acre-growth)"})
        with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        feats = d.get("features") or []
        for f in feats:
            g = f.get("geometry"); p = f.get("properties") or {}
            if not g:
                continue
            xs, ys = [], []
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            for rings in polys:
                for x, y in rings[0]:
                    xs.append(x); ys.append(y)
            area = float(p.get("AREALAND") or 0) / 2589988.11      # TIGERweb serves it as text
            out.append((p.get("GEOID"), g, (min(xs), min(ys), max(xs), max(ys)), round(area, 3)))
        if len(feats) < 1000:
            return out
        offset += 1000


def lodes_tract_jobs() -> dict:
    """tract geoid -> total jobs (LODES WAC C000 summed over blocks)."""
    with _open(LODES_XWALK) as r:
        xw = {}
        for row in csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(r.read())), encoding="utf-8")):
            xw[row["tabblk2020"]] = row["trct"]
    with _open(LODES_WAC) as r:
        jobs: dict = {}
        for row in csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(r.read())), encoding="utf-8")):
            t = xw.get(row["w_geocode"])
            if t:
                jobs[t] = jobs.get(t, 0) + int(row["C000"])
    return jobs


def acs_income(fips: str, key: str) -> dict:
    q = urllib.parse.urlencode({"get": "B19013_001E", "for": "tract:*", "in": f"state:48 county:{fips[2:]}", "key": key})
    with _open(f"{ACS}?{q}", timeout=60) as r:
        rows = json.loads(r.read().decode())
    out = {}
    for inc, st, co, tr in rows[1:]:
        v = int(inc) if inc and int(inc) > 0 else None
        out[st + co + tr] = v
    return out


PERMITS = os.path.join(ROOT, "data", "facilities", "permits.json")
MIGRATION = os.path.join(ROOT, "data", "migration", "migration.json")


def load_permits(path: str = PERMITS) -> dict:
    """{fips: county entry} from build_permits, or {} when the layer is not built."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("counties") or {}
    except (OSError, ValueError):
        return {}


def load_migration(path: str = MIGRATION) -> dict:
    """{county name: record} from build_migration, or {} when it is not built."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("counties") or {}
    except (OSError, ValueError):
        return {}


def net_migration_per_1k(entry: dict | None, pop: float | None) -> float | None:
    """Households the county gained on net per 1,000 residents in the IRS's
    latest filing pair. Households rather than people because a household is
    what buys or rents a roof; None where the county is not covered, the
    population is unknown, or one side of the flow was withheld."""
    if not entry or not pop:
        return None
    net = entry.get("net_households")
    if net is None:
        return None
    return round(net / pop * 1000.0, 2)


def permits_per_1k(entry: dict | None, pop: float | None) -> float | None:
    """Units permitted in the latest surveyed year per 1,000 residents; None
    where the county is not covered or the population is unknown."""
    if not entry or not pop:
        return None
    units = entry.get("units") or {}
    latest = max((yr for yr, v in units.items() if v is not None), default=None)
    if latest is None:
        return None
    return round(units[latest] / pop * 1000.0, 1)


def growth_score(county_growth_pct, jobs_per_sqmi) -> int:
    g = max(0.0, min(50.0, (county_growth_pct or 0.0) * 4.0))          # 12.5% over the period saturates
    j = 0.0
    if jobs_per_sqmi:
        j = max(0.0, min(50.0, 12.5 * math.log10(1 + jobs_per_sqmi)))  # 10,000 jobs/sq mi saturates
    return int(round(g + j))


def run(path: str, cad_dir: str, pep: dict, jobs: dict, key: str | None, dry: bool, permits: dict | None = None,
        migration: dict | None = None) -> dict:
    county = os.path.basename(path)[:-5]
    # FIPS from the PEP file's own county names (cad_local files use the same
    # spellings: DeWitt, La Salle, McMullen, El Paso).
    fips = next((f for f, v in pep.items() if v.get("name", "").lower() == county.lower()), None)
    if not fips:
        raise SystemExit(f"no PEP county named {county}")
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    tr = _cached(cad_dir, f".tracts_{county}.json", lambda: tracts(fips))
    tr = [(g, geom, tuple(bb), a) for g, geom, bb, a in tr]
    income = {}
    if key:
        try:
            income = acs_income(fips, key)
        except Exception:
            income = {}
    cty = pep.get(fips) or {}
    per_1k = permits_per_1k((permits or {}).get(fips), cty.get("pop2024"))
    mig_1k = net_migration_per_1k((migration or {}).get(county), cty.get("pop2024"))
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    # Every parcel's tract in one bulk tree query (polytree), not a ring walk
    # per parcel over the county's tracts.
    tree = PolyTree([{"geometry": geom, "bbox": list(bb), "properties": {"GEOID": g, "AREA": a}}
                     for g, geom, bb, a in tr])
    tract_at = tree.first_many([r["location.lon"] for r in recs], [r["location.lat"] for r in recs])
    n = joined = 0
    for rec, h in zip(recs, tract_at):
        n += 1
        hit = (h["GEOID"], h["AREA"]) if h else None
        # A county constant on every record is 400 MB of disk statewide: the
        # population stays in .pep_counties.json, the growth rate — which the
        # score and the popup actually use — is stamped.
        rec.pop("parcel.county_pop_2024", None)
        if cty.get("pop2024"):
            rec["parcel.county_growth_5yr_pct"] = cty["growth_pct"]
        if per_1k is not None:
            rec["parcel.county_permits_per_1k"] = per_1k
        else:
            rec.pop("parcel.county_permits_per_1k", None)
        # the county's whole migration record stays in data/migration and is read
        # by the county brief; only the per-capita figure a screen can filter on
        # is worth a float on every parcel
        if mig_1k is not None:
            rec["parcel.county_net_migration_per_1k"] = mig_1k
        else:
            rec.pop("parcel.county_net_migration_per_1k", None)
        if hit is None:
            for k in ("parcel.tract_geoid", "parcel.tract_jobs", "parcel.tract_jobs_per_sqmi", "parcel.area_income"):
                rec.pop(k, None)
            rec["parcel.growth_score"] = growth_score(cty.get("growth_pct"), None)
            continue
        joined += 1
        geoid, area = hit
        rec["parcel.tract_geoid"] = geoid
        j = jobs.get(geoid)
        jps = (j / area) if (j is not None and area) else None
        rec.pop("parcel.tract_jobs", None)        # density is what is read; the count is a lookup away
        if jps is not None:
            rec["parcel.tract_jobs_per_sqmi"] = round(jps, 1)
        else:
            rec.pop("parcel.tract_jobs_per_sqmi", None)
        inc = income.get(geoid)
        if inc:
            rec["parcel.area_income"] = inc
        else:
            rec.pop("parcel.area_income", None)
        rec["parcel.growth_score"] = growth_score(cty.get("growth_pct"), jps)
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    return {"parcels": n, "joined": joined, "tracts": len(tr), "county": cty, "income": bool(income),
            "permits_per_1k": per_1k, "net_migration_per_1k": mig_1k}


_OWN_FIELDS = ('parcel.area_income', 'parcel.county_growth_5yr_pct', 'parcel.county_net_migration_per_1k', 'parcel.county_permits_per_1k', 'parcel.county_pop_2024', 'parcel.growth_score', 'parcel.tract_geoid', 'parcel.tract_jobs', 'parcel.tract_jobs_per_sqmi')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.area_income', 'parcel.county_growth_5yr_pct', 'parcel.county_net_migration_per_1k', 'parcel.county_permits_per_1k', 'parcel.county_pop_2024', 'parcel.growth_score', 'parcel.tract_geoid', 'parcel.tract_jobs', 'parcel.tract_jobs_per_sqmi')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    key = os.getenv("CENSUS_API_KEY")
    pep = _cached(a.cad_dir, ".pep_counties.json", pep_counties)
    jobs = _cached(a.cad_dir, ".lodes_tract_jobs.json", lodes_tract_jobs)
    permits = load_permits()
    migration = load_migration()
    print(f"PEP: {len(pep)} counties; LODES: {len(jobs):,} tracts with jobs; ACS income: {'on' if key else 'off (no CENSUS_API_KEY)'}")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.cad_dir, pep, jobs, key, a.dry_run, permits, migration)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        c = r["county"]
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  tract-joined {r['joined']:9,d} of {r['tracts']} tracts  "
              f"county {c.get('pop2024', 0):,} ({c.get('growth_pct')}% 2020-24)  permits/1k {r['permits_per_1k']}  net migration/1k {r['net_migration_per_1k']}  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()
