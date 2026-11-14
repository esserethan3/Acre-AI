#!/usr/bin/env python3
"""
TWDB drillers'-report evidence at BULK scale — one pull, then a local join.

    cd platform
    python3 bulk/twdb_wells_bulk.py --county Burnet

    parcel.area_supply_well_count  supply wells with a RECORDED DEPTH in the
                            surrounding area — see the quirk noted below
    parcel.area_well_median_depth_ft  the median of those depths, in feet
    parcel.existing_well    True when a driller's report falls inside the
                            parcel-sized box; only ever asserted positively, so
                            its absence is not evidence of no well

Why this exists. `TwdbWellConnector` answers one parcel per network call, which
is right for a shortlist and impossible for a county: 50,601 parcels at a
second or two each is fifteen to thirty hours, and it would hammer a public
agency's service to produce an answer that barely changes across neighbouring
parcels. The wells do not move. So pull every well in the county ONCE, index
them, and answer all 50,601 parcels locally.

This is the only thing that makes WATER vary parcel to parcel. score_water is
otherwise entirely countywide — district, drought stage, moratorium — so with
no well evidence it emits one number for every parcel in the county, and water
is 20% of the composite. Burnet's water sub-score is currently the constant 60.

The scoring logic below is replicated from the connector DELIBERATELY rather
than shared, and there is a test asserting the two agree parcel-for-parcel. A
fast path that quietly disagrees with the reference implementation is worse
than no fast path.

One quirk carried over on purpose: `area_supply_well_count` counts supply wells
that carry a RECORDED DEPTH, not all supply wells. A supply well with a null
depth is arguably still evidence of supply, so this probably understates. It is
replicated exactly here because bulk and deep must agree; changing it is a
modelling decision for the connector, and both would move together.
"""

from __future__ import annotations
import os, sys, json, math, time, argparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landingest import TwdbWellConnector, _http_get_json          # noqa: E402

URL = TwdbWellConnector.URL
SUPPLY_USES = TwdbWellConnector.SUPPLY_USES
AREA_DEG = TwdbWellConnector.AREA_DEG
PAGE = 1000


def county_bbox(cad_path: str, pad_deg: float = AREA_DEG * 1.5) -> tuple:
    """Bounding box of a county's parcels, padded so a parcel on the county line
    still sees the wells across it — well evidence does not stop at a boundary."""
    data = cadio.load(cad_path)                # plain or gzipped at rest
    xs, ys = [], []
    for r in data.values():
        if isinstance(r, dict) and r.get("location.lon") is not None:
            xs.append(r["location.lon"])
            ys.append(r["location.lat"])
    if not xs:
        raise SystemExit("no parcel centroids in that county file")
    return (min(xs) - pad_deg, min(ys) - pad_deg, max(xs) + pad_deg, max(ys) + pad_deg)


