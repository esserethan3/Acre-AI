#!/usr/bin/env python3
"""
landingest — the connector layer.

The scoring engine (landspec + landscore) already grades a fully specified
Parcel. What it does NOT do is FIND a parcel's attributes. That is this file's
job: turn a ParcelRef (a county plus an APN or address) into a populated
Parcel + Ownership + LocationInputs, carrying per-field provenance and
confidence, by asking a set of CONNECTORS.

Design rules, carried straight from the spec's discipline:

  1. A field no connector can fill stays None. None means UNKNOWN, and unknown
     must lower confidence downstream — never quietly score as a value. This is
     the unpolled-feed lesson, enforced at the front door.
  2. Every filled field carries provenance: which connector, which source,
     as-of, and a confidence. The scorecard is only as trustworthy as this.
  3. Connectors are DECLARED before they are built. A connector whose source is
     a real feed we have not wired yet reports available() == False and raises
     NotImplementedError naming its source. That is more honest than a
     fabricated number, and it makes the backlog executable: the connectors
     that still need building are exactly the ones that are not yet available.

Run:  python3 landingest.py        # shows the connector registry + coverage
"""

from __future__ import annotations
import json, math, os, re, ssl, time
from dataclasses import dataclass, fields as dc_fields
from datetime import date
from typing import Any
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler, HTTPSHandler, Request, getproxies
from urllib.error import URLError, HTTPError

from landspec import Parcel, Ownership
from landlocation import LocationInputs, JOB_CENTERS

_CA = "/root/.ccr/ca-bundle.crt"


def _http_get_json(url: str, params: dict, timeout: int = 45, retries: int = 2) -> dict | None:
    """GET JSON through the environment proxy. None on any failure — the caller
    treats None as 'connector could not resolve', never as an empty result.

    Retries with backoff. A dropped request and a genuinely unknown answer are
    different things that both arrive here as None, and the difference matters:
    over the Kingsland run, timeouts silently cost parcels their slope readings
    entirely. Retrying separates 'the network blinked' from 'the source has
    nothing', without papering over a source that is really down.

    The backoff earns its keep on batch runs. A single immediate retry still
    lost 2 of 23 parcels, because an instant retry lands inside the same
    rate-limit window that caused the first failure; both recovered fine when
    asked again a moment later."""
    try:
        ctx = ssl.create_default_context(cafile=_CA)
    except Exception:
        ctx = ssl.create_default_context()
    opener = build_opener(ProxyHandler(getproxies()), HTTPSHandler(context=ctx))
    full = url + "?" + urlencode(params)
    for attempt in range(retries + 1):
        try:
            with opener.open(Request(full, headers={"User-Agent": "landingest/1.0"}),
                             timeout=timeout) as r:
                if r.getcode() != 200:
                    return None                 # a real answer we don't like — don't retry
                return json.loads(r.read().decode("utf-8", "replace"))
        except (URLError, HTTPError, TimeoutError, OSError, ValueError):
            if attempt >= retries:
                return None
            time.sleep(min(30.0, 0.6 * (2 ** attempt)))    # 0.6 s, 1.2, 2.4 ... capped at 30 s
    return None


def _inside_any(px: float, py: float, polygons: list) -> bool:
    """Even-odd point-in-polygon across each feature's rings (holes handled)."""
    for rings in polygons:
        inside = False
        for ring in rings:
            n = len(ring)
            if n < 3:
                continue
            j = n - 1
            for i in range(n):
                xi, yi = ring[i][0], ring[i][1]
                xj, yj = ring[j][0], ring[j][1]
                if ((yi > py) != (yj > py)) and \
                   (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi):
                    inside = not inside
                j = i
        if inside:
            return True
    return False


def _ring_bbox(rings: list) -> tuple[float, float, float, float]:
    xs = [p[0] for ring in rings for p in ring]
    ys = [p[1] for ring in rings for p in ring]
    return min(xs), min(ys), max(xs), max(ys)


# ---- StratMap projections, per county ---------------------------------------
# StratMap does not publish every county in the same coordinate system. 51 of
# Texas's 253 counties arrive in WEB MERCATOR (EPSG:3857) — metres — while the
# rest are WGS84 degrees, and the converter took whatever the shapefile held.
#
# It fails silently and everywhere: a Mercator "latitude" of 3,334,134 is not
# rejected by anything, the value screen's 0.02-degree neighbourhood grid
# becomes meaningless, and every spatial pass reports nothing found rather than
# an error. Karnes and DeWitt — core Eagle Ford — were both affected.
#
# Detected by RANGE rather than by reading the .prj, because the range test is
# what actually matters: no Texas parcel has a latitude of three million,
# whatever a projection file claims. Verified against known county bounds:
# Karnes reprojects to lon -98.18..-97.58, lat 28.67..29.22.
TX_LAT = (25.0, 37.0)
TX_LON = (-107.0, -93.0)
_MERC_R = 6378137.0


def looks_projected(lon: float | None, lat: float | None) -> bool:
    """True when a coordinate pair cannot possibly be Texas degrees."""
    if lon is None or lat is None:
        return False
    return not (TX_LAT[0] < lat < TX_LAT[1] and TX_LON[0] < lon < TX_LON[1])


def merc_to_wgs84(x: float, y: float) -> tuple[float, float]:
    """Web Mercator metres -> (lon, lat) degrees."""
    return (x / _MERC_R * 180.0 / math.pi,
            (2.0 * math.atan(math.exp(y / _MERC_R)) - math.pi / 2.0) * 180.0 / math.pi)


def normalise_lonlat(lon: float | None, lat: float | None) -> tuple:
    """(lon, lat) in degrees, reprojecting from Web Mercator when the values
    cannot be degrees. Returns the input untouched when it already looks like
    Texas, and (None, None) when reprojection still does not — refusing rather
    than passing on a coordinate nothing can use."""
    if lon is None or lat is None:
        return lon, lat
    if not looks_projected(lon, lat):
        return lon, lat
    try:
        nlon, nlat = merc_to_wgs84(lon, lat)
    except (OverflowError, ValueError):
        return None, None
    return (nlon, nlat) if not looks_projected(nlon, nlat) else (None, None)


# ---- StratMap acreage, per county ------------------------------------------
# StratMap publishes GIS_AREA/LEGAL_AREA as acres and both loaders take it at
# face value. For TRAVIS that field is wrong by a constant, and the constant
# names the mistake: 43560 / 4046.8564 = 10.7639, square feet per acre over
# square METRES per acre. An area measured in ft^2 was divided by the metric
# constant somewhere upstream, so every Travis parcel reads 10.76x too large.
#
# Measured, not inferred. Against Travis County's own tcad_acres on 1,106
# leads: median ratio 10.7661 against a constant of 10.7639 — 0.02% apart —
# with p25-p75 spanning 10.752 to 10.779. Independently, parcel geometry pulled
# from the county service agrees with tcad_acres to 1.003x while disagreeing
# with the stored acreage by the same 10.76x. And the county-level tell: Travis
# is the most urban county in the set and its median parcel read 2.233 acres
# against Williamson's 0.187 and Hays's 0.236. 2.233 / 10.7639 = 0.207.
#
# The correction lives here, once, because both loaders need it and a second
# copy would eventually disagree with the first about which counties are
# affected. Every other county was checked and none shows the defect.
# Counties whose StratMap GIS_AREA is in SQUARE FEET rather than acres, off by
# exactly ft²/m² = 10.7639. Travis was found first and was assumed to be alone
# for months; it is not. Each of these was MEASURED against its own shapefile
# geometry by `bulk/acreage_audit.py --probe`, which compares the published
# figure to the area the polygon encloses parcel by parcel — a constant ratio
# across hundreds of parcels of every size is a unit error, and the constant
# names which one. Do not add a county here without running that probe.
#
#   Travis   10.7297     Hansford 10.7710     Motley   10.7664
#   Hemphill 10.7409     Randall  10.7400     Potter   10.7400
#   Panola   10.7353     Harris   10.7274
#
# (The measured ratios sit a few thousandths below the constant because the
# reference shoelace uses a spherical metre-per-degree; the defect is the
# constant, not the residue.)
_FT2_PER_ACRE_OVER_M2 = 43560.0 / 4046.8564224
STRATMAP_ACRE_FIX = {c: _FT2_PER_ACRE_OVER_M2 for c in (
    "Travis", "Hansford", "Motley", "Hemphill", "Randall", "Potter",
    "Panola", "Harris")}


def stratmap_acres(county: str, raw: float | None) -> float | None:
    """The stated acreage as acres, correcting a county whose source field is
    in the wrong unit. Returns None unchanged so absence stays absence.

    FOR COUNTY FILES WRITTEN BEFORE 2026-12-28 (bulk/acres_repair.py): the
    converter measures each outline since then (outline_acres) and takes no
    acreage from GIS_AREA. The State's 2026 files hold square metres, square
    feet or the Mercator plane's own acres in other counties than these eight,
    and under a label that says otherwise: a table of counties is out of date
    with the next edition."""
    if raw is None:
        return None
    k = STRATMAP_ACRE_FIX.get(county)
    return round(raw / k, 3) if k else raw


# The ellipsoid of NAD 83 (GRS 80), on which the State's outlines are drawn.
_AXIS_M, _E2 = 6_378_137.0, 0.00669438002290
_E = math.sqrt(_E2)
SQM_PER_ACRE = 4046.8564224


