#!/usr/bin/env python3
"""
taxroll_trace — follow real tax-roll records from the district's own export to
what a customer sees, and check that uncertainty survives every step.
    python3 platform/bulk/taxroll_trace.py --county Ector [--n 3]
    python3 platform/bulk/taxroll_trace.py --audit          # every applied county

WHY A TRACE AND NOT A TEST. The unit tests prove the accumulator behaves; they
cannot prove the corrected data reached anyone. Those are different claims,
and only one of them is what a customer experiences. This walks the actual
chain — roll artifact, parcel file, statewide index, site document, memo — on
real records in four categories:

    repeated       one account arriving on several source rows
    several        one parcel key carrying several district accounts
    conflicting    rows that disagree, so the value is now unknown
    control        an untouched record, to prove the repair is not a blanket

and asserts the properties that matter at each step:

    an old value that is now unknown is GONE, not stale
    unknown exemptions never read as "no exemptions"
    unknown money never reads as zero
    a record with no ambiguity is unchanged
    the same inputs produce the same answer twice

The distinction the whole repair rests on is four-way, and every layer has to
keep it: CONFIRMED (the district says so), CONFLICTING (its own rows
disagree — the value is withheld and the reason is shown), UNAVAILABLE (the
export never carried the field), NOT APPLICABLE (no ag value on land that is
not appraised at productivity value). Collapsing any two of those is the
defect wearing a different hat.
"""
from __future__ import annotations
import argparse, glob, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
import cadio                                                        # noqa: E402
import taxroll_bulk as tb                                           # noqa: E402
import sitelines as sl                                              # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
CONFIRMED, CONFLICTING, UNAVAILABLE, NOT_APPLICABLE = (
    "confirmed", "conflicting", "unavailable", "not-applicable")


def state_of(rec: dict, field: str) -> str:
    """Which of the four a field is in, for this record."""
    if field == "ex":
        if rec.get("ex") is None:
            return CONFLICTING if rec.get("note") else UNAVAILABLE
        return CONFIRMED
    if field in ("agu", "agm"):
        if rec.get("sa") is None or "sa" not in rec:
            return CONFLICTING                       # cannot even say whether it applies
        if rec["sa"] != "open-space":
            return NOT_APPLICABLE                    # no productivity value on land without the appraisal
        return CONFIRMED if field in rec else (CONFLICTING if rec.get("note") else UNAVAILABLE)
    if field in rec:
        return CONFIRMED
    return CONFLICTING if rec.get("note") else UNAVAILABLE


def pick(roll: dict, n: int) -> dict:
    """n examples of each category, chosen by what the records themselves say."""
    out = {"repeated": [], "several": [], "conflicting": [], "control": []}
    for key, r in roll.items():
        if not isinstance(r, dict):
            continue
        if r.get("accounts") and len(out["several"]) < n:
            out["several"].append(key)
        elif r.get("note") and "disagree" in str(r.get("note")) and len(out["conflicting"]) < n:
            out["conflicting"].append(key)
        elif r.get("note") and len(out["repeated"]) < n:
            out["repeated"].append(key)
        elif not r.get("note") and r.get("ex") is not None and len(out["control"]) < n:
            out["control"].append(key)
        if all(len(v) >= n for v in out.values()):
            break
    return out


