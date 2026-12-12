"""Well page for the standalone Mineral Desk (web/mineral), Nov 2026.

    GET /api/app/well/{well_id}            everything the well page shows, in one call
    GET /api/app/well/by-api/{api}         42-317-46500, 4231746500, 31746500 ... -> {"id": well id}

Sources, all already in the database:
    status      well.plug_date / producing, wb_root.plug_flag, pdq_well shut-in month and 14(b)(2) flag
    depth       well.total_depth, W-2 plugback (well_w2 / wb_filing), wb_top formation tops,
                well_lateral_path (lateral length), permit total depth
    dates       permit (issued, spud), W-2 filings (drilling and completion dates), wb_root original completion
    production  well_prod_key x pdq_month: the well's share of its RRC oil lease or gas well, by month
    royalties   lease_sheet (the appraisal-district lease the well is valued on) and the mineral_interest
                rows on that sheet, i.e. the royalty and ORRI owners with their decimals
    leases      hbp_lease_read: recorded leases on every tract the well sits on or crosses, with verdicts
    entities    operator, permit operators, RRC lease operator, appraisal operator, live lessees, surface owner

Every query is in Q so that tools/well_api_check can run the same SQL through the query runner.
"""
from fastapi import APIRouter, HTTPException

import db

router = APIRouter(prefix="/api/app")

# same vocabulary as mineral_api.STATUS / LIVE
LEASE_STATUS = {"HELD": "Held by production", "HELD_DEPTH": "Held, depth-limited", "HELD_PUGH": "Held, Pugh-limited",
                "PRIMARY_TERM": "In primary term", "OPTION_WINDOW": "In option period",
                "CESSATION_WINDOW": "Production stopped; in cessation window", "TERMS_UNKNOWN": "Status not settled",
                "LIKELY_TERMINATED": "Likely ended", "PUGH_RELEASED": "Released in part (Pugh)", "RELEASED": "Released",
                "AMENDMENT": "Amendment", "SHUT_IN_ROYALTY": "Held by shut-in royalty", "TOP_LEASE": "Top lease",
                "HELD_ELSEWHERE": "Held by production elsewhere"}
LIVE = ("HELD", "HELD_DEPTH", "HELD_PUGH", "PRIMARY_TERM", "OPTION_WINDOW", "CESSATION_WINDOW",
        "SHUT_IN_ROYALTY", "HELD_ELSEWHERE")
INTEREST = {"1": "Royalty", "2": "Overriding royalty", "3": "Oil payment", "4": "Working interest", "5": "Royalty (other)"}