def equal_area(lon: float, lat: float) -> tuple[float, float]:
    """A place on the ellipsoid's cylindrical equal-area plane, in metres. An
    area there is the ground's own, at any latitude and over any length."""
    s = math.sin(math.radians(lat))
    return (_AXIS_M * math.radians(lon),
            _AXIS_M * (1 - _E2) / 2 * (s / (1 - _E2 * s * s) + math.atanh(_E * s) / _E))


def outline_acres(rings) -> float | None:
    """The acres that an outline encloses: `rings` of (x, y), in degrees or on
    the Web Mercator plane, as a shapefile draws them: one after another, a hole
    the other way round than the land, so that the parts add up and the holes
    come off. None where there is nothing to measure or a corner is no place in
    Texas.

    WHY IT IS MEASURED. The State's files carry the figure as GIS_AREA, and it
    says what it should in 220 of 253 counties of the 2026 edition. In the
    others it is empty or wreckage (Dallas, Harris, Tarrant), or holds square
    feet, square metres or Mercator acres under another unit's name. Where it
    is right the two agree to a few parts in ten thousand.

    A hole drawn the same way round as its land would be added, not taken off.
    None of the 2026 edition's 163,990 outlines of several rings is, by which
    ring lies in which (one, of over 400 parts, was not looked at)."""
    total = 0.0
    for ring in rings:
        plane = []
        for x, y in ring:
            lon, lat = normalise_lonlat(x, y)
            if lon is None or lat is None:
                return None
            plane.append(equal_area(lon, lat))
        for (x1, y1), (x2, y2) in zip(plane, plane[1:]):     # from the ring's first corner, so no figure is large
            total += (x1 - plane[0][0]) * (y2 - plane[0][1]) - (x2 - plane[0][0]) * (y1 - plane[0][1])
    return round(abs(total) / 2 / SQM_PER_ACRE, 6) or None


def shape_rings(shape) -> list:
    """The rings of a shapefile's record, as (x, y) in the file's own plane."""
    points = shape.points
    ends = [*shape.parts, len(points)]
    return [[(p[0], p[1]) for p in points[a:b]] for a, b in zip(ends, ends[1:])]


def outline_rings(rec: dict) -> list:
    """Every ring of the outline that a county file holds for a tract, in one list: those of `rings`, then those of
    `parcel.part_rings`, where a tract is drawn in several shapes (large_tracts.py). A place lies on the tract where an
    odd number of them goes round it."""
    return [ring for rings in (rec.get("rings"), *(rec.get("parcel.part_rings") or ())) for ring in rings or ()]


