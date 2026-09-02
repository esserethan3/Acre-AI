#!/usr/bin/env python3
"""
schools_bulk — school district and TEA rating per parcel.

    python3 platform/bulk/schools_bulk.py --county Llano
    python3 platform/bulk/schools_bulk.py --all

Reads data/overlays/school_districts.geojson and data/facilities/
tea_accountability.json (build_schools.py) and stamps:

    parcel.school_district      "Llano ISD"
    parcel.school_district_no   TEA county-district number, e.g. "150901"
    parcel.school_rating        the district's overall A-F for the rated year
    parcel.school_score         its overall score (0-100)
    parcel.school_campuses      "3 A, 2 B, 1 C" — the spread inside the district
    parcel.school_year          which accountability year the rating is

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

RATINGS = os.path.join(ROOT, "data", "facilities", "tea_accountability.json")
FIELDS = ("parcel.school_district", "parcel.school_district_no", "parcel.school_rating",
          "parcel.school_score", "parcel.school_campuses", "parcel.school_year")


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
    data, st = cadio.read(path)
    n = hit = rated = 0
    mix: dict = {}
    for rec in data.values():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        hits = ov.hits(rec["location.lat"], rec["location.lon"], "school_districts")
        if not hits:
            continue
        h = hits[0]
        hit += 1
        rec["parcel.school_district"] = pretty(h.get("NAME") or "")
        row = pick(ratings.get(h.get("KEY") or "", []), county)
        if not row:
            continue
        rec["parcel.school_district_no"] = row.get("district_number")
        if row.get("overall_rating"):
            rec["parcel.school_rating"] = row["overall_rating"]
            rated += 1
            mix[row["overall_rating"]] = mix.get(row["overall_rating"], 0) + 1
        try:
            rec["parcel.school_score"] = float(row.get("overall_score"))
        except (TypeError, ValueError):
            pass
        camp = row.get("campuses") or {}
        if camp:
            rec["parcel.school_campuses"] = ", ".join(f"{camp[g]} {g}" for g in ("A", "B", "C", "D", "F") if camp.get(g))
        rec["parcel.school_year"] = row.get("year")
    if not dry:
        cadio.write(path, data, st)
    return {"parcels": n, "in_district": hit, "rated": rated, "mix": mix}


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
