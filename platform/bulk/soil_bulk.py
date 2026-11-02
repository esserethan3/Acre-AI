#!/usr/bin/env python3
"""
soil_bulk — what soil is each parcel on, and will it take a septic field?

    python3 platform/bulk/soil_bulk.py --county Freestone [--dry-run]
    python3 platform/bulk/soil_bulk.py --all

Source: USDA NRCS Soil Data Access (SSURGO), two queries per county:
  1. the survey area's map-unit polygons as WKT, paged by mupolygonkey
     (cached in cad_local/.soils_<County>.json so a re-run costs nothing)
  2. per map unit, the dominant component's Texas septic interpretation
     ("ENG - Septic Tank Absorption Fields (TX)"), hydrologic group and the
     shallowest restrictive layer

Written per parcel (centroid in a map-unit polygon):
    parcel.soil_mukey            SSURGO map-unit key
    parcel.soil_unit             e.g. "Tabor fine sandy loam, 1 to 3 percent slopes"
    parcel.septic_suitability    Not limited | Somewhat limited | Very limited | Not rated
    parcel.hydrologic_group      A B C D or dual (A/D ...); D drains worst
    parcel.restrictive_depth_cm  depth to bedrock/pan where SSURGO records one
    parcel.soil_slope_pct        the component's representative slope (slope_r):
                                 a map-unit figure, not a survey of the tract,
                                 and the only statewide slope the platform has
    parcel.drainage_class        "Well drained", "Poorly drained", ...

WHAT THE RATING IS. NRCS rates the dominant component's suitability for a
conventional absorption field from percolation, depth to water table and
rock, slope and flooding. "Very limited" is the county's whole design world
in one word: aerobic spray or drip instead of a gravity field, larger
disposal areas, sometimes the difference between a half-acre lot that works
and one that does not. It is NOT a site evaluation — 30 TAC 285.30 requires
one per lot — and it says nothing a soil boring would contradict on a
specific parcel; it says what the map unit usually is.

WHAT "NOT MAPPED" MEANS. Water bodies, some urban land and unmapped survey
areas carry no rating; the fields are left absent, not "Not limited".
"""
from __future__ import annotations
import argparse, json, os, re, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import _in_geom                                   # noqa: E402

SDA = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
_CA = "/root/.ccr/ca-bundle.crt"
PAGE = 1000
CELL = 0.02
SEPTIC_RULE = "ENG - Septic Tank Absorption Fields (TX)"


def sda(query: str, timeout: int = 240) -> list:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    body = urllib.parse.urlencode({"query": query, "format": "JSON"}).encode()
    req = urllib.request.Request(SDA, data=body, headers={"User-Agent": "Mozilla/5.0 (acre-soil)"})
    # Soil Data Access answers 400 and 500 in bursts of a few minutes (Harris
    # and El Paso both lost their pass to one); six tries with a capped
    # backoff outlast a burst, and a real outage still surfaces.
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                d = json.loads(r.read().decode("utf-8", "replace") or "{}")
                return d.get("Table") or []
        except Exception:
            if attempt == 5:
                raise
            time.sleep(min(60, 3 * 2 ** attempt))
    return []


_LEGEND: list | None = None


def _legend() -> list:
    """Every Texas survey area, once per process: [(symbol, [county, ...]), ...]."""
    global _LEGEND
    if _LEGEND is None:
        rows = sda("SELECT areasymbol, areaname FROM legend WHERE areasymbol LIKE 'TX%'")
        out = []
        for sym, name in rows:
            n = re.sub(r",?\s*Texas\s*$", "", name or "")
            n = re.sub(r"\(?\bMain Part\b\)?", "", n)
            if "Count" not in n:
                continue                    # Big Bend and Guadalupe Mountains national parks
            n = re.sub(r"\bCounties\b|\bCounty\b", "", n)
            parts = [p.strip() for p in re.split(r",|\band\b", n) if p.strip()]
            # Spaces dropped on both sides: SSURGO writes "Liveoak County".
            out.append((sym, [p.lower().replace(" ", "") for p in parts]))
        _LEGEND = out
    return _LEGEND


def survey_areas(county: str) -> list[str]:
    """SSURGO survey-area symbols for a county — usually one (TX161), sometimes
    a main part and an outlying part (Culberson, Hudspeth, Brewster...), and
    for 22 counties a survey shared with a neighbour ("Ector and Crane
    Counties, Texas", "Camp, Franklin, Morris, and Titus Counties, Texas").
    Matched on the whole county name, never a substring — Ward is not in
    "Edwards and Real Counties"."""
    c = county.lower().replace(" ", "")
    return sorted(sym for sym, names in _legend() if c in names)


