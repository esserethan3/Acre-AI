"""The day-of-year statistics computed from USGS's daily values (build_usgs_doy_stats.py) held to WaterServices' own, as
the held stores read them before it retires (round 7, step 63).

    python3 platform/qa/usgs_doy_compare.py DOY_STORE GAUGE_CONDITIONS_ROWS FLOW_STATS OUT.json [RAW_DIR [GAUGE_CONDITIONS]]

    DOY_STORE              data/water/usgs_doy_stats.json.gz
    GAUGE_CONDITIONS_ROWS  gauge_conditions_rows.json.gz as built on WaterServices' tables (read 2026-10-31)
    FLOW_STATS             flow_stats.json as built on WaterServices' tables (read 2026-09-16)
    RAW_DIR                data/water/raw/usgs_daily (default): the cached daily values, to name a tie's cause
    GAUGE_CONDITIONS       the facts store of the same build as GAUGE_CONDITIONS_ROWS: each table's first and last year

Two of WaterServices' readings are held:
  * the gauge conditions' rows: each gauge's 366-day table, the 5th to 95th percentiles, the mean and the years behind
    each day;
  * the flow statistics: each site's summary, its span of water years, the lowest and highest day-of-year median, the
    median of the daily 10th percentiles, the days whose 10th percentile or median is zero, and the record minimum with
    its water year.

Each figure gets one of these:
  same              equal to WaterServices' figure, both rounded as USGS rounds discharge statistics;
  last_place        one unit apart in the last place: a half at the rounding place, which WaterServices resolves by
                    digits it holds and does not publish;
  close             further apart, but within 2.5%, or 0.01 cfs where the flow is under a cubic foot a second;
  one_more_year     the day stands on one more approved water year here than in WaterServices' table: approval moved on
                    since it was computed, so the figures may differ;
  other_years       the day's count of years differs otherwise (named per site and day);
  differs           the same years and still outside both: listed in full, site by site.
A summary's record-minimum year that differs is checked in the cached daily values: where WaterServices' water year also
holds the record low, the cause is a tie (zero flow reached in more than one year), which WaterServices breaks by values
it holds to more places than it publishes, and this store breaks by taking the earliest year. Any other summary figure
that differs from the flow statistics (read 2026-09-16) is recomputed from WaterServices' own tables of 2026-10-31 where
the gauge has one: where those give the computed figure, WaterServices itself moved between its two readings; where the
days that differ are each one unit from zero (0.01 against 0.00), the cause is the last place. A spring has no table in
the conditions reading, so its differences are named, not explained, here. Nothing here writes a store.
"""
import csv
import gzip
import json
import math
import os
import statistics
import sys

TOL, ABS = 0.025, 0.01
STATS = ("p05", "p10", "p25", "p50", "p75", "p95", "mean")


def close(a, b) -> bool:
    return abs(a - b) <= ABS or abs(a - b) <= TOL * abs(b)


def last_unit(x: float) -> float:
    """One unit in the last place USGS's rounding keeps for x: 0.01 under 1 cfs, then two figures under 100, three above."""
    a = abs(x)
    if a < 1:
        return 0.01
    return 10.0 ** (math.floor(math.log10(a)) - (2 if a < 100 else 3) + 1)


def last_place(a, b) -> bool:
    u = max(last_unit(a), last_unit(b))
    return abs(abs(a - b) - u) <= 1e-9 * max(1.0, abs(b)) or abs(abs(a - b) - min(last_unit(a), last_unit(b))) <= 1e-9 * max(1.0, abs(b))


def classify(a, b, dy) -> str:
    if dy not in (0, 1):
        return "other_years"
    if abs(a - b) <= 1e-9 * max(1.0, abs(b)):
        return "same"
    if last_place(a, b):
        return "last_place"
    if dy == 1:
        return "one_more_year"
    return "close" if close(a, b) else "differs"


def years_at_value(raw_dir: str, site: str, series: str, from_wy: int, value: float) -> set:
    """The water years in which the site's approved daily values reach `value`, from the cached daily values."""
    path = os.path.join(raw_dir, f"{site}.csv.gz")
    out = set()
    if not os.path.exists(path):
        return out
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for ts, day, v, appr in csv.reader(fh):
            if ts != series or appr != "A":
                continue
            y, m = int(day[:4]), int(day[5:7])
            wy = y + 1 if m >= 10 else y
            if wy >= from_wy and float(v) == value:
                out.add(wy)
    return out


