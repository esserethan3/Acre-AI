#!/usr/bin/env python3
"""
lgs_courtindex — the clerk's probate index and district civil index (Excel workbooks on the vendor's
drive) read into the two files the records desk ties to tracts by name:
    python3 platform/etl/lgs_courtindex.py --county Martin \
        --probate "cad_local/raw/martin/Probate Index" --civil "cad_local/raw/martin/DCM Index"
writes cad_local/<County>.probate.json and cad_local/<County>.court.json.

Probate: every cause but guardianships (GS), which concern a living person's care and say nothing
about land; the newest "PROBATE INDEX THRU <date>" workbook is the whole index to that date.
District civil: only the suit types that concern land (real property, title, trespass to try title,
tax suits, condemnation, partition, declaratory judgments, injunctions, foreclosure, liens, leases,
easements, forcible detainer); divorces, custody, protective orders, injuries and debts are left
out. The plaintiff-sorted and defendant-sorted workbooks list the same causes; a cause is kept once
per plaintiff-defendant pair.
"""
from __future__ import annotations
import argparse, datetime, glob, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROBATE_TYPES = {"PRB": "probate", "MT": "muniment of title", "SE": "small estate", "DB": "probate (DB)", "TB": "probate (TB)", "EP": "probate (EP)"}
LAND = re.compile(r"real prop|tax|trespass|title|condemn|eminent|partition|declarat|injunct|foreclos|lien|mineral|oil|gas\b|lease|"
                  r"easement|boundar|water|quiet|deed|land|property|royalt|pipeline|survey|adverse|forcible|evict|detainer", re.I)


NOT_LAND = re.compile(r"IV-?D|child|support|custody|divorce|protect", re.I)   # "Title IV-D" is a child-support case


def _iso(v) -> str | None:
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.strftime("%Y-%m-%d")
    s = str(v or "").strip()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", s)
    if m:
        y = int(m.group(3)); y += 1900 if y < 100 and y > 30 else (2000 if y < 100 else 0)
        return f"{y:04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return s or None


def _s(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()


def _rows(path: str) -> tuple[list[str], list[tuple]]:
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = [r for r in ws.iter_rows(values_only=True) if r and any(c is not None and str(c).strip() for c in r)]
    return [_s(h).lower() for h in rows[0]], rows[1:]


def probate(folder: str) -> list[dict]:
    files = sorted(glob.glob(os.path.join(folder, "*.xlsx")), key=lambda f: _thru(f))
    if not files: return []
    hdr, rows = _rows(files[-1])
    col = {h: i for i, h in enumerate(hdr)}
    out = []
    for r in rows:
        g = lambda k: r[col[k]] if k in col and col[k] < len(r) else None
        code = _s(g("type")).upper()
        if code == "GS" or not _s(g("name")):
            continue
        out.append({"cause": _s(g("cause no")), "name": _s(g("name")), "type": code or None, "kind": PROBATE_TYPES.get(code, "probate"),
                    "filed": _iso(g("date")), "order": _iso(g("order date")), "minutes": _s(g("vol-page")) or None,
                    "source": os.path.basename(files[-1])})
    return out


def _thru(path: str) -> str:
    m = re.search(r"(\d{2})-(\d{2})-(\d{4})", os.path.basename(path))
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else ""


def civil(folder: str) -> list[dict]:
    seen, out = set(), []
    for f in sorted(glob.glob(os.path.join(folder, "*.xlsx"))):
        hdr, rows = _rows(f)
        ix = lambda *names: next((i for i, h in enumerate(hdr) if h in names), None)
        c_no, c_pl, c_df, c_ty, c_dp, c_vp = ix("cause #", "file no"), ix("plaintiff"), ix("defendant"), ix("suit type"), ix("disposition"), ix("vol-page")
        c_dt = ix("date filed", "nedy")                  # the 1980-1994 workbook's filed-date column is headed "nedy"
        for r in rows:
            g = lambda i: r[i] if i is not None and i < len(r) else None
            suit = _s(g(c_ty))
            if not suit or not LAND.search(suit) or NOT_LAND.search(suit):
                continue
            key = (_s(g(c_no)), _s(g(c_pl)).upper(), _s(g(c_df)).upper())
            if not key[0] or key in seen:
                continue
            seen.add(key)
            out.append({"cause": key[0], "plaintiff": _s(g(c_pl)) or None, "defendant": _s(g(c_df)) or None, "filed": _iso(g(c_dt)),
                        "suit_type": suit, "disposition": _s(g(c_dp)) or None, "minutes": _s(g(c_vp)) or None, "source": os.path.basename(f)})
    out.sort(key=lambda c: (c["filed"] or "", c["cause"]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--probate"); ap.add_argument("--civil")
    a = ap.parse_args()
    if a.probate:
        p = probate(a.probate)
        json.dump(p, open(os.path.join(ROOT, "cad_local", f"{a.county}.probate.json"), "w"), indent=0)
        print(f"probate: {len(p):,} causes (guardianships left out)")
    if a.civil:
        c = civil(a.civil)
        json.dump(c, open(os.path.join(ROOT, "cad_local", f"{a.county}.court.json"), "w"), indent=0)
        print(f"district civil: {len(c):,} land causes (plaintiff-defendant pairs)")


if __name__ == "__main__":
    main()
