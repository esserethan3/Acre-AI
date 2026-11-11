"""RRC's monthly dispositions by reporting entity, statewide: where each oil lease's and each gas well's oil, gas,
condensate and casinghead gas went, as its operator reported it on Form PR. By pipeline or by truck, to a transmission
line or a processing plant, used on the lease, vented or flared.

    python3 platform/bulk/build_oil_dispositions.py             # from the held dump, after build_oil_production.py
    python3 platform/bulk/build_oil_dispositions.py --reclose   # with the production store's --reclose

WHAT A DISPOSITION IS. Form PR reports each month's production and, beside it, where it went, by RRC's disposition
codes. The dump's disposition table (OG_LEASE_CYCLE_DISP) holds one column a code for each of the four streams, and
RRC's own manual for the dump (the Production Data Query Dump user manual, on its Data Sets page) says what each column
holds. Its words are kept in meta.json's `codes`; none is supplied from memory. A disposition is a movement or a use,
not a sale: oil moved off a lease in a month is not that month's production, which sits in stock until it moves.

WHAT IS KEPT. For each entity (the production store's key, RRC's lease or gas identification number with the dump's
district number) and each code it ever reports: the volume by calendar year. By month as well for the codes in MONTHLY:
gas vented or flared, and oil and condensate lost or stolen. The monthly detail of the other codes stays in RRC's dump:
the whole table month by month is as large as the production store again, and a year answers where a lease's oil and
gas go. No lease, operator or field name is read: each line is split short of the table's name columns.

CLOSED AND RECENT, as the production store keeps them and on its dates: the years through its `closed_through` are a
closed history, one file a county (the county the production store files the entity under), rewritten only on the first
build or with --reclose; the years after it are in recent.json.gz, rewritten by every build. A later dump's change to a
closed year or month is appended to revisions.json, the figure that was and the one that is, never written over.

Nothing here goes to the network.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import storeio                                                              # noqa: E402
from build_oil_production import (NO_WELL, PDQ, ROOT, _members, _note, _read, _write, key_of, month_index,  # noqa: E402
                                  month_str)

PRODUCTION = os.path.join(ROOT, "data", "oil", "production")
OUT = os.path.join(ROOT, "data", "oil", "dispositions")
VERSION = "oil-dispositions-1"
DT = "OG_LEASE_CYCLE_DISP_DATA_TABLE.dsv"
COLUMN = re.compile(r"^LEASE_(OIL|GAS|COND|CSGD)_DISPCDE?(\d\d)_VOL$")
STREAM = {"OIL": "oil", "GAS": "gas", "COND": "cnd", "CSGD": "csg"}
UNIT = {"oil": "bbl", "cnd": "bbl", "gas": "mcf", "csg": "mcf"}
MONTHLY = ("gas04", "csg04", "oil05", "cnd05")       # vented or flared; lost or stolen
# What each column holds, in the words of RRC's manual for the dump (Production Data Query Dump, "Data Dictionary"),
# shortened only by leaving out the unit and the stream. Read from the manual on 2026-11-10.
LIQUID = {"00": "transferred off site (lease) by pipeline", "01": "transferred off site (lease) by truck",
          "02": "transferred off site (lease) by tank car or barge", "03": "accounting for net oil during tank cleaning",
          "04": "used for circulating purposes",
          "05": "lost or stolen (a Form H-8 is required if the volume reported is greater than 5 bbl)",
          "06": "BS&W from tank cleaning (commercial tank cleaning; the net oil or condensate is code 3)",
          "07": "legacy code for a volume not fitting into another category (not used in the current system)",
          "08": "allocated back from a Form P-18 (skim oil)",
          "09": "attributed to the lease for scrubber oil (not used)",
          "99": "reported without a disposition code"}
GAS = {"01": "used or given to others for field operations, including lease drilling fuel and compressor fuel",
       "02": "delivered to a transmission line that will not be processed further before ultimate use",
       "03": "disposed of by sending to a processing plant", "04": "vented or flared",
       "05": "used, sold or given to others directly for gas lift",
       "06": "repressure or pressure maintenance: delivered to a system or plant that does not extract liquid hydrocarbons",
       "07": "sent to a carbon black plant", "08": "injected directly into a storage reservoir or underground storage",
       "09": ("shown as disposed to offset the volume added to the production and to account for separation "
              "extraction loss: legacy, calculated by RRC as 1.1 times the condensate reported, not on the new Form PR"),
       "99": "reported without a disposition code"}


def code_of(column: str) -> str | None:
    """'LEASE_CSGD_DISPCDE04_VOL' -> 'csg04'; None for a column that is not a disposition's."""
    m = COLUMN.match(column)
    return STREAM[m.group(1)] + m.group(2) if m else None


