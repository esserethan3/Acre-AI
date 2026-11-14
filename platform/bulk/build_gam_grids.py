#!/usr/bin/env python3
"""Read every TWDB groundwater availability model's GRID and say which Texas
counties it covers → data/water/gam_grids.json and data/overlays/gam_grids.geojson.

What a GAM grid is. A groundwater availability model is a numerical model of an
aquifer; its grid is the mesh of cells the model solves on, published by TWDB as
a geodatabase or shapefile with one feature per cell. Each cell carries its row
and column, a cell id, and an IBOUND flag per model layer saying whether that
layer is ACTIVE there. The grid is therefore the model's real footprint — where
it computes anything at all — which the smooth aquifer-boundary polygons are
not.

Why this and not the other artifacts. data/water/gam_models.json registers 180
artifacts across 32 models. They are not one kind of thing and their sizes
differ by three orders of magnitude, which is what made this look unaffordable:
the 24 GAM Properties archives (hydraulic conductivity, storativity, layer
structure) come to 11.1 GB compressed, while the 27 GRID archives come to 798 MB
in total and the largest single one is 287 MB. Separating the two families is
what turned "blocked on disk" into a bounded job.

How it fits in the disk this machine has. NOTHING IS EXTRACTED. GDAL reads a
geodatabase or shapefile inside a zip through its /vsizip/ virtual filesystem,
so the only file on disk is the archive itself, and it is deleted once the model
has been reduced. Peak footprint is one archive. Geometry is read in bounded
chunks rather than all at once, so a 200,000-cell grid costs the same memory as
a 10,000-cell one. Every model is checkpointed in the store, so a run that stops
resumes where it left off.

What it produces, and what it must never be read as. Per model: the grid layer's
name, its CRS, the cell count, how many cells are active in each model layer,
the cell size the grid actually uses, the bounds, and THE TEXAS COUNTIES THE
GRID COVERS with the number of cells in each. A county appearing here means a
model computes water levels over it. It is NOT a measurement, NOT a permitted
volume, and NOT a statement that water is available or legally producible at any
parcel. TWDB's own disclaimer that these models are regional-scale tools travels
with the register in data/water/gam_models.json and applies to everything here.

Source: TWDB GAM downloads (gw-models.s3.amazonaws.com), as registered by
build_gam_models.py in data/water/gam_models.json.

Usage:
  python3 platform/bulk/build_gam_grids.py --build [--limit N] [--only CODE]
                                           [--refetch] [--max-mb 400]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import shutil as _shutil
import json
import os
import sys

import storeio

VERSION = "gam-grids-2"
UA = "acre-ai water research (python-requests; TWDB groundwater availability model grids)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MODELS = os.path.join(ROOT, "data", "water", "gam_models.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
OUT = os.path.join(ROOT, "data", "water", "gam_grids.json")
OVERLAY = os.path.join(ROOT, "data", "overlays", "gam_grids.geojson")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "gam_grids")

CHUNK = 20000          # cells read per batch — bounds memory, not correctness
FREE_FLOOR_MB = 500.0  # below this much free disk the pass stops rather than fills it
DEFAULT_MAX_MB = 400.0 # a single archive larger than this is left for a pass that says so
SEVENZIP_BUDGET_MB = 450.0  # the most one 7-zip archive may put on disk to be read

# The grid family lives under Download_GAMs/. The GAM_Properties/*.7z archives
# are a DIFFERENT product — per-model aquifer properties — and are not grids;
# they are also 7-zip, which GDAL's /vsizip/ cannot open. Both facts are why
# this selector is a path test and not a column test alone.
GRID_HOST_PATH = "/Download_GAMs/"


def _free_mb(path: str = ROOT) -> float:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


def grid_artifacts(models: dict) -> list[dict]:
    """Every model's grid archive, smallest first.

    Smallest first is deliberate: it banks the cheap models before the machine
    can run out of room on an expensive one, and a pass that stops early has
    then done the most it could rather than the least.
    """
    out = []
    for m in models["models"]:
        for a in (m.get("artifacts") or []):
            if a.get("column") != "model_grid" or GRID_HOST_PATH not in (a.get("url") or ""):
                continue
            out.append({"model": m.get("name", ""), "model_code": m.get("model_code", ""),
                        "url": a["url"], "zipped_bytes": a.get("zipped_bytes") or 0,
                        "size_as_published": a.get("size_as_published", ""),
                        "server_checked": a.get("server_checked", "")})
    out.sort(key=lambda a: a["zipped_bytes"] or 0)
    return out


def find_layer(zip_path: str):
    """The grid layer inside the archive, and the GDAL path that opens it.

    TWDB ships these three ways — a file geodatabase, a bare shapefile, or
    either of those inside a folder — so the archive is walked rather than
    guessed at. A .gdb is a DIRECTORY, so the walk looks for its name rather
    than for a file inside it.
    """
    import pyogrio
    base = f"/vsizip/{os.path.abspath(zip_path)}"
    entries = pyogrio.vsi_listtree(base)
    cands = []
    for e in entries:
        low = e.lower().rstrip("/")
        if low.endswith(".gdb"):
            cands.append(e.rstrip("/"))
        elif low.endswith(".shp"):
            cands.append(e)
    # A geodatabase wins over a loose shapefile when both are shipped, because
    # the geodatabase is what TWDB publishes the attributes in.
    cands.sort(key=lambda p: (0 if p.lower().rstrip("/").endswith(".gdb") else 1, len(p)))
    for c in cands:
        name = polygon_layer(c)
        if name:
            return c, name
    return "", ""


def polygon_layers(source: str) -> list[tuple[str, int]]:
    """Every polygon layer in a dataset with its feature count, largest first.

    A geodatabase often ships more than one polygon layer, and the first one is
    not the grid: the Cross Timbers geodatabase leads with a single-polygon
    ACTIVE FOOTPRINT — the outline of where the model computes — and reading
    that as the grid reports one cell in one county for a model that spans
    several. The cell mesh is the layer with the features in it, so the layers
    are counted and the largest is the grid.
    """
    import pyogrio
    try:
        layers = pyogrio.list_layers(source)
    except Exception:                                    # noqa: BLE001 - a non-dataset candidate
        return []
    rows = []
    for row in layers:
        name, geom = str(row[0]), str(row[1])
        if "Polygon" not in geom:
            continue
        try:
            n = int(pyogrio.read_info(source, layer=name).get("features") or 0)
        except Exception:                                # noqa: BLE001 - counted as unknown
            n = 0
        rows.append((name, n))
    return rank_polygon_layers(rows)


def rank_polygon_layers(rows: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Polygon layers largest first, ties broken by name so the pick is stable."""
    return sorted(rows, key=lambda t: (-t[1], t[0]))


