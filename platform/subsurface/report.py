"""The property's subsurface report and its exports, each built from the scene alone.

Every figure in a report is the scene's own, with its basis; the open questions are the ones the scene's records
raise (two records of one well disagreeing, a well under the land the county research does not list, an account the
parcel inventory does not hold). Nothing is a title opinion, an engineering design or a reserves estimate.

Exports: the wells table (CSV), the wells' paths in three dimensions (GeoJSON, KML; heights in metres above mean sea
level, as KML's absolute altitude reads them, the GeoJSON's said so in its properties since RFC 7946 reads a height
over the ellipsoid), and each path's model points (CSV), which are construction points and never survey stations.
"""

from __future__ import annotations

import csv
import html as _html
import io
import json
import math

from . import geodesy, units

M_PER_FT = units.M_PER_FT


def _fmt(v, unit: str = "", nd: int = 0) -> str:
    if v is None:
        return "not on file"
    if isinstance(v, (int, float)):
        return f"{v:,.{nd}f}{(' ' + unit) if unit else ''}"
    return str(v)


def questions(sc: dict) -> list[str]:
    out = []
    p = sc.get("property") or {}
    for a in p.get("accounts") or []:
        if a.get("in_parcel_inventory") is False:
            out.append(
                f"Appraisal account {a['account']} is in the dossier's scope but not in the statewide parcel "
                f"inventory held here: confirm it with the appraisal district."
            )
    ac = p.get("acreage") or {}
    if ac.get("drawn_minus_roll"):
        out.append(
            f"The parcel layer draws {ac['drawn_acres_distinct'][0]:,.1f} acres and the roll's accounts total "
            f"{ac['roll_acres_total']:,.1f}: a {abs(ac['drawn_minus_roll']):,.1f}-acre difference a survey "
            f"resolves, not this report."
        )
    for b in sc.get("boundaries") or []:
        if b.get("kind") == "survey":
            out.append(
                f"The General Land Office's survey drawing holds {b['acres']:,.1f} acres: a third figure beside "
                f"the parcel layer's and the roll's."
            )
    missing = [
        w
        for w in sc["wells"]
        if not w["relation"].get("in_dossier")
        and (w["relation"].get("path_under_property_plan_ft") or 0) > 0
        and w["class"] in ("A", "B")
    ]
    if missing and p.get("dossier"):
        both = [w for w in missing if (w["relation"].get("rrc_line") or {}).get("under_property_plan_ft", 0) > 0]
        out.append(
            f"{len(missing)} drilled well{'s' if len(missing) != 1 else ''} pass under the property on the "
            f"wells store's positions ({len(both)} also on the Commission's drawn lines) that the dossier's "
            f"Commission list ({(p['dossier'].get('rrc') or {}).get('retrieved') or 'undated'}) does not name: "
            + ", ".join(w["api"] for w in missing[:10])
            + ("…" if len(missing) > 10 else "")
            + "."
        )
    odd = [
        w
        for w in sc["wells"]
        if w["relation"].get("dossier_on_tract")
        and not w["relation"].get("surface_on_property")
        and not (w["relation"].get("path_under_property_plan_ft") or 0) > 0
    ]
    if odd:
        out.append(
            "The dossier lists as on the tract " + ", ".join(w["api"] for w in odd) + ", whose surface "
            "location, bottom-hole spot and drawn line all lie off it here: ask the Commission which record "
            "the map's symbol reads."
        )
    if not sc["counts"].get("class_a"):
        out.append(
            "No directional survey is held for any well: the survey filed with each completion packet "
            "(W-2 attachments, at the Commission's completion records) would make a path class A."
        )
    near = [w for w in sc["wells"] if (w.get("landing") or {}).get("near_boundary")]
    if near:
        out.append(
            f"{len(near)} landing{'s' if len(near) != 1 else ''} lie within the formation surfaces' own error "
            f"of a boundary: a log of the well, or the operator's completion report, settles the bench."
        )
    out.append(
        "Who holds the minerals and the leases under the land is a records question: the instruments in the "
        "county research and a title examiner's opinion answer it; a well under the land does not."
    )
    return out


def _monthly_cols(mo: dict) -> dict:
    """A well's figures from the months held, on its basis; a lease's to-date figure is said to be the lease's."""
    if not mo.get("held"):
        return {"months_basis": None, "lease": None, "operator_no": None, "liquids_to_date_bbl": None,
                "first_12_liquids_bbl": None, "first_12_per_1000_ft_bbl": None, "gor_scf_per_bbl": None,
                "first_year_decline_fitted": None, "modelled_recovery_bbl": None, "allocated_first_12_bbl": None}
    m = mo.get("metrics") or {}
    f12 = (m.get("first_months") or {}).get("12") or {}
    dec = mo.get("decline") or {}
    al = (mo.get("allocated") or {}).get("range") or {}
    rng = al.get("first_12_liquids_bbl")
    return {
        "months_basis": mo.get("basis"),
        "lease": ";".join(L["lease"] for L in mo.get("leases") or []),
        "operator_no": ";".join(mo.get("operators_now") or []),
        "liquids_to_date_bbl": (m.get("cumulative") or {}).get("liquids_bbl"),
        "first_12_liquids_bbl": f12.get("liquids_bbl"),
        "first_12_per_1000_ft_bbl": (m.get("per_1000_ft") or {}).get("first_12_liquids_bbl"),
        "gor_scf_per_bbl": m.get("gor_scf_per_bbl"),
        "first_year_decline_fitted": dec.get("first_year_decline"),
        "modelled_recovery_bbl": dec.get("modelled_recovery_bbl"),
        "allocated_first_12_bbl": f"{rng[0]}-{rng[1]}" if rng else None,
    }