def meaning(code: str) -> str:
    return (GAS if code[:3] in ("gas", "csg") else LIQUID)[code[3:]]


def read_table(z: zipfile.ZipFile, last: int, counts: Counter, log=print) -> tuple[dict, dict, dict]:
    """({entity: {code: {year: volume}}}, {entity: {code: {month index: volume}}} for MONTHLY, {code: {"year": volume}}
    statewide), from one pass over the table. A row past the latest month is counted and left out."""
    it = _members(z, DT)
    hdr = next(it)
    ix = {h: i for i, h in enumerate(hdr)}
    cols = [(i, c) for i, h in enumerate(hdr) if (c := code_of(h))]
    unknown = [h for h in hdr if h.endswith("_VOL") and not code_of(h)]
    if unknown or not cols:
        raise SystemExit(f"REFUSING: {DT}: volume columns this builder does not know: {unknown or 'none found'}")
    for _i, c in cols:
        meaning(c)                                          # a code the manual's table does not hold stops the build
    cut = min(ix[n] for n in ("DISTRICT_NAME", "LEASE_NAME", "OPERATOR_NAME", "FIELD_NAME"))
    if max(i for i, _c in cols) >= cut:
        raise SystemExit(f"REFUSING: {DT}: a volume column sits after a name column")
    iym, monthly = ix["CYCLE_YEAR_MONTH"], set(MONTHLY)
    ann: dict[str, dict[str, dict[int, int]]] = {}
    mon: dict[str, dict[str, dict[int, int]]] = {}
    state: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    n = 0
    for line in it:
        f = line.split("}", cut)                           # nothing past the volumes is split out: no names
        n += 1
        k = key_of(f[0], f[1], f[2])
        ym = f[iym]
        if k is None or len(ym) != 6 or not ym.isdigit():
            counts["rows_without_a_key_or_month"] += 1
            continue
        m = month_index(ym)
        if m > last:
            counts["rows_past_the_latest_month"] += 1
            continue
        y = int(ym[:4])
        e = None
        for i, c in cols:
            s = f[i]
            if not s or s == "0":
                continue
            try:
                v = int(s)
            except ValueError:
                counts["cells_not_a_number"] += 1
                continue
            if not v:
                continue
            if v < 0:
                counts["negative_cells"] += 1
            if e is None:
                e = ann.get(k)
                if e is None:
                    e = ann[k] = {}
            yy = e.get(c)
            if yy is None:
                yy = e[c] = {}
            yy[y] = yy.get(y, 0) + v
            state[c][y] += v
            counts["cells"] += 1
            if c in monthly:
                mm = mon.setdefault(k, {}).setdefault(c, {})
                if m in mm:
                    counts["a_month_twice"] += 1
                mm[m] = mm.get(m, 0) + v
        if e is None:
            counts["rows_with_no_volume"] += 1
    counts["rows"] = n
    log(f"  disposition table: {n:,} rows, {len(ann):,} entities with a disposition, {counts['cells']:,} volumes")
    return ann, mon, {c: {str(y): v[y] for y in sorted(v)} for c, v in sorted(state.items())}


