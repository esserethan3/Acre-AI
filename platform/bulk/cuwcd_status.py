#!/usr/bin/env python3
"""Clearwater UWCD's own 'Trinity Aquifer Status Report' — the one-page table the District prints in each FY annual report
(Appendix F, formerly J) that sets, layer by layer of the Trinity, the desired future condition it applies (feet a year and
feet over the horizon), its own estimate of the current trend, the modeled available groundwater, its historic-and-existing-use
(HEUP) and operating (OP) permit totals, the prior year's and the year-to-date production, what it counts as available for
permitting, and (from 2021) pending applications and the exempt-well reserve; the FY2025 edition adds an Edwards (BFZ) block
under the spring-flow condition and prints exempt reservation, exempt use and available exempt use per layer.

Read from the text layers the production-report fetcher cached (data/water/raw/production_reports/clearwater_.../<doc_id>.txt,
registered in production_report_docs.json with url, sha256 and pages). Four page layouts: 'January 2016' (one line of values
a layer, the trend in feet a year over 2000–15), 'January 2019' (two MAG columns, current and proposed), 'January 2020' to
'December 2024' (one MAG column; pending applications and the exempt-well reserve from 2021), and 'Jan-26' (the median trend
as of a date; exempt reservation / use / available). Values are assigned to columns by their position under the header's
words, never by count, and the layers are summed against the District's own Total row. A report whose text layer prints no
table (FY2013, FY2014, FY2016, FY2017 name the appendix only) is refused with that reason. The '***Pending applications'
lines name applicants and are never read; only the figure the table prints under 'Pending' is.

Nothing here is a well, a permit holder or a parcel: the District's district-wide figures, as it prints them.
"""
from __future__ import annotations

import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
DISTRICT = "Clearwater Underground Water Conservation District"
RAW = os.path.join(ROOT, "data", "water", "raw", "cuwcd")
LAYERS = {"paluxy": "Paluxy", "pawluxy": "Paluxy", "glen rose": "Glen Rose", "glen": "Glen Rose", "hensell": "Hensell", "hosston": "Hosston"}
LAYER_WORDS = {"Paluxy": "Paluxy", "Glen Rose": "Upper Trinity (Glen Rose Limestone)", "Hensell": "Middle Trinity (Hensell Sand)", "Hosston": "Lower Trinity (Hosston Conglomerate)"}
_LABEL = re.compile(r"^\s*(Paluxy|Pawluxy|Glen Rose|Glen|Hensell|Hosston|Totals?)\b(?!\s*Prod)")
_NUM = re.compile(r"\(?-?\$?[\d,]*\.?\d+\)?%?")
_FTYR = re.compile(r"(-?\d+\.\d+)\s*ft/yr")
_FTYRS = re.compile(r"(-?\d+)\s*ft/(\d+)\s*yrs")
_FT = re.compile(r"(-?\d+\.\d+)\s*ft\b(?!/)")
_WINDOW = re.compile(r"\b(20\d\d)\s*-\s*(\d\d)\b")


def _val(tok: str) -> float:
    t = tok.strip().replace(",", "").replace("$", "").rstrip("%")
    return float(t.strip("()"))


def _tokens(line: str) -> list[tuple[float, str, str]]:
    """Numeric tokens with their centre column and the unit word printed after them (AF, AFY, %), skipping the DFC phrases
    (ft/yr, ft/N yrs, ft, a 2000-15 window) and the percentages the table prints in parentheses."""
    masked = _FTYRS.sub(lambda m: " " * len(m.group()), line)
    masked = _FTYR.sub(lambda m: " " * len(m.group()), masked)
    masked = _FT.sub(lambda m: " " * len(m.group()), masked)
    masked = _WINDOW.sub(lambda m: " " * len(m.group()), masked)
    masked = re.sub(r"\(\d+\.\d+%\)", lambda m: " " * len(m.group()), masked)
    out = []
    for m in _NUM.finditer(masked):
        tok = m.group()
        if not re.search(r"\d", tok) or tok.endswith("%") or tok.endswith("%)"):
            continue
        tail = masked[m.end():m.end() + 5]
        unit = "AFY" if tail.startswith(" AFY") else "AF" if re.match(r" AF\b", tail) else "%" if re.match(r"\s*%", tail) else ""
        out.append(((m.start() + m.end()) / 2, tok, unit))
    return out


def _x(line: str, phrase: str, nth: int = 0) -> float | None:
    ms = [m for m in re.finditer(re.escape(phrase), line)]
    if len(ms) <= nth:
        return None
    m = ms[nth]
    return (m.start() + m.end()) / 2