def _production_facts(sc: dict) -> dict:
    from . import production as PR

    wells = sc["wells"]
    sp = sc.get("production") or {}
    fitted = []
    for w in wells:
        mo = ((w.get("production") or {}).get("monthly") or {})
        d = mo.get("decline")
        if d:
            fitted.append({"api": w["api"], "first_month": (mo.get("metrics") or {}).get("first_month"),
                           "first_year_decline": d["first_year_decline"], "b": d["b"], "r2_log": d["r2_log"],
                           "months_fitted": d["months_fitted"], "modelled_recovery_bbl": d["modelled_recovery_bbl"],
                           "quality": d.get("quality")})
    return {
        "summary": {k: sp.get(k) for k in ("wells_with_months", "wells_fitted", "wells_allocated", "extracts")},
        "assumptions": sp.get("assumptions"),
        "operators": PR.operators(wells)["operators"],
        "groups_by_landing": PR.compare(wells, "landing")["groups"],
        "fitted": sorted(fitted, key=lambda r: r["api"]),
        "said_as": "A well's own figures come from a lease of its own; a shared lease's are the lease's, shown once; "
        "allocations and fitted curves are modelled, and modelled recovery is not reserves.",
    }


def facts(sc: dict) -> dict:
    p = sc.get("property") or {}
    wells = sc["wells"]
    under = [w for w in wells if (w["relation"].get("path_under_property_plan_ft") or 0) > 0]
    rows = []
    for w in wells:
        prod = w.get("production") or {}
        rows.append(
            {
                "api": w["api"],
                "class": w["class"],
                "horizontal": w["horizontal"],
                "status": w["status"],
                "completed": w["dates"].get("completed"),
                "permit_issued": w["dates"].get("permit_issued"),
                "first_production": w["dates"].get("first_production"),
                "total_depth_ft": w["depths"].get("total_depth_ft"),
                "lateral_ft": w["depths"].get("lateral_ft"),
                "landing_unit": (w.get("landing") or {}).get("unit"),
                "landing_near_boundary": bool((w.get("landing") or {}).get("near_boundary")),
                "under_property_ft": w["relation"].get("path_under_property_plan_ft"),
                "surface_on_property": w["relation"].get("surface_on_property"),
                "cum_oil_bbl": (prod.get("cumulative") or {}).get("oil_bbl"),
                "cum_gas_mcf": (prod.get("cumulative") or {}).get("gas_mcf"),
                "production_basis": prod.get("basis"),
                **_monthly_cols(prod.get("monthly") or {}),
                "frac_water_gal": ((w.get("completion") or {}).get("frac") or {}).get("base_water_gal"),
            }
        )
    surf = (sc.get("formations") or {}).get("surfaces") or {}
    return {
        "title": ((p.get("dossier") or {}).get("title")) or "Subsurface scene",
        "pid": p.get("pid"),
        "built": sc["built"],
        "store": sc["store"],
        "acreage": p.get("acreage"),
        "accounts": p.get("accounts"),
        "boundaries": [
            {"kind": b["kind"], "acres": b["acres"], "source": b.get("source"), "read": b.get("read")}
            for b in sc.get("boundaries") or []
        ],
        "counts": sc["counts"],
        "under_property": len(under),
        "wells": rows,
        "formations": {
            u: {
                "picks": s["picks"],
                "mae_ft": (s.get("cross_validation") or {}).get("mae_ft"),
                "set_aside": len(s.get("set_aside") or []),
            }
            for u, s in surf.items()
        },
        "water_wells": (sc.get("water") or {}).get("count"),
        "production": _production_facts(sc),
        "questions": questions(sc),
        "limitations": sc.get("limitations"),
    }


