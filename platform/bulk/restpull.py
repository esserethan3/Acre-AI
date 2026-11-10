"""Small shared reader for the free-data builders that pull a public ArcGIS REST
layer once: GET with the session's CA bundle and a bounded retry, a paged
/query that hashes every page it read (the SHA-256 goes in the store's meta so
a rebuild can be compared byte for byte), a count check so an incomplete pull
never replaces a good store, and an atomic gzip-JSON write.

No credentials, no tokens: every layer these builders read is public.
"""
from __future__ import annotations

import gzip
import io
import hashlib
import json
import os
import ssl
import time
import urllib.parse
import urllib.request

_CA = "/root/.ccr/ca-bundle.crt"
UA = "Mozilla/5.0 (ACRE AI free-data builders)"


def fetch(url: str, timeout: int = 180, tries: int = 4) -> bytes:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout, context=ctx) as r:
                return r.read()
        except OSError as e:
            if getattr(e, "code", None) in (403, 407):                   # a refusal is never retried (round 6's network rule)
                raise SystemExit(f"{url}: refused ({getattr(e, 'code', None)}), not retried")
            last = e
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"{url}: {last}")


def get(url: str, params: dict) -> dict:
    d = json.loads(fetch(url + "?" + urllib.parse.urlencode(params)))
    if isinstance(d, dict) and "error" in d:
        raise SystemExit(f"{url}: {str(d['error'])[:200]}")
    return d


def count(layer: str, params: dict) -> int:
    return int(get(layer + "/query", {**params, "returnCountOnly": "true", "f": "json"})["count"])


def paged(layer: str, params: dict, page: int = 1000, order: str = "OBJECTID") -> tuple[list, str]:
    """Every feature matching params, paged by resultOffset; (features, sha256 of the pages)."""
    out, off, h = [], 0, hashlib.sha256()
    while True:
        q = {**params, "resultOffset": off, "resultRecordCount": page, "orderByFields": order, "f": "json"}
        raw = fetch(layer + "/query?" + urllib.parse.urlencode(q))
        h.update(raw)
        d = json.loads(raw)
        if "error" in d:
            raise SystemExit(f"{layer}: {str(d['error'])[:200]}")
        feats = d.get("features") or []
        out += feats
        if not feats or (len(feats) < page and not d.get("exceededTransferLimit")):
            return out, h.hexdigest()
        off += len(feats)


def complete(layer: str, params: dict, **kw) -> tuple[list, str, int]:
    """paged() that stops the build when it returns fewer features than the layer counts."""
    n = count(layer, {k: v for k, v in params.items() if k in ("where", "geometry", "geometryType", "inSR", "spatialRel")})
    feats, sha = paged(layer, params, **kw)
    if len(feats) != n:
        raise SystemExit(f"{layer}: incomplete pull ({len(feats)} of {n}); the old store is kept")
    return feats, sha, n


def bbox(rings: list) -> list:
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    return [min(xs), min(ys), max(xs), max(ys)]


def write(path: str, obj: dict) -> float:
    """Atomic gzip-JSON write; returns MB on disk."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    # mtime=0 and no file name in the gzip header: the same content writes the same bytes, so a re-run is checkable by checksum
    with open(tmp, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz, \
            io.TextIOWrapper(gz, encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"))
    os.replace(tmp, path)
    return os.path.getsize(path) / 1e6
