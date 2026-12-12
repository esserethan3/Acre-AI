-- Permian mineral platform -- linking and rollups
--
-- Run after every load. This is the work the Python builders used to do with a
-- hand-written grid index; PostGIS does the containment tests itself, correctly
-- on multipart polygons, and the value apportionment becomes one window query.
--
-- Safe to re-run: every step is idempotent.

\set ON_ERROR_STOP on
\timing on

-- 0. statistics ---------------------------------------------------------------
--    A fresh COPY leaves the planner believing these tables are empty, which is
--    enough to turn the joins below into nested loops over hundreds of
--    thousands of rows. Cheap here, decisive for everything after it.
ANALYZE county;
ANALYZE survey_tract;
ANALYZE well;
ANALYZE well_lateral;
ANALYZE parcel;
ANALYZE lease_sheet;
ANALYZE lease_year;
ANALYZE mineral_owner;
ANALYZE mineral_interest;

-- 1. wells -> the survey tract that contains them ---------------------------
--    enable_bitmapscan is off for steps 1 and 2. With it on, the planner ANDs
--    the geometry index against the county index, which means rebuilding a
--    50,000-entry county bitmap once per well -- 1.4 million times statewide.
--    The geometry index alone returns a handful of candidates; county is then
--    a free recheck on the heap tuple.
SET enable_bitmapscan = off;

UPDATE well w
SET    tract_id = t.id
FROM   survey_tract t
WHERE  t.county_fips = w.county_fips
  AND  ST_Contains(t.geom, w.geom)
  AND  (w.tract_id IS DISTINCT FROM t.id);

-- 2. wells -> the surface parcel that contains them --------------------------
--    LATERAL with LIMIT 1 rather than DISTINCT ON over the whole join: parcels
--    overlap in the CAD data, so we want the smallest containing one, but the
--    DISTINCT ON form materialises every match statewide and sorts eleven
--    million rows to discard all but 1.4 million of them. This stops at the
--    first row per well. Ties break on id so a re-run is stable.
UPDATE well w
SET    parcel_id = pick.id
FROM   well w2
CROSS  JOIN LATERAL (
         SELECT p.id
         FROM   parcel p
         WHERE  ST_Contains(p.geom, w2.geom)
           AND  p.county_fips = w2.county_fips
         ORDER  BY p.acres NULLS LAST, p.id
         LIMIT  1) pick
WHERE  w.id = w2.id
  AND  (w.parcel_id IS DISTINCT FROM pick.id);

RESET enable_bitmapscan;

-- 3. wells -> the lease sheet that values them -------------------------------
--    GAS_RRCID from rrc_api_master is an exact key into lease_sheet.rrc_number
--    and matches roughly three quarters of wells. Lease-name matching only
--    reaches about 43%, so it is the fallback, and only where a name is
--    unambiguous within the county.
UPDATE well w
SET    lease_sheet_id = l.id
FROM ( SELECT DISTINCT ON (county_fips, rrc_number) county_fips, rrc_number, id
       FROM   lease_sheet WHERE rrc_number IS NOT NULL
       ORDER  BY county_fips, rrc_number, ri_value DESC, id) l
WHERE  l.county_fips = w.county_fips
  AND  l.rrc_number  = ltrim(w.rrc_lease_id, '0')
  AND  w.rrc_lease_id IS NOT NULL;

WITH unique_name AS (
    SELECT county_fips, lease_name_norm, min(id) AS sheet_id
    FROM   lease_sheet
    WHERE  lease_name_norm <> ''
    GROUP  BY 1, 2
    HAVING count(*) = 1
)
UPDATE well w
SET    lease_sheet_id = u.sheet_id
FROM   unique_name u
WHERE  u.county_fips     = w.county_fips
  AND  u.lease_name_norm = w.lease_name_norm
  AND  w.lease_sheet_id IS NULL
  AND  w.lease_name_norm <> '';

-- Statistics again. Steps 1-3 just filled columns that were entirely NULL a
-- moment ago, and the planner is still holding the estimates it took before
-- that. Skipping this is what turns the next join into a nested loop.
ANALYZE well;

-- 4. mineral interests -> survey tract ---------------------------------------
--    A CAD roll carries leases that sit in neighbouring counties, and their
--    abstract labels belong to the OTHER county's survey grid. Placing one here
--    would drop a neighbour's lease onto an unrelated same-numbered tract, so a
--    record is only placed when its lease sheet names this county.
WITH tract_pick AS (
    -- when a label repeats inside a county, the largest tract wins
    SELECT DISTINCT ON (county_fips, label_num) county_fips, label_num, id
    FROM   survey_tract
    WHERE  label_num <> ''
    ORDER  BY county_fips, label_num, acres DESC NULLS LAST, id
),
placeable AS (
    SELECT i.id,
           ltrim(i.abstract_label, '0') AS label_num,
           i.county_fips
    FROM   mineral_interest i
    JOIN   county c        ON c.fips = i.county_fips
    LEFT   JOIN lease_sheet l ON l.id = i.lease_sheet_id
    WHERE  i.abstract_label IS NOT NULL
      AND  ( l.rrc_county_code IS NULL
             OR l.rrc_county_code = ltrim(c.rrc, '0') )
)
UPDATE mineral_interest i
SET    tract_id = tp.id
FROM   placeable p
JOIN   tract_pick tp ON tp.county_fips = p.county_fips
                    AND tp.label_num   = p.label_num
