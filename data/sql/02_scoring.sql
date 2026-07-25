-- =====================================================================
-- Opportunity scoring — Acre-AI Hill Country land-acquisition model
--
-- One 0–100 Opportunity Score per parcel, built from five components:
--   motivation      seller likely to sell (absentee owner, long tenure, distress)
--   growth          development upside (near infrastructure / growth)
--   developability  raw-land share (room to build / subdivide)
--   price           undervalued vs county comps
--   penalty         deal-killers (flood zone)                    [subtracted]
--
-- Per the acquisition profile chosen: balanced motivation-vs-growth, NO
-- penalty for parcel size, NO penalty for oil & gas / mineral leases.
--
-- Weights live in the scoring_profiles table so the SAME parcels can be
-- re-ranked through different "lenses" without changing this logic:
--   SELECT * FROM calculate_opportunity_scores();             -- balanced (default)
--   SELECT * FROM calculate_opportunity_scores('subdivide');
--   SELECT * FROM calculate_opportunity_scores('landbank');
--   SELECT * FROM calculate_opportunity_scores('flip');
--
-- Every component DEGRADES GRACEFULLY: if a source table is empty (e.g. no
-- distress signals or infrastructure loaded yet) that component just
-- contributes its neutral value, and the function still ranks parcels on
-- whatever data is present.
-- =====================================================================

-- ---------------------------------------------------------------------
-- Weight profiles. Each row is a "lens". Edit these numbers to re-tune;
-- weights are a share of the score (they need not sum to exactly 1).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS scoring_profiles (
    name          VARCHAR(30) PRIMARY KEY,
    w_motivation  NUMERIC(4,2) NOT NULL,
    w_growth      NUMERIC(4,2) NOT NULL,
    w_develop     NUMERIC(4,2) NOT NULL,
    w_price       NUMERIC(4,2) NOT NULL,
    flood_penalty NUMERIC(5,2) NOT NULL DEFAULT 15,
    description   TEXT
);

INSERT INTO scoring_profiles
    (name, w_motivation, w_growth, w_develop, w_price, flood_penalty, description)
VALUES
    ('balanced',  0.30, 0.30, 0.20, 0.20, 15, 'General purpose; motivation and growth weighted equally'),
    ('subdivide', 0.20, 0.30, 0.30, 0.20, 20, 'Buy to cut into lots/build; developability + growth lead'),
    ('landbank',  0.20, 0.35, 0.10, 0.35, 10, 'Buy and hold; growth path + undervaluation lead'),
    ('flip',      0.35, 0.30, 0.15, 0.20, 15, 'Acquire and resell; motivated sellers in active areas')
ON CONFLICT (name) DO NOTHING;

-- ---------------------------------------------------------------------
-- The scoring function.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION calculate_opportunity_scores(profile TEXT DEFAULT 'balanced')
RETURNS TABLE (
    parcel_id            INTEGER,
    motivation_score     NUMERIC(5,2),
    growth_score         NUMERIC(5,2),
    developability_score NUMERIC(5,2),
    price_score          NUMERIC(5,2),
    penalty              NUMERIC(5,2),
    total_score          NUMERIC(5,2),
    rank                 INTEGER
) AS $$
DECLARE
    w scoring_profiles%ROWTYPE;
