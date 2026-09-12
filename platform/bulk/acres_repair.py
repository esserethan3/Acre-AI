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
IMPOSSIBLE_MARK = "_impossible_acres_dropped"
FT2_MARK = "_area_unit_corrected"


def factor(lat: float) -> float:
    """cos²(latitude) — the inverse of Web Mercator's area scale factor."""
    return math.cos(math.radians(lat)) ** 2


def plan(path: str) -> dict | None:
    """What this county needs, without writing anything."""
    try:
        d = cadio.load(path)                   # plain or gzipped at rest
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


def fix_ft2(path: str, k: float) -> int:
    """Divide out the square-feet defect for a county that was measured to have it.

    Driven by landingest.STRATMAP_ACRE_FIX, which is the same table the
    converter reads, so a re-convert and a repair cannot disagree about who is
    affected. Every entry there was measured against its own shapefile by
    `acreage_audit.py --probe`; none was inferred from a county-level ratio,
    because duplication inflates a county sum the same way a unit error does.
    """
    data, stamp = cadio.read(path)
    if data.get(FT2_MARK):
        return 0
    n = 0
    for r in data.values():
        if not isinstance(r, dict):
            continue
        a = r.get("parcel.gross_acres")
        if isinstance(a, (int, float)) and a > 0:
            r["parcel.gross_acres"] = round(a / k, 3)
            n += 1
    data[FT2_MARK] = True
    cadio.write(path, data, stamp)
    return n


def drop_impossible(path: str, area: float) -> int:
    """Null any acreage that is an implausible share of the whole county.

    A parcel cannot be bigger than the county containing it, so a value that
    says otherwise is not a big parcel — it is a broken polygon in the source.
    Wheeler carries one claiming 1,438,475 acres whose own legal description
    reads "9.22AC OF SW/4 SE/4"; Hall carries one at 6.9 million inside a county
    of 578,000.

    THE THRESHOLD WAS 100% OF THE COUNTY, AND THAT IS WHY SIX SURVIVED IT.
    "Bigger than the whole county" is the one bound that needs no evidence, so
    it was the one chosen — and a parcel at 85% of its county is not bigger than
    its county. Dawson apn 6877 (491,500 ac against 579,321), Lynn 11411
    (483,438 against 574,258), Frio 6072, Nolan 20968 and 28422, and Kent 4895
    all passed this test, and Lynn and Nolan carry this function's own
    `_impossible_acres_dropped` marker saying it had run and found nothing.

    What was missing was the other half of the measurement: what share a REAL
    Texas parcel can be. It is 13.8% — a King Ranch tract in Kenedy County at
    172,331 acres, whose own legal states "ACRES 173277.3" and agrees to half a
    percent. With that measured, a quarter of the county is a defensible bound
    rather than an arbitrary one, and the constant is imported from build_index
    so the source repair and the index refusal cannot be set to different
    numbers.

    NULLED RATHER THAN GUESSED. The legal description often states the real
    figure, but parsing acreage out of free-text metes and bounds to replace a
    number we know is wrong would be trading a loud error for a quiet one.
    Absent acreage is a case every consumer already handles; an impossible one
    is silently consumed by yield, $/acre and every radius that scales with
    parcel size, and a single record distorts a county's whole distribution.
    """
    from build_index import IMPLAUSIBLE_COUNTY_SHARE          # one constant, not two
    cap = area * IMPLAUSIBLE_COUNTY_SHARE
    data, stamp = cadio.read(path)
    n = 0
    for r in data.values():
        if not isinstance(r, dict):
            continue
        a = r.get("parcel.gross_acres")
        if isinstance(a, (int, float)) and a > cap:
            r["parcel.gross_acres"] = None
            r["_acres_impossible"] = round(a, 1)     # keep what it claimed
            n += 1
    # The marker records that the pass has RUN; it no longer short-circuits it.
    # It used to, and that is how Lynn and Nolan came to carry a marker saying
    # "checked, nothing impossible" over a parcel at 85% of the county: once the
    # threshold can be corrected, a county that passed the old one has to be
    # offered the new one. Re-running is safe by construction — a value already
    # nulled is no longer a number, so nothing is nulled twice or compounded.
    data[IMPOSSIBLE_MARK] = True
    if n:
        cadio.write(path, data, stamp)
    return n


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
    # Second pass: the square-feet defect, on the counties measured to have it.
    sys.path.insert(0, ROOT)
    from landingest import STRATMAP_ACRE_FIX                        # noqa: E402
    ft2 = []
    for c, k in sorted(STRATMAP_ACRE_FIX.items()):
        q = os.path.join(args.cad_dir, f"{c}.json")
        if not os.path.exists(q):
            continue
        try:
            with open(q, encoding="utf-8") as fh:
                head = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not head.get(FT2_MARK):
            ft2.append((c, k, sum(1 for v in head.values()
                                  if isinstance(v, dict)
                                  and isinstance(v.get("parcel.gross_acres"), (int, float)))))
    if ft2:
        print(f"\nsquare-feet defect: {len(ft2)} county(ies) not yet corrected")
        for c, k, n in ft2:
            print(f"  {c:<12}{n:>9,} parcels  /{k:.4f}")
    if ft2 and args.apply:
        tot = 0
        for c, k, _ in ft2:
            try:
                tot += fix_ft2(os.path.join(args.cad_dir, f"{c}.json"), k)
            except cadio.Clobbered as e:
                print(f"  {c}: {e}")
        print(f"  corrected {tot:,} parcels")

    # Third pass: values no projection can explain.
    ref = {}
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import acreage_audit                                        # noqa: E402
        ref = acreage_audit.county_acres()
    except Exception as e:
        print(f"\ncounty polygons unavailable ({e}) — impossible-acreage pass skipped")
    if ref and args.apply:
        dropped, counties = 0, 0
        for p in paths:
            name = os.path.basename(p)[:-5]
            if name not in ref:
                continue
            try:
                k = drop_impossible(p, ref[name][0])
            except cadio.Clobbered:
                continue
            if k:
                dropped += k
                counties += 1
                print(f"  {name}: {k} impossible acreage value(s) nulled")
        print(f"\n{dropped} parcel(s) across {counties} county(ies) claimed more "
              f"acreage than their own county; acreage nulled, the claim kept in "
              f"_acres_impossible")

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
