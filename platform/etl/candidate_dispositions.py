#!/usr/bin/env python3
"""
candidate_dispositions — one line per inventory candidate saying what happened
to it between the inventory and the search: its acreage measures, the acreage
eligibility was decided on, whether it is in the index, its score and gates, and
whether the portal's own search returns it — and if not, the one reason why.

    python3 platform/etl/candidate_dispositions.py Burnet \
        [--query "Burnet County, 500 acres or larger, develop and sell lots"] [--threshold 85]

Reads data/inventory/<county>_candidates.csv, data/burnet/scores_dsl2.jsonl
(the committed scores) and the portal index (cad_local/index, through
criteria.funnel — the search itself, not a re-implementation of it). Writes
data/inventory/<county>_candidate_dispositions.csv and prints the tallies, and
fails loudly if the search and the dispositions disagree on any parcel.
"""
from __future__ import annotations
import argparse, csv, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import criteria as C                                                # noqa: E402


def disposition(acq, in_index: bool, gates_passed, score, in_search: bool, min_acres: float) -> str:
    """The one reason (pure; tested)."""
    if not in_index:
        return "not in the portal index"
    if acq is None or acq < min_acres:
        return f"excluded: acquisition acreage under {min_acres:g}"
    if gates_passed is False:
        return "excluded: blocked by a strategy gate"
    if score is None:
        return "excluded: not scored"
    return "in search" if in_search else "ERROR: meets every term but the search did not return it"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("county")
    ap.add_argument("--query", default=None); ap.add_argument("--threshold", type=float, default=85.0)
    ap.add_argument("--scores", default=os.path.join(ROOT, "data", "burnet", "scores_dsl2.jsonl"))
    a = ap.parse_args(argv)
    slug = a.county.lower()
    q = a.query or f"{a.county} County, 500 acres or larger, develop and sell lots"
    p = C.parse(q)
    min_acres = p["acres_min"] or 500.0
    con = C.connect()
    f = C.funnel(p, con=con)
    found = {r["apn"] for r in f["qualified_rows"]} | {r["apn"] for r in f["tier1"]}
    if f["qualified"] > len(f["qualified_rows"]):
        raise SystemExit(f"the search returned {f['qualified']} but listed {len(f['qualified_rows'])}; raise the row cap")
    fq = C.funnel(C.parse(q + f", score strictly above {a.threshold:g}"), con=con)
    above = {r["apn"] for r in fq["qualified_rows"]}
    scores = {json.loads(l)["apn"]: json.loads(l) for l in open(a.scores) if l.strip()}
    cands = list(csv.DictReader(open(os.path.join(ROOT, "data", "inventory", f"{slug}_candidates.csv"))))
    cols = '"parcel.gross_acres", "parcel.legal_acres", "parcel.acquisition_acres", "parcel.acquisition_acres_basis", "parcel.acres_discrepancy_pct", "score.dsl", "score.dsl_gates_passed"'
    rows, bad = [], []
    for c in cands:
        apn = c["prop_id"]
        ix = con.execute(f"select {cols} from parcels where county=? and apn=?", (a.county, apn)).fetchone()
        s = scores.get(apn) or {}
        poly, legal, acq, basis, disc, iscore, igates = ix if ix else (None,) * 7
        in_search = apn in found
        d = disposition(acq, ix is not None, igates, iscore, in_search, min_acres)
        if d.startswith("ERROR") or (in_search and not d == "in search"):
            bad.append(apn)
        if s and iscore is not None and abs(float(iscore) - float(s.get("score") or 0)) > 0.05:
            bad.append(f"{apn} index {iscore} vs committed {s.get('score')}")
        rows.append({"prop_id": apn, "inventory_status": c["status"], "measures_at_or_over_500": c["measures_over_threshold"],
                     "stratmap_legal_acres": c["stratmap_legal_acres"], "stratmap_gis_acres": c["stratmap_gis_acres"],
                     "polygon_acres": None if poly is None else round(poly, 3),
                     "acquisition_acres": None if acq is None else round(acq, 3), "acquisition_basis": basis or "",
                     "discrepancy_pct": disc, "material_discrepancy": bool(disc is not None and disc >= 10),
                     "in_index": ix is not None, "score_dsl2": iscore, "gates_passed": igates,
                     "blocking": ";".join(b["gate"] for b in s.get("blocking") or []),
                     "financial_status": (s.get("lots") or {}).get("financial_status", ""),
                     "in_search": in_search, f"above_{a.threshold:g}": apn in above, "disposition": d})
    out = os.path.join(ROOT, "data", "inventory", f"{slug}_candidate_dispositions.csv")
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    tally = {}
    for r in rows:
        tally[r["disposition"]] = tally.get(r["disposition"], 0) + 1
    print(json.dumps({"query": q, "parsed": p["understood"], "candidates": len(rows), "search_returned": f["qualified"],
                      "search_returned_outside_candidates": sorted(found - {r["prop_id"] for r in rows}),
                      "dispositions": tally, f"strictly_above_{a.threshold:g}": len(above),
                      "material_discrepancies": sum(r["material_discrepancy"] for r in rows), "disagreements": bad,
                      "file": os.path.relpath(out, ROOT)}, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
