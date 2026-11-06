#!/usr/bin/env python3
"""
build_flood_plan_projects — the flood mitigation projects, evaluations and strategies Texas's fifteen regional flood
planning groups put in their amended 2023 regional flood plans, per county, from TWDB's compiled list:

    python3 platform/bulk/build_flood_plan_projects.py [--raw DIR]

    data/water/flood_plan_projects.json   {"meta": …, "fmp_columns": […], "counties": {county FIPS: {"fmp": [[…], …],
                                           "fme": [count, cost], "fms": [count, cost]}}, "regional": {…}}

WHAT IS COUNTED. TWDB's spreadsheet (FMX_Amended_postRFI_2024_02_02.xlsx, in the zip on its flood planning data page)
holds every flood mitigation project (FMP), flood management evaluation (FME) and flood management strategy (FMS) the
regional groups submitted in the amended 2023 plans, after TWDB's requests for information. A project row keeps its id,
name, type, estimated cost, whether funding is identified, and how many counties it names. Evaluations and strategies
are counted with their cost. A project is a plan's recommendation, not a funded or a built work; the plan says what it
would cost and what it would protect.

WHERE A ROW IS. Each row names its counties in one text field. The builder splits it on commas, drops a trailing
"County" and Excel's carriage-return code, matches names without regard to case, reads "De Witt" as DeWitt, and splits a
space-joined pair whose parts are both counties ("Taylor Terry"). A row naming its whole region ("All", "All of Region
14") is counted for the region, not a county. A row whose county field names no county ("Greenville", a city) is
counted in the meta and placed nowhere.

The spreadsheet's watershed codes are not read: Excel turned the multi-code cells into floating-point numbers.

Public (TWDB). The file's date, the read time and the counts go in the meta.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import ssl
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import retry  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "flood_plan_projects.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
URL = "https://www.twdb.texas.gov/flood/planning/doc/FMX_Amended_postRFI_2024_02_02.zip"
SHEET_FILE = "FMX_Amended_postRFI_2024_02_02.xlsx"
FMP_COLUMNS = ["id", "name", "type", "cost", "funded", "counties_named"]
ALIASES = {"de witt": "DeWitt"}
REGIONWIDE = re.compile(r"^all(\s+of\s+region\s+\d+)?$", re.I)
_CA = "/root/.ccr/ca-bundle.crt"


def _get(url: str) -> tuple[bytes, str | None]:
    def once():
        ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
        req = urllib.request.Request(url, headers={"User-Agent": "acre-ai-water-data/1.0"})
        with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
            body = r.read()
            n = r.headers.get("Content-Length")
            if n is not None and int(n) != len(body):
                raise ValueError(f"{url}: {len(body):,} bytes against a stated {int(n):,}")
            return body, r.headers.get("Last-Modified")
    return retry(once, url)


def county_names(path: str | None = None) -> dict[str, str]:
    """lower-case county name -> FIPS for every Texas county."""
    with open(path or COUNTIES, encoding="utf-8") as fh:
        return {f["properties"]["name"].lower(): f["properties"]["fips"] for f in json.load(fh)["features"]}


def place(field, names: dict[str, str]) -> tuple[list[str], str]:
    """A row's county field -> (county FIPS codes, how): 'county', 'region' or 'none'."""
    s = str(field or "").replace("_x000D_", " ").strip()
    if not s or s in ("-", "<Null>"):
        return [], "none"
    if REGIONWIDE.match(s):
        return [], "region"
    out: list[str] = []
    for part in s.split(","):
        p = re.sub(r"\s+county$", "", " ".join(part.split()), flags=re.I).strip().lower()
        if not p:
            continue
        p = ALIASES.get(p, p).lower()
        if p in names:
            out.append(names[p])
            continue
        words = p.split()
        if len(words) > 1 and all(w in names for w in words):
            out.extend(names[w] for w in words)
    return sorted(set(out)), ("county" if out else "none")


def _num(v):
    try:
        return None if v in (None, "", "<Null>") else float(v)
    except (TypeError, ValueError):
        return None


def _sheet(wb, name: str) -> list[dict]:
    it = wb[name].iter_rows(values_only=True)
    hdr = [str(h).replace(" *", "").strip() for h in next(it)]
    return [dict(zip(hdr, r)) for r in it if any(v is not None for v in r)]


