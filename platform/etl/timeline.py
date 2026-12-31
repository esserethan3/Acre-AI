"""
timeline — the Entitlement and Permitting Timeline Engine.

From a site's facts and the program asked of it, the sequence of steps a
development goes through, each with the authority that decides it, what it
waits on, and three durations — best, expected, difficult — with the basis
in words: the statute, the process, the planning range. The steps form a
dependency graph; the engine schedules them by earliest start and reads
the critical path, so the answer is "energised in 30 months in the
expected case (best 19, difficult 50); the long pole is the substation".

The durations are planning ranges, not a promise: a council can table a
case, a study can find a fault, a hearing can be protested. Where the
Verification card holds a verified answer with an in-service date, the
power step reads it. Every answer says which steps rest on a default
because the county's rules are not yet encoded.

A load of 75 MW and more on ERCOT's grid waits for a batch study, so that step
is counted from the day of the question (largeload.py, 2026-12-30); on another
grid it is the utility's own study, on a planning range.

Two approvals come before ground is broken in and about the Hill Country, for
any use: LCRA's watershed permit where the land drains to the Highland Lakes
(lcra.py), and TCEQ's of the plan over the Edwards Aquifer (edwardsplan.py).
Both are counted by the days their own rules give.
"""
from __future__ import annotations
import math
import ccnprovider
import edwardsplan
import elecprovider
import largeload
import lcra

USES = {"data_center": "data center", "industrial": "industrial", "residential": "residential", "land_hold": "land hold"}
LARGE_LOAD_MW = 75.0          # the State's rule and ERCOT's batch studies apply at 75 MW and above


def _num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _named(v) -> bool:
    return bool(v) and str(v).strip().upper() not in ("NONE", "NULL", "")


def _holder(v, kind: str = "") -> str:
    return f"each holds a {kind}CCN here" if len(ccnprovider.parts(v)) > 1 else f"the {kind}CCN holder"


def permitting(gcd, rec: dict) -> list[str]:
    """The districts that would permit a well on the parcel: each of a two-district stamp, "Edwards Aquifer Authority /
    Medina County GCD", with the Authority passed over where the record maps aquifers and no Edwards (Balcones Fault
    Zone) among them, since its rules reach the Edwards alone, as the water read reads it (2026-12-20)."""
    ds = [x.strip() for x in str(gcd or "").split(" / ") if x.strip()]
    aqs = [" ".join(x.lower().split()) for f in ("parcel.major_aquifer", "parcel.minor_aquifer")
           for x in str(rec.get(f) or "").split(" / ") if x.strip() and x.strip().upper() != "NONE"]
    # the Edwards, not the Edwards-Trinity: its words go first, as in the water read's word table
    edw = any("edwards" in a.replace("edwards-trinity", " ").replace("edwards trinity", " ") for a in aqs)
    if len(ds) > 1 and aqs and not edw:
        ds = [x for x in ds if " ".join(x.lower().split()) != "edwards aquifer authority"] or ds
    return ds


def _step(key, label, authority, best, expected, difficult, basis, deps=(), phase="entitlement", default=False):
    return {"key": key, "label": label, "authority": authority, "months": [float(best), float(expected), float(difficult)], "basis": basis,
            "depends_on": list(deps), "phase": phase, "default_basis": bool(default)}


