-- Pre-1993 oil and gas leases known from the handwritten General Index (adapter index_transcript) that sit on a tract,
-- queued for lease reading at priority 4 (Deed Record volumes, and the separate Oil & Gas Lease volumes 1-45 of
-- 1936-67). Page range: from the lease's first page to the page before the next instrument recorded in the same
-- volume, at most 6 pages. Read with ocr_leases.py (COUNTY=48317 MAX_PRIORITY=4), lease_rules, then
-- lease_batch submit --max-priority 4 --force-scope.
\set ON_ERROR_STOP on
WITH starts AS (SELECT series, volume, page::int p FROM instrument
                WHERE county_fips = '48317' AND adapter = 'index_transcript' AND page ~ '^[0-9]+$' GROUP BY 1, 2, 3),
L AS (SELECT DISTINCT ON (i.id) i.id, i.county_fips, i.inst_type, i.recorded_date, i.series, i.volume, i.page::int AS page
      FROM instrument i JOIN instrument_legal l ON l.instrument_id = i.id AND l.tract_id IS NOT NULL
      WHERE i.county_fips = '48317' AND i.adapter = 'index_transcript' AND i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE')
        AND i.page ~ '^[0-9]+$')
INSERT INTO lease_target (instrument_id, county_fips, inst_type, recorded_date, series, volume, page, page_last, pdf_file, pdf_first, pdf_last, priority)
SELECT L.id, L.county_fips, L.inst_type, L.recorded_date, L.series, L.volume, L.page, e.last, f.rel_path,
       L.page + v.page_offset, least(e.last + v.page_offset, coalesce(v.pages, e.last + v.page_offset)), 4
FROM L
JOIN clerk_volume v ON v.county_fips = L.county_fips AND v.series = L.series AND v.volume = L.volume
JOIN clerk_source_file f ON f.id = v.source_file_id
CROSS JOIN LATERAL (SELECT least(L.page + 5, greatest(L.page + 1, coalesce((SELECT min(s.p) FROM starts s WHERE s.series = L.series
                     AND s.volume = L.volume AND s.p > L.page), L.page + 4) - 1)) AS last) e
WHERE L.page + v.page_offset <= coalesce(v.pages, 100000)
ON CONFLICT (instrument_id) DO NOTHING;
-- reuse page text already read by the deed-page OCR (first two pages) only as a fallback: leases get their full range
SELECT series, count(*) leases, sum(pdf_last - pdf_first + 1) pages, min(recorded_date), max(recorded_date)
FROM lease_target WHERE county_fips = '48317' AND priority = 4 GROUP BY 1 ORDER BY 2 DESC;
