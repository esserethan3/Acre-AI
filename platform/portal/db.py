#!/usr/bin/env python3
"""
db — the portal's own store: workspaces, users and roles, sessions,
projects and their pipeline, sites, notes and activity, saved searches,
alerts, reports, API keys, webhooks and their deliveries — and the acquisition CRM: the contacts on the
other side of a deal, the offers and counters, the communications and the
tasks with their deadlines (offers.py). Contacts are the one place an
owner's name or address is written, and they are read by the acquisition
routes alone: never by the engine, the index, the memo or an export. SQLite at cad_local/portal.sqlite (gitignored,
beside the licensed data; nothing here is the roll, but a customer's
pipeline is theirs).

Roles, as an enterprise buyer expects them:
    admin      manages the workspace, its people and its keys
    analyst    searches, scores, builds projects, writes reports
    viewer     reads everything in the workspace
    external   a consultant: reads and annotates only the projects they are on,
               and nothing of the negotiation there either (guest.py)

The pipeline every recommended site moves through (the outcome dataset):
    identified → viewed → contacted → interested → loi → diligence → rejected | closed
A site that leaves the pipeline carries WHY (stage_reason); that reason is
the field the success model will learn from.
"""
from __future__ import annotations
import hashlib, hmac, json, os, re, secrets, sqlite3, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = os.environ.get("ACRE_PORTAL_DB") or os.path.join(ROOT, "cad_local", "portal.sqlite")
ROLES = ("admin", "analyst", "viewer", "external")
STAGES = ("identified", "viewed", "contacted", "interested", "loi", "diligence", "rejected", "closed")
# (_once, below, gives every one of these tables numbers that are never given again)
SCHEMA = """
create table if not exists workspaces (id integer primary key, name text not null, slug text unique not null, plan text default 'pilot',
    default_use text default 'data_center', default_load_mw real default 150, default_water_afy real default 1500, created real);
create table if not exists users (id integer primary key, workspace_id integer not null, email text unique not null, name text, role text not null,
    pw_hash text, salt text, created real, last_login real, must_change integer default 0);
create table if not exists sessions (token text primary key, user_id integer not null, created real, expires real);
create table if not exists api_keys (id integer primary key, workspace_id integer not null, name text, key_hash text unique, prefix text, created real, last_used real, revoked integer default 0);
create table if not exists projects (id integer primary key, workspace_id integer not null, name text not null, description text, criteria_text text,
    profile_json text, use text, target_json text, created_by integer, created real, updated real, archived integer default 0);
create table if not exists project_members (project_id integer not null, user_id integer not null, primary key (project_id, user_id));
create table if not exists sites (id integer primary key, workspace_id integer not null, project_id integer, county text not null, apn text not null,
    lon real, lat real, acres real, readiness real, verdict text, tier integer, stage text default 'identified', stage_reason text, stage_at real,
    added_by integer, added real, updated real, snapshot_json text, unique (workspace_id, project_id, county, apn));
create table if not exists site_events (id integer primary key, site_id integer not null, user_id integer, at real, kind text, text text, data_json text);
create table if not exists saved_searches (id integer primary key, workspace_id integer not null, project_id integer, name text not null, text text,
    profile_json text, created_by integer, created real, last_run real, last_counts_json text, last_keys_json text, monitor integer default 1);
create table if not exists alerts (id integer primary key, workspace_id integer not null, saved_search_id integer, site_id integer, at real, kind text,
    text text, data_json text, read integer default 0);
create table if not exists reports (id integer primary key, workspace_id integer not null, site_id integer, county text, apn text, token text unique,
    created_by integer, created real, path text, title text, project_id integer);
create table if not exists activity (id integer primary key, workspace_id integer not null, user_id integer, at real, text text);
create table if not exists requests (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    kind text not null, question text not null, authority text, recipient text, body text, status text not null default 'draft',
    sent_at real, due_at real, response text, response_at real, responded_by text, result_json text,
    created_by integer, created real, updated real);
create table if not exists request_files (id integer primary key, request_id integer not null, name text not null, path text not null, size integer,
    uploaded real, user_id integer);
create index if not exists idx_requests_site on requests (workspace_id, county, apn);
create table if not exists models (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    name text not null, deal text not null, inputs_json text, outputs_json text, created_by integer, created real);
create index if not exists idx_models_site on models (workspace_id, county, apn);
create table if not exists documents (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    kind text not null, name text not null, path text not null, size integer, sha256 text, text_chars integer, method text, findings_json text,
    uploaded_by integer, uploaded real);
create index if not exists idx_documents_site on documents (workspace_id, county, apn);
create table if not exists market_facts (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    kind text not null, price real not null, per_acre real, date text, acres real, distance_mi real, source text not null, licence text, created_by integer, created real);
create index if not exists idx_market_site on market_facts (workspace_id, county, apn);
create table if not exists contacts (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    role text not null, name text not null, org text, email text, phone text, address text, notes text, created_by integer, created real, updated real);
create index if not exists idx_contacts_site on contacts (workspace_id, county, apn);
create table if not exists offers (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    kind text not null, direction text not null, price real not null, acres real, earnest real, option_fee real, feasibility_days integer, closing_days integer,
    expires_days integer, contingencies_json text, letter text, note text, status text not null default 'draft', parent_id integer, contact_id integer,
    sent_at real, expires_at real, responded_at real, created_by integer, created real, updated real);
create index if not exists idx_offers_site on offers (workspace_id, county, apn);
create table if not exists comms (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    contact_id integer, offer_id integer, kind text not null, direction text, at real, summary text not null, body text, created_by integer, created real);
create index if not exists idx_comms_site on comms (workspace_id, county, apn);
create table if not exists tasks (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    offer_id integer, kind text, title text not null, due_at real, done_at real, assigned_to integer, alerted integer default 0, created_by integer, created real);
create index if not exists idx_tasks_ws on tasks (workspace_id, done_at, due_at);
create table if not exists research (id integer primary key, workspace_id integer not null, site_id integer, county text not null, apn text not null,
    key text not null, component text, question text not null, authority text, method text, request_kind text, status text not null default 'unknown',
    answer text, source text, answered_at real, verified_at real, request_id integer, task_id integer, created_by integer, created real, updated real,
    unique (workspace_id, county, apn, key));
create index if not exists idx_research_site on research (workspace_id, county, apn);
create index if not exists idx_sites_ws on sites (workspace_id, project_id);
create index if not exists idx_events_site on site_events (site_id);
create index if not exists idx_alerts_ws on alerts (workspace_id, read);
create table if not exists alert_reads (alert_id integer not null, user_id integer not null, at real, primary key (alert_id, user_id));
create table if not exists site_watch (site_id integer not null, user_id integer not null, at real, primary key (site_id, user_id));   -- who follows a site: an alert of their own when it moves
create table if not exists county_watch (workspace_id integer not null, county text not null, user_id integer not null, at real,
    primary key (workspace_id, county, user_id));   -- a county followed before a site is held there
create table if not exists county_rules_seen (county text primary key, fingerprint text not null, standing text, at real);   -- what the platform last knew of a county's own rules, so a change reaches the people holding land there
create table if not exists webhooks (id integer primary key, workspace_id integer not null, url text not null, secret text not null, kinds_json text,
    active integer default 1, failures integer default 0, last_status text, last_at real, created_by integer, created real);
create table if not exists webhook_deliveries (id integer primary key, webhook_id integer not null, workspace_id integer not null, event text not null, at real,
    status text not null, attempts integer default 0, http integer, error text, ms integer, body_json text, delivered_at real);
create index if not exists idx_deliveries_hook on webhook_deliveries (webhook_id, id);
create table if not exists records_notes (workspace_id integer not null, county text not null, apn text not null, inst_id text not null, note text,
    by_user integer, at real, primary key (workspace_id, county, apn, inst_id));   -- a runsheet row's notes: the workspace's own, never the record's
create table if not exists archive_reviews (id integer primary key, workspace_id integer not null, county text not null, doc_id text not null,
    target text not null, value_as_read text, verdict text not null, corrected text, note text, by_user integer, by_email text, at real);
    -- a person's check of one machine-extracted value: appended, never overwritten, so every correction keeps its history
create index if not exists idx_archive_reviews_doc on archive_reviews (county, doc_id);
create table if not exists records_searches (id integer primary key, workspace_id integer not null, user_id integer, name text not null, params_json text not null, created real);
create table if not exists copy_requests (id integer primary key, workspace_id integer not null, county text not null, apn text not null, items_json text not null,
    pages integer, fee_estimate real, status text default 'draft', created_by integer, created real);   -- a list of copies to ask a clerk for: a draft until a person sends it
"""


