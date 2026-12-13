"""A reader for the oilfield violations rows, apart from build_violations.py and rrcviolations.py: RRC's Oil/ICE
violations file and its Full Wellbore file as held, and the positions RRC publishes, read live.

    python3 platform/qa/violations_check.py platform/etl/golden/oilfield_parcels.json OUT.json
    python3 platform/qa/violations_check.py --self-test

WHAT IT READS.
    VIOLATIONS  data/water/raw/rrc_ice/VIOLATIONS.txt, held to the size its download note gives: its first line the 17
                field names the Inspections and Violations Data manual (version 10) gives, in their order, and each
                line split at "}" into as many; of each, by position alone, the oil lease number or gas well ID (the
                4th), the API number (6th), the statewide rule violated (11th), the major-violation indicator (13th),
                the backcheck's finding (14th), the last enforcement action (15th) and the date the violation was first
                found (17th), and no other field: not the operator's name or P-5 number, the lease or facility name,
                the well number, the drilling permit number or the field name
    dbf900      data/water/raw/rrc_wellbore/dbf900.txt.gz, the gas well keys of its completion (02) and well-ID (21)
                segments, read as well_tests_check.py reads them, for a violation that names a gas well ID and no API
                number
    positions   as well_tests_check.py reads them, live: layer 9's surface hole, else the bottom location

THE RULES IT READS BY. A violation sits at the well its 8-digit API number names (00000000 names none), else at the
well the Full Wellbore file holds its six-digit gas well ID under; one naming neither is not placed, since a lease or
facility can spread over miles. Its rule's group follows the statewide rule's chapter and number, as the builder's
docstring gives them: Chapter 4 and Rule 8 waste and pits, Rule 91 spill cleanup, Rules 14 and 15 plugging, Rules 13
and 17 casing and well control, Rules 9 and 46 disposal and injection wells, and any other rule the rest; a citation of
Chapter 4 alone ("SWR 4", "Chapter 4 Compliance with Permit Conditions") is Chapter 4. A date is a calendar date from
August 1, 2015 (the manual's "since August 1, 2015") to the day the file was downloaded; a violation first found after
the day five years before the file's own date is recent. The backcheck is Y (found compliant), N (found non-compliant)
or a dash (none yet), the manual's three; a violation is major where its indicator is Y; it went to the state's
programs where its last action is a referral to State-Managed Plugging or to the State-Managed Cleanup Program. The
rings are 2 and 5 mi from the centroid on the GRS80 ellipsoid; the wells are the API numbers the ring's violations sit
at.

The rows' phrases are written as the rows give them and held to the row text the golden file keeps (qa_common). No
operator, lease, well or field name is read or printed.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
import sys
from collections import Counter
from typing import Any, Callable, Iterable, Iterator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qc                                                    # noqa: E402
import well_tests_check as wtc                                            # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FILE = os.path.join(ROOT, "data", "water", "raw", "rrc_ice", "VIOLATIONS.txt")
STORE = os.path.join(ROOT, "data", "water", "rrc_violations.json.gz")
FIELDS = ("OPERATOR_NAME", "P5_OPERATOR_NO", "DISTRICT", "OIL_LEASE_GAS_WELL_ID", "LEASE_FAC_NAME", "API_NO", "COUNTY",
          "WELL_NO", "DRILLING_PERMIT_NO", "FIELD_NAME", "VIOLATED_RULE", "VIOLATED_RULE_DESC", "MAJOR_VIOL_IND",
          "COMPLIANT_ON_REINSP", "LAST_ENF_ACTION", "LAST_ENF_ACTION_DATE", "VIOLATION_DISC_DATE")
GAS_ID, API, RULE, MAJOR, BACKCHECK, ACTION, FOUND = 3, 5, 10, 12, 13, 14, 16      # positions in a line, from 0
EARLIEST = "2015-08-01"
RINGS_MI, RECENT_YEARS = (2.0, 5.0), 5
WORDS = ("waste and pit", "spill cleanup", "plugging", "casing and well-control", "disposal and injection well",
         "other")
STATE_PROGRAMS = ("Referred to State-Managed Plugging", "Referred to State-Managed Cleanup Program")
_CITE = re.compile(r"^SWR\s*(\d+)(?:\.(\d+))?")


def group(rule: str) -> int:
    """The rule's group, from its chapter and rule number; a chapter cited alone is that chapter."""
    m = _CITE.match(rule.strip())
    if not m:
        return 5
    ch, n = int(m.group(1)), (int(m.group(2)) if m.group(2) else None)
    if ch == 4 or (ch, n) == (3, 8):
        return 0
    if ch == 3 and n == 91:
        return 1
    if ch == 3 and n in (14, 15):
        return 2
    if ch == 3 and n in (13, 17):
        return 3
    if ch == 3 and n in (9, 46):
        return 4
    return 5