def expected_count(bbox: tuple) -> int | None:
    """What the service says is in the box. Paging is checked against this."""
    xmin, ymin, xmax, ymax = bbox
    d = _http_get_json(URL, {
        "geometry": f"{xmin},{ymin},{xmax},{ymax}",
        "geometryType": "esriGeometryEnvelope", "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "returnCountOnly": "true", "f": "json"}, retries=6)
    return (d or {}).get("count")


def pull_wells(bbox: tuple, verbose: bool = True) -> list[dict]:
    """Every reported well in the box, paged. Returns raw records.

    Paging is not optional — the service caps each response and truncates
    silently, so an unpaged query looks successful and returns a fraction.

    ORDERING is not optional either, and that one is easy to miss. `resultOffset`
    with no `orderByFields` lets the service return rows in whatever order it
    likes per request, so consecutive pages overlap and skip. The first run of
    this puller collected 11,000 records containing 278 DUPLICATES while missing
    6 of the service's stated 11,006 — duplicates inflate the nearby-well count
    and drag the median depth, absences understate it, and nothing errors.
    Sorting by ObjectId makes the window stable.

    Then verify: the total is compared against returnCountOnly, and records are
    de-duplicated regardless. A silent undercount here would quietly weaken the
    water sub-score for a whole county.
    """
    xmin, ymin, xmax, ymax = bbox
    want = expected_count(bbox)
    seen, out, offset = set(), [], 0
    while True:
        d = _http_get_json(URL, {
            "geometry": f"{xmin},{ymin},{xmax},{ymax}",
            "geometryType": "esriGeometryEnvelope", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "ObjectId,ProposedUse,BoreholeDepthFt,LocationError",
            "orderByFields": "ObjectId",          # <- stable paging window
            "returnGeometry": "true", "outSR": "4326", "f": "json",
            "resultOffset": offset, "resultRecordCount": PAGE}, retries=6)
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"TWDB service unreachable at offset {offset} — "
                             "aborting rather than writing partial evidence")
        for f in feats:
            oid = (f.get("attributes") or {}).get("ObjectId")
            k = oid if oid is not None else json.dumps(f, sort_keys=True)
            if k not in seen:
                seen.add(k)
                out.append(f)
        if verbose:
            print(f"  pulled {len(out):,} well reports", end="\r")
        if len(feats) < PAGE:
            break
        offset += PAGE
        time.sleep(0.3)
    # Reconcile ALWAYS, not only on mismatch. A conditional warning is a warning
    # you cannot tell apart from a warning that failed to fire — which is exactly
    # what happened here: the first version printed nothing and it took a
    # separate count query to discover 6 records had never been returned.
    if verbose:
        pct = (100.0 * len(out) / want) if want else 0.0
        note = "" if not want else "complete" if len(out) == want else \
               (f"{want - len(out):+,} vs the service's own count — ArcGIS offset "
                f"paging over a spatial query does not always return every row")
        print(f"  pulled {len(out):,} distinct well reports"
              + (f" of {want:,} reported ({pct:.2f}%) — {note}" if want else
                 " (service count unavailable — could not reconcile)"))
    return out


def supply_wells(feats: list[dict]) -> list[tuple]:
    """(lon, lat, depth_or_None) for SUPPLY wells with a usable coordinate.

    Most reported 'wells' are not water wells. Around Kingsland 123 of 282
    reports in a 1.4-mile box are monitoring, injection or environmental soil
    borings; counting them as supply evidence is badly wrong, and a cluster of
    monitor wells usually marks a contamination site rather than abundance.
    """
    out = []
    for f in feats:
        a = f.get("attributes") or {}
        if a.get("ProposedUse") not in SUPPLY_USES:
            continue
        if a.get("LocationError"):
            continue
        g = f.get("geometry") or {}
        if g.get("x") is None or g.get("y") is None:
            continue
        dep = a.get("BoreholeDepthFt")
        out.append((float(g["x"]), float(g["y"]), float(dep) if dep else None))
    return out


class WellIndex:
    """Grid-bucketed point index. Cell size is the query radius, so any parcel's
    neighbourhood is covered by the 3x3 cells around it."""

    def __init__(self, wells: list[tuple], cell: float = AREA_DEG):
        self.cell = cell
        self.grid: dict[tuple, list] = {}
        for x, y, d in wells:
            self.grid.setdefault((int(x / cell), int(y / cell)), []).append((x, y, d))

    def near(self, lon: float, lat: float, deg: float) -> list[tuple]:
        cx, cy = int(lon / self.cell), int(lat / self.cell)
        hits = []
        span = int(deg / self.cell) + 1
        for i in range(cx - span, cx + span + 1):
            for j in range(cy - span, cy + span + 1):
                for x, y, d in self.grid.get((i, j), ()):
                    if abs(x - lon) <= deg and abs(y - lat) <= deg:
                        hits.append((x, y, d))
        return hits

    def evidence(self, lon: float, lat: float, acres: float | None) -> dict:
        """The same three fields TwdbWellConnector.fetch would return."""
        acres = acres or 5.0
        side_mi = math.sqrt(max(acres, 0.25) * 43560.0) / 5280.0
        on_site_deg = (side_mi / 2.0) / 69.0

        depths, on_site = [], False
        for x, y, d in self.near(lon, lat, AREA_DEG):
            if d:
                depths.append(d)
            if abs(x - lon) <= on_site_deg and abs(y - lat) <= on_site_deg:
                on_site = True
        out = {"parcel.area_supply_well_count": len(depths)}
        if depths:
            depths.sort()
            out["parcel.area_well_median_depth_ft"] = depths[len(depths) // 2]
        if on_site:
            out["parcel.existing_well"] = True     # only ever asserted positively
        return out


WELL_FIELDS = ("parcel.area_supply_well_count", "parcel.area_well_median_depth_ft", "parcel.existing_well")


def main():
    ap = argparse.ArgumentParser(description="County-wide TWDB well evidence.")
    ap.add_argument("--county", required=True)
    ap.add_argument("--cad-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    ap.add_argument("--cache", help="wells JSON (skips the pull if it exists)")
    ap.add_argument("--dry-run", action="store_true",
                    help="report coverage, do not write the county file")
    args = ap.parse_args()

    cad = os.path.abspath(os.path.join(args.cad_dir, f"{args.county}.json"))
    # .twdb_wells_, not .wells_: rrc_wells_bulk already caches the RRC oil and
    # gas wells under .wells_<County>.json ({"orphans", "wells"}), and reading
    # that here crashed the statewide run on the first county that had one.
    cache = args.cache or os.path.join(os.path.dirname(cad), f".twdb_wells_{args.county}.json")

    if os.path.exists(cache):
        with open(cache) as fh:
            feats = json.load(fh)
        print(f"wells from cache: {len(feats):,} reports")
    else:
        bbox = county_bbox(cad)
        print(f"pulling wells over {bbox[0]:.3f},{bbox[1]:.3f} .. {bbox[2]:.3f},{bbox[3]:.3f}")
        feats = pull_wells(bbox)
        with open(cache, "w") as fh:
            json.dump(feats, fh)

    wells = supply_wells(feats)
    print(f"  {len(wells):,} SUPPLY wells with a usable coordinate "
          f"({100*len(wells)/max(len(feats),1):.0f}% of reports — the rest are monitor, "
          "injection, soil borings or flagged coordinates)")
    idx = WellIndex(wells)

    # Streamed: centroids and acreage are all the pass reads; a giant loaded
    # whole is eight gigabytes the box kills.
    data, _stamp = cadio.read_lite(cad, ("location.lon", "location.lat", "parcel.gross_acres") + WELL_FIELDS)
    filled = onsite = 0
    depths_seen = []
    for apn, rec in data.items():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        ev = idx.evidence(rec["location.lon"], rec["location.lat"],
                          rec.get("parcel.gross_acres"))
        rec.update(ev)
        if ev.get("parcel.area_supply_well_count"):
            filled += 1
        if ev.get("parcel.existing_well"):
            onsite += 1
        if ev.get("parcel.area_well_median_depth_ft"):
            depths_seen.append(ev["parcel.area_well_median_depth_ft"])

    n = sum(1 for r in data.values() if isinstance(r, dict))
    print(f"\n{args.county}: {n:,} parcels")
    print(f"  with nearby supply-well evidence : {filled:,} ({100*filled/max(n,1):.0f}%)")
    print(f"  with a well inside the footprint : {onsite:,} ({100*onsite/max(n,1):.0f}%)")
    if depths_seen:
        depths_seen.sort()
        print(f"  local median depth: p10 {depths_seen[len(depths_seen)//10]:.0f} ft · "
              f"median {depths_seen[len(depths_seen)//2]:.0f} ft · "
              f"p90 {depths_seen[9*len(depths_seen)//10]:.0f} ft")
    if args.dry_run:
        print("\ndry run — county file not written")
        return
    cadio.stamp(cad, data, _stamp, drop=WELL_FIELDS)
    print(f"\nwrote {cad}")


if __name__ == "__main__":
    main()
