"""EPA Unregulated Contaminant Monitoring Rule results for Texas →
data/water/ucmr.json.

UCMR is how EPA finds out whether contaminants it does not yet regulate
are present in drinking water. A selected set of public water systems
samples at named points on a schedule, and every result — including the
ones below the laboratory's minimum reporting level — is published.
UCMR 5 (2023 onward) covers 29 PFAS compounds and lithium.

The "by state" archives are pulled whole and only the Texas rows are
read. Each cycle is kept in its own block: the analyte lists, methods and
reporting levels differ between cycles and must not be pooled.

**A non-detect is not a zero and not an absence.** 214,515 of Texas's
225,524 UCMR 5 rows carry the sign "<", meaning the laboratory saw
nothing at or above the minimum reporting level for that method on that
day. This build counts detections and non-detections separately, keeps
the reporting level beside them, and never averages a non-detect in as
zero — doing so would manufacture a concentration the laboratory never
measured.

**An absent system was not tested.** UCMR samples a selected set of
systems, so a system with no rows here is a system EPA did not require to
monitor, not a system whose water is clean. The store records which
systems appear so the difference can be stated.

Joined to public water systems by PWSID, the identifier EPA and the state
both use. These are treated drinking-water samples taken at a system's
own facilities and sample points; they are not raw groundwater, and they
are never a finding about a parcel.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import io
import json
import os
import statistics
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "ucmr")
OUT = os.path.join(ROOT, "data", "water", "ucmr.json")
PAGE = "https://www.epa.gov/dwucmr/occurrence-data-unregulated-contaminant-monitoring-rule"
VERSION = "ucmr-1"
STATE = "TX"
csv.field_size_limit(sys.maxsize)

# Each cycle's by-state archive, and the members that hold the results.
CYCLES = {
    "UCMR5": ("ucmr5-by-state.zip", ("UCMR5_All_MA_WY.txt", "UCMR5_All_Tribes_AK_LA.txt")),
    "UCMR4": ("ucmr4-by-state.zip", None),
    "UCMR3": ("ucmr3-by-state.zip", None),
}
# The sign column: "<" is a non-detect at the stated reporting level,
# "=" is a measured value. Anything else is kept but not counted as either.
DETECT, NON_DETECT = "=", "<"


def _f(v):
    try:
        s = (v or "").strip()
        return float(s) if s else None
    except ValueError:
        return None


def _date(v):
    """The archives write M/D/YYYY; ISO is stored, and an unparsable date is
    left out rather than guessed."""
    s = (v or "").strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return _dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def members(z: zipfile.ZipFile, want) -> list:
    if want:
        return [m for m in want if m in z.namelist()]
    return [m for m in z.namelist() if m.lower().endswith(".txt") and "zipcode" not in m.lower()
            and "addtldataelem" not in m.lower()]


def cycle(path: str, want) -> tuple:
    """(per-system-per-analyte summaries, cycle notes) for the Texas rows."""
    z = zipfile.ZipFile(path)
    rows: dict = {}
    seen_rows = tx_rows = 0
    signs: dict = {}
    undated = 0
    for m in members(z, want):
        with z.open(m) as fh:
            for r in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter="\t"):
                seen_rows += 1
                if (r.get("State") or "").strip().upper() != STATE:
                    continue
                tx_rows += 1
                pws = (r.get("PWSID") or "").strip().upper()
                an = (r.get("Contaminant") or "").strip()
                if not pws or not an:
                    continue
                sign = (r.get("AnalyticalResultsSign") or "").strip()
                signs[sign or "(blank)"] = signs.get(sign or "(blank)", 0) + 1
                key = (pws, an)
                row = rows.get(key)
                if row is None:
                    row = rows[key] = {"n": 0, "detects": 0, "non_detects": 0, "values": [], "mrl": set(),
                                       "units": set(), "methods": set(), "first": None, "last": None,
                                       "water_types": set(), "points": set()}
                row["n"] += 1
                if sign == DETECT:
                    row["detects"] += 1
                    v = _f(r.get("AnalyticalResultValue"))
                    if v is not None:
                        row["values"].append(v)
                elif sign == NON_DETECT:
                    row["non_detects"] += 1
                mrl = _f(r.get("MRL"))
                if mrl is not None:
                    row["mrl"].add(mrl)
                u = (r.get("Units") or "").strip()
                if u:
                    row["units"].add(u)
                mid = (r.get("MethodID") or "").strip()
                if mid:
                    row["methods"].add(mid)
                wt = (r.get("FacilityWaterType") or "").strip()
                if wt:
                    row["water_types"].add(wt)
                pt = (r.get("SamplePointType") or "").strip()
                if pt:
                    row["points"].add(pt)
                d = _date(r.get("CollectionDate"))
                if d:
                    row["first"] = d if row["first"] is None else min(row["first"], d)
                    row["last"] = d if row["last"] is None else max(row["last"], d)
                else:
                    undated += 1
    out: dict = {}
    for (pws, an), row in rows.items():
        rec = {"n": row["n"], "detects": row["detects"], "non_detects": row["non_detects"]}
        if row["values"]:
            rec["max"] = round(max(row["values"]), 6)
            rec["median_detected"] = round(statistics.median(row["values"]), 6)
        if row["mrl"]:
            rec["mrl_min"], rec["mrl_max"] = round(min(row["mrl"]), 6), round(max(row["mrl"]), 6)
        for k in ("units", "methods", "water_types", "points"):
            if row[k]:
                rec[k] = sorted(row[k])
        for k in ("first", "last"):
            if row[k]:
                rec[k] = row[k]
        out.setdefault(pws, {})[an] = rec
    notes = {"rows_in_archive": seen_rows, "texas_rows": tx_rows, "signs": signs,
             "rows_without_a_readable_date": undated,
             "systems": len(out), "analytes": len({a for v in out.values() for a in v})}
    return out, notes


def build() -> dict:
    cycles: dict = {}
    notes: dict = {}
    for name, (fname, want) in CYCLES.items():
        path = os.path.join(RAW, fname)
        if not os.path.exists(path):
            notes[name] = {"status": "archive not downloaded"}
            continue
        data, n = cycle(path, want)
        if not data:
            notes[name] = dict(n, status="no Texas rows in this archive")
            continue
        cycles[name] = data
        notes[name] = dict(n, status="read", archive_bytes=os.path.getsize(path))
    return {
        "meta": {
            "version": VERSION,
            "built": _dt.date.today().isoformat(),
            "source": "EPA Unregulated Contaminant Monitoring Rule occurrence data, by-state archives",
            "page": PAGE,
            "state": STATE,
            "key": "PWSID — the public water system identifier EPA and the state share",
            "cycles": notes,
            "fields": {
                "n": "samples for that system and analyte in that cycle",
                "detects": "results the laboratory reported with the sign '=' — a measured concentration",
                "non_detects": "results reported with the sign '<' — nothing seen at or above the minimum "
                               "reporting level; NOT a zero and NOT proof the substance is absent",
                "max/median_detected": "over the detected results only; non-detects are never averaged in as zero",
                "mrl_min/mrl_max": "the minimum reporting levels in force, in the stated units",
                "points": "EP is an entry point to the distribution system, MR a maximum-residence-time point",
            },
            "limitations": [
                "UCMR monitors a selected set of systems. A system absent from this store is one EPA did not "
                "require to monitor in that cycle, not a system whose water was found clean.",
                "A non-detect means the method saw nothing at or above its reporting level on that day. It is not a "
                "zero, and a lower reporting level in a later cycle can turn the same water into a detection.",
                "Cycles are kept apart: analyte lists, methods and reporting levels differ between them, so counts "
                "must not be pooled across cycles.",
                "These are treated drinking-water samples taken at a system's own facilities and sample points. "
                "They are not raw groundwater, not a well's water, and never a finding about a parcel.",
                "UCMR results are occurrence data. Most of these analytes are unregulated, so a detection is not a "
                "violation and there is usually no standard to compare it with.",
            ],
        },
        "cycles": cycles,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.parse_args(argv)
    doc = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT + ".part", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(OUT + ".part", OUT)
    print(f"UCMR Texas -> {OUT} ({os.path.getsize(OUT) / 1e6:.1f} MB)")
    for name, n in doc["meta"]["cycles"].items():
        if n.get("status") != "read":
            print(f"  {name}: {n.get('status')}")
            continue
        print(f"  {name}: {n['texas_rows']:,} Texas rows of {n['rows_in_archive']:,}; "
              f"{n['systems']:,} systems, {n['analytes']} analytes; signs {n['signs']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
