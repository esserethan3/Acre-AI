"""TWDB water use by county, category and SOURCE — groundwater, surface
water and reuse → data/water/water_use_sources.json.

The water_use store (build_water_use.py) holds what each category used in
each county. This holds where that water came from: the Water Use
Survey's `SumFinal_CountyReportWithReuse` report gives, per county and
year from 2000, the population served and each category's total split
into groundwater, surface water and reuse.

The report is the same Microsoft ReportViewer form the pumpage builder
drives — a Year dropdown, View Report, then the viewer's own Export →
CSV — with no login or CAPTCHA. One year per request with a pause,
cached under data/water/raw/water_use_sources/<year>.csv, resumable.

Every row carries the statewide totals again as a report footer (the
columns suffixed "1"). Those are not county values: they are read only
to reconcile, and the build records the difference between the sum of
the counties and the state's own total for each year and category.

Reuse is water used again after treatment. It is not a new supply, not a
permit and not water available to any parcel; the site line says so.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import io
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio
import build_gw_pumpage as _pump                                    # the same report viewer
import tlsextra

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "water_use_sources")
MANIFEST = os.path.join(RAW, "manifest.json")
OUT = os.path.join(ROOT, "data", "water", "water_use_sources.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
REPORT = "WU_REP/SumFinal_CountyReportWithReuse"
PAGE = "https://www.twdb.texas.gov/waterplanning/waterusesurvey/estimates/index.asp"
VERSION = "water-use-sources-1"
PAUSE_S = 2.0
# category → (total column, groundwater, surface water, reuse)
CATS = {"municipal":     ("Municipal", "Muni_GW", "Muni_SW", "Muni_RU"),
        "manufacturing": ("Manufacturing", "MFG_Gw", "MFG_SW", "MFG_RU"),
        "mining":        ("Mining", "Mining_GW", "Mining_SW", "Mining_RU"),
        "steam-electric": ("Power", "Power_GW", "Power_SW", "Power_RU"),
        "irrigation":    ("Irrigation", "Irrig_GW", "Irrig_SW", "Irrig_RU"),
        "livestock":     ("LiveStock", "Livestock_GW", "Livestock_SW", "Livestock_RU")}


def _num(v) -> int:
    v = str(v or "").replace(",", "").strip()
    try:
        return int(float(v))
    except ValueError:
        return 0


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _manifest() -> dict:
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as fh:
            return json.load(fh)
    return {"report": _pump.BASE + REPORT, "page": PAGE, "years": {}}


def _save_manifest(m: dict) -> None:
    os.makedirs(RAW, exist_ok=True)
    storeio.write_json(MANIFEST, m, indent=1, sort_keys=True)


class Viewer(_pump.Viewer):
    """The pumpage viewer pointed at the with-reuse report."""

    def __init__(self):
        self.s = tlsextra.session()          # TWDB's www3 server leaves its intermediate out (tlsextra.py); verification stays on
        self.s.headers["User-Agent"] = "acre-ai water research (python-requests)"
        w = self.s.get(_pump.BASE + REPORT, timeout=60)
        w.raise_for_status()
        v = self.s.get(_pump.BASE + _pump.VIEW, headers={"Referer": w.url}, timeout=60)
        v.raise_for_status()
        self.text = v.text
        self.years = _pump._year_options(v.text)
        self.dd = "rptViewer$ctl08$ctl03$ddValue"


def parse_csv(b: bytes) -> list[dict]:
    rows = list(csv.DictReader(io.StringIO(b.decode("utf-8-sig"))))
    need = {"Year", "CountyName", "Population", *(c[0] for c in CATS.values()), *(c[1] for c in CATS.values())}
    if rows and not need <= set(rows[0]):
        raise RuntimeError(f"unexpected columns {sorted(set(need) - set(rows[0]))}")
    return rows


REUSE_DAYS = 3   # a year fetched (or found empty) within three days is reused, so a stopped run resumes; an older one is read again


def _due(todo, offered, m: dict) -> list:
    """The years to fetch: offered by the report, and not fetched or found empty within REUSE_DAYS (round 5, step 42: a
    year was kept for good, and a year found empty was never asked for again)."""
    since = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=REUSE_DAYS)).strftime("%Y-%m-%dT%H:%MZ")
    recent = lambda e: bool(e) and (e.get("fetched") or "") >= since                       # noqa: E731
    return [y for y in todo if y in offered and not recent(m["years"].get(str(y))) and not recent((m.get("empty") or {}).get(str(y)))]


def fetch(years=None, limit=None, pause=PAUSE_S) -> dict:
    m = _manifest()
    v = Viewer()
    todo = sorted((years or v.years), reverse=True)
    missing = _due(todo, v.years, m)
    print(f"report offers {min(v.years)}–{max(v.years)}; {len(m['years'])} cached; {len(missing)} to fetch", flush=True)
    n = 0
    for y in missing:
        if limit is not None and n >= limit:
            break
        b = v.export_csv(y)
        rows = parse_csv(b)
        if not rows or {r["Year"] for r in rows} != {str(y)}:
            raise RuntimeError(f"{y}: export holds years {sorted({r.get('Year') for r in rows}, key=str)[:3]}")
        os.makedirs(RAW, exist_ok=True)
        with open(os.path.join(RAW, f"{y}.csv"), "wb") as fh:
            fh.write(b)
        m["years"][str(y)] = {"bytes": len(b), "sha256": _sha(b), "rows": len(rows), "counties": len({r["CountyName"] for r in rows}),
                              "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                              "report_stamp": (rows[0].get("RWP27DraftDataTimestamp") or "").split("\n")[0].strip()}
        _save_manifest(m)
        n += 1
        print(f"  {y}: {len(rows)} rows, {m['years'][str(y)]['counties']} counties", flush=True)
        time.sleep(pause)
    return m


def _canon() -> dict:
    if not os.path.exists(COUNTIES):
        return {}
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    return {re.sub(r"[^a-z0-9]", "", f["properties"]["name"].lower()): f["properties"]["name"] for f in feats}


def build(out_path: str = OUT) -> dict:
    m = _manifest()
    canon = _canon()
    counties: dict = {}
    recon: dict = {}
    for ys in sorted(m["years"]):
        with open(os.path.join(RAW, f"{ys}.csv"), "rb") as fh:
            b = fh.read()
        if _sha(b) != m["years"][ys]["sha256"]:
            raise RuntimeError(f"{ys}.csv does not match the manifest")
        rows = parse_csv(b)
        sums = {k: 0 for k in CATS}
        pop = 0
        for r in rows:
            name = canon.get(re.sub(r"[^a-z0-9]", "", r["CountyName"].lower())) or r["CountyName"].title()
            rec: dict = {"population": _num(r.get("Population"))}
            for cat, (tot, gw, sw, ru) in CATS.items():
                t, g, s_, u = _num(r[tot]), _num(r[gw]), _num(r[sw]), _num(r[ru])
                if t or g or s_ or u:
                    rec[cat] = [t, g, s_, u]
                sums[cat] += t
            pop += rec["population"]
            counties.setdefault(name, {})[ys] = rec
        state = {cat: _num(rows[0].get(CATS[cat][0] + "1")) for cat in CATS} if rows else {}
        recon[ys] = {"counties_summed": sums, "state_footer": state,
                     "difference": {c: sums[c] - state.get(c, 0) for c in CATS},
                     "population_summed": pop, "population_footer": _num(rows[0].get("Population1")) if rows else 0}
    years = sorted(m["years"])
    off = {y: {c: d for c, d in v["difference"].items() if d} for y, v in recon.items()}
    off = {y: d for y, d in off.items() if d}
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(),
            "source": "Texas Water Development Board — Water Use Survey, county report with reuse (SumFinal_CountyReportWithReuse)",
            "source_url": _pump.BASE + REPORT, "page": PAGE, "years": [int(y) for y in years], "counties": len(counties),
            "categories": list(CATS), "layout": "counties → year → {population, category: [total, groundwater, surface water, reuse]}",
            "unit": "acre-feet per year; population in people",
            "fetched": {y: m["years"][y]["fetched"] for y in years}, "report_stamp": {y: m["years"][y].get("report_stamp") for y in years},
            "reconciliation": {"method": "the sum of the 254 counties against the statewide totals the report repeats on every row",
                               "years_off": off or "none — every year and category reconciles exactly",
                               "population": {y: recon[y]["population_summed"] - recon[y]["population_footer"] for y in years}},
            "note": ("where each category's water came from in each county and year: groundwater, surface water and reuse, beside the category total and the population served. "
                     "Reuse is water used again after treatment — not a new supply, not a permit and not water available to any parcel. Survey responses and TWDB's estimates for "
                     "non-respondents together, refreshed as better data arrives (the report stamps its own run). Read at render time by the water_use line through wateruse.py.")}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "counties": counties}, fh, separators=(",", ":"), sort_keys=True)
    os.replace(out_path + ".tmp", out_path)
    print(f"→ {out_path}: {len(counties)} counties over {years[0] if years else '-'}–{years[-1] if years else '-'}; reconciliation {'clean' if not off else off}")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    if a.fetch:
        fetch(None, a.limit)
    if a.build:
        build()
    if not (a.fetch or a.build):
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
