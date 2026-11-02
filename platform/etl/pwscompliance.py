"""What a public water system was CITED for, and what it was told to fix, read
at render time from data/water/pws_compliance.json: every violation SDWIS
holds against the system with its category, whether EPA classes it as
health-based, the contaminant or rule, the period and whether it was returned
to compliance; and the milestones it reached -- the corrective action after a
sanitary survey's significant deficiency, fecal-indicator actions, coliform
assessment triggers, corrosion control, lead service line replacement.

A VIOLATION IS A RECORD, NOT A MEASUREMENT. It says the system failed to do or
exceeded something in a period. A monitoring or reporting violation means a
sample or a report was missed, not that the water was unsafe, and the clause
never sums it with an MCL exceedance. "Open in the record" means SDWIS holds no
recorded return-to-compliance date; the status word beside it is EPA's own, and
EPA's calculated date from the archive is printed beside that when it exists.

THE MEASURE BEHIND AN EXCEEDANCE. An MCL or MRDL violation carries, where the
archive records one, the compliance value SDWIS held for that period -- a
running annual average for disinfection by-products, a sample result for most
others -- printed verbatim with its unit and the federal level, and "N x the
level" only when the two units are the same. A count-based coliform level, a
blank unit or a unit that differs from the level's is printed as recorded with
the reason no ratio is given; nothing is converted. It is the system's own
figure at its own sampling points, never a measurement at the parcel.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_compliance.json")

TAIL = (". A VIOLATION IS A RECORD OF WHAT THE SYSTEM FAILED TO DO OR EXCEEDED IN A PERIOD, NOT A MEASUREMENT OF "
        "TODAY'S WATER — a monitoring or reporting violation means a sample or a report was missed, not that the "
        "water was unsafe; a measured value on an exceedance is the compliance figure SDWIS recorded for that period "
        "at the system's own sampling points, never at this parcel")
# a ratio this large is more likely a unit slip in the source than a measurement
IMPLAUSIBLE_TIMES = 50.0
CATEGORY_WORDS = {"MCL": "over a maximum contaminant level", "MRDL": "over a maximum residual disinfectant level",
                  "TT": "a treatment-technique failure", "MR": "monitoring and reporting", "MON": "monitoring",
                  "RPT": "reporting", "Other": "other"}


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


def system(pwsid) -> dict | None:
    return (_load().get("systems") or {}).get(str(pwsid or "").strip().upper())


def county(name) -> dict | None:
    return (_load().get("by_county") or {}).get(str(name or "").strip())


def _month(iso) -> str:
    try:
        return dt.date.fromisoformat(str(iso)[:10]).strftime("%B %Y")
    except ValueError:
        return str(iso)


def _d(iso) -> str:
    try:
        x = dt.date.fromisoformat(str(iso)[:10])
        return f"{x.day} {x.strftime('%B %Y')}"
    except ValueError:
        return str(iso)


def _n(n, word) -> str:
    return f"{n:,} {word}{'s' if n != 1 else ''}"


def _times(n) -> str:
    return "once" if n == 1 else ("twice" if n == 2 else f"{n:,} times")


def _level(o) -> str:
    """The measured value behind one exceedance, verbatim, with its ratio only when the units agree."""
    if not isinstance(o, dict) or not o.get("measure"):
        return ""
    unit = f" {o['unit']}" if o.get("unit") else ""
    lvl = o.get("federal_mcl")
    t = o.get("times_the_level")
    if t is not None:
        out = f", measured at {o['measure']}{unit} against the {lvl} level"
        if t >= IMPLAUSIBLE_TIMES:
            out += (f" — {t:,.0f}× the level as recorded, a figure that size being more likely a unit slip in the "
                    f"source than a measurement, published as recorded")
        else:
            out += f" ({t:g}× the level)"
        return out
    why = o.get("why_no_ratio") or ""
    if "% of samples" in why:
        return f", recorded as {o['measure']} against a level of {lvl} — a count under the coliform rule, not a concentration"
    if lvl:
        return f", recorded at {o['measure']}{unit} against a level of {lvl} — {why}"
    return f", recorded at {o['measure']}{unit}, no federal level stated on the record"


def clause(pwsid) -> str:
    """What SDWIS holds against this system, and what it reached."""
    rec = system(pwsid)
    if not rec:
        return ""
    v = rec.get("violations")
    m = rec.get("milestones") or {}
    out = "; compliance record (SDWIS): "
    if v:
        cat = v.get("by_category") or {}
        mcl = int(cat.get("MCL") or 0) + int(cat.get("MRDL") or 0)
        tt = int(cat.get("TT") or 0)
        out += f"{_n(v['total'], 'violation')} on record {v['first_year']}–{v['last_year']}"
        ao = v.get("archive_only")
        if ao:
            out += (f" ({ao['count']:,} of them {ao['first_year']}–{ao['last_year']} held only in EPA's archive, which words "
                    f"{'them' if ao['count'] != 1 else 'it'} {' and '.join(w.lower() for w in ao['status_words'])})")
        out += ", "
        if v["health_based"]:
            out += f"{v['health_based']:,} of them health-based"
            parts = []
            if mcl:
                parts.append(f"{mcl:,} over a maximum contaminant level")
            if tt:
                parts.append(f"{tt:,} treatment-technique")
            if parts:
                out += " (" + ", ".join(parts) + ")"
            out += f" and {v['non_health_based']:,} monitoring, reporting or other"
        else:
            out += "none of them health-based — all monitoring, reporting or other"
        last = v.get("latest_health_based")
        if last:
            what = CATEGORY_WORDS.get(last["category"], last.get("category_means") or last["category"])
            out += (f"; the latest health-based was {what} — {last['contaminant']} — in the period beginning "
                    f"{_month(last['period_begin'])}, ")
            out = out[:-2] + _level(last.get("over_level")) + ", "
            if last.get("returned_to_compliance"):
                out += f"returned to compliance {_month(last['returned_to_compliance'])}"
            elif last.get("status") == "I":
                out += "the system since recorded inactive"
            elif last.get("source") == "archive":
                out += f"{(last.get('status_means') or 'closed').replace(' (archive)', '').lower()} in the archive's own word"
                if last.get("calculated_rtc"):
                    out += f", EPA's calculated return to compliance {_month(last['calculated_rtc'])}"
            else:
                out += f"OPEN IN THE RECORD (status: {(last.get('status_means') or last.get('status') or '').lower()}"
                if last.get("calculated_rtc"):
                    out += f"; EPA's archive calculates a return to compliance on {_d(last['calculated_rtc'])}"
                out += ")"
        k = int(v.get("health_based_open_in_record") or 0)
        if k:
            out += f"; {_n(k, 'health-based violation')} carr{'ies' if k == 1 else 'y'} no return-to-compliance date"
        elif v["health_based"]:
            out += "; every health-based violation has a return-to-compliance date"
        top = v.get("mcl_contaminants_all_years") or {}
        if top:
            out += "; over an MCL most often for " + ", ".join(f"{c} ({n})" for c, n in list(top.items())[:3])
        ol = v.get("over_level")
        if ol and ol.get("measured"):
            hi = ol.get("highest_times_the_level")
            if ol["violations"] == 1:
                out += "; the exceedance carries the measured value behind it"
            else:
                out += f"; {ol['measured']:,} of the {ol['violations']:,} exceedances carr{'ies' if ol['measured'] == 1 else 'y'} the measured value behind {'it' if ol['measured'] == 1 else 'them'}"
            if hi and hi["times_the_level"] < IMPLAUSIBLE_TIMES:
                out += (f", the highest {hi['times_the_level']:g}× the level — {hi['contaminant']} at {hi['measure']}"
                        f"{' ' + hi['unit'] if hi.get('unit') else ''} against {hi['federal_mcl']}, period beginning {_month(hi['period_begin'])}")
            elif hi:
                out += (f", the highest as recorded {hi['times_the_level']:,.0f}× the level ({hi['contaminant']}, period beginning "
                        f"{_month(hi['period_begin'])}) — a figure that size is more likely a unit slip in the source than a measurement")
        elif ol:
            out += ("; the exceedance carries no measured value in the record" if ol["violations"] == 1
                    else f"; none of the {ol['violations']:,} exceedances carries a measured value in the record")
    else:
        out += "no violation on record"
    sd = m.get("deficiency_corrective_actions")
    if sd:
        # The milestone is SDWIS's own record of a corrective action for a
        # significant deficiency or sanitary defect. It is not tied here to a
        # survey grade: a deficiency can be recorded under the Ground Water Rule
        # or found by a Level 2 assessment without the survey store showing an
        # S, so the clause says what the record says and names the rule.
        out += (f"; corrective action for a significant deficiency or sanitary defect recorded "
                f"{_times(sd['count'])}, the last on {_d(sd['last_recorded'])}"
                + (f" (due {_d(sd['last_due'])})" if sd.get("last_due") else "")
                + (f", under the {sd['last_reason']}" if sd.get("last_reason") else ""))
    fc = m.get("fecal_corrective_actions")
    if fc:
        out += f"; fecal-indicator corrective action recorded {_times(fc['count'])}, the last on {_d(fc['last_recorded'])}"
    cc = m.get("corrosion_control")
    if cc:
        out += f"; corrosion control: {cc['means']}" + (f" ({cc['recorded'][:4]})" if cc.get("recorded") else "")
    if m.get("lead_service_line_replacement_required"):
        out += f"; lead service line replacement required, recorded {_d(m['lead_service_line_replacement_required'])}"
    return out + TAIL


def county_clause(name) -> str:
    """The county's compliance record in one breath, for a parcel outside every mapped system."""
    rec = county(name)
    if not rec or not rec.get("active_systems_with_a_violation_record"):
        return ""
    since = meta().get("since_recent") or 2020
    n = rec["active_systems_with_a_violation_record"]
    out = (f"; SDWIS holds a violation record for {n:,} active system{'s' if n != 1 else ''} in the county: "
           f"{rec.get('active_systems_with_a_health_based_violation_since_recent', 0):,} with a health-based violation "
           f"since {since}, {rec.get('active_systems_with_a_health_based_violation_open_in_record', 0):,} with one carrying "
           f"no return-to-compliance date, {rec.get('active_systems_with_a_deficiency_corrective_action', 0):,} with a "
           f"recorded corrective action for a significant deficiency")
    if "active_systems_with_a_measured_exceedance_since_recent" in rec:
        out += (f", {rec['active_systems_with_a_measured_exceedance_since_recent']:,} with an exceedance since {since} that "
                f"carries the measured value behind it")
    return out + " — records of what systems failed to do or exceeded, never measurements of the water"