def steps_for(rec: dict, target: dict, county_rules: dict | None = None) -> list[dict]:
    """The steps this site and program need, from the record's facts."""
    use = target.get("use") or "data_center"
    load = _num(target.get("load_mw")) or 0.0
    water = _num(target.get("water_afy")) or 0.0
    o = rec
    S: list[dict] = []
    # --- diligence, in parallel from day one
    S.append(_step("title", "Title commitment and survey", "a title company and a surveyor", 1, 2, 3, "a commitment in weeks; a boundary and easement survey of a large tract in one to three months", phase="diligence"))
    S.append(_step("phase1", "Phase I environmental site assessment", "an environmental consultant (ASTM E1527-21)", 1, 1.5, 3, "a Phase I runs four to six weeks; a Phase II adds two to three months where the first finds a recognised condition", phase="diligence"))
    S.append(_step("geotech", "Geotechnical investigation", "a geotechnical engineer", 1, 2, 3, "borings and a report in one to three months; expansive clays (the Blackland Prairie) mean more borings", phase="diligence"))
    if use == "land_hold":
        S.append(_step("close", "Contract, diligence period and closing", "the parties", 2, 3, 6, "a 60–90 day diligence period and a 30-day close", deps=("title", "phase1"), phase="closing"))
        return S
    # --- jurisdiction
    city, etj, zoning = o.get("parcel.in_city"), o.get("parcel.etj_of"), o.get("parcel.zoning_code")
    cr = county_rules or {}
    plat_basis = "the county's subdivision regulations (LGC 232) — commissioners court approves a plat in one to three meetings"
    plat_default = True
    if cr.get("platting"):
        pl = cr["platting"] if isinstance(cr["platting"], dict) else {}
        doc = pl.get("document_title") or pl.get("authority") or "the county's subdivision regulations"
        plat_basis = f"{doc} ({pl.get('authority_statute') or 'LGC 232'}) — commissioners court approves a plat in one to three meetings"
        plat_default = False
    if _named(city):
        if zoning:
            S.append(_step("zoning", f"Rezoning or specific use permit in {str(city).title()}", f"City of {str(city).title()} — planning and zoning commission, then council (LGC 211)", 3, 5, 9,
                           f"zoned {zoning}: a rezoning, a planned development or a specific use permit takes two public hearings with notice; a compatible district needs only a site plan"))
        else:
            S.append(_step("zoning", f"Zoning confirmation and site plan in {str(city).title()}", f"City of {str(city).title()} (LGC 211)", 2, 4, 8, "the district is not stamped: confirm it; a rezoning adds two hearings", default=True))
        S.append(_step("plat", f"Subdivision plat in {str(city).title()}", f"City of {str(city).title()} (LGC 212; the 30-day shot clock of 212.009)", 2, 3, 6, "a preliminary and a final plat, each on the 30-day clock, with the engineering behind them", deps=("zoning",)))
    elif _named(etj):
        S.append(_step("plat", f"Plat in the {str(etj).title()} ETJ", f"City of {str(etj).title()} and the county under their ETJ agreement (LGC 212.007, 232)", 3, 5, 9,
                       "in an ETJ the plat goes to whichever the interlocal agreement names, with the other's rules read too; a development agreement (LGC 212.172) where annexation is on the table"))
        S.append(_step("dev_agreement", f"Development agreement with {str(etj).title()}", f"City of {str(etj).title()} council", 3, 6, 12, "optional but usual for a large program in an ETJ: annexation terms, services, a tax abatement", deps=()))
    else:
        S.append(_step("plat", "County subdivision plat", f"{cr.get('name') or o.get('parcel.county') or 'the county'} County commissioners court", 2, 4, 8, plat_basis, default=plat_default))
    # --- what the county itself asks of a data center comes before its plat, and before the city's in an ETJ
    own = largeload.county_step(o) if use == "data_center" else None
    if own:
        best, expected, difficult = own["months"]
        S.append(_step("county", own["label"], own["authority"], best, expected, difficult, own["basis"]))
        for s in S:
            if s["key"] == "plat":
                s["depends_on"].append("county")
    # --- the approvals that stand before any work on the ground: LCRA's about the Highland Lakes, TCEQ's over the
    # Edwards Aquifer. In Comal County the plat waits for part of the second, but not a city's own
    lakes = lcra.step(o)
    if lakes:
        best, expected, difficult = lakes["months"]
        S.append(_step("lcra", lakes["label"], lakes["authority"], best, expected, difficult, lakes["basis"]))
    plan = edwardsplan.step(o, homes=use == "residential")
    if plan:
        best, expected, difficult = plan["months"]
        S.append(_step("edwards", plan["label"], plan["authority"], best, expected, difficult, plan["basis"]))
        for s in S:
            if s["key"] == "plat" and plan["plat_waits"] and not _named(city):
                s["months"] = [round(a + b, 1) for a, b in zip(s["months"], plan["plat_waits"])]
                s["basis"] += f"; {plan['plat_basis']}"
    # --- water
    gcd = o.get("parcel.gcd"); wccn = o.get("parcel.water_ccn"); sccn = o.get("parcel.sewer_ccn")
    if water > 0:
        if _named(wccn):
            one = ccnprovider.said(wccn, "or")
            S.append(_step("water_serve", f"Water will-serve and service agreement from {one}",
                           f"{one} ({_holder(wccn)}; PUC ch. 24 on a refusal)", 1, 3, 6,
                           "a will-serve letter in weeks; a capacity reservation and an extension agreement in months; "
                           "a decertification petition at the PUC if "
                           + {1: "the holder cannot", 2: "neither holder can"}.get(len(ccnprovider.parts(wccn)),
                                                                                   "no holder can") + " serve"))
        elif _named(gcd):
            # a two-district stamp named the pair as one board (2026-12-20): the step names the district that would
            # permit the well, or both, by the aquifer it draws from
            ds = permitting(gcd, o) or [str(gcd)]
            who = ds[0] if len(ds) == 1 else ", ".join(ds[:-1]) + " or " + ds[-1]
            board = f"{ds[0]} board" if len(ds) == 1 else ", ".join(f"{d}'s" for d in ds[:-1]) + f" or {ds[-1]}'s board"
            S.append(_step("gcd_permit", f"Operating permit from {who}" + ("" if len(ds) == 1 else
                                                                         ", by the aquifer the well draws from"),
                           f"{board} — application, notice, hearing", 3, 6, 12,
                           "a groundwater district's operating permit: an application, a spacing and production "
                           "review, a public hearing, the board's vote; a contested case doubles it"))
            S.append(_step("test_well", "Test well and aquifer test", "a hydrogeologist and a licensed driller", 2, 3, 5, "a test well, a pump test and the yield report", deps=()))
        else:
            S.append(_step("test_well", "Test well and aquifer test (rule of capture, no district)", "a hydrogeologist and a licensed driller", 2, 4, 8, "no groundwater district: no permit, so the yield is the risk — a test well settles it", default=False))
        if use == "data_center" and water >= 1000:
            S.append(_step("water_rights", "Surface or reuse water contract (a large program)", "a river authority or a city (TCEQ ch. 297 for a new right)", 6, 12, 24, "a contract for raw or reclaimed water runs months; a new surface-water right at TCEQ runs years", deps=()))
    # --- wastewater
    if _named(sccn):
        one = ccnprovider.said(sccn, "or")
        S.append(_step("sewer_serve", f"Sewer will-serve from {one}", f"{one} ({_holder(sccn, 'sewer ')})", 1, 3, 6,
                       "a will-serve and a connection agreement; a plant expansion pushes the date"))
    elif use in ("data_center", "industrial"):
        S.append(_step("tpdes", "TPDES permit for an on-site wastewater plant", "TCEQ Water Quality Division (30 TAC ch. 305; notice, comment, a possible contested case)", 9, 15, 30, "a new domestic TPDES permit: administrative and technical review, two notices, the executive director's decision; a contested-case hearing adds a year"))
    else:
        agent = lcra.septic(o) or o.get("parcel.county") or "the county"
        S.append(_step("ossf", "On-site sewage facility permits", f"{agent} (TCEQ ch. 285 authorised agent)", 1, 2, 4,
                       "per lot, with the soil evaluation; a large system (5,000 gal/day and over) is a TCEQ permit"))
    # --- power
    conf = rec.get("confirmed.power") if isinstance(rec.get("confirmed.power"), dict) else None
    hv_m = _num(o.get("parcel.grid_hv_m")); kv = _num(o.get("parcel.grid_hv_kv"))
    util = elecprovider.named(o) or "the transmission service provider"
    if load >= LARGE_LOAD_MW:
        ll = largeload.step(o, load, util)
        best, expected, difficult = ll["months"]
        S.append(_step("large_load", ll["label"], ll["authority"], best, expected, difficult,
                       ll["basis"] + (f"; the utility's answer on file names {conf.get('in_service')}"
                                      if conf and conf.get("in_service") else "")))
        S.append(_step("substation", "New substation or bay, and the line tap", f"{util} — design, procurement, construction", 18, 30, 48, "a 345/138 kV substation takes two to four years from the agreement — transformers are the long lead" + (f"; the nearest {kv:,.0f} kV line is {hv_m / 1609.344:.1f} miles away" if hv_m is not None and kv else ""),
                       deps=("large_load",)))
        if hv_m is not None and hv_m > 3 * 1609.344:
            S.append(_step("line", f"Transmission line extension ({hv_m / 1609.344:.1f} miles)", f"{util} — CCN at the PUC (PURA 37.056) for a new line, routing, easements", 18, 30, 48, "a new transmission line needs a certificate from the PUC with routing and notice, then easements and construction — 180 days statutory for the CCN alone", deps=("large_load",)))
    elif load > 0:
        S.append(_step("service", f"Electric service request ({load:,.0f} MW) and the distribution or transmission study", f"{util}", 4, 9, 18, "a service request under the tariff; a feeder or a new circuit in months, a distribution substation upgrade in a year or two"))
    # --- flood, wetlands, habitat, air, access
    sfha = _num(o.get("parcel.sfha_fraction")) or 0.0; fw = _num(o.get("parcel.floodway_fraction")) or 0.0
    if sfha > 0:
        S.append(_step("floodplain", "Floodplain development permit", f"{o.get('parcel.county') or 'the county'} floodplain administrator (44 CFR 60.3; the NFIP ordinance)", 1, 2, 4, f"{sfha:.0%} of the tract is in the 1% floodplain: fill needs the permit and a no-rise for any floodway work"))
        if fw > 0:
            S.append(_step("clomr", "CLOMR and LOMR for any floodway or floodplain change", "FEMA (44 CFR 65.12), through the community", 6, 12, 18, f"{fw:.0%} in a regulatory floodway: a conditional letter before the work and a final letter after — a hydraulic model each time", deps=("floodplain",)))
    wm = _num(o.get("parcel.wetland_m"))
    if wm is not None and wm <= 100:
        S.append(_step("s404", "Section 404: delineation, jurisdictional determination and permit", "U.S. Army Corps of Engineers (Fort Worth or Galveston district)", 3, 6, 12, "a delineation and an approved JD take months; a nationwide permit follows in weeks, an individual permit with mitigation in a year or more"))
    if _named(o.get("parcel.critical_habitat")):
        S.append(_step("s7", "Endangered Species Act consultation", "U.S. Fish and Wildlife Service (Section 7 with a federal nexus; a habitat conservation plan without)", 4, 6, 12, f"critical habitat for {o.get('parcel.critical_habitat')}: formal consultation runs 135 days once initiated; an HCP takes a year or more"))
    if _named(o.get("parcel.nonattainment")) and use in ("data_center", "industrial"):
        S.append(_step("air", "Air permit for the generators or the plant", "TCEQ Air Permits Division (30 TAC ch. 116; nonattainment NSR)", 6, 12, 18, f"in the {o.get('parcel.nonattainment')} nonattainment area a major source needs offsets and LAER; a data center's standby generators fit a standard permit in months"))
    elif use == "data_center":
        S.append(_step("air", "Air authorisation for standby generators", "TCEQ (permit by rule or the standard permit for engines)", 2, 4, 8, "a campus's generator fleet is a standard permit with notice; a PBR where it fits"))
    hw = _num(o.get("parcel.highway_m"))
    if hw is not None and hw <= 400:
        S.append(_step("access", "TxDOT access permit and turn lanes", "TxDOT district office (the Access Management Manual)", 2, 3, 6, "a driveway permit on the state highway with a traffic impact analysis where the trips warrant one"))
    # --- utilities of the build and the build itself
    ent = [s["key"] for s in S if s["phase"] == "entitlement"]
    S.append(_step("close", "Contract, diligence period and closing", "the parties", 2, 3, 6, "a 60–120 day diligence period with the entitlement contingencies, then closing", deps=("title", "phase1"), phase="closing"))
    S.append(_step("civil", "Civil design and the construction permits",
                   "the engineer; the city or county building official", 3, 5, 8,
                   "grading, drainage and utility plans; the building permit",
                   deps=tuple(k for k in ent if k in ("plat", "zoning", "county", "lcra", "edwards", "floodplain",
                                                      "s404", "s7", "access")) + ("close",), phase="construction"))
    S.append(_step("sitework", "Site work: grading, drainage, roads, utilities", "the contractor", 6, 9, 14, "a large site's grading and infrastructure", deps=("civil",), phase="construction"))
    vert = {"data_center": (12, 18, 24, "a hall's shell and fit-out; the mechanical and electrical gear is the long lead"), "industrial": (8, 12, 16, "a tilt-wall shell and tenant improvements"),
            "residential": (9, 14, 20, "streets, utilities and the first phase of lots")}.get(use, (8, 12, 18, "the program's build"))
    S.append(_step("vertical", f"Vertical construction ({USES.get(use, use)})", "the contractor", vert[0], vert[1], vert[2], vert[3], deps=("sitework",), phase="construction"))
    power_dep = tuple(k for k in ("substation", "line", "service") if any(s["key"] == k for s in S))
    S.append(_step("energise", "Energised and in service", f"{util}; the building official's certificate of occupancy", 1, 2, 4, "the interconnection's commissioning and the final inspections", deps=("vertical",) + power_dep, phase="construction"))
    return S


