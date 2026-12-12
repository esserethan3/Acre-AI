"""Load RRC PDQ oil-lease production into lease_production.

Input is the TSV produced from RRC_Production_Data.csv:

    district <tab> lease_no <tab> YYYYMM <tab> o|g <tab> volume

The PDQ file carries its own district numbering, 01-14, which is not the RRC
district label the rest of this database uses. The mapping below is the RRC's
district order with 6E in seventh place and 12 unused; it was confirmed against
the data by matching each PDQ district's lease numbers to the GAS_RRCID values
of wells in each RRC district -- PDQ 10 matched District 08 at 97.3% against
30.6% for the runner-up, and PDQ 11 matched 8A at 85.7% against 34.0%.

Usage:
    python load/load_production.py [path_to_tsv]
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect

PDQ_TO_RRC = {
    "01": "01", "02": "02", "03": "03", "04": "04", "05": "05",
    "06": "06", "07": "6E", "08": "7B", "09": "7C", "10": "08",
    "11": "8A", "13": "09", "14": "10",
}

DEFAULT_TSV = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "processed", "production", "pdq_oil_rows.tsv")


def main():
    tsv = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TSV
    if not os.path.exists(tsv):
        sys.exit("no such file: %s\nRun the awk extract first (see README)." % tsv)

    t0 = time.time()
    # connect() yields the connection, it does not return one
    with connect() as conn:
        _load(conn, tsv, t0)


def _load(conn, tsv, t0):
    cur = conn.cursor()

    cur.execute("""
        CREATE TEMP TABLE _prod_stage (
            district text, lease_no char(6), month date,
            kind char(1), vol bigint) ON COMMIT DROP""")

    unknown = {}
    rows = skipped = 0
    with cur.copy("COPY _prod_stage (district, lease_no, month, kind, vol) "
                  "FROM STDIN") as cp:
        with open(tsv, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                p = line.rstrip("\n").split("\t")
                if len(p) != 5:
                    skipped += 1
                    continue
                pdq, lease, ym, kind, vol = p
                rrc = PDQ_TO_RRC.get(pdq)
                if rrc is None:
                    unknown[pdq] = unknown.get(pdq, 0) + 1
                    skipped += 1
                    continue
                # a zero row carries no information and there are a lot of them
                if vol == "0":
                    continue
                cp.write("%s\t%s\t%s-%s-01\t%s\t%s\n"
                         % (rrc, lease.zfill(6), ym[:4], ym[4:6], kind, vol))
                rows += 1

    print("  staged %s rows in %ds (%s skipped)"
          % (f"{rows:,}", time.time() - t0, f"{skipped:,}"))
    if unknown:
        print("  UNKNOWN PDQ districts, not loaded:", unknown)

    cur.execute("ANALYZE _prod_stage")

    # Re-runnable: replace whatever was there rather than colliding on the key.
    cur.execute("TRUNCATE lease_production")
    cur.execute("""
        INSERT INTO lease_production (district, lease_no, month, oil_bbl, gas_mcf)
        SELECT district, lease_no, month,
               -- FILTER yields NULL, not 0, when no row matches: a lease with
               -- oil and no casinghead gas in a month would violate NOT NULL
               coalesce(sum(vol) FILTER (WHERE kind = 'o'), 0),
               coalesce(sum(vol) FILTER (WHERE kind = 'g'), 0)
        FROM   _prod_stage
        GROUP  BY district, lease_no, month""")
    print("  lease_production: %s rows" % f"{cur.rowcount:,}")

    cur.execute("ANALYZE lease_production")

    # The trailing twelve months are measured from the newest month present in
    # the file, not from today: the RRC publishes on a lag and "last 12 months"
    # has to mean the same window for every lease or the comparison is noise.
    cur.execute("SELECT max(month) FROM lease_production")
    last = cur.fetchone()[0]
    if last is None:
        sys.exit("nothing loaded")
    print("  newest month in the file: %s" % last)

    cur.execute("TRUNCATE lease_production_summary")
    cur.execute("""
        INSERT INTO lease_production_summary
            (district, lease_no, oil_12, gas_12, boe_12,
             oil_total, gas_total, first_month, last_month, months_prod)
        SELECT district, lease_no,
               coalesce(sum(oil_bbl) FILTER (WHERE month > %(last)s - interval '12 months'), 0),
               coalesce(sum(gas_mcf) FILTER (WHERE month > %(last)s - interval '12 months'), 0),
               round(coalesce(sum(oil_bbl) FILTER (WHERE month > %(last)s - interval '12 months'), 0)
                   + coalesce(sum(gas_mcf) FILTER (WHERE month > %(last)s - interval '12 months'), 0) / 6.0),
               coalesce(sum(oil_bbl), 0), coalesce(sum(gas_mcf), 0),
               min(month), max(month),
               count(*) FILTER (WHERE oil_bbl > 0 OR gas_mcf > 0)
        FROM   lease_production
        GROUP  BY district, lease_no""", {"last": last})
    print("  lease_production_summary: %s leases" % f"{cur.rowcount:,}")

    cur.execute("ANALYZE lease_production_summary")
    conn.commit()
    print("done in %ds" % (time.time() - t0))


if __name__ == "__main__":
    main()
