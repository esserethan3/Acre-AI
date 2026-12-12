-- RRC lease production: monthly oil and casinghead gas, by district and lease.
--
-- Source: RRC_Production_Data.csv, the Commission's PDQ oil-lease extract.
-- Two things about it are worth knowing before reading any number out of here.
--
-- 1. It is OIL LEASES ONLY. Gas-well production reports on a different schedule
--    under a different identifier and is not in this file, so a dry-gas lease
--    shows nothing here and that is the data, not a bug.
-- 2. Its district column is PDQ's own numbering, 01-14, which is NOT the RRC
--    district label. The loader translates; see load_production.py.

\set ON_ERROR_STOP on

CREATE TABLE IF NOT EXISTS lease_production (
    district  text     NOT NULL,          -- RRC label: 01-06, 6E, 7B, 7C, 08, 8A, 09, 10
    lease_no  char(6)  NOT NULL,
    month     date     NOT NULL,          -- first of the production month
    oil_bbl   bigint   NOT NULL DEFAULT 0,
    gas_mcf   bigint   NOT NULL DEFAULT 0,
    PRIMARY KEY (district, lease_no, month)
);

-- One row per lease, so the well and tract rollups are an index join rather
-- than an aggregate over two million rows every time.
CREATE TABLE IF NOT EXISTS lease_production_summary (
    district    text    NOT NULL,
    lease_no    char(6) NOT NULL,
    oil_12      bigint  NOT NULL DEFAULT 0,   -- trailing 12 months
    gas_12      bigint  NOT NULL DEFAULT 0,
    boe_12      bigint  NOT NULL DEFAULT 0,   -- oil + gas/6, the usual convention
    oil_total   bigint  NOT NULL DEFAULT 0,   -- whole file, currently 24 months
    gas_total   bigint  NOT NULL DEFAULT 0,
    first_month date,
    last_month  date,
    months_prod integer NOT NULL DEFAULT 0,   -- months with any volume
    PRIMARY KEY (district, lease_no)
);

CREATE INDEX IF NOT EXISTS lease_production_month_idx
    ON lease_production (month);
CREATE INDEX IF NOT EXISTS lease_prod_summary_boe_idx
    ON lease_production_summary (district, boe_12 DESC);

-- Production columns on the well. Kept separate from ann_oil_bbl on
-- survey_tract, which is CAD-appraised first-year volume and a different thing
-- entirely: one is what the appraiser assumed, this is what was reported.
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_oil_12 bigint;
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_gas_12 bigint;
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_boe_12 bigint;
ALTER TABLE well ADD COLUMN IF NOT EXISTS prod_last   date;

ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS prod_oil_12 bigint;
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS prod_gas_12 bigint;
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS wells_producing integer NOT NULL DEFAULT 0;

ALTER TABLE county ADD COLUMN IF NOT EXISTS prod_oil_12 bigint;
ALTER TABLE county ADD COLUMN IF NOT EXISTS prod_gas_12 bigint;

CREATE INDEX IF NOT EXISTS well_prod_idx ON well (county_fips, prod_boe_12 DESC);
CREATE INDEX IF NOT EXISTS tract_vol12_idx ON survey_tract (county_fips, vol12 DESC);
