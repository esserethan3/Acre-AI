-- Deed page queue: the first pages of every instrument known only from an index (handwritten-index transcripts first),
-- so the legal description can be read off the recorded page and the instrument tied to its tract or town lot.
-- OCR: ocr_pre1993/ocr_leases.py with TARGET_TABLE=deed_target TEXT_TABLE=deed_ocr_text.
\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48317
\endif
CREATE TABLE IF NOT EXISTS deed_ocr_text (
    instrument_id bigint PRIMARY KEY, pages int, mean_conf numeric, text text NOT NULL, source text, created timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS deed_target (
    instrument_id bigint PRIMARY KEY, county_fips char(5) NOT NULL, inst_type text, recorded_date date,
    series text, volume text, page int, page_last int, pdf_file text, pdf_first int, pdf_last int,
    priority int NOT NULL, ocr_done boolean NOT NULL DEFAULT false, ocr_error text,
    rules_conf text, api_status text, updated timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS deed_target_queue ON deed_target (county_fips, ocr_done, priority);

INSERT INTO deed_target (instrument_id, county_fips, inst_type, recorded_date, series, volume, page, page_last, pdf_file, pdf_first, pdf_last, priority)
SELECT i.id, i.county_fips, i.inst_type, i.recorded_date, i.series, i.volume, i.page::int, i.page::int + 1, f.rel_path,
       i.page::int + v.page_offset, least(i.page::int + v.page_offset + 1, coalesce(v.pages, i.page::int + v.page_offset + 1)),
       CASE WHEN i.category IN ('CONVEYANCE', 'LIEN', 'RELEASE', 'SURFACE', 'POOLING') THEN 1
            WHEN i.category IN ('LEASE') THEN 2 ELSE 3 END
FROM instrument i
JOIN clerk_volume v ON v.county_fips = i.county_fips AND v.series = i.series AND v.volume = i.volume
JOIN clerk_source_file f ON f.id = v.source_file_id
WHERE i.county_fips = :'county' AND i.adapter = 'index_transcript' AND i.page ~ '^[0-9]+$'
  AND i.page::int + v.page_offset <= coalesce(v.pages, 100000)
  AND NOT EXISTS (SELECT 1 FROM instrument_legal l WHERE l.instrument_id = i.id AND l.tract_id IS NOT NULL)
ON CONFLICT (instrument_id) DO NOTHING;

SELECT priority, count(*) docs, sum(pdf_last - pdf_first + 1) pages, count(*) FILTER (WHERE ocr_done) done
FROM deed_target WHERE county_fips = :'county' GROUP BY 1 ORDER BY 1;
