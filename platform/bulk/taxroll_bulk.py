#!/usr/bin/env python3
"""
taxroll_bulk — exemptions and the open-space appraisal on every parcel, from
the appraisal district's own roll (cad_local/<County>.taxroll.json, written
by platform/etl/taxroll_import.py).
    python3 platform/bulk/taxroll_bulk.py --county Harris [--dry-run]
    python3 platform/bulk/taxroll_bulk.py --all
For every parcel whose account is in the district's export:
    parcel.exemptions          the exemptions on the account, comma-joined in
                               taxroll_import's vocabulary (HS,OV65,DV,TOT,AG …);
                               "" where the roll shows none — a measured none
    parcel.homestead           True where a residence homestead exemption is
                               on the account: the owner lives here
    parcel.tax_exempt          True where the account is totally exempt — a
                               public, charitable or religious owner, or under
                               the minimum taxable value
    parcel.special_appraisal   "open-space" where the land is appraised at
                               productivity value under Tax Code 23.51–23.60
                               (the 1-d-1 "ag exemption"; timber and wildlife
                               management are the same appraisal), else "none"
    parcel.ag_use_value        the productivity value the land is taxed on
    parcel.ag_market_value     the district's market value of the same land
    parcel.tax_savings_est     $/yr the special appraisal saves at the rate
                               of the parcel's known taxing units (landtax:
                               county, school district, city; special
                               districts not counted)
    parcel.rollback_est        the additional tax a change of use would owe:
                               three years' difference plus 5% a year interest
                               (Tax Code 23.55 as amended by HB 1743, 2019),
                               at today's values and rate — an estimate
    parcel.land_value          the roll's land value, ONLY where the county
                               file carries none (StratMap prints no
                               LAND_VALUE for a third of the state); a value
                               the converter set is never overwritten
    parcel.land_value_per_acre land value over gross acres, wherever both
                               are known on a parcel the roll names
    parcel.taxroll_asof        the district, roll year and file date the
                               stamps came from
    parcel.taxroll_note        why something above is missing: the district's
                               own rows for the account disagreed, or several
                               accounts share the parcel key. A field they do
                               not agree on is left unstamped rather than
                               taken from whichever row loaded last
A county without a district export on hand is left as it is and the pass
says so — nothing is inferred from StratMap's state class, which is blank
in most counties and misses open-space land where it is filled. A parcel in
the county file but not in the export (a new account, a split) gets no
stamp. The estimate is an estimate: the district's rollback bill uses the
rates and values of each of the three years, and a homestead's school-tax
ceiling and cap are not modelled.
"""
from __future__ import annotations
import argparse, glob, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
import landtax                                                     # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
FIELDS = ("parcel.exemptions", "parcel.homestead", "parcel.tax_exempt", "parcel.special_appraisal", "parcel.ag_use_value",
          "parcel.ag_market_value", "parcel.tax_savings_est", "parcel.rollback_est", "parcel.taxroll_asof", "parcel.taxroll_note")
ROLLBACK_YEARS = 3          # Tax Code 23.55(a): the three tax years preceding the change of use
ROLLBACK_INTEREST = 0.05    # 23.55(a): 5% a year from the date each year's tax would have been due
ROLLBACK_FACTOR = sum(1.0 + ROLLBACK_INTEREST * y for y in range(1, ROLLBACK_YEARS + 1))   # 3.30 × one year's difference


def rate_for(county: str, in_city, school_district) -> float | None:
    """The parcel's known units' total rate per $100, or None where landtax has no county."""
    t = landtax.rates_for(county, in_city, school_district)
    return t["total"] if t else None


def source_line(meta: dict) -> str:
    """Where a stamp came from, in words, for the customer: which district's
    file, which roll year, and the date of the file itself.

    One shape for every district, so nothing reads as "spreadsheet roll roll
    2026" and nothing has to be guessed at:

        HCAD, 2026 roll, file of 2026-07-22
        PACS export, fixed width, 2026 roll, file of 2026-07-19
    """
    d = meta.get("district") or "the district"
    m = re.match(r"(?i)^.*?appraisal district\s*\((.*)\)\s*$", d)
    label = (m.group(1) if m else d).strip()
    year = f", {meta['roll_year']} roll" if meta.get("roll_year") else ""
    return f"{label}{year}, file of {meta.get('as_of', '?')}"


