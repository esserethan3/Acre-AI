#!/usr/bin/env python3
"""
incentives — the Developer Incentives Engine: which state, local and federal
programmes a project on this parcel can reach, what each needs, what each is
worth at typical terms, and the site's net effective development cost after
them — so two sites can be compared on what they cost after the county, the
city, the school district and the state have each done what they usually do.

    build(rec, target, budget, residual, rates=None, A=None) -> dict
    facts(block) -> [str]
    compare(blocks) -> [rows]

The programmes live in data/incentives/programs.yaml with the statute each
rests on, who decides, what a project must bring, and how the platform values
it: an abatement as the taxes it forgives on the improvements the residual
priced (the vertical cost, the county's or the city's rate, the share and the
years the policy typically grants, discounted); JETI as the school district's
maintenance-and-operations tax on half the value for ten years (three quarters
in an opportunity zone) where the use is eligible; the data-center sales-tax
exemption as the state rate on the equipment share of the build; the Enterprise
Zone refund by jobs and investment tier; a training grant by jobs; a rural
infrastructure grant as its typical range. A discretionary programme — a
Chapter 380 agreement, an EDC's participation, freeport — is named with who to
ask and carries no dollar figure, because a number the authority has not put
on the table is not a fact. Every value is an estimate at typical terms; the
authority's policy, agreement or determination governs, and every line says so.
"""
from __future__ import annotations
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = os.path.join(HERE, "..", "..", "data", "incentives", "programs.yaml")
_cache: dict = {}
STATUS_LABEL = {"eligible": "Eligible", "likely": "Likely eligible", "uncertain": "Uncertain", "not_eligible": "Not eligible", "expired": "Expired", "discretionary": "Ask"}
STATUS_ORDER = ["eligible", "likely", "discretionary", "uncertain", "not_eligible", "expired"]

# The research state a reader needs, beside the engine's own status. Five states, never collapsed:
#   not_researched   no program of the kind is modelled here, so nothing about it has been checked
#   none_found       the programs checked for this use were checked, and none applies
#   potential        a program may apply; an authority's decision or facts not held decide
#   verified         applies on a published record (a designated tract list, a statute's threshold met on the record)
#   quantified       a value at typical terms is computed — still an estimate, never a grant
RESEARCH_STATES = ("not_researched", "none_found", "potential", "verified", "quantified")
RESEARCH_LABEL = {"not_researched": "Not researched", "none_found": "None found in the sources checked", "potential": "Potential",
                  "verified": "Verified on a published record", "quantified": "Quantified (estimate at typical terms)"}
# District and development finance a residential or mixed-use site turns on, which the engine does not
# model: listed so an empty result reads "not researched", never "none exist".
NOT_MODELLED = [
    ("mud_wcid", "Municipal utility / water control and improvement district (Water Code Ch. 49, 51, 54)", "TCEQ; the city's consent in its ETJ"),
    ("pid", "Public improvement district (Local Gov't Code Ch. 372)", "the city, or the county outside city ETJ vetoes"),
    ("tirz", "Tax increment reinvestment zone (Tax Code Ch. 311)", "the city or county creating the zone"),
    ("road_district", "Road utility / county road district", "the commissioners court or TCEQ"),
    ("etj_release", "ETJ release or consent (Local Gov't Code Ch. 42)", "the city; statute excludes land near active military bases"),
    ("twdb_srf", "TWDB state revolving funds and rural water assistance", "TWDB; a public or district applicant"),
    ("usda_rd", "USDA Rural Development (Section 502, water and waste)", "USDA; a qualifying applicant and the program's own lookup — the housing-location screen from USDA's map is on the incentive-geography row, and it is not the program"),
]


def research_state(row: dict) -> str:
    st = row.get("status")
    if row.get("value") and st in ("eligible", "likely"):
        return "quantified"
    if st == "eligible":
        return "verified"
    if st in ("likely", "uncertain", "discretionary"):
        return "potential"
    return "none_found"


def research_summary(rows: list) -> dict:
    """Counts by research state over the modelled programs, and the unmodelled ones by name."""
    n = {k: 0 for k in RESEARCH_STATES}
    for r in rows:
        n[r["research_state"]] += 1
    n["not_researched"] = len(NOT_MODELLED)
    overall = ("quantified" if n["quantified"] else "verified" if n["verified"] else "potential" if n["potential"] else "none_found")
    return {"counts": n, "overall": overall, "label": RESEARCH_LABEL[overall],
            "not_modelled": [{"key": k, "name": nm, "decides": who, "research_state": "not_researched"} for k, nm, who in NOT_MODELLED]}


