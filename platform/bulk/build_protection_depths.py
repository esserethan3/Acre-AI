#!/usr/bin/env python3
"""The Railroad Commission's usable-quality water protection depths, well by well, from the Full Wellbore file
→ data/water/protection_depths.json.gz.

    python3 platform/bulk/build_protection_depths.py [--file PATH] [--downloaded YYYY-MM-DD]

SOURCE. RRC's "Full Wellbore" data set (Data Sets Available for Download, ASCII or EBCDIC, weekly), laid out in the Oil and
Gas Well Bore System Magnetic Tape User's Guide (wba091, "Last updated May 20, 2019", sha256 71891d48dede8a82…). The file
is a hierarchy of 247-byte records keyed by their first two bytes. A root record (01) carries a well's API number — the
county code at positions 3-5 and the unique number at 6-10 — and the records after it, up to the next root, are that
well's segments. Segment 11, WBFRESH, "Well Bore Usable Quality Water Protection" (recurring, 30 bytes), gives one
interval a record:

    3-5    WB-FRESH-WATER-CNTR             the interval's counter
    6-13   WB-TWDB-DATE                    CCYYMMDD: "date of letter from Texas Department of Water Resources which
                                           indicates depths at which water needs to be protected"
    14     WB-SURFACE-CASING-DETER-CODE    'Y': "field rules are in effect"
    15-18  WB-UQWP-FROM                    "depth at top of interval where usable quality water is found"
    19-22  WB-UQWP-TO                      "depth of bottom of interval in same zone where usable quality water is found"

WRITTEN BEFORE THE FILE COULD BE READ HERE. RRC's download server (mft.rrc.texas.gov) refuses the cloud session, so this
builder was written from the manual on 2026-10-30 and is held to records built to the manual's layout in the ETL suite.
It runs where the file can be downloaded — Claude Code on Ethan's computer (oilfield round 3, step 27). A file that does
not read as the manual says — no root record first, or interval fields that are not digits — is refused with its counts,
never misread. The download is placed under data/water/raw/rrc_wellbore/ (git-ignored); a .zip or .gz is read as is.

WHAT IS KEPT, per well with a WBFRESH interval: the 8-digit API number (county code and unique number); each interval's
top, bottom, letter date and field-rule flag; and a position — the surface hole data/water/surface_casing.json.gz gives
the well (RRC's layer 9 for a horizontal or directional well), else the bottom spot in data/water/rrc_wellbores.json.gz.
Only the root and WBFRESH records are read: no operator, lease or well name is.

WHAT IT IS NOT. An interval is where usable-quality water must be protected at that well, as the letter of that date
found it: not today's determination (RRC's Permian Basin Disposal Well Review says a determination can deepen after a
well is drilled), not the base of fresh water, and not a measurement of the aquifer.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import gzip
import hashlib
import json
import os
import sys
import zipfile
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "protection_depths.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_wellbore")
CASING = os.path.join(ROOT, "data", "water", "surface_casing.json.gz")
WELLBORES = os.path.join(ROOT, "data", "water", "rrc_wellbores.json.gz")
VERSION = "protection-depths-1"
REC = 247
ROOT_ID, FRESH_ID = "01", "11"
MANUAL = {"name": "Oil and Gas Well Bore System Magnetic Tape User's Guide (wba091)", "updated": "2019-05-20",
          "url": "https://www.rrc.texas.gov/media/cx2i4xrm/wba091_well-bore-database.pdf",
          "sha256": "71891d48dede8a82c9ac73d2c35710de28ec18737598bd7e0cce9fd4fa027e24"}
SOURCE_PAGE = "https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/"
# A share of the interval records this large that will not read as digits means the layout is not the manual's.
UNREADABLE_LIMIT = 0.2


def _open(path: str):
    """The file's bytes as a stream: a .gz unpacked, a .zip's largest member, else the file."""
    if path.endswith(".gz"):
        return gzip.open(path, "rb")
    if path.endswith(".zip"):
        z = zipfile.ZipFile(path)
        member = max(z.infolist(), key=lambda i: i.file_size)
        return z.open(member)
    return open(path, "rb")


def records(path: str, counts: Counter):
    """Each record as text, 247 characters: ASCII or EBCDIC (cp037), one record a line or fixed-length with no separator,
    told apart from the first record, which must be a root (01)."""
    with _open(path) as fh:
        head = fh.read(REC + 2)
    if head[:2] == b"01":
        enc = "latin-1"
    elif head[:2] == "01".encode("cp037"):
        enc = "cp037"
    else:
        raise SystemExit(f"{path}: the first record is not a well-bore root (id 01) in ASCII or EBCDIC, as wba091 lays the "
                         "file out; nothing is written")
    lined = b"\n" in head if enc == "latin-1" else "\n".encode("cp037") in head
    counts["encoding_" + ("ascii" if enc == "latin-1" else "ebcdic")] = 1
    counts["framing_" + ("lines" if lined else "fixed")] = 1
    sep = b"\n" if enc == "latin-1" else "\n".encode("cp037")
    with _open(path) as fh:
        if lined:
            buf = b""
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                buf += chunk
                *lines, buf = buf.split(sep)
                for raw in lines:
                    raw = raw.rstrip(b"\r" if enc == "latin-1" else "\r".encode("cp037"))
                    if raw:
                        yield raw.decode(enc).ljust(REC)
            if buf.strip():
                yield buf.decode(enc).ljust(REC)
        else:
            while True:
                raw = fh.read(REC)
                if not raw:
                    break
                if len(raw) < REC:
                    counts["short_trailing_record"] += 1
                    break
                yield raw.decode(enc)


def _date(s: str) -> str | None:
    try:
        return _dt.date(int(s[0:4]), int(s[4:6]), int(s[6:8])).isoformat() if s.isdigit() and int(s) else None
    except ValueError:
        return None


def read(path: str) -> tuple[dict, Counter]:
    """({api8: [[top, bottom, letter date or None, field rule 0/1], ...]}, counts) from the Full Wellbore file."""
    counts: Counter = Counter()
    wells: dict = {}
    cur = None
    for rec in records(path, counts):
        counts["records"] += 1
        rid = rec[:2]
        if rid == ROOT_ID:
            api = rec[2:10]
            cur = api if api.isdigit() else None
            counts["roots" if cur else "roots_without_an_api_number"] += 1
        elif rid == FRESH_ID:
            counts["wbfresh_records"] += 1
            if cur is None:
                counts["wbfresh_before_any_root"] += 1
                continue
            frm, to = rec[14:18], rec[18:22]
            if not (frm.strip().isdigit() and to.strip().isdigit()):
                counts["wbfresh_unreadable"] += 1
                continue
            top, bottom = int(frm), int(to)
            if top > bottom:
                counts["wbfresh_top_below_bottom"] += 1
            if not bottom:
                counts["wbfresh_zero_bottom"] += 1
                continue
            wells.setdefault(cur, []).append([top, bottom, _date(rec[5:13]), 1 if rec[13] == "Y" else 0])
    if not counts["roots"]:
        raise SystemExit(f"{path}: no well-bore root record with an API number in {counts['records']:,} records; nothing is written")
    if counts["wbfresh_records"] and counts["wbfresh_unreadable"] > UNREADABLE_LIMIT * counts["wbfresh_records"]:
        raise SystemExit(f"{path}: {counts['wbfresh_unreadable']:,} of {counts['wbfresh_records']:,} WBFRESH records do not read "
                         "as wba091 lays them out (depths at positions 15-22); nothing is written")
    return wells, counts


def positions() -> tuple[dict, dict]:
    """({api8: (lat, lon)} surface holes from the casing store, {api8: (lat, lon)} bottom spots), degrees."""
    surface, bottom = {}, {}
    if os.path.exists(CASING):
        with gzip.open(CASING, "rt", encoding="utf-8") as fh:
            c = json.load(fh)
        cs = float((c.get("meta") or {}).get("position_scale") or 1e5)   # 10^8 since round 9, step 80; 10^5 before
        for a, la, lo, sp in zip(c["api"], c["lat"], c["lon"], c.get("surface_point") or [0] * len(c["api"])):
            (surface if sp else bottom).setdefault(f"{int(a):08d}", (la / cs, lo / cs))
    if os.path.exists(WELLBORES):
        with gzip.open(WELLBORES, "rt", encoding="utf-8") as fh:
            w = json.load(fh)
        s = float((w.get("meta") or {}).get("position_scale") or 1e5)    # 10^8 since round 8, step 73; 10^5 before
        for a, la, lo in zip(w["api"], w["lat"], w["lon"]):
            if a and a > 0:
                bottom.setdefault(f"{int(a):08d}", (la / s, lo / s))
    return surface, bottom


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def build(path: str, downloaded: str | None = None) -> dict:
    wells, counts = read(path)
    surface, bottom = positions()
    cols = {"api": [], "lat": [], "lon": [], "surface_point": [], "intervals": []}
    unplaced = 0
    for api in sorted(wells):
        if api in surface:
            (la, lo), sp = surface[api], 1
        elif api in bottom:
            (la, lo), sp = bottom[api], 0
        else:
            unplaced += 1
            continue
        cols["api"].append(int(api))
        cols["lat"].append(round(la * 1e5))
        cols["lon"].append(round(lo * 1e5))
        cols["surface_point"].append(sp)
        cols["intervals"].append(sorted(wells[api]))
    dates = sorted(d for iv in cols["intervals"] for _t, _b, d, _f in iv if d)
    got = downloaded or _dt.datetime.fromtimestamp(os.path.getmtime(path), _dt.timezone.utc).date().isoformat()
    meta = {
        "version": VERSION,
        "source": "Railroad Commission of Texas: the Full Wellbore data set, segment 11 (WBFRESH), well by well",
        "source_page": SOURCE_PAGE, "manual": MANUAL,
        "file": {"name": os.path.basename(path), "bytes": os.path.getsize(path), "sha256": _sha(path)},
        "retrieved": got, "built": _dt.date.today().isoformat(),
        "counts": {**dict(counts), "wells_with_an_interval": len(wells), "placed": len(cols["api"]), "unplaced": unplaced,
                   "intervals": sum(len(v) for v in cols["intervals"])},
        "letter_dates": [dates[0], dates[-1]] if dates else None,
        "layout": ("columns, one position per well: api (8-digit), lat and lon (NAD83 degrees × 100,000: the surface hole "
                   "from surface_casing.json.gz, else the bottom spot from rrc_wellbores.json.gz), surface_point (1 or 0), "
                   "intervals ([top ft, bottom ft, letter date, field rule 1/0], as the file gives them)"),
        "not_read": "every segment but the root and WBFRESH: no operator, lease or well name",
        "is_not": ("where usable-quality water must be protected at that well, as the letter of that date found it: not "
                   "today's determination, which can deepen, not the base of fresh water, not a measurement of the aquifer"),
    }
    return {"meta": meta, **cols}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--file", help="the Full Wellbore download (default: the newest file under data/water/raw/rrc_wellbore/)")
    ap.add_argument("--downloaded", help="the date it was downloaded, YYYY-MM-DD (default: the file's modification date)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    path = a.file or max(glob.glob(os.path.join(RAW, "*")), key=os.path.getmtime, default=None)
    if not path or not os.path.exists(path):
        print(f"no Full Wellbore file under {os.path.relpath(RAW, ROOT)}/: download it from {SOURCE_PAGE} (Full Wellbore, ASCII) "
              "and place it there")
        return 1
    doc = build(path, a.downloaded)
    tmp = a.out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, a.out)
    c = doc["meta"]["counts"]
    print(f"{c.get('records', 0):,} records, {c.get('roots', 0):,} well bores; {c['wells_with_an_interval']:,} with a WBFRESH "
          f"interval ({c['intervals']:,} intervals, letters {doc['meta']['letter_dates']}), {c['placed']:,} placed, "
          f"{c['unplaced']:,} not → {os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
