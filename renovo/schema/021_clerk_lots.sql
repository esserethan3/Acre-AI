-- Permian mineral platform -- town lots and subdivision blocks
--
-- Residential and town property is described by subdivision, block and lot
-- ("LOTS 1-2 BLK 7 OT"), never by a survey section, so instrument_legal cannot
-- place it. instrument_lot holds one row per lot an instrument names; the
-- subscriber app matches a parcel's own legal description against it.
--
-- sub_key is the normalised subdivision name ('OT STANTON' and 'ORIGINAL
-- TOWN ADDN' both -> 'ORIGINAL TOWN'); town keeps Stanton apart from Ackerly
-- when a description names one. Safe to re-run.

\set ON_ERROR_STOP on
BEGIN;

CREATE TABLE IF NOT EXISTS instrument_lot (
    instrument_id bigint  NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    seq           integer NOT NULL,
    lot           text    NOT NULL,
    part          boolean NOT NULL DEFAULT false,   -- "N/33' LOT 11": a piece of the lot
    block         text    NOT NULL,
    subdivision   text,                             -- as written
    sub_key       text    NOT NULL,
    town          text
);
CREATE INDEX IF NOT EXISTS instrument_lot_key_idx  ON instrument_lot (block, lot, sub_key);
CREATE INDEX IF NOT EXISTS instrument_lot_inst_idx ON instrument_lot (instrument_id);
CREATE INDEX IF NOT EXISTS instrument_lot_trgm_idx ON instrument_lot USING gin (sub_key gin_trgm_ops);

CREATE UNLOGGED TABLE IF NOT EXISTS stage_lot (
    county_fips char(5), series text, inst_key text, seq integer, lot text,
    part boolean, block text, subdivision text, sub_key text, town text);

COMMIT;
