#!/usr/bin/env python3
"""
export_energy_leads — put product #2's ranked parcels on the map.

    python3 platform/etl/export_energy_leads.py --county Midland
    python3 platform/etl/export_energy_leads.py --all

Reads the enriched inventory in cad_local/<County>.json — plays, isopach
brackets, wells, aquifers, districts — scores it with energyscore, and writes:

    app/leads_energy_<county>.geojson    one Point per ranked parcel
    app/leads.json                       the manifest index.html already reads

ONE TOOL, NOT TWO, and that is a measurement rather than a shortcut. Product #1
splits screening (bulk/value_screen.py) from formatting (export_leads.py)
because its scoring is expensive — gates, ordinance lookups, live water-district
feeds. energyscore is arithmetic over fields already on the record: 82,000
parcels a second, the whole 2.6M-parcel play inventory in half a minute. A
staging file would cost more to write and read than the work it saved.

RANKED BY THE LOWER BOUND OF THE BAND, never the headline score. The band is
wide exactly where little has been measured, so ranking on the midpoint floats
unexamined parcels to the top on the strength of what nobody has checked. The
low end is the part we can defend: "this is at least this good". A parcel that
might be 90 and might be 40 does not outrank one that is solidly 70.

WHAT THIS IS NOT. Not a minerals claim. Whether an owner severed the estate under
a parcel, and to whom, is a deed-records question — measured on 23,501 Reeves CAD
records, the free layers carry zero mineral accounts. Every popup says so. A
high score means the rock is good, someone has drilled nearby, and nothing
visible encumbers the surface; it never means the minerals are for sale.

LICENSE LINE, same as export_leads: these derive from StratMap attribute rows,
so they are gitignored and never committed. Owner names do not enter the export.
"""

from __future__ import annotations
import argparse, json, os, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
APP = os.path.join(ROOT, "platform", "app")

import energyscore as es                                          # noqa: E402
import pooledunits                                                # noqa: E402
from landingest import outline_geometry                                  # noqa: E402
from export_leads import write_manifest, slug                           # noqa: E402
from enrich_legal import subdivision_of                                 # noqa: E402


def _cad_load(path):
    """County files may be gzipped at rest (platform/bulk/cadio); sniff, never assume."""
    import importlib.util as _ilu, os as _os
    _spec = _ilu.spec_from_file_location(
        "cadio", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "bulk", "cadio.py"))
    assert _spec is not None and _spec.loader is not None
    _m = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_m)
    return _m.load(path)

TOP_N = 400          # per county; product #1 averages ~320 leads a county
MIN_SUBS = 2         # a parcel scored on one sub-score is not a ranked lead

# THE ANGLE IS THE PRODUCT, and the score alone is not.
#
# Measured across 72,126 Midland parcels the composite spans 52 to 60 — eight
# points for a whole county — because 35% of the weight is resource and every
# parcel in a county sits over the same rock. Sorting on that number puts 400
# indistinguishable tracts on the map. What a mineral buyer actually sorts on
# is the ACQUISITION THESIS, and those are categorical: a stranded interest, a
# dead well, undrilled acreage in proven rock. So each parcel carries the angle
# that makes it worth a call, the export covers every angle rather than 400
# copies of the commonest one, and the score ranks WITHIN an angle.
#
# WHAT IS MISSING FROM THIS LIST IS THE MOST VALUABLE ENTRY. "Wells on the
# parcel, none of them active" is the visible signature of a lapsed lease, and
# it is unanswerable without a parcel BOUNDARY: a well 300 m from a centroid
# may be on this parcel or the neighbour's. Boundaries have been pulled for 2
# parcels statewide, so LAPSED and HELD resolve zero times and are deliberately
# absent rather than faked from centroid distance. NEAR-DEAD is the nearest
# available fact and is NOT the same claim — it says a dead well is within
# 400 m of the centroid, which is the neighbourhood's well until a boundary
# says otherwise.
ANGLE_NOTE = {
    # The two that need a boundary. Both were unreachable when this was written
    # and both are real now that rings_bulk runs — Karnes alone has 654 LAPSED?
    # and 1,802 HELD.
    "LAPSED?":   "well(s) ON the parcel, none of them active, AND no live well "
                 "within 1,600 m — nothing visible is holding this by "
                 "production. The strongest lapsed-lease candidate the free "
                 "layers can produce, and still a candidate: confirming it "
                 "needs production history and the deed records",
    # The angle that stopped LAPSED? from being a lie. Measured on Karnes: of
    # 654 parcels carrying only plugged wells, 62% had an active well within
    # 800 m and 89% within 1,600 m. Calling those lapsed would be wrong nine
    # times in ten.
    "POOLED?":   "well(s) ON the parcel and none active, BUT a live well "
                 "within 1,600 m; or its center lies in a unit the General "
                 "Land Office files as producing or held by production — Texas "
                 "horizontals are drilled on 640-1,280 acre units and one "
                 "producer holds the whole unit, so the lease here is most "
                 "likely alive whatever the wells on it show",
    # HELD is not a bad parcel, it is a DIFFERENT purchase, and the score must
    # not be read as ranking one buyer's target above the other's. An active
    # well means an existing royalty stream, which is the most valuable thing a
    # mineral buyer can acquire — and it means the leasehold is spoken for.
    "HELD":      "active well(s) ON the parcel — the leasehold is taken, and "
                 "that is exactly what makes it a ROYALTY purchase rather than "
                 "a lease one: production is already running",
    "ORPHAN":    "orphan well nearby — operator gone, interest often stranded, "
                 "and a plugging liability that comes with it",
    "NEAR-DEAD": "a plugged or dry well within 400 m of the centroid — someone "
                 "drilled here and stopped. NOT a lapsed-lease finding: without "
                 "a parcel boundary there is no telling whose well it is",
    "OFFSET":    "a live well within 400 m — the rock is proven here, and "
                 "someone is very likely already holding it",
    "UNDRILLED": "searched and no well within 400 m — proven play, nobody has "
                 "drilled it",
}


