"""
landrecords — the land desk: which original survey and abstract a tract lies
in, every well on it and around it with what the Railroad Commission says each
one was completed in, and (instruments.py) the recorded documents that run
with the land.

    python3 platform/portal/landrecords.py warm --county Midland --apn 00004110.013.1000 [--radius-mi 2]
    python3 platform/portal/landrecords.py surveys --county Travis --abstract 218

Texas land is described by the survey it was patented in, not by a lot and a
block: "Section 13, Block 41, T1S, T&P RR Co. Survey, Abstract 334, Midland
County". That is how a deed, a lease, a pooling designation and a drilling
permit name a tract, so it is the key that ties a parcel to its records.

WHERE FROM, ALL PUBLIC, NOTHING BOUGHT
  surveys    the RRC public map service's Surveys layer (the GLO's original
             surveys): abstract number, survey name, block, section. The
             service's abstract number leads with the county's FIPS code
             (329334 is Midland's A-334), so a county filter is a prefix.
  wells      the same service's well locations (API number and RRC symbol
             status), horizontal surface locations and laterals, pipelines.
  permits    the RRC's Drilling Permit (W-1) query on webapps2.rrc.texas.gov,
             one well at a time with a pause: operator, lease, filing
             purpose, profile, total depth, spud and completion dates, and
             each field (reservoir) the well was completed in with its
             permitted completion depth. webapps.rrc.texas.gov (completion
             packets, permit images) carries a robots.txt that disallows
             automated retrieval, so nothing is fetched from it: its links
             are shown for a person to open.
  parcels    TxGIO StratMap land parcels, identify by envelope (outline.py);
             the account id and areas only. Owner names, addresses and the
             roll's legal text never leave the server (app.py's rule).

WHAT IT IS NOT. A survey's outline is the GLO's digitised drawing, not a
boundary survey. A well's RRC field is the regulatory reservoir it was
permitted and completed in, at the depth the permit states; it is not a log
pick and not a statement of what is producible. Wells on a tract say nothing
about who owns the minerals under it — that is a records question, and the
answer is the instruments and a title examiner's opinion.

Everything fetched is cached under ACRE_RECORDS (cad_local/records, never in
git): survey and well queries for 30 days, permits until refreshed.
"""
from __future__ import annotations
import argparse, hashlib, html as _html, http.cookiejar, json, math, os, re, ssl, sys, threading, time, urllib.parse, urllib.request
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, "platform", "bulk")):
    if p not in sys.path:
        sys.path.insert(0, p)

CACHE = os.environ.get("ACRE_RECORDS") or os.path.join(ROOT, "cad_local", "records")
CA = "/root/.ccr/ca-bundle.crt"
RRC_GIS = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer"
EWA = "https://webapps2.rrc.texas.gov/EWA"
L_WELLS, L_HZ_SURF, L_HZ_LINES, L_PIPE, L_SURVEYS = 1, 9, 10, 13, 24
PAGE = 1000
GIS_TTL = 30 * 86400
EWA_PAUSE = 1.2                      # seconds between W-1 queries: one person's pace, not a crawl
MILE_M = 1609.344
SQM_PER_ACRE = 4046.8564224
UA = "Mozilla/5.0 (acre-landrecords; public records lookup)"

# RRC symbol text -> the plain status a landman reads
LIVE = ("OIL WELL", "GAS WELL", "OIL/GAS WELL", "SHUT-IN", "INJECTION", "DISPOSAL", "WATER SUPPLY", "STORAGE")


def well_state(desc: str | None) -> str:
    d = (desc or "").upper()
    if "PERMITTED" in d:
        return "permitted"
    if d.startswith("PLUGGED") or "DRY HOLE" in d or "CANCELED" in d or "ABANDONED" in d:
        return "plugged or dry"
    if any(k in d for k in LIVE):
        return "active"
    return "other"


# ------------------------------------------------------------------ util --
def _ctx(legacy: bool = False):
    c = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)
    if legacy:
        # webapps2.rrc.texas.gov negotiates only ciphers OpenSSL's default level now refuses; level 1 still verifies the certificate
        c.set_ciphers("DEFAULT:@SECLEVEL=1")
    return c


def _cache_path(kind: str, key: str) -> str:
    h = hashlib.sha1(key.encode()).hexdigest()[:20]
    return os.path.join(CACHE, kind, f"{h}.json")


def _read_cache(kind: str, key: str, ttl: float | None):
    p = _cache_path(kind, key)
    try:
        if ttl is not None and time.time() - os.path.getmtime(p) > ttl:
            return None
        with open(p) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _write_cache(kind: str, key: str, val) -> None:
    p = _cache_path(kind, key)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(val, fh)
    os.replace(tmp, p)


class NoAnswer(RuntimeError):
    """The Commission's map did not answer."""


SILENT_S = 60                        # a map that cannot be reached is asked again after a minute, not by every tab
_silent = {"at": 0.0, "why": ""}


def _gis(layer: int, params: dict, ttl: float | None = GIS_TTL) -> dict:
    q = {"f": "json", **params}
    url = f"{RRC_GIS}/{layer}/query?{urllib.parse.urlencode(sorted(q.items()))}"
    hit = _read_cache("gis", url, ttl)
    if hit is not None:
        return hit
    if time.time() - _silent["at"] < SILENT_S:
        raise NoAnswer(_silent["why"])
    last = None
    for attempt in range(5):                     # the service answers "Failed to execute query" now and then; it passes
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90, context=_ctx()) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            if "error" in d:
                raise RuntimeError(str(d["error"])[:200])
            _write_cache("gis", url, d)
            return d
        except Exception as e:                                      # noqa: BLE001 — one more try, then say so
            last = e
            if attempt < 4:                      # not after the last: whoever asked is waiting
                time.sleep(2.0 * 2 ** attempt)
    why = f"RRC map service did not answer: {last}"
    if not isinstance(last, RuntimeError):       # (an error that it answered with is of this question alone)
        _silent.update(at=time.time(), why=why)
    raise NoAnswer(why)


