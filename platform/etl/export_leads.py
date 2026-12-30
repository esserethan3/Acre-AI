#!/usr/bin/env python3
"""
export_leads — put the value-screen targets on the product map.

    python3 platform/etl/export_leads.py --county Llano
    python3 platform/etl/export_leads.py --all

Reads cad_local/<County>.value_screen.json (written by bulk/value_screen.py)
and writes:

    app/leads_<county>.geojson   one Point per target
    app/leads.json               manifest the map merges into its dropdown

The map colors and filters on a `score`; for a lead that score is the DISCOUNT
— percent below the neighborhood's same-size-band median — so the existing
slider becomes "minimum discount" the moment the dataset is selected. The
dataset label says exactly that, because a number that silently changes
meaning between dropdown entries is how someone misreads a map.

LICENSE LINE, drawn on purpose: scored_*.geojson exports are committed;
leads_*.geojson are NOT (gitignored, like everything else derived from the
StratMap attribute rows). The manifest lives beside them and is also
gitignored — the app treats a missing leads.json as "no leads yet", never as
an error. Owner names do not enter the export at all.
"""

from __future__ import annotations
import argparse, json, os, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.path.join(ROOT, "platform", "app")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ccnprovider                                                       # noqa: E402
from sitelines import LINES                                              # noqa: E402
import leadfile                                                          # noqa: E402
from pricecard import price_card, price_line, load_market                # noqa: E402
from personas import fit, fit_line                                       # noqa: E402

def slug(county: str) -> str:
    """Filename/key form of a county name.

    export_scored.py has done `.replace(' ', '_')` since it was written; the
    three lead exporters did `.lower()` alone, so 27 of 253 counties — Fort
    Bend, El Paso, Tom Green, Palo Pinto, the six San-somethings — shipped as
    `leads_tom green.geojson` and went into leads.json under a key with a space
    in it. The map fetches `${ds.key}.geojson`, and a literal space is not a
    legal URL path character; browsers paper over it, static hosts and CDNs are
    not obliged to. One convention, one place, all four exporters.
    """
    return county.lower().replace(" ", "_")


PLAY_LABEL = {
    "subdivide": "subdivide by right",
    "conforming_lot": "conforming homesite (cannot split)",
    "sub_minimum_lot": "sub-minimum lot — needs grandfathering",
    # Distinct from "unknown" on purpose. The county rule is still unread, but
    # 30 TAC 285.4 (and 285.40(c)(1) on the Edwards recharge zone) is not, and
    # a county can only go stricter than the state — so this is a ceiling, not
    # an absence. Labelling it "yield unverified" alongside the tracts where
    # nothing at all is known threw away an enforceable bound on 216 counties.
    "ceiling_only": "state-floor ceiling — county unread",
    "unknown": "yield unverified",
}


def tcad_line(rec: dict | None) -> str | None:
    """Human text for a live TCAD refinement record; None means no claim.

    A missing or unanswered check makes NO claim either way — absence of
    refinement is not vacancy, exactly as absence of a vet is not CLEAR.
    """
    if not rec:
        return None
    s = rec.get("status")
    if s == "confirmed_vacant_cheap":
        return (f"✓ vacant, land basis alone clears the bar "
                f"(land ${rec['land_vpa']:,}/ac, ratio {rec['land_basis_ratio']:.2f})")
    if s == "demoted_improved":
        yr = rec.get("tcad_year_imprv")
        return (f"⛔ improved after all — ${rec['tcad_imp_val']:,.0f} of structures"
                + (f" ({yr})" if yr else ""))
    if s == "demoted_land_basis":
        return (f"~ vacant, but land value alone doesn't prove the discount "
                f"(ratio {rec['land_basis_ratio']:.2f} vs "
                f"{rec.get('bar', 0.55):.2f} bar)")
    return None                       # no_answer / no_land_value: no claim



def _public_water_note(t: dict) -> str | None:
    """One sentence on what a public supply would buy on this tract.

    None means the county records no public-water lot rule at all — not that
    the answer is zero and not that it is the same.
    """
    alt = t.get("public_water_lots")
    ac = t.get("public_water_min_ac")
    modeled = t.get("by_right_lots")
    # Scored ON a public supply — ccn_bulk put the tract inside a certificated
    # water service area. Then the alternative row is the WELL, and the
    # sentence has to say which way round it is.
    if t.get("water_strategy") == "public_water_ccn":
        util = t.get("water_utility") or "a certificated water utility"
        two = len(ccnprovider.parts(util)) > 1            # two certificates that overlap there (2026-12-25)
        head = f"scored on a public supply — inside the {ccnprovider.said(util) or util} CCN{'s' if two else ''}"
        if alt is None or ac is None:
            return head + " (certificated to serve; a main at the fence is not established)"
        if modeled is not None and alt == modeled:
            return (f"{head}; the county's {ac:g} ac minimum applies regardless of "
                    f"water source ({alt} lots either way)")
        return (f"{head}; {alt} lots on a private well instead ({ac:g} ac min). "
                f"A CCN is an obligation to serve, not a main at the fence")
    if alt is None or ac is None:
        return None
    if modeled is not None and alt == modeled:
        return (f"no gain from a public supply — the county's {ac:g} ac minimum "
                f"applies regardless of water source ({alt} lots either way)")
    base = (f"{alt} lots if on a public supply ({ac:g} ac min) "
            f"— scoring assumes a private well")
    # A figure the STATE supplies is not a figure the county has agreed to.
    # Where the county publishes no public-water rule, this row falls back to
    # 30 TAC 285.4's half acre, which can offer several times the lots of the
    # scored row on nothing the county has written. Legally it is the operative
    # floor; practically it is the number most likely to be revised upward the
    # moment the county's own order is read. Say which it is.
    if t.get("public_water_from_state_floor"):
        base += (" — and that minimum is the STATE floor, not a county rule: "
                 "this county publishes none, so the figure can only get "
                 "stricter once its order is read")
    return base



