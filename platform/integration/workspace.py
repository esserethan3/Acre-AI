"""The unified property workspace: one property, read from both products' records, in twelve tabs.

A workspace is built from what the machine holds, each part with its source, basis and availability:

    overview    location, acreage and its disagreement, suitability against a requirement, the risks, what is
                missing, the next actions
    surface     acreage reconciliation and the overlays at the tract
    water       the Readiness Water component, the district and its rules, a project's demand in every unit
    minerals    the Railroad Commission's wells on and under the tract; Renovo's mineral reads when it answers
    ownership   the surface accounts on the roll; mineral ownership as not determined
    title       the recorded instruments, their relationships, what is unresolved and the indexes' gaps
    infrastructure, assembly, financial    what can be read here, and what cannot, with the reason
    risks       every flag the reads raise, and what would change them
    activity    the snapshot dates, and saving to a project
    reports     the exports

Nothing is hardcoded about a tract: every count and acreage comes from its records when the workspace is built,
and the records' own dates travel with it. A party's name is never part of a workspace.
"""
from __future__ import annotations

import datetime as _dt
import re

from . import acreage as A
from . import flags as F
from . import identity as I
from . import provenance as P
from . import water_demand as W
from .sources import acre_infra as INFRA
from .sources import acre_land as LAND
from .sources import acre_links as LINKS
from .sources import acre_outline as OUTLINE
from .sources import acre_records as REC
from .sources import renovo as RENOVO

TABS = ("overview", "surface", "water", "minerals", "ownership", "title", "infrastructure", "assembly",
        "financial", "risks", "activity", "reports")
DISCLAIMER = ("A research workspace assembled from public records and the platform's reads of them. It is not a "
              "title opinion, a survey, a water availability determination or legal advice.")


def _ref_key(ref: str | None) -> str:
    return re.sub(r"\s+", " ", str(ref or "")).strip()


def identity_for(county: str, did: str, sc: dict, wells: dict) -> tuple[str, dict, I.Crosswalk]:
    """The property's canonical id, its survey unit and the crosswalk of every identifier the records give it."""
    s = sc.get("survey") or {}
    unit = I.survey_unit(sc.get("county_fips"), s.get("abstract"), s.get("block"), s.get("section"))
    uid = I.property_uid(unit)
    cw = I.Crosswalk()
    src = f"{REC.SOURCE}:{county.lower()}/{did}/scope.json"
    for kind, value in (("county_fips", unit["county_fips"]), ("county", sc.get("county")),
                        ("abstract", unit["abstract"]), ("block", unit["block"]), ("section", unit["section"]),
                        ("survey", s.get("survey"))):
        if value:
            cw.link(uid, I.Identifier(kind, value, src), "exact_identifier",
                    evidence=[P.evidence(f"the dossier names the tract's {kind}", "reported", src)])
    inv = {a["account"]: a for a in REC.accounts_for_acreage(county, did)}
    for a in sc.get("accounts") or []:
        apn = a["apn"]
        seg = apn.split("-")[1] if apn.count("-") >= 2 else ""
        ev = [P.evidence(f"the dossier lists the account as drawn over the section at {a.get('drawn_acres')} ac",
                         "reported", src),
              P.evidence(f"the roll's legal description reads {a.get('legal_on_roll')!r}", "reported",
                         "StratMap Land Parcels 2026 (Martin CAD roll)")]
        conflicts = []
        if seg and seg.lstrip("0") == unit["section"]:
            ev.append(P.evidence(f"the account number's second segment is {seg}, the section's number", "inferred",
                                 src))
        if a.get("legal_on_roll") and unit["section"] not in re.findall(r"\d+", a["legal_on_roll"]):
            conflicts.append("the roll's legal description does not give the section's number")
        cw.link(uid, I.Identifier("cad_account", apn, "StratMap Land Parcels 2026", "2026"), "spatial_overlap",
                evidence=ev, conflicts=conflicts, source=src)
        if inv.get(apn, {}).get("in_parcel_inventory"):
            cw.link(uid, I.Identifier("acre_site", f"{sc.get('county')}/{apn}", "acre.parcel_index"),
                    "spatial_overlap", evidence=ev[:1], conflicts=conflicts, source=src)
        m = re.search(r"PROP_ID (\d+)", a.get("note") or "")
        if m:
            cw.link(uid, I.Identifier("parcel_id", m.group(1), "StratMap Land Parcels 2026", "2026"),
                    "spatial_overlap", evidence=[P.evidence("the dossier read the account from this polygon",
                                                            "reported", src)], conflicts=conflicts, source=src)
    for w in wells.get("wells") or []:
        if not w["on_tract"]:
            continue
        ss = w.get("surface_survey") or {}
        conflicts = []
        if ss.get("section") and ss["section"] != unit["section"]:
            conflicts.append(f"the drilling permit puts the surface location in Section {ss['section']}"
                             + (f" (A-{ss['abstract']})" if ss.get("abstract") else ""))
        cw.link(uid, I.Identifier("api", w["api10"], "Railroad Commission of Texas", wells.get("retrieved")),
                "spatial_overlap", conflicts=conflicts, source="rrc.json",
                evidence=[P.evidence("the Commission's map places the well on the section", "reported",
                                     "Railroad Commission of Texas, public map service", as_of=wells.get("retrieved"))])
    return uid, unit, cw


