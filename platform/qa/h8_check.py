"""The H-8 loss-report row re-read at source at each golden parcel, apart from build_h8_spills.py and h8spills.py.

THE REPORTS. RRC's yearly Form H-8 workbooks as held (data/water/raw/rrc_h8/), each held first to the sha256 its
manifest.json records, read as sheet XML with zipfile and ElementTree (not openpyxl, which the builder uses). Every
sheet is read, and a row counts only where its year is the workbook's (h8s-2015.xlsx opens on a partial copy of 2021's
reports). The header row is checked to name every column this reader takes, and only those cells are dereferenced: the
year, the date of loss, the district, the county, the lease number, gas well id or report identifier and its kind, the
liquid, the gross and recovered barrels, the facility, the cause, the water field and the location text, the last
searched for coordinates and never printed or kept. The operator, the lease and field names, the remedy, the remarks
and the name of a water body reached are never dereferenced. A date cell is a date where its own number format is one
(Excel's built-in date formats, or a format code with a day, month or year in it); text dates are MM/DD/YYYY.

PLACEMENT, the rule build_h8_spills.py's docstring states, coded here: the report's own coordinates in its location
text (a decimal pair, or degrees with decimal minutes, or degrees, minutes and seconds, read after the word GPS where
the text has it, else in the whole text; a number run into another, as "102.102.3014", is not read), inside Texas and
within a mile of the county the report names (data/boundaries/tx_counties.geojson, measured in EPSG:3083); else the
centre of the wells on its lease, the farthest of them from that centre its spread. To 2024 a report's lease is its
oil lease, then its gas well id; from 2025 its identifier, where the identifier's kind names a lease (tried as an oil
lease, then a gas well) or a gas well, and a T-4 pipeline, T-1 transporter, commingling permit or drilling permit number
names none. A lease's wells come from RRC's Production Data Query dump, its well completion table (PDQ_DSV.zip, held),
read here with only the oil-or-gas code, the district's number and name, the lease number and the API number taken from
a line; an H-8 district is matched to the dump's district number by the dump's own DISTRICT_NAME column. The wells'
positions come from RRC's GIS viewer, live: its own surface points, layer 9 (Horiz/Dir Surface Locations) where a well
has one, else layer 1 (Well Locations), asked for the API and NAD83 position only, not the wells store the builder
reads (the Full Wellbore file's own positions).

THE ROW, the rule h8spills.py's docstring states, coded here: near the parcel counts a report placed by its own GPS, or
by a lease whose wells lie within a mile of their centre, within 2 mi of the parcel's point (distances on the GRS80
ellipsoid); the county's count is every report the workbooks file under the parcel's county, matched on its letters
alone. Written as the row phrases them: how many lie near and how each is placed, the barrels lost and recovered, the
water reached, the nearest report's date, liquid, barrels, facility, cause, distance and placing, and the county's
count with how many reached water and how many were of produced water. A difference is for a person to read: the
viewer's positions are not the Full Wellbore file's, and a lease's centre can move with them.

THE STORE'S DOCUMENTS (2026-12-13). The manifest is the fetch's own record, so workbooks fetched again agree with it
whatever they hold. The reader therefore says, before any row, whether the workbooks held are the ones the store read,
by the sha256 its meta records for each (it reads nothing else of the store). The store names no dump, so the dump
held is compared with the one the wells store names (data/oil/wells.meta.json), by sha256 and size: RRC issues a new
dump each month, and a lease's wells, and so the centre a report is placed at, can differ by the dump.

    python3 platform/qa/h8_check.py platform/etl/golden/oilfield_parcels.json OUT.json"""
from __future__ import annotations