def ring_size(ring: list) -> float:
    """What a ring encloses, in square degrees."""
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def _within(ring: list) -> tuple:
    """A place inside a ring that encloses something: the middle of its widest stretch, about halfway up."""
    ys = sorted({p[1] for p in ring})
    y = (ys[len(ys) // 2 - 1] + ys[len(ys) // 2]) / 2
    xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                for a, b in zip(ring, ring[1:] + ring[:1]) if (a[1] > y) != (b[1] > y))
    west, east = max(zip(xs[::2], xs[1::2]), key=lambda s: s[1] - s[0])
    return (west + east) / 2, y


def outline_pieces(rec: dict) -> list:
    """The same outline as polygons, [[the ring round the land, a ring round each hole, ...], ...], the largest first.
    A ring that lies in another one is a hole in it, and one that lies in a hole is land again."""
    rings = sorted((r for r in outline_rings(rec) if ring_size(r) > 0), key=ring_size, reverse=True)
    pieces, around = [], []                                  # around: each ring so far, and the piece that it opens
    for ring in rings:
        x, y = _within(ring) if around else (0, 0)
        of = next((piece for other, piece in reversed(around) if _inside_any(x, y, [[other]])), None)
        if of:
            of.append(ring)                                  # the smallest ring round this one has land in it
        else:
            pieces.append([ring])
        around.append((ring, None if of else pieces[-1]))
    return pieces


def outline_geometry(rec: dict) -> dict | None:
    """The same outline as GeoJSON: a polygon, or several; None where the record holds none."""
    pieces = outline_pieces(rec)
    if len(pieces) > 1:
        return {"type": "MultiPolygon", "coordinates": pieces}
    return {"type": "Polygon", "coordinates": pieces[0]} if pieces else None


def shapefiles(names) -> list[str]:
    """The shapefiles among an archive's `names`, without their endings, in one
    order. A county can be filed in several: Harris is, east and west, and read
    by the first of them it was short of 1,004,444 of its 1,546,774 rows. One
    without its table is none, nor is a Mac's shadow of one ("__MACOSX/._…")."""
    held = set(names)
    return sorted(n[:-4] for n in held if n.endswith(".shp") and {n[:-4] + ".shx", n[:-4] + ".dbf"} <= held
                  and "/._" not in "/" + n)


def unit_acres(area: float, unit) -> float:
    """An area in acres, by the unit that its file names beside it. Without one it is taken for acres: every recorded
    acreage of the State's 2026 files that names a unit is in acres."""
    u = str(unit or "").strip().lower()
    if u.startswith("sq") and "met" in u:                      # "SQUARE METER", read as square feet until 2026-12-28
        return area / SQM_PER_ACRE
    return area / 43560.0 if u.startswith("sq") or u in ("sf", "ft2") else area


def money(v) -> float:
    """A value as the roll files it, 0 where there is none: Bexar's are text,
    "$1,234.00", and so are the market values of some twenty other counties."""
    try:
        value = float(str(v or 0).replace("$", "").replace(",", ""))
    except ValueError:
        return 0.0
    return value if 0 < value < math.inf else 0.0


def _points_in_parcel(rings: list, ladder=(9, 17, 33), want: int = 12) -> list[tuple]:
    """Sample points that actually fall INSIDE the parcel polygon.

    The box it replaces is a square of the parcel's area centred on the
    centroid — fine for a chunky tract, wrong for a thin one. A 40 m x 400 m
    waterfront lot gets sampled over a 126 m square: 3.2x too wide, reaching
    43 m past each side line onto the neighbours, the road, or open water.

    What it actually changes, measured against the live layers on the Kingsland
    parcels rather than assumed:

      FLOOD — a modest, well-behaved shift: mean SFHA 0.750 -> 0.704, and the
        count failing the terminal FLOODPLAIN_DOMINANT gate was 17 either way.
        Individual parcels move a lot (0.506 -> 0.196 on a 12-acre tract), but
        the lots reading 100% still read 100%. Those shoreline lots really are
        in the floodplain — flood share correlating with lot size was a fact
        about Lake LBJ, not an artifact of the box, which is what we assumed
        going in and what the A/B disproved.
      SLOPE — moves in BOTH directions, which is the honest expectation: the
        clip samples different ground, sometimes the parcel's own steeper bank
        (7.2 -> 10.2), sometimes without the neighbouring bluff the box was
        reading (11.1 -> 7.0). Do not attribute a one-directional slope drop to
        this change; the large systematic fall came from the separate
        returnFirstValueOnly fix in UsgsSlopeConnector, and an early A/B run
        that appeared to show clipping halving slope was contaminated by it.

    The grid steps up until enough points land inside, because a thin polygon
    can miss a coarse grid entirely. Returns [] if even the finest grid can't
    find `want` points — the caller then falls back to the box and says so in
    its provenance rather than reporting a confident wrong number."""
    xmin, ymin, xmax, ymax = _ring_bbox(rings)
    pts: list[tuple] = []
    for n in ladder:
        pts = [(px, py)
               for a in range(n) for b in range(n)
               for px in (xmin + (xmax - xmin) * (a + 0.5) / n,)
               for py in (ymin + (ymax - ymin) * (b + 0.5) / n,)
               if _inside_any(px, py, [rings])]
        if len(pts) >= want:
            return pts
    return pts if len(pts) >= 4 else []


def _ring_area_m2(rings: list, lat: float) -> float:
    """Shoelace area of the parcel polygon in square metres.

    Signed per ring and summed before taking the absolute value, so a hole
    (wound the opposite way) subtracts instead of adding.

    Worth having rather than trusting the stated acreage: Kingsland parcel
    14751 reports 0.271 acres while its own rings span 2.8 km. Sampling the
    geometry but dividing by the stated area mixes two sources that disagree,
    and that mismatch alone reported a 46% slope on a lakeside lot."""
    mlat = 111320.0
    mlon = 111320.0 * max(math.cos(math.radians(lat)), 0.1)
    total = 0.0
    for ring in rings:
        if len(ring) < 3:
            continue
        s = 0.0
        for i in range(len(ring)):
            x1, y1 = ring[i][0] * mlon, ring[i][1] * mlat
            x2, y2 = ring[(i + 1) % len(ring)][0] * mlon, ring[(i + 1) % len(ring)][1] * mlat
            s += x1 * y2 - x2 * y1
        total += s / 2.0
    return abs(total)


def _rings_of(ref: "ParcelRef") -> list | None:
    """The parcel polygon if we have one. Accepts Esri rings and GeoJSON Polygon
    coordinates — both are a list of rings of [lon, lat] — so a connector does
    not care which viewer the geometry came from."""
    r = getattr(ref, "rings", None)
    if not r or not isinstance(r, list) or not r[0]:
        return None
    return r




# ----------------------------------------------------------------- licenses ---
# Provenance already answers "where did this come from" and "how much do we
# trust it". It does not answer "what are we allowed to DO with it" — and that
# is the question a data vendor's agreement asks. A value whose license we
# cannot name is a value we can neither safely export nor provably purge, so
# every connector declares one and the default fails CLOSED.
#
# This buys three concrete things:
#   purge on termination — select the fields a contract says to destroy, drop
#                          them, and leave public-source data untouched.
#   export gating        — redact restricted attribute VALUES from a delivered
#                          export while keeping the derived score, which is ours.
#   attribution          — collect the credits an export is required to carry.

@dataclass(frozen=True)
class License:
    """The terms attached to a value.

    `redistributable` governs the raw VALUE appearing in something we hand to a
    client — not the derived score, which is our own work product.
    """
    code: str
    redistributable: bool
    attribution: str | None = None
    purge_on_termination: bool = False


PUBLIC_DOMAIN = License("public_domain", True)      # federal/state open data
PUBLIC_RECORD = License("public_record", True)      # county records, obtained from the county
OPEN_ODBL     = License("open_odbl", True, attribution="© OpenStreetMap contributors (ODbL)")
HAND_KEYED    = License("hand_keyed", True)         # our own observation
# Fail-closed default: an untagged value is treated as the most restrictive
# thing it could be, the same way an unknown attribute stays unknown.
UNKNOWN_LICENSE = License("unknown", False, purge_on_termination=True)


def proprietary(vendor: str, *, redistributable: bool = False,
                attribution: str | None = None) -> License:
    """A vendor license. Defaults to the conservative reading — the value may
    not be redistributed and must be destroyed on termination — because that is
    what both Regrid's and TexasFile's standard terms actually say. Widen it
    only to match a signed agreement, never to match a sales conversation.
    See docs/data-licensing.md."""
    return License(f"proprietary:{vendor}", redistributable, attribution,
                   purge_on_termination=True)


# The Data Store license requires a LINK, not a mention: "credit LOVELAND
# Technologies as a Data Source with a link to regrid.com on each public facing
# webpage." Carrying the anchor here means every surface that renders an
# attribution satisfies the clause without each one remembering to.
REGRID = proprietary(
    "regrid",
    attribution='Parcel data © <a href="https://regrid.com" target="_blank" '
                'rel="noopener">Loveland Technologies / Regrid</a>')

# Lookup by code, for the per-county `"_license"` key a bring-your-own-data CAD
# export may carry (see LocalCadConnector).
LICENSE_CODES = {lic.code: lic for lic in
                 (PUBLIC_DOMAIN, PUBLIC_RECORD, OPEN_ODBL, HAND_KEYED, REGRID)}


# --------------------------------------------------------------- primitives ---

@dataclass
class FieldValue:
    """One resolved attribute, with where it came from and how much to trust it."""
    value: Any
    source: str
    as_of: str | None = None
    confidence: float = 1.0
    license: License | None = None      # stamped from the connector by assemble()


@dataclass
class ParcelRef:
    """What you know before ingest: enough to identify the parcel."""
    county: str
    apn: str | None = None
    address: str | None = None
    lat: float | None = None
    lon: float | None = None
    acres: float | None = None       # sizes the flood-sampling box when there is no geometry
    # The actual parcel boundary, as a list of rings of [lon, lat] (Esri rings
    # and GeoJSON Polygon coordinates are the same shape). When present, the
    # flood and slope connectors clip to it instead of estimating over a box —
    # the difference between a real number and a lot-shape artifact.
    rings: list | None = None


# dotted field names a connector may fill, validated against the dataclasses so
# a typo fails loudly instead of silently vanishing.
_TARGETS = {"parcel": {f.name for f in dc_fields(Parcel)},
            "ownership": {f.name for f in dc_fields(Ownership)},
            "location": {f.name for f in dc_fields(LocationInputs)}}


def _check(dotted: str) -> tuple[str, str]:
    ns, _, field = dotted.partition(".")
    if ns not in _TARGETS or field not in _TARGETS[ns]:
        raise KeyError(f"unknown ingest target '{dotted}'")
    return ns, field


# ---------------------------------------------------------------- connectors ---

class Connector:
    """Base connector. Subclasses fill a fixed set of dotted fields.

    `license` is not optional in practice: the base declares the fail-closed
    UNKNOWN_LICENSE so a connector added without one is treated as restricted
    rather than free, and the license guards in platform/etl/test_etl.py fail
    until it is declared.
    """
    name: str = "base"
    source: str = ""
    fills: tuple[str, ...] = ()
    license: License = UNKNOWN_LICENSE

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        raise NotImplementedError(f"{self.name}: source not wired ({self.source})")


class ManualConnector(Connector):
    """
    The connector that works today. Fills fields from a supplied dict — a JSON
    file, a CSV row, a broker's tear sheet keyed in by hand. Highest precedence,
    because an explicit human observation should override any automated guess.
    """
    name = "manual"
    source = "operator-supplied"
    license = HAND_KEYED

    def __init__(self, data: dict[str, Any], confidence: float = 0.9, as_of: str | None = None):
        self.data = data
        self.confidence = confidence
        self.as_of = as_of
        self.fills = tuple(data.keys())
        for k in self.data:
            _check(k)

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        return {k: FieldValue(v, self.source, self.as_of, self.confidence)
                for k, v in self.data.items()}


# --- declared-but-unbuilt connectors -----------------------------------------
# Each names a real, identifiable source and the fields it will fill. They are
# the connector backlog, in code. Building one = implement available()/fetch().

class FemaNfhlConnector(Connector):
    """FEMA National Flood Hazard Layer (public ArcGIS REST). Fills the SFHA
    fraction that drives the floodplain gate and the physical sub-score.

    LIVE, and exact when the parcel polygon is available: it clips to the actual
    boundary (ref.rings) and reports the fraction of the PARCEL in the SFHA.
    Given only a point and acreage it falls back to a parcel-sized box, which is
    an estimate and says so in its provenance and confidence.

    Measured on the Kingsland waterfront run, clipping moved mean SFHA only
    0.750 -> 0.704 and changed no FLOODPLAIN_DOMINANT gate outcome — those
    shoreline lots are genuinely in the floodplain. The clip is still correct
    (it is the parcel's fraction, not a neighbourhood's) and it does move
    individual parcels materially: 0.506 -> 0.196 on a 12-acre tract."""
    name = "fema_nfhl"
    source = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28"
    license = PUBLIC_DOMAIN
    fills = ("parcel.sfha_fraction", "parcel.floodway_fraction")
    QUERY = source + "/query"
    GRID = 9

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}                       # no point -> cannot resolve; stays unknown
        rings = _rings_of(ref)
        # Sample points first: with a polygon they are the points inside it, and
        # the query envelope is the polygon's true extent rather than a square
        # invented from the acreage.
        samples = _points_in_parcel(rings) if rings else []
        if samples and rings:                   # samples come only from rings
            xmin, ymin, xmax, ymax = _ring_bbox(rings)
        else:
            acres = ref.acres or 40.0
            side_m = math.sqrt(max(acres, 1.0) * 4046.86)
            hlat = (side_m / 2) / 111320.0
            hlon = (side_m / 2) / (111320.0 * max(math.cos(math.radians(ref.lat)), 0.1))
            xmin, xmax = ref.lon - hlon, ref.lon + hlon
            ymin, ymax = ref.lat - hlat, ref.lat + hlat
        d = _http_get_json(self.QUERY, {
            "geometry": f"{xmin},{ymin},{xmax},{ymax}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326", "outSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "SFHA_TF,ZONE_SUBTY", "returnGeometry": "true",
            "maxAllowableOffset": "0.00005", "geometryPrecision": "6", "f": "json"})
        if not d or "features" not in d:
            return {}
        polys = [f["geometry"]["rings"] for f in d["features"]
                 if f.get("attributes", {}).get("SFHA_TF") == "T"
                 and f.get("geometry", {}).get("rings")]
        # The regulatory floodway, the same way (floodzones_bulk's rule): the
        # part of the SFHA where 44 CFR 60.3(d) allows no fill and no structure.
        floodway = [f["geometry"]["rings"] for f in d["features"]
                    if "FLOODWAY" in str(f.get("attributes", {}).get("ZONE_SUBTY") or "").upper()
                    and f.get("geometry", {}).get("rings")]
        # Every zone, Zone X included: FEMA's mapped area is tiled by them, so a
        # sample point in none was never mapped (terrain_bulk.pull_mapped_area).
        zones = [f["geometry"]["rings"] for f in d["features"] if f.get("geometry", {}).get("rings")]
        if d.get("exceededTransferLimit"):
            return {}                       # a partial answer measures nothing; stays unknown
        if not samples:                     # box fallback — every grid point counts
            n = self.GRID
            samples = [(xmin + (xmax - xmin) * (a + 0.5) / n,
                        ymin + (ymax - ymin) * (b + 0.5) / n)
                       for a in range(n) for b in range(n)]
            src = ("FEMA NFHL layer 28 (parcel-BOX sampled — estimate; "
                   "overstates flood on thin lots, no parcel geometry available)")
            conf = 0.7
        else:
            src = f"FEMA NFHL layer 28 (clipped to parcel polygon, {len(samples)} interior samples)"
            conf = 0.9
        mapped = sum(1 for px, py in samples if _inside_any(px, py, zones))
        if not mapped:
            # No zone at any sample point: FEMA's digital map does not reach
            # here, so there is no measurement. Unknown, never 0.0.
            return {}
        if mapped < len(samples):
            src += (f"; {len(samples) - mapped} of {len(samples)} sample points outside FEMA's mapped area, "
                    "counted as outside the SFHA")
            conf = min(conf, 0.6)
        hits = sum(1 for px, py in samples if _inside_any(px, py, polys))
        frac = round(hits / len(samples), 3)
        fw_hits = sum(1 for px, py in samples if _inside_any(px, py, floodway)) if floodway else 0
        today = date.today().isoformat()
        return {"parcel.sfha_fraction": FieldValue(frac, src, today, conf),
                # Measured here, so 0.0 is a measurement — unlike the bulk
                # path's absent field, which means the pass has not run.
                "parcel.floodway_fraction": FieldValue(round(fw_hits / len(samples), 3),
                                                       src.replace("layer 28", "layer 28 floodway"), today, conf)}


