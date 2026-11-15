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

    boundaries  data/overlays/gcd.geojson       TCEQ's layer since 2026-11-06
                                                (TWDB's 2019 file before it),
                                                101 districts, with the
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

THE LAW AND THE PUBLISHER, TOGETHER, SETTLE AN EDGE (2026-11-10). The MIN_KM2
leg keeps a large district's real reach of a few km2 into a county, and it also
keeps an edge digitised twice; size cannot tell the two apart. Two statements
can. Where the district's enabling law (its chapter of the Special District
Local Laws Code, district_enabling_laws.json) names the counties it was created
in and not this one, AND the publisher's own count says fewer counties than the
intersect finds, a county admitted by that leg alone is set aside, smallest
first, until the count is met. Neither alone is enough: a chapter names a
district's first counties and annexations follow, and CNTIESNUM understates
real multi-county districts. A county the share leg admits is never touched.
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GCD = os.path.join(ROOT, "data", "overlays", "gcd.geojson")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
OUT = os.path.join(ROOT, "data", "water", "gcd_counties.json")
VERSION = "gcd-counties-4"
PLAN_EXTENT = os.path.join(ROOT, "data", "water", "gcd_plan_extent.yaml")
ENABLING = os.path.join(ROOT, "data", "water", "district_enabling_laws.json")
DIRECTORY = os.path.join(ROOT, "data", "water", "gcd_directory.json")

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


def law_counties(path: str = ENABLING, directory: str = DIRECTORY) -> dict[str, list[str]]:
    """{a district's key here: every county its enabling law's territory sections name}, for the chapters that name
    them (build_district_enabling_laws.py); {} where the store is not held. A chapter is keyed by its authority's name
    on the boundary layer, the link the district directory holds (the chapter's authority is a directory name, the
    directory's overlay.legal_name the layer's DISTNAME), and by its own title where it has no authority. Five
    chapters' titles are not their district's name on the layer: the code's "Calhoun County Groundwater Conservation
    District" is the layer's "CALHOUN GROUNDWATER CONSERVATION DISTRICT", and "and" is "&" in two."""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    legal: dict[str, str] = {}
    if os.path.exists(directory):
        with open(directory, encoding="utf-8") as fh:
            for d in json.load(fh).get("districts") or []:
                ln = (d.get("overlay") or {}).get("legal_name")
                if ln:
                    legal[d["name"]] = ln
    out: dict[str, list[str]] = {}
    for c in (doc.get("chapters") or {}).values():
        named: list[str] = []
        for t in c.get("territory") or []:
            for n in t.get("counties") or []:
                if n not in named:
                    named.append(n)
        if named:
            out[norm(legal.get(c.get("authority") or "") or c["title"])] = named
    return out