import datetime as dt
import glob
import hashlib
import json
import math
import os
import re
import sys
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from typing import cast

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qc                                                    # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_h8")
PDQ = os.path.join(ROOT, "data", "water", "raw", "rrc_pdq", "PDQ_DSV.zip")
STORE = os.path.join(ROOT, "data", "water", "h8_spills.json.gz")
WELLS_META = os.path.join(ROOT, "data", "oil", "wells.meta.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
VIEWER = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/{}/query"
WC = "OG_WELL_COMPLETION_DATA_TABLE.dsv"
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NEAR_MI = 2.0
SPREAD_MI = 1.0                 # a lease's wells all within a mile of their centre (h8spills.LEASE_SPREAD_KM, 1.609 km)
COUNTY_MI = 1.0                 # a report's own point more than a mile outside the county it names is not used
REACH_MI = 3.5                  # every well of a lease counted near lies within NEAR_MI + SPREAD_MI of the parcel
TX = (25.8, 36.6, -106.7, -93.5)
TAKE = {"MasterYear": "year", "DateofLoss": "date", "District": "district", "County": "county",
        "CountyName": "county", "LeaseNumber": "lease", "Gasident": "gas", "Report_Identifier": "rid_kind",
        "Report_Identifier_Number": "rid", "TypeLiquid": "liquid", "GrossLoss": "gross", "Recovered": "recovered",
        "Facility": "facility", "CauseofLoss": "cause", "Water": "water", "Location": "location"}
NEED = {"year", "date", "district", "county", "liquid", "gross", "recovered", "facility", "cause", "water", "location"}
WATER = {"creek", "river", "lake", "stock tank", "bay", "other"}
DATE_IDS = set(range(14, 23)) | {45, 46, 47}


def _col(ref: str) -> str:
    return cast(re.Match, re.match(r"[A-Z]+", ref)).group(0)


def _is_date_format(code: str) -> bool:
    """Excel's rule: a number format is a date format where a day, month or year letter stands outside quotes and
    brackets (so "0.00" and "[Red]0" are not, and "dd\\-mmm\\-yy" is)."""
    bare = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code)
    return bool(re.search(r"[dmy]", bare, re.I))


