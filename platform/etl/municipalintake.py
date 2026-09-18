"""How peaked a water system's year is, read at render time from
data/water/municipal_intake.json (build_municipal_intake.py).

Every other water-use figure in this project is annual. This one is monthly, and
the ratio it makes — the peak month over the mean of the months that reported —
is the number that decides whether a utility has room in the month it is
tightest. Two systems with the same annual intake and peaking factors of 1.1 and
2.4 are in very different positions in July.

IT IS INTAKE, NOT CAPACITY. What a system took in is what its customers used
plus its losses. It is not what the system could have taken, and a peak month is
a record of demand, not a limit. The clause says so rather than letting a reader
turn a high peak into "no room" or a low one into "room".

AND A LATEST YEAR IS NOT A RECENT YEAR. The report's earliest latest-year is
1955: hundreds of entities stopped filing decades ago. Those records are kept —
the figures are real and dated — but this module REFUSES to describe a system
from a filing more than two years behind the newest in the report, and says when
it last filed instead.

REACHED THROUGH TWDB'S OWN CROSSWALK. The report is keyed by survey number and
carries no PWS code, so it reaches a parcel only through the survey-number-to-PWS
pairs TWDB publishes in its categorical report. No name is matched.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "municipal_intake.json")
# How far behind the report's newest year a filing may be and still be spoken
# for. Two years, because the survey is annual and the newest year is only
# finalised partway through the next one.
RECENT_YEARS = 2


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    if not os.path.exists(PATH):
        return {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    back = {pid: sn for sn, pid in (d.get("survey_no_to_pwsid") or {}).items()}
    return d, back


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def entity(pwsid) -> dict | None:
    d, back = _load()
    sn = back.get(str(pwsid or "").strip().upper())
    return (d.get("entities") or {}).get(sn) if sn else None


def is_recent(rec) -> bool:
    """Whether a record is current enough to describe a system.

    Written as an explicit None check because `behind or RECENT` is wrong: zero
    years behind is the most current a record can be, and `0 or 99` is 99. The
    builder made exactly that mistake and counted 47 current systems where there
    are 4,111.
    """
    b = (rec or {}).get("years_behind_the_newest_report")
    return b is not None and b <= RECENT_YEARS


def _gal(n) -> str:
    if n is None:
        return ""
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f} billion gallons"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.0f} million gallons"
    return f"{n:,.0f} gallons"


def clause(pwsid) -> str:
    """One system's month-by-month year, or why this module will not describe it."""
    rec = entity(pwsid)
    if not rec:
        return ""
    if not is_recent(rec):
        return (f"; TWDB's monthly intake report last carries this system in {rec['year']}, which is "
                f"too old to describe how its year runs now — the record is kept and dated, not used")
    pf, peak, month = rec.get("peaking_factor"), rec.get("peak_month_gallons"), rec.get("peak_month")
    if not pf or not month:
        return ""
    if pf <= 1.05:
        # A ratio of one is a flat year, and "1× its average" reads as a
        # rounding artefact rather than the finding it is.
        out = (f"; month by month in {rec['year']} its intake barely moved — the heaviest month, "
               f"{month}, was {_gal(peak)}, within five percent of its average month, so this system "
               f"has no summer peak to speak of")
    else:
        out = (f"; month by month in {rec['year']} its heaviest month was {month} at {_gal(peak)}, "
               f"{pf:g}× its average reporting month")
    if rec.get("months_reported", 0) < 12:
        out += (f" — over the {rec['months_reported']} months it filed, not twelve, so the ratio is "
                f"taken against those months and not against a twelfth of a year")
    if pf >= 2:
        # NAMED, NOT ASSUMED TO BE SUMMER. August is the commonest peak month by
        # a distance — 1,213 of the 4,111 recent systems — but 277 peak in
        # January and 725 in October, and calling every peak a summer would
        # describe those systems wrongly.
        out += (f". A month that heavy is the constraint a new load meets first, and it is "
                f"{month} for this system: the annual figure hides it entirely")
    return out + (". INTAKE, NOT CAPACITY — what the system took in is what its customers used plus "
                  "its losses, and a peak month records demand rather than a limit")
