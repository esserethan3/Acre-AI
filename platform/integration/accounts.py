"""The workspace of a property known only by its appraisal accounts: no research dossier, no register.

A dossier's property is researched (workspace.build); most land is not. For any account the large-tract inventory
holds, this builds the same twelve tabs from what the machine holds without research: the roll's and the drawn
acres of the accounts on one outline, the overlays and the Readiness Water component at the outline's centroid, the
Commission's wells near that point, and the archive's documents its links tie to the accounts (where the county's
archive is held). It is shaped like a dossier workspace so the page, the reviews and the exports read it the same
way, and it says plainly what research would add: a register, located instruments, citations followed, a review.

Nothing here makes a survey unit the property's own. Where the linked documents describe a section, that is a
candidate in the crosswalk, for a person to confirm; the property keeps its account id until then.
"""
from __future__ import annotations

import datetime as _dt

from . import acreage as A
from . import flags as F
from . import identity as I
from . import provenance as P
from . import water_demand as W
from .sources import acre_infra as INFRA
from .sources import acre_land as LAND
from .sources import acre_outline as OUTLINE
from .sources import acre_records as REC
from .sources import renovo as RENOVO

DISCLAIMER = ("Research leads from public records, not a title opinion, survey, appraisal or water-rights "
              "determination. No research dossier exists for this property: the documents are those the archive's "
              "links tie to its accounts, which are leads with their evidence, not title findings.")


def uid_for(county: str, account: str) -> str | None:
    fips = REC.county_fips(county)
    return I.property_uid(county_fips=fips, cad_account=account) if fips else None


def crosswalk(county: str, accounts: list[str]) -> tuple[str | None, I.Crosswalk]:
    """The asked account is the property's by its own number (exact); the other accounts drawn on its outline are
    overlap, for a person to confirm."""
    inv = {r["account"]: r for r in REC.county_inventory(county)}
    key = accounts[0]
    uid = uid_for(county, key)
    if not uid:
        raise FileNotFoundError(f"no county code is known for {county}")
    cw = I.Crosswalk()
    src = "data/inventory/statewide_large_tracts.csv.gz"
    for a in accounts:
        r = inv.get(a)
        if not r:
            continue
        ident = I.Identifier("cad_account", a, "the large-tract inventory (appraisal roll)", r["tax_year"])
        if a == key:
            cw.link(uid, ident, "exact_identifier", source=src, evidence=[P.evidence(
                "the property is keyed by this account", "reported", src, as_of=r["tax_year"])])
        else:
            cw.link(uid, ident, "spatial_overlap", source=src, evidence=[P.evidence(
                "drawn on the same outline: the same centroid and drawn acres in the inventory", "measured", src)])
    return uid, cw


