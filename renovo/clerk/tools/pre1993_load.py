"""Build _q/pre1993_load.sql from the hand-abstracted pre-1993 instruments and
the GLO Land Grant records for the Martin top-10 package.

    python -m clerk.tools.pre1993_load      (from db/)

Inputs (data/processed/opportunity_top10_package/):
    chain_pre1993/track*_instruments.csv   one row per instrument read
    glo_landgrant_top10.csv                GLO record per abstract
    *_patent_*.pdf                         downloaded GLO patent files
Rows load into instrument / instrument_party / instrument_legal (adapter
'pre1993_abstract') plus instrument_abstract, and glo_land_grant. GLO patents
also load as instruments in series 'GLO' so they head the runsheet.
Rows marked as not about a target tract, or as post-1993 mis-cites, are skipped.
"""
import csv, glob, os, re, sys

FIPS = "48317"
HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.dirname(os.path.dirname(HERE))
ROOT = os.path.dirname(DB)
PKG = os.path.join(ROOT, "data", "processed", "opportunity_top10_package")
OUT = os.path.join(DB, "_q", "pre1993_load.sql")
TMP = OUT + ".tmp"
TARGETS = {"A-871", "A-697", "A-692", "A-314", "A-316", "A-160", "A-154", "A-1050", "A-671", "A-767"}

TYPE_MAP = [  # (pattern, inst_type, category); order matters
    (r"patent", "PATENT", "CONVEYANCE"),
    (r"quitclaim", "QUITCLAIM", "CONVEYANCE"),
    (r"release of (oil|gas|lease)|lease release", "LEASE_RELEASE", "RELEASE"),
    (r"release", "LIEN_RELEASE", "RELEASE"),
    (r"right-of-way|right of way|easement", "EASEMENT_SURFACE", "SURFACE"),
    (r"warranty", "WARRANTY_DEED", "CONVEYANCE"),
    (r"heirship", "AFFIDAVIT_OF_HEIRSHIP", "AFFIDAVIT"),
    (r"\bwill\b|probate", "PROBATE_RECORD", "PROBATE"),
    (r"trust agreement", "CONVEYANCE", "CONVEYANCE"),
    (r"assignment|unpaid land", "ASSIGNMENT", "CONVEYANCE"),
    (r"lease", "OIL_GAS_LEASE", "LEASE"),
    (r"deed", "DEED", "CONVEYANCE"),
]
CONF = {"high": 0.9, "medium": 0.7, "med": 0.7, "low": 0.5}


def q(v):
    if v is None or v == "":
        return "NULL"
    return "'" + str(v).replace("'", "''") + "'"


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9& ]", " ", s.upper())).strip()


def date_of(s):
    """(iso date or None, approximate?)"""
    s = s or ""
    m = re.search(r"\b(1[89]\d\d|20\d\d)-(\d\d)-(\d\d)\b", s)
    if m:
        return m.group(0), False
    m = re.search(r"\b(1[89]\d\d|20\d\d)-(\d\d)\b", s)
    if m:
        return "%s-%s-01" % m.groups(), True
    m = re.search(r"\b(1[89]\d\d)\b", s)
    if m:
        return m.group(1) + "-01-01", True
    return None, False


def tracts_of(r):
    txt = " ".join([r["abstract_label"], r["applies_to_tract"]])
    app = r["applies_to_tract"].strip().lower()
    if re.match(r"^(no|none|n/a|not |unclear)", app) or "(neg)" in r["abstract_label"]:
        return []
    found = set(re.findall(r"A-\d+", txt))
    for p in re.findall(r"\bP-(\d+)", r["abstract_label"]):
        found.add("A-" + p)
    return sorted(found & TARGETS)


