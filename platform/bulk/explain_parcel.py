#!/usr/bin/env python3
"""
explain_parcel — why this parcel is a lead, or precisely why it is not.

    python3 platform/bulk/explain_parcel.py --county Llano --apn 20838-000-0020-1

The digest answers "what should I look at". This answers the question a buyer
asks thirty seconds later: "why is THIS one on the list, and why isn't the one
I already like?" It reads only what the pipeline already wrote — the CAD row,
the enrichment, the screen, the vet, the TCAD refinement — and reports each
stage with the actual number against the threshold that governs it.

It imports value_screen's own constants and predicates rather than restating
them, because an explainer that drifts from the screen is worse than none: it
would defend decisions the screen did not make.

Owner names are not printed. The motivation signals the screen derives from
ownership (entity, out-of-state, tenure) are, because those are what the
product actually reasons about.
"""

from __future__ import annotations
import argparse, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))

from value_screen import (_unbuildable, band_of, band_label, PUBLIC_OWNER,   # noqa: E402
                          AG_ARTIFACT_VPA, ANY_ARTIFACT_VPA, RATIO_FLOOR,
                          MIN_COMPS)
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
from sitelines import LINES                                                 # noqa: E402
import cadio                                                                # noqa: E402


def _load(county: str, suffix: str) -> dict:
    p = os.path.join(ROOT, "cad_local", f"{county}{suffix}")
    if not os.path.exists(p):
        return {}
    return cadio.load(p)                       # county files may be gzipped at rest