def _edition(lines: list[str]) -> str:
    head = "\n".join(lines[:30])
    if "Trend DFC" in head:
        return "2016"
    if "Median Trend" in head:
        return "2026"
    if "Proposed" in head:
        return "2019"
    return "2020-2024"


def _anchors(lines: list[str], edition: str, first_row: int) -> dict[str, float]:
    """Column centres from the header's own words, by edition (the words sit on different lines in each)."""
    head = lines[:first_row]
    a: dict[str, float] = {}

    def find(name, phrase, nth=0, where=None):
        for ln in head:
            if where and not re.search(where, ln):
                continue
            x = _x(ln, phrase, nth)
            if x is not None:
                a[name] = x
                return
    if edition == "2016":
        W = r"Trend DFC"
        find("adopted_dfc", "DFC Adopted", where=W)
        find("trend", "Trend DFC")
        find("mag", "MAG", where=W)
        find("heup", "HEUP", where=W)
        find("op", "OP", where=W)
        find("total_permitted", "Total Permitted")
        find("production_prev_year", "Actual", where=W)
        find("available_for_permitting", "for", where=W)
        find("pending", "Applications", where=W)
        find("exempt_well_reserve", "Exempt Well", where=W)
        find("exempt_use_estimation", "2014", 1, where=W)
        find("available_exempt_use", "Available", 0, where=W)
    elif edition == "2026":
        W = r"Adopted\s+DFC Status"
        find("adopted_dfc", "Adopted", where=W)
        find("trend", "DFC Status")
        find("mag", "MAG", where=W)
        find("exempt_reservation", "Exempt", 0, where=W)
        find("exempt_use_estimation", "Exempt", 1, where=W)
        find("available_exempt_use", "Available", 0, where=W)
        find("total_permitted", "Permit", where=W)
        find("available_for_permitting", "Available", 1, where=W)
        find("heup", "HEUP")
        find("op", "OP", where=r"HEUP")
        find("pending", "Pending", where=r"Total\s+for\s+Pending")
        find("production_prev_year", "Production", where=r"Total\s+for\s+Pending")
    else:
        find("adopted_dfc", "DFC Adopted")
        find("mag", "MAG", where=r"MAG \*\*")
        find("heup", "HEUP", where=r"MAG \*\*")
        find("op", "OP", where=r"MAG \*\*")
        find("available_for_permitting", "for", where=r"MAG \*\*")
        find("total_permitted", "Total", where=r"DFC Adopted")
        find("pending", "Pending", where=r"DFC Adopted")
        yrs = next((ln for ln in head if re.search(r"^\s+20\d\d\s+20\d\d\s+Available", ln)), None)
        if yrs:
            ys = list(re.finditer(r"20\d\d", yrs))
            a["production_prev_year"] = (ys[0].start() + ys[0].end()) / 2
            a["production_ytd"] = (ys[1].start() + ys[1].end()) / 2
            if "Exempt" in yrs:
                a["exempt_well_reserve"] = _x(yrs, "Exempt") or 0.0
            if _x(yrs, "Available", 1) is not None:
                a["available_exempt_use"] = _x(yrs, "Available", 1) or 0.0
            lone = next((ln for ln in head if re.fullmatch(r"\s*20\d\d\s*", ln)), None)
            if lone:
                a["exempt_use_estimation"] = _x(lone, lone.strip()) or 0.0
        if edition == "2019":
            cp = next((ln for ln in head if "Proposed" in ln), None)
            if cp:
                a["mag"] = _x(cp, "Current") or a.get("mag", 0.0)
                a["mag_proposed"] = _x(cp, "Proposed") or 0.0
    return a


TOL = 15.0


def _assign(tokens: list[tuple[float, str, str]], anchors: dict[str, float], row: dict) -> list[str]:
    """Each numeric token to the nearest column centre not yet used on its line, left to right (where two wide values
    crowd, the text layer shifts them left of their headers); a token more than 15 columns from every free centre is
    listed, not kept. A second value printed under 'available for permitting' with an AF unit is the District's own
    note (the figure with exempt use instead of the reservation) and is kept under its own key."""
    stray = []
    used: set[str] = set()
    for x, tok, unit in sorted(tokens):
        if unit == "%":
            row.setdefault("share_pct_as_printed", []).append(_val(tok))
            continue
        free = [k for k in anchors if k not in used]
        if not free:
            stray.append(tok)
            continue
        name = min(free, key=lambda k: abs(anchors[k] - x))
        if abs(anchors[name] - x) > TOL:
            stray.append(tok)
            continue
        used.add(name)
        if name in row and row[name] is not None:
            if name == "available_for_permitting" and unit == "AF":
                row["available_for_permitting_with_exempt_use_af_as_noted"] = _val(tok)
            else:
                stray.append(f"{tok} (a second value under {name})")
            continue
        row[name] = _val(tok)
    return stray


