"""Panhandle GCD's District Hydrogeologic Report, read from its text layer.

The Panhandle Groundwater Conservation District (Armstrong, Carson, Donley, Gray, Hutchinson, Potter, Roberts and
Wheeler counties, GMA 1) links a '2025 District Hydrogeologic Report' from its Scientific Publications & Reports page
(pgcd.us/scientific-publications-reports). Its 'Groundwater Production & DFC Tracking' section prints, county by
county and in the text layer:

  Table 2  the modeled available groundwater for the Ogallala Aquifer IN THE DISTRICT, by county, for each decade
           2020–2080, acre-feet a year, attributed by the District to Anaya (2023), TWDB's GAM Run 21-007 MAG;
  Table 3  the District's Ogallala production volumes by county, 2020–2024, acre-feet (Hutchinson printed '-');
  Table 4  the Dockum Aquifer MAG by county and decade (Armstrong, Carson, Potter);
  Table 5  the District's Dockum production volumes by county, 2020–2024;
  Table 6  the estimated average 2025 Ogallala saturated thickness by county, feet, '(PGCD Area Only)';
  Table 7  the average groundwater level change by aquifer (Ogallala, Dockum, Blaine) 2021–2025, feet, with the
           District's own five-year average — measurements November to April, the 2025 figure November 2024
           through April 2025;

and the District's own statements: its Ogallala DFC (at least 50 percent of the volume in storage remaining in 50
years, the '50/50 DFC'), its Dockum DFC (an average decline of no more than thirty feet in the next 50 years), its
average total production 2020–2024 against the 2020 MAG, and its reading of the Dockum counties against their MAG.

What is checked: every county column summed against the District Total the report prints (a difference is the
District's arithmetic, recorded); Table 7's printed average against the mean of its five years; the production
sentence against Table 3; the Dockum sentence against Tables 4 and 5. A county row is the District's part of that
county (the District is all of some counties and part of Armstrong, Potter and Hutchinson by its own boundary); the
District's MAG is 'in the District', and TWDB's county MAG is the county's — compared in the tracking builder, never
merged. Nothing in the report names a person; nothing below the District's own county figures is carried.

Fetched once into data/water/raw/pgcd (git-ignored), hashed, page-counted, extracted with pdftotext -layout.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import re
import subprocess
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "pgcd")
UA = "acre-ai water research (urllib; district hydrogeologic report)"
DISTRICT = "Panhandle Groundwater Conservation District"
PAGE = "https://www.pgcd.us/scientific-publications-reports"
REPORTS = {2025: ("https://www.pgcd.us/_files/ugd/1e3ff1_094e14a5af874f4488f6c278a6049a2b.pdf", "2025 District Hydrogeologic Report")}
COUNTIES = ("Armstrong", "Carson", "Donley", "Gray", "Hutchinson", "Potter", "Roberts", "Wheeler")
AQUIFERS = ("Ogallala", "Dockum", "Blaine")

TITLES = {
    "mag_ogallala": re.compile(r"Table (\d+):\s*Modeled Available Groundwater for the Ogallala Aquifer in the District"),
    "production_ogallala": re.compile(r"Table (\d+):\s*Production Volumes of Groundwater for the Ogallala Aquifer in the District"),
    "mag_dockum": re.compile(r"Table (\d+):\s*Modeled Available Groundwater for the Dockum Aquifer in the District"),
    "production_dockum": re.compile(r"Table (\d+):\s*Production Volumes of Groundwater for the Dockum Aquifer in the District"),
    "saturated_thickness": re.compile(r"Table (\d+):\s*Estimated Average (20\d\d) Ogallala Aquifer Saturated Thickness by County"),
    "level_changes": re.compile(r"Table (\d+):\s*Average Groundwater Level Changes By Aquifer from (20\d\d) to (20\d\d)"),
}
STATEMENTS = {
    "dfc_ogallala_as_printed": re.compile(r"(The District DFC for the Ogallala Aquifer within the boundaries of the District is to have at least \d+ percent of the volume in storage remaining in \d+ years \(50/50 DFC\))"),
    "dfc_dockum_as_printed": re.compile(r"(The DFC adopted for the Dockum Aquifer takes a different approach and states that the average decline in water levels will be no more than \w+ feet within the District in the next \d+ years)"),
    "production_vs_mag_as_printed": re.compile(r"(The average total production from (20\d\d)-(20\d\d) was ([\d,]+) acre-\s?feet per year which falls below the MAG target of ([\d,]+) acre-feet per year)"),
    "dockum_counties_as_printed": re.compile(r"(Carson County exceeds the 2020 and 2030 MAG values while Armstrong and Potter Counties remain significantly below their target 2020 and 2030 MAG)"),
    "dockum_decline_as_printed": re.compile(r"(Annual groundwater level changes in the Dockum Aquifer from (20\d\d)-(20\d\d) show an average decline of (-?[\d.]+) feet)"),
    "wells_measured_as_printed": re.compile(r"(Today PGCD measures groundwater levels in over ([\d,]+) wells each year)"),
    "measurement_window_as_printed": re.compile(r"(Measurements for each year are taken from (\w+) to (\w+)\. For example, the (20\d\d) measurements reflect data collected from (\w+ 20\d\d) through (\w+ 20\d\d))"),
    "mag_reference_as_printed": re.compile(r"(Anaya, R\. \(2023\)\. GAM RUN 21-007 MAG: Modeled Available Groundwater for the High Plains Aquifer System in Groundwater Management Area 1 \(No\. GR21-007 MAG\)\. Texas Water Development Board)"),
}
_NUM = re.compile(r"-?[\d,]*\.?\d+|(?<!\w)-(?!\w)")
_YEAR = re.compile(r"\b(20[2-9]\d)\b")
_PROSE = re.compile(r"[A-Za-z]{4,}\s+[A-Za-z]{3,}\s+[A-Za-z]{3,}")


def _get(url: str, tries: int = 4) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def documents() -> list[dict]:
    """Each report the page links, fetched once, hashed, page-counted and extracted."""
    os.makedirs(RAW, exist_ok=True)
    out = []
    for year, (url, label) in sorted(REPORTS.items()):
        pdf = os.path.join(RAW, f"hydro{year}.pdf")
        if not (os.path.exists(pdf) and os.path.getsize(pdf) > 0):
            blob = _get(url)
            with open(pdf + ".part", "wb") as fh:
                fh.write(blob)
            os.replace(pdf + ".part", pdf)
        with open(pdf, "rb") as fh:
            blob = fh.read()
        txt = pdf[:-4] + ".txt"
        if not os.path.exists(txt):
            subprocess.run(["pdftotext", "-layout", pdf, txt + ".part"], check=True, timeout=600, stderr=subprocess.DEVNULL)
            os.replace(txt + ".part", txt)
        with open(txt, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        pages = text.count("\f") + (0 if text.endswith("\f") else 1)
        out.append({"report_year": year, "label": label, "url": url, "linked_from": PAGE, "linked_as": f"the '{label}' link on the Scientific Publications & Reports page",
                    "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(), "pages": pages, "text_chars": len(text), "read_with": "pdftotext -layout", "text": text})
    return out


def _val(tok: str) -> float | None:
    if tok.strip() == "-":
        return None
    return float(tok.replace(",", ""))


def stream(text: str) -> tuple[list[str], list[int]]:
    """The document's lines with the page each sits on."""
    lines, pages = [], []
    for pi, page in enumerate(text.split("\f"), 1):
        for ln in page.split("\n"):
            lines.append(ln)
            pages.append(pi)
    return lines, pages


