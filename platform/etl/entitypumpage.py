"""Who reported pumping groundwater in a county, from TWDB's Water Use Survey
(data/water/entity_pumpage.json, build_entity_pumpage.py), looked up at render
time from parcel.county and the parcel's aquifer names.

The county pumpage line beside this one (gwpumpage.py) says HOW MUCH was pumped
from an aquifer in a county. This one says HOW MANY PARTIES reported it and how
concentrated they are — whether a county's groundwater is drawn by one large
reporter or spread across many. For a buyer that is a different question from
volume: it is who else is already drawing on the same aquifer.

WHAT THIS IS NOT. Reported pumpage is what a surveyed entity said it pumped. It
is not a permit, not a water right, not modelled demand, not available capacity,
and not what remains in the aquifer. Pumpage is located where the water was
PUMPED, not where it was used or sold. And the survey's own identifier —
SurveyNo — is not a TCEQ public water system number. What IS held is TWDB's
own pairing of the two, taken from water-use-survey rows that carry both a
survey number and a TCEQ PWS code (build_pws_connections.py → the crosswalk in
data/water/pws_connections.json): one-to-one pairs only, conflicts published
and excluded, each formed id checked against the SDWIS inventory. That pairing
resolves about half the reporting entities and three-quarters of the surveyed
volume, so a reporter can be SAID to be a public water system by its PWS id;
a reporter it does not pair is unpaired, not thereby "not a system".

NON-SURVEYED ESTIMATES ARE KEPT APART. Rows carrying SurveyNo 0000000 are
TWDB's own estimate for pumping it did not survey. They are real volume and are
reported as such, but they are never counted as a reporting entity, because
doing so would invent parties that never filed anything.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "entity_pumpage.json")
XW_PATH = os.path.join(ROOT, "data", "water", "pws_connections.json")
NON_SURVEYED = "0000000"
GAL_PER_AF = 325851.0
# The parcel's aquifer spellings (designations_bulk / gwcontext_bulk) → the
# survey's, which suffixes " AQUIFER" and uses its own hyphenation.
_NORM = re.compile(r"[^a-z]+")


def _k(s) -> str:
    return _NORM.sub("", str(s or "").lower()).replace("aquifer", "")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


@functools.lru_cache(maxsize=1)
def _xw() -> dict:
    """SurveyNo → pwsid, TWDB's own one-to-one pairing; {} when not held."""
    if not os.path.exists(XW_PATH):
        return {}
    with open(XW_PATH, encoding="utf-8") as fh:
        return ((json.load(fh) or {}).get("crosswalk") or {}).get("survey_no_to_pwsid") or {}


def reload() -> None:
    _load.cache_clear()
    _xw.cache_clear()


def meta() -> dict:
    return (_load().get("meta") or {})


def _county(name):
    c = (_load().get("counties") or {})
    if name in c:
        return c[name]
    want = _k(name)
    for k, v in c.items():
        if _k(k) == want:
            return v
    return None


def af(gal) -> str:
    """Gallons to acre-feet, as the line prints it. The store's unit is gallons."""
    try:
        v = float(gal) / GAL_PER_AF
    except (TypeError, ValueError):
        return "?"
    if v >= 100:
        return f"{v:,.0f} af"
    if v >= 1:
        return f"{v:,.1f} af"
    return f"{v:,.2f} af"


