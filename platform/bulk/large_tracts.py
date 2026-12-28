#!/usr/bin/env python3
"""
large_tracts — every Texas tract of 500+ acres, from TxGIO StratMap, with its boundary.

    python3 platform/bulk/large_tracts.py pull --all [--workers 3] [--again]
    python3 platform/bulk/large_tracts.py pull --counties Blanco,Llano [--again]
    python3 platform/bulk/large_tracts.py status

then, once every county is in:

    python3 platform/bulk/large_tracts.py dedupe       a tract on two counties' rolls, once
    python3 platform/bulk/large_tracts.py inventory    the list, from the county files as they stand
    python3 platform/bulk/large_tracts.py check        what the list must not hold

A county is pulled once. --again pulls it anew, in place of the file that an earlier
pull wrote; what other passes stamped on that file has to be stamped again.

WHY A SEPARATE PULL. statewide_pull converts every parcel in a county, about
thirteen million statewide, and the JSON for all of it is several times the
disk this host has. A land-developer screen asks about tracts of 500 acres or
more, which is a few tens of thousands. So each county's archive is read once
and only the tracts that reach the floor by ANY measure are converted:

  1. Attributes only (no geometry): each account's legal acreage (LEGAL_AREA) and
     the acreage of its outlines' bounding boxes. An account reaching the floor by
     either is kept, unless its legal acreage is too much for the box itself. A box
     is never smaller than the outline in it, so this step over-includes, never
     under-includes; the boundary settles it in step 3.
  2. Those accounts' rows are written to a small shapefile and run through
     stratmap_convert, so identity and Mercator handling are the converter's own,
     unchanged.
  3. Pieces the converter split off an account (`<apn>~<k>`) are folded back into
     one tract: every piece's boundary kept (`rings` for the largest,
     `parcel.part_rings` for the rest), and the polygon acres measured on the land
     they cover together. The acquisition acreage is stamped as in Burnet
     (county_inventory.acreage_fields): legal where recorded, else the polygon. The
     tract's point lies on its largest outline (middle_of), not in the middle of a box.

WHAT THE STATE'S FILES DO, and what is made of it. All 253 were read for this between
2026-12-26 and 28. Of the 92,183 rows of October's list 5,695 were no tract of their own,
and 1,291 tracts were missing from it:

  * GIS_AREA IS NOT READ AT ALL. 15 counties publish it in another unit than they
    say, and 18 as wreckage (1e-10) or not at all. Square metres read as square feet
    left out 537 tracts in eleven counties (Roberts, Motley and Palo Pinto most of
    all), and would have lost more from the files that the State has replaced since
    (Culberson, Dawson, Goliad).
  * A GEO_ID IS NOT ALWAYS AN ACCOUNT. In Gillespie and Hale it is the code of a
    survey or a block, and up to 396 accounts stand under one; read as an account
    it made one tract of all of them. Where several property numbers stand under a
    GEO_ID, the property number is the account (accounts_of). Terrell files none, and
    its sections' numbers bear the outlines of several owners: they are told apart by
    the owner (told_by_owner).
  * AN OUTLINE MAY BE ANOTHER COUNTY'S. Cottle's file holds Crockett's outlines
    over again, 200 miles off, joined to Cottle's accounts by their numbers. One
    more than FAR_M outside its county is left to the county it lies in
    (lies_elsewhere).
  * A COUNTY MAY COME IN SEVERAL SHAPEFILES. Harris does: its east half and its west,
    542,330 rows and 1,004,444. All are read, as one table (Table).
  * A NUMBER MAY BE CUT. Culberson's have the first ten characters of up to 24, and
    several tracts stand under one of them (cut_numbers). It may be no number at all
    (no_number), or the district's code for leftover outlines (is_code).
  * AN OUTLINE MAY BE DRAWN TWICE, the second time from another corner. McCulloch
    does it on most accounts, and their acres were counted twice (one_land).
  * SEVERAL ACCOUNTS MAY STAND ON ONE OUTLINE: undivided interests, or a section
    drawn whole for each who owns a part of it. They are one tract, once
    (one_ground), with their values and their recorded acres added up.
  * AN ACCOUNT'S RECORD IS FILED ON EACH OF ITS OUTLINES, in Erath five times on each, in
    Menard and McCulloch twice on most. Rows that say the same, all but the outline's own
    measures, are one record and count once (lay_out). An outline with acres of its own has
    a row that says so (Goliad, Frio, Smith, Houston, Eastland), beside the account's one
    value. Wharton files the rolls of two years in one table (two_rolls).
  * OF SEVERAL OWNERS' RECORDS ON ONE LAND each has the whole of its acres or a share.
    A county keeps to one way (owners_way); where its file has too few to tell by, the
    land says which, by the nearer reading (read_acres).
  * A PARENT TRACT'S ACRES MAY STAND ON EACH OF ITS PARTS (parent_parts).
  * A SMALL HOLDING MAY BE DRAWN WITH THE WHOLE SECTION IT LIES IN: 2 recorded acres
    on an outline of 640. Its land value says so too, and the record stands
    (small_holding): the row keeps its outline and is bought as 2 acres. And of a large
    holding hardly anything may be drawn: 8,959.5 acres in Trinity, 68 of them drawn.
  * A LAND_VALUE MAY BE THE HOMESITE'S ALONE, with the rest of the land in the market
    value: 1.71 dollars an acre in Webb beside 1,845 (land_value).

The county file holds ONLY these tracts, and each record says so
(`parcel.large_tract_source`), so nothing mistakes it for a full roll. A county that
already has a file (Burnet's enriched one) is never touched.

Writes cad_local/<County>.json (gitignored), the ledger cad_local/.large_tracts.json,
and data/inventory/statewide_large_tracts.csv.gz (public-source, no owner names).

Fields this pull stamps, beside the converter's own:

    parcel.gross_acres_method      how the polygon acreage was measured: on the StratMap
                                   boundary, every piece once, never GIS_AREA
    parcel.legal_acres_rejected    a recorded legal acreage not used as this account's: more
                                   than 20x the measured boundary (a unit or placeholder error),
                                   under a twentieth of it with a land value that fits the
                                   boundary, a parent tract's figure repeated on several accounts,
                                   or more acres over several accounts than the land they stand on
                                   (unless the land value is that of the recorded acres)
    parcel.large_tract_source      the source and pull that produced the record
    parcel.shared_ground_accounts  other account numbers on the same land (undivided
                                   interests, a section drawn whole for each who owns a part
                                   of it, repeated accounts), folded in
    parcel.outlines_left_out       outlines filed under the account that lie in another
                                   county, which has a file of its own
    parcel.state_land_use          the district's state land-use category codes
                                   (PTAD: D1 open-space, E rural, F2 industrial, J5 railroad, X exempt)
    parcel.improvement_value       improvement value, added up over pieces and accounts
    parcel.market_value            market value, added up over pieces and accounts
    parcel.land_value_source       where the district published no LAND_VALUE, or only a
                                   homesite's: the land basis is its market value less
                                   improvements
"""

from __future__ import annotations
import argparse, csv, gzip, io, json, math, os, struct, sys, tempfile, threading, time, zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BULK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, BULK)

from statewide_pull import catalogue, county_of, fetch            # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
SRC = os.path.join(CAD, "src")
LEDGER = os.path.join(CAD, ".large_tracts.json")
INVENTORY = os.path.join(ROOT, "data", "inventory", "statewide_large_tracts.csv.gz")
MIN_ACRES = 500.0
SQM_PER_ACRE = 4046.8564224
# Outlines with a box of 20 acres or more whose middle lies further than this outside their county: 7,469 in the State.
# 6,629 are Crockett's, drawn over again in Cottle's file; 62 lie in Donley, which files none of its own, and stay with
# Carson; the others carry no value, no acreage and no description.
FAR_M = 5_000.0
SAME_GROUND = 0.95              # two outlines are one piece of land when they share this much of the larger
OVER_THE_LAND = 1.10            # how far the acres of several accounts may pass the land they stand on
CODE_PLACES = 10                # a number without acres or a value on outlines in this many places is no account's
FAR_FEW = 2_000                 # more accounts than this with 500 acres on hardly any land are a file in another unit
HOMESITE = 4                    # so many times under the market value less improvements, a LAND_VALUE is a homesite's
_lock = threading.Lock()

INV_COLS = ["county", "apn", "acquisition_acres", "acquisition_basis", "legal_acres", "polygon_acres",
            "discrepancy_pct", "pieces", "lat", "lon", "tax_year", "accounts"]


