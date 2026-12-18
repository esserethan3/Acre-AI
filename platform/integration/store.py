"""The integration layer's own tables in the portal's database, created only when the integration is on.

    integ_reviews   a person's decision on an identity match in the review queue (confirm or reject)
    integ_saved     a property saved to a workspace, with the requirement and demand it was read against
    integ_snapshots what a saved property's records said when it was saved or last acknowledged (monitor.py)
    integ_events    a public preview search: its kind, time, county, outcome and the visitor's random session token
    integ_demo_requests a demonstration request from the preview, kept for the operator's workspace alone

Additive only: nothing here alters or reads another table's rows except to check a project belongs to the caller's
workspace. Rollback: store.ROLLBACK drops the five tables, which removes the integration's data and nothing else,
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
"""
ROLLBACK = ("drop table if exists integ_reviews; drop table if exists integ_saved; "
            "drop table if exists integ_snapshots; drop table if exists integ_events; "
            "drop table if exists integ_demo_requests;")


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()
