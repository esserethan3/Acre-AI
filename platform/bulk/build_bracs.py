#!/usr/bin/env python3
"""TWDB's Brackish Resources Aquifer Characterization System (BRACS)
database → data/water/bracs.json: the wells where TWDB holds a salinity
record, with what kind of record it is.

What. TWDB publishes the BRACS database as a Microsoft Access file
(dbBracs_Public_<mmddyyyy>.zip, 127 MB, 721 MB unzipped; kept under
data/water/raw/bracs/, never in git). This builder reads it in memory
(stage "extract": the zip member is parsed with the pure-Python
access_parser package — no Access, no ODBC — and the tables this store
needs are written as CSVs beside the zip; stage "build" reads the CSVs, so
anyone with Access can export the same tables by name instead) and keeps,
for every Texas well with at least one of these:

  samples   tblBracsWaterQuality: water samples TWDB gathered from reports,
            studies and agencies beyond its own Groundwater Database — the
            measured total dissolved solids (mg/L), the date, the sampled
            interval and the source TWDB cites;
  zones     tblWell_Geology's rows that carry a salinity zone (the
            "Hydrochemical" picks, and the lithologic and stratigraphic picks
            some studies classed too): TWDB's salinity zone by depth interval
            at the well (fresh, slightly saline, moderately saline, very
            saline, brine — its TDS classes from tblLkTDS_Range), interpreted
            from logs and samples. Consecutive intervals of one class merge;
            a merged interval keeps the unit its top piece names and, where
            its pieces name more than one, the unit its bottom piece names,
            so the whole interval is never given the top piece's name;
  gc_zones  tblSalinityZoneDetermination_GulfCoast: for the Gulf Coast
            study, the top and bottom depth of each salinity zone at the
            well;
  log_tds   tblGeophysicalLog_WQ rows with an interpreted TDS: a figure
            estimated from a geophysical log by a stated method.

Owner names, addresses, directions to the site, remarks and initials are
not extracted. Coordinates keep the decimals TWDB's table gives, up to
eight (about a millimetre): six for most wells, more where a position was
converted (round 9, step 80; five, from round 7's step 62, until then).

What it is not. A BRACS record is TWDB's evidence and interpretation at
that well: not a measurement of water under any other parcel, not a
yield, not a supply. Salinity changes with depth and place; a class is
TWDB's, by TDS; the classes' bounds are kept in the store. The site line
(bracs.py) says so.

Source (read 2026-09-16):
  https://www.twdb.texas.gov/groundwater/bracs/doc/dbBracs_Public_01272025.zip   (Last-Modified 2026-01-27)
  https://www.twdb.texas.gov/groundwater/bracs/                                  (program page)

Reader: access_parser 0.0.6 (pure Python) plus `construct` and `tabulate`,
all three in requirements.txt. Its sdist's setup.py trips on Debian's
patched system setuptools ("install_layout") but builds under pip's
isolated build (a venv, the runners); where it won't build, vendor the
package directory and point ACRE_ACCESS_PARSER at its parent.

Usage:
  python3 platform/bulk/build_bracs.py [--zip PATH] [--extract-only] [--no-extract]
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import glob
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import keep as keep_place  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)

VERSION = "bracs-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "bracs.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "bracs")
TABLES_DIR = os.path.join(RAW_DIR, "tables")
SOURCE_URL = "https://www.twdb.texas.gov/groundwater/bracs/doc/dbBracs_Public_01272025.zip"
GWDB_WELLS = os.path.join(ROOT, "data", "gwdb", "wells.parquet")
NODATA = {-99999, -99999.0, "-99999", "", None}
TX_BOX = (25.5, 36.7, -106.9, -93.4)

# table → (columns kept, row filter)
EXTRACT = {
    "tblWell_Location": (["WELL_ID", "LATDD", "LONGDD", "STATE_NAME", "COUNTY_NAME", "DEPTH_WELL", "DEPTH_TOTAL", "WELL_TYPE", "WELL_USE",
                          "SOURCE_WELL_DATA", "AGENCY", "DRILL_DATE", "LOCATION_METHOD"], None),
    "tblBracsWaterQuality": (["WELL_ID", "yy_date", "mm_date", "dd_date", "sample_number", "STATE_WELL_NUMBER", "top_s_interval", "bottom_s_interval",
                              "q70300_tds", "q00940_chloride_mg", "SOURCE_DATA", "collecting_agency", "reliability_rem"], None),
    "tblWell_Geology": (["WELL_ID", "RECORD_NUMBER", "DEPTH_TOP", "DEPTH_BOTTOM", "GEOLOGIC_PICK", "HYDROCHEMICAL_TDS_ZONE", "GT", "STRATIGRAPHIC_NAME",
                         "HYDROGEOLOGIC_NAME", "SOURCE_GEOLOGIC_DATA"],
                        lambda r: str(r.get("HYDROCHEMICAL_TDS_ZONE") or "").strip() not in ("", "Unknown")),
    "tblSalinityZoneDetermination_GulfCoast": (None, None),          # every column but the private ones
    "tblGeophysicalLog_WQ": (["WELL_ID", "GL_NUMBER", "DF", "TDS_INTERPRETED", "LITHOLOGIC_UNIT_THICKNESS", "CON_TDS_METHOD", "STRATIGRAPHIC_NAME"],
                             lambda r: (r.get("TDS_INTERPRETED") or 0) not in (0, 0.0, None)),
    "tblLkTDS_Range": (None, None),
    "tblLkSourceWellData": (["SOURCE_WELL_DATA", "AGENCY", "DESCRIPTION", "WEB_ADDRESS", "Reference"], None),
}
PRIVATE = {"OWNER", "ADDRESS", "CITY", "SITE_DIRECTIONS", "REMARKS", "INITIALS", "USER_NAME"}
ZONE_ORDER = ["Fresh", "Slightly Saline", "Moderately Saline", "Very Saline", "Brine"]
GC_ZONES = (("SS", "Slightly Saline"), ("MS", "Moderately Saline"), ("VS", "Very Saline"), ("BR", "Brine"))


# ----------------------------------------------------------------- extract
def _reader():
    extra = os.environ.get("ACRE_ACCESS_PARSER")
    if extra:
        sys.path.insert(0, extra)
    import access_parser.access_parser as apm  # noqa: WPS433
    return apm


def extract(zip_path: str, tables_dir: str = TABLES_DIR) -> dict:
    """Parse the Access file inside the zip in memory and write the needed tables as CSVs."""
    apm = _reader()
    z = zipfile.ZipFile(zip_path)
    member = next(n for n in z.namelist() if n.lower().endswith(".accdb"))
    data = z.read(member)
    apm.read_db_file = lambda p: data                       # the parser wants a path; hand it the bytes
    db = apm.AccessParser(member)
    os.makedirs(tables_dir, exist_ok=True)
    counts = {}
    for name, (cols, keep) in EXTRACT.items():
        tb = db.parse_table(name)
        have = list(tb.keys())
        use = [c for c in (cols or have) if c in have and c.upper() not in PRIVATE]
        n = len(tb[have[0]]) if have else 0
        out = os.path.join(tables_dir, name + ".csv")
        written = 0
        with open(out + ".part", "w", encoding="utf-8", newline="") as fh:
            wr = csv.writer(fh)
            wr.writerow(use)
            for i in range(n):
                row = {c: tb[c][i] for c in use}
                if keep and not keep({c: tb[c][i] for c in have}):
                    continue
                wr.writerow(["" if row[c] is None else row[c] for c in use])
                written += 1
        os.replace(out + ".part", out)
        counts[name] = written
    with open(os.path.join(tables_dir, "extract.json"), "w", encoding="utf-8") as fh:
        json.dump({"zip": os.path.basename(zip_path), "member": member, "extracted": _dt.date.today().isoformat(), "rows": counts}, fh, indent=1)
    return counts


# ------------------------------------------------------------------- build
def _f(v):
    if v in NODATA:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if x == -99999 or x != x else x


def _i(v):
    x = _f(v)
    return None if x is None else int(round(x))


def _rows(tables_dir: str, name: str):
    p = os.path.join(tables_dir, name + ".csv")
    if not os.path.exists(p):
        # every table comes from one extract; a missing one is a broken extract, never an empty table (round 7: a build
        # pointed at the wrong folder wrote 0 wells over the store)
        raise SystemExit(f"{p} is missing: run the extract first (build_bracs.py --zip <the dbBracs zip>)")
    with open(p, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def tds_classes(tables_dir: str) -> list[dict]:
    out = []
    for r in _rows(tables_dir, "tblLkTDS_Range"):
        lo, hi = _i(r.get("TDS_LOW")), _i(r.get("TDS_HIGH"))
        if lo is None or lo < 0:
            continue
        out.append({"low": lo, "high": hi, "term": (r.get("SALINITY_TERM") or "").strip(), "group": (r.get("BRACKISH_TERM") or "").strip()})
    out.sort(key=lambda c: c["low"])
    return out


def classify(tds: float, classes: list[dict]) -> str | None:
    for c in classes:
        if c["low"] <= tds <= (c["high"] if c["high"] is not None else 10 ** 9):
            return c["term"]
    return None


def _date(y, m, d) -> str | None:
    y, m, d = _i(y), _i(m), _i(d)
    if not y or y < 1800:
        return None
    if m and 1 <= m <= 12:
        if d and 1 <= d <= 31:
            try:
                return _dt.date(y, m, d).isoformat()
            except ValueError:
                pass
        return f"{y:04d}-{m:02d}"
    return f"{y:04d}"


def _zones_of(rows) -> list[list]:
    """[[top_ft, bottom_ft or None, class, unit or None]] from a well's hydrochemical picks, merged where consecutive.

    A merged interval's unit is its top piece's. Where its pieces do not all name the same unit, the bottom piece's unit
    (None where it names none) follows as a fifth item: well 24056's slightly saline 122–695 ft is four picks, from the
    Glen Rose Formation, Upper to the Cow Creek Limestone, and reads that way, never as all Upper Glen Rose."""
    picks = []
    for r in rows:
        z = (r.get("HYDROCHEMICAL_TDS_ZONE") or "").strip()
        top = _i(r.get("DEPTH_TOP"))
        if z not in ZONE_ORDER or top is None:
            continue
        bottom = _i(r.get("DEPTH_BOTTOM"))
        unit = (r.get("HYDROGEOLOGIC_NAME") or r.get("STRATIGRAPHIC_NAME") or "").strip() or None
        picks.append([top, bottom, z, unit])
    picks.sort(key=lambda p: (p[0], p[1] if p[1] is not None else 10 ** 9))
    out: list[list] = []
    units: list[list] = []                     # the unit each merged piece names, in depth order
    for p in picks:
        if out and out[-1][2] == p[2] and out[-1][1] is not None and p[0] <= out[-1][1]:
            out[-1][1] = p[1] if (p[1] is None or out[-1][1] is None) else max(out[-1][1], p[1])
            units[-1].append(p[3])
        else:
            out.append(p)
            units.append([p[3]])
    for z, us in zip(out, units):
        if len(set(us)) > 1:
            z.append(us[-1])
    return out


def _gc_zones_of(r: dict) -> list[list]:
    """[[top_ft, bottom_ft or None, class]] from the Gulf Coast determination's *_T_D/*_B_D columns."""
    out = []
    for pre, term in GC_ZONES:
        for col in r:
            if not col.startswith(pre + "_") or not col.endswith("_T_D"):
                continue
            top = _i(r.get(col))
            if top is None:
                continue
            bcol = col[:-4] + "_B_D"
            bottom = _i(r.get(bcol)) if bcol in r else None
            out.append([top, bottom, term])
    out.sort(key=lambda p: (p[0], p[1] if p[1] is not None else 10 ** 9))
    return out


