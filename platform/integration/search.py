"""Searches over the properties the integration can open: a project's requirement, and the water evidence at each
tract's point.

PROJECT SEARCH. A sentence is read by the portal's own parser (criteria.parse: counties, acres, use, water need),
or the same fields are given outright. Every outline the county's large-tract inventory draws is held to the acreage
requirement by both measures, the drawn acres and the roll's, exactly as the property page holds it: met, not met,
or unresolved when the measures disagree. Met and unresolved tracts are returned; not met are counted. There is no
score of the search's own: the order is stated with the answer (requirement met first; then researched tracts;
then more corroborated document links; then the smaller disagreement between the measures; then the account), and
each tract says why it is where it is. Where a water need is given, the Readiness Water component is read at each
returned tract's point, as the portal scores it, and shown beside the order, not folded into it.

WATER EVIDENCE SEARCH. For every outline in a county, what the records say at its point: the groundwater district
and its rules as the rules store reads them, the major and minor aquifers, whether TWDB has studied brackish water
there, the management area. A search narrows by those facts. Nothing here says water is available, a yield, a
right or a permit: these are facts on record with their sources and dates.

SUPPLY SEARCH NEAR A PLACE. Every outline within a radius of a point (a property's, a well's, or one given), in
whatever county it lies, as a place to investigate for a supply of a stated demand: the water evidence at its point
as above; Acre's Readiness Water component, read for the need as the portal scores it; for the nearest, the oilfield
lens's supply facts (the drillers' reports filed for oilfield water around it, TWDB's brackish studies, the
district's own rules on oilfield water); the straight-line miles a line would at least run; the wells a stated
yield asks for; and the questions to put to the district, a driller and an engineer. The order is stated: over a
major aquifer first, then a minor one only, then neither; the nearest first within each. Nothing is said of what
the ground will give.

A tract a research dossier holds is said with the dossier's accounts and id, as the pilot says it.
"""
from __future__ import annotations

import csv
import gzip
import math
import os
import sys
import threading

from . import acreage as A
from . import identity as I
from . import water_demand as W
from .sources import acre_land as LAND
from .sources import acre_records as REC

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ORDER = ("requirement met by both measures first, then met with one measure unknown, then unresolved; within each, "
         "researched tracts first, then more corroborated document links, then the smaller disagreement between the "
         "drawn and roll acres, then the account number")
NEVER = "Nothing here says water is available, a yield, a production right or a permit."
MAX_MI = 25.0          # a wider radius reads too many counties' tracts for an answer while one waits
NEAR_ORDER = ("over a mapped major aquifer first, then over a minor aquifer only, then over neither; within each, "
              "the nearest first, in straight-line miles from the point to the tract's centroid")
TIERS = ("over a mapped major aquifer", "over a minor aquifer only", "over no aquifer mapped at the point")
NEAR_LIMITS = (
    "Every fact is read at a tract's centroid; outlines are not held here, so a tract's edge may lie nearer or "
    "farther than its distance.",
    "Distances are straight lines between points: a line's route is longer, and its crossings are not known.",
    "A driller's report says someone drilled for that use on that date. The yields in it are what each hole gave "
    "during its test, never a sustained rate, and most were not pumping tests.",
    "The Readiness Water component is Acre's scored read at the point for the stated need; it is not a finding "
    "that water can be produced there.",
    "No well on these tracts has been tested for this project, and nothing here is field-verified.",
)
NEAR_STEPS = (
    "Put the district's questions to it in writing before any agreement for the land.",
    "Have a hydrogeologist read the aquifer and the nearby wells' records for the tracts kept.",
    "Get the landowner's leave for a test well and a pumping test before relying on any yield.",
    "Have an engineer route the line and size the pumps and storage from tested yields.",
    "Test the water's quality against what the project needs.",
)


def _criteria():
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import criteria
    return criteria


def _readiness():
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import readiness
    return readiness


