-- =====================================================================
-- Opportunity scoring
-- Combines four sub-scores (each capped at 25) into a 0–100 total:
--   location       — closeness to infrastructure projects
--   distress        — recent distress signals on the parcel
--   infrastructure  — an ACTIVE project very close by
--   market          — land value as a share of total value
-- Call it with:  SELECT * FROM calculate_opportunity_scores();
-- =====================================================================

CREATE OR REPLACE FUNCTION calculate_opportunity_scores()
RETURNS TABLE (
    parcel_id   INTEGER,
    total_score DECIMAL(5,2),
    rank        INTEGER
) AS $$
BEGIN
    RETURN QUERY
    WITH scores AS (
        SELECT
            p.parcel_id,
            -- Location: nearer infrastructure (within 5 km) scores higher.
            LEAST(25, COALESCE(
                (SELECT SUM(1.0 / (ST_Distance(p.geometry, i.geometry) / 1000 + 1))
                 FROM infrastructure_projects i
                 WHERE ST_DWithin(p.geometry, i.geometry, 5000)),
                0
            ) * 25) AS location_score,

            -- Distress: recent signals (last 90 days), capped.
            LEAST(25, COALESCE(
                (SELECT COUNT(*) * 12.5
                 FROM distress_signals d
                 WHERE d.parcel_id = p.parcel_id
                   AND d.signal_date >= CURRENT_DATE - INTERVAL '90 days'),
                0
            )) AS distress_score,

            -- Infrastructure: an active project within 1 km.
            CASE WHEN EXISTS (
                SELECT 1 FROM infrastructure_projects i
                WHERE ST_DWithin(p.geometry, i.geometry, 1000)
                  AND i.status = 'active'
            ) THEN 25 ELSE 0 END AS infrastructure_score,

            -- Market: high land-to-total value ratio = more upside.
            CASE WHEN p.total_value > 0
                 THEN LEAST(25, (p.land_value / NULLIF(p.total_value, 0)) * 25)
                 ELSE 0 END AS market_score
        FROM parcels p
    )
    SELECT
        s.parcel_id,
        ROUND((s.location_score + s.distress_score
             + s.infrastructure_score + s.market_score)::DECIMAL, 2) AS total_score,
        (ROW_NUMBER() OVER (
            ORDER BY (s.location_score + s.distress_score
                    + s.infrastructure_score + s.market_score) DESC
        ))::INTEGER AS rank
    FROM scores s
    ORDER BY total_score DESC;
END;
$$ LANGUAGE plpgsql;
