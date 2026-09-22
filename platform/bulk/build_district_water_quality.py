#!/usr/bin/env python3
"""A district's own groundwater-quality monitoring network, sampled by the
District and published as a public layer → data/water/district_water_quality.json

    python3 platform/bulk/build_district_water_quality.py [--only pgcd|euwcd]

Panhandle GCD's Public Map feature service (the same public service its
observation-well network was read from) carries a "District Water Quality
Monitoring Network" layer: 305 wells the District samples on a two-year
cycle, with nitrate, fluoride, chloride, iron, sulfate and total dissolved
solids for the 2021–2022, 2023–2024 and 2025–2026 rounds, the District's own
groundwater-quality index (GWQI) word for the latest round, the monitoring
code (WQ1 / WQ2) and the last field-visit date. Well numbers are TWDB state
well numbers with the leading zero dropped (zero-padded here to seven).

The layer states no unit. The six constituents are the ones TWDB's GWDB and
the District's own reports give in milligrams per litre, and the values sit
in that range (TDS in the hundreds to low thousands; nitrate as a few mg/L);
the store records the unit as IMPLIED, not stated. A printed 0 (iron, most
often) may be a non-detect or a zero and is kept as printed with that note; a
blank cell is no sample in that round, never a zero. A round is a two-year
window: the sample's own date is not on the layer beyond the last visit.

Evergreen UWCD (Atascosa, Frio, Karnes and Wilson counties) samples wells
each year for chemical constituents of concern and prints the laboratory
results in its annual report under the District's own well ids
(EUWCD-#####): the 2022 table (twelve samples, twelve constituents, the
aquifer), the 2023 appendix (twelve samples, nineteen constituents and pH,
the county) and the 2024 table (ten samples with the well's own position;
its cells break over two lines in the layout text and are joined by
position). Each row is one laboratory sample on the date the table prints
(the 2024 table prints none). A value printed '<X' is below the
laboratory's reporting limit X and is kept as that limit, never as a
number; a printed 0 is kept as printed. The 2025 report describes a
26-well study and prints it only as figures — refused with that reason.

WHAT IT IS NOT. One sample per well per round (or per printed date), at the
District's wells — not the water under any parcel, not a drinking-water
finding (no standard is applied here; the GWQI is the District's own word),
and never a supply.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from statistics import median

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "district_water_quality.json")
UA = "acre-ai water research (urllib; district water-quality networks)"
PGCD = "https://services6.arcgis.com/ChPzgnxamp2bOR3G/arcgis/rest/services/Panhandle_GCD_Public_Map_08_12_2026_v2_WFL1/FeatureServer"
CONSTITUENTS = {"Nitrate": "nitrate", "Fluoride": "fluoride", "Chloride": "chloride", "Iron": "iron", "Sulfate": "sulfate", "TDS": "tds"}
ROUNDS = {"F2021_2022": "2021-2022", "F2023_2024": "2023-2024", "F2025_2026": "2025-2026"}
SOURCES = {"pgcd": {"district": "Panhandle Groundwater Conservation District", "layer": f"{PGCD}/65",
                    "published_as": "Panhandle GCD Public Map (public feature service, layer 'District Water Quality Monitoring Network')"},
           "euwcd": {"district": "Evergreen Underground Water Conservation District",
                     "published_as": "the water-quality sample tables in Evergreen UWCD's 2022, 2023 and 2024 annual reports (the 2025 study printed as figures, refused)"}}


def _get(url: str, params: dict | None = None, tries: int = 5) -> dict:
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def _num(v):
    if v in (None, "", " "):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def pgcd(spec: dict) -> tuple[list[dict], dict]:
    layer = spec["layer"]
    info = _get(layer, {"f": "json"})
    expected = _get(f"{layer}/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    page = min(int(info.get("maxRecordCount") or 1000), 2000)
    off, feats = 0, []
    while True:
        d = _get(f"{layer}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": 4326, "resultOffset": off, "resultRecordCount": page, "f": "json"})
        if "error" in d:
            raise SystemExit(f"{layer}: {d['error']}")
        got = d.get("features") or []
        feats.extend(got)
        if len(got) < page and not d.get("exceededTransferLimit"):
            break
        off += len(got)
        time.sleep(0.4)
    if len(feats) != expected:
        raise SystemExit(f"{layer}: service counts {expected}, {len(feats)} rows read — refused")
    rows, zeros, samples = [], Counter(), Counter()
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        n = a.get("Well_Number")
        swn = str(int(n)).zfill(7) if n else None
        rounds = {}
        for src, label in ROUNDS.items():
            vals = {}
            for c, key in CONSTITUENTS.items():
                v = _num(a.get(f"{src}_{c}"))
                if v is None:
                    continue
                vals[f"{key}_mg_l"] = v
                if v == 0:
                    zeros[key] += 1
            if vals:
                rounds[label] = vals
                samples[label] += 1
        visit = a.get("Last_Field_Visit_Date")
        rows.append({"district": spec["district"], "state_well_number": swn,
                     "lat": round(g["y"], 6) if g.get("y") is not None else _num(a.get("Well_Latitude")),
                     "lon": round(g["x"], 6) if g.get("x") is not None else _num(a.get("Well_Longitude")),
                     "monitoring_code": a.get("Well_Monitoring_Code_Code"), "aquifer": (a.get("Well_Aquifer") or "").replace(" Formation", "").replace(" Group", "") or None,
                     "aquifer_as_printed": a.get("Well_Aquifer"), "county": a.get("Well_County"), "rounds": rounds,
                     "gwqi_2025_2026": a.get("F2025_2026_GWQI"),
                     "last_field_visit": _dt.datetime.fromtimestamp(visit / 1000, _dt.timezone.utc).date().isoformat() if visit else None})
    edit = (info.get("editingInfo") or {}).get("dataLastEditDate")
    meta = {"district": spec["district"], "layer": layer, "published_as": spec["published_as"], "service_count": expected, "wells": len(rows),
            "rounds": list(ROUNDS.values()), "constituents": list(CONSTITUENTS.values()), "wells_sampled_by_round": dict(samples),
            "printed_zeros_by_constituent": dict(zeros.most_common()),
            "unit": "IMPLIED mg/L — the layer states no unit; these six constituents are the ones TWDB's GWDB and the District's reports give in milligrams per litre and the values sit in that range",
            "gwqi": "the District's own groundwater-quality index word for the 2025–2026 round (Excellent / Good / Poor / Very Poor / Unsuitable, or Undetermined where not yet sampled); its scale is the District's and no drinking-water standard is applied here",
            "well_numbers": "TWDB state well numbers served with the leading zero dropped, zero-padded to seven here",
            "data_last_edited": _dt.datetime.fromtimestamp(edit / 1000, _dt.timezone.utc).date().isoformat() if edit else None,
            "dropped_fields": ["OBJECTID"], "retrieved": _dt.date.today().isoformat()}
    return rows, meta


# ---------------------------------------------------------------- Evergreen UWCD: the water-quality sample tables in its annual reports (2022, 2023, 2024; the 2025 study printed as figures)
EUWCD = "Evergreen Underground Water Conservation District"
EUWCD_RAW = os.path.join(ROOT, "data", "water", "raw", "euwcd")
REGISTRY = os.path.join(ROOT, "data", "water", "production_report_docs.json")
LEVELS_STORE = os.path.join(ROOT, "data", "water", "district_water_levels.json")
EUWCD_COUNTIES = ("Atascosa", "Frio", "Karnes", "Wilson")
_EU_GROUP = re.compile(r"^\s*(Carrizo|Gulf Coast|Queen City|Jackson|Yegua|Yegua/Jackson|Sparta|Wilcox|Catahoula|Jasper)\s*$")
_EU_QROW = re.compile(r"^\s*(EUWCD-\d+)\s+(\d{1,2}/\d{1,2}/\d{2,4})\s+(.*?)\s*$")
_EU_QID = re.compile(r"^\s*(EUWCD-\d+)\s")
_EU_QVAL = re.compile(r"^<?[\d,]*\.?\d+$")
_EU_CELL = re.compile(r"\S+(?: \S+)*")
EUWCD_2022_TITLE = re.compile(r"Water Quality Test Results\s+(\d{4})")
EUWCD_2022_HEADER = re.compile(r"Conductivity\s+TDS\s+Chloride\s+Sulfate\s+Nitrate\s+Fluoride\s+Hardness\s+Aluminum\s+Arsenic\s+Calcium\s+Iron\s+Sodium")
EUWCD_2022_COLUMNS = ("conductivity", "tds", "chloride", "sulfate", "nitrate", "fluoride", "hardness", "aluminum", "arsenic", "calcium", "iron", "sodium")
EUWCD_2023_HEADER = re.compile(r"District ID\s+Date\s+Aquifer\s+County\s+Alkalinity\s+Aluminum\s+Arsenic\s+Calcium\s+Hardness\s+Chloride\s+Conductivity\s+Copper\s+Fluoride\s+Iron\s+Lead\s+Manganese\s+Nitrate\s+Nitrite\s+pH\s*\)?\s+Sodium\s+Sulfate\s+Solids\s+Zinc")
EUWCD_2023_COLUMNS = ("alkalinity", "aluminum", "arsenic", "calcium", "calcium_hardness", "chloride", "conductivity", "copper", "fluoride", "iron", "lead", "manganese", "nitrate", "nitrite", "ph", "sodium", "sulfate", "tds", "zinc")
EUWCD_2024_TITLE = re.compile(r"Table\s*4\.a\.1\.?\s*Water quality results")
EUWCD_2024_HEADER = re.compile(r"Well ID.*County.*Latt.*Long.*pH.*Chlorid.*Conductivit.*Nitrat.*Nitrite.*Sulfat.*TDS.*Flouride.*Alkalinit.*Arsenic.*Copper.*Hardnes.*Calciu.*Lead.*Aluminu.*Iron.*Sodiu.*Manganes.*Zinc")
EUWCD_2024_COLUMNS = ("ph", "chloride", "conductivity", "nitrate", "nitrite", "sulfate", "tds", "fluoride", "alkalinity", "arsenic", "copper", "calcium_hardness", "calcium", "lead", "aluminum", "iron", "sodium", "manganese", "zinc")
EUWCD_UNIT_KEYS = {"ph": "su", "conductivity": "umhos_cm"}   # every other constituent is printed in mg/L
_EU_END = re.compile(r"^\s*(Discussion of water quality|Appendix [D-Z]|OTHER FIELD ACTIVITIES|[4-9]\.\s)")


def _get_bytes(url: str, tries: int = 4) -> bytes:
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def _registry_documents(district_prefix: str, raw_dir: str, label_re: str = r"Annual Report") -> list[tuple[dict, str]]:
    """A district's annual reports as the production-report fetcher registered them (url, sha256, pages, the cached text
    extract), oldest first; a report whose text extract is absent is fetched from the same url into raw_dir, hashed and
    extracted with pdftotext -layout — the same reader the levels builder uses."""
    import hashlib  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    with open(REGISTRY, encoding="utf-8") as fh:
        reg = json.load(fh)
    docs = [d for d in reg.get("documents", []) if str(d.get("district", "")).startswith(district_prefix) and re.search(label_re, d.get("label") or "")]
    out = []
    for d in sorted(docs, key=lambda x: (x.get("label") or "", x.get("url") or "")):
        path = os.path.join(ROOT, d["text_path"]) if d.get("text_path") else None
        rec = {"label": d.get("label"), "url": d["url"], "sha256": d.get("sha256"), "pages": int(d["pages"]) if str(d.get("pages") or "").isdigit() else d.get("pages"),
               "bytes": d.get("bytes"), "doc_id": d.get("doc_id"), "registered": d.get("retrieved"), "text_from": "the production-report fetcher's cached extract (pdftotext -layout)"}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                out.append((rec, fh.read()))
            continue
        os.makedirs(raw_dir, exist_ok=True)
        pdf = os.path.join(raw_dir, f"{d.get('doc_id') or hashlib.sha256(d['url'].encode()).hexdigest()[:10]}.pdf")
        if not (os.path.exists(pdf) and os.path.getsize(pdf) > 0):
            blob = _get_bytes(d["url"])
            with open(pdf + ".part", "wb") as fh:
                fh.write(blob)
            os.replace(pdf + ".part", pdf)
        with open(pdf, "rb") as fh:
            sha = hashlib.sha256(fh.read()).hexdigest()
        txt = pdf[:-4] + ".txt"
        if not os.path.exists(txt):
            subprocess.run(["pdftotext", "-layout", pdf, txt], check=True, timeout=600)
        with open(txt, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        rec.update({"text_from": "fetched now (the registry's extract was absent) and extracted with pdftotext -layout", "sha256_now": sha, "same_document_as_registered": sha == d.get("sha256")})
        out.append((rec, text))
    return out


def _mdy(s: str) -> str:
    mo, dd, yy = (int(x) for x in s.split("/"))
    if yy < 100:
        yy += 2000
    return _dt.date(yy, mo, dd).isoformat()


def _qcounts() -> dict:
    return {"title_found": False, "header_found": False, "rows": 0, "samples": 0, "values_read": 0, "values_below_limit": 0, "printed_zeros_by_constituent": {},
            "rows_with_the_wrong_cell_count": 0, "refused_ids": [], "ids_printed_twice": 0}


def _qcell(name: str, tok: str, values: dict, counts: dict) -> None:
    """One printed cell: a number, kept under '<constituent>_<unit>', or '<X' — below the laboratory's reporting limit X —
    kept under '<constituent>_below_<unit>' with the limit, never as a number. A printed 0 is kept as printed and counted."""
    unit = EUWCD_UNIT_KEYS.get(name, "mg_l")
    t = tok.replace(",", "")
    if t.startswith("<"):
        values[f"{name}_below_{unit}"] = float(t[1:])
        counts["values_below_limit"] += 1
        return
    v = float(t)
    values[f"{name}_{unit}"] = v
    counts["values_read"] += 1
    if v == 0:
        counts["printed_zeros_by_constituent"][name] = counts["printed_zeros_by_constituent"].get(name, 0) + 1


def _qrow(columns: tuple, toks: list[str], counts: dict) -> dict | None:
    if len(toks) != len(columns) or not all(_EU_QVAL.match(t) for t in toks):
        return None
    values: dict = {}
    for name, tok in zip(columns, toks):
        _qcell(name, tok, values, counts)
    return values


def euwcd_parse_2022(text: str) -> tuple[list[dict], dict]:
    """The 'Water Quality Test Results 2022' table: 'Well / Date Taken / Aquifer / Conductivity (µmhos/cm) / TDS / Chloride /
    Sulfate / Nitrate / Fluoride / Hardness / Aluminum / Arsenic / Calcium / Iron / Sodium (mg/L)', one row a sample under
    the District's own id. The aquifer is the words between the date and the first value. No county, no position. The
    table ends at the report's discussion line. An id printed on two rows is counted and its second row kept apart."""
    lines = text.split("\n")
    counts = _qcounts()
    t, year = None, 0
    for i, ln in enumerate(lines):
        tm = EUWCD_2022_TITLE.search(ln)
        if tm:
            t, year = i, int(tm.group(1))
            break
    if t is None:
        return [], counts
    counts["title_found"] = True
    h = next((i for i in range(t, min(t + 6, len(lines))) if EUWCD_2022_HEADER.search(lines[i])), None)
    if h is None:
        return [], counts
    counts["header_found"] = True
    out, seen = [], Counter()
    for ln in lines[h + 1:]:
        if _EU_END.match(ln) or "\f" in ln:
            break
        m = _EU_QROW.match(ln)
        if not m:
            continue
        counts["rows"] += 1
        toks = m.group(3).split()
        k = next((i for i, x in enumerate(toks) if _EU_QVAL.match(x)), len(toks))
        values = _qrow(EUWCD_2022_COLUMNS, toks[k:], counts)
        if values is None:
            counts["rows_with_the_wrong_cell_count"] += 1
            counts["refused_ids"].append(m.group(1))
            continue
        pid = m.group(1)
        seen[pid] += 1
        if seen[pid] > 1:
            counts["ids_printed_twice"] += 1
        out.append({"district_id": pid, "ordinal": seen[pid], "date": _mdy(m.group(2)), "year": year, "aquifer": " ".join(toks[:k]) or None, "county": None, "lat": None, "lon": None,
                    "values": values, "table": f"the 'Water Quality Test Results {year}' table in the District's {year} annual report"})
        counts["samples"] += 1
    return out, counts