def _dossier_of(county: str, accounts: list[str]) -> tuple[str, dict] | None:
    for did in REC.dossiers(county):
        sc = REC.scope(county, did)
        if set(accounts) & {a["apn"] for a in sc.get("accounts") or []}:
            return did, sc
    return None


def tracts(county: str) -> list[dict]:
    """Each outline the county's inventory draws, as a property: its id, accounts, point, and the acreage figures
    the requirement reads (a dossier's tract with the dossier's accounts)."""
    fips = REC.county_fips(county)
    out = []
    for g in REC.county_outlines(county):
        accounts = [r["account"] for r in g]
        point = (g[0]["lat"], g[0]["lon"]) if g[0]["lat"] is not None else None
        dos = _dossier_of(county, accounts)
        if dos:
            did, sc = dos
            s = sc.get("survey") or {}
            uid = I.property_uid(I.survey_unit(sc.get("county_fips"), s.get("abstract"), s.get("block"),
                                               s.get("section")))
            accts = REC.accounts_for_acreage(county, did)
            accounts = [a["account"] for a in accts]
        else:
            did = None
            uid = I.property_uid(county_fips=fips, cad_account=accounts[0]) if fips else None
            accts = [{"account": r["account"], "legal_acres": r["legal_acres"], "drawn_acres": r["polygon_acres"],
                      "centroid": (r["lat"], r["lon"]) if r["lat"] is not None else None,
                      "in_parcel_inventory": True} for r in g]
        if not uid:
            continue
        out.append({"uid": uid, "county": str(county).strip().title(), "accounts": accounts, "point": point,
                    "dossier": did, "acreage": A.reconcile(accts)})
    return out


def _links(county: str) -> dict:
    """The documents the archive's corroborated and candidate links tie to each account, where the county's archive
    is held: {account: {"corroborated": {doc ids}, "candidate": {doc ids}}}."""
    import gzip
    import json
    path = os.path.join(REC.RECORDS, str(county).strip().lower(), "links", "tracts.jsonl.gz")
    out: dict = {}
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                o = json.loads(line)
                s = o.get("status")
                if s in ("corroborated", "candidate") and o.get("doc_id"):
                    out.setdefault(o.get("apn"), {"corroborated": set(), "candidate": set()})[s].add(o["doc_id"])
    except OSError:
        return {}
    return out


