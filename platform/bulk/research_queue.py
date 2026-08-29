#!/usr/bin/env python3
"""
research_queue — which county's subdivision ordinance to read next, and why.

    python3 platform/bulk/research_queue.py
    python3 platform/bulk/research_queue.py --md > platform/docs/ordinance-queue.md

WHY THIS IS A QUEUE AND NOT A SCRIPT. The one thing that turns a provisional
county into a scorable one is its subdivision regulations, and there is no bulk
source for them. Measured, not assumed:

  * Municode carries 337 Texas clients and ZERO counties — it hosts municipal
    codes, and Texas counties cannot zone, so they publish standalone PDFs on
    their own sites instead.
  * American Legal and eCode360 both refuse this environment (403).
  * County domains rot. Kerr's regulations are cited across the web at
    co.kerr.tx.us, which no longer resolves; the live site is kerrcountytx.gov,
    and the PDF it points at sits on a third host that returns 503. The first
    search result was the 2007 edition, superseded in November 2022.

So this is document research, county by county, and the only real lever is
ORDER. 240 provisional counties hold 71,595 value leads; the top 33 hold half
of them. Reading those 33 is worth more than the remaining 207 combined.

WHAT A COUNTY NEEDS TO LEAVE THIS QUEUE: a `lot_size_rules` entry in
county_rules.yaml with a value, the water strategies it applies to, and
provenance carrying the primary source URL and the date it was read. Until then
the engine gives that county a state-law CEILING and the words DO NOT BID, which
is the correct behaviour and not a placeholder to be filled with a guess.
"""

from __future__ import annotations
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from landspec import load                                          # noqa: E402


def gcd_of(county: str, cad_dir: str) -> str | None:
    """The district covering most of a county, from the overlay pass."""
    p = os.path.join(cad_dir, f"{county}.json")
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    tally: dict[str, int] = {}
    for r in d.values():
        if isinstance(r, dict):
            g = r.get("parcel.gcd")
            if g:
                tally[g] = tally.get(g, 0) + 1
    if not tally:
        return None
    best = max(tally, key=lambda k: tally[k])
    return "NONE" if best == "NONE" else best


def build(cad_dir: str) -> list[dict]:
    spec = load(os.path.join(ROOT, "county_rules.yaml"))
    verified = {c["name"] for c in spec["counties"]}
    man = os.path.join(ROOT, "platform", "app", "leads.json")
    with open(man, encoding="utf-8") as fh:
        entries = json.load(fh)
    rows = []
    for e in entries:
        if e.get("strategy") != "value_leads":
            continue
        name = e["county"]
        if name in verified:
            continue
        rows.append({"county": name, "leads": e["count"]})
    rows.sort(key=lambda r: -r["leads"])
    tot = sum(r["leads"] for r in rows) or 1
    cum = 0
    for i, r in enumerate(rows, 1):
        cum += r["leads"]
        r["rank"] = i
        r["cum_pct"] = cum / tot
        r["gcd"] = gcd_of(r["county"], cad_dir)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", action="store_true", help="emit markdown")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()
    rows = build(args.cad_dir)
    tot = sum(r["leads"] for r in rows)
    half = next((r["rank"] for r in rows if r["cum_pct"] >= 0.5), len(rows))

    if not args.md:
        print(f"{len(rows)} provisional counties, {tot:,} value leads")
        print(f"the top {half} hold half of them\n")
        print(f"{'#':>4} {'county':<16}{'leads':>8}{'cum':>7}  groundwater district")
        for r in rows[:args.top]:
            print(f"{r['rank']:>4} {r['county']:<16}{r['leads']:>8,}{r['cum_pct']:>7.0%}  "
                  f"{(r['gcd'] or 'overlay not run')[:44]}")
        return

    print("# Ordinance research queue\n")
    print(f"**{len(rows)} counties** score on statutory floors only, holding "
          f"**{tot:,} value leads** — 87% of the statewide total. "
          f"The top **{half}** hold half of them.\n")
    print("Each needs one thing: a `lot_size_rules` entry in `county_rules.yaml` "
          "with a value, the water strategies it binds, and provenance carrying "
          "the primary source URL and the date it was read.\n")
    print("There is no bulk source. Municode carries 337 Texas clients and zero "
          "counties; American Legal and eCode360 refuse automated access; county "
          "domains rot and search returns superseded editions. This is document "
          "research, and the only lever is order.\n")
    print("| # | county | leads | cumulative | groundwater district |")
    print("|--:|---|--:|--:|---|")
    for r in rows[:args.top]:
        print(f"| {r['rank']} | {r['county']} | {r['leads']:,} | {r['cum_pct']:.0%} | "
              f"{r['gcd'] or '_overlay not run_'} |")
    if len(rows) > args.top:
        print(f"\n_...and {len(rows)-args.top} more, holding "
              f"{sum(r['leads'] for r in rows[args.top:]):,} leads._")


if __name__ == "__main__":
    main()
