"""RRC's county view of production, statewide: the counties each oil lease's and gas well's wells are in, a lease in
more than one county split by county as RRC estimates it, and each county's months → data/oil/counties/.

    python3 platform/bulk/build_oil_counties.py        # from the held dump, after build_oil_production.py

WHY. A lease is reported whole, and the production store keeps it whole, filed under the county most of its wells are
in. Some leases have wells in two counties or more. RRC's dump carries a county table for them, and its manual is plain
about what the table is: production "aggregated by lease and county in which the wells are located. This is an
estimate only based on allowables and potentials." So a lease's months are a report, and its split between counties
is RRC's estimate. This store keeps the two apart: it never changes a lease's total, and everything it says about a
county's share is labelled the estimate it is.

WHAT IS KEPT.
  entities.json.gz   for every entity in the county table, the county or counties RRC puts it in
  split.json.gz      for an entity in more than one county: each county's oil, gas, condensate and casinghead gas by
                     calendar year, as the county table has them
  months.json.gz     each county's months since January 1993, from RRC's own table by county (OG_COUNTY_CYCLE)
  meta.json          the counts, RRC's county list, and the checks below

No name is read: each line of the county table is cut short of its name columns (the lease's, the operator's and the
field's, and the county's, which the dump's own county list gives by number). No operator or field number is kept.

HELD TO THE OTHER TABLES, on every build, the counts in meta.json:
  - each entity's four totals over all its counties against the same entity's totals in the production store, which
    is read from the lease table: a split must add up to the lease. One that does not is listed with what it is short
    by, and counted apart where that is exactly the figures the lease table carries on months it flags not filed;
  - the entities one table holds and the other does not, and whether any of them has a volume;
  - each county's months summed here from the county table's rows against RRC's own table by county;
  - each entity's county here against the county the production store files it under, which is read from its wells'
    API numbers.
A difference is counted and the first of each kind listed by key; none is settled by taking one figure.

Nothing here goes to the network.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import zipfile
from array import array
from collections import Counter
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import storeio                                                              # noqa: E402
from build_oil_production import PDQ, ROOT, _members, _note, _read, _write, key_of, month_index, month_str  # noqa: E402

PRODUCTION = os.path.join(ROOT, "data", "oil", "production")
OUT = os.path.join(ROOT, "data", "oil", "counties")
VERSION = "oil-counties-1"
CL = "OG_COUNTY_LEASE_CYCLE_DATA_TABLE.dsv"
CC = "OG_COUNTY_CYCLE_DATA_TABLE.dsv"
GC = "GP_COUNTY_DATA_TABLE.dsv"
NAMES = ("DISTRICT_NAME", "LEASE_NAME", "OPERATOR_NAME", "FIELD_NAME", "COUNTY_NAME")     # never split out of a line
STREAMS = ("oil", "gas", "cnd", "csg")
CL_COLS = ("CNTY_LSE_OIL_PROD_VOL", "CNTY_LSE_GAS_PROD_VOL", "CNTY_LSE_COND_PROD_VOL", "CNTY_LSE_CSGD_PROD_VOL")
CC_COLS = ("CNTY_OIL_PROD_VOL", "CNTY_GAS_PROD_VOL", "CNTY_COND_PROD_VOL", "CNTY_CSGD_PROD_VOL")
OF = {"O": ("oil", "csg"), "G": ("gas", "cnd")}                              # the streams an entity of each kind reports
Y0 = 1993
ESTIMATE = ("RRC's manual for the dump, of the county table: production \"aggregated by lease and county in which the "
            "wells are located. This is an estimate only based on allowables and potentials.\"")


def county_list(z: zipfile.ZipFile) -> dict[str, dict]:
    """{RRC's county number: {"name", "fips", "onshore"}} from the dump's own county table: 254 counties, whose numbers
    are their FIPS codes, and the offshore areas RRC numbers beside them. A name is the name of a place and is kept as
    the list prints it; the offshore areas have no other label. For an offshore area the list's FIPS column repeats
    RRC's own number, which is no FIPS code, so none is kept for it."""
    it = _members(z, GC)
    ix = {h: i for i, h in enumerate(next(it))}
    out: dict[str, dict] = {}
    for line in it:
        f = line.rstrip("\r\n").split("}")
        if len(f) < len(ix) or not f[ix["COUNTY_NO"]].strip():
            continue
        on = f[ix["ON_SHORE_FLAG"]].strip() or None
        out[f[ix["COUNTY_NO"]].strip()] = {"name": f[ix["COUNTY_NAME"]].strip(),
                                           "fips": (f[ix["COUNTY_FIPS_CODE"]].strip() or None) if on == "Y" else None,
                                           "onshore": on}
    return out


def read_county_lease(z: zipfile.ZipFile, last: int, counts: Counter, log=print) -> tuple[dict, dict]:
    """One pass over the county table of leases. Returns ({(entity key, county): its four streams by calendar year, an
    array of years x 4 from Y0}, {county: its four streams by month, an array of months x 4 from January Y0}). A row
    past the production store's latest month is the reporting cycle's coming month and is dropped."""
    it = _members(z, CL)
    hdr = next(it)
    ix = {h: i for i, h in enumerate(hdr)}
    first_name = min(ix[n] for n in NAMES)
    need = [ix["OIL_GAS_CODE"], ix["DISTRICT_NO"], ix["LEASE_NO"], ix["COUNTY_NO"], ix["CYCLE_YEAR_MONTH"]] + [ix[c] for c in CL_COLS]
    if max(need) >= first_name:
        raise SystemExit(f"REFUSING: {CL}: a column this reads sits among the name columns; the table's layout moved")
    io_, idist, ilease, icty, iym = need[:5]
    ivol = need[5:]
    m0 = Y0 * 12
    ny, nm = last // 12 - Y0 + 1, last - m0 + 1
    by_ec: dict[tuple[str, str], array] = {}
    by_cm: dict[str, array] = {}
    zero_y, zero_m = array("q", bytes(8 * 4 * ny)), array("q", bytes(8 * 4 * nm))
    for line in it:
        f = line.split("}", first_name)
        counts["rows"] += 1
        if len(f) <= first_name:
            counts["rows_not_read"] += 1
            continue
        k = key_of(f[io_], f[idist], f[ilease])
        ym, cty = f[iym].strip(), f[icty].strip()
        if k is None or len(ym) != 6 or not ym.isdigit() or not (len(cty) == 3 and cty.isdigit()):
            counts["rows_without_a_key_month_or_county"] += 1
            continue
        m = month_index(ym)
        if m > last:
            counts["rows_past_the_latest_month"] += 1
            continue
        if m < m0:
            counts["rows_before_1993"] += 1
            continue
        a = by_ec.get((k, cty))
        if a is None:
            a = by_ec[(k, cty)] = array("q", zero_y)
        c = by_cm.get(cty)
        if c is None:
            c = by_cm[cty] = array("q", zero_m)
        y4, m4 = 4 * (m // 12 - Y0), 4 * (m - m0)
        for n, i in enumerate(ivol):
            v = f[i].strip()
            if v and v != "0":
                try:
                    x = int(v)
                except ValueError:
                    counts["volumes_not_a_number"] += 1
                    continue
                a[y4 + n] += x
                c[m4 + n] += x
        if counts["rows"] % 10_000_000 == 0:
            log(f"    {counts['rows']:,} rows, {len(by_ec):,} entity-counties")
    return by_ec, by_cm


def read_county_cycle(z: zipfile.ZipFile, last: int, counts: Counter) -> dict[str, array]:
    """{county: its four streams by month} from RRC's own table by county, oil-lease rows and gas-well rows added."""
    it = _members(z, CC)
    hdr = next(it)
    ix = {h: i for i, h in enumerate(hdr)}
    for c in ("COUNTY_NO", "CYCLE_YEAR_MONTH", *CC_COLS):
        if c not in ix:
            raise SystemExit(f"REFUSING: {CC}: no column {c}")
    m0 = Y0 * 12
    nm = last - m0 + 1
    out: dict[str, array] = {}
    for line in it:
        f = line.rstrip("\r\n").split("}")
        if len(f) < len(hdr):
            counts["county_table_rows_not_read"] += 1
            continue
        cty, ym = f[ix["COUNTY_NO"]].strip(), f[ix["CYCLE_YEAR_MONTH"]].strip()
        if not (len(cty) == 3 and cty.isdigit() and len(ym) == 6 and ym.isdigit()):
            counts["county_table_rows_not_read"] += 1
            continue
        m = month_index(ym)
        if m > last or m < m0:
            continue
        a = out.get(cty)
        if a is None:
            a = out[cty] = array("q", bytes(8 * 4 * nm))
        for n, col in enumerate(CC_COLS):
            v = f[ix[col]].strip()
            if v and v.lstrip("-").isdigit():
                a[4 * (m - m0) + n] += int(v)
    return out


def production_totals(production: str, last: int) -> tuple[dict[str, list[int]], dict[str, str], dict[str, list[int]]]:
    """({entity: its four all-time totals in the production store, through the latest month}, {entity: the county it
    is filed under}, {entity: the part of those totals that sits on months flagged not filed, for the entities with
    any}), the store read a county file at a time."""
    home = {k: v["cc"] for k, v in _read(os.path.join(production, "index.json.gz"))["entities"].items()}
    tot: dict[str, list[int]] = {}
    unfiled: dict[str, list[int]] = {}

    def add(k: str, rec: dict) -> None:
        t = tot.setdefault(k, [0, 0, 0, 0])
        flags = rec.get("f") or ""
        for n, s in enumerate(STREAMS):
            arr = rec.get(s)
            if arr:
                t[n] += sum(x for x in arr if x)
                if "N" in flags:
                    x = sum(v for v, fl in zip(arr, flags) if v and fl == "N")
                    if x:
                        unfiled.setdefault(k, [0, 0, 0, 0])[n] += x

    closed = os.path.join(production, "closed")
    for name in sorted(os.listdir(closed)):
        for k, rec in _read(os.path.join(closed, name))["entities"].items():
            add(k, rec)
    for k, rec in _read(os.path.join(production, "recent.json.gz"))["entities"].items():
        add(k, rec)
    for k, d in revision_deltas(production).items():          # the closed files hold a month as first taken
        t = tot.setdefault(k, [0, 0, 0, 0])
        for n in range(4):
            t[n] += d[n]
    for k, d in revision_deltas(production, flag="N").items():
        u = unfiled.setdefault(k, [0, 0, 0, 0])
        for n in range(4):
            u[n] += d[n]
    return tot, home, {k: u for k, u in unfiled.items() if any(u)}


def revision_deltas(production: str, flag: str | None = None) -> dict[str, list[int]]:
    """{entity: what the production store's logged revisions add to its four totals}: for each closed month a later dump
    changed, the figure that is less the figure the closed file holds, as oilproduction applies them on read. With a
    flag, only the figures on a month of that flag count on either side: what the revisions add to the entity's total
    over its months so flagged."""
    p = os.path.join(production, "revisions.json")
    if not os.path.exists(p):
        return {}
    first: dict[tuple[str, str], list] = {}
    final: dict[tuple[str, str], list] = {}
    for r in json.load(open(p, encoding="utf-8")).get("refreshes") or []:
        if r.get("reclosed_through"):                                # the rewrite took them into the closed files
            for km in [km for km in final if km[1] <= r["reclosed_through"]]:
                del final[km], first[km]
        for k, m, was, now in r.get("changes") or []:
            first.setdefault((k, m), was)
            final[(k, m)] = now
    out: dict[str, list[int]] = {}
    for (k, _m), now in final.items():
        was = first[(k, _m)]
        d = out.setdefault(k, [0, 0, 0, 0])
        for n in range(4):
            d[n] += (((now[n + 1] or 0) if len(now) > 1 and flag in (None, now[0]) else 0)
                     - ((was[n + 1] or 0) if len(was) > 1 and flag in (None, was[0]) else 0))
    return out


def build(pdq: str = PDQ, out: str = OUT, production: str = PRODUCTION, log=print) -> dict:
    note = _note(pdq)
    listed = (note.get("listed_modified") or "")[:10] or None
    pm = json.load(open(os.path.join(production, "meta.json"), encoding="utf-8")) if os.path.exists(
        os.path.join(production, "meta.json")) else None
    if pm is None:
        raise SystemExit("REFUSING: no production store; build_oil_production.py first")
    if pm.get("published") != listed:
        raise SystemExit(f"REFUSING: the production store is of the dump listed {pm.get('published')}, this dump {listed}; "
                         "build_oil_production.py first")
    last = month_index(pm["latest_month"].replace("-", ""))
    counts: Counter = Counter()
    z = zipfile.ZipFile(pdq)
    names = county_list(z)
    by_ec, by_cm = read_county_lease(z, last, counts, log)
    if counts["rows_not_read"] + counts["rows_without_a_key_month_or_county"] > 0.001 * max(counts["rows"], 1):
        raise SystemExit(f"REFUSING: {counts['rows_not_read'] + counts['rows_without_a_key_month_or_county']:,} of "
                         f"{counts['rows']:,} rows could not be read")
    theirs = read_county_cycle(z, last, counts)

    by_e: dict[str, list[str]] = {}
    for (k, cty) in by_ec:
        by_e.setdefault(k, []).append(cty)
    ny = last // 12 - Y0 + 1

    # 1. a split must add up to the lease: every entity's totals over its counties against the production store's
    ptot, home, unfiled = production_totals(production, last)
    differ: dict[str, list[int]] = {}
    short_unfiled: list[str] = []
    only_here: list[str] = []
    for k, ctys in by_e.items():
        mine = [0, 0, 0, 0]
        for cty in ctys:
            a = by_ec[(k, cty)]
            for n in range(4):
                mine[n] += sum(a[n::4])
        if k not in ptot:
            counts["entities_not_in_the_production_store"] += 1
            if any(mine):
                only_here.append(k)
        elif mine == ptot[k]:
            counts["entities_whose_counties_add_up_to_the_lease"] += 1
        else:
            differ[k] = [ptot[k][n] - mine[n] for n in range(4)]            # the lease's total less its counties' sum
            if differ[k] == unfiled.get(k):
                short_unfiled.append(k)
    counts["entities_not_in_the_production_store"] += 0                      # a count of none is still written
    counts["entities_not_in_the_production_store_with_a_volume"] = len(only_here)
    counts["entities_whose_counties_do_not_add_up"] = len(differ)
    counts["entities_short_by_exactly_their_figures_on_months_not_filed"] = len(short_unfiled)
    only_there = [k for k in ptot if k not in by_e]
    counts["production_store_entities_not_in_the_county_table"] = len(only_there)
    only_there_volume = [k for k in only_there if any(ptot[k])]
    counts["production_store_entities_not_in_the_county_table_with_a_volume"] = len(only_there_volume)

    # 2. each county's months, summed here, against RRC's own table by county
    cm_equal = cm_differ = 0
    cm_differing: list[str] = []
    for cty in sorted(set(by_cm) | set(theirs)):
        a, b = by_cm.get(cty), theirs.get(cty)
        if a is None or b is None:
            if any(a or b or ()):
                cm_differing.append(cty)
            continue
        for i in range(0, len(a), 4):
            if a[i:i + 4] == b[i:i + 4]:
                cm_equal += 1
            else:
                cm_differ += 1
                if cty not in cm_differing:
                    cm_differing.append(cty)
    counts["county_months_equal_to_rrc_table_by_county"] = cm_equal
    counts["county_months_differing_from_it"] = cm_differ

    # 3. the county here against the county the production store files the entity under
    placed: list[str] = []
    for k, ctys in by_e.items():
        h = home.get(k)
        if h is None:
            continue
        if h == "000":
            counts["entities_the_production_store_files_under_no_county"] += 1
            placed.append(k)
        elif h in ctys:
            counts["entities_filed_under_one_of_their_counties"] += 1
        else:
            counts["entities_filed_under_another_county"] += 1

    entities: dict[str, Any] = {}
    split: dict[str, dict] = {}
    for k in sorted(by_e):
        ctys = sorted(by_e[k], key=lambda c: (-sum(by_ec[(k, c)]), c))        # the county with the most first
        entities[k] = ctys[0] if len(ctys) == 1 else ctys
        counts[f"entities_in_{min(len(ctys), 4)}{'_or_more' if len(ctys) >= 4 else ''}_count{'y' if len(ctys) == 1 else 'ies'}"] += 1
        if len(ctys) > 1:
            rec: dict[str, dict] = {}
            for cty in ctys:
                a = by_ec[(k, cty)]
                years = [y for y in range(ny) if any(a[4 * y:4 * y + 4])]
                if not years:
                    rec[cty] = {}
                    continue
                lo, hi = years[0], years[-1]
                rec[cty] = {"y": Y0 + lo, **{s: [a[4 * y + STREAMS.index(s)] for y in range(lo, hi + 1)] for s in OF[k[0]]}}
            split[k] = rec
    counts["entities"] = len(entities)
    counts["county_numbers_with_an_entity"] = len(by_cm)                      # RRC numbers its offshore areas beside counties
    for c in ("counties_with_an_entity", "offshore_areas_with_an_entity", "county_numbers_not_in_the_county_list"):
        counts[c] += 0
    for cty in by_cm:
        flag = (names.get(cty) or {}).get("onshore")
        counts["counties_with_an_entity" if flag == "Y" else "offshore_areas_with_an_entity" if flag == "N"
               else "county_numbers_not_in_the_county_list"] += 1

    months: dict[str, dict] = {}
    for cty in sorted(theirs):
        a = theirs[cty]
        if not any(a):
            continue
        months[cty] = {s: [a[4 * i + n] for i in range(len(a) // 4)] for n, s in enumerate(STREAMS)}
    counts["county_numbers_with_production"] = len(months)

    os.makedirs(out, exist_ok=True)
    _write(os.path.join(out, "entities.json.gz"), {"entities": entities})
    _write(os.path.join(out, "split.json.gz"), {"estimate": ESTIMATE, "entities": split})
    _write(os.path.join(out, "months.json.gz"), {"from": f"{Y0}-01", "to": pm["latest_month"], "streams": list(STREAMS),
                                                 "counties": months})
    meta = {
        "version": VERSION, "built": _dt.date.today().isoformat(),
        "retrieved": (note.get("downloaded") or note.get("retrieved") or "")[:10] or None, "published": listed,
        "source": ("RRC Production Data Query dump (PDQ_DSV.zip): its table of production by lease and county, its table "
                   "by county and its county list"),
        "source_link": note.get("link"), "production_store": pm.get("version"), "latest_month": pm["latest_month"],
        "counts": dict(sorted(counts.items())), "estimate": ESTIMATE, "counties": names,
        "held_to": {
            "the_production_store": {
                "not_adding_up": {k: differ[k] for k in sorted(differ)[:200]},
                "short_by_exactly_their_figures_on_months_not_filed": sorted(short_unfiled)[:200],
                "in_the_county_table_only_with_a_volume": sorted(only_here)[:200],
                "in_the_production_store_only_with_a_volume": sorted(only_there_volume)[:200],
                "reading": ("not_adding_up gives, per entity, the lease's total in the production store less the sum of "
                            "its counties, as oil, gas, condensate and casinghead gas. The production store keeps a figure "
                            "the lease table carries on a month it flags not filed; an entity short by exactly those "
                            "figures is listed apart"),
            },
            "rrc_table_by_county": {"counties_with_a_differing_month": cm_differing[:200]},
            "placed_where_the_production_store_has_no_county": len(placed),
        },
        "a_record": ("entities.json.gz: an entity's county number, or its county numbers with the one holding most of its "
                     "production first. split.json.gz, for an entity in more than one county: per county, y = the first "
                     "calendar year with a volume and each stream the entity reports by year from it, as the county "
                     "table has them; {} for a county the table lists with no volume. months.json.gz: per county, each "
                     "stream by month from January 1993, from RRC's own table by county"),
        "kept": ("RRC's lease and gas-well identification numbers with the dump's district number (Ethan, 2026-11-10), "
                 "county numbers and volumes"),
        "not_kept": "the lease, operator and field names, never read; operator and field numbers; allowables and balances",
        "is_not": ("a report by county. An operator reports a lease whole; where a lease's wells are in more than one "
                   "county the split is RRC's estimate from allowables and potentials, and a county's months include "
                   "those estimates. Not a tax roll's county, a sale, a price or a revenue"),
    }
    storeio.write_json(os.path.join(out, "meta.json"), meta, indent=1, sort_keys=True)
    log(f"  {len(entities):,} entities in {counts['counties_with_an_entity']:,} counties and "
        f"{counts['offshore_areas_with_an_entity']:,} offshore areas; {len(split):,} in more than one; "
        f"{counts['entities_whose_counties_add_up_to_the_lease']:,} add up to the lease, {len(differ):,} do not")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--pdq", default=PDQ)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--production", default=PRODUCTION)
    a = ap.parse_args(argv)
    build(a.pdq, a.out, a.production)
    return 0


if __name__ == "__main__":
    sys.exit(main())