def schedule(steps: list[dict], case: int = 1) -> dict:
    """Earliest-start scheduling on the dependency graph for one case
    (0 best, 1 expected, 2 difficult): start and finish months per step, the
    total, the critical path."""
    by = {s["key"]: s for s in steps}
    start: dict[str, float] = {}; finish: dict[str, float] = {}; via: dict[str, str | None] = {}

    def fin(k: str) -> float:
        if k in finish:
            return finish[k]
        s = by[k]
        deps = [d for d in s["depends_on"] if d in by]
        st = 0.0; v = None
        for d in deps:
            f = fin(d)
            if f > st:
                st, v = f, d
        start[k] = st; via[k] = v; finish[k] = st + s["months"][case]
        return finish[k]
    for key in by:
        fin(key)
    end = max(by, key=lambda kk: finish[kk])
    path = []
    cur: str | None = end
    while cur:
        path.append(cur); cur = via[cur]
    path.reverse()
    return {"total_months": round(finish[end], 1), "ends_with": end, "critical_path": path,
            "steps": {k: {"start": round(start[k], 1), "finish": round(finish[k], 1)} for k in by}}


def _within(step: dict) -> str:
    """A step's label inside a sentence: its first letter small, and names and units in the case they are written in
    (the whole label was put in small letters until 2026-12-30: "ercot large-load interconnection (150 mw)")."""
    label = step["label"]; first = label.split(" ", 1)[0]
    return label if step["key"] in ("county", "s7") or first[1:] != first[1:].lower() else label[0].lower() + label[1:]


