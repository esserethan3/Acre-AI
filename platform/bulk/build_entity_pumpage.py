"""TWDB per-entity groundwater pumpage, 2000 onward, from the public report
SumFinal_CountyPumpage — who pumped, from which aquifer, in which county,
self-supplied or purchased, with the seller named and the well count given.

The report is served by the same Microsoft ReportViewer web form as the
county pumpage report, with a County dropdown in place of the Year one;
there is no login, CAPTCHA or bulk file. This fetcher does what the browser
does for each county — opens the report, selects the county, presses View
Report, follows the viewer's own "Export -> CSV" link — and caches each
county's CSV under data/water/raw/entity_pumpage/<County>.csv with a
manifest (bytes, sha256, rows, fetched time, the report's own
ReportExecutionTime). Resumable: counties in the manifest are skipped.

--build parses the cached counties into data/water/entity_pumpage.json.

What this store is keyed by, and what it is NOT keyed by
-------------------------------------------------------
Rows carry TWDB's own **SurveyNo**, the Water Use Survey's identifier for a
surveyed entity. A SurveyNo is not a TCEQ public water system number: the
two are different registries kept by different agencies, and no authoritative
crosswalk between them is in hand. Nothing here is attached to a PWS record,
to a water system's service area, or to a parcel. The linkage is recorded as
unresolved, and a name or a similar-looking number is not a crosswalk.

SurveyNo `0000000` is not an entity at all — the source names it
"NON-SURVEYED ESTIMATE", TWDB's own estimate for pumping it did not survey.
Those rows are kept and flagged, never counted as a surveyed entity.

Units and grain
---------------
`Pumpage` is reported in **gallons** — established here by reconciliation,
not by assumption: summing this report's entity gallons for Anderson County
in 2000 by aquifer and category and dividing by 325,851 gallons per acre-foot
reproduces the county pumpage store's acre-feet exactly in all seven
aquifer-category cells that year. `--check` runs that reconciliation
statewide.

The exported columns do NOT uniquely identify a row. In Anderson, 123 of
1,220 rows share all eight dimension values (year, SurveyNo, pumping type,
category, intake type, basin, aquifer, seller) with another row while
reporting different volumes, so the report is summarising a finer record it
does not export. Rows are therefore stored verbatim in source order, with the
county and an ordinal as the only stable address, and no invented unique key.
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
RAW = os.path.join(ROOT, "data", "water", "raw", "entity_pumpage")
MANIFEST = os.path.join(RAW, "manifest.json")
OUT = os.path.join(ROOT, "data", "water", "entity_pumpage.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
REPORT = "WU_REP/SumFinal_CountyPumpage"
PAGE = "https://www.twdb.texas.gov/waterplanning/waterusesurvey/estimates/index.asp"
VERSION = "entity-pumpage-1"
PAUSE_S = 2.0
GAL_PER_AF = 325851.0
NON_SURVEYED = "0000000"
# the two reports name the same category differently; "Power" here is the county
# report's "SteamElectricPower". Mapped for the reconciliation only — the store
# keeps the source's own spelling.
COUNTY_CATEGORY = {"power": "steam-electric"}
COLS = ("ReportingYear", "Entity", "SurveyNo", "PumpingType", "Category", "IntakeType",
        "County", "SourceBasin", "AquiferName", "SellerName", "NumberOfWells", "Pumpage")
# the dropdown also offers out-of-state and reservoir placeholders; they are not Texas counties
NOT_A_COUNTY = re.compile(r"^(COUNTY NAME|RESERVOIR)\b")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _manifest() -> dict:
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as fh:
            return json.load(fh)
    return {"report": _pump.BASE + REPORT, "page": PAGE, "counties": {}}


def _save_manifest(m: dict) -> None:
    os.makedirs(RAW, exist_ok=True)
    storeio.write_json(MANIFEST, m, indent=1, sort_keys=True)


def _county_options(text: str) -> dict[str, str]:
    """{'ANDERSON': '1', ...} from the County dropdown, placeholders dropped."""
    import html as _h
    sel = re.search(r'<select[^>]*name="(rptViewer\$ctl08\$ctl03\$ddValue)"[^>]*>(.*?)</select>', text, re.S)
    if not sel:
        raise RuntimeError("county dropdown not found on the report viewer")
    out = {}
    for v, n in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>\s*([^<]*)', sel.group(2)):
        name = _h.unescape(n).replace("\xa0", " ").strip()
        if name.startswith("<Select") or NOT_A_COUNTY.match(name):
            continue
        out[name] = v
    return out


class Viewer(_pump.Viewer):
    """The pumpage viewer pointed at the per-entity county report."""

    def __init__(self):
        self.s = tlsextra.session()          # TWDB's www3 server leaves its intermediate out (tlsextra.py); verification stays on
        self.s.headers["User-Agent"] = "acre-ai water research (python-requests)"
        w = self.s.get(_pump.BASE + REPORT, timeout=60)
        w.raise_for_status()
        v = self.s.get(_pump.BASE + _pump.VIEW, headers={"Referer": w.url}, timeout=60)
        v.raise_for_status()
        self.text = v.text
        self.counties = _county_options(v.text)
        self.years = {}
        self.dd = "rptViewer$ctl08$ctl03$ddValue"

    def export_csv(self, county: str) -> bytes:                     # noqa: D102 — the parent's contract, keyed by county
        self.years = {county: self.counties[county]}
        return super().export_csv(county)  # type: ignore[arg-type]  (the parent's key is this report's county)


def parse_csv(b: bytes) -> list[dict]:
    rows = list(csv.DictReader(io.StringIO(b.decode("utf-8-sig"))))
    if rows and not set(COLS) <= set(rows[0]):
        raise RuntimeError(f"unexpected columns {sorted(set(COLS).difference(rows[0]))}")
    return rows


def _canon() -> dict:
    """SHOUTED county name → the boundary file's spelling, empty without the file."""
    if not os.path.exists(COUNTIES):
        return {}
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    out = {}
    for f in feats:
        n = f["properties"].get("name") or f["properties"].get("NAME") or f["properties"].get("CNTY_NM")
        if n:
            out[re.sub(r"[^a-z0-9]", "", str(n).lower())] = str(n)
    return out


