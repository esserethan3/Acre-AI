#!/usr/bin/env python3
"""
strategyscore — the develop-and-sell-lots score, one function, every reader.

    python3 strategyscore.py Burnet 59158 [--cad cad_local/Burnet.json]

The portal showed one score on its search list (readiness by use), a second
on the property page ("Industrial development score", industrialscore.py), and
the lot-yield engine's develop_and_sell_lots score lived only in batch exports.
A developer comparing the three could not tell which one the shortlist was
ranked by. This module is the single source for the third:

    develop_lots(county, apn, rec) -> the payload (score, band, model version,
        components with weight / value / confidence / evidence, deductions,
        assumptions, missing data, the lot products the financial test tried)
    index_fields(payload) -> the `score.dsl*` columns build_index writes, so the
        search can filter and rank on exactly the number the site page shows
    flags(rec) -> the derived inputs a record must carry for the index copy to
        score identically: owner-is-public and owner-on-record (names are not
        indexed — license), and the aquifer flags from data/overlays

`rec` is a cad_local record or an index row; both carry dotted field names.
The score is the one landscore.score() computes through score_to_db's
build_parcel — the same path the batch scorer and the audit used — so a number
here, in the index, on the site page and in the memo cannot disagree unless
the record under them differs. It is labelled "Develop and sell lots" and kept
apart from the industrial score everywhere it is shown.
"""
from __future__ import annotations
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
for _p in (ROOT, os.path.join(ROOT, "platform", "etl"), os.path.join(ROOT, "platform", "bulk")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

STRATEGY = "develop_and_sell_lots"
LABEL = "Develop and sell lots"
INDEX_FIELDS = ("score.dsl", "score.dsl_lo", "score.dsl_hi", "score.dsl_version", "score.dsl_gates_passed",
                "score.dsl_financial", "score.dsl_imputed", "score.dsl_unknowns")
FLAG_FIELDS = ("ownership.owner_public", "ownership.owner_on_record",
               "parcel.over_trinity_or_edwards", "parcel.over_edwards_recharge",
               "ownership.holding_class")

# NOT A DEVELOPMENT HOLDING (2026-10-08, statewide screen). The statewide run's
# best-case top 60 was mostly land no developer can buy to plat lots: a refinery
# carried on fourteen accounts, Corps of Engineers lake land, a railroad
# corridor, quarries, landfills, a conservancy preserve. A lot developer's
# screen gates these out, as it gates out public owners. Two sources, either
# sufficient, and a name or code we do not have never gates (the same asymmetry
# as PUBLICLY_OWNED):
#   - the appraisal district's state land-use category (PTAD), when EVERY code
#     on the account is commercial/industrial (F), utility or railroad (J),
#     mineral (G), personal property (L, N) or totally exempt (X). A ranch with
#     one commercial improvement (E1,F1) is still a ranch.
#   - the owner's name names a non-development holder: railroad, utility or
#     pipeline, waste, quarry/cement/aggregate, refinery/chemical, cemetery,
#     church, conservation trust, school or university, airport.
HOLDING_CODES = {"F": "commercial or industrial property", "J": "utility or railroad property",
                 "G": "mineral interest", "L": "business personal property", "N": "intangible property",
                 "X": "totally exempt property"}
import re as _re
NON_DEVELOPMENT_OWNER = [
    ("railroad", _re.compile(r"\bRAILWAY\b|\bRAIL ?ROAD (CO|COMPANY)\b|\bBNSF\b|UNION PACIFIC|KANSAS CITY SOUTHERN|\bRR CO\b", _re.I)),
    ("utility or pipeline", _re.compile(r"PIPE ?LINE|ELECTRIC (COOP|CO\b|COMPANY|DELIVERY|POWER)|POWER (CO\b|COMPANY|AUTHORITY)|TRANSMISSION|\bONCOR\b|CENTERPOINT|\bLCRA\b|ENERGY TRANSFER|KINDER MORGAN|GAS (CO\b|COMPANY|UTILIT)", _re.I)),
    ("waste or landfill", _re.compile(r"\bWASTE\b|DISPOSAL|LANDFILL|BROWNING[- ]FERRIS|REPUBLIC SERVICES", _re.I)),
    ("quarry, cement or aggregate", _re.compile(r"QUARR|AGGREGATE|CEMENT|CONCRETE (CO\b|COMPANY|PRODUCTS|MATERIALS|PLANT)|\b(WHITE|CHEMICAL) LIME\b|LIME (CO\b|COMPANY)|SAND (&|AND) GRAVEL|\bSILICA\b|\bTXI\b|VULCAN (MATERIALS|CONSTRUCTION)|MARTIN MARIETTA|HANSON AGGREGATES|HEIDELBERG MATERIALS|HOLCIM|LAFARGE|CEMEX|LHOIST", _re.I)),
    ("refinery or chemical plant", _re.compile(r"REFIN|PETROCHEM|CHEMICAL|\bEXXON|\bMOBIL\b|CHEVRON|PHILLIPS 66|VALERO|LYONDELL|\bBASF\b|MOTIVA|MARATHON PETROLEUM", _re.I)),
    ("cemetery or church", _re.compile(r"CEMETERY|\bCHURCH\b|DIOCESE|BAPTIST|METHODIST|CATHOLIC|LUTHERAN|PRESBYTERIAN|EPISCOPAL|\bMINISTR", _re.I)),
    ("conservation land", _re.compile(r"CONSERVANCY|LAND TRUST|CONSERVATION (FUND|TRUST|SOCIETY|INTERNATIONAL|FOUNDATION)|AUDUBON|WILDLIFE REFUGE|NATURE CENTER", _re.I)),
    ("school, university or institute", _re.compile(r"UNIVERSITY|\bCOLLEGE\b|INSTITUTE\b|\bACADEMY\b|BOARD OF REGENTS", _re.I)),
    ("airport", _re.compile(r"AIRPORT", _re.I)),
    ("industrial plant", _re.compile(r"\bSTEEL\b|SEMICONDUCTOR|MANUFACTURING|\bMFG\b|GENERATING|POWER PLANT", _re.I)),
]


def holding_class(rec: dict) -> str | None:
    """Why the account is not land a lot developer can buy, or None."""
    if "ownership.holding_class" in rec:
        return rec["ownership.holding_class"]
    codes = [c.strip().upper() for c in str(rec.get("parcel.state_land_use") or "").split(",") if c.strip()]
    if codes and all(c[:1] in HOLDING_CODES for c in codes):
        return f"appraisal class {codes[0]}: {HOLDING_CODES[codes[0][:1]]}"
    owner = str(rec.get("_owner") or "")
    for label, rx in NON_DEVELOPMENT_OWNER:
        if owner and rx.search(owner):
            return f"the owner is a non-development holder ({label})"
    return None
_state: dict = {}


def _spec():
    if "spec" not in _state:
        from landfeeds import load_live
        _state["spec"] = load_live(os.path.join(ROOT, "county_rules.yaml"))
    return _state["spec"]


def _overlays():
    if "ov" not in _state:
        from landoverlay import Overlays
        _state["ov"] = Overlays()
    return _state["ov"]


def _prepared(layer: str) -> tuple:
    """(prepared polygon, properties) for every feature of an overlay layer. The
    pure-Python point-in-polygon in landoverlay is 50 ms a parcel on the aquifer
    outcrops — the whole cost of scoring — so the same polygons are tested with
    shapely here when it is installed (it is wherever the index is built)."""
    key = "prep_" + layer
    if key not in _state:
        from shapely.geometry import shape
        from shapely.prepared import prep
        from shapely.strtree import STRtree
        feats = [f for f in _overlays()._layer(layer).get("features", []) if f.get("geometry")]
        geoms = [shape(f["geometry"]) for f in feats]
        _state[key] = (STRtree(geoms), [prep(g) for g in geoms], [f.get("properties") or {} for f in feats])
    return _state[key]


def _hits(lat: float, lon: float, layer: str) -> list:
    try:
        from shapely.geometry import Point
    except ImportError:
        return _overlays().hits(lat, lon, layer)
    pt = Point(lon, lat)
    tree, preps, props = _prepared(layer)
    return [props[i] for i in sorted(int(i) for i in tree.query(pt)) if preps[i].contains(pt)]


def flags(rec: dict) -> dict:
    """The derived inputs: computed from the full record where it has them, kept where it
    already carries them (an index row), so both copies score the same."""
    from landspec import PUBLIC_OWNER
    out = {}
    owner = rec.get("_owner")
    if "ownership.owner_public" in rec:
        out["ownership.owner_public"] = rec["ownership.owner_public"]
    elif owner:
        out["ownership.owner_public"] = bool(PUBLIC_OWNER.search(str(owner)))
    if "ownership.owner_on_record" in rec:
        out["ownership.owner_on_record"] = rec["ownership.owner_on_record"]
    else:
        out["ownership.owner_on_record"] = bool(owner)
    out["ownership.holding_class"] = holding_class(rec)
    lat, lon = rec.get("location.lat"), rec.get("location.lon")
    if "parcel.over_trinity_or_edwards" in rec:
        out["parcel.over_trinity_or_edwards"] = rec["parcel.over_trinity_or_edwards"]
        out["parcel.over_edwards_recharge"] = rec.get("parcel.over_edwards_recharge")
    elif lat is not None and lon is not None:
        aq = {str(h.get("AQ_NAME") or "").upper() for h in _hits(lat, lon, "aquifers")}
        out["parcel.over_trinity_or_edwards"] = any("TRINITY" in n or "EDWARDS" in n for n in aq)
        out["parcel.over_edwards_recharge"] = any("Recharge" in str(h.get("TYPE") or "") for h in _hits(lat, lon, "edwards_zones"))
    return out


def row_of(county: str, apn: str, rec: dict) -> dict:
    """The score_to_db row for a record, with the derived flags folded in."""
    from load_cad_local import record_to_row, COLUMNS
    f = {**flags(rec), **{k: rec[k] for k in FLAG_FIELDS if k in rec}}
    row: dict = dict(zip(COLUMNS, record_to_row(county, str(apn), rec)))
    row["owner_public"] = f.get("ownership.owner_public")
    row["owner_on_record"] = f.get("ownership.owner_on_record")
    over = f.get("parcel.over_trinity_or_edwards")               # None = not looked up, which is not "off the aquifer"
    row["over_trinity_or_edwards"] = None if over is None else bool(over)
    row["over_edwards_recharge"] = bool(f.get("parcel.over_edwards_recharge"))
    import landspec, score_to_db as s2d
    row["places"] = landspec.places_for(s2d.county_for(_spec(), county)[0], rec.get("location.lat"),
                                        rec.get("location.lon"), _hits)
    return row


def _r(v, n=1):
    return None if v is None else round(float(v), n)


def develop_lots(county: str, apn: str, rec: dict) -> dict:
    """The full develop-and-sell-lots payload for one parcel."""
    import edwardsplan, landscore, landspec, lcra, score_to_db as s2d
    spec = _spec()
    row = row_of(county, apn, rec)
    cty, provisional = s2d.county_for(spec, county)
    parcel = s2d.build_parcel(row)
    r = landscore.score(spec, cty, parcel, STRATEGY)
    w = r["weights"]
    comps, deductions, assumptions = {}, [], []
    for k, sub in r["subscores"].items():
        imputed = k in (r.get("imputed_subscores") or [])
        comps[k] = {"weight": w[k], "value": _r(sub.value), "confidence": _r(sub.confidence, 2),
                    "imputed": imputed, "used": _r(landscore.UNSCORED_PRIOR.get(k)) if imputed else _r(sub.value),
                    "contribution": _r((landscore.UNSCORED_PRIOR.get(k) if imputed else sub.value or 0) * w[k], 2),
                    "drivers": list(sub.drivers), "penalties": list(sub.penalties), "evidence": list(sub.evidence or [])}
        deductions += [{"component": k, "text": p} for p in sub.penalties]
        assumptions += [dict(e, component=k) for e in (sub.evidence or []) if e.get("status") in ("assumed", "estimated")]
    fin = r["subscores"]["financial"].detail or {}
    lots = {"verdict": fin.get("verdict"), "supported": bool(fin.get("supported")), "why": fin.get("why"),
            "gross_acres": _r(fin.get("gross_acres")), "net_acres": _r(fin.get("net_acres")),
            "absorption_months_per_lot": fin.get("absorption_months_per_lot"), "absorption_source": fin.get("absorption_source"),
            "supported_sellout_months": fin.get("supported_sellout_months"),
            "products": fin.get("products") or [], "chosen": (fin.get("chosen") or {}).get("product"),
            "legal_lot_ceiling": (r.get("yield") or {}).get("underwritable_lots"),
            # the day the county's own rules were last read, where that is too long ago to count lots by them
            "rules_lapsed": landspec.read_on(cty.get("_lapsed") or {}),
            # the groundwater districts' minimum tracts for a new lot's well here, whatever water the count assumed
            "well_minimums": landspec.well_minimums(cty, parcel),
            # the lot rules that hold at the tract, for a page that lists them. None where that is not known: a county
            # scored on the State's floors alone, or one whose rules differ from place to place, with no map read here
            "rows_here": (None if provisional or (parcel.places is None and landspec.asks_where(cty))
                          else landspec.rows_here(cty, parcel)),
            # what a plat of so few lots that the rule spares it may hold (Hays), and how many five- and ten-acre lots
            # the rule lets one plat have, where it sets a number
            "small_plat": (r.get("yield") or {}).get("small_plat"),
            "floor_place": (r.get("yield") or {}).get("floor_place"),
            "most_lots": {f"{a:g}ac": landspec.most_lots(r.get("yield") or {}, a) for a in (5.0, 10.0)}}
    lots.update(financial_status(comps["financial"], lots))
    if not lots["supported"]:
        # the per-product price comparison is arithmetic on an unsupported sell-out: it stays visible,
        # labelled indicative, and never reads as a finding that the tract fails
        for e in comps["financial"]["evidence"]:
            if "required price" in str(e.get("item", "")) and e.get("treatment"):
                e["treatment"] = f"indicative only at the assumed absorption rate — not a finding ({e['treatment']})"
    for pr in lots["products"]:
        if "verdict" in pr:
            pr["verdict_label"] = (pr["verdict"] if lots["supported"] else
                                   f"indicative only at the assumed absorption rate — not a finding ({pr['verdict'].lower()})")
    blocking = [{"gate": g[0], "reason": g[1], "curable": g[2]} for g in r["blocking_gates"]]
    hold = holding_class(rec)
    if hold:
        blocking.append({"gate": "NOT_A_DEVELOPMENT_HOLDING", "reason": hold, "curable": False})
    band = list(r["band"]) if r.get("band") else None
    out = {"strategy": STRATEGY, "label": LABEL, "model_version": r["model_version"], "county": county, "apn": str(apn),
            "acres": _r(rec.get("parcel.acquisition_acres") if rec.get("parcel.acquisition_acres") is not None else rec.get("parcel.gross_acres")),
            "acreage": acreage(rec, lots.get("net_acres")),
            "score": r["score"], "band": band, "band_label": BAND_LABEL,
            "band_formula": r["band_formula"], "spec_confidence": r["spec_confidence"], "provisional_county": provisional,
            "gates_passed": bool(r["gates_passed"]) and not hold,
            "blocking": blocking,
            "components": comps, "deductions": deductions, "assumptions": assumptions,
            "missing_data": r["missing_data"], "imputed": list(r.get("imputed_subscores") or []),
            "lots": lots, "inputs": {"slope_pct": parcel.avg_slope_pct, "slope_method": parcel.slope_method,
                                     "water_strategy": parcel.water_strategy, "flood_measured": parcel.flood_measured,
                                     "water_ccn": parcel.water_ccn_name, "water_ccn_share": parcel.water_ccn_share}}
    # who must approve before ground is broken, beside the plat: LCRA about the Highland Lakes, TCEQ over the Edwards
    # Aquifer (2026-12-30); and who permits a septic system where the county does not
    at = {**rec, "parcel.county": rec.get("parcel.county") or county}
    out["permits"] = [x for x in (lcra.next_step(at), edwardsplan.next_step(at)) if x]
    out["septic_permits"] = lcra.septic(at)
    out["next_steps"] = next_steps(out)
    return out


BAND_LABEL = "heuristic uncertainty range (not a statistical confidence interval)"
MATERIAL_DISCREPANCY_PCT = 10.0
FIN_STATUS = {
    "insufficient_evidence": "INSUFFICIENT EVIDENCE — 25 imputed as a placeholder; not a finding that the project fails",
    "supported": "SUPPORTED FINDING",
    "heuristic": "NO PRO FORMA RAN (no land basis, or no county minimum lot size) — 25 held as a placeholder; not a finding",
}


def financial_status(fin_comp: dict, lots: dict) -> dict:
    """Which of three things the financial component is (pure): an IMPUTED placeholder for
    missing evidence, a SUPPORTED finding (which may be that the project does not pencil), or
    the no-land-basis heuristic. The number alone cannot tell them apart; this can."""
    if fin_comp.get("imputed"):
        st = "insufficient_evidence"
        label = FIN_STATUS[st]
    elif lots.get("supported"):
        st = "supported"
        label = f"{FIN_STATUS[st]}: {lots.get('verdict')}"
    else:
        st = "heuristic"
        label = FIN_STATUS[st]
    return {"financial_status": st, "financial_label": label,
            "financial_value_used": fin_comp.get("used"), "financial_imputed": bool(fin_comp.get("imputed"))}


def acreage(rec: dict, net_acres=None) -> dict:
    """The acreage block every reader shows: what a buyer is quoted (acquisition), the mapped
    polygon the ground measurements use, the district's legal figure, how far apart they are,
    and the net developable estimate — kept apart, never substituted for one another."""
    acq = rec.get("parcel.acquisition_acres")
    poly = rec.get("parcel.gross_acres")
    d = rec.get("parcel.acres_discrepancy_pct")
    if net_acres is None and poly:
        # The lot test computes this when it runs; where it cannot (no land basis, no county
        # minimum) the same arithmetic on the same measurements still describes the ground.
        sf = rec.get("parcel.sfha_fraction")
        st = rec.get("parcel.slope_over15_share")
        net_acres = float(poly) * (1.0 - float(sf or 0.0)) * (1.0 - float(st or 0.0))
    return {"acquisition_acres": _r(acq if acq is not None else poly),
            "acquisition_basis": rec.get("parcel.acquisition_acres_basis") or "mapped polygon",
            "legal_acres": _r(rec.get("parcel.legal_acres")), "polygon_acres": _r(poly),
            "discrepancy_pct": d, "material_discrepancy": bool(d is not None and d >= MATERIAL_DISCREPANCY_PCT),
            "net_developable_acres": _r(net_acres),
            "net_basis": "estimated from the mapped polygon: less 1% floodplain and ground over 15% slope"}


def _ev(p: dict, item: str):
    for c in (p.get("components") or {}).values():
        for e in c.get("evidence") or []:
            if e.get("item") == item:
                return e
    return None


def next_steps(p: dict) -> list:
    """What an acquisition team does next, from the evidence the score rests on and the questions it left
    open (pure). Each step names what is not yet known; none claims capacity, access, approval or profit."""
    out = []
    w = _ev(p, "water service area (CCN)")
    if w and w.get("value"):
        out.append("Request a will-serve letter and capacity confirmation from "
                   f"{'each of ' if w.get('holders', 1) > 1 else ''}{w['value']}: the tract is in "
                   + ("their certificated areas, which overlap there" if w.get("holders", 1) > 1 else
                      "its certificated area") + ", but service is not confirmed.")
    else:
        out.append("Water: no certificated provider covers half the tract. Scope groundwater with a test well and the district's permitting rules.")
    sw, sp = _ev(p, "sewer service area (CCN)"), _ev(p, "septic absorption-field rating")
    if sw and sw.get("value"):
        out.append(f"Ask {sw['value']} whether {'either' if sw.get('holders', 1) > 1 else 'it'} will provide "
                   "wastewater service, and at what capacity and connection cost.")
    else:
        rating = sp.get("value") if sp and sp.get("value") else "not rated"
        out.append(f"Wastewater: no sewer certificate, and the soil survey rates septic fields '{rating}'. Have an "
                   "engineer scope on-site treatment or a package plant."
                   + (f" Septic permits come from {p['septic_permits']}." if p.get("septic_permits") else ""))
    out += p.get("permits") or []
    fr = _ev(p, "road frontage, ft")
    if fr and fr.get("value") is not None and fr.get("status") != "unknown":
        out.append(f"Confirm legal access with a title commitment and survey: about {float(fr['value']):,.0f} ft of mapped road frontage is not proof of legal access.")
    else:
        out.append("Confirm legal access with a title commitment and survey: road frontage has not been measured.")
    a = p.get("acreage") or {}
    if a.get("material_discrepancy"):
        lg, pg = a.get("legal_acres"), a.get("polygon_acres")
        out.append("Order a boundary survey to settle the acreage: " + (
            f"{lg:,.1f} legal acres against a {pg:,.1f}-acre mapped outline." if lg is not None and pg is not None
            else "the record's two figures disagree, and one of them is not held here."))
    fl = _ev(p, "1% floodplain share")
    if fl and fl.get("status") == "unknown":
        out.append("Floodplain: FEMA has not mapped this tract. Commission a flood study before laying out lots.")
    elif fl and (fl.get("value") or 0) > 0:
        out.append(f"Confirm the FEMA floodplain limits ({100 * float(fl['value']):.1f}% of the tract mapped) before laying out lots.")
    mn = _ev(p, "active mineral lease")
    if mn and mn.get("status") == "unknown":
        out.append("Check the mineral estate and any active lease.")
    fs, read = ((p.get("lots") or {}).get(k) for k in ("financial_status", "rules_lapsed"))
    if read:
        out.append(f"Read the county's rules again before counting lots: they were last read on {read}.")
    if fs == "insufficient_evidence" or fs == "heuristic" and read:
        out.append("Commission a market absorption study before relying on any lot economics.")
    elif fs == "heuristic":
        out.append("Confirm the county's minimum lot size for this water source and the land basis, then run the lot test and a market absorption study.")
    return out


def index_fields(p: dict) -> dict:
    """The search columns: the same score, band and version the payload carries."""
    b = p.get("band") or (None, None)
    return {"score.dsl": p.get("score"), "score.dsl_lo": b[0], "score.dsl_hi": b[1],
            "score.dsl_version": p.get("model_version"), "score.dsl_gates_passed": p.get("gates_passed"),
            "score.dsl_financial": p["lots"].get("financial_status"), "score.dsl_imputed": ",".join(p.get("imputed") or []) or None,
            "score.dsl_unknowns": float(len(p.get("missing_data") or []))}


def memo_lines(p: dict) -> list:
    """The memo section, in plain text: one line per component, then what is assumed and unknown."""
    if p.get("score") is None:
        return [f"{LABEL}: not scored ({p.get('model_version')})"]
    b = p.get("band") or (None, None)
    out = [f"{LABEL} score {p['score']:.1f} ({BAND_LABEL}: {b[0]:.1f}–{b[1]:.1f}; model {p['model_version']})"
           + ("" if p["gates_passed"] else " — BLOCKED: " + "; ".join(g["reason"] for g in p["blocking"]))]
    a = p.get("acreage") or {}
    if a:
        acq, poly = a.get("acquisition_acres"), a.get("polygon_acres")
        out.append("  acreage: " + (f"acquisition {acq:,.1f} ac ({a['acquisition_basis']})" if acq is not None
                                    else "no acquisition acreage on the record")
                   + "; " + (f"mapped polygon {poly:,.1f} ac" if poly is not None else "no mapped polygon measured")
                   + (f"; district legal {a['legal_acres']:,.1f} ac" if a.get("legal_acres") else "")
                   + (f"; MATERIAL DISCREPANCY {a['discrepancy_pct']:.0f}%" if a.get("material_discrepancy") else "")
                   + (f"; net developable {a['net_developable_acres']:,.0f} ac (estimated)"
                      if a.get("net_developable_acres") else ""))
    for k, c in p["components"].items():
        v = f"{c['used']:.0f}" + (" (IMPUTED placeholder — insufficient evidence, not a finding)" if c["imputed"] else "")
        out.append(f"  {k:<12} weight {c['weight']:.2f}  {v}  confidence {c['confidence']:.2f}")
    lots = p["lots"]
    if lots.get("financial_label"):
        out.append(f"  financial: {lots['financial_label']}")
    if lots.get("verdict"):
        out.append(f"  lot test: {lots['verdict']}" + (f" — {lots['why']}" if lots.get("why") else ""))
        for pr in lots.get("products") or []:
            if "lots" in pr:
                out.append(f"    {pr['lot_acres']:g}-ac lots: {pr['lots']:,} after {pr['street_row_acres']:,} ac of streets on "
                           f"{lots['net_acres']:,.0f} net ac; sell-out ~{pr['sellout_months']:,} mo (assumed rate); "
                           f"needs ${pr['required_price']:,}/lot vs asking ${pr['evidence_low']:,.0f}–${pr['evidence_high']:,.0f}: "
                           f"{pr.get('verdict_label') or pr['verdict']}")
    for d in p["deductions"][:8]:
        out.append(f"  deduction ({d['component']}): {d['text']}")
    unk = [e for e in p["missing_data"] if e.get("item")]
    if unk:
        out.append("  unknown: " + "; ".join(f"{e['item']}" + (f" ({e['treatment']})" if e.get("treatment") else "") for e in unk[:10]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("county"); ap.add_argument("apn"); ap.add_argument("--cad")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    import cadio
    data = cadio.load(a.cad or os.path.join(ROOT, "cad_local", f"{a.county}.json"))
    p = develop_lots(a.county, a.apn, data[a.apn])
    print(json.dumps(p, indent=1, default=str) if a.json else "\n".join(memo_lines(p)))


if __name__ == "__main__":
    main()
