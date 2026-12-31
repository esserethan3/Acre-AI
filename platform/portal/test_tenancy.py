#!/usr/bin/env python3
"""
test_tenancy — one customer against another's, on EVERY route, by enumeration.

    python3 platform/portal/test_tenancy.py

WHY THIS EXISTS SEPARATELY FROM test_portal.py. The tenancy checks in the portal
suite name their routes by hand. That proves the routes it names, and nothing
about the route somebody adds next week — which is exactly how the body-supplied
`project_id` hole survived: every `/api/projects/{pid}` route was checked, and
the routes taking an id as *data* were simply not on anyone's list.

So this suite does not hold a list. It walks `app.routes`, finds every route
with an id-shaped path parameter, fills that parameter with an object that
belongs to CUSTOMER B, calls it from CUSTOMER A's signed-in session, and fails
on any 2xx. A route added tomorrow is covered the moment it exists.

Two rules keep it honest:

  * A route whose id it cannot fill is REPORTED, never silently skipped. An
    un-exercised route is a hole in the audit and has to be visible as one.
  * Success is not "no 500". A 200 carrying B's data is the bug; a 200 is a
    failure whatever the body says.

Its second half is the wall inside one customer's account: what an outside
consultant of theirs reads and writes, by every route as well (`consultants`),
and the copy of each memo that is written for them (`copies`). `numbers` holds
that no row takes the number of a deleted one, and with it what hung on that;
`papers`, what the data room keeps of a paper and reads again after an upgrade.

And its end (`papers_and_days`, `letters_and_looks`, `rules_by_place`) is
hardly a wall at all: what is filed comes out again whole, a day is a day in
Texas, a letter asks for what the page shows, a lot rule is told with the part
of the county it holds in. It stands here because this suite has the whole
portal in one process, with a clock that can be set.

Skips (exit 0, one line) when the optional stack is not installed, like the
portal suite, so the pinned CI run is not held to it.
"""
from __future__ import annotations
import base64, calendar, contextlib, importlib.util, io, itertools, json, os, re, socket, sqlite3, sys, tempfile, time
import zipfile
import urllib.parse
from html import unescape
import gc
from unittest import mock
from xml.etree import ElementTree
# The collector's thresholds raised, as in the ETL suite (platform/etl/test_etl.py says why): at its defaults it sets off
# full collections again and again while the stores are parsed, each walking the whole heap. This suite ran in 56 s in
# place of 81 on 2026-11-13, every check the same.
gc.set_threshold(100_000, 50, 100)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
try:
    import duckdb, pyarrow, pyarrow.parquet as pq, fastapi                     # noqa: F401
    from fastapi.testclient import TestClient
except (ImportError, RuntimeError) as e:
    print(f"tenancy test skipped: {e}")
    sys.exit(0)

TMP = tempfile.mkdtemp(prefix="acre-tenancy-")
for k, v in {
    "ACRE_PORTAL_DB": "portal.sqlite", "ACRE_REPORTS": "reports", "ACRE_INDEX": "index",
    "ACRE_TILES": "tiles", "ACRE_AERIALS": "aerials", "ACRE_OUTLINES": "outlines",
    "ACRE_REQUEST_FILES": "requests", "ACRE_GEOMETRY": "geometry", "ACRE_CHANGES": "changes",
    "ACRE_DOCS": "docs",
}.items():
    os.environ[k] = os.path.join(TMP, v)
