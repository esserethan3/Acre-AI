#!/usr/bin/env python3
"""
lgs_reconcile — the county's indexes against the scans, both ways, volume by volume: each index entry
(the 1993-on return logs, the index books before 1993) looked for in the delivered volumes, and each
instrument assembled from a scanned volume looked for in the indexes.
    python3 platform/etl/lgs_reconcile.py --county Martin                # anchors for every volume read, then the summary
    python3 platform/etl/lgs_reconcile.py --county Martin --summary      # the summary from the anchors written
Writes data/records/<county>/reconcile/anchors/<source_id>.json.gz (the index entries located in that
volume, by position, with how they were located: what lgs_extract.py divides the volume by),
index_links.jsonl.gz (one line per index entry located, or looked for in a volume read and not found;
every entry, pending ones too, in cad_local/reconcile/<County>.index_links_all.jsonl.gz), unindexed.jsonl.gz
(instruments assembled from the scans that no index entry starts) and summary.json.

How a page is found: the index gives a book (record series) code, a volume and a page. A volume's
scans carry their own printed page numbers, read off the pages (lgs_ocr.py); a page whose number
was not read, or was misread, takes the offset most of its neighbours agree on. In a volume where no
printed numbers were read at all (the 1993-on volumes print none), the position in the file is taken
as the page, and that is said. Never assumed silently: a candidate page is confirmed only when a
party named in the index (a surname of four letters or more) is on that page or the next; otherwise
it is "page_located" with how. An index-book row's book code says only "DR" for most rows, though the
ledgers index oil and gas leases and deeds of trust kept in their own volume series, so every series
holding that volume number is a candidate, the instrument's kind deciding the order. Statuses:
    confirmed          the page is in the scans and a party named in the index is on it
    page_located       the page is in the scans, no party name found on it in the machine reading
    pending            a candidate volume is delivered but not read yet
    page_not_found     the volume is read and no page carries that page number
    not_delivered      no volume of that number in any candidate series was delivered
    no_reference       the index entry gives no volume or page
A repeated listing of one instrument (direct and reverse ledgers, merged when loaded) is one entry.
"""
from __future__ import annotations
import argparse, bisect, collections, gzip, json, os, re, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SERIES = {"Official Public Records": "OPR", "Deed Records": "DR", "Deed Trust": "DT", "OGL Records": "OGL", "Mechanics Lein": "MML",
          "Abstract of Judgement": "AJ", "Federal Tax Lein": "FTL", "State Tax Lein": "STL", "District Court Minutes": "DCM",
          "Probate Minutes": "PM", "Plats Vol 1-5": "PLAT", "ACL": "ACL", "Field Notes": "FN"}
# a lien entry in the index books ("MML", "MM", ...) may be in the mechanic's lien volumes or in the Affidavit Claiming Lien
# volumes (the ACL folder: its pages cite "the Affid. Claiming Lien Records of Martin County"); a party named on the page decides
LIEN = ["MML", "ACL"]
BOOK_CODES = {"OPR": ["OPR"], "MML": LIEN, "MM": LIEN, "MMC": LIEN, "M": LIEN, "MAL": LIEN, "MR": LIEN, "ACL": ["ACL"], "PM": ["PM"], "DCM": ["DCM"]}
LEASEY = re.compile(r"\b(?:O\.?\s*&?\s*G|OIL|GAS|MINERAL\s+LEASE|O\.?\s*L\.?|LSE|LEASE|ROY|DIV(?:ISION)?\s+ORDER|POOL|UNIT)\b", re.I)
TRUSTY = re.compile(r"\b(?:D\.?\s*/?\s*T\.?|DEED\s+OF\s+TRUST|MTG|MORTGAGE|LIEN|NOTE|TR\.?\s*(?:&|AND)?\s*ASSN|ASSN\s+(?:OF\s+)?LIEN)\b", re.I)
STOP = {"estate", "trust", "company", "corp", "bank", "county", "state", "texas", "national", "first", "deceased", "heirs", "trustee", "etal",
        "life", "limited", "partnership", "incorporated", "corporation", "operating", "energy", "resources", "petroleum", "minerals",
        "royalty", "royalties", "holdings", "properties", "partners", "public", "american", "united", "martin", "midland",
        # words of a business or a role, common to many parties: finding one on a page says nothing about which party
        "indiv", "individually", "exploration", "trade", "trading", "employee", "drilling", "capital", "group", "production",
        "producing", "development", "services", "investments", "investment", "family", "revocable", "living", "association",
        "federal", "savings", "credit", "union", "mineral", "land", "lands", "ranch", "farms", "ventures", "management",
        "executor", "executrix", "administrator", "administratrix", "independent", "order", "admitting", "will", "deed",
        "release", "lease", "assignment", "lien", "note", "affidavit", "mortgage", "warranty", "special", "unknown", "with",
        "from", "into", "their", "this", "that", "pipeline", "pipe", "line", "electric", "cooperative", "power", "light",
        "water", "district", "city", "school", "lamesa", "stanton", "lubbock", "odessa", "dallas", "houston", "fort", "worth",
        "west", "south", "north", "east", "central", "western", "southwestern", "farm", "home", "loan", "mortgage", "texas",
        "oper", "prod", "expl", "corporation", "dec'd", "decd", "guardian", "receiver", "agent", "attorney", "fact"}


