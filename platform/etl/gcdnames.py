"""A groundwater district's names as the GCD layer pairs them (data/overlays/gcd.geojson, TCEQ's layer since 2026-11-06).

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

EARLIER NAMES, AND A SUCCESSOR (build_gcd_overlay.py). A district TCEQ now writes differently from the file the layer
replaced keeps its earlier names in FORMER_NAMES, and they pair as the row's own names do: "Garza County UWCD" in
district_rules.yaml still finds the district TCEQ calls "Garza County Underground & Fresh Water CD". A district whose
enabling act was replaced is not the same district: the one it replaced is in SUCCEEDS, which never pairs, so Starr
County GCD's rules (dissolved by HB 5320, 2025) are not read as the Starr County Drainage and Groundwater Conservation
District's. succeeds() returns that record for the line to say.
"""
from __future__ import annotations

import functools
import os
import re

import packedrows

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "overlays", "gcd.geojson")
FIELDS = ("SHORTNAM", "DISTNAME")
# The Priority Groundwater Management Areas by the names TCEQ's own page and its report to the 89th Legislature
# (SFR-053/24) give them, read 2026-12-30 (sources/state/tceq-groundwater-management-areas-2026-12-30.excerpt.txt).
# The layer (data/overlays/pgma.geojson, 2009) writes "Regan, Upton, Midland County PGMA" and "Central Texas Trinity
# Aquifer Aquifer"; the stamp (parcel.pgma) keeps the layer's words, a sentence uses these. By _area_key().
PGMA_NAMES = {
    "briscoe swisher hale": "Briscoe, Hale and Swisher Counties PGMA",
    "central texas trinity": "Central Texas Trinity Aquifer PGMA",
    "dallam": "Dallam County PGMA",
    "el paso": "El Paso County PGMA",
    "hill country": "Hill Country PGMA",
    "north central trinity woodbine": "North-Central Texas Trinity and Woodbine Aquifers PGMA",
    "regan upton midland": "Reagan, Upton and Midland Counties PGMA"}
FORMER = "FORMER_NAMES"                                     # build_gcd_overlay.py: earlier names of the same district
SUCCEEDS = "SUCCEEDS"                                      # ...and the district an enabling act replaced: never paired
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
def _rows() -> list[dict]:
    return packedrows.properties(PATH) if os.path.exists(PATH) else []


@functools.lru_cache(maxsize=1)
def _pairs() -> dict:
    """{comparison key: every name the layer gives that district}, keyed under each of its names: the row's SHORTNAM
    and DISTNAME and any FORMER_NAMES, never a SUCCEEDS name."""
    out: dict = {}
    for p in _rows():
        names = ({str(p.get(k) or "").strip() for k in FIELDS} | {str(n).strip() for n in (p.get(FORMER) or [])}) - {""}
        for n in names:
            out.setdefault(canon(n), set()).update(names)
    return out


@functools.lru_cache(maxsize=1)
def _legal() -> dict:
    """{comparison key of every name _pairs() takes: the DISTNAME of its row}."""
    return {canon(n): str(p["DISTNAME"]).strip() for p in _rows() if str(p.get("DISTNAME") or "").strip()
            for n in [p.get(k) for k in FIELDS] + list(p.get(FORMER) or []) if str(n or "").strip()}


def reload() -> None:
    _rows.cache_clear()
    _pairs.cache_clear()
    _legal.cache_clear()


def succeeds(district) -> dict | None:
    """The district this one succeeded where an enabling act replaced it — {names, enabling_act, established} with the
    successor's own SHORTNAM, DISTNAME, ENABLACT and EST_DATE — or None."""
    keys = {canon(n) for n in names(district)}
    for p in _rows():
        s = p.get(SUCCEEDS)
        if isinstance(s, dict) and keys & {canon(p.get(k)) for k in FIELDS}:
            return dict(s, successor=p.get("SHORTNAM"), successor_name=p.get("DISTNAME"),
                        successor_act=p.get("ENABLACT"), successor_established=p.get("EST_DATE"))
    return None


def succeeded_by(district) -> dict | None:
    """For a district an enabling act replaced (a name only in a SUCCEEDS record, as a parcel stamped before the change
    carries it): the same record as succeeds() gives its successor, or None."""
    key = canon(district)
    if not key or any(key == canon(p.get(k)) for p in _rows() for k in FIELDS):
        return None
    for p in _rows():
        s = p.get(SUCCEEDS)
        if isinstance(s, dict) and key in {canon(n) for n in s.get("names") or []}:
            return dict(s, successor=p.get("SHORTNAM"), successor_name=p.get("DISTNAME"),
                        successor_act=p.get("ENABLACT"), successor_established=p.get("EST_DATE"))
    return None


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


def stamped(stamp) -> list[str] | None:
    """Every district a parcel's stamp names (parcel.gcd, "A / B"), by its legal name as a sentence writes it. [] for
    "NONE", the pass's answer that the parcel's centre lies outside them all. None without a stamp, and where a part of
    it is no name on the layer (a district an enabling act replaced, say): to leave that one out would say that it does
    not reach the parcel."""
    s = str(stamp or "").strip()
    if not s:
        return None
    if s.upper() == "NONE":
        return []
    legal = _legal()
    found = [legal.get(canon(part)) for part in ([s] if canon(s) in legal else re.split(r"\s+/\s+", s))]
    return sorted({spelled(n) for n in found if n}) if all(found) else None


def spelled(legal_name: str) -> str:
    """The layer's capitals as a sentence writes a name: "McMullen Groundwater Conservation District"."""
    t = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m.group(1).upper(), " ".join(str(legal_name or "").split()).title())
    return re.sub(r"(?<=\s)(And|Of|The)(?=\s)", lambda m: m.group(1).lower(), t)


def _area_key(name) -> str:
    """The layer's PGMA_NAME and PGMA_SHORT under one key: small letters, without what both do not hold."""
    return " ".join(w for w in re.findall(r"[a-z]+", str(name or "").lower())
                    if w not in ("pgma", "county", "aquifer"))


def pgma_name(stamp) -> str:
    """A management area's stamp ("A / B" where two reach the point) by the name the State gives it; a name that is
    none of the seven as it stands, its runs of spaces closed."""
    return " and ".join(PGMA_NAMES.get(_area_key(p), " ".join(p.split()))
                        for p in re.split(r"\s+/\s+", str(stamp or "").strip()) if p)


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
