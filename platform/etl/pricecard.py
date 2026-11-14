#!/usr/bin/env python3
"""
pricecard — is this parcel undervalued, and how sure can we be?

The engines say whether a tract is developable. This card says what it
would cost, what comparable land implies it is worth, the spread between
the two, and an ACQUISITION SCORE — with the evidence tier written on every
figure, because Texas is a non-disclosure state and most of the time the
only prices on record are the appraisal roll's.

    price_card(target, market=None, dev_score=None) -> dict

Inputs
    target   a value-screen target or an industrial record: acres, land value
             (assessed), the local band median $/acre (assessed comps from the
             roll), the area value percentile, the comp count
    market   optional market facts for the parcel, from a licensed feed or a
             hand entry (platform/etl/market_facts.py reads
             cad_local/<County>.market.json): asking price, last sale, closed
             comparable sales — each with its source and licence. Nothing here
             is invented: absent facts stay absent.
    dev_score  the development score the engine gave (0-100), if any

Evidence tiers, best available wins:
    CLOSED_SALES   comparable implied value from closed comps' $/acre (median)
    ASKING         estimated acquisition from a current asking price
    ASSESSED       the roll only: acquisition = assessed land value × an
                   assessed-to-market factor (ASSUMED, stated), comparable
                   implied value = the local band median $/acre × acres — an
                   assessed comparison, not a sale
The spread is comparable implied value minus estimated acquisition. The
ACQUISITION SCORE weights the development score by the spread ratio and
caps it by the tier: assessed-only evidence cannot score above 70, asking
without closed comps above 85. A high score on assessed evidence is a
reason to pull real comps, not a bid.
"""
from __future__ import annotations
import json, os

ASSESSED_TO_MARKET = 1.25        # ASSUMED: rolls lag and smooth; Comptroller ratio studies put rural land in the 0.7-0.9 range of market
TIER_CAP = {"CLOSED_SALES": 100.0, "ASKING": 85.0, "ASSESSED": 70.0}
LAND_VALUES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "facilities", "land_values.json")
_LV: dict | None = None


def _num(v):
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _money(v: float) -> str:
    return f"${v / 1e6:,.2f}M" if abs(v) >= 1e6 else f"${v:,.0f}"


def usda_floor() -> dict | None:
    """Texas pasture and cropland $/acre from USDA's latest summary, or None."""
    global _LV
    if _LV is None:
        try:
            with open(LAND_VALUES, encoding="utf-8") as fh:
                _LV = json.load(fh)
        except (OSError, ValueError):
            _LV = {}
    tx = (_LV or {}).get("texas") or {}
    out = {}
    for k in ("Pasture", "Cropland", "Farm Real Estate"):
        d = tx.get(k) or {}
        if d:
            y = max(d)
            out[k] = (y, d[y])
    return out or None


