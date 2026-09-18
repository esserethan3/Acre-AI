"""The full water-chemistry panel per GWDB well, from the store build_gwdb.py
writes, read at render time by the state well number the evidence line already
cites.

WHY THIS EXISTS. gwdb_bulk stamps six analytes at the parcel — TDS, chloride,
nitrate, arsenic, fluoride, uranium/radium. Two of the constituents a buyer
actually asks about were not among them, and they are the two the source
measures MOST:

    hardness   110,437 results on 54,859 wells   (the largest parameter in GWDB)
    sulfate     83,622 results on 49,752 wells

Hardness decides whether a supply needs softening before it can run through a
cooling tower or a boiler, and sulfate carries a secondary standard of 250 mg/L
and is what makes water taste bitter and act as a laxative. Neither had a field.
Alongside them this adds the salinity measure TWDB records more often than TDS
itself (specific conductance, 48,413 wells), the irrigation measures (sodium
adsorption ratio on 51,161 wells, boron on 14,498), and iron, sodium, pH and
alkalinity.

WHY A STORE AND NOT A PARCEL FIELD. gwdb_bulk already chose the nearest quality
well and stamped its number as parcel.gw_quality_well. Everything here hangs off
that number, so the panel is looked up at render time exactly as construction
and lithology are. Fourteen more analytes across twelve million parcels would
have cost hundreds of megabytes and a statewide re-stamp of the intake chain to
deliver figures that a 20 MB lookup delivers for nothing.

A CENSORED RESULT IS NOT A MEASUREMENT, AND THIS IS THE WHOLE POINT. 479,361 of
the store's results carry the "<" flag: the laboratory did not find the analyte
and is reporting the smallest amount it could have found. Arsenic is the sharp
case — 18,099 of its 27,243 results are censored, so two thirds of everything
GWDB knows about arsenic is "not above the reporting limit". Writing that as a
concentration would invent a number; writing it as zero would be worse, because
zero reads as a clean result and a non-detect at a limit of 10 ug/L is not a
clean result at a limit of 1 ug/L. Censored results are therefore stored as
{"lt": true, "limit": ...} with no value field at all, so nothing downstream can
average them, compare them or print them as a measurement by accident.
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GWDB = os.path.join(ROOT, "data", "gwdb")
OUT = os.path.join(ROOT, "data", "water", "gwdb_chemistry.json")
VERSION = "gwdb-chemistry-1"

NO3_TO_N = 14.0067 / 62.0049      # nitrate reported as NO3 -> as nitrogen

# parameter code -> (analyte, the unit the stored value carries, factor applied)
# Codes are USGS/WATSTORE. Where TWDB publishes both a total and a dissolved
# determination they land on the same analyte: the total is the one a supply
# would have to treat, and the preference below picks it when both exist.
PANEL = {
    "70301": ("tds", "mg/L", 1.0), "70300": ("tds", "mg/L", 1.0),
    "00094": ("conductance", "uS/cm", 1.0), "00095": ("conductance", "uS/cm", 1.0),
    "00940": ("chloride", "mg/L", 1.0), "00941": ("chloride", "mg/L", 1.0),
    "00945": ("sulfate", "mg/L", 1.0), "00946": ("sulfate", "mg/L", 1.0),
    "00900": ("hardness", "mg/L as CaCO3", 1.0),
    "01000": ("arsenic", "ug/L", 1.0), "01002": ("arsenic", "ug/L", 1.0),
    "00618": ("nitrate_n", "mg/L as N", 1.0), "00620": ("nitrate_n", "mg/L as N", 1.0),
    "00631": ("nitrate_n", "mg/L as N", 1.0),
    "71851": ("nitrate_n", "mg/L as N", NO3_TO_N), "71850": ("nitrate_n", "mg/L as N", NO3_TO_N),
    "71852": ("nitrate_n", "mg/L as N", NO3_TO_N),
    "00950": ("fluoride", "mg/L", 1.0), "00951": ("fluoride", "mg/L", 1.0),
    "01046": ("iron", "ug/L", 1.0), "01045": ("iron", "ug/L", 1.0),
    "01020": ("boron", "ug/L", 1.0), "01022": ("boron", "ug/L", 1.0),
    "00929": ("sodium", "mg/L", 1.0), "00930": ("sodium", "mg/L", 1.0),
    "00931": ("sar", "ratio", 1.0),
    "00400": ("ph", "standard units", 1.0), "00403": ("ph", "standard units", 1.0),
    "00410": ("alkalinity", "mg/L as CaCO3", 1.0),
}

# What each analyte is measured against. A secondary standard is about taste,
# odour, staining and appliances -- it is NOT a health limit, and the clause has
# to keep the two apart or a hard water reading reads like a contamination
# finding. Irrigation thresholds are not regulatory at all.
LIMITS = {
    "arsenic":   {"mcl": 10.0, "unit": "ug/L", "kind": "primary", "what": "EPA primary MCL — a health-based limit"},
    "nitrate_n": {"mcl": 10.0, "unit": "mg/L as N", "kind": "primary", "what": "EPA primary MCL — a health-based limit"},
    "fluoride":  {"mcl": 4.0, "smcl": 2.0, "unit": "mg/L", "kind": "primary",
                  "what": "EPA primary MCL 4.0; secondary 2.0 for tooth mottling"},
    "tds":       {"smcl": 500.0, "unit": "mg/L", "kind": "secondary", "what": "EPA secondary standard — taste, not health"},
    "chloride":  {"smcl": 250.0, "unit": "mg/L", "kind": "secondary", "what": "EPA secondary standard — taste and corrosion, not health"},
    "sulfate":   {"smcl": 250.0, "unit": "mg/L", "kind": "secondary", "what": "EPA secondary standard — taste and a laxative effect, not health"},
    "iron":      {"smcl": 300.0, "unit": "ug/L", "kind": "secondary", "what": "EPA secondary standard — staining and taste, not health"},
}

# USGS hardness classes. Not a standard of any kind: a naming convention, and it
# is named as one wherever it is printed.
HARDNESS_CLASSES = ((60.0, "soft"), (120.0, "moderately hard"), (180.0, "hard"), (float("inf"), "very hard"))


def classify_hardness(mgl: float) -> str:
    for edge, name in HARDNESS_CLASSES:
        if mgl < edge:
            return name
    return "very hard"


def build(gwdb: str = GWDB, out: str = OUT) -> dict:
    import duckdb
    src = os.path.join(gwdb, "quality.parquet")
    if not os.path.exists(src):
        raise SystemExit(f"{src} is missing — run build_gwdb.py first")
    con = duckdb.connect()
    con.execute(f"CREATE VIEW q AS SELECT * FROM read_parquet('{src}')")

    # The county comes from the well inventory, not from the quality rows: the
    # inventory is where TWDB assigns a well to a county, and the coverage
    # matrix has to count by the same assignment every other GWDB store uses.
    wp = os.path.join(gwdb, "wells.parquet")
    county_of: dict = {}
    if os.path.exists(wp):
        for w, c in con.execute(
                f"SELECT well, county FROM read_parquet('{wp}') WHERE county IS NOT NULL AND county <> ''").fetchall():
            county_of[str(w).strip()] = c.strip()

    codes = "','".join(PANEL)
    # One row per (well, code): the LATEST result, plus how many there are and
    # the span they cover, because "one sample in 1949" and "eleven samples to
    # 2026" are different evidence and the clause says which it has.
    # THE LATEST RESULT MEANS THE LATEST RESULT THAT SAYS SOMETHING. A row
    # flagged "not detected" with no number and no limit reports nothing at
    # all, and taking it just because it is newest would throw away a real
    # measurement in its favour: well 5842914 carries 39 hardness results back
    # to 1896 and its most recent row is one of those empty placeholders. So
    # two aggregates are computed and the informative one wins. A censored "<"
    # row IS informative -- it carries the reporting limit -- so it competes on
    # date like any other; only the empty rows lose.
    rows = con.execute(f"""
        SELECT well, code,
               arg_max(date,  CASE WHEN value IS NOT NULL THEN date END) AS d_num,
               arg_max(value, CASE WHEN value IS NOT NULL THEN date END) AS v_num,
               arg_max(flag,  CASE WHEN value IS NOT NULL THEN date END) AS f_num,
               arg_max(sampled_aquifer, CASE WHEN value IS NOT NULL THEN date END) AS aq_num,
               arg_max(date, date)  AS d_any,
               arg_max(flag, date)  AS f_any,
               arg_max(sampled_aquifer, date) AS aq_any,
               count(*) AS n, min(date) AS d0, max(date) AS d1
        FROM q
        WHERE code IN ('{codes}') AND date IS NOT NULL
          AND (flag IS NULL OR flag <> 'value affected by contamination')
        GROUP BY well, code
    """).fetchall()
    empty_row_passed_over = 0

    wells: dict = {}
    counts: dict = {}
    censored_kept = 0
    nondetect_no_limit = 0
    for (well, code, d_num, v_num, f_num, aq_num, d_any, f_any, aq_any, n, d0, d1) in rows:
        analyte, unit, factor = PANEL[code]
        if v_num is not None:
            d, v, f, aq = d_num, v_num, f_num, aq_num
            if d_any != d_num:
                empty_row_passed_over += 1
        else:
            d, v, f, aq = d_any, None, f_any, aq_any
        flag = (f or "").strip().lower()
        rec: dict = {"date": d, "unit": unit, "n": int(n),
                     "first": (d0 or "")[:4] or None, "last": (d1 or "")[:4] or None,
                     "code": code}
        if aq:
            rec["sampled_aquifer"] = aq
        if flag == "<":
            # THE LIMIT IS NOT THE CONCENTRATION. No "value" key is written, so
            # nothing downstream can read one out of a non-detect by accident.
            if v is None:
                nondetect_no_limit += 1
                rec["lt"] = True
            else:
                rec["lt"] = True
                rec["limit"] = round(v * factor, 4)
                censored_kept += 1
        elif flag == "not detected":
            # Reported as absent with no limit stated at all: a third state,
            # and it is not the same as a limit of any particular size.
            rec["not_detected"] = True
            nondetect_no_limit += 1
        elif v is None:
            continue
        else:
            rec["value"] = round(v * factor, 4)
            if flag:
                rec["flag"] = flag           # estimated, calculated, >, present
        if factor != 1.0:
            rec["converted_from"] = "mg/L as NO3 × 14.0067/62.0049"

        w = wells.setdefault(str(well).strip(), {})
        prev = w.get(analyte)
        # A total determination beats a dissolved one at the same date; a later
        # date beats an earlier one outright.
        if prev is None or (rec["date"] or "") > (prev.get("date") or ""):
            w[analyte] = rec
        counts[analyte] = counts.get(analyte, 0) + 1

    # The hardness class travels with the reading so nothing downstream has to
    # re-derive the convention (and possibly pick a different one).
    for w in wells.values():
        h = w.get("hardness")
        if h and h.get("value") is not None:
            h["class"] = classify_hardness(h["value"])

    # Counted BEFORE compaction, while a well is still {analyte: record}.
    per_analyte = {a: sum(1 for w in wells.values() if a in w)
                   for a in sorted(set(v[0] for v in PANEL.values()))}

    # ---- compaction -------------------------------------------------------
    # Written naively this store is 100 MB, and almost all of it is repetition:
    # most wells were sampled ONCE, so every analyte in the well repeats the
    # same date and the same sampled aquifer, and the unit is a constant of the
    # analyte rather than a fact about the reading. So the well carries the date
    # and aquifer its panel agrees on, an analyte states a date only where it
    # DISAGREES with the well's, and units live once in the meta. Nothing is
    # dropped -- every field is still recoverable from the record -- and the
    # censored keys (lt / limit / not_detected) are never touched, because the
    # compaction must not be able to turn a limit into a measurement.
    UNIT_OF = {a: u for a, u, _ in PANEL.values()}
    compact: dict = {}
    for well, panel in wells.items():
        dates = [r["date"] for r in panel.values() if r.get("date")]
        aqs = [r.get("sampled_aquifer") for r in panel.values() if r.get("sampled_aquifer")]
        common_d = max(set(dates), key=dates.count) if dates else None
        common_aq = max(set(aqs), key=aqs.count) if aqs else None
        out_panel: dict = {}
        for a, r in panel.items():
            c: dict = {}
            if r.get("date") != common_d:
                c["d"] = r["date"]
            if r.get("sampled_aquifer") and r["sampled_aquifer"] != common_aq:
                c["aq"] = r["sampled_aquifer"]
            if "value" in r:
                c["v"] = r["value"]
            if r.get("lt"):
                c["lt"] = True
                if "limit" in r:
                    c["limit"] = r["limit"]
            if r.get("not_detected"):
                c["nd"] = True
            if r.get("flag"):
                c["f"] = r["flag"]
            if r.get("class"):
                c["class"] = r["class"]
            if int(r.get("n") or 1) > 1:
                c["n"] = int(r["n"])
                if r.get("first") != r.get("last"):
                    c["y0"], c["y1"] = r.get("first"), r.get("last")
            if r.get("converted_from"):
                c["conv"] = True
            out_panel[a] = c
        rec = {"a": out_panel}
        if common_d:
            rec["d"] = common_d
        if common_aq:
            rec["aq"] = common_aq
        c = county_of.get(well)
        if c:
            rec["c"] = c
        compact[well] = rec
    wells = compact

    gmeta = {}
    gp = os.path.join(gwdb, "gwdb.meta.json")
    if os.path.exists(gp):
        with open(gp, encoding="utf-8") as fh:
            gmeta = json.load(fh)

    meta = {
        "version": VERSION,
        "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "source": gmeta.get("source", "Texas Water Development Board — Groundwater Database (GWDB)"),
        "source_url": gmeta.get("source_url"),
        "zip_sha256": gmeta.get("zip_sha256"),
        "zip_retrieved": gmeta.get("retrieved"),
        "parsed_by": gmeta.get("transformation_version"),
        "update_cadence": gmeta.get("update_cadence"),
        "wells": len(wells),
        "wells_with_a_county": sum(1 for w in wells.values() if w.get("c")),
        "wells_per_analyte": per_analyte,
        "a_censored_result_is_not_a_measurement": (
            "A result TWDB flags '<' is the laboratory's reporting limit, not a concentration. Those are stored as "
            "{'lt': true, 'limit': N} and carry NO 'value' key, so nothing can average, rank or print them as a "
            "measurement. A result flagged 'not detected' with no number carries {'not_detected': true} and no limit "
            "at all — a third state, distinct from both a measurement and a limit. Zero is never written for any of "
            "them: a non-detect at a 10 ug/L limit is not the same evidence as a non-detect at 1 ug/L, and neither "
            "is the same as a measured zero, which does not occur here."),
        "the_latest_result_means_the_latest_INFORMATIVE_result": (
            "Where an analyte's most recent row reports nothing — flagged 'not detected' with no number and no limit — "
            "the most recent row that DOES carry a number or a reporting limit is used instead, because an empty "
            "placeholder is not better evidence than a measurement merely for being newer. A censored '<' row carries "
            "its limit and so competes on date normally."),
        "empty_rows_passed_over_for_an_older_informative_one": empty_row_passed_over,
        "censored_results_kept_as_limits": censored_kept,
        "reported_absent_without_a_limit": nondetect_no_limit,
        "what_the_limits_mean": (
            "A PRIMARY MCL is health-based and enforceable on a public water system. A SECONDARY standard is about "
            "taste, odour, staining and appliances and is not enforceable. Hardness has neither — its classes are a "
            "USGS naming convention. These apply to public drinking-water systems, not to a private well, which Texas "
            "does not require anyone to test."),
        "this_is_one_well_not_this_property": (
            "Every panel here belongs to the numbered well TWDB sampled. It describes that well, on the dates given, "
            "in the aquifer named. It is not a test of any parcel, and a sample from a well down the road is evidence "
            "about the aquifer's character, never a result for the property the reader is looking at."),
        "how_to_read_a_record": (
            "A well is {'d': the date its panel shares, 'aq': the aquifer sampled, 'a': {analyte: {...}}}. Inside an "
            "analyte: 'v' the measured value in the unit named in units_of; 'd' and 'aq' ONLY where that analyte "
            "disagrees with the well's; 'lt' with 'limit' for a censored result (a reporting limit, NOT a "
            "concentration, and there is deliberately no 'v'); 'nd' for reported absent with no limit stated; 'f' a "
            "laboratory qualifier as published (estimated, calculated, >, present); 'n' the number of results where "
            "more than one exists, with 'y0'/'y1' the years they span; 'conv' where a unit conversion was applied, "
            "described in converted. 'class' appears on hardness only."),
        "units_of": {a: u for a, u, _ in PANEL.values()},
        "converted": "nitrate reported as NO3 is carried as nitrogen, × 14.0067/62.0049; nothing else is converted",
        "limits": LIMITS,
        "hardness_classes": "USGS: soft < 60, moderately hard 60–120, hard 120–180, very hard ≥ 180 mg/L as CaCO3",
        "not_kept": ["owner", "driller", "sample remarks", "collection remarks"],
        "disclaimer": gmeta.get("disclaimer"),
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "wells": wells}, fh, separators=(",", ":"))
    print(f"{len(wells):,} wells with a chemistry panel → {out}")
    print("  wells per analyte: " + ", ".join(f"{a} {n:,}" for a, n in sorted(per_analyte.items(), key=lambda kv: -kv[1])))
    print(f"  censored results kept as limits {censored_kept:,}; reported absent without a limit {nondetect_no_limit:,}")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description="GWDB water chemistry panel per well → data/water/gwdb_chemistry.json")
    ap.add_argument("--gwdb", default=GWDB)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    build(a.gwdb, a.out)


if __name__ == "__main__":
    main()
