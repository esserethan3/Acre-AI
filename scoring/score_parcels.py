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

Usage:
    python scoring/score_parcels.py tx_burnet.csv
    python scoring/score_parcels.py tx_burnet.csv --profile landbank --out scored.csv --top 25
    python scoring/score_parcels.py tx_llano.csv --local-cities "llano,kingsland,horseshoe bay,sunrise beach,buchanan dam,tow"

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


def score_rows(rows, weights, home_state, local_cities):
    year = datetime.date.today().year

    # county median value-per-acre, for the price comparison
    vpas = []
    for r in rows:
        ac = num(first(r, "ll_gisacre", "gisacre", "deeded_acres"))
        pv = num(r.get("parval"))
        if ac and ac > 0 and pv and pv > 0:
            vpas.append(pv / ac)
    median_vpa = statistics.median(vpas) if vpas else None

    scored = []
    for r in rows:
        acres = num(first(r, "ll_gisacre", "gisacre", "deeded_acres")) or 0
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

        # ---- Price: cheaper per acre than county median = higher ----
        if acres > 0 and parval > 0 and median_vpa:
            price = max(0, min(100, 100 * (1.5 - (parval / acres) / median_vpa)))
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

    scored.sort(key=lambda x: -x["total_score"])
    for i, s in enumerate(scored, 1):
        s["rank"] = i
    return scored


def main():
    ap = argparse.ArgumentParser(description="Score a Regrid parcel CSV (no database).")
    ap.add_argument("csv", help="Path to a Regrid parcel CSV export")
    ap.add_argument("--profile", default="balanced", choices=list(PROFILES),
                    help="Weighting lens (default: balanced)")
    ap.add_argument("--out", help="Write the full scored table to this CSV")
    ap.add_argument("--top", type=int, default=20, help="How many rows to print (default 20)")
    ap.add_argument("--home-state", default="TX", help="Owner's mailing state that counts as local (default TX)")
    ap.add_argument("--local-cities", help="Comma-separated local town names (overrides the built-in Hill Country set)")
    args = ap.parse_args()

    local = ({c.strip().lower() for c in args.local_cities.split(",")}
             if args.local_cities else DEFAULT_LOCAL_CITIES)
    rows = list(csv.DictReader(open(args.csv, encoding="utf-8")))
    scored = score_rows(rows, PROFILES[args.profile], args.home_state.upper(), local)

    print(f"\nProfile: {args.profile}   Parcels: {len(scored)}\n")
    print(f"{'#':>2} {'score':>5} {'owner':28} {'mail city':14} {'ac':>7} {'value':>11}  M   G   D   P")
    for s in scored[:args.top]:
        note = []
        if s["mail_state"] and s["mail_state"] != args.home_state.upper():
            note.append(f"OUT-OF-STATE({s['mail_state']})")
        if s["vacant"]:
            note.append("vacant")
        print(f"{s['rank']:>2} {s['total_score']:>5} {(s['owner'] or '')[:28]:28} "
              f"{(s['mail_city'] or '')[:14]:14} {s['acres']:>7.1f} ${s['parval']:>10,.0f}  "
              f"{s['motivation']:>3.0f} {s['growth']:>3.0f} {s['developability']:>3.0f} {s['price']:>3.0f}  "
              f"{' '.join(note)}")

    if args.out:
        fields = ["rank", "total_score", "parcelnumb", "owner", "mail_city", "mail_state",
                  "acres", "parval", "vacant", "motivation", "growth", "developability",
                  "price", "penalty"]
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(scored)
        print(f"\nWrote scored table -> {args.out}")


if __name__ == "__main__":
    main()