def _gis_all(layer: int, params: dict) -> list[dict]:
    """Every feature. Some layers (the laterals) refuse resultOffset paging outright, so the count comes
    first and a box under one page is asked for whole; a bigger one is paged in OBJECTID order (an
    unordered page can repeat or skip)."""
    base = {k: v for k, v in params.items() if k not in ("outFields", "returnGeometry", "geometryPrecision", "outSR")}
    n = _gis(layer, {**base, "returnCountOnly": "true"}).get("count") or 0
    if n == 0:
        return []
    if n <= PAGE:
        return _gis(layer, params).get("features") or []
    out, off = [], 0
    while True:
        d = _gis(layer, {**params, "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": PAGE})
        feats = d.get("features") or []
        out += feats
        if len(feats) < PAGE:
            return out
        off += PAGE


# a local equal-area frame: metres east and north of the tract, good to a fraction of a percent over a few miles
class Frame:
    def __init__(self, lon0: float, lat0: float):
        self.lon0, self.lat0 = lon0, lat0
        self.kx = 111320.0 * math.cos(math.radians(lat0))
        self.ky = 110574.0

    def xy(self, lon, lat):
        return ((lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky)

    def poly(self, rings):
        from shapely.geometry import Polygon, MultiPolygon
        from shapely.validation import make_valid
        polys = []
        for r in rings or []:
            if len(r) >= 4:
                polys.append(Polygon([self.xy(x, y) for x, y in r]))
        if not polys:
            return None
        # rings from an ArcGIS answer: outer rings clockwise, holes counter-clockwise; a union of the
        # outers less the holes is what the drawing means, and make_valid absorbs the odd self-touch
        outer = [p for p in polys if _signed(p) < 0] or polys
        holes = [p for p in polys if _signed(p) > 0 and outer is not polys]
        parts = [make_valid(p) for p in outer if p.area > 0]
        g = make_valid(MultiPolygon([q for q in parts if isinstance(q, Polygon)]) if len(parts) > 1 else parts[0] if parts else make_valid(outer[0]))
        for h in holes:
            g = g.difference(make_valid(h))
        return g


def _signed(p) -> float:
    c = list(p.exterior.coords)
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(c, c[1:])) / 2.0


def _bbox(rings, pad_m: float = 0.0):
    xs = [c[0] for r in rings for c in r]; ys = [c[1] for r in rings for c in r]
    lat = (min(ys) + max(ys)) / 2
    dx = pad_m / (111320.0 * math.cos(math.radians(lat))); dy = pad_m / 110574.0
    return (min(xs) - dx, min(ys) - dy, max(xs) + dx, max(ys) + dy)


def _env(b) -> dict:
    return {"geometry": f"{b[0]},{b[1]},{b[2]},{b[3]}", "geometryType": "esriGeometryEnvelope", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "outSR": 4326}


# --------------------------------------------------------------- counties --
_FIPS: dict | None = None
_NAMES: list = []


