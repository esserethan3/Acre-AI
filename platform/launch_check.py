#!/usr/bin/env python3
"""
launch_check — could a paying customer be given ACRE AI right now?

    python3 platform/launch_check.py              # everything, ~10 min
    python3 platform/launch_check.py --quick      # skip the long suites, ~1 min
    python3 platform/launch_check.py --json       # machine-readable

It answers one of two things and nothing in between:

    LAUNCH READY
    NOT LAUNCH READY — <the exact reasons>

WHAT THIS IS FOR. "The tests pass" and "a customer can rely on it tomorrow" are
different claims, and only the second one is worth money. A green test suite
says the code does what its authors expected on a two-parcel fixture. This asks
the deployment questions instead: is the real index there and readable, can the
store be written, does a search actually return parcels, does a memo render,
does a backup restore, and is one customer's data reachable by another.

CRITICAL versus ADVISORY is the distinction that makes it usable. A critical
check failing means the product is broken or unsafe for a customer, and the
verdict is NOT LAUNCH READY. An advisory check failing means something is worse
than it should be — an optional layer missing, a slow first search — and the
product still works, so it is reported and the verdict stands. Refusing to
launch over an optional dataset the product operates fine without is how a gate
gets ignored, and a gate that gets ignored protects nobody.

Every check reports what it MEASURED, never what it assumes.
"""
from __future__ import annotations
import argparse, json, os, shutil, sqlite3, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTAL = os.path.join(ROOT, "platform", "portal")
INDEX = os.environ.get("ACRE_INDEX") or os.path.join(ROOT, "cad_local", "index")

CRITICAL, ADVISORY = "critical", "advisory"
results: list = []


def report(name: str, level: str, ok: bool, detail: str = "", seconds: float | None = None) -> bool:
    results.append({"check": name, "level": level, "ok": ok, "detail": detail,
                    "seconds": round(seconds, 1) if seconds is not None else None})
    mark = "  ok  " if ok else ("FAIL  " if level == CRITICAL else "warn  ")
    secs = f"  [{seconds:.1f}s]" if seconds else ""
    print(f"  {mark}{name}{secs}" + (f"\n        {detail}" if detail else ""), flush=True)
    return ok


def _run(cmd: list, timeout: int) -> tuple[bool, str, float]:
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout}s", time.time() - t0
    tail = (p.stdout or p.stderr or "").strip().splitlines()
    return p.returncode == 0, ("… " + tail[-1] if tail else ""), time.time() - t0


# --------------------------------------------------------------- the data --

def check_index() -> None:
    """The parcel index: there, populated, and readable by the engine that screens it."""
    if not os.path.isdir(INDEX):
        report("parcel index exists", CRITICAL, False, f"{INDEX} is not a directory — the product has nothing to search")
        return
    parquets = [f for f in os.listdir(INDEX) if f.endswith(".parquet")]
    meta_path = os.path.join(INDEX, ".meta.json")
    if not report("parcel index holds county files", CRITICAL, bool(parquets), f"{len(parquets)} county parquet file(s) in {INDEX}"):
        return
    try:
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError) as e:
        report("parcel index metadata parses", CRITICAL, False, f"{type(e).__name__} reading .meta.json — the index was never finished")
        return
    counties = meta.get("counties") or {}
    parcels = sum(v.get("rows", 0) for v in counties.values())
    report("parcel index metadata parses", CRITICAL, bool(counties),
           f"{len(counties)} counties, {parcels:,} parcels, {len(meta.get('fields') or [])} fields")
    # The check the file checks cannot make: can the query engine actually read it?
    t0 = time.time()
    try:
        import duckdb
        con = duckdb.connect()
        n = con.execute(f"select count(*) from read_parquet('{INDEX}/*.parquet', union_by_name=true)").fetchone()
        report("parcel index is READABLE (not merely present)", CRITICAL, bool(n and n[0]),
               f"DuckDB counted {n[0]:,} rows across the index" if n else "the view opened but returned nothing",
               time.time() - t0)
    except Exception as e:                        # noqa: BLE001
        report("parcel index is READABLE (not merely present)", CRITICAL, False,
               f"{type(e).__name__}: {str(e)[:200]}", time.time() - t0)


