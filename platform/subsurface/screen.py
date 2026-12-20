"""The well screener: structured filters over a scene's wells, and a sentence read into those filters.

The sentence is read by fixed patterns, never by a model, and the result is the filters, which the page shows for the
user to edit before anything is run: a word the patterns do not read is listed as not understood, never guessed. The
answer to a screen is always the scene's own wells, filtered and sorted: nothing in a reply is generated.

What cannot be screened, and why: an operator, a lease or a well by name (names are not stored, under this work's
data rules); an operator by its Commission number (P-5), which the wells store does not hold yet; a distance from
infrastructure the scene does not carry.
"""

from __future__ import annotations

import datetime as _dt
import re

from . import formations as F

SORTS = {
    "cum_oil": lambda w: ((w.get("production") or {}).get("cumulative") or {}).get("oil_bbl"),
    "first12_oil": lambda w: ((w.get("production") or {}).get("first_12_months") or {}).get("oil_bbl"),
    "lateral": lambda w: (w.get("depths") or {}).get("lateral_ft"),
    "completed": lambda w: (w.get("dates") or {}).get("completed"),
    "under_ft": lambda w: (w.get("relation") or {}).get("path_under_property_plan_ft"),
    "water": lambda w: ((w.get("completion") or {}).get("frac") or {}).get("base_water_gal"),
}


def _unit_of(w: dict) -> set[str]:
    out = set()
    land = (w.get("landing") or {}).get("unit")
    if land:
        out.add(land)
        if F.PARENT.get(land):
            out.add(F.PARENT[land])
    return out


def run(wells: list[dict], f: dict, limit: int = 200) -> dict:
    notes = []
    sel = list(wells)
    if f.get("unit"):
        want = {u.strip() for u in str(f["unit"]).split(",") if u.strip()}
        canon = {F.read_name(u) or u for u in want}
        sel = [w for w in sel if _unit_of(w) & canon]
        notes.append("unit is the landing read against the area's filed formation tops: an inference, not a log pick")
    if f.get("class"):
        cs = {c.strip().upper() for c in str(f["class"]).split(",")}
        if not cs <= {"A", "B", "C", "D"}:
            raise ValueError("class is A, B, C or D")
        sel = [w for w in sel if w["class"] in cs]
    if "horizontal" in f:
        sel = [w for w in sel if bool(w.get("horizontal")) == bool(f["horizontal"])]
    for key, cmp in (("completed_since", lambda d, v: d >= v), ("completed_before", lambda d, v: d < v)):
        if f.get(key):
            v = str(f[key])
            if not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", v):
                raise ValueError(f"{key} is a date, YYYY or YYYY-MM-DD")
            sel = [
                w for w in sel if (w["dates"].get("completed") or "") and cmp(w["dates"]["completed"][: len(v)], v)
            ]
    if "under_property" in f:
        sel = [
            w
            for w in sel
            if bool((w["relation"].get("path_under_property_plan_ft") or 0) > 0) == bool(f["under_property"])
        ]
    if f.get("min_lateral_ft"):
        sel = [w for w in sel if ((w.get("depths") or {}).get("lateral_ft") or 0) >= float(f["min_lateral_ft"])]
    if f.get("status"):
        s = str(f["status"]).lower()
        sel = [w for w in sel if s in (w.get("status") or "").lower()]
    if f.get("sort"):
        key = str(f["sort"])
        desc = key.startswith("-")
        fn = SORTS.get(key.lstrip("-"))
        if not fn:
            raise ValueError(f"sort is one of {', '.join(sorted(SORTS))}, with - for descending")
        have = [w for w in sel if fn(w) is not None]
        missing = [w for w in sel if fn(w) is None]
        have.sort(key=lambda w: fn(w) or 0, reverse=desc)
        sel = have + missing
        if missing:
            notes.append(
                f"{len(missing)} well{'s' if len(missing) != 1 else ''} without the sorted value listed last, "
                f"not as nought"
            )
        if key.lstrip("-") in ("cum_oil", "first12_oil"):
            notes.append(
                "production is on its reporting basis: a lease's oil, shared by its wells, is not one well's"
            )
    rows = [
        {
            "api": w["api"],
            "class": w["class"],
            "horizontal": w["horizontal"],
            "status": w["status"],
            "landing": (w.get("landing") or {}).get("unit"),
            "completed": w["dates"].get("completed"),
            "lateral_ft": (w.get("depths") or {}).get("lateral_ft"),
            "under_property_ft": w["relation"].get("path_under_property_plan_ft"),
            "cum_oil_bbl": ((w.get("production") or {}).get("cumulative") or {}).get("oil_bbl"),
            "production_basis": (w.get("production") or {}).get("basis"),
        }
        for w in sel[:limit]
    ]
    return {"filters": f, "count": len(sel), "wells": rows, "notes": notes}


