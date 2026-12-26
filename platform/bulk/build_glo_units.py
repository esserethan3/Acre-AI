"""The pooled oil and gas units the State has a part in, by the General Land Office's map → data/oil/glo_units.json.gz

A lease on one tract is seldom drilled alone: its operator pools it with the leases about it into a unit, and a well
anywhere in the unit then counts as one on each tract committed to it. So a lease is held on land that has no well of
its own, and no layer of the Railroad Commission's read here draws the unit. The General Land Office (GLO) draws each
that it is asked to join: those with a State tract, river or road in them, however small a part. In half of the units
now the State has a part in under 2.6 percent of the acres. Two layers of its Energy Resources map service are read
here, by the pages of build_glo_state_leases.py:
  layer 3   the pooling agreements now       layer 13  the former ones

THE STATE'S WORDS for what a unit does, in the agreement the GLO gives as a sample ("Designation of Unit & Pooling
Agreement", glo.texas.gov): "All drilling operations, reworking or other operations with respect to the pooled mineral
on land within the unit shall be considered as though the same were on each separate tract in the unit, regardless of
the actual location of the well" (4(b)), and so is what the unit makes, by the share of it allocated to the tract
(4(c)): "there shall be allocated to each tract committed to said unit that pro rata portion of the pooled mineral
produced from the pooled unit which the number of surface acres covered by each such tract and included in the unit
bears to the total number of surface acres included in said unit" (5). It holds no more than the unit's own land and
depths: neither "shall serve to hold any State lease in force as to any area outside the unitized area" (4(f)), and on
a day the agreement sets, a State lease ends at the depths of the unit outside of its interval, unless otherwise held
(3). It "shall remain in effect so long as the pooled mineral is being produced in paying quantities from the unit, or
so long as all leases included in the pooled unit are maintained in force" (8).

WHAT IS READ. No field that can hold a name is asked for: not the unit's, which is its lease's or its well's, not a
lessee, a lessor, a field, a comment or a formation. By UNIT_TYPE the layers hold three things:
  Standard, Temporary, Unknown    a pooled unit, drawn whole and not the State's part of it: 4,153 of the 4,630 that
                                  stand and file their acres are drawn over as many, to a tenth. These are kept.
  iNut                            5,021 strips, most of them 150 feet wide, each along one horizontal well: a well
                                  that pays the State a share with no unit formed. And 74 blocks, of 134 to 2,084
                                  acres; 17 of them file as many acres as they are drawn over. The layer does not say
                                  what the blocks are: five strips file the acres of the block they lie in, one outline
                                  stands under two numbers, one block files the acres of a unit that is kept. None of
                                  the type is.
  NUML                            whole tracts of Relinquishment Act land, 47 and 15: not pooled with anything. None is
                                  kept.
Left out too: units whose State land is all under the Gulf, its bays and lakes (14 now and 420 former), but not where
over a tenth of the acres are another's, for those are ashore or may be; rows without a number; drawings of under an
acre, all but one of them slivers beside the unit drawn whole; and units drawn over five kilometres outside of every
county they are filed in. The acres drawn are those of the land under all of a unit's drawings on its layer: 24 of the
25 units with several have land drawn twice, and it is counted once.

WHAT STANDS. STATUS is the GLO's own, kept as filed. It was held to the Railroad Commission's wells (the statewide
store, on 2026-12-26), a unit holding one where a vertical well ends in it or a lateral runs a thousand feet or more
through it. Of the 4,277 filed as producing 96 percent hold a well that made oil or gas in 2026, against 71 percent of
the same outlines moved four to six miles aside; of the 253 filed as held by production 89, against 75; and of the 102
filed as active 61, against 64: that word says nothing of a well. The dates are the day a unit took effect, filed on
all but 34 of those that stand, and the day a former one ended: the first of the days filed as its end and as its
status's that is after the other and not after the reading. 2,083 of the 2,409 drawings filed as ended give one; the
rest give the day the unit took effect, one before it, or none.

THE DEPTHS a unit covers are kept where they are given as one pair, or as one end alone. Of the 288 units that give a
pair and hold a live vertical well whose perforations are on file, 58 percent hold one perforated wholly within it,
against 19 percent for the wells of another unit. A unit filed for all depths that gives a depth all the same is told
without any.

WHAT IT IS NOT. The GLO's drawing, of which it says that its layers "do not purport to depict or establish boundaries
between private and public land": not a title opinion. The tracts committed to a unit are named in its recorded
designation, not here. And a unit with no State land, river or road in it is not on the map, so that silence is no sign
that a tract is in none.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_glo_state_leases as glo                               # noqa: E402
import restpull                                                    # noqa: E402

ROOT = glo.ROOT
RAW = os.path.join(ROOT, "data", "water", "raw", "glo_units")
OUT = os.path.join(ROOT, "data", "oil", "glo_units.json.gz")
VERSION = "glo-units-1"
LAYERS = {3: True, 13: False}                                      # the layer: whether its units stand now
FIELDS = ("OBJECTID", "LEASE_NUMBER", "LEASE_STATUS", "LEASE_STATUS_DATE", "EFFECTIVE_DATE", "UNIT_EXPIRATION_DATE",
          "UNIT_TOTAL_ACRES", "UNIT_STATE_ACRES", "UNIT_MINERAL_POOLED", "UNIT_TYPE", "ALL_DEPTHS", "DEPTH_FROM",
          "DEPTH_TO", "LAND_TYPE", "COUNTY")
MIN = {3: 8000, 13: 2500}                                          # fewer than this is not the whole layer
POOLED = {"Standard": "standard", "Temporary": "temporary", "Unknown": None}          # the unit types kept, our word
APART = ("iNut", "NUML")                                           # a strip along one well, a whole tract: no unit
SLIVER = 1.0                                                       # a drawing of fewer acres shows no unit
ASHORE = 0.9                                                       # the State's part of a unit that is all its water
PLACES = ("number", "active", "kind", "status", "dated", "ended", "acres", "state_acres", "minerals", "depths",
          "depth_from", "depth_to", "drawn_acres", "counties", "lat", "lon", "rings")
_STATUSES = ("Producing", "Held by Production", "Active", "Pending", "Termination Pending", "Litigation Hold",
             "Suspended", *glo.ENDED)
_DAY, _FIGURE = glo._DAY, r"\d*\.?\d+(e-?\d+)?"
FORMS = {                                   # the form of a field's values, and the least part of a layer to give one
    "LEASE_NUMBER": (r"\d+", 0.9), "LEASE_STATUS": ("|".join(_STATUSES), 0.9), "LEASE_STATUS_DATE": (_DAY, 0.9),
    "EFFECTIVE_DATE": (_DAY, 0.9), "UNIT_EXPIRATION_DATE": (_DAY, 0.005), "UNIT_TOTAL_ACRES": (_FIGURE, 0.3),
    "UNIT_STATE_ACRES": (_FIGURE, 0.3), "UNIT_MINERAL_POOLED": ("Oil And Gas|Oil|Gas|Unknown", 0.9),
    "UNIT_TYPE": ("|".join((*POOLED, *APART)), 0.9), "LAND_TYPE": (r"\d\d( ; \d\d)*( ;)?", 0.8),
    "ALL_DEPTHS": glo.FORMS["ALL_DEPTHS"], "DEPTH_FROM": (glo._DEPTHS, 0.1), "DEPTH_TO": (glo._DEPTHS, 0.1)}


def depths(a: dict) -> tuple:
    """(whether the unit covers all depths, some, or it is not said; from; to), in feet: the leases' rule for a pair;
    and of a unit for which one end alone is given, that end, a nought being none. Several pairs tell none. One filed
    for all depths that gives a depth all the same is not told: the one or the other is wrong."""
    said, top, bottom = glo.depths(a)
    ends = [glo._text(a[k]) for k in ("DEPTH_FROM", "DEPTH_TO")]
    if said == "all" and re.search("[1-9]", "".join(ends)):
        return None, None, None
    if glo._text(a["ALL_DEPTHS"]) != "Specified Depths" or bottom is not None:
        return said, top or None, bottom
    if any(";" in x for x in ends):
        return said, None, None
    top, bottom = glo.number(a["DEPTH_FROM"]), glo.number(a["DEPTH_TO"])
    if top and bottom or not (top or bottom) or not glo.SHALLOWEST_FT <= (top or bottom or 0) <= glo.DEEPEST_FT:
        return said, None, None
    return said, top, bottom


def ended(a: dict, read: str) -> str | None:
    """The day a unit filed as ended came to its end: the day filed as that, or else as its status's, whichever is the
    first of the two that is after the day it took effect and not after the day the map was read."""
    if glo._text(a["LEASE_STATUS"]) not in glo.ENDED:
        return None
    dated, days = glo.day(a["EFFECTIVE_DATE"]) or "", map(glo.day, (a["UNIT_EXPIRATION_DATE"], a["LEASE_STATUS_DATE"]))
    return next((d for d in days if d and dated < d <= read), None)


def no_unit(a: dict, drawn: float | None) -> str | None:
    """Why a drawing of so many acres is not kept as a pooled unit's; None for one that is (WHAT IS READ, above)."""
    sort, land = glo._text(a["UNIT_TYPE"]), [x.strip() for x in glo._text(a["LAND_TYPE"]).split(";") if x.strip()]
    acres, states = glo.number(a["UNIT_TOTAL_ACRES"]), glo.number(a["UNIT_STATE_ACRES"])
    if not glo._text(a["LEASE_NUMBER"]):
        return "no unit number"
    if sort in APART:
        return "a strip along one well, or a whole tract"
    if sort not in POOLED:
        return "of no type known here"
    if land and all(x in glo.SEA for x in land) and not (acres and states and states < ASHORE * acres):
        return "under a bay, a lake or the Gulf"
    return "no outline" if drawn is None else "a sliver of under an acre" if drawn < SLIVER else None


