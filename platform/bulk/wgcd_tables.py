#!/usr/bin/env python3
"""Wintergarden GCD's own tracking of its Carrizo-Wilcox desired future condition — the tables its annual reports print:
Table 5 (the adopted DFCs it quotes, with the adoption date it prints), Table 6 (each monitor well's depth to water at the end
of the previous and the report year, outcrop and confined zone, with the zone averages) and Table 7 (each well's depth at the
end of 2012 and at the end of the report year — the total average drawdown the District sets against the 49-foot (± 5) DFC).
The 2024 and 2025 reports print the tables in their text layers; the 2022 and 2023 reports print Table 5 only.

Read from the text layers the production-report fetcher cached (data/water/raw/production_reports/wintergarden_.../<doc_id>.txt,
registered in production_report_docs.json with url, sha256 and pages). The District labels its wells with names that read as
family or ranch names; the labels are not carried — each well is keyed by a hash of its label (stable across tables and
years, not a name) and its position in the zone. The District's own sentences (the average drawdown in the year, the total
average drawdown since 2012, the DFC it compares to) are read beside the tables and checked against them.

Nothing here is a well's owner, a permit or a parcel: the District's zone figures and its monitor wells' depths, as it prints them.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
DISTRICT = "Wintergarden Groundwater Conservation District"
RAW = os.path.join(ROOT, "data", "water", "raw", "wgcd")
_NUM = re.compile(r"-?\d+\.\d+|-?\d+")
_DATE = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")


def _wkey(label: str) -> str:
    return "w-" + hashlib.sha1(label.strip().lower().encode()).hexdigest()[:8]


def _table(lines: list[str], title_re: str, kind: str) -> dict | None:
    """The rows under a table's title: 'Well | Depth ... | Depth ... | Net Change (ft)' with 'Outcrop' and 'Confined Zone'
    headings (the second block is the confined zone where the heading is not printed) and an 'Average' row per zone."""
    i0 = None
    for i, ln in enumerate(lines):
        if re.match(title_re, ln.strip()) and i + 1 < len(lines) and not lines[i + 1].strip().startswith("Table"):
            # the list-of-tables entry is followed by dotted leaders or a page number; the table itself by its date line
            if re.search(r"\.{4,}|\s\d{1,2}\s*$", ln) or re.search(r"\.{4,}", lines[i + 1]):
                continue
            i0 = i
            break
    if i0 is None:
        return None
    head = " ".join(x.strip() for x in lines[i0:i0 + 3])
    dates = _DATE.findall(head)
    years = [int(y) for y in re.findall(r"end of (20\d\d)", head)]
    rows: list[dict] = []
    zone = "Outcrop"
    seen_avg = 0
    j = i0 + 2
    header_seen = False
    while j < len(lines) and j < i0 + 40:
        s = lines[j].strip()
        j += 1
        if not s:
            continue
        if s.startswith("Well") and "Depth" in s:
            header_seen = True
            continue
        if s in ("Outcrop", "Confined Zone"):
            zone = s
            continue
        m = re.match(r"^([A-Za-z][A-Za-z .'-]*?)\s{2,}(.+)$", s)
        if not m or not header_seen:
            if header_seen and re.match(r"^(The|Figure|Table)\b", s):
                break
            continue
        label, rest = m.group(1).strip(), m.group(2)
        nums = [float(x) for x in _NUM.findall(rest)]
        if label.lower() == "average":
            rows.append({"zone": zone, "row": "Average", "net_change_ft": nums[-1] if nums else None})
            seen_avg += 1
            if seen_avg == 1 and zone == "Outcrop":
                zone = "Confined Zone"  # the 2025 text layer prints the second block without its heading
            elif seen_avg >= 2:
                break
            continue
        if len(nums) >= 3:
            rows.append({"zone": zone, "well": _wkey(label), "depth_start_ft": nums[0], "depth_end_ft": nums[1], "net_change_ft": nums[2]})
    return {"kind": kind, "title": lines[i0].strip() + " " + lines[i0 + 1].strip(), "line": i0 + 1, "dates_as_printed": dates, "years_named": years, "rows": rows}


def _adopted(lines: list[str]) -> list[dict]:
    i0 = next((i for i, ln in enumerate(lines) if re.match(r"^\s*Table \d\. Adopted Desired Future Conditions for [Rr]elevant [Aa]quifers\s*$", ln)), None)
    if i0 is None:
        return []
    seg = lines[i0 + 1:i0 + 14]
    text = " ".join(x.strip() for x in seg)
    out = []
    for m in re.finditer(r"(\d{1,2}/\d{1,2}/\d{4})", text):
        out.append({"date_dfc_adopted_as_printed": m.group(1)})
    stmts = re.findall(r"(75 percent of saturated thickness[^.]*?end of 2080\.|Average drawdown of 49 feet \(\+/- 5 feet\)[^.]*?(?:through the year 2080|2080))", text)
    for k, st in enumerate(stmts):
        if k < len(out):
            out[k]["statement_as_printed"] = re.sub(r"\s+", " ", st).strip()
    return out


def parse_report(text: str, year: int) -> dict:
    lines = text.split("\n")
    t6 = _table(lines, r"Table \d\. Average drawdown in the outcrop and confined zone of the Carrizo-Wilcox Aquifer from the", "year_over_year")
    t7 = _table(lines, r"Table \d\. Total average drawdown in the outcrop and confined zone of the Carrizo-Wilcox Aquifer from", "since_2012")
    joined = re.sub(r"\s+", " ", text)
    sent = {}
    m = re.search(r"average drawdown (?:in|at) the (?:confined zone|three wells|two wells)?[^.]*?was (\d+\.\d+) ft during (20\d\d)", joined)
    m2 = re.search(r"total average drawdown (?:in the (outcrop|confined zone) )?of the Carrizo-Wilcox Aquifer from the end of 2012 to the end of (20\d\d)[^.]*?was (\d+\.\d+) ft", joined)
    m3 = re.search(r"total average drawdown of (\d+\.\d+) ft in the confined zone of the Carrizo-Wilcox Aquifer (exceeds|is below|is within|is less than|is greater than) the DFC of (\d+) feet", joined)
    m4 = re.search(r"DFC of (\d+) f(?:ee)?t \(\+/- (\d+) f(?:ee)?t\)", joined)
    m5 = re.search(r"groundwater elevation of the confined zone of the Carrizo-Wilcox Aquifer (increased|decreased) by (\d+\.\d+) ft", joined)
    if m2:
        sent["total_average_drawdown_since_2012_ft"] = float(m2.group(3)); sent["total_average_drawdown_zone"] = m2.group(1) or "confined zone (the sentence names no zone)"; sent["total_average_drawdown_to_year"] = int(m2.group(2))
    if m3:
        sent["district_comparison_as_printed"] = f"total average drawdown of {m3.group(1)} ft in the confined zone {m3.group(2)} the DFC of {m3.group(3)} feet"
    if m4:
        sent["dfc_ft"] = int(m4.group(1)); sent["dfc_tolerance_ft"] = int(m4.group(2))
    if m5:
        sent["confined_zone_change_in_year_as_printed"] = f"{m5.group(1)} by {m5.group(2)} ft"
    return {"year": year, "table_year_over_year": t6, "table_since_2012": t7, "adopted_as_printed": _adopted(lines), "sentences": sent}


def checks(rep: dict) -> dict:
    """Averages against the mean of their rows, net change against end minus start, the sentences against the tables."""
    out: dict = {"averages": [], "net_changes_off": [], "sentence_vs_table": []}
    for key in ("table_year_over_year", "table_since_2012"):
        t = rep.get(key)
        if not t:
            continue
        for zone in ("Outcrop", "Confined Zone"):
            wells = [r for r in t["rows"] if r["zone"] == zone and r.get("well")]
            avg = next((r for r in t["rows"] if r["zone"] == zone and r.get("row") == "Average"), None)
            if wells and avg and avg.get("net_change_ft") is not None:
                mean = round(sum(w["net_change_ft"] for w in wells) / len(wells), 2)
                out["averages"].append({"table": t["kind"], "zone": zone, "wells": len(wells), "mean_of_rows": mean, "printed": avg["net_change_ft"], "agree": abs(mean - avg["net_change_ft"]) <= 0.011})
            for w in wells:
                if abs(round(w["depth_start_ft"] - w["depth_end_ft"], 2) - w["net_change_ft"]) > 0.011:
                    out["net_changes_off"].append({"table": t["kind"], "zone": zone, "well": w["well"], "start": w["depth_start_ft"], "end": w["depth_end_ft"], "printed": w["net_change_ft"]})
    s = rep.get("sentences") or {}
    t7 = rep.get("table_since_2012")
    if t7 and s.get("total_average_drawdown_since_2012_ft") is not None:
        avg = next((r for r in t7["rows"] if r["zone"] == "Confined Zone" and r.get("row") == "Average"), None)
        if avg:
            out["sentence_vs_table"].append({"sentence_ft": s["total_average_drawdown_since_2012_ft"], "table_confined_average_net_change_ft": avg["net_change_ft"], "agree": abs(abs(avg["net_change_ft"]) - s["total_average_drawdown_since_2012_ft"]) <= 0.011})
    return out


def documents() -> list[tuple[dict, str]]:
    import build_district_water_quality as wq  # noqa: PLC0415
    return wq._registry_documents("Wintergarden", RAW, label_re=r"20\d\d Annual Report")


def read_all() -> list[dict]:
    out = []
    for rec, text in documents():
        ym = re.search(r"20\d\d", rec["label"] or "")
        if not ym:
            continue
        yr = int(ym.group())
        d = dict(rec)
        d["year"] = yr
        rep = parse_report(text, yr)
        d["report"] = rep
        d["checks"] = checks(rep)
        if not rep["table_year_over_year"] and not rep["table_since_2012"]:
            d["refused"] = f"{yr}: the report prints no drawdown table in its text layer" + (" (its adopted-DFC table only)" if rep["adopted_as_printed"] else "")
        out.append(d)
    return out


if __name__ == "__main__":
    import json
    for d in read_all():
        print(d["label"], "|", d.get("refused") or "read", "| pages", d.get("pages"))
        r = d["report"]
        print("   adopted:", json.dumps(r["adopted_as_printed"]))
        print("   sentences:", json.dumps(r["sentences"]))
        for key in ("table_year_over_year", "table_since_2012"):
            t = r[key]
            if t:
                print("  ", t["kind"], t["dates_as_printed"], t["years_named"], "| rows", len(t["rows"]))
                for row in t["rows"]: print("      ", json.dumps(row))
        print("   checks:", json.dumps(d["checks"])[:700])