_MONTHS = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "May": "May", "Jun": "June", "Jul": "July", "Aug": "August", "Sep": "September", "Oct": "October", "Nov": "November", "Dec": "December"}


def parse_page(page: str, fiscal_year: int) -> dict:
    lines = page.split("\n")
    # the Trinity block starts at its title (the 2026 edition prints an Edwards block above it)
    t0 = next((i for i, ln in enumerate(lines) if re.search(r"Trinity Aquifer Status Report", ln)), 0)
    body = lines[t0:]
    edition = _edition(body)
    rows_at = [i for i, ln in enumerate(body) if _LABEL.match(ln)]
    if not rows_at:
        return {"edition": edition, "refused": "no layer row under the title"}
    first_row = rows_at[0]
    anchors = _anchors(body, edition, first_row)
    if len(anchors) < 5:
        return {"edition": edition, "refused": f"the header's column words were not found ({sorted(anchors)})"}
    title = body[0].strip()
    m = re.search(r"Status Report\s*[–-]\s*([A-Z][a-z]+ 20\d\d)", title)
    if m:
        as_of = m.group(1)
    else:
        m2 = re.search(r"^\s*([A-Z][a-z]{2})-(\d\d)\b", lines[0])
        as_of = f"{_MONTHS.get(m2.group(1), m2.group(1))} 20{m2.group(2)}" if m2 else None
    foot = next((mm.group(1) for ln in lines if (mm := re.search(r"Clearwater UWCD Status Report\s*[–-]?\s*([A-Z][a-z]+ \d{1,2}, 20\d\d)", ln))), None)
    horizon = next((int(mm.group(1)) for ln in lines if (mm := re.search(r"look in the future \((\d+) years\)", ln))), None)
    layers: dict[str, dict] = {}
    totals: dict = {}
    notes: list[str] = []
    for k, i in enumerate(rows_at):
        lm = _LABEL.match(body[i])
        lab = lm.group(1) if lm else "Total"
        key = LAYERS.get(lab.lower(), "Total" if lab.lower().startswith("total") else lab)
        if key == "Total":
            j = i + 1
            while j < len(body) and j < i + 4 and not re.search(r"^\s*\*|Desired Future|Modeled Available|Pending [Aa]pplications", body[j]):
                j += 1
        else:
            j = rows_at[k + 1] if k + 1 < len(rows_at) else min(len(body), i + 8)
        seg = body[i:j]
        row: dict = {}
        stray: list[str] = []
        if key != "Total":
            for ln in seg:
                for mm in _FTYR.finditer(ln):
                    x = (mm.start() + mm.end()) / 2
                    which = "adopted_dfc_ft_per_yr" if "trend" not in anchors or abs(x - anchors["adopted_dfc"]) <= abs(x - anchors["trend"]) else "trend_ft_per_yr"
                    if which in row:
                        stray.append(f"{mm.group()} (a second {which})")
                    else:
                        row[which] = float(mm.group(1))
                for mm in _FTYRS.finditer(ln):
                    row["adopted_dfc_total_ft"] = float(mm.group(1))
                    row["adopted_dfc_over_years"] = int(mm.group(2))
                if edition == "2016":
                    for mm in _FT.finditer(ln):
                        row["trend_ft_per_yr"] = float(mm.group(1))
                    w = _WINDOW.search(ln)
                    if w:
                        row["trend_window_as_printed"] = w.group()
            if re.search(r"\bNA\b", "\n".join(seg)) and key == "Paluxy":
                row["adopted_dfc_as_printed"] = "NA"
            # the values sit on one line (the line with the most numeric tokens); the production totals printed above the
            # Total row (2019 edition on) sit on their own line under the production columns and belong to the totals
            scored = [(len(_tokens(ln)), n, ln) for n, ln in enumerate(seg)]
            main_n = max(scored, key=lambda t: (t[0], -t[1]))[1] if scored else 0
            prod_cols = [c for c in ("production_prev_year", "production_ytd") if c in anchors]

            def _prod_only(toks):
                nums = [t for t in toks if t[2] != "%"]
                return bool(prod_cols) and bool(nums) and all(min(abs(x - anchors[c]) for c in prod_cols) <= TOL for x, _, _ in nums)
            prod_lines = [n for n, ln in enumerate(seg) if n != main_n and _tokens(ln) and _prod_only(_tokens(ln))]
            main_has_prod = any(min(abs(x - anchors[c]) for c in prod_cols) <= TOL for x, _, _ in _tokens(seg[main_n])) if prod_cols and seg else False
            # the production totals printed above the Total row sit on their own line under the production columns: the last
            # such line in the Hosston block is the totals' where the layer's main line already carries its production (2019–2024)
            # or where more than one such line is printed (2026: each layer's production on its own line, the totals' last)
            totals_line = prod_lines[-1] if key == "Hosston" and prod_lines and (main_has_prod or len(prod_lines) >= 2) else None
            for n, ln in enumerate(seg):
                toks = _tokens(ln)
                if not toks:
                    continue
                if n == totals_line or (key == "Hosston" and all(u == "%" for _, _, u in toks)):
                    # the production totals' line, and (2026 edition) the share line printed below the last layer, belong to the totals
                    _assign(toks, anchors, totals)
                    continue
                stray += _assign(toks, anchors, row)
            if "mag" in row:
                row["mag_af"] = row.pop("mag")
            layers[key] = row
        else:
            for ln in seg:
                stray += _assign(_tokens(ln), anchors, totals)
            if "mag" in totals:
                totals["mag_af"] = totals.pop("mag")
            pcts = [float(mm.group(1)) for ln in seg for mm in re.finditer(r"\((\d+\.\d+)%\)", ln)]
            if pcts:
                totals["production_share_of_permitted_pct_as_printed"] = pcts
            if "share_pct_as_printed" in totals:
                totals["production_share_of_permitted_pct_as_printed"] = totals.pop("share_pct_as_printed")
        if stray:
            notes.append(f"FY{fiscal_year} {key}: not kept — {stray}")
    for lay in layers.values():
        lay.pop("share_pct_as_printed", None)
    ytd = next((mm.group(1) for ln in body[:first_row] if (mm := re.search(r"([\d,]+\.\d+)\s*[Aa]c-?[Ff]t", ln))), None)
    share = next((mm.group(1) for ln in body[:first_row] if (mm := re.search(r"(\d+\.\d+)%", ln))), None)
    checks = _sums(layers, totals)
    return {"edition": edition, "title_as_printed": title, "status_as_of": as_of, "status_date_as_printed": foot, "dfc_horizon_years_as_printed": horizon,
            "anchors": {k: round(v, 1) for k, v in anchors.items()}, "layers": layers, "totals": totals, "checks": checks,
            "header_ytd_production_af": _val(ytd) if ytd else None, "header_share_pct": float(share) if share else None, "notes": notes}


