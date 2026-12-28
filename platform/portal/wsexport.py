"""Workspace export: every record a workspace owns, as CSV files in a zip or
one JSON document.

A customer's own work leaves with them — the projects, the pipeline and its
history, the saved searches and the alerts, the memos by title with their
share tokens, the verification requests and their answers, the saved models,
the data room's findings by label, the market facts under their licences, the
offers and their rounds, the calls logged, the deadlines, the research plans,
the team, the endpoints and the keys by name.

Each table is written from an explicit column list, so nothing rides along by
accident: no password hash or salt, no session, no webhook secret, no key
hash, no server path, no document excerpt, and no row of `contacts` — the
owner names and addresses the CRM holds stay in the portal by the same rule
that keeps them out of every other export. An offer's letter is addressed to
its contact, so it stays too; each downloads from its offer.

Cells go through the memo module's formula-safe writer, as every export does.
"""
from __future__ import annotations
import csv, io, json, time, zipfile

import memo as memo_mod

# (file name, the query with one ? for the workspace id, what the file holds)
TABLES: list[tuple[str, str, str]] = [
    ("users", "select id, email, name, role, created, last_login from users where workspace_id=? order by id",
     "the team — name, email, role, joined and last signed in; never a password hash"),
    ("api_keys", "select id, name, prefix, created, last_used, revoked from api_keys where workspace_id=? order by id",
     "bearer keys by name and prefix; never the key or its hash"),
    ("projects", "select id, name, description, criteria_text, use, target_json, profile_json, created_by, created, updated, archived from projects where workspace_id=? order by id",
     "every project, archived ones included, with its criteria and target"),
    ("project_members", "select m.project_id, m.user_id, u.email from project_members m join projects p on p.id=m.project_id left join users u on u.id=m.user_id where p.workspace_id=? order by m.project_id, m.user_id",
     "who is on which project"),
    ("sites", "select id, project_id, county, apn, lon, lat, acres, readiness, verdict, tier, stage, stage_reason, stage_at, assigned_to, added_by, added, updated, snapshot_json from sites where workspace_id=? order by id",
     "every site in every pipeline with its stage, its reason and the scoring snapshot it was saved with"),
    ("site_events", "select e.id, e.site_id, s.county, s.apn, e.user_id, e.at, e.kind, e.text, e.data_json from site_events e join sites s on s.id=e.site_id where s.workspace_id=? order by e.id",
     "each site's history — stage moves, notes, memos, re-scores, documents, models"),
    ("saved_searches", "select id, project_id, name, text, area_json, profile_json, created_by, created, last_run, "
                       "last_counts_json, list_run, list_counts_json, monitor "
                       "from saved_searches where workspace_id=? order by id",
     "the saved searches, the map area one is screened inside, their parsed profile, the last run's counts "
     "(a presentation's own beside them) and whether the monitor re-runs them"),
    ("alerts", "select id, saved_search_id, site_id, user_id, at, kind, text, data_json from alerts where workspace_id=? order by id",
     "every alert raised"),
    ("reports", "select id, site_id, county, apn, project_id, title, token, guest_token, created_by, created "
                "from reports where workspace_id=? order by id",
     "the memos by title with their share tokens (/r/<token>, .md, .pdf), and those of their copies for a project's "
     "outside consultants; the files themselves stay with the portal"),
    ("activity", "select id, user_id, at, text from activity where workspace_id=? order by id",
     "the workspace's activity log"),
    ("requests", "select id, site_id, county, apn, kind, question, authority, recipient, body, status, sent_at, due_at, response, response_at, responded_by, result_json, created_by, created, updated from requests where workspace_id=? order by id",
     "the verification requests — the letter, the recipient, the answer and its structured result"),
    ("request_files", "select f.id, f.request_id, r.county, r.apn, f.name, f.size, f.uploaded, f.user_id from request_files f join requests r on r.id=f.request_id where r.workspace_id=? order by f.id",
     "the requests' attachments by name and size; the files stay with the portal"),
    ("models", "select id, site_id, county, apn, name, deal, inputs_json, outputs_json, created_by, created from models where workspace_id=? order by id",
     "the saved underwriting runs with their inputs and outputs"),
    ("documents", "select id, site_id, county, apn, kind, name, size, sha256, text_chars, method, findings_json, uploaded_by, uploaded from documents where workspace_id=? order by id",
     "the data room's documents by name and hash with their findings by label and severity — no excerpt, and none of "
     "the sentences that the reader did not count; the files stay with the portal"),
    ("market_facts", "select id, site_id, county, apn, kind, price, per_acre, date, acres, distance_mi, source, licence, created_by, created from market_facts where workspace_id=? order by id",
     "the asking prices, sales and comparables entered or imported, each with its source and licence"),
    ("offers", "select id, site_id, county, apn, kind, direction, price, acres, earnest, option_fee, feasibility_days, closing_days, expires_days, contingencies_json, note, status, parent_id, contact_id, sent_at, expires_at, responded_at, created_by, created, updated from offers where workspace_id=? order by id",
     "every offer and counter with its terms and status; the letters download from each offer"),
    ("comms", "select id, site_id, county, apn, contact_id, offer_id, kind, direction, at, summary, body, created_by, created from comms where workspace_id=? order by id",
     "the calls, emails and meetings logged, as they were typed"),
    ("tasks", "select id, site_id, county, apn, offer_id, kind, title, due_at, done_at, assigned_to, created_by, created from tasks where workspace_id=? order by id",
     "every deadline, open and done"),
    ("research", "select id, site_id, county, apn, key, component, question, authority, method, request_kind, status, answer, source, answered_at, verified_at, request_id, task_id, created_by, created, updated from research where workspace_id=? order by id",
     "the research plans — each question, who answers it, the answer and its source"),
    ("webhooks", "select id, url, kinds_json, active, failures, last_status, last_at, created_by, created from webhooks where workspace_id=? order by id",
     "the endpoints by URL and event kinds; never a secret"),
]

