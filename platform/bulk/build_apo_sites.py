#!/usr/bin/env python3
"""
build_apo_sites — TCEQ's register of aggregate production operations, from TCEQ's own dataset on the Texas Open Data
Portal:

    python3 platform/bulk/build_apo_sites.py

    data/water/apo_sites.json      one record per registration, keyed by TCEQ's APO registration number

WHAT. TCEQ's "Aggregate Production Operations" (data.texas.gov, 9ixa-7k3m) lists the quarries and pits registered under
30 TAC chapter 342. In TCEQ's words, "Owners/operators of quarries, sand pits, gravel pits, or other aggregate production
operations (APO) in Texas must register", one registration for "each location where you remove or extract aggregate from
the ground", aggregates being "any commonly recognized construction material such as dimension stone, crushed and broken
limestone, crushed and broken granite, other types of crushed and broken stone, construction sand and gravel, industrial
sand, dirt, soil, or caliche". The rule requires a commercial operation to register and renew each year, to pay the
registration fee, to "undergo inspection every three years" and to cancel its registration when operations cease. Each
row is one registration: its number, its status, the regulated entity's number, the county, the site's coordinates, the
nearest city, the current registration's start and expiry, the last application's kind, status and dates, the materials
produced and the acres disturbed.

WHO NEED NOT REGISTER, in TCEQ's list (its "How to Register" page, read 2026-11-10): an operation whose aggregate all
goes to a lime kiln, or to cement or lightweight aggregate, on site or at a related site the operator controls,
"exclusively in a public works project of a state agency or local government", "as fill or for other construction
purposes on site or at an adjacent site", or to build a landfill; one whose primary purpose "is not for commercial
sale"; specialty or terrazzo stone for decorative use on up to five acres; clay or shale for ceramics and brick. A plant
that only processes aggregate has not needed a registration since 2016-09-01. So a caliche pit dug for a lease's own
pads and roads, or a county's own pit, need not be on the list.

WHY. Beside the parcel, a working quarry or pit is among the first things a buyer asks about: blasting, dust, noise,
trucks and dewatering. The mineral_sites line reads USGS's MRDS, a historical inventory whose systematic updates stopped
in 2011; this is the register of the operations working now. In oil country the same list holds the pits that sell
caliche for pads and roads and the industrial sand mines in and near the Permian Basin.

KEPT: the registration number, the status, the regulated-entity number (RN), the county, the coordinates as published (a
row at 0, 0 or outside Texas has no location and is kept without one), how far the point lies outside the county its own
record names (countyplace.py; a reader never measures from a point more than a mile out), the nearest city, the current
registration's start and expiry dates, the last application's kind, status, submission and status dates, the materials
in TCEQ's words (lower case, each once) and the acres disturbed.
NOT KEPT: the customer and its number, the regulated entity's and the site's names, the site's address and location
description, the ZIP code, the owning or operating organization and its mailing address. A pit's operator can be a
person, and no person's name or address is stored.

The rows read are held to the portal's own count (the portal sends no length), and the dataset's own last update is read
from the portal's record for it. A registration listed twice with the same values is kept once and counted in the meta;
listed twice with different values, or a number that is not AP and seven digits, or fewer than MIN_SITES registrations,
stops the build and nothing is written. Queries follow the network rule: a 403 or 407 is refused at once and never
retried.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import ssl
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import countyplace                                                 # noqa: E402
import netrule                                                     # noqa: E402
import storeio                                                     # noqa: E402
from build_wq_permits import _CA, HOST, UA, soda                   # noqa: E402  the same portal and client

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "apo_sites.json")
DATASET = "9ixa-7k3m"
PAGE_URL = f"{HOST}/d/{DATASET}"
RULE_URL = ("https://www.tceq.texas.gov/permitting/registration/aggregates/"
            "aggregate-production-operations-how-to-register")
FIELDS = ("registration", "registration_status", "regulated_number", "county", "site_latitude", "site_longitude", "city",
          "registration_start_date", "current_expiration_date", "last_application_type", "last_applicaiton_status",
          "last_application_submitted", "last_application_status_date", "material_type", "area_disturbed")
MIN_SITES = 900                   # 1,064 on 2026-11-10
_NUMBER = re.compile(r"^AP\d{7}$")
# The materials the dataset names, in TCEQ's words; one it does not name yet is kept as written and listed in the meta.
MATERIALS = ("limestone", "granite", "caliche", "sand", "gravel", "soil", "other")


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _xy(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if abs(x) > 1e-9 else None


def _day(v) -> str | None:
    s = _s(v)
    return s[:10] if re.match(r"^\d{4}-\d\d-\d\d", s) else None


def materials(v) -> list:
    """TCEQ's material_type ("GRAVEL; GRAVEL; SAND") as its materials in lower case, each once, in the dataset's order."""
    out: list = []
    for m in str(v or "").split(";"):
        m = " ".join(m.split()).lower()
        if m and m not in out:
            out.append(m)
    return out


def record(row: dict) -> dict:
    """One portal row as the store keeps it, before its county test; RuntimeError on a registration number that is not
    AP and seven digits."""
    num = _s(row.get("registration")).upper()
    if not _NUMBER.match(num):
        raise RuntimeError(f"a registration number that is not AP and seven digits: {num!r}; nothing is written")
    lat, lon = _xy(row.get("site_latitude")), _xy(row.get("site_longitude"))
    if lat is None or lon is None or not (25.0 < lat < 37.0 and -107.0 < lon < -93.0):
        lat = lon = None
    try:
        acres = float(row["area_disturbed"]) if row.get("area_disturbed") not in (None, "") else None
    except (TypeError, ValueError):
        acres = None
    return {"registration": num, "status": _s(row.get("registration_status")).upper() or None,
            "rn": _s(row.get("regulated_number")).upper() or None, "county": _s(row.get("county")).title() or None,
            "lat": lat, "lon": lon, "off_county_mi": None, "city": _s(row.get("city")).title() or None,
            "registered": _day(row.get("registration_start_date")), "expires": _day(row.get("current_expiration_date")),
            "last_application": {"kind": _s(row.get("last_application_type")).lower() or None,
                                 "status": _s(row.get("last_applicaiton_status")).lower() or None,
                                 "submitted": _day(row.get("last_application_submitted")),
                                 "status_date": _day(row.get("last_application_status_date"))},
            "materials": materials(row.get("material_type")), "acres_disturbed": acres}


def view_meta() -> dict:
    """The portal's record for the dataset: its name, its rows' last update (UTC day) and its stated update frequency."""
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)

    def once() -> dict:
        req = urllib.request.Request(f"{HOST}/api/views/{DATASET}.json", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    v = netrule.retry(once, f"the portal's record for {DATASET}")
    ts = v.get("rowsUpdatedAt")
    pub = ((v.get("metadata") or {}).get("custom_fields") or {}).get("Publishing Information") or {}
    return {"name": v.get("name"),
            "rows_updated": _dt.datetime.fromtimestamp(ts, _dt.timezone.utc).date().isoformat() if ts else None,
            "update_frequency": pub.get("Update Frequency")}


def build() -> dict:
    view = view_meta()
    rows = soda(DATASET, {"$select": ",".join(FIELDS), "$order": "registration", "$limit": 50000})
    netrule.counted(len(rows), netrule.portal_count(soda, DATASET, {}), DATASET)   # the portal sends no length
    recs: dict[str, dict] = {}
    repeats: dict[str, int] = {}
    for row in rows:
        r = record(row)
        held = recs.get(r["registration"])
        if held is None:
            recs[r["registration"]] = r
        elif held == r:
            repeats[r["registration"]] = repeats.get(r["registration"], 0) + 1
        else:
            raise RuntimeError(f"{r['registration']} is listed twice with different values; nothing is written")
    if len(recs) < MIN_SITES:
        raise RuntimeError(f"the dataset holds {len(recs)} registrations, fewer than {MIN_SITES}; nothing is written")
    off = countyplace.miles_outside()
    for r in recs.values():
        if r["lat"] is not None and r["county"]:
            r["off_county_mi"] = off(r["county"], r["lat"], r["lon"])
    out = sorted(recs.values(), key=lambda r: r["registration"])
    by_status: dict[str, int] = {}
    by_material: dict[str, int] = {}
    for r in out:
        by_status[r["status"] or "none"] = by_status.get(r["status"] or "none", 0) + 1
        for m in r["materials"]:
            by_material[m] = by_material.get(m, 0) + 1
    placed = [r for r in out if r["off_county_mi"] is not None and r["off_county_mi"] <= countyplace.CONFLICT_MI]
    active = [r for r in out if r["status"] == "ACTIVE"]
    return {
        "meta": {
            "version": "apo-sites-1",
            "retrieved": _dt.date.today().isoformat(),
            "source": PAGE_URL,
            "source_name": view.get("name") or "Texas Commission on Environmental Quality - Aggregate Production Operations",
            "rows_updated": view.get("rows_updated"),
            "update_frequency": view.get("update_frequency"),
            "rule": "30 TAC chapter 342 (Regulation of Certain Aggregate Production Operations)",
            "rule_page": RULE_URL,
            "rows_read": len(rows),
            "registrations": len(out),
            "listed_more_than_once": {"numbers": len(repeats), "extra_rows": sum(repeats.values())},
            "by_status": dict(sorted(by_status.items())),
            "by_material": dict(sorted(by_material.items(), key=lambda kv: (-kv[1], kv[0]))),
            "materials_the_dataset_has_not_named_before": sorted(set(by_material) - set(MATERIALS)),
            "acres_disturbed_active": round(sum(r["acres_disturbed"] or 0.0 for r in active), 1),
            "counties_with_an_active_registration": len({r["county"] for r in active if r["county"]}),
            "without_a_location": sum(1 for r in out if r["lat"] is None),
            "outside_own_county_over_1mi": sum(1 for r in out if r["off_county_mi"] is not None
                                               and r["off_county_mi"] > countyplace.CONFLICT_MI),
            "county_not_held": sum(1 for r in out if r["lat"] is not None and r["off_county_mi"] is None),
            "placed": len(placed),
            "kept": "registration number, status, RN, county, coordinates, miles outside the record's own county, nearest "
                    "city, the current registration's start and expiry, the last application's kind, status and dates, "
                    "the materials and the acres disturbed",
            "not_kept": "the customer and its number, the regulated entity's and the site's names, the site's address, "
                        "location description and ZIP, and the owning or operating organization and its mailing "
                        "address: a pit's operator can be a person",
            "note": "a registration to extract aggregate for sale, renewed each year and inspected every three years: not "
                    "a mining permit, a mineral right or a reserve, and the acres disturbed are the registrant's figure. "
                    "An operation whose aggregate is used on site or next door, only in public works, or not for sale "
                    "need not register, nor a plant that only processes. A point more than a mile outside the county its "
                    "own record names is kept and counted, never measured from",
        },
        "sites": out,
    }


def main() -> int:
    store = build()
    storeio.write_json(OUT_PATH, store)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['registrations']:,} registrations from {m['rows_read']:,} rows "
          f"({m['listed_more_than_once']['extra_rows']} repeats), by status {m['by_status']}, {m['placed']:,} placed, "
          f"{m['without_a_location']} without a location, {m['outside_own_county_over_1mi']} over a mile outside their "
          f"own county; the dataset's rows updated {m['rows_updated']}; materials not named before: "
          f"{m['materials_the_dataset_has_not_named_before'] or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
