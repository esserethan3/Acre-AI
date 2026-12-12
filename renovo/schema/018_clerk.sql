-- Permian mineral platform -- county clerk records (canonical layer)
--
-- One schema for every county's recorded documents, whatever shape the clerk
-- delivered them in. County-specific work lives in db/clerk/ adapters; what
-- lands here is the same for Martin, Midland or any county after them.
--
-- Grain:
--   clerk_source_file   one row per file on a clerk delivery (PDF, XLSX, ...)
--   clerk_volume        one row per recorded volume of a series (DR 7, OPR 849)
--                       with the PDF holding it and its page offset
--   instrument          one row per recorded instrument
--   instrument_party    one row per grantor/grantee name on an instrument
--   instrument_legal    one row per tract a description names (Sec/Blk/Twp)
--   instrument_ref      one row per earlier instrument a description cites
--                       ("REF OPR 855-652", "REF DR 29-479") -- the chain links
--   probate_case        one row per probate cause
--   court_case          one row per district civil cause (parties in an array)
--   clerk_ingest_run    one row per adapter run, for the audit trail
--
-- Provenance: every instrument row says which adapter produced it, from which
-- file and page, how confident it is, and whether a person has checked it.
-- Index text and the recorded document can disagree; both are kept.
--
-- Safe to re-run.

\set ON_ERROR_STOP on
BEGIN;

CREATE TABLE IF NOT EXISTS clerk_source_file (
    id            bigserial PRIMARY KEY,
    county_fips   char(5)  NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    series        text     NOT NULL,          -- DR, OPR, OGL, IDX, OPR_IDX, PRB_IDX ...
    rel_path      text     NOT NULL,          -- path inside the delivery
    fingerprint   text     NOT NULL,          -- size + head/tail hash; cheap, stable
    bytes         bigint,
    pages         integer,
    has_text      boolean,                    -- PDF carries a text layer
    volume        text,                       -- parsed from the file name
    kind          text,                       -- pdf, xlsx, docx, tif ...
    inventoried   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (county_fips, rel_path)
);

CREATE TABLE IF NOT EXISTS clerk_volume (
    county_fips     char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    series          text    NOT NULL,
    volume          text    NOT NULL,
    source_file_id  bigint  REFERENCES clerk_source_file(id) ON DELETE SET NULL,
    pages           integer,
    page_offset     integer NOT NULL DEFAULT 0,   -- pdf_page = recorded_page + offset
    offset_verified boolean NOT NULL DEFAULT false,
    PRIMARY KEY (county_fips, series, volume)
);
COMMENT ON COLUMN clerk_volume.page_offset IS
    'PDF page minus recorded (stamped) page. Martin DR 7 is +6, DR 52 is +2. '
    'Zero unless checked; offset_verified says whether anyone looked.';

-- Instrument types: raw spellings map to one vocabulary. county_fips NULL rows
-- are the shared defaults; a county row overrides them.
CREATE TABLE IF NOT EXISTS inst_type_map (
    county_fips char(5),
    raw         text NOT NULL,
    canonical   text NOT NULL,
    category    text NOT NULL,
    UNIQUE (county_fips, raw)
);

CREATE TABLE IF NOT EXISTS instrument (
    id              bigserial PRIMARY KEY,
    county_fips     char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    series          text    NOT NULL,          -- where the document is recorded
    inst_key        text    NOT NULL,          -- instrument number, else v<vol>p<page>
    inst_number     text,
    volume          text,
    page            text,
    inst_type_raw   text,
    inst_type       text,                      -- canonical
    category        text,                      -- CONVEYANCE, LEASE, POOLING ...
    recorded_date   date,
    instrument_date date,
    description     text,
    grantor_count   integer NOT NULL DEFAULT 0,
    grantee_count   integer NOT NULL DEFAULT 0,
    adapter         text    NOT NULL,          -- which code produced the row
    source_file_id  bigint  REFERENCES clerk_source_file(id) ON DELETE SET NULL,
    source_page     integer,
    confidence      real    NOT NULL DEFAULT 1.0,
    flags           text,                      -- semicolon list from the checks
    reviewed        boolean NOT NULL DEFAULT false,
    UNIQUE (county_fips, series, inst_key)
);
COMMENT ON COLUMN instrument.inst_key IS
    'Natural key inside a county and series. OPR uses the clerk instrument '
    'number; pre-1993 books have none, so the key is v<volume>p<page>.';

