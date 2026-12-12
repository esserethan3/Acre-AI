-- Index-book citations: every transcribed index row (Index Books 1-15, 1A, direct side) keyed by the record it cites,
-- with the index PDF page it was read from, so a citation like "DR 4/516" can open the handwritten index page too.
--   reads /schema/_title_load/idx_cite.tsv (built on the VM from ~/idx_all/*.json, same series rules as index_transcript)
\set ON_ERROR_STOP on
DROP TABLE IF EXISTS idx_cite;
CREATE TABLE idx_cite (series text, volume text, page text, rel_path text, pdf_page int, grantor text, grantee text, kind text, file_date text);
\copy idx_cite FROM '/schema/_title_load/idx_cite.tsv'
CREATE INDEX ON idx_cite (series, volume, page);
ALTER TABLE title_requirement ADD COLUMN IF NOT EXISTS url text;
UPDATE title_requirement SET url = 'https://www.glo.texas.gov/archives-heritage/search-our-collections/land-grant-search/land-grant/414858'
 WHERE tract_id = 6064 AND req_no = 1;
SELECT series, count(*) FROM idx_cite GROUP BY 1 ORDER BY 2 DESC;
SELECT * FROM idx_cite WHERE series='DR' AND volume='4' AND page IN ('93','514');
