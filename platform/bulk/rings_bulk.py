#!/usr/bin/env python3
"""
rings_bulk — recover parcel BOUNDARIES from StratMap, for the parcels that need them.

    python3 platform/bulk/rings_bulk.py --county Karnes
    python3 platform/bulk/rings_bulk.py --play-counties

WHY THIS RATHER THAN geom_bulk. geom_bulk asks each county's own ArcGIS service
and is the right tool where one is registered — but it has exactly two, and
registering 109 more means researching 109 different endpoints, APN fields and
key paddings one at a time. StratMap already publishes every county's parcels as
a polygon shapefile, from ONE catalogue, in ONE schema. The rings were in hand
during the original conversion and were thrown away: stratmap_convert reads
shp.bbox for a centroid and never looks at the points.

WHAT A BOUNDARY BUYS, and why it is worth a re-download:

  * "Wells ON the parcel, none of them active" is the cheapest visible signature
    of a LAPSED OIL AND GAS LEASE, and it needs no production data at all. It
    needs a polygon: a well 300 m from a centroid may be on this parcel or the
    neighbour's. Across 109 enriched counties that signal currently resolves
    ZERO times, because boundaries exist for 2 parcels statewide.
  * NO_LEGAL_ACCESS stops being permanently starved — frontage needs a boundary.
  * sfha_fraction stops being a square centred on the centroid.

SELECTIVE BY DESIGN. Rings for 5.1M play-county parcels would be gigabytes to
serve a question most of them cannot answer. A boundary only changes an answer
where something is near enough to be arguably on it, so the default scope is
parcels with a well within reach — and REACH SCALES WITH THE PARCEL. A 600-acre
tract is about 1.5 km across, so a well 900 m from its centroid may sit squarely
on it; a fixed 400 m radius would quietly exclude exactly the large tracts a
mineral buyer is most interested in.

THE ZIP IS DELETED AFTER USE, as in statewide_pull: peak disk is one county's
archive, not the state's. Downloads verify magic AND size, because a truncated
zip still starts with PK and eleven metro counties once sailed past a magic-only
check into a parser that blamed the file.
"""

from __future__ import annotations
import argparse, json, math, os, sys, time, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402
from landingest import normalise_lonlat                            # noqa: E402
from statewide_pull import catalogue, county_of, fetch             # noqa: E402
from stratmap_convert import archive_rows, geom_id, source_apn     # noqa: E402

SRC = os.path.join(ROOT, "cad_local", "src")
SQM_PER_ACRE = 4046.8564224
MIN_REACH_M = 400.0        # the wells pass's own radius; never search less
# ~2 m at Texas latitudes. Fine enough for a point-in-polygon and for flood
# clipping, coarse enough that a county of rings stays in single-digit MB.
ROUND = 5
SAME_PLOT_M = 15.0         # a record's point is its drawing's middle; drawn anew it moves by less (roll_diff.MATCH_M)


def reach_m(rec: dict) -> float:
    """How far from this parcel's centroid a well could still be on it.

    Half the side of an equal-area square is the honest scale of a parcel:
    exact for a square, an underestimate for a long thin tract and an
    overestimate for a compact one. Bounded below by the wells pass's own
    radius so this never searches a smaller area than the data was gathered at.
    """
    ac = rec.get("parcel.gross_acres")
    if not isinstance(ac, (int, float)) or ac <= 0:
        return MIN_REACH_M
    return max(MIN_REACH_M, math.sqrt(ac * SQM_PER_ACRE) / 2.0)


def wants_rings(rec: dict) -> bool:
    """Does a boundary change any answer for this parcel?

    Only where something is near enough to be arguably ON it. A parcel with no
    well within its own reach gets the same answer from a polygon as from a
    point, and the polygon costs bytes to store and time to test.
    """
    if rec.get("rings"):
        return False
    d = rec.get("parcel.nearest_well_m")
    return isinstance(d, (int, float)) and d <= reach_m(rec)


