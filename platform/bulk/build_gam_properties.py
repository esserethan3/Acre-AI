#!/usr/bin/env python3
"""Read TWDB's GAM *flow properties* grids — what each model believes the rock does.

    python3 platform/bulk/build_gam_properties.py --build [--limit N] [--only CODE]
                                                  [--refetch] [--max-mb 400]

THESE ARE MODEL INPUT PARAMETERS, NOT MEASUREMENTS. Every number here is a value
a calibrated regional groundwater model USES for a cell — hydraulic conductivity
along rows, storage coefficients, the top and bottom of the cell. It is not a
measurement of the aquifer at any point, not a well's yield, not a permitted
volume, and not a finding that water is available or legally producible on any
parcel. TWDB's own readme for these files says only active cells (ibound = 1)
are included and points at USGS Open-File Report 96-485 for what each variable
means in MODFLOW-96 terms.

WHY THIS WAS BLOCKED AND WHAT UNBLOCKED IT. The GAM Properties family is 11.12
GB compressed across 24 archives and every one of them is 7-zip, which GDAL
cannot open — the same missing DECODER as the Brotli case, not an access control
being worked around. With py7zr the archive is LISTED first and only the flow
properties CSV and the two text files that document it are extracted: the Lipan
archive is 2.8 MB compressed and 29.6 MB unpacked, of which the piece worth
having is 0.45 MB. The geopackage beside each CSV carries the same rows with
geometry and is deliberately NOT taken; the cell's row and column are in the CSV
and the grid geometry is already held in data/water/gam_grids.json.
"""
from __future__ import annotations

import argparse
import csv as _csv
import datetime as _dt
import hashlib
import io
import json
import os
import re as _re
import shutil as _shutil
import sys

import httpfile
import storeio