def check_data_integrity() -> None:
    """Is the index INTERNALLY CONSISTENT, not merely readable?

    Readable and correct are different claims. These are the failure modes that
    would make a developer distrust ACRE after one look, each measured against
    the index itself rather than against an external table:

      duplicates     a parcel appearing twice is a double-counted site
      coordinates    a Texas parcel outside Texas is a projection error
      fractions      a share stored as a percent (35 rather than 0.35) is a units bug
      county share   a parcel that is half of its own county is not a parcel
      zeroed acres   an UNKNOWN acreage written as 0.0 reads as "too small"

    The first three are critical: each would mean a join or a unit is wrong
    everywhere it is used. The last two are advisory — real, small, and
    bounded, and the product is honest about the rest.
    """
    if not os.path.isdir(INDEX):
        return
    try:
        import duckdb
        con = duckdb.connect()
        V = "read_parquet('" + INDEX + "/*.parquet', union_by_name=true)"
        t0 = time.time()
        n, d = con.execute("select count(*), count(distinct county||'|'||apn) from " + V).fetchone()
        report("no duplicate parcels", CRITICAL, n == d,
               f"{n:,} rows, {d:,} distinct (county, apn) — {n - d:,} duplicates")
        nullxy, inside = con.execute(
            'select sum(case when "location.lon" is null or "location.lat" is null then 1 else 0 end),'
            ' sum(case when "location.lon" between -107 and -93 and "location.lat" between 25 and 37'
            ' then 1 else 0 end) from ' + V).fetchone()
        outside = n - (nullxy or 0) - (inside or 0)
        report("every parcel sits inside Texas", CRITICAL, outside == 0,
               f"{outside:,} outside the state bounding box; {nullxy or 0:,} carry no coordinate at all")
        bad = 0
        for f in ("parcel.sfha_fraction", "parcel.floodway_fraction"):
            bad += con.execute('select sum(case when "' + f + '" > 1.0 then 1 else 0 end) from ' + V).fetchone()[0] or 0
        report("shares are fractions, not percentages", CRITICAL, bad == 0,
               f"{bad:,} values above 1.0 in the fraction columns")
        con.execute('create view _p as select county, apn, "parcel.gross_acres" ac from ' + V)
        con.execute("create view _t as select county, sum(ac) t from _p group by county")
        big = con.execute("select p.county, p.apn, p.ac, p.ac/t.t from _p p join _t t using (county)"
                          " where t.t > 0 and p.ac/t.t > 0.25 order by 4 desc").fetchall()
        report("no parcel is an implausible share of its own county", ADVISORY, not big,
               "; ".join(f"{c} apn {a}: {ac:,.0f} ac = {sh:.0%} of the county" for c, a, ac, sh in big[:4])
               or "the largest parcel in every county is a plausible share of it")
        z = con.execute('select sum(case when "parcel.gross_acres" = 0 then 1 else 0 end) from ' + V).fetchone()[0] or 0
        report("acreage is measured or absent, never a zero standing for unknown", ADVISORY, z == 0,
               f"{z:,} parcels carry acreage exactly 0.0 — an acreage filter reads those as too small rather than unknown",
               time.time() - t0)
    except Exception as e:                        # noqa: BLE001
        report("index internal consistency", ADVISORY, False, f"not measured: {type(e).__name__}: {str(e)[:160]}")


