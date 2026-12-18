"""The tract's outline, where the portal has already drawn it.

The portal fetches one parcel's polygon from TxGIO's StratMap service when a site page opens
(platform/portal/outline.py) and keeps it under ACRE_OUTLINES (cad_local/outlines, never in git), without the
owner fields. The integration never fetches: it reads that cache for the property's accounts and, where none is
held, says so and keeps to the centroid. Accounts drawn on one polygon share it, and it is kept once.
"""
from __future__ import annotations

import json
import os
import sys

from .. import provenance as P

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SOURCE = "acre.outlines"
WHERE = "StratMap Land Parcels (TxGIO), as the portal cached it"


def _outline_module():
    portal = os.path.join(ROOT, "platform", "portal")
    if portal not in sys.path:
        sys.path.insert(0, portal)
    import outline
    return outline


def for_accounts(county: str, accounts: list[str], root: str | None = None) -> dict:
    """The cached outlines of a property's accounts: each distinct polygon once, with the accounts on it, its drawn
    acres (measured from its rings) and the roll's areas it carries. root: the cache folder (ACRE_OUTLINES, read when
    called, or the portal's default)."""
    try:
        ol = _outline_module()
    except Exception as exc:                                        # noqa: BLE001
        return {"availability": P.Availability("unavailable", SOURCE, f"the outline reader is not loadable: "
                                               f"{type(exc).__name__}").to_dict()}
    base = root or os.environ.get("ACRE_OUTLINES") or ol.OUTLINES
    found = []
    for apn in accounts:
        try:
            o = ol.cached(county, apn, base)
        except (OSError, ValueError):
            o = None
        if o and o.get("rings"):
            found.append((apn, o))
    if not found:
        return {"outlines": [], "missing_accounts": list(accounts),
                "availability": P.Availability("unavailable", SOURCE, "no outline is cached for the accounts; the "
                                               "portal fetches one from TxGIO when an account's site page opens"
                                               ).to_dict()}

    def key(o: dict) -> str:
        return str(o.get("prop_id") or "") or json.dumps(o["rings"])[:400]

    polys, seen = [], set()
    for _, o in found:
        k = key(o)
        if k in seen:
            continue
        seen.add(k)
        polys.append({"accounts": [a for a, x in found if key(x) == k], "prop_id": o.get("prop_id") or None,
                      "rings": o["rings"], "drawn_acres": o.get("drawn_acres"), "gis_acres": o.get("gis_acres"),
                      "legal_acres": o.get("legal_acres"), "tax_year": o.get("tax_year") or None,
                      "fetched": o.get("fetched") or None, "synthetic": bool(o.get("synthetic")),
                      "basis": "measured", "source": WHERE})
    missing = [a for a in accounts if a not in {x for x, _ in found}]
    dates = sorted(p["fetched"] for p in polys if p["fetched"])
    av = P.Availability("incomplete" if missing else "available", SOURCE,
                        ("no outline cached for: " + ", ".join(missing)) if missing else "",
                        as_of=dates[-1] if dates else None)
    return {"outlines": polys, "missing_accounts": missing, "availability": av.to_dict()}
