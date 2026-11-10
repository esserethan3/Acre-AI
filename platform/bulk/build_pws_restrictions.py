#!/usr/bin/env python3
"""TCEQ's list of public water systems limiting water use to avoid
shortages → data/water/pws_restrictions.json.

What. TCEQ's drinking-water program keeps a page of the public water
systems that have reported water-use restrictions in place ("List of Texas
PWSs Limiting Water Use to Avoid Shortages"; self-reported since
2025-01-01): the PWS id, name and county, the date the system notified
TCEQ, TCEQ's stage code (M1…, its own dictionary page explains the codes)
and the supply outlook it assigns as priority ("Greater than 180-day
supply", "Outage", …), and the population served. This builder reads the
page's table as printed and keeps every row with the retrieval date.

What it is not. A self-reported restriction on a system's customers: not a
finding about the system's capacity, not a statement about any parcel's
supply, and a list a system leaves when it stops reporting. Absence from
the list is not a finding that a system has no restriction. The
water-system line says so.

Source (read 2026-09-16):
  https://www.tceq.texas.gov/drinkingwater/trot/droughtw.html  (stage codes: /drinkingwater/trot/droughtdic.html)

Usage:
  python3 platform/bulk/build_pws_restrictions.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio

VERSION = "pws-restrictions-1"
UA = "Mozilla/5.0 (ACRE AI; water-use restrictions)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "pws_restrictions.json")
RAW_PATH = os.path.join(ROOT, "data", "water", "raw", "tceq_droughtw.html")
URL = "https://www.tceq.texas.gov/drinkingwater/trot/droughtw.html"
DICT_URL = "https://www.tceq.texas.gov/drinkingwater/trot/droughtdic.html"


def fetch(do_download: bool) -> str:
    if do_download:
        req = urllib.request.Request(URL, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as resp:
            text = resp.read().decode("utf-8", "replace")
        os.makedirs(os.path.dirname(RAW_PATH), exist_ok=True)
        storeio.write_text(RAW_PATH, text)
        return text
    with open(RAW_PATH, encoding="utf-8") as fh:
        return fh.read()


def _cell(c: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()


def _date(s: str) -> str | None:
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", s.strip())
    if not m:
        return None
    try:
        return _dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
    except ValueError:
        return None


def parse(page: str) -> tuple[list[str], list[dict]]:
    """(column names as the page prints them, rows) from the page's table."""
    i = page.find('id="tblDocuments"')
    if i < 0:
        return [], []
    t = page[i:]
    end = t.find("</table>")
    t = t[:end if end > 0 else None]
    cols = [_cell(c) for c in re.findall(r"<th.*?</th>", t, re.S)]
    rows = []
    for r in re.findall(r"<tr.*?</tr>", t, re.S):
        cells = [_cell(c) for c in re.findall(r"<td.*?</td>", r, re.S)]
        if len(cells) < 6 or not re.match(r"^TX\d{7}$", cells[0]):
            continue
        pop = re.sub(r"[^\d]", "", cells[6]) if len(cells) > 6 else ""
        rows.append({"sdwis_id": cells[0], "name": cells[1], "county": cells[2], "notified": _date(cells[3]), "notified_as_printed": cells[3],
                     "stage": cells[4], "priority": cells[5], "population": int(pop) if pop else None})
    rows.sort(key=lambda e: (e["notified"] or "", e["sdwis_id"]))
    return cols, rows


def build(out_path: str = OUT_PATH, do_download: bool = True) -> dict:
    cols, rows = parse(fetch(do_download))
    today = _dt.date.today().isoformat()
    meta = {"version": VERSION, "retrieved": today, "source_url": URL, "stage_dictionary_url": DICT_URL, "columns_as_printed": cols, "systems": len(rows),
            "since": "self-reported since 2025-01-01 (the page's own statement)", "stages": sorted({r["stage"] for r in rows}), "priorities": sorted({r["priority"] for r in rows}),
            "note": "a system's own report that it is limiting water use, with TCEQ's stage code and supply outlook as printed; not a capacity finding and not a statement about any parcel; absence from the list is not a finding of no restriction"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "systems": rows}, fh, indent=0, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['systems']} systems limiting water use (stages {m['stages']}) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