_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def parse_wkt(wkt: str) -> dict | None:
    """POLYGON / MULTIPOLYGON WKT -> GeoJSON geometry (no shapely)."""
    s = wkt.strip()
    if s.startswith("MULTIPOLYGON"):
        body = s[len("MULTIPOLYGON"):].strip()[1:-1]
        polys = []
        depth, start = 0, None
        for i, ch in enumerate(body):
            if ch == "(":
                if depth == 0:
                    start = i
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    polys.append(_rings(body[start:i + 1]))
        return {"type": "MultiPolygon", "coordinates": polys}
    if s.startswith("POLYGON"):
        return {"type": "Polygon", "coordinates": _rings(s[len("POLYGON"):].strip())}
    return None


def _rings(poly: str) -> list:
    rings = []
    for ring in re.findall(r"\(([^()]+)\)", poly):
        nums = _NUM.findall(ring)
        rings.append([[round(float(nums[i]), 6), round(float(nums[i + 1]), 6)] for i in range(0, len(nums) - 1, 2)])
    return rings


def _bbox(g: dict):
    xs, ys = [], []
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    for rings in polys:
        for x, y in rings[0]:
            xs.append(x); ys.append(y)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def pull_polygons(symbols: list[str]) -> list:
    """[(mukey, geometry, bbox)] for every map-unit polygon in the survey areas."""
    out = []
    for sym in symbols:
        last = 0
        while True:
            rows = sda(f"SELECT TOP {PAGE} mupolygonkey, mukey, mupolygongeo.STAsText() AS wkt "
                       f"FROM mupolygon WHERE areasymbol='{sym}' AND mupolygonkey > {last} ORDER BY mupolygonkey")
            for key, mukey, wkt in rows:
                g = parse_wkt(wkt)
                if g:
                    bb = _bbox(g)
                    if bb:
                        out.append((str(mukey), g, bb))
                last = int(key)
            if len(rows) < PAGE:
                break
    return out


DWELLING_RULE = "ENG - Dwellings W/O Basements"


def dwelling_ratings(syms: str) -> dict:
    """cokey -> (rating, worst reason) for the dwellings-without-basements
    interpretation: 'Very limited' with 'Shrink-swell' is the Blackland Prairie's
    foundation fact. The rating is the rule's depth-0 row; the reason the
    depth-1 row with the highest limitation value, 'Not rated' ones dropped."""
    rows = sda(
        "SELECT c.cokey, i.ruledepth, i.interphrc, i.interphr "
        "FROM legend l INNER JOIN mapunit m ON m.lkey=l.lkey INNER JOIN component c ON c.mukey=m.mukey "
        f"INNER JOIN cointerp i ON i.cokey=c.cokey AND i.mrulename='{DWELLING_RULE}' "
        f"WHERE l.areasymbol IN ({syms}) AND c.majcompflag='Yes'")
    rating: dict = {}
    reason: dict = {}
    for cokey, depth, cls, value in rows:
        cokey = str(cokey)
        if str(depth) == "0":
            rating[cokey] = cls
        elif cls and not str(cls).lower().startswith("not rated"):
            v = float(value or 0)
            if cokey not in reason or v > reason[cokey][0]:
                reason[cokey] = (v, cls)
    return {k: (rating[k], (reason.get(k) or (0, None))[1]) for k in rating}


def pull_ratings(symbols: list[str]) -> dict:
    """mukey -> (muname, septic rating, hydrologic group, restrictive depth cm,
    slope, drainage, farmland class, dwelling rating, dwelling limitation) for
    the DOMINANT component (largest comppct_r) of each map unit."""
    syms = ",".join(f"'{s}'" for s in symbols)
    rows = sda(
        "SELECT m.mukey, m.muname, c.compname, c.comppct_r, c.hydgrp, i.interphrc, "
        "(SELECT MIN(r.resdept_r) FROM corestrictions r WHERE r.cokey=c.cokey) AS resdept, "
        "c.slope_r, c.drainagecl, m.farmlndcl, c.cokey "
        "FROM legend l INNER JOIN mapunit m ON m.lkey=l.lkey INNER JOIN component c ON c.mukey=m.mukey "
        f"LEFT JOIN cointerp i ON i.cokey=c.cokey AND i.mrulename='{SEPTIC_RULE}' AND i.ruledepth=0 "
        f"WHERE l.areasymbol IN ({syms}) AND c.majcompflag='Yes'")
    dwell = dwelling_ratings(syms)
    best: dict = {}
    for mukey, muname, comp, pct, hydgrp, rating, resdept, slope_r, drain, farmland, cokey in rows:
        pct = float(pct or 0)
        if str(mukey) not in best or pct > best[str(mukey)][0]:
            dr, dl = dwell.get(str(cokey), (None, None))
            best[str(mukey)] = (pct, muname, rating, hydgrp, resdept, slope_r, drain, farmland, dr, dl)
    return {k: v[1:] for k, v in best.items()}


