#!/usr/bin/env python3
"""
lgs_returnlog — a county clerk's LGS "instrument return log" (the numeric index the
vendor prints one Word document a year) into the portal's instrument records.
    python3 platform/etl/lgs_returnlog.py --county Martin --src <dir>            # parse, report, no write
    python3 platform/etl/lgs_returnlog.py --county Martin --src <dir> --write    # cad_local/Martin.instruments.json
<dir> holds one folder per year with the year's documents; the numeric log is the
one named <year>N.docx (the GR and GE documents are the same rows sorted by party).

The log is a fixed-width report in Courier, 144 columns:
    NUMBER      TYPE                       VOL   PAGE  FILE DATE   TIME       INST DATE   LEGAL DESCRIPTION
      GRANTOR(S)                                      GRANTEE(S)                                      RETURN ADDRESS
An instrument is one line and then its party lines (grantor at column 2, grantee at
column 50, both continuing on further lines, and across a page break past the next
page's header). The return address column is not kept: it is the mailing address of a
party, not a fact about the land.

What this writes, per instrument (cad_local/<County>.instruments.json, the file
platform/portal/instruments.clerk_rows reads): the file number, the clerk's type text,
volume and page, file and instrument dates, the grantors and grantees as the index
spells them, the legal description as printed, and the survey unit parsed out of it
(section, block with its township, survey, abstract, lot, league and labor) so the
records desk can match the row to a tract's survey. "SEE RECORD" means the index
carries no legal description: the row can match a tract by its parties only, until
the instrument's page is read.
"""
from __future__ import annotations
import argparse, collections, datetime, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAD = os.path.join(ROOT, "cad_local")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HEAD = re.compile(r"INSTRUMENT RETURN LOG|^\s*MAILED OUT|^NUMBER\s+TYPE|^\s*GRANTOR\(S\)")
INST = re.compile(r"^(\d{5,10})\s")
# number, type, volume, page, file date, time, instrument date, legal: the same report whichever print,
# the columns a little different between the Word and the PDF prints, so the line is read by its parts
INST_LINE = re.compile(r"^(\d{5,10})\s+(.*?)\s+(\d{1,6})\s+(\d{1,5})\s+(\d\d/\d\d/\d{4})\s*(\d{1,2}:\d\d[ap]m)?\s*(\d\d/\d\d/\d{4})?\s*(.*)$")
COLS = {"number": (0, 12), "type": (12, 39), "vol": (39, 45), "page": (45, 51), "file_date": (51, 63), "time": (63, 74), "inst_date": (74, 86), "legal": (86, 144)}
GRANTOR, GRANTEE, RETURN = (2, 50), (50, 98), 98

SURVEY_PATTERNS = [(r"\bG ?& ?M ?M ?B ?& ?A\b", "G&MMB&A"), (r"\bT ?& ?P\b", "T&P RR CO"), (r"\bH ?& ?TC\b", "H&TC RR CO"), (r"\bT ?& ?NO\b", "T&NO RR CO"),
                   (r"\bG ?C ?& ?S ?F\b", "GC&SF RR CO"), (r"\bBAUER (?:&|AND) COCKRELL\b", "BAUER & COCKRELL")]


def lines_of(path: str) -> list[str]:
    """The report's lines: a Word document's paragraphs, or a text PDF's layout text (the
    later years come from the vendor's web system as PDFs in the same report)."""
    if path.lower().endswith(".pdf"):
        import subprocess
        txt = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, check=True).stdout
        return [l for l in txt.replace("\f", "\n").splitlines()]
    import docx
    return [p.text.replace("\xa0", " ") for p in docx.Document(path).paragraphs]


