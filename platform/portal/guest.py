"""
guest — what an outside consultant (the role `external`) is told of the workspace that invited them.

db.py states the rule, "reads and annotates only the projects they are on", and the tract's page says of the deal that
"the negotiation is the client's". Until 2026-12-28 the routes of a project held to that and a tract's own did not: a
consultant on no project at all read any tract's letters, answers, papers, prices, saved models and notes by its
address, and one on the project read what the client had offered in the digest, the deadlines, the activity and the
reason of a stage.

  1. What the workspace has on file for a tract is told to a consultant where a live project of theirs holds the tract.
     Of any other they read what the platform itself holds, and are told that there is more (FILE). An archived project
     is the workspace's own again.
  2. The negotiation is told to no consultant, on their own project either (DEAL): the offers, the contacts, the calls,
     the deadlines that an offer set, and the words the platform writes itself when one of them moves a site. The stage
     that it moved to is. What a colleague types on the project (a note, the reason of a stage, a deadline of their own)
     is read by its consultants as it stands.
  3. A memo of a project or of its site is written twice: the client's own, and a copy for the project's consultants,
     made of what their own page of the tract is made of, at the project's own target, and kept under a link of its own
     (`reports.guest_token`). The copy is what they are given, and it says, deal or no deal, that the negotiation is not
     in it. A memo without one is not told to them (MEMO): one written before there were copies, one that names another
     project than the site's, and those of a site that has since gone to another. The client's own link opens for
     whoever holds it, where it is open to anyone; to send it is the client's act.

app.py knows who is asking and for which tract; here are the words, the clauses that its queries take, and the functions
that take the negotiation out of a row. Nobody else's answers pass through this module.
"""
from __future__ import annotations

import json
import os
import re

FILE = ("this tract is on none of your projects: what the client has on file for it (letters, answers, papers, prices, "
        "notes) is not shown to you")
DEAL = "the negotiation (offers, contacts, calls and the deadlines they set) is the client's own"
MEMO = ("this memo has no copy for outside consultants, and may tell of the negotiation, which is the client's own: "
        "ask the client for a new one")

# what a consultant reads of the workspace's own row: its name and what the pages need, not the targets it screens for
WORKSPACE = ("id", "name", "slug", "plan", "default_use", "require_2fa")

# the clauses of a query over the events `e`, the tasks `t` and the alerts `a`; the last two take the reader's own id: a
# deadline of the deal that was given to them is told to them
EVENTS = " and e.kind not in ('offer', 'contact') and json_extract(e.data_json, '$.offer') is null"
TASKS = " and (t.offer_id is null or t.assigned_to=?)"
ALERTS = (" and not (a.kind='watched' and json_extract(a.data_json, '$.offer_id') is not null)"
          " and not (a.kind='deadline' and not exists (select 1 from tasks k where "
          "k.id=json_extract(a.data_json, '$.task_id') and (k.offer_id is null or k.assigned_to=?)))")
# an alert's text as a consultant may search it: a followed site's move is on file with the price that moved it (`said`
# below is given to the store as a function of that name)
ALERT_TEXT = ("case when json_extract(a.data_json, '$.stage') is null "
              "and a.kind not in ('site_changed', 'number_gone') then a.text else said(a.text) end")

# the reason that the platform gives a stage when the deal moves it (app._move_stage): alone, or as the whole of what a
# line gives after the stage. (A colleague's own reason may end in such words: it is read as it stands.)
_MOVED = (r"(?:(?:letter of intent|offer to purchase|counter) sent at \$[\d,]+|accepted at \$[\d,]+"
          r"|(?:call|email|letter|meeting|text) to the other side)")
_BY_THE_DEAL = re.compile(rf"(?:^|(→ \w+)(?:: | — )){_MOVED}\Z")
# the platform's own lines that name a project, which need not be the reader's: a score that moved and a number that is
# gone name the one that the site was in that day, and the first line of a copied site the one that it was copied from
_ELSEWHERE = re.compile(r" in “.*”(?=: (?:readiness |no tract has this number ))|(?<=\(copied) from .*(?=\)\Z)")


def said(text: str | None) -> str | None:
    """A stage's reason, or a line that ends in one, without the reason that the deal gave it; and a line of the
    platform's own without the project that it names."""
    return _ELSEWHERE.sub("", _BY_THE_DEAL.sub(r"\1", text)) or None if text else text


def reasons(rows: list) -> list:
    """The sites of a pipeline, with the stage reasons that a person gave."""
    for r in rows:
        r["stage_reason"] = said(r.get("stage_reason"))
    return rows


def history(rows: list) -> list:
    """The events of a site or a project (EVENTS leaves the deal's own out): a stage without the deal's reason, a score
    that moved or a number that is gone without the name of a project, and a saved model without its verdict: an event
    of before 2026-12-28 does not say whether the model was run on what the client may pay."""
    for e in rows:
        if e["kind"] in ("stage", "rescored", "number_gone"):
            e["text"] = said(e["text"])
        elif e["kind"] == "model":
            e["text"] = "Investment model saved"
    return rows


def alerts(rows: list) -> list:
    """The alerts (ALERTS leaves the deal's own out): a followed site's move without the deal's reason, and a score
    that moved or a number that is gone without the name of a project."""
    for a in rows:
        if a["kind"] in ("site_changed", "number_gone") or (a["kind"] == "watched"
                                           and "stage" in (json.loads(a.get("data_json") or "{}") or {})):
            a["text"] = said(a["text"])
    return rows


def priced(inputs: dict | None) -> bool:
    """Whether a saved investment model was run on an offer that somebody typed: that is what the client may pay."""
    return (inputs or {}).get("offer") is not None


def copy(memo: dict) -> dict:
    """A memo's row as that of its copy for the project's consultants: the copy's own token, and its file, which lies
    beside the client's."""
    own = memo["guest_token"]
    return {**{k: v for k, v in memo.items() if k != "guest_token"}, "token": own,
            "path": os.path.join(os.path.dirname(memo["path"]), f"{own}.html")}


def memos(rows: list[dict]) -> list[dict]:
    """The memos of a consultant's projects, each as its copy; one that has none is not told."""
    return [copy(r) for r in rows if r.get("guest_token")]


def workspace(row: dict | None) -> dict | None:
    return {k: row.get(k) for k in WORKSPACE} if row else row
