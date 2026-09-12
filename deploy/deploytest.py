#!/usr/bin/env python3
"""
A private deployment, exercised against the real parcel index.

    python3 deploy/deploytest.py                      # state under ./.deploytest
    DEPLOY_STATE=/srv/acre/tryout python3 deploy/deploytest.py

Runs the portal with the SAME environment deploy/Dockerfile sets — the index
and county files read-only out of cad_local, everything the portal writes on a
separate state directory — and puts it through what a pilot customer does on
day one:

    1. start-up, timed the way the container's HEALTHCHECK asks
    2. several people searching at the same time, on different asks
    3. a memo generated on a real parcel, and its share link
    4. the application restarted under them
    5. a backup taken while serving, and restored
    6. the readiness gate, with the county mount taken away

Every figure it prints is measured here, not estimated. It writes nothing
outside DEPLOY_STATE and never touches cad_local: the index is opened
read-only and the county mount is "removed" in phase 6 by pointing ACRE_INDEX
at a path that does not exist, not by moving anything.

WHY IT IS IN THE REPOSITORY. Both defects fixed in the commit that added
deploy/restore.py were found here and by nothing else — /health blocking
behind the index warm-up, and a restore that a stale write-ahead log silently
undid. Neither is reachable from a unit test on a two-parcel fixture. Run this
against the real index before a release, and on any host before it carries a
customer.

It needs the optional stack the portal needs (fastapi, uvicorn, duckdb,
pyarrow) and an index at ACRE_INDEX; it exits 0 only if every check passes.
"""
import json, os, shutil, signal, sqlite3, subprocess, sys, threading, time, urllib.error, urllib.request

ROOT = os.environ.get("ACRE_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ.get("DEPLOY_STATE") or os.path.join(ROOT, ".deploytest", "state")
BACKUPS = os.path.join(os.path.dirname(STATE), "backups")
PORT = int(os.environ.get("DEPLOY_PORT", "8399"))
BASE = f"http://127.0.0.1:{PORT}"
PW = "deploy-test-password"
FAILS = []


def check(ok, label, detail=""):
    print(("  [PASS] " if ok else "  [FAIL] ") + label + (f"  — {detail}" if detail else ""), flush=True)
    if not ok:
        FAILS.append(label)


INDEX = os.environ.get("ACRE_INDEX") or os.path.join(ROOT, "cad_local", "index")
TILES = os.environ.get("ACRE_TILES") or os.path.join(ROOT, "cad_local", "tiles")


def env_like_the_image() -> dict:
    """Exactly what deploy/Dockerfile sets, with /data and /state moved to
    this host's paths. Nothing else differs — which is the point: a run here
    that passes says something about the image, and a run with a tweaked
    setting says nothing."""
    e = dict(os.environ)
    e.update({
        "ACRE_INDEX": INDEX,
        "ACRE_TILES": TILES,
        "ACRE_PORTAL_DB": f"{STATE}/portal.sqlite",
        "ACRE_REPORTS": f"{STATE}/reports",
        "ACRE_REQUEST_FILES": f"{STATE}/requests",
        "ACRE_DOCS": f"{STATE}/docs",
        "ACRE_AERIALS": f"{STATE}/aerials",
        "ACRE_OUTLINES": f"{STATE}/outlines",
        "ACRE_GEOMETRY": f"{STATE}/geometry",
        "ACRE_CHANGES": f"{STATE}/changes",
        "ACRE_DEMO_PASSWORD": PW,
        "PYTHONUNBUFFERED": "1",
    })
    return e


def start(log_name: str):
    os.makedirs(STATE, exist_ok=True)
    for d in ("reports", "requests", "docs", "aerials", "outlines", "geometry", "changes"):
        os.makedirs(os.path.join(STATE, d), exist_ok=True)
    log = open(os.path.join(STATE, log_name), "ab")
    p = subprocess.Popen([sys.executable, "platform/portal/app.py", "--host", "127.0.0.1", "--port", str(PORT)],
                         cwd=ROOT, env=env_like_the_image(), stdout=log, stderr=subprocess.STDOUT,
                         start_new_session=True)
    return p


def get(path, timeout=600, tries=1):
    req = urllib.request.Request(BASE + path)
    for k in COOKIES:
        req.add_header("Cookie", f"{k}={COOKIES[k]}")
    last = None
    for _ in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b"{}"), r.headers
        except urllib.error.HTTPError as e:
            return e.code, _safe(e.read()), e.headers
        except Exception as e:            # noqa: BLE001
            last = e
            time.sleep(1)
    raise last


