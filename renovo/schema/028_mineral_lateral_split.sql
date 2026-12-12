-- Spread mineral interests over the tracts their lease's laterals cross.
--
-- 015_link_minerals.sql puts each mineral interest on ONE tract: the abstract
-- the roll prints, else the tract holding most of the lease's wells' surface
-- locations. For a horizontal unit that is wrong in a systematic way: a unit
-- of two sections has its whole owner list printed against one abstract
-- (often the first, or the pad section), so that tract carries the unit's full
-- royalty value and the section the laterals actually drain carries none.
-- Martin Blk 35 is the worked example: the Cassidy units drill Sec 35 and 30
-- from a pad on Sec 4, and the roll books all of it to A-776 (Sec 4).
--
-- Rule, statewide, for every lease sheet whose wells include a horizontal
-- with a mapped lateral (026b):
--   the lease's footprint = its wells' tract shares (v_well_tract), weighted by
--   each well's 12-month BOE (equal weights when the lease reported nothing);
--   every interest on that sheet is spread over the footprint in proportion.
-- Every other interest keeps 015's single tract at share 1.
--
-- This changes only WHERE value sits, not how much: each interest's val_ri is
-- 015's figure, and its shares sum to 1, so county totals stay put (apart from
-- interests 015 could not place at all, which a footprint now places).
--
-- mineral_interest.tract_id is set to the interest's largest share, so screens
-- that read it still see a sensible tract; rollups and owner lists read
-- interest_tract_share. Run after 015 (and 027), and after any 026b reload.
-- Before/after tract values are kept in mineral_split_before for comparison.

\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;   -- Docker's 64 MB /dev/shm is too small for parallel hash joins here

CREATE TABLE IF NOT EXISTS interest_tract_share (
    interest_id bigint  NOT NULL,
    tract_id    bigint  NOT NULL,
    share       numeric NOT NULL,
    how         text    NOT NULL,          -- roll (015's tract) or lateral
    PRIMARY KEY (interest_id, tract_id)
);
CREATE INDEX IF NOT EXISTS interest_tract_share_tract_idx ON interest_tract_share (tract_id);

-- snapshot of 015's tract values, taken on the first run only (drop the table
-- after a fresh 015 to re-take it)
CREATE TABLE IF NOT EXISTS mineral_split_before AS
SELECT id AS tract_id, county_fips, abstract_label, owners, interests, val_ri, val_wi, val_total
FROM   survey_tract WHERE coalesce(val_total, 0) <> 0 OR coalesce(owners, 0) <> 0;

-- 015's own placement, remembered so a re-run starts from it and not from the
-- previous run's "largest share"
CREATE TABLE IF NOT EXISTS interest_roll_tract (interest_id bigint PRIMARY KEY, tract_id bigint);
INSERT INTO interest_roll_tract
SELECT id, tract_id FROM mineral_interest
ON CONFLICT (interest_id) DO NOTHING;
-- 015 re-run since the last 028: wherever an interest's tract is no longer the
-- largest share 028 gave it, 015 has placed it afresh, so that is the roll tract
UPDATE interest_roll_tract r SET tract_id = i.tract_id
FROM   mineral_interest i
LEFT   JOIN (SELECT DISTINCT ON (interest_id) interest_id, tract_id
             FROM interest_tract_share ORDER BY interest_id, share DESC, tract_id) p
       ON p.interest_id = i.id
WHERE  i.id = r.interest_id
  AND  i.tract_id IS DISTINCT FROM coalesce(p.tract_id, r.tract_id);
-- ids that no longer exist go
DELETE FROM interest_roll_tract r WHERE NOT EXISTS (SELECT 1 FROM mineral_interest i WHERE i.id = r.interest_id);

-- 1. each lease sheet's footprint from its wells -----------------------------------
DROP TABLE IF EXISTS _lease_fp;
CREATE TEMP TABLE _lease_fp AS
WITH lw AS (
    SELECT w.lease_sheet_id, w.id AS well_id, coalesce(w.prod_boe_12, 0) AS boe,
           bool_or(vt.how = 'lateral') OVER (PARTITION BY w.lease_sheet_id) AS has_lateral,
           sum(coalesce(w.prod_boe_12, 0)) OVER (PARTITION BY w.lease_sheet_id) AS lease_boe,
           vt.tract_id, vt.share
    FROM   well w
    JOIN   lease_sheet ls  ON ls.id = w.lease_sheet_id
    JOIN   v_well_tract vt ON vt.well_id = w.id
    -- a county's roll values only its own part of a unit that crosses the line
    JOIN   survey_tract st ON st.id = vt.tract_id AND st.county_fips = ls.county_fips
    WHERE  w.lease_sheet_id IS NOT NULL
)
SELECT lease_sheet_id, tract_id,
       sum(share * CASE WHEN lease_boe > 0 THEN boe ELSE 1 END) AS wgt
FROM   lw
WHERE  has_lateral
GROUP  BY lease_sheet_id, tract_id;