class UsgsSlopeConnector(Connector):
    """Terrain slope from the USGS 3DEP elevation model. Samples a grid over the
    parcel box in one getSamples call and reports the box relief as a slope %,
    which drives the physical sub-score's terrain deduction — the factor that
    separates a buildable Hill Country tract from a merely scenic one.

    LIVE, and clipped to the parcel polygon when ref.rings is available — so the
    relief is the parcel's own, not the neighbouring bluff's. Without geometry
    it falls back to a parcel-sized box and says so."""
    name = "usgs_slope"
    source = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"
    license = PUBLIC_DOMAIN
    fills = ("parcel.avg_slope_pct",)
    QUERY = source + "/getSamples"
    GRID = 3

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}
        rings = _rings_of(ref)
        # A 5x5 interior grid, capped, keeps the getSamples payload small while
        # giving a thin parcel enough points to have a real min and max.
        # The denominator stays what it always was — sqrt(parcel area), a stable
        # characteristic length — so this change moves ONE thing: which ground
        # gets sampled. An earlier attempt also redefined the divisor as the
        # run between the extreme samples; on a third-acre lot those points sit
        # metres apart and the tiny denominator sent slope to 24%. Relief over a
        # fixed length is noisier ground truth but a far steadier statistic.
        acres = ref.acres or 40.0
        side = math.sqrt(max(acres, 1.0) * 4046.86)
        inside = _points_in_parcel(rings, want=8)[:25] if rings else []
        if inside and rings:                    # inside comes only from rings
            pts = [[px, py] for px, py in inside]
            # Divisor from the POLYGON's own area, not the stated acreage. The
            # samples come from the geometry, so the length they are normalised
            # by must come from the geometry too — mixing the two is what put a
            # 29 m relief over a 33 m divisor on parcel 14751.
            poly_m2 = _ring_area_m2(rings, ref.lat)
            side = math.sqrt(max(poly_m2, 100.0))
            src = f"USGS 3DEP elevation (relief within parcel polygon, {len(pts)} samples)"
            conf = 0.88
            # When the geometry and the stated acreage disagree badly, one of
            # them is wrong and we do not know which. Across the Kingsland run
            # 24 of 25 parcels agreed within 1% and one was off by 701x. Say so
            # and drop confidence rather than quietly trusting either — a number
            # built on contradictory inputs should not look certain.
            ratio = (poly_m2 / 4046.86) / acres if acres else 1.0
            if ratio > 1.5 or ratio < 0.67:
                src += f" — WARNING: polygon area is {ratio:.3g}x the stated {acres:g} ac"
                conf = 0.35
        else:
            h = side / 2
            dlat = h / 111320.0
            dlon = h / (111320.0 * max(math.cos(math.radians(ref.lat)), 0.1))
            n = self.GRID
            pts = [[ref.lon - dlon + 2 * dlon * a / (n - 1), ref.lat - dlat + 2 * dlat * b / (n - 1)]
                   for a in range(n) for b in range(n)]
            src = "USGS 3DEP elevation (parcel-BOX relief — estimate, no parcel geometry)"
            conf = 0.75
        geom = json.dumps({"points": pts, "spatialReference": {"wkid": 4326}})
        # returnFirstValueOnly MUST be true. With it false the service answers
        # from every overlapping raster — on a Kingsland lot that was 4 rasters
        # at 1 m, 3 m, 10 m and 30 m resolution, 100 values for 25 points. The
        # max-min across that mixture is partly disagreement BETWEEN elevation
        # products, not relief across the ground: 2.99 m of spread collapsed to
        # 1.68 m on the 1 m raster alone, slope 7.2% -> 4.1%. Worse, which
        # rasters answer can vary between calls, so the old slope was not even
        # reproducible run to run.
        d = _http_get_json(self.QUERY, {
            "geometry": geom, "geometryType": "esriGeometryMultipoint",
            "returnFirstValueOnly": "true", "f": "json"})
        if not d or "samples" not in d:
            return {}
        vals = []
        for s in d["samples"]:
            try:
                v = float(s["value"])
                if -500 < v < 9000:                 # drop DEM nodata sentinels
                    vals.append(v)
            except (TypeError, ValueError, KeyError):
                pass
        if len(vals) < 4:
            return {}
        slope = round((max(vals) - min(vals)) / side * 100, 1)
        return {"parcel.avg_slope_pct": FieldValue(
            slope, src, date.today().isoformat(), conf)}


class TceqCcnConnector(Connector):
    """Statewide PUC water-CCN service areas (hosted by TWDB). Determines whether
    a parcel sits inside a certificated water provider — the difference between
    public_water_ccn and individual_well, which moves both the water sub-score and
    the lot floor.

    LIVE, but asymmetric on purpose: a CCN HIT proves public water is available
    and sets public_water_ccn. A MISS proves nothing — a municipality can serve
    inside its own limits without a CCN — so a miss fills NOTHING and leaves the
    parcel on its default/hand-keyed water strategy."""
    name = "tceq_ccn"
    source = ("https://services.twdb.texas.gov/arcgis/rest/services/PWS/"
              "Public_Utility_Commission_CCN_Water/MapServer/0")
    license = PUBLIC_DOMAIN
    fills = ("parcel.water_strategy",)
    QUERY = source + "/query"

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}
        d = _http_get_json(self.QUERY, {
            "geometry": f"{ref.lon},{ref.lat}", "geometryType": "esriGeometryPoint",
            "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
            "outFields": "UTILITY,CCN_NO,STATUS", "returnGeometry": "false", "f": "json"})
        if not d or not d.get("features"):
            return {}                       # miss proves nothing — leave water strategy alone
        bad = ("REVOK", "DECERT", "CANCEL", "INACT")
        for feat in d["features"]:
            a = feat.get("attributes", {})
            if any(b in str(a.get("STATUS", "")).upper() for b in bad):
                continue
            util, ccn = a.get("UTILITY", "?"), a.get("CCN_NO", "?")
            return {"parcel.water_strategy": FieldValue(
                "public_water_ccn", f"PUC water CCN #{ccn} {util}",
                date.today().isoformat(), 0.85)}
        return {}


class OsrmDriveTimeConnector(Connector):
    """Real road drive times from the parcel to every job center, in one routing
    call. Filling location.isochrone_minutes bypasses landlocation's haversine
    estimator entirely and lifts the location sub-score off its 0.62 cap.

    LIVE against the public OSRM demo server, which is fine for light use — for a
    production pipeline point BASE at a self-hosted OSRM instance (one line)."""
    name = "osrm_drivetime"
    source = "OSRM table service (demo: router.project-osrm.org; self-host for production)"
    license = OPEN_ODBL
    fills = ("location.isochrone_minutes",)
    BASE = "https://router.project-osrm.org"

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}
        names = list(JOB_CENTERS)
        pts = [f"{ref.lon},{ref.lat}"] + [f"{lon},{lat}" for lat, lon, _w in JOB_CENTERS.values()]
        url = f"{self.BASE}/table/v1/driving/{';'.join(pts)}"
        d = _http_get_json(url, {"sources": "0", "annotations": "duration"}, timeout=30)
        if not d or d.get("code") != "Ok" or not d.get("durations"):
            return {}
        secs = d["durations"][0][1:]            # [0] is parcel->parcel
        iso = {n: round(s / 60.0, 1) for n, s in zip(names, secs) if s is not None}
        if len(iso) < 0.6 * len(names):         # too sparse to trust
            return {}
        return {"location.isochrone_minutes": FieldValue(
            iso, "OSRM routed drive times (demo server; self-host for production)",
            date.today().isoformat(), 0.9)}


_ENTITY_TOKENS = ("LLC", "L.L.C", "INC", "LTD", " LP", "L.P", "CORP", "COMPANY",
                  " CO ", "CO.", "TRUST", "PARTNERS", "HOLDINGS", "PROPERTIES",
                  "ENTERPRISES", "BANK", "TELEPHONE", "RAILROAD", "INVESTMENTS")


def _looks_entity(name: str) -> bool:
    u = f" {name.upper()} "
    return any(tok in u for tok in _ENTITY_TOKENS)


def _state_from_addr(addr: str) -> str | None:
    m = re.search(r"\b([A-Z]{2})\s+\d{5}(?:-\d{4})?\s*$", (addr or "").strip())
    return m.group(1) if m else None


