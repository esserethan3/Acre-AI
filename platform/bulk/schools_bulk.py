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

The district number, the campus spread and the rated year live in the
ratings table (tea_accountability.json, keyed by district), not on every
record — a field on 12 million records costs its key name in disk.

Where two districts share a name the parcel's county picks the TEA row. A
district boundary is not an attendance zone, and one year's letter is one
year's letter; the popup says both.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402
from polytree import PolyTree                                     # noqa: E402

RATINGS = os.path.join(ROOT, "data", "facilities", "tea_accountability.json")
FIELDS = ("parcel.school_district", "parcel.school_district_no", "parcel.school_rating",
          "parcel.school_score", "parcel.school_campuses", "parcel.school_year")   # last three: legacy, popped


def pretty(name: str) -> str:
    return (name.replace("Consolidated Independent School District", "CISD")
                .replace("Independent School District", "ISD").strip())


def pick(rows: list, county: str) -> dict | None:
    if not rows:
        return None
    if len(rows) == 1:
        return rows[0]
    same = [r for r in rows if (r.get("county") or "") == county.upper()]
    return same[0] if same else None


def stamp(path: str, ov: Overlays, ratings: dict, dry: bool = False) -> dict:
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
        rec["parcel.school_district"] = pretty(h.get("NAME") or "")
        row = pick(ratings.get(h.get("KEY") or "", []), county)
        if not row:
            continue
        # District number, campus spread and the rated year stay in the
        # ratings table (keyed by district) rather than on 12 million
        # records: sitelines reads the year from there, and the number and
        # spread are one lookup away when a reader wants them.
        if row.get("overall_rating"):
            rec["parcel.school_rating"] = row["overall_rating"]
            rated += 1
            mix[row["overall_rating"]] = mix.get(row["overall_rating"], 0) + 1
        try:
            rec["parcel.school_score"] = float(row.get("overall_score"))
        except (TypeError, ValueError):
            pass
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
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    ov = Overlays()
    if "school_districts" not in ov.layer_names() or not os.path.exists(RATINGS):
        raise SystemExit("school districts overlay or TEA ratings missing — run build_schools.py first")
    with open(RATINGS, encoding="utf-8") as fh:
        ratings = json.load(fh).get("districts", {})
    for p in paths:
        t0 = time.time()
        try:
            r = stamp(p, ov, ratings, dry=a.dry_run)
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
