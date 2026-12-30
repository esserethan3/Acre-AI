#!/usr/bin/env python3
"""
site_memo — one parcel, every fact the platform holds on it, as a memo.
    python3 platform/etl/site_memo.py --county Llano --apn 12345 [--out memo.md]
    python3 platform/etl/site_memo.py --county Llano --from-leads value --top 10      # contacts/memos/<County>_<apn>.md each
The map popup answers "is this interesting"; the memo answers "should I buy
it" the way an acquisitions analyst would want it on one page: the verdict
(development score with its band and confidence, the three buyers' fits,
the price card with its evidence tier), the site (every intake row the
passes stamped, in the order a site walk would take), the card (what is
measured and what is not), the price (acquisition, implied value, spread,
the USDA floor), the county's gates with their citations, and what the
memo does not know. Nothing here is a guess: a row absent from the site is
a pass that has not run, and the memo says which.
Reads the county file (plain or gzipped) and the value screen, the market
file and the county rules where they exist. Licensed fields are never
printed: owner names, legal descriptions and vendor attributes stay out.
"""
from __future__ import annotations
import argparse, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                        # noqa: E402
import industrialscore as isc                                       # noqa: E402
from sitelines import LINES                                         # noqa: E402
from pricecard import price_card, load_market                       # noqa: E402
from personas import fits                                           # noqa: E402
from export_industrial_leads import screen_bands                    # noqa: E402
import leadfile                                                     # noqa: E402

ORDER = ("road", "highway", "traffic", "rail", "city", "zoning", "utilities", "fiber", "groundwater", "streams", "wetlands",
         "floodzones", "terrain", "soil", "geology", "landcover", "structures", "wildfire", "severe_weather", "hazard_index", "levees", "sea_level", "radon", "services", "schools", "growth", "project",
         "environment", "air", "protected", "historic", "mineral_sites", "aggregate_sites", "habitat", "incentives", "incentive_geography", "housing_market", "agriculture", "cropland", "evacuation", "tax", "deeds", "notes")
CARD_ROWS = ("flood_risk", "terrain", "road_access", "highway_access", "power", "water", "rail", "wetlands", "land_cover",
             "environment", "zoning")


def _money(v) -> str:
    return f"${v:,.0f}" if isinstance(v, (int, float)) else "—"


def _clip(v, n: int = 80) -> str:
    """A citation, clipped, and honest about having been clipped.

    str(x)[:80] cut "…no county carve-out found in the 2025 Llano County
    Subdivision Regulations" to "…found in the 2025", which reads as a whole
    citation ending on a year — and because the cut landed on a trailing space
    it also left two spaces before the date that follows. A reader cannot tell
    a clipped citation from a complete one unless it says so.
    """
    t = str(v or "").strip()
    return t if len(t) <= n else t[:n].rstrip() + "…"


def _gate_value(g: dict) -> str:
    """A gate node's value, or an em-dash where it has none.

    str(None) is "None", and the memo printed "`ossf_program` = None" on every
    parcel in a county carrying a node that records a FINDING rather than a
    figure — a county that runs its own OSSF programme, say. The finding is in
    the note beside it; the Python literal was never meant to be read by a
    buyer.
    """
    v = g.get("value")
    return "—" if v is None else str(v)[:60]


_SPEC: dict = {}


def _rules_spec() -> dict:
    """county_rules.yaml, with the days on which its documents were found unchanged (landspec.confirm), parsed once per
    version of the two files (path, mtime, size): it takes ~7 s, and a report must not pay that per county."""
    import yaml
    import gate_table as gt
    import landspec
    key = tuple((str(p), st.st_mtime_ns, st.st_size) for p in (gt.RULES, landspec.CHECKS)
                if os.path.exists(p) and (st := os.stat(p)))
    if _SPEC.get("key") != key:
        with open(gt.RULES, encoding="utf-8") as fh:
            _SPEC.update(key=key, spec=landspec.confirm(yaml.safe_load(fh) or {}))
    return _SPEC["spec"]


def gates_for(county: str) -> list[dict]:
    """The county's cited rule nodes from county_rules.yaml (gate_table.walk), or []."""
    try:
        import gate_table as gt
        spec = _rules_spec()
    except Exception:
        return []
    for c in spec.get("counties") or []:
        if str(c.get("name", "")).lower() == county.lower():
            rows: list = []
            gt.walk(c, "", rows)
            return rows
    return []


