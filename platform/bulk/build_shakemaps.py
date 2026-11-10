#!/usr/bin/env python3
"""USGS ShakeMap estimates of shaking for the earthquakes of magnitude 4 or more in and near Texas since 2000 →
data/water/shakemaps.json.gz.

    python3 platform/bulk/build_shakemaps.py

WHAT. For an earthquake of note, USGS's ShakeMap estimates how strongly the ground shook across the region around it,
from the event's magnitude and location, ground-motion models and the stations that recorded it. Its MMI layer gives the
Modified Mercalli Intensity, the shaking as people feel it and buildings show it: IV is light (felt indoors by many), V
moderate, VI strong (felt by all, light damage possible), VII very strong. ComCat, USGS's earthquake catalogue, holds a
ShakeMap product for most events of magnitude 4 or more in and near Texas; the Delaware Basin's M5.4 Coalson Draw
earthquake of 2022-11-16 is among them.

HOW IT IS READ. ComCat is asked for every earthquake of magnitude 4 or more since 2000-01-01 inside the box the
seismicity store reads (build_seismicity.BBOX) that carries a ShakeMap, and the list is held to ComCat's own count of the
same query. For each, the event's record names its ShakeMap products; the preferred one (ComCat's highest preferred
weight) is read, and its medium-resolution MMI coverage (coverage_mmi_medium_res.covjson, a grid of 1/60 of a degree, a
little under a mile) is fetched and held to its stated length, its axes (longitude west to east, latitude south to north)
and its shape. The older ShakeMaps (version 3) publish no coverage; for those the map's grid.xml is read instead, every
node held to the place its specification gives it, and a grid finer than 1/60 degree thinned to about it. An event whose
grid does not reach Texas's bounding box, or whose ShakeMap publishes neither file, is set aside, and the meta counts it.
The MMI is kept to the tenth, as bytes of ten times the MMI written in hex, row by row from the south-west corner. Any
other answer stops the build with nothing written.

KEPT, per event: ComCat's id, the ShakeMap's own id, source and version, its review status (automatic or reviewed), the
origin time, magnitude and its type, the epicentre and depth, the place ComCat names, the ShakeMap's peak MMI, and the
grid. NOT KEPT: the stations' readings, and the other layers (peak ground acceleration and velocity, spectral acceleration).

WHAT IT IS NOT. A model's estimate of the shaking at each place, not a measurement there, and not a forecast of
earthquakes to come or a judgment of damage to any building. ShakeMap marks where an estimate rests on few stations;
this keeps the estimate, not that uncertainty. Nor does it say what caused an earthquake: TexNet and the Railroad
Commission study which earthquakes injection or completions induced, and this says nothing of it.

Source: USGS Earthquake Hazards Program, ComCat FDSN event web service and ShakeMap products,
https://earthquake.usgs.gov/fdsnws/event/1/ (public domain).
"""
from __future__ import annotations

import datetime as _dt
import gzip
import io
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "shakemaps.json.gz")
SERVICE = "https://earthquake.usgs.gov/fdsnws/event/1/query"
COUNT = "https://earthquake.usgs.gov/fdsnws/event/1/count"
BBOX = {"minlatitude": 25.5, "maxlatitude": 36.8, "minlongitude": -107.0, "maxlongitude": -93.2}   # the seismicity store's
TEXAS = (-106.65, 25.84, -93.51, 36.50)                           # Texas's own bounding box: west, south, east, north
SINCE = "2000-01-01"
MIN_MAG = 4.0
LAYER = "download/coverage_mmi_medium_res.covjson"
GRID_XML = ("download/grid.xml.zip", "download/grid.xml")         # what the older ShakeMaps (version 3) publish instead
STEP = 1 / 60                                                     # a grid finer than this is thinned to about it
VERSION = "shakemaps-1"
UA = "ACRE AI (reading USGS ShakeMaps)"
_CA = "/root/.ccr/ca-bundle.crt"
PAUSE_S = 0.25                                                    # between requests: ComCat publishes no rate, so be easy


def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str) -> bytes:
    """The body under the network rule: a 403 or 407 refused at once, a body short of its stated length an error."""
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120, context=_ctx()) as r:
                body = r.read()
                n = r.headers.get("Content-Length")
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise netrule.Refused(f"{url}: refused ({e.code}), not retried") from e
            raise
        if n is not None and len(body) != int(n):
            raise ValueError(f"{len(body):,} bytes of the {int(n):,} stated")
        return body
    time.sleep(PAUSE_S)
    return netrule.retry(once, url)


def query() -> dict:
    return {**BBOX, "starttime": SINCE, "minmagnitude": MIN_MAG, "eventtype": "earthquake", "producttype": "shakemap"}


