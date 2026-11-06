#!/usr/bin/env python3
"""
build_flood_funding — what TWDB's Flood Infrastructure Fund has committed, per county, from the data behind TWDB's FIF
Project Reporting Dashboard:

    python3 platform/bulk/build_flood_funding.py [--raw DIR]

    data/water/flood_funding.json   {"meta": …, "project_columns": […], "counties": {county FIPS: [[project…], …]}}

WHAT IS COUNTED. TWDB's workbook (FIFProjectReportingDashboardData.xlsx, linked from the dashboard page) lists every
commitment the fund has made since its first awards in December 2020: the county, the responsible authority (a city,
county or district), the project's name and identifier, the FIF category, the commitment's code, amount and type (grant
or loan), its date, and its closing date or "OPEN" ("the project has not yet closed", in the workbook's own note).
Commitments are grouped by project within a county: a project keeps its id, name, authority, categories in date order,
its total, grant and loan amounts, its first and last commitment dates and how many of its commitments have not yet
closed. Projects are listed largest first.

A commitment is money TWDB has committed to the authority's project. It is not a finished work and not a statement
about any parcel.

THE SHEET'S OWN TOTAL. The last row names no county, category or type: it carries the sheet's sum of the amounts and a
count of its closing dates. The builder drops it, and writes nothing unless it is the sum and the count of the rows read.

WHERE A ROW IS. Each row names one county, matched as build_flood_plan_projects matches county names ("De Witt" is
DeWitt). A row that names no Texas county, a repeated commitment code, or a type other than grant or loan stops the
build.

Public (TWDB). The workbook's own "Data last updated" date, the file's date, the read time and the counts go in the meta.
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
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import retry  # noqa: E402
from build_flood_plan_projects import county_names, place  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "flood_funding.json")
URL = "https://www.twdb.texas.gov/financial/programs/fif/doc/FIFProjectReportingDashboardData.xlsx"
PAGE = "https://www.twdb.texas.gov/financial/programs/fif/dashboard.asp"
SHEET = "FIFProjectReportingDashboard"
README = "Read Me"
PROJECT_COLUMNS = ["id", "name", "authority", "categories", "total", "grant", "loan", "first", "last", "open"]
MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"), 1)}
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


def _day(v) -> str | None:
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = str(v or "").strip()
    return s[:10] if re.match(r"\d{4}-\d{2}-\d{2}", s) else None


def _amount(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        raise RuntimeError(f"a commitment amount {v!r} is not a number; nothing is written") from None


def as_of(readme_rows) -> str | None:
    """The workbook's own 'Data last updated September 30, 2026', as an ISO date, or None."""
    for r in readme_rows:
        for c in r or ():
            m = re.search(r"(?i)data last updated\s+([a-z]+)\s+(\d{1,2}),\s*(\d{4})", str(c or ""))
            if m and m.group(1).lower() in MONTHS:
                return date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2))).isoformat()
    return None


def split_total(rows: list[dict]) -> tuple[list[dict], dict]:
    """(the commitment rows, the sheet's own total row). Exactly one row names no county, and it must carry the other
    rows' sum and their count."""
    tot = [r for r in rows if not str(r.get("County") or "").strip()]
    body = [r for r in rows if str(r.get("County") or "").strip()]
    if len(tot) != 1:
        raise RuntimeError(f"{len(tot)} rows name no county where the sheet's one total row was expected; nothing is written")
    t = tot[0]
    s = round(sum(_amount(r.get("Commitment_Amount")) for r in body), 2)
    try:
        n = int(t.get("Closing Date") or -1)
    except (TypeError, ValueError):
        n = -1
    if abs(_amount(t.get("Commitment_Amount")) - s) > 0.01 or n != len(body):
        raise RuntimeError(f"the sheet's total ({t.get('Commitment_Amount')}, {t.get('Closing Date')} rows) is not the "
                           f"rows' sum and count ({s}, {len(body)}); nothing is written")
    return body, t


