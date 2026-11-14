#!/usr/bin/env python3
"""
county_audit — every parcel filed under a county that does not contain it.

    python3 platform/bulk/county_audit.py                 # all 253 county files
    python3 platform/bulk/county_audit.py Comanche Bell   # named counties
    python3 platform/bulk/county_audit.py --classes       # the segmentation table

WHAT IT MEASURES, AND WHAT IT REFUSES TO CONCLUDE

The test is containment against data/boundaries/tx_counties.geojson through
county_shapes, which subtracts two known measurement errors before calling
anything a finding (the layer's own 20 m simplification, and the fact that a
parcel's stored coordinate is its bounding-box midpoint, so a border-hugging
tract earns slack proportional to its own size). What survives is displacement
the pipeline's arithmetic cannot explain.

It does NOT conclude that such a parcel belongs to the county its coordinate
lands in. A county file is built by asking StratMap for one county's ZIP and
converting it under that name; the source's own FIPS and COUNTY columns are
file-level constants, identical on every row, so they are not per-record
evidence either way. The only honest reading of a stray is "this record's
geometry and its filing disagree", and the useful question is which records
carry any OTHER evidence of identity. So each stray is segmented on:

  * attribute evidence — whether it has an owner, a legal description, a situs
    address, a land value at all. PRESENCE ONLY: no value from any of those
    fields is read, printed, or written anywhere by this tool.
  * key shape — a GEO_ID is a state-formatted account number; a bare numeric
    Prop_ID is what a row carries when the appraisal roll join produced
    nothing. The converter falls back from one to the other silently.
  * duplication — whether the same key, or a parcel of the same size within a
    few hundred metres, already exists in the county the geometry lands in.

A record with no owner, no legal description, no situs, no land value, a bare
Prop_ID, and a twin in the neighbouring county's own file is a geometry-only
shell that the neighbour already holds properly. A record with an owner and a
legal description that sits 30 km away is something else entirely and must not
be swept into the same bucket.

OUTPUT: cad_local/county_audit.json (gitignored — it keys licensed records).
Nothing here is written back into any county file; repair is a separate step
with its own evidence.
"""

from __future__ import annotations
import argparse, glob, json, os, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
import county_shapes as cshapes                                    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAD = os.path.join(ROOT, "cad_local")
REPORT = os.path.join(CAD, "county_audit.json")

FIELDS = ("location.lon", "location.lat", "parcel.gross_acres",
          "parcel.land_value", "_owner", "_legal", "_situs")

# Distance under which two records of similar size are treated as the same
# ground. Not a containment threshold: both records' coordinates are
# bounding-box midpoints of the same tract drawn from two files, so they differ
# by rounding and by whichever vintage each file came from.
TWIN_M = 300.0
TWIN_ACRE_RATIO = 0.05          # within 5% on acreage


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _filled(v) -> bool:
    """Present and carrying at least one letter or digit.

    Testing against a list of known empties ("", "None", "<Null>") is not
    enough and said so loudly on the first run: 371 of Comanche's 379 strays
    have a `_situs` three characters long containing no letter and no digit —
    the punctuation left behind when a street number, a name and a city are
    all absent and the export concatenates them anyway. Read as "has a situs
    address", that placeholder reclassified every shell in the county as a
    fully attributed parcel. A value with nothing alphanumeric in it is not
    an address, a name, or a legal description.
    """
    if v is None or isinstance(v, bool):
        return False
    if isinstance(v, str):
        return any(c.isalnum() for c in v) and v.strip() not in ("0", "None", "null", "NULL")
    return True


def key_shape(apn: str) -> str:
    """What KIND of identifier this record is keyed by.

    stratmap_convert takes GEO_ID and falls back to Prop_ID. A Texas GEO_ID
    carries district formatting — letters, dashes, dots, or simply far more
    digits than a sequential internal id. A bare short integer is the fallback
    having fired, which means the row reached the shapefile without an
    appraisal-roll account number attached to it.
    """
    s = str(apn)
    if s.startswith("_row:"):
        return "unkeyed"
    if not s.isdigit():
        return "formatted"
    return "prop_id" if len(s) <= 8 else "geo_id_numeric"


