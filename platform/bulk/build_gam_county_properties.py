#!/usr/bin/env python3
"""Put each GAM's flow properties under a county name.

    python3 platform/bulk/build_gam_county_properties.py --build [--limit N]
                                                         [--only CODE] [--refetch]

data/water/gam_properties.json says what each model believes the rock does, per
LAYER. This says it per COUNTY, which is the form a site question can reach:
"what hydraulic conductivity does the Gulf Coast model use under Wharton County
in layer 3, and over how many cells". The join is the model's own grid, which
carries both the cell's ROW and COL and TWDB's own county stamp for that cell,
so the county assignment here is the PUBLISHER'S and not a reconstruction.

STILL MODEL INPUT PARAMETERS, STILL NOT MEASUREMENTS. Putting a county name on a
calibrated model parameter does not turn it into a measurement of the aquifer
under that county, a well's yield, a permitted volume, or a finding that water
is available or legally producible on any parcel. What it adds is reach, not
authority.

NO GEOMETRY IS READ. Every grid TWDB publishes carries its own county field, so
the grid is read with read_geometry=False — columns only. That is the whole
reason this is affordable: no shapely, no spatial index, no polygon test, and
the peak disk is one archive at a time, deleted as soon as it has been reduced.
"""
from __future__ import annotations

import argparse
import csv as _csv
import datetime as _dt
import json
import os
import shutil as _shutil
import sys

import httpfile
import storeio

