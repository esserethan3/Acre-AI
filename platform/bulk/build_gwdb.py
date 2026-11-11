#!/usr/bin/env python3
"""
build_gwdb — the Texas Water Development Board's Groundwater Database (GWDB),
the state's record of observation wells, measured water levels, water-quality
samples and well tests, as compact local tables that a county pass can join.

    python3 platform/bulk/build_gwdb.py               # download (or reuse) the nightly zip, write the tables
    python3 platform/bulk/build_gwdb.py --no-download  # rebuild from the zip already under data/gwdb/raw

    data/gwdb/raw/GWDBDownload.zip   the source as published (83 MB), kept — gitignored
    data/gwdb/wells.parquet          one row per well: id, location, aquifer, depth, use — gitignored
    data/gwdb/levels.parquet         one row per water-level measurement — gitignored
    data/gwdb/quality.parquet        one row per analyte result — gitignored
    data/gwdb/tests.parquet          one row per well test (yield, drawdown, hours) — gitignored
    data/gwdb/gwdb.meta.json         provenance and counts — committed

THE SOURCE. TWDB's Groundwater Data and Well Reports page,
https://www.twdb.texas.gov/groundwater/data/data-well-reports.asp (where gwdbrpt.asp
moved; read 2026-11-07), publishes "Full GWDB Database Download": pipe-delimited
text files of every data table, "Updated: Nightly", with a ReadMe folder holding
GWDBDownloadColumnDescriptions.xlsx.
Wells are keyed by StateWellNumber. Water levels come in four tables split by
the well's aquifer classification (Major, Minor, Combination, OtherUnassigned),
each row a measurement: MeasurementDate, DepthFromLSD (feet below land
surface), WaterElevation (feet above sea level, from a land elevation whose
method is stated), Status (the reliability of the measurement — "Publishable"
or not), MethodOfMeasurement and Remarks explaining a questionable reading.
Water quality comes in the same four splits, one row per analyte per sample:
ParameterCode (USGS WATSTORE code), ParameterDescription, ParameterUnitOfMeasure,
ParameterFlag (< > e, "not detected", "calculated" …), ParameterValue,
ParameterValuePlusMinus (radiochemistry confidence), SampleDate, Reliability
(how the sample was collected), SampledAquifer for multiple-completion wells.
WellTest carries Yield in gallons per minute, Drawdown in feet and Hours.

TWDB's own disclaimer, kept with the data: most well locations are not
verified by state staff and may be inaccurate; users are responsible for
checking accuracy, completeness and currency. LandSurfaceElevation and
LandElevationMethod say how good a water elevation is — "Interpolated From
Topo" is a map read, not a survey.

WHAT IS KEPT AND WHAT IS NOT. Owner, Driller, OwnerWellNumber, OtherWellNumber
and Remarks are never read past the parser: the owner is a person, and the
well's identity for this platform is the StateWellNumber. Every value column
is kept as published (units and flags beside it), so the pass that reads these
tables normalises units with the code in hand and can say "reported as less
than" rather than pretending a detection limit is a concentration.
"""
from __future__ import annotations
import argparse, csv, datetime as dt, hashlib, io, json, os, sys, time, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "gwdb")
RAW = os.path.join(OUT, "raw", "GWDBDownload.zip")
URL = "https://www.twdb.texas.gov/groundwater/data/GWDBDownload.zip"
PAGE = "https://www.twdb.texas.gov/groundwater/data/data-well-reports.asp"   # gwdbrpt.asp until TWDB moved it (read 2026-11-07)
VERSION = "gwdb-2"                      # bump when a column's meaning or a normalisation changes
                                        # gwdb-2: QUOTE_NONE — see _rows. Same columns, 142,955 more records.
CHUNK = 200_000
BUILT_FROM = "gwdb_built_from"          # the parquet metadata key each table records its download under (round 8, step 75)
BUILT_FROM_KEYS = ("retrieved", "zip_last_modified", "zip_sha256", "transformation_version")
csv.field_size_limit(sys.maxsize)       # a Remarks field runs past the csv module's 128 KB default

