"""Read lease terms from OCR text with the rules engine and write them to lease_terms.

    python -m pipeline.lease_rules 48317 [--all]

Reads lease_ocr_text for the county's queued leases (lease_target) that have no reading yet, or only an
earlier rules reading. Never overwrites a reading from the API or a person (source not starting 'rules').
Leases the rules cannot settle (confidence other than 'high') are marked api_status = 'queued' for
pipeline.lease_api. Then run the lease_verdict stage.
"""
import datetime, json, sys

from .dbconn import connect
from .lease_rules_engine import read_lease

SOURCE = "rules 2026-10"


def term_end(d, years):
    if not d or not years:
        return None
    m = int(round(float(years) * 12))
    y, mo = divmod(d.month - 1 + m, 12)
    try:
        return datetime.date(d.year + y, mo + 1, min(d.day, 28))
    except ValueError:
        return None


def main():
    fips = sys.argv[1]
    redo = "--all" in sys.argv
    n = q = 0
    with connect() as conn:
        rows = conn.execute("""
            SELECT t.instrument_id, o.text, i.instrument_date, i.inst_type, i.description,
                   (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantor'),
                   (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee')
            FROM lease_target t JOIN lease_ocr_text o ON o.instrument_id = t.instrument_id JOIN instrument i ON i.id = t.instrument_id
            LEFT JOIN lease_terms lt ON lt.instrument_id = t.instrument_id
            WHERE t.county_fips = %s AND (lt.instrument_id IS NULL OR (%s AND lt.source LIKE 'rules%%'))""", (fips, redo)).fetchall()
        for iid, text, idate, itype, desc, lessors, lessee in rows:
            r = read_lease(text)
            kind = {"MEMO_OIL_GAS_LEASE": "memorandum", "LEASE_AMENDMENT": "amendment", "RATIFICATION": "ratification"}.get(itype, r["doc_kind"])
            ld = r["lease_date"] or (idate.isoformat() if idate else None)
            try:
                ldd = datetime.date.fromisoformat(ld) if ld else None
            except ValueError:   # OCR misread (e.g. "August 34th"): fall back to the recorded instrument date
                ld = idate.isoformat() if idate else None
                ldd = idate
            te = term_end(ldd, r["primary_term_years"])
            conn.execute("""
                INSERT INTO lease_terms (instrument_id, doc_kind, lease_date, lessors, lessee, lands, primary_term_years, royalty,
                    shut_in_clause, shut_in_terms, cessation_days, pugh_clause, pugh_terms, depth_clause, depth_terms,
                    retained_acreage, retained_terms, continuous_development, cd_terms, pooling_allowed, confidence, notes,
                    term_end, term_end_max, is_top_lease, source)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (instrument_id) DO UPDATE SET doc_kind = EXCLUDED.doc_kind, lease_date = EXCLUDED.lease_date,
                    primary_term_years = EXCLUDED.primary_term_years, royalty = EXCLUDED.royalty, shut_in_clause = EXCLUDED.shut_in_clause,
                    shut_in_terms = EXCLUDED.shut_in_terms, cessation_days = EXCLUDED.cessation_days, pugh_clause = EXCLUDED.pugh_clause,
                    pugh_terms = EXCLUDED.pugh_terms, depth_clause = EXCLUDED.depth_clause, depth_terms = EXCLUDED.depth_terms,
                    retained_acreage = EXCLUDED.retained_acreage, retained_terms = EXCLUDED.retained_terms,
                    continuous_development = EXCLUDED.continuous_development, cd_terms = EXCLUDED.cd_terms,
                    pooling_allowed = EXCLUDED.pooling_allowed, confidence = EXCLUDED.confidence, notes = EXCLUDED.notes,
                    term_end = EXCLUDED.term_end, term_end_max = EXCLUDED.term_end_max, is_top_lease = EXCLUDED.is_top_lease,
                    source = EXCLUDED.source
                WHERE lease_terms.source LIKE 'rules%%'""",
                (iid, kind, ld, lessors, lessee, desc, r["primary_term_years"], r["royalty"], r["shut_in_clause"], r["shut_in_terms"],
                 r["cessation_days"], r["pugh_clause"], r["pugh_terms"], r["depth_clause"], r["depth_terms"], r["retained_acreage"],
                 r["retained_terms"], r["continuous_development"], r["cd_terms"], r["pooling_allowed"], r["confidence"],
                 json.dumps({"ocr_quality": r["ocr_quality"], "evidence": r["evidence"]})[:2000], te, te, r["is_top_lease"], SOURCE))
            need_api = r["confidence"] != "high"
            conn.execute("UPDATE lease_target SET rules_conf = %s, api_status = CASE WHEN %s AND coalesce(api_status, '') NOT IN ('done') THEN 'queued' ELSE api_status END, updated = now() WHERE instrument_id = %s",
                         (r["confidence"], need_api, iid))
            n += 1
            q += need_api
    print("rules read %d leases; %d queued for the API reader" % (n, q))


if __name__ == "__main__":
    main()
