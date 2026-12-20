"""Groundwater observations round a scene (brief section 19): the water wells the Texas Water Development Board's
Groundwater Database (GWDB) holds within a radius of the property, the water levels measured at each over the years,
and the water-quality samples taken at each. Kept small in data/subsurface/groundwater, cut from the GWDB tables held
on this machine (data/gwdb/*.parquet, git-ignored, written by platform/bulk/build_gwdb.py from TWDB's nightly download).

    python3 platform/subsurface/groundwater.py --name martin-sec70 --lat 32.42992 --lon -101.890252 --miles 15

A water level is one depth to water below the land surface, measured at one well on one day, with TWDB's status for it
("Publishable", "Questionable", "No Measurement"), the method and the measuring agency. A reading whose source row
carries a remark may not be a static level (the remark is not held); a change at a well is reckoned only from
publishable readings without one. A row with no measurement is counted, never read as a depth of nought.

A sample is one well's water on one date, as TWDB holds it. Six analytes are kept: total dissolved solids, chloride,
sulfate, nitrate as nitrogen, fluoride and arsenic, each from TWDB's own parameter codes, a total determination before
a dissolved one, and nitrate reported as NO3 converted to nitrogen (the factor is stated). A result reported as less
than a limit is kept as that limit, never as a concentration; "not detected" is kept as that. The salinity classes are
TWDB's (its BRACS lookup), and the standards beside them EPA's as the GWDB chemistry store states them; only a measured
value is compared with a standard.

Kept: the state well number, the well's location and how it was fixed, its land surface elevation and how that was
found, its depth, aquifer, type and use, and the year drilled. Not kept: the owner, the driller, other well numbers
and the remarks, which build_gwdb.py never reads past its parser.

What this is not: the property's own water, depth to water or quality; proof of a sustainable supply; or a sign that
any oil or gas well is hydraulically connected with, or has affected, a water well. TWDB: most well locations are not
verified by state staff and may be inaccurate.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import math
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
GWDB = os.path.join(ROOT, "data", "gwdb")
CHEM = os.path.join(ROOT, "data", "water", "gwdb_chemistry.json")
BRACS = os.path.join(ROOT, "data", "water", "bracs.json")
OUT_DIR = os.path.join(ROOT, "data", "subsurface", "groundwater")
VERSION = "subsurface-groundwater-1"
MI_FT = 5280.0
RADIUS_MI = 10.0
MAX_MI = 15.0
SAME_PLACE_FT = 2640.0     # an extract serves a scene whose origin lies within half a mile of the extract's centre
WINDOW_YEARS = (5, 10, 20)
WINDOW_MIN_WELLS = 3
SERIES_MIN = 2
NO3_TO_N = 14.0067 / 62.0049
# analyte -> TWDB parameter codes, most preferred first: a total before a dissolved determination (a supply treats the
# total), a measured residue before a sum of constituents, nitrate as N before nitrate as NO3, then nitrite plus nitrate
CODES = {
    "tds": ("70300", "70301"),
    "chloride": ("00940", "00941"),
    "sulfate": ("00945", "00946"),
    "nitrate_n": ("00620", "00618", "71850", "71852", "71851", "00631"),
    "fluoride": ("00951", "00950"),
    "arsenic": ("01002", "01000"),
}
AS_NO3 = ("71850", "71851", "71852")
UNITS = {"tds": "mg/L", "chloride": "mg/L", "sulfate": "mg/L", "nitrate_n": "mg/L as N", "fluoride": "mg/L",
         "arsenic": "ug/L"}
LABELS = {"tds": "total dissolved solids", "chloride": "chloride", "sulfate": "sulfate", "nitrate_n": "nitrate as N",
          "fluoride": "fluoride", "arsenic": "arsenic"}
STATUS = {"Publishable": "P", "Questionable": "Q", "No Measurement": "N"}
LEVEL_ROW = ["date", "depth_ft", "water_elevation_ft", "status", "method", "remark", "agency"]
IS_NOT = ("measured at water wells near the property, as TWDB's Groundwater Database holds them: not the property's "
          "own water, depth to water or quality; not proof of a sustainable supply; and not a sign that any oil or gas "
          "well is hydraulically connected with, or has affected, a water well. TWDB: most well locations are not "
          "verified by state staff and may be inaccurate")

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(HERE))
    from subsurface import geodesy  # noqa: E402
else:
    from . import geodesy


# ------------------------------------------------------------------------------------------------------- building ---

def _jload(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _result(code: str, flag: str | None, value: float | None) -> dict:
    """One analyte's result as kept: a value, a limit it was less than, a value it was more than, or not detected."""
    conv = code in AS_NO3
    v = None if value is None else (round(value * NO3_TO_N, 4) if conv else value)
    out: dict = {"code": code}
    if conv:
        out["conv"] = True
    if flag == "<":
        out.update({"lt": True, "limit": v} if v is not None else {"lt": True})
    elif flag == ">":
        out.update({"gt": True, "v": v})
    elif flag == "not detected":
        out.update({"nd": True, **({"limit": v} if v is not None else {})})
    elif flag == "present":
        out["present"] = True
    else:
        out["v"] = v
        if flag:
            out["f"] = flag
    return out