def no_number(s: str) -> bool:
    """Whether what stands in a number's place is none: "0" or "N/A"; a nought with decimals ("0.00000000" over 118
    leftover outlines of Jackson County, up to 68 km apart); or a word in brackets ("<New Parcel>" over 31 separate
    parcels of Houston County). Each of the two stood in the list as one tract."""
    from stratmap_convert import placeholder_key
    return placeholder_key(s) or not s.strip("0. ") or (s[:1] == "<" and s[-1:] == ">")


def accounts_of(recs, ix) -> list[tuple[str, bool]]:
    """Each row's account number, and whether that is the row's property number.

    The GEO_ID, as stratmap_convert and rings_bulk choose it, unless several property numbers stand under it: then it
    is the code of a survey or a block, and the property number is the account. A number that only stands for a missing
    one ("0", "N/A") is none. A row left without any is "": its outline cannot be addressed, and is not added to the
    others' (392 of Archer's stood in the list as one tract, "0"). So is a row whose property number is another
    account's GEO_ID, where its own GEO_ID is such a code or missing."""
    def column(name: str) -> list[str]:
        i = ix.get(name)
        said = [str(r[i] if i is not None and r[i] is not None else "").strip() for r in recs]
        return ["" if no_number(s) else s for s in said]
    geo, prop = column("GEO_ID"), column("PROP_ID")
    under: dict[str, set[str]] = {}
    for g, p in zip(geo, prop):
        if g and p:
            under.setdefault(g, set()).add(p)
    codes = {g for g, several in under.items() if len(several) > 1}
    own = set(geo) - codes
    return [(g, False) if g and g not in codes else (p, True) if p and p not in own else ("", False)
            for g, p in zip(geo, prop)]


def cut_numbers(accounts: list[tuple[str, bool]], width: int, box, legal, acres) -> list[tuple[str, bool]]:
    """The accounts, with those told apart that stand under one cut number. A property number as long as its column may
    be the beginning of a longer one: the State's Culberson file of November 2026 has the first ten characters of 24 and
    the whole number nowhere, and up to ten of October's tracts stand under one of them. Rows under such a number
    are one account where they are one outline drawn again, or where they record the same acres and their outlines
    together come to no more than these; the others are accounts of their own, "_2", "_3" after the first ("~2" is the
    converter's, for a further piece of one account). `box`, `legal` and `acres` give a row's bounding box, its
    recorded acres and its measured outline."""
    under: dict[str, dict] = {}
    for i, (account, by_property) in enumerate(accounts):
        if by_property and len(account) >= width and box(i) is not None:
            under.setdefault(account, {}).setdefault(box(i), []).append(i)
    out = list(accounts)
    for account, outlines in under.items():
        if len(outlines) < 2:
            continue
        alike: dict[float, list[list[int]]] = {}
        for rows in outlines.values():
            alike.setdefault(round(max(legal(i) or 0.0 for i in rows), 1), []).append(rows)
        several = []
        for said, pieces in alike.items():
            whole = said and sum(acres(rows[0]) for rows in pieces) <= OVER_THE_LAND * said
            several += [[i for rows in pieces for i in rows]] if whole else pieces
        for n, rows in enumerate(sorted(several, key=min), 1):
            for i in rows:
                out[i] = (account if n == 1 else f"{account}_{n}", True)
    return out


def told_by_owner(rows_of: dict[str, list[int]], numbered, box, owner) -> dict[str, list[int]]:
    """The accounts, with those told apart that stand under one GEO_ID where no row has a property number. Nothing tells
    there whether the number is one account's or a section's: Terrell files no property number at all, and under 293 of
    its GEO_IDs are the outlines of several owners, each with acres of its own. Outlines that share neither an owner nor
    a box are accounts of their own, "_2", "_3" after the first, as in cut_numbers. `numbered`, `box` and `owner` give
    whether a row has a property number, its box, and its owner's name (without one it stays with the first)."""
    asked = {account: rows for account, rows in rows_of.items()
             if len({box(i) for i in rows}) > 1 and not any(numbered(i) for i in rows)}
    named = {i: owner(i) for i in sorted(i for rows in asked.values() for i in rows)}
    out = dict(rows_of)
    for account, rows in asked.items():
        apart: list[tuple[set, list[int]]] = []
        for i in (i for i in rows if named[i]):
            keys, mine = {("box", box(i)), ("owner", named[i])}, [i]
            for had in [a for a in apart if a[0] & keys]:
                apart.remove(had)
                keys, mine = keys | had[0], had[1] + mine
            apart.append((keys, sorted(mine)))
        for n, mine in enumerate(sorted((mine for _, mine in apart), key=min)[1:], 2):
            out[f"{account}_{n}"] = mine
            out[account] = [i for i in out[account] if i not in mine]
    return out


def placeholder_legal(v: float) -> bool:
    """A legal acreage that is a fill value, not a measurement: 9999, 99999.9 and the like
    (Blanco records 9,999.2 legal acres on a 73-acre tract). Treated as not recorded."""
    return v >= 9999 and str(int(v)).strip("9") == ""


def _box(shp: bytes, shx: bytes, i: int) -> tuple | None:
    """The bounding box of a shapefile's outline number i; None for a record without a shape. Read from the bytes: pyshp
    reads all of an outline's points for it, and Harris has 1.5 million outlines."""
    at = struct.unpack_from(">i", shx, 100 + 8 * i)[0] * 2 + 8          # words, past the record's own header
    return struct.unpack_from("<4d", shp, at + 4) if struct.unpack_from("<i", shp, at)[0] else None


def _box_acres(box: tuple | None) -> float:
    """Acres of an outline's bounding box: never less than the outline's own, so it can select, and only select."""
    from landingest import normalise_lonlat
    if box is None:
        return 0.0
    a, b = normalise_lonlat(box[0], box[1]), normalise_lonlat(box[2], box[3])
    if a[0] is None or b[0] is None:
        return 0.0
    lat = math.radians((a[1] + b[1]) / 2)
    # a degree in Texas is 110,770 to 110,975 metres north and up to 111,447 times the cosine east: a little more
    return abs(b[0] - a[0]) * 111_450.0 * math.cos(lat) * abs(b[1] - a[1]) * 111_000.0 / SQM_PER_ACRE


def lies_elsewhere(county: str, box: tuple | None, filed: frozenset | None = None) -> str | None:
    """The county an outline is left to: the one its middle lies in, when that is another one more than FAR_M off which
    has a file of its own. (`filed`: the counties that have one; None for all.) Donley has none, and the outlines
    Carson's file draws there carry acres that fit them: they are Carson's district's accounts, and stay."""
    import county_shapes
    from landingest import normalise_lonlat
    if box is None:
        return None
    lon, lat = normalise_lonlat((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    if lon is None or county not in county_shapes.shapes() or county_shapes.contains(county, lon, lat):
        return None
    there = county_shapes.county_of(lon, lat)
    if there is None or there == county or (filed is not None and there not in filed):
        return None
    return there if (county_shapes.distance_m(county, lon, lat) or 0.0) > FAR_M else None


def select_accounts(recs, ix, accounts, box, min_acres: float) -> dict:
    """Step 1, attributes first. {account: its row numbers} for every account that reaches the floor by the acres its
    rows record or by its outlines' boxes (`box`: a row's number -> its box), and for those on the ground of one of
    them. Over-includes by design; step 3 measures each boundary."""
    reach: dict[str, list] = {}
    for i, (account, _) in enumerate(accounts):
        if account:
            r = reach.setdefault(account, [0.0, 0.0, [], 0.0])
            acres = _legal(recs[i], ix) or 0.0
            r[0] += acres
            r[1] += _box_acres(box(i))
            r[2].append(i)
            r[3] = max(r[3], acres)                       # the whole account's may stand on every row
    picked = {account: rows for account, (added, boxed, rows, most) in reach.items()
              if boxed >= min_acres or added >= min_acres and most <= LEGAL_RATIO_LIMIT * boxed}
    # acres that LEGAL_RATIO_LIMIT refuses on the box are asked by their value (tract_record). A file with thousands of
    # them has its acres in another unit, and they select nothing
    far = [account for account, (added, *_) in reach.items() if added >= min_acres and account not in picked]
    if len(far) <= FAR_FEW:
        picked.update({account: reach[account][2] for account in far})
    # a tract is told with every account on its ground, and may reach the floor by them only together
    drawn = {box(i) for rows in picked.values() for i in rows}
    ground: dict[tuple, dict[str, float]] = {}
    for i, (account, _) in enumerate(accounts):
        b = box(i) if account else None
        if b is not None and (b in drawn or _box_acres(b) >= min_acres / 2):
            on = ground.setdefault(b, {})
            on[account] = max(on.get(account, 0.0), _legal(recs[i], ix) or 0.0)
    for on in ground.values():
        if len(on) > 1 and (on.keys() & picked.keys() or sum(on.values()) >= min_acres):
            for account in on:
                picked.setdefault(account, reach[account][2])
    return picked


def _legal(rec, ix) -> float | None:
    """The acres a row records, or None. LEGAL_AREA is in acres in every county's file."""
    from county_inventory import to_acres
    if "LEGAL_AREA" not in ix:
        return None
    a = to_acres(rec[ix["LEGAL_AREA"]], rec[ix["LGL_AREA_U"]] if "LGL_AREA_U" in ix else "")
    return None if a is None or placeholder_legal(a) else a


# A recorded legal acreage this many times the measured boundary is a slip or a
# placeholder, not a survey disagreement: Tarrant has 1,072,360 "acres" on a lot
# of 24, and Harris 20,010 on one of 0.12. Unless the land value is that of the
# recorded acres: then most of the holding is not drawn (Trinity has 8,959.5 acres
# at 3,500 dollars each, of which 68 are). Ordinary discrepancies (Burnet's
# largest is 2x) are kept and flagged as material.
#
# As far UNDER the boundary it is the record that is right. Of 664 tracts that
# record a twentieth of their outline or less (2 acres on a section of 640), the
# land value fits the recorded acres at 626 and the outline at 21; 17 have none.
# They are small holdings, drawn with the whole section they lie in. Read as an
# error, each stood in the list as a tract of 640 acres. So the value is asked
# (small_holding).
LEGAL_RATIO_LIMIT = 20.0


def _polygons(shape) -> list:
    """A shapefile shape -> polygons, each [exterior, hole, ...], in lon/lat.

    Shapefile rings are clockwise for an exterior and counter-clockwise for a
    hole, in source coordinates; a new exterior starts a new polygon."""
    from rings_bulk import rings_from
    rings = rings_from(shape)
    if not rings:
        return []
    out = []
    for ring in rings:
        a = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:]))
        if a <= 0 or not out:          # clockwise (negative signed area) = exterior
            out.append([ring])
        else:
            out[-1].append(ring)
    return out