def county_fips(county: str) -> str | None:
    """Three-digit county code (FIPS 48xxx without the state), which is also the RRC's."""
    global _FIPS
    if _FIPS is None:
        with open(os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")) as fh:
            feats = json.load(fh)["features"]
            _FIPS = {f["properties"]["name"].lower(): f["properties"]["fips"][-3:] for f in feats}
            _NAMES[:] = sorted(f["properties"]["name"] for f in feats)
    return _FIPS.get((county or "").strip().lower())


def county_names() -> list:
    county_fips("x")
    return list(_NAMES)


def county_of_code(code: str) -> str | None:
    county_fips("x")
    for k, v in (_FIPS or {}).items():
        if v == code:
            return k.title().replace("Mc", "Mc")
    return None


# ----------------------------------------------------------------- tract --
_TRACT: dict = {}


def tract(county: str, apn: str) -> dict | None:
    """The tract's rings and point: the StratMap outline when one is cached, else the county file's boundary."""
    k = (county.lower(), str(apn))
    if k in _TRACT:
        return _TRACT[k]
    rings, lon, lat, acres, src = None, None, None, None, None
    try:
        import outline
        o = outline.cached(county, apn)
        if o and o.get("rings"):
            rings, src = o["rings"], "TxGIO StratMap outline"
    except Exception:                                                   # noqa: BLE001
        pass
    path = None
    for name in (county, county.title()):
        cand = os.path.join(ROOT, "cad_local", f"{name}.json")
        if os.path.exists(cand):
            path = cand; break
    if path:
        import cadio
        from landingest import outline_rings
        for key, rec in cadio.iter_records(path):
            if str(key) != str(apn) or not isinstance(rec, dict):
                continue
            lon, lat = rec.get("location.lon"), rec.get("location.lat")
            acres = rec.get("parcel.acquisition_acres") or rec.get("parcel.gross_acres")
            if not rings:
                r = outline_rings(rec) or rec.get("parcel.rings")
                if r:
                    rings, src = r, "the county file's boundary (TxGIO StratMap)"
            legal = rec.get("_legal") or ""
            _TRACT[k] = {"county": county, "apn": str(apn), "rings": rings, "lon": lon, "lat": lat, "acres": acres,
                         "source": src, "_legal": legal, "_owner": rec.get("_owner") or ""}
            return _TRACT[k]
    if rings:
        xs = [c[0] for r in rings for c in r]; ys = [c[1] for r in rings for c in r]
        _TRACT[k] = {"county": county, "apn": str(apn), "rings": rings, "lon": sum(xs) / len(xs), "lat": sum(ys) / len(ys),
                     "acres": None, "source": src, "_legal": ""}
        return _TRACT[k]
    return None


def legal_terms(legal: str) -> dict:
    """What the district's legal text names, parsed: abstract, survey number, section, block. The text itself is not served."""
    t = (legal or "").upper()
    out = {}
    m = re.search(r"\b(?:ABS|ABST|ABSTRACT|A)[\s\-:#.]*(\d{1,5})\b", t)
    if m:
        out["abstract"] = m.group(1).lstrip("0") or "0"
    m = re.search(r"\bSEC(?:TION)?[\s:#.]*(\d{1,4}[A-Z]?)\b", t)
    if m:
        out["section"] = m.group(1).lstrip("0") or "0"
    m = re.search(r"\bBLK[\s:#.]*([0-9A-Z]{1,4})(?:[\s\-]*(T\d[NS]))?", t) or re.search(r"\bBLOCK[\s:#.]*([0-9A-Z]{1,4})(?:[\s\-]*(T\d[NS]))?", t)
    if m:
        out["block"] = (m.group(1).lstrip("0") or "0") + (f" {m.group(2)}" if m.group(2) else "")
    m = re.search(r"\bSUR(?:VEY)?[\s:#.]*(\d{1,5})\b", t)
    if m:
        out["survey_no"] = m.group(1).lstrip("0") or "0"
    return out


# --------------------------------------------------------------- surveys --
def _survey_row(f: dict, frame: Frame | None = None) -> dict:
    a = f.get("attributes") or {}
    num = str(a.get("ABSTRACT_NUMBER") or "").strip()
    code, absno = (num[:3], num[3:]) if len(num) > 3 else ("", num)
    rings = (f.get("geometry") or {}).get("rings") or []
    row = {"abstract": (a.get("ABSTRACT_LABEL") or "").strip() or (f"A-{absno}" if absno else ""), "abstract_no": absno.lstrip("0") or absno,
           "county_code": code, "survey": (a.get("LEVEL1_SURVEY_NAME") or "").strip(), "block": (a.get("LEVEL2_BLOCK_NUMBER") or "").strip(),
           "section": (a.get("LEVEL3_SURVEY_NUMBER") or "").strip(), "survey2": (a.get("LEVEL4_SURVEY_NAME") or "").strip(),
           "objectid": a.get("OBJECTID"), "rings": rings}
    if rings:
        fr = frame or Frame(rings[0][0][0], rings[0][0][1])
        g = fr.poly(rings)
        row["acres"] = round(g.area / SQM_PER_ACRE, 1) if g is not None else None
    return row


def survey_label(s: dict) -> str:
    bits = []
    if s.get("section"):
        bits.append(f"Section {s['section']}" if s.get("block") else f"No. {s['section']}")
    if s.get("block"):
        bits.append(f"Block {s['block']}")
    if s.get("survey"):
        bits.append(f"{s['survey']} Survey")
    if s.get("abstract"):
        bits.append(s["abstract"])
    return ", ".join(bits)


def surveys_on(county: str, apn: str) -> dict:
    """The original surveys the tract lies in, each with the share of the tract inside it."""
    t = tract(county, apn)
    if not t or not t.get("rings"):
        return {"surveys": [], "why": "no boundary held for this tract"}
    fr = Frame(t["lon"], t["lat"])
    tg = fr.poly(t["rings"])
    feats = _gis_all(L_SURVEYS, {**_env(_bbox(t["rings"])), "where": "1=1", "outFields": "*", "returnGeometry": "true", "geometryPrecision": 6})
    code = county_fips(county)
    out = []
    for f in feats:
        row = _survey_row(f, fr)
        if code and row["county_code"] and row["county_code"] != code:
            continue
        g = fr.poly(row["rings"])
        if g is None or tg is None:
            continue
        inter = tg.intersection(g).area / SQM_PER_ACRE
        share = inter / (tg.area / SQM_PER_ACRE) if tg.area else 0
        # a drawing's edge a few metres off the district's is not a second survey: under 1% and under 3 acres is noise
        if share < 0.01 and inter < 3:
            continue
        row["tract_acres_in"] = round(inter, 1)
        row["share_of_tract"] = round(share, 3)
        row["share_of_survey"] = round(inter / row["acres"], 3) if row.get("acres") else None
        out.append(row)
    # a very large grant drawn beneath the subdivided surveys (a Spanish or Mexican grant) also intersects;
    # list the most specific first: the smallest survey that holds most of the tract
    out.sort(key=lambda r: (-(r["share_of_tract"] >= 0.5), r.get("acres") or 1e12))
    legal = legal_terms(t.get("_legal") or "")
    for r in out:
        r["named_by_district"] = bool(legal.get("abstract") and legal["abstract"] == r["abstract_no"]) or bool(
            legal.get("section") and legal["section"] == r["section"] and legal.get("block") and _blk(legal["block"]) == _blk(r["block"]))
    return {"surveys": out, "legal_terms": legal, "source": "RRC public map service, Surveys layer (GLO original surveys)"}


def _blk(b: str) -> str:
    return re.sub(r"[\s\-]+", " ", (b or "").upper()).strip()


def survey_search(county: str, abstract: str | None = None, survey: str | None = None, block: str | None = None,
                  section: str | None = None, limit: int = 60) -> dict:
    code = county_fips(county)
    if not code:
        return {"surveys": [], "why": f"no county named {county}"}
    where = []
    if abstract:
        a = re.sub(r"[^0-9]", "", str(abstract))
        if a:
            where.append(f"ABSTRACT_NUMBER = '{code}{int(a)}'")
    if not where:
        where.append(f"ABSTRACT_NUMBER LIKE '{code}%'")
    if survey:
        s = re.sub(r"[^A-Z0-9 &.,'-]", "", survey.upper()).replace("'", "''").strip()
        if s:
            where.append(f"UPPER(LEVEL1_SURVEY_NAME) LIKE '%{s}%'")
    if block:
        b = re.sub(r"[^A-Z0-9 ]", " ", block.upper()).strip()
        b = re.sub(r"\s+", " ", b)
        if b:
            where.append(f"(UPPER(LEVEL2_BLOCK_NUMBER) = '{b}' OR UPPER(LEVEL2_BLOCK_NUMBER) LIKE '{b} %')")
    if section:
        sct = re.sub(r"[^0-9A-Z]", "", section.upper())
        if sct:
            where.append(f"LEVEL3_SURVEY_NUMBER = '{sct}'")
    if len(where) == 1 and not abstract:
        return {"surveys": [], "why": "name an abstract, a survey, a block or a section"}
    d = _gis(L_SURVEYS, {"where": " AND ".join(where), "outFields": "*", "returnGeometry": "true", "outSR": 4326,
                         "geometryPrecision": 6, "resultRecordCount": limit, "orderByFields": "OBJECTID"})
    rows = [_survey_row(f) for f in d.get("features") or []]
    for r in rows:
        r["label"] = survey_label(r)
    return {"surveys": rows, "county": county, "county_code": code, "where": " AND ".join(where),
            "source": "RRC public map service, Surveys layer (GLO original surveys)"}


def parcels_in(county: str, rings: list, in_index=None, limit: int = 400) -> list[dict]:
    """The appraisal accounts drawn inside a survey: id, areas, the share inside. No owner, no address."""
    import outline
    if not rings:
        return []
    key = json.dumps([county, _bbox(rings)])
    hit = _read_cache("parcels", key, GIS_TTL)
    if hit is None:
        res = outline.polygons_in(*_bbox(rings))
        hit = []
        for x in res:
            a = x.get("attributes") or {}
            if str(a.get("COUNTY") or "").strip().lower() not in (county.lower(), ""):
                continue
            rr = (x.get("geometry") or {}).get("rings") or []
            if not rr:
                continue
            hit.append({"prop_id": str(a.get("PROP_ID") or "").strip(), "geo_id": str(a.get("GEO_ID") or "").strip(),
                        "legal_acres": outline._num(a.get("LEGAL_AREA")), "gis_acres": outline._num(a.get("GIS_AREA")),
                        "tax_year": str(a.get("TAX_YEAR") or "").strip(), "rings": rr,
                        "_legal": str(a.get("LEGAL_DESC") or "")})
        _write_cache("parcels", key, hit)
    fr = Frame(rings[0][0][0], rings[0][0][1])
    sg = fr.poly(rings)
    out = []
    for p in hit:
        g = fr.poly(p["rings"])
        if g is None or sg is None or g.area == 0:
            continue
        inter = g.intersection(sg).area
        # a survey's drawing and a district's rarely share an edge exactly: an account counts as drawn inside the
        # survey when most of it is inside, or a real piece of it (5 acres) is; a sliver across the line is not
        if inter / g.area < 0.5 and inter / SQM_PER_ACRE < 5:
            continue
        legal = legal_terms(p.get("_legal") or "")
        row = {k: v for k, v in p.items() if not k.startswith("_")}
        row.update({"acres_in": round(inter / SQM_PER_ACRE, 1), "share_in": round(inter / g.area, 3),
                    "drawn_acres": round(g.area / SQM_PER_ACRE, 1), "legal_terms": legal})
        row["apn"] = None
        if in_index:
            for cand in (row["geo_id"], row["prop_id"]):
                if cand and in_index(county, cand):
                    row["apn"] = cand; break
        out.append(row)
    out.sort(key=lambda r: -r["acres_in"])
    return out[:limit]


# ------------------------------------------------------------------ wells --
def api10(api8: str) -> str:
    a = re.sub(r"[^0-9]", "", str(api8 or ""))[-8:]
    return f"42-{a[:3]}-{a[3:]}" if len(a) == 8 else str(api8)


def wells_around(county: str, apn: str, radius_mi: float = 2.0) -> dict:
    t = tract(county, apn)
    if not t or not t.get("rings"):
        return {"wells": [], "why": "no boundary held for this tract"}
    from shapely.geometry import Point, LineString
    fr = Frame(t["lon"], t["lat"])
    tg = fr.poly(t["rings"])
    if tg is None:
        return {"wells": [], "why": "the tract's boundary has no area"}
    rad = radius_mi * MILE_M
    box = _bbox(t["rings"], rad)
    feats = _gis_all(L_WELLS, {**_env(box), "where": "1=1", "outFields": "API,GIS_SYMBOL_DESCRIPTION,GIS_WELL_NUMBER",
                                "returnGeometry": "true", "geometryPrecision": 6})
    seen, wells = set(), []
    for f in feats:
        a = f.get("attributes") or {}; g = f.get("geometry") or {}
        if g.get("x") is None:
            continue
        api = re.sub(r"[^0-9]", "", str(a.get("API") or ""))
        api = api[-8:] if len(api) >= 8 else ""          # an old hole the RRC located without a full API number carries only its county code
        key = (api, round(g["x"], 5), round(g["y"], 5))
        if key in seen:
            continue
        seen.add(key)
        pt = Point(*fr.xy(g["x"], g["y"]))
        d = 0.0 if tg.contains(pt) else tg.distance(pt)
        if d > rad:
            continue
        wells.append({"api": api or None, "api10": api10(api) if api else "no API number", "status": (a.get("GIS_SYMBOL_DESCRIPTION") or "").strip(),
                      "state": well_state(a.get("GIS_SYMBOL_DESCRIPTION")), "well_no": (a.get("GIS_WELL_NUMBER") or "").strip(),
                      "lon": g["x"], "lat": g["y"], "on_tract": d == 0.0, "dist_m": round(d), "dist_mi": round(d / MILE_M, 2)})
    wells.sort(key=lambda w: (not w["on_tract"], w["dist_m"], w["api"] or ""))
    # horizontal laterals: the line under the tract, and the surface location that names its API
    notes = []
    try:
        lines = _gis_all(L_HZ_LINES, {**_env(_bbox(t["rings"], 50)), "where": "1=1", "outFields": "OBJECTID", "returnGeometry": "true", "geometryPrecision": 6})
        surf = _gis_all(L_HZ_SURF, {**_env(box), "where": "1=1", "outFields": "API,GIS_SYMBOL_DESCRIPTION", "returnGeometry": "true", "geometryPrecision": 6})
    except RuntimeError as e:
        lines, surf = [], []
        notes.append(f"horizontal laterals not read: {e}")
    spts = [(re.sub(r"[^0-9]", "", str((s.get("attributes") or {}).get("API") or "")), Point(*fr.xy(s["geometry"]["x"], s["geometry"]["y"])))
            for s in surf if (s.get("geometry") or {}).get("x") is not None]
    laterals = []
    for ln in lines:
        paths = (ln.get("geometry") or {}).get("paths") or []
        for pth in paths:
            if len(pth) < 2:
                continue
            ls = LineString([fr.xy(x, y) for x, y in pth])
            inside = ls.intersection(tg).length
            if inside <= 0:
                continue
            ends = [Point(ls.coords[0]), Point(ls.coords[-1])]
            api = None
            best = 60.0
            for sapi, sp in spts:
                dd = min(sp.distance(e) for e in ends)
                if dd < best:
                    best, api = dd, sapi
            laterals.append({"api": api, "api10": api10(api) if api else None, "length_ft": round(ls.length * 3.28084),
                             "under_tract_ft": round(inside * 3.28084), "path": pth})
    try:
        pipes = _gis_all(L_PIPE, {**_env(_bbox(t["rings"], 30)), "where": "1=1",
                                  "outFields": "OPERATOR,COMMODITY_DESCRIPTION,SYSTEM_NAME,DIAMETER,STATUS,INTERSTATE,T4PERMIT",
                                  "returnGeometry": "true", "geometryPrecision": 6})
    except RuntimeError as e:
        pipes = []
        notes.append(f"pipelines not read: {e}")
    pipelines = []
    for p in pipes:
        a = p.get("attributes") or {}
        for pth in (p.get("geometry") or {}).get("paths") or []:
            if len(pth) < 2:
                continue
            ls = LineString([fr.xy(x, y) for x, y in pth])
            inside = ls.intersection(tg).length
            if inside <= 0:
                continue
            pipelines.append({"operator": (a.get("OPERATOR") or "").strip(), "commodity": (a.get("COMMODITY_DESCRIPTION") or "").strip(),
                              "system": (a.get("SYSTEM_NAME") or "").strip(), "diameter_in": a.get("DIAMETER"),
                              "status": (a.get("STATUS") or "").strip(), "t4_permit": a.get("T4PERMIT"),
                              "under_tract_ft": round(inside * 3.28084), "path": pth})
    on = [w for w in wells if w["on_tract"]]
    return {"wells": wells, "laterals": laterals, "pipelines": pipelines, "radius_mi": radius_mi, "notes": notes,
            "counts": {"on_tract": len(on), "on_tract_active": sum(1 for w in on if w["state"] == "active"),
                       "on_tract_permitted": sum(1 for w in on if w["state"] == "permitted"),
                       "on_tract_plugged": sum(1 for w in on if w["state"] == "plugged or dry"),
                       "within_radius": len(wells) - len(on), "laterals_under": len({l["api"] or id(l) for l in laterals}),
                       "pipelines_crossing": len(pipelines)},
            "source": "RRC public map service: well locations, horizontal surface locations and laterals, pipelines"}


# ---------------------------------------------------------------- permits --
class _Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self.stack, self.cell, self.links = [], [], None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            self.stack.append([])
        elif tag == "tr" and self.stack:
            self.stack[-1].append([])
        elif tag in ("td", "th") and self.stack and self.stack[-1]:
            self.cell = []
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "table" and self.stack:
            self.tables.append(self.stack.pop())
        elif tag in ("td", "th") and self.cell is not None and self.stack and self.stack[-1]:
            self.stack[-1][-1].append(" ".join(" ".join(self.cell).split()))
            self.cell = None

    def handle_data(self, d):
        if self.cell is not None:
            self.cell.append(d)


_EWA_LOCK = threading.Lock()
_EWA_LAST = [0.0]
_EWA_OPENER = None


def _ewa(path: str, data: dict | None = None) -> str:
    global _EWA_OPENER
    with _EWA_LOCK:
        if _EWA_OPENER is None:
            _EWA_OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                                      urllib.request.HTTPSHandler(context=_ctx(legacy=True)))
            _EWA_OPENER.addheaders = [("User-Agent", UA)]
        wait = EWA_PAUSE - (time.time() - _EWA_LAST[0])
        if wait > 0:
            time.sleep(wait)
        url = path if path.startswith("http") else f"{EWA}/{path}"
        body = urllib.parse.urlencode(data).encode() if data is not None else None
        last = None
        for attempt in range(3):
            try:
                with _EWA_OPENER.open(url, data=body, timeout=60) as r:
                    txt = r.read().decode("utf-8", "replace")
                _EWA_LAST[0] = time.time()
                return txt
            except Exception as e:                                  # noqa: BLE001
                last = e
                time.sleep(2.0 * (attempt + 1))
        _EWA_LAST[0] = time.time()
        raise RuntimeError(f"RRC query did not answer: {last}")


