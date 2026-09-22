"""A groundwater district's OWN tracking of its desired future condition —
Headwaters GCD's 'DFC and MAG Tracking Report' (one page, 2008 thru 2025),
linked from the District's Water Data page (hgcd.org/water-data, link text
'Download the DFC monitoring well tracking report here.') → data/water/dfc_district_tracking.json.

The table prints, year by year, FOUR DIFFERENT KINDS OF FIGURE and this store
keeps them apart:
  * ADOPTED / MODELLED TARGETS: the DFC figure the District applies to its
    Middle Trinity (-56.8 ft) and Lower Trinity (-58.2 ft) monitor wells,
    which the table attributes to 'Gam Task 10-005 Scenario 6' — the model
    scenario behind GMA 9's adopted Trinity condition (approximately 30 feet
    of average drawdown through 2060 from 2008 levels, throughout GMA 9).
    The District's two figures are its own, district-scale reading of that
    scenario; TWDB's summary sheet and the GMA 9 explanatory report's
    summary rows print the GMA-wide 30 feet, not these.
  * OBSERVED: the yearly average of the District's Middle Trinity and Lower
    Trinity DFC monitor wells ('drilled by HGCD') and each year's difference
    from the 2008 average ('drawdown compared to 2008'; negative = lower).
    The table labels no unit on the averages; the District's monitor-well
    history sheets (batch 16) print static levels in feet above sea level
    and the averages fall in that range, so they are stored AS PRINTED with
    that reading recorded beside them, not asserted as a fact of the table.
  * MODELLED AVAILABLE GROUNDWATER: the MAG the District applies each year
    (15,952 / 16,435 / 14,918 acre-feet across the span; the column's
    footnote names GAM Run 21-014, updated 12/8/2022, for the current figure
    and attributes the earlier ones to nothing).
  * THE DISTRICT'S OWN COMPARISON: 'Total Current Demand — Permitted plus
    Exempt' (its permitted volume plus TWDB's exempt-use estimate, from its
    Annual Groundwater Report) and 'Acre Feet left to Permit' (MAG minus
    that demand) — the District's interpretation of its position against
    the MAG, kept as its statement.

Checks recorded on the document: every row's drawdown equals its average
minus 2008's; every row's 'left to permit' equals its MAG minus its demand;
the 2025 demand equals the District's 2025 permitted volume plus TWDB's
exempt estimate as the production store carries them; the District's MAG is
set beside the sum of Kerr County's Trinity rows in TWDB's own 2021 MAG
summary (data/mag) and the difference is recorded, not explained away.

WHAT IT IS NOT: a measurement at any well, a parcel's compliance with
anything, a permit, an entitlement or a statement of water under a parcel —
a district-wide planning comparison the District itself publishes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "dfc_district_tracking.json")
UA = "AcreAI water-data builder (contact: data@acreai.example)"

HW = "Headwaters Groundwater Conservation District"
HW_PAGE = "https://www.hgcd.org/water-data"
HW_PDF = "https://www.hgcd.org/_files/ugd/dadc16_cce1db963bed4ecdbae76a7030941c74.pdf"
HW_LINK_TEXT = "Download the DFC monitoring well tracking report here."

ROW = re.compile(r"^\s*(20\d\d)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+\.\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+\.\d+)\s+(20\d\d)\s+(\d+)\s+(-\d+)\s+(-?\d+)\s*$")


def _get(url: str, tries: int = 4) -> tuple[bytes, dict]:
    if url.startswith("file://") or os.path.exists(url):
        p = url[7:] if url.startswith("file://") else url
        with open(p, "rb") as fh:
            return fh.read(), {}
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read(), {k.lower(): v for k, v in r.headers.items()}
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def pdf_text(blob: bytes) -> str:
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "doc.pdf")
        with open(p, "wb") as fh:
            fh.write(blob)
        return subprocess.run(["pdftotext", "-layout", p, "-"], check=True, capture_output=True, text=True, errors="replace").stdout


def pdf_pages(blob: bytes) -> int | None:
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "doc.pdf")
        with open(p, "wb") as fh:
            fh.write(blob)
        try:
            out = subprocess.run(["pdfinfo", p], check=True, capture_output=True, text=True, errors="replace").stdout
        except Exception:  # noqa: BLE001
            return None
    m = re.search(r"Pages:\s+(\d+)", out)
    return int(m.group(1)) if m else None


def parse_rows(text: str) -> list[dict]:
    """The year rows of the tracking table, each column as printed (the demand keeps its printed minus sign in `as_printed`)."""
    rows = []
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        y1, mt_avg, mt_dd, mt_dfc, lt_avg, lt_dd, lt_dfc, y2, mag, demand, left = m.groups()
        rows.append({"year": int(y1), "year_in_mag_block": int(y2),
                     "mt_average_as_printed": int(mt_avg), "mt_drawdown_from_2008_ft": int(mt_dd), "mt_dfc_ft": float(mt_dfc),
                     "lt_average_as_printed": int(lt_avg), "lt_drawdown_from_2008_ft": int(lt_dd), "lt_dfc_ft": float(lt_dfc),
                     "mag_af": int(mag), "demand_permitted_plus_exempt_af": -int(demand), "demand_as_printed": demand, "left_to_permit_af": int(left)})
    return rows


def parse_notes(text: str) -> dict:
    notes = {}
    m = re.search(r"\*\s*(GAM Run [0-9-]+ MAG - Updated [0-9/]+)", text)
    notes["mag_footnote"] = m.group(1) if m else None
    m = re.search(r"(Lower Trinity Levels are influenced by[^\n]*\.)", text)
    notes["lower_trinity_note"] = m.group(1).strip() if m else None
    m = re.search(r"\*\*\s*(Totals Provided from[^\n]*)", text)
    notes["demand_footnote"] = m.group(1).strip() if m else None
    m = re.search(r"(The District will evaluate annually[^\n]*\n[^\n]*)", text)
    notes["district_statement"] = re.sub(r"\s+", " ", m.group(1)).strip() if m else None
    m = re.search(r"(HGCD DESIRED FUTURE CONDITIONS TRACKING REPORT \d{4} THRU \d{4})", text)
    notes["title_as_printed"] = m.group(1).strip() if m else None
    notes["monitor_wells_caption"] = "Middle and Lower Trinity Monitor Wells Drilled by HGCD" if "Monitor Wells Drilled by HGCD" in text else None
    notes["target_basis_as_printed"] = "Gam Task 10-005 Scenario 6 DFC for MT / DFC for LT" if "10-005" in text else None
    return notes


def _load_json(rel: str) -> dict:
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as fh:
        return json.load(fh) or {}


def cross_checks(rows: list[dict]) -> dict:
    """The table against itself and against the stores already held (each a recorded difference, never a correction)."""
    checks: dict[str, object] = {}
    base = next((r for r in rows if r["year"] == 2008), None)
    if base:
        checks["mt_drawdown_minus_average_difference"] = [r["year"] for r in rows if r["mt_drawdown_from_2008_ft"] != r["mt_average_as_printed"] - base["mt_average_as_printed"]]
        checks["lt_drawdown_minus_average_difference"] = [r["year"] for r in rows if r["lt_drawdown_from_2008_ft"] != r["lt_average_as_printed"] - base["lt_average_as_printed"]]
    checks["left_to_permit_is_not_mag_minus_demand"] = [r["year"] for r in rows if r["left_to_permit_af"] != r["mag_af"] - r["demand_permitted_plus_exempt_af"]]
    checks["year_columns_disagree"] = [r["year"] for r in rows if r["year"] != r["year_in_mag_block"]]
    checks["dfc_figures_vary_across_years"] = sorted({(r["mt_dfc_ft"], r["lt_dfc_ft"]) for r in rows}) if len({(r["mt_dfc_ft"], r["lt_dfc_ft"]) for r in rows}) > 1 else []
    # the District's own production store: 2025 permitted + TWDB's exempt estimate = the table's 2025 demand
    prod = _load_json("data/water/district_production.json")
    obs = [o for o in prod.get("observations") or [] if o.get("district") == HW]
    perm = {o["year"]: o["value_af"] for o in obs if o.get("scope") == "district" and o.get("category") == "TOTAL" and o.get("measure") == "permitted_af"}
    exempt = {o["year"]: o["value_af"] for o in obs if o.get("scope") == "district" and o.get("category") == "TOTAL" and o.get("measure") == "estimated_exempt_use_af"}
    demand = {r["year"]: r["demand_permitted_plus_exempt_af"] for r in rows}
    checks["demand_vs_production_store"] = {str(y): {"table_demand_af": demand[y], "permitted_af": perm.get(y), "exempt_estimate_af": exempt.get(y),
                                                     "difference_af": (demand[y] - perm[y] - exempt[y]) if y in perm and y in exempt else None}
                                            for y in sorted(demand) if y in perm and y in exempt}
    checks["years_where_the_production_store_holds_only_the_permitted_volume"] = [y for y in sorted(demand) if y in perm and y not in exempt]
    # DERIVED, not printed: the District says its demand is its permitted volume plus TWDB's exempt estimate, so demand minus the
    # chart's permitted volume is the exempt estimate the District applied that year — recorded as a derivation, never as a figure of the table
    checks["demand_minus_chart_permitted_af_derived"] = {str(y): int(round(demand[y] - perm[y])) for y in sorted(demand) if y in perm}
    # TWDB's own 2021 MAG summary for Kerr County (data/mag): the sum of the county's Trinity rows per decade
    mag_csv = os.path.join(ROOT, "data", "mag", "mag_2021.csv")
    twdb = {}
    if os.path.exists(mag_csv):
        import csv
        with open(mag_csv, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("county") == "Kerr" and r.get("gma") == "9":
                    for dec in ("y2030", "y2040", "y2050", "y2060"):
                        if r.get(dec):
                            twdb[dec[1:]] = twdb.get(dec[1:], 0) + int(r[dec])
                    twdb.setdefault("gam_runs", set()).add(r.get("gam_run"))
                    twdb.setdefault("basins", []).append(r.get("basin"))
    if twdb:
        twdb["gam_runs"] = sorted(twdb["gam_runs"])
        latest = rows[-1]["mag_af"] if rows else None
        checks["district_mag_vs_twdb_kerr_county_trinity_rows"] = {"table_latest_mag_af": latest, "twdb_2021_summary_kerr_trinity_sum_by_decade_af": {k: v for k, v in twdb.items() if k.startswith("20")},
                                                                    "twdb_gam_runs": twdb["gam_runs"], "twdb_basins": twdb["basins"],
                                                                    "difference_2030_af": (latest - twdb["2030"]) if latest is not None and "2030" in twdb else None,
                                                                    "reading": "the District's figure is its own, from the table's footnoted 'GAM Run 21-014 MAG - Updated 12/8/2022'; TWDB's summary read here is the 2021 posting, and the county's rows are the county's, not the District's (99.9% of the District lies in Kerr County by its own boundary) — the two are recorded side by side, not reconciled"}
    return checks


def linkage() -> dict:
    """The records already held that this table sits beside, by evidenced identifiers."""
    d = _load_json("data/water/dfc_2021.json")
    trin = next((r for r in d.get("records", []) if r.get("gma") == 9 and r.get("table") == "relevant" and r.get("aquifer") == "Trinity"), None)
    gc = (_load_json("data/water/gcd_counties.json").get("districts") or {}).get("HEADWATERS GCD") or {}
    return {"gma": 9, "district": HW, "district_key_in_gcd_counties": "HEADWATERS GCD", "counties": gc.get("counties") or ["Kerr"],
            "district_share_in_kerr": (gc.get("overlap") or [{}])[0].get("share_of_district"),
            "dfc_2021_record": {"aquifer": trin.get("aquifer"), "statement": trin.get("statement"), "adopted": trin.get("adopted"), "file": trin.get("file"),
                                "parsed": trin.get("parsed")} if trin else None,
            "dfc_area_wide_key": "gma_9_trinity",
            "mag_store": "data/mag/mag_2021.csv (GMA 9, Kerr County, Trinity, GAM Run 21-014, four river-basin rows)",
            "production_store": "data/water/district_production.json (Headwaters Groundwater Conservation District: permitted_af by year, estimated_exempt_use_af 2025)",
            "levels_store": "data/water/district_water_levels.json.gz (source hgcd_monitor_wells: the Edwards and Middle Trinity history sheets and the monthly table; the DFC monitor-well averages here are the District's own yearly averages, not recomputed from those sheets)"}


def build(pdf_url: str = HW_PDF) -> dict:
    blob, headers = _get(pdf_url)
    text = pdf_text(blob)
    rows = parse_rows(text)
    if not rows:
        raise SystemExit("no year rows parsed from the tracking table")
    notes = parse_notes(text)
    years = [r["year"] for r in rows]
    if years != sorted(set(years)):
        raise SystemExit(f"years not unique and ascending: {years}")
    mt_dfc = sorted({r["mt_dfc_ft"] for r in rows})
    lt_dfc = sorted({r["lt_dfc_ft"] for r in rows})
    targets = [
        {"aquifer": "Middle Trinity", "metric": "drawdown from the 2008 baseline, the District's DFC figure for its Middle Trinity monitor wells", "units": "ft",
         "value_ft": mt_dfc[0] if len(mt_dfc) == 1 else None, "values_printed": mt_dfc, "sign": "negative = below the 2008 average",
         "baseline_year": 2008, "scope": "the District's Middle Trinity DFC monitor wells (drilled by HGCD), Headwaters GCD (Kerr County)",
         "basis_as_printed": "Gam Task 10-005 Scenario 6 DFC for MT", "kind": "modelled-scenario figure the District applies as its target",
         "horizon": "not printed on the table; GMA 9's adopted Trinity condition runs through 2060",
         "relation_to_the_adopted_condition": "GMA 9 adopted, on 2021-11-15, approximately 30 feet of average drawdown through 2060 from 2008 levels THROUGHOUT GMA 9, consistent with Scenario 6 of TWDB GAM Task 10-005; this figure is the District's own, district-scale reading of the same scenario for its Middle Trinity wells and is printed by the District, not by TWDB's summary or the explanatory report's summary rows"},
        {"aquifer": "Lower Trinity", "metric": "drawdown from the 2008 baseline, the District's DFC figure for its Lower Trinity monitor wells", "units": "ft",
         "value_ft": lt_dfc[0] if len(lt_dfc) == 1 else None, "values_printed": lt_dfc, "sign": "negative = below the 2008 average",
         "baseline_year": 2008, "scope": "the District's Lower Trinity DFC monitor wells (drilled by HGCD), Headwaters GCD (Kerr County)",
         "basis_as_printed": "Gam Task 10-005 Scenario 6 DFC for LT", "kind": "modelled-scenario figure the District applies as its target",
         "horizon": "not printed on the table; GMA 9's adopted Trinity condition runs through 2060",
         "relation_to_the_adopted_condition": "as for the Middle Trinity: the District's own district-scale reading of Scenario 6 for its Lower Trinity wells",
         "note_as_printed": notes.get("lower_trinity_note")},
    ]
    observed = [{"year": r["year"],
                 "middle_trinity": {"average_as_printed": r["mt_average_as_printed"], "drawdown_from_2008_ft": r["mt_drawdown_from_2008_ft"]},
                 "lower_trinity": {"average_as_printed": r["lt_average_as_printed"], "drawdown_from_2008_ft": r["lt_drawdown_from_2008_ft"]}} for r in rows]
    mag_blocks = []
    for r in rows:
        mag_blocks.append({"year": r["year"], "mag_af": r["mag_af"],
                           "mag_basis": (notes.get("mag_footnote") or "the column's footnote") if r["mag_af"] == rows[-1]["mag_af"] else "not stated by the table (the column's footnote names the current figure's run only)",
                           "demand_permitted_plus_exempt_af": r["demand_permitted_plus_exempt_af"], "demand_as_printed": r["demand_as_printed"],
                           "left_to_permit_af": r["left_to_permit_af"]})
    checks = cross_checks(rows)
    lm = headers.get("last-modified")
    doc = {"title_as_printed": notes.get("title_as_printed"), "pdf_title_field": "DFC and MAG Tracking Report FY 2025.xlsx", "url": pdf_url, "linked_from": HW_PAGE,
           "link_text": HW_LINK_TEXT, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(), "pages": pdf_pages(blob),
           "last_modified": lm, "retrieved": dt.date.today().isoformat(), "read_with": "pdftotext -layout"}
    district = {"district": HW, "gma": 9, "counties": ["Kerr"], "document": doc, "years": [years[0], years[-1]], "rows": len(rows),
                "targets": targets, "observed": observed, "mag_comparison": mag_blocks, "notes": notes, "checks": checks, "linkage": linkage()}
    meta = {"version": "dfc-district-tracking-1", "built": dt.date.today().isoformat(), "publisher": "the groundwater conservation districts themselves (one so far: Headwaters GCD)",
            "public_evidence": "a PDF linked from the District's own Water Data page (hgcd.org/water-data) under the text 'Download the DFC monitoring well tracking report here.'",
            "what_this_is": "a district's own year-by-year tracking of its desired future condition: the DFC figure it applies to its monitor wells, the wells' yearly averages and drawdown from the baseline, the modelled available groundwater it applies, and its own comparison of permitted-plus-exempt demand with that MAG",
            "kinds_kept_apart": ["targets (the District's DFC figures, attributed by it to a GAM model scenario)", "observed (yearly monitor-well averages and drawdown from 2008, as printed)",
                                 "mag_comparison (the MAG the District applies, its permitted-plus-exempt demand, and 'left to permit' — the District's interpretation)"],
            "units": {"drawdown": "feet, negative = below the 2008 average", "averages": "as printed, no unit labelled on the table; the District's monitor-well sheets print static levels in feet above sea level and these averages fall in that range",
                      "mag, demand, left to permit": "acre-feet a year"},
            "is_not": ["a measurement at any well", "a compliance determination for a parcel", "a permit, an entitlement or a share of the MAG for a tract",
                       "the adopted condition itself — GMA 9's adopted Trinity condition is in dfc_2021.json; these are the District's own figures beside it"],
            "retention": "district-wide figures only; no well identifier, holder or person appears on the document", "districts": 1}
    return {"meta": meta, "districts": [district]}


def write(store: dict, path: str = OUT) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--pdf", default=HW_PDF, help="the tracking report (URL, file:// or a local path)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    store = build(a.pdf)
    write(store, a.out)
    d = store["districts"][0]
    print(f"{d['district']}: {d['rows']} year rows {d['years'][0]}–{d['years'][1]}; targets {[t['value_ft'] for t in d['targets']]}; "
          f"checks {json.dumps({k: v for k, v in d['checks'].items() if isinstance(v, list)})}; sha256 {d['document']['sha256'][:12]} → {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
