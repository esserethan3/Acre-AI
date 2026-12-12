"""Held-by-production, opportunity, drilling permits and water wells for a tract.

    GET /api/app/tract/{id}/hbp        HBP status, lease terms read, opportunity score,
                                       permits and water wells on the tract
    GET /api/app/water/{ref}           one water well ("SDR 123456" or "GWDB 2741201")
    GET /api/app/permit/{permit_no}    one drilling permit

Shared by the analyst map (web/index.html) and the subscriber app (web/app/).
Tables come from schema/029-034. Every query degrades to empty when a table has
not been loaded yet, so the pages still render on a partial database.
"""
from fastapi import APIRouter, HTTPException

import db
import depth_api

router = APIRouter(prefix="/api/app")


def _safe_rows(sql, params):
    try:
        return db.rows(sql, params)
    except Exception:
        return []


def _safe_one(sql, params):
    try:
        return db.one(sql, params)
    except Exception:
        return None


def tract_hbp(tract_id: int):
    t = db.one("SELECT id, abstract_label, county_fips, acres, water_wells, water_wells_plugged, "
               "permits_open, permits_3y, last_permit FROM survey_tract WHERE id = %s", (tract_id,))
    if not t:
        raise HTTPException(404, "no such tract")
    hbp = _safe_one("""
        SELECT status, hold_strength, wells_producing, wells_shut_in, wells_stopped_12, wells_plugged,
               last_prod, boe_12, covered_pct, open_acres, deepest_prod_td, deepest_td, operators,
               unit_via, leases_recent, last_lease, releases_recent, pool_designations, last_pooling,
               horiz_producing, lease_read, leases_read, term_until
        FROM hbp_tract WHERE tract_id = %s""", (tract_id,))
    opp = _safe_one("""
        SELECT o.score, o.availability, o.open_pts, o.activity_pts, o.rock_pts, o.hbp_band, o.leased_recently,
               o.permits_near_3y, o.neighbor_boe_ac, o.reasons,
               o.model, o.score_model, o.score_v2, o.avail_v3, o.watch_pts, o.title_adj, o.reasons_v3, o.avail_pts, o.value_pts, o.exec_pts, o.wellcond_pts, o.conf_adj, o.owners_eff, o.owner_src, o.dorm_pts, o.share_pts, o.recency_pts, o.pq_pts, o.n_wells, o.n_prod, o.n_plug, o.n_si, o.months_since, o.cess_days, o.has_si_clause, o.lease_ratio, o.score_v1,
               lr.roy_min, lr.roy_max, lr.roy_median, lr.roy_latest, lr.roy_latest_text, lr.roy_latest_cite, lr.leases_with_royalty, lr.from_live_leases,
               v.total_low AS val_low, v.total_mid AS val_mid, v.total_high AS val_high, v.pud_mid AS val_pud_mid, v.pdp_mid AS val_pdp_mid, v.pud_well_equiv, v.pud_first_prod_m, v.pdp_horiz_wells, v.pdp_vert_wells, v.nbr_avg_miles,
               (SELECT count(*) + 1 FROM tract_opportunity x WHERE x.county_fips = o.county_fips AND x.score > o.score) AS rank,
               (SELECT count(*) FROM tract_opportunity x WHERE x.county_fips = o.county_fips) AS of_n
        FROM tract_opportunity o LEFT JOIN tract_value v ON v.tract_id = o.tract_id
        LEFT JOIN tract_lease_royalty lr ON lr.tract_id = o.tract_id WHERE o.tract_id = %s""", (tract_id,))
    leases = _safe_rows("""
        SELECT r.instrument_id, r.cite, r.doc_kind, r.lease_date, r.lessors, r.lessee, r.lands,
               r.gross_acres, r.primary_term_years, r.extension_option_years, r.term_end, r.term_end_max,
               r.is_top_lease, r.pugh_clause, r.depth_clause, r.retained_acreage, r.shut_in_clause,
               r.cessation_days, r.continuous_development, r.confidence, r.verdict, r.verdict_basis,
               coalesce(lt.royalty, p.royalty) AS royalty,
               coalesce(lt.pugh_terms, p.pugh_terms) AS pugh_terms,
               coalesce(lt.depth_terms, p.depth_terms) AS depth_terms,
               coalesce(lt.shut_in_terms, p.shut_in_terms) AS shut_in_terms,
               coalesce(i.series, p.series) AS series, coalesce(i.volume, p.vol::text) AS volume,
               coalesce(i.page, p.page::text) AS page, coalesce(i.recorded_date, p.recorded_date) AS recorded_date,
               i.inst_number
        FROM   hbp_lease_read r
        LEFT   JOIN lease_terms lt ON lt.instrument_id = r.instrument_id
        LEFT   JOIN pre93_lease p  ON p.cite = r.cite
        LEFT   JOIN instrument i   ON i.id = r.instrument_id
        WHERE  r.tract_id = %s
        ORDER  BY (r.verdict IN ('PRIMARY_TERM', 'OPTION_WINDOW')) DESC, r.lease_date DESC NULLS LAST
        LIMIT  60""", (tract_id,))
    permits = _safe_rows("""
        SELECT p.permit_no, p.state, coalesce(p.issued, p.pmt_issued) AS issued, p.expired, p.spud,
               p.operator_name, p.lease_name, p.well_no, p.total_depth, p.horizontal, p.type_app, p.api,
               p.well_id, (p.tract_id = %(t)s) AS surface_here, (p.bhl_tract_id = %(t)s) AS bottom_here
        FROM   permit p
        WHERE  p.tract_id = %(t)s OR p.bhl_tract_id = %(t)s
        ORDER  BY (p.state = 'permitted') DESC, coalesce(p.issued, p.pmt_issued) DESC NULLS LAST
        LIMIT  80""", {"t": tract_id})
    water = _safe_rows("""
        SELECT ref, source, use_class, use_detail, owner, depth_ft, depth_to_water_ft, water_level_date,
               completed, driller, tds, aquifer
        FROM   v_water_well WHERE tract_id = %s
        ORDER  BY completed DESC NULLS LAST
        LIMIT  200""", (tract_id,))
    water_by_use = _safe_rows("""
        SELECT coalesce(use_class, 'unknown') AS use_class, count(*) AS n
        FROM v_water_well WHERE tract_id = %s GROUP BY 1 ORDER BY 2 DESC""", (tract_id,))
    water_quality = _safe_one("""
        SELECT count(tds) AS samples, round(avg(tds)) AS tds_avg, round(min(tds)) AS tds_min, round(max(tds)) AS tds_max,
               round(avg(chloride)) AS chloride_avg, round(avg(last_depth_to_water)) AS depth_to_water_avg,
               max(last_level_date) AS last_level
        FROM gwdb_well WHERE tract_id = %s""", (tract_id,))
    held_elsewhere = _safe_rows("""
        SELECT DISTINCT coalesce(r.instrument_id::text, r.cite) AS lease, r.lease_date, r.lessee,
               w.api8, w.operator, w.lease_name, w.boe_12, w.last_prod, ot.abstract_label AS on_tract, 'read lease' AS basis
        FROM   hbp_lease_read r
        JOIN   lease_producing_well w ON w.lease_key = coalesce(r.instrument_id::text, r.cite) AND w.on_tract <> r.tract_id
        JOIN   survey_tract ot ON ot.id = w.on_tract
        WHERE  r.tract_id = %(t)s AND r.verdict = 'HELD_ELSEWHERE'
        UNION ALL
        SELECT o.lease_key, NULL, NULL, NULL, NULL, 'traded ' || o.trades || 'x, last ' || o.last_trade, NULL, NULL,
               o.producing_tracts, 'old lease traded since 2015'
        FROM   old_lease_hold o WHERE o.tract_id = %(t)s
        ORDER  BY 1 LIMIT 40""", {"t": tract_id})
    water_summary = _safe_one("SELECT * FROM tract_water_summary WHERE tract_id = %s", (tract_id,))
    return dict(tract=t, hbp=hbp, opportunity=opp, leases=leases, permits=permits, held_elsewhere=held_elsewhere,
                water_summary=water_summary,
                water=water, water_by_use=water_by_use, water_quality=water_quality, available=hbp is not None)


