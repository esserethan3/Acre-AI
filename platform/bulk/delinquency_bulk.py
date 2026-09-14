#!/usr/bin/env python3
"""
delinquency_bulk — what the county's tax collector says a parcel owes and has
not paid, from cad_local/<County>.delinquency.json (written by
platform/delinquency/cli.py update).
    python3 platform/bulk/delinquency_bulk.py --county Williamson [--dry-run]
    python3 platform/bulk/delinquency_bulk.py --all
For every parcel the collector's file names as delinquent or deferred:
    parcel.tax_delinquent      True — the collector's own file says taxes on
                               this parcel are delinquent (never inferred from
                               an unpaid balance: platform/delinquency/adapters
                               establishes it only under a named per-county
                               rule). Never False: absence is not a measurement
    parcel.tax_delinquency_status  DELINQUENT, DELINQUENT_TAX_SUIT, DEFERRED,
                               DELINQUENT_FORECLOSURE or DELINQUENT_TAX_SALE —
                               the worst standing among the parcel's records;
                               one taxing unit in suit makes the parcel in suit
    parcel.tax_delinquent_years    the tax years owed, oldest–newest
    parcel.tax_delinquent_year_count  how many tax years are owed
    parcel.tax_delinquent_base_due   the base tax still due, all years and
                               units, in the collector's own arithmetic
    parcel.tax_delinquent_total_due  base plus penalty, interest and fees,
                               where the collector publishes that figure;
                               absent where it does not — never a zero
    parcel.tax_deferred        True where collection is suspended under Tax
                               Code 33.06/33.065 (interest still accrues)
    parcel.tax_suit            True only where the collector CONFIRMS a suit
                               (a judgment date, an explicit suit column); a
                               cause number alone is "possible", below
    parcel.tax_suit_evidence   TAX_SUIT_CONFIRMED, TAX_SUIT_POSSIBLE,
                               NO_TAX_SUIT_EVIDENCE or UNKNOWN — what the
                               source actually supports about litigation
    parcel.tax_delinquency_match   EXACT (the collector's account IS the apn,
                               or the county states both) or HIGH (joined
                               through a legal description that names exactly
                               one account and one parcel)
    parcel.tax_delinquency_asof    the collector, the file and its date
For every parcel that file COULD have named — every parcel in a county whose
collector keys on the apn; only the crosswalk's parcels where a crosswalk was
the bridge:
    parcel.tax_delinquency_checked  the collector and the date of the file
                               that did not name this parcel. What that
                               means, and does not mean, is said on the
                               parcel's tax line: a parcel absent from a
                               collector's delinquent file may be paid, or
                               billed by a collector the file does not cover.
                               It is not a statement that taxes are current
A county without a delinquency artifact is left as it is and the pass says
so. The parcel-level summary this reads carries no owner name, mailing
address, situs or legal description — the type has no slot for them — so
none can reach the county file from here. A parcel whose records the
collector could not establish as delinquent (UNKNOWN, PAID, a balance on a
year the county has not called delinquent) is not in the artifact and gets
only the checked stamp.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "platform", "delinquency"))
import cadio                                                       # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
FIELDS = ("parcel.tax_delinquent", "parcel.tax_delinquency_status", "parcel.tax_delinquent_years",
          "parcel.tax_delinquent_year_count", "parcel.tax_delinquent_base_due", "parcel.tax_delinquent_total_due",
          "parcel.tax_deferred", "parcel.tax_suit", "parcel.tax_suit_evidence", "parcel.tax_delinquency_match",
          "parcel.tax_delinquency_asof", "parcel.tax_delinquency_checked")
# The statuses that mean the collector has SAID something adverse. Everything
# else — UNKNOWN, PAID, NO_DELINQUENCY_FOUND, CURRENT_BALANCE — never reaches a
# parcel as a claim, and the aggregate does not write them; this list is the
# pass refusing to stamp them even if some future artifact did.
ADVERSE = ("DEFERRED", "DELINQUENT", "DELINQUENT_TAX_SUIT", "DELINQUENT_FORECLOSURE", "DELINQUENT_TAX_SALE")


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def source_line(county: str, meta: dict, registry_entry: dict | None) -> str:
    """The collector, the product and the date — one shape for every county,
    so a reader can tell at a glance whose file said it and how old it is."""
    e = registry_entry or {}
    who = ((e.get("primary_collector") or {}).get("name") or f"{county} County tax collector").strip()
    what = ((e.get("delinquency_source") or {}).get("source_name") or "delinquent tax file").strip()
    when = meta.get("source_date") or (meta.get("retrieved_at") or "")[:10]
    return f"{who}, {what}" + (f", file of {when}" if when else "")


def stamps_for(p: dict, asof: str) -> dict:
    """The parcel.* fields for one ParcelDelinquency summary.

    A figure the collector does not publish is ABSENT, not zero: Williamson's
    export carries no penalty-and-interest total, and a $0 there would read as
    "nothing beyond the base tax", which nobody measured.
    """
    status = str(p.get("status") or "")
    if status not in ADVERSE:
        return {}
    out = {"parcel.tax_delinquency_status": status, "parcel.tax_delinquency_asof": asof}
    # Only ever True. A deferred-only parcel is not delinquent in the
    # ordinary sense and must not carry a False that reads as "checked and
    # clear" — the status field says what it is.
    if status != "DEFERRED" or bool(p.get("tax_delinquent")):
        out["parcel.tax_delinquent"] = True
    oy, ny = p.get("oldest_delinquent_year"), p.get("newest_delinquent_year")
    if oy and ny:
        out["parcel.tax_delinquent_years"] = f"{oy}–{ny}" if oy != ny else str(oy)
    if p.get("delinquent_year_count"):
        out["parcel.tax_delinquent_year_count"] = int(p["delinquent_year_count"])
    base, total = _num(p.get("total_base_tax_due")), _num(p.get("total_amount_due"))
    if base is not None:
        out["parcel.tax_delinquent_base_due"] = round(base, 2)
    if total is not None:
        out["parcel.tax_delinquent_total_due"] = round(total, 2)
    if p.get("has_deferred_tax") or status == "DEFERRED":
        out["parcel.tax_deferred"] = True
    if p.get("has_tax_suit"):
        out["parcel.tax_suit"] = True
    if p.get("tax_suit_evidence"):
        out["parcel.tax_suit_evidence"] = str(p["tax_suit_evidence"])
    if p.get("match_confidence"):
        out["parcel.tax_delinquency_match"] = str(p["match_confidence"])
    return out


def checkable(county: str) -> set | None:
    """The parcels the collector's file could have named. None means every
    parcel in the county (the file keys on the apn itself); a set means only
    the parcels a crosswalk reaches — the rest were never looked up, and
    "not named" must not be stamped on them as though they had been."""
    try:
        import match as M
    except ImportError:
        return None
    xw = M.load_crosswalk(county)
    if not xw:
        return None
    return {str(v) for v in xw.values()}


def run(county: str, dry: bool = False, cad_dir: str = CAD) -> dict:
    path = os.path.join(cad_dir, f"{county}.json")
    art = os.path.join(cad_dir, f"{county}.delinquency.json")
    if not os.path.exists(art):
        return {"status": "no_artifact", "why": "no delinquency artifact on hand (platform/delinquency/cli.py update)"}
    t0 = time.time()
    with open(art, encoding="utf-8") as fh:
        doc = json.load(fh)
    meta, parcels = doc.get("_meta") or {}, doc.get("parcels") or {}
    entry = None
    try:
        import registry as R
        entry = R.load().get(county)
    except Exception:                                              # noqa: BLE001 — a missing registry costs the collector's name, not the run
        entry = None
    asof = source_line(county, meta, entry)
    could = checkable(county)
    was_gz = cadio.is_gzipped(path)
    data, st = cadio.read_lite(path, ())
    updates, n_del, n_def, n_suit, n_checked, n_unreached, not_in_file = {}, 0, 0, 0, 0, 0, 0
    for apn in data:
        p = parcels.get(apn)
        if p is not None:
            u = stamps_for(p, asof)
            if u:
                u["parcel.tax_delinquency_checked"] = asof
                updates[apn] = u
                n_del += bool(u.get("parcel.tax_delinquent")); n_def += bool(u.get("parcel.tax_deferred")); n_suit += bool(u.get("parcel.tax_suit"))
                continue
        if could is None or apn in could:
            updates[apn] = {"parcel.tax_delinquency_checked": asof}
            n_checked += 1
        else:
            n_unreached += 1
    for apn in parcels:
        if apn not in data:
            not_in_file += 1
    summary = {"status": "ok", "parcels": len(data), "delinquent": n_del, "deferred": n_def, "suit": n_suit,
               "checked_not_named": n_checked, "not_reachable_by_the_source": n_unreached,
               "named_but_not_in_county_file": not_in_file, "asof": asof,
               "coverage": "every parcel" if could is None else f"the crosswalk's {len(could):,} parcels"}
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
    counties = [a.county] if a.county else sorted(
        os.path.basename(p)[:-len(".delinquency.json")] for p in glob.glob(os.path.join(a.cad_dir, "*.delinquency.json"))) if a.all else []
    if not counties:
        ap.error("--county NAME or --all")
    for c in counties:
        s = run(c, a.dry_run, a.cad_dir)
        if s["status"] != "ok":
            print(f"{c:<14} delinquency {s['status']}  {s['why']}", flush=True); continue
        print(f"{c:<14} delinquency ok  {s['parcels']:>9,} parcels  delinquent {s['delinquent']:>7,}  deferred {s['deferred']:>6,}  "
              f"in suit {s['suit']:>6,}  checked, not named {s['checked_not_named']:>9,}  not reachable {s['not_reachable_by_the_source']:>8,}  "
              f"named but not in the county file {s['named_but_not_in_county_file']:>6,}  ({s['coverage']}; {s['asof']})  ({s['secs']}s)", flush=True)


if __name__ == "__main__":
    main()
