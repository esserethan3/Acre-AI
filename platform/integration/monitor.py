"""Monitoring a saved property: what its records said when it was saved, and what they say now.

When a property is saved to a workspace, a snapshot of its record facts is kept: the dates of the records it was
read from, its acreage by each measure, its title (instruments, located, open citations; or linked documents),
its wells, its water read and each source's availability. Checking for changes reads the property again and
compares: only a difference between the two reads is a change, and each says what it was and what it is.
Nothing is sent anywhere; a person asks, and the answer lists what was observed. A snapshot holds no party's name.
"""
from __future__ import annotations

import datetime as _dt


def snapshot(ws: dict, today: _dt.date | None = None) -> dict:
    """The record facts of a workspace that a later read can be held against."""
    t = ws.get("tabs") or {}
    o = t.get("overview") or {}
    ac = o.get("acreage") or {}
    ti = t.get("title") or {}
    wl = (t.get("minerals") or {}).get("wells") or {}
    w = (t.get("water") or {}).get("readiness_water") or {}
    if ti.get("source") == "links":
        title = {"documents": len(ti.get("documents") or []), "links_as_of": ti.get("links_as_of"),
                 "lease_release": len(ti.get("lease_release") or [])}
    elif "instruments" in ti:
        made = ti.get("citations_made") or {}
        title = {"instruments": len(ti["instruments"]), "register_as_of": ti.get("register_as_of"),
                 "reconcile_as_of": ti.get("reconcile_as_of"), "located_now": (ti.get("now") or {}).get("located"),
                 "open_citations": sum(v for k, v in made.items() if k in ("not_located", "not_read_yet",
                                                                           "not_delivered")),
                 "lease_release": len(ti.get("lease_release") or [])}
    else:
        title = {"availability": (ti.get("availability") or {}).get("status")}
    wells = wl.get("wells") or []
    return {"taken": (today or _dt.date.today()).isoformat(), "uid": ws.get("uid"),
            "records": dict((t.get("activity") or {}).get("snapshot") or {}),
            "acreage": {"mapped": ac.get("mapped_acres"), "appraisal": ac.get("appraisal_acres")},
            "title": title,
            "wells": {"listed": len(wells), "retrieved": wl.get("retrieved"),
                      "disputed": sum(1 for x in wells if (x.get("placement") or {}).get("kind") == "disputed")},
            "water": {"district": (w.get("stamps") or {}).get("parcel.gcd"),
                      "aquifer": (w.get("stamps") or {}).get("parcel.major_aquifer"),
                      "readiness_water_score": w.get("score")},
            "availability": {k: (v or {}).get("status") for k, v in (ws.get("availability") or {}).items()}}


def _flat(d: dict, pre: str = "") -> dict:
    out = {}
    for k, v in d.items():
        key = f"{pre}{k}"
        if isinstance(v, dict):
            out.update(_flat(v, key + "."))
        else:
            out[key] = v
    return out


def compare(before: dict, after: dict) -> list[dict]:
    """Every fact that differs between two snapshots, as {"what", "before", "after"}; the dates the snapshots were
    taken are not facts of the property and are left out."""
    a = _flat({k: v for k, v in before.items() if k != "taken"})
    b = _flat({k: v for k, v in after.items() if k != "taken"})
    return [{"what": k, "before": a.get(k), "after": b.get(k)}
            for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