def tally(fmp: list[dict], fme: list[dict], fms: list[dict], names: dict[str, str]) -> tuple[dict, dict, dict]:
    counties: dict[str, dict] = {}
    regional: dict[str, dict] = {}
    unplaced: dict[str, list] = {"fmp": [], "fme": [], "fms": []}
    def slot(f):
        return counties.setdefault(f, {"fmp": [], "fme": [0, 0.0], "fms": [0, 0.0]})
    seen: set = set()
    for r in fmp:
        if r.get("FMP_ID") in seen:
            raise RuntimeError(f"project {r.get('FMP_ID')} appears twice in TWDB's list; nothing is written")
        seen.add(r.get("FMP_ID"))
        fips, how = place(r.get("COUNTY"), names)
        row = [str(r.get("FMP_ID")), str(r.get("FMP_NAME") or "").strip() or None, r.get("FMP_TYPE") or None,
               _num(r.get("FMP_COST")), str(r.get("FUND") or "").strip().lower() == "yes", len(fips) or None]
        for f in fips:
            slot(f)["fmp"].append(row)
        if how == "region":
            regional.setdefault(str(r.get("RFPG_NUM")), {"fmp": 0, "fme": 0, "fms": 0})["fmp"] += 1
        elif how == "none":
            unplaced["fmp"].append([row[0], str(r.get("COUNTY"))])
    for kind, rows_, idf, costf in (("fme", fme, "FME_ID", "FME_COST"), ("fms", fms, "FMS_ID", "FMS_COST")):
        for r in rows_:
            fips, how = place(r.get("COUNTY"), names)
            for f in fips:
                s = slot(f)[kind]
                s[0] += 1
                s[1] += _num(r.get(costf)) or 0.0
            if how == "region":
                regional.setdefault(str(r.get("RFPG_NUM")), {"fmp": 0, "fme": 0, "fms": 0})[kind] += 1
            elif how == "none":
                unplaced[kind].append([str(r.get(idf)), str(r.get("COUNTY"))])
    for v in counties.values():
        v["fmp"].sort(key=lambda p: -(p[3] or 0))
        for k in ("fme", "fms"):
            v[k][1] = round(v[k][1], 2)
    return dict(sorted(counties.items())), dict(sorted(regional.items())), unplaced


def build(raw: str | None = None, out_path: str = OUT) -> dict:
    import openpyxl                                     # only this builder needs it, run by hand
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cache = os.path.join(raw, os.path.basename(URL)) if raw else None
    if cache and os.path.exists(cache):
        with open(cache, "rb") as fh:
            body, modified = fh.read(), None
    else:
        body, modified = _get(URL)
        if cache:
            os.makedirs(raw or ".", exist_ok=True)
            with open(cache + ".tmp", "wb") as fh:
                fh.write(body)
            os.replace(cache + ".tmp", cache)
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        wb = openpyxl.load_workbook(io.BytesIO(z.read(SHEET_FILE)), read_only=True, data_only=True)
    fmp, fme, fms = _sheet(wb, "FMP"), _sheet(wb, "FME"), _sheet(wb, "FMS")
    if len(fmp) < 500 or len(fme) < 2_500 or len(fms) < 700:
        raise RuntimeError(f"TWDB's list holds {len(fmp)} projects, {len(fme)} evaluations and {len(fms)} strategies, "
                           "fewer than in the 2023 plans (615, 3,097, 897); nothing is written")
    names = county_names()
    counties, regional, unplaced = tally(fmp, fme, fms, names)
    meta = {
        "source": "TWDB — Flood Management Evaluations, Flood Mitigation Projects and Flood Management Strategies in the "
                  "amended 2023 regional flood plans, after TWDB's requests for information (compiled list)",
        "url": URL,
        "file_last_modified": modified,
        "file_bytes": len(body),
        "file_sha256": hashlib.sha256(body).hexdigest(),
        "retrieved": read_at[:10],
        "read_at": read_at,
        "counts": {"fmp": len(fmp), "fme": len(fme), "fms": len(fms), "counties": len(counties),
                   "fmp_cost": round(sum(_num(r.get("FMP_COST")) or 0 for r in fmp), 2),
                   "fmp_funded": sum(1 for r in fmp if str(r.get("FUND") or "").strip().lower() == "yes"),
                   "regionwide": regional, "unplaced": {k: len(v) for k, v in unplaced.items()}},
        "unplaced": unplaced,
        "notes": [
            "A project is a regional plan's recommendation with its estimated cost, not a funded or built work.",
            "A project naming several counties is listed under each; its counties_named says how many.",
            "The spreadsheet's watershed codes are not read: Excel turned the multi-code cells into numbers.",
        ],
    }
    doc = {"meta": meta, "fmp_columns": FMP_COLUMNS, "counties": counties}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", help="cache directory for TWDB's zip (read from it when it is there)")
    a = ap.parse_args(argv)
    m = build(a.raw)
    c = m["counts"]
    print(f"{c['fmp']:,} projects (${c['fmp_cost'] / 1e9:,.2f}B, {c['fmp_funded']} with funding identified), {c['fme']:,} "
          f"evaluations and {c['fms']:,} strategies in {c['counties']} counties; unplaced {c['unplaced']} -> "
          f"{os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
