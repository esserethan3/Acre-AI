#!/usr/bin/env python3
"""
acres_repair — remove the Web Mercator area inflation from loaded counties.

    python3 platform/bulk/acres_repair.py --dry-run
    python3 platform/bulk/acres_repair.py --apply

WHAT IS WRONG. StratMap's GIS_AREA is a PLANAR area, and 51 of 254 counties
publish in Web Mercator, whose area scale factor is exactly 1/cos²(latitude).
The converter took the field at face value, so those counties' acreage is
overstated by 30% at the Rio Grande and 53% in the Panhandle. It feeds lot
yield, every $/acre the value screen ranks on, and anything that scales a
search radius by parcel size.

WHY NO DOWNLOAD. parcel.gross_acres still holds exactly what GIS_AREA said, and
every parcel carries its own latitude, so the correction is local arithmetic:
multiply by cos²(lat). Re-converting from source would work and would also
destroy the plays, wells, overlays, boundaries and flood shares layered on since.

WHY cos² RATHER THAN LEGAL_AREA, measured on 4,622 Karnes parcels against true
ground area computed from their own reprojected boundaries:

    GIS_AREA as published        median 1.3047x truth,  0.9% within 10%
    GIS_AREA * cos²(latitude)    median 1.0001x truth, 92.2% within  2%
    LEGAL_AREA parsed            median 0.9958x truth, 92.2% within  2%

LEGAL_AREA is nearly as good and is a DIFFERENT measurement — the district's
stated acreage rather than the geometry's. Correcting GIS_AREA removes a known
error from one source instead of mixing two.

WHICH COUNTIES, decided by a marker rather than a ratio. The reprojection pass
stamps `_reprojected` on the counties it converted, and that is exactly the
affected set: 51, matching the original count. A ratio cannot do this job —
Motley claims 15x its own area and is NOT reprojected, because its inflation is
the separate overlapping-records defect.

APPLIED ONCE. `_mercator_area_corrected` is stamped on write and refuses a
second pass; a correction applied twice is worse than one never applied,
because nothing downstream would ever look wrong enough to notice.
"""

from __future__ import annotations
import argparse, glob, json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402

MARK = "_mercator_area_corrected"
SRC_MARK = "_reprojected"


def factor(lat: float) -> float:
    """cos²(latitude) — the inverse of Web Mercator's area scale factor."""
    return math.cos(math.radians(lat)) ** 2


def plan(path: str) -> dict | None:
    """What this county needs, without writing anything."""
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    name = os.path.basename(path)[:-5]
    if not d.get(SRC_MARK):
        return None
    if d.get(MARK):
        return {"county": name, "already": True, "n": 0, "before": 0.0, "after": 0.0}
    n, before, after, skipped = 0, 0.0, 0.0, 0
    for r in d.values():
        if not isinstance(r, dict):
            continue
        a, lat = r.get("parcel.gross_acres"), r.get("location.lat")
        if not isinstance(a, (int, float)) or not isinstance(lat, (int, float)):
            if isinstance(a, (int, float)):
                skipped += 1          # no latitude: cannot correct, left alone
            continue
        n += 1
        before += a
        after += a * factor(lat)
    return {"county": name, "already": False, "n": n, "before": before,
            "after": after, "skipped": skipped}


def apply_to(path: str) -> tuple[int, int]:
    data, stamp = cadio.read(path)
    if not data.get(SRC_MARK) or data.get(MARK):
        return (0, 0)
    n, skipped = 0, 0
    for r in data.values():
        if not isinstance(r, dict):
            continue
        a, lat = r.get("parcel.gross_acres"), r.get("location.lat")
        if not isinstance(a, (int, float)):
            continue
        if not isinstance(lat, (int, float)):
            skipped += 1              # left as published, and counted
            continue
        r["parcel.gross_acres"] = round(a * factor(lat), 3)
        n += 1
    data[MARK] = True
    cadio.write(path, data, stamp)
    return (n, skipped)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write the correction")
    ap.add_argument("--dry-run", action="store_true", help="report only (default)")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    paths = [p for p in sorted(glob.glob(os.path.join(args.cad_dir, "*.json")))
             if os.path.basename(p).count(".") == 1]
    rows = [x for x in (plan(p) for p in paths) if x]
    todo = [x for x in rows if not x["already"]]
    done = [x for x in rows if x["already"]]
    print(f"{len(rows)} reprojected counties; {len(done)} already corrected, "
          f"{len(todo)} to do\n")
    if todo:
        print(f"{'county':<16}{'parcels':>10}{'acres now':>15}{'corrected':>15}{'ratio':>8}")
        for x in sorted(todo, key=lambda x: -x["before"])[:14]:
            r = x["after"] / x["before"] if x["before"] else 0
            print(f"{x['county']:<16}{x['n']:>10,}{x['before']:>15,.0f}"
                  f"{x['after']:>15,.0f}{r:>8.4f}")
        if len(todo) > 14:
            print(f"  ... and {len(todo)-14} more")
        tb = sum(x["before"] for x in todo)
        ta = sum(x["after"] for x in todo)
        sk = sum(x["skipped"] for x in todo)
        print(f"\ntotal {tb:,.0f} -> {ta:,.0f} acres "
              f"({(1-ta/tb)*100:.1f}% removed across {len(todo)} counties)")
        if sk:
            print(f"{sk:,} parcel(s) carry acreage but no latitude and are left "
                  f"as published — the correction needs the parcel's own latitude")
    if not args.apply:
        print("\ndry run — pass --apply to write")
        return
    tn, ts, busy = 0, 0, []
    for p in paths:
        try:
            n, s = apply_to(p)
        except cadio.Clobbered:
            # Another bulk tool is mid-write on this county. Refusing is the
            # point — the marker means a skipped county is simply repaired on
            # the next run, where a clobber would be silent and permanent.
            busy.append(os.path.basename(p)[:-5])
            continue
        tn += n
        ts += s
    print(f"\ncorrected {tn:,} parcels; {ts:,} left as published (no latitude)")
    if busy:
        print(f"{len(busy)} county(ies) were being written by another tool and "
              f"were skipped: {', '.join(busy)}\nre-run when they are free — the "
              f"marker makes this safe to repeat")


if __name__ == "__main__":
    main()