def _book(path: str):
    """(sheets [(name, member)], shared strings, date-styled xf indexes, the 1904 date system or not)."""
    z = zipfile.ZipFile(path)
    names = set(z.namelist())
    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(M + "si"):
            runs = [ch if ch.tag == M + "t" else ch.find(M + "t") for ch in si if ch.tag in (M + "t", M + "r")]
            shared.append("".join((t.text or "") for t in runs if t is not None))    # phonetic runs left out
    dated = set()
    if "xl/styles.xml" in names:
        st = ET.fromstring(z.read("xl/styles.xml"))
        custom = {x.get("numFmtId"): x.get("formatCode") or "" for x in st.iter(M + "numFmt")}
        xfs = st.find(M + "cellXfs")
        for i, xf in enumerate(xfs if xfs is not None else []):
            fid = int(xf.get("numFmtId") or 0)
            if fid in DATE_IDS or (str(fid) in custom and _is_date_format(custom[str(fid)])):
                dated.add(i)
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    pr = wb.find(M + "workbookPr")
    d1904 = pr is not None and pr.get("date1904") in ("1", "true")
    rels = {r.get("Id"): r.get("Target") or "" for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    sheets = []
    sh_el = wb.find(M + "sheets")
    for sh in (sh_el if sh_el is not None else []):
        t = rels[sh.get(R + "id")].lstrip("/")
        sheets.append((sh.get("name"), t if t.startswith("xl/") else "xl/" + t))
    return z, sheets, shared, dated, d1904


def _value(c, shared, dated, d1904):
    """A cell's value: text, a number, or a date (YYYY-MM-DD) for a number styled as a date."""
    t = c.get("t")
    if t == "inlineStr":
        return "".join(x.text or "" for x in c.iter(M + "t"))
    v = c.find(M + "v")
    if v is None or v.text is None:
        return None
    if t == "s":
        return shared[int(v.text)]
    if t in ("str", "e", "b", "d"):
        return v.text
    try:
        n = float(v.text)
    except ValueError:
        return v.text
    if int(c.get("s") or 0) in dated:
        base = dt.date(1904, 1, 1) if d1904 else dt.date(1899, 12, 30)
        return (base + dt.timedelta(days=int(n))).isoformat()
    return n


def _year(v) -> int | None:
    try:
        y = int(float(v))
    except (TypeError, ValueError):
        return None
    return y if 1900 < y < 2100 else None


def _date(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?", s)
    if m:
        y, mo, d = m.groups()
    else:
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s.*)?", s)
        if not m:
            return None
        mo, d, y = m.groups()
    try:
        return dt.date(int(y), int(mo), int(d)).isoformat()
    except ValueError:
        return None


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _words(v) -> str:
    return " ".join(str(v or "").split()).lower()


def held_books() -> list[str]:
    """The workbooks held, each to the sha256 its manifest records."""
    files = sorted(glob.glob(os.path.join(RAW, "h8s*.xlsx")))
    man = json.load(open(os.path.join(RAW, "manifest.json"), encoding="utf-8"))
    listed = {x["name"]: x["sha256"] for x in man["files"]}
    for f in files:
        h = hashlib.sha256(open(f, "rb").read()).hexdigest()
        if listed.get(os.path.basename(f)) != h:
            raise SystemExit(f"{os.path.basename(f)}: not the workbook manifest.json records")
    if set(listed) != {os.path.basename(f) for f in files}:
        raise SystemExit("the workbooks held are not the ones manifest.json lists")
    return files


def held_notes(raw: str = RAW) -> list[dict]:
    """The workbooks held as their manifest records them: name, sha256 and size."""
    with open(os.path.join(raw, "manifest.json"), encoding="utf-8") as fh:
        return [{"name": x["name"], "sha256": x["sha256"], "bytes": x.get("bytes")} for x in json.load(fh)["files"]]


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The workbooks the store says it read, each by its sha256, and the day: of the store, its meta alone."""
    meta = qc.store_meta(path)
    if not meta:
        return [], None
    files = [{"name": f["name"], "sha256": f["sha256"], "bytes": f.get("bytes")} for f in meta["files"]]
    return files, meta.get("retrieved")


def dump_held(path: str = PDQ) -> list[dict]:
    """The dump held as its download note records it: sha256 and size, and the day RRC listed it."""
    if not os.path.exists(path + ".json"):
        return []
    with open(path + ".json", encoding="utf-8") as fh:
        n = json.load(fh)
    return [{"name": os.path.basename(path), "sha256": n.get("sha256"), "bytes": n.get("bytes"),
             "listed": str(n.get("listed_modified") or "")[:10]}]


def dump_read(path: str = WELLS_META) -> tuple[list[dict], str | None]:
    """The dump the wells store says it read, by its sha256 and size, and the day RRC listed it."""
    if not os.path.exists(path):
        return [], None
    with open(path, encoding="utf-8") as fh:
        m = json.load(fh)
    n = ((m.get("meta") or m).get("sources") or {}).get("pdq") or {}
    if not n.get("sha256"):
        return [], None
    return ([{"name": n.get("name") or os.path.basename(PDQ), "sha256": n["sha256"], "bytes": n.get("bytes")}],
            str(n.get("listed_modified") or "")[:10] or None)


def dump_said(held: list[dict], read: list[dict], listed: str | None) -> tuple[bool, str]:
    """Whether the dump held is the one the wells store names, and the words that say so."""
    mine = held[0].get("listed") if held else None
    if not held or not held[0].get("sha256"):
        return False, "the dump held carries no note of its own, so it is held to no store's"
    if not read:
        return False, f"the dump held is RRC's of {mine}, held to no store: the wells store names none"
    same = qc.same_documents(held, read)[0]
    if same:
        return True, f"the dump held is RRC's of {mine}, the one the wells store names"
    return False, (f"the dump held is RRC's of {mine}: NOT the one the wells store names ({listed}). A lease's wells, "
                   "and so where a report is placed, may differ by the dump")


def reports(files: list[str], counts: Counter) -> list[dict]:
    out = []
    for path in files:
        fy = int(cast(re.Match, re.search(r"(\d{4})\.xlsx$", path)).group(1))
        z, sheets, shared, dated, d1904 = _book(path)
        took = 0
        for _name, member in sheets:
            cols: dict[str, str] = {}
            first = True
            with z.open(member) as fh:
                for _ev, row in ET.iterparse(fh):
                    if row.tag != M + "row":
                        continue
                    if first:
                        hdr = {_col(c.get("r") or ""): _value(c, shared, dated, d1904) for c in row.findall(M + "c")}
                        cols = {k: TAKE[str(v).strip()] for k, v in hdr.items() if str(v).strip() in TAKE}
                        got = set(cols.values())
                        if not (NEED <= got and ({"lease", "gas"} <= got or {"rid_kind", "rid"} <= got)):
                            raise SystemExit(f"{os.path.basename(path)}: a header without {sorted(NEED - got)}")
                        first = False
                        row.clear()
                        continue
                    rec: dict = {}
                    for c in row.findall(M + "c"):
                        k = cols.get(_col(c.get("r") or ""))
                        if k:                                   # no other column is dereferenced
                            rec[k] = _value(c, shared, dated, d1904)
                    row.clear()
                    if not any(v not in (None, "") for v in rec.values()):
                        continue
                    date = _date(rec.get("date"))
                    y = _year(rec.get("year")) or _year((date or "")[:4]) or fy
                    if y != fy:
                        counts["rows_of_another_year"] += 1
                        continue
                    took += 1
                    out.append({"year": y, "date": date, "district": _district(rec.get("district")),
                                "county": " ".join(str(rec.get("county") or "").split()) or None,
                                "lease": rec.get("lease"), "gas": rec.get("gas"), "rid": rec.get("rid"),
                                "rid_kind": _words(rec.get("rid_kind")), "liquid": _words(rec.get("liquid")),
                                "gross": _num(rec.get("gross")), "recovered": _num(rec.get("recovered")),
                                "facility": _words(rec.get("facility")), "cause": _words(rec.get("cause")),
                                "water": _words(rec.get("water")), "location": str(rec.get("location") or "")})
        if not took:
            raise SystemExit(f"{os.path.basename(path)}: no report of {fy}")
        counts["reports"] += took
    return out


def _district(v) -> str:
    """An H-8 district as RRC names it: "08", "7C"; the workbooks hold a number for some ("8" or 8.0)."""
    s = str(v if v is not None else "").strip().upper()
    try:
        return f"{int(float(s)):02d}"
    except ValueError:
        return s


def _number(v) -> int | None:
    """A lease number, gas well id or report identifier as a positive whole number, else None."""
    s = str(v if v is not None else "").strip()
    try:
        n = int(float(s)) if re.fullmatch(r"\d+(?:\.0+)?", s) else None
    except ValueError:
        return None
    return n if n else None


def lease_table() -> tuple[dict, dict, Counter]:
    """({(O or G, district number, lease): {API, ...}}, {H-8 district name: district number}, counts) from the dump's
    well completion table. Only five fields of a line are taken: no well number, operator, field or name."""
    leases: dict = defaultdict(set)
    names: dict = {}
    counts: Counter = Counter()
    with zipfile.ZipFile(PDQ) as z, z.open(WC) as raw:
        import io                                                        # noqa: PLC0415
        fh = io.TextIOWrapper(raw, encoding="latin-1", newline="")
        hdr = fh.readline().rstrip("\r\n").split("}")
        ix = [hdr.index(h) for h in ("OIL_GAS_CODE", "DISTRICT_NO", "DISTRICT_NAME", "LEASE_NO", "API_COUNTY_CODE",
                                     "API_UNIQUE_NO")]
        for line in fh:
            f = line.rstrip("\r\n").split("}")
            code, dno, dname, lease, cc, un = (f[i].strip() for i in ix)
            counts["lines"] += 1
            if dname and dno:
                names.setdefault(dname.upper(), dno)
            if code in ("O", "G") and lease.isdigit() and int(lease) and cc.isdigit() and un.isdigit():
                leases[(code, dno, int(lease))].add(f"{int(cc):03d}{int(un):05d}")
    return dict(leases), names, counts


def keys_of(r: dict, dnum: str | None) -> list[tuple]:
    """The leases a report may be placed by, in the order build_h8_spills.py's docstring gives (its oil lease, then its
    gas well): to 2024 its LeaseNumber, then its Gasident; from 2025 its report identifier where its kind names a lease
    or a gas well. A T-4 pipeline, T-1 transporter, commingling permit or drilling permit number names no lease."""
    if not dnum:
        return []
    out = []
    lease, gas, rid = _number(r.get("lease")), _number(r.get("gas")), _number(r.get("rid"))
    kind = r.get("rid_kind") or ""
    if lease:
        out.append(("O", dnum, lease))
    if gas:
        out.append(("G", dnum, gas))
    if rid:
        if "gas" in kind:
            out.append(("G", dnum, rid))
        elif "lease" in kind:
            out += [("O", dnum, rid), ("G", dnum, rid)]
    return out


_DEC = re.compile(r"(?<!\d)(?<!\d\.)-?(\d{2,3}\.\d{3,})(?!\d)(?!\.\d)")   # "LAT.31.52" and "98.75." too
_TOK = re.compile(r"\d+(?:\.\d+)?")


def _lat_ok(v: float) -> bool:
    return TX[0] <= v <= TX[1]


def _lon_ok(v: float) -> bool:
    return -TX[3] <= v <= -TX[2]


def gps(text: str) -> tuple[float, float] | None:
    """(lat, lon) from a report's location text: two decimal degrees side by side (latitude first or second), else
    degrees with minutes, or with minutes and seconds, the latitude's then the longitude's. Read after the word GPS
    where the text has it, else the whole text; a point outside Texas's box is none."""
    t = text.upper()
    i = t.find("GPS")
    for seg in ([t[i:], t] if i > 0 else [t]):
        decs = [float(m.group(1)) for m in _DEC.finditer(seg)]
        for a, b in zip(decs, decs[1:]):
            if _lat_ok(a) and _lon_ok(b):
                return a, -b
            if _lon_ok(a) and _lat_ok(b):
                return b, -a
        toks = [float(x) for x in _TOK.findall(seg)]
        for k, d in enumerate(toks):
            if not (25 <= d <= 36 and d.is_integer()):
                continue
            for n in (1, 2):                                   # minutes, or minutes and seconds
                parts = toks[k + 1:k + 1 + n]
                j = k + 1 + n
                if len(parts) < n or j >= len(toks) or not (93 <= toks[j] <= 106 and toks[j].is_integer()):
                    continue
                lparts = toks[j + 1:j + 1 + n]
                if len(lparts) < n or not all(0 <= p < 60 for p in parts + lparts):
                    continue
                la = d + sum(p / 60 ** (e + 1) for e, p in enumerate(parts))
                lo = toks[j] + sum(p / 60 ** (e + 1) for e, p in enumerate(lparts))
                if _lat_ok(la) and _lon_ok(lo):
                    return la, -lo
    return None