@router.get("/tract/{tract_id}/hbp")
def tract_hbp_endpoint(tract_id: int):
    return tract_hbp(tract_id)


@router.get("/tract/{tract_id}/pads")
def tract_pads(tract_id: int):
    """Drilling pads whose permitted laterals cross this tract (schema/036)."""
    return _safe_rows("""
        SELECT p.id, p.operators, array_to_string(p.leases, ', ') AS leases, p.permits, p.open_permits,
               p.drilled, p.first_issued, p.last_issued, p.last_spud, p.approx,
               x.well_equiv, x.share, s.abstract_label AS surface_tract, s.id AS surface_tract_id,
               ST_Y(p.geom) AS lat, ST_X(p.geom) AS lon,
               (SELECT string_agg(t.abstract_label || ' (' || y.well_equiv || ')', ', ' ORDER BY y.well_equiv DESC)
                  FROM permit_pad_tract y JOIN survey_tract t ON t.id = y.tract_id
                 WHERE y.pad_id = p.id AND y.tract_id <> %(t)s) AS other_tracts
        FROM   permit_pad_tract x JOIN permit_pad p ON p.id = x.pad_id
        LEFT   JOIN survey_tract s ON s.id = p.surface_tract_id
        WHERE  x.tract_id = %(t)s
        ORDER  BY (p.open_permits > 0) DESC, x.well_equiv DESC, p.last_issued DESC NULLS LAST
        LIMIT  60""", {"t": tract_id})


