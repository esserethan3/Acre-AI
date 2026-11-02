"""
leadfile — read and write the map's lead exports (app/leads_*.geojson[.gz]).

TWO FORMATS, ONE READER. The exports used to be plain GeoJSON, and on disk they
were mostly the same sentences over and over: a county's drought, water-plan and
desired-future-condition lines are identical on every one of its leads, and
the groundwater line has a dozen distinct values across 566 features. Comal's
value export measured 19.5 MB of which 5.4 MB was distinct; gzip alone could
not find the repeats because each feature (~34 KB) is longer than gzip's 32 KB
window. So the compact format ("leads-v2") stores each repeated string once:

    {"type": "FeatureCollection", "acre_format": "leads-v2",
     "shared": {"drought": ["<text>", ...], ...},
     "features": [{"type": "Feature", "geometry": ...,
                   "properties": {"drought": 0, "score": 71.2, ...}}]}

A key listed in `shared` holds, on every feature that has it, the integer
position of its value in that key's table; every other property is literal. The
file is gzipped with mtime 0 and no name in the header, so the same export
writes the same bytes. Expanded, a v2 file is the v1 FeatureCollection it was
made from, property for property — `write` proves that before the file
replaces anything (see `write`).

Every consumer reads through `load`, which takes either format, so a county not
yet re-exported keeps working beside one that has been.
"""
from __future__ import annotations

import glob
import gzip
import io
import json
import os
import time
from datetime import datetime, timezone

FORMAT = "leads-v2"
V1, V2 = ".geojson", ".geojson.gz"


def key_of(path: str) -> str:
    """leads_comal.geojson / leads_comal.geojson.gz -> leads_comal."""
    b = os.path.basename(path)
    return b[:-len(V2)] if b.endswith(V2) else b[:-len(V1)] if b.endswith(V1) else b


def path_for(app: str, key: str) -> str | None:
    """The file that currently holds a dataset: the compact one if written, else the plain one."""
    for ext in (V2, V1):
        p = os.path.join(app, key + ext)
        if os.path.exists(p):
            return p
    return None


def paths(app: str, prefix: str = "leads_") -> list[str]:
    """One file per dataset key, sorted by key; where both formats exist (an
    interrupted swap), the compact one — it is only ever renamed into place
    after it has been proven equal to what it replaces."""
    keys = {key_of(p) for p in glob.glob(os.path.join(app, prefix + "*" + V1))}
    keys |= {key_of(p) for p in glob.glob(os.path.join(app, prefix + "*" + V2))}
    return [p for k in sorted(keys) if (p := path_for(app, k))]


def expand(doc: dict) -> dict:
    """A v2 document back to plain GeoJSON, in place; a v1 document unchanged."""
    shared = doc.pop("shared", None)
    doc.pop("acre_format", None)
    if shared:
        for f in doc.get("features") or []:
            p = f.get("properties") or {}
            for k, table in shared.items():
                if k in p:
                    p[k] = table[p[k]]
    return doc


def load(path: str) -> dict:
    """Either format, as a plain GeoJSON FeatureCollection."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return expand(json.loads(raw))


def compact(fc: dict) -> dict:
    """The v2 document for a plain FeatureCollection. A key is shared when every
    value it takes is a string and at least one value repeats; numbers (the
    score, the sub-scores the map paints with) and one-off strings stay inline."""
    feats = fc.get("features") or []
    seen: dict = {}
    for f in feats:
        for k, v in (f.get("properties") or {}).items():
            s = seen.setdefault(k, [True, 0, set()])
            if not isinstance(v, str):
                s[0] = False
            elif s[0]:
                s[1] += 1
                s[2].add(v)
    keys = [k for k, (ok, n, d) in seen.items() if ok and len(d) < n]
    tables: dict = {k: [] for k in keys}
    pos: dict = {k: {} for k in keys}
    out = []
    for f in feats:
        props = {}
        for k, v in (f.get("properties") or {}).items():
            if k in pos:
                i = pos[k].get(v)
                if i is None:                       # first appearance order: deterministic
                    i = pos[k][v] = len(tables[k])
                    tables[k].append(v)
                props[k] = i
            else:
                props[k] = v
        out.append({**{k: v for k, v in f.items() if k != "properties"}, "properties": props})
    return {"type": "FeatureCollection", "acre_format": FORMAT, "shared": tables, "features": out}


def encode(fc: dict) -> bytes:
    body = json.dumps(compact(fc), separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as gz:
        gz.write(body)
    return buf.getvalue()


def write(app: str, key: str, fc: dict) -> dict:
    """Write dataset `key` in the compact format, atomically, and only once it
    reads back equal to `fc`.

    The temp file sits beside the destination (same filesystem, so the rename
    is atomic) under a name no reader globs; it is read back through `load`
    and compared with the FeatureCollection it was made from — every feature,
    every property, every coordinate — and renamed into place only if they are
    equal. Then the plain file it supersedes, if any, is removed: a key never
    has two finished files after a completed write, and a crash between the
    rename and the removal leaves the compact file, which `paths` prefers.

    Returns {"path", "bytes", "features", "plain_bytes"} for the caller's
    manifest and log."""
    dest = os.path.join(app, key + V2)
    tmp = os.path.join(app, "." + key + V2 + ".partial")
    data = encode(fc)
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    try:
        back = load(tmp)
        if back.get("features") != json.loads(json.dumps(fc.get("features") or [])):
            raise ValueError(f"{key}: the compact file does not read back equal to its source")
    except Exception:
        os.remove(tmp)
        raise
    os.replace(tmp, dest)
    plain = os.path.join(app, key + V1)
    if os.path.exists(plain):
        os.remove(plain)
    return {"path": dest, "bytes": len(data), "features": len(fc.get("features") or []),
            "plain_bytes": len(json.dumps(fc, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))}


def freshness(inputs: dict) -> dict:
    """When this export was built and how old its inputs were, for the manifest
    entry: {"built": UTC minute, "inputs": {name: UTC minute of the file's last
    write, or None when the input is absent}}. An input's write time says when
    it was last produced, not that every source behind it is current."""
    def ts(t: float) -> str:
        return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M")
    return {"built": ts(time.time()),
            "inputs": {k: (ts(os.path.getmtime(p)) if p and os.path.exists(p) else None)
                       for k, p in inputs.items()}}
