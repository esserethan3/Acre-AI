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
import argparse, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from landspec import load                                          # noqa: E402
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import cadio                                                       # noqa: E402


def gcd_of(county: str, cad_dir: str, cache: dict | None = None) -> str | None:
    """The district covering most of a county, from the overlay pass.

    CACHED, because this used to walk every parcel in every provisional county
    to answer it — 237 files, several of them hundreds of megabytes, and the
    doc took eight minutes to regenerate. A doc that slow gets regenerated
    rarely, which is how it ends up listing counties that were encoded hours
    ago. The cache is keyed on the county file's (mtime, size), so a county
    the overlay pass has since touched is recomputed and every other one is
    free.
    """
    p = os.path.join(cad_dir, f"{county}.json")
    try:
        st = os.stat(p)
        key = f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return None
    if cache is not None and cache.get(county, {}).get("key") == key:
        return cache[county]["gcd"]
    try:
        d = cadio.load(p)                      # plain or gzipped at rest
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
    out = "NONE" if best == "NONE" else best
    if cache is not None:
        cache[county] = {"key": key, "gcd": out}
    return out


def blocked(cad_dir: str) -> dict:
    """Counties whose primary document this environment cannot reach.

    Kept because a failed attempt is worth as much as a successful one to
    whoever picks the county up next: it says which URL to try, what the
    secondary sources claim, and what would settle it. Losing that turns every
    retry into the same five wasted searches.
    """
    p = os.path.join(cad_dir, ".research_blocked.json")
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def ossf_agents(cad_dir: str) -> dict:
    """Which counties hold their own TCEQ-approved septic order.

    Written by bulk/ossf_agents.py from the state's own authorized-agent
    register. Absent file means the pass has not run; every county then reads
    as unknown rather than as "no order", because those are different claims.
    """
    p = os.path.join(cad_dir, ".ossf_agents.json")
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def septic_col(county: str, aa: dict) -> str:
    """One cell: where this county's septic rule can legally come from.

    FOUR values, because "the county holds no order" and "no order exists"
    are different claims and this returned the second for both. An authorized
    agent need not be the county: river authorities and cities hold orders
    too, and those orders bind the same ground.

    Angelina is the case that found it. The county is not an agent, so this
    printed "30 TAC only" — settling the septic question in the negative. In
    fact the Angelina & Neches River Authority is the agent for the WHOLE
    county and holds a TCEQ order approved 2021-11-09 whose Section 10 adopts
    rules expressly "more stringent" than ch. 285, including the abolition of
    the ten-acre permit exemption. Nine counties carried that same wrong cell:
    Angelina, Jasper, Sabine and San Augustine (ANRA), Newton (Sabine River
    Authority), Stephens (Brazos River Authority), Donley (Greenbelt MIWA),
    Starr (City of Roma) and Tyler (City of Ivanhoe).

    The four values:
      "own order"    the county itself is an authorized agent. An order
                     exists and MIGHT raise the floor — most adopt TCEQ's
                     model order verbatim and raise nothing, so this is a
                     possibility, not a finding.
      "<body> order" some other authorized agent holds one. Same possibility,
                     and the body is named because its coverage varies: ANRA
                     covers two whole counties, the City of Roma covers a city.
      "30 TAC only"  NO agent of any kind is listed, which settles it: 285.4's
                     half-acre and one-acre figures are the operative law and
                     the only way left to raise a lot-size floor there is the
                     county's ch. 232 subdivision regulations.
      "?"            the register pass has not run or errored for this county.
    """
    v = aa.get(county)
    if not v or "error" in v:
        return "?"
    if v.get("county_is_agent"):
        return "own order"
    agents = v.get("agents") or []
    if agents:
        # Name the body. "AUTHORIZED AGENT" and its billing suffix are noise
        # in a table cell; the identity is the part that has to survive.
        who = re.sub(r"\s+AUTHORIZED AGENT.*$", "", agents[0].get("agent", ""),
                     flags=re.I).strip().title()
        return f"{who or 'other agent'} order"
    return "30 TAC only"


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
    cpath = os.path.join(cad_dir, ".research_queue_gcd.json")
    try:
        with open(cpath, encoding="utf-8") as fh:
            gcache = json.load(fh)
    except (OSError, json.JSONDecodeError):
        gcache = {}
    aa = ossf_agents(cad_dir)
    for i, r in enumerate(rows, 1):
        cum += r["leads"]
        r["rank"] = i
        r["cum_pct"] = cum / tot
        r["gcd"] = gcd_of(r["county"], cad_dir, gcache)
        r["septic"] = septic_col(r["county"], aa)
    try:
        with open(cpath, "w", encoding="utf-8") as fh:
            json.dump(gcache, fh)
    except OSError:
        pass                                    # a cache that cannot be written
    return rows                                 # is a slow run, not a wrong one


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", action="store_true", help="emit markdown")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()
    rows = build(args.cad_dir)
    tot = sum(r["leads"] for r in rows)
    half = next((r["rank"] for r in rows if r["cum_pct"] >= 0.5), len(rows))

    blk = blocked(args.cad_dir)
    if not args.md:
        print(f"{len(rows)} provisional counties, {tot:,} value leads")
        print(f"the top {half} hold half of them\n")
        n_own = sum(1 for r in rows if r["septic"] == "own order")
        n_other = sum(1 for r in rows if r["septic"].endswith(" order")
                      and r["septic"] != "own order")
        n_state = sum(1 for r in rows if r["septic"] == "30 TAC only")
        if n_own or n_state:
            print(f"septic: {n_own} hold their own TCEQ-approved order, "
                  f"{n_other} are covered by another agent's order, "
                  f"{n_state} are 30 TAC only\n")
        print(f"{'#':>4} {'county':<16}{'leads':>8}{'cum':>7}  {'septic':<26}"
              f"groundwater district")
        for r in rows[:args.top]:
            mark = " [BLOCKED]" if r["county"] in blk else ""
            # Truncate rather than let it run: a named river authority is much
            # longer than "own order", and at the old width of 12 it ate the
            # space before the district column and welded the two together.
            sep = r["septic"] if len(r["septic"]) <= 25 else r["septic"][:24] + "\u2026"
            print(f"{r['rank']:>4} {r['county']:<16}{r['leads']:>8,}{r['cum_pct']:>7.0%}  "
                  f"{sep:<26}{(r['gcd'] or 'overlay not run')[:30]}{mark}")
        if blk:
            print(f"\n{len(blk)} county(ies) whose primary document this "
                  f"environment cannot reach — they need a normal browser:")
            for k, v in sorted(blk.items()):
                print(f"  {k:<16}{v.get('leads', 0):>6,} leads  {v['why'][:66]}")
                if v.get("wayback"):
                    print(f"  {'':<16}{'':>6}  archived: {v['wayback'][:88]}")
        return

    print("# Ordinance research queue\n")
    print(f"**{len(rows)} counties** score on statutory floors only, holding "
          f"**{tot:,} value leads** — 87% of the statewide total. "
          f"The top **{half}** hold half of them.\n")
    print("Each needs one thing: a `lot_size_rules` entry in `county_rules.yaml` "
          "with a value, the water strategies it binds, and provenance carrying "
          "the primary source URL and the date it was read.\n")
    print("There is no bulk source for the NUMBER. Municode carries 337 Texas "
          "clients and zero counties; American Legal and eCode360 refuse "
          "automated access; county domains rot and search returns superseded "
          "editions. This is document research, and the only lever is order.\n")
    n_own = sum(1 for r in rows if r["septic"] == "own order")
    n_other = sum(1 for r in rows if r["septic"].endswith(" order")
                  and r["septic"] != "own order")
    n_state = sum(1 for r in rows if r["septic"] == "30 TAC only")
    if n_own or n_state:
        print("There **is** a bulk source for a narrower question: whether a "
              "county has any local septic instrument at all. 30 TAC 285.10 "
              "makes a county an OSSF *authorized agent* only after TCEQ "
              "approves its order, and TCEQ publishes the register. Of the "
              f"counties below, **{n_own}** hold their own approved order, "
              f"**{n_other}** sit under another authorized agent's order (a "
              f"river authority or a city — named in the cell), and "
              f"**{n_state}** have no order of any kind.\n")
        print("Read the column carefully, because the two values do not carry "
              "equal weight. **30 TAC only** settles the septic question: no "
              "local instrument exists, so 285.4's half-acre and one-acre "
              "figures are the operative law, and the only way left to raise a "
              "lot-size floor there is the county's ch. 232 subdivision "
              "regulations. **Own order** settles nothing — TCEQ publishes a "
              "model order precisely so a county can adopt Chapter 285 "
              "verbatim, and most do. It marks a county where a stricter rule "
              "*can* live, not one where it does.\n")
        print("Parker is the caution. Parker is an authorized agent, but its "
              "one-acre floor is written in its **subdivision regulations**, "
              "not its septic order — so agent status did not even predict "
              "which document to read, only that a deviation was plausible.\n")
    print("> **Name collisions cost more than a wasted search.** Harris, "
          "Cherokee, Cameron, Montgomery and Jasper are all also counties in "
          "Georgia, North Carolina or elsewhere, and general search puts those "
          "results first — Cherokee County GA even publishes an OSSF lot-size "
          "table that looks exactly like what this queue wants. Confirm the "
          "host is a Texas county domain before reading a number off a page.\n")
    print("| # | county | leads | cumulative | septic rule can come from | "
          "groundwater district |")
    print("|--:|---|--:|--:|---|---|")
    for r in rows[:args.top]:
        mark = " **[blocked]**" if r["county"] in blk else ""
        sep = {"own order": "own order", "30 TAC only": "**30 TAC only**",
               "?": "_not checked_"}.get(r["septic"], r["septic"])
        print(f"| {r['rank']} | {r['county']}{mark} | {r['leads']:,} | "
              f"{r['cum_pct']:.0%} | {sep} | "
              f"{r['gcd'] or '_overlay not run_'} |")
    if blk:
        print("\n## Blocked — need a normal browser\n")
        n_wb = sum(1 for v in blk.values() if v.get("wayback"))
        if n_wb:
            print(f"**{n_wb} of these have an archived copy.** The Wayback "
                  f"availability API answers from here but its content endpoint "
                  f"returns 403, so the snapshot URLs are recorded rather than "
                  f"read — open them in a browser and the document is right "
                  f"there, no hunting.\n")
        for k, v in sorted(blk.items()):
            print(f"- **{k}** ({v.get('leads', 0):,} leads) — {v['why']}. "
                  f"_Next:_ {v['next']}")
            if v.get("wayback"):
                note = f" — {v['wayback_note']}" if v.get("wayback_note") else ""
                print(f"  - _Archived copy:_ {v['wayback']}{note}")
    if len(rows) > args.top:
        print(f"\n_...and {len(rows)-args.top} more, holding "
              f"{sum(r['leads'] for r in rows[args.top:]):,} leads._")


if __name__ == "__main__":
    main()
