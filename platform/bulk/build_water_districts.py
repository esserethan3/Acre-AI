#!/usr/bin/env python3
"""TCEQ's water district registry — every special-purpose water district the
agency maps, with its own district number → data/water/water_districts.json.

What. TCEQ publishes, on its public GIS server, the districts it regulates:
municipal utility districts, water control and improvement districts, fresh
water supply districts, special utility districts, irrigation, navigation,
drainage and levee districts, and the river and regional water authorities.
Each carries TCEQ's own DISTRICT_ID, a type code, the county TCEQ recorded, an
active/inactive status, a boundary accuracy class, and creation and
boundary-change dates.

Why it is worth holding. These are the entities that would actually serve a
site, and the DISTRICT_ID is a defensible identifier — districts are attached
by TCEQ's own number, never by name. It is also the roster of regional water
authorities, which is where a pumping-fee question starts.

WHAT THIS IS NOT, and the distinctions that survive here:
  - A district boundary is not a service commitment. Being inside a MUD says
    the district exists over the land, not that it will serve a project, has
    capacity, or has any water to sell.
  - This store holds NO capacity figure of any kind. Permitted capacity,
    installed capacity, actual production, committed demand and available
    headroom are five different quantities and none of them is here.
  - STATUS is TCEQ's; an inactive district is not a provider. The codes are
    kept as codes because TCEQ publishes no expansion of them (see below).
  - COUNTY is the single county TCEQ recorded on the feature. Districts cross
    county lines; this is not a statement of full extent.
  - Acreage is COGO_ACRES as the layer gives it, a boundary computation, not
    a service area or a developable area.

Two source-quality findings, recorded rather than cleaned away:

  1. THE TYPE CODES CONTAIN EVIDENT ERRORS, and they are not corrected here.
     TYPE=NYD has one member, "Caldwell County MUD 8". TYPE=GCD has one,
     "Harris Galveston Subsidence District" — a subsidence district, not a
     groundwater conservation district. TYPE=RD has two, both named Water
     Authority. Reassigning them would be inventing a classification TCEQ did
     not publish, so each record keeps the code the source gave it and the
     contradiction is reported in meta.type_codes.

     TCEQ's own renderer does group MD with MMD ("MD -> MMD/MD") and folds the
     trailing-space "MUD " into MUD, so those two groupings are applied and
     attributed to the renderer rather than assumed.

  2. TCEQ PUBLISHES NO EXPANSION OF THE ABBREVIATIONS. The service's legend
     labels each code with the code itself. So no expansion is stored: MUD is
     recorded as "MUD", not as "Municipal Utility District", however obvious
     that reading is. name_agreement in meta.type_codes measures how often a
     code's own members carry a corroborating word in their NAME, which is
     evidence about the coding, not a licence to expand it.

DISTRICT_ID is not unique per FEATURE: on 2026-11-07, 2,838 features carried
2,793 distinct ids (2,809 and 2,764 on 2026-09-17), because the layer repeats
some districts and splits others into parts.
Districts are therefore keyed by id with a feature count, and where the parts
disagree on acreage every distinct value is kept rather than summed — summing
would double-count a repeated row and understate nothing that is real.

Two features carry no DISTRICT_ID at all. They cannot be attached by
identifier and are listed separately instead of being given a made-up key.

Source (read 2026-09-17 and 2026-11-07):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/WaterDistricts/MapServer/0

Usage:
  python3 platform/bulk/build_water_districts.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP                                            # noqa: E402
import storeio                                                      # noqa: E402

VERSION = "water-districts-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "water_districts.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_water_districts")
LAYER = ("https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/"
         "WaterDistricts/MapServer/0")

# TCEQ's own renderer groups these; see the module docstring. Nothing else is
# regrouped, and no code is expanded into words TCEQ does not publish.
RENDER_GROUP = {"MD": "MMD/MD", "MMD": "MMD/MD"}
# A word in the district's NAME that corroborates its TYPE code. Used only to
# MEASURE how well the coding holds, never to reassign a record.
CORROBORATING = {
    "MUD": r"\bMUD\b|Municipal Utility", "WCID": r"\bWCID\b|Water Control",
    "MMD": r"\bMMD\b|Management District", "FWSD": r"\bFWSD\b|Fresh Water",
    "SUD": r"\bSUD\b|Special Utility", "DD": r"Drainage", "LID": r"\bLID\b|Levee",
    "WID": r"\bWID\b|Water Improvement", "RA": r"River Authority|Water Authority",
    "ID": r"Irrigation", "ND": r"Navigation",
}


def _s(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _code(v) -> str:
    """A coded field as the source meant it: whitespace and case are noise."""
    return _s(v).upper()


def _date(v) -> str | None:
    """Esri epoch milliseconds → ISO date. A zero or a negative is not a date."""
    if v in (None, ""):
        return None
    try:
        ms = int(v)
    except (TypeError, ValueError):
        return _s(v)[:10] or None
    if ms <= 0:
        return None
    try:
        return _dt.datetime.fromtimestamp(ms / 1000, _dt.timezone.utc).date().isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _acres(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, 2) if f > 0 else None


COUNTIES_GEOJSON = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


def _canonical_counties() -> list[str]:
    import json as _json
    with open(COUNTIES_GEOJSON, encoding="utf-8") as fh:
        return [f["properties"]["name"] for f in _json.load(fh)["features"]]


def _edits(a: str, b: str) -> int:
    """Levenshtein distance, small strings only."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def resolve_county(raw: str, district_name: str, canon: list[str],
                   canon_lower: dict) -> tuple[str | None, str | None]:
    """(canonical county, correction note).

    TCEQ's COUNTY field carries typos — 'Hidalog', 'Mongomery', 'Wallwe'. A typo
    is only corrected where the DISTRICT'S OWN NAME names the county, which is
    evidence inside the same record rather than a guess from spelling alone.
    Where nothing corroborates it the value is left unresolved and reported, so
    a plausible-looking fix never silently becomes a county assignment.
    """
    r = (raw or "").strip()
    if not r:
        return None, None
    hit = canon_lower.get(r.lower())
    if hit:
        return hit, None
    near = sorted(((_edits(r.lower(), c.lower()), c) for c in canon), key=lambda t: (t[0], t[1]))
    dist, cand = near[0]
    if dist > 2:
        return None, f"{r!r}: no county within two edits; left unresolved"
    if cand.lower() in (district_name or "").lower():
        return cand, f"{r!r} -> {cand!r}: the district's own name says {cand}"
    return None, (f"{r!r}: nearest county is {cand!r} ({dist} edit(s)) but the district's name "
                  f"does not corroborate it, so it is left unresolved")


