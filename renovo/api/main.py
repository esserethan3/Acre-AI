"""
Permian mineral platform -- HTTP API.

    uvicorn api.main:app --reload --port 8000        (from the db/ folder)

Endpoints
    GET  /api/counties                     loaded-county register
    GET  /api/owners?q=                    owner search, ACROSS counties
    GET  /api/owners/{name_norm}           one owner's full position
    GET  /api/tracts?county=&district=&sort=  the listing under the map
    GET  /api/tract/{id}                   tract detail: owners, leases, value
    GET  /api/well/{id}                    well card incl. surface owner
    GET  /api/parcel/{id}                  parcel card
    GET  /api/export/owners.csv?...        CSV of a search result
    GET  /api/tract/{id}/documents         clerk instruments on a tract   (api/clerk_api.py)
    GET  /api/parcel/{id}/documents        clerk instruments under a parcel
    GET  /api/instrument/{id}[/document.pdf]  instrument detail, recorded pages
    GET  /api/records/search?q=            party names in the clerk index
    /api/app/...                           subscriber app (api/subscriber_api.py), served at /app/
    GET  /api/app/tract/{id}/hbp           HBP, lease terms, opportunity, permits, water (api/hbp_api.py)
    GET  /api/app/water/{ref}              water well card ("SDR n" / "GWDB n")
    GET  /api/app/permit/{no}              drilling permit card
    GET  /tiles/{layer}/{z}/{x}/{y}.pbf    vector tiles from PostGIS
                                           (county state tract parcel well lateral water permit opp)
    GET  /healthz                          readiness, with PostGIS version
"""
import io, csv, os, sys

# uvicorn is normally started from the db folder, which puts db/ on sys.path but
# not db/api/. Add this file's own directory so the sibling modules import the
# same way regardless of where the server was launched from.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

import db
import tiles as T
import clerk_api
import subscriber_api
import hbp_api
import title_api
import depth_api
import gap_api
import water_api
import mineral_api
import well_api
import legal_api
import acre_api          # Acre's surface and water reading; mounted only when switched on

app = FastAPI(title="Permian Mineral Platform", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("PERMIAN_CORS", "*").split(","),
    allow_methods=["GET", "POST", "PUT"], allow_headers=["*"],
)


@app.exception_handler(Exception)
def _explain(request, exc):
    """Local tool, single user: an opaque 500 costs more than it protects.
    Set PERMIAN_QUIET_ERRORS=1 to get a bare message instead."""
    import traceback
    tb = traceback.format_exc()
    print(tb, flush=True)
    if os.environ.get("PERMIAN_QUIET_ERRORS"):
        return JSONResponse({"error": "internal error"}, status_code=500)
    return JSONResponse({"error": type(exc).__name__, "detail": str(exc),
                         "path": str(request.url)}, status_code=500)


@app.on_event("startup")
def _open_pool():
    db.POOL.open()


@app.on_event("shutdown")
def _close_pool():
    db.POOL.close()


def norm(s):
    import re
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]+', ' ', (s or "").upper())).strip()


# ---------------------------------------------------------------- health
@app.get("/healthz")
def healthz():
    r = db.one("SELECT postgis_version() AS postgis, current_database() AS db")
    c = db.one("SELECT count(*) AS n, coalesce(sum(wells),0) AS wells FROM county")
    return {"ok": True, "postgis": r["postgis"], "database": r["db"],
            "counties": c["n"], "wells": c["wells"]}


# ---------------------------------------------------------------- register
@app.get("/api/counties")
def counties():
    return db.rows("""
        SELECT fips, rrc, district, name, has_mineral_roll, tracts, wells, parcels,
               prod_oil_12, prod_gas_12, prod_cond_12,
               parcel_market_value, mineral_owners, mineral_interests, val_ri,
               val_wi, val_total,
               well_in_tract_pct, well_in_parcel_pct, api_matched_pct,
               mineral_placed_pct, wells_valued_pct,
               ST_XMin(geom) AS min_lon, ST_YMin(geom) AS min_lat,
               ST_XMax(geom) AS max_lon, ST_YMax(geom) AS max_lat
        FROM   county WHERE is_loaded ORDER BY name""")