def programs(path: str | None = None) -> dict:
    p = path or PROGRAMS
    if p not in _cache:
        import yaml
        with open(p, encoding="utf-8") as fh:
            _cache[p] = yaml.safe_load(fh)
    return _cache[p]


def _num(v):
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _money(v: float) -> str:
    return f"${v / 1e6:,.1f}M" if abs(v) >= 1e6 else f"${v / 1e3:,.0f}k" if abs(v) >= 1e3 else f"${v:,.0f}"


def pv_factor(rate: float, years: int) -> float:
    """The present value of $1 a year for n years at the rate — the stream an abatement forgives."""
    if rate <= 0:
        return float(years)
    return (1 - (1 + rate) ** -years) / rate


def jobs_for(use: str, target: dict, budget: dict | None, A: dict) -> tuple[list[float], str]:
    """The jobs a program brings: the ask's own figure, else a rule of thumb by use."""
    j = _num(target.get("jobs"))
    if j:
        return [j, j], "the ask's own figure"
    rule = (A.get("jobs_by_use") or {}).get(use) or {}
    if "per_mw" in rule:
        mw = _num(target.get("load_mw")) or 0.0
        lo, hi = rule["per_mw"]; fl = float(rule.get("floor") or 0)
        return [max(fl, mw * lo), max(fl, mw * hi)], f"{lo:g}–{hi:g} jobs a MW on {mw:,.0f} MW, at least {fl:,.0f} — a rule of thumb"
    if "per_ksf" in rule:
        sqft = _num(target.get("building_sqft"))
        if not sqft:
            dev = (budget or {}).get("developed_acres") or [0, 0]
            sqft = (float(dev[0]) + float(dev[1])) / 2 * 43560 * 0.30           # 30% coverage of the developed ground
        lo, hi = rule["per_ksf"]; fl = float(rule.get("floor") or 0)
        return [max(fl, sqft / 1000 * lo), max(fl, sqft / 1000 * hi)], f"{lo:g}–{hi:g} jobs per 1,000 sq ft on about {sqft:,.0f} sq ft, at least {fl:,.0f} — a rule of thumb"
    fx = rule.get("fixed") or [0, 0]
    return [float(fx[0]), float(fx[1])], "no jobs assumed for this use"


def _tier(pop, A: dict) -> dict:
    p = _num(pop) or 0.0
    for t in A.get("county_pop_tiers") or []:
        if p >= float(t["min_pop"]):
            return t
    return (A.get("county_pop_tiers") or [{"min_pop": 0, "investment": 2e7, "jobs": 10}])[-1]