# The ellipsoid of NAD 83 (GRS 80), on which the State's outlines are drawn.
_AXIS_M, _E2 = 6_378_137.0, 0.00669438002290


def _land(poly):
    """One polygon ([exterior, hole, ...], lon/lat) on the ellipsoid's cylindrical equal-area plane, where an area is
    the ground's own at any latitude and over any length. (111,320 and 110,540 m to a degree, used here before, read
    every tract 0.3 to 0.5 percent small: 640 acres as 637.)"""
    import shapely
    e = math.sqrt(_E2)

    def face(ring):
        plane = []
        for lon, lat in ring:
            s = math.sin(math.radians(lat))
            plane.append((_AXIS_M * math.radians(lon),
                          _AXIS_M * (1 - _E2) / 2 * (s / (1 - _E2 * s * s) + math.atanh(e * s) / e)))
        f = shapely.Polygon(plane if len(plane) > 3 else None)
        return f if f.is_valid else shapely.make_valid(f, method="structure")
    out = face(poly[0])
    for hole in poly[1:]:
        out = out.difference(face(hole))
    return out


def _poly_acres(poly) -> float:
    """Acres of one polygon (exterior less holes)."""
    return _land(poly).area / SQM_PER_ACRE if poly else 0.0


def one_land(lands: list) -> list[list[int]]:
    """Outlines (on the plane) that are one piece of land, together: their numbers, in order. Two are one when they
    share SAME_GROUND of the larger, however often and from whichever corner it was drawn."""
    import numpy as np
    import shapely
    shapes = np.array(lands, dtype=object)
    area = shapely.area(shapes)
    head = list(range(len(lands)))

    def first(i: int) -> int:
        while head[i] != i:
            i = head[i]
        return i
    # the same drawing, first: a thousand units may stand on one, and each pair of the rest is laid over the other
    drawn: dict[bytes, int] = {}
    for i, form in enumerate(shapely.to_wkb(shapes)):
        if area[i] > 0:
            head[i] = drawn.setdefault(form, i)
    apart = np.array([i for i in range(len(lands)) if head[i] == i], dtype=int)
    a, b = (apart[n] for n in shapely.STRtree(shapes[apart]).query(shapes[apart], predicate="intersects"))
    large = np.maximum(area[a], area[b])
    alike = (a < b) & (large > 0) & (np.minimum(area[a], area[b]) >= SAME_GROUND * large)
    a, b, large = a[alike], b[alike], large[alike]
    alike = shapely.area(shapely.intersection(shapes[a], shapes[b])) >= SAME_GROUND * large
    for i, j in zip(a[alike].tolist(), b[alike].tolist()):
        x, y = first(i), first(j)
        head[max(x, y)] = min(x, y)
    out: dict[int, list[int]] = {}
    for i in range(len(lands)):
        out.setdefault(first(i), []).append(i)
    return list(out.values())


def read_acres(figures: list[float], land_acres: float) -> tuple[float, bool]:
    """Acres recorded several times for one tract: the whole of it on every row, or on each row its own part. The land
    says which, by the reading nearer to it. -> (acres, whether they were added up)"""
    whole, added = max(figures), sum(figures)
    if len(figures) < 2 or land_acres <= 0:
        return whole, False
    return (added, True) if abs(math.log(added / land_acres)) < abs(math.log(whole / land_acres)) else (whole, False)


# What is added up over an account's pieces, and over the accounts on one piece of land: the record's field and the
# column of the State's file it comes from.
VALUES = {"parcel.land_value": "LAND_VALUE", "parcel.improvement_value": "IMP_VALUE",
          "parcel.market_value": "MKT_VALUE"}
# The columns that decide which rows are a large account's, and what its tract says.
READ = {"GEO_ID", "PROP_ID", "LEGAL_AREA", "LGL_AREA_U", "STAT_LAND_", "TAX_YEAR", *VALUES.values()}


def _value(rec, ix, column: str) -> float:
    try:                                                        # Bexar files "$1,234.00"
        said = str(rec[ix[column]] or 0) if column in ix else "0"
        return max(0.0, float(said.replace("$", "").replace(",", "")))
    except (TypeError, ValueError):                             # a value that is no number is passed over
        return 0.0


def two_rolls(recs, ix, accounts) -> bool:
    """Whether a file holds the rolls of two years: Wharton's has 73 accounts in 100 twice, with the same acres and
    other values. In every other county it is fewer than 6, and such records are several interests in one tract
    (Ochiltree's, of one owner, two, three and seven times one another)."""
    worth: dict[tuple, set[tuple]] = {}
    for rec, (account, _) in zip(recs, accounts):
        if account:
            worth.setdefault((account, _legal(rec, ix)), set()).add(tuple(_value(rec, ix, c) for c in VALUES.values()))
    twice = sum(len(values) > 1 for values in worth.values())
    return twice >= 10 and 4 * twice >= len(worth)


def lay_out(rows: list[tuple], again: bool = False) -> dict:
    """One account's rows, each (its polygons, its recorded acres or None, its values, all else that it says but for the
    outline's own measures: the owner first, then the land-use code), laid on the ground: its polygons, the land they
    cover, whose it is, and its parts, each (the acres of some of its outlines, the records filed on just those).

    A roll is joined to the outlines by account number, so an account of three pieces has its record on three rows, and
    three times its acres when they are added up. Rows that say the same are one record; and where the file holds the
    rolls of two years (`again`), so are those that differ by their values alone, with the larger of each."""
    import shapely
    drawn = sorted(((_land(p), p) for polys, *_ in rows for p in polys), key=lambda d: -d[0].area)
    once = [drawn[same[0]] for same in one_land([land for land, _ in drawn])]
    lands = [shapely.union_all([_land(p) for p in polys]) for polys, *_ in rows]
    filed: dict[tuple, dict[int, float]] = {}                 # a record -> the pieces of land it is on, and their acres
    for same in one_land(lands):
        for i in same:
            filed.setdefault(rows[i][1:], {})[same[0]] = lands[same[0]].area / SQM_PER_ACRE
    parts: dict[frozenset, tuple[float, dict]] = {}
    for (legal, values, said), on in filed.items():
        had = parts.setdefault(frozenset(on), (sum(on.values()), {}))[1].setdefault((legal, said), [])
        if had and again:
            had[0].update({f: max(v, had[0][f]) for f, v in values})
        else:
            had.append(dict(values))
    return {"polys": [p for land, p in once if land.area > 0], "land": shapely.union_all([land for land, _ in once]),
            "owners": [(said[0], said[1], legal) for _, records in parts.values() for legal, said in records],
            "parts": [(acres, [(legal, v) for (legal, _), had in records.items() for v in had])
                      for acres, records in parts.values()]}


