"""What the golden-row readers share (round 6, step 54): the parcel records, round 6's network rule, distances, and
the comparison of what a reader found with the row as rendered.

THE NETWORK RULE. A reset, a timeout, a rate limit (429) or a server error is tried again, three more times at most. A
403 or 407 is a refusal: reported at once, never retried and never worked around. Certificate checks stay on. A body
short of its stated length is an error; a reader that pages a source with no stated length holds the rows it read to
the count the source publishes (the portal's count(*), ComCat's count method) where there is one.

THE COMPARISON. A reader re-derives a row's checked facts from the source, apart from the builder, and writes each as
the row phrases it. `compare` says, fact by fact, whether the row as rendered says the same; a difference is for a
person to read, not a failure to hide: a source that moved on since the store was built is a difference with a cause.
No reader reads or prints an operator, lease, well, supplier, trade, ingredient or facility name.
"""
from __future__ import annotations

import functools
import gzip
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pyproj import Geod as _Geod  # distances on the GRS80 ellipsoid, as the platform measures (round 7, step 62)
_GEOD = _Geod(ellps="GRS80")

UA = "ACRE AI golden check"
RETRIES = 3
MILE = 1609.344


class Refused(RuntimeError):
    """A 403 or 407: never retried, never worked around."""


def get(url: str, data: bytes | None = None, timeout: int = 300, headers: dict | None = None, context=None) -> bytes:
    """One request's body, whole, under round 6's rule. `context` is an SSL context that verifies (never one that does not)."""
    last: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout, context=context) as r:
                body = r.read()
                n = r.headers.get("Content-Length")
            if n is not None and len(body) != int(n):
                raise OSError(f"{len(body):,} of {int(n):,} bytes")
            return body
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise Refused(f"{url[:160]}: {e.code} {e.reason} (not retried)") from e
            if e.code != 429 and e.code < 500:
                raise RuntimeError(f"{url[:160]}: {e.code} {e.reason}") from e
            last = e
        except OSError as e:                                  # a reset, a timeout, a short body
            last = e
        if attempt < RETRIES:
            time.sleep(3 * 2 ** attempt)
    raise RuntimeError(f"{url[:160]}: {last}")


def mozilla_context():
    """Verification on, against certifi's Mozilla roots joined to the agent proxy's CA bundle where there is one: TexNet's
    certificates chain to a root (emSign Root CA - G1) that is in Mozilla's list but not every image's trust store."""
    import os
    import ssl

    import certifi
    ctx = ssl.create_default_context(cafile=certifi.where())
    if os.path.exists("/root/.ccr/ca-bundle.crt"):
        ctx.load_verify_locations(cafile="/root/.ccr/ca-bundle.crt")
    return ctx


def get_json(url: str, **kw):
    return json.loads(get(url, **kw).decode("utf-8"))


def soda(dataset: str, params: dict, host: str = "https://data.texas.gov") -> list:
    """Rows from the Texas Open Data Portal, paged, then held to the portal's own count of the same query."""
    out, off, page = [], 0, 50_000
    base = {k: v for k, v in params.items() if k not in ("$limit", "$offset")}
    while True:
        rows = get_json(f"{host}/resource/{dataset}.json?" + urllib.parse.urlencode({**base, "$limit": page, "$offset": off}))
        out += rows
        if len(rows) < page:
            break
        off += page
    if "$group" not in base and "$select" in base and "count(" not in base["$select"]:
        q = {"$select": "count(*) as n", **({"$where": base["$where"]} if "$where" in base else {})}
        n = int(get_json(f"{host}/resource/{dataset}.json?" + urllib.parse.urlencode(q))[0]["n"])
        if n != len(out):
            raise RuntimeError(f"{dataset}: {len(out):,} rows read against the {n:,} the portal counts")
    return out


PERMIAN_UNITS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data",
                             "overlays", "permian_aus.geojson")


@functools.lru_cache(maxsize=1)
def _permian_units() -> tuple:
    """USGS's Permian assessment units as the overlay holds them, for point tests: ((play, geometry), ...), the two
    basins' shale units first, then the Permian Basin Province's 2008 units."""
    from shapely.geometry import shape
    from shapely.prepared import prep
    with open(PERMIAN_UNITS, encoding="utf-8") as fh:
        feats = json.load(fh).get("features") or []
    plays = (("Delaware Basin", "Permian (Delaware)"), ("Midland Basin", "Permian (Midland)"),
             ("Permian Basin Province", "Permian (shelf and platform)"))
    return tuple((p, prep(shape(f["geometry"]))) for b, p in plays for f in feats
                 if (f.get("properties") or {}).get("basin") == b)


def permian_play(lat: float, lon: float) -> str:
    """A point in the Permian box by USGS's units: the Delaware's, the Midland's, shelf and platform, else other."""
    from shapely.geometry import Point
    pt = Point(lon, lat)
    return next((p for p, g in _permian_units() if g.contains(pt)), "other")


