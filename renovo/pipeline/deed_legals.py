"""Read the land description off OCR'd recorded pages (deed_ocr_text) for instruments known only from an index.

    python3 -m pipeline.deed_legals deed_text.csv parties.csv OUT_DIR

Inputs (CSV exports): deed_text.csv = instrument_id, text; parties.csv = instrument_id, role, name_raw.
Writes deed_legal.tsv (instrument_id, seq, section, block, township, abstract, page_ok) and deed_lot.tsv
(instrument_id, seq, lot, block, subdivision, sub_key, town, page_ok) for schema/053_deed_legal_link.sql.
page_ok: the first page names one of the instrument's parties (guards against a page offset in the volume).
"""
import csv, os, re, sys

from .legal_refs import refs, normalize
from clerk.normalize import parse_lots

csv.field_size_limit(10 ** 8)


def surnames(names):
    out = set()
    for n in names:
        t = re.sub(r"[^A-Z ]", " ", n.upper().split(",")[0]).split()
        for w in t[:2]:
            if len(w) >= 4 and w not in ("ESTATE", "TRUST", "BANK", "COMPANY", "CORP", "CORPORATION", "INC", "PUBLIC", "TEXAS",
                                         "NATIONAL", "FIRST", "STATE", "COUNTY", "ADMINISTRATOR", "VETERANS", "AFFAIRS"):
                out.add(w)
    return out


def main(text_csv, parties_csv, out):
    parties = {}
    for r in csv.DictReader(open(parties_csv, encoding="utf-8")):
        parties.setdefault(r["instrument_id"], []).append(r["name_raw"])
    os.makedirs(out, exist_ok=True)
    n = ok = with_legal = with_lot = 0
    with open(os.path.join(out, "deed_legal.tsv"), "w") as fl, open(os.path.join(out, "deed_lot.tsv"), "w") as fo:
        for r in csv.DictReader(open(text_csv, encoding="utf-8")):
            n += 1
            iid, text = r["instrument_id"], r["text"] or ""
            up = text.upper()
            first = up.split("\f")[0]
            sn = surnames(parties.get(iid, []))
            page_ok = bool(sn) and any(re.search(r"\b%s\b" % re.escape(s), first) for s in sn)
            ok += page_ok
            secs, absts = refs(text)
            seq = 100
            for key, sec in sorted(secs):
                m = re.match(r"^([A-Z]?\d{1,3}[A-Z]?)(T\d[NS])?$", key)
                blk, twp = (m.group(1), m.group(2)) if m else (key, None)
                fl.write("%s\t%d\t%s\t%s\t%s\t\\N\t%s\n" % (iid, seq, sec, blk, twp or "\\N", "t" if page_ok else "f"))
                seq += 1
            for a in sorted(absts):
                fl.write("%s\t%d\t\\N\t\\N\t\\N\t%s\t%s\n" % (iid, seq, a, "t" if page_ok else "f"))
                seq += 1
            with_legal += seq > 100
            u = normalize(re.sub(r"\s+", " ", up)).upper()
            u = re.sub(r"\s*\(\d+\)", "", u)                               # "Five (5)" -> "5" after normalize
            u = re.sub(r"\b(LOTS?\s+[\d ,&AND-]+?)\s*,\s*(?=(?:IN\s+)?BLOCK)", r"\1 ", u)
            u = re.sub(r"\b(BLOCK\s+[A-Z]?\d{0,4}[A-Z]?)\s*,\s*", r"\1 ", u)    # "BLOCK 3, RIDGELEA ADDITION"
            lots = parse_lots(u)
            for i, l in enumerate(lots[:40], 1):
                fo.write("%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\n" % (iid, 100 + i, l["lot"], l["block"], l["subdivision"].replace("\t", " ")[:120],
                                                              l["sub_key"], l["town"] or "\\N", "t" if page_ok else "f"))
            with_lot += bool(lots)
    print("instruments %d, page names a party %d, with survey legal %d, with town lots %d" % (n, ok, with_legal, with_lot))


if __name__ == "__main__":
    main(*sys.argv[1:4])
