#!/usr/bin/env python3
"""
value_screen — find parcels priced below their neighborhood, honestly.

    python3 platform/bulk/value_screen.py --county Llano
    python3 platform/bulk/value_screen.py --all
    python3 platform/bulk/value_screen.py --selftest

THE IDEA. Anyone can sort a county by $/acre; the list is garbage because
cheap-per-acre usually means broken — landlocked, flood-drowned, un-subdividable,
or an ag-productivity artifact. This screen finds parcels that are cheap
RELATIVE TO THEIR OWN NEIGHBORS IN THEIR OWN SIZE CLASS, inside neighborhoods
the county's own values say are expensive — and then hands the survivors to the
engine, whose verified county rules and gates are what separate "cheap because
broken" from "cheap because nobody looked."

THE ARITHMETIC, and why each piece exists:
  * $/acre falls with size everywhere (a half-acre lot always out-prices a
    ranch per acre), so a parcel is only ever compared to its own SIZE BAND.
    Comparing across bands is how naive screens fill up with big tracts.
  * "Neighborhood" is a 3x3 block of ~2 km grid cells around the parcel. The
    local median needs at least MIN_COMPS same-band neighbors or it falls back
    to the county band median with a lower confidence — a median of three
    parcels is an anecdote.
  * value_ratio = own $/acre divided by the local band median. Low is cheap.
  * area_percentile ranks the neighborhood's overall value level within the
    county. High percentile + low ratio is the target: cheap dirt in an
    expensive place.

WHAT IT REFUSES TO CALL A DEAL (each exclusion is counted and reported):
  * assessed-value artifacts: 10+ acres under ~$500/ac is almost always an
    ag-PRODUCTIVITY value, not a market opinion. Flagged, never ranked.
  * public owners (the engine's own PUBLIC_OWNER list) — a park is not a lead.
  * value stubs (no land value on record) and partial interests where the
    enrichment says so.

ASSESSED IS NOT ASKING. County land values lag and smooth the market; a low
ratio here is a LEAD — a reason to pull comps and call — not a price. The
output says so on every row, and nothing here feeds a bid directly.

Output: cad_local/<County>.value_screen.json (gitignored with the rest of the
licensed data) plus a ranked terminal report.
"""

from __future__ import annotations
import argparse, json, os, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from landspec import (load, county_floor_detail, yield_bound, places_for, Parcel,  # noqa: E402
                      recompute_readiness,
                      PUBLIC_OWNER)
from landoverlay import Overlays                                     # noqa: E402
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import cadio                                                       # noqa: E402


def _provisional(name: str) -> dict:
    """Statutory floors only — the same shape score_to_db.provisional_county
    builds, kept here so the screen has no dependency on the ETL package."""
    return {"name": name, "lot_size_rules": [], "groundwater_districts": [],
            "gates": [], "platting": {}, "completeness": {"ready_to_score": False}}

CELL = 0.02                  # ~2.2 km N-S; neighborhood is the 3x3 block
MIN_COMPS = 8                # fewer local same-band comps -> county fallback
AG_ARTIFACT_VPA = 500.0      # $/ac floor under which a 10+ ac value is productivity, not market
ANY_ARTIFACT_VPA = 250.0     # under this at 2+ ac the "value" is a token, not an opinion
RATIO_FLOOR = 0.05           # a 95%+ discount to assessment is a category error, not a deal

