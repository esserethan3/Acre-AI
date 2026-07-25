#!/usr/bin/env python3
"""
Score a parcel CSV — no database required.

Works on a **Regrid** export OR a free **TxGIO StratMap** parcel file (or a
county appraisal-roll export): column names are matched case-insensitively
across all three, so an owned, no-Regrid file scores with zero editing.

This is the low-friction sibling of the PostGIS model (data/sql/02_scoring.sql):
same five components — motivation, growth, developability, price, minus a flood
penalty — and the same "lens" weights. Components degrade gracefully; a source
that lacks a field (e.g. StratMap has no sale date or flood zone) simply
contributes a neutral value.

Results are grouped into SIZE BANDS and ranked WITHIN each band; the price
(bargain) signal is also computed within the band.

Usage:
    python scoring/score_parcels.py tx_burnet.csv
    python scoring/score_parcels.py stratmap_burnet.csv --profile landbank --out scored.csv
    python scoring/score_parcels.py tx_llano.csv --local-cities "llano,kingsland,horseshoe bay"

Stdlib only. Runs anywhere (including Google Colab).
"""

from __future__ import annotations

import argparse
import csv
import datetime
import re
import statistics

PROFILES = {
    "balanced":  dict(motivation=0.30, growth=0.30, develop=0.20, price=0.20, flood_penalty=15),
    "subdivide": dict(motivation=0.20, growth=0.30, develop=0.30, price=0.20, flood_penalty=20),
    "landbank":  dict(motivation=0.20, growth=0.35, develop=0.10, price=0.35, flood_penalty=10),
    "flip":      dict(motivation=0.35, growth=0.30, develop=0.15, price=0.20, flood_penalty=15),
}

FLOOD_ZONES = {"A", "AE", "AO", "AH", "V", "VE"}
DEFAULT_BAND_EDGES = [10, 100, 1000, 10000]  # 0–10, 10–100, 100–1,000, 1,000–10,000, 10,000+

# Candidate column names per concept (Regrid, then StratMap, then CAD-ish).
# Matched case-insensitively.
FIELDS = {
    "id":            ["parcelnumb", "geoid", "ll_uuid", "prop_id", "geo_id"],
    "owner":         ["owner", "owner_name"],
    "mail_city":     ["mail_city"],
    "mail_state":    ["mail_state2", "mail_stat", "mail_state"],
    "mail_addr":     ["mail_address3", "mailadd", "mail_addr", "original_mailing_address"],
    "acres":         ["ll_gisacre", "gisacre", "deeded_acres", "gis_area", "legal_area", "acres"],
    "landval":       ["landval", "land_value"],
    "improvval":     ["improvval", "imp_value"],
    "total":         ["parval", "mkt_value", "total_value", "market_val", "appr_val"],
    "saledate":      ["saledate", "sale_date", "last_ownership_transfer_date"],
    "flood":         ["fema_flood_zone"],
    "growth_score":  ["growth_score"],   # precomputed 0–100 (from enrich_parcels.py)
    "housing_grow":  ["housing_growth_next_5_years"],
    "pop_grow":      ["population_growth_next_5_years"],
}

DEFAULT_LOCAL_CITIES = {
    "burnet", "bertram", "marble falls", "granite shoals", "highland haven",
    "cottonwood shores", "meadowlakes", "horseshoe bay", "spicewood",
    "double horn", "smithwick", "oakalla", "kingsland", "llano", "sunrise beach",
    "buchanan dam", "tow", "bluffton",
}


def num(v):
    try:
        return float(str(v).replace(",", "").replace("$", "")) if v not in ("", None) else None
    except (TypeError, ValueError):
        return None


def pick(row_l, concept):
    for k in FIELDS[concept]:
        if row_l.get(k) not in (None, ""):
            return row_l[k]
    return None


def _fmt_acres(x):
    return f"{int(x):,}" if float(x).is_integer() else f"{x:,g}"


def band_index(acres, edges):
    for i, e in enumerate(edges):
        if acres < e:
            return i
    return len(edges)


def band_label(idx, edges):
    lo = 0 if idx == 0 else edges[idx - 1]
    if idx == len(edges):
        return f"{_fmt_acres(lo)}+ ac"
    return f"{_fmt_acres(lo)}–{_fmt_acres(edges[idx])} ac"


def owner_location(row_l):
    """Return (state, city) of the owner's mailing address, parsing the combined
    mail address string when separate city/state columns aren't present."""
    state = (pick(row_l, "mail_state") or "").strip().upper()
    city = (pick(row_l, "mail_city") or "").strip().lower()
    addr = (pick(row_l, "mail_addr") or "").strip()
    if not state:
        m = re.search(r"[, ]\s*([A-Za-z]{2})\s+\d{5}", addr)
        state = m.group(1).upper() if m else ""
    if not city and addr:
        m = re.search(r",\s*([A-Za-z .'-]+),\s*[A-Za-z]{2}\s+\d{5}", addr)
        city = m.group(1).strip().lower() if m else ""
    return state, city


