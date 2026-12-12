"""Parse lease land descriptions into survey-tract footprints.

    python load/lease_footprint_parse.py lease_lands.tsv tract_keys.tsv schema/_lease_footprint.tsv

lease_lands.tsv: src, key, lands, idx, legal_tracts, ... (exported from lease_terms / pre93_lease)
tract_keys.tsv:  id, abstract_label, block, section, block_key, survey_name, acres
Writes src, lease_key, tract_id, aliquot. 035_lease_footprint.sql cuts each tract to its aliquot.
"""
import csv, re, collections, json, sys
L = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
T = list(csv.reader(open(sys.argv[2]), delimiter="\t"))[1:]
by_bs = collections.defaultdict(list); by_abs = {}
for tid, lbl, blk, sec, bk, sv, ac in T:
    by_bs[(bk.upper(), sec.upper())].append((int(tid), lbl))
    m = re.match(r"A-(\d+[A-Z]?)$", lbl)
    if m: by_abs[m.group(1)] = (int(tid), lbl)
BLK = re.compile(r"\b(?:Blk|Block|Bk)\.?\s*([A-Z0-9-]{1,4})\b,?\s*(?:(?:T|Twp|Township)\.?\s*-?\s*(\d)\s*-?\s*([NS])\b|Township\s+(One|Two|Three|Four|1|2|3|4)\s+(North|South))?", re.I)
WORD = {"one": "1", "two": "2", "three": "3", "four": "4"}
SEC = re.compile(r"((?:(?:[NSEW]{1,2})\s*/\s*[24]\s*(?:of\s+)?(?:the\s+)?){0,3})\b(?:Sec(?:tion)?s?)\.?\s*((?:\d{1,3}(?:\s*(?:-|to|thru|through)\s*\d{1,3})?\s*(?:,|&|and)?\s*)+)", re.I)
ABS = re.compile(r"\b(?:A|Abst(?:ract)?|Abs)\.?\s*-?\s*(?:No\.?\s*)?(\d{1,4})\b", re.I)
def blocks(text):
    out = []
    for m in BLK.finditer(text):
        b = m.group(1).upper().strip("-")
        if m.group(2): b += "T" + m.group(2) + m.group(3).upper()
        elif m.group(4): b += "T" + WORD.get(m.group(4).lower(), m.group(4)) + m.group(5)[0].upper()
        out.append((m.start(), b))
    return out
def secnums(s):
    out = []
    for part in re.split(r"\s*(?:,|&|and)\s*", s.strip()):
        r = re.match(r"(\d{1,3})\s*(?:-|to|thru|through)\s*(\d{1,3})$", part)
        if r:
            a, b = int(r.group(1)), int(r.group(2))
            if 0 < b - a < 50: out += [str(x) for x in range(a, b + 1)]
        elif re.match(r"\d{1,3}$", part): out.append(str(int(part)))
    return out
def parse(text):
    res = {}
    if not text: return res
    bl = blocks(text)
    for m in SEC.finditer(text):
        ali = re.sub(r"\s+", "", m.group(1) or "").upper().replace("OF", "").replace("THE", "")
        nxt = [b for p, b in bl if p >= m.start()]
        prv = [b for p, b in bl if p < m.start()]
        b = nxt[0] if nxt else (prv[-1] if prv else None)
        if not b: continue
        for s in secnums(m.group(2)):
            for tid, lbl in by_bs.get((b, s), []) or by_bs.get((b.split("T")[0], s), []):
                res.setdefault(tid, set()).add(ali or "ALL")
    for m in ABS.finditer(text):
        a = m.group(1)
        if a in by_abs: res.setdefault(by_abs[a][0], set()).add("ALL?")
    return res
rows = []; stats = collections.Counter()
lbl_of = {int(t[0]): t[1] for t in T}
for r in L:
    p = parse(r["lands"]) or parse(r["idx"])
    if not p: p = parse(r["idx"])
    known = set((r["legal_tracts"] or "").split(",")) - {""}
    got = {lbl_of[t] for t in p}
    stats["leases"] += 1; stats["parsed"] += bool(p)
    if known: stats["with_known"] += 1; stats["known_hit"] += bool(known & got) or not known; stats["extra"] += bool(got - known)
    for t, al in p.items():
        a = "" if ("ALL" in al or al <= {"ALL?"}) else "|".join(sorted(x for x in al if not x.startswith("ALL")))
        rows.append((r["src"], r["key"], t, a))
    for lb in known - got:
        tid = [int(x[0]) for x in T if x[1] == lb]
        if tid: rows.append((r["src"], r["key"], tid[0], "")); stats["added_from_legal"] += 1
print(stats)
rows = sorted(set(rows))
print(len(rows), "footprint rows")
with open(sys.argv[3], "w") as f:
    for x in rows: f.write("\t".join(map(str, x)) + "\n")
for r in L:
    if r["key"] in ("DR 138/919", "DR 124/129"):
        print(r["key"], r["lands"], "->", sorted(lbl_of[t] + ":" + a for s, k, t, a in rows if k == r["key"] for _ in [0]))