def memo(county: str, apn: str, rec: dict, market: dict | None, band: dict | None, gates: list[dict]) -> str:
    rec = dict(rec); rec["parcel.county"] = county
    ac = rec.get("parcel.gross_acres")
    sc = isc.score(rec)
    cd = isc.card(rec, sc)
    pc = price_card({"acres": ac, "land_value": rec.get("parcel.land_value") or rec.get("_mkt_value"), **(band or {})}, market, dev_score=sc.get("score"))
    ft = fits(rec)
    L = [f"# Site memo — {county} County, parcel {apn}", "",
         f"_{time.strftime('%Y-%m-%d')} · {ac:,.1f} acres · {isc.site_class(ac or 0)} · centroid {rec.get('location.lat'):.5f}, {rec.get('location.lon'):.5f}_" if isinstance(ac, (int, float)) else "", "",
         "## Verdict", ""]
    if sc.get("score") is not None:
        subs = sc["subscores"]; measured = [k for k, v in subs.items() if v.value is not None]
        L.append(f"- **Development score {sc['score']:.0f}/100**, band {sc['band'][0]:.0f}–{sc['band'][1]:.0f}, confidence {sc['confidence']:.0%} "
                 f"— scored on {len(measured)} of {len(subs)} sub-scores ({', '.join(f'{k} {subs[k].value:.0f}' for k in measured)})")
        for k in measured:
            for d in subs[k].drivers[:3]:
                L.append(f"  - {k}: {d}")
            for p_ in subs[k].penalties[:3]:
                L.append(f"  - {k}: ✗ {p_}")
    else:
        L.append("- **No development score**: " + "; ".join(sc.get("gates") or ["the engine did not score this parcel"]))
    for name, f in ft.items():
        if f.get("fit") is not None:
            L.append(f"- **{f['persona']}: fit {f['fit']:.0f}/100** on {f.get('measured_weight', 1):.0%} of the criteria"
                     + (f"; unmeasured: {', '.join(f['unmeasured'])}" if f.get("unmeasured") else "")
                     + (f"; penalties: {', '.join(f['penalties'][:3])}" if f.get("penalties") else ""))
        else:
            L.append(f"- **{f['persona']}: not a fit** — {f.get('why_none')}")
    if pc.get("tier"):
        acq, imp = pc.get("estimated_acquisition") or {}, pc.get("comparable_implied_value") or {}
        L.append(f"- **Price** ({pc['tier']}): acquisition {_money(acq.get('value'))} ({acq.get('basis')}); implied {_money(imp.get('value'))}"
                 + (f" ({imp.get('basis')})" if imp.get("basis") else "")
                 + (f"; spread {_money(pc['spread'])} ({pc['spread_pct']:+.0f}%)" if pc.get("spread") is not None else "")
                 + (f"; ACQUISITION SCORE {pc['acquisition_score']:.0f}/100 — {pc['label']}" if pc.get("acquisition_score") is not None else "")
                 + f". Evidence: {pc.get('provenance')}")
        if pc.get("usda_floor"):
            L.append(f"  - {pc['usda_floor']}")
    else:
        L.append(f"- **Price**: {pc.get('why_none', 'no price card')}")
    L += ["", "## The site", ""]
    absent = []
    for key in ORDER:
        fn = LINES.get(key)
        if not fn:
            continue
        line = fn(rec)
        if line:
            L.append(f"- **{key}**: {line}")
        else:
            absent.append(key)
    for key, fn in LINES.items():
        if key not in ORDER:
            line = fn(rec)
            if line:
                L.append(f"- **{key}**: {line}")
    L += ["", "## The card", ""]
    for k in CARD_ROWS:
        v = cd.get(k)
        if v:
            L.append(f"- **{k.replace('_', ' ')}**: {v}")
    if cd.get("not_measured"):
        L.append(f"- **not measured**: {', '.join(cd['not_measured'])}")
    ent = cd.get("potential_entitled_value")
    if ent:
        L.append(f"- **entitled value (assumption table, not a comp)**: {_money(ent.get('value'))} — {ent.get('basis')}")
    L += ["", "## The county's gates", ""]
    if gates:
        bad = [g for g in gates if (g.get("status") or "") != "VERIFIED"]
        L.append(f"{len(gates)} cited rule nodes for {county} County; {len(bad)} not verified"
                 + (": " + ", ".join(f"`{g['path']}` ({g.get('status') or '—'})" for g in bad[:8]) if bad else "") + ".")
        L.append("Load-bearing ones:")
        for g in gates:
            if str(g.get("severity") or "").upper() in ("MATERIAL", "BLOCKING"):
                # Two joins that only misbehave when a part is missing, and a
                # node that records a finding rather than a figure is exactly
                # the node that has missing parts. An absent value used to
                # print "= — —" (the em-dash standing in for the value, then
                # the em-dash separating it from the status), and an absent
                # source_type left two spaces where it would have been.
                _val = _gate_value(g)
                _src = " ".join(x for x in (g.get("source_type"), _clip(g.get("source"))) if x)
                L.append(f"- `{g['path']}`"
                         + (f" = {_val}" if _val != "—" else " (no value — a finding, not a figure)")
                         + f" — {g.get('status') or 'status unrecorded'}"
                         + (f", {_src}" if _src else "")
                         + f" (as of {g.get('as_of') or 'no date on the instrument'})")
    else:
        L.append(f"No encoded rules for {county} County in county_rules.yaml — the lot-yield engine will not score here until they are.")
    L += ["", "## What this memo does not know", ""]
    if absent:
        L.append(f"- Rows without a stamp (the pass has not run here, or found nothing to say): {', '.join(absent)}.")
    L.append("- Every distance is straight-line; drive times are a later stage. A window at the centroid is not a survey of the tract.")
    L.append("- Texas is a non-disclosure state: without a licensed feed the price card is an assessed comparison capped at 70.")
    L.append("- Public-domain data with no recurring vendor licence fee; licensed fields are not printed. Sources: see docs/data-rights.md.")
    return "\n".join(L) + "\n"