def build(rec: dict, target: dict, budget: dict | None, residual: dict | None, rates: dict | None = None, A: dict | None = None) -> dict:
    """The programmes for this parcel and this program, valued where the terms allow."""
    A = A or programs()
    use = str(target.get("use") or "data_center")
    acres = _num(rec.get("parcel.gross_acres")) or 0.0
    in_city = str(rec.get("parcel.in_city") or "NONE"); in_city = None if in_city.upper() == "NONE" else in_city
    etj = str(rec.get("parcel.etj_of") or "NONE"); etj = None if etj.upper() == "NONE" else etj
    county = rec.get("parcel.county")
    isd = rec.get("parcel.school_district")
    pop = _num(rec.get("parcel.county_pop_2024"))
    oz = str(rec.get("parcel.opportunity_zone") or "").strip()
    in_oz = bool(oz) and oz.upper() != "NONE"
    rural = pop is not None and pop < 200_000 and (in_city is None or True)
    if rates is None:
        try:
            import landtax
            rates = landtax.rates_for(county, in_city, isd)
        except Exception:
            rates = None
    rates = rates or {}
    r_county = _num(rates.get("county")); r_city = _num(rates.get("city")); r_isd = _num(rates.get("isd"))
    vert = (residual or {}).get("vertical") or [0, 0]
    v_lo, v_hi = float(vert[0] or 0), float(vert[1] or 0)
    imp_rule = (A.get("improvements_by_use") or {}).get(use) or {}
    imp_basis = "the residual's vertical cost"
    if "per_mw" in imp_rule:                                        # the residual prices a served site per MW, not the campus: the improvements come from the rule
        mw = _num(target.get("load_mw")) or 0.0
        v_lo, v_hi = mw * float(imp_rule["per_mw"][0]), mw * float(imp_rule["per_mw"][1])
        imp_basis = f"${imp_rule['per_mw'][0] / 1e6:,.0f}–{imp_rule['per_mw'][1] / 1e6:,.0f}M a MW of shell, mechanical and electrical on {mw:,.0f} MW — a rule of thumb"
    elif "fixed" in imp_rule:
        v_lo, v_hi = float(imp_rule["fixed"][0]), float(imp_rule["fixed"][1]); imp_basis = "no improvements for this use"
    tot = (budget or {}).get("total") or [0, 0]
    b_lo, b_hi = float(tot[0] or 0), float(tot[1] or 0)
    invest_lo, invest_hi = b_lo + v_lo, b_hi + v_hi                  # the capital investment a programme counts: the site work, the land and the build
    jobs, jobs_basis = jobs_for(use, target, budget, A)
    disc = float(A.get("discount_rate") or 0.08)
    mo = float(A.get("isd_mo_share") or 0.75)
    tier = _tier(pop, A)
    rows = []
    for p in A.get("programs") or []:
        key = p["key"]; uses = p.get("uses") or []; unc = p.get("uncertain_uses") or []
        row = {"key": key, "name": p["name"], "level": p["level"], "kind": p.get("kind"), "authority": p["authority"], "decides": p.get("decides"), "requirements": list(p.get("requirements") or []),
               "ask": p.get("ask"), "status": "not_eligible", "why": "", "value": None, "valued_how": None, "terms": None, "checked": p.get("checked"), "confidence": p.get("status")}
        if p.get("status") == "expired":
            row["status"] = "expired"; row["why"] = "no new applications"; rows.append(row); continue
        if use not in uses and use not in unc:
            row["why"] = f"not for a {use.replace('_', ' ')}"; rows.append(row); continue
        need = p.get("needs")
        if need == "in_city" and not in_city:
            row["why"] = "the tract is outside every city limit" + (f" (in {etj}'s ETJ — the city may annex, not abate)" if etj else ""); rows.append(row); continue
        if need == "rural" and not rural:
            row["why"] = "the county is over 200,000 people or the tract is in an entitlement city"; rows.append(row); continue
        if need == "opportunity_zone" and not in_oz:
            row["why"] = "the tract is outside every designated zone tract" if oz else "the zone designation is not stamped on this parcel"; rows.append(row); continue
        t = p.get("terms") or {}
        if key in ("ch312_county", "ch312_city"):
            rate = r_county if key == "ch312_county" else r_city
            who = f"{county} County" if key == "ch312_county" else in_city
            if not rate:
                row["status"] = "likely"; row["why"] = f"{who}'s rate is not matched in the tax-rate table — the abatement cannot be valued here"
            else:
                sh_lo, sh_hi = t["share"]; yrs = int(t["years"]); f = pv_factor(disc, yrs)
                row["value"] = [round(v_lo * rate / 100 * sh_lo * f), round(v_hi * rate / 100 * sh_hi * f)]
                row["valued_how"] = f"{who}'s {rate:.4f} per $100 on {_money(v_lo)}–{_money(v_hi)} of improvements, {sh_lo:.0%}–{sh_hi:.0%} for {yrs} years, discounted at {disc:.0%}"
                row["status"] = "likely"; row["why"] = f"{who} may abate under Chapter 312; its guidelines and a vote decide the share and the years"
            row["terms"] = f"up to 100% of the improvements' added value for up to 10 years; valued at {t['share'][0]:.0%}–{t['share'][1]:.0%} × {t['years']} years"
        elif key == "jeti":
            inv_min = float(tier["investment"]) * (0.5 if in_oz else 1.0); jobs_min = float(tier["jobs"]) * (0.5 if in_oz else 1.0)
            meets_inv = invest_hi >= inv_min; meets_jobs = jobs[1] >= jobs_min
            sh = t["oz_share"] if in_oz else t["share"]; yrs = int(t["years"]); f = pv_factor(disc, yrs)
            row["terms"] = f"a {sh[0]:.0%} limitation on school M&O taxable value for {yrs} years; this county's tier needs {_money(inv_min)} invested and {jobs_min:,.0f} jobs" + (" (halved in the opportunity zone)" if in_oz else "")
            if use in unc:
                row["status"] = "uncertain"; row["why"] = "a data center is not one of the Act's named categories — the Comptroller's determination governs; not valued"
            elif not r_isd:
                row["status"] = "likely" if meets_inv and meets_jobs else "uncertain"
                row["why"] = "the school district's rate is not matched — the limitation cannot be valued here" + ("" if meets_inv and meets_jobs else "; the investment or the jobs fall short of the tier")
            elif meets_inv and meets_jobs:
                row["value"] = [round(v_lo * r_isd * mo / 100 * sh[0] * f), round(v_hi * r_isd * mo / 100 * sh[1] * f)]
                row["valued_how"] = f"{isd}'s {r_isd:.4f} per $100, {mo:.0%} of it M&O, on {_money(v_lo)}–{_money(v_hi)} of eligible property, {sh[0]:.0%} limited for {yrs} years, discounted at {disc:.0%}"
                row["status"] = "likely"; row["why"] = f"an eligible category with the tier's investment and jobs met on the platform's reading; the Comptroller, the Governor and {isd} decide"
            else:
                row["status"] = "not_eligible"; row["why"] = f"the project's investment ({_money(invest_lo)}–{_money(invest_hi)}) or jobs ({jobs[0]:,.0f}–{jobs[1]:,.0f}) fall short of the tier's {_money(inv_min)} and {jobs_min:,.0f}"
        elif key == "dc_sales_tax":
            eq_lo, eq_hi = (A.get("equipment_share") or {}).get(use) or [0, 0]
            meets = invest_hi >= 200e6 and jobs[1] >= 20
            row["terms"] = "state sales tax (6.25%) on the equipment for 10 years (15 at $250M+, 20 for a $500M large project); local sales tax still due"
            if meets:
                row["value"] = [round(v_lo * eq_lo * t["rate"]), round(v_hi * eq_hi * t["rate"])]
                row["valued_how"] = f"{t['rate']:.2%} on the {eq_lo:.0%}–{eq_hi:.0%} of {_money(v_lo)}–{_money(v_hi)} that is equipment (the first fit-out; replacement equipment over the term is exempt too and not counted)"
                row["status"] = "likely"; row["why"] = "a data center at $200M and 20 jobs qualifies on certification"
            else:
                row["status"] = "not_eligible"; row["why"] = f"the investment ({_money(invest_lo)}–{_money(invest_hi)}) or the jobs ({jobs[0]:,.0f}–{jobs[1]:,.0f}) fall under $200M and 20"
        elif key == "ez_refund":
            if invest_hi < float(t["min_investment"]):
                row["status"] = "not_eligible"; row["why"] = f"under the $5M investment floor"
            else:
                per = t["triple"] if invest_lo >= 250e6 else t["double"] if invest_lo >= 150e6 else t["per_job"][0]
                jl, jh = min(jobs[0], t["max_jobs"]), min(jobs[1], t["max_jobs"])
                row["value"] = [round(jl * per), round(jh * per)]
                row["valued_how"] = f"${per:,.0f} a job on {jl:,.0f}–{jh:,.0f} jobs ({jobs_basis}), the {'triple jumbo' if per == t['triple'] else 'double jumbo' if per == t['double'] else 'standard'} tier at {_money(invest_lo)}+ invested"
                row["status"] = "likely"; row["why"] = "on the city's or county's nomination — a refund of state sales tax paid on the build"
            row["terms"] = "$2,500 a job (up to 500) at $5M–$150M; $5,000 at $150M–$250M; $7,500 at $250M+"
        elif key == "tef":
            need_jobs = float(t["min_jobs_rural"]) if (pop is not None and pop < 50_000) else float(t["min_jobs"])
            row["terms"] = f"a cash grant, historically about ${t['per_job'][0]:,}–${t['per_job'][1]:,} a job; needs {need_jobs:,.0f} jobs here and a competing out-of-state site"
            if jobs[1] >= need_jobs:
                row["value"] = [round(jobs[0] * t["per_job"][0]), round(jobs[1] * t["per_job"][1])]
                row["valued_how"] = f"${t['per_job'][0]:,}–${t['per_job'][1]:,} a job on {jobs[0]:,.0f}–{jobs[1]:,.0f} jobs ({jobs_basis}) — only where a competing state is on the table"
                row["status"] = "discretionary"; row["why"] = "the jobs clear the threshold; the grant is the Governor's, the Lieutenant Governor's and the Speaker's to give"
            else:
                row["status"] = "not_eligible"; row["why"] = f"under the {need_jobs:,.0f}-job threshold ({jobs[0]:,.0f}–{jobs[1]:,.0f} jobs)"
        elif key == "skills_fund":
            cap = float(t.get("max") or 1e12)
            row["value"] = [round(min(cap, jobs[0] * t["per_job"][0])), round(min(cap, jobs[1] * t["per_job"][1]))]
            row["valued_how"] = f"${t['per_job'][0]:,}–${t['per_job'][1]:,} a trainee on {jobs[0]:,.0f}–{jobs[1]:,.0f} jobs ({jobs_basis}), at most {_money(cap)} a project"
            row["status"] = "likely"; row["why"] = "training through a community college; a small, reliable grant"
            row["terms"] = "up to about $2,000 a trainee"
        elif key == "texas_capital_fund":
            row["value"] = [float(t["value"][0]), float(t["value"][1])]
            row["valued_how"] = "the programme's typical award range for public infrastructure serving the project"
            row["status"] = "likely"; row["why"] = "a non-entitlement city or county may apply for the project's water, sewer, road or drainage"
            row["terms"] = "a public-infrastructure grant, historically up to about $1.5M"
        elif key == "opportunity_zone":
            row["status"] = "eligible"; row["why"] = f"the tract is in a designated {oz} zone tract — a benefit to the equity's cost, not a cost of the project; not valued"
            row["terms"] = "capital-gains deferral for a qualified fund; a basis step-up at ten years"
        else:
            row["status"] = "discretionary"; row["why"] = "case by case; no figure until the authority puts one on the table"
        rows.append(row)
    rows.sort(key=lambda r: (STATUS_ORDER.index(r["status"]), -(r["value"][1] if r["value"] else 0)))
    for r in rows:
        r["research_state"] = research_state(r)
    valued = [r for r in rows if r["value"] and r["status"] in ("eligible", "likely")]
    disc_rows = [r for r in rows if r["value"] and r["status"] == "discretionary"]
    pv_lo = sum(r["value"][0] for r in valued); pv_hi = sum(r["value"][1] for r in valued)
    net = [round(invest_lo - pv_hi), round(invest_hi - pv_lo)] if (invest_lo or invest_hi) else None   # the whole investment — site, land and build — less what the programmes give back
    mw = _num(target.get("load_mw"))
    jurisdiction = {"county": county, "county_pop": pop, "tier": {"investment": tier["investment"], "jobs": tier["jobs"], "basis": f"county population {pop:,.0f}" if pop is not None else "county population not stamped on this parcel — the lowest tier assumed; a larger county needs more"},
                    "city": in_city, "etj_of": etj, "school_district": isd,
                    "opportunity_zone": oz if in_oz else None, "rural": rural, "rates": {"county": r_county, "city": r_city, "isd": r_isd, "year": rates.get("year")}}
    return {"use": use, "acres": acres, "jurisdiction": jurisdiction, "jobs": [round(jobs[0]), round(jobs[1])], "jobs_basis": jobs_basis,
            "investment": [round(invest_lo), round(invest_hi)], "improvements": [round(v_lo), round(v_hi)], "improvements_basis": imp_basis, "budget_total": [round(b_lo), round(b_hi)] if (b_lo or b_hi) else None,
            "programs": rows, "research": research_summary(rows), "valued": [r["key"] for r in valued], "discretionary_valued": [r["key"] for r in disc_rows],
            "pv": [round(pv_lo), round(pv_hi)], "discretionary_pv": [round(sum(r["value"][0] for r in disc_rows)), round(sum(r["value"][1] for r in disc_rows))],
            "net_effective": net, "net_per_acre": [round(net[0] / acres), round(net[1] / acres)] if net and acres else None, "net_per_mw": [round(net[0] / mw), round(net[1] / mw)] if net and mw else None,
            "share_of_investment": [round(pv_lo / invest_hi, 3), round(pv_hi / invest_lo, 3)] if invest_lo and invest_hi else None,
            "version": A.get("version"), "discount_rate": disc,
            "notes": ["Each value is an estimate at typical terms on the residual's improvement cost and the parcel's known taxing units' rates; the county's guidelines, the city's, the school district's consent, the Comptroller's determination and the Governor's office decide, and nothing here is granted until an agreement is signed.",
                      "The net effective development cost takes the valued incentives off the whole investment — the site work and the land from the budget, the improvements from the residual or a rule of thumb per MW; the abatements and the limitation forgive taxes over years and are shown at their present value."]}