def build(out: str = OUT, enabling: str = ENABLING) -> dict:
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

    # Square kilometres on the ellipsoid (WGS84, pyproj's Geod), since 2026-11-15. They were square degrees at one
    # latitude (111.32 x 111.32 x 0.84 km2 a square degree), about 6 per cent short at the state's southern edge and
    # 4 per cent over at its northern, while they only decided whether a sliver clears the floor; the water score now
    # weighs a county's districts by them and prints them. On TCEQ's layer as read on 2026-11-06 the floor's verdict
    # on every county stood, and each district's km2, summed, came within 2 per cent of the ACREAGE the layer prints.
    # The share of the district stays the ratio of the polygons' areas in degrees: within one district the latitude
    # all but cancels.
    from pyproj import Geod
    geod = Geod(ellps="WGS84")

    districts, disagree, slivers = {}, [], 0
    law = law_counties(enabling)
    set_aside_total = 0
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
            km2 = abs(geod.geometry_area_perimeter(inter)[0]) / 1e6
            if share >= MIN_SHARE or km2 >= MIN_KM2:
                hits.append({"county": cname, "share_of_district": round(share, 4), "km2": round(km2, 1)})
            else:
                rejected.append(cname)
                slivers += 1
        hits.sort(key=lambda h: -h["share_of_district"])
        published = p.get("CNTIESNUM")
        # THE LAW AND THE PUBLISHER, TOGETHER, AGAINST AN EDGE (2026-11-10). The 5 km2 leg keeps a large district's real
        # reach of a few km2 into a county, and it also keeps an edge digitised twice. Where the district's enabling law
        # names the counties it was created in and not this one, AND the publisher's own count says fewer counties than
        # the intersect finds, a county admitted by that leg alone (under MIN_SHARE of the district) is set aside,
        # smallest first, until the count is met. Two independent statements against one edge; either alone is not
        # enough (a law names a district's first counties and annexations follow; CNTIESNUM understates real
        # multi-county districts), and a county the share leg admits is never touched.
        named = law.get(key)
        set_aside = []
        if named is not None and published is not None:
            for h in sorted((h for h in hits if h["share_of_district"] < MIN_SHARE and h["county"] not in named),
                            key=lambda h: h["km2"]):
                if len(hits) <= int(published):
                    break
                hits.remove(h)
                set_aside.append(h)
                rejected.append(h["county"])
        set_aside_total += len(set_aside)
        # A district's names on the file the layer replaced (build_gcd_overlay.py): FORMER_NAMES are the same
        # district written another way; SUCCEEDS is the district an enabling act replaced, over the territory the
        # successor's boundary now draws. A condition adopted under either name finds this record by it, and says how.
        earlier = [{"name": n, "normalised": norm(n), "as": "former"} for n in (p.get("FORMER_NAMES") or [])]
        sc = p.get("SUCCEEDS") if isinstance(p.get("SUCCEEDS"), dict) else None
        if sc:
            earlier += [{"name": n, "normalised": norm(n), "as": "succeeded", "enabling_act": sc.get("enabling_act"),
                         "established": sc.get("established"), "successor_act": p.get("ENABLACT"),
                         "successor_established": p.get("EST_DATE")} for n in sc.get("names") or []]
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
        if set_aside:
            rec["set_aside_by_enabling_law"] = set_aside
        if earlier:
            rec["earlier_names"] = earlier
        districts[key] = rec
        if not rec["agrees_with_twdb"]:
            disagree.append({"district": name, "twdb_says": published, "we_find": len(hits),
                             "boundary_type": p.get("BNDTYPE"),
                             "counties": [h["county"] for h in hits]})

    meta = {
        "version": VERSION,
        "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "districts": len(districts),
        "source_boundaries": ("TCEQ's groundwater conservation district layer (data/overlays/gcd.geojson, "
                              "build_gcd_overlay.py; TWDB's November 2019 file until 2026-11-06)"),
        "source_counties": "US Census TIGER county boundaries (data/boundaries/tx_counties.geojson)",
        "the_extent_is_the_polygon_not_the_name": (
            "A district's counties come from intersecting ITS OWN published boundary with county boundaries. "
            "Nothing is read from the district's name. 'Brewster County GCD' is the temptation this rule exists "
            "for: a district named after a county is not thereby confined to it, and TWDB flags 33 of its 101 "
            "districts Delimitation rather than Coextensive precisely because their boundaries do not follow "
            "county lines."),
        "twdb_checks_this": (
            "Every district carries CNTIESNUM, the boundary publisher's own count of the counties it covers (TCEQ's "
            "layer now; the record's keys keep the 'twdb' names they had on TWDB's file). Where our intersect "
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
        "km2_on_the_ellipsoid": (
            "An overlap's km2 is its area on the WGS84 ellipsoid (pyproj's Geod), since 2026-11-15 (gcd-counties-4). "
            "It was square degrees at one latitude, about 6 per cent short at the state's southern edge and 4 per "
            "cent over at its northern; the floor's verdicts did not move. share_of_district is the ratio of the "
            "polygons' areas in degrees, as before."),
        "the_enabling_law_settles_an_edge": (
            f"A county the {MIN_KM2:g} km2 leg alone admits (under {MIN_SHARE:.1%} of the district) is set aside where "
            "the district's enabling law (district_enabling_laws.json, the Special District Local Laws Code) names the "
            "counties it was created in and not this one AND the publisher's own count says fewer counties than found, "
            f"smallest first until the count is met: {set_aside_total} set aside, each listed on its district under "
            "set_aside_by_enabling_law and among its slivers. Neither statement alone is enough: a chapter names a "
            "district's first counties and annexations follow, and the count understates real multi-county districts."),
        "enabling_laws_read": len(law),
        "do_not_tune_the_threshold_to_close_the_disagreements": (
            "The 22 disagreements on TWDB's 2019 file were examined and they have TWO causes that no area threshold can separate. "
            "Some extra counties are digitising artifacts along a shared edge -- Hudspeth 0.21%, Atascosa 0.13%, "
            "Zavala 0.13%, Frio 0.11%, Eastland 0.07%. Others are REAL multi-county districts whose CNTIESNUM "
            "understates them: Mid-East Texas GCD covers Freestone at 36.5% and Madison at 19.2% and TWDB's count "
            "says 1; Middle Trinity covers Bosque at 24.4% and Comanche at 23.1% and the count says 2. And in the "
            "other direction the floor REJECTED real extensions the publisher counts -- Barton Springs/Edwards "
            "reaches into Bastrop, which TWDB includes in its 4. A genuine small extension and a boundary artifact "
            "are the same SIZE, so size cannot tell them apart, and moving MIN_SHARE trades one error for the "
            "other. CNTIESNUM is therefore not a reliable statement of extent either -- which is exactly why the "
            "resolution uses only the districts where the two INDEPENDENT sources agree. Settling the rest needs "
            "each district's own enabling act or management plan, which is document work, not a parameter; the "
            "enabling acts are now read (the_enabling_law_settles_an_edge)."),
        "boundary_types": {},
    }
    for d in districts.values():
        b = d.get("boundary_type") or "(none)"
        meta["boundary_types"][b] = meta["boundary_types"].get(b, 0) + 1

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "districts": districts}, fh, indent=1)
    print(f"{len(districts)} districts → {out}")
    print(f"  agree with the publisher's own county count: {meta['agree']}; disagree: {meta['disagree']}")
    print(f"  slivers rejected: {slivers}")
    for d in disagree[:8]:
        print(f"    DISAGREE {d['district']}: TWDB {d['twdb_says']}, we find {d['we_find']} ({d['boundary_type']}) {d['counties']}")
    return meta


