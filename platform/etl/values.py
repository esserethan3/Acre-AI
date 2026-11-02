#!/usr/bin/env python3
"""
values — the value ledger: what a parcel is worth according to each kind of
evidence, side by side and never blended.

Texas is a non-disclosure state. The figures a buyer sees come from four
places that mean four different things, and the platform keeps them apart:

    assessed      the appraisal roll — the district's value for taxation, and
                  the appraiser's market value behind an open-space appraisal;
                  a floor and an opinion, not a price
    asking        a listing — what a seller asks, not what a buyer pays; from
                  a licensed feed or a hand entry, with its source and licence
    transaction   a closed sale — of this parcel (verified when it rests on a
                  recorded instrument or a licensed feed, reported otherwise)
                  and comparable closed sales near it, with their dates
    modeled       Acre's own figures — the assessed-to-market estimate (an
                  assumed factor, said so), the roll neighbours' implied value,
                  the residual land value (the most the program can pay) and
                  the USDA pasture floor

    ledger(rec, market, card, residual=None) -> {"entries": [...], "by_kind", "summary"}
    facts(ledger) -> [str]

Each entry carries its kind, label, value, per-acre figure, date, source,
licence, basis and whether it is verified. The price card (pricecard.py)
picks the best evidence for its tier; this ledger shows all of it, so the
memo can say "asking $8.8M against three closed sales at $22,500 an acre;
the roll says $7.2M" and a reader knows which figure is which.
"""
from __future__ import annotations
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import pricecard                                                   # noqa: E402

ORDER = ["assessed", "asking", "transaction", "modeled"]
KIND_LABEL = {"assessed": "Assessed", "asking": "Asking", "transaction": "Transaction", "modeled": "Modeled"}
KIND_MEANS = {"assessed": "the appraisal roll — a value for taxation, not a price", "asking": "a listing — what a seller asks, not what a buyer pays",
              "transaction": "closed sales — of this parcel and comparable land", "modeled": "Acre's own figures — assumptions and arithmetic, said so"}
VERIFIED_WORDS = ("deed", "title", "closing", "settlement", "county clerk", "recorded", "warranty")


def _num(v):
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _money(v: float) -> str:
    return f"${v / 1e6:,.2f}M" if abs(v) >= 1e6 else f"${v:,.0f}"


def verified(source: str | None, licence: str | None) -> bool:
    """A figure is verified when it comes under a licence or from a recorded instrument, not from hearsay."""
    s = (source or "").lower(); l = (licence or "").lower()
    return l.startswith("licensed") or any(w in s for w in VERIFIED_WORDS)


def _entry(kind: str, label: str, value, acres, **kw) -> dict:
    value = _num(value)
    per = kw.pop("per_acre", None)
    if per is None and value and acres:
        per = value / acres
    return {"kind": kind, "label": label, "value": round(value) if value is not None else None, "per_acre": round(per) if per else None,
            "date": kw.pop("date", None), "source": kw.pop("source", None), "licence": kw.pop("licence", None), "basis": kw.pop("basis", ""),
            "verified": bool(kw.pop("verified", False)), **kw}


def _residual_mid(residual: dict | None):
    """The residual's central figure and its range, whatever shape the calculator gave."""
    if not residual:
        return None, None, None
    rr = residual.get("residual")
    if isinstance(rr, (list, tuple)) and len(rr) == 3:          # costs.residual: [low, central, high]
        lo, mid, hi = (_num(v) for v in rr)
        return mid, lo, hi
    if isinstance(rr, dict):
        mid = _num(rr.get("mid") or rr.get("central") or rr.get("value"))
        lo, hi = _num(rr.get("low") or rr.get("lo")), _num(rr.get("high") or rr.get("hi"))
        return mid, lo, hi
    mid = _num(rr)
    return mid, _num(residual.get("low")), _num(residual.get("high"))