def main() -> int:
    mine = json.load(gzip.open(sys.argv[1], "rt", encoding="utf-8"))
    rows = json.load(gzip.open(sys.argv[2], "rt", encoding="utf-8"))
    fs = json.load(open(sys.argv[3], encoding="utf-8"))
    raw_dir = sys.argv[5] if len(sys.argv) > 5 else os.path.join("data", "water", "raw", "usgs_daily")
    ends = {}
    if len(sys.argv) > 6:
        ends = {g["no"]: (g.get("percentile_series") or {}).get("end") for g in json.load(gzip.open(sys.argv[6], "rt", encoding="utf-8"))["sites"]}
    F = mine["meta"]["fields"]
    ms = mine["sites"]
    out = {"read": {"computed": mine["meta"].get("built"), "gauge_conditions_tables": (rows.get("meta") or {}).get("retrieved"),
                    "flow_stats": (fs.get("meta") or {}).get("built")}}
    # 1. the 366-day tables
    kinds = ("same", "last_place", "close", "one_more_year", "other_years", "differs")
    tally = {k: {c: 0 for c in kinds} for k in STATS}
    blanks = {"both": 0, "here_only": 0, "waterservices_only": 0}
    blank_cases = []
    day_years = {"same": 0, "one_more_here": 0, "other": 0, "day_missing_here": 0}
    other_years, differs, by_site = [], [], {}
    no_site = []
    for s in rows["sites"]:
        m = ms.get(s["no"])
        if m is None:
            no_site.append(s["no"])
            continue
        for md, t in sorted((s.get("percentiles_by_day") or {}).items()):
            row = m["days"].get(md)
            if row is None:
                day_years["day_missing_here"] += 1
                continue
            r = dict(zip(F, row))
            dy = (r["years"] or 0) - (t.get("years") or 0)
            day_years["same" if dy == 0 else "one_more_here" if dy == 1 else "other"] += 1
            if dy not in (0, 1):
                other_years.append({"site": s["no"], "day": md, "years_here": r["years"], "years_waterservices": t.get("years")})
            for k in STATS:
                a, b = r.get(k), t.get(k)
                if a is None or b is None:
                    if a is None and b is None:
                        blanks["both"] += 1
                    else:
                        blanks["here_only" if a is None else "waterservices_only"] += 1
                        if len(blank_cases) < 200:
                            blank_cases.append({"site": s["no"], "day": md, "stat": k, "here": a, "waterservices": b,
                                                "years_here": r["years"], "years_waterservices": t.get("years")})
                    continue
                c = classify(a, b, dy)
                tally[k][c] += 1
                if c == "differs":
                    differs.append({"site": s["no"], "day": md, "stat": k, "waterservices": b, "computed": a, "years": r["years"],
                                    "off": round(abs(a - b) / max(abs(b), 1e-9), 4)})
                    by_site[s["no"]] = by_site.get(s["no"], 0) + 1
    differs.sort(key=lambda d: -d["off"])
    total = {k: sum(v.values()) for k, v in tally.items()}
    out["tables"] = {
        "sites_compared": len(rows["sites"]) - len(no_site), "sites_not_computed": no_site,
        "by_cause": tally,
        "share_same": {k: round(v["same"] / total[k], 4) if total[k] else None for k, v in tally.items()},
        "share_same_or_last_place": {k: round((v["same"] + v["last_place"]) / total[k], 4) if total[k] else None for k, v in tally.items()},
        "blank": blanks, "blank_cases": blank_cases, "day_years": day_years, "other_years": other_years,
        "differs_by_site": dict(sorted(by_site.items(), key=lambda kv: -kv[1])), "differs": differs}
    # 2. the summaries
    keys = ("from", "to", "p50_low_cfs", "p50_high_cfs", "p10_median_cfs", "p10_zero_days", "p50_zero_days", "record_min_cfs", "record_min_year")
    ws_tables = {s["no"]: s.get("percentiles_by_day") for s in rows["sites"] if s.get("percentiles_by_day")}

    def from_tables(no, k):
        """The summary figure from WaterServices' own tables of the conditions reading, where it can be had from them."""
        t = ws_tables.get(no)
        if not t:
            return None
        p50 = [d["p50"] for d in t.values() if d.get("p50") is not None]
        p10 = [d["p10"] for d in t.values() if d.get("p10") is not None]
        return {"p50_low_cfs": min(p50) if p50 else None, "p50_high_cfs": max(p50) if p50 else None,
                "p10_median_cfs": round(statistics.median(p10), 2) if p10 else None,
                "p10_zero_days": sum(1 for v in p10 if v == 0), "p50_zero_days": sum(1 for v in p50 if v == 0)}.get(k)
    agree = {k: [0, 0] for k in keys}
    diffs = []
    for no, f in sorted(fs["sites"].items()):
        m = ms.get(no)
        if m is None:
            continue
        days = [dict(zip(F, v)) for _md, v in sorted(m["days"].items())]
        p50 = [d["p50"] for d in days if d["p50"] is not None]
        p10 = [d["p10"] for d in days if d["p10"] is not None]
        mins = [(d["min"], d["min_wy"]) for d in days if d["min"] is not None]
        rec = min(mins) if mins else (None, None)
        got = {"from": min(d["begin_wy"] for d in days), "to": max(d["end_wy"] for d in days),
               "p50_low_cfs": min(p50) if p50 else None, "p50_high_cfs": max(p50) if p50 else None,
               "p10_median_cfs": round(statistics.median(p10), 2) if p10 else None,
               "p10_zero_days": sum(1 for v in p10 if v == 0), "p50_zero_days": sum(1 for v in p50 if v == 0),
               "record_min_cfs": rec[0], "record_min_year": rec[1]}
        for k in keys:
            a, b = got[k], f.get(k)
            if b is None and a is None:
                continue
            agree[k][1] += 1
            cause = None
            if a is None or b is None:
                ok = False
            elif k in ("from", "to", "p10_zero_days", "p50_zero_days", "record_min_year"):
                ok = a == b
            else:
                ok = close(a, b) or last_place(a, b)
            if not ok and k == "to" and a == (b or 0) + 1:
                ok, cause = True, "a water year approved since WaterServices' reading"
            if not ok and k == "to" and ends.get(no) is not None and a == ends[no]:
                cause = f"WaterServices moved: its 2026-10-31 tables end in {ends[no]}"
            if not ok and k in ("p50_low_cfs", "p50_high_cfs", "p10_median_cfs", "p10_zero_days", "p50_zero_days"):
                w = from_tables(no, k)
                if w is not None and (a == w if k.endswith("_days") else (close(a, w) or last_place(a, w))):
                    cause = f"WaterServices moved: its 2026-10-31 tables give {w}"
                elif w is not None and k.endswith("_zero_days"):
                    pk = k[:3]
                    t = ws_tables.get(no) or {}
                    flips = [md for md, r in m["days"].items() if md in t and t[md].get(pk) is not None
                             and (dict(zip(F, r))[pk] == 0) != (t[md][pk] == 0)]
                    if flips and all(abs((dict(zip(F, m["days"][md]))[pk] or 0) - (t[md][pk] or 0)) <= 0.01 + 1e-9 for md in flips):
                        cause = f"the last place: on {', '.join(sorted(flips))} the {pk[1:]}th percentile is 0.01 on one side and 0.00 on the other"
            if not ok and not cause and fs["sites"][no].get("kind") == "spring":
                cause = "a spring: no table in the conditions reading to explain it (named in the status doc)"
            if not ok and k == "record_min_year" and rec[0] is not None and b in years_at_value(raw_dir, no, m["series"], m["from_wy"], rec[0]):
                cause = "tie: the record low is reached in both water years; this store takes the earliest"
            agree[k][0] += ok
            if not ok or cause:
                diffs.append({"site": no, "stat": k, "waterservices": b, "computed": a, **({"cause": cause} if cause else {})})
    out["summaries"] = {"agree": {k: f"{v[0]:,} of {v[1]:,}" for k, v in agree.items()},
                        "record_min_year_ties": sum(1 for d in diffs if d["stat"] == "record_min_year" and d.get("cause", "").startswith("tie")),
                        "waterservices_moved": sum(1 for d in diffs if d.get("cause", "").startswith("WaterServices moved")),
                        "last_place_at_zero": sum(1 for d in diffs if d.get("cause", "").startswith("the last place")),
                        "springs_named": sum(1 for d in diffs if d.get("cause", "").startswith("a spring")),
                        "unexplained": [d for d in diffs if not d.get("cause")],
                        "differences": diffs}
    with open(sys.argv[4], "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("tables, the same figure:", json.dumps(out["tables"]["share_same"]))
    print("tables, the same or one unit in the last place:", json.dumps(out["tables"]["share_same_or_last_place"]))
    print("tables by cause:", json.dumps({k: v for k, v in tally.items()}))
    print("day years:", day_years, "| blanks:", blanks, "| sites not computed:", len(no_site), "| differs at", len(by_site), "sites")
    print("summaries:", json.dumps(out["summaries"]["agree"]), "| record-minimum-year ties:", out["summaries"]["record_min_year_ties"],
          "| WaterServices moved:", out["summaries"]["waterservices_moved"], "| last place at zero:", out["summaries"]["last_place_at_zero"],
          "| springs named:", out["summaries"]["springs_named"], "| unexplained:", len(out["summaries"]["unexplained"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
