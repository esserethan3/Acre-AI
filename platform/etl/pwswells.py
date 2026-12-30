"""What a public water system's OWN source wells are, and what TWDB's record
of those same wells says, read at render time from
data/water/pws_source_wells.json (build_pws_source_wells.py).

pwsfacilities already counts what a system operates from EPA's SDWIS
inventory, and a count is not a capacity. This is the other half: for the
wells TCEQ has actually mapped, the state well number TCEQ publishes reaches
TWDB's groundwater database, so the system's own wells arrive with the
aquifer TWDB assigns them, the depth TWDB recorded, the interval the well is
open to, and the water-level history measured in them.

THE JOIN IS AN IDENTIFIER, AND IT IS CORROBORATED. TCEQ's STATE_WELL_NUMBER is
TWDB's own key; no system, well or aquifer is matched by name anywhere. Both
agencies independently publish a depth and a coordinate for these wells, and
79.1% of the 10,346 wells with a depth from both agree to the foot (94.4%
within 50 ft, median difference 0 ft), median coordinate separation 29 m.

WHAT THIS IS NOT. A source well is where a system draws water. It is not a
yield, not a capacity to serve, and not a statement about water under the
parcel being read. A system's well being 900 ft deep says what that system
had to drill, which is evidence about the aquifer there and is not a quote
for a new well on any tract.

AN ABANDONED WELL IS NOT SUPPLY. TCEQ's own status code travels with every
well and the operational ones are counted apart from the rest; this module
never sums the two.

Nothing is stamped from here.
"""
from __future__ import annotations

import functools
import os
import statistics

import packedrows

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_source_wells.json")

OPERATIONAL = "O"
MAX_SHOWN = 3

IS_NOT = ("where the system draws water, not a yield, not a capacity to serve and not a statement about "
          "water under this parcel")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    if not os.path.exists(PATH):
        return {}, {}
    d = packedrows.load(PATH, "systems")
    return d.get("meta") or {}, {_key(k): v for k, v in (d.get("systems") or {}).items()}


def _key(pwsid) -> str:
    """A public water system's number without its State: TCEQ's layer of wells writes 1010013 where TWDB's service
    areas and SDWIS write TX1010013. Asked under the number as the areas write it, this store answered for none of the
    4,590 areas, so the water-system line told of no system's own wells until 2026-12-30."""
    return str(pwsid or "").strip().upper().removeprefix("TX")


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def system(pwsid) -> dict | None:
    """The stored record for one PWS id, or None where the store has none."""
    return _load()[1].get(_key(pwsid)) or None


def _n(v, d=0) -> str:
    return f"{float(v):,.{d}f}"


def wells(pwsid, operational_only: bool = False) -> list:
    rec = system(pwsid)
    if not rec:
        return []
    out = [w for w in rec.get("wells") or [] if w.get("kind") == "well"]
    if operational_only:
        out = [w for w in out if w.get("status") == OPERATIONAL]
    return out


def resolved(pwsid, operational_only: bool = False) -> list:
    """The system's wells that reach a TWDB record."""
    return [w for w in wells(pwsid, operational_only) if w.get("gwdb")]


def depths(pwsid, operational_only: bool = True) -> list:
    """TWDB's depth where it has one, otherwise TCEQ's, per well — with the
    agency that published each kept beside it."""
    out = []
    for w in wells(pwsid, operational_only):
        g = w.get("gwdb") or {}
        if g.get("depth_ft"):
            out.append((float(g["depth_ft"]), "TWDB"))
        elif w.get("depth_tceq_ft"):
            out.append((float(w["depth_tceq_ft"]), "TCEQ"))
    return out


def _interval(w: dict) -> str | None:
    g = w.get("gwdb") or {}
    runs = g.get("open_intervals_ft") or []
    spans = []
    for run in runs[:2]:
        try:
            top, bot = run[0], run[1]
        except (IndexError, TypeError):
            continue
        if top is None:
            continue
        spans.append(f"{_n(top)}–{_n(bot)} ft" if bot is not None else f"from {_n(top)} ft")
    if not spans:
        return None
    more = len(runs) - len(spans)
    kind = (runs[0][2] if len(runs[0]) > 2 else "") or "open"
    return f"open to the aquifer at {', '.join(spans)}" + (f" and {more} more" if more > 0 else "") + f" ({kind})"


