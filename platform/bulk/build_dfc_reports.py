#!/usr/bin/env python3
"""The 2021 joint-planning desired-future-condition explanatory reports
(one or more per groundwater management area) → text under
data/water/raw/dfc_reports/ (never in git) and data/water/dfc_reports.json.

What. Each GMA's districts adopt desired future conditions (DFCs) and
file an explanatory report with TWDB: the aquifers considered, the
statements adopted per district and county, the model runs behind them,
the policy justifications, and the adoption dates. TWDB posts the reports,
resolutions, non-relevant-aquifer documentation and technical memos per
GMA on its 2021 joint planning page. Stage "--fetch" streams each PDF to
disk one at a time, converts it to text with pdftotext -layout (page
breaks kept, so every finding carries its page), records the URL, size,
SHA-256, Last-Modified and page count in a manifest, and deletes the PDF
(a public document, re-fetched on demand; the manifest is the version
record). Appendices and zip bundles — model files and hundreds of
megabytes — are listed but not fetched. Stage "--build" reads the texts
and keeps what they support: DFC statements found in the text with their
page, the adoption and approval dates named, planning horizons, the
aquifers named, and tables of a quantity by county or district (average
drawdown in feet, storage share) where a table's header names the
quantity and unit and its rows name counties or districts.

What it is not. A report describes the planning that led to a DFC: the
quantities are model results and planning targets for a management area,
never a measurement at a parcel, a permit or a limit on a well. Numbers
are structured only where the header and unit are explicit; the rest is
kept as text with its page. The site line (dfcreports.py) says so.

Source (read 2026-09-16):
  https://www.twdb.texas.gov/groundwater/dfc/2021jointplanning.asp
  https://www.twdb.texas.gov/groundwater/dfc/docs/2021/<file>

Usage:
  python3 platform/bulk/build_dfc_reports.py --fetch [--limit N]   # resumable; skips documents already in the manifest
  python3 platform/bulk/build_dfc_reports.py --build
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request

VERSION = "dfc-reports-1"
UA = "Mozilla/5.0 (ACRE AI; DFC explanatory reports)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "dfc_reports")
MANIFEST = os.path.join(RAW_DIR, "manifest.json")
OUT_PATH = os.path.join(ROOT, "data", "water", "dfc_reports.json")
PAGE_URL = "https://www.twdb.texas.gov/groundwater/dfc/2021jointplanning.asp"
DOC_RE = re.compile(r'href="(/groundwater/dfc/docs/2021/[^"]+)"[^>]*>(.*?)</a>', re.S)
SKIP_RE = re.compile(r"appendices|\.zip$|_Docs\.zip", re.I)


def _get(url: str, timeout: int = 600):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=timeout)


def documents(page_html: str | None = None) -> list[dict]:
    """[{url, file, gma, kind, label}] from the joint-planning page; appendices and zips are marked skipped."""
    if page_html is None:
        with _get(PAGE_URL, 120) as resp:
            page_html = resp.read().decode("utf-8", "replace")
    assert page_html is not None                                # given, or read just above
    out, seen = [], set()
    for href, label in DOC_RE.findall(page_html):
        if href in seen:
            continue
        seen.add(href)
        fn = href.rsplit("/", 1)[-1]
        m = re.match(r"GMA(\d+)_", fn)
        gma = int(m.group(1)) if m else None
        low = fn.lower()
        kind = ("explanatory report" if "exprep" in low and "techmemo" not in low and "appendic" not in low else
                "technical memo" if "techmemo" in low or "technicalmemo" in low else
                "resolution" if "resolution" in low else "non-relevant aquifer documentation" if "nonrelevant" in low else "other")
        out.append({"url": "https://www.twdb.texas.gov" + href, "file": fn, "gma": gma, "kind": kind,
                    "label": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", label)).strip(), "skipped": bool(SKIP_RE.search(fn))})
    return out


def _manifest() -> dict:
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as fh:
            return json.load(fh)
    return {"documents": {}}


def _save_manifest(m: dict) -> None:
    os.makedirs(RAW_DIR, exist_ok=True)
    with open(MANIFEST + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(m, fh, indent=1)
    os.replace(MANIFEST + ".tmp", MANIFEST)


def fetch(limit: int | None = None, page_html: str | None = None) -> dict:
    """Stream each document to text; resumable through the manifest."""
    docs = documents(page_html)
    m = _manifest()
    m["page"] = PAGE_URL
    m["listed"] = [{k: d[k] for k in ("url", "file", "gma", "kind", "label", "skipped")} for d in docs]
    done = 0
    for d in docs:
        if d["skipped"] or d["file"] in m["documents"] and os.path.exists(os.path.join(RAW_DIR, m["documents"][d["file"]]["text"])):
            continue
        if limit is not None and done >= limit:
            break
        pdf = os.path.join(RAW_DIR, d["file"] + ".part")
        txt = re.sub(r"\.pdf(\.pdf)?$", "", d["file"], flags=re.I) + ".txt"
        os.makedirs(RAW_DIR, exist_ok=True)
        h = hashlib.sha256(); size = 0
        with _get(d["url"]) as resp, open(pdf, "wb") as out:
            last_mod = resp.headers.get("Last-Modified")
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk); h.update(chunk); size += len(chunk)
        pages = None
        try:
            info = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, timeout=120).stdout
            pm = re.search(r"Pages:\s+(\d+)", info)
            pages = int(pm.group(1)) if pm else None
        except (OSError, subprocess.SubprocessError):
            pass
        subprocess.run(["pdftotext", "-layout", pdf, os.path.join(RAW_DIR, txt)], check=True, timeout=1800)
        os.remove(pdf)
        m["documents"][d["file"]] = {"url": d["url"], "gma": d["gma"], "kind": d["kind"], "label": d["label"], "bytes": size, "sha256": h.hexdigest(),
                                     "last_modified": last_mod, "pages": pages, "text": txt, "fetched": _dt.date.today().isoformat()}
        _save_manifest(m)
        done += 1
        print(f"  fetched {d['file']} ({size / 1e6:.1f} MB, {pages} pages)", flush=True)
    _save_manifest(m)
    return m


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args(argv)
    if a.fetch:
        m = fetch(a.limit)
        print(f"{len(m['documents'])} documents to text under {RAW_DIR}; {sum(1 for d in m['listed'] if d['skipped'])} listed but skipped")
    if a.build:
        from build_dfc_reports_parse import build  # noqa: WPS433 — the parser lives beside this file
        meta = build()
        print(f"{meta['documents']} documents, {meta['statements']} statements, {meta['tables']} tables → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
