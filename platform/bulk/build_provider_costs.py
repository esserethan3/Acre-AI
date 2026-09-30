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
SOURCE_CHANGED so a person re-reads it. Nothing here is OCR: every source
has a text layer, and a scan would fail the check rather than pass it.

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

VERSION = "provider-costs-1"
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
    else:
        text = html_to_text(raw.decode("utf-8", "replace"))
    return norm(text), sha, None


def verify(figures: list[dict], texts: dict) -> list[dict]:
    out = []
    for f in figures:
        r = dict(f)
        t = texts.get(f["source"])
        q = norm(f.get("quote") or "")
        if t is None:
            r["status"] = "SOURCE_UNAVAILABLE"
        elif not q or q not in t:
            r["status"] = "NOT_FOUND_IN_SOURCE"
        elif str(f["amount"]) not in q:
            r["status"] = "AMOUNT_NOT_IN_QUOTE"
        else:
            r["status"] = "VERIFIED"
        out.append(r)
    return out


def build(do_download: bool = True, yaml_in: str = YAML_IN, out_path: str = OUT) -> dict:
    import yaml
    with open(yaml_in, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    texts, source_status = {}, {}
    for key, src in (doc.get("sources") or {}).items():
        text, sha, problem = source_text(key, src, do_download)
        if text is not None:
            texts[key] = text
        source_status[key] = {"read": problem is None, "problem": problem, "sha256_read": sha, "sha256_recorded": src.get("sha256"),
                              "changed_since_recorded": bool(sha and src.get("sha256") and sha != src["sha256"]), "chars": len(text or "")}
    figs = verify(doc.get("figures") or [], texts)
    by_status = {}
    for f in figs:
        by_status[f["status"]] = by_status.get(f["status"], 0) + 1
    providers = {}
    for pk, p in (doc.get("providers") or {}).items():
        mine = [f for f in figs if f["provider"] == pk]
        providers[pk] = dict(p, figures=mine, verified=sum(1 for f in mine if f["status"] == "VERIFIED"), total=len(mine),
                             sources_changed=[s for s in p.get("sources") or [] if source_status.get(s, {}).get("changed_since_recorded")])
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "providers": len(providers), "figures": len(figs), "by_status": by_status,
            "sources": source_status, "not_published": doc.get("not_published") or [], "utilities_not_yet_read": doc.get("utilities_not_yet_read") or [],
            "check": "each figure's quote must be in its source's normalised text and its amount in the quote; only VERIFIED figures are rendered",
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
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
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