def _date(s: str | None) -> str | None:
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def _num(s):
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(s)))
    except ValueError:
        return None


def parse_permit(html_text: str) -> dict:
    p = _Tables(); p.feed(html_text)
    out = {"fields": [], "completed_fields": [], "attachments": [], "survey": {}}
    flat = [r for t in p.tables for r in t]
    for t in p.tables:
        for r in t:
            for c in r:
                for lab, key in (("Status #:", "status_no"), ("API #:", "api"), ("Operator:", "operator"), ("Issued:", "issued"),
                                 ("Lease Name:", "lease"), ("Well #:", "well_no"), ("Filing Purpose:", "filing_purpose"),
                                 ("Wellbore Profiles:", "profile"), ("Status:", "status")):
                    if c.startswith(lab) and key not in out:
                        v: str = c[len(lab):].strip()
                        if key == "issued":
                            v = _date(v) or ""
                        if key == "well_no":
                            m = re.match(r"([^,]+),\s*District:\s*(\S+),\s*County:\s*(.+)", v)
                            if m:
                                v = m.group(1).strip(); out["district"] = m.group(2); out["county"] = m.group(3).strip().title()
                        if key == "operator":
                            m = re.match(r"(\d+)\s*-\s*(.+)", v)
                            if m:
                                out["operator_no"] = m.group(1); v = m.group(2).strip()
                        if key == "status":
                            v = v.split(" View ")[0].strip()
                        out[key] = v
    for t in p.tables:
        if not t or not t[0]:
            continue
        head = t[0]
        if head[:2] == ["Well Status Code", "Spud Date"] and len(t) > 1:
            r = t[1] + [""] * 4
            out.update({"well_status": r[0], "spud": _date(r[1]), "drilled": _date(r[2]), "surface_casing": _date(r[3])})
        elif head[:2] == ["Field Name", "Completed Well Type"]:
            for r in t[1:]:
                if len(r) >= 3 and r[0]:
                    out["completed_fields"].append({"field": r[0], "well_type": r[1], "completed": _date(r[2]), "validated": _date(r[3] if len(r) > 3 else "")})
        elif head[:1] == ["Filing Purpose"] and "Total Depth" in head and len(t) > 1:
            r = dict(zip(head, t[1]))
            out["total_depth_ft"] = _num(r.get("Total Depth"))
            out["horizontal"] = (r.get("Horizontal Wellbore") or "").strip() or None
        elif head[:3] == ["Section", "Block", "Survey"] and len(t) > 1:
            r = dict(zip(head, t[1]))
            out["survey"] = {"section": r.get("Section", ""), "block": r.get("Block", ""), "survey": r.get("Survey", ""),
                             "abstract": r.get("Abstract #", ""), "county": (r.get("County") or "").title()}
        elif head[:2] == ["District", "Field Name"]:
            hdr = head
            for r in t[1:]:
                if r[:2] == ["District", "Field Name"]:
                    hdr = r; continue
                d = dict(zip(hdr, r))
                if not d.get("Field Name"):
                    continue
                out["fields"].append({"field": d["Field Name"].replace(" Primary Field", "").strip(), "primary": "Primary Field" in d["Field Name"],
                                      "field_no": d.get("Field #"), "completion_depth_ft": _num(d.get("Completion Depth")),
                                      "well_type": d.get("Well Type"), "acres": _num(d.get("Acres")), "pooled": d.get("Pooled/Unitized")})
        elif head[:2] == ["Attachment Type", "File Path"]:
            for r in t[1:]:
                if r and r[0]:
                    out["attachments"].append({"type": r[0], "file": r[1] if len(r) > 1 else ""})
    imgs = [h for h in p.links if "dpimages" in h]
    for a, h in zip(out["attachments"], imgs):
        a["url"] = _html.unescape(h)
    del flat
    return out