_BASIS_TEXT = {
    # Somervell's chart says "2 Acre NET lot size" and the word "net" appears
    # nowhere else in its 28 pages — no definition, no exclusion list, no other
    # net figure. The key records that absence rather than guessing at one of
    # the specific net keys below, and the text tells a reader the same thing
    # the spec knows: the direction is certain, the size of it is not.
    "net_undefined_by_instrument": "county measures this acre NET but its rules "
                                   "never define what comes off; this count "
                                   "divides gross acreage, so it runs high by "
                                   "an amount the county has not stated",
    "net_of_road_and_drainage_easements":
        "county measures this acre NET of road and drainage easements; this "
        "count divides gross acreage, so it runs high by the easement share",
    "net_of_row_utility_drainage_easements_and_floodplain":
        "county measures this acre NET of right-of-way, utility and drainage "
        "easements AND floodplain; the count nets floodplain but not the "
        "easements, so it still runs high",
    "net_of_easements": "county measures this acre NET of roads and easements; "
                        "this count divides gross acreage, so it runs high",
    "net_developable": "county measures this acre NET of water features and "
                       "steep ground; this count divides gross acreage, so it "
                       "runs high",
    "net_of_floodplain": "county measures this acre outside the floodplain; "
                         "flood share is netted out where measured",
    # Kaufman's exclusion set fits neither of the two above: it takes rights of
    # way, driveways, turnarounds and EVERY easement (net_of_easements), and
    # also every pond "regardless of if they are or are not within a drainage
    # easement" (net_developable), while expressly COUNTING floodplain, which
    # both of the others net out. Folding it into either key would have named
    # the wrong exclusions on the one row where the overstatement is largest.
    "net_useable_open_space": "county measures this acre as USEABLE open space "
                              "— net of roads, easements and every pond; this "
                              "count divides gross acreage, so it runs high",
    # Easements plus water, which is Kaufman's SHAPE with a different list and
    # without Kaufman's "useable open space" term — so it stays a separate key
    # rather than borrowing words Navarro and Wharton do not use.
    #
    # Worded at the level of the exclusion CATEGORIES rather than one county's
    # enumeration. It first read "drainage and road-widening easements and
    # creek beds and bodies of water", which was Navarro's list verbatim and
    # therefore wrong for Wharton, whose policy says "clear, free from any
    # drainage easements, roads, ponds, or lakes". Same three categories, four
    # different nouns; the categories are what the reader needs.
    "net_of_easements_and_water": "county measures this acre net of roads, "
                                  "drainage easements and water features "
                                  "(ponds, lakes, creek beds); this count "
                                  "divides gross acreage, so it runs high",
    # The one net basis this platform already half-models. Denton nets the
    # SFHA out of its acre, and yield_bound has netted the flood share out of
    # the divisor since the Burnet 218-acre lead was found advertising 217 lots
    # where 115 fit. So only the easement half of Denton's netting is missing,
    # and saying "runs high" without that distinction would understate how good
    # the number actually is.
    # Narrower than net_of_easements, and the distinction is the whole of what
    # Tom Green adds to state law: its floor IS 285.4's 0.5/1.0, so the only
    # way the county is stricter is that its acre is smaller. Saying "net of
    # roads and easements" would credit it with excluding utility and drainage
    # easements, which it does not.
    "net_of_roadways": "county measures this acre net of county right of way "
                       "and of private roadway and shared-driveway easements — "
                       "other easements still count toward it; this count "
                       "divides gross acreage, so it runs slightly high",
    # Williamson and Llano predate this table and were silently missing from it
    # for as long as it has existed: an unknown key returns None, the popup
    # drops a None row, and a NET-measured county therefore rendered exactly
    # like a gross-measured one. Two of the original verified counties spent
    # that whole time not carrying the overstatement warning they had earned.
    # The test in test_etl now refuses any measured_on value without an entry.
    "net_excluding_creeks_and_row": "county excludes the bed and banks of wet "
                                    "weather creeks, bodies of water and "
                                    "dedicated public road easements from the "
                                    "lot; this count divides gross acreage, so "
                                    "it runs high",
    "net_of_easements_and_roadways": "county measures this acre exclusive of "
                                     "easements and roadways; this count "
                                     "divides gross acreage, so it runs high",
    # Lampasas measures on the area SUITABLE for an on-site sewage facility,
    # not on the deed: rock, slope and floodplain come off before the test, so
    # a gross-acreage divisor overstates this county more than most.
    "suitable_ossf_area": "county measures this acre as surface area SUITABLE "
                          "for an on-site sewage facility, so rock, slope and "
                          "floodplain come off first; this count divides gross "
                          "acreage, so it runs high",
    # Bastrop's average-lot-size test is taken on land outside the 100-year
    # floodplain and off grades steeper than 10%. The flood half IS already
    # netted out of the divisor; the slope half is measurable with
    # bulk/terrain_bulk.py --slope and simply has not been run for the county.
    "net_of_floodplain_and_slope": "county measures this acre outside the "
                                   "100-year floodplain and off grades steeper "
                                   "than 10%; the flood share IS netted out of "
                                   "this count, the slope is not, so it runs "
                                   "slightly high",
    # Brazos excludes drainage easements ONLY, and only for OSSF purposes —
    # narrower than net_of_easements, which would credit it with excluding
    # roads and utility easements it says nothing about.
    "net_of_drainage_easements": "county does not count drainage easements "
                                 "toward this acre for septic purposes, and "
                                 "keeps mapped drainage courses out of lots "
                                 "entirely; this count divides gross acreage, "
                                 "so it runs slightly high",
    # Fannin's exclusion set is Denton's minus the rights of way: drainage
    # easements and floodplains only. Same half-modelled property — the flood
    # share is already out of the divisor, the easements are not — but naming
    # rights of way would credit an exclusion Fannin does not make.
    "net_of_drainage_easements_and_floodplain":
        "county measures this acre net of drainage easements and floodplain; "
        "the flood share IS netted out of this count, the easements are not, "
        "so it runs slightly high",
    "net_of_easements_and_floodplain": "county measures this acre net of rights "
                                       "of way and of drainage and floodplain "
                                       "easements; the flood share IS netted out "
                                       "of this count, the easements are not, so "
                                       "it runs slightly high",
    # Jefferson excludes exactly one thing and names it: "any area within a
    # public right of way". Narrower than net_of_roadways, which also takes
    # private roadway and shared-driveway easements — borrowing that key would
    # credit Jefferson with exclusions its text does not make. The clause is
    # also unusual in stating the basis affirmatively rather than by silence:
    # "the gross square footage within the Lot shall be used, provided any area
    # within a public right of way shall be excluded."
    "net_of_public_row": "county measures this acre as gross lot area less any "
                         "area inside a public right of way — every other "
                         "easement still counts toward it; this count divides "
                         "gross acreage, so it runs slightly high",
    # Austin County's Volume I of December 2025 defines the word: "less those
    # areas dedicated to public use such as streets and rights-of-way,
    # floodplains, etc. Easements, however, shall be included in net acreage
    # calculations." So easements count, which net_of_easements would deny, and
    # floodplain does not, which net_of_public_row leaves out.
    "net_of_public_row_and_floodplain":
        "county measures this acre less streets, rights of way and floodplain, "
        "and counts easements toward it; the flood share IS netted out of this "
        "count, the streets are not, so it runs high",
    # Hunt says NET in its design standard and then declines to enumerate:
    # "a minimum of one (1) net acre of useable space in conformance with
    # Section 10.05 ... Section 13 ... TAC Title 30, Chapter 285; and TLGC
    # Section 233.032." The exclusions are set by cross-reference to the OSSF
    # rules rather than listed, so no existing key fits — net_developable would
    # name water features and steep ground the county never mentions. The text
    # says what is knowable: it shrinks, and by how much is site-specific.
    "net_useable_for_ossf": "county measures this acre as one NET acre USEABLE "
                            "for a septic system, with the exclusions set by "
                            "cross-reference to the OSSF rules rather than "
                            "listed; this count divides gross acreage, so it "
                            "runs high",
    # The broadest exclusion list in this file, and the only one that excludes
    # STRUCTURES: "Minimum areas may not contain easements, roads, ponds, lakes,
    # structures, flag pole areas of flag lots, and/or floodplain areas."
    # net_useable_open_space is Kaufman's and expressly COUNTS floodplain;
    # net_of_easements_and_water has no floodplain and no structures. Neither
    # fits, and understating this county's exclusions understates by the most.
    "usable_less_water_features_setback_easements_and_seeps":
        "county measures this acre as USABLE area — less water features, "
        "easements that carry a 30 TAC 285.91(10) separation distance, and "
        "any slope where seeps may occur; none of those is netted out of "
        "this count, which divides gross acreage, so it runs high",
    "net_of_row_easements_and_floodplain":
        "county measures this acre less right-of-way, drainage and utility "
        "easements and any floodplain area; the flood share IS netted out of "
        "this count, the right-of-way and easements are not, so it runs high",
    "net_of_floodway":
        "county measures this acre exclusive of any FLOODWAY that encroaches "
        "on the lot — the channel only, not the wider 100-year floodplain and "
        "not easements; this count divides gross acreage, so it runs high",
    "net_of_easements_water_structures_and_floodplain":
        "the county's minimum acre may not contain easements, roads, ponds, "
        "lakes, STRUCTURES, flag-pole strips or floodplain — the broadest "
        "exclusion list of any county here; the flood share IS netted out of "
        "this count, the rest is not, so it runs high",
    # Wood defines its useable acre and the definition reaches things no other
    # county deducts: "Any existing structures, ponds, lakes, creeks, wells,
    # septic systems, utilities, utility easements, BUILDING SETBACKS and/or
    # oil/gas pipeline easements take away from the useable property." The
    # setback strip runs the whole perimeter of every lot, so this is the one
    # exclusion list that bites even on clean, dry, empty ground.
    "net_useable_for_septic_defined":
        "county measures this acre as USEABLE for septic, and defines it — "
        "structures, ponds, lakes, creeks, wells, septic systems, utilities "
        "and their easements, BUILDING SETBACKS and oil/gas pipeline easements "
        "all come out; this count divides gross acreage, so it runs high",
    # Titus' TCEQ-approved order defines usable property as "less pools, ponds,
    # lakes, flood areas, and easements". That is water plus flood plus
    # easements and nothing else: no structures and no flag-pole strips, which
    # rules out Grimes' key, and no floodplain in net_of_easements_and_water,
    # which rules that one out in the other direction. Pools are named here and
    # nowhere else in this table — a swimming pool is a small exclusion, but it
    # is the county's own word and dropping it would be editing the order.
    "net_usable_less_water_flood_and_easements":
        "county measures this acre as USABLE property — less pools, ponds, "
        "lakes, flood areas and easements; the flood share IS netted out of "
        "this count, the water bodies and easements are not, so it runs high",
    # Matagorda excludes "easements, right-of-ways, and floodways" — and the
    # FLOODWAY is a narrower thing than the floodplain every other key here
    # names. A floodway is the channel that must stay clear to pass the base
    # flood; the 100-year floodplain around it is wider and, in this county,
    # often much wider. Borrowing a floodplain key would credit an exclusion
    # Matagorda does not make and would double-count against the flood share
    # yield_bound already removes; net_of_easements would drop the floodway
    # entirely. The distinction is the whole of what this county adds.
    "net_useable_less_easements_row_and_floodways":
        "county measures this acre as USEABLE surface — less easements, "
        "rights of way and FLOODWAYS (the channel, not the wider 100-year "
        "floodplain); this count divides gross acreage, so it runs high",
}


