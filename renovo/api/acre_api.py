"""Acre's surface and water reading of a tract, for the Mineral Desk, only when it is switched on.

Renovo runs without it. With RENOVO_ACRE_INTEGRATION=on, ACRE_API_URL (the Acre portal's address) and
ACRE_API_KEY (a read key the Acre portal issued, its plan holding the land and advanced-water features) set, main.py
mounts this router at /api/acre and the Mineral Desk shows a "Surface & Water" tab. The key stays on this server:
the browser asks this router, and this router asks Acre's integration API (/api/v1/integration), which answers
without any party's name. Nothing here touches Renovo's database.

A tract is matched to Acre's property by its survey unit (county FIPS, abstract, block, section). Acre answers
with its own method and confidence; a match that is not exact on the survey section is shown as a candidate for a
person to confirm, never as the tract's own.

    GET /api/acre/status                  {"enabled": true, "acre": <Acre's health, or why it cannot be read>}
    GET /api/acre/tract?county_fips=&abstract=&block=&section=
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/acre")
TRUE = {"1", "true", "on", "yes"}
TIMEOUT = 8.0
NEVER = "Nothing here says water is available, a yield, a production right or a permit."


def enabled(env=None) -> bool:
    e = os.environ if env is None else env
    return (str(e.get("RENOVO_ACRE_INTEGRATION", "")).strip().lower() in TRUE and bool(e.get("ACRE_API_URL"))
            and bool(e.get("ACRE_API_KEY")))


def _get(path: str, params: dict | None = None, opener=None) -> dict:
    """GET Acre's integration API with the server's key: one retry on a 5xx or a refused connection."""
    base = os.environ.get("ACRE_API_URL", "").rstrip("/")
    url = f"{base}/api/v1/integration{path}" + ("?" + urllib.parse.urlencode(
        {k: v for k, v in (params or {}).items() if v not in (None, "")}) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {os.environ.get('ACRE_API_KEY', '')}",
                                               "Accept": "application/json"})
    last = None
    for attempt in (0, 1):
        try:
            with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                raise HTTPException(502 if exc.code in (401, 403) else exc.code,
                                    f"Acre answered {exc.code}" + (": the key or its plan does not allow this"
                                                                   if exc.code in (401, 403) else ""))
            last = f"Acre answered {exc.code}"
        except (urllib.error.URLError, OSError, ValueError) as exc:
            last = f"Acre could not be reached ({type(exc).__name__})"
        if attempt == 0:
            time.sleep(0.5)
    raise HTTPException(503, last or "Acre could not be reached")


def _abstract(v) -> str | None:
    m = re.search(r"(\d+)", str(v or ""))
    return m.group(1) if m else None


@router.get("/status")
def status():
    try:
        h = _get("/health")
        return {"enabled": True, "acre": {"status": "available", "sources": h.get("sources")}}
    except HTTPException as exc:
        return {"enabled": True, "acre": {"status": "unavailable", "reason": exc.detail}}


@router.get("/tract")
def tract(county_fips: str, abstract: str | None = None, block: str | None = None, section: str | None = None):
    """Acre's reading of the tract: the property Acre matches it to, how, and that property's surface and water."""
    fips = re.sub(r"\D", "", str(county_fips or ""))
    if len(fips) == 3:
        fips = "48" + fips
    if len(fips) != 5:
        raise HTTPException(422, "county_fips is a Texas county's FIPS code")
    ab = _abstract(abstract)
    if not (ab or section):
        raise HTTPException(422, "give the tract's abstract or section")
    found = _get("/search", {"abstract": ab, "block": block, "section": section, "county_fips": fips})
    hits = found.get("results") or []
    if not hits:
        return {"status": "no_match", "note": "Acre holds no researched property for this tract; its search reaches "
                                              "the researched properties and the large-tract inventory by account"}
    hit = hits[0]
    exact = hit.get("method") == "survey_section" and hit.get("confidence") == "high"
    ws = _get(f"/property/{urllib.parse.quote(hit['uid'], safe=':')}")
    o, t = ws.get("tabs", {}).get("overview", {}), ws.get("tabs", {})
    water = (t.get("water") or {}).get("readiness_water") or {}
    surface = t.get("surface") or {}
    return {"status": "matched" if exact else "candidate",
            "match": {"uid": hit["uid"], "method": hit.get("method"), "confidence": hit.get("confidence"),
                      "note": None if exact else "a candidate for a person to confirm, not the tract's own"},
            "title": ws.get("title"), "acreage": o.get("acreage"),
            "surface": {"overlays": (surface.get("overlays") or {}).get("layers"),
                        "outline": (o.get("location") or {}).get("outline"),
                        "not_read_here": surface.get("not_read_here")},
            "water": {"district": (water.get("stamps") or {}).get("parcel.gcd"),
                      "aquifer": (water.get("stamps") or {}).get("parcel.major_aquifer"),
                      "readiness_water_score": water.get("score"), "facts": water.get("facts"),
                      "confirm": water.get("confirm"), "basis": water.get("basis")},
            "acre_page": f"{os.environ.get('ACRE_API_URL', '').rstrip('/')}/property?uid="
                         + urllib.parse.quote(hit["uid"], safe=":"),
            "never": NEVER}