def permit(api8: str, refresh: bool = False, fetch: bool = True) -> dict | None:
    """The W-1 permits the RRC holds for one API, newest first, each with its completion detail."""
    a = re.sub(r"[^0-9]", "", str(api8))[-8:]
    if len(a) != 8:
        return None
    key = f"permit:{a}"
    if not refresh:
        hit = _read_cache("permits", key, None)
        if hit is not None or not fetch:
            return hit
    if not fetch:
        return None
    res = _ewa("drillingPermitsQueryAction.do", {"methodToCall": "search", "searchArgs.apiNoHndlr.inputValue": a})
    if "results" not in res:
        raise RuntimeError("the permit query answered without a result page")
    details = []
    for h in re.findall(r'href="(drillingPermitDetailAction\.do[^"]*\?[^"]+)"', res):   # a first request's links carry ;jsessionid=
        h = _html.unescape(h)
        if h not in details:
            details.append(h)
    permits = []
    for h in details[:4]:
        d = parse_permit(_ewa(h))
        if d.get("api") or d.get("status_no"):
            permits.append(d)
    out = {"api": a, "api10": api10(a), "permits": permits, "fetched": time.strftime("%Y-%m-%d"),
           "source": "RRC Drilling Permit (W-1) query, webapps2.rrc.texas.gov"}
    if not permits:
        # wells older than the online permit file (about 1976) carry no W-1 here; the wellbore query still names field and operator
        wb = _ewa("wellboreQueryAction.do", {"methodToCall": "search", "searchArgs.apiNoPrefixArg": a[:3], "searchArgs.apiNoSuffixArg": a[3:],
                                             "searchArgs.leaseTypeArg": "", "searchArgs.districtCodeArg": "None Selected",
                                             "searchArgs.wellTypeArg": "None Selected", "searchArgs.countyCodeArg": "None Selected",
                                             "searchArgs.scheduleTypeArg": "Both"})
        p = _Tables(); p.feed(wb)
        for t in p.tables:
            if t and t[0][:2] == ["API No.", "District"]:
                for r in t[1:]:
                    if len(r) >= 10 and re.sub(r"[^0-9]", "", r[0])[:8] == a:
                        out["wellbore"] = {"district": r[1], "lease_no": r[2], "lease": r[3], "well_no": r[4], "field": r[5],
                                           "operator": r[6], "county": r[7].title(), "on_schedule": r[8], "depth_ft": _num(r[9])}
                        break
    _write_cache("permits", key, out)
    return out


