-- Lease footprints: every tract (and the part of it) each read lease covers, parsed from
-- the lease's own land description (load/lease_footprint_parse.py -> _lease_footprint.tsv),
-- cut to the described aliquot (N/2, SE/4, W/2 SE/4 ...) by geometry.
--
-- Why: the HBP screen judged each tract by its own wells. A 1971 lease covering Sec 29,
-- S/2 Sec 30 and N/2 Sec 23 is held by a well on N/2 Sec 23, so Sec 29 is held too
-- (no Pugh clause), even with every Sec 29 well plugged. Found on A-283, Oct 2026.
\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48317
\endif

\timing on
SET max_parallel_workers_per_gather = 0;

DROP TABLE IF EXISTS lease_footprint_raw;
CREATE TABLE lease_footprint_raw (src text, lease_key text, tract_id bigint, aliquot text);
\copy lease_footprint_raw FROM '/schema/_lease_footprint.tsv'

-- box for an aliquot string applied to an envelope: 'W/2SE/4' = W/2 of the SE/4
CREATE OR REPLACE FUNCTION aliquot_box(env geometry, ali text) RETURNS geometry
LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE
  part text; toks text[]; t text; x0 float8; y0 float8; x1 float8; y1 float8; xm float8; ym float8;
  outg geometry := NULL;
BEGIN
  IF ali IS NULL OR ali = '' THEN RETURN env; END IF;
  FOREACH part IN ARRAY string_to_array(ali, '|') LOOP
    x0 := ST_XMin(env); y0 := ST_YMin(env); x1 := ST_XMax(env); y1 := ST_YMax(env);
    toks := regexp_split_to_array(regexp_replace(part, '([NSEW]{1,2}/[24])', '\1 ', 'g'), '\s+');
    FOR i IN REVERSE coalesce(array_length(toks, 1), 0)..1 LOOP
      t := toks[i];
      CONTINUE WHEN t IS NULL OR t = '';
      xm := (x0 + x1) / 2; ym := (y0 + y1) / 2;
      CASE t
        WHEN 'N/2' THEN y0 := ym;  WHEN 'S/2' THEN y1 := ym;
        WHEN 'E/2' THEN x0 := xm;  WHEN 'W/2' THEN x1 := xm;
        WHEN 'NE/4' THEN x0 := xm; y0 := ym;  WHEN 'NW/4' THEN x1 := xm; y0 := ym;
        WHEN 'SE/4' THEN x0 := xm; y1 := ym;  WHEN 'SW/4' THEN x1 := xm; y1 := ym;
        ELSE NULL;
      END CASE;
    END LOOP;
    outg := CASE WHEN outg IS NULL THEN ST_MakeEnvelope(x0, y0, x1, y1, ST_SRID(env))
                 ELSE ST_Union(outg, ST_MakeEnvelope(x0, y0, x1, y1, ST_SRID(env))) END;
  END LOOP;
  RETURN outg;
END $$;

-- section outlines (all tracts sharing a block + section)
DROP TABLE IF EXISTS _sec;
CREATE TEMP TABLE _sec AS
SELECT block_key, section, ST_Envelope(ST_Collect(ST_Transform(geom, 3083))) env
FROM survey_tract WHERE county_fips = :'county' AND geom IS NOT NULL AND section IS NOT NULL AND block_key IS NOT NULL
GROUP BY 1, 2;

DROP TABLE IF EXISTS lease_footprint;
CREATE TABLE lease_footprint AS
SELECT r.src, r.lease_key, r.tract_id, nullif(r.aliquot, '') aliquot,
       CASE WHEN coalesce(r.aliquot, '') = '' OR s.env IS NULL THEN ST_Transform(t.geom, 3083)
            ELSE ST_Intersection(ST_Transform(CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END, 3083), aliquot_box(s.env, r.aliquot)) END AS part,
       t.acres
FROM lease_footprint_raw r JOIN survey_tract t ON t.id = r.tract_id
LEFT JOIN _sec s ON s.block_key = t.block_key AND s.section = t.section;
ALTER TABLE lease_footprint ADD COLUMN share numeric;
UPDATE lease_footprint f SET share = round((ST_Area(f.part) / NULLIF(ST_Area(ST_Transform(t.geom, 3083)), 0))::numeric, 3)
FROM survey_tract t WHERE t.id = f.tract_id;
DELETE FROM lease_footprint WHERE share < 0.08 OR part IS NULL OR ST_IsEmpty(part);
CREATE INDEX ON lease_footprint (lease_key);
CREATE INDEX ON lease_footprint (tract_id);
CREATE INDEX ON lease_footprint USING gist (part);

-- link the footprint tracts so 030b reads these leases on every tract they cover
DELETE FROM lease_tract_extra WHERE how = 'lease lands';
INSERT INTO lease_tract_extra (instrument_id, tract_id, how)
SELECT DISTINCT lease_key::bigint, tract_id, 'lease lands' FROM lease_footprint WHERE src = 'opr'
ON CONFLICT DO NOTHING;
INSERT INTO pre93_lease_tract (cite, abstract_label, tract_id)
SELECT DISTINCT f.lease_key, t.abstract_label, f.tract_id FROM lease_footprint f JOIN survey_tract t ON t.id = f.tract_id WHERE f.src = 'pre93'
ON CONFLICT DO NOTHING;

-- producing wells on each lease's footprint: surface location inside the leased part,
-- or a lateral crossing it
DROP TABLE IF EXISTS lease_producing_well;
CREATE TABLE lease_producing_well AS
SELECT DISTINCT f.lease_key, f.tract_id AS on_tract, w.id AS well_id, w.api8, w.operator, w.lease_name, h.boe_12, h.last_prod,
       CASE WHEN ST_Intersects(ST_Transform(w.geom, 3083), f.part) THEN 'surface' ELSE 'lateral' END AS how
FROM lease_footprint f
JOIN v_well_tract vt ON vt.tract_id = f.tract_id
JOIN well w ON w.id = vt.well_id
JOIN hbp_well h ON h.well_id = w.id AND h.status = 'producing'
LEFT JOIN well_lateral l ON l.id = w.id
WHERE ST_Intersects(ST_Transform(w.geom, 3083), f.part)
   OR (l.geom IS NOT NULL AND ST_Length(ST_Intersection(ST_Transform(l.geom, 3083), f.part)) > 100);
CREATE INDEX ON lease_producing_well (lease_key);

\pset footer off
SELECT src, count(DISTINCT lease_key) leases, count(*) rows, count(DISTINCT tract_id) tracts, round(avg(share), 2) avg_share FROM lease_footprint GROUP BY 1;
SELECT f.lease_key, t.abstract_label, f.aliquot, f.share FROM lease_footprint f JOIN survey_tract t ON t.id = f.tract_id
WHERE f.lease_key IN ('DR 138/919', 'DR 124/129', '863216', '820819') ORDER BY 1, 2;
SELECT lease_key, on_tract, api8, operator, lease_name, boe_12, last_prod, how FROM lease_producing_well WHERE lease_key IN ('DR 138/919', 'DR 124/129') ORDER BY 1;
SELECT count(DISTINCT lease_key) leases_with_production FROM lease_producing_well;