def water_lines(sc: dict) -> list[str]:
    """The water round the property in plain sentences, each from the module that holds it and said as what it is:
    the groundwater district on TCEQ's layer, TWDB's water wells and their readings, the aquifer tops interpolated from
    BRACS picks, and the protection figures as filed. A part not held says so; none is a finding."""
    from . import aquifers as AQ, districts as GCD, groundwater as GW, protection as PROT

    out: list[str] = []
    try:
        d = GCD.for_scene(sc, GCD.RADIUS_MI)
        if d.get("held"):
            other = next((x for x in d["districts"] if not x["holds_centre"]), None)
            vint = str(d.get("vintage") or "").replace("TCEQ's layer as read", "as read")
            out.append((f"On TCEQ's district layer ({vint}) the property lies in "
                        f"{' and '.join(d['lies_in'])}" if d["lies_in"] else
                        "On TCEQ's district layer the property lies outside every groundwater district")
                       + (f"; the nearest other district, {other['name']}, begins "
                          f"{other['edge_ft'] / 5280:.1f} mi {other['edge_bearing']} of the centre" if other else "")
                       + ". A drawing, not a survey.")
    except Exception:  # noqa: BLE001
        out.append("The groundwater district layer could not be read here.")
    try:
        g = GW.for_scene(sc, GW.RADIUS_MI)
        if g.get("held"):
            s = g["summary"]
            w = next((x for x in s.get("windows") or [] if x["to"] - x["from"] == 10), None)
            by = s.get("tds_class_of_latest") or {}
            order = ["Fresh", "Slightly Saline", "Moderately Saline", "Very Saline", "Brine"]
            cls = ", ".join(f"{by[c]} {c.lower()}" for c in sorted(by, key=lambda c: order.index(c) if c in order
                                                                      else len(order)))

            def said(v: float) -> str:
                return "unchanged" if not v else f"{abs(v):.1f} ft {'deeper' if v > 0 else 'shallower'}"

            out.append(f"TWDB's Groundwater Database holds {s['wells']} water wells within {g['within_mi']:g} mi, "
                       f"water levels at {s['with_levels']} and samples at {s['with_samples']}"
                       + (f"; at the {w['wells']} read in both {w['from']} and {w['to']} the water stood a median "
                          f"{abs(w['median_ft']):.1f} ft {'deeper' if w['median_ft'] > 0 else 'shallower'} "
                          f"(from {said(w['least_ft'])} to {said(w['most_ft'])})" if w else "")
                       + (f"; the latest total dissolved solids by TWDB's classes: {cls}, sampled "
                          f"{str(s.get('oldest_latest_sample'))[:4]} to {str(s.get('newest_sample'))[:4]}"
                          if cls else "")
                       + ". Measured at those wells: not the property's water, nor a supply.")
        else:
            out.append("No groundwater observations are held for this place.")
    except Exception:  # noqa: BLE001
        out.append("The groundwater observations could not be read here.")
    try:
        a = AQ.for_scene(sc)
        base = next((r for r in a.get("summary") or [] if "Dockum's base" in r["said"]), None)
        if base and base.get("at_origin_below_ground_ft") is not None:
            out.append(f"Interpolated from TWDB BRACS picks at {len(a.get('wells') or [])} wells, the Dockum's base "
                       f"(the Permian redbeds' top) lies about {base['at_origin_below_ground_ft']:,.0f} ft below the "
                       f"scene's ground at its centre, within about {base['cross_validation_mae_ft']:.0f} ft by "
                       "cross-validation: an interpolation, not the base of usable-quality water.")
    except Exception:  # noqa: BLE001
        out.append("The aquifer tops could not be read here.")
    try:
        p = PROT.for_scene(sc)
        ps, bw = p["summary"], p.get("beside_water_wells") or {}
        dep = ps.get("depth_ft") or {}
        out.append(f"Of {ps['wells']} wells, {ps['with_letter']} carry a protection depth from the Groundwater "
                   f"Advisory Unit's letters" + (f" (median {dep['median']:,.0f} ft)" if dep else "")
                   + f" and {ps['with_shoe']} a surface shoe on file"
                   + (f"; {bw['with_a_water_well']} of those shoes have a water well within a mile, the shoe a "
                      f"median {bw['shoe_below_it_ft']['median']:,.0f} ft below the deepest"
                      if bw.get("shoe_below_it_ft") else "")
                   + ". Filed figures side by side, never a finding about a well.")
    except Exception:  # noqa: BLE001
        out.append("The protection records could not be read here.")
    return out


def pipeline_lines(sc: dict) -> list[str]:
    """The Railroad Commission's pipelines round the property in plain sentences (pipelines.py): what runs within the
    read's reach by commodity, the nearest line in service of each, the lines that cross the property's drawing, and
    what the layer is not. A read not held says so; nothing here is scored."""
    from . import pipelines as PIPE

    try:
        d = PIPE.for_scene(sc)
    except Exception:  # noqa: BLE001
        return ["The pipeline layer could not be read here."]
    if not d.get("held"):
        return ["No read of the Commission's pipeline layer is held for this place."]
    s = d["summary"]

    def word(c: str | None) -> str:
        return c.lower() if c else "a commodity not shown"

    def n(k: int, one: str, many: str) -> str:
        return f"{k:,} {one if k == 1 else many}"

    by = "; ".join(f"{word(c)} {n(v['lines'], 'line', 'lines')} ({v['miles']:.1f} mi, {v['in_service']:,} in service)"
                   for c, v in s["by_commodity"].items())
    out = [f"On the Commission's pipeline layer, read {d['read']}, {n(s['lines'], 'line runs', 'lines run')} in the "
           f"square {d['within_mi']:g} mi each way from the property's centre, {s['miles']:.1f} mi of line: {by}."]
    near = []
    for c, r in s["nearest_in_service"].items():
        where = "crosses it" if r["to_property_ft"] == 0 else f"{r['to_property_ft']:,} ft {r['nearest_bearing']}"
        bits = ", ".join(x for x in (f"{r['diameter_in']:g} in" if r["diameter_in"] else "",
                                     (r["system_type"] or "").lower(), "interstate" if r["interstate"] else "") if x)
        near.append(f"{word(c)} {where}" + (f" ({bits})" if bits else ""))
    if near:
        out.append(f"The nearest line in service of each commodity, from {s['measured_from']}: {'; '.join(near)}.")
    cr = s["crossing"]
    if cr:
        live = sum(1 for r in cr if r["status_class"] == "in service")
        out.append(f"{n(len(cr), 'line crosses', 'lines cross')} the property's drawing ({live:,} in service, "
                   f"{sum(r['on_property_ft'] for r in cr):,} ft on it): the layer's drawing over the survey's, not a "
                   "finding of an easement.")
    else:
        out.append("No line on the layer crosses the property's drawing.")
    ops = s["operators"]
    if ops:
        out.append(f"The lines are filed under {n(len(ops), 'operator number', 'operator numbers')} (P-5), the most "
                   f"miles under {ops[0]['p5']} ({ops[0]['miles']:.1f} mi); numbers only, never a name.")
    out.append("A map-scale drawing of the lines the Commission permits, not a survey or a locate; water lines are not "
               "on the layer, and nearness is not capacity, access or a right to connect.")
    return out


