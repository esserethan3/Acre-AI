"""The 25-tract pilot: Martin County tracts chosen by rule from the records, each with the reason it was chosen.

The master plan asks for 25 Martin County tracts with a representative mix: overlapping appraisal accounts,
conflicting acreage, incomplete title information, existing mineral activity, water development questions, surface
development constraints, multiple adjoining parcels and incomplete property matches. This picks them from what the
machine holds, by rules written here, so the same records always give the same 25:

  1. the researched tract (the dossier) first;
  2. its three nearest neighbours by centroid (adjacency itself needs outlines, which are not held);
  3. the three outlines carrying the most accounts;
  4. the three largest disagreements between drawn and roll acres, among tracts of 100 roll acres or more;
  5. three tracts with no document the archive links to them (incomplete title);
  6. three tracts linked only as candidates, never corroborated (incomplete property matches);
  7. the two tracts with the most Commission wells within a mile of the point, and the one with the fewest;
  8. three tracts over two major aquifers (water development questions);
  9. the University Lands and public-water capture-zone tracts first among surface constraints, then outlines in
     several pieces, to three.

Each rule takes tracts in a stable order (the figure, then the account number) and skips an outline already
chosen. A tract carries every category that applies to it, not only the one that chose it. Nothing is invented: a
category the records cannot fill is left short and says so.

    python3 platform/integration/pilot.py            # print the 25
    python3 platform/integration/pilot.py --write    # write data/integration/martin_pilot.json
"""
from __future__ import annotations

import collections
import datetime as _dt
import gzip
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MANIFEST = os.path.join(ROOT, "data", "integration", "martin_pilot.json")
RULES = "2026-12-18"
MILE_M = 1609.344
CATEGORIES = ("researched", "adjoining", "overlapping_accounts", "conflicting_acreage", "incomplete_title",
              "incomplete_match", "mineral_activity", "water_questions", "surface_constraints")

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(HERE))
    from integration import identity as I                                  # noqa: E402
    from integration.sources import acre_land as LAND                       # noqa: E402
    from integration.sources import acre_records as REC                     # noqa: E402
else:
    from . import identity as I
    from .sources import acre_land as LAND
    from .sources import acre_records as REC


def _dist(a: tuple, b: tuple) -> float:
    dy = (a[0] - b[0]) * 110540.0
    dx = (a[1] - b[1]) * 111320.0 * math.cos(math.radians(b[0]))
    return math.hypot(dx, dy)


def _link_counts(county: str) -> dict:
    out: dict = collections.defaultdict(collections.Counter)
    path = os.path.join(REC.RECORDS, REC._county(county), "links", "tracts.jsonl.gz")
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            o = json.loads(line)
            out[o.get("apn")][o.get("status")] += 1
    return out


def _wells_index(county: str) -> dict:
    fips = REC.county_fips(county) or ""
    with gzip.open(os.path.join(REC.WELLS, f"{fips[-3:]}.json.gz"), "rt", encoding="utf-8") as fh:
        rows = json.load(fh).get("wells") or []
    grid: dict = collections.defaultdict(list)
    for w in rows:
        for la, lo in ((w.get("lat"), w.get("lon")), (w.get("blat"), w.get("blon"))):
            if la is not None and lo is not None:
                grid[(int(la * 50), int(lo * 50))].append((la, lo, w.get("api")))
    return grid


def _wells_within(grid: dict, pt: tuple, radius: float = MILE_M) -> int:
    seen = set()
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            for la, lo, api in grid.get((int(pt[0] * 50) + i, int(pt[1] * 50) + j), ()):
                if _dist((la, lo), pt) <= radius:
                    seen.add(api)
    return len(seen)


def tracts(county: str = "Martin") -> list[dict]:
    """Every outline the inventory draws in the county, with the figures the rules read."""
    links = _link_counts(county)
    grid = _wells_index(county)
    ov = LAND._overlays()
    out = []
    for rows in sorted(REC.county_outlines(county), key=lambda g: g[0]["account"]):
        lat, lon = rows[0]["lat"], rows[0]["lon"]
        if lat is None or lon is None:
            continue
        accounts = [r["account"] for r in rows]
        c = collections.Counter()
        for a in accounts:
            c.update(links.get(a, {}))
        legal = sum(r["legal_acres"] or 0 for r in rows) or None
        drawn = rows[0]["polygon_acres"]
        aquifers = sorted({str(h.get("AQ_NAME")).title() for h in ov.hits(lat, lon, "aquifers") if h.get("AQ_NAME")})
        surface = sorted(layer for layer in ("university_lands", "capture_zones", "critical_habitat", "military",
                                             "npl_sites", "airport_boundaries", "collapse_structures")
                         if layer in ov.layer_names() and ov.hits(lat, lon, layer))
        out.append({"accounts": accounts, "point": [lat, lon], "roll_acres": legal, "drawn_acres": drawn,
                    "discrepancy_pct": (round(100.0 * (drawn - legal) / legal, 1) if legal and drawn else None),
                    "pieces": max(r["pieces"] for r in rows), "links": {k: c.get(k, 0) for k in REC.LINK_STATUSES},
                    "wells_within_a_mile": _wells_within(grid, (lat, lon)), "aquifers": aquifers,
                    "surface": surface, "tax_year": rows[0]["tax_year"]})
    return out


