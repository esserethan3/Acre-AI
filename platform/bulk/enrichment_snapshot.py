#!/usr/bin/env python3
"""
enrichment_snapshot — keep a county's public-source enrichment in git, apart
from the licensed roll it was stamped onto, and lay it back after a re-import.

    python3 platform/bulk/enrichment_snapshot.py export --county Burnet \
        --out data/burnet/enrichment_public.jsonl.gz [--cad cad_local/Burnet.json] [--apns FILE]
    python3 platform/bulk/enrichment_snapshot.py apply --county Burnet \
        --snapshot data/burnet/enrichment_public.jsonl.gz [--cad cad_local/Burnet.json]

WHY. cad_local/ is gitignored and the container it lives in is reclaimed: the
enrichment passes (FEMA, 3DEP zonal slope, CCN share, TWDB wells, SSURGO,
roads, outline measurements) took hours and lived only there. The roll they
were stamped onto is Regrid's, licensed under the Data Store terms
(docs/data-licensing.md): no sharing, delete on expiry, raw values out of git.
So the snapshot is an ALLOWLIST of public-source fields keyed by account
number, and nothing else:

  kept     every field in sitelines.SITE_FIELDS (each one is stamped by a pass
           from a public source and documented in platform/docs/site-fields.md),
           plus the public-source engine columns that are not site fields
           (FEMA sfha_fraction, TWDB well counts, the SSURGO map unit)
  never    the owner, mailing and situs fields, legal description, assessed
           values, the ownership flags derived from them, acreage, the centroid
           and the polygon (all from the Regrid export)

`apply` lays the snapshot over a freshly converted roll (regrid_pull.py), so
the county file — and from it the index and every score — is rebuilt without
re-running a pass. The first line of the file is a provenance header.
"""
from __future__ import annotations
import argparse, gzip, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "platform", "etl"), os.path.dirname(os.path.abspath(__file__))):
    sys.path.insert(0, _p)
import cadio                                                       # noqa: E402
from sitelines import SITE_FIELDS                                  # noqa: E402

EXTRA_PUBLIC = ("parcel.sfha_fraction", "parcel.existing_well", "parcel.area_supply_well_count",
                "parcel.area_well_median_depth_ft", "parcel.soil_mukey", "parcel.outline_unmeasured")
# Belt and braces: even if a site field were ever named like one of these, it does not leave.
NEVER = ("_", "rings", "location.", "ownership.", "parcel.land_value", "parcel.gross_acres", "parcel.part_rings",
         "parcel.pieces", "parcel.improvement_value", "parcel.legal", "parcel.owner", "parcel.mail", "parcel.situs")
ALLOW = tuple(f for f in tuple(SITE_FIELDS) + EXTRA_PUBLIC if not f.startswith(NEVER))


def public_fields(rec: dict) -> dict:
    return {k: rec[k] for k in ALLOW if rec.get(k) is not None}


def export(county: str, path: str, out: str, apns: set | None = None, note: str = "") -> dict:
    n = kept = 0
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        fh.write(json.dumps({"_snapshot": {"county": county, "written": time.strftime("%Y-%m-%d"), "allow": list(ALLOW),
                                           "source_file": os.path.basename(path), "note": note,
                                           "license": "public-source fields only; no Regrid value (see docs/data-licensing.md)"}}) + "\n")
        for apn, rec in cadio.iter_records(path):
            if not isinstance(rec, dict) or (apns is not None and str(apn) not in apns):
                continue
            n += 1
            f = public_fields(rec)
            if f:
                kept += 1
                fh.write(json.dumps({"apn": str(apn), **f}, separators=(",", ":"), default=str) + "\n")
    os.replace(tmp, out)
    return {"records": n, "with_enrichment": kept, "bytes": os.path.getsize(out)}


def apply(path: str, snapshot: str) -> dict:
    updates, header = {}, None
    with gzip.open(snapshot, "rt", encoding="utf-8") as fh:
        for line in fh:
            d = json.loads(line)
            if "_snapshot" in d:
                header = d["_snapshot"]; continue
            apn = d.pop("apn")
            updates[apn] = {k: v for k, v in d.items() if k in ALLOW}
    st = cadio.stamp_of(path)
    have = set(cadio.read_lite(path, ("location.lon",))[0])
    hit = {a: u for a, u in updates.items() if a in have}
    cadio.stamp(path, hit, st)
    return {"snapshot": header, "applied": len(hit), "not_in_county_file": len(updates) - len(hit)}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export"); e.add_argument("--county", required=True); e.add_argument("--out", required=True)
    e.add_argument("--cad"); e.add_argument("--apns"); e.add_argument("--note", default="")
    a_ = sub.add_parser("apply"); a_.add_argument("--county", required=True); a_.add_argument("--snapshot", required=True); a_.add_argument("--cad")
    a = ap.parse_args()
    path = a.cad or os.path.join(ROOT, "cad_local", f"{a.county}.json")
    if a.cmd == "export":
        apns = set(open(a.apns).read().split()) if a.apns else None
        print(export(a.county, path, a.out, apns, a.note))
    else:
        print(apply(path, a.snapshot))


if __name__ == "__main__":
    main()
