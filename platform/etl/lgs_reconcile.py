#!/usr/bin/env python3
"""
lgs_reconcile — the county's indexes against the scans, both ways: each index entry (the 1993-on
return logs, the index books before 1993) looked for in the delivered volumes, and each instrument
assembled from a scanned volume looked for in the indexes.
    python3 platform/etl/lgs_reconcile.py --county Martin
Writes data/records/<county>/reconcile/index_links.jsonl.gz (one line per index entry with where it
was found, or why not), unindexed.jsonl.gz (scanned instruments no index entry points at) and
summary.json.

How a page is found: the index gives a book (record series) code, a volume and a printed page. The
volume's scans carry their own printed page numbers, read off the pages (lgs_ocr.py); a page whose
number was not read takes its neighbours' offset when they agree. The printed page is never taken to
be the position in the file. An index-book row's book code says only "DR" for most rows, though the
ledgers index oil and gas leases and deeds of trust kept in their own volume series, so every series
holding that volume number is a candidate, the instrument's kind deciding the order. A candidate
page is confirmed when a party's surname from the index is on it (or the next page); found by page
number alone it is "page located, party not read on it". Statuses:
    confirmed          the page is in the scans and a party named in the index is on it
    page_located       the page is in the scans, no party name found on it in the machine reading
    pending            a candidate volume is delivered but not read yet
    page_not_found     the volume is read and no page carries that printed number
    not_delivered      no volume of that number in any candidate series was delivered
A repeated listing of one instrument (direct and reverse ledgers, merged when loaded) is one entry.
"""
from __future__ import annotations
import argparse, collections, gzip, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SERIES = {"Official Public Records": "OPR", "Deed Records": "DR", "Deed Trust": "DT", "OGL Records": "OGL", "Mechanics Lein": "MML",
          "Abstract of Judgement": "AJ", "Federal Tax Lein": "FTL", "State Tax Lein": "STL", "District Court Minutes": "DCM",
          "Probate Minutes": "PM", "Plats Vol 1-5": "PLAT", "ACL": "ACL", "Field Notes": "FN"}
BOOK_CODES = {"OPR": ["OPR"], "MML": ["MML"], "MM": ["MML"], "MMC": ["MML"], "M": ["MML"], "MAL": ["MML"], "MR": ["MML"]}
LEASEY = re.compile(r"\b(?:O\.?\s*&?\s*G|OIL|GAS|MINERAL\s+LEASE|O\.?\s*L\.?|LSE|LEASE|ROY|DIV(?:ISION)?\s+ORDER|POOL|UNIT)\b", re.I)
TRUSTY = re.compile(r"\b(?:D\.?\s*/?\s*T\.?|DEED\s+OF\s+TRUST|MTG|MORTGAGE|LIEN|NOTE|TR\.?\s*(?:&|AND)?\s*ASSN|ASSN\s+(?:OF\s+)?LIEN)\b", re.I)


def vol_of(path: str) -> tuple[str | None, str | None, int | None]:
    """(series code, volume, position-in-volume for a per-page TIFF) from a delivered path."""
    parts = path.split("/"); code = SERIES.get(parts[0])
    m = re.search(r"\bVol(?:ume)?\.?\s*#?\s*(\d+[A-Z]?)\b", "/".join(parts[1:]), re.I)
    if not m:
        return code, None, None
    vol = m.group(1).lstrip("0") or m.group(1)
    pos = None
    if parts[-1].lower().endswith((".tif", ".tiff")) and re.match(r"^\d{3,5}\.", parts[-1]):
        pos = int(parts[-1].split(".")[0])
    return code, vol, pos


def load_pages(county: str) -> tuple[dict, dict]:
    """(series, volume) -> {position: page record}, for every volume read so far."""
    man = {json.loads(l)["source_id"]: json.loads(l) for l in open(os.path.join(ROOT, "data", "records", county.lower(), "manifest", "files.jsonl"))}
    vols: dict = collections.defaultdict(dict)
    base = os.path.join(ROOT, "data", "records", county.lower(), "pages")
    for root, _, files in os.walk(base):
        for f in files:
            if not f.endswith(".jsonl.gz"):
                continue
            sid = f.split(".")[0]; rec = man.get(sid)
            if not rec:
                continue
            code, vol, tpos = vol_of(rec["path"])
            if not code or not vol:
                continue
            with gzip.open(os.path.join(root, f), "rt") as fh:
                for line in fh:
                    r = json.loads(line)
                    pos = tpos if tpos else r["pos"]
                    vols[(code, vol)][pos] = {"page_id": r["page_id"], "status": r["status"], "label": (r.get("printed_label") or {}).get("label"),
                                             "text": (r.get("text") or "\n".join(l[5] for l in r.get("lines") or [])).upper(), "dup": r.get("duplicate_of")}
    return vols, man


def delivered_volumes(man: dict) -> set:
    out = set()
    for r in man.values():
        code, vol, _ = vol_of(r["path"])
        if code and vol:
            out.add((code, vol))
    return out


def label_map(pages: dict) -> dict:
    """printed page -> [(position, how)]. A printed number is read off most pages but misread on some
    (a 1 read as a 4), so a page's number is the offset most of its readable neighbours agree on: within
    ten positions either side, at least two votes and three in five of them. A page whose own reading
    disagrees with that is noted, and the neighbours' number is used."""
    read = {pos: int(p["label"]) for pos, p in pages.items() if p.get("label") and p["label"].isdigit()}
    rp = sorted(read)
    import bisect
    out: dict = collections.defaultdict(list)
    for pos in sorted(pages):
        lo, hi = bisect.bisect_left(rp, pos - 10), bisect.bisect_right(rp, pos + 10)
        votes = collections.Counter(read[n] - n for n in rp[lo:hi] if n != pos)
        if votes:
            off, k = votes.most_common(1)[0]
            if k >= 2 and k / sum(votes.values()) >= 0.6:
                own = read.get(pos)
                how = ("printed number read, agreeing with its neighbours" if own == pos + off else
                       f"neighbours' offset (this page's own reading, {own}, disagrees)" if own is not None else "offset from neighbouring printed numbers")
                out[pos + off].append((pos, how))
                continue
        if pos in read:
            out[read[pos]].append((pos, "printed number read (neighbours do not settle it)"))
    return out