DELETE FROM _lease_fp WHERE wgt <= 0;
-- normalise per lease
UPDATE _lease_fp f SET wgt = f.wgt / x.tot
FROM  (SELECT lease_sheet_id, sum(wgt) AS tot FROM _lease_fp GROUP BY 1) x
WHERE  x.lease_sheet_id = f.lease_sheet_id;
CREATE INDEX ON _lease_fp (lease_sheet_id);
ANALYZE _lease_fp;

-- 2. interest -> tract shares ---------------------------------------------------------
TRUNCATE interest_tract_share;

-- the county test from 015: a sheet that names a neighbouring county is that
-- county's lease and is not spread over this county's grid
INSERT INTO interest_tract_share (interest_id, tract_id, share, how)
SELECT i.id, f.tract_id, f.wgt, 'lateral'
FROM   mineral_interest i
JOIN   lease_sheet l ON l.id = i.lease_sheet_id
JOIN   county c      ON c.fips = i.county_fips
JOIN   _lease_fp f   ON f.lease_sheet_id = i.lease_sheet_id
WHERE  l.rrc_county_code IS NULL OR l.rrc_county_code = ltrim(c.rrc, '0');

INSERT INTO interest_tract_share (interest_id, tract_id, share, how)
SELECT r.interest_id, r.tract_id, 1.0, 'roll'
FROM   interest_roll_tract r
WHERE  r.tract_id IS NOT NULL
  AND  NOT EXISTS (SELECT 1 FROM interest_tract_share s WHERE s.interest_id = r.interest_id);
ANALYZE interest_tract_share;

-- primary tract = largest share
UPDATE mineral_interest i SET tract_id = p.tract_id
FROM  (SELECT DISTINCT ON (interest_id) interest_id, tract_id
       FROM interest_tract_share ORDER BY interest_id, share DESC, tract_id) p
WHERE  p.interest_id = i.id AND i.tract_id IS DISTINCT FROM p.tract_id;
ANALYZE mineral_interest;

-- 3. interest values (015 step 5, unchanged in substance) ------------------------------
WITH lease_total AS (
    SELECT lease_sheet_id, sum(decimal_interest) AS total
    FROM   mineral_interest
    WHERE  lease_sheet_id IS NOT NULL AND tract_id IS NOT NULL
    GROUP  BY lease_sheet_id
)
UPDATE mineral_interest i
SET    val_ri = round(l.ri_value * (i.decimal_interest / lt.total))
FROM   lease_sheet l
JOIN   lease_total lt ON lt.lease_sheet_id = l.id
WHERE  l.id = i.lease_sheet_id AND i.tract_id IS NOT NULL AND lt.total > 0;

-- owner totals (015 step 6) pick up interests a footprint has newly placed
UPDATE mineral_owner o
SET    interests = s.n, decimal_total = s.dec, val_ri = s.val
FROM ( SELECT owner_id, count(*) n, sum(decimal_interest) dec, sum(coalesce(val_ri, 0)) val
       FROM   mineral_interest GROUP BY owner_id) s
WHERE  s.owner_id = o.id;

-- 4. tract rollups through the shares --------------------------------------------------
UPDATE survey_tract SET owners = NULL, interests = NULL, entities = NULL, in_state = NULL,
                        absentee_pct = NULL, val_ri = NULL, ri_per_owner = NULL, decimal_total = NULL,
                        val_wi = NULL, val_88 = NULL, ann_oil_bbl = NULL, ann_gas_mcf = NULL,
                        opex = NULL, wi_net_revenue = NULL, val_total = NULL
WHERE  id IN (SELECT tract_id FROM mineral_split_before)
   OR  id IN (SELECT DISTINCT tract_id FROM interest_tract_share);

UPDATE survey_tract t
SET    owners        = s.owners,
       interests     = s.interests,
       entities      = s.entities,
       in_state      = s.in_state,
       absentee_pct  = round(100.0 * (s.owners - s.in_state) / NULLIF(s.owners, 0), 2),
       val_ri        = s.val_ri,
       ri_per_owner  = (s.val_ri / NULLIF(s.owners, 0))::bigint,
       decimal_total = s.dec
FROM ( SELECT x.tract_id,
              count(DISTINCT i.owner_id) owners,
              count(*) interests,
              count(DISTINCT i.owner_id) FILTER (WHERE o.is_entity) entities,
              count(DISTINCT i.owner_id) FILTER (WHERE o.state_abbr = 'TX') in_state,
              round(sum(coalesce(i.val_ri, 0) * x.share))::bigint val_ri,
              sum(i.decimal_interest * x.share) dec
       FROM   interest_tract_share x
       JOIN   mineral_interest i ON i.id = x.interest_id
       JOIN   mineral_owner o    ON o.id = i.owner_id
       GROUP  BY x.tract_id) s
WHERE  s.tract_id = t.id;

