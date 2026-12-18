"""The limited public preview: what a visitor may see without signing in, for the website's components.

Served only when ACRE_INTEGRATION_PREVIEW is on, with the integration. It answers from the same records as the
workspace but says only what shows the platform's reach without giving its work away: whether a tract is held and
what is held for it and its county (counts, dates, public names of districts), how many tracts a project would
meet (never which), the coverage explorer, and one worked demonstration, the Martin County pilot tract, built
from its records. Never a party's name, a document reference, a list of tracts, or a figure a paid plan reads
for any other tract.

Each search and each demonstration request is counted as an event, with no address, agent or name: only the
kind, the time, the county, the outcome and the visitor's own random session token. From these, search
completion and qualified demonstration requests are measured (analytics()). A demonstration request keeps what
the visitor typed for a reply, for the operator's workspace alone, and sends nothing.
"""
from __future__ import annotations

import os
import re
import threading
import time

from . import monitor as MON

RATE = {"read": (60, 60.0), "request": (5, 3600.0)}       # requests per window (seconds), per client address
DEMO_ACRES = 630.0        # the pilot's question, is it a 630-acre tract: a scenario's figure, not a record's
SESSION = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
EMAIL = re.compile(r"^[^@\s<>\"]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")
ROLES = ("developer", "investor", "broker", "operator", "utility", "public agency", "consultant", "other")
NEXT = "sign in to read the tract, or request a demonstration"
NEXT_FIND = "sign in to see which tracts, and why, or request a demonstration"
NOT_A = "a preview: what is held, never the reading itself; not a title opinion, an appraisal or a water supply"

_hits: dict = {}
_lock = threading.Lock()


def client(headers, host: str | None) -> str:
    """The address a limit keys on: behind a proxy the LAST X-Forwarded-For entry (the one the proxy appended),
    never the first, which the caller chooses; as the portal's own sign-in throttle does."""
    fwd = headers.get("x-forwarded-for")
    if fwd:
        parts = [x.strip() for x in fwd.split(",") if x.strip()]
        if parts:
            return parts[-1]
    return host or "?"


def limited(addr: str, kind: str, now: float | None = None) -> int:
    """Seconds to wait when this address has used its allowance for the kind, else 0 (and the use is counted)."""
    n, window = RATE[kind]
    t = time.time() if now is None else now
    with _lock:
        seen = [x for x in _hits.get((addr, kind), []) if t - x < window]
        if len(seen) >= n:
            _hits[(addr, kind)] = seen
            return max(1, int(window - (t - seen[0])) + 1)
        seen.append(t)
        _hits[(addr, kind)] = seen
        if len(_hits) > 50000:                                 # a flood of addresses never grows the table without end
            for k in list(_hits)[:25000]:
                _hits.pop(k, None)
    return 0


def origins(env=None) -> set[str]:
    """The website origins allowed to call the preview from a browser (ACRE_PREVIEW_ORIGINS, comma-separated)."""
    raw = (env if env is not None else os.environ).get("ACRE_PREVIEW_ORIGINS", "")
    return {o.strip().rstrip("/") for o in raw.split(",") if o.strip().startswith(("https://", "http://"))}


def session(token: str | None) -> str | None:
    """The visitor's own random token, kept only when it looks like one; anything else is dropped."""
    t = (token or "").strip()
    return t if SESSION.match(t) else None


def holds(ws: dict) -> list[str]:
    """What the platform holds for a tract, said as counts, dates and public names: never the reading itself."""
    s = MON.snapshot(ws)
    ti, wl, wa = s["title"], s["wells"], s["water"]
    out = []
    if "instruments" in ti:
        out.append(f"a research dossier: {ti['instruments']} recorded instruments in its register (as of "
                   f"{ti.get('register_as_of') or 'unknown'}), {ti.get('located_now') or 0} of them located in the "
                   f"county's archive")
    elif "documents" in ti:
        out.append(f"{ti['documents']} recorded documents the county archive's links tie to its accounts (links of "
                   f"{ti.get('links_as_of') or 'unknown'})")
    if wl.get("listed"):
        out.append(f"{wl['listed']} wells on its list from the Railroad Commission's records" +
                   (f", {wl['disputed']} of them placed differently by two sources" if wl.get("disputed") else ""))
    if wa.get("district"):
        out.append(f"groundwater district: {wa['district']}" +
                   (f"; major aquifer: {wa['aquifer']}" if wa.get("aquifer") else ""))
    out.append("two acreage measures, the appraisal roll's and the mapped outline's, held against a requirement")
    return out


