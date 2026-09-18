"""Which counties each groundwater conservation district actually covers, from
the district's OWN published boundary rather than from its name.

WHY THIS EXISTS. 53 of the 2021 adopted desired future conditions name a
district and no county — "Brewster County GCD, 3-ft drawdown for the period from
2010-2060" — so the condition is real, adopted and quantified, and reaches no
county because nothing resolved a district to its counties. The gap inventory
recorded that as a linkage gap; this closes it.

THE METHOD IS THE POINT. A district's extent is its polygon intersected with
county boundaries. It is NOT read from its name, and "Brewster County GCD" is
precisely the temptation: a district named for a county is not thereby confined
to it. TWDB flags 33 of its 101 districts "Delimitation" rather than
"Coextensive" exactly because their boundaries do not follow county lines.

    boundaries  data/overlays/gcd.geojson       TWDB, 101 districts, with the
                                                publisher's own BNDTYPE and
                                                CNTIESNUM
    counties    data/boundaries/tx_counties.geojson  US Census TIGER, 254

AND TWDB CHECKS OUR WORK. Every district carries CNTIESNUM, the publisher's own
count of the counties it covers. That is an independent control on the
intersect: where our count disagrees with TWDB's, the district is reported as a
DISAGREEMENT rather than quietly published, because a silent disagreement with
the publisher is how a crosswalk goes wrong without anybody noticing.

A sliver is not coverage. Two polygons digitised from different sources always
overlap slightly along a shared edge, so a county is only counted where the
overlap is at least MIN_SHARE of the district's area or MIN_KM2 in absolute
terms — and every rejected sliver is counted so the threshold's cost is visible
rather than assumed.
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GCD = os.path.join(ROOT, "data", "overlays", "gcd.geojson")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
OUT = os.path.join(ROOT, "data", "water", "gcd_counties.json")
VERSION = "gcd-counties-1"

MIN_SHARE = 0.005      # 0.5% of the district's own area
MIN_KM2 = 5.0          # ...or five square kilometres, whichever admits it


def norm(s: str) -> str:
    """A district name reduced to what two publishers can agree on.

    Only the abbreviations the state itself uses are expanded. Nothing is
    fuzzy-matched: a name either normalises to the same string or it does not,
    and a district that does not match stays unresolved and is named in the
    output.
    """
    s = (s or "").upper()
    s = s.replace("GROUNDWATER CONSERVATION DISTRICT", "GCD")
    s = s.replace("UNDERGROUND WATER CONSERVATION DISTRICT", "UWCD")
    s = s.replace("WATER CONSERVATION DISTRICT", "WCD")
    s = s.replace("CONSERVATION DISTRICT", "CD")
    s = s.replace("SUBSIDENCE DISTRICT", "SD")
    return re.sub(r"[^A-Z0-9]+", " ", s).strip()


def build(out: str = OUT) -> dict:
    from shapely.geometry import shape
    from shapely.ops import unary_union
    from shapely.prepared import prep

    with open(COUNTIES, encoding="utf-8") as fh:
        cfs = json.load(fh)["features"]
    counties = []
    for f in cfs:
        g = shape(f["geometry"])
        if not g.is_valid:
            g = g.buffer(0)
        counties.append((f["properties"]["name"], g, prep(g)))

    with open(GCD, encoding="utf-8") as fh:
        gjs = json.load(fh)
    gfs = gjs["features"]

    # Square kilometres from square degrees, at Texas's latitude. Crude, and it
    # only ever decides whether a sliver clears a floor — never a published area.
    KM2_PER_DEG2 = 111.32 * 111.32 * 0.84

    districts, disagree, slivers = {}, [], 0
    by_norm = {}
    for f in gfs:
        p = f["properties"]
        name = (p.get("DISTNAME") or "").strip()
        g = shape(f["geometry"])
        if not g.is_valid:
            g = g.buffer(0)
        key = norm(name)
        by_norm.setdefault(key, []).append((name, g, p))

    for key, parts in sorted(by_norm.items()):
        name = parts[0][0]
        p = parts[0][2]
        geom = unary_union([g for _n, g, _p in parts]) if len(parts) > 1 else parts[0][1]
        area = geom.area
        hits, rejected = [], []
        for cname, cgeom, cprep in counties:
            if not cprep.intersects(geom):
                continue
            inter = cgeom.intersection(geom)
            if inter.is_empty:
                continue
            a = inter.area
            share = (a / area) if area else 0.0
            km2 = a * KM2_PER_DEG2
            if share >= MIN_SHARE or km2 >= MIN_KM2:
                hits.append({"county": cname, "share_of_district": round(share, 4), "km2": round(km2, 1)})
            else:
                rejected.append(cname)
                slivers += 1
        hits.sort(key=lambda h: -h["share_of_district"])
        published = p.get("CNTIESNUM")
        rec = {
            "name": name, "normalised": key,
            "counties": [h["county"] for h in hits],
            "overlap": hits,
            "boundary_type": p.get("BNDTYPE"),
            "twdb_county_count": published,
            "counties_found": len(hits),
            "agrees_with_twdb": (published is None or int(published) == len(hits)),
            "slivers_rejected": rejected or None,
            "polygons": len(parts),
        }
        districts[key] = rec
        if not rec["agrees_with_twdb"]:
            disagree.append({"district": name, "twdb_says": published, "we_find": len(hits),
                             "boundary_type": p.get("BNDTYPE"),
                             "counties": [h["county"] for h in hits]})

    meta = {
        "version": VERSION,
        "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "districts": len(districts),
        "source_boundaries": "TWDB groundwater conservation district boundaries (data/overlays/gcd.geojson)",
        "source_counties": "US Census TIGER county boundaries (data/boundaries/tx_counties.geojson)",
        "the_extent_is_the_polygon_not_the_name": (
            "A district's counties come from intersecting ITS OWN published boundary with county boundaries. "
            "Nothing is read from the district's name. 'Brewster County GCD' is the temptation this rule exists "
            "for: a district named after a county is not thereby confined to it, and TWDB flags 33 of its 101 "
            "districts Delimitation rather than Coextensive precisely because their boundaries do not follow "
            "county lines."),
        "twdb_checks_this": (
            "Every district carries CNTIESNUM, TWDB's own count of the counties it covers. Where our intersect "
            "disagrees with that count the district is listed under disagreements rather than quietly published — "
            "a silent disagreement with the publisher is how a crosswalk goes wrong without anybody noticing."),
        "agree": sum(1 for d in districts.values() if d["agrees_with_twdb"]),
        "disagree": len(disagree),
        "disagreements": disagree,
        "a_sliver_is_not_coverage": (
            f"Two polygons digitised from different sources overlap along a shared edge, so a county counts only "
            f"where the overlap reaches {MIN_SHARE:.1%} of the district's area or {MIN_KM2:g} km2. "
            f"{slivers} county touches were rejected on that floor and each is named on its district."),
        "min_share": MIN_SHARE, "min_km2": MIN_KM2,
        "do_not_tune_the_threshold_to_close_the_disagreements": (
            "The 22 disagreements were examined and they have TWO causes that no area threshold can separate. "
            "Some extra counties are digitising artifacts along a shared edge -- Hudspeth 0.21%, Atascosa 0.13%, "
            "Zavala 0.13%, Frio 0.11%, Eastland 0.07%. Others are REAL multi-county districts whose CNTIESNUM "
            "understates them: Mid-East Texas GCD covers Freestone at 36.5% and Madison at 19.2% and TWDB's count "
            "says 1; Middle Trinity covers Bosque at 24.4% and Comanche at 23.1% and the count says 2. And in the "
            "other direction the floor REJECTED real extensions the publisher counts -- Barton Springs/Edwards "
            "reaches into Bastrop, which TWDB includes in its 4. A genuine small extension and a boundary artifact "
            "are the same SIZE, so size cannot tell them apart, and moving MIN_SHARE trades one error for the "
            "other. CNTIESNUM is therefore not a reliable statement of extent either -- which is exactly why the "
            "resolution uses only the districts where the two INDEPENDENT sources agree. Settling the rest needs "
            "each district's own enabling act or management plan, which is document work, not a parameter."),
        "boundary_types": {},
    }
    for d in districts.values():
        b = d.get("boundary_type") or "(none)"
        meta["boundary_types"][b] = meta["boundary_types"].get(b, 0) + 1

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "districts": districts}, fh, indent=1)
    print(f"{len(districts)} districts → {out}")
    print(f"  agree with TWDB's own county count: {meta['agree']}; disagree: {meta['disagree']}")
    print(f"  slivers rejected: {slivers}")
    for d in disagree[:8]:
        print(f"    DISAGREE {d['district']}: TWDB {d['twdb_says']}, we find {d['we_find']} ({d['boundary_type']}) {d['counties']}")
    return meta


DFC = os.path.join(ROOT, "data", "water", "dfc_2021.json")


def resolve_dfc(cross: str = OUT, dfc: str = DFC) -> dict:
    """Give the district-only desired future conditions their counties.

    53 adopted DFCs name a district and no county. This gives them the counties
    the crosswalk found -- but ONLY where our intersect and TWDB's own county
    count for that district AGREE. Where they disagree the condition stays
    unresolved and its district is named, because attaching an adopted
    regulatory condition to a county on a basis the publisher contradicts is
    worse than leaving it unattached.

    The source's own naming is never overwritten. 'counties' and 'county_keys'
    stay exactly as TWDB's summary printed them; the resolution lands in
    'counties_from_district' beside them, with how it was made.
    """
    with open(cross, encoding="utf-8") as fh:
        cx = json.load(fh)
    ds = cx["districts"]
    with open(dfc, encoding="utf-8") as fh:
        store = json.load(fh)

    done = skipped = 0
    unresolved: dict = {}
    for r in store["records"]:
        if r.get("counties") or not r.get("gcd"):
            continue
        d = ds.get(norm(r["gcd"]))
        if d and d.get("agrees_with_twdb") and d.get("counties"):
            r["counties_from_district"] = list(d["counties"])
            r["county_keys_from_district"] = [c.lower() for c in d["counties"]]
            r["how_the_counties_were_resolved"] = (
                f"{d['name']}'s own published boundary intersected with county boundaries; "
                f"TWDB's own count for it ({d['twdb_county_count']}) agrees")
            done += 1
        else:
            skipped += 1
            why = ("no district of that name in TWDB's boundary layer" if not d else
                   f"our intersect finds {d['counties_found']} counties and TWDB's own count says "
                   f"{d['twdb_county_count']}")
            r["counties_unresolved_because"] = why
            unresolved.setdefault(r["gcd"], why)

    keys = set()
    for r in store["records"]:
        keys.update(r.get("county_keys") or [])
        keys.update(r.get("county_keys_from_district") or [])
    m = store["meta"]
    m["district_resolution"] = {
        "crosswalk": "data/water/gcd_counties.json (build_gcd_counties.py)",
        "resolved": done, "left_unresolved": skipped,
        "rule": ("a district-only condition takes the crosswalk's counties ONLY where our intersect and TWDB's "
                 "own county count for that district agree. Where they disagree the condition stays unresolved "
                 "and names its district: attaching an adopted regulatory condition to a county on a basis the "
                 "publisher contradicts is worse than leaving it unattached."),
        "the_source_naming_is_untouched": ("counties and county_keys stay exactly as TWDB's summary printed them; "
                                           "the resolution sits beside them in counties_from_district"),
        "still_unresolved": unresolved,
    }
    m["counties_with_a_dfc"] = len(keys)
    # A county key that is not a Texas county. GMA 16's summary spells Kleberg
    # "Kleburg" and that record carries a real adopted condition (21 feet of
    # drawdown of the Gulf Coast Aquifer System). It is RECORDED AND NOT
    # CORRECTED: "Kleburg looks like Kleberg" is a name-similarity join, and a
    # publisher's typo is for a person to confirm, not for a matcher to guess.
    # The county coverage matrix refuses it for the same reason, which is why
    # the store counts 138 keys and the matrix 137 counties.
    with open(COUNTIES, encoding="utf-8") as fh:
        known = {f["properties"]["name"].lower() for f in json.load(fh)["features"]}
    if known:
        unknown = sorted(k for k in keys if k not in known)
        m["county_keys_that_are_not_texas_counties"] = {
            "keys": unknown,
            "what_this_is": ("names the source printed that do not resolve to a Texas county. They are recorded and "
                             "NOT corrected: a publisher's typo is for a person to confirm, not for a matcher to "
                             "guess from resemblance. The county coverage matrix refuses them for the same reason."),
            "known": {"kleburg": "GMA 16 prints this for Kleberg County, on a record carrying 21 feet of drawdown "
                                 "of the Gulf Coast Aquifer System"},
        }
    with open(dfc, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1)
    print(f"resolved {done} district-only DFC records, left {skipped} unresolved; "
          f"counties with a DFC now {len(keys)}")
    for k, v in unresolved.items():
        print(f"    unresolved: {k} — {v}")
    return m["district_resolution"]


def main() -> None:
    ap = argparse.ArgumentParser(description="GCD → counties from the district's own boundary")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--resolve-dfc", action="store_true",
                    help="also give the district-only desired future conditions their counties")
    a = ap.parse_args()
    build(a.out)
    if a.resolve_dfc:
        resolve_dfc(a.out)


if __name__ == "__main__":
    main()