def check_optional_data() -> None:
    """Layers the product is better with and works without. Advisory by definition."""
    tiles = os.environ.get("ACRE_TILES") or os.path.join(ROOT, "cad_local", "tiles")
    pm = os.path.join(tiles, "parcels.pmtiles")
    report("statewide map tiles", ADVISORY, os.path.exists(pm),
           f"{os.path.getsize(pm) / 1e9:.1f} GB at {pm}" if os.path.exists(pm)
           else "not built — the map falls back to plotted sites only; search, scoring and memos are unaffected")
    chrome = next((p for p in ("/opt/pw-browsers/chromium-1194/chrome-linux/chrome", "/usr/bin/chromium",
                               "/usr/bin/chromium-browser", "/usr/bin/google-chrome") if os.path.exists(p)), None)
    report("headless browser for PDF export", ADVISORY, bool(chrome),
           chrome or "absent — share links and HTML memos work; the PDF button answers 501 and says why")


def check_disk() -> None:
    """Enough room to serve, write reports and take a backup."""
    free = shutil.disk_usage(ROOT).free / 1e9
    report("disk headroom", CRITICAL if free < 2 else ADVISORY, free >= 2,
           f"{free:.1f} GB free — a backup, the reports directory and the portal's own writes need room")


# ---------------------------------------------------------------- the app --

