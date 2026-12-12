"""Water Desk (Nov 2026): water across a county, tract by tract. Statewide: TWDB driller reports (SDR) and the
state groundwater database (GWDB) are loaded for every Texas county.

    GET /api/app/water-desk/counties            every county with water-well counts (cached)
    GET /api/app/water-desk?county=48317&sort=wells&q=&limit=200
    GET /api/app/water-desk.csv?county=48317&sort=wells

Depths are feet below the surface, as the driller or the state recorded them. A screen for where to look, not a
hydrology study.
"""
import csv, io, time

from fastapi import APIRouter, Response

import db

router = APIRouter(prefix="/api/app")
SORTS = {"wells": "wells DESC NULLS LAST", "fresh_shallow": "fresh_top_ft ASC NULLS LAST, fresh_wells DESC",
         "fresh_deep": "fresh_bottom_max DESC NULLS LAST", "tds": "tds_avg ASC NULLS LAST",
         "oilfield": "oilfield DESC NULLS LAST, wells DESC", "disposal": "disposal DESC NULLS LAST, wells DESC",
         "dtw": "dtw_avg ASC NULLS LAST"}
_CACHE = {}


@router.get("/water-desk/counties")
def counties():
    c = _CACHE.get("counties")
    if c and time.time() - c[0] < 6 * 3600:
        return c[1]
    rows = db.rows("""SELECT c.fips AS county_fips, c.name, sum(t.water_wells) AS wells, count(*) AS tracts
                      FROM county c JOIN survey_tract t ON t.county_fips = c.fips GROUP BY 1, 2 ORDER BY 2""")
    _CACHE["counties"] = (time.time(), rows)
    return rows


def _rows(county, sort, q, limit):
    order = SORTS.get(sort, SORTS["wells"])
    return db.rows("""
        WITH t AS (SELECT id, abstract_label, survey_name, block, section, acres, water_wells, water_wells_plugged
                   FROM survey_tract WHERE county_fips = %(c)s AND (%(q)s::text IS NULL OR abstract_label ILIKE %(qq)s OR survey_name ILIKE %(qq)s)),
        w AS (SELECT v.tract_id, count(*) AS n,
                     count(*) FILTER (WHERE v.use_class ~ 'industrial|oilfield') AS oilfield,
                     count(*) FILTER (WHERE v.use_class IN ('domestic', 'public supply')) AS domestic,
                     count(*) FILTER (WHERE v.use_class IN ('irrigation', 'livestock', 'stock')) AS ag,
                     round(avg(v.tds)) AS tds_avg, round(avg(v.depth_to_water_ft)) AS dtw_avg,
                     round(percentile_cont(0.5) WITHIN GROUP (ORDER BY v.depth_ft)) AS depth_med,
                     max(v.completed) AS last_completed
              FROM v_water_well v JOIN t ON t.id = v.tract_id GROUP BY 1),
        d AS (SELECT w.tract_id, count(*) AS disposal FROM well w JOIN t ON t.id = w.tract_id
              WHERE w.lease_name ~* '\\m(SWD|DISPOSAL|INJECTION|WDW)\\M' GROUP BY 1)
        SELECT t.id AS tract_id, t.abstract_label, t.survey_name, t.block, t.section, t.acres,
               coalesce(w.n, t.water_wells, 0) AS wells, t.water_wells_plugged AS plugged,
               w.oilfield, w.domestic, w.ag, w.tds_avg, w.dtw_avg, w.depth_med, w.last_completed,
               s.logged, s.fresh_wells, s.fresh_top_ft, s.fresh_bottom_ft, s.fresh_bottom_max, s.salty_top_ft, s.main_rock_300ft,
               coalesce(d.disposal, 0) AS disposal
        FROM t LEFT JOIN w ON w.tract_id = t.id LEFT JOIN tract_water_summary s ON s.tract_id = t.id LEFT JOIN d ON d.tract_id = t.id
        WHERE coalesce(w.n, t.water_wells, 0) > 0 OR s.tract_id IS NOT NULL OR d.disposal > 0
        ORDER BY """ + order + ", t.abstract_label LIMIT %(lim)s",
        {"c": county, "q": q or None, "qq": "%" + (q or "").strip() + "%", "lim": limit})


@router.get("/water-desk")
def water_desk(county: str = "48317", sort: str = "wells", q: str = None, limit: int = 300):
    rows = _rows(county, sort, q, min(limit, 5000))
    s = db.one("""SELECT c.name, (SELECT count(*) FROM v_water_well v WHERE v.county_fips = %(c)s) AS wells,
                         (SELECT count(*) FROM v_water_well v WHERE v.county_fips = %(c)s AND v.use_class ~ 'industrial|oilfield') AS oilfield,
                         (SELECT round(avg(v.tds)) FROM v_water_well v WHERE v.county_fips = %(c)s) AS tds_avg,
                         (SELECT round(percentile_cont(0.5) WITHIN GROUP (ORDER BY v.depth_to_water_ft)) FROM v_water_well v WHERE v.county_fips = %(c)s) AS dtw_med,
                         (SELECT count(*) FROM tract_water_summary x JOIN survey_tract t ON t.id = x.tract_id WHERE t.county_fips = %(c)s AND x.fresh_wells > 0) AS fresh_tracts,
                         (SELECT round(percentile_cont(0.5) WITHIN GROUP (ORDER BY x.fresh_bottom_max)) FROM tract_water_summary x JOIN survey_tract t ON t.id = x.tract_id WHERE t.county_fips = %(c)s) AS fresh_bottom_med
                  FROM county c WHERE c.fips = %(c)s""", {"c": county})
    return {"county": county, "summary": s, "rows": rows,
            "note": "Water wells from TWDB driller reports and the state groundwater database. A screen, not a hydrology study."}


@router.get("/water-desk.csv")
def water_desk_csv(county: str = "48317", sort: str = "wells", q: str = None):
    rows = _rows(county, sort, q, 20000)
    buf = io.StringIO(); w = csv.writer(buf)
    cols = ["abstract_label", "survey_name", "block", "section", "acres", "wells", "plugged", "oilfield", "domestic", "ag",
            "fresh_wells", "fresh_top_ft", "fresh_bottom_ft", "fresh_bottom_max", "salty_top_ft", "main_rock_300ft",
            "tds_avg", "dtw_avg", "depth_med", "disposal", "last_completed", "tract_id"]
    w.writerow(["Abstract", "Survey", "Block", "Section", "Acres", "Water wells", "Plugged", "Oilfield / industrial", "Domestic / public",
                "Irrigation / livestock", "Wells logging fresh water", "Fresh water top (ft)", "Fresh water bottom (ft)", "Deepest fresh (ft)",
                "Brackish or salty from (ft)", "Main rock, top 300 ft", "TDS avg (mg/L)", "Depth to water avg (ft)", "Median well depth (ft)",
                "Disposal wells", "Last water well completed", "Tract id"])
    for r in rows:
        w.writerow([r[c] if r[c] is not None else "" for c in cols])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="water_desk_%s.csv"' % county})
