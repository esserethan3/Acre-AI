"""
verify — the verification workflow: the requests a site needs answered by the
people who can answer them, the letters that ask, and the responses that
turn an estimate into a fact.

The readiness engine ends every power read with "the transmission service
provider's study" and every water read with "the district's board". This
module writes those requests: who to ask (the utility the designations pass
stamped, the groundwater district, the CCN holder, the city, TxDOT), what to
ask (the load, the station, the in-service date; the acre-feet, the permit
class, the spacing; the will-serve; the zoning; the driveway), and the letter
itself, from the site's own facts. A request moves draft → requested →
received → verified; a verified response carries a structured result
(megawatts, acre-feet, a will-serve) that the site page and the memo read as
a fact with its provenance — "utility confirmed: 150 MW at Navo by 2028-Q2
(Oncor, 2026-09-08)". Over time the workspace's answers are intelligence no
public layer holds.
"""
from __future__ import annotations
import time

KINDS = {
    "power": {"label": "Utility capacity request", "result_fields": [("mw", "MW available", "number"), ("station", "Substation", "text"), ("in_service", "In service by", "text"), ("cost", "Customer cost (if quoted)", "text"), ("note", "Note", "text")]},
    "water": {"label": "Groundwater district inquiry", "result_fields": [("afy", "Acre-feet a year", "number"), ("kind", "Permit class or condition", "text"), ("note", "Note", "text")]},
    "water_ccn": {"label": "Water will-serve request", "result_fields": [("afy", "Acre-feet a year committed", "number"), ("kind", "Terms", "text"), ("note", "Note", "text")]},
    "sewer": {"label": "Sewer will-serve request", "result_fields": [("gpd", "Gallons a day", "number"), ("note", "Note", "text")]},
    "zoning": {"label": "Zoning and entitlement confirmation", "result_fields": [("zoning", "Zoning district", "text"), ("process", "Process required", "text"), ("note", "Note", "text")]},
    "access": {"label": "TxDOT access and driveway", "result_fields": [("permit", "Permit outcome", "text"), ("note", "Note", "text")]},
    "title": {"label": "Title commitment and survey", "result_fields": [("exceptions", "Schedule B exceptions of note", "text"), ("note", "Note", "text")]},
}
STATES = ("draft", "requested", "received", "verified", "withdrawn")
TRANSITIONS = {"draft": ("requested", "withdrawn"), "requested": ("received", "withdrawn", "draft"), "received": ("verified", "requested", "withdrawn"), "verified": ("received",), "withdrawn": ("draft",)}


def _n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _named(v) -> bool:
    return bool(v) and str(v).strip().upper() not in ("NONE", "NULL", "")


def plan(site: dict) -> list[dict]:
    """The requests this site should make, from its facts, each with the
    authority, the question and the letter."""
    o = site.get("overview") or {}; t = site.get("target") or {}
    out = []
    load = _n(t.get("load_mw")) or 0.0
    if load >= 5:
        out.append(_req("power", site, authority=o.get("electric_utility") or "the transmission service provider",
                        question=f"capacity for {load:,.0f} MW at {_station(o)}: hosting capacity, a spare bay, the study process and the in-service year"))
    need = _n(t.get("water_afy")) or 0.0
    if need > 0:
        if _named(o.get("gcd")):
            out.append(_req("water", site, authority=o.get("gcd"), question=f"whether about {need:,.0f} acre-feet a year is permittable on {o.get('acres') or 0:,.0f} acres over the {_named(o.get('aquifer')) or 'aquifer'}: permit class, spacing, tract-size rules, export"))
        if _named(o.get("water_ccn")):
            out.append(_req("water_ccn", site, authority=o.get("water_ccn"), question=f"a will-serve for {need:,.0f} acre-feet a year ({need * 892.7:,.0f} gallons a day average) and the connection cost"))
        elif not _named(o.get("gcd")):
            out.append(_req("water", site, authority="the county (no groundwater district) and a hydrogeologist", question=f"rule-of-capture supply for {need:,.0f} acre-feet a year: a yield estimate and a test well"))
    if _named(o.get("sewer_ccn")):
        out.append(_req("sewer", site, authority=o.get("sewer_ccn"), question="a sewer will-serve and the connection point"))
    if _named(o.get("in_city")):
        out.append(_req("zoning", site, authority=f"City of {str(o.get('in_city')).title()}", question=f"the zoning district and what a {t.get('label') or 'development'} needs — a rezoning, a specific use permit, a site plan"))
    elif _named(o.get("etj_of")):
        out.append(_req("zoning", site, authority=f"City of {str(o.get('etj_of')).title()} (ETJ) and the county", question="platting authority and any development agreement in the ETJ; the county's subdivision and permit rules"))
    hw = _n(o.get("highway_m"))
    if hw is not None and hw <= 400:
        out.append(_req("access", site, authority="TxDOT district office", question="an access permit for the state-highway frontage: driveway spacing, turn lanes, sight distance"))
    out.append(_req("title", site, authority="a title company", question="a title commitment with Schedule B exceptions and a survey showing every easement"))
    return out


def _station(o: dict) -> str:
    sub_m = _n(o.get("substation_m"))
    return f"the nearest substation ({sub_m / 1609.344:.1f} mi)" if sub_m is not None else "the nearest substation"


def _req(kind: str, site: dict, authority, question: str) -> dict:
    authority = str(authority or "the authority")
    return {"kind": kind, "label": KINDS[kind]["label"], "authority": authority, "question": question, "body": letter(kind, site, authority, question)}


