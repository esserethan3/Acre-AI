#!/usr/bin/env python3
"""
build_incentives — place-based incentive boundaries the incentives pass reads
locally, pulled once from their public services:

    python3 platform/bulk/build_incentives.py

    data/overlays/opportunity_zones.geojson   Texas's 628 designated Opportunity
                                              Zone census tracts (HUD's layer of
                                              the Treasury/CDFI Fund designation),
                                              with the Rural flag

Polygons, not a tract-id list, on purpose: the designation is on 2010 census
tracts and the growth pass stamps 2020 tracts, and a split tract gets a new
number — a GEOID join would silently miss every parcel in one. A point-in-
polygon test against the designated boundary is vintage-proof.
"""
from __future__ import annotations
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, _feature, OVERLAYS     # noqa: E402
from build_geology import more                                     # noqa: E402

OZ = ("https://services.arcgis.com/VTyQ9soqVukalItT/arcgis/rest/services/"
      "Opportunity_Zones/FeatureServer/13")
PAGE = 2000


def build_opportunity_zones() -> None:
    feats, offset = [], 0
    while True:
        d = _get(OZ + "/query", {"where": "STATE='48'", "outFields": "GEOID10,Rural,COUNTY",
                                 "outSR": "4326", "f": "geojson", "maxAllowableOffset": "0.0003",
                                 "resultRecordCount": PAGE, "resultOffset": offset})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"HUD Opportunity Zones: no features at offset {offset} — {str(d)[:120]}")
        for f in got:
            p = f.get("properties") or {}
            ff = _feature(f.get("geometry"), {"GEOID": p.get("GEOID10"), "RURAL": p.get("Rural"),
                                              "COUNTY_FIPS": p.get("COUNTY")}, 30.0)
            if ff:
                feats.append(ff)
        if not more(d, got):
            break
        offset += len(got)
    _write(os.path.join(OVERLAYS, "opportunity_zones.geojson"), feats, {
        "source": "HUD Opportunity Zones feature layer (Treasury/CDFI Fund designations, 2018), "
                  "Texas tracts — public domain",
        "layer": OZ, "simplified_m": 30, "designation_year": 2018,
        "fields": {"GEOID": "2010 census tract", "RURAL": "Y/N per HUD", "COUNTY_FIPS": "3-digit county"},
        "note": "a designation, not a grant: capital-gains deferral and step-up for a qualified "
                "opportunity fund investing here; the tract, not the parcel, is what is designated"})


def main() -> None:
    print("place-based incentives → local layers")
    build_opportunity_zones()


if __name__ == "__main__":
    main()
