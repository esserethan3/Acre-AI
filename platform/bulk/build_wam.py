#!/usr/bin/env python3
"""TCEQ's Water Availability Models (WRAP model inputs) → data/water/wam.json,
one record per basin model: what it is, when it was run, what period it covers,
its control-point network, and the naturalized flow series it carries.

What. Texas allocates surface water by prior appropriation, and TCEQ decides
whether a new water right can be granted by running a Water Availability Model
for the basin. TCEQ publishes those models — one zip per river basin per
scenario — as WRAP input decks: a .dat holding the control points (CP records,
each naming the control point immediately downstream of it) and the water
rights (WR records), a .flo holding the naturalized monthly flow series at each
control point, a .eva holding net evaporation rates, and a .dis. This builder
downloads them (kept under data/water/raw/wam/, never in git), reads the model
title, scenario and run date out of the T1/T2/T3 header, the period of record
out of the JD job-control record, counts the control points and water rights,
and summarises each flow series.

WHAT THIS IS NOT, AND IT IS THE WHOLE POINT OF THE ENTRY. These are model
INPUTS, not model OUTPUTS. Unappropriated flow — the figure that would actually
answer "can a new right be granted here" — is what WRAP COMPUTES from these
inputs, and computing it means running the simulation. This builder does not
run WRAP and this store contains no availability figure. Nothing here says
water is available to anyone.

Naturalized flow is not observed flow either. It is a reconstruction of what
the river would have carried with no reservoirs, diversions or return flows in
place — the model's starting assumption about the basin, useful as the scale of
the water the basin's hydrology supplies, and wrong to read as what a stream
carries today or as what any applicant could take.

The flow files state no units. WRAP convention is acre-feet per month, but
these decks do not say so, so the series statistics below are recorded in THE
FILE'S OWN NUMBERS with the unit left null rather than assumed. A figure whose
unit is guessed is worse than a figure with the unit missing.

Whether WRAP could be RUN here was settled on 2026-09-18: it cannot. Texas A&M
maintains the engine and distributes it only as a Windows executable, with no
source published; its download folder refuses unauthenticated requests; and this
container has no Windows runtime. The determination, the exact SIM input and
output file set, the TABLES record that carries unappropriated flow (2UNA), and
the minimum requirements to unblock are in platform/docs/wam-simulation.md.
That page also records the one thing the check settled in this builder's favour:
all 21 decks carry the complete SIM input set, so nothing here needs
re-acquiring — only the engine is missing. If a run ever happens, its results go
in a SEPARATE derived store. This one stays an input inventory.

Source (read 2026-09-18):
  https://www.tceq.texas.gov/permitting/water_rights/wr_technical-resources/wam.html

Usage:
  python3 platform/bulk/build_wam.py [--no-download] [--refresh] [--only SLUG]
    --no-download  read only the zips already on disk
    --refresh      re-download zips already on disk (default: keep them)
    --only SLUG    one basin (substring of its slug), for a quick check
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import io
import json
import os
import re
import statistics
import sys
import time
import urllib.request
import zipfile

VERSION = "wam-1"
UA = "ACRE-AI research crawler (contact via repository)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "wam.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "wam")
RIGHTS = os.path.join(ROOT, "data", "water", "water_rights.json")      # build_water_rights.py
PAGE_URL = ("https://www.tceq.texas.gov/permitting/water_rights/"
            "wr_technical-resources/wam.html")
BASE = "https://www.tceq.texas.gov"
ZIP_RE = re.compile(
    r'href="(/downloads/permitting/water-rights/wams/([a-z0-9-]+)/([a-z0-9_-]+)\.zip)"',
    re.I)
PAUSE_S = 0.5

# A CP record names the control point and, in the next field, the control point
# immediately downstream. WR records are water rights. Columns are fixed-width
# in WRAP but the leading id field is reliably whitespace-delimited after the
# two-character record type, which is all this reader needs.
_ID = re.compile(r"^(CP|WR)\s*(\S+)(?:\s+(\S+))?", re.I)
# IN records in the .flo: record type, control point, year, then twelve values.
_IN = re.compile(r"^IN\s*(\S+)\s+(\d{4})\s+(.*)$", re.I)


def fetch(url: str, timeout: int = 300) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def basins() -> list[dict]:
    """Every basin zip the WAM page links, in page order."""
    html = fetch(PAGE_URL).decode("utf-8", "replace")
    out, seen = [], set()
    for path, slug, stem in ZIP_RE.findall(html):
        if path in seen:
            continue
        seen.add(path)
        out.append({"basin_slug": slug, "stem": stem, "url": BASE + path})
    return out


def _years(dat: str) -> tuple[int | None, int | None]:
    """(number of years, first year) from the JD job-control record."""
    for line in dat.splitlines():
        if line[:2].upper() == "JD":
            parts = line[2:].split()
            try:
                return int(parts[0]), int(parts[1])
            except (IndexError, ValueError):
                return None, None
    return None, None


# A date anywhere in the three title lines. The decks are not consistent about
# which line carries what, so the date is searched for rather than assumed.
_DATE = re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b")


def read_dat(dat: str) -> dict:
    """Model identity and network out of a WRAP input deck.

    THE THREE TITLE LINES DO NOT CARRY THE SAME THING IN EVERY BASIN. Some decks
    put the scenario in T2 and the run date in T3; others put the basin name in
    T2, a date in T2, or a paragraph of caveats in T3. So all three are kept
    verbatim and only the run date is derived — by searching all three for a
    date — with the line it came from recorded. Calling T2 "the scenario" would
    be a structure this reader imposed rather than one the decks have.
    """
    title = scenario = run_date = None
    cps: list[str] = []
    downstream: dict[str, str] = {}
    wr = 0
    for line in dat.splitlines():
        t = line[:2].upper()
        if t == "T1" and title is None:
            title = line[2:].strip() or None
        elif t == "T2" and scenario is None:
            scenario = line[2:].strip() or None
        elif t == "T3" and run_date is None:
            run_date = line[2:].strip() or None
        elif t in ("CP", "WR"):
            m = _ID.match(line)
            if not m:
                continue
            if t == "CP":
                cps.append(m.group(2))
                if m.group(3):
                    downstream[m.group(2)] = m.group(3)
            else:
                wr += 1
    n, first = _years(dat)
    lines = [title, scenario, run_date]
    found_date = found_in = None
    for i, ln in enumerate(lines, start=1):
        m = _DATE.search(ln or "")
        if m:
            found_date, found_in = m.group(1), f"T{i}"
            break
    return {
        "model_title": title,
        "title_lines": {"T1": title, "T2": scenario, "T3": run_date},
        "run_date_on_the_deck": found_date,
        "where_the_run_date_was_found": found_in,
        "why_the_title_lines_are_kept_verbatim": (
            "the decks disagree about which title line carries what — some put the "
            "scenario in T2 and the date in T3, others put the basin name or a date in "
            "T2 and a paragraph of caveats in T3 — so all three are kept as written and "
            "only the date is derived, from whichever line holds one"),
        "years_in_the_period_of_record": n,
        "first_year_of_the_period_of_record": first,
        "last_year_of_the_period_of_record": (first + n - 1) if (n and first) else None,
        "control_points": len(cps),
        "water_right_records": wr,
        "control_points_with_a_named_downstream_point": len(downstream),
        "_cps": cps,
        "_downstream": downstream,
    }


def read_flo(flo: str) -> dict:
    """Per-control-point annual totals from the naturalized flow file.

    A series whose every monthly value is identical is a PLACEHOLDER, not a
    hydrograph — the decks carry them at control points that exist for
    bookkeeping (use factors and the like). They are counted apart rather than
    averaged in, because a constant folded into a median silently drags it.
    """
    annual: dict[str, list[float]] = {}
    monthly_seen: dict[str, set] = {}
    bad = 0
    for line in flo.splitlines():
        m = _IN.match(line)
        if not m:
            continue
        cp, year, rest = m.group(1), int(m.group(2)), m.group(3)
        vals = []
        for tok in rest.split():
            try:
                vals.append(float(tok))
            except ValueError:
                bad += 1
        if not vals:
            continue
        annual.setdefault(cp, []).append(sum(vals))
        monthly_seen.setdefault(cp, set()).update(vals)

    series, constant = {}, []
    for cp, tot in annual.items():
        if len(monthly_seen.get(cp, ())) <= 1:
            constant.append(cp)
            continue
        tot = sorted(tot)
        series[cp] = {
            "years": len(tot),
            "annual_min": round(tot[0], 1),
            "annual_median": round(statistics.median(tot), 1),
            "annual_mean": round(statistics.fmean(tot), 1),
            "annual_max": round(tot[-1], 1),
        }
    return {
        "_series": series,
        "flow_series_with_a_varying_record": len(series),
        "flow_series_that_are_a_single_repeated_value": len(constant),
        "unparsable_flow_values": bad,
        "flow_units": None,
        "why_flow_units_are_null": (
            "the .flo files state no unit. WRAP convention is acre-feet per month, but "
            "these decks do not say so, so the statistics are the file's own numbers and "
            "the unit is left unset rather than assumed"),
    }


def one(rec: dict, download: bool, refresh: bool) -> dict:
    os.makedirs(RAW_DIR, exist_ok=True)
    name = f"{rec['basin_slug']}--{rec['stem']}.zip"
    path = os.path.join(RAW_DIR, name)
    out = dict(rec)
    if download and (refresh or not os.path.exists(path)):
        try:
            blob = fetch(rec["url"])
        except Exception as e:                                  # noqa: BLE001
            out["fetched"] = False
            out["why_not_fetched"] = f"{type(e).__name__}: {e}"
            return out
        with open(path, "wb") as fh:
            fh.write(blob)
        time.sleep(PAUSE_S)
    if not os.path.exists(path):
        out["fetched"] = False
        out["why_not_fetched"] = "not downloaded and not already on disk"
        return out

    blob = open(path, "rb").read()
    out["fetched"] = True
    out["bytes"] = len(blob)
    out["sha256"] = hashlib.sha256(blob).hexdigest()
    try:
        z = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as e:
        out["read"] = False
        out["why_not_read"] = f"BadZipFile: {e}"
        return out
    members = {n.lower(): n for n in z.namelist()}
    out["members"] = sorted(z.namelist())
    dat = next((v for k, v in members.items() if k.endswith(".dat")), None)
    flo = next((v for k, v in members.items() if k.endswith(".flo")), None)
    if not dat:
        out["read"] = False
        out["why_not_read"] = "no .dat member: this zip carries no WRAP input deck"
        return out
    out["read"] = True
    d = read_dat(z.read(dat).decode("latin-1"))
    cps = d.pop("_cps"); down = d.pop("_downstream")
    out.update(d)
    out["dat_member"] = dat
    if flo:
        f = read_flo(z.read(flo).decode("latin-1"))
        series = f.pop("_series")
        out.update(f)
        out["flo_member"] = flo
        # Only control points the deck itself declares are kept, so a typo in
        # the flow file cannot invent a control point the network never had.
        known = set(cps)
        out["flow_series_at_points_the_deck_does_not_declare"] = sorted(
            set(series) - known)[:20]
        out["series"] = {k: v for k, v in sorted(series.items()) if k in known}
    else:
        out["flo_member"] = None
        out["series"] = {}
        out["why_no_flow_series"] = "this zip carries no .flo member"
    out["downstream"] = down
    return out


def build(download: bool, refresh: bool, only: str | None) -> dict:
    rows = basins()
    if only:
        rows = [r for r in rows if only in r["basin_slug"] or only in r["stem"]]
    done = []
    for r in rows:
        rec = one(r, download, refresh)
        done.append(rec)
        print(f"  {rec['basin_slug']:24s} {rec.get('stem',''):16s} "
              f"{'read' if rec.get('read') else 'NOT READ':9s} "
              f"cp={rec.get('control_points','-')} wr={rec.get('water_right_records','-')} "
              f"series={rec.get('flow_series_with_a_varying_record','-')}", flush=True)
    read = [r for r in done if r.get("read")]
    records = sum(r.get("water_right_records", 0) for r in read)
    with open(RIGHTS, encoding="utf-8") as fh:
        rights = len(json.load(fh)["rights"])
    return {
        "meta": {
            "version": VERSION,
            "built": _dt.date.today().isoformat(),
            "source_page": PAGE_URL,
            "models_listed": len(rows),
            "models_read": len(read),
            "control_points_total": sum(r.get("control_points", 0) for r in read),
            "water_right_records_total": records,
            "flow_series_total": sum(
                r.get("flow_series_with_a_varying_record", 0) for r in read),
            "what_these_are": (
                "WRAP model INPUT decks published by TCEQ, one per river basin per "
                "scenario: control points, water rights, naturalized flows and net "
                "evaporation"),
            "what_is_NOT_here": (
                "UNAPPROPRIATED FLOW, AND THEREFORE ANY STATEMENT THAT SURFACE WATER IS "
                "AVAILABLE. That figure is what WRAP computes from these inputs, and "
                "computing it means running the simulation, which this builder does not "
                "do. Nothing in this store may be read as water available to a parcel, "
                "as a permit that could be granted, or as a determination of any kind"),
            "naturalized_flow_is_not_observed_flow": (
                "a naturalized series is a reconstruction of what the river would have "
                "carried with no reservoirs, diversions or return flows in place. It "
                "describes the basin's hydrology as the model assumes it, not what a "
                "stream carries today and not what an applicant could divert"),
            "flow_units": None,
            "why_flow_units_are_null": (
                "the .flo files state no unit; WRAP convention is acre-feet per month but "
                "the decks do not say so, so nothing here asserts one"),
            "the_periods_of_record_are_NOT_the_same_across_basins": (
                "they run from 1934-1989 at one extreme to 1940-2018 at another, and TCEQ "
                "has extended some basins and not others. Two basins' flow statistics "
                "therefore describe different spans of weather, and comparing them "
                "like for like — or ranking basins by median flow — would be comparing a "
                "56-year record against a 79-year one. Every model carries its own first "
                "and last year for that reason"),
            "a_water_right_RECORD_is_not_a_water_right": (
                f"these decks hold {records:,} WR records against the {rights:,} rights in "
                "data/water/water_rights.json, because one right is modelled as several "
                "records when it carries several lines of authorization or use types. The "
                "counts here are records, and they must not be reported as a number of "
                "water rights"),
            "most_control_points_carry_no_flow_series_and_that_is_the_design": (
                "486 varying series across 15,280 control points. A WAM carries "
                "naturalized flow at a minority of points — broadly the gauged ones — and "
                "WRAP distributes flow to the rest when it runs, using coefficients on the "
                "CP records. This store does not reproduce that distribution, so a control "
                "point with no series here is not a point with no water; it is a point "
                "whose flow the model computes rather than reads"),
        },
        "models": done,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--only")
    a = ap.parse_args()
    doc = build(not a.no_download, a.refresh, a.only)
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), sort_keys=False)
    m = doc["meta"]
    print(f"→ {OUT_PATH}: {m['models_read']} of {m['models_listed']} models read, "
          f"{m['control_points_total']:,} control points, "
          f"{m['water_right_records_total']:,} water-right records, "
          f"{m['flow_series_total']:,} varying flow series")
    return 0


if __name__ == "__main__":
    sys.exit(main())