WHERE  i.id = p.id;

-- 4b. interests -> tract through the lease's WELLS -------------------------
--     Abstract matching only works where the roll prints an abstract. The PACS
--     counties (Andrews, Gaines, Reeves, Yoakum) never do -- their legal block
--     carries a block and section, and their ABSTRACT_SUBDV file lists real-
--     property subdivisions, not survey abstracts. Crane prints one on 32% of
--     records; Reeves on none.
--
--     The RRC lease number is the durable key instead: the roll carries it, the
--     wells carry it, and the wells are already placed by step 1. So an
--     interest lands on the tract holding most of its lease's wells. That is
--     also better evidence than a label -- it puts ownership where the
--     production actually is, rather than on a same-numbered abstract.
--
--     Runs after the abstract pass, so a printed abstract still wins.
WITH well_tract AS (
    SELECT county_fips, ltrim(rrc_lease_id, '0') AS lease_no, tract_id,
           count(*) AS n
    FROM   well
    WHERE  rrc_lease_id IS NOT NULL AND rrc_lease_id <> ''
      AND  tract_id IS NOT NULL
    GROUP  BY 1, 2, 3
),
pick AS (
    -- the tract with the most of that lease's wells; ties break on id so a
    -- re-run is stable
    SELECT DISTINCT ON (county_fips, lease_no) county_fips, lease_no, tract_id
    FROM   well_tract
    ORDER  BY county_fips, lease_no, n DESC, tract_id
)
UPDATE mineral_interest i
SET    tract_id = p.tract_id
FROM   pick p
WHERE  i.tract_id IS NULL
  AND  i.county_fips = p.county_fips
  AND  i.rrc_number IS NOT NULL
  AND  ltrim(i.rrc_number, '0') = p.lease_no;

-- 4c. interests -> tract by BLOCK and SECTION --------------------------------
--     The third and last placement path, for rolls that print neither an
--     abstract nor a real RRC lease number. Ector is the case: its description
--     reads "T&P T1S BLK 43 SEC 11" and its lease ids are CAD-internal, so
--     157,868 interests had no route to a tract at all.
--
--     block_key strips everything but letters and digits on both sides, because
--     the grid stores the township inside the block ("43 T2S") while a roll
--     writes it separately. Where a block and section name more than one tract,
--     the largest wins -- the same rule step 4 uses for a repeated abstract.
--
--     Runs last, so a printed abstract or a real lease number still wins.
WITH pick AS (
    SELECT DISTINCT ON (county_fips, block_key, section)
           county_fips, block_key, section, id
    FROM   survey_tract
    WHERE  block_key <> '' AND coalesce(section, '') <> ''
    ORDER  BY county_fips, block_key, section, acres DESC NULLS LAST, id
)
UPDATE mineral_interest i
SET    tract_id = p.id
FROM   pick p
WHERE  i.tract_id IS NULL
  AND  i.county_fips = p.county_fips
  AND  i.block_key <> ''
  AND  i.block_key = p.block_key
  AND  i.section   = p.section;

-- The update above set tract_id on hundreds of thousands of rows that were all
-- NULL when this file started. Step 5 filters on exactly that column, so it has
-- to be re-analyzed or the planner believes the filter matches nothing.
ANALYZE mineral_interest;

-- 5. apportion each lease sheet's value across the tracts it touches ---------
--    A sheet values the WHOLE lease. Giving every tract the full figure would
--    inflate the county total, so each record takes the fraction matching its
--    share of that lease's placed royalty decimal.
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
WHERE  l.id = i.lease_sheet_id
  AND  i.tract_id IS NOT NULL
  AND  lt.total > 0;

-- Same reason once more: val_ri was NULL throughout until the statement above.
ANALYZE mineral_interest;

-- 6. owner rollups -----------------------------------------------------------
UPDATE mineral_owner o
SET    interests     = s.n,
       decimal_total = s.dec,
       val_ri        = s.val
FROM ( SELECT owner_id, count(*) n, sum(decimal_interest) dec,
              sum(coalesce(val_ri, 0)) val
       FROM   mineral_interest GROUP BY owner_id) s
WHERE  s.owner_id = o.id;