def supply_lines(sc: dict, top: int = 5) -> list[str]:
    """The supply leads near planned activity round the property in plain sentences (supply.py): the tracts of the
    survey drawing by number with the most planned demand near them, the property's own, and what every lead still
    needs. Research leads, never a supply, a seller or a price; nothing is scored."""
    from . import supply as SUP
    from .api import _tracts  # api imports this module, so its tracts are read here, not at import

    try:
        d = SUP.candidates(sc, _tracts(sc))
    except Exception:  # noqa: BLE001
        return ["The tracts round the property could not be read here."]
    if not d.get("held"):
        return [d.get("why") or "No tract outlines are held round this property."]
    s = d["summary"]

    def lead(t: dict) -> str:
        pl = t["planned"]
        dm = (pl["demand_bbl"] or {}).get("median")
        where = ("the property" if t["is_property"] else "touching the property" if not t["from_property_mi"]
                 else f"{t['from_property_mi']:.2f} mi {t['bearing']} of the property")
        pipe = f"{t['pipeline_ft']:,} ft" if t["pipeline_ft"] is not None else "not within the read"
        return (f"Section {t['section']}, Block {t['block']}, Abstract {t['abstract']} ({t['acres']:,.0f} ac, "
                f"{where}): {pl['permits']:,} permits within {d['planned_mi']:g} mi"
                + (f", {dm:,} bbl at the median" if dm else "")
                + f"; {t['groundwater']['wells']:,} TWDB wells within {d['evidence_mi']:g} mi; the nearest pipeline "
                f"in service {pipe}.")

    ts = d["tracts"]
    out = [f"{s['tracts']:,} tracts of the Commission's survey drawing round the property, by number: "
           f"{s['with_planned']:,} have horizontal permits with no completion on file within {d['planned_mi']:g} mi "
           f"of their centres, issued since {d['since']}. The {min(top, len(ts))} with the most planned demand near "
           "them, then the property's own:"]
    out += [lead(t) for t in ts[:top]]
    out += [lead(t) for t in ts[top:] if t["is_property"]]
    out.append("What every lead still needs: " + " ".join(d["questions"]))
    out.append(f"To verify: {'; '.join(d['verification'])}. {d['is_not']}.")
    return out


def sources_lines(sc: dict) -> list[str]:
    """Where completion water comes from round the property in plain sentences (sources.py): what FracFocus 4.0
    tables file, the planned demand set out in that mix as an estimate, and the sources round the property, each
    kind apart and by number only."""
    from . import sources as SRC

    try:
        d = SRC.for_scene(sc)
    except Exception:  # noqa: BLE001
        return ["The disclosures' water-source tables could not be read here."]
    f, p, rd = d["filed"], d["planned"], d["round"]

    def mix(m: dict) -> str:
        return ", ".join(f"{s['category']} {s['pct']:.1f}%" for s in m["shares"]) or "no table filed"

    out = []
    yr = next((r for r in f["county_by_year"] if r["year"] == f["newest_full_year"]), None)
    na = f["near_all"]
    if yr:
        out.append(f"FracFocus 4.0 water-source tables, each weighed by its job's base water: of {f['county']} "
                   f"County's {yr['jobs']:,} jobs with base water ending in {yr['year']}, {yr['with_table']:,} filed "
                   f"a table ({mix(yr)}); within {f['near_mi']:g} mi of the property since "
                   f"{f['first_table_year']}, {na['with_table']:,} of {na['jobs']:,} did ({mix(na)}). A job with no "
                   "table is unknown, never taken as fresh water; the table has no category for recycled water.")
    else:
        out.append(f"No FracFocus 4.0 water-source table is held for {f['county'] or 'this'} County's jobs: where "
                   "this place's completion water came from is not on file, and none is taken as fresh water.")
    if p.get("rows"):
        dm = p["demand_bbl"]
        split = "; ".join(f"{r['category']} {r['median']:,} bbl" for r in p["rows"])
        out.append(f"Estimated, not a forecast: the {p['permits']:,} horizontal permits with no completion on file "
                   f"within {f['near_mi']:g} mi would take {dm['median']:,} bbl at the median ({dm['low']:,} to "
                   f"{dm['high']:,}); in {p['year']}'s filed mix, {split}; under 1,000 mg/L TDS as the tables class "
                   f"it, {p['fresh_bbl']['median']:,} bbl. {p['unknown_jobs_pct']:.1f}% of {p['year']}'s jobs filed "
                   "no table, and the split stands for jobs like those that file one.")
    sw = rd.get("supply_wells")
    if sw:
        out.append(f"{sw['reports']:,} TWDB drillers' reports filed for oilfield water within {sw['within_mi']:g} mi "
                   f"(rig supply {sw['rig_supply']:,}, fracking supply {sw['fracking_supply']:,}), the nearest "
                   f"{sw['nearest_mi']:.2f} mi away: a report says someone drilled for that use, not a well producing "
                   "today.")
    pw = rd.get("produced_water")
    if pw:
        win = pw.get("window") or ["", ""]
        out.append(f"{pw['wells']:,} disposal wells within {pw['within_mi']:g} mi report daily injection through "
                   f"TexNet: {pw['bbl']:,} bbl from {win[0]} to {win[1]}, as the operators reported it; produced "
                   "water disposed of nearby, not water on offer.")
    rw = rd.get("reclaimed_water") or {}
    ofs = rw.get("outfalls") or []
    if ofs:
        o = ofs[0]
        flow = (f", reported a mean {o['mean_mgd']:.3f} MGD in fiscal {o['fiscal_year']} (about "
                f"{o['mean_bbl_per_day']:,} bbl a day)" if o["mean_mgd"] is not None
                else ", with no reported flow held")
        out.append(f"{len(ofs):,} TCEQ-mapped permitted wastewater outfalls within {rw['within_mi']:g} mi; the "
                   f"nearest, permit {o['permit']}, {o['distance_mi']:.1f} mi {o['bearing']}{flow}: a discharge, not a "
                   "supply; no register of Chapter 210 reuse authorisations is held.")
    else:
        out.append(f"No TCEQ-mapped permitted wastewater outfall within {rw.get('within_mi', SRC.OUTFALL_MI):g} mi.")
    ap = rd.get("discharge_applications") or {}
    apps = ap.get("applications") or []
    out.append(f"Pending applications to discharge treated produced water within {ap.get('within_mi', 50):g} mi: "
               + ("; ".join(f"{a['authorization']}, {a['distance_mi']:.1f} mi away" for a in apps) or "none")
               + ". An application is not a permit.")
    uc = rd.get("published_charge")
    if uc:
        out.append(f"{uc['charges']}: University Lands' charges for its own land, not a market price.")
    out.append("None of these is a supply, a price paid, a contract or water available to anyone.")
    return out


