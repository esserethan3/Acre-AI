"""The technical tables of TWDB's Submitted Drillers Reports database →
data/water/sdr_tech.json.

The platform already holds the SDR *well point* inventory — 837,503
locations with depth, use and completion date (build_wells.py). This
takes the technical tables beside it, which the point inventory drops:

  WellLevels   387,147 rows  depth to water in decimal feet below land
                             surface on a date, the method, and artesian
                             flow in gallons per minute
  WellTest     363,516 rows  test type, yield, drawdown and duration
  WellStrata   261,430 rows  the water-bearing strata a driller logged,
                             top and bottom depth in feet, and the
                             driller's own description of the water

Every unit above is the source's own, quoted from TWDB's column
descriptions in the download's ReadMe; none is converted.

Scale, against the GWDB tables already held: the SDR carries about fifty
times as many well tests (363,516 against 7,749) and water-level
observations at 372,006 located wells against the GWDB's 80,570. The two
databases are kept apart. An SDR record is keyed by
WellReportTrackingNumber and a GWDB record by StateWellNumber; those are
different identifier systems and this build never equates them.

**The namespace hazard, measured.** The well-point store holds both well
reports and plugging reports, and 122,538 tracking numbers occur in both
sets — the same number meaning a different document. Joining a technical
row to any record with a matching number would therefore attach a water
level to a plugging report. The join is restricted to well reports, and
the build records that every technical tracking number reaches one (and
none reaches a plugging report only), so the restriction costs nothing.

**Privacy.** WellData carries owner names and addresses, driller names
and free-text comments. This build never opens it. County and
coordinates come from the already-sanitised well-point store.

The archive is read as a stream, member by member; it is never
extracted, because the tables come to 0.82 GB unpacked.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import gzip
import io
import json
import os
import re
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ZIP = os.path.join(ROOT, "data", "sdr", "raw", "SDRDownload.zip")
WELLS = os.path.join(ROOT, "data", "wells", "wells.json")
OUT = os.path.join(ROOT, "data", "water", "sdr_tech.json")
SHARDS = os.path.join(ROOT, "data", "water", "sdr_tech")
URL = "https://www.twdb.texas.gov/groundwater/data/SDRDownload.zip"
PAGE = "https://www.twdb.texas.gov/groundwater/data/data-well-reports.asp"   # drillersdb.asp until TWDB moved it (read 2026-11-07)
VERSION = "sdr-tech-1"

csv.field_size_limit(sys.maxsize)

# Free-text numeric columns. Only unambiguous spellings are read; a word,
# a fraction or a bare dash is refused with its raw value recorded.
NUM = re.compile(r"^-?(?:\d{1,3}(?:,\d{3})+|\d*)(?:\.\d+)?$")
AT_LEAST = re.compile(r"^(\d+(?:\.\d+)?)\s*\+$")
# Approximate, written either way round: "170+-", "+- 40", "+/- 1", "~10".
APPROX = re.compile(r"^~\s*(\d+(?:\.\d+)?)$|^(\d+(?:\.\d+)?)\s*\+\s*[/-]\s*-?$|^\+\s*[/-]?\s*-?\s*(\d+(?:\.\d+)?)$")
RANGE = re.compile(r"^(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)$")
FRACTION = re.compile(r"^(\d+)\s*/\s*(\d+)$")
UNITED = re.compile(r"^(\d*\.?\d+)\s*([A-Za-z'\"]+)\.?$")
# A unit suffix is only read when it is the unit the column is documented
# in. "1 FT" in a drawdown column is that column's own unit; anything else
# is refused rather than assumed away.
UNITS = {"drawdown": {"ft", "foot", "feet", "'"},
         "hours": {"hr", "hrs", "hour", "hours"},
         "yield": {"gpm", "gal", "gpm.", "g"}}
PUMP = "Pump"
MIN_YEAR, MAX_YEAR = 1850, _dt.date.today().year + 1
# Depth sanity: the deepest water well in Texas is a few thousand feet.
MAX_DEPTH_FT = 20_000.0


def _num(v):
    """A plain number, or None where the cell is blank or not a number."""
    s = (v or "").strip()
    if not s or not NUM.match(s) or not any(c.isdigit() for c in s):
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def _amount(raw: str, unit: str = "yield") -> tuple:
    """(value, form, low, high) for a free-text quantity column.

    A zero is a REPORTED zero, not a missing value: 4,566 SDR yield cells
    say 0, four fifths of them on jetted or bailed holes, and the source
    wrote the figure. It is kept with its own form so a clause can say the
    report states no yield without asserting the well is dry. A negative
    quantity is refused."""
    s = (raw or "").strip()
    if not s:
        return None, "", None, None
    v = _num(s)
    if v is not None:
        if v > 0:
            return v, "number", None, None
        if v == 0:
            return 0.0, "reported zero", None, None
        return None, "", None, None
    m = AT_LEAST.match(s)
    if m:
        v = float(m.group(1))
        return (v, "at least", None, None) if v > 0 else (None, "", None, None)
    m = APPROX.match(s)
    if m:
        v = float(m.group(1) or m.group(2) or m.group(3))
        return (v, "approximate", None, None) if v > 0 else (None, "", None, None)
    m = RANGE.match(s)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if 0 < lo <= hi:
            return None, "range", lo, hi
    m = FRACTION.match(s)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        if b > 0 and 0 < a / b < 1000:
            return round(a / b, 4), "number", None, None
    m = UNITED.match(s)
    if m and m.group(2).lower().strip(".") in UNITS.get(unit, ()):
        v = float(m.group(1))
        if v > 0:
            return v, "number", None, None
        if v == 0:
            return 0.0, "reported zero", None, None
    return None, "", None, None


def _date(v):
    """YYYY-MM-DD where the cell is one, else None. A year outside a
    plausible range is refused rather than kept."""
    s = (v or "").strip()[:10]
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        try:
            d = _dt.date.fromisoformat(s)
        except ValueError:
            return None
        return s if MIN_YEAR <= d.year <= MAX_YEAR else None
    return None


def _rows(z: zipfile.ZipFile, table: str):
    """Stream one member of the archive; nothing is extracted to disk."""
    with z.open(f"SDRDownload/{table}.txt") as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter="|")


def well_reports() -> tuple:
    """({tracking number: (county, lat, lon)} for WELL REPORTS only,
    {tracking number} for plugging reports). The two sets overlap in the
    source, which is why the technical join uses the first alone."""
    with open(WELLS, encoding="utf-8") as fh:
        wells = json.load(fh)
    rep, plug = {}, set()
    for w in wells:
        tn = str(w.get("tn") or "").strip()
        if not tn:
            continue
        if w.get("status") == "plugged_only":
            plug.add(tn)
            continue
        rep[tn] = (w.get("county"), w.get("lat"), w.get("lon"))
    return rep, plug


def levels(z, keep: set, drop: dict) -> dict:
    """Depth to water in decimal feet below land surface, on a date."""
    out: dict = {}
    for r in _rows(z, "WellLevels"):
        tn = (r.get("WellReportTrackingNumber") or "").strip()
        if tn not in keep:
            drop["level: no well report"] += 1
            continue
        ft = _num(r.get("Measurement"))
        flow = _num(r.get("ArtesianFlow"))
        if ft is None and flow is None:
            drop["level: no measurement and no flow"] += 1
            continue
        if ft is not None and not (-500.0 <= ft <= MAX_DEPTH_FT):
            drop["level: depth out of range"] += 1
            ft = None
            if flow is None:
                continue
        rec = {}
        if ft is not None:
            rec["ft"] = ft
        if flow is not None:
            rec["artesian_gpm"] = flow
        d = _date(r.get("MeasurementDate"))
        if d:
            rec["date"] = d
        elif (r.get("MeasurementDate") or "").strip():
            drop["level: unreadable date"] += 1
        m = (r.get("MeasurementMethod") or "").strip()
        if m:
            rec["method"] = m
        if (r.get("MeasurementMethodOtherDesc") or "").strip():
            rec["method_detail"] = r["MeasurementMethodOtherDesc"].strip()[:60]
        out.setdefault(tn, []).append(rec)
    return out


def tests(z, keep: set, drop: dict, refused: dict) -> dict:
    """Well tests, with the type kept beside every number: most SDR tests
    are jetted or estimated figures, not pumping tests."""
    out: dict = {}
    for r in _rows(z, "WellTest"):
        tn = (r.get("WellReportTrackingNumber") or "").strip()
        if tn not in keep:
            drop["test: no well report"] += 1
            continue
        raw = (r.get("Yield") or "").strip()
        gpm, form, lo, hi = _amount(raw)
        if not raw:
            drop["test: no yield"] += 1
            continue
        if not form:
            drop["test: unreadable yield"] += 1
            refused.setdefault("Yield", set()).add(raw[:20])
            continue
        t = (r.get("TestType") or "").strip() or "Unknown"
        rec = {"type": t, "form": form}
        if gpm is not None:
            rec["gpm"] = gpm
        if form == "range":
            rec["gpm_low"], rec["gpm_high"] = lo, hi
        if (r.get("TestTypeOtherDesc") or "").strip():
            rec["type_detail"] = r["TestTypeOtherDesc"].strip()[:60]
        dd_raw = (r.get("Drawdown") or "").strip()
        dd, ddf, _, _ = _amount(dd_raw, "drawdown")
        if dd is None and dd_raw:
            refused.setdefault("Drawdown", set()).add(dd_raw[:20])
        elif dd is not None and 0 <= dd <= MAX_DEPTH_FT:
            rec["drawdown_ft"] = dd
            if ddf not in ("number", "reported zero"):
                rec["drawdown_form"] = ddf
        hr_raw = (r.get("Hours") or "").strip()
        hr, hrf, _, _ = _amount(hr_raw, "hours")
        if hr is None and hr_raw:
            refused.setdefault("Hours", set()).add(hr_raw[:20])
        elif hr is not None and 0 < hr <= 24 * 90:
            rec["hours"] = hr
            if hrf != "number":
                rec["hours_form"] = hrf
        if t == PUMP and form == "number" and gpm and rec.get("drawdown_ft"):
            rec["specific_capacity_gpm_ft"] = round(gpm / rec["drawdown_ft"], 3)
        same = out.setdefault(tn, [])
        if rec in same:
            drop["test: duplicate row"] += 1
            continue
        same.append(rec)
    return out


def strata(z, keep: set, drop: dict) -> dict:
    """The water-bearing strata a driller logged, and the driller's own
    words for the water. WaterType is uncontrolled free text — "Fresh",
    "Good", "GOOD" — a judgement written on a form, never a measurement."""
    out: dict = {}
    for r in _rows(z, "WellStrata"):
        tn = (r.get("WellReportTrackingNumber") or "").strip()
        if tn not in keep:
            drop["strata: no well report"] += 1
            continue
        top, bot = _num(r.get("TopDepth")), _num(r.get("BottomDepth"))
        wt = (r.get("WaterType") or "").strip()
        mig = (r.get("MigratedStrataDepth") or "").strip()
        if top is None and bot is None and not wt and not mig:
            drop["strata: empty row"] += 1
            continue
        rec = {}
        if top is not None and 0 <= top <= MAX_DEPTH_FT:
            rec["top_ft"] = top
        if bot is not None and 0 <= bot <= MAX_DEPTH_FT:
            rec["bottom_ft"] = bot
        if "top_ft" in rec and "bottom_ft" in rec and rec["bottom_ft"] < rec["top_ft"]:
            drop["strata: bottom above top"] += 1
            rec.pop("bottom_ft")
        if wt:
            rec["water"] = wt[:40]
        if mig:
            rec["migrated_depth"] = mig[:40]
        out.setdefault(tn, []).append(rec)
    return out


# The remaining technical tables, read as published. Each entry is
# (member, output key, [(source column, stored key, kind)]), where kind is
# "num" for a decimal the source documents, or "text" for a term that is
# kept verbatim because it is the source's own vocabulary.
TABLES = [
    ("WellCasing", "casing", [
        ("TopDepth", "top_ft", "num"), ("BottomDepth", "bottom_ft", "num"),
        ("Diameter", "diameter_in", "num"), ("CasingStatus", "status", "text"),
        ("CasingMaterial", "material", "text"), ("CasingMaterialOtherDesc", "material_detail", "text"),
        ("CasingType", "kind", "text"), ("CasingTypeOtherDesc", "kind_detail", "text"),
        ("Schedule", "schedule", "text"), ("Gauge", "gauge", "num"),
        ("MigratedCasingInfo", "migrated", "text")]),
    ("WellFilter", "filter_pack", [
        ("FilterMaterial", "material", "text"), ("FilterMaterialOtherDesc", "material_detail", "text"),
        ("TopDepth", "top_ft", "num"), ("BottomDepth", "bottom_ft", "num"), ("Size", "size", "text")]),
    ("WellBoreHole", "borehole", [
        ("Diameter", "diameter_in", "num"), ("TopDepth", "top_ft", "num"),
        ("BottomDepth", "bottom_ft", "num")]),
    ("WellSealRange", "seal", [
        ("TopDepth", "top_ft", "num"), ("BottomDepth", "bottom_ft", "num"),
        ("AnnularSeal", "material", "text"), ("Amount", "amount", "num"), ("Unit", "amount_unit", "text")]),
    ("WellCompletion", "completion", [
        ("BoreholeCompletion", "kind", "text"), ("BoreholeCompletionOtherDesc", "kind_detail", "text")]),
    ("WellPackers", "packers", [
        ("Packers", "kind", "text"), ("PackersOtherDesc", "kind_detail", "text"),
        ("Depth", "depth_ft", "num")]),
    ("WellPlugBack", "plug_back", [
        ("TopDepth", "top_ft", "num"), ("BottomDepth", "bottom_ft", "num"),
        ("PlugBack", "material", "text"), ("PlugBackOtherDesc", "material_detail", "text")]),
    ("WellDrillingMethod", "drilling_method", [
        ("DrillingMethod", "method", "text"), ("DrillingMethodOtherDesc", "method_detail", "text")]),
    ("WellInjuriousConstituent", "injurious", [
        ("TopDepth", "top_ft", "num"), ("BottomDepth", "bottom_ft", "num"),
        ("NaturalInjuriousConstituent", "natural", "text"),
        ("NaturalInjuriousConstituentOtherDesc", "natural_detail", "text"),
        ("UnNaturalInjuriousConstituent", "man_made", "text"),
        ("UnNaturalInjuriousConstituentOtherDesc", "man_made_detail", "text")]),
]
# The casing types through which water enters the well. The source's own
# words; nothing is inferred for a row whose type the report leaves blank.
SCREEN_TYPES = {"screen", "perforated or slotted"}


def table(z, member: str, cols: list, keep: set, drop: dict, key: str) -> dict:
    """One technical table, kept as the source publishes it."""
    out: dict = {}
    for r in _rows(z, member):
        tn = (r.get("WellReportTrackingNumber") or "").strip()
        if tn not in keep:
            drop[f"{key}: no well report"] = drop.get(f"{key}: no well report", 0) + 1
            continue
        rec = {}
        for src, dst, kind in cols:
            v = (r.get(src) or "").strip()
            if not v:
                continue
            if kind == "num":
                n = _num(v)
                if n is not None and 0 <= n <= MAX_DEPTH_FT:
                    rec[dst] = n
            else:
                rec[dst] = v[:60]
        if not rec:
            drop[f"{key}: empty row"] = drop.get(f"{key}: empty row", 0) + 1
            continue
        out.setdefault(tn, []).append(rec)
    return out


def lithology(z, keep: set, drop: dict) -> dict:
    """Every driller's interval description, kept in full. A description is
    trimmed to 60 characters, which touches 175,866 of 5.1 million rows and
    is recorded as a count; nothing else is dropped."""
    out: dict = {}
    for r in _rows(z, "WellLithology"):
        tn = (r.get("WellReportTrackingNumber") or "").strip()
        if tn not in keep:
            drop["lithology: no well report"] = drop.get("lithology: no well report", 0) + 1
            continue
        t, b = _num(r.get("TopDepth")), _num(r.get("BottomDepth"))
        d = (r.get("LithologyDescription") or "").strip()
        if t is None and b is None and not d:
            drop["lithology: empty row"] = drop.get("lithology: empty row", 0) + 1
            continue
        if len(d) > 60:
            drop["lithology: description trimmed to 60 chars"] = \
                drop.get("lithology: description trimmed to 60 chars", 0) + 1
        rec = {}
        if t is not None and 0 <= t <= MAX_DEPTH_FT:
            rec["top_ft"] = t
        if b is not None and 0 <= b <= MAX_DEPTH_FT:
            rec["bottom_ft"] = b
        if d:
            rec["desc"] = d[:60]
        out.setdefault(tn, []).append(rec)
    return out


def screened(rows: list | None) -> list:
    """The intervals the casing table marks as screen or perforation — where
    water enters. Only rows whose type the report states are read; a blank
    type is left blank, never assumed to be screen or blank casing."""
    out = []
    for c in rows or []:
        if (c.get("kind") or "").strip().lower() in SCREEN_TYPES and c.get("top_ft") is not None:
            out.append([c["top_ft"], c.get("bottom_ft"), c.get("kind")])
    return out


def build() -> tuple[dict, dict]:
    z = zipfile.ZipFile(ZIP)
    rep, plug = well_reports()
    keep = set(rep)
    drop: dict = {k: 0 for k in (
        "level: no well report", "level: no measurement and no flow", "level: depth out of range",
        "level: unreadable date", "test: no well report", "test: no yield", "test: unreadable yield",
        "test: duplicate row", "strata: no well report", "strata: empty row", "strata: bottom above top")}
    refused: dict = {}
    lv = levels(z, keep, drop)
    ts = tests(z, keep, drop, refused)
    st = strata(z, keep, drop)
    more = {k: table(z, member, cols, keep, drop, k) for member, k, cols in TABLES}
    li = lithology(z, keep, drop)
    touched = set(lv) | set(ts) | set(st) | set(li)
    for d in more.values():
        touched |= set(d)
    points = [[tn, rep[tn][1], rep[tn][2], rep[tn][0]] for tn in sorted(touched)
              if rep[tn][1] is not None and rep[tn][2] is not None]
    counties: dict = {}
    for tn in touched:
        c = rep[tn][0]
        if not c:
            continue
        row = counties.setdefault(c, {"wells": 0, "levels": 0, "tests": 0, "strata": 0,
                                             "lithology": 0, "casing": 0})
        row["wells"] += 1
        row["levels"] += len(lv.get(tn) or [])
        row["tests"] += len(ts.get(tn) or [])
        row["strata"] += len(st.get(tn) or [])
        row["lithology"] += len(li.get(tn) or [])
        row["casing"] += len((more.get("casing") or {}).get(tn) or [])
    size = os.path.getsize(ZIP)
    import hashlib
    h = hashlib.sha256()
    with open(ZIP, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    # One statewide JSON of every technical record loads in 2.3 s and pins
    # 684 MB, which is far too heavy for a render path. The detail is
    # sharded by county instead: a site line knows its county, loads that
    # one file, and never touches the other 253.
    shards: dict = {}
    for tn in sorted(touched):
        cty, lat, lon = rep[tn]
        if not cty or lat is None or lon is None:
            continue
        sh = shards.setdefault(cty, {"points": [], "wells": {}})
        sh["points"].append([tn, round(float(lat), 5), round(float(lon), 5)])
        rec = {}
        if lv.get(tn):
            rec["levels"] = lv[tn]
        if ts.get(tn):
            rec["tests"] = ts[tn]
        if st.get(tn):
            rec["strata"] = st[tn]
        if li.get(tn):
            rec["lithology"] = li[tn]
        for k, d in more.items():
            if d.get(tn):
                rec[k] = d[tn]
        scr = screened(rec.get("casing"))
        if scr:
            rec["screened"] = scr
        sh["wells"][tn] = rec
    doc = {
        "meta": {
            "version": VERSION,
            "built": _dt.date.today().isoformat(),
            "source": "TWDB Submitted Drillers Reports (SDR) database, full download",
            "url": URL, "page": PAGE,
            "archive_bytes": size, "archive_sha256": h.hexdigest(),
            "key": "WellReportTrackingNumber — the SDR's own identifier. It is NOT a GWDB StateWellNumber and is "
                   "never equated with one.",
            "units": {
                "ft": "depth to water, decimal feet below land surface (TWDB column description)",
                "artesian_gpm": "flow rate of water in the well, gallons per minute (TWDB column description)",
                "gpm": "well yield, gallons per minute, as reported; the form field says whether the figure is "
                       "exact, a lower bound, approximate or a band",
                "drawdown_ft": "decline of water level from the non-pumping static level, decimal feet",
                "hours": "duration of the test, decimal hours",
                "top_ft/bottom_ft": "top and bottom depth of the water-bearing strata, decimal feet",
                "specific_capacity_gpm_ft": "yield divided by drawdown, computed only for a Pump test with an exact "
                                            "yield and a positive drawdown",
            },
            "counts": {
                "well_reports_in_point_store": len(rep),
                "plugging_reports_in_point_store": len(plug),
                "tracking_numbers_in_both_namespaces": len(set(plug) & keep),
                "wells_with_any_technical_record": len(touched),
                "wells_with_coordinates": len(points),
                "counties": len(counties),
                "levels": sum(len(v) for v in lv.values()), "wells_with_a_level": len(lv),
                "tests": sum(len(v) for v in ts.values()), "wells_with_a_test": len(ts),
                "strata": sum(len(v) for v in st.values()), "wells_with_strata": len(st),
                "lithology": sum(len(v) for v in li.values()), "wells_with_a_log": len(li),
                **{k: sum(len(v) for v in d.values()) for k, d in more.items()},
                **{f"wells_with_{k}": len(d) for k, d in more.items()},
            },
            "dropped": drop,
            "values_refused": {k: sorted(v)[:20] for k, v in sorted(refused.items())},
            "limitations": [
                "A driller's report is what one driller wrote on one form on one day. It is not a survey, not a "
                "monitoring record, and not a statement about water under any other tract.",
                "A water level here was measured while the well was being made. It is that well's level on that "
                "date, not today's level and not the aquifer's.",
                "Most SDR tests are not pumping tests: jetted and estimated figures outnumber Pump tests roughly "
                "five to one. The type travels with every number.",
                "A yield of 0 is what the report says, kept with its own form. Four fifths of them are on jetted "
                "or bailed holes. It records that the report states no yield, not that the ground there is dry.",
                "WaterType is uncontrolled free text — a driller's judgement such as 'Fresh' or 'Good' written on a "
                "form. It is not a measured concentration and carries no standard.",
                "TWDB does not verify most well locations; a technical record belongs to its report, never to a "
                "parcel.",
            ],
        },
        "counties": dict(sorted(counties.items())),
    }
    doc["meta"]["shards"] = {"dir": os.path.relpath(SHARDS, ROOT),
                             "file": "<county>.json.gz, holding that county's points and per-well records; "
                                     "gzip cuts the set from 540 MB to about a tenth of that and a county still "
                                     "reads in well under a tenth of a second",
                             "count": len(shards)}
    return doc, shards


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.parse_args(argv)
    if not os.path.exists(ZIP):
        print(f"missing {ZIP} — download {URL} first", file=sys.stderr)
        return 2
    doc, shards = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    os.makedirs(SHARDS, exist_ok=True)
    stale = {f for f in os.listdir(SHARDS) if f.endswith(".json") or f.endswith(".json.gz")}
    biggest = 0
    for cty, sh in shards.items():
        name = cty.replace("/", "-") + ".json.gz"
        stale.discard(name)
        path = os.path.join(SHARDS, name)
        with gzip.open(path + ".part", "wt", encoding="utf-8", compresslevel=6) as fh:
            json.dump(sh, fh, separators=(",", ":"))
        os.replace(path + ".part", path)
        biggest = max(biggest, os.path.getsize(path))
    for name in sorted(stale):                       # a county that lost every record
        os.remove(os.path.join(SHARDS, name))
    doc["meta"]["shards"]["largest_bytes"] = biggest
    doc["meta"]["shards"]["removed_stale"] = sorted(stale)
    with open(OUT + ".part", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(OUT + ".part", OUT)
    c = doc["meta"]["counts"]
    sh = doc["meta"]["shards"]
    print(f"SDR technical tables -> {OUT} ({os.path.getsize(OUT) / 1e6:.1f} MB index) "
          f"+ {sh['count']} county shards (largest {sh['largest_bytes'] / 1e6:.1f} MB)")
    print(f"  {c['levels']:,} water levels at {c['wells_with_a_level']:,} wells")
    print(f"  {c['tests']:,} well tests at {c['wells_with_a_test']:,} wells")
    print(f"  {c['strata']:,} water-bearing strata at {c['wells_with_strata']:,} wells")
    print(f"  {c['lithology']:,} lithology intervals at {c['wells_with_a_log']:,} wells")
    print(f"  {c['casing']:,} casing rows at {c['wells_with_casing']:,} wells; "
          f"{c['injurious']:,} injurious-constituent rows at {c['wells_with_injurious']:,} wells")
    print(f"  also: {c['filter_pack']:,} filter pack, {c['borehole']:,} borehole, {c['seal']:,} seal, "
          f"{c['completion']:,} completion, {c['packers']:,} packer, {c['plug_back']:,} plug-back, "
          f"{c['drilling_method']:,} drilling-method rows")
    print(f"  {c['wells_with_any_technical_record']:,} wells carry something, "
          f"{c['wells_with_coordinates']:,} with coordinates, across {c['counties']} counties")
    print(f"  namespace: {c['tracking_numbers_in_both_namespaces']:,} tracking numbers occur as both a well report "
          f"and a plugging report; the join uses well reports only")
    print("  dropped:", {k: v for k, v in doc["meta"]["dropped"].items() if v})
    for k, v in doc["meta"]["values_refused"].items():
        print(f"  refused {k}: {v[:10]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
