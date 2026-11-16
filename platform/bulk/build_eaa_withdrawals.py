#!/usr/bin/env python3
"""What was actually PUMPED from the Edwards Aquifer, by county and by use —
the Authority's own Hydrologic Data Report, read beside its permit register
→ data/water/eaa_withdrawals.json.

    python3 platform/bulk/build_eaa_withdrawals.py            # reads data/water/raw/eaa/*.pdf
    python3 platform/bulk/build_eaa_withdrawals.py --fetch    # downloads the report first

WHY. data/water/eaa_permits.json says how much of the Edwards pool is ISSUED:
571,299.5 acre-feet a year under 1,999 permits, 700.5 acre-feet under the cap (read
2026-11-07).
An issued volume is not a pumped one. The Authority's annual Hydrologic Data
Report (Appendix C of its annual report) states what came out — measured well
discharge by county and by use, the estimated discharge of the wells that need
not report, and springflow — and this store holds those tables so the register
line can say, for a county, what share of the authorised volume was actually
pumped in the reported year, and how that county's pumping has run since 1934.

THE SOURCE, EXACTLY. "Appendix C Hydrologic Data Reports" (PDF, 37 pages,
created 2025-02-06), published at
https://www.edwardsaquifer.org/appendix_c_2024_hydrologic_data_reports/ —
Appendix C of the 2024 annual report, whose data year is CALENDAR 2023.
Three tables are read from the text layer (pdftotext -layout):

  Table 1  annual estimated groundwater discharge by county, 1934–2023, in
           THOUSANDS of acre-feet, with total wells and total springs;
  Table 3  discharge summary for the data year, in acre-feet, by county and
           by class — measured wells (irrigation, municipal, industrial),
           unmeasured wells (domestic/livestock/limited pumping; federal
           facilities — both ESTIMATED, the report says so), springs;
  Table 4  annual estimated discharge by USE, 1955–2023, thousands of acre-feet.

The tables are reconciled against each other before the store is written:
Table 3's county rows must sum to its total row; Table 1's data-year row must
agree with Table 3's county totals to the thousand; and Table 4's data-year use
figures must sum to Table 3's well total LESS federal facilities, because Table
4 carries no federal column — a difference the builder measures rather than
assumes.

WHAT A DISCHARGE IS NOT. Not a permit, not what remains, not this parcel's
share. Springflow is water the aquifer discharged by itself and is never
counted as pumping. The domestic/livestock and federal classes are the
Authority's estimates, kept in their own fields. The register is read in 2026
and the discharge is 2023's: a ratio between them compares an issued volume of
one year with a pumped volume of another, and the line says which years.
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
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
import robotsrule  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "eaa")
PDF = os.path.join(RAW, "appendix_c_2024_hydrologic_data_reports.pdf")
OUT = os.path.join(ROOT, "data", "water", "eaa_withdrawals.json")
PAGE = "https://www.edwardsaquifer.org/appendix_c_2024_hydrologic_data_reports/"
UA = "acre-ai/1.0"
# BOTH RULES, FROM 2026-11-16. The site's robots.txt is asked first (robotsrule.py) and a document it does not allow is
# not requested; the fetch itself is the network rule's (netrule.py), a 403 or 407 never tried again. Until that day
# this builder asked no robots.txt.
ROBOT_NAMES = (UA, "Python-urllib")
_RULE: "robotsrule.Robots | None" = None

NUM = r"[\d,]+(?:\.\d+)?"
T1_COUNTIES = ["Uvalde", "Medina", "Bexar", "Comal", "Hays"]
T3_CLASSES = ["irrigation", "municipal", "industrial", "domestic_livestock_limited_est", "federal_facilities_est",
              "total_wells", "total_springs", "total_wells_and_springs"]
T4_USES = ["irrigation", "municipal", "domestic_stock", "industrial_commercial", "springs"]


def _f(s: str) -> float:
    return float(s.replace(",", ""))


def _robots_txt(origin: str) -> tuple[int, str]:
    """(status, text) of a host's robots.txt, asked once a run under the network rule; status 0 where none came."""
    try:
        body = netrule.get(origin + "/robots.txt", "a robots.txt", headers={"User-Agent": UA}, timeout=60)
        return 200, body.decode("utf-8", "replace")
    except Exception as e:                                # noqa: BLE001
        c = e.__cause__
        return (c.code if isinstance(c, urllib.error.HTTPError) else 0), ""


def _rule() -> "robotsrule.Robots":
    global _RULE
    if _RULE is None:
        _RULE = robotsrule.Robots(_robots_txt, ROBOT_NAMES)
    return _RULE