class QuoteNotInThePlan(Exception):
    """A curated quote could not be found in the document it cites."""


def plan_extent(path: str = PLAN_EXTENT, verify: bool = True) -> dict:
    """Counties read out of each district's own TWDB-approved management plan.

    This is the third source, and it exists because the other two disagree in
    six cases that no threshold can settle: a genuine small extension into a
    neighbouring county and a digitising artifact along a shared edge are the
    same SIZE, so size cannot tell them apart. A district's plan is neither the
    polygon nor the publisher's count, so it can arbitrate between them.

    EVERY QUOTE IS RE-FOUND BEFORE IT IS USED. The entry names a text file, an
    offset and the exact sentence; this looks for that sentence in that file and
    raises if it is missing or has become ambiguous. A curated fact whose
    citation is never checked is a fact on trust, and this file exists precisely
    to avoid trusting one.

    THE PLAN TEXTS ARE GITIGNORED, so a checkout cannot re-find anything. That
    is recorded per entry as `quote_checked: false` with the reason, and it is
    NOT a refusal: absence of the raw text in a checkout is not evidence the
    quote is wrong, and the published crosswalk carries the counties either way.
    """
    import yaml
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        spec = yaml.safe_load(fh) or {}
    out = {}
    for name, rec in spec.items():
        counties = list(rec.get("counties") or [])
        quote = (rec.get("quote") or "").strip()
        text = rec.get("text") or ""
        if not counties or not quote or not text:
            raise QuoteNotInThePlan(f"{name}: an entry needs counties, a quote and the text it came from")
        full = text if os.path.isabs(text) else os.path.join(ROOT, text)
        checked, why, at = False, "", None
        if os.path.exists(full):
            flat = re.sub(r"\s+", " ", open(full, encoding="utf-8", errors="replace").read())
            n = flat.count(quote)
            if n == 0 and verify:
                raise QuoteNotInThePlan(
                    f"{name}: the quote is not in {text}. Either the plan was replaced or the quote "
                    "was mistyped; both mean the counties below rest on nothing")
            if n > 1 and verify:
                raise QuoteNotInThePlan(
                    f"{name}: the quote appears {n} times in {text}, so the offset recorded beside it "
                    "does not identify a passage. A citation that cannot be followed is not a citation")
            checked, at = n == 1, (flat.find(quote) if n else None)
        else:
            why = (f"{text} is not in this checkout — the plan texts live under data/water/raw/, which "
                   "is gitignored. The quote was verified where the plans are held")
        out[norm(name)] = {
            "district": name,
            "counties": counties,
            "basis": rec.get("basis", ""),
            "quote": quote,
            "reading": rec.get("reading", ""),
            "plan_url": rec.get("plan_url", ""),
            "plan_year": rec.get("plan_year"),
            "plan_approved": rec.get("plan_approved", ""),
            "plan_sha256": rec.get("plan_sha256", ""),
            "text": text,
            "quote_checked": checked,
            "quote_at_char": at,
            "quote_not_checked_because": why,
        }
    return out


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

    plans = plan_extent()

    done = from_plan = skipped = 0
    unresolved: dict = {}
    settled: dict = {}
    for r in store["records"]:
        if r.get("counties") or not r.get("gcd"):
            continue
        # A re-run must not leave last run's verdict lying beside this run's.
        for stale in ("counties_from_district", "county_keys_from_district",
                      "how_the_counties_were_resolved", "counties_unresolved_because",
                      "what_the_other_two_sources_said", "the_plan_is_not_a_boundary"):
            r.pop(stale, None)
        key = norm(r["gcd"])
        d = ds.get(key)
        via = None
        if d is None:
            # the condition names the district as the file the layer replaced had it: a former name of the same
            # district, or the district an enabling act replaced, whose territory its successor's boundary draws
            hits = {x["normalised"]: (x, e) for x in ds.values() for e in (x.get("earlier_names") or [])
                    if e.get("normalised") == key}                  # one district may match by two earlier names
            if len(hits) == 1:
                d, via = next(iter(hits.values()))
        p = plans.get(key)
        if d and d.get("agrees_with_twdb") and d.get("counties"):
            r["counties_from_district"] = list(d["counties"])
            r["county_keys_from_district"] = [c.lower() for c in d["counties"]]
            r["how_the_counties_were_resolved"] = (
                f"{d['name']}'s own published boundary intersected with county boundaries; "
                f"the publisher's own count for it ({d['twdb_county_count']}) agrees")
            if via and via.get("as") == "succeeded":
                r["how_the_counties_were_resolved"] += (
                    f"; the condition was adopted for {r['gcd']}, which {d['name']} succeeded under "
                    f"{via.get('successor_act') or 'a later act'} ({via.get('successor_established') or 'undated'}), as "
                    f"TCEQ's district layer records, so the territory is the successor's boundary")
            elif via:
                r["how_the_counties_were_resolved"] += f"; {r['gcd']} is the district's earlier name on the boundary file"
            done += 1
        elif p:
            # The polygon and the publisher's count disagree, and the district's
            # OWN approved plan says which counties it covers. That statement is
            # neither of the two sources in conflict, so it settles them instead
            # of picking a winner. What the other two said is kept beside it.
            r["counties_from_district"] = list(p["counties"])
            r["county_keys_from_district"] = [c.lower() for c in p["counties"]]
            r["how_the_counties_were_resolved"] = (
                f"quoted from {p['district']}'s own TWDB-approved management plan "
                f"({p['plan_year']}): \u201c{p['quote']}\u201d")
            r["what_the_other_two_sources_said"] = (
                {"our_intersect": list(d["counties"]), "twdb_county_count": d["twdb_county_count"]}
                if d else {"our_intersect": None,
                           "why": "no district of that name, or of that earlier name, in the boundary layer"})
            r["the_plan_is_not_a_boundary"] = (
                "this answers which counties the district reaches, which is what an adopted condition "
                "needs to land; a county named in part is reached in part and the plan's own wording "
                "is kept so that stays visible")
            from_plan += 1
            settled.setdefault(p["district"], {
                "counties": list(p["counties"]), "quote": p["quote"],
                "plan_url": p["plan_url"], "quote_checked": p["quote_checked"]})
        else:
            skipped += 1
            why = ("no district of that name, or of that earlier name, in the boundary layer" if not d else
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
        "plan_extent": "data/water/gcd_plan_extent.yaml (quotes from each district's own approved plan)",
        "resolved": done, "resolved_from_the_districts_own_plan": from_plan, "left_unresolved": skipped,
        "rule": ("a district-only condition takes the crosswalk's counties where our intersect and TWDB's own "
                 "county count for that district agree. Where they disagree, it takes the counties the "
                 "DISTRICT'S OWN TWDB-approved management plan names, quoted; that statement is neither of "
                 "the two sources in conflict, so it settles them instead of picking a winner, and what each "
                 "of them said is kept beside it. Where no plan settles it the condition stays unresolved and "
                 "names its district: attaching an adopted regulatory condition to a county on a basis the "
                 "publisher contradicts is worse than leaving it unattached."),
        "settled_by_the_districts_own_plan": settled,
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
    print(f"resolved {done} district-only DFC records from the crosswalk, {from_plan} from the "
          f"district's own plan, left {skipped} unresolved; counties with a DFC now {len(keys)}")
    for k, v in settled.items():
        print(f"    from its own plan: {k} \u2192 {', '.join(v['counties'])}")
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