def angle(rec: dict) -> str | None:
    """The reason this parcel is worth a call. None means nothing has looked."""
    on = rec.get("parcel.wells_on_site")
    live = rec.get("parcel.wells_live_on_site")
    near = rec.get("parcel.nearest_well_m")
    st = (rec.get("parcel.nearest_well_status") or "").upper()
    # Most specific claim wins. An orphan well is both an opportunity and a
    # liability and outranks the rest because it changes who you negotiate with.
    if rec.get("parcel.orphan_well_near"):
        return "ORPHAN"
    if on and live:                            # needs a boundary; see above
        return "HELD"
    # The units the State has a part in are on the General Land Office's map,
    # and one filed as producing, or as held by production, holds the leases in
    # it wherever its well is: with dead wells alone on the parcel, with
    # another's well near, and with none, which is no undrilled ground then.
    looked = on or near is not None or rec.get("parcel.wells_checked_m")
    if looked and pooledunits.produces(rec.get("location.lat"), rec.get("location.lon")):
        return "POOLED?"
    if on:
        # A dead wellbore is only a lapse if nothing nearby is holding the
        # unit. Absent the live-well pass this cannot be told apart, so the
        # weaker of the two claims is the one made.
        near_live = rec.get("parcel.nearest_live_well_m")
        checked = rec.get("parcel.live_well_checked_m")
        if near_live is not None:
            return "POOLED?"
        return "LAPSED?" if checked else "POOLED?"
    if near is not None:
        dead = st.startswith("PLUGGED") or "DRY HOLE" in st or "CANCELED" in st
        return "NEAR-DEAD" if dead else "OFFSET"
    if rec.get("parcel.wells_checked_m"):
        return "UNDRILLED"
    return None                                # never searched — not a lead


def stratify(ranked: list, top_n: int) -> list:
    """Round-robin across angles so every thesis reaches the map.

    Straight top-N by score returns the commonest angle almost exclusively —
    UNDRILLED is 58.8% of the play inventory and scores highest, so it would
    crowd out the 9,455 orphan-well parcels entirely. Ranking is preserved
    inside each angle; only the interleaving is round-robin.
    """
    buckets: dict[str, list] = {}
    for row in ranked:
        buckets.setdefault(row[4], []).append(row)
    for b in buckets.values():
        b.sort(key=lambda t: -t[0])
    out, i = [], 0
    while len(out) < top_n:
        took = False
        for a in sorted(buckets):
            if i < len(buckets[a]):
                out.append(buckets[a][i])
                took = True
                if len(out) >= top_n:
                    break
        if not took:
            break
        i += 1
    return out