def _get(url: str) -> bytes:
    """One document under both rules; a document the rule bars, or any failure, ends the run naming the address."""
    rb = _rule()
    if not rb.allows(url):
        raise SystemExit(f"{url}: not fetched: {rb.why_not(url)}")
    time.sleep(rb.wait(url, 0.0))
    try:
        return netrule.get(url, url, headers={"User-Agent": UA}, timeout=120)
    except Exception as e:                                # noqa: BLE001
        raise SystemExit(f"{url}: {e}") from e


def fetch() -> None:
    os.makedirs(RAW, exist_ok=True)
    if os.path.exists(PDF):
        return
    body = _get(PAGE)
    if not body.startswith(b"%PDF"):
        raise SystemExit(f"{PAGE} did not answer with a PDF (it served {body[:40]!r})")
    with open(PDF, "wb") as fh:
        fh.write(body)


def text(pdf: str = PDF) -> str:
    return subprocess.run(["pdftotext", "-layout", pdf, "-"], check=True, capture_output=True).stdout.decode("utf-8", "replace")


def parse(txt: str) -> dict:
    lines = txt.splitlines()

    def span(start_pat: str, end_pat: str) -> list[str]:
        i = next(k for k, ln in enumerate(lines) if re.search(start_pat, ln))
        j = next(k for k in range(i + 1, len(lines)) if re.search(end_pat, lines[k]))
        return lines[i:j]

    # Table 1: year + 8 numbers, thousands of acre-feet.
    t1 = span(r"^Table 1\. Annual Estimated Groundwater Discharge Data by County", r"^a = As of 2008")
    by_year_county: dict[str, dict] = {}
    for ln in t1:
        m = re.match(rf"^\s*(19[3-9]\d|20[0-4]\d)\s+((?:{NUM}\s+){{7}}{NUM})\s*$", ln)
        if not m:
            continue
        v = [_f(x) for x in m.group(2).split()]
        by_year_county[m.group(1)] = {**{c: v[i] for i, c in enumerate(T1_COUNTIES)},
                                      "total": v[5], "total_wells": v[6], "total_springs": v[7]}
    foot1 = [ln.strip() for ln in lines if re.match(r"^[abc] = ", ln.strip())][:3]

    # Table 3: the data year's county × class table, acre-feet.
    hdr = next(ln for ln in lines if re.search(r"^Table 3\. Discharge Summary for Calendar Year \d{4}", ln))
    ym = re.search(r"Calendar Year (\d{4})", hdr)
    assert ym is not None
    year = ym.group(1)
    t3 = span(r"^Table 3\. Discharge Summary", r"^†Federal facilities")
    t3_rows: dict[str, dict] = {}
    for ln in t3:
        m = re.match(rf"^\s*([A-Z][a-z]+)\s+((?:{NUM}\s+){{7}}{NUM})\s*$", ln)
        if not m:
            continue
        v = [_f(x) for x in m.group(2).split()]
        t3_rows[m.group(1)] = {c: v[i] for i, c in enumerate(T3_CLASSES)}
    dagger = next((ln.strip() for ln in lines if ln.strip().startswith("†Federal facilities")), None)

    # Table 4: year + 5 numbers, thousands of acre-feet, by use.
    t4 = span(r"^Table 4\. Annual Estimated Edwards Aquifer Groundwater Discharge by", r"^For period of record")
    by_year_use: dict[str, dict] = {}
    for ln in t4:
        m = re.match(rf"^\s*(19[5-9]\d|20[0-4]\d)\s+((?:{NUM}\s+){{4}}{NUM})\s*$", ln)
        if not m:
            continue
        v = [_f(x) for x in m.group(2).split()]
        by_year_use[m.group(1)] = {u: v[i] for i, u in enumerate(T4_USES)}
    return {"year": year, "table1": by_year_county, "table1_footnotes": foot1, "table3": t3_rows,
            "table3_dagger": dagger, "table4": by_year_use}


