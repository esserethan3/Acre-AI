#!/usr/bin/env python3
"""USGS's assessment units for the Haynesville Formation → data/overlays/haynesville_aus.geojson (+ .meta.json).

    python3 platform/bulk/build_haynesville_aus.py [--no-download]

WHAT. USGS assessed the undiscovered, technically recoverable oil and gas of the Jurassic Haynesville Formation in the
onshore United States and State waters of the Gulf Coast Basin in 2024 (Fact Sheet 2025-3054) and published the
assessment units' boundaries as a ScienceBase data release on 2025-12-17 (Gardner, doi:10.5066/P1AQ879T): six units in the
Gulf Coast Mesozoic province (5049), four of them reaching Texas. Two are continuous gas (the Sabine Uplift, 60 percent of
it in Texas, and the North Louisiana Salt Basin, none of it); four are conventional, two of them (the Western Shelf and
the Western Slope carbonates) spread under much of East, Central and South Texas. Added on 2026-11-09 for the lens's basin
label and the unit_water line, which reads USGS's water and proppant assessment of the Sabine Uplift unit. Each unit is
kept with its USGS code and name exactly as the file gives them, read with build_permian_aus.py's readers. The release's
polygons carry Z values, dropped (an outline has no height); the files are NAD83 degrees and are written as such.

WHAT IT IS NOT. A unit outlines a formation USGS assessed, not a basin or a field: the conventional units outline where a
conventional accumulation might lie, often far below the surface, and nothing here says what resources lie under a parcel.

Source: https://www.sciencebase.gov/catalog/item/6936f39fd4be0207e9139dc1 (read 2026-11-09). The item lists its
shapefile's parts on ScienceBase's manager, which answers a client with an HTML page; each part is read from the item's
public S3 copy (publishedS3Uri), and kept as served under data/water/raw/usgs_au/ (gitignored).
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_permian_aus as _aus                                          # noqa: E402

OUT_PATH = os.path.join(_aus.ROOT, "data", "overlays", "haynesville_aus.geojson")
META_PATH = os.path.join(_aus.ROOT, "data", "overlays", "haynesville_aus.meta.json")
RELEASES = (
    ("Haynesville", "6936f39fd4be0207e9139dc1", "Haynesville_AUs", "Haynesville Formation", 2024,
     "Gardner, R.D., 2025, USGS National and Global Oil and Gas Assessment Project-Gulf Coast Mesozoic Province, "
     "Haynesville Formation: Assessment Unit Boundaries, Assessment Input Tables, and Fact Sheet Data Tables: U.S. "
     "Geological Survey data release, https://doi.org/10.5066/P1AQ879T"),
)


def build(raw_dir: str = _aus.RAW_DIR, do_download: bool = True, out_path: str = OUT_PATH, meta_path: str = META_PATH) -> dict:
    return _aus.build(raw_dir, do_download, out_path, meta_path, releases=RELEASES, version="haynesville-aus-1",
                      source="USGS National Oil and Gas Assessment, Haynesville Formation assessment units (ScienceBase data release)",
                      is_not=("assessment units outline the formations USGS assessed for undiscovered oil and gas, not a "
                              "basin or a field; the conventional units outline where an accumulation might lie, often "
                              "far below the surface, and nothing here says what resources lie under a parcel"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the files already held")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['units']} assessment units (Haynesville {m['releases'][0]['year']}) → {os.path.relpath(OUT_PATH, _aus.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
