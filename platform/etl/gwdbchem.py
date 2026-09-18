"""The rest of a GWDB well's chemistry panel, looked up at render time from
data/water/gwdb_chemistry.json by the state well number the evidence line
already cites.

The parcel pass stamps seven analytes. This adds the ones it never carried,
and two of them are the constituents TWDB measures MORE than any other:

    hardness   54,660 wells   whether the supply needs softening at all
    sulfate    56,358 wells   a 250 mg/L secondary standard, and the taste

then the salinity measure recorded more widely than TDS itself (specific
conductance), the two irrigation measures (sodium adsorption ratio, boron),
and sodium, iron, pH and alkalinity.

A CENSORED RESULT IS NEVER PRINTED AS A NUMBER. Where the laboratory reported
"<" the store carries a limit and no value, and this says "not found above the
laboratory's reporting limit of N" — never "N", and never "0". Two thirds of
everything GWDB holds on arsenic is of that kind, so the distinction is most of
the evidence, not an edge case.

AND IT IS ONE WELL. Everything here belongs to the numbered well, on its dates,
in its aquifer. It is never a test of the parcel being looked at.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "gwdb_chemistry.json")

# The parcel pass already stamps these, and the evidence line prints them from
# the stamped fields. Printing them again from the store would double every
# reading and could disagree with it if the two were built from different zips.
ALREADY_STAMPED = ("tds", "chloride", "nitrate_n", "arsenic", "fluoride")

# Order is the reader's order of interest, not the store's.
SHOW = (("hardness", "hardness"), ("sulfate", "sulfate"), ("conductance", "specific conductance"),
        ("sodium", "sodium"), ("sar", "sodium adsorption ratio"), ("boron", "boron"),
        ("iron", "iron"), ("ph", "pH"), ("alkalinity", "alkalinity"))

PRETTY_UNIT = {"ug/L": "µg/L", "uS/cm": "µS/cm", "ratio": "", "standard units": ""}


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


def panel(well) -> dict | None:
    """The well's analyte panel, with the well-level date and aquifer already
    pushed down onto each analyte that did not override them."""
    w = (_load().get("wells") or {}).get(str(well or "").strip())
    if not w:
        return None
    out = {}
    for a, rec in (w.get("a") or {}).items():
        r = dict(rec)
        r.setdefault("d", w.get("d"))
        r.setdefault("aq", w.get("aq"))
        out[a] = r
    return out


def _num(v) -> str:
    f = float(v)
    return f"{f:,.0f}" if abs(f) >= 100 or f == int(f) else f"{f:,.2f}".rstrip("0").rstrip(".")


def _unit(a: str) -> str:
    u = (meta().get("units_of") or {}).get(a, "")
    return PRETTY_UNIT.get(u, u)


def _phrase(a: str, label: str, rec: dict) -> str | None:
    u = _unit(a)
    if rec.get("nd"):
        # Reported absent with NO limit stated. Saying "0" here would invent a
        # cleanliness the laboratory never claimed.
        return f"{label} reported not detected, with no reporting limit stated"
    if rec.get("lt"):
        lim = rec.get("limit")
        if lim is None:
            return f"{label} not found, at an unstated reporting limit"
        return f"{label} not found above a reporting limit of {_num(lim)}{(' ' + u) if u else ''}"
    v = rec.get("v")
    if v is None:
        return None
    s = f"{label} {_num(v)}{(' ' + u) if u else ''}"
    if a == "hardness" and rec.get("class"):
        s += f" ({rec['class']} on the USGS scale, which is a naming convention and not a standard)"
    if rec.get("f"):
        s += f" [{rec['f']}]"
    return s


def clause(well, what: str = "the sampled well") -> str:
    """The analytes the parcel fields do not carry, as a trailing clause.

    Empty string where the well is unknown or adds nothing, so the caller can
    concatenate unconditionally.
    """
    p = panel(well)
    if not p:
        return ""
    parts, exceeded, dates = [], [], set()
    limits = meta().get("limits") or {}
    for a, label in SHOW:
        rec = p.get(a)
        if not rec:
            continue
        ph = _phrase(a, label, rec)
        if not ph:
            continue
        parts.append(ph)
        if rec.get("d"):
            dates.add(str(rec["d"])[:4])
        # Only a MEASURED value can exceed a standard. A reporting limit above
        # a standard says the laboratory could not have seen an exceedance, not
        # that there was one.
        v, lim = rec.get("v"), limits.get(a)
        if v is not None and lim:
            edge = lim.get("smcl") or lim.get("mcl")
            if edge and float(v) > float(edge):
                kind = "secondary standard (taste and appliances, not health)" if lim.get("kind") == "secondary" else "primary MCL (health-based)"
                exceeded.append(f"{label} is above the {_num(edge)} {kind}")
    if not parts:
        return ""
    s = f" The same sample at {what} also held " + "; ".join(parts)
    if dates:
        s += f" (sampled {', '.join(sorted(dates))})"
    s += "."
    if exceeded:
        s += " " + "; ".join(exceeded).capitalize() + "."
    return s
