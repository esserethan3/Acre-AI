#!/usr/bin/env python3
"""
monitor — continuous monitoring: every saved search with monitoring on is
re-run, and a parcel that enters or leaves its Tier 1 becomes an alert; every
site still live in a pipeline is re-scored against its project's target, and
a verdict change or a readiness move of five points or more becomes an alert
(the queue, the roll, a funded project or a new pass under it moved). Every alert
is also delivered to the workspace's webhook endpoints (hooks.py) before the pass ends,
and once a day the day's changes go out as one digest event (digest.py).

    python3 platform/portal/monitor.py --once            # one pass over every workspace
    python3 platform/portal/monitor.py --every 6h        # loop (6h, 90m, 1d)
    python3 platform/portal/monitor.py --status          # what is monitored and when it last ran

Beside a portal in a presentation it is started with the same ACRE_PRESENTATION (present.py): a saved search keeps a
last run for each apart, and a pass re-runs them for the one it was started for. A pass of the other is said on the
Data page and over the saved searches.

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
import hooks                                                      # noqa: E402
import digest                                                     # noqa: E402
import texasday                                                   # noqa: E402

MOVE = 5.0            # readiness points that count as a change
LIVE = ("identified", "viewed", "contacted", "interested", "loi", "diligence")


def run_searches() -> dict:
    n_run = n_alerts = 0
    A._search_cache.clear()                 # never by the answer that an earlier pass kept
    for s in A.q("select s.*, w.default_use, w.default_load_mw, w.default_water_afy, w.name as ws_name from saved_searches s join workspaces w on w.id=s.workspace_id where s.monitor=1"):
        ws = {"default_use": s["default_use"], "default_load_mw": s["default_load_mw"], "default_water_afy": s["default_water_afy"], "name": s["ws_name"]}
        try:
            # inside the map area it was saved with, as the page's Run screens it (until 2026-12-26 a pass left the
            # area out, and told of every tract outside it as new)
            f = A.run_search(s["text"], ws, project_id=s.get("project_id"), area=db.loads(s.get("area_json")))
        except Exception as e:                                   # one bad profile must not stop the rest
            print(f"  search {s['id']} ({s['name']}): {e}", file=sys.stderr)
            continue
        n_alerts += A.record_run(s, f, None); n_run += 1
        found = (f"{f['matched']:>6,} meet it  {f['listed']:>6,} listed" if A.present.ON else
                 f"{f['qualified']:>6,} qualified  {len(f['tier1']):>2} Tier 1")
        print(f"  {s['ws_name']:<20} {s['name'][:40]:<40} {found}")
    return {"searches": n_run, "alerts": n_alerts}


def rescore_sites() -> dict:
    """Every workspace's live sites, through the same re-score the project page runs on demand."""
    out = A.rescore_live()
    return {"sites": out["sites"], "alerts": out["alerts"] + out["gone"], "papers_read_again": out["papers_read_again"]}


def due_tasks(within_days: float = 2.0) -> dict:
    """An acquisition deadline within two days, or past, becomes an alert once."""
    n = 0
    for t in A.q("select t.*, s.project_id from tasks t left join sites s on s.id=t.site_id where t.done_at is null and t.alerted=0 and t.due_at is not null and t.due_at <= ?", (time.time() + within_days * 86400,)):
        late = t["due_at"] < texasday.midnight()
        A.alert(t["workspace_id"], "deadline", f"{'Overdue' if late else 'Due'} {texasday.day(t['due_at'])}: {t['title']} — {t['county']} {t['apn']}",
                {"task_id": t["id"], "county": t["county"], "apn": t["apn"], "due_at": t["due_at"], "overdue": late}, site_id=t["site_id"])
        A.x("update tasks set alerted=1 where id=?", (t["id"],)); n += 1
    return {"alerts": n}


