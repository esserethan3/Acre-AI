"""EPA Unregulated Contaminant Monitoring Rule results for a public water
system, read at render time from data/water/ucmr.json (build_ucmr.py).

UCMR is occurrence monitoring for contaminants EPA does not yet regulate:
UCMR 5 covers 29 PFAS compounds and lithium, earlier cycles other lists.
A selected set of systems samples at named points on a schedule, and
every result is published, including the ones below the laboratory's
minimum reporting level.

Three things this module refuses to do:

* treat a non-detect as a zero — the laboratory saw nothing at or above
  its reporting level on that day, which is not a measurement of absence;
* pool cycles — analyte lists, methods and reporting levels differ, so a
  count across cycles would compare different tests;
* read a system's absence as clean water — an absent system is one EPA
  did not require to monitor.

These are treated drinking-water samples at a system's own facilities.
They are not raw groundwater and never a finding about a parcel.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "ucmr.json")
# Newest first: a system's most recent cycle is the one worth reporting.
ORDER = ("UCMR5", "UCMR4", "UCMR3")
MAX_NAMED = 3


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return d.get("meta") or {}, d.get("cycles") or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def system(pwsid, cycle: str | None = None) -> tuple | None:
    """(cycle name, {analyte: record}) for a system's newest cycle, or the
    named one. None where the system appears in no cycle."""
    _, cycles = _load()
    key = str(pwsid or "").strip().upper()
    if not key:
        return None
    for name in ([cycle] if cycle else ORDER):
        rows = (cycles.get(name) or {}).get(key)
        if rows:
            return name, rows
    return None


def _label(cycle: str) -> str:
    return cycle.replace("UCMR", "UCMR ")


def clause(pwsid) -> str:
    """What the system's newest UCMR cycle found, or "" where it has none."""
    hit = system(pwsid)
    if not hit:
        return ""
    name, rows = hit
    samples = sum(r.get("n", 0) for r in rows.values())
    detected = {a: r for a, r in rows.items() if r.get("detects")}
    spans = [r.get("last") for r in rows.values() if r.get("last")]
    when = f" through {max(spans)}" if spans else ""
    head = (f"; under {_label(name)} the system reported {samples:,} result"
            f"{'s' if samples != 1 else ''} across {len(rows)} unregulated analyte"
            f"{'s' if len(rows) != 1 else ''}{when}")
    if not detected:
        return (head + ", every one below the laboratory's minimum reporting level — nothing was seen at or above "
                       "the level the method can report, which is not the same as the water being free of them")
    named = sorted(detected.items(), key=lambda kv: -kv[1]["detects"])[:MAX_NAMED]
    bits = []
    for a, r in named:
        unit = (r.get("units") or [""])[0]
        top = f", highest {r['max']:g} {unit}".rstrip() if r.get("max") is not None else ""
        bits.append(f"{a} in {r['detects']} of {r['n']}{top}")
    more = len(detected) - len(named)
    tail = f"; {more} other analyte{'s' if more != 1 else ''} also detected" if more > 0 else ""
    return (head + f", and {len(detected)} analyte{'s were' if len(detected) != 1 else ' was'} detected: "
            + "; ".join(bits) + tail
            + " (EPA UCMR occurrence data) — monitoring for substances EPA does not regulate, so a detection is not "
              "a violation and usually has no standard to compare with; sampled at the system's own points, never "
              "at this parcel")
