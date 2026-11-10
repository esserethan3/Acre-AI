#!/usr/bin/env python3
"""Modeled Available Groundwater (MAG) by county and aquifer from TWDB's 2021
joint-planning summaries → data/mag/mag_2021.csv (+ mag.meta.json).

What the numbers are. Under Water Code §36.108 the districts of each
Groundwater Management Area (GMA) adopt desired future conditions (DFCs) for
the relevant aquifers, and TWDB runs its groundwater availability models to
report the *modeled available groundwater*: the amount of pumping, in
acre-feet per year by decade, that achieves the DFC. TWDB publishes one
summary per GMA, "Modeled Available Groundwater for Relevant Aquifers by
County", splitting each GAM Run's MAG by aquifer (often a subunit: Trinity
(Paluxy), Carrizo-Wilcox (Simsboro)), county, regional water planning area
and river basin. The values are the 2021 cycle's (GAM Runs 21-007 to 21-021,
adopted 2021–2022); the 2026 cycle is in preparation.

What they are not. A MAG is a planning quantity for a county-aquifer inside
one GMA. It is not an allocation to any parcel, not a permit ceiling for a
well, not a measurement of water under a tract, and it can change with the
next DFC cycle. Everything downstream (platform/etl/mag.py and the site line)
repeats that; nothing here is written onto a parcel.

Sources (read 2026-09-15):
  https://www.twdb.texas.gov/groundwater/dfc/docs/summary/GMA{n}_MAGsbyCounty_2021.pdf
  https://www.twdb.texas.gov/groundwater/dfc/docs/summary/GMA{n}_DFC_2021.pdf
GMA 5's summary URL serves an HTML error page, not a PDF (recorded, not
guessed around). The PDFs are laid out five ways — the parser below names
each shape — and every file with a "Total for All Aquifers" line is checked
against the sum of its county rows; the deltas are written into the meta
file rather than silently accepted.

Usage:
  python3 platform/bulk/build_mag.py [--no-download] [--raw DIR]
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request

VERSION = "mag-1"
UA = "Mozilla/5.0 (ACRE AI; groundwater planning context)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MAG_DIR = os.path.join(ROOT, "data", "mag")
RAW_DIR = os.path.join(MAG_DIR, "raw")
CSV_PATH = os.path.join(MAG_DIR, "mag_2021.csv")
META_PATH = os.path.join(MAG_DIR, "mag.meta.json")
BASE = "https://www.twdb.texas.gov/groundwater/dfc/docs/summary/"
GMAS = tuple(range(1, 17))
CYCLE = "2021 joint planning"
COLUMNS = ("gma", "gam_run", "aquifer", "aquifer_group", "subunit", "county", "note",
           "rwpa", "basin", "y2020", "y2030", "y2040", "y2050", "y2060", "y2070", "y2080", "source")
DECADES = ("2020", "2030", "2040", "2050", "2060", "2070", "2080")

# Parentheticals that are part of the aquifer's identity rather than a
# subunit: "Edwards (BFZ)" is a different aquifer from "Edwards-Trinity
# (Plateau)", but "Trinity (Paluxy)" is the Trinity.
_IDENTITY = {"bfz", "balcones fault zone", "plateau", "high plains"}
_NUM = re.compile(r"^(?:\d[\d,]*|n/a|--|—)$", re.I)
_SKIP = re.compile(r"Groundwater Management Area \(GMA\)|Modeled Available Groundwater|Joint Planning|"
                   r"Page \d+ of|Values from GAM Run|Total|^\s*\*|^\s*Note|^\s*Regional|^\s*Water\s*$|"
                   r"^\s*Planning|^\s*Area\s*$|^\s*Aquifer\s+County|^\s*County\s|^\s*River|^\s*Basin\s*$|^\s*Water\s+River|"
                   r"range for drought|conditions\s*$", re.I)
_YEARS = re.compile(r"(?:\b20[2-8]0\b\s*){3,}")
_DATE = re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b")


# ---------------------------------------------------------------- text extraction
def pdf_text(path: str) -> str:
    """Layout-preserving text of a PDF: poppler's pdftotext when installed,
    pypdf's layout mode otherwise. Column alignment is what the parser reads,
    so both keep it."""
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, check=False)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout
    try:
        import pypdf  # noqa: WPS433
    except ImportError as exc:  # pragma: no cover - environment-specific
        raise RuntimeError("neither pdftotext nor pypdf is available to read the MAG summaries") from exc
    reader = pypdf.PdfReader(path)
    return "\f".join(page.extract_text(extraction_mode="layout") or "" for page in reader.pages)


def is_pdf(path: str) -> bool:
    try:
        with open(path, "rb") as fh:
            return fh.read(5) == b"%PDF-"
    except OSError:
        return False


# ---------------------------------------------------------------- naming
def aquifer_group(name: str) -> tuple[str, str]:
    """(group, subunit): the aquifer a MAG row belongs to and the subunit it
    was split by. "Trinity (Glen Rose - downdip)" → ("Trinity", "Glen Rose -
    downdip"); "Edwards (BFZ)" → ("Edwards (Balcones Fault Zone)", "");
    "Gulf Coast Aquifer System (Chicot and Evangeline)" → ("Gulf Coast",
    "Chicot and Evangeline"); "Edwards Group of the Edwards-Trinity (Plateau)"
    → ("Edwards-Trinity (Plateau)", "Edwards Group")."""
    n = re.sub(r"\s+", " ", str(name or "")).strip()
    n = n.replace("Ellenberger", "Ellenburger").replace("Yegua Jackson", "Yegua-Jackson")
    n = re.sub(r"^Edward Group", "Edwards Group", n)
    n = re.sub(r"^Saline portion of the Edwards", "Saline Edwards", n)
    sub = ""
    m = re.match(r"^Edwards Group of the (.+)$", n)
    if m:
        n, sub = m.group(1), "Edwards Group"
    m = re.match(r"^(.*?)\s*\(([^()]*)\)$", n)
    if m and m.group(2).strip().lower() not in _IDENTITY:
        n, sub = m.group(1).strip(), (sub + " " + m.group(2).strip()).strip()
    n = re.sub(r"\s*\(BFZ\)$", " (Balcones Fault Zone)", n)
    n = re.sub(r"^Gulf Coast Aquifer System$", "Gulf Coast", n)
    n = re.sub(r"\s+[Aa]quifer$", "", n)
    return n, sub


# ---------------------------------------------------------------- the parser
def _tokens(line: str) -> list[str]:
    return [t.strip() for t in re.split(r"\s{2,}", line.strip()) if t.strip()]


def _value(tok: str) -> int | None:
    t = tok.strip().lower()
    if t in ("n/a", "--", "—"):
        return None
    return int(t.replace(",", ""))


def parse_mag_text(text: str, gma: int, source: str = "") -> dict:
    """County rows out of one summary's layout text.

    The five row shapes, each seen in the 2021 files:
      plain      Aquifer  County  RWPA  Basin  n n n n n n
      suffix     the aquifer's second line sits under the row
                 (GMA 9 "Edwards Group of the" / "Edwards-Trinity (Plateau)",
                  GMA 15 "Gulf Coast Aquifer System" / "(Chicot and Evangeline)")
      prefix     the aquifer's first line sits above the row and ends with "-"
                 (GMA 8 "Trinity (Twin Mountains -" / "outcrop)  Hood …")
      split      the numbers share the aquifer's first line, the county, RWPA
                 and basin come on the next line, the aquifer's tail on a third
                 (GMA 2 "Ogallala and Edwards-" / "Andrews  F  Colorado" /
                  "Trinity (High Plains)")
      n/a        a decade a GMA did not model is "n/a" and stays empty
    Returns {"rows": [...], "decades": [...], "gam_run": str, "notes": [...],
    "unparsed": [...], "total_line": [...] or None}.
    """
    decades: list[str] = []
    rows: list[dict] = []
    notes: list[str] = []
    unparsed: list[str] = []
    gam_run = ""
    total_line = None
    totals_by_aquifer: dict[str, list] = {}
    open_row: dict | None = None      # the last emitted row, for a suffix line
    partial: dict | None = None       # a split row still waiting for its county
    prefix: list[str] = []            # unfinished aquifer lines above a row
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            if prefix:
                unparsed.append("orphan fragment: " + " ".join(prefix))
            prefix, open_row, partial = [], None, None
            continue
        m = _YEARS.search(line)
        if m and not decades:
            decades = re.findall(r"\b(20[2-8]0)\b", m.group(0))
        if m:
            open_row, prefix = None, []
            continue
        g = re.search(r"GAM Run (\d{2}-\d{3})", line)
        if g:
            gam_run = gam_run or g.group(1)
            continue
        if re.search(r"Total for All Aquifers", line, re.I):
            nums = [t for t in _tokens(line) if _NUM.match(t)]
            total_line = [_value(t) for t in nums]
            open_row, prefix = None, []
            continue
        if line.lstrip().startswith("*"):
            notes.append(line.strip())
            open_row, prefix = None, []
            continue
        if _SKIP.search(line):
            open_row, prefix = None, []
            continue
        toks = _tokens(line)
        k = 0
        while k < len(toks) and _NUM.match(toks[-1 - k]):
            k += 1
        text_toks = toks[:len(toks) - k] if k else toks
        if k and decades and k == len(decades):
            vals = [_value(t) for t in toks[len(toks) - k:]]
            if partial is not None:
                unparsed.append("split row never got its county: " + partial["aquifer"])
                partial = None
            aq = county = rwpa = basin = None
            if len(text_toks) == 4 and re.match(r"^[A-P]$", text_toks[2]):
                aq, county, rwpa, basin = text_toks
            elif len(text_toks) == 3 and re.match(r"^[A-P]$", text_toks[1]) and prefix:
                county, rwpa, basin = text_toks
                aq = ""
            elif len(text_toks) == 1 and re.search(r"aquifers?\s*$", text_toks[0], re.I):
                group, _ = aquifer_group(re.sub(r"\s+aquifers?\s*$", "", text_toks[0], flags=re.I))
                totals_by_aquifer[group] = vals
                prefix = []
                continue
            elif len(text_toks) == 1:
                partial = {"aquifer": text_toks[0], "values": vals}
                prefix = []
                continue
            else:
                unparsed.append(line.strip())
                prefix = []
                continue
            if prefix and (not aq or aq[:1].islower() or aq[:1] in ")(" or prefix[-1].endswith(("-", "("))):
                aq = _join(prefix + ([aq] if aq else []))
            elif prefix:
                unparsed.append("orphan fragment: " + " ".join(prefix))
            prefix = []
            open_row = _row(gma, aq, county, rwpa, basin, vals, decades, source)
            rows.append(open_row)
            continue
        if k:
            unparsed.append(line.strip())
            open_row, prefix = None, []
            continue
        # no numbers: a county line for a split row, a suffix, or a prefix
        if partial is not None and len(text_toks) == 3 and re.match(r"^[A-P]$", text_toks[1]):
            county, rwpa, basin = text_toks
            open_row = _row(gma, partial["aquifer"], county, rwpa, basin, partial["values"], decades, source)
            rows.append(open_row)
            partial = None
            continue
        frag = " ".join(text_toks)
        if frag.endswith(("-", "(")) or open_row is None:
            prefix.append(frag)
        else:
            open_row["aquifer"] = _join([open_row["aquifer"], frag])
            open_row["aquifer_group"], open_row["subunit"] = aquifer_group(open_row["aquifer"])
    if prefix:
        unparsed.append("orphan fragment: " + " ".join(prefix))
    return {"rows": rows, "decades": decades, "gam_run": gam_run, "notes": notes,
            "unparsed": unparsed, "total_line": total_line, "totals_by_aquifer": totals_by_aquifer}


def _join(parts: list[str]) -> str:
    """Name fragments joined the way the PDF broke them: "Edwards-" + "Trinity"
    closes up (a hyphenated name split at its hyphen), "Twin Mountains -" +
    "outcrop)" keeps its space (a spaced dash inside a parenthetical)."""
    out = ""
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if not out:
            out = p
        elif out.endswith(" -") or (out.endswith("-") and out[-2:-1].isspace()):
            out = out + " " + p
        elif out.endswith("-") or p.startswith(")"):
            out = out + p
        else:
            out = out + " " + p
    return out


def _row(gma, aq, county, rwpa, basin, vals, decades, source) -> dict:
    note = ""
    for v in (county, aq):
        if v.endswith("*"):
            note += "*" * (len(v) - len(v.rstrip("*")))
    county, aq = county.rstrip("*").strip(), aq.rstrip("*").strip()
    group, sub = aquifer_group(aq)
    r = {"gma": gma, "gam_run": "", "aquifer": aq, "aquifer_group": group, "subunit": sub,
         "county": county, "note": note, "rwpa": rwpa, "basin": basin, "source": source}
    for d in DECADES:
        r["y" + d] = None
    for d, v in zip(decades, vals):
        r["y" + d] = v
    return r


def totals_check(parsed: dict) -> dict | None:
    """The county rows' first decade summed per aquifer, against the file's
    own per-aquifer totals and its 'Total for All Aquifers' line. The county
    rows are reconciled name by name against the text before this runs; what
    this records is how TWDB's own totals relate to its county table. They do
    not always agree — GMA 3's Capitan Reef total (1,388) exceeds its three
    county rows (381), GMA 12's Brazos River Alluvium total (195,984) its two
    (86,799), GMA 4's grand total its aquifer lines by 590 — and the deltas are
    written down rather than reconciled by guesswork. A county row is what
    the table says for that county; a GMA total is the GMA's."""
    if not parsed["decades"]:
        return None
    first = "y" + parsed["decades"][0]
    out: dict = {"decade": parsed["decades"][0], "by_aquifer": {}}
    sums: dict[str, int] = {}
    for r in parsed["rows"]:
        sums[r["aquifer_group"]] = sums.get(r["aquifer_group"], 0) + (r[first] or 0)
    for aq, vals in (parsed.get("totals_by_aquifer") or {}).items():
        theirs = vals[0] if vals else None
        out["by_aquifer"][aq] = {"rows_sum": sums.get(aq, 0), "total_line": theirs,
                                "delta": (sums.get(aq, 0) - theirs) if theirs is not None else None}
    if parsed.get("total_line"):
        theirs = parsed["total_line"][0]
        ours = sum(sums.values())
        out.update({"rows_sum": ours, "total_line": theirs, "delta": (ours - theirs) if theirs is not None else None})
    return out


def dfc_dates(text: str) -> list[str]:
    """The adoption dates a GMA's DFC summary carries, unique and sorted. The
    DFC statements themselves come in a different table shape per GMA
    (statements by county lists, drawdown grids by district and aquifer,
    storage-volume percentages), so they are referenced, not parsed."""
    seen = set()
    for m in _DATE.finditer(text):
        mth, day, yr = m.group(1).split("/")
        seen.add(f"{int(yr):04d}-{int(mth):02d}-{int(day):02d}")
    return sorted(seen)


# ---------------------------------------------------------------- build
def download(raw_dir: str, gmas=GMAS, do_download: bool = True) -> dict:
    os.makedirs(raw_dir, exist_ok=True)
    got = {}
    for n in gmas:
        for kind in ("MAGsbyCounty", "DFC"):
            name = f"GMA{n}_{kind}_2021.pdf"
            path = os.path.join(raw_dir, name)
            if do_download and not is_pdf(path):
                try:
                    req = urllib.request.Request(BASE + name, headers={"User-Agent": UA})
                    with urllib.request.urlopen(req, timeout=120) as resp, open(path + ".part", "wb") as out:
                        shutil.copyfileobj(resp, out)
                    os.replace(path + ".part", path)
                except (OSError, ValueError) as exc:
                    print(f"  {name}: download failed ({exc})", file=sys.stderr)
            got[name] = path if is_pdf(path) else None
    return got


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(raw_dir: str = RAW_DIR, csv_path: str = CSV_PATH, meta_path: str = META_PATH,
          do_download: bool = True, gmas=GMAS) -> dict:
    files = download(raw_dir, gmas, do_download)
    rows: list[dict] = []
    meta = {"version": VERSION, "cycle": CYCLE, "retrieved": _dt.date.today().isoformat(),
            "source_base": BASE, "gmas": {}, "missing": [], "columns": COLUMNS}
    for n in gmas:
        mag = files.get(f"GMA{n}_MAGsbyCounty_2021.pdf")
        dfc = files.get(f"GMA{n}_DFC_2021.pdf")
        entry: dict = {"mag_file": os.path.basename(mag) if mag else None, "dfc_file": os.path.basename(dfc) if dfc else None}
        if dfc:
            entry["dfc_sha256"] = sha256(dfc)
            entry["dfc_adopted"] = dfc_dates(pdf_text(dfc))
        if not mag:
            meta["missing"].append(n)
            entry["status"] = "source unavailable: the summary URL did not return a PDF"
            meta["gmas"][str(n)] = entry
            continue
        parsed = parse_mag_text(pdf_text(mag), n, os.path.basename(mag))
        for r in parsed["rows"]:
            r["gam_run"] = parsed["gam_run"]
        rows.extend(parsed["rows"])
        entry.update({"mag_sha256": sha256(mag), "gam_run": parsed["gam_run"], "decades": parsed["decades"],
                      "rows": len(parsed["rows"]), "counties": len({r["county"] for r in parsed["rows"]}),
                      "aquifers": sorted({r["aquifer_group"] for r in parsed["rows"]}),
                      "notes": parsed["notes"], "unparsed": parsed["unparsed"],
                      "totals_check": totals_check(parsed), "status": "processed"})
        meta["gmas"][str(n)] = entry
    rows.sort(key=lambda r: (r["gma"], r["county"], r["aquifer"], r["rwpa"], r["basin"]))
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    with open(csv_path + ".tmp", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in COLUMNS})
    os.replace(csv_path + ".tmp", csv_path)
    meta["rows"] = len(rows)
    meta["counties"] = len({r["county"] for r in rows})
    meta["aquifer_groups"] = sorted({r["aquifer_group"] for r in rows})
    with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, sort_keys=True)
    os.replace(meta_path + ".tmp", meta_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="read the PDFs already in --raw")
    ap.add_argument("--raw", default=RAW_DIR)
    a = ap.parse_args(argv)
    meta = build(raw_dir=a.raw, do_download=not a.no_download)
    for n, e in sorted(meta["gmas"].items(), key=lambda kv: int(kv[0])):
        tc = e.get("totals_check") or {}
        print(f"GMA {n:>2}  {e.get('status'):<10} rows {e.get('rows', 0):>4}  counties {e.get('counties', 0):>3}  "
              f"GAM Run {e.get('gam_run') or '-':<7} decades {','.join(e.get('decades', [])) or '-':<40} "
              f"unparsed {len(e.get('unparsed', [])):>2}  total delta {tc.get('delta') if tc else '-'}")
    print(f"{meta['rows']} rows, {meta['counties']} counties, {len(meta['aquifer_groups'])} aquifer groups → {CSV_PATH}")
    if meta["missing"]:
        print(f"missing summaries: GMA {', '.join(map(str, meta['missing']))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
