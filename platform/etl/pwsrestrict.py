"""Public water systems that have reported water-use restrictions to TCEQ,
looked up at render time by SDWIS id from data/water/pws_restrictions.json
(build_pws_restrictions.py).

A system's own report that it is limiting its customers' use, with TCEQ's
stage code and supply outlook as printed; not a capacity finding, not a
statement about any parcel's supply, and a list a system leaves when it
stops reporting — absence is not a finding of no restriction. The
water-system line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_restrictions.json")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    if not os.path.exists(PATH):
        return {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    by = {}
    for s in d.get("systems", []):
        by.setdefault(str(s.get("sdwis_id") or "").upper(), s)     # the first (earliest-notified) row per system
    return d.get("meta") or {}, by


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def restriction(sdwis_id) -> dict | None:
    """The system's row, or None (not on the list — which is not a finding of no restriction)."""
    if not sdwis_id:
        return None
    return _load()[1].get(str(sdwis_id).strip().upper())


def clause(sdwis_id) -> str:
    """'; reported water-use restrictions: TCEQ stage M3, Greater than 180-day supply, notified 2025-01-02 (…)' or '' when the list does not name the system."""
    s = restriction(sdwis_id)
    if not s:
        return ""
    m = meta()
    return (f"; reported water-use restrictions: TCEQ stage {s.get('stage') or '?'}, {s.get('priority') or 'outlook not stated'}, notified {s.get('notified') or s.get('notified_as_printed') or 'undated'} "
            f"(TCEQ's list of systems limiting water use, self-reported since 2025-01-01, read {m.get('retrieved') or 'undated'}) — the system's own report, not a capacity finding")
