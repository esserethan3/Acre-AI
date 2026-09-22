"""NOAA's nClimDiv county series for Texas — monthly precipitation and the
Palmer drought indices (PDSI, PHDI, PMDI, Z-index) for every county, 1895
to the latest month, from NCEI's public county files.

NCEI publishes one fixed-width file per element for every county in the
country (climdiv-pcpncy-…, climdiv-pdsicy-…, climdiv-phdicy-…,
climdiv-pmdicy-…, climdiv-zndxcy-…), each row a state code, a county FIPS,
an element code, a year and twelve monthly values; the files are replaced
monthly under a new date suffix, which is read from the directory index.
Each file (about 41 MB, national) is STREAMED and only the Texas rows are
kept, cached under data/water/raw/nclimdiv/ (git-ignored).

What a value is, in NCEI's words: a county value is an area-weighted
average of 5-km grid-point estimates interpolated from station data
(GHCN-Daily, the cooperative network first), quality-checked and, for
precipitation, not adjusted for station changes. It is NOAA's ESTIMATE for
the county's area — never a gauge reading, never rain at a parcel. A
missing month (NCEI's -9.99 for precipitation, -99.99 for an index) is
kept as none and never as zero; a year is complete only with twelve
values; medians, wettest and driest years are taken over complete years.
The Palmer classes are NCEI's own (the drought readme): 0 to -0.5 normal,
-0.5 to -1 incipient drought, -1 to -2 mild, -2 to -3 moderate, -3 to -4
severe, below -4 extreme, and the same adjectives for wet spells above
zero; spells and shares here count months at -2 or below.

The store is two files: nclimdiv_county.json.gz (each county's derived
facts, what the rainfall and drought lines read) and
nclimdiv_county_rows.json.gz (every county's year rows per element, the
record behind the facts).
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import os
import re
import statistics
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "nclimdiv_county.json.gz")
ROWS_OUT = os.path.join(ROOT, "data", "water", "nclimdiv_county_rows.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "nclimdiv")
INDEX_URL = "https://www.ncei.noaa.gov/pub/data/cirs/climdiv/"          # NCEI's documented path; it redirects to BASE_URL
BASE_URL = "https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/"
README_URLS = {"county": BASE_URL + "county-readme.txt", "drought": BASE_URL + "drought-readme.txt"}
STATE = "41"                                                             # NCEI's state code for Texas (not the FIPS 48)
VERSION = "nclimdiv-county-1"
ELEMENTS = {
    "pcpncy": {"code": "01", "key": "precip", "name": "precipitation", "unit": "inches (to hundredths)", "missing": -9.99},
    "pdsicy": {"code": "05", "key": "pdsi", "name": "Palmer Drought Severity Index", "unit": "index", "missing": -99.99},
    "phdicy": {"code": "06", "key": "phdi", "name": "Palmer Hydrological Drought Index", "unit": "index", "missing": -99.99},
    "zndxcy": {"code": "07", "key": "zndx", "name": "Palmer Z-index (monthly moisture anomaly)", "unit": "index", "missing": -99.99},
    "pmdicy": {"code": "08", "key": "pmdi", "name": "Modified Palmer Drought Severity Index", "unit": "index", "missing": -99.99},
}
PALMER_KEYS = ("pdsi", "phdi", "pmdi")            # the three indices NCEI's classes describe; the Z-index is a monthly anomaly on its own scale
DROUGHT_AT = -2.0                                  # 'moderate drought or worse' — the class boundary spells and shares count from
CLASSES = [(-4.0, "extreme drought"), (-3.0, "severe drought"), (-2.0, "moderate drought"), (-1.0, "mild drought"), (-0.5, "incipient drought"),
           (0.5, "near normal"), (1.0, "incipient wet spell"), (2.0, "mild wet spell"), (3.0, "moderate wet spell"), (4.0, "severe wet spell")]
DROUGHT_OF_RECORD = (1950, 1957)                   # the 1950s drought Texas water planning is built on: the index's low in these years is reported beside the record's
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def palmer_class(v: float) -> str:
    """NCEI's adjective for an index value (the drought readme's classes; the wet side by the same steps)."""
    for bound, name in CLASSES:
        if v < bound if bound > 0 else v <= bound:
            return name
    return "extreme wet spell"


def _get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def latest_files(html: str) -> dict[str, dict]:
    """The directory index → {element: {'file', 'date'}} for the county files, the newest date suffix per element."""
    out: dict[str, dict] = {}
    for m in re.finditer(r"climdiv-([a-z]+cy)-v([\d.]+)-(\d{8})", html):
        el, ver, date = m.group(1), m.group(2), m.group(3)
        if el in ELEMENTS and (el not in out or date > out[el]["date"]):
            out[el] = {"file": m.group(0), "version": ver, "date": date}
    return out


def stream_texas(url: str, path: str, download: bool) -> str:
    """The Texas rows of a national county file: read from the cache, else streamed from NCEI keeping only rows that start with the
    state code (the 41 MB national file is never written)."""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    if not download:
        raise FileNotFoundError(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"})
    kept = []
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            ln = raw.decode("ascii", "replace")
            if ln.startswith(STATE):
                kept.append(ln.rstrip("\r\n") + "\n")
    text = "".join(kept)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".part", path)
    return text


def parse(text: str, code: str, missing: float) -> tuple[dict[str, dict[int, list]], dict]:
    """Fixed-width county rows → {county3: {year: [12 values, None where NCEI marks missing]}} and counts. Columns per the county readme:
    state 1-2, county FIPS 3-5, element 6-7, year 8-11, twelve f7.2 values from column 12."""
    out: dict[str, dict[int, list]] = {}
    rows = missing_n = other_element = 0
    for ln in text.splitlines():
        if len(ln) < 95 or not ln.startswith(STATE):
            continue
        if ln[5:7] != code:
            other_element += 1
            continue
        county, year = ln[2:5], int(ln[7:11])
        vals: list = []
        for k in range(12):
            v = float(ln[11 + 7 * k: 18 + 7 * k])
            if v <= missing + 1e-6 or (code == "01" and v < 0):
                vals.append(None)
                missing_n += 1
            else:
                vals.append(round(v, 2))
        out.setdefault(county, {})[year] = vals
        rows += 1
    return out, {"rows": rows, "missing_values": missing_n, "rows_of_another_element": other_element}


def _ym(y: int, m: int) -> str:
    return f"{y}-{m:02d}"


def precip_series(years: dict[int, list]) -> dict:
    """Year rows and the facts: complete years only for medians and extremes; the current year through its last month against the
    same months' median; the wettest month on record; the monthly medians over complete years."""
    ys = sorted(years)
    rows = [[y] + years[y] for y in ys]
    complete = [(y, round(sum(years[y]), 2)) for y in ys if all(v is not None for v in years[y])]
    ann = [t for _, t in complete]
    first = next((_ym(y, m + 1) for y in ys for m, v in enumerate(years[y]) if v is not None), None)
    last = next((_ym(y, m + 1) for y in reversed(ys) for m, v in reversed(list(enumerate(years[y]))) if v is not None), None)
    wettest_month = None                                           # the first month to reach the record's high, in date order (a tie keeps the earlier)
    for y in ys:
        for m in range(12):
            v = years[y][m]
            if v is not None and (wettest_month is None or v > wettest_month[0]):
                wettest_month = (v, _ym(y, m + 1))
    monthly_medians = [round(statistics.median([years[y][m] for y, _ in complete]), 2) if complete else None for m in range(12)]
    ytd = None
    if ys:
        cy = ys[-1]
        run = []
        for v in years[cy]:
            if v is None:
                break
            run.append(v)
        if run and cy not in {y for y, _ in complete}:
            n = len(run)
            same = [round(sum(years[y][:n]), 2) for y, _ in complete]
            ytd = {"year": cy, "through": n, "in": round(sum(run), 2), "median_same_months_in": round(statistics.median(same), 2) if same else None, "years_compared": len(same)}
    w = max(complete, key=lambda t: t[1]) if complete else None
    d = min(complete, key=lambda t: t[1]) if complete else None
    return {"rows": rows, "facts": {
        "from": first, "to": last, "years": len(ys), "complete_years": len(complete), "complete_year_span": [complete[0][0], complete[-1][0]] if complete else None,
        "median_complete_year_in": round(statistics.median(ann), 2) if ann else None,
        "wettest_year": {"year": w[0], "in": w[1]} if w else None, "driest_year": {"year": d[0], "in": d[1]} if d else None,
        "last_complete_year": {"year": complete[-1][0], "in": complete[-1][1]} if complete else None,
        "year_to_date": ytd, "wettest_month": {"ym": wettest_month[1], "in": wettest_month[0]} if wettest_month else None,
        "monthly_medians_in": monthly_medians, "missing_months": sum(1 for y in ys for v in years[y] if v is None)}}