def well_summary(p: dict | None) -> dict:
    """One line per well from its permits: the latest completion, the fields and depths."""
    if not p:
        return {}
    ps = p.get("permits") or []
    if not ps:
        wb = p.get("wellbore") or {}
        return {"operator": wb.get("operator"), "lease": wb.get("lease"), "fields": [{"field": wb.get("field"), "depth_ft": wb.get("depth_ft"), "year": None}] if wb.get("field") else [],
                "profile": None, "total_depth_ft": wb.get("depth_ft"), "spud": None, "completed": None, "basis": "RRC wellbore query (no online W-1)"}
    ps = sorted(ps, key=lambda d: d.get("issued") or "", reverse=True)
    done = next((d for d in ps if d.get("completed_fields")), None)
    top = done or ps[0]
    depth = {f["field"]: f.get("completion_depth_ft") for d in ps for f in d.get("fields") or []}
    fields = []
    for cf in (done or {}).get("completed_fields") or []:
        fields.append({"field": cf["field"], "well_type": cf.get("well_type"), "completed": cf.get("completed"),
                       "year": int(cf["completed"][:4]) if cf.get("completed") else None, "depth_ft": depth.get(cf["field"])})
    if not fields:
        for f in top.get("fields") or []:
            fields.append({"field": f["field"], "well_type": f.get("well_type"), "completed": None, "year": None, "depth_ft": f.get("completion_depth_ft"), "permitted_only": True})
    return {"operator": top.get("operator"), "lease": top.get("lease"), "well_no": top.get("well_no"), "profile": top.get("profile"),
            "filing_purpose": top.get("filing_purpose"), "total_depth_ft": top.get("total_depth_ft"), "spud": top.get("spud"),
            "completed": max((f["completed"] for f in fields if f.get("completed")), default=None), "issued": top.get("issued"),
            "survey": top.get("survey"), "fields": fields, "attachments": top.get("attachments") or [], "permits": len(ps),
            "basis": "RRC W-1 permit and its completion information"}