def _thickness(rec: dict) -> str | None:
    """Combined pay as a BRACKET. Isopachs are contour lines, so a parcel sits
    between two of them; collapsing that to one number would launder a contour
    map into a measurement it never was."""
    th = rec.get("parcel.play_thickness_ft") or {}
    lo = sum(b["lo"] for b in th.values() if b)
    hi = sum(b["hi"] for b in th.values() if b)
    if not hi:
        return None
    open_ended = any(not b.get("confident") for b in th.values() if b)
    return (f"{lo:,.0f}–{hi:,.0f} ft"
            + (" (at least — open bracket)" if open_ended else "")
            + f" across {len(th)} bench(es)")


def _wells_line(rec: dict) -> str | None:
    """One row about wells, most specific claim first. A well ON the parcel
    outranks one near it; a measured absence is stated rather than left blank,
    because blank is what 'never looked' looks like."""
    on = rec.get("parcel.wells_on_site")
    near = rec.get("parcel.nearest_well_m")
    checked = rec.get("parcel.wells_checked_m")
    bits = []
    if on:
        live = rec.get("parcel.wells_live_on_site")
        bits.append(f"{on} well(s) on the parcel"
                    + (f", {live} still active" if live else ", none active"))
    elif near is not None:
        st = (rec.get("parcel.nearest_well_status") or "well").lower()
        bits.append(f"{st} {near:,.0f} m away")
    elif checked:
        bits.append(f"no well within {checked:,.0f} m — undrilled")
    if rec.get("parcel.orphan_well_near"):
        bits.append("ORPHAN well nearby — plugging liability")
    if not bits:
        return None
    return " · ".join(bits) + " — surface facts, not a minerals answer"


def _takeaway_line(rec: dict) -> str | None:
    """One row about getting the product out. Gas first, because gas is the
    commodity that strands — crude moves by truck at a price, gas does not."""
    gas = rec.get("parcel.gas_pipeline_m")
    any_m = rec.get("parcel.pipeline_m")
    checked = rec.get("parcel.pipeline_checked_m")
    if gas is not None:
        com = (rec.get("parcel.gas_pipeline_commodity") or "gas").lower()
        d = rec.get("parcel.pipeline_diameter_in")
        return (f"{com} line {gas:,.0f} m away"
                + (f', {d:g}" nearest' if isinstance(d, (int, float)) and d else "")
                + " — proximity, not contracted capacity")
    if any_m is not None:
        com = (rec.get("parcel.pipeline_commodity") or "pipeline").lower()
        return (f"{com} line {any_m:,.0f} m away, but NO gas line within reach "
                "— gas would need a new gathering tie")
    if checked:
        return (f"no pipeline within {checked/1000:,.0f} km — takeaway would have "
                "to be built")
    return None


