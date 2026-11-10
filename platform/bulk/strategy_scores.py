#!/usr/bin/env python3
"""
strategy_scores — score a list of parcels for develop-and-sell-lots with the
portal's own function (strategyscore.develop_lots) and write a durable,
license-clean record of the result.

    python3 platform/bulk/strategy_scores.py --county Burnet \
        --apns data/inventory/burnet_candidate_apns.txt \
        --inventory data/inventory/burnet_candidates.csv \
        --out data/burnet/scores_dsl2.jsonl [--cad cad_local/Burnet.json] [--threshold 85]

One JSON line per parcel: the model version, score, heuristic uncertainty range, gates,
every component (weight, value used, imputed or not, confidence), the lot test
(verdict, why, the products tried with lots, street right-of-way, sell-out,
required price and the asking band), the deductions, the unknowns, and the
inputs that decided the measurement questions (slope and its method, water
strategy and CCN share, flood measured or not, frontage). Acreage is the
district's legal acreage from the public StratMap layer (the inventory), with
the polygon's own area beside it — no licensed roll value (owner, address,
assessed value) is written, so the file can live in git; see
docs/data-licensing.md. The score is computed from the full record, which does
read the assessed land value, and says so in `inputs_licensed`.

--threshold prints how many score STRICTLY above it, which is the question the
search's "score above N" answers.
"""
from __future__ import annotations
import argparse, csv, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    sys.path.insert(0, _p)
import cadio                                                       # noqa: E402
import strategyscore as ss                                          # noqa: E402

# evidence rows that would carry a licensed roll value verbatim
_LICENSED_ITEMS = ("assessed land value", "land value")


def _years_band(y) -> str:
    y = float(y)
    return "under 5 years" if y < 5 else "5–15 years" if y < 15 else "15–30 years" if y < 30 else "30+ years"


def _scrub(text: str) -> str:
    """'held 36y' is a Regrid sale date in another form; the file says the band."""
    return re.sub(r"held (\d+(?:\.\d+)?)y", lambda m: f"held {_years_band(m.group(1))}", text)


def _row(e: dict) -> dict:
    if "transfer" in str(e.get("item", "")).lower() and isinstance(e.get("value"), (int, float)):
        return dict(e, value=_years_band(e["value"]), treatment=(e.get("treatment") or "") + " (banded here; the score read the exact figure)")
    return e


def clean(p: dict, legal_acres: float | None) -> dict:
    """The license-clean line for one payload: no roll value verbatim, and tenure (a sale
    date in another form) as a band."""
    comps = {k: {"weight": c["weight"], "value": c["value"], "used": c["used"], "imputed": c["imputed"],
                 "confidence": c["confidence"], "drivers": [_scrub(x) for x in c["drivers"]], "penalties": [_scrub(x) for x in c["penalties"]],
                 "evidence": [_row(e) for e in c["evidence"] if not any(w in str(e.get("item", "")).lower() for w in _LICENSED_ITEMS)]}
             for k, c in p["components"].items()}
    lots = dict(p["lots"])
    return {"apn": p["apn"], "county": p["county"], "strategy": p["strategy"], "model_version": p["model_version"],
            "legal_acres": legal_acres, "polygon_acres": (p.get("acreage") or {}).get("polygon_acres"),
            "acquisition_acres": p.get("acres"), "acreage": p.get("acreage"),
            "score": p["score"], "band": p["band"], "band_formula": p["band_formula"],
            "gates_passed": p["gates_passed"], "blocking": p["blocking"],
            "components": comps, "imputed": p["imputed"], "lots": lots,
            "deductions": [dict(d, text=_scrub(d["text"])) for d in p["deductions"]], "missing_data": p["missing_data"], "inputs": p["inputs"],
            "inputs_licensed": "the financial test reads the appraisal roll's assessed land value (Regrid export, tax year 2026); it is not written here",
            "scored": time.strftime("%Y-%m-%d")}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--county", required=True); ap.add_argument("--apns", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--inventory"); ap.add_argument("--cad"); ap.add_argument("--threshold", type=float, default=85.0)
    a = ap.parse_args()
    legal = {}
    if a.inventory:
        with open(a.inventory, newline="") as fh:
            for r in csv.DictReader(fh):
                try:
                    legal[r["prop_id"]] = float(r.get("stratmap_legal_acres") or r.get("primary_acres") or "nan")
                except ValueError:
                    pass
    data = cadio.load(a.cad or os.path.join(ROOT, "cad_local", f"{a.county}.json"))
    apns = open(a.apns).read().split()
    rows, missing = [], []
    for apn in apns:
        rec = data.get(apn)
        if not isinstance(rec, dict):
            missing.append(apn); continue
        rows.append(clean(ss.develop_lots(a.county, apn, rec), legal.get(apn)))
    rows.sort(key=lambda r: -(r["score"] or -1))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, default=str) + "\n")
    above = [r for r in rows if r["score"] is not None and r["score"] > a.threshold and r["gates_passed"]]
    fin = {}
    for r in rows:
        fin[r["lots"].get("verdict")] = fin.get(r["lots"].get("verdict"), 0) + 1
    print(f"{len(rows)} scored ({rows[0]['model_version'] if rows else '—'}), {len(missing)} not in the county file {missing[:10]}; "
          f"max {rows[0]['score'] if rows else '—'}; strictly above {a.threshold:g} with gates passed: {len(above)}; "
          f"financial verdicts {fin}")


if __name__ == "__main__":
    main()
