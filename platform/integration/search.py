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

A tract a research dossier holds is said with the dossier's accounts and id, as the pilot says it.
"""
from __future__ import annotations

import os
import sys

from . import acreage as A
from . import identity as I
from .sources import acre_land as LAND
from .sources import acre_records as REC

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ORDER = ("requirement met by both measures first, then met with one measure unknown, then unresolved; within each, "
         "researched tracts first, then more corroborated document links, then the smaller disagreement between the "
         "drawn and roll acres, then the account number")
NEVER = "Nothing here says water is available, a yield, a production right or a permit."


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
            acres_max: float | None = None, water_afy: float | None = None, limit: int = 25) -> dict:
    """The tracts of the named counties that a project's acreage requirement does not rule out, in the stated
    order, each with why; the water need, when given, read at each returned tract's point."""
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
          rule: str | None = None, acres_min: float | None = None, limit: int = 100) -> dict:
    """The water evidence at each outline's point in a county, narrowed by aquifer (a name or part of one, major or
    minor), brackish (True: inside an area TWDB has studied for brackish groundwater), district (a name or part of
    one; 'none' for outside every district), rule ('no_cap' or 'cap', as the rules store reads the district) and a
    minimum of roll or drawn acres."""
    rows, counts = [], {"considered": 0, "matched": 0}
    for t in tracts(county):
        if not t["point"]:
            continue
        counts["considered"] += 1
        ac = t["acreage"]
        if acres_min and max(ac["mapped_acres"] or 0, ac["appraisal_acres"] or 0) < acres_min:
            continue
        lay = LAND.at_point(*t["point"]).get("layers") or {}
        names = lambda k: (lay.get(k) or {}).get("names") or []           # noqa: E731
        st = LAND.stamps(*t["point"])
        gcd = st.get("parcel.gcd")
        majors, minors, brk = names("aquifers"), names("minor_aquifers"), names("brackish_aquifers")
        rules = _rules_of(gcd)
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
                               "brackish_studied": brk, "gma": names("gma"), "planning_region": names("rwpa")},
                     "read_at": "the outline's centroid"})
    rows.sort(key=lambda r: (-(r["appraisal_acres"] or r["mapped_acres"] or 0), r["accounts"][0]))
    return {"county": str(county).strip().title(),
            "filters": {"aquifer": aquifer, "brackish": brackish, "district": district, "rule": rule,
                        "acres_min": acres_min}, "counts": counts, "results": rows[:max(1, min(int(limit), 500))],
            "order": "largest roll acres first", "never": NEVER,
            "sources": "TWDB aquifer, brackish-study, district and planning maps; the district rules store"}