def layout_from(lines: list[str]) -> tuple[dict, tuple, tuple, int]:
    """The column edges as this document prints them, read from its own header lines; the
    Word and the PDF prints of the report differ by a column or two."""
    cols, party = dict(COLS), None
    for l in lines[:40]:
        if l.lstrip().startswith("NUMBER") and "LEGAL" in l:
            keys = [("number", "NUMBER"), ("type", "TYPE"), ("vol", "VOL"), ("page", "PAGE"), ("file_date", "FILE DATE"), ("time", "TIME"), ("inst_date", "INST DATE"), ("legal", "LEGAL")]
            starts = [l.find(w) for _, w in keys]
            if min(starts) >= 0:
                ends = starts[1:] + [max(len(l), 144)]
                cols = {k: (a, b) for (k, _), a, b in zip(keys, starts, ends)}
        if "GRANTOR(S)" in l and "GRANTEE(S)" in l:
            g1, g2, ra = l.find("GRANTOR(S)"), l.find("GRANTEE(S)"), l.find("RETURN ADDRESS")
            party = ((g1, g2), (g2, ra if ra > 0 else g2 + 48), ra if ra > 0 else g2 + 48)
    g = party or (GRANTOR, GRANTEE, RETURN)
    return cols, g[0], g[1], g[2]


def col(line: str, key: str, cols: dict | None = None) -> str:
    a, b = (cols or COLS)[key]
    return line[a:b].strip()


def parse_legal(text: str) -> dict:
    """The survey unit named by a legal description as the index prints it."""
    t = re.sub(r"\s+", " ", (text or "").upper()).strip()
    out: dict = {}
    if not t or t == "SEE RECORD":
        return out
    m = re.search(r"\bSEC(?:TION)?\.? ?(\d+[A-Z]?)\b", t)
    if m: out["Sec"] = m.group(1)
    m = re.search(r"\bBLK\.? ?([A-Z0-9]+)\b", t)
    blk = m.group(1) if m else ""
    m = re.search(r"\bT-? ?(\d+)-? ?([NS])\b|\bT([1-5])\b", t)          # "T3" alone: a ledger township written without N or S
    if m: blk = (blk + " " if blk else "") + (f"T{m.group(1)}{m.group(2)}" if m.group(1) else f"T{m.group(3)}")
    if blk: out["Block"] = blk
    for pat, v in SURVEY_PATTERNS:
        if re.search(pat, t):
            out["Survey"] = v; break
    m = re.search(r"\b([A-Z][A-Z&' ]{1,24}?) CSL\b", t)
    if m: out["Survey"] = m.group(1).strip() + " CSL"
    m = re.search(r"\b(?:A-|ABST\.? ?|ABSTRACT ?)(\d+)\b", t)
    if m: out["Abst"] = m.group(1)
    m = re.search(r"\bLOTS?\b ?([0-9A-Z,&\- ]+?)(?= BLK| BLOCK| OF| ADD| SUB|$)", t)
    if m: out["Lot"] = m.group(1).strip(" ,")
    m = re.search(r"\bLBR\.? ?(\d+)\b", t)
    if m: out["Labor"] = m.group(1)
    m = re.search(r"\bLGE\.? ?(\d+)\b", t)
    if m: out["League"] = m.group(1)
    m = re.search(r"\b(\d+(?:\.\d+)?) ?A(?:C|CRES)?\b", t)
    if m: out["Acres"] = m.group(1)
    m = re.match(r"^((?:[NSEW]{1,2}/[0-9]+ ?)+)", t)
    if m: out["Part"] = m.group(1).strip()
    if "Sec" not in out and out.get("League") and "CSL" in (out.get("Survey") or ""):
        out["Sec"] = out["League"]        # a county school land survey is laid out in leagues; the survey layer carries the league as the section
    if "Survey" not in out and re.search(r" T\d[NS]?$", out.get("Block", "")) and "Sec" in out:
        out["Survey"] = "T&P RR CO"       # a section, block and township with no survey named is the T&P grid
    secs = _sections(t, r",|&|AND")
    if len(secs) > 1:
        out["Secs"] = " ".join(secs)
    return out


