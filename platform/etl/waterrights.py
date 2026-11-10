"""The terms of a surface-water right, looked up at render time by the
number the Water Rights Viewer gives its points (parcel.water_right_id:
"P4288", "C3795"), from data/water/water_rights.json (build_water_rights.py,
TCEQ's active and inactive workbooks with the owner column dropped).

The letter on the viewer's id is the instrument the point was mapped under
(P a permit, C a certificate of adjudication); the number is the water right
number, which is what joins. The workbook's own type list is what is said.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "water_rights.json")
TYPE_NAMES = {"WRPERM": "permit", "ADJ": "certificate of adjudication", "CF": "certified filing",
              "WRTP": "temporary permit", "WSC": "water supply contract", "CL": "claim"}
PRIO_CLASS = {"M": "municipal priority class (Rio Grande below Amistad)", "D": "domestic and livestock priority class (Rio Grande below Amistad)",
              "A": "priority class A (Rio Grande below Amistad)", "B": "priority class B (Rio Grande below Amistad)"}
_ID = re.compile(r"^\s*([A-Za-z]{0,2})\s*0*(\d+)\s*$")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "rights": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def number(right_id) -> str | None:
    """"P4288" → "4288"; "C03795" → "3795"; a bare number stays; anything else is None."""
    m = _ID.match(str(right_id or ""))
    return m.group(2) if m else None


def lookup(right_id) -> dict | None:
    n = number(right_id)
    if n is None:
        return None
    return (_load().get("rights") or {}).get(n)


def describe(right_id) -> dict:
    """{"found": bool, "number": str|None, "entry": dict|None, "vintage": str|None}."""
    e = lookup(right_id)
    return {"found": e is not None, "number": number(right_id), "entry": e, "vintage": meta().get("vintage")}


def type_words(types) -> str:
    return " and ".join(str(TYPE_NAMES.get(t, t.lower())) for t in (types or [])) or "water right"
