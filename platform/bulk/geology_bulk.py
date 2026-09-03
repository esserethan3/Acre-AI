#!/usr/bin/env python3
"""
geology_bulk — what the Geologic Atlas of Texas says is under each parcel.
    python3 platform/bulk/geology_bulk.py --county Wise
    python3 platform/bulk/geology_bulk.py --all
Pulls the county's 1:250,000 rock-unit polygons from TxGIO (one paged query per
county, not cached — like soil_bulk), looks the unit up in the table
build_geology.py wrote, and stamps, per parcel:
    parcel.rock_formation     the map unit's formation name, e.g. "Edwards Limestone"
    parcel.rock_unit_cd       its atlas code, e.g. "Ked"
    parcel.rock_period        "Cretaceous", "Quaternary", ...
    parcel.lithology          the sheet's own description, first lithologic clause
    parcel.lithology_class    one of LITHOLOGY_CLASSES — what a pad and a trench
                              will meet: limestone, shale or clay, sandstone, sand
                              and gravel, alluvium, igneous or metamorphic rock,
                              evaporite, water
    parcel.fault_m            metres to the nearest mapped fault, within FAULT_FAR_M
    parcel.collapse_structure the collapse structure or salt diapir the parcel sits
                              in, where the atlas maps one
Absent rock_formation means the pass has not run here (the atlas covers the
whole state; a centroid outside every polygon is a coastal or lake edge).
This is a 1:250,000 geology — ±125 m on the ground, a formation, not a boring
log — and every sentence rendered from it says so.
"""
from __future__ import annotations
import argparse, glob, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import county_bbox                                # noqa: E402
from highway_bulk import Index                                     # noqa: E402
from soil_bulk import make_index, _bbox                            # noqa: E402
from build_facilities import _get, FACILITIES                      # noqa: E402
from build_geology import ROCK_UNITS, PAGE, more                   # noqa: E402

FAULT_FAR_M = 5000.0        # a fault 3 miles off is not a site fact
FIELDS = ("parcel.rock_formation", "parcel.rock_unit_cd", "parcel.rock_period", "parcel.lithology",
          "parcel.lithology_class", "parcel.fault_m", "parcel.collapse_structure")

# Earliest mention wins: a sheet's description leads with the dominant
# lithology ("shale and limestone" is a shale). Ties (a keyword inside a
# longer one — "sand" in "sandstone", "clay" in "claystone") fall to the
# earlier group in this list, which is why the rock groups precede the loose
# sediments.
LITHOLOGY_GROUPS = (
    ("evaporite", ("gypsum", "anhydrite", "halite", "evaporite", "salt")),
    ("igneous or metamorphic rock", ("granite", "gneiss", "schist", "rhyolite", "basalt", "gabbro",
                                     "diorite", "quartzite", "igneous", "volcanic", "tuff", "lava",
                                     "porphyry", "metamorphic", "syenite", "trachyte", "marble")),
    ("limestone", ("limestone", "dolomite", "dolostone", "chalk", "caliche", "calcrete")),
    ("sandstone", ("sandstone", "siltstone", "conglomerate", "arkose", "graywacke")),
    ("shale or clay", ("shale", "claystone", "mudstone", "clay", "marl", "mud")),
    ("alluvium", ("alluvium", "flood-plain", "floodplain", "flood plain", "colluvium", "playa",
                  "valley fill", "slope wash")),
    ("sand and gravel", ("terrace", "dune", "eolian", "windblown", "wind-blown", "gravel", "sand", "silt")),
)
LITHOLOGY_CLASSES = tuple(g for g, _ in LITHOLOGY_GROUPS) + ("water",)
_KEYWORDS = tuple(k for _, ks in LITHOLOGY_GROUPS for k in ks)


def lithology_class(description: str | None, period: str | None = None) -> str | None:
    """The dominant lithology of a sheet description, or None when it names none."""
    if period and str(period).strip().lower() == "water":
        return "water"
    text = (description or "").lower()
    best = None
    for order, (cls, keys) in enumerate(LITHOLOGY_GROUPS):
        for k in keys:
            i = text.find(k)
            if i >= 0 and (best is None or (i, order) < best[:2]):
                best = (i, order, cls)
    return best[2] if best else None


def lithology_text(description: str | None, limit: int = 140) -> str | None:
    """The first clause of the description that names a lithology, trimmed —
    "Lower part does not crop out within Waco Sheet. Limestone, clay, marl,
    and sand; ..." -> "Limestone, clay, marl, and sand"."""
    if not description:
        return None
    clauses = [c.strip(" .;,") for c in re.split(r";|\.\s", description) if c.strip(" .;,")]
    if not clauses:
        return None
    pick = next((c for c in clauses if any(k in c.lower() for k in _KEYWORDS)), clauses[0])
    # A sheet's aside before the rock — 'The nonstippled areas, are "dominantly
    # clay and mud ...' — reads as the rock from the quote on.
    m = re.match(r"^(?:the|these|this|those)\b[^\"]{0,60}?\b(?:are|is)\b[,\s]*\"?\s*(.+)$", pick, re.I)
    if m:
        pick = m.group(1).strip().rstrip('"')
    if len(pick) > limit:
        pick = pick[:limit].rsplit(" ", 1)[0].rstrip(",") + "…"
    return pick[:1].upper() + pick[1:]


