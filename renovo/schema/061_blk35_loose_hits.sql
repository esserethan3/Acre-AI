-- Blk 35 sweep follow-up (30 Oct): 'loose' OCR hits read. Two Elrod deeds name Sec 4 Blk 35 T-1-N in their own text.
-- Others are other land (Sec 5, 33, 45 Blk 35 T-1-N leases; Sec 15 Blk 35 T-1-S rental agreement) and stay off.
\set ON_ERROR_STOP on
INSERT INTO instrument_legal (instrument_id, seq, aliquot, section, block, township, tract_id, match_method)
SELECT v.iid, 152, NULL, '4', '35', 'T1N', 6064, 'deed_page_text' FROM (VALUES (1241562), (1263376)) v(iid)
WHERE NOT EXISTS (SELECT 1 FROM instrument_legal l WHERE l.instrument_id = v.iid AND l.tract_id = 6064);
SELECT instrument_id, tract_id, match_method FROM instrument_legal WHERE instrument_id IN (1241562, 1263376);
