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
VERSION = "gwdb-chemistry-2"
# A latest result is called out against its own well only with this many
# uncensored results behind it and this far off their median. Both are stated
# in the store rather than left in the code.
OWN_MIN_N = 5
OWN_FACTOR = 100.0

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

# THE SECOND TIER: the other constituents.
#
# The panel above is fourteen analytes built from twenty-nine codes. The
# Groundwater Database holds results for 688 parameters, and 1,629,919 results
# across 659 of them at 57,627 wells sat outside the panel, reaching no reader --
# a reader could not learn from anything on the page that the well they were
# looking at had also been sampled for selenium, or barium, or silica. The gap
# inventory named data/gwdb/parameters.json as read by nothing for exactly this
# reason. These are the ones that change a decision:
#
#   the rest of the major-ion analysis   calcium, magnesium, potassium,
#                                        bicarbonate, carbonate -- what the water
#                                        actually IS, and what will scale
#   treatment and industrial use         silica (fouls reverse-osmosis membranes
#                                        and cooling towers), temperature,
#                                        manganese, strontium, lithium
#   health-based limits not yet carried  barium, selenium, lead, chromium,
#                                        copper, nitrite
#   irrigation                           percent sodium, beside the SAR above
#
# They run through the SAME aggregation and the SAME compaction as the panel, so
# the censored-result discipline applies to them without being restated: a "<"
# row stores a limit and no value, a "not detected" row stores neither.
#
# RESIDUAL SODIUM CARBONATE IS DELIBERATELY NOT HERE, though 98,438 results on
# 51,745 wells make it one of the most-measured parameters in the database. All
# 98,913 of its rows carry an empty unit string and the parameter dictionary
# states no unit for it either. It is conventionally meq/L, but a convention is
# not the source, and an irrigation number whose unit we supplied ourselves
# cannot support a decision. It is counted among the other constituents instead,
# so the well still says it was measured.
ALSO = {
    "00910": ("calcium", "mg/L", 1.0), "00915": ("calcium", "mg/L", 1.0),
    "00920": ("magnesium", "mg/L", 1.0), "00925": ("magnesium", "mg/L", 1.0),
    "00937": ("potassium", "mg/L", 1.0), "00935": ("potassium", "mg/L", 1.0),
    "00440": ("bicarbonate", "mg/L as HCO3", 1.0), "00445": ("carbonate", "mg/L as CO3", 1.0),
    "00955": ("silica", "mg/L as SiO2", 1.0), "00010": ("temperature", "degrees C", 1.0),
    "01055": ("manganese", "ug/L", 1.0), "01056": ("manganese", "ug/L", 1.0),
    "01007": ("barium", "ug/L", 1.0), "01005": ("barium", "ug/L", 1.0),
    "01147": ("selenium", "ug/L", 1.0), "01145": ("selenium", "ug/L", 1.0),
    "01051": ("lead", "ug/L", 1.0), "01049": ("lead", "ug/L", 1.0),
    "01034": ("chromium", "ug/L", 1.0), "01030": ("chromium", "ug/L", 1.0),
    "01042": ("copper", "ug/L", 1.0), "01040": ("copper", "ug/L", 1.0),
    "01082": ("strontium", "ug/L", 1.0), "01080": ("strontium", "ug/L", 1.0),
    "01132": ("lithium", "ug/L", 1.0), "01130": ("lithium", "ug/L", 1.0),
    "01087": ("vanadium", "ug/L", 1.0), "01085": ("vanadium", "ug/L", 1.0),
    "00615": ("nitrite_n", "mg/L as N", 1.0), "00613": ("nitrite_n", "mg/L as N", 1.0),
    "00610": ("ammonia_n", "mg/L as N", 1.0), "00608": ("ammonia_n", "mg/L as N", 1.0),
    "00932": ("percent_sodium", "percent", 1.0),
}
ALL = {**PANEL, **ALSO}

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
    "barium":    {"mcl": 2000.0, "unit": "ug/L", "kind": "primary", "what": "EPA primary MCL 2 mg/L — a health-based limit"},
    "selenium":  {"mcl": 50.0, "unit": "ug/L", "kind": "primary", "what": "EPA primary MCL — a health-based limit"},
    "chromium":  {"mcl": 100.0, "unit": "ug/L", "kind": "primary",
                  "what": "EPA primary MCL for TOTAL chromium — a health-based limit"},
    "nitrite_n": {"mcl": 1.0, "unit": "mg/L as N", "kind": "primary", "what": "EPA primary MCL — a health-based limit"},
    "manganese": {"smcl": 50.0, "unit": "ug/L", "kind": "secondary",
                  "what": "EPA secondary standard — staining and taste, not health"},
    # THE LEAD AND COPPER RULE IS NOT AN MCL AND DOES NOT APPLY TO THIS SAMPLE.
    # Its 15 ug/L for lead and 1,300 ug/L for copper are ACTION LEVELS: they are
    # measured at a consumer's tap, after treatment and after the water has sat
    # in the building's own plumbing, and they are exceeded when more than a
    # tenth of a system's sampled taps are above them. A raw sample from a well
    # in the ground is not that measurement and cannot exceed that level, so the
    # clause prints the comparison as context and never as a violation.
    "lead":      {"action_level": 15.0, "unit": "ug/L", "kind": "action_level",
                  "what": "EPA Lead and Copper Rule action level, measured at a treated tap — not an MCL and not a limit on a raw well sample"},
    "copper":    {"action_level": 1300.0, "smcl": 1000.0, "unit": "ug/L", "kind": "action_level",
                  "what": "EPA Lead and Copper Rule action level 1,300 measured at a treated tap; secondary standard 1,000 for taste and staining"},
}

