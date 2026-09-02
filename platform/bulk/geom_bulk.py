#!/usr/bin/env python3
"""
geom_bulk — pull real parcel BOUNDARIES for the value-screen leads.

    python3 platform/bulk/geom_bulk.py --county Williamson

WHY THIS EXISTS. Every cad_local row carries a centroid and a CAD-stated
acreage, and nothing else about the parcel's shape. That single absence is
behind three separate compromises:

  * NO_LEGAL_ACCESS is permanently starved — frontage needs a boundary, so
    access_bulk can only ever measure centroid-to-road distance and add doubt.
  * sfha_fraction is a PROXY. terrain_bulk's FloodIndex.fraction clips to the
    polygon when handed `rings` and otherwise samples a grid over a square of
    the parcel's area centred on the centroid. Nothing has ever populated
    `rings` on the bulk path, so every flood share in the product comes from
    that square — including the ones that block leads on the terminal 60% gate
    and the ones that now drive Blanco's lot arithmetic.
  * The acreage is whatever the appraisal district typed. Nothing checks it.

Both ends of the contract already existed: landingest._points_in_parcel and
_ring_area_m2 consume exactly this ring format, and terrain_bulk reads
rec["rings"]. The slot was designed and never filled. This fills it.

WHY NOT StratMap. The converter reads the shapefile and already shoelaces
rings, so the geometry was in hand once — but the source ZIPs are not in this
container, and re-downloading fourteen counties of parcel shapefiles to recover
polygons for 18.6k leads is the wrong trade against a fixed disk allowance.

HOW IT ASKS. Batched by APN against the county's own public parcel service,
100 per POST — measured at 99 features in 1.3s for ~36 KB, so a 987-lead county
is ten requests rather than a thousand. That is the difference between a polite
pull and an impolite one, and it is why this does not reuse refine_cad's
one-point-per-request pattern.
"""

from __future__ import annotations
import argparse, json, math, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from landingest import _ring_area_m2                        # noqa: E402
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

# Which service answers for a county, and which of its fields carries the APN
# our rows are keyed by. PARCELID and QuickRefID both match on Williamson;
# PARCELID is the documented parcel key, so that is the one asked for.
COUNTIES = {
    "Williamson": {
        "url": ("https://gis.wilco.org/arcgis/rest/services/public/"
                "county_wcad_parcels/MapServer/0/query"),
        "apn_field": "PARCELID",
        "source": "Williamson County GIS / WCAD public parcel MapServer",
    },
    "Travis": {
        "url": ("https://gis.traviscountytx.gov/server1/rest/services/"
                "Boundaries_and_Jurisdictions/TCAD/MapServer/0/query"),
        # NOT PROP_ID, which is a different numeric key entirely (our
        # '195380101' is geo_id '0195380101'; that parcel's PROP_ID is 777862).
        # StratMap drops the leading zero, so the service key is our APN padded
        # back to ten. Verified 8/8 before pulling nine thousand.
        "apn_field": "geo_id",
        "pad": 10,
        "source": "Travis County GIS / TCAD public MapServer",
    },
}

BATCH = 100                    # APNs per POST; well under the 2000 record cap
PAUSE = 0.6                    # someone else's server
# ~2 m at this latitude. Fine enough for flood clipping and frontage, coarse
# enough that a county of leads is single-digit megabytes.
OFFSET = "0.00002"
_CA = "/root/.ccr/ca-bundle.crt"
SQM_PER_ACRE = 4046.8564224


