"""The usable-water row's test of each cased well against its protection depth, re-read at each golden parcel apart from
build_protection_depths.py, protectiondepths.py and surfacecasing.py (the catch-up merge of 2026-12-12).

The wells and their surface shoes are casing_check.py's own: the RRC GIS viewer's surface points and RRC-Wellbore
Casing, live. Their protection depths are read here from RRC's Full Wellbore file (dbf900.txt.gz), the one
`build_protection_depths.py --fetch` keeps under data/water/raw/rrc_wellbore/ or one downloaded the day the rows are
read. Of each 247-byte record only the two-byte segment code is looked at, and then of a root record (01) its API
number, positions 3-10, and of a WBFRESH record (segment 11) positions 6-22: the letter's date, the field-rule code and
the interval's top and bottom. No other segment and no other position is sliced, so no operator, lease, well or field
is read. A well's depth is its latest dated letter's deepest bottom, else its deepest bottom, the store's own rule, and
a bottom of 0 is no interval. Against its own shoe a depth lies within the 200 ft above it (Statewide Rule 13), below
it, or more than 200 ft above it, and the reader writes the count of each as the row words it.

A file later than the one the store was built on can carry a letter the store lacks: a difference with that cause is
for a person to read, and the reader also writes, well by well, where the file's depth and the store's differ.

    python3 platform/qa/casing_depths_check.py platform/etl/golden/oilfield_parcels.json \\
        data/water/raw/rrc_wellbore/dbf900.txt.gz OUT.json
"""
from __future__ import annotations

import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import casing_check  # noqa: E402
import qa_common as qa  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
STORE = os.path.join(ROOT, "data", "water", "protection_depths.json.gz")
RULE_FT = 200


def depth_of(intervals: list) -> int:
    """The deepest bottom of the latest dated letter, else the deepest bottom."""
    dated = [iv for iv in intervals if iv[2]]
    if dated:
        last = max(iv[2] for iv in dated)
        return max(iv[1] for iv in dated if iv[2] == last)
    return max(iv[1] for iv in intervals)


def fresh_intervals(path: str, want: set[str]) -> tuple[dict, dict]:
    """({API: [[top, bottom, letter date or None, field rule 1/0], ...]} for the wells wanted, the file's counts)."""
    out: dict = {}
    api, roots, fresh = None, 0, 0
    with gzip.open(path, "rb") as fh:
        for line in fh:
            code = line[:2]
            if code == b"01":
                api = line[2:10].decode("ascii", "replace")
                roots += 1
            elif code == b"11":
                fresh += 1
                if api in want:
                    date, rule, top, bot = line[5:13], line[13:14], line[14:18], line[18:22]
                    if not (top.isdigit() and bot.isdigit()):
                        raise SystemExit(f"segment 11 of {api}: an interval's top or bottom is not digits; "
                                         "nothing is read")
                    d = date.decode("ascii") if date.isdigit() and date != b"00000000" else None
                    iv = [int(top), int(bot), d, 1 if rule == b"Y" else 0]
                    if iv[1] > 0 and iv not in out.setdefault(api, []):
                        out[api].append(iv)
    return out, {"root_records": roots, "wbfresh_records": fresh}


def store_depths() -> dict:
    """{API: depth} as the store holds them, by the same rule; {} without the store."""
    if not os.path.exists(STORE):
        return {}
    with gzip.open(STORE, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    return {f"{int(a):08d}": depth_of(iv) for a, iv in zip(d.get("api") or [], d.get("intervals") or []) if iv}


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The Full Wellbore file the store says it read, by its sha256 and size, and the day: of the store's meta."""
    f = (qa.store_meta(path) or {}).get("file") or {}
    if not f.get("sha256"):
        return [], None
    return ([{"name": f.get("name") or "the file", "sha256": f["sha256"], "bytes": f.get("bytes")}],
            str(f.get("downloaded") or "")[:10] or None)


def main() -> int:
    golden = qa.parcels(sys.argv[1])
    print("the file held is " + qa.same_documents([qa.held_file(sys.argv[2])], *store_read())[1])
    wells = {}
    for name, p in golden.items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        wells[name] = casing_check.wells_within(lat, lon)[0]
    want = {w[3] for ws in wells.values() for w in ws}
    ivs, counts = fresh_intervals(sys.argv[2], want)
    held = store_depths()
    results = []
    for name, p in golden.items():
        t = {"n": 0, "within": 0, "below": 0, "above": 0}
        other = []
        for _m, shoe, _year, api in wells[name]:
            if api not in ivs:
                if held.get(api):
                    other.append({"api": api, "file": None, "store": held[api]})
                continue
            d = depth_of(ivs[api])
            if held and held.get(api) != d:
                other.append({"api": api, "file": d, "store": held.get(api)})
            t["n"] += 1
            t["below" if d > shoe else "within" if d >= shoe - RULE_FT else "above"] += 1
        if not t["n"]:
            ph = []
        elif t["n"] == 1:
            where = ("within the 200 ft above its shoe" if t["within"] else "below its shoe" if t["below"]
                     else "more than 200 ft above its shoe")
            ph = [f"tested well by well, 1 of these wells carries a protection depth on file, and it lies {where}"]
        else:
            ph = [f"tested well by well, {t['n']:,} of these wells carry a protection depth on file: within the "
                  f"200 ft above the shoe at {t['within']:,}, below the shoe at {t['below']:,} and more than 200 ft "
                  f"above it at {t['above']:,}"]
        line = p["lines"].get("usable_water_bound")
        if ph:
            r = qa.compare(name, "usable_water_bound", line, ph)
        else:                                # nothing to test: the row agrees when it carries no such clause
            quiet = "tested well by well" not in (line or "")
            r = {"parcel": name, "row": "usable_water_bound", "silent_as_read": True, "row_silent": quiet,
                 "agrees": quiet}
        results.append({**r, "cased_wells": len(wells[name]), "read": t, "file_and_store_differ": other})
    print(f"{counts['root_records']:,} root records and {counts['wbfresh_records']:,} WBFRESH records in the file; "
          f"{len(ivs):,} of the {len(want):,} cased wells carry an interval")
    return qa.report(results, sys.argv[3])


if __name__ == "__main__":
    sys.exit(main())