def county_rules_watch() -> dict:
    """A county answering the question that has been open about it — its own subdivision or septic
    order read at last, or a figure in it changed — is news to everyone holding land there. Each
    pass fingerprints the rules of every county a live pipeline touches and compares that with what
    was last seen; a change becomes an alert on each of that workspace's sites in the county. The
    first pass records and says nothing, because a county cannot have changed before it was seen."""
    seen = {r["county"]: r for r in A.q("select * from county_rules_seen")}
    rows = A.q("select distinct s.county, s.workspace_id from sites s left join projects p on p.id=s.project_id "
               "where s.stage not in ('rejected', 'closed') and coalesce(p.archived, 0) = 0 and s.county is not null")
    followed = A.q("select county, workspace_id, user_id from county_watch")     # a county followed before a site is held there
    counties = sorted({r["county"] for r in rows} | {r["county"] for r in followed})
    n_new = n_changed = n_alerts = 0
    for county in counties:
        fp = A.county_rules_fingerprint(county)
        was = seen.get(county)
        if was is None:
            A.x("insert or replace into county_rules_seen (county, fingerprint, standing, at) values (?,?,?,?)",
                (county, fp["print"], fp["standing"], time.time()))
            n_new += 1
            continue
        if was["fingerprint"] == fp["print"]:
            continue
        n_changed += 1
        old_st, new_st = was["standing"], fp["standing"]
        moved = (f"read from the county's own order" if new_st == "own" and old_st != "own"
                 # "floor" is a county that was read (county_rules_flag); "assumed" is one that nobody has read
                 else "were read, and set no lot size above the State's minimum" if new_st == "floor" != old_st
                 else "no longer read from the county's own order" if old_st == "own" and new_st != "own"
                 else "changed")
        mins = ", ".join(fp["said"]) or "no lot minimum"
        mins += "".join(f"; a new lot's well {ac:g} acres by the {district}" for district, ac, _ in fp["wells"])
        text = f"{county} County's rules {moved}: {mins} ({fp['verified']} of {fp['nodes']} cited nodes verified)"
        data = {"county": county, "was": {"standing": old_st},
                "now": {"standing": new_st, "lot": fp["lot"], "wells": fp["wells"], "nodes": fp["nodes"], "verified": fp["verified"]}}
        told = set()
        for ws_id in sorted({r["workspace_id"] for r in rows if r["county"] == county}):
            for site in A.q("select s.id from sites s left join projects p on p.id=s.project_id where s.workspace_id=? and s.county=? "
                            "and s.stage not in ('rejected', 'closed') and coalesce(p.archived, 0) = 0", (ws_id, county)):
                A.alert(ws_id, "rules", text, data, site_id=site["id"])
                n_alerts += 1
            told.add(ws_id)
        # a follower with no site in the county hears it as an alert of their own
        for f in [r for r in followed if r["county"] == county]:
            if f["workspace_id"] in told:
                continue
            A.alert(f["workspace_id"], "rules", text, dict(data, followed=True), user_id=f["user_id"])
            n_alerts += 1
        A.x("insert or replace into county_rules_seen (county, fingerprint, standing, at) values (?,?,?,?)",
            (county, fp["print"], fp["standing"], time.time()))
        print(f"  {county:<14} rules {moved}")
    return {"counties": len(counties), "first_seen": n_new, "changed": n_changed, "alerts": n_alerts}


DIGEST_EVERY = 23 * 3600   # a workspace's daily digest goes out once a day, whichever pass crosses the line


def daily_digest() -> dict:
    """Once a day per workspace with an endpoint that takes digest events: the day's changes as one event (a quiet day posts nothing)."""
    n = 0
    for w in A.q("select id, name, digest_at from workspaces"):
        if w.get("digest_at") and time.time() - w["digest_at"] < DIGEST_EVERY:
            continue
        kinds = [json.loads(h["kinds_json"] or "[]") for h in A.q("select kinds_json from webhooks where workspace_id=? and active=1", (w["id"],))]
        A.x("update workspaces set digest_at=? where id=?", (time.time(), w["id"]))
        if not any(not k or "digest" in k for k in kinds):
            continue
        d = digest.build(A.q, w["id"], days=1.0)
        if d["quiet"]:
            continue
        hooks.dispatch(w["id"], "digest", {"alert_id": None, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "text": f"Acre digest for {w['name']}: {d['headline']}", "data": d, "site": None, "search": None})
        n += 1
    return {"posted": n}


def once() -> dict:
    t0 = time.time()
    a = run_searches(); b = rescore_sites(); c = due_tasks(); r = county_rules_watch(); g = daily_digest()
    papers = b.pop("papers_read_again")
    drained = hooks.flush(60)                                       # every alert's webhook deliveries are attempted before the pass is written up
    out = {"at": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.time() - t0), **{"search_" + k: v for k, v in a.items()}, **{"site_" + k: v for k, v in b.items()}, "task_alerts": c["alerts"], "rules_counties": r["counties"], "rules_changed": r["changed"], "rules_alerts": r["alerts"],
           "digests": g["posted"], "webhooks_pending": 0 if drained else hooks.pending(),
           "papers_read_again": papers,
           "presentation": A.present.MODE}                              # the portal it was started for (monitor_status)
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
        at, counts, _ = A._run_cols()
        for s in A.q(f"select s.name, s.text, s.{at} as last_run, s.{counts} as last_counts_json, w.name as ws "
                     "from saved_searches s join workspaces w on w.id=s.workspace_id where s.monitor=1 "
                     "order by w.name, s.name"):
            c = db.loads(s["last_counts_json"]) or {}
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(s["last_run"])) if s["last_run"] else "never"
            found = (f"{c.get('matched', '—'):>6} meet it {c.get('listed', '—'):>6} listed" if A.present.ON else
                     f"{c.get('qualified', '—'):>6} qualified {c.get('tier1', '—'):>3} Tier 1")
            print(f"{s['ws']:<20} {s['name'][:44]:<44} last {when:<17} {found}")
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
    # Every write is committed and the deliveries have been waited for. The thread that warms the index (app.py) can
    # still be reading, and an exit through the interpreter then ended in an abort: leave without it
    sys.stdout.flush(); sys.stderr.flush()
    os._exit(0)