def build(rec: dict, target: dict, county_rules: dict | None = None) -> dict:
    steps = steps_for(rec, target, county_rules)
    cases = [schedule(steps, i) for i in range(3)]
    exp = cases[1]
    for s in steps:
        s["start"] = exp["steps"][s["key"]]["start"]; s["finish"] = exp["steps"][s["key"]]["finish"]
        s["critical"] = s["key"] in exp["critical_path"]
    order = sorted(steps, key=lambda s: (s["start"], s["finish"]))
    long_pole = [by for by in exp["critical_path"] if by not in ("close", "civil", "sitework", "vertical", "energise")]
    names = {s["key"]: _within(s) for s in steps}
    totals = {"best": cases[0]["total_months"], "expected": cases[1]["total_months"], "difficult": cases[2]["total_months"]}
    verdict = (f"{names.get(exp['ends_with'], exp['ends_with'])} in about {totals['expected']:,.0f} months in the "
               f"expected case (best {totals['best']:,.0f}, difficult {totals['difficult']:,.0f})"
               + (f"; the long pole is {' → '.join(names[k] for k in long_pole)}" if long_pole else ""))
    defaults = [s["label"] for s in steps if s.get("default_basis")]
    return {"use": target.get("use"), "load_mw": target.get("load_mw"), "water_afy": target.get("water_afy"), "steps": order, "totals": totals,
            "critical_path": exp["critical_path"], "ends_with": exp["ends_with"], "verdict": verdict, "defaults": defaults,
            "notes": ["Planning ranges, not a promise: a council can table a case, a study can find a fault, a hearing can be protested; each step names the authority whose calendar it is.",
                      "The steps run in parallel except where one waits on another; the total is the critical path in each case, and the expected case is drawn."]
            + ([f"on a default basis because the county's rules are not yet encoded: {', '.join(defaults)}"] if defaults else [])}


def text(t: dict) -> list[str]:
    if not t:
        return []
    return [t["verdict"]] + [f"{s['label']} — {s['authority']}: {s['months'][0]:g}/{s['months'][1]:g}/{s['months'][2]:g} months" for s in t["steps"] if s.get("critical")]
