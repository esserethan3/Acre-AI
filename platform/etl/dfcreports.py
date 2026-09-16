"""The 2021 joint-planning explanatory reports behind a GMA's desired
future conditions, looked up at render time from
data/water/dfc_reports.json (build_dfc_reports.py): the documents TWDB
posted for the GMA with their pages and posting dates, the adoption dates
they name, and the rows in them that state a quantity (feet of drawdown,
percent of storage) beside the parcel's county, each with its page.

A report describes the planning behind a DFC: model results and planning
targets for a management area, never a measurement at a parcel, a permit
or a limit on a well. The clause says so.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "dfc_reports.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "documents": []}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def documents(gma) -> list[dict]:
    """The GMA's documents, explanatory reports first."""
    try:
        g = int(str(gma).strip())
    except (TypeError, ValueError):
        return []
    order = {"explanatory report": 0, "resolution": 1, "technical memo": 2, "non-relevant aquifer documentation": 3}
    return sorted((d for d in _load().get("documents") or [] if d.get("gma") == g), key=lambda d: (order.get(d["kind"], 9), d["file"]))


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower().replace("county", ""))


def county_rows(gma, county) -> list[dict]:
    """Quantified rows in the GMA's reports and resolutions that name the county, each with file, page, value, kind, aquifers, period."""
    k = _key(county)
    if not k:
        return []
    out = []
    for d in documents(gma):
        if d["kind"] not in ("explanatory report", "resolution"):
            continue
        for q in d.get("quantified") or []:
            if any(_key(c) == k for c in q.get("counties") or []):
                out.append(dict(q, file=d["file"], scope=d.get("scope"), kind_doc=d["kind"]))
    return out


def adoption_dates(gma) -> list[str]:
    """ISO dates named beside an adoption word across the GMA's documents, newest first."""
    seen = set()
    for d in documents(gma):
        for x in d.get("dates") or []:
            seen.add(x["date"])
    return sorted(seen, reverse=True)


def _row_text(q: dict) -> str:
    aq = q.get("aquifers") or []
    aqs = (aq[0] + (" (label carried from the table's first row)" if q.get("aquifer_inherited") else "")) if aq else "aquifer not named on the line"
    v = q["value"]
    if q["kind"] == "feet of drawdown":
        what = f"{v:g} ft of drawdown"
    elif q["kind"] == "feet below baseline water levels":
        what = f"{v:g} ft below baseline water levels"
    else:
        what = f"{v:g}% of storage"
    per = f" {q['period'][0]}–{q['period'][1]}" if q.get("period") else (f" over {q['years']} years" if q.get("years") else "")
    return f"{aqs}: {what}{per} (p. {q['page']})"


def clause(gma, county) -> str:
    """'; the GMA 6 explanatory report (TWDB posting 2022-04-18, 27 pages; adoption dates named 2021-10-14, 2016-…) states for
    Collingsworth County: Blaine: 9 ft of drawdown 2010–2080 (p. 8); Seymour: 33 ft of drawdown 2010–2080 (p. 8) — the districts'
    own report of their planning targets…', or '' without documents for the GMA."""
    docs = documents(gma)
    if not docs:
        return ""
    reps = [d for d in docs if d["kind"] == "explanatory report"]
    head_docs = reps or docs
    posted = sorted({(d.get("last_modified") or "")[:16] for d in head_docs if d.get("last_modified")})
    pages = sum(d.get("pages") or 0 for d in head_docs)
    names = ", ".join(d["file"] for d in head_docs[:3]) + (f" and {len(head_docs) - 3} more" if len(head_docs) > 3 else "")
    dates = adoption_dates(gma)
    dtxt = f"; adoption dates named {', '.join(dates[:3])}" if dates else ""
    rows = county_rows(gma, county)
    cty = str(county).strip()
    base = (f"; the GMA {gma} explanatory report{'s' if len(head_docs) != 1 else ''} ({names}; {pages:,} pages; TWDB posting{'s' if len(posted) != 1 else ''} "
            f"{', '.join(p.replace(' GMT', '') for p in posted) or 'undated'}{dtxt})")
    if rows:
        shown = rows[:4]
        more = f" and {len(rows) - 4} more rows" if len(rows) > 4 else ""
        verb = "states" if len(head_docs) == 1 else "state"
        return (base + f" {verb} for {cty} County: " + "; ".join(_row_text(q) for q in shown) + more
                + " — the districts' own report of their planning targets and model results for the management area, read from the page cited; "
                  "not a measurement at this parcel, not a permit and not a limit on a well")
    hold = "holds" if len(head_docs) == 1 else "hold"
    them = "it" if len(head_docs) == 1 else "them"
    return base + f" {hold} the districts' justification; no line in {them} states a quantity beside {cty} County"