def lead_apns(county: str, kind: str, top: int) -> list[str]:
    """The top N apns of the county's exported leads, in the export's rank
    order — industrial (leads_industrial_<County>.geojson) or value
    (leads_<County>.geojson); [] when the export is not on disk."""
    stem = "leads_industrial_" if kind == "industrial" else "leads_"
    app = os.path.join(ROOT, "platform", "app")
    cands = [leadfile.path_for(app, f"{stem}{c}") for c in (county, county.lower(), county.lower().replace(" ", "_"))]
    p = next((c for c in cands if c), None)     # the exports key the county in lower case; either format
    if p is None:
        return []
    feats = leadfile.load(p).get("features", [])
    feats.sort(key=lambda f: (f.get("properties") or {}).get("rank") or 10 ** 9)
    return [str((f.get("properties") or {}).get("apn")) for f in feats[:top] if (f.get("properties") or {}).get("apn")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--apn")
    ap.add_argument("--from-leads", choices=("industrial", "value"), help="memo the county's top exported leads instead of one apn")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--out"); ap.add_argument("--out-dir", help="with --from-leads: one memo file per parcel here")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    src = os.path.join(a.cad_dir, f"{a.county}.json")
    if not os.path.exists(src):
        sys.exit(f"no county file {src}")
    if not a.apn and not a.from_leads:
        ap.error("--apn APN or --from-leads industrial|value")
    apns = [a.apn] if a.apn else lead_apns(a.county, a.from_leads, a.top)
    if not apns:
        sys.exit(f"no {a.from_leads} leads exported for {a.county} — run the export first")
    wanted = set(apns)
    data = {apn: rec for apn, rec in cadio.iter_records(src) if apn in wanted}   # the county streams past; only the memo's parcels stay
    market, bands, gates = load_market(a.county), screen_bands(a.county), gates_for(a.county)
    if a.from_leads and not a.out_dir:
        a.out_dir = os.path.join(ROOT, "contacts", "memos")
    if a.out_dir:
        os.makedirs(a.out_dir, exist_ok=True)
    for apn in apns:
        rec = data.get(apn)
        if not isinstance(rec, dict):
            print(f"   no parcel {apn} in {a.county}"); continue
        text = memo(a.county, apn, rec, market.get(apn), bands.get(apn), gates)
        dest = a.out if (a.out and len(apns) == 1) else (os.path.join(a.out_dir, f"{a.county}_{apn}.md".replace("/", "_")) if a.out_dir else None)
        if dest:
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(text)
            print(f"wrote {dest}")
        else:
            sys.stdout.write(text)


if __name__ == "__main__":
    main()