def aliquot_of(r, tract):
    app = r["applies_to_tract"]
    m = re.search(r"\(([^)]*)\)", app)
    if app.lower().startswith("partial") and m:
        return m.group(1)[:60]
    m = re.search(r"A-\d+\s*\(([^)]*)\)", app)
    if m and tract in app:
        return m.group(1)[:60]
    if tract == "A-1050" and "NE/4" in (app + r["legal"]):
        return "NE/4"
    return None


def page_last(cite, page):
    """Last page from a cite like 'DR 53/97-99'; NULL when only one page is given."""
    m = re.search(r"/\s*(\d+)\s*-\s*(\d+)", cite or "")
    if m and str(page).isdigit():
        a, b = int(m.group(1)), int(m.group(2))
        if b < a:  # '97-9' style
            b = int(str(a)[:len(str(a)) - len(str(b))] + str(b))
        if a == int(page) and 0 <= b - a <= 30:
            return str(b)
    return "NULL"


def kind(t):
    tl = t.lower()
    for pat, it, cat in TYPE_MAP:
        if re.search(pat, tl):
            return it, cat
    return "UNKNOWN", "OTHER"


def split_names(s):
    out = []
    s = re.sub(r"Texas\s*(&|and)\s*Pacific", "Texas and Pacific", s or "", flags=re.I)
    s = re.sub(r"\b(Canda),?\s*(Drake)\s*(&|and)\s*(Strauss)", r"\1, \2 and \4", s)
    for n in re.split(r";|\s*&\s*(?=[A-Z][a-z]+\s)", s):
        n = n.strip(" ,.")
        if n and n.lower() not in ("none", "n/a", "?"):
            out.append(n[:200])
    return out