def score_rows(rows, weights, home_state, local_cities, band_edges):
    year = datetime.date.today().year
    lrows = [{k.lower(): v for k, v in r.items()} for r in rows]

    # Pass 1: size band + per-band value-per-acre (so price compares like sizes)
    parsed = []
    band_vpas: dict[int, list[float]] = {}
    for r in lrows:
        acres = num(pick(r, "acres")) or 0
        bidx = band_index(acres, band_edges)
        parsed.append((r, acres, bidx))
        pv = num(pick(r, "total"))
        if acres > 0 and pv and pv > 0:
            band_vpas.setdefault(bidx, []).append(pv / acres)
    band_median = {b: statistics.median(v) for b, v in band_vpas.items() if v}

    scored = []
    for r, acres, bidx in parsed:
        landval = num(pick(r, "landval")) or 0
        parval = num(pick(r, "total")) or 0
        improvval = num(pick(r, "improvval"))

        # ---- Motivation ----
        state, mcity = owner_location(r)
        if state and state != home_state:
            absentee = 40
        elif mcity and mcity not in local_cities:
            absentee = 25
        else:
            absentee = 0
        sd = str(pick(r, "saledate") or "").strip()
        m = re.search(r"(19|20)\d{2}", sd)
        sale_year = int(m.group(0)) if m else None
        tenure = max(0, min(30, (year - sale_year - 5) * 1.5)) if sale_year else 0
        motivation = min(100, absentee + tenure)

        # ---- Growth ----
        # Prefer a precomputed growth_score (our own Census enrichment); then
        # Regrid's projections; otherwise neutral.
        gs = num(pick(r, "growth_score"))
        hg = num(pick(r, "housing_grow"))
        pg = num(pick(r, "pop_grow"))
        if gs is not None:
            growth = max(0, min(100, gs))
        elif hg is None and pg is None:
            growth = 40
        else:
            growth = max(0, min(100, 40 + (hg or 0) * 6 + (pg or 0) * 3))

        # ---- Developability: share of value that is raw land ----
        develop = max(0, min(100, landval / parval * 100)) if parval > 0 else 50

        # ---- Price: cheaper per acre than similar-sized parcels = higher ----
        med = band_median.get(bidx)
        price = (max(0, min(100, 100 * (1.5 - (parval / acres) / med)))
                 if acres > 0 and parval > 0 and med else 50)

        # ---- Penalty: flood zone (only if the file carries one) ----
        fz = str(pick(r, "flood") or "").strip().upper()
        penalty = weights["flood_penalty"] if fz in FLOOD_ZONES else 0

        total = max(0, min(100,
            weights["motivation"] * motivation + weights["growth"] * growth
            + weights["develop"] * develop + weights["price"] * price - penalty))

        scored.append({
            "size_band": band_label(bidx, band_edges), "_bidx": bidx,
            "parcelnumb": pick(r, "id"), "owner": pick(r, "owner"),
            "mail_city": pick(r, "mail_city") or mcity, "mail_state": state,
            "acres": round(acres, 2), "parval": parval, "vacant": (improvval == 0),
            "motivation": round(motivation, 1), "growth": round(growth, 1),
            "developability": round(develop, 1), "price": round(price, 1),
            "penalty": round(penalty, 1), "total_score": round(total, 1),
        })

    scored.sort(key=lambda x: (x["_bidx"], -x["total_score"]))
    seen: dict[int, int] = {}
    for s in scored:
        seen[s["_bidx"]] = seen.get(s["_bidx"], 0) + 1
        s["band_rank"] = seen[s["_bidx"]]
    return scored


def main():
    ap = argparse.ArgumentParser(description="Score a parcel CSV (Regrid or StratMap) — no database.")
    ap.add_argument("csv", help="Path to a parcel CSV (Regrid export, StratMap file, or CAD roll)")
    ap.add_argument("--profile", default="balanced", choices=list(PROFILES))
    ap.add_argument("--out", help="Write the full scored table to this CSV")
    ap.add_argument("--top", type=int, default=10, help="Rows to print per size band")
    ap.add_argument("--bands", help="Comma-separated acreage edges, e.g. '10,100,1000,10000'")
    ap.add_argument("--home-state", default="TX")
    ap.add_argument("--local-cities", help="Comma-separated local town names")
    args = ap.parse_args()

    band_edges = ([float(x) for x in args.bands.split(",")] if args.bands else DEFAULT_BAND_EDGES)
    local = ({c.strip().lower() for c in args.local_cities.split(",")}
             if args.local_cities else DEFAULT_LOCAL_CITIES)
    rows = list(csv.DictReader(open(args.csv, encoding="utf-8-sig")))
    scored = score_rows(rows, PROFILES[args.profile], args.home_state.upper(), local, band_edges)

    print(f"\nProfile: {args.profile}   Parcels: {len(scored)}   (price compared within each size band)")
    current = None
    for s in scored:
        if s["size_band"] != current:
            current = s["size_band"]
            n = sum(1 for x in scored if x["size_band"] == current)
            print(f"\n===== SIZE BAND: {current}   ({n} parcels) =====")
            print(f"{'#':>2} {'score':>5} {'owner':28} {'mail city':14} {'ac':>8} {'value':>11}  M   G   D   P")
        if s["band_rank"] > args.top:
            continue
        note = []
        if s["mail_state"] and s["mail_state"] != args.home_state.upper():
            note.append(f"OUT-OF-STATE({s['mail_state']})")
        if s["vacant"]:
            note.append("vacant")
        print(f"{s['band_rank']:>2} {s['total_score']:>5} {(s['owner'] or '')[:28]:28} "
              f"{(s['mail_city'] or '')[:14]:14} {s['acres']:>8.1f} ${s['parval']:>10,.0f}  "
              f"{s['motivation']:>3.0f} {s['growth']:>3.0f} {s['developability']:>3.0f} {s['price']:>3.0f}  "
              f"{' '.join(note)}")

    if args.out:
        fields = ["size_band", "band_rank", "total_score", "parcelnumb", "owner", "mail_city",
                  "mail_state", "acres", "parval", "vacant", "motivation", "growth",
                  "developability", "price", "penalty"]
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(scored)
        print(f"\nWrote scored table -> {args.out}")


if __name__ == "__main__":
    main()
