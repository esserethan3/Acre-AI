#!/usr/bin/env python3
"""
build_highways — every on-system highway in Texas as one dated layer, pulled once:

    python3 platform/bulk/build_highways.py

    data/facilities/highways.geojson    TxDOT's Roadway Inventory: the roadbeds of the
                                        interstate, US, state highway, loop, spur, toll
                                        and business systems (highway_bulk.HIGHWAY), one
                                        feature per highway, its centrelines as lines

WHY A HELD LAYER. highway_bulk measures every parcel of a county against the
segments it pulls for that county's box, and keeps them in a cache that is not
in the repository. A point with no parcel behind it, the mean of a dossier's
wells, had nothing to be measured against. This is the same inventory, the same
systems and the same generalisation (0.0002 degrees, about 20 m), pulled for the
whole state and kept with the day it was read and the day TxDOT last edited the
layer, so a distance at a point is the distance a parcel there would be given.

ALL OF IT OR NONE. The service is paged by OBJECTID, as highway_bulk pages it,
and the segments read are held to the service's own count for the same query
(netrule.counted): a pull the service cut short writes nothing. Each page is one
GET under round 6's network rule (netrule.get). The lines are joined end to end
where one segment ends on the vertex the next begins at, which drops the
repeated vertex and nothing else: the pieces written are checked to be the
pieces read.

WHAT IT IS NOT. A centreline, frontage roads among the roadbeds. Not an
interchange, a driveway permit or a load limit. Farm-to-market and ranch roads
are state-maintained and are left out, as highway_bulk leaves them out.
"""
from __future__ import annotations

import collections
import json
import os
import ssl
import sys
import time
import urllib.parse
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                      # noqa: E402
from build_facilities import FACILITIES, _write                     # noqa: E402
from highway_bulk import HIGHWAY, PAGE, URL, pretty                 # noqa: E402

LAYER = URL[:-len("/query")]
WHERE = "HSYS IN (" + ",".join(f"'{h}'" for h in HIGHWAY) + ")"
OFFSET = "0.0002"                  # the tolerance highway_bulk.pull asks for, in degrees
PAUSE_S = 0.5                      # between pages: a hundred pages in a row is no reason to hurry the service
DEST = os.path.join(FACILITIES, "highways.geojson")
_CA = "/root/.ccr/ca-bundle.crt"
_UA = {"User-Agent": "Mozilla/5.0 (acre-highway)"}

Segment = tuple[str, str, list]


def _json(url: str, params: dict, what: str) -> dict:
    """One GET's JSON under the network rule. The service answers a failed query with status 200 and an error
    object: that is no answer, and it is raised, not read as an empty page."""
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    d = json.loads(netrule.get(f"{url}?{urllib.parse.urlencode(params)}", what, headers=_UA, timeout=120, context=ctx))
    if not isinstance(d, dict) or d.get("error"):
        raise RuntimeError(f"{what}: the service answered {str((d or {}).get('error') if isinstance(d, dict) else d)[:160]}")
    return d


def edited() -> str | None:
    """The day TxDOT last edited the layer's data, as the layer itself states it."""
    ms = (_json(LAYER, {"f": "json"}, "the Roadway Inventory layer").get("editingInfo") or {}).get("dataLastEditDate")
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date().isoformat() if isinstance(ms, (int, float)) else None


def published() -> int:
    """The service's own count of the segments the pull selects."""
    return int(_json(URL, {"where": WHERE, "returnCountOnly": "true", "f": "json"}, "the Roadway Inventory count")["count"])


def pull(pause: float = PAUSE_S, say=print) -> tuple[list[Segment], int]:
    """([(HSYS, HWY, path)], the segments read) for every segment of the systems, statewide, each path a list of
    [lon, lat]. Paged by OBJECTID, as highway_bulk.pull pages a county, with the same fields and the same
    generalisation; a segment drawn as more than one path gives one piece per path, and counts once."""
    out: list[Segment] = []
    last, feats_read, page = -1, 0, 0
    while True:
        d = _json(URL, {"where": f"{WHERE} AND OBJECTID > {last}", "outFields": "OBJECTID,HSYS,HWY",
                        "orderByFields": "OBJECTID", "returnGeometry": "true", "outSR": "4326",
                        "maxAllowableOffset": OFFSET, "geometryPrecision": "6", "resultRecordCount": PAGE, "f": "json"},
                  f"the Roadway Inventory after OBJECTID {last}")
        feats = d.get("features")
        if feats is None:
            raise RuntimeError(f"the Roadway Inventory after OBJECTID {last}: an answer with no features in it")
        for f in feats:
            a = f.get("attributes") or {}
            last = max(last, int(a["OBJECTID"]))
            for path in (f.get("geometry") or {}).get("paths", []):
                if len(path) >= 2:
                    out.append((str(a.get("HSYS") or ""), str(a.get("HWY") or ""), [[float(x), float(y)] for x, y in path]))
        feats_read += len(feats)
        page += 1
        if page % 20 == 0:
            say(f"  {feats_read:,} segments read")
        if len(feats) < PAGE:
            return out, feats_read
        time.sleep(pause)


