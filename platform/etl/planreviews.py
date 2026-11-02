"""TCEQ water-system plan reviews for a public water system, read at render
time from data/water/plan_reviews.json (build_plan_reviews.py) and said on
the water-system line by PWS id.

What a line may say. That plans for this system were submitted to TCEQ and
when TCEQ acted on them; what each plan was, in TCEQ's own description; the
size a description states, as the size of a submitted design; which plans
are waiting for review. What it may not say: that anything is built, in
service, or has room for another connection, or that this tract could be
served — a plan review answers none of that, and the clause says so. The
status and type codes are printed raw because TCEQ does not publish their
legend with the record.
"""
from __future__ import annotations

import datetime as _dt
import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "plan_reviews.json")
INFRA = ("elevated storage", "ground storage", "standpipe", "well", "pump station", "plant", "transmission line", "interconnect")
TAIL = ("each a record that a plan was put to TCEQ and when TCEQ acted — not a capacity figure, not what is built or in service, "
        "and not an approval or a will-serve for this tract; a size is the one a description states for a submitted design; "
        "TCEQ's status and type codes are printed raw because their legend is not published with the record; "
        "the system's own capacity statement (production, storage and pumping against its connections) is the record that answers capacity, and only the utility holds it")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "by_pws": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def system(pwsid) -> dict | None:
    return (_load().get("by_pws") or {}).get(str(pwsid or "").strip().upper())


def _doc(d: dict) -> str:
    bits = [f"log {d['log']}" if d.get("log") else f"document {d['doc_id']}"]
    if d.get("received"):
        bits.append(f"received {d['received']}")
    if d.get("final_action"):
        bits.append(f"final action {d['final_action']}")
    if d.get("status_code"):
        bits.append(f"status code {d['status_code']}")
    size = "; ".join(s["text"] for s in d.get("stated_sizes") or [])
    return f"\"{d.get('description') or 'no description'}\" ({', '.join(bits)}{'; size stated: ' + size if size else ''})"


def infrastructure(s: dict, since_years: int = 10, today: str | None = None) -> list[dict]:
    """The documents whose own description names storage, a well, a pump
    station, a plant, a transmission line or an interconnect, newest first,
    within `since_years` — one per chain, so a resubmission is not a second
    project."""
    today = today or _dt.date.today().isoformat()
    cutoff = f"{int(today[:4]) - since_years}{today[4:]}"
    member = {}
    for i, g in enumerate(s.get("chain_members") or []):
        for doc in g:
            member[doc] = i
    seen, out = set(), []
    for d in s.get("documents") or []:
        if (d.get("received") or "") < cutoff or not any(w in INFRA for w in d.get("description_words") or []):
            continue
        key = member.get(d["doc_id"], f"solo:{d['doc_id']}")
        if key in seen:
            continue
        seen.add(key)
        out.append(d)
    return out


def clause(pwsid, today: str | None = None) -> str:
    s = system(pwsid)
    m = meta()
    if not s:
        return ""
    when = m.get("retrieved") or m.get("built") or "undated"
    docs = s.get("documents") or []
    pid = str(pwsid).strip().upper()
    if not docs:
        return (f"; TCEQ plan reviews: none listed for {pid} under the site name {s.get('name_used')!r} in TCEQ's Water District Database (read {when}) — "
                f"a plan filed under another site name would not be found this way, so this is not a finding that none exists")
    first, last = (s.get("first_received") or "?")[:4], (s.get("last_received") or "?")[:4]
    out = (f"; TCEQ plan reviews for {pid} (Water District Database, read {when}): {len(docs)} water-system plan document{'s' if len(docs) != 1 else ''} "
           f"received {first}–{last}, {s.get('chains')} once resubmissions and completion reports are joined by their reference log numbers; "
           f"latest: " + "; ".join(_doc(d) for d in docs[:2]))
    inf = [d for d in infrastructure(s, today=today) if d not in docs[:2]][:3]
    if inf:
        out += "; storage, supply and plant work in the last ten years, as TCEQ described it: " + "; ".join(_doc(d) for d in inf)
    pend = s.get("pending") or []
    if pend:
        out += (f"; waiting for TCEQ review on {m.get('pending_report_date') or when}: "
                + "; ".join(f"log {p['log']} received {p.get('received') or '?'}" + (f", review estimated {p['estimated_review']}" if p.get("estimated_review") else "") for p in pend[:3]))
    return out + " — " + TAIL