def scan(path: str) -> tuple[str, int, int, list[dict]]:
    """(county, records, records with a coordinate, strays)."""
    county = os.path.basename(path)[: -len(".json")]
    if county not in cshapes.shapes():
        return county, 0, 0, []
    recs, _ = cadio.read_lite(path, FIELDS)
    placed = 0
    strays = []
    for apn, r in recs.items():
        lon, lat = _num(r.get("location.lon")), _num(r.get("location.lat"))
        if lon is None or lat is None:
            continue
        placed += 1
        acres = _num(r.get("parcel.gross_acres"))
        over = cshapes.beyond_uncertainty(county, lon, lat, acres)
        if over is None:
            continue
        strays.append({
            "apn": apn, "county": county, "lon": lon, "lat": lat,
            "acres": acres, "beyond_m": over,
            "dist_m": round(cshapes.distance_m(county, lon, lat) or 0.0, 1),
            "actual": cshapes.county_of(lon, lat),
            "key": key_shape(apn),
            "has_owner": _filled(r.get("_owner")),
            "has_legal": _filled(r.get("_legal")),
            "has_situs": _filled(r.get("_situs")),
            "has_value": (_num(r.get("parcel.land_value")) or 0) > 0,
            "has_acres": acres is not None and acres > 0,
        })
    return county, len(recs), placed, strays


def twins(strays: list[dict]) -> None:
    """Mark each stray that the county its geometry lands in already holds.

    Two independent tests, reported separately because they answer different
    questions: the same KEY in the other county's file says the two files were
    built from overlapping source rows; a parcel of the same SIZE at the same
    SPOT says the ground is already carried there under whatever key that
    county uses. A shell can duplicate a real parcel without sharing its key —
    Eastland is keyed by Prop_ID throughout and Comanche's strays are not.
    """
    import math
    by_actual: dict[str, list[dict]] = defaultdict(list)
    for s in strays:
        s["twin_key"] = False
        s["twin_geom"] = False
        if s["actual"]:
            by_actual[s["actual"]].append(s)
    for actual, group in sorted(by_actual.items()):
        path = os.path.join(CAD, f"{actual}.json")
        if not os.path.exists(path):
            continue
        try:
            recs, _ = cadio.read_lite(path, ("location.lon", "location.lat",
                                             "parcel.gross_acres"))
        except (OSError, ValueError):
            continue
        # A coarse grid so the size/place test is not 15,660 x 300,000.
        cell = TWIN_M / 111_320.0 * 2
        grid: dict[tuple[int, int], list[tuple[float, float, float | None]]] = defaultdict(list)
        for apn, r in recs.items():
            lon, lat = _num(r.get("location.lon")), _num(r.get("location.lat"))
            if lon is None or lat is None:
                continue
            grid[(int(lon / cell), int(lat / cell))].append(
                (lon, lat, _num(r.get("parcel.gross_acres"))))
        for s in group:
            if s["apn"] in recs:
                s["twin_key"] = True
            gx, gy = int(s["lon"] / cell), int(s["lat"] / cell)
            kx = math.cos(math.radians(s["lat"]))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for lon, lat, acres in grid.get((gx + dx, gy + dy), ()):
                        d = math.hypot((lon - s["lon"]) * kx, lat - s["lat"]) * 111_320.0
                        if d > TWIN_M:
                            continue
                        if s["acres"] and acres:
                            if abs(acres - s["acres"]) / max(acres, s["acres"]) > TWIN_ACRE_RATIO:
                                continue
                        elif s["acres"] or acres:
                            continue          # one sized, one not: not the same record
                        s["twin_geom"] = True
                        break
                    if s["twin_geom"]:
                        break
                if s["twin_geom"]:
                    break


