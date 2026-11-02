#!/usr/bin/env python3
"""
The deed-index format suite.

    python3 platform/deeds/test_index_format.py

Three made-up county deliveries are built here, one per common export shape: Cass-style
pipe-delimited files with no header (separate grantor/grantee/legal/cross-reference files),
a fixed-width document dump with one dBASE party table keyed by role code, and an Excel
workbook with its own column names. The names and instruments are invented.
"""
import csv, io, json, os, shutil, struct, sys, tempfile, zipfile
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import index_format as F      # noqa: E402

FAILED = 0


def check(cond, label):
    global FAILED
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}")
    if not cond:
        FAILED += 1


def put(root, rel, data):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode("cp1252"))


def dbf(fields, rows, deleted=()):
    rlen = 1 + sum(w for _, w in fields)
    out = bytearray(struct.pack("<B3BIHH20x", 3, 126, 10, 6, len(rows), 32 + 32 * len(fields) + 1, rlen))
    for name, w in fields:
        out += name.encode().ljust(11, b"\0") + b"C" + bytes(4) + bytes([w, 0]) + bytes(14)
    out += b"\r"
    for i, r in enumerate(rows):
        out += (b"*" if i in deleted else b" ") + b"".join(v.encode().ljust(w)[:w] for v, (_, w) in zip(r, fields))
    return bytes(out + b"\x1a")


def xlsx(rows):
    b = io.BytesIO()
    shared = sorted({v for r in rows for v in r})
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   + "".join(f"<si><t>{escape(s)}</t></si>" for s in shared) + "</sst>")
        body = "".join(f'<row r="{i}">' + "".join(f'<c r="{chr(65 + j)}{i}" t="s"><v>{shared.index(v)}</v></c>' for j, v in enumerate(r) if v)
                       + "</row>" for i, r in enumerate(rows, 1))
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   f"<sheetData>{body}</sheetData></worksheet>")
    return b.getvalue()


print("values")
cases = {"09/14/2026 08:14:38": "2026-09-14", "20260914": "2026-09-14", "2026-09-14T00:00:00": "2026-09-14",
         "3/1/47": "1947-03-01", "3/1/21": "2021-03-01", "14-SEP-2026": "2026-09-14", "00/00/0000": None, "": None,
         "13/45/2026": None, "01/01/1601": None}
got = {k: F.parse_date(k) for k in cases}
check(got == cases, f"dates in every common layout, two-digit years kept in the past, junk refused ({[k for k in cases if got[k] != cases[k]]})")
check(F.parse_money("$6,722.70") == 6722.70 and F.parse_money("0.00") is None and F.parse_money("N/A") is None,
      "a consideration of 0.00 means none was stated")
check(F.name_norm("DUCK, CHRISTOPHER, MANAGING MEMBER") == "DUCK CHRISTOPHER MANAGING MEMBER" and F.name_norm("Smith & Sons, Inc.") == "SMITH AND SONS INC",
      "names are normalised for matching: punctuation dropped, & spelled out")
classes = {"WDVL": "deed", "QCD": "deed", "DT": "deed_of_trust", "REL": "release", "ROW": "easement", "OGL": "lease",
           "MD": "mineral_deed", "AFFH": "affidavit", "ASMT": "assignment", "PLAT": "plat", "LP": "lis_pendens",
           "WARRANTY DEED WITH VENDOR'S LIEN": "deed", "DEED OF TRUST": "deed_of_trust", "RELEASE OF LIEN": "release",
           "RIGHT OF WAY EASEMENT": "easement", "OIL AND GAS LEASE": "lease", "MINERAL DEED": "mineral_deed",
           "ASSIGNMENT OF OIL AND GAS LEASE": "assignment", "ZZTOP": "other", "": "unknown"}
got = {k: F.doc_class(k) for k in classes}
check(got == classes, f"county codes and descriptions sort into the platform's classes ({[k for k in classes if got[k] != classes[k]]})")

print("legal descriptions")
L = F.parse_legal_text
check(L("SEC 12 BLK 37 T-1-N T&P RR CO 640 AC") == {"section": "12", "block": "37", "township": "1-N", "survey": "T&P RR CO", "acres": "640"},
      "a West Texas railroad section: section, block, township, survey, acres")
check(L("Section 5, Block A-36, H & TC RR Co Survey, Abstract 1147") ==
      {"section": "5", "block": "A-36", "survey": "H&TC RR Co".upper(), "abstract": "1147"}, "spelled out, with an abstract number")
