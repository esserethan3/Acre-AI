#!/usr/bin/env python3
"""TCEQ's water-rights database → data/water/water_rights.json: one entry per
water right, aggregated from the authorization lines of the active and
inactive workbooks, without the owner column.

Why. environment_bulk stamps the nearest mapped point of a surface-water
right on every parcel (parcel.water_right_m, parcel.water_right_id — the
Water Rights Viewer's WR_ID, "P4288" or "C3795"). The point says a permitted
diversion exists nearby and nothing else. TCEQ publishes the terms of every
right as a workbook (wractive.xlsx, updated on TCEQ's own schedule; the
inactive rights in wrinactive.xlsx): the instrument type, issue date, each
line of authorization with its diversion, consumptive and storage amounts in
acre-feet a year, its use, its priority date (or, on the Rio Grande below
Amistad, its priority class), the basin and the watermaster area. Joined by
the instrument and the number, the site line can say what the nearby right
authorizes — and what that does not mean for the parcel: the right belongs to
its holder at its own point, it confers nothing on a neighbour, and whether
unappropriated water exists to permit or a right is for sale is a TCEQ and
Water Availability Model question this file cannot answer.

A NUMBER ALONE NAMES NO RIGHT. TCEQ numbers its permits, its certificates of
adjudication and its contracts each in a series of its own: permit 5452 is a
lake in the Colorado basin, certificate 5452 irrigates on the Rio Grande.
Until 2026-12-30 this file was kept by the number alone and told such pairs as
one right, their amounts summed: 1,100 of the active workbook's 6,169 numbers
are carried by rights of two or three instruments, and of the 829 that a
permit shares with a certificate 749 lie in two river basins. key() names a
right as the viewer does, P for a permit and C for a certificate; the other
instruments keep TCEQ's own code (WSC1234, WRTP567).

The data dictionary (ddiction_new_wractive.pdf, read 2026-09-15): "Seq —
numbers the lines of authorization data in each water right"; "Divert Amt —
the amount of water authorized for diversion per year, in acre-feet";
"Prio Dt — the seniority date of the water right; for water rights on the
Rio Grande mainstem below Amistad, priority is indicated by class". A right's
total here is the sum of its lines' diversion amounts, and the line count is
kept beside it. The Owners column is read past and never written.

Sources:
  https://www.tceq.texas.gov/downloads/permitting/water-rights/pending/wractive.xlsx
  https://www.tceq.texas.gov/downloads/permitting/water-rights/pending/wrinactive.xlsx

Usage:
  python3 platform/bulk/build_water_rights.py [--no-download] [--raw DIR]
"""
from __future__ import annotations

import argparse
import collections
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.request
import warnings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio

VERSION = "wr-2"
UA = "Mozilla/5.0 (ACRE AI; surface-water rights)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WATER_DIR = os.path.join(ROOT, "data", "water")
RAW_DIR = os.path.join(WATER_DIR, "raw")
OUT_PATH = os.path.join(WATER_DIR, "water_rights.json")
BASE = "https://www.tceq.texas.gov/downloads/permitting/water-rights/pending/"
FILES = (("wractive.xlsx", "active"), ("wrinactive.xlsx", "inactive"))
VIEWER = {"WRPERM": "P", "ADJ": "C"}      # the letter the Water Rights Viewer puts before the number
DROP = {"owners"}   # never read into the output


def key(instrument: str, number) -> str:
    """A right's own name: its instrument and its number ("P4288", "C3795", "WSC1234")."""
    no = str(int(number)) if isinstance(number, (int, float)) else str(number).strip()
    return VIEWER.get(instrument, instrument) + (no.lstrip("0") or no)


def _day(v) -> str | None:
    """ISO day from a workbook cell: a datetime, an ISO string, or TCEQ's
    m/d/Y text (the priority column is text: "03/31/1945")."""
    if v is None or v == "":
        return None
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return s[:10] if len(s) >= 10 and s[4] == "-" else s


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _plain_day(v) -> str | None:
    if not v:
        return None
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(str(v)).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def read_workbook(path: str) -> list[dict]:
    """The sheet's rows as dicts keyed by a lower-cased header, the owner
    column dropped on the way in."""
    import openpyxl  # pinned in requirements.txt
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    hdr = [str(h or "").strip().lower() for h in next(it)]
    out = []
    for r in it:
        if not r or r[0] is None:
            continue
        d = {k: v for k, v in zip(hdr, r) if k and k not in DROP}
        out.append(d)
    return out


