#!/usr/bin/env python3
"""
deeds_bulk — the deed record on every parcel, from the appraisal district's
own deed references (cad_local/<County>.deeds.json, platform/etl/deeds_refs.py)
and the recorded ownership history built over them
(cad_local/<County>.ownership.json, platform/etl/deeds_history.py).
    python3 platform/bulk/deeds_bulk.py --county Harris [--dry-run]
    python3 platform/bulk/deeds_bulk.py --all
For every parcel the district printed a deed reference for:
    parcel.deed_refs             how many deed references the appraisal district
                                 reports for the parcel — CAD-reported, unchecked
                                 against the clerk unless parcel.deed_index_rows says so
    parcel.deed_ref_latest       the latest date among those references (ISO)
    parcel.deed_ref_latest_kind  what the district's column calls that date:
                                 cad_sale_date, cad_deed_date or cad_recorded_date —
                                 none of them is the clerk's recording date until checked
    parcel.deed_ref_latest_id    the identifier printed beside it: the clerk's file
                                 number where a county rule reads it (Harris
                                 RP-YYYY-NNNNNN), otherwise the raw id or "vol V pg P"
    parcel.deed_ref_latest_id_kind  instrument_number | film_code | book_page |
                                 deed_number | unverified | none
    parcel.deed_ref_source       the district table the references came from
    parcel.deed_index_rows       clerk index rows matched to the parcel by instrument
                                 number (0 where none was retrieved)
    parcel.deed_transfers        recorded conveyances the matched rows support — a
                                 deed of trust, lien, release or easement never counts
    parcel.deed_latest_transfer  the file date of the latest supported conveyance
    parcel.deed_asof             which district file, retrieved when, the references
                                 came from
    parcel.deed_history_note     what is supported and what is not, in words; never
                                 a title opinion or a statement of current ownership
A parcel the district printed no reference for gets no stamp: absence of a
reference is not a fact about the parcel's title.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
FIELDS = ("parcel.deed_refs", "parcel.deed_ref_latest", "parcel.deed_ref_latest_kind", "parcel.deed_ref_latest_id", "parcel.deed_ref_latest_id_kind",
          "parcel.deed_ref_source", "parcel.deed_index_rows", "parcel.deed_transfers", "parcel.deed_latest_transfer", "parcel.deed_asof",
          "parcel.deed_history_note")
SOURCE_WORDS = {"hcad_deeds": "HCAD deeds table", "tad": "TAD PropertyData export", "pacs_sale": "the district's PACS sale table",
                "pacs_nal": "the district's PACS account table", "pacs_fixed": "the district's PACS appraisal export",
                "pde_sales": "the district's Property Data Export (sales)", "webprop_sale": "the district's web export (sales)",
                "dcad_account": "DCAD's account file", "dbf_parcel_layer": "the district's parcel layer with the roll on it",
                "gis_parcel_layer": "the district's GIS parcel layer",
                "pde_sales_portal": "the district's Property Data Export (sales), from its open-data portal"}


def asof_line(meta: dict) -> str:
    src = meta.get("source") or "the district's export"
    name = src.split("/")[-1].split("?")[0] or src
    when = (meta.get("retrieved") or "")[:10]
    return f"{name}, retrieved {when}" if when else name


def latest_ref(refs: list) -> dict | None:
    dated = [r for r in refs if r.get("date")]
    if not dated:
        return None
    return max(dated, key=lambda r: r["date"])


def ref_id(r: dict) -> tuple[str | None, str]:
    kind = r.get("id_kind") or "none"
    if r.get("instrument"):
        return r["instrument"], kind
    if r.get("id_raw") and kind != "none":
        return r["id_raw"], kind
    if r.get("book"):
        return f"vol {r['book']}" + (f" pg {r['page']}" if r.get("page") else ""), "book_page"
    return None, "none"


def stamps_for(rec: dict, hist: dict | None, asof: str) -> dict:
    refs = rec.get("refs") or []
    if not refs:
        return {}
    s = {"parcel.deed_refs": len(refs), "parcel.deed_asof": asof,
         "parcel.deed_ref_source": ", ".join(sorted({SOURCE_WORDS.get(r.get("src"), r.get("src") or "?") for r in refs}))}
    lr = latest_ref(refs)
    if lr:
        s["parcel.deed_ref_latest"] = lr["date"]
        s["parcel.deed_ref_latest_kind"] = lr.get("date_kind")
        rid, kind = ref_id(lr)
        if rid:
            s["parcel.deed_ref_latest_id"] = rid
        s["parcel.deed_ref_latest_id_kind"] = kind
    if hist:
        s["parcel.deed_index_rows"] = len(hist.get("linked") or [])
        s["parcel.deed_transfers"] = int(hist.get("conveyances") or 0)
        tr = [e for e in hist.get("events") or [] if e.get("kind") == "transfer" and e.get("confidence") != "conflict" and e.get("date")]
        if tr:
            s["parcel.deed_latest_transfer"] = max(e["date"] for e in tr)
        s["parcel.deed_history_note"] = hist.get("history_note")
    else:
        s["parcel.deed_index_rows"] = 0
        s["parcel.deed_transfers"] = 0
        n = len(refs)
        s["parcel.deed_history_note"] = (f"{n} CAD-reported deed reference{'s' if n != 1 else ''}, none yet checked against the county clerk's index; "
                                         f"no recorded transfer is asserted")
    return s


def run(county: str, dry: bool = False, cad_dir: str = CAD) -> dict:
    t0 = time.time()
    path = os.path.join(cad_dir, f"{county}.json")
    refs_path = os.path.join(cad_dir, f"{county}.deeds.json")
    if not os.path.exists(path):
        return {"status": "no_county_file"}
    if not os.path.exists(refs_path):
        return {"status": "no_refs", "why": f"{county}.deeds.json is not on disk — nothing inferred"}
    refs, _ = cadio.read(refs_path)
    meta = refs.pop("_meta", {})
    hist: dict = {}
    hp = os.path.join(cad_dir, f"{county}.ownership.json")
    if os.path.exists(hp):
        hist, _ = cadio.read(hp)
        hist.pop("_meta", None)
    asof = asof_line(meta)
    data, st = cadio.read_lite(path, ("parcel.deed_refs",))
    updates = {}
    for key in data:
        rec = refs.get(str(key))
        if not rec:
            continue
        s = stamps_for(rec, hist.get(str(key)), asof)
        if s:
            updates[key] = s
    n = len(data)
    if not dry:
        cadio.stamp(path, updates, st, drop=FIELDS)
    return {"status": "ok", "parcels": n, "stamped": len(updates), "share": round(len(updates) / n, 4) if n else None,
            "with_index_rows": sum(1 for u in updates.values() if u.get("parcel.deed_index_rows")),
            "with_transfers": sum(1 for u in updates.values() if u.get("parcel.deed_transfers")), "secs": round(time.time() - t0)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    counties = [a.county] if a.county else [os.path.basename(p)[:-len(".deeds.json")] for p in sorted(glob.glob(os.path.join(CAD, "*.deeds.json")))] if a.all else []
    if not counties:
        ap.error("--county or --all")
    for c in counties:
        print(c, json.dumps(run(c, a.dry_run), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