def placement(w: dict, unit: dict) -> dict:
    """Where a well sits by each of two sources: the Commission's map (a surface on the section, or a lateral under
    it) and the drilling permit's surface section. When they disagree the well is 'disputed', for a person to
    settle; it is never drawn or counted as on the tract on one source's word."""
    ss = w.get("surface_survey") or {}
    sec, blk = str(ss.get("section") or "").strip(), str(ss.get("block") or "").strip().upper()
    same = bool(sec) and sec == str(unit.get("section") or "") and (
        not blk or not unit.get("block") or blk == str(unit["block"]).upper())
    permit = (f"Section {sec}" + (f" (A-{ss['abstract']})" if ss.get("abstract") else "")) if sec else None
    on_map = ("a surface on the section" if w.get("on_tract") else
              "a lateral under the section" if w.get("lateral_under") else "near the section")
    if w.get("on_tract"):
        kind = "disputed" if sec and not same else "on"
    else:
        kind = "disputed" if same else "off"
    say = {"on": "on the tract",
           "off": "a lateral under the tract, drilled from off it" + (f", in {permit}" if permit else ""),
           "disputed": f"the Commission's map shows {on_map}; the permit puts the surface in {permit}"}[kind]
    return {"kind": kind, "map": on_map, "permit_surface": permit, "say": say, "basis": "reported"}


def _wells_with_surveys(county: str, did: str) -> dict:
    w = REC.wells(county, did)
    raw = REC._json(REC.os.path.join(REC.dossier_dir(county, did), "rrc.json"), {}) or {}
    ss = {x.get("api10"): {k: (x.get("surface_survey") or {}).get(k) for k in ("section", "block", "abstract")}
          for x in raw.get("wells") or []}
    for x in w.get("wells") or []:
        x["surface_survey"] = ss.get(x["api10"]) or {}
    return w