# The GWDB parquet is gitignored, so a checkout without it (a refresh run on GitHub's runner) marked no sample well as also
# in the GWDB: the first bracs refresh pull request (2026-11-01) dropped all 1,435 marks, and with them the brackish line's
# "also in TWDB's Groundwater Database". The marks are carried from the store on disk instead, by state well number.
CARRIED_MARKS = "carried from bracs.json as built"


def carried_gwdb_marks(previous_path: str, why: str = "the GWDB parquet is not in this checkout (gitignored)") -> tuple[set, str]:
    """(the state well numbers the store at previous_path marks as also in the GWDB, the note the meta keeps), for a build
    without the GWDB parquet, or one that could not read it; a carried store's note is kept, so its date stays the full
    build's, and the table that full build read is named when it said."""
    try:
        with open(previous_path, encoding="utf-8") as fh:
            prev = json.load(fh)
    except (OSError, ValueError):
        return set(), f"none: {why}, and no earlier store was on disk to carry from"
    ids = {w["state_well"] for w in prev.get("wells") or [] if w.get("in_gwdb") and w.get("state_well")}
    pm = prev.get("meta") or {}
    was = str(pm.get("gwdb_marks") or "")
    note = was if was.startswith(CARRIED_MARKS) else (f"{CARRIED_MARKS} {pm.get('retrieved')}: {why}"
                                                      + (f"; that build read {was}" if was.startswith("the GWDB wells table") and "built from" in was else ""))
    return ids, note