-- 7. tract rollups -----------------------------------------------------------
UPDATE survey_tract t
SET    wells         = coalesce(w.n, 0),
       wells_plugged = coalesce(w.plugged, 0)
FROM ( SELECT tract_id, count(*) n,
              count(*) FILTER (WHERE plug_date IS NOT NULL) plugged
       FROM   well WHERE tract_id IS NOT NULL GROUP BY tract_id) w
WHERE  w.tract_id = t.id;

UPDATE survey_tract t
SET    owners        = s.owners,
       interests     = s.interests,
       entities      = s.entities,
       in_state      = s.in_state,
       absentee_pct  = round(100.0 * (s.owners - s.in_state) / NULLIF(s.owners, 0), 2),
       val_ri        = s.val_ri,
       ri_per_owner  = (s.val_ri / NULLIF(s.owners, 0))::bigint,
       decimal_total = s.dec
FROM ( SELECT i.tract_id,
              count(DISTINCT i.owner_id) owners,
              count(*) interests,
              count(DISTINCT i.owner_id) FILTER (WHERE o.is_entity) entities,
              count(DISTINCT i.owner_id) FILTER (WHERE o.state_abbr = 'TX') in_state,
              sum(coalesce(i.val_ri, 0)) val_ri,
              sum(i.decimal_interest) dec
       FROM   mineral_interest i
       JOIN   mineral_owner o ON o.id = i.owner_id
       WHERE  i.tract_id IS NOT NULL
       GROUP  BY i.tract_id) s
WHERE  s.tract_id = t.id;

-- working interest, first-year production and expenses, on the same share
WITH lease_total AS (
    SELECT lease_sheet_id, sum(decimal_interest) AS total
    FROM   mineral_interest
    WHERE  lease_sheet_id IS NOT NULL AND tract_id IS NOT NULL
    GROUP  BY lease_sheet_id
),
alloc AS (
    SELECT i.tract_id,
           i.decimal_interest / lt.total          AS share,
           l.wi_value, l.value_88,
           y.oil_bbl, y.gas_mcf, y.operating_exp, y.wi_net
    FROM   mineral_interest i
    JOIN   lease_sheet l  ON l.id = i.lease_sheet_id
    JOIN   lease_total lt ON lt.lease_sheet_id = l.id AND lt.total > 0
    LEFT   JOIN lease_year y ON y.lease_sheet_id = l.id AND y.year_index = 1
    WHERE  i.tract_id IS NOT NULL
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

-- 7c. tract total value ------------------------------------------------------
--     Royalty plus working interest. Kept as a stored column rather than summed
--     on the fly so the tile query stays a straight column read.
UPDATE survey_tract
SET    val_total = coalesce(val_ri, 0) + coalesce(val_wi, 0)
WHERE  val_total IS DISTINCT FROM coalesce(val_ri, 0) + coalesce(val_wi, 0);

-- 8. county rollups ----------------------------------------------------------
UPDATE county c SET
    tracts  = (SELECT count(*) FROM survey_tract WHERE county_fips = c.fips),
    wells   = (SELECT count(*) FROM well         WHERE county_fips = c.fips),
    parcels = (SELECT count(*) FROM parcel       WHERE county_fips = c.fips),
    parcel_market_value = coalesce(
        (SELECT sum(market_value) FROM parcel WHERE county_fips = c.fips), 0),
    mineral_owners    = (SELECT count(*) FROM mineral_owner    WHERE county_fips = c.fips),
    mineral_interests = (SELECT count(*) FROM mineral_interest WHERE county_fips = c.fips),
    val_ri = coalesce((SELECT sum(val_ri) FROM survey_tract WHERE county_fips = c.fips), 0),
    val_wi = coalesce((SELECT sum(val_wi) FROM survey_tract WHERE county_fips = c.fips), 0),
    val_total = coalesce((SELECT sum(val_total) FROM survey_tract WHERE county_fips = c.fips), 0),
    well_in_tract_pct = (SELECT round(100.0 * count(*) FILTER (WHERE tract_id IS NOT NULL)
                                      / NULLIF(count(*), 0), 1)
                         FROM well WHERE county_fips = c.fips),
    well_in_parcel_pct = (SELECT round(100.0 * count(*) FILTER (WHERE parcel_id IS NOT NULL)
                                      / NULLIF(count(*), 0), 1)
                          FROM well WHERE county_fips = c.fips),
    wells_valued_pct = (SELECT round(100.0 * count(*) FILTER (WHERE lease_sheet_id IS NOT NULL)
                                     / NULLIF(count(*), 0), 1)
                        FROM well WHERE county_fips = c.fips),
    mineral_placed_pct = (SELECT round(100.0 * count(*) FILTER (WHERE tract_id IS NOT NULL)
                                       / NULLIF(count(*), 0), 1)
                          FROM mineral_interest WHERE county_fips = c.fips);

ANALYZE;
