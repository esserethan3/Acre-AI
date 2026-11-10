#!/usr/bin/env python3
"""USGS's assessment units for the Eagle Ford Group → data/overlays/eagleford_aus.geojson (+ .meta.json).

    python3 platform/bulk/build_eagleford_aus.py [--no-download]

WHAT. USGS assessed the Eagle Ford Group and the associated Cenomanian-Turonian strata of the U.S. Gulf Coast in 2018 and
published the assessment units' boundaries as a ScienceBase data release in 2019 (Whidden, doi:10.5066/P9KAMXET): seven
units in the Gulf Coast Basins province (5049), all continuous oil or gas. Added in oilfield-water round 5, step 44, so the
oilfield lens's basin label reaches the Eagle Ford too (Tilden lies inside one). Each unit is kept with its USGS code and
name exactly as the file gives them (one name is given twice over, and is kept so), read with build_permian_aus.py's
readers. The files are NAD83 degrees; they are written as such.

WHAT IT IS NOT. A unit outlines formations USGS assessed, not a basin or a field: the label the lens gives says which units
hold the point and that they are assessment units, and nothing of resources at the parcel.

Source: https://www.sciencebase.gov/catalog/item/5d1246c2e4b0941bde56e84f (read 2026-10-31). The shapefile is kept as
served under data/water/raw/usgs_au/ (gitignored).
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_permian_aus as _aus                                          # noqa: E402

OUT_PATH = os.path.join(_aus.ROOT, "data", "overlays", "eagleford_aus.geojson")
META_PATH = os.path.join(_aus.ROOT, "data", "overlays", "eagleford_aus.meta.json")
RELEASES = (
    ("Eagle Ford", "5d1246c2e4b0941bde56e84f", "EagleFordAUs", "Eagle Ford Group and associated Cenomanian-Turonian strata",
     2018, "Whidden, K.J., 2019, USGS Gulf Coast Petroleum Systems, and National and Global Oil and Gas Assessment "
           "Projects-Eagle Ford Group and Associated Cenomanian-Turonian Strata Assessment Unit Boundaries and Assessment "
           "Input Data Forms: U.S. Geological Survey data release, https://doi.org/10.5066/P9KAMXET"),
)


def build(raw_dir: str = _aus.RAW_DIR, do_download: bool = True, out_path: str = OUT_PATH, meta_path: str = META_PATH) -> dict:
    return _aus.build(raw_dir, do_download, out_path, meta_path, releases=RELEASES, version="eagleford-aus-1",
                      source="USGS National Oil and Gas Assessment, Eagle Ford Group assessment units (ScienceBase data release)",
                      is_not=("assessment units outline the formations USGS assessed for undiscovered oil and gas, not a "
                              "basin or a field; a point outside every unit can still lie over the Eagle Ford, and nothing "
                              "here says what resources lie under a parcel"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the files already held")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['units']} assessment units (Eagle Ford {m['releases'][0]['year']}) → {os.path.relpath(OUT_PATH, _aus.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