def build(county: str, did: str, *, min_acres: float | None = None, max_acres: float | None = None,
          demand: dict | None = None, renovo: RENOVO.RenovoClient | None = None,
          today: _dt.date | None = None, renovo_web: str | None = None) -> dict:
    """The workspace of a dossier-backed property. min_acres/max_acres: a project's acreage requirement. demand:
    {"value": .., "unit": "gpm|gpd|bbl_per_day|afy|mgd", "days": .., "peak_factor": .., "well_yield_gpm": ..}.
    renovo_web: Renovo's address for a browser's links (RENOVO_WEB_URL when not given)."""
    av_rec = REC.availability(county, did)
    if av_rec.status == "unavailable":
        raise FileNotFoundError(av_rec.reason)
    sc = REC.scope(county, did)
    wells = _wells_with_surveys(county, did)
    uid, unit, cw = identity_for(county, did, sc, wells)
    for w in wells.get("wells") or []:
        w["placement"] = placement(w, unit)
    accts = REC.accounts_for_acreage(county, did)
    recon = A.reconcile(accts)
    req = A.requirement(recon, min_acres, max_acres) if (min_acres or max_acres) else None
    links = LINKS.account_links(county, [a["account"] for a in accts])
    reg = REC.register(county, did)
    entries = {e for i in reg["instruments"] for e in i["index_entries"]}
    now = REC.located_now(county, entries)
    docs_now = {v["doc_id"] for v in now.get("entries", {}).values() if v.get("doc_id")}
    cites = REC.citations(county, docs_now | {i["doc_id"] for i in reg["instruments"] if i.get("doc_id")})
    checks = REC.machine_checks(county, did)
    finds = REC.findings(county, did)
    gaps = REC.gaps(county, did)
    centroid = next((a["centroid"] for a in accts if a.get("centroid")), None)
    outl = OUTLINE.for_accounts(sc.get("county") or county, [a["apn"] for a in sc.get("accounts") or []])
    renovo = renovo or RENOVO.RenovoClient(F.renovo_url())
    ren = RENOVO.mineral_desk(renovo_web if renovo_web is not None else F.renovo_web_url(), renovo.find_tract(unit))

    # ---- title: instruments, then, and now
    by_doc = {i["doc_id"]: i for i in reg["instruments"] if i.get("doc_id")}
    located_entries = {k: v for k, v in now.get("entries", {}).items() if v.get("status") in ("confirmed",
                                                                                               "page_located")}
    inst_now_located = sum(1 for i in reg["instruments"]
                           if any(e in located_entries for e in i["index_entries"]))
    not_located = [i for i in reg["instruments"] if not any(e in located_entries for e in i["index_entries"])]
    made = cites.get("made", [])
    open_cites = [c for c in made if c["status"] in ("not_located", "not_read_yet", "not_delivered")]
    other_county = [c for c in made if c["status"] == "other_county"]
    relationships = []
    for c in made + cites.get("received", []):
        if c["status"] == "resolved" and c.get("to_doc") and c.get("from_doc"):
            relationships.append({"from_doc": c["from_doc"], "to_doc": c["to_doc"], "kind": c["kind"],
                                  "reference": " ".join(str(x) for x in (c.get("series"), c.get("volume"),
                                                                         c.get("page")) if x),
                                  "series_inferred": c["series_inferred"], "page_id": c.get("page_id"),
                                  "lines": c.get("lines")})
    lease_release = []
    for rel in relationships:
        a, b = by_doc.get(rel["from_doc"]), by_doc.get(rel["to_doc"])
        if a and b and (a.get("lane") == "Releases" or "REL" in str(a.get("type") or "").upper()) \
                and b.get("lane") == "Oil and gas leases":
            lease_release.append({"release": {k: a[k] for k in ("ref", "filed", "type", "doc_id")},
                                  "lease": {k: b[k] for k in ("ref", "filed", "type", "doc_id")},
                                  "series_of_the_cited_volume": rel["reference"].split(" ")[0]
                                  if rel["reference"] else None,
                                  "evidence": rel, "basis": "unverified",
                                  "note": "the release cites the lease by volume and page, as read from its scan; "
                                          "the series is inferred where the citation does not write it"})

    # ---- water
    need_afy = None
    dem = None
    if demand:
        dem = W.profile(float(demand["value"]), demand["unit"], days=demand.get("days"),
                        peak_factor=float(demand.get("peak_factor") or 1.0),
                        hours_per_day=float(demand.get("hours_per_day") or 24.0),
                        well_yield_gpm=demand.get("well_yield_gpm"))
        need_afy = dem["average"]["afy"]
    water = (LAND.water_read(centroid[0], centroid[1], sc.get("county") or county, recon["mapped_acres"], need_afy)
             if centroid else {"availability": P.Availability("unavailable", LAND.WATER_SOURCE,
                                                              "no point is held for the tract").to_dict()})
    overlays = LAND.at_point(*centroid) if centroid else {"availability": P.Availability(
        "unavailable", LAND.SOURCE, "no point is held for the tract").to_dict()}

    # ---- risks, gaps, next actions
    risks = []
    for f in recon["flags"]:
        risks.append({"risk": f, "kind": "acreage", "basis": "measured"})
    if req and req["status"] == "unresolved":
        risks.append({"risk": f"the {req['requirement_acres']}-acre requirement is unresolved: {req['reason']}",
                      "kind": "acreage", "basis": "measured"})
    missing_accounts = [a for a, n in (links.get("links") or {}).items() if n == 0]
    for a in accts:
        if not a["in_parcel_inventory"]:
            risks.append({"risk": f"account {a['account']} is not in the parcel inventory", "kind": "identity",
                          "basis": "measured"})
    for a in missing_accounts:
        risks.append({"risk": f"account {a} has no document link in the county records' indexes", "kind": "title",
                      "basis": "measured"})
    for m in cw.review_queue():
        if m.conflicts:
            risks.append({"risk": f"{m.identifier.kind} {m.identifier.value}: " + "; ".join(m.conflicts),
                          "kind": "identity", "basis": "reported"})
    for w in wells.get("wells") or []:
        if w["placement"]["kind"] == "disputed" and not w.get("on_tract"):
            risks.append({"risk": f"api {w['api10']}: {w['placement']['say']}", "kind": "identity",
                          "basis": "reported"})
    risks.append({"risk": f"{len(checks['instruments'])} instruments were checked against their scans by an assistant,"
                          " and none by a person", "kind": "title", "basis": "unverified"})
    risks.append({"risk": "mineral ownership and any severance are not determined from these records",
                  "kind": "minerals", "basis": "inferred"})

    checklist = _checklist(recon, req, accts, missing_accounts, not_located, open_cites, checks, wells, cw, sc,
                           water, ren)

    tabs = {
        "overview": {
            "location": {"county": sc.get("county"), "county_fips": unit["county_fips"], "survey_unit": unit,
                         "outline": {"availability": outl["availability"],
                                     "outlines": [{k: v for k, v in p.items() if k != "rings"}
                                                  for p in outl.get("outlines") or []]},
                         "title": sc.get("title"), "centroid": centroid, "centroid_basis": "the parcel inventory's "
                         "centroid of the accounts' shared outline; the outline itself is not held here"},
            "acreage": {k: recon[k] for k in ("mapped_acres", "appraisal_acres", "discrepancy_acres",
                                              "discrepancy_pct", "drawn_acres_if_each_account_were_counted")},
            "requirement": req,
            "water": {"district": (water.get("stamps") or {}).get("parcel.gcd"),
                      "aquifer": (water.get("stamps") or {}).get("parcel.major_aquifer"),
                      "readiness_water_score": water.get("score")},
            "minerals": {"wells_on_tract": wells.get("wells_on_tract"), "laterals_under": wells.get("laterals_under")},
            "title": {"instruments": len(reg["instruments"]), "index_entries": reg["index_entries"],
                      "located_then": reg["located"], "located_now": inst_now_located},
            "risks": [r["risk"] for r in risks],
            "missing": _missing(overlays, ren),
            "next_actions": [c["item"] for c in checklist[:6]],
            "confidence": "low: the acreage measures disagree and no record here is human-reviewed"
                          if req and req["status"] == "unresolved" else "medium",
            "disclaimer": DISCLAIMER},
        "surface": {"acreage": recon, "requirement": req, "overlays": overlays, "outline": outl,
                    "constraints_read_at": "centroid" if centroid else None,
                    "not_read_here": ["floodplain (FEMA, live per tract)", "wetlands (live)", "slope and relief "
                                      "(3DEP, live)", "road frontage and access (live)",
                                      "the parcel outline (TxGIO, live)"]},
        "water": {"readiness_water": water, "demand": dem,
                  "oilfield_water": {"route": "oilfield-lens", "basis": "reported",
                                     "note": "read on its own route; kept apart from the Readiness Water score"},
                  "never": "Nothing here says water is available, a yield, a production right or a permit."},
        "minerals": {"wells": wells, "renovo": ren,
                     "lease_lanes": {lane: sum(1 for i in reg["instruments"] if i["lane"] == lane)
                                     for lane in sorted({i["lane"] for i in reg["instruments"] if i.get("lane")})},
                     "mineral_ownership": "not determined",
                     "note": "A well on or under the tract does not show that any instrument in the register covers "
                             "it. Unleased status is never inferred from a missing record."},
        "ownership": {"surface_accounts": [{"account": a["apn"], "legal_acres": a.get("legal_acres"),
                                            "market_value": a.get("market_value"), "owner": "withheld"}
                                           for a in sc.get("accounts") or []],
                      "appraisal_source": sc.get("appraisal_source"),
                      "mineral_ownership": "not determined",
                      "note": "Current ownership is not inferred from historical deeds; surface accounts are surface "
                              "only."},
        "title": {"register_as_of": reg.get("as_of"), "reconcile_as_of": now.get("as_of"),
                  "instruments": reg["instruments"], "index_entries": reg["index_entries"],
                  "index_entries_by_source": reg.get("index_entries_by_source"),
                  "then": {"located": reg["located"], "read": reg["read"], "machine_checked": reg["machine_checked"]},
                  "now": {"located": inst_now_located, "not_located": [i["ref"] for i in not_located],
                          "entries_located": len(located_entries)},
                  "machine_checks": checks, "findings": finds, "relationships": relationships,
                  "lease_release": lease_release,
                  "unresolved_citations": [{k: c[k] for k in ("from_doc", "status", "series", "volume", "page",
                                                              "instrument")} for c in open_cites],
                  "citations_to_other_counties": len(other_county),
                  "citations_made": {s: sum(1 for c in made if c["status"] == s)
                                     for s in sorted({c["status"] for c in made})},
                  "gaps": gaps, "search_limits": sc.get("search_limits"),
                  "not_a_title_opinion": sc.get("not_a_title_opinion"), "parties": "withheld"},
        "infrastructure": INFRA.near(centroid[0], centroid[1], overlays) if centroid else {
            "availability": P.Availability("unavailable", INFRA.SOURCE, "no point is held for the tract").to_dict()},
        "assembly": {"availability": P.Availability(
            "unavailable", "acre.assembly", "adjoining parcels need the parcel outlines (TxGIO), not held here"
        ).to_dict(), "note": "adjacency is never read from centroids"},
        "financial": {"reported": {"roll_market_value_total": sum(a.get("market_value") or 0
                                                                  for a in sc.get("accounts") or []),
                                   "basis": "reported (2026 roll, surface only)"},
                      "assumptions_needed": ["purchase price", "acquisition, survey and title expenses",
                                             "development costs"],
                      "note": "No cost or price is supplied by the platform here: the user enters each assumption."},
        "risks": {"risks": risks},
        "activity": {"snapshot": {"register": reg.get("as_of"), "reconcile": now.get("as_of"),
                                  "railroad_commission": wells.get("retrieved"),
                                  "roll": "2026"},
                     "built": (today or _dt.date.today()).isoformat()},
        "reports": {"formats": ["md", "html", "json", "csv", "geojson"]},
    }
    return {"uid": uid, "title": sc.get("title"), "county": sc.get("county"), "dossier": did,
            "identity": {"survey_unit": unit, "crosswalk": cw.to_dict()},
            "availability": {"acre.records": av_rec.to_dict(),
                             "acre.overlays": overlays.get("availability"),
                             "acre.readiness.water": water.get("availability"),
                             "renovo": ren["availability"]},
            "tabs": tabs, "checklist": checklist, "disclaimer": DISCLAIMER}


