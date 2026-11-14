#!/usr/bin/env python3
"""
market_import — a licensed feed or a hand-kept sheet into the market file the
price card reads.
    python3 platform/etl/market_import.py listings.csv --county Llano --source "Broker MLS export" --licence "licensed:brokerage-2026" [--dry-run]
    python3 platform/etl/market_import.py sales.csv --county Llano --source "Title company" --licence "licensed:title-2026" --kind comps
Texas is a non-disclosure state: no sale price is public, so every asking
price and every closed sale the platform quotes arrives through this door
with its source and licence on it, and pricecard.load_market reads it from
cad_local/<County>.market.json (gitignored — licensed data never enters git).
CSV columns (case-insensitive; extra columns are ignored):
    listings (--kind asking):  apn, asking, [date], [acres]
    closed sales (--kind sales): apn, price, date, [acres]
    comparables (--kind comps): apn, price_per_acre, date, acres, [distance_mi]
        — comps hang off the SUBJECT apn: the parcel whose card they inform
A row without an apn, or with a price that is not a number, is rejected and
counted; nothing is guessed. Re-importing the same file is idempotent: a
parcel's asking or last sale is overwritten, its comps are de-duplicated on
(price_per_acre, date, acres).
"""
from __future__ import annotations
import argparse, csv, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KINDS = ("asking", "sales", "comps")


def _num(v):
    try:
        s = str(v).replace("$", "").replace(",", "").strip()
        return float(s) if s else None
    except (TypeError, ValueError):
        return None


def _norm(row: dict) -> dict:
    return {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}


def parse_rows(rows, kind: str, source: str, licence: str) -> tuple[dict, list]:
    """{apn: facts} and the rejected rows [(row_number, reason)]."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    out, rejected = {}, []
    for i, raw in enumerate(rows, start=2):                 # row 1 is the header
        r = _norm(raw)
        apn = r.get("apn") or r.get("prop_id") or r.get("parcel")
        if not apn:
            rejected.append((i, "no apn")); continue
        if kind == "asking":
            price = _num(r.get("asking") or r.get("price") or r.get("list_price"))
            if price is None or price <= 0:
                rejected.append((i, "asking price is not a number")); continue
            f = out.setdefault(apn, {})
            f["asking"] = price; f["asking_source"] = source; f["asking_licence"] = licence
            if r.get("date"):
                f["asking_date"] = r["date"]
            if _num(r.get("acres")):
                f["acres"] = _num(r.get("acres"))
        elif kind == "sales":
            price = _num(r.get("price") or r.get("sale_price"))
            if price is None or price <= 0:
                rejected.append((i, "sale price is not a number")); continue
            if not r.get("date"):
                rejected.append((i, "a closed sale needs its date")); continue
            f = out.setdefault(apn, {})
            f["last_sale"] = price; f["last_sale_date"] = r["date"]
            f["last_sale_source"] = source; f["last_sale_licence"] = licence
            if _num(r.get("acres")):
                f["acres"] = _num(r.get("acres"))
        else:
            ppa, acres = _num(r.get("price_per_acre")), _num(r.get("acres"))
            price = _num(r.get("price"))
            if ppa is None and price and acres:
                ppa = price / acres
            if ppa is None or ppa <= 0:
                rejected.append((i, "comp needs price_per_acre, or price and acres")); continue
            if not r.get("date"):
                rejected.append((i, "a comp needs its sale date")); continue
            comp = {"price_per_acre": round(ppa, 2), "date": r["date"], "acres": acres,
                    "source": source, "licence": licence}
            if _num(r.get("distance_mi")) is not None:
                comp["distance_mi"] = _num(r.get("distance_mi"))
            out.setdefault(apn, {}).setdefault("comps", []).append(comp)
    return out, rejected


def merge(existing: dict, new: dict) -> dict:
    """The market file's parcels with the import laid over them: asking and
    last sale replaced, comps unioned on (price_per_acre, date, acres)."""
    parcels = dict(existing.get("parcels") or {})
    for apn, facts in new.items():
        cur = dict(parcels.get(apn) or {})
        comps = list(cur.get("comps") or [])
        seen = {(c.get("price_per_acre"), c.get("date"), c.get("acres")) for c in comps}
        for c in facts.get("comps") or []:
            key = (c.get("price_per_acre"), c.get("date"), c.get("acres"))
            if key not in seen:
                comps.append(c); seen.add(key)
        cur.update({k: v for k, v in facts.items() if k != "comps"})
        if comps:
            cur["comps"] = comps
        parcels[apn] = cur
    return {"parcels": parcels}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--county", required=True)
    ap.add_argument("--kind", choices=KINDS, default="asking")
    ap.add_argument("--source", required=True, help='where the figures come from, e.g. "Broker MLS export 2026-09"')
    ap.add_argument("--licence", required=True, help='the licence they arrive under, e.g. "licensed:brokerage-2026"')
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    with open(a.csv, encoding="utf-8-sig", newline="") as fh:
        new, rejected = parse_rows(csv.DictReader(fh), a.kind, a.source, a.licence)
    dest = os.path.join(a.cad_dir, f"{a.county}.market.json")
    existing = {}
    if os.path.exists(dest):
        with open(dest, encoding="utf-8") as fh:
            existing = json.load(fh)
    merged = merge(existing, new)
    for i, why in rejected[:20]:
        print(f"   row {i}: rejected — {why}")
    print(f"{a.county}: {len(new):,} parcels with {a.kind} from {a.source!r} under {a.licence!r}; "
          f"{len(rejected):,} rows rejected; market file now {len(merged['parcels']):,} parcels"
          + (" (dry run)" if a.dry_run else ""))
    if not a.dry_run:
        tmp = dest + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(merged, fh, indent=1, sort_keys=True)
        os.replace(tmp, dest)


if __name__ == "__main__":
    main()