# The columns in which other tables name a row of this one by its number, and a deadline in the alert that it raised
_NAMED_IN = {"users": ("user_id", "created_by", "added_by", "assigned_to", "uploaded_by", "by_user"),
             "sites": ("site_id",), "projects": ("project_id",), "saved_searches": ("saved_search_id",),
             "requests": ("request_id",), "contacts": ("contact_id",), "offers": ("offer_id", "parent_id"),
             "tasks": ("task_id",), "webhooks": ("webhook_id",), "alerts": ("alert_id",)}


def _once(con) -> None:
    """Every number is given once. A plain "integer primary key" gives the number of the last row, once that is
    deleted, to the next one, and what hung on it goes along: until 2026-12-28 the memo and the alerts of a deleted
    site came to the project of the next site saved, and the deadlines, alerts and follows of a person removed to the
    next one invited. Each table made so is made anew with its rows, and counts on from the highest number that stands
    in it or in a row that names it."""
    tables = re.findall(r"create table if not exists (\w+)", SCHEMA)      # (what an operator has added is left alone)

    def plain() -> list:
        return [r for r in con.execute("select name, sql from sqlite_master where type='table' "
                                       "and sql like '%(id integer primary key,%'").fetchall() if r[0] in tables]
    if not plain():
        return
    con.execute("begin immediate")               # all of it or none, and once: the portal and the monitor open together
    con.execute("pragma legacy_alter_table=on")  # (a view or a trigger that names a table stays as it stands)
    columns = {t: {r[1] for r in con.execute(f"pragma table_info({t})")} for t in tables}
    for name, sql in plain():
        top = [con.execute(f"select max(id) from {name}").fetchone()[0]]
        top += [con.execute(f"select max({c}) from {t}").fetchone()[0]
                for c in _NAMED_IN.get(name, ()) for t in tables if c in columns[t]]
        if name == "tasks":
            top.append(con.execute("select max(json_extract(data_json, '$.task_id')) from alerts").fetchone()[0])
        hung = [r[0] for r in con.execute("select sql from sqlite_master where type in ('index', 'trigger') "
                                          "and tbl_name=? and sql is not null", (name,))]
        anew = sql.replace("(id integer primary key,", "(id integer primary key autoincrement,", 1)
        con.execute(re.sub(r'^CREATE TABLE "?\w+"?', f"create table {name}_anew", anew))
        held = ", ".join(f'"{c}"' for c in columns[name])       # (no generated column takes a value)
        con.execute(f"insert into {name}_anew ({held}) select {held} from {name}")
        con.execute(f"drop table {name}")
        con.execute(f"alter table {name}_anew rename to {name}")
        for made in hung:
            con.execute(made)
        con.execute("delete from sqlite_sequence where name=?", (name,))
        con.execute("insert into sqlite_sequence (name, seq) values (?,?)", (name, max(n or 0 for n in top)))
    con.commit(); con.execute("pragma legacy_alter_table=off")