def _alike(figures: list[float]) -> bool:
    return max(figures) <= 1.005 * min(figures)


def owners_way(accounts: list[list[tuple]]) -> tuple[bool | None, set[str]]:
    """What a county files for each of several owners of one account, learned over its accounts (each its parts, as
    lay_out gives them). Of the acres the whole (True; 103 counties) or a share (False; 39), or None where the file has
    fewer than three to tell by, or goes both ways. And the values that it files in shares: those that differ among the
    owners of one piece of land. In 35 counties more than a tenth do, and where they are equal there it takes all of
    them to make the county's price of an acre; in the others each is the whole."""
    said: list[bool] = []
    differ: dict[str, list[bool]] = {f: [] for f in VALUES}
    for acres, records in (part for parts in accounts for part in parts):
        filed = [legal for legal, _ in records]
        if len(filed) > 1 and all(filed) and acres > 0 and _alike(filed):
            whole, share = (abs(k * filed[0] / acres - 1) < 0.07 for k in (1, len(filed)))
            if whole or share:
                said.append(whole)
            for f in VALUES:
                if all(worth := [had.get(f) for _, had in records]):
                    differ[f].append(len(set(worth)) > 1)
    part = sum(said) / len(said) if len(said) >= 3 else 0.5
    return (True if part >= 0.9 else False if part <= 0.1 else None,
            {f for f, each in differ.items() if sum(each) > 0.1 * len(each)})


def read_parts(parts: list[tuple], land_acres: float, way: tuple[bool | None, set[str]] = (None, set())) -> dict:
    """An account's recorded acres and values, from its parts (lay_out) and its county's way (owners_way): the records
    of several owners on one part first, then the parts, which are records of different land. The county's way is asked
    where neither reading of several equal figures comes within 15 in 100 of the land."""
    whole, split = way

    def read(records: list[tuple], acres: float, apart: bool) -> tuple[float | None, dict, bool]:
        filed = [legal for legal, _ in records if legal]
        legal, added = read_acres(filed, acres) if filed else (None, False)
        plain = bool(legal) and acres > 0 and abs(legal / acres - 1) < 0.15      # what the land itself says
        if not apart and whole is not None and len(filed) > 1 and _alike(filed) and not plain:
            legal, added = (max(filed), False) if whole else (sum(filed), True)
        values = {}
        for f in VALUES:
            if v := [had[f] for _, had in records if had.get(f)]:
                # values that differ are shares, or parts. One value on all is the whole's on each, unless the acres or
                # the county's values are shares; on outlines that have acres of their own it is the account's, on each
                shares = added and _alike(filed) if apart else added or f in split
                values[f] = sum(v) if shares or len(set(v)) > 1 else v[0]
        return legal, values, added
    had = [read(records, acres, False) for acres, records in parts]
    legal, values, added = read([part[:2] for part in had], land_acres, True)
    return {"legal": legal, "values": values, "silent": 0, "alike": True,
            "added": "its rows" if added or any(by_row for *_, by_row in had) else None}


def land_value(values: dict) -> tuple[float | None, bool]:
    """A tract's land value, and whether it had to be worked out: the market value less the improvements, where the
    district publishes MKT_VALUE and no LAND_VALUE (Travis, Bexar, Williamson), or where its LAND_VALUE is the
    homesite's alone and the rest of the land stands in the market value (Webb: 1.71 dollars an acre beside 1,845).
    Under a quarter of it the latter is nearer to the county's price at 829 of 849 tracts; from a third to nine tenths
    the LAND_VALUE is, at 425 of 467. Without a land basis the lot test cannot run, and the tract would rank by a
    missing column instead of by the land."""
    filed, market = values.get("parcel.land_value"), values.get("parcel.market_value")
    bare = round(market) - round(values.get("parcel.improvement_value") or 0) if market else 0
    if filed and HOMESITE * filed >= bare:
        return filed, False
    return (bare, True) if bare > 0 else (filed or None, False)