def markdown(sc: dict) -> str:
    f = facts(sc)
    L = [
        f"# {f['title']}",
        "",
        f"Subsurface intelligence report, built {f['built']} from the wells store "
        f"{f['store'].get('store')} (production to {f['store'].get('production_latest_month')}).",
        "",
    ]
    ac = f.get("acreage") or {}
    L += ["## The land", ""]
    for b in f["boundaries"]:
        L.append(
            f"- {b['kind'].title()} polygon: {b['acres']:,.1f} acres ({b['source']}, read {b.get('read') or 'undated'})"
        )
    if ac.get("roll_acres_total") is not None:
        L.append(
            f"- Appraisal roll: {ac['roll_acres_total']:,.2f} acres over {ac['roll_accounts']} accounts; the parcel "
            f"layer draws {', '.join(f'{v:,.1f}' for v in ac.get('drawn_acres_distinct') or [])} acres"
        )
    c = f["counts"]
    L += [
        "",
        "## The wells",
        "",
        f"{c['wells']} well bores within {sc['radius_mi']:g} miles: {c['horizontal']} horizontal; "
        f"{f['under_property']} with a path under the property; {c['surface_on_property']} with a surface location "
        f"on it. By geometry class: " + ", ".join(f"{k} {v}" for k, v in sorted(c["by_class"].items())) + ".",
        "",
        "| API | Class | Status | Completed | Lateral ft | Landing | Under ft | Cum oil bbl | Basis |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(f["wells"], key=lambda r: -(r["under_property_ft"] or 0))[:60]:
        L.append(
            f"| {r['api']} | {r['class']} | {r['status']} | {r['completed'] or '—'} | {_fmt(r['lateral_ft'])} | "
            f"{(r['landing_unit'] or '—') + (' (near a boundary)' if r['landing_near_boundary'] else '')} | "
            f"{_fmt(r['under_property_ft'])} | {_fmt(r['cum_oil_bbl'])} | {r['production_basis'] or '—'} |"
        )
    L += _production_md(f["production"])
    L += ["", "## The formations", "", "Tops as operators filed them, interpolated where enough picks lie:", ""]
    for u, s in f["formations"].items():
        L.append(
            f"- {u}: {s['picks']} picks, leave-one-out mean error {_fmt(s['mae_ft'], 'ft')}, "
            f"{s['set_aside']} set aside"
        )
    L += ["", "## Water round the property", ""] + [f"- {q}" for q in water_lines(sc)]
    L += ["", "## Pipelines round the property", ""] + [f"- {q}" for q in pipeline_lines(sc)]
    L += ["", "## Supply leads near planned activity", ""] + [f"- {q}" for q in supply_lines(sc)]
    L += ["", "## Where the completion water comes from", ""] + [f"- {q}" for q in sources_lines(sc)]
    L += ["", "## Open questions", ""] + [f"- {q}" for q in f["questions"]]
    L += ["", "## Limitations", ""] + [f"- {q}" for q in f["limitations"] or []]
    L += [
        "",
        "_Research and screening only: not a title opinion, an engineering design, a reserves estimate or "
        "anti-collision analysis._",
        "",
    ]
    return "\n".join(L)


def _production_md(pf: dict) -> list[str]:
    s = pf["summary"]
    L = ["", "## Production", "", pf["said_as"], "",
         f"Months held for {s.get('wells_with_months') or 0} wells ({', '.join(s.get('extracts') or []) or 'none'}); "
         f"{s.get('wells_fitted') or 0} fitted; {s.get('wells_allocated') or 0} shared-lease horizontals allocated "
         "(modelled).", "", "Operators by Commission number (P-5), each lease summed once:", "",
         "| P-5 | Wells | Horizontal | Under the property | Leases | Leases' oil + condensate bbl |",
         "|---|---|---|---|---|---|"]
    for o in pf["operators"]:
        L.append(f"| {o['operator_no']} | {o['wells']} | {o['horizontal']} | {o['under_property']} | {o['leases']} | "
                 f"{_fmt(o['leases_liquids_bbl'])} |")
    L += ["", "Drilled horizontals by landing unit (a well's own figures; P50 with P90 to P10 and n):", "",
          "| Landing | Bores | Own lease | Shared | First 12 months a 1,000 ft, bbl | Fitted first-year decline % |",
          "|---|---|---|---|---|---|"]
    for k, g in pf["groups_by_landing"].items():
        a, d = g["first_12_liquids_per_1000_ft"], g["first_year_decline_pct"]
        L.append(f"| {k} | {g['bores']} | {g['well_basis']} | {g['lease_basis']} | {_sum_s(a)} | {_sum_s(d)} |")
    if pf["fitted"]:
        L += ["", "Fitted declines (modified hyperbolic; modelled, not reserves). A weak fit (R² on the logarithm "
              "under 0.5, or a parameter at a bound) is shown and left out of the group figures:", "",
              "| API | First month | Months fitted | First-year decline | b | R² (log) | Fit "
              "| Modelled recovery bbl |",
              "|---|---|---|---|---|---|---|---|"]
        for r in pf["fitted"]:
            dec = f"{r['first_year_decline'] * 100:.0f}%"
            q = r.get("quality") or "—"
            L.append(f"| {r['api']} | {r['first_month']} | {r['months_fitted']} | {dec} | "
                     f"{r['b']:.2f} | {r['r2_log']:.2f} | {q} | {_fmt(r['modelled_recovery_bbl'])} |")
    return L


def _production_html(pf: dict, e) -> str:
    s = pf["summary"]
    ops = "".join(
        f"<tr><td>{e(o['operator_no'])}</td><td class=n>{o['wells']}</td><td class=n>{o['horizontal']}</td>"
        f"<td class=n>{o['under_property']}</td><td class=n>{o['leases']}</td>"
        f"<td class=n>{e(_fmt(o['leases_liquids_bbl']))}</td></tr>"
        for o in pf["operators"]
    )
    grp = "".join(
        f"<tr><td>{e(k)}</td><td class=n>{g['bores']}</td><td class=n>{g['well_basis']}</td>"
        f"<td class=n>{g['lease_basis']}</td><td>{e(_sum_s(g['first_12_liquids_per_1000_ft']))}</td>"
        f"<td>{e(_sum_s(g['first_year_decline_pct']))}</td></tr>"
        for k, g in pf["groups_by_landing"].items()
    )
    fit = "".join(
        f"<tr><td>{e(r['api'])}</td><td>{e(r['first_month'])}</td><td class=n>{r['months_fitted']}</td>"
        f"<td class=n>{r['first_year_decline'] * 100:.0f}%</td><td class=n>{r['b']:.2f}</td>"
        f"<td class=n>{r['r2_log']:.2f}</td><td>{e(r.get('quality') or '—')}</td>"
        f"<td class=n>{e(_fmt(r['modelled_recovery_bbl']))}</td></tr>"
        for r in pf["fitted"]
    )
    return (
        f"<h2>Production</h2><p>{e(pf['said_as'])} Months held for {s.get('wells_with_months') or 0} wells; "
        f"{s.get('wells_fitted') or 0} fitted; {s.get('wells_allocated') or 0} shared-lease horizontals allocated "
        "(modelled).</p>"
        "<h3>Operators by Commission number (P-5)</h3><table><tr><th>P-5</th><th>Wells</th><th>Horizontal</th>"
        f"<th>Under the property</th><th>Leases</th><th>Leases' oil + condensate bbl</th></tr>{ops}</table>"
        "<h3>Drilled horizontals by landing unit</h3><table><tr><th>Landing</th><th>Bores</th><th>Own lease</th>"
        "<th>Shared</th><th>First 12 months a 1,000 ft, bbl: P50 (P90 to P10, n)</th>"
        f"<th>Fitted first-year decline %</th></tr>{grp}</table>"
        + (
            "<h3>Fitted declines (modified hyperbolic; modelled, not reserves)</h3><table><tr><th>API</th>"
            "<th>First month</th><th>Months fitted</th><th>First-year decline</th><th>b</th><th>R² (log)</th>"
            f"<th>Fit</th><th>Modelled recovery bbl</th></tr>{fit}</table>"
            "<p class=note>A weak fit (R² on the logarithm under 0.5, or a parameter at a bound) is shown and "
            "left out of the group figures.</p>"
            if fit
            else ""
        )
    )


def _sum_s(a: dict) -> str:
    return f"{_fmt(a['p50'])} ({_fmt(a['p90'])} to {_fmt(a['p10'])}, n {a['n']})" if a.get("n") else "—"


def months_csv(sc: dict) -> str:
    """Every well's months on its basis: a well's own lease once under its API, a shared lease once under the
    lease with the bores on it. Volumes as reported; no water (Texas reports carry none)."""
    from . import production as PR

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["row_kind", "api_or_lease", "basis", "bores", "yyyymm", "oil_bbl", "gas_mcf", "condensate_bbl",
                "casinghead_mcf"])
    seen: set = set()
    for x in sc["wells"]:
        mo = ((x.get("production") or {}).get("monthly") or {})
        if not mo.get("held"):
            continue
        s = PR.series(x["api8"])
        if s is None:
            continue
        if s["basis"] == "well":
            for m in s["months"]:
                w.writerow(["well", x["api"], "well", 1, *m])
            continue
        key = tuple(sorted(L["lease"] for L in s["leases"] if L["counted"]))
        if key in seen:
            continue
        seen.add(key)
        bores = [y["api"] for y in sc["wells"] if set(L["lease"] for L in (((y.get("production") or {}).get(
            "monthly") or {}).get("leases") or [])) & set(key)]
        for m in s["months"]:
            w.writerow(["lease", ";".join(key), "lease", " ".join(bores), *m])
    return buf.getvalue()


