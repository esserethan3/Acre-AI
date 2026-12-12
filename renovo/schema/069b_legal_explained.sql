-- 069b: leads that records on file likely answer (Nov 2026). Applies the 069 changes to a built legal_lead table
-- without rebuilding the detectors: new column, new refine and rescore, then a rescore.
--   docker compose exec -T db psql -U permian -d permian -f /schema/069b_legal_explained.sql
\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;
ALTER TABLE legal_lead ADD COLUMN IF NOT EXISTS explained_by jsonb;
CREATE OR REPLACE FUNCTION legal_lead_refine() RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  price numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'price_boe'), 55);
  cost  numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'cost_share'), 0.40);
  ded   numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'deduct_share'), 0.15);
  droy  numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'default_royalty'), 0.1875);
  apw   numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'ap_warn_years'), 7);
BEGIN
  -- start from the detector's own reading
  UPDATE legal_lead SET confidence_base = confidence WHERE confidence_base IS NULL;
  UPDATE legal_lead SET confidence = confidence_base, law_notes = '{}', bad_faith_signals = '{}', ap_warning = NULL, ap_years = NULL,
                        explained_by = NULL;

  -- Records that likely answer a "no live lease" lead (Nov 2026, after Martin A-819):
  --   a) the owners ratified a lease to someone after the last lease read ended: the ratified lease (often an older one,
  --      or one recorded where the index does not tie it to the tract) is the likely cover for today's production;
  --   b) the county appraisal roll lists owners paid on a lease on this tract run by one of the producing operators:
  --      the operator is accounting to them, so a lease (read or not) is in place.
  -- Such a lead is kept, capped at low confidence and scored down, with the records listed so it can be checked.
  UPDATE legal_lead l SET explained_by = x.j FROM (
    SELECT g.lead_id, jsonb_agg(e.item ORDER BY e.d NULLS LAST) AS j
    FROM legal_lead g
    CROSS JOIN LATERAL (
        SELECT DISTINCT ON (i.id) i.recorded_date AS d,
               jsonb_build_object('kind', 'ratification', 'instrument_id', i.id, 'cite', legal_cite(i.id), 'date', i.recorded_date,
                                  'label', 'Owners ratified a lease to ' || coalesce((SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq)
                                       FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee'), '(grantee not indexed)')
                                  || ' after the last lease read ended'
                                  || coalesce(' (ratifies ' || (SELECT string_agg(r.ref_series || ' ' || r.ref_volume || '/' || r.ref_page, ', ')
                                       FROM instrument_ref r WHERE r.instrument_id = i.id) || ')', '')) AS item
        FROM instrument_legal il JOIN instrument i ON i.id = il.instrument_id
        WHERE il.tract_id = g.tract_id
          AND (i.inst_type = 'RATIFICATION' OR i.inst_type_raw ~* '^RATIF')
          AND i.recorded_date >= coalesce(g.key_date, g.lease_date, DATE '1900-01-01') - 30
          AND NOT EXISTS (SELECT 1 FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee' AND p.name_raw ~* '^PUBLIC$')
        UNION ALL
        SELECT NULL::date,
               jsonb_build_object('kind', 'appraisal_roll',
                                  'label', 'County appraisal roll: ' || count(DISTINCT mi.owner_id) || ' owner(s) carried on lease '
                                           || mi.lease_name || ' (' || mi.operator || ') on this tract, decimals totalling '
                                           || round(sum(mi.decimal_interest)::numeric, 4)
                                           || coalesce('; e.g. ' || left(string_agg(DISTINCT mo.name, '; '), 120), ''))
        FROM mineral_interest mi LEFT JOIN mineral_owner mo ON mo.id = mi.owner_id
        WHERE mi.tract_id = g.tract_id AND coalesce(mi.decimal_interest, 0) > 0 AND mi.lease_name IS NOT NULL
          AND g.operators IS NOT NULL
          AND upper(g.operators) LIKE '%' || split_part(upper(regexp_replace(coalesce(mi.operator, ''), '[^A-Za-z0-9 &]', '', 'g')), ' ', 1) || '%'
          AND length(split_part(coalesce(mi.operator, ''), ' ', 1)) >= 3
        GROUP BY mi.lease_name, mi.operator) e
    WHERE g.lead_type IN ('PRODUCING_NO_LIVE_LEASE', 'TERMINATED_UNRELEASED')
    GROUP BY g.lead_id) x
  WHERE x.lead_id = l.lead_id;
  UPDATE legal_lead SET confidence = legal_conf_cap(confidence, 'low'),
         law_notes = array_append(law_notes, ('Records on file likely answer this lead: '
             || (SELECT string_agg(e->>'label', '; ') FROM jsonb_array_elements(explained_by) e)
             || '. Read them before anything else; the lead stands only if they do not cover the tract and depths producing.')::text)
  WHERE explained_by IS NOT NULL;

  -- lease wording that changes how the lease ends or what it keeps
  UPDATE legal_lead l SET lease_wording = w.j FROM (
    SELECT l2.lead_id, jsonb_build_object(
             'capable_of', t.txt ~* 'capable of (being )?produc',
             'shut_in', coalesce(r.shut_in, false) OR t.txt ~* 'shut[- ]?in',
             'operations', t.txt ~* '(drilling|reworking|re-working) operations|operations (are|be|is) (conducted|prosecuted|carried on)|so long (thereafter )?as operations',
             'cessation_days', r.cess,
             'retained_basis', CASE WHEN t.ret ~* 'proration|spacing|density|field rules|railroad commission' THEN 'rrc_proration'
                                    WHEN t.ret ~* '[0-9]+ *acres' THEN 'fixed_acres'
                                    WHEN t.ret <> '' THEN 'other' END,
             'retained_acres', substring(t.ret FROM '([0-9]+) *acres')::int,
             'retained_quote', nullif(left(t.ret, 240), '')) AS j
    FROM legal_lead l2
    LEFT JOIN LATERAL (SELECT bool_or(x.shut_in_clause) AS shut_in, max(x.cessation_days) AS cess
                       FROM hbp_lease_read x WHERE x.instrument_id = l2.instrument_id) r ON true
    LEFT JOIN LATERAL (SELECT coalesce(concat_ws(' ', lt.royalty, lt.pugh_terms, lt.retained_terms, lt.pooling_terms, lt.other_key_terms), '') AS txt,
                              coalesce(concat_ws(' ', lt.pugh_terms, lt.retained_terms), '') AS ret
                       FROM (SELECT 1) one LEFT JOIN lease_terms lt ON lt.instrument_id = l2.instrument_id) t ON true
    WHERE l2.instrument_id IS NOT NULL) w
  WHERE w.lead_id = l.lead_id;

  -- when production from the part in question began, the claim it supports, and its limitations window
  UPDATE legal_lead l SET prod_start = (
      SELECT min(to_date(left(w->>'completed', 10), 'YYYY-MM-DD')) FROM jsonb_array_elements(coalesce(l.wells, '[]')) w
      WHERE w->>'completed' ~ '^\d{4}-\d{2}-\d{2}' AND coalesce(w->>'status', 'producing') IN ('producing', 'shut_in', 'stopped_recent'));
  UPDATE legal_lead l SET
      claim_kind = CASE WHEN lead_type IN ('ROYALTY_REVIEW', 'POOLED_NO_CLAUSE') THEN 'royalty'
                        WHEN lead_type = 'COTENANT_PRODUCED' THEN 'accounting'
                        WHEN lead_type IN ('TERMINATED_UNRELEASED', 'LESSOR_NOT_OWNER') AND (coalesce(stake_boe_12, 0) = 0 OR jsonb_array_length(coalesce(wells, '[]')) = 0) THEN 'title'
                        ELSE 'trespass' END,
      at_issue_since = CASE WHEN lead_type = 'ROYALTY_REVIEW' THEN coalesce(prod_start, lease_date)
                            ELSE greatest(key_date, prod_start) END;
  -- an ended lease whose production is already a trespass lead on the same tract keeps only the title side (no double count)
  UPDATE legal_lead t SET claim_kind = 'title',
         law_notes = array_append(t.law_notes, 'The money claim on this tract''s production is carried by the lead "' || o.headline || '" (lead ' || o.lead_id || '); this lead covers the unreleased lease itself.')
  FROM (SELECT DISTINCT ON (tract_id, instrument_id) lead_id, tract_id, instrument_id, headline FROM legal_lead
        WHERE lead_type IN ('PRODUCING_NO_LIVE_LEASE', 'PUGH_ACREAGE_PRODUCED', 'DEPTH_PRODUCED') ORDER BY tract_id, instrument_id, lead_id) o
  WHERE t.lead_type = 'TERMINATED_UNRELEASED' AND t.claim_kind = 'trespass' AND o.tract_id = t.tract_id AND o.instrument_id = t.instrument_id;
  UPDATE legal_lead SET
      lim_years = CASE claim_kind WHEN 'royalty' THEN 4 WHEN 'title' THEN NULL ELSE 2 END,
      years_at_issue = round(greatest(0, (current_date - at_issue_since) / 365.25)::numeric, 1);
  UPDATE legal_lead SET
      lim_window_from = (current_date - make_interval(years => lim_years))::date,
      stake_lookback_boe = CASE WHEN lim_years IS NULL THEN 0 ELSE round(coalesce(stake_boe_12, 0) * least(lim_years, coalesce(years_at_issue, 0))) END;
  UPDATE legal_lead SET
      stake_gross_usd = round(stake_lookback_boe * price * CASE WHEN lead_type = 'POOLED_NO_CLAUSE' THEN coalesce(royalty, droy) ELSE 1 END),
      stake_net_usd = round(stake_lookback_boe * price * CASE claim_kind WHEN 'trespass' THEN 1 - cost WHEN 'accounting' THEN 1 - cost
                                                         WHEN 'title' THEN 0
                                                         ELSE CASE WHEN lead_type = 'POOLED_NO_CLAUSE' THEN coalesce(royalty, droy) ELSE ded END END),
      stake_badfaith_usd = CASE WHEN claim_kind = 'trespass' THEN round(stake_lookback_boe * price) END;
  UPDATE legal_lead SET aging_usd_month = CASE WHEN lim_years IS NOT NULL AND years_at_issue >= lim_years AND stake_net_usd > 0
                                               THEN round(stake_net_usd / (lim_years * 12)) ELSE 0 END;
  UPDATE legal_lead SET lim_note = CASE claim_kind
      WHEN 'trespass' THEN 'Trespass or conversion of minerals: 2 years (Tex. Civ. Prac. & Rem. Code §16.003). Each month''s taking is its own claim, so production before '
           || to_char(lim_window_from, 'Mon YYYY') || ' is likely out of reach unless the discovery rule or fraudulent concealment applies; courts apply both narrowly where the facts are in the public record.'
      WHEN 'accounting' THEN 'An unleased co-tenant''s claim is an accounting for its share of production, not trespass. The period depends on how counsel frames it (2 years as conversion, up to 4 as a debt); the window here uses 2 years to stay conservative.'
      WHEN 'royalty' THEN 'Royalty owed under the lease is a contract claim: 4 years, each payment its own claim, so payments before ' || to_char(lim_window_from, 'Mon YYYY')
           || ' are likely out of reach. Royalty owners are expected to check their own payments, so the discovery rule rarely helps (Shell Oil v. Ross, Tex. 2011).'
      ELSE CASE WHEN coalesce(stake_boe_12, 0) > 0
                THEN 'The production is measured in the other lead on this tract; this lead is the unreleased lease, a cloud on title cleared by a demand that the lessee record a release or a suit to quiet title, which has no limitations period of its own.'
                ELSE 'No production from the part in question: this is a cloud on title, cleared by a demand that the lessee record a release or a suit to quiet title. No money claim is running.' END END
    || CASE WHEN lim_years IS NOT NULL AND years_at_issue < lim_years AND at_issue_since IS NOT NULL
            THEN ' Nothing has aged out yet; the first month drops out of the window in ' || to_char(at_issue_since + make_interval(years => lim_years), 'Mon YYYY') || '.'
            ELSE '' END;

  -- 4 bad-faith signals: a producer with no reasonable basis to believe it had title gets no credit for its costs
  UPDATE legal_lead l SET bad_faith_signals = array_remove(ARRAY[
      CASE WHEN EXISTS (SELECT 1 FROM jsonb_array_elements(coalesce(l.evidence, '[]')) e
                        WHERE e->>'kind' = 'release' AND (e->>'date')::date < l.prod_start)
           THEN 'A release of the lease was of record before the producing well was completed (' || to_char(l.prod_start, 'Mon YYYY') || ').' END,
      CASE WHEN l.key_date_label LIKE '%lessor leased again%' AND l.key_date < l.prod_start
           THEN 'The mineral owner had leased to someone else of record (' || to_char(l.key_date, 'Mon YYYY') || ') before the well was completed.' END,
      CASE WHEN l.lead_type = 'PUGH_ACREAGE_PRODUCED'
           THEN 'The clause that released this land is in the lessee''s own recorded lease, and the well came after the release date.' END,
      CASE WHEN l.lead_type = 'DEPTH_PRODUCED'
           THEN 'The depth limit is written in the lessee''s own recorded lease.' END,
      CASE WHEN l.lead_type = 'LESSOR_NOT_OWNER' AND EXISTS (SELECT 1 FROM jsonb_array_elements(coalesce(l.evidence, '[]')) e
                        WHERE e->>'kind' IN ('deed_out', 'heirship') AND (e->>'date')::date < l.lease_date)
           THEN 'The deed or heirship filing showing the signer could not lease was of record before the lease was taken.' END,
      CASE WHEN l.key_date_label LIKE '%no well by the end of the term%' AND l.prod_start > l.key_date
           THEN 'No well was completed on the lease''s lands before its term ended, a fact the lessee''s own drilling records show.' END], NULL)
  WHERE l.claim_kind = 'trespass';
  UPDATE legal_lead SET law_notes = array_append(law_notes, (CASE WHEN cardinality(bad_faith_signals) > 0
      THEN 'Good faith is a fact question: a producer that honestly and reasonably believed it held title recovers its drilling and operating costs; one that did not, does not (Mecom; Hunt v. HNG). The net figure assumes good faith; the bad-faith figure gives no cost credit.'
      ELSE 'The value shown assumes the producer acted in good faith and recovers its reasonable drilling and operating costs (Mecom).' END)::text)
  WHERE claim_kind = 'trespass';

  -- 2 adverse possession: years of production under an ended lease
  UPDATE legal_lead SET ap_years = years_at_issue
  WHERE claim_kind = 'trespass' AND prod_start IS NOT NULL;
  UPDATE legal_lead SET
      ap_warning = CASE WHEN ap_years >= 10
            THEN 'Production has continued about ' || round(ap_years) || ' years since ' || to_char(at_issue_since, 'Mon YYYY')
                 || '. Under Natural Gas Pipeline Co. v. Pool (Tex. 2003), open, continuous production under an ended lease can ripen into title by adverse possession (10-year statute, §16.026). Counsel should test this first; if it ripened, the claim to this production may be gone.'
            ELSE 'Production has continued about ' || round(ap_years) || ' years since ' || to_char(at_issue_since, 'Mon YYYY')
                 || '; the 10-year adverse possession period (Natural Gas Pipeline Co. v. Pool) would run about ' || to_char(at_issue_since + interval '10 years', 'Mon YYYY') || '.' END,
      confidence = CASE WHEN ap_years >= 10 THEN legal_conf_cap(confidence, 'medium') ELSE confidence END
  WHERE ap_years >= apw;

  -- 1 cessation and term-end wording
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('Cessation is judged on both prongs of the paying-quantities test: whether production over a reasonable period paid a profit over operating costs, and whether a prudent operator would have kept producing (Clifton v. Koontz; Garcia v. King). A short stoppage for a cause like a mechanical failure may be a temporary cessation that does not end the lease.')::text),
      confidence = legal_conf_cap(confidence, 'medium')
  WHERE key_date_label LIKE '%production stopped%';
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The habendum reads "capable of production": a well able to produce in paying quantities keeps the lease even with no sales (Anadarko v. Thompson). The RRC reports show sales, not capability.')::text),
      confidence = legal_conf_cap(confidence, 'low')
  WHERE key_date_label LIKE '%production stopped%' AND (lease_wording->>'capable_of')::boolean;
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The lease has a shut-in clause: timely shut-in royalty payments would keep it alive through the stoppage. Ask whether any were tendered.')::text),
      confidence = legal_conf_cap(confidence, 'low')
  WHERE key_date_label LIKE '%production stopped%' AND (lease_wording->>'shut_in')::boolean;
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The lease has an operations clause: drilling or reworking begun within its allowed time, which RRC reports do not show, would keep it alive.')::text),
      confidence = legal_conf_cap(confidence, 'medium')
  WHERE (key_date_label LIKE '%production stopped%' OR key_date_label LIKE '%no well by the end of the term%')
    AND (lease_wording->>'operations')::boolean;

  -- 3 retained acreage
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The clause measures retained acreage by RRC proration or spacing units. Under Endeavor Energy v. Discovery Operating (Tex. 2018, Martin County), what each well kept is the acreage its proration unit took, so pull the P-15 / P-16 and plats filed for each well before the deadline.')::text),
      confidence = legal_conf_cap(confidence, 'medium')
  WHERE lead_type = 'PUGH_ACREAGE_PRODUCED' AND lease_wording->>'retained_basis' = 'rrc_proration';
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The clause keeps a fixed ' || coalesce((lease_wording->>'retained_acres') || ' acres', 'acreage') || ' around each well. A timely well on other land under the same lease could have kept part of this tract; map each retained tract before relying on the lead.')::text)
  WHERE lead_type = 'PUGH_ACREAGE_PRODUCED' AND lease_wording->>'retained_basis' = 'fixed_acres';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('Land a Pugh or retained-acreage clause released is unleased: later production from it without a new lease is a trespass claim for the owner, and the clause''s own words decide what was released.')::text)
  WHERE lead_type = 'PUGH_ACREAGE_PRODUCED';

  -- 5 pooling
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('A lessee can pool only as the lease allows (Tichacek; Southland Royalty). Where the pooling fails, the lessor is still owed royalty under the lease on production from its own land (Samson v. T.S. Reed), which is what the stake measures. '
      || 'A lessor who accepted royalty computed on the unit, or signed a unit division order, may have ratified the pooling by conduct. The record cannot show this: ask for the payment history before treating the lead as open.')::text)
  WHERE lead_type = 'POOLED_NO_CLAUSE';

  -- lessor not owner
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('A lease passes only what the signer owned when signing: from someone who had conveyed out, or had died, it passes nothing, and the true owner is unleased as to that interest. If the signer still owned a share, the lessee holds that share and is a co-tenant of the rest (Cox v. Davison).')::text)
  WHERE lead_type = 'LESSOR_NOT_OWNER';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('A representative binds an estate, trust or principal only within the authority held on the date signed; authority on file with a probate court or in an unrecorded trust can still be valid, and the beneficiaries can ratify.')::text)
  WHERE lead_type = 'LESSOR_NOT_OWNER' AND evidence @> '[{"kind": "authority"}]';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('Title the signer acquired after signing may pass to the lessee under the lease''s warranty (after-acquired title, estoppel by deed); read the granting and warranty clauses.')::text)
  WHERE lead_type = 'LESSOR_NOT_OWNER' AND evidence @> '[{"kind": "deed_in"}]';

  -- co-tenants, depth, royalty wording
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('A co-tenant may produce without the others'' consent, but must account to each unleased co-tenant for its share of production value, less the reasonable costs of producing it (Cox v. Davison). The net figure is for the whole tract; scale it by the owners'' fractions.')::text)
  WHERE lead_type = 'COTENANT_PRODUCED';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('Depths a lease released or never granted are unleased: production from them without a lease covering those depths is a trespass claim for the mineral owner, measured like any other.')::text)
  WHERE lead_type = 'DEPTH_PRODUCED';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('Cost-free wording does not override a royalty valued at the well (Heritage Resources v. NationsBank); it can bar post-production deductions where the clause values the royalty on gross proceeds or at the point of sale (Chesapeake v. Hyder; BlueStone v. Randle). The stake assumes ' || round(ded * 100) || '% of royalty value is being deducted.')::text)
  WHERE lead_type = 'ROYALTY_REVIEW';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('With no production from the lease''s land, the ended lease is a cloud on title rather than a money claim. The owner can demand that the lessee record a release.')::text)
  WHERE claim_kind = 'title' AND coalesce(stake_boe_12, 0) = 0;
