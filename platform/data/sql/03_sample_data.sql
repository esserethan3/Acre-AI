-- =====================================================================
-- Sample data — a few real-ish Texas parcels so the database isn't empty
-- and you can test the scoring function end to end.
-- Safe to skip in production; loads automatically on first startup.
--
-- Note: geometries use SRID 4269 (NAD83) and MultiPolygon to match the
-- parcels table. ST_Multi() wraps the rectangle into a MultiPolygon.
-- =====================================================================

INSERT INTO parcels
    (geoid, geometry, county, acres, land_value, improvement_value, total_value, owner_name)
VALUES
    ('TX-TRAVIS-0001',
     ST_Multi(ST_MakeEnvelope(-97.75, 30.25, -97.74, 30.26, 4269)),
     'Travis', 12.50, 220000, 30000, 250000, 'Sample Owner LLC'),
    ('TX-DALLAS-0001',
     ST_Multi(ST_MakeEnvelope(-96.80, 32.75, -96.79, 32.76, 4269)),
     'Dallas', 8.00, 400000, 100000, 500000, 'Test Properties Inc'),
    ('TX-HARRIS-0001',
     ST_Multi(ST_MakeEnvelope(-95.40, 29.75, -95.39, 29.76, 4269)),
     'Harris', 25.00, 600000, 150000, 750000, 'Demo Holdings LLC');

-- A nearby active infrastructure project (drives location / infra scores).
INSERT INTO infrastructure_projects
    (project_name, project_type, geometry, status, estimated_completion)
VALUES
    ('SH-130 Extension', 'highway',
     ST_SetSRID(ST_MakePoint(-97.745, 30.255), 4269), 'active', '2027-12-31');

-- A distress signal on the Travis parcel (drives distress score).
INSERT INTO distress_signals
    (parcel_id, signal_type, signal_date, description, source)
SELECT parcel_id, 'tax_delinquency', CURRENT_DATE - 30,
       'Sample delinquency for testing', 'demo'
FROM parcels WHERE geoid = 'TX-TRAVIS-0001';
