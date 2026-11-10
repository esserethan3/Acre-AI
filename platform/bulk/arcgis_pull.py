"""One paged pull of an ArcGIS REST layer, cached page by page under a raw
directory, for the water builders that read TCEQ's and TWDB's public map
services. Pages are keyed by offset so a rerun with --no-download rebuilds
from what is on disk and an interrupted pull resumes where it stopped.
"""
from __future__ import annotations

import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from positions import keep  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)
from netrule import Refused, retry  # noqa: E402  (round 6's network rule, for query())

UA = "Mozilla/5.0 (ACRE AI; water layers)"


def get_json(url: str, timeout: int = 180) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


_CA = "/root/.ccr/ca-bundle.crt"


def query(layer_url: str, params: dict, timeout: int = 300, pause: float = 2.0, tries: int | None = None) -> dict:
    """One query of an ArcGIS REST layer (.../MapServer/N) under the network rule (netrule.py). A 403 or 407 is a
    refusal, raised at once and never retried, whether it comes as the HTTP status or in a 200 body, where ArcGIS also
    reports its errors; a reset, a timeout, a 429 or a server error is tried three more times; any other error is
    raised at once. A body short of its stated length is a dropped request. `tries`, for a caller that answers a page
    the service cannot draw in time by asking for less, sets how many times it is asked in all (one at least); a
    refusal is never retried either way."""
    url = f"{layer_url}/query?{urllib.parse.urlencode(params)}"
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)

    def once() -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            body = resp.read()
            n = resp.headers.get("Content-Length")
        if n is not None and int(n) != len(body):
            raise ValueError(f"{len(body):,} bytes against a stated {int(n):,}")
        d = json.loads(body.decode("utf-8", "replace"))
        err = d.get("error") if isinstance(d, dict) else None
        if err:
            code = err.get("code")
            if code in (403, 407):
                raise Refused(f"{layer_url}: refused ({code}), not retried")
            if code == 429 or (isinstance(code, int) and code >= 500):
                raise ValueError(f"the service answered {code}: {err.get('message')}")
            raise RuntimeError(f"{layer_url}: the service answered {code}: {err.get('message')}")
        return d
    return retry(once, layer_url, pause=pause) if tries is None else retry(once, layer_url, tries=max(1, tries), pause=pause)


def pull(layer_url: str, raw_dir: str, do_download: bool, *, out_fields: str = "*", page: int = 1000,
         precision: int = 5, where: str = "1=1", order_by: str | None = None, geometry: bool = True) -> list[dict]:
    """Every feature of layer_url (…/MapServer/N or …/FeatureServer/N), paged
    by resultOffset, each page cached as raw_dir/page_<offset>.json."""
    feats: list[dict] = []
    offset = 0
    while True:
        path = os.path.join(raw_dir, f"page_{offset}.json")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        elif do_download:
            q = {"where": where, "outFields": out_fields, "returnGeometry": "true" if geometry else "false", "outSR": "4326",
                 "resultOffset": str(offset), "resultRecordCount": str(page), "geometryPrecision": str(precision), "f": "json"}
            if order_by:
                q["orderByFields"] = order_by
            d = None
            for attempt in range(4):                     # three retries at most (round 6's network rule)
                try:
                    d = get_json(layer_url + "/query?" + urllib.parse.urlencode(q))
                    if "error" not in d:
                        break
                    if (d.get("error") or {}).get("code") in (403, 407):
                        raise RuntimeError(f"{layer_url}: refused ({d['error'].get('code')}), not retried")
                    print(f"  {layer_url} offset {offset}: {d['error']}; retry {attempt + 1}", file=sys.stderr)
                except (OSError, ValueError) as exc:
                    if getattr(exc, "code", None) in (403, 407):           # a refusal is never retried
                        raise RuntimeError(f"{layer_url}: refused ({getattr(exc, 'code', None)}), not retried") from exc
                    print(f"  {layer_url} offset {offset}: {exc}; retry {attempt + 1}", file=sys.stderr)
                time.sleep(3.0 * (attempt + 1))
            if d is None or "error" in d:
                raise RuntimeError(f"{layer_url} offset {offset}: {d.get('error') if d else 'unreachable'}")
            os.makedirs(raw_dir, exist_ok=True)
            with open(path + ".part", "w", encoding="utf-8") as fh:
                json.dump(d, fh)
            os.replace(path + ".part", path)
        else:
            break
        got = d.get("features") or []
        feats.extend(got)
        if not d.get("exceededTransferLimit") or not got:
            break
        offset += len(got)
    return feats


def in_texas(lat, lon) -> bool:
    try:
        return 25.5 <= float(lat) <= 36.6 and -107.0 <= float(lon) <= -93.4
    except (TypeError, ValueError):
        return False


def point(f: dict) -> tuple | None:
    """(lat, lon) of a point feature, from its geometry or its LAT_DD/LONG_DD
    attributes when the geometry is missing; None when neither is usable."""
    g = f.get("geometry") or {}
    a = f.get("attributes") or {}
    for lat, lon in ((g.get("y"), g.get("x")), (a.get("LAT_DD"), a.get("LONG_DD")), (a.get("LATITUDE"), a.get("LONGITUDE")),
                     (a.get("LatitudeDD"), a.get("LongitudeDD")), (a.get("CoordDDLat"), a.get("CoordDDLong"))):
        if in_texas(lat, lon):
            return keep(lat), keep(lon)          # eight decimals since round 9, step 80 (five before)
    return None