def _pieces(paths: list) -> collections.Counter:
    """Every vertex-to-vertex piece of some paths, direction kept: what a distance is measured against."""
    return collections.Counter((tuple(a), tuple(b)) for p in paths for a, b in zip(p, p[1:]))


def chain(paths: list) -> list:
    """The same paths, joined end to end wherever one ends on the vertex another begins at. Only the repeated vertex
    goes: every piece of every path is still there, once, in the order it was drawn."""
    starts: dict = collections.defaultdict(list)
    for i, p in enumerate(paths):
        starts[tuple(p[0])].append(i)
    ends = collections.Counter(tuple(p[-1]) for p in paths)
    used = [False] * len(paths)
    out = []
    # begin with the paths nothing leads into, so each chain is as long as it can be; whatever is left is a ring
    order = [i for i, p in enumerate(paths) if not ends[tuple(p[0])]] + list(range(len(paths)))
    for i in order:
        if used[i]:
            continue
        used[i] = True
        line = list(paths[i])
        while True:
            nxt = next((j for j in starts[tuple(line[-1])] if not used[j]), None)
            if nxt is None:
                break
            used[nxt] = True
            line += paths[nxt][1:]
        out.append(line)
    if _pieces(out) != _pieces(paths):
        raise RuntimeError("joining the segments changed what they cover; nothing is written")
    return out


def features(segs: list[Segment]) -> list[dict]:
    """One feature per highway: its system, the inventory's own code, the name highway_bulk prints, a box and its lines."""
    by: dict = collections.defaultdict(list)
    for hsys, hwy, path in segs:
        by[(hsys, hwy)].append(path)
    feats = []
    for (hsys, hwy), paths in sorted(by.items()):
        lines = chain(paths)
        xs = [x for ln in lines for x, _ in ln]
        ys = [y for ln in lines for _, y in ln]
        feats.append({"type": "Feature", "bbox": [min(xs), min(ys), max(xs), max(ys)],
                      "properties": {"HSYS": hsys, "HWY": hwy, "NAME": pretty(hwy, hsys), "PIECES": len(paths)},
                      "geometry": {"type": "MultiLineString", "coordinates": lines}})
    return feats


def main() -> None:
    print("TxDOT Roadway Inventory, the on-system highways of Texas → data/facilities/highways.geojson")
    when = edited()
    n = published()
    print(f"  the service counts {n:,} segments; its data was last edited {when}")
    segs, read = pull()
    netrule.counted(read, n, "TxDOT Roadway Inventory, on-system highways")
    again = published()
    if again != n:
        raise RuntimeError(f"the inventory changed while it was read ({n:,} segments counted before, {again:,} after); nothing is written")
    feats = features(segs)
    by_system = collections.Counter(s[0] for s in segs)
    _write(DEST, feats, {
        "source": "TxDOT Roadway Inventory (Transportation Planning and Programming Division), ArcGIS Online feature service",
        "source_url": LAYER,
        "where": WHERE,
        "data_last_edited": when,
        "segments_read": read,
        "segments_the_service_counts": n,
        "pieces": len(segs),
        "pieces_by_system": {k: by_system[k] for k in HIGHWAY},
        "vertices": sum(len(ln) for f in feats for ln in f["geometry"]["coordinates"]),
        "generalised": f"maxAllowableOffset {OFFSET} degrees (about 20 m) at six decimal places, as highway_bulk pulls a county's segments",
        "licence": "TxDOT open data, free use with attribution",
        "attribution": "TxDOT",
        "fields": {"HSYS": "the highway system, the name's prefix: interstate, US, state highway, loop, spur, toll or business route "
                           "(IH US SH SL SS TL BI BU BS BF), the systems highway_bulk measures",
                   "HWY": "the inventory's own highway code, 'IH0020'", "NAME": "that code as highway_bulk prints it, 'IH 20'",
                   "PIECES": "how many pieces of line, as the inventory draws them, the highway's lines were joined from"},
        "note": ("roadbed centrelines, frontage roads among them, joined end to end where they meet; farm-to-market and "
                 "ranch roads are left out as highway_bulk leaves them out. A centreline distance is not access: not an "
                 "interchange, a driveway permit or a load limit."),
    })
    print(f"  {len(feats):,} highways from {read:,} segments ({len(segs):,} pieces)")


if __name__ == "__main__":
    main()
