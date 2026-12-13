#!/usr/bin/env python3
"""TCEQ's reported sanitary sewer overflows — where collection systems have
spilled, why, and how much was reported → data/water/sso.json.

What. TCEQ publishes every sanitary sewer overflow reported to it since
September 2010 on the Texas open data portal: the regulated entity and its TCEQ
RN number, the county, the material, a reported amount and its unit, start, end
and received dates, the source (manhole, line, lift station), the cause, the
receiving water body, and the incident's status.

WHAT IS READ OF IT, FROM 2026-12-12. Seven fields and no other (FIELDS, below):
the incident's number, its county, cause, amount, unit and start date, and the
entity's RN number. The entity's name is not asked for and no entity is named
in the store: an entity is its RN number, TCEQ's own identifier, and nothing
this store is read for needs more. The dataset's "source" field, free text that
holds street addresses, is not asked for either. Until that day every field of
every row was downloaded, and the store kept each entity's name.

AN INCIDENT IS COUNTED ONCE. The portal repeats some incidents on two rows (89
incident numbers on 2026-12-12, most of them from 2025). Rows that share an
incident number and agree in every field read are one report and are kept once;
rows that share a number and differ are kept apart, as the two reports they may
be, and counted in the meta. Until that day a repeated row was a second
incident, and its gallons were added twice.

THE FETCH KEEPS THE NETWORK RULE. Each page is one query under the rule
(netrule.py, through the portal client the permit builders use): a reset, a
timeout, a rate limit or a server error is tried again, three times at most,
and a 403 or 407 never. The pages are asked in the portal's own row order,
which no change to a row reorders, and the rows read are held to the portal's
own count, taken before the first page and after the last: the portal states
no length, so a page it ended early would otherwise read as whole. A download
replaces the rows kept from the one before; nothing kept is read in its place.

WHY IT IS HERE, AND THE ONE THING IT CAN HONESTLY SAY ABOUT CAPACITY. A site
that needs wastewater service is served by a collection system, and a
collection system that surcharges in wet weather has a problem no site plan
fixes. But MOST OVERFLOWS SAY NOTHING ABOUT CAPACITY. A grease blockage is a
maintenance failure; a line break is an asset failure; a power outage is a
power failure. Only INFILTRATION AND INFLOW — rainwater and groundwater
entering the pipes and filling them — is a hydraulic-capacity story, and it is
the minority cause. So causes are classified and counted apart, and the
capacity-related count is NEVER the total.

WHAT IT IS NOT. Not a capacity figure: nothing here states a system's permitted
or available treatment or conveyance capacity, and no count converts into
gallons per day a new connection could get. Not a compliance finding: an
overflow is an event the operator reported, not a violation established against
them, and enforcement lives in the TCEQ enforcement store. Not a measurement:
the amount is the reporter's own estimate. Not a parcel finding: these records
carry no coordinates, so this is county and operator context and can never
become a statement about a particular tract.

REPORTED VOLUMES ARE NOT ALL VOLUMES. 53,860 of the incidents are reported in
GALLONS, and those are the only ones summed. The rest are reported in barrels,
cubic yards, pounds or opacity, or carry no unit at all. Pounds and opacity are
not volumes in any unit, and a barrel is ambiguous without knowing whose
barrel; none is converted and all are counted and reported separately. A
gallons total is therefore a floor under what was reported, not a total of
everything that spilled.

ABSENCE IS NOT ZERO. 215 of the 254 counties appear. A county that does not
appear has no overflow REPORTED IN THIS FEED, which is not the same as having
none: a county with no TCEQ-regulated collection system has nothing to report,
and so does one whose systems did not report.

Source (read 2026-09-17):
  https://data.texas.gov/resource/8kc5-95uk.json
  "Texas Commission on Environmental Quality - Sanitary Sewer Overflows (SSO)"

Usage:
  python3 platform/bulk/build_sso.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
from build_water_conservation import canonical_counties  # noqa: E402
from build_wq_permits import soda  # noqa: E402  the same portal and client

VERSION = "sso-2"
DATASET_ID = "8kc5-95uk"
SOURCE = f"https://data.texas.gov/resource/{DATASET_ID}.json"
DATASET = "Texas Commission on Environmental Quality - Sanitary Sewer Overflows (SSO)"
OUT = os.path.join(ROOT, "data", "water", "sso.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "sso")
ROWS = os.path.join(RAW, "rows.json")
PAGE = 20000
# What is asked of a row, and nothing else is: the name of an entity and the free-text "source" field never leave the
# portal (the module docstring).
FIELDS = ("incident_number", "county", "cause", "amount", "amount_unit", "start_date", "regulated_entity_number")

# The only unit that is a volume this store will add up. Everything else is kept
# as the source wrote it and counted apart — see the module docstring.
SUMMABLE_UNIT = "GALLONS"

# TCEQ's own cause vocabulary, grouped by WHAT THE CAUSE IMPLIES. The grouping is
# the whole point of the store: only the first class is about hydraulic capacity,
# and lumping the others in with it would turn a grease problem into a reason to
# doubt a system's ability to serve a new load.
CAUSE_CLASS = {
    "INFILTRATION AND INFLOW": "CAPACITY_WET_WEATHER",
    "LINE BLOCKAGE (NON-GREASE)": "BLOCKAGE",
    "GREASE BLOCKAGE": "BLOCKAGE",
    "EQUIPMENT FAILURE": "EQUIPMENT_OR_POWER",
    "POWER OUTAGE": "EQUIPMENT_OR_POWER",
    "LINE BREAK": "ASSET_FAILURE",
    "CORROSION": "ASSET_FAILURE",
    "ACT OF GOD": "EXTERNAL",
    "VANDALISM": "EXTERNAL",
    "HUMAN ERROR": "OPERATOR",
    "INTENTIONAL DISCHARGE": "OPERATOR",
    "CONTINUOUS RELEASE": "OTHER_OR_UNSTATED",
    "OTHER": "OTHER_OR_UNSTATED",
    "UNKNOWN": "OTHER_OR_UNSTATED",
}
CLASS_MEANING = {
    "CAPACITY_WET_WEATHER": ("rainwater and groundwater entering the pipes and filling them. THE ONLY CLASS HERE "
                             "that is about hydraulic capacity, and still not a capacity figure"),
    "BLOCKAGE": "something stopping the flow — grease or another obstruction. A maintenance failure, not a capacity one",
    "EQUIPMENT_OR_POWER": "a pump, a lift station or its power failed. Says nothing about the size of the system",
    "ASSET_FAILURE": "the pipe itself broke or corroded through",
    "EXTERNAL": "weather damage or vandalism — caused from outside the system",
    "OPERATOR": "a person's action or error",
    "OTHER_OR_UNSTATED": "TCEQ's own 'Other' or 'Unknown', or a record with no cause given at all",
}


def fetch(download: bool = True) -> list[dict]:
    """Every row's read fields. A download asks the portal afresh, page by page in the portal's own row order, holds
    the rows read to the portal's count before and after, and only then keeps them in place of the last download's.
    With no download the rows kept last time are read, and none where nothing is kept."""
    if not download:
        if not os.path.exists(ROWS):
            return []
        with open(ROWS, encoding="utf-8") as fh:
            return json.load(fh)
    before = netrule.portal_count(soda, DATASET_ID, {})
    rows: list[dict] = []
    while True:
        page = soda(DATASET_ID, {"$select": ",".join(FIELDS), "$order": ":id", "$limit": PAGE,
                                 "$offset": len(rows)})
        rows.extend(page)
        if len(page) < PAGE:
            break
    after = netrule.portal_count(soda, DATASET_ID, {})
    if before != after:
        raise RuntimeError(f"{DATASET_ID}: the portal counted {before:,} rows before the read and {after:,} after it: "
                           "the dataset changed while it was read; nothing is written")
    netrule.counted(len(rows), after, DATASET_ID)
    os.makedirs(RAW, exist_ok=True)
    with open(ROWS + ".part", "w", encoding="utf-8") as fh:
        json.dump(rows, fh, separators=(",", ":"))
    os.replace(ROWS + ".part", ROWS)
    return rows


def _amount(row: dict) -> tuple[float | None, str | None]:
    """The reported amount and the unit it was reported in, unconverted."""
    unit = (row.get("amount_unit") or "").strip().upper() or None
    raw = (row.get("amount") or "").strip()
    try:
        val = float(raw) if raw else None
    except ValueError:
        val = None
    return val, unit


def reports(rows: list[dict]) -> tuple[list[dict], int, int]:
    """(the rows as reports, the rows left out as repeats, the incident numbers on reports that differ). Rows that share
    an incident number and agree in every field read are one report, kept once. Rows that share a number and differ
    are kept apart. A row with no incident number is kept as it is."""
    kept: list[dict] = []
    seen: set[tuple] = set()
    count: dict[str, int] = {}
    repeats = 0
    for r in rows:
        num = (r.get("incident_number") or "").strip()
        if num:
            val, unit = _amount(r)
            key = (num, " ".join((r.get("county") or "").split()).lower(), (r.get("cause") or "").strip().upper(), val,
                   unit, (r.get("start_date") or "")[:10], (r.get("regulated_entity_number") or "").strip())
            if key in seen:
                repeats += 1
                continue
            seen.add(key)
            count[num] = count.get(num, 0) + 1
        kept.append(r)
    return kept, repeats, sum(1 for n in count.values() if n > 1)


def build(download: bool = True, out_path: str = OUT) -> dict:
    at_source = fetch(download)
    if not at_source:
        raise RuntimeError("no rows to build from: nothing was downloaded and nothing is kept; nothing is written")
    rows, repeats, differing = reports(at_source)
    canon = canonical_counties()
    spelling = {"resolved_by_case": 0, "exact": 0, "unmatched": {}}
    counties: dict[str, dict] = {}
    entities: dict[str, dict] = {}
    unit_counts: dict[str, int] = {}
    cause_counts: dict[str, int] = {}
    no_county = 0

    def blank(name):
        return {"county": name, "incidents": 0, "gallons_reported": 0.0,
                "incidents_reported_in_gallons": 0, "incidents_without_a_gallons_amount": 0,
                "by_cause_class": {}, "entities": set(),
                "first_incident": None, "last_incident": None}

    for r in rows:
        raw_county = " ".join((r.get("county") or "").split())
        key = raw_county.lower()
        if not raw_county:
            no_county += 1
            name = None
        elif key in canon:
            name = canon[key]
            if name == raw_county:
                spelling["exact"] += 1
            else:
                spelling["resolved_by_case"] += 1
        else:
            name = None
            spelling["unmatched"][raw_county] = spelling["unmatched"].get(raw_county, 0) + 1

        cause = (r.get("cause") or "").strip().upper() or None
        cls = CAUSE_CLASS.get(cause or "", "OTHER_OR_UNSTATED")
        cause_counts[cause or "(none given)"] = cause_counts.get(cause or "(none given)", 0) + 1
        val, unit = _amount(r)
        unit_counts[unit or "(none given)"] = unit_counts.get(unit or "(none given)", 0) + 1
        gallons = val if (unit == SUMMABLE_UNIT and val is not None) else None
        start = (r.get("start_date") or "")[:10] or None

        for bucket, bkey in ((counties, name), (entities, r.get("regulated_entity_number"))):
            if not bkey:
                continue
            rec = bucket.get(bkey)
            if rec is None:
                rec = blank(bkey)
                if bucket is entities:
                    rec = {"rn": bkey, "counties": set(), "incidents": 0,
                           "gallons_reported": 0.0, "incidents_reported_in_gallons": 0,
                           "incidents_without_a_gallons_amount": 0, "by_cause_class": {},
                           "first_incident": None, "last_incident": None}
                bucket[bkey] = rec
            rec["incidents"] += 1
            rec["by_cause_class"][cls] = rec["by_cause_class"].get(cls, 0) + 1
            if gallons is None:
                rec["incidents_without_a_gallons_amount"] += 1
            else:
                rec["gallons_reported"] += gallons
                rec["incidents_reported_in_gallons"] += 1
            if start:
                if not rec["first_incident"] or start < rec["first_incident"]:
                    rec["first_incident"] = start
                if not rec["last_incident"] or start > rec["last_incident"]:
                    rec["last_incident"] = start
            if bucket is counties and r.get("regulated_entity_number"):
                rec["entities"].add(r["regulated_entity_number"])
            elif bucket is entities and name:
                rec["counties"].add(name)

    for rec in counties.values():
        rec["entities_reporting"] = len(rec.pop("entities"))
        rec["gallons_reported"] = round(rec["gallons_reported"], 1)
        rec["capacity_related_incidents"] = rec["by_cause_class"].get("CAPACITY_WET_WEATHER", 0)
    for rec in entities.values():
        rec["counties"] = sorted(rec["counties"])
        rec["gallons_reported"] = round(rec["gallons_reported"], 1)
        rec["capacity_related_incidents"] = rec["by_cause_class"].get("CAPACITY_WET_WEATHER", 0)

    gallons_rows = sum(1 for r in rows if (r.get("amount_unit") or "").strip().upper() == SUMMABLE_UNIT)
    meta = {
        "version": VERSION, "retrieved": _dt.date.today().isoformat(),
        "source": SOURCE, "dataset": DATASET,
        "fields_read": list(FIELDS),
        "rows_at_the_source": len(at_source),
        "rows_repeating_a_report": repeats,
        "incident_numbers_on_reports_that_differ": differing,
        "incidents": len(rows),
        "counties_with_a_reported_overflow": len(counties),
        "counties_in_texas": len(canon),
        "entities_reporting": len(entities),
        "period": {"first": min((r.get("start_date") or "")[:10] for r in rows if r.get("start_date")),
                   "last": max((r.get("start_date") or "")[:10] for r in rows if r.get("start_date"))},
        "county_spelling": spelling,
        "records_with_no_county": no_county,
        "reported_units": dict(sorted(unit_counts.items(), key=lambda kv: -kv[1])),
        "incidents_reported_in_gallons": gallons_rows,
        "incidents_not_reported_in_gallons": len(rows) - gallons_rows,
        "causes_as_published": dict(sorted(cause_counts.items(), key=lambda kv: -kv[1])),
        "cause_classes": CLASS_MEANING,
        "limitations": [
            "AN OVERFLOW IS NOT A CAPACITY FIGURE. Nothing here states any system's permitted or available "
            "treatment or conveyance capacity, and no count of incidents converts into a volume a new connection "
            "could be served. Whether a system can serve a project is a question for its operator.",
            "ONLY ONE CAUSE CLASS IS ABOUT CAPACITY. Infiltration and inflow is rainwater and groundwater filling "
            "the pipes; a grease blockage, a broken line and a power outage are not capacity problems. "
            "capacity_related_incidents counts the first only and is always smaller than incidents.",
            "AN INCIDENT IS A REPORT, NOT A FINDING. These are overflows operators reported to TCEQ. A reported "
            "overflow is not a violation established against anyone, and no enforcement outcome is recorded here.",
            "THE AMOUNT IS THE REPORTER'S ESTIMATE, not a measurement, and gallons_reported sums only the "
            f"{gallons_rows} incidents reported in gallons. The rest are in barrels, cubic yards, pounds or opacity "
            "or carry no unit; pounds and opacity are not volumes at all. Nothing is converted, so a gallons total "
            "is a floor under what was reported, not a total of what spilled.",
            "ABSENCE IS NOT ZERO. A county missing from this store has no overflow reported in this feed. A county "
            "with no TCEQ-regulated collection system has nothing to report, and so has one whose systems did not.",
            "THERE ARE NO COORDINATES. Every record is attached to a county and to the reporting entity's TCEQ RN "
            "number and to nothing finer. This is county and operator context and must not become a statement "
            "about any particular tract.",
            "A ROW IS NOT ALWAYS AN INCIDENT. The portal repeats some incidents on two rows. Rows that share an "
            "incident number and agree in every field read here are one report and are counted once "
            f"({repeats} rows were left out as repeats). Rows that share a number and differ are counted apart "
            f"({differing} incident numbers), since nothing in the feed says which of the two stands.",
            "NO ENTITY IS NAMED. An entity is its TCEQ RN number: its name is not read from the portal, and neither "
            "is the feed's free-text source field, which holds street addresses.",
        ],
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "counties": counties, "entities": entities}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="parse cached pages only")
    a = ap.parse_args(argv)
    m = build(download=not a.no_download)
    print(f"{m['incidents']} overflows, {m['entities_reporting']} entities, "
          f"{m['counties_with_a_reported_overflow']} of {m['counties_in_texas']} counties "
          f"({m['period']['first']}..{m['period']['last']}) → {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