def project(text: str | None = None, *, counties: list[str] | None = None, acres_min: float | None = None,
            acres_max: float | None = None, water_afy: float | None = None, limit: int = 25,
            only_uids: bool = False) -> dict:
    """The tracts of the named counties that a project's acreage requirement does not rule out, in the stated
    order, each with why; the water need, when given, read at each returned tract's point. only_uids: the counts
    and the id of every tract the requirement does not rule out, and nothing read at the points."""
    p = _criteria().parse(text) if text else {}
    counties = [c.strip().title() for c in (counties or p.get("counties") or []) if c and c.strip()]
    lo = acres_min if acres_min is not None else p.get("acres_min")
    hi = acres_max if acres_max is not None else p.get("acres_max")
    need = water_afy if water_afy is not None else p.get("water_afy")
    if not counties:
        raise ValueError("name a county: the search reads that county's large-tract inventory")
    if not (lo or hi):
        raise ValueError("give an acreage requirement (a minimum, a maximum or both)")
    counts = {"considered": 0, "met": 0, "unresolved": 0, "not_met": 0}
    found = []
    for county in counties:
        links = _links(county)
        for t in tracts(county):
            counts["considered"] += 1
            req = A.requirement(t["acreage"], lo, hi)
            counts[req["status"]] += 1
            if req["status"] == "not_met":
                continue
            cs, ks = set(), set()
            for a in t["accounts"]:
                cs |= (links.get(a) or {}).get("corroborated", set())
                ks |= (links.get(a) or {}).get("candidate", set())
            corr, cand = len(cs), len(ks - cs)
            ac = t["acreage"]
            both = req["status"] == "met" and "unknown" not in req["by_measure"].values()
            why = [f"{req['status']}: {req['reason']}"]
            if t["dossier"]:
                why.append("researched: a dossier with a register of the recorded instruments")
            if links:
                why.append(f"the county archive links {corr} documents to it as corroborated and {cand} more as "
                           "candidates")
            if ac.get("discrepancy_pct") is not None:
                why.append(f"drawn and roll acres differ by {abs(ac['discrepancy_pct']):.1f}%")
            found.append({**{k: t[k] for k in ("uid", "county", "accounts", "point", "dossier")},
                          "kind": "dossier" if t["dossier"] else "account",
                          "requirement": req["status"], "met_by_both": both, "mapped_acres": ac["mapped_acres"],
                          "appraisal_acres": ac["appraisal_acres"], "discrepancy_pct": ac.get("discrepancy_pct"),
                          "links": {"corroborated": corr, "candidate": cand} if links else None, "why": why})
    found.sort(key=lambda r: (0 if r["met_by_both"] else 1 if r["requirement"] == "met" else 2,
                              0 if r["dossier"] else 1,
                              -((r["links"] or {}).get("corroborated") or 0), abs(r["discrepancy_pct"] or 0),
                              r["accounts"][0]))
    if only_uids:
        return {"counts": counts, "matched_uids": sorted(r["uid"] for r in found)}
    shown = found[:max(1, min(int(limit), 200))]
    if need:
        for r in shown:
            if r["point"]:
                w = LAND.water_read(r["point"][0], r["point"][1], r["county"], r["mapped_acres"], need)
                r["water"] = {"district": (w.get("stamps") or {}).get("parcel.gcd"),
                              "aquifer": (w.get("stamps") or {}).get("parcel.major_aquifer"),
                              "readiness_water_score": w.get("score"), "basis": "estimated",
                              "first_to_confirm": (w.get("confirm") or [None])[0]}
    return {"query": {"text": text, "counties": counties, "acres_min": lo, "acres_max": hi, "water_afy": need},
            "understood": p.get("understood") or [], "order": ORDER, "counts": counts,
            "returned": len(shown), "results": shown,
            "note": "the acreage is held by both measures; an unresolved tract needs a survey before it is relied on"
                    + ("; the water score is the Readiness Water component, shown beside the order, not in it"
                       if need else "")}


def _facts_at(point: tuple) -> dict:
    """What the records say at a point: the groundwater district and its rules, the major and minor aquifers,
    TWDB's brackish studies, the management area and the planning region."""
    lay = LAND.at_point(*point).get("layers") or {}
    names = lambda k: (lay.get(k) or {}).get("names") or []           # noqa: E731
    gcd = LAND.stamps(*point).get("parcel.gcd")
    return {"gcd": gcd, "majors": names("aquifers"), "minors": names("minor_aquifers"),
            "brackish": names("brackish_aquifers"), "rules": _rules_of(gcd), "gma": names("gma"),
            "rwpa": names("rwpa")}


def _rules_of(gcd: str | None) -> dict | None:
    if not gcd:
        return None
    rd = _readiness()
    key = rd.rules_keys().get(gcd) or gcd
    e = rd.district_rules().get(key)
    if not e:
        return {"district": gcd, "status": "not encoded", "note": "the district's rules are not in the store"}
    return {"district": gcd, "status": e.get("status"), "per_acre_afy": e.get("production_limit_afy_per_acre"),
            "as_of": str(e.get("as_of")) if e.get("as_of") else None, "source": e.get("source_title"),
            "basis": "reported"}


