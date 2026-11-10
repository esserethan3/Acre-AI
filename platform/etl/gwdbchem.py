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

A SECOND TIER, because the panel was never the sample. The database holds 688
parameters and the fourteen above are fourteen of them. These are added: the
rest of the major-ion analysis (calcium, magnesium, potassium, bicarbonate,
carbonate), what the water would do to equipment (silica, strontium, lithium,
temperature), the health-based limits not already carried (barium, selenium,
chromium, manganese, nitrite, ammonia, lead, copper, vanadium) and percent
sodium beside the SAR. After both tiers the well still says how many OTHER
constituents TWDB holds for it, so the list cannot be mistaken for the sample.

TWO THINGS THE SOURCE DOES THAT THE CLAUSE HAS TO SAY OUT LOUD.

First, it sometimes disagrees with itself. Well 0764914's barium runs 268-453
ug/L over fifteen samples and its most recent row reads 0.4655, which looks
like milligrams in a microgram column. The value is printed as published, with
that well's own median beside it, and nothing is multiplied or dropped: 379
records carry that flag, concentrated in the trace metals. A flagged value is
also never called an exceedance, because "above the limit" asserted off a
number the well's own other samples deny is the worst kind of false finding.

Second, some published reporting limits are implausibly small -- 6,239 of the
395,245 censored ug/L rows state a limit below 0.01 ug/L. They are printed as
the limits they are, at full precision, rather than rounded to "0", which is
what the old two-decimal formatter did to them.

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

# Order is the reader's order of interest, not the store's. Three groups,
# because they answer three different questions and running them together makes
# a list nobody finishes reading.
SHOW = (("hardness", "hardness"), ("sulfate", "sulfate"), ("conductance", "specific conductance"),
        ("sodium", "sodium"), ("sar", "sodium adsorption ratio"), ("boron", "boron"),
        ("iron", "iron"), ("ph", "pH"), ("alkalinity", "alkalinity"))

# What the water IS, and what it will do to equipment. Silica is here because it
# fouls reverse-osmosis membranes and concentrates in cooling towers, which is
# the constraint that decides whether a supply can serve a cooling load at all.
SHOW_MAKEUP = (("calcium", "calcium"), ("magnesium", "magnesium"), ("potassium", "potassium"),
               ("bicarbonate", "bicarbonate"), ("carbonate", "carbonate"), ("silica", "silica"),
               ("strontium", "strontium"), ("lithium", "lithium"), ("temperature", "temperature"),
               ("percent_sodium", "sodium as a percentage of cations"))

# Measured against a health-based limit. Most of these are non-detects at most
# wells, and saying so is the finding -- "looked for and not found above N" is
# evidence, and it is the evidence a reader is least likely to assume.
SHOW_HEALTH = (("barium", "barium"), ("selenium", "selenium"), ("chromium", "chromium"),
               ("manganese", "manganese"), ("nitrite_n", "nitrite as N"), ("ammonia_n", "ammonia as N"),
               ("lead", "lead"), ("copper", "copper"), ("vanadium", "vanadium"))

PRETTY_UNIT = {"ug/L": "µg/L", "uS/cm": "µS/cm", "ratio": "", "standard units": "",
               "degrees C": "°C", "percent": "%"}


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
    """A number the reader can act on, INCLUDING the small ones.

    The two-decimal rule this used to end with printed a copper result of
    0.0021 ug/L as "0" and a chromium reporting limit of 0.0004 as "0" -- so a
    trace measurement read as an absolute absence, and a reporting limit read as
    a limit of nothing, which is the exact confusion this module exists to
    prevent, produced by its own formatter rather than by its data. Below 1 the
    value is shown to two significant figures instead, so a small number stays a
    small number and only a real zero prints as "0".
    """
    f = float(v)
    if f == 0:
        return "0"
    a = abs(f)
    if a >= 100 or f == int(f):
        return f"{f:,.0f}"
    if a >= 1:
        return f"{f:,.2f}".rstrip("0").rstrip(".")
    import math
    places = max(2, 1 - int(math.floor(math.log10(a))))
    return f"{f:.{places}f}".rstrip("0").rstrip(".")


def _unit(a: str) -> str:
    u = (meta().get("units_of") or {}).get(a, "")
    return str(PRETTY_UNIT.get(u, u))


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
    if float(v) == 0:
        # A MEASURED ZERO IS NOT A NON-DETECT, and at a glance they read alike.
        # 54,955 records carry one; most are carbonate, where zero is ordinary
        # chemistry below about pH 8.3 rather than a laboratory finding nothing.
        s += " (a measured zero, not a non-detect)"
    if a == "hardness" and rec.get("class"):
        s += f" ({rec['class']} on the USGS scale, which is a naming convention and not a standard)"
    if rec.get("f"):
        s += f" [{rec['f']}]"
    odd = rec.get("odd")
    if odd:
        # The source disagrees with itself and neither number is corrected here.
        med, n = odd[0], odd[1]
        s += (f" — but that reading is far off this same well's other {n} samples, whose median is "
              f"{_num(med)}{(' ' + u) if u else ''}; both are as TWDB publishes them and neither is adjusted")
    return s


