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
import ccnprovider
import largeload
import pooledunits
import stateleases
import readiness as _rd
import research as _rs                                  # a portal module that imports nothing of this one
import texasday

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


# WHAT A LETTER SAYS OF THE RECORD (2026-12-16). These letters go to a district's office and a utility's desk, and
# they printed the record raw. The inquiry to a district asked what is permittable "over the True": the aquifer was
# written as `_named(aquifer) or 'aquifer'`, and _named answers True or False. A voltage went out as the float it is
# kept as ("345.0 kV"), as HIFLD's mark for an unrecorded one ("-999999.0 kV") or as nothing ("the nearest  kV
# line"). A tract with no acreage or no coordinates on the record was "about 0 acres at 0.00000, 0.00000", and a
# need under one acre-foot "about 0 acre-feet a year". The helpers below say each as the engine says it.
def _about(v: float) -> str:
    """A volume in acre-feet with its hedge: "about 1,500", "about 0.40", "under 0.01" of one too small to say, and
    a plain "0" of none."""
    said = _rd._afy(v)
    return said if v == 0 or said.startswith("under") else f"about {said}"


def _on(o: dict) -> str:
    """The tract by its acres as the record holds them, or as this tract where it holds none."""
    return f"on {_rd.acres_phrase(o.get('acres'))}" if _n(o.get("acres")) else "on this tract"


def _over(o: dict) -> str:
    """The aquifer the record names under the tract, or nothing where it names none."""
    return f" over the {o.get('aquifer')} aquifer" if _named(o.get("aquifer")) else ""


def _line(o: dict) -> str:
    """The nearest transmission line by its voltage, or without one where the record holds none."""
    kv = _rd.volts(o.get("grid_hv_kv"))
    return f"the nearest {kv:,.10g} kV line" if kv else "the nearest transmission line"


def plan(site: dict) -> list[dict]:
    """The requests this site should make, from its facts, each with the
    authority, the question and the letter."""
    o = site.get("overview") or {}; t = site.get("target") or {}
    out = []
    load = _n(t.get("load_mw")) or 0.0
    if load >= 5:
        out.append(_req("power", site, authority=o.get("electric_utility") or "the transmission service provider",
                        question=f"capacity for {load:,.10g} MW at {_station(o)}: hosting capacity, a spare bay, "
                                 "the study process and the in-service year"))
    need = _n(t.get("water_afy")) or 0.0
    if need > 0:
        if _named(o.get("gcd")):
            out.append(_req("water", site, authority=o.get("gcd"),
                            question=f"whether {_about(need)} acre-feet a year is permittable {_on(o)}{_over(o)}: "
                                     "permit class, spacing, tract-size rules, export"))
        for holder in ccnprovider.parts(o.get("water_ccn")):      # where two certificates overlap, a letter to each
            out.append(_req("water_ccn", site, authority=holder,
                            question=f"a will-serve for {_rd._afy(need)} acre-feet a year ({need * 892.7:,.0f} "
                                     "gallons a day average) and the connection cost"))
        if not _named(o.get("water_ccn")) and not _named(o.get("gcd")):
            out.append(_req("water", site, authority="the county (no groundwater district) and a hydrogeologist",
                            question=f"rule-of-capture supply for {_rd._afy(need)} acre-feet a year: a yield estimate "
                                     "and a test well"))
    for holder in ccnprovider.parts(o.get("sewer_ccn")):
        out.append(_req("sewer", site, authority=holder, question="a sewer will-serve and the connection point"))
    if _named(o.get("in_city")):
        out.append(_req("zoning", site, authority=f"City of {str(o.get('in_city')).title()}",
                        question=f"the zoning district and what {_rd.as_a(t)} needs — a rezoning, a specific use "
                                 "permit, a site plan"))
    elif _named(o.get("etj_of")):
        out.append(_req("zoning", site, authority=f"City of {str(o.get('etj_of')).title()} (ETJ) and the county",
                        question="platting authority and any development agreement in the ETJ; the county's "
                                 "subdivision and permit rules"
                        + (", and any rule or moratorium of its own on data centers"
                           if t.get("use") == "data_center" else "")))
    hw = _n(o.get("highway_m"))
    if hw is not None and hw <= 400:
        out.append(_req("access", site, authority="TxDOT district office", question="an access permit for the state-highway frontage: driveway spacing, turn lanes, sight distance"))
    out.append(_req("title", site, authority="a title company", question="a title commitment with Schedule B exceptions and a survey showing every easement"))
    return out