@router.get("/tract/{tract_id}/opportunity")
def tract_opportunity(tract_id: int):
    """Opportunity tab: score and its parts, county context, neighbours, pads (schema/034, 036)."""
    t = db.one("SELECT id, abstract_label, county_fips, acres FROM survey_tract WHERE id = %s", (tract_id,))
    if not t:
        raise HTTPException(404, "no such tract")
    opp = _safe_one("""
        SELECT o.score, o.availability, o.open_pts, o.activity_pts, o.rock_pts, o.hbp_band, o.leased_recently,
               o.permits_near_3y, o.neighbor_boe_ac, o.reasons, o.built_at,
               o.model, o.score_model, o.score_v2, o.avail_v3, o.watch_pts, o.title_adj, o.reasons_v3, o.avail_pts, o.value_pts, o.exec_pts, o.wellcond_pts, o.conf_adj, o.owners_eff, o.owner_src, o.dorm_pts, o.share_pts, o.recency_pts, o.pq_pts, o.n_wells, o.n_prod, o.n_plug, o.n_si, o.months_since, o.cess_days, o.has_si_clause, o.lease_ratio, o.score_v1,
               lr.roy_min, lr.roy_max, lr.roy_median, lr.roy_latest, lr.roy_latest_text, lr.roy_latest_cite, lr.leases_with_royalty, lr.from_live_leases,
               v.total_low AS val_low, v.total_mid AS val_mid, v.total_high AS val_high, v.pud_mid AS val_pud_mid, v.pdp_mid AS val_pdp_mid, v.pud_well_equiv, v.pud_first_prod_m, v.pdp_horiz_wells, v.pdp_vert_wells, v.nbr_avg_miles,
               (SELECT count(*) + 1 FROM tract_opportunity x WHERE x.county_fips = o.county_fips AND x.score > o.score) AS rank,
               (SELECT count(*) FROM tract_opportunity x WHERE x.county_fips = o.county_fips) AS of_n,
               (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY x.score) FROM tract_opportunity x WHERE x.county_fips = o.county_fips) AS county_median
        FROM tract_opportunity o LEFT JOIN tract_value v ON v.tract_id = o.tract_id
        LEFT JOIN tract_lease_royalty lr ON lr.tract_id = o.tract_id WHERE o.tract_id = %s""", (tract_id,))
    hist = _safe_rows("""
        SELECT least(score / 10, 9) * 10 AS bin, count(*) AS n FROM tract_opportunity
        WHERE county_fips = %s GROUP BY 1 ORDER BY 1""", (t["county_fips"],))
    hbp = _safe_one("""
        SELECT status, hold_strength, lease_read, wells_producing, horiz_producing, open_acres, boe_12, last_prod,
               covered_pct, term_until
        FROM hbp_tract WHERE tract_id = %s""", (tract_id,))
    neighbors = _safe_rows("""
        WITH me AS (SELECT ST_Centroid(geom)::geography AS c, geom FROM survey_tract WHERE id = %(t)s)
        SELECT n.id, n.abstract_label, n.section, n.block, round(n.acres) AS acres, o.score, av.status AS avail_status, round(tv.total_mid) AS val_mid, o.wellcond_pts, h.status, h.hold_strength,
               h.lease_read, h.wells_producing, h.horiz_producing, round(h.boe_12) AS boe_12, n.permits_open,
               round((ST_Distance(ST_Centroid(n.geom)::geography, me.c) / 1609.34)::numeric, 1) AS miles
        FROM me JOIN survey_tract n ON n.id <> %(t)s AND n.geom && ST_Expand(me.geom, 0.045) AND ST_DWithin(ST_Centroid(n.geom)::geography, me.c, 3300)
        LEFT JOIN tract_opportunity o ON o.tract_id = n.id
        LEFT JOIN tract_value tv ON tv.tract_id = n.id
        LEFT JOIN hbp_tract h ON h.tract_id = n.id
        LEFT JOIN tract_availability av ON av.tract_id = n.id
        WHERE n.acres >= 20
        ORDER BY miles, o.score DESC NULLS LAST LIMIT 24""", {"t": tract_id})
    pads_near = _safe_one("""
        WITH me AS (SELECT geom FROM survey_tract WHERE id = %s)
        SELECT count(*) AS pads, coalesce(sum(p.open_permits), 0) AS open_permits, coalesce(sum(p.permits), 0) AS permits
        FROM me JOIN permit_pad p ON ST_DWithin(p.geom::geography, me.geom::geography, 1609.34)""", (tract_id,))
    availability = _safe_one("""
        SELECT status, mineral_class, paths, round(open_share, 2) AS open_share, round(open_acres) AS open_acres, avail_pts,
               avail_reason, pooled, state_lease_active, pugh_leases, depth_leases, terminated_leases, holding_leases,
               term_until, record_holders, unleased_leads, title_issues, title_blocking, glo_refs, leases_read
        FROM tract_availability WHERE tract_id = %s""", (tract_id,))
    flags = _safe_rows("SELECT issue, severity, source FROM title_flag WHERE tract_id = %s ORDER BY severity, issue", (tract_id,))
    glo = _safe_rows("""
        SELECT g.layer, g.lease_type, g.lease_number, g.props->>'LEASE_STATUS' AS lease_status,
               g.props->>'ORIGINAL_LESSEE' AS lessee, g.props->>'LESSOR' AS lessor, g.props->>'PRIMARY_TERM_END_DATE' AS term_end,
               round((100 * ST_Area(ST_Intersection(ST_MakeValid(t.geom), g.geom)) / NULLIF(ST_Area(t.geom), 0))::numeric) AS pct
        FROM survey_tract t JOIN glo_state_feature g ON ST_Intersects(t.geom, g.geom)
        WHERE t.id = %s AND g.geom IS NOT NULL ORDER BY pct DESC LIMIT 12""", (tract_id,))
    return dict(tract=t, opportunity=opp, histogram=hist, hbp=hbp, neighbors=neighbors,
                pads=tract_pads(tract_id), pads_near=pads_near, availability=availability,
                title_flags=flags, glo_state=[x for x in glo if (x["pct"] or 0) >= 5])


@router.get("/ranking")
def ranking(county: str = None):
    """Every scored tract with the inputs behind its score, so the browser can re-weight and re-rank
    (Ranking page, weights calculator). c_* are 0-1 shares of each input; conf is -1..0 (adjustment / 9).
    Score v3 (schema/046): default weights avail 40, royalty 21, upside 7, open 7, owners 12, wells (lease at risk,
    held tracts only) 6, confidence 9 reproduce `score`, with title_adj added and a cap of 20 where nothing is available."""
    return _safe_rows("""
        WITH vp AS (
            SELECT tract_id,
                   percent_rank() OVER (PARTITION BY county_fips ORDER BY coalesce(total_mid, 0)) AS pr_tot,
                   percent_rank() OVER (PARTITION BY county_fips ORDER BY coalesce(pud_mid, 0))   AS pr_pud
            FROM   tract_value)
        SELECT o.tract_id AS id, t.abstract_label AS label, t.survey_name, t.block, t.section, round(t.acres) AS acres,
               o.county_fips, o.score, o.score_v1, o.score_v2,
               round((coalesce(o.avail_v3, 0) / 40.0)::numeric, 4) AS c_avail,
               round(coalesce(vp.pr_tot, 0)::numeric, 4)   AS c_royalty,
               round(coalesce(vp.pr_pud, 0)::numeric, 4)   AS c_upside,
               round((o.open_pts / 20.0)::numeric, 4)      AS c_open,
               round((o.exec_pts / 12.0)::numeric, 4)      AS c_owners,
               round((coalesce(o.watch_pts, 0) / 6.0)::numeric, 4) AS c_wells,
               coalesce(o.title_adj, 0) AS title_adj,
               a.status AS avail_status, a.paths AS avail_paths, round(a.open_share, 2) AS open_share, a.mineral_class,
               a.title_issues, a.title_blocking, a.unleased_leads, o.reasons_v3,
               round((o.conf_adj / 9.0)::numeric, 4)       AS conf,
               round(v.total_mid) AS val_mid, round(v.total_low) AS val_low, round(v.total_high) AS val_high,
               o.owners_eff, o.owner_src, o.n_wells, o.n_prod, o.n_plug, o.n_si, o.months_since,
               h.status AS hbp, h.hold_strength, h.lease_read, o.hbp_band, o.leased_recently, o.reasons
        FROM   tract_opportunity o
        JOIN   survey_tract t ON t.id = o.tract_id
        LEFT   JOIN vp ON vp.tract_id = o.tract_id
        LEFT   JOIN tract_value v ON v.tract_id = o.tract_id
        LEFT   JOIN hbp_tract h ON h.tract_id = o.tract_id
        LEFT   JOIN tract_availability a ON a.tract_id = o.tract_id
        WHERE  o.model = 'v2' AND (%(c)s::text IS NULL OR o.county_fips = %(c)s)
        ORDER  BY o.score DESC, t.acres DESC""", {"c": county})


