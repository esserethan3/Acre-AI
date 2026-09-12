#!/usr/bin/env python3
"""
county_repair — stamp the county-geometry finding onto counties already loaded.

    python3 platform/bulk/county_repair.py --dry-run
    python3 platform/bulk/county_repair.py --apply
    python3 platform/bulk/county_repair.py --apply Comanche Bell

WHAT IS WRONG. A county file is built by handing stratmap_convert a county name
and a StratMap ZIP, and the name is the caller's word. The source cannot check
it: its FIPS and COUNTY columns are file-level constants, the same on every row
of the file, so they identify the download and not the row. Comanche's real
download carries 458 rows whose geometry lies in Erath or Eastland, all stamped
COUNTY=COMANCHE, 398 of them with no GEO_ID, no owner, no legal description and
no situs — geometry-only shells that the neighbouring county's own file already
holds properly, sitting in the index as independent Comanche parcels.

WHY NOT RE-CONVERT. stratmap_convert now performs this check at ingest, which
is the right place and the only place that helps the next county loaded. It does
not help the 253 already on disk: re-converting them would need every source
ZIP again and would destroy the wells, overlays, flood shares, slope, footprints
and scores layered on since. Every input this check needs — the centroid, the
acreage, the owner/legal/situs presence, the key — is already in the record, so
the repair is local.

WHAT IT WRITES, AND WHAT IT REFUSES TO WRITE. Three provenance fields, no
edits, no deletions, no reassignment:

    parcel.county_offset_m  metres outside the filed county, after the
                       boundary layer's measured simplification and the
                       parcel's own bounding-box slack are subtracted
                       (county_shapes). Dotted so it reaches the index.
    parcel.county_geom the county that does contain the centroid, "" for none
    _quarantine        "county_shell" when the record also carries no identity
                       of any kind

It does NOT move a parcel to the county its centroid lands in. A centroid is
evidence about a coordinate; which county a property is in is a legal fact that
the appraisal roll settles and a bounding-box midpoint cannot. Counties do
contain parcels whose geometry crosses the line, and reassigning on geometry
would corrupt those to "fix" the shells. It does NOT delete anything: a shell
stays in the county file with its reason attached, and build_index keeps it out
of the statewide index and reports how many it kept out.

SAFE TO REPEAT. The three fields are dropped and recomputed on every run, so a
corrected rule or a better boundary layer supersedes the last verdict instead of
layering on top of it — the failure mode acres_repair's marker taught us, where
a county that passed the old threshold was never offered the new one.
"""

from __future__ import annotations
import argparse, glob, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402
import county_shapes as cshapes                                    # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
# Imported rather than restated: the converter and the repair must agree on
# what "carries no identity" means, or a county loaded tomorrow and a county
# repaired today are held to two different rules.
from stratmap_convert import _no_identity as no_identity           # noqa: E402

LEDGER = os.path.join(ROOT, "cad_local", "county_geometry.json")
FIELDS = ("parcel.county_offset_m", "parcel.county_geom", "_quarantine")
READ = ("location.lon", "location.lat", "parcel.gross_acres",
        "parcel.land_value", "_owner", "_legal", "_situs")


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def plan(path: str) -> dict | None:
    """What this county would get, and the per-record updates to write."""
    county = os.path.basename(path)[: -len(".json")]
    if county not in cshapes.shapes():
        return None
    try:
        recs, stamp = cadio.read_lite(path, READ)
    except (OSError, ValueError):
        return None
    updates, shells, placed = {}, 0, 0
    for apn, r in recs.items():
        lon, lat = _num(r.get("location.lon")), _num(r.get("location.lat"))
        if lon is None or lat is None:
            continue
        placed += 1
        over = cshapes.beyond_uncertainty(county, lon, lat,
                                          _num(r.get("parcel.gross_acres")))
        if over is None:
            continue
        u = {"parcel.county_offset_m": over,
             "parcel.county_geom": cshapes.county_of(lon, lat) or ""}
        if no_identity(r, apn):
            u["_quarantine"] = "county_shell"
            shells += 1
        updates[apn] = u
    return {"county": county, "records": len(recs), "placed": placed,
            "misfiled": len(updates), "shells": shells,
            "updates": updates, "stamp": stamp}


def apply_to(path: str, p: dict) -> int:
    """One streaming pass. `drop` clears the previous verdict from every record
    before the new one is laid on, so a record that no longer qualifies stops
    carrying the mark instead of keeping a stale one.

    No file-level marker is written INTO the county file: that would mean a
    second full rewrite of an eight-gigabyte Bexar to set one boolean. The run
    is recorded in cad_local/county_geometry.json instead, and the repair is
    idempotent by construction, so nothing depends on the marker to be safe.
    """
    return cadio.stamp(path, p["updates"], p["stamp"], drop=FIELDS)


def write_ledger(rows: list[dict]) -> None:
    """Which counties were checked, when, against which boundary, and what was
    found. Lives beside the county files (gitignored) because it keys nothing
    but county names and counts."""
    import time
    try:
        with open(LEDGER, encoding="utf-8") as fh:
            led = json.load(fh)
    except (OSError, ValueError):
        led = {}
    led["boundary"] = "data/boundaries/tx_counties.geojson"
    led["band_m"] = cshapes.BAND_M
    for r in rows:
        led.setdefault("counties", {})[r["county"]] = {
            "placed": r["placed"], "misfiled": r["misfiled"], "shells": r["shells"],
            "checked": time.strftime("%Y-%m-%d %H:%M")}
    with open(LEDGER, "w", encoding="utf-8") as fh:
        json.dump(led, fh, indent=1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("counties", nargs="*")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    if not cshapes.shapes():
        sys.exit("no boundary authority: run platform/bulk/build_county_bounds.py first")

    paths = ([os.path.join(args.cad_dir, f"{c}.json") for c in args.counties]
             if args.counties else
             [p for p in sorted(glob.glob(os.path.join(args.cad_dir, "*.json")))
              if os.path.basename(p).count(".") == 1])

    print(f"boundary: data/boundaries/tx_counties.geojson, band "
          f"{cshapes.BAND_M:.1f} m + per-parcel bounding-box slack\n")
    print(f"{'county':<16}{'placed':>10}{'outside':>10}{'shells':>9}")
    tot_m, tot_s, tot_p, touched, checked = 0, 0, 0, [], []
    for path in paths:
        if not os.path.exists(path):
            print(f"{os.path.basename(path)}: missing")
            continue
        p = plan(path)
        if p is None:
            continue
        tot_p += p["placed"]
        checked.append(p)
        if p["misfiled"]:
            print(f"{p['county']:<16}{p['placed']:>10,}{p['misfiled']:>10,}"
                  f"{p['shells']:>9,}")
            tot_m += p["misfiled"]
            tot_s += p["shells"]
            touched.append(p)
        if args.apply and p["misfiled"]:
            try:
                apply_to(path, p)
            except cadio.Clobbered as e:
                print(f"  {p['county']}: {e} — re-run when it is free")

    if args.apply and touched:
        write_ledger(checked)
    print(f"\n{tot_p:,} placed parcels; {tot_m:,} outside their county beyond "
          f"measurement uncertainty across {len(touched)} counties; "
          f"{tot_s:,} of those carry no identity at all")
    print("shells stay in the county file with their reason; build_index keeps "
          "them out of the statewide index and reports the count")
    if not args.apply:
        print("\ndry run — pass --apply to stamp")


if __name__ == "__main__":
    main()