def still_to_ask(planned: list[dict], made: list[dict]) -> list[dict]:
    """The planned requests a site has not made: none of a kind it has made, but where a kind goes to two holders, the
    one not yet written to."""
    out = []
    for kind in dict.fromkeys(p["kind"] for p in planned):
        to = [p for p in planned if p["kind"] == kind]
        on = [m for m in made if m["kind"] == kind]
        if len(to) > 1:
            whose = [_rs.to_whom(m, [p["authority"] for p in to]) for m in on]
            left = [p for p in to if not any(p["authority"] in w for w in whose)]
            # a letter that names none of them is one of theirs, readdressed: the first drafted is the first counted
            out += left[sum(not w for w in whose):]
        elif not on:
            out += to
    return out


def letters_for(question: dict, planned: list[dict], made: list[dict]) -> list[dict]:
    """The letters one open question still needs: each the plan has of its kind and the site has not made, or, where the
    plan has none of its kind (a use with no water need), one from the question itself to each of its holders."""
    kind = question.get("request_kind")
    if any(p["kind"] == kind for p in planned):
        return [p for p in still_to_ask(planned, made) if p["kind"] == kind]
    holders = question.get("holders") or []
    if holders:
        both, asked = ccnprovider.said(" | ".join(holders), "or"), str(question.get("question") or "")
        return still_to_ask([{"kind": kind, "authority": h, "question": asked.replace(both, h)} for h in holders], made)
    return [] if question.get("request_id") else [question]


# THE DISTRICT'S OWN QUESTIONS (2026-12-19). The inquiry letter to a groundwater district asked what any district
# could be asked: the permit class, the spacing rule, any moratorium or management-zone limit. The water read asks
# more of this tract, from the district's rules as the store holds them: which management zone it lies in, whether a
# cut is in force, the application step a need reaches, what moving water out takes. The research plan sends each of
# those to the district. The letter now lists them, after its general asks, each without the district's name the read
# opens it with. The general permit question the letter already asks is not repeated, and a site with no water read
# beside it (a letter drafted from the overview alone) is asked as before.
GENERAL_PERMIT = "the operating permit itself — spacing, tract size and the volume the board grants"


