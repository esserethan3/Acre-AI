#!/usr/bin/env python3
"""
digest — what changed in a workspace over a window (a week by default): the
alerts by kind, the sites that joined a pipeline and the stage moves, the
offers sent and answered, the documents read and what they found, the
questions answered and verified, the deadlines met and missed, the memos
written. One structured summary (`build`), the same as a markdown page for an
email (`markdown`), a Digest page and a Home card in the portal, and a daily
`digest` webhook event the monitor posts to the endpoints that subscribe.

A consultant's digest covers the projects they are on: the sites in those
projects and the alerts about them. Nothing here is licensed roll data or
about an owner — counties, accounts, scores, stages, prices and counts.

Where a presentation is on (present.py, handed to build as `shown`) the digest is
told without the scoring model: no score, verdict or alert of its own, the
documents' findings counted and not weighed in their list, a memo written with
the scores not listed; an offer without its amount; and a line the presentation
does not show says so in its place. The daily webhook's digest is the workspace's
own and stays whole.
"""
from __future__ import annotations
import json, os, sys, time
from typing import Any, Callable

_ETL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "etl")
if _ETL not in sys.path:                                  # this module is loaded by itself too, without app.py's path
    sys.path.append(_ETL)
import ccnprovider                                        # noqa: E402
import texasday                                           # noqa: E402

DAYS_MAX = 90
LIST = 12                       # rows kept per section
STALE_DAYS = 30                  # a live site that has not moved in this many days is sitting still (the board and the Sites list mark it stale)

STAGE_LABEL = {"identified": "Identified", "viewed": "Viewed", "contacted": "Contacted", "interested": "Interested", "loi": "LOI", "diligence": "Diligence", "rejected": "Rejected", "closed": "Closed"}
ALERT_LABEL = {"new_tier1": "entered Tier 1", "left_tier1": "left Tier 1", "site_changed": "score moved", "deadline": "deadline", "diligence": "document finding",
               "number_gone": "number no longer listed", "search_read": "read differently", "assigned": "assigned",
               "mention": "mentioned", "list_entered": "now meets a search",
               "list_left": "no longer meets a search"}
OFFER_LABEL = {"loi": "letter of intent", "offer": "offer to purchase", "counter": "counter"}   # offers.KINDS in a line


def _day(t: float | None) -> str:
    return texasday.day(t) if t else ""