def water(county: str, *, aquifer: str | None = None, brackish: bool | None = None, district: str | None = None,
          rule: str | None = None, acres_min: float | None = None, limit: int = 100,
          only_uids: bool = False) -> dict:
    """The water evidence at each outline's point in a county, narrowed by aquifer (a name or part of one, major or
    minor), brackish (True: inside an area TWDB has studied for brackish groundwater), district (a name or part of
    one; 'none' for outside every district), rule ('no_cap' or 'cap', as the rules store reads the district) and a
    minimum of roll or drawn acres. only_uids: the counts and the matching tracts' ids alone."""
    rows, counts = [], {"considered": 0, "matched": 0}
    for t in tracts(county):
        if not t["point"]:
            continue
        counts["considered"] += 1
        ac = t["acreage"]
        if acres_min and max(ac["mapped_acres"] or 0, ac["appraisal_acres"] or 0) < acres_min:
            continue
        f = _facts_at(t["point"])
        gcd, majors, minors, brk, rules = f["gcd"], f["majors"], f["minors"], f["brackish"], f["rules"]
        if aquifer and not any(aquifer.lower() in n.lower() for n in majors + minors):
            continue
        if brackish is True and not brk:
            continue
        if brackish is False and brk:
            continue
        if district:
            if district.lower() == "none":
                if gcd:
                    continue
            elif not gcd or district.lower() not in gcd.lower():
                continue
        if rule == "no_cap" and not (rules and rules.get("status") == "NO_CAP"):
            continue
        if rule == "cap" and not (rules and rules.get("per_acre_afy")):
            continue
        counts["matched"] += 1
        rows.append({"uid": t["uid"], "accounts": t["accounts"], "point": t["point"],
                     "kind": "dossier" if t["dossier"] else "account",
                     "mapped_acres": ac["mapped_acres"], "appraisal_acres": ac["appraisal_acres"],
                     "facts": {"district": gcd or "none: outside every groundwater conservation district",
                               "district_rules": rules, "major_aquifers": majors, "minor_aquifers": minors,
                               "brackish_studied": brk, "gma": f["gma"], "planning_region": f["rwpa"]},
                     "read_at": "the outline's centroid"})
    if only_uids:
        return {"counts": counts, "matched_uids": sorted(r["uid"] for r in rows)}
    rows.sort(key=lambda r: (-(r["appraisal_acres"] or r["mapped_acres"] or 0), r["accounts"][0]))
    return {"county": str(county).strip().title(),
            "filters": {"aquifer": aquifer, "brackish": brackish, "district": district, "rule": rule,
                        "acres_min": acres_min}, "counts": counts, "results": rows[:max(1, min(int(limit), 500))],
            "order": "largest roll acres first", "never": NEVER,
            "sources": "TWDB aquifer, brackish-study, district and planning maps; the district rules store"}


def miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle miles between two points."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 3958.7613 * math.asin(math.sqrt(h))


_points: dict = {}
_points_lock = threading.Lock()


def _county_points() -> dict:
    """Every point the large-tract inventory holds, by county, read once: which counties a radius reaches."""
    with _points_lock:
        if not _points:
            try:
                with gzip.open(REC.INVENTORY, "rt", encoding="utf-8") as fh:
                    for r in csv.DictReader(fh):
                        try:
                            pt = (float(r["lat"]), float(r["lon"]))
                        except (TypeError, ValueError):
                            continue
                        _points.setdefault(r["county"].strip().title(), []).append(pt)
            except OSError:
                pass
        return _points


def counties_near(lat: float, lon: float, within_mi: float) -> list[str]:
    """The counties whose inventory holds a point within the radius of a point."""
    dlat, dlon = within_mi / 68.7, within_mi / max(1.0, 69.17 * math.cos(math.radians(lat)))
    return sorted(c for c, pts in _county_points().items()
                  if any(abs(a - lat) <= dlat and abs(b - lon) <= dlon and miles(lat, lon, a, b) <= within_mi
                         for a, b in pts))