def _part(codes: dict, months: dict, y0: int, y1: int, m0: int, m1: int) -> dict | None:
    """An entity's record for the years y0..y1 and months m0..m1: {"y": first year, code: [a volume a year], "m": {code:
    {"s": first month, "v": [a volume a month]}}}; None with nothing in them."""
    years = sorted({y for yy in codes.values() for y, v in yy.items() if y0 <= y <= y1 and v})
    rec: dict[str, Any] = {}
    if years:
        rec["y"] = years[0]
        for c in sorted(codes):
            arr = [codes[c].get(y, 0) for y in range(years[0], years[-1] + 1)]
            if any(arr):
                rec[c] = arr
    mm = {}
    for c in sorted(months):
        ms = sorted(m for m, v in months[c].items() if m0 <= m <= m1 and v)
        if ms:
            mm[c] = {"s": month_str(ms[0]), "v": [months[c].get(m, 0) for m in range(ms[0], ms[-1] + 1)]}
    if mm:
        rec["m"] = mm
    return rec or None


def _cells(rec: dict | None) -> dict[tuple, int]:
    """{(code, year) or (code, 'YYYY-MM'): volume} for a stored record, zeros left out."""
    out: dict[tuple, int] = {}
    if not rec:
        return out
    for c, arr in rec.items():
        if c in ("y", "m"):
            continue
        for i, v in enumerate(arr):
            if v:
                out[(c, rec["y"] + i)] = v
    for c, s in (rec.get("m") or {}).items():
        m0 = month_index(s["s"].replace("-", ""))
        for i, v in enumerate(s["v"]):
            if v:
                out[(c, month_str(m0 + i))] = v
    return out


