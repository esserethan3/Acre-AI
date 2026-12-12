\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48317
\endif

TRUNCATE pre93_lease, pre93_lease_tract;
INSERT INTO pre93_lease SELECT _pl.*, NULL, NULL, NULL FROM _pl;
UPDATE pre93_lease SET
    term_end     = (lease_date + make_interval(months => round(primary_term_years * 12)::int))::date,
    term_end_max = (lease_date + make_interval(months => round((primary_term_years + coalesce(extension_option_years, 0)) * 12)::int))::date,
    is_top_lease = coalesce(other_key_terms, '') || ' ' || coalesce(notes, '') || ' ' || coalesce(refers_to, '') ~* '\mtop[- ]?lease';
INSERT INTO pre93_lease_tract (cite, abstract_label, tract_id)
SELECT DISTINCT _plt.cite, _plt.abstract_label, t.id
FROM _plt JOIN survey_tract t ON t.county_fips = :'county' AND t.abstract_label = _plt.abstract_label;
-- 1993+ leases found by the section/block or surname search
TRUNCATE lease_tract_extra;
INSERT INTO lease_tract_extra (instrument_id, tract_id, how)
SELECT DISTINCT instrument_id, tract_id, how FROM pre93_pick ON CONFLICT DO NOTHING;
-- same-section leases recorded under the section's other abstract (index name search, 15 Oct)
INSERT INTO lease_tract_extra (instrument_id, tract_id, how)
SELECT DISTINCT instrument_id, tract_id, 'same section, other abstract' FROM pick3 ON CONFLICT DO NOTHING;
SELECT (SELECT count(*) FROM pre93_lease) pre93_leases, (SELECT count(*) FROM pre93_lease_tract) pre93_links,
       (SELECT count(*) FROM lease_tract_extra) extra_links;