def surnames(names: list[str]) -> set:
    out = set()
    for n in names:
        for w in re.findall(r"[A-Za-z]{4,}", n):
            if w.lower() not in ("estate", "trust", "company", "corp", "bank", "county", "state", "texas", "national", "first", "deceased", "heirs", "trustee", "etal", "life"):
                out.add(w.upper())
    return out


def candidates(row: dict) -> list[str]:
    book = (row.get("book") or "DR").upper()
    if book in BOOK_CODES:
        return BOOK_CODES[book]
    kind = row.get("type_code") or ""
    if LEASEY.search(kind):
        return ["OGL", "DR", "DT"]
    if TRUSTY.search(kind):
        return ["DT", "DR", "OGL"]
    return ["DR", "OGL", "DT"]


def run(county: str) -> dict:
    vols, man = load_pages(county)
    delivered = delivered_volumes(man)
    maps = {k: label_map(v) for k, v in vols.items()}
    inst = json.load(open(os.path.join(ROOT, "cad_local", f"{county}.instruments.json")))
    rows = [(k, r) for k, r in inst.items() if not k.startswith("_")]
    out_dir = os.path.join(ROOT, "data", "records", county.lower(), "reconcile"); os.makedirs(out_dir, exist_ok=True)
    # instrument start pages, for both directions
    docs_by_page: dict = {}
    dbase = os.path.join(ROOT, "data", "records", county.lower(), "docs")
    all_docs = []
    for root, _, files in os.walk(dbase):
        for f in files:
            if f.endswith(".jsonl.gz"):
                with gzip.open(os.path.join(root, f), "rt") as fh:
                    for line in fh:
                        d = json.loads(line)
                        all_docs.append({"doc_id": d["doc_id"], "kind": d["kind"], "title": d.get("title"), "pages": d.get("pages") or [], "start": (d.get("start") or [None])[0]})
                        for p in d.get("pages") or []:
                            docs_by_page.setdefault(p, []).append(d["doc_id"])
    st = collections.Counter(); hit_docs = set(); links = []
    for key, r in rows:
        vol = str(r.get("volume") or "").strip().lstrip("0"); pg = str(r.get("page") or "").strip()
        pg = re.match(r"\d+", pg).group(0) if re.match(r"\d+", pg) else ""
        entry = {"index_id": key, "book": r.get("book"), "volume": vol, "page": pg, "type": r.get("type_code"), "filed": r.get("file_date_raw")}
        if not vol or not pg:
            entry["status"] = "no volume or page in the index entry"; st[entry["status"]] += 1; links.append(entry); continue
        names = surnames((r.get("_grantors") or []) + (r.get("_grantees") or []))
        found = None; pending = []; any_delivered = False; read_not_found = []
        for code in candidates(r):
            k = (code, vol)
            if k not in delivered:
                continue
            any_delivered = True
            if k not in vols:
                pending.append(code); continue
            hits = maps[k].get(int(pg), [])
            if not hits:
                read_not_found.append(code); continue
            for pos, how in hits:
                p = vols[k][pos]; nxt = vols[k].get(pos + 1, {})
                txt = p["text"] + " " + nxt.get("text", "")
                named = sorted(n for n in names if n in txt)
                cand = {"series": code, "page_id": p["page_id"], "pos": pos, "how": how, "page_status": p["status"], "names_on_page": named}
                if named:
                    found = {**cand, "status": "confirmed"}; break
                found = found or {**cand, "status": "page_located"}
            if found and found["status"] == "confirmed":
                break
        if found:
            entry.update(found)
            entry["docs"] = docs_by_page.get(found["page_id"], [])
            hit_docs.update(entry["docs"])
        elif pending:
            entry.update({"status": "pending", "candidates_unread": pending})
        elif read_not_found:
            entry.update({"status": "page_not_found", "volumes_read": read_not_found})
        else:
            entry["status"] = "not_delivered" if not any_delivered else "pending"
        st[entry["status"]] += 1; links.append(entry)
    with gzip.open(os.path.join(out_dir, "index_links.jsonl.gz"), "wt") as fh:
        for e in links:
            fh.write(json.dumps(e, separators=(",", ":")) + "\n")
    unindexed = [d for d in all_docs if d["kind"] == "instrument" and d["doc_id"] not in hit_docs]
    with gzip.open(os.path.join(out_dir, "unindexed.jsonl.gz"), "wt") as fh:
        for d in unindexed:
            fh.write(json.dumps(d, separators=(",", ":")) + "\n")
    summary = {"built": time.strftime("%Y-%m-%d %H:%M"), "index_entries": len(links), "by_status": dict(st),
               "volumes_read": len(vols), "volumes_delivered": len(delivered),
               "instruments_assembled": sum(1 for d in all_docs if d["kind"] == "instrument"), "instruments_without_index_entry": len(unindexed),
               "note": "an instrument without an index entry is counted only among volumes read; most index entries stay pending until their volumes are read"}
    json.dump(summary, open(os.path.join(out_dir, "summary.json"), "w"), indent=1)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--county", required=True)
    print(json.dumps(run(ap.parse_args().county), indent=1))


if __name__ == "__main__":
    main()