def connect(path: str | None = None) -> sqlite3.Connection:
    p = path or PATH
    os.makedirs(os.path.dirname(p), exist_ok=True)
    con = sqlite3.connect(p, check_same_thread=False, timeout=60)        # (while another process is in _once)
    con.row_factory = sqlite3.Row
    con.execute("pragma journal_mode=wal")
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("pragma table_info(workspaces)")}
    if "share_knowledge" not in cols:                                    # a column added after the first release: the pooled network is opt-in
        con.execute("alter table workspaces add column share_knowledge integer default 0"); con.commit()
    if "digest_at" not in cols:                                          # when the monitor last posted the workspace's daily digest
        con.execute("alter table workspaces add column digest_at real"); con.commit()
    if "require_2fa" not in cols:                                        # an admin can require the second factor of everyone in the workspace
        con.execute("alter table workspaces add column require_2fa integer default 0"); con.commit()
    if "project_id" not in {r[1] for r in con.execute("pragma table_info(reports)")}:   # the pipeline memo: a report of a project, not a site
        con.execute("alter table reports add column project_id integer"); con.commit()
    if "scope" not in {r[1] for r in con.execute("pragma table_info(api_keys)")}:      # read-only keys: a key made before the column is a write key
        con.execute("alter table api_keys add column scope text default 'write'"); con.commit()
    if "assigned_to" not in {r[1] for r in con.execute("pragma table_info(sites)")}:    # who is working a site: a user of the workspace, or nobody
        con.execute("alter table sites add column assigned_to integer"); con.commit()
    if "totp_secret" not in {r[1] for r in con.execute("pragma table_info(users)")}:    # the second factor: its secret, whether it is on, the last counter accepted
        con.execute("alter table users add column totp_secret text"); con.execute("alter table users add column totp_enabled integer default 0")
        con.execute("alter table users add column totp_last integer"); con.commit()
    if "cal_token" not in {r[1] for r in con.execute("pragma table_info(users)")}:      # the calendar feed's link: its hash and when it was issued; null is no feed
        con.execute("alter table users add column cal_token text"); con.execute("alter table users add column cal_issued real"); con.commit()
    if "kind" not in {r[1] for r in con.execute("pragma table_info(reports)")}:      # which memo a report is: site, property, pipeline, comparison, shortlist, county, counties or packet (inferred for the ones written before)
        con.execute("alter table reports add column kind text")
        con.execute("update reports set kind = case when apn is not null then 'site' when project_id is not null then 'pipeline' else 'comparison' end"); con.commit()
    if "access" not in {r[1] for r in con.execute("pragma table_info(reports)")}:    # who a share link opens for — 'link' (anyone holding it, as every link did before) or 'workspace' (its signed-in members) — and when it stops
        con.execute("alter table reports add column access text default 'link'"); con.execute("alter table reports add column expires real"); con.commit()
    if "guest_token" not in {r[1] for r in con.execute("pragma table_info(reports)")}:
        # the link of a memo's copy for the project's outside consultants (guest.py); null where none was written
        con.execute("begin immediate")           # once: the portal and the monitor open together
        if "guest_token" not in {r[1] for r in con.execute("pragma table_info(reports)")}:
            con.execute("alter table reports add column guest_token text")
        con.commit()
    if "area_json" not in {r[1] for r in con.execute("pragma table_info(saved_searches)")}:   # the map area a saved search is screened inside, if it was saved with one
        con.execute("alter table saved_searches add column area_json text"); con.commit()
    # a presentation's own last run of a search: its list is no Tier 1 (present.py), and kept in one place, each
    # portal's first run after the other's told of tracts that had not moved. What a presentation had stored in the
    # ordinary portal's place goes to its own
    if "list_run" not in {r[1] for r in con.execute("pragma table_info(saved_searches)")}:
        con.execute("begin immediate")           # all of it or none, and once: the portal and the monitor open together
        if "list_run" not in {r[1] for r in con.execute("pragma table_info(saved_searches)")}:
            for col in ("list_run real", "list_counts_json text", "list_keys_json text"):
                con.execute(f"alter table saved_searches add column {col}")
            con.execute("update saved_searches set list_run=last_run, list_counts_json=last_counts_json, "
                        "list_keys_json=last_keys_json, last_run=null, last_counts_json=null, last_keys_json=null "
                        "where last_counts_json like '%\"listed\"%'")
            # until then the monitor ran a search saved with a map area over the whole State: what it stored is no run
            # of that search, and the next one is its first (it would tell of every tract outside the area as gone)
            con.execute("update saved_searches set last_run=null, last_counts_json=null, last_keys_json=null, "
                        "list_run=null, list_counts_json=null, list_keys_json=null where area_json is not null")
        con.commit()
    if "reader" not in {r[1] for r in con.execute("pragma table_info(documents)")}:
        # which reader read a paper (diligence.READER; none is the one of before 2026-12-28), and what the paper names
        # that the reader does not count
        con.execute("alter table documents add column reader integer")
        con.execute("alter table documents add column passed_json text"); con.commit()
    if "user_id" not in {r[1] for r in con.execute("pragma table_info(alerts)")}:      # an alert addressed to one person (an assignment, a mention); null is the workspace's
        con.execute("alter table alerts add column user_id integer"); con.commit()
    if "last_seen" not in {r[1] for r in con.execute("pragma table_info(sessions)")}:  # where a person is signed in: the device, the address, the last request
        con.execute("alter table sessions add column last_seen real"); con.execute("alter table sessions add column agent text")
        con.execute("alter table sessions add column ip text"); con.commit()
    plain = [r[0] for r in con.execute("select token from sessions") if not re.fullmatch(r"[0-9a-f]{64}", r[0] or "")]
    if plain:                                                            # sessions written before the store kept hashes: keep them, hashed
        con.executemany("update sessions set token=? where token=?", [(session_key(t), t) for t in plain]); con.commit()
    _once(con)
    con.execute("pragma busy_timeout=5000")      # (sqlite3's own)
    return con