check(L("LOT 5 BLK 3 SUNSET HILLS ADDITION") == {"lot": "5", "block": "3", "subdivision": "SUNSET HILLS ADDITION"}, "a town lot")
check(L("LOTS 7 & 8, BLOCK 2, ORIGINAL TOWN").get("lot") == "7&8", "two lots")
s = L("M. D. FRAZIER SURVEY, A-354, 8.0 ACRES")
check(s.get("survey") == "M. D. FRAZIER" and s.get("abstract") == "354" and s.get("acres") == "8.0", f"a named survey with its abstract and acres ({s})")
check(L("AFFIDAVIT PURSUANT TO SECTION 5.028 OF THE TEXAS PROPERTY CODE") == {}, "a statute's section number is not a land section")
check(L("12.5 ACRES") == {"acres": "12.5"} and "abstract" not in L("A 5 AC TRACT"), "acres are not read as an abstract number")

tmp = tempfile.mkdtemp()
try:
    print("Cass-style: pipe files, no header, one file per table")
    a = os.path.join(tmp, "cassish")
    put(a, "Index/DOCUMENT.TXT",
        "2026000001|0|09/14/2026 08:14:38|WDVL|S|V|3|||||DEFAULT|08/01/2026||0.00|0.00|0.00|0.00|NONE|NONE|\r\n"
        "2026000002|0|09/14/2026 08:20:00|DT|S|V|10|||||DEFAULT|08/01/2026||125000.00|0.00|0.00|0.00|NONE|NONE|\r\n"
        "2026000003|0|99/99/2026 09:00:00|ROW|S|V|2|||||DEFAULT|||0.00|0.00|0.00|0.00|NONE|NONE|\r\n"
        "2026000003|0|09/15/2026 09:00:00|ROW|S|V|2|||||DEFAULT|08/10/2026||0.00|0.00|0.00|0.00|NONE|NONE|\r\n"
        "2026000004|0|09/15/2026 10:00:00|ZZTOP|S|V|1|||||DEFAULT|||0.00|0.00|0.00|0.00|NONE|NONE|\r\n")
    put(a, "Index/GRANTORS.TXT", "2026000001|0|1|ACME HOLDINGS, LLC||| |||| \r\n2026000001|0|2|ROE|RICHARD, MANAGING MEMBER|| |||| \r\n"
        "2026000002|0|1|DOE|JANE|| |||| \r\n2026000003|0|1|ROE|RICHARD|| |||| \r\n2026999999|0|1|NOBODY|NEMO|| |||| \r\n")
    put(a, "Index/GRANTEES.TXT", "2026000001|0|1|DOE|JANE|| |||| \r\n2026000002|0|1|ACME HOLDINGS, LLC||| |||| \r\n"
        "2026000003|0|1|PINEY RURAL ELECTRIC COOPERATIVE||| |||| \r\n")
    put(a, "Index/LEGAL.TXT", "2026000001|0|1|SUBDIVISION||HOWE'S FIRST ADDITION|41|42|||||VOL.1, PG. 5 OF THE PLAT RECORDS|||||| |0.00|0\r\n"
        "2026000002|0|1|SUBDIVISION||HOWE'S FIRST ADDITION|41|42|||||\r\n"
        "2026000003|0|1|SURVEY|A WILLIAMS|1147|46.73||||||||RIGHT- OF- WAY EASEMENT\r\n"
        "2026000003|0|2|FREEFORM|SEC 12 BLK 37 T-1-N T&P RR CO\r\n")
    put(a, "Index/CROSSREF.TXT", "2026000001||||2026000002|0|DT|I\r\n2026000002||||2026000001|0|WDVL|I\r\n")
    for img in ("Images/2026/09/2026000001.tif", "Images/2026/09/2026000002_0001.tif", "Images/2026/09/2026000002_0002.tif", "Images/2026/09/1999000001.tif"):
        put(a, img, b"II*\0")
    prof = F.load_profile(os.path.join(HERE, "profiles", "cass.json"))
    out, stats = F.build(prof, a)
    rep = F.check(out, stats)
    docs = {d["instrument"]: d for d in out["documents"]}
    check(rep["documents"] == 4 and docs["2026000001"]["recorded"] == "2026-09-14" and docs["2026000001"]["instrument_date"] == "2026-08-01"
          and docs["2026000001"]["pages"] == 3 and docs["2026000001"]["doc_class"] == "deed", "documents: dates, page count and class from the real Cass layout")
    check(docs["2026000002"]["consideration"] == 125000.0 and docs["2026000001"]["consideration"] is None, "consideration read where stated")
    check(docs["2026000003"]["recorded"] == "2026-09-15" and rep["date_failures"] == 1,
          "an instrument listed twice keeps one row, the second filling what the first lacked; the bad date is counted")
    ps = [(p["instrument"], p["role"], p["seq"], p["name"]) for p in out["parties"]]
    check(("2026000001", "grantor", 2, "ROE, RICHARD, MANAGING MEMBER") in ps and ("2026000001", "grantee", 1, "DOE, JANE") in ps,
          "grantor and grantee files become one party table, last and first names joined")
    check(rep["parties_not_in_documents"] == 1 and rep["documents_without_parties"] == 1 and rep["documents_without_grantee"] == 1,
          "the check names a party with no document and a document with no parties")
    lg = {(l["instrument"], l["seq"]): l for l in out["legals"]}
    check(lg[("2026000001", 1)]["subdivision"] == "HOWE'S FIRST ADDITION" and lg[("2026000001", 1)]["lot"] == "41" and lg[("2026000001", 1)]["block"] == "42",
          "a subdivision row: the county's own lot and block columns")
    check(lg[("2026000003", 1)]["survey"] == "A WILLIAMS" and lg[("2026000003", 1)]["abstract"] == "1147" and lg[("2026000003", 1)]["acres"] == 46.73,
          "a survey row: survey, abstract and acres from the columns that row type uses")
    f = lg[("2026000003", 2)]
    check(f["section"] == "12" and f["block"] == "37" and f["township"] == "1-N" and f["survey"] == "T&P RR CO",
          "a free-text row is parsed into section, block, township and survey")
    check(len(out["xrefs"]) == 2 and out["xrefs"][0]["ref_instrument"] == "2026000002", "cross-references")
    check(docs["2026000002"]["image_paths"] == "Images/2026/09/2026000002_0001.tif;Images/2026/09/2026000002_0002.tif"
          and rep["images"] == {"documents_with_images": 2, "documents_without": 2, "image_files_not_in_index": 1},
          "images link by instrument number, page files grouped; an image with no index row is counted")
    check(rep["codes_not_classified"] == {"ZZTOP": 1}, "unknown document codes are listed so the table can be extended")

    print("fixed-width documents + one dBASE party table with role codes")
    b = os.path.join(tmp, "dbfish")
    put(b, "OPR/DOCS.TXT", "OPR 0000123 0045 0101 19870302 WARRANTY DEED                 SEC 12 BLK 37 T-1-N T&P RR CO 640 AC\r\n"
        "OPR 0000124 0045 0105 19870303 OIL AND GAS LEASE             N/2 SEC 14 BLK 37 T-1-N T&P RR CO\r\n"
        "\r\n")
    put(b, "OPR/NAMES.DBF", dbf([("INSTNO", 7), ("PTYPE", 2), ("NAME", 30)],
                                [("0000123", "OR", "SMITH JOHN"), ("0000123", "EE", "DOE JANE"), ("0000124", "OR", "DOE JANE"),
                                 ("0000124", "EE", "PERMIAN OIL CO"), ("0000124", "XX", "WITNESS"), ("0000124", "EE", "DELETED ROW")], deleted={5}))
    prof_b = {"county": "Testa", "documents": {"file": "OPR/DOCS.TXT", "format": "fixed", "book_type": "OPR",
              "widths": [["_", 1, 3], ["instrument", 5, 11], ["volume", 13, 16], ["page", 18, 21], ["recorded", 23, 30],
                         ["doc_desc", 32, 61], ["legal", 62, 120]]},
              "parties": {"file": "*names.dbf", "format": "dbf", "rename": {"INSTNO": "instrument", "PTYPE": "role", "NAME": "name"},
                          "role_map": {"OR": "grantor", "EE": "grantee"}},
              "legals": {"file": "OPR/DOCS.TXT", "format": "fixed", "widths": [["_", 1, 3], ["instrument", 5, 11], ["text", 62, 120]]}}
    out, stats = F.build(prof_b, b)
    rep = F.check(out, stats)
    docs = {d["instrument"]: d for d in out["documents"]}
    check(set(docs) == {"0000123", "0000124"} and docs["0000123"]["volume"] == "0045" and docs["0000123"]["recorded"] == "1987-03-02"
          and docs["0000123"]["book_type"] == "OPR", "fixed-width columns by position; the profile supplies the book type")
    check(docs["0000123"]["doc_class"] == "deed" and docs["0000124"]["doc_class"] == "lease", "a description with no code is classified from its words")
    check(rep["parties"] == 4 and rep["parties_with_unknown_role"] == 1 and not any(p["name"] == "DELETED ROW" for p in out["parties"]),
          "one party table split by role code; an unknown code and a deleted dBASE record are left out")
    lg = {l["instrument"]: l for l in out["legals"]}
    check(lg["0000123"]["section"] == "12" and lg["0000123"]["acres"] == 640.0 and lg["0000124"]["section"] == "14",
          "legals parsed from the description in the same fixed-width file")

    print("Excel with the county's own column names")
    c = os.path.join(tmp, "xlsxish")
    put(c, "export/OPR_Index.xlsx", xlsx([["Instrument #", "Rec Date", "Doc Type", "Grantor", "Grantee", "Legal"],
                                           ["2010-1", "1/4/2010", "WD", "SMITH JOHN", "DOE JANE", "LOT 5 BLK 3 SUNSET HILLS ADDITION"],
                                           ["2010-2", "40183", "DT", "DOE JANE", "FIRST BANK", ""]]))
    common = {"file": "*.xlsx", "format": "xlsx"}
    prof_c = {"county": "Testb",
              "documents": dict(common, rename={"Instrument #": "instrument", "Rec Date": "recorded", "Doc Type": "doc_type"}),
              "grantors": dict(common, rename={"Instrument #": "instrument", "Grantor": "name"}),
              "grantees": dict(common, rename={"Instrument #": "instrument", "Grantee": "name"}),
              "legals": dict(common, rename={"Instrument #": "instrument", "Legal": "text"})}
    out, stats = F.build(prof_c, c)
    rep = F.check(out, stats)
    check(rep["documents"] == 2 and rep["parties"] == 4 and {p["role"] for p in out["parties"]} == {"grantor", "grantee"},
          "an Excel sheet with a header row, renamed into the common columns")
    check(rep["date_failures"] == 1 and "40183" in rep["date_failure_examples"][0],
          "an Excel serial date that came through as a number is reported, not guessed at")
    check(out["legals"][0]["subdivision"] == "SUNSET HILLS ADDITION" and out["legals"][0]["lot"] == "5", "the legal column is parsed")

    print("writing")
    dest = os.path.join(tmp, "norm")
    F.write(out, rep, dest)
    for t in F.TABLES:
        rows = list(csv.DictReader(open(os.path.join(dest, f"{t}.csv"), encoding="utf-8")))
        check(list(rows[0].keys()) == F.TABLES[t] if rows else True, f"{t}.csv has exactly the common columns")
    saved = json.load(open(os.path.join(dest, "check.json")))
    check(saved["documents"] == 2, "check.json is written beside the tables")
    try:
        import duckdb
    except ImportError:
        check(True, "Parquet (skipped: duckdb not installed here)")
    else:
        con = duckdb.connect()
        n = con.execute(f"select count(*) from '{dest}/parties.parquet' p join '{dest}/documents.parquet' d using (instrument) where p.role = 'grantee'").fetchone()[0]
        check(saved["parquet"] and n == 2, "Parquet tables join on instrument (what the search reads)")

    print("the water facet")
    W = lambda *t, **k: F.water_class(*t, **k)[0]
    cases = {("WL", "WATER LEASE"): "water_lease", ("MEMORANDUM OF WATER PURCHASE AGREEMENT",): "water_lease",
             ("GROUNDWATER DEED",): "groundwater_deed", ("WD", "WARRANTY DEED", "GRANTOR RESERVES ALL GROUNDWATER RIGHTS"): "water_reservation",
             ("SALTWATER DISPOSAL AGREEMENT",): "swd", ("ESMT", "WATER LINE EASEMENT"): "water_easement",
             ("WATER WELL AGREEMENT",): "water_well", ("FRESH WATER SUPPLY DISTRICT NO 1 ASSESSMENT",): "water_district",
             ("AFFIDAVIT", "", "AQUIFER STORAGE"): "water_other", ("WD", "WARRANTY DEED"): "", ("OGL", "OIL AND GAS LEASE"): "",
             ("", "", ""): ""}
    got = {k: W(*k) for k in cases}
    check(got == cases, f"the instruments that decide who controls a tract's water sort into their classes ({[k for k in cases if got[k] != cases[k]]})")
    check(F.water_class("WD", "WARRANTY DEED", "RESERVING ALL GROUND WATER") == ("water_reservation", "RESERVING ALL GROUND WATER; GROUND WATER"),
          "the words that said so are kept as the terms")
    check(W("LOT 1 CLEARWATER ADDITION", legal=True) == "" and W("WATER STREET LOT 4", legal=True) == ""
          and W("N/2 SEC 4 BLK 36 WATER LINE EASEMENT", legal=True) == "water_easement" and W("ALL GROUNDWATER UNDER SEC 9", legal=True) == "water_other",
          "a legal description speaks only when it names a water subject; a water-named subdivision or street does not")
    w = os.path.join(tmp, "waterish")
    put(w, "idx/DOCS.TXT",
        "INST|RECDATE|TYPE|DESC|REMARKS|LEGAL\r\n"
        "W1|01/05/2021|WL|WATER LEASE||SEC 3 BLK 36 T-2-N T&P RR CO\r\n"
        "W2|02/05/2021|WD|WARRANTY DEED|GRANTOR RESERVES ALL GROUNDWATER RIGHTS|SEC 3 BLK 36 T-2-N T&P RR CO\r\n"
        "W3|03/05/2021|ESMT|EASEMENT||WATER LINE EASEMENT ACROSS N/2 SEC 4 BLK 36 T-2-N\r\n"
        "W4|04/05/2021|AGMT|SALTWATER DISPOSAL AGREEMENT||SEC 5 BLK 36 T-2-N\r\n"
        "W5|05/05/2021|WD|WARRANTY DEED||LOT 1 CLEARWATER ADDITION\r\n"
        "W6|06/05/2021|GWD|GROUNDWATER DEED||SEC 6 BLK 36 T-2-N\r\n")
    dw = {"file": "idx/DOCS.TXT", "format": "delimited", "delimiter": "|", "header": True}
    prof_w = {"county": "Testw",
              "documents": dict(dw, rename={"INST": "instrument", "RECDATE": "recorded", "TYPE": "doc_type", "DESC": "doc_desc", "REMARKS": "remarks"}),
              "legals": dict(dw, rename={"INST": "instrument", "LEGAL": "text"})}
    out, stats = F.build(prof_w, w)
    rep = F.check(out, stats)
    docs = {d["instrument"]: d for d in out["documents"]}
    want = {"W1": "water_lease", "W2": "water_reservation", "W3": "water_easement", "W4": "swd", "W5": "", "W6": "groundwater_deed"}
    got = {k: docs[k]["water"] for k in want}
    check(got == want, f"built documents carry the facet from code, description, remarks or legal text ({[k for k in want if got[k] != want[k]]})")
    check(docs["W2"]["doc_class"] == "deed" and docs["W2"]["water_terms"].startswith("RESERVES ALL GROUNDWATER")
          and docs["W3"]["doc_class"] == "easement", "the facet sits beside doc_class, never replacing it")
    check(rep["by_water"] == {"water_lease": 1, "water_reservation": 1, "water_easement": 1, "swd": 1, "groundwater_deed": 1}
          and rep["water_codes"] == {"WL": 1, "WD": 1, "ESMT": 1, "AGMT": 1, "GWD": 1},
          "the check report counts the facet and lists the county's own codes behind it")
    F.write(out, rep, os.path.join(w, "normalized"))
    with open(os.path.join(w, "normalized", "documents.csv"), encoding="utf-8") as fh:
        hdr = next(csv.reader(fh))
    check("water" in hdr and "water_terms" in hdr and hdr.index("water") == hdr.index("doc_class") + 1, "the written table has the two water columns")

    print("command line")
    rc = F.main(["build", "--profile", os.path.join(HERE, "profiles", "cass.json"), "--root", a])
    check(rc == 0 and os.path.exists(os.path.join(a, "normalized", "documents.csv")), "build writes to <delivery>/normalized by default")
    try:
        F.build({"county": "X", "documents": {"file": "nothing*.txt"}}, a)
        check(False, "a profile pointing at a missing file says so")
    except FileNotFoundError as e:
        check("nothing*.txt" in str(e), "a profile pointing at a missing file says so")
    for name in sorted(n for n in os.listdir(os.path.join(HERE, "profiles")) if n.endswith(".json")):
        p = F.load_profile(os.path.join(HERE, "profiles", name))
        check(all(set(F.READERS) >= {s.get("format", "delimited")} for k, s in p.items() if isinstance(s, dict) and "file" in s),
              f"profiles/{name} loads and names only known formats")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{'all passed' if not FAILED else f'{FAILED} FAILED'}")
sys.exit(1 if FAILED else 0)
