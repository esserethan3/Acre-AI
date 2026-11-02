"""A groundwater district's names as TWDB's GCD layer pairs them (data/overlays/gcd.geojson).

TWO NAMES FOR ONE DISTRICT, AND THE READERS WERE COMPARING THE WRONG ONE. designations_bulk stamps parcel.gcd from the
layer's SHORTNAM ("McMullen GCD", "Barton Springs/Edwards Aquifer CD"; two districts as "A / B"). The district stores
are keyed by the name on the district's own documents, which is the layer's DISTNAME in another case ("MCMULLEN
GROUNDWATER CONSERVATION DISTRICT"): 65 of the 71 districts in district_fees.json and 22 of the 25 in
district_fee_schedules.json match a DISTNAME, while 1 and 0 match a SHORTNAM (measured 2026-10-28). A reader that
compared parcel.gcd with its store's keys found nothing for a real parcel, and said nothing, which reads as "no fee".

TWO RULES, BOTH EXACT.
  1. The layer's own pairing: SHORTNAM and DISTNAME sit on the same row of the same layer, so pairing them is the
     layer's statement, never a name match.
  2. The suffixes SHORTNAM abbreviates, written out: "GCD" is "Groundwater Conservation District", "UWCD" is
     "Underground Water Conservation District", "C and R District" is "Conservation and Reclamation District", and "&"
     is "and" — the reading districtlevels.py and districtunits.py already apply. This settles the six districts whose
     documents name them differently from the layer's DISTNAME ("Panola County Groundwater Conservation District"
     beside the layer's "PANOLA COUNTY UNDERGROUND WATER CONSERVATION DISTRICT", with SHORTNAM "Panola County GCD").
A name that differs in any other word pairs with nothing: nothing here drops a word, takes a prefix or guesses.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "overlays", "gcd.geojson")
FIELDS = ("SHORTNAM", "DISTNAME")
_SUFFIX = ((re.compile(r"\bunderground water conservation district\b"), "uwcd"),
           (re.compile(r"\bgroundwater conservation district\b"), "gcd"),
           (re.compile(r"\bconservation and reclamation district\b"), "c and r district"))


def norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def canon(s) -> str:
    """The comparison key: lower case, "&" as "and", the three written-out suffixes as SHORTNAM abbreviates them,
    then letters and digits only."""
    t = " ".join(str(s or "").lower().replace("&", " and ").split())
    for rx, short in _SUFFIX:
        t = rx.sub(short, t)
    return norm(t)


@functools.lru_cache(maxsize=1)
def _pairs() -> dict:
    """{comparison key: every name the layer gives that district}, keyed under each of its names."""
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        feats = (json.load(fh) or {}).get("features") or []
    out: dict = {}
    for f in feats:
        p = f.get("properties") or {}
        names = {str(p.get(k) or "").strip() for k in FIELDS} - {""}
        for n in names:
            out.setdefault(canon(n), set()).update(names)
    return out


def reload() -> None:
    _pairs.cache_clear()


def names(district) -> list[str]:
    """The name as given, then the layer's other name for the same district — each district of an "A / B" stamp in
    turn. A district name holds a slash of its own ("Barton Springs/Edwards Aquifer CD"), so only a slash with spaces
    round it separates two districts."""
    out: list[str] = []
    s = str(district or "").strip()
    if not s or s.upper() == "NONE":
        return out
    for part in [s] + re.split(r"\s+/\s+", s):
        for n in [part] + sorted(_pairs().get(canon(part)) or ()):
            if n and n not in out:
                out.append(n)
    return out


def match(district, keys) -> str | None:
    """The first of `keys` that names this district under either rule, or None."""
    by: dict = {}
    for k in keys:
        by.setdefault(canon(k), k)
    for n in names(district):
        k = by.get(canon(n))
        if k is not None:
            return k
    return None