def _basis_note(basis: str | None) -> str | None:
    """One line where the county's acre is not the deed's acre; None otherwise.

    Absent means gross, which is the common case and needs no row — a popup
    that annotates every parcel with "measured normally" teaches people to
    skip the line that matters.
    """
    return _BASIS_TEXT.get(basis or "gross")


def _ceiling_note(t: dict) -> str | None:
    """The state-floor upper bound, or None where a county rule was read.

    None here means the bound has been SUPERSEDED by an actual rule, not that
    no bound exists — every OSSF lot in Texas has one. Reprinting the
    optimistic number beside the real one only invites the optimistic number
    to be the one quoted.
    """
    n, ac = t.get("ceiling_lots"), t.get("state_floor_ac")
    if n is None or ac is None:
        return None
    # Guarded twice on purpose. The screen only fills these fields where the
    # county floor is unknown, but the render layer refuses to print a ceiling
    # beside a real lot count on its own account — a producer bug should not be
    # able to put two competing yields on one popup.
    if t.get("by_right_lots") is not None:
        return None
    return (f"at most {n} lots — 30 TAC 285.4 alone at {ac:g} ac/lot. "
            f"This county's own rule has not been read and can only be "
            f"stricter, never looser, so treat this as a ceiling")


def feature(t: dict, rank: int, vet: dict | None = None,
            refine: dict | None = None, market: dict | None = None) -> dict | None:
    """One lead as a map feature. Pure; unit-tested in test_etl."""
    if t.get("lat") is None or t.get("lon") is None:
        return None
    discount = round((1 - t["value_ratio"]) * 100, 1)
    props = {
        "rank": rank,
        "score": discount,                       # the slider filters on this
        "apn": t["apn"],
        "acres": round(t["acres"], 2),
        "land_val": t.get("land_value"),
        "vpa": t.get("vpa"),
        "discount": f"{discount:.0f}% under neighborhood",
        "area_rank": f"top {max(1, round((1 - t['area_value_pct']) * 100))}% value area",
        "comps": t.get("local_comps"),
        "play": PLAY_LABEL.get(t.get("play") or "unknown", "yield unverified"),
        "lots": t.get("by_right_lots"),
        "basis_per_lot": t.get("assessed_basis_per_lot"),
        # The price card: what it would cost, what the comparison implies, the
        # spread — with its evidence tier, which on the roll alone is "assessed
        # comparison, not a sale". No development score here: the map score
        # IS the discount, and weighting the discount by itself is nothing.
        "price": price_line(price_card(t, market, dev_score=None)),
        # The residential developer's read of the same tract, over the site
        # document the vet carried (None until the passes have run here).
        "buyers": (fit_line(fit("residential", {**(vet.get("site") or {}), "parcel.gross_acres": t.get("acres"),
                                              "parcel.land_value": t.get("land_value")}))
                   if vet and vet.get("site") else None),
        # The water assumption, stated. Scoring assumes an individual well
        # because nothing in the parcel data says otherwise; where the county
        # has a public-water rule, this is what the same tract would yield on
        # a public supply.
        #
        # `is not None`, not truthiness: zero lots on a public supply is an
        # ANSWER (the county's public-water minimum exceeds the tract), and
        # dropping the row would report "county has no such rule" instead.
        #
        # And when the two yields MATCH, saying "7 lots if on a public supply"
        # beside "7 lots" reads like a rendering bug. It is the opposite — it
        # is the finding. Most of Texas runs on 30 TAC 285.4, where a public
        # supply halves the floor and doubles the lots; a county that writes
        # one number for both (Parker: "all subdivision lots that are
        # un-sewered shall contain a minimum of 1 acre", no water qualifier)
        # gives the buyer nothing for connecting to a main. Say that.
        "if_public_water": _public_water_note(t),
        # The state-law upper bound, where the county has not been read. Its
        # own row and its own words: "at most" and "can only be stricter", so
        # nobody underwrites off it. `lots` above stays None on these rows —
        # that field means the county rule's answer, and it does not have one.
        "ceiling": _ceiling_note(t),
        # THE COUNTY'S ACRE IS NOT ALWAYS THE DEED'S ACRE. Parker excludes
        # streams, ponds and slopes over 15%; Fort Bend excludes easements and
        # roads; Collin excludes rights of way, private roadway easements,
        # shared driveways and 285-unusable ground. This lot count divides
        # GROSS acreage in all three, because no per-parcel road-and-easement
        # area is measured anywhere in this platform.
        #
        # Not modelled, but no longer silent. Inventing a percentage would be
        # worse than the gap; saying which direction the number errs, on the
        # rows where it errs, costs nothing and is true.
        "yield_basis": _basis_note(t.get("floor_measured_on")),
        "legal": t.get("subdivision"),
        "cluster": (f"{t['cluster_n']} leads in this subdivision — "
                    f"{t['cluster_acres']:g} ac combined"
                    + (f", ${t['cluster_basis']:,} total basis"
                       if t.get("cluster_basis") else "")
                    + (f" · one owner holds {t['cluster_one_owner']} of them"
                       if t.get("cluster_one_owner") else "")
                    # a big cluster nobody concentrates in is the area's
                    # assessment practice showing, not 20 separate bargains
                    + (" · many owners — verify the discount against real comps"
                       if t["cluster_n"] >= 20 and not t.get("cluster_one_owner") else "")
                    if t.get("cluster_n") else None),
        "held": (f"{t['tenure_years']:.0f} yrs"
                 if t.get("tenure_years") and t["tenure_years"] >= 1 else None),
        "flags": ", ".join(f for f, on in
                           (("AG-VALUED?", t.get("ag_suspect")),
                            ("out-of-state owner", t.get("out_of_state")),
                            # says WHY the lot count is lower than the county's
                            # headline minimum on these parcels
                            ("Edwards recharge zone", t.get("edwards_recharge")),
                            ("market-basis", t.get("value_basis", "").startswith("market")))
                           if on) or None,
    }
    if vet:
        props["vet"] = vet.get("verdict")
        if vet.get("blocked_by"):
            props["vet_why"] = "; ".join(b["why"] or b["gate"] for b in vet["blocked_by"])
            if vet.get("assumed_water"):
                props["vet_why"] += f" (assumes {vet['assumed_water']})"
        if vet.get("gcd") and vet["gcd"] != "NONE":
            props["district"] = vet["gcd"].title()
        if vet.get("terrain"):
            props["terrain"] = (f"{vet['slope_pct']:.0f}% slope — {vet['terrain']}"
                                + (" (earthwork)" if vet["terrain"] in ("hilly", "steep") else "")
                                + (f" — {vet['slope_source']}" if vet.get("slope_source") else ""))
        # One access row, and MEASURED frontage outranks proximity: a boundary
        # walked against the road centrelines is a stronger statement than a
        # distance from the centroid, and printing both would invite the reader
        # to average two answers to the same question.
        if vet.get("road_frontage_ft"):
            props["access"] = (f"{vet['road_frontage_ft']:,.0f} ft on a mapped road"
                               " — legal access still unverified")
        # Only when it is far enough to matter: every rural parcel is some
        # distance from a road, and a row reading "80 m" on nine leads in ten
        # is noise that buries the one at 2.8 km.
        elif (vet.get("nearest_road_m") or 0) > 400:
            km = vet["nearest_road_m"] / 1000.0
            props["access"] = (f"{km:.1f} km to nearest mapped road — "
                               "access unverified")
        # Wells: what is ON the land outranks what is near it, and a plugged
        # well is not a producing one. Never phrased as a minerals claim — the
        # mineral estate may or may not be severed and no map layer knows of a private severance (what the State keeps
        # the state_minerals line tells).
        if vet.get("wells_on_site"):
            live = vet.get("wells_live_on_site")
            props["wells"] = (f"{vet['wells_on_site']} well(s) on the parcel"
                              + (f", {live} still active" if live else ", none active")
                              + " — surface use, not a minerals answer")
        elif (vet.get("nearest_well_m") or 1e9) <= 400:
            st = (vet.get("nearest_well_status") or "well").lower()
            props["wells"] = (f"{st} {vet['nearest_well_m']:.0f} m away "
                              "— surface use, not a minerals answer")
        if vet.get("orphan_well_near"):
            props["wells"] = ((props.get("wells", "") + " · ").lstrip(" ·")
                              + "ORPHAN well nearby — plugging liability")
        if vet.get("sfha_fraction"):
            props["flood"] = f"{vet['sfha_fraction'] * 100:.0f}% in FEMA floodplain"
        if vet.get("pgma"):
            props["pgma"] = f"{vet['pgma']} — designated groundwater stress"

        # "clear so far" is a different claim from "clear" — the popup says which
        if vet.get("unknown_gates"):
            props["vet_pending"] = "unchecked: " + ", ".join(
                g.replace("_", " ").lower() for g in vet["unknown_gates"])
        # A gate starved because its source went dark is not the same unchecked
        # as one that never had an input. It gets its own row with the last
        # reading and its age, because a lead that WAS blocked five weeks ago
        # must not quietly become an ordinary clear one.
        if vet.get("stale_reads"):
            props["stale"] = "; ".join(vet["stale_reads"])
        # The intake passes — CCNs, highway, city/ETJ, SSURGO, TxDOT project,
        # growth, grid — rendered by the same lines the industrial map uses,
        # so two products never say different things about one parcel. An
        # unmeasured pass is an absent row, never a blank one.
        site = vet.get("site") or {}
        if site:
            # The tract's place and acres, which the vet's document does not hold. Two lines in five look a place up in
            # a store of their own (levees, springs, dams, flood maps, wells); none of those reached a lead's popup
            # until 2026-12-30.
            site = {**site, "location.lat": t["lat"], "location.lon": t["lon"], "parcel.gross_acres": t.get("acres"),
                    "rings": vet.get("outline")}
            if t.get("value_basis") == "assessed_land":        # (else the figure counts the buildings as well)
                site["parcel.land_value"] = t.get("land_value")
        # Observations from the intake passes that are not gates but change
        # the read of a parcel the roll lists as land: built cover on it, a
        # centroid in a mapped wetland, no public road within a kilometre.
        notes = []
        dev = site.get("parcel.developed_pct")
        if dev is not None and dev >= 50:
            notes.append(f"NLCD 2021 shows {dev:.0f}% developed cover over a parcel-sized window — built by 2021 on "
                         "a parcel the roll lists as land; one image year cannot say whether the roll or the "
                         "cover is the stale one, a permit date or a second image can")
        big = site.get("parcel.bldg_largest_m2")
        if isinstance(big, (int, float)) and big >= 100:
            notes.append(f"a mapped {big * 10.7639:,.0f} sq ft building footprint within a parcel-sized circle of the centroid "
                         f"({site.get('parcel.bldg_count') or 1} in all, Overture) on a parcel the roll lists as land — a detection on "
                         "imagery, and a small parcel's circle reaches its neighbours; the aerial or the roll's improvement value settles it")
        if site.get("parcel.wetland_m") == 0:
            notes.append(f"centroid in a mapped {site.get('parcel.wetland_type') or 'wetland'} — Section 404 before "
                         "fill (NWI, not a delineation)")
        if site.get("parcel.road_checked_m") is not None and (site.get("parcel.nearest_road_m") or 9e9) > 1000:
            notes.append("no mapped public road within a kilometre of the centroid — very probably landlocked")
        # roll_diff: an owner who took the parcel since the earlier StratMap
        # vintage is a recent buyer and seldom a seller — said as the roll's
        # fact (a death, a deed into a trust or a corrected name move it too)
        if site.get("parcel.roll_owner_changed"):
            props["recent_buyer"] = True
            notes.append(f"changed hands on the roll since the {site.get('parcel.roll_prev')} vintage — a recent owner, "
                         "seldom a seller (the roll's fact, not a sale record)")
        elif site.get("parcel.roll_new"):
            props["recent_buyer"] = True
            notes.append(f"a new account on the roll since the {site.get('parcel.roll_prev')} vintage — a split or a plat, "
                         "and an owner who just took it")
        if notes:
            props["notes"] = "; ".join(notes)
        props["utilities"] = LINES["utilities"](site)
        props["groundwater"] = LINES["groundwater"](site)
        props["groundwater_evidence"] = LINES["groundwater_evidence"](site)
        props["aquifer_condition"] = LINES["aquifer_condition"](site)
        props["groundwater_planning"] = LINES["groundwater_planning"](site)
        props["desired_future_conditions"] = LINES["desired_future_conditions"](site)
        props["recoverable_storage"] = LINES["recoverable_storage"](site)
        props["brackish_evidence"] = LINES["brackish_evidence"](site)
        props["water_rights"] = LINES["water_rights"](site)
        props["watermaster"] = LINES["watermaster"](site)
        props["ccn_release"] = LINES["ccn_release"](site)
        props["water_system"] = LINES["water_system"](site)
        props["water_district"] = LINES["water_district"](site)
        props["water_use"] = LINES["water_use"](site)
        props["groundwater_pumpage"] = LINES["groundwater_pumpage"](site)
        props["entity_pumpage"] = LINES["entity_pumpage"](site)
        props["usgs_groundwater"] = LINES["usgs_groundwater"](site)
        props["water_plan"] = LINES["water_plan"](site)
        props["water_planning_area"] = LINES["water_planning_area"](site)
        props["gauge"] = LINES["gauge"](site)
        props["reservoir"] = LINES["reservoir"](site)
        props["dams"] = LINES["dams"](site)
        props["unique_sites"] = LINES["unique_sites"](site)
        props["drought"] = LINES["drought"](site)
        props["impaired"] = LINES["impaired"](site)
        props["tmdl_watershed"] = LINES["tmdl_watershed"](site)
        props["flood_history"] = LINES["flood_history"](site)
        props["nfip_community"] = LINES["nfip_community"](site)
        props["coastal_barrier"] = LINES["coastal_barrier"](site)
        props["flood_plan"] = LINES["flood_plan"](site)
        props["flash_flood_risk"] = LINES["flash_flood_risk"](site)
        props["low_water_crossings"] = LINES["low_water_crossings"](site)
        props["rainfall"] = LINES["rainfall"](site)
        props["springs"] = LINES["springs"](site)
        props["watershed"] = LINES["watershed"](site)
        props["highland_lakes"] = LINES["highland_lakes"](site)
        props["subsidence"] = LINES["subsidence"](site)
        props["drillers_reports"] = LINES["drillers_reports"](site)
        props["design_storm"] = LINES["design_storm"](site)
        props["evaporation"] = LINES["evaporation"](site)
        props["disposal_wells"] = LINES["disposal_wells"](site)
        props["enhanced_recovery"] = LINES["enhanced_recovery"](site)
        props["carbon_storage"] = LINES["carbon_storage"](site)
        props["storage_brine"] = LINES["storage_brine"](site)
        props["daily_injection"] = LINES["daily_injection"](site)
        props["pws_sources"] = LINES["pws_sources"](site)
        props["source_water_protection"] = LINES["source_water_protection"](site)
        props["sole_source_aquifer"] = LINES["sole_source_aquifer"](site)
        props["municipal_setting"] = LINES["municipal_setting"](site)
        props["aquifer_exemption"] = LINES["aquifer_exemption"](site)
        props["water_quality_monitoring"] = LINES["water_quality_monitoring"](site)
        props["outfalls"] = LINES["outfalls"](site)
        props["general_permits"] = LINES["general_permits"](site)
        props["tri_releases"] = LINES["tri_releases"](site)
        props["gw_contamination"] = LINES["gw_contamination"](site)
        props["oilfield_supply_wells"] = LINES["oilfield_supply_wells"](site)
        props["oilfield_demand"] = LINES["oilfield_demand"](site)
        props["unit_water"] = LINES["unit_water"](site)
        props["frac_activity"] = LINES["frac_activity"](site)
        props["drilling_permits"] = LINES["drilling_permits"](site)
        props["frac_water_ahead"] = LINES["frac_water_ahead"](site)
        props["oilfield_violations"] = LINES["oilfield_violations"](site)
        props["h8_spills"] = LINES["h8_spills"](site)
        props["salinity_trend"] = LINES["salinity_trend"](site)
        props["oil_wells"] = LINES["oil_wells"](site)
        props["offset_design"] = LINES["offset_design"](site)
        props["ul_surface"] = LINES["ul_surface"](site)
        props["state_lease_bids"] = LINES["state_lease_bids"](site)
        props["state_minerals"] = LINES["state_minerals"](site)
        props["state_lease_terms"] = LINES["state_lease_terms"](site)
        props["pooled_units"] = LINES["pooled_units"](site)
        props["state_easement_rates"] = LINES["state_easement_rates"](site)
        props["oilfield_water_quality"] = LINES["oilfield_water_quality"](site)
        props["brackish_band"] = LINES["brackish_band"](site)
        props["produced_water_tests"] = LINES["produced_water_tests"](site)
        props["produced_water_chemistry"] = LINES["produced_water_chemistry"](site)
        props["produced_water_permits"] = LINES["produced_water_permits"](site)
        props["seismicity"] = LINES["seismicity"](site)
        props["shaking"] = LINES["shaking"](site)
        props["seismic_response_area"] = LINES["seismic_response_area"](site)
        props["swd_screen"] = LINES["swd_screen"](site)
        props["oil_gas_wellbores"] = LINES["oil_gas_wellbores"](site)
        props["orphan_wells"] = LINES["orphan_wells"](site)
        props["commercial_waste_sites"] = LINES["commercial_waste_sites"](site)
        props["desal_plant"] = LINES["desal_plant"](site)
        props["ul_water"] = LINES["ul_water"](site)
        props["usable_water_bound"] = LINES["usable_water_bound"](site)
        props["groundwater_model"] = LINES["groundwater_model"](site)
        props["streams"] = LINES["streams"](site)
        props["road"] = LINES["road"](site)
        props["bridges"] = LINES["bridges"](site)
        props["crossings"] = LINES["crossings"](site)
        props["highway"] = LINES["highway"](site)
        props["traffic"] = LINES["traffic"](site)
        props["city"] = LINES["city"](site)
        props["tax"] = LINES["tax"](site)
        props["services"] = LINES["services"](site)
        props["soil"] = LINES["soil"](site)
        props["landcover"] = LINES["landcover"](site)
        props["structures"] = LINES["structures"](site)
        if not props.get("terrain"):
            props["terrain"] = LINES["terrain"](site)
        props["wildfire"] = LINES["wildfire"](site)
        props["severe_weather"] = LINES["severe_weather"](site)
        props["hazard_index"] = LINES["hazard_index"](site)
        props["levees"] = LINES["levees"](site)
        props["sea_level"] = LINES["sea_level"](site)
        props["tide_station"] = LINES["tide_station"](site)
        props["storm_surge"] = LINES["storm_surge"](site)
        props["radon"] = LINES["radon"](site)
        props["evacuation"] = LINES["evacuation"](site)
        props["geology"] = LINES["geology"](site)
        props["floodzones"] = LINES["floodzones"](site)
        props["flood_map_status"] = LINES["flood_map_status"](site)
        props["flood_elevations"] = LINES["flood_elevations"](site)
        props["wave_action"] = LINES["wave_action"](site)
        props["flood_map_changes"] = LINES["flood_map_changes"](site)
        props["wetlands"] = LINES["wetlands"](site)
        props["incentives"] = LINES["incentives"](site)
        props["incentive_geography"] = LINES["incentive_geography"](site)
        props["housing_market"] = LINES["housing_market"](site)
        props["agriculture"] = LINES["agriculture"](site)
        props["cropland"] = LINES["cropland"](site)
        props["air"] = LINES["air"](site)
        props["protected"] = LINES["protected"](site)
        props["historic"] = LINES["historic"](site)
        props["mineral_sites"] = LINES["mineral_sites"](site)
        props["aggregate_sites"] = LINES["aggregate_sites"](site)
        props["habitat"] = LINES["habitat"](site)
        props["project"] = LINES["project"](site)
        props["growth"] = LINES["growth"](site)
        props["power"] = LINES["power"](site)
        props["fiber"] = LINES["fiber"](site)
        props["rail"] = LINES["rail"](site)
        props["airport"] = LINES["airport"](site)
        props["property_line"] = LINES["property_line"](site)
        props["property_line_wells"] = LINES["property_line_wells"](site)
        props["environment"] = LINES["environment"](site)
        props["leaking_tanks"] = LINES["leaking_tanks"](site)
        props["cleanup_programs"] = LINES["cleanup_programs"](site)
        props["superfund_site"] = LINES["superfund_site"](site)
        props["enforcement"] = LINES["enforcement"](site)
        props["aviation"] = LINES["aviation"](site)
        props["zoning"] = LINES["zoning"](site)
        props["schools"] = LINES["schools"](site)
    props["tcad"] = tcad_line(refine)
    return {"type": "Feature",
            "geometry": {"type": "Point",
                         "coordinates": [round(t["lon"], 6), round(t["lat"], 6)]},
            "properties": {k: v for k, v in props.items() if v is not None}}