def workbook(sc: dict) -> bytes:
    """The report's figures as an Excel workbook: About, Wells, Production months, Fits, Operators, Groups,
    Formations. No name is in it."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    f = facts(sc)
    pf = f["production"]
    rows_m = list(csv.reader(io.StringIO(months_csv(sc))))
    cols_w = list(f["wells"][0].keys()) if f["wells"] else ["api"]
    sheets = [
        ("About", ["Field", "Value"], [
            ["Title", f["title"]], ["Built", f["built"]], ["Wells store", f["store"].get("store")],
            ["Production in the store to", f["store"].get("production_latest_month")],
            ["Production months", "; ".join(pf["summary"].get("extracts") or [])], ["Production basis", pf["said_as"]],
            ["Assumptions of the fits", json.dumps(pf.get("assumptions"))],
            ["Is not", "a title opinion, an engineering design, a reserves estimate or anti-collision analysis"],
            ["Names", "no operator, lease or well name is in this workbook"]]),
        ("Wells", cols_w, [[r.get(c) for c in cols_w] for r in f["wells"]]),
        ("Production months", rows_m[0], rows_m[1:]),
        ("Fits", ["API", "First month", "Months fitted", "First-year decline", "b", "R2 (log)",
                  "Modelled recovery bbl (not reserves)"],
         [[r["api"], r["first_month"], r["months_fitted"], r["first_year_decline"], r["b"], r["r2_log"],
           r["modelled_recovery_bbl"]] for r in pf["fitted"]]),
        ("Operators", ["P-5", "Wells", "Horizontal", "Under the property", "Leases", "Leases' oil + condensate bbl",
                       "Leases' gas mcf"],
         [[o["operator_no"], o["wells"], o["horizontal"], o["under_property"], o["leases"], o["leases_liquids_bbl"],
           o["leases_gas_mcf"]] for o in pf["operators"]]),
        ("Groups", ["Landing", "Bores", "Own lease", "Shared lease", "First 12 mo a 1,000 ft P50", "P90", "P10", "n"],
         [[k, g["bores"], g["well_basis"], g["lease_basis"], g["first_12_liquids_per_1000_ft"].get("p50"),
           g["first_12_liquids_per_1000_ft"].get("p90"), g["first_12_liquids_per_1000_ft"].get("p10"),
           g["first_12_liquids_per_1000_ft"].get("n")] for k, g in pf["groups_by_landing"].items()]),
        ("Formations", ["Unit", "Picks", "Leave-one-out mean error ft", "Set aside"],
         [[u, s["picks"], s["mae_ft"], s["set_aside"]] for u, s in f["formations"].items()]),
    ]
    wb = Workbook()
    for i, (name, cols, rows) in enumerate(sheets):
        sh = wb.active if i == 0 and wb.active is not None else wb.create_sheet()
        sh.title = name
        sh.append(list(cols))
        for c in sh[1]:
            c.font = Font(bold=True)
        for r in rows:
            sh.append([_cell(v) for v in r])
        for j, col in enumerate(sh.columns, 1):
            width = max([10] + [len(str(c.value or "")) + 2 for c in col[:200]])
            sh.column_dimensions[get_column_letter(j)].width = min(60, width)
            for c in col[1:]:
                c.alignment = Alignment(wrap_text=False, vertical="top")
        sh.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cell(v):
    if isinstance(v, (list, dict)):
        return json.dumps(v)
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") and not v.lstrip("-").replace(".", "", 1).isdigit():
        return "'" + v  # never a formula
    if isinstance(v, str) and v.lstrip("-").isdigit() and len(v) < 16:
        return int(v)
    return v


def html(sc: dict) -> str:
    f = facts(sc)
    e = _html.escape
    rows = "".join(
        f"<tr><td>{e(r['api'])}</td><td class=c{e(r['class'])}>{e(r['class'])}</td><td>{e(r['status'])}</td>"
        f"<td>{e(r['completed'] or '—')}</td><td class=n>{e(_fmt(r['lateral_ft']))}</td>"
        f"<td>{e((r['landing_unit'] or '—') + (' *' if r['landing_near_boundary'] else ''))}</td>"
        f"<td class=n>{e(_fmt(r['under_property_ft']))}</td><td class=n>{e(_fmt(r['cum_oil_bbl']))}</td>"
        f"<td>{e(r['production_basis'] or '—')}</td></tr>"
        for r in sorted(f["wells"], key=lambda r: -(r["under_property_ft"] or 0))
    )
    lands = "".join(
        f"<li>{e(b['kind'].title())} polygon: <b>{b['acres']:,.1f} acres</b> — {e(b['source'] or '')}</li>"
        for b in f["boundaries"]
    )
    ac = f.get("acreage") or {}
    if ac.get("roll_acres_total") is not None:
        lands += (
            f"<li>Appraisal roll: <b>{ac['roll_acres_total']:,.2f} acres</b> over {ac['roll_accounts']} accounts; "
            f"parcel layer drawing {e(', '.join(f'{v:,.1f}' for v in ac.get('drawn_acres_distinct') or []))} acres</li>"
        )
    forms = "".join(
        f"<li>{e(u)}: {s['picks']} picks, leave-one-out mean error {e(_fmt(s['mae_ft'], 'ft'))}</li>"
        for u, s in f["formations"].items()
    )
    qs = "".join(f"<li>{e(q)}</li>" for q in f["questions"])
    wat = "".join(f"<li>{e(q)}</li>" for q in water_lines(sc))
    pip = "".join(f"<li>{e(q)}</li>" for q in pipeline_lines(sc))
    sup = "".join(f"<li>{e(q)}</li>" for q in supply_lines(sc))
    src = "".join(f"<li>{e(q)}</li>" for q in sources_lines(sc))
    lim = "".join(f"<li>{e(q)}</li>" for q in f["limitations"] or [])
    c = f["counts"]
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<title>{e(f["title"])} — subsurface report</title>
<style>
body{{font:14px/1.5 "IBM Plex Sans",system-ui,sans-serif;color:#1d232b;
max-width:1100px;margin:32px auto;padding:0 20px}}
h1{{font-size:22px;margin:0 0 4px}}
h2{{font-size:16px;margin:28px 0 8px;border-bottom:1px solid #d5dae0;padding-bottom:4px}}
.meta{{color:#5b6672;font-size:12.5px}} table{{border-collapse:collapse;width:100%;font-size:12.5px}}
th,td{{border-bottom:1px solid #e3e7eb;padding:4px 6px;text-align:left}} th{{background:#f3f5f7}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}} .cA{{color:#0a7d33}} .cB{{color:#9a6a00}}
.cC{{color:#7a7a7a}} .cD{{color:#6040b0}} .note{{color:#5b6672;font-size:12px}}
</style></head><body>
<h1>{e(f["title"])}</h1>
<div class=meta>Subsurface intelligence report · built {e(f["built"])} ·
wells store {e(str(f["store"].get("store")))},
production to {e(str(f["store"].get("production_latest_month")))}</div>
<h2>The land</h2><ul>{lands}</ul>
<h2>The wells</h2>
<p>{c["wells"]} well bores within {sc["radius_mi"]:g} miles: {c["horizontal"]} horizontal; {f["under_property"]} with a
path under the property; {c["surface_on_property"]} with a surface location on it. Geometry classes:
{e(", ".join(f"{k} {v}" for k, v in sorted(c["by_class"].items())))}
(A surveyed, B approximate, C limited, D planned).</p>
<table><tr><th>API</th><th>Class</th><th>Status</th><th>Completed</th><th>Lateral ft</th><th>Landing</th>
<th>Under property ft</th><th>Cum oil bbl</th><th>Production basis</th></tr>{rows}</table>
<p class=note>* within the formation surfaces' own error of a boundary. Footage under the property is measured on the
constructed path in plan: a research figure, not a production allocation.</p>
{_production_html(f["production"], e)}
<h2>The formations</h2><ul>{forms}</ul>
<h2>Water round the property</h2><ul>{wat}</ul>
<h2>Pipelines round the property</h2><ul>{pip}</ul>
<h2>Supply leads near planned activity</h2><ul>{sup}</ul>
<h2>Where the completion water comes from</h2><ul>{src}</ul>
<h2>Open questions</h2><ul>{qs}</ul>
<h2>Limitations</h2><ul>{lim}</ul>
<p class=note>Research and screening only: not a title opinion, an engineering design, a reserves estimate or
anti-collision analysis. Operator, lease and well names are not shown.</p>
</body></html>"""


