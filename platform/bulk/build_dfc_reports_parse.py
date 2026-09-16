#!/usr/bin/env python3
"""Stage two of build_dfc_reports.py: read the explanatory-report texts and
keep what they support → data/water/dfc_reports.json.

Per document (from the manifest: url, GMA, kind, bytes, SHA-256,
Last-Modified, pages): the table captions with their page (a detail
index into the report); every paragraph that speaks of a desired future
condition and carries a number or an adoption word, verbatim with its
page; every line that states a quantity in the DFC vocabulary — "N ft
decline", "N-ft drawdown", "N percent of storage remaining" — with the
counties and aquifers the same line names and the period it names; the
adoption and approval dates named beside "adopt"; the planning horizons
named; and the aquifers the document names from the DFC store's own
vocabulary. Numbers are structured only from those explicit patterns;
everything else stays text with a page.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "dfc_reports")
MANIFEST = os.path.join(RAW_DIR, "manifest.json")
OUT_PATH = os.path.join(ROOT, "data", "water", "dfc_reports.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
DFC_STORE = os.path.join(ROOT, "data", "water", "dfc_2021.json")
VERSION = "dfc-reports-1"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_RE = re.compile(rf"\b({MONTHS})\s+(\d{{1,2}}),\s+((?:19|20)\d\d)\b")
FEET_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*-?\s*(?:ft|feet|foot)\.?\s*(?:of\s+)?(?:average\s+|net\s+|total\s+)?(?:(?:water[- ]level\s+)?(?:decline|drawdown)s?)", re.I)
BELOW_RE = re.compile(r"\(?(?<![\d.])(\d{1,3}(?:\.\d+)?)\)?\s*(?:ft|feet)\s+below\s+(?:the\s+)?(?:\d{4}\s+)?(?:water\s+levels?|levels?)", re.I)
PCT_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*(?:percent|%)\s*(?:of\s+)?(?:(?:the\s+)?(?:total\s+|original\s+|initial\s+)?(?:volume(?:\s+of\s+water)?\s+in\s+storage|storage(?:\s+volume)?|saturated\s+thickness))", re.I)
PERIOD_RE = re.compile(r"\b((?:19|20)\d\d)\s*(?:-|–|—|to|through|until|and)\s*((?:19|20)\d\d)\b")
YEARS_RE = re.compile(r"\b(\d{2,3})[- ]year\b", re.I)
CAPTION_RE = re.compile(r"^\s*(Table\s+[A-Z]?\d+(?:[\-.]\d+)?)[.:\-–—]?\s+(.+?)\s*$")
TOC_RE = re.compile(r"\.{4,}\s*\d+\s*$|\s\d{1,3}\s*$")
ADOPT_RE = re.compile(r"adopt|approv|resolution|vote", re.I)
DFC_RE = re.compile(r"desired\s+future\s+condition|\bDFCs?\b", re.I)
STATEMENT_CAP = 60
STATEMENT_CHARS = 700


def _county_names() -> list[str]:
    with open(COUNTIES, encoding="utf-8") as fh:
        return sorted((f["properties"]["name"] for f in json.load(fh)["features"]), key=len, reverse=True)


def _aquifer_vocab() -> list[str]:
    names = set()
    if os.path.exists(DFC_STORE):
        with open(DFC_STORE, encoding="utf-8") as fh:
            for r in json.load(fh).get("records", []):
                a = (r.get("aquifer") or "").strip()
                if a:
                    names.add(a)
                    names.add(re.sub(r"\s*\(.*?\)\s*", " ", a).strip())
    names |= {"Ogallala", "Trinity", "Edwards", "Carrizo-Wilcox", "Gulf Coast", "Dockum", "Seymour", "Blaine", "Rustler", "Capitan Reef Complex",
              "Pecos Valley", "Edwards-Trinity (Plateau)", "Igneous", "West Texas Bolsons", "Queen City", "Sparta", "Yegua-Jackson", "Woodbine",
              "Nacatoch", "Blossom", "Hickory", "Ellenburger-San Saba", "Marble Falls", "Lipan", "Brazos River Alluvium", "Leona Gravel", "Austin Chalk",
              "Buda Limestone", "Cross Timbers", "Marathon", "Bone Spring-Victorio Peak", "Rita Blanca", "Hueco-Mesilla Bolson"}
    return sorted((n for n in names if len(n) > 3), key=len, reverse=True)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _county_hits(text: str, counties: list[str]) -> list[str]:
    """Counties the text names; 'N of Red River' names a river, not the county, so a name after 'of' is skipped."""
    out = []
    for c in counties:
        for m in re.finditer(rf"\b{re.escape(c)}\b", text):
            before = text[max(0, m.start() - 12): m.start()].lower()
            if re.search(r"\b(?:of|the)\s+$", before):
                continue
            if not any(c != o and c in o for o in out):
                out.append(c)
            break
    return sorted(out)


def _aquifer_hits(text: str, vocab: list[str]) -> list[str]:
    low = text.lower()
    out: list[str] = []
    for a in vocab:
        if a.lower() in low and not any(a.lower() in o.lower() for o in out):
            out.append(a)
    return out[:6]


def pages_of(text: str) -> list[str]:
    return text.split("\f")


def captions(pages: list[str]) -> list[dict]:
    out, seen = [], set()
    for pno, page in enumerate(pages, 1):
        for line in page.splitlines():
            m = CAPTION_RE.match(line)
            if not m or TOC_RE.search(line) or len(m.group(2)) < 8:
                continue
            key = (m.group(1).lower(), _norm(m.group(2)).lower()[:60])
            if key in seen:
                continue
            seen.add(key)
            out.append({"table": _norm(m.group(1)), "caption": _norm(m.group(2))[:220], "page": pno})
    return out


def paragraphs(page: str):
    buf: list[str] = []
    for line in page.splitlines():
        if line.strip():
            buf.append(line.strip())
        elif buf:
            yield " ".join(buf); buf = []
    if buf:
        yield " ".join(buf)


def statements(pages: list[str]) -> list[dict]:
    out, seen = [], set()
    for pno, page in enumerate(pages, 1):
        for para in paragraphs(page):
            if not DFC_RE.search(para) or not (re.search(r"\d", para) or ADOPT_RE.search(para)):
                continue
            text = _norm(para)
            key = text.lower()[:120]
            if key in seen or len(text) < 40:
                continue
            seen.add(key)
            out.append({"page": pno, "text": text[:STATEMENT_CHARS] + ("…" if len(text) > STATEMENT_CHARS else "")})
            if len(out) >= STATEMENT_CAP:
                return out
    return out


def _leading_aquifer(line: str, vocab: list[str]) -> str | None:
    """'BLAINE   Childress …' → 'Blaine': a table row that opens with an aquifer name in capitals labels the rows under it."""
    m = re.match(r"\s*([A-Z][A-Z \-()]{3,40}?)\s{2,}", line)
    if not m:
        return None
    head = m.group(1).strip().lower()
    for a in vocab:
        if a.lower() == head or a.lower().replace(" aquifer", "") == head:
            return a
    return None


def quantified(pages: list[str], counties: list[str], vocab: list[str]) -> list[dict]:
    out, seen = [], set()
    for pno, page in enumerate(pages, 1):
        lines = page.splitlines()
        current = None                                   # the aquifer label carried down a table on this page
        for i, line in enumerate(lines):
            lead = _leading_aquifer(line, vocab)
            if lead:
                current = lead
            elif not line.strip():
                current = current if i + 1 < len(lines) and lines[i + 1].strip() else None
            for rx, kind in ((FEET_RE, "feet of drawdown"), (BELOW_RE, "feet below baseline water levels"), (PCT_RE, "percent of storage remaining")):
                for m in rx.finditer(line):
                    ctx = _norm(" ".join(lines[max(0, i - 1): i + 2]))
                    per = PERIOD_RE.search(line) or PERIOD_RE.search(ctx)
                    yrs = YEARS_RE.search(line) or YEARS_RE.search(ctx)
                    aq = _aquifer_hits(_norm(line), vocab) or _aquifer_hits(ctx, vocab)
                    rec = {"page": pno, "value": float(m.group(1)), "kind": kind, "line": _norm(line)[:240],
                           "counties": _county_hits(_norm(line), counties), "aquifers": aq,
                           "period": [int(per.group(1)), int(per.group(2))] if per else None, "years": int(yrs.group(1)) if yrs else None}
                    if not aq and current:
                        rec["aquifers"] = [current]; rec["aquifer_inherited"] = True
                    key = (pno, rec["line"].lower(), rec["value"], kind)
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append(rec)
    return out


def dates(pages: list[str]) -> list[dict]:
    out, seen = [], set()
    for pno, page in enumerate(pages, 1):
        for para in paragraphs(page):
            text = _norm(para)
            for m in DATE_RE.finditer(text):
                window = text[max(0, m.start() - 160): m.end() + 60]
                if not ADOPT_RE.search(window):
                    continue
                try:
                    iso = _dt.datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%B %d %Y").date().isoformat()
                except ValueError:
                    continue
                key = (iso, pno)
                if key in seen:
                    continue
                seen.add(key)
                out.append({"date": iso, "page": pno, "text": window.strip()[:260]})
    return out


def horizons(qrows: list[dict], stmts: list[dict]) -> list[list[int]]:
    seen = set()
    for r in qrows:
        if r.get("period"):
            seen.add(tuple(r["period"]))
    for s in stmts:
        for m in PERIOD_RE.finditer(s["text"]):
            a, b = int(m.group(1)), int(m.group(2))
            if 1990 <= a < b <= 2100 and b - a >= 10:
                seen.add((a, b))
    return sorted([list(p) for p in seen])


def scope_of(file: str) -> str | None:
    m = re.match(r"GMA\d+_DFCExpRep_(.+?)_2021", file)
    return None if not m else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m.group(1)).replace("-", " ")


def parse_document(file: str, info: dict, counties: list[str], vocab: list[str]) -> dict:
    with open(os.path.join(RAW_DIR, info["text"]), encoding="utf-8", errors="replace") as fh:
        pages = pages_of(fh.read())
    q = quantified(pages, counties, vocab)
    st = statements(pages)
    doc = {"file": file, "url": info["url"], "gma": info["gma"], "kind": info["kind"], "label": info.get("label"), "scope": scope_of(file),
           "bytes": info["bytes"], "sha256": info["sha256"], "last_modified": info.get("last_modified"), "pages": info.get("pages") or len(pages),
           "fetched": info.get("fetched"), "captions": captions(pages), "statements": st, "quantified": q, "dates": dates(pages),
           "horizons": horizons(q, st), "aquifers": _aquifer_hits(" ".join(pages), vocab)}
    doc["counties_named"] = sorted({c for r in q for c in r["counties"]})
    return doc


def build(out_path: str = OUT_PATH) -> dict:
    with open(MANIFEST, encoding="utf-8") as fh:
        man = json.load(fh)
    counties, vocab = _county_names(), _aquifer_vocab()
    docs = [parse_document(f, info, counties, vocab) for f, info in sorted(man["documents"].items(), key=lambda kv: (kv[1]["gma"] or 0, kv[0]))]
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "page": man.get("page"), "documents": len(docs),
            "listed_not_fetched": [d for d in man.get("listed", []) if d.get("skipped")],
            "by_kind": {k: sum(1 for d in docs if d["kind"] == k) for k in sorted({d["kind"] for d in docs})},
            "gmas": sorted({d["gma"] for d in docs if d["gma"]}), "statements": sum(len(d["statements"]) for d in docs),
            "quantified": sum(len(d["quantified"]) for d in docs), "tables": sum(len(d["captions"]) for d in docs),
            "dates": sum(len(d["dates"]) for d in docs),
            "note": ("TWDB's 2021 joint-planning explanatory reports, resolutions, non-relevant-aquifer documentation and technical memos, read from "
                     "text with page numbers. Statements are verbatim paragraphs; quantified rows are lines that state feet of drawdown or a percent "
                     "of storage with the counties and aquifers the same line names; dates are those named beside an adoption word. A report "
                     "describes the planning behind a DFC: model results and planning targets for a management area, never a measurement at a "
                     "parcel, a permit or a limit on a well. Read at render time by the desired_future_conditions line through dfcreports.py.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "documents": docs}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


if __name__ == "__main__":
    m = build()
    print(json.dumps({k: v for k, v in m.items() if k not in ("note", "listed_not_fetched")}))