END $$;

DROP FUNCTION IF EXISTS legal_lead_rescore();
CREATE OR REPLACE FUNCTION legal_lead_rescore() RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  PERFORM legal_lead_refine();
  WITH p AS (
      SELECT lead_id,
             percent_rank() OVER (PARTITION BY lead_type ORDER BY coalesce(stake_net_usd, 0), coalesce(stake_boe_12, 0)) AS s_stake,
             CASE confidence WHEN 'high' THEN 1 WHEN 'medium' THEN 0.6 WHEN 'low' THEN 0.3 ELSE 0.2 END AS s_conf,
             CASE WHEN key_date IS NULL THEN 0.3 ELSE least(1, greatest(0, 1 - (current_date - key_date) / 3650.0)) END AS s_recent
      FROM legal_lead)
  UPDATE legal_lead l SET score = round(100 * (0.45 * p.s_conf + 0.35 * p.s_stake + 0.20 * p.s_recent)
                                       * CASE WHEN l.explained_by IS NOT NULL THEN 0.35 ELSE 1 END)
  FROM p WHERE p.lead_id = l.lead_id;
END $$;

SELECT legal_lead_rescore();
ANALYZE legal_lead;
\pset footer off
SELECT lead_type, count(*) AS explained,
       count(*) FILTER (WHERE explained_by @> '[{"kind": "ratification"}]') AS by_ratification,
       count(*) FILTER (WHERE explained_by @> '[{"kind": "appraisal_roll"}]') AS by_appraisal_roll
FROM legal_lead WHERE explained_by IS NOT NULL GROUP BY 1 ORDER BY 1;
SELECT abstract_label, county_fips, lead_type, score, confidence,
       (SELECT string_agg(e->>'label', ' | ') FROM jsonb_array_elements(coalesce(explained_by, '[]')) e) AS explained
FROM legal_lead WHERE abstract_label = 'A-819' AND county_fips = '48317';
\echo ==== top 10 leads now
SELECT lead_type, county_fips, abstract_label, score, confidence, explained_by IS NOT NULL AS explained, round(stake_net_usd) AS net_usd
FROM legal_lead ORDER BY score DESC NULLS LAST LIMIT 10;
