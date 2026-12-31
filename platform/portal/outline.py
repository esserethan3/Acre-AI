"""
outline — one parcel's polygon, on demand, from TxGIO's statewide layer.

The engine reads centroids and acreage; the outline is the one thing the
site page could not draw. TxGIO serves the most recent StratMap land
parcels (the 2025 rolls) as a map service whose identify operation answers
a point with the polygon under it, so a site's outline is one request at
its centroid. The record that comes back carries the owner's name and
addresses; only the id, the areas, the tax year, the source district and
the rings are kept, cached per parcel under ACRE_OUTLINES
(cad_local/outlines; never in git).

A county file holds the outline of its large tracts itself, since 2026-12-30
(stratmap_convert.py). Where the service does not answer, or answers with a
polygon that nothing ties to the account, that one is kept: a neighbour's
outline is no ground to measure this tract on.

With an outline the page can say two things the circle could not: the GIS
area of the drawn polygon against the roll's acreage (and the district's
own legal area, which disagrees more often than one would think), and how
many mapped building footprints fall inside the outline itself.
"""
from __future__ import annotations
import json, math, os, re, ssl, time, urllib.parse, urllib.request

HOST = "feature.geographic.texas.gov"
IDENTIFY = f"https://{HOST}/arcgis/rest/services/Parcels/stratmap_land_parcels_48_most_recent/MapServer/identify"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUTLINES = os.environ.get("ACRE_OUTLINES") or os.path.join(ROOT, "cad_local", "outlines")
PARTS = os.path.join(ROOT, "data", "buildings", "parts")
CA = "/root/.ccr/ca-bundle.crt"
KEEP = ("PROP_ID", "GIS_AREA", "LEGAL_AREA", "TAX_YEAR", "SOURCE", "COUNTY")
SQM_PER_ACRE = 4046.8564224


def _digits(s) -> str:
    return re.sub(r"[^0-9]", "", str(s or ""))


def _is_account(result: dict, want: str) -> bool:
    """The polygon carries the account's number: as its PROP_ID, or as its GEO_ID, which is the number some
    districts (Gillespie's "A0511-0023-000000-00") key their roll by."""
    a = result.get("attributes") or {}
    return bool(want) and want in (_digits(a.get("PROP_ID")), _digits(a.get("GEO_ID")))


def identify(lon: float, lat: float) -> list[dict]:
    """The parcels under the point, attributes and rings, straight from the service."""
    d = 0.002
    q = {"f": "json", "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "sr": 4326, "layers": "all:0", "tolerance": 1,
         "mapExtent": f"{lon - d},{lat - d},{lon + d},{lat + d}", "imageDisplay": "400,400,96", "returnGeometry": "true"}
    ctx = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)
    req = urllib.request.Request(IDENTIFY + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "acre-outline"})
    with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
        return json.load(r).get("results") or []


def identify_envelope(x0: float, y0: float, x1: float, y1: float) -> list[dict]:
    """Every parcel the service holds inside the envelope — attributes and
    rings — capped by the service at 2,000; the caller tiles finer when the
    cap is hit."""
    q = {"f": "json", "geometry": f"{x0},{y0},{x1},{y1}", "geometryType": "esriGeometryEnvelope", "sr": 4326, "layers": "all:0", "tolerance": 0,
         "mapExtent": f"{x0},{y0},{x1},{y1}", "imageDisplay": "400,400,96", "returnGeometry": "true"}
    ctx = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)
    req = urllib.request.Request(IDENTIFY + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "acre-outline"})
    last: Exception | None = None
    for attempt in range(4):                                 # the service resets a burst of envelopes now and then; back off and ask again
        try:
            with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
                return json.load(r).get("results") or []
        except Exception as e:                               # noqa: BLE001 — any transport or JSON fault is one more try
            last = e
            time.sleep(0.6 * 2 ** attempt)
    raise RuntimeError(f"identify failed after four tries: {last}")


IDENTIFY_CAP = 2000
NEAR_DEG = 0.03                                             # about two miles each way round the roll's point