def value_an_acre(tracts: list[dict]) -> float | None:
    """The middle land value of an acre, over the tracts whose recorded acres are within a tenth of their land; None
    where fewer than five say. The lots that only a wide box brought in are among them, as they should be: a small
    holding is priced as they are (1,950 dollars an acre in Webb, whose large tracts are on the roll at 2)."""
    each = sorted(value / t["legal"] for t in tracts if t["legal"] and (value := land_value(t["values"])[0])
                  and abs(t["legal"] * SQM_PER_ACRE / t["land"].area - 1) < 0.1)
    return each[len(each) // 2] if len(each) >= 5 else None


def small_holding(legal: float, land_acres: float, value: float, an_acre: float) -> bool:
    """Whether a recorded acreage far from its outline's is the account's own: its land value, at the county's price of
    an acre, comes nearer to it than to the outline."""
    acres = value / an_acre
    return abs(math.log(acres / legal)) <= abs(math.log(acres / land_acres))


def middle_of(poly: list) -> tuple[float, float]:
    """(lon, lat) of a point in a polygon ([exterior, hole, ...]): its centre, or where that lies in a bend or a hole a
    point on its land. The converter's is the middle of the box: one listed tract in forty had it off its land, one by
    30 km."""
    import shapely
    face = shapely.Polygon(poly[0], poly[1:])
    face = face if face.is_valid else shapely.make_valid(face, method="structure")
    at = face.centroid if face.contains(face.centroid) else shapely.point_on_surface(face)
    return round(at.x, 6), round(at.y, 6)


def owners_apart(owners: list[tuple]) -> dict:
    """What a tract says of its owners where its records name different ones, each (the name, the land-use code, its
    acres or None): that there is one on file, and that the land is not for sale where public bodies, or holders who do
    not sell (strategyscore), have half of it or more: by the recorded acres, or by the number of records where one of
    them has none."""
    from landspec import PUBLIC_OWNER
    from strategyscore import holding_class
    says: dict = {"ownership.owner_on_record": True} if any(name for name, *_ in owners) else {}
    share = [acres or 0 for *_, acres in owners]
    share = share if all(share) else [1] * len(owners)
    public = [bool(PUBLIC_OWNER.search(name)) for name, *_ in owners]
    holders = [holding_class({"_owner": name, "parcel.state_land_use": code}) for name, code, _ in owners]
    if 2 * sum(x for x, p, h in zip(share, public, holders) if p or h) >= sum(share):
        if any(public):
            says["ownership.owner_public"] = True
        if any(holders):
            says["ownership.holding_class"] = next(h for h in holders if h)
    return says


def one_ground(tracts: list[dict]) -> list[dict]:
    """One tract, one record. Districts open an account per undivided interest, draw a section whole for each who owns
    a part of it, and repeat a tract under several numbers. Accounts on the same land are one tract: the first of them
    (by number) is kept and lists the others in `parcel.shared_ground_accounts`, their values and their recorded acres
    are added up, and what they disagree on (the owner, the years held) is left unknown rather than taken from one."""
    tracts = sorted(tracts, key=lambda t: t["apn"])
    out = []
    for same in one_land([t["land"] for t in tracts]):
        members = [tracts[i] for i in same]
        kept = members[0]
        if len(members) > 1:
            kept = {**kept, "rec": dict(kept["rec"]), "accounts": [t["apn"] for t in members],
                    "codes": set().union(*(t["codes"] for t in members)),
                    "elsewhere": sum((t["elsewhere"] for t in members), Counter()),
                    "owners": [x for t in members for x in t["owners"]],
                    "values": {f: sum(t["values"].get(f, 0) for t in members)
                               for f in VALUES if any(t["values"].get(f) for t in members)}}
            worth = [land_value(t["values"]) for t in members]
            if any(value and not out for value, out in worth) and any(out for _, out in worth):
                # a homesite's account files its land value, and the farm's round it a market value alone
                kept["values"]["parcel.land_value"] = sum(value or 0 for value, _ in worth)
                kept["worked_out"] = sum(out for _, out in worth)
            filed = [t["legal"] for t in members if t["legal"]]
            kept["silent"] = len(members) - len(filed)
            kept["alike"] = bool(filed) and max(filed) <= 1.01 * min(filed)
            if filed:
                kept["legal"], added = read_acres(filed, kept["land"].area / SQM_PER_ACRE)
                kept["added"] = (f"the {len(members)} accounts on it" if added else
                                 next(t["added"] for t in members if t["legal"] == kept["legal"]))
            owner = sorted({f for t in members for f in t["rec"]
                            if f in ("_owner", "_situs", "_legal", "_year_built") or f.startswith("ownership.")})
            apart = [f for f in owner if len({repr(t["rec"].get(f)) for t in members}) > 1]
            for f in apart:
                kept["rec"].pop(f, None)
            if apart:
                kept["rec"]["parcel.identity_note"] = (
                    f"{len(members)} accounts share this tract and disagree on {len(apart)} field(s); those are left "
                    f"unknown rather than taken from one of them")
        out.append(kept)
    return out


def is_code(t: dict) -> bool:
    """Whether a number is a district's code for leftover outlines (streets, water, a survey) and no account's: the roll
    has neither acres nor a value for it, and its outlines lie in ten places or more. (Brewster has 43,783 acres under
    one, Bexar 2,178 outlines.)"""
    import shapely
    return not t["legal"] and not t["values"] and len(shapely.get_parts(t["land"].buffer(100.0))) >= CODE_PLACES


def parent_parts(tracts: list[dict]) -> set[str]:
    """The accounts that hold a part of a parent tract, each with the whole tract's acres: together with those beside
    them that record the same, their land comes to no more than the figure, and either makes it up (643.0 on five of
    Hutchinson's, of 205, 277, 38, 38 and 64 acres) or has one value too. Where it comes to more they are tracts of
    their own: 640 acres are a section, and Presidio records them on 2,000 accounts. So do two of which hardly anything
    is drawn (Hutchinson has 621.4 acres on one of 4 and on one of 5, 100 metres apart, at the same price)."""
    def hardly(t: dict) -> bool:
        return t["land"].area * LEGAL_RATIO_LIMIT < t["legal"] * SQM_PER_ACRE
    same: dict[float, list[dict]] = {}
    for t in tracts:
        if t["legal"]:
            same.setdefault(round(t["legal"], 1), []).append(t)
    out = set()
    for t in (t for alike in same.values() if len(alike) > 1 for t in alike):
        acres = t["legal"] * SQM_PER_ACRE
        near = [o for o in same[round(t["legal"], 1)]
                if o["land"].centroid.distance(t["land"].centroid) <= 2 * math.sqrt(acres)]
        drawn = sum(o["land"].area for o in near) / acres
        whole = drawn <= 1.15 and (drawn >= 0.85 or all(o["values"] == t["values"] for o in near))
        if len(near) > 1 and whole or hardly(t) and sum(map(hardly, near)) > 1:
            out.add(t["apn"])
    return out


def tract_record(t: dict, tax_year: str, recorded_on: dict | None = None, an_acre: float | None = None,
                 parts: set[str] | frozenset = frozenset(), county: str = "") -> dict:
    """The county file's record of one tract, with its acreage and its values stamped. `recorded_on`: an acreage as
    recorded, to the tenth -> how many accounts of the county record it. `an_acre`: the county's value of an acre.
    `parts`: the accounts that hold a part of a parent tract (parent_parts)."""
    import county_shapes
    from county_inventory import acreage_fields
    rec, land = dict(t["rec"]), t["land"].area / SQM_PER_ACRE
    rec["rings"] = t["polys"][0]
    if len(t["polys"]) > 1:
        rec["parcel.part_rings"] = t["polys"][1:]
    rec["parcel.pieces"] = len(t["polys"])
    # the polygon acreage is MEASURED on the boundary, never read from GIS_AREA
    rec["parcel.gross_acres"] = round(land, 3)
    rec["parcel.gross_acres_method"] = "measured on the StratMap boundary (all pieces, each once)"
    lon, lat = rec["location.lon"], rec["location.lat"] = middle_of(t["polys"][0])
    # the converter's check of the county, for this point
    for f in ("parcel.county_offset_m", "parcel.county_geom"):
        rec.pop(f, None)
    if (off := county_shapes.beyond_uncertainty(county, lon, lat, land)) is not None:
        rec["parcel.county_offset_m"], rec["parcel.county_geom"] = off, county_shapes.county_of(lon, lat) or ""
    legal, several, (value, worked_out) = t["legal"], len(t["accounts"]), land_value(t["values"])
    if legal:
        said = f"{legal:,.1f} legal acres"
        others = (recorded_on or {}).get(round(legal, 1), 0)
        # the land value, at the county's price: whether it is nearer to that of the recorded acres, and what part of
        # their worth, and of the outline's, it comes to
        nearer = bool(value and an_acre and small_holding(legal, land, value, an_acre))
        of_these, of_the_land = ((value or 0) / (an_acre * x) if an_acre else 0.0 for x in (legal, land))
        # what several accounts record on one tract is its acreage when each says the whole, or they add up to the land
        whole = t["alike"] and not (t["added"] or "").startswith("the ")
        over = legal > OVER_THE_LAND * land and not whole
        wrong = None
        if several > 1 and not nearer and (over or (t["silent"] and legal * OVER_THE_LAND < land)):
            wrong = (f"{said} recorded over {several - t['silent']} of the {several} accounts on these {land:,.1f} "
                     f"acres: {'more than the land' if legal > land else 'the others record none'}, not used")
        elif legal > LEGAL_RATIO_LIMIT * land and not 0.5 <= of_these <= 2:
            wrong = f"{said} against {land:,.1f} measured: a unit or placeholder error, not used"
        elif legal * LEGAL_RATIO_LIMIT < land and of_the_land >= 0.5:
            wrong = (f"{said} against {land:,.1f} measured, and the land value is the boundary's: a placeholder, "
                     f"not used")
        elif others > 1 and (t["apn"] in parts and legal > OVER_THE_LAND * land or legal >= 2 * land and not nearer):
            # Johnson records 542.9 acres on each sub-account of one subdivided tract (mapped pieces of 57 to 106
            # acres): 21 of the State's 77 strongest "500-acre tracts" were pieces of two such parents. But a section is
            # 640.0 acres on a great many accounts: one that is no part of another, and whose land value is that of the
            # recorded acres, holds what it records, however little of it is drawn.
            wrong = (f"{said} recorded on {others} accounts: the parent tract's figure, not this account's "
                     f"{land:,.1f}-acre boundary")
        if wrong:
            rec["parcel.legal_acres_rejected"], legal = wrong, None
    rec.update(acreage_fields(legal, rec.get("parcel.gross_acres")))
    if rec.get("parcel.legal_acres") is not None:
        rec["parcel.acquisition_acres_basis"] = ("district legal acreage (StratMap LEGAL_AREA"
                                                 + (f", {tax_year} roll" if tax_year else "")
                                                 + (f", the sum over {t['added']}" if t["added"] else "") + ")")
    for f, v in t["values"].items():
        rec[f] = round(v)
    if rec.get("parcel.market_value"):
        rec["_mkt_value"] = float(rec["parcel.market_value"])
    if worked_out:
        homesite = t["values"].get("parcel.land_value")
        rec["parcel.land_value"] = value
        rec["parcel.land_value_source"] = "market value less improvements (" + (
            f"the district's LAND_VALUE, {homesite:,.0f} dollars, is under a quarter of it: a homesite's)" if homesite
            else "the district published no LAND_VALUE)")
    elif t.get("worked_out"):
        rec["parcel.land_value_source"] = (f"LAND_VALUE, and the market value less improvements for {t['worked_out']} "
                                           f"of the {several} accounts, which file none or a homesite's")
    if "_owner" not in rec:                                      # its records name different ones, or none
        rec.update(owners_apart(t["owners"]))
    if t["codes"]:
        rec["parcel.state_land_use"] = ",".join(sorted(t["codes"]))
    if several > 1:
        rec["parcel.shared_ground_accounts"] = t["accounts"][1:]
    if t["elsewhere"]:
        rec["parcel.outlines_left_out"] = "; ".join(
            f"{n} in {c} County, which has a file of its own" for c, n in sorted(t["elsewhere"].items()))
    rec["parcel.large_tract_source"] = "StratMap Land Parcels 2026 (TxGIO), large-tract pull"
    return rec


def reaches(rec: dict, min_acres: float = MIN_ACRES) -> bool:
    """Whether a tract is a large one: by its recorded acres or by its boundary."""
    return max(rec.get("parcel.legal_acres") or 0, rec.get("parcel.gross_acres") or 0) >= min_acres


def list_row(county: str, apn: str, rec: dict, tax_year: str) -> dict:
    """A tract's row in the statewide list."""
    return {"county": county, "apn": apn, "acquisition_acres": rec.get("parcel.acquisition_acres"),
            "acquisition_basis": "legal" if rec.get("parcel.legal_acres") is not None else "polygon",
            "legal_acres": rec.get("parcel.legal_acres"), "polygon_acres": rec.get("parcel.gross_acres"),
            "discrepancy_pct": rec.get("parcel.acres_discrepancy_pct"), "pieces": rec.get("parcel.pieces") or 1,
            "lat": rec.get("location.lat"), "lon": rec.get("location.lon"), "tax_year": tax_year,
            "accounts": 1 + len(rec.get("parcel.shared_ground_accounts") or [])}


def _ours(path: str) -> bool:
    """Whether a county file is this pull's own, every record of it."""
    import cadio
    return os.path.exists(path) and all(
        isinstance(r, dict) and r.get("parcel.large_tract_source") for _, r in cadio.iter_records(path))


class Table:
    """A county's rows, out of all the shapefiles of its archive, as one table. Of every row only the columns in READ
    are held, and the tables are read as streams: Harris's 1.5 million rows are 3 GB, and more as records."""

    def __init__(self, z: zipfile.ZipFile):
        import shapefile
        self.stems = sorted(n[:-4] for n in z.namelist() if n.endswith(".shp"))
        self.drawn = [(z.read(stem + ".shp"), z.read(stem + ".shx")) for stem in self.stems]
        self.files = [shapefile.Reader(shp=io.BytesIO(shp), shx=io.BytesIO(shx), dbf=z.open(stem + ".dbf"))
                      for stem, (shp, shx) in zip(self.stems, self.drawn)]
        self.fields = self.files[0].fields[1:]
        if any(f.fields[1:] != self.fields for f in self.files):
            raise ValueError("the archive's shapefiles have different columns")
        read = [f[0] for f in self.fields if f[0].upper() in READ]
        self.ix = {name.upper(): i for i, name in enumerate(read)}
        self.rows: list[tuple] = []
        self.at: list[tuple[int, int]] = []                     # a row's shapefile, and its number there
        for k, f in enumerate(self.files):
            for x in f.iterRecords(fields=read):                # deleted rows are passed over
                if x is not None:
                    self.rows.append(tuple(x))
                    self.at.append((k, x.oid))

    def box(self, i: int) -> tuple | None:
        k, n = self.at[i]
        return _box(*self.drawn[k], n)

    def shape(self, i: int):
        k, n = self.at[i]
        return self.files[k].shape(n)

    def whole(self, i: int) -> list:
        """All columns of a row. In the rows' order: the stream is read on, not begun again."""
        k, n = self.at[i]
        return list(next(self.files[k].iterRecords(start=n)) or [])


def converted(county: str, z: zipfile.ZipFile, table: Table, accounts: list[tuple[str, bool]],
              rows_of: dict[str, list[int]]) -> tuple[dict[str, dict], dict[int, list], dict[int, tuple]]:
    """Step 2: the chosen rows through the converter. {account: the record of its largest piece}, and of each row its
    polygons and what it says but for the outline's measures and the values, the owner and the land-use code first."""
    import contextlib
    import shapefile
    from stratmap_convert import convert
    at = {f[0].upper(): i for i, f in enumerate(table.fields)}
    rest = [i for f, i in at.items() if f not in {"GIS_AREA", "SHAPE_LENG", "SHAPE_AREA", *VALUES.values()}]
    shapes: dict[int, list] = {}
    said: dict[int, tuple] = {}
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "sel")
        w = shapefile.Writer(base, shapeType=table.files[0].shapeType)
        for f in table.fields:
            w.field(*f)  # pyright: ignore[reportArgumentType]  (functools.wraps hides that it binds self)
        for i in sorted(i for rows in rows_of.values() for i in rows):
            s, rec = table.shape(i), table.whole(i)
            assert s is not None                                # no bounding box is given
            said[i] = (*(str(rec[at[f]] or "").strip() if f in at else "" for f in ("OWNER_NAME", "STAT_LAND_")),
                       *(rec[c] for c in rest))
            if accounts[i][1] and "GEO_ID" in at:               # the property number is the account: the converter
                whole = str(rec[at["PROP_ID"]]).strip()         # takes the GEO_ID where there is one
                rec[at["GEO_ID"]] = "" if accounts[i][0] == whole else accounts[i][0]
            for f in ("GIS_AREA", "LEGAL_AREA"):                # and measures the outline where no acres are filed:
                if f in at:                                     # its pieces are ranked by the land, whatever unit
                    rec[at[f]] = ""                             # the file is in
            w.record(*rec)
            w.shape(s)
            shapes[i] = _polygons(s)
        w.close()
        for ext in (".prj", ".cpg"):
            if table.stems[0] + ext in z.namelist():
                with open(base + ext, "wb") as fh:
                    fh.write(z.read(table.stems[0] + ext))
        sel_zip = os.path.join(tmp, "sel.zip")
        with zipfile.ZipFile(sel_zip, "w") as zo:
            for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                if os.path.exists(base + ext):
                    zo.write(base + ext, "sel" + ext)
        conv = os.path.join(tmp, f"{county}.json")
        with contextlib.redirect_stdout(io.StringIO()):
            convert(county, sel_zip, dest=conv)
        with open(conv, encoding="utf-8") as fh:
            data = json.load(fh)
    records: dict[str, dict] = {}
    for apn, rec in data.items():
        if not isinstance(rec, dict) or rec.get("_quarantine"):
            continue
        account = str(rec.get("parcel.source_apn") or apn.split("~")[0])
        if (rec.get("parcel.gross_acres") or 0) > (records.get(account, {}).get("parcel.gross_acres") or -1):
            records[account] = rec
    return records, shapes, said