def _standards(lim: dict) -> list:
    """Every stated threshold for an analyte, each paired with what it IS.

    The first version of this picked `smcl or mcl` for the number and then took
    the WORDING from the analyte's "kind", so copper -- which has a secondary
    standard of 1,000 and a Lead and Copper Rule action level -- would have
    printed its taste-and-staining threshold under the words "primary MCL
    (health-based)". Threshold and description now travel together and cannot
    come apart. An action level is deliberately not in this list: see below.
    """
    out = []
    if lim.get("mcl") is not None:
        out.append((float(lim["mcl"]), "primary MCL (health-based)"))
    if lim.get("smcl") is not None:
        out.append((float(lim["smcl"]), "secondary standard (taste and appliances, not health)"))
    return out


def _group(p: dict, show, dates: set, exceeded: list, context: list) -> list:
    limits = meta().get("limits") or {}
    parts = []
    for a, label in show:
        rec = p.get(a)
        if not rec:
            continue
        ph = _phrase(a, label, rec)
        if not ph:
            continue
        parts.append(ph)
        if rec.get("d"):
            dates.add(str(rec["d"])[:4])
        v, lim = rec.get("v"), limits.get(a)
        if v is None or not lim:
            continue
        # ONLY A MEASURED VALUE CAN EXCEED A STANDARD. A reporting limit above a
        # standard says the laboratory could not have seen an exceedance -- not
        # that there was one -- so this reads rec["v"], which a censored result
        # does not have. A value flagged as disagreeing with its own well is not
        # called an exceedance either: the source contradicts itself there, and
        # "above the limit" asserted off a number the well's other samples deny
        # would be the worst kind of false finding.
        if rec.get("odd"):
            continue
        for edge, what_it_is in _standards(lim):
            if float(v) > edge:
                exceeded.append(f"{label} is above the {_num(edge)} {what_it_is}")
        # AN ACTION LEVEL IS NOT A LIMIT ON THIS SAMPLE. Lead's 15 µg/L and
        # copper's 1,300 µg/L are measured at a consumer's tap, after treatment
        # and after the water has stood in a building's plumbing, and a system
        # exceeds one when more than a tenth of its sampled taps are above it.
        # A raw well sample cannot exceed that, so it is never put in the
        # exceedance list -- it is offered as context and labelled as such.
        al = lim.get("action_level")
        if al is not None and float(v) > float(al):
            context.append(
                f"{label} at {_num(v)} is above the {_num(al)} µg/L Lead and Copper Rule ACTION LEVEL, which is "
                "measured at a treated tap and not at a well — this is context for treatment, not an exceedance")
    return parts


def clause(well, what: str = "the sampled well") -> str:
    """The analytes the parcel fields do not carry, as a trailing clause.

    Empty string where the well is unknown or adds nothing, so the caller can
    concatenate unconditionally.
    """
    p = panel(well)
    if not p:
        return ""
    dates: set = set()
    exceeded: list = []
    context: list = []
    main = _group(p, SHOW, dates, exceeded, context)
    makeup = _group(p, SHOW_MAKEUP, dates, exceeded, context)
    health = _group(p, SHOW_HEALTH, dates, exceeded, context)
    if not (main or makeup or health):
        return ""
    bits = []
    if main:
        bits.append("The same sample at " + what + " also held " + "; ".join(main))
    if makeup:
        bits.append("Its make-up and what it would do to equipment: " + "; ".join(makeup))
    if health:
        bits.append("Measured against health-based limits: " + "; ".join(health))
    s = " " + ". ".join(bits)
    if dates:
        s += f" (sampled {', '.join(sorted(dates))})"
    s += "."
    if exceeded:
        s += " " + "; ".join(exceeded).capitalize() + "."
    if context:
        s += " " + " ".join(c[0].upper() + c[1:] + "." for c in context)
    # WHAT IS STILL NOT SHOWN. The two tiers name 47 of the database's 688
    # parameter codes, so a reader who sees this list could reasonably conclude
    # it is the whole sample. It is not, and the well itself says how much more
    # there is.
    w = (_load().get("wells") or {}).get(str(well or "").strip()) or {}
    o = w.get("o")
    if o and o[0]:
        s += (f" TWDB also holds results for {o[0]:,} other constituents at this well "
              f"({o[1]:,} results), which are not shown here.")
    return s
