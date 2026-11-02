#!/usr/bin/env python3
"""
lgs_causes — every cause in the clerk's probate and district civil indexes, accounted for, with
where its orders were entered in the minutes volumes.
    python3 platform/etl/lgs_causes.py --county Martin
Reads every workbook the county delivered: the probate index snapshots ("PROBATE INDEX THRU <date>"),
the older probate minutes index ("Probate Minutes/OLD PRB MINUTES INDEX", 2011 to 2015), and the
five district civil workbooks (1980-1994, and 1995 on sorted by plaintiff and by defendant).
Writes data/records/<county>/court_index/causes.jsonl.gz (one line a cause, or for a civil cause a
plaintiff-defendant pair) and summary.json.

Every cause is kept, with the workbooks that list it. Each gets a category:
    land       a district civil suit about land (the desk ties these to tracts by a name in the chain)
    estate     a probate cause (the same)
    sensitive  a guardianship, divorce, custody, child support, protective order, adoption, juvenile
               or mental health matter: its cause number, type, dates and minutes reference are kept so
               the minutes can be accounted for; its parties are not, and it is never tied to land
    other      any other civil suit (debts, injuries, contracts): kept, not tied to land
The minutes reference ("37-661,692;38-76": volume 37 pages 661 and 692, volume 38 page 76) is parsed
into volume and page pairs, the text as written kept beside it; lgs_reconcile.py looks for them in the
probate and district court minutes volumes.
"""
from __future__ import annotations
import argparse, collections, glob, gzip, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lgs_courtindex import LAND, PROBATE_TYPES, _iso, _rows, _s, _thru  # noqa: E402

SENSITIVE = re.compile(r"\bdiv|divorce|sapcr|epcr|csro|custod|child|support|protect|prot\s*ord|adopt|paternit|terminat|juven|habeas|"
                       r"mental|commit|guardian|famil|marri|annul|iv-?d|\bpc\b|visitation|conservator", re.I)


def _run_split(d: str) -> list[int] | None:
    """Pages typed without commas ('860884' for 860, 884): split into rising three-digit pages, or None."""
    if len(d) < 6 or len(d) % 3:
        return None
    parts = [int(d[i:i + 3]) for i in range(0, len(d), 3)]
    return parts if all(x < y for x, y in zip(parts, parts[1:])) else None


