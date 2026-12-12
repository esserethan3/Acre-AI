-- Permian mineral platform -- finish a statewide bulk load
-- Run after load_statewide.py, then 003_indexes.sql, then 005_link.sql.

ALTER TABLE parcel       SET (autovacuum_enabled = true);
ALTER TABLE well         SET (autovacuum_enabled = true);
ALTER TABLE well_lateral SET (autovacuum_enabled = true);
ALTER TABLE survey_tract SET (autovacuum_enabled = true);

VACUUM ANALYZE parcel;
VACUUM ANALYZE well;
VACUUM ANALYZE well_lateral;
VACUUM ANALYZE survey_tract;
VACUUM ANALYZE county;
