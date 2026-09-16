"""The register of Texas's published groundwater availability models — every
GAM the TWDB distributes, what it publishes for each one, and how big each
file is.

Source: the TWDB's own GAM Downloads page. Its table gives, per model, the
model files, geodatabases, model grid, reports and other data, and annotates
almost every link with the size compressed and uncompressed. That size is why
this register exists as well as the links: the published evidence for Texas
groundwater modelling runs to hundreds of gigabytes, and knowing which
artifact is 5 MB and which is 15 GB is what makes an acquisition plan real
instead of aspirational.

Joined to data/overlays/gam_boundaries.geojson on TWDB's own model code
(`ebfz_b`, `glfc_n`, …), which is the code in both the boundary layer's
GAM_CODE field and the model page's URL path. Codes, not names.

What a model is, and is not
---------------------------
TWDB attaches a disclaimer to this page and it is reproduced verbatim in the
store, because it is the single most important thing a reader of model output
needs: the modelling data "were developed for regional scale use only, and
should not be used for local scale or individual site locations."

So nothing here becomes a parcel's yield, a drilling depth, a water level or a
supply. A model is an interpretation calibrated to observations over a region;
its cells are square miles, not tracts. This register says which model covers
a place, what its published evidence is and where to get it. Reading a number
out of that evidence for one tract is a different act, and not one this file
authorises.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio                                                      # noqa: E402

OUT = os.path.join(ROOT, "data", "water", "gam_models.json")
BOUNDARIES = os.path.join(ROOT, "data", "overlays", "gam_boundaries.geojson")
PAGE = "https://www.twdb.texas.gov/groundwater/models/download.asp"
INDEX = "https://www.twdb.texas.gov/groundwater/models/gam/index.asp"
VERSION = "gam-models-1"
COLUMNS = ("model_files", "geodatabase", "model_grid", "report", "other_data")
UNITS = {"KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4}


def _text(frag: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", frag))).strip()


def _bytes(note: str, which: str) -> int | None:
    """`63MB zipped, 354MB unzipped` → the one asked for, in bytes.

    Sizes stay as the source states them. Where TWDB gives a number this
    reports it; where TWDB gives none the field is null, never a guess from
    the other one — the ratio between the two varies from under 2 to over
    3,000 across this table and is not a constant to interpolate with.
    """
    for n, u, w in re.findall(r"([\d.]+)\s*(KB|MB|GB|TB)\s*(zipped|unzipped)", note or "", re.I):
        if w.lower() == which:
            return int(float(n) * UNITS[u.upper()])
    return None


def _note(raw: str) -> str:
    """The parenthetical minus the sizes — usually a `last updated` date."""
    s = re.sub(r"[\d.]+\s*(?:KB|MB|GB|TB)\s*(?:zipped|unzipped)", "", raw or "", flags=re.I)
    return re.sub(r"^[\s,;:]+|[\s,;:]+$", "", re.sub(r"\s*[,;]\s*", "; ", re.sub(r"\s+", " ", s)))


def _code(url: str) -> str:
    m = re.search(r"/groundwater/models/gam/([a-z0-9_]+)/", url or "", re.I)
    return m.group(1).lower() if m else ""


def parse(text: str) -> tuple[list[dict], dict]:
    tb = re.search(r"<tbody>(.*?)</tbody>", text, re.S)
    if not tb:
        raise RuntimeError("the download table's body was not found — the page's markup has moved")
    models = []
    for row in re.findall(r"<tr>(.*?)</tr>", tb.group(1), re.S):
        tds = re.findall(r"<td>(.*?)</td>", row, re.S)
        if len(tds) < 2:
            continue
        page = re.search(r'href="([^"]+)"', tds[0])
        name = _text(tds[0])
        arts = []
        for col, cell in zip(COLUMNS, tds[1:]):
            for m in re.finditer(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>\s*(?:<i>\((.*?)\)</i>)?', cell, re.S):
                url, label, raw = m.group(1), _text(m.group(2)), _text(m.group(3) or "")
                if not url or url.startswith("mailto:"):
                    continue
                arts.append({"column": col, "label": label,
                             "url": url if url.startswith("http") else "https://www.twdb.texas.gov" + url,
                             "format": (os.path.splitext(url.split("?")[0])[1] or "").lstrip(".").lower(),
                             "zipped_bytes": _bytes(raw, "zipped"),
                             "unzipped_bytes": _bytes(raw, "unzipped"),
                             "size_as_published": raw, "note": _note(raw)})
        models.append({"name": name, "model_code": _code(page.group(1) if page else ""),
                       "page": ("https://www.twdb.texas.gov" + page.group(1)) if page and page.group(1).startswith("/")
                               else (page.group(1) if page else ""),
                       "artifacts": arts})
    notes = {}
    for m in re.finditer(r'<p class="(warning|informed)">(.*?)</p>', text, re.S):
        t = _text(m.group(2))
        if t:
            notes.setdefault(m.group(1), []).append(t)
    return models, notes


def _boundaries() -> dict:
    if not os.path.exists(BOUNDARIES):
        return {}
    with open(BOUNDARIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    out = {}
    for f in feats:
        p = f["properties"]
        c = str(p.get("GAM_CODE") or "").lower()
        if c:
            out[c] = {"boundary_code": c, "boundary_name": p.get("GAM_NAME"), "twdb_page": p.get("TWDB_URL"),
                      "page_code": _code(p.get("TWDB_URL") or ""),
                      "scene": p.get("GAM_URL"), "summary": (p.get("INFO") or "").strip()}
    return out


def build(out_path: str = OUT) -> dict:
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "acre-ai water research (python-requests)"
    r = s.get(PAGE, timeout=90)
    r.raise_for_status()
    models, notes = parse(r.text)
    if len(models) < 20:
        raise RuntimeError(f"only {len(models)} models parsed — the page's markup has moved")

    # The boundary layer is joined to the download table on TWDB's own model
    # code. Where the layer's code is not itself a row (it writes the
    # Carrizo-Wilcox segments as `qcsp_c_czwx` where the table writes
    # `czwx_c`), the layer's own TWDB_URL field names the model page, and the
    # code in that URL is the table's code. That is TWDB stating the link, not
    # a resemblance between two strings, and the rule that matched is recorded
    # so a reader can check it. Nothing is joined on a name.
    bounds = _boundaries()
    by_code = {m["model_code"]: m for m in models if m["model_code"]}
    matched = {}
    for c, b in bounds.items():
        m = by_code.get(c)
        rule = "the boundary layer's GAM_CODE is the model page's own code"
        if m is None and b["page_code"]:
            m = by_code.get(b["page_code"])
            rule = ("the boundary layer's own TWDB_URL points at this model's page "
                    f"(/gam/{b['page_code']}/)")
        if m is not None:
            matched[c] = (m, rule)
    for m in models:
        m["boundaries"] = [dict(b, matched_by=rule) for c, (mm, rule) in matched.items()
                           for b in [bounds[c]] if mm is m]
    unmatched = [dict(bounds[c], reason="TWDB's download page has no row for this model page")
                 for c in sorted(set(bounds) - set(matched))]
    mapped = {m["model_code"] for mm, _ in matched.values() for m in [mm]}

    arts = [a for m in models for a in m["artifacts"]]
    sized = [a for a in arts if a["zipped_bytes"]]
    # An archive cannot uncompress to less than it compresses to, so where the
    # page says it does, the page is wrong. Both figures are kept exactly as
    # published and the pair is flagged: silently swapping them would invent a
    # fact, and silently dropping one would hide that TWDB's own table
    # disagrees with itself here.
    impossible = [{"model": m["name"], "label": a["label"], "url": a["url"],
                   "size_as_published": a["size_as_published"],
                   "why": "the stated uncompressed size is smaller than the stated compressed size"}
                  for m in models for a in m["artifacts"]
                  if a["zipped_bytes"] and a["unzipped_bytes"] and a["unzipped_bytes"] < a["zipped_bytes"]]
    by_col = {c: sum(1 for a in arts if a["column"] == c) for c in COLUMNS}
    meta = {
        "version": VERSION, "built": _dt.date.today().isoformat(),
        "source": "Texas Water Development Board — GAM Downloads",
        "source_url": PAGE, "model_index": INDEX,
        "models": len(models), "artifacts": len(arts), "artifacts_with_a_published_size": len(sized),
        "artifacts_by_column": by_col,
        "total_zipped_bytes": sum(a["zipped_bytes"] or 0 for a in arts),
        "total_unzipped_bytes": sum(a["unzipped_bytes"] or 0 for a in arts),
        "smallest_zipped_bytes": min((a["zipped_bytes"] for a in sized), default=None),
        "largest_zipped_bytes": max((a["zipped_bytes"] for a in sized), default=None),
        "boundary_layer": "data/overlays/gam_boundaries.geojson",
        "boundary_polygons": len(bounds),
        "boundary_polygons_joined": len(matched),
        "models_with_a_mapped_boundary": len(mapped),
        "boundaries_with_no_download_row": unmatched,
        "join": ("TWDB's own model code: the boundary layer's GAM_CODE where the download table has that row, else "
                 "the code in the URL the boundary layer itself gives for that model. Each joined boundary records "
                 "which of the two rules matched. No model is joined to a boundary by name or by resemblance, and "
                 "where neither rule matches the boundary is listed unjoined rather than guessed at."),
        "twdb_notes": notes,
        "scale_disclaimer": ("TWDB, on this page: \"All groundwater availability modeling data were developed for "
                             "regional scale use only, and should not be used for local scale or individual site "
                             "locations.\" Quoted because it governs every number any of these files contains."),
        "sizes_that_cannot_both_be_right": impossible,
        "sizes_note": ("as TWDB publishes them, compressed and uncompressed, converted to bytes at 1024. Where TWDB "
                       "states only one the other is null: the ratio between them runs from under 2 to over 3,000 "
                       "across this table and is not something to interpolate. Two rows state an uncompressed size smaller than the "
                       "compressed one, which no archive does; both figures are kept as published and the pair is listed "
                       "under sizes_that_cannot_both_be_right rather than repaired."),
        "note": ("A register of published model evidence and where to get it. It holds no model output — no head, no "
                 "drawdown, no hydraulic property, no aquifer top or bottom. Reading those out of the files listed "
                 "here is separate work, and a regional model's cell is not a tract."),
    }
    storeio.write_json(out_path, {"meta": meta, "models": models}, indent=1, sort_keys=True)
    gb = 1024 ** 3
    print(f"→ {out_path}: {len(models)} models, {len(arts)} artifacts "
          f"({meta['total_zipped_bytes'] / gb:,.1f} GB compressed, {meta['total_unzipped_bytes'] / gb:,.1f} GB "
          f"uncompressed), {len(mapped)} joined to a mapped boundary")
    print(f"  boundary polygons joined: {len(matched)} of {len(bounds)}")
    for u in unmatched:
        print(f"    unjoined: {u['boundary_code']} ({u['boundary_name']}) — {u['reason']}")
    for b in impossible:
        print(f"    size disagrees with itself: {b['model'][:44]} {b['label']} — {b['size_as_published']}")
    return meta


def measure(out_path: str = OUT, pause: float = 0.3) -> dict:
    """Ask each artifact's host how big the file actually is, and record it.

    A HEAD request, never a download — this reads Content-Length and nothing
    else. The published size and the served size are kept in separate fields
    because they are different claims: one is what TWDB's page says, the other
    is what TWDB's bucket serves today. Where they disagree the register says
    so rather than picking a winner, and the disagreement is the finding.
    """
    import requests
    with open(out_path, encoding="utf-8") as fh:
        st = json.load(fh)
    s = requests.Session()
    s.headers["User-Agent"] = "acre-ai water research (python-requests)"
    import time
    ok = failed = 0
    for m in st["models"]:
        for a in m["artifacts"]:
            try:
                r = s.head(a["url"], timeout=60, allow_redirects=True)
                n = int(r.headers.get("Content-Length") or 0)
                if r.status_code == 200 and n:
                    a["server_bytes"] = n
                    a["server_checked"] = _dt.date.today().isoformat()
                    ok += 1
                else:
                    a["server_error"] = f"HTTP {r.status_code}" + ("" if n else ", no Content-Length")
                    failed += 1
            except Exception as exc:                                # noqa: BLE001
                a["server_error"] = f"{type(exc).__name__}: {str(exc)[:80]}"
                failed += 1
            time.sleep(pause)
    arts = [a for m in st["models"] for a in m["artifacts"]]
    seen = [a for a in arts if a.get("server_bytes")]
    off = [{"model": m["name"], "label": a["label"], "url": a["url"],
            "size_as_published": a["size_as_published"],
            "published_zipped_bytes": a["zipped_bytes"], "server_bytes": a["server_bytes"],
            "ratio": round(a["server_bytes"] / a["zipped_bytes"], 2)}
           for m in st["models"] for a in m["artifacts"]
           if a.get("server_bytes") and a["zipped_bytes"]
           and not (0.9 <= a["server_bytes"] / a["zipped_bytes"] <= 1.1)]
    st["meta"]["server_sizes"] = {
        "checked": _dt.date.today().isoformat(), "method": "HTTP HEAD, Content-Length only — nothing downloaded",
        "measured": ok, "unreachable": failed,
        "total_server_bytes": sum(a["server_bytes"] for a in seen),
        "published_size_disagrees_by_more_than_a_tenth": off,
        "note": ("the served size is what a download actually costs; the published size is what TWDB's page claims. "
                 "Both are kept. Where they disagree neither is corrected — a page that misstates its own file is a "
                 "fact about the source, and the register's job is to record it.")}
    storeio.write_json(out_path, st, indent=1, sort_keys=True)
    gb = 1024 ** 3
    print(f"→ measured {ok} artifacts ({sum(a['server_bytes'] for a in seen) / gb:,.1f} GB as served), "
          f"{failed} unreachable, {len(off)} where the page's size is out by more than a tenth")
    for o in off[:10]:
        print(f"    {o['model'][:40]:42} {o['label'][:16]:18} page {o['size_as_published'][:28]:30} "
              f"server {o['server_bytes'] / 1048576:,.1f} MB ({o['ratio']}x)")
    return st["meta"]["server_sizes"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--measure", action="store_true",
                    help="HEAD every artifact and record the size its host actually serves (no downloads)")
    ap.add_argument("--pause", type=float, default=0.3)
    a = ap.parse_args(argv)
    if a.build:
        build()
    if a.measure:
        measure(pause=a.pause)
    if not (a.build or a.measure):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