def letter(kind: str, site: dict, authority: str, question: str, sender: str = "") -> str:
    """The request as a letter: the site, the program, the specific asks, what is attached."""
    o = site.get("overview") or {}; t = site.get("target") or {}
    where = f"{site.get('county')} County, Texas — appraisal account {site.get('apn')}, about {o.get('acres') or 0:,.0f} acres at {o.get('lat') or 0:.5f}, {o.get('lon') or 0:.5f}"
    # the program as far as this recipient decides on it: a water district is not asked about the electrical load
    prog = f"{t.get('label') or t.get('use') or 'a development'}" + (f", {t.get('load_mw'):,.0f} MW of electrical load" if _n(t.get("load_mw")) and not kind.startswith("water") else "") \
        + (f", about {t.get('water_afy'):,.0f} acre-feet of water a year" if _n(t.get("water_afy")) and kind != "power" else "")
    asks = {
        "power": [f"the hosting capacity available for a new load of {_n(t.get('load_mw')) or 0:,.0f} MW at the nearest substation and along the nearest {o.get('grid_hv_kv') or ''} kV line",
                  "whether a spare bay exists or a new bay or transformer would be required, and the customer's share of that cost",
                  "the study process and its timeline, and the earliest in-service year", "any planned project at that substation (ERCOT TPIT) that changes the answer",
                  "whether the load would enter ERCOT's large-load interconnection process and the current batch's schedule"],
        "water": [f"whether about {_n(t.get('water_afy')) or 0:,.0f} acre-feet a year is potentially permittable on this tract under the district's rules",
                  "the permit class, the spacing rule, any tract-size or per-acre production rule, and any export condition",
                  "any moratorium, management-zone limit or desired-future-condition constraint in force", "the application steps, fees and the board's calendar"],
        "water_ccn": [f"a will-serve letter for about {_n(t.get('water_afy')) or 0:,.0f} acre-feet a year", "the connection point, the main size, and the extension or impact fees", "any capacity reservation terms"],
        "sewer": ["a will-serve letter and the connection point", "treatment capacity available and any plant expansion in progress", "impact fees and extension terms"],
        "zoning": ["the current zoning district and the permitted uses", "the process the program needs (rezoning, specific use permit, site plan, plat) and its timeline", "any overlay, development agreement or annexation consideration"],
        "access": ["an access permit for the frontage", "driveway spacing, turn-lane and sight-distance requirements", "any planned project on the highway that changes the frontage"],
        "title": ["a title commitment with Schedule B exceptions", "a survey showing every easement, encroachment and access", "any deed restriction or mineral severance of note"],
    }[kind]
    lines = [f"To: {authority}", f"Re: {KINDS[kind]['label']} — {where}", "",
             f"We are evaluating this tract for {prog}. We ask for the following in writing:", ""]
    lines += [f"  {i}. {a}." for i, a in enumerate(asks, 1)]
    lines += ["", f"Specifically: {question}.", "",
              "Attached: the parcel outline and coordinates, the site summary from the Acre Site Intelligence page, and the program description.",
              "A written response, with the date and the name of the person answering, lets us carry your answer as a fact with its provenance.", "",
              f"{sender or 'Acre AI — acquisitions'}", f"{time.strftime('%Y-%m-%d')}"]
    return "\n".join(lines)


def structured(kind: str, result: dict | None) -> dict | None:
    """The result as the readiness engine reads it."""
    if not result:
        return None
    if kind == "power":
        mw = _n(result.get("mw"))
        return {"mw": mw, "station": result.get("station"), "in_service": result.get("in_service"), "cost": result.get("cost"), "note": result.get("note")} if mw is not None else None
    if kind in ("water", "water_ccn"):
        afy = _n(result.get("afy"))
        return {"afy": afy, "kind": result.get("kind") or ("committed by will-serve" if kind == "water_ccn" else "potentially permittable"), "note": result.get("note")} if afy is not None else None
    return {k: v for k, v in result.items() if v not in (None, "")} or None


def confirmations(rows: list[dict]) -> dict:
    """rec overlays from the verified requests: confirmed.power, confirmed.water."""
    out: dict = {}
    for r in rows:
        if r.get("status") != "verified":
            continue
        res = structured(r["kind"], r.get("result") or {})
        if not res:
            continue
        stamp = {"authority": r.get("authority"), "date": (time.strftime("%Y-%m-%d", time.gmtime(r["response_at"])) if r.get("response_at") else None)}
        if r["kind"] == "power" and "confirmed.power" not in out:
            out["confirmed.power"] = {**res, **stamp}
        elif r["kind"] in ("water", "water_ccn") and "confirmed.water" not in out:
            out["confirmed.water"] = {**res, **stamp}
    return out


def summary(r: dict) -> str:
    """One line for a request, for the card and the memo."""
    res = structured(r["kind"], r.get("result") or {}) if r.get("status") == "verified" else None
    head = f"{KINDS.get(r['kind'], {}).get('label', r['kind'])} — {r.get('authority') or 'authority not named'}: {r.get('status')}"
    if res:
        if r["kind"] == "power":
            head += f" — {res['mw']:,.0f} MW" + (f" at {res['station']}" if res.get("station") else "") + (f" by {res['in_service']}" if res.get("in_service") else "")
        elif r["kind"] in ("water", "water_ccn"):
            head += f" — about {res['afy']:,.0f} AF/yr {res.get('kind') or ''}".rstrip()
        else:
            head += " — " + "; ".join(f"{k}: {v}" for k, v in res.items())
    elif r.get("response"):
        head += f" — {str(r['response'])[:120]}"
    return head