Q = {
    "card": "SELECT * FROM v_well_card WHERE id = %(id)s",
    "extra": """SELECT producing, is_gas, w2_first_compl, w2_last_compl, w2_drl_compl, w2_filed, plugback_depth,
                       completion_src, rrc_lease_id
                FROM well WHERE id = %(id)s""",
    "pdq_well": """SELECT district, oil_gas, lease_no, well_no, wellbore_shutin, well_shutin, status_14b2
                   FROM pdq_well WHERE api8 = %(api8)s""",
    "wb_root": "SELECT api10, orig_compl_date, total_depth, plug_flag FROM wb_root WHERE api8 = %(api8)s ORDER BY api10",
    "filings": """SELECT api10, compl_seq, file_date, w2g1_date, compl_date, drl_compl_date, plugback_depth, elevation, elev_code
                  FROM wb_filing WHERE api8 = %(api8)s ORDER BY file_date, compl_seq""",
    "tops": "SELECT formation, depth FROM wb_top WHERE api8 = %(api8)s ORDER BY depth, formation",
    "lateral": """SELECT count(*) AS laterals, round(sum(feet)) AS feet, max(stcode) AS stcode
                  FROM well_lateral_path WHERE api8 = %(api8)s""",
    "permits": """SELECT permit_no, status_no, issued, spud, total_depth, type_app, well_status, well_status_date,
                         operator_name, lease_name, well_no, horizontal, directional, expired, cancelled, cancel_reason,
                         surface_casing, field_no
                  FROM (SELECT p.*, (SELECT string_agg(f.field_no, ', ') FROM permit_field f WHERE f.permit_no = p.permit_no) AS field_no
                        FROM permit p WHERE p.well_id = %(id)s OR p.api = %(api8)s) p
                  ORDER BY issued DESC NULLS LAST, permit_no DESC""",
    "prod_months": """SELECT m.month,
                             round(sum(m.oil_bbl  * m.share)) AS oil,
                             round(sum(m.cond_bbl * m.share)) AS cond,
                             round(sum(m.gas_mcf  * m.share)) AS gas,
                             round(sum(m.csgd_mcf * m.share)) AS csgd
                      FROM v_well_prod_month m
                      WHERE m.well_id = %(id)s AND m.share > 0
                      GROUP BY m.month ORDER BY m.month""",
    "prod_leases": """SELECT k.district, k.oil_gas, k.lease_no, round(k.share, 4) AS share, k.how,
                             l.lease_name, l.operator_name, l.field_name, l.oil_12, l.cond_12, l.gas_12, l.csgd_12, l.boe_12,
                             l.oil_total, l.gas_total, l.first_month, l.last_month, l.months_prod,
                             (SELECT count(*) FROM well_prod_key x WHERE x.district = k.district AND x.oil_gas = k.oil_gas
                                AND x.lease_no = k.lease_no) AS wells_on_lease
                      FROM well_prod_key k
                      LEFT JOIN pdq_lease l ON l.district = k.district AND l.oil_gas = k.oil_gas AND l.lease_no = k.lease_no
                      WHERE k.well_id = %(id)s ORDER BY k.share DESC""",
    "sheet": """SELECT id, lease_number, rrc_number, rrc_county_code, lease_name, operator_name, field_name, well_count,
                       depth_ft, ri_decimal, wi_decimal, ri_value, wi_value, value_88, equipment_value,
                       oil_price, gas_price, discount_pct, tax_year
                FROM lease_sheet WHERE id = %(sheet)s""",
    "owners": """SELECT o.id AS owner_id, o.name, o.is_entity, o.city, o.state_abbr, mi.interest_type,
                        sum(mi.decimal_interest) AS decimal_interest, sum(mi.val_ri) AS value, count(*) AS records
                 FROM mineral_interest mi JOIN mineral_owner o ON o.id = mi.owner_id
                 WHERE mi.lease_sheet_id = %(sheet)s
                 GROUP BY o.id, o.name, o.is_entity, o.city, o.state_abbr, mi.interest_type
                 ORDER BY sum(mi.decimal_interest) DESC NULLS LAST
                 LIMIT 200""",
    "owner_totals": """SELECT mi.interest_type, count(DISTINCT mi.owner_id) AS owners, sum(mi.decimal_interest) AS decimal_total,
                              sum(mi.val_ri) AS value
                       FROM mineral_interest mi WHERE mi.lease_sheet_id = %(sheet)s
                       GROUP BY mi.interest_type ORDER BY mi.interest_type""",
    "leases": """SELECT r.instrument_id, r.tract_id, t.abstract_label, round(vt.share, 4) AS well_share, vt.how,
                        r.lease_date, i.recorded_date, i.series, i.volume, i.page, r.doc_kind,
                        r.lessors, r.lessee, r.gross_acres, r.primary_term_years, r.term_end, r.verdict,
                        r.pugh_clause, r.depth_clause, r.shut_in_clause, r.confidence,
                        lr.roy_text, lr.roy_main, lr.depth_status, lr.grant_top_ft, lr.grant_bottom_ft,
                        lr.grant_top_fm, lr.grant_bottom_fm
                 FROM v_well_tract vt
                 JOIN hbp_lease_read r ON r.tract_id = vt.tract_id
                 JOIN survey_tract t ON t.id = r.tract_id
                 LEFT JOIN instrument i ON i.id = r.instrument_id
                 LEFT JOIN lease_rule lr ON lr.instrument_id = r.instrument_id
                 WHERE vt.well_id = %(id)s
                 ORDER BY r.lease_date DESC NULLS LAST, r.instrument_id DESC
                 LIMIT 300""",
    "by_api": "SELECT id FROM well WHERE api8 = %(api8)s ORDER BY (plug_date IS NULL OR plug_date = '') DESC, id LIMIT 1",
}


def _rows(key, params):
    """A section whose table is missing on this install comes back empty rather than failing the page."""
    try:
        return db.rows(Q[key], params)
    except Exception:
        return []


def _one(key, params):
    r = _rows(key, params)
    return r[0] if r else None


def _api8(api):
    d = "".join(ch for ch in str(api) if ch.isdigit())
    if len(d) >= 10 and d.startswith("42"):
        d = d[2:]
    return d[:8] if len(d) >= 8 else None


def _api_pretty(api8):
    return "42-%s-%s" % (api8[:3], api8[3:]) if api8 and len(api8) == 8 else api8


def _ym(v):
    """pdq_well shut-in fields hold YYYYMM, 000000 when never shut in."""
    v = (v or "").strip()
    if len(v) == 6 and v.isdigit() and v != "000000":
        return "%s-%s" % (v[:4], v[4:])
    return None


