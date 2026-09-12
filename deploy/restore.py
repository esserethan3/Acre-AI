#!/usr/bin/env python3
"""Put a night's store (and its reports) back, correctly.

WHY THIS IS A PROGRAM AND NOT A `cp`. The portal's store runs in WAL mode, so
at any moment its rows live in TWO files: portal.sqlite and portal.sqlite-wal
(plus portal.sqlite-shm, the shared-memory index). A portal that was killed
rather than asked to stop leaves almost everything in the log — measured on a
real stop here, 4 KB in the store and 931 KB in the log beside it.

Copy a good backup over portal.sqlite and leave that log in place, and SQLite
replays the log on the next open: the rows you meant to roll back come straight
back and the restore silently un-restores itself. It was measured doing exactly
that — a project created after the backup survived its own restore. Worse is
possible: a log belonging to one database applied to another is how a store
gets corrupted rather than merely wrong.

So the store and BOTH sidecars move aside together, the backup goes in alone,
and it is checked before anything is allowed to open it. Nothing is deleted:
everything displaced goes to <state>/superseded/<stamp>/ and the last line says
how to put it back.

    python3 deploy/restore.py --state /state \\
        --db backups/portal-20260912-0300.sqlite \\
        --reports backups/reports-20260912-0300.tgz

The writers must be stopped first — deploy/restore.sh does that and then runs
this inside the portal image, where /state is the named volume.
"""
from __future__ import annotations
import argparse, os, shutil, sqlite3, sys, tarfile, time

SIDECARS = ("portal.sqlite", "portal.sqlite-wal", "portal.sqlite-shm")
COUNTED = ("workspaces", "users", "projects", "sites", "reports")


def restore(state: str, db: str, reports: str | None = None, stamp: str | None = None) -> dict:
    stamp = stamp or time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    with open(db, "rb") as fh:
        if fh.read(16) != b"SQLite format 3\x00":
            raise SystemExit(f"{db} is not a SQLite database")
    aside = os.path.join(state, "superseded", stamp)
    os.makedirs(aside, exist_ok=True)
    moved: list = []

    # 1. the store and both sidecars move together. Leaving -wal behind is the
    #    bug this exists to prevent, so it is neither optional nor conditional.
    for name in SIDECARS:
        src = os.path.join(state, name)
        if os.path.exists(src):
            os.replace(src, os.path.join(aside, name))
            moved.append(name)

    # 2. the backup goes in alone
    shutil.copyfile(db, os.path.join(state, "portal.sqlite"))

    # 3. and is checked BEFORE anything is allowed to write to it
    con = sqlite3.connect(os.path.join(state, "portal.sqlite"))
    ok = con.execute("pragma integrity_check").fetchone()[0]
    if ok != "ok":
        con.close()
        raise SystemExit(f"the restored store fails integrity_check: {ok}\n"
                         f"nothing was deleted — {aside} still holds what was there")
    counts = {}
    for t in COUNTED:
        try:
            counts[t] = con.execute(f"select count(*) from {t}").fetchone()[0]
        except sqlite3.Error:
            pass
    con.close()

    # 4. the reports archive, if one was named. Same rule: what it replaces is
    #    moved aside, never removed.
    tops: list = []
    if reports:
        with tarfile.open(reports) as tf:
            tops = sorted({m.name.split("/")[0] for m in tf.getmembers() if m.name.strip("./")})
            for top in tops:
                cur = os.path.join(state, top)
                if os.path.exists(cur):
                    os.replace(cur, os.path.join(aside, top))
                    moved.append(top)
            tf.extractall(state)
    return {"stamp": stamp, "aside": aside, "moved": moved, "counts": counts, "restored": tops}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--state", default=os.environ.get("ACRE_STATE") or "/state")
    ap.add_argument("--db", required=True, help="a portal-*.sqlite written by deploy/backup.sh")
    ap.add_argument("--reports", help="the reports-*.tgz taken with it")
    a = ap.parse_args()
    r = restore(a.state, a.db, a.reports)
    for name in r["moved"]:
        print(f"  aside: {name}")
    print("  integrity_check: ok — " + ", ".join(f"{v:,} {k}" for k, v in r["counts"].items()))
    if r["restored"]:
        print("  restored from the archive: " + ", ".join(r["restored"]))
    print(f"  everything displaced is in {r['aside']} — nothing was deleted")


if __name__ == "__main__":
    main()