WITH lease_total AS (
    SELECT lease_sheet_id, sum(decimal_interest) AS total
    FROM   mineral_interest
    WHERE  lease_sheet_id IS NOT NULL AND tract_id IS NOT NULL
    GROUP  BY lease_sheet_id
),
alloc AS (
    SELECT x.tract_id,
           i.decimal_interest / lt.total * x.share AS share,
           l.wi_value, l.value_88,
           y.oil_bbl, y.gas_mcf, y.operating_exp, y.wi_net
    FROM   interest_tract_share x
    JOIN   mineral_interest i ON i.id = x.interest_id
    JOIN   lease_sheet l  ON l.id = i.lease_sheet_id
    JOIN   lease_total lt ON lt.lease_sheet_id = l.id AND lt.total > 0
    LEFT   JOIN lease_year y ON y.lease_sheet_id = l.id AND y.year_index = 1
)
UPDATE survey_tract t
SET    val_wi         = s.wi,
       val_88         = s.v88,
       ann_oil_bbl    = s.oil,
       ann_gas_mcf    = s.gas,
       opex           = s.opex,
       wi_net_revenue = s.winet
FROM ( SELECT tract_id,
              round(sum(wi_value      * share))::bigint AS wi,
              round(sum(value_88      * share))::bigint AS v88,
              round(sum(coalesce(oil_bbl, 0)       * share))::bigint AS oil,
              round(sum(coalesce(gas_mcf, 0)       * share))::bigint AS gas,
              round(sum(coalesce(operating_exp, 0) * share))::bigint AS opex,
              round(sum(coalesce(wi_net, 0)        * share))::bigint AS winet
       FROM   alloc GROUP BY tract_id) s
WHERE  s.tract_id = t.id;

UPDATE survey_tract
SET    val_total = coalesce(val_ri, 0) + coalesce(val_wi, 0)
WHERE  id IN (SELECT tract_id FROM mineral_split_before)
   OR  id IN (SELECT DISTINCT tract_id FROM interest_tract_share);

-- 5. county rollups ---------------------------------------------------------------------
UPDATE county c SET
    val_ri    = coalesce((SELECT sum(val_ri)    FROM survey_tract WHERE county_fips = c.fips), 0),
    val_wi    = coalesce((SELECT sum(val_wi)    FROM survey_tract WHERE county_fips = c.fips), 0),
    val_total = coalesce((SELECT sum(val_total) FROM survey_tract WHERE county_fips = c.fips), 0),
    mineral_placed_pct = (SELECT round(100.0 * count(*) FILTER (WHERE tract_id IS NOT NULL)
                                       / NULLIF(count(*), 0), 1)
                          FROM mineral_interest WHERE county_fips = c.fips)
WHERE  EXISTS (SELECT 1 FROM mineral_interest m WHERE m.county_fips = c.fips);
ANALYZE survey_tract; ANALYZE county;

-- 6. before / after ----------------------------------------------------------------------
SELECT count(DISTINCT interest_id) FILTER (WHERE how = 'lateral') AS interests_spread,
       count(DISTINCT interest_id) FILTER (WHERE how = 'roll')    AS interests_single,
       (SELECT count(*) FROM _lease_fp) AS lease_tract_rows,
       (SELECT count(DISTINCT lease_sheet_id) FROM _lease_fp) AS leases_spread
FROM   interest_tract_share;

SELECT c.name,
       sum(b.val_ri) AS ri_before, (SELECT sum(val_ri) FROM survey_tract t WHERE t.county_fips = c.fips) AS ri_after,
       (SELECT count(*) FROM survey_tract t WHERE t.county_fips = c.fips AND coalesce(t.val_ri, 0) > 0) AS tracts_with_ri_after,
       count(*) FILTER (WHERE b.val_ri > 0) AS tracts_with_ri_before
FROM   county c LEFT JOIN mineral_split_before b ON b.county_fips = c.fips
WHERE  EXISTS (SELECT 1 FROM mineral_interest m WHERE m.county_fips = c.fips)
GROUP  BY c.fips, c.name ORDER BY ri_after DESC NULLS LAST;

SELECT t.abstract_label, b.val_ri AS ri_before, t.val_ri AS ri_after,
       b.owners AS owners_before, t.owners AS owners_after
FROM   survey_tract t LEFT JOIN mineral_split_before b ON b.tract_id = t.id
WHERE  t.county_fips = '48317' AND t.abstract_label IN ('A-776', 'A-82', 'A-1020', 'A-1189', 'A-740');

-- biggest movers
SELECT c.name, t.abstract_label, t.survey_name, t.block, t.section,
       coalesce(b.val_ri, 0) AS ri_before, coalesce(t.val_ri, 0) AS ri_after
FROM   survey_tract t
JOIN   county c ON c.fips = t.county_fips
LEFT   JOIN mineral_split_before b ON b.tract_id = t.id
WHERE  EXISTS (SELECT 1 FROM mineral_interest m WHERE m.county_fips = c.fips)
ORDER  BY abs(coalesce(t.val_ri, 0) - coalesce(b.val_ri, 0)) DESC
LIMIT  15;