def _deed_to_years(val, fmt: str = "auto") -> float | None:
    """Acquisition date -> years held, across the formats CADs actually use:
    epoch milliseconds (Travis), YYYYMM integers, ISO strings, or a guess."""
    if val in (None, "", 0):
        return None
    try:
        if fmt == "yyyymm" or (fmt == "auto" and isinstance(val, (int, float)) and 190000 <= val < 210013):
            y, m = int(val) // 100, int(val) % 100
            d = date(y, m if 1 <= m <= 12 else 1, 1)
        elif isinstance(val, (int, float)) and val > 1e11:      # epoch ms
            d = date.fromtimestamp(val / 1000)
        elif isinstance(val, (int, float)) and val > 1e8:       # epoch s
            d = date.fromtimestamp(val)
        else:
            d = date.fromisoformat(str(val)[:10])
        yrs = (date.today() - d).days / 365.25
        return yrs if 0 <= yrs < 200 else None
    except (ValueError, OverflowError, OSError):
        return None


def _norm_district(name: str) -> str:
    u = str(name).upper()
    for tok in ("INDEPENDENT SCHOOL DISTRICT", "CONSOLIDATED INDEPENDENT SCHOOL DISTRICT",
                "SCHOOL DISTRICT", " ISD", " CISD"):
        u = u.replace(tok, "")
    return re.sub(r"\s+", " ", u).strip()


class SchoolRatingConnector(Connector):
    """Location school quality. Two steps: the parcel's school district comes live
    from the Census school-district boundary layer, and the district's TEA A–F rating
    comes from a local table (`tea_ratings.json`) — TEA ratings have no clean point
    API and have been litigated, so the current grade is a one-time public lookup you
    drop in, exactly like the CAD exports. District fills always; rating lifts the
    location sub-score off its no-school confidence cap once the table is populated."""
    name = "school_rating"
    source = "Census TIGERweb school districts (live) + tea_ratings.json (operator table)"
    license = PUBLIC_DOMAIN
    fills = ("location.school_district", "location.school_rating")
    DISTRICT_QUERY = ("https://tigerweb.geo.census.gov/arcgis/rest/services/"
                      "TIGERweb/School/MapServer/0/query")
    RATINGS = "tea_ratings.json"

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}
        d = _http_get_json(self.DISTRICT_QUERY, {
            "geometry": f"{ref.lon},{ref.lat}", "geometryType": "esriGeometryPoint",
            "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
            "outFields": "NAME", "returnGeometry": "false", "f": "json"})
        if not d or not d.get("features"):
            return {}
        name = d["features"][0].get("attributes", {}).get("NAME")
        if not name:
            return {}
        today = date.today().isoformat()
        out = {"location.school_district": FieldValue(name, "Census TIGERweb school districts", today, 0.9)}
        try:
            with open(self.RATINGS) as fh:
                table = json.load(fh)
        except (FileNotFoundError, ValueError, OSError):
            return out                      # boundary only; rating awaits the table
        core = _norm_district(name)
        rating = table.get(name) or next((v for k, v in table.items()
                                          if not k.startswith("_") and _norm_district(k) == core), None)
        if isinstance(rating, str) and rating.upper()[:1] in "ABCDF":
            out["location.school_rating"] = FieldValue(rating.upper()[:1],
                                                       "TEA rating (tea_ratings.json)", today, 0.7)
        return out


class BroadbandConnector(Connector):
    """100/20 Mbps fixed-broadband availability for the location sub-score. The
    parcel's census block is resolved live and keylessly (FCC geo). Availability
    itself sits behind an FCC API key / bulk download, so it comes from a local
    `broadband_local.json` keyed by census-block FIPS (with a `county:<fips>`
    coarse fallback), populated from the free FCC BDC export. Fills nothing it
    can't source — unknown keeps the location confidence cap honest rather than
    assuming service exists."""
    name = "broadband_fcc"
    source = "FCC geo census block (live) + broadband_local.json (free FCC BDC export)"
    license = PUBLIC_DOMAIN
    fills = ("location.broadband_100_20_available",)
    GEO = "https://geo.fcc.gov/api/census/area"
    TABLE = "broadband_local.json"

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}
        try:
            with open(self.TABLE) as fh:
                table = json.load(fh)
        except (FileNotFoundError, ValueError, OSError):
            return {}                       # no table -> block lookup would be pointless
        d = _http_get_json(self.GEO, {"lat": ref.lat, "lon": ref.lon, "format": "json"})
        res = (d or {}).get("results") or []
        if not res:
            return {}
        block = res[0].get("block_fips")
        val = table.get(block) if block else None
        if val is None:
            val = table.get(f"county:{res[0].get('county_fips')}")
        if isinstance(val, bool):
            return {"location.broadband_100_20_available": FieldValue(
                val, f"FCC BDC (broadband_local.json, block {block})", date.today().isoformat(), 0.7)}
        return {}