def _missing(overlays: dict, ren: dict) -> list[str]:
    out = ["the parcel outline (only the centroid is held)", "floodplain, wetlands, slope and access (read live)"]
    if (ren.get("availability") or {}).get("status") != "available":
        out.append("Renovo's mineral, lease and title reads (" + (ren.get("availability") or {}).get("reason", "")
                   + ")")
    return out


def _checklist(recon, req, accts, missing_accounts, not_located, open_cites, checks, wells, cw, sc, water,
               ren) -> list[dict]:
    items = []

    def add(item, why, kind):
        items.append({"id": f"dd-{len(items) + 1:02d}", "item": item, "why": why, "kind": kind, "status": "open"})

    if recon.get("discrepancy_acres") and abs(recon["discrepancy_acres"]) > A.DEFAULT_TOLERANCE:
        add("Order a boundary survey of the tract", f"the mapped outline and the roll differ by "
            f"{abs(recon['discrepancy_acres']):,.1f} ac" + (f"; the {req['requirement_acres']}-acre requirement is "
                                                             "unresolved" if req and req["status"] == "unresolved"
                                                             else ""), "acreage")
    for a in accts:
        if not a["in_parcel_inventory"]:
            add(f"Confirm account {a['account']} with the appraisal district", "it is not in the parcel inventory",
                "identity")
    for a in missing_accounts:
        add(f"Search the county records for instruments on account {a}", "no read instrument is linked to it",
            "title")
    pending = [m for m in cw.review_queue() if m.identifier.kind == "cad_account"]
    if pending:
        add(f"Confirm the {len(pending)} appraisal accounts' tie to the section", "the tie rests on the outline and "
            "the account number, not on a legal description", "identity")
    if not_located:
        add(f"Locate the {P.plural(len(not_located), 'instrument')} not yet found in the delivered volumes",
            ", ".join(i["ref"] for i in not_located[:6]), "title")
    if open_cites:
        add(f"Resolve {P.plural(len(open_cites), 'open citation')} made by the read instruments",
            "instrument numbers not located, volumes not yet read, or not delivered", "title")
    if checks.get("instruments"):
        add(f"Have a person review the {P.plural(len(checks['instruments']), 'machine-checked instrument')}",
            "an assistant's visual check is not human review", "title")
    add("Obtain a title examination by a licensed attorney", sc.get("not_a_title_opinion") or "not a title opinion",
        "title")
    add("Determine mineral ownership and any severance", "these records do not determine it", "minerals")
    conflicted = [w["api10"] for w in wells.get("wells") or [] if (w.get("placement") or {}).get("kind") == "disputed"]
    if conflicted:
        one = len(conflicted) == 1
        add(f"Confirm where {'well' if one else 'wells'} {', '.join(conflicted)} {'was' if one else 'were'} drilled",
            "the Commission's map and the drilling permit disagree on the surface's section", "minerals")
    if wells.get("wells_on_tract"):
        add("Confirm current leases and any held-by-production status with the operators and the Commission",
            f"{wells['wells_on_tract']} wells are mapped on the tract", "minerals")
    gcd = (water.get("stamps") or {}).get("parcel.gcd")
    if gcd and gcd != "NONE":
        add(f"Ask {gcd} what a permit for the project's water would require", "the district's rules govern "
            "production and spacing", "water")
    if (ren.get("availability") or {}).get("status") != "available":
        add("Read the tract in Renovo when it is available", (ren.get("availability") or {}).get("reason", ""),
            "minerals")
    add("Inspect the surface: pads, roads, pipelines and access", "roads are measured from the tract's point "
        "only; pipelines, transmission and access are not held here", "surface")
    return items
