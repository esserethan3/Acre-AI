"""Extract production from the RRC PDQ dump into COPY files for psql.

    python load/pdq_extract.py [path\\to\\PDQ_DSV.zip] [--months 36]

Reads two tables straight out of the zip (no unzipping; the lease table alone
is ~13 GB uncompressed):

    OG_LEASE_CYCLE      -> stage_pdq_month.tsv  (nonzero months in the window)
                           stage_pdq_lease.tsv  (names from each lease's newest month)
    OG_WELL_COMPLETION  -> stage_pdq_well.tsv   (API number -> lease / gas ID)

and writes them with a _load.sql into db/schema/_prod_load/, which the Docker
container sees as /schema/_prod_load. Then:

    docker exec permian-db psql -U permian -d permian -f /schema/_prod_load/_load.sql

The window runs back --months from the newest production month the dump
declares (GP_DATE_RANGE_CYCLE). A full pass takes 10-20 minutes on a laptop;
it is one read of the zip.
"""
import argparse, glob, io, os, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.dirname(HERE)
OUT = os.path.join(DB, "schema", "_prod_load")
# PDQ numbers districts 01-14; the RRC label is what the rest of the database uses
PDQ_TO_RRC = dict(zip(["%02d" % i for i in range(1, 15)],
                      "01 02 03 04 05 06 6E 7B 7C 08 8A 8B 09 10".split()))


def esc(s):
    return s.replace("\\", "").replace("\t", " ").strip()


def rows(z, name, limit=None):
    with z.open(name) as fh:
        it = io.TextIOWrapper(fh, encoding="latin-1", newline="")
        head = next(it).rstrip("\r\n").split("}")
        idx = {c: i for i, c in enumerate(head)}
        for n, line in enumerate(it):
            if limit and n >= limit:
                return
            yield idx, line.rstrip("\r\n").split("}")


def find_zip(arg):
    if arg:
        return arg
    cands = (glob.glob(os.path.join(os.path.expanduser("~"), "Downloads", "PDQ_DSV*.zip")) +
             glob.glob(os.path.join(os.path.dirname(DB), "data", "raw", "rrc_pdq", "PDQ_DSV*.zip")))
    if not cands:
        sys.exit("PDQ_DSV.zip not found; pass its path")
    return max(cands, key=os.path.getmtime)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip", nargs="?")
    ap.add_argument("--months", type=int, default=36)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--limit", type=int, help="rows per table, for a quick test")
    a = ap.parse_args()
    path = find_zip(a.zip)
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    z = zipfile.ZipFile(path)
    _, dr = next(rows(z, "GP_DATE_RANGE_CYCLE_DATA_TABLE.dsv"))
    newest = int(dr[1])
    y, m = divmod(newest // 100 * 12 + newest % 100 - 1 - (a.months - 1), 12)
    start = (y * 100 + m + 1)
    print("%s: newest month %d, keeping %d on" % (os.path.basename(path), newest, start))

    names = {}
    n = kept = 0
    with open(os.path.join(a.out, "stage_pdq_month.tsv"), "w", encoding="utf8", newline="\n") as fo:
        for idx, f in rows(z, "OG_LEASE_CYCLE_DATA_TABLE.dsv", a.limit):
            n += 1
            ym = f[idx["CYCLE_YEAR_MONTH"]]
            if not ym.isdigit() or int(ym) < start:
                continue
            d = PDQ_TO_RRC.get(f[idx["DISTRICT_NO"]]) or f[idx["DISTRICT_NAME"]]
            key = (d, f[idx["OIL_GAS_CODE"]], "%06d" % int(f[idx["LEASE_NO"]] or 0))
            vols = [int(f[idx[c]] or 0) for c in ("LEASE_OIL_PROD_VOL", "LEASE_GAS_PROD_VOL",
                                                  "LEASE_COND_PROD_VOL", "LEASE_CSGD_PROD_VOL")]
            if any(vols):
                fo.write("\t".join(key) + "\t%s-%s-01\t" % (ym[:4], ym[4:]) + "\t".join(map(str, vols)) + "\n")
                kept += 1
            prev = names.get(key)
            if prev is None or ym > prev[0]:
                names[key] = (ym, [esc(f[idx[c]]) for c in ("LEASE_NAME", "OPERATOR_NO", "OPERATOR_NAME",
                                                            "FIELD_NO", "FIELD_NAME", "GAS_WELL_NO")])
            if n % 5000000 == 0:
                print("  %dM lease-month rows read, %d kept (%ds)" % (n // 1000000, kept, time.time() - t0))
    with open(os.path.join(a.out, "stage_pdq_lease.tsv"), "w", encoding="utf8", newline="\n") as fo:
        for key, (_, v) in names.items():
            fo.write("\t".join(key) + "\t" + "\t".join(v) + "\n")
    print("  lease table: %d rows read, %d production rows, %d leases/gas wells" % (n, kept, len(names)))

    w = 0
    with open(os.path.join(a.out, "stage_pdq_well.tsv"), "w", encoding="utf8", newline="\n") as fo:
        for idx, f in rows(z, "OG_WELL_COMPLETION_DATA_TABLE.dsv", a.limit):
            cc, uq = f[idx["API_COUNTY_CODE"]].strip(), f[idx["API_UNIQUE_NO"]].strip()
            if not (cc.isdigit() and uq.isdigit()):
                continue
            d = PDQ_TO_RRC.get(f[idx["DISTRICT_NO"]]) or f[idx["DISTRICT_NAME"]]
            fo.write("\t".join(["%03d%05d" % (int(cc), int(uq)), d, f[idx["OIL_GAS_CODE"]],
                                "%06d" % int(f[idx["LEASE_NO"]] or 0), esc(f[idx["WELL_NO"]]),
                                f[idx["WELLBORE_SHUTIN_DT"]], f[idx["WELL_SHUTIN_DT"]],
                                f[idx["WELL_14B2_STATUS_CODE"]], f[idx["WELLBORE_LOCATION_CODE"]]]) + "\n")
            w += 1
    print("  well completions: %d" % w)

    base = "/schema/" + os.path.basename(a.out.rstrip("/\\"))
    with open(os.path.join(a.out, "_load.sql"), "w", encoding="utf8", newline="\n") as fo:
        fo.write("\\set ON_ERROR_STOP on\n\\i '/schema/024_production_pdq.sql'\n"
                 "TRUNCATE stage_pdq_month, stage_pdq_lease, stage_pdq_well;\n"
                 "\\copy stage_pdq_month (district, oil_gas, lease_no, month, oil_bbl, gas_mcf, cond_bbl, csgd_mcf) FROM '%s/stage_pdq_month.tsv'\n"
                 "\\copy stage_pdq_lease FROM '%s/stage_pdq_lease.tsv'\n"
                 "\\copy stage_pdq_well FROM '%s/stage_pdq_well.tsv'\n"
                 "\\i '/schema/025_link_production_pdq.sql'\n"
                 "\\i '/schema/027_lease_sheet_check.sql'\n" % (base, base, base))
    print("wrote %s in %ds\nload with:\n    docker exec permian-db psql -U permian -d permian -f %s/_load.sql"
          % (a.out, time.time() - t0, base))


if __name__ == "__main__":
    main()
