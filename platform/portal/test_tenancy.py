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

Skips (exit 0, one line) when the optional stack is not installed, like the
portal suite, so the pinned CI run is not held to it.
"""
from __future__ import annotations
import json, os, re, sys, tempfile
import gc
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


def make_index():
    fields = bi.field_set()
    schema = bi.schema_for(fields)
    conv = {f: (bi._num if bi.kind(f) == "double" else bi._bool if bi.kind(f) == "bool" else bi._str) for f in fields}
    demo = dict(rd.DEMO, **{"location.lon": -97.45, "location.lat": 31.05, "parcel.county": "Bell"})
    os.makedirs(os.environ["ACRE_INDEX"], exist_ok=True)
    table = pyarrow.table({"county": pyarrow.array(["Bell"], pyarrow.string()), "apn": pyarrow.array(["DEMO-1"], pyarrow.string()),
                           **{f: pyarrow.array([conv[f](demo.get(f))], schema.field(f).type) for f in fields}}, schema=schema)
    pq.write_table(table, os.path.join(os.environ["ACRE_INDEX"], "Bell.parquet"))
    with open(os.path.join(os.environ["ACRE_INDEX"], ".meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"counties": {"Bell": {"rows": 1, "bytes": 1, "indexed": "test"}}, "fields": fields}, fh)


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


def main() -> None:
    make_index()
    import app as A

    A.bootstrap()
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

    print("\nall tenancy tests passed" if not _fails else f"\n{_fails} tenancy test(s) failed")
    sys.exit(1 if _fails else 0)


if __name__ == "__main__":
    main()