def _sections(t: str, seps: str) -> list[str]:
    """Every section a description names ("SEC 25, 26 BLK 36", "SEC 7 & SEC 18"), where it names a
    single block: with sections in two blocks the pairing is the record's to read, not a guess."""
    if len(set(re.findall(r"\bBLK\.? ?([A-Z0-9]+)\b", t))) > 1:
        return []
    first = re.findall(r"\bSEC(?:TION)?\.? ?(\d+[A-Z]?)\b", t)
    listed = [n for lst in re.findall(rf"\bSEC(?:TION)?\.? ?(\d+(?:\s*(?:{seps})\s*\d+)+)\b", t) for n in re.findall(r"\d+", lst)]
    return list(dict.fromkeys(first + listed))


# The hand-written index books describe land in the ledger's shorthand: "Sec 26-35-3-N" or "33-36-1N"
# (section, block, township), "B-35" for the block, "Tsp 1-N", "Labor 22, League 260, Borden Co. Sch.
# Land", several sections at once ("Sec 40-42-44 Blk 35", "SE/4 Sec 62 & SW/4 Sec 63"). ledger_legal
# rewrites it into the vendor index's terms for parse_legal. A description that names no land ("See
# Rec", "120 acres", a ditto mark, "See Vol. 54, Page 12") is read as "SEE RECORD", so the row can
# still reach a tract by a party in its chain.
_NO_LAND = re.compile(r"\bSEE\b|\bRECORDS?\b|\bREC\b|\bDESCRIPTION( OF LAND)?\b|\bASSIGN\w*|\bDEED\b|\bVOL\b|\bPAGE\b|\bPG\b|\bBK\b|\bBOOK\b|"
                      r"\bSEVERAL\b|\bTRACTS?\b|\bSECTIONS?\b|\bSEED\b|\bLEASE\b|\bSAME\b|\bABOVE\b|\bINST\w*|\bFILED\b|\bPARTIAL\b|\bEXEC\w*|\bIND\b|\bACRES?\b|\bAC\b|\bRE\b|\bOF\b|\bIN\b|\bAND\b|[^A-Z]")


def ledger_legal(text: str) -> tuple[dict, str]:
    """A ledger row's description as (parsed legal, the text kept as legal_raw)."""
    raw = re.sub(r"\s+", " ", (text or "").replace("½", "/2").replace("¼", "/4")).strip()
    t = " " + raw.upper() + " "
    t = re.sub(r'"([A-Z0-9]{1,3})"', r" \1 ", t)
    t = re.sub(r"\bSECTIONS?\b\.?|\bSECTS?\b\.?|\bSECS?\b\.?", " SEC ", t)
    t = re.sub(r"\b(SEC|BLK|BLOCK)\s*(?:NO\b\.?|#)\s*", r" \1 ", t)                                # "Sec No. 9", "Blk No 35", "Sec #10"
    if re.search(r"\bT ?& ?P\b", t) and not re.search(r"\bSEC \d", t):
        t = re.sub(r"\bSUR(?:VEY)?\b\.?\s*(?:NO\b\.?\s*)?(\d+)\b", r" SEC \1 ", t)                 # a T&P section written "Sur 25"
    t = re.sub(r"\bT ?& ?P(?: RY\.?(?: CO\.?)?)?\s*[,-]?\s*([1-5])\s*-?\s*([NS])(?:ORTH|OUTH)?\b", r" T&P T\1\2 ", t)  # "Blk 35 T&P 1 N"
    t = re.sub(r"\bT(?:SP|WP|AP|OWNSHIP)?\.?\s*-?\s*([1-5])\s*-?\s*([NS])(?:ORTH|OUTH)?\b", r" T\1\2 ", t)
    # section-block-township in one: "SEC 26-35-3-N", "33-36-1N", "SEC 30-34-3", "SEC 10-B-34-3N" (T&P blocks 33 to 40 about Martin)
    t = re.sub(r"(\bSEC\s*)?\b(\d{1,3})\s*-\s*(?:B\s*-?\s*)?(3[3-9]|40)\s*-\s*T?([1-5])\s*-?\s*(?:([NS])(?:ORTH|OUTH)?)?\b",
               lambda m: f" SEC {m.group(2)} BLK {m.group(3)} T{m.group(4)}{m.group(5) or ''} " if (m.group(1) or m.group(5)) else m.group(0), t)
    t = re.sub(r"\bB(?:LOCK|LK)?\s*[-.]\s*([0-9]+|[A-Z])\b|\bBLOCK\s+([0-9]+|[A-Z])\b|\bBLK\.?\s*([0-9]+|[A-Z])\b|\bB\s*(\d+)\b",
               lambda m: f" BLK {m.group(1) or m.group(2) or m.group(3) or m.group(4)} ", t)
    t = re.sub(r"(\bBLK [0-9A-Z]+)\s*[,;-]?\s*([1-5])\s*-?\s*([NS])\b", r"\1 T\2\3 ", t)          # "Blk 35, 1N", "B 35-2-N"
    t = re.sub(r"\bB ?[&+] ?C\b\.?(?: ?SUR(?:VEY)?\b\.?)?", " BAUER & COCKRELL ", t)          # the ledgers' "B&C Sur."
    t = re.sub(r"\bLABOR\b", " LBR ", t); t = re.sub(r"\bLEAGUE\b", " LGE ", t)
    t = re.sub(r"\b([A-Z]+)\s+(?:CO(?:UNTY)?\.?\s*SCH(?:OOL)?\.?\s*LANDS?|C\.\s*S\.\s*L\.?)", r" \1 CSL ", t)
    t = re.sub(r"\s+", " ", t).strip()
    out = parse_legal(t)
    secs = _sections(t, r"-|,|&|AND")         # the ledgers also list sections with dashes: "Sec 40-42-44 Blk 35"
    if len(secs) > 1:
        out["Secs"] = " ".join(secs)
    if out.get("League") and "Survey" not in out:
        out["Survey"] = "CSL"             # a league with no county named: any county school land survey laid out in that league
        out.setdefault("Sec", out["League"])
    if not any(k in out for k in ("Sec", "Block", "Survey", "Abst", "Lot", "Labor", "League")):
        return ({}, "SEE RECORD") if len(_NO_LAND.sub("", raw.upper())) < 3 else ({}, raw)
    return out, raw