def build(pdq: str = PDQ, out: str = OUT, production: str = PRODUCTION, reclose: bool = False, log=print) -> dict:
    pm_path = os.path.join(production, "meta.json")
    if not os.path.exists(pm_path):
        raise SystemExit(f"REFUSING: {pm_path} is not there; build_oil_production.py builds the production store first")
    pm = json.load(open(pm_path, encoding="utf-8"))
    note = _note(pdq)
    listed = (note.get("listed_modified") or "")[:10] or None
    if pm.get("published") != listed:
        raise SystemExit(f"REFUSING: the production store is of the dump listed {pm.get('published')}, this dump {listed}; "
                         "build_oil_production.py first, so both stores close on the same months")
    last = month_index(pm["latest_month"].replace("-", ""))
    closed_m = month_index(pm["closed_through"].replace("-", ""))
    closed_y = int(pm["closed_through"][:4])
    if pm["closed_through"][5:7] != "12":
        raise SystemExit(f"REFUSING: the production store closes in {pm['closed_through']}, not a December: a year would split")
    meta_path = os.path.join(out, "meta.json")
    old = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else None
    first_build = old is None
    if not first_build and not reclose and old["closed_through"] != pm["closed_through"]:
        raise SystemExit(f"REFUSING: this store closes in {old['closed_through']} and the production store in "
                         f"{pm['closed_through']}; run with --reclose, as the production store was")
    home = {k: v["cc"] for k, v in _read(os.path.join(production, "index.json.gz"))["entities"].items()}
    counts: Counter = Counter()
    z = zipfile.ZipFile(pdq)
    ann, mon, state = read_table(z, last, counts, log)
    by_cc: dict[str, list[str]] = defaultdict(list)
    for k in ann:
        if k not in home:
            counts["entities_not_in_the_production_store"] += 1
        by_cc[home.get(k, NO_WELL)].append(k)
    rev_path = os.path.join(out, "revisions.json")
    revisions = json.load(open(rev_path, encoding="utf-8")) if os.path.exists(rev_path) else {"refreshes": []}
    changes: list[list] = []
    recent: dict[str, dict] = {}
    written: set[str] = set()
    cdir = os.path.join(out, "closed")
    held_files = sorted(f for f in os.listdir(cdir) if f.endswith(".json.gz")) if os.path.isdir(cdir) else []
    last_y = int(pm["latest_month"][:4])
    for cc in sorted(set(by_cc) | {f[:-8] for f in held_files}):
        closed: dict[str, dict] = {}
        for k in sorted(by_cc.get(cc, ())):
            a = _part(ann[k], mon.get(k, {}), 0, closed_y, 0, closed_m)
            if a:
                closed[k] = a
            b = _part(ann[k], mon.get(k, {}), closed_y + 1, last_y, closed_m + 1, last)
            if b:
                recent[k] = b
        path = os.path.join(cdir, f"{cc}.json.gz")
        if first_build or reclose or not os.path.exists(path):
            if closed:
                _write(path, {"county_code": cc, "closed_through": pm["closed_through"], "entities": closed})
                written.add(f"{cc}.json.gz")
        else:
            held = _read(path)["entities"]
            for k in sorted(set(held) | set(closed)):
                was, now = _cells(held.get(k)), _cells(closed.get(k))
                for c, when in sorted(set(was) | set(now), key=lambda t: (t[0], str(t[1]))):
                    if was.get((c, when), 0) != now.get((c, when), 0):
                        changes.append([k, c, when, was.get((c, when), 0), now.get((c, when), 0)])
    if first_build or reclose:
        for f in held_files:
            if f not in written:
                os.remove(os.path.join(cdir, f))
                counts["closed_files_removed"] += 1
    _write(os.path.join(out, "recent.json.gz"), {"from_year": closed_y + 1, "from_month": month_str(closed_m + 1),
                                                 "to": pm["latest_month"], "entities": recent})
    today = _dt.date.today().isoformat()
    if reclose and not first_build:
        revisions["refreshes"].append({"dump_listed": note.get("listed_modified"), "built": today,
                                       "reclosed_through": pm["closed_through"],
                                       "what": "the closed history rewritten from this dump, the revisions above it applied"})
    elif not first_build:
        revisions["refreshes"].append({"dump_listed": note.get("listed_modified"), "built": today,
                                       "closed_through": pm["closed_through"], "changed": len(changes), "changes": changes})
    storeio.write_json(rev_path, revisions, indent=1)
    codes = sorted({c for e in ann.values() for c in e})
    meta = {
        "version": VERSION, "built": today, "retrieved": (note.get("downloaded") or note.get("retrieved") or "")[:10] or None,
        "published": listed, "source": "RRC Production Data Query dump (PDQ_DSV.zip), its lease cycle disposition table",
        "source_link": note.get("link"), "production_store": pm.get("version"),
        "latest_month": pm["latest_month"], "closed_through": pm["closed_through"],
        "entities": len(ann), "counties": len({home.get(k, NO_WELL) for k in ann}), "counts": dict(sorted(counts.items())),
        "codes": {c: {"stream": c[:3], "code": c[3:], "unit": UNIT[c[:3]], "what": meaning(c), "by_month": c in MONTHLY}
                  for c in codes},
        "codes_from": ("the Production Data Query Dump user manual, RRC's Data Sets Available for Download page: the "
                       "data dictionary's entry for each LEASE_*_DISPCD*_VOL column, read 2026-11-10"),
        "statewide_by_year": state,
        "kept": ("each entity's volume by code and calendar year; by month for gas vented or flared and oil and "
                 "condensate lost or stolen; the production store's entity key (Ethan, 2026-11-10: lease and operator "
                 "numbers kept, names never)"),
        "not_kept": ("lease, operator and field names; operator and field numbers (the production store holds the "
                     "operator's by month); the monthly detail of the codes not in `by_month`, which stays in RRC's dump"),
        "a_record": ("y is the first year of the part; each code holds a volume a year from y on; m holds, for a code kept "
                     "by month, its first month s and a volume a month from it. 0 is none reported, and a month whose "
                     "report was not filed is told from the production store, not here"),
        "is_not": ("a sale, a price or a revenue: what operators reported moving or using, as RRC holds it on the dump's "
                   "date. Oil moved off a lease in a month is not that month's production"),
    }
    storeio.write_json(meta_path, meta, indent=1, sort_keys=True)
    log(f"  {len(ann):,} entities, {len(codes)} codes, closed through {pm['closed_through']}; "
        f"{'first build' if first_build else ('reclosed' if reclose else f'{len(changes):,} closed figures changed')}")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--pdq", default=PDQ)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--production", default=PRODUCTION, help="the production store this one closes with")
    ap.add_argument("--reclose", action="store_true", help="rewrite the closed history, as the production store's --reclose did")
    a = ap.parse_args(argv)
    build(a.pdq, a.out, a.production, a.reclose)
    return 0


if __name__ == "__main__":
    sys.exit(main())