def off_m(rec: dict, x0: float, y0: float, x1: float, y1: float) -> float:
    """How far a record's point lies from the middle of a box, in metres; endless where either is no place."""
    lon, lat = normalise_lonlat((x0 + x1) / 2, (y0 + y1) / 2)
    at = rec.get("location.lon"), rec.get("location.lat")
    if lon is None or lat is None or not isinstance(at[0], (int, float)) or not isinstance(at[1], (int, float)):
        return math.inf
    return math.hypot((at[0] - lon) * 111_320 * math.cos(math.radians(lat)), (at[1] - lat) * 110_540)


def astray(rec: dict) -> bool:
    """Whether the outline on file is not the record's own: the middle of its box is not the record's point. Until
    2026-12-28 the bare number of several plots was given the outlines of them all."""
    at = [p for ring in rec.get("rings") or [] for p in ring]
    return bool(at) and off_m(rec, min(p[0] for p in at), min(p[1] for p in at),
                              max(p[0] for p in at), max(p[1] for p in at)) > SAME_PLOT_M


def record_of(shape, pieces: list, data: dict) -> str:
    """Which of a number's records, (the hash of its drawing, its key), a drawing belongs to: the one that was made from
    it; the number's only one; else the one whose point is the middle of the drawing, since the State draws a county
    anew from one edition to the next and a file can be older than the hashes. "" where it is none of them."""
    own = geom_id(shape)
    for key, apn in pieces:
        if key == own:
            return apn
    if len(pieces) == 1:
        return pieces[0][1]
    far, apn = min((off_m(data[apn], *shape.bbox), apn) for _, apn in pieces)
    return apn if far <= SAME_PLOT_M else ""


def rings_from(shape) -> list[list[list[float]]] | None:
    """Shapefile parts -> the ring format landingest._points_in_parcel expects.

    Coordinates are normalised individually rather than by bounding box: 51 of
    253 counties arrive in Web Mercator, and a ring half converted is worse
    than one not converted at all, because nothing downstream rejects it.
    """
    pts = getattr(shape, "points", None)
    if not pts:
        return None
    parts = list(getattr(shape, "parts", [0])) or [0]
    out = []
    for i, start in enumerate(parts):
        end = parts[i + 1] if i + 1 < len(parts) else len(pts)
        ring = []
        for x, y in pts[start:end]:
            lon, lat = normalise_lonlat(x, y)
            if lon is None:
                return None                 # refuse a partly-converted ring
            ring.append([round(lon, ROUND), round(lat, ROUND)])
        if len(ring) >= 4:
            out.append(ring)
    return out or None