def _titles(lines: list[str], rx: re.Pattern) -> list[int]:
    """Every line printing the table's title — the contents entry (its dotted leader may fall on the next line) and the
    body's; the caller takes the first one that rows follow."""
    return [i for i, ln in enumerate(lines) if rx.search(ln) and "...." not in ln and not _YEAR.search(ln.split("Table")[0])]


def _county_table(lines: list[str], start: int, labels: tuple[str, ...]) -> dict | None:
    """A table of one row per county under a header of years or decades, closed by a 'District Total' row that the
    layout may print as 'District' / numbers / 'Total' over three lines. Cells are numbers or '-' (None)."""
    years: list[int] = []
    rows: dict[str, dict[int, float | None]] = {}
    total: dict[int, float | None] | None = None
    total_label = None
    pending_total = False
    seen_rows = False
    for j in range(start + 1, min(start + 40, len(lines))):
        ln = lines[j]
        s = ln.strip()
        if not s:
            continue
        if re.match(r"^\s*(Table|Figure) \d+", ln) or "| P a g e" in ln:
            break
        if not years:
            ys = [int(y) for y in _YEAR.findall(ln)]
            if len(ys) >= 5 and "County" in ln:
                years = ys
            continue
        m = re.match(r"^\s*([A-Z][A-Za-z]+(?: [A-Z][a-z]+)?)\s*(.*)$", ln)
        label = m.group(1) if m else None
        rest = m.group(2) if m else s
        if label in labels:
            toks = [t for t in _NUM.findall(rest) if t]
            if len(toks) != len(years):
                raise SystemExit(f"{label}: {len(toks)} cells under {len(years)} year columns on line {j}: {ln!r}")
            rows[label] = {y: _val(t) for y, t in zip(years, toks)}
            seen_rows = True
            continue
        if label == "District Total" or (label == "District" and not rest.strip()):
            toks = [t for t in _NUM.findall(rest) if t]
            if toks:
                total = {y: _val(t) for y, t in zip(years, toks)}
                total_label = "District Total"
            else:
                pending_total = True
                total_label = "District / Total (printed over three lines)"
            continue
        if pending_total and total is None:
            toks = [t for t in _NUM.findall(s) if t]
            if len(toks) == len(years) and not re.search(r"[A-Za-z]", s):
                total = {y: _val(t) for y, t in zip(years, toks)}
                continue
        if pending_total and label == "Total" and not rest.strip():
            pending_total = False
            break
        if seen_rows and _PROSE.search(s):
            break
    if not years or not rows:
        return None
    return {"years": years, "rows": rows, "district_total": total, "total_label_as_printed": total_label}