def collect(rows: list[dict]) -> tuple[dict, list]:
    """Features → {district_id: district}, plus the features that carry no id."""
    out: dict[str, dict] = {}
    unidentified = []
    for a in rows:
        did = _s(a.get("DISTRICT_ID"))
        rec = {"name": _s(a.get("NAME")), "type": _code(a.get("TYPE")),
               "county": _s(a.get("COUNTY")), "status": _code(a.get("STATUS")),
               "accuracy": _code(a.get("ACCURACY")), "acres": _acres(a.get("COGO_ACRES")),
               "created": _date(a.get("CREATION_DATE")),
               "boundary_changed": _date(a.get("BNDRY_CHANGE")),
               "updated": _date(a.get("UPDATED")), "fips": _s(a.get("FIPS"))}
        if not did:
            unidentified.append(rec)
            continue
        d = out.setdefault(did, {"district_id": did, "name": rec["name"], "type": rec["type"],
                                 "type_group": RENDER_GROUP.get(rec["type"], rec["type"]),
                                 "counties": [], "status": rec["status"],
                                 "accuracy": [], "acres_distinct": [], "features": 0,
                                 "created": rec["created"], "boundary_changed": rec["boundary_changed"],
                                 "updated": rec["updated"], "fips": []})
        d["features"] += 1
        for key, val in (("counties", rec["county"]), ("accuracy", rec["accuracy"]), ("fips", rec["fips"])):
            if val and val not in d[key]:
                d[key].append(val)
        if rec["acres"] is not None and rec["acres"] not in d["acres_distinct"]:
            d["acres_distinct"].append(rec["acres"])
        # Keep the latest date any of the district's features carries.
        for key in ("created", "boundary_changed", "updated"):
            if rec[key] and (not d[key] or rec[key] > d[key]):
                d[key] = rec[key]
    canon = _canonical_counties()
    canon_lower = {c.lower(): c for c in canon}
    notes: list[str] = []
    for d in out.values():
        resolved = []
        for c in d["counties"]:
            hit, note = resolve_county(c, d["name"], canon, canon_lower)
            if hit and hit not in resolved:
                resolved.append(hit)
            if note and note not in notes:
                notes.append(note)
        d["counties_resolved"] = sorted(resolved)
        d["counties"].sort()
        d["acres_distinct"].sort()
        # One distinct value is the district's acreage; more than one means the
        # layer's parts disagree and the store refuses to pick between them.
        d["acres"] = d["acres_distinct"][0] if len(d["acres_distinct"]) == 1 else None
    collect.county_notes = sorted(notes)                            # noqa: B010
    return out, unidentified