def _informative(r: dict) -> bool:
    return r.get("v") is not None or r.get("lt") is True


def _sample_results(rows: list) -> dict:
    """{analyte: result} for one sample's rows [(code, flag, value)], each analyte from its preferred code that says
    something, else its preferred code."""
    by = {}
    for code, flag, value in rows:
        by.setdefault(code, (flag, value))
    out = {}
    for an, codes in CODES.items():
        have = [c for c in codes if c in by]
        if not have:
            continue
        res = [(c, _result(c, *by[c])) for c in have]
        pick = next((r for c, r in res if _informative(r)), res[0][1])
        out[an] = pick
    return out


def build(name: str, lat: float, lon: float, miles: float, gwdb: str = GWDB, log=print) -> dict:
    import duckdb

    for t in ("wells", "levels", "quality"):
        if not os.path.exists(os.path.join(gwdb, f"{t}.parquet")):
            raise FileNotFoundError(f"the GWDB {t} table is not held on this machine (platform/bulk/build_gwdb.py)")
    if not 1 <= miles <= MAX_MI:
        raise ValueError(f"miles is 1 to {MAX_MI:g}")
    t0 = time.time()
    frame = geodesy.Frame(round(lat, 6), round(lon, 6))
    half = miles * MI_FT * 1.02
    lon0, lat0 = frame.to_geo(-half, -half)
    lon1, lat1 = frame.to_geo(half, half)
    con = duckdb.connect()
    pq = {t: os.path.join(gwdb, f"{t}.parquet").replace("'", "''") for t in ("wells", "levels", "quality")}
    cols = ["well", "county", "gcd", "aquifer", "classification", "lat", "lon", "coordinate_source", "well_depth_ft",
            "land_elev_ft", "land_elev_method", "well_type", "well_use", "drilled", "current_level_well",
            "current_quality_well"]
    found = con.execute(f"select {', '.join(cols)} from read_parquet('{pq['wells']}') "
                        "where lat between ? and ? and lon between ? and ?", [lat0, lat1, lon0, lon1]).fetchall()
    wells = {}
    for r in found:
        w = dict(zip(cols, r))
        if w["lat"] is None or w["lon"] is None:
            continue
        x, y = frame.to_local(float(w["lon"]), float(w["lat"]))
        if math.hypot(x, y) > miles * MI_FT:
            continue
        wells[str(w.pop("well")).strip()] = w
    log(f"  {len(wells):,} GWDB wells within {miles:g} mi")
    con.execute("create temp table ids (well varchar)")
    con.executemany("insert into ids values (?)", [(k,) for k in wells])
    levels: dict = {}
    for wid, d, dep, el, st, meth, rem, ag in con.execute(
            f"select l.well, l.date, l.depth_ft, l.water_elev_ft, l.status, l.method, l.questionable, l.agency "
            f"from read_parquet('{pq['levels']}') l join ids using (well) order by l.well, l.date").fetchall():
        if not d:
            continue
        levels.setdefault(str(wid).strip(), []).append(
            [str(d)[:10], dep, el, STATUS.get(st or "", st), meth, 1 if rem else 0, ag])
    codes = sorted({c for cs in CODES.values() for c in cs})
    qrows = con.execute(
        f"select q.well, q.date, q.sample_no, q.reliability, q.sampled_aquifer, q.code, q.flag, q.value "
        f"from read_parquet('{pq['quality']}') q join ids using (well) where q.date is not null and q.code in "
        f"({', '.join('?' for _ in codes)}) order by q.well, q.date, q.sample_no", codes).fetchall()
    grouped: dict = {}
    dropped = 0
    for wid, d, sno, rel, saq, code, flag, value in qrows:
        if flag == "value affected by contamination":
            dropped += 1
            continue
        key = (str(wid).strip(), str(d)[:10], sno)
        g = grouped.setdefault(key, {"rel": rel, "aq": saq, "rows": []})
        g["rows"].append((code, flag, value))
    quality: dict = {}
    for (wid, d, _sno), g in sorted(grouped.items(), key=lambda kv: (kv[0][0], kv[0][1], str(kv[0][2]))):
        res = _sample_results(g["rows"])
        if res:
            quality.setdefault(wid, []).append({"d": d, "rel": g["rel"], "aq": g["aq"], "a": res})
    gm = _jload(os.path.join(gwdb, "gwdb.meta.json"))
    limits = {a: v for a, v in ((_jload(CHEM).get("meta") or {}).get("limits") or {}).items() if a in CODES}
    classes = (_jload(BRACS).get("meta") or {}).get("tds_classes") or []
    out = {
        "meta": {
            "version": VERSION,
            "name": name,
            "built": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "center": [lon, lat],
            "miles": miles,
            "source": gm.get("source") or "Texas Water Development Board, Groundwater Database (GWDB)",
            "source_url": gm.get("source_url"),
            "source_page": gm.get("source_page"),
            "retrieved": gm.get("retrieved"),
            "zip_last_modified": gm.get("zip_last_modified"),
            "zip_sha256": gm.get("zip_sha256"),
            "parsed_by": gm.get("transformation_version"),
            "disclaimer": gm.get("disclaimer"),
            "not_kept": (gm.get("not_kept") or []) + ["the remarks on water-level and quality rows"],
            "level_row": LEVEL_ROW,
            "status": {"P": "Publishable", "Q": "Questionable", "N": "No Measurement"},
            "remark": "1 where the source row carries a remark explaining a reading that may not be the static level",
            "analytes": {a: {"label": LABELS[a], "unit": UNITS[a], "codes": list(c)} for a, c in CODES.items()},
            "no3_to_n": NO3_TO_N,
            "limits": limits,
            "limits_from": "data/water/gwdb_chemistry.json (" + str((_jload(CHEM).get("meta") or {}).get("version"))
            + "), EPA's standards as that store states them",
            "tds_classes": classes,
            "tds_classes_from": "TWDB BRACS lookup table, as held in data/water/bracs.json",
            "counts": {"wells": len(wells), "wells_with_levels": len(levels),
                       "level_rows": sum(len(v) for v in levels.values()), "wells_with_samples": len(quality),
                       "samples": sum(len(v) for v in quality.values()),
                       "rows_affected_by_contamination_left_out": dropped},
            "seconds": round(time.time() - t0, 1),
        },
        "wells": {k: wells[k] for k in sorted(wells)},
        "levels": {k: levels[k] for k in sorted(levels)},
        "quality": {k: quality[k] for k in sorted(quality)},
    }
    return out