def polygon_layer(source: str) -> str:
    """The grid layer in a dataset, or "" if it has none or cannot be opened."""
    got = polygon_layers(source)
    return got[0][0] if got else ""


def sevenzip_dataset(path: str) -> tuple[str, list[str], float]:
    """The grid dataset inside a 7-zip archive, and the members that make it up.

    Returns the dataset's path relative to the archive root, the member names to
    extract, and the megabytes those members occupy UNCOMPRESSED. A file
    geodatabase is a directory, so its members are every entry beneath it; a
    shapefile is its .shp plus the sidecars sharing its stem, which are not
    optional — a .shp without its .dbf and .shx is not readable.

    Only those members are named. These archives are mostly the model's own
    input and output files: the northern Gulf Coast grid archive unpacks to a
    gigabyte, of which the grid itself is a small part, and nothing here asks
    the disk to hold the rest.
    """
    import py7zr
    with py7zr.SevenZipFile(path, "r") as z:
        infos = [(i.filename.replace("\\", "/"), int(i.uncompressed or 0), bool(i.is_directory))
                 for i in z.list()]
    return pick_dataset(infos)


def pick_dataset(infos: list[tuple[str, int, bool]]) -> tuple[str, list[str], float]:
    """The dataset to extract, given an archive listing of (name, size, is_directory).

    Split out from the archive so the choice can be tested without an archive
    and without the 7-zip reader installed.
    """
    files = [(n, s) for n, s, d in infos if not d]
    gdbs = sorted({n[: n.lower().index(".gdb/") + 4] for n, _ in files if ".gdb/" in n.lower()},
                  key=len)
    shps = sorted((n for n, _ in files if n.lower().endswith(".shp")), key=len)
    if gdbs:
        root = gdbs[0]
        want = [n for n, _ in files if n.lower().startswith(root.lower() + "/")]
    elif shps:
        root = shps[0]
        stem = root[: -len(".shp")]
        want = [n for n, _ in files if n[: len(stem)].lower() == stem.lower()
                and "/" not in n[len(stem):]]
    else:
        return "", [], 0.0
    mb = sum(s for n, s in files if n in set(want)) / 1e6
    # py7zr matches targets by name, and a member under a directory needs that
    # directory named too, so every ancestor path is added.
    targets = set(want)
    for n in want:
        parts = n.split("/")
        for i in range(1, len(parts)):
            targets.add("/".join(parts[:i]))
    have = {n for n, _s, _d in infos}
    return root, sorted(targets & have), mb