def point_of(county: str, accounts: list[str]) -> tuple[float, float] | None:
    """A property's point: the centroid of the first of its accounts the inventory holds with one."""
    have = {r["account"]: r for r in REC.county_inventory(county)}
    for a in accounts:
        r = have.get(a)
        if r and r["lat"] is not None and r["lon"] is not None:
            return (r["lat"], r["lon"])
    return None


def _questions(f: dict, d: float, prof: dict | None, here_gcd: str | None) -> dict:
    """What to ask the district, a driller and an engineer about one tract: questions, never answers."""
    aq = ", ".join(f["majors"] + f["minors"]) or "whatever water-bearing rock lies under the point"
    need = ""
    if prof:
        a = prof["average"]
        need = (f" for {a['afy']:,.1f} acre-feet a year ({a['gpm']:,.0f} gpm on average, "
                f"{prof['peak']['gpm']:,.0f} gpm at the peak)")
        if prof.get("period"):
            need += f", {prof['period']['acre_feet']:,.1f} acre-feet over {prof['period']['days']:g} days"
    if f["gcd"]:
        dist = [f"What would {f['gcd']} require to permit production from wells on this tract{need}?",
                "What spacing from other wells and from the tract's lines applies, and how do the district's "
                "production limits apply to the tract's acres?",
                f"May the water be moved {d:,.1f} miles (a straight line) to the project"
                + (" and out of the district" if f["gcd"] != here_gcd else "") + ", and on what terms and fees?"]
    else:
        dist = ["No groundwater conservation district is mapped at the point: which rules and agencies govern "
                f"production and transport here{need}? Ask counsel and the state's water agencies."]
    yld = (prof or {}).get("wells_at_yield")
    drill = [f"What depth to water and what yield should a well expect in {aq} at this point, and what do the "
             "nearest wells' records show?"]
    if yld:
        drill.append(f"What would {yld['wells']} wells of {yld['yield_gpm']:g} gpm each take here: depth, casing, "
                     "the spacing between them, and a pumping test?")
    eng = [f"A line of at least {d:,.1f} miles from the tract to the project: what route, pipe size and pumping"
           + (f" for {prof['peak']['gpm']:,.0f} gpm at the peak?" if prof else "?"),
           "What storage and treatment would the project's needs ask, once the water is tested?"]
    return {"district": dist, "driller": drill, "engineer": eng}