CREATE TABLE IF NOT EXISTS instrument_party (
    id            bigserial PRIMARY KEY,
    instrument_id bigint  NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    role          text    NOT NULL CHECK (role IN ('grantor', 'grantee')),
    seq           integer NOT NULL,
    name_raw      text    NOT NULL,
    name_norm     text    NOT NULL,
    is_entity     boolean NOT NULL DEFAULT false,
    UNIQUE (instrument_id, role, name_raw)
);

CREATE TABLE IF NOT EXISTS instrument_legal (
    id            bigserial PRIMARY KEY,
    instrument_id bigint  NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    seq           integer NOT NULL,
    aliquot       text,                        -- "W/2", "NE/4 SE/4"
    section       text,
    block         text,
    township      text,                        -- "T1N", "T2S"
    survey        text,                        -- "T&P RR", "B&C", "ULS"
    abstract      text,                        -- number only
    acres         numeric(12,2),
    block_key     text GENERATED ALWAYS AS (
                      regexp_replace(upper(coalesce(block, '') || coalesce(township, '')),
                                     '[^A-Z0-9]', '', 'g')) STORED,
    tract_id      bigint REFERENCES survey_tract(id) ON DELETE SET NULL,
    match_method  text                         -- abstract | block_section
);

CREATE TABLE IF NOT EXISTS instrument_ref (
    instrument_id bigint NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    ref_series    text   NOT NULL,             -- OPR, DR, OGL, DT ...
    ref_volume    text   NOT NULL,
    ref_page      text   NOT NULL,
    ref_instrument_id bigint REFERENCES instrument(id) ON DELETE SET NULL,
    PRIMARY KEY (instrument_id, ref_series, ref_volume, ref_page)
);

CREATE TABLE IF NOT EXISTS probate_case (
    id           bigserial PRIMARY KEY,
    county_fips  char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    cause_no     text    NOT NULL,
    name         text    NOT NULL,
    name_norm    text    NOT NULL,
    case_type    text,
    filed_date   date,
    order_date   date,
    minutes_refs text,                         -- "44-314,333;45-12" as written
    adapter      text    NOT NULL,
    UNIQUE (county_fips, cause_no, name_norm)
);

CREATE TABLE IF NOT EXISTS court_case (
    id           bigserial PRIMARY KEY,
    county_fips  char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    court        text    NOT NULL DEFAULT 'DISTRICT',
    file_no      text    NOT NULL,
    plaintiffs   text[]  NOT NULL DEFAULT '{}',
    defendants   text[]  NOT NULL DEFAULT '{}',
    filed_date   date,
    suit_type    text,
    disposition  text,
    minutes_refs text,
    adapter      text    NOT NULL,
    UNIQUE (county_fips, court, file_no)
);

CREATE TABLE IF NOT EXISTS clerk_ingest_run (
    id          bigserial PRIMARY KEY,
    county_fips char(5) NOT NULL,
    adapter     text    NOT NULL,
    files       integer,
    rows_in     integer,
    rows_loaded integer,
    flagged     integer,
    loaded_at   timestamptz NOT NULL DEFAULT now(),
    note        text
);

-- Staging tables: loaders COPY into these, 019_clerk_merge.sql moves them into
-- the canonical tables by natural key and empties them. UNLOGGED because they
-- are rebuilt every load.
CREATE UNLOGGED TABLE IF NOT EXISTS stage_instrument (
    county_fips char(5), series text, inst_key text, inst_number text,
    volume text, page text, inst_type_raw text, recorded_date date,
    instrument_date date, description text, adapter text, source_path text,
    source_page integer, confidence real, flags text);
CREATE UNLOGGED TABLE IF NOT EXISTS stage_party (
    county_fips char(5), series text, inst_key text, role text, seq integer,
    name_raw text, name_norm text, is_entity boolean);
CREATE UNLOGGED TABLE IF NOT EXISTS stage_legal (
    county_fips char(5), series text, inst_key text, seq integer, aliquot text,
    section text, block text, township text, survey text, abstract text,
    acres numeric(12,2));
CREATE UNLOGGED TABLE IF NOT EXISTS stage_ref (
    county_fips char(5), series text, inst_key text, ref_series text,
    ref_volume text, ref_page text);
CREATE UNLOGGED TABLE IF NOT EXISTS stage_source_file (
    county_fips char(5), series text, rel_path text, fingerprint text,
    bytes bigint, pages integer, has_text boolean, volume text, kind text,
    page_offset integer, offset_verified boolean);
CREATE UNLOGGED TABLE IF NOT EXISTS stage_probate (
    county_fips char(5), cause_no text, name text, name_norm text,
    case_type text, filed_date date, order_date date, minutes_refs text,
    adapter text);