def read_sevenzip(path: str, counties, budget_mb: float = SEVENZIP_BUDGET_MB) -> dict:
    """Read a grid published as 7-zip by extracting ONLY its dataset members.

    GDAL reads zip in place through /vsizip/ and cannot do the same for 7-zip,
    so this is the one family that has to touch disk. It touches it for the
    geodatabase and nothing else, the extraction is refused out loud if even
    that will not fit, and the extracted copy is deleted as soon as the grid
    has been reduced.
    """
    import py7zr
    rel, targets, mb = sevenzip_dataset(path)
    if not rel:
        return {"read": False,
                "why": "no file geodatabase or shapefile was found inside the 7-zip archive"}
    if mb > budget_mb:
        return {"read": False,
                "why": f"the grid dataset inside is {mb:.0f} MB unpacked, above this pass's "
                       f"{budget_mb:.0f} MB extraction budget"}
    if _free_mb() - mb < FREE_FLOOR_MB:
        return {"read": False,
                "why": f"{_free_mb():.0f} MB free; unpacking the {mb:.0f} MB grid dataset would "
                       f"cross the {FREE_FLOOR_MB:.0f} MB floor"}
    work = path + ".d"
    try:
        os.makedirs(work, exist_ok=True)
        with py7zr.SevenZipFile(path, "r") as z:
            z.extract(path=work, targets=targets)
        src = os.path.join(work, rel)
        if not os.path.exists(src):
            return {"read": False, "why": f"extracted the archive's {rel} but it is not on disk"}
        cands = polygon_layers(src)
        if not cands:
            return {"read": False, "why": f"{rel} holds no polygon layer"}
        layer = cands[0][0]
        row = {"source_in_archive": rel, "unpacked_mb": round(mb, 1),
               "unpacked_members": len(targets), "read": True,
               "polygon_layers_considered": [{"layer": n, "features": k} for n, k in cands]}
        row.update(read_grid(src, layer, counties))
        return row
    finally:
        _shutil.rmtree(work, ignore_errors=True)

