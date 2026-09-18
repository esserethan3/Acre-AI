#!/usr/bin/env python3
"""Read the groundwater management plans that arrived as scans → data/water/district_plan_ocr.json.

What this is for. fetch_district_mgmt_plans.py holds 98 TWDB-approved
groundwater management plans and could read 90 of them. The other 8 arrived as
scanned paper: the PDF has a text layer, but it is the cover sheet alone —
Coastal Plains is 1,058 characters over 153 pages, and four plans carry exactly
one character per page. Their bodies are pixels, so nothing in them had been
searched. That pass recorded the arithmetic and said what the remedy was: OCR,
not another fetch. This is that pass.

WHAT OCR TEXT IS, AND IS NOT. Text recovered here is a machine's reading of an
image of a document, not the document's own text layer, and it is kept in its
own store and under its own field names for exactly that reason. Tesseract
misreads characters — in these very plans it turned "Performance Standards"
into "Lerformance Standards" and "Management Objective 1.1" into "1]". So:

  * `read_by_ocr` is never merged into the fetcher's `plan_read`. Four stages
    were already counted apart (LISTED, FETCHED, READ, RULES_EMBEDDED); this
    adds a fifth and keeps it apart too.
  * The embedded-rules detector is re-run on the OCR text and its verdict is
    published under `rules_seen_in_the_ocr_text`, with the misreading caveat
    attached to every row. It is a lead for a person, not a finding.
  * Nothing here reaches data/water/district_rules.yaml. That store takes a
    quoted rule number read by a person, and an OCR'd rule number is precisely
    the kind of figure that must not be quoted from a machine.

HOW A PLAN'S FILE IS FOUND. By content hash, never by filename. The fetcher
records each plan's sha256; two of these eight plans sit on disk under short
names that do not match the fetcher's slug convention and whose rows still say
`pdf_retained: false`, because they were fetched again by hand after that
pass's retention budget released them. Their bytes are the right bytes — both
sha256 values match the store exactly — and that is the only thing that makes
them the right file. A name that looks right is not evidence.

Method. poppler's pdftoppm rasterises ONE page at a time to greyscale PNG at
300 dpi, tesseract reads it, the raster is deleted before the next page. Peak
disk cost is one page image, which is what makes a thousand-page run safe on a
machine with a gigabyte free. Every page's character count is kept so a plan
that OCR'd to nothing is visible as such rather than as a plan with no content.

Source: the PDFs held by fetch_district_mgmt_plans.py, which fetched them from
TWDB's own per-district paths under /groundwater/docs/GCD/.

Usage:
  python3 platform/bulk/ocr_mgmt_plans.py --build [--limit N] [--dpi 300]
                                          [--only NAME] [--redo]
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

import storeio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_district_mgmt_plans as _plans

VERSION = "district-plan-ocr-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PLANS = os.path.join(ROOT, "data", "water", "district_mgmt_plans.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "mgmt_plans")
OUT = os.path.join(ROOT, "data", "water", "district_plan_ocr.json")

DPI = 300           # below ~200 tesseract's accuracy on scanned body text falls away
PSM = "3"           # fully automatic page segmentation: these are ordinary text pages
LANG = "eng"
STOP_FLOOR_MB = 400.0   # stop the run rather than fill the disk with page rasters
PAGE_TIMEOUT_S = 120

# The same density threshold the fetcher applies to a publisher's text layer,
# applied here to OCR output, so "read" means the same amount of recovered text
# either way. It is not a quality measure: a page of confident nonsense passes
# it. It only separates a document that came back from one that did not.
MIN_CHARS_PER_PAGE = _plans.MIN_CHARS_PER_PAGE

OCR_CAVEAT = ("OCR output, not the document's own text layer: tesseract misreads "
              "characters, so a number or a rule citation taken from here has not been "
              "read, it has been guessed at by a machine and needs a person on the page")


def _free_mb(path: str) -> float:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


def _tool_version(argv: list[str]) -> str:
    """First line a tool prints about itself, or "" when it is not here."""
    if not shutil.which(argv[0]):
        return ""
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    except (subprocess.SubprocessError, OSError):
        return ""
    for line in (r.stdout + "\n" + r.stderr).splitlines():
        if line.strip():
            return line.strip()
    return ""


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pdfs_by_hash(directory: str) -> dict:
    """Every PDF in `directory`, keyed by its sha256.

    Hashing the whole directory once costs a few seconds and removes filenames
    from the identity question entirely. Two files with the same content map to
    one key; the first path sorted wins, deterministically.
    """
    out = {}
    for path in sorted(glob.glob(os.path.join(directory, "*.pdf"))):
        out.setdefault(sha256_of(path), path)
    return out


def unread_plans(plans: dict) -> list:
    """(name, row) for every plan whose bytes arrived and whose text did not."""
    return [(name, row) for name, row in plans.get("districts", {}).items()
            if row.get("fetched") and not row.get("read")]


def locate(row: dict, by_hash: dict) -> tuple:
    """(path, how) for this row's PDF, or ("", why not).

    The row's own `pdf` path is preferred, and still only accepted when the
    bytes there hash to what the fetcher recorded — a path can go stale, and a
    stale path pointing at some other district's plan is the one failure this
    must not make quietly.
    """
    want = (row.get("sha256") or "").strip().lower()
    if not want:
        return "", "the fetcher recorded no sha256 for this plan, so no file on disk can be shown to be it"
    named = row.get("pdf") or ""
    if named:
        full = named if os.path.isabs(named) else os.path.join(ROOT, named)
        if os.path.exists(full) and sha256_of(full) == want:
            return full, "the path the fetcher recorded, confirmed by sha256"
    hit = by_hash.get(want)
    if hit:
        return hit, ("found by content hash: this file's sha256 is the one the fetcher recorded "
                     f"for this plan, under the unrelated name {os.path.basename(hit)}")
    return "", ("no file in data/water/raw/mgmt_plans hashes to the sha256 the fetcher recorded; "
                "the PDF was released after its text was written and would have to be fetched again")


def page_count(path: str) -> int:
    if not shutil.which("pdfinfo"):
        return 0
    try:
        info = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=120)
    except (subprocess.SubprocessError, OSError):
        return 0
    m = re.search(r"^Pages:\s+(\d+)", info.stdout, re.M)
    return int(m.group(1)) if m else 0


def ocr_page(pdf: str, page: int, work: str, dpi: int) -> str:
    """One page of `pdf` rasterised, read, and the raster removed.

    Removal is in a finally: a run that dies mid-page must not leave a page
    image behind, because a thousand of those is what fills the disk.
    """
    prefix = os.path.join(work, "page")
    for stale in glob.glob(prefix + "-*.png"):
        os.remove(stale)
    try:
        subprocess.run(["pdftoppm", "-gray", "-r", str(dpi), "-f", str(page), "-l", str(page),
                        "-png", pdf, prefix],
                       capture_output=True, timeout=PAGE_TIMEOUT_S)
        shots = sorted(glob.glob(prefix + "-*.png"))
        if not shots:
            return ""
        r = subprocess.run(["tesseract", shots[0], "stdout", "--psm", PSM, "-l", LANG],
                           capture_output=True, text=True, timeout=PAGE_TIMEOUT_S)
        return r.stdout or ""
    except (subprocess.SubprocessError, OSError):
        return ""
    finally:
        for shot in glob.glob(prefix + "-*.png"):
            try:
                os.remove(shot)
            except OSError:
                pass


def ocr_document(pdf: str, pages: int, work: str, dpi: int) -> dict:
    """Every page of a plan, read in order. Returns text and the per-page tally."""
    started = time.time()
    chunks, per_page, blank = [], [], 0
    stopped = ""
    for page in range(1, pages + 1):
        if _free_mb(work) < STOP_FLOOR_MB:
            stopped = (f"stopped at page {page} of {pages}: free disk fell to "
                       f"{_free_mb(work):.0f} MB, under the {STOP_FLOOR_MB:.0f} MB floor this pass keeps")
            break
        text = ocr_page(pdf, page, work, dpi)
        chunks.append(text)
        per_page.append(len(text.strip()))
        if not text.strip():
            blank += 1
    whole = "\n".join(chunks)
    done = len(per_page)
    return {"text": whole,
            "pages_in_pdf": pages,
            "pages_ocred": done,
            "pages_with_no_text": blank,
            "chars": len(whole.strip()),
            "chars_per_page": round(len(whole.strip()) / done, 1) if done else None,
            "thinnest_page_chars": min(per_page) if per_page else None,
            "fattest_page_chars": max(per_page) if per_page else None,
            "seconds": round(time.time() - started, 1),
            "stopped_early": stopped}


def build(limit: int, dpi: int, only: str, redo: bool) -> int:
    if not shutil.which("pdftoppm") or not shutil.which("tesseract"):
        print("ocr_mgmt_plans: pdftoppm (poppler) and tesseract are both required", file=sys.stderr)
        return 2
    with open(PLANS, encoding="utf-8") as fh:
        plans = json.load(fh)

    previous = {}
    if os.path.exists(OUT) and not redo:
        with open(OUT, encoding="utf-8") as fh:
            previous = json.load(fh).get("districts", {})

    rasteriser = _tool_version(["pdftoppm", "-h"])
    engine = _tool_version(["tesseract", "--version"])
    by_hash = pdfs_by_hash(RAW_DIR)
    work = os.path.join(RAW_DIR, "_ocr_work")
    os.makedirs(work, exist_ok=True)

    todo = unread_plans(plans)
    if only:
        todo = [(n, r) for n, r in todo if only.lower() in n.lower()]
    out, done_now = {}, 0
    for name, row in todo:
        pdf, how = locate(row, by_hash)
        rec = {"checked_on": _dt.date.today().isoformat(),
               "plan_url": row.get("plan_url", ""),
               "plan_year": row.get("plan_year"),
               "sha256": row.get("sha256", ""),
               "pages": row.get("pages"),
               "text_layer_chars": row.get("text_chars"),
               "why_the_text_layer_was_not_a_read": row.get("why", ""),
               "pdf_located": bool(pdf),
               "how_the_pdf_was_identified": how}
        if not pdf:
            rec["ocr_attempted"] = False
            out[name] = rec
            continue

        keep = previous.get(name) or {}
        if (not redo and keep.get("ocr_attempted") and keep.get("sha256") == row.get("sha256")
                and keep.get("dpi") == dpi and keep.get("engine") == engine
                and os.path.exists(os.path.join(ROOT, keep.get("text", "")))):
            out[name] = keep
            continue
        if limit and done_now >= limit:
            rec["ocr_attempted"] = False
            rec["not_yet"] = f"--limit {limit} reached before this plan; run again to continue"
            out[name] = rec
            continue

        pages = row.get("pages") or page_count(pdf)
        res = ocr_document(pdf, pages, work, dpi)
        text = res.pop("text")
        rel = os.path.relpath(pdf, ROOT) + ".ocr.txt"
        storeio.write_text(os.path.join(ROOT, rel), text)
        cpp = res.get("chars_per_page")
        rec.update(res)
        rec["ocr_attempted"] = True
        rec["engine"] = engine
        rec["rasteriser"] = rasteriser
        rec["dpi"] = dpi
        rec["page_segmentation_mode"] = PSM
        rec["language"] = LANG
        rec["text"] = rel
        rec["pdf"] = os.path.relpath(pdf, ROOT)
        rec["read_by_ocr"] = bool(cpp and cpp >= MIN_CHARS_PER_PAGE)
        rec["min_chars_per_page"] = MIN_CHARS_PER_PAGE
        rec["what_read_by_ocr_means"] = OCR_CAVEAT
        if not rec["read_by_ocr"]:
            rec["why_not"] = (f"{res['chars']} characters over {res['pages_ocred']} pages is "
                              f"{cpp} a page, under the {MIN_CHARS_PER_PAGE} this pass requires — "
                              "the scan did not come back as text and needs a person or a better scan")
        seen = _plans.find_embedded_rules(text)
        seen["caveat"] = OCR_CAVEAT
        seen["nothing_here_encodes_a_rule"] = (
            "data/water/district_rules.yaml takes a quoted rule number read by a person; an OCR'd "
            "rule number is the last figure that should be quoted from a machine")
        rec["rules_seen_in_the_ocr_text"] = seen
        out[name] = rec
        done_now += 1
        print(f"  {name[:56]:58s} {res['pages_ocred']:>4} pp  {res['chars']:>7} chars  "
              f"{cpp} /pp  {res['seconds']}s", flush=True)

    try:
        os.rmdir(work)
    except OSError:
        pass

    attempted = [r for r in out.values() if r.get("ocr_attempted")]
    read = [r for r in attempted if r.get("read_by_ocr")]
    rules = [r for r in attempted if r.get("rules_seen_in_the_ocr_text", {}).get("rules_embedded")]
    meta = {
        "built": _dt.date.today().isoformat(),
        "version": VERSION,
        "source": ("the scanned management plans held by fetch_district_mgmt_plans.py, fetched "
                   "from TWDB's per-district paths under /groundwater/docs/GCD/"),
        "engine": engine,
        "rasteriser": rasteriser,
        "dpi": dpi,
        "unread_plans_in_the_fetcher": len(unread_plans(plans)),
        "pdf_located": sum(1 for r in out.values() if r.get("pdf_located")),
        "ocr_attempted": len(attempted),
        "read_by_ocr": len(read),
        "rules_seen_in_the_ocr_text": len(rules),
        "read_by_ocr_is_a_fifth_count": (
            "LISTED, FETCHED, READ and RULES_EMBEDDED are counted apart in "
            "data/water/district_mgmt_plans.json and READ_BY_OCR is counted apart from all four "
            "here. A plan read by OCR has not had its text layer read; it has had an image of it "
            "interpreted, and merging the two counts would hide which is which"),
        "what_ocr_text_is": OCR_CAVEAT,
        "how_a_plans_file_is_identified": (
            "by sha256 against the hash the fetcher recorded, never by filename. Two of these "
            "plans sit on disk under names that do not match the fetcher's slug convention and "
            "whose rows still read pdf_retained: false; the hashes are what show they are the "
            "right bytes"),
    }
    storeio.write_json(OUT, {"meta": meta, "districts": out})
    print(json.dumps(meta, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="OCR at most N plans this run")
    ap.add_argument("--dpi", type=int, default=DPI)
    ap.add_argument("--only", default="", help="substring of a district name")
    ap.add_argument("--redo", action="store_true", help="re-OCR plans already done")
    args = ap.parse_args(argv)
    if not args.build:
        ap.print_help()
        return 0
    return build(args.limit, args.dpi, args.only, args.redo)


if __name__ == "__main__":
    raise SystemExit(main())