LEVEL_TABLES = ("WaterLevelsMajor", "WaterLevelsMinor", "WaterLevelsCombination", "WaterLevelsOtherUnassigned")
QUALITY_TABLES = ("WaterQualityMajor", "WaterQualityMinor", "WaterQualityCombination", "WaterQualityOtherUnassigned")


def _f(v):
    try:
        s = (v or "").strip()
        return float(s) if s else None
    except ValueError:
        return None


def _day(v):
    """YYYY-MM-DD from the date column, or None where the source writes nothing."""
    s = (v or "").strip()[:10]
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        return s
    return None


def _same_zip_meta(zip_path: str, out: str) -> dict:
    """The previous meta, when it describes this very zip (same sha256); {} otherwise."""
    prev_path = os.path.join(out, "gwdb.meta.json")
    try:
        with open(prev_path, encoding="utf-8") as fh:
            prev = json.load(fh)
    except (OSError, ValueError):
        return {}
    return prev if prev.get("zip_sha256") and prev["zip_sha256"] == sha256(zip_path) else {}


def _retrieved(zip_path: str, out: str, fetched: dict | None) -> str:
    """When the snapshot being parsed was FETCHED, not when it was re-parsed.

    A --no-download rebuild reads a zip that arrived days ago. Stamping it
    with today's clock would move every observation in it forward in time
    and tell the freshness report the source had been refreshed when nothing
    had been asked of TWDB at all. So: a real download stamps now; a rebuild
    keeps the date the previous meta recorded, but only while the zip is
    byte-for-byte the one that date belongs to.
    """
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    if fetched is not None:
        return now
    prev_path = os.path.join(out, "gwdb.meta.json")
    if not os.path.exists(prev_path):
        return now
    try:
        with open(prev_path, encoding="utf-8") as fh:
            prev = json.load(fh)
    except (OSError, ValueError):
        return now
    if prev.get("zip_sha256") and prev["zip_sha256"] == sha256(zip_path) and prev.get("retrieved"):
        return prev["retrieved"]
    return now


def _rows(z: zipfile.ZipFile, table: str):
    """One physical line is one record, and QUOTE_NONE is what makes that true.

    This is not a loosening of the parser; it is what this source actually is.
    The files carry no quoting convention. The double quote that turns up in
    Comments, Remarks, Owner, Driller and Reliability is an inch mark or a
    nickname -- ' 4" X 2 1/2"', 'Mand "A" Drlg co', 'Owner\'s "east river
    pasture" mill.' -- never a field wrapper. Read with the csv module's
    default quotechar, the reader takes the first of those as opening a
    quoted field and swallows every line after it until it meets the next
    one. That silently destroyed 142,955 of the 5,447,089 records in this
    zip, 142,952 of them water levels, concentrated in the Panhandle where
    the Ogallala is: Parmer County kept its 412 inventoried wells and lost
    every single one of its measurements, and the coverage documents went
    out calling that a geographic gap in the source.

    What proves QUOTE_NONE is the CORRECT read rather than merely the larger
    one: split all 5,447,089 lines of all ten members on the delimiter and
    every one of them yields exactly its header's field count -- never wider,
    never narrower. No quote anywhere hides a delimiter, so no field ever
    needed wrapping, so there is nothing for a quotechar to do here.

    The guard keeps that finding honest instead of frozen. If TWDB ever does
    begin quoting fields, some line will split wide, csv will park the
    surplus under the None key, and the build stops here rather than writing
    a column quietly shifted by one.
    """
    with z.open(f"GWDBDownload/{table}.txt") as fh:
        for r in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1", newline=""),
                                delimiter="|", quoting=csv.QUOTE_NONE):
            if None in r:
                raise ValueError(
                    f"{table}.txt: a line splits into more fields than the header names "
                    f"({len(r) - 1} named, {len(r[None])} left over). The source's format "
                    f"has changed and this reader must be re-checked before the build "
                    f"writes anything -- see the note on _rows.")
            yield r


