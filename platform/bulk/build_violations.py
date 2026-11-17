#!/usr/bin/env python3
"""The Railroad Commission's inspection violations at oil and gas wells since August 2015, each at its well, from the
Oil/ICE violations file → data/water/rrc_violations.json.gz.

    python3 platform/bulk/build_violations.py [--fetch] [--file PATH] [--wellbore PATH]

SOURCE. RRC's "RRC Oil / ICE data" data set (Data Sets Available for Download, TXT, "Weekly on Mondays"), laid out in its
Inspections and Violations Data manual (version 10, sha256 26f06a85…): "inspection and violation data from completed
inspections performed by RRC Oil and Gas Division inspectors since August 1, 2015, of oil and gas leases, wells,
facilities, and other sites". VIOLATIONS.txt is the statewide violations file, fields delimited by "}", its first line
the 17 field names the manual gives. Read: the district (DISTRICT), the oil lease number or gas well ID
(OIL_LEASE_GAS_WELL_ID, a gas well ID only, for the join), the API number (API_NO), the county (COUNTY), the statewide
rule found non-compliant (VIOLATED_RULE) and RRC's short description of it (VIOLATED_RULE_DESC), whether it was
classed a major violation (MAJOR_VIOL_IND), whether a backcheck found it compliant (COMPLIANT_ON_REINSP: "Yes", "No",
or a dash for no backcheck yet), the last enforcement action and its date, and the date it was first found
(VIOLATION_DISC_DATE).

EACH AT ITS WELL. A violation with an 8-digit API number sits at that well; one with no API number but a six-digit gas
well ID at the well the Full Wellbore file holds that ID under (its completion and well-ID segments, as
build_well_tests.py joins them); each well at its surface hole (layer 9 of the RRC GIS viewer, or the casing store),
else its bottom spot, as protection depths are placed. A violation on an oil lease or a facility with no well named, or
whose well has no position, is counted and not kept: a lease can spread over miles.

THE RULES IN GROUPS, by the statewide rule's number: the waste and pit rules (Rule 8, 16 TAC §3.8, and Chapter 4); the
spill cleanup rule (Rule 91); the plugging and inactive-well rules (Rules 14 and 15); the casing, cementing and
well-control rules (Rule 13) with the bradenhead pressure rule (Rule 17); the disposal and injection well rules (Rules 9
and 46); and every other rule (signs, fire walls, power lines, reports and the rest), each kept with its own citation.
A chapter cited alone is that chapter: "SWR 4" ("Chapter 4 Compliance with Permit Conditions", 154 violations in the
file of 2026-11-07) is Chapter 4, with the waste and pit rules (rrc-violations-2, 2026-11-17).

NOT READ. The operator's name and P-5 number, the lease or facility name, the well number, the field name and the
drilling permit number. No person's or company's name is kept.

WHAT IT IS NOT. RRC says the data sets "are not intended to be used as an authoritative public record and have no legal
force or effect". A violation is an inspector's finding at a well, certified on RRC's technical review: not
contamination found in groundwater, and a finding since corrected stays on file. Inspections are not of every well
every year, so where none is on file, none was found, not that none was there.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_protection_depths as bpd                                      # noqa: E402  (GoAnywhere client, layer 9)
import build_well_tests as bwt                                             # noqa: E402  (the Full Wellbore keys)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "rrc_violations.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_ice")
VERSION = "rrc-violations-2"  # 2: a chapter cited alone (SWR 4) is that chapter's group, as its rules are
SCALE = 10 ** 8          # degrees × 10^8, as the casing, wellbore and protection depth stores (round 9, step 80)
SOURCE_PAGE = bpd.SOURCE_PAGE
LINK = "https://mft.rrc.texas.gov/link/c7c28dc9-b218-4f0a-8278-bf15d009def1"
FILE = "VIOLATIONS.txt"
MANUAL = {"name": "Inspections and Violations Data (version 10)",
          "url": "https://www.rrc.texas.gov/media/kv3nyrub/inspections-and-violations-data-v10.pdf",
          "sha256": "26f06a85e6e0a675119d98c2ce14a3ae0350920070adc3e7d0f0fb6990af7d08"}
FIELDS = ("OPERATOR_NAME", "P5_OPERATOR_NO", "DISTRICT", "OIL_LEASE_GAS_WELL_ID", "LEASE_FAC_NAME", "API_NO", "COUNTY",
          "WELL_NO", "DRILLING_PERMIT_NO", "FIELD_NAME", "VIOLATED_RULE", "VIOLATED_RULE_DESC", "MAJOR_VIOL_IND",
          "COMPLIANT_ON_REINSP", "LAST_ENF_ACTION", "LAST_ENF_ACTION_DATE", "VIOLATION_DISC_DATE")
NOT_READ = ("OPERATOR_NAME", "P5_OPERATOR_NO", "LEASE_FAC_NAME", "WELL_NO", "FIELD_NAME", "DRILLING_PERMIT_NO")
EARLIEST = "2015-08-01"  # "inspections performed ... since August 1, 2015"
UNREADABLE_LIMIT = 0.01
STALE_DAYS = 31          # RRC posts the file weekly
GROUPS = {0: "waste and pits (Rule 8, Chapter 4)", 1: "spill cleanup (Rule 91)",
          2: "plugging and inactive wells (Rules 14, 15)", 3: "casing, cementing and well control (Rules 13, 17)",
          4: "disposal and injection wells (Rules 9, 46)", 5: "other rules"}
BACKCHECK = {"Y": 1, "N": 0, "--": -1, "-": -1}
PLACED = {1: "surface hole (layer 9 of the RRC GIS viewer, or the casing store's)",
          0: "bottom spot (rrc_wellbores.json.gz), a vertical well's"}
_RULE = re.compile(r"^SWR\s*(\d+)(?:\.(\d+))?")


def group(rule: str) -> int:
    """The rule's group, from its chapter and rule number (SWR 3.8(d)(1) → chapter 3, rule 8); a chapter cited alone
    (SWR 4) is that chapter."""
    m = _RULE.match(rule.strip())
    if not m:
        return 5
    ch, n = int(m.group(1)), (int(m.group(2)) if m.group(2) else None)
    if ch == 4 or (ch, n) == (3, 8):
        return 0
    if (ch, n) == (3, 91):
        return 1
    if ch == 3 and n in (14, 15):
        return 2
    if ch == 3 and n in (13, 17):
        return 3
    if ch == 3 and n in (9, 46):
        return 4
    return 5


def _date(s: str, latest: str, counts: Counter, what: str) -> int:
    """CCYYMMDD as an integer; 0 for a blank, and 0, counted, for one that is no calendar date, falls after `latest`
    or, for the date a violation was first found, before 2015-08-01."""
    s = s.strip()
    if not s:
        return 0
    try:
        d = _dt.date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        counts[f"{what}_not_a_date"] += 1
        return 0
    if len(s) != 8 or d > latest or (what == "found" and d < EARLIEST):
        counts[f"{what}_out_of_range"] += 1
        return 0
    return int(s)


def read(path: str, latest: str, counts: Counter):
    """Each violation's kept fields, as a dict; refuses a file whose first line is not the manual's 17 field names."""
    with open(path, encoding="latin-1", newline="") as fh:
        head = fh.readline().rstrip("\r\n").split("}")
        if tuple(h.strip() for h in head) != FIELDS:
            raise SystemExit(f"{path}: the first line is not the 17 field names the Inspections and Violations Data manual "
                             f"gives, in its order ({head[:4]}...); nothing is written")
        ix = {h: i for i, h in enumerate(FIELDS)}
        n = bad = 0
        for line in fh:
            p = line.rstrip("\r\n").split("}")
            n += 1
            if len(p) != len(FIELDS):
                bad += 1
                continue
            rule = p[ix["VIOLATED_RULE"]].strip()
            api = p[ix["API_NO"]].strip()
            gid = p[ix["OIL_LEASE_GAS_WELL_ID"]].strip()
            yield {"api": api if api.isdigit() and len(api) == 8 and api != "00000000" else None,
                   "gas_id": int(gid) if gid.isdigit() and len(gid) == 6 else None,
                   "rule": rule, "desc": p[ix["VIOLATED_RULE_DESC"]].strip(),
                   "major": 1 if p[ix["MAJOR_VIOL_IND"]].strip() == "Y" else 0,
                   "backcheck": BACKCHECK.get(p[ix["COMPLIANT_ON_REINSP"]].strip(), -2),
                   "action": p[ix["LAST_ENF_ACTION"]].strip(),
                   "action_date": _date(p[ix["LAST_ENF_ACTION_DATE"]], latest, counts, "action"),
                   "found": _date(p[ix["VIOLATION_DISC_DATE"]], latest, counts, "found")}
    counts["records"] = n
    counts["records_not_17_fields"] = bad
    if not n or bad > UNREADABLE_LIMIT * n:
        raise SystemExit(f"{path}: {bad:,} of {n:,} records do not split into the manual's 17 fields; nothing is written")


def build(path: str, wellbore: str = bwt.WELLBORE, surface_holes: tuple[dict, dict] | None = None) -> dict:
    """The store from the file and the Full Wellbore file; surface_holes is (points, what was read) from
    build_protection_depths.layer9(), read here when not given."""
    side = bpd._sidecar(path)
    got = ((side.get("downloaded") or "")[:10]
           or _dt.datetime.fromtimestamp(os.path.getmtime(path), _dt.timezone.utc).date().isoformat())
    listed = str(side.get("listed_modified") or "")[:10]
    asof = listed if listed and listed <= got else got
    if listed and (_dt.date.fromisoformat(got) - _dt.date.fromisoformat(listed)).days > STALE_DAYS:
        raise SystemExit(f"{path}: RRC's page listed this file as of {listed}, more than {STALE_DAYS} days before it was "
                         f"downloaded ({got}), though RRC posts it weekly; nothing is written")
    counts: Counter = Counter()
    rows = list(read(path, got, counts))
    km = bwt.keys(wellbore, counts)
    holes, l9 = surface_holes if surface_holes is not None else bpd.layer9()
    surface, bottom = bpd.positions(holes)
    rules: dict = {}
    actions: dict = {"": 0}
    cols: dict = {k: [] for k in ("api", "lat", "lon", "placed", "group", "rule", "found", "backcheck", "major", "action",
                                  "action_date")}
    for v in rows:
        api = v["api"]
        if api is None and v["gas_id"] is not None:
            api = km.get(("G", v["gas_id"]))
            counts["joined_by_gas_well_id" if api else "gas_well_id_not_joined"] += 1
        if not api:
            counts["unplaced_no_well_named"] += 1
            continue
        if api in surface:
            (la, lo), how = surface[api], 1
        elif api in bottom:
            (la, lo), how = bottom[api], 0
        else:
            counts["unplaced_no_position"] += 1
            continue
        if v["backcheck"] == -2:
            counts["backcheck_not_read"] += 1
        r = rules.setdefault((v["rule"], v["desc"]), len(rules))
        a = actions.setdefault(v["action"], len(actions))
        for k, x in (("api", int(api)), ("lat", round(la * SCALE)), ("lon", round(lo * SCALE)), ("placed", how),
                     ("group", group(v["rule"])), ("rule", r), ("found", v["found"]), ("backcheck", max(v["backcheck"], -1)),
                     ("major", v["major"]), ("action", a), ("action_date", v["action_date"])):
            cols[k].append(x)
    counts["kept"] = len(cols["api"])
    counts["wells"] = len(set(cols["api"]))
    found = sorted(d for d in cols["found"] if d)
    meta = {
        "version": VERSION,
        "source": "Railroad Commission of Texas: the Oil/ICE violations file (VIOLATIONS.txt, statewide), each violation at "
                  "its well",
        "source_page": SOURCE_PAGE, "manual": MANUAL,
        "file": {"name": os.path.basename(path), "bytes": os.path.getsize(path), "sha256": bpd._sha(path),
                 **({k: side[k] for k in ("link", "listed_modified", "downloaded") if side.get(k)})},
        "wellbore": {"name": os.path.basename(wellbore), "sha256": bpd._sha(wellbore)},
        "retrieved": got, "built": _dt.date.today().isoformat(),
        **({"published": listed} if listed and listed <= got else {}),
        "as_of": asof,
        "found_dates": [_dash(found[0]), _dash(found[-1])] if found else None,
        "counts": dict(counts),
        "surface_holes": l9, "position_scale": SCALE,
        "groups": GROUPS, "placed_codes": PLACED,
        "rules": [[c, d] for (c, d), _i in sorted(rules.items(), key=lambda kv: kv[1])],
        "actions": [x for x, _i in sorted(actions.items(), key=lambda kv: kv[1])],
        "backcheck_codes": {"1": "found compliant on a backcheck", "0": "found non-compliant on a backcheck",
                            "-1": "no backcheck yet"},
        "layout": ("columns, one row per violation: api (8-digit), lat and lon (NAD83 degrees × position_scale), placed (1 "
                   "surface hole, 0 a vertical well's bottom spot), group (see groups), rule (index into rules: the "
                   "citation and RRC's description), found (the date first found, YYYYMMDD, 0 if none read), backcheck "
                   "(see backcheck_codes), major (1 if classed major), action (index into actions, the last enforcement "
                   "action), action_date (YYYYMMDD, 0 if none)"),
        "not_read": "the operator's name and P-5 number, the lease or facility name, the well number, the field name and "
                    "the drilling permit number",
        "is_not": ("an inspector's finding at a well, certified on RRC's technical review: not contamination found in "
                   "groundwater, and a finding since corrected stays on file; RRC: the data sets 'are not intended to be "
                   "used as an authoritative public record and have no legal force or effect'"),
    }
    return {"meta": meta, **cols}


def _dash(d: int) -> str:
    s = f"{d:08d}"
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def fetch(dest: str = RAW, opener=None) -> str:
    """This week's VIOLATIONS.txt through LINK, by the Full Wellbore's client (build_protection_depths.fetch), held to
    its stated length."""
    return bpd.fetch(dest, opener=opener, name=FILE, link=LINK, what="RRC Oil/ICE violations")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true", help=f"download this week's {FILE} through RRC's public link first")
    ap.add_argument("--file", default=os.path.join(RAW, FILE), help="the violations file (default: data/water/raw/rrc_ice/)")
    ap.add_argument("--wellbore", default=bwt.WELLBORE, help="the Full Wellbore file (build_protection_depths.py's download)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    if a.fetch:
        a.file = fetch()
    for what, p in (("Oil/ICE violations", a.file), ("Full Wellbore", a.wellbore)):
        if not p or not os.path.exists(p):
            print(f"no {what} file at {p}: download it from {SOURCE_PAGE} (the Full Wellbore by build_protection_depths.py "
                  "--fetch)")
            return 1
    doc = build(a.file, a.wellbore)
    tmp = a.out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, a.out)
    c = doc["meta"]["counts"]
    print(f"{c['records']:,} violations; {c['kept']:,} kept at {c['wells']:,} wells, found {doc['meta']['found_dates']} → "
          f"{os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