def summary(county, aquifers=None) -> dict | None:
    """The latest surveyed year in this county, and who reported it."""
    rows = _county(county)
    if not rows:
        return None
    doc = _load()
    codes = doc.get("codes") or {}
    fields = (doc.get("meta") or {}).get("row_fields") or []
    try:
        iy, isn, iaq, iw, ig = (fields.index("year"), fields.index("survey_no"),
                                fields.index("aquifer"), fields.index("wells"),
                                fields.index("gallons"))
    except ValueError:
        return None
    aqs = codes.get("aquifer") or []
    years = sorted({r[iy] for r in rows if r[iy] is not None})
    if not years:
        return None
    last = years[-1]
    cur = [r for r in rows if r[iy] == last]
    surveyed = [r for r in cur if str(r[isn]) != NON_SURVEYED]
    nonsurv = [r for r in cur if str(r[isn]) == NON_SURVEYED]

    by_entity: dict[str, float] = {}
    for r in surveyed:
        by_entity[str(r[isn])] = by_entity.get(str(r[isn]), 0.0) + (r[ig] or 0)
    total_surv = sum(by_entity.values())
    total_non = sum((r[ig] or 0) for r in nonsurv)
    top_sn, top_gal = (max(by_entity.items(), key=lambda kv: kv[1])
                       if by_entity else (None, 0.0))
    ents = (doc.get("entities") or {})
    top_name = None
    if top_sn:
        names = (ents.get(top_sn) or {}).get("names") or []
        top_name = names[0] if names else None

    # The aquifer match is computed over SURVEYED rows only, so it sits on the
    # same basis as the entity count and the surveyed total beside it. Mixing
    # the non-surveyed estimate in here produced an aquifer figure larger than
    # the total it was quoted against — Midland read "2,901 af surveyed" and
    # "19,960 af from your aquifer" in one breath. The non-surveyed volume is
    # reported in its own sentence instead.
    want = {_k(a) for a in re.split(r"[/,]", str(aquifers or "")) if _k(a)}
    mine = 0.0
    if want:
        for r in surveyed:
            nm = aqs[r[iaq]] if isinstance(r[iaq], int) and 0 <= r[iaq] < len(aqs) else ""
            if _k(nm) in want:
                mine += (r[ig] or 0)
    wells = sum((r[iw] or 0) for r in surveyed)
    # Which reporters TWDB's own pairing says are public water systems. The
    # pairing is one-to-one and checked; an unpaired reporter is only unpaired.
    xw = _xw()
    pws_ents = {sn: xw[sn] for sn in by_entity if sn in xw}
    pws_gal = sum(by_entity[sn] for sn in pws_ents)
    return {
        "county": county, "year": last, "first_year": years[0],
        "entities": len(by_entity), "surveyed_gallons": total_surv,
        "non_surveyed_gallons": total_non, "non_surveyed_rows": len(nonsurv),
        "top_survey_no": top_sn, "top_name": top_name, "top_gallons": top_gal,
        "top_share": (top_gal / total_surv) if total_surv else None,
        "top_pwsid": xw.get(top_sn) if top_sn else None,
        "wells_reported": wells,
        "matched_aquifer_gallons": mine if want else None,
        "pws_paired_entities": len(pws_ents),
        "pws_paired_gallons": pws_gal,
        "pws_paired_share": (pws_gal / total_surv) if total_surv else None,
        "pairing_held": bool(xw),
    }


def line(county, aquifers=None) -> str | None:
    s = summary(county, aquifers)
    if not s:
        return None
    m = meta()
    bits = [f"**Who reported pumping it ({s['year']}, TWDB Water Use Survey)**: "
            f"{s['entities']:,} surveyed "
            f"{'entity' if s['entities'] == 1 else 'entities'} reported pumping "
            f"{af(s['surveyed_gallons'])} of groundwater in {s['county']} County"]
    if s["wells_reported"]:
        bits.append(f"across {s['wells_reported']:,} reported well"
                    f"{'' if s['wells_reported'] == 1 else 's'}")
    out = ", ".join(bits) + "."
    if s["top_name"] and s["top_share"] is not None:
        out += (f" The largest single reporter is {s['top_name']} at "
                f"{af(s['top_gallons'])}, {s['top_share'] * 100:.0f}% of the surveyed total"
                + (f" — a public water system, PWS {s['top_pwsid']}, by TWDB's own pairing of survey "
                   f"number to PWS id" if s.get("top_pwsid") else "") + ".")
    if s["matched_aquifer_gallons"] is not None:
        out += (f" {af(s['matched_aquifer_gallons'])} of that surveyed total came from the "
                f"aquifer mapped under this parcel.")
    if s["non_surveyed_rows"]:
        out += (f" A further {af(s['non_surveyed_gallons'])} is TWDB's own NON-SURVEYED "
                f"ESTIMATE ({s['non_surveyed_rows']:,} "
                f"{'row' if s['non_surveyed_rows'] == 1 else 'rows'}) for pumping it did not "
                f"survey — real volume, but nobody filed it, so it is not counted as a reporter.")
    out += (f" Reported since {s['first_year']}. Volumes are the survey's own, in gallons, "
            f"shown here as acre-feet. This is where water was PUMPED, not where it was used "
            f"or sold, and it is a report of withdrawal — not a permit, not a water right, not "
            f"modelled demand, not available capacity, and not what remains in the aquifer.")
    if s.get("pairing_held"):
        k, n = s["pws_paired_entities"], s["entities"]
        if n == 1:
            # one reporter: "the one reporter is", never "1 of the 1 reporter is"
            pair = ("the one reporter is a public water system" if k == 1
                    else "the one reporter is not paired with a public water system")
        else:
            pair = (f"{k:,} of the {n:,} reporters "
                    + ("is a public water system" if k == 1 else "are public water systems"))
        if k or n > 1:              # a lone reporter left unpaired has no paired share to state
            pair += f", reporting {(s['pws_paired_share'] or 0) * 100:.0f}% of the surveyed volume"
        out += (f" The survey's SurveyNo is not a TCEQ public water system number; the pairing used "
                f"here is TWDB's own, from survey rows that carry both identifiers, one-to-one only "
                f"with conflicts excluded (pws_connections.json). By it, {pair}; a reporter "
                f"it does not pair is unpaired, not thereby not a system.")
    else:
        out += (" The survey's SurveyNo is not a TCEQ public water system number and no "
                "authoritative crosswalk is held, so none of this is joined to a PWS.")
    return out
