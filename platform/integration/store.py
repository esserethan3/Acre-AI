"""The integration layer's own tables in the portal's database, created only when the integration is on.

    integ_reviews   a person's decision on an identity match in the review queue (confirm or reject)
    integ_saved     a property saved to a workspace, with the requirement and demand it was read against
    integ_snapshots what a saved property's records said when it was saved or last acknowledged (monitor.py)
    integ_events    a public preview search: its kind, time, county, outcome and the visitor's random session token
    integ_demo_requests a demonstration request from the preview, kept for the operator's workspace alone
    integ_requests  a checklist item a workspace tracks from open to verified, with its note and source
    integ_searches  a search a workspace keeps: its kind and parameters, and the tracts it matched when last
                    acknowledged, which the next check is held against
    integ_stage_moves a saved property's move along the pipeline (the portal's own stages): from, to, why, by, when
    integ_notices   a notice of a change two reads observed, kept in the workspace's outbox, with what the
                    configured provider did with it (notify.py)

Additive only: nothing here alters or reads another table's rows except to check a project belongs to the caller's
workspace. Rollback: store.ROLLBACK drops the nine tables, which removes the integration's data and nothing else,
and the portal runs as before.
"""
from __future__ import annotations

SCHEMA = """
create table if not exists integ_reviews (id integer primary key, workspace_id integer not null,
    match_id text not null, uid text not null, decision text not null check (decision in ('confirm', 'reject')),
    reviewer_id integer, note text, at real not null);
create index if not exists integ_reviews_ws on integ_reviews (workspace_id, uid);
create table if not exists integ_saved (id integer primary key, workspace_id integer not null, project_id integer,
    uid text not null, county text, dossier text, requirement_json text, demand_json text, note text,
    created_by integer, at real not null);
create index if not exists integ_saved_ws on integ_saved (workspace_id, uid);
create table if not exists integ_snapshots (id integer primary key, workspace_id integer not null,
    saved_id integer not null, uid text not null, taken_by integer, at real not null, snapshot_json text not null);
create index if not exists integ_snapshots_saved on integ_snapshots (workspace_id, saved_id);
create table if not exists integ_events (id integer primary key, at real not null, kind text not null,
    session text, county text, outcome text);
create index if not exists integ_events_kind on integ_events (kind, at);
create table if not exists integ_demo_requests (id integer primary key, workspace_id integer not null,
    at real not null, session text, email text not null, role text, organisation text, use text, counties text,
    note text, qualified integer not null default 0);
create index if not exists integ_demo_requests_ws on integ_demo_requests (workspace_id, at);
create table if not exists integ_requests (id integer primary key, workspace_id integer not null, uid text not null,
    item text not null, why text, kind text,
    status text not null check (status in ('open', 'requested', 'received', 'verified')),
    note text, source text, created_by integer, created real not null, updated real not null);
create index if not exists integ_requests_ws on integ_requests (workspace_id, uid);
create table if not exists integ_searches (id integer primary key, workspace_id integer not null, project_id integer,
    kind text not null check (kind in ('project', 'water', 'near')), name text not null, params_json text not null,
    created_by integer, at real not null, checked_at real, uids_json text, counts_json text);
create index if not exists integ_searches_ws on integ_searches (workspace_id, at);
create table if not exists integ_stage_moves (id integer primary key, workspace_id integer not null,
    saved_id integer not null, at real not null, user_id integer, from_stage text not null, to_stage text not null,
    reason text);
create index if not exists integ_stage_moves_saved on integ_stage_moves (workspace_id, saved_id, at);
create table if not exists integ_notices (id integer primary key, workspace_id integer not null,
    kind text not null check (kind in ('saved', 'search')), target_id integer not null, uid text, at real not null,
    digest text not null, summary text not null, detail_json text not null, provider text not null,
    status text not null, read_at real);
create index if not exists integ_notices_ws on integ_notices (workspace_id, at);
create index if not exists integ_notices_digest on integ_notices (workspace_id, digest);
"""
ROLLBACK = ("drop table if exists integ_reviews; drop table if exists integ_saved; "
            "drop table if exists integ_snapshots; drop table if exists integ_events; "
            "drop table if exists integ_demo_requests; drop table if exists integ_requests; "
            "drop table if exists integ_searches; drop table if exists integ_stage_moves; "
            "drop table if exists integ_notices;")


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()