def euwcd_parse_2023(text: str) -> tuple[list[dict], dict]:
    """Appendix C of the 2023 report: 'District ID / Date / Aquifer / County / Alkalinity … Zinc' (nineteen columns: alkalinity,
    aluminum, arsenic, calcium, calcium hardness, chloride, conductivity (umhos/cm), copper, fluoride, iron, lead, manganese,
    nitrate, nitrite, pH (S.U.), sodium, sulfate, total dissolved solids, zinc), one row a sample. The aquifer is the words
    between the date and the county. No position. The table ends at the next appendix."""
    lines = text.split("\n")
    counts = _qcounts()
    counts["title_found"] = "Appendix C: Management Objective 4.1 Water Quality Monitoring" in text
    h = next((i for i, ln in enumerate(lines) if EUWCD_2023_HEADER.search(ln)), None)
    if h is None:
        return [], counts
    counts["header_found"] = True
    out, seen = [], Counter()
    for ln in lines[h + 1:]:
        if _EU_END.match(ln) or "\f" in ln:
            break
        m = _EU_QROW.match(ln)
        if not m:
            continue
        counts["rows"] += 1
        toks = m.group(3).split()
        k = next((i for i, x in enumerate(toks) if x in EUWCD_COUNTIES), None)
        values = _qrow(EUWCD_2023_COLUMNS, toks[k + 1:], counts) if k is not None else None
        if k is None or values is None:
            counts["rows_with_the_wrong_cell_count"] += 1
            counts["refused_ids"].append(m.group(1))
            continue
        pid = m.group(1)
        seen[pid] += 1
        if seen[pid] > 1:
            counts["ids_printed_twice"] += 1
        date = _mdy(m.group(2))
        out.append({"district_id": pid, "ordinal": seen[pid], "date": date, "year": int(date[:4]), "aquifer": " ".join(toks[:k]) or None, "county": toks[k], "lat": None, "lon": None,
                    "values": values, "table": "Appendix C (Management Objective 4.1 Water Quality Monitoring) of the District's 2023 annual report"})
        counts["samples"] += 1
    return out, counts


