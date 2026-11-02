"""What a surface-water right's holder REPORTED diverting, read at render time
from data/water/water_rights_use.json and rendered beside the right's terms on
the surface-water-rights line.

AUTHORIZED IS NOT USED, AND REPORTED IS NOT MEASURED. The rights store says
what a right allows; this says what its holder told TCEQ was taken, year by
year, in the annual Water Use Report -- self-reported, published through 2014
and no later. A year with no report received is a year with no report, never
a year of no use, and the clause counts the two apart. A report above the
authorized amount is published as recorded and named as the two things it
could be; nothing here decides which.
"""
from __future__ import annotations

import functools
import json
import os

import pwsconnections

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "water_rights_use.json")

TAIL = (" — REPORTED USE IS THE HOLDER'S OWN ANNUAL RETURN, NOT A MEASUREMENT AND NOT AN ENTITLEMENT; a year with no "
        "report received is not a year of no use, nothing after 2014 is published, and the right's use confers nothing "
        "on this parcel")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def right(number) -> dict | None:
    return (_load().get("rights") or {}).get(str(number or "").strip())


def _af(v) -> str:
    v = float(v)
    return f"{v:,.0f}" if v == int(v) or v >= 100 else f"{v:,.1f}"


def clause(number) -> str:
    """The reported-use record of one right, by its bare number, for the rights line."""
    if not _load():
        return ""
    rec = right(number)
    if rec is None:
        if number is None or str(number).strip() == "":
            return ""
        return ("; no water use report row for this right in TCEQ's published files (1906–2014) — it may post-date "
                "2014, or its reports may be in a watermaster's own accounting rather than these files; that is an "
                "absence of a published report, never a finding of no use")
    lat = rec.get("latest_report")
    out = "; reported use (TCEQ water use reports, self-reported by the holder, published through 2014): "
    n = rec["years_on_file"]
    out += f"{n} year{'s' if n != 1 else ''} on file {rec['first_year_on_file']}–{rec['last_year_on_file']}, "
    if not lat:
        return out + "none with a report received" + TAIL
    out += f"{rec['years_with_a_report']} with a report received"
    if rec.get("years_without_a_report"):
        out += f" and {rec['years_without_a_report']} without one"
    out += f"; the last report, for {lat['year']}, {_af(lat['diverted_af'])} acre-ft"
    auth = rec.get("authorized_af")
    sh = rec.get("share_of_authorized") or {}
    if auth and sh.get("latest") is not None:
        out += f" — {sh['latest'] * 100:.0f}% of the {_af(auth)} acre-ft authorized today"
    mr = rec.get("max_recent_report")
    if mr and mr["year"] != lat["year"]:
        out += f"; the most since {mr['window_from']} was {_af(mr['diverted_af'])} acre-ft in {mr['year']}"
    ml = rec.get("mean_of_last_reports") or {}
    if ml.get("n", 0) >= 2:
        out += f"; mean of the last {ml['n']} reports {_af(ml['diverted_af'])} acre-ft/yr ({ml['from']}–{ml['to']})"
    if rec.get("reported_over_twice_authorized"):
        out += (f". REPORTED MORE THAN TWICE THE AUTHORIZED DIVERSION, which is either a non-consumptive right "
                f"(cooling water reported as diverted against a consumptive authorization) or a reporting error, "
                f"published as recorded and not scaled")
    z = rec.get("reports_with_zero_diversion") or 0
    if z and z == rec["years_with_a_report"]:
        out += "; every report received was zero"
    elif z:
        out += f"; {z} of the reports were zero"
    sn = rec.get("twdb_survey_no")
    if sn:
        pws = pwsconnections.pwsid_for_survey(sn)
        out += f"; the holder files TWDB's water use survey as entity {sn} (TCEQ's own account column on the return)"
        if pws:
            out += (f", which TWDB's own SurveyNo↔PWS crosswalk ties to public water system {pws} — the utility "
                    f"evidence for that system is evidence about this right's holder")
    return out + TAIL