def hav(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Metres along the GRS80 ellipsoid (the name is kept for the readers that call it)."""
    return _GEOD.inv(lon1, lat1, lon2, lat2)[2]


def box(lat: float, lon: float, miles: float) -> tuple[float, float, float, float]:
    """(south, west, north, east) enclosing a circle of `miles` around a point, with a margin."""
    dlat = miles * MILE / 111_000.0 * 1.02
    dlon = dlat / math.cos(math.radians(lat))
    return lat - dlat, lon - dlon, lat + dlat, lon + dlon


def parcels(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["parcels"]


def compare(name: str, row: str, line: str | None, phrases: list[str], silent: bool = False) -> dict:
    """Each phrase the reader wrote, found in the row as rendered or not."""
    if silent or not phrases:
        return {"parcel": name, "row": row, "silent_as_read": not phrases, "row_silent": line is None,
                "agrees": (line is None) == (not phrases)}
    found = [p for p in phrases if line and p in line]
    return {"parcel": name, "row": row, "found": found, "not_found": [p for p in phrases if p not in found],
            "agrees": len(found) == len(phrases)}


def store_meta(path: str) -> dict | None:
    """A store's meta and nothing else of it, or None where there is no store (2026-12-13). The builders write the
    meta first, so it is read from the head of the file; a store that does not open with it is read whole. A store
    kept gzipped (.gz) is read through gzip."""
    if not os.path.exists(path):
        return None
    with (gzip.open if path.endswith(".gz") else open)(path, "rt", encoding="utf-8") as fh:
        head = fh.read(1 << 18)
        m = re.match(r'\s*\{\s*"meta"\s*:\s*', head)
        if m:
            try:
                return json.JSONDecoder().raw_decode(head, m.end())[0]
            except ValueError:
                pass
        fh.seek(0)
        return json.load(fh).get("meta")


def held_file(path: str, name: str | None = None) -> dict:
    """A held file as `same_documents` takes one: its name, its sha256 and its size, the file read through once."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return {"name": name or os.path.basename(path), "sha256": h.hexdigest(), "bytes": os.path.getsize(path)}


def same_documents(held: list[dict], recorded: list[dict], read_on: str | None = None) -> tuple[bool, str]:
    """Whether the documents a reader holds are the ones its store records as read, each by its sha256, and by its
    size where both give one, and the words that say so (2026-12-13). A reader run on a document fetched again
    prints them: where the document is not the store's, a row that differs may differ by the document, and the
    reader says that before any row."""
    def size(d: dict) -> int | None:
        return int(d["bytes"]) if d.get("bytes") not in (None, "") else None

    def same(a: dict, b: dict) -> bool:
        return str(a["sha256"]) == str(b["sha256"]) and (size(a) is None or size(b) is None or size(a) == size(b))

    def names(ds: list[dict], others: list[dict]) -> list[str]:
        return sorted(str(d.get("name") or "the document") for d in ds if not any(same(d, o) for o in others))

    when = f" on {read_on}" if read_on else ""
    if not recorded:
        return False, "held to no store: none records a document"
    r = {str(d["sha256"]) for d in recorded}
    new, gone = names(held, recorded), names(recorded, held)
    if not new and not gone:
        return True, (f"the document the store read{when}" if len(r) == 1 else
                      f"the {len(r)} documents the store read{when}")
    if len(held) == 1 and len(recorded) == 1 and str(held[0]["sha256"]) != str(recorded[0]["sha256"]):
        return False, (f"NOT the document the store read{when}: sha256 {str(held[0]['sha256'])[:16]}… held, "
                       f"{str(recorded[0]['sha256'])[:16]}… read. A row that differs may differ by the document")
    parts = ([f"{len(new)} held that the store did not read ({', '.join(new)})"] if new else []) + \
            ([f"{len(gone)} the store read and not held ({', '.join(gone)})"] if gone else [])
    return False, (f"NOT the document{'' if len(r) == 1 else 's'} the store read{when}: " + "; ".join(parts)
                   + ". A row that differs may differ by the document")


def report(results: list[dict], out_path: str) -> int:
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=1, ensure_ascii=False)
    bad = [r for r in results if not r.get("agrees")]
    for r in results:
        mark = "agrees" if r.get("agrees") else "DIFFERS"
        print(f"{r['parcel']}/{r['row']}: {mark}" + ("" if r.get("agrees") else f" — not in the row: {r.get('not_found') or r}"))
    print(f"{len(results) - len(bad)} of {len(results)} rows agree with what was read at source → {out_path}")
    return 0


def fmt(n: float, nd: int = 0) -> str:
    return f"{n:,.{nd}f}"


if __name__ == "__main__":
    sys.exit("a library for the golden-row readers; run one of them")
