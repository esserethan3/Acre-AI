#!/usr/bin/env python3
"""
isopach_bulk — how THICK is the pay under each parcel, and how DEEP?

    python3 platform/bulk/isopach_bulk.py --county Reeves

Thickness and depth are the two numbers that turn "this parcel is over the
Wolfcamp" into an economic statement. A hundred feet of pay at 12,000 ft is a
different asset from six hundred feet at 8,000 ft, and play membership alone
cannot tell them apart.

SOURCE: the EIA's published isopach (thickness) and structure (elevation of top)
layers, one pair per play.

A BOUND, NOT A POINT — and this is forced by the data, not a preference. These
layers are CONTOUR POLYLINES, not filled polygons: Eagle Ford isopach is 205
lines each carrying one Thick_ft value. A parcel does not sit ON a contour, it
sits BETWEEN two of them. So the honest answer is the bracketing interval —
"between 200 and 250 ft" — and inventing a single interpolated number would
dress a contour map up as a measurement. That is the same reason yield_bound
returns a bound.

Where only one contour is within reach the parcel is outside the contoured area
on one side, and the result is reported open-ended rather than guessed.

COVERAGE IS PARTIAL, deliberately recorded here rather than discovered later.
EIA publishes isopach/structure for Eagle Ford, Wolfcamp and the Midland
Spraberry/Wolfcamp benches. There is NONE for Barnett, Haynesville-Bossier,
Bone Spring, Delaware or Abo-Yeso. Absent thickness therefore means "not
published", never "thin".
"""

from __future__ import annotations
import argparse, json, math, os, ssl, sys, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

BASE = "https://services7.arcgis.com/FGr1D95XCGALKXqM/arcgis/rest/services"
_CA = "/root/.ccr/ca-bundle.crt"

# play name (as EIA's play-extent layer spells it) -> (isopach svc, elevation svc)
PLAYS = {
    "Eagle Ford": ("ShalePlay_EagleFord_Isopach_EIA_Aug2015",
                   "ShalePlay_EagleFord_Elevation_EIA_Aug2015"),
    "Wolfcamp": ("ShalePlay_Wolfcamp_Isopach_200FtInterval_EIA_201712",
                 "ShalePlay_Wolfcamp_Elevation_EIA_201712"),
    "Wolfcamp - Midland": ("ShalePlay_Midland_Wolfcamp_A_Isopach_EIA_202111",
                           "ShalePlay_Midland_Wolfcamp_A_Elevation_EIA_202111"),
    "Spraberry": ("ShalePlay_Midland_Spraberry_Middle_Isopach_EIA_202111",
                  "ShalePlay_Midland_Spraberry_Middle_Elevation_EIA_202111"),
}
# Plays EIA contours do NOT cover. Named so an absent value is never read as thin.
NO_CONTOURS = ("Barnett", "Haynesville-Bossier", "Bone Spring", "Delaware",
               "Abo-Yeso", "Glorieta-Yeso", "Bend")

SEARCH_M = 25_000.0        # contours are sparse; look this far before giving up


def _get(svc: str, params: dict) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    url = f"{BASE}/{svc}/FeatureServer/0/query?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-iso)"})
    try:
        with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def contours(svc: str, field: str) -> list[tuple[float, list]]:
    """[(value, path)] for every contour line in the service."""
    d = _get(svc, {"where": "1=1", "outFields": field, "returnGeometry": "true",
                   "outSR": "4326", "geometryPrecision": "5", "f": "json"})
    out = []
    for f in (d or {}).get("features", []):
        v = (f.get("attributes") or {}).get(field)
        if v is None:
            continue
        for path in (f.get("geometry") or {}).get("paths", []):
            if len(path) >= 2:
                out.append((float(v), path))
    return out


def _dist_m(px, py, path) -> float:
    """Point to polyline, in metres, flat-earth at this latitude."""
    kx = 111320.0 * math.cos(math.radians(py))
    best = float("inf")
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        dx, dy = (bx - ax) * kx, (by - ay) * 110540.0
        pxm, pym = (px - ax) * kx, (py - ay) * 110540.0
        if dx == 0 and dy == 0:
            d = math.hypot(pxm, pym)
        else:
            t = max(0.0, min(1.0, (pxm * dx + pym * dy) / (dx * dx + dy * dy)))
            d = math.hypot(pxm - t * dx, pym - t * dy)
        best = min(best, d)
    return best