def facts(block: dict | None) -> list[str]:
    if not block:
        return []
    out = []
    j = block.get("jurisdiction") or {}
    who = f"{j.get('county')} County" + (f", {j['city']}" if j.get("city") else (f", {j['etj_of']}'s ETJ" if j.get("etj_of") else ", unincorporated")) + (f", {j['school_district']}" if j.get("school_district") else "")
    likely = [r for r in block.get("programs") or [] if r["status"] in ("eligible", "likely")]
    pv = block.get("pv") or [0, 0]
    if likely:
        out.append(f"incentives in reach ({who}): " + "; ".join(r["name"] + (f" {_money(r['value'][0])}–{_money(r['value'][1])}" if r.get("value") else "") for r in likely)
                   + (f" — about {_money(pv[0])}–{_money(pv[1])} at typical terms, present value" if pv[1] else ""))
    else:
        out.append(f"no incentive the platform can value in reach ({who}) among the programs it models — the discretionary programmes below are still worth the ask")
    net = block.get("net_effective")
    inv = block.get("investment")
    if net and inv and pv[1]:
        sh = block.get("share_of_investment") or [0, 0]
        bt = block.get("budget_total") or [0, 0]; imp = block.get("improvements") or [0, 0]
        out.append(f"net effective development cost {_money(net[0])}–{_money(net[1])} after the valued incentives, against {_money(inv[0])}–{_money(inv[1])} before (site basis {_money(bt[0])}–{_money(bt[1])} + improvements {_money(imp[0])}–{_money(imp[1])}) — {sh[0]:.0%}–{sh[1]:.0%} of the investment")
    unc = [r for r in block.get("programs") or [] if r["status"] == "uncertain"]
    if unc:
        out.append("uncertain: " + "; ".join(f"{r['name']} — {r['why']}" for r in unc))
    disc = [r for r in block.get("programs") or [] if r["status"] == "discretionary"]
    if disc:
        out.append("to ask for: " + "; ".join(r["name"] for r in disc))
    short = [r for r in block.get("programs") or [] if r["status"] == "not_eligible" and r.get("kind") in ("value_limitation", "sales_tax_exemption", "refund", "grant") and "fall" in (r.get("why") or "")]
    if short:
        out.append("short of a threshold: " + "; ".join(f"{r['name']} ({r['why']})" for r in short))
    rs = block.get("research") or {}
    if rs.get("not_modelled"):
        out.append("not researched here (not modelled): " + "; ".join(x["name"] for x in rs["not_modelled"]) + " — each is decided by its own authority and belongs in diligence before any figure is used")
    return out


