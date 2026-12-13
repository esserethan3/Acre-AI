#!/usr/bin/env python3
"""Reported wastewater discharge per permitted outfall from EPA's discharge
monitoring reports → data/water/dmr_flows.json.

What. Every NPDES permittee reports its monitored effluent to its regulator
on discharge monitoring reports (DMRs); EPA publishes them from
ICIS-NPDES per state and federal fiscal year (October to September) on
ECHO. This builder streams one Texas fiscal-year file and keeps the flow
parameter (ICIS parameter 50050, "Flow, in conduit or thru treatment
plant", in million gallons per day) reported at an external outfall
(PERM_FEATURE_TYPE_CODE EXO) at the effluent-gross monitoring location
(codes 1 and EG on ECHO's DMR summary page, read 2026-09-16), with a
numeric value and no no-data indicator. Per permit and outfall it keeps:
the average-type readings (statistical bases ECHO's reference table flags
as monthly-average class — daily average DB, monthly average MK, 30-day
average 3C) as a count of monitoring periods, their mean, low and high and
the last period end; the highest maximum-type reading (daily maximum DD,
2-hour peak 2P); and the permit's limit on the average base where the
file states one value. The extracted flow rows are kept beside the zip
under data/water/raw/echo/ (never in git) so the store rebuilds without
the 36 MB download.

What it is not. A reported flow is what the permittee reported to its
regulator for that period: not plant capacity, not spare capacity, not a
will-serve, and not a measurement of the receiving stream. Values the
permittee qualified (estimated, less-than) are counted and said. The site
line (dmrflow.py) says so.

Source (read 2026-09-16):
  https://echo.epa.gov/files/echodownloads/NPDES_by_state_year/TX_FY<yyyy>_NPDES_DMRS_LIMITS.zip  (refreshed weekly)
  https://echo.epa.gov/tools/data-downloads/icis-npdes-dmr-summary               (field and code definitions)
  https://echo.epa.gov/files/echodownloads/ref_tables/REF_STATISTICAL_BASE.csv   (statistical base codes)

THE DOWNLOAD KEEPS THE NETWORK RULE, AND A BUILD READS THE FILE AS IT IS NOW (2026-12-12). Each fiscal year's file is
streamed under netrule.download: a reset, a timeout, a rate limit or a server error is tried again, three times at
most, a 403 or 407 never, and a body short of the length the server states is a cut download, never kept. Until that day
the file was opened once with no second try, and a file or its extracted rows found under the raw folder were read in
place of a download, however old: ECHO refreshes every file weekly, so a second build on the same machine would have
dated the first build's rows as its own. A build now downloads each year again and writes its rows from that download;
--no-download reads what is kept, as before. Each year's file is recorded in the store as the server dated it.

Usage:
  python3 platform/bulk/build_dmr_flows.py [--fy 2025] [--no-download]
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

import netrule
import storeio

VERSION = "dmr-flows-2"
UA = "Mozilla/5.0 (ACRE AI; discharge monitoring)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "dmr_flows.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "echo")
ZIP_URL = "https://echo.epa.gov/files/echodownloads/NPDES_by_state_year/TX_FY{fy}_NPDES_DMRS_LIMITS.zip"
FLOW_PARAM = "50050"
EFFLUENT_GROSS = {"1", "EG"}
EXTERNAL_OUTFALL = "EXO"
AVG_BASES = {"DB": "daily average", "MK": "monthly average", "3C": "30-day average"}   # REF_STATISTICAL_BASE monthly-average class
MAX_BASES = {"DD": "daily maximum", "2P": "2-hour peak"}
KEEP = ("EXTERNAL_PERMIT_NMBR", "PERM_FEATURE_NMBR", "PERM_FEATURE_TYPE_CODE", "MONITORING_LOCATION_CODE", "PARAMETER_CODE",
        "STATISTICAL_BASE_CODE", "STATISTICAL_BASE_TYPE_CODE", "LIMIT_VALUE_STANDARD_UNITS", "LIMIT_VALUE_QUALIFIER_CODE",
        "STANDARD_UNIT_DESC", "MONITORING_PERIOD_END_DATE", "NMBR_OF_REPORT", "DMR_VALUE_STANDARD_UNITS", "DMR_VALUE_QUALIFIER_CODE", "NODI_CODE")


def _f(s):
    try:
        v = float((s or "").strip())
    except ValueError:
        return None
    return v if v == v else None


def _d(s: str) -> str | None:
    s = (s or "").strip()
    try:
        return _dt.datetime.strptime(s, "%m/%d/%Y").date().isoformat()
    except ValueError:
        return None


def _side(raw_dir: str, fy: int) -> str:
    return os.path.join(raw_dir, f"TX_FY{fy}_flow_rows.json")


def source_file(fy: int, raw_dir: str = RAW_DIR) -> dict:
    """What is recorded of the file a year's rows were written from ({} for rows kept from before 2026-12-12)."""
    try:
        with open(_side(raw_dir, fy), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def extract(fy: int, raw_dir: str = RAW_DIR, do_download: bool = True) -> str | None:
    """The flow rows of the fiscal-year file as raw_dir/TX_FY<fy>_flow_rows.csv.

    A download fetches the year's file afresh under the network rule and writes the rows from it, in place of any kept
    from an earlier build, with a record of the file beside them (source_file()). With no download the rows kept are
    read as they are, or written from a zip kept there, and None is returned where neither is kept."""
    rows_path = os.path.join(raw_dir, f"TX_FY{fy}_flow_rows.csv")
    zpath = os.path.join(raw_dir, f"TX_FY{fy}_NPDES_DMRS_LIMITS.zip")
    if do_download:
        os.makedirs(raw_dir, exist_ok=True)
        info = netrule.download(ZIP_URL.format(fy=fy), zpath, f"ECHO's FY{fy} discharge monitoring file",
                                headers={"User-Agent": UA}, timeout=900)
        record = {"url": ZIP_URL.format(fy=fy), "last_modified": info.get("Last-Modified"),
                  "bytes": os.path.getsize(zpath), "downloaded": _dt.date.today().isoformat()}
    elif os.path.exists(rows_path):
        return rows_path
    elif os.path.exists(zpath):
        record = None
    else:
        return None
    z = zipfile.ZipFile(zpath)
    member = next(n for n in z.namelist() if n.endswith("_DMRS.csv"))
    with z.open(member) as fh, open(rows_path + ".part", "w", encoding="utf-8", newline="") as out:
        rd = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"))
        wr = csv.DictWriter(out, fieldnames=list(KEEP))
        wr.writeheader()
        for r in rd:
            if r.get("PARAMETER_CODE") != FLOW_PARAM:
                continue
            wr.writerow({k: r.get(k) or "" for k in KEEP})
    os.replace(rows_path + ".part", rows_path)
    if record is not None:
        storeio.write_json(_side(raw_dir, fy), record, indent=1, sort_keys=True)
    elif os.path.exists(_side(raw_dir, fy)):
        os.remove(_side(raw_dir, fy))        # rows from a zip found there: another download's record is not theirs
    return rows_path


def aggregate(rows) -> tuple[dict, dict]:
    """{permit/outfall: summary} from flow rows (dicts with the KEEP fields), plus counts of what was dropped."""
    per: dict[str, dict] = {}
    drop = {"not_external_outfall": 0, "not_effluent_gross": 0, "no_value": 0, "not_mgd": 0, "other_base": 0}
    for r in rows:
        if r.get("PERM_FEATURE_TYPE_CODE") != EXTERNAL_OUTFALL:
            drop["not_external_outfall"] += 1
            continue
        if r.get("MONITORING_LOCATION_CODE") not in EFFLUENT_GROSS:
            drop["not_effluent_gross"] += 1
            continue
        if (r.get("STANDARD_UNIT_DESC") or "").strip() != "MGD":
            drop["not_mgd"] += 1
            continue
        v = _f(r.get("DMR_VALUE_STANDARD_UNITS"))
        if v is None or (r.get("NODI_CODE") or "").strip():
            drop["no_value"] += 1
            continue
        base = (r.get("STATISTICAL_BASE_CODE") or "").strip()
        key = f"{(r.get('EXTERNAL_PERMIT_NMBR') or '').strip()}/{(r.get('PERM_FEATURE_NMBR') or '').strip()}"
        e = per.setdefault(key, {"avg": [], "max": [], "avg_limits": set(), "avg_bases": set(), "qualified": 0})
        if (r.get("DMR_VALUE_QUALIFIER_CODE") or "=").strip() != "=":
            e["qualified"] += 1
        end = _d(r.get("MONITORING_PERIOD_END_DATE"))
        if base in AVG_BASES:
            e["avg"].append((end or "", v))
            e["avg_bases"].add(base)
            lim = _f(r.get("LIMIT_VALUE_STANDARD_UNITS"))
            if lim is not None and (r.get("LIMIT_VALUE_QUALIFIER_CODE") or "").strip() in ("<=", "<"):
                e["avg_limits"].add(lim)
        elif base in MAX_BASES:
            e["max"].append((end or "", v))
        else:
            drop["other_base"] += 1
    out = {}
    for key, e in per.items():
        if not e["avg"] and not e["max"]:
            continue
        s: dict = {"qualified_values": e["qualified"]}
        if e["avg"]:
            vals = [v for _, v in e["avg"]]
            ends = sorted(d for d, _ in e["avg"] if d)
            s["avg"] = {"periods": len(vals), "mean_mgd": round(statistics.fmean(vals), 3), "low_mgd": round(min(vals), 3), "high_mgd": round(max(vals), 3),
                        "first_period_end": ends[0] if ends else None, "last_period_end": ends[-1] if ends else None,
                        "bases": sorted(AVG_BASES[b] for b in e["avg_bases"])}
            if len(e["avg_limits"]) == 1:
                s["avg"]["limit_mgd"] = next(iter(e["avg_limits"]))
        if e["max"]:
            d, v = max(e["max"], key=lambda t: (t[1], t[0]))
            s["max"] = {"readings": len(e["max"]), "highest_mgd": round(v, 3), "period_end": d or None}
        out[key] = s
    return dict(sorted(out.items())), drop


def closed(fy: int, today: _dt.date | None = None) -> bool:
    """Has federal fiscal year `fy` (October to September) ended?

    A closed year is not a final one: ECHO refreshes every state-year file
    weekly, and late reports land in years long closed. This answers only
    whether the year's last monitoring period has passed, which is what
    makes one year's mean comparable with another's.
    """
    return (today or _dt.date.today()) > _dt.date(fy, 9, 30)


def build(fy, out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    """One store over one or more fiscal years.

    `outfalls` carries the headline summary from the newest CLOSED year, so
    the figure a site line quotes is a whole year's reporting. Every year
    asked for, closed or not, is kept under that outfall's `years` — a year
    still running has fewer monitoring periods in it, and its mean is not
    the same kind of number as a closed year's.
    """
    fys = sorted({fy} if isinstance(fy, int) else set(fy))
    by_year, drops, rows_seen = {}, {}, {}
    for y in fys:
        rows_path = extract(y, raw_dir, do_download)
        if rows_path is None:
            raise SystemExit(f"no DMR file for FY{y} under {raw_dir} and downloading is off")
        with open(rows_path, encoding="utf-8", newline="") as fh:
            by_year[y], drops[y] = aggregate(csv.DictReader(fh))
        rows_seen[y] = len(by_year[y])

    shut = [y for y in fys if closed(y)]
    head_y = max(shut) if shut else max(fys)

    outfalls: dict[str, dict] = {}
    for key in sorted({k for y in fys for k in by_year[y]}):
        rec = dict(by_year[head_y].get(key) or {})
        rec["years"] = {str(y): by_year[y][key] for y in fys if key in by_year[y]}
        rec["headline_fiscal_year"] = head_y if key in by_year[head_y] else None
        outfalls[key] = rec

    today = _dt.date.today().isoformat()
    head = by_year[head_y]
    meta = {"version": VERSION, "retrieved": today,
            "fiscal_years": fys, "headline_fiscal_year": head_y,
            "closed_fiscal_years": shut,
            "open_fiscal_years": [y for y in fys if y not in shut],
            "fiscal_year": head_y,
            "period": f"{head_y - 1}-10-01 to {head_y}-09-30 (federal fiscal year)",
            "what_closed_means": ("a closed fiscal year is one whose last monitoring period has passed. It is not a final "
                                  "one: ECHO refreshes every state-year file weekly and late reports land in years long "
                                  "closed. A year still running holds fewer monitoring periods, so its mean is not "
                                  "comparable with a closed year's and is never the headline."),
            "source_urls": {str(y): ZIP_URL.format(fy=y) for y in fys},
            "source_files": {str(y): source_file(y, raw_dir) for y in fys},
            "source_url": ZIP_URL.format(fy=head_y),
            "definitions": "https://echo.epa.gov/tools/data-downloads/icis-npdes-dmr-summary",
            "parameter": "50050 Flow, in conduit or thru treatment plant", "units": "million gallons per day (MGD)",
            "filters": {"feature_type": EXTERNAL_OUTFALL, "monitoring_location": sorted(EFFLUENT_GROSS),
                        "average_bases": AVG_BASES, "maximum_bases": MAX_BASES},
            "outfalls": len(head), "permits": len({k.split("/")[0] for k in head}),
            "with_average": sum(1 for s in head.values() if "avg" in s),
            "with_maximum": sum(1 for s in head.values() if "max" in s),
            "outfalls_any_year": len(outfalls),
            "outfalls_by_year": {str(y): rows_seen[y] for y in fys},
            "dropped_rows": drops[head_y],
            "dropped_rows_by_year": {str(y): drops[y] for y in fys},
            "note": ("what each permittee reported to its regulator for the monitoring periods in the fiscal year: a mean of the reported average-type "
                     "flows, their range, the highest maximum-type reading and the stated limit on the average base. Not plant capacity, not spare "
                     "capacity, not a will-serve, not a stream measurement. Read at render time by the outfalls line through dmrflow.py.")}
    storeio.write_json(out_path, {"meta": meta, "outfalls": outfalls})
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fy", default="2024,2025,2026",
                    help="one fiscal year or a comma-separated list; the newest CLOSED one becomes the headline")
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build([int(y) for y in str(a.fy).split(",") if y.strip()], do_download=not a.no_download)
    print(f"FY{m['fiscal_years']}, headline FY{m['headline_fiscal_year']}"
          + (f" (FY{m['open_fiscal_years']} still open)" if m["open_fiscal_years"] else "")
          + f": {m['outfalls']} outfalls of {m['permits']} permits in the headline year "
            f"({m['with_average']} with average flows, {m['with_maximum']} with maxima), "
            f"{m['outfalls_any_year']} across all years; dropped {m['dropped_rows']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