def pull(county: str, res: dict, force_all: bool = False) -> tuple[int, int]:
    """Merge rings into one county. Returns (wanted, written)."""
    path = os.path.join(ROOT, "cad_local", f"{county}.json")
    if not os.path.exists(path):
        print(f"  {county}: no cad_local file — nothing to merge into")
        return (0, 0)
    # Streamed: the want test reads three fields, and the boundaries are
    # stamped onto the file as it streams past a second time.
    data, stamp = cadio.read_lite(path, ("parcel.gross_acres", "rings", "parcel.nearest_well_m",
                                         "parcel.source_apn", "_geom_id", "location.lon", "location.lat"))
    # A RECORD IS ONE PIECE OF GROUND UNDER A NUMBER (stratmap_convert): "123" and
    # "123~1" are two drawings that the district numbered alike, and each gets its
    # own (record_of). Until 2026-12-28 the bare number got every drawing filed
    # under it and "123~1" none: such an outline is fetched anew.
    records: dict[str, list] = {}
    for a, r in data.items():
        if isinstance(r, dict) and not a.startswith("_"):
            records.setdefault(str(r.get("parcel.source_apn") or a), []).append((r.get("_geom_id"), a))
    several = {a for pieces in records.values() if len(pieces) > 1 for _, a in pieces}
    want = {a for a, r in data.items()
            if isinstance(r, dict) and (force_all or wants_rings(r) or a in several and astray(r))}
    if not want:
        print(f"  {county}: no parcel needs a boundary")
        return (0, 0)

    os.makedirs(SRC, exist_ok=True)
    zp = os.path.join(SRC, os.path.basename(res["resource"]))
    try:
        if not fetch(res["resource"], zp, expect=res.get("filesize")):
            print(f"  {county}: download failed")
            return (len(want), 0)
        # AN APN IS NOT ONE SHAPE. Condo regimes and stacked accounts share a
        # GEO_ID — stratmap_convert counts ~450k of them in Travis alone — so
        # the first cut wrote 8,653 boundaries for 7,104 wanted parcels, taking
        # whichever record came last. Accumulate instead, and deduplicate.
        #
        # Duplicates are two different things and the dedupe settles both.
        # _inside_any is EVEN-ODD across a feature's rings: two disjoint tracts
        # on one account each toggle once, so keeping both is correct and
        # answers "is the well on any part of this account's land". Two stacked
        # accounts on the SAME footprint would toggle twice and report a well
        # squarely inside as outside — so identical rings collapse to one.
        by_apn: dict[str, list] = {}
        seen: dict[str, set] = {}
        for r, i, said in archive_rows(zipfile.ZipFile(zp), {"GEO_ID", "PROP_ID"}):
            pieces = records.get(source_apn(said)) or []
            if want.isdisjoint(a for _, a in pieces):
                continue
            try:
                shape = r.shape(i)
                rg = rings_from(shape)
            except Exception:
                # One unreadable shape used to cost a whole county; the
                # attribute row is still good and the centroid still stands.
                continue
            if not rg:
                continue
            apn = record_of(shape, pieces, data)
            if apn not in want:
                continue
            bucket = by_apn.setdefault(apn, [])
            marks = seen.setdefault(apn, set())
            for ring in rg:
                h = hash(tuple(map(tuple, ring)))
                if h not in marks:
                    marks.add(h)
                    bucket.append(ring)
        cadio.stamp(path, {apn: {"rings": rg} for apn, rg in by_apn.items()}, stamp)
        return (len(want), len(by_apn))
    finally:
        # The zip is the bulk of the disk cost and is re-downloadable; the
        # rings are not, and are already merged by here.
        try:
            os.unlink(zp)
        except OSError:
            pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--play-counties", action="store_true",
                    help="every county the energy enrichment has completed")
    ap.add_argument("--all-parcels", action="store_true",
                    help="rings for every parcel, not only those a well can reach")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    if args.play_counties:
        with open(os.path.join(ROOT, "cad_local", ".energy_enrich.json")) as fh:
            counties = sorted(json.load(fh))
    elif args.county:
        counties = [args.county]
    else:
        sys.exit("--county <name> or --play-counties")

    print("resolving StratMap catalogue...", flush=True)
    cat = {county_of(r): r for r in catalogue()}
    missing = [c for c in counties if c not in cat]
    if missing:
        print(f"  no StratMap resource for: {', '.join(missing)}")
    counties = [c for c in counties if c in cat][:args.limit or None]
    print(f"{len(counties)} counties in scope\n", flush=True)

    t0, tw, tr = time.time(), 0, 0
    for i, c in enumerate(counties, 1):
        try:
            want, wrote = pull(c, cat[c], args.all_parcels)
        except cadio.Clobbered as e:
            print(f"  {c}: {e}")
            continue
        except Exception as e:
            print(f"  {c}: {type(e).__name__} {e}")
            continue
        tw += want
        tr += wrote
        if want:
            print(f"[{i:>3}/{len(counties)}] {c:<16}{wrote:>8,} of {want:,} "
                  f"boundaries  ({time.time()-t0:.0f}s)", flush=True)
    print(f"\n{tr:,} boundaries written of {tw:,} wanted "
          f"in {(time.time()-t0)/60:.0f} min")


if __name__ == "__main__":
    main()
