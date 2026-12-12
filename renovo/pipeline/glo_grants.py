"""Load a county's GLO Land Grant harvest into glo_land_grant (one row per abstract; the record with a patent wins).

    python -m pipeline.glo_grants 48317            (needs psycopg; reads data/raw/glo_land_grants/<fips>_land_grants.csv)
    python -m pipeline.glo_grants 48317 --emit     (writes schema/_glo_load/glo_grants_<fips>.sql for psql instead)

The CSV comes from the browser harvest of https://www.glo.texas.gov land-grant search (one query per abstract,
then each record's detail page); columns: abstract, glo_record_id, glo_pdf, County, Abstract, District Class,
File Number, Original Grantee, Patentee, Title Date, Patent Date, Patent Number, Patent Volume, Certificate,
Part Section, Survey Block Township, Acres. Existing rows keep their local_pdf and county_record.
"""
import csv, datetime, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.dirname(HERE)
ROOT = os.path.dirname(DB)


def pdate(s):
    try:
        return datetime.datetime.strptime((s or "").strip(), "%d %b %Y").date().isoformat()
    except ValueError:
        return None


def sbt(s):
    """'18 Texas and Pacific Railway Company 36 2N' -> (section, block, township)."""
    toks = (s or "").split()
    sec = toks[0] if toks and re.match(r"^[0-9A-Z\-]+$", toks[0]) else None
    m = re.search(r"\b([A-Z]?\d{1,3}[A-Z]?)\s+(\d[NS])\s*$", s or "")
    if m:
        return sec, m.group(1), "T" + m.group(2)
    m = re.search(r"\b([A-Z]?\d{1,3}[A-Z]?)\s*$", s or "")
    return sec, (m.group(1) if m and len(toks) > 1 else None), None


def rows(fips):
    path = os.path.join(ROOT, "data", "raw", "glo_land_grants", "%s_land_grants.csv" % fips)
    best = {}
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        a = r["abstract"]
        score = (1 if r.get("Patent Number") else 0, 1 if r.get("District Class") not in ("Scrap File", "Mineral Application") else 0)
        if a not in best or score > best[a][0]:
            best[a] = (score, r)
    for a, (_, r) in sorted(best.items(), key=lambda x: int(re.sub(r"\D", "", x[0]) or 0)):
        sec, blk, twp = sbt(r.get("Survey Block Township"))
        ac = re.sub(r"[^\d.]", "", r.get("Acres") or "") or None
        yield (fips, a, r.get("glo_record_id"), r.get("District Class") or None, r.get("File Number") or None,
               r.get("Original Grantee") or None, r.get("Patentee") or None, pdate(r.get("Patent Date")),
               r.get("Patent Number") or None, r.get("Patent Volume") or None, r.get("Certificate") or None,
               r.get("Part Section") or None, sec, blk, twp, ac, r.get("glo_pdf") or None)


SQL = """INSERT INTO glo_land_grant (county_fips, abstract_no, tract_id, glo_record_id, district_class, file_number, original_grantee,
    patentee, patent_date, patent_number, patent_volume, certificate, part_section, section, block, township, acres, glo_pdf_url)
SELECT %s, %s, (SELECT id FROM survey_tract WHERE county_fips = %s AND abstract_label = 'A-' || %s ORDER BY acres DESC NULLS LAST LIMIT 1),
       %s, %s, %s, %s, %s, %s::date, %s, %s, %s, %s, %s, %s, %s, %s::numeric, %s
ON CONFLICT (county_fips, abstract_no) DO UPDATE SET glo_record_id = EXCLUDED.glo_record_id, district_class = EXCLUDED.district_class,
    file_number = EXCLUDED.file_number, original_grantee = EXCLUDED.original_grantee, patentee = EXCLUDED.patentee,
    patent_date = EXCLUDED.patent_date, patent_number = EXCLUDED.patent_number, patent_volume = EXCLUDED.patent_volume,
    certificate = EXCLUDED.certificate, part_section = EXCLUDED.part_section, section = EXCLUDED.section, block = EXCLUDED.block,
    township = EXCLUDED.township, acres = EXCLUDED.acres, glo_pdf_url = coalesce(EXCLUDED.glo_pdf_url, glo_land_grant.glo_pdf_url)"""


def main():
    fips = sys.argv[1]
    data = list(rows(fips))
    if "--emit" in sys.argv:
        q = lambda v: "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"
        out = os.path.join(DB, "schema", "_glo_load", "glo_grants_%s.sql" % fips)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("BEGIN;\n")
            for r in data:
                vals = [q(x) for x in r]
                fh.write(SQL.replace("%s::date", "%s").replace("%s::numeric", "%s") % tuple(
                    vals[:2] + [vals[0], vals[1]] + vals[2:]) + ";\n")
            fh.write("COMMIT;\nSELECT district_class, count(*), count(patent_number) FROM glo_land_grant WHERE county_fips = '%s' GROUP BY 1 ORDER BY 2 DESC;\n" % fips)
        print("wrote", out, len(data))
        return
    from .dbconn import connect
    with connect() as conn:
        for r in data:
            conn.execute(SQL, r[:2] + (r[0], r[1]) + r[2:])
    print("loaded %d abstracts" % len(data))


if __name__ == "__main__":
    main()
