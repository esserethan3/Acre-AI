#!/usr/bin/env python3
"""
monitor — continuous monitoring: every saved search with monitoring on is
re-run, and a parcel that enters or leaves its Tier 1 becomes an alert; every
site still live in a pipeline is re-scored against its project's target, and
a verdict change or a readiness move of five points or more becomes an alert
(the queue, the roll, a funded project or a new pass under it moved).

    python3 platform/portal/monitor.py --once            # one pass over every workspace
    python3 platform/portal/monitor.py --every 6h        # loop (6h, 90m, 1d)
    python3 platform/portal/monitor.py --status          # what is monitored and when it last ran

Runs beside the portal (the same SQLite file; WAL lets both write). A cron
line for the once-a-day case is in platform/RUN.md.
"""
from __future__ import annotations
import argparse, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ACRE_PORTAL_MONITOR", "1")
import app as A                                                   # noqa: E402
import db                                                         # noqa: E402
import readiness as rd                                            # noqa: E402

MOVE = 5.0            # readiness points that count as a change
LIVE = ("identified", "viewed", "contacted", "interested", "loi", "diligence")


def run_searches() -> dict:
    n_run = n_alerts = 0
    for s in A.q("select s.*, w.default_use, w.default_load_mw, w.default_water_afy, w.name as ws_name from saved_searches s join workspaces w on w.id=s.workspace_id where s.monitor=1"):
        ws = {"default_use": s["default_use"], "default_load_mw": s["default_load_mw"], "default_water_afy": s["default_water_afy"], "name": s["ws_name"]}
        try:
            f = A.run_search(s["text"], ws, project_id=s.get("project_id"))
        except Exception as e:                                   # one bad profile must not stop the rest
            print(f"  search {s['id']} ({s['name']}): {e}", file=sys.stderr)
            continue
        n_alerts += A.record_run(s, f, None); n_run += 1
        print(f"  {s['ws_name']:<20} {s['name'][:40]:<40} {f['qualified']:>6,} qualified  {len(f['tier1']):>2} Tier 1")
    return {"searches": n_run, "alerts": n_alerts}


def rescore_sites() -> dict:
    n = n_alerts = 0
    for s in A.q("select s.*, p.target_json, p.name as project from sites s left join projects p on p.id=s.project_id where s.stage in (%s)" % ",".join("'%s'" % x for x in LIVE)):
        target = db.loads(s.get("target_json")) or dict(rd.TARGETS["data_center"], use="data_center")
        rec = A.index_row(s["county"], s["apn"])
        if rec is None:
            continue
        A.overlay(rec, s["workspace_id"], rec["parcel.county"], s["apn"])          # the verified answers, the measurement, the room's findings
        r = rd.readiness(rec, target); n += 1
        old_r, old_v = s.get("readiness"), s.get("verdict")
        moved = (r["readiness"] is not None and old_r is not None and abs(r["readiness"] - old_r) >= MOVE) or (r["verdict"] != old_v)
        if moved:
            text = (f"{s['county']} {s['apn']} in “{s['project'] or 'saved sites'}”: readiness {old_r:.0f} → {r['readiness']:.0f}, {old_v} → {r['verdict']}"
                    + (" — " + "; ".join(r["reasons"][:2]) if r["reasons"] else ""))
            A.x("insert into alerts (workspace_id, site_id, at, kind, text, data_json) values (?,?,?,?,?,?)",
                (s["workspace_id"], s["id"], time.time(), "site_changed", text, json.dumps({"county": s["county"], "apn": s["apn"], "readiness": r["readiness"], "verdict": r["verdict"]})))
            A.x("insert into site_events (site_id, at, kind, text) values (?,?,?,?)", (s["id"], time.time(), "rescored", text))
            snap = db.loads(s.get("snapshot_json")) or {}
            snap.update({"readiness": r["readiness"], "verdict": r["verdict"], "reasons": r["reasons"], "components": r["components"], "coverage": r["coverage"],
                         "highlights": r["facts"][:6], "penalties": r["penalties"][:4], "as_of": time.strftime("%Y-%m-%d")})
            A.x("update sites set readiness=?, verdict=?, updated=?, snapshot_json=? where id=?", (r["readiness"], r["verdict"], time.time(), json.dumps(snap), s["id"]))
            n_alerts += 1
    return {"sites": n, "alerts": n_alerts}


def due_tasks(within_days: float = 2.0) -> dict:
    """An acquisition deadline within two days, or past, becomes an alert once."""
    n = 0
    for t in A.q("select t.*, s.project_id from tasks t left join sites s on s.id=t.site_id where t.done_at is null and t.alerted=0 and t.due_at is not null and t.due_at <= ?", (time.time() + within_days * 86400,)):
        late = t["due_at"] < time.time()
        A.x("insert into alerts (workspace_id, site_id, at, kind, text, data_json) values (?,?,?,?,?,?)",
            (t["workspace_id"], t["site_id"], time.time(), "deadline", f"{'Overdue' if late else 'Due'} {time.strftime('%Y-%m-%d', time.gmtime(t['due_at']))}: {t['title']} — {t['county']} {t['apn']}",
             json.dumps({"task_id": t["id"], "county": t["county"], "apn": t["apn"], "due_at": t["due_at"], "overdue": late})))
        A.x("update tasks set alerted=1 where id=?", (t["id"],)); n += 1
    return {"alerts": n}


def once() -> dict:
    t0 = time.time()
    a = run_searches(); b = rescore_sites(); c = due_tasks()
    out = {"at": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.time() - t0), **{"search_" + k: v for k, v in a.items()}, **{"site_" + k: v for k, v in b.items()}, "task_alerts": c["alerts"]}
    A.x("insert into activity (workspace_id, at, text) values (?,?,?)", (0, time.time(), "monitor: " + json.dumps(out)))
    return out


def _seconds(s: str) -> int:
    unit = s[-1]; n = float(s[:-1]) if unit in "smhd" else float(s)
    return int(n * {"s": 1, "m": 60, "h": 3600, "d": 86400}.get(unit, 1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true"); ap.add_argument("--every", help="loop with this interval (e.g. 6h, 90m, 1d)"); ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    if a.status:
        for s in A.q("select s.name, s.text, s.last_run, s.last_counts_json, w.name as ws from saved_searches s join workspaces w on w.id=s.workspace_id where s.monitor=1 order by w.name, s.name"):
            c = db.loads(s["last_counts_json"]) or {}
            print(f"{s['ws']:<20} {s['name'][:44]:<44} last {time.strftime('%Y-%m-%d %H:%M', time.localtime(s['last_run'])) if s['last_run'] else 'never':<17} {c.get('qualified', '—'):>6} qualified {c.get('tier1', '—'):>3} Tier 1")
        live = A.q1("select count(*) as n from sites where stage in (%s)" % ",".join("'%s'" % x for x in LIVE))
        last = A.q1("select at, text from activity where workspace_id=0 and text like 'monitor:%' order by at desc limit 1")
        print(f"{live['n'] if live else 0} live sites watched; last pass: {last['text'][9:] if last else 'never'}")
        return
    if not a.once and not a.every:
        ap.error("--once, --every INTERVAL or --status")
    while True:
        print(time.strftime("%Y-%m-%d %H:%M"), "monitor pass", flush=True)
        print("  ", once(), flush=True)
        if not a.every:
            break
        time.sleep(_seconds(a.every))


if __name__ == "__main__":
    main()