def write(obj: dict, name: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{name}.json.gz")
    raw = json.dumps(obj, separators=(",", ":"), sort_keys=False, default=str).encode()
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(raw)
    os.replace(tmp, path)
    return path


# ------------------------------------------------------------------------------------------------------- reading ---

_CACHE: dict = {}


def load_all() -> list[dict]:
    """Every extract held, newest build first; read once a process."""
    if "all" in _CACHE:
        return _CACHE["all"]
    out = []
    if os.path.isdir(OUT_DIR):
        for fn in sorted(os.listdir(OUT_DIR)):
            if fn.endswith(".json.gz"):
                with gzip.open(os.path.join(OUT_DIR, fn), "rt", encoding="utf-8") as fh:
                    out.append(json.load(fh))
    out.sort(key=lambda d: d["meta"].get("built") or "", reverse=True)
    _CACHE["all"] = out
    return out


def for_place(lat0: float, lon0: float, within_mi: float) -> dict | None:
    """The newest extract centred within half a mile of (lat0, lon0) that reaches within_mi, or None."""
    fr = geodesy.Frame(lat0, lon0)
    for ex in load_all():
        c = ex["meta"].get("center")
        if not isinstance(c, list) or len(c) != 2 or float(ex["meta"].get("miles") or 0) + 1e-9 < within_mi:
            continue
        x, y = fr.to_local(float(c[0]), float(c[1]))
        if math.hypot(x, y) <= SAME_PLACE_FT:
            return ex
    return None


def _date(s: str) -> _dt.date:
    return _dt.date(int(s[:4]), int(s[5:7] or 1), int(s[8:10] or 1))


def usable(r: list) -> bool:
    """A reading a change is reckoned from: a depth, publishable, and no remark against it."""
    return r[1] is not None and r[3] == "P" and not r[5]


def level_summary(rows: list) -> dict:
    """A well's readings counted and its change from the first usable reading to the last: change_ft is positive where
    the water stood deeper at the last reading."""
    have = [r for r in rows if r[1] is not None]
    use = [r for r in have if usable(r)]
    out: dict = {"readings": len(have), "usable": len(use), "no_measurement": len(rows) - len(have),
                 "set_aside": len(have) - len(use)}
    if have:
        r = have[-1]
        out["latest"] = {"date": r[0], "depth_ft": r[1], "elevation_ft": r[2], "status": r[3], "remark": bool(r[5])}
    if not use:
        return out
    f, l = use[0], use[-1]
    out["first"] = {"date": f[0], "depth_ft": f[1], "elevation_ft": f[2]}
    out["last"] = {"date": l[0], "depth_ft": l[1], "elevation_ft": l[2], "method": l[4], "agency": l[6]}
    if len(use) >= 2 and l[0] > f[0]:
        yrs = (_date(l[0]) - _date(f[0])).days / 365.25
        ch = round(float(l[1]) - float(f[1]), 2)
        out.update({"change_ft": ch, "years": round(yrs, 1), "ft_per_year": round(ch / yrs, 2) if yrs >= 1 else None})
    return out


def windows(series: dict, years=WINDOW_YEARS) -> list:
    """Wells read in both the latest year enough of them were read and each earlier year: the change in depth to
    water at each (the first usable reading of each calendar year), as a median and range across them."""
    first_in: dict = {}
    for wid, rows in series.items():
        for r in rows:
            if usable(r):
                first_in.setdefault(wid, {}).setdefault(int(r[0][:4]), r)
    by_year: dict = {}
    for wid, ys in first_in.items():
        for y in ys:
            by_year[y] = by_year.get(y, 0) + 1
    ok = [y for y, n in by_year.items() if n >= WINDOW_MIN_WELLS]
    if not ok:
        return []
    y1 = max(ok)
    out = []
    for span in years:
        y0 = y1 - span
        ch = [float(ys[y1][1]) - float(ys[y0][1]) for ys in first_in.values() if y0 in ys and y1 in ys]
        if len(ch) < WINDOW_MIN_WELLS:
            continue
        out.append({"from": y0, "to": y1, "wells": len(ch), "median_ft": round(statistics.median(ch), 1),
                    "least_ft": round(min(ch), 1), "most_ft": round(max(ch), 1),
                    "deeper_at": sum(1 for c in ch if c > 0), "shallower_at": sum(1 for c in ch if c < 0)})
    return out


def tds_class(v: float | None, classes: list) -> str | None:
    if v is None:
        return None
    for c in classes:
        hi = c.get("high")
        if v >= c["low"] and (hi is None or v < hi + 1):
            return c["term"]
    return None


def quality_summary(samples: list, limits: dict, classes: list) -> dict:
    """A well's samples counted, and each analyte's latest result that says something, with its date; a measured
    value above a standard named with the standard (a limit or a non-detect never is)."""
    out: dict = {"samples": len(samples)}
    if not samples:
        return out
    out["first"], out["last"] = samples[0]["d"], samples[-1]["d"]
    latest: dict = {}
    for an in CODES:
        n = sum(1 for s in samples if an in s["a"])
        for s in reversed(samples):
            r = s["a"].get(an)
            if r and _informative(r):
                latest[an] = {**r, "d": s["d"], "n": n}
                break
        else:
            r = next((s["a"][an] for s in reversed(samples) if an in s["a"]), None)
            if r:
                latest[an] = {**r, "d": next(s["d"] for s in reversed(samples) if an in s["a"]), "n": n}
    out["latest"] = latest
    t = latest.get("tds") or {}
    if t.get("v") is not None and not t.get("gt"):
        out["tds_class"] = tds_class(float(t["v"]), classes)
    above = []
    for an, r in latest.items():
        lim, v = limits.get(an) or {}, r.get("v")
        if v is None:
            continue
        for key, said in (("mcl", "EPA primary MCL (health-based)"), ("smcl", "EPA secondary standard (not health)")):
            if lim.get(key) is not None and float(v) > float(lim[key]):
                above.append({"analyte": an, "value": v, "unit": UNITS[an], "standard": lim[key], "said": said,
                              "date": r["d"]})
                break
    out["above"] = above
    return out


def for_scene(sc: dict, within_mi: float = RADIUS_MI) -> dict:
    """The GWDB wells within within_mi of a scene's origin, each with its readings and samples summarised, its level
    series, and where it sits in the scene's frame; with the changes across wells over common years, and what this
    is not."""
    fr = sc["frame"]
    lat0, lon0 = round(float(fr["lat0"]), 6), round(float(fr["lon0"]), 6)
    ex = for_place(lat0, lon0, within_mi)
    if ex is None:
        return {"held": False, "why": "no groundwater extract is held for this place (python3 "
                "platform/subsurface/groundwater.py --name … --lat … --lon … --miles …)", "wells": [],
                "is_not": IS_NOT}
    m = ex["meta"]
    frame = geodesy.Frame(lat0, lon0)
    limits, classes = m.get("limits") or {}, m.get("tds_classes") or []
    rows, series = [], {}
    for wid, w in ex["wells"].items():
        x, y = frame.to_local(float(w["lon"]), float(w["lat"]))
        d = math.hypot(x, y) / MI_FT
        if d > within_mi:
            continue
        lv = ex["levels"].get(wid) or []
        qs = ex["quality"].get(wid) or []
        if lv:
            series[wid] = lv
        rows.append({
            "well": wid, "x": round(x, 1), "y": round(y, 1), "distance_mi": round(d, 2),
            "aquifer": w.get("aquifer"), "classification": w.get("classification"), "use": w.get("well_use"),
            "type": w.get("well_type"), "depth_ft": w.get("well_depth_ft"), "land_surface_ft": w.get("land_elev_ft"),
            "land_surface_by": w.get("land_elev_method"), "located_by": w.get("coordinate_source"),
            "drilled": w.get("drilled"), "county": w.get("county"),
            "measured_now": bool(w.get("current_level_well")), "sampled_now": bool(w.get("current_quality_well")),
            "levels": level_summary(lv),
            "series": [[r[0], r[1], r[3] + ("r" if r[5] else "")] for r in lv if r[1] is not None]
            if sum(1 for r in lv if r[1] is not None) >= SERIES_MIN else [],
            "quality": quality_summary(qs, limits, classes),
        })
    rows.sort(key=lambda r: r["distance_mi"])
    lv_rows = [r for r in rows if r["levels"]["readings"]]
    q_rows = [r for r in rows if r["quality"]["samples"]]
    ch = [r for r in rows if r["levels"].get("change_ft") is not None]
    by_class: dict = {}
    for r in q_rows:
        c = r["quality"].get("tds_class")
        if c:
            by_class[c] = by_class.get(c, 0) + 1
    above: dict = {}
    for r in q_rows:
        for a in r["quality"].get("above") or []:
            above[a["analyte"]] = above.get(a["analyte"], 0) + 1
    yrs = [r["quality"]["last"] for r in q_rows]
    summary = {
        "wells": len(rows), "with_levels": len(lv_rows), "with_a_change": len(ch), "with_samples": len(q_rows),
        "nearest_mi": rows[0]["distance_mi"] if rows else None,
        "nearest_with_levels_mi": lv_rows[0]["distance_mi"] if lv_rows else None,
        "nearest_with_samples_mi": q_rows[0]["distance_mi"] if q_rows else None,
        "measured_now": sum(1 for r in rows if r["measured_now"]),
        "windows": windows({k: v for k, v in series.items() if any(r["well"] == k for r in rows)}),
        "tds_class_of_latest": by_class, "tds_classes": classes,
        "latest_above_a_standard": above,
        "newest_sample": max(yrs) if yrs else None, "oldest_latest_sample": min(yrs) if yrs else None,
        "aquifers": sorted({r["aquifer"] for r in rows if r["aquifer"]}),
    }
    return {
        "held": True, "within_mi": within_mi, "extract": {"name": m.get("name"), "built": m.get("built"),
                                                          "miles": m.get("miles")},
        "source": f"{m.get('source')}, retrieved {str(m.get('retrieved') or '')[:10]} (zip of "
                  f"{m.get('zip_last_modified')})",
        "disclaimer": m.get("disclaimer"), "limits": limits, "analytes": m.get("analytes"),
        "ground_ft": sc.get("ground_ft"), "summary": summary, "wells": rows, "is_not": IS_NOT,
    }


def csv_text(d: dict) -> str:
    """Every reading of the wells given, one per row, as the extract holds it."""
    import csv
    import io

    buf = io.StringIO()
    wr = csv.writer(buf, lineterminator="\n")
    wr.writerow(["state_well_number", "distance_mi", "aquifer", "date", "depth_to_water_ft", "status"])
    for w in d.get("wells") or []:
        for s in w.get("series") or []:
            st = {"P": "Publishable", "Q": "Questionable", "N": "No Measurement"}.get(s[2][:1]) or str(s[2])
            wr.writerow([w["well"], w["distance_mi"], w.get("aquifer") or "", s[0], s[1],
                         st + (" (remark on the row)" if s[2].endswith("r") else "")])
    return buf.getvalue()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True)
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--miles", type=float, default=MAX_MI)
    a = ap.parse_args(argv)
    obj = build(a.name, a.lat, a.lon, a.miles)
    path = write(obj, a.name)
    print(f"  wrote {os.path.relpath(path, ROOT)} ({os.path.getsize(path):,} bytes): {obj['meta']['counts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
