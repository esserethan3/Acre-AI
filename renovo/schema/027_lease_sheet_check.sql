-- Check each well's appraisal lease sheet against what the RRC says the well
-- reports under. Run after 025 (it needs pdq_lease and well_prod_key), and
-- again after 005 or 015 (they re-link sheets).
--
-- 005_link.sql matched wells to CAD lease sheets on the RRC number alone. An
-- oil lease number and a gas well ID can be the same digits in one district,
-- so a gas well could be valued off an unrelated oil lease's sheet, or the
-- reverse.
--
-- A plain name comparison is not evidence: appraisal districts abbreviate
-- freely ("HSA/WARD-ESTES" for Hutchings Stock Assn., "ULS BLK 4 QN UN" for
-- University Lands Block 4 Queen Unit, "NJCU" for North Jenkins Clearfork
-- Unit). So a link is only changed on positive evidence of a collision: the
-- same number belongs to a lease of the OTHER kind (oil vs gas) in the same
-- district, and the sheet's name matches that other lease clearly better than
-- the well's own.
--
--   kept      no collision partner, or the sheet does not favour it
--   moved     another sheet in the county with the same number matches the
--             well's own lease better: the well is moved to it
--   cleared   the sheet belongs to the collision partner and no better sheet
--             exists: the link is removed
-- Every change is logged in lease_sheet_fix; re-running first undoes the
-- previous run's changes, so the rule can be tuned and re-applied.

\set ON_ERROR_STOP on
\timing on

CREATE TABLE IF NOT EXISTS lease_sheet_fix (
    well_id        bigint PRIMARY KEY,
    old_sheet_id   bigint,
    new_sheet_id   bigint,
    rrc_name       text,
    old_sheet_name text,
    new_sheet_name text,
    old_sim        real,
    new_sim        real,
    action         text,
    fixed_at       timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE lease_sheet_fix ADD COLUMN IF NOT EXISTS other_name text;
ALTER TABLE lease_sheet_fix ADD COLUMN IF NOT EXISTS other_sim real;

-- 0. undo the previous run
UPDATE well w SET lease_sheet_id = f.old_sheet_id
FROM   lease_sheet_fix f
WHERE  f.well_id = w.id AND f.action IN ('moved', 'cleared')
  AND  w.lease_sheet_id IS NOT DISTINCT FROM f.new_sheet_id;
TRUNCATE lease_sheet_fix;

-- 1. each number-matched link, with the well's own RRC lease name and the
--    name of any lease of the other kind carrying the same number
DROP TABLE IF EXISTS _sheet_chk;
CREATE TEMP TABLE _sheet_chk AS
SELECT w.id AS well_id, w.county_fips, w.lease_sheet_id AS old_id,
       ltrim(w.rrc_lease_id, '0') AS rrc_no, l.lease_name AS old_name,
       r.lease_name AS rrc_name, o.lease_name AS other_name,
       similarity(upper(coalesce(l.lease_name, '')), upper(coalesce(r.lease_name, ''))) AS old_sim,
       similarity(upper(coalesce(l.lease_name, '')), upper(coalesce(o.lease_name, ''))) AS other_sim
FROM   well w
JOIN   lease_sheet l ON l.id = w.lease_sheet_id
JOIN LATERAL (
    SELECT p.district, p.oil_gas, p.lease_no, p.lease_name
    FROM   well_prod_key k
    JOIN   pdq_lease p ON p.district = k.district AND p.oil_gas = k.oil_gas AND p.lease_no = k.lease_no
    WHERE  k.well_id = w.id AND p.lease_name IS NOT NULL
    ORDER  BY (ltrim(k.lease_no, '0') = ltrim(w.rrc_lease_id, '0')) DESC, p.boe_12 DESC
    LIMIT  1) r ON true
JOIN   pdq_lease o ON o.district = r.district AND o.oil_gas <> r.oil_gas
                  AND ltrim(o.lease_no, '0') = ltrim(w.rrc_lease_id, '0')
                  AND o.lease_name IS NOT NULL
WHERE  w.rrc_lease_id IS NOT NULL
  AND  l.rrc_number = ltrim(w.rrc_lease_id, '0');

-- the sheet is the collision partner's
DROP TABLE IF EXISTS _sheet_bad;
CREATE TEMP TABLE _sheet_bad AS
SELECT * FROM _sheet_chk WHERE other_sim >= 0.3 AND other_sim >= old_sim + 0.15;

DROP TABLE IF EXISTS _sheet_alt;
CREATE TEMP TABLE _sheet_alt AS
SELECT DISTINCT ON (b.well_id) b.well_id, s.id AS new_id, s.lease_name AS new_name,
       similarity(upper(coalesce(s.lease_name, '')), upper(b.rrc_name)) AS new_sim
FROM   _sheet_bad b
JOIN   lease_sheet s ON s.county_fips = b.county_fips AND s.rrc_number = b.rrc_no AND s.id <> b.old_id
ORDER  BY b.well_id, similarity(upper(coalesce(s.lease_name, '')), upper(b.rrc_name)) DESC;

INSERT INTO lease_sheet_fix (well_id, old_sheet_id, new_sheet_id, rrc_name, old_sheet_name,
                             new_sheet_name, old_sim, new_sim, action, other_name, other_sim)
SELECT b.well_id, b.old_id,
       CASE WHEN a.new_sim > b.old_sim THEN a.new_id END,
       b.rrc_name, b.old_name,
       CASE WHEN a.new_sim > b.old_sim THEN a.new_name END,
       b.old_sim, a.new_sim,
       CASE WHEN a.new_sim > b.old_sim THEN 'moved' ELSE 'cleared' END,
       b.other_name, b.other_sim
FROM   _sheet_bad b LEFT JOIN _sheet_alt a USING (well_id);

UPDATE well w SET lease_sheet_id = f.new_sheet_id
FROM   lease_sheet_fix f
WHERE  f.well_id = w.id AND w.lease_sheet_id = f.old_sheet_id;
ANALYZE well;

-- what changed
SELECT count(*) AS links_with_a_collision_partner,
       count(*) FILTER (WHERE well_id IN (SELECT well_id FROM _sheet_bad)) AS sheet_is_partners
FROM   _sheet_chk;
SELECT action, count(*) AS wells FROM lease_sheet_fix GROUP BY action ORDER BY action;
SELECT rrc_name AS wells_own_lease, other_name AS same_number_other_kind, old_sheet_name AS sheet,
       new_sheet_name, action
FROM   lease_sheet_fix ORDER BY random() LIMIT 25;
