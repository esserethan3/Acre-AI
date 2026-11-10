#!/usr/bin/env python3
"""Documented utility and district charges → data/water/provider_costs.json,
every figure re-checked against the page or PDF it was read from.

What. data/water/provider_costs.yaml is a curated table of the charges a
provider publishes — SAWS's service availability and volume charges by
customer class, meter size and city-limits side, its water supply fee and
pass-throughs, its impact fees per EDU and per meter size by elevation and
sewershed, its service-line estimates and pro-rata charges; the pilot
groundwater districts' production, application, export and transport fees;
the Edwards Aquifer Authority's aquifer management fee. Each figure carries
the sentence or table row it was read from (its `quote`), the source it
came from, the class, meter, tier, location and effective date the source
states, and the unit as the source gives it.

THE CHECK. A price copied wrong is a wrong price under a utility's name.
So this builder fetches every source (or reads the cached copy under
data/water/raw/provider_costs/), converts it to text the same way for HTML
and PDF, normalises whitespace, table pipes, dotted leaders and hyphenated
line breaks — nothing else — and requires that each figure's quote is in
that text and that the figure's amount is in its quote. A figure that fails
is written with status NOT_FOUND_IN_SOURCE and the consumer never prints
it; a source whose sha256 differs from the one recorded is flagged
SOURCE_CHANGED so a person re-reads it.

SCANS. A text layer is not proof of a born-digital document: the PUC's
Interchange runs every filing through a recognition engine, so a stamped
tariff has text that is OCR, and OCR misreads prices ("$19080.00" for
$1,080.00 on SJWTX's Kendall West page). A PDF page carrying a full-page
image with invisible text over it is an OCR page. A figure whose quote is
found only on OCR pages is OCR_ONLY_UNCONFIRMED and never prints. A figure
read from the rendered page instead carries a `visual_check` (the PDF page,
the tariff page, how it was read and when); it is VERIFIED_VISUAL only while
the file's sha256 still equals the one recorded when it was read — a
changed file sends it back to SOURCE_CHANGED_RECHECK — and the builder
records whether the OCR layer happens to agree. A reading is tied to the
exact file it was made from, not to a URL.

IDENTITY. A provider whose identifiers come from a registry carries
`identifier_evidence`: the registry page, cached like any source, and the
row that states the relation. The row is re-found at rebuild; if it is not,
the identifiers are withdrawn and the provider joins nothing.

What it is not. A tariff is what the provider charges a customer it has
agreed to serve; an impact fee is what it charges on a recorded plat; a
service-line estimate is a time-and-materials figure. None of them is a
will-serve, a capacity, or the cost of extending a main to a tract — the
Utility Service Regulations put that on a Utility Service Agreement and a
pro-rata schedule, and the line says so. A district's production fee is
the price of permitted water, not of a permit.

Usage:
  python3 platform/bulk/build_provider_costs.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html as _html
import json
import os
import re
import sys
import urllib.request

VERSION = "provider-costs-2"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
YAML_IN = os.path.join(ROOT, "data", "water", "provider_costs.yaml")
OUT = os.path.join(ROOT, "data", "water", "provider_costs.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "provider_costs")
UA = "Mozilla/5.0 (ACRE AI; documented water charges)"


def html_to_text(s: str) -> str:
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"</(tr|p|h[1-6]|li|div)>", "\n", s, flags=re.I)
    s = re.sub(r"</t[dh]>", " | ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = _html.unescape(s)
    return "\n".join(" ".join(l.split()) for l in s.splitlines() if l.strip())


def pdf_to_text(path: str) -> str:
    try:
        import pymupdf                                      # type: ignore
    except ImportError:
        import fitz as pymupdf                              # type: ignore
    with pymupdf.open(path) as d:
        return "\n".join(p.get_text() for p in d)


def pdf_pages(path: str) -> list[tuple[str, bool]]:
    """[(normalised page text, page is OCR)] — OCR meaning a full-page image
    with invisible (render mode 3) text over it, the shape a recognition
    engine leaves; a born-digital page with a logo or a photograph is not."""
    try:
        import pymupdf                                      # type: ignore
    except ImportError:
        import fitz as pymupdf                              # type: ignore
    out = []
    with pymupdf.open(path) as d:
        for p in d:
            r = p.rect
            big = any((b["bbox"][2] - b["bbox"][0]) * (b["bbox"][3] - b["bbox"][1]) > 0.8 * r.width * r.height for b in p.get_image_info())
            ocr = False
            if big:
                tr = p.get_texttrace()
                inv = sum(len(t["chars"]) for t in tr if t.get("type") == 3)
                vis = sum(len(t["chars"]) for t in tr if t.get("type") != 3)
                ocr = inv > 0 and inv >= vis
            out.append((norm(p.get_text()), ocr))
    return out


def municode_text(raw: bytes) -> str:
    """Municode's CodesContent API answer: each section's HTML, in order."""
    doc = json.loads(raw.decode("utf-8", "replace"))
    parts = []
    for d in doc.get("Docs") or []:
        parts.append(str(d.get("Title") or ""))
        parts.append(html_to_text(str(d.get("Content") or "")))
    return "\n".join(parts)


def norm(t: str) -> str:
    """Whitespace, table pipes, zero-width characters, dotted leaders and
    hyphenated line breaks normalised; every character of every figure kept."""
    t = re.sub(r"[​﻿­]", "", t.replace("|", " "))
    t = re.sub(r"[.…]{3,}", " … ", t)
    t = " ".join(t.split())
    return re.sub(r"(\w)- (\w)", r"\1-\2", t)


def source_text(key: str, src: dict, do_download: bool) -> tuple[str | None, str | None, str | None]:
    """(normalised text, sha256 of the file read, problem) for one source."""
    path = os.path.join(RAW, f"{key}.{src['kind']}")
    if not os.path.exists(path):
        if not do_download:
            return None, None, "not cached and --no-download"
        try:
            req = urllib.request.Request(src["url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
        except Exception as exc:                            # noqa: BLE001
            return None, None, f"fetch failed: {exc}"
        os.makedirs(RAW, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
    with open(path, "rb") as fh:
        raw = fh.read()
    sha = hashlib.sha256(raw).hexdigest()
    if src["kind"] == "pdf":
        text = pdf_to_text(path)
    elif src["kind"] == "municode":
        text = municode_text(raw)
    else:
        text = html_to_text(raw.decode("utf-8", "replace"))
    return norm(text), sha, None


RENDERABLE = ("VERIFIED", "VERIFIED_VISUAL")


def verify(figures: list[dict], texts: dict, pages: dict | None = None, shas: dict | None = None) -> list[dict]:
    """Each figure's status. `pages` is {source: [(page text, is OCR)]} for
    PDFs and `shas` {source: (sha256 read, sha256 recorded)}; without them
    (an HTML source, or a caller that has only text) the text check alone
    applies, as it always has."""
    pages, shas = pages or {}, shas or {}
    out = []
    for f in figures:
        r = dict(f)
        t = texts.get(f["source"])
        q = norm(f.get("quote") or "")
        vc = f.get("visual_check")
        pg = pages.get(f["source"])
        if t is None:
            r["status"] = "SOURCE_UNAVAILABLE"
        elif vc:
            read, recorded = shas.get(f["source"], (None, None))
            n = int(vc.get("pdf_page") or 0)
            if not (read and recorded and read == recorded):
                r["status"] = "SOURCE_CHANGED_RECHECK"
            elif pg is not None and not (1 <= n <= len(pg)):
                r["status"] = "VISUAL_CHECK_PAGE_MISSING"
            elif not q or str(f["amount"]) not in q:
                r["status"] = "AMOUNT_NOT_IN_QUOTE"
            else:
                r["status"] = "VERIFIED_VISUAL"
                if pg is not None:
                    r["ocr_text_agrees"] = q in pg[n - 1][0]
                    r["page_is_ocr"] = pg[n - 1][1]
        elif not q or q not in t:
            r["status"] = "NOT_FOUND_IN_SOURCE"
        elif str(f["amount"]) not in q:
            r["status"] = "AMOUNT_NOT_IN_QUOTE"
        elif pg is not None and not any(q in txt and not ocr for txt, ocr in pg) and any(q in txt for txt, _ in pg):
            r["status"] = "OCR_ONLY_UNCONFIRMED"
        else:
            r["status"] = "VERIFIED"
        out.append(r)
    return out


def check_identity(p: dict, texts: dict) -> dict:
    """A provider's identifiers with their registry evidence re-found, or
    withdrawn. Providers without `identifier_evidence` keep the basis their
    curator wrote (the earlier convention) and say so."""
    ev = p.get("identifier_evidence") or []
    if not ev:
        return dict(p, identifiers_checked="curator's stated basis (no registry row cached)")
    found = [dict(e, found=bool(texts.get(e["source"]) and norm(e["quote"]) in texts[e["source"]])) for e in ev]
    if all(e["found"] for e in found):
        return dict(p, identifier_evidence=found, identifiers_checked="registry row re-found at rebuild")
    return dict(p, identifier_evidence=found, identifiers_withdrawn=p.get("identifiers") or {}, identifiers={},
                identifiers_checked="WITHDRAWN — a registry row was not re-found; the provider joins nothing")


def build(do_download: bool = True, yaml_in: str = YAML_IN, out_path: str = OUT) -> dict:
    import yaml
    with open(yaml_in, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    texts, source_status, pages, shas = {}, {}, {}, {}
    for key, src in (doc.get("sources") or {}).items():
        text, sha, problem = source_text(key, src, do_download)
        if text is not None:
            texts[key] = text
            shas[key] = (sha, src.get("sha256"))
            if src["kind"] == "pdf":
                pages[key] = pdf_pages(os.path.join(RAW, f"{key}.{src['kind']}"))
        source_status[key] = {"read": problem is None, "problem": problem, "sha256_read": sha, "sha256_recorded": src.get("sha256"),
                              "changed_since_recorded": bool(sha and src.get("sha256") and sha != src["sha256"]), "chars": len(text or ""),
                              "ocr_pages": sum(1 for _, o in pages.get(key, []) if o), "pages": len(pages.get(key, [])) or None}
    figs = verify(doc.get("figures") or [], texts, pages, shas)
    by_status = {}
    for f in figs:
        by_status[f["status"]] = by_status.get(f["status"], 0) + 1
    providers = {}
    for pk, p in (doc.get("providers") or {}).items():
        mine = [f for f in figs if f["provider"] == pk]
        p = check_identity(p, texts)
        providers[pk] = dict(p, figures=mine, verified=sum(1 for f in mine if f["status"] in RENDERABLE), total=len(mine),
                             sources_changed=[s for s in p.get("sources") or [] if source_status.get(s, {}).get("changed_since_recorded")])
    ids = lambda p: any((p.get("identifiers") or {}).get(k) for k in ("pwsids", "ccn_water", "ccn_sewer")) or bool(p.get("district_name"))
    counts = {"providers_with_curated_figures": sum(1 for p in providers.values() if p["total"]),
              "providers_with_renderable_figures": sum(1 for p in providers.values() if p["verified"]),
              "providers_with_identifiers": sum(1 for p in providers.values() if ids(p)),
              "providers_with_registry_checked_identifiers": sum(1 for p in providers.values() if p.get("identifiers_checked") == "registry row re-found at rebuild"),
              "providers_that_render": sum(1 for p in providers.values() if p["verified"] and ids(p)),
              "providers_withheld": sorted(k for k, p in providers.items() if p["verified"] and not ids(p))}
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "providers": len(providers), "figures": len(figs), "by_status": by_status, "counts": counts,
            "sources": source_status, "not_published": doc.get("not_published") or [], "utilities_not_yet_read": doc.get("utilities_not_yet_read") or [],
            "check": ("each figure's quote must be in its source's normalised text and its amount in the quote; a figure found only on an OCR page is not printed; "
                      "a figure read from a rendered scan (VERIFIED_VISUAL) holds only while the file's sha256 equals the one recorded at the reading; "
                      "only VERIFIED and VERIFIED_VISUAL figures are rendered"),
            "units_note": doc.get("units_note"),
            "note": ("Documented charges as the providers publish them, with effective dates and the class, meter, tier and side they apply to. A tariff is not a "
                     "will-serve, an impact fee is charged on a recorded plat, a service-line figure is an estimate, and no main-extension cost is here: the "
                     "Utility Service Agreement and pro-rata schedule set that. Read at render time by platform/etl/providercosts.py.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "providers": providers}, fh, indent=1, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"provider costs: {m['providers']} providers, {m['figures']} figures {m['by_status']} → {OUT}")
    for k, s in m["sources"].items():
        if not s["read"] or s["changed_since_recorded"]:
            print(f"  {k}: {'NOT READ — ' + str(s['problem']) if not s['read'] else 'SOURCE CHANGED since it was recorded — re-read it'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