BEGIN
    SELECT * INTO w FROM scoring_profiles s WHERE s.name = profile;
    IF NOT FOUND THEN
        SELECT * INTO w FROM scoring_profiles s WHERE s.name = 'balanced';
    END IF;

    RETURN QUERY
    WITH county_price AS (
        -- Median value-per-acre per county, for the price comparison.
        SELECT p.county,
               percentile_cont(0.5) WITHIN GROUP (
                   ORDER BY p.total_value / NULLIF(p.acres, 0)
               ) AS median_vpa
        FROM parcels p
        WHERE p.acres > 0 AND p.total_value > 0
        GROUP BY p.county
    ),
    comp AS (
        SELECT
            p.parcel_id,

            -- ---- Motivation (0–100) ----
            LEAST(100,
                -- recent distress signals are the strongest single lead
                COALESCE((SELECT COUNT(*) FROM distress_signals d
                          WHERE d.parcel_id = p.parcel_id
                            AND d.signal_date >= CURRENT_DATE - INTERVAL '180 days'), 0) * 40
                -- absentee owner: mailing address outside the parcel's county
                + CASE WHEN p.owner_address IS NOT NULL AND p.county IS NOT NULL
                            AND p.owner_address NOT ILIKE '%' || p.county || '%'
                       THEN 30 ELSE 0 END
                -- long tenure: +1.5 pts/yr past 5 years, capped at 30
                + CASE WHEN p.last_sale_date IS NOT NULL
                       THEN LEAST(30, GREATEST(0,
                            (EXTRACT(YEAR FROM AGE(CURRENT_DATE, p.last_sale_date)) - 5) * 1.5))
                       ELSE 0 END
            )::NUMERIC AS motivation,

            -- ---- Growth (0–100): closeness to infrastructure projects ----
            -- Transform to WGS84 before casting to geography so distances work
            -- regardless of the stored SRID (parcels are NAD83 / 4269).
            LEAST(100, COALESCE((
                SELECT SUM(40.0 / (
                    ST_Distance(ST_Transform(p.geometry, 4326)::geography,
                                ST_Transform(i.geometry, 4326)::geography) / 1000 + 1))
                FROM infrastructure_projects i
                WHERE ST_DWithin(ST_Transform(p.geometry, 4326)::geography,
                                 ST_Transform(i.geometry, 4326)::geography, 8000)
            ), 0))::NUMERIC AS growth,

            -- ---- Developability (0–100): share of value that is raw land ----
            CASE WHEN p.total_value > 0
                 THEN LEAST(100, (p.land_value / NULLIF(p.total_value, 0)) * 100)
                 ELSE 50 END::NUMERIC AS developability,

            -- ---- Price (0–100): cheaper per acre than county median = higher --
            CASE WHEN p.acres > 0 AND p.total_value > 0 AND cp.median_vpa > 0
                 THEN GREATEST(0, LEAST(100,
                        100 * (1.5 - (p.total_value / p.acres) / cp.median_vpa)))
                 ELSE 50 END::NUMERIC AS price,

            -- ---- Penalty: parcel sits in a mapped flood hazard zone ----
            CASE WHEN EXISTS (
                    SELECT 1 FROM flood_zones f
                    WHERE ST_Intersects(p.geometry, f.geometry)
                      AND f.zone_type IN ('A','AE','AO','AH','V','VE')
                 ) THEN w.flood_penalty ELSE 0 END::NUMERIC AS pen
        FROM parcels p
        LEFT JOIN county_price cp ON cp.county = p.county
    ),
    scored AS (
        SELECT c.*,
               GREATEST(0, LEAST(100,
                    w.w_motivation * c.motivation
                  + w.w_growth     * c.growth
                  + w.w_develop    * c.developability
                  + w.w_price      * c.price
                  - c.pen)) AS total
        FROM comp c
    )
    SELECT
        s.parcel_id,
        ROUND(s.motivation, 2),
        ROUND(s.growth, 2),
        ROUND(s.developability, 2),
        ROUND(s.price, 2),
        ROUND(s.pen, 2),
        ROUND(s.total, 2),
        (ROW_NUMBER() OVER (ORDER BY s.total DESC))::INTEGER
    FROM scored s
    ORDER BY s.total DESC;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------
-- Convenience: recompute and store scores into opportunity_scores
-- (this is what a weekly refresh job would call). Returns the row count.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION refresh_opportunity_scores(profile TEXT DEFAULT 'balanced')
RETURNS INTEGER AS $$
DECLARE
    n INTEGER;
BEGIN
    DELETE FROM opportunity_scores
     WHERE score_date = CURRENT_DATE AND score_profile = profile;

    INSERT INTO opportunity_scores
        (parcel_id, score_date, score_profile, motivation_score, growth_score,
         developability_score, price_score, penalty, total_score, rank)
    SELECT parcel_id, CURRENT_DATE, profile, motivation_score, growth_score,
           developability_score, price_score, penalty, total_score, rank
    FROM calculate_opportunity_scores(profile);

    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END;
$$ LANGUAGE plpgsql;
