"""Rainfall tables the groundwater districts publish themselves.

Cow Creek GCD (Kendall County) publishes 'Rainfall Data' on its Education →
Resources page as a CSV (and the same table as a one-page PDF): a year ×
month table of inches from 1893, with the District's own notes — the
figures are the National Weather Service station index 41-0902-06 at
Boerne, and from June 2011 the average of the CoCoRaHS rain stations in
Kendall County. Two sources in one table; every month here carries which.

    python3 platform/bulk/build_district_rainfall.py [--no-download]

→ data/water/district_rainfall.json: per table the years with their twelve
months as printed (a blank month is null, never zero), the annual figure AS
PRINTED beside the sum of the printed months (the District's 1992 annual is
half an inch above its months and the 2026 'Annual' is eight months' rain),
each year marked complete only with twelve months, the source period each
month falls in, and the District's own 'Average' row beside a mean computed
over complete years only. Raw CSV and PDF cached under
data/water/raw/district_rainfall/ (git-ignored).

A district's rainfall table is contextual evidence for a county — a
station's record and, later, a county average of volunteer gauges. It is
never rain at a parcel, never a recharge estimate and never a statement
about water under any tract; the rainfall line says so.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import statistics
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "district_rainfall.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "district_rainfall")
VERSION = "district-rainfall-1"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

TABLES = [
    {
        "key": "ccgcd_kendall",
        "district": "Cow Creek Groundwater Conservation District",
        "county": "Kendall",
        "page": "https://ccgcd.org/education/resources/",
        "page_link_text": "Rainfall Data",
        "csv": "https://ccgcd.org/wp-content/uploads/2026/09/Rainfall-Data.csv",
        "pdf": "https://ccgcd.org/wp-content/uploads/2026/09/Rainfall.pdf",
        # The District's own two notes under the table, and the month the second takes over — the table itself says 'June 2011'.
        "sources": [
            {"key": "nws_boerne", "through": "2011-05", "as_printed": "Data from National Weather Service Station Index No. 41-0902-06 in Boerne, TX.",
             "what": "one National Weather Service cooperative station at Boerne (station index 41-0902-06), monthly totals"},
            {"key": "cocorahs_kendall_mean", "from": "2011-06", "as_printed": "Data from June 2011 to present are the average of all CoCoRahs rain stations in Kendall County.",
             "what": "the average of the CoCoRaHS volunteer rain stations in Kendall County, month by month — a county average of a changing set of gauges, not a station"},
        ],
    },
]


def _get(url: str, tries: int = 4) -> bytes:
    last: Exception | None = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"}), timeout=90) as r:
                return r.read()
        except Exception as e:                            # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def _cached(path: str, url: str, download: bool) -> bytes:
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as fh:
            return fh.read()
    if not download:
        raise FileNotFoundError(path)
    body = _get(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as fh:
        fh.write(body)
    os.replace(path + ".part", path)
    return body


def _num(s: str) -> float | None:
    s = (s or "").strip()
    if not s:
        return None
    return float(s.replace(",", ""))


def parse_table(text: str, sources: list[dict]) -> dict:
    """The year rows, the District's summary rows and its notes out of the CSV text."""
    rows = list(csv.reader(io.StringIO(text)))
    header = next((r for r in rows if len(r) >= 13 and [c.strip() for c in r[1:13]] == MONTHS), None)
    if header is None:
        raise ValueError("no Jan..Dec header row")
    years: list[dict] = []
    summary: dict[str, dict] = {}
    notes: list[str] = []
    for r in rows:
        if not r or not any(c.strip() for c in r):
            continue
        head = r[0].strip()
        if head.isdigit() and len(head) == 4:
            months = [_num(c) for c in (r[1:13] + [""] * 12)[:12]]
            printed = _num(r[13]) if len(r) > 13 else None
            present = [m for m in months if m is not None]
            y = int(head)
            src_by_month = []
            for i in range(12):
                ym = f"{y:04d}-{i + 1:02d}"
                key = next((s["key"] for s in sources if ("from" in s and ym >= s["from"]) or ("through" in s and ym <= s["through"])), None)
                src_by_month.append(key)
            years.append({"year": y, "months_in": months, "annual_as_printed": printed,
                          "annual_from_months": round(sum(present), 2) if present else None,
                          "months_present": len(present), "complete": len(present) == 12,
                          "annual_differs_from_months": (printed is not None and len(present) == 12 and abs(sum(present) - printed) > 0.051),
                          "source_by_month": src_by_month})
        elif head and len(r) > 13 and any(c.strip() for c in r[1:14]) and r[1].strip() != "Jan":
            summary[head] = {"months_in": [_num(c) for c in r[1:13]], "annual": _num(r[13])}
        elif head and not any(c.strip() for c in r[1:]):
            notes.append(head)
    return {"years": years, "summary_rows_as_printed": summary, "notes_as_printed": notes}