def comps_median(comps: list) -> tuple[float | None, int]:
    vals = sorted(v for v in (_num(c.get("price_per_acre")) for c in comps or []) if v and v > 0)
    return (vals[len(vals) // 2], len(vals)) if vals else (None, 0)


def price_card(target: dict, market: dict | None = None, dev_score: float | None = None) -> dict:
    acres = _num(target.get("acres")) or _num(target.get("parcel.gross_acres"))
    assessed = _num(target.get("land_value")) or _num(target.get("parcel.land_value")) or _num(target.get("_mkt_value"))
    band_vpa = _num(target.get("local_band_median_vpa"))
    ratio = _num(target.get("value_ratio"))
    pct = _num(target.get("area_value_pct"))
    ncomp = int(_num(target.get("local_comps")) or 0)
    market = market or {}
    comps = market.get("comps") or []
    asking = _num(market.get("asking"))
    last_sale = _num(market.get("last_sale"))
    if not acres or acres <= 0:
        return {"tier": None, "why_none": "no acreage on record"}
    # --- estimated acquisition
    if asking:
        acq, acq_basis, acq_src = asking, "current asking price", market.get("asking_source") or "listing"
    elif assessed:
        acq = assessed * ASSESSED_TO_MARKET
        acq_basis = f"ASSUMED: assessed land value {_money(assessed)} × {ASSESSED_TO_MARKET:.2f} — rolls lag the market; not asking"
        acq_src = "appraisal roll"
    else:
        acq = acq_basis = acq_src = None
    # --- comparable implied value
    cmed, ncl = comps_median(comps)
    if cmed:
        tier, implied = "CLOSED_SALES", cmed * acres
        imp_basis = f"median of {ncl} closed comparable sale{'s' if ncl != 1 else ''} at {_money(cmed)}/ac"
    elif band_vpa:
        tier = "ASKING" if asking else "ASSESSED"
        implied = band_vpa * ASSESSED_TO_MARKET * acres
        imp_basis = (f"local band median assessed {_money(band_vpa)}/ac × {ASSESSED_TO_MARKET:.2f} over {ncomp} roll neighbours"
                     f" — an assessed comparison, not a sale")
    else:
        tier = "ASKING" if asking else ("ASSESSED" if assessed else None)
        implied, imp_basis = None, None
    spread = (implied - acq) if (implied is not None and acq is not None) else None
    spread_pct = (spread / acq * 100.0) if (spread is not None and acq) else None
    # --- the score: development merit weighted by the spread, capped by the evidence
    score = None
    if dev_score is not None and spread_pct is not None and tier:
        # 0% spread -> 0.6 of the development score; +50% -> 1.0; -25% -> 0.3; clamped
        f = min(1.0, max(0.3, 0.6 + spread_pct / 125.0))
        score = round(min(TIER_CAP[tier], dev_score * f), 1)
    label = (None if score is None else
             "potentially undervalued development land" if (spread_pct or 0) >= 25 and score >= 70 else
             "fairly priced against its comparison" if -10 <= (spread_pct or 0) < 25 else
             "priced above its comparison" if (spread_pct or 0) < -10 else "worth pulling comps on")
    floor = usda_floor()
    floor_line = None
    if floor and acres:
        yr, pasture = floor.get("Pasture", (None, None))
        if pasture:
            floor_line = f"USDA {yr} Texas pasture average {_money(pasture)}/ac — the floor raw dirt trades at, not a development comp"
    provenance = {
        "CLOSED_SALES": "closed comparable sales from a licensed feed; the strongest evidence this card can carry",
        "ASKING": "an asking price and roll comparisons; closed comps would settle the spread",
        "ASSESSED": "the appraisal roll only — Texas is a non-disclosure state, no sale price is public; a licensed "
                    "comps feed is what turns this into a bid figure",
    }.get(tier or "")
    return {"tier": tier, "acres": acres,
            "estimated_acquisition": ({"value": round(acq), "basis": acq_basis, "source": acq_src} if acq else None),
            "comparable_implied_value": ({"value": round(implied), "basis": imp_basis} if implied else None),
            "spread": (round(spread) if spread is not None else None),
            "spread_pct": (round(spread_pct, 1) if spread_pct is not None else None),
            "last_sale": ({"value": round(last_sale), "date": market.get("last_sale_date"), "source": market.get("last_sale_source")} if last_sale else None),
            "value_ratio": ratio, "area_value_pct": pct, "roll_neighbours": ncomp,
            "acquisition_score": score, "label": label, "cap": (TIER_CAP.get(tier) if tier else None),
            "usda_floor": floor_line, "provenance": provenance}


def price_line(card: dict) -> str | None:
    """The popup row: the figures, the spread, the score and the tier in one sentence."""
    if not card or not card.get("tier"):
        return None
    bits = []
    a, i = card.get("estimated_acquisition"), card.get("comparable_implied_value")
    if a:
        bits.append(f"acquisition {_money(a['value'])} ({a['source']})")
    if i:
        bits.append(f"comparable implied {_money(i['value'])}")
    if card.get("spread") is not None:
        bits.append(f"spread {'+' if card['spread'] >= 0 else '−'}{_money(abs(card['spread']))} ({card['spread_pct']:+.0f}%)")
    if card.get("acquisition_score") is not None:
        bits.append(f"ACQUISITION SCORE {card['acquisition_score']:.0f}/100 — {card['label']}")
    tier = {"CLOSED_SALES": "closed comps", "ASKING": "asking price + roll comparison", "ASSESSED": "roll only"}[card["tier"]]
    return " · ".join(bits) + f" — evidence: {tier}; {card['provenance']}"


def market_path(county: str, root: str | None = None) -> str:
    root = root or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
    return os.path.join(root, "cad_local", f"{county}.market.json")


def load_market(county: str, root: str | None = None) -> dict:
    """{apn: market facts} from cad_local/<County>.market.json, or {}: a licensed
    feed or a hand entry lands here, never a guess. Each entry may carry
    asking, asking_source, last_sale, last_sale_date, last_sale_source and
    comps: [{price_per_acre, date, acres, distance_mi, source, licence}]."""
    p = market_path(county, root)
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        return d.get("parcels") or d
    except (OSError, ValueError):
        return {}