def district_questions(site: dict, authority: str) -> list[str]:
    """The questions a site's water read sends to its groundwater district (research.classify), in the read's order,
    each without the district's name before it; none where the site carries no water read."""
    o = site.get("overview") or {}
    confirm = ((site.get("sections") or {}).get("water") or {}).get("confirm") or []
    rule = (_rd.district_rule(o.get("gcd"), {"parcel.major_aquifer": o.get("aquifer")}) if _named(o.get("gcd"))
            else None)
    names = [str(n) for n in (o.get("gcd"), rule[0] if rule else None) if n]
    out: list[str] = []
    for line in (str(x) for x in confirm):
        c = _rs.classify(line, o, "water")
        if (c["method"], c["request_kind"], c["authority"]) != ("ask", "water", authority):
            continue
        for n in names:
            if line.startswith(f"{n}: "):
                line = line[len(n) + 2:]
                break
        line = line.rstrip(". ")
        if line and line != GENERAL_PERMIT and line not in out:
            out.append(line)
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
    lat, lon = _n(o.get("lat")), _n(o.get("lon"))
    where = (f"{site.get('county')} County, Texas — appraisal account {site.get('apn')}"
             + (f", about {_rd.acres_phrase(o.get('acres'))}" if _n(o.get("acres")) else "")
             + (f" at {lat:.5f}, {lon:.5f}" if lat and lon else ""))
    # the program as far as this recipient decides on it: a water district is not asked about the electrical load
    load, need = _n(t.get("load_mw")) or 0.0, _n(t.get("water_afy")) or 0.0
    tract = {"parcel.electric_utility": " / ".join(o.get("electric_utilities") or []) or o.get("electric_utility"),
             "parcel.county": site.get("county"), "parcel.in_city": o.get("in_city"),
             "location.lat": lat, "location.lon": lon}
    listed = " (ERCOT TPIT)" if largeload.grid(tract)["grid"] == "ERCOT" else ""       # ERCOT's list ends at its grid
    settled = _named(o.get("in_city")) or _named(o.get("etj_of"))
    prog = (_rd.as_a(t) + (f", {load:,.10g} MW of electrical load" if load > 0 and not kind.startswith("water") else "")
            + (f", {_about(need)} acre-feet of water a year" if need > 0 and kind != "power" else ""))
    asks = {
        "power": [*(["whether the tract lies in your certified service area: more than one electric utility works here"]
                    if o.get("electric_map") else []),
                  "the hosting capacity available for a new load" + (f" of {load:,.10g} MW" if load > 0 else "")
                  + f" at the nearest substation and along {_line(o)}",
                  "whether a spare bay exists or a new bay or transformer would be required, and the customer's share of that cost",
                  "the study process and its timeline, and the earliest in-service year",
                  f"any planned project at that substation{listed} that changes the answer",
                  largeload.letter(tract, load)],
        "water": [(f"whether {_about(need)} acre-feet a year is" if need > 0 else "what production is")
                  + " potentially permittable on this tract under the district's rules",
                  "the permit class, the spacing rule, any tract-size or per-acre production rule, and any export condition",
                  "any moratorium, management-zone limit or desired-future-condition constraint in force", "the application steps, fees and the board's calendar"],
        "water_ccn": ["a will-serve letter" + (f" for {_about(need)} acre-feet a year" if need > 0 else ""),
                      "the connection point, the main size, and the extension or impact fees",
                      "any capacity reservation terms"],
        "sewer": ["a will-serve letter and the connection point", "treatment capacity available and any plant expansion in progress", "impact fees and extension terms"],
        "zoning": (["the current zoning district and the permitted uses",
                    "the process the program needs (rezoning, specific use permit, site plan, plat) and its timeline",
                    "any overlay, development agreement or annexation consideration"]
                   if settled else       # a county zones nothing: it has rules, orders and permits
                   ["the county's rules and orders on this use, in force and proposed, with their days",
                    "the process the program needs (concept plan, plat, permits, hearings) and its timeline",
                    "any moratorium that would hold up an application, and how an exception is asked for"]),
        "access": ["an access permit for the frontage", "driveway spacing, turn-lane and sight-distance requirements", "any planned project on the highway that changes the frontage"],
        "title": ["a title commitment with Schedule B exceptions", "a survey showing every easement, encroachment and access", "any deed restriction or mineral severance of note"],
    }[kind]
    theirs, fee = stateleases.owner(lat, lon) if kind == "title" else (None, None)
    if fee:                                                # the General Land Office's map says so; title has to
        asks.append("whether the State has parted with the surface, the General Land Office's map filing the land at "
                    f"the tract's center as {fee}")
    if theirs:                                             # by the land at the tract's center, the one point tried
        asks.append({
            "relinquishment act": "whether the tract, or what part of it, is Relinquishment Act (mineral classified) "
                                  "land, as the General Land Office maps the land at its center, and every lease of "
                                  "its oil and gas, by its surface owners or by the State",
            "state land": "whether the oil and gas are the State's, in the whole tract or a part, as the General Land "
                          "Office maps those at its center, any lease of them, and any waiver of surface rights or "
                          "designated drilling site the State set when it sold the land",
            "agency": "what part of the oil and gas is a State agency's, as whose the General Land Office maps the "
                      "land at the tract's center, and any lease of it",
            "judgment": "what part of the oil and gas a court's judgment gave the State, and whether any of the "
                        "surface, as the General Land Office maps the land at the tract's center, and any lease of it",
            "state part": "what part of the oil and gas is the State's, which the General Land Office maps as owning "
                          "one at the tract's center, and any lease of it",
            "free royalty": "whether the State kept a royalty in the oil and gas, as the General Land Office maps the "
                            "land at the tract's center",
            "unsure": "whether the State owns the oil and gas or keeps a royalty in them, which the General Land "
                      "Office's map leaves unsure at the tract's center",
        }.get(theirs, "whether the State owns the oil and gas or keeps a royalty in them, as the General Land Office "
                      "maps the land at the tract's center"))
    units = pooledunits.over(lat, lon) if kind == "title" else []
    if units:                                              # which tracts are in it is of record, not on the map
        n, its = ("one", "its recorded designation") if len(units) == 1 else (
            len(units), "the recorded designation of each")
        asks.append("whether the tract, or what part of it, is committed to a pooled oil and gas unit, as the General "
                    f"Land Office maps {n} at its center ({pooledunits.named(units)}), and {its}")
    lines = [f"To: {authority}", f"Re: {KINDS[kind]['label']} — {where}", "",
             f"We are evaluating this tract for {prog}. We ask for the following in writing:", ""]
    lines += [f"  {i}. {a}." for i, a in enumerate(asks, 1)]
    lines += ["", f"Specifically: {question}.", ""]
    own = district_questions(site, authority) if kind == "water" else []
    if own:
        lines += ["From the district's rules as we have read them, we ask you to confirm or answer:", ""]
        lines += [f"  {chr(ord('a') + i)}. {q}." for i, q in enumerate(own[:26])] + [""]
    lines += [
              "Attached: the parcel outline and coordinates, the site summary from the Acre Site Intelligence page, and the program description.",
              "A written response, with the date and the name of the person answering, lets us carry your answer as a fact with its provenance.", "",
              f"{sender or 'Acre AI — acquisitions'}", texasday.day()]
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
    return {k: v for k, v in result.items() if v is not None and str(v).strip()} or None