def _iso(v):
    """RRC wellbore dates are YYYYMMDD text; 0 / blank means not reported."""
    v = str(v or "").strip()
    if len(v) == 8 and v.isdigit() and v != "00000000":
        return "%s-%s-%s" % (v[:4], v[4:6], v[6:])
    return v or None


def _status(w, extra, roots, pdq, permits):
    plug = str(w.get("plug_date") or "").strip()
    plugged = bool(plug) or any((r.get("plug_flag") or "") == "Y" for r in roots)
    shut = sorted({x for p in pdq for x in (_ym(p.get("well_shutin")), _ym(p.get("wellbore_shutin"))) if x})
    b14 = any((p.get("status_14b2") or "").strip() == "Y" for p in pdq)
    producing = bool(extra and extra.get("producing"))
    completed = bool(w.get("completion") or (extra or {}).get("w2_first_compl") or any(r.get("orig_compl_date") for r in roots))
    if plugged:
        return {"code": "PLUGGED", "label": "Plugged", "detail": ("Plugged " + plug) if plug else "Plugged (RRC wellbore record)"}
    if producing:
        return {"code": "PRODUCING", "label": "Active, producing", "detail": "Production reported in recent months"}
    if shut:
        return {"code": "SHUT_IN", "label": "Shut in", "detail": "Shut in since " + shut[-1] + (" · 14(b)(2) inactive-well status" if b14 else "")}
    if b14:
        return {"code": "INACTIVE_14B2", "label": "Inactive", "detail": "On RRC 14(b)(2) inactive-well status"}
    if not completed and permits:
        return {"code": "PERMITTED", "label": "Permitted / drilling", "detail": "Permit on file, no completion reported yet"}
    return {"code": "ACTIVE_NO_PROD", "label": "Active, no recent production", "detail": "Not plugged; no production in the latest RRC months"}


@router.get("/well/by-api/{api}")
def well_by_api(api: str):
    a8 = _api8(api)
    if not a8:
        raise HTTPException(400, "an API number has at least 8 digits (county + well), e.g. 42-317-46500")
    r = db.one(Q["by_api"], {"api8": a8})
    if not r:
        raise HTTPException(404, "no well with API %s" % _api_pretty(a8))
    return r