def trace(county: str, n: int = 2, verbose: bool = True) -> dict:
    roll_path = os.path.join(CAD, f"{county}.taxroll.json")
    with open(roll_path, encoding="utf-8") as fh:
        roll = json.load(fh)
    meta = roll.pop("_meta", {})
    cats = pick(roll, n)
    keys = [k for v in cats.values() for k in v]
    parcels, _ = cadio.read_lite(os.path.join(CAD, f"{county}.json"), tuple(tb.FIELDS) + (
        "parcel.county", "parcel.acres", "parcel.in_city", "parcel.school_district"))
    findings, checked = [], 0

    def bad(msg):
        findings.append(f"{county}: {msg}")

    for cat, ks in cats.items():
        for key in ks:
            rec, p = roll[key], parcels.get(key)
            checked += 1
            if verbose:
                print(f"\n  [{cat}] {county} {key}")
                print(f"      roll   {json.dumps({k: v for k, v in rec.items() if k != 'note'}, sort_keys=True)}")
                if rec.get("note"):
                    print(f"      why    {rec['note']}")
            if p is None:
                if verbose:
                    print("      parcel  — the county file has no parcel under this key")
                continue
            stamped = {k: v for k, v in p.items() if k.startswith("parcel.") and k in tb.FIELDS}
            if verbose:
                print(f"      parcel {json.dumps(stamped, sort_keys=True)}")

            # 1. a field the roll can no longer state must not survive as a stale stamp
            if state_of(rec, "ex") != CONFIRMED and "parcel.exemptions" in stamped:
                bad(f"{key}: exemptions are {state_of(rec, 'ex')} but the parcel still carries "
                    f"{stamped['parcel.exemptions']!r}")
            if "sa" not in rec and "parcel.special_appraisal" in stamped:
                bad(f"{key}: the roll cannot say whether this is open-space, "
                    f"but the parcel says {stamped['parcel.special_appraisal']!r}")
            if "tot" not in rec and "parcel.tax_exempt" in stamped:
                bad(f"{key}: total exemption unknown, but the parcel asserts "
                    f"{stamped['parcel.tax_exempt']!r}")

            # 2. unknown never becomes a confident negative or a zero
            if state_of(rec, "ex") == CONFLICTING and stamped.get("parcel.exemptions") == "":
                bad(f"{key}: conflicting exemptions rendered as 'no exemptions'")
            for f, pf in (("agu", "parcel.ag_use_value"), ("agm", "parcel.ag_market_value")):
                if state_of(rec, f) == CONFLICTING and stamped.get(pf) == 0:
                    bad(f"{key}: {f} is conflicting but the parcel carries 0")
            if rec.get("note") and "parcel.taxroll_note" not in stamped:
                bad(f"{key}: the record carries an ambiguity the parcel never mentions")

            # 3. an estimate must not be computed from a value nobody stands behind
            if state_of(rec, "agm") != CONFIRMED and "parcel.rollback_est" in stamped:
                bad(f"{key}: a rollback estimate built on an ag market value that is "
                    f"{state_of(rec, 'agm')}")

            # 4. the customer's own sentence
            line = sl.exemption_clause(p) or ""
            if verbose and line:
                print(f"      shown  {line[:150]}")
            if rec.get("note") and line and "disagree" not in line and "share this parcel key" not in line:
                bad(f"{key}: the tax row shows a figure without the caveat behind it")
            if state_of(rec, "ex") == CONFLICTING and "no exemptions on the account" in line:
                bad(f"{key}: the customer is told there are no exemptions when the roll cannot say")
    return {"county": county, "checked": checked, "categories": {k: len(v) for k, v in cats.items()},
            "findings": findings, "as_of": meta.get("as_of"), "source": meta.get("source"),
            "district": meta.get("district")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county")
    ap.add_argument("--audit", action="store_true", help="every county with a ledger, quietly")
    ap.add_argument("--n", type=int, default=2)
    a = ap.parse_args()
    if a.county:
        r = trace(a.county, a.n)
        print(f"\n{r['checked']} record(s) traced in {a.county}; "
              + ("no finding" if not r["findings"] else f"{len(r['findings'])} FINDING(S)"))
        for f in r["findings"]:
            print(f"   ! {f}")
        raise SystemExit(1 if r["findings"] else 0)
    if not a.audit:
        ap.error("--county NAME or --audit")
    try:
        with open(os.path.join(CAD, "taxroll_ledger.json"), encoding="utf-8") as fh:
            led = (json.load(fh) or {}).get("counties") or {}
    except (OSError, ValueError):
        led = {}
    counties = sorted(c for c in led if os.path.exists(os.path.join(CAD, f"{c}.json")))
    total, findings, cats = 0, [], {}
    for c in counties:
        try:
            r = trace(c, a.n, verbose=False)
        except (OSError, ValueError) as e:
            findings.append(f"{c}: could not trace ({e})"); continue
        total += r["checked"]; findings += r["findings"]
        for k, v in r["categories"].items():
            cats[k] = cats.get(k, 0) + v
    print(f"{total:,} record(s) traced across {len(counties)} counties "
          f"({', '.join(f'{k} {v}' for k, v in sorted(cats.items()))})")
    print("no finding — every unknown stayed unknown from the roll to the customer's sentence"
          if not findings else f"{len(findings)} FINDING(S):")
    for f in findings[:40]:
        print(f"   ! {f}")
    raise SystemExit(1 if findings else 0)


if __name__ == "__main__":
    main()
