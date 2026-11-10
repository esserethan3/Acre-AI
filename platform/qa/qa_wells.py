"""The Railroad Commission's bottom spots and their plugging and casing records near a point, read from the Texas Open
Data Portal apart from the builder: what the oil and gas wellbores and SWD-screen readers share (round 6, step 54).

    uumf-5r4y  bottom locations (api, NAD83 latitude and longitude): one spot per API number, the first in API order,
               as the Commission's table lists them; a spot mapped with only its 3-digit county code is kept, unjoined
    wfzn-9fje  W-3 plugging records, current only: the latest W-3 date and the largest total depth, per API
    u9m4-xnh6  G-1/W-2 casing strings, current only: how many, how many with a top of cement, the largest total depth

No operator, lease or well name is read.
"""
from __future__ import annotations

import re

import qa_common as qa


def _key(api: str | None) -> str | None:
    s = re.sub(r"\D", "", api or "")
    if len(s) >= 8:
        return s[-8:]
    return f"-{s}" if len(s) == 3 and int(s) > 0 else None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def spots(lat: float, lon: float, miles: float) -> list[tuple[float, str]]:
    """[(metres, key)] for the spots within `miles`, nearest first; an API's spot is its first in API order statewide."""
    s, w, n, e = qa.box(lat, lon, miles)
    rows = qa.soda("uumf-5r4y", {"$select": "api,gis_lat83,gis_long83",
                                 "$where": f"gis_lat83 between {s:.6f} and {n:.6f} and gis_long83 between {w:.6f} and {e:.6f}", "$order": "api,:id"})
    keys = sorted({k for k in (_key(r.get("api")) for r in rows) if k and not k.startswith("-")})
    first: dict[str, tuple[float | None, float | None]] = {}
    for i in range(0, len(keys), 100):                       # every spot those APIs have, statewide: the first is the one kept
        inlist = ",".join(f"'{k}'" for k in keys[i:i + 100])
        for r in qa.soda("uumf-5r4y", {"$select": "api,gis_lat83,gis_long83", "$where": f"api in ({inlist})", "$order": "api,:id"}):
            k = _key(r.get("api"))
            la, lo = _num(r.get("gis_lat83")), _num(r.get("gis_long83"))
            if k and k not in first and la is not None and lo is not None:
                first[k] = (la, lo)
    out = []
    for r in rows:
        k = _key(r.get("api"))
        la, lo = _num(r.get("gis_lat83")), _num(r.get("gis_long83"))
        if not k or la is None or lo is None:
            continue
        if not k.startswith("-"):
            if k not in first or first[k] != (la, lo):
                continue
            first[k] = (None, None)                           # counted once
        d = qa.hav(lat, lon, la, lo)
        if d <= miles * qa.MILE:
            out.append((d, k))
    return sorted(out)


def records(keys: list[str]) -> dict[str, dict]:
    """{key: {"w3": year or 0, "casing": strings, "toc": strings with a top of cement, "td": feet or 0}}."""
    keys = sorted({k for k in keys if not k.startswith("-")})
    w3, cs = {}, {}
    for i in range(0, len(keys), 100):
        inlist = ",".join(f"'{k}'" for k in keys[i:i + 100])
        where = f"on_top_record = true AND api_no in ({inlist})"
        for r in qa.soda("wfzn-9fje", {"$select": "api_no,max(w3_date) as w3,max(total_depth_w3) as td", "$where": where, "$group": "api_no"}):
            m = re.match(r"(\d{4})", str(r.get("w3") or ""))
            w3[_key(r["api_no"])] = (int(m.group(1)) if m else 0, _num(r.get("td")))
        for r in qa.soda("u9m4-xnh6", {"$select": "api_no,count(*) as n,count(toc) as toc,max(total_depth_g1w2) as td", "$where": where, "$group": "api_no"}):
            cs[_key(r["api_no"])] = (int(r.get("n") or 0), int(r.get("toc") or 0), _num(r.get("td")))
    out = {}
    for k in keys:
        y, td_w = w3.get(k, (0, None))
        n, toc, td_c = cs.get(k, (0, 0, None))
        td = max([x for x in (td_w, td_c) if x], default=0)
        out[k] = {"w3": y, "casing": n, "toc": toc, "td": int(td) if td and td < 60000 else 0}
    return out


def tally(found: list[tuple[float, str]], recs: dict) -> dict:
    w = sum(1 for _, k in found if recs.get(k, {}).get("w3"))
    c = sum(1 for _, k in found if recs.get(k, {}).get("casing"))
    t = sum(1 for _, k in found if recs.get(k, {}).get("toc"))
    neither = sum(1 for _, k in found if not recs.get(k, {}).get("w3") and not recs.get(k, {}).get("casing"))
    return {"n": len(found), "w3": w, "casing": c, "toc": t, "neither": neither, "no_api": sum(1 for _, k in found if k.startswith("-"))}


def num(n: int) -> str:
    return "none" if n == 0 else f"{n:,}"
