"""The Railroad Commission's drilling permits near a tract — read at render time and said on the `drilling_permits` site
line, the forward look in the oilfield lens's demand part.

    permits  data/water/drilling_permits.json.gz (build_drilling_permits.py): every permit of the ten years to the file's
             own date issued or with a well spudded, from RRC's Drilling Permit Master — its API number, the
             original filing's issue date and type, the latest spud date, the latest filing's expiry and its horizontal
             and directional flags — at its surface location

The line counts, within 5 and 10 mi of the centroid, the permits to drill or re-enter a well issued in the 12 and 36
months to the file's date (how many horizontal) and the wells spudded in them under such permits, each by its own date,
and the permits to recomplete beside them. It names the permits of the last 24 months that carry no spud date and have not expired, the nearest permit
of the last 12 months (else 36), and the busiest year of the ten within 10 mi. The months are counted back from the file's
date, never from the day the line is read, so a store not refreshed says what its file held. Where the store is not
built, or no permit of the ten years lies within 10 mi, it says nothing.

`of(apis)` gives the permits the store holds for given well bores, by API number: what a dossier says of an entity's
own wells, the permits the store found no position for among them. The store keeps the ten years to its file's date,
so a well bore with no permit here may have an older one.

WHAT IT IS NOT. A permit is the Commission's leave to drill: not a well drilled, not a frac job, not water used or
bought. A spud date is when the operator reported drilling began, and a permit with none may yet be drilled, or may
expire undrilled. No operator, lease or well name is read.
"""
from __future__ import annotations

import calendar
import functools
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "drilling_permits.json.gz")
MILE_M = 1609.344
RADII_MI = (5.0, 10.0)
NEW_HOLE = (1, 7)                  # "01" drill and "07" re-enter, the types since 1995 that open a hole
RECOMPLETE = (14,)
HORIZONTAL, DIRECTIONAL = 1, 2