TRIES = 4


def refused(exc: BaseException) -> bool:
    """True where the report server refused the request: a 403 or 407, which the network rule never asks again."""
    return getattr(getattr(exc, "response", None), "status_code", None) in (403, 407)


def _viewer() -> "Viewer":
    """A fresh session on the report. A refusal ends the run where it is: asked once, never again (2026-12-13)."""
    try:
        return Viewer()
    except Exception as exc:                                        # noqa: BLE001
        if refused(exc):
            raise SystemExit(f"the report server refused the session ({str(exc)[:120]}); a refusal is not asked "
                             "again, and the run stops with what it has kept") from exc
        raise


def _export(v: "Viewer", county: str) -> tuple["Viewer", bytes]:
    """One county's CSV, retrying a flaky report server with capped backoff: four tries, the network rule's count.

    The viewer carries a viewstate that a failed postback leaves stale, so a
    retry starts a fresh session rather than reusing the broken one. Returns
    the viewer to keep using — the caller's may have been replaced.

    A REFUSAL IS NOT A FLAKY SERVER (2026-12-13). A 403 or 407 ends the run at once. Until that day it was tried
    again like any failure, four times with a new session each, and after giving up the run went on to the next
    county, so a server that refused would have been asked again at every county after, four times each.
    """
    for attempt in range(1, TRIES + 1):
        try:
            return v, v.export_csv(county)
        except Exception as exc:                                    # noqa: BLE001 — the report server fails in several ways
            if refused(exc):
                raise SystemExit(f"{county}: the report server refused the request ({str(exc)[:120]}); a refusal is "
                                 "not asked again, and the run stops with what it has kept") from exc
            if attempt == TRIES:
                raise
            wait = min(60.0, 5.0 * 2 ** (attempt - 1))
            print(f"  {county}: {type(exc).__name__} {str(exc)[:90]} — new session in {wait:.0f}s "
                  f"(attempt {attempt + 1} of {TRIES})", flush=True)
            time.sleep(wait)
            v = _viewer()
    raise RuntimeError("unreachable")


