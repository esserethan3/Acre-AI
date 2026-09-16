"""Land subsidence on the upper Texas coast → data/water/subsidence.json.

Three different things, kept apart because they answer different
questions and only one of them is a measurement:

1. **Regulatory areas.** The Harris-Galveston Subsidence District
   (Areas 1, 2 and 3) and the Fort Bend Subsidence District (Areas A and
   B) regulate groundwater withdrawal because withdrawal is what causes
   the subsidence. Which area a tract falls in decides which permit
   rules and conversion requirements apply to a well there. A polygon is
   a rule about pumping — it is not a statement that the ground under
   the tract is sinking.

2. **Measured displacement at monitored points.** Continuous GNSS
   stations report a total vertical displacement over their period of
   record and an annual subsidence rate in centimetres per year
   referenced to GOM25, estimated from three or more years of data. That
   is the movement of one surveyed monument, over a stated window. It is
   never this parcel's settlement and never a forecast.

3. **Reported groundwater use by area.** The district's Annual
   Groundwater Report gives total reported withdrawal per regulatory
   area in million gallons per day. It is what permittees reported for a
   whole area by a reporting deadline, and the district says late
   reports change it — not a measurement of any tract's supply.

Source: the Harris-Galveston Subsidence District's own ArcGIS Online
feature services (services8.arcgis.com/7yRcAUzp7kyx5Z0i), which also
publish the Fort Bend district's areas and rates. Public, no key, no
login. Each query is cached under data/water/raw/subsidence/ so a rerun
with --no-download rebuilds from disk.

Nothing here is stamped on a parcel; the store is read at render time.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull                                                        # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "subsidence")
OUT = os.path.join(ROOT, "data", "water", "subsidence.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
BASE = "https://services8.arcgis.com/7yRcAUzp7kyx5Z0i/arcgis/rest/services"
VERSION = "subsidence-1"

# Regulatory areas: (key, district, district short, area name, layer).
# The Harris-Galveston areas come from the district's dated RegArea
# service; Fort Bend's come from FBSD_Reg, whose layers carry a leftover
# county schema — only the feature with geometry is the regulatory area.
AREAS = [
    ("hgsd-1", "Harris-Galveston Subsidence District", "HGSD", "Area 1", "RegArea/FeatureServer/0"),
    ("hgsd-2", "Harris-Galveston Subsidence District", "HGSD", "Area 2", "RegArea/FeatureServer/1"),
    ("hgsd-3", "Harris-Galveston Subsidence District", "HGSD", "Area 3", "RegArea/FeatureServer/2"),
    ("fbsd-a", "Fort Bend Subsidence District", "FBSD", "Area A", "FBSD_Reg/FeatureServer/0"),
    ("fbsd-b", "Fort Bend Subsidence District", "FBSD", "Area B", "FBSD_Reg/FeatureServer/1"),
]
# Annual subsidence rate, cm/yr, 2021-2025, referenced to GOM25.
RATES = "AGOL_SubsRate21_25_view/FeatureServer/0"
RATE_FIELD = "Rate2025"
RATE_WINDOW = "2021-2025"
# Reported groundwater use per HGSD regulatory area, MGD, by calendar year.
USE = [("Area 3", "HGSD_Reg_Area_GW_Use_view/FeatureServer/0"),
       ("Area 2", "HGSD_Reg_Area_GW_Use_view/FeatureServer/1"),
       ("Area 1", "HGSD_Reg_Area_GW_Use_view/FeatureServer/2")]
# The rate table's own letter classes, checked against the rates below.
RATE_CLASS_STEP = 0.5


def _f(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def areas(do_download: bool) -> tuple[list[dict], list[str]]:
    """The five regulatory-area polygons, with the geometry-less attribute
    rows that share their layers dropped."""
    out, notes = [], []
    for key, district, short, name, layer in AREAS:
        feats = arcgis_pull.pull(f"{BASE}/{layer}", os.path.join(RAW, key), do_download, precision=5)
        keep = [f for f in feats if (f.get("geometry") or {}).get("rings")]
        if len(feats) != len(keep):
            notes.append(f"{short} {name}: {len(feats) - len(keep)} attribute row(s) in the layer carry no "
                         "geometry and are not regulatory areas; dropped")
        if len(keep) != 1:
            raise RuntimeError(f"{layer}: expected one polygon, got {len(keep)}")
        rings = [[[round(p[0], 5), round(p[1], 5)] for p in r] for r in keep[0]["geometry"]["rings"]]
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        out.append({"key": key, "district": district, "district_short": short, "area": name,
                    "layer": layer, "rings": rings, "vertices": sum(len(r) for r in rings),
                    "bbox": [min(xs), min(ys), max(xs), max(ys)]})
    return out, notes


def stations(do_download: bool) -> tuple[list[dict], dict]:
    """GNSS stations with a period of record, a total displacement and an
    annual rate. Rows without coordinates or without a rate are dropped."""
    feats = arcgis_pull.pull(f"{BASE}/{RATES}", os.path.join(RAW, "rates"), do_download, geometry=False)
    out, drop = [], {"no_coords": 0, "no_rate": 0}
    seen = set()
    for f in feats:
        a = f.get("attributes") or {}
        lat, lon = _f(a.get("Lat")), _f(a.get("Long"))
        rate = _f(a.get(RATE_FIELD))
        if lat is None or lon is None:
            drop["no_coords"] += 1
            continue
        if rate is None:
            drop["no_rate"] += 1
            continue
        nm = (a.get("Name") or "").strip()
        if nm in seen:
            continue
        seen.add(nm)
        out.append({"name": nm, "lat": round(lat, 5), "lon": round(lon, 5),
                    "start_year": _f(a.get("StartYr")), "end_year": _f(a.get("EndYr")),
                    "years": _f(a.get("History")), "total_displacement_cm": _f(a.get("TotDisp")),
                    "rate_cm_yr": rate, "rate_class": (a.get("RateLabel") or "").strip() or None,
                    "operator": (a.get("Operator") or "").strip() or None,
                    "plot_url": (a.get("POR_URL") or "").strip() or None})
    out.sort(key=lambda s: s["name"])
    return out, drop


def check_sign(st: list[dict]) -> dict:
    """Is a positive rate subsidence? The table carries both a signed total
    displacement (down is negative) and a rate. On stations that have been
    sinking steadily the two must disagree in sign; this counts how often
    they do, so the convention is measured rather than assumed."""
    opp = same = 0
    for s in st:
        d, r = s.get("total_displacement_cm"), s.get("rate_cm_yr")
        if d is None or r is None or abs(d) < 1.0 or abs(r) < 0.1:
            continue
        if (d < 0) != (r < 0):
            opp += 1
        else:
            same += 1
    return {"opposite_sign": opp, "same_sign": same,
            "reading": ("a positive rate is subsidence: it opposes the signed downward displacement"
                        if opp > same else "unresolved — the store keeps both fields as published")}


def check_classes(st: list[dict]) -> dict:
    """The table's letter class against the signed rate. The service does not
    document what the letters mean, so this measures it: if each letter
    occupies its own band of the rate and the bands do not overlap, the
    letters restate the rate and the store can say so. Otherwise they are
    kept as published, unexplained."""
    band: dict = {}
    for s in st:
        c, r = s.get("rate_class"), s.get("rate_cm_yr")
        if not c or r is None:
            continue
        band.setdefault(c, []).append(r)
    rows = {c: {"n": len(v), "min": round(min(v), 2), "max": round(max(v), 2)} for c, v in sorted(band.items())}
    edges = sorted(((v["min"], v["max"], c) for c, v in rows.items()))
    tidy = all(edges[i][1] < edges[i + 1][0] for i in range(len(edges) - 1))
    # Each boundary sits between one band's top and the next band's bottom;
    # it counts as a step boundary when it lands on a multiple of the step.
    bounds = [(edges[i][1] + edges[i + 1][0]) / 2.0 for i in range(len(edges) - 1)]
    step = bool(bounds) and all(abs(b - RATE_CLASS_STEP * round(b / RATE_CLASS_STEP)) < 0.05 for b in bounds)
    return {"bands": rows, "boundaries": [round(b, 3) for b in bounds],
            "reading": (f"the letters are bands of the signed rate on {RATE_CLASS_STEP} cm/yr steps and do not "
                        "overlap, so a letter restates the rate and adds nothing to it"
                        if tidy and step else
                        "the letters do not fall on clean non-overlapping bands of the rate; they are kept as "
                        "published, unexplained")}


def use(do_download: bool) -> tuple[dict, list[str]]:
    """Reported groundwater use per HGSD regulatory area, MGD by year."""
    out: dict = {}
    notes: list[str] = []
    for name, layer in USE:
        feats = arcgis_pull.pull(f"{BASE}/{layer}", os.path.join(RAW, "use_" + name.replace(" ", "").lower()),
                                 do_download, geometry=False)
        rows: dict = {}
        bad = 0
        for f in feats:
            a = f.get("attributes") or {}
            low = {k.lower(): v for k, v in a.items()}
            y, v = low.get("year"), _f(low.get("gw_use"))
            if y is None or v is None:
                bad += 1
                continue
            rows[str(int(y))] = round(v, 2)
        if bad:
            notes.append(f"HGSD {name} groundwater use: {bad} row(s) without a year or a value; dropped")
        out[name] = dict(sorted(rows.items()))
    return out, notes


def _ring_area(r) -> float:
    a = 0.0
    n = len(r)
    for i in range(n):
        x1, y1 = r[i]
        x2, y2 = r[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def check_rings(ar: list[dict], step: float = 0.005) -> dict:
    """Are the published multi-part polygons safe to read with even-odd ray
    casting? They are only if no point falls inside two rings of the same
    area — otherwise a separate part would be read as a hole and real land
    would return no area. Sampled, not assumed."""
    out = {}
    for a in ar:
        sg = [_ring_area(r) for r in a["rings"]]
        b = a["bbox"]
        worst = 0
        y = b[1]
        while y <= b[3]:
            x = b[0]
            while x <= b[2]:
                n = sum(1 for r in a["rings"] if _ring_hit(x, y, r))
                worst = max(worst, n)
                x += step
            y += step
        out[a["key"]] = {"rings": len(a["rings"]), "clockwise": sum(1 for v in sg if v < 0),
                         "counter_clockwise": sum(1 for v in sg if v > 0),
                         "max_rings_at_a_point": worst, "step_deg": step}
    ok = all(v["max_rings_at_a_point"] <= 1 for v in out.values())
    out["reading"] = ("every sampled point falls inside at most one ring of its area, so the parts are separate "
                      "pieces of land and not holes" if ok else
                      "some point falls inside two rings of one area; the parts are not independent and the "
                      "lookup would be wrong")
    return out


def check_overlap(ar: list[dict], step: float = 0.01) -> dict:
    """No tract should fall in two regulatory areas at once. Sampled over the
    union of the area boxes."""
    xs = [a["bbox"][0] for a in ar] + [a["bbox"][2] for a in ar]
    ys = [a["bbox"][1] for a in ar] + [a["bbox"][3] for a in ar]
    worst, pts = 0, 0
    y = min(ys)
    while y <= max(ys):
        x = min(xs)
        while x <= max(xs):
            n = sum(1 for a in ar if _area_hit(x, y, a))
            if n:
                pts += 1
            worst = max(worst, n)
            x += step
        y += step
    return {"sampled_points_in_an_area": pts, "max_areas_at_a_point": worst, "step_deg": step,
            "reading": ("no sampled point falls in two regulatory areas" if worst <= 1 else
                        "regulatory areas overlap; an assignment would be ambiguous")}


def tiling(ar: list[dict]) -> dict:
    """Do the areas cover the counties their districts sit in? Sampled on a
    grid so a gap between published polygons shows up as a number instead
    of silently returning 'no area' for real tracts."""
    import math
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    want = {"Harris": ["hgsd-1", "hgsd-2", "hgsd-3"], "Galveston": ["hgsd-1", "hgsd-2", "hgsd-3"],
            "Fort Bend": ["fbsd-a", "fbsd-b"]}
    idx = {a["key"]: a for a in ar}
    out = {}
    for f in feats:
        nm = f["properties"].get("name")
        if nm not in want:
            continue
        geom = f["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        pts = [p for poly in polys for ring in poly for p in ring]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        inside = hit = 0
        step = 0.01
        seen: dict = {}
        y = min(ys)
        while y <= max(ys):
            x = min(xs)
            while x <= max(xs):
                if any(_ring_hit(x, y, ring) for poly in polys for ring in poly[:1]):
                    inside += 1
                    for k in want[nm]:
                        if _area_hit(x, y, idx[k]):
                            hit += 1
                            a = idx[k]
                            seen[a["district_short"]] = a["district"]
                            break
                x += step
            y += step
        out[nm] = {"grid_points_in_county": inside, "covered_by_areas": hit,
                   "share": round(hit / inside, 4) if inside else None,
                   "step_deg": step, "districts": seen}
    return out


def _ring_hit(x: float, y: float, ring) -> bool:
    hit = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                hit = not hit
    return hit


def _area_hit(x: float, y: float, a: dict) -> bool:
    b = a["bbox"]
    if not (b[0] <= x <= b[2] and b[1] <= y <= b[3]):
        return False
    return sum(1 for r in a["rings"] if _ring_hit(x, y, r)) % 2 == 1


def build(do_download: bool = True) -> dict:
    ar, notes = areas(do_download)
    st, drop = stations(do_download)
    gw, n2 = use(do_download)
    notes += n2
    doc = {
        "meta": {
            "version": VERSION,
            "built": _dt.date.today().isoformat(),
            "source": "Harris-Galveston Subsidence District ArcGIS Online feature services",
            "service": BASE,
            "layers": {"areas": [a["layer"] for a in ar], "rates": RATES,
                       "groundwater_use": [layer for _, layer in USE]},
            "units": {
                "rate_cm_yr": f"annual subsidence rate, centimetres per year, {RATE_WINDOW}, referenced to GOM25, "
                              "estimated from three or more years of GPS data at an active station",
                "total_displacement_cm": "total vertical displacement over the station's own period of record, "
                                         "centimetres, as published (downward is negative)",
                "gw_use_mgd": "total groundwater reported by permittees for the whole regulatory area, million "
                              "gallons per day, from the district's Annual Groundwater Report; the district notes "
                              "late reports change the figure in the following year's report",
            },
            "counts": {"areas": len(ar), "stations": len(st),
                       "use_areas": len(gw), "use_years": sum(len(v) for v in gw.values())},
            "dropped": drop,
            "ring_check": check_rings(ar),
            "overlap_check": check_overlap(ar),
            "sign_check": check_sign(st),
            "class_check": check_classes(st),
            "county_coverage": tiling(ar),
            "notes": notes,
            "limitations": [
                "A regulatory area is a rule about withdrawing groundwater, not a finding that the ground under a "
                "tract is sinking; the districts regulate because subsidence follows withdrawal.",
                "A rate is the measured movement of one surveyed GNSS monument over a stated window. It is not this "
                "parcel's settlement, not a forecast, and not a foundation assessment.",
                "Reported groundwater use is what permittees reported for an entire regulatory area by a deadline, "
                "not a measurement of any tract's supply or entitlement.",
                "The Harris-Galveston Area 1 polygon is published in many separate parts that follow land, so open "
                "water inside Galveston County's boundary falls in no regulatory area. A sampled-grid coverage "
                "share below 1.0 for that county is water, not a gap in the rules.",
                "Only three counties are covered — Harris and Galveston (HGSD) and Fort Bend (FBSD). Silence "
                "elsewhere means no subsidence district publishes here, not that no subsidence occurs.",
            ],
        },
        "areas": ar,
        "stations": st,
        "groundwater_use_mgd": gw,
    }
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-download", action="store_true", help="rebuild from the cached pages only")
    a = ap.parse_args(argv)
    doc = build(not a.no_download)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT + ".part", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), sort_keys=False)
    os.replace(OUT + ".part", OUT)
    m = doc["meta"]
    print(f"subsidence: {m['counts']['areas']} regulatory areas, {m['counts']['stations']} GNSS stations, "
          f"{m['counts']['use_years']} area-years of reported use -> {OUT} "
          f"({os.path.getsize(OUT) / 1024:.0f} KB)")
    print("  sign:", m["sign_check"]["reading"])
    print("  classes:", m["class_check"]["reading"])
    for k, v in m["county_coverage"].items():
        print(f"  {k}: {v['covered_by_areas']}/{v['grid_points_in_county']} sampled points fall in a published area")
    for n in m["notes"]:
        print("  note:", n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
