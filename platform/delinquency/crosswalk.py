#!/usr/bin/env python3
"""
crosswalk — build a collector-account -> ACRE-parcel map where the two
identifier systems genuinely differ, and refuse to guess where they do not.

WHY THIS EXISTS. Most Texas counties key their tax roll on the appraisal
district's account number, which is also what ACRE's parcel index carries, so
the join is an equality test and there is nothing to build. A few counties do
not. Tarrant's roll keys on an 11-digit tax account (00042548584) while ACRE's
Tarrant apn is map-block-lot (14437-2-3A); the two share no characters, and
without a bridge a county with 689,838 ACRE parcels contributes nothing.

WHAT A CROSSWALK IS ALLOWED TO BE. Two identifiers and the evidence that
joined them. Never an inference from an owner name or an address — those are
match methods, they live in match.py, and they carry MEDIUM/LOW confidence for
exactly the reason that a crosswalk carries EXACT. A row belongs here only when
the COUNTY'S OWN FILE states both sides of it.

WHERE IT IS WRITTEN. cad_local/crosswalks/, not the repository: the apn side is
derived from licensed StratMap attribute rows, so the artifact is too. It is
regenerated from the county's published file in a few minutes and never needs
to travel.
"""
from __future__ import annotations
import json, os, sys, zipfile
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(ROOT, "cad_local", "crosswalks")

# Tarrant's Master.dat, 743 bytes per record including the CR/LF. The three
# fields below reconstruct the county's own map-block-lot key, which is the
# form StratMap publishes as the parcel id. Offsets were read off the file and
# are asserted against known records by the test suite, because a fixed-width
# offset that drifts by one column produces a crosswalk that joins the wrong
# parcel to the wrong debt — silently, and at scale.
TARRANT = {
    "member": "Master.dat",
    "record_length": 743,
    "account": (0, 11),
    "map": (168, 176),
    "block": (176, 181),
    "lot": (181, 185),
}


def tarrant_keys(rec: str) -> list:
    """Every spelling of this record's map-block-lot key, best first.

    A blank block or lot is the problem. StratMap's Tarrant parcel ids are not
    uniform: 633,617 carry two hyphens, 26,105 carry one, and 24,139 contain a
    DOUBLE hyphen ('155---04'), i.e. an empty segment is part of the real key
    space, not a defect to clean away. So there is no single join rule to
    deduce — there are three plausible spellings of the same county key, and
    which one a given parcel uses is a fact about StratMap, not about us.

    Measured against the 689,838 ACRE Tarrant parcels:
        all three segments, blanks reject   587,339  (85.14%)
        blank segments skipped              603,856  (87.54%)
        blank segments kept as empty        606,387  (87.90%)
        union of the three                  622,849  (90.29%)

    Taking the union is only legitimate because the spellings do not COMPETE:
    across all 2,755,543 master records, the number where two spellings landed
    on two DIFFERENT ACRE parcels is ZERO. build_tarrant re-checks that on
    every run rather than trusting this paragraph, and drops any record where
    it stops being true.
    """
    mp = rec[slice(*TARRANT["map"])].strip()
    if not mp:
        return []
    blk = rec[slice(*TARRANT["block"])].strip()
    lot = rec[slice(*TARRANT["lot"])].strip()
    out = []
    for key in ("-".join((mp, blk, lot)) if all((mp, blk, lot)) else None,
                "-".join(p for p in (mp, blk, lot) if p) or None,
                "-".join((mp, blk, lot))):
        if key and key not in out:
            out.append(key)
    return out


def build_tarrant(zip_path: str, apns: set) -> tuple:
    """{account: apn} for every master record whose key IS an ACRE parcel.

    A key that does not match is DROPPED, not recorded as a near miss: this map
    is consumed as EXACT evidence, so a row in it is a claim that these two
    identifiers are the same property.
    """
    cfg, rl = TARRANT, TARRANT["record_length"]
    out, seen_keys, stats = {}, {}, {"records": 0, "no_map": 0, "no_acre_parcel": 0,
                                     "matched": 0, "key_collisions": 0, "ambiguous": 0}
    with zipfile.ZipFile(zip_path) as z, z.open(cfg["member"]) as fh:
        while True:
            raw = fh.read(rl)
            if len(raw) < rl:
                break
            rec = raw.decode("latin-1")
            stats["records"] += 1
            cands = [k for k in tarrant_keys(rec) if k in apns]
            if not cands:
                if not tarrant_keys(rec):
                    stats["no_map"] += 1
                else:
                    stats["no_acre_parcel"] += 1
                continue
            # THE GUARD THAT MAKES THE UNION LEGITIMATE. If two spellings of
            # one record's key name two different parcels, we cannot tell which
            # property the debt belongs to, and a wrong EXACT join is worse
            # than no join. Drop it and count it. This is zero on the
            # 2026-09-03 snapshot; it is checked, not assumed.
            if len({*cands}) > 1:
                stats["ambiguous"] += 1
                continue
            key = cands[0]
            acct = rec[slice(*cfg["account"])].strip()
            # Several tax accounts can sit on one parcel — a mobile home on a
            # lot, a split interest. That is not a collision to resolve; it is
            # many-to-one and the delinquency layer aggregates by parcel
            # anyway. Counted so the number is visible.
            if key in seen_keys:
                stats["key_collisions"] += 1
            seen_keys[key] = acct
            out[acct] = key
            stats["matched"] += 1
    stats["distinct_parcels"] = len(seen_keys)
    return out, stats


def write(county: str, mapping: dict, *, source: str, method: str, stats: dict) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{county}.json")
    doc = {
        "county": county,
        "built": date.today().isoformat(),
        "source": source,
        "method": method,
        "stats": stats,
        "map": mapping,
    }
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, path)
    return path


if __name__ == "__main__":
    import pandas as pd
    county = sys.argv[1] if len(sys.argv) > 1 else "Tarrant"
    if county != "Tarrant":
        raise SystemExit(f"no builder for {county} — a crosswalk is a county's own "
                         f"file saying both identifiers, not a pattern to generalise")
    snap = sys.argv[2] if len(sys.argv) > 2 else None
    if not snap:
        import glob
        hits = sorted(glob.glob(os.path.join(
            ROOT, "cad_local", "raw", "tax_delinquency", "48439", "*", "*.zip")))
        snap = hits[-1] if hits else None
    if not snap:
        raise SystemExit("no Tarrant snapshot under cad_local/raw/tax_delinquency/48439/")
    apns = set(pd.read_parquet(os.path.join(ROOT, "cad_local", "index", "Tarrant.parquet"),
                               columns=["apn"])["apn"].astype(str))
    print(f"ACRE Tarrant parcels: {len(apns):,}")
    mapping, stats = build_tarrant(snap, apns)
    cover = stats["distinct_parcels"] / len(apns)
    print(f"master records      : {stats['records']:,}")
    print(f"  no map number     : {stats['no_map']:,}")
    print(f"  key not an ACRE parcel: {stats['no_acre_parcel']:,}")
    print(f"  accounts mapped   : {stats['matched']:,}")
    print(f"  distinct parcels  : {stats['distinct_parcels']:,} "
          f"({100*cover:.2f}% of ACRE's Tarrant parcels)")
    stats["parcel_coverage"] = round(cover, 4)
    path = write(county, mapping, source=os.path.basename(snap),
                 method="Master.dat map-block-lot (offsets 168/176/181) == StratMap parcel id",
                 stats=stats)
    print(f"wrote {path}")