@router.get("/tract/{tract_id}/water")
def tract_water(tract_id: int):
    """Water tab: summary, wells, lithology logs for a correlation chart, levels, disposal wells, records."""
    t = db.one("SELECT id, abstract_label, county_fips, acres, water_wells, water_wells_plugged FROM survey_tract WHERE id = %s", (tract_id,))
    if not t:
        raise HTTPException(404, "no such tract")
    summary = _safe_one("SELECT * FROM tract_water_summary WHERE tract_id = %s", (tract_id,))
    quality = _safe_one("""
        SELECT count(tds) AS samples, round(avg(tds)) AS tds_avg, round(min(tds)) AS tds_min, round(max(tds)) AS tds_max,
               round(avg(chloride)) AS chloride_avg, round(avg(sulfate)) AS sulfate_avg, round(avg(last_depth_to_water)) AS depth_to_water_avg
        FROM gwdb_well WHERE tract_id = %s""", (tract_id,))
    by_use = _safe_rows("""SELECT coalesce(use_class, 'unknown') AS use_class, count(*) AS n FROM v_water_well
                           WHERE tract_id = %s GROUP BY 1 ORDER BY 2 DESC""", (tract_id,))
    wells = _safe_rows("""
        SELECT v.ref, v.source, v.use_class, v.use_detail, v.owner, v.depth_ft, v.depth_to_water_ft, v.water_level_date,
               v.completed, v.driller, v.tds, v.aquifer, ST_Y(v.geom) AS lat, ST_X(v.geom) AS lon,
               (SELECT count(*) FROM water_lith l WHERE l.ref = v.ref) AS lith_n,
               (SELECT max(l.bot_ft) FROM water_lith l WHERE l.ref = v.ref) AS log_depth,
               (SELECT string_agg(DISTINCT s.quality, ',') FROM water_strata s WHERE s.ref = v.ref) AS water_q
        FROM v_water_well v WHERE v.tract_id = %s
        ORDER BY v.completed DESC NULLS LAST LIMIT 200""", (tract_id,))
    # logs for the correlation chart: the deepest, most detailed logs on the tract (max 12), shallow first
    pick = sorted([w for w in wells if w["lith_n"]], key=lambda w: (-(w["lith_n"] or 0), -(w["log_depth"] or 0)))[:12]
    logs = []
    for w in sorted(pick, key=lambda w: (w["lon"] or 0)):
        logs.append(dict(ref=w["ref"], use_class=w["use_class"], completed=w["completed"], depth_ft=w["depth_ft"],
                         lithology=_safe_rows("SELECT top_ft, bot_ft, descr, rock FROM water_lith WHERE ref = %s ORDER BY top_ft, bot_ft", (w["ref"],)),
                         strata=_safe_rows("SELECT top_ft, bot_ft, water_type, quality FROM water_strata WHERE ref = %s ORDER BY top_ft", (w["ref"],))))
    levels = _safe_rows("""
        WITH g AS (SELECT state_well_no FROM gwdb_well WHERE tract_id = %(t)s
                   UNION
                   SELECT gw.state_well_no FROM gwdb_well gw, survey_tract st
                   WHERE st.id = %(t)s AND NOT EXISTS (SELECT 1 FROM gwdb_well x WHERE x.tract_id = %(t)s)
                     AND gw.geom && ST_Expand(st.geom, 0.05) AND ST_DWithin(gw.geom::geography, st.geom::geography, 4828))
        SELECT l.state_well_no, l.measured, l.depth_lsd FROM gwdb_level l JOIN g USING (state_well_no)
        WHERE l.depth_lsd IS NOT NULL AND l.measured >= '1970-01-01' ORDER BY l.state_well_no, l.measured""", {"t": tract_id})
    disposal = _safe_rows("""
        SELECT w.id, w.api8, w.operator, w.lease_name, w.well_number, left(w.completion::text, 10) AS completed, w.total_depth, w.plug_date
        FROM well w WHERE w.tract_id = %s AND (w.lease_name ~* '\m(SWD|DISPOSAL|INJECTION|WDW)\M')
        ORDER BY w.completion DESC NULLS LAST""", (tract_id,))
    records = _safe_rows("""
        SELECT DISTINCT i.id, i.series, i.volume, i.page, i.inst_type, i.inst_type_raw, i.recorded_date, i.description
        FROM instrument i JOIN instrument_legal l ON l.instrument_id = i.id
        WHERE l.tract_id = %s AND (i.inst_type_raw ~* '(WATER|SWD|DISP|SALT ?W|INJECT)' OR i.description ~* '(WATER|SWD|DISPOSAL|SALT ?WATER|INJECTION)')
        ORDER BY i.recorded_date DESC LIMIT 40""", (tract_id,))
    return dict(tract=t, summary=summary, quality=quality, by_use=by_use, wells=wells, logs=logs,
                levels=levels, disposal=disposal, records=records)


