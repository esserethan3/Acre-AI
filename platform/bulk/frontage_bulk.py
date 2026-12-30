#!/usr/bin/env python3
"""
frontage_bulk — how much of the parcel BOUNDARY abuts a mapped public road?

    python3 platform/bulk/frontage_bulk.py --county Williamson

This is the measurement that finally lets NO_LEGAL_ACCESS run. Until now the
gate has been starved on every parcel in the product, because the bulk rows
carried a centroid and nothing else and frontage needs a boundary. geom_bulk
supplies the boundary; this walks it.

WHAT IT MEASURES: the length of the parcel's exterior ring lying within
FRONTAGE_M of a TxDOT Roadway Inventory centreline. That layer carries county
roads and local streets, not just the state system, so an ordinary rural tract
on a CR is visible to it.

WHY THE THRESHOLD IS NOT ZERO. A boundary does not sit ON the centreline — it
sits at the right-of-way edge, roughly half a ROW away. A Texas county road ROW
is commonly 60 ft, so about 9 m of offset, and a state highway far more. The
threshold has to swallow that offset without reaching across a whole
neighbouring lot, and the answer is sensitive to it, so --sweep reports the
frontage distribution at several thresholds rather than letting one hardcoded
number pass unexamined.

WHY THE ROADS ARE RE-PULLED. The proximity cache is simplified to ~22 m, which
is fine against a 400 m "is it landlocked-ish" threshold and worthless here: it
is more than twice the right-of-way offset being measured. Frontage pulls its
own copy at ~2.2 m, matching the parcel rings, into a separate cache so the
proximity numbers are untouched.

ASYMMETRIC, AND MEASURED THAT WAY. The first cut of this wrote a zero as a
finding — "the first parcels this pipeline can call landlocked". The data says
otherwise. Sweeping the threshold moves the zero-frontage share from 62% (at
6 m) to 31% (at 40 m), and a third of a county's leads being landlocked is not
credible. Measuring the gap from each zero-frontage boundary to the nearest
centreline explains it: 20% sit within 20 m — real frontage a 12 m threshold
misses on a wide right-of-way — and the rest run from 40 m out past 640 m, a
smooth spread with no cliff where a right-of-way would put one. That is the
signature of a road LAYER that does not carry every street these parcels front
on, not of landlocked parcels.

MEASURED ON CHORDS (2026-11-10). Those shares were measured on roads that
access_bulk.pull_roads returned as straight chords past each box's first
2,000 segments: from 2026-08-27 to 2026-11-10 its page counter stood in for
the tolerance, so pages two on asked for 2000, 4000 ... degrees. On the held
counties the fix moves the zero share at 12 m from 63.7% to 59.2% in Burnet
and from 40.6% to 31.9% in Travis, and leaves boxes of one page (Real,
Gillespie) within a point. Re-run --sweep before leaning on the numbers above.

So a measured frontage is evidence and a measured zero is a data gap:

  frontage > 0  -> real, corroborated physical access. The gate runs and
                   passes on the engine's own terms (road_frontage_ft > 0).
  frontage == 0 -> NOTHING is written and NO_LEGAL_ACCESS stays UNKNOWN,
                   because this cannot tell a landlocked tract from one
                   fronting a street TxDOT does not inventory.

That is the same shape as PUBLIC_OWNER, where a name that matches gates the
parcel out and a name we do not have does not, because absence is a data gap.
And it is still not proof of LEGAL access — a recorded easement, a driveway
permit on a controlled-access highway, and a road that is actually private are
all outside what any geometry can answer — so the popup keeps saying so.
"""

from __future__ import annotations
import argparse, json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402

from landingest import outline_pieces                              # noqa: E402
from access_bulk import cached_roads, county_bbox, _seg_dist_m, OFFSET_FRONTAGE  # noqa: E402

CELL = 0.005                 # ~550 m index cell; frontage searches are local
FRONTAGE_M = 12.0            # default half-ROW allowance; see --sweep
STEP_M = 5.0                 # boundary sampling step
M_PER_FT = 0.3048


class FineRoadIndex:
    """Grid of road segments with a BOUNDED nearest query.

    access_bulk's index widens its search ring until it finds something, which
    is right for "how far is the nearest road" and wrong here: frontage asks a
    yes/no question at a fixed radius, and a boundary point in open country
    would otherwise pay for a search out to 5 km to be told what it already
    knows.
    """

    def __init__(self, paths: list, cell: float = CELL):
        self.cell = cell
        self.grid: dict = {}
        for path in paths:
            for a, b in zip(path, path[1:]):
                lo_x, hi_x = sorted((a[0], b[0]))
                lo_y, hi_y = sorted((a[1], b[1]))
                for i in range(int(lo_x / cell), int(hi_x / cell) + 1):
                    for j in range(int(lo_y / cell), int(hi_y / cell) + 1):
                        self.grid.setdefault((i, j), []).append((a, b))

    def near(self, lon: float, lat: float, d_m: float) -> bool:
        """Is any road centreline within d_m of this point?"""
        dx = d_m / (111320.0 * max(math.cos(math.radians(lat)), 0.1))
        dy = d_m / 110540.0
        for i in range(int((lon - dx) / self.cell), int((lon + dx) / self.cell) + 1):
            for j in range(int((lat - dy) / self.cell), int((lat + dy) / self.cell) + 1):
                for a, b in self.grid.get((i, j), ()):
                    if _seg_dist_m(lon, lat, a[0], a[1], b[0], b[1]) <= d_m:
                        return True
        return False