def _post(url: str, params: dict, timeout: int = 60) -> dict | None:
    """POST rather than GET: an IN clause of 100 APNs outgrows a query string.

    Retries on the same reasoning refine_cad learned the hard way — these
    services reset connections under sustained polling, and a single attempt
    turns a transient blip into a permanent gap in the data.
    """
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    body = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=body,
                                 headers={"User-Agent": "Mozilla/5.0 (acre-geom)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == 2:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def service_key(cfg: dict, apn: str) -> str:
    """Our APN as this county's service spells it.

    Travis is the reason this exists: StratMap publishes GEO_ID with the
    leading zero dropped, so our '195380101' is the service's '0195380101'.
    Guessing the field name instead of checking cost one wrong config already.
    """
    pad = cfg.get("pad")
    return apn.zfill(pad) if pad else apn


def fetch_rings(cfg: dict, apns: list[str]) -> dict[str, list]:
    """{our apn: rings} for one batch. An APN the service does not return is
    simply absent — never an empty ring list, which downstream would read as a
    parcel with no area rather than a parcel we failed to ask about.

    Results come back keyed by OUR apn, resolved through the batch's own
    key map rather than by reversing the transform: a county whose format is
    lossy in reverse would otherwise silently mis-file its geometry.
    """
    field = cfg["apn_field"]
    by_key = {service_key(cfg, a): a for a in apns}
    quoted = ",".join("'" + k.replace("'", "''") + "'" for k in by_key)
    d = _post(cfg["url"], {
        "where": f"{field} IN ({quoted})", "outFields": field,
        "returnGeometry": "true", "outSR": "4326", "geometryPrecision": "6",
        "maxAllowableOffset": OFFSET, "f": "json"})
    out: dict[str, list] = {}
    for f in (d or {}).get("features") or []:
        key = str((f.get("attributes") or {}).get(field) or "").strip()
        rings = (f.get("geometry") or {}).get("rings")
        apn = by_key.get(key)
        if apn and rings:
            out[apn] = rings
    return out


def measured_acres(rings: list) -> float | None:
    lat = rings[0][0][1] if rings and rings[0] else None
    if lat is None:
        return None
    m2 = _ring_area_m2(rings, lat)
    return round(m2 / SQM_PER_ACRE, 3) if m2 > 40 else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--refresh", action="store_true",
                    help="re-pull parcels that already carry rings")
    ap.add_argument("--limit", type=int, help="stop after N leads (for a trial run)")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    cfg = COUNTIES.get(args.county)
    if not cfg:
        raise SystemExit(f"no parcel geometry service registered for {args.county} "
                         f"(have: {', '.join(sorted(COUNTIES))})")

    scr = os.path.join(args.cad_dir, f"{args.county}.value_screen.json")
    if not os.path.exists(scr):
        raise SystemExit(f"needs {os.path.basename(scr)} — run value_screen.py first")
    with open(scr) as fh:
        apns = [t["apn"] for t in json.load(fh).get("targets", [])]
    cad_path = os.path.join(args.cad_dir, f"{args.county}.json")
    cad = cadio.load(cad_path)                 # plain or gzipped at rest

    todo = [a for a in apns if a in cad
            and (args.refresh or not cad[a].get("rings"))]
    print(f"{args.county}: {len(apns):,} leads, {len(todo):,} to pull "
          f"({len(apns) - len(todo):,} already have rings)")
    if args.limit:
        todo = todo[:args.limit]

    got, missed, verts = 0, [], 0
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        rings_by_apn = fetch_rings(cfg, batch)
        for a in batch:
            r = rings_by_apn.get(a)
            if not r:
                missed.append(a)
                continue
            cad[a]["rings"] = r
            got += 1
            verts += sum(len(ring) for ring in r)
        print(f"  {min(i + BATCH, len(todo)):>6,}/{len(todo):,}  "
              f"matched {got:,}  missing {len(missed):,}", flush=True)
        time.sleep(PAUSE)

    # The stated acreage has never been checked against anything. Report the
    # disagreement rather than silently preferring either number: which one is
    # right is a question about a specific parcel, not a rule.
    diffs = []
    for a in apns:
        rec = cad.get(a) or {}
        stated, rings = rec.get("parcel.gross_acres"), rec.get("rings")
        if not rings:
            continue
        m = measured_acres(rings)
        if not m:
            continue
        # Recorded alongside the stated figure, never over it. Which number is
        # right is a question about a specific parcel, and the consumer that
        # cares (the value screen, whose whole output is $/acre) is better
        # placed to decide than a bulk puller is.
        rec["parcel.measured_acres"] = m
        if stated:
            diffs.append((abs(m - stated) / stated, stated, m, a))
    if diffs:
        diffs.sort(reverse=True)
        over10 = sum(1 for d in diffs if d[0] > 0.10)
        med = diffs[len(diffs) // 2][0]
        print(f"\nacreage, measured vs CAD-stated on {len(diffs):,} parcels:")
        print(f"  median disagreement {med:.1%} · over 10%: {over10:,} "
              f"({over10 / len(diffs):.0%})")
        for d, stated, m, a in diffs[:5]:
            print(f"    {a:>18s}  stated {stated:>9,.2f} ac  measured {m:>9,.2f} ac  ({d:.0%})")

    with open(cad_path, "w") as fh:
        json.dump(cad, fh)
    print(f"\n{got:,} parcels now carry boundaries ({verts:,} vertices); "
          f"{len(missed):,} not returned by the service")
    print(f"wrote {cad_path}")


if __name__ == "__main__":
    main()