@router.get("/pad/{pad_id}")
def drilling_pad(pad_id: int):
    r = db.one("""SELECT p.id, p.county_fips, p.operators, p.leases, p.permits, p.open_permits, p.drilled,
                         p.first_issued, p.last_issued, p.last_spud, p.approx, ST_Y(p.geom) AS lat, ST_X(p.geom) AS lon,
                         c.name AS county_name, s.abstract_label AS surface_tract, s.id AS surface_tract_id
                  FROM permit_pad p LEFT JOIN county c ON c.fips = p.county_fips
                  LEFT JOIN survey_tract s ON s.id = p.surface_tract_id WHERE p.id = %s""", (pad_id,))
    if not r:
        raise HTTPException(404, "no such pad")
    r["permits_list"] = db.rows("""
        SELECT q.permit_no, q.lease_name, q.well_no, q.state, coalesce(q.issued, q.pmt_issued) AS issued,
               q.spud, q.total_depth, q.api, m.placed
        FROM permit_pad_member m JOIN permit q USING (permit_no)
        WHERE m.pad_id = %s ORDER BY q.lease_name, q.well_no""", (pad_id,))
    r["tracts"] = db.rows("""
        SELECT t.id, t.abstract_label, t.section, t.block, x.well_equiv, x.share
        FROM permit_pad_tract x JOIN survey_tract t ON t.id = x.tract_id
        WHERE x.pad_id = %s ORDER BY x.well_equiv DESC""", (pad_id,))
    return r


@router.get("/water/{ref}")
def water_well(ref: str):
    src, _, key = ref.strip().partition(" ")
    if src.upper() == "SDR":
        r = db.one("""SELECT 'SDR ' || tracking_no AS ref, 'Driller report (TWDB SDR)' AS source, w.*,
                             ST_Y(w.geom) AS lat, ST_X(w.geom) AS lon, c.name AS county_name, t.abstract_label
                      FROM sdr_well w LEFT JOIN county c ON c.fips = w.county_fips
                      LEFT JOIN survey_tract t ON t.id = w.tract_id
                      WHERE tracking_no = %s""", (key,))
    elif src.upper() == "GWDB":
        r = db.one("""SELECT 'GWDB ' || state_well_no AS ref, 'State groundwater database (TWDB)' AS source, w.*,
                             ST_Y(w.geom) AS lat, ST_X(w.geom) AS lon, c.name AS county_name, t.abstract_label
                      FROM gwdb_well w LEFT JOIN county c ON c.fips = w.county_fips
                      LEFT JOIN survey_tract t ON t.id = w.tract_id
                      WHERE state_well_no = %s""", (key,))
        if r:
            r["levels_recent"] = db.rows("""SELECT measured, depth_lsd, water_elev FROM gwdb_level
                                            WHERE state_well_no = %s AND depth_lsd IS NOT NULL
                                            ORDER BY measured DESC NULLS LAST LIMIT 24""", (key,))
    else:
        raise HTTPException(400, "ref is 'SDR <tracking no>' or 'GWDB <state well no>'")
    if not r:
        raise HTTPException(404, "no such water well")
    r.pop("geom", None)
    key_ref = "%s %s" % (src.upper(), key)
    r["lithology"] = _safe_rows("SELECT top_ft, bot_ft, descr, rock, aquifer FROM water_lith WHERE ref = %s ORDER BY top_ft, bot_ft", (key_ref,))
    r["strata"] = _safe_rows("SELECT top_ft, bot_ft, water_type, quality FROM water_strata WHERE ref = %s ORDER BY top_ft", (key_ref,))
    return r


@router.get("/permit/{permit_no}")
def drilling_permit(permit_no: str):
    r = db.one("""SELECT p.*, ST_Y(p.geom) AS lat, ST_X(p.geom) AS lon, c.name AS county_name,
                         t.abstract_label, b.abstract_label AS bhl_abstract
                  FROM permit p LEFT JOIN county c ON c.fips = p.county_fips
                  LEFT JOIN survey_tract t ON t.id = p.tract_id
                  LEFT JOIN survey_tract b ON b.id = p.bhl_tract_id
                  WHERE p.permit_no = %s""", (permit_no,))
    if not r:
        raise HTTPException(404, "no such permit")
    r.pop("geom", None); r.pop("bhl_geom", None)
    r["fields"] = db.rows("SELECT field_no FROM permit_field WHERE permit_no = %s", (permit_no,))
    return r


# ---------------------------------------------------------------- pay zones & depth rights (schema/039)
PZ_COLUMN = [  # name, group (vertical perf zones), top source(s), offset from Wolfcamp top when no top
    ("San Andres", "SAN ANDRES", ["SAN ANDRES"], None),
    ("Clearfork", "CLEARFORK", ["CLEARFORK"], None),
    ("Upper Spraberry", "SPRABERRY", ["SPRABERRY UPPER", "SPRABERRY"], None),
    ("Middle Spraberry", "SPRABERRY", ["SPRABERRY MIDDLE"], -1057),
    ("Jo Mill", "SPRABERRY", ["JO MILL"], -693),
    ("Lower Spraberry", "SPRABERRY", ["SPRABERRY LOWER"], -358),
    ("Dean", "DEAN", ["DEAN"], -200),
    ("Wolfcamp A", "WOLFCAMP", ["WOLFCAMP"], 0),
    ("Wolfcamp B", "WOLFCAMP", [], 250),
    ("Wolfcamp C", "WOLFCAMP", [], 600),
    ("Wolfcamp D / Cline", "PENNSYLVANIAN", ["CLINE"], 1100),
    ("Strawn", "STRAWN", ["STRAWN"], None),
    ("Atoka", "ATOKA", ["ATOKA"], None),
    ("Mississippian / Barnett", "MISSISSIPPIAN", ["MISSISSIPPIAN", "BARNETT"], None),
    ("Woodford", "WOODFORD", ["WOODFORD"], None),
    ("Devonian / Silurian", "DEVONIAN", ["DEVONIAN", "SILURIAN"], None),
    ("Fusselman / Montoya", "FUSSELMAN", ["FUSSELMAN", "MONTOYA"], None),
    ("Ellenburger", "ELLENBURGER", ["ELLENBURGER"], None),
]
PZ_BENCH = {"UPPER SPRABERRY": "Upper Spraberry", "MIDDLE SPRABERRY": "Middle Spraberry", "JO MILL": "Jo Mill",
            "LOWER SPRABERRY": "Lower Spraberry", "DEAN": "Dean", "WOLFCAMP A": "Wolfcamp A", "WOLFCAMP B": "Wolfcamp B",
            "WOLFCAMP C": "Wolfcamp C", "WOLFCAMP D / CLINE": "Wolfcamp D / Cline"}
