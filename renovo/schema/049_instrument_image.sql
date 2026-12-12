-- Per-document page images (counties whose clerk delivers one image file per recorded document, e.g. Winkler's
-- multi-page TIFFs). rel_path is relative to the county's clerk root (clerk/counties/<slug>.yaml `root`).
CREATE TABLE IF NOT EXISTS instrument_image (
    instrument_id bigint PRIMARY KEY REFERENCES instrument(id) ON DELETE CASCADE,
    county_fips   char(5) NOT NULL,
    rel_path      text NOT NULL,
    pages         int,
    related_doc   text);
CREATE INDEX IF NOT EXISTS instrument_image_county ON instrument_image (county_fips);
CREATE UNLOGGED TABLE IF NOT EXISTS stage_image (
    county_fips char(5), series text, inst_key text, rel_path text, pages int, related_doc text);