def palmer_series(years: dict[int, list], classed: bool = True) -> dict:
    """Year rows and the facts of a monthly index: the latest month and its class, the record's low and high, the share of months at
    DROUGHT_AT or below, the longest such spell and the current one, the low within the 1950s drought of record and within 2011."""
    ys = sorted(years)
    rows = [[y] + years[y] for y in ys]
    months = [(_ym(y, m + 1), years[y][m]) for y in ys for m in range(12) if years[y][m] is not None]
    if not months:
        return {"rows": rows, "facts": {"months": 0}}
    lo = min(months, key=lambda t: t[1])                           # min and max keep the FIRST month to reach the value in date order
    hi = max(months, key=lambda t: t[1])
    latest = months[-1]
    facts: dict = {"from": months[0][0], "to": latest[0], "months": len(months), "latest": {"ym": latest[0], "value": latest[1]},
                   "lowest": {"ym": lo[0], "value": lo[1]}, "highest": {"ym": hi[0], "value": hi[1]},
                   "missing_months": sum(1 for y in ys for v in years[y] if v is None)}
    if classed:
        facts["latest"]["class"] = palmer_class(latest[1])
        n = len(months)
        facts["share_of_months_at_or_below"] = {str(b): round(sum(1 for _, v in months if v <= b) / n, 3) for b in (-2.0, -3.0, -4.0)}
        # spells: unbroken runs of months at DROUGHT_AT or below, walked over EVERY month of the record up to the latest month with a
        # value (a missing month inside the record breaks a run, as the record does; the unfinished year's months after the latest value do not end the current one)
        spells = []
        cur = None
        walk = [(_ym(y, m + 1), years[y][m]) for y in ys for m in range(12)]
        walk = walk[: next(i for i in range(len(walk) - 1, -1, -1) if walk[i][1] is not None) + 1]
        for ym, v in walk:
            if v is not None and v <= DROUGHT_AT:
                if cur is None:
                    cur = {"from": ym, "to": ym, "months": 1, "low": v, "low_ym": ym}
                else:
                    cur["to"], cur["months"] = ym, cur["months"] + 1
                    if v < cur["low"]:
                        cur["low"], cur["low_ym"] = v, ym
            elif cur is not None:
                spells.append(cur)
                cur = None
        if cur is not None:
            spells.append(cur)
            facts["current_spell"] = cur
        facts["longest_spell"] = max(spells, key=lambda s: s["months"]) if spells else None
        facts["spells"] = len(spells)
        a, b = DROUGHT_OF_RECORD
        dor = [(ym, v) for ym, v in months if a <= int(ym[:4]) <= b]
        facts["drought_of_record_years"] = [a, b]
        facts["low_in_drought_of_record"] = {"ym": min(dor, key=lambda t: t[1])[0], "value": min(dor, key=lambda t: t[1])[1]} if dor else None
        y11 = [(ym, v) for ym, v in months if ym.startswith("2011-")]
        facts["low_in_2011"] = {"ym": min(y11, key=lambda t: t[1])[0], "value": min(y11, key=lambda t: t[1])[1]} if y11 else None
    return {"rows": rows, "facts": facts}


