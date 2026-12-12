"""Vector tiles straight out of PostGIS.

ST_AsMVT builds the tile in the database, so the browser downloads a few KB per
viewport instead of a whole county. This is what makes 254 counties viable.

Geometry is simplified to the tile's own resolution and sub-pixel features are
dropped before serialization. A tile is 4096 units across and renders into about
512 screen pixels, so 8 tile units is roughly one pixel: detail below that
costs bytes and changes nothing on screen. At statewide zooms this is the
difference between a multi-megabyte tile and a readable one.
"""
TILE_EXTENT = 4096
TILE_BUFFER = 64

# simplify  -- tolerance in tile units (8 units ~ 1 screen pixel)
# min_area  -- drop polygons smaller than this many square tile units
# min_z     -- do not serve the layer below this zoom
DETAIL = {
    # Tracts start at z9. At z7-z8 a single tile holds ~11,700 of them at five
    # pixels across: that is texture, not information, and it cost 2.4 MB.
    # Below z9 the statewide picture is the county layer, which costs 17 KB.
    # labels_from -- the two string columns are only sent at this zoom and up.
    # They are 38% of a tract tile and unreadable before roughly z11.
    "tract":   {"min_z": 9,  "simplify": 6,  "min_area": 24, "labels_from": 11},
    "well":    {"min_z": 9,  "simplify": 0,  "min_area": 0},
    "lateral": {"min_z": 10, "simplify": 3,  "min_area": 0},
    "parcel":  {"min_z": 12, "simplify": 2,  "min_area": 8},
    "county":  {"min_z": 0,  "simplify": 8,  "min_area": 0},
    "state":   {"min_z": 0,  "simplify": 8,  "min_area": 0},
    # schema/032-034: water wells (TWDB driller reports + groundwater database),
    # drilling permits from the last three years, and the opportunity score as a
    # point per tract for the heat map (few enough to serve at every zoom).
    "water":   {"min_z": 11, "simplify": 0,  "min_area": 0},
    "permit":  {"min_z": 9,  "simplify": 0,  "min_area": 0},
    "permitpath": {"min_z": 11, "simplify": 0, "min_area": 0},
    "opp":     {"min_z": 0,  "simplify": 0,  "min_area": 0},
    # schema/036: drilling pads, clustered from horizontal permit surface points
    "pad":     {"min_z": 7,  "simplify": 0,  "min_area": 0},
    "padbox":  {"min_z": 10, "simplify": 0,  "min_area": 0},
}

# The casts are required: Postgres cannot infer the type of a bare parameter
# passed straight into a function call, and errors instead of guessing.
_ENVELOPE = "ST_TileEnvelope(%(z)s::int, %(x)s::int, %(y)s::int)"

# Simplification runs AFTER ST_AsMVTGeom, in tile units, where the tolerance
# means the same thing at every zoom. Doing it in 3857 metres before the
# transform would need a different tolerance per zoom level and would still
# leave the vertex count wrong at the edges.
def _geom(src, simplify):
    # Substituted here, not by the caller: str.format does not recurse into the
    # values it inserts, so a {env} left in this fragment would survive into the
    # final SQL as a literal brace.
    g = ("ST_AsMVTGeom(ST_Transform(%s, 3857), %s, %d, %d, true)"
         % (src, _ENVELOPE, TILE_EXTENT, TILE_BUFFER))
    if simplify:
        g = "ST_SimplifyPreserveTopology(%s, %d)" % (g, simplify)
    return g + " AS geom"