def checks(p: dict) -> dict:
    t3, y = p["table3"], p["year"]
    total = t3.get("Total") or {}
    counties = {k: v for k, v in t3.items() if k != "Total"}
    col_sums = {c: sum(v[c] for v in counties.values()) for c in T3_CLASSES}
    t3_sum_ok = all(abs(col_sums[c] - total.get(c, 0)) <= 5 for c in T3_CLASSES)   # the report rounds
    t1y = p["table1"].get(y) or {}
    # Table 1 is in thousands: Bexar 216.5 vs Table 3's 216,518.
    t1_vs_t3 = {c: (t1y.get(c), round(counties.get(c, {}).get("total_wells_and_springs", 0) / 1000.0, 1))
                for c in T1_COUNTIES}
    t1_ok = all(a is not None and abs(a - b) <= 0.15 for a, b in t1_vs_t3.values())
    t4y = p["table4"].get(y) or {}
    t4_wells_k = sum(t4y.get(u, 0) for u in T4_USES if u != "springs")
    t3_wells_less_federal_k = (total.get("total_wells", 0) - total.get("federal_facilities_est", 0)) / 1000.0
    t4_ok = abs(t4_wells_k - t3_wells_less_federal_k) <= 0.15
    return {"table3_counties_sum_to_total": t3_sum_ok, "table3_column_sums": col_sums,
            "table1_year_row_agrees_with_table3_to_the_thousand": t1_ok, "table1_vs_table3_k_af": t1_vs_t3,
            "table4_wells_equal_table3_wells_less_federal": t4_ok,
            "table4_wells_k_af": round(t4_wells_k, 1), "table3_wells_less_federal_k_af": round(t3_wells_less_federal_k, 1),
            "why_federal_is_subtracted": "Table 4 has no federal-facilities column; the difference between its well "
                                         "uses and Table 3's well total is the federal estimate, measured here, not assumed"}


def build(pdf: str = PDF) -> dict:
    p = parse(text(pdf))
    c = checks(p)
    if not (c["table3_counties_sum_to_total"] and c["table1_year_row_agrees_with_table3_to_the_thousand"]
            and c["table4_wells_equal_table3_wells_less_federal"]):
        raise SystemExit(f"the tables do not reconcile: {json.dumps(c, indent=1)}")
    with open(pdf, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    y = p["year"]
    counties = {k: v for k, v in p["table3"].items() if k != "Total"}
    meta = {
        "version": "eaa-withdrawals-1",
        "authority": "Edwards Aquifer Authority",
        "source": "Appendix C — Hydrologic Data Reports (Appendix C of the 2024 annual report; data year is calendar 2023)",
        "source_page": PAGE, "pdf_sha256": sha, "pdf_created": "2025-02-06",
        "published": "2025-02-06", "retrieved": _dt.date.today().isoformat(),
        "data_year": int(y),
        "tables_read": {"table1": "annual estimated groundwater discharge by county, 1934–" + y + ", thousands of acre-feet",
                        "table3": "discharge summary for calendar year " + y + ", acre-feet, by county and class",
                        "table4": "annual estimated discharge by use, 1955–" + y + ", thousands of acre-feet"},
        "units": {"by_county_year": "thousands of acre-feet (as printed; the source's precision is 0.1 thousand)",
                  "data_year_by_county": "acre-feet", "by_use_year": "thousands of acre-feet"},
        "classes": {"measured_wells": ["irrigation", "municipal", "industrial"],
                    "estimated_wells": ["domestic_livestock_limited_est", "federal_facilities_est"],
                    "springs": ["total_springs"]},
        "estimated_classes_note": p["table3_dagger"],
        "table1_footnotes": p["table1_footnotes"],
        "checks": c,
        "is_not": "a discharge is not a permit, not what remains in the aquifer, and not any parcel's share; "
                  "springflow is the aquifer's own discharge and is never counted as pumping; the domestic/livestock "
                  "and federal classes are the Authority's estimates; the register (eaa_permits.json) is read in 2026 "
                  "and this discharge is " + y + "'s, so a ratio between them compares two years",
    }
    return {"meta": meta, "data_year_by_county": counties, "data_year_total": p["table3"].get("Total"),
            "by_county_year_k_af": p["table1"], "by_use_year_k_af": p["table4"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.fetch:
        fetch()
    if not os.path.exists(PDF):
        raise SystemExit(f"{PDF} missing — run with --fetch")
    d = build()
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    m, t = d["meta"], d["data_year_total"]
    print(f"EAA discharge {m['data_year']}: wells {t['total_wells']:,.0f} af (measured irrigation {t['irrigation']:,.0f}, "
          f"municipal {t['municipal']:,.0f}, industrial {t['industrial']:,.0f}; estimated {t['domestic_livestock_limited_est'] + t['federal_facilities_est']:,.0f}), "
          f"springs {t['total_springs']:,.0f} af; {len(d['by_county_year_k_af'])} years by county, "
          f"{len(d['by_use_year_k_af'])} by use; checks {all(v for k, v in m['checks'].items() if isinstance(v, bool))}")
    print(f"  wrote {a.out}")


if __name__ == "__main__":
    main()