def found_day(s: str, got: str, counts: Counter) -> int:
    """CCYYMMDD as an int where it is a calendar date from August 1, 2015 to `got`; else 0, counted."""
    s = s.strip()
    if not s:
        return 0
    try:
        d = dt.date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        counts["found_not_a_date"] += 1
        return 0
    if len(s) != 8 or not EARLIEST <= d <= got:
        counts["found_out_of_range"] += 1
        return 0
    return int(s)


def violations(lines: Iterable[str], got: str, counts: Counter) -> Iterator[dict]:
    """Each violation's read fields, the file's first line held to the manual's 17 field names."""
    it = iter(lines)
    head = next(it, "").rstrip("\r\n").split("}")
    if tuple(h.strip() for h in head) != FIELDS:
        raise SystemExit("the first line is not the 17 field names the Inspections and Violations Data manual gives")
    for line in it:
        p = line.rstrip("\r\n").split("}")
        counts["records"] += 1
        if len(p) != len(FIELDS):
            counts["records_not_17_fields"] += 1
            continue
        api, gid = p[API].strip(), p[GAS_ID].strip()
        yield {"api": api if api.isdigit() and len(api) == 8 and api != "00000000" else None,
               "gas_id": int(gid) if gid.isdigit() and len(gid) == 6 else None,
               "group": group(p[RULE]), "major": p[MAJOR].strip() == "Y", "backcheck": p[BACKCHECK].strip(),
               "action": p[ACTION].strip(), "found": found_day(p[FOUND], got, counts)}


def by_api(rows: Iterable[dict], keys: dict, counts: Counter) -> dict[str, list[dict]]:
    """{API number: its violations}: each by its own API number, else its gas well ID through the Full Wellbore keys."""
    out: dict[str, list[dict]] = {}
    for v in rows:
        api = v["api"]
        if api is None and v["gas_id"] is not None:
            api = keys.get(("G", v["gas_id"]))
            counts["joined_by_gas_well_id" if api else "gas_well_id_not_joined"] += 1
        if not api:
            counts["no_well_named"] += 1
            continue
        out.setdefault(api, []).append(v)
    return out


# ---------------------------------------------------------------- the rings and the row's phrases
def ring(near: list[tuple[str, dict]], since: int) -> dict[str, Any]:
    vs = [v for _a, v in near]
    return {"violations": len(vs), "wells": len({a for a, _v in near}),
            "recent": sum(1 for v in vs if v["found"] > since) if since else 0,
            "groups": [sum(1 for v in vs if v["group"] == k) for k in range(len(WORDS))],
            "not_corrected": sum(1 for v in vs if v["backcheck"] == "N"),
            "major": sum(1 for v in vs if v["major"]),
            "state_programs": sum(1 for v in vs if v["action"] in STATE_PROGRAMS)}


def _n(k: int, one: str, many: str) -> str:
    return f"{k:,} {one if k == 1 else many}"


def ring_phrase(r: float, g: dict, first: bool) -> str:
    if not g["violations"]:
        return f"within {r:g} mi, none"
    n, k = g["violations"], g["recent"]
    span = f"in the {RECENT_YEARS} years to the file's date"
    if n == 1:
        when = f"found {span}" if k else f"found before the {RECENT_YEARS} years to the file's date"
    else:
        when = f"all of them {span}" if k == n else f"none of them {span}" if not k else f"{k:,} of them {span}"
    out = f"within {r:g} mi, {_n(n, 'violation', 'violations')} at {_n(g['wells'], 'well', 'wells')}, {when}"
    if first:
        parts = [f"{x:,} {w}" for x, w in zip(g["groups"], WORDS) if x]
        out += ": by rule, " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0])
    tail = []
    if g["not_corrected"]:
        tail.append(f"{g['not_corrected']:,} found not corrected on a backcheck")
    if g["major"]:
        tail.append(f"{g['major']:,} classed major")
    if g["state_programs"]:
        tail.append(f"{g['state_programs']:,} sent to the state's plugging or cleanup programs")
    return out + ("; " + ", ".join(tail) if tail else "")


def phrases(near: list[tuple[float, str, dict]], asof: str, got: str) -> tuple[list[str], dict]:
    """The row's phrases for the violations near a centroid [(metres, API number, violation)], and the rings."""
    since = int(f"{int(asof[:4]) - RECENT_YEARS:04d}{asof[5:7]}{asof[8:10]}")
    rings = {r: ring([(a, v) for m, a, v in near if m < r * qc.MILE], since) for r in RINGS_MI}
    if not rings[max(RINGS_MI)]["violations"]:
        return [], rings
    return ([f"its Oil/ICE violations file of {asof}, read {got}"]
            + [ring_phrase(r, rings[r], i == 0) for i, r in enumerate(RINGS_MI)]), rings


