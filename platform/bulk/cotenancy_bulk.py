#!/usr/bin/env python3
"""
cotenancy_bulk — how many separate accounts share one tract.

    python3 platform/bulk/cotenancy_bulk.py --county Motley

FOUND BY AN IMPOSSIBLE CLAIM, like everything else on this project. Motley's
parcels claim 15.4x the county's own area, and after the projection and
broken-polygon defects were removed it still did. The cause: many accounts
carrying the identical acreage at the identical centroid under different owner
names. Crane has 163 of them on one section — 864.062733 acres each, 64
owners — and one of their legal descriptions reads "1/2 INT IN U".

WHAT IT IS. One tract, several owners holding UNDIVIDED interests, each with
its own appraisal account carrying the tract's whole acreage. It is common
across rural Texas — inherited land split among heirs without partition — and
it is dense in oil counties.

WHAT IT IS NOT, and this is the line that matters: it is NOT proof of mineral
severance. Fractional MINERAL interests and undivided SURFACE co-tenancy
produce exactly the same pattern in this data, and StratMap publishes no
account-type field to tell them apart. Reeves CAD's own service was measured at
23,501 records with zero mineral accounts in it, so the safe reading is
"multiple owners on one tract" and nothing further.

WHY IT IS WORTH HAVING ANYWAY. A tract split among a dozen accounts is the
"forgotten property" a consolidating buyer is hunting — interests scattered
across heirs, each too small to be worth anyone's attention individually, and
no single owner positioned to say no. It is a target list whichever estate the
fractions are in.

AND IT CORRECTS AN ARITHMETIC ERROR. Each account carries the WHOLE tract's
acreage, so a 14-account tract counts its acres 14 times in any county sum, and
a $/acre computed from one account's value over the tract's full acreage is
wrong by the size of that account's share. Nothing here can recover the share —
the fraction is in the deed — so the count is published and the caller is told
what it means rather than a number being invented.

ABSENCE IS COUNTY PRACTICE, NOT ABSENCE OF FRAGMENTATION. Andrews and Angelina
return zero shared tracts, and they are not counties where nobody shares land —
they are counties whose appraisal district does not open a separate account per
undivided interest. So a parcel with no cotenant field makes NO claim about its
ownership, exactly as a parcel with no well data makes none about wells, and the
score adds credit only where the accounts are actually there.

LOCAL ONLY. No network: this is a group-by over data already on disk.
"""

from __future__ import annotations
import argparse, collections, glob, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402

ACRE_DP = 6             # a computed GIS area, repeated EXACTLY
COORD_DP = 5            # ~1 m: the same polygon yields the same centroid


def group_key(rec: dict) -> tuple | None:
    """The tract a record belongs to, or None if it cannot be placed.

    ACREAGE AND POSITION, not the legal description. The first cut keyed on
    legal text plus acreage and was wrong in both directions.

    Too strict: Crane carries 163 accounts under 64 owners on one section, all
    at the identical centroid and the identical 864.062733 acres, under 101
    different renderings of the same legal — "AB 973 BLK B-27 SEC 2 PSL TOM
    BRINGHURST" against "SEC 2 BLK B-27 PSL ABST 973 1/2 INT IN U", which
    literally says half interest. 719 of Crane's records carry no legal at all.

    Too loose, had acreage been used alone: Frio has 405 parcels at exactly
    0.161 acres under 296 owners, scattered over 27 km. Those are identical
    subdivision lots sharing an acreage because they are the same SIZE, not the
    same land.

    Position settles it. A tract entered N times is one polygon, so every record
    carries the same centroid: 0.00 km of spread against a tract 1.87 km wide is
    one piece of land, and 27.2 km against one 0.03 km wide is not.
    """
    ac = rec.get("parcel.gross_acres")
    lat, lon = rec.get("location.lat"), rec.get("location.lon")
    if not isinstance(ac, (int, float)) or ac <= 0 or lat is None or lon is None:
        return None
    return (round(ac, ACRE_DP), round(lat, COORD_DP), round(lon, COORD_DP))


def analyse(data: dict) -> dict:
    groups: dict[tuple, list] = collections.defaultdict(list)  # keyed by tract
    for rec in data.values():
        if isinstance(rec, dict):
            k = group_key(rec)
            if k:
                groups[k].append(rec)
    return {k: v for k, v in groups.items() if len(v) > 1}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    if args.all:
        counties = sorted(os.path.basename(p)[:-5]
                          for p in glob.glob(os.path.join(args.cad_dir, "*.json"))
                          if os.path.basename(p).count(".") == 1)
    elif args.county:
        counties = [args.county]
    else:
        sys.exit("--county <name> or --all")

    t_acc = t_grp = t_ex = 0
    silent: list[str] = []
    for c in counties:
        path = os.path.join(args.cad_dir, f"{c}.json")
        if not os.path.exists(path):
            continue
        try:
            data, stamp = cadio.read(path)
        except (OSError, json.JSONDecodeError):
            print(f"  {c}: unreadable")
            continue
        groups = analyse(data)
        # Clear first: a tract that stopped being shared must stop saying so.
        for rec in data.values():
            if isinstance(rec, dict):
                rec.pop("parcel.cotenant_accounts", None)
                rec.pop("parcel.cotenant_owners", None)
        excess = 0.0
        for (ac, _la, _lo), recs in groups.items():
            owners = {(r.get("_owner") or "").strip().upper() for r in recs}
            owners.discard("")
            excess += ac * (len(recs) - 1)
            for r in recs:
                r["parcel.cotenant_accounts"] = len(recs)
                r["parcel.cotenant_owners"] = len(owners)
        try:
            cadio.write(path, data, stamp)
        except cadio.Clobbered as e:
            print(f"  {c}: {e}")
            continue
        acc = sum(len(v) for v in groups.values())
        t_acc += acc
        t_grp += len(groups)
        t_ex += excess
        if not groups:
            silent.append(c)
        else:
            biggest = max(groups.items(), key=lambda kv: len(kv[1]))
            n_own = len({(r.get("_owner") or "").strip().upper()
                         for r in biggest[1]} - {""})
            print(f"{c:<16}{len(groups):>6,} shared tract(s), {acc:>7,} account(s), "
                  f"{excess:>12,.0f} acres counted more than once   "
                  f"(largest: {len(biggest[1])} accounts / {n_own} owners)")
    if len(counties) > 1:
        print(f"\n{t_grp:,} shared tracts, {t_acc:,} accounts, "
              f"{t_ex:,.0f} acres counted more than once")
        if silent:
            print(f"\n{len(silent)} county(ies) returned NONE. That is their "
                  f"appraisal district's practice —\nnot evidence that nobody "
                  f"there shares a tract — so parcels in them make no\nclaim "
                  f"about ownership either way:")
            print("  " + ", ".join(silent[:24])
                  + (f" +{len(silent)-24} more" if len(silent) > 24 else ""))
    print("\nMultiple owners on one tract. NOT proof of mineral severance — "
          "fractional mineral\ninterests and undivided surface co-tenancy look "
          "identical here, and StratMap\npublishes no account-type field to "
          "separate them.")


if __name__ == "__main__":
    main()