def _to(r: dict) -> str | None:
    """Who a letter on file is to, as a sentence names them: one kept from before 2026-12-25 can join two by a bar."""
    return ccnprovider.said(r.get("authority")) or r.get("authority")


def confirmations(rows: list[dict], water_ccn=None) -> dict:
    """rec overlays from the verified requests: confirmed.power, confirmed.water. Where two utilities' certificates
    overlap (`water_ccn` is the tract's stamp) and both have answered, the larger commitment is the one counted, with
    the other beside it ("also"); a holder that has not answered is named ("waiting"). Else the first on file counts."""
    out: dict = {}
    first, holders = None, ccnprovider.parts(water_ccn)
    will: dict[tuple, dict] = {}                          # each utility's answer, the first of it on file
    for r in rows:
        if r.get("status") != "verified":
            continue
        res = structured(r["kind"], r.get("result") or {})
        if not res:
            continue
        # an old letter to two holders was answered by one of them, and the file does not say which: "A or B"
        stamp = {"authority": ccnprovider.said(r.get("authority"), "or") or r.get("authority"),
                 "date": (texasday.day(r["response_at"]) if r.get("response_at") else None)}
        if r["kind"] == "power" and "confirmed.power" not in out:
            out["confirmed.power"] = {**res, **stamp}
        elif r["kind"] in ("water", "water_ccn"):
            first = first or r["kind"]
            out.setdefault("confirmed.water", {**res, **stamp})
            if r["kind"] == "water_ccn" and len(holders) > 1:
                will.setdefault(tuple(_rs.to_whom(r, holders)) or (str(r.get("authority") or ""),), {**res, **stamp})
    if will and first == "water_ccn":
        best = max(will.values(), key=lambda a: a["afy"])
        left = [h for h in holders if not any(h in k for k in will)][sum(k[0] not in holders for k in will):]
        out["confirmed.water"] = {**best, "also": [a for a in will.values() if a is not best], "waiting": left}
    return out


def summary(r: dict) -> str:
    """One line for a request, for the card and the memo."""
    res = structured(r["kind"], r.get("result") or {}) if r.get("status") == "verified" else None
    head = (f"{KINDS.get(r['kind'], {}).get('label', r['kind'])} — {_to(r) or 'authority not named'}: "
            f"{r.get('status')}")
    if res:
        if r["kind"] == "power":
            head += (f" — {res['mw']:,.10g} MW" + (f" at {res['station']}" if res.get("station") else "")
                     + (f" by {res['in_service']}" if res.get("in_service") else ""))
        elif r["kind"] in ("water", "water_ccn"):
            head += f" — {_about(res['afy'])} AF/yr {res.get('kind') or ''}".rstrip()
        else:
            head += " — " + "; ".join(f"{k}: {v}" for k, v in res.items())
    elif r.get("response"):
        head += f" — {str(r['response'])[:120]}"
    return head