def _len_m(ax, ay, bx, by) -> float:
    kx = 111320.0 * math.cos(math.radians((ay + by) / 2))
    return math.hypot((bx - ax) * kx, (by - ay) * 110540.0)


def frontage_m(rec: dict, idx: FineRoadIndex, d_m: float = FRONTAGE_M,
               step: float = STEP_M) -> float:
    """Metres of exterior boundary running within d_m of a road centreline.

    Only the exterior ring, of every piece the tract is drawn in: a hole is an
    interior courtyard or an excluded inholding, and its edge is not frontage on
    anything. Pure; unit-tested.
    """
    total = 0.0
    for a, b in (side for piece in outline_pieces(rec) for side in zip(piece[0], piece[0][1:])):
        seg = _len_m(a[0], a[1], b[0], b[1])
        if seg <= 0:
            continue
        n = max(1, int(seg / step))
        piece = seg / n
        for k in range(n):
            t = (k + 0.5) / n
            if idx.near(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, d_m):
                total += piece
    return round(total, 1)


def load_roads(county: str, cad_dir: str, data: dict) -> list:
    print("fine road geometry (~2 m tolerance), cached apart from the proximity roads, which are 10x coarser")
    return cached_roads(os.path.join(cad_dir, f".roadsfine_{county}.json"), county_bbox(data), OFFSET_FRONTAGE)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--sweep", action="store_true",
                    help="report the answer at several thresholds instead of writing")
    ap.add_argument("--threshold", type=float, default=FRONTAGE_M)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    cad_path = os.path.join(args.cad_dir, f"{args.county}.json")
    data, _stamp = cadio.read(cad_path)
    scr = os.path.join(args.cad_dir, f"{args.county}.value_screen.json")
    if not os.path.exists(scr):
        raise SystemExit(f"needs {os.path.basename(scr)}")
    with open(scr) as fh:
        apns = [t["apn"] for t in json.load(fh).get("targets", [])]

    idx = FineRoadIndex(load_roads(args.county, args.cad_dir, data))
    have = [a for a in apns if (data.get(a) or {}).get("rings")]
    print(f"{args.county}: {len(have):,} of {len(apns):,} leads carry a boundary")

    if args.sweep:
        # The threshold is a right-of-way allowance, not a fact. If the answer
        # swings wildly across plausible values, the number is not usable and
        # this says so instead of picking one and moving on.
        print("\n  threshold   median ft   zero-frontage   under 50 ft")
        for d in (6.0, 9.0, 12.0, 18.0, 25.0, 40.0):
            vals = sorted(frontage_m(data[a], idx, d) / M_PER_FT
                          for a in have)
            z = sum(1 for v in vals if v <= 0)
            u = sum(1 for v in vals if v < 50)
            print(f"  {d:>6.0f} m   {vals[len(vals)//2]:>9,.0f}   "
                  f"{z:>6,} ({z/len(vals):>4.0%})   {u:>6,} ({u/len(vals):>4.0%})")
        return

    vals, zero = [], 0
    for a in have:
        ft = round(frontage_m(data[a], idx, args.threshold) / M_PER_FT, 1)
        if ft > 0:
            data[a]["parcel.road_frontage_ft"] = ft
            vals.append(ft)
        else:
            # Absent, never 0.0. A stored zero is a claim — "this parcel has no
            # road frontage" — and that is exactly the claim this measurement
            # cannot support against an incomplete road layer.
            data[a].pop("parcel.road_frontage_ft", None)
            zero += 1
    vals.sort()
    n = len(have)
    print(f"\n{args.county} frontage at {args.threshold:.0f} m:")
    print(f"  measured on {len(vals):,} of {n:,} ({len(vals)/n:.0%}) — "
          f"median {vals[len(vals)//2]:,.0f} ft · max {vals[-1]:,.0f} ft")
    print(f"  no frontage found on {zero:,} ({zero/n:.0%}) — left ABSENT, not zero: "
          f"this cannot tell landlocked from a street TxDOT does not carry")
    cadio.write(cad_path, data, _stamp)
    print(f"wrote {cad_path}")


if __name__ == "__main__":
    main()