PZ_GROUP_ALIAS = {"PENNSYLVANIAN": ["Wolfcamp D / Cline"], "BARNETT": ["Mississippian / Barnett"], "SILURIAN": ["Devonian / Silurian"],
                  "MONTOYA": ["Fusselman / Montoya"], "CLINE": ["Wolfcamp D / Cline"]}


def _pz_tops(tract_id):
    """Formation tops for the column: median of W-2 tops on wells within ~2 miles, else the county median."""
    local = _safe_rows("""
        WITH me AS (SELECT geom, county_fips FROM survey_tract WHERE id = %s)
        SELECT t.formation, percentile_cont(0.5) WITHIN GROUP (ORDER BY t.depth) AS d, count(*) AS n
        FROM me JOIN well w ON w.geom && ST_Expand(me.geom, 0.035) AND ST_DWithin(w.geom::geography, me.geom::geography, 3219)
        JOIN wb_top t ON t.api8 = w.api8 GROUP BY 1""", (tract_id,))
    county = _safe_rows("""
        SELECT t.formation, percentile_cont(0.5) WITHIN GROUP (ORDER BY t.depth) AS d
        FROM wb_top t JOIN well w ON w.api8 = t.api8
        WHERE w.county_fips = (SELECT county_fips FROM survey_tract WHERE id = %s) GROUP BY 1""", (tract_id,))
    loc = {r["formation"]: float(r["d"]) for r in local if r["n"] >= 2}
    cty = {r["formation"]: float(r["d"]) for r in county}
    return loc, cty


def _pz_column(loc, cty):
    def top_of(srcs):
        for s in srcs:
            if s in loc: return loc[s], "local"
        for s in srcs:
            if s in cty: return cty[s], "county"
        return None, None
    wc, wc_src = top_of(["WOLFCAMP"])
    col, prev = [], None
    for name, group, srcs, off in PZ_COLUMN:
        d, src = top_of(srcs) if srcs else (None, None)
        if name in ("Middle Spraberry", "Jo Mill", "Lower Spraberry") and src != "local" and wc is not None:
            d, src = wc + off, "offset from Wolfcamp top"
        if d is None and off is not None and wc is not None:
            d, src = wc + off, "offset from Wolfcamp top"
        if d is None:
            continue
        if prev is not None and d <= prev + 40:   # keep the column in stratigraphic order
            d, src = prev + 150, (src or "") + " (re-ordered)"
        col.append(dict(name=name, group=group, top=round(d), source=src))
        prev = d
    for i, c in enumerate(col):
        c["base"] = col[i + 1]["top"] if i + 1 < len(col) else c["top"] + 600
    return col


def _pz_place(col, w):
    """Which intervals a well produces from: its bench (horizontal), else its landing depth, else its perforations."""
    names = []
    if w.get("horizontal"):
        b = PZ_BENCH.get((w.get("bench") or "").upper())
        if b: return [b], "bench"
        td = w.get("pz_td") or w.get("td")
        if td and str(w.get("td_is_tvd") or "") != "0":
            for c in col:
                if c["top"] <= float(td) < c["base"]: return [c["name"]], "landing depth"
        lz = (w.get("landing_zone") or "").upper()
        for c in col:
            if lz and (c["group"] == lz or c["name"].upper() == lz): return [c["name"]], "landing zone"
        return [], None
    pt, pb = w.get("perf_top"), w.get("perf_base")
    if pt and pb and float(pb) > float(pt):
        names = [c["name"] for c in col if c["top"] < float(pb) and c["base"] > float(pt)]
        if names: return names, "perforations"
    for z in (w.get("perf_zones") or "").upper().split(";"):
        z = z.strip()
        if not z: continue
        names += PZ_GROUP_ALIAS.get(z, [c["name"] for c in col if c["group"] == z])
    return sorted(set(names), key=lambda n: [c["name"] for c in col].index(n) if n in [c["name"] for c in col] else 99), ("perf zones" if names else None)


PZ_WELL_SQL = """
    SELECT DISTINCT ON (w.id, vt.tract_id) vt.tract_id, w.id, w.api8, w.operator, w.lease_name, w.well_number, w.horizontal,
           w.total_depth AS td, w.producing, (w.plug_date IS NOT NULL) AS plugged, left(w.completion::text, 10) AS completed,
           w.prod_boe_12, vt.share, vt.how,
           p.bench, p.landing_zone, p.perf_top, p.perf_base, p.perf_zones, p.td AS pz_td, p.td_is_tvd, p.lateral_len
    FROM v_well_tract vt JOIN well w ON w.id = vt.well_id
    LEFT JOIN pz_well p ON p.api8 = w.api8
    WHERE vt.tract_id = ANY(%s) AND (vt.share >= 0.02 OR vt.how = 'surface')
    ORDER BY w.id, vt.tract_id"""


