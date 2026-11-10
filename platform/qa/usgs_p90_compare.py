"""The 90th percentile computed from USGS's daily values (usgs_doy_stats.json.gz) held to WaterServices' own, while the
service still answers (round 8, step 74).

    python3 platform/qa/usgs_p90_compare.py OUT.json [--raw DIR] [--keep data/water/usgs_waterservices_p90.json]

WHY ITS 90TH WAS MISSED. WaterServices' statistics service fills the daily 90th only when asked for every statistic
(statTypeCd=all). Asked for p90 by name, as the old conditions build asked for each percentile, it answers with the
column blank: so round 7 read "no 90th published" at every site (checked again 2026-11-02 at six gauges).

WHAT IT DOES.
  * The sites: every gauge in gauge_conditions.json.gz with a percentile table.
  * WaterServices' daily statistics for them, ten sites a request, kept as the service gave them (RDB text) under DIR
    (default data/water/raw/waterservices_stats/, git-ignored), and read from there when present.
  * Each site is paired with the series the computed store reproduces: its one series, or, where WaterServices holds
    more than one, the one whose medians the store matches most often.
  * Every day's 90th, 20th and 80th (and the six percentiles and the mean round 7 compared) is classed as
    usgs_doy_compare.py classes a figure: same, last_place, close, one_more_year, other_years or differs.
  * A site matches where every 90th it publishes is same, last_place or one_more_year, and neither side publishes a
    90th the other leaves blank.
  * With --keep, WaterServices' 90th for each site that does not match is written to the path given, with the day it
    was read and each differing day, for build_gauge_conditions.py to use in place of the computed 90th there.

Nothing else here writes a store, and nothing on the refresh schedule calls WaterServices: this is run by hand.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import gzip
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa                       # noqa: E402
import usgs_doy_compare as U                 # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOY = os.path.join(ROOT, "data", "water", "usgs_doy_stats.json.gz")
CONDITIONS = os.path.join(ROOT, "data", "water", "gauge_conditions.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "waterservices_stats")
URL = ("https://waterservices.usgs.gov/nwis/stat/?format=rdb&statReportType=daily&statTypeCd=all&parameterCd=00060"
       "&sites={sites}")
STATS = ("p90", "p20", "p80", "p05", "p10", "p25", "p50", "p75", "p95", "mean")
MATCHING = ("same", "last_place", "one_more_year")


def fetch(sites: list[str], raw: str, log=print) -> str:
    """The service's RDB text for every site, ten a request, cached under raw; the day the first was read."""
    os.makedirs(raw, exist_ok=True)
    index = os.path.join(raw, "index.json")
    held = json.load(open(index, encoding="utf-8")) if os.path.exists(index) else {}
    if held.get("sites") == sites and all(os.path.exists(os.path.join(raw, f"batch_{i // 10:03d}.rdb"))
                                          for i in range(0, len(sites), 10)):
        return held["read"]
    read = dt.date.today().isoformat()
    for i in range(0, len(sites), 10):
        body = qa.get(URL.format(sites=",".join(sites[i:i + 10])), timeout=180)
        if not body.lstrip().startswith(b"#"):
            raise SystemExit(f"WaterServices answered batch {i // 10} with no RDB header: nothing is compared")
        with open(os.path.join(raw, f"batch_{i // 10:03d}.rdb"), "wb") as fh:
            fh.write(body)
        log(f"  {min(i + 10, len(sites))}/{len(sites)} sites read")
        time.sleep(0.5)
    with open(index, "w", encoding="utf-8") as fh:
        json.dump({"sites": sites, "read": read}, fh)
    return read


def parse(raw: str) -> dict:
    """{site: {ts_id: {"MM-DD": row}}} from the cached RDB batches."""
    out: dict = collections.defaultdict(dict)
    for path in sorted(glob.glob(os.path.join(raw, "batch_*.rdb"))):
        head = None
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("#") or not line.strip():
                    continue
                cells = line.rstrip("\n").split("\t")
                if head is None:
                    head = cells
                    continue
                if cells[0] == "5s":                      # the RDB column-format line
                    continue
                r = dict(zip(head, cells))
                md = f"{int(r['month_nu']):02d}-{int(r['day_nu']):02d}"
                out[r["site_no"]].setdefault(r["ts_id"], {})[md] = r
    return out


def _num(v):
    return float(v) if v not in (None, "") else None


