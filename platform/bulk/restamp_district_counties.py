#!/usr/bin/env python3
"""Restamp the county lists the district stores copied from the GCD directory when they were built.

WHY. Six stores keep, on each district's record, the counties the directory gave that district when the store's crawl
ran: district_rule_docs.json copied them from gcd_directory.json, and the passages, fee, fee-schedule and register
stores copied them on from there. The copies were never refreshed, most of them predate TCEQ's boundary layer of
2026-11-06, and all of them carry the directory's old floor of about a tenth of a square mile, which an edge digitised
twice clears easily. On 2026-11-10 every copy held counties the program's own rule rejects (gcd_counties.json: 0.5% of
the district's area or 5 km2) and none lacked one the rule keeps. The county coverage counts the fee and schedule
stores' copies, so those columns counted counties a district only grazes.

WHAT. Only the `counties` field of each district's record is rewritten, from the directory, which takes the verdict
(build_gcd_directory.py --recount); everything else stays as its builder wrote it. Each store is written back in the
exact format its builder uses: the unchanged document is serialised under each known writer's settings and the one that
reproduces the file byte for byte is used; a store none of them reproduces is refused. A store naming a district the
directory does not carry is refused too.

    python3 platform/bulk/restamp_district_counties.py           # rewrite the copies
    python3 platform/bulk/restamp_district_counties.py --check   # exit 1 if any copy differs from the directory
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
WATER = os.path.join(ROOT, "data", "water")
DIRECTORY = os.path.join(WATER, "gcd_directory.json")
STORES = ("district_rule_docs.json", "district_rule_passages.json", "district_fee_docs.json", "district_fees.json",
          "district_fee_schedules.json", "district_permit_registers.json")
# the writers the stores' builders use: storeio.write_json (compact, or indent=1 and sorted keys) and a plain json.dump
WRITERS: tuple[tuple[str, dict[str, Any]], ...] = (("storeio compact", dict(separators=(",", ":"))),
           ("storeio indent=1 sorted", dict(indent=1, sort_keys=True, separators=(",", ":"))),
           ("json.dump indent=1", dict(indent=1, ensure_ascii=False)),
           ("json.dump compact, sorted", dict(separators=(",", ":"), sort_keys=True)))


def directory_counties(path: str = DIRECTORY) -> dict[str, list[str]]:
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    return {d["name"]: list((d.get("overlay") or {}).get("counties") or []) for d in doc["districts"]}


def writer_of(text: str, doc: dict) -> tuple[str, dict[str, Any], str]:
    """The writer settings, and any trailing text, that reproduce `text` from `doc` exactly."""
    for name, kw in WRITERS:
        out = json.dumps(doc, **kw)
        for tail in ("", "\n"):
            if out + tail == text:
                return name, kw, tail
    raise SystemExit("no known writer reproduces the store byte for byte; nothing is written")


def restamp(rel: str, counties: dict[str, list[str]], write: bool) -> tuple[int, int, int]:
    path = os.path.join(WATER, rel)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    doc = json.loads(text)
    name, kw, tail = writer_of(text, doc)
    ds = doc.get("districts") or {}
    unknown = sorted(k for k, v in ds.items() if isinstance(v, dict) and "counties" in v and k not in counties)
    if unknown:
        raise SystemExit(f"{rel}: {len(unknown)} district(s) the directory does not carry, e.g. {unknown[:3]}; nothing is written")
    moved = before = after = 0
    for k, v in ds.items():
        if not isinstance(v, dict) or "counties" not in v:
            continue
        was = list(v.get("counties") or [])
        now = counties[k]
        before += len(was)
        after += len(now)
        if sorted(was) != sorted(now):
            moved += 1
            v["counties"] = now
    if write and moved:
        tmp = path + ".part"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(doc, **kw) + tail)
        os.replace(tmp, path)
    print(f"{rel} ({name}): {moved} district(s) restamped, county entries {before} → {after}")
    return moved, before, after


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--check", action="store_true", help="report the copies that differ; write nothing")
    a = ap.parse_args(argv)
    counties = directory_counties()
    moved = sum(restamp(rel, counties, not a.check)[0] for rel in STORES)
    if a.check and moved:
        print(f"{moved} district record(s) carry counties the directory does not give them")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