def minutes_refs(raw: str | None) -> tuple[list[list[int]], str | None]:
    """'37-566,599, 609,734' -> [[37,566],[37,599],[37,609],[37,734]]; '37-661,692;38-76' -> volume 38 too.
    Two repairs, each said: the spreadsheet read '10-49' as October 1949 (a cell shown as 1949-10-01 is
    volume 10, page 49; 2013-10-06, typed in 2013 as '10-6', is volume 10, page 6), and pages typed without
    commas ('17-860884') are split into rising three-digit pages. Anything else is left as written."""
    t = str(raw or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?: 00:00:00)?", t)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return ([[mo, y % 100]] if d == 1 else [[mo, d]]), "read back from a spreadsheet date (the cell's volume-page was taken as a date)"
    out, vol, how = [], None, None
    t = re.sub(r"\b(\d{1,3})-(\d{1,4})-(\d{1,4})\b", r"\1-\2,\3", t)              # '47-559-573': two pages of volume 47
    for part in re.split(r"[;,/&.]|\s+", t):
        part = part.strip()
        m = re.fullmatch(r"(\d{1,3})\s*[-:]\s*(\d+)", part)
        if m:
            vol = int(m.group(1)); pages = [int(m.group(2))] if len(m.group(2)) <= 4 else _run_split(m.group(2))
            if pages is None:
                continue
            if len(m.group(2)) > 4: how = "pages typed without commas, split"
            out += [[vol, p] for p in pages]; continue
        if vol is not None and re.fullmatch(r"\d+", part):
            pages = [int(part)] if len(part) <= 4 else _run_split(part)
            if pages:
                if len(part) > 4: how = "pages typed without commas, split"
                out += [[vol, p] for p in pages]
    return out, how


def run(county: str) -> dict:
    raw = os.path.join(ROOT, "cad_local", "raw", county.lower())
    causes: dict = {}
    def add(key, row, source):
        cur = causes.get(key)
        if cur is None:
            causes[key] = {**row, "sources": [source]}; return
        if source not in cur["sources"]:
            cur["sources"].append(source)
        for k, v in row.items():                                       # a later workbook fills what an earlier one left blank
            if v and not cur.get(k):
                cur[k] = v
    # probate: the snapshots, oldest first, then the older minutes index
    snaps = sorted(glob.glob(os.path.join(raw, "Probate Index", "*.xlsx")), key=_thru)
    old = sorted(glob.glob(os.path.join(raw, "Probate Minutes", "OLD PRB MINUTES INDEX", "*.xlsx")))
    newest = os.path.basename(snaps[-1]) if snaps else None
    for f in snaps + old:
        hdr, rows = _rows(f)
        if not hdr or hdr[0] not in ("cause no", "cause#", "cause #"):
            rows = [tuple(hdr)] + rows if hdr and re.fullmatch(r"\d+", _s(hdr[0])) else rows    # the old minutes workbooks have no header
            hdr = ["cause no", "name", "type", "date", "order date", "vol-page"]
        col = {h: i for i, h in enumerate(hdr)}
        for r in rows:
            g = lambda k: r[col[k]] if k in col and col[k] < len(r) else None
            no = _s(g("cause no"))
            if not re.fullmatch(r"\d+[A-Z]?", no):
                continue
            code = _s(g("type")).upper()
            sens = code == "GS"
            name = _s(g("name"))
            row = {"id": f"PM-{no}|{re.sub(r'[^A-Z]', '', name.upper())}", "series": "PM", "cause": no, "type": code or None, "kind": "guardianship" if sens else PROBATE_TYPES.get(code, "probate"),
                   "category": "sensitive" if sens else "estate", "names": [] if sens else [name], "filed": _iso(g("date")),
                   "order": _iso(g("order date")), "minutes_raw": _s(g("vol-page")) or None}
            add(row["id"], row, os.path.basename(f))
    # district civil
    for f in sorted(glob.glob(os.path.join(raw, "DCM Index", "*.xlsx"))):
        hdr, rows = _rows(f)
        ix = lambda *names: next((i for i, h in enumerate(hdr) if h in names), None)
        c_no, c_pl, c_df, c_ty, c_dp, c_vp = ix("cause #", "file no"), ix("plaintiff"), ix("defendant"), ix("suit type"), ix("disposition"), ix("vol-page")
        c_dt = ix("date filed", "nedy")
        for r in rows:
            g = lambda i: r[i] if i is not None and i < len(r) else None
            no, suit = _s(g(c_no)), _s(g(c_ty))
            if not no:
                continue
            pl, df = _s(g(c_pl)), _s(g(c_df))
            sens = bool(SENSITIVE.search(suit)) or (not suit and bool(SENSITIVE.search(pl + " " + df)))
            cat = "sensitive" if sens else "land" if suit and LAND.search(suit) else "other"
            key = f"DCM-{no}|{pl.upper()}|{df.upper()}"                    # the two sorted workbooks list each pair twice: once
            row = {"id": key, "series": "DCM", "cause": no, "type": suit or None, "kind": suit or None, "category": cat,
                   "names": [] if sens else [x for x in (pl, df) if x], "plaintiff": None if sens else (pl or None), "defendant": None if sens else (df or None),
                   "filed": _iso(g(c_dt)), "disposition": _s(g(c_dp)) or None, "minutes_raw": _s(g(c_vp)) or None}
            add(key, row, os.path.basename(f))
    rows = list(causes.values())
    for i, r in enumerate(rows):
        r["minutes"], how = minutes_refs(r.get("minutes_raw"))
        if how:
            r["minutes_how"] = how
        if r["series"] == "PM" and r["category"] != "sensitive":
            r["id"] = f"PM-{r['cause']}" + (f"-{i}" if sum(1 for x in rows if x["series"] == "PM" and x["cause"] == r["cause"]) > 1 else "")
        if r["category"] == "sensitive":
            r["id"] = f"{r['series']}-{r['cause']}-s{i}"                  # an id that carries no name
            r["note"] = "a family or personal matter: parties withheld, never tied to land"
    out = os.path.join(ROOT, "data", "records", county.lower(), "court_index"); os.makedirs(out, exist_ok=True)
    with gzip.open(os.path.join(out, "causes.jsonl.gz.tmp"), "wt") as fh:
        for r in sorted(rows, key=lambda r: (r["series"], r.get("filed") or "", r["cause"])):
            fh.write(json.dumps(r, separators=(",", ":")) + "\n")
    os.replace(os.path.join(out, "causes.jsonl.gz.tmp"), os.path.join(out, "causes.jsonl.gz"))
    pm = [r for r in rows if r["series"] == "PM"]
    old_names = {os.path.basename(x) for x in old}
    in_snaps = {r["cause"] for r in pm if any(s not in old_names for s in r["sources"])}
    only_old = sorted({r["cause"] for r in pm if r["cause"] not in in_snaps}, key=lambda c: (len(c), c))
    s = {"built": time.strftime("%Y-%m-%d %H:%M"), "causes": len(rows),
         "by_series_category": {f"{k[0]} {k[1]}": v for k, v in sorted(collections.Counter((r["series"], r["category"]) for r in rows).items())},
         "with_minutes_reference": sum(1 for r in rows if r["minutes"]), "minutes_references": sum(len(r["minutes"]) for r in rows),
         "minutes_reference_unparsed": sum(1 for r in rows if r.get("minutes_raw") and not r["minutes"]),
         "minutes_reference_repaired": dict(collections.Counter(r["minutes_how"] for r in rows if r.get("minutes_how"))),
         "probate_workbooks": len(snaps), "probate_newest": newest, "old_minutes_index_workbooks": len(old),
         "probate_causes_only_in_the_old_minutes_index": only_old,
         "civil_workbooks": len(glob.glob(os.path.join(raw, "DCM Index", "*.xlsx"))),
         "note": "every cause in every workbook; sensitive matters keep cause, type, dates and minutes reference only"}
    json.dump(s, open(os.path.join(out, "summary.json"), "w"), indent=1)
    return s


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--county", required=True)
    print(json.dumps(run(ap.parse_args().county), indent=1))


if __name__ == "__main__":
    main()
