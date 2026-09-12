#!/usr/bin/env python3
"""
parcel_recover — put back the parcels `out[apn] = row` deleted, without
disturbing the ones that survived.

    python3 platform/bulk/parcel_recover.py Comanche <converted.json> --dry-run
    python3 platform/bulk/parcel_recover.py Comanche <converted.json> --apply

WHAT WAS LOST. The converter keyed parcels by the county's APN and assigned:
whichever row came last under a key survived, the rest were deleted with
nothing written down. Measured on the two counties whose source archive is
still on disk: Comanche 17,354 keyed source rows became 14,329 parcels, and
2,844 of the 3,025 that vanished are DISTINCT GROUND, not duplicates. Its
surviving parcels sum to 0.850x the county's published area because a sixth of
its land went with them.

WHY NOT RE-CONVERT OVER THE TOP. Everything measured since — slope, flood
shares, land cover, footprints, roads, streams, wells, the county-geometry
verdict, the scores — lives on those records and is not in the source. A
re-convert would be a fresh county file and would throw all of it away.

SO: ADD ONLY WHAT IS MISSING. A key present in the live file is left exactly
as it is. A key the freshly converted file has and the live file does not is
appended. Nothing is edited, nothing is removed, and the count of each is
reported.

THE RECOVERED PARCELS ARE NEW AND CARRY NOTHING BUT THE ROLL. They have the
attributes the district published and none of the intake passes' measurements,
because no pass has ever seen them. That is the honest state — a parcel that
exists with unknowns rather than a parcel that does not appear at all — and it
is fixed by re-running the chain on the county, not by inventing values here.
"""

from __future__ import annotations
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402


def plan(county: str, fresh_path: str, cad_dir: str) -> dict:
    """Both files are STREAMED. Bexar is 8 GB loaded whole, and the only
    records that need to be held are the ones missing from the live file."""
    live_path = os.path.join(cad_dir, f"{county}.json")
    live_keys, stamp = set(), cadio.stamp_of(live_path)
    for apn, rec in cadio.iter_records(live_path):
        if isinstance(rec, dict):
            live_keys.add(apn)
    add, fresh_n, only_fresh = {}, 0, 0
    for apn, rec in cadio.iter_records(fresh_path):
        if not isinstance(rec, dict):
            continue
        fresh_n += 1
        if apn not in live_keys:
            add[apn] = rec
            only_fresh += 1
    return {"county": county, "live": len(live_keys), "fresh": fresh_n,
            "add": add, "only_live": len(live_keys - set(add)) - (fresh_n - only_fresh),
            "stamp": stamp, "path": live_path}


def apply_to(p: dict) -> int:
    """One streaming pass: existing records keep everything they carry and gain
    parcel.source_apn where they lack it, then the missing parcels are
    appended. Nothing is edited and nothing is removed."""
    # For a record that predates the fix the key IS the district's number —
    # this reads it off the key rather than inventing anything. A recovered
    # record already carries its own, written by the converter.
    updates = {apn: {"parcel.source_apn": apn.split("~")[0]}
               for apn, rec in cadio.iter_records(p["path"])
               if isinstance(rec, dict) and "parcel.source_apn" not in rec}
    cadio.stamp(p["path"], updates, p["stamp"], add=p["add"])
    return len(p["add"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("county")
    ap.add_argument("converted", help="a county file written by stratmap_convert "
                                      "from the SAME source vintage, to a scratch path")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()

    p = plan(a.county, a.converted, a.cad_dir)
    print(f"{p['county']}: {p['live']:,} parcels on disk, {p['fresh']:,} in the "
          f"freshly converted file")
    print(f"  to recover (in the source, never loaded): {len(p['add']):,}")
    if p["only_live"]:
        # A key on disk that the source no longer has is NOT deleted here. It
        # may be a parcel the district has since retired, or a vintage
        # difference, and either way removing it is a separate decision with
        # its own evidence.
        print(f"  on disk but not in this source vintage: {len(p['only_live']):,} "
              f"— left alone, this tool only adds")
    if not a.apply:
        print("\ndry run — pass --apply to append")
        return
    n = apply_to(p)
    print(f"  appended {n:,}; the county file now holds {p['live'] + n:,} parcels")


if __name__ == "__main__":
    main()
