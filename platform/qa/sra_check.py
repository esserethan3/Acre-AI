"""Re-read the Seismic Response Area row at each golden parcel from the Railroad Commission's own shapefiles, apart from
the builder (round 6, step 54).

The three zips RRC's Seismicity Response page links (Northern Culberson-Reeves, December 2022; Gardendale, December 18,
2022; Stanton, January 2022) are read with pyshp: each file is one ring, its radius from the file's name, its CRS from
the file's own .prj. The ring's line is closed into a polygon in EPSG:3083 (Texas Centric Albers, metres) and the
centroid is set against it: inside an area, the innermost ring holding it; outside, how far it lies from each area's
outermost ring, for those within 25 km. Writes the row's phrase for each and says whether the row as rendered carries it.

    python3 platform/qa/sra_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
import io
import re
import sys
import zipfile
from typing import Any, cast

import pyproj
import shapefile
from shapely.geometry import Point, Polygon

import qa_common as qa

ZIPS = (("Northern Culberson-Reeves", "https://www.rrc.texas.gov/media/nahnjcrr/shapefiles-of-the-ncr-sra-dec-2022.zip"),
        ("Gardendale", "https://www.rrc.texas.gov/media/qkqpeuhi/shapefiles-gardendale-sra-12-18-2022.zip"),
        ("Stanton", "https://www.rrc.texas.gov/media/3yqfeprv/stanton-sra-shapefiles.zip"))
RING = re.compile(r"(?<!\d)(4_5|9|15|25)_?km", re.I)
ALBERS = pyproj.CRS.from_epsg(3083)
NEAR_M = 25_000


def rings() -> dict[str, list[tuple[float, Polygon]]]:
    out: dict[str, list[tuple[float, Polygon]]] = {}
    for area, url in ZIPS:
        z = zipfile.ZipFile(io.BytesIO(qa.get(url)))
        for name in z.namelist():
            m = RING.search(name)
            if not name.lower().endswith(".shp") or not m:
                continue
            stem = name[:-4]
            prj = z.read(stem + ".prj").decode("utf-8", "replace")
            to_albers = pyproj.Transformer.from_crs(pyproj.CRS.from_wkt(prj), ALBERS, always_xy=True)
            r = shapefile.Reader(shp=io.BytesIO(z.read(name)), shx=io.BytesIO(z.read(stem + ".shx")), dbf=io.BytesIO(z.read(stem + ".dbf")))
            pts = [to_albers.transform(x, y) for s in cast(Any, r.shapes()) for x, y in s.points]   # every shape present, its points flat (x, y)
            out.setdefault(area, []).append((float(m.group(1).replace("_", ".")), Polygon(pts)))
    return {a: sorted(v, key=lambda t: t[0]) for a, v in out.items()}


def phrases(lat: float, lon: float, areas: dict) -> list[str]:
    """The row's statements as the rings give them: each area the point lies inside, with its rings; each within
    25 km that it lies outside, nearest first; and, outside every area, the clause whole up to its source note
    (2026-12-13)."""
    x, y = pyproj.Transformer.from_crs(4326, ALBERS, always_xy=True).transform(lon, lat)
    pt = Point(x, y)
    inside, rings_of, outside = [], [], []
    for area, rs in areas.items():
        holding = [km for km, poly in rs if poly.contains(pt)]
        if holding:
            inside.append(f"inside the Railroad Commission's {area} Seismic Response Area, inside its {min(holding):g} km ring")
            rings_of.append(f"the area's rings are {', '.join(f'{km:g}' for km in sorted({k for k, _ in rs}))} km")
        else:
            km, poly = rs[-1]
            d = poly.exterior.distance(pt)
            if d <= NEAR_M:
                outside.append((d, area, km))
    said = []
    for i, (d, area, km) in enumerate(sorted(outside)):
        # the Commission is named once: by the first area outside, or before it by an area the point is inside
        whose = "its" if i else "the" if inside else "the Railroad Commission's"
        said.append(f"{d / 1000:.1f} km outside {whose} {area} Seismic Response Area (its outermost, {km:g} km ring)")
    out = inside + rings_of + said
    if said and not inside:
        joined = said[0] if len(said) == 1 else ", ".join(said[:-1]) + ", and " + said[-1]
        out.append(f"seismic response area: the centroid lies {joined} (RRC Seismicity Response page shapefiles")
    return out


def main() -> int:
    areas = rings()
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        ph = phrases(lat, lon, areas)
        line = p["lines"].get("seismic_response_area")
        results.append(qa.compare(name, "seismic_response_area", line, ph, silent=not ph))
    print({a: [km for km, _ in rs] for a, rs in areas.items()})
    return qa.report(results, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
