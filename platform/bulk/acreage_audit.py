#!/usr/bin/env python3
"""
acreage_audit — does a county's parcel acreage add up to a county?

    python3 platform/bulk/acreage_audit.py

WHY THIS EXISTS. StratMap's Travis area field was wrong by a constant — 10.7639,
which is square feet per acre over square METRES per acre — across all 380,870
parcels. It survived a long time because the value screen compares a parcel to
its own county's median, computed the same wrong way, so the discount ratio was
almost unaffected. It only surfaced when independent geometry was pulled.

That was one county checked out of fourteen. This is the check that scales.

THE TEST. Parcels tile a county. So the sum of a county's parcel acreage should
be roughly the county's own area — and the county's area is bounded above by the
area of the box its parcels sit in. A county whose parcels claim SEVERAL TIMES
their own bounding box is not a county with big parcels; it is a county whose
acreage field is in the wrong unit.

The bounding box overstates a real county's area (counties are not rectangles),
so a healthy ratio sits below 1. The Travis defect puts it near 8. There is a
wide, empty gap between those, which is what makes this usable as an alarm
rather than a judgement call.

It cannot prove a county is RIGHT — a subtler error, or one that scales
everything by 1.4, will pass.

AND IT DOES NOT DIAGNOSE. It says a county claims more land than it physically
holds; it does not say why, and the first run proved that matters. Four of the
first 87 counties tripped it and NONE was the Travis units bug: Motley claims a
1,228-acre median parcel against a county average near 144 with 31% of its legal
descriptions repeated, and Hansford is bimodal (median 10.6 ac, p90 6,817). A
uniform 10.76x scaling inflates every parcel equally and leaves the median in
proportion — these do not. The likelier cause in that group, all of them
Panhandle and West Texas oil counties, is overlapping records: one tract carried
once for the surface and again for each mineral or royalty interest, every copy
holding the full acreage.

So this is an ALARM, not a verdict. A flagged county needs its own acreage
checked against the district's own records before anything is concluded, which
is the line the report prints.
"""

from __future__ import annotations
import argparse, glob, json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SQM_PER_ACRE = 4046.8564224
FT2_PER_M2 = 43560.0 / SQM_PER_ACRE        # 10.7639 — the Travis constant
SUSPECT = 2.0                              # ratio above this wants explaining


def bbox_acres(lats: list[float], lons: list[float]) -> float:
    if len(lats) < 2:
        return 0.0
    mlat = (min(lats) + max(lats)) / 2
    h = (max(lats) - min(lats)) * 110540.0
    w = (max(lons) - min(lons)) * 111320.0 * math.cos(math.radians(mlat))
    return (h * w) / SQM_PER_ACRE


def audit_county(path: str) -> dict | None:
    try:
        with open(path) as fh:
            d = json.load(fh)
    except Exception:
        return None
    acres, lats, lons = 0.0, [], []
    n = 0
    for r in d.values():
        if not isinstance(r, dict):
            continue
        a = r.get("parcel.gross_acres")
        if a:
            acres += a
            n += 1
        if r.get("location.lat") is not None:
            lats.append(r["location.lat"])
            lons.append(r["location.lon"])
    box = bbox_acres(lats, lons)
    if not box or not n:
        return None
    return {"county": os.path.basename(path)[:-5], "parcels": n,
            "sum_acres": acres, "box_acres": box, "ratio": acres / box,
            "corrected": os.path.basename(path)[:-5] and bool(d.get("_area_unit_corrected"))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--fail-on-suspect", action="store_true",
                    help="exit non-zero if any county looks unit-broken")
    args = ap.parse_args()

    rows = []
    for p in sorted(glob.glob(os.path.join(args.cad_dir, "*.json"))):
        if os.path.basename(p).count(".") != 1:
            continue                       # derived files, not county pulls
        r = audit_county(p)
        if r:
            rows.append(r)

    rows.sort(key=lambda r: -r["ratio"])
    bad = [r for r in rows if r["ratio"] > SUSPECT]
    print(f"{len(rows)} counties audited\n")
    print(f"{'county':<16}{'parcels':>10}{'sum acres':>14}{'bbox acres':>14}{'ratio':>8}")
    for r in rows[:12]:
        flag = "  <== SUSPECT" if r["ratio"] > SUSPECT else ""
        print(f"{r['county']:<16}{r['parcels']:>10,}{r['sum_acres']:>14,.0f}"
              f"{r['box_acres']:>14,.0f}{r['ratio']:>8.2f}{flag}")
    med = sorted(r["ratio"] for r in rows)[len(rows) // 2]
    print(f"\nmedian ratio across all counties: {med:.2f}")
    print(f"the unit bug would show as ~{FT2_PER_M2:.2f}x a healthy county")
    if bad:
        print(f"\n{len(bad)} SUSPECT: " + ", ".join(
            f"{r['county']} ({r['ratio']:.1f}x)" for r in bad))
        print("check one against the county's own CAD acreage before trusting it")
    else:
        print("\nno county claims more acreage than it could physically hold")
    if bad and args.fail_on_suspect:
        sys.exit(1)


if __name__ == "__main__":
    main()
