#!/usr/bin/env python3
"""
lgs_grantorindex — a county clerk's yearly GRANTOR INDEX as the vendor prints it to PDF
(Courier, one file a year), read into instrument records: the years the numeric return
log does not cover, and a cross-check of the years it does.
    python3 platform/etl/lgs_grantorindex.py --src "cad_local/raw/martin/Updated OPR Indexes" [--years 1993,1994,1995]
The layout, per page:
    REFER    INDEXED                         RECORDED   INST   RECORDED   INSTRUMENT   DESCRIPTION
    NUMBR    PARTY        GRANTEE            VOL/ PAGE  TYPE   DATE       DATE         SUBDIVISION  ACREAGE LOT BLOCK
A grantor's name stands alone on a line (no number); the instruments it granted follow,
one line per grantee, each carrying the file number, volume and page, the type (cut to
ten letters), the recorded and instrument dates and, on the first line of a number, the
legal description as the clerk entered it. The column edges are read from each page's
own header line, so a wider or narrower print still parses.
Used by lgs_returnlog.py to fill the years before the return logs begin; also usable
alone. Rows carry the same fields as the return-log parser's.
"""
from __future__ import annotations
import argparse, collections, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from lgs_returnlog import parse_legal   # noqa: E402

NUM = re.compile(r"^\s*(\d{5,10})\s")


def pages_text(pdf: str) -> list[str]:
    out = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout
    return out.split("\f")


def columns(line1: str, line2: str) -> dict | None:
    """Column starts from the two header lines: the first names RECORDED, INST and DESCRIPTION,
    the second NUMBR, PARTY, GRANTEE, VOL/ PAGE, TYPE and the two DATEs."""
    pos = {k: line2.find(k) for k in ("NUMBR", "PARTY", "GRANTEE", "VOL/", "TYPE", "DATE")}
    desc = line1.find("DESCRIPTION")
    if min(pos.values()) < 0 or desc < 0:
        return None
    d2 = line2.find("DATE", pos["DATE"] + 4)
    return {"party": pos["PARTY"], "grantee": pos["GRANTEE"], "vol": pos["VOL/"], "type": pos["TYPE"], "rec": pos["DATE"], "inst": d2 if d2 > 0 else pos["DATE"] + 13, "desc": desc}


def parse_pdf(pdf: str) -> tuple[dict, dict]:
    """{file_no: record} from one yearly grantor index, and a tally."""
    recs: dict = {}; tally = collections.Counter(); cols = None; grantor = None
    for page in pages_text(pdf):
        lines = page.splitlines()
        for i, l in enumerate(lines):
            if "NUMBR" in l and "GRANTEE" in l and i > 0:
                c = columns(lines[i - 1], l)
                if c: cols = c
                break
        if not cols:
            tally["pages without a header"] += 1; continue
        for l in lines:
            if not l.strip() or "GRANTOR INDEX" in l or "NUMBR" in l or l.strip().startswith(("REFER", "RECORDED", "INDEXED", "DATE")):
                continue
            m = NUM.match(l)
            if not m:
                name = l[: cols["grantee"]].strip()
                if name and not l[cols["grantee"]:].strip():
                    grantor = name                       # a grantor's own line: the party the following numbers were granted by
                else:
                    tally["lines not understood"] += 1
                continue
            no = m.group(1)
            grantee = l[cols["grantee"]: cols["vol"]].strip()
            volpage = l[cols["vol"]: cols["type"]].split()
            r = recs.get(no)
            if r is None:
                r = recs[no] = {"file_no": no, "type_code": l[cols["type"]: cols["rec"]].strip(), "volume": (volpage[0].lstrip("0") or volpage[0]) if volpage else "",
                                "page": (volpage[1].lstrip("0") or volpage[1]) if len(volpage) > 1 else "", "file_date_raw": l[cols["rec"]: cols["inst"]].strip(),
                                "inst_date_raw": l[cols["inst"]: cols["desc"]].strip(), "legal_raw": l[cols["desc"]:].strip(), "_grantors": [], "_grantees": [],
                                "book": "OPR", "found": True, "source": f"LGS grantor index {os.path.basename(pdf)}"}
            if grantor and grantor not in r["_grantors"]: r["_grantors"].append(grantor)
            if grantee and grantee not in r["_grantees"]: r["_grantees"].append(grantee)
            if not r["legal_raw"] and l[cols["desc"]:].strip(): r["legal_raw"] = l[cols["desc"]:].strip()
    for r in recs.values():
        r["_legal"] = parse_legal(r["legal_raw"])
    return recs, dict(tally)


def yearly(src: str) -> list[tuple[str, str]]:
    """(year, grantor index pdf) under src, any depth."""
    out = []
    for d, _, files in os.walk(src):
        for f in files:
            m = re.match(r"(\d{4}) Grantor In?dex\.pdf$", f, re.I)
            if m: out.append((m.group(1), os.path.join(d, f)))
    return sorted(out)


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--src", required=True); ap.add_argument("--years")
    a = ap.parse_args()
    want = set(a.years.split(",")) if a.years else None
    for year, pdf in yearly(a.src):
        if want and year not in want: continue
        recs, tally = parse_pdf(pdf)
        with_legal = sum(1 for r in recs.values() if r["_legal"]); nop = sum(1 for r in recs.values() if not r["_grantors"])
        print(f"{year}: {len(recs):6,d} instruments, legal parsed on {with_legal:,d}, {nop} without a grantor, tally {tally}")


if __name__ == "__main__":
    main()
