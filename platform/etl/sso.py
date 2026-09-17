"""A county's reported sanitary sewer overflows, looked up at render time from
data/water/sso.json (build_sso.py): how many overflows operators in that county
reported to TCEQ, how many of them came from infiltration and inflow, and over
what period.

COUNTY CONTEXT, NOT A TRACT FINDING. These records carry no coordinates. The
clause says "county-wide" in so many words, because the one thing it must never
become is a statement that a particular parcel is near an overflow.

ONE CAUSE, NOT THE TOTAL. Only infiltration and inflow — rainwater and
groundwater getting into the pipes — is about hydraulic capacity. Grease
blockages, broken lines and power failures are not, and they are the large
majority. The clause reports the capacity-related count separately and never
presents the total as a capacity signal.

AND STILL NOT A CAPACITY FIGURE. No count of overflows says what a collection
system can carry or whether it can serve a new load. That is a question for the
operator. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "sso.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    try:
        with open(PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def clause(county: str | None) -> str | None:
    """One clause about the county's reported overflows, or None.

    Absence is deliberately silent rather than reported as a zero: a county
    missing from the store has none reported in this feed, which is not the
    same as having none, and saying "0 overflows" would state the stronger
    thing.
    """
    if not county:
        return None
    rec = (_load().get("counties") or {}).get(str(county).strip())
    if not rec or not rec.get("incidents"):
        return None
    n, cap = rec["incidents"], rec.get("capacity_related_incidents") or 0
    first = (rec.get("first_incident") or "")[:4]
    last = (rec.get("last_incident") or "")[:4]
    span = f"{first}–{last}" if first and last and first != last else (last or first)
    ops = rec.get("entities_reporting") or 0
    return (f"county-wide {n:,} sanitary sewer overflow{'s' if n != 1 else ''} reported to TCEQ "
            f"by {ops:,} operator{'s' if ops != 1 else ''} ({span}), {cap:,} of them from infiltration "
            "and inflow — the only cause here about capacity, and still not a capacity figure")