@router.get("/tract/{tract_id}/payzones")
def tract_payzones(tract_id: int):
    t = db.one("SELECT id, abstract_label, county_fips, acres FROM survey_tract WHERE id = %s", (tract_id,))
    if not t:
        raise HTTPException(404, "no such tract")
    loc, cty = _pz_tops(tract_id)
    col = _pz_column(loc, cty)
    names = [c["name"] for c in col]
    nbr = _safe_rows("""
        WITH me AS (SELECT geom FROM survey_tract WHERE id = %s)
        SELECT n.id, n.abstract_label FROM me JOIN survey_tract n ON n.geom && ST_Expand(me.geom, 0.04)
        AND ST_DWithin(ST_Centroid(n.geom)::geography, ST_Centroid(me.geom)::geography, 3300) AND n.id <> %s AND n.acres >= 20""", (tract_id, tract_id))
    ids = [tract_id] + [n["id"] for n in nbr]
    rows = _safe_rows(PZ_WELL_SQL, (ids,))
    here = [r for r in rows if r["tract_id"] == tract_id]
    # per interval: status here and on offsets
    stat = {n: dict(h_active=0, h_any=0, v_active=0, v_any=0, lat_ft=0, ops=set(), offsets=set(), offset_h=set()) for n in names}
    deepest_td, deepest_active = 0, 0
    wells = []
    for r in rows:
        zs, how = _pz_place(col, r)
        mine = r["tract_id"] == tract_id
        for z in zs:
            if z not in stat: continue
            s = stat[z]
            if mine:
                key = "h" if r["horizontal"] else "v"
                s[key + "_any"] += 1
                if r["producing"]: s[key + "_active"] += 1; s["ops"].add(r["operator"] or "")
                if r["horizontal"] and r.get("lateral_len"): s["lat_ft"] += float(r["lateral_len"]) * float(r["share"] or 1)
            elif r["producing"] or (r["completed"] and not r["plugged"]):
                s["offsets"].add(r["tract_id"])
                if r["horizontal"]: s["offset_h"].add(r["tract_id"])
        planned = not r["completed"] and not r["plugged"] and not r["producing"]
        if mine and planned:
            wells.append(dict(api8=r["api8"], operator=r["operator"], lease=r["lease_name"], well_no=r["well_number"],
                              horizontal=r["horizontal"], producing=False, plugged=False, planned=True, completed=None,
                              td=r["td"], share=r["share"], zones=[], placed_by="permit", boe12=None))
            continue
        if mine:
            td = float(r["td"] or 0) if not r["horizontal"] else float(r["pz_td"] or r["td"] or 0)
            deepest_td = max(deepest_td, td if not r["horizontal"] or str(r.get("td_is_tvd") or "") != "0" else 0)
            if r["producing"] and zs:
                deepest_active = max(deepest_active, max(c["base"] for c in col if c["name"] in zs))
            wells.append(dict(api8=r["api8"], operator=r["operator"], lease=r["lease_name"], well_no=r["well_number"],
                              horizontal=r["horizontal"], producing=r["producing"], plugged=r["plugged"], completed=r["completed"],
                              td=r["td"], share=r["share"], zones=zs, placed_by=how, boe12=r["prod_boe_12"], planned=False,
                              td_basis=("TVD" if not r["horizontal"] else {"1": "TVD", "0": "MD"}.get(str(r.get("td_is_tvd") or ""), "MD?"))))
    leases = _safe_rows("""
        SELECT r.cite, r.instrument_id, r.lease_date, r.lessors, r.lessee, r.lands, r.verdict, r.verdict_basis, r.depth_clause, r.pugh_clause,
               r.term_end, coalesce(lt.depth_terms, p.depth_terms) AS depth_terms, lt.granted_depths, lt.royalty,
               coalesce(i.series, p.series) AS series, coalesce(i.volume, p.vol::text) AS volume, coalesce(i.page, p.page::text) AS page,
               lr.roy_main, lr.roy_min, lr.roy_max, lr.roy_note, lr.grant_top_ft, lr.grant_bottom_ft, lr.grant_top_fm, lr.grant_bottom_fm,
               lr.grant_quote, lr.sev_ref, lr.sev_base, lr.sev_strat, lr.sev_offset_ft, lr.sev_offset_stated, lr.sev_quote,
               lr.sev_source, lr.sev_conf, lr.depth_status, r.term_end_max, lr.sev_trigger, lr.sev_trigger_years, lr.sev_trigger_quote,
               lr.cd_clause, lr.cd_days, lr.ops_clause, lr.ops_days, lr.shut_in, lr.cess_days, lr.rule_ids, lr.rule_version
        FROM hbp_lease_read r LEFT JOIN lease_terms lt ON lt.instrument_id = r.instrument_id
        LEFT JOIN lease_rule lr ON lr.instrument_id = r.instrument_id
        LEFT JOIN pre93_lease p ON p.cite = r.cite LEFT JOIN instrument i ON i.id = r.instrument_id
        WHERE r.tract_id = %s ORDER BY r.lease_date DESC NULLS LAST LIMIT 30""", (tract_id,))
    # Depth limits come from each lease's own clause (lease_rule, schema/060), a reviewer's reading where one was
    # entered (lease_depth_override, schema/065), and take effect only when the clause says (depth_api).
    elev, elev_code, elev_n = depth_api.tract_elevation([r["api8"] for r in here if r.get("api8")])
    depth_lines, retained, exceptions = depth_api.lease_depth_lines(tract_id, col, here, leases, _pz_place, elev)
    live = [L for L in leases if (L.get("verdict") or "") not in depth_api.DEAD]
    depth_limited = [L for L in live if L.get("line_ft") and L.get("timing") == "in_effect"]
    perf = [float(r["perf_base"]) for r in here if r.get("producing") and not r.get("horizontal") and r.get("perf_base")]
    perf += [float(r["pz_td"]) for r in here if r.get("producing") and r.get("horizontal") and r.get("pz_td") and str(r.get("td_is_tvd") or "") == "1"]
    deepest_perf = max(perf) if perf else None
    out = []
    for c in col:
        s = stat[c["name"]]
        if s["h_active"]: status = "horizontal"
        elif s["v_active"]: status = "vertical"
        elif s["h_any"] or s["v_any"]: status = "past"
        elif deepest_td and deepest_td >= c["top"]: status = "penetrated"
        else: status = "untested"
        offs, offh = len(s["offsets"]), len(s["offset_h"])
        flag = None
        if status in ("vertical", "past", "penetrated", "untested") and offh >= 2: flag = "Offset horizontals produce it, none here"
        elif status == "vertical": flag = "Verticals only: horizontal upside"
        elif status == "penetrated" and offs >= 1: flag = "Drilled through here, produces on offsets"
        elif status == "untested" and offs == 0: flag = "Untested in the area"
        not_covered = sorted({x for e in depth_lines if e.get("kind") == "granted" and e.get("in_effect") and c["top"] >= e["ft"] for x in e["leases"]})
        released = bool(retained and c["top"] >= retained)
        partly = bool(retained and c["top"] < retained < c["base"])
        depth_rights = "released" if released else "partly" if partly else ("held" if retained else None)
        if released and flag is None: flag = "Below the depth-clause line"
        if partly and flag is None: flag = f"Crosses the depth limit: {round(retained - c['top']):,} ft held, {round(c['base'] - retained):,} ft released"
        out.append(dict(c, status=status, h_active=s["h_active"], v_active=s["v_active"], wells_any=s["h_any"] + s["v_any"],
                        lateral_ft=round(s["lat_ft"]), operators=sorted(o for o in s["ops"] if o), offsets=offs, offset_h=offh,
                        released=released, partly=partly, depth_rights=depth_rights, not_covered=not_covered,
                        held_ft=(round(retained - c["top"]) if partly else None), released_ft=(round(c["base"] - retained) if partly else None),
                        top_ss=(round(elev - c["top"]) if elev else None), base_ss=(round(elev - c["base"]) if elev else None), flag=flag))
    ops = {}
    for w in wells:
        o = ops.setdefault(w["operator"] or "Unknown", dict(operator=w["operator"] or "Unknown", active=0, wells=0, horizontals=0, planned=0, zones=set(), deepest_td=0, boe12=0))
        if w.get("planned"):
            o["planned"] += 1; continue
        o["wells"] += 1
        if w["producing"]: o["active"] += 1; o["boe12"] += float(w["boe12"] or 0)
        if w["horizontal"]: o["horizontals"] += 1
        o["zones"].update(w["zones"]); o["deepest_td"] = max(o["deepest_td"], float(w["td"] or 0))
    operators = sorted([dict(o, zones=[n for n in names if n in o["zones"]], deepest_td=round(o["deepest_td"]), boe12=round(o["boe12"])) for o in ops.values()],
                       key=lambda o: (-o["active"], -o["wells"]))
    return dict(tract=t, column=out, wells=wells, operators=operators, leases=leases, deepest_td=round(deepest_td),
                deepest_active_base=round(deepest_active) if deepest_active else None, retained_depth=retained,
                depth_limited_leases=len(depth_limited), depth_limited_lands=[L.get("lands") for L in depth_limited], offsets=len(nbr),
                depth_lines=depth_lines, deepest_perf=round(deepest_perf) if deepest_perf else None,
                unparsed_depth_leases=sum(1 for L in live if L.get("depth_clause") and not L.get("line_ft")),
                exceptions=exceptions, pending_lines=sum(1 for e in depth_lines if not e["in_effect"]),
                datum=dict(depth="TVD below the surface", elevation=elev, elevation_code=elev_code, wells_with_elevation=elev_n,
                           note="Formation tops are operators' W-2 tops (vertical wells, so about TVD). Lease clauses measure below the surface. "
                                "Subsea = elevation minus depth, using the median reported elevation of this tract's wells (" + (elev_code or "datum unknown") + ")."),
                planned=sum(1 for w in wells if w.get("planned")), tops_local=sorted(loc.keys()))