def polygons_in(x0: float, y0: float, x1: float, y1: float, depth: int = 0) -> list[dict]:
    """The parcels in the box, tiled finer wherever the service's cap of
    2,000 answers is hit, so a five-mile search comes back whole."""
    res = identify_envelope(x0, y0, x1, y1)
    if len(res) < IDENTIFY_CAP or depth >= 6:
        return res
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    out = []
    for bx0, by0, bx1, by1 in ((x0, y0, mx, my), (mx, y0, x1, my), (x0, my, mx, y1), (mx, my, x1, y1)):
        out.extend(polygons_in(bx0, by0, bx1, by1, depth + 1))
    seen, uniq = set(), []
    for r in out:
        k = (r.get("attributes") or {}).get("objectid")
        if k in seen:
            continue
        seen.add(k); uniq.append(r)
    return uniq


def pick(results: list[dict], apn: str, lon: float, lat: float) -> dict | None:
    """The result whose id matches the account by its digits; else the one
    whose rings hold the centroid; the owner fields never leave here."""
    want = _digits(apn)
    ranked = sorted(results, key=lambda x: 0 if _is_account(x, want) else 1)
    for x in ranked:
        rings = (x.get("geometry") or {}).get("rings") or []
        if not rings:
            continue
        a = x.get("attributes") or {}
        matched = _is_account(x, want)
        if not matched and not inside(rings, lon, lat):
            continue
        gis = _num(a.get("GIS_AREA")); legal = _num(a.get("LEGAL_AREA"))
        return {"prop_id": str(a.get("PROP_ID") or "").strip(), "matched": matched, "gis_acres": gis, "legal_acres": legal, "drawn_acres": drawn_acres(rings),
                "tax_year": str(a.get("TAX_YEAR") or "").strip(), "source": str(a.get("SOURCE") or "").strip().title(),
                "rings": [[[float(c[0]), float(c[1])] for c in ring] for ring in rings], "vertices": sum(len(r) for r in rings)}
    return None


def drawn_acres(rings) -> float | None:
    """The polygon's own geodesic area in acres — measured here, because the
    service truncates its GIS_AREA field to sixteen characters and a large
    tract's comes back as '1.76375995002e'. The service's rings say by their
    winding what they are: an outer ring runs clockwise and a hole counter-
    clockwise, so a parcel in several pieces adds each piece and takes out each
    hole (the first ring is not the only outer one)."""
    try:
        from pyproj import Geod
    except ImportError:
        return None
    g = Geod(ellps="WGS84"); total = 0.0
    for ring in rings:
        if len(ring) < 4:
            continue
        area, _ = g.polygon_area_perimeter([c[0] for c in ring], [c[1] for c in ring])
        total -= area                                   # pyproj's area is positive counter-clockwise: an outer ring adds, a hole takes out
    total = abs(total)                                  # a source that winds the other way round still has its pieces and holes apart
    return round(total / SQM_PER_ACRE, 2) if total > 0 else None


def _num(v):
    try:
        f = float(str(v).strip())
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def inside(rings, lon: float, lat: float) -> bool:
    """Whether a point lies on a polygon, in whichever of its pieces (even-odd over every ring)."""
    from landingest import _inside_any
    return _inside_any(lon, lat, [rings])


def bbox(rings) -> tuple[float, float, float, float]:
    xs = [c[0] for r in rings for c in r]; ys = [c[1] for r in rings for c in r]
    return (min(xs), min(ys), max(xs), max(ys))


def paths(county: str, apn: str, root: str | None = None) -> str:
    safe = lambda s: "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(s))[:80]
    return os.path.join(root or OUTLINES, safe(county), safe(apn) + ".json")


def cached(county: str, apn: str, root: str | None = None) -> dict | None:
    p = paths(county, apn, root)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            o = json.load(fh)
        if o and o.get("rings"):                            # an outline cached before the pieces were added up is read right
            o["drawn_acres"] = drawn_acres(o["rings"])
        return o
    return None