# --------------------------------------------------------------- pay zones --
ZONES = [("SPRABERRY", "Spraberry"), ("WOLFCAMP", "Wolfcamp"), ("DEAN", "Dean"), ("STRAWN", "Strawn"), ("ATOKA", "Atoka"),
         ("MISSISSIPPIAN", "Mississippian"), ("MISS.", "Mississippian"), ("(MISS)", "Mississippian"), ("DEVONIAN", "Devonian"), ("FUSSELMAN", "Fusselman"), ("ELLENBURGER", "Ellenburger"), ("ELLENBERGER", "Ellenburger"),
         ("CLEAR FORK", "Clear Fork"), ("CLEARFORK", "Clear Fork"), ("SAN ANDRES", "San Andres"), ("CANYON", "Canyon"), ("CISCO", "Cisco"),
         ("PENN", "Pennsylvanian"), ("BONE SPRING", "Bone Spring"), ("EAGLE FORD", "Eagle Ford"), ("EAGLEFORD", "Eagle Ford"),
         ("AUSTIN CHALK", "Austin Chalk"), ("BUDA", "Buda"), ("EDWARDS", "Edwards"), ("OLMOS", "Olmos"), ("BARNETT", "Barnett"),
         ("WOODBINE", "Woodbine"), ("YATES", "Yates"), ("QUEEN", "Queen"), ("GRAYBURG", "Grayburg"), ("WICHITA", "Wichita-Albany"),
         ("TANNEHILL", "Tannehill"), ("CANYON SAND", "Canyon")]


def formation(field_name: str | None) -> str:
    """The reservoir an RRC field name points at: the word in its parentheses, or the field itself."""
    n = re.sub(r"\s+", " ", (field_name or "").upper().replace("PRIMARY FIELD", "")).strip()
    m = re.search(r"\(([^)]+)\)\s*$", n)
    core = m.group(1) if m else n
    if m and re.match(r"^(TREND AREA|TREND|AREA|SHALLOW|DEEP|UPPER|LOWER|CONSOLIDATED|\d.*)$", core):
        core = n[:m.start()].strip()
    for k, v in ZONES:
        if k in core:
            return v
    for k, v in ZONES:
        if k in n:
            return v
    return core.split(",")[0].title() or "Unnamed"


