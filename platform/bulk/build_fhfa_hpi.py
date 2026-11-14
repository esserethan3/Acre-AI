#!/usr/bin/env python3
"""
build_fhfa_hpi — FHFA's annual House Price Indexes for Texas census tracts and
counties, read once from FHFA's own download files:

    python3 platform/bulk/build_fhfa_hpi.py [--raw DIR]

    data/market/fhfa_hpi_tx.json.gz
        {"meta": …, "tracts": {GEOID11: [[year, hpi, annual_change_pct], …]},
                    "counties": {GEOID5: {"name": …, "rows": [[year, hpi, annual_change_pct], …]}}}

WHAT THE INDEX IS. FHFA's all-transactions index for an area: cumulative
nominal appreciation estimated from repeat sales and refinance appraisals on
single-family homes whose mortgages Fannie Mae or Freddie Mac bought or
guaranteed. FHFA calls the tract and county series DEVELOPMENTAL and not
seasonally adjusted; `hpi` is on a base of 100 in the year the area's series
starts, so an index level is only comparable within its own series — the
changes between years are the content. It is an AREA index of conforming
single-family homes, never a value for this parcel, land, or commercial
property, and a tract's series can stop where sales thin out; the site line
says when it last has a value and falls back to the county's series, labelled
as the county's.

GEOGRAPHY. The tract file carries 2020 census tract GEOIDs (every Texas code in
it is a 2020 code; a 2010-vintage file would carry codes the 2020 split
retired), the same vintage as parcel.tract_geoid. FHFA publishes a tract series
for about half of Texas tracts; a tract without one is "no FHFA tract index",
never a zero. A missing year in the source (a blank, or "." in the county file)
stays missing.

Terms: FHFA public data (U.S. government work). Files, sizes and checksums in
the meta.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, io, json, os, ssl, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "market", "fhfa_hpi_tx.json.gz")
BASE = "https://www.fhfa.gov/hpi/download/annual/"
FILES = {"tracts": "hpi_at_tract.csv", "counties": "hpi_at_county.xlsx"}
PAGE = "https://www.fhfa.gov/data/hpi/datasets"
_CA = "/root/.ccr/ca-bundle.crt"


def _fetch(name: str, raw: str | None) -> bytes:
    if raw and os.path.exists(os.path.join(raw, name)):
        with open(os.path.join(raw, name), "rb") as fh:
            return fh.read()
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + name, headers={"User-Agent": "Mozilla/5.0 (acre-fhfa)"}), timeout=600, context=ctx) as r:
                return r.read()
        except OSError as e:
            last = e
    raise SystemExit(f"{name}: {last}")


def _f(v):
    try:
        return None if v in (None, "", ".") else float(v)
    except (TypeError, ValueError):
        return None


def build(raw: str | None) -> dict:
    blobs = {k: _fetch(v, raw) for k, v in FILES.items()}
    tracts: dict = {}
    for r in csv.DictReader(io.StringIO(blobs["tracts"].decode("utf-8", "replace"))):
        if r.get("state_abbr") != "TX":
            continue
        g = str(r["tract"]).strip().zfill(11)
        tracts.setdefault(g, []).append([int(r["year"]), _f(r.get("hpi")), _f(r.get("annual_change"))])
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(blobs["counties"]), read_only=True)
    ws = wb.worksheets[0]
    counties: dict = {}
    updated = None
    head = False
    for row in ws.iter_rows(values_only=True):
        if not head:
            s = str(row[0] or "")
            if s.startswith("Last updated"):
                updated = s.split(":", 1)[1].strip().rstrip(".")
            head = s == "State" and str(row[3] or "") == "Year"
            continue
        if str(row[0] or "").strip() != "TX":
            continue
        g = str(row[2]).strip().zfill(5)
        counties.setdefault(g, {"name": str(row[1]).strip(), "rows": []})["rows"].append(
            [int(row[3]), _f(row[5]), _f(row[4])])  # pyright: ignore[reportArgumentType]  (a cell is any value)
    for rows in list(tracts.values()) + [c["rows"] for c in counties.values()]:
        rows.sort()
    meta = {"source": "FHFA House Price Index — annual all-transactions indexes (developmental, not seasonally adjusted)",
            "page": PAGE, "files": {k: {"url": BASE + v, "bytes": len(blobs[k]), "sha256": hashlib.sha256(blobs[k]).hexdigest()} for k, v in FILES.items()},
            "county_file_updated": updated, "retrieved": date.today().isoformat(),
            "base": "hpi = 100 in the first year the area's series is recorded; compare years within one series only",
            "universe": "repeat sales and refinance appraisals of single-family homes with Fannie Mae / Freddie Mac mortgages",
            "geography": "2020 census tracts (11-digit GEOID) and counties (5-digit FIPS), Texas",
            "counts": {"tracts": len(tracts), "counties": len(counties),
                       "tract_years": [min(r[0][0] for r in tracts.values()), max(r[-1][0] for r in tracts.values())] if tracts else None},
            "missing": "a year without a value stays None; a tract without a series is 'no FHFA tract index', never zero",
            "meaning": "an area index of conforming single-family home prices — never a valuation of a parcel, land or commercial property",
            "terms": "FHFA public data (U.S. government work)"}
    return {"meta": meta, "tracts": tracts, "counties": counties}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", help="directory already holding the FHFA files")
    a = ap.parse_args()
    doc = build(a.raw)
    if len(doc["tracts"]) < 2000 or len(doc["counties"]) < 150:
        raise SystemExit(f"incomplete read (tracts {len(doc['tracts'])}, counties {len(doc['counties'])}); the old store is kept")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, OUT)
    m = doc["meta"]
    print(f"FHFA HPI → {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT) / 1e6:.2f} MB): {m['counts']['tracts']:,} Texas tracts "
          f"({m['counts']['tract_years'][0]}–{m['counts']['tract_years'][1]}), {m['counts']['counties']} counties (file updated {m['county_file_updated']})")


if __name__ == "__main__":
    main()