def feature(apn: str, rec: dict, sc: dict, rank: int, ang: str | None = None) -> dict | None:
    """One ranked parcel as a map feature. Pure; unit-tested in test_etl."""
    lon, lat = rec.get("location.lon"), rec.get("location.lat")
    if lon is None or lat is None or sc.get("score") is None:
        return None
    subs = sc["subscores"]
    measured = [k for k, v in subs.items() if v.value is not None]
    aq = rec.get("parcel.aquifers")
    gcd = rec.get("parcel.gcd")
    ang = ang or angle(rec)
    props = {
        "rank": rank,
        "angle": ang,
        "why": ANGLE_NOTE.get(ang or ""),
        "score": sc["score"],                    # the slider filters on this
        "band_lo": sc["band"][0], "band_hi": sc["band"][1],
        "apn": apn,
        "acres": round(rec["parcel.gross_acres"], 2)
                 if rec.get("parcel.gross_acres") is not None else None,
        "play": ", ".join(rec.get("parcel.plays") or []) or None,
        "pay": _thickness(rec),
        "wells": _wells_line(rec),
        "takeaway": _takeaway_line(rec),
        "cleanup": ((f"OPEN {rec.get('parcel.cleanup_open_kind') or 'cleanup'} site "
                     f"{rec['parcel.cleanup_open_m']:,.0f} m away — a live "
                     f"remediation obligation")
                    if rec.get("parcel.cleanup_open_m") is not None else
                    (f"closed cleanup site {rec['parcel.cleanup_closed_m']:,.0f} m "
                     f"— remediated and signed off, but it happened here")
                    if rec.get("parcel.cleanup_closed_m") is not None else None),
        "cotenancy": (f"{rec['parcel.cotenant_accounts']} accounts share this tract"
                      + (f" under {rec['parcel.cotenant_owners']} owners"
                         if rec.get("parcel.cotenant_owners") else "")
                      + " — acreage shown is the WHOLE tract, not this account's "
                        "share. Undivided interests, not proof of severance"
                      if (rec.get("parcel.cotenant_accounts") or 0) > 1 else None),
        "disposal": (f"disposal well {rec['parcel.disposal_well_m']:,.0f} m — "
                     "distance only, no capacity or headroom is published"
                     if rec.get("parcel.disposal_well_m") is not None
                     else "no disposal well within reach — produced water must be trucked"
                     if rec.get("parcel.pipeline_checked_m") else None),
        # The engines disagree about what a district MEANS — a wall in product
        # #1, a counterparty in product #2 — so the row says which reading.
        "district": (" and ".join(x.strip() for x in str(gcd).split(" / ")) + " — permit required to pump"
                     if gcd and gcd != "NONE"
                     else "outside every groundwater district" if gcd == "NONE" else None),
        "aquifer": (" + ".join(aq) + " — extent only, no yield or water-right claim"
                    if aq else "no major aquifer mapped" if aq == [] else None),
        "land_val": rec.get("parcel.land_value"),
        # The PLAT NAME, never the description. This read rec["_legal"] and
        # put the appraisal district's whole legal description into a public
        # map product — the popup names a lead by its subdivision, and it was
        # rendering forty characters of a legal description instead.
        "legal": subdivision_of(rec.get("_legal")),
        # Confidence is not decoration. Say what was measured and what the
        # ranking actually rests on, since the band is only honest if the
        # reader knows it is a band.
        # len(subs), not a literal. The literal read "scored on 6 of 5" the
        # moment takeaway was added — a denominator that cannot go stale is
        # cheaper than remembering to update one.
        "confidence": (f"{sc['confidence']:.0%} — scored on {len(measured)} "
                       f"of {len(subs)}: "
                       + ", ".join(measured)),
        # Stated on EVERY feature, not once in a legend somebody scrolls past.
        "flags": "private mineral severance UNKNOWN — no free layer carries it",
    }
    # Prefixed so they cannot be mistaken for landscore's sub-scores. `water`
    # exists in both engines and means opposite things: a constraint there, an
    # asset here. An unprefixed key would let the map's colour selector paint
    # one engine's numbers with the other's meaning.
    for k, v in subs.items():
        if v.value is not None:
            # One decimal. The continuous distance terms produce values like
            # 65.3264479018664, which is precision the inputs do not have and
            # bytes the map does not need.
            props[f"e_{k}"] = round(v.value, 1)
    # THE REAL TRACT WHERE WE HAVE IT. rings_bulk recovered 1,340,301 parcel
    # boundaries, and index.html already draws Polygon and Point from the same
    # source — parcels-fill filters on geometry-type — so shapes cost no app
    # change and show a buyer the 630-acre section rather than a dot on it.
    # A centroid is a placeholder for a boundary; where the boundary exists,
    # drawing the placeholder instead is throwing away the better answer.
    geom = outline_geometry(rec) or {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]}
    return {"type": "Feature", "geometry": geom,
            "properties": {k: v for k, v in props.items() if v is not None}}


def rank_key(sc: dict) -> float:
    """Rank on the DEFENSIBLE end of the band. See the module docstring."""
    return sc["band"][0]