def pay_zones(county: str, apn: str, radius_mi: float = 2.0, fetch: bool = False) -> dict:
    """Wells on the tract and within the radius, by reservoir and completion year — RRC permit data, cached."""
    w = wells_around(county, apn, radius_mi)
    rows, missing, no_api = [], 0, 0
    for x in w.get("wells") or []:
        if not x.get("api"):
            no_api += 1                      # an old hole located without an API number has no permit to ask for
            continue
        p = permit(x["api"], fetch=fetch)
        if p is None:
            missing += 1
            continue
        s = well_summary(p)
        x2 = {**x, **{k: s.get(k) for k in ("operator", "lease", "well_no", "profile", "total_depth_ft", "spud", "completed", "fields", "issued", "attachments", "basis")}}
        x2["well_no"] = s.get("well_no") or x.get("well_no")
        rows.append(x2)
    zones: dict = {}
    for x in rows:
        for f in x.get("fields") or []:
            z = formation(f.get("field"))
            e = zones.setdefault(z, {"zone": z, "depths": [], "years": {}, "on_tract": 0, "offset": 0, "fields": set()})
            if f.get("depth_ft"):
                e["depths"].append(f["depth_ft"])
            yr = f.get("year") or (int(x["spud"][:4]) if x.get("spud") else None)
            if yr and not f.get("permitted_only"):
                e["years"][yr] = e["years"].get(yr, 0) + 1
            e["on_tract" if x["on_tract"] else "offset"] += 1
            e["fields"].add(f.get("field"))
    out = []
    for z in zones.values():
        d = sorted(z["depths"])
        q = (lambda f: d[min(len(d) - 1, int(f * (len(d) - 1) + 0.5))]) if d else (lambda f: None)
        # the middle half of the permitted completion depths: a permit's depth is sometimes the well's total
        # depth or a shallow placeholder, and the extremes say more about the paperwork than the reservoir
        out.append({"zone": z["zone"], "depth_min": q(0.25), "depth_max": q(0.75), "depth_median": q(0.5), "depth_n": len(d), "on_tract": z["on_tract"], "offset": z["offset"],
                    "years": z["years"], "fields": sorted(f for f in z["fields"] if f)})
    out.sort(key=lambda z: (z["depth_median"] or 1e9))
    years = sorted({y for z in out for y in z["years"]})
    return {"zones": out, "years": years, "wells": rows, "counts": w.get("counts"), "laterals": w.get("laterals"),
            "pipelines": w.get("pipelines"), "radius_mi": radius_mi, "wells_without_permit_data": missing, "wells_without_api": no_api,
            "located": len(w.get("wells") or []),
            "basis": ("A zone is the reservoir named in the RRC field the well was completed in (the word in the field name's "
                      "parentheses), at the completion depth its permit states; the year is the completion date the RRC records. "
                      "A regulatory field is not a log pick, and a completion is not a statement of what still produces."),
            "source": "RRC public map service (locations) and Drilling Permit (W-1) query (operator, fields, depths, dates)"}


def warm(county: str, apn: str, radius_mi: float = 2.0, verbose: bool = True) -> dict:
    """Fetch every permit the pay-zone view needs, politely, and report what came back."""
    w = wells_around(county, apn, radius_mi)
    todo = [x for x in w.get("wells") or [] if x.get("api")]
    todo.sort(key=lambda x: (not x["on_tract"], x["dist_m"]))
    got = 0
    for i, x in enumerate(todo):
        if permit(x["api"], fetch=False) is not None:
            got += 1; continue
        try:
            p = permit(x["api"])
            got += 1
            if verbose:
                s = well_summary(p)
                print(f"  {i + 1}/{len(todo)} {x['api10']} {'ON ' if x['on_tract'] else '   '} {s.get('operator') or '—'} | "
                      f"{', '.join(f['field'] for f in s.get('fields') or []) or '—'}", flush=True)
        except Exception as e:                                          # noqa: BLE001
            print(f"  {x['api10']}: {e}", flush=True)
    return {"wells": len(todo), "with_permit_data": got}


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("warm"); p.add_argument("--county", required=True); p.add_argument("--apn", required=True); p.add_argument("--radius-mi", type=float, default=2.0)
    p = sub.add_parser("surveys"); p.add_argument("--county", required=True); p.add_argument("--abstract"); p.add_argument("--survey"); p.add_argument("--block"); p.add_argument("--section")
    p = sub.add_parser("on"); p.add_argument("--county", required=True); p.add_argument("--apn", required=True)
    p = sub.add_parser("snapshot"); p.add_argument("--county", required=True); p.add_argument("--apn", required=True); p.add_argument("--radius-mi", type=float, default=2.0)
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "snapshot":
        # the public record behind a tract's land-desk view, small enough to keep: surveys, wells, permits' fields
        sv = surveys_on(a.county, a.apn)
        z = pay_zones(a.county, a.apn, a.radius_mi)
        keep = ("api10", "status", "state", "on_tract", "dist_m", "operator", "lease", "well_no", "profile", "total_depth_ft", "spud", "completed", "fields")
        out = {"county": a.county, "apn": a.apn, "as_of": time.strftime("%Y-%m-%d"),
               "surveys": [{k: v for k, v in x.items() if k != "rings"} for x in sv.get("surveys") or []],
               "counts": z["counts"], "located": z["located"], "wells_without_permit_data": z["wells_without_permit_data"],
               "zones": z["zones"], "wells": [{k: w.get(k) for k in keep} for w in z["wells"]],
               "basis": z["basis"], "source": z["source"]}
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w") as fh:
            json.dump(out, fh, indent=1)
        print(f"{len(out['wells'])} wells, {len(out['zones'])} zones -> {a.out}")
        return
    if a.cmd == "warm":
        print(warm(a.county, a.apn, a.radius_mi))
    elif a.cmd == "surveys":
        r = survey_search(a.county, a.abstract, a.survey, a.block, a.section)
        for s in r["surveys"]:
            print(s["label"], s.get("acres"))
    elif a.cmd == "on":
        r = surveys_on(a.county, a.apn)
        for s in r["surveys"]:
            print(survey_label(s), s["tract_acres_in"], s["share_of_tract"], s["named_by_district"])


if __name__ == "__main__":
    main()