# The legal description often CONFESSES why a parcel is cheap. Llano's first
# screen run surfaced five "bargains": a subdivision RESERVE, two tracts marked
# UNDERWATER, one "BELOW THE 1020" (Lake LBJ's contour), and an LCRA EASEMENT.
# The county had them right all along — the screen must read the confession.
_UNBUILDABLE = None
def _unbuildable(text: str) -> bool:
    global _UNBUILDABLE
    if _UNBUILDABLE is None:
        import re
        # Two rules learned by auditing real leads:
        #  * PARK must be a DESIGNATION, never a name — "REGENT PARK UNIT 4"
        #    is a subdivision, "LOT PARK" / "PARK AREA" / "(PARK)" is a park.
        #    Streets and roads follow the same grammar.
        #  * "COMMON ARE" (sic) — CAD field truncation cuts the A off; match
        #    the stem. "1-D-1 OPEN SPACE" is ag-valuation language: not a
        #    common area, but the assessed value is a productivity schedule,
        #    so the "discount" is fake either way. Both leave the leads.
        # RESERVE follows the park rule too: "THE RESERVE AT FALLING WATER
        # LOT 51" is a luxury subdivision; "LOT RESERVE 'C'" / "(RESERVE
        # TR)" / "RESERVE AREA" is the strip nobody may build on.
        _UNBUILDABLE = re.compile(
            r"UNDERWATER|SUBMERGED|BELOW THE \d{3,4}|"
            r"LOTS?\s+(?:\S{1,6}\s+)?RESERVE|\(RESERVE\b[^)]*\)|"
            r"RESERVE\s+(?:AREA|TR(?:ACT)?S?\b|LOTS?\b)|\bEASEMENT\b|"
            r"COMMON\s+ARE|GREENBELT|GREEN\s?SPACE|OPEN\s?SPACE|\b1-?D-?1\b|"
            r"\bLOT\s+(?:STREETS?|ROADS?|PARKS?)\b|\((?:STREETS?|PARKS?)\)|"
            r"\b(?:STREETS|ROADS)\s+IN\b|PARK\s+AREA\b|DRAINAGE|DETENTION|"
            r"RIGHT[- ]OF[- ]WAY|\bROW\b|WELL\s?SITE|LIFT\s?STATION|\bPOA\b|"
            r"\bHOA\b|AMENITY|CEMETERY|CLUBHOUSE", re.I)
    return bool(text and _UNBUILDABLE.search(text))
BANDS = [(0.0, 0.5), (0.5, 2.0), (2.0, 10.0), (10.0, 40.0), (40.0, 160.0), (160.0, float("inf"))]


def band_of(acres: float) -> int:
    for i, (lo, hi) in enumerate(BANDS):
        if lo <= acres < hi:
            return i
    return len(BANDS) - 1


def band_label(i: int) -> str:
    lo, hi = BANDS[i]
    return f"{lo:g}–{hi:g} ac" if hi != float("inf") else f"{lo:g}+ ac"


def _median(xs: list) -> float:
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


_OV = "unset"


def _overlays():
    """Overlays, loaded once per process. None if the layers are absent —
    a missing overlay means the zone is UNKNOWN, and the caller keeps the
    old non-recharge default rather than inventing a zone."""
    global _OV
    if _OV == "unset":
        try:
            _OV = Overlays()
        except Exception:
            _OV = None
    return _OV


SCREEN_FIELDS = ("_legal", "_mkt_value", "_owner", "_year_built", "location.lat", "location.lon",
                 "ownership.owner_out_of_state", "ownership.tenure_years", "parcel.gross_acres",
                 "parcel.land_value", "parcel.sfha_fraction", "parcel.water_ccn")


