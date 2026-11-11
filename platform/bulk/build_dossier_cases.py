#!/usr/bin/env python3
"""Five representative reporting entities of a county, chosen by a stated rule and held to RRC's own rows →
data/oil/dossier_cases/<county>.json: the oil-and-gas roadmap's single-well, multi-well, inactive, horizontal and
transferred cases, each reconciled to the source without double counting.

    python3 platform/bulk/build_dossier_cases.py 317          # Martin County, from the held dump
    python3 platform/bulk/build_dossier_cases.py 317 --pick   # the choice alone, printed; nothing read from the dump

WHY. A dossier (platform/etl/oildossier.py) is only as good as the stores under it. The stores' own builds hold every
entity to RRC's tables statewide; this holds five entities to them one row at a time, by a second reading that shares
no code with the builders, and records the result where the test suite can hold it to the stores.

THE POOL. The entities RRC's county table puts first in the county (oilcounties), that the production store holds.

THE RULE. Each case has a test. Among the entities that pass it, the one in the middle when they are sorted by their
oil and condensate plus gas at 6 mcf to the barrel over their filed months, then by key: a typical one, never the best
or the worst, and never chosen by hand. An entity already chosen is not chosen again.

  single-well   an oil lease with one well bore on file, not horizontal, that has reported on no other entity, with at
                least ten of its last twelve months filed and production in them
  multi-well    an oil lease with five or more well bores on file, at least ten of its last twelve months filed and
                production in them
  inactive      an entity that has produced, whose cycle reaches the store's latest month, with nothing produced in
                its last twelve months and at least three of them not filed
  horizontal    an entity with one well bore on file, a horizontal that has reported on no other entity, first
                reported in 2016 or later, with twelve months or more and production in its last twelve
  transferred   an entity three or more operator numbers have reported, the latest taking over in the last five
                years, with at least ten of its last twelve months filed

THE SECOND READING. Every row the dump's lease table, disposition table and county table hold for the five, each line
split only as far as its first name column, so no lease, operator, field or county name is read. Then, per entity:
every month up to the store's latest, its filed flag, four volumes and operator number against oilproduction.series;
each disposition code's volume by year against oildispositions.by_year; its counties, and a multi-county entity's
volumes by county and year, against oilcounties. A difference is recorded, never settled.

ONCE, NOT TWICE. Each well bore of the five is listed with every entity it reports on. The five entities' volumes are
their own; a well bore on two entities adds nothing to either.

WHAT IT IS NOT. Five entities are not the county, and a typical lease is not a sample: the record says what was held
to the source, and for what else the stores' own builds answer. Nothing goes to the network.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import io
import json
import os
import re
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
import oilcounties                                                         # noqa: E402
import oildispositions                                                     # noqa: E402
import oilproduction                                                       # noqa: E402
import oilwells                                                            # noqa: E402

PDQ = os.path.join(ROOT, "data", "water", "raw", "rrc_pdq", "PDQ_DSV.zip")
OUT = os.path.join(ROOT, "data", "oil", "dossier_cases")
VERSION = "dossier-cases-1"
S4 = ("oil", "gas", "cnd", "csg")
TABLES = {"lease": "OG_LEASE_CYCLE_DATA_TABLE.dsv", "dispositions": "OG_LEASE_CYCLE_DISP_DATA_TABLE.dsv",
          "counties": "OG_COUNTY_LEASE_CYCLE_DATA_TABLE.dsv"}
NAMES = ("DISTRICT_NAME", "LEASE_NAME", "OPERATOR_NAME", "FIELD_NAME", "COUNTY_NAME")
LV = ("LEASE_OIL_PROD_VOL", "LEASE_GAS_PROD_VOL", "LEASE_COND_PROD_VOL", "LEASE_CSGD_PROD_VOL")
CV = ("CNTY_LSE_OIL_PROD_VOL", "CNTY_LSE_GAS_PROD_VOL", "CNTY_LSE_COND_PROD_VOL", "CNTY_LSE_CSGD_PROD_VOL")
DCOL = re.compile(r"^LEASE_(OIL|GAS|COND|CSGD)_DISPCDE?(\d\d)_VOL$")
DS = {"OIL": "oil", "GAS": "gas", "COND": "cnd", "CSGD": "csg"}
STATE = {"Y": "filed", "N": "not_filed"}
RULES = {
    "single-well": "an oil lease with one well bore on file, not horizontal, that has reported on no other entity, with "
                   "at least ten of its last twelve months filed and production in them",
    "multi-well": "an oil lease with five or more well bores on file, at least ten of its last twelve months filed and "
                  "production in them",
    "inactive": "an entity that has produced, whose cycle reaches the store's latest month, with nothing produced in "
                "its last twelve months and at least three of them not filed",
    "horizontal": "an entity with one well bore on file, a horizontal that has reported on no other entity, first "
                  "reported in 2016 or later, with twelve months or more and production in its last twelve",
    "transferred": "an entity three or more operator numbers have reported, the latest taking over in the last five "
                   "years, with at least ten of its last twelve months filed",
}
CHOICE = ("among the entities that pass a case's test, the one in the middle when they are sorted by their oil and "
          "condensate plus gas at 6 mcf to the barrel over their filed months, then by key; an entity already chosen is "
          "not chosen again")


def _facts(county: str) -> tuple[dict[str, dict], str]:
    latest = oilproduction.meta()["latest_month"]
    wells: dict[str, dict[str, dict]] = {}

    def well(api: str) -> dict | None:
        cc = api[:3]
        if cc not in wells:
            wells[cc] = {w["api"]: w for w in (oilwells.county(cc) or [])}
        return wells[cc].get(api)

    out: dict[str, dict] = {}
    for k in oilcounties.entities_in(county):
        if oilcounties.counties_of(k)[0] != county:
            continue
        ent = oilproduction.entity(k)
        rows = oilproduction.series(k) if ent else []
        if not ent or not rows:
            continue
        filed = [r for r in rows if r["state"] == "filed"]
        last = rows[-12:]
        apis = ent["wells"]
        out[k] = {
            "boe": sum((r["oil"] or 0) + (r["cnd"] or 0) + ((r["gas"] or 0) + (r["csg"] or 0)) / 6 for r in filed),
            "wells": len(apis), "first": rows[0]["month"], "last": rows[-1]["month"], "months": len(rows),
            "last12_filed": sum(1 for r in last if r["state"] == "filed"),
            "last12_not_filed": sum(1 for r in last if r["state"] != "filed"),
            "last12_volume": sum((r[s] or 0) for r in last if r["state"] == "filed" for s in S4),
            "horizontal": [bool((well(a) or {}).get("horizontal")) for a in apis],
            "alone": [len(oilproduction.entities_of([a])) == 1 for a in apis],
            "operators": oilproduction.operators(k),
        }
    return out, latest


def pick(county: str) -> dict:
    """{"pool", "latest_month", "cases": {name: {"key", "passing", "facts"}}} by the rule in this file's docstring."""
    facts, latest = _facts(county)
    five_back = f"{int(latest[:4]) - 5}{latest[4:]}"
    tests = {
        "single-well": lambda k, f: (k[0] == "O" and f["wells"] == 1 and not f["horizontal"][0] and f["alone"][0]
                                     and f["last12_filed"] >= 10 and f["last12_volume"] > 0),
        "multi-well": lambda k, f: k[0] == "O" and f["wells"] >= 5 and f["last12_filed"] >= 10 and f["last12_volume"] > 0,
        "inactive": lambda k, f: (f["boe"] > 0 and f["last"] == latest and f["last12_volume"] == 0
                                  and f["last12_not_filed"] >= 3),
        "horizontal": lambda k, f: (f["wells"] == 1 and f["horizontal"][0] and f["alone"][0] and f["first"] >= "2016-01"
                                    and f["months"] >= 12 and f["last12_volume"] > 0),
        "transferred": lambda k, f: (len(f["operators"]) >= 3 and f["operators"][-1][0] >= five_back
                                     and f["last12_filed"] >= 10),
    }
    chosen: dict[str, str | None] = {}
    cases: dict[str, dict] = {}
    for name, test in tests.items():
        ok = sorted((f["boe"], k) for k, f in facts.items() if k not in chosen.values() and test(k, f))
        key = ok[len(ok) // 2][1] if ok else None
        chosen[name] = key
        f = facts.get(key or "")
        cases[name] = {"key": key, "passing": len(ok), "facts": {
            "well_bores": f["wells"], "first_month": f["first"], "last_month": f["last"], "months": f["months"],
            "last12_filed": f["last12_filed"], "last12_not_filed": f["last12_not_filed"],
            "last12_volume": f["last12_volume"], "boe_over_its_filed_months": round(f["boe"]),
            "operator_numbers": len(f["operators"])} if f else None}
    return {"pool": len(facts), "latest_month": latest, "cases": cases}


def source_rows(args: tuple[str, str, list[str]]) -> dict:
    """Every row of one of the dump's tables for the given entities, cut short of the first name column."""
    dump, which, keys = args
    want = set(keys)
    rows: dict[str, list[list[str]]] = {}
    n = 0
    with zipfile.ZipFile(dump) as z, z.open(TABLES[which]) as raw:
        fh = io.TextIOWrapper(io.BufferedReader(raw, 1 << 22), encoding="latin-1", newline="")  # type: ignore[arg-type]
        hdr = fh.readline().rstrip("\r\n").split("}")
        ix = {h: i for i, h in enumerate(hdr)}
        cut = min(ix[c] for c in NAMES if c in ix)
        ic, idist, il = ix["OIL_GAS_CODE"], ix["DISTRICT_NO"], ix["LEASE_NO"]
        if max(ic, idist, il) >= cut:
            raise SystemExit(f"REFUSING: a key column of {TABLES[which]} sits among its name columns")
        for line in fh:
            n += 1
            f = line.split("}", cut)
            if len(f) <= cut:
                continue
            code, dist, lease = f[ic].strip(), f[idist].strip(), f[il].strip()
            if code in ("O", "G") and dist and lease.isdigit():
                k = f"{code}-{dist}-{int(lease):06d}"
                if k in want:
                    rows.setdefault(k, []).append([x.strip() for x in f[:cut]])
    return {"which": which, "header": hdr[:cut], "rows": rows, "rows_read": n}


def _i(s: str) -> int:
    s = s.strip()
    return int(s) if s.lstrip("-").isdigit() else 0


def compare(key: str, src: dict[str, dict]) -> dict:
    """One entity's stores against the dump's own rows for it (`src`: source_rows by table)."""
    latest = oilproduction.meta()["latest_month"]
    lx = {h: i for i, h in enumerate(src["lease"]["header"])}
    dx = {h: i for i, h in enumerate(src["dispositions"]["header"])}
    cx = {h: i for i, h in enumerate(src["counties"]["header"])}
    rows: dict[str, tuple] = {}
    dup = past = 0
    for r in src["lease"]["rows"].get(key, []):
        ym = r[lx["CYCLE_YEAR_MONTH"]]
        m = f"{ym[:4]}-{ym[4:6]}"
        if m > latest:
            past += 1
        elif m in rows:
            dup += 1
        else:
            rows[m] = (r[lx["PROD_REPORT_FILED_FLAG"]], [_i(r[lx[c]]) for c in LV], r[lx["OPERATOR_NO"]].strip().zfill(6))
    store = {r["month"]: r for r in oilproduction.series(key)}
    differ, op_differ = [], []
    for m in sorted(set(rows) | set(store)):
        a, b = rows.get(m), store.get(m)
        if a is None or b is None:
            differ.append([m, "only in the dump" if b is None else "only in the store"])
            continue
        if STATE.get(a[0], a[0]) != b["state"] or a[1] != [b[s] or 0 for s in S4]:
            differ.append([m, a[0], a[1], b["state"], [b[s] for s in S4]])
        if b.get("operator") and a[2] != b["operator"]:
            op_differ.append([m, a[2], b["operator"]])
    out: dict = {"months": {
        "in_the_dump": len(rows), "in_the_store": len(store), "equal": len(set(rows) | set(store)) - len(differ),
        "differing": differ[:20], "operator_numbers_differing": op_differ[:20], "duplicate_rows": dup,
        "rows_past_the_latest_month": past,
        "filed": sum(1 for v in rows.values() if v[0] == "Y"), "not_filed": sum(1 for v in rows.values() if v[0] != "Y"),
        "totals_of_filed_months": {s: sum(v[1][n] for v in rows.values() if v[0] == "Y") for n, s in enumerate(S4)}}}
    by: dict[int, dict[str, int]] = {}
    for r in src["dispositions"]["rows"].get(key, []):
        ym = r[dx["CYCLE_YEAR_MONTH"]]
        if f"{ym[:4]}-{ym[4:6]}" > latest:
            continue
        for h, i in dx.items():
            hit = DCOL.match(h)
            v = _i(r[i]) if hit else 0
            if hit and v:
                y = by.setdefault(int(ym[:4]), {})
                c = DS[hit.group(1)] + hit.group(2)
                y[c] = y.get(c, 0) + v
    by = {y: d for y, d in ((y, {c: v for c, v in d.items() if v}) for y, d in by.items()) if d}
    theirs = oildispositions.by_year(key)
    ydiff = sorted(y for y in set(by) | set(theirs) if by.get(y, {}) != theirs.get(y, {}))
    out["dispositions"] = {"code_years_in_the_dump": sum(len(d) for d in by.values()),
                           "code_years_in_the_store": sum(len(d) for d in theirs.values()), "years_differing": ydiff[:20]}
    ctys: dict[str, dict[int, list[int]]] = {}
    for r in src["counties"]["rows"].get(key, []):
        ym = r[cx["CYCLE_YEAR_MONTH"]]
        if f"{ym[:4]}-{ym[4:6]}" > latest:
            continue
        y = ctys.setdefault(r[cx["COUNTY_NO"]], {}).setdefault(int(ym[:4]), [0, 0, 0, 0])
        for n, c in enumerate(CV):
            y[n] += _i(r[cx[c]])
    held = oilcounties.counties_of(key)
    bad = []
    if len(ctys) > 1:
        sp = oilcounties.split(key)
        for c, years in ctys.items():
            for y, v in years.items():
                if {s: v[n] for n, s in enumerate(S4) if v[n]} != {s: x for s, x in sp.get(c, {}).get(y, {}).items() if x}:
                    bad.append([c, y])
    out["counties"] = {"in_the_dump": sorted(ctys), "in_the_store": sorted(held), "split_years_differing": bad[:20]}
    out["reconciled"] = (not differ and not op_differ and not dup and not ydiff and sorted(ctys) == sorted(held)
                         and not bad)
    return out


def once(keys: list[str]) -> dict:
    """Each well bore of the entities with every entity it reports on: what a total must not count twice."""
    bores: dict[str, list[str]] = {}
    for k in keys:
        for a in (oilproduction.entity(k) or {}).get("wells") or []:
            bores[a] = sorted(oilproduction.entities_of([a]))
    shared = {a: v for a, v in bores.items() if len(v) > 1}
    return {"well_bores": len(bores), "on_one_entity": len(bores) - len(shared),
            "on_more_than_one": {a: v for a, v in sorted(shared.items())},
            "reading": ("an entity's months are its own, so a total over entities counts each month once however many "
                        "well bores report on it; a well bore listed here is on more than one entity, and its "
                        "production is never added from the well")}


def build(county: str, dump: str = PDQ, out_dir: str = OUT, log=print) -> dict:
    pm = oilproduction.meta()
    note = json.load(open(dump + ".json", encoding="utf-8")) if os.path.exists(dump + ".json") else {}
    if note.get("published") and note["published"] != pm.get("published"):
        raise SystemExit(f"REFUSING: the dump held is listed {note['published']}, the production store is of the one "
                         f"listed {pm.get('published')}")
    p = pick(county)
    keys = [c["key"] for c in p["cases"].values() if c["key"]]
    log(f"  county {county}: {p['pool']:,} entities in the pool; chosen " + ", ".join(f"{n} {c['key']}" for n, c in p["cases"].items()))
    with concurrent.futures.ProcessPoolExecutor(3) as ex:
        src = {r["which"]: r for r in ex.map(source_rows, [(dump, w, keys) for w in TABLES])}
    for w, r in src.items():
        log(f"  {TABLES[w]}: {r['rows_read']:,} rows read, {sum(len(v) for v in r['rows'].values()):,} kept")
    for name, c in p["cases"].items():
        if c["key"]:
            c["held_to_the_dump"] = compare(c["key"], src)
            log(f"  {name} {c['key']}: " + ("reconciled" if c["held_to_the_dump"]["reconciled"] else "DIFFERS"))
    rec = {
        "version": VERSION, "built": datetime.date.today().isoformat(), "county": county,
        "source": "RRC Production Data Query dump (PDQ_DSV.zip): its lease cycle, lease cycle disposition and county "
                  "lease cycle tables, read a second time for the entities chosen, beside the stores built from it",
        "published": pm.get("published"), "retrieved": pm.get("retrieved"), "latest_month": pm.get("latest_month"),
        "stores": {"production": pm.get("version"), "dispositions": oildispositions.meta().get("version"),
                   "counties": oilcounties.meta().get("version")},
        "pool": {"what": "the entities RRC's county table puts first in the county, that the production store holds",
                 "entities": p["pool"]},
        "rule": {"choice": CHOICE, "tests": RULES},
        "cases": p["cases"],
        "counted_once": once(keys),
        "tables_read": {TABLES[w]: {"rows_read": r["rows_read"], "rows_kept": sum(len(v) for v in r["rows"].values())}
                        for w, r in src.items()},
        "all_reconciled": all(c.get("held_to_the_dump", {}).get("reconciled") for c in p["cases"].values() if c["key"]),
        "is_not": "five entities are not the county, and a typical lease is not a sample; no name is read or kept",
    }
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, f"{county}.json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
        fh.write("\n")
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("county", help="RRC's county number, three digits (317 is Martin)")
    ap.add_argument("--pick", action="store_true", help="print the choice and stop: nothing is read from the dump")
    ap.add_argument("--pdq", default=PDQ)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    county = a.county.zfill(3)
    if a.pick:
        print(json.dumps(pick(county), indent=1))
        return 0
    if not os.path.exists(a.pdq):
        raise SystemExit(f"REFUSING: {a.pdq} is not held; build_oil_production.py --fetch downloads it")
    rec = build(county, a.pdq, a.out)
    print(f"data/oil/dossier_cases/{county}.json: {sum(1 for c in rec['cases'].values() if c['key'])} cases, "
          + ("every one reconciled" if rec["all_reconciled"] else "NOT every one reconciled"))
    return 0 if rec["all_reconciled"] else 1


if __name__ == "__main__":
    sys.exit(main())