def demonstration(ws: dict) -> dict:
    """The Martin County pilot tract, step by step, from its records: the one tract the preview reads in full,
    to show how a reading is made. Counts, dates, acreage and statuses; no party, no document reference."""
    t = ws.get("tabs") or {}
    ov = t.get("overview") or {}
    ac = ov.get("acreage") or {}
    req = ov.get("requirement") or {}
    s = MON.snapshot(ws)
    ti, wl, wa = s["title"], s["wells"], s["water"]
    status = str(req.get("status") or "unknown").replace("_", " ")
    need = req.get("requirement_acres")
    need_s = f"{need:g}" if isinstance(need, (int, float)) else str(need)
    reason = str(req.get("reason") or "no reason is recorded").rstrip(".")
    pairs = ti.get("lease_release") or 0
    disputed = wl.get("disputed") or 0
    steps = [
        {"step": "Find the tract by its survey", "basis": "reported",
         "text": f"{ws.get('title')}: the county's survey numbers lead to one research dossier."},
        {"step": "Measure it two ways", "basis": "measured",
         "text": f"The mapped outline holds {ac.get('mapped_acres')} acres; the appraisal roll's accounts add to "
                 f"{ac.get('appraisal_acres')} acres; they differ by {ac.get('discrepancy_acres')} acres "
                 f"({ac.get('discrepancy_pct')}%)."},
        {"step": "Hold it to a requirement", "basis": "measured",
         "text": f"A {need_s}-acre requirement is {status}. {reason[:1].upper() + reason[1:]}. The platform does "
                 f"not call an unresolved tract a match."},
        {"step": "Read its title record", "basis": "reported",
         "text": f"{ti.get('instruments')} recorded instruments in the register as of {ti.get('register_as_of')}, "
                 f"{ti.get('located_now')} located in the county's archive; {pairs} "
                 f"{'lease linked to its release' if pairs == 1 else 'leases linked to their releases'}. Parties "
                 f"are withheld."},
        {"step": "Place its wells", "basis": "reported",
         "text": f"{wl.get('listed')} wells on the tract's list from the Railroad Commission's records" + (
                 f"; {disputed} placed differently by the Commission's map and their permits, shown as disputed, "
                 f"never as on the tract." if disputed else "; the map and the permits agree on each.")},
        {"step": "Read its water", "basis": "reported",
         "text": f"Groundwater district {wa.get('district')}; major aquifer {wa.get('aquifer')}. The oilfield water "
                 f"lens and the Readiness Water score are read apart, and neither is a supply."},
    ]
    return {"title": ws.get("title"), "uid": ws.get("uid"), "steps": steps,
            "note": "a demonstration made from the records held for the Martin County pilot tract; not a title "
                    "opinion, an appraisal or a water supply, and no party is named"}


def analytics(events: list[dict], requests: list[dict], since: float | None = None) -> dict:
    """Search completion and qualified demonstration requests, from the events alone.

    A search is a preview check or a project description. It is complete when it finds something: a check that
    finds the tract, or a project some tract meets. A demonstration request is qualified when its session
    completed a search before it."""
    ev = [e for e in events if since is None or e["at"] >= since]
    searches = [e for e in ev if e["kind"] in ("check", "find")]
    done = [e for e in searches if e.get("outcome") in ("found", "met")]
    done_sessions = {e["session"] for e in done if e.get("session")}
    rq = [r for r in requests if since is None or r["at"] >= since]
    qualified = [r for r in rq if r.get("session") and any(
        e["session"] == r["session"] and e["at"] <= r["at"] for e in done)]
    rate = (lambda a, b: round(a / b, 3) if b else None)
    return {"searches": len(searches), "completed": len(done), "completion_rate": rate(len(done), len(searches)),
            "by_kind": {k: {"searches": sum(1 for e in searches if e["kind"] == k),
                            "completed": sum(1 for e in done if e["kind"] == k)} for k in ("check", "find")},
            "sessions_completing_a_search": len(done_sessions), "demo_requests": len(rq),
            "qualified_requests": len(qualified),
            "conversion_rate": rate(len({r["session"] for r in qualified}), len(done_sessions)),
            "definitions": {
                "completed": "a check that found the tract, or a project description some tract meets",
                "qualified": "a demonstration request whose session completed a search before it",
                "conversion_rate": "sessions with a qualified request, over sessions that completed a search"}}


def validate_request(d: dict, known_counties: set[str]) -> tuple[dict | None, str | None]:
    """A demonstration request as the visitor typed it, cut to size; or the reason it cannot be kept."""
    email = str(d.get("email") or "").strip()
    if not EMAIL.match(email):
        return None, "an e-mail address to reply to is needed"
    role = str(d.get("role") or "").strip().lower()
    if role and role not in ROLES:
        return None, f"role is one of: {', '.join(ROLES)}"
    raw = d.get("counties") or []
    if isinstance(raw, str):
        raw = raw.split(",")
    counties = []
    for c in raw[:20] if isinstance(raw, list) else []:
        c = str(c).strip()
        if c and c.lower() not in known_counties:
            return None, f"{c[:40]!r} is not a Texas county"
        if c:
            counties.append(c)
    return {"email": email[:254], "role": role or None, "organisation": str(d.get("organisation") or "")[:120] or None,
            "use": str(d.get("use") or "")[:500] or None, "counties": counties,
            "note": str(d.get("note") or "")[:1000] or None, "session": session(d.get("session"))}, None
