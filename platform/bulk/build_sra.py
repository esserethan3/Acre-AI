#!/usr/bin/env python3
"""The Railroad Commission's Seismic Response Areas → data/overlays/sra.geojson (+ .meta.json).

    python3 platform/bulk/build_sra.py [--no-download]

WHAT. RRC's Seismicity Response page names three areas where it manages disposal-well injection after earthquakes:
Gardendale (between Odessa and Midland), Northern Culberson-Reeves, and Stanton (Martin County). Each is published as
rings about the area's earthquakes — 4.5, 9, 15 and 25 km for Gardendale and Northern Culberson-Reeves, 4.5 and 9 km
for Stanton — as shapefiles on that page, one ring a file. The plan this follows expected geometry only for Northern
Culberson-Reeves; RRC publishes it for all three, so nothing here is digitised.

WHAT IS KEPT, per ring: the area, the ring's radius in km (from the file's name), the kind the file's own label gives
it — a response area or, for Gardendale's 15 and 25 km rings, an "investigation region" — the label exactly as RRC
wrote it (typing slips included: "INVESTIGARION", "JAN 2222"), and the zip it came from with its sha256. The files are
boundary LINES in NAD27 Texas Statewide Mapping System ("NAD27 / Shackleford"); each is reprojected to WGS84 with
pyproj, whose chosen datum transformation is recorded in the meta, and closed into a polygon. Most of the lines' ends do
not quite meet; the closing segment's length is kept per ring (0 to 159 m on rings 28 to 157 km round, as read) and
the build refuses one longer than 1 km, because a ring clipped or broken open would be kilometres apart at its ends.

WHAT IT IS NOT. A ring is where the Commission's response plan reaches; it is not a hazard rating, an attribution of
any earthquake to injection, or anything measured at a parcel. Stanton's file is the January 2022 one; the 2024
update to its response plan is published only as a map, and the meta says so. The rings' operating limits live in the
response plans, which are not encoded here.

Source: RRC Seismicity Response page (read 2026-10-29), links "Shapefiles of the NCR SRA" (December 2022), "Shapefile
of the Gardendale SRA" (December 18, 2022) and "Shapefiles of the Stanton SRA".
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import io
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "overlays", "sra.geojson")
META_PATH = os.path.join(ROOT, "data", "overlays", "sra.meta.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "rrc_sra")
PAGE = ("https://www.rrc.texas.gov/oil-and-gas/applications-and-permits/injection-storage-permits/oil-and-gas-waste-disposal/"
        "injection-disposal-permit-procedures/seismicity-review/seismicity-response/")
SOURCES = (
    ("Northern Culberson-Reeves", "https://www.rrc.texas.gov/media/nahnjcrr/shapefiles-of-the-ncr-sra-dec-2022.zip",
     "Shapefiles of the NCR SRA (revised boundaries, December 2022)"),
    ("Gardendale", "https://www.rrc.texas.gov/media/qkqpeuhi/shapefiles-gardendale-sra-12-18-2022.zip",
     "Shapefile of the Gardendale SRA (December 18, 2022)"),
    ("Stanton", "https://www.rrc.texas.gov/media/3yqfeprv/stanton-sra-shapefiles.zip",
     "Shapefiles of the Stanton SRA (January 2022; the 2024 plan update is published only as a map)"),
)
UA = "Mozilla/5.0 (ACRE AI; reading the Railroad Commission's published seismic response areas)"
RING = re.compile(r"(?<!\d)(4_5|9|15|25)_?km", re.I)


def fetch(url: str, raw_dir: str, do_download: bool) -> bytes:
    path = os.path.join(raw_dir, os.path.basename(url))
    if do_download or not os.path.exists(path):
        body = netrule.get(url, f"RRC's {os.path.basename(url)}", headers={"User-Agent": UA}, timeout=120)
        if not body.startswith(b"PK"):
            raise SystemExit(f"{url} did not answer with a zip; nothing is written")
        os.makedirs(raw_dir, exist_ok=True)
        with open(path + ".tmp", "wb") as fh:
            fh.write(body)
        os.replace(path + ".tmp", path)
    with open(path, "rb") as fh:
        return fh.read()


def rings(area: str, url: str, body: bytes) -> tuple[list, dict]:
    """[(feature)], {"transformation": ...} for every ring shapefile in one zip."""
    import shapefile
    from pyproj import CRS, Geod, Transformer
    from shapely.geometry import Polygon, mapping
    from shapely.ops import unary_union
    z = zipfile.ZipFile(io.BytesIO(body))
    names = sorted(n for n in z.namelist() if n.lower().endswith(".shp"))
    out, how = [], {}
    for n in names:
        stem = n[:-4]
        m = RING.search(os.path.basename(stem))
        if not m:
            raise SystemExit(f"{n}: no ring radius in the file's name; nothing is written")
        km = float(m.group(1).replace("_", "."))
        crs = CRS.from_wkt(z.read(stem + ".prj").decode("latin-1"))
        tf = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), shx=io.BytesIO(z.read(stem + ".shx")),
                             dbf=io.BytesIO(z.read(stem + ".dbf")), encoding="latin-1")
        fields = [f[0] for f in r.fields[1:]]
        polys, labels, gap_m = [], [], 0.0
        for sr in r.shapeRecords():
            assert sr.record is not None and sr.shape is not None   # shapeRecords() pairs each shape with its record
            rec = dict(zip(fields, sr.record))
            labels += [str(rec.get(k) or "").strip() for k in ("comment", "fault_type") if str(rec.get(k) or "").strip()]
            pts, parts = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
            for a, b in zip(parts[:-1], parts[1:]):
                ring = pts[a:b]
                if len(ring) < 4:
                    continue
                lon, lat = tf.transform([p[0] for p in ring], [p[1] for p in ring])
                if ring[0] != ring[-1]:
                    # the file draws the ring as a line whose ends need not meet; the closing segment's length is
                    # recorded so a ring closed across a real gap would show
                    gap_m = max(gap_m, Geod(ellps="WGS84").inv(lon[-1], lat[-1], lon[0], lat[0])[2])
                    lon, lat = list(lon) + [lon[0]], list(lat) + [lat[0]]
                p = Polygon(list(zip(lon, lat)))
                polys.append(p if p.is_valid else p.buffer(0))
        if not polys:
            raise SystemExit(f"{n}: no closed ring read; nothing is written")
        if gap_m > 1000:
            raise SystemExit(f"{n}: the ring's ends are {gap_m:,.0f} m apart, too far to close as drawn; nothing is written")
        first = r.shape(0)
        assert first is not None                      # its rings were read above
        tf.transform(*first.points[0][:2])            # the operation pyproj chose is named only once one has run
        op = tf.get_last_used_operation()
        how[crs.name] = f"{op.description} (stated accuracy {op.accuracy:g} m)" if op.accuracy and op.accuracy > 0 else op.description
        g = unary_union(polys)
        label = "; ".join(dict.fromkeys(labels))
        kind = "investigation region" if re.search(r"INVESTIGA\w*\s+REGION|\bSIR\b", label, re.I) else "response area"
        out.append({"type": "Feature", "bbox": [round(x, 5) for x in g.bounds],
                    "properties": {"area": area, "ring_km": km, "kind": kind, "label": label, "file": os.path.basename(n),
                                   "closing_gap_m": round(gap_m, 1), "source_zip": url},
                    "geometry": json.loads(json.dumps(mapping(g)))})
    return out, how


def _km2(geom) -> float:
    from pyproj import Geod
    from shapely.geometry import shape
    from shapely.geometry.base import BaseMultipartGeometry
    g = shape(geom)
    geod = Geod(ellps="WGS84")
    polys = list(g.geoms) if isinstance(g, BaseMultipartGeometry) else [g]   # a ring area's Polygon or MultiPolygon
    return abs(sum(geod.geometry_area_perimeter(p)[0] for p in polys)) / 1e6


def build(out_path: str = OUT_PATH, meta_path: str = META_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    feats, zips, how = [], [], {}
    for area, url, label in SOURCES:
        body = fetch(url, raw_dir, do_download)
        fs, h = rings(area, url, body)
        feats += fs
        how.update(h)
        zips.append({"area": area, "url": url, "label": label, "bytes": len(body),
                     "sha256": hashlib.sha256(body).hexdigest(), "rings_km": sorted(f["properties"]["ring_km"] for f in fs)})
    feats.sort(key=lambda f: (f["properties"]["area"], f["properties"]["ring_km"]))
    for f in feats:
        f["properties"]["area_km2"] = round(_km2(f["geometry"]), 1)
    today = _dt.date.today().isoformat()
    meta = {
        "version": "rrc-sra-1",
        "source": "Railroad Commission of Texas — Seismicity Response page, Seismic Response Area shapefiles",
        "source_page": PAGE,
        "retrieved": today,
        "features": len(feats),
        "areas": zips,
        "crs_in_source": sorted(how),
        "transformation": how,
        "kinds": {"response area": "a ring the Commission's response plan names as part of the Seismic Response Area",
                  "investigation region": "Gardendale's 15 and 25 km rings, which its files label a Seismic Investigation Region"},
        "labels_verbatim": "each ring's label is RRC's own text, typing slips included (INVESTIGARION, JAN 2222)",
        "stanton_vintage": ("Stanton's shapefile is the January 2022 one (4.5 and 9 km rings); the April 2024 update to its "
                            "operator-led response plan is published as a map, not a shapefile"),
        "note": ("where the Commission's seismic response reaches, ring by ring; not a hazard rating, an attribution of any "
                 "earthquake to injection, or anything measured at a parcel. The rings' operating limits live in the response "
                 "plans and are not encoded here. Read at render time by seismicarea.py"),
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(meta_path + ".tmp", meta_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="read the zips already under data/water/raw/rrc_sra/")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['features']} rings → {os.path.relpath(OUT_PATH, ROOT)}: "
          + "; ".join(f"{z['area']} {', '.join(f'{k:g}' for k in z['rings_km'])} km" for z in m["areas"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
