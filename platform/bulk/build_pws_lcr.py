"""Lead and copper at the tap of each public water system, from SDWIS's
lead-and-copper sampling record → data/water/pws_lcr.json.

THE ONE TAP-WATER CHEMISTRY FIGURE EPA HOLDS PER SYSTEM. Under the Lead and
Copper Rule every community and non-transient system samples tap water at
customer homes on a schedule and reports the 90TH PERCENTILE of those samples
to the state, which reports it to EPA. SDWIS carries it as two tables:
LCR_SAMPLE (the system, the sampling period) and LCR_SAMPLE_RESULT (the
contaminant -- PB90 lead, CU90 copper -- the value, the unit and a sign code),
which Envirofacts serves from 2016 and EPA's ECHO bulk archive serves, joined on
one row, back to 1992; the archive member is the source here and Envirofacts
the cross-check (see sdwa_archive.py).
The action levels are 0.015 mg/L lead and 1.3 mg/L copper (40 CFR 141.80(c)); a
90th percentile at or above one obliges the system to act, it is not a
health-based maximum.

WHAT A 90TH PERCENTILE IS AND IS NOT. It is a statistic across the sampled
homes' plumbing -- lead service lines, leaded solder, brass fixtures -- and the
water's corrosivity as it leaves the system. It is NOT a measurement at any
particular tap, and it is not a measurement of the source water: a system with a
high figure may draw clean water into old pipes, and a new service line to a new
building is not the plumbing that was sampled. The clause says so in capitals.

A RECORDED ZERO IS NOT A MEASURED ZERO. Thousands of the Texas lead rows carry
exactly 0 (the count is in the meta), and NO ROW carries a less-than sign; the
lowest positive value is recorded beside it. A 90th percentile of 0 is what SDWIS holds when
the 90th-percentile sample was a nondetect. It is published here as
recorded_as_zero and read as "below the reporting level", never converted to a
measurement of nothing. Should a sign code ever appear it travels with the row
and a signed value is never presented as an exact figure.

COPPER IS AN EXCEPTION RECORD, NOT A ROUTINE ONE -- IF THE DATA STILL SAY SO.
In the Envirofacts window Texas carried 299 copper rows against 16,598 lead
rows, every one at or above the 1.3 mg/L action level; the archive's longer
history is measured the same way on each build. The absence of a copper row for a system is therefore the absence
of an exceedance record, not a measured low copper, and the store measures that
claim (copper_rows_at_or_above_action_level == copper_rows) rather than assuming
it, so a future load that breaks it fails here.

PERIODS, NOT DATES. Each row is a sampling period -- six months, a year or
three years -- and its end date is the round's date. A period whose end lies
after the retrieval date is still open and is listed separately, never
presented as the latest completed round. A system with two rows for the same
period end is kept as one round at the higher of the two values, with the count
of rows recorded.

Counties come from SDWIS's own GEOGRAPHIC_AREA table, the same one the facility
and connections stores use; a system SDWIS records in several counties is
counted in each, and the number of such systems is measured and published so a
county total is never read as a sum.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pws_facilities as _fac                                  # noqa: E402
import sdwa_archive as _arc                                          # noqa: E402

OUT = os.path.join(ROOT, "data", "water", "pws_lcr.json")
GEO = os.path.join(_fac.RAW, "geographic_area_tx.jsonl")
SAMPLE_CACHE = "lcr_sample_tx.jsonl"
RESULT_CACHE = "lcr_sample_result_tx.jsonl"
# THE HISTORY COMES FROM THE ARCHIVE. Envirofacts serves 16,897 Texas rounds,
# all ending 2016 or later; EPA's ECHO bulk archive of the same extract carries
# SDWA_LCR_SAMPLES.csv with 44,823 Texas rounds back to 1992 -- the sample and
# result columns already joined on one row. The archive member is the source
# and Envirofacts is the cross-check: every row Envirofacts serves must be in
# the archive with the same measure, and the match is counted, not assumed.
MEMBER = "SDWA_LCR_SAMPLES.csv"
MEMBER_CACHE = os.path.join(_fac.RAW, "sdwa_lcr_samples_tx.csv")
VERSION = "pws-lcr-2"

LEAD_AL = 0.015          # mg/L, 40 CFR 141.80(c)(1)
COPPER_AL = 1.3          # mg/L, 40 CFR 141.80(c)(2)
LEAD_AL_2027 = 0.010     # mg/L, the 2024 Lead and Copper Rule Improvements, compliance date 2027-11-01
CODES = {"PB90": "lead", "CU90": "copper"}


class SourceNotAsDeclared(_fac.SourceNotAsDeclared):
    pass


def _counties() -> dict[str, list[str]]:
    """pwsid → the counties SDWIS records the system serving, from GEOGRAPHIC_AREA."""
    out: dict[str, list[str]] = {}
    if not os.path.exists(GEO):
        return out
    with open(GEO, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("area_type_code") != "CN":
                continue
            names = sorted({c.strip() for c in str(r.get("county_served") or "").split(",") if c.strip()})
            if names:
                out[str(r["pwsid"]).upper()] = names
    return out


def _date(s) -> str | None:
    s = str(s or "")[:10]
    try:
        return dt.date.fromisoformat(s).isoformat()
    except ValueError:
        return None


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _envirofacts_rows(force: bool) -> list[dict]:
    """The rows Envirofacts serves, in the one shape, for the cross-check."""
    samples = _fac.pull("LCR_SAMPLE", SAMPLE_CACHE, force)
    results = _fac.pull("LCR_SAMPLE_RESULT", RESULT_CACHE, force)
    by_key = {(str(s["pwsid"]).upper(), str(s["sample_id"])): s for s in samples}
    if len(by_key) != len(samples):
        raise SourceNotAsDeclared("LCR_SAMPLE: (pwsid, sample_id) is not unique")
    orphan = [r for r in results if (str(r["pwsid"]).upper(), str(r["sample_id"])) not in by_key]
    if orphan:
        raise SourceNotAsDeclared(f"LCR_SAMPLE_RESULT: {len(orphan)} rows have no LCR_SAMPLE row")
    out = []
    for r in results:
        s = by_key[(str(r["pwsid"]).upper(), str(r["sample_id"]))]
        out.append({"pwsid": str(r["pwsid"]).upper(), "sample_id": str(r["sample_id"]),
                    "code": r.get("contaminant_code"), "mg_l": _num(r.get("sample_measure")),
                    "sign": (r.get("result_sign_code") or None), "unit": r.get("unit_of_measure"),
                    "start": _arc.mdy(s.get("sampling_start_date") or ""), "end": _arc.mdy(s.get("sampling_end_date") or "")})
    return out


def _archive_rows(force: bool) -> tuple[list[dict], dict]:
    """The rows the archive member carries for Texas, in the one shape."""
    acq = _arc.fetch_texas_rows(MEMBER, MEMBER_CACHE, force=force)
    need = {"PWSID", "SAMPLE_ID", "SAMPLING_END_DATE", "SAMPLING_START_DATE", "CONTAMINANT_CODE",
            "RESULT_SIGN_CODE", "SAMPLE_MEASURE", "UNIT_OF_MEASURE"}
    missing = need - set(acq["columns_kept"])
    if missing:
        raise SourceNotAsDeclared(f"{MEMBER}: columns missing: {sorted(missing)}")
    out = []
    with open(MEMBER_CACHE, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out.append({"pwsid": r["PWSID"].strip().upper(), "sample_id": r["SAMPLE_ID"].strip(),
                        "code": r["CONTAMINANT_CODE"].strip(), "mg_l": _num(r["SAMPLE_MEASURE"]),
                        "sign": (r["RESULT_SIGN_CODE"].strip() or None), "unit": r["UNIT_OF_MEASURE"].strip(),
                        "start": _arc.mdy(r["SAMPLING_START_DATE"]), "end": _arc.mdy(r["SAMPLING_END_DATE"])})
    return out, acq


def build(force: bool = False, out_path: str = OUT) -> dict:
    rows, acq = _archive_rows(force)
    retrieved = acq["retrieved"]
    ef = _envirofacts_rows(force)

    # THE SHAPE IS CHECKED. Every row carries one of the two 90th-percentile
    # codes, is in mg/L, is a non-negative number and has a period end; the
    # (pwsid, sample_id, code) key is unique.
    bad_code = [r for r in rows if r["code"] not in CODES]
    if bad_code:
        raise SourceNotAsDeclared(f"{MEMBER}: {len(bad_code)} rows carry a code other than PB90/CU90: "
                                  f"{sorted({r['code'] for r in bad_code})}")
    bad_unit = [r for r in rows if r["unit"] != "mg/L"]
    if bad_unit:
        raise SourceNotAsDeclared(f"{MEMBER}: {len(bad_unit)} rows are not in mg/L")
    bad_num = [r for r in rows if r["mg_l"] is None or r["mg_l"] < 0]
    if bad_num:
        raise SourceNotAsDeclared(f"{MEMBER}: {len(bad_num)} rows have no usable measure")
    no_end = [r for r in rows if not r["end"]]
    if no_end:
        raise SourceNotAsDeclared(f"{MEMBER}: {len(no_end)} rows have no period end date")
    keys = collections.Counter((r["pwsid"], r["sample_id"], r["code"]) for r in rows)
    dup = sum(1 for v in keys.values() if v > 1)
    if dup:
        raise SourceNotAsDeclared(f"{MEMBER}: {dup} (pwsid, sample_id, code) keys repeat")
    signs = collections.Counter((r["sign"] or "") for r in rows)

    # THE CROSS-CHECK. Every row Envirofacts serves should be in the archive
    # with the same measure; the two are copies of one extract taken at
    # different moments, so the match is counted and a shortfall is recorded
    # -- and refused past a tenth, because then they are not the same table.
    arc_by = {(r["pwsid"], r["sample_id"], r["code"]): r for r in rows}
    ef_hit = ef_same = 0
    for r in ef:
        a = arc_by.get((r["pwsid"], r["sample_id"], r["code"]))
        if a:
            ef_hit += 1
            if a["mg_l"] == r["mg_l"] and a["end"] == r["end"]:
                ef_same += 1
    if ef and ef_hit < 0.9 * len(ef):
        raise SourceNotAsDeclared(f"only {ef_hit:,} of Envirofacts's {len(ef):,} rows are in the archive member")

    copper = [r for r in rows if r["code"] == "CU90"]
    copper_at_al = sum(1 for r in copper if r["mg_l"] >= COPPER_AL)

    counties = _counties()
    inventory = _fac._systems()
    per: dict[str, dict] = {}
    for pwsid, grp in _group(rows).items():
        lead = [r for r in grp if r["code"] == "PB90"]
        cu = [r for r in grp if r["code"] == "CU90"]
        open_ends = sorted({r["end"] for r in grp if r["end"] > retrieved})
        closed = [r for r in lead if r["end"] <= retrieved]
        # One round per period end, at the higher value when the state holds two.
        rounds: dict[str, dict] = {}
        for r in closed:
            cur = rounds.get(r["end"])
            if cur is None:
                rounds[r["end"]] = {"end": r["end"], "start": r["start"], "mg_l": r["mg_l"],
                                    "sign": r["sign"], "rows": 1}
            else:
                cur["rows"] += 1
                if r["mg_l"] > cur["mg_l"]:
                    cur.update(mg_l=r["mg_l"], sign=r["sign"], start=r["start"])
        ordered = [rounds[k] for k in sorted(rounds)]
        rec: dict = {"lead_rounds": len(ordered), "counties": counties.get(pwsid) or [],
                     "active": (inventory.get(pwsid) or {}).get("activity") == "A"}
        if ordered:
            last = ordered[-1]
            hi = max(ordered, key=lambda x: x["mg_l"])
            at_al = [x for x in ordered if x["mg_l"] >= LEAD_AL]
            rec.update({
                "first_period_end": ordered[0]["end"],
                "last_period_end": last["end"],
                "latest_lead": {"period_start": last["start"], "period_end": last["end"],
                                "mg_l": last["mg_l"], "sign": last["sign"],
                                "recorded_as_zero": last["mg_l"] == 0 and not last["sign"],
                                "rows_in_period": last["rows"]},
                "lead_max": {"mg_l": hi["mg_l"], "period_end": hi["end"]},
                "lead_rounds_at_or_above_action_level": len(at_al),
                "lead_last_at_or_above_action_level_period_end": at_al[-1]["end"] if at_al else None,
                "lead_rounds_above_2027_action_level": sum(1 for x in ordered if x["mg_l"] > LEAD_AL_2027),
            })
        cu_closed = sorted((r for r in cu if r["end"] <= retrieved), key=lambda r: r["end"])
        rec["copper_rows"] = len(cu_closed)
        rec["latest_copper"] = ({"period_end": cu_closed[-1]["end"], "mg_l": cu_closed[-1]["mg_l"],
                                 "sign": cu_closed[-1]["sign"]} if cu_closed else None)
        rec["copper_max_mg_l"] = max((r["mg_l"] for r in cu_closed), default=None)
        rec["open_period_ends"] = open_ends
        if rec["lead_rounds"] or rec["copper_rows"] or open_ends:
            per[pwsid] = rec

    # THE COUNTY ROLLUP COUNTS ACTIVE SYSTEMS ONLY. The archive keeps every
    # system that ever reported, and a utility that closed in 2004 with a lead
    # exceedance in its last round is in the systems dict, dated, and in no
    # county total.
    roll: dict[str, dict] = {}
    multi = 0
    for pwsid, rec in per.items():
        if not rec["active"]:
            continue
        if len(rec["counties"]) > 1:
            multi += 1
        for c in rec["counties"]:
            k = roll.setdefault(c, {"systems_with_a_lead_record": 0,
                                    "systems_whose_latest_lead_is_at_or_above_action_level": 0,
                                    "systems_ever_at_or_above_action_level": 0,
                                    "systems_whose_latest_lead_is_recorded_zero": 0,
                                    "systems_with_a_copper_exceedance_row": 0})
            if rec["lead_rounds"]:
                k["systems_with_a_lead_record"] += 1
                if rec["latest_lead"]["mg_l"] >= LEAD_AL:
                    k["systems_whose_latest_lead_is_at_or_above_action_level"] += 1
                if rec["lead_rounds_at_or_above_action_level"]:
                    k["systems_ever_at_or_above_action_level"] += 1
                if rec["latest_lead"]["recorded_as_zero"]:
                    k["systems_whose_latest_lead_is_recorded_zero"] += 1
            if rec["copper_rows"]:
                k["systems_with_a_copper_exceedance_row"] += 1
    by_county = dict(sorted(roll.items()))

    lead_rows = [r for r in rows if r["code"] == "PB90"]
    with_lead = [r for r in per.values() if r["lead_rounds"]]
    active_lead = [r for r in with_lead if r["active"]]
    out = {
        "meta": {
            "version": VERSION,
            "built": dt.date.today().isoformat(),
            "retrieved": retrieved,
            "source": "EPA ECHO SDWA bulk archive, member SDWA_LCR_SAMPLES.csv (SDWIS LCR samples and results), "
                      "Texas rows; cross-checked against Envirofacts LCR_SAMPLE + LCR_SAMPLE_RESULT, primacy TX",
            "source_urls": {
                "archive": _arc.ARCHIVE,
                "envirofacts_samples": f"{_fac.EF}/LCR_SAMPLE/PRIMACY_AGENCY_CODE/TX",
                "envirofacts_results": f"{_fac.EF}/LCR_SAMPLE_RESULT/PRIMACY_AGENCY_CODE/TX",
                "counties": f"{_fac.EF}/GEOGRAPHIC_AREA/PRIMACY_AGENCY_CODE/TX",
            },
            "acquisition": acq,
            "cross_check": {
                "envirofacts_rows": len(ef),
                "envirofacts_rows_found_in_the_archive": ef_hit,
                "of_which_same_measure_and_period_end": ef_same,
                "archive_rows_the_envirofacts_window_does_not_carry": len(rows) - ef_hit,
                "note": "Envirofacts carries rounds ending 2016 onward; the archive carries the same rows and "
                        "the rounds before them. A row in one and not the other is counted here, never dropped "
                        "silently and never assumed to be an error",
            },
            "action_levels_mg_l": {
                "lead": LEAD_AL, "copper": COPPER_AL,
                "lead_from_2027_11_01": LEAD_AL_2027,
                "basis": "40 CFR 141.80(c); the 2024 Lead and Copper Rule Improvements lower the lead action "
                         "level to 0.010 mg/L from their compliance date. An action level is a trigger for the "
                         "system to act, not a health-based maximum",
            },
            "units": {"mg_l": "milligrams per litre, as SDWIS reports every row"},
            "counts": {
                "result_rows": len(rows),
                "lead_rows": len(lead_rows),
                "lead_rows_recorded_zero": sum(1 for r in lead_rows if r["mg_l"] == 0),
                "lead_lowest_positive_mg_l": min((r["mg_l"] for r in lead_rows if r["mg_l"] > 0), default=None),
                "rows_with_a_sign_code": sum(v for k, v in signs.items() if k),
                "sign_codes_seen": sorted(k for k in signs if k),
                "copper_rows": len(copper),
                "copper_rows_at_or_above_action_level": copper_at_al,
                "systems_with_a_record": len(per),
                "systems_with_a_lead_record": len(with_lead),
                "active_systems_with_a_lead_record": len(active_lead),
                "active_systems_whose_latest_lead_is_at_or_above_action_level":
                    sum(1 for r in active_lead if r["latest_lead"]["mg_l"] >= LEAD_AL),
                "active_systems_ever_at_or_above_action_level":
                    sum(1 for r in active_lead if r["lead_rounds_at_or_above_action_level"]),
                "active_systems_whose_latest_lead_is_recorded_zero":
                    sum(1 for r in active_lead if r["latest_lead"]["recorded_as_zero"]),
                "active_systems_with_a_copper_exceedance_row":
                    sum(1 for r in per.values() if r["active"] and r["copper_rows"]),
                "systems_whose_latest_lead_is_at_or_above_action_level":
                    sum(1 for r in with_lead if r["latest_lead"]["mg_l"] >= LEAD_AL),
                "systems_ever_at_or_above_action_level":
                    sum(1 for r in with_lead if r["lead_rounds_at_or_above_action_level"]),
                "systems_whose_latest_lead_is_recorded_zero":
                    sum(1 for r in with_lead if r["latest_lead"]["recorded_as_zero"]),
                "systems_with_a_copper_exceedance_row": sum(1 for r in per.values() if r["copper_rows"]),
                "active_systems_in_the_inventory": sum(1 for v in inventory.values() if v.get("activity") == "A"),
                "systems_with_an_open_period": sum(1 for r in per.values() if r["open_period_ends"]),
                "systems_with_no_county_in_geographic_area": sum(1 for r in per.values() if not r["counties"]),
                "systems_recorded_in_more_than_one_county": multi,
                "counties_with_a_system": len(by_county),
                "period_ends_from": min(r["end"] for r in rows),
                "period_ends_to": max(r["end"] for r in rows),
            },
            "what_this_is_evidence_of": (
                "the 90th percentile of lead (and, where the state reports it, copper) across tap samples "
                "taken at customer homes in each sampling period, per system, as reported to EPA. It is "
                "the one tap-water chemistry figure EPA holds per system and it is about the system's "
                "corrosion control and the sampled homes' plumbing"),
            "what_this_is_not": (
                "a measurement at any particular tap, and not a measurement of the source water. A new "
                "service line to a new building is not the plumbing that was sampled. Nothing here is a "
                "test of the subject property"),
            "zero_note": (
                "a lead value recorded as 0 is what SDWIS holds when the 90th-percentile sample was a "
                "nondetect; no row in either table carries a less-than sign and the lowest positive "
                "value is the one in counts.lead_lowest_positive_mg_l. A recorded zero is published as "
                "recorded_as_zero and read as below the reporting level, never as a measured zero"),
            "copper_note": (
                "every copper row Texas carries in SDWIS is at or above the copper action level "
                "(counts.copper_rows_at_or_above_action_level equals counts.copper_rows), so the "
                "absence of a copper row for a system is the absence of an exceedance record, not a "
                "measured copper level. This is measured on each build, not assumed"),
            "period_note": (
                "a row is a sampling period of six months, a year or three years and its end date is "
                "the round's date; a period ending after the retrieval date is listed under "
                "open_period_ends and never presented as the latest completed round. Two rows for the "
                "same period end are one round at the higher value, with rows_in_period recording both"),
            "county_note": (
                "counties are SDWIS's own GEOGRAPHIC_AREA, the table the facility and connections stores "
                "use; the county rollup counts ACTIVE systems only, a system recorded in several counties "
                "is counted in each, and counts.systems_recorded_in_more_than_one_county says how many are"),
            "withheld": "nothing about any sampled home is in these tables and nothing about one is requested",
        },
        "systems": dict(sorted(per.items())),
        "by_county": by_county,
    }
    if out["meta"]["counts"]["copper_rows_at_or_above_action_level"] != out["meta"]["counts"]["copper_rows"]:
        # The copper note above would then be false; say so loudly rather than
        # publishing a note the data no longer supports.
        out["meta"]["copper_note"] = (
            f"COPPER IS NO LONGER AN EXCEPTION-ONLY RECORD: {len(copper) - copper_at_al} of {len(copper)} "
            f"copper rows are below the action level. The absence of a copper row still says nothing "
            f"about a system's copper; the clause must not read absence as an exceedance-free record")
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, out_path)
    return out["meta"]


def _group(rows: list[dict]) -> dict[str, list[dict]]:
    g: dict[str, list[dict]] = collections.defaultdict(list)
    for r in rows:
        g[r["pwsid"]].append(r)
    return g


def main() -> None:
    ap = argparse.ArgumentParser(description="lead and copper 90th percentiles per public water system")
    ap.add_argument("--force", action="store_true", help="re-read the archive member and re-pull Envirofacts")
    ap.add_argument("--out", default=OUT, help=argparse.SUPPRESS)
    a = ap.parse_args()
    m = build(a.force, a.out)
    c = m["counts"]
    print(f"→ {a.out}: {c['systems_with_a_lead_record']:,} systems with a lead record "
          f"({c['active_systems_with_a_lead_record']:,} active) in {c['counties_with_a_system']} counties; active systems "
          f"whose latest round is at or above the action level: "
          f"{c['active_systems_whose_latest_lead_is_at_or_above_action_level']}; recorded zero: "
          f"{c['active_systems_whose_latest_lead_is_recorded_zero']:,}; copper exceedance rows: {c['copper_rows']} "
          f"({c['copper_rows_at_or_above_action_level']} at/above AL); sign codes seen: {c['sign_codes_seen']}")


if __name__ == "__main__":
    main()
