#!/usr/bin/env python3
"""
energy_enrich — run every energy pass over every county that touches a play.

    python3 platform/bulk/energy_enrich.py --all

Drives the three tools in the order their dependencies demand:

    play_bulk      which plays a parcel sits over        (no dependency)
    isopach_bulk   pay thickness and depth               (needs plays)
    rrc_wells_bulk wells, status, orphans                (independent)

RESUMABLE, and that is not a convenience. This touches 81 counties and 4.8M
parcels against someone else's map services; a run that cannot be restarted is
a run that must be perfect first time. Each county's completion is recorded, so
a restart costs nothing and a failure isolates to one county.

POLITE BY CONSTRUCTION. The RRC service began returning errors during an
earlier burst of county-level counting, so there is a pause between counties on
top of the per-request pacing inside each tool. This will take hours. That is
the correct speed for a public service that owes us nothing.

WHOLE COUNTIES, NOT LEADS. rrc_wells_bulk is run WITHOUT --leads here: product
#1 asks which mispriced parcels are worth a call, and product #2 asks what is
under every parcel in the play. Different question, different scope.
"""

from __future__ import annotations
import argparse, json, os, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(ROOT, "cad_local", ".energy_enrich.json")
PAUSE = 3.0                      # between counties, on top of per-request pacing

STEPS = [
    ("plays",   [sys.executable, os.path.join(HERE, "play_bulk.py"), "--county"]),
    ("isopach", [sys.executable, os.path.join(HERE, "isopach_bulk.py"), "--county"]),
    ("wells",   [sys.executable, os.path.join(HERE, "rrc_wells_bulk.py"), "--county"]),
]


def load_state() -> dict:
    try:
        with open(STATE) as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def save_state(st: dict) -> None:
    with open(STATE, "w") as fh:
        json.dump(st, fh, indent=1)


# What each step leaves behind in the county's own data. The ledger is a
# CACHE of a fact the parcels already know, and when the two disagree the
# parcels win — a ledger can be deleted, clobbered, or written by a run that
# died before it flushed, and none of that unwrites a measurement.
EVIDENCE = {
    "plays":   b'"parcel.plays"',
    "isopach": b'"parcel.play_thickness_ft"',
    "wells":   b'"parcel.nearest_well_m"',
}


def evidence(county: str) -> set[str]:
    return evidence_at(os.path.join(ROOT, "cad_local", county + ".json"))


def evidence_at(path: str) -> set[str]:
    """Which steps left a mark in a county file.

    Byte scan with early exit rather than json.load: the largest county file
    is 283 MB and there are hundreds of them, so parsing them all to answer
    'did this run' would cost more than re-running the work. A present field
    is decisive; the scan stops as soon as all three are seen.
    """
    want, found, carry = dict(EVIDENCE), set(), b""
    try:
        with open(path, "rb") as fh:
            while want:
                chunk = fh.read(1 << 20)
                if not chunk:
                    break
                buf = carry + chunk
                for name, needle in list(want.items()):
                    if needle in buf:
                        found.add(name)
                        want.pop(name)
                carry = buf[-64:]          # a needle split across the seam
    except OSError:
        return set()
    return found


def fully_done(st: dict, county: str) -> bool:
    """All three steps recorded ok — NOT "nothing recorded says otherwise".
    all() over an empty dict is True, so the vacuous county, the one nobody
    ever touched, used to report as fully enriched."""
    return all(st.get(county, {}).get(n) == "ok" for n, _ in STEPS)


def forget(st: dict, counties: list[str]) -> dict:
    """--redo forgets exactly what was asked for and nothing else. Discarding
    the whole ledger to retry one county is how a nine-minute fix turns into
    re-running the other hundred."""
    for c in counties:
        st.pop(c, None)
    return st


