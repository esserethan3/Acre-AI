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

    st = load_state() if not args.redo else {}
    t_start = time.time()
    for i, county in enumerate(counties, 1):
        done = st.setdefault(county, {})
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
        time.sleep(PAUSE)

    ok = sum(1 for c in st.values() if all(v == "ok" for v in c.values()))
    print(f"\n{ok} of {len(counties)} counties fully enriched "
          f"in {(time.time()-t_start)/60:.0f} min")
    bad = {c: v for c, v in st.items() if any(x != "ok" for x in v.values())}
    if bad:
        print(f"incomplete ({len(bad)}): " + ", ".join(sorted(bad)[:12]))


if __name__ == "__main__":
    main()
