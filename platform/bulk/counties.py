#!/usr/bin/env python3
"""
counties — the roster, and what is actually on disk beside it.

    from counties import ROSTER, discover
    real, strangers, missing = discover(cad_dir, ".value_screen.json")

WHY THIS EXISTS. Two tools discover counties by globbing cad_local and reading
a filename. Both were wrong, in the two ways a glob is always wrong, and
neither said so.

A STRANGER GOT IN. value_screen --all takes any <Name>.json with exactly one
dot. The comment above that glob records the previous fix — "an allowlist,
because every new derived file broke the old blocklist by becoming a fake
county name" — but a shape is not an allowlist. cad_local/lead_history.json is
a ledger with exactly one dot, so it was screened as a county, wrote
lead_history.value_screen.json, and export_leads --all put a county called
"lead_history" in the product map's dropdown. It carried zero leads, which is
why nobody noticed: the number was right and the county did not exist.

A REAL COUNTY WENT MISSING. The inverse error is the expensive one and a glob
cannot detect it at all. Texas has 254 counties; cad_local holds 253 plus the
stranger, and DONLEY has no parcel file at all. It has been absent since the
statewide pull, through every --all run of every tool, and nothing anywhere
counted to 254 and noticed. A glob reports what is present; it has nothing to
say about what should be.

So: one roster, derived from the FIPS table the map already ships (not copied —
a second list is a list that drifts), and a discover() that returns BOTH
differences. Callers are expected to print the missing ones. An absent county
is a gap in coverage, and a gap nobody prints is a gap nobody fixes.
"""

from __future__ import annotations
import glob, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_tx_map import FIPS_NAME                          # noqa: E402

#: Every Texas county, spelled the way the rest of the platform spells it.
ROSTER: frozenset[str] = frozenset(FIPS_NAME.values())
assert len(ROSTER) == 254, f"roster is {len(ROSTER)}, not 254"


def discover(cad_dir: str, suffix: str = ".json") -> tuple[list[str], list[str], list[str]]:
    """(counties found, files that are not counties, counties with no file).

    `suffix` is matched exactly, so ".json" finds Travis.json and not
    Travis.vet.json, and ".value_screen.json" finds only screen output.

    All three lists are sorted and all three are returned. The third one is the
    reason this function exists.
    """
    found, strangers = [], []
    for p in glob.glob(os.path.join(cad_dir, "*" + suffix)):
        name = os.path.basename(p)[: -len(suffix)]
        if name in ROSTER:
            found.append(name)
        elif "." not in name:
            # A stranger worth naming: a bare filename pretending to be a
            # county, like lead_history. A leftover dot means the glob caught a
            # DERIVED file of some county (Travis.vet.json under "*.json"), and
            # listing forty of those every run would bury the one that matters.
            strangers.append(name)
    return sorted(found), sorted(strangers), sorted(ROSTER - set(found))


def report(cad_dir: str, suffix: str, label: str) -> list[str]:
    """discover(), print what is wrong, return the counties to work on."""
    found, strangers, missing = discover(cad_dir, suffix)
    if strangers:
        print(f"  ignoring {len(strangers)} non-county file(s) matching "
              f"*{suffix}: {', '.join(strangers)}")
    if missing:
        shown = ", ".join(missing[:12]) + ("..." if len(missing) > 12 else "")
        print(f"  {len(missing)} of 254 counties have no {label}: {shown}")
    return found


def selftest() -> int:
    fails = []

    def check(cond, msg):
        print(f"  {'ok  ' if cond else 'FAIL'}  {msg}")
        if not cond:
            fails.append(msg)

    check(len(ROSTER) == 254, "the roster is all 254 Texas counties")
    check("Donley" in ROSTER and "McLennan" in ROSTER and "DeWitt" in ROSTER,
          "including the ones that go missing and the ones .title() mangles")
    check("lead_history" not in ROSTER, "a ledger filename is not a county")

    import tempfile
    with tempfile.TemporaryDirectory() as d:
        for n in ("Travis", "Hays", "lead_history"):
            open(os.path.join(d, n + ".json"), "w").close()
        open(os.path.join(d, "Travis.vet.json"), "w").close()
        found, strangers, missing = discover(d, ".json")
        check(found == ["Hays", "Travis"],
              "only real counties come back — and Travis.vet.json is not "
              "'Travis.vet', because the suffix is matched exactly")
        check(strangers == ["lead_history"],
              "the stranger is RETURNED, not silently dropped: a caller that "
              "wants to complain about it can")
        check(len(missing) == 252 and "Donley" in missing,
              "and every county with no file is named — the error a glob "
              "cannot make")
    print()
    if fails:
        print(f"{len(fails)} FAILED")
        return 1
    print("all county roster tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(selftest())