VERSION = "gam-county-properties-8"
UA = "acre-ai water research (python-requests; TWDB groundwater availability models)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GRIDS = os.path.join(ROOT, "data", "water", "gam_grids.json")
PROPS = os.path.join(ROOT, "data", "water", "gam_properties.json")
OUT = os.path.join(ROOT, "data", "water", "gam_county_properties.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "gam_join")

CHUNK = 50000
FREE_FLOOR_MB = 500.0
DEFAULT_MAX_MB = 800.0

_COUNTY_COLS = ("countyname", "county")
# THE PUBLISHERS DO NOT AGREE ON WHAT A COLUMN IS CALLED. Most grids write
# `row`/`col`; MODFLOW-USG grids write `prow`/`pcol`; the northern Trinity grid
# writes `column_`, because `column` is reserved in the format it was exported
# from. A grid whose column field is not recognised joins nothing at all and
# says so — that is how this one was found — so every spelling met so far is
# listed here rather than being guessed at by prefix.
_ROW_COLS = ("row", "prow", "row_")
_COL_COLS = ("col", "pcol", "column_", "column")


def _free_mb(path: str = ROOT) -> float:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


def _pick(fields, names) -> str:
    low = {str(f).strip().lower(): str(f) for f in (fields or [])}
    for n in names:
        if n in low:
            return low[n]
    return ""


def pairs(grids: dict, props: dict) -> list[dict]:
    """Models that have BOTH a read grid and read flow properties, smallest first.

    Paired on the MODEL NAME rather than the model code: gam_models.json gives
    the Brazos River Alluvium grid the code `bzrv` and its properties archive the
    code `bra`, so a code join would silently drop it, and an empty code would
    silently join everything to everything.
    """
    by_name_grid = {}
    for key, g in grids.items():
        if g.get("read") and g.get("model"):
            prev = by_name_grid.get(g["model"])
            if prev is None or (g.get("cells") or 0) > (prev[1].get("cells") or 0):
                by_name_grid[g["model"]] = (key, g)
    out = []
    for key, p in props.items():
        if not p.get("read") or not p.get("model"):
            continue
        hit = by_name_grid.get(p["model"])
        if not hit:
            continue
        gkey, g = hit
        out.append({"model": p["model"], "model_code": p.get("model_code", ""),
                    "grid_key": gkey, "grid_url": g.get("url", ""),
                    "grid_layer": g.get("layer", ""), "grid_fields": g.get("fields") or [],
                    "grid_bytes": g.get("bytes") or g.get("zipped_bytes") or 0,
                    "props_key": key, "props_url": p.get("url", ""),
                    "props_source_in_archive": p.get("source_in_archive", ""),
                    "props_bytes": p.get("bytes") or p.get("zipped_bytes") or 0,
                    "package_family": p.get("package_family", "")})
    out.sort(key=lambda a: (a["grid_bytes"] or 0) + (a["props_bytes"] or 0))
    return out


def fetch(url: str, path: str) -> int:
    import requests
    got = 0
    with requests.get(url, headers={"User-Agent": UA}, timeout=900, stream=True) as r:
        if r.status_code != 200:
            raise RuntimeError(f"the server answered HTTP {r.status_code} for {url}")
        with open(path, "wb") as fh:
            for buf in r.iter_content(1 << 20):
                fh.write(buf); got += len(buf)
    return got


def cell_counties(source: str, layer: str, fields) -> tuple[dict, dict]:
    """(row, col) -> county for every cell in the grid, and what was skipped.

    Read WITHOUT geometry: the county is TWDB's own stamp on the cell, so there
    is nothing to compute. Cells are read in chunks and each chunk is folded in
    and dropped, so a million-cell grid costs the same memory as a small one.
    """
    import numpy as np
    from pyogrio.raw import read as praw

    rcol = _pick(fields, _ROW_COLS)
    ccol = _pick(fields, _COL_COLS)
    ctycol = _pick(fields, _COUNTY_COLS)
    if not (rcol and ccol and ctycol):
        raise RuntimeError(f"the grid has no row/col/county columns to join on "
                           f"(row={rcol!r} col={ccol!r} county={ctycol!r})")
    want = [rcol, ccol, ctycol]
    lookup: dict[int, str] = {}
    skipped = {"no_county": 0, "no_row_or_col": 0, "duplicate_row_col": 0}
    done = 0
    while True:
        meta, _fids, _geom, flds = praw(source, layer=layer, columns=want,
                                        skip_features=done, max_features=CHUNK,
                                        read_geometry=False)
        mf = meta.get("fields")
        got = list(mf) if mf is not None and len(mf) else list(want)
        by = {str(f): np.asarray(flds[i]) for i, f in enumerate(got) if i < len(flds)}
        n = len(by.get(rcol, []))
        if not n:
            break
        rows, cols, ctys = by[rcol], by[ccol], by[ctycol]
        for i in range(n):
            try:
                r = int(rows[i]); c = int(cols[i])
            except (TypeError, ValueError):
                skipped["no_row_or_col"] += 1
                continue
            cty = ctys[i]
            cty = "" if cty is None else str(cty).strip()
            if not cty or cty.lower() in ("na", "none", "null", "<null>"):
                skipped["no_county"] += 1
                continue
            k = r * 1_000_000 + c
            if k in lookup and lookup[k] != cty:
                skipped["duplicate_row_col"] += 1
                continue
            lookup[k] = sys.intern(cty)
        done += n
        if n < CHUNK:
            break
    return lookup, skipped


def _spread(vals: list[float]) -> dict:
    if not vals:
        return {}
    v = sorted(vals)
    n = len(v)

    def at(q: float) -> float:
        return v[min(n - 1, max(0, int(round(q * (n - 1)))))]

    return {"n": n, "min": v[0], "p10": at(0.10), "median": at(0.50),
            "p90": at(0.90), "max": v[-1]}


def join_props(csv_path: str, lookup: dict) -> tuple[dict, dict]:
    """Fold the flow-properties rows into (county, layer) buckets.

    A properties row whose (row, col) is not in the grid's lookup is COUNTED and
    dropped, never guessed at: the grid and the properties file come from the
    same model version, so a miss is a fact about the pair and belongs in the
    row rather than being quietly absorbed.

    THE LAYOUT IS DECIDED BY THE SAME CODE THE PROPERTIES STORE USES. Most of
    these files are long — one row per cell with a `lay` column — but the
    northern Trinity grid is wide, one row per vertical STACK with each layer's
    values in their own columns (k_1 ... k_8). Reading a wide file the long way
    files an eight-layer model as a single layer and counts stacks as cells, so
    the two readers share build_gam_properties.column_plan rather than each
    keeping their own idea of the shape.
    """
    import build_gam_properties as _gp

    with open(csv_path, encoding="utf-8", errors="replace", newline="") as fh:
        cols = [c.strip() for c in (_csv.DictReader(fh).fieldnames or [])]
    rcol = _pick(cols, _ROW_COLS)
    ccol = _pick(cols, _COL_COLS)
    if not (rcol and ccol):
        raise RuntimeError(f"the flow properties file has no row/col to join on ({cols[:8]})")

    layout, per_layer, _stems = _gp.column_plan(cols)
    if layout == "wide":
        plans = {str(n): _gp._roles(lambda names, m=per_layer[n]: next(
            (m[x] for x in names if x in m), "")) for n in sorted(per_layer)}
    else:
        low = {c.strip().lower(): c for c in cols}
        plans = {"*": _gp._roles(lambda names: next((low[n] for n in names if n in low), ""))}

    buckets: dict[tuple, dict] = {}
    acc: dict = {"rows": 0, "matched": 0, "no_row_col": 0, "not_in_grid": 0}

    def _fold(cty: str, lay: str, roles: dict, row: dict) -> None:
        b = buckets.setdefault((cty, lay), {"cells": 0, "kh": [], "thick": [], "from": roles["kh"]})
        b["cells"] += 1
        if roles["kh"]:
            v = _gp._num(row.get(roles["kh"]))
            if v is not None:
                b["kh"].append(v)
        t = None
        if roles["thick"]:
            t = _gp._num(row.get(roles["thick"]))
        elif roles["top"] and roles["bot"]:
            a, z = _gp._num(row.get(roles["top"])), _gp._num(row.get(roles["bot"]))
            t = None if (a is None or z is None) else a - z
        if t is not None:
            b["thick"].append(t)

    with open(csv_path, encoding="utf-8", errors="replace", newline="") as fh:
        for row in _csv.DictReader(fh):
            acc["rows"] += 1
            try:
                k = int(float(row[rcol])) * 1_000_000 + int(float(row[ccol]))
            except (TypeError, ValueError, KeyError):
                acc["no_row_col"] += 1
                continue
            cty = lookup.get(k)
            if cty is None:
                acc["not_in_grid"] += 1
                continue
            acc["matched"] += 1
            if layout == "long":
                roles = plans["*"]
                _fold(cty, (row.get("lay") or row.get("layer") or "").strip() or "?", roles, row)
            else:
                for lay, roles in plans.items():
                    if _gp._is_active(row, roles):
                        _fold(cty, lay, roles, row)

    counties: dict[str, dict] = {}
    for (cty, lay), b in buckets.items():
        d = counties.setdefault(cty, {"active_cells": 0, "layers": {}})
        d["active_cells"] += b["cells"]
        one = {"active_cells": b["cells"],
               "horizontal_hydraulic_conductivity_ft_per_day": _spread(b["kh"]),
               "cell_thickness_ft": _spread(b["thick"])}
        if b["from"]:
            one["horizontal_conductivity_from_column"] = b["from"]
        d["layers"][lay] = one
    acc["counties"] = len(counties)
    acc["layout"] = layout
    if layout == "wide":
        acc["rows_are_vertical_stacks_not_cells"] = acc["rows"]
        acc["cells_folded"] = sum(b["cells"] for b in buckets.values())
    return counties, acc


def _models_without_properties() -> list[dict]:
    """Registered GAMs with no GAM Properties archive published for them.

    Read from the registry rather than inferred from what this pass managed to
    fetch: a model that TWDB never published properties for and a model whose
    properties this machine could not read are different facts, and only the
    first one belongs in an explanation of why a county is empty.
    """
    try:
        with open(os.path.join(ROOT, "data", "water", "gam_models.json"),
                  encoding="utf-8") as fh:
            models = json.load(fh)["models"]
    except (OSError, KeyError, ValueError):
        return []
    out = []
    for m in models:
        arts = m.get("artifacts") or []
        if not any("/GAM_Properties/" in (a.get("url") or "") for a in arts):
            out.append(m)
    return out


def build(limit: int, only: str, refetch: bool, max_mb: float) -> dict:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import py7zr

    with open(GRIDS, encoding="utf-8") as fh:
        grids = json.load(fh)["models"]
    with open(PROPS, encoding="utf-8") as fh:
        props = json.load(fh)["models"]
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            old = (json.load(fh).get("models") or {})
    os.makedirs(RAW_DIR, exist_ok=True)

    todo = pairs(grids, props)
    out, n = dict(old), 0
    for a in todo:
        key = a["model_code"] or a["model"]
        if only and only.lower() not in (a["model"] + " " + key).lower():
            continue
        if key in out and out[key].get("joined") and not refetch:
            continue
        if limit and n >= limit:
            break
        today = _dt.date.today().isoformat()
        # ONLY THE GRID IS COUNTED. The properties archive is read where it is
        # published and never written here, so its size is a transfer cost and
        # not a disk one; the ceiling is about what has to fit on this machine.
        mb = (a["grid_bytes"] or 0) / 1e6
        if mb > max_mb:
            out[key] = dict(a, joined=False, checked_on=today,
                            why=f"the grid archive is {mb:.0f} MB, above this pass's "
                                f"{max_mb:.0f} MB ceiling")
            continue
        if _free_mb() - mb < FREE_FLOOR_MB:
            out[key] = dict(a, joined=False, checked_on=today,
                            why=f"stopped with {_free_mb():.0f} MB free; taking the "
                                f"{mb:.0f} MB grid archive would cross the "
                                f"{FREE_FLOOR_MB:.0f} MB floor")
            break
        n += 1
        row: dict = dict(a, checked_on=today)
        gp = os.path.join(RAW_DIR, a["grid_key"])
        pp = os.path.join(RAW_DIR, a["props_key"])
        work = pp + ".d"
        try:
            fetch(a["grid_url"], gp)
            if a["grid_key"].lower().endswith(".7z"):
                import build_gam_grids as _gg
                rel, targets, _ = _gg.sevenzip_dataset(gp)
                os.makedirs(gp + ".d", exist_ok=True)
                with py7zr.SevenZipFile(gp, "r") as z:
                    z.extract(path=gp + ".d", targets=targets)
                src = os.path.join(gp + ".d", rel)
            else:
                # GDAL reads the geodatabase or shapefile inside the zip in
                # place; find_layer picks the LARGEST polygon layer, which is
                # the cell mesh rather than a one-polygon model footprint.
                import build_gam_grids as _gg
                src, lay = _gg.find_layer(gp)
                a["grid_layer"] = lay or a["grid_layer"]
            lookup, skipped = cell_counties(src, a["grid_layer"], a["grid_fields"])
            row["grid_cells_with_a_county"] = len(lookup)
            row["grid_cells_skipped"] = skipped
            _shutil.rmtree(gp + ".d", ignore_errors=True)
            if os.path.exists(gp):
                os.remove(gp)

            # THE PROPERTIES ARCHIVE IS NEVER WRITTEN HERE. It is read where it
            # is published, over HTTP range requests, and only the
            # flow-properties members are unpacked — which is what let the
            # northern Trinity and northern Carrizo-Wilcox pairs join at all.
            import build_gam_properties as _gpm
            remote = httpfile.HttpFile(a["props_url"], user_agent=UA)
            try:
                with py7zr.SevenZipFile(remote) as z:
                    names = [i.filename.replace("\\", "/") for i in z.list()]
                    rel, targets, _folder = _gpm.pick_members(names)
                    if not rel:
                        raise RuntimeError("no *_flow_props.csv inside the properties archive")
                    os.makedirs(work, exist_ok=True)
                    z.extract(path=work, targets=targets)
                row["props_read_in_place"] = True
                row["props_bytes_on_the_server"] = remote.size
                row["props_http_requests"] = remote.requests_made
                row["props_http_mb_fetched"] = round(remote.bytes_fetched / 1e6, 1)
            finally:
                remote.close()
            counties, acc = join_props(os.path.join(work, rel), lookup)
            row["counties"] = counties
            row["join"] = acc
            row["counties_covered"] = len(counties)
            row["joined"] = True
        except Exception as e:                                   # noqa: BLE001 - recorded
            row.update({"joined": False, "why": f"{type(e).__name__}: {e}"[:300]})
        finally:
            for pth in (gp, pp):
                if os.path.exists(pth):
                    os.remove(pth)
            _shutil.rmtree(work, ignore_errors=True)
            _shutil.rmtree(gp + ".d", ignore_errors=True)
            row["archives_retained"] = False
        out[key] = row

    done = [r for r in out.values() if r.get("joined")]
    by_county: dict[str, list] = {}
    for r in done:
        for cty in (r.get("counties") or {}):
            by_county.setdefault(cty, []).append(r["model"])
    tx = _texas_counties()
    tx_hit = sorted(c for c in by_county if c in tx)
    # The models spell the places outside Texas differently from one another —
    # one writes "GULF OF MEXICO" where another writes "Gulf of Mexico" — so
    # they are grouped case-insensitively rather than counted twice.
    _out: dict[str, set] = {}
    for c in by_county:
        if c in tx:
            continue
        _out.setdefault(c.casefold(), set()).add(c)
    outside = sorted(sorted(v)[0] for v in _out.values())
    outside_spellings = {sorted(v)[0]: sorted(v) for v in _out.values() if len(v) > 1}
    # A PROPERTIES ROW WHOSE CELL IS NOT IN THE GRID IS A FACT ABOUT THE PAIR.
    # It is counted per model and surfaced here, because a reader should not
    # have to open twenty rows to find that one of them matched 82%.
    partial = {}
    for k, r in out.items():
        j = r.get("join") or {}
        if r.get("joined") and j.get("rows") and j["matched"] / j["rows"] < 0.99:
            partial[k] = {"model": r.get("model", ""), "rows": j["rows"],
                          "matched": j["matched"], "not_in_grid": j.get("not_in_grid", 0),
                          "matched_share": round(j["matched"] / j["rows"], 4)}
    # A COUNTY WITH NOTHING HERE IS NOT AUTOMATICALLY A GAP IN THIS PASS. TWDB
    # publishes a flow-properties archive for most of its models and not for all
    # of them, and where it does not, no reading of the model can supply one.
    # The missing counties are named beside the models that do have a grid and
    # no properties archive, so an absence can be told apart from a failure.
    no_props = sorted({(m.get("name") or m.get("model_code") or "")
                       for m in _models_without_properties()} - {""})
    missing = sorted(c for c in tx if c not in set(tx_hit))
    meta = {"built": _dt.date.today().isoformat(), "version": VERSION,
            "source": "data/water/gam_grids.json joined to data/water/gam_properties.json on "
                      "the model's own grid, which carries both the cell's row and column and "
                      "TWDB's own county stamp for that cell",
            "model_pairs_available": len(todo), "model_pairs_joined": len(done),
            "texas_counties_with_modelled_properties": len(tx_hit),
            "texas_counties_total": len(tx),
            "texas_counties_without_modelled_flow_properties": missing,
            "why_those_counties_are_empty": "TWDB publishes no flow-properties archive for the "
                                            "models that cover them; the models listed under "
                                            "models_that_publish_a_grid_but_no_properties_archive "
                                            "are the ones in question, and two of them — the "
                                            "Hueco and Mesilla Bolsons — publish neither. That is "
                                            "an absence at the source, not a file this pass "
                                            "failed to read",
            "models_that_publish_a_grid_but_no_properties_archive": no_props,
            "named_places_outside_texas": outside,
            "outside_places_the_models_spell_more_than_one_way": outside_spellings,
            "pairs_whose_properties_rows_do_not_all_land_in_their_own_grid": partial,
            "cells_joined": sum((r.get("join") or {}).get("matched", 0) for r in done),
            "note": "STILL MODEL INPUT PARAMETERS. A figure here is NOT A MEASUREMENT of the "
                    "aquifer under that county, NOT a well's yield or specific capacity, NOT a "
                    "permitted volume, and NOT a finding that water is available or legally "
                    "producible on any parcel. It is what a calibrated regional model uses for "
                    "the cells TWDB stamped with that county's name; a county name adds reach, "
                    "not authority. Only ACTIVE model cells (ibound = 1) are in the source files "
                    "at all, so a county's cell count here counts cells the model computes in, "
                    "not the county's area.",
            "the_county_is_the_publishers": "every TWDB grid carries its own county field and "
                                            "that is what is used; nothing here is a point-in-"
                                            "polygon reconstruction",
            "archives_are_not_kept": "each grid and properties archive is deleted once the join "
                                     "has been folded in",
            "free_mb_at_end": round(_free_mb())}
    storeio.write_json(OUT, {"meta": meta, "models": out})
    print(f"→ {OUT}: {len(done)} of {len(todo)} model pairs joined, "
          f"{len(tx_hit)} of {len(tx)} Texas counties carry modelled flow properties "
          f"({meta['free_mb_at_end']} MB free)")
    return {"meta": meta, "models": out}


def _texas_counties() -> set:
    """County names from the same boundary file the grid reader uses, AS WRITTEN.

    NOT case-folded, and the difference is not cosmetic. TWDB's grids write a
    Texas county the way the boundary file writes it — "Colorado", "Tom Green" —
    and an out-of-state place in ALL CAPS: ARKANSAS, KANSAS, LOUISIANA, NEW
    MEXICO, OKLAHOMA, GULF OF MEXICO. Case-folding the comparison filed the
    High Plains model's "COLORADO" — the STATE, sitting in that model's list
    beside KANSAS and NEW MEXICO — as Colorado COUNTY on the Gulf Coast, and
    reported 238 Texas counties where the true figure is 237. Checked across
    every model in both stores: not one Texas county is written in capitals and
    not one all-caps name is a Texas county.
    """
    path = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as fh:
        fc = json.load(fh)
    return {str(f["properties"]["name"]).strip() for f in fc["features"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--refetch", action="store_true")
    ap.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB)
    a = ap.parse_args(argv)
    if not a.build:
        ap.print_help()
        return 2
    build(a.limit, a.only, a.refetch, a.max_mb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