def build(q: Callable[..., list], ws_id: int, days: float = 7.0, project_ids: list[int] | None = None,
          now: float | None = None, user_id: int | None = None, shown: Any = None, guest: Any = None) -> dict:
    """The window's changes. project_ids limits the sites, moves, offers, documents, answers, tasks and alerts to those
    projects (a consultant's view); None is the whole workspace. `shown` is the presentation that is on (the module
    note), or None; `guest` (guest.py) is given for an outside consultant, whose digest says nothing of the
    negotiation."""
    now = now or time.time(); since = now - days * 86400
    scoped = project_ids is not None
    ids = list(project_ids or []) or [-1]
    ph = ",".join("?" * len(ids))
    site_in = f"and s.project_id in ({ph})" if scoped else ""
    sargs: tuple = tuple(ids) if scoped else ()

    # alerts, by kind, newest first
    # an alert addressed to one person (an assignment, a mention) is in that person's digest alone; the workspace's are in everyone's
    mine = "and (a.user_id is null or a.user_id=?)"
    own = (user_id or -1,) if guest else ()              # the reader, whom guest.py's clauses ask for
    if scoped:
        arows = q("select a.kind, a.text, a.at, a.data_json from alerts a left join saved_searches ss on "
                  "ss.id=a.saved_search_id left join sites t on t.id=a.site_id "
                  f"where a.workspace_id=? and a.at>=? {mine} and (ss.project_id in ({ph}) or t.project_id in ({ph}))"
                  + (guest.ALERTS if guest else "") + " order by a.at desc",
                  (ws_id, since, user_id or -1, *ids, *ids, *own))
        if guest:
            guest.alerts(arows)
    else:
        arows = q(f"select a.kind, a.text, a.at, a.data_json from alerts a where a.workspace_id=? and a.at>=? {mine} order by a.at desc", (ws_id, since, user_id or -1))
    if shown:
        arows = shown.alerts_told([a for a in arows if a["kind"] not in shown.SCORE_KINDS])
    by_kind: dict = {}
    for a in arows:
        by_kind[a["kind"]] = by_kind.get(a["kind"], 0) + 1
    alerts = {"total": len(arows), "by_kind": by_kind,
              "latest": [{"kind": a["kind"], "label": ALERT_LABEL.get(a["kind"], a["kind"]), "text": a["text"], "at": a["at"], "day": _day(a["at"]),
                          "county": (json.loads(a["data_json"] or "{}") or {}).get("county"), "apn": (json.loads(a["data_json"] or "{}") or {}).get("apn")} for a in arows[:LIST]]}

    # sites that joined a pipeline
    added = q(f"select s.id, s.county, s.apn, s.acres, s.readiness, s.verdict, s.stage, s.added, p.name as project, s.project_id from sites s left join projects p on p.id=s.project_id "
              f"where s.workspace_id=? and s.added>=? {site_in} order by s.added desc", (ws_id, since, *sargs))
    sites = {"added": len(added), "likely_go": sum(1 for s in added if s.get("verdict") == "LIKELY GO"),
             "list": [{k: s.get(k) for k in ("id", "county", "apn", "acres", "readiness", "verdict", "stage", "project", "project_id")} | {"day": _day(s.get("added"))} for s in added[:LIST]]}
    if shown:
        sites.pop("likely_go")
        for s in sites["list"]:
            s.pop("readiness"); s.pop("verdict")

    # stage moves
    mv = q(f"select e.at, e.text, s.county, s.apn, s.stage, s.stage_reason, p.name as project, s.project_id, u.name as who from site_events e join sites s on s.id=e.site_id left join projects p on p.id=s.project_id "
           f"left join users u on u.id=e.user_id where e.kind='stage' and e.at>=? and s.workspace_id=? {site_in} order by e.at desc", (since, ws_id, *sargs))
    if guest:
        for m in mv:
            m["text"] = guest.said(m["text"])
    to_stage: dict = {}
    for m in mv:
        dest = (m["text"] or "").split("→", 1)[1].split(":", 1)[0].strip() if "→" in (m["text"] or "") else ""
        if dest:
            to_stage[dest] = to_stage.get(dest, 0) + 1
    if shown:
        shown.marked(mv, "text")
    moves = {"n": len(mv), "to_stage": to_stage, "rejected": to_stage.get("rejected", 0), "closed": to_stage.get("closed", 0),
             "list": [{"county": m["county"], "apn": m["apn"], "text": m["text"], "project": m["project"], "project_id": m["project_id"], "who": m["who"], "day": _day(m["at"])} for m in mv[:LIST]]}

    # offers and counters
    of = q(f"select o.kind, o.direction, o.price, o.acres, o.status, o.sent_at, o.responded_at, o.updated, o.county, o.apn from offers o left join sites s on s.id=o.site_id "
           f"where o.workspace_id=? and coalesce(o.updated, o.created)>=? {site_in} order by coalesce(o.updated, o.created) desc", (ws_id, since, *sargs))
    if guest:
        of = []
    ost: dict = {}
    for o in of:
        ost[o["status"]] = ost.get(o["status"], 0) + 1
    offers = {"n": len(of), "by_status": ost, "sent": sum(1 for o in of if o.get("sent_at") and o["sent_at"] >= since and o["direction"] == "out"),
              "received": sum(1 for o in of if o["direction"] == "in"), "accepted": ost.get("accepted", 0),
              "list": [{"county": o["county"], "apn": o["apn"], "kind": o["kind"], "direction": o["direction"], "price": o["price"], "acres": o["acres"], "status": o["status"], "day": _day(o.get("updated"))} for o in of[:LIST]]}
    if shown:
        for o in offers["list"]:
            o.pop("price")

    # documents read
    dc = q(f"select d.kind, d.name, d.county, d.apn, d.uploaded, d.findings_json from documents d left join sites s on s.id=d.site_id where d.workspace_id=? and d.uploaded>=? {site_in} order by d.uploaded desc", (ws_id, since, *sargs))
    blocking = material = 0
    for d in dc:
        for f in json.loads(d.get("findings_json") or "[]") or []:
            blocking += 1 if f.get("severity") == "blocking" else 0; material += 1 if f.get("severity") == "material" else 0
    documents = {"n": len(dc), "blocking": blocking, "material": material,
                 "list": [{"county": d["county"], "apn": d["apn"], "kind": d["kind"], "name": d["name"], "day": _day(d["uploaded"]),
                           "findings": len(json.loads(d.get("findings_json") or "[]") or [])} for d in dc[:LIST]]}
    if shown:
        documents.pop("blocking"); documents.pop("material")

    # answers: the research agent's questions and the verification workflow's requests
    rs = q(f"select r.status, r.answered_at, r.verified_at from research r left join sites s on s.id=r.site_id where r.workspace_id=? and (r.answered_at>=? or r.verified_at>=?) {site_in}", (ws_id, since, since, *sargs))
    rq = q(f"select r.status, r.sent_at, r.response_at, r.kind, r.authority, r.county, r.apn from requests r left join sites s on s.id=r.site_id where r.workspace_id=? and (r.sent_at>=? or r.response_at>=?) {site_in} order by coalesce(r.response_at, r.sent_at) desc",
           (ws_id, since, since, *sargs))
    answers = {"answered": sum(1 for r in rs if r.get("answered_at") and r["answered_at"] >= since), "verified": sum(1 for r in rs if r.get("verified_at") and r["verified_at"] >= since),
               "requests_sent": sum(1 for r in rq if r.get("sent_at") and r["sent_at"] >= since), "requests_answered": sum(1 for r in rq if r.get("response_at") and r["response_at"] >= since),
               "list": [{"county": r["county"], "apn": r["apn"], "kind": r["kind"], "authority": r["authority"], "status": r["status"], "day": _day(r.get("response_at") or r.get("sent_at"))} for r in rq[:LIST]]}

    # deadlines
    tk = q("select t.title, t.due_at, t.done_at, t.county, t.apn from tasks t left join sites s on s.id=t.site_id "
           f"where t.workspace_id=? {site_in} and (t.done_at>=? or (t.done_at is null and t.due_at is not null "
           "and t.due_at<=?))" + (guest.TASKS if guest else ""), (ws_id, *sargs, since, now + 7 * 86400, *own))
    if shown:
        shown.marked(tk, "title")
    today = texasday.midnight(now)
    tasks = {"done": sum(1 for t in tk if t.get("done_at") and t["done_at"] >= since), "overdue": sum(1 for t in tk if not t.get("done_at") and t["due_at"] < today),
             "due_week": sum(1 for t in tk if not t.get("done_at") and today <= t["due_at"] <= now + 7 * 86400),
             "list": sorted([{"title": t["title"], "county": t["county"], "apn": t["apn"], "day": _day(t["due_at"]), "state": "done" if t.get("done_at") else ("overdue" if t["due_at"] < today else "due")}
                             for t in tk if not t.get("done_at")], key=lambda t: t["day"])[:LIST]}

    # sites sitting still: at a live stage for STALE_DAYS or more, the longest-waiting first
    st = q(f"select s.id, s.county, s.apn, s.stage, s.stage_at, s.added, p.name as project, s.project_id from sites s left join projects p on p.id=s.project_id "
           f"where s.workspace_id=? and coalesce(p.archived, 0)=0 and s.stage not in ('rejected', 'closed') and coalesce(s.stage_at, s.added, ?) <= ? {site_in} "
           f"order by coalesce(s.stage_at, s.added, ?) asc", (ws_id, now, now - STALE_DAYS * 86400, *sargs, now))
    sitting = {"n": len(st), "days": STALE_DAYS,
               "list": [{"id": x["id"], "county": x["county"], "apn": x["apn"], "stage": x["stage"], "project": x.get("project"), "project_id": x.get("project_id"),
                         "days": int(max(0.0, now - (x.get("stage_at") or x.get("added") or now)) // 86400)} for x in st[:LIST]]}

    # memos
    theirs = f"and (r.project_id in ({ph}) or r.site_id in (select id from sites where project_id in ({ph})))"
    rp = q("select r.title, r.token, r.created, r.county, r.apn, r.project_id, r.kind, r.path, r.guest_token from reports r "
           f"where r.workspace_id=? and r.created>=? {theirs if scoped else ''} order by r.created desc",
           (ws_id, since, *ids, *ids) if scoped else (ws_id, since))
    if guest:
        rp = guest.memos(rp)
    if shown:                                             # as on the Reports page: a scored memo is not listed
        rp = shown.told_memos(rp)
    reports = {"n": len(rp), "list": [{"title": r["title"], "token": r["token"], "day": _day(r["created"]), "county": r["county"], "apn": r["apn"], "project_id": r["project_id"]} for r in rp[:LIST]]}

    # searches run: a presentation's own runs; in the workspace's own digest (the monitor's, whichever portal it runs
    # beside) those of either
    ran = "list_run" if shown else "max(coalesce(last_run, 0), coalesce(list_run, 0))"
    sr = q(f"select count(*) as n from saved_searches where workspace_id=? and {ran}>=?"
           + (f" and project_id in ({ph})" if scoped else ""), (ws_id, since, *ids) if scoped else (ws_id, since))
    searches = {"run": int((sr[0]["n"] if sr else 0) or 0)}

    quiet = not (alerts["total"] or sites["added"] or moves["n"] or offers["n"] or documents["n"] or answers["answered"] or answers["verified"] or answers["requests_sent"] or answers["requests_answered"] or tasks["done"] or reports["n"])
    return {"days": days, "from": _day(since), "to": _day(now), "since": since, "at": now, "scoped": scoped, "quiet": quiet, "headline": headline(alerts, sites, moves, offers, documents, tasks),
            "alerts": alerts, "sites": sites, "moves": moves, "offers": offers, "documents": documents, "answers": answers, "tasks": tasks, "sitting": sitting, "reports": reports, "searches": searches}


def headline(alerts: dict, sites: dict, moves: dict, offers: dict, documents: dict, tasks: dict) -> str:
    """One sentence for the Home card, the webhook's text and the markdown's first line."""
    bits = []; scored = "likely_go" in sites               # without it, the digest of a presentation (the module note)
    if sites["added"] and not scored:
        bits.append(f"{sites['added']} site{'s' if sites['added'] != 1 else ''} added to "
                    f"{'projects' if sites['added'] != 1 else 'a project'}")
    elif sites["added"]:
        bits.append(f"{sites['added']} site{'s' if sites['added'] != 1 else ''} joined a pipeline" + (f" ({sites['likely_go']} likely go)" if sites["likely_go"] else ""))
    if moves["n"]:
        bits.append(f"{moves['n']} stage move{'s' if moves['n'] != 1 else ''}" + (f" ({moves['rejected']} rejected)" if moves["rejected"] else "") + (f" ({moves['closed']} closed)" if moves["closed"] else ""))
    if offers["n"]:
        bits.append(f"{offers['n']} offer{'s' if offers['n'] != 1 else ''} moved" + (f", {offers['accepted']} accepted" if offers["accepted"] else ""))
    if documents["n"]:
        n = documents.get("blocking") or 0
        bits.append(f"{documents['n']} document{'s' if documents['n'] != 1 else ''} read"
                    + (f" ({n} blocking finding{'s' if n != 1 else ''})" if n else ""))
    if alerts["total"]:
        bits.append(f"{alerts['total']} alert{'s' if alerts['total'] != 1 else ''}")
    if tasks["overdue"]:
        bits.append(f"{tasks['overdue']} deadline{'s' if tasks['overdue'] != 1 else ''} overdue")
    if not bits and not scored:
        return "a quiet week — nothing was added, moved, answered or read"
    return "; ".join(bits) if bits else "a quiet week — nothing joined, moved, answered or was read"


def _money(v) -> str:
    try:
        return f"${float(v):,.0f}"
    except (TypeError, ValueError):
        return "—"


def markdown(d: dict, workspace: str = "") -> str:
    """The digest as a page to paste into an email."""
    L = [f"# Acre digest — {d['from']} to {d['to']}" + (f" — {workspace}" if workspace else ""), "", d["headline"] + ".", ""]
    scored = "likely_go" in d["sites"]                    # without it, the digest of a presentation (the module note)
    if d["sites"]["added"] and not scored:
        L += [f"## Sites added to projects ({d['sites']['added']})", "",
              "| Day | Site | Acres | Project |", "|---|---|---|---|"]
        L += [f"| {s['day']} | {s['county']} {s['apn']} | "
              f"{'—' if s.get('acres') is None else format(s['acres'], ',.1f')} | {s['project'] or '—'} |"
              for s in d["sites"]["list"]]
        L.append("")
    elif d["sites"]["added"]:
        L += [f"## Sites that joined a pipeline ({d['sites']['added']})", "", "| Day | Site | Project | Score | Verdict |", "|---|---|---|---|---|"]
        L += [f"| {s['day']} | {s['county']} {s['apn']} | {s['project'] or '—'} | {round(s['readiness']) if s.get('readiness') is not None else '—'} | {s['verdict'] or '—'} |" for s in d["sites"]["list"]]
        L.append("")
    if d["moves"]["n"]:
        L += [f"## Stage moves ({d['moves']['n']})", ""] + [f"- {m['day']} — {m['county']} {m['apn']}: {m['text']}" + (f" ({m['who']})" if m.get("who") else "") for m in d["moves"]["list"]] + [""]
    if d["offers"]["n"]:
        L += [f"## Offers ({d['offers']['n']}: {', '.join(f'{v} {k}' for k, v in d['offers']['by_status'].items())})", ""]
        # in a presentation by its name and where it stands: "loi sent, draft" was said of a letter that had not gone
        L += [f"- {o['day']} — {o['county']} {o['apn']}: "
              + (f"{o['kind']} {'from the other side' if o['direction'] == 'in' else 'sent'}, {_money(o['price'])}, "
                 if scored else OFFER_LABEL.get(str(o["kind"]), str(o["kind"]))
                 + (" from the other side, " if o["direction"] == "in" else ", "))
              + f"{o['status']}" for o in d["offers"]["list"]] + [""]
    if d["documents"]["n"]:
        weighed = "; {blocking} blocking, {material} material findings".format(**d["documents"]) if scored else ""
        L += [f"## Documents read ({d['documents']['n']}{weighed})", ""]
        L += [f"- {x['day']} — {x['county']} {x['apn']}: {x['kind']} “{x['name']}”, {x['findings']} finding{'s' if x['findings'] != 1 else ''}" for x in d["documents"]["list"]] + [""]
    a = d["answers"]
    if a["answered"] or a["verified"] or a["requests_sent"] or a["requests_answered"]:
        L += ["## Questions and requests", "", f"- {a['answered']} question{'s' if a['answered'] != 1 else ''} answered, {a['verified']} verified; {a['requests_sent']} request{'s' if a['requests_sent'] != 1 else ''} sent, {a['requests_answered']} answered"]
        L += [f"- {r['day']} — {r['county']} {r['apn']}: {r['kind']} to "
              f"{ccnprovider.said(r['authority']) or 'the authority'}, {r['status']}" for r in a["list"]] + [""]
    t = d["tasks"]
    L += ["## Deadlines", "", f"- {t['done']} done this window, {t['overdue']} overdue, {t['due_week']} due in the next seven days"]
    L += [f"- {x['day']} — {x['county']} {x['apn']}: {x['title']} ({x['state']})" for x in t["list"]] + [""]
    st = d.get("sitting") or {}
    if st.get("n"):
        L += [f"## Sitting still ({st['n']} site{'s' if st['n'] != 1 else ''} at a live stage for {st['days']} days or more)", ""]
        L += [f"- {x['county']} {x['apn']}: {x['days']} days at {x['stage']}" + (f" ({x['project']})" if x.get("project") else "") for x in st["list"]] + [""]
    if d["reports"]["n"]:
        L += [f"## Memos written ({d['reports']['n']})", ""] + [f"- {r['day']} — {r['title']}" for r in d["reports"]["list"]] + [""]
    if d["alerts"]["total"]:
        L += [f"## Alerts ({d['alerts']['total']}: {', '.join(f'{v} {ALERT_LABEL.get(k, k)}' for k, v in d['alerts']['by_kind'].items())})", ""] + [f"- {x['day']} — {x['text']}" for x in d["alerts"]["latest"]] + [""]
    L += [f"_{d['searches']['run']} saved search{'es' if d['searches']['run'] != 1 else ''} re-run in the window. "
          + ("Counties, accounts, scores and stages only; no owner and no licensed field._" if scored
             else "No owner and no licensed field is in it._"), ""]
    if d.get("kept_back"):
        L += [f"_Not told here: {d['kept_back']['deal']}._", ""]
    return "\n".join(L)