def parse_lines(lines: list[str], source: str) -> tuple[list[dict], dict]:
    """Instrument records from the log's lines, with a tally of what was skipped."""
    out, cur, tally = [], None, collections.Counter()
    cols, grantor_c, grantee_c, return_c = layout_from(lines)
    for raw in lines:
        line = raw.rstrip("\n")
        if not line.strip():
            continue                                   # a blank line ends a page, not an instrument: its parties can continue past the page header
        if HEAD.search(line):
            tally["header lines"] += 1
            continue
        m = INST_LINE.match(line) if INST.match(line) else None
        if m:
            if cur: out.append(cur)
            no, typ, vol, pg, fdate, ftime, idate, legal = m.groups()
            cur = {"file_no": no, "type_code": typ.strip(), "volume": vol.lstrip("0") or vol, "page": pg.lstrip("0") or pg,
                   "file_date_raw": fdate, "file_time": ftime or "", "inst_date_raw": idate or "", "legal_raw": (legal or "").strip(),
                   "_grantors": [], "_grantees": [], "source": source}
            continue
        if INST.match(line) and len(line) >= cols["inst_date"][0]:
            tally["instrument lines not understood"] += 1
            continue
        if cur is None:
            tally["lines outside an instrument"] += 1
            continue
        g1 = line[grantor_c[0]:grantor_c[1]].strip(); g2 = line[grantee_c[0]:grantee_c[1]].strip()
        if not g1 and not g2 and line[return_c:].strip() == "" and line[cols["legal"][0]:].strip():
            cur["legal_raw"] = (cur["legal_raw"] + " " + line[cols["legal"][0]:].strip()).strip()   # a wrapped legal description
            continue
        if g1: cur["_grantors"].append(g1)
        if g2: cur["_grantees"].append(g2)
        if not g1 and not g2:
            tally["return-address lines"] += 1
    if cur: out.append(cur)
    _finish(out)
    return out, dict(tally)