def explain(county: str, apn: str) -> list[str]:
    """The report as lines. Pure given the on-disk state; unit-tested shape."""
    # One record from a county that streams past, not eight gigabytes of Bexar loaded whole.
    cp = os.path.join(ROOT, "cad_local", f"{county}.json")
    rec = next((r for a, r in cadio.iter_records(cp) if a == apn), None) if os.path.exists(cp) else None
    out = [f"{county} · APN {apn}", "=" * (len(county) + len(apn) + 9)]
    if rec is None:
        return out + ["", "NOT IN THE COUNTY FILE. Either the APN is wrong, or this",
                      "county has not been pulled/converted yet."]
    assert isinstance(rec, dict), f"{cp}: the record under {apn} is not an object"

    screen = _load(county, ".value_screen.json")
    rows = screen.get("parcels", {})
    targets = {t["apn"]: t for t in screen.get("targets", [])}
    enrich = (_load(county, ".enrichment.json") or {}).get("parcels", {})
    vet = (_load(county, ".vet.json") or {}).get("parcels", {}).get(apn)
    tcad = (_load(county, ".tcad_refine.json") or {}).get("parcels", {}).get(apn)

    acres = rec.get("parcel.gross_acres")
    val = rec.get("parcel.land_value") or rec.get("_mkt_value")
    legal = str(rec.get("_legal") or "")
    out += ["", "THE PARCEL",
            f"  acreage        {acres if acres is not None else '—'}",
            f"  assessed       {('$%s' % f'{val:,.0f}') if val else '— (no value on record)'}",
            f"  $/acre         {('$%s' % f'{val/acres:,.0f}') if (val and acres) else '—'}",
            f"  legal          {legal[:70] or '—'}",
            f"  centroid       {rec.get('location.lat')}, {rec.get('location.lon')}"]

    flags = [f for f, on in (("entity owner", rec.get("ownership.owner_is_entity")),
                             ("out of state", rec.get("ownership.owner_out_of_state")))
             if on]
    ten = rec.get("ownership.tenure_years")
    if ten:
        flags.append(f"held {ten:.0f} yrs")
    if flags:
        out.append(f"  ownership      {', '.join(flags)}")

    # The intake passes, in the same sentences the map uses (sitelines is the
    # one renderer), so this report and the popup cannot disagree. A pass
    # that has not run on this county leaves its line out — absence here is
    # "unmeasured", never "none".
    site = [(k, fn({**rec, "parcel.county": county})) for k, fn in LINES.items()]
    site = [(k, v) for k, v in site if v]
    if site:
        out += ["", "THE SITE (intake passes)"]
        out += [f"  {k:<14} {v}" for k, v in site]
    else:
        out += ["", "THE SITE", "  no intake pass has run on this county yet (bulk/intake_chain.py)"]

    # ---- stage 1: did it survive the pre-ranking filters? -----------------
    out += ["", "SCREEN"]
    stops = []
    if not val:
        stops.append("no assessed value on record (nothing to compare)")
    if rec.get("location.lat") is None:
        stops.append("no centroid — cannot place it in a neighborhood")
    if PUBLIC_OWNER.search(str(rec.get("_owner") or "")):
        stops.append("publicly owned — a park is not a lead")
    if (enrich.get(apn, {}).get("legal") or {}).get("partial_interest"):
        stops.append("legal description says partial interest")
    if _unbuildable(legal):
        stops.append("legal description confesses an encumbrance "
                     "(reserve / easement / open space / street / cemetery ...)")
    if val and acres:
        vpa = val / acres
        if acres >= 2 and vpa < ANY_ARTIFACT_VPA:
            stops.append(f"${vpa:,.0f}/ac on {acres:g} ac is a token value, not a market opinion")
        elif acres >= 10 and vpa < AG_ARTIFACT_VPA:
            stops.append(f"${vpa:,.0f}/ac on {acres:g} ac reads as an ag-productivity value")
    if stops:
        out.append("  EXCLUDED before ranking:")
        out += [f"    - {s}" for s in stops]
        return out

    row = rows.get(apn)
    if row is None:
        out.append("  not in the screened set (and no exclusion matched — the county "
                   "file may be newer than the screen; re-run value_screen)")
        return out

    b = band_of(acres) if acres else None
    out += [f"  size band      {band_label(b) if b is not None else '—'}",
            f"  neighborhood   {row['local_comps']} same-band comps "
            f"(need {MIN_COMPS})",
            f"  hood median    ${row['local_band_median_vpa']:,}/ac",
            f"  value ratio    {row['value_ratio']} "
            f"(need {RATIO_FLOOR} .. {screen.get('_params', {}).get('ratio_max', 0.55)})",
            f"  area rank      p{row['area_value_pct'] * 100:.0f} "
            f"(need p{screen.get('_params', {}).get('area_pct_min', 0.70) * 100:.0f}+)"]

    t = targets.get(apn)
    if t is None:
        why = []
        rmax = screen.get("_params", {}).get("ratio_max", 0.55)
        amin = screen.get("_params", {}).get("area_pct_min", 0.70)
        if row["value_ratio"] > rmax:
            why.append(f"not cheap enough: ratio {row['value_ratio']} > {rmax}")
        if row["value_ratio"] < RATIO_FLOOR:
            why.append(f"too cheap to be real: ratio {row['value_ratio']} < {RATIO_FLOOR}")
        if row["area_value_pct"] < amin:
            why.append(f"area is not top-value: p{row['area_value_pct']*100:.0f} < p{amin*100:.0f}")
        if row["local_comps"] < MIN_COMPS:
            why.append(f"too few comps: {row['local_comps']} < {MIN_COMPS}")
        out.append("  NOT A LEAD:")
        out += [f"    - {w}" for w in (why or ["below the acreage floor for this screen"])]
        return out

    out += ["", "IT IS A LEAD",
            f"  discount       {(1 - t['value_ratio']) * 100:.0f}% under its neighborhood",
            f"  the play       {t.get('play') or 'unknown'}"
            + (f" — {t['by_right_lots']} lots by right" if (t.get("by_right_lots") or 0) >= 2 else "")]
    if t.get("cluster_n"):
        out.append(f"  assemblage     {t['cluster_n']} leads in {t.get('subdivision') or 'this subdivision'}"
                   f", {t['cluster_acres']:g} ac combined")
    if t.get("edwards_recharge"):
        out.append("  zone           Edwards recharge — the stricter lot rule governs")

    out += ["", "ENGINE VET"]
    if not vet:
        out.append("  not vetted yet (run bulk/vet_leads.py) — absence is not CLEAR")
    else:
        out.append(f"  verdict        {vet['verdict']}")
        for b_ in vet.get("blocked_by") or []:
            out.append(f"    blocked by   {b_['gate']}: {b_.get('why') or ''}")
        if vet.get("assumed_water"):
            out.append(f"    assumes      {vet['assumed_water']}")
        if vet.get("unknown_gates"):
            out.append(f"    UNCHECKED    {', '.join(vet['unknown_gates'])} "
                       f"(no input for these — not passed, unknown)")
        for k, label in (("gcd", "district"), ("pgma", "PGMA"),
                         ("aquifer", "aquifer"), ("lcra_zone", "LCRA septic")):
            if vet.get(k):
                v = vet[k]
                out.append(f"  {label:<14} {', '.join(v) if isinstance(v, list) else v}")

    if tcad:
        out += ["", "TCAD LIVE CHECK", f"  status         {tcad.get('status')}"]
        if tcad.get("tcad_land_val") is not None:
            out.append(f"  land / imprv   ${tcad['tcad_land_val']:,} / ${tcad['tcad_imp_val']:,}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--apn", required=True)
    args = ap.parse_args()
    print("\n".join(explain(args.county, args.apn)))


if __name__ == "__main__":
    main()
