"""TWDB GWDB well tests, read at render time from
data/water/gwdb_welltest.json (build_gwdb_welltest.py).

What one well produced during one test of a stated type and length on a
date. The type is the point: only about a third of the table's rows are
`Pump` tests. `Jetted` and `Bailer` figures are taken while drilling,
`Estimated` figures are not measurements at all, and `Unknown` stays
unknown. A yield here is never a sustained rate, never the aquifer's
capacity, and never what a new well on another tract would make.

`gwdb_bulk` stamps the nearest tested well's latest yield on a parcel but
drops the test type. `type_of` matches those stamped values back to their
own row on four numbers from the same table, so the site line can name
the type it was given; where two rows share all four and disagree, the
type is left unsaid rather than guessed.

Nothing is stamped from here.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "gwdb_welltest.json")

# What each published type is, in the fewest words that keep it honest.
GLOSS = {
    "Pump": "a pumping test",
    "Jetted": "a figure taken while the hole was being jetted, not a pumping test",
    "Bailer": "a figure taken by bailing the hole, not a pumping test",
    "Estimated": "an estimate, not a measurement",
    "Other": "a test the source describes only in free text",
    "Unknown": "a test whose kind the source does not record",
}
MAX_SHOWN = 3


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, wells, counties, fingerprints, well county)."""
    if not os.path.exists(PATH):
        return {}, {}, {}, {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return (d.get("meta") or {}, d.get("wells") or {}, d.get("counties") or {},
            d.get("fingerprints") or {}, d.get("well_county") or {})


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def tests(swn) -> list:
    return _load()[1].get(str(swn or "").strip()) or []


def county_of(swn) -> str | None:
    """The county the source files a tested well under."""
    return _load()[4].get(str(swn or "").strip())


def _fp(date, gpm, dd, hours) -> str:
    def n(v):
        try:
            return "" if v is None else repr(round(float(v), 6))
        except (TypeError, ValueError):
            return ""
    return f"{date or ''}|{n(gpm)}|{n(dd)}|{n(hours)}"


def type_of(date, gpm, drawdown=None, hours=None) -> str | None:
    """The recorded test type behind a stamped yield, or None where the four
    stamped values do not pin one row's type."""
    return _load()[3].get(_fp(date, gpm, drawdown, hours))


def _gpm(t: dict) -> str:
    if t.get("form") == "range":
        return f"{t['gpm_low']:,.0f}–{t['gpm_high']:,.0f} gpm (reported as a band)"
    v = t.get("gpm")
    if v is None:
        return "no yield"
    pre = {"at least": "at least ", "approximate": "about "}.get(t.get("form") or "", "")
    return f"{pre}{v:,.0f} gpm"


def _one(t: dict) -> str:
    """One test, said as what it is."""
    s = _gpm(t)
    when = t.get("date")
    if when:
        s += f" ({when[:4]})"
    if t.get("drawdown_ft") is not None:
        s += f", {t['drawdown_ft']:,.0f} ft drawdown"
    if t.get("hours") is not None:
        s += f" over {t['hours']:,.1f} h"
    kind = t.get("type") or "Unknown"
    gl = GLOSS.get(kind)
    s += f" — recorded as {kind}"
    if kind == "Other" and t.get("type_detail"):
        s += f" ({t['type_detail']})"
    elif gl and kind != "Pump":
        s += f", {gl}"
    if t.get("specific_capacity_gpm_ft") is not None:
        s += f", {t['specific_capacity_gpm_ft']:,.2f} gpm per foot of drawdown at that one test"
    return s


def clause(swn, what: str = "that well") -> str:
    """Every test recorded at one well, or "" where the well has none."""
    ts = tests(swn)
    if not ts:
        return ""
    shown = ts[-MAX_SHOWN:]
    more = len(ts) - len(shown)
    body = "; ".join(_one(t) for t in reversed(shown))
    tail = f"; {more} earlier test{'s' if more != 1 else ''} on record" if more > 0 else ""
    many = len(ts) != 1
    return (f"; {what} has {len(ts)} recorded test{'s' if many else ''}: {body}{tail} "
            f"(TWDB GWDB WellTest) — what that well produced during {'those tests' if many else 'that test'}, not a "
            "sustained rate and not what a new well would make")


def stamped_clause(test_type: str | None) -> str:
    """The type behind a yield another pass stamped, said once."""
    if not test_type:
        return " — the source row behind this yield could not be pinned to one test type, so the kind of test is " \
               "left unsaid"
    gl = GLOSS.get(test_type)
    if test_type == "Pump":
        return " — recorded as a Pump test"
    return f" — recorded as {test_type}, {gl}" if gl else f" — recorded as {test_type}"


def county_clause(county: str | None, aquifer: str | None = None) -> str:
    """The spread of pump-test yields recorded in a county, by aquifer. A
    distribution of past observations, never a yield this tract would get."""
    rows = _load()[2].get(str(county or "").strip().replace(" County", "").strip())
    if not rows:
        return ""
    pick = None
    if aquifer:
        a = str(aquifer).strip().lower()
        for k, v in rows.items():
            if k.lower() == a:
                pick = (k, v)
                break
    if pick is None:
        pick = max(rows.items(), key=lambda kv: kv[1]["n"])
    name, q = pick
    return (f"; across the county, {q['n']} recorded Pump tests in the {name} produced a median {q['p50']:,.0f} gpm, "
            f"the middle half {q['p25']:,.0f}–{q['p75']:,.0f} gpm, the range {q['min']:,.0f}–{q['max']:,.0f} "
            "(TWDB GWDB WellTest) — the spread of what tested wells produced during their own tests, not a yield "
            "this tract would get, not a sustainable rate, and not the aquifer's capacity")