# >>> tract-permits: drilling permits for the tract Overview (Mineral Desk)
@router.get("/tract/{tract_id}/permits")
def tract_permits(tract_id: int):
    if not _safe_one("SELECT 1 AS ok FROM survey_tract WHERE id = %s", (tract_id,)):
        raise HTTPException(404, "no such tract")
    summary = _safe_one("""
        SELECT count(*) FILTER (WHERE p.st = 'permitted') AS open,
               count(*) FILTER (WHERE coalesce(p.issued, p.pmt_issued) >= current_date - interval '3 years') AS last_3y,
               count(*) AS total,
               count(*) FILTER (WHERE p.st = 'drilled') AS drilled,
               count(*) FILTER (WHERE p.st = 'expired') AS expired,
               count(*) FILTER (WHERE p.horizontal = 'Y') AS horizontal,
               max(coalesce(p.issued, p.pmt_issued)) AS last_issued,
               count(DISTINCT p.operator_name) FILTER (WHERE p.st = 'permitted') AS open_operators
        FROM   (SELECT q.*, (CASE WHEN q.state = 'permitted' AND coalesce(q.expired, coalesce(q.issued, q.pmt_issued) + interval '2 years') < current_date THEN 'expired' ELSE q.state END) AS st FROM permit q
                WHERE q.tract_id = %(t)s OR q.bhl_tract_id = %(t)s) p""", {"t": tract_id}) or {}
    permits = _safe_rows("""
        SELECT p.permit_no, (CASE WHEN p.state = 'permitted' AND coalesce(p.expired, coalesce(p.issued, p.pmt_issued) + interval '2 years') < current_date THEN 'expired' ELSE p.state END) AS state, coalesce(p.issued, p.pmt_issued) AS issued, p.expired, p.spud,
               p.operator_name, p.lease_name, p.well_no, p.total_depth, p.horizontal, p.type_app, p.api,
               p.well_id, (p.tract_id = %(t)s) AS surface_here, (p.bhl_tract_id = %(t)s) AS bottom_here,
               CASE WHEN (CASE WHEN p.state = 'permitted' AND coalesce(p.expired, coalesce(p.issued, p.pmt_issued) + interval '2 years') < current_date THEN 'expired' ELSE p.state END) = 'permitted' THEN coalesce(p.expired, (coalesce(p.issued, p.pmt_issued) + interval '2 years')::date) END AS expires
        FROM   permit p
        WHERE  p.tract_id = %(t)s OR p.bhl_tract_id = %(t)s
        ORDER  BY ((CASE WHEN p.state = 'permitted' AND coalesce(p.expired, coalesce(p.issued, p.pmt_issued) + interval '2 years') < current_date THEN 'expired' ELSE p.state END) = 'permitted') DESC, coalesce(p.issued, p.pmt_issued) DESC NULLS LAST
        LIMIT  200""", {"t": tract_id})
    pending = _safe_rows("""
        SELECT doc_no, status_no, lease_name, well_no, operator_name, horizontal, total_depth,
               filing_purpose, submitted, first_seen::date AS first_seen
        FROM   permit_pending WHERE tract_id = %s
        ORDER  BY 10 DESC NULLS LAST LIMIT 40""", (tract_id,))
    data_through = _safe_one("SELECT max(coalesce(issued, pmt_issued)) AS d FROM permit", ())
    return dict(summary=summary, permits=permits, pending=pending,
                data_through=(data_through or {}).get("d"))
# <<< tract-permits
