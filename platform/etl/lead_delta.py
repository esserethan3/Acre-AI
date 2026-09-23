#!/usr/bin/env python3
"""
lead_delta — what changed since the last run: new leads, gone leads, moves.

    python3 platform/etl/lead_delta.py            # compare + record
    python3 platform/etl/lead_delta.py --dry-run  # compare, record nothing

A standing list of 18,000 leads is a database. What a subscriber actually
works is the DELTA — the parcels that entered the list since they last
looked, the ones that left, and the ones whose discount moved materially.
This reads the exported leads_*.geojson (same source of truth as the map
and the digest), diffs it against the previous snapshot, and writes:

    cad_local/delta.md          the readable change report
    cad_local/lead_history.json the new snapshot (APN -> discount)

HONESTY ABOUT THE FIRST RUN. With no prior snapshot there is no delta, and
calling 18,000 standing leads "new this week" would be a lie a buyer would
catch the first time they looked. The first run says "baseline recorded, no
comparison possible" and records the snapshot for next time.

A lead can leave the list for three different reasons — it was bought, the
county reassessed it, or OUR OWN filters changed — and this pass cannot tell
them apart. The report says so rather than implying every departure was a
sale. Both outputs are gitignored: derived from licensed rows like the rest.
"""

from __future__ import annotations
import argparse, json, os
from datetime import date

import leadfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.path.join(ROOT, "platform", "app")
HIST = os.path.join(ROOT, "cad_local", "lead_history.json")
OUT = os.path.join(ROOT, "cad_local", "delta.md")
MOVE_MIN = 5.0          # discount points; below this is assessment noise


def diff_leads(prev: dict, cur: dict) -> dict:
    """prev/cur are {apn: discount}. Pure; unit-tested in test_etl."""
    pk, ck = set(prev), set(cur)
    moved = []
    for apn in pk & ck:
        d = round(cur[apn] - prev[apn], 1)
        if abs(d) >= MOVE_MIN:
            moved.append({"apn": apn, "from": prev[apn], "to": cur[apn], "delta": d})
    moved.sort(key=lambda m: -abs(m["delta"]))
    return {
        "new": sorted(ck - pk, key=lambda a: -cur[a]),
        "gone": sorted(pk - ck, key=lambda a: -prev[a]),
        "moved": moved,
    }


def current_leads() -> dict[str, dict]:
    """{county: {apn: discount}} straight off the exported map layers."""
    out = {}
    for src in leadfile.paths(APP):                 # either export format, one file per dataset
        county = leadfile.key_of(src)[len("leads_"):].title()
        feats = leadfile.load(src)["features"]
        out[county] = {f["properties"]["apn"]: f["properties"]["score"]
                       for f in feats if f["properties"].get("vet") != "BLOCKED"}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cur = current_leads()
    if not cur:
        raise SystemExit("no app/leads_*.geojson[.gz] — run refresh_leads.sh first")
    hist = {}
    if os.path.exists(HIST):
        with open(HIST, encoding="utf-8") as fh:
            hist = json.load(fh)
    prev_date = hist.get("_as_of")
    prev = hist.get("counties", {})

    lines = [f"# Lead changes — {date.today().isoformat()}\n"]
    if not prev:
        lines.append("\n**Baseline recorded.** No previous snapshot existed, so there "
                     "is no comparison to make — a standing list is not a list of new "
                     "finds. The next run reports real changes against today.\n")
        totals = (0, 0, 0)
    else:
        lines.append(f"\nAgainst the snapshot of **{prev_date}**. A lead leaves this "
                     "list because it sold, because the county reassessed it, or "
                     "because our own filters changed — this pass cannot tell those "
                     "apart, so \"gone\" means gone from the list, not sold.\n")
        n = g = m = 0
        for county in sorted(cur):
            d = diff_leads(prev.get(county, {}), cur[county])
            if not (d["new"] or d["gone"] or d["moved"]):
                continue
            n += len(d["new"]); g += len(d["gone"]); m += len(d["moved"])
            lines.append(f"\n## {county} — +{len(d['new'])} new, "
                         f"−{len(d['gone'])} gone, {len(d['moved'])} moved\n")
            if d["new"]:
                lines.append("\n**New this run** (deepest discount first)\n")
                for apn in d["new"][:20]:
                    lines.append(f"- `{apn}` — {cur[county][apn]:g}% under neighborhood")
                if len(d["new"]) > 20:
                    lines.append(f"- … and {len(d['new']) - 20} more")
                lines.append("")
            if d["moved"]:
                lines.append(f"\n**Discount moved ≥{MOVE_MIN:g} points**\n")
                for mv in d["moved"][:10]:
                    lines.append(f"- `{mv['apn']}` — {mv['from']:g}% → {mv['to']:g}% "
                                 f"({mv['delta']:+g})")
                lines.append("")
            if d["gone"]:
                lines.append(f"\n**Left the list**: {len(d['gone'])} "
                             f"(e.g. `{'`, `'.join(d['gone'][:5])}`)\n")
        totals = (n, g, m)
        if not (n or g or m):
            lines.append("\nNothing changed in any county since the last snapshot.\n")

    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    if not args.dry_run:
        with open(HIST, "w", encoding="utf-8") as fh:
            json.dump({"_as_of": date.today().isoformat(),
                       "_note": "APN -> discount, gate-clear leads only; "
                                "derived from StratMap rows — do not redistribute",
                       "counties": cur}, fh)
    scope = "would record" if args.dry_run else "recorded"
    print(f"delta: +{totals[0]} new, -{totals[1]} gone, {totals[2]} moved "
          f"across {len(cur)} counties -> {os.path.basename(OUT)} "
          f"({scope} {sum(len(v) for v in cur.values()):,} leads)")


if __name__ == "__main__":
    main()
