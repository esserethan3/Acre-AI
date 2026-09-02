#!/usr/bin/env python3
"""
build_schools — school district boundaries and TEA accountability ratings.

    python3 platform/bulk/build_schools.py

Two files:

    data/overlays/school_districts.geojson   Census TIGERweb unified school
                                             districts for Texas (1,016), with
                                             GEOID, NAME and a join KEY
    data/facilities/tea_accountability.json  TEA's 2024-25 A-F accountability
                                             ratings by district, from the
                                             state open-data portal
                                             (data.texas.gov nui6-x374), with
                                             per-district campus rating counts

The engine has carried a school_rating input in its location sub-score since
the start, fed by a per-parcel connector that nothing ran at bulk scale and a
hand-kept ratings table that does not exist on this machine. This is the
statewide version: the boundary from the Census, the rating from TEA's own
release, joined on a normalised district name and, where two districts share
a name (Highland Park ISD in Dallas and in Potter; Northside ISD in Bexar and
in Wilbarger), on the county the parcel is in.

WHAT A RATING IS NOT. It is the district's overall grade for one school year
under TEA's accountability manual, which weights STAAR results, growth and
graduation; it moves year to year, campuses inside a district vary by two
letters, and attendance zones are not district boundaries. The popup shows
the district's letter and the spread of its campuses, and says which year.
"""
from __future__ import annotations
import json, os, re, ssl, sys, urllib.parse, urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import simplify_geometry, bbox  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OVERLAYS = os.path.join(ROOT, "data", "overlays")
FACILITIES = os.path.join(ROOT, "data", "facilities")
_CA = "/root/.ccr/ca-bundle.crt"
TIGER = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/School/MapServer/0/query"
SODA = "https://data.texas.gov/resource/nui6-x374.json"
YEAR = "2024-25"


def _get(url: str, params: dict | None = None, timeout: int = 300) -> str:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    u = url + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (acre-schools)"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.read().decode("utf-8", "replace")


def district_key(name: str) -> str:
    """'Cypress-Fairbanks Independent School District' and 'CYPRESS-FAIRBANKS ISD'
    both become CYPRESSFAIRBANKS."""
    s = (name or "").upper()
    s = re.sub(r"\b(INDEPENDENT|CONSOLIDATED|COMMON|SCHOOL|DISTRICT|ISD|CISD|CSD|RURAL|HIGH)\b", " ", s)
    return re.sub(r"[^A-Z0-9]", "", s)


def _esri_to_geojson(geom: dict) -> dict | None:
    """Esri rings -> GeoJSON. Esri outer rings run clockwise, holes anticlockwise."""
    rings = (geom or {}).get("rings") or []
    outers, holes = [], []
    for r in rings:
        if len(r) < 4:
            continue
        area = sum((r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]) for i in range(len(r) - 1))
        (holes if area > 0 else outers).append(r)
    if not outers:
        return None
    polys = [[o] for o in outers]
    for h in holes:
        # attach to the first outer whose bbox contains the hole's first vertex
        hx, hy = h[0]
        for p in polys:
            xs = [q[0] for q in p[0]]; ys = [q[1] for q in p[0]]
            if min(xs) <= hx <= max(xs) and min(ys) <= hy <= max(ys):
                p.append(h)
                break
    return ({"type": "Polygon", "coordinates": polys[0]} if len(polys) == 1
            else {"type": "MultiPolygon", "coordinates": polys})


