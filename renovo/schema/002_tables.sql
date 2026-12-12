-- Permian mineral platform -- core tables
--
-- Grain, stated once so the joins below are unambiguous:
--   county           one row per Texas county loaded
--   survey_tract     one row per RRC survey/abstract polygon
--   well             one row per RRC well surface location
--   well_lateral     one row per horizontal wellbore segment
--   parcel           one row per TxGIO land parcel
--   lease_sheet      one row per CAD appraisal lease sheet
--   lease_year       one row per lease sheet per projection year
--   mineral_owner    one row per (county, CAD owner number)
--   mineral_interest one row per royalty/ORRI record on the CAD roll

BEGIN;

CREATE TABLE county (
    fips                 char(5)  PRIMARY KEY,
    rrc                  char(3)  NOT NULL,
    name                 text     NOT NULL,
    state_abbr           char(2)  NOT NULL DEFAULT 'TX',
    has_mineral_roll     boolean  NOT NULL DEFAULT false,
    is_loaded            boolean  NOT NULL DEFAULT false,
    roll_year            smallint,
    mineral_appraiser    text,
    tracts               integer  NOT NULL DEFAULT 0,
    wells                integer  NOT NULL DEFAULT 0,
    parcels              integer  NOT NULL DEFAULT 0,
    parcel_market_value  bigint   NOT NULL DEFAULT 0,
    mineral_owners       integer  NOT NULL DEFAULT 0,
    mineral_interests    integer  NOT NULL DEFAULT 0,
    -- royalty records read from the flat file; mineral_interest must match it
    mineral_records_source integer,
    val_ri               bigint   NOT NULL DEFAULT 0,
    well_in_tract_pct    numeric(5,1),
    well_in_parcel_pct   numeric(5,1),
    api_matched_pct      numeric(5,1),
    mineral_placed_pct   numeric(5,1),
    wells_valued_pct     numeric(5,1),
    datum_shift_lon      numeric(10,6),
    datum_shift_lat      numeric(10,6),
    geom                 geometry(MultiPolygon, 4326),
    built                date,
    UNIQUE (rrc)
);
COMMENT ON COLUMN county.rrc IS
    'Railroad Commission 3-digit county code; equals FIPS minus the 48 prefix.';

CREATE TABLE survey_tract (
    id             bigserial PRIMARY KEY,
    county_fips    char(5)  NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    abstract_label text     NOT NULL,
    -- '312' from 'A-312': the key the CAD roll's description fields carry
    label_num      text     GENERATED ALWAYS AS
                   (ltrim(regexp_replace(upper(abstract_label), '^A[- ]?', ''), '0')) STORED,
    survey_name    text,
    block          text,
    section        text,
    acres          numeric(12,1),
    -- mineral rollups, null until a CAD mineral roll is loaded
    owners         integer,
    interests      integer,
    entities       integer,
    in_state       integer,
    absentee_pct   numeric(5,2),
    wells          integer NOT NULL DEFAULT 0,
    wells_plugged  integer NOT NULL DEFAULT 0,
    val_ri         bigint,
    val_wi         bigint,
    val_88         bigint,
    ri_per_owner   bigint,
    ann_oil_bbl    bigint,
    ann_gas_mcf    bigint,
    opex           bigint,
    wi_net_revenue bigint,
    decimal_total  numeric(14,6),
    vol12          bigint,
    last_prod      text,
    geom           geometry(MultiPolygon, 4326) NOT NULL,
    UNIQUE (county_fips, abstract_label, id)
);

CREATE TABLE well (
    id            bigserial PRIMARY KEY,
    api8          char(8)  NOT NULL,
    county_fips   char(5)  NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    tract_id      bigint   REFERENCES survey_tract(id) ON DELETE SET NULL,
    parcel_id     bigint,                    -- FK added after parcel exists
    operator      text,
    lease_name    text,
    field_name    text,
    survey_name   text,
    completion    text,
    plug_date     text,
    total_depth   integer,
    oil_gas       char(1),
    horizontal    boolean NOT NULL DEFAULT false,
    abstract      text,
    block         text,
    section       text,
    well_number   text,
    on_schedule   char(1),
    rrc_lease_id  text,                      -- GAS_RRCID from rrc_api_master
    -- normalised name, so the fallback lease match is an index join
    lease_name_norm text GENERATED ALWAYS AS
        (upper(regexp_replace(coalesce(lease_name, ''), '[^A-Za-z0-9 ]', ' ', 'g'))) STORED,
    lease_sheet_id bigint,                   -- FK added after lease_sheet exists
    geom          geometry(Point, 4326) NOT NULL
);
COMMENT ON COLUMN well.rrc_lease_id IS
    'The RRC lease this well reports under. Exact key into lease_sheet.rrc_number '
    'and far better than matching lease names: 75%+ vs 43% on Martin.';