os.environ["ACRE_DEMO_PASSWORD"] = "a-password"
os.environ["ACRE_INDEX_WARM"] = "0"
# No host outside is asked: what a route tries goes to a closed port.
os.environ.update({k: "http://127.0.0.1:9" for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY")})
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
sys.path.insert(0, HERE)
import readiness as rd                                                        # noqa: E402
import db                                                                     # noqa: E402
import build_index as bi                                                      # noqa: E402

_fails = 0


def check(cond, msg):
    global _fails
    print(("  [PASS] " if cond else "  [FAIL] ") + msg)
    if not cond:
        _fails += 1


def signed_in(A, email: str, password: str):
    c = TestClient(A.app, raise_server_exceptions=False)
    assert c.post("/api/login", json={"email": email, "password": password}).status_code == 200, email
    return c


def ok(r) -> dict:
    assert r.status_code == 200, (r.request.method, r.request.url.path, r.status_code, r.text[:300])
    return r.json()


def make_index():
    fields = bi.field_set()
    schema = bi.schema_for(fields)
    conv = {f: (bi._num if bi.kind(f) == "double" else bi._bool if bi.kind(f) == "bool" else bi._str) for f in fields}
    demo = dict(rd.DEMO, **{"location.lon": -97.45, "location.lat": 31.05, "parcel.county": "Bell",
                            "parcel.grid_hv_kv": 138.0})      # enough for 150 MW, and not for Customer C's own load
    os.makedirs(os.environ["ACRE_INDEX"], exist_ok=True)
    table = pyarrow.table({"county": pyarrow.array(["Bell"] * 5, pyarrow.string()),
                           "apn": pyarrow.array([f"DEMO-{n}" for n in range(1, 6)], pyarrow.string()),
                           **{f: pyarrow.array([conv[f](demo.get(f))] * 5, schema.field(f).type) for f in fields}},
                          schema=schema)
    pq.write_table(table, os.path.join(os.environ["ACRE_INDEX"], "Bell.parquet"))
    with open(os.path.join(os.environ["ACRE_INDEX"], ".meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"counties": {"Bell": {"rows": 5, "bytes": 1, "indexed": "test"}}, "fields": fields}, fh)


# The path segment in front of an {id} names the collection it indexes, so the
# map is derived from the URL rather than from a list somebody has to maintain.
SEGMENT_TABLE = {
    "projects": "projects", "sites": "sites", "searches": "saved_searches",
    "reports": "reports", "requests": "requests", "research": "research",
    "offers": "offers", "contacts": "contacts", "comms": "comms", "tasks": "tasks",
    "documents": "documents", "market": "market_facts", "webhooks": "webhooks",
    "keys": "api_keys", "team": "users", "files": "request_files",
    "sessions": "sessions",
}
# Routes that are public by contract: a share link is a bearer capability and a
# health probe answers before anyone signs in. They are listed, not skipped
# silently, and each one is asserted separately at the end.
PUBLIC = ("/r/", "/health", "/ready", "/tiles", "/static", "/api/login", "/favicon")
IDPARAM = re.compile(r"^(\w*id|id)$")


# ----------------------------------------------- the outside consultants --
# Inside one customer's account there is a second wall: an outside consultant "reads and annotates only the projects
# they are on" (db.py, guest.py). The portal suite names the routes that it tries on one, and a tract's own (its
# letters, answers, papers, prices, models and notes) were on no list: until 2026-12-28 all of it was told to a
# consultant on no project at all. So this half walks the routes too. Every row of one tract has a word of its own, and
# every route is called by a consultant on no project, by one on another tract's, by one whose project with this tract
# is archived, by a colleague who followed the tract and was then made a consultant, and by one on the tract's own. The
# first four may read none of the words and change no row, and the tract's pages are, word for word, what they are for
# a tract with nothing on file.
#
# A word that begins with zq is on file for the tract: its own project's consultant reads it. One that begins with zx is
# of the negotiation, and one with zw the workspace's own: no consultant reads either. The figures below stand for a
# word each, since a price is told in many shapes.
FIGURES = {7_654_321: "zxoffered", 8_765_432: "zxcountered", 1_111_111: "zxgap", 6_543_210: "zqasked",
           23_456: "zqcompared", 3_217: "zqmegawatts", 8_771: "zwload", 23_451: "zwwater", 4_829: "zwdue"}
NOT_READ = ("/r/", "/cal/", "/tiles", "/tx/", "/static")       # a memo's or a calendar's own link, the map, the files
NOT_SENT = ("/api/login", "/api/logout", "/api/password", "/api/2fa", "/api/sessions", "/api/calendar")  # the account
OUTSIDERS = ("nowhere", "elsewhere", "past", "former")
# (two days: midnight may fall in the run)
TODAY, NEXT = (time.strftime("%Y-%m-%d", time.localtime(time.time() + s)) for s in (0, 86_400))
# Routes that are answered to nobody here, an admin neither: this store has no delivered archive of Bell, no dossier, no
# picture and no region, and a search of the desk needs a county. What they would tell a consultant is not tried, so
# each is named: one added tomorrow that no call below reaches is reported, like an id that cannot be filled.
MUTE = {"POST /api/records/search", "POST /api/archive/{county}/by_index"} | {f"GET /api/{p}" for p in (
    "present/region", "records/surveys", "records/well", "records/page/{source}/{inst}/{n}.png", "v1/locate",
    "site/{county}/{apn}/aerial.png", "site/{county}/{apn}/changes.png",
    *(f"records/dossier/{{county}}/{{name}}{e}" for e in ("", "/register.csv", "/package.zip")),
    *(f"archive/{{county}}/{e}" for e in (
        "coverage", "doc/{doc}", "doc/{doc}.csv", "doc/{doc}/reviews", "page/{page}", "page/{page}.png", "report.json",
        "review", "reviews.jsonl", "search", "tract/{apn}", "tract/{apn}/history", "volumes")))}


with open(__file__, encoding="utf-8") as _own:           # (a memo's token may hold such letters by chance: not a word)
    WORDS = tuple(set(re.findall(r"z[qxw][a-z]+", _own.read())))


def said(text: str) -> set[str]:
    """The words of the rows, and of the figures, that stand in a text."""
    return {w for w in re.findall(r"z[qxw][a-z]+", text) if w.startswith(WORDS)} | {
        w for n, w in FIGURES.items() if re.search(rf"(?<![\d.,])(?:{n}|{n:,})(?!\d)", text)}


def where(told: dict[str, set[str]]) -> str:
    """For a check's line: which words were told, and one address of each."""
    return "".join(f"\n       {w}: {min(urls)} and {len(urls) - 1} more" for w, urls in sorted(told.items()))


def consultants(A) -> None:
    import guest
    from smoke_present import _mode
    import monitor
    import offers
    print("\nan outside consultant, on every route of the workspace that invited them")
    # The State's map of the surveys is silent, and the made-up papers of records_sample.py stand for the tract's
    # record, so that its runsheet has rows.
    def silent(*a, **k):
        raise RuntimeError("no host is asked in this test")
    desk = A.instruments
    papers_of, sample = desk.for_tract, desk.sample_tract()
    legal = desk.sample_rows(*sample)[0]["legal"]
    unit = desk._unit(legal)
    survey = {"abstract_no": unit["abstract"], "abstract": "A-" + unit["abstract"], "survey": legal["Survey"],
              "section": unit["section"], "block": legal.get("Block")}
    A.landrecords._gis = silent                                                # type: ignore[assignment]
    desk.surveys_cached = lambda c, a: {"surveys": [dict(survey)]}             # type: ignore[assignment]
    desk.for_tract = lambda c, a, s=False: papers_of(*sample, True)            # type: ignore[assignment]
    desk.ocr = lambda path: []                                                 # type: ignore[assignment]

    def made(path: str, **d) -> int:
        return ok(admin.post(path, json=d))["id"]
    ws = db.create_workspace(A._dbcon, "Customer C", "c@example.com", "C Admin", "c-password-1")
    admin = signed_in(A, "c@example.com", "c-password-1")

    # ------------------------------------------------- the projects, the people --
    C: dict = {"users": ws["admin"]["id"]}                                     # a row of each table, as B's above
    ask = {"criteria_text": "300 acres in Bell County"}
    past, another = made("/api/projects", name="Past", **ask), made("/api/projects", name="Another", **ask)
    C["projects"] = made("/api/projects", name="zqproject", description="zqdescription", **ask)
    for pid, apn in ((past, "DEMO-1"), (another, "DEMO-2"), (C["projects"], "DEMO-4"), (C["projects"], "DEMO-1")):
        ok(admin.post(f"/api/projects/{pid}/sites", json={"county": "Bell", "apn": apn}))
    C["sites"] = A.q1("select id from sites where project_id=? and apn='DEMO-1'", (C["projects"],))["id"]
    ids, people = {}, {}
    for who, role, on in (("nowhere", "external", None), ("elsewhere", "external", another), ("past", "external", past),
                          ("former", "viewer", None), ("theirs", "external", C["projects"]),
                          ("viewer", "viewer", None)):
        new = ok(admin.post("/api/team", json={"email": f"{who}@example.com", "role": role, "project_id": on}))
        people[who], ids[who] = signed_in(A, f"{who}@example.com", new["temporary_password"]), new["id"]
        ok(people[who].post("/api/password", json={"password": f"{who}-password-1"}))
    theirs = people["theirs"]
    ok(admin.patch(f"/api/projects/{past}", json={"archived": True}))
    for path in (f"/api/sites/{C['sites']}/watch", "/api/counties/Bell/watch", "/api/calendar"):
        ok(people["former"].post(path, json={}))
    feed = ok(people["former"].post("/api/calendar", json={}))["url"]
    ok(people["viewer"].post("/api/counties/Bell/watch", json={}))
    for who in ("theirs", "viewer"):
        ok(people[who].post(f"/api/sites/{C['sites']}/watch", json={}))

    # --------------------------------------------------------- what is on file --
    tract = "/api/site/Bell/DEMO-1"
    # a letter through to its verified answer, with a file; a question answered; a paper; two prices; a model
    C["requests"] = r = made(tract + "/requests", kind="power", authority="zqauthority", question="zqquestion?",
                             recipient="zqrecipient", body="To: zqauthority\nzqletter")
    answer = {"mw": 3217, "station": "zqstation", "in_service": "zqyear", "note": "zqremark"}
    for d in ({"status": "requested"}, {"status": "received", "response": "zqresponse", "responded_by": "zqanswerer"},
              {"status": "verified", "result": answer}):
        ok(admin.patch(f"/api/requests/{r}", json=d))
    filed = base64.b64encode(b"zqfiled").decode()
    C["request_files"] = made(f"/api/requests/{r}/files", name="zqattached.txt", content_b64=filed)
    ok(admin.post(tract + "/investigate", json={}))
    C["research"] = next(q["research_id"] for q in ok(admin.get(tract + "/research"))["plan"] if q.get("research_id"))
    ok(admin.patch(f"/api/research/{C['research']}", json={"answer": "zqfound", "source": "zqsource",
                                                          "status": "received"}))
    paper = base64.b64encode(b"SCHEDULE B. 1. A utility easement, zqexception, in Volume 100, Page 200.").decode()
    C["documents"] = made(tract + "/documents", kind="title", name="zqpaper.txt", content_b64=paper)
    C["market_facts"] = made(tract + "/market", kind="asking", price=6_543_210, date="2026-10-01", source="zqsheet",
                             licence="zqlicence")
    made(tract + "/market", kind="comp", price_per_acre=23_456, acres=100, distance_mi=2, date="2026-09-01",
         source="zqcomparable")
    run = ok(admin.get(tract + "/underwrite.json?load_mw=100&water_afy=100"))["underwriting"]
    # what people wrote on the project: a deadline, a note, a stage with its reason, a search, a runsheet's note
    C["tasks"] = made(tract + "/tasks", title="zqtask", due_at=time.strftime("%Y-%m-%d"))
    ok(admin.patch(f"/api/sites/{C['sites']}", json={"note": "zqnote"}))
    ok(admin.patch(f"/api/sites/{C['sites']}", json={"stage": "contacted", "reason": "zqreason"}))
    C["saved_searches"] = made("/api/searches", name="zqsearch", text=ask["criteria_text"], project_id=C["projects"])
    ok(admin.post("/api/records/tract/Bell/DEMO-1/notes", json={"id": "S01", "note": "zqrunsheet"}))
    made(tract + "/models", name="zqmodel", inputs=run["inputs"],
         outputs={**run, "verdict": "zqverdict", "text": ["zqtext"]})
    memos: dict[str, dict] = {}                          # each opens for the workspace alone

    def memo(name: str, path: str = "/api/reports", **d) -> None:
        memos[name] = ok(admin.post(path, json={"county": "Bell", "access": "workspace", **d}))
    memo("without a copy", apn="DEMO-1", site_id=C["sites"])
    C["reports"] = memos["without a copy"]["id"]
    A.x("update reports set guest_token=null where id=?", (C["reports"],))     # as one written until 2026-12-28 is

    # -------------------------------------------------------------- the routes --
    def address(path: str) -> str:
        """A route's address on the tract and its rows."""
        out = path
        for p in re.findall(r"\{(\w+)\}", path):
            seg = re.search(rf"([\w.]+)/\{{{p}\}}", path)
            out = out.replace("{" + p + "}", str(
                C[SEGMENT_TABLE[seg.group(1) if seg else ""]] if IDPARAM.match(p) else
                {"county": "Bell", "apn": "DEMO-1", "fmt": "csv", "inst": "S01", "n": "1"}.get(p, "x")))
        return out + {"/api/locate": "?q=31.05,-97.45", "/api/incentives/compare": "?sites=Bell:DEMO-1"}.get(path, "")
    routes = [(m, r.path) for r in A.app.routes for m in sorted(getattr(r, "methods", None) or ()) if m != "HEAD"]
    writes = sorted((mp for mp in routes if mp[0] != "GET" and not mp[1].startswith(NOT_SENT)),
                    key=lambda mp: mp[0] == "DELETE")
    of_it = [address(p) for m, p in routes if m == "GET" and ("{apn}" in p or p == "/api/incentives/compare")]

    def plain(text: str) -> str:
        """An answer without the minute it was made in, the register's numbers and the stage in the pipeline."""
        return re.sub(r'ev-[0-9a-f]{10}|\d{4}-\d\d-\d\d \d\d:\d\d|"pipeline":\[[^]]*\]', "", text).replace(NEXT, TODAY)

    # ---------------------------------------------------------- the negotiation --
    # a model run on what the client may pay, a contact, a call, an offer sent (on DEMO-4 too, whose stage rests there),
    # a counter accepted, the deadlines that they set, and memos of each kind. Until 2026-12-28 a follower was told a
    # move with the price that moved it, and such an alert is on file still
    without = {u: plain(theirs.get(u).text) for u in of_it}
    other = "/api/site/Bell/DEMO-4"
    for at in (other, tract):
        made(at + "/models", name="zxmodel", inputs={**run["inputs"], "offer": 7_654_321},
             outputs={**run, "verdict": "zxverdict", "text": ["zxtext"]})
    second = A.q1("select id from sites where project_id=? and apn='DEMO-4'", (C["projects"],))["id"]
    memo("of a model", apn="DEMO-4", site_id=second)
    A.alert(ws["id"], "watched", "Bell DEMO-1: Contacted → LOI — letter of intent sent at $7,654,321",
            {"stage": "loi", "from": "contacted"}, site_id=C["sites"], user_id=ids["theirs"])
    C["contacts"] = made(tract + "/contacts", role="broker", name="zxcontact", org="zxorg")
    C["comms"] = made(tract + "/comms", kind="call", direction="out", summary="zxcall")
    for at in (other, tract):
        C["offers"] = made(at + "/offers", kind="loi", price=7_654_321, note="zxoffernote", buyer="zxbuyer")
        ok(admin.patch(f"/api/offers/{C['offers']}", json={"status": "sent"}))
    counter = made(tract + "/offers", kind="counter", price=8_765_432, parent_id=C["offers"])
    ok(admin.patch(f"/api/offers/{counter}", json={"status": "accepted"}))
    memo("of a tract", apn="DEMO-1", site_id=C["sites"])
    memo("of the pipeline", f"/api/projects/{C['projects']}/report")
    memo("of every tract", f"/api/projects/{C['projects']}/packet")
    A.x("update tasks set title='zxdeadline', due_at=? where offer_id is not null and workspace_id=?",
        (A.now() + 3600, ws["id"]))
    # the workspace's own: its standing target, a project with the tract that no consultant is on (older than theirs, so
    # that no new work goes there), a site in no project, a desk search, a check of the archive, a key, and how many
    # deadlines the monitor's last pass told of
    A.x("insert into activity (workspace_id, at, text) values (0, ?, ?)", (A.now(), 'monitor: {"task_alerts": 4829}'))
    ok(admin.patch("/api/workspace", json={"default_load_mw": 8771.0, "default_water_afy": 23451.0}))
    loose = A.x("insert into sites (workspace_id, county, apn, stage, stage_reason, added, updated) "
                "values (?,?,?,?,?,?,?)", (ws["id"], "Bell", "DEMO-3", "contacted", "zwreason", A.now(), A.now()))
    A.x("insert into sites (workspace_id, project_id, county, apn, stage, stage_reason, added, updated) "
        "values (?,?,?,?,?,?,?,?)", (ws["id"], made("/api/projects", name="zwproject", **ask), "Bell", "DEMO-1",
                                     "contacted", "zwwhy", A.now() - 3600, A.now() - 3600))
    A.x("insert into site_events (site_id, at, kind, text) values (?,?,?,?)", (loose, A.now(), "note", "zwnote"))
    A.alert(ws["id"], "deadline", "zwalert", {"county": "Bell", "apn": "DEMO-3"}, site_id=loose)
    ok(admin.post("/api/records/searches", json={"name": "zwdesksearch", "params": {"party": "zwparty"}}))
    A.x("insert into archive_reviews (workspace_id, county, doc_id, target, value_as_read, verdict, corrected, note, "
        "by_user, by_email, at) values (?,?,?,?,?,?,?,?,?,?,?)",
        (ws["id"], "Martin", "S1:d0001", "field:0", "x", "wrong", "zwcorrected", "zwreview", C["users"], "x", A.now()))
    C["webhooks"] = A.x("insert into webhooks (workspace_id, url, secret, active, created_by, created) "
                        "values (?,?,?,?,?,?)", (ws["id"], "https://zwhook.example", "x", 0, C["users"], A.now()))
    key = ok(admin.post("/api/keys", json={"name": "zwkey", "scope": "read"}))["key"]
    C["api_keys"] = A.q1("select id from api_keys where workspace_id=?", (ws["id"],))["id"]
    monitor.due_tasks(400.0)
    ok(admin.patch(f"/api/team/{ids['former']}", json={"role": "external"}))

    # ----------------------------------------------------- what each of them reads --
    tables = [t["name"] for t in A.q("select name from sqlite_master where type='table' and name not like 'sqlite_%'")]

    def rows() -> dict[str, list[str]]:
        """The store, but for the log of who did what, the sign-ins, and what each person has read or searched for."""
        A.hooks.flush(5)                                 # a delivery that is on its way has arrived
        return {t: [repr(tuple(row.values())) for row in A.q(f"select * from {t} order by rowid")] for t in tables
                if t not in ("activity", "sessions", "alert_reads", "records_searches")}

    def changed(before: dict[str, list[str]]) -> list[str]:
        after = rows()
        return [t for t in after if after[t] != before[t]]
    reads = [address(p) for m, p in routes if m == "GET" and not p.startswith(NOT_READ)] + [
        *(f"/api/site/Bell/DEMO-{n}" for n in (2, 3, 4)), f"/api/sites/{loose}", f"/api/projects/{past}",
        f"/api/digest?project={C['projects']}", "/api/archive/Martin/doc/S1:d0001/reviews"]
    written = said(repr(rows())) | {"zwdesksearch", "zwparty"}
    told: dict[str, dict[str, set[str]]] = {}
    pages: dict[str, dict[str, str]] = {}
    broke, before, codes = [], rows(), {}
    for who, c in (*people.items(), ("admin", admin)):
        if who == "viewer":
            check(not (moved := changed(before)), f"no read by a consultant changes a row {moved or ''}")
        told[who], pages[who] = {}, {}
        for url in reads:
            r = c.get(url)
            pages[who][url], codes[who, url] = r.text, r.status_code
            if r.status_code >= 500:
                broke.append(f"{who} GET {url} {r.status_code}")
            for w in said(r.text):
                told[who].setdefault(w, set()).add(url)
    every = written | set(told["admin"]) | set(told["theirs"])
    unread = sorted(every - set(told["admin"]) - set(told["theirs"]))
    placed = sorted({f"{who} {url}" for who in people for url, text in pages[who].items() if TMP in text})
    check(not placed, f"no answer tells where a file lies on the server {placed or ''}")
    check(len(every) > 50 and not unread, f"each of the {len(every)} words is read by somebody {unread or ''}")
    mute = sorted({f"GET {p}" for m, p in routes if m == "GET" and not p.startswith(NOT_READ)
                   and codes["admin", address(p)] >= 400} - MUTE)
    check(not mute, f"every GET route but those named above is answered to an admin {mute or ''}")
    bare = {u: plain(people["nowhere"].get(u.replace("DEMO-1", "DEMO-5")).text.replace("DEMO-5", "DEMO-1"))
            for u in of_it}
    for who in OUTSIDERS:
        check(not told[who], f"{who}: none of them is told at any of {len(reads)} addresses" + where(told[who]))
        odd = [u for u in of_it if plain(pages[who][u]) != bare[u]]
        check(not odd, f"and the tract's {len(of_it)} pages are those of a tract with nothing on file {odd or ''}")
    odd = {w: told["theirs"].get(w, {"told nowhere"}) for w in set(told["theirs"]) ^ {w for w in every if w[1] == "q"}}
    check(not odd, "on the tract's own project: all that is on file for it is told, and nothing of the negotiation or "
          "of what is the workspace's own" + where(odd))
    odd = [u for u in of_it if plain(pages["theirs"][u]) != without[u]]
    check(not odd, "and but for the stage in the pipeline its pages are those of a tract that nobody has made an offer "
          f"on {odd or ''}")
    kept = {who: c.get(tract).json().get("kept_back") for who, c in (*people.items(), ("admin", admin))}
    check(kept == {**dict.fromkeys(OUTSIDERS, {"deal": guest.DEAL, "file": guest.FILE}),
                   "theirs": {"deal": guest.DEAL}, "viewer": None, "admin": None},
          "and the tract's page says to each of them what is kept back, and to the workspace's own people nothing")
    # a tract that is measured (a made-up square with nothing mapped on it), against which the papers are read
    ring = [[-97.46, 31.04], [-97.45, 31.04], [-97.45, 31.05], [-97.46, 31.05], [-97.46, 31.04]]
    measured, drawn = A.geometry.cached, A.outline.cached
    A.geometry.cached = lambda *a: {"complete": True}                          # type: ignore[assignment]
    A.outline.cached = lambda *a: {"rings": [ring]}                            # type: ignore[assignment]
    title = {}
    for who, c in (*people.items(), ("admin", admin)):
        e = ok(c.get(tract + "/encumbrances.json?fetch=0"))
        title[who] = [r["document"] for r in e["encumbrances"]["recorded"]], (e.get("kept_back") or {}).get("file")
    A.geometry.cached, A.outline.cached = measured, drawn                      # type: ignore[assignment]
    check(title == {**dict.fromkeys(OUTSIDERS, ([], guest.FILE)),
                    **dict.fromkeys(("theirs", "viewer", "admin"), (["zqpaper.txt"], None))},
          f"the commitment's exceptions are told where its paper is, and elsewhere that they are kept back ({title})")

    followed = [ok(people["former"].get(f"/api/{at}")) for at in ("counties/watching", "calendar")]
    check(TestClient(A.app).get(feed).status_code == 404
          and ok(people["viewer"].get("/api/counties/watching"))["counties"],
          "the link of the feed that they had opens no more, and a colleague goes on following the county")
    steps = {who: [s for s in ok(c.get("/api/site/Bell/DEMO-5"))["next_actions"] if "owner of record" in s]
             for who, c in (*people.items(), ("admin", admin))}
    check(not followed[0]["counties"] and not followed[1]["active"]
          and all(bool(steps[who]) == (who in ("viewer", "admin")) for who in steps),
          "a colleague who was made a consultant follows no county and has no calendar feed any more, and to approach "
          f"the owner is no step of theirs ({followed}, {steps})")
    values_of = {who: ok(c.get(tract + "/values.json")) for who, c in (*people.items(), ("admin", admin))}
    kept = {who: (v.get("kept_back") or {}).get("file") for who, v in values_of.items()}
    check(kept == {**dict.fromkeys(people, None), "admin": None, **dict.fromkeys(OUTSIDERS, guest.FILE)}
          and not [who for who in OUTSIDERS if "on file" in json.dumps(values_of[who]).replace(guest.FILE, "")],
          "a price that the client has is said to be kept back, and not that there is none on file")
    check("no price on file beyond the roll" in theirs.get(other + "/values.json").text,
          "and on a tract of their own project without a price it is said that there is none")
    odd = [u for u in of_it if theirs.get(u.replace("/Bell/", "/Bell%20/")).status_code != codes["theirs", u]]
    check(not odd, f"a blank typed beside the county makes no other tract of it {odd or ''}")
    asker = A.q1("select * from users where id=?", (ids["theirs"],))
    check([A._on_tract(asker, county, "DEMO-1") for county in ("bell", "Travis")] == [True, False],
          "the same account number in another county is another tract")
    why = [people[who].get(f"/api/projects/{past}").json().get("detail") for who in ("past", "nowhere")]
    check([[p["id"] for p in ok(people[who].get("/api/projects"))["projects"]] for who in ("past", "elsewhere")]
          == [[], [another]] and not ok(people["past"].get("/api/sites"))["sites"],
          "and an archived project is on no list of theirs, nor are its sites")
    check(why == ["archived projects are the workspace's own", "you are not on this project"],
          f"that a project is archived is told to one who was on it, and to nobody else ({why})")
    entered = {who: ok(TestClient(A.app).post("/api/login", json={"email": f"{who}@example.com", "password":
                                                                  f"{who}-password-1"}))["workspace"]
               for who in ("theirs", "viewer")}
    check(set(entered["theirs"]) == {"id", "name", "slug", "plan", "default_use", "require_2fa"}
          and entered["viewer"]["default_load_mw"] == 8771.0,
          f"signing in tells them no more of the workspace than its pages need ({', '.join(entered['theirs'])})")

    print("\nwhat the deal moved is told without the deal")
    moved = [f"{kind.lower()} sent at $7,654,321" for kind in offers.KINDS.values()] + ["accepted at $7,654,321"] + [
        f"{kind} to the other side" for kind in offers.COMM_KINDS if kind != "note"]
    shapes = {"{}": None, "contacted → loi: {}": "contacted → loi", "Bell DEMO-1: Contacted → LOI — {}":
              "Bell DEMO-1: Contacted → LOI"}
    odd = [s.format(why) for why in moved for s, rest in shapes.items() if guest.said(s.format(why)) != rest]
    own = ("spoke with the office", "a letter to the other side of the road", "it was accepted",
           "The board said yes: accepted at $7,654,321", "Second try — email to the other side")
    odd += [s.format(why) for why in own for s in shapes if guest.said(s.format(why)) != s.format(why)]
    check(not odd and len(moved) == 9, f"the reason of each of the {len(moved)} moves is taken off, and none that a "
                                       f"person gave ({odd})")
    typed = [{"kind": kind, "text": s.format(why), "data_json": "{}"} for why in moved for s in shapes
             for kind in ("note", "watched")]
    check(guest.alerts(guest.history([dict(t_) for t_ in typed])) == typed,
          "and a note in the same words, or a follower's alert of one, is told as it stands")
    page, digest = (ok(theirs.get(f"/api/{u}")) for u in (f"projects/{C['projects']}", "digest"))
    alerts = ok(theirs.get("/api/alerts"))["alerts"]
    stages = [e["text"] for e in page["activity"] if e["kind"] == "stage" and e["site_id"] == C["sites"]]
    moves = [a["text"].split(": ", 1)[1] for a in alerts if "→" in a["text"]]
    check(stages[:-1] == ["loi → diligence", "contacted → loi", "identified → contacted: zqreason"]
          and moves == ["LOI → diligence", "contacted → LOI", "Contacted → LOI",
                        "identified → contacted — zqreason"],
          f"a stage that an offer moved has no reason, one that a person gave is told ({stages}, {moves})")
    saved = {who: sorted((e["site_id"], e["text"]) for e in ok(c.get(f"/api/projects/{C['projects']}"))["activity"]
                         if e["kind"] == "model") for who, c in (("theirs", theirs), ("admin", admin))}
    check(saved["theirs"] == [(C["sites"], "Investment model saved")] and len(saved["admin"]) == 3,
          f"and that a model was run on a price is not told, by its event either ({saved})")
    check({s["apn"]: (s["stage"], s["stage_reason"]) for s in page["sites"]}
          == {"DEMO-1": ("diligence", None), "DEMO-4": ("loi", None)}
          and digest.get("kept_back") == {"deal": guest.DEAL} and digest["offers"]["n"] == 0
          and [guest.DEAL in c.get("/api/digest.md").text for c in (theirs, admin)] == [True, False],
          "the project's page and the digest, the one to paste too, say that the negotiation is the client's own")
    older, *others = [A.q1("select token, guest_token from reports where id=?", (m["id"],)) for m in memos.values()]
    listed = ok(theirs.get("/api/reports"))
    shown = [u for u, text in pages["theirs"].items() for r in (older, *others) if r["token"] in text]
    check([m["token"] for m in listed["reports"]] == [m["token"] for m in page["reports"]]
          == [m["token"] for m in digest["reports"]["list"]] == [r["guest_token"] for r in others[::-1]]
          and listed.get("kept_back") == page.get("kept_back") == {"deal": guest.DEAL, "memos": 1} and not shown,
          f"of the project's {len(memos)} memos the {len(others)} that have a copy are listed by its link, never by "
          f"the client's own, and the one that has none is counted {shown or ''}")
    opens = {who: [c.get(f"/r/{r['token']}{form}").status_code for r in (older, *others) for form in ("", ".md")]
             for who, c in (*people.items(), ("admin", admin))}
    told_by = [["".join(sorted({w[1] for form in ("", ".md") for w in said(c.get(f"/r/{r['token']}{form}").text)}))
                for c in (theirs, admin)] for r in others]
    check(opens == {**dict.fromkeys(OUTSIDERS, [404] * 10), "theirs": [403] * 2 + [200] * 8,
                    "viewer": [200] * 10, "admin": [200] * 10}
          and told_by == [["q", "qx"]] * len(others),
          "by the link of the client's own they read the copy, which tells what is on file and none of the deal "
          f"({opens}, {told_by})")
    new = ok(admin.post("/api/team", json={"email": "newer@example.com", "role": "viewer"}))
    newer = signed_in(A, "newer@example.com", new["temporary_password"])
    shut = [c.get(f"/r/{older['token']}") for c in (theirs, newer)]
    check([(r.status_code, "Kept by the client" in r.text, guest.MEMO in r.text) for r in shut]
          == [(403, True, True), (403, False, False)] and "a password of your own" in shut[1].text,
          "a memo without a copy says to them in words that it is the client's own; to a colleague who must first set "
          "a password it says that")
    with _mode("developer"):
        lists = {who: {r["item"]: f"{r['status']}: {r['evidence']}" for r in ok(c.get(tract))["checklist"]}
                 for who, c in (("nowhere", people["nowhere"]), ("theirs", theirs), ("viewer", people["viewer"]))}
    rows_of = {who: [r[k] for k in ("Title and survey", "Studies still needed")] for who, r in lists.items()}
    check(["needs confirmation" in t and "not shown to you" in t for t in rows_of["nowhere"]] == [True, True]
          and rows_of["theirs"] == rows_of["viewer"] and "title commitment is in the data room" in rows_of["theirs"][0],
          f"a presentation's checklist says of a paper that it is not shown to them, and not that there is none "
          f"({rows_of['nowhere']})")
    price = "7,654,321"
    found = [ok(theirs.get(f"/api/alerts?q={word}"))["total"] for word in (price, "DEMO-1", "zqtask")]
    box = ok(theirs.get("/api/alerts"))
    check(box["unread"] == sum(not a["read"] for a in box["alerts"]) > 0, "and their unread are counted of those alone")
    check(A.q("select id from alerts where user_id=? and text like ?", (ids["theirs"], f"%{price}%"))
          and not found[0] and found[1] > found[2] > 0,
          f"an alert on file with a price is not found by the price, and one that is told to them by its words {found}")
    deadline = A.q1("select id from tasks where title='zxdeadline' and site_id=? order by id", (C["sites"],))["id"]
    ok(admin.patch(f"/api/tasks/{deadline}", json={"assigned_to": ids["theirs"], "due_at": time.strftime("%Y-%m-%d")}))
    monitor.due_tasks(400.0)
    mine = ok(theirs.get(f"/api/projects/{C['projects']}"))["tasks"]
    alerts = ok(theirs.get("/api/alerts"))["alerts"]
    check([t_["id"] for t_ in mine if t_["title"] == "zxdeadline"] == [deadline]
          and {a["data"]["task_id"] for a in alerts if "zxdeadline" in a["text"]} == {deadline},
          "a deadline of the deal that is given to a consultant is told to them, that one alone")
    check("zxdeadline" in [t_["title"] for t_ in ok(theirs.get("/api/digest"))["tasks"]["list"]]
          and "in what is told to you" in ok(people["nowhere"].get("/api/digest"))["headline"],
          "the digest tells it as well, and a week with nothing to tell a consultant is not called a quiet one")
    ok(admin.delete(f"/api/tasks/{deadline}"))
    check("zxdeadline" not in theirs.get("/api/alerts").text, "and none of the deal's once it is deleted")

    print("\na saved search is run for the workspace, by whoever runs it")
    ran, search = [], A.run_search

    def seen(text, w, *a, **k):
        ran.append((w.get("default_load_mw"), w.get("default_water_afy")))
        found = search(text, w, *a, **k)                  # (with rows under the first list too)
        return {**found, "qualified_rows": [{**r} for r in found["tier1"]] + found["qualified_rows"]}
    A.run_search = seen                                                        # type: ignore[assignment]
    by = {who: ok(c.post(f"/api/searches/{C['saved_searches']}/run", json={})) for who, c in
          (("admin", admin), ("theirs", theirs))}
    A.run_search = search                                                      # type: ignore[assignment]
    short = {who: [p for r in f["tier1"] + f["qualified_rows"] for p in r["penalties"] if " need" in p]
             for who, f in by.items()}
    check(ran == [(8771.0, 23451.0)] * 2 and by["admin"]["target"]["load_mw"] == 8771.0
          and by["theirs"]["target"]["load_mw"] == 150.0 and not said(json.dumps(by["theirs"])) - {"zqsearch"}
          and short["admin"] and not short["theirs"],
          "both runs screen for the client's own target, and the consultant's answer does not tell it, nor what a "
          f"tract lacks against it ({short['admin'][:1]})")

    # --------------------------------------------------------- every write route --
    print("\nand none of them writes there")
    T, R = "/api/site/{county}/{apn}", "/api/records/tract/{county}/{apn}"
    bodies: dict[str, dict] = {                                                # what an analyst may send
        f"POST {T}/requests": {"kind": "access", "authority": "The county", "question": "Is it open?", "body": "x"},
        "PATCH /api/requests/{rid}": {"recipient": "x"},
        "POST /api/requests/{rid}/files": {"name": "x.txt", "content_b64": filed},
        "PATCH /api/research/{rid}": {"answer": "x", "source": "x"},
        f"POST {T}/contacts": {"role": "broker", "name": "x"},
        "PATCH /api/contacts/{cid}": {"org": "x"},
        f"POST {T}/offers": {"kind": "loi", "price": 1_000_000},
        "PATCH /api/offers/{oid}": {"note": "x"},
        f"POST {T}/comms": {"kind": "call", "direction": "out", "summary": "x"},
        f"POST {T}/tasks": {"title": "x"},
        "PATCH /api/tasks/{tid}": {"title": "x"},
        "POST /api/tasks/bulk": {"ids": [C["tasks"]], "done": True},
        f"POST {T}/models": {"name": "x", "inputs": {"deal": "land"}, "outputs": run},
        f"POST {T}/documents": {"kind": "other", "name": "x.txt", "content_b64": paper},
        f"POST {T}/market": {"kind": "asking", "price": 1_000_000, "date": "2026-10-02", "source": "x"},
        f"POST {R}/notes": {"id": "S01", "note": "x"},
        f"POST {R}/copy-request": {"ids": ["S01"], "save": True},
        "PATCH /api/projects/{pid}": {"description": "x"},
        "POST /api/projects/{pid}/copy": {"name": "x"},
        "POST /api/projects/{pid}/sites": {"county": "Bell", "apn": "DEMO-3"},
        "POST /api/projects/{pid}/move": {"ids": [C["sites"]], "stage": "contacted"},
        "POST /api/projects/{pid}/import": {"text": "county,apn\nBell,DEMO-2\n"},
        "PATCH /api/sites/{sid}": {"note": "x"},
        "POST /api/sites/assign": {"ids": [C["sites"]], "assigned_to": C["users"]},
        "POST /api/searches": {"name": "x", "text": ask["criteria_text"], "project_id": C["projects"]},
        "PATCH /api/searches/{sid}": {"name": "x"},
        "PATCH /api/reports/{rid}": {"access": "workspace"},
        "POST /api/reports": {"county": "Bell", "apn": "DEMO-1"},
    }

    def write(c, m: str, p: str):
        return c.request(m, address(p), json=bodies.get(f"{m} {p}", {}) if m != "DELETE" else None)
    came: dict[str, set[int]] = {}
    for who in OUTSIDERS:
        before, heard = rows(), set()
        for m, p in writes:
            r = write(people[who], m, p)
            heard |= said(r.text)
            came.setdefault(f"{m} {p}", set()).add(r.status_code)
            if r.status_code >= 500:
                broke.append(f"{who} {m} {p} {r.status_code}")
        check(not heard and not (moved := changed(before)),
              f"{who}: {len(writes)} writes leave every row as it was and tell nothing {heard or ''} {moved or ''}")
    reader = TestClient(A.app, headers={"Authorization": f"Bearer {key}"}, raise_server_exceptions=False)
    by = [write(c, "POST", f"{R}/notes").status_code for c in (people["viewer"], reader)]
    check(by == [403, 403] and ok(reader.get(address(f"{R}/notes")))["notes"] == {"S01": "zqrunsheet"},
          "nor does a viewer, or a key that only reads, write over a colleague's note on the runsheet")

    def kept_by_a_key() -> str:
        """The store, but for what a key's call itself leaves: its last use, and a saved search's last run (api.md)."""
        return repr([(t, *(tuple(v for k, v in r.items() if t != "api_keys" or k != "last_used")
                           for r in A.q(f"select * from {t} order by rowid")))
                     for t in tables if t not in ("activity", "sessions", "saved_searches")])
    wrote, was = [], kept_by_a_key()
    for m, p in writes:
        if (r := write(reader, m, p)).status_code >= 500 or kept_by_a_key() != was:
            wrote.append(f"{m} {p} {r.status_code}")
            was = kept_by_a_key()
    check(not wrote, f"and no write route takes anything from a key that only reads {wrote or ''}")
    before = rows()
    heard = set().union(*(said(write(theirs, m, p).text) for m, p in writes))
    moved = changed(before)
    check(not {w for w in heard if w[1] != "q"} and sorted(moved) ==
          ["alerts", "copy_requests", "records_notes", "saved_searches", "site_events", "site_watch", "sites"],
          "the project's own consultant leaves a note on the site (its followers hear of it) and one on the runsheet, "
          f"runs its search, follows it or stops, and lists the copies to ask for: no more ({', '.join(moved)})")
    refused = [f"{m} {p} {r.status_code}" for m, p in writes
               if f"{m} {p}" in bodies and (r := write(admin, m, p)).status_code != 200]
    check(not refused, f"what they sent to {len(bodies)} of these routes is taken from an admin {refused or ''}")
    held = sqlite3.connect(":memory:")
    A._dbcon.backup(held)
    mute = [at for m, p in writes if (at := f"{m} {p}") not in MUTE | set(bodies) and came[at] != {403}
            and write(admin, m, p).status_code >= 400]
    held.backup(A._dbcon._con)
    held.close()
    check(not mute, "and every other but those named above refuses an outsider, or is answered to an admin "
                    f"{mute or ''}")
    check(not broke, f"and no route breaks for any of them {broke or ''}")

    was, at = rows(), f"/api/sites/{C['sites']}"
    refused = [r.status_code for r in (
        theirs.patch(at, json={"note": "x", "contact": {"summary": "x"}}),
        theirs.patch(at, json={"note": "x", "assigned_to": C["users"]}),
        admin.patch(at, json={"stage": "contacted", "note": "x", "project_id": 9_999}),
        admin.patch(at, json={"stage": "contacted", "note": "x", "assigned_to": 9_999}))]
    check(refused == [403, 403, 404, 400] and not (moved := changed(was)),
          f"a save of a site that is refused is refused whole ({refused}) {moved or ''}")
    far = db.create_workspace(A._dbcon, "Customer X", "far@example.com", "X Admin", "far-password-1")
    foreign = ok(signed_in(A, "far@example.com", "far-password-1").post("/api/projects", json={"name": "Theirs"}))["id"]
    at, was = f"/api/searches/{C['saved_searches']}", rows()
    refused = [admin.patch(at, json={"name": "x", "project_id": p}).status_code for p in (foreign, 9_999, "x")]
    asked = {"email": "invited@example.com", "role": "external"}
    refused += [admin.post("/api/team", json={**asked, "project_id": p}).status_code for p in (foreign, 9_999, "x")]
    check(refused == [404, 404, 400] * 2 and not (moved := changed(was)),
          f"no saved search and no consultant is put on a project of another customer, or on none ({refused}) "
          f"{moved or ''}")
    ok(admin.patch(at, json={"project_id": another})); ok(admin.patch(at, json={"project_id": C["projects"]}))
    ok(admin.post("/api/team", json={**asked, "project_id": another}))
    by_number = [f"/api/{of}" for of in ("projects/{}", "sites/{}", "requests/{}/letter", "documents/{}")]
    told_of = {who: sorted({(r.status_code, r.json().get("detail")) for of in by_number
                            for n in (C[of.split("/")[2]], 9_999) for r in (people[who].get(of.format(n)),)})
               for who in ("nowhere", "elsewhere")}
    check(set(map(repr, told_of.values())) == {repr([(403, guest.FILE), (403, "you are not on this project")])},
          f"and a number tells an outsider nothing: they are refused alike, whether there is such a row or not "
          f"({told_of})")
    seen_by = [ok(c.get("/api/data"))["monitor"]["pass"] for c in (theirs, admin)]
    check(seen_by[0] is None and seen_by[1]["task_alerts"] == 4829,
          "what the monitor's last pass counted, over every project, is told to no consultant")

    print("\nwhat is told besides")
    odd = [f"{at}?{t}" for t in ("load_mw=nan", "load_mw=inf", "water_afy=-1", "acres_min=many", "acres_max=1e12")
           for at in ("", "/research") if theirs.get(f"/api/site/Bell/DEMO-4{at}?{t}").status_code not in (400, 422)]
    check(not odd, f"a target in the address that is no figure is refused, and breaks nothing off {odd or ''}")
    failed = A._told_failure(FileNotFoundError(2, "No such file or directory", "/srv/acre/index/Bell.parquet"))
    check("Bell.parquet" in failed and "/srv" not in failed,
          f"a file that is missing is told without its folder ({failed})")
    # an admin's keys and webhooks are the workspace's: they go on when that person is no longer one, and it is said
    new = ok(admin.post("/api/team", json={"email": "second@example.com", "role": "admin"}))
    ok(signed_in(A, "second@example.com", new["temporary_password"]).post("/api/password",
                                                                          json={"password": "second-one"}))
    second_admin = signed_in(A, "second@example.com", "second-one")
    for name in ("Ended", "Nightly"):
        ok(second_admin.post("/api/keys", json={"name": name, "scope": "read"}))
    A.x("update api_keys set revoked=1 where name='Ended'")
    for url, active in (("https://off.example", 0), ("https://hook.example", 1)):
        A.x("insert into webhooks (workspace_id, url, secret, active, created_by, created) values (?,?,?,?,?,?)",
            (ws["id"], url, "x", active, new["id"], A.now()))
    on = [*(ok(admin.patch(f"/api/team/{new['id']}", json={"role": role})) for role in ("viewer", "external")),
          ok(admin.delete(f"/api/team/{new['id']}")), ok(admin.delete(f"/api/team/{ids['nowhere']}"))]
    check([([k["name"] for k in r["go_on"]["keys"]], [h["url"] for h in r["go_on"]["webhooks"]]) for r in on[:3]]
          == [(["Nightly"], ["https://hook.example"])] * 3 and "go_on" not in on[3],
          "when an admin is made a consultant, or is removed, the keys and webhooks they made are named: they go on")
    # several sites moved at once, as the project's page moves them
    ok(theirs.post(f"/api/sites/{second}/watch", json={}))
    ok(admin.post(f"/api/projects/{C['projects']}/move", json={"ids": [second, C["sites"]], "stage": "diligence"}))
    last = ok(theirs.get("/api/alerts"))["alerts"][0]["text"]
    check(last == "Bell DEMO-4: LOI → diligence",
          f"a move of several sites at once is told to who follows one ({last})")
    # the pooled network tells an office's answers where two customers name the office, and a typed name is one's own
    other = db.create_workspace(A._dbcon, "Customer E", "e@example.com", "E Admin", "e-password-1")["id"]
    A.x("update workspaces set share_knowledge=1 where id in (?,?)", (ws["id"], other))
    mine = [e for e in A.knowledge.entries(A.q, ws["id"]) if e.get("authority") == "zqauthority"]
    pools = []
    for theirs_too in (0, 1):
        with mock.patch.object(A.knowledge, "entries", lambda q, w: mine * (3 if w == ws["id"] else theirs_too)):
            pools.append(list(A._pooled()["by_authority"]))
    check(mine and pools == [[], ["zqauthority"]],
          f"an office that one customer alone names is not in the pool ({pools})")


def copies(A) -> None:
    """A project's memo is written twice: the client's own, and a copy for the project's outside consultants
    (guest.py). The copy is held to the memo that would be written had nobody dealt: the same one, made while the deal's
    rows are out of the store. No list of the words that give a deal away is kept: the first was found wanting in two of
    every five states of one."""
    import guest
    import present
    from smoke_present import _mode
    print("\na memo and its copy for the outside consultants, through the states of a deal")
    ws = db.create_workspace(A._dbcon, "Customer D", "d@example.com", "D Admin", "d-password-1")
    admin, stranger = signed_in(A, "d@example.com", "d-password-1"), TestClient(A.app)

    def made(path: str, **d) -> int:
        return ok(admin.post(path, json=d))["id"]
    tract, pid = "/api/site/Bell/DEMO-1", made("/api/projects", name="Dealt", criteria_text="300 acres in Bell County")
    for apn in ("DEMO-1", "DEMO-2"):                     # (the second set aside, for a reason that a person gave)
        ok(admin.post(f"/api/projects/{pid}/sites", json={"county": "Bell", "apn": apn}))
    site, aside = (r["id"] for r in A.q("select id from sites where project_id=? order by apn", (pid,)))
    ok(admin.patch(f"/api/sites/{aside}", json={"stage": "rejected", "reason": "The road is closed"}))
    people = {}
    for who, role in (("follower", "external"), ("colleague", "viewer")):
        new = ok(admin.post("/api/team", json={"email": f"{who}@example.com", "role": role, "project_id": pid}))
        people[who] = signed_in(A, f"{who}@example.com", new["temporary_password"])
        ok(people[who].post("/api/password", json={"password": f"{who}-password-1"}))
        ok(people[who].post(f"/api/sites/{site}/watch", json={}))
    follower, colleague = people["follower"], people["colleague"]
    run = ok(admin.get(tract + "/underwrite.json?load_mw=100&water_afy=100"))["underwriting"]
    kinds = (("/api/reports", {"county": "Bell", "apn": "DEMO-1", "site_id": site}),
             (f"/api/projects/{pid}/packet", {"note": "The second is the one to read"}),
             (f"/api/projects/{pid}/report", {}))

    def written() -> dict[str, list[str]]:
        """The project's memos written anew (in a presentation the two that it has), each with its Markdown: the
        client's own and the copies, but for the minute."""
        out: dict[str, list[str]] = {"own": [], "copy": []}
        for path, d in kinds[:2] if present.ON else kinds:
            r = A.q1("select token, guest_token, title from reports where id=?", (made(path, **d),))
            for whose, token in (("own", r["token"]), ("copy", r["guest_token"])):
                for form in ("", ".md"):
                    text = stranger.get(f"/r/{token}{form}").text + r["title"]
                    out[whose].append(re.sub(r"ev-[0-9a-f]{10}|\d{4}-\d\d-\d\d \d\d:\d\d", "", text)
                                      .replace(NEXT, TODAY))
        return out

    def undealt() -> dict[str, list[str]]:
        """The same, had nobody dealt: without the deal's rows, and without the reason that it gave a stage. The store
        is put back after."""
        held = sqlite3.connect(":memory:")
        A._dbcon.backup(held)
        for sql in ("delete from offers", "delete from contacts", "delete from comms",
                    "delete from tasks where offer_id is not null",
                    "delete from models where json_extract(inputs_json, '$.offer') is not null",
                    "delete from site_events where kind in ('offer', 'contact')",
                    f"update sites set stage_reason=null where id={site}"):
            A.x(sql)
        try:
            return written()
        finally:
            held.backup(A._dbcon._con)
            held.close()

    # what a copy is to leave out of a memo with no deal in it: the step to the owner, what the network knows and the
    # deal's two columns; and what it says of that
    apart = re.compile(r"(?:<li>|\d+\. )Approach the owner of record[^<\n]*(?:</li>|\n)|(?m:^\d+\. )"
                       r"|<h3>What the network knows</h3>(?:<p>[^<]*</p>)*"
                       r"|<th>(?:Offer|Next deadline)</th>|<td>—</td>| (?:Offer|Next deadline) \|| — \||---\|"
                       rf"|(?:<br>| )This copy is for [^:]*: {re.escape(guest.DEAL)}, and is not in it\.")

    def less(two: dict[str, list[str]]) -> bool:
        """Whether the copies leave out more than that."""
        return [apart.sub("", unescape(t)) for t in two["own"]] != [apart.sub("", unescape(t)) for t in two["copy"]]

    offer: dict[str, int] = {}

    def put(name: str, price: int, **d) -> None:
        offer[name] = made(tract + "/offers", price=price, **d)

    def to(name: str, *states: str) -> None:
        for status in states:
            ok(admin.patch(f"/api/offers/{offer[name]}", json={"status": status}))
    steps = {
        "a model run on a price": lambda: made(tract + "/models", name="Ours", outputs=run,
                                               inputs={**run["inputs"], "offer": 7_654_321}),
        "a contact": lambda: made(tract + "/contacts", role="broker", name="A broker"),
        "a call": lambda: made(tract + "/comms", kind="call", direction="out", summary="They may sell"),
        "a letter drafted": lambda: put("loi", 7_654_321, kind="loi"),
        "sent": lambda: to("loi", "sent"),
        "a deadline of it in one's own words": lambda: ok(admin.patch(
            f"/api/tasks/{A.q1('select id from tasks where offer_id=?', (offer['loi'],))['id']}",
            json={"title": "Ring them"})),
        "their counter": lambda: put("theirs", 8_765_432, kind="counter", parent_id=offer["loi"]),
        "ours": lambda: put("ours", 7_654_321, kind="counter", direction="out", parent_id=offer["theirs"]),
        "ours sent": lambda: to("ours", "sent"),
        "accepted": lambda: to("ours", "accepted"),
        "withdrawn": lambda: to("ours", "withdrawn"),
        "an offer refused": lambda: (put("offer", 8_765_432, kind="offer"), to("offer", "sent", "rejected")),
        "a letter lapsed": lambda: (put("last", 8_765_432, kind="loi"), to("last", "sent", "expired")),
    }
    lots = A.q1("select token, guest_token from reports where id=?",
                (made("/api/reports", **kinds[0][1], strategy="develop_and_sell_lots"),))
    thin = ["lots"] * less({k: [stranger.get(f"/r/{lots[t]}").text]
                            for k, t in (("own", "token"), ("copy", "guest_token"))})
    posted: list[dict] = []                              # what the workspace's webhooks would be sent
    odd, silent, bare, table, unsaid = [], [], {}, "", []
    with mock.patch.object(A.hooks, "dispatch", lambda w, kind, payload: posted.append(payload)):
        for name, step in steps.items():
            step()
            stage = A.q1("select stage from sites where id=?", (site,))["stage"]
            told = written()
            if stage not in bare:                        # (but for the deal it is the stage alone that moves)
                bare[stage] = undealt()
            odd += [name] * (told["copy"] != bare[stage]["copy"])
            silent += [name] * (told["own"] == bare[stage]["own"])
            unsaid += [name] * ([guest.DEAL in unescape(t) for t in told["copy"] + told["own"]]
                                != [True] * 6 + [False] * 6)
            table = " ".join(told["own"]) if name == "their counter" else table
    check(not odd and not silent and len(bare) == 4,
          f"in each of {len(steps)} states of a deal the copies of the site's memo, the packet and the pipeline memo "
          "are, word for word, those of a tract that nobody deals for, and the client's own are not "
          f"{odd or ''} {silent or ''}")
    thin += [stage for stage, two in bare.items() if less(two)]
    for mode in ("developer", "oilfield"):
        with _mode(mode):
            told, without = written(), undealt()
        thin += [mode] * less(without)
        odd += [mode] * (told["copy"] != without["copy"] or told["own"] == without["own"] or len(told["own"]) != 4)
        unsaid += [mode] * ([guest.DEAL in unescape(t) for t in told["copy"] + told["own"]]
                            != [True] * 4 + [False] * 4)
    check(not odd, f"and so they are in the two presentations, whose fact memos tell the deal's letters {odd or ''}")
    check(not thin, "and but for the step to the owner, the network and the deal's two columns, a copy tells all that "
                    f"the client's own memo of a tract without a deal tells {thin or ''}")
    uneven = [t for two in bare.values() for text in (*two["own"], *two["copy"])
              for t in re.findall(r"(?:^\|.*\n)+", text, re.M)
              if len({row.count("|") for row in t.split("\n")[:-1]}) > 1]
    told_of = [h for two in bare.values() for text in two["copy"]
               for h in ("<th>Offer", "| Offer |", "Next deadline") if h in text]
    check(not uneven and not told_of, "in Markdown each table has as many cells in a row as in its head, and a copy "
                                      f"has no column of offers or deadlines, an empty one either {uneven or ''} "
                                      f"{told_of or ''}")
    check(not unsaid, "each copy says that the negotiation is not in it, before there is one too, and the client's own "
          f"says no such thing {unsaid or ''}")
    check(all(t in table for t in ("ours $7,654,321, theirs $8,765,432 (+15%)", "(the gap is +15% on our last figure)",
                                   "1 site with an offer or a counter on the table")),
          "the client's own memos give the two prices on the table and the gap, and count the site that has them")
    texts = {who: [p["text"].split(": ", 1)[1] for p in posted if (p["for"] or {}).get("email") == f"{who}@example.com"]
             for who in people}
    check(texts["follower"] == ["identified → contacted", "contacted → LOI", "LOI → diligence"]
          and not said(json.dumps([p for p in posted if (p["for"] or {}).get("email") == "follower@example.com"]))
          and len([t for t in texts["colleague"] if "$" in t]) == 10,
          "a webhook is sent a follower's alert as they are told it: a consultant's without the price, and none for an "
          f"offer's own move ({texts['follower']}, {len(texts['colleague'])} of a colleague's)")

    # ------------------------------------------------------------- the links --
    ids = [made(path, **{**d, "access": "workspace"}) for path, d in kinds]
    rows = [A.q1("select * from reports where id=?", (i,)) for i in ids]
    lists = {who: [c.get(at).text for at in ("/api/reports", f"/api/projects/{pid}")] for who, c in people.items()}
    every = A.q("select token, guest_token from reports where workspace_id=?", (ws["id"],))
    check(not [r for r in every for text in (*lists["follower"], follower.get("/api/digest").text,
                                             follower.get("/api/digest.md").text) if r["token"] in text]
          and all(r["guest_token"] in text for r in rows for who in people for text in lists[who])
          and all(r["token"] in text for r in rows for text in lists["colleague"]),
          "a consultant is given the link of each copy and of no memo of the client's own; the client is given both")
    out = ok(admin.get("/api/workspace/export?format=json"))["tables"]["reports"]
    check([(r["token"], r.get("guest_token")) for r in out] == [(r["token"], r["guest_token"]) for r in every],
          "and both are in the export of the workspace")
    printed: list[str] = []

    def prints(cmd, **k):
        printed.append(cmd[-1])
        with open(cmd[-2].split("=", 1)[1], "wb") as fh:
            fh.write(cmd[-1].encode())
    odd = []
    with mock.patch.object(A, "CHROME", "x"), mock.patch.object(A.subprocess, "run", prints):
        for r in rows:
            for form in ("", ".md", ".pdf"):
                own, copy = (colleague.get(f"/r/{r[t]}{form}").content for t in ("token", "guest_token"))
                got = [follower.get(f"/r/{r[t]}{form}").content for t in ("token", "guest_token")]
                shut = [stranger.get(f"/r/{r[t]}{form}").status_code for t in ("token", "guest_token")]
                odd += [f"{r['kind']}{form}"] * (got != [copy, copy] or own == copy or shut != [401, 401])
    check(not odd and len(printed) == 6 and all(sum(r[t] in p for p in printed) == 1 for r in rows
                                                for t in ("token", "guest_token")),
          "by either link a consultant reads the copy, printed to PDF too, a colleague what the link is of, and a "
          f"stranger, of what is kept to the workspace, nothing {odd or ''}")
    A.x("update reports set expires=1 where id=?", (ids[1],))
    over = {c.get(f"/r/{rows[1][t]}").status_code
            for c in (*people.values(), stranger) for t in ("token", "guest_token")}
    A.x("update reports set expires=null where id=?", (ids[1],))
    check(over == {410}, f"a memo whose last day is over opens by neither link ({over})")
    left = set(os.listdir(A.REPORTS_DIR))
    refused = [admin.post(path, json={**d, "expires_days": "soon"}).status_code for path, d in kinds]
    check(refused == [400] * 3 and set(os.listdir(A.REPORTS_DIR)) == left
          and len(A.q("select id from reports where workspace_id=?", (ws["id"],))) == len(every),
          f"a memo whose share settings are refused leaves no row and no file, of its copy either ({refused})")
    typed = {**kinds[0][1], "use": "data_center", "load_mw": 877, "water_afy": 4321, "rank": 3, "top_pct": 0.5,
             "funnel": {"analysed": 14_233}}
    two = A.q1("select token, guest_token from reports where id=?", (made("/api/reports", **typed),))
    own, copy = (stranger.get(f"/r/{two[t]}").text for t in ("token", "guest_token"))
    check([[w in unescape(t) for w in ("877 MW", "4,321 acre-ft", "14,233")] for t in (own, copy)]
          == [[True] * 3, [False] * 3] and "150 MW" in copy,
          "a memo written at figures of the client's own, from a search of theirs, tells them; its copy stands on the "
          "project's target and says nothing of the search")
    ok(admin.delete(f"/api/reports/{rows[2]['id']}"))
    gone = [f for f in os.listdir(A.REPORTS_DIR) if f.startswith((rows[2]["token"], rows[2]["guest_token"]))]
    still = [c.get(f"/r/{rows[2][t]}").status_code for c in people.values() for t in ("token", "guest_token")]
    check(not gone and still == [404] * 4,
          f"a revoked memo takes its copy along, with the Markdown and the PDF of both {gone or ''}")
    ok(admin.patch(f"/api/reports/{ids[0]}", json={"access": "link"}))
    for t in ("token", "guest_token"):
        os.remove(os.path.join(A.REPORTS_DIR, rows[0][t] + ".md"))
    twin = {who: [c.get(f"/r/{rows[0][t]}.md").status_code for t in ("token", "guest_token")]
            for who, c in (("stranger", stranger), *people.items())}
    check(twin == {"stranger": [404, 404], "follower": [404, 404], "colleague": [200, 200]},
          f"a memo's Markdown that is gone is written anew, of what is on file today, for a colleague alone ({twin})")
    elsewhere = made("/api/projects", name="Elsewhere", criteria_text="300 acres in Bell County")
    ok(admin.post(f"/api/projects/{elsewhere}/sites", json={"county": "Bell", "apn": "DEMO-4"}))
    made("/api/site/Bell/DEMO-4/tasks", title="Ring the county", due_at=time.strftime("%Y-%m-%d"))
    text = stranger.get(ok(admin.post(f"/api/projects/{elsewhere}/report", json={}))["url"] + ".md").text
    check("Ring the county" in text and "on the table" not in text,
          "a site with a deadline and no offer is not counted among those with an offer on the table")
    named = made("/api/reports", county="Bell", apn="DEMO-1", site_id=site, project_id=elsewhere)
    check(A.q1("select guest_token from reports where id=?", (named,))["guest_token"] is None
          and ok(follower.get("/api/reports"))["kept_back"] == {"deal": guest.DEAL, "memos": 1},
          "a memo that names another project than the site's is written for the client alone, and is counted")
    loose = A.x("insert into sites (workspace_id, county, apn, stage, added, updated) values (?,?,?,?,?,?)",
                (ws["id"], "Bell", "DEMO-5", "identified", A.now(), A.now()))
    named = made("/api/reports", county="Bell", apn="DEMO-5", site_id=loose)
    check(A.q1("select guest_token from reports where id=?", (named,))["guest_token"] is None,
          "and so is the memo of a site in no project, which stands on the workspace's own target")
    told = [r["token"] for r in ok(follower.get("/api/reports"))["reports"]]
    for n in range(201):
        A.x("insert into reports (workspace_id, project_id, title, token, path, created) values (?,?,?,?,?,?)",
            (ws["id"], pid, "Older", f"older{n}", "", A.now() + 60))
    full = ok(follower.get("/api/reports"))
    A.x("delete from reports where title='Older'")
    check([r["token"] for r in full["reports"]] == told != [] and full["kept_back"]["memos"] == 202,
          "and however many have no copy, the copies are on the list")
    # the site goes to the other project, whose consultant is on no other
    new = ok(admin.post("/api/team", json={"email": "farther@example.com", "role": "external",
                                           "project_id": elsewhere}))
    farther = signed_in(A, "farther@example.com", new["temporary_password"])
    ok(farther.post("/api/password", json={"password": "farther-one"}))
    A.x("update sites set readiness=1, snapshot_json=? where id=?",
        (json.dumps({"target": {"load_mw": 641.5}, "readiness": 1}), site))
    moved = A.rescore_live(pid, ws["id"])["alerts"]
    left = [r["guest_token"] for r in A.q("select guest_token from reports where site_id=? and guest_token is not null",
                                          (site,))]
    ok(admin.patch(f"/api/sites/{site}", json={"project_id": elsewhere}))
    over = {at: farther.get(f"/api/{at}").text for at in ("reports", f"projects/{elsewhere}", f"sites/{site}", "sites",
                                                          "alerts", "digest", "digest.md")}
    odd = [at for at, text in over.items() if "Dealt" in text or "641.5" in text]
    hits = [ok(farther.get(f"/api/alerts?q={word}"))["total"] for word in ("Dealt", "readiness")]
    check(moved == 1 and len(left) > 1 and not odd and hits == [0, 1]
          and not [f for f in os.listdir(A.REPORTS_DIR) if f.startswith(tuple(left))]
          and "readiness 1 → " in over["alerts"] and "readiness 1 → " in over[f"sites/{site}"],
          "a site that goes to another project takes its history along, and to that one's consultants neither the name "
          f"nor the target of the first is told: the copies of its memos stay behind {odd or ''} ({hits})")
    again = ok(admin.post(f"/api/projects/{elsewhere}/copy", json={"name": "Again", "members": True}))["id"]
    first = [e["text"] for e in ok(farther.get(f"/api/projects/{again}"))["activity"]]
    check(set(first) == {"identified (copied)"}, f"nor is the project that another was copied from ({set(first)})")
    ok(admin.patch(f"/api/projects/{pid}", json={"members": []}))
    check([follower.get(f"/r/{rows[1][t]}").status_code for t in ("token", "guest_token")] == [404, 404]
          and not ok(follower.get("/api/reports"))["reports"],
          "and a consultant who leaves the project leaves the copies")


def numbers() -> None:
    """A row's number is given once (db._once): what hung on a deleted row does not come to hang on the next one."""
    print("\na number is given once")
    path, serial = os.path.join(TMP, "older.sqlite"), itertools.count(-1, -1)

    def add(con, table: str, **d) -> int:
        """A row with these, and with anything in the columns that must hold something."""
        must = {c[1]: next(serial) for c in con.execute(f"pragma table_info({table})")
                if c[3] and c[4] is None and c[1] != "id"}
        row = {**must, **d}
        return con.execute(f"insert into {table} ({', '.join(row)}) values ({', '.join('?' * len(row))})",
                           tuple(row.values())).lastrowid

    def store(con) -> dict[str, list]:
        return {t: con.execute(f"select * from {t} order by rowid").fetchall() for (t,) in con.execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall()}
    con = sqlite3.connect(path)                          # as every store was made until 2026-12-28
    con.executescript(db.SCHEMA)
    tables = [t for t, in con.execute("select name from sqlite_master where sql like '%(id integer primary key,%'")]
    for t in tables:
        add(con, t, id=5)
    columns = {t: [c[1] for c in con.execute(f"pragma table_info({t})")] for t in store(con)}
    top = dict.fromkeys(tables, 5)
    for t, names in db._NAMED_IN.items():                # a row that is gone, and every row that still names it
        for c, at in ((c, at) for c in names for at in columns if c in columns[at]):
            top[t] += 7
            add(con, at, **{c: top[t]})
    top["tasks"] += 7
    add(con, "alerts", data_json=json.dumps({"task_id": top["tasks"]}))
    top = {t: max(top[t], con.execute(f"select max(id) from {t}").fetchone()[0]) for t in tables}
    was = store(con)
    con.commit(); con.close()

    def keeps(con) -> bool:
        return {t: [tuple(r)[:len(columns.get(t, ()))] for r in rows] for t, rows in store(con).items()} == was
    with mock.patch.dict(db._NAMED_IN, webhooks=None), contextlib.suppress(TypeError):
        db.connect(path)                                 # broken off halfway, it leaves the store as it was
    gc.collect()                                         # (and the connection it was broken off on is let go)
    con = sqlite3.connect(path)
    check(keeps(con), "an older store whose bringing over is broken off keeps its rows and its tables")
    con.close()
    con = db.connect(path)
    same = keeps(con) and not con.in_transaction
    given = {t: add(con, t) for t in tables}
    con.commit(); con.close()
    check(len(tables) > 20 and same and given == {t: n + 1 for t, n in top.items()},
          f"an older store's {len(tables)} tables keep their rows, and count on from the highest number that any row "
          f"still names {[t for t in tables if given[t] != top[t] + 1] or ''}")
    con = db.connect(path)
    for t in tables:
        con.execute(f"delete from {t} where id=?", (given[t],))
    again = {t: add(con, t) for t in tables}
    kept, fresh = (dict(tuple(r) for r in c.execute(
        "select name, sql from sqlite_master where type='index' and sql is not null"))
                   for c in (con, db.connect(os.path.join(TMP, "fresh.sqlite"))))
    named = {"workspace_id", *(c for names in db._NAMED_IN.values() for c in names)}
    unlike = [t for t, sql in con.execute("select name, sql from sqlite_master where type='table'").fetchall()
              if "autoincrement" not in sql
              and [c for c in con.execute(f"pragma table_info({t})") if c[1] == "id" and c[5]]]
    unlike += [f"{t}.{c[1]}" for t in store(con) for c in con.execute(f"pragma table_info({t})")
               if c[2].lower() == "integer" and re.search(r"_(id|by|to|user)$", c[1]) and c[1] not in named]
    check(not unlike, f"no table is made in words that db._once does not know, and no column names a row unknown to it "
                      f"{unlike or ''}")
    check(all(again[t] == given[t] + 1 for t in tables) and kept and kept == fresh,
          "and the number of a deleted last row is not given to the next, whatever the table; its indexes are those of "
          "a new store")
    con = sqlite3.connect(os.path.join(TMP, "added.sqlite"))
    con.executescript(db.SCHEMA + """
        create view own_view as select s.apn from sites s join projects p on p.id=s.project_id;
        create table "own table" (name text, user_id text); insert into "own table" values ('x', 'A-17');
        create trigger own_trigger after insert on sites begin insert into "own table" values (new.apn, 'y'); end;""")
    con.close(); con = db.connect(os.path.join(TMP, "added.sqlite"))
    add(con, "sites", apn="DEMO-1", project_id=add(con, "projects"))
    own = [[tuple(r) for r in con.execute(f"select * from {t}")] for t in ("own_view", '"own table"')]
    check(own == [[("DEMO-1",)], [("x", "A-17"), ("DEMO-1", "y")]],
          f"a view, a table and a trigger that an operator has added to the store stand and work as they did ({own})")


def papers(A) -> None:
    """The data room (diligence.py): what a paper says is so is a finding, what it only names stands beside it with its
    sentence, and a paper that an older reader read is read again, once."""
    import monitor
    from smoke_present import _mode
    print("\nthe data room: what a paper only names, and the papers that an older reader read")
    ws = db.create_workspace(A._dbcon, "Customer P", "p@example.com", "P Admin", "p-password-1")["id"]
    db.create_workspace(A._dbcon, "Customer Q", "q@example.com", "Q Admin", "q-password-1")
    admin, other = signed_in(A, "p@example.com", "p-password-1"), signed_in(A, "q@example.com", "q-password-1")

    def add(who, apn: str, kind: str, name: str, text: str) -> dict:
        blob = base64.b64encode(text.encode()).decode()
        return ok(who.post(f"/api/site/Bell/{apn}/documents", json={"kind": kind, "name": name, "content_b64": blob}))

    def of(d: dict, what: str = "findings") -> dict:
        return {f["key"]: f for f in d.get(what) or []}
    pid = ok(admin.post("/api/projects", json={"name": "Papers", "criteria_text": "300 acres in Bell County"}))["id"]
    ok(admin.post(f"/api/projects/{pid}/sites", json={"county": "Bell", "apn": "DEMO-3"}))
    title = """COMMITMENT FOR TITLE INSURANCE
SCHEDULE B
1. The following restrictive covenants of record: Item No. 1, Schedule B, is hereby deleted.
10. a. Pipeline easement granted to Sample Pipe Line Company, recorded in Volume 512, Page 33.
SCHEDULE C
We find no judgment lien, federal tax lien or abstract of judgment of record against the
seller."""
    new = add(admin, "DEMO-3", "title", "Commitment.txt", title)
    page = "/api/site/Bell/DEMO-3/documents"
    listed = ok(admin.get(page))["documents"][0]
    check([set(of(d)) for d in (new, listed)] == [{"pipeline_easement"}] * 2
          and [set(of(d, "passed")) for d in (new, listed)] == [{"lien", "restrictions"}] * 2
          and "We find no judgment lien" in of(listed, "passed")["lien"]["excerpt"]
          and "is hereby deleted" in of(listed, "passed")["restrictions"]["excerpt"],
          "a commitment that names a lien and covenants in order to deny them has neither among its findings: both are "
          f"listed beside them, each with its sentence ({sorted(of(listed))}; {sorted(of(listed, 'passed'))})")
    told = {}
    for mode in ("developer", "oilfield"):
        with _mode(mode):
            told[mode] = [ok(admin.get(page))["documents"][0], add(other, "DEMO-3", "title", "Commitment.txt", title)]
    check(all(set(of(d)) == {"pipeline_easement"} and "passed" not in d for d in sum(told.values(), [])),
          "a presentation tells the finding, and nothing of what the paper only names")

    # Papers as an older reader left them, with what it had found. That reader took each mention for a finding, and knew
    # neither "encroachments" nor a waiver in these words.
    waiver = "SURFACE WAIVER. All rights to use the surface of the land are hereby waived."
    encroaches = "ENCROACHMENTS: the barn stands 2.3 feet over the west line."
    left = {"Commitment": (new, ["lien"])} | {name: (add(who, apn, kind, f"{name}.txt", text), had)
                                              for name, who, apn, kind, text, had in (
        ("Survey", admin, "DEMO-3", "survey", encroaches, []),
        ("Known", admin, "DEMO-3", "title", title, ["lien", "pipeline_easement"]),
        ("Same", admin, "DEMO-3", "title", title, ["pipeline_easement"]),
        ("Small", admin, "DEMO-3", "title", waiver, []),
        ("Gone", admin, "DEMO-3", "title", title, ["lien"]),
        ("Blank", admin, "DEMO-3", "title", title, ["lien"]),
        ("Far", admin, "DEMO-5", "title", title, ["lien"]),
        ("Next county", admin, "DEMO-3", "title", title, ["lien"]),
        ("Theirs", other, "DEMO-3", "title", title, ["lien"]))}

    def rows() -> dict[str, tuple]:
        return {name: (r["reader"], sorted(f["key"] for f in json.loads(r["findings_json"]))) for name, r in
                ((name, A.q1("select reader, findings_json from documents where id=?", (d["id"],)))
                 for name, (d, _) in left.items())}
    was = {name: (None, had) for name, (_, had) in left.items()}
    for d, had in left.values():
        A.x("update documents set reader=null, passed_json=null, findings_json=? where id=?",
            (json.dumps([{"key": k, "label": k, "severity": "blocking", "count": 1, "excerpt": ""} for k in had]),
             d["id"]))
    A.x("update documents set county='Milam' where id=?", (left["Next county"][0]["id"],))
    A.x("update documents set text_chars=0 where id=?", (left["Gone"][0]["id"],))
    os.remove(A.q1("select path from documents where id=?", (left["Gone"][0]["id"],))["path"])
    open(A.q1("select path from documents where id=?", (left["Blank"][0]["id"],))["path"], "w").close()

    def heard() -> list[str]:
        return [r["text"] for r in
                A.q("select text from alerts where workspace_id=? and kind='diligence' order by id", (ws,))]

    def logged() -> list[str]:
        return [r["text"] for r in A.q(
            "select text from activity where workspace_id=? and text like 'read again:%' order by id", (ws,))]
    before, n = heard(), A.diligence.READER
    again, pipe = ok(admin.post(f"/api/projects/{pid}/rescore", json={})), (n, ["pipeline_easement"])
    check(again["papers_read_again"] == 5
          and rows() == {**was, "Commitment": pipe, "Survey": (n, ["encroachment"]), "Known": pipe, "Same": pipe,
                         "Small": (n, ["surface_waiver"])},
          "a project that is scored again has the papers of its own tracts read again that an older reader read; one "
          f"whose file is gone, or gives no text any more, stays as it was ({rows()})")
    check(heard() == before + ["Title commitment on Bell DEMO-3, read again: 1 material — a pipeline easement",
                               "Survey on Bell DEMO-3, read again: 1 material — an encroachment shown"]
          and logged() == [f"read again: a {kind} for Bell DEMO-3: {found}" for kind, found in (
              ("title commitment", "1 material"), ("survey", "1 material"), ("title commitment", "1 material"),
              ("title commitment", "1 in the buyer's favour"))]
          and [r["text"] for r in A.q("select e.text from site_events e join sites s on s.id=e.site_id where "
                                      "s.project_id=? and e.text like '%read again%' order by e.id", (pid,))]
          == ["Title commitment read again: 1 material", "Survey read again: 1 material",
              "Title commitment read again: 1 material", "Title commitment read again: 1 in the buyer's favour"],
          "a blocking or material finding that the older reader missed is told to the team; whatever changed stands in "
          f"the log and in the tract's history, and what did not change nowhere ({heard()[len(before):]}; {logged()})")
    opened = []
    with mock.patch.object(A.diligence, "extract_text", lambda path, name, read=A.diligence.extract_text: (
            opened.append(name), read(path, name))[1]):
        passes = [(monitor.rescore_sites()["papers_read_again"], sorted(opened), opened.clear())[:2] for _ in range(2)]
    check(passes == [(3, ["Blank.txt", "Far.txt", "Next county.txt", "Theirs.txt"]), (0, ["Blank.txt"])]
          and [rows()[name] for name in ("Far", "Next county", "Theirs", "Gone")] == [pipe] * 3 + [was["Gone"]]
          and len(logged()) == 6
          and set(of(ok(admin.get("/api/site/Bell/DEMO-5/documents"))["documents"][0], "passed"))
          == {"lien", "restrictions"},
          f"the monitor's next pass reads the rest again, whosever they are, and the one after it none ({passes})")
    copy = ok(admin.get("/api/workspace/export?format=json"))
    check("We find no judgment" not in json.dumps(copy) and len(copy["tables"]["documents"]) == 9,
          "the workspace's export holds none of the sentences")


# ------------------------------------------------ what is filed, and days --
def papers_and_days(A) -> None:
    """Faults that a review found in every mode on 2026-12-26: a paper named with a "₂" was filed and could never be
    opened, one with a long name was filed unread, a line break pasted from Word stopped a whole workbook, a memo
    printed its text's own marks, and from six in the evening in Texas a deadline of today was overdue."""
    import monitor
    import openpyxl
    import texasday
    print("\nwhat is filed comes out again whole, and a day is a day in Texas")
    c = TestClient(A.app, raise_server_exceptions=False)
    me = c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": "a-password"}).json()["user"]["id"]
    tract = "/api/site/Bell/DEMO-1"
    blob = b"SCHEDULE B. 1. A utility easement in Volume 100, Page 200."
    paper = {"content_b64": base64.b64encode(blob).decode()}

    # ------------------------------------------------------- a paper's name --
    rid = c.post(tract + "/requests", json={"kind": "water"}).json()["id"]
    long = "Title commitment for the north half of the sample tract, second revision, "
    long += "with its exceptions " * 4 + "2026.txt"
    for name, plain in (("CO₂ line, Ω 5.txt", "CO2 line_  5.txt"), ("Plan “B”.txt", "Plan _B_.txt"),
                        (long, None), ("道" * 119 + ".txt", "file.txt")):
        kept = A._safe_name(name)
        one = c.post(f"/api/requests/{rid}/files", json={"name": name, **paper})
        two = c.post(tract + "/documents", json={"kind": "title", "name": name, **paper})
        got = [c.get(f"/api/requests/{rid}/files/{one.json().get('id')}"),
               c.get(f"/api/documents/{two.json().get('id')}")]
        heads = [r.headers.get("content-disposition", "") for r in got]
        own = [urllib.parse.unquote((re.findall(r"filename\*=UTF-8''(\S+)", h) or re.findall('filename="(.+)"', h)
                                     or [""])[0]) for h in heads]
        check([r.status_code for r in got] == [200, 200] and all(r.content == blob for r in got)
              and own == [kept, kept] and all(plain is None or f'filename="{plain}"' in h for h in heads)
              and kept.endswith(".txt") and two.json()["method"] == "text" and two.json()["findings"],
              f"a paper named {ascii(name[:24])} is read, and opens again under its name "
              f"({[r.status_code for r in got]}, {two.json().get('method')}, {len(kept)} characters)")
    marked = {"Pen\u0303a deed.txt": "Pe\u00f1a deed.txt", "\u0939\u093f\u0928\u094d\u0926\u0940.pdf": None}
    got = [A._safe_name(name) for name in marked]
    check(got == [own or name for name, own in marked.items()], f"a letter keeps its accent or its vowel sign ({got})")
    new = db.create_workspace(A._dbcon, "CO₂ Land", "co2@example.com", "CO₂", "a-password")
    A.x("update workspaces set slug = 'co₂-land' where id = ?", (new["id"],))
    co2 = signed_in(A, "co2@example.com", "a-password")
    hub = co2.post("/api/projects", json={"name": "CO₂ hub", "criteria_text": "300 acres"}).json()["id"]
    co2.post(f"/api/projects/{hub}/sites", json={"county": "Bell", "apn": "DEMO-1"})
    files = {f: co2.post("/api/export", json={"format": f, "project_id": hub})
             for f in ("csv", "xlsx", "kml", "geojson")}
    files.update({f: co2.get(f"/api/workspace/export?format={f}") for f in ("zip", "json")})
    odd = {f: r.status_code for f, r in files.items()
           if r.status_code != 200 or urllib.parse.quote("₂") not in r.headers["content-disposition"]}
    check(not odd, f"and a project or a workspace is exported under a name in any letters ({odd})")

    # --------------------------------------------- a line break out of Word --
    typed = "waiting\x0bfor\ufffe<the> district & its ]]> board"
    rows = [{"county": "Bell", "apn": "DEMO-1", "lon": -97.45, "lat": 31.05, "stage_reason": typed}]
    sheet, kml = (c.post("/api/export", json={"format": f, "rows": rows}) for f in ("xlsx", "kml"))
    made_up = {"instruments": [{"id": "S1", "no": 1, "type": "Deed", "match": "sure"}], "surveys": [],
               "counts": {"documents": 1, "first_year": None, "last_year": None}}
    listed = A.instruments.runsheet_xlsx("Bell", "DEMO-1", made_up, {"S1": typed})
    cells = [[str(v) for row in openpyxl.load_workbook(io.BytesIO(x)).worksheets[0].iter_rows(values_only=True)
              for v in row] for x in (sheet.content if sheet.status_code == 200 else listed, listed)]
    said = ["".join(e.itertext()) for e in ElementTree.fromstring(kml.content).iter() if e.tag.endswith("description")]
    want = re.sub("[\x0b\ufffe]", " ", typed)
    check(sheet.status_code == 200 and all(want in x for x in cells),
          "a line break or a cut hyphen that is pasted in stops neither the export nor the runsheet as a workbook "
          f"({sheet.status_code})")
    check(len(said) == 1 and "for &lt;the&gt; district &amp; its ]]&gt; board" in said[0],
          f"and a map file says what was typed ({said})")

    # ------------------------------------------------------ a text's own marks --
    def memo(path: str, **d) -> list[str]:
        token = c.post(path, json=d).json()["token"]
        return [c.get(f"/r/{token}{end}").text for end in ("", ".md")]
    page, text = memo("/api/reports/county", county="Bell")
    check(" since 2015</b>" in page and "**" not in page and "_a COUNTY" not in page + text and "- - " not in text
          and "- TCEQ emergency response call-outs: **" in text, "a county's brief prints none of its text's marks")
    lines = c.get(tract).json()["lines"]
    page = memo("/api/reports", county="Bell", apn="DEMO-1")[0]
    check(lines["aquifer_condition"].startswith("Aquifer condition across Bell County")
          and not [k for k, v in lines.items() if "**" in v] and "Aquifer condition across" in page
          and "**" not in page, "nor do a tract's page and its memo print the marks of a source line")

    # -------------------------------------------- a map that does not answer --
    maps, desk = A.landrecords, "/api/records/tract/Bell/DEMO-1"
    spec = importlib.util.spec_from_file_location("maps_anew", maps.__file__)      # (the wall above put out the other)
    anew = importlib.util.module_from_spec(spec); spec.loader.exec_module(anew)   # type: ignore[union-attr, arg-type]
    clock, asked, whys = [1000.0], [], []

    def out_of_reach(request, **_k):
        asked.append(request.full_url); raise TimeoutError("timed out")

    def in_error(request, **_k):
        asked.append(request.full_url); return io.BytesIO(b'{"error": {"message": "Failed to execute query"}}')
    anew.time = mock.Mock(time=lambda: clock[0], sleep=lambda s: None)            # type: ignore[attr-defined]
    for answer, after in ((in_error, 0), (out_of_reach, 0), (out_of_reach, 59), (out_of_reach, 2)):
        clock[0] += after
        with mock.patch("urllib.request.urlopen", answer):
            try:
                anew._gis(1, {"where": str(len(asked))})
            except anew.NoAnswer as e:
                whys.append((len(asked), str(e)))
    late = "RRC map service did not answer: timed out"
    check([n for n, _ in whys] == [5, 10, 10, 15] and "Failed to execute" in whys[0][1]
          and [w for _, w in whys[1:]] == [late] * 3,
          f"a map out of reach is asked again after a minute, and not by every page that wants it ({whys})")
    ring = [[-97.46, 31.04], [-97.44, 31.04], [-97.44, 31.06], [-97.46, 31.06], [-97.46, 31.04]]
    held = {"county": "Bell", "apn": "DEMO-1", "rings": [ring], "lon": -97.45, "lat": 31.05, "acres": 423, "_legal": ""}
    gone = maps.NoAnswer(late); said = "the map of the original surveys did not answer: timed out"
    with (mock.patch.object(maps, "tract", return_value=held), mock.patch.object(maps, "_gis", side_effect=gone),
          mock.patch.object(A.instruments, "for_tract", A.instruments.for_tract_live),  # (consultants() put in its own)
          mock.patch.object(A.instruments, "surveys_cached", side_effect=gone)):
        page, papers, sheet = (c.get(desk + end) for end in ("", "/documents", "/runsheet.csv"))
        with mock.patch.object(A.instruments, "clerk_rows", return_value=[{"id": "1", "type": "Deed", "filed": ""}]):
            matched, loaded = c.get(desk + "/documents"), c.get(desk)
    check(page.status_code == papers.status_code == 200 and page.json()["surveys"] == []
          and page.json()["surveys_error"] == said and page.json()["acres"]
          and sheet.status_code == 200 and "did not answer, so none is named here" in sheet.text,
          f"a tract's page at the records desk opens without the surveys and says so, as its runsheet does "
          f"({page.status_code}, {sheet.status_code})")
    check(matched.status_code == 502 and matched.json()["detail"] == said,
          "and the clerk's instruments, which are matched by them, are not told as none of the tract's "
          f"({matched.status_code}: {matched.text[:120]})")
    its = loaded.json()
    check(loaded.status_code == 200 and its["surveys_error"] == said and its["documents"] is None
          and its["clerk_loaded"], "whose page opens then too, and counts none "
          f"({loaded.status_code}, {its.get('documents')}, {its.get('clerk_loaded')})")

    # ----------------------------------------------------------- days in Texas --
    def at(*t: int) -> int:
        return calendar.timegm((*t, 0, 0, 0))
    wrong = [(t, texasday.day(at(*t)), texasday.midnight(at(*t)) - at(*began)) for t, day, began in (
        ((2026, 12, 27, 0, 48), "2026-12-26", (2026, 12, 26, 6, 0)),
        ((2026, 7, 4, 4, 59), "2026-07-03", (2026, 7, 3, 5, 0)),
        ((2026, 7, 4, 5, 0), "2026-07-04", (2026, 7, 4, 5, 0)),
        ((2026, 3, 9, 4, 59), "2026-03-08", (2026, 3, 8, 6, 0)),
        ((2026, 11, 2, 5, 59), "2026-11-01", (2026, 11, 1, 5, 0)))
        if (texasday.day(at(*t)), texasday.midnight(at(*t))) != (day, at(*began))]
    check(not wrong and len(texasday.day(1.8e12)) >= 10,
          f"a day in Texas begins at its own midnight, summer and winter, and on the days the clocks change ({wrong})")
    # 00:48 UTC, days on, so that no clock but the one that is set can give its date: the evening before, in Texas
    evening = (int(time.time()) // 86400 + 3) * 86400 + 48 * 60
    day, utc = (time.strftime("%Y-%m-%d", time.gmtime(evening - d)) for d in (86400, 0))

    def then(now: int):
        return mock.patch("time.time", return_value=now)

    def made(path: str, **d) -> int:
        return c.post(path, json=d).json()["id"]
    pid = made("/api/projects", name="Evening", criteria_text="300 acres in Bell County")
    c.post(f"/api/projects/{pid}/sites", json={"county": "Bell", "apn": "DEMO-1"})
    feed, two = c.post("/api/calendar").json()["url"], [{"county": "Bell", "apn": f"DEMO-{n}"} for n in (1, 2)]
    with then(evening):
        tid = made(tract + "/tasks", title="Call the district", due_at=day, assigned_to=me)
        made(tract + "/tasks", title="Sent by a program, as its midnight", due_at=at(2031, 3, 14))
        ahead = made_ahead(A, evening)
        c.post("/api/tasks/bulk", json={"ids": [tid], "due_at": day})
        asked = c.post(tract + "/requests", json={"kind": "power"}).json()
        for d in ({"status": "requested"}, {"status": "received", "response": "3 MW."},
                  {"status": "verified", "result": {"mw": 3, "station": "S"}}):
            c.patch(f"/api/requests/{asked['id']}", json=d)
        oid = made(tract + "/offers", kind="loi", price=900000)
        offer = c.get(f"/api/offers/{oid}/letter").text
        c.patch(f"/api/offers/{oid}", json={"status": "sent"})
        c.post(tract + "/documents", json={"kind": "title", "name": "evening.txt", **paper})
        run = c.get(tract + "/underwrite.json?load_mw=100&water_afy=100").json()["underwriting"]
        c.post(tract + "/models", json={"inputs": run["inputs"], "outputs": run})
        monitor.due_tasks()
        memos = {path: memo(path, **d) for path, d in (
            ("/api/reports", {"county": "Bell", "apn": "DEMO-1"}), ("/api/reports/county", {"county": "Bell"}),
            ("/api/reports/search", {"text": "300 acres in Bell County"}), ("/api/reports/compare", {"sites": two}),
            (f"/api/projects/{pid}/report", {}), (f"/api/projects/{pid}/packet", {}))}
        # (and the two that this store cannot ask for: its index holds one county, and no presentation is on)
        one = {"county": "Bell", "facts": A.county_facts("Bell"), "coverage": A.county_coverage("Bell"), "gates": [],
               "ask": None}
        both, site, ws = {"columns": [one, {**one, "county": "Bee"}]}, c.get(tract).json(), {"name": "Sample"}
        memos["counties"] = [write(both, ws) for write in (A.memo_mod.counties_html, A.memo_mod.counties_markdown)]
        memos["facts"] = [write(site, ws) for write in (A.memo_mod.facts_html, A.memo_mod.facts_markdown)]
        last = c.get("/api/reports").json()["reports"][0]["id"]
        c.patch(f"/api/reports/{last}", json={"expires_days": 5})
        # (a kept score's own day, by each of the three that write one: a tract is added, is scored anew, gets a paper)
        kept, scored = f"/api/projects/{made('/api/projects', name='Scored in the evening')}", []
        for path, d in ((kept + "/sites", {"county": "Bell", "apn": "DEMO-3"}), (kept + "/rescore", {}),
                        ("/api/site/Bell/DEMO-3/documents", {"kind": "title", "name": "evening.txt", **paper})):
            c.post(path, json=d); scored += [s["snapshot"].get("as_of") for s in c.get(kept).json()["sites"]]
            A.x("update sites set readiness = 1, snapshot_json = '{}' where apn = 'DEMO-3'")
        read = {path: c.get(path).text for path in (tract, kept, "/api/digest?days=7", "/api/digest.md?days=7",
                "/api/alerts", "/api/knowledge", "/api/tasks",
                *(f"{tract}/{x}" for x in ("acquisition", "requests", "documents", "models", "research")))}
        dates = re.findall(r"DTSTART;VALUE=DATE:(\d+)", c.get(feed).text)
        head = " ".join(A.instruments.runsheet_head("Bell", "DEMO-1", made_up))
        files = [c.get(path).headers["content-disposition"].replace("-", "")
                 for path in ("/api/activity?format=csv", "/api/workspace/export")]
    letters = [x.strip().splitlines()[-1] for x in (asked["body"], offer)]
    check(day in letters[0] and day in letters[1] and f"prepared {day}" in head,
          f"a letter, an offer and a runsheet that are made on a Texan evening bear its date ({letters})")
    lost = [p for p, texts in memos.items() if not all(f"Generated {day}" in x and utc not in x for x in texts)]
    check(not lost, f"and so do the {len(memos)} kinds of memo ({lost})")
    # the log's lines, a tract's history and the alerts of that evening, and what the lists and the digest say
    wrote = [r["text"] for table in ("activity", "site_events", "alerts")
             for r in A.q(f"select text from {table} where at >= ?", (evening,))]
    stray = [x[:90] for x in wrote if utc in x] + [p for p, x in read.items() if utc in x]
    paper_on = [d["uploaded_on"] for d in json.loads(read[tract + "/documents"])["documents"] if "evening" in d["name"]]
    until = time.strftime("%Y-%m-%d", time.gmtime(evening + 4 * 86400))
    says = {"the log": any(f"due {day}" in x for x in wrote), "a paper": paper_on == [day],
            "a link": any(f"until {until}" in x for x in wrote),
            "the files' names": all(day.replace("-", "") in x for x in files),
            "a score": scored == [day] * 3,
            "a model": any(f"— {day}" in m["name"] for m in json.loads(read[tract + "/models"])["models"]),
            "an alert": f"Due {day}: Call the district — Bell DEMO-1" in wrote,
            "what is made ahead": set(ahead.values()) == {day}, "a program's day": "20310314" in dates}
    check(not stray and all(says.values()),
          "nor does anything else that is told or written down then bear the next day's "
          f"({stray}, {says}, {len(wrote)}, {ahead})")
    due = [time.strftime("%Y-%m-%d", time.gmtime(t["due_at"] - 6 * 3600))
           for t in json.loads(read["/api/tasks"])["tasks"] if t["due_at"]]
    check(len(due) > 1 and sorted(dates) == sorted(x.replace("-", "") for x in due)
          and all(x in text for x in due for text in memos[f"/api/projects/{pid}/report"]),
          f"and a calendar and a project's memo have its deadlines on the same days ({dates}, {due})")

    def told(now: int) -> list:
        """What is said of that deadline at a time: overdue or not, by each list, the team's page, a digest, a memo."""
        def mine(rows: list) -> list:
            return [t["overdue"] for t in rows if t["id"] == tid]
        with then(now):
            deal = c.get(tract + "/acquisition").json()
            week = c.get("/api/digest?days=7").json()["tasks"]
            return [*mine(c.get("/api/tasks").json()["tasks"]), *mine(deal["tasks"]),
                    *mine(c.get(f"/api/projects/{pid}").json()["tasks"]),
                    len(mine(c.get("/api/tasks?scope=overdue").json()["tasks"])) == 1, deal["history"]["overdue"] == 1,
                    [p["overdue_tasks"] for p in c.get("/api/team").json()["users"] if p["id"] == me] == [1],
                    "overdue" in memo(f"/api/projects/{pid}/report")[1], week["overdue"] == 1,
                    [(t["day"], t["state"]) for t in week["list"] if "Call" in t["title"]] == [(day, "overdue")]]
    got = [told(evening), told(evening + 7 * 3600)]                            # at about seven, and at about two
    check(got == [[False] * 9, [True] * 9],
          f"a deadline of today is not overdue in the evening, and is once the day has passed ({got})")


def made_ahead(A, now: int) -> dict:
    """The day that each file says of itself which the portal makes at `now` and keeps, and that a source's own file is
    given, which was written then."""
    at = os.path.join(TMP, "made-ahead"); os.makedirs(at, exist_ok=True); store = os.path.join(at, "store.json")
    for name, text in (("store.json", "{}"), ("scope.json", '{"apns": [{"apn": "DEMO-1"}]}')):
        with open(os.path.join(at, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    os.utime(store, (now, now)); desk, archive, dossier = A.instruments, A.docarchive, A.dossier
    package = {"scope": {"title": "Sample", "apns": [], "collections": [], "research_start": ""}, "rows": [],
               "gaps": [], "findings": [], "summary": {"index_entries": 0}}
    with (mock.patch.object(desk, "PROPERTY_FILES", at), mock.patch.object(archive, "DB_DIR", at),
          mock.patch.object(archive, "_records", return_value=at),
          mock.patch.object(dossier, "dossier_dir", return_value=at),
          mock.patch.object(A.landrecords, "wells_around", return_value={"wells": []})):
        with open(desk.write_property_file("Bell", "DEMO-1", {"instruments": []}), encoding="utf-8") as fh:
            own = json.load(fh)["built"]
        archive.build("Bell"); con = archive.connect("Bell")
        built = con.execute("select v from meta where k = 'built'").fetchone()[0]; con.close()
        page = zipfile.ZipFile(io.BytesIO(dossier.package("Bell", package))).read("index.html").decode()
        return {"a property file": own[:10], "the archive": built[:10],
                "a store": A.evidence_mod._store_dates(store)["built"],
                "a research package": re.findall(r"package made (\S+)", page)[0],
                "what the Commission answered": dossier.rrc_context("Bell", "sample")["retrieved"]}


def letters_and_looks(A) -> None:
    """Faults that two reviews found in every mode on 2026-12-27 and 28: letters and offers were drafted at the
    workspace's own target and not at the one on the page, the underwriting never read what a utility had confirmed, two
    years of photographs that one customer compared took the place of the pair that every other saw, and the day of
    somebody's first look at a tract was told to them all."""
    print("\na letter asks for what the page shows, and a look at a tract leaves no trace for the next customer")
    db.create_workspace(A._dbcon, "The Next Customer", "next@example.com", "Next", "a-password")
    c, other = (TestClient(A.app, raise_server_exceptions=False) for _ in range(2))
    for who, email in ((c, A.DEMO_EMAIL), (other, "next@example.com")):
        who.post("/api/login", json={"email": email, "password": "a-password"})
    tract, second = "/api/site/Bell/DEMO-4", "/api/site/Bell/DEMO-5"

    # ----------------------------------------------------- the page's target --
    target, use = "?use=data_center&load_mw=75&water_afy=80&acres_min=100&acres_max=900", {"use": "data_center"}
    asked = c.post(tract + "/requests" + target, json={"kind": "power", **use}).json()
    loi = c.post(tract + "/offers" + target, json={"kind": "loi", "price": 900000, **use}).json()
    c.post(second + "/investigate" + target, json=use)
    more = [r["body"] for r in c.get(second + "/requests" + target).json()["requests"] if r["kind"] == "power"]
    loads = [sorted(set(re.findall(r"[\d,]+ MW", x))) for x in (asked["body"], loi["letter"], *more)]
    check(len(loads) > 2 and all(x == ["75 MW"] for x in loads),
          f"a letter, an offer and what Investigate drafts name the load that the page is screened for ({loads})")

    # ------------------------------------------- what a utility has confirmed --
    money = tract + "/underwrite.json?use=industrial&load_mw=75"
    unsaid, said_so = "no utility or district answer verified yet", "the utility's answer verified on file"

    def sold(r) -> list:
        return [x["exit_value"] for x in r.json()["underwriting"]["cases"].values()]
    before = c.get(money)
    for d in ({"status": "requested"}, {"status": "received", "response": "None before 2033."},
              {"status": "verified", "result": {"mw": 0, "station": "S"}}):
        c.patch(f"/api/requests/{asked['id']}", json=d)
    none = c.get(money)
    c.patch(f"/api/requests/{asked['id']}", json={"response": "75 MW.", "result": {"mw": 75, "station": "S"}})
    after, theirs = c.get(money), other.get(money)
    check(all(unsaid in x.text and said_so not in x.text for x in (before, theirs)) and said_so in after.text
          and unsaid not in after.text and sum(sold(after)) > sum(sold(before)),
          "an underwriting takes a verified answer into account, and only the customer's own")
    check(sold(none) == sold(before) and "does not cover the program" in none.text,
          f"and a verified refusal raises nothing ({sold(none)}, {sold(before)})")

    # ------------------------------------------------------- the shared looks --
    # what looks at the tract left on file, on a day that no other line of a page can hold
    day, rings = "2019-07-23", [[[-97.46, 31.04], [-97.44, 31.04], [-97.44, 31.06], [-97.46, 31.04]]]
    shot = {"date_from": "2012-06-25", "date_to": "2022-06-10", "side_m": 545, "patches": [], "totals": {},
            "fetched": day, "years": ["2012", "2020", "2022"]}
    kept = [(A.outline.paths("Bell", "DEMO-4"), {"rings": rings, "drawn_acres": 423.0, "source": "s", "fetched": day}),
            (A.geometry.paths("Bell", "DEMO-4"), {"complete": True, "gross_acres": 423.0, "constraints": [],
                                                  "net_developable_acres": 400.0, "net_rings": [rings],
                                                  "measured": day, "calculated": day, "outline_fetched": day}),
            (A.pads.paths("Bell", "DEMO-4"), {"version": 1, "built": day, "geometry_measured": day, "pads": [
                {"rank": 1, "piece": 1, "acres": 12.0, "long_ft": 900, "short_ft": 580, "heading_deg": 0.0,
                 "rings": rings}]}),
            (A.aerial.paths("Bell", "DEMO-4"), {"scene": "s", "date": "2022-06-10", "side_m": 545, "radius_m": 113,
                                                "source": "s", "outline": True, "fetched": day}),
            (A.changes.paths("Bell", "DEMO-4"), {**shot, "from": "2012", "to": "2022"}),
            (A.changes.paths("Bell", "DEMO-4", years=("2020", "2022")), {**shot, "from": "2020", "to": "2022"})]
    for at, told in kept:
        png, meta = at if isinstance(at, tuple) else (None, at)
        os.makedirs(os.path.dirname(meta), exist_ok=True)
        with open(meta, "w", encoding="utf-8") as fh:
            json.dump(told, fh)
        if png:
            with open(png, "wb") as fh:
                fh.write((told.get("from") or "aerial").encode())
    pages = {end: other.get(tract + end) for end in ("", *(f"/{x}.json?fetch=0" for x in (
        "outline", "geometry", "aerial", "changes", "pads")), "/changes.json?fetch=0&from_year=2020&to_year=2022")}
    told = {end: r.status_code for end, r in pages.items() if r.status_code != 200 or day in r.text}
    months = [(pages[f"/{x}.json?fetch=0"].json()[x] or {}).get(on)
              for x, on in (("geometry", "measured"), ("geometry", "calculated"), ("pads", "built"))]
    check(not told and months == [day[:7]] * 3,
          f"the day of one customer's look at a tract is not told to the next, only its month ({told}, {months})")
    own, chosen = (r.json() for end, r in pages.items() if end.startswith("/changes"))
    pictures = [other.get(x["url"]).content for x in (own, chosen)] + [other.get(tract + "/changes.png").content]
    check(pictures == [b"2012", b"2020", b"2012"] and pages[""].json()["changes"]["from"] == "2012",
          f"two years that somebody compares do not take the place of the pair that every page shows ({pictures})")
    desk, page = A.instruments, "/api/records/tract/Bell/DEMO-4"; row = desk.sample_rows(*desk.sample_tract())[0]
    paper = {**row, "no": 1, "match": "EXACT", "match_why": "", "class": "conveyance", "chip": "Deeds"}
    papers = {"instruments": [paper],
              "source": "sample", "surveys": [], "sample_available": True, "clerk_loaded": False}
    silent = A.landrecords.NoAnswer("no host is asked in this test")
    with (mock.patch.object(desk, "for_tract", return_value=papers), mock.patch.object(desk, "ocr", return_value=[]),
          mock.patch.object(desk, "surveys_cached", side_effect=silent),
          mock.patch.object(A.landrecords, "_gis", side_effect=silent)):
        c.get(f"{page}/doc/{row['id']}"); first = [other.get(page + end) for end in (f"/doc/{row['id']}", "/analysis")]
    check([r.status_code for r in first] == [200, 200] and first[0].json()["read"] and first[1].json()["reads"]
          and not any("read_at" in r.text for r in first),
          f"nor is the hour at which somebody first opened an instrument ({[r.status_code for r in first]})")


def rules_by_place(A) -> None:
    """A county's lot rules can differ from one part of it to the next, and a groundwater district can ask a larger
    tract of a new lot's well than the county does: who follows a county, reads its brief or opens a tract there is
    told which rule holds where (2026-12-29)."""
    print("\na county's lot rules are told with the part of the county that each holds in")
    import monitor
    hays, burnet = (A.county_rules_standing(x) for x in ("Hays", "Burnet"))
    wells = {r["place"]: r["acres"] for r in hays["lot_rules"] if r["water"] == "individual_well"}
    district = "Central Texas Groundwater Conservation District"
    check(len(wells) == 5 and sorted(wells.values()) == [2.0, 3.0, 5.0, 6.0, 6.0] and all(wells)
          and all(r["place"] for r in hays["lot_rules"]) and not hays["well_minimums"]
          and not any(r["place"] for r in burnet["lot_rules"])
          and [(w["district"], w["acres"]) for w in burnet["well_minimums"]] == [(district, 2.0)],
          f"a county's standing names the part that each rule is written for, and a district's own minimum ({wells})")

    # -------------------------------------------------- who follows a county --
    prints = {x: A.county_rules_fingerprint(x) for x in ("Bell", "Hays", "Burnet")}
    check(json.loads(prints["Bell"]["print"]).keys() == {"s", "l", "n", "v"}
          and "w" in json.loads(prints["Burnet"]["print"])
          and prints["Hays"]["said"][0] == "individual well 2 to 6 acres by where the tract lies",
          f"only a county whose record holds a district's minimum reads as changed by it ({prints['Hays']['said']})")
    c = signed_in(A, A.DEMO_EMAIL, "a-password")
    user = A.q1("select id, workspace_id from users where email=?", (A.DEMO_EMAIL,))
    for x in ("Hays", "Burnet", "Wilson"):
        A.x("insert or replace into county_watch (workspace_id, county, user_id, at) values (?,?,?,?)",
            (user["workspace_id"], x, user["id"], A.now()))
        A.x("insert or replace into county_rules_seen (county, fingerprint, standing, at) values (?,?,?,?)",
            (x, '{"s": "own", "l": [], "n": 0, "v": 0}', "own", A.now()))
    monitor.county_rules_watch()
    told = {a["data"]["county"]: a["text"] for a in ok(c.get("/api/alerts?kind=rules&limit=50"))["alerts"]}
    A.x("delete from county_watch where county in ('Hays', 'Burnet', 'Wilson')")
    check("individual well 2 to 6 acres by where the tract lies" in told["Hays"] and " 3.0 acres" not in told["Hays"]
          and f"; a new lot's well 2 acres by the {district}" in told["Burnet"],
          f"a follower is told the range where the figure hangs on the place, and the district's ({told})")
    check(told["Wilson"].startswith("Wilson County's rules were read, and set no lot size above the State's minimum: "
                                    "individual well 1.0 acres"),
          f"a county whose own order turns out to set no lot size is told as read, not as read no longer "
          f"({told['Wilson']})")

    # ------------------------------------------------------ a tract's own page --
    gates, here = A._gates("Hays"), ["lot_size_rules[1]", "lot_size_rules[2]"]
    at, all_of_it = (A._rules_at(gates, "Hays", x) for x in (here, None))
    lots = [[g for g in x if g["path"].startswith("lot_size_rules")] for x in (at, all_of_it, gates)]
    check(sorted({g["path"].split(".")[0] for g in lots[0]}) == here
          and all(g.get("place") for x in lots[:2] for g in x)
          and len(lots[1]) == len(lots[2]) and len(gates) - len(at) == len(lots[2]) - len(lots[0])
          and not any(g.get("place") for g in A._rules_at(A._gates("Bell"), "Bell", None)),
          f"a tract's page leaves out the lot rules of another part of its county, and names the part of those it "
          f"lists ({len(lots[0])} of {len(lots[2])})")
    # Bell with its rules in force, whatever the day: a county whose rules lapsed has no rows to list
    with mock.patch.object(sys.modules["score_to_db"], "county_for", lambda spec, name: (A._county_rules(name), False)):
        page = ok(c.get("/api/site/Bell/DEMO-1"))
    rows = page["strategy_scores"]["develop_and_sell_lots"]["lots"]
    bell = [f"lot_size_rules[{i}]" for i in range(len(A._county_rules("Bell")["lot_size_rules"]))]
    listed = {g["path"].split(".")[0] for g in page["gates"]["load_bearing"] if g["path"].startswith("lot_size")}
    check(rows["rows_here"] == bell and listed <= set(bell) and not (rows["floor_place"] or rows["small_plat"]),
          f"and where the rules hold in the whole county every one of them is listed ({sorted(listed)})")

    # ---------------------------------------------- who approves beside the county --
    # beside Lake Travis LCRA permits the watershed work and the septic systems, and over the Edwards Aquifer TCEQ
    # approves a plan first (2026-12-30; platform/etl/lcra.py and edwardsplan.py)
    row = {**A.index_row("Bell", "DEMO-1"), "parcel.county": "Travis", "location.lat": 30.45, "location.lon": -98.02,
           "parcel.gross_acres": 80.0, "parcel.acquisition_acres": 80.0, "parcel.in_city": "NONE",
           "parcel.etj_of": "NONE", "parcel.sewer_ccn": "NONE", "parcel.edwards_zone": "Edwards Aquifer Recharge Zone"}
    with mock.patch.object(A, "index_row", lambda county, apn: dict(row)):
        at, bell = A.site_payload("Travis", "T-1", A.target_from({}, {"use": "residential"})), page
    two = ["LCRA's watershed permit", "Edwards Aquifer plan"]
    steps = {s["key"]: s for s in at["timeline"]["steps"]}
    lots = at["strategy_scores"]["develop_and_sell_lots"]
    check([x["item"] for x in at["approvals"]] == two and at["overview"]["septic_permits"] == "LCRA"
          and at["sections"]["development"]["lines"]["highland_lakes"].startswith("Highland Lakes: the land drains")
          and {"lcra", "edwards"} <= set(steps) and steps["ossf"]["authority"].startswith("LCRA")
          and [sum(x.startswith(w) for x in lots["next_steps"]) for w in ("Meet with LCRA", "Plan for TCEQ's")]
          == [1, 1] and [x["item"] for x in A.present.checklist(at) if x["item"] in two] == two
          and not bell["approvals"] and bell["overview"]["septic_permits"] is None
          and not {"lcra", "edwards"} & {s["key"] for s in bell["timeline"]["steps"]},
          "a tract's page names LCRA and TCEQ where each must approve, in its line, its timeline, its checklist and "
          "its next steps, and nowhere else")

    # -------------------------------------------------------- the county brief --
    brief = {"facts": A.county_facts("Bell"), "coverage": {}, "gates": [], "ask": None}
    papers = [unescape(write({**brief, "rules": x}, {"name": "W"})) for x in (hays, burnet)
              for write in (A.memo_mod.county_html, A.memo_mod.county_markdown)]
    area = "outside the Edwards Aquifer's recharge and contributing zones and in the Priority Groundwater Management"
    asks = "groundwater district asks 2 acres for a well into the Trinity Aquifer on a lot platted since"
    check(all(area in x and "over the Edwards Aquifer's recharge zone" in x for x in papers[:2])
          and [asks in x for x in papers] == [False, False, True, True],
          "the county brief, as a page and as text, says where each rule holds and what the district asks")


def at_the_line(A) -> None:
    """Two rows of a tract measure from its own line (platform/etl/propertyline.py): the outline on file is that line
    where its number or its acres tie it to the account, else a circle of the acres stands for the tract; and the
    outline's own answer reads both rows again, for a page drawn before the outline came (2026-12-30)."""
    print("\na tract's rows at the property line are measured on its own outline, never on a neighbour's")
    c = signed_in(A, A.DEMO_EMAIL, "a-password")
    page, at = "/api/site/Bell/DEMO-5", A.outline.paths("Bell", "DEMO-5")
    rings = [[[-97.46, 31.04], [-97.46, 31.06], [-97.44, 31.06], [-97.44, 31.04], [-97.46, 31.04]]]
    row, acres = A.index_row("Bell", "DEMO-5"), A.outline.drawn_acres(rings)

    def look(roll, **o) -> tuple[list, dict | None]:
        """How each of the two rows of the page was measured, and the rows of the outline's own answer."""
        if o:
            os.makedirs(os.path.dirname(at), exist_ok=True)
            with open(at, "w", encoding="utf-8") as fh:
                json.dump({"rings": rings, "source": "s", **o}, fh)
        with mock.patch.object(A, "index_row", lambda county, apn: {**row, "parcel.gross_acres": roll}):
            told = ok(c.get(page))["sections"]["development"]["lines"]
            again = ok(c.get(page + "/outline.json?fetch=0"))
        rows = {k: told[k] for k in ("property_line", "property_line_wells")}
        how = [next((w for w in ("so a circle of its 423 acres", "the tract's own outline on the 2025 roll",
                                 "the tract's own outline;") if w in t), t[:80]) for t in rows.values()]
        return how, again.get("lines") == rows if again.get("lines") else again.get("lines")
    circle, own = ["so a circle of its 423 acres"] * 2, ["the tract's own outline on the 2025 roll"] * 2
    try:
        got = [look(423.0), look(423.0, prop_id="77", matched=False, tax_year="2025"),
               look(423.0, prop_id="5", matched=True, tax_year="2025"),
               look(acres, prop_id="77", matched=False, tax_year="2025"), look(acres, prop_id="77", matched=False)]
    finally:
        if os.path.exists(at):
            os.remove(at)
    check(got == [(circle, None), (circle, {}), (own, True), (own, True), (["the tract's own outline;"] * 2, True)],
          f"none on file and a neighbour's leave the circle; the account's number or its acres make the outline the "
          f"tract's, whether or not it has been measured, and its own answer reads the rows as the page does ({got})")


def kept_outline(A) -> None:
    """A large tract's outline stands in its row of the index (platform/bulk/build_index.py): the first look at its page
    measures from it, the outline's own answer needs no service, and every piece of it is drawn with its holes. The row
    is the server's own: of all that the portal tells of a tract, the answers that draw it alone hold a corner of it
    (2026-12-30)."""
    print("\na large tract's outline in the index is measured on the first look, and handed out to be drawn alone")
    c = signed_in(A, A.DEMO_EMAIL, "a-password")
    page, at = "/api/site/Bell/DEMO-5", A.outline.paths("Bell", "DEMO-5")

    def ring(west, south, east, north):
        return [[west, south], [west, north], [east, north], [east, south], [west, south]]
    land, hole = ring(-97.461234, 31.041234, -97.441234, 31.061234), ring(-97.455, 31.045, -97.452, 31.048)
    far = ring(-97.46, 31.2, -97.45, 31.21)
    rings = [land, hole, far]
    row = {**A.index_row("Bell", "DEMO-5"), "rings": rings, "parcel.gross_acres": A.outline.drawn_acres(rings)}
    made = {"type": "MultiPolygon", "coordinates": [[land, hole], [far]]}
    measured = {"complete": True, "net_rings": [], "excluded_rings": []}

    def silent(*_a, **_k):
        raise socket.gaierror("no host is looked up in this check")

    def forget() -> None:
        """What an earlier check, or this one, left of the tract for whoever asks next."""
        if os.path.exists(at):
            os.remove(at)
        for held in (A.landrecords._TRACT, A._RECORDS_ZONES):
            for k in [k for k in held if "DEMO-5" in k]:
                del held[k]
    paths = sorted({r.path for r in A.app.routes if "GET" in (getattr(r, "methods", None) or ())
                    and re.fullmatch(r"/api/(site|records/tract)/\{county\}/\{apn\}(/[\w.]+)?", r.path)})
    forget()
    try:
        with mock.patch.object(A, "index_row", lambda county, apn: dict(row)), \
                mock.patch.object(socket, "getaddrinfo", silent), \
                mock.patch.object(A.waterdesk, "water_wells", lambda *_a: {"wells": [], "summary": None}), \
                mock.patch.object(A.landrecords, "_gis", lambda *_a, **_k: {"count": 0, "features": []}):
            first = ok(c.get(page))["sections"]["development"]["lines"]
            none = ok(c.get(page + "/outline.json?fetch=0"))["outline"]
            its = ok(c.get(page + "/outline.json"))
            with mock.patch.object(A.geometry, "cached", lambda county, apn: measured), \
                    mock.patch.object(A.pads, "build", lambda county, apn, g=None: {"pads": []}), \
                    mock.patch.object(A.pads, "summary", lambda p: {}), \
                    mock.patch.object(A.pads, "facts", lambda p: []):
                pads = ok(c.get(page + "/pads.json"))
            answers = {p: c.get(p.format(county="Bell", apn="DEMO-5") + "?fetch=0") for p in paths}
    finally:
        forget()
    rows = [first[k] for k in ("property_line", "property_line_wells")]
    check(all("Measured from the tract's own outline;" in t for t in rows) and none is None
          and its["outline"]["geometry"] == made and its["source"].startswith("the county file")
          and [its["lines"][k] for k in ("property_line", "property_line_wells")] == rows and pads["outline"] == made,
          f"it is measured before anything is fetched, stands in for a service that does not answer, and both maps "
          f"draw its two pieces and the hole ({[t[:60] for t in rows]}; {its['outline']['geometry']['type']}, "
          f"{pads['outline']['type']})")
    telling = sorted(p.rsplit("/", 1)[-1] for p, r in answers.items() if "31.041234" in r.text or '"rings"' in r.text)
    mute = sorted(p.rsplit("/", 1)[-1] for p, r in answers.items() if r.status_code != 200)
    check(len(answers) >= 25 and mute == ["aerial.png", "changes.png"]
          and telling == ["outline.json", "water", "wells"],
          f"of the portal's {len(answers)} answers on a tract the outline's own and the records desk's two maps alone "
          f"hold a corner of it ({telling}; without an answer: {mute})")
    # a place typed in the search box: at the tract's corner, a mile from its centroid and 110 m from a small
    # neighbour's, which was the first answer until the index held outlines
    held, asked = [], {"holding": A.locate.holding, "nearest": A.locate.nearest}

    def watched(name):
        def call(*a, **k):
            held.append(A._index_lock.locked())
            return asked[name](*a, **k)
        return call
    with tempfile.TemporaryDirectory() as index:
        table = pq.read_table(os.path.join(os.environ["ACRE_INDEX"], "Bell.parquet"))
        rows = table.to_pylist()[:3]
        rows[0].update(apn="LARGE", rings=json.dumps(rings), **{"parcel.gross_acres": 900.0})
        rows[1].update({"apn": "NEXT", "parcel.gross_acres": 2.0, "location.lat": 31.0615, "location.lon": -97.4605})
        rows[2].update({"apn": "OTHER", "parcel.gross_acres": 3.0, "location.lat": 31.0665, "location.lon": -97.4605})
        pq.write_table(pyarrow.Table.from_pylist(rows, schema=table.schema), os.path.join(index, "Bell.parquet"))
        with mock.patch.object(A, "INDEX", index), mock.patch.object(A, "_index_con", A.cr.connect(index)), \
                mock.patch.object(A.locate, "holding", watched("holding")), \
                mock.patch.object(A.locate, "nearest", watched("nearest")):
            got = {k: c.get(f"/api/locate?q={at}") for k, at in {
                "corner": "31.0605,-97.4605", "centroid": "31.05,-97.45", "hole": "31.0465,-97.4535"}.items()}
    said = {k: [(p["apn"], p.get("on_it")) for p in ok(r)["parcels"]] for k, r in got.items()}
    check(said == {"corner": [("LARGE", True), ("NEXT", None), ("OTHER", None)], "centroid": [("LARGE", True)],
                   "hole": [("LARGE", None)]}
          and [ok(r)["note"] for r in got.values()] == [A.locate.note(on) for on in ([{}], [{}], [])]
          and held == [True] * 6 and not any("31.041234" in r.text for r in got.values()),
          f"a place typed in the search box leads to the tract that it lies on, before a small neighbour whose "
          f"centroid is nearer, it is named once, and no corner of it is handed out ({said}; read while no other "
          f"reader is: {held})")


def property_report(A) -> None:
    """The property report (propertyreport.py): a tract in plain words, of the public record alone. The workspace makes
    it, its project's outside consultants read the same text, and nothing that is on file with the workspace is in it
    (2026-12-30)."""
    import present
    from smoke_present import _mode
    print("\nthe property report: of the public record alone, the same for whoever may read it")
    ws = db.create_workspace(A._dbcon, "Customer R", "r@example.com", "R Admin", "r-password-1")
    admin, stranger = signed_in(A, "r@example.com", "r-password-1"), TestClient(A.app)
    want, tract = {"county": "bell", "apn": "DEMO-3"}, "/api/site/Bell/DEMO-3"
    pid, other = (ok(admin.post("/api/projects", json={"name": n, "criteria_text": "300 acres in Bell County"}))["id"]
                  for n in ("zqproject", "Another"))
    ok(admin.post(f"/api/projects/{pid}/sites", json={"county": "Bell", "apn": "DEMO-3"}))
    site = A.q1("select id from sites where project_id=?", (pid,))["id"]
    people = {}
    for who, role, on in (("analyst", "analyst", None), ("reads", "viewer", None), ("invited", "external", pid),
                          ("elsewhere", "external", other)):
        new = ok(admin.post("/api/team", json={"email": f"{who}.r@example.com", "role": role, "project_id": on}))
        people[who] = signed_in(A, f"{who}.r@example.com", new["temporary_password"])
        ok(people[who].post("/api/password", json={"password": f"{who}-password-1"}))
    # what is on file with the workspace: a price, a note, a stage with its reason, a letter and its verified answer
    ok(admin.post(tract + "/market", json={"kind": "asking", "price": 6_543_210, "date": "2026-10-01",
                                           "source": "zqsheet"}))
    ok(admin.patch(f"/api/sites/{site}", json={"note": "zqnote"}))
    ok(admin.patch(f"/api/sites/{site}", json={"stage": "contacted", "reason": "zqreason"}))
    rid = ok(admin.post(tract + "/requests", json={"kind": "power", "authority": "zqauthority", "question": "zq?",
                                                   "body": "zqletter"}))["id"]
    for d in ({"status": "requested"}, {"status": "received", "response": "zqresponse", "responded_by": "zqperson"},
              {"status": "verified", "result": {"mw": 3217, "station": "zqstation"}}):
        ok(admin.patch(f"/api/requests/{rid}", json=d))

    demo = A.q1("select id, workspace_id from users where email=?", (A.DEMO_EMAIL,))
    foreign = A.x("insert into sites (workspace_id, county, apn, stage, added_by, added, updated) "
                  "values (?,'Bell','DEMO-3','identified',?,?,?)", (demo["workspace_id"], demo["id"], A.now(), A.now()))

    def files() -> list[str]:
        return sorted(os.listdir(A.REPORTS_DIR)) if os.path.isdir(A.REPORTS_DIR) else []
    before = files()
    refused = {what: c.post("/api/reports/property", json=d).status_code for what, c, d in (
        ("a stranger", stranger, want), ("a viewer", people["reads"], want), ("a consultant", people["invited"], want),
        ("no account", admin, {"county": "Bell"}), ("an unknown account", admin, {"county": "Bell", "apn": "NONE"}),
        ("another's site", admin, {**want, "site_id": foreign}),
        ("an unknown access", admin, {**want, "access": "public", "short": True}))}
    check(refused == {"a stranger": 401, "a viewer": 403, "a consultant": 403, "no account": 400,
                      "an unknown account": 404, "another's site": 404, "an unknown access": 400}
          and files() == before and not A.q("select id from reports where workspace_id=?", (ws["id"],)),
          f"the workspace's admins and analysts make it, of an account that the index holds, and what is refused "
          f"leaves nothing behind ({refused})")
    made = ok(people["analyst"].post("/api/reports/property", json={**want, "site_id": site, "access": "workspace"}))
    row = A.q1("select * from reports where id=?", (made["id"],))
    page, mark = (admin.get(made["url"] + form) for form in ("", ".md"))
    text = page.text + mark.text
    heads = ["The short version", "Who to call, in this order", "The tract", "Ground you can build on",
             "The parcels around it, by size in acres", "What this report can't tell you",
             "The full record, line by line"]
    check(made["title"] == row["title"] == "Bell County DEMO-3 — property report" and row["kind"] == "property"
          and [x["title"] for x in ok(admin.get("/api/reports"))["reports"]] == [made["title"]]
          and all(h in page.text.replace("&#x27;", "'") and h in mark.text for h in heads)
          and "Bell County, Texas" in page.text and "<script" not in page.text
          and any("property report generated" in e["text"] for e in A.q(
              "select text from site_events where site_id=?", (site,))),
          f"it stands in the list as what it is, as a page and as Markdown ({len(page.text):,} and {len(mark.text):,} "
          f"letters), and in the site's own history")
    told = sorted(set(re.findall(r"\bzq\w*|6,?543,?210|3,?217|contacted", text)))
    check(not told, f"  and of the price, the note, the stage and the answered letter on file it says nothing ({told})")
    copy = row["guest_token"]
    reads = {who: [c.get(f"/r/{t}{form}") for t in (row["token"], copy) for form in ("", ".md")]
             for who, c in {**people, "stranger": stranger}.items()}
    check(all([r.status_code for r in reads[who]] == [200] * 4 and [r.text for r in reads[who]]
              == [page.text, mark.text] * 2 for who in ("analyst", "reads", "invited"))
          and {who: {r.status_code for r in reads[who]} for who in ("elsewhere", "stranger")}
          == {"elsewhere": {404}, "stranger": {401}}
          and copy in people["invited"].get("/api/reports").text
          and row["token"] not in people["invited"].get("/api/reports").text,
          "  the project's consultants read the same words by either link, those of another project and strangers none "
          f"({ {who: [r.status_code for r in v] for who, v in reads.items()} })")
    printed = []

    def prints(cmd, **_k):
        printed.append(cmd[-1])
        with open(cmd[-2].split("=", 1)[1], "wb") as fh:
            fh.write(b"%PDF-1.4 made up")
    with mock.patch.object(A, "CHROME", "x"), mock.patch.object(A.subprocess, "run", prints):
        pdf = admin.get(made["url"] + ".pdf")
    os.remove(row["path"][:-5] + ".md")                    # (its Markdown gone, no other memo stands in for it)
    check(pdf.status_code == 200 and "property-report-Bell-DEMO-3.pdf" in pdf.headers["content-disposition"]
          and printed == ["file://" + row["path"]] and admin.get(made["url"] + ".md").status_code == 404,
          f"  it prints to a PDF under its own name, and a report without its Markdown is not written anew as another "
          f"memo ({pdf.headers['content-disposition']})")
    nowhere = {k: v for k, v in A.index_row("Bell", "DEMO-3").items() if not k.startswith(("location.", "geometry."))}
    had = files()
    with mock.patch.object(A, "index_row", lambda *_a: dict(nowhere)):
        lost = admin.post("/api/reports/property", json=want)
    check(lost.status_code == 400 and "no position is on file" in lost.json()["detail"] and files() == had,
          f"  and of a tract that lies nowhere it says so, and writes nothing ({lost.text[:160]})")
    with _mode("oilfield"):
        shut = admin.post("/api/reports/property", json=want)
        listed = {"oilfield": ok(admin.get("/api/reports"))["reports"]}
    with _mode("developer"):
        fact = ok(admin.post("/api/reports/property", json={**want, "short": True}))
        listed["developer"] = ok(admin.get("/api/reports"))["reports"]
    check(shut.status_code == 409 and present.NOT_PART in shut.json()["detail"] and listed["oilfield"] == []
          and fact["title"] == "Bell County DEMO-3 — property fact report"
          and "The full record, line by line" not in admin.get(fact["url"] + ".md").text
          and [x["title"] for x in listed["developer"]] == [fact["title"]],
          f"the oilfield presentation has none; the developer one makes a property fact report, here the short one "
          f"without the full record, and lists that alone "
          f"({shut.json()['detail']})")
    ok(admin.delete(f"/api/reports/{made['id']}"))
    check(not [f for f in files() if f.startswith((row["token"], copy))]
          and admin.get(made["url"]).status_code == 404, "deleted, it is gone with its copy")
    A.x("delete from sites where id=?", (foreign,))


def main() -> None:
    numbers()
    make_index()


    import app as A

    A.bootstrap()
    # nothing is sent to a webhook from here, and none is tried again half a minute later, when rows are being compared
    A.hooks._post = lambda url, body, headers: (200, None)                      # type: ignore[assignment]
    c = TestClient(A.app)
    r = c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": "a-password"})
    if r.status_code != 200:
        print(f"  [FAIL] customer A could not sign in ({r.status_code})")
        sys.exit(1)
    a_ws = r.json()["user"]["workspace_id"]
    a_uid = r.json()["user"]["id"]

    # ---------------------------------------------------------- customer B --
    # A whole second business, with a row in every workspace-scoped table, so
    # every id-taking route has something of B's to be pointed at.
    print("customer B is built with a row in every workspace-scoped table")
    b = db.create_workspace(A._dbcon, "Customer B Holdings", "b@example.com", "B Admin", "b-password-1")
    bws, buid = b["id"], b["admin"]["id"]
    n = A.now()
    B: dict = {"users": buid}
    B["projects"] = A.x("insert into projects (workspace_id, name, description, criteria_text, use, created_by, created, updated) values (?,?,?,?,?,?,?,?)",
                        (bws, "Project Cardinal — confidential", "B's secret 900 MW assemblage", "900 MW near Abilene", "data_center", buid, n, n))
    B["sites"] = A.x("insert into sites (workspace_id, project_id, county, apn, stage, added_by, added, updated) values (?,?,?,?,?,?,?,?)",
                     (bws, B["projects"], "Bell", "DEMO-1", "loi", buid, n, n))
    B["saved_searches"] = A.x("insert into saved_searches (workspace_id, project_id, name, text, created_by, created) values (?,?,?,?,?,?)",
                              (bws, B["projects"], "B's confidential screen", "300 acres in Bell", buid, n))
    B["reports"] = A.x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, kind) values (?,?,?,?,?,?,?,?,?,?)",
                       (bws, B["sites"], "Bell", "DEMO-1", "b-secret-token", buid, n, os.path.join(TMP, "b.html"), "B's memo — confidential", "site"))
    B["requests"] = A.x("insert into requests (workspace_id, site_id, county, apn, kind, question, authority, status, body, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (bws, B["sites"], "Bell", "DEMO-1", "power", "B's confidential question to Oncor", "Oncor", "draft", "B's confidential capacity request", buid, n, n))
    B["request_files"] = A.x("insert into request_files (request_id, name, path, size, uploaded, user_id) values (?,?,?,?,?,?)",
                             (B["requests"], "b-secret.pdf", os.path.join(TMP, "b-secret.pdf"), 4, n, buid))
    B["research"] = A.x("insert into research (workspace_id, site_id, county, apn, key, question, status, authority, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?,?)",
                        (bws, B["sites"], "Bell", "DEMO-1", "power.capacity", "B's confidential question", "unknown", "Oncor", buid, n, n))
    B["contacts"] = A.x("insert into contacts (workspace_id, site_id, county, apn, role, name, created_by, created, updated) values (?,?,?,?,?,?,?,?,?)",
                        (bws, B["sites"], "Bell", "DEMO-1", "broker", "B's confidential broker", buid, n, n))
    B["offers"] = A.x("insert into offers (workspace_id, site_id, county, apn, kind, direction, status, price, acres, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (bws, B["sites"], "Bell", "DEMO-1", "loi", "out", "draft", 9_900_000.0, 900.0, buid, n, n))
    B["comms"] = A.x("insert into comms (workspace_id, site_id, county, apn, kind, direction, at, summary, created_by, created) values (?,?,?,?,?,?,?,?,?,?)",
                     (bws, B["sites"], "Bell", "DEMO-1", "call", "out", n, "B's confidential call note", buid, n))
    B["tasks"] = A.x("insert into tasks (workspace_id, site_id, county, apn, kind, title, created_by, created) values (?,?,?,?,?,?,?,?)",
                     (bws, B["sites"], "Bell", "DEMO-1", "custom", "B's confidential task", buid, n))
    B["documents"] = A.x("insert into documents (workspace_id, site_id, county, apn, kind, name, path, size, uploaded_by, uploaded) values (?,?,?,?,?,?,?,?,?,?)",
                         (bws, B["sites"], "Bell", "DEMO-1", "title", "b-title.pdf", os.path.join(TMP, "b-title.pdf"), 4, buid, n))
    B["market_facts"] = A.x("insert into market_facts (workspace_id, site_id, county, apn, kind, price, source, created_by, created) values (?,?,?,?,?,?,?,?,?)",
                            (bws, B["sites"], "Bell", "DEMO-1", "asking", 9_900_000.0, "B's confidential broker sheet", buid, n))
    B["webhooks"] = A.x("insert into webhooks (workspace_id, url, secret, active, created_by, created) values (?,?,?,?,?,?)",
                        (bws, "https://b-secret.example.com/hook", "b-secret", 1, buid, n))
    B["api_keys"] = A.x("insert into api_keys (workspace_id, name, key_hash, prefix, created, revoked) values (?,?,?,?,?,?)",
                        (bws, "B's confidential key", "deadbeef", "acre_bsec", n, 0))
    A.x("insert into sessions (token, user_id, created, expires) values (?,?,?,?)",
        (db.session_key("b-session-token"), buid, n, n + 86400))
    B["sessions"] = buid          # /api/sessions/{sid} indexes a person's own sessions by rowid
    check(all(B.values()), f"B has a row in {len(B)} tables, ids {min(B.values())}-{max(B.values())}")
    check(bws != a_ws, f"and B is a different workspace ({bws}) from A ({a_ws})")

    # Anything of B's that must never appear in a response to A.
    SECRETS = ("Cardinal", "confidential", "b-secret", "9900000", "b@example.com", "Oncor")

    # ------------------------------------------------ enumerate every route --
    print("\nevery route with an id-shaped path parameter, called as A against B's row")
    routes, unfilled, tested, leaks = [], [], 0, []
    for route in A.app.routes:
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", set()) or set()
        if not path or any(path.startswith(p) for p in PUBLIC):
            continue
        params = re.findall(r"\{(\w+)\}", path)
        idparams = [p for p in params if IDPARAM.match(p)]
        if not idparams:
            continue
        routes.append(path)
        url, ok = path, True
        for p in params:
            if IDPARAM.match(p):
                seg = re.search(rf"([\w.]+)/\{{{p}\}}", path)
                table = SEGMENT_TABLE.get(seg.group(1) if seg else "", "")
                val = B.get(table)
                if val is None:
                    ok = False
                    unfilled.append(f"{sorted(methods)} {path} (segment {seg.group(1) if seg else '?'} → no B row)")
                    break
                url = url.replace("{" + p + "}", str(val))
            else:                                   # county/apn and friends: real values from the index
                url = url.replace("{" + p + "}", {"county": "Bell", "apn": "DEMO-1"}.get(p, "x"))
        if not ok:
            continue
        for m in sorted(methods & {"GET", "POST", "PATCH", "PUT", "DELETE"}):
            resp = c.request(m, url, json={} if m in ("POST", "PATCH", "PUT") else None)
            tested += 1
            if 200 <= resp.status_code < 300:
                leaks.append(f"{m} {url} → {resp.status_code}  {resp.text[:160]}")
            else:
                body = resp.text
                hit = [s for s in SECRETS if s.lower() in body.lower()]
                if hit:
                    leaks.append(f"{m} {url} → {resp.status_code} but the refusal leaked {hit}")

    check(tested >= 25, f"{tested} route/method pairs exercised across {len(routes)} id-taking routes")
    check(not leaks, "no route answered A with B's object" + ("" if not leaks else ":\n       " + "\n       ".join(leaks)))
    # An un-exercised route is a hole in the audit, so it is named rather than skipped.
    check(not unfilled, "every id-taking route had a B row to point at" + ("" if not unfilled else ":\n       " + "\n       ".join(unfilled)))

    # ------------------------------------------------- body-supplied ids --
    # The other half: an id that arrives as DATA rather than in the path.
    print("\nids that arrive in the body rather than the path")
    for label, path, payload in [
        ("/api/search project_id", "/api/search", {"text": "300 acres in Bell County", "project_id": B["projects"]}),
        ("/api/reports project_id", "/api/reports", {"county": "Bell", "apn": "DEMO-1", "project_id": B["projects"]}),
        ("/api/reports site_id", "/api/reports", {"county": "Bell", "apn": "DEMO-1", "site_id": B["sites"]}),
        ("/api/searches project_id", "/api/searches", {"text": "300 acres", "name": "A's", "project_id": B["projects"]}),
        ("/api/export project_id", "/api/export", {"format": "csv", "project_id": B["projects"]}),
        ("/api/team project_id", "/api/team", {"email": "x@example.com", "role": "external", "project_id": B["projects"]}),
    ]:
        resp = c.post(path, json=payload)
        leaked = [s for s in SECRETS if s.lower() in resp.text.lower()]
        check(not (200 <= resp.status_code < 300) and not leaked,
              f"{label} is refused ({resp.status_code}) and leaks nothing" + (f" — LEAKED {leaked}" if leaked else ""))

    check(not A.q1("select id from reports where site_id=? and workspace_id<>?", (B["sites"], bws)),
          "no report row was written against B's site by any attempt")
    check(not A.q1("select id from site_events where site_id=?", (B["sites"],)),
          "and no event was written onto B's site either")

    # ------------------------------------------------------- A still works --
    # A tenancy fix that breaks the product is not a fix. Every refusal above
    # must coexist with A's own ids working exactly as before.
    print("\nand customer A's own objects still work")
    ap = c.post("/api/projects", json={"name": "A's project", "use": "data_center"})
    check(ap.status_code == 200, f"A creates a project ({ap.status_code})")
    apid = ap.json()["id"]
    check(c.get(f"/api/projects/{apid}").status_code == 200, "A reads A's own project")
    check(c.post("/api/search", json={"text": "300 acres in Bell County", "project_id": apid}).status_code == 200,
          "A's own project_id still scopes A's own search")
    check(c.post("/api/searches", json={"text": "300 acres in Bell", "name": "A's search", "project_id": apid}).status_code == 200,
          "A can still save a search against A's own project")
    a_number_that_is_gone(A, c, a_ws, apid)
    a_sentence_read_anew(A, c, a_ws, apid)

    # ------------------------------------------------------ B reads B's own --
    d = TestClient(A.app)
    rb = d.post("/api/login", json={"email": "b@example.com", "password": "b-password-1"})
    check(rb.status_code == 200, f"B signs in ({rb.status_code})")
    check(d.get(f"/api/projects/{B['projects']}").status_code == 200, "B reads B's own project")
    check(d.get(f"/api/projects/{apid}").status_code == 404, "and B cannot read A's, symmetrically")

    # ------------------------------------------- share links, by access mode --
    # A memo's share link opens for anyone holding it ('link', the behaviour every
    # earlier link keeps) or for its workspace's signed-in members ('workspace');
    # either can lapse. The server decides, on the HTML, the markdown and the PDF.
    print("\nthe delivered archive: county records are shared, people's checks of them are not")
    if os.path.exists(os.path.join(os.path.dirname(os.path.dirname(HERE)), "data", "records", "martin", "manifest", "files.jsonl")):
        A.x("insert into archive_reviews (workspace_id, county, doc_id, target, value_as_read, verdict, corrected, note, by_user, by_email, at) "
            "values (?,?,?,?,?,?,?,?,?,?,?)", (bws, "Martin", "S1:d0001", "field:0", "x", "wrong", "b-secret correction", "confidential", buid, "b@example.com", n))
        r = c.get("/api/archive/Martin/doc/S1:d0001/reviews")
        check(r.status_code == 200 and not r.json()["reviews"] and not any(sx in r.text for sx in SECRETS), "A does not see B's check of an archive value")
        r = c.get("/api/archive/Martin/reviews.jsonl")
        check(r.status_code == 200 and not any(sx in r.text for sx in SECRETS), "and B's checks are not in A's export")
    else:
        print("  (no delivered archive in this checkout: skipped)")

    print("\nshare links: anyone with the link, workspace only, expiry")
    anon = TestClient(A.app)
    ml = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1"})
    check(ml.status_code == 200, f"A writes a memo ({ml.status_code})")
    tl, rl = ml.json()["token"], ml.json()["id"]
    check(anon.get(f"/r/{tl}").status_code == 200 and anon.get(f"/r/{tl}.md").status_code == 200,
          "a memo shared by link opens for anyone holding the link, as every earlier link did")
    mw = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "access": "workspace", "expires_days": 7})
    check(mw.status_code == 200, f"A writes a workspace-only memo that lapses in 7 days ({mw.status_code})")
    tw, rw = mw.json()["token"], mw.json()["id"]
    for suf in ("", ".md", ".pdf"):
        ra, rb_ = anon.get(f"/r/{tw}{suf}"), d.get(f"/r/{tw}{suf}")
        check(ra.status_code == 401 and "DEMO-1" not in ra.text and "Bell County" not in ra.text, f"/r/{{token}}{suf} workspace-only: signed out is asked to sign in (401) and sees none of the memo")
        check(rb_.status_code == 404 and rb_.json().get("detail") == "no such report",
              f"/r/{{token}}{suf} workspace-only: another workspace's member gets the answer a token that never existed gets (404)")
    check(c.get(f"/r/{tw}").status_code == 200 and c.get(f"/r/{tw}.md").status_code == 200, "a signed-in member of the workspace reads it")
    h = c.get(f"/r/{tw}").headers
    check(h.get("referrer-policy") == "no-referrer" and "no-store" in (h.get("cache-control") or "") and "noindex" in (h.get("x-robots-tag") or ""),
          "a share page sends no referrer (the token stays out of other sites' logs), and is neither cached nor indexed")
    check(d.patch(f"/api/reports/{rw}", json={"access": "link"}).status_code == 404 and anon.get(f"/r/{tw}").status_code == 401,
          "customer B cannot open A's workspace-only memo to the world")
    check(c.patch(f"/api/reports/{rl}", json={"access": "workspace"}).status_code == 200 and anon.get(f"/r/{tl}").status_code == 401 and c.get(f"/r/{tl}").status_code == 200,
          "switching a link to workspace-only takes it from everyone holding the link, and keeps it for the workspace")
    check(c.patch(f"/api/reports/{rl}", json={"access": "link"}).status_code == 200 and anon.get(f"/r/{tl}").status_code == 200,
          "and switching it back restores the link, intentionally")
    A.x("update reports set expires=? where id=?", (A.now() - 1, rl))
    check(anon.get(f"/r/{tl}").status_code == 410 and c.get(f"/r/{tl}.md").status_code == 410, "a lapsed link answers 410 to everyone, the workspace included")
    check(c.patch(f"/api/reports/{rl}", json={"expires_days": None}).status_code == 200 and anon.get(f"/r/{tl}").status_code == 200, "clearing the expiry reopens it")
    n_before = (A.q1("select count(*) as n from reports") or {"n": 0})["n"]
    check(c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "access": "public"}).status_code == 400
          and c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "expires_days": 9999}).status_code == 400
          and (A.q1("select count(*) as n from reports") or {"n": 0})["n"] == n_before,
          "an unknown access mode or an expiry past a year is refused, and leaves no memo open behind it")
    check(c.delete(f"/api/reports/{rw}").status_code == 200 and c.get(f"/r/{tw}").status_code == 404, "revoking a workspace-only link removes it for the workspace too")

    print("\nwhat a stranger may ask")
    lists = {path: anon.get(path).status_code for path in ("/openapi.json", "/docs", "/redoc")}
    held, said_of = A.INDEX, [anon.get("/ready")]
    for folder in (os.path.join(TMP, "none"), tempfile.mkdtemp(dir=TMP)):      # no index, and an empty one
        A.INDEX = folder
        A._ready.update(state=None)
        said_of += [anon.get("/ready"), anon.get("/health")]
    A.INDEX = held
    A._ready.update(state=None)
    check(lists == dict.fromkeys(lists, 404) and [r.status_code for r in said_of] == [200, 503, 503, 503, 503]
          and not any(TMP in r.text for r in said_of)
          and all("ACRE_INDEX" in str(r.json()["why"]) for r in said_of[1:]),
          f"no list of the portal's addresses, and of its readiness not where the index lies on the server ({lists})")
    with mock.patch.object(A, "index_con", side_effect=OSError(f"nothing matches {TMP}/index/*.parquet")), \
            mock.patch.dict(os.environ, ACRE_STORES_WARM="1"):
        for state, warm in ((A._index_warm, A.warm_index), (A._stores_warm, A.warm_stores)):
            was = dict(state)
            state["state"] = "cold"
            warm()
            failed = anon.get("/health").text
            state.update(was)
            check("nothing matches" in failed and TMP not in failed, "nor in what a warm-up that fails says of itself")
    A._ready.update(state=None)

    consultants(A)
    copies(A)
    papers(A)
    papers_and_days(A)
    letters_and_looks(A)
    rules_by_place(A)
    at_the_line(A)
    kept_outline(A)
    property_report(A)

    print("\nall tenancy tests passed" if not _fails else f"\n{_fails} tenancy test(s) failed")
    sys.exit(1 if _fails else 0)


def a_sentence_read_anew(A, c, ws_id: int, project_id: int) -> None:
    """A saved search and a project keep their sentence. Where an earlier version took it otherwise, the team is told
    once what it asks for now, and no tract is told as new or as gone for that."""
    import criteria, digest, monitor
    print("\na sentence that an earlier version took otherwise")
    asks, older = "300 acres, no highway within 2 miles", "300 acres, highway within 2 miles"     # (until 2026-12-29)
    now_, was = criteria.parse(asks), {**criteria.parse(older), "text": asks}
    del was["highway_min_mi"]                                              # a key that the earlier version did not know
    line = f"no longer asked: highway within 2 mi; asked now: {now_['understood'][-2]}"
    made: dict[str, list[int]] = {"saved_searches": [], "projects": []}

    def saved(name: str, profile: dict) -> int:
        row = {"workspace_id": ws_id, "project_id": project_id, "name": name, "text": asks, "created": A.now(),
               "monitor": 0, "profile_json": json.dumps(profile), "last_run": 1.0, "list_run": 2.0,
               "last_keys_json": '["Bell|GONE-9"]', "list_keys_json": '["Bell|GONE-8"]'}
        made["saved_searches"].append(A.x(f"insert into saved_searches ({', '.join(row)}) values "
                                          f"({', '.join('?' * len(row))})", tuple(row.values())))
        return made["saved_searches"][-1]

    def told(sid: int) -> list[tuple]:
        return [(a["kind"], a["text"])
                for a in A.q("select kind, text from alerts where saved_search_id=? order by id", (sid,))]
    def run(sid: int) -> dict:
        return c.post(f"/api/searches/{sid}/run").json()
    def left(f: dict) -> list:
        since = f["since"]
        return [since["first"], [x["apn"] for x in since["left"]], since.get("read_anew"), f["new_alerts"]]
    try:
        kept = json.loads(json.dumps(now_)), None, {**now_, "ignored": ["something else"], "understood": []}
        here = {**criteria.parse("in Bell or Hays County"), "counties": ["Hays", "Bell"]}
        check("at least 2 mi from a" in line and criteria.read_otherwise(was, now_) == line
              and not any(criteria.read_otherwise(x, now_) for x in kept)
              and not criteria.read_otherwise(here, criteria.parse("in Hays or Bell County")),
              f"two readings of a sentence are told apart by what they ask for, not by its order or by what was not "
              f"read ({line})")
        sid, same = saved("Quiet “land”", was), saved("As ever", now_)
        first = run(sid)
        row = A.q("select * from saved_searches where id=?", (sid,))[0]
        news = ("search_read", f"“Quiet “land”” is read differently now: {line}. What enters or leaves it is "
                               "told from the next run on")
        check(left(first) == [True, [], line, 1] and told(sid) == [news] and row["last_run"] > 1
              and db.loads(row["profile_json"]) == kept[0] and not row["list_run"] and not row["list_keys_json"],
              f"a saved search is told once, and what left since the runs of before is not ({left(first)}, "
              f"{told(sid)})")
        A.x("update saved_searches set last_keys_json=? where id=?", ('["Bell|GONE-7"]', sid))
        check(left(run(sid)) == [False, ["GONE-7"], None, 1]
              and [k for k, _ in told(sid)] == ["search_read", "left_tier1"],
              f"from then on its runs are compared as before ({told(sid)})")
        check(left(run(same)) == [False, ["GONE-9"], None, 1] and [k for k, _ in told(same)] == ["left_tier1"],
              f"and so are those of a search that reads as ever ({told(same)})")
        # (the monitor reads its searches before it starts: one that a person has run since is not told again)
        late = saved("Run meanwhile", was)
        before = A.q("select * from saved_searches where id=?", (late,))[0]
        run(late)
        n = A.record_run(before, {"tier1": [], "analysed": 5, "matched": 0, "qualified": 0}, None)
        check(n == 0 and [k for k, _ in told(late)] == ["search_read"],
              f"told once by two at a time ({n}, {told(late)})")

        def project(name: str, text: str, read_as: str, use: str) -> int:
            p = {**criteria.parse(read_as), "text": text, "use": use}
            made["projects"].append(A.x(
                "insert into projects (workspace_id, name, criteria_text, profile_json, use, target_json, created, "
                "updated) values (?,?,?,?,?,?,?,?)",
                (ws_id, name, text, json.dumps(p), use, json.dumps(criteria.target_of(p)), A.now(), A.now())))
            return made["projects"][-1]
        plant = project("Plant", "not residential, no less than 300 acres", "residential, up to 300 acres",
                        "residential")
        ranch = project("Ranch", "no less than 400 acres", "up to 400 acres", "land")   # (a use of its own, not named)
        done = project("Done", "no less than 400 acres", "up to 400 acres", "land")
        A.x("update projects set archived=1 where id=?", (done,))
        plain = project("Plain", "300 acres, no sewer needed", "300 acres", "land")     # (asks for the same; "sewer"
        A.x("update projects set target_json='{}' where id=?", (plain,))                # not told as not read)
        for _ in range(2):
            monitor.rescore_sites()
        news = [(a["text"], db.loads(a["data_json"])) for a in A.q(
            "select * from alerts where kind='search_read' and saved_search_id is null order by id")]
        a, b = (c.get(f"/api/projects/{n}").json() for n in (plant, ranch))
        homes = rd.TARGETS["residential"]["label"]
        check(news == [(f"The criteria of the project “{name}” are read differently now: no longer asked: {said}. "
                        "Its sites are held to that from now on", {"project_id": n}) for name, n, said in (
            ("Plant", plant, f"use: {homes}, up to 300 acres; asked now: 300+ acres"),
            ("Ranch", ranch, "up to 400 acres; asked now: 400+ acres"))],
              f"a project's criteria are read again before its sites are scored, and told once ({news})")
        shown = [a for a in c.get("/api/alerts?kind=search_read").json()["alerts"] if not a["saved_search_id"]]
        check([(a["project_id"], a["project"]) for a in shown] == [(ranch, "Ranch"), (plant, "Plant")],
              "and the alert leads to the project")
        check([a["use"], a["target"]["use"], a["target"]["acres"][0], a["profile"]["ignored"]] == [
            "data_center", "data_center", 300, ["not residential"]]
            and "the workspace default" in a["profile"]["understood"][0]
            and [b["use"], b["target"]["use"], b["target"]["acres"][0]] == ["land", "land", 400],
            f"its target is what the sentence sets, and a use that it never named stays ({a['use']}, {a['target']}, "
            f"{b['target']})")
        rows = [A.q("select use, target_json, profile_json from projects where id=?", (n,))[0] for n in (plain, done)]
        chips = [{k: json.loads(r["profile_json"])[k] for k in ("understood", "ignored")} for r in rows]
        check(chips[0]["understood"][0].startswith("use: land") and chips[0]["ignored"] == ["no sewer"]
              and (rows[0]["use"], rows[0]["target_json"]) == ("land", "{}")
              and "up to 400 acres" in chips[1]["understood"],
              "one that asks for the same says what is read of it today and no more, and one set aside is left alone "
              f"({chips})")
        check("search_read" in A.ALERT_KINDS and digest.ALERT_LABEL["search_read"],
              "the alerts page and the digest know the kind")
    finally:
        for n in made["saved_searches"]:
            A.x("delete from alerts where saved_search_id=?", (n,))
        A.x("delete from alerts where kind='search_read' and workspace_id=?", (ws_id,))
        for table, ids in made.items():
            for n in ids:
                A.x(f"delete from {table} where id=?", (n,))


def a_number_that_is_gone(A, c, ws_id: int, project_id: int) -> None:
    """A county's file pulled anew lists a tract under one number and names the others on its land. The page of such a
    number says where the land is listed now, a list or a search that names it says the same, and a site saved on it is
    told once, to the workspace that saved it."""
    import digest, guest, monitor
    print("\na number that a county's new file has no more")
    fields = bi.field_set()
    schema, path = bi.schema_for(fields), os.path.join(os.environ["ACRE_INDEX"], "Ward.parquet")

    def file_of(**tracts) -> None:
        row = {"county": ["Ward"] * len(tracts), "apn": [k.replace("_", "-") for k in tracts],
               "parcel.shared_ground_accounts": [bi._str(v or None) for v in tracts.values()]}
        none = [None] * len(tracts)
        pq.write_table(pyarrow.table({f.name: pyarrow.array(row.get(f.name, none), f.type) for f in schema},
                                     schema=schema), path + ".new")
        os.replace(path + ".new", path)
    site = A.x("insert into sites (workspace_id, project_id, county, apn, stage, added, updated, snapshot_json) "
               "values (?,?,?,?,?,?,?,?)",
               (ws_id, project_id, "Ward", "W-2", "viewed", A.now(), A.now(), json.dumps({"readiness": 61.0})))
    imported: list[int] = []

    def told() -> list[tuple]:
        return [(a["workspace_id"], a["site_id"], a["text"].partition(": ")[2],
                 (db.loads(a["data_json"]) or {}).get("now"))
                for a in A.q("select * from alerts where kind='number_gone' order by id")]
    def snap() -> dict:
        return db.loads(A.q("select snapshot_json from sites where id=?", (site,))[0]["snapshot_json"]) or {}
    try:
        # a county whose file is not there tells nothing: the index may be on its way; nor does another county's
        if os.path.exists(path):
            os.unlink(path)
        before = A.rescore_live()["gone"]
        file_of(W_1=["W-2", "W-3", "W-5"], W_9=["W-3", "W5"])
        check(before == 0 and not told() and A.index_row_loose("Bell", "W-2") is None,
              "nothing is told of a county whose file is not there, and no other county's tract is named")
        said = {n: c.get(f"/api/site/Ward/{n}") for n in ("W-2", "W-3", "W-4", "W-5", "w5", "w 5")}
        known = "no parcel {} in Ward County in the index"
        check([(r.status_code, r.json().get("detail")) for r in said.values()] == [
            (404, known.format("W-2") + "; its land is listed under W-1"), (404, known.format("W-3")),
            (404, known.format("W-4")), (404, known.format("W-5") + "; its land is listed under W-1"),
            (404, known.format("w5")), (404, known.format("w 5"))],
            f"its page says under which number the land is listed, where one tract names it "
            f"({[r.json().get('detail') for r in said.values()]})")
        once = (ws_id, site, "no tract has this number any more; its land is listed under W-1", "W-1")
        raised = [monitor.rescore_sites()["alerts"] for _ in range(2)]
        check(raised == [1, 0] and told() == [once]
              and len(A.q("select id from site_events where site_id=? and kind='number_gone'", (site,))) == 1
              and snap() == {"readiness": 61.0, "number_gone": True}
              and "number_gone" in A.ALERT_KINDS and digest.ALERT_LABEL["number_gone"],
              f"a site saved on it is told once, to its own workspace, and what was on file of it stays ({raised})")
        plain, on_file = f"Ward W-2: {once[2]}", A.q("select * from alerts where kind='number_gone'")
        event = A.q("select * from site_events where site_id=? and kind='number_gone'", (site,))
        guests = [guest.alerts([dict(a) for a in on_file])[0]["text"],
                  guest.history([dict(e) for e in event])[0]["text"],
                  A.q(f"select {guest.ALERT_TEXT} as text from alerts a where a.kind='number_gone'")[0]["text"]]
        check("Ward W-2 in “" in on_file[0]["text"] == event[0]["text"] and guests == [plain] * 3,
              f"a consultant is told it without the project that the site was in ({guests})")
        # a list that names it, twice and with a number of its own; and a records search
        sent = c.post(f"/api/projects/{project_id}/import",
                      json={"text": "County,Account\nWard,w 2\nWard,W-2\nWard,w1\nWard,W-3"}).json()
        imported += sent["ids"]
        on, first = "account {} is listed under W-1", ("added", "W-1", "w 2")
        check([(r["status"], r["apn"], r.get("asked"), r.get("why")) for r in sent["results"]] == [
            (*first, on.format("w 2")), ("already", "W-1", "W-2", "already in this project: " + on.format("W-2")),
            ("already", "W-1", None, "already in this project"),
            ("not_found", "W-3", None, "not in the index for that county, or more than one account reads the same")]
            and [e["text"] for e in A.q("select text from site_events where site_id=?", (imported[0],))] == [
                "identified (imported list, as account w 2)"], f"a list that names it says where it went in ({sent})")
        asked = {n: c.post("/api/records/search", json={"county": "Ward", "apn": n, "search_in": ["parcels"]}).json()
                 ["notes"] for n in ("W-2", "w1")}
        check(asked == {"W-2": [on.format("W-2")], "w1": []}, f"and so does a search of the records ({asked})")
        file_of(W_1=[], W_2=[])
        back = A.rescore_live()["gone"]
        file_of(W_1=[])
        check(back == 0 and A.rescore_live()["gone"] == 1 and [t[2:] for t in told()] == [
            once[2:], ("no tract has this number any more", None)], "and again where the number came back and went")
    finally:
        os.unlink(path)
        for table, key in (("alerts", "site_id"), ("site_events", "site_id"), ("sites", "id")):
            for sid in (site, *imported):
                A.x(f"delete from {table} where {key}=?", (sid,))


if __name__ == "__main__":
    main()
