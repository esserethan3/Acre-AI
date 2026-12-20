"""Notices of what the held records add for a workspace: its followed operator numbers, its saved water supplies and
the properties it drafts activity articles for. A notice is made only from a change two reads observed, each change
once, and kept in the workspace's own list. Nothing leaves the machine unless the portal's notice provider is set to
send and its live switch is on (integration/notify.py: the outbox by default; a webhook only when
ACRE_INTEGRATION_NOTIFY_LIVE is on, which needs the operator's authorization).

    POST /api/v1/subsurface/sweep      (analyst or administrator) check what the workspace follows, once
    GET  /api/v1/subsurface/notices    the workspace's notices, newest first, and how many are unread
    python3 platform/subsurface/notices.py --db <portal database>
                                       the same sweep for every workspace, for a scheduler to run after the stores
                                       are refreshed and operators.py --build has run; none is set up here

WHAT MAKES A NOTICE
  - a followed operator number: completions and transfers the stores now list since its start that were neither
    marked seen nor noticed before;
  - a saved water supply that is not closed: horizontal permits near it neither acknowledged nor noticed before;
  - a property the workspace has drafted articles for: a draft or a revision the generator makes from the current
    records (articles.generate), held for review like any other; nothing is published.

Table (created when the module is bound; additive; ROLLBACK drops it):
    subsurface_notices  the kind (operator, alert, article), what it concerns, the items it reports, its summary,
                        the provider and what became of the notice there, when it was read
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from typing import Callable

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))

KINDS = ("operator", "alert", "article")
SCHEMA = """
create table if not exists subsurface_notices (id integer primary key, workspace_id integer not null,
    kind text not null check (kind in ('operator', 'alert', 'article')), target_id integer, target text not null,
    at real not null, items_json text not null, summary text not null, provider text not null, status text not null,
    read_at real);
create index if not exists subsurface_notices_ws on subsurface_notices (workspace_id, at);
"""
ROLLBACK = "drop table if exists subsurface_notices;"
SAID_AS = ("each notice reports what the held records added since the last look, once; it is kept in this workspace. "
           "Nothing is sent unless the deployment's notice provider is set to send and switched on.")


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


class Outbox:
    """Keeps the notice in the workspace's list and sends nothing."""
    name = "outbox"

    def deliver(self, notice: dict) -> str:
        return "kept in the outbox; nothing sent"


def provider():
    """The portal's notice provider (integration/notify.py), so one setting governs every notice; the outbox where
    that module is not present."""
    try:
        from integration import notify as N
    except ImportError:
        return Outbox()
    return N.provider()


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _noticed(q, ws: int, kind: str, target: str) -> set:
    out: set = set()
    for r in q("select items_json from subsurface_notices where workspace_id=? and kind=? and target=?",
               (ws, kind, target)):
        out |= set(json.loads(r["items_json"]))
    return out