def build(download: bool = True, log=print) -> tuple[dict, dict]:
    today = dt.date.today().isoformat()
    os.makedirs(RAW, exist_ok=True)
    idx_path = os.path.join(RAW, "index.html")
    if os.path.exists(idx_path):
        with open(idx_path, encoding="utf-8", errors="replace") as fh:
            html = fh.read()
    elif download:
        html = _get(INDEX_URL).decode("utf-8", "replace")
        with open(idx_path, "w", encoding="utf-8") as fh:
            fh.write(html)
    else:
        raise FileNotFoundError(idx_path)
    files = latest_files(html)
    missing_files = sorted(set(ELEMENTS) - set(files))
    if missing_files:
        raise RuntimeError(f"the index names no county file for {missing_files}")
    readmes = {}
    for k, url in README_URLS.items():
        p = os.path.join(RAW, os.path.basename(url))
        if not os.path.exists(p) and download:
            with open(p, "wb") as fh:
                fh.write(_get(url))
        readmes[k] = {"url": url, "cached": os.path.exists(p)}
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from build_water_county_coverage import Counties  # noqa: PLC0415
    cs = Counties()
    per_element: dict[str, dict] = {}
    accounting: dict[str, dict] = {}
    for el, spec in ELEMENTS.items():
        f = files[el]
        text = stream_texas(BASE_URL + f["file"], os.path.join(RAW, f["file"] + ".tx.txt"), download)
        data, counts = parse(text, spec["code"], spec["missing"])
        per_element[spec["key"]] = data
        accounting[spec["key"]] = dict(counts, file=f["file"], file_date=f["date"], counties=len(data), url=BASE_URL + f["file"])
        log(f"{el}: {f['file']} — {counts['rows']:,} Texas rows, {len(data)} counties, {counts['missing_values']:,} missing values")
    codes = sorted(set().union(*(set(d) for d in per_element.values())))
    counties, rows_out = [], {}
    checks = {"counties_in_every_element": 0, "counties_missing_an_element": [], "counties_not_in_polygons": [], "years_agree": 0, "years_differ": []}
    for c in codes:
        name = cs.by_code.get(c)
        if name is None:
            checks["counties_not_in_polygons"].append(c)
            continue
        rec: dict = {"fips": "48" + c, "code": c, "name": name}
        rows_rec: dict = {}
        ok = True
        yearsets = set()
        for key, data in per_element.items():
            if c not in data:
                ok = False
                checks["counties_missing_an_element"].append([c, key])
                continue
            yearsets.add((min(data[c]), max(data[c]), len(data[c])))
            s = precip_series(data[c]) if key == "precip" else palmer_series(data[c], classed=key in PALMER_KEYS)
            rec[key] = s["facts"]
            rows_rec[key + "_rows"] = s["rows"]
        if ok:
            checks["counties_in_every_element"] += 1
        if len(yearsets) == 1:
            checks["years_agree"] += 1
        else:
            checks["years_differ"].append([c, sorted(yearsets)])
        counties.append(rec)
        rows_out[c] = rows_rec
    pr = [x["precip"] for x in counties if "precip" in x]
    meta = {
        "version": VERSION, "built": today, "retrieved": today,
        "publisher": "NOAA National Centers for Environmental Information — nClimDiv county dataset (monthly precipitation and Palmer drought indices by county, 1895 on)",
        "urls": {"index": INDEX_URL, "base": BASE_URL, "files": {spec["key"]: BASE_URL + files[el]["file"] for el, spec in ELEMENTS.items()}, "readmes": README_URLS},
        "public_evidence": "NCEI's public directory of climdiv files, read without login; the county readme documents the layout and the method, the drought readme the indices and their classes",
        "files": {spec["key"]: files[el] for el, spec in ELEMENTS.items()},
        "state_code": STATE, "elements": {spec["key"]: {k: v for k, v in spec.items() if k != "key"} for spec in ELEMENTS.values()},
        "accounting": accounting, "counties": len(counties), "checks": checks,
        "period": [min(x["from"] for x in pr), max(x["to"] for x in pr)] if pr else None,
        "counts": {"county_years": sum(x["years"] for x in pr), "complete_years": sum(x["complete_years"] for x in pr), "missing_precip_months": sum(x["missing_months"] for x in pr),
                   "palmer_months": {k: sum(x[k]["months"] for x in counties if k in x) for k in ("pdsi", "phdi", "pmdi", "zndx")}},
        "what_a_value_is": "NCEI's monthly county value — an area-weighted average of 5-km grid-point estimates interpolated from station data (GHCN-Daily, the cooperative network first), quality-checked; precipitation in inches to hundredths, an index on Palmer's scale; NOAA's ESTIMATE for the county's area, never a gauge reading and never rain at a parcel; a month NCEI marks missing (-9.99 precipitation, -99.99 index) is none, never zero",
        "what_is_derived": {"year": "the calendar year's total over twelve values, complete only with all twelve; medians, wettest and driest over complete years; monthly medians over complete years",
                            "year_to_date": "the latest year's total through its last month with a value, January onward, beside the median of the same months over the complete years — an unfinished year against finished ones, never a forecast",
                            "palmer": f"the latest month with NCEI's class; the record's lowest and highest months; the share of months at -2, -3 and -4 or below; unbroken spells of months at {DROUGHT_AT} or below (a missing month breaks a spell); the low within the {DROUGHT_OF_RECORD[0]}–{DROUGHT_OF_RECORD[1]} drought of record and within 2011"},
        "classes_as_documented": {"source": "NCEI's drought readme", "steps": [[b, n] for b, n in CLASSES] + [[None, "extreme wet spell"]], "applies_to": list(PALMER_KEYS),
                                  "note": "the Z-index is a single month's moisture anomaly on its own scale; the classes are not applied to it here"},
        "readmes": readmes,
        "is_not": "not a measurement at any parcel, not a gauge, not a forecast or a probability, nothing about a well, a right or a reservoir: NOAA's county-scale estimate as context, beside the station records (ghcn_precip) and the Drought Monitor's weekly maps (drought_history)",
        "retention": "none needed — county names and FIPS codes only",
    }
    return {"meta": meta, "counties": counties}, {"meta": {"version": VERSION, "built": today, "facts_file": os.path.basename(OUT), "row_columns": ["year"] + [m[:3] for m in MONTHS],
                                                          "what_a_row_is": meta["what_a_value_is"]}, "rows": rows_out}


def _dump(obj: dict, out: str) -> None:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with gzip.open(out + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(obj, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out + ".tmp", out)


def write(store: dict, rows: dict, out: str = OUT, rows_out: str = ROWS_OUT) -> None:
    store["meta"]["rows_file"] = os.path.basename(rows_out)
    _dump(rows, rows_out)
    _dump(store, out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--rows-out", default=ROWS_OUT)
    a = ap.parse_args(argv)
    store, rows = build(download=not a.no_download, log=lambda s: print(s, flush=True))
    write(store, rows, a.out, a.rows_out)
    m = store["meta"]
    print(f"{m['counties']} counties, {m['counts']['county_years']:,} county-years {m['period']}, {m['counts']['complete_years']:,} complete years, "
          f"checks {m['checks']['counties_in_every_element']} in every element → {a.out} ({os.path.getsize(a.out):,} bytes gzipped) + {a.rows_out} ({os.path.getsize(a.rows_out):,} bytes gzipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
