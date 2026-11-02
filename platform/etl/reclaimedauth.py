"""Documented Chapter 210 reclaimed-water AUTHORISATIONS near a parcel, read at
render time from data/water/reclaimed_auth.json (import_reclaimed_auth.py).

THE STORE DOES NOT EXIST YET, AND THIS MODULE IS WRITTEN SO THAT IT CAN. TCEQ
publishes how to apply for a reuse authorisation under 30 TAC Chapter 210; it
does not publish who has been approved. platform/docs/reclaimed-water-request.md
is the records request that would obtain that list, prepared and NOT sent. When
a response arrives, import_reclaimed_auth.py reads it into the store this module
reads, and the outfalls line starts saying what is documented. Until then every
function here answers with nothing, and the line says -- as it already does --
that no register of authorisations is held.

FIVE THINGS KEPT APART, because the question a buyer asks is "is there reclaimed
water for this property" and every one of these is a different answer:

  discharge volume     what a plant reports leaving its outfall (dmrflow.py)
  existing reuse       what a county already reports as reuse (wateruse.py)
  AUTHORISATION        permission from TCEQ for a named provider to supply
                       reclaimed water of a stated type -- THIS STORE
  contracted supply    a contract between a provider and a customer; commercial,
                       not requested, not held
  uncommitted supply   what a provider would confirm is available; a provider
                       response, never inferred from any of the above

An authorisation is permission, not a quantity: none of the Chapter 210 forms
states a volume. And a provider authorised to supply reclaimed water has not
thereby agreed to supply it to anyone. So this clause names the authorisation
and says what it is not, every time.

JOINED ON AN IDENTIFIER, NEVER A NAME. An authorisation reaches a location
through the provider's TPDES/NPDES permit -- which the outfalls store already
maps to a point -- or through the provider's PWS id, which the service-area
layer already maps to a polygon. A row that names a provider and carries neither
identifier is kept in the store, counted, and matched to nothing, because two
utilities can share a trading name and a wrong provider is a wrong answer.

Nothing is stamped from here.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "reclaimed_auth.json")

RADIUS_M = 8046.72                                                   # 5 mi: a reclaimed main is a real project past that
MAX_NAMED = 2

IS_NOT = ("an authorisation is TCEQ's permission for that provider to supply reclaimed water of the stated type, "
          "not a volume, not a contract and not a statement that any of it is available to this parcel")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, list]:
    if not os.path.exists(PATH):
        return {}, []
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return d.get("meta") or {}, d.get("authorisations") or []


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def held() -> bool:
    """Whether a register is held at all. The outfalls line reads this to say
    'no register is held' rather than going quiet about a store that is absent
    by design until a records request is answered."""
    return bool(_load()[1])


def _m(a_lat, a_lon, b_lat, b_lon) -> float:
    return pointgrid.distance_m(a_lat, a_lon, b_lat, b_lon)        # along the GRS80 ellipsoid (round 7, step 62)


def near(lat, lon, radius_m: float = RADIUS_M, pwsids=None) -> list:
    """Authorisations that reach this point: by a located outfall within the
    radius, or by the provider's PWS id when the point lies in that system's
    service area (the caller passes what pwsarea found there). Each comes back
    with 'via' saying which identifier made the match and 'm' for a located one."""
    try:
        lat = float(lat)
        lon = float(lon)
    except (TypeError, ValueError):
        return []
    _, rows = _load()
    if not rows:
        return []
    ids = {str(p).strip() for p in (pwsids or []) if p}
    out = []
    for r in rows:
        hit = None
        if r.get("lat") is not None and r.get("lon") is not None:
            d = _m(lat, lon, float(r["lat"]), float(r["lon"]))
            if d <= radius_m:
                hit = {"via": "npdes", "m": round(d, 1)}
        if hit is None and r.get("pwsid") and str(r["pwsid"]).strip() in ids:
            hit = {"via": "pwsid", "m": None}
        if hit is not None:
            out.append({**r, **hit})
    out.sort(key=lambda x: (x["m"] is None, x["m"] if x["m"] is not None else 0, x.get("provider") or ""))
    return out


def _dist(m) -> str:
    if m is None:
        return "serving the area"
    mi = m / 1609.344
    return f"{mi:.1f} mi away" if mi >= 0.1 else f"{m:,.0f} m away"


def clause(lat, lon, pwsids=None) -> str:
    """Appended to the outfalls line. Empty where no register is held (the line
    already says so) and where a held register reaches nothing here."""
    hits = near(lat, lon, pwsids=pwsids)
    if not hits:
        return ""
    m = meta()
    bits = []
    for h in hits[:MAX_NAMED]:
        who = h.get("provider") or "a provider not named in the response"
        ident = (f"TPDES {h['permit']}" if h.get("permit") else (f"NPDES {h['npdes']}" if h.get("npdes") else
                 (f"PWS {h['pwsid']}" if h.get("pwsid") else "no identifier")))
        kind = ", ".join(x for x in (h.get("type"), h.get("level")) if x) or "type not stated"
        uses = f", approved for {h['uses']}" if h.get("uses") else ""
        when = f", {h['date']}" if h.get("date") else ""
        status = f" ({h['status']})" if h.get("status") else ""
        bits.append(f"{who} ({ident}) {_dist(h.get('m'))}: {kind}{uses}{when}{status}")
    more = f" and {len(hits) - MAX_NAMED} more" if len(hits) > MAX_NAMED else ""
    src = m.get("received") or m.get("retrieved") or "undated"
    return (f"; documented Chapter 210 reuse authorisation{'s' if len(hits) != 1 else ''} within "
            f"{RADIUS_M / 1609.344:.0f} mi or serving the area (TCEQ response received {src}): "
            + "; ".join(bits) + more + " — " + IS_NOT)
