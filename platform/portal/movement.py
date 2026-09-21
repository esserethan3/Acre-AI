"""Why a site's readiness moved: the record, the target, or us.

THE DEFECT THIS FIXES. rescore_live re-scores every live pipeline site every six
hours and fires an alert on a five-point move or a verdict change:

    Bell DEMO-1 in "North Texas DC": readiness 71 -> 63, LIKELY GO -> INVESTIGATE

The alert is called site_changed and says nothing about what changed. But a move
has three quite different causes:

  1. THE RECORD MOVED. A pass stamped something new under the parcel — a well
     appeared, the roll changed, a queued project landed. This is news.
  2. THE TARGET MOVED. Someone edited the project's target: 150 MW became 300,
     400 acres became 600. The parcel is the same; the question changed.
  3. WE MOVED. ACRE shipped a new sub-score, a new row, a corrected weight or a
     fixed bug. Nothing happened on the ground or in any agency file.

Only the first is a change to the site. Reporting the third as "site_changed"
tells someone holding land that something happened there, and nothing did — and
the alert gives them no way to tell. This platform ships engine changes often
(four in one day, this session), so the third case is not hypothetical.

WHAT THIS DOES, AND WHAT IT REFUSES TO DO. It does not guess at causes. It
records two fingerprints beside the score and compares them on the next pass:

    record   the values of every field readiness.py names in its own source,
             as they stood on the index row when the score was taken
    target   the project's target dict

Then the attribution is a measurement, not an inference:

    RECORD_MOVED      the engine-read fields changed, and it names which
    TARGET_CHANGED    the target changed and the record did not
    PLATFORM_ONLY     neither changed — so this move did not come from the
                      parcel or the question, and the alert says exactly that
    FIRST_SEEN        no fingerprint was stored, so nothing can be said; a
                      score cannot have moved before it was first taken

THE BASIS IS STATED, NOT IMPLIED. "The record did not change" means the fields
readiness.py names in its own source did not change. That is a precise claim and
it is the one made. It is derived by inspecting the module rather than from a
hand-kept list, so a field added to the engine joins the fingerprint on the same
commit — a hand-kept list would silently stop covering the new field and turn
PLATFORM_ONLY into a false statement. A field the engine reads only through a
helper that names it nowhere would be missed; the suite pins the count so a large
drop is visible.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re

# The prefixes an index row uses for parcel-level facts. A key outside these is
# portal bookkeeping (ids, timestamps) and is no part of what the engine read.
PREFIXES = ("parcel.", "location.", "ownership.", "market.", "delinquency.", "site.")

READ = "the fields readiness.py names in its own source"

CAUSE = {
    "RECORD_MOVED": "the record under it changed",
    "TARGET_CHANGED": "the target changed and the record did not",
    "PLATFORM_ONLY": ("neither the record nor the target changed, so this move came from a change "
                      "to ACRE — not from anything that happened on the parcel or in an agency file"),
    "FIRST_SEEN": "no earlier fingerprint was stored, so what moved cannot be said",
}


def engine_fields() -> tuple[str, ...]:
    """Every parcel field the readiness engine names, derived from its source.

    Derived rather than listed: a hand-kept list stops covering a field the day
    someone adds one, and every PLATFORM_ONLY verdict after that is a false
    statement. Import is local so this module stays importable from the portal
    without pulling the engine in at import time.
    """
    import readiness as rd
    pat = "|".join(p.replace(".", r"\.") for p in PREFIXES)
    return tuple(sorted(set(re.findall(rf'"((?:{pat})[A-Za-z0-9_]+)"', inspect.getsource(rd)))))


def _stable(v):
    """A value as it will be compared. None and absence are the same thing here:
    a field the index does not carry and a field carrying null are both "the
    engine read nothing", and treating them apart would report a move that no
    reader could see."""
    if isinstance(v, float) and v == int(v):
        return int(v)
    return v


def record_values(rec: dict) -> dict:
    """The engine-read fields present on this record, by name."""
    return {f: _stable(rec.get(f)) for f in engine_fields() if rec.get(f) is not None}


def _print(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def record_print(rec: dict) -> str:
    return _print(record_values(rec))


def target_print(target: dict | None) -> str:
    return _print(target or {})


def changed_fields(was: dict | None, now: dict) -> list[str]:
    """Which engine-read fields differ, named for the alert. Appearing and
    vanishing are both changes and are said as such — a field that stopped being
    stamped is a real event, not a silence."""
    if was is None:
        return []
    out = []
    for f in sorted(set(was) | set(now)):
        a, b = was.get(f), now.get(f)
        if a == b:
            continue
        out.append(f"{f} {'appeared' if f not in was else 'cleared' if f not in now else f'{a} → {b}'}")
    return out


def attribute(snapshot: dict | None, rec: dict, target: dict | None) -> dict:
    """Why the score moved, measured. Never a guess: every branch here rests on
    two fingerprints that were stored when the previous score was taken."""
    snap = snapshot or {}
    was_rp, was_tp = snap.get("record_print"), snap.get("target_print")
    now_vals = record_values(rec)
    now_rp, now_tp = _print(now_vals), target_print(target)
    if not was_rp:
        cause = "FIRST_SEEN"
    elif was_rp != now_rp:
        cause = "RECORD_MOVED"
    elif was_tp and was_tp != now_tp:
        cause = "TARGET_CHANGED"
    else:
        cause = "PLATFORM_ONLY"
    fields = changed_fields(snap.get("record_values"), now_vals) if cause == "RECORD_MOVED" else []
    return {
        "cause": cause,
        "why": CAUSE[cause],
        "basis": READ,
        "fields": fields,
        "record_print": now_rp,
        "target_print": now_tp,
        "record_values": now_vals,
    }


def sentence(att: dict, limit: int = 3) -> str:
    """The clause the alert carries after the numbers."""
    if att["cause"] == "RECORD_MOVED" and att["fields"]:
        shown = "; ".join(att["fields"][:limit])
        more = f" and {len(att['fields']) - limit} more" if len(att["fields"]) > limit else ""
        return f"{att['why']}: {shown}{more}"
    return att["why"]