def build_boundaries(tol_m: float = 50.0) -> list:
    feats, offset = [], 0
    while True:
        d = json.loads(_get(TIGER, {"where": "STATE='48'", "outFields": "GEOID,NAME,BASENAME,LOGRADE,HIGRADE",
                                    "outSR": "4326", "f": "json", "orderByFields": "GEOID",
                                    "maxAllowableOffset": "0.0003", "geometryPrecision": "5",
                                    "resultRecordCount": 500, "resultOffset": offset}))
        got = d.get("features")
        if got is None:
            raise SystemExit(f"TIGERweb school districts: no features at offset {offset} — {str(d)[:120]}")
        for f in got:
            a = f.get("attributes") or {}
            g = simplify_geometry(_esri_to_geojson(f.get("geometry")), tol_m, nd=5)
            if g is None:
                continue
            props = {"GEOID": a.get("GEOID"), "NAME": (a.get("NAME") or "").strip(),
                     "KEY": district_key(a.get("NAME") or ""),
                     "GRADES": f"{a.get('LOGRADE') or ''}-{a.get('HIGRADE') or ''}"}
            ff = {"type": "Feature", "properties": props, "geometry": g}
            bb = bbox(g)
            if bb:
                ff["bbox"] = [round(v, 5) for v in bb]
            feats.append(ff)
        if len(got) < 500:
            break
        offset += 500
    return feats


def build_ratings() -> dict:
    rows = []
    for offset in range(0, 40000, 5000):
        page = json.loads(_get(SODA, {"$limit": 5000, "$offset": offset}))
        rows += page
        if len(page) < 5000:
            break
    out: dict = {}
    campuses: dict = {}
    for r in rows:
        dn = r.get("district_number")
        if not dn:
            continue
        if (r.get("school_type") or "") == "District":
            out.setdefault(district_key(r.get("district") or ""), []).append({
                "district_number": dn, "district": r.get("district"), "county": (r.get("county") or "").upper(),
                "charter": r.get("charter"), "overall_rating": r.get("overall_rating"),
                "overall_score": r.get("overall_score"), "students": r.get("number_of_students"),
                "economically_disadvantaged": r.get("economically_disadvantaged"), "year": YEAR})
        elif r.get("campus_number"):
            c = campuses.setdefault(dn, {})
            g = (r.get("overall_rating") or "?")[:1]
            c[g] = c.get(g, 0) + 1
    for key, lst in out.items():
        for d in lst:
            d["campuses"] = campuses.get(d["district_number"], {})
    return out


def main() -> None:
    os.makedirs(OVERLAYS, exist_ok=True); os.makedirs(FACILITIES, exist_ok=True)
    feats = build_boundaries()
    dest = os.path.join(OVERLAYS, "school_districts.geojson")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    ratings = build_ratings()
    keys = {f["properties"]["KEY"] for f in feats}
    matched = sum(1 for k in keys if k in ratings)
    with open(os.path.join(OVERLAYS, "school_districts.meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"source": "Census TIGERweb, Unified School Districts (current vintage), Texas",
                   "source_url": TIGER.replace("/query", ""),
                   "note": ("District boundaries, not attendance zones. KEY is the normalised name used to join "
                            f"TEA ratings; {matched} of {len(keys)} boundary names matched a rated district. "
                            "Where two districts share a name the parcel's county decides at stamp time."),
                   "retrieved": date.today().isoformat(), "features": len(feats),
                   "simplify_tolerance_m": 50.0}, fh, indent=1)
    rdest = os.path.join(FACILITIES, "tea_accountability.json")
    with open(rdest, "w", encoding="utf-8") as fh:
        json.dump({"_source": f"TEA School Year {YEAR} Statewide Accountability Ratings, data.texas.gov nui6-x374",
                   "_retrieved": date.today().isoformat(), "_year": YEAR,
                   "_note": ("District overall A-F rating and score, with a count of campuses by letter. One "
                             "year's grade under TEA's accountability manual — it moves, campuses vary, and "
                             "attendance zones are not district lines."),
                   "districts": ratings}, fh, indent=0)
    n_d = sum(len(v) for v in ratings.values())
    print(f"  school_districts.geojson   {len(feats):>5,} boundaries  {os.path.getsize(dest)/1e6:.1f} MB")
    print(f"  tea_accountability.json    {n_d:>5,} rated districts, {matched} of {len(keys)} boundary names joined")


if __name__ == "__main__":
    main()