def screen_county(county: str, spec: dict, min_acres: float = 2.0,
                  ratio_max: float = 0.55, area_pct_min: float = 0.70) -> dict:
    path = os.path.join(ROOT, "cad_local", f"{county}.json")
    # Streamed, not loaded (cadio.read_lite): the screen reads a dozen fields
    # of every parcel, and a giant county loaded whole is eight gigabytes.
    data = {k: v for k, v in cadio.read_lite(path, SCREEN_FIELDS)[0].items()
            if isinstance(v, dict) and not k.startswith("_")}
    enr_path = os.path.join(ROOT, "cad_local", f"{county}.enrichment.json")
    enrich = {}
    if os.path.exists(enr_path):
        with open(enr_path, encoding="utf-8") as fh:
            enrich = json.load(fh).get("parcels", {})

    # ---- pass 1: usable rows, binned --------------------------------------
    rows = {}                                   # apn -> (vpa, acres, cell, band)
    cells: dict[tuple, dict[int, list]] = {}    # cell -> band -> [vpa]
    excl = {"no_value": 0, "no_centroid": 0, "ag_artifact": 0,
            "public_owner": 0, "partial_interest": 0,
            "encumbered_by_legal": 0, "token_value": 0}
    # Which value is the basis? land_value when the county publishes one.
    # Where it publishes only TOTAL market value (Travis, Williamson), market
    # stands in for land ONLY on parcels with no recorded improvement — and
    # both the comps and the targets are then vacant-to-vacant, at lower
    # confidence, with the basis named on every row.
    sample = list(data.values())[:2000]
    lv_share = sum(1 for r in sample if r.get("parcel.land_value")) / max(len(sample), 1)
    mkt_basis = lv_share < 0.05      # a few stray land values must not mask an all-market county
    yb_share = sum(1 for r in sample if r.get("_year_built")) / max(len(sample), 1)
    # market basis with no improvement evidence at all is the weakest mode this
    # screen runs in: a vacant lot "95% under" improved neighbors is mostly
    # measuring the houses. Say so on the county, not in a footnote.
    improvement_blind = mkt_basis and yb_share < 0.05
    excl["improved_mkt_basis"] = 0
    for apn, r in data.items():
        if mkt_basis:
            if r.get("_year_built"):
                excl["improved_mkt_basis"] += 1
                continue
            v = r.get("_mkt_value")
        else:
            v = r.get("parcel.land_value")
        a = r.get("parcel.gross_acres")
        lat, lon = r.get("location.lat"), r.get("location.lon")
        if not v or not a or a <= 0:
            excl["no_value"] += 1
            continue
        if lat is None or lon is None:
            excl["no_centroid"] += 1
            continue
        owner = str(r.get("_owner") or "")
        if owner and PUBLIC_OWNER.search(owner):
            excl["public_owner"] += 1
            continue
        if (enrich.get(apn, {}).get("legal") or {}).get("partial_interest"):
            excl["partial_interest"] += 1
            continue
        if _unbuildable(str(r.get("_legal") or "")):
            excl["encumbered_by_legal"] += 1
            continue
        vpa = v / a
        if a >= 2 and vpa < ANY_ARTIFACT_VPA:
            excl["token_value"] += 1
            continue
        if a >= 10 and vpa < AG_ARTIFACT_VPA:
            # a market opinion this low on this much land is not a market
            # opinion — it is the ag-productivity schedule leaking through
            excl["ag_artifact"] += 1
            continue
        cell = (int(lat / CELL), int(lon / CELL))
        b = band_of(a)
        rows[apn] = (vpa, a, cell, b)
        cells.setdefault(cell, {}).setdefault(b, []).append(vpa)

    county_band_median = {b: _median([vpa for c in cells.values() for vpa in c.get(b, [])] or [0])
                          for b in range(len(BANDS))}

    # neighborhood medians: 3x3 block around each populated cell
    def hood(cell):
        cy, cx = cell
        return [(cy + dy, cx + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]

    hood_median: dict[tuple, dict[int, tuple[float, int]]] = {}
    hood_level: dict[tuple, float] = {}
    for cell in cells:
        merged: dict[int, list] = {}
        allv: list = []
        for c2 in hood(cell):
            for b, vs in cells.get(c2, {}).items():
                merged.setdefault(b, []).extend(vs)
                allv.extend(vs)
        hood_median[cell] = {b: (_median(vs), len(vs)) for b, vs in merged.items()}
        hood_level[cell] = _median(allv)

    levels = sorted(hood_level.values())

    def pct_of(x: float) -> float:
        import bisect
        return bisect.bisect_left(levels, x) / max(len(levels) - 1, 1)

    # ---- pass 2: ratios + targets -----------------------------------------
    # A county with no verified ordinance entry still gets screened, on
    # statutory floors only, exactly as the scoring path already does via
    # score_to_db.county_for. Skipping it instead — which is what this did —
    # meant 240 of Texas's 254 counties produced NOTHING rather than producing
    # honest provisional output, and the difference is invisible in the run log
    # because a skip prints one line and moves on.
    #
    # The consequence is confined and already handled downstream: county_floor
    # comes back None, so yield_bound reports ceiling-only, every play lands as
    # "unknown"/"yield unverified", and the manifest carries "County rules not
    # yet verified — yield figures are floors, not law."
    cty = next((c for c in spec["counties"] if c["name"] == county), None)
    if cty is None:
        cty = _provisional(county)
    # Derived from provenance, NOT from completeness.ready_to_score. The stored
    # flag is hand-maintained and drifts: landspec's own audit prints "!!" where
    # the two disagree, and it disagreed on Hays and Medina the day this line
    # changed. This boolean drives the map's "County rules not yet verified —
    # yield figures are floors, not law" caveat, so a stale True publishes lot
    # counts as law and a stale False hides a county that is actually ready.
    ready = recompute_readiness(cty)[0]
    out_rows, targets = {}, []
    for apn, (vpa, acres, cell, b) in rows.items():
        med, ncomp = hood_median[cell].get(b, (0, 0))
        if ncomp >= MIN_COMPS:
            base, conf = med, 0.75 if not mkt_basis else 0.55
        else:
            base, conf = county_band_median[b], 0.45 if not mkt_basis else 0.35
        if base <= 0:
            continue
        ratio = vpa / base
        area_pct = pct_of(hood_level[cell])
        rec = {"vpa": round(vpa), "acres": acres, "band": band_label(b),
               "value_ratio": round(ratio, 3), "area_value_pct": round(area_pct, 2),
               "local_band_median_vpa": round(base), "local_comps": ncomp,
               "confidence": conf}
        out_rows[apn] = rec
        if (acres >= min_acres and RATIO_FLOOR <= ratio <= ratio_max
                and area_pct >= area_pct_min and ncomp >= MIN_COMPS):
            r = data[apn]
            # The Edwards zone CHANGES the lot rule in Hays and Medina, so a
            # yield computed without it is wrong in the flattering direction:
            # a recharge-zone parcel silently took the looser non-recharge
            # floor and reported more lots than the county allows. The overlay
            # is local and already on disk — read it.
            _ov = _overlays()
            _la, _lo = r.get("location.lat"), r.get("location.lon")
            in_recharge = bool(_ov is not None and _la is not None and _lo is not None and any(
                "Recharge" in str(h.get("TYPE") or "")
                for h in _ov.hits(_la, _lo, "edwards_zones")))
            # Travis's lot rules are qualified to the Trinity/Edwards aquifer,
            # so the floor is only theirs to set where the aquifer is. None
            # where nothing was looked up, which is not "off the aquifer": a
            # groundwater district's rule for Trinity wells stays in force then.
            over_aq = (None if _ov is None or _la is None or _lo is None else any(
                "TRINITY" in str(h.get("AQ_NAME") or "").upper()
                or "EDWARDS" in str(h.get("AQ_NAME") or "").upper()
                for h in _ov.hits(_la, _lo, "aquifers")))
            # A reservoir band puts the septic permit with a river authority
            # whose lot minimum can exceed the county's (TRWD: 2.0 acres on a
            # well within 2,000 ft of four lakes). The band id keys the
            # lake_band-qualified rules in county_rules.yaml; no band, no id.
            lake_band = None
            if _ov is not None and _la is not None and _lo is not None and "lake_bands" in _ov.layer_names():
                for h in _ov.hits(_la, _lo, "lake_bands"):
                    lake_band = str(h.get("BAND") or "") or None
                    if lake_band:
                        break
            # THE WATER STRATEGY IS A MEASUREMENT where ccn_bulk has run.
            # Inside a PUC-certificated water service area the tract is
            # scored on a public supply: the county's public-water rule fires
            # and 30 TAC 285.4 halves the floor. Outside one, or where the
            # pass has not run, the individual-well default stands — still
            # the safe direction. A CCN is an obligation to serve, not a main
            # at the fence, and the popup says so beside the utility's name.
            _ccn = r.get("parcel.water_ccn")
            _on_ccn = bool(_ccn) and str(_ccn).upper() != "NONE"
            p = Parcel(county=county, gross_acres=acres,
                       water_strategy="public_water_ccn" if _on_ccn else "individual_well",
                       sewer_strategy="ossf_septic",
                       over_edwards_recharge=in_recharge,
                       over_trinity_or_edwards=over_aq,
                       lake_band=lake_band, places=places_for(cty, _la, _lo, _ov and _ov.hits))
            # A flood measurement, where the terrain pass has made one, takes
            # land out of the buildable pool — see landspec.yield_bound.
            sfha = r.get("parcel.sfha_fraction")
            if sfha is not None:
                p.sfha_fraction = sfha
            # The smallest lot that conforms AS IT STANDS: the county's own rule.
            # A groundwater district's minimum tract (gcd_lot_rules) binds the
            # lots a plat would make now, so it takes lots off the yield below
            # and does not turn a lot platted years ago into a sub-minimum one.
            _floor, _src, min_lot = county_floor_detail({**cty, "gcd_lot_rules": None}, p)
            # The engine owns this arithmetic. The screen used to repeat it as
            # `acres // floor_ac`, which is how it kept counting lots on ground
            # inside a floodplain long after the flood pass had measured it.
            _yb = yield_bound(spec, cty, p)
            lots = _yb["underwritable_lots"]
            cty_floor_unknown = _yb.get("county_floor_ac") is None
            # What the same tract yields under the OTHER water strategy. Before
            # ccn_bulk every parcel was built as individual_well because nothing
            # in the data said which lots were on a public supply, and that
            # silently cost Hidalgo every one of its leads: the county's
            # verified public-water rule never fired. Now the CCN decides the
            # scored strategy and this row carries the alternative, so the
            # assumption is visible either way.
            alt_lots = _yb.get("alt_water_lots")
            alt_ac = _yb.get("alt_water_floor_ac")
            basis_val = r.get("parcel.land_value") or r.get("_mkt_value")
            basis_lot = round(basis_val / lots) if (lots and basis_val) else None
            # lots < 2 is not "yield n/a" — it is a different PRODUCT, and the
            # county's TWO numbers tell them apart. Kendall: 10-ac density but
            # a 3-ac stated minimum, so a cheap 5-ac lot is a fully CONFORMING
            # existing homesite that merely cannot split; a 2-ac lot there is
            # sub-minimum and rides on grandfathering (pre-order plats: 1988
            # in Llano/Burnet, 9/27/1999 in Williamson, per-county elsewhere).
            # Burying both under "n/a" hid half the list.
            # THE STATE FLOOR IS KNOWN EVEN WHERE THE COUNTY IS NOT, and for
            # 216 provisional counties this was being thrown away. 30 TAC
            # 285.4(a)(1) binds every OSSF lot in Texas at 0.5 ac on a public
            # supply and 1.0 on a well, and 285.40(c)(1) raises it to a full
            # acre anywhere on the Edwards recharge zone regardless of water
            # source. A county may go STRICTER and never looser, so
            # ceiling_lots is a real upper bound, not a guess — and "unknown"
            # was reporting nothing where an enforceable bound existed. Uvalde
            # is the case that made it obvious: 163 of its 758 targets sit on
            # the recharge zone, where the one-acre answer comes from state law
            # alone and needs no county document at all.
            #
            # It stays a BOUND. by_right_lots keeps meaning "by right under the
            # county rule" and stays None here; the ceiling rides in its own
            # field under its own play so nothing downstream can mistake the
            # two, and the map says the county can only take the number down.
            ceiling = _yb.get("ceiling_lots")
            if (lots or 0) >= 2:
                play = "subdivide"
            elif min_lot and acres >= min_lot:
                play = "conforming_lot"
            elif min_lot:
                play = "sub_minimum_lot"
            elif cty_floor_unknown and (ceiling or 0) >= 2:
                play = "ceiling_only"
            else:
                play = "unknown"
            # Hill Country ag/wildlife schedules run roughly $100-2,500/ac.
            # A "market" land value in that range on 5+ acres is usually the
            # ag schedule wearing a market label — a real lead still, but the
            # discount is against the WRONG baseline until comps prove it.
            ag_suspect = acres >= 5 and vpa < 3000
            targets.append({
                "apn": apn, **rec, "ag_suspect": ag_suspect or None,
                "play": play,
                "value_basis": "market_total_vacant_only" if mkt_basis else "assessed_land",
                "land_value": r.get("parcel.land_value") or r.get("_mkt_value"),
                "discount_vs_hood": f"{(1 - ratio):.0%}",
                "by_right_lots": lots, "assessed_basis_per_lot": basis_lot,
                # Upper bound from state law where the county is unread. Both
                # fields are None once the county IS read — the bound has been
                # replaced by the rule and repeating it would only invite the
                # optimistic number to be quoted.
                "ceiling_lots": ceiling if play == "ceiling_only" else None,
                "state_floor_ac": _yb.get("state_floor_ac") if play == "ceiling_only" else None,
                "public_water_lots": alt_lots, "public_water_min_ac": alt_ac,
                "public_water_from_state_floor": _yb.get("alt_water_from_state_floor"),
                # Which strategy the row above was scored on, and the utility
                # whose CCN decided it. public_water_lots then means the WELL
                # yield, and export_leads says so.
                "water_strategy": p.water_strategy,
                "water_utility": _ccn if _on_ccn else None,
                # The county's acre is net of roads/easements in some counties
                # and this lot count divides gross. Carried so the map says so.
                "floor_measured_on": _yb.get("floor_measured_on"),
                "edwards_recharge": in_recharge or None,
                "tenure_years": r.get("ownership.tenure_years"),
                "out_of_state": r.get("ownership.owner_out_of_state"),
                "subdivision": (enrich.get(apn, {}).get("legal") or {}).get("subdivision"),
                "lat": r.get("location.lat"), "lon": r.get("location.lon"),
            })
    targets.sort(key=lambda t: (t["value_ratio"], -t["area_value_pct"]))

    # Assemblage: several leads in the SAME subdivision are one negotiation
    # and one development, not N separate finds. Tag every member of a
    # 3+ lead cluster with the cluster's size and combined footprint — the
    # subdivision name bounds the geography, so no distance test is needed.
    by_sub = {}
    for t in targets:
        sub = (t.get("subdivision") or "").strip().upper()
        if sub:
            by_sub.setdefault(sub, []).append(t)
    for ts in by_sub.values():
        if len(ts) >= 3:
            acres = round(sum(x["acres"] for x in ts), 1)
            basis = sum(x.get("land_value") or 0 for x in ts)
            # who holds the cluster? one owner behind most of it means
            # developer inventory, not scattered distress — a different deal.
            # Only the COUNT leaves this function; the name never does.
            owners = {}
            for x in ts:
                o = str(data.get(x["apn"], {}).get("_owner") or "").strip().upper()
                if o:
                    owners[o] = owners.get(o, 0) + 1
            top = max(owners.values()) if owners else 0
            for t in ts:
                t["cluster_n"] = len(ts)
                t["cluster_acres"] = acres
                t["cluster_basis"] = int(basis) or None
                if top >= 2 and top * 2 >= len(ts):
                    t["cluster_one_owner"] = top

    result = {
        "_generated": date.today().isoformat(),
        "_county": county,
        "_spec_verified": ready,
        "_value_basis": ("assessed_land" if not mkt_basis else
                         "market_total_improvement_blind" if improvement_blind else
                         "market_total_vacant_only"),
        "_note": ("Assessed-value screen: value_ratio compares a parcel's assessed "
                  "$/acre to the median of same-size-band parcels within ~2 miles. "
                  "A low ratio is a LEAD to pull real comps on, not a price — "
                  "assessed values lag and smooth the market. Rules are "
                  + ("VERIFIED for this county." if ready else
                     "NOT yet verified for this county; yield figures are floors, not law.")),
        # ratio_floor rides along because the map's slider range is derived
        # from the band, not assumed: discount = (1 - ratio) * 100.
        "_params": {"min_acres": min_acres, "ratio_max": ratio_max,
                    "ratio_floor": RATIO_FLOOR,
                    "area_pct_min": area_pct_min, "cell_deg": CELL,
                    "min_comps": MIN_COMPS},
        "_excluded": excl,
        "_screened": len(rows),
        "targets": targets,
        "parcels": out_rows,
    }
    # Temp file and rename: the portal's price card reads this file, and a run
    # killed mid-write used to leave it truncated in place.
    dest = os.path.join(ROOT, "cad_local", f"{county}.value_screen.json")
    with open(dest + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(result, fh)
    os.replace(dest + ".tmp", dest)
    return result


def report(res: dict, top: int = 10) -> None:
    c = res["_county"]
    ex = res["_excluded"]
    print(f"\n{c}: {res['_screened']:,} parcels screened "
          f"(excluded: {ex['no_value']:,} no value, {ex['ag_artifact']:,} ag-artifact, "
          f"{ex['public_owner']:,} public, {ex['encumbered_by_legal']:,} legal-encumbered, "
          f"{ex['token_value']:,} token-value, {ex['partial_interest']:,} partial)")
    ts = res["targets"]
    print(f"  {len(ts):,} targets: cheap vs their own neighborhood "
          f"(ratio <= {res['_params']['ratio_max']}) in the county's top "
          f"{100 - int(res['_params']['area_pct_min'] * 100)}% value areas"
          + ("" if res["_spec_verified"] else "   [rules NOT verified — floors only]")
          + ("   [IMPROVEMENT-BLIND market basis — county publishes neither land value nor "
             "year built; discounts partly measure the neighbors' houses. Leads only.]"
             if res.get("_value_basis") == "market_total_improvement_blind" else ""))
    for t in ts[:top]:
        sub = f"  {t['subdivision']}" if t.get("subdivision") else ""
        if (t.get("by_right_lots") or 0) >= 2:
            lots = f"{t['by_right_lots']} lots @ ${t['assessed_basis_per_lot']:,}/lot"
        elif t.get("play") == "conforming_lot":
            lots = "conforming homesite (cannot split under density rule)"
        elif t.get("play") == "sub_minimum_lot":
            lots = "sub-minimum lot — grandfathered only if platted pre-order"
        elif t.get("play") == "ceiling_only":
            lots = (f"at most {t['ceiling_lots']} lots on the state floor "
                    f"({t['state_floor_ac']} ac) — county unread, can only be stricter")
        else:
            lots = "yield unknown (county floor unverified)"
        oos = " · out-of-state" if t.get("out_of_state") else ""
        # county-wide DATE_ACQ refreshes make tiny tenures meaningless noise
        ten = f" · held {t['tenure_years']:.0f}y" if (t.get("tenure_years") or 0) > 4 else ""
        if t.get("ag_suspect"):
            oos += " · AG-VALUED?"
        print(f"    {t['apn']:<18} {t['acres']:>8.1f} ac  ${t['vpa']:>7,}/ac  "
              f"{t['discount_vs_hood']:>4} under hood (n={t['local_comps']})  "
              f"area p{int(t['area_value_pct'] * 100):<3} {lots}{sub}{oos}{ten}")


def selftest() -> None:
    """The banding and neighborhood math on a synthetic county."""
    ok = True

    def check(cond, label):
        nonlocal ok
        print(f"  {'ok  ' if cond else 'FAIL'}  {label}")
        ok = ok and cond

    check(band_of(0.3) == 0 and band_of(5) == 2 and band_of(2000) == 5,
          "size bands bucket correctly")
    check(_median([1, 2, 100]) == 2 and _median([1, 2, 3, 100]) == 2.5,
          "median resists the outlier that IS the signal elsewhere")
    # a cheap parcel among expensive same-band neighbors ranks; the same
    # parcel among same-priced neighbors does not
    spec = {"counties": [{"name": "T", "completeness": {},
                          "lot_size_rules": [{"water_source": "individual_well",
                                              "sewer_source": "ossf_septic",
                                              "min_lot_acres": {"value": 2.0}}]}]}
    import tempfile
    tmp = tempfile.mkdtemp()
    global ROOT
    old_root = ROOT
    ROOT = tmp
    os.makedirs(os.path.join(tmp, "cad_local"))
    rows = {}
    for i in range(30):                       # expensive 2-10ac neighborhood
        rows[f"N{i}"] = {"parcel.land_value": 50_000 * 4, "parcel.gross_acres": 4.0,
                         "location.lat": 30.0 + (i % 5) * 0.001,
                         "location.lon": -98.0 + (i // 5) * 0.001, "_owner": "A"}
    rows["CHEAP"] = {"parcel.land_value": 60_000, "parcel.gross_acres": 4.0,
                     "location.lat": 30.001, "location.lon": -98.001, "_owner": "B"}
    rows["PARK"] = {"parcel.land_value": 100, "parcel.gross_acres": 4.0,
                    "location.lat": 30.001, "location.lon": -98.002,
                    "_owner": "CITY OF AUSTIN"}
    with open(os.path.join(tmp, "cad_local", "T.json"), "w") as fh:
        json.dump(rows, fh)
    res = screen_county("T", spec, min_acres=2, area_pct_min=0.0)
    apns = [t["apn"] for t in res["targets"]]
    check("CHEAP" in apns, "the underpriced parcel among rich comps is found")
    check("PARK" not in apns, "the public owner is excluded, not ranked as a bargain")
    t = next(t for t in res["targets"] if t["apn"] == "CHEAP")
    check(t["by_right_lots"] == 2 and t["assessed_basis_per_lot"] == 30_000,
          "yield floor turns acreage into lots and basis-per-lot")
    check(t["value_ratio"] <= 0.35, f"ratio reflects the discount ({t['value_ratio']})")
    # the screen's core contract: nothing outside the band it advertises
    _rmax = res["_params"]["ratio_max"]
    check(all(RATIO_FLOOR <= x["value_ratio"] <= _rmax for x in res["targets"]),
          "every target sits inside [RATIO_FLOOR, ratio_max] — the band is the promise")
    check(all(x["area_value_pct"] >= 0.0 for x in res["targets"]),
          "area percentile is a percentile")
    # the confession filter cuts both ways: designations exclude, names never do
    for s, want, why in (
            ("REGENT PARK UNIT 4, LOT 12", False, "a subdivision NAMED Park is not a park"),
            ("BURLESON ROAD HEIGHTS LOT 3", False, "a subdivision NAMED Road is not a road"),
            ("REGENT PARK UNIT 4 LOT STREETS", True, "LOT STREETS is a street"),
            ("GEMINI OAKS LOT PARK, 1.2 ACRES", True, "LOT PARK is a park"),
            ("BONITA VISTA 4.047 STREETS IN PHASE 3", True, "STREETS IN is streets"),
            ("CIELO RIO RANCH 4 6.36 ACRES **OPEN SPACE B**", True, "open space confesses"),
            ("RANCHES AT RIO FRIO SUBDIVISION CEMETERY LOT", True, "a cemetery confesses"),
            ("ESCONDIDO CLUBHOUSE TRACT 2 4.34 AC", True, "a clubhouse tract confesses"),
            ("UNT 10 PLUS 13.36% INT IN COMMON ARE", True, "truncated COMMON ARE still confesses"),
            ("ABS A0091, ACRES 176, (1-D-1 OPEN SPACE)", True, "1-d-1 ag valuation is a fake discount"),
            ("THE RESERVE AT FALLING WATER LOT 51, 23.293 ACRES", False,
             "a subdivision NAMED Reserve is not a reserve"),
            ("RANCHES OF BRUSHY TOP , LOT RESERVE 'C' , ACRES 3.94", True,
             "LOT RESERVE is a reserve"),
            ("S3600 CASSIE LOT RESERVE AREA NEXT TO 11, BLK 1", True,
             "a reserve area confesses"),
            ("CROWN ESTATES LOT 5C 2.14 AC (RESERVE LOT)", True,
             "a parenthesized reserve confesses"),
            ("GRUENE RIVER, LOT WELL RESERVE", True,
             "LOT <word> RESERVE is still a reserve")):
        check(_unbuildable(s) is want, why)
    ROOT = old_root
    print("selftest " + ("passed" if ok else "FAILED"))
    if not ok:
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--min-acres", type=float, default=2.0)
    ap.add_argument("--ratio-max", type=float, default=0.55)
    ap.add_argument("--area-pct-min", type=float, default=0.70)
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    spec = load(os.path.join(ROOT, "county_rules.yaml"))
    if args.all:
        # THE ROSTER IS THE ALLOWLIST. This used to accept any <Name>.json with
        # exactly one dot, which is a shape, not a list of counties:
        # cad_local/lead_history.json satisfied it, was screened as a county,
        # and reached the product map's dropdown. And a shape rule can never
        # notice the opposite error — Donley has no file at all and no --all
        # run has ever said so.
        import counties as _cty
        counties = _cty.report(os.path.join(ROOT, "cad_local"), ".json",
                               "parcel data")
    else:
        if not args.county:
            sys.exit("--county <name>, --all, or --selftest")
        counties = [args.county]
    for c in counties:
        try:
            res = screen_county(c, spec, args.min_acres, args.ratio_max, args.area_pct_min)
        except FileNotFoundError:
            print(f"\n{c}: no cad_local pull — skipped")
            continue
        report(res, args.top)


if __name__ == "__main__":
    main()