VERSION = "gam-properties-5"
UA = "acre-ai water research (python-requests; TWDB groundwater availability model properties)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MODELS = os.path.join(ROOT, "data", "water", "gam_models.json")
OUT = os.path.join(ROOT, "data", "water", "gam_properties.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "gam_properties")

PROPS_HOST_PATH = "/GAM_Properties/"
FREE_FLOOR_MB = 500.0    # below this much free disk the pass stops rather than fills it
DEFAULT_MAX_MB = 400.0   # a single archive larger than this is left for a pass that says so
EXTRACT_BUDGET_MB = 600.0  # the most one archive's extracted members may put on disk
# 300 MB while the whole archive had to be written here as well; 600 now that it
# does not, which is what let the northern Trinity grid through at 418 MB. The
# ceiling is a stated intention, not the safety: the free-disk floor below is
# checked against the actual free space immediately before anything is unpacked.


# THE ARCHIVE NEVER LANDS ON THIS DISK. Every archive in this family is read in
# place over HTTP range requests (httpfile.HttpFile) and only the flow-properties
# members are unpacked, so what the machine has to hold is the CSV, not the 7-zip
# around it. That is what retired the two "too large" rows: the northern
# Carrizo-Wilcox archive is 1,498 MB and reading its flow properties out of it
# cost 17 requests and 117 MB, because the packed streams for one folder are the
# only ones a reader has to pull. The size ceiling below now applies ONLY to
# --download, the escape hatch that still writes the whole archive first.
READ_IN_PLACE = True


def _free_mb(path: str = ROOT) -> float:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


def properties_artifacts(models: dict) -> list[dict]:
    """The Properties archives, smallest first.

    gam_models.json labels these `model_grid` exactly as it labels the
    Download_GAMs zips, so the two families are told apart by HOST PATH rather
    than by column — which is the distinction that turned a 10.6 GB blocker into
    two separate, bounded jobs.
    """
    out = []
    for m in models["models"]:
        for a in (m.get("artifacts") or []):
            if PROPS_HOST_PATH not in (a.get("url") or ""):
                continue
            out.append({"model": m.get("name", ""), "model_code": m.get("model_code", ""),
                        "url": a["url"], "zipped_bytes": a.get("zipped_bytes") or 0,
                        "size_as_published": a.get("size_as_published", ""),
                        "server_checked": a.get("server_checked", "")})
    out.sort(key=lambda a: a["zipped_bytes"] or 0)
    return out


def pick_members(names: list[str]) -> tuple[str, list[str], str]:
    """The flow-properties CSV inside the archive, and what to extract with it.

    Returns the CSV's path, the member names to extract (the CSV, its readme and
    its flags file, plus every ancestor directory py7zr needs), and the
    directory the three live in. The geopackage sibling is NEVER taken: it is
    the same rows with geometry, several times the size, and the geometry is
    already held per cell in gam_grids.json.
    """
    csvs = sorted((n for n in names
                   if n.lower().endswith("_flow_props.csv") and "_fp_grid/" in n.lower()),
                  key=len)
    if not csvs:
        csvs = sorted((n for n in names if n.lower().endswith("_flow_props.csv")), key=len)
    if not csvs:
        return "", [], ""
    path = csvs[0]
    folder = path.rsplit("/", 1)[0] if "/" in path else ""
    want = {path}
    for n in names:
        low = n.lower()
        if folder and not low.startswith(folder.lower() + "/"):
            continue
        if low.endswith("readme.txt") or low.endswith("_fp_flags.txt"):
            want.add(n)
    targets = set(want)
    for n in want:
        parts = n.split("/")
        for i in range(1, len(parts)):
            targets.add("/".join(parts[:i]))
    have = set(names)
    return path, sorted(targets & have), folder


def _num(s: str | None) -> float | None:
    if s is None:
        return None
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v


def _spread(vals: list[float]) -> dict:
    """min, the three quartiles and max, with no interpolation invented."""
    if not vals:
        return {}
    v = sorted(vals)
    n = len(v)

    def at(q: float) -> float:
        return v[min(n - 1, max(0, int(round(q * (n - 1)))))]

    return {"n": n, "min": v[0], "p10": at(0.10), "median": at(0.50),
            "p90": at(0.90), "max": v[-1]}


# THE COLUMN NAMES ARE NOT ONE VOCABULARY, and reading only one of them ships
# empty numbers. Of the twenty Properties files read on the first pass, four use
# MODFLOW-96's BCF names (hy, sf1, sf2, vcont) and sixteen do not: the LPF and
# UPW models write hk, vka, ss and sy, and the MODFLOW 6 models write k, k33, ss
# and sy with idomain in place of ibound. The bottom of a cell is `bot` in some
# and `botm` in others. Each recognised column is reduced UNDER ITS OWN MEANING
# and records which column it came from, because these are not all the same
# quantity: vertical leakance (vcont, per day) is a conductivity divided by a
# thickness and must never be pooled with a vertical conductivity (vka/k33, feet
# per day), and a storage COEFFICIENT (sf1, dimensionless) is not a SPECIFIC
# storage (ss, per foot).
_K_H = ("hy", "hk", "k")                  # horizontal hydraulic conductivity, ft/day
_K_V = ("vka", "vk", "k33")               # vertical hydraulic conductivity, ft/day
_BOT = ("bot", "botm")
_THICK = ("thickness", "thk")
_SINGLE = {
    "vertical_leakance_per_day": ("vcont",),
    "storage_coefficient_primary": ("sf1",),
    "storage_coefficient_secondary": ("sf2",),
    "specific_storage_per_ft": ("ss",),
    "specific_yield": ("sy",),
    "transmissivity_ft2_per_day": ("tran",),
    "starting_head_ft": ("shead", "strt"),
}


def _first_present(cols: list[str], names: tuple[str, ...]) -> str:
    low = {c.strip().lower(): c for c in cols}
    for n in names:
        if n in low:
            return low[n]
    return ""


_ACTIVE = ("idomain", "ibound")
_KNOWN_STEMS = set(_K_H) | set(_K_V) | set(_BOT) | set(_THICK) | set(_ACTIVE) | {"top"} | {
    n for names in _SINGLE.values() for n in names}
_LAYERED = _re.compile(r"^(.*?)_?(\d{1,2})$")


def package_family(cols) -> str:
    """Which MODFLOW flow package these column names come from.

    Takes the file's columns, or — for a wide file — the STEMS its per-layer
    columns were built from, because `k_1 ... k_8` is the same MODFLOW 6 `k`
    that a long file writes once.
    """
    low = {str(c).strip().lower() for c in cols}
    if "hy" in low and "vcont" in low:
        return "MODFLOW-96 BCF (hy, sf1, sf2, vcont)"
    if "k33" in low or "idomain" in low:
        return "MODFLOW 6 NPF/STO (k, k33, ss, sy, idomain)"
    if "hk" in low:
        return "MODFLOW LPF/UPW (hk, vka, ss, sy)"
    return "unrecognised — the columns are recorded as found and nothing is assumed"


def column_plan(cols: list[str]) -> tuple[str, dict, set]:
    """How to read this file: ("long"|"wide", {layer key: roles}, stems seen).

    MOST OF THESE GRIDS ARE LONG — one row per model cell, with a `lay` column
    saying which layer the cell is in. THE NORTHERN TRINITY GRID IS WIDE: one
    row per vertical STACK of cells, with every layer's values in their own
    columns (k_1 ... k_8, top1 ... top8, idomain1 ... idomain8). Read as if it
    were long, that file reported ONE layer, NO recognised columns and 602,501
    "active cells" — and those 602,501 rows are stacks, not cells. The layout is
    decided from the column names, and a file that says `lay` is always read the
    long way.

    A column whose whole name is already a known quantity (sf1, sf2, k33) is
    never mistaken for a layered one; only the remainder is tested for a stem
    plus a layer number.
    """
    clean = [str(c).strip() for c in cols]
    low = {c.lower(): c for c in clean}
    if "lay" in low or "layer" in low:
        return ("long", {}, {c.lower() for c in clean})

    per_layer: dict[int, dict[str, str]] = {}
    stems: set = set()
    for c in clean:
        cl = c.lower()
        if cl in _KNOWN_STEMS:
            continue                      # a plain column, not `stem` + layer
        m = _LAYERED.match(cl)
        if not m:
            continue
        stem, num = m.group(1), int(m.group(2))
        if stem not in _KNOWN_STEMS or num < 1:
            continue
        per_layer.setdefault(num, {})[stem] = c
        stems.add(stem)

    quantities = {s for s in stems if s not in _ACTIVE}
    if len(per_layer) >= 2 and quantities:
        return ("wide", per_layer, stems)
    return ("long", {}, {c.lower() for c in clean})


def _roles(pick) -> dict:
    """The reading roles — which column is the conductivity, the top, and so on.

    `pick` answers one question: given candidate names, which column carries it.
    Long and wide files differ only in how that question is answered, so the
    role map is built once and the row loop never learns which layout it is in.
    """
    r = {"kh": pick(_K_H), "kv": pick(_K_V), "bot": pick(_BOT),
         "thick": pick(_THICK), "top": pick(("top",)), "active": pick(_ACTIVE)}
    r["singles"] = {k: c for k, c in ((k, pick(n)) for k, n in _SINGLE.items()) if c}
    return r


def _blank_layer(roles: dict) -> dict:
    return {"cells": 0, "kh": [], "kv": [], "thick": [], "missing": {},
            "single": {k: [] for k in roles["singles"]}}


def _take(row: dict, roles: dict, d: dict) -> None:
    """Accumulate one cell's values into one layer's lists."""
    d["cells"] += 1
    for key, col in (("kh", roles["kh"]), ("kv", roles["kv"])):
        if not col:
            continue
        v = _num(row.get(col))
        if v is not None:
            d[key].append(v)
        else:
            d["missing"][col] = d["missing"].get(col, 0) + 1
    t = None
    if roles["thick"]:
        t = _num(row.get(roles["thick"]))
    elif roles["top"] and roles["bot"]:
        a, b = _num(row.get(roles["top"])), _num(row.get(roles["bot"]))
        t = None if (a is None or b is None) else a - b
    if t is not None:
        d["thick"].append(t)
    else:
        d["missing"]["cell_thickness"] = d["missing"].get("cell_thickness", 0) + 1
    for k, col in roles["singles"].items():
        v = _num(row.get(col))
        if v is not None:
            d["single"][k].append(v)


def _is_active(row: dict, roles: dict) -> bool:
    """Whether this layer of this stack is a cell the model computes in.

    Only in a WIDE file is this a question: a stack that is eight layers deep in
    one place may be four deep in another, and the shallower stack still carries
    eight sets of columns with the unused ones blank or zeroed. TWDB's own
    readme says only active cells are published, so in a long file every row is
    a cell and this is not asked.
    """
    col = roles["active"]
    if col:
        v = _num(row.get(col))
        return v is not None and v > 0
    return any(_num(row.get(c)) is not None
               for c in (roles["kh"], roles["top"], roles["bot"]) if c)


def reduce_props(path: str) -> dict:
    """Per layer: how many active cells, and what the model uses for each.

    The file is read row by row and nothing is held but the per-layer lists, so
    a model with a million active cells costs the same code as one with eight
    thousand. A cell with no value in a column is COUNTED as missing rather than
    defaulted to zero — a blank secondary storage coefficient means the layer
    does not use one, and writing 0.0 there would be a fabrication.
    """
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        cols = [c.strip() for c in (_csv.DictReader(fh).fieldnames or [])]

    layout, per_layer, stems = column_plan(cols)
    if layout == "wide":
        plans = {str(n): _roles(lambda names, m=per_layer[n]: next(
            (m[x] for x in names if x in m), "")) for n in sorted(per_layer)}
        family_from = sorted(stems)
    else:
        plans = {}
        family_from = cols

    def long_roles() -> dict:
        low = {c.strip().lower(): c for c in cols}
        return _roles(lambda names: next((low[n] for n in names if n in low), ""))

    base: dict = long_roles() if layout == "long" else {}     # a wide file reads its plans, never base
    by_lay: dict[str, dict] = {}
    rows = 0
    total = 0
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        for row in _csv.DictReader(fh):
            rows += 1
            if layout == "long":
                lay = (row.get("lay") or row.get("layer") or "").strip() or "?"
                d = by_lay.get(lay) or by_lay.setdefault(lay, _blank_layer(base))
                _take(row, base, d)
                total += 1
            else:
                for lay, roles in plans.items():
                    if not _is_active(row, roles):
                        continue
                    d = by_lay.get(lay) or by_lay.setdefault(lay, _blank_layer(roles))
                    _take(row, roles, d)
                    total += 1

    layers = {}
    for lay, d in sorted(by_lay.items(), key=lambda kv2: (len(kv2[0]), kv2[0])):
        roles = plans[lay] if layout == "wide" else base
        one = {"active_cells": d["cells"]}
        if roles["kh"]:
            one["horizontal_hydraulic_conductivity_ft_per_day"] = _spread(d["kh"])
            one["horizontal_conductivity_from_column"] = roles["kh"]
        if roles["kv"]:
            one["vertical_hydraulic_conductivity_ft_per_day"] = _spread(d["kv"])
            one["vertical_conductivity_from_column"] = roles["kv"]
        one["cell_thickness_ft"] = _spread(d["thick"])
        one["cell_thickness_from"] = (roles["thick"] if roles["thick"] else
                                      (f"{roles['top']} - {roles['bot']}"
                                       if roles["top"] and roles["bot"] else "not derivable"))
        for k, vals in d["single"].items():
            sp = _spread(vals)
            if sp:
                one[k] = sp
                one[k + "_from_column"] = roles["singles"][k]
        if d["missing"]:
            one["cells_with_no_value"] = dict(sorted(d["missing"].items()))
        layers[lay] = one

    used = ({"layout": "wide, one row per vertical stack with the layer in the column name",
             "per_layer_columns": {n: plans[n] and {k: v for k, v in plans[n].items()
                                                    if k != "singles" and v}
                                   for n in plans}}
            if layout == "wide" else
            {"layout": "long, one row per cell",
             "horizontal_conductivity": base["kh"], "vertical_conductivity": base["kv"],
             "top": base["top"], "bottom": base["bot"], "thickness": base["thick"],
             **base["singles"]})

    out = {"active_cells": total, "layers": layers, "columns": cols,
           "package_family": package_family(family_from),
           "columns_used": used,
           "cell_thickness_is_derived": "top - bot (or top - botm) in feet on the model's own "
                                        "datum unless the file carries a thickness column. It is "
                                        "the MODEL CELL's thickness, not a measured saturated "
                                        "thickness and not a well's screened interval",
           "these_are_not_all_the_same_quantity": "vertical LEAKANCE (vcont) is a conductivity "
                                                  "divided by the distance to the layer below and "
                                                  "is per day; a vertical CONDUCTIVITY (vka, vk, "
                                                  "k33) is feet per day. A storage COEFFICIENT "
                                                  "(sf1, sf2) is dimensionless; a SPECIFIC "
                                                  "storage (ss) is per foot. They are kept in "
                                                  "separate fields and never pooled"}
    if layout == "wide":
        out["rows_are_vertical_stacks_not_cells"] = rows
        out["how_active_cells_were_counted"] = (
            "a stack carries a full set of columns for every layer the model has, including the "
            "layers that are not present under it. A layer of a stack counts as a cell only where "
            "its own idomain says the model computes there, so the cell total is not "
            "rows x layers")
    return out


def read_text(path: str, limit: int = 8000) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def build(limit: int, only: str, refetch: bool, max_mb: float,
          in_place: bool = READ_IN_PLACE,
          extract_mb: float = EXTRACT_BUDGET_MB) -> dict:
    import py7zr
    import requests

    with open(MODELS, encoding="utf-8") as fh:
        models = json.load(fh)
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            old = (json.load(fh).get("models") or {})
    os.makedirs(RAW_DIR, exist_ok=True)

    arts = properties_artifacts(models)
    out, n = dict(old), 0
    for a in arts:
        key = a["url"].rsplit("/", 1)[-1]
        if only and only.lower() not in (a["model"] + " " + key).lower():
            continue
        if key in out and out[key].get("read") and not refetch:
            continue
        if limit and n >= limit:
            break
        mb = (a["zipped_bytes"] or 0) / 1e6
        today = _dt.date.today().isoformat()
        if in_place:
            pass  # no ceiling: the archive is never written here
        elif mb > max_mb:
            out[key] = dict(a, read=False, checked_on=today,
                            why=f"the archive is {mb:.0f} MB compressed, above this pass's "
                                f"{max_mb:.0f} MB ceiling — a 7-zip archive must be decompressed "
                                "through to reach a member, so its size is a time and memory cost "
                                "and not only a disk one; raise --max-mb to take it")
            continue
        if not in_place and _free_mb() - mb < FREE_FLOOR_MB:
            out[key] = dict(a, read=False, checked_on=today,
                            why=f"stopped with {_free_mb():.0f} MB free; taking this {mb:.0f} MB "
                                f"archive would cross the {FREE_FLOOR_MB:.0f} MB floor")
            break
        if not in_place and not a["zipped_bytes"]:
            # THE REGISTRY DOES NOT ALWAYS KNOW THE SIZE. Two of these archives
            # are registered at zero bytes, and a zero would sail past the
            # ceiling above; the server is asked before anything is streamed.
            try:
                head = requests.head(a["url"], headers={"User-Agent": UA}, timeout=60,
                                     allow_redirects=True)
                mb = int(head.headers.get("content-length") or 0) / 1e6
            except requests.RequestException as e:                # noqa: BLE001 - recorded
                out[key] = dict(a, read=False, checked_on=today,
                                why=f"the registry records no size and asking the server for one "
                                    f"did not complete: {type(e).__name__}")
                continue
            row_size_note = (f"the registry records no size for this archive; the server says "
                             f"{mb:.0f} MB")
            if mb > max_mb:
                out[key] = dict(a, read=False, checked_on=today, measured_mb=round(mb, 1),
                                why=f"{row_size_note}, above this pass's {max_mb:.0f} MB ceiling")
                continue
            if _free_mb() - mb < FREE_FLOOR_MB:
                out[key] = dict(a, read=False, checked_on=today, measured_mb=round(mb, 1),
                                why=f"{row_size_note}; taking it would cross the "
                                    f"{FREE_FLOOR_MB:.0f} MB floor")
                break
        n += 1
        zp = os.path.join(RAW_DIR, key)
        work = zp + ".d"
        row: dict = dict(a, checked_on=today)
        remote = None
        try:
            if in_place:
                remote = httpfile.HttpFile(a["url"], user_agent=UA)
                row.update({"fetched": True, "read_in_place": True,
                            "bytes": remote.size, "sha256": None,
                            "why_no_sha256": "the archive is read where it is published and never "
                                             "written here in full, so there is no local copy to "
                                             "checksum; the url and the byte count the server "
                                             "reports are what identify it"})
                if a.get("zipped_bytes") and int(a["zipped_bytes"]) != remote.size:
                    row["registry_byte_count_disagrees_with_the_server"] = {
                        "registry": int(a["zipped_bytes"]), "server": remote.size}
                opened = py7zr.SevenZipFile(remote)
            else:
                h = hashlib.sha256()
                got = 0
                with requests.get(a["url"], headers={"User-Agent": UA}, timeout=900,
                                  stream=True) as r:
                    if r.status_code != 200:
                        raise RuntimeError(f"the server answered HTTP {r.status_code}")
                    with open(zp, "wb") as fh:
                        for buf in r.iter_content(1 << 20):
                            fh.write(buf); h.update(buf); got += len(buf)
                row.update({"fetched": True, "read_in_place": False,
                            "bytes": got, "sha256": h.hexdigest()})
                opened = py7zr.SevenZipFile(zp, "r")

            with opened as z:
                infos = z.list()
                names = [i.filename.replace("\\", "/") for i in infos]
                sizes = {i.filename.replace("\\", "/"): int(i.uncompressed or 0) for i in infos}
                row["members"] = len(names)
                row["unpacked_mb_whole_archive"] = round(sum(sizes.values()) / 1e6, 1)
                rel, targets, folder = pick_members(names)
                if not rel:
                    row.update({"read": False,
                                "why": "no *_flow_props.csv inside — this archive does not carry "
                                       "a flow properties grid"})
                else:
                    take_mb = sum(sizes.get(t, 0) for t in targets) / 1e6
                    if take_mb > extract_mb:
                        row.update({"read": False,
                                    "why": f"the flow properties members are {take_mb:.0f} MB "
                                           f"unpacked, above this pass's "
                                           f"{extract_mb:.0f} MB extraction budget"})
                    elif _free_mb() - take_mb < FREE_FLOOR_MB:
                        row.update({"read": False,
                                    "why": f"{_free_mb():.0f} MB free; unpacking the "
                                           f"{take_mb:.0f} MB flow properties members would cross "
                                           f"the {FREE_FLOOR_MB:.0f} MB floor"})
                    else:
                        os.makedirs(work, exist_ok=True)
                        z.extract(path=work, targets=targets)
                        csv_path = os.path.join(work, rel)
                        if not os.path.exists(csv_path):
                            raise RuntimeError(f"extracted {rel} but it is not on disk")
                        row["source_in_archive"] = rel
                        row["unpacked_mb_taken"] = round(take_mb, 2)
                        row["members_taken"] = len(targets)
                        row.update(reduce_props(csv_path))
                        for t in sorted(targets):
                            base = t.rsplit("/", 1)[-1]
                            if base.lower() == "readme.txt":
                                row["readme"] = read_text(os.path.join(work, t))
                            elif base.lower().endswith("_fp_flags.txt"):
                                row["layer_type_flags"] = read_text(os.path.join(work, t))
                        row["read"] = True
        except Exception as e:                                   # noqa: BLE001 - recorded, not swallowed
            row.update({"read": False, "why": f"{type(e).__name__}: {e}"[:300]})
        finally:
            if remote is not None:
                row["http_requests"] = remote.requests_made
                row["http_mb_fetched"] = round(remote.bytes_fetched / 1e6, 1)
                remote.close()
            if os.path.exists(zp):
                os.remove(zp)
            _shutil.rmtree(work, ignore_errors=True)
            row["archive_retained"] = False
        out[key] = row

    read = [r for r in out.values() if r.get("read")]
    meta = {"built": _dt.date.today().isoformat(), "version": VERSION,
            "source": "TWDB GAM Properties archives on gw-models, as registered in "
                      "data/water/gam_models.json",
            "archives_listed": len(arts), "archives_read": len(read),
            "models_with_a_properties_archive": len({r["model"] for r in arts}),
            "active_cells_read": sum(r.get("active_cells") or 0 for r in read),
            "units": {"hydraulic_conductivity": "feet per day, along model rows (MODFLOW-96 HY)",
                      "cell_thickness": "feet, computed as top - bot on the model's own datum",
                      "storage_coefficients": "dimensionless (MODFLOW-96 Sf1 primary, Sf2 secondary)",
                      "vcont": "vertical hydraulic conductivity divided by the thickness from a "
                               "layer to the layer below, per foot per day"},
            "note": "THESE ARE MODEL INPUT PARAMETERS. Each value is what a calibrated "
                    "regional-scale model USES for a cell — it is NOT a measurement of the "
                    "aquifer, NOT a well's yield or specific capacity, NOT a permitted volume, "
                    "and NOT a finding that water is available or legally producible on any "
                    "parcel. Only active cells (ibound = 1) appear in the source files at all.",
            "the_geopackage_beside_each_csv_is_not_taken": "each archive ships the same rows as a "
                    "geopackage with geometry, several times the size. The cell's layer, row and "
                    "column are in the CSV and the grid geometry is already held per cell in "
                    "data/water/gam_grids.json, so the geometry is not fetched twice",
            "archives_are_not_kept": "each archive is deleted once its flow properties have been "
                                     "reduced; the url, byte count and sha256 in every row are "
                                     "what make it fetchable again",
            "free_mb_at_end": round(_free_mb())}
    storeio.write_json(OUT, {"meta": meta, "models": out})
    print(f"→ {OUT}: {len(read)} of {len(arts)} properties archives read, "
          f"{meta['active_cells_read']:,} active cells, "
          f"{meta['free_mb_at_end']} MB free")
    return {"meta": meta, "models": out}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--refetch", action="store_true")
    ap.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB,
                    help="ceiling for --download only; reading in place has none")
    ap.add_argument("--extract-mb", type=float, default=EXTRACT_BUDGET_MB,
                    help="ceiling on what one archive's members may unpack to")
    ap.add_argument("--download", action="store_true",
                    help="write the whole archive to disk first instead of reading it "
                         "where it is published")
    a = ap.parse_args(argv)
    if not a.build:
        ap.print_help()
        return 2
    build(a.limit, a.only, a.refetch, a.max_mb, in_place=not a.download,
          extract_mb=a.extract_mb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
