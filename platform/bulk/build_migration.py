#!/usr/bin/env python3
"""
build_migration — who moved into and out of every Texas county, and the money
that moved with them.

    python3 platform/bulk/build_migration.py            # the latest year the IRS has posted
    python3 platform/bulk/build_migration.py --year 2223

    data/migration/migration.json   one record per Texas county — committed, it
                                    is a few hundred kilobytes of counts

The IRS builds this by matching the address on a return against the address on
the year before's return. A household that moved shows up twice: once as an
outflow from where it left and once as an inflow to where it arrived, carrying
its adjusted gross income with it. It is the only free source that says not
just how many people moved but how much income moved, and unlike the Census
estimates it is a count of filings rather than a model.

Per county:

    in_households / out_households / net_households      returns (n1)
    in_people / out_people / net_people                  exemptions (n2), which
                                                         is the IRS's stand-in
                                                         for people on a return
    in_agi / out_agi / net_agi                           dollars, converted from
                                                         the file's thousands
    agi_per_household_in / _out                          what the arrivals earn
                                                         against what the leavers
                                                         earned — the number that
                                                         says whether a county is
                                                         trading up or down
    top_origins / top_destinations                       the five counties that
                                                         sent or took the most
                                                         households, each with
                                                         its own figures
    suppressed_in / suppressed_out                       flows the IRS withheld

WHAT IT CANNOT SAY. The IRS suppresses any county pair below about ten returns
to protect the filers, and marks those rows -1. Those flows are counted here,
not silently read as zero: a rural county's true inflow is its stated inflow
plus some unknown part of its suppressed pairs. The county totals the IRS
publishes are computed before suppression, so `in_households` is right even
where the pair list is thin — it is only the origin list that is incomplete.

Nor is it current. The 2022-2023 file compares returns filed in 2023 against
2022, and was published in 2025. It says where people went, not where they are
going.

Source: IRS Statistics of Income, county-to-county migration. Public domain.
"""
from __future__ import annotations
import argparse, csv, io, json, os, sys, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_tx_map import FIPS_NAME                                 # noqa: E402

OUT = os.path.join(ROOT, "data", "migration")
PUB = "https://www.irs.gov/pub/irs-soi/"
TX = "48"
TOP = 5
# the pseudo-counties the file uses for its own totals; a real county pair has a
# state fips at or below 56
TOTAL_US_FOREIGN = ("96", "000")
AGG_STATE = {"96", "97", "98", "57", "58", "59"}


def _fetch(name: str) -> list:
    req = urllib.request.Request(PUB + name, headers={"User-Agent": "Mozilla/5.0 (acre-migration)"})
    with urllib.request.urlopen(req, timeout=180) as fh:
        raw = fh.read().decode("utf-8-sig", "replace")
    return list(csv.DictReader(io.StringIO(raw)))


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _side(rows: list, self_state: str, self_county: str, other_state: str, other_county: str,
          name_col: str) -> dict:
    """One direction for every Texas county: the published total, the named
    county pairs, and how many pairs the IRS withheld."""
    out: dict = {}
    for r in rows:
        if (r.get(self_state) or "").strip() != TX:
            continue
        cfips = (r.get(self_county) or "").strip().zfill(3)
        name = FIPS_NAME.get(TX + cfips)
        if not name:
            continue
        rec = out.setdefault(name, {"total": None, "pairs": [], "suppressed": 0})
        o_state = (r.get(other_state) or "").strip()
        o_county = (r.get(other_county) or "").strip().zfill(3)
        n1, n2, agi = _int(r.get("n1")), _int(r.get("n2")), _int(r.get("agi"))
        if (o_state, o_county) == TOTAL_US_FOREIGN:
            rec["total"] = {"households": n1, "people": n2, "agi": (agi * 1000) if agi is not None else None}
            continue
        if o_state in AGG_STATE:            # the file's own regional roll-ups, not a county
            continue
        if n1 is None or n1 < 0:            # withheld to protect fewer than ~10 filers
            rec["suppressed"] += 1
            continue
        rec["pairs"].append({"county": (r.get(name_col) or "").strip(),
                             "state": (r.get(other_state.replace("fips", "")) or "").strip() or None,
                             "households": n1, "people": n2,
                             "agi": (agi * 1000) if agi is not None else None})
    for rec in out.values():
        rec["pairs"].sort(key=lambda p: -p["households"])
    return out


def build(year: str = "2223") -> dict:
    print(f"  IRS county migration {year} …")
    inflow = _fetch(f"countyinflow{year}.csv")
    outflow = _fetch(f"countyoutflow{year}.csv")
    print(f"  inflow {len(inflow):,} rows, outflow {len(outflow):,} rows")
    ins = _side(inflow, "y2_statefips", "y2_countyfips", "y1_statefips", "y1_countyfips", "y1_countyname")
    outs = _side(outflow, "y1_statefips", "y1_countyfips", "y2_statefips", "y2_countyfips", "y2_countyname")
    counties: dict = {}
    for name in sorted(set(ins) | set(outs)):
        i, o = ins.get(name, {}), outs.get(name, {})
        it, ot = i.get("total") or {}, o.get("total") or {}
        rec = {"in_households": it.get("households"), "out_households": ot.get("households"),
               "in_people": it.get("people"), "out_people": ot.get("people"),
               "in_agi": it.get("agi"), "out_agi": ot.get("agi"),
               "top_origins": (i.get("pairs") or [])[:TOP], "top_destinations": (o.get("pairs") or [])[:TOP],
               "suppressed_in": i.get("suppressed", 0), "suppressed_out": o.get("suppressed", 0)}
        for k in ("households", "people", "agi"):
            a, b = rec[f"in_{k}"], rec[f"out_{k}"]
            rec[f"net_{k}"] = (a - b) if (a is not None and b is not None) else None
        for side in ("in", "out"):
            agi, hh = rec[f"{side}_agi"], rec[f"{side}_households"]
            rec[f"agi_per_household_{side}"] = round(agi / hh) if (agi and hh) else None
        counties[name] = rec
    doc = {"year": f"20{year[:2]}-20{year[2:]}", "counties": counties, "built": date.today().isoformat(),
           "source": "IRS Statistics of Income, county-to-county migration "
                     f"(countyinflow{year}.csv / countyoutflow{year}.csv) — public domain",
           "source_url": PUB + f"countyinflow{year}.csv",
           "note": "Households are returns (n1) and people are exemptions (n2), the IRS's stand-in for the people a "
                   "return covers. AGI is converted from the file's thousands to dollars. The county totals are the "
                   "IRS's own and are computed before suppression, so they are complete; the origin and destination "
                   "lists are not, because any county pair below about ten returns is withheld and is counted in "
                   "suppressed_in / suppressed_out rather than read as zero. The file compares one filing year "
                   "against the one before and is published two years later: it says where people went, not where "
                   "they are going."}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "migration.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    print(f"  migration.json  {len(counties)} Texas counties  {os.path.getsize(path)/1024:.0f} KB")
    return doc


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", default="2223", help="the IRS file's year pair, e.g. 2223 for 2022-2023")
    a = ap.parse_args()
    d = build(a.year)
    top = sorted(d["counties"].items(), key=lambda kv: -(kv[1]["net_households"] or -1 << 40))[:8]
    print(f"\n  {d['year']}: the counties that gained the most households")
    for name, r in top:
        print(f"    {name:<14} {r['net_households']:>+7,} households  {r['net_people']:>+8,} people  "
              f"${(r['net_agi'] or 0)/1e6:>+9,.0f}M")


if __name__ == "__main__":
    main()