LEFT_OUT = [
    "contacts — the people on each deal (owners, brokers, attorneys) stay in the portal; an owner's name and address never enter an export",
    "offers.letter — each letter is addressed to its contact; download it from the offer",
    "passwords, sessions, webhook secrets and API keys — the portal holds only their hashes, and those stay",
    "the uploaded files (attachments, data-room documents) and the memos' HTML, markdown and PDF — listed by name and hash, kept with the portal",
    "the per-person read marks and the webhook delivery log",
]

WORKSPACE_COLS = ("id", "name", "slug", "plan", "default_use", "default_load_mw", "default_water_afy", "created", "share_knowledge")


def columns(sql: str) -> list[str]:
    """The column names a query answers with, from its select list — so an empty table still writes its header."""
    part = sql.split(" from ")[0][len("select "):]
    return [c.strip().split(" as ")[-1].split(".")[-1].strip() for c in part.split(",")]


def _strip_excerpts(findings: str | None) -> str | None:
    """A finding's label, severity and count travel; its excerpt stays in the room."""
    if not findings:
        return findings
    try:
        rows = json.loads(findings)
    except ValueError:
        return None
    if isinstance(rows, list):
        rows = [{k: v for k, v in r.items() if k != "excerpt"} if isinstance(r, dict) else r for r in rows]
    return json.dumps(rows)


def build(q, workspace: dict, by: dict | None = None, now: float | None = None) -> dict:
    """Every table as rows.

    Returns {"workspace", "exported", "exported_by", "tables": {name: rows},
    "columns": {name: [..]}, "notes": {name: what}, "left_out": [..], "rows": n}.
    """
    ws_id = int(workspace["id"])
    tables: dict[str, list] = {}
    cols: dict[str, list] = {}
    notes: dict[str, str] = {}
    for name, sql, what in TABLES:
        rows = q(sql, (ws_id,))
        if name == "documents":
            for r in rows:
                r["findings_json"] = _strip_excerpts(r.get("findings_json"))
        tables[name] = rows
        cols[name] = columns(sql)
        notes[name] = what
    return {"workspace": {k: workspace.get(k) for k in WORKSPACE_COLS},
            "exported": now if now is not None else time.time(),
            "exported_by": (by or {}).get("email"),
            "tables": tables, "columns": cols, "notes": notes, "left_out": list(LEFT_OUT),
            "rows": sum(len(v) for v in tables.values())}


def readme(out: dict) -> str:
    ws = out["workspace"]
    when = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(out["exported"]))
    lines = [f"# Acre workspace export — {ws.get('name')}", "",
             f"Exported {when}" + (f" by {out['exported_by']}" if out.get("exported_by") else "") + f". {out['rows']} rows in {len(out['tables'])} files.",
             "",
             "Times are Unix seconds (UTC). `*_json` columns hold JSON as the portal stored it. `created_by`, `user_id`, `added_by`, "
             "`assigned_to` and `uploaded_by` are ids in `users.csv`; `site_id` is an id in `sites.csv`; `project_id` in `projects.csv`; "
             "`contact_id` names a person kept in the portal.",
             "", "## Files", ""]
    for name, rows in out["tables"].items():
        lines.append(f"- `{name}.csv` — {out['notes'][name]} ({len(rows)} row{'s' if len(rows) != 1 else ''})")
    lines += ["", "## Left out, on purpose", ""] + [f"- {x}" for x in out["left_out"]]
    lines += ["", "Every cell that would start a spreadsheet formula is quoted, as in every Acre export.", ""]
    return "\n".join(lines)


def _csv(rows: list, cols: list[str]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    w.writerows([{k: memo_mod._cell(v) for k, v in r.items()} for r in rows])
    return buf.getvalue().encode("utf-8")


def zip_bytes(out: dict) -> bytes:
    """README.md, workspace.json and one CSV per table, deflated."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.md", readme(out))
        z.writestr("workspace.json", json.dumps({"workspace": out["workspace"], "exported": out["exported"], "exported_by": out["exported_by"],
                                                  "rows": {k: len(v) for k, v in out["tables"].items()}, "left_out": out["left_out"]}, indent=1))
        for name, rows in out["tables"].items():
            z.writestr(f"{name}.csv", _csv(rows, out["columns"][name]))
    return buf.getvalue()