def months_before(asof: str, months: int) -> int:
    """The date `months` before asof (YYYY-MM-DD) as YYYYMMDD, the day held where the month has it."""
    y, m, d = int(asof[:4]), int(asof[5:7]), int(asof[8:10])
    k = y * 12 + (m - 1) - months
    y2, m2 = divmod(k, 12)
    m2 += 1
    return y2 * 10000 + m2 * 100 + min(d, calendar.monthrange(y2, m2)[1])


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, {column: numpy array}); ({}, {}) without the store."""
    if not os.path.exists(PATH):
        return {}, {}
    import numpy as np
    d = packedrows.load(PATH, "api", "permit", "lat", "lon", "placed", "issued", "spud", "expired", "hd", "td",
                        numbers=True)
    meta = d.get("meta") or {}
    s = float(meta.get("position_scale") or 1e8)
    cols = {"api": packedrows.whole(d.get("api", []), np.int64),
            "lat_deg": np.asarray(d.get("lat", []), dtype=np.float64) / s,
            "lon_deg": np.asarray(d.get("lon", []), dtype=np.float64) / s,
            "issued": packedrows.whole(d.get("issued", []), np.int32),
            "spud": packedrows.whole(d.get("spud", []), np.int32),
            "expired": packedrows.whole(d.get("expired", []), np.int32),
            "type": np.asarray([int(t) if str(t).isdigit() else -1 for t in d.get("type") or []], dtype=np.int16),
            "hd": packedrows.whole(d.get("hd", []), np.int8),
            "permit": packedrows.whole(d.get("permit", []), np.int64),
            "td": packedrows.whole(d.get("td", []), np.int32)}
    return meta, cols


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def within(lat, lon, radius_m: float):
    """(indices, metres) of the permits inside the radius, nearest first; None without the store or a point."""
    m, c = _load()
    if not m:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    import numpy as np
    dlat = radius_m / pointgrid.M_PER_DEG_LAT_MIN          # a box that always reaches the ring (round 7, step 62)
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    box = np.nonzero((np.abs(c["lat_deg"] - la) <= dlat) & (np.abs(c["lon_deg"] - lo) <= dlon))[0]
    if not len(box):
        return box, np.asarray([], dtype=float)
    dist = pointgrid.distances_m(la, lo, c["lat_deg"][box], c["lon_deg"][box])   # along the GRS80 ellipsoid
    keep = dist < radius_m
    idx, dist = box[keep], dist[keep]
    order = np.argsort(dist, kind="stable")
    return idx[order], dist[order]


def of(apis) -> dict[str, list[dict]]:
    """{API number (eight digits): its permits in the store, the earliest issued first} for the well bores given that
    have one; {} without the store. A permit is {"permit": RRC's permit number, "issued", "type": the type of
    application's code as RRC files it, "type_means": that code in the words the store's meta gives from RRC's manual
    (None for a code it does not list), "spud": the latest spud date any filing carries or None, "expires": the latest
    filing's expiry or None, "horizontal", "directional", "sidetrack": the latest filing's flags, "total_depth_ft": the
    latest filing's total depth or None, "placed": whether the store found it a position}. The permits the store found
    no position for, kept in its meta's `unplaced` (drilling-permits-2), are listed with the rest: a bore's permits are
    its own whether RRC's GIS viewer maps them or not. Dates are YYYY-MM-DD."""
    m, c = _load()
    if not m:
        return {}
    import numpy as np
    want = sorted({int(str(a)[-8:]) for a in apis if str(a)[-8:].isdigit()})
    if not want:
        return {}
    bits = m.get("hd_bits") or {}
    words = m.get("types") or {}

    def one(permit: int, issued: int, code: str, spud: int, expired: int, hd: int, td: int, placed: bool) -> dict:
        return {"permit": permit, "issued": _d(issued) if issued else None, "type": code, "type_means": words.get(code),
                "spud": _d(spud) if spud else None, "expires": _d(expired) if expired else None,
                "horizontal": bool(hd & int(bits.get("horizontal", HORIZONTAL))),
                "directional": bool(hd & int(bits.get("directional", DIRECTIONAL))),
                "sidetrack": bool(hd & int(bits.get("sidetrack", 4))),
                "total_depth_ft": td if td > 0 else None, "placed": placed}

    out: dict[str, list[dict]] = {}
    for i in np.nonzero(np.isin(c["api"], np.asarray(want, dtype=np.int64)))[0]:
        out.setdefault(f"{int(c['api'][i]):08d}", []).append(one(
            int(c["permit"][i]), int(c["issued"][i]), f"{int(c['type'][i]):02d}" if int(c["type"][i]) >= 0 else "",
            int(c["spud"][i]), int(c["expired"][i]), int(c["hd"][i]), int(c["td"][i]), True))
    u = m.get("unplaced") or {}
    asked = set(want) - {0}
    for j, a in enumerate(u.get("api") or []):
        if int(a) in asked:
            t = str(u["type"][j])
            out.setdefault(f"{int(a):08d}", []).append(one(
                int(u["permit"][j]), int(u["issued"][j]), f"{int(t):02d}" if t.isdigit() else "", int(u["spud"][j]),
                int(u["expired"][j]), int(u["hd"][j]), int(u["td"][j]), False))
    for v in out.values():
        v.sort(key=lambda p: (p["issued"] or "", p["permit"]))
    return out


def summary(lat, lon) -> dict | None:
    """{as_of, rings: {5.0: {...}, 10.0: {...}}, open, nearest, busiest} for the permits within 10 mi; None without the store
    or a point, or with no permit of the ten years within 10 mi."""
    m, c = _load()
    hit = within(lat, lon, max(RADII_MI) * MILE_M)
    if hit is None:
        return None
    idx, dist = hit
    if not len(idx):
        return None
    import numpy as np
    asof = str(m.get("as_of") or m.get("retrieved") or "")
    if len(asof) < 10:
        return None
    end = int(asof.replace("-", ""))
    t12, t24, t36 = months_before(asof, 12), months_before(asof, 24), months_before(asof, 36)
    iss, spud, typ, hd, exp = c["issued"][idx], c["spud"][idx], c["type"][idx], c["hd"][idx], c["expired"][idx]
    new = np.isin(typ, NEW_HOLE)
    rec = np.isin(typ, RECOMPLETE)
    out: dict = {"as_of": asof, "rings": {}}
    for r in RADII_MI:
        inr = dist < r * MILE_M
        ring = {}
        for k, t0 in (("12", t12), ("36", t36)):
            w = inr & (iss > t0) & (iss <= end)
            ring[k] = {"permits": int((w & new).sum()), "horizontal": int((w & new & ((hd & HORIZONTAL) > 0)).sum()),
                       "spuds": int((inr & new & (spud > t0) & (spud <= end)).sum()), "recompletions": int((w & rec).sum())}
        out["rings"][r] = ring
    opened = new & (iss > t24) & (iss <= end) & (spud == 0) & (exp > end)
    out["open"] = int(opened.sum())
    since = str((m.get("window") or {}).get("from") or "")
    t120 = int(since.replace("-", "")) - 1 if len(since) >= 10 else 0   # issued in the window, not there by a spud alone
    for k, t0 in (("12", t12), ("36", t36), ("120", t120)):
        w = np.nonzero(new & (iss > t0) & (iss <= end))[0]
        if len(w):
            j = int(w[0])                                       # nearest first: idx is sorted by distance
            out["nearest"] = {"within": k, "api": int(c["api"][idx[j]]), "mi": float(dist[j]) / MILE_M,
                              "issued": int(iss[j]), "spud": int(spud[j]), "horizontal": bool(hd[j] & HORIZONTAL),
                              "reenter": int(typ[j]) == 7}
            break
    y0 = int(since[:4]) + (0 if since[5:] == "01-01" else 1) if len(since) >= 10 else 0
    y1 = int(asof[:4]) - (0 if asof[5:] == "12-31" else 1)        # the window's full calendar years only
    years = (iss[new] // 10000).astype(int)
    years = years[(years >= y0) & (years <= y1)]
    if y1 > y0 and len(years):
        ys, ns = np.unique(years, return_counts=True)
        b = int(np.argmax(ns))
        out["busiest"] = {"year": int(ys[b]), "n": int(ns[b]), "from": y0, "to": y1}
    return out


def _d(v: int) -> str:
    s = f"{int(v):08d}"
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def _api(a: int) -> str:
    s = f"{a:08d}"
    return f"42-{s[:3]}-{s[3:]}"


def _n(k: int, one: str, many: str) -> str:
    return f"{k:,} {one if k == 1 else many}"


def _ring(r: float, g: dict) -> str:
    """One ring's counts, the 12 months beside the 36."""
    a, b = g["12"], g["36"]
    if not (b["permits"] or b["spuds"] or b["recompletions"]):
        return f"within {r:g} mi, no permit issued and no well spudded in the 36 months"
    if b["permits"]:
        h = (f"{a['horizontal']:,} and {b['horizontal']:,} horizontal" if a["permits"] else f"{b['horizontal']:,} horizontal")
        issued = (f"{_n(a['permits'], 'permit', 'permits')} issued in the 12 months and {b['permits']:,} in the 36 ({h})"
                  if a["permits"] else f"no permit issued in the 12 months and {b['permits']:,} in the 36 ({h})")
    else:
        issued = "no permit issued in the 36 months"
    if b["spuds"]:
        spuds = (f"{a['spuds']:,} and {_n(b['spuds'], 'well', 'wells')} spudded" if a["spuds"]
                 else f"no well spudded in the 12 months and {b['spuds']:,} in the 36")
    else:
        spuds = "no well spudded"
    rec = f", and {_n(b['recompletions'], 'permit', 'permits')} to recomplete a well in the 36 months" if b["recompletions"] else ""
    return f"within {r:g} mi, {issued}, {spuds}{rec}"


def clause(lat, lon) -> str | None:
    s = summary(lat, lon)
    if not s:
        return None
    rings = "; ".join(_ring(r, s["rings"][r]) for r in RADII_MI)
    nb = s.get("nearest")
    near = ""
    if nb:
        span = {"12": "of the last 12 months", "36": "of the last 36 months", "120": "of the ten years"}[nb["within"]]
        done = f"a spud date {_d(nb['spud'])}" if nb["spud"] else "no spud date yet"
        kind = ", horizontal" if nb["horizontal"] else ", to re-enter a well" if nb.get("reenter") else ""
        near = f"; the nearest {span}, API {_api(nb['api'])} at {nb['mi']:.1f} mi, issued {_d(nb['issued'])}{kind}, {done}"
    op = (f"; {s['open']:,} permit{'s' if s['open'] != 1 else ''} of the last 24 months within 10 mi carr"
          f"{'y' if s['open'] != 1 else 'ies'} no spud date and {'have' if s['open'] != 1 else 'has'} not expired"
          if s["open"] else "")
    b = s.get("busiest")
    busy = (f"; the busiest year of {b['from']}–{b['to']} within 10 mi was {b['year']}, with {_n(b['n'], 'permit', 'permits')}"
            if b else "")
    m0 = meta()
    return (f"drilling permits on file: the Railroad Commission's permits to drill or re-enter a well (its Drilling Permit "
            f"Master of {s['as_of']}, read {m0.get('retrieved') or 'undated'}), counted back from the file's date — {rings}"
            f"{near}{op}{busy} — a permit is leave to drill: not a well drilled, not a frac job and not water used, and a "
            "permit with no spud date may expire undrilled")