def build(county: str, accounts: list[str], *, min_acres: float | None = None, max_acres: float | None = None,
          demand: dict | None = None, renovo: RENOVO.RenovoClient | None = None,
          today: _dt.date | None = None) -> dict:
    """The workspace of the accounts on one outline (outline_group gives them). accounts[0] keys the property."""
    today = today or _dt.date.today()
    county_name = county.strip().title()
    fips = REC.county_fips(county)
    inv = {r["account"]: r for r in REC.county_inventory(county)}
    rows = [inv[a] for a in accounts if a in inv]
    if not rows:
        raise FileNotFoundError("the inventory holds none of these accounts")
    key = accounts[0]
    uid = uid_for(county, key)
    unit = {"county_fips": fips, "abstract": None, "block": None, "section": None}
    centroid = next(((r["lat"], r["lon"]) for r in rows if r["lat"] is not None and r["lon"] is not None), None)

    # ---- identity: the asked account is exact; the others on its outline are overlap, for review
    _, cw = crosswalk(county, [r["account"] for r in rows])

    # ---- acreage
    accts = [{"account": r["account"], "legal_acres": r["legal_acres"], "drawn_acres": r["polygon_acres"],
              "centroid": (r["lat"], r["lon"]) if r["lat"] is not None else None, "in_parcel_inventory": True}
             for r in rows]
    recon = A.reconcile(accts)
    req = A.requirement(recon, min_acres, max_acres) if (min_acres or max_acres) else None
    outl = OUTLINE.for_accounts(county_name, [r["account"] for r in rows])

    # ---- title: the archive's linked documents
    linked: dict = (REC.linked_documents(county, [r["account"] for r in rows]) if _has_archive(county)
                    else {"available": False})
    docs = linked.get("documents") or []
    cites = REC.citations(county, {d["doc_id"] for d in docs}) if docs else {"made": [], "received": []}
    by_doc = {d["doc_id"]: d for d in docs}
    lease_release = []
    for c in cites.get("made", []):
        a, b = by_doc.get(c.get("from_doc")), by_doc.get(c.get("to_doc"))
        if c.get("status") == "resolved" and a and b and "REL" in str(a.get("type") or "").upper() \
                and any(w in str(b.get("type") or "").upper() for w in ("LEASE", "OGL", "O&G", "OG+M", "OG&M")):
            lease_release.append({"release": {k: a[k] for k in ("ref", "filed", "type", "doc_id")},
                                  "lease": {k: b[k] for k in ("ref", "filed", "type", "doc_id")},
                                  "series_of_the_cited_volume": c.get("series"), "basis": "unverified",
                                  "note": "the release cites the lease by volume and page, as read from its scan"})
    made = cites.get("made", [])
    cm = {}
    for c in made:
        cm[c["status"]] = cm.get(c["status"], 0) + 1

    # ---- water and surface at the centroid
    dem, need_afy = None, None
    if demand:
        dem = W.profile(float(demand["value"]), demand["unit"], days=demand.get("days"),
                        peak_factor=float(demand.get("peak_factor") or 1.0),
                        hours_per_day=float(demand.get("hours_per_day") or 24.0),
                        well_yield_gpm=demand.get("well_yield_gpm"))
        need_afy = dem["average"]["afy"]
    if centroid:
        water = LAND.water_read(centroid[0], centroid[1], county_name, recon["mapped_acres"], need_afy)
        overlays = LAND.at_point(*centroid)
        near = REC.wells_near(county, centroid[0], centroid[1])
    else:
        water = {"availability": P.Availability("unavailable", LAND.WATER_SOURCE, "no point is held").to_dict()}
        overlays = {"availability": P.Availability("unavailable", LAND.SOURCE, "no point is held").to_dict()}
        near = {"available": False, "wells": []}
    renovo = renovo or RENOVO.RenovoClient(F.renovo_url())
    ren = renovo.health()

    # ---- risks and checklist
    risks = [{"risk": f, "kind": "acreage", "basis": "measured"} for f in recon["flags"]]
    if req and req["status"] == "unresolved":
        risks.append({"risk": f"the {req['requirement_acres']}-acre requirement is unresolved: {req['reason']}",
                      "kind": "acreage", "basis": "measured"})
    if len(rows) > 1:
        risks.append({"risk": f"{P.plural(len(rows), 'account')} are drawn on one outline; which of them the land is "
                              "conveyed under is for the roll and the deeds to say", "kind": "identity",
                      "basis": "measured"})
    counts = linked.get("counts") or {}
    no_links = [a for a, c in counts.items() if not any(c.get(s) for s in REC.USED_LINKS)]
    for a in no_links:
        risks.append({"risk": f"account {a} has no corroborated or candidate document link in the archive",
                      "kind": "title", "basis": "measured"})
    conflicts = sum(c.get("conflict", 0) for c in counts.values())
    if conflicts:
        risks.append({"risk": f"{P.plural(conflicts, 'document link')} conflict with the account's land",
                      "kind": "title", "basis": "reported"})
    risks.append({"risk": "no research dossier: no register, no located instruments, no review", "kind": "title",
                  "basis": "measured"})
    risks.append({"risk": "mineral ownership and any severance are not determined from these records",
                  "kind": "minerals", "basis": "inferred"})
    checklist = []

    def add(item, why, kind):
        checklist.append({"id": f"dd-{len(checklist) + 1:02d}", "item": item, "why": why, "kind": kind,
                          "status": "open"})
    add("Order a research dossier: index search, register, instruments located and read", "none exists", "title")
    if recon.get("discrepancy_acres") is not None and abs(recon["discrepancy_acres"]) >= 1:
        gap = abs(recon["discrepancy_acres"])
        add("Verify the acreage by survey", f"the drawn and roll acres differ by {gap:,.1f} ac", "acreage")
    if len(rows) > 1:
        add("Confirm which accounts the land is conveyed under", "several accounts share one outline", "identity")
    add("Obtain a title examination by a licensed attorney", "not a title opinion", "title")
    add("Determine mineral ownership and any severance", "these records do not determine it", "minerals")
    if near.get("wells"):
        add("Confirm which wells are on the tract once its outline is drawn", "the wells are read near the point",
            "minerals")
    gcd = (water.get("stamps") or {}).get("parcel.gcd")
    if gcd:
        add(f"Ask {gcd} what a permit for the project's water would require", "the district's rules govern wells "
            "here", "water")
    add("Inspect the surface: pads, roads, pipelines and access", "roads are measured from the tract's point "
        "only; pipelines, transmission and access are not held here", "surface")

    loc = {"county": county_name, "county_fips": fips, "survey_unit": unit, "title": None, "centroid": centroid,
           "centroid_basis": "the parcel inventory's centroid of the accounts' outline; the outline itself is "
                             "read from the portal's cache when held",
           "outline": {"availability": outl["availability"],
                       "outlines": [{k: v for k, v in p.items() if k != "rings"} for p in outl.get("outlines") or []]}}
    title = (f"Appraisal account {key}, {county_name} County" + (f", with {P.plural(len(rows) - 1, 'other account')} "
                                                                 "on one outline" if len(rows) > 1 else ""))
    loc["title"] = title
    title_tab = ({"source": "links", "links_as_of": linked.get("links_as_of"), "note": linked.get("note"),
                  "counts": counts, "documents": docs, "lease_release": lease_release, "citations_made": cm,
                  "not_found_in_archive": linked.get("not_found_in_archive") or [],
                  "not_a_title_opinion": DISCLAIMER}
                 if linked.get("available") else
                 {"availability": P.Availability("unavailable", REC.SOURCE, "the county's records archive is not "
                                                 "held here").to_dict()})
    avail = {"acre.inventory": P.Availability("available", "acre.inventory", as_of=rows[0]["tax_year"]).to_dict(),
             "acre.records": (P.Availability("available", REC.SOURCE, "links only; no dossier",
                                             as_of=linked.get("links_as_of")).to_dict()
                              if linked.get("available") else
                              P.Availability("unavailable", REC.SOURCE, "no archive held").to_dict()),
             "acre.overlays": overlays.get("availability") or {}, "acre.readiness.water": water.get("availability")
             or {}, "renovo": ren.to_dict()}
    return {
        "uid": uid, "title": title, "county": county_name, "dossier": None, "kind": "account", "accounts": accounts,
        "identity": {"survey_unit": unit, "crosswalk": cw.to_dict()},
        "availability": avail,
        "tabs": {
            "overview": {"location": loc, "acreage": {k: recon[k] for k in (
                "mapped_acres", "appraisal_acres", "discrepancy_acres", "discrepancy_pct",
                "drawn_acres_if_each_account_were_counted")}, "requirement": req,
                "water": {"district": (water.get("stamps") or {}).get("parcel.gcd"),
                          "aquifer": (water.get("stamps") or {}).get("parcel.major_aquifer"),
                          "readiness_water_score": water.get("score")},
                "minerals": {"wells_on_tract": None, "wells_near": len(near.get("wells") or []),
                             "laterals_under": None},
                "title": {"documents": len(docs), "links_as_of": linked.get("links_as_of")},
                "risks": [r["risk"] for r in risks], "missing": ["a research dossier", "the outline (unless cached)"],
                "next_actions": [c["item"] for c in checklist[:6]],
                "confidence": "low: no research dossier", "disclaimer": DISCLAIMER},
            "surface": {"acreage": recon, "requirement": req, "overlays": overlays, "outline": outl,
                        "constraints_read_at": "centroid" if centroid else None,
                        "not_read_here": ["floodplain (FEMA, live per tract)", "wetlands (live)",
                                          "slope and relief (3DEP, live)", "road frontage and access (live)"]},
            "water": {"readiness_water": water, "demand": dem,
                      "oilfield_water": {"route": "oilfield-lens", "basis": "reported",
                                         "note": "read on its own route; kept apart from the Readiness Water score"},
                      "never": "Nothing here says water is available, a yield, a production right or a permit."},
            "minerals": {"wells": {"available": near.get("available"), "retrieved": None,
                                   "wells": near.get("wells") or [], "wells_on_tract": None, "laterals_under": None,
                                   "radius_m": near.get("radius_m")},
                         "renovo": {"availability": ren.to_dict()},
                         "lease_lanes": _types(docs), "mineral_ownership": "not determined",
                         "note": "Wells are read within a mile of the point, not on the tract. A well near the tract "
                                 "does not show that any instrument covers it; unleased status is never inferred."},
            "ownership": {"surface_accounts": [{"account": r["account"], "legal_acres": r["legal_acres"],
                                                "market_value": None, "owner": "withheld"} for r in rows],
                          "appraisal_source": f"the large-tract inventory, {rows[0]['tax_year']} roll",
                          "mineral_ownership": "not determined",
                          "note": "Current ownership is not inferred from historical deeds; surface accounts are "
                                  "surface only."},
            "title": title_tab,
            "infrastructure": INFRA.near(centroid[0], centroid[1], overlays) if centroid else {
                "availability": P.Availability("unavailable", INFRA.SOURCE, "no point is held").to_dict()},
            "assembly": {"availability": P.Availability(
                "unavailable", "acre.portal", "adjoining parcels need the parcel outlines (TxGIO), not held here"
            ).to_dict(), "note": "adjacency is never read from centroids"},
            "financial": {"reported": {"roll_market_value_total": None, "basis": "not in the inventory"},
                          "assumptions_needed": ["purchase price", "acquisition, survey and title expenses",
                                                 "development costs"],
                          "note": "No cost or price is supplied by the platform here: the user enters each "
                                  "assumption."},
            "risks": {"risks": risks},
            "activity": {"snapshot": {"inventory roll": rows[0]["tax_year"], "links": linked.get("links_as_of")},
                         "built": today.isoformat()},
            "reports": {"formats": ["report.md", "report.html", "instruments.csv", "places.geojson"]},
        },
        "checklist": checklist,
        "disclaimer": DISCLAIMER,
    }


def _has_archive(county: str) -> bool:
    import os
    return os.path.isdir(os.path.join(REC.RECORDS, REC._county(county), "links"))


def _types(docs: list[dict]) -> dict:
    out: dict = {}
    for d in docs:
        t = str(d.get("type") or "not given")
        out[t] = out.get(t, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))[:12])