def main():
    rows = []
    for f in sorted(glob.glob(os.path.join(PKG, "chain_pre1993", "track*_instruments.csv"))):
        for r in csv.DictReader(open(f, encoding="utf-8-sig")):
            r["_file"] = os.path.relpath(f, ROOT).replace("\\", "/")
            rows.append(r)
    merged = {}
    for r in rows:
        m = re.search(r"\b(DR|OGL|OPR|DT|PM)\s*(\d+[A-Z]?)\s*/\s*(\d+)", r["cite"])
        if not m:
            continue
        series, vol, page = m.groups()
        if series in ("OPR",) or "post-1993" in r["applies_to_tract"]:
            continue
        ts = tracts_of(r)
        if not ts:
            continue
        key = (series, vol, page)
        if key in merged:  # same instrument read twice: keep the fuller text, union tracts
            old = merged[key]
            old["_tracts"] |= set(ts)
            for k, v in r.items():
                if k.startswith("_"):
                    continue
                if len(v or "") > len(old.get(k) or ""):
                    old[k] = v
        else:
            r["_tracts"] = set(ts)
            r["_key"] = key
            merged[key] = r

    tr = {}  # abstract -> (section, block, township) from GLO csv
    glo = list(csv.DictReader(open(os.path.join(PKG, "glo_landgrant_top10.csv"), encoding="utf-8-sig")))
    for g in glo:
        tr["A-" + g["abstract"]] = (g["section"], g["block"], "T" + g["township"])

    sql = ["-- generated by clerk/tools/pre1993_load.py; do not edit by hand",
           "SET max_parallel_workers_per_gather = 0;", "BEGIN;",
           "DELETE FROM instrument WHERE county_fips = '%s' AND adapter = 'pre1993_abstract';" % FIPS,
           "DELETE FROM glo_land_grant WHERE county_fips = '%s';" % FIPS,
           "CREATE TEMP TABLE _tid AS SELECT DISTINCT ON (abstract_label) abstract_label, id FROM survey_tract "
           "WHERE county_fips = '%s' ORDER BY abstract_label, acres DESC NULLS LAST;" % FIPS]

    def add_instrument(series, vol, page, key, it, cat, raw_type, rec, dated, flags, conf, desc,
                       grantors, grantees, legals, abstract):
        sql.append("WITH i AS (INSERT INTO instrument (county_fips, series, inst_key, volume, page, inst_type_raw, "
                   "inst_type, category, recorded_date, instrument_date, description, grantor_count, grantee_count, "
                   "adapter, confidence, flags) VALUES (%s) RETURNING id)" % ", ".join([
                       q(FIPS), q(series), q(key), q(vol), q(page), q(raw_type[:120]), q(it), q(cat), q(rec), q(dated),
                       q(desc[:2000]), str(len(grantors)), str(len(grantees)), q("pre1993_abstract"), str(conf), q(flags)]))
        parts = []
        for role, names in (("grantor", grantors), ("grantee", grantees)):
            seen = set()
            for n, name in enumerate(names, 1):
                if name in seen:
                    continue
                seen.add(name)
                parts.append("(SELECT id FROM i), %s, %d, %s, %s, %s" % (
                    q(role), n, q(name), q(norm(name)),
                    "true" if re.search(r"\b(co|company|ry|railway|inc|corp|llc|bank|state of texas)\b", name, re.I) else "false"))
        sql.append(", p AS (INSERT INTO instrument_party (instrument_id, role, seq, name_raw, name_norm, is_entity) "
                   "VALUES " + ", ".join("(" + x + ")" for x in parts) + " RETURNING 1)" if parts else ", p AS (SELECT 1)")
        lv = []
        for n, (ab, aliq) in enumerate(legals, 1):
            s, b, t = tr.get(ab, (None, None, None))
            lv.append("SELECT (SELECT id FROM i), %d, %s, %s, %s, %s, 'T&P RR', %s, (SELECT id FROM _tid WHERE abstract_label = %s), 'abstract'"
                      % (n, q(aliq), q(s), q(b), q(t), q(ab.split("-")[1]), q(ab)))
        sql.append(", l AS (INSERT INTO instrument_legal (instrument_id, seq, aliquot, section, block, township, survey, "
                   "abstract, tract_id, match_method) " + " UNION ALL ".join(lv) + " RETURNING 1)")
        sql.append("INSERT INTO instrument_abstract (instrument_id, doc_type, legal_text, interest, reservations, "
                   "source_recital, applies_to, read_method, confidence, notes, recorded_raw, dated_raw, source_file, cite, page_last) "
                   "SELECT id, %s, %s FROM i;" % (", ".join(q(abstract.get(k)) for k in (
                       "type", "legal", "interest", "reservations", "source_recital", "applies_to_tract",
                       "read_method", "confidence", "notes", "recorded_date", "instrument_date", "_file", "cite")),
                       page_last(abstract.get("cite"), page)))

    n_inst = 0
    for key, r in sorted(merged.items(), key=lambda kv: kv[1]["instrument_date"]):
        series, vol, page = key
        it, cat = kind(r["type"])
        rec, rec_ap = date_of(r["recorded_date"])
        dated, dat_ap = date_of(r["instrument_date"])
        if not rec and dated:
            rec, rec_ap = dated, True
        flags = "hand_abstract;" + ("date_approx;" if (rec_ap or dat_ap) else "") + \
                ("ocr_only;" if "ocr" in r["read_method"].lower() and "eye" not in r["read_method"].lower() else "")
        conf = CONF.get(r["confidence"].strip().lower().split()[0] if r["confidence"].strip() else "", 0.7)
        legals = [(t, aliquot_of(r, t)) for t in sorted(r["_tracts"])]
        add_instrument(series, vol, page, "v%sp%s" % (vol, page), it, cat, r["type"], rec, dated, flags, conf,
                       r["legal"], split_names(r["grantors"]), split_names(r["grantees"]), legals, r)
        n_inst += 1

    # GLO patents as instruments (series GLO) plus the glo_land_grant table
    pdfs = {}
    for p in glob.glob(os.path.join(PKG, "*_patent_*.pdf")):
        m = re.match(r"A(\d+)_", os.path.basename(p))
        if m:
            pdfs["A-" + m.group(1)] = os.path.relpath(p, ROOT).replace("\\", "/")
    county_rec = {}
    for (series, vol, page), r in merged.items():
        if kind(r["type"])[0] == "PATENT":
            for t in r["_tracts"]:
                county_rec[t] = "%s %s/%s" % (series, vol, page)
    for g in glo:
        ab = "A-" + g["abstract"]
        sql.append("INSERT INTO glo_land_grant (county_fips, abstract_no, tract_id, glo_record_id, district_class, "
                   "file_number, original_grantee, patentee, patent_date, patent_number, patent_volume, certificate, "
                   "part_section, section, block, township, acres, glo_pdf_url, local_pdf, county_record) VALUES (" +
                   ", ".join([q(FIPS), q(g["abstract"]), "(SELECT id FROM _tid WHERE abstract_label = %s)" % q(ab),
                              q(g["glo_record_id"]), q(g["district_class"]), q(g["file_number"]),
                              q(g["original_grantee"]), q(g["patentee"]), q(g["patent_date"]), q(g["patent_number"]),
                              q(g["patent_volume"]), q(g["certificate"]), q(g["part_section"]), q(g["section"]),
                              q(g["block"]), q("T" + g["township"]), q(g["acres"]), q(g["glo_pdf"]),
                              q(pdfs.get(ab)), q(county_rec.get(ab))]) + ");")
        if g["patent_number"]:
            rec = {"type": "Patent (GLO record)", "legal": "Sec %s Blk %s T%s%s, %s ac, cert %s, GLO file %s (%s)" % (
                       g["section"], g["block"], g["township"], (" " + g["part_section"]) if g["part_section"] else "",
                       g["acres"], g["certificate"], g["file_number"], g["district_class"]),
                   "interest": "Patent from the State", "reservations": "",
                   "source_recital": "Original grantee: %s" % g["original_grantee"],
                   "applies_to_tract": ab, "read_method": "GLO Land Grant Database",
                   "confidence": "high",
                   "notes": ("Recorded in county at " + county_rec[ab]) if ab in county_rec else "County recording not found",
                   "recorded_date": "", "instrument_date": g["patent_date"], "_file": "glo_landgrant_top10.csv"}
            add_instrument("GLO", g["patent_volume"], g["patent_number"], "pat%s-%s" % (g["patent_volume"], g["patent_number"]),
                           "PATENT", "CONVEYANCE", "Patent (GLO)", g["patent_date"], g["patent_date"], "glo_patent;",
                           0.95, rec["legal"], ["State of Texas"], split_names(g["patentee"]),
                           [(ab, g["part_section"] or None)], rec)
    # cites from 1993+ instruments now resolve to the loaded rows
    sql.append("""UPDATE instrument_ref r SET ref_instrument_id = i.id
FROM instrument i WHERE i.county_fips = '%s' AND i.adapter = 'pre1993_abstract'
  AND r.ref_instrument_id IS NULL AND r.ref_series = i.series AND r.ref_volume = i.volume AND r.ref_page = i.page;""" % FIPS)
    sql.append("COMMIT;")
    sql.append("SELECT series, count(*) FROM instrument WHERE adapter = 'pre1993_abstract' GROUP BY 1;")
    sql.append("SELECT t.abstract_label, count(*) FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id "
               "JOIN survey_tract t ON t.id = l.tract_id WHERE i.adapter = 'pre1993_abstract' GROUP BY 1 ORDER BY 1;")
    sql.append("SELECT abstract_no, tract_id, local_pdf IS NOT NULL AS pdf, county_record FROM glo_land_grant ORDER BY 1;")
    with open(TMP, "w", encoding="utf-8") as fh:
        fh.write("\n".join(sql) + "\n")
    os.replace(TMP, OUT)  # the query runner picks up *.sql; write it complete
    print("wrote %s: %d instruments + %d GLO records" % (OUT, n_inst, len(glo)))


if __name__ == "__main__":
    main()
