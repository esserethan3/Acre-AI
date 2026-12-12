-- Where do the bytes in a tract tile actually go?
-- Builds the same tile several ways and compares sizes. Read-only.
\set ON_ERROR_STOP on
\timing off

WITH env AS (SELECT ST_TileEnvelope(8, 57, 104) AS e),
src AS (
  SELECT t.id, t.county_fips, t.abstract_label, t.survey_name, t.acres,
         t.owners, t.interests, t.absentee_pct, t.wells, t.val_ri,
         t.ri_per_owner, t.vol12,
         ST_SimplifyPreserveTopology(
           ST_AsMVTGeom(ST_Transform(t.geom,3857),(SELECT e FROM env),4096,64,true),6) AS geom
  FROM survey_tract t, env
  WHERE t.geom && ST_Transform(env.e, 4326)
),
k AS (SELECT * FROM src WHERE geom IS NOT NULL AND ST_Area(geom) >= 24)
SELECT
  (SELECT count(*) FROM k)                                             AS features,
  (SELECT count(*) FROM k WHERE coalesce(owners,0)=0)                  AS features_no_minerals,
  (SELECT round(avg(ST_NPoints(geom)),1) FROM k)                       AS avg_vertices,
  octet_length((SELECT ST_AsMVT(k,'tract',4096,'geom') FROM k))        AS bytes_full,
  octet_length((SELECT ST_AsMVT(q,'tract',4096,'geom')
                FROM (SELECT id, geom FROM k) q))                      AS bytes_id_geom_only,
  octet_length((SELECT ST_AsMVT(q,'tract',4096,'geom')
                FROM (SELECT id, county_fips, owners, wells, absentee_pct,
                             val_ri, ri_per_owner, vol12, geom FROM k) q))
                                                                       AS bytes_no_strings,
  octet_length((SELECT ST_AsMVT(q,'tract',4096,'geom')
                FROM (SELECT * FROM k WHERE coalesce(owners,0) > 0) q)) AS bytes_minerals_only
\gx