def _data_lines(z: zipfile.ZipFile, *tables: str) -> int:
    """Non-blank physical lines after the header, summed over the members, counted from the bytes alone.

    Counted without the csv module on purpose: it is the figure the parsed row count must equal, so a reader
    that swallowed lines (the gwdb-1 fault) shows up as a mismatch on whatever download is current, not
    against a count frozen from an older night's file."""
    n = 0
    for table in tables:
        with z.open(f"GWDBDownload/{table}.txt") as fh:
            n += sum(1 for line in fh if line.strip(b"\r\n")) - 1
    return n


def download(dest: str = RAW) -> dict:
    """Fetch the nightly zip with a browser signature; returns what was fetched."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import netrule                                                      # noqa: PLC0415
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    # Under the network rule (netrule.download): tried again on a refused or cut connection, held to its stated length,
    # and moved into place only when whole.
    got = netrule.download(URL, dest, "TWDB's GWDB download", timeout=600, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128.0.0.0 Safari/537.36"})
    return {"last_modified": got["Last-Modified"]}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


class Writer:
    """Chunked parquet writer: rows accumulate as columns and flush every CHUNK."""

    def __init__(self, path: str, schema):
        import pyarrow.parquet as pq
        self.pa_schema = schema
        self.path = path
        self.tmp = path + ".tmp"
        self.w = pq.ParquetWriter(self.tmp, schema, compression="zstd")
        self.cols = {f.name: [] for f in schema}
        self.n = 0

    def add(self, row: dict) -> None:
        for k, col in self.cols.items():
            col.append(row.get(k))
        self.n += 1
        if len(next(iter(self.cols.values()))) >= CHUNK:
            self.flush()

    def flush(self) -> None:
        import pyarrow as pa
        if not next(iter(self.cols.values())):
            return
        self.w.write_table(pa.table({k: pa.array(v, type=self.pa_schema.field(k).type) for k, v in self.cols.items()}, schema=self.pa_schema))
        self.cols = {f.name: [] for f in self.pa_schema}

    def close(self) -> int:
        self.flush()
        self.w.close()
        os.replace(self.tmp, self.path)
        return self.n


def build(zip_path: str = RAW, out: str = OUT, fetched: dict | None = None) -> dict:
    import pyarrow as pa
    t0 = time.time()
    z = zipfile.ZipFile(zip_path)
    S, F, B = pa.string(), pa.float64(), pa.bool_()
    meta: dict = {"source": "Texas Water Development Board — Groundwater Database (GWDB), Full GWDB Database Download",
                  "source_url": URL, "source_page": PAGE, "update_cadence": "nightly (the page's own statement)",
                  "retrieved": _retrieved(zip_path, out, fetched),
                  "zip_last_modified": ((fetched or {}).get("last_modified") if fetched is not None
                                        else _same_zip_meta(zip_path, out).get("zip_last_modified")),
                  "zip_sha256": sha256(zip_path), "zip_bytes": os.path.getsize(zip_path),
                  "transformation_version": VERSION,
                  "disclaimer": "TWDB: most well locations are not verified by state staff and may be inaccurate; users are responsible for checking accuracy, completeness and currency.",
                  "not_kept": ["Owner", "Driller", "OwnerWellNumber", "OtherWellNumber", "Remarks", "Comments"],
                  "tables": {}}
    # Each table records the download it was built from, so a refresh job that restores the tables from the workflow's
    # cache can say which GWDB it read, whatever gwdb.meta.json its checkout holds (round 8, step 75).
    origin = json.dumps({k: meta[k] for k in BUILT_FROM_KEYS})
    stamp = lambda schema: schema.with_metadata({BUILT_FROM: origin})        # noqa: E731

    # ---- wells --------------------------------------------------------------
    wells = Writer(os.path.join(out, "wells.parquet"), stamp(pa.schema([
        ("well", S), ("county", S), ("gma", S), ("gcd", S), ("aquifer", S), ("aquifer_code", S), ("classification", S),
        ("lat", F), ("lon", F), ("coordinate_source", S), ("well_depth_ft", F), ("land_elev_ft", F), ("land_elev_method", S),
        ("well_type", S), ("well_use", S), ("water_level_obs", S), ("current_level_well", B), ("quality_available", S),
        ("current_quality_well", B), ("pws_id", S), ("usgs_site", S), ("drilled", S)])))
    aquifers: dict = {}
    for r in _rows(z, "WellMain"):
        aq = (r.get("Aquifer") or "").strip()
        aquifers[aq] = aquifers.get(aq, 0) + 1
        wells.add({"well": r["StateWellNumber"].strip(), "county": r.get("County", "").strip(), "gma": r.get("GMA", "").strip() or None,
                   "gcd": r.get("GCD", "").strip() or None, "aquifer": aq or None, "aquifer_code": r.get("AquiferCode", "").strip() or None,
                   "classification": r.get("Classification", "").strip() or None,
                   "lat": _f(r.get("LatitudeDD")), "lon": _f(r.get("LongitudeDD")), "coordinate_source": r.get("CoordinateSource", "").strip() or None,
                   "well_depth_ft": _f(r.get("WellDepth")), "land_elev_ft": _f(r.get("LandSurfaceElevation")),
                   "land_elev_method": r.get("LandSurfaceElevationMethod", "").strip() or None,
                   "well_type": r.get("WellType", "").strip() or None, "well_use": r.get("WellUse", "").strip() or None,
                   "water_level_obs": r.get("WaterLevelObs", "").strip() or None,
                   "current_level_well": (r.get("CurrentWaterLevelWell", "").strip().upper() in ("Y", "YES", "TRUE", "1")),
                   "quality_available": r.get("WaterQualityAvailable", "").strip() or None,
                   "current_quality_well": (r.get("CurrentWaterQualityWell", "").strip().upper() in ("Y", "YES", "TRUE", "1")),
                   "pws_id": r.get("TCEQSourceId", "").strip() or None, "usgs_site": r.get("USGSSiteNumber", "").strip() or None,
                   "drilled": _day(r.get("DrillingEndDate"))})
    meta["tables"]["wells"] = {"rows": wells.close(), "source_lines": _data_lines(z, "WellMain"),
                               "aquifers": dict(sorted(aquifers.items(), key=lambda kv: -kv[1]))}
    print(f"  wells   {meta['tables']['wells']['rows']:,}  ({time.time()-t0:.0f}s)", flush=True)

    # ---- water levels -------------------------------------------------------
    levels = Writer(os.path.join(out, "levels.parquet"), stamp(pa.schema([
        ("well", S), ("table", S), ("aquifer", S), ("date", S), ("depth_ft", F), ("water_elev_ft", F), ("land_elev_ft", F),
        ("land_elev_method", S), ("publishable", B), ("status", S), ("method", S), ("questionable", B), ("agency", S)])))
    lo = hi = None; statuses: dict = {}
    for table in LEVEL_TABLES:
        for r in _rows(z, table):
            d = _day(r.get("MeasurementDate"))
            if d is None:
                y, m, dd = r.get("MeasurementYear", "").strip(), r.get("MeasurementMonth", "").strip(), r.get("MeasurmentDay", r.get("MeasurementDay", "")).strip()
                if y.isdigit() and m.isdigit() and dd.isdigit() and int(m) and int(dd):
                    d = f"{int(y):04d}-{int(m):02d}-{int(dd):02d}"
            st = (r.get("Status") or "").strip()
            statuses[st] = statuses.get(st, 0) + 1
            if d:
                lo = d if lo is None or d < lo else lo; hi = d if hi is None or d > hi else hi
            levels.add({"well": r["StateWellNumber"].strip(), "table": table[len("WaterLevels"):], "aquifer": (r.get("Aquifer") or "").strip() or None,
                        "date": d, "depth_ft": _f(r.get("DepthFromLSD")), "water_elev_ft": _f(r.get("WaterElevation")),
                        "land_elev_ft": _f(r.get("LandElevation")), "land_elev_method": (r.get("LandElevationMethod") or "").strip() or None,
                        "publishable": st.lower() == "publishable", "status": st or None,
                        "method": (r.get("MethodOfMeasurement") or "").strip() or None,
                        "questionable": bool((r.get("Remarks") or "").strip()), "agency": (r.get("MeasuringAgency") or "").strip() or None})
    meta["tables"]["levels"] = {"rows": levels.close(), "source_lines": _data_lines(z, *LEVEL_TABLES),
                                "date_min": lo, "date_max": hi, "status": statuses,
                                "depth_reference": "DepthFromLSD: feet below land surface; WaterElevation: feet above sea level from LandElevation (method stated per row)",
                                "questionable": "true where the source's Remarks column explains a reading that may not be the static level"}
    print(f"  levels  {meta['tables']['levels']['rows']:,}  ({time.time()-t0:.0f}s)", flush=True)

    # ---- water quality ------------------------------------------------------
    quality = Writer(os.path.join(out, "quality.parquet"), stamp(pa.schema([
        ("well", S), ("table", S), ("aquifer", S), ("sampled_aquifer", S), ("date", S), ("sample_no", S), ("reliability", S),
        ("code", S), ("unit", S), ("flag", S), ("value", F), ("plus_minus", F)])))
    params: dict = {}; lo = hi = None; flags: dict = {}
    for table in QUALITY_TABLES:
        for r in _rows(z, table):
            d = _day(r.get("SampleDate"))
            if d is None:
                y, m, dd = r.get("SampleYear", "").strip(), r.get("SampleMonth", "").strip(), r.get("SampleDay", "").strip()
                if y.isdigit() and m.isdigit() and dd.isdigit() and int(m) and int(dd):
                    d = f"{int(y):04d}-{int(m):02d}-{int(dd):02d}"
            code = (r.get("ParameterCode") or "").strip()
            p = params.setdefault(code, {"description": (r.get("ParameterDescription") or "").strip(), "units": {}, "rows": 0})
            p["rows"] += 1
            u = (r.get("ParameterUnitOfMeasure") or "").strip()
            p["units"][u] = p["units"].get(u, 0) + 1
            fl = (r.get("ParameterFlag") or "").strip()
            if fl:
                flags[fl] = flags.get(fl, 0) + 1
            if d:
                lo = d if lo is None or d < lo else lo; hi = d if hi is None or d > hi else hi
            quality.add({"well": r["StateWellNumber"].strip(), "table": table[len("WaterQuality"):], "aquifer": (r.get("Aquifer") or "").strip() or None,
                         "sampled_aquifer": (r.get("SampledAquifer") or "").strip() or None, "date": d,
                         "sample_no": (r.get("SampleNumber") or "").strip() or None, "reliability": (r.get("Reliability") or "").strip()[:60] or None,
                         "code": code, "unit": u or None, "flag": fl or None, "value": _f(r.get("ParameterValue")),
                         "plus_minus": _f(r.get("ParameterValuePlusMinus"))})
    meta["tables"]["quality"] = {"rows": quality.close(), "source_lines": _data_lines(z, *QUALITY_TABLES),
                                 "date_min": lo, "date_max": hi, "parameters": len(params), "flags": flags,
                                 "flag_meaning": "as published: < less than the value (a detection limit, not a concentration), > greater than, estimated, not detected, calculated"}
    with open(os.path.join(out, "parameters.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(sorted(params.items(), key=lambda kv: -kv[1]["rows"])), fh, indent=1)
    print(f"  quality {meta['tables']['quality']['rows']:,}  ({time.time()-t0:.0f}s)", flush=True)

    # ---- well tests ---------------------------------------------------------
    tests = Writer(os.path.join(out, "tests.parquet"), stamp(pa.schema([
        ("well", S), ("aquifer", S), ("date", S), ("test_type", S), ("yield_gpm", F), ("yield_at_least", B), ("drawdown_ft", F), ("hours", F)])))
    for r in _rows(z, "WellTest"):
        d = _day(r.get("WellTestDate"))
        if d is None:
            y, m, dd = r.get("WellTestYear", "").strip(), r.get("WellTestMonth", "").strip(), r.get("WellTestDay", "").strip()
            if y.isdigit() and m.isdigit() and dd.isdigit() and int(y) and int(m) and int(dd):
                d = f"{int(y):04d}-{int(m):02d}-{int(dd):02d}"
        raw = (r.get("Yield") or "").strip()
        tests.add({"well": r["StateWellNumber"].strip(), "aquifer": (r.get("Aquifer") or "").strip() or None, "date": d,
                   "test_type": (r.get("TestType") or "").strip() or None,
                   "yield_gpm": _f(raw.rstrip("+")), "yield_at_least": raw.endswith("+"),
                   "drawdown_ft": _f(r.get("Drawdown")), "hours": _f(r.get("Hours"))})
    meta["tables"]["tests"] = {"rows": tests.close(), "source_lines": _data_lines(z, "WellTest"),
                               "yield_units": "gallons per minute as reported; a trailing + in the source becomes yield_at_least"}
    print(f"  tests   {meta['tables']['tests']['rows']:,}  ({time.time()-t0:.0f}s)", flush=True)
    meta["seconds"] = round(time.time() - t0)
    with open(os.path.join(out, "gwdb.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    return meta


def built_from(path: str = os.path.join(OUT, "wells.parquet")) -> dict | None:
    """The download a GWDB table was built from, as the table records it (round 8, step 75): retrieved, zip_last_modified,
    zip_sha256 and transformation_version. None for a table built before the tables recorded it, or one that cannot be
    read."""
    try:
        import pyarrow.parquet as pq
        md = pq.read_schema(path).metadata or {}
        return json.loads(md[BUILT_FROM.encode()]) if BUILT_FROM.encode() in md else None
    except Exception:  # noqa: BLE001 — the caller says what it read either way
        return None


def described(path: str = os.path.join(OUT, "wells.parquet")) -> str:
    """How a store that read the GWDB wells table names it: by the download it was built from, when the table says."""
    if not os.path.exists(path):
        return "no GWDB wells table in this checkout"
    b = built_from(path)
    if not b:
        return "the GWDB wells table on disk, built before the tables recorded their download (see gwdb.meta.json)"
    return (f"the GWDB wells table built from TWDB's download of {b.get('zip_last_modified') or 'an unstated date'} "
            f"(retrieved {b.get('retrieved')}, sha256 {str(b.get('zip_sha256') or '')[:12]})")


def main() -> None:
    ap = argparse.ArgumentParser(description="TWDB Groundwater Database → local parquet tables")
    ap.add_argument("--no-download", action="store_true", help="rebuild from the zip already on disk")
    ap.add_argument("--zip", default=RAW)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fetched = None
    if not a.no_download or not os.path.exists(a.zip):
        print("downloading", URL, flush=True)
        fetched = download(a.zip)
    meta = build(a.zip, a.out, fetched)
    print(f"done in {meta['seconds']}s — wells {meta['tables']['wells']['rows']:,}, levels {meta['tables']['levels']['rows']:,}, "
          f"quality {meta['tables']['quality']['rows']:,}, tests {meta['tables']['tests']['rows']:,}")


if __name__ == "__main__":
    main()
