#!/usr/bin/env python3
"""
Convert a deep-scan result (kingsland_scan.py's kingsland_top25.json) into the
same GeoJSON shape the bulk exporter produces, and register it in the map's
dataset manifest.

    cd platform
    python3 etl/import_deep_scan.py ../kingsland_top25.json \
        --key kingsland --county Llano --label "Kingsland / Lake LBJ — waterfront top 25"

Why this exists: the two scoring passes carry different evidence. The bulk pass
(score_to_db.py) scores every parcel from stored attributes and emits the six
sub-scores. The deep pass scores a shortlist with live connectors and emits
flood/slope/frontage instead. Both land in one property schema so the map can
render either; the manifest's `kind` tells the map which fields to expect.

Note the key normalization: the deep scan's `water` is a water-supply *strategy*
string ("public_water_ccn"), while the bulk pass's `water` is a numeric
sub-score. Keeping both under one key would collide, so the string moves to
`water_strategy`.

A deep scan's *evidence* (flood, slope, frontage) comes from public-domain
connectors, but its *attributes* (owner, APN, acres, land value) come from
whatever source the shortlist was assembled from — so this path needs the same
license gate the bulk exporter has. `--license` names those terms; a restricted
one redacts the attribute values and keeps every score. Deep scans are the most
likely place licensed data lands first, since a shortlist is exactly what you'd
buy vendor ownership data for. See docs/data-licensing.md.
"""

from __future__ import annotations
import os, sys, json, argparse

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from export_scored import collection, manifest_entry, update_manifest, redact  # noqa: E402
from landingest import LICENSE_CODES, PUBLIC_RECORD, UNKNOWN_LICENSE          # noqa: E402


def to_feature(rec: dict, rank: int) -> dict:
    """One deep-scan record -> a Feature matching the bulk exporter's schema."""
    band = rec.get("band") or [None, None]
    rings = rec.get("rings")
    geometry = ({"type": "Polygon", "coordinates": rings} if rings else
                {"type": "Point", "coordinates": [rec.get("lon"), rec.get("lat")]})
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {
            "rank": rank,
            "apn": rec.get("prop_id"),
            "score": rec.get("score"),
            "band_lo": band[0],
            "band_hi": band[1],
            "owner": rec.get("owner"),
            "acres": rec.get("acres"),
            "land_val": rec.get("land_val"),
            "conduct": rec.get("conduct", "STANDARD"),
            # deep-only evidence, straight from the live connectors
            "frontage_ft": rec.get("frontage_ft"),
            "sfha": rec.get("sfha"),
            "slope": rec.get("slope"),
            "water_strategy": rec.get("water"),
            "legal": rec.get("legal"),
        },
    }


def convert(records: list[dict], restricted: bool = False) -> dict:
    ranked = sorted(records, key=lambda r: (r.get("score") is None, -(r.get("score") or 0)))
    return collection([redact(to_feature(r, i + 1), restricted)
                       for i, r in enumerate(ranked)])


def main():
    ap = argparse.ArgumentParser(description="Import a deep-scan JSON into the map.")
    ap.add_argument("source", help="deep-scan JSON (a list of scored parcels)")
    ap.add_argument("--key", required=True, help="dataset key -> app/scored_<key>.geojson")
    ap.add_argument("--county", required=True)
    ap.add_argument("--strategy", default="develop_and_sell_lots")
    ap.add_argument("--label")
    ap.add_argument("--note")
    ap.add_argument("--license", dest="license_code",
                    help="terms on the shortlist's ATTRIBUTES (owner/APN/acres/land value): "
                         f"{', '.join(sorted(LICENSE_CODES))}. Defaults to public_record. "
                         "A restricted code withholds those values and keeps every score. "
                         "An unrecognised code fails closed rather than passing through.")
    args = ap.parse_args()

    with open(args.source) as fh:
        records = json.load(fh)
    if isinstance(records, dict):
        records = list(records.values())

    lic = (LICENSE_CODES.get(args.license_code, UNKNOWN_LICENSE)
           if args.license_code else PUBLIC_RECORD)
    fc = convert(records, restricted=not lic.redistributable)
    app_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app"))
    out = os.path.join(app_dir, f"scored_{args.key}.geojson")
    with open(out, "w") as fh:
        json.dump(fc, fh)

    entry = manifest_entry(
        args.county, args.strategy, fc, provisional=False, kind="deep",
        key=args.key, label=args.label or f"{args.county} — deep scan",
        note=args.note or ("Deep scan: shortlist scored with live connectors "
                           "(FEMA flood, USGS slope, measured water frontage)."),
        attributions=[lic.attribution] if lic.attribution else [])
    update_manifest(os.path.join(app_dir, "datasets.json"), entry)
    print(f"wrote {len(fc['features'])} parcels -> {out}"
          + (f"  [attributes redacted: {lic.code}]" if entry["redacted"] else ""))


if __name__ == "__main__":
    main()