def _categories(t: dict, researched: set, near: dict) -> list[str]:
    cats = []
    if set(t["accounts"]) & researched:
        cats.append("researched")
    if t["accounts"][0] in near:
        cats.append("adjoining")
    if len(t["accounts"]) > 1:
        cats.append("overlapping_accounts")
    if t["discrepancy_pct"] is not None and abs(t["discrepancy_pct"]) >= 10:
        cats.append("conflicting_acreage")
    used = t["links"]["corroborated"] + t["links"]["candidate"]
    if used == 0:
        cats.append("incomplete_title")
    elif t["links"]["corroborated"] == 0:
        cats.append("incomplete_match")
    if t["wells_within_a_mile"]:
        cats.append("mineral_activity")
    if len(t["aquifers"]) > 1:
        cats.append("water_questions")
    if t["surface"] or t["pieces"] > 1:
        cats.append("surface_constraints")
    return cats


def select(county: str = "Martin", n: int = 25) -> dict:
    """The pilot's tracts, in the order the rules chose them."""
    all_t = tracts(county)
    researched = set()
    for did in REC.dossiers(county):
        researched |= {a["apn"] for a in REC.scope(county, did).get("accounts") or []}
    home = next((t for t in all_t if set(t["accounts"]) & researched), None)
    if home:        # the researched tract is the dossier's: its accounts and roll acres, not the inventory's
        for did in REC.dossiers(county):
            accts = REC.scope(county, did).get("accounts") or []
            if set(home["accounts"]) & {a["apn"] for a in accts}:
                home["accounts"] = sorted(a["apn"] for a in accts)
                home["roll_acres"] = round(sum(a.get("legal_acres") or 0 for a in accts), 2) or None
                if home["roll_acres"] and home["drawn_acres"]:
                    home["discrepancy_pct"] = round(100.0 * (home["drawn_acres"] - home["roll_acres"])
                                                    / home["roll_acres"], 1)
    chosen: list = []
    taken: set = set()
    short: dict = {}

    def take(rule: str, cands: list, k: int):
        got = 0
        for t in cands:
            if got == k or len(chosen) == n:
                break
            if t["accounts"][0] in taken:
                continue
            taken.add(t["accounts"][0])
            chosen.append({**t, "chosen_by": rule})
            got += 1
        if got < k:
            short[rule] = f"{got} of {k}: the records hold no more"

    if home:
        take("researched", [home], 1)
    near = {}
    if home:
        others = sorted((t for t in all_t if t is not home), key=lambda t: (_dist(t["point"], home["point"]),
                                                                              t["accounts"][0]))
        for t in others[:3]:
            near[t["accounts"][0]] = round(_dist(t["point"], home["point"]))
        take("adjoining", others[:3], 3)
    take("overlapping_accounts", sorted((t for t in all_t if len(t["accounts"]) > 1),
                                        key=lambda t: (-len(t["accounts"]), t["accounts"][0])), 3)
    take("conflicting_acreage", sorted((t for t in all_t if t["discrepancy_pct"] is not None
                                        and (t["roll_acres"] or 0) >= 100),
                                       key=lambda t: (-abs(t["discrepancy_pct"]), t["accounts"][0])), 3)
    take("incomplete_title", sorted((t for t in all_t if t["links"]["corroborated"] + t["links"]["candidate"] == 0),
                                    key=lambda t: (-(t["roll_acres"] or 0), t["accounts"][0])), 3)
    take("incomplete_match", sorted((t for t in all_t if t["links"]["corroborated"] == 0 and t["links"]["candidate"]),
                                    key=lambda t: (-(t["roll_acres"] or 0), t["accounts"][0])), 3)
    by_wells = sorted(all_t, key=lambda t: (-t["wells_within_a_mile"], t["accounts"][0]))
    take("mineral_activity", by_wells, 2)
    take("mineral_activity_fewest", sorted(all_t, key=lambda t: (t["wells_within_a_mile"], t["accounts"][0])), 1)
    take("water_questions", sorted((t for t in all_t if len(t["aquifers"]) > 1),
                                   key=lambda t: (-(t["roll_acres"] or 0), t["accounts"][0])), 3)
    take("surface_constraints", sorted((t for t in all_t if t["surface"] or t["pieces"] > 1),
                                       key=lambda t: (0 if t["surface"] else 1, -(t["roll_acres"] or 0),
                                                      t["accounts"][0])), n - len(chosen))
    fips = REC.county_fips(county)
    for t in chosen:
        t["categories"] = _categories(t, researched, near)
        if t["accounts"][0] in near:
            t["centroid_distance_to_researched_m"] = near[t["accounts"][0]]
        uid = None
        if set(t["accounts"]) & researched:
            for did in REC.dossiers(county):
                sc = REC.scope(county, did)
                if set(t["accounts"]) & {a["apn"] for a in sc.get("accounts") or []}:
                    s = sc.get("survey") or {}
                    uid = I.property_uid(I.survey_unit(sc.get("county_fips"), s.get("abstract"), s.get("block"),
                                                       s.get("section")))
        t["uid"] = uid or I.property_uid(county_fips=fips, cad_account=t["accounts"][0])
    covered = collections.Counter(c for t in chosen for c in t["categories"])
    return {"county": county.title(), "rules": RULES, "built": _dt.date.today().isoformat(), "tracts": chosen,
            "covered": {c: covered.get(c, 0) for c in CATEGORIES}, "short": short,
            "note": "chosen by rule from the records held here; nothing is invented, and a category the records "
                    "cannot fill is left short"}


def manifest() -> dict | None:
    try:
        with open(MANIFEST, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    sel = select()
    if "--write" in sys.argv:
        os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
        with open(MANIFEST, "w", encoding="utf-8") as fh:
            json.dump(sel, fh, indent=1)
            fh.write("\n")
        print(f"wrote {MANIFEST}")
    for i, t in enumerate(sel["tracts"], 1):
        print(f"{i:2d} {t['uid']:34s} {t['chosen_by']:24s} {', '.join(t['categories'])}")
    print("covered:", sel["covered"], "short:", sel["short"])