def _letters(name) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def county_test():
    """outside(county, lat, lon) -> miles outside that county (0 inside), or None for a county the boundaries lack."""
    from pyproj import Transformer                                      # noqa: PLC0415
    from shapely.geometry import Point, shape                           # noqa: PLC0415
    from shapely.ops import transform                                   # noqa: PLC0415
    to_m = Transformer.from_crs(4326, 3083, always_xy=True).transform
    shapes = {}
    for f in json.load(open(COUNTIES, encoding="utf-8"))["features"]:
        p = f.get("properties") or {}
        shapes[_letters(p.get("NAME") or p.get("name"))] = transform(to_m, shape(f["geometry"]))

    def outside(county, lat, lon):
        s = shapes.get(_letters(county))
        return None if s is None else s.distance(transform(to_m, Point(lon, lat))) / qc.MILE
    return outside


def _api8(v) -> str | None:
    d = "".join(ch for ch in str(v or "") if ch.isdigit())
    return d[-8:] if len(d) >= 8 else None


def viewer_box(layer: int, lat: float, lon: float, miles: float) -> dict:
    """{API: (lat, lon)} of a viewer layer's points in the box around a point: the API and NAD83 position only."""
    s, w, n, e = qc.box(lat, lon, miles)
    out, off = {}, 0
    while True:
        q = {"where": "1=1", "geometry": f"{w},{s},{e},{n}", "geometryType": "esriGeometryEnvelope", "inSR": "4326",
             "spatialRel": "esriSpatialRelIntersects", "outFields": "OBJECTID,API,GIS_LAT83,GIS_LONG83",
             "returnGeometry": "false", "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 1000,
             "f": "json"}
        d = qc.get_json(VIEWER.format(layer) + "?" + urllib.parse.urlencode(q))
        if "error" in d:
            raise SystemExit(f"layer {layer}: {d['error']}")
        feats = d.get("features") or []
        for f in feats:
            a = f.get("attributes") or {}
            api, la, lo = _api8(a.get("API")), _num(a.get("GIS_LAT83")), _num(a.get("GIS_LONG83"))
            if api and la and lo:
                out.setdefault(api, (la, lo))
        if not feats or not d.get("exceededTransferLimit"):
            return out
        off += len(feats)