_TIERS = {"t": 0.0, "rows": None}


@app.get("/api/county-tiers")
def county_tiers():
    """Every county with what the platform holds there: clerk records, an appraisal roll (owners), or the
    statewide tracts and wells only. Drives the landing map's colours. Cached for 10 minutes."""
    import time
    if _TIERS["rows"] is None or time.time() - _TIERS["t"] > 600:
        _TIERS["rows"] = db.rows("""
            WITH c AS (SELECT DISTINCT county_fips FROM instrument)
            SELECT k.fips, k.name, k.is_loaded, k.has_mineral_roll, (c.county_fips IS NOT NULL) AS has_clerk,
                   ST_XMin(k.geom) AS min_lon, ST_YMin(k.geom) AS min_lat, ST_XMax(k.geom) AS max_lon, ST_YMax(k.geom) AS max_lat
            FROM   county k LEFT JOIN c ON c.county_fips = k.fips
            ORDER  BY k.name""")
        _TIERS["t"] = time.time()
    return _TIERS["rows"]


# ---------------------------------------------------------------- owners
@app.get("/api/owners")
def owner_search(q: str = Query(..., min_length=2),
                 limit: int = Query(40, le=200),
                 min_value: int = 0):
    """Cross-county owner search. Exact prefix first, then trigram similarity,
    so a partial or slightly-off name still lands."""
    key = norm(q)
    return db.rows("""
        SELECT name_norm, display_name, is_entity, counties, tracts, interests,
               round(decimal_total, 6) AS decimal_total, val_ri, county_names,
               similarity(name_norm, %(k)s) AS score
        FROM   v_owner_position
        WHERE  (name_norm LIKE %(pref)s OR name_norm %% %(k)s)
          AND  val_ri >= %(minv)s
        ORDER  BY (name_norm LIKE %(pref)s) DESC, val_ri DESC NULLS LAST
        LIMIT  %(lim)s""",
        {"k": key, "pref": key + "%", "lim": limit, "minv": min_value})


@app.get("/api/owners/{name_norm}")
def owner_detail(name_norm: str):
    head = db.one("SELECT * FROM v_owner_position WHERE name_norm = %s", (name_norm,))
    if not head:
        raise HTTPException(404, "no owner by that name")
    head["positions"] = db.rows("""
        SELECT c.name AS county, t.id AS tract_id, t.abstract_label, t.survey_name,
               t.acres, count(i.id) AS interests,
               sum(i.decimal_interest * coalesce(x.share, 1)) AS decimal_interest,
               sum(coalesce(i.val_ri, 0) * coalesce(x.share, 1)) AS val_ri,
               t.wells
        FROM   mineral_interest i
        JOIN   mineral_owner  o ON o.id = i.owner_id
        JOIN   county         c ON c.fips = i.county_fips
        LEFT   JOIN interest_tract_share x ON x.interest_id = i.id
        LEFT   JOIN survey_tract t ON t.id = coalesce(x.tract_id, i.tract_id)
        WHERE  o.name_norm = %s
        GROUP  BY c.name, t.id, t.abstract_label, t.survey_name, t.acres, t.wells
        ORDER  BY sum(coalesce(i.val_ri, 0) * coalesce(x.share, 1)) DESC NULLS LAST
        LIMIT  500""", (name_norm,))
    head["mailing"] = db.rows("""
        SELECT c.name AS county, o.owner_number, o.name AS roll_name,
               o.in_care_of, o.street, o.city, o.state_abbr, o.zip, o.mail_line,
               o.interests, o.val_ri
        FROM   mineral_owner o JOIN county c ON c.fips = o.county_fips
        WHERE  o.name_norm = %s ORDER BY c.name""", (name_norm,))
    return head


