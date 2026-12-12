-- Pre-1993 instruments abstracted by hand (Index Books + Deed Records reads) and
-- GLO Land Grant records (root of title). Loaded by clerk/tools/pre1993_load.py,
-- which writes _q/pre1993_load.sql. Re-runnable: the load deletes its own rows first.
CREATE TABLE IF NOT EXISTS instrument_abstract (
    instrument_id   bigint PRIMARY KEY REFERENCES instrument(id) ON DELETE CASCADE,
    doc_type        text,          -- as the abstractor described it
    legal_text      text,
    interest        text,
    reservations    text,
    source_recital  text,
    applies_to      text,
    read_method     text,          -- eye / ocr
    confidence      text,
    notes           text,
    recorded_raw    text,
    dated_raw       text,
    source_file     text,
    loaded          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS glo_land_grant (
    county_fips      char(5) NOT NULL REFERENCES county(fips),
    abstract_no      text    NOT NULL,
    tract_id         bigint  REFERENCES survey_tract(id) ON DELETE SET NULL,
    glo_record_id    text,
    district_class   text,
    file_number      text,
    original_grantee text,
    patentee         text,
    patent_date      date,
    patent_number    text,
    patent_volume    text,
    certificate      text,
    part_section     text,
    section          text,
    block            text,
    township         text,
    acres            numeric(10,2),
    glo_pdf_url      text,
    local_pdf        text,          -- path under the project root, when downloaded
    county_record    text,          -- where the patent is recorded in the county, if found
    loaded           timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (county_fips, abstract_no)
);
CREATE INDEX IF NOT EXISTS glo_land_grant_tract ON glo_land_grant (tract_id);
ALTER TABLE instrument_abstract ADD COLUMN IF NOT EXISTS page_last integer;  -- last recorded page of the instrument
ALTER TABLE instrument_abstract ADD COLUMN IF NOT EXISTS cite text;          -- cite as the abstractor wrote it