@router.get("/well/{well_id}")
def well_detail(well_id: int):
    w = db.one(Q["card"], {"id": well_id})
    if not w:
        raise HTTPException(404, "no such well")
    api8 = (w.get("api8") or "").strip()
    p = {"id": well_id, "api8": api8}
    extra = _one("extra", p) or {}
    pdq = _rows("pdq_well", p)
    roots = _rows("wb_root", p)
    filings = _rows("filings", p)
    for f in filings:
        for k in ("file_date", "w2g1_date", "compl_date", "drl_compl_date"):
            f[k] = _iso(f.get(k))
        f["plugback_depth"] = f.get("plugback_depth") or None
    for r in roots:
        r["orig_compl_date"] = _iso(r.get("orig_compl_date"))
    tops = _rows("tops", p)
    lateral = _one("lateral", p) or {}
    permits = _rows("permits", p)

    # ---- production: the well's share of what its lease / gas well reported
    months = _rows("prod_months", p)
    plead = _rows("prod_leases", p)
    for m in months:
        m["boe"] = round((m["oil"] or 0) + (m["cond"] or 0) + ((m["gas"] or 0) + (m["csgd"] or 0)) / 6)
    # v_well_prod_month (schema/025) already splits each month only across the wells open that month; this
    # trim is a backstop for a lease whose wells were all plugged (even split fallback).
    plug = str(w.get("plug_date") or "").strip()[:10]
    after_plug = 0
    if len(plug) == 10:
        keep = [m for m in months if str(m["month"])[:10] <= plug]
        after_plug = len(months) - len(keep)
        months = keep
    cum = {"oil": sum((m["oil"] or 0) + (m["cond"] or 0) for m in months),
           "gas": sum((m["gas"] or 0) + (m["csgd"] or 0) for m in months)}
    cum["boe"] = round(cum["oil"] + cum["gas"] / 6)

    # ---- royalties: the appraisal-district lease sheet the well is valued on
    sheet = owners = totals = None
    if w.get("lease_sheet_id"):
        s = {"sheet": w["lease_sheet_id"]}
        sheet = _one("sheet", s)
        owners = _rows("owners", s)
        totals = _rows("owner_totals", s)
        for o in owners:
            o["interest"] = INTEREST.get((o.get("interest_type") or "").strip(), o.get("interest_type"))
        for t in totals:
            t["interest"] = INTEREST.get((t.get("interest_type") or "").strip(), t.get("interest_type"))

    # ---- recorded leases on the tracts the well sits on or crosses
    leases = _rows("leases", p)
    for r in leases:
        r["status"] = LEASE_STATUS.get(r["verdict"], (r["verdict"] or "").replace("_", " ").capitalize())
        r["live"] = r["verdict"] in LIVE
    # live first, then the tract carrying most of the well, then newest
    leases.sort(key=lambda r: (not r["live"], -float(r.get("well_share") or 0), -(int(str(r["lease_date"] or "0000")[:4] or 0))))

    # ---- depth
    w2 = {k: extra.get(k) for k in ("w2_first_compl", "w2_last_compl", "w2_drl_compl", "w2_filed", "plugback_depth", "completion_src")}
    permitted_td = max([x["total_depth"] for x in permits if x.get("total_depth")] or [None])
    depth = {"total_depth": w.get("total_depth") or max([r["total_depth"] for r in roots if r.get("total_depth")] or [None]),
             "plugback_depth": extra.get("plugback_depth") or max([f["plugback_depth"] for f in filings if f.get("plugback_depth")] or [None]),
             "permitted_depth": permitted_td,
             "lateral_feet": lateral.get("feet"), "laterals": lateral.get("laterals") or 0,
             "sheet_depth": (sheet or {}).get("depth_ft"),
             "elevation": next((f["elevation"] for f in reversed(filings) if f.get("elevation")), None),
             "elev_code": next((f["elev_code"] for f in reversed(filings) if f.get("elevation")), None),
             "tops": tops}

    # ---- key dates
    spud = sorted({x["spud"] for x in permits if x.get("spud")})
    issued = sorted({x["issued"] for x in permits if x.get("issued")})
    dates = {"permit_issued": issued[0] if issued else None, "spud": spud[0] if spud else None,
             "drilling_completed": w2.get("w2_drl_compl"), "first_completion": w2.get("w2_first_compl") or w.get("completion"),
             "last_completion": w2.get("w2_last_compl"), "original_completion": next((r["orig_compl_date"] for r in roots if r.get("orig_compl_date")), None),
             "w2_filed": w2.get("w2_filed"), "plugged": (w.get("plug_date") or "").strip() or None,
             "production_from": months[0]["month"] if months else None,
             "last_production": months[-1]["month"] if months else None}

    # ---- entities involved
    ent, seen = [], set()

    def add(role, name, source):
        n = (name or "").strip()
        if n and (role, n.upper()) not in seen:
            seen.add((role, n.upper()))
            ent.append({"role": role, "name": n, "source": source})
    add("Operator", w.get("operator"), "RRC well record")
    for x in plead:
        add("Operator", x.get("operator_name"), "RRC production lease %s" % x.get("lease_no"))
    add("Operator", (sheet or {}).get("operator_name"), "Appraisal-district lease sheet")
    for x in permits:
        add("Permit operator", x.get("operator_name"), "Drilling permit %s" % x.get("permit_no"))
    for r in leases:
        if r["live"]:
            add("Lessee (live lease)", r.get("lessee"), "%s %s/%s" % (r.get("series") or "", r.get("volume") or "", r.get("page") or ""))
    add("Surface owner", w.get("surface_owner"), "Appraisal-district parcel")
    for o in (owners or [])[:5]:
        add(o["interest"] + " owner", o["name"], "Appraisal-district mineral roll")

    return {
        "well": dict(w, api=_api_pretty(api8), **{k: extra.get(k) for k in ("producing", "is_gas", "rrc_lease_id")}),
        "status": _status(w, extra, roots, pdq, permits),
        "rrc_status": pdq, "wellbore": roots, "filings": filings,
        "depth": depth, "dates": dates, "permits": permits,
        "production": {"months": months, "leases": plead, "cumulative": cum, "months_after_plug_dropped": after_plug,
                       "oil_12": None if after_plug else w.get("prod_oil_12"), "cond_12": None if after_plug else w.get("prod_cond_12"),
                       "gas_12": None if after_plug else w.get("prod_gas_12"), "boe_12": None if after_plug else w.get("prod_boe_12"),
                       "last": months[-1]["month"] if months else None, "match": w.get("prod_match")},
        "royalty": {"sheet": sheet, "owners": owners or [], "totals": totals or [],
                    "owner_count": sum(t["owners"] for t in (totals or [])),
                    "lease_royalties": sorted({r["roy_text"] for r in leases if r["live"] and r.get("roy_text")})},
        "leases": leases, "live_leases": sum(1 for r in leases if r["live"]),
        "entities": ent,
    }