def tally(rows: list[dict], names: dict[str, str]) -> tuple[dict[str, list], dict]:
    """(county FIPS -> project rows in PROJECT_COLUMNS order, largest first; counts)."""
    projects: dict[tuple[str, str], dict] = {}
    seen: set[str] = set()
    by_category: dict[str, int] = {}
    for r in rows:
        code = str(r.get("Commitment_Code") or "").strip()
        if not code:
            raise RuntimeError("a commitment without a code; nothing is written")
        if code in seen:
            raise RuntimeError(f"commitment {code} appears twice in TWDB's data; nothing is written")
        seen.add(code)
        fips, how = place(r.get("County"), names)
        if how != "county" or len(fips) != 1:
            raise RuntimeError(f"commitment {code} names {r.get('County')!r}, not one Texas county; nothing is written")
        kind = str(r.get("Commitment_Type") or "").strip().lower()
        if kind not in ("grant", "loan"):
            raise RuntimeError(f"commitment {code} is a {r.get('Commitment_Type')!r}, neither a grant nor a loan; "
                               "nothing is written")
        pid = str(r.get("Project Identifier") or "").strip() or code
        p = projects.setdefault((fips[0], pid), {
            "id": pid, "name": str(r.get("Project Name") or "").strip() or None,
            "authority": str(r.get("Responsible Authority") or "").strip() or None,
            "cats": [], "total": 0.0, "grant": 0.0, "loan": 0.0, "dates": [], "open": 0})
        amt = _amount(r.get("Commitment_Amount"))
        p[kind] += amt
        p["total"] += amt
        when = _day(r.get("Commitment Date"))
        cat = str(r.get("FIF Category") or "").strip()
        p["cats"].append((when or "", cat))
        if when:
            p["dates"].append(when)
        if cat:
            by_category[cat] = by_category.get(cat, 0) + 1
        if str(r.get("Closing Date") or "").strip().upper() == "OPEN":
            p["open"] += 1
    counties: dict[str, list] = {}
    for (f, _pid), p in projects.items():
        cats: list[str] = []
        for _w, c in sorted(p["cats"]):
            if c and c not in cats:
                cats.append(c)
        counties.setdefault(f, []).append([p["id"], p["name"], p["authority"], cats, round(p["total"], 2),
                                           round(p["grant"], 2), round(p["loan"], 2),
                                           min(p["dates"]) if p["dates"] else None,
                                           max(p["dates"]) if p["dates"] else None, p["open"]])
    for v in counties.values():
        v.sort(key=lambda q: (-q[4], q[0]))
    dates = sorted(d for p in projects.values() for d in p["dates"])
    counts = {"commitments": len(seen), "projects": len(projects), "counties": len(counties),
              "total": round(sum(p["total"] for p in projects.values()), 2),
              "grant": round(sum(p["grant"] for p in projects.values()), 2),
              "loan": round(sum(p["loan"] for p in projects.values()), 2),
              "open": sum(p["open"] for p in projects.values()),
              "first": dates[0] if dates else None, "last": dates[-1] if dates else None,
              "by_category": dict(sorted(by_category.items()))}
    return dict(sorted(counties.items())), counts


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
    wb = openpyxl.load_workbook(io.BytesIO(body), read_only=True, data_only=True)
    it = wb[SHEET].iter_rows(values_only=True)
    hdr = [str(h).strip() for h in next(it)]
    rows = [dict(zip(hdr, r)) for r in it if any(v is not None for v in r)]
    data_as_of = as_of(list(wb[README].iter_rows(values_only=True))) if README in wb.sheetnames else None
    commitments, total_row = split_total(rows)
    counties, counts = tally(commitments, county_names())
    if counts["commitments"] < 200 or counts["counties"] < 50:
        raise RuntimeError(f"TWDB's data holds {counts['commitments']} commitments in {counts['counties']} counties, fewer "
                           "than on 2026-09-30 (231 in 63); nothing is written")
    meta = {
        "source": "TWDB — Flood Infrastructure Fund commitments, the data behind the FIF Project Reporting Dashboard",
        "url": URL,
        "page": PAGE,
        "data_as_of": data_as_of,
        "file_last_modified": modified,
        "file_bytes": len(body),
        "file_sha256": hashlib.sha256(body).hexdigest(),
        "retrieved": read_at[:10],
        "read_at": read_at,
        "counts": counts,
        "sheet_total": {"amount": _amount(total_row.get("Commitment_Amount")), "rows": len(commitments)},
        "notes": [
            "A commitment is money TWDB has committed to the responsible authority's project, not a finished work.",
            "'OPEN' in the closing date is the workbook's own: the project has not yet closed.",
            "Commitments are grouped by project within a county, largest first; a project's categories are in date order.",
        ],
    }
    doc = {"meta": meta, "project_columns": PROJECT_COLUMNS, "counties": counties}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", help="cache directory for TWDB's workbook (read from it when it is there)")
    a = ap.parse_args(argv)
    m = build(a.raw)
    c = m["counts"]
    print(f"{c['commitments']} commitments to {c['projects']} projects in {c['counties']} counties, "
          f"${c['total'] / 1e6:,.1f}M (grants ${c['grant'] / 1e6:,.1f}M, loans ${c['loan'] / 1e6:,.1f}M), "
          f"{c['first']} to {c['last']}, {c['open']} not yet closed; data as of {m['data_as_of']} -> {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