SUMMED = ("mag_af", "mag_proposed", "heup", "op", "total_permitted", "production_prev_year", "production_ytd", "available_for_permitting", "pending",
          "exempt_well_reserve", "exempt_use_estimation", "available_exempt_use", "exempt_reservation")


def _sums(layers: dict, totals: dict) -> dict:
    """The layers summed against the District's own Total row, column by column (to 0.05, or 1 for the whole-number columns)."""
    out = {"agree": [], "differ": [], "no_total_printed": []}
    for col in SUMMED:
        vals = [lay.get(col) for lay in layers.values() if lay.get(col) is not None]
        if not vals:
            continue
        if totals.get(col) is None:
            out["no_total_printed"].append(col)
            continue
        tol = 1.0 if col in ("mag_af", "mag_proposed", "exempt_well_reserve", "exempt_use_estimation", "available_exempt_use", "exempt_reservation") else 0.05
        d = round(sum(vals) - totals[col], 2)
        (out["agree"] if abs(d) <= tol else out["differ"]).append(col if abs(d) <= tol else {"column": col, "layers_sum": round(sum(vals), 2), "total_printed": totals[col], "difference": d})
    return out


def parse_edwards(page: str) -> dict | None:
    """The 2026 edition's Edwards (BFZ) block: the spring-flow condition, the current 5-day average as of a date, the MAG and
    the exempt and permit figures on its one value line."""
    lines = page.split("\n")
    i0 = next((i for i, ln in enumerate(lines) if re.search(r"Edwards \(BFZ\) Aquifer Status Report", ln)), None)
    if i0 is None:
        return None
    i1 = next((i for i, ln in enumerate(lines) if re.search(r"Trinity Aquifer Status Report", ln) and i > i0), len(lines))
    seg = lines[i0:i1]
    text = "\n".join(seg)
    hdr = next((ln for ln in seg if re.search(r"Adopted\s+DFC Status", ln)), None)
    if not hdr:
        return None
    a = {"adopted_dfc": _x(hdr, "Adopted"), "current": _x(hdr, "DFC Status"), "mag": _x(hdr, "MAG"), "exempt_reservation": _x(hdr, "Exempt", 0), "exempt_use_estimation": _x(hdr, "Exempt", 1),
         "available_exempt_use": _x(hdr, "Available", 0), "total_permitted": _x(hdr, "Permit"), "available_for_permitting": _x(hdr, "Available", 1)}
    h2 = next((ln for ln in seg if "HEUP" in ln), "")
    a["heup"] = _x(h2, "HEUP")
    a["op"] = _x(h2, "OP")
    a = {k: v for k, v in a.items() if v is not None}
    out: dict = {"aquifer": "Edwards (BFZ)"}
    asof = re.search(r"(\d\d/\d\d/\d\d)", text)
    out["current_as_of"] = asof.group(1) if asof else None
    flows = []
    for i, ln in enumerate(seg[:-1]):
        mv = re.match(r"^\s*(?:[A-Za-z()]+\s+)?(\d[\d,]*\.?\d*)\s+(\d[\d,]*\.?\d*)(?=\s{3,}|\s*$)", ln)
        mu = re.match(r"^\s*(AF/month|CFS)\s+(AF/month|CFS)\b", seg[i + 1])
        if mv and mu:
            flows.append({"adopted_minimum": _val(mv.group(1)), "current_5_day_average": _val(mv.group(2)), "unit": mu.group(1) if mu.group(1) == mu.group(2) else f"{mu.group(1)}/{mu.group(2)}"})
    out["spring_flow"] = flows
    row: dict = {}
    stray: list[str] = []
    for ln in seg:
        if re.search(r"AF/month|CFS|Aquifer|Status|Adopted|Minimum|HEUP|Pending|desired|conditions|Edwards|District|reductions", ln):
            continue
        toks = _tokens(ln)
        if len(toks) >= 5:
            stray += _assign(toks, a, row)
    if "mag" in row:
        row["mag_af"] = row.pop("mag")
    # a production figure printed far to the right of the block's columns (under the page's 'Permitted Production 2025' heading)
    far = max(a.values()) + 15
    for ln in seg:
        for x, tok, unit in _tokens(ln):
            if x > far and unit in ("AF", "AFY"):
                row.setdefault("production_prev_year", _val(tok))
    out["figures"] = row
    out["stray"] = stray
    out["statement_as_printed"] = " ".join(x.strip() for x in seg if x.strip().startswith("The desired future condition of the Edwards"))[:400] or None
    m = re.search(r"GAM Run (\d\d-\d\d\d)", text)
    out["mag_run_as_printed"] = m.group(1) if m else None
    return out