def together(drawings: list[list]) -> float:
    """The acres of the land under several drawings, each given by its rings: once where they lie over each other."""
    import shapely
    return float(f"{shapely.union_all([glo._shape(rings)[0] for rings in drawings]).area / 4046.8564224:.6g}")


def parse(layers: dict[int, list[dict]], read: str) -> tuple[list[dict], dict]:
    """(the drawings of units kept, those standing first and each by the day it took effect; what was left out and
    why), of the layers as read on that day."""
    out, left = [], {"no unit number": 0, "a strip along one well, or a whole tract": 0, "of no type known here": 0,
                     "under a bay, a lake or the Gulf": 0, "no outline": 0, "a sliver of under an acre": 0,
                     "drawn outside its counties": 0}
    drawings: dict[tuple, list] = {}                               # each unit's on its layer
    for layer, feats in layers.items():
        for f in feats:
            a, served = f["attributes"], (f.get("geometry") or {}).get("rings") or []
            at, rings, drawn = glo._outline(served)
            why = no_unit(a, drawn)
            counties = [] if why else glo.counties(a)
            if why or glo._astray(at, counties):
                left[why or "drawn outside its counties"] += 1
                continue
            said, top, bottom = depths(a)
            name, status = glo._text(a["LEASE_NUMBER"]), glo._text(a["LEASE_STATUS"])
            minerals = glo._text(a["UNIT_MINERAL_POOLED"]).lower()
            drawings.setdefault((name, LAYERS[layer]), []).append(served)
            out.append({
                "number": name, "active": LAYERS[layer], "kind": POOLED[glo._text(a["UNIT_TYPE"])],
                "status": status if status in _STATUSES else None, "dated": glo.day(a["EFFECTIVE_DATE"]),
                "ended": ended(a, read),
                "acres": glo.number(a["UNIT_TOTAL_ACRES"]), "state_acres": glo.number(a["UNIT_STATE_ACRES"]),
                "minerals": minerals if minerals in ("oil and gas", "oil", "gas") else None,
                "depths": said, "depth_from": top, "depth_to": bottom, "drawn_acres": drawn,
                "counties": counties, "lat": at[0], "lon": at[1], "rings": rings})
    whole = {k: together(v) for k, v in drawings.items() if len(v) > 1}
    for r in out:
        r["drawn_acres"] = whole.get((r["number"], r["active"]), r["drawn_acres"])
    out.sort(key=lambda r: (not r["active"], r["dated"] or "", int(r["number"])))
    return out, left


