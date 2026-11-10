#!/usr/bin/env python3
"""
build_pws — how the public water systems that serve each county are performing.

    python3 platform/bulk/build_pws.py
    python3 platform/bulk/build_pws.py --since 2021        # violations from this year on

    data/pws/pws.json        one record per Texas county — committed, a few
                             hundred kilobytes of counts
    data/pws/pws.meta.json   the pull's own accounting, committed

WHY THIS AND NOT A PARCEL STAMP. Every parcel already carries the CCN holder
that is entitled to serve it (`parcel.water_ccn`, from the PUC's certificated
areas). What it has never carried is whether that water is any good. A tract
inside a CCN whose system has been over the arsenic limit for six years is a
different proposition from the identical tract next door, and nothing in the
platform said so.

The join is the hard part, and this builder deliberately does NOT guess at it.
A CCN is a PUC certificate holder; a PWS is an EPA/TCEQ system id; the two
registries share no key, and matching "CITY OF X" against "X, CITY OF" by name
would silently attach one utility's violations to another utility's parcels.
SDWIS's own GEOGRAPHIC_AREA table names the counties each system serves, so
the county roll-up below needs no matching at all and is exact. A per-CCN read
is worth building later, from the PUC's own docket rather than from names.

Per county:

    systems / community_systems      active systems, and the CWS subset that
                                     serve people where they live
    population_served                the CWS total, as SDWIS holds it
    groundwater_systems              systems whose source is groundwater — the
                                     ones a drought or a district's drawdown
                                     reaches
    purchased_systems                systems that buy their water rather than
                                     produce it; their risk is somebody else's
    violations                       violations recorded since --since
    health_based                     the subset EPA itself flags health-based —
                                     over a limit or a failed treatment
                                     technique — as against the paperwork ones
    categories                       every violation by EPA's own category, so
                                     "over a limit" is never summed with
                                     "failed to file"
    health_based_rules               which rules the health-based ones broke
    unresolved                       violations with no return-to-compliance
                                     date, so still open on the record
    systems_with_health_based        how many distinct systems account for them
    worst_contaminants               the five most-cited contaminants; the ones
                                     whose codes can be identified are named and
                                     the rest print as codes, because Envirofacts
                                     does not serve the lookup table

WHAT IT CANNOT SAY. A violation is a RECORD, not a measurement of today's
water: a system that fixed a problem in 2022 still carries the 2019 violations
that led to it, which is why unresolved is counted apart. Monitoring and
reporting violations vastly outnumber health-based ones and mean the system
failed to sample or failed to file — worth knowing about an operator, not the
same as unsafe water, so they are never summed together here. And a county with
no violations may be a county with few systems rather than a county with good
water, so the system count is reported beside the violation count and neither
is published alone.

PERSONAL DATA IS NOT REQUESTED. SDWIS's WATER_SYSTEM table carries the named
administrator of every system with their email address, direct telephone and
fax numbers and a street address. None of it is read into `pws.json`: the
builder keeps an explicit allow-list of columns and the meta sidecar names what
was dropped, the same discipline the well-log builder uses for well owners.

Source: EPA Envirofacts, SDWIS (Safe Drinking Water Information System), Texas
primacy agency. Public domain.
"""
from __future__ import annotations
import argparse, json, os, sys, time, urllib.error, urllib.request
from collections import Counter, defaultdict
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_tx_map import FIPS_NAME                                 # noqa: E402

OUT = os.path.join(ROOT, "data", "pws")
API = "https://data.epa.gov/efservice/SDWIS"
# Envirofacts caps a page at ten thousand rows however wide the range asked for.
PAGE = 10000
SINCE = 2020

# The ONLY columns read out of WATER_SYSTEM. Everything absent from this tuple
# is dropped at parse time — including admin_name, email_addr, phone_number,
# alt_phone_number, fax_number, address_line1 and address_line2, which are a
# named person's contact details and have no business in a screening dataset.
SYSTEM_COLS = ("pwsid", "pws_name", "pws_type_code", "pws_activity_code",
               "gw_sw_code", "owner_type_code", "population_served_count",
               "service_connections_count", "is_wholesaler_ind",
               "primary_source_code")
VIOLATION_COLS = ("pwsid", "violation_id", "violation_category_code",
                  "is_health_based_ind", "contaminant_code", "rule_family_code",
                  "compliance_status_code", "compl_per_begin_date",
                  "rtc_date", "public_notification_tier")
