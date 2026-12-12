"""Pipeline stage: parse each lease's royalty and depth terms into lease_rule (schema/060) for one county.

Exports the lease reader's terms plus up to three OCR windows around each depth clause, parses them with
lease_rule_parse (rules only, no API), and replaces the county's rows in lease_rule.
Usage: python -m pipeline.lease_rule_stage <fips>
"""
import csv, io, os, sys, tempfile
from . import dbconn, lease_rule_parse as P

PAT = r"(below|beneath|deeper than|down to)[^.]{0,80}(deepest|total depth|base of|perforat|stratigraphic)"
# v2: windows around savings-clause wording (continuous development / operations, shut-in, cessation)
PAT3 = r"(between\s+(?:the\s+)?(?:completion|drilling|plugging|release)[^.;]{0,80}?(?:one|a|any|each|the)\s+(?:such\s+)?(?:\w+\s+){0,3}well|between\s+wells|(?:commencement|spudding)[^.;]{0,40}?(?:next|another|additional|succeeding|subsequent)\s+(?:\w+\s+){0,3}well)"
PAT2 = r"(continuous(ly)? (drilling|development|operations)|drilling program|reworking operations|shut[- ]?in|cessation of production|production (shall|should) cease)"
EXPORT = """
COPY (WITH t AS (SELECT lt.instrument_id, i.county_fips, lt.royalty, lt.depth_clause, lt.depth_terms, lt.granted_depths, lt.pugh_terms,
                        lt.continuous_development, lt.cd_terms, lt.shut_in_clause, lt.cessation_days, o.text
                 FROM lease_terms lt JOIN instrument i ON i.id = lt.instrument_id LEFT JOIN lease_ocr_text o ON o.instrument_id = lt.instrument_id
                 WHERE i.county_fips = '{fips}'),
      p AS (SELECT t.*, regexp_instr(text, '{pat}', 1, 1, 0, 'i') p1, regexp_instr(text, '{pat}', 1, 2, 0, 'i') p2, regexp_instr(text, '{pat}', 1, 3, 0, 'i') p3,
                regexp_instr(text, '{pat2}', 1, 1, 0, 'i') q1, regexp_instr(text, '{pat2}', 1, 2, 0, 'i') q2, regexp_instr(text, '{pat2}', 1, 3, 0, 'i') q3,
                regexp_instr(text, '{pat3}', 1, 1, 0, 'i') c1, regexp_instr(text, '{pat3}', 1, 2, 0, 'i') c2 FROM t)
SELECT instrument_id, county_fips, royalty, depth_clause,
       regexp_replace(coalesce(depth_terms, ''), '\\s+', ' ', 'g') AS depth_terms,
       regexp_replace(coalesce(granted_depths, ''), '\\s+', ' ', 'g') AS granted,
       regexp_replace(coalesce(pugh_terms, ''), '\\s+', ' ', 'g') AS pugh_terms,
       regexp_replace(concat_ws(' ||| ', CASE WHEN p1 > 0 THEN substr(text, greatest(1, p1 - 420), 700) END,
                                         CASE WHEN p2 > 0 THEN substr(text, greatest(1, p2 - 420), 700) END,
                                         CASE WHEN p3 > 0 THEN substr(text, greatest(1, p3 - 420), 700) END), '\\s+', ' ', 'g') AS win,
       continuous_development, regexp_replace(coalesce(cd_terms, ''), '\\s+', ' ', 'g') AS cd_terms, shut_in_clause, cessation_days,
       regexp_replace(concat_ws(' ||| ', CASE WHEN q1 > 0 THEN substr(text, greatest(1, q1 - 300), 600) END,
                                         CASE WHEN q2 > 0 THEN substr(text, greatest(1, q2 - 300), 600) END,
                                         CASE WHEN q3 > 0 THEN substr(text, greatest(1, q3 - 300), 600) END), '\\s+', ' ', 'g') AS win2,
       regexp_replace(concat_ws(' ||| ', CASE WHEN c1 > 0 THEN substr(text, greatest(1, c1 - 200), 460) END,
                                         CASE WHEN c2 > 0 THEN substr(text, greatest(1, c2 - 200), 460) END), '\\s+', ' ', 'g') AS win3
FROM p) TO STDOUT WITH (FORMAT csv, DELIMITER E'\\t', HEADER)"""


def main(fips):
    con = dbconn.connect()
    d = tempfile.mkdtemp(prefix="lease_rule_")
    inp, out = os.path.join(d, "in.tsv"), os.path.join(d, "out.tsv")
    with con.cursor() as cur, open(inp, "wb") as fh:
        with cur.copy(EXPORT.format(fips=fips, pat=PAT, pat2=PAT2, pat3=PAT3)) as cp:
            for chunk in cp:
                fh.write(chunk)
    P.main(inp, out)
    cols = P.OUT_COLS
    with con.cursor() as cur:
        cur.execute(open(os.path.join(os.path.dirname(__file__), "..", "schema", "060_lease_rule.sql"), encoding="utf-8").read()
                    .split("-- load (")[0].replace("\\set ON_ERROR_STOP on", ""))
        # keep the previous reading of every lease, so a rules change can be compared lease by lease (schema/065)
        cur.execute("""INSERT INTO lease_rule_hist SELECT now(), r.* FROM lease_rule r WHERE county_fips = %s""", (fips,))
        cur.execute("DELETE FROM lease_rule WHERE county_fips = %s", (fips,))
        with cur.copy("COPY lease_rule (%s) FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t', HEADER, NULL '')" % ", ".join(cols)) as cp:
            with open(out, "rb") as fh:
                while True:
                    b = fh.read(1 << 20)
                    if not b: break
                    cp.write(b)
        cur.execute("ANALYZE lease_rule")
        cur.execute("""INSERT INTO depth_rule_run (rule_version, county_fips, leases, changed)
                       SELECT %s, %s, (SELECT count(*) FROM lease_rule WHERE county_fips = %s),
                              (SELECT count(*) FROM v_lease_rule_change WHERE county_fips = %s)""", (P.RULE_VERSION, fips, fips, fips))
        cur.execute("SELECT depth_status, count(*) FROM lease_rule WHERE county_fips = %s GROUP BY 1 ORDER BY 2 DESC", (fips,))
        print(cur.fetchall())


if __name__ == "__main__":
    main(sys.argv[1])
