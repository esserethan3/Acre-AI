-- Mineral coverage by county. Run after 015_link_minerals.sql (or 005_link.sql).
--     docker compose exec -T db psql -U permian -d permian -f /schema/coverage.sql
--
-- Two placement percentages, because the plain one is misleading.
--
-- A CAD roll carries leases that lie in a NEIGHBOURING county: Dawson CAD
-- appraises the Martin-county part of Klondike ISD, Loving CAD the Winkler and
-- Ward edges of its districts. Those records name the other county's survey
-- grid, so 005/015 deliberately refuse to place them -- and the neighbour's own
-- roll already carries them (1,161 of Dawson's 1,162 Martin-coded lease sheets
-- appear in Martin's roll, 1,157 of them at an identical appraised value).
-- Placing them would double-count the basin.
--
-- So "placed_pct" reads 51.9% for Dawson, which looks like a hole and is not.
-- in_county_pct is the honest figure: placement measured against the records
-- this county's grid can actually hold. nbr_county says how many were set
-- aside, so the exclusion is a disclosed number rather than an invisible one.
\pset numericlocale on

WITH i AS (
    SELECT i.county_fips,
           count(*)                            AS interests,
           count(i.tract_id)                   AS placed,
           count(*) FILTER (WHERE l.rrc_county_code IS NOT NULL
                              AND l.rrc_county_code <> ltrim(c.rrc, '0'))
                                               AS nbr_county,
           count(i.tract_id) FILTER (WHERE l.rrc_county_code IS NOT NULL
                              AND l.rrc_county_code <> ltrim(c.rrc, '0'))
                                               AS nbr_placed
    FROM   mineral_interest i
    JOIN   county c           ON c.fips = i.county_fips
    LEFT   JOIN lease_sheet l ON l.id    = i.lease_sheet_id
    GROUP  BY 1
)
SELECT c.name,
       c.mineral_owners     AS owners,
       i.interests,
       c.mineral_placed_pct AS placed_pct,
       i.nbr_county,
       round(100.0 * (i.placed - i.nbr_placed)
             / NULLIF(i.interests - i.nbr_county, 0), 1) AS in_county_pct,
       c.val_ri, c.val_wi, c.val_total,
       round(100.0 * c.val_wi / NULLIF(c.val_total, 0))  AS pct_wi
FROM   county c
JOIN   i ON i.county_fips = c.fips
WHERE  c.has_mineral_roll
ORDER  BY c.val_total DESC NULLS LAST;

-- the same numbers as one line, so a load can be compared at a glance
WITH i AS (
    SELECT i.county_fips,
           count(*)          AS interests,
           count(i.tract_id) AS placed,
           count(*) FILTER (WHERE l.rrc_county_code IS NOT NULL
                              AND l.rrc_county_code <> ltrim(c.rrc, '0'))
                             AS nbr_county,
           count(i.tract_id) FILTER (WHERE l.rrc_county_code IS NOT NULL
                              AND l.rrc_county_code <> ltrim(c.rrc, '0'))
                             AS nbr_placed
    FROM   mineral_interest i
    JOIN   county c           ON c.fips = i.county_fips
    LEFT   JOIN lease_sheet l ON l.id    = i.lease_sheet_id
    GROUP  BY 1
)
SELECT count(*)                  AS counties,
       sum(c.mineral_owners)     AS owners,
       sum(i.interests)          AS interests,
       round(100.0 * sum(i.placed) / NULLIF(sum(i.interests), 0), 1)
                                 AS placed_pct,
       sum(i.nbr_county)         AS nbr_county,
       round(100.0 * sum(i.placed - i.nbr_placed)
             / NULLIF(sum(i.interests - i.nbr_county), 0), 1)
                                 AS in_county_pct,
       sum(c.val_ri)             AS val_ri,
       sum(c.val_wi)             AS val_wi,
       sum(c.val_total)          AS val_total
FROM   county c
JOIN   i ON i.county_fips = c.fips
WHERE  c.has_mineral_roll;