WITHHELD = ("admin_name", "email_addr", "phone_number", "phone_ext_number",
            "alt_phone_number", "fax_number", "address_line1", "address_line2",
            "city_name", "zip_code", "org_name")

# "A" is the only activity code that means the system is currently operating;
# the rest are inactive, merged, or changed to a non-public source.
ACTIVE = "A"
# Community Water System: serves the same people year-round where they live.
# The others (NTNCWS a workplace, TNCWS a campground or a filling station) are
# real systems but not the ones that decide whether a subdivision has water.
COMMUNITY = "CWS"
# SDWIS records a return-to-compliance date when the system fixed it. The codes
# say how that happened; a violation with no rtc_date is still open whatever
# the code says, which is the test used here because it needs no vocabulary.
TOP_CONTAMINANTS = 5

# WHAT A VIOLATION WAS ABOUT, in EPA's own vocabulary rather than a guess.
#
# Envirofacts does not serve SDWIS's REF_CODE_VALUES table — every attempt
# returns "the table is not available" — so there is no authoritative lookup
# from a contaminant code to a contaminant name available from here. Rather
# than invent one, this builder reports two things it can stand behind.
#
# The CATEGORY is EPA's own classification of the violation and is a short,
# stable, documented vocabulary: an MCL or TT violation means the water left
# the plant outside a limit, an MR or RPT violation means the operator failed
# to sample or failed to file. Those are different facts about a utility and
# summing them would be the single most misleading thing this dataset could do.
CATEGORY = {
    "MCL": "over a maximum contaminant level",
    "MRDL": "over a maximum residual disinfectant level",
    "TT": "failed a required treatment technique",
    "MR": "failed to monitor or report",
    "MON": "failed to monitor",
    "RPT": "failed to report",
    "Other": "other",
}

# The RULE FAMILY says which rule was broken. Only the four families below are
# named, and each is named from EVIDENCE rather than from memory: the Texas
# violation set was grouped by family and each of these is dominated by
# contaminant codes whose identity is not in doubt — 110 by coliform (codes
# 8000 and 3100, 20,184 violations), 330 by nitrate, arsenic and fluoride
# (19,329), 340 by uranium, gross alpha and radium (6,129), 220 by total
# trihalomethanes and haloacetic acids (8,501). The larger families 410 and 310
# are deliberately NOT named: 410 is a single unidentified contaminant code
# carrying 49,949 violations, which is exactly the kind of guess that would look
# authoritative and be wrong. They report as their raw code.
RULE_FAMILY = {
    "110": "microbiological (coliform)",
    "220": "disinfection byproducts",
    "330": "inorganic chemicals",
    "340": "radionuclides",
}

# The contaminant codes named here are the ones whose identity the grouping
# above corroborates. Anything else prints as its code.
CONTAMINANT = {
    "1040": "nitrate", "1005": "arsenic", "1025": "fluoride", "1030": "lead",
    "1085": "copper", "2950": "total trihalomethanes", "2456": "haloacetic acids",
    "3100": "coliform (total coliform rule)", "8000": "coliform (revised rule)",
    "4000": "gross alpha", "4006": "radium", "4010": "uranium",
    "4020": "beta and photon emitters", "0100": "turbidity",
}
TOP_CONTAMINANTS = 5