def aggregate(rows: list[dict], status: str) -> dict[str, dict]:
    """One entry per right (its instrument and its number) from its authorization lines."""
    rights: dict[str, dict] = {}
    for r in rows:
        t = (r.get("wr typ") or r.get("wr type") or "").strip()
        if r.get("wr no") is None or not t:
            continue
        e = rights.setdefault(key(t, r["wr no"]),
                              {"type": t, "status": status, "issued": None, "lines": 0,
                               "divert_af": None, "consumptive_af": None, "storage_af": None, "uses": [],
                               "priority": None, "priority_latest": None, "prio_class": None,
                               "basin": None, "wm_area": None, "cancelled": None, "sub_status": None})
        e["lines"] += 1
        issued = _day(r.get("wr issue date") or r.get("wr issue dt"))
        if issued and (e["issued"] is None or issued < e["issued"]):
            e["issued"] = issued
        for col, field in (("divert amt", "divert_af"), ("consumptive amt", "consumptive_af"), ("stor amt", "storage_af")):
            v = _num(r.get(col))
            if v is not None:
                e[field] = (e[field] or 0.0) + v
        for u in str(r.get("use") or "").replace("\r", "\n").split("\n"):
            u = " ".join(u.split()).strip()
            if u and u not in e["uses"]:
                e["uses"].append(u)
        pd = _day(r.get("prio dt"))
        if pd:
            if e["priority"] is None or pd < e["priority"]:
                e["priority"] = pd
            if e["priority_latest"] is None or pd > e["priority_latest"]:
                e["priority_latest"] = pd
        pc = (r.get("prio class") or "").strip() if isinstance(r.get("prio class"), str) else r.get("prio class")
        if pc and not e["prio_class"]:
            e["prio_class"] = str(pc)
        e["basin"] = e["basin"] or (str(r.get("basin")).strip() if r.get("basin") else None)
        e["wm_area"] = e["wm_area"] or (str(r.get("wm area")).strip() if r.get("wm area") else None)
        if status == "inactive":
            e["sub_status"] = e["sub_status"] or (str(r.get("status")).strip() if r.get("status") else None)
            c = _day(r.get("date cancelled"))
            if c and (e["cancelled"] is None or c > e["cancelled"]):
                e["cancelled"] = c
    for e in rights.values():
        for f in ("divert_af", "consumptive_af", "storage_af"):
            if e[f] is not None:
                e[f] = round(e[f], 3)
        if e.get("priority_latest") == e.get("priority"):
            e["priority_latest"] = None
        for f in [k for k, v in e.items() if v is None or v == []]:
            e.pop(f)                                   # absent, not null: the file is smaller
    return rights


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(raw_dir: str, do_download: bool) -> dict:
    os.makedirs(raw_dir, exist_ok=True)
    got = {}
    for name, status in FILES:
        path = os.path.join(raw_dir, name)
        side = path + ".last_modified"          # TCEQ's Last-Modified, kept beside the file so a --no-download build keeps its vintage
        stamp = None
        if do_download:
            try:
                req = urllib.request.Request(BASE + name, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=180) as resp, open(path + ".part", "wb") as out:
                    shutil.copyfileobj(resp, out)
                    stamp = _plain_day(resp.headers.get("Last-Modified"))
                os.replace(path + ".part", path)
                if stamp:
                    storeio.write_text(side, stamp)
            except (OSError, ValueError) as exc:
                print(f"  {name}: download failed ({exc}); using the copy on disk if any", file=sys.stderr)
        if stamp is None and os.path.exists(side):
            with open(side, encoding="utf-8") as fh:
                stamp = fh.read().strip() or None
        if os.path.exists(path):
            got[status] = {"path": path, "last_modified": stamp}
    return got


def build(raw_dir: str = RAW_DIR, out_path: str = OUT_PATH, do_download: bool = True) -> dict:
    files = download(raw_dir, do_download)
    rights: dict[str, dict] = {}
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "source_base": BASE, "files": {}}
    for status in ("inactive", "active"):          # active last: it wins if a right is in both
        f = files.get(status)
        if not f:
            meta["files"][status] = {"status": "source unavailable"}
            continue
        rows = read_workbook(f["path"])
        agg = aggregate(rows, status)
        rights.update(agg)
        meta["files"][status] = {"name": os.path.basename(f["path"]), "sha256": sha256(f["path"]), "lines": len(rows),
                                 "rights": len(agg), "last_modified": f.get("last_modified"), "status": "processed"}
    vintages = [m.get("last_modified") for m in meta["files"].values() if m.get("last_modified")]
    meta["vintage"] = max(vintages) if vintages else None
    meta["rights"] = len(rights)
    numbers = collections.Counter(re.sub(r"^\D+", "", k) for k in rights)
    meta["numbers_that_several_rights_carry"] = sum(1 for n in numbers.values() if n > 1)
    meta["key"] = ("a right's instrument and number: P a permit and C a certificate of adjudication, as TCEQ's Water "
                   "Rights Viewer names its points, and TCEQ's own code before the number for the rest (WSC, WRTP, "
                   "CF, CL). Each instrument has its own series of numbers, so a number alone names no right")
    meta["dictionary"] = ("Seq numbers the lines of authorization in a right; divert_af is the sum of the lines' authorized "
                          "diversion per year in acre-feet; priority is the earliest line's seniority date, or a class on the "
                          "Rio Grande below Amistad (TCEQ data dictionary, read 2026-09-15)")
    doc = {"meta": meta, "rights": dict(sorted(rights.items(), key=lambda kv: (int(re.sub(r"\D", "", kv[0]) or 0),
                                                                               kv[0])))}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), sort_keys=False)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--raw", default=RAW_DIR)
    a = ap.parse_args(argv)
    meta = build(raw_dir=a.raw, do_download=not a.no_download)
    for k, m in meta["files"].items():
        print(f"{k:<9} {m.get('status'):<20} lines {m.get('lines', 0):>6}  rights {m.get('rights', 0):>6}  last-modified {m.get('last_modified')}")
    print(f"{meta['rights']} rights, vintage {meta['vintage']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