RATING_FIELDS = 9       # (muname, rating, hydgrp, resdept, slope_r, drainagecl, farmlndcl, dwelling rating, dwelling limitation)
SOIL_FIELDS = ("parcel.soil_mukey", "parcel.soil_unit", "parcel.septic_suitability", "parcel.hydrologic_group",
               "parcel.restrictive_depth_cm", "parcel.soil_slope_pct", "parcel.drainage_class", "parcel.farmland_class",
               "parcel.dwelling_suitability", "parcel.dwelling_limitation")


class TreeIndex:
    """Every parcel against every map-unit polygon in one bulk STRtree query.

    The Grid below walks each candidate polygon's rings once per parcel;
    Collin County (387,673 parcels, 12,000 map units) took thirteen minutes
    in it. shapely's tree answers "which polygon contains each of these
    points" in C for all points at once — same polygons, same answer, well
    under a minute. Grid stays as the fallback when shapely is missing."""

    def __init__(self, polys: list):
        import numpy as np
        from shapely import STRtree
        from shapely.geometry import shape
        self.np, self.keys, geoms = np, [], []
        for key, g, _bb in polys:
            try:
                geom = shape(g)
            except Exception:
                continue
            if geom.is_empty:
                continue
            self.keys.append(key); geoms.append(geom)
        self.tree = STRtree(geoms) if geoms else None

    def lookup_many(self, lons: list, lats: list) -> list:
        """[mukey or None] per point — the first containing polygon."""
        import shapely
        out = [None] * len(lons)
        if self.tree is None or not lons:
            return out
        pts = shapely.points(self.np.asarray(lons, dtype=float), self.np.asarray(lats, dtype=float))
        pi, gi = self.tree.query(pts, predicate="within")
        for a, b in zip(pi.tolist(), gi.tolist()):
            if out[a] is None:
                out[a] = self.keys[b]
        return out


def make_index(polys: list):
    try:
        return TreeIndex(polys)
    except ImportError:
        return Grid(polys)


