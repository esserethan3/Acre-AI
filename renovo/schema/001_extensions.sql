-- Permian mineral platform -- extensions
-- Run once against an empty database.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;      -- fuzzy owner-name search
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Everything is stored in EPSG:4326. Tiles are reprojected to 3857 on the way
-- out; nothing is stored in Web Mercator, so a future basemap swap is free.
