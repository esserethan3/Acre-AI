#!/usr/bin/env python3
"""
build_schools — school district boundaries and TEA accountability ratings.

    python3 platform/bulk/build_schools.py                       # both files
    python3 platform/bulk/build_schools.py --ratings             # the newest ratings, over the boundaries on file
    python3 platform/bulk/build_schools.py --ratings --book F    # the same out of the agency's workbook at F

Two files:

    data/overlays/school_districts.geojson   Census TIGERweb unified school
                                             districts for Texas (1,016), with
                                             GEOID, NAME and a join KEY
    data/facilities/tea_accountability.json  TEA's A-F accountability ratings
                                             by the district's State number,
                                             from the agency's own workbook of
                                             the year, with the count of
                                             campuses by letter and, for a
                                             district on the map, its name
                                             there and the counties it reaches

The boundary is the Census', the rating the agency's own release (until 2026-12-31 it came from the State's open-data
portal, which stops at 2024-25). `number_of` finds the agency's row for each boundary once, here: by the name's
letters, and where two districts share a name (Highland Park ISD in Dallas and in Potter, Northside ISD in Bexar and
in Wilbarger) by the county that the drawing lies in. platform/etl/schoolratings.py reads the table.

WHAT A RATING IS NOT. It is the district's overall grade for one school year
under TEA's accountability manual, which weights STAAR results, growth and
graduation; it moves year to year, campuses inside a district vary by two
letters, and attendance zones are not district boundaries. The popup shows
the district's letter and the spread of its campuses, and says which year.
"""
from __future__ import annotations
import argparse, io, json, os, re, ssl, sys, urllib.error, urllib.parse, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import county_shapes, schoolratings  # noqa: E402
from tx_geom import simplify_geometry, bbox  # noqa: E402

OVERLAYS = os.path.join(ROOT, "data", "overlays")
FACILITIES = os.path.join(ROOT, "data", "facilities")
_CA = "/root/.ccr/ca-bundle.crt"
TIGER = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/School/MapServer/0/query"
BOOK = ("https://tea.texas.gov/school-and-district-leaders/accountability/academic-accountability/"
        "performance-reporting/{year}-statewide-multi-year-ratings-spreadsheet.xlsx")
# The map's district names that the agency writes otherwise.
SPELLED = {"LAPOYNER": "LAPOYNOR", "HAMLIN": "HAMLINCOLLEGIATE",
           "SCHERTZCIBOLOUNIVERSALCITY": "SCHERTZCIBOLOUCITY"}


def _get(url: str, params: dict | None = None, timeout: int = 300) -> bytes:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    u = url + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (compatible; records-reader)"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.read()


def district_key(name: str) -> str:
    """'Cypress-Fairbanks Independent School District' and 'CYPRESS-FAIRBANKS ISD' both become CYPRESSFAIRBANKS, 'Fort
    Davis' and 'FT DAVIS' FTDAVIS, and 'Hamlin' the HAMLINCOLLEGIATE that the agency calls it."""
    s = (name or "").upper()
    s = re.sub(r"\b(INDEPENDENT|CONSOLIDATED|COMMON|MUNICIPAL|SCHOOL|DISTRICT|ISD|CISD|CSD|MSD|RURAL|HIGH)\b", " ", s)
    s = re.sub(r"\bMOUNTAIN\b", "MT", re.sub(r"\bFORT\b", "FT", s))
    s = re.sub(r"[^A-Z0-9]", "", s)
    return SPELLED.get(s, s)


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


def read_book(body: bytes) -> tuple[int, dict[str, dict]]:
    """(the newest year in the agency's workbook, {the district's State number: its row of that year}), charter
    districts too."""
    import openpyxl
    book = openpyxl.load_workbook(io.BytesIO(body), read_only=True)
    year = max(int(m.group(1)) for n in book.sheetnames if (m := re.fullmatch(r"(20\d\d) State Summary", n)))
    rows = book[f"{year} State Summary"].iter_rows(values_only=True)
    head = [" ".join(str(c or "").split()) for c in next(rows)]
    out: dict[str, dict] = {}
    campuses: dict[str, dict] = {}
    for cells in rows:
        r = dict(zip(head, cells))
        if not (number := str(r["District Number"] or "").strip("' ")):
            continue
        letter = str(r["Overall Rating"] or "Not Rated")
        if r["School Type"] == "District":
            score, students = str(r["Overall Score"] or ""), str(r["Number of Students"] or "")
            out[number] = {"district": r["District"], "county": r["County"], "charter": r["Charter"],
                           "rating": letter if len(letter) == 1 else None,
                           "score": int(score) if score.isdigit() else None,
                           "students": int(students) if students.isdigit() else None}
        else:
            c = campuses.setdefault(number, {})
            c[letter[0]] = c.get(letter[0], 0) + 1
    return year, {n: {**r, "campuses": campuses.get(n, {})} for n, r in out.items()}


