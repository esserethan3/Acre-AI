#!/usr/bin/env python3
"""
Score a Regrid parcel CSV — no database required.

This is the low-friction sibling of the PostGIS scoring model
(data/sql/02_scoring.sql). Regrid's "enhanced" export already bakes every
signal we need into each row (owner mailing address, values, acreage, sale
date, FEMA flood zone, and population/housing growth projections), so the whole
Opportunity Score can be computed in plain Python — no Docker, no PostGIS.

Same five components and the same "lens" weights as the SQL model:
    motivation, growth, developability, price, minus a flood penalty.
Per the acquisition profile: no size penalty, no mineral penalty.

Results are grouped into SIZE BANDS and ranked WITHIN each band, so small lots
compete with small lots and big tracts with big tracts. The "price" (bargain)
signal is also computed within the band — a parcel's price-per-acre is compared
to other parcels of similar size, not to the whole county.

Usage:
    python scoring/score_parcels.py tx_burnet.csv
    python scoring/score_parcels.py tx_burnet.csv --profile landbank --out scored.csv
    python scoring/score_parcels.py tx_burnet.csv --bands 10,100,1000,10000
    python scoring/score_parcels.py tx_llano.csv --local-cities "llano,kingsland,horseshoe bay"

Stdlib only. Run it anywhere Python runs (including Google Colab).
"""

from __future__ import annotations

import argparse
import csv
import datetime
import statistics

# Weight profiles — mirror data/sql/02_scoring.sql. Re-rank the same parcels
# through a different lens by passing --profile.
PROFILES = {
    "balanced":  dict(motivation=0.30, growth=0.30, develop=0.20, price=0.20, flood_penalty=15),
    "subdivide": dict(motivation=0.20, growth=0.30, develop=0.30, price=0.20, flood_penalty=20),
    "landbank":  dict(motivation=0.20, growth=0.35, develop=0.10, price=0.35, flood_penalty=10),
    "flip":      dict(motivation=0.35, growth=0.30, develop=0.15, price=0.20, flood_penalty=15),
}

FLOOD_ZONES = {"A", "AE", "AO", "AH", "V", "VE"}

# Size bands (upper acreage edges). Parcels are grouped and ranked within these.
# Edit here or override with --bands. Default gives:
#   0–10, 10–100, 100–1,000, 1,000–10,000, 10,000+ acres
DEFAULT_BAND_EDGES = [10, 100, 1000, 10000]

# Local towns count as "owner lives near the property" (not absentee). Defaults
# cover the Burnet/Llano Hill Country area; override with --local-cities.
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


def first(row, *keys):
    for k in keys:
        if row.get(k) not in (None, ""):
            return row[k]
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


def score_rows(rows, weights, home_state, local_cities, band_edges):
    year = datetime.date.today().year

    # Pass 1: attach acreage + size band, and collect value-per-acre PER BAND so
    # the price/bargain signal compares like-sized parcels.
    parsed = []
    band_vpas: dict[int, list[float]] = {}
    for r in rows:
        acres = num(first(r, "ll_gisacre", "gisacre", "deeded_acres")) or 0
        bidx = band_index(acres, band_edges)
        parsed.append((r, acres, bidx))
        pv = num(r.get("parval"))
        if acres > 0 and pv and pv > 0:
            band_vpas.setdefault(bidx, []).append(pv / acres)
    band_median = {b: statistics.median(v) for b, v in band_vpas.items() if v}

    scored = []
    for r, acres, bidx in parsed:
        landval = num(r.get("landval")) or 0
        parval = num(r.get("parval")) or 0
        improvval = num(r.get("improvval"))

        # ---- Motivation ----
        state = (r.get("mail_state2") or "").strip().upper()
        mcity = (r.get("mail_city") or "").strip().lower()
        if state and state != home_state:
            absentee = 40                       # out-of-state owner
        elif mcity and mcity not in local_cities:
            absentee = 25                       # in-state but not a local town
        else:
            absentee = 0
        sd = (r.get("saledate") or "").strip()
        sale_year = int(sd[:4]) if len(sd) >= 4 and sd[:4].isdigit() else None
        tenure = max(0, min(30, (year - sale_year - 5) * 1.5)) if sale_year else 0
        motivation = min(100, absentee + tenure)

        # ---- Growth (Regrid projections) ----
        hg = num(r.get("housing_growth_next_5_years"))
        pg = num(r.get("population_growth_next_5_years"))
        growth = max(0, min(100, 40 + (hg or 0) * 6 + (pg or 0) * 3))

        # ---- Developability: share of value that is raw land ----
        develop = max(0, min(100, landval / parval * 100)) if parval > 0 else 50

        # ---- Price: cheaper per acre than similar-sized parcels = higher ----
        med = band_median.get(bidx)
        if acres > 0 and parval > 0 and med:
            price = max(0, min(100, 100 * (1.5 - (parval / acres) / med)))
        else:
            price = 50

        # ---- Penalty: mapped flood hazard zone ----
        fz = (r.get("fema_flood_zone") or "").strip().upper()
        penalty = weights["flood_penalty"] if fz in FLOOD_ZONES else 0

        total = max(0, min(100,
            weights["motivation"] * motivation
            + weights["growth"] * growth
            + weights["develop"] * develop
            + weights["price"] * price
            - penalty))

        scored.append({
            "size_band": band_label(bidx, band_edges),
            "_bidx": bidx,
            "parcelnumb": first(r, "parcelnumb", "geoid", "ll_uuid"),
            "owner": r.get("owner"),
            "mail_city": r.get("mail_city"),
            "mail_state": state,
            "acres": round(acres, 2),
            "parval": parval,
            "vacant": (improvval == 0),
            "motivation": round(motivation, 1),
            "growth": round(growth, 1),
            "developability": round(develop, 1),
            "price": round(price, 1),
            "penalty": round(penalty, 1),
            "total_score": round(total, 1),
        })

    # Rank within each band (smaller bands first for display).
    scored.sort(key=lambda x: (x["_bidx"], -x["total_score"]))
    per_band_counter: dict[int, int] = {}
    for s in scored:
        per_band_counter[s["_bidx"]] = per_band_counter.get(s["_bidx"], 0) + 1
        s["band_rank"] = per_band_counter[s["_bidx"]]
    return scored


def main():
    ap = argparse.ArgumentParser(description="Score a Regrid parcel CSV (no database).")
    ap.add_argument("csv", help="Path to a Regrid parcel CSV export")
    ap.add_argument("--profile", default="balanced", choices=list(PROFILES),
                    help="Weighting lens (default: balanced)")
    ap.add_argument("--out", help="Write the full scored table to this CSV")
    ap.add_argument("--top", type=int, default=10, help="Rows to print per size band (default 10)")
    ap.add_argument("--bands", help="Comma-separated acreage edges, e.g. '5,50,500,5000'")
    ap.add_argument("--home-state", default="TX", help="Mailing state that counts as local (default TX)")
    ap.add_argument("--local-cities", help="Comma-separated local town names (overrides the built-in set)")
    args = ap.parse_args()

    band_edges = ([float(x) for x in args.bands.split(",")] if args.bands else DEFAULT_BAND_EDGES)
    local = ({c.strip().lower() for c in args.local_cities.split(",")}
             if args.local_cities else DEFAULT_LOCAL_CITIES)
    rows = list(csv.DictReader(open(args.csv, encoding="utf-8")))
    scored = score_rows(rows, PROFILES[args.profile], args.home_state.upper(), local, band_edges)

    print(f"\nProfile: {args.profile}   Parcels: {len(scored)}   "
          f"(price compared within each size band)")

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