_NUM = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "fifteen": 15,
    "twenty": 20,
}


def parse(q: str, today: _dt.date | None = None) -> dict:
    """A sentence read into the screener's filters by fixed patterns."""
    today = today or _dt.date.today()
    s = " " + re.sub(r"\s+", " ", q.lower()) + " "
    f, understood, notes = {}, [], []
    unit = None
    for u, _, rx in F._COMPILED:
        if rx.search(s.upper()):
            unit = u
            break
    if unit:
        f["unit"] = unit
        understood.append(f"formation: {unit}")
    if re.search(r"\bhorizontal|\blaterals?\b", s):
        f["horizontal"] = True
        understood.append("horizontal wells")
    elif re.search(r"\bvertical\b", s):
        f["horizontal"] = False
        understood.append("vertical wells")
    m = re.search(r"(?:last|past) (\d+|[a-z]+) years?", s)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else _NUM.get(m.group(1))
        if n:
            f["completed_since"] = f"{today.year - n:04d}-{today.month:02d}-{today.day:02d}"
            understood.append(f"completed in the last {n} years")
    m = re.search(r"\b(?:since|after) ((?:19|20)\d\d)\b", s)
    if m:
        f["completed_since"] = m.group(1)
        understood.append(f"completed since {m.group(1)}")
    m = re.search(r"\bbefore ((?:19|20)\d\d)\b", s)
    if m:
        f["completed_before"] = m.group(1)
        understood.append(f"completed before {m.group(1)}")
    if re.search(r"\b(under|beneath|underneath|below) (this|the|my) (property|section|tract|land)\b", s):
        f["under_property"] = True
        understood.append("passing under the property")
    if re.search(r"\b(highest|top|best)[- ]producing\b|\bmost oil\b", s):
        f["sort"] = "-cum_oil"
        understood.append("sorted by cumulative oil, highest first")
    elif re.search(r"\b(lowest|worst)[- ]producing\b", s):
        f["sort"] = "cum_oil"
        understood.append("sorted by cumulative oil, lowest first")
    if re.search(r"\bpermits?\b|\bpermitted\b|\bplanned\b", s):
        f["class"] = "D"
        understood.append("permitted wells with no completion on file")
    if re.search(r"\bsurveyed\b", s):
        f["class"] = "A"
        understood.append("surveyed paths only")
    if re.search(r"\bplugged\b", s):
        f["status"] = "plugged"
        understood.append("plugged wells")
    m = re.search(r"within (\d+(?:\.\d+)?|[a-z]+) miles?", s)
    if m:
        v = float(m.group(1)) if m.group(1)[0].isdigit() else _NUM.get(m.group(1))
        if v:
            f["radius_mi"] = min(3.0, float(v))
            understood.append(f"within {v:g} miles" + (" (the scene holds three at most)" if v > 3 else ""))
    if re.search(r"\boperators?\b", s):
        notes.append(
            "operators cannot be screened: their names are not stored, and their Commission numbers (P-5) "
            "are not held yet"
        )
    if re.search(r"\bwater\b", s) and "sort" not in f:
        f["sort"] = "-water"
        understood.append("sorted by reported completion water, most first")
    words = set(re.findall(r"[a-z]+", s)) - {
        "show",
        "me",
        "all",
        "the",
        "in",
        "of",
        "a",
        "an",
        "and",
        "with",
        "find",
        "wells",
        "well",
        "this",
        "that",
        "which",
        "every",
        "my",
        "during",
        "to",
        "near",
        "for",
        "from",
        "by",
        "at",
        "on",
        "is",
        "are",
        "were",
        "any",
    }
    known = set(re.findall(r"[a-z]+", " ".join(understood).lower())) | {
        "completed",
        "last",
        "years",
        "since",
        "under",
        "beneath",
        "property",
        "section",
    }
    return {
        "q": q,
        "filters": f,
        "understood": understood,
        "not_understood": sorted(words - known)[:20],
        "notes": notes,
        "how": "read by fixed patterns; edit the filters before running them",
    }