def compare(blocks: list[dict]) -> list[dict]:
    """One row per site for the comparison: the jurisdiction, the count in reach, the present value, the budget, the net and the per-MW figure."""
    out = []
    for b in blocks:
        j = b.get("jurisdiction") or {}
        rows = b.get("programs") or []
        out.append({"county": j.get("county"), "city": j.get("city"), "etj_of": j.get("etj_of"), "school_district": j.get("school_district"), "opportunity_zone": j.get("opportunity_zone"),
                    "in_reach": [r["name"] for r in rows if r["status"] in ("eligible", "likely")], "ask": [r["name"] for r in rows if r["status"] == "discretionary"],
                    "pv": b.get("pv"), "budget_total": b.get("budget_total"), "investment": b.get("investment"), "net_effective": b.get("net_effective"), "net_per_acre": b.get("net_per_acre"), "net_per_mw": b.get("net_per_mw"),
                    "share_of_investment": b.get("share_of_investment"), "jobs": b.get("jobs")})
    return out


def lines(block: dict | None) -> list[str]:
    """The memo's lines: one per programme in reach or to ask for, with its basis."""
    if not block:
        return []
    out = []
    for r in block.get("programs") or []:
        if r["status"] in ("not_eligible", "expired"):
            continue
        out.append(f"{r['name']} — {STATUS_LABEL[r['status']]}: {r['why']}" + (f"; valued {_money(r['value'][0])}–{_money(r['value'][1])} ({r['valued_how']})" if r.get("value") and r.get("valued_how") else "") + f". Ask: {r.get('ask')}")
    return out