def water_near(center: tuple[float, float], *, within_mi: float = 10.0, demand: dict | None = None,
               aquifer: str | None = None, acres_min: float | None = None, limit: int = 25, lens_for: int = 10,
               exclude_uid: str | None = None, exclude_point: bool = False, only_uids: bool = False) -> dict:
    """Tracts within a radius of a point, as places to investigate for a water supply, in the stated order: the
    evidence at each, Acre's Readiness Water read for the need, the lens's supply facts for the nearest lens_for,
    the least line and the wells a stated yield asks for, and the questions to ask. demand: as a property takes it
    ({"value", "unit", "days", "peak_factor", "well_yield_gpm"}). exclude_point leaves out the tracts drawn on the
    center's own outline (the same centroid). only_uids: the counts and the matching tracts' ids alone, with
    nothing read at them."""
    if not 0 < within_mi <= MAX_MI:
        raise ValueError(f"within_mi is above nought and at most {MAX_MI:g}")
    prof = None
    if demand:
        prof = W.profile(float(demand["value"]), demand["unit"], days=demand.get("days"),
                         peak_factor=demand.get("peak_factor") or 1.0, well_yield_gpm=demand.get("well_yield_gpm"))
    need_afy = prof["average"]["afy"] if prof else None
    lat0, lon0 = center
    here = _facts_at(center)
    cs = counties_near(lat0, lon0, within_mi)
    counts = {"counties": len(cs), "considered": 0, "within": 0, "matched": 0}
    found = []
    for county in cs:
        for t in tracts(county):
            if not t["point"] or t["uid"] == exclude_uid:
                continue
            counts["considered"] += 1
            d = miles(lat0, lon0, *t["point"])
            if d > within_mi or (exclude_point and d < 0.005):
                continue
            counts["within"] += 1
            ac = t["acreage"]
            if acres_min and max(ac["mapped_acres"] or 0, ac["appraisal_acres"] or 0) < acres_min:
                continue
            majors, minors = LAND.aquifers_at(*t["point"])          # the sort reads the aquifers alone
            if aquifer and not any(aquifer.lower() in n.lower() for n in majors + minors):
                continue
            counts["matched"] += 1
            found.append((0 if majors else 1 if minors else 2, d, t))
    found.sort(key=lambda r: (r[0], r[1], r[2]["uid"]))
    if only_uids:
        return {"counts": counts, "matched_uids": sorted(t["uid"] for _, _, t in found)}
    yld = (prof or {}).get("wells_at_yield")
    rows = []
    for i, (tier, d, t) in enumerate(found[:max(1, min(int(limit), 50))]):
        lat, lon = t["point"]
        ac = t["acreage"]
        f = _facts_at(t["point"])
        wr = LAND.water_read(lat, lon, t["county"], ac["appraisal_acres"] or ac["mapped_acres"], need_afy)
        if i < lens_for:
            lz = LAND.oilfield_lens(lat, lon, t["county"], f["gcd"])
            sup = next((p for p in lz.get("parts") or [] if p.get("part") == "supply"), None)
            ev = ({"read": True, "from": "the oilfield lens at the tract's centroid",
                   "facts": [{"row": x.get("row"), "text": x.get("text") or x.get("silence"),
                              "said": bool(x.get("text")), "read": x.get("read"), "read_last": x.get("read_last")}
                             for x in sup.get("facts") or []]}
                  if sup else {"read": False, "availability": lz.get("availability")})
        else:
            ev = {"read": False, "note": f"read for the nearest {lens_for} only: open the tract's Water tab"}
        rows.append({"uid": t["uid"], "county": t["county"], "kind": "dossier" if t["dossier"] else "account",
                     "accounts": t["accounts"], "point": t["point"], "distance_mi": round(d, 2), "tier": TIERS[tier],
                     "mapped_acres": ac["mapped_acres"], "appraisal_acres": ac["appraisal_acres"],
                     "facts": {"district": f["gcd"] or "none: outside every groundwater conservation district",
                               "district_rules": f["rules"], "major_aquifers": f["majors"],
                               "minor_aquifers": f["minors"], "brackish_studied": f["brackish"], "gma": f["gma"],
                               "planning_region": f["rwpa"]},
                     "readiness_water": {"score": wr.get("score"), "confidence": wr.get("confidence"),
                                         "basis": wr.get("basis"), "need_afy": need_afy,
                                         "confirm": (wr.get("confirm") or [])[:5],
                                         "penalties": (wr.get("penalties") or [])[:3],
                                         "availability": wr.get("availability")},
                     "supply_evidence": ev,
                     "infrastructure": {"line_mi_at_least": round(d, 1),
                                        "wells_at_yield": yld["wells"] if yld else None, "basis": "estimated",
                                        "note": "a straight line is the shortest a line could run; wells are counted "
                                                "at the stated yield, which no well here has shown"},
                     "questions": _questions(f, d, prof, here["gcd"])})
    return {"center": {"point": [lat0, lon0], "district": here["gcd"] or "none mapped",
                       "aquifers": here["majors"] + here["minors"]},
            "within_mi": within_mi, "demand": prof, "need_afy": need_afy, "counts": counts, "order": NEAR_ORDER,
            "results": rows, "limitations": list(NEAR_LIMITS), "next_steps": list(NEAR_STEPS), "never": NEVER,
            "read_at": "each tract's centroid",
            "sources": "TWDB aquifer, brackish-study, district and planning maps; the district rules store; Acre's "
                       "Readiness Water component; the oilfield lens (TWDB drillers' reports and the stores it names)"}