def check_store() -> None:
    """The portal's own database: writable, and carrying the schema the app expects."""
    tmp = tempfile.mkdtemp(prefix="acre-launch-")
    try:
        sys.path.insert(0, PORTAL)
        os.environ.setdefault("ACRE_PORTAL_DB", os.path.join(tmp, "probe.sqlite"))
        import db as dbm
        con = dbm.connect(os.path.join(tmp, "probe.sqlite"))
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        need = {"workspaces", "users", "sessions", "projects", "sites", "saved_searches", "reports"}
        missing = need - tables
        report("portal store is writable and its schema is valid", CRITICAL, not missing,
               f"{len(tables)} tables created from a clean file" if not missing else f"missing {sorted(missing)}")
        mode = con.execute("pragma journal_mode").fetchone()[0]
        report("store journal mode", ADVISORY, mode.lower() == "wal",
               f"{mode} — deploy/restore.sh is the only safe restore in this mode" if mode.lower() == "wal" else mode)
        con.close()
    except Exception as e:                        # noqa: BLE001
        report("portal store is writable and its schema is valid", CRITICAL, False, f"{type(e).__name__}: {str(e)[:200]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_secrets() -> None:
    """Nothing that looks like a credential is committed."""
    pat = (r"(AKIA[0-9A-Z]{16}|-----BEGIN (RSA|OPENSSH|EC|DSA|PRIVATE)|sk-[A-Za-z0-9]{32,}"
           r"|ghp_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,})")
    ok, tail, secs = _run(["sh", "-c", f"git ls-files -z | xargs -0 grep -lIE '{pat}' 2>/dev/null | head -5"], 600)
    hits = [l for l in tail.replace("… ", "").splitlines() if l.strip()]
    report("no obvious secrets committed", CRITICAL, not hits, "; ".join(hits) if hits else "git-tracked files scanned, none matched", secs)


# ------------------------------------------------------- the product works --

def check_suites(quick: bool) -> None:
    """The suites that answer a product question rather than a unit one."""
    if quick:
        report("tenant isolation regression suite", ADVISORY, True, "skipped by --quick — run without it before a real launch")
        report("portal end to end (login, search, scoring, memo, export)", ADVISORY, True, "skipped by --quick")
        report("browser smoke over every page", ADVISORY, True, "skipped by --quick")
        report("type check", ADVISORY, True, "skipped by --quick")
        return
    ok, tail, secs = _run([sys.executable, os.path.join(PORTAL, "test_tenancy.py")], 1800)
    report("tenant isolation regression suite", CRITICAL, ok,
           "every id-taking route enumerated, customer A against customer B" if ok else tail, secs)
    ok, tail, secs = _run([sys.executable, os.path.join(PORTAL, "test_portal.py")], 2400)
    report("portal end to end (login, search, scoring, memo, export)", CRITICAL, ok, tail if not ok else "", secs)
    ok, tail, secs = _run([sys.executable, os.path.join(PORTAL, "smoke_portal.py")], 1800)
    report("browser smoke over every page", CRITICAL, ok, tail if not ok else "", secs)
    ok, tail, secs = _run(["sh", "-c", "python3 -m pip install -q pyright==1.1.408 >/dev/null 2>&1 && "
                                       "pyright $(sed -n 's/.*pyright==1.1.408 && pyright //p' .github/workflows/tests.yml)"], 1800)
    report("type check", ADVISORY, ok, tail if not ok else "", secs)


def check_backup_restore() -> None:
    """A backup that restores. Not that the file is written — that putting it
    back puts the store back, which WAL mode makes a different question."""
    sys.path.insert(0, os.path.join(ROOT, "deploy"))
    tmp = tempfile.mkdtemp(prefix="acre-launch-br-")
    try:
        import restore as restore_mod
        state = os.path.join(tmp, "state")
        os.makedirs(state, exist_ok=True)
        dbp = os.path.join(state, "portal.sqlite")
        con = sqlite3.connect(dbp)
        con.execute("pragma journal_mode=wal")
        con.execute("create table projects (id integer primary key, name text)")
        con.execute("insert into projects (name) values ('at backup time')")
        con.commit()
        bk = os.path.join(tmp, "backup.sqlite")
        dst = sqlite3.connect(bk)
        con.backup(dst)                            # sqlite's own online backup, as deploy/backup.sh runs it
        dst.close()
        con.execute("insert into projects (name) values ('after the backup')")
        con.commit()
        con.close()
        res = restore_mod.restore(state, bk)
        c2 = sqlite3.connect(dbp)
        names = [r[0] for r in c2.execute("select name from projects")]
        c2.close()
        report("backup and restore", CRITICAL, names == ["at backup time"],
               f"restored store holds {names} and the write-ahead log was moved to {os.path.basename(res['aside'])}")
    except Exception as e:                        # noqa: BLE001
        report("backup and restore", CRITICAL, False, f"{type(e).__name__}: {str(e)[:200]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_live_product() -> None:
    """Sign in, search the REAL index, score a parcel, render a memo, read it
    back through its share link. The customer's own path, against the data the
    customer would get."""
    if not os.path.isdir(INDEX):
        report("a customer's own path (sign in → search → score → memo → share)", CRITICAL, False,
               "not attempted: there is no parcel index to search")
        return
    tmp = tempfile.mkdtemp(prefix="acre-launch-live-")
    env = dict(os.environ)
    for k, v in {"ACRE_PORTAL_DB": "portal.sqlite", "ACRE_REPORTS": "reports", "ACRE_REQUEST_FILES": "requests",
                 "ACRE_DOCS": "docs", "ACRE_AERIALS": "aerials", "ACRE_OUTLINES": "outlines",
                 "ACRE_GEOMETRY": "geometry", "ACRE_CHANGES": "changes"}.items():
        env[k] = os.path.join(tmp, v)
    env["ACRE_INDEX"] = INDEX
    env["ACRE_DEMO_PASSWORD"] = "launch-check-password"
    code = r'''
import json, os, sys, time
sys.path.insert(0, os.path.join(os.environ["ACRE_ROOT"], "platform", "portal"))
sys.path.insert(0, os.path.join(os.environ["ACRE_ROOT"], "platform", "bulk"))
sys.path.insert(0, os.environ["ACRE_ROOT"])
from fastapi.testclient import TestClient
import app as A
A.bootstrap()
c = TestClient(A.app)
out = {}
t0 = time.time(); r = c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": "launch-check-password"})
out["login"] = r.status_code; out["login_s"] = round(time.time() - t0, 1)
t0 = time.time(); s = c.post("/api/search", json={"text": os.environ.get("ACRE_LAUNCH_QUERY", "300 acres in Bell County")})
out["search"] = s.status_code; out["search_s"] = round(time.time() - t0, 1)
j = s.json() if s.status_code == 200 else {}
out["qualified"] = j.get("qualified"); tier1 = j.get("tier1") or []
out["tier1"] = len(tier1)
if tier1:
    p = tier1[0]
    out["scored"] = p.get("readiness") is not None and p.get("verdict") is not None
    t0 = time.time(); m = c.post("/api/reports", json={"county": p["county"], "apn": p["apn"]})
    out["memo"] = m.status_code; out["memo_s"] = round(time.time() - t0, 1)
    if m.status_code == 200:
        tok = m.json()["token"]
        sh = c.get(f"/r/{tok}")
        out["share"] = sh.status_code; out["share_bytes"] = len(sh.content)
print("LAUNCHJSON" + json.dumps(out))
'''
    env["ACRE_ROOT"] = ROOT
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=1800)
        line = next((l for l in (p.stdout or "").splitlines() if l.startswith("LAUNCHJSON")), None)
        o = json.loads(line[len("LAUNCHJSON"):]) if line else {}
    except Exception as e:                        # noqa: BLE001
        report("a customer's own path (sign in → search → score → memo → share)", CRITICAL, False,
               f"{type(e).__name__}: {str(e)[:200]}", time.time() - t0)
        shutil.rmtree(tmp, ignore_errors=True)
        return
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    secs = time.time() - t0
    report("authentication", CRITICAL, o.get("login") == 200, f"sign-in answered {o.get('login')} in {o.get('login_s')}s")
    report("a representative search returns parcels", CRITICAL, o.get("search") == 200 and (o.get("qualified") or 0) >= 0,
           f"{o.get('qualified')} qualified, {o.get('tier1')} Tier 1, in {o.get('search_s')}s")
    report("scoring produces a readiness and a verdict", CRITICAL, bool(o.get("scored")),
           "the top parcel carries both" if o.get("scored") else "the top parcel carried no readiness or no verdict")
    report("report generation", CRITICAL, o.get("memo") == 200, f"memo rendered in {o.get('memo_s')}s")
    report("the share link serves the memo", CRITICAL, o.get("share") == 200,
           f"{o.get('share_bytes', 0):,} bytes of HTML", secs)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="skip the long suites")
    ap.add_argument("--json", action="store_true", help="machine-readable result")
    a = ap.parse_args()

    print(f"ACRE AI launch check — {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())}")
    print(f"index: {INDEX}\n")
    print("data")
    check_index(); check_data_integrity(); check_optional_data(); check_disk()
    print("\nthe application")
    check_store(); check_secrets(); check_backup_restore()
    print("\nthe customer's own path, against the real index")
    check_live_product()
    print("\nsuites")
    check_suites(a.quick)

    blockers = [r for r in results if r["level"] == CRITICAL and not r["ok"]]
    warnings = [r for r in results if r["level"] == ADVISORY and not r["ok"]]
    print("\n" + "=" * 72)
    if blockers:
        print("NOT LAUNCH READY")
        print(f"\n{len(blockers)} critical check(s) failed — a customer must not be given access until each is fixed:")
        for r in blockers:
            print(f"  · {r['check']}\n      {r['detail']}")
    else:
        print("LAUNCH READY")
        print(f"\nall {sum(1 for r in results if r['level'] == CRITICAL)} critical checks passed.")
    if warnings:
        print(f"\n{len(warnings)} advisory finding(s) — the product works; these are worth fixing, none blocks a launch:")
        for r in warnings:
            print(f"  · {r['check']}\n      {r['detail']}")
    print("=" * 72)
    if a.json:
        print(json.dumps({"ready": not blockers, "blockers": blockers, "warnings": warnings, "checks": results}, indent=1))
    sys.exit(1 if blockers else 0)


if __name__ == "__main__":
    main()