def usable(layers: dict[int, list[dict]], read: str) -> tuple[list[dict], dict]:
    """What parse() makes of the layers, refused where the answer has taken another form (build_glo_state_leases.py)."""
    glo.formed(layers, FORMS)
    units, left = parse(layers, read)
    glo.placed(left, layers)
    return units, left


def build(raw: str = RAW, do_download: bool = True, out: str = OUT) -> dict:
    if do_download:
        glo.fetch(raw, LAYERS, FIELDS, MIN, usable)
    layers, note = glo.held(raw, LAYERS, FIELDS, MIN)
    units, left = usable(layers, note["retrieved"])
    stand = {r["number"] for r in units if r["active"] and r["status"] not in glo.ENDED}
    meta = {
        "version": VERSION,
        "source": "Texas General Land Office, Energy Resources map service: the pooled oil and gas units the State has "
                  "a part in, now (layer 3) and before (layer 13)",
        "url": glo.SERVICE, "page": glo.PAGE_URL, "retrieved": note["retrieved"],
        "built": _dt.date.today().isoformat(), "sha256": note["sha256"], "counts": note["counts"],
        "units": len({r["number"] for r in units}), "standing": len(stand), "drawings": len(units), "left_out": left,
        "simplified_m": glo.TOLERANCE_M, "fields": list(PLACES),
        "agreement": "the State's sample Designation of Unit & Pooling Agreement: operations anywhere in a unit count "
                     "as on each tract in it (4(b)), production is allocated to each tract committed to it by its "
                     "surface acres (5), neither holds a State lease outside of the unit's land and depths (4(f), 3), "
                     "and it stands so long as it produces in paying quantities or its leases are all in force (8)",
        "is_not": "the General Land Office's drawing: not a title opinion; a unit with no State land, river or road in "
                  "it is not on the map",
    }
    mb = restpull.write(out, {"meta": meta, "units": [[r[k] for k in PLACES] for r in units]})
    print(f"{meta['units']:,} units in {len(units):,} drawings, {len(stand):,} of them standing → "
          f"{os.path.relpath(out, ROOT)} ({mb:.1f} MB)")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the pages already on disk")
    args = ap.parse_args(argv)
    for why, n in build(do_download=not args.no_download)["left_out"].items():
        print(f"  {n:6,}  left out: {why}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
