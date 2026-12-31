#!/usr/bin/env python3
"""
schools_bulk — school district and TEA rating per parcel.

    python3 platform/bulk/schools_bulk.py --county Llano
    python3 platform/bulk/schools_bulk.py --all

Reads data/overlays/school_districts.geojson and data/facilities/
tea_accountability.json (build_schools.py) and stamps:

    parcel.school_district      "Llano ISD"
    parcel.school_rating        the district's overall A-F for the rated year
    parcel.school_score         its overall score (0-100)

The letter and the score are here for the searches and the personas, which
read whole columns. The campus spread and the rated year live in the ratings
table, not on every record — a field on 14 million records costs its key name
in disk — and the site line reads the letter there too
(platform/etl/schoolratings.py), so a file stamped before a new year's
ratings came never tells the old letter under the new year's name.

Where two districts share a name the parcel's county picks the row. A
district boundary is not an attendance zone, and one year's letter is one
year's letter; the popup says both.
"""
from __future__ import annotations
import argparse, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio, schoolratings                                        # noqa: E402
from landoverlay import Overlays                                   # noqa: E402
from polytree import PolyTree                                     # noqa: E402

FIELDS = ("parcel.school_district", "parcel.school_district_no", "parcel.school_rating",
          "parcel.school_score", "parcel.school_campuses", "parcel.school_year")   # last three: legacy, popped


def stamp(path: str, ov: Overlays, dry: bool = False) -> dict:
    county = os.path.basename(path)[:-5]
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    bb = (min(lons) - 0.01, min(lats) - 0.01, max(lons) + 0.01, max(lats) + 0.01) if lons else None
    # Every parcel's district in one bulk tree query (polytree).
    district_at = PolyTree(ov._layer("school_districts")["features"], bb).first_many(lons, lats)
    n = hit = rated = 0
    mix: dict = {}
    for rec, h in zip(recs, district_at):
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        if not h:
            continue
        hit += 1
        rec["parcel.school_district"] = name = schoolratings.pretty(h.get("NAME"))
        row = schoolratings.row(name, county)
        if not row:
            continue
        if row["rating"]:
            rec["parcel.school_rating"] = row["rating"]
            rated += 1
            mix[row["rating"]] = mix.get(row["rating"], 0) + 1
        if row["score"] is not None:
            rec["parcel.school_score"] = float(row["score"])
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    return {"parcels": n, "in_district": hit, "rated": rated, "mix": mix}


_OWN_FIELDS = ('parcel.school_district', 'parcel.school_rating', 'parcel.school_score')
_LITE_FIELDS = ('location.lon', 'location.lat', 'county', 'parcel.school_district', 'parcel.school_rating', 'parcel.school_score')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = cadio.county_paths(a.cad_dir, a.county)
    ov = Overlays()
    if "school_districts" not in ov.layer_names() or not schoolratings.year():
        raise SystemExit("school districts overlay or TEA ratings missing — run build_schools.py first")
    for p in paths:
        t0 = time.time()
        try:
            r = stamp(p, ov, dry=a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}")
            continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}")
            continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  in a district {r['in_district']:9,d}  rated {r['rated']:9,d}  "
              + " ".join(f"{k}:{v:,}" for k, v in sorted(r['mix'].items())) + f"  ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