def _hash(pw: str, salt: str) -> str:
    return hashlib.scrypt(pw.encode("utf-8"), salt=salt.encode("utf-8"), n=2 ** 14, r=8, p=1, dklen=32).hex()


def slugify(name: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")[:40] or "workspace"


def create_workspace(con, name: str, admin_email: str, admin_name: str, password: str, plan: str = "pilot") -> dict:
    slug = slugify(name); i = 1
    while con.execute("select 1 from workspaces where slug=?", (slug,)).fetchone():
        i += 1; slug = f"{slugify(name)}-{i}"
    cur = con.execute("insert into workspaces (name, slug, plan, created) values (?,?,?,?)", (name, slug, plan, time.time()))
    ws_id = cur.lastrowid
    user = create_user(con, ws_id, admin_email, admin_name, "admin", password)
    con.execute("insert into activity (workspace_id, user_id, at, text) values (?,?,?,?)", (ws_id, user["id"], time.time(), f"workspace created: {name}"))
    con.commit()
    return {"id": ws_id, "name": name, "slug": slug, "admin": user}


def create_user(con, ws_id: int, email: str, name: str, role: str, password: str | None = None, must_change: bool = False) -> dict:
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    salt = secrets.token_hex(8); pw = password or secrets.token_urlsafe(10)
    cur = con.execute("insert into users (workspace_id, email, name, role, pw_hash, salt, created, must_change) values (?,?,?,?,?,?,?,?)",
                      (ws_id, email.lower().strip(), name, role, _hash(pw, salt), salt, time.time(), 1 if must_change or not password else 0))
    con.commit()
    return {"id": cur.lastrowid, "email": email.lower().strip(), "name": name, "role": role, "workspace_id": ws_id, "temporary_password": None if password else pw}


def session_key(token: str) -> str:
    """What the sessions table holds for a cookie: its SHA-256, so a copy of the store
    (a backup, a stray file) signs nobody in — the cookie alone is the credential."""
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def check_password(con, email: str, password: str) -> dict | None:
    """The user row when the password is theirs, else None — no session yet (the second factor may still be owed)."""
    u = con.execute("select * from users where email=?", (email.lower().strip(),)).fetchone()
    if not u or not u["pw_hash"] or not hmac.compare_digest(u["pw_hash"], _hash(password, u["salt"])):
        return None
    return dict(u)


SEEN_EVERY = 300.0   # seconds between two writes of a session's last_seen — a read a request, a write every five minutes


def open_session(con, user_id: int, agent: str | None = None, ip: str | None = None) -> str:
    """A signed-in session: the cookie's value, stored as its hash, with the device and the address it was opened from."""
    token = secrets.token_urlsafe(32); t = time.time()
    con.execute("delete from sessions where expires < ?", (t,))         # a sign-in sweeps the expired rows out, so the table holds live sessions alone
    con.execute("insert into sessions (token, user_id, created, expires, last_seen, agent, ip) values (?,?,?,?,?,?,?)",
                (session_key(token), user_id, t, t + 14 * 86400, t, (agent or "")[:80] or None, (ip or "")[:64] or None))
    con.execute("update users set last_login=? where id=?", (time.time(), user_id))
    con.commit()
    return token


def authenticate(con, email: str, password: str) -> dict | None:
    """Password alone: the session and the user, or None (the portal's sign-in checks the second factor between the two)."""
    u = check_password(con, email, password)
    if not u:
        return None
    return {"token": open_session(con, u["id"]), "user": u}


def user_for_token(con, token: str | None) -> dict | None:
    if not token:
        return None
    row = con.execute("select u.*, s.expires, s.last_seen, s.rowid as session_id from sessions s join users u on u.id = s.user_id where s.token=?", (session_key(token),)).fetchone()
    if not row or row["expires"] < time.time():
        return None
    d = dict(row); d.pop("pw_hash", None); d.pop("salt", None); d.pop("totp_secret", None); d.pop("cal_token", None)   # the second factor's secret and the feed link's hash never leave the store
    if (d.pop("last_seen", None) or 0) < time.time() - SEEN_EVERY:
        con.execute("update sessions set last_seen=? where rowid=?", (time.time(), d["session_id"])); con.commit()
    return d


def set_password(con, user_id: int, password: str) -> None:
    salt = secrets.token_hex(8)
    con.execute("update users set pw_hash=?, salt=?, must_change=0 where id=?", (_hash(password, salt), salt, user_id)); con.commit()


def create_api_key(con, ws_id: int, name: str, scope: str = "write") -> str:
    """A bearer key, shown once and stored as its hash. Its scope: write (an
    analyst of the workspace) or read (a viewer — every write refused)."""
    key = "acre_" + secrets.token_urlsafe(24)
    con.execute("insert into api_keys (workspace_id, name, key_hash, prefix, created, scope) values (?,?,?,?,?,?)",
                (ws_id, name, hashlib.sha256(key.encode()).hexdigest(), key[:10], time.time(), scope)); con.commit()
    return key


def workspace_for_key(con, key: str | None) -> dict | None:
    if not key:
        return None
    row = con.execute("select * from api_keys where key_hash=? and revoked=0", (hashlib.sha256(key.encode()).hexdigest(),)).fetchone()
    if not row:
        return None
    con.execute("update api_keys set last_used=? where id=?", (time.time(), row["id"])); con.commit()
    ws = dict(con.execute("select * from workspaces where id=?", (row["workspace_id"],)).fetchone())
    ws["key_scope"] = row["scope"] or "write"; ws["key_name"] = row["name"]      # read by current(), which lifts them off the workspace
    return ws


def log(con, ws_id: int, user_id: int | None, text: str) -> None:
    con.execute("insert into activity (workspace_id, user_id, at, text) values (?,?,?,?)", (ws_id, user_id, time.time(), text)); con.commit()


def rows(cur) -> list:
    return [dict(r) for r in cur.fetchall()]


def loads(s):
    try:
        return json.loads(s) if s else None
    except (TypeError, json.JSONDecodeError):
        return None