def base_dir(county: str) -> str:
    return os.path.join(ROOT, "data", "records", county.lower())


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


def _one_edit(a: str, b: str) -> bool:
    """One character changed, added or dropped: the usual misreading of a printed page number."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    s, t = (a, b) if len(a) < len(b) else (b, a)
    return any(t[:i] + t[i + 1:] == s for i in range(len(t)))


def label_map(pages: dict) -> dict:
    """printed page -> [(position, how)].
    The printed numbers read off the pages are trusted where they form the longest chain rising with the
    position (a misread, 452 for 152, cannot join the chain: it is out of order with the pages around it,
    even when the same digit is misread on a run of pages). Between two trusted numbers whose difference
    equals the difference in position the pages are numbered in between; where the two differ (pages
    missing, or unnumbered pages inserted) only the pages whose own reading is one character from the
    count from either side are numbered, and the rest are left without a number rather than guessed.
    In a volume where (almost) no number was read, the position is taken as the page, and the how says so."""
    most = 2 * max(max(pages, default=0), len(pages)) + 50   # a volume is one file: a number far past its pages is no page of it
    read = {pos: int(p["label"]) for pos, p in pages.items() if p.get("label") and str(p["label"]).isdigit() and 0 < int(p["label"]) <= most
            and (len(str(p["label"])) >= 2 or pos <= 12)}  # past the first pages a lone digit is a fragment of the text, not a page number
    # (the modern volumes print each instrument's number at the top of its pages: 183503 is read as 3503, and such numbers
    # rise through the volume like page numbers; they are thousands, the volume's pages hundreds)
    seen = collections.Counter(read.values())             # a page number is printed once in a volume: a number read on three
    read = {pos: v for pos, v in read.items() if seen[v] < 3}   # pages or more is a form's own text (OPR 1021: "15" on 44 easements)
    # the stamp's hundreds digit can be misread on runs of pages (OPR 202: 418, 424, 459 ... on pages 118 to 196, 213 to 298 on
    # 313 to 398) or lost (93, 64, 70 on pages 593, 764, 770), and such misreads rise with the pages and join the chain. A number
    # that differs by whole hundreds from the count most numbers read keep (position + the same offset) is taken as that count
    offs = collections.Counter(v - pos for pos, v in read.items()); hundreds: dict = {}; digit: dict = {}
    if offs:
        d0, n0 = offs.most_common(1)[0]
        if n0 >= max(10, 0.25 * len(read)):
            hundreds = {pos: v for pos, v in read.items() if v != pos + d0 and (v - pos - d0) % 100 == 0 and pos + d0 > 0}
            # any other digit of the stamp misread the same way on a run of pages (OPR 301: 750-758 read as 790-798, the
            # tens digit's 5 as a 9; OPR 123: 161-168 and 261-268 as 151-158 and 251-258) rises with the pages, joins the
            # chain and leaves the pages before it unnumbered. The readings at such an offset from the count are taken as
            # the count where there are three or more and EVERY one is the same digit in the same place read as the same
            # wrong digit. Pages missing from the scan shift the numbers across decades, each decade a different digit
            # (OPR 204: 546 at 516, 553 at 523, 563 at 533), and are left to the chain
            sub, by_k = {}, collections.defaultdict(list)
            for pos, v in read.items():
                if v == pos + d0 or pos in hundreds or pos + d0 <= 0:
                    continue
                by_k[v - pos - d0].append(pos)
                a, b = str(v), str(pos + d0)
                at = [i for i in range(len(a)) if a[i] != b[i]] if len(a) == len(b) else []
                if abs(v - pos - d0) >= 10 and len(at) == 1:
                    sub[pos] = (len(a) - at[0], b[at[0]], a[at[0]])
            digit = {pos: read[pos] for k, ps in by_k.items() if len(ps) >= 3 and all(p in sub for p in ps)
                     and len({sub[p] for p in ps}) == 1 for pos in ps}
            read.update({pos: pos + d0 for pos in list(hundreds) + list(digit)})
    out: dict = collections.defaultdict(list)
    if len(read) < max(3, 0.05 * len(pages)):
        for pos in pages:
            out[pos].append((pos, "position taken as the page (too few printed page numbers read in this volume to count by them)"))
        return out
    seq = sorted(read)                                   # positions in order; the longest chain of strictly rising numbers
    tails: list[int] = []; tail_idx: list[int] = []; prev = [-1] * len(seq)
    for i, pos in enumerate(seq):
        v = read[pos]; j = bisect.bisect_left(tails, v)
        if j == len(tails): tails.append(v); tail_idx.append(i)
        else: tails[j] = v; tail_idx[j] = i
        prev[i] = tail_idx[j - 1] if j else -1
    chain = []; k = tail_idx[-1] if tail_idx else -1
    while k >= 0:
        chain.append(seq[k]); k = prev[k]
    chain.reverse()
    # the numbers read can be the documents' own page numbers (an amendment's 10, 11, 12 ... in its header) rather than
    # the volume's: they then restart, run after run, below numbers already passed. Where such runs hold a quarter of
    # what was read, the volume's own numbers were not read, and the position is taken as the page.
    on_chain = set(chain); back = 0; i = 0
    while i < len(seq):
        j = i
        while j + 1 < len(seq) and seq[j + 1] == seq[j] + 1 and read[seq[j + 1]] == read[seq[j]] + 1:
            j += 1
        run = seq[i:j + 1]
        passed = max((read[p] for p in chain if p < seq[i]), default=0)
        if len(run) >= 3 and not on_chain & set(run) and read[seq[i]] < passed:
            back += len(run)
        i = j + 1
    if back >= 0.25 * len(read):
        for pos in pages:
            out[pos].append((pos, "position taken as the page (the numbers read restart run after run: they are the "
                                  "documents' own page numbers, not the volume's)"))
        return out
    trusted = {pos: read[pos] for pos in chain}
    changed = True                                       # a misread that fits the chain (72 for 75) breaks the count on both sides: drop it
    closes = lambda x, y: trusted[y] - trusted[x] == y - x
    while changed:
        changed = False; tp = sorted(trusted)
        for a_, b_, c_ in zip(tp, tp[1:], tp[2:]):
            if not (closes(a_, b_) and closes(b_, c_)) and closes(a_, c_):
                del trusted[b_]; changed = True; break
        if changed:
            continue
        # two or three misreads in a row (OPR 308: "96" at 90, "128" at 129, between 87 at 87 and 131 at 131) break the
        # count with each neighbour, so neither is dropped above. Where the numbers either side close and the ones between
        # close with nothing, not even each other, they are the misreads; a run that keeps its own count is left standing
        for i in range(len(tp)):
            for k in (2, 3):
                if i + k + 1 >= len(tp):
                    break
                a_, mid, d_ = tp[i], tp[i + 1:i + k + 1], tp[i + k + 1]
                if closes(a_, d_) and not any(closes(x, y) for x in [a_] + mid for y in mid + [d_] if x < y and (x, y) != (a_, d_)):
                    for m in mid:
                        del trusted[m]
                    changed = True; break
            if changed:
                break
    # the first number has no number before it to check it by: a stray read off the text (OPR 298: "7" from a form's
    # "(7/69-04)" at position 9; OPR 299: "4" at position 1) joins the chain and the count from it either shifts the
    # first pages or does not close and leaves them unnumbered. It is dropped where it does not close with the next
    # number, the next two close, and the count back from the next reaches page 1 at the volume's first page
    tp = sorted(trusted)
    if len(tp) >= 3 and trusted[tp[1]] - trusted[tp[0]] != tp[1] - tp[0] and trusted[tp[2]] - trusted[tp[1]] == tp[2] - tp[1] \
            and trusted[tp[1]] - (tp[1] - min(pages)) == 1:
        del trusted[tp[0]]
    # the same where many numbers come before the volume's own: a volume whose stamp is not read on its first pages
    # (OPR 324: none on 1-417) takes a long document's own numbers there (10-16 at 136-142) and strays (29, 37) for its
    # count. Where three numbers in a row keep one count and the count back from them reaches page 1 at the volume's
    # first page, the numbers before them are dropped when every one is more than twenty pages off that count: a
    # document's own page numbers are hundreds off, a volume whose first pages are missing or doubled a page or two
    tp = sorted(trusted)
    for i in range(1, len(tp) - 2):
        a_, b_, c_ = tp[i], tp[i + 1], tp[i + 2]
        if closes(a_, b_) and closes(b_, c_) and trusted[a_] - (a_ - min(pages)) == 1:
            off = trusted[a_] - a_
            early = [p for p in tp[:i] if abs(trusted[p] - p - off) > 20]
            if early and len(early) == i:
                for p in early:
                    del trusted[p]
            break
    # and at the other end: a volume whose stamp stops being read (OPR 335: none read after page 134 but a "310" at 311)
    # takes stray numbers off the text for its count there (637 at 335, 1574 at 685) and leaves every page after them
    # unnumbered. After the last three numbers in a row that keep one count, the numbers that follow are dropped when
    # every one is more than twenty pages off that count and no two of them keep a count of their own: pages missing
    # from a scan shift the numbers after them together (OPR 204), and those still close with each other
    tp = sorted(trusted)
    for i in range(len(tp) - 3, -1, -1):
        a_, b_, c_ = tp[i], tp[i + 1], tp[i + 2]
        if closes(a_, b_) and closes(b_, c_):
            off = trusted[c_] - c_
            late = tp[i + 3:]
            if late and all(abs(trusted[p] - p - off) > 20 for p in late) and not any(closes(x, y) for x in late for y in late if x < y):
                for p in late:
                    del trusted[p]
            break
    for pos, lab in trusted.items():
        out[lab].append((pos, f"printed number read as {hundreds[pos]}, taken as {lab} (it differs by whole hundreds from the count "
                              f"the numbers read keep: the hundreds digit misread or lost)" if pos in hundreds
                              else f"printed number read as {digit[pos]}, taken as {lab} (one digit differs from the count the "
                                   f"numbers read keep, misread the same way on other pages)" if pos in digit
                              else "printed number read, in order with the volume"))
    def fill(pos: int, lab: int, how: str, closed: bool = False, below: int | None = None, above: int | None = None):
        own = read.get(pos)
        if own is None or own == lab:
            out[lab].append((pos, how))
        elif _one_edit(str(own), str(lab)):
            out[lab].append((pos, f"{how}; its own reading, {own}, taken as a misreading of {lab}"))
        elif closed:                                     # the count between two trusted numbers closes: it outweighs a stray reading
            out[lab].append((pos, f"{how}; its own reading, {own}, disagrees and is set aside"))
        elif (below is not None and own >= below) or (above is not None and own <= above):
            # before the first trusted number a page's own number must be lower than it, after the last one higher: a
            # reading that is not (OPR 297: the instrument stamp "557" on page 112, before the 117 read at 117) cannot
            # be this page's number, and the count stands as it does on a page with no reading
            out[lab].append((pos, f"{how}; its own reading, {own}, is out of order with the printed numbers read and is set aside"))
    tp = sorted(trusted)
    for a_, b_ in zip(tp, tp[1:]):
        la, lb = trusted[a_], trusted[b_]
        if lb - la == b_ - a_:
            for pos in range(a_ + 1, b_):
                fill(pos, la + pos - a_, f"numbered between the printed numbers read at positions {a_} and {b_}", closed=True)
        else:
            for pos in range(a_ + 1, b_):
                own = read.get(pos)
                for lab, side in ((la + pos - a_, a_), (lb - (b_ - pos), b_)):
                    if own is not None and _one_edit(str(own), str(lab)) and la < lab < lb:
                        out[lab].append((pos, f"counted from the printed number read at position {side}; its own reading, {own}, "
                                              f"taken as a misreading of {lab} (the count between {a_} and {b_} does not close)"))
                        break
    if tp:                                              # before the first and after the last trusted number: counted on
        for pos in range(min(pages), tp[0]):
            if trusted[tp[0]] - (tp[0] - pos) > 0:
                fill(pos, trusted[tp[0]] - (tp[0] - pos), f"counted back from the printed number read at position {tp[0]}",
                     below=trusted[tp[0]])
        for pos in range(tp[-1] + 1, max(pages) + 1):
            if pos in pages:
                fill(pos, trusted[tp[-1]] + pos - tp[-1], f"counted on from the printed number read at position {tp[-1]}",
                     above=trusted[tp[-1]])
    return out


def _year(raw) -> int | None:
    """The year of an index date as the index gives it (02/25/1966, 1966-02-25, 2/25/66)."""
    m = re.search(r"(1[89]\d\d|20\d\d)", str(raw or ""))
    if m:
        return int(m.group(1))
    m = re.search(r"/(\d\d)$", str(raw or "").strip())
    return 1900 + int(m.group(1)) if m else None


def _years(anchor: dict) -> tuple[int, int] | None:
    """The years an index entry can have been filed in: its date's year, or, where the index gives no year, the
    years of the index book it was read from (IB-6_DIRECT_(1935-1948)-...)."""
    y = _year(anchor.get("filed"))
    if y:
        return (y, y)
    m = re.search(r"\((\d{4})-(\d{4})\)", str(anchor.get("index_id") or ""))
    return (int(m.group(1)), int(m.group(2))) if m else None


def surnames(names: list[str]) -> set:
    out = set()
    for n in names:
        for w in re.findall(r"[A-Za-z]{4,}", n):
            if w.lower() not in STOP:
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


def _ref(r: dict) -> tuple[str, str]:
    vol = str(r.get("volume") or "").strip().lstrip("0")
    m = re.match(r"\d+", str(r.get("page") or "").strip())
    return vol, (m.group(0) if m else "")


def index_rows(county: str) -> dict:
    """The county's indexes as entries pointing at a volume and page: the instruments file (return logs and
    index books), and every minutes reference of the probate and district civil indexes (lgs_causes.py)."""
    inst = json.load(open(os.path.join(ROOT, "cad_local", f"{county}.instruments.json")))
    rows = {k: {**r, "index_source": "index books" if k.startswith("IB-") else "return logs"} for k, r in inst.items() if not k.startswith("_")}
    cp = os.path.join(base_dir(county), "court_index", "causes.jsonl.gz")
    if os.path.exists(cp):
        with gzip.open(cp, "rt") as fh:
            for line in fh:
                c = json.loads(line)
                for vol, pg in c.get("minutes") or []:
                    rows[f"{c['id']}@{vol}-{pg}"] = {
                        "book": c["series"], "volume": str(vol), "page": str(pg), "type_code": c.get("kind") or c.get("type"),
                        "file_date_raw": c.get("filed"), "cause": c["cause"], "category": c["category"],
                        "_grantors": [c["plaintiff"]] if c.get("plaintiff") else [n for n in c.get("names") or [] if c["series"] == "PM"],
                        "_grantees": [c["defendant"]] if c.get("defendant") else [],
                        "index_source": "probate index" if c["series"] == "PM" else "district civil index"}
    return rows


def manifest(county: str) -> dict:
    return {r["source_id"]: r for r in map(json.loads, open(os.path.join(base_dir(county), "manifest", "files.jsonl")))}


def volume_pages(county: str, man: dict) -> dict:
    """(series, volume, copy) -> [(result file, manifest row), ...] for every volume read so far. A volume can be
    delivered twice (a PDF and a folder of per-page TIFFs): each copy is its own key, the TIFF folder one copy."""
    vols = collections.defaultdict(list)
    for root, _, files in os.walk(os.path.join(base_dir(county), "pages")):
        for f in files:
            if f.endswith(".jsonl.gz"):
                rec = man.get(f.split(".")[0])
                if rec:
                    code, vol, tpos = vol_of(rec["path"])
                    if code and vol:
                        vols[(code, vol, os.path.dirname(rec["path"]) if tpos else rec["source_id"])].append((os.path.join(root, f), rec))
    return vols


def load_volume(files: list) -> dict:
    pages = {}
    for path, rec in files:
        _, _, tpos = vol_of(rec["path"])
        with gzip.open(path, "rt") as fh:
            for line in fh:
                r = json.loads(line)
                pos = tpos if tpos else r["pos"]
                pages[pos] = {"page_id": r["page_id"], "source_id": rec["source_id"], "status": r["status"],
                              "label": (r.get("printed_label") or {}).get("label"),
                              "text": (r.get("text") or "\n".join(l[5] for l in r.get("lines") or [])).upper()}
    return pages


def anchors(county: str, force: bool = False) -> int:
    """For each volume read: the index entries located in it, written per source file."""
    man = manifest(county); rows = index_rows(county)
    by_vol = collections.defaultdict(list)                                   # (series, volume) -> index entries naming it
    for k, r in rows.items():
        vol, pg = _ref(r)
        if vol and pg:
            for code in candidates(r):
                by_vol[(code, vol)].append(k)
    out_dir = os.path.join(base_dir(county), "reconcile", "anchors"); os.makedirs(out_dir, exist_ok=True)
    n = 0
    for (code, vol, _copy), files in volume_pages(county, man).items():
        newest = max(os.path.getmtime(p) for p, _ in files)
        dests = {rec["source_id"]: os.path.join(out_dir, rec["source_id"] + ".json.gz") for _, rec in files}
        if not force and all(os.path.exists(d) and os.path.getmtime(d) >= newest for d in dests.values()):
            continue
        pages = load_volume(files); lm = label_map(pages)
        found = collections.defaultdict(list)
        for k in by_vol.get((code, vol), []):
            r = rows[k]; _, pg = _ref(r)
            names = surnames((r.get("_grantors") or []) + (r.get("_grantees") or []))
            best = None
            for pos, how in lm.get(int(pg), []):
                txt = pages[pos]["text"] + " " + pages.get(pos + 1, {}).get("text", "")
                named = sorted(x for x in names if x in txt)
                cand = {"index_id": k, "pos": pos, "page_id": pages[pos]["page_id"], "how": how, "names_on_page": named,
                        "status": "confirmed" if named else "page_located", "series": code, "volume": vol, "page": pg,
                        "inst_no": None if (k.startswith("IB-") or r.get("cause")) else k, "type": r.get("type_code"), "filed": r.get("file_date_raw"),
                        "cause": r.get("cause"), "sensitive": r.get("category") == "sensitive", "index_source": r.get("index_source"),
                        "grantors": r.get("_grantors") or [], "grantees": r.get("_grantees") or [],
                        "primary_series": candidates(r)[0] == code}
                if best is None or (named and not best["names_on_page"]):
                    best = cand
            if best and (best["status"] == "confirmed" or best["primary_series"]):
                found[pages[best["pos"]]["source_id"]].append(best)
        for sid, lst in found.items():                   # an entry filed years outside the volume's own years belongs to another
            yrs = sorted(y for y in (_year(a["filed"]) for a in lst if a["status"] == "confirmed") if y)   # book of the same number
            if len(yrs) >= 10:                           # (Deed Records 42 of 1937 is not Oil and Gas Lease Records 42 of 1966):
                j = max(range(len(yrs)), key=lambda i: bisect.bisect_right(yrs, yrs[i] + 6) - i)   # the volume's years are the densest
                lo, hi = yrs[j], yrs[bisect.bisect_right(yrs, yrs[j] + 6) - 1]                      # six-year run of its entries
                found[sid] = [a for a in lst if (yr := _years(a)) is None or (yr[0] <= hi + 3 and yr[1] >= lo - 3)]
        basis = collections.Counter(h.split(" (")[0] for hits in lm.values() for _, h in hits).most_common(3)
        for sid, dest in dests.items():
            lst = sorted(found.get(sid, []), key=lambda a: (a["pos"], a["index_id"]))
            with gzip.open(dest + ".tmp", "wt") as fh:
                json.dump({"series": code, "volume": vol, "anchors": lst, "built": time.strftime("%Y-%m-%d %H:%M"), "page_number_basis": basis}, fh)
            os.replace(dest + ".tmp", dest); n += 1
    return n


def summary(county: str) -> dict:
    man = manifest(county); rows = index_rows(county)
    delivered = {vol_of(r["path"])[:2] for r in man.values()} - {(None, None)}
    read_vols = {(c, v) for c, v, _ in volume_pages(county, man)}
    located: dict = {}
    adir = os.path.join(base_dir(county), "reconcile", "anchors")
    for f in os.listdir(adir) if os.path.isdir(adir) else []:
        with gzip.open(os.path.join(adir, f), "rt") as fh:
            for a in json.load(fh)["anchors"]:
                cur = located.get(a["index_id"])
                if cur is None or (a["status"] == "confirmed" and cur["status"] != "confirmed"):
                    located[a["index_id"]] = a
    doc_of: dict = {}; unindexed = []
    for root, _, files in os.walk(os.path.join(base_dir(county), "docs")):
        for f in files:
            if f.endswith(".jsonl.gz"):
                with gzip.open(os.path.join(root, f), "rt") as fh:
                    for line in fh:
                        d = json.loads(line)
                        for iid in d.get("index_ids") or []:
                            doc_of[iid] = d["doc_id"]
                        if d.get("kind") == "instrument" and not d.get("index_ids"):
                            unindexed.append({"doc_id": d["doc_id"], "title": d.get("title"), "pages": (d.get("pages") or [])[:3],
                                              "kind": "instrument divided by its text, no index entry located for it"})
                        for x in d.get("possible_unindexed_starts") or []:
                            unindexed.append({"doc_id": d["doc_id"], "title": x["text"], "pages": [x["page_id"]], "line": x["line"],
                                              "kind": "possible instrument start inside the range of an indexed one (a title after a filing stamp): to review"})
    st = collections.Counter(); by_src: collections.Counter = collections.Counter(); links = []
    for k, r in rows.items():
        vol, pg = _ref(r)
        e = {"index_id": k, "book": r.get("book"), "volume": vol, "page": pg, "type": r.get("type_code"), "filed": r.get("file_date_raw")}
        if not vol or not pg:
            e["status"] = "no_reference"
        elif k in located:
            a = located[k]
            e.update({"status": a["status"], "series": a["series"], "page_id": a["page_id"], "pos": a["pos"], "how": a["how"],
                      "names_on_page": a["names_on_page"], "doc_id": doc_of.get(k)})
        else:
            cands = [c for c in candidates(r) if (c, vol) in delivered]
            unread = [c for c in cands if (c, vol) not in read_vols]
            e["status"] = "not_delivered" if not cands else "pending" if unread else "page_not_found"
            if unread: e["candidates_unread"] = unread
        e["index_source"] = r.get("index_source")
        st[e["status"]] += 1; by_src[(r.get("index_source"), e["status"])] += 1; links.append(e)
    out = os.path.join(base_dir(county), "reconcile"); os.makedirs(out, exist_ok=True)
    # in the repository: the entries located in a volume or looked for and not found; the full list (pending ones too,
    # which only restate the index) goes to the regenerable cache, so a cycle does not commit the whole index again
    with gzip.open(os.path.join(out, "index_links.jsonl.gz"), "wt") as fh:
        for e in links:
            if e["status"] in ("confirmed", "page_located", "page_not_found"):
                fh.write(json.dumps(e, separators=(",", ":")) + "\n")
    cache = os.path.join(ROOT, "cad_local", "reconcile"); os.makedirs(cache, exist_ok=True)
    with gzip.open(os.path.join(cache, f"{county}.index_links_all.jsonl.gz"), "wt") as fh:
        for e in links:
            fh.write(json.dumps(e, separators=(",", ":")) + "\n")
    with gzip.open(os.path.join(out, "unindexed.jsonl.gz"), "wt") as fh:
        for d in unindexed:
            fh.write(json.dumps(d, separators=(",", ":")) + "\n")
    s = {"built": time.strftime("%Y-%m-%d %H:%M"), "index_entries": len(links), "by_status": dict(st),
         "by_index_and_status": {f"{a}: {b}": n for (a, b), n in sorted(by_src.items(), key=lambda x: (str(x[0][0]), x[0][1]))}, "volumes_read": len(read_vols),
         "volumes_delivered": len(delivered),
         "scanned_without_index_entry": dict(collections.Counter(u["kind"].split(" (")[0].split(",")[0] for u in unindexed)),
         "note": "entries stay pending until a candidate volume is read; an instrument without an index entry is counted among volumes read only"}
    json.dump(s, open(os.path.join(out, "summary.json"), "w"), indent=1)
    return s


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--county", required=True)
    ap.add_argument("--summary", action="store_true"); ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if not a.summary:
        print(f"{anchors(a.county, a.force)} volume anchor files written", flush=True)
    print(json.dumps(summary(a.county), indent=1))


if __name__ == "__main__":
    main()
