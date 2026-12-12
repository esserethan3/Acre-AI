"""python -m pipeline <fips> status|plan|run|coverage [--from STAGE] [--only STAGE] [--dry-run]  (see __init__)."""
import argparse, datetime, os, shlex, subprocess, sys, time

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.dirname(HERE)
ROOT = os.path.dirname(DB)
CONTAINER = os.environ.get("PERMIAN_DB_CONTAINER", "permian-db")
PGUSER, PGDB = os.environ.get("PGUSER", "permian"), os.environ.get("PGDATABASE", "permian")

RUN_TABLE = """CREATE TABLE IF NOT EXISTS pipeline_run (
    id bigserial PRIMARY KEY, county_fips char(5) NOT NULL, stage text NOT NULL, status text NOT NULL,
    started timestamptz NOT NULL DEFAULT now(), finished timestamptz, seconds numeric,
    check_value numeric, message text, log_file text)"""


def load_cfg(fips):
    stages = yaml.safe_load(open(os.path.join(HERE, "stages.yaml"), encoding="utf-8"))["stages"]
    path = os.path.join(HERE, "counties", "%s.yaml" % fips)
    if not os.path.exists(path):
        sys.exit("No manifest %s. Copy counties/48317.yaml and fill in the county's sources." % path)
    county = yaml.safe_load(open(path, encoding="utf-8"))
    county.setdefault("fips", fips)
    return stages, county


def fill(text, county):
    vals = dict(county, py=sys.executable, db=DB, root=ROOT)
    return text.format(**{k: (v if not isinstance(v, list) else ",".join(map(str, v))) for k, v in vals.items()})


def psql_file(rel, fips, log):
    cmd = ["docker", "exec", "-i", CONTAINER, "psql", "-U", PGUSER, "-d", PGDB, "-v", "ON_ERROR_STOP=1",
           "-v", "county=%s" % fips, "-f", "/schema/" + rel.replace("\\", "/")]
    return run_cmd(cmd, log)


def psql_value(sql):
    cmd = ["docker", "exec", "-i", CONTAINER, "psql", "-U", PGUSER, "-d", PGDB, "-tAq", "-c", sql]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        return None, "docker not found (run this on the PC that hosts the database)"
    if r.returncode != 0:
        return None, r.stderr.strip()[:300]
    out = r.stdout.strip().splitlines()
    return (out[-1] if out else None), None


def run_cmd(cmd, log):
    with open(log, "a", encoding="utf-8") as fh:
        fh.write("\n$ %s\n" % (cmd if isinstance(cmd, str) else " ".join(cmd)))
        fh.flush()
        r = subprocess.run(cmd, cwd=DB, stdout=fh, stderr=subprocess.STDOUT, shell=isinstance(cmd, str))
    return r.returncode


def record(fips, stage, status, started, check, msg, log):
    sql = ("INSERT INTO pipeline_run (county_fips, stage, status, started, finished, seconds, check_value, message, log_file) "
           "VALUES ('%s', '%s', '%s', to_timestamp(%f), now(), %f, %s, %s, %s)" % (
               fips, stage, status, started, time.time() - started,
               check if check not in (None, "") else "NULL",
               "'" + (msg or "").replace("'", "''")[:500] + "'", "'" + log.replace("'", "''") + "'"))
    psql_value(sql)


def run_stage(st, county, dry):
    fips = county["fips"]
    log = os.path.join(HERE, "logs", "%s_%s_%s.log" % (fips, st["name"], datetime.datetime.now().strftime("%Y%m%d_%H%M%S")))
    print("== %-15s %s" % (st["name"], st.get("about", "")))
    for q in st.get("needs", []):
        v, err = psql_value(fill(q, county))
        if err or not v or v == "0":
            print("   skipped: input missing (%s)" % fill(q, county))
            if not dry:
                record(fips, st["name"], "missing_input", time.time(), None, fill(q, county), log)
            return "missing_input"
    cmds = []
    if st["kind"] == "sql":
        cmds = ["SQL " + st["file"]]
    elif st["kind"] in ("py", "docker"):
        cmds = st.get("cmd", [])
    if dry:
        for c in cmds:
            print("   would run: " + fill(c, county))
        return "planned"
    started, rc = time.time(), 0
    for c in cmds:
        c = fill(c, county)
        rc = psql_file(c[4:].strip(), fips, log) if c.startswith("SQL ") else run_cmd(c, log)
        if rc != 0:
            break
    check = None
    if st.get("check"):
        check, _ = psql_value(fill(st["check"], county))
    status = "ok" if rc == 0 else ("started" if st["kind"] == "docker" else "failed")
    record(fips, st["name"], status, started, check, None if rc == 0 else "exit %s, see log" % rc, log)
    print("   %s in %.0fs; check = %s; log %s" % (status, time.time() - started, check, os.path.relpath(log, DB)))
    return status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fips")
    ap.add_argument("action", choices=["status", "plan", "run", "coverage"])
    ap.add_argument("--from", dest="start")
    ap.add_argument("--only")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--include-skipped", action="store_true", help="also run stages the manifest lists under skip")
    a = ap.parse_args()
    stages, county = load_cfg(a.fips)
    psql_value(RUN_TABLE)
    skip = set(county.get("skip", []))
    if a.action == "status":
        for st in stages:
            v, _ = psql_value("SELECT status || ' ' || to_char(finished, 'YYYY-MM-DD HH24:MI') || ' check=' || coalesce(check_value::text, '-') "
                              "FROM pipeline_run WHERE county_fips = '%s' AND stage = '%s' ORDER BY id DESC LIMIT 1" % (a.fips, st["name"]))
            now, _ = psql_value(fill(st["check"], county)) if st.get("check") else (None, None)
            print("%-15s %-34s now=%s%s" % (st["name"], v or "never run", now, "  (skipped in manifest)" if st["name"] in skip else ""))
        return
    if a.action == "coverage":
        v, err = psql_value("SELECT count(*) || ' tracts; completeness avg ' || round(avg(completeness)) || '%%; ' || "
                            "count(*) FILTER (WHERE completeness >= 80) || ' at 80%%+' FROM tract_coverage WHERE county_fips = '%s'" % a.fips)
        print(v or err)
        return
    names = [s["name"] for s in stages]
    todo = stages
    if a.only:
        todo = [s for s in stages if s["name"] == a.only]
    elif a.start:
        todo = stages[names.index(a.start):]
    for st in todo:
        if st["name"] in skip and not a.include_skipped and not a.only:
            print("== %-15s skipped (manifest)" % st["name"])
            continue
        res = run_stage(st, county, a.action == "plan" or a.dry_run)
        if res == "failed" and not st.get("optional"):
            print("Stopped at %s. Fix it and resume with: python -m pipeline %s run --from %s" % (st["name"], a.fips, st["name"]))
            sys.exit(1)


if __name__ == "__main__":
    main()