COMMENT ON COLUMN well.api8 IS
    'RRC 8-digit API: first 3 are the county code, last 5 the well. Not unique '
    'across sidetracks, so the surrogate id is the key.';

CREATE TABLE well_lateral (
    id          bigserial PRIMARY KEY,
    county_fips char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    geom        geometry(LineString, 4326) NOT NULL
);

CREATE TABLE parcel (
    id             bigserial PRIMARY KEY,
    county_fips    char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    prop_id        text,
    geo_id         text,
    account        text,
    owner_name     text,
    owner_norm     text,
    care_of        text,
    mail_address   text,
    legal_desc     text,
    situs_address  text,
    acres          numeric(12,3),
    market_value   bigint,
    land_value     bigint,
    imp_value      bigint,
    net_taxable    bigint,
    category       text,
    tax_agent      text,
    deed_volume    text,
    deed_page      text,
    deed_date      text,
    instrument     text,
    exemption      text,
    tax_year       text,
    geom           geometry(MultiPolygon, 4326) NOT NULL
);

CREATE TABLE lease_sheet (
    id              bigserial PRIMARY KEY,
    county_fips     char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    lease_number    text NOT NULL,
    rrc_number      text,
    rrc_county_code text,
    lease_name      text,
    lease_name_norm text GENERATED ALWAYS AS
        (upper(regexp_replace(coalesce(lease_name, ''), '[^A-Za-z0-9 ]', ' ', 'g'))) STORED,
    operator_name   text,
    field_name      text,
    well_count      integer,
    depth_ft        integer,
    ri_decimal      numeric(10,6),
    wi_decimal      numeric(10,6),
    ri_value        bigint,
    wi_value        bigint,
    value_88        bigint,
    equipment_value bigint,
    oil_price       numeric(10,2),
    gas_price       numeric(10,2),
    discount_pct    numeric(5,2),
    tax_year        smallint,
    UNIQUE (county_fips, lease_number)
);
COMMENT ON COLUMN lease_sheet.rrc_county_code IS
    'The county the RRC places the lease in. A CAD report carries sheets for '
    'leases in neighbouring counties; those must not be placed on local tracts.';

CREATE TABLE lease_year (
    lease_sheet_id  bigint  NOT NULL REFERENCES lease_sheet(id) ON DELETE CASCADE,
    year_index      smallint NOT NULL,
    oil_bbl         bigint,
    gas_mcf         bigint,
    oil_price       numeric(10,2),
    gas_price       numeric(10,2),
    wi_gross        bigint,
    operating_exp   bigint,
    wi_net          bigint,
    pv_wi_net       bigint,
    pv_ri_net       bigint,
    PRIMARY KEY (lease_sheet_id, year_index)
);

CREATE TABLE mineral_owner (
    id            bigserial PRIMARY KEY,
    county_fips   char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    owner_number  text    NOT NULL,
    name          text    NOT NULL,
    name_norm     text    NOT NULL,
    is_entity     boolean NOT NULL DEFAULT false,
    in_care_of    text,
    street        text,
    city          text,
    state_abbr    text,
    zip           text,
    mail_line     text,
    interests     integer NOT NULL DEFAULT 0,
    decimal_total numeric(14,6) NOT NULL DEFAULT 0,
    val_ri        bigint  NOT NULL DEFAULT 0,
    UNIQUE (county_fips, owner_number)
);
COMMENT ON COLUMN mineral_owner.name_norm IS
    'Uppercased, punctuation-stripped name. The cross-county grouping key until '
    'real entity resolution lands; see v_owner_position.';

CREATE TABLE mineral_interest (
    id               bigserial PRIMARY KEY,
    county_fips      char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    owner_id         bigint  NOT NULL REFERENCES mineral_owner(id) ON DELETE CASCADE,
    tract_id         bigint  REFERENCES survey_tract(id) ON DELETE SET NULL,
    lease_sheet_id   bigint  REFERENCES lease_sheet(id) ON DELETE SET NULL,
    interest_type    char(1) NOT NULL,          -- 1 = RI, 2 = ORRI
    decimal_interest numeric(12,6) NOT NULL,
    acres            numeric(12,3),
    rrc_number       text,
    lease_name       text,
    operator         text,
    abstract_label   text,
    val_ri           bigint
);
COMMENT ON COLUMN mineral_interest.val_ri IS
    'This record''s share of its lease sheet royalty value, apportioned by '
    'royalty decimal. Sums to the county total rather than duplicating it.';

ALTER TABLE well ADD CONSTRAINT well_parcel_fk
    FOREIGN KEY (parcel_id) REFERENCES parcel(id) ON DELETE SET NULL;
ALTER TABLE well ADD CONSTRAINT well_lease_sheet_fk
    FOREIGN KEY (lease_sheet_id) REFERENCES lease_sheet(id) ON DELETE SET NULL;

COMMIT;