def reaches(geom: dict) -> list[str]:
    """The counties that a district's land lies in, the one with most of it first: by a grid of points over its drawing,
    about four hundred of them on its land."""
    from shapely import contains_xy, prepare
    from shapely.geometry import shape
    land = shape(geom)
    prepare(land)
    x0, y0, x1, y1 = land.bounds
    step = (land.area / 400) ** 0.5
    seen: dict[str, int] = {}
    for i in range(int((x1 - x0) / step) + 1):
        for j in range(int((y1 - y0) / step) + 1):
            x, y = x0 + (i + 0.5) * step, y0 + (j + 0.5) * step
            if contains_xy(land, x, y) and (name := county_shapes.county_of(x, y)):
                seen[name] = seen.get(name, 0) + 1
    return sorted(seen, key=lambda n: -seen[n])


def number_of(key: str, counties: list[str], rows: dict[str, dict]) -> str | None:
    """The State's number of the district that a boundary draws: the only one of its name that is no charter school's,
    or of several the one whose home county the drawing lies in."""
    named = [n for n, r in rows.items() if r["charter"] != "Yes" and district_key(r["district"]) == key]
    if len(named) > 1:
        home = [c.upper() for c in counties]
        named = [n for n in named if str(rows[n]["county"]).upper() in home]
    return named[0] if len(named) == 1 else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ratings", action="store_true", help="only the ratings; the boundaries on file stay")
    ap.add_argument("--book", help="the agency's workbook, already fetched")
    a = ap.parse_args()
    os.makedirs(OVERLAYS, exist_ok=True); os.makedirs(FACILITIES, exist_ok=True)
    dest = os.path.join(OVERLAYS, "school_districts.geojson")
    if a.ratings:
        with open(dest, encoding="utf-8") as fh:
            feats = json.load(fh)["features"]
    else:
        feats = build_boundaries()
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
        with open(os.path.join(OVERLAYS, "school_districts.meta.json"), "w", encoding="utf-8") as fh:
            json.dump({"source": "Census TIGERweb, Unified School Districts (current vintage), Texas",
                       "source_url": TIGER.replace("/query", ""),
                       "note": "District boundaries, not attendance zones. KEY is the name's letters, by which "
                               "build_schools finds the district's row in the agency's ratings.",
                       "retrieved": date.today().isoformat(), "features": len(feats),
                       "simplify_tolerance_m": 50.0}, fh, indent=1)
    now, body = date.today().year, b""
    if a.book:
        with open(a.book, "rb") as fh:
            body = fh.read()
    for posted in () if a.book else (now, now - 1):
        try:
            body = _get(BOOK.format(year=posted))
            break
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    if not body:
        raise SystemExit("the agency has no ratings workbook of this year or the last at the known address")
    (year, rows), taken = read_book(body), set()
    for f in feats:
        p = f["properties"]
        counties = reaches(f["geometry"])
        number = number_of(district_key(p["NAME"]), counties, rows)
        if number is None or number in taken:
            print(f"  no row of its own in the ratings for {p['NAME']}")
            continue
        taken.add(number)
        rows[number].update(name=schoolratings.pretty(p["NAME"]), counties=counties)
    dest = schoolratings.PATH
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"_source": f"Texas Education Agency, {year} statewide ratings workbook",
                   "_url": BOOK.format(year=year), "_retrieved": date.today().isoformat(),
                   "_year": f"{year - 1}-{year % 100:02d}",
                   "_note": ("District overall A-F rating and score, with a count of campuses by letter. One "
                             "year's grade under TEA's accountability manual: it moves, campuses vary, and "
                             "attendance zones are not district lines."),
                   "districts": rows}, fh, indent=0)
    print(f"  tea_accountability.json    {len(rows):,} districts, {len(taken):,} of {len(feats):,} on the map")


if __name__ == "__main__":
    main()