def type_report(rows: list[dict]) -> dict:
    """Per type code: how many, how TCEQ renders it, and how often the members'
    own names corroborate the code. Evidence about the coding, not a legend."""
    rep: dict[str, dict] = {}
    for a in rows:
        t = _code(a.get("TYPE"))
        r = rep.setdefault(t, {"features": 0, "render_group": RENDER_GROUP.get(t, t),
                               "name_agrees": None, "examples": []})
        r["features"] += 1
        if len(r["examples"]) < 3:
            r["examples"].append(_s(a.get("NAME")))
    for t, r in rep.items():
        pat = CORROBORATING.get(t)
        if not pat:
            continue
        members = [a for a in rows if _code(a.get("TYPE")) == t]
        ok = sum(1 for a in members if re.search(pat, _s(a.get("NAME")), re.I))
        r["name_agrees"] = round(ok / len(members), 3) if members else None
    return dict(sorted(rep.items(), key=lambda kv: -kv[1]["features"]))


def by_county(districts: dict) -> dict:
    out: dict[str, dict] = {}
    for d in districts.values():
        for c in d.get("counties_resolved") or []:
            e = out.setdefault(c, {"districts": 0, "active": 0, "by_type": {}})
            e["districts"] += 1
            if d["status"] == "A":
                e["active"] += 1
            e["by_type"][d["type_group"]] = e["by_type"].get(d["type_group"], 0) + 1
    return dict(sorted(out.items()))


def build(do_download: bool) -> dict:
    feats = AP.pull(LAYER, RAW_DIR, do_download, out_fields="*", page=2000, geometry=False)
    rows = [f.get("attributes") or {} for f in feats]
    districts, unidentified = collect(rows)
    counties = by_county(districts)
    statuses: dict[str, int] = {}
    for d in districts.values():
        statuses[d["status"]] = statuses.get(d["status"], 0) + 1
    return {
        "meta": {
            "version": VERSION,
            "retrieved": _dt.date.today().isoformat(),
            "source_url": LAYER,
            "service_description": ("Local MXD used to publish map service for the "
                                    "ArcGIS Online Water Districts Viewer (TCEQ's own wording)"),
            "features": len(rows),
            "districts": len(districts),
            "unidentified_features": len(unidentified),
            "counties_with_a_district": len(counties),
            "counties_in_texas": 254,
            "status_counts": dict(sorted(statuses.items())),
            "county_spelling": {
                "why": ("TCEQ's COUNTY field carries typos. A typo is corrected only where the "
                        "district's OWN NAME names the county — evidence inside the same record. "
                        "Where nothing corroborates it the value is left unresolved rather than "
                        "assigned to the nearest-looking county."),
                "notes": getattr(collect, "county_notes", []),
            },
            "type_codes": type_report(rows),
            "geometry": ("not acquired in this pass — attributes only. The registry answers "
                         "which districts exist and where TCEQ records them; deciding whether a "
                         "PARCEL falls inside one needs the polygons, which is a separate and "
                         "much larger acquisition"),
            "identifier": ("TCEQ DISTRICT_ID. Districts are keyed by it and never matched by name. "
                           "It is unique per DISTRICT but not per FEATURE: the layer repeats some "
                           "districts and splits others, so each district carries a feature count"),
            "limitations": [
                "A district boundary is not a service commitment, and nothing here says a "
                "district will serve a site or has water to sell.",
                "No capacity figure of any kind is in this store. Permitted capacity, installed "
                "capacity, actual production, committed demand and available headroom are five "
                "different quantities and none of them is here.",
                "COUNTY is the single county TCEQ recorded on the feature; districts cross county "
                "lines and this is not a statement of full extent.",
                "TCEQ publishes no expansion of the type abbreviations — the service legend labels "
                "each code with the code — so none is stored. MUD is recorded as MUD.",
                "The type codes contain evident errors which are NOT corrected here: NYD's only "
                "member is named MUD 8, GCD's only member is a subsidence district, and both of "
                "RD's are named Water Authority. Each keeps the code the source gave it.",
                "Acreage is the layer's COGO_ACRES boundary computation, not a service or "
                "developable area. Where a district's features disagree, every distinct value is "
                "kept and none is chosen.",
                "68 of the 254 counties have no district in this layer. That is an answer — most "
                "of rural Texas has no special-purpose water district — not missing data.",
            ],
        },
        "districts": dict(sorted(districts.items())),
        "unidentified": unidentified,
        "by_county": counties,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-download", action="store_true",
                    help="use only pages already cached under data/water/raw/")
    args = ap.parse_args()
    store = build(not args.no_download)
    storeio.write_json(OUT_PATH, store, indent=1, sort_keys=False)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['districts']} districts from {m['features']} features, "
          f"{m['unidentified_features']} without an id, "
          f"{m['counties_with_a_district']} of 254 counties")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
