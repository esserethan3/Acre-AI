-- Lease reading queue for a county: every lease, memorandum, amendment and ratification recorded on the
-- county's tracts (1993+ index) that has not been read, with the pages to OCR, plus the OCR text store.
--   docker exec permian-db psql -U permian -d permian -v county=48317 -f /schema/048_lease_target.sql
-- priority 1: the newest two leases/memoranda per tract (they decide whether the tract is held)
-- priority 2: other leases and memoranda on tracts that are not firmly held, and all amendments/ratifications
-- priority 3: everything else
\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48317
\endif
SET max_parallel_workers_per_gather = 0;

CREATE TABLE IF NOT EXISTS lease_ocr_text (
    instrument_id bigint PRIMARY KEY,
    pages int, mean_conf numeric, text text NOT NULL, source text, created timestamptz NOT NULL DEFAULT now());

CREATE TABLE IF NOT EXISTS lease_target (
    instrument_id bigint PRIMARY KEY, county_fips char(5) NOT NULL, inst_type text, recorded_date date,
    series text, volume text, page int, page_last int, pdf_file text, pdf_first int, pdf_last int,
    priority int NOT NULL, ocr_done boolean NOT NULL DEFAULT false, ocr_error text,
    rules_conf text, api_status text, updated timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS lease_target_queue ON lease_target (county_fips, ocr_done, priority);

DROP TABLE IF EXISTS _lt;
CREATE TEMP TABLE _lt AS
SELECT DISTINCT ON (i.id) i.id AS instrument_id, i.county_fips, i.inst_type, i.recorded_date, i.series, i.volume,
       CASE WHEN i.page ~ '^[0-9]+$' THEN i.page::int END AS page, l.tract_id,
       row_number() OVER (PARTITION BY l.tract_id, (i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE'))
                          ORDER BY coalesce(i.instrument_date, i.recorded_date) DESC NULLS LAST) AS rn
FROM instrument i JOIN instrument_legal l ON l.instrument_id = i.id
WHERE i.county_fips = :'county' AND l.tract_id IS NOT NULL
  AND (i.page ~ '^[0-9]+$' OR EXISTS (SELECT 1 FROM instrument_image m WHERE m.instrument_id = i.id))
  AND i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE', 'LEASE_AMENDMENT', 'RATIFICATION')
  AND coalesce(i.adapter, '') <> 'pre1993_abstract'
ORDER BY i.id, rn;

INSERT INTO lease_target (instrument_id, county_fips, inst_type, recorded_date, series, volume, page, page_last, pdf_file, pdf_first, pdf_last, priority)
SELECT x.instrument_id, x.county_fips, x.inst_type, x.recorded_date, x.series, x.volume, x.page,
       x.page_last, f.rel_path, x.page + v.page_offset, least(x.page_last + v.page_offset, v.pages),
       CASE WHEN x.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE') AND x.rn <= 2 THEN 1
            WHEN x.hold_soft OR x.inst_type IN ('LEASE_AMENDMENT', 'RATIFICATION') THEN 2 ELSE 3 END
FROM (
  SELECT t.*, least(t.page + 24, coalesce((SELECT min(n.page::int) - 1 FROM instrument n
                     WHERE n.county_fips = t.county_fips AND n.series = t.series AND n.volume = t.volume
                       AND n.page ~ '^[0-9]+$' AND n.page::int > t.page), t.page + 24)) AS page_last,
         EXISTS (SELECT 1 FROM hbp_tract h WHERE h.tract_id = t.tract_id
                 AND (h.status <> 'HBP' OR h.hold_strength IN ('FRAGILE', 'VERTICAL_ONLY'))) AS hold_soft
  FROM (SELECT DISTINCT ON (instrument_id) * FROM _lt ORDER BY instrument_id, rn) t) x
JOIN clerk_volume v ON v.county_fips = x.county_fips AND v.series = x.series AND v.volume = x.volume
JOIN clerk_source_file f ON f.id = v.source_file_id
WHERE NOT EXISTS (SELECT 1 FROM lease_terms lt WHERE lt.instrument_id = x.instrument_id)
ON CONFLICT (instrument_id) DO UPDATE SET priority = least(lease_target.priority, EXCLUDED.priority), updated = now();

-- counties with one image file per document (instrument_image, e.g. Winkler): the whole file is the lease;
-- pdf_file holds the image path relative to the county's clerk root, pages 1..n
INSERT INTO lease_target (instrument_id, county_fips, inst_type, recorded_date, series, volume, page, page_last, pdf_file, pdf_first, pdf_last, priority)
SELECT x.instrument_id, x.county_fips, x.inst_type, x.recorded_date, x.series, x.volume, x.page, x.page,
       m.rel_path, 1, greatest(coalesce(m.pages, 1), 1),
       CASE WHEN x.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE') AND x.rn <= 2 THEN 1
            WHEN x.inst_type IN ('LEASE_AMENDMENT', 'RATIFICATION')
              OR EXISTS (SELECT 1 FROM hbp_tract h WHERE h.tract_id = x.tract_id
                         AND (h.status <> 'HBP' OR h.hold_strength IN ('FRAGILE', 'VERTICAL_ONLY'))) THEN 2 ELSE 3 END
FROM (SELECT DISTINCT ON (instrument_id) * FROM _lt ORDER BY instrument_id, rn) x
JOIN instrument_image m ON m.instrument_id = x.instrument_id
WHERE NOT EXISTS (SELECT 1 FROM lease_terms lt WHERE lt.instrument_id = x.instrument_id)
ON CONFLICT (instrument_id) DO UPDATE SET priority = least(lease_target.priority, EXCLUDED.priority), updated = now();

-- text already on hand counts as OCR done
UPDATE lease_target t SET ocr_done = true FROM lease_ocr_text o WHERE o.instrument_id = t.instrument_id AND NOT t.ocr_done;

SELECT priority, count(*) AS leases, sum(pdf_last - pdf_first + 1) AS pages, count(*) FILTER (WHERE ocr_done) AS ocr_done
FROM lease_target WHERE county_fips = :'county' GROUP BY 1 ORDER BY 1;
