-- Surface values from the CAD's own real-property roll.
--
-- StratMap is the parcel geometry source and it carries owner names everywhere,
-- but 75 of 253 counties submit their value columns as zero -- 1.53 million
-- parcels, and eleven of the twenty-one Permian counties, Martin among them.
-- The county's certified real and personal property roll has the values, keyed
-- on the same Prop_ID the parcel shapefile carries.
--
-- Two provenance columns, because a sheet that shows a surface value has to be
-- able to say where it came from and for which tax year.

\set ON_ERROR_STOP on

ALTER TABLE parcel ADD COLUMN IF NOT EXISTS value_source text;
ALTER TABLE parcel ADD COLUMN IF NOT EXISTS value_year   text;
ALTER TABLE parcel ADD COLUMN IF NOT EXISTS ag_value     bigint;
ALTER TABLE parcel ADD COLUMN IF NOT EXISTS category     text;

-- the loader joins on (county_fips, prop_id); without this it is a seq scan
-- over 13.3 million rows per county.
CREATE INDEX IF NOT EXISTS parcel_prop_idx ON parcel (county_fips, prop_id);

-- county-level rollup so coverage is a disclosed number rather than a guess
ALTER TABLE county ADD COLUMN IF NOT EXISTS parcels_valued integer;
ALTER TABLE county ADD COLUMN IF NOT EXISTS parcel_val_total bigint;

-- Added after the first dry run, which exposed two things the Martin file alone
-- could not show.
--
-- 1. Ownership_Sequence. A parcel held in undivided interests is one account
--    with several rows, each carrying that owner's SHARE of the acreage and the
--    value -- Sterling parcel 1004 is five rows summing to 673 acres and
--    $175,518. Martin's roll has no undivided interests, so every row was
--    sequence 1 and the split never appeared. Taking the largest row, as the
--    loader first did, would have thrown away most of the value.
--
-- 2. One account, several polygons. StratMap splits a single account's land
--    into as many polygons as it has pieces -- one Reagan account covers 154 of
--    them, and 4,573 of Upton's 7,882 parcels share an id with another. Writing
--    the account total onto each polygon and summing counts it once per piece.
--
-- So market_value holds this polygon's APPORTIONED share, weighted by acreage,
-- which makes sum(market_value) correct anywhere it is used. account_value
-- keeps the CAD's own figure for the whole account, which is what a parcel
-- popup should show, and prop_polygons says how many pieces it is spread over.
ALTER TABLE parcel ADD COLUMN IF NOT EXISTS account_value  bigint;
ALTER TABLE parcel ADD COLUMN IF NOT EXISTS prop_polygons  smallint;
ALTER TABLE parcel ADD COLUMN IF NOT EXISTS owner_count    smallint;
