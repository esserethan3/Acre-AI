-- RRC production from the PDQ dump: oil leases AND gas wells.
--
-- Source: PDQ_DSV.zip, the Commission's monthly Production Data Query dump
-- (https://mft.rrc.texas.gov/link/1f5ddb8d-329a-4459-b7f8-177b4f5ee60d).
-- load/pdq_extract.py reads two of its tables:
--
--   OG_LEASE_CYCLE      one row per lease (oil) or gas well (gas) per month
--   OG_WELL_COMPLETION  every completion's API number against its lease / gas ID
--
-- This supersedes 012/013 (lease_production, oil leases only). Three things to
-- know before reading a number out of here:
--
-- 1. The key is (district, oil_gas, lease_no). An oil lease number and a gas
--    well ID can be the same six digits in the same district; they are
--    different things. 013 joined on district + number alone.
-- 2. A gas "lease" is one gas well, so its volume belongs to that well exactly.
--    An oil lease's volume is shared equally by the wells completed on it,
--    because the RRC publishes no per-well allocation for oil leases.
-- 3. Districts are stored as the RRC label (08, 8A, 7C ...), translated from
--    PDQ's own 01-14 numbering by the extractor.

\set ON_ERROR_STOP on

CREATE TABLE IF NOT EXISTS pdq_month (
    district  text     NOT NULL,
    oil_gas   char(1)  NOT NULL,          -- O = oil lease, G = gas well
    lease_no  char(6)  NOT NULL,          -- oil lease number or gas well ID
    month     date     NOT NULL,
    oil_bbl   bigint   NOT NULL DEFAULT 0,
    gas_mcf   bigint   NOT NULL DEFAULT 0,   -- gas-well gas (G)
    cond_bbl  bigint   NOT NULL DEFAULT 0,   -- condensate (G)
    csgd_mcf  bigint   NOT NULL DEFAULT 0,   -- casinghead gas (O)
    PRIMARY KEY (district, oil_gas, lease_no, month)
);
CREATE INDEX IF NOT EXISTS pdq_month_month_idx ON pdq_month (month);

-- One row per lease / gas well: names from the newest month, plus trailing
-- twelve-month and whole-window totals so rollups are an index join.
CREATE TABLE IF NOT EXISTS pdq_lease (
    district      text    NOT NULL,
    oil_gas       char(1) NOT NULL,
    lease_no      char(6) NOT NULL,
    lease_name    text,
    operator_no   text,
    operator_name text,
    field_no      text,
    field_name    text,
    gas_well_no   text,
    oil_12        bigint NOT NULL DEFAULT 0,
    gas_12        bigint NOT NULL DEFAULT 0,
    cond_12       bigint NOT NULL DEFAULT 0,
    csgd_12       bigint NOT NULL DEFAULT 0,
    boe_12        bigint NOT NULL DEFAULT 0,   -- oil + condensate + (gas + casinghead) / 6
    oil_total     bigint NOT NULL DEFAULT 0,
    gas_total     bigint NOT NULL DEFAULT 0,
    cond_total    bigint NOT NULL DEFAULT 0,
    csgd_total    bigint NOT NULL DEFAULT 0,
    first_month   date,
    last_month    date,
    months_prod   integer NOT NULL DEFAULT 0,
    PRIMARY KEY (district, oil_gas, lease_no)
);
CREATE INDEX IF NOT EXISTS pdq_lease_boe_idx ON pdq_lease (district, boe_12 DESC);

CREATE TABLE IF NOT EXISTS pdq_well (
    api8            char(8) NOT NULL,
    district        text    NOT NULL,
    oil_gas         char(1) NOT NULL,
    lease_no        char(6) NOT NULL,
    well_no         text,
    wellbore_shutin text,             -- YYYYMM, 000000 when not shut in
    well_shutin     text,
    status_14b2     text,
    location_code   text              -- L land, B bay, O offshore ...
);
CREATE INDEX IF NOT EXISTS pdq_well_api_idx ON pdq_well (api8);
CREATE INDEX IF NOT EXISTS pdq_well_key_idx ON pdq_well (district, oil_gas, lease_no);

CREATE TABLE IF NOT EXISTS stage_pdq_month (LIKE pdq_month);
CREATE TABLE IF NOT EXISTS stage_pdq_lease (
    district text, oil_gas char(1), lease_no char(6), lease_name text, operator_no text,
    operator_name text, field_no text, field_name text, gas_well_no text);
CREATE TABLE IF NOT EXISTS stage_pdq_well (LIKE pdq_well);

-- Production columns: prod_gas_12 is ALL gas (casinghead + gas-well gas); the
-- split is kept beside it. BOE counts condensate with oil.
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_cond_12    bigint;
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_csgd_12    bigint;
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_gaswell_12 bigint;
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_kind       text;     -- O, G or OG
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_leases     text;     -- '08-O-012345' list
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_match      text;     -- api or lease_id

ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS prod_cond_12 bigint;
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS gas_wells_producing integer NOT NULL DEFAULT 0;
ALTER TABLE county ADD COLUMN IF NOT EXISTS prod_cond_12 bigint;

-- How each well's production is shared among survey tracts. A horizontal well
-- is split across the tracts its lateral crosses, by footage (filled by
-- 026b_lateral_split.sql); every other well sits wholly on its surface tract.
CREATE TABLE IF NOT EXISTS well_tract_share (
    well_id  bigint  NOT NULL,
    tract_id bigint  NOT NULL,
    feet     numeric,
    share    numeric NOT NULL,
    how      text    NOT NULL DEFAULT 'lateral',
    PRIMARY KEY (well_id, tract_id)
);
CREATE INDEX IF NOT EXISTS well_tract_share_tract_idx ON well_tract_share (tract_id);

CREATE OR REPLACE VIEW v_well_tract AS
SELECT well_id, tract_id, share, how FROM well_tract_share
UNION ALL
SELECT w.id, w.tract_id, 1.0, 'surface'
FROM   well w
WHERE  w.tract_id IS NOT NULL
  AND  NOT EXISTS (SELECT 1 FROM well_tract_share s WHERE s.well_id = w.id);