def viewer_apis(layer: int, apis: list[str]) -> dict:
    """{API: (lat, lon)} for the API numbers given, a hundred to a query."""
    out = {}
    for i in range(0, len(apis), 100):
        part = apis[i:i + 100]
        q = {"where": "API IN (" + ",".join(f"'{a}'" for a in part) + ")", "outFields": "API,GIS_LAT83,GIS_LONG83",
             "returnGeometry": "false", "orderByFields": "OBJECTID", "f": "json"}
        d = qc.get_json(VIEWER.format(layer) + "?" + urllib.parse.urlencode(q))
        if "error" in d:
            raise SystemExit(f"layer {layer}: {d['error']}")
        for f in d.get("features") or []:
            a = f.get("attributes") or {}
            api, la, lo = _api8(a.get("API")), _num(a.get("GIS_LAT83")), _num(a.get("GIS_LONG83"))
            if api in part and la and lo:
                out.setdefault(api, (la, lo))
    return out


def positions(apis: set[str], known: dict) -> dict:
    """Every API's surface point: layer 9 first, then layer 1, for those not yet known."""
    want = sorted(a for a in apis if a not in known)
    got = viewer_apis(9, want)
    got.update(viewer_apis(1, [a for a in want if a not in got]))
    known.update(got)
    for a in want:
        known.setdefault(a, None)
    return known