def documents() -> list[tuple[dict, str]]:
    import build_district_water_quality as wq  # noqa: PLC0415
    return wq._registry_documents("Clearwater", RAW, label_re=r"FY 20\d\d Annual Report")


def read_all() -> list[dict]:
    out = []
    for rec, text in documents():
        fym = re.search(r"20\d\d", rec["label"] or "")
        if not fym:
            continue
        fy = int(fym.group())
        pages = text.split("\f")
        hit = [(i + 1, p) for i, p in enumerate(pages) if re.search(r"Trinity Aquifer Status Report", p) and re.search(r"ft/yr", p) and re.search(r"Glen|Hensell|Hosston", p)]
        d = dict(rec)
        d["fiscal_year"] = fy
        if not hit:
            mention = any(re.search(r"Trinity Aquifer Status Report", p) for p in pages)
            d["refused"] = (f"FY{fy}: the report names its Trinity Aquifer Status Report appendix but its text layer prints no status table (a picture)" if mention
                            else f"FY{fy}: no Trinity Aquifer Status Report in the text layer")
            out.append(d)
            continue
        pno, page = hit[0]
        d["page"] = pno
        d["status"] = parse_page(page, fy)
        d["edwards"] = parse_edwards(page)
        if len(hit) > 1:
            d["other_pages_with_the_title"] = [p for p, _ in hit[1:]]
        out.append(d)
    return out


if __name__ == "__main__":
    import json
    for d in read_all():
        if d.get("refused"):
            print(d["label"], "|", d["refused"]); continue
        s = d["status"]
        print(d["label"], "| page", d["page"], "|", s["edition"], "|", s["status_as_of"], "|", s["status_date_as_printed"], "| horizon", s["dfc_horizon_years_as_printed"], "| header", s["header_ytd_production_af"], s["header_share_pct"], "| checks", json.dumps(s["checks"]))
        for k, v in s["layers"].items():
            print("   ", k, json.dumps(v))
        print("    Total", json.dumps(s["totals"]))
        if s["notes"]: print("    NOTES", s["notes"])
        if d.get("edwards"): print("    EDWARDS", json.dumps(d["edwards"])[:600])