def wells_csv(sc: dict) -> str:
    f = facts(sc)
    buf = io.StringIO()
    cols = list(f["wells"][0].keys()) if f["wells"] else ["api"]
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for r in f["wells"]:
        w.writerow(r)
    return buf.getvalue()


def _geo(frame: geodesy.Frame, p) -> list[float]:
    lon, lat = frame.to_geo(p[0], p[1])
    return [round(lon, 7), round(lat, 7), round(p[2] * M_PER_FT, 2)]


def _frame(sc: dict) -> geodesy.Frame:
    return geodesy.Frame(sc["frame"]["lat0"], sc["frame"]["lon0"])


def geojson(sc: dict) -> dict:
    fr = _frame(sc)
    feats = []
    for b in sc.get("boundaries") or []:
        feats.append(
            {
                "type": "Feature",
                "properties": {"kind": f"{b['kind']} polygon", "acres": b["acres"], "source": b.get("source")},
                "geometry": {"type": "Polygon", "coordinates": b["rings_wgs84"]},
            }
        )
    for w in sc["wells"]:
        props = {
            "api": w["api"],
            "class": w["class"],
            "construction": w["construction"],
            "status": w["status"],
            "z": "metres above mean sea level (not the ellipsoid height RFC 7946 describes)",
        }
        if len(w["path"]) >= 2:
            geom = {"type": "LineString", "coordinates": [_geo(fr, p) for p in w["path"]]}
        elif w.get("surface"):
            geom = {"type": "Point", "coordinates": [w["surface"]["lon"], w["surface"]["lat"]]}
        else:
            continue
        feats.append({"type": "Feature", "properties": props, "geometry": geom})
    return {
        "type": "FeatureCollection",
        "features": feats,
        "properties": {"built": sc["built"], "classes": "A surveyed, B approximate, C limited, D planned"},
    }


