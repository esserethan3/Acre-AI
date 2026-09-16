"""A GWDB well's construction, looked up at render time from
data/water/gwdb_construction.json (build_gwdb_construction.py) by the
state well number the evidence line already cites: its screened or open
intervals, the depth blank casing reaches, diameter and material.

How one well was built as reported to TWDB — not the aquifer's thickness,
not where water stands, not how a new well should be built. The clause
says so.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "gwdb_construction.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "wells": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def construction(well) -> dict | None:
    w = str(well or "").strip()
    if not w:
        return None
    return (_load().get("wells") or {}).get(w) or (_load().get("wells") or {}).get(w.zfill(7))


def _spans(iv: list) -> str:
    return ", ".join(f"{a:,}–{b:,} ft" + (f" ({k})" if len(x) > 2 and (k := x[2]) != "screen" else "") for x in iv for a, b in [x[:2]])


def clause(well, what: str = "that well") -> str:
    """'; that well is screened 125–470 ft with blank casing to 125 ft, 16-in steel (GWDB construction record) — how the well was built, not the aquifer's thickness'; '' without a record."""
    c = construction(well)
    if not c:
        return ""
    bits = []
    if c.get("open"):
        kinds = {x[2] for x in c["open"]}
        lead = "screened" if kinds == {"screen"} else "open to the formation" if kinds == {"open hole"} else "perforated" if kinds == {"perforated"} else "screened or open"
        bits.append(f"{lead} {_spans(c['open'])}")
    if c.get("blank_to") is not None:
        bits.append(f"blank casing to {c['blank_to']:,} ft")
    if c.get("diameter_in") is not None:
        bits.append(f"{c['diameter_in']:g}-in" + (f" {c['material']}" if c.get("material") else ""))
    if c.get("filter"):
        bits.append("gravel pack " + ", ".join(f"{a:,}–{b:,} ft" for a, b in c["filter"]))
    if c.get("bore_to") is not None and not c.get("open"):
        bits.append(f"bore to {c['bore_to']:,} ft")
    if not bits:
        return ""
    return f"; {what} is " + ", ".join(bits) + " (GWDB construction record) — how the well was built, not the aquifer's thickness or where water stands"