def centre(points: list[tuple[float, float]]) -> tuple[float, float, float]:
    """(lat, lon, spread in miles): the wells' mean position and the farthest of them from it."""
    la = sum(p[0] for p in points) / len(points)
    lo = sum(p[1] for p in points) / len(points)
    return la, lo, max(qc.hav(la, lo, p[0], p[1]) for p in points) / qc.MILE


def _a(word: str) -> str:
    return ("an " if word[:1] in "aeiou" else "a ") + word


LIQUIDS = ("produced water", "crude", "gas well liquid", "combined", "products", "condensate")


def liquid(v: str) -> str | None:
    """The liquid as the workbooks name it (crude, gas well liquid, combined, products, produced water), else other."""
    return next((k for k in LIQUIDS if k in v), "other") if v else None


def phrases(parcel: dict, reps: list[dict], near: list[tuple[float, dict]]) -> list[str]:
    """The row's parts as h8spills.py's docstring says them, from what was read here."""
    rec = parcel["record"]
    cty = " ".join(str(rec.get("parcel.county") or "").split())
    cty = cty[:-7] if cty.lower().endswith(" county") else cty
    in_cty = [r for r in reps if cty and _letters(r["county"]) == _letters(cty)]
    if not near and not in_cty:
        return []
    years = sorted({r["year"] for r in reps})
    span = f"{years[0]}–{years[-1]}"
    out = []
    if near:
        gps_n = sum(1 for _d, r in near if r["placed"] == "gps")
        lease_n = len(near) - gps_n
        how = "; ".join(x for x in (
            gps_n and f"{gps_n:,} by {'its' if gps_n == 1 else 'their'} own GPS",
            lease_n and f"{lease_n:,} at the centre of the wells on {'its' if lease_n == 1 else 'their'} lease, all "
                        f"within a mile of that centre") if x)
        lost = sum(r["gross"] or 0 for _d, r in near)
        back = sum(r["recovered"] or 0 for _d, r in near)
        head = (f"oilfield loss reports within {NEAR_MI:g} mi (RRC Form H-8, {span}): {len(near):,} placed closely "
                f"enough to count here ({how}), {lost:,.0f} bbl lost and {back:,.0f} recovered as reported")
        water = Counter(r["water"] for _d, r in near if r["water"] in WATER)
        if water:
            head += ", reaching water " + ", ".join(f"{n} {k}" for k, n in sorted(water.items(), key=lambda kv: -kv[1]))
        out.append(head)
        d0, r0 = near[0]
        nw = r0.get("wells")
        by = ("its own GPS" if r0["placed"] == "gps" else "its lease's only well" if nw == 1 else
              f"the centre of its lease's {nw:,} wells")
        bbl = [f"{v:,.0f} bbl" if v is not None else "an unstated volume" for v in (r0["gross"], r0["recovered"])]
        out.append(f"nearest: {r0['date'] or r0['year']}, {liquid(r0['liquid']) or 'liquid unstated'}, {bbl[0]} lost "
                   f"and {bbl[1]} recovered, at {_a(r0['facility']) if r0['facility'] else 'a facility unstated'}, "
                   f"{r0['cause'] or 'cause unstated'}, {d0 / qc.MILE:.1f} mi away by {by}")
    else:
        out.append(f"oilfield loss reports (RRC Form H-8, {span}): none placed within {NEAR_MI:g} mi")
    if in_cty:
        w = sum(1 for r in in_cty if r["water"] in WATER)
        pw = sum(1 for r in in_cty if liquid(r["liquid"]) == "produced water")
        if len(in_cty) == 1:
            out.append(f"{cty} County holds 1 report however placed, {'reaching' if w else 'not reaching'} water"
                       + (", of produced water" if pw else ""))
        else:
            out.append(f"{cty} County holds {len(in_cty):,} reports however placed, {w:,} of them reaching water"
                       + (f", {pw:,} of produced water" if pw else ""))
    return out