class TwdbWellConnector(Connector):
    """Groundwater EVIDENCE from actual drillers' reports — real, free, keyless.

    Source: TDLR's Submitted Driller's Report database, published by TWDB as the
    layer behind the Groundwater Data Viewer. Every water well drilled in Texas
    since Feb 2001 must be reported, with a location, a depth, and a stated use.

    This answers the two questions a buyer actually asks about water:

      1. "Is there already a well on this property?"  -> parcel.existing_well
         Worth real money: a completed well is proven water plus a drilling cost
         someone else already paid.
      2. "Can I get water here, and how deep?"        -> area_* fields
         Neighbouring completions are physical evidence. This matters most in a
         county with NO groundwater district, where score_water otherwise has
         nothing but the honest admission that it cannot tell.

    TWO TRAPS, both handled:

    * MOST REPORTED "WELLS" ARE NOT WATER WELLS. Around Kingsland, 123 of 282
      reports in a 1.4-mile box are monitoring wells, injection wells and
      environmental soil borings. Counting them as water evidence is badly
      wrong — a 5-foot soil boring says nothing about supply, and a cluster of
      monitor wells usually marks a contamination site, not abundance. Only
      SUPPLY uses are counted.
    * ABSENCE IS NOT ABSENCE. The database starts in Feb 2001. A 1980s domestic
      well is simply not in it. So `existing_well` is only ever set True — never
      False — the same asymmetry TceqCcnConnector uses for water CCNs.

    Verified live 2026-08-07: Kingsland (Llano, Precambrian Granite) median
    supply-well depth 100 ft; Wimberley (Hays, Trinity) 525 ft. Roughly a 5x
    drilling-cost difference, and independent corroboration of the Trinity stress
    the water sub-score already models."""
    name = "twdb_wells"
    source = "TWDB/TDLR Submitted Driller's Reports (water wells, Feb 2001-present)"
    license = PUBLIC_DOMAIN
    fills = ("parcel.existing_well", "parcel.area_supply_well_count",
             "parcel.area_well_median_depth_ft")
    URL = ("https://services.twdb.texas.gov/arcgis/rest/services/Public/"
           "WellReports/MapServer/0/query")
    # Uses that indicate somebody drilled here to GET WATER.
    #
    # "LIVESTOCK" IS NOT A VALUE THIS LAYER HAS EVER WRITTEN. The layer writes
    # "Stock", and the set below named "Livestock" instead, so every stock well
    # in Texas failed the membership test in silence -- 39,141 of the 537,448
    # cached reports, the third-largest use after Domestic and Irrigation. A
    # stock well is a water supply well by any reading: median depth 233 ft
    # against Domestic's 260, p10 81, p90 540. Nothing errored; the count simply
    # came back smaller everywhere, and area_supply_well_count is the ONLY water
    # signal that varies parcel to parcel.
    #
    # Measured on the held county files with the name corrected: the nearby
    # supply-well count rises on 16,027 of Llano's 37,564 parcels (42.7%) and
    # 10,916 of Burnet's 49,988 (21.8%), falls on none, and 118 parcels go from
    # no nearby supply-well evidence at all to some.
    #
    # "Fracking Supply" (7,180 reports) joins for consistency, not to widen the
    # net: the set already admits "Rig Supply", which is the same use -- water
    # produced to supply an oil-field operation -- under the older label.
    #
    # DELIBERATELY STILL OUT, each because it is not a well drilled to supply
    # water: Monitor (56,793, median 30 ft), Environmental Soil Boring (37,373,
    # 20 ft), Injection (1,745), De-watering (716), Extraction (131),
    # Closed-Loop Geothermal (1,036 -- a heat-exchange borehole, not a water
    # well), and Test Well (21,229, median 480 ft), which is drilled to find out
    # rather than to supply and whose depths are a different population.
    SUPPLY_USES = {"Domestic", "Irrigation", "Stock", "Public Supply",
                   "Industrial", "Rig Supply", "Fracking Supply"}
    AREA_DEG = 0.0145          # ~1 mile; the neighbourhood that predicts your well

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}
        d = self.AREA_DEG
        data = _http_get_json(self.URL, {
            "geometry": f"{ref.lon-d},{ref.lat-d},{ref.lon+d},{ref.lat+d}",
            "geometryType": "esriGeometryEnvelope", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "ProposedUse,BoreholeDepthFt,LocationError",
            "returnGeometry": "true", "outSR": "4326", "f": "json"})
        feats = (data or {}).get("features")
        if feats is None:
            return {}                       # service unreachable -> stay unknown

        today = date.today().isoformat()
        # Parcel-sized radius for the on-site question, from acreage when known.
        acres = ref.acres or 5.0
        side_mi = math.sqrt(max(acres, 0.25) * 43560.0) / 5280.0
        on_site_deg = (side_mi / 2.0) / 69.0

        depths, on_site = [], False
        for f in feats:
            a = f.get("attributes") or {}
            if a.get("ProposedUse") not in self.SUPPLY_USES:
                continue                    # monitor / injection / soil boring
            if a.get("LocationError"):
                continue                    # flagged bad coordinate
            dep = a.get("BoreholeDepthFt")
            if dep:
                depths.append(float(dep))
            g = f.get("geometry") or {}
            if g.get("x") is not None and abs(g["x"] - ref.lon) <= on_site_deg \
                    and abs(g["y"] - ref.lat) <= on_site_deg:
                on_site = True

        out: dict[str, FieldValue] = {
            "parcel.area_supply_well_count": FieldValue(
                len(depths), self.source, today, 0.85)}
        if depths:
            depths.sort()
            out["parcel.area_well_median_depth_ft"] = FieldValue(
                depths[len(depths) // 2], self.source, today, 0.8)
        if on_site:
            # Only ever asserted positively — see the docstring.
            out["parcel.existing_well"] = FieldValue(
                True, self.source + " (report within the parcel footprint)", today, 0.7)
        return out


class GloMineralConnector(Connector):
    """Active oil & gas / hard-mineral leases over the parcel, from the Texas GLO
    Energy Resources service — real, free, keyless.

    Texas splits surface from minerals and the mineral estate is dominant, so a
    live lease is a surface-disturbance risk the buyer inherits. This asks the
    narrow question the physical sub-score needs — *is there an active lease over
    this point* — rather than downloading a county's leases in bulk.

    Coverage caveat, stated honestly: GLO tracks leases on state-owned mineral
    interests (PSF/permanent school fund lands, riverbeds, submerged tracts). A
    *false* here means "no state lease of record over this point", NOT "minerals
    are clear" — privately severed minerals live in the county clerk's records
    (see CountyClerkConnector). Confidence is set accordingly."""
    name = "glo_minerals"
    source = "Texas GLO Energy Resources MapServer (layers 1 Oil & Gas, 6 Hard Mineral)"
    license = PUBLIC_DOMAIN
    fills = ("parcel.mineral_lease_active",)
    BASE = ("https://gisweb.glo.texas.gov/arcgis/rest/services/Rebuild/"
            "EnergyResources/MapServer")
    LAYERS = (1, 6)                       # active O&G leases; active hard-mineral leases

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}
        hits, checked = 0, 0
        for layer in self.LAYERS:
            d = _http_get_json(f"{self.BASE}/{layer}/query", {
                "geometry": f"{ref.lon},{ref.lat}", "geometryType": "esriGeometryPoint",
                "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
                "returnCountOnly": "true", "f": "json"})
            if d is None or "count" not in d:
                continue                   # layer unreachable -> don't fabricate a negative
            checked += 1
            hits += int(d["count"])
        if not checked:
            return {}                      # nothing answered: stay unknown
        # A hit is definitive; a miss only covers the layers that actually answered,
        # and only state-owned minerals at that.
        conf = 0.9 if hits else (0.55 if checked == len(self.LAYERS) else 0.4)
        return {"parcel.mineral_lease_active": FieldValue(
            hits > 0, self.source + f" [{checked}/{len(self.LAYERS)} layers]",
            date.today().isoformat(), conf)}


class CensusAcsConnector(Connector):
    """Tract-level market context from the Census ACS 5-year tables.

    Resolves the parcel's census tract from its coordinate, then reads median home
    value: the number that answers "what can a finished lot sell for around here".
    Tract medians are a coarse proxy for a rural parcel, so confidence stays
    moderate — it informs the location read, it does not drive underwriting.

    KEY REQUIRED. The ACS API used to answer keyless for light use and no longer
    does — it returns a "Missing Key" HTML page (verified 2026-08-07). A key is
    free and instant: https://api.census.gov/data/key_signup.html. Set
    CENSUS_API_KEY (or pass api_key=). Without one this reports itself
    unavailable rather than silently filling nothing — the geocoding half still
    works, but there is no point spending the call."""
    name = "census_acs"
    source = "US Census Geocoder + ACS 5-year (B25077_001E median home value)"
    license = PUBLIC_DOMAIN
    fills = ("location.median_home_value",)
    GEO = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
    ACS = "https://api.census.gov/data/2022/acs/acs5"

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("CENSUS_API_KEY")

    def available(self) -> bool:
        return bool(self.api_key)

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None or not self.api_key:
            return {}
        d = _http_get_json(self.GEO, {"x": ref.lon, "y": ref.lat,
                                      "benchmark": "Public_AR_Current",
                                      "vintage": "Current_Current", "format": "json"})
        geos = (((d or {}).get("result") or {}).get("geographies") or {})
        # The current vintage answers with "2020 Census Blocks", not "Census
        # Tracts" — and a block record already carries its tract. Take whichever
        # layer is present rather than depending on one label.
        rec = next((g[0] for key, g in geos.items()
                    if g and ("Census Tract" in key or "Census Block" in key)), None)
        if not rec:
            return {}
        state, county, tract = rec.get("STATE"), rec.get("COUNTY"), rec.get("TRACT")
        if not all((state, county, tract)):
            return {}
        rows = _http_get_json(self.ACS, {"get": "B25077_001E", "for": f"tract:{tract}",
                                         "in": f"state:{state} county:{county}",
                                         "key": self.api_key})
        if not isinstance(rows, list) or len(rows) < 2:
            return {}
        try:
            val = float(dict(zip(rows[0], rows[1]))["B25077_001E"])
        except (KeyError, TypeError, ValueError):
            return {}
        if val < 0:                        # Census encodes "no data" as a negative
            return {}
        return {"location.median_home_value": FieldValue(
            round(val), f"ACS 5-yr tract {state}{county}{tract}",
            date.today().isoformat(), 0.75)}


class OverlayConnector(Connector):
    """
    Jurisdiction polygons, answered locally: which GCD, which Edwards zone,
    which aquifer, inside the LCRA Water Quality Zone or not. Reads the layers
    in data/overlays/ (built by platform/bulk/build_overlays.py from TWDB, TCEQ
    and LCRA's own published boundaries) — no network, so it cannot be down,
    and each layer's vintage rides along in the source string because a
    boundary without a vintage is a guess wearing a coordinate system.

    parcel.gcd carries the DISTRICT NAME as published (e.g. "HAYS TRINITY
    GROUNDWATER CONSERVATION DISTRICT"). Where districts overlap (EAA over
    Comal Trinity), the Chapter-36 district is preferred over the special-act
    authority for the single-string field, and the full list rides in the
    source note and as parcel.gcds, which the moratorium gate and the water score read: parcel.gcd
    alone never reached the EAA where it overlaps a Chapter-36 district.
    """
    name = "overlays"
    source = "TWDB / TCEQ / LCRA published boundary layers (local)"
    fills = ("parcel.gcd", "parcel.gcds", "parcel.over_edwards_recharge",
             "parcel.over_trinity_or_edwards", "parcel.within_lcra_water_quality_zone")
    license = PUBLIC_DOMAIN

    def __init__(self):
        self._ov = None

    def available(self) -> bool:
        try:
            from landoverlay import Overlays, OVERLAY_DIR
            import os
            return os.path.isdir(OVERLAY_DIR) and bool(
                __import__("glob").glob(os.path.join(OVERLAY_DIR, "*.geojson")))
        except Exception:
            return False

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if ref.lat is None or ref.lon is None:
            return {}
        if self._ov is None:
            from landoverlay import Overlays
            self._ov = Overlays()
        ov = self._ov
        today = date.today().isoformat()
        out: dict[str, FieldValue] = {}
        names = set(ov.layer_names())

        def src(layer):
            v = ov.meta(layer).get("vintage", "?")
            return f"{layer} overlay ({v})"

        if "gcd" in names:
            hits = ov.hits(ref.lat, ref.lon, "gcd")
            dist = [str(h.get("DISTNAME") or h.get("SHORTNAM") or "").strip() for h in hits]
            dist = [d for d in dist if d]
            if dist:
                ch36 = [d for d in dist if "AUTHORITY" not in d.upper()]
                primary = (ch36 or dist)[0]
                extra = "" if len(dist) == 1 else f" (also: {', '.join(d for d in dist if d != primary)})"
                out["parcel.gcd"] = FieldValue(primary, src("gcd") + extra, today, 0.85)
                out["parcel.gcds"] = FieldValue(dist, src("gcd"), today, 0.85)
            else:
                # a real answer, not a gap: the point is outside every district
                out["parcel.gcd"] = FieldValue("NONE", src("gcd"), today, 0.85)
                out["parcel.gcds"] = FieldValue([], src("gcd"), today, 0.85)

        if "edwards_zones" in names:
            zones = [str(h.get("TYPE") or "") for h in ov.hits(ref.lat, ref.lon, "edwards_zones")]
            recharge = any("Recharge" in z for z in zones)
            out["parcel.over_edwards_recharge"] = FieldValue(
                recharge, src("edwards_zones"), today, 0.9)

        if "aquifers" in names:
            aq = {str(h.get("AQ_NAME") or "").upper()
                  for h in ov.hits(ref.lat, ref.lon, "aquifers")}
            over = bool(aq & {"TRINITY", "EDWARDS", "EDWARDS-TRINITY"})
            # outcrop/subcrop polygons only — a parcel between mapped outcrops can
            # still overlie the downdip artesian aquifer, so False is weaker than True
            out["parcel.over_trinity_or_edwards"] = FieldValue(
                over, src("aquifers"), today, 0.85 if over else 0.6)

        if "lcra_wqz" in names:
            inside = bool(ov.hits(ref.lat, ref.lon, "lcra_wqz"))
            out["parcel.within_lcra_water_quality_zone"] = FieldValue(
                inside, src("lcra_wqz"), today, 0.9)

        return out


class CountyCadConnector(Connector):
    """County Central Appraisal District parcel + owner records. The workhorse of
    the ownership stack: acreage, ag exemption, owner mailing address (absentee /
    out-of-state), entity vs. individual, and deed-date tenure. Endpoints are
    per-county — there is no single statewide API — so counties are wired one at a
    time. Travis is live; the others report as not-yet-mapped rather than guess."""
    name = "county_cad"
    source = "per-county CAD parcel layers (Travis, Hays, Williamson live; more queued)"
    license = PUBLIC_RECORD
    fills = ("parcel.gross_acres", "ownership.tenure_years", "ownership.owner_occupied",
             "ownership.owner_out_of_state", "ownership.owner_is_entity", "ownership.ag_exempt")

    # Per-county config. Field names and quirks differ, so each county maps its own:
    #   owner_state = a direct 2-letter state field; owner_addr = an address to parse.
    #   deed_fmt = how to read the acquisition date. conf/note carry data vintage.
    ENDPOINTS = {
        "Travis": {
            "url": "https://gis.traviscountytx.gov/server1/rest/services/"
                   "Boundaries_and_Jurisdictions/TCAD/MapServer/0/query",
            "acres": "tcad_acres", "owner": "py_owner_name", "owner_addr": "py_address",
            "deed": "deed_date", "deed_fmt": "epoch_ms", "use": "land_type_desc",
            "land_cd": "land_state_cd", "conf": 0.85},
        "Hays": {
            "url": "https://smgis.sanmarcostx.gov/arcgis/rest/services/"
                   "Planning/AppraisalData/MapServer/1/query",
            "acres": "LegalAcres", "owner": "OWNER_NAME", "owner_state": "MAIL_STAT",
            "use": "LAND_USE",       # its DATE_ACQ is the State's column: the day the State got the roll, no deed's
            "conf": 0.6, "note": "San Marcos AppraisalData, 2019 vintage"},
        "Williamson": {
            "url": "https://gis.wilco.org/arcgis/rest/services/"
                   "public/county_wcad_parcels/MapServer/0/query",
            "acres": "STATEDAREA", "owner": "OWNERNME1", "owner_addr": "MailingAddress",
            "deed": "LGLSTARTDT", "deed_fmt": "auto", "use": "USEDSCRP",
            "exempt": "ExemptionList", "conf": 0.85},
        "Llano": {   # public FeatureServer behind the county's Experience Builder viewer
            "url": "https://utility.arcgis.com/usrsvcs/servers/"
                   "7640f7024cff47a6be21f9632e1d94e7/rest/services/"
                   "LlanoCADWebService/FeatureServer/0/query",
            "acres": "legal_acreage", "owner": "file_as_name", "use": "legal_desc",
            "conf": 0.8, "note": "county EXB viewer public FeatureServer"},
    }

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        cfg = self.ENDPOINTS.get(ref.county)
        if not cfg or ref.lat is None or ref.lon is None:
            return {}                       # county not wired, or no point to query
        wanted = [cfg[k] for k in ("acres", "owner", "owner_state", "owner_addr",
                                   "deed", "use", "land_cd", "exempt") if cfg.get(k)]
        d = _http_get_json(cfg["url"], {
            "geometry": f"{ref.lon},{ref.lat}", "geometryType": "esriGeometryPoint",
            "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
            "outFields": ",".join(wanted), "returnGeometry": "false", "f": "json"})
        if not d or not d.get("features"):
            return {}
        a = d["features"][0].get("attributes", {})
        conf = cfg.get("conf", 0.8)
        src = f"{ref.county} CAD" + (f" ({cfg['note']})" if cfg.get("note") else "")
        today = date.today().isoformat()
        out: dict[str, FieldValue] = {}

        acres = a.get(cfg["acres"])
        if isinstance(acres, (int, float)) and acres > 0:
            out["parcel.gross_acres"] = FieldValue(round(float(acres), 2), src, today, conf)

        owner = a.get(cfg["owner"]) or ""
        if owner and str(owner).strip() not in ("", "1"):
            out["ownership.owner_is_entity"] = FieldValue(_looks_entity(owner), src, today, conf - 0.1)

        st = a.get(cfg["owner_state"]) if cfg.get("owner_state") else _state_from_addr(a.get(cfg.get("owner_addr", ""), "") or "")
        if st and re.fullmatch(r"[A-Z]{2}", str(st).strip().upper() or ""):
            oos = str(st).strip().upper() != "TX"
            out["ownership.owner_out_of_state"] = FieldValue(oos, src, today, conf)
            if oos:                          # out-of-state necessarily not owner-occupied
                out["ownership.owner_occupied"] = FieldValue(False, src, today, conf - 0.05)

        # Not every county exposes a deed-date field (Hays's and Llano's services
        # do not), and indexing cfg["deed"] unguarded crashed the WHOLE assemble for
        # any parcel in such a county — after the service had already answered.
        yrs = (_deed_to_years(a.get(cfg["deed"]), cfg.get("deed_fmt", "auto"))
               if cfg.get("deed") else None)
        if yrs is not None:
            out["ownership.tenure_years"] = FieldValue(round(yrs, 1), src, today, conf)

        use = str(a.get(cfg.get("use", "")) or "").upper()
        land_cd = str(a.get(cfg.get("land_cd", "")) or "").upper()
        exempt = str(a.get(cfg.get("exempt", "")) or "").upper()
        if use or land_cd or exempt:
            ag = (land_cd.startswith("D") or "AG" in use or "TIMBER" in use
                  or "AG" in exempt or "1-D-1" in exempt or "TIMBER" in exempt)
            out["ownership.ag_exempt"] = FieldValue(ag, src, today, conf - 0.15)

        return out


class LocalCadConnector(Connector):
    """Bring-your-own-data CAD, for counties with no public REST endpoint — Comal,
    whose appraisal data is vendor-hosted behind a license, is the case in point.

    Drop a per-county export at cad_local/<County>.json, keyed by APN, using the
    same dotted field names as a manual parcel file (parcel.* / ownership.* /
    location.*). Obtaining/licensing the data is a human step (it costs money);
    this wires it so the moment the file exists, that county scores like any other.
    Unknown keys are skipped, not guessed.

    LICENSE: this is the one connector whose terms vary by file, because the
    operator chose where each county's export came from. A free county download
    is public record; a vendor-hosted export is not. A file may declare its own
    terms with a top-level `"_license"` key holding a LICENSE_CODES code (e.g.
    "proprietary:regrid"); absent that it is treated as PUBLIC_RECORD, which is
    true of every county pulled so far. Tag the file when you buy the data —
    that is the moment the information exists, and the moment it is cheap."""
    name = "local_cad"
    source = "cad_local/<County>.json (operator-supplied export; e.g. licensed Comal AD data)"
    license = PUBLIC_RECORD
    fills = ()                              # dynamic — whatever the file provides
    DIR = "cad_local"

    def available(self) -> bool:
        return True

    _cache: dict = {}                       # {path: (mtime, data)} — county files can be 100k+ parcels

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        if not ref.apn:
            return {}
        path = os.path.join(self.DIR, f"{ref.county}.json")
        try:
            mtime = os.path.getmtime(path)
            cached = self._cache.get(path)
            if cached and cached[0] == mtime:
                data = cached[1]
            else:
                # county files may be gzipped at rest (platform/bulk/cadio)
                import gzip as _gz
                with open(path, "rb") as _fh:
                    _magic = _fh.read(2)
                if _magic == b"\x1f\x8b":
                    with _gz.open(path, "rt", encoding="utf-8") as fh:
                        data = json.load(fh)
                else:
                    with open(path) as fh:
                        data = json.load(fh)
                self._cache[path] = (mtime, data)
        except (FileNotFoundError, ValueError, OSError):
            return {}
        rec = data.get(ref.apn) or data.get(str(ref.apn))
        if not isinstance(rec, dict):
            return {}
        today = date.today().isoformat()
        src = f"{ref.county} CAD (local export)"
        # The file's own terms win over the connector default. An unrecognised
        # code is NOT ignored — it falls through to UNKNOWN_LICENSE, which is
        # restricted, so a typo fails closed instead of silently freeing data.
        lic = self.license
        declared = data.get("_license")
        if declared is not None:
            lic = LICENSE_CODES.get(declared, UNKNOWN_LICENSE)
        out: dict[str, FieldValue] = {}

        def put(key, val, conf=0.85, tag=""):
            if key not in out and val is not None:
                out[key] = FieldValue(val, src + tag, today, conf, lic)

        # 1) dotted keys pass straight through (parcel.* / ownership.* / location.*)
        for key, val in rec.items():
            if "." in key:
                try:
                    _check(key)
                except KeyError:
                    continue
                put(key, val)

        # 1b) the water CCN stamp (platform/bulk/ccn_bulk, from the same PUC
        #     layer TceqCcnConnector queries live) -> water strategy, so the
        #     county file answers offline what the live connector answers online.
        #     The live connector runs first and wins on a hit; this is the
        #     fallback for a miss or an outage. Same asymmetry as live: a HIT
        #     sets public_water_ccn; the pass's own "NONE" (checked, outside)
        #     fills NOTHING, because a municipality can serve inside its limits
        #     without a CCN and absence of a certificate is not absence of water.
        ccn = rec.get("parcel.water_ccn")
        if ccn and ccn != "NONE":
            no = str(rec.get("parcel.water_ccn_no") or "?")
            nos, names = [x.strip() for x in no.split("|")], {}
            for x in str(ccn).split("|"):                 # a holder the layer spells two ways is one
                names.setdefault(re.sub(r"[^A-Z0-9]+", " ", x.upper()).strip(), x.strip())
            who, many = list(names.values()), len(nos) > 1    # areas that overlap: no number is paired with a name
            put("parcel.water_strategy", "public_water_ccn", 0.85,
                f" [PUC water CCN #{nos[0]} {who[0]}, stamped by ccn_bulk]" if len(nos) == len(who) == 1 else
                f" [PUC water CCN{'s' if many else ''} #{' and '.join(nos)}, held "
                f"{'between them ' if many and len(who) > 1 else ''}by {' and '.join(who)}, stamped by ccn_bulk]")

        # 2) raw CAD / TxGIO StratMap common-schema columns -> derived, so a free
        #    county download works without reformatting.
        low = {k.lower(): v for k, v in rec.items()}
        if low.get("owner_name"):
            put("ownership.owner_is_entity", _looks_entity(str(low["owner_name"])), 0.75, " [native]")
        st = low.get("mail_stat") or _state_from_addr(str(low.get("mail_addr", "") or ""))
        if st and re.fullmatch(r"[A-Za-z]{2}", str(st).strip() or ""):
            oos = str(st).strip().upper() != "TX"
            put("ownership.owner_out_of_state", oos, 0.85, " [native]")
            if oos:
                put("ownership.owner_occupied", False, 0.8, " [native]")
        # Each area by its own unit; a shapefile cuts the unit's name short after ten letters. Square metres were
        # read as square feet until 2026-12-28, and the State's own area in acres whatever its unit said.
        of = "legal_area" if isinstance(low.get("legal_area"), (int, float)) else "gis_area"
        told = ("lgl_area_unit", "lgl_area_u") if of == "legal_area" else ("gis_area_unit", "gis_area_u")
        area, unit = low.get(of), next((low[k] for k in told if low.get(k)), "")
        if isinstance(area, (int, float)) and area > 0:
            acres = area / 43560.0 if not unit and area > 100000 else unit_acres(area, unit)
            put("parcel.gross_acres", round(acres, 2), 0.85, " [native]")
        # DATE_ACQ is not read: "the date TxGIO acquired this data" in the State's schema, one day for a whole county.

        return out


class CountyClerkConnector(Connector):
    """County Clerk official public records: liens, probate filings, affidavits
    of heirship, deceased owner of record. Feeds the SENSITIVE conduct band —
    handled under the conduct rules in landscore, never blended silently."""
    name = "county_clerk"
    source = "per-county Clerk official public records search"
    license = PUBLIC_RECORD
    fills = ("ownership.lien_count", "ownership.probate_filed",
             "ownership.heir_property_fractional", "ownership.fractional_owner_count",
             "ownership.deceased_owner_of_record")
    def available(self) -> bool: return False


class TaxCollectorConnector(Connector):
    """County tax assessor-collector delinquency records."""
    name = "tax_collector"
    source = "per-county tax assessor-collector"
    license = PUBLIC_RECORD
    fills = ("ownership.tax_delinquent_years",)
    def available(self) -> bool: return False


class RegridConnector(Connector):
    """Statewide normalized ownership + owner mailing address, one schema across
    all 254 counties — what the per-county CAD connectors only give for the
    handful with public endpoints. Absentee is DERIVED here (owner mailing
    address vs. situs), because Regrid publishes no absentee field.

    Deliberately NOT wired. Under the standard API terms the license is
    non-sublicensable and bars processing the Data into derivative works outside
    the app absent written approval — and a computed score is exactly that. This
    connector stays unavailable until a signed agreement says otherwise; then
    widen REGRID to match the agreement rather than editing it here.
    See docs/data-licensing.md and docs/regrid-call-playbook.md."""
    name = "regrid"
    source = "Regrid Parcel API / bulk delivery (licensed — agreement required)"
    license = REGRID
    fills = ("ownership.owner_out_of_state", "ownership.owner_occupied",
             "ownership.owner_is_entity", "ownership.tenure_years")
    def available(self) -> bool: return False


# Registry, in precedence order. Manual is inserted ahead of these at assemble
# time so a human observation always wins a tie.
DECLARED = [OverlayConnector(),
            FemaNfhlConnector(), UsgsSlopeConnector(), TceqCcnConnector(),
            OsrmDriveTimeConnector(), SchoolRatingConnector(), BroadbandConnector(),
            TwdbWellConnector(), GloMineralConnector(), CensusAcsConnector(),
            CountyCadConnector(), LocalCadConnector(),
            CountyClerkConnector(), TaxCollectorConnector(), RegridConnector()]


# ---------------------------------------------------------------- assembly ---

@dataclass
class Assembled:
    parcel: Parcel
    provenance: dict[str, FieldValue]
    unresolved: list[str]           # declared-but-unavailable fields, still None
    coverage: float                 # share of attempted fields that resolved

    # --- compliance views over the same provenance ---------------------------
    # These make a contract commitment demonstrable instead of promised. Each
    # reads the license already stamped on every field; none of them needs a
    # separate register that can drift out of sync with what was ingested.

    def restricted_fields(self) -> list[str]:
        """Fields whose VALUE may not appear in something handed to a client.
        The derived score is unaffected — that is our own work product."""
        return sorted(k for k, fv in self.provenance.items()
                      if not license_of(fv).redistributable)

    def purgeable_fields(self) -> list[str]:
        """Fields a vendor agreement would require us to destroy on termination.
        Everything else is public-source and stays."""
        return sorted(k for k, fv in self.provenance.items()
                      if license_of(fv).purge_on_termination)

    def attributions(self) -> list[str]:
        """Credits a delivered export is required to carry."""
        return sorted({a for fv in self.provenance.values()
                       if (a := license_of(fv).attribution)})


def license_of(fv: FieldValue) -> License:
    """A value with no license is treated as restricted, not as free. Same
    discipline as an unknown attribute: absence is never read as permission."""
    return fv.license or UNKNOWN_LICENSE


def purge_licensed(provenance: dict[str, FieldValue],
                   vendor: str | None = None) -> dict[str, FieldValue]:
    """Drop the fields a termination clause covers, returning what survives.

    `vendor` narrows the purge to one agreement's code (e.g. "regrid"), so
    ending one contract doesn't destroy another vendor's data or our own.
    Omit it to purge everything marked purge-on-termination."""
    keep = {}
    for k, fv in provenance.items():
        lic = license_of(fv)
        if lic.purge_on_termination and (vendor is None
                                         or lic.code == f"proprietary:{vendor}"):
            continue
        keep[k] = fv
    return keep


def assemble(ref: ParcelRef, connectors: list[Connector]) -> Assembled:
    """
    Run connectors in order; first non-None value for a field wins and records
    its provenance. Unknown fields are left None on purpose.
    """
    resolved: dict[str, FieldValue] = {}
    attempted: set[str] = set()
    unresolved: list[str] = []

    for conn in connectors:
        attempted.update(conn.fills)
        if not conn.available():
            unresolved.extend(f for f in conn.fills if f not in resolved)
            continue
        if conn.fills and all(f in resolved for f in conn.fills):
            continue                        # already known (e.g. hand-keyed) — skip the network call
        for key, fv in conn.fetch(ref).items():
            _check(key)
            if key not in resolved and fv.value is not None:
                # Stamp the connector's license unless the fetch set its own
                # (LocalCad reads per-county terms from the file). Doing it here
                # rather than in each fetch means a new connector cannot forget.
                if fv.license is None:
                    fv.license = conn.license
                resolved[key] = fv

    buckets: dict[str, dict[str, Any]] = {"parcel": {}, "ownership": {}, "location": {}}
    for key, fv in resolved.items():
        ns, field = _check(key)
        buckets[ns][field] = fv.value

    loc = LocationInputs(**buckets["location"]) if buckets["location"] else None
    own = Ownership(**buckets["ownership"])
    parcel = Parcel(county=ref.county, gross_acres=buckets["parcel"].pop("gross_acres", 0.0),
                    ownership=own, location=loc, **buckets["parcel"])

    attempted.discard("")  # guard
    coverage = len(resolved) / len(attempted) if attempted else 0.0
    unresolved = sorted(set(unresolved) - set(resolved))
    return Assembled(parcel, resolved, unresolved, round(coverage, 2))


def registry_report() -> str:
    lines = ["CONNECTOR REGISTRY", "=" * 60]
    for c in DECLARED:
        state = "LIVE " if c.available() else "backlog"
        lines.append(f"  [{state}] {c.name:<14} -> {', '.join(c.fills)}")
        lines.append(f"            {c.source}")
        lines.append(f"            license: {c.license.code}"
                     f"{'' if c.license.redistributable else '  (values NOT redistributable)'}")
    live = sum(c.available() for c in DECLARED)
    restricted = [c.name for c in DECLARED if not c.license.redistributable]
    lines.append("-" * 60)
    lines.append(f"  {live} live / {len(DECLARED)} declared. "
                 f"ManualConnector always available for hand-keyed input.")
    lines.append(f"  Every live source is public-domain, public-record, ODbL, or hand-keyed — "
                 f"nothing licensed is in the system today.")
    if restricted:
        lines.append(f"  Restricted (agreement required before wiring): {', '.join(restricted)}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(registry_report())