class Grid:
    def __init__(self, polys: list, cell: float = CELL):
        self.cell, self.grid, self.polys = cell, {}, polys
        for i, (_, _, bb) in enumerate(polys):
            for ci in range(int(bb[0] // cell), int(bb[2] // cell) + 1):
                for cj in range(int(bb[1] // cell), int(bb[3] // cell) + 1):
                    self.grid.setdefault((ci, cj), []).append(i)

    def lookup(self, lon: float, lat: float) -> str | None:
        for i in self.grid.get((int(lon // self.cell), int(lat // self.cell)), ()):
            mukey, g, bb = self.polys[i]
            if bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3] and _in_geom(lon, lat, g):
                return mukey
        return None

    def lookup_many(self, lons: list, lats: list) -> list:
        return [self.lookup(lon, lat) for lon, lat in zip(lons, lats)]


def run(path: str, cad_dir: str, dry: bool = False) -> dict:
    county = os.path.basename(path)[:-5]
    # Streamed, not loaded: centroids are all the pass reads, and Bexar and
    # Dallas loaded whole were killed at eight gigabytes in this very pass.
    data, st = cadio.read_lite(path, ("location.lon", "location.lat"))
    # Ratings are cached (a few KB); the polygons are NOT — a county's map
    # units run 25 MB as JSON, 254 counties would be six gigabytes of cache
    # for a pull that costs ten seconds, and the survey is re-issued yearly.
    cache = os.path.join(cad_dir, f".soils_{county}.json")
    ratings = None
    if os.path.exists(cache):
        with open(cache) as fh:
            c = json.load(fh)
        ratings = {k: tuple(v) for k, v in c["ratings"].items()}
        symbols = c["symbols"]
        # A cache from before slope and drainage were pulled is re-pulled,
        # not padded: the columns cost nothing and a None would read as
        # "SSURGO has no slope here", which is a different fact.
        if ratings and len(next(iter(ratings.values()))) != RATING_FIELDS:
            ratings = None
    if ratings is None:
        symbols = survey_areas(county)
        if not symbols:
            raise SystemExit(f"no SSURGO survey area named for {county} County")
        ratings = pull_ratings(symbols)
        with open(cache, "w") as fh:
            json.dump({"symbols": symbols, "ratings": ratings}, fh, separators=(",", ":"))
    polys = pull_polygons(symbols)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    keys = make_index(polys).lookup_many([r["location.lon"] for r in recs], [r["location.lat"] for r in recs])
    n = hit = rated = 0
    counts: dict = {}
    for rec, mukey in zip(recs, keys):
        n += 1
        if mukey is None:
            for k in ("parcel.soil_mukey", "parcel.soil_unit", "parcel.septic_suitability",
                      "parcel.hydrologic_group", "parcel.restrictive_depth_cm",
                      "parcel.soil_slope_pct", "parcel.drainage_class", "parcel.farmland_class",
                      "parcel.dwelling_suitability", "parcel.dwelling_limitation"):
                rec.pop(k, None)
            continue
        hit += 1
        # THE MAP-UNIT KEY IS NOW KEPT, and the reason it was dropped was a
        # measurement taken on the wrong thing. The old note put the cost at
        # 800 MB over twelve million records; that is the UNCOMPRESSED JSON
        # figure, and county files are written gzipped. Measured on Bandera
        # (33,200 stamped records, same serializer both ways) four extra
        # fields cost 3.9 bytes per record gzipped — about 114 MB across the
        # whole 19 GB of cad_local. The key is the authoritative join to
        # SSURGO's own tables (build_soil_water.py reads muaggatt by mukey),
        # and paying 114 MB to stop joining on a map-unit NAME is the right
        # trade. The drainage class is still dropped here because the water
        # store carries it per map unit alongside the wettest component, which
        # is the figure a dominant-condition column hides.
        rec.pop("parcel.drainage_class", None)
        rec["parcel.soil_mukey"] = str(mukey)
        r = ratings.get(mukey)
        if r:
            muname, rating, hydgrp, resdept, slope_r, drain, farmland, dwelling, limitation = (tuple(r) + (None,) * 5)[:RATING_FIELDS]
            rec["parcel.soil_unit"] = muname
            # The dwellings-without-basements interpretation: what a slab meets.
            # 'Very limited — Shrink-swell' is the Blackland Prairie's foundation
            # bill; the limitation is written only beside a rating.
            rec.pop("parcel.dwelling_suitability", None); rec.pop("parcel.dwelling_limitation", None)
            if dwelling and not str(dwelling).lower().startswith("not rated"):
                rec["parcel.dwelling_suitability"] = dwelling
                if limitation:
                    rec["parcel.dwelling_limitation"] = limitation
            # USDA's farmland classification of the map unit — "Prime farmland",
            # "Farmland of statewide importance", "Prime farmland if irrigated"
            # ... — a NEPA/USDA-financing fact and the ag-value context; "Not
            # prime farmland" is not written (absence with a soil unit means not
            # prime).
            fc = (farmland or "").strip()
            if fc and not fc.lower().startswith("not prime"):
                rec["parcel.farmland_class"] = fc
            else:
                rec.pop("parcel.farmland_class", None)
            if slope_r is not None:
                rec["parcel.soil_slope_pct"] = float(slope_r)
            else:
                rec.pop("parcel.soil_slope_pct", None)
            if rating:
                rec["parcel.septic_suitability"] = rating
                rated += 1
                counts[rating] = counts.get(rating, 0) + 1
            else:
                rec.pop("parcel.septic_suitability", None)
            if hydgrp:
                rec["parcel.hydrologic_group"] = hydgrp
            else:
                rec.pop("parcel.hydrologic_group", None)
            if resdept is not None:
                rec["parcel.restrictive_depth_cm"] = float(resdept)
            else:
                rec.pop("parcel.restrictive_depth_cm", None)
    if not dry:
        cadio.stamp(path, data, st, drop=SOIL_FIELDS)      # the light records carry the stamps
    return {"parcels": n, "mapped": hit, "rated": rated, "polygons": len(polys), "symbols": symbols, "counts": counts}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = cadio.county_paths(a.cad_dir, a.county)
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.cad_dir, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  mapped {r['mapped']:9,d}  rated {r['rated']:9,d}  "
              f"{r['polygons']:6,d} polygons {r['symbols']}  {r['counts']}  ({time.time()-t0:.0f}s"
              f"{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()