def bracket(lon: float, lat: float, cs: list[tuple[float, list]]) -> dict | None:
    """The two nearest contours of DIFFERENT value, as a bound.

    Returns {"lo","hi","nearest","confident"}. `confident` is False when only
    one contour was in range — the parcel is off the end of the contoured area
    and the interval is open on one side, which the caller must not round away.
    """
    near = sorted(((_dist_m(lon, lat, p), v) for v, p in cs),
                  key=lambda t: t[0])[:12]
    near = [(d, v) for d, v in near if d <= SEARCH_M]
    if not near:
        return None
    d0, v0 = near[0]
    other = next(((d, v) for d, v in near if v != v0), None)
    if other is None:
        return {"lo": v0, "hi": v0, "nearest": v0, "confident": False}
    _, v1 = other
    return {"lo": min(v0, v1), "hi": max(v0, v1), "nearest": v0, "confident": True}


# Contoured geology varies smoothly over kilometres — that is what a contour map
# IS — so two parcels 300 m apart bracket between the same pair of contours
# except where one straddles a line. Without this every parcel rescans every
# contour segment, which is O(parcels x segments) and took Midland's 72,126
# parcels out of interactive range entirely.
MEMO_CELL = 0.003          # ~330 m


def bracket_memo(lon: float, lat: float, cs: list, memo: dict) -> dict | None:
    key = (round(lat / MEMO_CELL), round(lon / MEMO_CELL))
    if key not in memo:
        memo[key] = bracket(lon, lat, cs)
    return memo[key]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    path = os.path.join(args.cad_dir, f"{args.county}.json")
    data, _stamp = cadio.read(path)

    present = set()
    for rec in data.values():
        if isinstance(rec, dict):
            present.update(rec.get("parcel.plays") or [])
    if not present:
        raise SystemExit(f"{args.county}: no parcel carries a play — run play_bulk first")
    print(f"{args.county} sits over: {', '.join(sorted(present))}")
    missing = sorted(p for p in present if p in NO_CONTOURS)
    if missing:
        print(f"  no EIA contours published for: {', '.join(missing)} "
              f"— thickness stays ABSENT there, which is not the same as thin")

    loaded = {}
    for play in sorted(present & set(PLAYS)):
        iso, elev = PLAYS[play]
        c_t, c_e = contours(iso, "Thick_ft"), contours(elev, "ElevTop_ft")
        loaded[play] = (c_t, c_e)
        print(f"  {play}: {len(c_t)} thickness contours, {len(c_e)} structure contours")
    if not loaded:
        raise SystemExit("no contoured play here; nothing to measure")

    n = t_hit = e_hit = 0
    memos: dict = {}
    for rec in data.values():
        if not isinstance(rec, dict) or rec.get("location.lat") is None:
            continue
        ps = [p for p in (rec.get("parcel.plays") or []) if p in loaded]
        if not ps:
            continue
        n += 1
        lon, lat = rec["location.lon"], rec["location.lat"]
        thick, depth = {}, {}
        for p in ps:
            c_t, c_e = loaded[p]
            b = bracket_memo(lon, lat, c_t, memos.setdefault(("t", p), {}))
            if b:
                thick[p] = b
            b = bracket_memo(lon, lat, c_e, memos.setdefault(("e", p), {}))
            if b:
                depth[p] = b
        if thick:
            rec["parcel.play_thickness_ft"] = thick
            t_hit += 1
        else:
            rec.pop("parcel.play_thickness_ft", None)
        if depth:
            rec["parcel.play_depth_ft"] = depth
            e_hit += 1
        else:
            rec.pop("parcel.play_depth_ft", None)

    cadio.write(path, data, _stamp)
    cells = sum(len(m) for m in memos.values())
    print(f"\n{n:,} parcels over a contoured play — "
          f"thickness on {t_hit:,}, depth on {e_hit:,} "
          f"({cells:,} distinct cells computed)")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