def tracts_of(county: str, z: zipfile.ZipFile, min_acres: float, filed: frozenset | None) -> tuple[dict, dict, str]:
    """A county's large tracts, from its archive: {number: record}, what was counted on the way, and the roll's year."""
    table = Table(z)
    recs, ix = table.rows, table.ix
    wide = next((f[2] for f in table.fields if f[0].upper() == "PROP_ID"), 0)
    accounts = cut_numbers(accounts_of(recs, ix), wide, table.box, lambda i: _legal(recs[i], ix),
                           lambda i: sum(_poly_acres(p) for p in _polygons(table.shape(i))))
    counts = {"rows": len(recs), "rows_without_a_number": sum(1 for a, _ in accounts if not a),
              "outlines_elsewhere": 0, "codes": 0}
    tax_year = next((str(x[ix["TAX_YEAR"]]) for x in recs if "TAX_YEAR" in ix and x[ix["TAX_YEAR"]]), "")
    # step 1: the rows of each account that can be a large one, without another county's outlines
    elsewhere: dict[str, Counter] = {}
    rows_of: dict[str, list[int]] = {}
    for account, rows in select_accounts(recs, ix, accounts, table.box, min_acres).items():
        for i in rows:
            there = lies_elsewhere(county, table.box(i), filed)
            if there is None:
                rows_of.setdefault(account, []).append(i)
            else:
                elsewhere.setdefault(account, Counter())[there] += 1
                counts["outlines_elsewhere"] += 1
    if not rows_of:
        return {}, counts, tax_year
    name = next((k for k, f in enumerate(table.fields) if f[0].upper() == "OWNER_NAME"), None)
    if name is not None:
        prop = ix.get("PROP_ID")
        one = len(rows_of)
        rows_of = told_by_owner(
            rows_of, lambda i: prop is not None and not no_number(str(recs[i][prop] or "").strip()), table.box,
            lambda i: str(table.whole(i)[name] or "").strip().upper())
        counts["accounts_by_owner"] = len(rows_of) - one
        for account, rows in rows_of.items():
            for i in rows:
                if accounts[i][0] != account:
                    accounts[i] = (account, True)
    recorded: dict[float, set[str]] = {}                        # an acreage -> the accounts that record it
    for i, (account, _) in enumerate(accounts):
        acres = _legal(recs[i], ix) or 0.0
        if account and acres >= min_acres:
            recorded.setdefault(round(acres, 1), set()).add(account)
    again = two_rolls(recs, ix, accounts)
    records, shapes, said = converted(county, z, table, accounts, rows_of)
    # step 3: one tract an account, its rows read together
    laid = {account: lay_out([(shapes[i], _legal(recs[i], ix),
                               tuple((f, _value(recs[i], ix, c)) for f, c in VALUES.items()), said[i])
                              for i in rows_of[account]], again) for account in records}
    way = owners_way([t["parts"] for t in laid.values()])
    tracts = []
    for account, rec in records.items():
        t = laid[account]
        t = {**t, **read_parts(t["parts"], t["land"].area / SQM_PER_ACRE, way), "apn": account, "rec": rec,
             "accounts": [account], "codes": {code.upper() for _, code, _ in t["owners"]} - {""},
             "elsewhere": elsewhere.get(account) or Counter()}
        if not t["polys"]:                                      # an account with no outline is nowhere to be shown
            continue
        if is_code(t):
            counts["codes"] += 1
            continue
        tracts.append(t)
    folded = one_ground(tracts)
    recorded_on, an_acre = {acres: len(on) for acres, on in recorded.items()}, value_an_acre(folded)
    parts = parent_parts(folded)
    out = {t["apn"]: tract_record(t, tax_year, recorded_on, an_acre, parts, county) for t in folded}
    out = {apn: rec for apn, rec in out.items() if reaches(rec, min_acres)}
    return out, counts, tax_year