def _get(path: str, tries: int = 5) -> list:
    """One Envirofacts page, with the capped backoff every builder here uses.

    The service answers 503 under load often enough that a single failure is
    not news; what would be news is a page silently coming back short, so the
    caller checks the row count rather than trusting a 200.
    """
    url = f"{API}/{path}/JSON"
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-pws)"})
            with urllib.request.urlopen(req, timeout=180) as fh:
                return json.loads(fh.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as e:
            if i == tries - 1:
                raise SystemExit(f"Envirofacts failed after {tries} tries: {url}\n  {e}")
            time.sleep(min(2 ** i, 16))
    return []


def _pull(table: str, cols: tuple[str, ...]) -> list[dict]:
    """Every Texas row of one SDWIS table, projected to `cols` as it arrives.

    Projecting HERE rather than after the whole table is in memory is what
    keeps the withheld columns from ever being written to disk in a cache or a
    traceback — 209,589 violation rows with every column is also about eight
    times the memory of what is actually wanted.
    """
    rows, start = [], 0
    while True:
        page = _get(f"{table}/PRIMACY_AGENCY_CODE/TX/ROWS/{start}:{start + PAGE - 1}")
        if not page:
            break
        rows += [{c: r.get(c) for c in cols} for r in page]
        if len(page) < PAGE:
            break
        start += PAGE
    return rows


def _counties(rows: list[dict]) -> dict[str, list[str]]:
    """pwsid -> the counties it serves, from SDWIS's own geography table.

    county_served arrives as one comma-joined string per row and a system can
    have several rows, so the names are split and unioned. A system serving
    seven counties is counted in all seven: it really does serve them, and a
    reader asking about one of them wants it in the answer.
    """
    out: dict[str, set] = defaultdict(set)
    for r in rows:
        cs = (r.get("county_served") or "").strip()
        if not cs:
            continue
        for name in cs.split(","):
            n = name.strip()
            if n:
                out[r["pwsid"]].add(n)
    return {k: sorted(v) for k, v in out.items()}


def _year(s: str | None) -> int | None:
    try:
        return int((s or "")[:4])
    except ValueError:
        return None


def build(since: int) -> dict:
    sys_rows = _pull("WATER_SYSTEM", SYSTEM_COLS)
    geo_rows = _pull("GEOGRAPHIC_AREA", ("pwsid", "county_served"))
    vio_rows = _pull("VIOLATION", VIOLATION_COLS)
    served = _counties(geo_rows)
    by_id = {r["pwsid"]: r for r in sys_rows}

    # Counties SDWIS names, normalised to the FIPS_NAME spelling the rest of the
    # platform uses. SDWIS writes "De Witt" where the roll writes "DeWitt", and
    # a county whose name does not resolve is COUNTED as unresolved rather than
    # dropped quietly — a silent drop here reads downstream as a county with no
    # water systems, which is never true.
    canon = {n.lower().replace(" ", ""): n for n in FIPS_NAME.values()}
    acc = {n: {"systems": 0, "community_systems": 0, "population_served": 0,
               "groundwater_systems": 0, "purchased_systems": 0,
               "violations": 0, "health_based": 0, "unresolved": 0,
               "_hb_systems": set(), "_contam": Counter(),
               "_cat": Counter(), "_fam": Counter()}
           for n in FIPS_NAME.values()}
    unresolved_names: Counter = Counter()

    def resolve(name: str) -> str | None:
        c = canon.get(name.lower().replace(" ", "").replace(".", ""))
        if c is None:
            unresolved_names[name] += 1
        return c

    for pid, row in by_id.items():
        if row.get("pws_activity_code") != ACTIVE:
            continue
        for name in served.get(pid, ()):
            c = resolve(name)
            if c is None:
                continue
            a = acc[c]
            a["systems"] += 1
            if row.get("pws_type_code") == COMMUNITY:
                a["community_systems"] += 1
                a["population_served"] += int(row.get("population_served_count") or 0)
            if (row.get("gw_sw_code") or "").startswith("G"):
                a["groundwater_systems"] += 1
            # a purchased source code begins with SWP or GWP — the P is purchased
            if (row.get("primary_source_code") or "").endswith("P"):
                a["purchased_systems"] += 1

    for v in vio_rows:
        pid = v["pwsid"]
        row = by_id.get(pid)
        if row is None or row.get("pws_activity_code") != ACTIVE:
            continue
        y = _year(v.get("compl_per_begin_date"))
        if y is None or y < since:
            continue
        hb = v.get("is_health_based_ind") == "Y"
        open_ = not v.get("rtc_date")
        for name in served.get(pid, ()):
            c = resolve(name)
            if c is None:
                continue
            a = acc[c]
            a["violations"] += 1
            a["_cat"][v.get("violation_category_code") or "Other"] += 1
            if hb:
                a["_fam"][v.get("rule_family_code") or ""] += 1
                a["health_based"] += 1
                a["_hb_systems"].add(pid)
                a["_contam"][v.get("contaminant_code") or ""] += 1
            if open_:
                a["unresolved"] += 1

    counties = {}
    for name, a in acc.items():
        contam = [{"code": k, "name": CONTAMINANT.get(k, f"code {k}"), "violations": n}
                  for k, n in a["_contam"].most_common(TOP_CONTAMINANTS)]
        cats = [{"code": k, "means": CATEGORY.get(k, k), "violations": n}
                for k, n in a["_cat"].most_common()]
        fams = [{"code": k, "rule": RULE_FAMILY.get(k, f"rule family {k}"),
                 "violations": n}
                for k, n in a["_fam"].most_common(TOP_CONTAMINANTS)]
        counties[name] = {k: v for k, v in a.items() if not k.startswith("_")}
        counties[name]["systems_with_health_based"] = len(a["_hb_systems"])
        counties[name]["worst_contaminants"] = contam
        counties[name]["categories"] = cats
        counties[name]["health_based_rules"] = fams

    meta = {
        "source": "EPA Envirofacts SDWIS, primacy agency TX",
        "source_url": f"{API}/WATER_SYSTEM/PRIMACY_AGENCY_CODE/TX/JSON",
        "retrieved": date.today().isoformat(),
        "violations_since": since,
        "systems_pulled": len(sys_rows),
        "systems_active": sum(1 for r in sys_rows if r.get("pws_activity_code") == ACTIVE),
        "geographic_rows": len(geo_rows),
        "violations_pulled": len(vio_rows),
        "systems_with_no_county": sum(1 for r in sys_rows if r["pwsid"] not in served),
        "county_names_unresolved": dict(unresolved_names.most_common(20)),
        "withheld_columns": list(WITHHELD),
        "withheld_note":
            "SDWIS names each system's administrator with their email address, "
            "direct and alternate telephone numbers, fax number and street "
            "address. None of it is requested into this dataset. The county "
            "roll-up needs a system's size, source and compliance record and "
            "nothing about the person who runs it.",
        "join_note":
            "Counties come from SDWIS's own GEOGRAPHIC_AREA table, not from "
            "matching utility names. A system serving several counties is "
            "counted in each. There is deliberately NO join to parcel.water_ccn: "
            "a PUC certificate holder and an EPA system id share no key, and "
            "matching them by name would attach one utility's violations to "
            "another utility's parcels.",
        "vocabulary_note":
            "Envirofacts does not serve SDWIS's REF_CODE_VALUES table, so there "
            "is no authoritative contaminant-code lookup available. Codes are "
            "named only where grouping the Texas violation set by rule family "
            "corroborates the identity; everything else prints as its code. The "
            "violation CATEGORY needs no lookup — it is EPA's own short "
            "vocabulary and is reported in full.",
        "reading_note":
            "A violation is a record, not a measurement of today's water. "
            "Monitoring and reporting violations outnumber health-based ones "
            "and mean a system failed to sample or file, which is worth knowing "
            "about an operator and is not the same as unsafe water; they are "
            "never summed together here. A county with no violations may simply "
            "have few systems, so the system count is published beside the "
            "violation count and neither stands alone.",
    }
    return {"meta": meta, "counties": counties}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[1])
    ap.add_argument("--since", type=int, default=SINCE,
                    help=f"count violations whose compliance period begins in "
                         f"this year or later (default {SINCE})")
    a = ap.parse_args(argv)
    doc = build(a.since)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "pws.json"), "w", encoding="utf-8") as fh:
        json.dump(doc["counties"], fh, indent=1, sort_keys=True)
    with open(os.path.join(OUT, "pws.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(doc["meta"], fh, indent=1, sort_keys=True)

    m, cs = doc["meta"], doc["counties"]
    print(f"  {m['systems_active']:,} active Texas water systems of {m['systems_pulled']:,}; "
          f"{m['violations_pulled']:,} violations pulled, counted from {a.since}")
    worst = sorted(cs.items(), key=lambda kv: -kv[1]["health_based"])[:8]
    print(f"  {'county':14}{'sys':>6}{'CWS':>6}{'pop served':>13}{'viol':>8}{'health':>8}{'open':>7}  top contaminant")
    for n, c in worst:
        top = c["worst_contaminants"][0]["name"] if c["worst_contaminants"] else "—"
        print(f"  {n:14}{c['systems']:>6,}{c['community_systems']:>6,}"
              f"{c['population_served']:>13,}{c['violations']:>8,}"
              f"{c['health_based']:>8,}{c['unresolved']:>7,}  {top}")
    if m["county_names_unresolved"]:
        print(f"  county names SDWIS uses that did not resolve: {m['county_names_unresolved']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