_LAYER_SQL = {
    "county": """
        SELECT c.fips, c.name, c.district, c.is_loaded, c.has_mineral_roll,
               c.wells, c.val_ri, c.val_wi, c.val_total, c.tracts, c.parcels,
               (coalesce(c.prod_oil_12, 0) + coalesce(c.prod_cond_12, 0) + coalesce(c.prod_gas_12, 0) / 6)::bigint AS vol12,
               c.mineral_owners     AS owners,
               c.mineral_interests  AS interests,
               (c.val_ri / NULLIF(c.mineral_owners, 0))::bigint AS ri_per_owner,
               {geom}
        FROM   county c
        WHERE  c.geom IS NOT NULL
          AND  c.geom && ST_Transform({env}, 4326)
    """,
    "state": """
        SELECT s.abbr, s.name, {geom}
        FROM   state_boundary s
        WHERE  s.geom && ST_Transform({env}, 4326)
    """,
    "tract": """
        SELECT t.id, t.county_fips,
               {labels}
               t.acres, t.owners, t.interests, t.absentee_pct, t.wells,
               t.val_ri, t.val_wi, t.val_total, t.ri_per_owner, t.vol12,
               t.water_wells, t.permits_open, t.gas_wells_producing AS gas_wells,
               o.score AS opp, (SELECT av.status FROM tract_availability av WHERE av.tract_id = t.id) AS av, o.hbp_band, o.wellcond_pts AS wc, round(tv.total_mid) AS val_mid, o.leased_recently, h.status AS hbp, h.lease_read,
               {geom}
        FROM   survey_tract t
        LEFT   JOIN tract_opportunity o ON o.tract_id = t.id
        LEFT   JOIN hbp_tract h ON h.tract_id = t.id
        LEFT   JOIN tract_value tv ON tv.tract_id = t.id
        WHERE  t.geom && ST_Transform({env}, 4326)
          AND  (%(county)s::text IS NULL OR t.county_fips = %(county)s)
    """,
    "parcel": """
        SELECT p.id, p.county_fips, p.owner_name, p.acres, p.market_value,
               p.category,
               {geom}
        FROM   parcel p
        WHERE  p.geom && ST_Transform({env}, 4326)
          AND  (%(county)s::text IS NULL OR p.county_fips = %(county)s)
    """,
    "lateral": """
        SELECT l.id, l.county_fips, {geom}
        FROM   well_lateral l
        WHERE  l.geom && ST_Transform({env}, 4326)
          AND  (%(county)s::text IS NULL OR l.county_fips = %(county)s)
    """,
    "well": """
        SELECT w.id, w.api8, w.county_fips, w.operator, w.lease_name,
               w.horizontal,
               (w.plug_date IS NOT NULL) AS plugged,
               (w.lease_sheet_id IS NOT NULL) AS valued,
               coalesce(w.is_gas, false) AS gas, coalesce(w.producing, false) AS producing,
               w.well_number AS well_no, w.field_name AS field, left(w.completion::text, 10) AS completed,
               left(w.plug_date::text, 10) AS plugged_on, w.total_depth AS depth, left(w.prod_last::text, 7) AS last_prod,
               round(w.prod_oil_12) AS oil12, round(coalesce(w.prod_gas_12, 0) + coalesce(w.prod_gaswell_12, 0)) AS gas12,
               round(w.prod_boe_12) AS boe12, w.prod_leases AS prod_leases,
               {geom}
        FROM   well w
        WHERE  w.geom && ST_Transform({env}, 4326)
          AND  (%(county)s::text IS NULL OR w.county_fips = %(county)s)
          AND  (%(plugged)s::boolean OR w.plug_date IS NULL)
    """,
    "water": """
        SELECT v.ref, v.source, v.use_class, v.depth_ft::int AS depth, v.tds::int AS tds,
               extract(year FROM v.completed)::int AS year, {geom}
        FROM   v_water_well v
        WHERE  v.geom && ST_Transform({env}, 4326)
          AND  (%(county)s::text IS NULL OR v.county_fips = %(county)s)
    """,
    "permit": """
        SELECT p.permit_no, p.state, (p.horizontal = 'Y') AS horizontal, p.operator_name AS operator,
               p.lease_name AS lease, p.well_no, p.total_depth AS depth,
               to_char(coalesce(p.issued, p.pmt_issued), 'YYYY-MM-DD') AS issued, {geom}
        FROM   permit p
        WHERE  p.geom && ST_Transform({env}, 4326)
          AND  (p.state IN ('permitted', 'pending') OR coalesce(p.issued, p.pmt_issued) >= current_date - interval '3 years')
          AND  p.state NOT IN ('cancelled', 'withdrawn')
          AND  (%(county)s::text IS NULL OR p.county_fips = %(county)s)
    """,
    "permitpath": """
        SELECT p.permit_no, p.state, {geom}
        FROM   permit p
        WHERE  p.bhl_geom IS NOT NULL
          AND  ST_MakeLine(p.geom, p.bhl_geom) && ST_Transform({env}, 4326)
          AND  (p.state IN ('permitted', 'pending') OR coalesce(p.issued, p.pmt_issued) >= current_date - interval '3 years')
          AND  p.state NOT IN ('cancelled', 'withdrawn')
          AND  (%(county)s::text IS NULL OR p.county_fips = %(county)s)
    """,
    "opp": """
        SELECT o.tract_id AS id, o.score, o.hbp_band, round(tv.total_mid) AS val_mid, o.wellcond_pts AS wc, {geom}
        FROM   tract_opportunity o JOIN survey_tract t ON t.id = o.tract_id
        LEFT   JOIN tract_value tv ON tv.tract_id = o.tract_id
        WHERE  t.geom && ST_Transform({env}, 4326)
    """,
    "pad": """
        SELECT p.id, p.permits, p.open_permits, p.drilled, left(p.operators, 60) AS operator,
               left(array_to_string(p.leases, ', '), 80) AS leases,
               to_char(p.last_issued, 'YYYY-MM-DD') AS issued, p.approx, {geom}
        FROM   permit_pad p
        WHERE  p.geom && ST_Transform({env}, 4326)
          AND  (%(county)s::text IS NULL OR p.county_fips = %(county)s)
    """,
    "padbox": """
        SELECT p.id, p.permits, p.open_permits, p.drilled, left(p.operators, 60) AS operator,
               left(array_to_string(p.leases, ', '), 80) AS leases,
               to_char(p.last_issued, 'YYYY-MM-DD') AS issued, p.approx, {geom}
        FROM   permit_pad p
        WHERE  p.box && ST_Transform({env}, 4326)
          AND  (%(county)s::text IS NULL OR p.county_fips = %(county)s)
    """,
}