# ---------------------------------------------------------------- tracts
SORTS = {"val_ri": "val_ri", "owners": "owners", "wells": "wells",
         "acres": "acres", "ri_per_owner": "ri_per_owner",
         "absentee": "absentee_pct", "interests": "interests",
         "absentee_pct": "absentee_pct", "vol12": "vol12",
         "val_wi": "val_wi", "val_total": "val_total",
         "opp": "opp", "hbp_band": "hbp_band", "val_mid": "val_mid", "wellcond": "wellcond"}


@app.get("/api/tracts")
def tract_list(county: str = None, district: str = None, sort: str = "val_ri",
               limit: int = Query(300, le=2000), q: str = None):
    """county wins over district when both are given: the county dropdown is
    the narrower choice and the region is only there to reach it."""
    col = SORTS.get(sort, "val_ri")
    col = {"opp": "o.score", "hbp_band": "o.hbp_band DESC NULLS LAST, o.score", "val_mid": "tv.total_mid", "wellcond": "o.wellcond_pts"}.get(col, "v." + col)
    return db.rows("""
        SELECT v.id, v.county_fips, v.county_name, v.abstract_label, v.survey_name, v.block,
               v.section, v.acres, v.owners, v.interests, v.absentee_pct, v.wells,
               v.wells_plugged, v.val_ri, v.val_wi, v.val_total, v.ri_per_owner,
               v.vol12, v.last_prod,
               o.score AS opp, o.hbp_band, o.wellcond_pts, round(tv.total_mid) AS val_mid, round(tv.total_low) AS val_low,
               round(tv.total_high) AS val_high, h.status AS hbp, h.hold_strength, h.lease_read,
               round(h.open_acres) AS open_acres, t.permits_open, t.water_wells
        FROM   v_tract_listing v
        LEFT   JOIN tract_opportunity o ON o.tract_id = v.id
        LEFT   JOIN hbp_tract h ON h.tract_id = v.id
        LEFT   JOIN tract_value tv ON tv.tract_id = v.id
        LEFT   JOIN survey_tract t ON t.id = v.id
        -- the casts matter: Postgres cannot infer a bare parameter's type when
        -- it only ever appears as "IS NULL", and errors out instead
        WHERE  (%%(county)s::text IS NULL OR v.county_fips = %%(county)s)
          AND  (%%(district)s::text IS NULL OR v.county_fips IN
                (SELECT fips FROM county WHERE district = %%(district)s))
          AND  (%%(q)s::text IS NULL OR v.abstract_label ILIKE %%(qq)s
                                     OR v.survey_name    ILIKE %%(qq)s)
        ORDER  BY %s DESC NULLS LAST, v.id
        LIMIT  %%(lim)s""" % col,
        {"county": county, "district": None if county else district,
         "q": q, "qq": "%%%s%%" % (q or ""), "lim": limit})