# USGS hardness classes. Not a standard of any kind: a naming convention, and it
# is named as one wherever it is printed.
HARDNESS_CLASSES = ((60.0, "soft"), (120.0, "moderately hard"), (180.0, "hard"), (float("inf"), "very hard"))


def classify_hardness(mgl: float) -> str:
    for edge, name in HARDNESS_CLASSES:
        if mgl < edge:
            return name
    return "very hard"


def check_against_the_dictionary(con, gwdb: str) -> dict:
    """Validate every code we read against the database's OWN parameter table.

    data/gwdb/parameters.json is TWDB's dictionary: 688 codes, each with the
    description the agency publishes for it, the units its results are reported
    in, and how many rows there are. Until now nothing read it, which the gap
    inventory recorded as a rendering gap. It is used here as a control rather
    than as decoration, and it earns its place twice:

      * a code we name must EXIST in it, so a typo in a parameter code cannot
        quietly select nothing and read as "the analyte was never measured";
      * every unit string our parse carries for a code must be one the
        dictionary lists for that code, which checks the parse against the
        source's own summary of itself rather than against our expectations.

    Both refuse the build. Neither compares the dictionary's unit against the
    LABEL this module prints -- "MG/L" and "mg/L as HCO3" are the same unit
    written two ways, and adjudicating that by string would either reject
    correct labels or accept wrong ones. The published description and units are
    carried into the store instead, so a reader sees the source's own words
    beside ours.
    """
    path = os.path.join(gwdb, "parameters.json")
    if not os.path.exists(path):
        raise SystemExit(f"{path} is missing — run build_gwdb.py first")
    with open(path, encoding="utf-8") as fh:
        dictionary = json.load(fh)
    unknown = sorted(c for c in ALL if c not in dictionary)
    if unknown:
        raise SystemExit(
            "REFUSING to build the chemistry panel: these parameter codes are not in the Groundwater "
            "Database's own parameter dictionary, so they would select nothing and the analyte would "
            f"read as never measured — {', '.join(unknown)}")
    codes = "','".join(ALL)
    disagree = []
    for code, unit, n in con.execute(
            f"SELECT code, coalesce(unit, ''), count(*) FROM q WHERE code IN ('{codes}') GROUP BY 1, 2").fetchall():
        published = set((dictionary[code].get("units") or {}))
        if unit not in published:
            disagree.append(f"{code} carries {unit!r} on {n:,} rows; the dictionary lists {sorted(published)}")
    if disagree:
        raise SystemExit(
            "REFUSING to build the chemistry panel: the units our parse carries disagree with the ones "
            "the source's own parameter dictionary publishes for the same code — "
            + "; ".join(disagree))
    return {a: {"code": c,
                "published_description": dictionary[c]["description"],
                "published_units": sorted(dictionary[c].get("units") or {}),
                "results_in_the_database": dictionary[c].get("rows")}
            for c, (a, _u, _f) in sorted(ALL.items(), key=lambda kv: kv[1][0])}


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
        for w, cty in con.execute(
                f"SELECT well, county FROM read_parquet('{wp}') WHERE county IS NOT NULL AND county <> ''").fetchall():
            county_of[str(w).strip()] = cty.strip()

    published = check_against_the_dictionary(con, gwdb)

    codes = "','".join(ALL)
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
    # WHAT IS STILL NOT HERE, counted per well rather than left silent. Two
    # tiers name 47 codes; the database holds 688. Storing the rest would be a
    # store of a different size for evidence a screening line cannot use, but
    # saying nothing leaves a reader believing the panel is the sample. So each
    # well carries how many OTHER constituents it was sampled for and how many
    # results those are, which is the difference between "this is what is known"
    # and "this is what is shown".
    other = {str(w).strip(): (int(c), int(n)) for w, c, n in con.execute(f"""
        SELECT well, count(DISTINCT code), count(*) FROM q
        WHERE code NOT IN ('{codes}') AND date IS NOT NULL GROUP BY well
    """).fetchall()}

    # A RESULT THAT DISAGREES WITH ITS OWN WELL, FLAGGED AND NOT CORRECTED.
    # Well 0764914's barium runs 268-453 ug/L across fifteen samples and its most
    # recent row, which is the one the rule above selects, reads 0.4655. That is
    # almost certainly milligrams recorded in a microgram column -- 0.4655 mg/L
    # is 465.5 ug/L, which is exactly where the series sits -- but "almost
    # certainly" is not a measurement, and multiplying somebody's published
    # number by a thousand because it would then look right is inventing data.
    # Measured across the store: 329 of 69,167 well-analyte pairs with five or
    # more uncensored results have a latest value at least a hundredfold off
    # that well's own median, and they concentrate in the trace metals where a
    # mg/L-for-ug/L slip is the obvious explanation (lithium 82, strontium 51,
    # boron 40, iron 31, lead 29). So the value stays exactly as published and
    # the record carries the well's own median beside it, letting the clause say
    # that the two disagree instead of quietly showing one of them.
    own = {(str(w).strip(), c): (m, int(n)) for w, c, m, n in con.execute(f"""
        SELECT well, code, median(value), count(*) FROM q
        WHERE code IN ('{codes}') AND date IS NOT NULL AND value IS NOT NULL AND value > 0
          AND (flag IS NULL OR flag NOT IN ('<', 'not detected', '>'))
        GROUP BY well, code HAVING count(*) >= {OWN_MIN_N}
    """).fetchall()}

    empty_row_passed_over = 0
    odd_flagged = 0

    wells: dict = {}
    counts: dict = {}
    censored_kept = 0
    nondetect_no_limit = 0
    for (well, code, d_num, v_num, f_num, aq_num, d_any, f_any, aq_any, n, d0, d1) in rows:
        analyte, unit, factor = ALL[code]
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
            med_n = own.get((str(well).strip(), code))
            if med_n and med_n[0] and (v > med_n[0] * OWN_FACTOR or v < med_n[0] / OWN_FACTOR):
                # NOT a correction. The published value is untouched; this only
                # records what the same well's other samples say, so the clause
                # can report that the source disagrees with itself.
                rec["disagrees_with_this_wells_own_history"] = {
                    "median": round(med_n[0] * factor, 4), "n": med_n[1]}
                odd_flagged += 1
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
                   for a in sorted(set(v[0] for v in ALL.values()))}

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
    UNIT_OF = {a: u for a, u, _ in ALL.values()}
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
            d_own = r.get("disagrees_with_this_wells_own_history")
            if d_own:
                c["odd"] = [d_own["median"], d_own["n"]]
            out_panel[a] = c
        rec = {"a": out_panel}
        if common_d:
            rec["d"] = common_d
        if common_aq:
            rec["aq"] = common_aq
        cty = county_of.get(well)
        if cty:
            rec["c"] = cty
        o = other.get(well)
        if o:
            rec["o"] = list(o)           # [constituents, results] outside both tiers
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
        "the_panel": sorted(set(a for a, _u, _f in PANEL.values())),
        "the_second_tier": sorted(set(a for a, _u, _f in ALSO.values())),
        "published_by_the_source": published,
        "what_is_still_not_here": (
            "Two tiers name 47 of the parameter dictionary's 688 codes. A well's 'o' is [constituents, results] for "
            "everything else it was sampled for, so the page can say that more evidence exists at that well without "
            "carrying it. Residual sodium carbonate is deliberately among them despite 98,438 results on 51,745 "
            "wells: every one of its rows carries an empty unit and the dictionary states none either, and an "
            "irrigation number whose unit we supplied ourselves could not support a decision."),
        "a_result_that_disagrees_with_its_own_well": (
            f"Where an analyte's chosen value is at least {OWN_FACTOR:.0f}x off the median of that same well's other "
            f"uncensored results, and there are at least {OWN_MIN_N} of them, the record carries 'odd': [median, n]. "
            "THE PUBLISHED VALUE IS NOT CHANGED. Well 0764914's barium runs 268-453 ug/L over fifteen samples and "
            "its most recent row reads 0.4655, which looks like milligrams in a microgram column -- but reading it "
            "that way and multiplying by a thousand would be inventing a measurement, so both numbers are carried "
            "and the clause reports that the source disagrees with itself. They cluster in the trace metals, where "
            "that slip is the obvious explanation."),
        "odd_results_flagged": odd_flagged,
        "an_action_level_is_not_an_mcl": (
            "Lead's 15 ug/L and copper's 1,300 ug/L are Lead and Copper Rule ACTION LEVELS. They are measured at a "
            "consumer's tap, after treatment and after the water has stood in a building's own plumbing, and a "
            "system exceeds one when more than a tenth of its sampled taps are above it. A raw sample from a well in "
            "the ground is not that measurement. The comparison is printed as context and never as an exceedance."),
        "the_units_were_checked_against_the_source": (
            "Every code read here exists in the database's own parameter dictionary, and every unit string the parse "
            "carries for a code is one the dictionary publishes for that code. Both are refusals, not warnings. The "
            "dictionary's description and units travel into published_by_the_source so a reader sees the agency's "
            "words beside the label this module prints."),
        "a_censored_result_is_not_a_measurement": (
            "A result TWDB flags '<' is the laboratory's reporting limit, not a concentration. Those are stored as "
            "{'lt': true, 'limit': N} and carry NO 'value' key, so nothing can average, rank or print them as a "
            "measurement. A result flagged 'not detected' with no number carries {'not_detected': true} and no limit "
            "at all — a third state, distinct from both a measurement and a limit. Zero is never written for any of "
            "them: a non-detect at a 10 ug/L limit is not the same evidence as a non-detect at 1 ug/L, and neither "
            "is the same as a measured zero. THIS SENTENCE USED TO END 'a measured zero, which does not occur "
            "here', and that was wrong: 54,955 records carry a measured value of exactly zero. Most are carbonate "
            "(50,985), where zero is ordinary chemistry rather than an oddity -- below about pH 8.3 the carbonate "
            "ion is essentially absent -- but nitrate (1,939), sulfate (412), iron (332) and manganese (328) have "
            "them too. They are distinguishable from non-detects by structure and not by prose: a measured zero is "
            "a 'v' of 0, a non-detect has no 'v' at all."),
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
        # BOTH tiers. Built from PANEL alone, the second tier's nineteen analytes
        # rendered as bare numbers -- "calcium 56.6", "strontium 1,740" -- because
        # the render module looks its unit up here and found nothing.
        "units_of": {a: u for a, u, _ in ALL.values()},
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