def main(argv: list[str]) -> int:
    golden, out_path = argv[1], argv[2]
    counts: Counter = Counter()
    books = held_books()
    print("the workbooks held are " + qc.same_documents(held_notes(), *store_read())[1])
    print(dump_said(dump_held(), *dump_read())[1])
    reps = reports(books, counts)
    leases, dnames, lc = lease_table()
    by_api: dict = defaultdict(set)
    for k, apis in leases.items():
        for a in apis:
            by_api[a].add(k)
    outside = county_test()
    for r in reps:
        r["keys"] = keys_of(r, dnames.get(r["district"]))
        pt = gps(r["location"])
        if pt and r["county"]:
            miles = outside(r["county"], *pt)
            if miles is not None and miles > COUNTY_MI:
                counts["gps_more_than_a_mile_outside_its_county"] += 1
                pt = None
        r["gps"] = pt
        del r["location"]                                         # searched for coordinates and dropped, never kept
    counts["gps"] = sum(1 for r in reps if r["gps"])
    print(f"{counts['reports']:,} reports ({counts['rows_of_another_year']} rows of another year left out), "
          f"{counts['gps']:,} with their own point; {len(leases):,} leases in the dump's {lc['lines']:,} lines")
    known: dict = {}
    results = []
    for name, p in qc.parcels(golden).items():
        la, lo = float(p["record"]["location.lat"]), float(p["record"]["location.lon"])
        box = viewer_box(9, la, lo, REACH_MI)
        box.update({a: q for a, q in viewer_box(1, la, lo, REACH_MI).items() if a not in box})
        known.update(box)
        near_leases = {k for a in box for k in by_api.get(a, ())}
        rest = {a for k in near_leases for a in leases[k]}
        for r in reps:                                        # a report's earlier leases, where a later one is near
            if not r["gps"] and any(k in near_leases for k in r["keys"]):
                for k in r["keys"]:
                    rest |= leases.get(k, set())
        positions(rest, known)
        near = []
        for r in reps:
            if r["gps"]:
                d = qc.hav(la, lo, *r["gps"])
                if d < NEAR_MI * qc.MILE:
                    near.append((d, {**r, "placed": "gps"}))
                continue
            for k in r["keys"]:
                pts = [known[a] for a in leases.get(k, ()) if known.get(a)]
                if not pts:
                    continue                                       # a lease with no positioned well: the next one
                if k not in near_leases:
                    break                                          # placed by a lease nowhere near
                c_la, c_lo, spread = centre(pts)
                d = qc.hav(la, lo, c_la, c_lo)
                if spread <= SPREAD_MI and d < NEAR_MI * qc.MILE:
                    near.append((d, {**r, "placed": "lease", "wells": len(pts)}))
                break
        near.sort(key=lambda t: (t[0], t[1]["date"] or ""))
        mine = phrases(p, reps, near)
        line = (p.get("lines") or {}).get("h8_spills")
        parts = line.split(" — ") if line else []
        found = [x for x in mine if x in parts]
        res = {"parcel": name, "row": "h8_spills", "found": found, "not_found": [x for x in mine if x not in found],
               "agrees": (not mine and line is None) or (bool(mine) and len(found) == len(mine))}
        if not mine:
            res = {"parcel": name, "row": "h8_spills", "silent_as_read": True, "row_silent": line is None,
                   "agrees": line is None}
        print(f"  {name}: {len(near)} near, {len(box):,} viewer points within {REACH_MI:g} mi, "
              f"{len(near_leases):,} leases with a well there")
        results.append(res)
    return qc.report(results, out_path)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