def counted(records: list[dict], min_acres: float = MIN_ACRES) -> dict:
    """What the ledger says of a county's file: its tracts, those with the floor's acres to buy, the accounts folded."""
    return {"tracts": len(records),
            "acquisition_500": sum((rec.get("parcel.acquisition_acres") or 0) >= min_acres for rec in records),
            "accounts_folded": sum(len(rec.get("parcel.shared_ground_accounts") or []) for rec in records)}


def pull_county(res: dict, min_acres: float = MIN_ACRES, filed: frozenset | None = None, again: bool = False) -> dict:
    """One county's large tracts, from its archive to its county file. `filed`: the counties the State has a file for.
    `again`: a file this pull wrote before is replaced; any other is never touched."""
    import cadio
    county = county_of(res)
    dest = os.path.join(CAD, f"{county}.json")
    try:
        if os.path.exists(dest) and not (again and _ours(dest)):
            return {"county": county, "skipped": "a county file already exists (never overwritten)"}
    except Exception as e:                                          # one county never stops the state
        return {"county": county, "error": f"its county file cannot be read ({type(e).__name__})"}
    os.makedirs(SRC, exist_ok=True)
    zp = os.path.join(SRC, os.path.basename(res["resource"]))
    t0 = time.time()
    try:
        if not fetch(res["resource"], zp, expect=int(res.get("filesize") or 0) or None):
            # The catalogue's byte count is stale for some counties; the zip's own
            # directory is the real test of a complete download.
            if not fetch(res["resource"], zp, expect=None):
                return {"county": county, "error": "download failed"}
        with zipfile.ZipFile(zp) as z:
            out, counts, tax_year = tracts_of(county, z, min_acres, filed)
        if out:
            cadio.write(dest, out)                              # atomic: never a half-written county
        elif os.path.exists(dest):                              # pulled anew, and no large tract is left
            os.unlink(dest)
        return {"county": county, **counts, **counted(list(out.values()), min_acres), "tax_year": tax_year,
                "seconds": round(time.time() - t0, 1),
                "inventory": [list_row(county, apn, rec, tax_year) for apn, rec in out.items()]}
    except Exception as e:                                          # one county never stops the state
        return {"county": county, "error": f"{type(e).__name__}: {e}"}
    finally:
        try:
            os.unlink(zp)
        except OSError:
            pass