def _finish(out: list[dict]) -> None:
    for r in out:
        r["_legal"] = parse_legal(r["legal_raw"])
        r["found"] = True
        r["book"] = "OPR"                                  # the return log indexes the Official Public Records volumes
    # the page span of each instrument: to the next instrument's first page in the same volume (the log carries no page count)
    by_vol: dict = {}
    for r in out:
        try: by_vol.setdefault(r["volume"], []).append((int(r["page"]), r))
        except ValueError: pass
    for vol, items in by_vol.items():
        items.sort(key=lambda x: x[0])
        for i, (pg, r) in enumerate(items):
            nxt = items[i + 1][0] if i + 1 < len(items) else None
            r["pages"] = (nxt - pg) if nxt and 0 < nxt - pg <= 60 else None


def is_vol_page_index(path: str) -> bool:
    """The vendor's VOL/PAGE INDEX report, which stands in for the numeric return log in two months of
    2017 (filed under the same 'NUMERIC' name)."""
    try:
        import docx
        head = " ".join(p.text for p in docx.Document(path).paragraphs[:4]).upper()
    except Exception:
        return False
    return "VOL/PAGE INDEX" in head


def vol_page_index(path: str, source: str) -> list[dict]:
    """Instruments from a VOL/PAGE INDEX report: one line a party, the instrument number repeated on each,
    the columns where its header puts them (number, grantor, grantee, volume, page, type, recorded date,
    instrument date, description)."""
    import docx
    out: dict = {}; hdr = None
    for p in docx.Document(path).paragraphs:
        t = p.text.replace("\xa0", " ")
        if t.startswith("NUMBR"):
            hdr = {k: t.index(k) for k in ("GRANTOR", "GRANTEE", "VOL/", "PAGE", "TYPE")}
            hdr["DATE"] = t.index("DATE"); hdr["DATE2"] = t.index("DATE", hdr["DATE"] + 4); hdr["DESC"] = t.index("SUBDIVISION")
            continue
        m = re.match(r"(\d{6})\s", t)
        if not m or not hdr:
            continue
        h: dict = hdr
        f = lambda a, b=None: (t[h[a]:h[b]] if b else t[h[a]:]).strip()
        r = out.setdefault(m.group(1), {"file_no": m.group(1), "type_code": f("TYPE", "DATE"), "volume": f("VOL/", "PAGE").lstrip("0"),
                                        "page": f("PAGE", "TYPE").lstrip("0"), "file_date_raw": f("DATE", "DATE2"), "file_time": "",
                                        "inst_date_raw": f("DATE2", "DESC"), "legal_raw": f("DESC"), "_grantors": [], "_grantees": [], "source": source})
        g1, g2 = f("GRANTOR", "GRANTEE"), f("GRANTEE", "VOL/")
        if g1: r["_grantors"].append(g1)
        if g2: r["_grantees"].append(g2)
    rows = list(out.values()); _finish(rows)
    return rows


def is_numeric_log(path: str) -> bool:
    """A document whose first lines name the numeric return log (the grantor and grantee
    documents beside it name their own index): a Word document, or a text PDF."""
    try:
        if path.lower().endswith(".pdf"):
            import subprocess
            head = subprocess.run(["pdftotext", "-l", "1", path, "-"], capture_output=True, text=True, check=True).stdout[:600].upper()
        else:
            import docx
            head = " ".join(p.text for p in docx.Document(path).paragraphs[:6]).upper()
    except Exception:
        return False
    return "RETURN LOG" in head and "NUMERIC" in head


def numeric_logs(src: str) -> list[tuple[str, str]]:
    """(year, path) for every numeric log under src, at any depth: <year>/<year>N.docx for the
    early years, <year>/NUMERIC/<month>.docx or <year>/<month>/… for the later ones."""
    out = []
    for y in sorted(os.listdir(src)):
        d = os.path.join(src, y)
        if not os.path.isdir(d) or not re.match(r"\d{4}", y): continue
        for root, _, files in os.walk(d):
            for f in sorted(files):
                if f.lower().endswith((".docx", ".pdf")) and (re.fullmatch(r"\d{4}N\.docx", f, re.I) or is_numeric_log(os.path.join(root, f))):
                    out.append((y[:4], os.path.join(root, f)))
    return out