def fetch(counties=None, limit=None, pause=PAUSE_S) -> dict:
    m = _manifest()
    v = _viewer()
    want = [c for c in sorted(counties or v.counties) if c in v.counties]
    missing = [c for c in want if c not in m["counties"] and c not in (m.get("empty") or {})]
    print(f"report offers {len(v.counties)} Texas counties; {len(m['counties'])} cached; {len(missing)} to fetch", flush=True)
    n = 0
    for c in missing:
        if limit is not None and n >= limit:
            break
        try:
            v, b = _export(v, c)
        except Exception as exc:                                    # noqa: BLE001
            m.setdefault("failed", {})[c] = {"when": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                                             "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
            _save_manifest(m)
            print(f"  {c}: gave up after {TRIES} attempts — recorded, nothing stored, rerun to try again", flush=True)
            v = _viewer()
            time.sleep(pause)
            continue
        rows = parse_csv(b)
        if not rows:
            v, b = _export(v, c)                                    # once more before calling the county empty
            rows = parse_csv(b)
        if not rows:
            m.setdefault("empty", {})[c] = {"fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "bytes": len(b),
                                            "note": "the report's export held the header and no rows for this county, twice"}
            _save_manifest(m)
            print(f"  {c}: no rows at the source (recorded, not stored)", flush=True)
            time.sleep(pause)
            continue
        got = {r["County"].strip().upper() for r in rows}
        if got != {c}:
            raise RuntimeError(f"{c}: export holds counties {sorted(got)[:3]}")
        os.makedirs(RAW, exist_ok=True)
        with open(os.path.join(RAW, f"{c}.csv"), "wb") as fh:
            fh.write(b)
        m.get("failed", {}).pop(c, None)
        m["counties"][c] = {"bytes": len(b), "sha256": _sha(b), "rows": len(rows),
                            "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                            "report_executed": rows[0].get("ReportExecutionTime"),
                            "entities": len({r["SurveyNo"] for r in rows} - {NON_SURVEYED}),
                            "years": sorted({int(r["ReportingYear"]) for r in rows})[:1] + sorted({int(r["ReportingYear"]) for r in rows})[-1:]}
        _save_manifest(m)
        n += 1
        print(f"  {c}: {len(rows)} rows, {m['counties'][c]['entities']} surveyed entities, {len(b):,} bytes", flush=True)
        time.sleep(pause)
    return m


def _wells(v) -> int | None:
    v = str(v or "").replace(",", "").strip()
    return int(v) if v.isdigit() else None


def _gal(v) -> int | None:
    v = str(v or "").replace(",", "").strip()
    try:
        return int(float(v))
    except ValueError:
        return None


class _Codes:
    """Interns the report's own vocabulary, source spelling preserved."""

    def __init__(self):
        self.lists: dict[str, list] = {}
        self.index: dict[str, dict] = {}

    def code(self, field: str, value: str) -> int:
        lst = self.lists.setdefault(field, [])
        idx = self.index.setdefault(field, {})
        if value not in idx:
            idx[value] = len(lst)
            lst.append(value)
        return idx[value]


def build(out_path: str = OUT) -> dict:
    m = _manifest()
    canon = _canon()
    codes = _Codes()
    counties: dict = {}
    entities: dict = {}
    rows_n = unreadable = non_surveyed = 0
    years: set[int] = set()
    for shouted, info in sorted(m["counties"].items()):
        p = os.path.join(RAW, f"{shouted}.csv")
        with open(p, "rb") as fh:
            b = fh.read()
        if _sha(b) != info["sha256"]:
            raise RuntimeError(f"{p} does not match the manifest")
        ck = re.sub(r"[^a-z0-9]", "", shouted.lower())
        county = canon.get(ck) or shouted.title()
        out = []
        for r in parse_csv(b):
            y = int(r["ReportingYear"])
            years.add(y)
            sn = r["SurveyNo"].strip()
            gal = _gal(r["Pumpage"])
            if gal is None:
                unreadable += 1
            if sn == NON_SURVEYED:
                non_surveyed += 1
            else:
                e = entities.setdefault(sn, {"names": [], "counties": [], "years": []})
                name = r["Entity"].strip()
                if name and name not in e["names"]:
                    e["names"].append(name)
                if county not in e["counties"]:
                    e["counties"].append(county)
                if y not in e["years"]:
                    e["years"].append(y)
            out.append([y, sn,
                        codes.code("pumping_type", r["PumpingType"].strip()),
                        codes.code("category", r["Category"].strip()),
                        codes.code("intake_type", r["IntakeType"].strip()),
                        codes.code("source_basin", r["SourceBasin"].strip()),
                        codes.code("aquifer", r["AquiferName"].strip()),
                        codes.code("seller", r["SellerName"].strip()),
                        _wells(r["NumberOfWells"]), gal])
            rows_n += 1
        counties[county] = out
    for e in entities.values():
        e["names"].sort()
        e["counties"].sort()
        e["years"].sort()
    meta = {
        "version": VERSION, "built": _dt.date.today().isoformat(),
        "source": "Texas Water Development Board — Water Use Survey, per-entity county pumpage (report SumFinal_CountyPumpage)",
        "source_url": _pump.BASE + REPORT, "page": PAGE,
        "counties": len(counties), "rows": rows_n, "entities": len(entities),
        "years": sorted(years), "fetched": {c: m["counties"][c]["fetched"] for c in sorted(m["counties"])},
        "report_executed": {c: m["counties"][c].get("report_executed") for c in sorted(m["counties"])},
        "empty_counties": sorted(m.get("empty") or {}),
        "failed_counties": sorted(m.get("failed") or {}),
        "row_fields": ["year", "survey_no", "pumping_type", "category", "intake_type",
                       "source_basin", "aquifer", "seller", "wells", "gallons"],
        "coded_fields": ["pumping_type", "category", "intake_type", "source_basin", "aquifer", "seller"],
        "units": "gallons per year",
        "units_evidence": ("established by reconciliation, not assumption: this report's entity gallons, summed by county, "
                           "year, aquifer and category and divided by 325,851 gallons per acre-foot, reproduce the county "
                           "pumpage store's published acre-feet — run --check for the statewide comparison"),
        "identifier": ("SurveyNo, the Water Use Survey's own identifier for a surveyed entity. It is NOT a TCEQ public water "
                       "system number and no authoritative SurveyNo → PWS crosswalk is in hand, so nothing here is attached "
                       "to a PWS record, a service area or a parcel."),
        "pws_linkage": "resolved at render time through TWDB's own SurveyNo↔PWS pairing in "
                       "data/water/pws_connections.json (build_pws_connections.py): one-to-one pairs from "
                       "survey rows carrying both identifiers, conflicts excluded; a reporter it does not pair "
                       "is unpaired, not thereby not a public water system",
        "non_surveyed_rows": non_surveyed,
        "non_surveyed_note": ("rows carrying SurveyNo 0000000, which the source names NON-SURVEYED ESTIMATE — TWDB's own "
                              "estimate for pumping it did not survey. Kept, flagged, and never counted as a surveyed entity."),
        "unreadable_volumes": unreadable,
        "grain": ("one row as the report exports it, in source order. The exported columns do not uniquely identify a row: "
                  "rows sharing all eight dimension values while reporting different volumes occur in the source, so the "
                  "report summarises a finer record it does not export. No unique key is invented here."),
        "wells_note": ("NumberOfWells as reported. A zero is the source's own zero — on a non-surveyed estimate it is how the "
                       "estimate is recorded, not a count of wells — and a blank is stored as null, never as zero."),
        "note": ("Where an entity reported pumping groundwater in a county in a year. Pumpage is located where the water was "
                 "pumped, not where it was used or sold. It is not a permit, not a right, not what remains in the aquifer, "
                 "and never a parcel's entitlement."),
    }
    storeio.write_json(out_path, {"meta": meta, "codes": codes.lists, "entities": entities,
                                  "counties": counties}, sort_keys=True)
    print(f"→ {out_path}: {len(counties)} counties, {rows_n:,} rows, {len(entities):,} surveyed entities, "
          f"{non_surveyed:,} non-surveyed-estimate rows, {min(years) if years else '-'}–{max(years) if years else '-'}")
    return meta


def check(path: str = OUT) -> int:
    """Reconcile entity gallons against the county pumpage store's acre-feet."""
    with open(path, encoding="utf-8") as fh:
        st = json.load(fh)
    cp_path = os.path.join(ROOT, "data", "water", "gw_pumpage.json")
    if not os.path.exists(cp_path):
        print("county pumpage store not present — nothing to reconcile against")
        return 0
    with open(cp_path, encoding="utf-8") as fh:
        cp = json.load(fh)
    cats = {c.lower(): i for i, c in enumerate(cp["meta"]["categories"])}
    f = st["meta"]["row_fields"]
    iy, ipt, ica, iaq, igal = f.index("year"), f.index("pumping_type"), f.index("category"), f.index("aquifer"), f.index("gallons")
    ptype, cat, aq = st["codes"]["pumping_type"], st["codes"]["category"], st["codes"]["aquifer"]
    agree = differ = 0
    absent: dict = {}
    worst = []
    for county, rows in st["counties"].items():
        mine: dict = {}
        for r in rows:
            if cat[r[ica]].strip().lower() != "groundwater" or r[igal] is None:
                continue
            a = re.sub(r"\s+AQUIFER$", "", aq[r[iaq]].strip().upper())
            k = (a, str(r[iy]), COUNTY_CATEGORY.get(ptype[r[ipt]].strip().lower(), ptype[r[ipt]].strip().lower()))
            mine[k] = mine.get(k, 0) + r[igal]
        theirs = cp["counties"].get(county) or {}
        for (a, y, pt), gal in sorted(mine.items()):
            col = cats.get(pt)
            cell = (theirs.get(a) or {}).get(y)
            af = gal / GAL_PER_AF
            if col is None:
                absent["the county report has no such category"] = absent.get("the county report has no such category", 0) + 1
                continue
            if cell is None:
                why = ("rounds to nothing in acre-feet, and the county store drops all-zero rows"
                       if af < 0.5 else "the county store holds no row for this county, aquifer and year")
                absent[why] = absent.get(why, 0) + 1
                continue
            if abs(af - cell[col]) <= max(1.0, cell[col] * 0.001):
                agree += 1
            else:
                differ += 1
                worst.append((abs(af - cell[col]), county, a, y, pt, round(af, 1), cell[col]))
    worst.sort(reverse=True)
    print("reconciliation against data/water/gw_pumpage.json (325,851 gal = 1 acre-foot)")
    print(f"  agree within 1 acre-foot or 0.1%: {agree:,}")
    print(f"  differ:                           {differ:,}")
    print(f"  no matching county-store cell:    {sum(absent.values()):,}")
    for why, n in sorted(absent.items(), key=lambda kv: -kv[1]):
        print(f"      {n:>6,}  {why}")
    for d, c, a, y, pt, af, theirs_af in worst[:8]:
        print(f"    {c} {y} {a} {pt}: entity sum {af:,.1f} AF vs county store {theirs_af:,} AF")
    rec = {"against": "data/water/gw_pumpage.json", "gallons_per_acre_foot": GAL_PER_AF,
           "cells_compared": agree + differ, "agree": agree, "differ": differ,
           "tolerance": "the larger of 1 acre-foot and 0.1%",
           "no_matching_cell": {k: v for k, v in sorted(absent.items())},
           "differences": [{"county": c, "aquifer": a, "year": y, "category": pt,
                            "entity_sum_af": round(af, 1), "county_store_af": th}
                           for _, c, a, y, pt, af, th in worst],
           "reading": ("agreement to the acre-foot on the overwhelming majority of cells is what establishes that "
                       "Pumpage is reported in gallons. Where the two disagree they are TWDB's own two reports "
                       "disagreeing, and neither is adjusted here."),
           "checked": _dt.date.today().isoformat()}
    st["meta"]["reconciliation"] = rec
    storeio.write_json(path, st, sort_keys=True)
    print(f"  recorded in {path}")
    return differ


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fetch", action="store_true", help="cache county CSV exports from the report viewer")
    ap.add_argument("--counties", help="comma-separated county names (as the dropdown SHOUTS them)")
    ap.add_argument("--limit", type=int, help="stop after N counties this run")
    ap.add_argument("--pause", type=float, default=PAUSE_S)
    ap.add_argument("--build", action="store_true", help="parse the cached counties into the store")
    ap.add_argument("--check", action="store_true", help="reconcile the store against the county pumpage store")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args(argv)
    if a.status:
        m = _manifest()
        print(f"{len(m['counties'])} counties cached, {len(m.get('empty') or {})} empty, "
              f"{len(m.get('failed') or {})} failed, {sum(i['rows'] for i in m['counties'].values()):,} rows")
        for c, f in sorted((m.get("failed") or {}).items()):
            print(f"  failed {c}: {f['error']}")
        return 0
    if a.fetch:
        fetch([c.strip().upper() for c in a.counties.split(",")] if a.counties else None, a.limit, a.pause)
    if a.build:
        build()
    if a.check:
        return 1 if check() else 0
    if not (a.fetch or a.build or a.check):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