def load_rock_units() -> dict:
    p = os.path.join(FACILITIES, "rock_units.json")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run build_geology.py first")
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)["units"]


def pull_rock_polygons(bb: tuple) -> list:
    """[(rockunit_id, geometry, bbox)] for every atlas polygon touching the box."""
    out, offset = [], 0
    while True:
        try:
            d = _get(ROCK_UNITS + "/query", {
                "where": "1=1", "geometry": ",".join(f"{v:.5f}" for v in bb),
                "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects", "outFields": "rockunit_id",
                "outSR": "4326", "maxAllowableOffset": "0.0003", "f": "geojson",
                "resultRecordCount": PAGE, "resultOffset": offset})
        except Exception as e:
            raise SystemExit(f"Geologic Atlas service unreachable at offset {offset} ({e}) — "
                             f"aborting rather than stamping a partial county")
        got = d.get("features")
        if got is None:
            raise SystemExit(f"Geologic Atlas service unreachable at offset {offset} — {str(d)[:100]}")
        for f in got:
            g = f.get("geometry") or {}
            if g.get("type") not in ("Polygon", "MultiPolygon"):
                continue
            b = _bbox(g)
            if b:
                out.append(((f.get("properties") or {}).get("rockunit_id"), g, b))
        if not more(d, got):
            return out
        offset += len(got)


def fault_segments(bb: tuple, pad_deg: float) -> list:
    p = os.path.join(FACILITIES, "faults.geojson")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run build_geology.py first")
    with open(p, encoding="utf-8") as fh:
        feats = json.load(fh).get("features", [])
    xmin, ymin, xmax, ymax = bb[0] - pad_deg, bb[1] - pad_deg, bb[2] + pad_deg, bb[3] + pad_deg
    out = []
    for f in feats:
        b = f.get("bbox")
        if b and (b[2] < xmin or b[0] > xmax or b[3] < ymin or b[1] > ymax):
            continue
        g = f.get("geometry") or {}
        paths = ([g["coordinates"]] if g.get("type") == "LineString"
                 else g.get("coordinates", []) if g.get("type") == "MultiLineString" else [])
        for path in paths:
            if len(path) >= 2:
                out.append(("fault", "", path))
    return out


def run(path: str, units: dict, dry: bool = False) -> dict:
    data, st = cadio.read_lite(path, ("location.lon", "location.lat"))     # streamed: a giant stays under a gigabyte
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    bb = county_bbox(data)
    polys = pull_rock_polygons(bb)
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    units_at = make_index(polys).lookup_many(lons, lats)      # one bulk tree query, as in soil_bulk
    lat0 = sum(lats) / len(lats)
    faults = Index(fault_segments(bb, FAULT_FAR_M / 100000.0), lat0).nearest_many(lons, lats)
    try:
        from landoverlay import Overlays
        ov = Overlays()
        collapse = "collapse_structures" in set(ov.layer_names())
    except Exception:
        ov, collapse = None, False
    mapped = faulted = collapsed = 0
    counts: dict = {}
    for rec, fault, uid in zip(recs, faults, units_at):
        for k in FIELDS:
            rec.pop(k, None)
        u = units.get(uid) if uid else None
        if u:
            mapped += 1
            rec["parcel.rock_formation"] = u.get("formation") or u.get("name")
            rec["parcel.rock_unit_cd"] = u.get("cd")
            if u.get("period"):
                rec["parcel.rock_period"] = u["period"]
            lith = lithology_text(u.get("description"))
            if lith:
                rec["parcel.lithology"] = lith
            cls = lithology_class(u.get("description"), u.get("period"))
            if cls:
                rec["parcel.lithology_class"] = cls
                counts[cls] = counts.get(cls, 0) + 1
        if fault is not None and fault[0] <= FAULT_FAR_M:
            rec["parcel.fault_m"] = round(fault[0], 1)
            faulted += 1
        if collapse:
            names = [h.get("NAME") for h in ov.hits(rec["location.lat"], rec["location.lon"],
                                                   "collapse_structures") if h.get("NAME")]
            if names:
                rec["parcel.collapse_structure"] = names[0]
                collapsed += 1
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": len(recs), "mapped": mapped, "polygons": len(polys), "faulted": faulted,
            "collapsed": collapsed, "counts": dict(sorted(counts.items(), key=lambda kv: -kv[1]))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    units = load_rock_units()
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, units, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  mapped {r['mapped']:9,d}  "
              f"{r['polygons']:6,d} polygons  fault within 5 km {r['faulted']:9,d}  collapse {r['collapsed']:5,d}  "
              f"{r['counts']}  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()