def stamps_for(rec: dict, tr: dict, rate: float | None, asof: str) -> dict:
    """The parcel's stamps from its tax-roll record.

    A field the record does not carry is NOT stamped. That matters since the
    importer began dropping fields its source rows disagree about: reading an
    absent `sa` as "none" would turn "the district's rows do not agree
    whether this land is appraised at productivity value" into the confident
    claim that it is not, and an absent `tot` into "not exempt". Both are
    exactly the fabrication this whole repair exists to stop, so an absent
    field stays unstamped and the parcel keeps whatever is known about it —
    which is nothing.
    """
    ex = tr.get("ex")
    out = {"parcel.taxroll_asof": asof}
    if "tot" in tr:
        out["parcel.tax_exempt"] = bool(tr["tot"])
    if "sa" in tr:
        out["parcel.special_appraisal"] = tr["sa"] or "none"
    if tr.get("note"):
        out["parcel.taxroll_note"] = str(tr["note"])
    if ex is not None:                                           # None: the export names no exemptions at all — say nothing, not "none"
        out["parcel.exemptions"] = ",".join(ex); out["parcel.homestead"] = "HS" in ex
    have_land = isinstance(rec.get("parcel.land_value"), (int, float)) and rec["parcel.land_value"] > 0
    if not have_land and isinstance(tr.get("land"), (int, float)) and tr["land"] > 0:
        out["parcel.land_value"] = float(tr["land"]); have_land = True
    land_now = out.get("parcel.land_value", rec.get("parcel.land_value"))
    acres = rec.get("parcel.gross_acres")
    if have_land and isinstance(acres, (int, float)) and acres > 0:
        out["parcel.land_value_per_acre"] = round(float(land_now) / float(acres))
    if out.get("parcel.special_appraisal") == "open-space":
        agu, agm = tr.get("agu"), tr.get("agm")
        if agu is not None:
            out["parcel.ag_use_value"] = float(agu)
        if agm is not None:
            out["parcel.ag_market_value"] = float(agm)
            if agu is not None and rate and agm > agu:
                saving = (agm - agu) * rate / 100.0
                out["parcel.tax_savings_est"] = round(saving)
                out["parcel.rollback_est"] = round(saving * ROLLBACK_FACTOR)
    return out


def run(county: str, dry: bool = False, cad_dir: str = CAD) -> dict:
    path = os.path.join(cad_dir, f"{county}.json"); roll = os.path.join(cad_dir, f"{county}.taxroll.json")
    if not os.path.exists(roll):
        return {"status": "no_export", "why": "no district roll export on hand (taxroll_import.py)"}
    t0 = time.time()
    with open(roll, encoding="utf-8") as fh:
        tax = json.load(fh)
    meta = tax.pop("_meta", {})
    asof = source_line(meta)
    was_gz = cadio.is_gzipped(path)
    data, st = cadio.read_lite(path, ("parcel.in_city", "parcel.school_district", "parcel.land_value", "parcel.gross_acres"))
    updates, n_sa, n_tot, n_hs, n_roll, unmatched, n_amb, n_land = {}, 0, 0, 0, 0, 0, 0, 0
    rates = {}
    for apn, r in data.items():
        tr = tax.get(apn)
        if tr is None:
            unmatched += 1
            continue
        key = (r.get("parcel.in_city"), r.get("parcel.school_district"))
        if key not in rates:
            rates[key] = rate_for(county, key[0], key[1])
        u = stamps_for(r, tr, rates[key], asof)
        updates[apn] = u
        n_sa += u.get("parcel.special_appraisal") == "open-space"; n_tot += bool(u.get("parcel.tax_exempt")); n_hs += bool(u.get("parcel.homestead"))
        n_roll += "parcel.rollback_est" in u
        n_amb += "parcel.taxroll_note" in u
        n_land += "parcel.land_value" in u
    summary = {"status": "ok", "parcels": len(data), "stamped": len(updates), "unmatched": unmatched, "open_space": n_sa,
               "rollback_estimated": n_roll, "total_exempt": n_tot, "homestead": n_hs, "ambiguous": n_amb, "land_value_filled": n_land, "asof": asof}
    if not dry:
        cadio.stamp(path, updates, st, drop=FIELDS)
        if was_gz:
            cadio.compress(path)
    summary["secs"] = round(time.time() - t0)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=CAD)
    a = ap.parse_args()
    counties = [a.county] if a.county else sorted(os.path.basename(p)[:-len(".taxroll.json")] for p in glob.glob(os.path.join(a.cad_dir, "*.taxroll.json"))) if a.all else []
    if not counties:
        ap.error("--county NAME or --all")
    for c in counties:
        s = run(c, a.dry_run, a.cad_dir)
        if s["status"] != "ok":
            print(f"{c:<14} taxroll {s['status']}  {s['why']}", flush=True); continue
        print(f"{c:<14} taxroll ok  {s['parcels']:>9,} parcels  stamped {s['stamped']:>9,}  not in the export {s['unmatched']:>7,}  "
              f"open-space {s['open_space']:>7,} (rollback estimated on {s['rollback_estimated']:,})  totally exempt {s['total_exempt']:>7,}  "
              f"homestead {s['homestead']:>9,}  land value filled {s.get('land_value_filled', 0):>7,}  {s['asof']}  ({s['secs']}s)", flush=True)


if __name__ == "__main__":
    main()