def play_counties() -> list[str]:
    """The counties that intersect a play, from play_bulk's own report — so
    this list and the tagging can never disagree about who is in scope."""
    r = subprocess.run([sys.executable, os.path.join(HERE, "play_bulk.py"), "--counties"],
                       capture_output=True, text=True, timeout=3600)
    out = []
    for line in r.stdout.split("\n"):
        m = re.match(r"^(\S[\S ]*?)\s{2,}([\d,]+)\s{2,}(\S.*)$", line.rstrip())
        if m and "%" in m.group(3):
            out.append(m.group(1).strip())
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--only", help="comma-separated county list instead of all")
    ap.add_argument("--redo", action="store_true", help="ignore recorded completions")
    args = ap.parse_args()

    if args.only:
        counties = [c.strip() for c in args.only.split(",") if c.strip()]
    elif args.all:
        print("resolving play counties...", flush=True)
        counties = play_counties()
    else:
        sys.exit("--all or --only <counties>")
    print(f"{len(counties)} counties in scope\n", flush=True)

    st = load_state()
    if args.redo:
        forget(st, counties)
    t_start = time.time()
    for i, county in enumerate(counties, 1):
        done = st.setdefault(county, {})
        # Fill ledger GAPS from the data, never overwrite a verdict. Absence
        # of evidence is not evidence of absence here: a county with no
        # contoured play finishes isopach having written nothing, and a
        # recorded "failed" sitting next to real evidence is a partial write
        # (wells dropping at 8,000 records), which is not done either.
        for name in evidence(county):
            done.setdefault(name, "ok")
        for name, cmd in STEPS:
            if done.get(name) == "ok":
                continue
            t0 = time.time()
            try:
                r = subprocess.run(cmd + [county], capture_output=True,
                                   text=True, timeout=5400)
                tail = (r.stdout or "").strip().split("\n")
                # a tool that finds nothing to do is DONE, not failed: a county
                # with no contoured play legitimately has no thickness
                ok = r.returncode == 0 or "nothing to measure" in (r.stdout + r.stderr)
                # ...but exit 0 is not the same as PRODUCED SOMETHING. Karnes
                # tagged 0 of 12,396 parcels with a play — it was still in Web
                # Mercator at the time — exited 0, was recorded "ok", and the
                # state file then blocked the re-run that would have fixed it
                # once the coordinates were repaired. A step that finds nothing
                # where nothing is implausible must not be cached as done.
                if name == "plays" and re.search(r"\b0 of [\d,]+ parcels", r.stdout or ""):
                    ok = False
                    r = subprocess.CompletedProcess(r.args, 1, r.stdout,
                                                    "tagged 0 parcels — not cached as done")
                done[name] = "ok" if ok else "failed"
                note = tail[-1][:88] if tail and tail[-1] else (r.stderr or "")[-88:]
            except subprocess.TimeoutExpired:
                done[name] = "timeout"
                note = "timed out"
            print(f"[{i:>3}/{len(counties)}] {county:<16}{name:<9}"
                  f"{done[name]:<8}{time.time()-t0:>6.0f}s  {note}", flush=True)
            save_state(st)
        # Flush per COUNTY too, not only per step. A county whose steps were
        # all promoted from evidence runs no step, so the step-level flush
        # never fires — Zavala, last alphabetically, was counted complete in
        # the summary and was absent from the ledger on disk, because nothing
        # ran after its entry was created.
        save_state(st)
        time.sleep(PAUSE)

    # Complete means all three steps recorded ok, not "nothing recorded says
    # otherwise": all() over an empty dict is True, so the vacuous county —
    # never touched, no verdicts at all — used to report as fully enriched.
    done_all = [c for c in counties if fully_done(st, c)]
    print(f"\n{len(done_all)} of {len(counties)} counties fully enriched "
          f"in {(time.time()-t_start)/60:.0f} min")
    bad = [c for c in counties if c not in done_all]
    if bad:
        print(f"incomplete ({len(bad)}): " + ", ".join(sorted(bad)[:12]))


if __name__ == "__main__":
    main()
