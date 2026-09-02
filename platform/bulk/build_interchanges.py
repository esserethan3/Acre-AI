#!/usr/bin/env python3
"""
build_interchanges — every freeway exit in Texas, from OpenStreetMap, pulled once:

    python3 platform/bulk/build_interchanges.py

    data/facilities/interchanges.geojson   OSM highway=motorway_junction nodes
                                           (11,153 in Texas): the exit's ref and
                                           name where mapped

The one thing the TxDOT inventory cannot say: WHERE a limited-access road can
be entered. highway_bulk measures the state highway and the interstate as
centrelines; with this layer it also measures the nearest ramp, which is the
distance a truck drives. Overpass answers a statewide query in half a minute
on a good day and times out on a bad one — the pull retries across mirrors
and falls back to the tag-less form (coordinates only) rather than fail.

Data © OpenStreetMap contributors, ODbL 1.0 (openstreetmap.org/copyright).
The produced sentence carries the attribution; the layer file keeps it in
its meta.
"""
from __future__ import annotations
import json, os, ssl, sys, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

MIRRORS = ("https://overpass.kumi.systems/api/interpreter", "https://overpass-api.de/api/interpreter")
TX = "(25.8,-106.7,36.5,-93.5)"
QUERIES = ('[out:json][timeout:600];node["highway"="motorway_junction"]' + TX + ';out body qt;',
           '[out:json][timeout:600];node["highway"="motorway_junction"]' + TX + ';out skel qt;')
_CA = "/root/.ccr/ca-bundle.crt"


def overpass(query: str, retries: int = 3) -> list | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    for attempt in range(retries):
        for host in MIRRORS:
            try:
                req = urllib.request.Request(host, data=("data=" + urllib.parse.quote(query)).encode(),
                                             headers={"User-Agent": "Mozilla/5.0 (acre-interchanges)",
                                                      "Content-Type": "application/x-www-form-urlencoded"})
                with urllib.request.urlopen(req, timeout=900, context=ctx) as r:
                    return json.loads(r.read()).get("elements", [])
            except Exception as e:
                print(f"  {host.split('/')[2]}: {str(e)[:70]}", flush=True)
        time.sleep(min(120, 20 * 2 ** attempt))
    return None


def main() -> None:
    print("OpenStreetMap motorway_junction nodes, Texas → data/facilities/interchanges.geojson")
    els = None
    for q in QUERIES:
        els = overpass(q)
        if els:
            break
        print("  falling back to the tag-less query" if q == QUERIES[0] else "  no answer")
    if not els:
        raise SystemExit("Overpass unreachable — the existing layer, if any, stands")
    feats = []
    for e in els:
        if e.get("type") != "node" or e.get("lat") is None:
            continue
        t = e.get("tags") or {}
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(e["lon"], 6), round(e["lat"], 6)]},
                      "properties": {"OSM_ID": e.get("id"), "REF": t.get("ref") or None, "NAME": t.get("name") or None}})
    tagged = sum(1 for f in feats if f["properties"]["REF"] or f["properties"]["NAME"])
    _write(os.path.join(FACILITIES, "interchanges.geojson"), feats, {
        "source": "OpenStreetMap highway=motorway_junction nodes via Overpass — © OpenStreetMap contributors, ODbL 1.0",
        "licence": "https://www.openstreetmap.org/copyright", "bbox": TX, "tagged": tagged,
        "fields": {"REF": "exit number as signed, where mapped", "NAME": "exit name, where mapped"},
        "note": "an exit node is where a ramp leaves the freeway: the distance a truck drives, not the centreline"})
    print(f"  {tagged:,} of {len(feats):,} carry an exit ref or name")


if __name__ == "__main__":
    main()