ON_FILE = "the county file"                                  # the source of an outline that the parcel's record holds


def of_record(rec: dict) -> dict | None:
    """The outline that a county file holds for a large tract, in the form of a fetched one: the State's drawing that
    the record's own acres were measured on, its corners thinned to two metres (stratmap_convert.py)."""
    from landingest import outline_rings
    rings = outline_rings(rec)
    if not rings:
        return None
    return {"prop_id": str(rec.get("apn") or ""), "matched": True, "gis_acres": rec.get("parcel.gross_acres"),
            "legal_acres": rec.get("parcel.legal_acres"), "drawn_acres": drawn_acres(rings), "tax_year": "",
            "source": ON_FILE, "rings": rings, "vertices": sum(len(r) for r in rings)}


def fetch(county: str, apn: str, lon: float, lat: float, root: str | None = None,
          rec: dict | None = None) -> dict | None:
    """The cached outline, fetched if it is not there; None when the service
    has no polygon there or is out of reach — 'no outline', never an error.
    `rec`, the parcel's record, may hold the tract's own outline: it stands in
    for a polygon that the service does not give, or that is not this tract's."""
    hit = cached(county, apn, root)
    if hit:
        return hit
    own, o = of_record(rec or {}), None
    try:
        res = identify(lon, lat)
        if not own and not any(_is_account(x, _digits(apn)) for x in res):
            # The roll's point can fall outside the tract (a ranch drawn round a neighbour, a centroid off a long
            # strip): look a little wider for the polygon that carries the account's own number before settling
            # for the one under the point.
            try:
                near = [x for x in identify_envelope(lon - NEAR_DEG, lat - NEAR_DEG, lon + NEAR_DEG, lat + NEAR_DEG) if _is_account(x, _digits(apn))]
            except Exception:
                near = []
            res = near + res
        o = pick(res, apn, lon, lat)
    except Exception:                                       # out of reach: the tract's own, or none
        pass
    if own and not (o and confirmed(o, own["gis_acres"])):
        o = own
    if not o:
        return None
    o["fetched"] = time.strftime("%Y-%m-%d")
    o["footprints"] = footprints_inside(o["rings"])
    p = paths(county, apn, root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(o, fh)
    os.replace(tmp, p)
    return o


def footprints_inside(rings, parts: str | None = None) -> dict | None:
    """Overture footprints (build_buildings' parts) whose centroid lies inside
    the outline: count, area summed, the largest. None when the parts are
    not on this host."""
    parts = parts or PARTS
    if not os.path.isdir(parts) or not any(f.endswith(".parquet") for f in os.listdir(parts)):
        return None
    try:
        import duckdb
        from landingest import outline_pieces
        from shapely.geometry import Point, Polygon
    except ImportError:
        return None
    x0, y0, x1, y1 = bbox(rings)
    rows = duckdb.sql(f"SELECT lon, lat, area_m2 FROM read_parquet('{parts}/*.parquet') WHERE lon BETWEEN {x0} AND {x1} AND lat BETWEEN {y0} AND {y1} AND area_m2 >= 10 AND isfinite(area_m2)").fetchall()
    polys = [p if p.is_valid else p.buffer(0) for p in (Polygon(q[0], q[1:]) for q in outline_pieces({"rings": rings}))]
    areas = [a for lon, lat, a in rows if any(p.contains(Point(lon, lat)) for p in polys)]
    return {"count": len(areas), "footprint_m2": round(sum(areas)), "largest_m2": round(max(areas)) if areas else 0}


def confirmed(o: dict, roll_acres) -> str | None:
    """How we know the polygon is THIS parcel's — "id", "area", or None.

    The id test is the obvious one, and it is the one that fails silently.
    It compares the digits of the layer's PROP_ID against the account, but
    only some districts publish the account there: Bexar publishes a
    six-digit internal id, so the comparison is False on all 703,258 of its
    parcels and the caveat it used to raise was noise on every one of them.
    A warning that fires on everything is read as decoration.

    The area test is narrower and much stronger. parcel.gross_acres is this
    polygon's own measure: stratmap_convert takes it from the outline's points,
    and in a county file made before 2026-12-28 it is the layer's GIS_AREA to
    the last bit. The polygon that came back under another number is the one
    that the parcel's own point lies in; where its acres are the parcel's as
    well, to one part in ten thousand, it is the very drawing the parcel was
    read from and not a neighbour's. It is sufficient, not necessary: a tract
    drawn anew between two editions fails it, and so does an older file of the
    51 counties published in Web Mercator, which carries a cos^2(latitude)
    correction. A miss here proves nothing either way.
    """
    if o.get("matched"):
        return "id"
    if not isinstance(roll_acres, (int, float)) or roll_acres <= 0:
        return None
    from landingest import outline_acres
    drawn, gis = outline_acres(o.get("rings") or []), o.get("gis_acres")
    if drawn is not None and abs(drawn - roll_acres) <= 1e-4 * roll_acres:
        return "area"
    if gis is not None and abs(gis - roll_acres) <= 1e-9 * max(1.0, roll_acres):
        return "area"
    return None


def own(o: dict | None, rec: dict) -> dict:
    """The fields that hand a held outline to the rows that measure from the tract's own line (propertyline.py), where
    its number or its acres tie it to this account; a neighbour's polygon is no line of this tract's."""
    if not o or not o.get("rings") or not confirmed(o, rec.get("parcel.gross_acres")):
        return {}
    return {"geometry.rings": o["rings"], "geometry.rings_year": o.get("tax_year") or None}


def facts(o: dict, roll_acres) -> list:
    """What the outline says, in the engine's voice.

    THE ACREAGE CROSS-CHECK IS AGAINST LEGAL_AREA, NOT THE ROLL. Comparing
    the drawn polygon against parcel.gross_acres was circular — gross_acres
    is this polygon's own measure, so the test compared the
    shape to itself and could never fire, on any parcel in the state. The
    district's LEGAL_AREA is the one acreage on the record that was not
    derived from these rings: the district takes it from the recorded
    description. Where the two disagree the roll and the map disagree, which
    is worth a sentence every time, not only past a threshold. The sentence
    says "the roll", never "the deed": no deed is read here.
    """
    out = []
    if not o:
        return out
    ga = o.get("drawn_acres") if o.get("drawn_acres") is not None else o.get("gis_acres")
    la = o.get("legal_acres")
    src = " ".join(f"TxGIO StratMap {o.get('tax_year') or ''} from {o.get('source') or 'the district'}".split())
    if ga is not None:
        out.append(f"the drawn outline measures {ga:,.1f} acres ({src}, {o.get('vertices', 0)} vertices)")
        if la is not None and ga:
            gap = (la - ga) / ga * 100.0
            if abs(gap) < 1.0:
                out.append(f"the district's legal area is {la:,.1f} acres — the roll's acreage and the drawn outline agree (the roll's figure; no deed was read)")
            else:
                out.append(f"the district's legal area is {la:,.1f} acres, {abs(gap):,.0f}% "
                           f"{'above' if gap > 0 else 'below'} the drawn outline — the roll's acreage and the map "
                           f"disagree; a survey settles which acreage you are buying")
    fp = o.get("footprints")
    if fp:
        if fp["count"]:
            out.append(f"{fp['count']:,} mapped building footprint{'s' if fp['count'] != 1 else ''} inside the outline itself, {fp['footprint_m2'] * 10.7639:,.0f} sq ft in all, the largest {fp['largest_m2'] * 10.7639:,.0f} sq ft (Overture)")
        else:
            out.append("no mapped building footprint inside the outline itself (Overture)")
    how = confirmed(o, roll_acres)
    if how == "area":
        out.append("the outline is the record the parcel's own acreage was read from, so it is this tract, "
                   "not a neighbour's — the district publishes an internal id here, not the account number")
    elif how is None:
        out.append("the outline is the polygon the centroid falls inside; neither its id nor its area ties it "
                   "to this account, so it may be a neighbour's or a re-platted tract")
    return out
