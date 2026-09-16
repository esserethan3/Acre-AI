"""What TWDB publishes for a groundwater availability model, read at render
time from data/water/gam_models.json (built by build_gam_registry.py).

Keyed by TWDB's own model code. The store joins the boundary layer to the
download table on that code, or on the model page the boundary layer itself
names; where neither holds, the boundary is recorded unjoined and this module
returns nothing for it rather than reaching for a near-enough model.

Nothing here is model output. It says which model covers a place and what
evidence TWDB publishes for it. TWDB's own words on that evidence — "developed
for regional scale use only, and should not be used for local scale or
individual site locations" — are carried with it, because they govern every
number in every file it names.
"""
from __future__ import annotations

import functools
import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                    "data", "water", "gam_models.json")
GB = 1024 ** 3
MB = 1024 ** 2
# The download table's own columns, in the order a reader wants them. One
# label needs pulling out of its column: TWDB files its 24 "GAM Properties"
# archives under Model Grid, and calling one of those a model grid in a
# sentence someone reads would be wrong in a small way that costs nothing to
# avoid. The store keeps both the column and the label as published.
BY_LABEL = {"gam properties": ("properties archive", "properties archives")}
KINDS = (("report", "report", "reports"), ("model_files", "model file set", "model file sets"),
         ("geodatabase", "geodatabase", "geodatabases"), ("model_grid", "model grid", "model grids"),
         ("other_data", "further dataset", "further datasets"))


@functools.lru_cache(maxsize=1)
def _store() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _store.cache_clear()
    by_code.cache_clear()


def meta() -> dict:
    return (_store() or {}).get("meta") or {}


@functools.lru_cache(maxsize=1)
def by_code() -> dict:
    """{boundary code: model record}. A model reachable from several boundary
    codes appears under each — the codes are the boundary layer's, the record
    is the download table's."""
    out = {}
    for m in (_store() or {}).get("models") or []:
        for b in m.get("boundaries") or []:
            c = str(b.get("boundary_code") or "").lower()
            if c:
                out[c] = m
    return out


def model(code: str) -> dict | None:
    return by_code().get(str(code or "").lower()) or None


def _size(n: int | None) -> str:
    if not n:
        return ""
    return f"{n / GB:,.1f} GB" if n >= GB else f"{n / MB:,.0f} MB"


def published(code: str) -> str:
    """"4 reports, a model file set and a geodatabase (2.3 GB compressed)", or ""."""
    m = model(code)
    if not m:
        return ""
    arts = m.get("artifacts") or []
    if not arts:
        return ""
    def _labelled(a: dict) -> tuple | None:
        return BY_LABEL.get(str(a.get("label") or "").strip().lower())

    bits = []
    for col, one, many in KINDS:
        n = sum(1 for a in arts if a.get("column") == col and not _labelled(a))
        if n == 1:
            bits.append(f"a {one}")
        elif n > 1:
            bits.append(f"{n} {many}")
    for one, many in dict.fromkeys(BY_LABEL.values()):
        n = sum(1 for a in arts if _labelled(a) == (one, many))
        if n == 1:
            bits.append(f"a {one}")
        elif n > 1:
            bits.append(f"{n} {many}")
    if not bits:
        return ""
    listed = ", ".join(bits[:-1]) + (" and " + bits[-1] if len(bits) > 1 else "")
    z = sum(a.get("zipped_bytes") or 0 for a in arts)
    sized = sum(1 for a in arts if a.get("zipped_bytes"))
    tail = ""
    if z and sized:
        tail = (f" ({_size(z)} compressed"
                + ("" if sized == len(arts) else f", across the {sized} of {len(arts)} TWDB gives a size for") + ")")
    return listed + tail


def clause(code: str) -> str:
    """The published-evidence clause for a site line, or ""."""
    m = model(code)
    if not m:
        return ""
    what = published(code)
    if not what:
        return ""
    return (f"; TWDB publishes that model as {what} and states the modelling data "
            "“were developed for regional scale use only, and should not be used for local scale or individual "
            "site locations”")