def clause(pwsid) -> str:
    """What the system's own wells are, appended to the water-system line.

    Empty where the store has nothing for the system, because a system that
    buys every drop or draws from a river has no source wells and that is not
    a gap. pwsfacilities already says which of those is the case.
    """
    rec = system(pwsid)
    if not rec:
        return ""
    allw = wells(pwsid)
    if not allw:
        return ""
    op = [w for w in allw if w.get("status") == OPERATIONAL]
    res = [w for w in op if w.get("gwdb")]
    # Where no OPERATIONAL well reaches a record, the retired ones are still
    # evidence about the aquifer there and are reported — but the reader is
    # told the figures do not describe wells in service, because a median
    # depth over abandoned wells read as the system's supply is exactly the
    # confusion this module exists to prevent.
    from_retired = not res
    if from_retired:
        res = [w for w in allw if w.get("gwdb")]
    head = (f"; TCEQ maps {len(allw):,} source well{'s' if len(allw) != 1 else ''} for it"
            + (f", {len(op):,} of them coded operational" if len(op) != len(allw) else ", all coded operational"))
    if not res:
        return (head + ", and none of them names a state well number that reaches TWDB's groundwater database, so "
                       "no depth, interval or water-level history is read for this system's own wells — "
                + IS_NOT)

    ds = [float((w.get("gwdb") or {}).get("depth_ft") or 0.0) for w in res]
    ds = [d for d in ds if d > 0]
    verb = "reaches" if len(res) == 1 else "reach"
    bits = [f"{len(res):,} {verb} TWDB's own record of the same well by the state well number TCEQ publishes"
            + (" — none of them coded operational, so what follows describes wells that are not in service"
               if from_retired else "")]
    if ds:
        bits.append("drilled to a median of " + _n(statistics.median(ds)) + " ft"
                    + (f", deepest {_n(max(ds))} ft" if len(ds) > 1 else ""))
    ys = sorted(int(day[:4]) for w in res if (day := (w.get("gwdb") or {}).get("drilled")))
    if ys:
        when = f"in {ys[0]}" if ys[0] == ys[-1] else f"from {ys[0]} to {ys[-1]}"
        bits.append((f"the {len(ys):,} that TWDB dates were" if len(ys) > 1 else "the one that TWDB dates was")
                    + f" drilled {when}" + (f", half of them by {statistics.median_low(ys)}" if len(ys) > 3
                                            and ys[0] != ys[-1] else ""))
    aq = [(w.get("gwdb") or {}).get("aquifer") for w in res]
    aq = sorted({a for a in aq if a})
    if aq:
        shown = aq[:MAX_SHOWN]
        bits.append("in " + ", ".join(shown) + (f" and {len(aq) - len(shown)} more" if len(aq) > len(shown) else ""))

    # The deepest well with an interval and a level is the most informative one
    # to name; naming it is not a claim that it is representative.
    best = None
    for w in res:
        g = w.get("gwdb") or {}
        if g.get("open_intervals_ft") and (best is None or (g.get("depth_ft") or 0) > ((best.get("gwdb") or {}).get("depth_ft") or 0)):
            best = w
    if best is not None:
        iv = _interval(best)
        if iv:
            bits.append(f"the deepest of those with a completion record is {iv}")
    lv = [(w.get("gwdb") or {}).get("levels") for w in res]
    lv = [x for x in lv if x and x.get("last")]
    if lv:
        newest = max(lv, key=lambda x: x["last"])
        total = sum(x.get("n") or 0 for x in lv)
        q = " (TWDB flags that reading questionable)" if newest.get("last_flagged_questionable") else ""
        bits.append(f"TWDB has measured the water level in {len(lv):,} of them {total:,} times, most recently "
                    f"{_n(newest['last_depth_to_water_ft'])} ft below land surface on {newest['last']}{q}")
    disagree = [((w.get("gwdb") or {}).get("depth_agreement_ft") or 0.0) for w in res]
    bad = [d for d in disagree if d > 50]
    if bad:
        bits.append(f"{len(bad):,} of them {'carries' if len(bad) == 1 else 'carry'} depths from the two agencies "
                    "that differ by more than 50 ft, and both figures are kept rather than reconciled")
    return head + ", " + "; ".join(bits) + " — " + IS_NOT