def _keep(x, ws: int, kind: str, target_id, target: str, items: list, summary: str, prov) -> dict:
    t = time.time()
    body = {"kind": kind, "target": target, "items": items, "summary": summary, "at": t}
    status = prov.deliver(body)
    nid = x("insert into subsurface_notices (workspace_id, kind, target_id, target, at, items_json, summary, provider, "
            "status) values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ws, kind, target_id, target, t, json.dumps(items), summary, prov.name, status))
    return {"id": nid, **body, "provider": prov.name, "status": status}


def _tables(q) -> set:
    return {r["name"] for r in q("select name from sqlite_master where type='table'")}


def sweep(ws: int, q, q1, x, *, user_id=None, scene_for: Callable | None = None, prov=None) -> dict:
    """Check once what workspace ws follows, and keep a notice of each change not noticed before."""
    from subsurface import alerts as AL, articles as AR, operators as OP

    prov = prov or provider()
    have = _tables(q)
    made: list[dict] = []
    checked = {"operators": 0, "alerts": 0, "properties": 0, "properties_not_opened": 0}
    if "subsurface_operator_watch" in have:
        for r in q("select * from subsurface_operator_watch where workspace_id=? order by id", (ws,)):
            checked["operators"] += 1
            w = OP.row_to_watch(r)
            act = OP.watch_view(w).get("activity")
            if not act:
                continue
            old, seen = _noticed(q, ws, "operator", w["operator_no"]), set(w["seen"])
            items = [k for k in OP.item_keys(act) if k not in seen and k not in old]
            if items:
                comp = sum(1 for k in items if k.startswith("c:"))
                summary = (f"Operator {w['operator_no']}: {_plural(comp, 'completion')} on file and "
                           f"{_plural(len(items) - comp, 'lease or gas well change', 'lease or gas well changes')} "
                           f"since {w['since']}, as the stores hold them")
                made.append(_keep(x, ws, "operator", w["id"], w["operator_no"], items, summary, prov))
    if "subsurface_water_alerts" in have:
        for r in q("select * from subsurface_water_alerts where workspace_id=? and status != 'closed' order by id",
                   (ws,)):
            checked["alerts"] += 1
            a = AL.row_to_alert(r)
            ev = AL.evaluate(a)
            old = _noticed(q, ws, "alert", str(a["id"]))
            items = [p["api"] for p in ev["permits"] if p.get("new") and p["api"] not in old]
            if items:
                summary = (f"{a['label']}: {_plural(len(items), 'horizontal permit')} near the supply, within "
                           f"{a['max_miles']:g} miles, issued since {ev['since']} and not yet acknowledged")
                made.append(_keep(x, ws, "alert", a["id"], str(a["id"]), items, summary, prov))
    if scene_for is not None and "subsurface_articles" in have:
        for r in q("select distinct pid from subsurface_articles where workspace_id=? order by pid", (ws,)):
            checked["properties"] += 1
            pid = r["pid"]
            try:
                sc = scene_for(pid)
            except Exception:  # noqa: BLE001 -- a property that no longer opens is counted, not guessed at
                checked["properties_not_opened"] += 1
                continue
            out = AR.generate(sc, pid, AR.default_since(sc), q, q1, x, workspace_id=ws, user_id=user_id)
            old = _noticed(q, ws, "article", pid)
            items = [str(i) for i in out["created"] + out["revised"] if str(i) not in old]
            if items:
                title = ((sc.get("property") or {}).get("dossier") or {}).get("title") or pid
                summary = (f"{title}: {_plural(len(out['created']), 'new draft')} and "
                           f"{_plural(len(out['revised']), 'revision')} for review from the current records; "
                           "nothing is published")
                made.append(_keep(x, ws, "article", None, pid, items, summary, prov))
    return {"checked": checked, "new": made, "provider": prov.name, "said_as": SAID_AS}


def row_to_notice(r) -> dict:
    d = dict(r)
    return {"id": d["id"], "kind": d["kind"], "target": d["target"], "target_id": d.get("target_id"), "at": d["at"],
            "items": json.loads(d["items_json"]), "summary": d["summary"], "provider": d["provider"],
            "status": d["status"], "read_at": d.get("read_at")}


def main(argv: list[str] | None = None) -> int:
    """Sweep every workspace that follows something, in a portal database a person names."""
    ap = argparse.ArgumentParser(description="Notices for every workspace in a portal database (subsurface).")
    ap.add_argument("--db", required=True, help="the portal's SQLite database")
    ap.add_argument("--radius-mi", type=float, default=3.0, help="the articles' scene radius (default 3)")
    a = ap.parse_args(argv)
    if not os.path.exists(a.db):
        print(f"no database at {a.db}")
        return 2
    con = sqlite3.connect(a.db)
    con.row_factory = sqlite3.Row

    def q(sql, args=()):
        return [dict(r) for r in con.execute(sql, args)]

    def q1(sql, args=()):
        r = con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def x(sql, args=()):
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid

    from subsurface import scene as SC

    ensure(con)
    have = _tables(q)
    wss: set = set()
    for t in ("subsurface_operator_watch", "subsurface_water_alerts", "subsurface_articles"):
        if t in have:
            wss |= {r["workspace_id"] for r in q(f"select distinct workspace_id from {t}")}
    prov = provider()
    for ws in sorted(wss):
        out = sweep(ws, q, q1, x, scene_for=lambda pid: SC.for_property(pid, a.radius_mi), prov=prov)
        print(f"workspace {ws}: {_plural(len(out['new']), 'new notice')} by {prov.name}; checked {out['checked']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