def _sums(tbl: dict) -> dict:
    """Each column's county sum against the printed District Total."""
    out = {}
    for y in tbl["years"]:
        vals = [r[y] for r in tbl["rows"].values() if r.get(y) is not None]
        s = sum(vals)
        t = (tbl.get("district_total") or {}).get(y)
        out[str(y)] = {"sum_of_counties": s, "printed_total": t, "counties_summed": len(vals),
                       "agree": (t is not None and abs(s - t) < 0.5), "difference": (round(s - t, 2) if t is not None else None)}
    return out


def _horizontal(lines: list[str], start: int) -> dict | None:
    """Table 6: county names on one line, 'NN ft' cells on the next."""
    for j in range(start + 1, min(start + 12, len(lines))):
        names = re.findall(r"[A-Z][a-z]+", lines[j])
        if len(names) >= 2 and all(n in COUNTIES for n in names):
            for k in range(j + 1, min(j + 4, len(lines))):
                cells = re.findall(r"(\d+(?:\.\d+)?)\s*ft", lines[k])
                if cells:
                    if len(cells) != len(names):
                        raise SystemExit(f"saturated thickness: {len(names)} counties over {len(cells)} cells")
                    return {"values_ft": {n: float(c) for n, c in zip(names, cells)}, "counties_printed": names}
    return None