def event_list() -> list[dict]:
    """ComCat's events with a ShakeMap, held to ComCat's count of the same query."""
    q = query()
    body = json.loads(_get(SERVICE + "?" + urllib.parse.urlencode({**q, "format": "geojson", "orderby": "time-asc"})))
    n = int(_get(COUNT + "?" + urllib.parse.urlencode(q)).decode().strip())
    feats = body.get("features") or []
    netrule.counted(len(feats), n, "ComCat's events with a ShakeMap")
    return feats


def preferred_shakemap(detail: dict) -> dict:
    sms = ((detail.get("properties") or {}).get("products") or {}).get("shakemap") or []
    if not sms:
        raise ValueError("the event's record holds no ShakeMap product")
    return max(sms, key=lambda s: (s.get("preferredWeight") or 0, s.get("updateTime") or 0))


def read_grid(cov: dict) -> dict:
    """{x0, y0, dx, dy, nx, ny, mmi10 (hex)} from a ShakeMap MMI coverage, held to its axes and shape."""
    if cov.get("type") != "Coverage" or (cov.get("domain") or {}).get("domainType") != "Grid":
        raise ValueError("the MMI layer is not a gridded coverage")
    ax = cov["domain"]["axes"]
    x, y = ax["x"], ax["y"]
    rng = cov["ranges"]["MMI"]
    nx, ny = int(x["num"]), int(y["num"])
    if rng.get("axisNames") != ["y", "x"] or rng.get("shape") != [ny, nx] or len(rng["values"]) != nx * ny:
        raise ValueError("the MMI grid's shape is not its axes'")
    if not (x["stop"] > x["start"] and y["stop"] > y["start"] and nx > 1 and ny > 1):
        raise ValueError("the MMI grid's axes do not run west to east and south to north")
    vals = rng["values"]
    if any(v is None or not (0 <= v <= 12) for v in vals):
        raise ValueError("an MMI value is missing or off the scale")
    dx, dy = (x["stop"] - x["start"]) / (nx - 1), (y["stop"] - y["start"]) / (ny - 1)
    return {"x0": round(x["start"], 6), "y0": round(y["start"], 6), "dx": round(dx, 9), "dy": round(dy, 9),
            "nx": nx, "ny": ny, "mmi10": bytes(int(round(v * 10)) for v in vals).hex()}


def _attrs(tag: str, text: str) -> dict:
    m = re.search(r"<" + tag + r"\b([^>]*)/?>", text)
    if not m:
        raise ValueError(f"the grid.xml has no <{tag}>")
    return dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))


def read_grid_xml(text: str) -> dict:
    """The same grid from an older ShakeMap's grid.xml: rows from the north-west corner, longitude fastest, each node's
    place held to the specification; a grid finer than 1/60 degree is thinned to about it, every other node."""
    spec = _attrs("grid_specification", text)
    fields = {name: int(i) - 1 for i, name in re.findall(r'<grid_field index="(\d+)" name="(\w+)"', text)}
    if not {"LON", "LAT", "MMI"} <= set(fields):
        raise ValueError("the grid.xml does not name LON, LAT and MMI fields")
    nx, ny = int(spec["nlon"]), int(spec["nlat"])
    x0, y0, x1, y1 = (float(spec[k]) for k in ("lon_min", "lat_min", "lon_max", "lat_max"))
    if not (nx > 1 and ny > 1 and x1 > x0 and y1 > y0):
        raise ValueError("the grid.xml's specification is not a grid")
    dx, dy = (x1 - x0) / (nx - 1), (y1 - y0) / (ny - 1)
    body = text.split("<grid_data>", 1)[-1].split("</grid_data>", 1)[0].split()
    width = len(fields)
    if len(body) != nx * ny * width:
        raise ValueError(f"the grid.xml holds {len(body):,} values, not its {nx} x {ny} nodes' {nx * ny * width:,}")
    vals = [0.0] * (nx * ny)
    lo, la, mm = fields["LON"], fields["LAT"], fields["MMI"]
    for r in range(nx * ny):
        row = body[r * width:(r + 1) * width]
        j, i = divmod(r, nx)                                       # j rows down from the north edge
        if abs(float(row[lo]) - (x0 + i * dx)) > 0.002 or abs(float(row[la]) - (y1 - j * dy)) > 0.002:
            raise ValueError(f"the grid.xml's node {r} is not where its specification puts it")
        v = float(row[mm])
        if not (0 <= v <= 12):
            raise ValueError("an MMI value is missing or off the scale")
        vals[(ny - 1 - j) * nx + i] = v
    kx, ky = max(1, round(STEP / dx)), max(1, round(STEP / dy))
    xs, ys = range(0, nx, kx), range(0, ny, ky)
    thin = [vals[b * nx + a] for b in ys for a in xs]
    return {"x0": round(x0, 6), "y0": round(y0, 6), "dx": round(dx * kx, 9), "dy": round(dy * ky, 9),
            "nx": len(xs), "ny": len(ys), "mmi10": bytes(int(round(v * 10)) for v in thin).hex()}