def manifest_entry(county: str, screen: dict, count: int) -> dict:
    params = screen.get("_params", {})
    basis = screen.get("_value_basis", "assessed_land")
    verified = screen.get("_spec_verified", False)
    note = ("Value leads: assessed 45–95% below their own ~2-mile, same-size-band "
            "neighborhood, inside the county's top-30% value areas. The score IS "
            "the discount. Assessed is not asking — every dot is a lead to pull "
            "comps on, not a price.")
    if basis == "market_total_improvement_blind":
        note += (" CAVEAT: this county publishes neither land value nor year built; "
                 "discounts are measured against total market values and partly "
                 "reflect the neighbors' houses. Measured against the appraisal "
                 "district's live records on 2,000 Travis leads: 15% of the "
                 "deepest-discount 400 carry real structures, rising to 47% by "
                 "rank 2,000, and only 1.6% overall are confirmed vacant AND "
                 "still cheap on a land basis. Treat unrefined leads here as "
                 "candidates for checking, not findings.")
    if not verified:
        note += " County rules not yet verified — yield figures are floors, not law."
    return {
        "key": f"leads_{slug(county)}",
        "county": county,
        "strategy": "value_leads",
        "kind": "leads",
        "label": f"{county} — Value leads (score = % discount)",
        "count": count,
        # The slider's range IS the screen's band, converted: a hardcoded
        # 45–95 silently lied the moment anyone ran --ratio-max, hiding every
        # lead below the assumed floor.
        "score_min": round((1 - params.get("ratio_max", 0.55)) * 100, 1),
        "score_max": round((1 - params.get("ratio_floor", 0.05)) * 100, 1),
        "geometry": "Point",
        "provisional": not verified,
        "note": note,
        "excluded": [{"reason": k, "count": v} for k, v in
                     sorted(screen.get("_excluded", {}).items(), key=lambda kv: -kv[1])
                     if v][:3],
        "attribution": ["Derived from TxGIO StratMap parcel attributes — local use only, not redistributed"],
        "redacted": False,
    }


