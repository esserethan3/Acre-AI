"""The terms of a surface-water right, looked up at render time by the id
the Water Rights Viewer gives its points (parcel.water_right_id: "P4288",
"C3795"), from data/water/water_rights.json (build_water_rights.py, TCEQ's
active and inactive workbooks with the owner column dropped).

The letter is part of the name. It is the instrument (P a permit, C a
certificate of adjudication), and each instrument has its own series of
numbers: P5452 and C5452 are two rights on two rivers. An id without its
letter names no right.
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
_ID = re.compile(r"^\s*([A-Za-z]{1,4})\s*0*(\d+)\s*$")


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


def key(right_id) -> str | None:
    """The right's key in the store: "P4288" as it is, "C03795" → "C3795", "p13234" → "P13234"; else None."""
    m = _ID.match(str(right_id or ""))
    return m.group(1).upper() + m.group(2) if m else None


def lookup(right_id) -> dict | None:
    return (_load().get("rights") or {}).get(key(right_id) or "")


def describe(right_id) -> dict:
    """{"found": bool, "key": str|None, "entry": dict|None, "vintage": str|None}."""
    e = lookup(right_id)
    return {"found": e is not None, "key": key(right_id), "entry": e, "vintage": meta().get("vintage")}


def type_words(instrument) -> str:
    return TYPE_NAMES.get(instrument, "water right")