def read_grid(source: str, layer: str, counties) -> dict:
    """Reduce one grid to counts, bounds and the counties it covers.

    TWDB stamps most of these grids with its OWN CountyName per cell, and where
    it does that is the county assignment used: it is the publisher's, not a
    reconstruction, and it costs nothing to read. Where a grid carries no such
    field the cells are placed by testing each cell's CENTRE against the county
    boundaries, which is the only reading that cannot double-count a cell
    straddling a county line. Which of the two was used is recorded per model,
    because they are not the same evidence.

    Cells are read in chunks and each chunk is discarded once counted, so peak
    memory is a chunk rather than a grid.
    """
    import numpy as np
    import pyogrio
    from pyogrio.raw import read as praw
    from shapely import from_wkb, bounds as sbounds, centroid as scentroid, points as spoints
    from pyproj import CRS, Transformer

    info = pyogrio.read_info(source, layer=layer)
    n = int(info["features"])
    src_crs = CRS.from_user_input(info["crs"]) if info.get("crs") else None
    to4326 = (Transformer.from_crs(src_crs, CRS.from_epsg(4326), always_xy=True)
              if src_crs and not src_crs.equals(CRS.from_epsg(4326)) else None)

    tree, cnames = counties
    fields = list(info["fields"])
    county_field = next((f for f in fields if f.lower() in ("countyname", "county")), "")
    flags = [f for f in fields if f.upper().startswith(("IBOUND", "AQ_ACTIVE"))]
    want = ([county_field] if county_field else []) + flags

    per_county: dict[str, int] = {}
    active: dict[str, int] = {f: 0 for f in flags}
    xmin = ymin = float("inf")
    xmax = ymax = float("-inf")
    cell_w: list[float] = []
    done = 0
    while done < n:
        _meta, _fids, geom, flds = praw(source, layer=layer, columns=want or None,
                                        skip_features=done, max_features=CHUNK,
                                        read_geometry=True, force_2d=True)
        got = len(geom)
        if not got:
            break
        keep = np.array([g is not None for g in geom])
        g = from_wkb(geom[keep]) if keep.any() else None
        if g is not None and len(g):
            bb = sbounds(g)                   # (n, 4) in the grid's own CRS
            xmin = min(xmin, float(np.nanmin(bb[:, 0]))); ymin = min(ymin, float(np.nanmin(bb[:, 1])))
            xmax = max(xmax, float(np.nanmax(bb[:, 2]))); ymax = max(ymax, float(np.nanmax(bb[:, 3])))
            if len(cell_w) < 50:
                cell_w.extend((bb[:50, 2] - bb[:50, 0]).tolist())
        # pyogrio returns the columns in the DATASET's field order, not in the
        # order they were asked for, and the returned meta is what says which is
        # which. Reading them positionally put an IBOUND flag where the county
        # name belonged and produced "counties" called 0.0 and 1.0.
        _mf = _meta.get("fields")
        got_fields = list(_mf) if _mf is not None and len(_mf) else list(want)
        by_name = {str(f): np.asarray(flds[i]) for i, f in enumerate(got_fields) if i < len(flds)}
        if county_field:
            col = by_name.get(county_field, np.asarray([]))
            for v in col:
                nm = str(v).strip()
                if nm and nm.lower() not in ("none", "nan", "<null>"):
                    per_county[nm] = per_county.get(nm, 0) + 1
        elif g is not None and len(g):
            cen = scentroid(g)
            cx = np.asarray([c.x for c in cen]); cy = np.asarray([c.y for c in cen])
            if to4326 is not None:
                cx, cy = to4326.transform(cx, cy)
            hit = tree.query(spoints(np.column_stack([cx, cy])), predicate="within")
            for ci in hit[1]:
                nm = cnames[int(ci)]
                per_county[nm] = per_county.get(nm, 0) + 1
        for f in flags:
            col = by_name.get(f)
            if col is None:
                continue
            try:
                active[f] += int(np.count_nonzero(col.astype("float64") > 0))
            except (TypeError, ValueError):
                pass
        done += got
        if got < CHUNK:
            break

    if to4326 is not None and xmin < float("inf"):
        (x0, x1), (y0, y1) = to4326.transform([xmin, xmax], [ymin, ymax])
        bounds4326 = [x0, y0, x1, y1]
    else:
        bounds4326 = [xmin, ymin, xmax, ymax] if xmin < float("inf") else []
    return {"layer": layer, "cells": n, "cells_read": done,
            "crs": str(src_crs.name) if src_crs else "",
            "crs_epsg": src_crs.to_epsg() if src_crs else None,
            "geometry_type": str(info["geometry_type"]),
            "fields": fields,
            "county_basis": (f"the grid's own {county_field} field, as TWDB publishes it"
                             if county_field else
                             "each cell's centre tested against the county boundaries; the grid "
                             "carries no county field of its own"),
            "active_cells_by_flag": active,
            "cell_size_native_units": round(sum(cell_w) / len(cell_w), 2) if cell_w else None,
            "bounds_4326": [round(v, 6) for v in bounds4326],
            "counties": dict(sorted(per_county.items())),
            "counties_covered": len(per_county)}