def build(download: bool = True) -> dict:
    today = dt.date.today().isoformat()
    tables = []
    for t in TABLES:
        csv_bytes = _cached(os.path.join(RAW, f"{t['key']}.csv"), t["csv"], download)
        pdf_bytes = None
        try:
            pdf_bytes = _cached(os.path.join(RAW, f"{t['key']}.pdf"), t["pdf"], download)
        except (RuntimeError, FileNotFoundError):
            pass
        parsed = parse_table(csv_bytes.decode("utf-8-sig"), t["sources"])
        years = parsed["years"]
        complete = [y for y in years if y["complete"]]
        ann = {y["year"]: y["annual_as_printed"] for y in complete if y["annual_as_printed"] is not None}
        by_src: dict[str, dict] = {}
        for y in years:
            for i, k in enumerate(y["source_by_month"]):
                if y["months_in"][i] is None or k is None:
                    continue
                b = by_src.setdefault(k, {"months": 0, "from": None, "to": None})
                ym = f"{y['year']:04d}-{i + 1:02d}"
                b["months"] += 1
                b["from"] = ym if b["from"] is None or ym < b["from"] else b["from"]
                b["to"] = ym if b["to"] is None or ym > b["to"] else b["to"]
        stats = {
            "complete_years": len(complete), "complete_span": [complete[0]["year"], complete[-1]["year"]] if complete else None,
            "median_annual_in": round(statistics.median(ann.values()), 2) if ann else None,
            "mean_annual_in": round(statistics.fmean(ann.values()), 2) if ann else None,
            "driest_year": min(ann.items(), key=lambda kv: kv[1]) if ann else None,
            "wettest_year": max(ann.items(), key=lambda kv: kv[1]) if ann else None,
            "month_means_in": [round(statistics.fmean(y["months_in"][i] for y in complete), 2) for i in range(12)] if complete else None,
            "latest_year": years[-1]["year"] if years else None,
            "latest_year_months_present": years[-1]["months_present"] if years else None,
            "latest_complete_year": complete[-1]["year"] if complete else None,
            "latest_complete_year_annual_in": complete[-1]["annual_as_printed"] if complete else None,
            "years_whose_printed_annual_differs_from_their_months": [y["year"] for y in years if y["annual_differs_from_months"]],
            "incomplete_years": [(y["year"], y["months_present"]) for y in years if not y["complete"]],
        }
        avg = parsed["summary_rows_as_printed"].get("Average") or {}
        tables.append({
            **{k: t[k] for k in ("key", "district", "county", "page", "page_link_text", "csv", "pdf")},
            "retrieved": today, "csv_sha256": hashlib.sha256(csv_bytes).hexdigest(), "csv_bytes": len(csv_bytes),
            "pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest() if pdf_bytes else None, "pdf_bytes": len(pdf_bytes) if pdf_bytes else None,
            "unit": "inches, monthly totals as the District prints them (two decimals)",
            "sources": t["sources"], "months_by_source": by_src,
            "years": years, "summary_rows_as_printed": parsed["summary_rows_as_printed"], "notes_as_printed": parsed["notes_as_printed"],
            "stats": stats,
            "average_row_check": {"printed_annual": avg.get("annual"),
                                  "mean_of_all_printed_annuals_including_incomplete_years": round(statistics.fmean(y["annual_as_printed"] for y in years if y["annual_as_printed"] is not None), 2) if years else None,
                                  "mean_over_complete_years": stats["mean_annual_in"],
                                  "note": "the District's printed 'Average' is the mean of every printed annual figure, the current partial year included; the figure rendered here is the mean over complete years only"},
        })
    meta = {
        "version": VERSION, "built": today, "retrieved": today,
        "publisher": "the groundwater districts themselves, from the rainfall tables their own websites publish",
        "public_evidence": "a CSV (and PDF) linked from the District's own Education → Resources page, read without login",
        "tables": len(tables),
        "what_a_value_is": "a monthly rainfall total in inches as the District prints it, from the source the District's own note names for that period; a blank month is a month not printed (null), never zero",
        "what_is_derived": {"annual_from_months": "the sum of the printed months, kept beside the annual AS PRINTED; where they differ by more than 0.05 in the year is flagged and both are kept",
                            "complete": "a year with twelve printed months; medians, means and driest/wettest are over complete years only",
                            "source_by_month": "which of the District's two named sources a month falls in, by the month the District's note gives"},
        "is_not": "not rain at any parcel, not a recharge estimate, not a water-availability figure and not a district rule: a county's rainfall context from a station's record (to May 2011) and a volunteer-gauge county average (from June 2011), the two never blended in any statistic here",
        "retention": "none needed — no personal data in a rainfall table",
    }
    return {"meta": meta, "tables": tables}


def write(store: dict, out: str = OUT) -> None:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(store, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out + ".tmp", out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    store = build(download=not a.no_download)
    write(store, a.out)
    for t in store["tables"]:
        s = t["stats"]
        print(f"{t['district']} ({t['county']}): {len(t['years'])} years, {s['complete_years']} complete {s['complete_span']}, median {s['median_annual_in']} in, "
              f"driest {s['driest_year']}, wettest {s['wettest_year']}, latest complete {s['latest_complete_year']} {s['latest_complete_year_annual_in']} in; flagged {s['years_whose_printed_annual_differs_from_their_months']}, incomplete {s['incomplete_years']}")
    print(f"→ {a.out} ({os.path.getsize(a.out):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