@app.get("/api/tract/{tract_id}")
def tract_detail(tract_id: int, owners_limit: int = 60):
    t = db.one("""
        SELECT t.*, c.name AS county_name, c.rrc
        FROM   survey_tract t JOIN county c ON c.fips = t.county_fips
        WHERE  t.id = %s""", (tract_id,))
    if not t:
        raise HTTPException(404, "no such tract")
    t.pop("geom", None)
    t["owners_list"] = db.rows("""
        SELECT o.name, o.name_norm, o.is_entity, o.city, o.state_abbr,
               o.in_care_of, o.street, o.zip, o.mail_line,
               count(i.id) AS interests,
               sum(i.decimal_interest * x.share) AS decimal_interest,
               sum(coalesce(i.val_ri, 0) * x.share) AS val_ri,
               max(x.share) AS share_here,
               bool_or(x.how = 'lateral') AS by_lateral
        FROM   interest_tract_share x
        JOIN   mineral_interest i ON i.id = x.interest_id
        JOIN   mineral_owner o ON o.id = i.owner_id
        WHERE  x.tract_id = %s
        GROUP  BY o.name, o.name_norm, o.is_entity, o.city, o.state_abbr,
                  o.in_care_of, o.street, o.zip, o.mail_line
        ORDER  BY sum(coalesce(i.val_ri, 0) * x.share) DESC, sum(i.decimal_interest * x.share) DESC
        LIMIT  %s""", (tract_id, owners_limit))
    t["leases"] = db.rows("""
        SELECT l.rrc_number, l.lease_name, l.operator_name, l.well_count,
               l.ri_value, l.wi_value,
               sum(coalesce(i.val_ri, 0) * x.share) AS val_here,
               round(100.0 * sum(i.decimal_interest * x.share) / NULLIF((
                   SELECT sum(decimal_interest) FROM mineral_interest m
                   WHERE m.lease_sheet_id = l.id AND m.tract_id IS NOT NULL), 0), 2)
                   AS pct_here,
               bool_or(x.how = 'lateral') AS by_lateral
        FROM   interest_tract_share x
        JOIN   mineral_interest i ON i.id = x.interest_id
        JOIN   lease_sheet l ON l.id = i.lease_sheet_id
        WHERE  x.tract_id = %s
        GROUP  BY l.id, l.rrc_number, l.lease_name, l.operator_name, l.well_count,
                  l.ri_value, l.wi_value
        ORDER  BY sum(coalesce(i.val_ri, 0) * x.share) DESC
        LIMIT  20""", (tract_id,))
    # Royalty rates as written in the recorded leases on this tract (schema/060-061). The appraisal
    # district's lease decimal and depth are not returned: they are not lease terms.
    try:
        t["lease_royalty"] = db.one("SELECT * FROM tract_lease_royalty WHERE tract_id = %s", (tract_id,))
    except Exception:
        t["lease_royalty"] = None
    # HBP screen + opportunity score, where they have been built (schema/029-034)
    try:
        t["hbp"] = db.one("""
            SELECT h.status, h.hold_strength, h.wells_producing, h.wells_shut_in, h.wells_stopped_12,
                   h.wells_plugged, h.horiz_producing, h.last_prod, h.covered_pct, h.open_acres,
                   h.deepest_prod_td, h.operators, h.unit_via, h.lease_read, h.leases_read, h.term_until,
                   h.last_lease, o.score, o.hbp_band, o.leased_recently, o.permits_near_3y, o.reasons,
                   o.availability, o.open_pts, o.activity_pts, o.rock_pts,
                   o.avail_pts, o.value_pts, o.exec_pts, o.wellcond_pts, o.conf_adj, o.model,
                   v.total_low AS val_low, v.total_mid AS val_mid, v.total_high AS val_high
            FROM   hbp_tract h LEFT JOIN tract_opportunity o ON o.tract_id = h.tract_id
                   LEFT JOIN tract_value v ON v.tract_id = h.tract_id
            WHERE  h.tract_id = %s""", (tract_id,))
    except Exception:
        t["hbp"] = None
    return t


# ---------------------------------------------------------------- cards
@app.get("/api/well/{well_id}")
def well_card(well_id: int):
    r = db.one("SELECT * FROM v_well_card WHERE id = %s", (well_id,))
    if not r:
        raise HTTPException(404, "no such well")
    return r


@app.get("/api/parcel/{parcel_id}")
def parcel_card(parcel_id: int):
    r = db.one("""
        SELECT p.id, p.county_fips, c.name AS county_name, p.prop_id, p.geo_id,
               p.account, p.owner_name, p.care_of, p.mail_address, p.legal_desc,
               p.situs_address, p.acres, p.market_value, p.land_value,
               p.imp_value, p.net_taxable, p.category, p.tax_agent,
               p.deed_volume, p.deed_page, p.deed_date, p.instrument,
               p.exemption, p.tax_year
        FROM   parcel p JOIN county c ON c.fips = p.county_fips
        WHERE  p.id = %s""", (parcel_id,))
    if not r:
        raise HTTPException(404, "no such parcel")
    r["wells"] = db.one("SELECT count(*) AS n FROM well WHERE parcel_id = %s",
                        (parcel_id,))["n"]
    return r