def _aquifer_table(lines: list[str], start: int) -> dict | None:
    """Table 7: one row per aquifer under year columns and an 'Average' column."""
    years: list[int] = []
    rows: dict[str, dict] = {}
    for j in range(start + 1, min(start + 20, len(lines))):
        ln = lines[j]
        if re.match(r"^\s*(Table|Figure) \d+", ln):
            break
        if not years:
            ys = [int(y) for y in _YEAR.findall(ln)]
            if len(ys) >= 4 and "Aquifer" in ln and "Average" in ln:
                years = ys
            continue
        m = re.match(r"^\s*([A-Z][a-z]+)\s+(.*)$", ln)
        if m and m.group(1) in AQUIFERS:
            toks = re.findall(r"[+-]?\d+\.\d+", m.group(2))
            if len(toks) != len(years) + 1:
                raise SystemExit(f"level changes {m.group(1)}: {len(toks)} cells under {len(years)} years + average")
            rows[m.group(1)] = {"by_year": {y: float(t) for y, t in zip(years, toks[:-1])}, "average_as_printed": float(toks[-1])}
        elif rows and ln.strip() and not m:
            break
    if not years or not rows:
        return None
    return {"years": years, "rows": rows}


def parse_report(text: str) -> dict:
    lines, pages = stream(text)
    flat = re.sub(r"\s+", " ", text)
    out: dict = {"tables": {}, "statements": {}, "checks": {}, "notes": []}
    for key, rx in TITLES.items():
        cands = _titles(lines, rx)
        if not cands:
            out["notes"].append(f"{key}: no table title in the text layer")
            continue
        parsed: tuple[int, dict] | None = None
        for i in cands:
            if key in ("mag_ogallala", "mag_dockum", "production_ogallala", "production_dockum"):
                t = _county_table(lines, i, COUNTIES)
            elif key == "saturated_thickness":
                t = _horizontal(lines, i)
            else:
                t = _aquifer_table(lines, i)
            if t:
                parsed = (i, t)
                break
        if not parsed:
            out["notes"].append(f"{key}: the title is in the text layer but no rows follow it (a picture)")
            continue
        i, t = parsed
        m = rx.search(lines[i])
        assert m is not None
        title = re.sub(r"\s+", " ", (lines[i] + " " + (lines[i + 1] if i + 1 < len(lines) and not lines[i + 1].strip().startswith(("County", "Aquifer")) else "")).strip())
        head = {"title_as_printed": title, "table_number": int(m.group(1)), "page": pages[i]}
        if key in ("mag_ogallala", "mag_dockum", "production_ogallala", "production_dockum"):
            aq = "Ogallala" if "ogallala" in key else "Dockum"
            unit = "acre-feet per year" if key.startswith("mag") else "acre-feet"
            head.update({"aquifer": aq, "unit_as_printed": unit, "years": t["years"], "rows": t["rows"], "district_total": t["district_total"], "total_label_as_printed": t["total_label_as_printed"],
                         "dashes": {c: [y for y, v in r.items() if v is None] for c, r in t["rows"].items() if any(v is None for v in r.values())}})
            if key.startswith("mag"):
                am = re.search(r"\(([A-Z][a-z]+), (20\d\d)\)", title)
                head["attributed_as_printed"] = f"({am.group(1)}, {am.group(2)})" if am else None
            out["checks"][f"{key}_sums"] = _sums(head)
        elif key == "saturated_thickness":
            head.update({"aquifer": "Ogallala", "year": int(m.group(2)), "unit_as_printed": "feet", **t,
                         "label_as_printed": "(PGCD Area Only)" if "(PGCD Area Only)" in flat else None,
                         "basis_as_printed": ("based on the calculated Ogallala Aquifer saturated thickness at District Observation Network wells" if "saturated thickness at District Observation Network wells" in flat else None)})
        elif key == "level_changes":
            a = t
            head.update({"unit_as_printed": "feet", "period_as_printed": f"{m.group(2)} to {m.group(3)}", **a})
            out["checks"]["level_change_averages"] = {aq: {"printed": r["average_as_printed"], "mean_of_years": round(sum(r["by_year"].values()) / len(r["by_year"]), 2),
                                                          "agree": abs(round(sum(r["by_year"].values()) / len(r["by_year"]), 2) - r["average_as_printed"]) < 0.006}
                                                     for aq, r in a["rows"].items()}
        out["tables"][key] = head
    for key, rx in STATEMENTS.items():
        m = rx.search(flat)
        out["statements"][key] = m.group(1).replace("acre- feet", "acre-feet") if m else None
    # The production sentence against Table 3: the mean of the District Total row, and the MAG figure against Table 2's 2020 total.
    sm = STATEMENTS["production_vs_mag_as_printed"].search(flat)
    t3 = out["tables"].get("production_ogallala")
    t2 = out["tables"].get("mag_ogallala")
    if sm and t3 and t3.get("district_total"):
        y0, y1 = int(sm.group(2)), int(sm.group(3))
        tot = [t3["district_total"][y] for y in t3["years"] if y0 <= y <= y1 and t3["district_total"].get(y) is not None]
        mean = sum(tot) / len(tot) if tot else None
        out["checks"]["production_sentence_vs_table"] = {"sentence_average_af": _val(sm.group(4)), "mean_of_district_totals_af": round(mean, 1) if mean is not None else None,
                                                         "years": [y0, y1], "agree_to_the_acre_foot": (mean is not None and abs(mean - (_val(sm.group(4)) or 0)) < 1.0),
                                                         "sentence_mag_af": _val(sm.group(5)), "table_2020_total_af": (t2 or {}).get("district_total", {}).get(2020) if t2 else None,
                                                         "mag_agrees": bool(t2 and (t2.get("district_total") or {}).get(2020) == _val(sm.group(5)))}
    t4, t5 = out["tables"].get("mag_dockum"), out["tables"].get("production_dockum")
    if t4 and t5:
        rel = {}
        for c in t5["rows"]:
            prod = [v for v in t5["rows"][c].values() if v is not None]
            mag = t4["rows"].get(c) or {}
            rel[c] = {"production_range_af": [min(prod), max(prod)] if prod else None, "mag_2020_af": mag.get(2020), "mag_2030_af": mag.get(2030),
                      "every_year_above_both": bool(prod and mag.get(2020) is not None and mag.get(2030) is not None and min(prod) > max(mag[2020], mag[2030])),
                      "every_year_below_both": bool(prod and mag.get(2020) is not None and mag.get(2030) is not None and max(prod) < min(mag[2020], mag[2030]))}
        out["checks"]["dockum_sentence_vs_tables"] = {"by_county": rel, "sentence_holds": bool(rel.get("Carson", {}).get("every_year_above_both") and rel.get("Armstrong", {}).get("every_year_below_both") and rel.get("Potter", {}).get("every_year_below_both"))}
    dd = STATEMENTS["dockum_decline_as_printed"].search(flat)
    t7 = out["tables"].get("level_changes")
    if dd and t7 and "Dockum" in t7["rows"]:
        out["checks"]["dockum_decline_sentence_vs_table_7"] = {"sentence_average_ft": float(dd.group(4)), "sentence_period": f"{dd.group(2)}-{dd.group(3)}", "table_7_average_ft": t7["rows"]["Dockum"]["average_as_printed"],
                                                               "table_7_period": t7["period_as_printed"], "reading": "two figures over two periods (the sentence's is Figure 6's 2020–2025 line, the table's 2021–2025) — both carried as printed, neither corrected"}
    return out


def read_all() -> list[dict]:
    out = []
    for d in documents():
        rep = parse_report(d["text"])
        out.append({**{k: v for k, v in d.items() if k != "text"}, "report": rep, "retrieved": _dt.date.today().isoformat()})
    return out


if __name__ == "__main__":
    import json
    for d in read_all():
        r = d["report"]
        print(d["label"], d["sha256"][:12], d["pages"], "pages; tables", list(r["tables"]), "notes", r["notes"])
        print(json.dumps(r["checks"], indent=1)[:3000])
