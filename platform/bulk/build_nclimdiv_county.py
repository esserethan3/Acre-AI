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

Beside the county files NCEI publishes the Standardized Precipitation
Index (1, 2, 3, 6, 9, 12 and 24 months) by CLIMATE DIVISION — Texas has
ten — and a county-to-division table that assigns each county by its
centroid. The division files are streamed the same way; each county
carries its division, and the drought line reads the division's 12- and
24-month SPI beside the county's Palmer index. SPI classes are not in
NCEI's readme (it says only that zero is the median and -3 a very
extreme dry spell); the McKee, Doesken and Kleist (1993) classes are
applied and named as theirs. The division names come from the attribute
table of NCEI's own climate-division shapefile.

The store is two files: nclimdiv_county.json.gz (each county's derived
facts and each division's, what the rainfall and drought lines read) and
nclimdiv_county_rows.json.gz (every county's and division's year rows per
element, the record behind the facts).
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
import time
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402  (platform/bulk: round 6's network rule and completeness checks)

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
DIVISION_ELEMENTS = {
    "sp01dv": {"code": "71", "key": "spi01", "name": "1-month Standardized Precipitation Index", "unit": "index", "missing": -99.99},
    "sp02dv": {"code": "72", "key": "spi02", "name": "2-month Standardized Precipitation Index", "unit": "index", "missing": -99.99},
    "sp03dv": {"code": "73", "key": "spi03", "name": "3-month Standardized Precipitation Index", "unit": "index", "missing": -99.99},
    "sp06dv": {"code": "74", "key": "spi06", "name": "6-month Standardized Precipitation Index", "unit": "index", "missing": -99.99},
    "sp09dv": {"code": "75", "key": "spi09", "name": "9-month Standardized Precipitation Index", "unit": "index", "missing": -99.99},
    "sp12dv": {"code": "76", "key": "spi12", "name": "12-month Standardized Precipitation Index", "unit": "index", "missing": -99.99},
    "sp24dv": {"code": "77", "key": "spi24", "name": "24-month Standardized Precipitation Index", "unit": "index", "missing": -99.99},
}
COUNTY_TO_DIVISIONS_URL = BASE_URL + "county-to-climdivs.txt"
DIVISION_NAMES_FILE = "texas_divisions.json"    # the Texas rows of the attribute table of NCEI's CONUS_CLIMATE_DIVISIONS shapefile, saved beside the raw files
DIVISIONS_ZIP_URL = BASE_URL + "CONUS_CLIMATE_DIVISIONS.shp.zip"   # that shapefile, 35.5 MB; its attribute table is 54 KB of it
SPI_DRY_AT = -1.0                                # McKee's 'moderately dry' boundary — spells and shares for an SPI count from here
SPI_CLASSES = [(-2.0, "extremely dry"), (-1.5, "severely dry"), (-1.0, "moderately dry"), (1.0, "near normal"), (1.5, "moderately wet"), (2.0, "very wet")]
SPI_CLASSES_SOURCE = "McKee, Doesken and Kleist (1993), the classes NDMC and NCEI's drought monitoring use; NCEI's readme gives no class table for the SPI"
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


def spi_class(v: float) -> str:
    """McKee's adjective for an SPI value: -2 and below extremely dry, to -1.5 severely, to -1 moderately, under 1 near normal, under 1.5 moderately wet, under 2 very wet, else extremely wet."""
    for bound, name in SPI_CLASSES:
        if v <= bound if bound < 0 else v < bound:
            return name
    return "extremely wet"


def _get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_division_names(path: str, log=print) -> dict:
    """The Texas rows (CLIMDIV, NAME) of the attribute table of NCEI's CONUS_CLIMATE_DIVISIONS shapefile, from the zip in
    the same directory, saved at path beside the raw files; no geometry is kept. Nothing else put the file there: the
    refresh of 2026-11-01 on GitHub's runner, whose checkout has no raw files, named none of the ten divisions (round 8,
    step 75), where the build of 2026-09-22 had named all ten."""
    import io
    import zipfile
    import shapefile                                                     # pyshp, in requirements.txt
    data = netrule.retry(lambda: _get(DIVISIONS_ZIP_URL, timeout=300), "NCEI's climate-division shapefile")
    z = zipfile.ZipFile(io.BytesIO(data))
    member = next(n for n in z.namelist() if n.lower().endswith(".dbf"))
    r = shapefile.Reader(dbf=io.BytesIO(z.read(member)))
    fields = [f[0] for f in r.fields[1:]]
    rows = [dict(zip(fields, rec)) for rec in r.records() if rec is not None]   # None only with deleted_as_None
    tx = sorted(({"CLIMDIV": str(x["CLIMDIV"]), "NAME": str(x.get("NAME") or "").strip()} for x in rows
                 if str(x.get("STATE_CODE")) == "41"), key=lambda x: x["CLIMDIV"])
    if len(tx) != 10 or not all(x["NAME"] for x in tx):
        raise RuntimeError(f"NCEI's climate-division table names {sum(1 for x in tx if x['NAME'])} of {len(tx)} Texas "
                           "divisions, not all ten; nothing is written")
    rec = {"source": DIVISIONS_ZIP_URL, "member": member, "read": dt.date.today().isoformat(), "zip_bytes": len(data),
           "member_crc32": f"{z.getinfo(member).CRC:08x}", "divisions": tx}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    os.replace(path + ".tmp", path)
    log(f"division names: {len(tx)} Texas divisions from {member} in {DIVISIONS_ZIP_URL} ({len(data):,} bytes)")
    return rec


def latest_files(html: str) -> dict[str, dict]:
    """The directory index → {element: {'file', 'date'}} for the county files, the newest date suffix per element."""
    out: dict[str, dict] = {}
    for m in re.finditer(r"climdiv-([a-z0-9]+(?:cy|dv))-v([\d.]+)-(\d{8})", html):
        el, ver, date = m.group(1), m.group(2), m.group(3)
        if (el in ELEMENTS or el in DIVISION_ELEMENTS) and (el not in out or date > out[el]["date"]):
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
    kept, got = [], 0
    with urllib.request.urlopen(req, timeout=600) as r:
        length = r.headers.get("Content-Length")
        for raw in r:
            got += len(raw)
            ln = raw.decode("ascii", "replace")
            if ln.startswith(STATE):
                kept.append(ln.rstrip("\r\n") + "\n")
    # Reading line by line, http.client ends a cut-off body quietly rather than raising, so the bytes are counted against
    # the length NCEI states (round 6, step 54); a cut would otherwise drop Texas's later rows without a word.
    if length is not None and got != int(length):
        raise OSError(f"{url}: {got:,} of {int(length):,} bytes arrived")
    text = "".join(kept)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".part", path)
    return text


def parse(text: str, code: str, missing: float, kind: str = "county") -> tuple[dict[str, dict[int, list]], dict]:
    """Fixed-width rows → {area: {year: [12 values, None where NCEI marks missing]}} and counts. County rows per the county readme
    (state 1-2, county FIPS 3-5, element 6-7, year 8-11, twelve f7.2 values from column 12); division rows per the divisional readme
    (state 1-2, division 3-4, element 5-6, year 7-10, values from column 11)."""
    out: dict[str, dict[int, list]] = {}
    rows = missing_n = other_element = 0
    a_end, y_end = (5, 11) if kind == "county" else (4, 10)     # where the area id ends and where the year ends
    for ln in text.splitlines():
        if len(ln) < y_end + 84 or not ln.startswith(STATE):
            continue
        if ln[a_end:a_end + 2] != code:
            other_element += 1
            continue
        county, year = ln[2:a_end], int(ln[a_end + 2:y_end])
        vals: list = []
        for k in range(12):
            v = float(ln[y_end + 7 * k: y_end + 7 + 7 * k])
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
    """A Palmer index's year rows and facts (NCEI's classes; spells and shares from DROUGHT_AT)."""
    return index_series(years, classed=classed, classify=palmer_class, threshold=DROUGHT_AT, bounds=(-2.0, -3.0, -4.0))


def spi_series(years: dict[int, list]) -> dict:
    """A Standardized Precipitation Index's year rows and facts (McKee's classes; spells and shares from SPI_DRY_AT)."""
    return index_series(years, classed=True, classify=spi_class, threshold=SPI_DRY_AT, bounds=(-1.0, -1.5, -2.0))


def index_series(years: dict[int, list], classed: bool = True, classify=palmer_class, threshold: float = DROUGHT_AT, bounds: tuple = (-2.0, -3.0, -4.0)) -> dict:
    """Year rows and the facts of a monthly index: the latest month and its class, the record's low and high, the share of months at
    each bound or below, the longest spell at the threshold or below and the current one, the low within the 1950s drought of record and within 2011."""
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
        facts["latest"]["class"] = classify(latest[1])
        facts["spell_threshold"] = threshold
        n = len(months)
        facts["share_of_months_at_or_below"] = {str(b): round(sum(1 for _, v in months if v <= b) / n, 3) for b in bounds}
        # spells: unbroken runs of months at DROUGHT_AT or below, walked over EVERY month of the record up to the latest month with a
        # value (a missing month inside the record breaks a run, as the record does; the unfinished year's months after the latest value do not end the current one)
        spells = []
        cur = None
        walk = [(_ym(y, m + 1), years[y][m]) for y in ys for m in range(12)]
        walk = walk[: next(i for i in range(len(walk) - 1, -1, -1) if walk[i][1] is not None) + 1]
        for ym, v in walk:
            if v is not None and v <= threshold:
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


REUSE_DAYS = 3   # the index read within three days is reused; an older one is read again, since it names the latest files


def _index(download: bool) -> str:
    """NCEI's directory listing, which names the latest county files: from disk, or, when downloading, fetched again unless
    read within REUSE_DAYS, so a refresh by hand sees a new release (round 5, step 42; the copy on disk was kept for good)."""
    idx_path = os.path.join(RAW, "index.html")
    if os.path.exists(idx_path) and (not download or time.time() - os.path.getmtime(idx_path) < REUSE_DAYS * 86400):
        with open(idx_path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    if not download:
        raise FileNotFoundError(idx_path)
    # The listing comes chunked with no length (measured 2026-10-31), and a cut one would name an older release as the
    # latest; so it is fetched twice, and the two must name the same latest files (round 6, step 54).
    pages = []
    netrule.agree(lambda: pages.append(_get(INDEX_URL).decode("utf-8", "replace")) or pages[-1], latest_files, "NCEI's climate-division listing")
    html = pages[0]
    with open(idx_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return html


def build(download: bool = True, log=print) -> tuple[dict, dict]:
    today = dt.date.today().isoformat()
    os.makedirs(RAW, exist_ok=True)
    html = _index(download)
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
    # the county → climate division table (a county is assigned by its centroid, the file says) and the division names
    c2d_path = os.path.join(RAW, "county-to-climdivs.txt")
    if not os.path.exists(c2d_path) and download:
        with open(c2d_path, "wb") as fh:
            fh.write(_get(COUNTY_TO_DIVISIONS_URL))
    with open(c2d_path, encoding="utf-8", errors="replace") as fh:
        c2d_text = fh.read()
    county_division = county_to_divisions(c2d_text)
    names_path = os.path.join(RAW, DIVISION_NAMES_FILE)
    div_names: dict[str, str] = {}
    if not os.path.exists(names_path) and download:
        fetch_division_names(names_path, log)
    if os.path.exists(names_path):
        with open(names_path, encoding="utf-8") as fh:
            for r in json.load(fh).get("divisions", []):
                if r.get("CLIMDIV"):
                    div_names[str(r["CLIMDIV"])] = r.get("NAME") or ""
    div_element: dict[str, dict] = {}
    div_accounting: dict[str, dict] = {}
    for el, spec in DIVISION_ELEMENTS.items():
        f = files.get(el)
        if not f:
            raise RuntimeError(f"the index names no division file for {el}")
        text = stream_texas(BASE_URL + f["file"], os.path.join(RAW, f["file"] + ".tx.txt"), download)
        data, counts = parse(text, spec["code"], spec["missing"], kind="division")
        div_element[spec["key"]] = data
        div_accounting[spec["key"]] = dict(counts, file=f["file"], file_date=f["date"], divisions=len(data), url=BASE_URL + f["file"])
        log(f"{el}: {f['file']} — {counts['rows']:,} Texas rows, {len(data)} divisions, {counts['missing_values']:,} missing values")
    codes = sorted(set().union(*(set(d) for d in per_element.values())))
    counties, rows_out = [], {}
    checks = {"counties_in_every_element": 0, "counties_missing_an_element": [], "counties_not_in_polygons": [], "years_agree": 0, "years_differ": [],
              "counties_with_a_division": 0, "counties_without_a_division": [], "divisions_named": 0, "divisions_unnamed": []}
    for c in codes:
        name = cs.by_code.get(c)
        if name is None:
            checks["counties_not_in_polygons"].append(c)
            continue
        dv = county_division.get(c)
        if dv:
            checks["counties_with_a_division"] += 1
        else:
            checks["counties_without_a_division"].append(c)
        rec: dict = {"fips": "48" + c, "code": c, "name": name,
                     "climate_division": {"id": dv, "number": int(dv[2:]), "name": div_names.get(dv) or None} if dv else None}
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
    divisions, div_rows = [], {}
    for dv in sorted(set().union(*(set(d) for d in div_element.values()))):
        did = STATE + dv
        name = div_names.get(did)
        if name:
            checks["divisions_named"] += 1
        else:
            checks["divisions_unnamed"].append(did)
        drec: dict = {"id": did, "number": int(dv), "name": name or None, "counties": sorted(x["name"] for x in counties if (x.get("climate_division") or {}).get("id") == did)}
        rr: dict = {}
        for key, data in div_element.items():
            if dv in data:
                s = spi_series(data[dv])
                drec[key] = s["facts"]
                rr[key + "_rows"] = s["rows"]
        divisions.append(drec)
        div_rows[did] = rr
    pr = [x["precip"] for x in counties if "precip" in x]
    meta = {
        "version": VERSION, "built": today, "retrieved": today,
        "publisher": "NOAA National Centers for Environmental Information — nClimDiv county dataset (monthly precipitation and Palmer drought indices by county, 1895 on)",
        "urls": {"index": INDEX_URL, "base": BASE_URL, "files": {spec["key"]: BASE_URL + files[el]["file"] for el, spec in ELEMENTS.items()},
                 "division_files": {spec["key"]: BASE_URL + files[el]["file"] for el, spec in DIVISION_ELEMENTS.items()}, "readmes": README_URLS, "county_to_divisions": COUNTY_TO_DIVISIONS_URL},
        "public_evidence": "NCEI's public directory of climdiv files, read without login; the county readme documents the layout and the method, the drought readme the indices and their classes",
        "files": {spec["key"]: files[el] for el, spec in ELEMENTS.items()}, "division_files": {spec["key"]: files[el] for el, spec in DIVISION_ELEMENTS.items()},
        "state_code": STATE, "elements": {spec["key"]: {k: v for k, v in spec.items() if k != "key"} for spec in ELEMENTS.values()},
        "division_elements": {spec["key"]: {k: v for k, v in spec.items() if k != "key"} for spec in DIVISION_ELEMENTS.values()},
        "accounting": accounting, "division_accounting": div_accounting, "counties": len(counties), "divisions": len(divisions), "checks": checks,
        "county_to_division": {"url": COUNTY_TO_DIVISIONS_URL, "rule": "NCEI's table assigns a county whose border crosses a division line by the county's centroid, as the file says"},
        "division_names": {"file": DIVISION_NAMES_FILE, "source": "the attribute table (NAME, CLIMDIV) of NCEI's CONUS_CLIMATE_DIVISIONS shapefile from the same directory; no geometry kept"},
        "spi_classes_as_documented": {"source": SPI_CLASSES_SOURCE, "steps": [[b, n] for b, n in SPI_CLASSES] + [[None, "extremely wet"]], "readme_says": "zero is the median of the distribution, -3 a very extreme dry spell and +3 a very extreme wet spell, at the time scale named"},
        "period": [min(x["from"] for x in pr), max(x["to"] for x in pr)] if pr else None,
        "counts": {"county_years": sum(x["years"] for x in pr), "complete_years": sum(x["complete_years"] for x in pr), "missing_precip_months": sum(x["missing_months"] for x in pr),
                   "palmer_months": {k: sum(x[k]["months"] for x in counties if k in x) for k in ("pdsi", "phdi", "pmdi", "zndx")}},
        "what_a_value_is": "NCEI's monthly county value — an area-weighted average of 5-km grid-point estimates interpolated from station data (GHCN-Daily, the cooperative network first), quality-checked; precipitation in inches to hundredths, an index on Palmer's scale; NOAA's ESTIMATE for the county's area, never a gauge reading and never rain at a parcel; a month NCEI marks missing (-9.99 precipitation, -99.99 index) is none, never zero",
        "what_is_derived": {"year": "the calendar year's total over twelve values, complete only with all twelve; medians, wettest and driest over complete years; monthly medians over complete years",
                            "year_to_date": "the latest year's total through its last month with a value, January onward, beside the median of the same months over the complete years — an unfinished year against finished ones, never a forecast",
                            "palmer": f"the latest month with NCEI's class; the record's lowest and highest months; the share of months at -2, -3 and -4 or below; unbroken spells of months at {DROUGHT_AT} or below (a missing month breaks a spell); the low within the {DROUGHT_OF_RECORD[0]}–{DROUGHT_OF_RECORD[1]} drought of record and within 2011",
                            "spi": f"per climate division and time scale, the same facts with McKee's classes, shares at -1, -1.5 and -2 or below and spells at {SPI_DRY_AT} or below; a county reads its division's index, which describes the division's area, not the county's"},
        "classes_as_documented": {"source": "NCEI's drought readme", "steps": [[b, n] for b, n in CLASSES] + [[None, "extreme wet spell"]], "applies_to": list(PALMER_KEYS),
                                  "note": "the Z-index is a single month's moisture anomaly on its own scale; the classes are not applied to it here"},
        "readmes": readmes,
        "is_not": "not a measurement at any parcel, not a gauge, not a forecast or a probability, nothing about a well, a right or a reservoir: NOAA's county-scale estimate as context, beside the station records (ghcn_precip) and the Drought Monitor's weekly maps (drought_history)",
        "retention": "none needed — county names and FIPS codes only",
    }
    return {"meta": meta, "counties": counties, "divisions": divisions}, {"meta": {"version": VERSION, "built": today, "facts_file": os.path.basename(OUT), "row_columns": ["year"] + [m[:3] for m in MONTHS],
                                                                                   "what_a_row_is": meta["what_a_value_is"]}, "rows": rows_out, "division_rows": div_rows}


def county_to_divisions(text: str) -> dict[str, str]:
    """county-to-climdivs.txt → {county FIPS3: climate division id (state code + division, e.g. '4106')} for the Texas rows (NCDC id 41xxx)."""
    out: dict[str, str] = {}
    for ln in text.splitlines():
        f = ln.split()
        if len(f) >= 3 and re.fullmatch(r"\d{5}", f[1]) and f[1].startswith(STATE) and re.fullmatch(r"\d{4}", f[2]):
            out[f[1][2:]] = f[2]
    return out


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
    print(f"{m['counties']} counties in {m['divisions']} climate divisions, {m['counts']['county_years']:,} county-years {m['period']}, {m['counts']['complete_years']:,} complete years, "
          f"checks {m['checks']['counties_in_every_element']} in every element → {a.out} ({os.path.getsize(a.out):,} bytes gzipped) + {a.rows_out} ({os.path.getsize(a.rows_out):,} bytes gzipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