def build(tables_dir: str = TABLES_DIR, out_path: str = OUT_PATH) -> dict:
    classes = tds_classes(tables_dir)
    sources = {(r.get("SOURCE_WELL_DATA") or "").strip(): (r.get("AGENCY") or "").strip() for r in _rows(tables_dir, "tblLkSourceWellData")}
    wells: dict[int, dict] = {}
    for r in _rows(tables_dir, "tblWell_Location"):
        wid = _i(r.get("WELL_ID"))
        lat, lon = _f(r.get("LATDD")), _f(r.get("LONGDD"))
        if wid is None or lat is None or lon is None or (r.get("STATE_NAME") or "").strip().lower() != "texas":
            continue
        if not (TX_BOX[0] <= lat <= TX_BOX[1] and TX_BOX[2] <= lon <= TX_BOX[3]):
            continue
        wells[wid] = {"id": wid, "lat": keep_place(lat), "lon": keep_place(lon), "county": (r.get("COUNTY_NAME") or "").strip().title() or None,
                      "depth_ft": _i(r.get("DEPTH_WELL")) or _i(r.get("DEPTH_TOTAL")), "type": (r.get("WELL_TYPE") or "").strip() or None,
                      "use": (r.get("WELL_USE") or "").strip() or None, "source": (r.get("SOURCE_WELL_DATA") or "").strip() or None}
    # The marks name the table they came from by the download it was built from (round 8, step 75). A table that cannot be
    # read (pyarrow missing, say) is carried as an absent one is: until round 8 such a build dropped every mark.
    if os.path.exists(GWDB_WELLS):
        try:
            import pyarrow.parquet as pq
            import build_gwdb                                           # noqa: PLC0415
            gwdb_ids = {str(w).strip().zfill(7) for w in pq.read_table(GWDB_WELLS, columns=["well"]).column("well").to_pylist() if w}
            gwdb_marks = build_gwdb.described(GWDB_WELLS) + " (data/gwdb/wells.parquet)"
        except Exception as e:  # noqa: BLE001 — the GWDB store is optional context, carried when it cannot be read
            gwdb_ids, gwdb_marks = carried_gwdb_marks(out_path, f"the GWDB parquet could not be read ({type(e).__name__}: {e})"[:200])
    else:
        gwdb_ids, gwdb_marks = carried_gwdb_marks(out_path)
    # samples
    for r in _rows(tables_dir, "tblBracsWaterQuality"):
        wid = _i(r.get("WELL_ID")); w = wells.get(wid) if wid is not None else None
        tds = _f(r.get("q70300_tds"))
        if w is None or tds is None or tds <= 0:
            continue
        s = {"date": _date(r.get("yy_date"), r.get("mm_date"), r.get("dd_date")), "tds_mgl": round(tds), "class": classify(tds, classes),
             "source": (r.get("SOURCE_DATA") or "").strip() or None}
        cl = _f(r.get("q00940_chloride_mg"))
        if cl is not None and cl >= 0:
            s["chloride_mgl"] = round(cl)
        top, bottom = _i(r.get("top_s_interval")), _i(r.get("bottom_s_interval"))
        if top is not None or bottom is not None:
            s["interval_ft"] = [top, bottom]
        swn = str(r.get("STATE_WELL_NUMBER") or "").strip()
        if swn and swn not in ("0", "-99999"):
            w["state_well"] = swn.zfill(7)
            if w["state_well"] in gwdb_ids:
                w["in_gwdb"] = True
        ss = w.setdefault("samples", [])
        if s not in ss:
            ss.append(s)
    # hydrochemical zones
    by_well: dict[int, list] = {}
    for r in _rows(tables_dir, "tblWell_Geology"):
        wid = _i(r.get("WELL_ID"))
        if wid in wells:
            by_well.setdefault(wid, []).append(r)
    for wid, rows in by_well.items():
        z = _zones_of(rows)
        if z:
            wells[wid]["zones"] = z
    # Gulf Coast salinity-zone determinations (their own coordinates; WELL_ID 0 rows key by state well number)
    extra_id = -1
    for r in _rows(tables_dir, "tblSalinityZoneDetermination_GulfCoast"):
        z = _gc_zones_of(r)
        if not z:
            continue
        wid = _i(r.get("WELL_ID"))
        w = wells.get(wid) if wid else None
        if w is None:
            lat, lon = _f(r.get("LATDD")), _f(r.get("LONGDD"))
            if lat is None or lon is None or not (TX_BOX[0] <= lat <= TX_BOX[1] and TX_BOX[2] <= lon <= TX_BOX[3]):
                continue
            swn = str(r.get("STATE_WELL_NUMBER") or "").strip()
            w = {"id": extra_id, "lat": keep_place(lat), "lon": keep_place(lon), "county": None, "depth_ft": _i(r.get("DEPTH_WELL")), "type": None, "use": None,
                 "source": "Gulf Coast salinity-zone determination"}
            if swn and swn not in ("0", "-99999"):
                w["state_well"] = swn.zfill(7)
            wells[extra_id] = w
            extra_id -= 1
        w["gc_zones"] = z
        if (r.get("SALINITY_ZONE") or "").strip():
            w["gc_zone_at_screen"] = (r.get("SALINITY_ZONE") or "").strip()
    # log-interpreted TDS
    for r in _rows(tables_dir, "tblGeophysicalLog_WQ"):
        wid = _i(r.get("WELL_ID")); w = wells.get(wid) if wid is not None else None
        tds = _f(r.get("TDS_INTERPRETED"))
        if w is None or not tds or tds <= 0:
            continue
        w.setdefault("log_tds", []).append({"depth_ft": _i(r.get("DF")), "thickness_ft": _i(r.get("LITHOLOGIC_UNIT_THICKNESS")), "tds_mgl": round(tds),
                                            "class": classify(tds, classes), "method": (r.get("CON_TDS_METHOD") or "").strip() or None,
                                            "unit": (r.get("STRATIGRAPHIC_NAME") or "").strip() or None})
    keep = [w for w in wells.values() if any(k in w for k in ("samples", "zones", "gc_zones", "log_tds"))]
    for w in keep:
        if w.get("source") in sources and sources[w["source"]]:
            w["agency"] = sources[w["source"]]
        if "samples" in w:
            w["samples"].sort(key=lambda s: s.get("date") or "")
        if "log_tds" in w:
            w["log_tds"].sort(key=lambda s: s.get("depth_ft") or 0)
    keep.sort(key=lambda w: (w["lat"], w["lon"], w["id"]))
    ex = {}
    p = os.path.join(tables_dir, "extract.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            ex = json.load(fh)
    m = re.search(r"(\d{2})(\d{2})(\d{4})", ex.get("zip") or os.path.basename(SOURCE_URL))
    release = f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None
    zips = sorted(glob.glob(os.path.join(RAW_DIR, "dbBracs_Public_*.zip")))
    # the day the database was downloaded (the zip's own date), not the day of a rebuild from it
    retrieved = (_dt.date.fromtimestamp(os.path.getmtime(zips[-1])) if zips else _dt.date.today()).isoformat()
    meta = {"version": VERSION, "retrieved": retrieved, "release": release, "source_url": SOURCE_URL, "extracted": ex.get("extracted"),
            "wells": len(keep), "with_samples": sum(1 for w in keep if "samples" in w), "samples": sum(len(w.get("samples") or []) for w in keep),
            "with_zones": sum(1 for w in keep if "zones" in w), "with_gc_zones": sum(1 for w in keep if "gc_zones" in w),
            "with_log_tds": sum(1 for w in keep if "log_tds" in w), "sample_wells_also_in_gwdb": sum(1 for w in keep if w.get("in_gwdb")),
            "gwdb_marks": gwdb_marks,
            "counties": len({w["county"] for w in keep if w.get("county")}), "tds_classes": classes, "units": "TDS and chloride in mg/L; depths in feet below land surface",
            "note": ("TWDB's BRACS records at each well: samples TWDB gathered beyond its Groundwater Database (source cited per sample), its salinity "
                     "zone by depth interval interpreted from logs and samples, the Gulf Coast study's zone tops and bottoms, and TDS figures estimated "
                     "from geophysical logs by a stated method. Evidence and interpretation at that well only — not a measurement of water under another "
                     "parcel, not a yield, not a supply. Owner names, addresses, directions and remarks are not extracted. Read at render time by the "
                     "brackish_evidence line through bracs.py.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "wells": keep}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--zip", default=None, help="the dbBracs_Public_*.zip (default: the newest under data/water/raw/bracs/)")
    ap.add_argument("--extract-only", action="store_true")
    ap.add_argument("--no-extract", action="store_true", help="build from the CSVs already extracted")
    a = ap.parse_args(argv)
    if not a.no_extract:
        zp = a.zip or (sorted(glob.glob(os.path.join(RAW_DIR, "dbBracs_Public_*.zip"))) or [None])[-1]
        if not zp:
            raise SystemExit(f"no dbBracs_Public_*.zip under {RAW_DIR}; download it from {SOURCE_URL}")
        counts = extract(zp)
        print("extracted " + ", ".join(f"{k} {v:,}" for k, v in counts.items()))
        if a.extract_only:
            return 0
    m = build()
    print(f"{m['wells']:,} BRACS wells with a salinity record ({m['with_samples']:,} sampled, {m['samples']:,} samples; {m['with_zones']:,} with zones by depth; "
          f"{m['with_gc_zones']:,} Gulf Coast determinations; {m['with_log_tds']:,} log-interpreted) in {m['counties']} counties → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