def ledger(rec: dict, market: dict | None, card: dict | None, residual: dict | None = None) -> dict:
    card = card or {}; market = market or {}
    acres = _num(card.get("acres")) or _num(rec.get("parcel.gross_acres"))
    es: list[dict] = []
    lv = _num(rec.get("parcel.land_value"))
    if lv:
        es.append(_entry("assessed", "Assessed land value", lv, acres, date=str(rec.get("parcel.taxroll_asof") or rec.get("parcel.tax_year") or "") or None, source="appraisal roll",
                         basis="the district's value for taxation — it lags the market and smooths it; a floor a seller will not go under, not a price", verified=True))
    mv = _num(rec.get("parcel.ag_market_value"))
    if mv:
        es.append(_entry("assessed", "District market value (open-space land)", mv, acres, date=str(rec.get("parcel.taxroll_asof") or "") or None, source="appraisal district roll export",
                         basis="the appraiser's market value behind the open-space appraisal — an opinion of value for taxation, not a sale", verified=True))
    asking = _num(market.get("asking"))
    if asking:
        es.append(_entry("asking", "Asking price", asking, _num(market.get("acres")) or acres, date=market.get("asking_date"), source=market.get("asking_source") or "listing", licence=market.get("asking_licence"),
                         basis="what a seller asks, not what a buyer pays; a listing goes stale and a price is negotiated", verified=False))
    ls = _num(market.get("last_sale"))
    if ls:
        v = verified(market.get("last_sale_source"), market.get("last_sale_licence"))
        es.append(_entry("transaction", "Last sale of this parcel", ls, _num(market.get("acres")) or acres, date=market.get("last_sale_date"), source=market.get("last_sale_source") or "reported", licence=market.get("last_sale_licence"),
                         basis="a closed sale of this tract" + (" — verified: a recorded instrument or a licensed feed" if v else " — reported, not verified against a recorded instrument"), verified=v))
    comps = [c for c in market.get("comps") or [] if _num(c.get("price_per_acre"))]
    if comps:
        vals = sorted(float(c["price_per_acre"]) for c in comps)
        med = vals[len(vals) // 2]
        dates = sorted(str(c.get("date") or "") for c in comps if c.get("date"))
        dist = [d for d in (_num(c.get("distance_mi")) for c in comps) if d is not None]
        srcs = sorted({str(c.get("source") or "") for c in comps if c.get("source")})
        lics = sorted({str(c.get("licence") or "") for c in comps if c.get("licence")})
        allv = all(verified(c.get("source"), c.get("licence")) for c in comps)
        es.append(_entry("transaction", f"Comparable closed sales ({len(comps)})", med * acres if acres else None, acres, per_acre=med,
                         date=(f"{dates[0][:7]} to {dates[-1][:7]}" if len(dates) > 1 else (dates[0] if dates else None)), source=", ".join(srcs)[:160] or "reported", licence=", ".join(lics)[:160] or None,
                         basis=f"the median of {len(comps)} closed sale{'s' if len(comps) != 1 else ''} at {_money(med)}/ac" + (f", within {max(dist):,.1f} mi" if dist else "") + (" — verified" if allv else " — some reported, not verified"),
                         verified=allv, n=len(comps), low_per_acre=round(vals[0]), high_per_acre=round(vals[-1])))
    ea = card.get("estimated_acquisition") or {}
    if ea.get("value") and ea.get("source") == "appraisal roll":
        es.append(_entry("modeled", "Estimated acquisition (assessed × an assumed factor)", ea["value"], acres, source="Acre", basis=ea.get("basis") or "", verified=False))
    ci = card.get("comparable_implied_value") or {}
    if ci.get("value") and card.get("tier") != "CLOSED_SALES":
        es.append(_entry("modeled", "Comparable implied value (roll neighbours)", ci["value"], acres, source="Acre", basis=ci.get("basis") or "", verified=False))
    mid, lo, hi = _residual_mid(residual)
    if mid:
        es.append(_entry("modeled", "Residual land value — the most the program can pay", mid, acres, source="Acre", basis=(residual or {}).get("label") or "the program's value less the costs and the required return",
                         verified=False, low=round(lo) if lo else None, high=round(hi) if hi else None))
    fl = pricecard.usda_floor() or {}
    yr, pasture = fl.get("Pasture", (None, None))
    if pasture and acres:
        es.append(_entry("modeled", f"USDA {yr} Texas pasture average (the raw-dirt floor)", float(pasture) * acres, acres, per_acre=float(pasture), source="USDA NASS land values", basis="the state average an acre of pasture trades at — the floor raw dirt fetches, not a development comp", verified=True))
    # A figure the roll can no longer state must be VISIBLY withheld, not
    # quietly absent. Every entry above is guarded by `if value:`, which is the
    # right guard — an unknown must never arrive as zero — but on its own it
    # deletes the evidence line and says nothing, and the reader cannot tell an
    # open-space parcel whose market value is genuinely not applicable from one
    # whose district published rows that disagree. The note the import wrote is
    # the explanation, so it is carried onto the price card too.
    withheld = []
    why = str(rec.get("parcel.taxroll_note") or "")
    if why:
        if not lv:
            withheld.append({"label": "Assessed land value", "why": why})
        if not mv and str(rec.get("parcel.special_appraisal") or "") == "open-space":
            withheld.append({"label": "District market value (open-space land)", "why": why})
    es.sort(key=lambda e: ORDER.index(e["kind"]))
    by_kind: dict = {k: [e for e in es if e["kind"] == k] for k in ORDER}
    # the summary: the tier the card chose, and where the price stands against the residual
    tier = card.get("tier")
    against = None
    price_named = asking or ls
    p = _num(price_named or ci.get("value"))
    if mid and p:
        what = "the asking price" if asking else "the last sale" if ls else "the comparable implied value"
        against = (f"{what} ({_money(p)}) sits under the central residual ({_money(mid)}) — the program carries it" if p <= mid else
                   f"{what} ({_money(p)}) exceeds the central residual ({_money(mid)}) — the program does not carry it at that price" + (f"; it fits inside the high case ({_money(hi)})" if hi and p <= hi else ""))
    has = [k for k in ORDER if by_kind[k]]
    headline = ("no price on file beyond the roll — the figures are the roll's and Acre's; a listing or a closed sale is what a bid rests on" if not (asking or ls or comps) else
                f"{'asking ' + _money(asking) if asking else ''}{' · ' if asking and (ls or comps) else ''}{'last sale ' + _money(ls) + (' (' + str(market.get('last_sale_date'))[:7] + ')' if market.get('last_sale_date') else '') if ls else ''}{' · ' if ls and comps else ''}{str(len(comps)) + ' closed comps' if comps else ''}"
                + (f" — evidence tier {tier}" if tier else ""))
    return {"acres": acres, "entries": es, "by_kind": by_kind, "kinds": has, "withheld": withheld, "summary": {"tier": tier, "headline": headline, "against_residual": against, "asking": asking, "last_sale": ls, "comps": len(comps),
                                                                                         "verified_transaction": bool(ls and verified(market.get("last_sale_source"), market.get("last_sale_licence")))},
            "note": "Four kinds of figure, kept apart: the roll's, a listing's, closed sales', and Acre's own — each with its source; the memo names which is which and never averages them."}


def facts(L: dict | None) -> list[str]:
    if not L or not (L.get("entries") or L.get("withheld")):
        return []
    out = []
    bk = L.get("by_kind") or {}
    for k in ORDER:
        es = bk.get(k) or []
        if not es:
            continue
        bits = []
        for e in es:
            if e.get("value") is None:
                continue
            b = f"{e['label'].lower()} {_money(e['value'])}" + (f" ({_money(e['per_acre'])}/ac)" if e.get("per_acre") else "")
            if k in ("asking", "transaction"):
                b += f" — {e.get('source') or 'reported'}" + (f", {e['date']}" if e.get("date") else "") + (f" ({e['licence']})" if e.get("licence") else "") + ("; verified" if e.get("verified") else ("; not verified" if k == "transaction" else ""))
            bits.append(b)
        if bits:
            out.append(f"{k}: " + "; ".join(bits) + f" — {KIND_MEANS[k]}")
    for w in L.get("withheld") or []:
        out.append(f"withheld: {w['label'].lower()} is not stated — {w['why']}")
    s = L.get("summary") or {}
    if s.get("against_residual"):
        out.append(s["against_residual"])
    if not (s.get("asking") or s.get("last_sale") or s.get("comps")):
        out.append("no listing, no sale of this parcel and no closed comparable on file — a licensed feed or a hand entry with its source is what turns the card into a bid figure")
    return out
