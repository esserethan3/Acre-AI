"""What the inspectors found at each public water system → data/water/pws_site_visits.json.

THE INSPECTION RECORD. A sanitary survey (40 CFR 141.2; TCEQ carries it out as
its comprehensive compliance investigation of each system) is the state's
on-site review of a public water system: its source, treatment, distribution
system, finished-water storage, pumps, monitoring and reporting, management
and operations, operator compliance, security and finances, each graded on a
short code. It is the one record in this estate that says how a utility's
plant was FOUND, as against what it is inventoried to operate (facilities),
what it delivered (connections, intake) or what its taps showed (LCR).

WHERE IT COMES FROM, AND WHY NOT ENVIROFACTS. Envirofacts does not serve
SDWIS's SITE_VISIT table ("The table is not available", checked 2026-09-18
with and without the primacy filter). EPA's ECHO bulk archive of the same
federal SDWIS extract does carry it, as SDWA_SITE_VISITS.csv -- 393.8 MB raw
for the nation, 67.8 MB compressed -- and this file reads that ONE member of
the 424 MB archive by HTTP range request, the way build_pws_facilities reads
the reference codes, streams it through inflate and keeps only the Texas rows.
The archive is never downloaded whole; it would not fit and would not be a
better answer if it did.

WHAT IS KEPT AND WHAT IS NOT. The visit's date, its reason, the agency type
and the graded categories are kept. VISIT_COMMENTS is free text written by an
inspector and is dropped at the row, unread: it can name people, and nothing
in it is needed to grade a system. The visit id is kept only long enough to
de-duplicate.

A GRADE IS NOT A MEASUREMENT OF THE WATER. A significant deficiency in the
distribution system is a finding about the plant on the day of the visit; it
is not a contaminant level and it is not a statement about supply. And an
absent survey is an absent record, not a clean one.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pws_facilities as _fac                                  # noqa: E402
import sdwa_archive as _arc                                          # noqa: E402

OUT = os.path.join(ROOT, "data", "water", "pws_site_visits.json")
MEMBER = "SDWA_SITE_VISITS.csv"
TX_CACHE = os.path.join(_fac.RAW, "sdwa_site_visits_tx.csv")
META_CACHE = TX_CACHE + ".meta.json"
GEO = os.path.join(_fac.RAW, "geographic_area_tx.jsonl")
VERSION = "pws-site-visits-1"
DROPPED = ("VISIT_COMMENTS",)


class SourceNotAsDeclared(_fac.SourceNotAsDeclared):
    pass


def _mdy(s: str) -> str | None:
    return _arc.mdy(s)


def acquire(force: bool = False) -> dict:
    """The Texas rows of the one member, streamed out of the archive by sdwa_archive.

    The compressed bytes go to a scratch file (68 MB), inflate runs over them
    in chunks, and rows are kept where the PWSID column begins "TX" -- the
    prefix rule build_pws_connections verified against the whole inventory.
    VISIT_COMMENTS is dropped at the row before anything is written.
    """
    return _arc.fetch_texas_rows(MEMBER, TX_CACHE, dropped=DROPPED, force=force)


SYSTEMS = os.path.join(ROOT, "data", "pws", "systems.json")
# The graded categories, in the order a reader wants them, with the words the
# clause uses. EPA's SDWA download data dictionary (echo.epa.gov/tools/
# data-downloads/sdwa-download-summary, read 2026-09-18) defines the codes:
# M minor deficiencies, N no deficiencies or recommendations, R recommendations
# made, S significant deficiencies, X not evaluated, Z not applicable, D sanitary
# defect. A blank is a category the state did not fill.
CATEGORIES = (("SOURCE_WATER_EVAL_CODE", "source_water", "the source"),
              ("TREATMENT_EVAL_CODE", "treatment", "treatment"),
              ("FINISHED_WATER_STOR_EVAL_CODE", "finished_water_storage", "finished-water storage"),
              ("PUMPS_EVAL_CODE", "pumps", "pumps"),
              ("DISTRIBUTION_EVAL_CODE", "distribution", "the distribution system"),
              ("MANAGEMENT_OPS_EVAL_CODE", "management_ops", "management/operations"),
              ("COMPLIANCE_EVAL_CODE", "compliance", "compliance"),
              ("DATA_VERIFICATION_EVAL_CODE", "data_verification", "data verification"),
              ("SECURITY_EVAL_CODE", "security", "security"),
              ("FINANCIAL_EVAL_CODE", "financial", "finances"),
              ("OTHER_EVAL_CODE", "other", "other"))
CODES = {"M": "minor deficiencies", "N": "no deficiencies or recommendations", "R": "recommendations made",
         "S": "significant deficiencies", "X": "not evaluated", "Z": "not applicable", "D": "sanitary defect"}
# Visit reasons, from SDWA_REF_CODE_VALUES.csv (VALUE_TYPE = VISIT_REASON_CODE):
# SNSV "Sanitary Survey, Complete", SNSP "Sanitary Survey, Partial", SSVF
# "Sanitary Survey Follow-up", LV1A/LV2A "Level 1/2 Assessment revised Total
# Coliform Rule (RTCR)". A code the file does not carry (SNSF, L1SS appear a
# handful of times) is published as its code under reason_codes_seen and is
# named nowhere.
SURVEY_REASONS = ("SNSV", "SNSP")           # complete and partial sanitary surveys
FOLLOW_UP = "SSVF"
ASSESSMENTS = {"LV1A": "Level 1 assessment", "LV2A": "Level 2 assessment"}


def _systems() -> dict:
    if not os.path.exists(SYSTEMS):
        return {}
    with open(SYSTEMS, encoding="utf-8") as fh:
        return json.load(fh).get("systems") or {}


def _counties() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if not os.path.exists(GEO):
        return out
    with open(GEO, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                if r.get("area_type_code") == "CN":
                    names = sorted({c.strip() for c in str(r.get("county_served") or "").split(",") if c.strip()})
                    if names:
                        out[str(r["pwsid"]).upper()] = names
    return out


def _grade(row: dict) -> dict:
    """The graded categories of one visit, blanks left out, codes kept as codes."""
    g = {}
    for col, key, _word in CATEGORIES:
        v = (row.get(col) or "").strip().upper()
        if v:
            g[key] = v
    return g


def build(force: bool = False) -> dict:
    acq = acquire(force)
    retrieved = acq["retrieved"]
    with open(TX_CACHE, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    need = {"PWSID", "VISIT_ID", "VISIT_DATE", "VISIT_REASON_CODE"} | {c for c, _k, _w in CATEGORIES}
    missing = need - set(rows[0]) if rows else need
    if missing:
        raise SourceNotAsDeclared(f"{MEMBER}: columns missing from the Texas rows: {sorted(missing)}")
    seen = set()
    codes_seen: collections.Counter = collections.Counter()
    reasons: collections.Counter = collections.Counter()
    by_sys: dict[str, list[dict]] = collections.defaultdict(list)
    undated = 0
    for r in rows:
        key = (r["PWSID"].upper(), r["VISIT_ID"])
        if key in seen:
            continue
        seen.add(key)
        d = _mdy(r["VISIT_DATE"])
        if not d:
            undated += 1
            continue
        g = _grade(r)
        for v in g.values():
            codes_seen[v] += 1
        reasons[r["VISIT_REASON_CODE"]] += 1
        by_sys[key[0]].append({"date": d, "reason": r["VISIT_REASON_CODE"].strip().upper(), "grades": g})
    unknown_codes = sorted(c for c in codes_seen if c not in CODES)
    if unknown_codes:
        raise SourceNotAsDeclared(f"{MEMBER}: evaluation codes outside EPA's dictionary: {unknown_codes}")

    systems = _systems()
    counties = _counties()
    per: dict[str, dict] = {}
    for pwsid, visits in by_sys.items():
        visits.sort(key=lambda v: v["date"])
        surveys = [v for v in visits if v["reason"] in SURVEY_REASONS]
        rec: dict = {
            "visits": len(visits),
            "sanitary_surveys": len(surveys),
            "first_visit": visits[0]["date"],
            "last_visit": visits[-1]["date"],
            "active": (systems.get(pwsid) or {}).get("activity") == "A",
            "type": (systems.get(pwsid) or {}).get("type"),
            "counties": counties.get(pwsid) or [],
        }
        if surveys:
            last = surveys[-1]
            rec["latest_survey"] = {
                "date": last["date"], "reason": last["reason"], "grades": last["grades"],
                "significant": [k for c, k, w in CATEGORIES if last["grades"].get(k) == "S"],
                "minor": [k for c, k, w in CATEGORIES if last["grades"].get(k) == "M"],
                "sanitary_defect": [k for c, k, w in CATEGORIES if last["grades"].get(k) == "D"],
                "not_evaluated": sum(1 for v in last["grades"].values() if v == "X"),
                "graded": sum(1 for v in last["grades"].values() if v in ("N", "M", "S", "R", "D")),
            }
            rec["latest_survey"]["years_before_retrieval"] = round(
                (dt.date.fromisoformat(retrieved) - dt.date.fromisoformat(last["date"])).days / 365.25, 1)
            sig = [(v["date"], [k for c, k, w in CATEGORIES if v["grades"].get(k) in ("S", "D")])
                   for v in surveys if any(x in ("S", "D") for x in v["grades"].values())]
            rec["surveys_with_a_significant_deficiency"] = len(sig)
            rec["last_significant"] = {"date": sig[-1][0], "categories": sig[-1][1]} if sig else None
            rec["significant_by_category"] = dict(collections.Counter(k for _d, ks in sig for k in ks))
        follow = [v for v in visits if v["reason"] == FOLLOW_UP]
        rec["survey_follow_ups"] = len(follow)
        assess = [v for v in visits if v["reason"] in ASSESSMENTS]
        rec["coliform_assessments"] = ({"count": len(assess), "last": assess[-1]["date"],
                                        "last_level": ASSESSMENTS[assess[-1]["reason"]]} if assess else None)
        per[pwsid] = rec

    roll: dict[str, dict] = {}
    multi = 0
    for pwsid, rec in per.items():
        if not rec["active"] or not rec.get("latest_survey"):
            continue
        if len(rec["counties"]) > 1:
            multi += 1
        for c in rec["counties"]:
            k = roll.setdefault(c, {"active_systems_with_a_survey": 0,
                                    "active_systems_whose_latest_survey_found_a_significant_deficiency": 0,
                                    "active_systems_with_a_significant_deficiency_in_some_survey": 0,
                                    "active_systems_whose_latest_survey_is_over_five_years_old": 0})
            k["active_systems_with_a_survey"] += 1
            ls = rec["latest_survey"]
            if ls["significant"] or ls["sanitary_defect"]:
                k["active_systems_whose_latest_survey_found_a_significant_deficiency"] += 1
            if rec["surveys_with_a_significant_deficiency"]:
                k["active_systems_with_a_significant_deficiency_in_some_survey"] += 1
            if ls["years_before_retrieval"] > 5:
                k["active_systems_whose_latest_survey_is_over_five_years_old"] += 1
    by_county = dict(sorted(roll.items()))

    active_sv = [r for r in per.values() if r["active"] and r.get("latest_survey")]
    out = {
        "meta": {
            "version": VERSION,
            "built": dt.date.today().isoformat(),
            "retrieved": retrieved,
            "source": "EPA ECHO SDWA bulk archive (SDWA_latest_downloads.zip), member SDWA_SITE_VISITS.csv, Texas rows",
            "source_url": _arc.ARCHIVE,
            "data_dictionary": "https://echo.epa.gov/tools/data-downloads/sdwa-download-summary",
            "acquisition": acq,
            "codes": CODES,
            "categories": [k for _c, k, _w in CATEGORIES],
            "reason_codes_seen": dict(reasons.most_common()),
            "evaluation_codes_seen": dict(codes_seen.most_common()),
            "counts": {
                "rows_texas": len(rows),
                "visits": sum(len(v) for v in by_sys.values()),
                "visits_undated_dropped": undated,
                "systems_with_a_visit": len(per),
                "systems_with_a_sanitary_survey": sum(1 for r in per.values() if r.get("latest_survey")),
                "active_systems_with_a_sanitary_survey": len(active_sv),
                "active_systems_whose_latest_survey_found_a_significant_deficiency":
                    sum(1 for r in active_sv if r["latest_survey"]["significant"] or r["latest_survey"]["sanitary_defect"]),
                "active_systems_with_a_significant_deficiency_in_some_survey":
                    sum(1 for r in active_sv if r["surveys_with_a_significant_deficiency"]),
                "active_systems_whose_latest_survey_is_over_five_years_old":
                    sum(1 for r in active_sv if r["latest_survey"]["years_before_retrieval"] > 5),
                "active_systems_in_the_inventory": sum(1 for s in systems.values() if s.get("activity") == "A"),
                "active_systems_with_no_visit_at_all":
                    sum(1 for p, s in systems.items() if s.get("activity") == "A" and p not in per),
                "systems_recorded_in_more_than_one_county": multi,
                "counties_with_an_active_surveyed_system": len(by_county),
                "visit_dates_from": min(v["date"] for vs in by_sys.values() for v in vs),
                "visit_dates_to": max(v["date"] for vs in by_sys.values() for v in vs),
            },
            "what_this_is_evidence_of": (
                "how the state found a public water system's plant on inspection: each sanitary survey grades "
                "the source, treatment, finished-water storage, pumps, distribution system, management and "
                "operations, compliance, data verification, security, finances and other on EPA's seven-code "
                "scale. It is the one record here of how a utility's works were FOUND, as against what it is "
                "inventoried to operate, what it delivered or what its taps showed"),
            "what_this_is_not": (
                "a measurement of the water and not a statement about supply or capacity. A significant "
                "deficiency is the inspector's finding about the plant on the day of the visit. An absent "
                "survey is an absent record, not a clean one; a category left blank was not filled by the "
                "state, and 'not evaluated' means exactly that"),
            "withheld": "VISIT_COMMENTS, the inspector's free text, is dropped at the row and never read; "
                        "the visit id is used to de-duplicate and not published",
            "county_note": ("counties are SDWIS's own GEOGRAPHIC_AREA; the county rollup counts ACTIVE systems "
                            "only, and a system recorded in several counties is counted in each"),
        },
        "systems": dict(sorted(per.items())),
        "by_county": by_county,
    }
    tmp = OUT + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, OUT)
    return out["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="sanitary surveys per public water system, from EPA's SDWA bulk archive")
    ap.add_argument("--force", action="store_true", help="re-read the member from the archive")
    ap.add_argument("--acquire-only", action="store_true", help="fetch and filter; do not build the store")
    a = ap.parse_args()
    m = acquire(a.force)
    print(f"  {MEMBER}: {m['rows_texas']:,} Texas rows of {m['rows_national']:,}; columns {m['columns_kept']}")
    if a.acquire_only:
        return
    c = build(a.force)["counts"]
    print(f"→ {OUT}: {c['systems_with_a_sanitary_survey']:,} systems with a sanitary survey "
          f"({c['active_systems_with_a_sanitary_survey']:,} active) in {c['counties_with_an_active_surveyed_system']} counties; "
          f"latest survey found a significant deficiency: {c['active_systems_whose_latest_survey_found_a_significant_deficiency']}; "
          f"over five years old: {c['active_systems_whose_latest_survey_is_over_five_years_old']}; "
          f"active systems with no visit at all: {c['active_systems_with_no_visit_at_all']}")


if __name__ == "__main__":
    main()