def _ledger_load() -> dict:
    try:
        with open(LEDGER, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:                                   # one that is there and cannot be read is no empty one
        return {}


def _ledger_save(led: dict) -> None:
    """Whole or not at all: a run that is stopped while it writes leaves the ledger of before."""
    with open(LEDGER + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(led, fh, indent=1, sort_keys=True)
    os.replace(LEDGER + ".tmp", LEDGER)


def _pulled() -> dict:
    """The counties whose file is this pull's, with their ledger entries (a county's own enriched file is never
    touched)."""
    return {c: v for c, v in sorted(_ledger_load().items())
            if (v.get("tracts") or 0) > 0 and _ours(os.path.join(CAD, f"{c}.json"))}


def read_inventory() -> list[dict]:
    try:
        with gzip.open(INVENTORY, "rt", newline="") as fh:
            return list(csv.DictReader(fh))
    except FileNotFoundError:
        return []


def write_inventory(rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(INVENTORY), exist_ok=True)
    with open(INVENTORY + ".tmp", "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as gz, \
            io.TextIOWrapper(gz, encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=INV_COLS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda x: (x["county"], str(x["apn"]))))
    os.replace(INVENTORY + ".tmp", INVENTORY)                   # whole or not at all


def _record(res: dict) -> None:
    with _lock:
        led = _ledger_load()
        inv = res.pop("inventory", None)
        res["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        before = led.get(res["county"]) or {}
        # a pull again that fails, or that meets a file of another source, leaves the county as it was pulled before
        kept = {k: res[k] for k in ("error", "skipped") if k in res}
        led[res["county"]] = {**before, **kept} if kept and "tracts" in before else res
        _ledger_save(led)
        if inv is not None:
            write_inventory([x for x in read_inventory() if x["county"] != res["county"]] + inv)
    tag = res.get("error") or res.get("skipped") or (
        f"{res.get('tracts', 0)} tracts ({res.get('acquisition_500', 0)} at 500+ acquisition acres) "
        f"of {res.get('rows', 0):,} rows")
    print(f"  {res['county']}: {tag} [{res.get('seconds', '-')}s]", flush=True)


def land_of(rec: dict):
    """The land a county file's record covers, on the equal-area plane."""
    import shapely
    return shapely.union_all([_land(p) for p in [rec.get("rings"), *(rec.get("parcel.part_rings") or [])] if p])


def across_counties(counties: list[str]) -> list[tuple[str, str, str, str]]:
    """A tract on the county line stands on both counties' rolls, each with the whole of it drawn: one tract, once. The
    county its middle lies in keeps it and lists the other's account; the other county's file loses it. Returns
    [(county, account, the county that keeps it, its account there)]."""
    import cadio
    import county_shapes
    from county_inventory import acreage_fields
    places: dict[tuple[int, int], list[tuple]] = {}
    pairs = []
    for c in sorted(counties):
        lite, _ = cadio.read_lite(os.path.join(CAD, f"{c}.json"),
                                  ("location.lon", "location.lat", "parcel.gross_acres"))
        for apn, r in lite.items():
            x, y, acres = (r.get(f) for f in ("location.lon", "location.lat", "parcel.gross_acres"))
            if x is None or y is None or not acres:
                continue
            gx, gy = int(x * 200), int(y * 200)                 # cells of about 500 m
            for near in ((gx + dx, gy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                pairs += [(o, (c, apn)) for *o, size in places.get(near, ())
                          if o[0] != c and min(acres, size) >= SAME_GROUND * max(acres, size)]
            places.setdefault((gx, gy), []).append((c, apn, acres))
    files: dict[str, dict] = {}
    stamps: dict[str, tuple | None] = {}
    out = []
    for one, two in pairs:
        for c in (one[0], two[0]):
            if c not in files:
                files[c], stamps[c] = cadio.read(os.path.join(CAD, f"{c}.json"))
        a, b = files[one[0]].get(one[1]), files[two[0]].get(two[1])
        if a is None or b is None or len(one_land([land_of(a), land_of(b)])) == 2:
            continue
        keep, lose = (one, two) if county_shapes.contains(one[0], a["location.lon"], a["location.lat"]) else (two, one)
        lost = files[lose[0]].pop(lose[1])
        kept = files[keep[0]][keep[1]]
        told = kept.get("parcel.shared_ground_accounts") or []
        more = [f"{lose[0]} County {n}" for n in [lose[1], *(lost.get("parcel.shared_ground_accounts") or [])]]
        kept["parcel.shared_ground_accounts"] = [*told, *(n for n in more if n not in told)]
        # the roll whose recorded acres come nearer to the land says what is recorded (Martin's records none of three
        # tracts, Bee's its own half of one)
        ours, theirs, drawn = kept.get("parcel.legal_acres"), lost.get("parcel.legal_acres"), kept["parcel.gross_acres"]
        if theirs and (not ours or abs(math.log(theirs / drawn)) < abs(math.log(ours / drawn))) and theirs != ours:
            kept.update(acreage_fields(theirs, drawn))
            kept["parcel.acquisition_acres_basis"] = (f"{lost.get('parcel.acquisition_acres_basis')}, "
                                                      f"on {lose[0]} County's roll")
            if lost.get("parcel.land_value"):                   # and what these acres are worth
                for f in (*VALUES, "_mkt_value", "parcel.land_value_source"):
                    kept.pop(f, None)
                    if f in lost:
                        kept[f] = lost[f]
        out.append((*lose, *keep))
    for c in {c for lost in out for c in (lost[0], lost[2])}:
        cadio.write(os.path.join(CAD, f"{c}.json"), files[c], stamps[c])
    return out


def faults(rows: list[dict]) -> list[str]:
    """What a list of distinct land cannot hold, a sentence each: more acres in a county than the county has, an
    outline in another county, one place twice, a tract with no measure of the floor, a number that is none."""
    import county_shapes
    out = []
    with open(county_shapes.LAYER, encoding="utf-8") as fh:
        layer = json.load(fh)["features"]
    area = {f["properties"]["name"]: sum(_poly_acres(p) for p in (
        [f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon" else f["geometry"]["coordinates"]))
        for f in layer}
    counties = {x["county"] for x in rows}
    listed: dict[str, float] = {}
    here: dict[tuple, list[tuple]] = {}
    for x in rows:
        who, acres = f"{x['county']} {x['apn']}", float(x["polygon_acres"] or 0)
        listed[x["county"]] = listed.get(x["county"], 0.0) + acres
        if no_number(x["apn"]):
            out.append(f"{who}: not an account number")
        if max(acres, float(x["legal_acres"] or 0)) < MIN_ACRES:
            out.append(f"{who}: no measure reaches {MIN_ACRES:,.0f} acres")
        lon, lat = float(x["lon"]), float(x["lat"])
        far = county_shapes.distance_m(x["county"], lon, lat) or 0.0
        if far > FAR_M and (county_shapes.county_of(lon, lat) or x["county"]) in counties:      # or in no county
            out.append(f"{who}: {far / 1000:,.0f} km outside the county")
        beside = sorted({(round(lon + dx, 3), round(lat + dy, 3)) for dx in (-1e-4, 1e-4) for dy in (-1e-4, 1e-4)})
        out += [f"{who}: the same land as {other}" for cell in beside for other, ox, oy, oa in here.get(cell, ())
                if abs(ox - lon) < 1e-4 and abs(oy - lat) < 1e-4 and abs(oa - acres) <= 0.001 * acres]
        here.setdefault((round(lon, 3), round(lat, 3)), []).append((who, lon, lat, acres))
    out += [f"{c} {apn}: listed {n} times" for (c, apn), n in Counter((x["county"], x["apn"]) for x in rows).items()
            if n > 1]
    out += [f"{c}: {a:,.0f} acres listed, and the county has {area[c]:,.0f}" for c, a in sorted(listed.items())
            if a > area[c]]
    return out


def _alone():
    """Hold this program's files until it ends: two runs at once write over each other's ledger, list and downloads.
    (A lock of the process's own: its workers do not inherit it, so it is gone when the process is.)"""
    import fcntl
    os.makedirs(CAD, exist_ok=True)
    fh = open(LEDGER + ".lock", "w")
    try:
        fcntl.lockf(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another run of large_tracts.py is writing these files; wait until it has ended")
    return fh


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pull")
    p.add_argument("--all", action="store_true")
    p.add_argument("--counties")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--min-acres", type=float, default=MIN_ACRES)
    p.add_argument("--redo-errors", action="store_true")
    p.add_argument("--again", action="store_true", help="also the counties pulled before, in place of their files")
    sub.add_parser("status")
    sub.add_parser("dedupe")
    sub.add_parser("inventory")
    sub.add_parser("check")
    a = ap.parse_args()
    held = _alone() if a.cmd in ("pull", "dedupe", "inventory") else None  # noqa: F841  (let go of at the end)
    if a.cmd == "check":
        import county_shapes
        rows = read_inventory()
        none = sorted(set(county_shapes.shapes()) - {x["county"] for x in rows} - {"Donley"})      # Donley files none
        late = sorted(c for c, v in _ledger_load().items() if v.get("tracts") and not v.get("deduped"))
        found = [*faults(rows), *([f"no tract listed in {len(none)} counties: {', '.join(none)}"] if none else []),
                 *([f"pulled after the last dedupe, so that a tract on their line may stand twice: {', '.join(late)}"]
                   if late else [])]
        print("\n".join(found) or "none of the faults that this looks for is in the list")
        sys.exit(1 if found else 0)
    if a.cmd == "inventory":
        # from the county files as they stand (after dedupe), one row a tract
        import cadio
        mine = _pulled()
        rows = [list_row(c, apn, rec, v.get("tax_year") or "") for c, v in mine.items()
                for apn, rec in cadio.iter_records(os.path.join(CAD, f"{c}.json")) if isinstance(rec, dict)]
        # a county whose file is not this pull's (Burnet beside its own enriched one) stays as it is listed
        read = {*mine, *(c for c, v in _ledger_load().items() if v.get("tracts") == 0)}
        kept = [x for x in read_inventory() if x["county"] not in read]
        write_inventory(rows + kept)
        print(f"{len(rows) + len(kept):,} tracts -> {INVENTORY}")
        if kept:
            print(f"  {len(kept):,} of them as they were listed, in counties whose file is not this pull's: "
                  f"{', '.join(sorted({x['county'] for x in kept}))}")
        return
    if a.cmd == "dedupe":
        import cadio
        mine = _pulled()
        lost = across_counties(list(mine))
        for c, apn, there, kept in lost:
            print(f"  {c} {apn}: the same land as {there} {kept}, which lies in {there}", flush=True)
        led = _ledger_load()
        for c in {c for pair in lost for c in (pair[0], pair[2])}:
            led[c].update(counted([r for _, r in cadio.iter_records(os.path.join(CAD, f"{c}.json"))
                                   if isinstance(r, dict)]))
        for c, _, there, _ in lost:                         # whose account stands in the other's file, and only there
            led[there]["holds"] = sorted({*led[there].get("holds", []), c})
        for c in mine:                                      # until it is pulled anew
            led[c]["deduped"] = True
        _ledger_save(led)
        print(f"{len(lost)} tracts stood in two counties' files")
        return
    led = _ledger_load()
    if a.cmd == "status":
        done = [v for v in led.values() if "tracts" in v]
        print(f"{len(done)} counties pulled, {sum(v['tracts'] for v in done):,} tracts; "
              f"errors: {[k for k, v in led.items() if 'error' in v]}")
        return
    cat = catalogue()
    filed = frozenset(county_of(x) for x in cat)
    want = None if a.all else {c.strip() for c in (a.counties or "").split(",") if c.strip()}
    if want is not None and want - filed:
        sys.exit(f"no county of that name in the catalogue: {', '.join(sorted(want - filed))}")
    todo = []
    for res in sorted(cat, key=lambda x: -int(x.get("filesize") or 0)):     # largest first, so they are not the tail
        c = county_of(res)
        if c == "Texas":                       # the whole-state archive; every county is pulled on its own
            continue
        if want is not None and c not in want:
            continue
        prev = led.get(c) or {}
        pulled = prev.get("tracts") == 0 or "tracts" in prev and os.path.exists(os.path.join(CAD, f"{c}.json"))
        if pulled and not a.again and not (a.redo_errors and "error" in prev):
            continue
        todo.append(res)
    # a county that keeps a tract of two rolls holds the other's account, which stands nowhere else: they go together
    now = {county_of(x) for x in todo}
    beside = {n for c in now for n in (led.get(c) or {}).get("holds", [])} - now
    todo += [x for x in cat if county_of(x) in beside]
    print(f"{len(todo)} counties to pull, {sum(int(x.get('filesize') or 0) for x in todo) / 1e9:.1f} GB", flush=True)
    if beside:
        print(f"  {', '.join(sorted(beside))} among them: accounts of theirs stand in the files that are pulled anew")
    stand = [v.get("at") or "" for c, v in led.items() if "tracts" in v and c not in now | beside]
    if stand:
        print(f"  {len(stand)} stand as they were pulled before, the first of them on {min(stand)[:10]}")
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        # each is recorded as it is finished; a file of this pull's own that the ledger does not tell of is a stopped
        # pull's
        jobs = [ex.submit(pull_county, x, a.min_acres, filed, a.again or a.redo_errors or county_of(x) in beside
                          or "tracts" not in (led.get(county_of(x)) or {})) for x in todo]
        try:
            for job in as_completed(jobs):
                _record(job.result())
        finally:
            for job in jobs:                                # stopped: what has not been begun is not begun
                job.cancel()
    print("done", flush=True)


if __name__ == "__main__":
    main()
