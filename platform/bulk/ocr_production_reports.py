#!/usr/bin/env python3
"""OCR the production-report candidates that arrived as scans, into the same
text cache the parsers read → data/water/raw/production_reports/<district>/<doc_id>.txt
(git-ignored) and a record of the OCR in the document's .meta.json.

    python3 platform/bulk/ocr_production_reports.py [--district NAME] [--limit N] [--dpi 300] [--redo]

fetch_production_reports.py marked 12 documents SCAN_NEEDS_OCR: their text
layer is a character a page. This pass downloads each one again (the PDF was
deleted after the first read), rasterises ONE page at a time with pdftoppm,
asks tesseract for the page's orientation on the first page that has one, and
reads every page at that rotation; the raster is deleted before the next page
and the PDF after the last, so the disk cost is one page image. Every page's
character count is kept so a scan that OCR'd to nothing is visible as such.

OCR TEXT IS A MACHINE'S READING OF AN IMAGE. The meta record says so, with the
tool, dpi, rotation and date; the parser that reads an OCR'd report checks
its figures against the report's own totals as it does for a text layer, and
the store marks the figure's method with the OCR. A digit tesseract misreads
is the kind of figure that must be checked against a printed total, which is
what the readers' `checks` do.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
import fetch_production_reports as fpr  # noqa: E402

DOCS = fpr.OUT
PSM = "6"
PAGE_TIMEOUT_S = 240
STOP_FLOOR_MB = 120.0


def _free_mb(path: str) -> float:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1048576


def _pages(pdf: str) -> int:
    info = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, timeout=120).stdout
    m = re.search(r"^Pages:\s+(\d+)", info, re.M)
    return int(m.group(1)) if m else 0


def _raster(pdf: str, page: int, work: str, dpi: int) -> str | None:
    prefix = os.path.join(work, "page")
    for stale in glob.glob(prefix + "-*.png"):
        os.remove(stale)
    subprocess.run(["pdftoppm", "-gray", "-r", str(dpi), "-f", str(page), "-l", str(page), "-png", pdf, prefix],
                   capture_output=True, timeout=PAGE_TIMEOUT_S)
    shots = sorted(glob.glob(prefix + "-*.png"))
    return shots[0] if shots else None


def _orientation(png: str) -> int:
    """Tesseract's own orientation-and-script detection: degrees to rotate, or 0."""
    try:
        r = subprocess.run(["tesseract", png, "stdout", "--psm", "0"], capture_output=True, text=True, timeout=PAGE_TIMEOUT_S)
        m = re.search(r"^Rotate:\s+(\d+)", r.stdout + r.stderr, re.M)
        return int(m.group(1)) if m else 0
    except (subprocess.SubprocessError, OSError):
        return 0


def _rotate(png: str, degrees: int) -> None:
    if not degrees:
        return
    from PIL import Image
    with Image.open(png) as im:
        im.rotate(-degrees, expand=True).save(png)


def ocr_document(pdf: str, work: str, dpi: int) -> dict:
    pages = _pages(pdf)
    started = time.time()
    chunks, per_page, rotation, stopped = [], [], None, ""
    for page in range(1, pages + 1):
        if _free_mb(work) < STOP_FLOOR_MB:
            stopped = f"stopped at page {page} of {pages}: free disk {_free_mb(work):.0f} MB under the {STOP_FLOOR_MB:.0f} MB floor"
            break
        png = None
        try:
            png = _raster(pdf, page, work, dpi)
            if not png:
                chunks.append("")
                per_page.append(0)
                continue
            if rotation is None:
                rotation = _orientation(png)
            _rotate(png, rotation)
            r = subprocess.run(["tesseract", png, "stdout", "--psm", PSM], capture_output=True, text=True, timeout=PAGE_TIMEOUT_S)
            chunks.append(r.stdout or "")
            per_page.append(len((r.stdout or "").strip()))
        except (subprocess.SubprocessError, OSError) as e:
            chunks.append("")
            per_page.append(0)
            stopped = stopped or f"page {page}: {type(e).__name__}"
        finally:
            for shot in glob.glob(os.path.join(work, "page-*.png")):
                try:
                    os.remove(shot)
                except OSError:
                    pass
    text = "\f".join(chunks)
    return {"text": text, "pages_in_pdf": pages, "pages_ocred": len(per_page), "pages_with_no_text": sum(1 for c in per_page if c == 0),
            "chars": len(text.strip()), "rotation_degrees": rotation or 0, "per_page_chars": per_page,
            "seconds": round(time.time() - started, 1), "stopped_early": stopped}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--district")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--work", default=os.environ.get("ACRE_SCRATCH") or "/tmp")
    a = ap.parse_args(argv)
    import requests
    with open(DOCS, encoding="utf-8") as fh:
        docs = json.load(fh)["documents"]
    todo = [r for r in docs if r.get("finding") == "SCAN_NEEDS_OCR" and (not a.district or a.district.lower() in r["district"].lower())]
    if a.limit:
        todo = todo[:a.limit]
    work = os.path.join(a.work, "ocr_production_reports")
    os.makedirs(work, exist_ok=True)
    engine = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.splitlines()[0] if shutil.which("tesseract") else "?"
    for i, r in enumerate(todo, 1):
        txt_path = os.path.join(ROOT, r["text_path"])
        meta_path = txt_path[:-4] + ".meta.json"
        meta = {}
        if os.path.exists(meta_path):
            with open(meta_path, encoding="utf-8") as fh:
                meta = json.load(fh)
        if meta.get("ocr") and not a.redo:
            print(f"[{i}/{len(todo)}] {r['district'][:36]:<36} already OCR'd ({meta['ocr'].get('date')}) | {r['label'][:40]}", flush=True)
            continue
        pdf = os.path.join(work, f"{r['doc_id']}.pdf")
        try:
            resp = requests.get(r["url"], headers={"User-Agent": fpr.UA}, timeout=600, stream=True)
            h = hashlib.sha256()
            with open(pdf, "wb") as fh:
                for chunk in resp.iter_content(1 << 16):
                    fh.write(chunk)
                    h.update(chunk)
            if resp.status_code != 200:
                print(f"[{i}/{len(todo)}] {r['district'][:36]:<36} HTTP {resp.status_code} | {r['label'][:40]}", flush=True)
                continue
            same = h.hexdigest() == r.get("sha256")
            res = ocr_document(pdf, work, a.dpi)
            text = res.pop("text")
            per_page = res.pop("per_page_chars")
            with open(txt_path, "w", encoding="utf-8") as fh:
                fh.write(text)
            meta["ocr"] = {"method": f"pdftoppm {a.dpi} dpi grey, rotated {res['rotation_degrees']} degrees by tesseract's orientation detection, {engine} psm {PSM}",
                           "reason": "the PDF's own text layer is a character a page: a scan", "date": _dt.date.today().isoformat(),
                           "same_bytes_as_first_fetch": same, **res, "thinnest_page_chars": min(per_page) if per_page else None,
                           "fattest_page_chars": max(per_page) if per_page else None}
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh)
            print(f"[{i}/{len(todo)}] {r['district'][:36]:<36} {res['pages_ocred']}/{res['pages_in_pdf']} pages, {res['chars']:,} chars, "
                  f"rot {res['rotation_degrees']}, {res['seconds']}s{' — ' + res['stopped_early'] if res['stopped_early'] else ''} | {r['label'][:40]}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[{i}/{len(todo)}] {r['district'][:36]:<36} FAILED {type(e).__name__}: {e}"[:200], flush=True)
        finally:
            if os.path.exists(pdf):
                os.remove(pdf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