# ---------------------------------------------------------------- the whole read
def near(lat: float, lon: float, placed: dict[str, list[dict]], counts: Counter) -> list[tuple[float, str, dict]]:
    """[(metres, API number, violation)] for the violations placed within the outer ring of a point."""
    reach = max(RINGS_MI)
    cand = sorted(a for a in wtc.viewer_box(lat, lon, reach) | wtc.spot_box(lat, lon, reach) if a in placed)
    l9 = wtc.viewer_points(cand)
    sp = wtc.spot_points([a for a in cand if a not in l9])
    out = []
    for a in cand:
        pt = l9.get(a) or sp.get(a)
        if pt is None:
            counts["candidates_with_no_position"] += 1
            continue
        m = qc.hav(lat, lon, pt[0], pt[1])
        if m < reach * qc.MILE:
            counts["at_a_surface_hole" if a in l9 else "at_a_bottom_location"] += len(placed[a])
            out += [(m, a, v) for v in placed[a]]
    return out


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The two files the store says it read, the violations file and the Full Wellbore file its wells were joined
    through, each by its sha256 (and its size, where the store gives it), and the day: of the store, its meta alone."""
    meta = qc.store_meta(path) or {}
    docs = [{"name": f.get("name") or key, "sha256": f["sha256"], "bytes": f.get("bytes")}
            for key in ("file", "wellbore") for f in [meta.get(key) or {}] if f.get("sha256")]
    return docs, (meta.get("retrieved") if docs else None)


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "--self-test":
        return self_test()
    if len(argv) != 3:
        raise SystemExit((__doc__ or "").split("\n\n")[1])
    golden, out_path = argv[1], argv[2]
    counts: Counter = Counter()
    asof, got = wtc.file_dates(FILE)
    print("the two files held are " + qc.same_documents([qc.held_file(FILE), qc.held_file(wtc.WELLBORE)],
                                                        *store_read())[1])
    with open(FILE, encoding="latin-1", newline="") as fh:
        rows = list(violations(fh, got, counts))
    if not counts["records"] or counts["records_not_17_fields"] > 0.01 * counts["records"]:
        raise SystemExit(f"{FILE}: {counts['records_not_17_fields']:,} of {counts['records']:,} records do not split "
                         "into the manual's 17 fields")
    import gzip
    with gzip.open(wtc.WELLBORE, "rb") as fh:
        keys = wtc.keymap(fh, counts)
    placed = by_api(rows, keys, counts)
    print(f"the Oil/ICE violations file of {asof} (downloaded {got}, sha256 {wtc._sha(FILE)[:16]}...): "
          f"{counts['records']:,} violations, {sum(len(v) for v in placed.values()):,} at {len(placed):,} wells named")
    print("  " + ", ".join(f"{k} {v:,}" for k, v in sorted(counts.items())))
    results = []
    for name, g in qc.parcels(golden).items():
        la, lo = float(g["record"]["location.lat"]), float(g["record"]["location.lon"])
        pc: Counter = Counter()
        found = near(la, lo, placed, pc)
        ph, rings = phrases(found, asof, got)
        line = (g.get("lines") or {}).get("oilfield_violations")
        results.append(qc.compare(name, "oilfield_violations", line, ph, silent=not ph))
        r5 = rings[max(RINGS_MI)]
        print(f"  {name}: {r5['violations']:,} violations at {r5['wells']:,} wells within {max(RINGS_MI):g} mi "
              f"({pc['at_a_surface_hole']:,} at a surface hole, {pc['at_a_bottom_location']:,} at a bottom location; "
              f"{pc['candidates_with_no_position']:,} candidates unplaced)")
    return qc.report(results, out_path)


# ---------------------------------------------------------------- the self-test: no request made
def _line(api: str = "", gid: str = "", rule: str = "SWR 3.3(2)", major: str = "N", back: str = "Y",
          action: str = "Notice of Violation", found: str = "20250611") -> str:
    return "}".join(("AN OPERATOR", "000001", "08", gid, "A LEASE", api, "REEVES", "1H", "000002", "A FIELD", rule,
                     "A DESCRIPTION", major, back, action, "20260203", found))


def self_test(quiet: bool = False) -> int:
    """The file's fields by position, the rules' groups, the dates, the join and the row's phrases on lines written
    here; 0 where all hold, a check that raises counting as one that fails."""
    fails: list[str] = []

    def ok(cond: bool, what: str, got: object = None) -> None:
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    try:
        _self_checks(ok)
    except Exception as e:                                                 # noqa: BLE001
        fails.append(f"a check raised {type(e).__name__}: {e}")
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's checks "
              f"{'hold' if not fails else 'fail: ' + '; '.join(fails)}")
    return len(fails)


def _self_checks(ok: Callable[..., None]) -> None:
    ok([group(r) for r in ("SWR 3.8(d)(1)", "SWR 4", "SWR 4.103(a)", "SWR 3.91(d)(1)", "SWR 3.14(b)(2)", "SWR 3.15(f)",
                           "SWR 3.13(a)(6)(A)", "SWR 3.17(a)", "SWR 3.9(12)", "SWR 3.46", "SWR 3.81", "SWR 3.3(2)",
                           "TNRC 91")] == [0, 0, 0, 1, 2, 2, 3, 3, 4, 4, 5, 5, 5],
       "the groups by chapter and rule; Chapter 4 cited alone is Chapter 4; Rule 81 is not Rule 8")
    c: Counter = Counter()
    text = "}".join(FIELDS) + "\r\n" + "\r\n".join([
        _line("13544077", "12345", "SWR 3.8(d)(1)"),
        _line("13544077", "12345", "SWR 3.14(b)(2)", back="N", action="Referred to State-Managed Plugging",
              found="20190507"),
        _line("", "298782", "SWR 3.91(d)(1)", major="Y", back="--", found="20240101"),
        _line("", "12345", "SWR 3.8(d)(1)"),                                    # an oil lease, no well named
        _line("00000000", "", "SWR 4", found="20211108"),                       # an API number of zeros names none
        _line("50101651", "", "SWR 4", found="20211107"),                       # five years before: not recent
        _line("50101651", "", "TNRC 91", found=""),
        _line("50101651", "", "SWR 3.46", found="20150731"),                    # before August 1, 2015: no date
        "x}y",
    ]) + "\r\n"
    rows = list(violations(io.StringIO(text), "2026-11-08", c))
    ok(c["records"] == 9 and c["records_not_17_fields"] == 1 and len(rows) == 8 and c["found_out_of_range"] == 1,
       "every line split at } into the manual's 17 fields; one that is not is counted; a date before August 2015 is "
       "none",
       dict(c))
    wb = b"\n".join([b"0142305678", b"02G298782"]) + b"\n"
    keys = wtc.keymap(io.BytesIO(wb), c)
    placed = by_api(rows, keys, c)
    ok(sorted(placed) == ["13544077", "42305678", "50101651"] and len(placed["50101651"]) == 3
       and c["joined_by_gas_well_id"] == 1 and c["no_well_named"] == 2,
       "a violation sits at its API number, else its gas well ID's; one on a lease, or naming zeros, sits nowhere")
    near = [(1000.0, "13544077", v) for v in placed["13544077"]] + [(2000.0, "42305678", placed["42305678"][0])] \
        + [(5000.0, "50101651", v) for v in placed["50101651"]]
    ph, rings = phrases(near, "2026-11-07", "2026-11-08")
    ok(ph[0] == "its Oil/ICE violations file of 2026-11-07, read 2026-11-08", "the file's dates", ph[0])
    ok(ph[1] == "within 2 mi, 3 violations at 2 wells, 2 of them in the 5 years to the file's date: by rule, 1 waste "
       "and pit, 1 spill cleanup and 1 plugging; 1 found not corrected on a backcheck, 1 classed major, 1 sent to the "
       "state's plugging or cleanup programs", "the first ring, its groups and its tail", ph[1])
    ok(ph[2] == "within 5 mi, 6 violations at 3 wells, 2 of them in the 5 years to the file's date; 1 found not "
       "corrected on a backcheck, 1 classed major, 1 sent to the state's plugging or cleanup programs",
       "the second ring: the day five years before the file's date is not in the five years", ph[2])
    ok(rings[5.0]["groups"] == [2, 1, 1, 0, 1, 1], "Chapter 4 cited alone counted with the waste and pit rules",
       rings[5.0]["groups"])
    one = phrases([(100.0, "13544077", placed["13544077"][1])], "2026-11-07", "r")[0]
    ok(one[1] == "within 2 mi, 1 violation at 1 well, found before the 5 years to the file's date: by rule, 1 "
       "plugging; 1 found not corrected on a backcheck, 1 sent to the state's plugging or cleanup programs"
       and one[2].startswith("within 5 mi, 1 violation at 1 well, found before"), "one violation, found before", one)
    far = phrases([(4000.0, "50101651", placed["50101651"][0])], "2026-11-07", "r")[0]
    ok(far[1] == "within 2 mi, none", "a ring with none", far)
    ok(phrases([(9000.0, "50101651", placed["50101651"][0])], "2026-11-07", "r")[0] == [],
       "silent where no violation lies within 5 mi")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