def compare(mine: dict, ws: dict, sites: list[str]) -> dict:
    F, ms = mine["meta"]["fields"], mine["sites"]
    tally = {k: collections.Counter() for k in STATS}
    blanks = {k: collections.Counter() for k in STATS}
    by_site, unpaired = {}, []
    for no in sites:
        m, cands = ms.get(no), ws.get(no) or {}
        if m is None or not cands:
            unpaired.append({"site": no, "computed": m is not None, "waterservices_series": sorted(cands)})
            continue

        def same_p50(ts, m=m, cands=cands):
            n = 0
            for md, row in m["days"].items():
                a, w = dict(zip(F, row)).get("p50"), cands[ts].get(md)
                b = _num(w.get("p50_va")) if w else None
                n += a is not None and b is not None and abs(a - b) <= 1e-9 * max(1.0, abs(b))
            return n
        series = max(sorted(cands), key=same_p50) if len(cands) > 1 else next(iter(cands))
        t, per, days = cands[series], collections.Counter(), []
        for md, row in sorted(m["days"].items()):
            r, w = dict(zip(F, row)), t.get(md)
            if w is None:
                per["day_missing_at_waterservices"] += 1
                continue
            dy = (r["years"] or 0) - int(w.get("count_nu") or 0)
            for k in STATS:
                a, b = r.get(k), _num(w.get(f"{k}_va"))
                if a is None and b is None:
                    blanks[k]["both"] += 1
                    continue
                if a is None or b is None:
                    side = "waterservices_only" if a is None else "here_only"
                    blanks[k][side] += 1
                    if k == "p90":
                        per[f"p90_{side}"] += 1
                        days.append({"day": md, "computed": a, "waterservices": b, "years_here": r["years"],
                                     "years_waterservices": int(w.get("count_nu") or 0), "kind": side})
                    continue
                c = U.classify(a, b, dy)
                tally[k][c] += 1
                if k == "p90":
                    per[c] += 1
                    if c not in MATCHING:
                        days.append({"day": md, "computed": a, "waterservices": b, "years_here": r["years"],
                                     "years_waterservices": int(w.get("count_nu") or 0), "kind": c})
        by_site[no] = {"series_at_waterservices": len(cands), "waterservices_series": series, "p90": dict(per),
                       "matches": not days, "differing_days": days,
                       "waterservices_p90": {md: _num(w.get("p90_va")) for md, w in sorted(t.items())}}
    return {"tally": {k: dict(v) for k, v in tally.items()}, "blanks": {k: dict(v) for k, v in blanks.items()},
            "by_site": by_site, "unpaired": unpaired}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("--raw", default=RAW)
    ap.add_argument("--keep", help="write WaterServices' 90th for the sites that do not match to this path")
    a = ap.parse_args(argv)
    mine = json.load(gzip.open(DOY, "rt", encoding="utf-8"))
    cond = json.load(gzip.open(CONDITIONS, "rt", encoding="utf-8"))
    sites = sorted(s["no"] for s in cond["sites"] if s.get("percentile_series"))
    read = fetch(sites, a.raw)
    res = compare(mine, parse(a.raw), sites)
    bs = res["by_site"]
    not_matching = {no: v for no, v in bs.items() if not v["matches"]}
    summary = {"read": read, "computed_built": mine["meta"].get("built"), "sites": len(sites), "compared": len(bs),
               "matching_p90": len(bs) - len(not_matching), "not_matching_p90": sorted(not_matching),
               "tally": res["tally"], "blanks": res["blanks"], "unpaired": res["unpaired"]}
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump({**summary, "by_site": {no: {k: v for k, v in s.items() if k != "waterservices_p90"} for no, s in bs.items()}},
                  fh, indent=1)
    for k in STATS:
        print(f"{k}: {res['tally'][k]} blanks {res['blanks'][k]}")
    print(f"{len(bs)} of {len(sites)} sites compared; the 90th matches at {len(bs) - len(not_matching)}"
          + (f", not at {', '.join(sorted(not_matching))}" if not_matching else ""))
    for no, v in sorted(not_matching.items()):
        print(f"  {no}: {v['p90']}; " + "; ".join(f"{d['day']} {d['computed']} here, {d['waterservices']} at WaterServices "
                                               f"({d['years_here']} years against {d['years_waterservices']})" for d in v["differing_days"][:4]))
    if a.keep:
        keep = {"meta": {"version": "usgs-waterservices-p90-1",
                         "source": "USGS WaterServices daily statistics (statTypeCd=all), parameter 00060, read " + read,
                         "read": read, "computed_built": mine["meta"].get("built"),
                         "why": ("the sites whose 90th percentile computed from USGS's daily values (usgs_doy_stats.json.gz) "
                                 "does not match WaterServices' on every day: build_gauge_conditions.py uses WaterServices' "
                                 "90th at these sites, as read, and the computed one everywhere else (round 8, step 74)"),
                         "rule": ("a site matches where every 90th it publishes is the same, one unit apart in the last place, "
                                  "or on a day standing on one more approved year here; and neither side publishes a 90th the "
                                  "other leaves blank"),
                         "sites_compared": len(bs), "sites_matching": len(bs) - len(not_matching)},
                "sites": {no: {"series": v["waterservices_series"], "differing_days": v["differing_days"],
                               "p90": v["waterservices_p90"]} for no, v in sorted(not_matching.items())}}
        with open(a.keep, "w", encoding="utf-8") as fh:
            json.dump(keep, fh, indent=1, sort_keys=False)
            fh.write("\n")
        print(f"→ {a.keep}: WaterServices' 90th kept at {len(not_matching)} site(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
