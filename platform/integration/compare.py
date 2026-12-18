"""Properties side by side: the same facts read from each property's own workspace, each row with its basis.

There is no combined score and no order of merit: the columns keep the order the properties were asked for. A fact
a property's records do not hold says "not held"; a tab the workspace's plan does not include says "restricted".
"""
from __future__ import annotations

NOT_HELD = "not held"
RESTRICTED = "restricted (not in the plan)"
NOTE = ("side by side, as each property's own workspace reads it; no combined score, and the columns keep the order "
        "they were asked in")


def _tab(w: dict, name: str) -> dict | None:
    """A tab, or None when the plan restricts it."""
    t = w["tabs"].get(name) or {}
    return None if (t.get("availability") or {}).get("status") == "restricted" else t


def _requirement(w: dict) -> str:
    r = w["tabs"]["overview"].get("requirement")
    return f"{r['requirement_acres']} acres: {r['status'].replace('_', ' ')}" if r else "none asked"


def _water(w: dict, key: str):
    st = (w["tabs"]["water"].get("readiness_water") or {}).get("stamps")
    return (st.get(key) or "none mapped") if st else NOT_HELD


def _wells(w: dict) -> str:
    if _tab(w, "minerals") is None:
        return RESTRICTED
    m = w["tabs"]["overview"].get("minerals") or {}
    if m.get("wells_on_tract") is not None:
        return f"{m['wells_on_tract']} on the tract, {m.get('laterals_under') or 0} laterals under it"
    if m.get("wells_near") is not None:
        return f"{m['wells_near']} within a mile of the point (on or off the tract not known)"
    return NOT_HELD


def _disputed(w: dict):
    mt = _tab(w, "minerals")
    if mt is None:
        return RESTRICTED
    wl = (mt.get("wells") or {}).get("wells") or []
    if any((x.get("placement") or {}).get("kind") == "near" for x in wl):
        return "not known (no outline)"
    return sum(1 for x in wl if (x.get("placement") or {}).get("kind") == "disputed")


def _records(w: dict) -> str:
    if _tab(w, "title") is None:
        return RESTRICTED
    ti = w["tabs"]["overview"].get("title") or {}
    if "instruments" in ti:
        return f"{ti['instruments']} instruments, {ti.get('located_now')} located (as of the reconciliation)"
    if "documents" in ti:
        return f"{ti['documents']} documents linked to the accounts; no dossier"
    return NOT_HELD


def _nearest(w: dict, layer: str) -> str:
    for x in (w["tabs"].get("infrastructure") or {}).get("nearest") or []:
        if x.get("layer") == layer and x.get("distance_mi") is not None:
            return f"{x.get('name') or x.get('what')}, {x['distance_mi']:,.1f} mi"
    return NOT_HELD


ROWS = (
    ("Kind", "", lambda w: "researched (a dossier)" if w.get("dossier") else "an appraisal account (no dossier)"),
    ("County", "", lambda w: w["county"]),
    ("Accounts on the outline", "reported", lambda w: len(w["tabs"]["ownership"].get("surface_accounts") or [])),
    ("Mapped acres", "measured", lambda w: w["tabs"]["overview"]["acreage"].get("mapped_acres")),
    ("Appraisal acres", "reported", lambda w: w["tabs"]["overview"]["acreage"].get("appraisal_acres")),
    ("Difference (acres)", "measured", lambda w: w["tabs"]["overview"]["acreage"].get("discrepancy_acres")),
    ("Requirement", "", _requirement),
    ("Groundwater district", "reported", lambda w: _water(w, "parcel.gcd")),
    ("Major aquifer", "reported", lambda w: _water(w, "parcel.major_aquifer")),
    ("Readiness Water score", "estimated", lambda w: (w["tabs"]["water"].get("readiness_water") or {}).get("score")),
    ("Wells", "reported", _wells),
    ("Disputed well placements", "reported", _disputed),
    ("Records", "reported", _records),
    ("Nearest state or US highway", "measured from the point", lambda w: _nearest(w, "highways")),
    ("Nearest rail line", "measured from the point", lambda w: _nearest(w, "rail")),
    ("Risks listed", "", lambda w: len(w["tabs"]["risks"].get("risks") or [])),
    ("Checklist items", "", lambda w: len(w.get("checklist") or [])),
)


def compare(workspaces: list[dict]) -> dict:
    """The rows of facts for each workspace, in the order given."""
    rows = []
    for label, basis, fn in ROWS:
        vals = []
        for w in workspaces:
            try:
                v = fn(w)
            except (KeyError, TypeError, AttributeError):
                v = None
            vals.append(NOT_HELD if v is None else v)
        rows.append({"label": label, "basis": basis, "values": vals})
    return {"columns": [{"uid": w["uid"], "title": w["title"]} for w in workspaces], "rows": rows, "note": NOTE}