def defect_class(s: dict) -> str:
    """The class this stray belongs to, from its own evidence.

    Deliberately NOT a distance ladder. Distance says how far the coordinate
    is; these say what kind of record it is, which is what a repair has to act
    on. A record can only be called a shell when it carries no identity of its
    own at all.
    """
    identity = s["has_owner"] or s["has_legal"] or s["has_situs"] or s["has_value"]
    if not identity and s["key"] in ("prop_id", "unkeyed"):
        if s["twin_key"] or s["twin_geom"]:
            return "shell_duplicate"      # no identity, and the neighbour holds it
        return "shell_orphan"             # no identity, and nobody else holds it
    if not identity:
        return "keyed_no_identity"        # a real account number, nothing behind it
    if s["actual"] is None:
        return "outside_texas"            # identity, but in no Texas county at all
    return "attributed_stray"             # identity, and it is somewhere else


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("counties", nargs="*", help="default: every county file")
    ap.add_argument("--classes", action="store_true", help="print the segmentation table")
    ap.add_argument("--report", default=REPORT)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if not cshapes.shapes():
        sys.exit("no boundary authority: run platform/bulk/build_county_bounds.py first")

    # Names the boundary layer knows, not "every .json with no dot in it":
    # that glob swept up this tool's OWN report and the repair's ledger, and
    # reported 255 counties in a state that has 254.
    known = set(cshapes.shapes())
    paths = ([os.path.join(CAD, f"{c}.json") for c in args.counties] if args.counties
             else sorted(p for p in glob.glob(os.path.join(CAD, "*.json"))
                         if os.path.basename(p)[:-5] in known))
    print(f"boundary: data/boundaries/tx_counties.geojson, "
          f"band {cshapes.BAND_M:.1f} m measured + bounding-box slack per parcel")

    total, placed_all, strays = 0, 0, []
    per_county = {}
    for p in paths:
        if not os.path.exists(p):
            print(f"  {os.path.basename(p)}: missing")
            continue
        county, n, placed, st = scan(p)
        total += n
        placed_all += placed
        if st:
            per_county[county] = {"of": placed, "outside": len(st)}
            strays.extend(st)
        if not args.quiet and st:
            print(f"  {county:<18} {len(st):>6,} of {placed:>9,}  "
                  f"{100.0 * len(st) / max(placed, 1):>6.2f}%")

    twins(strays)
    for s in strays:
        s["class"] = defect_class(s)

    print(f"\n{placed_all:,} parcels with a coordinate in {len(paths)} counties")
    print(f"{len(strays):,} outside their county beyond measurement uncertainty "
          f"({100.0 * len(strays) / max(placed_all, 1):.4f}%), "
          f"{len(per_county)} counties affected")

    cls = Counter(s["class"] for s in strays)
    print("\nclass                 count   with owner  with legal  with value  "
          "bare Prop_ID  twin in neighbour  median m")
    for name, n in cls.most_common():
        g = [s for s in strays if s["class"] == name]
        med = sorted(s["beyond_m"] for s in g)[len(g) // 2]
        print(f"  {name:<20} {n:>6,}  {_pct(g, 'has_owner'):>9}  "
              f"{_pct(g, 'has_legal'):>10}  {_pct(g, 'has_value'):>10}  "
              f"{_pct(g, 'key', 'prop_id'):>12}  {_pct2(g):>17}  {med:>8,.0f}")

    if args.classes:
        print("\nby class and county pair (top 25)")
        pair = Counter((s["class"], s["county"], s["actual"] or "-") for s in strays)
        for (c, a, b), n in pair.most_common(25):
            print(f"  {c:<20} {a:<14} -> {b:<14} {n:>6,}")

    out = {"boundary": "data/boundaries/tx_counties.geojson",
           "band_m": cshapes.BAND_M, "twin_m": TWIN_M,
           "parcels_placed": placed_all, "outside": len(strays),
           "counties": per_county, "classes": dict(cls), "strays": strays}
    with open(args.report, "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    print(f"\nwrote {args.report} ({os.path.getsize(args.report)/1e6:.1f} MB) — "
          f"no owner, legal or situs value is in it, only whether each was present")


def _pct(g: list[dict], field: str, want: object = True) -> str:
    n = sum(1 for s in g if s[field] == want)
    return f"{100.0 * n / max(len(g), 1):.0f}%"


def _pct2(g: list[dict]) -> str:
    n = sum(1 for s in g if s["twin_key"] or s["twin_geom"])
    return f"{100.0 * n / max(len(g), 1):.0f}%"


if __name__ == "__main__":
    main()
