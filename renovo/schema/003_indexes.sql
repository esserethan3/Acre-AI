-- Permian mineral platform -- indexes
-- Idempotent: safe to re-run, which is what the bulk load does after
-- dropping the heavy ones. See 009_bulk_prep.sql.

-- spatial
CREATE INDEX IF NOT EXISTS survey_tract_geom_idx ON survey_tract USING gist (geom);
CREATE INDEX IF NOT EXISTS well_geom_idx         ON well         USING gist (geom);
CREATE INDEX IF NOT EXISTS well_lateral_geom_idx ON well_lateral USING gist (geom);
CREATE INDEX IF NOT EXISTS parcel_geom_idx       ON parcel       USING gist (geom);
CREATE INDEX IF NOT EXISTS county_geom_idx       ON county       USING gist (geom);

-- tile queries always filter by county as well as bbox
CREATE INDEX IF NOT EXISTS survey_tract_county_idx ON survey_tract (county_fips);
CREATE INDEX IF NOT EXISTS well_county_idx         ON well         (county_fips);
CREATE INDEX IF NOT EXISTS well_lateral_county_idx ON well_lateral (county_fips);
CREATE INDEX IF NOT EXISTS parcel_county_idx       ON parcel       (county_fips);

-- shading metrics: partial indexes so the "top tracts" listing is an index scan
CREATE INDEX IF NOT EXISTS survey_tract_val_ri_idx ON survey_tract (county_fips, val_ri DESC)
    WHERE val_ri IS NOT NULL AND val_ri > 0;
CREATE INDEX IF NOT EXISTS survey_tract_owners_idx ON survey_tract (county_fips, owners DESC)
    WHERE owners IS NOT NULL AND owners > 0;
CREATE INDEX IF NOT EXISTS survey_tract_wells_idx  ON survey_tract (county_fips, wells DESC);

-- lookups
CREATE INDEX IF NOT EXISTS well_api8_idx        ON well (api8);
CREATE INDEX IF NOT EXISTS well_tract_idx       ON well (tract_id);
CREATE INDEX IF NOT EXISTS well_parcel_idx      ON well (parcel_id);
CREATE INDEX IF NOT EXISTS well_lease_idx       ON well (lease_sheet_id);
CREATE INDEX IF NOT EXISTS well_rrc_lease_idx   ON well (county_fips, rrc_lease_id);
CREATE INDEX IF NOT EXISTS well_lease_name_norm_idx  ON well (county_fips, lease_name_norm)
    WHERE lease_sheet_id IS NULL;
CREATE INDEX IF NOT EXISTS lease_sheet_name_norm_idx ON lease_sheet (county_fips, lease_name_norm);
CREATE INDEX IF NOT EXISTS parcel_prop_idx      ON parcel (county_fips, prop_id);
CREATE INDEX IF NOT EXISTS parcel_geo_idx       ON parcel (county_fips, geo_id);
CREATE INDEX IF NOT EXISTS lease_sheet_rrc_idx  ON lease_sheet (rrc_number);
CREATE INDEX IF NOT EXISTS interest_owner_idx   ON mineral_interest (owner_id);
CREATE INDEX IF NOT EXISTS interest_tract_idx   ON mineral_interest (tract_id);
CREATE INDEX IF NOT EXISTS interest_lease_idx   ON mineral_interest (lease_sheet_id);

-- owner search: exact prefix, and trigram for "did they mean"
CREATE INDEX IF NOT EXISTS mineral_owner_norm_idx  ON mineral_owner (name_norm text_pattern_ops);
CREATE INDEX IF NOT EXISTS mineral_owner_trgm_idx  ON mineral_owner USING gin (name_norm gin_trgm_ops);
CREATE INDEX IF NOT EXISTS mineral_owner_value_idx ON mineral_owner (val_ri DESC) WHERE val_ri > 0;
CREATE INDEX IF NOT EXISTS parcel_owner_trgm_idx   ON parcel        USING gin (owner_norm gin_trgm_ops);
CREATE INDEX IF NOT EXISTS survey_tract_abs_idx    ON survey_tract  (county_fips, abstract_label);
CREATE INDEX IF NOT EXISTS survey_tract_labelnum_idx ON survey_tract (county_fips, label_num);
