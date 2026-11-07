"""The two census vintages a FEMA file mixes, and the Census Bureau's 2020-to-2010 tract relationship file for Texas.

FEMA places a claim, a registration or a structure in the census block group of its address on the geography of the
day it was geocoded, 2010 or 2020, and several of its files carry both. A parcel's tract is a 2020 tract. A tract code
that exists in both vintages is, as the Census Bureau keeps codes, the same tract or one barely moved; a 2010 code that
no longer exists was split or merged away in 2020. So a builder keeps, for each 2020 tract, the 2010-only tracts holding
its land and the share each holds, and a reader gives what FEMA filed under them apart from the tract's own count, as
the old tracts' whole counts.

Read under netrule.py: a 403 or 407 stops the build, never retried.
"""
from __future__ import annotations

import csv
import io
import json
import os
import urllib.request

from netrule import retry

RELATION = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/tract/tab20_tract20_tract10_st48.txt"
COLUMNS = {"GEOID_TRACT_20", "GEOID_TRACT_10", "AREALAND_TRACT_20", "AREALAND_PART"}
MIN_SHARE = 0.05             # a 2010 tract holding less of a 2020 tract's land than this is not kept for it


def _get(url: str, ua: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=300) as resp:
        body = resp.read()
        length = resp.headers.get("Content-Length")
    if length is not None and len(body) != int(length):
        raise OSError(f"{len(body):,} of {int(length):,} bytes")
    return body


def relation(raw: str | None, ua: str = "Mozilla/5.0 (ACRE AI; census tracts)") -> list[tuple[str, str, float]]:
    """[(2020 tract, 2010 tract, the share of the 2020 tract's land the 2010 tract holds)] for Texas, from raw's cached
    copy when a cache directory is given and holds it."""
    p = os.path.join(raw, "tract20_tract10_st48.json") if raw else None
    if p and os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, encoding="utf-8") as fh:
            text = json.load(fh).get("text") or ""
    else:
        text = retry(lambda: _get(RELATION, ua), RELATION).decode("utf-8-sig")
        if p:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p + ".part", "w", encoding="utf-8") as fh:
                json.dump({"text": text}, fh)
            os.replace(p + ".part", p)
    rows = list(csv.DictReader(io.StringIO(text), delimiter="|"))
    if not rows or COLUMNS - set(rows[0]):
        raise RuntimeError("the Census relationship file lacks its tract and land-area columns; nothing is written")
    out = []
    for r in rows:
        t20, t10 = r["GEOID_TRACT_20"], r["GEOID_TRACT_10"]
        land20, part = int(r["AREALAND_TRACT_20"] or 0), int(r["AREALAND_PART"] or 0)
        if t20.startswith("48") and t10.startswith("48") and land20 > 0 and part > 0:
            out.append((t20, t10, round(part / land20, 4)))
    return out


def only10_crosswalk(rel: list[tuple[str, str, float]], held, min_share: float = MIN_SHARE) -> tuple[dict, dict]:
    """({2020 tract: [[2010-only tract, share], ...]} for the 2010-only tracts in `held` holding at least min_share of
    the 2020 tract's land, largest first; {"only_2010": codes, "only_2020": codes, "both": codes}, each a set)."""
    codes20, codes10 = {a for a, _b, _s in rel}, {b for _a, b, _s in rel}
    only10 = codes10 - codes20
    cw: dict = {}
    for t20, t10, s in rel:
        if t10 in only10 and t10 in held and s >= min_share:
            cw.setdefault(t20, []).append([t10, s])
    for v in cw.values():
        v.sort(key=lambda x: -x[1])
    return dict(sorted(cw.items())), {"only_2010": only10, "only_2020": codes20 - codes10, "both": codes20 & codes10}
