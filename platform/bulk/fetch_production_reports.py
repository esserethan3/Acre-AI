#!/usr/bin/env python3
"""Open every production-report CANDIDATE the locator named and find out
whether it carries production figures — before any of it is credited
→ data/water/production_report_docs.json, text under data/water/raw/production_reports/.

    python3 platform/bulk/fetch_production_reports.py [--district NAME] [--limit N] [--refresh]

WHY. fetch_district_permit_registers.py found 158 documents across 30
districts whose own names say "production report", "annual report", "water
use" and so on. A name is a candidate. This opens each one, keeps its text
layer, and records what it actually holds: how many pages, how much text per
page (a scan has almost none and goes to OCR), which production words appear,
and whether any line reads like a production figure. The per-district parsers
that follow (build_district_production.py) read only from this text cache and
are written against documents this pass has shown to carry figures.

WHAT IS KEPT. The text layer only, under data/water/raw/ (git-ignored,
re-fetchable); the PDF is deleted after extraction so a 30 MB annual report
costs nothing on disk. Every record carries the URL, the district, the label,
the byte size, the PDF's own title and creation date, the sha256, pages,
characters, and the retrieval date.

WHAT A "HAS_FIGURES" MARK IS NOT. It says lines with acre-feet or gallons
beside a production word were seen. It does not say the figure is a district
total, a county total, measured or estimated — that is the parser's job, and
the parser says which table and which page.

THE SITE'S ROBOTS.TXT IS ASKED FIRST (robotsrule.py, from 2026-11-12; the
passes before that day asked no site). A document it does not allow is not
requested, nor a redirect into one followed: NOT_FETCHED_ROBOTS, with the
reason. A robots.txt that could not be reached is this pass failing to reach
the site, FETCH_FAILED, which a later pass may not.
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
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import robotsrule  # noqa: E402

import refusalrecord  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LOCATOR = os.path.join(ROOT, "data", "water", "district_permit_registers.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "production_reports")
OUT = os.path.join(ROOT, "data", "water", "production_report_docs.json")
UA = "acre-ai water research (python-requests; groundwater production reports)"
PROD_WORDS = re.compile(r"(production|pumpage|pumping|withdraw|water use|metered|reported use)", re.I)
FIGURE = re.compile(r"(\d[\d,]{2,}(?:\.\d+)?)\s*(acre[- ]?f(?:ee|oo)t|af\b|ac-?ft|gallons|mg\b|million gallons)", re.I)
TABLE = re.compile(r"^\s*table\s+\d+", re.I | re.M)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:60]


def candidates(only: str | None = None) -> list[dict]:
    with open(LOCATOR, encoding="utf-8") as fh:
        ds = json.load(fh)["districts"]
    out = []
    for name, r in sorted(ds.items()):
        if only and only.lower() not in name.lower():
            continue
        for c in r.get("candidates") or []:
            if c.get("kind") == "document" and c.get("says") in ("production", "both"):
                out.append({"district": name, "label": c.get("label"), "url": c["url"], "bytes": c.get("bytes"),
                            "last_modified": c.get("last_modified"), "years_in_name": c.get("years_in_name")})
    return out


def _pdf_meta(path: str) -> dict:
    try:
        info = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60).stdout
    except Exception:  # noqa: BLE001
        return {}
    m = {}
    for ln in info.splitlines():
        k, _, v = ln.partition(":")
        if k.strip() in ("Title", "Pages", "CreationDate", "Producer"):
            m[k.strip().lower()] = v.strip()
    return m


# The names a robots.txt group may address this reader by: the one it gives, and the library it is made of
# (robotsrule.py says why both).
ROBOT_NAMES = (UA, "python-requests")
_RUN: tuple | None = None


def _session_and_rule():
    """The pass's one session under this reader's name, its redirects held to the rule, and the rule it asks."""
    global _RUN
    if _RUN is None:
        import requests
        s = requests.Session()
        s.headers["User-Agent"] = UA
        # the record of refusals in front of the rule (refusalrecord.py, from 2026-11-16): nothing on it is asked
        _RUN = (s, refusalrecord.for_session(s, ROBOT_NAMES, "fetch_production_reports", sleep=time.sleep))
    return _RUN


def examine(c: dict, refresh: bool = False, pause: float = 1.0) -> dict:
    d = os.path.join(RAW, _slug(c["district"]))
    os.makedirs(d, exist_ok=True)
    doc_id = hashlib.sha1(c["url"].encode()).hexdigest()[:10]
    txt_path = os.path.join(d, f"{doc_id}.txt")
    meta_path = os.path.join(d, f"{doc_id}.meta.json")
    rec: dict = dict(c, doc_id=doc_id, text_path=os.path.relpath(txt_path, ROOT))
    if os.path.exists(txt_path) and os.path.exists(meta_path) and not refresh:
        with open(meta_path, encoding="utf-8") as fh:
            rec.update(json.load(fh))
        rec["from_cache"] = True
    else:
        s, rb = _session_and_rule()
        if not rb.allows(c["url"]):
            rec.update({"finding": "NOT_FETCHED_ROBOTS" if rb.reached(c["url"]) else "FETCH_FAILED",
                        "reason": rb.why_not(c["url"])})
            return rec
        time.sleep(rb.wait(c["url"], pause))
        pdf = os.path.join(d, f"{doc_id}.pdf")
        try:
            r = s.get(c["url"], timeout=300, stream=True)
            to = robotsrule.barred_redirect(r)
            if to:
                rec.update({"finding": "NOT_FETCHED_ROBOTS" if rb.reached(to) else "FETCH_FAILED",
                            "reason": f"it redirects to {to}, and {rb.why_not(to)}"})
                return rec
            h = hashlib.sha256()
            with open(pdf, "wb") as fh:
                for chunk in r.iter_content(1 << 16):
                    fh.write(chunk)
                    h.update(chunk)
            rec.update({"http_status": r.status_code, "sha256": h.hexdigest(), "retrieved": _dt.date.today().isoformat()})
            with open(pdf, "rb") as fh:
                head = fh.read(5)
            if r.status_code != 200 or not head.startswith(b"%PDF"):
                rec["finding"] = "NOT_A_PDF" if r.status_code == 200 else f"HTTP_{r.status_code}"
                os.remove(pdf)
                return rec
            rec.update(_pdf_meta(pdf))
            subprocess.run(["pdftotext", "-layout", pdf, txt_path], check=True, timeout=300)
        except Exception as e:  # noqa: BLE001
            rec["finding"] = "FETCH_FAILED"
            rec["reason"] = f"{type(e).__name__}: {e}"[:200]
            if os.path.exists(pdf):
                os.remove(pdf)
            return rec
        finally:
            if os.path.exists(pdf):
                os.remove(pdf)
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump({k: rec[k] for k in ("http_status", "sha256", "retrieved", "title", "pages", "creationdate", "producer")
                       if k in rec}, fh)
    with open(txt_path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    pages = int(rec.get("pages") or 0) or 1
    chars = len(text)
    lines = text.splitlines()
    fig_lines = [ln.strip() for ln in lines if FIGURE.search(ln) and PROD_WORDS.search(ln)]
    rec.update({"chars": chars, "chars_per_page": round(chars / pages, 1),
                "production_word_lines": sum(1 for ln in lines if PROD_WORDS.search(ln)),
                "figure_lines": len(fig_lines), "figure_line_samples": fig_lines[:5],
                "tables_named": len(TABLE.findall(text))})
    if chars / pages < 120:
        rec["finding"] = "SCAN_NEEDS_OCR"
    elif fig_lines:
        rec["finding"] = "HAS_FIGURES"
    else:
        rec["finding"] = "TEXT_NO_PRODUCTION_FIGURE_LINES"
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--district")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--pause", type=float, default=1.0)
    a = ap.parse_args(argv)
    refusalrecord.keep()                  # what this run is refused goes on record as it ends
    cs = candidates(a.district)
    if a.limit:
        cs = cs[:a.limit]
    held = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            held = {r["url"]: r for r in (json.load(fh).get("documents") or [])}
    out = []
    for i, c in enumerate(cs, 1):
        rec = examine(c, refresh=a.refresh, pause=a.pause)
        held[rec["url"]] = rec
        out.append(rec)
        print(f"[{i}/{len(cs)}] {c['district'][:40]:<40} {rec.get('finding'):<32} pages={rec.get('pages','?')} "
              f"figs={rec.get('figure_lines','?')} | {c['label'][:40]}", flush=True)
        _write(held)
    _write(held)
    return 0


def _write(held: dict) -> None:
    from collections import Counter
    docs = sorted(held.values(), key=lambda r: (r["district"], r.get("label") or ""))
    by = Counter(r.get("finding") for r in docs)
    by_d = {}
    for r in docs:
        by_d.setdefault(r["district"], Counter())[r.get("finding")] += 1
    doc = {"meta": {"version": "production-report-docs-1", "built": _dt.date.today().isoformat(),
                    "documents": len(docs), "districts": len(by_d), "findings": dict(sorted(by.items())),
                    "districts_with_a_figure_document": sum(1 for c in by_d.values() if c.get("HAS_FIGURES")),
                    "what_has_figures_means": "lines carrying an acre-feet or gallons quantity beside a production word "
                                              "were seen in the text layer; which table, which scope and whether measured "
                                              "or estimated is the parser's finding, not this one",
                    "text_cache": "data/water/raw/production_reports/<district>/<doc_id>.txt (git-ignored, re-fetchable)",
                    "nothing_was_asked": "public documents at their published URLs, one at a time with a pause"},
           "by_district": {d: dict(c) for d, c in sorted(by_d.items())}, "documents": docs}
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, OUT)


if __name__ == "__main__":
    sys.exit(main())