def reaches_texas(g: dict) -> bool:
    w, s, e, n = TEXAS
    x1, y1 = g["x0"] + g["dx"] * (g["nx"] - 1), g["y0"] + g["dy"] * (g["ny"] - 1)
    return g["x0"] <= e and x1 >= w and g["y0"] <= n and y1 >= s


def one(feat: dict) -> tuple[str, dict | None]:
    """("kept", the event) or the reason it is set aside: its ShakeMap publishes neither an MMI coverage nor a grid.xml,
    or its grid does not reach Texas."""
    p = feat["properties"]
    detail = json.loads(_get(p["detail"]))
    sm = preferred_shakemap(detail)
    sp = sm.get("properties") or {}
    contents = sm.get("contents") or {}
    if contents.get(LAYER):
        g, kind = read_grid(json.loads(_get(contents[LAYER]["url"]))), "coverage_mmi_medium_res"
    else:
        xml = next((k for k in GRID_XML if contents.get(k)), None)
        if not xml:
            return "no_mmi_grid", None
        body = _get(contents[xml]["url"])
        if xml.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(body)) as z:
                names = [n for n in z.namelist() if n.endswith("grid.xml")]
                if len(names) != 1:
                    raise ValueError(f"{feat['id']}: the grid.xml.zip holds {len(names)} grid.xml files")
                body = z.read(names[0])
        g, kind = read_grid_xml(body.decode("utf-8", "replace")), "grid.xml"
    if not reaches_texas(g):
        return "grid_not_reaching_texas", None
    lon, lat, depth = feat["geometry"]["coordinates"]
    return "kept", {
        "id": feat["id"], "shakemap": sm.get("code"), "source": sm.get("source"), "version": sp.get("version"),
        "review": sp.get("review-status"), "time": _dt.datetime.fromtimestamp(p["time"] / 1000, _dt.timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"), "mag": p["mag"], "mag_type": p.get("magType"), "place": p.get("place"),
        "lat": lat, "lon": lon, "depth_km": depth, "max_mmi": float(sp["maxmmi"]) if sp.get("maxmmi") else None,
        "layer": kind, "grid": g,
    }


def build() -> dict:
    read_at = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    feats = event_list()
    events, aside = [], {"no_mmi_grid": [], "grid_not_reaching_texas": []}
    for f in feats:
        kind, e = one(f)
        if e is not None:
            events.append(e)
        else:
            aside[kind].append(f["id"])
    if not events:
        raise ValueError("no ShakeMap reaches Texas")
    meta = {
        "version": VERSION,
        "source": "USGS Earthquake Hazards Program: ComCat's events and their ShakeMap products (MMI, medium resolution)",
        "service": SERVICE, "query": query(), "read_at": read_at,
        "read_ended": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "retrieved": read_at[:10], "events": len(events), "events_with_a_shakemap": len(feats),
        "set_aside": aside,
        "grid": ("each ShakeMap's coverage_mmi_medium_res.covjson: MMI on a grid of 1/60 degree, kept as ten times the "
                 "MMI in hex bytes, row by row from the south-west corner"),
        "mmi_classes": {"IV": "light", "V": "moderate", "VI": "strong", "VII": "very strong", "VIII": "severe"},
        "is_not": ("a model's estimate of shaking, not a measurement at any parcel, not a forecast, not a judgment of "
                   "damage, and no attribution of any earthquake to injection or anything else"),
    }
    return {"meta": meta, "events": events}


def main() -> None:
    try:
        store = build()
    except (ValueError, KeyError, netrule.Refused) as e:
        raise SystemExit(f"FAILED: {e}; nothing is written")
    with gzip.open(OUT + ".part", "wt", encoding="utf-8") as fh:
        json.dump(store, fh, separators=(",", ":"))
    os.replace(OUT + ".part", OUT)
    m = store["meta"]
    top = max(store["events"], key=lambda e: e["mag"])
    print(f"{os.path.relpath(OUT, ROOT)}: {m['events']} ShakeMaps reaching Texas of {m['events_with_a_shakemap']} events "
          f"with one; the largest, M{top['mag']} {top['place']} ({top['time'][:10]}); "
          f"{os.path.getsize(OUT) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