def write_manifest(man: str, entries: list) -> list:
    """Read app/leads.json, merge these entries, write it back — under one
    advisory lock and by atomic replace, because the post-chain runs three
    exporters at once and a plain read-modify-write loses whichever county
    wrote second, or leaves the map reading half a file."""
    import fcntl
    with open(man + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        existing = []
        if os.path.exists(man):
            try:
                with open(man, encoding="utf-8") as fh:
                    existing = json.load(fh)
            except (json.JSONDecodeError, OSError):
                existing = []
        out = merge_manifest(existing, entries)
        tmp = man + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
        os.replace(tmp, man)
        fcntl.flock(lk, fcntl.LOCK_UN)
    return out


def merge_manifest(existing: list, entries: list) -> list:
    """Upsert freshly exported entries into the stored manifest, by key.

    A one-county refresh must not truncate the other counties' entries —
    the manifest is shared state, not this run's output. Pure; unit-tested.
    """
    merged = {e["key"]: e for e in existing}
    merged.update({e["key"]: e for e in entries})
    # A stored key with a space in it names a file the map cannot reliably
    # fetch, and it is always the pre-slug form of a key that now exists
    # alongside it — so leaving it in shows the county TWICE in the dropdown,
    # once working and once 404ing. Dropped only when the slugged twin is
    # present, so a county not yet re-exported keeps the entry it has rather
    # than vanishing from the product.
    for k in [k for k in merged if " " in k]:
        if k.replace(" ", "_") in merged:
            del merged[k]
    # Grouped by STRATEGY, then county — not by key. Sorting on the key alone
    # buried the 109 energy datasets inside the E's of a 362-entry county list,
    # because "leads_energy_ector" sorts between "leads_edwards" and
    # "leads_ellis". Two products sharing one dropdown have to stay two
    # products in it.
    return sorted(merged.values(),
                  key=lambda e: (e.get("strategy") or "", e.get("county") or e["key"]))


def export(county: str) -> dict | None:
    src = os.path.join(ROOT, "cad_local", f"{county}.value_screen.json")
    if not os.path.exists(src):
        print(f"  {county}: no value screen output — run bulk/value_screen.py first")
        return None
    with open(src, encoding="utf-8") as fh:
        screen = json.load(fh)
    vets, refines = {}, {}
    vet_path = os.path.join(ROOT, "cad_local", f"{county}.vet.json")
    if os.path.exists(vet_path):
        with open(vet_path, encoding="utf-8") as fh:
            vets = json.load(fh).get("parcels", {})
    ref_path = os.path.join(ROOT, "cad_local", f"{county}.tcad_refine.json")
    if os.path.exists(ref_path):
        with open(ref_path, encoding="utf-8") as fh:
            refines = json.load(fh).get("parcels", {})
    market = load_market(county)             # a licensed feed or a hand entry, or nothing
    feats = []
    for i, t in enumerate(screen.get("targets", []), start=1):
        f = feature(t, i, vets.get(t["apn"]), refines.get(t["apn"]), market.get(t["apn"]))
        if f:
            feats.append(f)
    fc = {"type": "FeatureCollection", "features": feats}
    key = f"leads_{slug(county)}"
    w = leadfile.write(APP, key, fc)               # compact, atomic, proven equal before it replaces anything
    entry = manifest_entry(county, screen, len(feats))
    entry.update(file=os.path.basename(w["path"]), format=leadfile.FORMAT,
                 **leadfile.freshness({"value_screen": src, "vet": vet_path, "tcad_refine": ref_path}))
    print(f"  {county}: {len(feats):,} leads -> {os.path.basename(w['path'])} "
          f"({w['bytes'] / 1e6:.2f} MB; {w['plain_bytes'] / 1e6:.1f} MB as plain GeoJSON)")
    return entry


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    if args.all:
        # Validated against the 254-county roster, not inferred from filenames:
        # a stray cad_local/lead_history.value_screen.json otherwise becomes a
        # county named "lead_history" on the map. See platform/bulk/counties.py.
        sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
        import counties as _cty
        counties = _cty.report(os.path.join(ROOT, "cad_local"),
                               ".value_screen.json", "value screen")
    elif args.county:
        counties = [args.county]
    else:
        sys.exit("--county <name> or --all")
    entries = [e for c in counties if (e := export(c))]
    man = os.path.join(APP, "leads.json")
    out = write_manifest(man, entries)
    print(f"wrote {man}: {len(out)} lead dataset(s) "
          f"({len(entries)} refreshed), "
          f"{sum(e['count'] for e in out):,} leads, {date.today().isoformat()}")


if __name__ == "__main__":
    main()