def euwcd_parse_2024(text: str) -> tuple[list[dict], dict]:
    """Table 4.a.1 of the 2024 report: 'Well ID / County / Latt / Long / pH / Chloride / Conductivity / Nitrate / Nitrite /
    Sulfate / TDS / Flouride / Alkalinity / Arsenic / Copper / Calcium Hardness / Calcium / Lead / Aluminum / Iron / Sodium /
    Manganese / Zinc', the rows grouped under an aquifer heading. The layout text breaks a cell over two lines — the
    latitude's last digit, the longitude's sign, a reporting limit's last digit sit on the row's line and the rest on
    the line above — so a fragment on the line above a row is joined to the one cell of the row it stands on; a fragment
    standing on none or two is counted and the row refused. A row with other than 23 cells is refused. No date is
    printed: the sample is the year's. The table ends at the report's next numbered objective."""
    lines = text.split("\n")
    counts = _qcounts()
    counts.update({"fragment_cells_joined": 0, "fragments_unjoined": 0, "aquifer_headings": [], "rows_with_an_implausible_position": 0})
    t = next((i for i, ln in enumerate(lines) if EUWCD_2024_TITLE.search(ln)), None)
    if t is None:
        return [], counts
    counts["title_found"] = True
    i = t + 1
    cells = []
    while i < len(lines) and not _EU_QID.match(lines[i]) and not _EU_GROUP.match(lines[i]):
        cells.extend((m.start(), m.group()) for m in _EU_CELL.finditer(lines[i]))
        i += 1
    header = " ".join(c for _, c in sorted(cells))
    if not EUWCD_2024_HEADER.search(header):
        return [], counts
    counts["header_found"] = True
    out, seen = [], Counter()
    aquifer, prev = None, None
    for ln in lines[i:]:
        if _EU_END.match(ln) or "\f" in ln:
            break
        if not ln.strip():
            prev = None
            continue
        g = _EU_GROUP.match(ln)
        if g:
            aquifer = g.group(1)
            counts["aquifer_headings"].append(aquifer)
            prev = None
            continue
        if not _EU_QID.match(ln):
            prev = ln
            continue
        main = [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", ln)]
        bad = 0
        if prev is not None:
            for fm in re.finditer(r"\S+", prev):
                hits = [k for k, (s, e, _) in enumerate(main) if fm.start() <= e and fm.end() >= s]
                if len(hits) == 1:
                    s, e, tx = main[hits[0]]
                    main[hits[0]] = (s, e, fm.group() + tx)
                    counts["fragment_cells_joined"] += 1
                else:
                    counts["fragments_unjoined"] += 1
                    bad += 1
        prev = None
        toks = [tx for _, _, tx in main]
        counts["rows"] += 1
        pid = toks[0]
        values = _qrow(EUWCD_2024_COLUMNS, toks[4:], counts) if len(toks) == 4 + len(EUWCD_2024_COLUMNS) and not bad else None
        if values is None:
            counts["rows_with_the_wrong_cell_count"] += 1
            counts["refused_ids"].append(pid)
            continue
        lat = lon = 0.0
        try:
            lat, lon = float(toks[2]), float(toks[3])
            plausible = 25.0 <= lat <= 37.0 and -107.0 <= lon <= -93.0
        except ValueError:
            plausible = False
        if not plausible:
            counts["rows_with_an_implausible_position"] += 1
            counts["refused_ids"].append(pid)
            continue
        seen[pid] += 1
        if seen[pid] > 1:
            counts["ids_printed_twice"] += 1
        out.append({"district_id": pid, "ordinal": seen[pid], "date": None, "year": 2024, "aquifer": aquifer, "county": toks[1], "lat": lat, "lon": lon,
                    "values": values, "table": "Table 4.a.1 (Water quality results) of the District's 2024 annual report"})
        counts["samples"] += 1
    return out, counts


def _county_of(lon, lat):
    try:
        import county_shapes  # noqa: PLC0415  (platform/bulk)
        return county_shapes.county_of(lon, lat)
    except Exception:  # noqa: BLE001
        return None


def euwcd(spec: dict) -> tuple[list[dict], dict]:
    """Evergreen UWCD (Atascosa, Frio, Karnes and Wilson counties) samples wells each year for chemical constituents of
    concern and prints the laboratory results in its annual report under the District's own well ids (EUWCD-#####): the
    2022 table (twelve samples, twelve constituents, the aquifer), the 2023 appendix (twelve samples, nineteen constituents
    and pH, the county) and the 2024 table (ten samples, nineteen constituents and pH, the county and the well's own
    position). The 2025 report describes a 26-well study and prints it only as figures — refused with that reason. A
    value below the laboratory's reporting limit is kept as the limit it was below, never as a number."""
    docs = _registry_documents("Evergreen", EUWCD_RAW)
    parsers = {"2022 Annual Report": euwcd_parse_2022, "2023 Annual Report": euwcd_parse_2023, "2024 Annual Report": euwcd_parse_2024}
    samples, documents = [], []
    for rec, text in docs:
        label = rec.get("label") or ""
        if label in parsers:
            got, counts = parsers[label](text)
            documents.append({**rec, "parse": counts, "samples": len(got)})
            samples.extend(got)
        elif label.startswith("2025"):
            documents.append({**rec, "refused": "the 2025 report describes a water-quality study — 'Twenty Six (26) wells were sampled throughout the summer' by its own account — and prints the results only as a map and two graphs (Figures 4.a.1 to 4.a.3), no table; not read",
                              "study_statement_found": "Twenty Six (26) wells were sampled" in text})
        else:
            documents.append({**rec, "refused": "no water-quality table looked for in this report"})
    wells: dict[str, dict] = {}
    for s in sorted(samples, key=lambda x: (x["year"], x["date"] or "", x["district_id"], x["ordinal"])):
        pid = s["district_id"]
        key = f"euwcd-{pid}" + ("" if s["ordinal"] == 1 else "-" + "bcdefgh"[s["ordinal"] - 2])
        rk = s["date"] or str(s["year"])
        w = wells.get(key)
        if w is None:
            w = wells[key] = {"district": EUWCD, "state_well_number": None, "district_id": pid, "key": key, "label": f"the District's own well id {pid} (as the table prints it)",
                              "lat": None, "lon": None, "coordinates_from": None, "aquifer": None, "aquifer_as_printed": None, "county": None, "county_from": None,
                              "rounds": {}, "sample_dates": {}, "rounds_from": {}}
            if s["ordinal"] > 1:
                w["id_printed_twice"] = f"the {s['year']} table prints {pid} on two rows of the same date with different values; this second row is keyed apart and which well it is the table does not say"
            if len(pid.split("-")[1]) != 5:
                w["id_as_printed"] = f"{pid} has {len(pid.split('-')[1])} digits where the District's ids have five; kept as printed"
        if s["lat"] is not None and w["lat"] is None:
            w["lat"], w["lon"], w["coordinates_from"] = s["lat"], s["lon"], "the 2024 table's own Latt and Long columns"
        if s["county"] and not w["county"]:
            w["county"], w["county_from"] = s["county"], "the table's County column"
        if s["aquifer"] and not w["aquifer"]:
            w["aquifer"] = w["aquifer_as_printed"] = s["aquifer"]
        w["rounds"][rk] = s["values"]
        w["sample_dates"][rk] = s["date"]
        w["rounds_from"][rk] = s["table"]
    for w in wells.values():
        if not w["county"]:
            w["county_from"] = "not printed (the 2022 table names no county and no position)"
        if not w["aquifer"]:
            w["aquifer_from"] = "not printed"
    rows = sorted(wells.values(), key=lambda w: w["key"])
    poly = {"agree": 0, "disagree": []}
    for w in rows:
        if w["lat"] is not None:
            c = _county_of(w["lon"], w["lat"])
            if c and w["county"] and c.lower() == w["county"].lower():
                poly["agree"] += 1
            else:
                poly["disagree"].append({"district_id": w["district_id"], "printed": w["county"], "polygons": c})
    levels_keys: set[str] = set()
    if os.path.exists(LEVELS_STORE):
        with open(LEVELS_STORE, encoding="utf-8") as fh:
            levels_keys = {x.get("key") for x in (json.load(fh).get("wells") or []) if str(x.get("key", "")).startswith("euwcd-")}
    zeros: Counter = Counter()
    below = 0
    constituents: dict[str, list[str]] = {}
    for d in documents:
        p = d.get("parse") or {}
        zeros.update(p.get("printed_zeros_by_constituent") or {})
        below += p.get("values_below_limit") or 0
    for w in rows:
        for rk, vals in w["rounds"].items():
            names = sorted({k.split("_below_")[0].rsplit("_mg_l", 1)[0].rsplit("_su", 1)[0].rsplit("_umhos_cm", 1)[0] for k in vals})
            constituents.setdefault(rk[:4], names)
    by_year = Counter(rk[:4] for w in rows for rk in w["rounds"])
    meta = {"district": EUWCD, "published_as": "the water-quality sample tables in the District's annual reports (its Annual Reports page), read from the production-report fetcher's cached extracts",
            "documents": documents, "wells": len(rows), "samples": sum(len(w["rounds"]) for w in rows), "samples_by_year": dict(sorted(by_year.items())),
            "years": [min(by_year), max(by_year)] if by_year else None, "constituents_by_year": constituents,
            "wells_with_a_position": sum(1 for w in rows if w["lat"] is not None), "county_polygons": poly,
            "wells_by_county": dict(Counter(w["county"] or "(not printed)" for w in rows).most_common()), "counties": sorted({w["county"] for w in rows if w["county"]}),
            "aquifers": dict(Counter(w["aquifer"] or "(not printed)" for w in rows).most_common()),
            "values_below_the_reporting_limit": below, "printed_zeros_by_constituent": dict(zeros.most_common()),
            "ids_printed_twice": [w["district_id"] for w in rows if w.get("id_printed_twice")], "ids_not_five_digits": [w["district_id"] for w in rows if w.get("id_as_printed")],
            "wells_also_in_the_levels_store": sum(1 for w in rows if w["key"] in levels_keys),
            "unit": "as printed — mg/L on every constituent but conductivity (µmhos/cm, 'umhos/Cm') and pH (S.U.); the 2024 table prints no unit on its TDS column, carried as mg/L like the other two tables' TDS; a value printed '<X' is below the laboratory's reporting limit X and is kept as that limit under '…_below_…', never as a number; a printed 0 (the 2023 table prints two decimals) may be a non-detect and is kept as printed",
            "rounds": "one laboratory sample per row on the date the table prints (the 2024 table prints no date: its samples are keyed by the year); a well sampled in two years holds two rounds",
            "public_evidence": "the District's own website links each year's annual report from its Annual Reports page; read without login",
            "dropped_fields": ["nothing on the three tables is dropped — they print no owner or well name; the 2022 report's 'Downhole Camera Log' (an Owner column) and the hydrograph titles beside the table are not read"],
            "retrieved": _dt.date.today().isoformat()}
    return rows, meta


READERS = {"pgcd": pgcd, "euwcd": euwcd}


def _sample_rollup(d: str, scope: str, key: str, ws: list[dict]) -> dict:
    """A roll-up over a district whose rows are dated laboratory samples (Evergreen): every sample in the group, the
    years spanned, the median TDS and nitrate where they were measured (a value below the reporting limit is counted,
    not averaged) and the counts above 1,000 mg/L TDS and 10 mg/L nitrate — descriptive counts, no standard applied."""
    samples = [(rk, vals) for w in ws for rk, vals in w["rounds"].items()]
    tds = [v["tds_mg_l"] for _, v in samples if v.get("tds_mg_l") is not None]
    no3 = [v["nitrate_mg_l"] for _, v in samples if v.get("nitrate_mg_l") is not None]
    years = sorted({int(rk[:4]) for rk, _ in samples})
    return {"district": d, "scope": scope, "name": key, "wells": len(ws), "samples": len(samples), "years": [years[0], years[-1]] if years else None,
            "median_tds_mg_l": round(median(tds), 0) if tds else None, "samples_with_tds": len(tds), "samples_tds_over_1000": sum(1 for v in tds if v > 1000),
            "median_nitrate_mg_l": round(median(no3), 2) if no3 else None, "samples_with_nitrate_measured": len(no3), "samples_nitrate_over_10": sum(1 for v in no3 if v > 10),
            "samples_nitrate_below_the_limit": sum(1 for _, v in samples if v.get("nitrate_below_mg_l") is not None)}


def rollups(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        for scope, key in (("county", r.get("county")), ("aquifer", r.get("aquifer"))):
            if key:
                groups.setdefault((r["district"], scope, key), []).append(r)
    out = []
    for (d, scope, key), ws in groups.items():
        if any("sample_dates" in w for w in ws):
            out.append(_sample_rollup(d, scope, key, ws))
            continue
        latest = [w["rounds"]["2025-2026"] for w in ws if "2025-2026" in w["rounds"]]
        tds = [x["tds_mg_l"] for x in latest if x.get("tds_mg_l") is not None]
        no3 = [x["nitrate_mg_l"] for x in latest if x.get("nitrate_mg_l") is not None]
        out.append({"district": d, "scope": scope, "name": key, "wells": len(ws), "wells_sampled_2025_2026": len(latest),
                    "median_tds_mg_l_2025_2026": round(median(tds), 0) if tds else None, "wells_tds_over_1000_2025_2026": sum(1 for v in tds if v > 1000),
                    "median_nitrate_mg_l_2025_2026": round(median(no3), 2) if no3 else None, "wells_nitrate_over_10_2025_2026": sum(1 for v in no3 if v > 10),
                    "gwqi_2025_2026": dict(Counter(w.get("gwqi_2025_2026") or "(blank)" for w in ws).most_common())})
    out.sort(key=lambda g: (g["district"], g["scope"], g["name"]))
    return out


def build(only: str | None = None) -> dict:
    held_rows, held_sources = [], {}
    if only and os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            prev = json.load(fh)
        held_rows = [r for r in prev.get("wells") or [] if r["district"] != SOURCES[only]["district"]]
        held_sources = {k: v for k, v in (prev.get("meta") or {}).get("sources", {}).items() if k != only}
    rows, sources = list(held_rows), dict(held_sources)
    for key, spec in SOURCES.items():
        if only and key != only:
            continue
        got, m = READERS[key](spec)
        rows.extend(got)
        sources[key] = m
        if "service_count" in m:
            print(f"{spec['district']}: {len(got)} wells (service count {m['service_count']}), sampled by round {m['wells_sampled_by_round']}", flush=True)
        else:
            print(f"{spec['district']}: {len(got)} wells, {m['samples']} samples by year {m['samples_by_year']}; documents {[(d['label'], d.get('samples', 'refused')) for d in m['documents']]}", flush=True)
    rows.sort(key=lambda r: (r["district"], r.get("county") or "", r.get("state_well_number") or r.get("key") or ""))
    roll = rollups(rows)
    return {"meta": {"version": "district-water-quality-1", "built": _dt.date.today().isoformat(), "retrieved": _dt.date.today().isoformat(),
                     "districts": sorted({r["district"] for r in rows}), "wells": len(rows),
                     "samples": sum(len(r["rounds"]) for r in rows), "rollups": len(roll), "sources": sources,
                     "is_not": "one sample per well per two-year round (Panhandle) or per printed date (Evergreen) at the District's own wells — not the water under any parcel, not a drinking-water finding (no standard is applied here; the GWQI is the District's own word) and never a supply; a blank round is no sample, never a zero; a value below the laboratory's reporting limit is kept as that limit, never as a number",
                     "retention": "the Panhandle layer carries no owner, address or permit field and its service OBJECTID is dropped; Evergreen's tables print the District's own well ids and no name (the 2022 report's camera log, which prints owners, is not read); state well numbers are TWDB's public keys and District ids the District's own",
                     "access": "a public feature service read without login (Panhandle), rows checked against the service's own count; annual reports read from the production-report fetcher's cached extracts (Evergreen), each named with its url and sha256; a refresh of one district keeps the others"},
            "wells": rows, "rollups": roll}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(SOURCES))
    a = ap.parse_args(argv)
    doc = build(a.only)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, OUT)
    print(f"wrote {OUT}: {doc['meta']['wells']} wells, {doc['meta']['samples']} well-rounds, {doc['meta']['rollups']} roll-ups")
    return 0


if __name__ == "__main__":
    sys.exit(main())