def manifest_entry(county: str, count: int, scored: int, lo: float, hi: float,
                   mix: dict | None = None, geometry: str | None = None) -> dict:
    return {
        "key": f"leads_energy_{slug(county)}",
        "county": county,
        "strategy": "energy_leads",
        "kind": "leads",
        "label": f"{county} — Energy (score = resource + access)",
        "count": count,
        "score_min": round(lo, 1),
        "score_max": round(hi, 1),
        "geometry": geometry or "Point",
        "provisional": True,
        "note": ("Product #2: what is UNDER the parcel, not what can be built on it. "
                 "Five sub-scores — resource (plays, pay thickness, depth), proven "
                 "(offset wells and their status), availability (visible encumbrance), "
                 "water (frac supply and who regulates it), liability (orphan wells). "
                 f"Ranked by the LOW end of each parcel's band across {scored:,} scored "
                 "parcels, so a wide band from thin data cannot float a parcel to the "
                 "top. PRIVATE MINERAL SEVERANCE IS UNKNOWN — whether an owner severed the estate, "
                 "and to whom, is a deed-records question and no free layer answers it. "
                 "A high score means good rock with drilling nearby and no visible "
                 "surface encumbrance; it never means the minerals are for sale. "
                 "Each parcel carries an ANGLE — the reason it is worth a call — "
                 "because within one county the score spans only about eight "
                 "points: the rock is the county's, the angle is the parcel's. "
                 "THE ANGLES ARE NOT A RANKING OF BUYERS. LAPSED? is a lease "
                 "candidate only where NO live well sits within 1,600 m, and no "
                 "unit the General Land Office files as producing or held by "
                 "production lies over the CENTROID, because "
                 "Texas horizontals are drilled on 640-1,280 acre pooled units "
                 "and one producer holds every tract in one — measured on "
                 "Karnes, 89% of parcels whose own wells are all plugged have a "
                 "live well inside that radius, and those are POOLED?, not "
                 "lapsed. HELD carries an active well and is therefore a "
                 "ROYALTY purchase, not a worse parcel. The composite scores "
                 "HELD lower because an active well means the leasehold is "
                 "taken — read the angle, not only the number. NEAR-DEAD is a "
                 "weaker claim than either: a dead well within 400 m of the "
                 "CENTROID, which is the neighbourhood's well until a boundary "
                 "says whose it is."),
        "angles": [{"angle": k, "count": v} for k, v in sorted((mix or {}).items())],
        "excluded": [],
        "attribution": [
            "Parcels: TxGIO StratMap attributes — local use only, not redistributed",
            "Wells: Railroad Commission of Texas public map service",
            "Pooled units: Texas General Land Office, Energy Resources map service",
            "Plays and isopachs: U.S. Energy Information Administration",
            "Aquifers and groundwater districts: Texas Water Development Board",
        ],
        "redacted": False,
    }


def export(county: str, top_n: int = TOP_N) -> dict | None:
    src = os.path.join(ROOT, "cad_local", f"{county}.json")
    if not os.path.exists(src):
        print(f"  {county}: no cad_local file")
        return None
    data = _cad_load(src)                      # plain or gzipped at rest

    ranked = []
    for apn, rec in data.items():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        ang = angle(rec)
        if ang is None:            # nothing has looked here — not a lead
            continue
        sc = es.score(rec)
        if sc["score"] is None:
            continue
        if sum(1 for v in sc["subscores"].values() if v.value is not None) < MIN_SUBS:
            continue
        ranked.append((rank_key(sc), apn, rec, sc, ang))
    if not ranked:
        print(f"  {county}: nothing scored — run bulk/energy_enrich.py first")
        return None
    feats = []
    for i, (_, apn, rec, sc, ang) in enumerate(stratify(ranked, top_n), start=1):
        f = feature(apn, rec, sc, i, ang)
        if f:
            feats.append(f)
    dest = os.path.join(APP, f"leads_energy_{slug(county)}.geojson")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh)
    lo = min(f["properties"]["score"] for f in feats)
    hi = max(f["properties"]["score"] for f in feats)
    mix = {}
    for f in feats:
        a = f["properties"].get("angle")
        mix[a] = mix.get(a, 0) + 1
    npoly = sum(1 for f in feats if f["geometry"]["type"] != "Point")
    geom = ("Polygon" if npoly == len(feats) else
            "Point" if npoly == 0 else "Mixed")
    print(f"  {county}: {len(feats):,} of {len(ranked):,} scored "
          f"-> {os.path.basename(dest)}  (score {lo:.0f}–{hi:.0f}, "
          f"{npoly:,} with boundaries)  "
          + " ".join(f"{k}:{v}" for k, v in sorted(mix.items())))
    return manifest_entry(county, len(feats), len(ranked), lo, hi, mix, geom)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true",
                    help="every county the energy enrichment has completed")
    ap.add_argument("--top", type=int, default=TOP_N)
    args = ap.parse_args()
    if args.all:
        led = os.path.join(ROOT, "cad_local", ".energy_enrich.json")
        with open(led, encoding="utf-8") as fh:
            counties = sorted(json.load(fh))
    elif args.county:
        counties = [args.county]
    else:
        sys.exit("--county <name> or --all")

    entries = [e for c in counties if (e := export(c, args.top))]
    man = os.path.join(APP, "leads.json")
    out = write_manifest(man, entries)
    energy = [e for e in out if e.get("strategy") == "energy_leads"]
    print(f"wrote {man}: {len(out)} dataset(s), {len(energy)} energy "
          f"({sum(e['count'] for e in energy):,} ranked parcels), "
          f"{date.today().isoformat()}")


if __name__ == "__main__":
    main()
