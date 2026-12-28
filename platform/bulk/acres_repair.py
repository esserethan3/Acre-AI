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

WHAT ELSE IT PUTS RIGHT IN A COUNTY FILE MADE BEFORE 2026-12-28 (stratmap_convert
reads each of these rightly since, so a file made since is passed over):

  * eight counties whose GIS_AREA was square feet over square metres (fix_ft2);
    the corrections go by the RECORD, since a file can hold both kinds: rows of
    the first conversion, and beside them rows that deficit_repair added later;
  * an acreage larger than a parcel can be in its county (drop_impossible);
  * an owner's years that are the age of the State's file (drop_tenure).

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
ONE_FIGURE = 20                 # this many parcels with one and the same tenure are no coincidence
LOT_AC = 0.5                    # a town lot is under this: 19 to 86 % of the accounts in each county of fix_ft2 ...
LOT_SHARE = 0.10                # ... and 0.2 to 6 % of them where every figure stands 10.76 times too high


def factor(lat: float) -> float:
    """cos²(latitude) — the inverse of Web Mercator's area scale factor."""
    return math.cos(math.radians(lat)) ** 2


def right_already(rec: dict) -> bool:
    """Whether a record's acres were right when it was written: the converter has corrected the plane and the unit
    itself since 2026-08-28, and written the hash of the drawing since 2026-09-12; the large tracts' acres are
    measured."""
    return bool(rec.get("_geom_id") or rec.get("parcel.gross_acres_method"))


def undivided(data: dict) -> list[dict]:
    """The records of a county file of STRATMAP_ACRE_FIX that hold square feet over square metres. None where a tenth of
    the accounts are lots of under half an acre: those are acres, and such a file was made between the day the converter
    began to divide and the day it began to leave a trace of itself. Divided once more they would be ten times too
    small."""
    left = [r for r in data.values() if isinstance(r, dict) and not right_already(r)
            and isinstance(r.get("parcel.gross_acres"), (int, float)) and r["parcel.gross_acres"] > 0]
    return left if sum(r["parcel.gross_acres"] < LOT_AC for r in left) <= LOT_SHARE * len(left) else []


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
        if not isinstance(r, dict) or right_already(r):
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
        if not isinstance(r, dict) or right_already(r):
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

    Driven by landingest.STRATMAP_ACRE_FIX. Every entry there was measured
    against its own shapefile by `acreage_audit.py --probe`; none was inferred
    from a county-level ratio, because duplication inflates a county sum the same
    way a unit error does. The converter measures the outlines now and marks the
    file of such a county, so that a new file is not divided; of a file without
    the mark only the records are that hold the wrong unit (undivided), and a
    file that has none is left as it is.
    """
    data, stamp = cadio.read(path)
    wrong = [] if data.get(FT2_MARK) else undivided(data)
    for r in wrong:
        r["parcel.gross_acres"] = round(r["parcel.gross_acres"] / k, 3)
    if wrong:
        data[FT2_MARK] = True
        cadio.write(path, data, stamp)
    return len(wrong)


def drop_tenure(path: str, apply: bool) -> int:
    """Take out an `ownership.tenure_years` that is one figure for the whole county.

    The State's DATE_ACQ was read as the day the owner took title, wherever a file
    held it as digits (the 2026 files hold a date). Its schema says "the date TxGIO
    acquired this data": one day for every row of a county. So every parcel of such
    a county was "held 1.6 years" and lost twelve points of its acquisition score
    as one unlikely to trade again. A file that was added to on a later day holds
    two or three such figures ("held 1.5 years" on most). A file with real deed
    dates has a spread of them (activity_bulk.TENURE_DISTINCT) and is left as it is."""
    from activity_bulk import TENURE_DISTINCT
    lite, stamp = cadio.read_lite(path, ("ownership.tenure_years",))
    told = [r["ownership.tenure_years"] for r in lite.values()
            if isinstance(r, dict) and r.get("ownership.tenure_years") is not None]
    if len(told) < ONE_FIGURE or len(set(told)) >= TENURE_DISTINCT:
        return 0
    if apply:
        cadio.stamp(path, {}, stamp, drop=("ownership.tenure_years",))
    return len(told)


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
              f"({(1-ta/tb)*100 if tb else 0:.1f}% removed across {len(todo)} counties)")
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
            head = cadio.load(q)               # plain, or gzipped at rest: a finished county is
        except (OSError, ValueError):
            continue
        if not head.get(FT2_MARK) and (wrong := undivided(head)):
            ft2.append((c, k, len(wrong)))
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

    # Third pass: the State's own date taken for every owner's deed.
    told, aged = 0, []
    for p in paths:
        try:
            n = drop_tenure(p, args.apply)
        except (cadio.Clobbered, OSError, ValueError) as e:
            print(f"  {os.path.basename(p)[:-5]}: {e}")
            continue
        if n:
            told += n
            aged.append(os.path.basename(p)[:-5])
    if aged:
        print(f"\nowners' years that are the age of the State's file: {told:,} parcels in {len(aged)} county(ies)"
              + (", taken out" if args.apply else ""))

    # Fourth pass: values no projection can explain.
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
