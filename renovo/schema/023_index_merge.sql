-- Stage -> canonical for the Index Book finding aid and page classes.
-- A county's rows are replaced only when the stage holds rows for it, so a load
-- that ran without these adapters leaves earlier results alone.

DELETE FROM idx_book b
 WHERE EXISTS (SELECT 1 FROM stage_idx_book s WHERE s.county_fips = b.county_fips);
INSERT INTO idx_book (county_fips, book, views, year_from, year_to, rel_path, pages, separate_firms)
SELECT DISTINCT ON (county_fips, rel_path) county_fips, book, views, year_from, year_to, rel_path, pages, separate_firms
  FROM stage_idx_book ORDER BY county_fips, rel_path;

INSERT INTO idx_page SELECT DISTINCT ON (county_fips, rel_path, pdf_page) s.* FROM stage_idx_page s
  JOIN idx_book b USING (county_fips, rel_path)
 ORDER BY county_fips, rel_path, pdf_page;

DELETE FROM clerk_page_sample c
 WHERE EXISTS (SELECT 1 FROM stage_page_sample s WHERE s.county_fips = c.county_fips);
INSERT INTO clerk_page_sample SELECT DISTINCT ON (county_fips, rel_path, pdf_page) * FROM stage_page_sample
 ORDER BY county_fips, rel_path, pdf_page;

TRUNCATE stage_idx_book, stage_idx_page, stage_page_sample;
ANALYZE idx_page; ANALYZE clerk_page_sample;