_SRC_COL = {"county": "c.geom", "state": "s.geom", "tract": "t.geom",
            "parcel": "p.geom", "lateral": "l.geom", "well": "w.geom",
            "water": "v.geom", "permit": "p.geom",
            "permitpath": "ST_MakeLine(p.geom, p.bhl_geom)", "pad": "p.geom", "padbox": "p.box",
            "opp": "ST_PointOnSurface(CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END)"}


def tile_sql(layer, z=22):
    d = DETAIL[layer]
    fmt = dict(geom=_geom(_SRC_COL[layer], d["simplify"]),
               env=_ENVELOPE, extent=TILE_EXTENT, buffer=TILE_BUFFER)
    if layer == "tract":
        fmt["labels"] = ("t.abstract_label, t.survey_name,"
                         if z >= d["labels_from"] else "")
    body = _LAYER_SQL[layer].format(**fmt)
    # A polygon smaller than a pixel is invisible but still serializes its
    # vertices, its id and every attribute. Dropping it is most of the win at
    # low zoom. Points and lines have no area, so the test only applies where
    # min_area is set.
    keep = "src.geom IS NOT NULL"
    if d["min_area"]:
        keep += " AND ST_Area(src.geom) >= %d" % d["min_area"]
    return ("WITH src AS (%s) "
            "SELECT ST_AsMVT(src, %%(layer)s::text, %d, 'geom') FROM src "
            "WHERE %s" % (body, TILE_EXTENT, keep))


def layers_for_zoom(z):
    return [k for k, v in DETAIL.items() if z >= v["min_z"]]