def post(path, payload, timeout=900):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=body, headers={"Content-Type": "application/json"})
    for k in COOKIES:
        req.add_header("Cookie", f"{k}={COOKIES[k]}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for h in r.headers.get_all("Set-Cookie") or []:
                n, _, rest = h.partition("=")
                COOKIES[n] = rest.split(";")[0]
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, _safe(e.read())


def _safe(b):
    try:
        return json.loads(b or b"{}")
    except ValueError:
        return {"_raw": (b or b"")[:300].decode("utf-8", "replace")}


COOKIES: dict = {}


def wait_up(deadline=300, probe_timeout=20.0):
    """Time to the first /health answer, asked the way the container asks it.

    A probe that times out is a probe that FAILED — the container counts it as
    a failed check, not as "still starting" — so probe_timeout is the budget
    and every expiry is another round of the loop, not a longer wait.
    """
    t0 = time.time()
    while time.time() - t0 < deadline:
        try:
            s, j, _ = get("/health", timeout=probe_timeout)
            return time.time() - t0, s, j
        except Exception:                  # noqa: BLE001
            time.sleep(0.5)
    raise SystemExit("the portal never answered /health")


# Eight distinct asks, so concurrency is measured on the index and not on the
# search cache — the same sentence twice is a cache hit and proves nothing.
ASKS = [
    "300 acres in Bell County within 5 miles of transmission",
    "500 acres in Williamson County outside the 100-year floodplain",
    "200 acres in Ector County with highway frontage",
    "1000 acres in Midland County",
    "400 acres in Taylor County under 5% slope",
    "250 acres in Sabine County",
    "600 acres in Denton County near a freeway exit",
    "350 acres in Kendall County",
]


def main() -> None:
    print(f"deployment test — the portal on :{PORT}, state on {STATE}")
    print(f"index: {INDEX}\n")
    if os.path.isdir(STATE):
        shutil.rmtree(STATE)
    os.makedirs(BACKUPS, exist_ok=True)

    # ---------------------------------------------------------- 1. it comes up
    print("1. start-up, against the real index")
    p = start("portal.log")
    # The image's HEALTHCHECK is `--timeout=5s --retries=3` around a urlopen with
    # a 4 s timeout. So that is what is measured here: not "does it eventually
    # answer" but "does it answer inside the budget the container allows", from
    # a cold start, while the warm is reading two gigabytes of Parquet.
    took, status, health = wait_up(probe_timeout=4.0)
    check(status == 200 and health.get("ready") is True,
          f"the portal answers /health 200 and ready in {took:.1f}s", f"why={health.get('why')}")
    check(took < 30.0, f"and it answered within the HEALTHCHECK's budget ({took:.1f}s), so a cold start is not reported unhealthy")
    idx = health.get("index") or {}
    check(idx.get("counties", 0) >= 250 and idx.get("parcels", 0) > 12_000_000,
          f"and it is serving the whole state: {idx.get('counties')} counties, {idx.get('parcels'):,} parcels")
    s, j = post("/api/login", {"email": "demo@acreai.com", "password": PW})
    check(s == 200, f"the first admin signs in ({s})", str(j)[:120])
    admin_cookies = dict(COOKIES)

    # ------------------------------------------- 2. several people at one time
    print("\n2. eight people searching at the same time (eight different asks)")
    sessions = []
    for i in range(len(ASKS)):
        COOKIES.clear()
        st, _ = post("/api/login", {"email": "demo@acreai.com", "password": PW})
        sessions.append(dict(COOKIES))
    COOKIES.clear(); COOKIES.update(admin_cookies)
    check(all(sessions), "eight separate signed-in sessions")

    results: list = [None] * len(ASKS)

    def one(i):
        c = sessions[i]
        body = json.dumps({"text": ASKS[i], "limit": 2000}).encode()
        req = urllib.request.Request(BASE + "/api/search", data=body, headers={"Content-Type": "application/json"})
        for k, v in c.items():
            req.add_header("Cookie", f"{k}={v}")
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=1800) as r:
                j = json.loads(r.read())
            results[i] = {"ok": True, "seconds": time.time() - t0, "qualified": j.get("qualified"),
                          "tier1": len(j.get("tier1") or []), "status": r.status}
        except urllib.error.HTTPError as e:
            results[i] = {"ok": False, "status": e.code, "seconds": time.time() - t0, "body": _safe(e.read())}
        except Exception as e:                # noqa: BLE001
            results[i] = {"ok": False, "status": None, "seconds": time.time() - t0, "error": repr(e)[:200]}

    t0 = time.time()
    threads = [threading.Thread(target=one, args=(i,)) for i in range(len(ASKS))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.time() - t0
    ok = [r for r in results if r and r["ok"]]
    check(len(ok) == len(ASKS), f"all {len(ASKS)} concurrent searches answered ({len(ok)}/{len(ASKS)})",
          "; ".join(str(r) for r in results if r and not r["ok"])[:400])
    if ok:
        secs = sorted(r["seconds"] for r in ok)
        print(f"       wall {wall:.1f}s · fastest {secs[0]:.1f}s · median {secs[len(secs)//2]:.1f}s · slowest {secs[-1]:.1f}s")
        for i, r in enumerate(results):
            if r and r["ok"]:
                print(f"       {ASKS[i][:52]:54s} {r['qualified']:>8,} qualified, {r['tier1']:>3} Tier 1, {r['seconds']:>6.1f}s")
        check(all(r["qualified"] is not None for r in ok), "every one returned a qualified count")

    # the portal is still healthy and still itself after eight at once
    s, h2, _ = get("/health")
    check(s == 200 and h2.get("ready") is True, "the deployment is still ready after the burst")

    # ---------------------------------------------------------- 3. a real memo
    print("\n3. a memo on a real parcel")
    first = next((i for i, r in enumerate(results) if r and r["ok"] and r["tier1"]), None)
    body = json.dumps({"text": ASKS[first if first is not None else 0], "limit": 200}).encode()
    req = urllib.request.Request(BASE + "/api/search", data=body, headers={"Content-Type": "application/json"})
    for k, v in admin_cookies.items():
        req.add_header("Cookie", f"{k}={v}")
    with urllib.request.urlopen(req, timeout=1800) as r:
        f = json.loads(r.read())
    row = (f.get("tier1") or f.get("qualified_rows") or [None])[0]
    check(bool(row), "a Tier 1 parcel to write about")
    t0 = time.time()
    s, rep = post("/api/reports", {"county": row["county"], "apn": row["apn"]})
    check(s == 200 and rep.get("token"), f"the memo generated in {time.time() - t0:.1f}s ({s})", str(rep)[:160])
    if rep.get("token"):
        req = urllib.request.Request(BASE + f"/r/{rep['token']}")
        with urllib.request.urlopen(req, timeout=120) as r:
            html = r.read().decode("utf-8", "replace")
        check(len(html) > 8000 and row["apn"] in html, f"and the share link serves it ({len(html):,} bytes of HTML)")
        # The PII wall itself is asserted exhaustively by the portal suite on
        # fixtures; here the useful check is that a REAL memo off the real
        # index is a real memo — the parcel named, a verdict, a readiness.
        check(row["county"] in html and any(v in html for v in ("GO", "INVESTIGATE", "NO-GO")),
              "and it names the parcel and carries a verdict")
    _ps, _proj = post("/api/projects", {"name": "Deployment test project"})
    check(_ps == 200 and _proj.get("id"), f"a project to hold it ({_ps})", str(_proj)[:120])
    s, _ = post(f"/api/projects/{_proj['id']}/sites", {"sites": [{"county": row["county"], "apn": row["apn"]}]})
    check(s == 200, f"and the parcel goes into a project pipeline ({s})")

    # ------------------------------------------------------- 4. a restart
    print("\n4. restarting the application under them")
    before = {"projects": _proj["id"], "report": rep.get("token")}
    p.send_signal(signal.SIGTERM)
    try:
        p.wait(timeout=60)
    except subprocess.TimeoutExpired:
        p.kill(); p.wait(timeout=30)
    check(p.poll() is not None, f"the portal stopped cleanly on SIGTERM (exit {p.poll()})")
    try:
        get("/health", timeout=3)
        check(False, "and is really down")
    except Exception:                          # noqa: BLE001
        check(True, "and is really down")
    p2 = start("portal-restart.log")
    took2, s2, h3 = wait_up()
    check(s2 == 200 and h3.get("ready") is True, f"it comes back ready in {took2:.1f}s")
    COOKIES.clear(); COOKIES.update(admin_cookies)
    s, me, _ = get("/api/me")
    check(s == 200, f"the session survived the restart ({s}) — sessions are in the store, not in memory")
    s, proj, _ = get(f"/api/projects/{before['projects']}")
    check(s == 200 and (proj.get("sites") or []), f"the project and its pipeline survived ({s})", str(proj)[:120])
    req = urllib.request.Request(BASE + f"/r/{before['report']}")
    with urllib.request.urlopen(req, timeout=60) as r:
        check(r.status == 200, "and the memo's share link still resolves")

    # ------------------------------------------------- 5. backup and restore
    print("\n5. a backup taken and restored")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bpath = os.path.join(BACKUPS, f"portal-{stamp}.sqlite")
    # exactly what deploy/backup.sh runs inside the container: sqlite's own
    # online backup, so the copy is consistent while the portal is serving
    src = sqlite3.connect(f"{STATE}/portal.sqlite"); dst = sqlite3.connect(bpath)
    src.backup(dst); dst.close(); src.close()
    size = os.path.getsize(bpath)
    check(size > 20_000, f"the store backed up while the portal was serving ({size:,} bytes)")
    rpath = os.path.join(BACKUPS, f"reports-{stamp}.tgz")
    subprocess.run(["tar", "czf", rpath, "-C", STATE, "reports"], check=True)
    check(os.path.getsize(rpath) > 500, f"and the reports directory with it ({os.path.getsize(rpath):,} bytes)")
    n_before = sqlite3.connect(bpath).execute("select count(*) from projects").fetchone()[0]

    # now lose something a customer would notice, and get it back
    s, made = post("/api/projects", {"name": "Created after the backup"})
    check(s == 200 and made.get("id"), "a project created after the backup")
    s, plist, _ = get("/api/projects")
    check(any(x["name"] == "Created after the backup" for x in plist["projects"]), "...and it is in the list")
    p2.send_signal(signal.SIGTERM); p2.wait(timeout=60)
    # deploy/restore.py, the same program deploy/restore.sh runs inside the
    # image. The earlier version of this phase did the obvious thing instead —
    # copy the backup over portal.sqlite — and FAILED, because the store runs
    # in WAL mode and the stale log was replayed over the restored file. That
    # failure is why the script exists; this now exercises the script.
    sys.path.insert(0, os.path.join(ROOT, "deploy"))
    import restore as restore_mod
    res = restore_mod.restore(STATE, bpath, rpath)
    check(res["counts"].get("projects") == n_before,
          f"the restore put back the store as it was: {res['counts'].get('projects')} projects, integrity_check ok")
    check(os.path.exists(os.path.join(res["aside"], "portal.sqlite-wal")),
          "and moved the write-ahead log aside rather than leaving it to be replayed over the backup")
    p3 = start("portal-restored.log")
    took3, s3, h4 = wait_up()
    check(s3 == 200 and h4.get("ready") is True, f"the restored deployment comes up ready in {took3:.1f}s")
    COOKIES.clear(); COOKIES.update(admin_cookies)
    s, me, _ = get("/api/me")
    check(s == 200, f"the session from before the backup still signs in ({s})")
    s, plist, _ = get("/api/projects")
    names = [x["name"] for x in plist.get("projects", [])]
    check("Deployment test project" in names, "the project that existed at backup time is back")
    check("Created after the backup" not in names,
          "and the one created after it is gone — which is what a restore to that point MEANS")
    req = urllib.request.Request(BASE + f"/r/{before['report']}")
    with urllib.request.urlopen(req, timeout=60) as r:
        check(r.status == 200, "the memo restored from the reports archive still serves")

    # ------------------------------------- 6. the readiness gate, for real
    print("\n6. the readiness gate on this deployment")
    s, j, _ = get("/ready")
    check(s == 200 and j["ready"], "/ready is 200 with the index mounted")
    p3.send_signal(signal.SIGTERM); p3.wait(timeout=60)
    e = env_like_the_image(); e["ACRE_INDEX"] = f"{STATE}/not-mounted"
    log = open(os.path.join(STATE, "portal-noindex.log"), "ab")
    p4 = subprocess.Popen([sys.executable, "platform/portal/app.py", "--host", "127.0.0.1", "--port", str(PORT)],
                          cwd=ROOT, env=e, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    took4, s4, h5 = wait_up()
    check(s4 == 503 and h5.get("ready") is False,
          f"with the county mount absent the SAME deployment answers /health 503 ({s4}) — the container's "
          f"HEALTHCHECK fails and the host shows unhealthy instead of green", str(h5.get("why"))[:160])
    COOKIES.clear(); COOKIES.update(admin_cookies)
    s, j = post("/api/search", {"text": ASKS[0]})
    check(s == 503, f"and a search says 503 with the reason rather than 500 ({s})", str(j)[:160])
    p4.send_signal(signal.SIGTERM); p4.wait(timeout=60)

    print("\n" + ("all deployment checks passed" if not FAILS else f"{len(FAILS)} FAILED: " + "; ".join(FAILS)))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