def load_counties():
    from shapely import from_geojson
    from shapely.strtree import STRtree
    with open(COUNTIES, encoding="utf-8") as fh:
        fc = json.load(fh)
    geoms, names = [], []
    for f in fc["features"]:
        geoms.append(from_geojson(json.dumps(f["geometry"])))
        names.append(f["properties"]["name"])
    return STRtree(geoms), names


def build(limit: int, only: str, refetch: bool, max_mb: float,
          sevenzip_mb: float = SEVENZIP_BUDGET_MB) -> dict:
    import requests
    with open(MODELS, encoding="utf-8") as fh:
        models = json.load(fh)
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            old = (json.load(fh).get("models") or {})
    os.makedirs(RAW_DIR, exist_ok=True)
    counties = load_counties()

    arts = grid_artifacts(models)
    out, n = dict(old), 0
    for a in arts:
        key = a["url"].rsplit("/", 1)[-1]
        if only and only.lower() not in (a["model"] + " " + key).lower():
            continue
        if key in out and out[key].get("cells") and not refetch:
            continue
        if limit and n >= limit:
            break
        mb = (a["zipped_bytes"] or 0) / 1e6
        if mb > max_mb:
            out[key] = dict(a, read=False, checked_on=_dt.date.today().isoformat(),
                            why=f"the archive is {mb:.0f} MB, above this pass's {max_mb:.0f} MB "
                                "ceiling — raise --max-mb once there is room for it")
            continue
        if _free_mb() - mb < FREE_FLOOR_MB:
            out[key] = dict(a, read=False, checked_on=_dt.date.today().isoformat(),
                            why=f"stopped with {_free_mb():.0f} MB free; taking this {mb:.0f} MB "
                                f"archive would cross the {FREE_FLOOR_MB:.0f} MB floor")
            break
        n += 1
        zp = os.path.join(RAW_DIR, key)
        row: dict = dict(a, checked_on=_dt.date.today().isoformat())
        try:
            h = hashlib.sha256()
            got = 0
            with requests.get(a["url"], headers={"User-Agent": UA}, timeout=600, stream=True) as r:
                if r.status_code != 200:
                    raise RuntimeError(f"the server answered HTTP {r.status_code}")
                with open(zp, "wb") as fh:
                    for buf in r.iter_content(1 << 20):
                        fh.write(buf); h.update(buf); got += len(buf)
            row.update({"fetched": True, "bytes": got, "sha256": h.hexdigest()})
            if key.lower().endswith(".7z"):
                row.update(read_sevenzip(zp, counties, sevenzip_mb))
            else:
                src, layer = find_layer(zp)
                if not src:
                    row.update({"read": False, "why": "no polygon layer found inside the archive"})
                else:
                    row["source_in_archive"] = (src.split(".zip/", 1)[-1] if ".zip/" in src
                                                else src)
                    row["polygon_layers_considered"] = [
                        {"layer": n, "features": k} for n, k in polygon_layers(src)]
                    row.update(read_grid(src, layer, counties))
                    row["read"] = True
        except Exception as e:                                   # noqa: BLE001 - recorded, not swallowed
            row.update({"read": False, "why": f"{type(e).__name__}: {e}"[:200]})
        finally:
            # The archive is a means, not the product: it is deleted whether the
            # read worked or not, and the url and sha256 above are what make it
            # fetchable again.
            if os.path.exists(zp):
                os.remove(zp)
            row["archive_retained"] = False
        out[key] = row

    read = [r for r in out.values() if r.get("read")]
    covered: dict[str, int] = {}
    for r in read:
        for c in (r.get("counties") or {}):
            covered[c] = covered.get(c, 0) + 1
    # THESE GRIDS DO NOT STOP AT THE STATE LINE, and counting every distinct name
    # as a Texas county produced "262 of 254", which cannot be true. Texas
    # counties are counted against the boundary file; everything else — Mexico,
    # and counties or parishes over the neighbouring state lines — is kept and
    # reported separately, because a model reaching across a border is a fact
    # about the model rather than a defect in it.
    _tree, _tx_names = counties
    tx = set(_tx_names)
    tx_covered = {c: k for c, k in covered.items() if c in tx}
    # The publishers' own spellings differ between models — the northern Gulf
    # Coast grid writes "GULF OF MEXICO" where another writes "Gulf of Mexico" —
    # and counting both would report one place twice. They are grouped
    # case-insensitively and every spelling is kept beside the name.
    _out: dict[str, set] = {}
    for c in covered:
        if c in tx:
            continue
        _out.setdefault(c.casefold(), set()).add(c)
    outside = sorted(sorted(v)[0] for v in _out.values())
    outside_spellings = {sorted(v)[0]: sorted(v) for v in _out.values() if len(v) > 1}
    meta = {"built": _dt.date.today().isoformat(), "version": VERSION,
            "source": "TWDB groundwater availability model grid archives, as registered in "
                      "data/water/gam_models.json",
            "grid_archives_listed": len(arts), "grids_read": len(read),
            "models_with_a_grid_archive": len({r["model"] for r in arts}),
            "texas_counties_covered_by_at_least_one_grid": len(tx_covered),
            "texas_counties_total": len(tx),
            "named_places_outside_texas": outside,
            "outside_places_the_models_spell_more_than_one_way": outside_spellings,
            "cells_read": sum(r.get("cells_read") or 0 for r in read),
            "note": "A county listed under a model means that model's grid has cells whose "
                    "centres fall in it — the model computes there. It is NOT a measurement, "
                    "NOT a permitted volume, and NOT a finding that water is available or "
                    "legally producible on any parcel. TWDB publishes these as regional-scale "
                    "tools and that disclaimer travels with them.",
            "archives_are_not_kept": "each archive is deleted once its grid has been reduced; "
                                     "the url, byte count and sha256 in every row are what make "
                                     "it fetchable again",
            "free_mb_at_end": round(_free_mb())}
    storeio.write_json(OUT, {"meta": meta, "models": out})
    print(f"→ {OUT}: {len(read)} of {len(arts)} grid archives read, "
          f"{meta['cells_read']:,} cells, {len(tx_covered)} of {len(tx)} Texas counties covered by "
          f"at least one grid, {len(outside)} named places outside Texas "
          f"({meta['free_mb_at_end']} MB free)")
    return {"meta": meta, "models": out}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--refetch", action="store_true")
    ap.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB)
    ap.add_argument("--sevenzip-mb", type=float, default=SEVENZIP_BUDGET_MB,
                    help="the most one 7-zip archive's dataset may put on disk to be "
                         "read (default {:.0f}); the free-disk floor still applies"
                         .format(SEVENZIP_BUDGET_MB))
    a = ap.parse_args(argv)
    if not a.build:
        ap.print_help()
        return 2
    build(a.limit, a.only, a.refetch, a.max_mb, a.sevenzip_mb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