LEDGER_MONTHS = {"JAN": 1, "FEB": 2, "MAR": 3, "MCH": 3, "APR": 4, "APL": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}


def ledger_date(raw, span: tuple | None) -> str:
    """An index book's hand-written date ('9 4 91', 'Mch 11 85', 'Apl 15 1887', 'Re- 8 7 92') as the
    vendor's M/D/YYYY, the century of a two-digit year taken from the book's own period; anything
    else (a blank, a '?') is kept as written."""
    t = str(raw or "").strip()
    m = re.match(r"(?:RE-?\s*)?(\d{1,2}|[A-Za-z]{3,5})\.?\s+(\d{1,2})\s+(\d{2}|\d{4})\s*$", t, re.I)
    if not m:
        return t
    mo = int(m.group(1)) if m.group(1).isdigit() else LEDGER_MONTHS.get(m.group(1)[:3].upper(), 0)
    d, y = int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return t
    if y < 100:
        c = (span[0] // 100) * 100 if span else 1900
        y = c + y if (not span or c + y <= span[1] + 1) else c - 100 + y        # '07' in the 1883-1907 book is 1907, '85' is 1885; '91' in 1991-1992 is 1991
        if span and y < span[0] - 15 and c + 100 + y - c <= span[1] + 1: y += 100
    return f"{mo:02d}/{d:02d}/{y:04d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--src", required=True)
    ap.add_argument("--write", action="store_true"); ap.add_argument("--cad-dir", default=CAD)
    ap.add_argument("--grantor-index", help="folder of the yearly GRANTOR INDEX PDFs: fills the years and numbers the return logs lack")
    ap.add_argument("--index-books", help="folder of index-book page readings (lgs_htr.py output, data/records/<county>/index_books): the years before the return logs")
    a = ap.parse_args()
    logs = numeric_logs(a.src)
    if not logs:
        sys.exit(f"no numeric return log under {a.src}")
    records, by_year, tallies, dup = {}, collections.Counter(), collections.Counter(), 0
    vp_rows: dict = {}
    today = datetime.date.today().isoformat()
    for year, path in logs:
        rows, tally = parse_lines(lines_of(path), f"LGS return log {os.path.basename(path)}")
        for k, v in tally.items(): tallies[k] += v
        for r in rows:
            r["retrieved"] = today; r["index_year"] = year
            if r["file_no"] in records: dup += 1
            records[r["file_no"]] = r
        by_year[year] += len(rows)
        print(f"{year}: {len(rows):6,d} instruments from {os.path.relpath(path, a.src)}" + (f"  skipped {tally}" if tally.get("lines outside an instrument") else ""), flush=True)
    # two months of 2017 came as the VOL/PAGE INDEX report under the numeric log's name: the same instruments, full party names
    for y in sorted(os.listdir(a.src)):
        d = os.path.join(a.src, y)
        if not os.path.isdir(d) or not re.match(r"\d{4}", y): continue
        for root, _, files in os.walk(d):
            for f in sorted(files):
                path = os.path.join(root, f)
                if f.lower().endswith(".docx") and "numeric" in f.lower() and is_vol_page_index(path):
                    rows = vol_page_index(path, f"LGS vol/page index {f}")
                    for r in rows:
                        r["retrieved"] = today; r["index_year"] = y[:4]; vp_rows[r["file_no"]] = r
                    print(f"{y[:4]}: {len(rows):6,d} instruments in {os.path.relpath(path, a.src)} (vol/page index, merged after the grantor index)", flush=True)
    # the monthly numeric index PDFs the vendor's web system prints from 2020 on (a different report from the return log)
    from lgs_grantorindex import is_instrument_index, parse_pdf
    for y in sorted(os.listdir(a.src)):
        d = os.path.join(a.src, y)
        if not os.path.isdir(d) or not re.match(r"\d{4}", y): continue
        for root, _, files in os.walk(d):
            for f in sorted(files):
                path = os.path.join(root, f)
                if f.lower().endswith(".pdf") and "numeric" in f.lower() and is_instrument_index(path):
                    recs, tally = parse_pdf(path); added = 0
                    for no, r in recs.items():
                        r["retrieved"] = today; r["index_year"] = y[:4]
                        if no in records: dup += 1
                        else: added += 1
                        records[no] = r
                    by_year[y[:4]] += added
                    print(f"{y[:4]}: {len(recs):6,d} instruments from {os.path.relpath(path, a.src)} (numeric index)" + (f"  {tally}" if tally else ""), flush=True)
    if a.grantor_index:
        from lgs_grantorindex import yearly
        for year, pdf in yearly(a.grantor_index):
            recs, _ = parse_pdf(pdf)
            added = 0
            for no, r in recs.items():
                if no not in records:
                    r["retrieved"] = today; r["index_year"] = year; records[no] = r; added += 1
            by_year[year] += added
            print(f"{year}: {len(recs):6,d} in the grantor index, {added:,d} added (not in a return log)", flush=True)
    # the VOL/PAGE INDEX months: the grantor index's values are kept; the report adds the parties' full names where the grantor
    # index cut them short, the page span, and, where its description, type or date differ, keeps its own beside them for review
    vp_added = vp_merged = 0
    _k = lambda x: re.sub(r"[^A-Z0-9]", "", x.upper())
    for no, v in vp_rows.items():
        r = records.get(no)
        if r is None:
            records[no] = v; vp_added += 1; by_year[v["index_year"]] += 1; continue
        for side in ("_grantors", "_grantees"):
            names = list(r.get(side) or [])
            for full in v.get(side) or []:
                hit = next((i for i, n in enumerate(names) if _k(full).startswith(_k(n)) and len(_k(full)) > len(_k(n))), None)
                if hit is not None: names[hit] = full
                elif _k(full) not in {_k(n) for n in names}: names.append(full)
            r[side] = names
        if not r.get("pages") and v.get("pages"): r["pages"] = v["pages"]
        alt = {f: v[f] for f in ("legal_raw", "type_code", "inst_date_raw") if v.get(f) and re.sub(r"\s+", " ", str(v[f])) != re.sub(r"\s+", " ", str(r.get(f) or ""))}
        if alt: r["vol_page_index_differs"] = alt
        r["source"] = f"{r.get('source')} + {v['source']}"; vp_merged += 1
    if vp_rows:
        print(f"vol/page index: {vp_merged:,d} merged into the grantor index's instruments, {vp_added:,d} added", flush=True)
    if a.index_books:
        n_ib = merged = only_rev = 0
        # Direct pages first (by grantor), then the reverse pages (by grantee): a reverse row is the same
        # instrument a direct row already holds, so it adds its names to that row (matched on record book,
        # volume and page) and only a row no direct page carries becomes an instrument of its own.
        pages = []
        for book in sorted(os.listdir(a.index_books)):
            bd = os.path.join(a.index_books, book)
            if not os.path.isdir(bd) or book == "gold": continue
            m_span = re.search(r"\((\d{4})-(\d{4})\)", book)
            span = (int(m_span.group(1)), int(m_span.group(2))) if m_span else None
            for f in sorted(os.listdir(bd)):
                if f.endswith(".json"):
                    pg = json.load(open(os.path.join(bd, f)))
                    pages.append((pg.get("side") == "reverse", book, span, pg))
        pages.sort(key=lambda t: t[0])
        by_ref: dict = {}
        _nm = lambda x: re.sub(r"[^A-Z0-9]", "", x.upper())
        for is_rev, book, span, pg in pages:
            for i, row in enumerate(pg.get("rows") or [], 1):
                bk = str(row.get("book") or "").strip(); pgno = str(row.get("page") or "").strip()
                m_bk = re.match(r"^([A-Za-z]+)\s*(\d.*)$", bk)      # "MML 10": the mechanics-lien book, volume 10
                rb = m_bk.group(1).upper() if m_bk else (pg.get("record_book") or "DR")
                if m_bk: bk = m_bk.group(2)
                vol, pno = bk.lstrip("0") or bk, pgno.split("-")[0].lstrip("0") or pgno
                key = f"IB-{book}-{pg['page']:04d}-{i:02d}"
                if key in records: continue
                g1 = [x for x in [row.get("grantor", "")] if x]; g2 = [x for x in [row.get("grantee", "")] if x]
                fdate = ledger_date(row.get("file_date"), span)
                ref = (rb, vol, pno)
                lg, lraw = ledger_legal("; ".join(dict.fromkeys(x for x in (row.get("legal"), row.get("remarks")) if x)))
                if is_rev and vol and pno and by_ref.get(ref):
                    cands = [records[k] for k in by_ref[ref]]
                    hit = next((r for r in cands if r.get("file_date_raw") == fdate), cands[0])
                    for side, names in (("_grantors", g1), ("_grantees", g2)):
                        have = {_nm(x) for x in hit[side]}
                        hit[side] += [x for x in names if _nm(x) not in have]
                    hit.setdefault("reverse_lines", []).append(f"{book} page {pg['page']} line {i}")
                    if lg and not hit["_legal"]:
                        hit["_legal"], hit["legal_raw"] = lg, lraw      # the grantee index described the land where the grantor index wrote "See Record"
                    merged += 1
                    continue
                records[key] = {"file_no": key, "type_code": row.get("kind") or "", "volume": vol, "page": pno,
                                "page_span_text": pgno, "file_date_raw": fdate, "inst_date_raw": ledger_date(row.get("inst_date"), span), "acres": row.get("acres") or "",
                                "_grantors": g1, "_grantees": g2, "_legal": lg, "legal_raw": lraw,
                                "book": rb, "found": True, "index_year": book, "retrieved": today,
                                "source": f"index book {book} page {pg['page']} line {i} ({pg.get('read_by') or pg.get('model') or 'reading'})"
                                          + (" — found only in the reverse index" if is_rev else ""),
                                "index_side": pg.get("side"), "read_confidence": "the page's reading; '?' marks words not read"}
                if vol and pno: by_ref.setdefault(ref, []).append(key)
                n_ib += 1; only_rev += is_rev
        by_year["index books"] = n_ib
        print(f"index books: {n_ib:,d} instruments from {a.index_books} ({only_rev:,d} found only in a reverse index); "
              f"{merged:,d} reverse lines added their names to an instrument a direct page holds", flush=True)
    types = collections.Counter(r["type_code"] for r in records.values())
    with_legal = sum(1 for r in records.values() if r["_legal"])
    see_record = sum(1 for r in records.values() if r["legal_raw"].upper() == "SEE RECORD")
    no_party = sum(1 for r in records.values() if not r["_grantors"] and not r["_grantees"])
    print(f"\n{len(records):,d} instruments, {len(by_year)} years ({min(by_year)}–{max(by_year)}), {dup} duplicate file numbers overwritten, {no_party} with no party")
    print(f"legal description parsed on {with_legal:,d} ({with_legal / max(1, len(records)):.0%}); 'SEE RECORD' on {see_record:,d} ({see_record / max(1, len(records)):.0%})")
    print("types:", ", ".join(f"{t} {n:,d}" for t, n in types.most_common(12)))
    print("tallies:", dict(tallies))
    if a.write:
        path = os.path.join(a.cad_dir, f"{a.county}.instruments.json")
        meta = {"_meta": {"county": a.county, "source": "LGS instrument return log (numeric), one document a year", "years": dict(sorted(by_year.items())),
                          "instruments": len(records), "built": today, "builder": "platform/etl/lgs_returnlog.py"}}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({**meta, **records}, fh)
        print("wrote", path, f"{os.path.getsize(path) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
