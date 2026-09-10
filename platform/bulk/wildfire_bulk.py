#!/usr/bin/env python3
"""
wildfire_bulk — the USFS Wildfire Hazard Potential class under every parcel.

    python3 platform/bulk/wildfire_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/wildfire_bulk.py --all

Reads data/wildfire/whp_texas.tif (build_wildfire.py) and stamps, per parcel:

    parcel.whp_checked      True on every parcel the pass measured, so an absent
                            class reads "no hazard coded here", not "unchecked"
    parcel.whp_class        the class at the centroid: Very Low, Low, Moderate,
                            High, Very High, Non-burnable or Water
    parcel.whp_value        1 to 5 where the class is on the hazard scale, and
                            ABSENT for Non-burnable and Water — those are the
                            absence of hazard, not a sixth and seventh level
    parcel.whp_high_pct     share of a parcel-sized window at High or Very High
    parcel.whp_burnable_pct  share of that window carrying any hazard class at all

NO NETWORK. Unlike the fuels, slope and land-cover passes, which each call an
image service per county tile, this one reads a 4 MB local raster that
build_wildfire clipped once. The whole of Texas is 27 MB in memory, so the
pass loads it once and indexes; a county costs seconds and no requests.

WHP RANKS, IT DOES NOT PREDICT. It is the Forest Service's index of the
relative potential for a fire that would be difficult to contain — not a
probability that this tract burns, not an insurance rating, not a forecast for
any year. Two neighbouring tracts can differ because of ignition history and
terrain that the fuel model alone cannot see, which is why this sits beside
the fuels pass rather than replacing it.
"""
from __future__ import annotations
import argparse, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from build_wildfire import CLASS, HAZARD_SCALE, HIGH               # noqa: E402

RASTER = os.path.join(ROOT, "data", "wildfire", "whp_texas.tif")
PX_M = 270.0
MAX_R_PX = 6            # ~3.2 km across; past that the window stops being the parcel
FIELDS = ("parcel.whp_checked", "parcel.whp_class", "parcel.whp_value",
          "parcel.whp_high_pct", "parcel.whp_burnable_pct")


def window_radius_px(acres) -> int:
    """Half-width in pixels of the window a parcel of this size gets — the same
    shape as the land-cover pass's helper, at this raster's 270 m pixel."""
    try:
        a = float(acres or 0)
    except (TypeError, ValueError):
        a = 0.0
    r = math.sqrt(a * 4046.86 / math.pi) / PX_M if a > 0 else 1.0
    return int(min(MAX_R_PX, max(1, round(r))))


def load():
    """(band, inverse-transform, transformer to the raster's CRS, nodata)."""
    import rasterio
    from pyproj import Transformer
    if not os.path.exists(RASTER):
        raise SystemExit(f"{RASTER} missing — run build_wildfire.py first")
    with rasterio.open(RASTER) as r:
        band = r.read(1)
        inv = ~r.transform
        nodata = r.nodata if r.nodata is not None else 255
        to_ras = Transformer.from_crs("EPSG:4326", r.crs, always_xy=True)
    return band, inv, to_ras, nodata


def run(path: str, band, inv, to_ras, nodata, dry: bool = False) -> dict:
    import numpy as np
    data, st = cadio.read_lite(path, ("location.lon", "location.lat",
                                      "parcel.gross_acres") + FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    xs, ys = to_ras.transform([r["location.lon"] for r in recs],
                              [r["location.lat"] for r in recs])
    cols, rows = inv * (np.array(xs), np.array(ys))
    cols = np.floor(cols).astype(int); rows = np.floor(rows).astype(int)
    H, W = band.shape
    n = {"coded": 0, "high": 0, "offgrid": 0}
    for i, rec in enumerate(recs):
        for k in FIELDS:
            rec.pop(k, None)
        rec["parcel.whp_checked"] = True
        rr, cc = int(rows[i]), int(cols[i])
        if not (0 <= rr < H and 0 <= cc < W):
            n["offgrid"] += 1
            continue
        v = int(band[rr, cc])
        if v == nodata:
            continue
        name = CLASS.get(v)
        if name:
            rec["parcel.whp_class"] = name
        # Non-burnable and Water carry NO value: they are the absence of a
        # hazard class, and putting 6 or 7 on the same scale as 5 would rank a
        # lake above a Very High hillside in any numeric screen.
        if v in HAZARD_SCALE:
            rec["parcel.whp_value"] = v
            n["coded"] += 1
        r_px = window_radius_px(rec.get("parcel.gross_acres"))
        win = band[max(0, rr - r_px): rr + r_px + 1, max(0, cc - r_px): cc + r_px + 1]
        real = win[win != nodata]
        if real.size:
            haz = np.isin(real, HAZARD_SCALE).sum()
            rec["parcel.whp_burnable_pct"] = round(haz / real.size * 100, 1)
            hi = np.isin(real, HIGH).sum()
            rec["parcel.whp_high_pct"] = round(hi / real.size * 100, 1)
            if hi:
                n["high"] += 1
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": len(recs), **n}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true",
                    help="skip counties already carrying parcel.whp_checked — for continuing an "
                         "interrupted run, NOT for re-running after a change to this pass")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = cadio.county_paths(a.cad_dir, a.county)
    if a.resume:
        before = len(paths)
        paths = [p for p in paths if not cadio.carries(p, "parcel.whp_checked")]
        print(f"--resume: {before - len(paths)} of {before} counties already stamped, "
              f"{len(paths)} to do", flush=True)
    band, inv, to_ras, nodata = load()
    print(f"WHP raster {band.shape[1]} x {band.shape[0]} px loaded ({band.nbytes / 1e6:.0f} MB)")
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, band, inv, to_ras, nodata, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  "
              f"hazard class {r['coded']:9,d}  any High nearby {r['high']:9,d}  "
              f"off the grid {r['offgrid']:7,d}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()