def kml(sc: dict) -> str:
    fr = _frame(sc)
    e = _html.escape
    style = {"A": "ff33aa33", "B": "ff00b4ff", "C": "ff999999", "D": "ffcc66aa"}
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
        "<name>Subsurface scene</name>",
    ]
    for k, c in style.items():
        out.append(f'<Style id="c{k}"><LineStyle><color>{c}</color><width>2</width></LineStyle></Style>')
    for b in sc.get("boundaries") or []:
        ring = " ".join(f"{x},{y},0" for x, y in b["rings_wgs84"][0])
        out.append(
            f"<Placemark><name>{e(b['kind'])} polygon, {b['acres']:,.1f} ac</name><Polygon><outerBoundaryIs>"
            f"<LinearRing><coordinates>{ring}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>"
        )
    for w in sc["wells"]:
        if len(w["path"]) < 2:
            continue
        coords = " ".join(",".join(str(v) for v in _geo(fr, p)) for p in w["path"])
        out.append(
            f"<Placemark><name>{e(w['api'])} ({w['class']})</name><styleUrl>#c{w['class']}</styleUrl>"
            f"<description>{e(w['construction'])}; {e(w['status'])}</description><LineString>"
            f"<altitudeMode>absolute</altitudeMode><coordinates>{coords}</coordinates></LineString></Placemark>"
        )
    out.append("</Document></kml>")
    return "\n".join(out)


def points_csv(sc: dict) -> str:
    """Each path's model points: construction vertices, never survey stations."""
    fr = _frame(sc)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["api", "class", "point", "md_model_ft", "x_ft", "y_ft", "elevation_ft", "lon", "lat", "basis"])
    for wl in sc["wells"]:
        for k, p in enumerate(wl["path"]):
            lon, lat = fr.to_geo(p[0], p[1])
            md = wl["md"][k] if k < len(wl["md"]) else None
            w.writerow(
                [
                    wl["api"],
                    wl["class"],
                    k,
                    md,
                    round(p[0], 2),
                    round(p[1], 2),
                    round(p[2], 2),
                    round(lon, 7),
                    round(lat, 7),
                    "model point of the constructed path, not a survey station"
                    if wl["class"] != "A"
                    else "survey-derived",
                ]
            )
    return buf.getvalue()