# ---------------------------------------------------------------- export
@app.get("/api/export/owners.csv")
def export_owners(q: str = Query(..., min_length=2), limit: int = Query(5000, le=50000)):
    key = norm(q)
    data = db.rows("""
        SELECT o.name, c.name AS county, o.owner_number, o.in_care_of,
               o.street, o.city, o.state_abbr, o.zip, o.mail_line,
               o.is_entity, o.interests, round(o.decimal_total, 6) AS decimal_total,
               o.val_ri
        FROM   mineral_owner o JOIN county c ON c.fips = o.county_fips
        WHERE  o.name_norm LIKE %(pref)s OR o.name_norm %% %(k)s
        ORDER  BY o.val_ri DESC NULLS LAST
        LIMIT  %(lim)s""", {"k": key, "pref": key + "%", "lim": limit})
    buf = io.StringIO()
    if data:
        w = csv.DictWriter(buf, fieldnames=list(data[0].keys()))
        w.writeheader()
        w.writerows(data)
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition":
                             'attachment; filename="owners.csv"'})


# ---------------------------------------------------------------- tiles
@app.get("/tiles/{layer}/{z}/{x}/{y}.pbf")
def tile(layer: str, z: int, x: int, y: int,
         county: str = None, plugged: bool = False):
    if layer not in T.DETAIL:
        raise HTTPException(404, "no such layer")
    if z < T.DETAIL[layer]["min_z"] or z > 22:
        return Response(b"", media_type="application/vnd.mapbox-vector-tile")
    data = db.scalar_bytes(T.tile_sql(layer, z),
                           {"z": z, "x": x, "y": y, "layer": layer,
                            "county": county, "plugged": plugged})
    return Response(data, media_type="application/vnd.mapbox-vector-tile",
                    headers={"Cache-Control": "public, max-age=300"})


# ---------------------------------------------------------------- clerk records
app.include_router(clerk_api.router)
app.include_router(subscriber_api.router)
app.include_router(hbp_api.router)
app.include_router(title_api.router)
app.include_router(depth_api.router)
app.include_router(gap_api.router)
app.include_router(water_api.router)
app.include_router(mineral_api.router)
app.include_router(well_api.router)
app.include_router(legal_api.router)
if acre_api.enabled():    # RENOVO_ACRE_INTEGRATION=on with ACRE_API_URL and ACRE_API_KEY; off, nothing changes
    app.include_router(acre_api.router)


# ---------------------------------------------------------------- static web
_web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
if os.path.isdir(_web):
    app.mount("/", StaticFiles(directory=_web, html=True), name="web")


# >>> uat-banner: test copy only (RENOVO_ENV=uat in that copy's .env); production pages are untouched
if os.environ.get("RENOVO_ENV", "").lower() == "uat":
    import re as _re
    from starlette.responses import Response as _Resp
    _UAT_BANNER = (b'<div id="uat-banner" style="position:fixed;top:0;left:0;right:0;z-index:2147483647;'
                   b'background:#F5C400;color:#0B0B0B;font:600 12px Montserrat,Arial,sans-serif;text-align:center;'
                   b'padding:3px 8px;pointer-events:none">UAT &mdash; test environment. Data and changes here are not live.'
                   b'</div>')

    @app.middleware("http")
    async def _uat_banner(request, call_next):
        resp = await call_next(request)
        if not resp.headers.get("content-type", "").startswith("text/html"):
            return resp
        body = b"".join([c async for c in resp.body_iterator])
        body = _re.sub(rb"(<body[^>]*>)", lambda m: m.group(1) + _UAT_BANNER, body, count=1)
        headers = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
        return _Resp(body, status_code=resp.status_code, headers=headers)
# <<< uat-banner


# >>> home-redirect: RENOVO_HOME in .env makes the bare address open that page (UAT: /mineral/)
if os.environ.get("RENOVO_HOME"):
    from starlette.responses import RedirectResponse as _Redir
    _HOME = os.environ["RENOVO_HOME"]

    @app.middleware("http")
    async def _home_redirect(request, call_next):
        if request.url.path in ("/", "/index.html"):
            return _Redir(_HOME, status_code=307)
        return await call_next(request)
# <<< home-redirect