CREATE UNLOGGED TABLE IF NOT EXISTS stage_court (
    county_fips char(5), court text, file_no text, plaintiff text,
    defendant text, filed_date date, suit_type text, disposition text,
    minutes_refs text, adapter text);
CREATE UNLOGGED TABLE IF NOT EXISTS stage_type_map (
    county_fips char(5), raw text, canonical text, category text);

-- Indexes for the searches the product runs: by party, by tract, by book/page.
CREATE INDEX IF NOT EXISTS instrument_vol_page_idx ON instrument (county_fips, series, volume, page);
CREATE INDEX IF NOT EXISTS instrument_recorded_idx ON instrument (county_fips, recorded_date);
CREATE INDEX IF NOT EXISTS instrument_category_idx ON instrument (county_fips, category);
CREATE INDEX IF NOT EXISTS party_name_idx      ON instrument_party (name_norm);
CREATE INDEX IF NOT EXISTS party_name_trgm_idx ON instrument_party USING gin (name_norm gin_trgm_ops);
CREATE INDEX IF NOT EXISTS party_inst_idx      ON instrument_party (instrument_id);
CREATE INDEX IF NOT EXISTS legal_inst_idx      ON instrument_legal (instrument_id);
CREATE INDEX IF NOT EXISTS legal_tract_idx     ON instrument_legal (tract_id);
CREATE INDEX IF NOT EXISTS legal_blocksec_idx  ON instrument_legal (block_key, section);
CREATE INDEX IF NOT EXISTS ref_target_idx      ON instrument_ref (ref_series, ref_volume, ref_page);
-- deleting instruments on a reload checks this FK; without the index each delete scans the table
CREATE INDEX IF NOT EXISTS ref_cited_idx       ON instrument_ref (ref_instrument_id);
CREATE INDEX IF NOT EXISTS probate_name_idx    ON probate_case (county_fips, name_norm);
CREATE INDEX IF NOT EXISTS probate_trgm_idx    ON probate_case USING gin (name_norm gin_trgm_ops);

-- Run sheet for a tract: every instrument naming it, oldest first.
CREATE OR REPLACE VIEW v_tract_runsheet AS
SELECT l.tract_id, t.abstract_label, i.county_fips, i.series, i.volume, i.page,
       i.inst_number, i.recorded_date, i.instrument_date, i.inst_type,
       i.category, l.aliquot,
       (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p
         WHERE p.instrument_id = i.id AND p.role = 'grantor') AS grantors,
       (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p
         WHERE p.instrument_id = i.id AND p.role = 'grantee') AS grantees,
       i.description, i.id AS instrument_id
FROM   instrument_legal l
JOIN   instrument i   ON i.id = l.instrument_id
LEFT   JOIN survey_tract t ON t.id = l.tract_id;

-- Where to open a document: the PDF and PDF page for a recorded volume/page.
CREATE OR REPLACE VIEW v_instrument_image AS
SELECT i.id AS instrument_id, i.county_fips, i.series, i.volume, i.page,
       f.rel_path, (i.page::int + v.page_offset) AS pdf_page, v.offset_verified
FROM   instrument i
JOIN   clerk_volume v ON v.county_fips = i.county_fips AND v.series = i.series
                     AND v.volume = ltrim(i.volume, '0')
LEFT   JOIN clerk_source_file f ON f.id = v.source_file_id
WHERE  i.page ~ '^\d+$';

-- Per-county scorecard: how complete and how linked the clerk layer is.
CREATE OR REPLACE VIEW v_clerk_scorecard AS
SELECT i.county_fips, i.series, i.adapter,
       count(*)                                         AS instruments,
       min(i.recorded_date)                             AS first_recorded,
       max(i.recorded_date)                             AS last_recorded,
       round(100.0 * avg((i.grantor_count > 0 AND i.grantee_count > 0)::int), 1) AS both_parties_pct,
       round(100.0 * avg((EXISTS (SELECT 1 FROM instrument_legal l
                                  WHERE l.instrument_id = i.id))::int), 1) AS has_legal_pct,
       round(100.0 * avg((EXISTS (SELECT 1 FROM instrument_legal l
                                  WHERE l.instrument_id = i.id AND l.tract_id IS NOT NULL))::int), 1) AS on_tract_pct,
       round(100.0 * avg((i.flags IS NOT NULL AND i.flags <> '')::int), 1) AS flagged_pct
FROM   instrument i
GROUP  BY 1, 2, 3;

COMMIT;
