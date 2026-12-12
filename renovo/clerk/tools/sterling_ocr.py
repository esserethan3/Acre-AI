"""Sterling County (48431): build the clerk index from the scanned monthly deliveries.

The clerk sends one folder per month (<year>/<MMYYYY>/) holding two scanned PDFs: the printed GRANTOR / GRANTEE INDEX
for the month (a few pages) and every document recorded that month, in book-page order (one large PDF). 1998 is
index only. Recent months may be split into parts, or arrive as one PDF per document named by its number.

    python -m clerk.tools.sterling_ocr [--workers 100] [--months 2015/032015,...]

Steps (each resumable; results under --out, default /mnt/data/landman/ocr/sterling):
  1. strips   OCR the top 2.3 inches of every page of every PDF (150 dpi). Finds the index pages ("... INDEX ...
              TOTAL PAGE") and keeps each document page's typed header ("JACKIE HIGHTOWER TO STANLEY HEMPSTEAD").
  2. index    OCR every index page in full (300 dpi, word positions) and read its rows: instrument number,
              grantor, grantee, volume/page, type, recorded and instrument dates, legal description.
  3. single   OCR page 1 of one-PDF-per-document deliveries (read like Loving's images).
  4. build    One record per instrument number. Each document is placed in its month's image PDF by book page
              (PDF page = book page - first book page of the month + 1), and that placement is checked against the
              names in the document's own page header; a month whose arithmetic does not check out is placed by the
              headers alone. Writes sterling.jsonl (loaded by the prebuilt_jsonl adapter), review.csv, summary.txt.
"""
import argparse, collections, difflib, csv, datetime, glob, json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor, as_completed

from . import sterling_parse as sp
from ..normalize import sub_key

ROOT = "/mnt/data/landman/E_drive/Sterling"
OUT = "/mnt/data/landman/ocr/sterling"
_MONTH = re.compile(r"^(\d{2})(\d{4})$")
MIN_INST = 8000        # Sterling's instrument numbers start at about 8,500 in Jan 1998


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def _sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def pdf_pages(path):
    r = _sh(["pdfinfo", path])
    m = re.search(r"^Pages:\s+(\d+)", r.stdout, re.M)
    return int(m.group(1)) if m else 0


def months(root):
    out = []
    for y in sorted(os.listdir(root)):
        yd = os.path.join(root, y)
        if not os.path.isdir(yd) or y.startswith((".", "_")):
            continue
        for m in sorted(os.listdir(yd)):
            if _MONTH.match(m) and os.path.isdir(os.path.join(yd, m)):
                out.append(os.path.join(y, m))
    return out


def month_pdfs(root, mrel):
    fs = sorted(f for f in os.listdir(os.path.join(root, mrel)) if f.lower().endswith(".pdf"))
    # "October 2026.pdf" plus "October 2026_Part1..6.pdf": the parts repeat the whole
    whole = {re.sub(r"_Part\d+$", "", os.path.splitext(f)[0]) for f in fs if not re.search(r"_Part\d+\.pdf$", f, re.I)}
    fs = [f for f in fs if not (re.search(r"_Part\d+\.pdf$", f, re.I) and re.sub(r"_Part\d+$", "", os.path.splitext(f)[0]) in whole)]
    return [os.path.join(mrel, f) for f in fs]


def _key(rel):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", rel)


# ------------------------------------------------------------------ 1. strips
def strip_job(root, out, rel):
    dst = os.path.join(out, "strips", _key(rel) + ".json")
    if os.path.exists(dst):
        return rel, None
    path = os.path.join(root, rel)
    n = pdf_pages(path)
    pages = []
    with tempfile.TemporaryDirectory() as td:
        # top 2.3 in of each page at 150 dpi (W wide enough for legal or letter)
        _sh(["pdftoppm", "-r", "150", "-gray", "-x", "0", "-y", "0", "-W", "1400", "-H", "345", "-png", path,
             os.path.join(td, "s")])
        imgs = sorted(glob.glob(os.path.join(td, "s-*.png")), key=lambda p: int(re.search(r"-(\d+)\.png$", p).group(1)))
        for p in imgs:
            pages.append(_sh(["tesseract", p, "-", "--psm", "6"]).stdout)
    json.dump(dict(rel=rel, pages=n, text=pages), open(dst + ".tmp", "w"))
    os.replace(dst + ".tmp", dst)
    return rel, n


def is_index_strip(t):
    u = t.upper()
    return bool(re.search(r"GRANT\w*\s+INDEX|INDEX\s+SECTION|PROBATE\s+INDEX|INDEXING\s+REPORT|PUBLIC\s+SEARCH\s+INDEX|"
                          r"INDEX\s+SEARCH\s+BY", u)) or ("INDEX" in u and ("TOTAL PAGE" in u or "SECTION" in u)) or \
        bool(re.search(r"INST\.?\s*NUMBER.{0,40}INSTRUMENT\s+TYPE.{0,20}PARTY|INST\s+NO\s+NAME\s+GR/G", u))


# ------------------------------------------------------------------ 2. index pages
def index_job(root, out, rel, page):
    dst = os.path.join(out, "index_tsv", "%s.p%03d.tsv" % (_key(rel), page))
    if os.path.exists(dst):
        return
    with tempfile.TemporaryDirectory() as td:
        _sh(["pdftoppm", "-r", "300", "-gray", "-f", str(page), "-l", str(page), "-png", os.path.join(root, rel),
             os.path.join(td, "p")])
        img = glob.glob(os.path.join(td, "p-*.png"))
        tsv = _sh(["tesseract", img[0], "-", "--psm", "6", "-c", "preserve_interword_spaces=1", "tsv"]).stdout if img else ""
    open(dst + ".tmp", "w").write(tsv)
    os.replace(dst + ".tmp", dst)


# ------------------------------------------------------------------ 3. one PDF per document
def single_job(root, out, rel):
    dst = os.path.join(out, "single", _key(rel) + ".txt")
    if os.path.exists(dst):
        return
    with tempfile.TemporaryDirectory() as td:
        _sh(["pdftoppm", "-r", "250", "-gray", "-f", "1", "-l", "1", "-png", os.path.join(root, rel), os.path.join(td, "p")])
        img = glob.glob(os.path.join(td, "p-*.png"))
        txt = _sh(["tesseract", img[0], "-", "--psm", "3"]).stdout if img else ""
    open(dst + ".tmp", "w").write(txt)
    os.replace(dst + ".tmp", dst)


def run_pool(workers, jobs, label):
    if not jobs:
        log("%s: nothing to do" % label)
        return
    log("%s: %d jobs on %d workers" % (label, len(jobs), workers))
    done, t0 = 0, time.time()
    with ProcessPoolExecutor(workers) as ex:
        futs = [ex.submit(*j) for j in jobs]
        for f in as_completed(futs):
            f.result()
            done += 1
            if done % max(1, len(jobs) // 20) == 0 or done == len(jobs):
                log("  %s %d/%d (%.0fs)" % (label, done, len(jobs), time.time() - t0))


# ------------------------------------------------------------------ 4. build
_STOP = set("""BANK FIRST NATIONAL TRUST COMPANY ESTATE DECEASED DEC'D TEXAS ENERGY PRESIDENT TRUSTEE PARTNERS
INVESTMENTS RESOURCES PRODUCTS SUPPLY SERVICES AMERICAS STATE CITY COUNTY STERLING PUBLIC THE AND LLC INC LTD CORP
CORPORATION PRODUCTION OPERATING EXPLORATION MINERALS ROYALTY ROYALTIES PETROLEUM INDEPENDENT EXECUTOR EXECUTRIX
ADMINISTRATOR AGENT ATTORNEY ATTY HEIRS UNKNOWN ETAL ETUX WIFE HUSBAND MANAGEMENT HOLDINGS GROUP ASSOCIATES""".split())


def _tokens(names):
    t = set()
    for nm in names:
        for w in re.findall(r"[A-Z]{4,}", (nm or "").upper()):
            if w not in _STOP:
                t.add(w)
    return t


def _iso(d):
    try:
        return datetime.datetime.strptime(d, "%m/%d/%Y").date().isoformat()
    except (TypeError, ValueError):
        return None


def _num(s):
    s = (s or "").replace("O", "0").replace("o", "0").replace("I", "1").replace("l", "1")
    return s if s.isdigit() else None


def _month_window(mrel):
    m = re.search(r"(\d{2})(\d{4})$", mrel)
    mm, yy = int(m.group(1)), int(m.group(2))
    first = datetime.date(yy, mm, 1)
    last = (datetime.date(yy + (mm == 12), mm % 12 + 1, 1) - datetime.timedelta(days=1))
    return first, last


def fix_dates(d, stats):
    first, last = _month_window(d["month"])
    lo, hi = first - datetime.timedelta(days=120), last + datetime.timedelta(days=5)
    rec = datetime.date.fromisoformat(d["recorded"]) if d["recorded"] else None
    d.setdefault("date_flags", [])
    if rec is None:
        d["recorded"] = first.isoformat()
        d["date_flags"].append("date_from_index_month")
        stats["date_from_index_month"] += 1
    elif not (lo <= rec <= hi):
        try:
            alt = rec.replace(year=first.year)
        except ValueError:
            alt = None
        if alt and lo <= alt <= hi:
            d["recorded"] = alt.isoformat()
            d["date_flags"].append("date_year_fixed")
            stats["date_year_fixed"] += 1
        else:
            d["recorded"] = first.isoformat()
            d["date_flags"].append("date_from_index_month")
            stats["date_from_index_month"] += 1
    if d["inst_date"]:
        idt = datetime.date.fromisoformat(d["inst_date"])
        if idt.year < 1850 or idt > datetime.date.fromisoformat(d["recorded"]) + datetime.timedelta(days=5):
            d["inst_date"] = None
            stats["instrument_date_dropped"] += 1


def clean_name(nm):
    nm = re.sub(r"\s+", " ", nm or "")
    # debris from the volume / page / type columns: "THAGARD, GREG nF 40 LIS_P*"
    nm = re.split(r"\s+\S{0,3}\s*\d{1,4}\s+\S*\*|\s+\d{1,4}\s+\d{1,4}\b|\s+\d{2}/\d{2}/\d{4}", nm)[0]
    return nm.strip(" ,.;:'‘’`|_")


def clean_type(t):
    t = re.sub(r"[*/€_\\|]+", " ", (t or "").upper())
    t = re.sub(r"\s+", " ", t).strip(" .,:;-")
    t = re.sub(r"^(?:[A-Z]{1,2}\d+|\d+)\s+", "", t)   # OCR junk caught from the page column
    return t or "UNKNOWN"


def build(root, out, mlist):
    docs = {}            # refer -> merged record
    month_docs = collections.defaultdict(set)
    month_pages = {}     # mrel -> [(rel, pdf_page, header text)]
    singles = []
    stats = collections.Counter()
    index_pages_by_month = collections.defaultdict(list)
    for mrel in mlist:
        pages = []
        for rel in month_pdfs(root, mrel):
            if re.fullmatch(r"\d{3,7}\.pdf", os.path.basename(rel), re.I):
                singles.append(rel)
                continue
            sj = os.path.join(out, "strips", _key(rel) + ".json")
            if not os.path.exists(sj):
                stats["pdf_without_strips"] += 1
                continue
            s = json.load(open(sj))
            for i, t in enumerate(s["text"], 1):
                if is_index_strip(t):
                    index_pages_by_month[mrel].append((rel, i))
                else:
                    pages.append((rel, i, t.upper()))
        month_pages[mrel] = pages
    # index rows
    for mrel in mlist:
        kind = name = None
        for rel, pg in index_pages_by_month[mrel]:
            f = os.path.join(out, "index_tsv", "%s.p%03d.tsv" % (_key(rel), pg))
            if not os.path.exists(f):
                stats["index_page_not_ocrd"] += 1
                continue
            text = open(f, encoding="utf8", errors="replace").read()
            fmt, rows = sp.parse_report(text)          # the 2020-on printouts
            if fmt:
                stats["index_pages_" + fmt] += 1
            else:
                kind, _, rows = sp.parse_page(text, kind, name)
                name = getattr(sp.parse_page, "last_name", None)
            stats["index_pages"] += 1
            for r in rows:
                ref = _num(r["refer"])
                if not ref:
                    continue
                ref = ref.lstrip("0") or ref
                if int(ref) < MIN_INST:
                    stats["junk_rows_dropped"] += 1      # OCR noise read as a row ("0", "12", ...)
                    continue
                stats["index_rows"] += 1
                d = docs.setdefault(ref, dict(refer=ref, grantors=[], grantees=[], vol=None, page=None, types=collections.Counter(),
                                              recorded=None, inst_date=None, legals=[], month=mrel, index_src="%s#p%d" % (rel, pg)))
                month_docs[mrel].add(ref)
                for role, nm in (("grantors", r["grantor"]), ("grantees", r["grantee"])):
                    nm = clean_name(nm)
                    k = re.sub(r"[^A-Z0-9]", "", nm.upper())
                    have = [re.sub(r"[^A-Z0-9]", "", x.upper()) for x in d[role]]
                    if len(k) < 2 or any(k == h or difflib.SequenceMatcher(None, k, h).ratio() > 0.9 for h in have):
                        continue
                    d[role].append(nm)
                d["vol"] = d["vol"] or _num(r["vol"])
                d["page"] = d["page"] or _num(r["page"])
                if r["type"]:
                    d["types"][clean_type(r["type"])] += 1
                d["recorded"] = d["recorded"] or _iso(r["recorded"])
                d["inst_date"] = d["inst_date"] or _iso(r["inst_date"])
                lg = re.sub(r"\s+", " ", r["legal"] or "").strip(" ‘’'`:.")
                if len(lg) > 2 and lg not in d["legals"]:
                    d["legals"].append(lg)
    # recording dates must fall in (or just before) the month the index covers; OCR misreads years (9019, 7012, 1938)
    for ref, d in docs.items():
        fix_dates(d, stats)
    # place documents in the month's image PDF
    for mrel in mlist:
        place_month(docs, sorted(month_docs[mrel], key=int), month_pages[mrel], stats)
    # records
    recs = []
    for ref, d in sorted(docs.items(), key=lambda x: int(x[0])):
        legals, lots, seen = [], [], set()
        segs = [x for lg in d["legals"] for x in re.split(r"\.\s+|;\s*", lg) if x.strip()]
        for lg in segs:
            ls, lts, _ = sp.legal(lg)
            for l in ls:
                k = (l["section"], l["block"], l["abstract"], l["survey"])
                if k not in seen:
                    seen.add(k)
                    legals.append(l)
            for l in lts:
                sk, town = sub_key(l["subdivision"])
                lots.append(dict(l, sub_key=sk, town=l["town"] or town))
        typ = d["types"].most_common(1)[0][0] if d["types"] else "UNKNOWN"
        flags = ["ocr_print_index"] + d.get("date_flags", [])
        if not legals and not lots:
            flags.append("no_legal" if not d["legals"] or all(x.startswith("SEE INST") for x in d["legals"]) else "legal_unparsed")
        img = d.get("image")
        if img:
            flags += img["flags"]
        else:
            flags.append("no_image")
        recs.append(dict(kind="instrument", series="OPR", inst_key=ref, inst_number=ref, volume=d["vol"], page=d["page"],
                         inst_type_raw=typ, recorded_date=d["recorded"], instrument_date=d["inst_date"],
                         description="; ".join(d["legals"])[:2000], source_page=None,
                         confidence=0.9 if (d["grantors"] and d["recorded"]) else 0.7, flags=";".join(flags),
                         parties=[["grantor", x] for x in d["grantors"]] + [["grantee", x] for x in d["grantees"]],
                         legals=legals, refs=[], lots=lots,
                         image_rel=("%s#p=%d-%d" % (img["rel"], img["first"], img["last"])) if img else None,
                         pages=(img["last"] - img["first"] + 1) if img else None, related_doc=None,
                         index_src=d["index_src"]))
    # one PDF per document (no index yet)
    from ..adapters import ocr_index
    for rel in singles:
        ref = os.path.splitext(os.path.basename(rel))[0].lstrip("0")
        if ref in docs:
            continue      # already indexed (and placed) from a monthly index
        f = os.path.join(out, "single", _key(rel) + ".txt")
        t = open(f).read() if os.path.exists(f) else ""
        typ, _ = ocr_index.doc_type(t)
        g, e, pc = ocr_index.parties(t)
        if pc not in (0.65, 0.6, 0.75):
            g, e = [], []
        legs = ocr_index.legals(t)
        y, mm = re.search(r"/(\d{2})(\d{4})/", "/" + rel).group(2), re.search(r"/(\d{2})(\d{4})/", "/" + rel).group(1)
        flags = ["ocr_index", "single_pdf"] + ([] if typ else ["ocr_no_type"]) + ([] if (g or e) else ["parties_pending"])
        recs.append(dict(kind="instrument", series="OPR", inst_key=ref, inst_number=ref, volume=None, page=None,
                         inst_type_raw=typ or "UNKNOWN", recorded_date=None, instrument_date=None,
                         description=re.sub(r"\s+", " ", t)[:2000], source_page=None, confidence=0.5, flags=";".join(flags),
                         parties=[["grantor", x] for x in g] + [["grantee", x] for x in e], legals=legs, refs=[], lots=[],
                         image_rel=rel, pages=pdf_pages(os.path.join(root, rel)), related_doc=None,
                         index_src=None, received_month="%s-%s" % (y, mm)))
        stats["single_pdf_docs"] += 1
    return recs, stats


def place_month(docs, refs, pages, stats):
    """Set docs[ref]['image'] = {rel, first, last, flags} for the month's documents."""
    if not refs:
        return
    if not pages:
        stats["docs_month_without_images"] += len(refs)
        return
    head = [t[:420] for _, _, t in pages]
    toks = {r: _tokens(docs[r]["grantors"] + docs[r]["grantees"]) for r in refs}

    def score(r, i):
        if i < 0 or i >= len(pages) or not toks[r]:
            return 0
        return sum(1 for w in toks[r] if w in head[i])

    # documents per volume; each volume is a run of consecutive book pages in the image PDF
    byvol = collections.defaultdict(list)
    for r in refs:
        if docs[r]["page"] and docs[r]["vol"]:
            byvol[docs[r]["vol"]].append(r)
    starts = {}
    for vol, rs in byvol.items():
        base = min(int(docs[r]["page"]) for r in rs)
        testable = [r for r in rs if toks[r]]
        best, best_off = -1, 0
        for off in range(-len(pages), len(pages)):
            s = sum(1 for r in testable if score(r, int(docs[r]["page"]) - base + off) > 0)
            if s > best or (s == best and abs(off) < abs(best_off)):
                best, best_off = s, off
        rate = best / len(testable) if testable else 0
        if rate >= 0.5 and best >= 2 or (testable and best == len(testable)):
            stats["vol_runs_placed_by_page"] += 1
            for r in rs:
                i = int(docs[r]["page"]) - base + best_off
                if not (0 <= i < len(pages)):
                    continue
                fl = []
                if toks[r] and score(r, i) == 0:
                    # a page or two off (an unrecorded cover sheet, a missing scan): take the neighbour that names it
                    alt = [j for j in (i - 1, i + 1, i - 2, i + 2) if score(r, j) > 0]
                    if alt:
                        i, fl = alt[0], ["image_shifted"]
                    else:
                        fl = ["image_unconfirmed"]
                elif not toks[r]:
                    fl = ["image_unconfirmed"]
                starts[r] = (i, fl)
        else:
            stats["vol_runs_placed_by_header"] += 1
            for r in rs:
                cand = sorted(((score(r, i), -i) for i in range(len(pages))), reverse=True)
                if cand and cand[0][0] >= 2:
                    starts[r] = (-cand[0][1], ["image_by_header"])
    # documents without a usable volume/page: by header alone
    for r in refs:
        if r not in starts and toks[r] and not (docs[r]["page"] and docs[r]["vol"]):
            cand = sorted(((score(r, i), -i) for i in range(len(pages))), reverse=True)
            if cand and cand[0][0] >= 2:
                starts[r] = (-cand[0][1], ["image_by_header"])
    # page ranges: up to the next document's first page in the same file
    order = sorted(starts.items(), key=lambda x: x[1][0])
    taken = set()
    for k, (r, (i, fl)) in enumerate(order):
        if i in taken:
            fl = fl + ["image_page_shared"]
        taken.add(i)
        nxt = next((order[j][1][0] for j in range(k + 1, len(order)) if order[j][1][0] > i), len(pages))
        last = min(nxt - 1, i + 39)
        while last > i and pages[last][0] != pages[i][0]:
            last -= 1
        docs[r]["image"] = dict(rel=pages[i][0], first=pages[i][1], last=pages[last][1], flags=fl)
        stats["docs_with_image"] += 1
        stats["image_" + (fl[0] if fl else "confirmed")] += 1
    stats["docs_without_image"] += len(refs) - len(starts)


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.tools.sterling_ocr")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) - 8))
    ap.add_argument("--months", help="comma list like 2015/032015 (trial)")
    ap.add_argument("--build-only", action="store_true")
    a = ap.parse_args()
    for d in ("strips", "index_tsv", "single"):
        os.makedirs(os.path.join(a.out, d), exist_ok=True)
    ml = months(a.root)
    if a.months:
        want = set(a.months.split(","))
        ml = [m for m in ml if m in want]
    log("%d month folders" % len(ml))
    if not a.build_only:
        pdfs = [rel for m in ml for rel in month_pdfs(a.root, m)]
        singles = [r for r in pdfs if re.fullmatch(r"\d{3,7}\.pdf", os.path.basename(r), re.I)]
        multi = [r for r in pdfs if r not in singles]
        # biggest first so the long PDFs don't finish last
        multi.sort(key=lambda r: -os.path.getsize(os.path.join(a.root, r)))
        run_pool(a.workers, [(strip_job, a.root, a.out, r) for r in multi], "1 strips")
        jobs = []
        for r in multi:
            s = json.load(open(os.path.join(a.out, "strips", _key(r) + ".json")))
            jobs += [(index_job, a.root, a.out, r, i) for i, t in enumerate(s["text"], 1) if is_index_strip(t)]
        run_pool(a.workers, jobs, "2 index pages")
        run_pool(a.workers, [(single_job, a.root, a.out, r) for r in singles], "3 single-document PDFs")
    log("4 build")
    recs, st = build(a.root, a.out, ml)
    with open(os.path.join(a.out, "sterling.jsonl"), "w") as fh:
        for r in recs:
            fh.write(json.dumps(r) + "\n")
    with open(os.path.join(a.out, "review.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["inst", "recorded", "vol", "page", "type", "grantors", "grantees", "legal_text", "tracts", "lots", "image",
                    "flags", "index_page"])
        for r in recs:
            w.writerow([r["inst_key"], r["recorded_date"], r["volume"], r["page"], r["inst_type_raw"],
                        " | ".join(n for k, n in r["parties"] if k == "grantor"),
                        " | ".join(n for k, n in r["parties"] if k == "grantee"), r["description"][:200],
                        " | ".join("%s S%s B%s A%s" % (l.get("survey") or "", l.get("section"), l.get("block"), l.get("abstract"))
                                   for l in r["legals"]),
                        " | ".join("L%s B%s %s" % (l["lot"], l["block"], l["subdivision"]) for l in r["lots"]),
                        r["image_rel"], r["flags"], r.get("index_src")])
    n = len(recs) or 1
    pct = lambda f: 100.0 * sum(1 for r in recs if f(r)) / n
    yrs = sorted(r["recorded_date"][:4] for r in recs if r["recorded_date"])
    types = collections.Counter(r["inst_type_raw"] for r in recs)
    lines = ["Sterling County clerk index built %s" % time.strftime("%Y-%m-%d %H:%M"),
             "instruments: %d  (recorded %s to %s)" % (len(recs), yrs[0] if yrs else "?", yrs[-1] if yrs else "?"),
             "with grantor+grantee: %.1f%%  with recorded date: %.1f%%  with vol/page: %.1f%%" % (
                 pct(lambda r: any(k == "grantor" for k, _ in r["parties"]) and any(k == "grantee" for k, _ in r["parties"])),
                 pct(lambda r: r["recorded_date"]), pct(lambda r: r["volume"] and r["page"])),
             "with a tract (sec/blk or abstract): %.1f%%  with a town lot: %.1f%%  'SEE INSTRUMENT' only: %.1f%%" % (
                 pct(lambda r: r["legals"]), pct(lambda r: r["lots"]), pct(lambda r: "no_legal" in r["flags"])),
             "with an image: %.1f%%" % pct(lambda r: r["image_rel"]),
             "counts: " + ", ".join("%s=%d" % kv for kv in sorted(st.items())),
             "top types: " + ", ".join("%s=%d" % kv for kv in types.most_common(60))]
    open(os.path.join(a.out, "summary.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    log("wrote %s" % os.path.join(a.out, "sterling.jsonl"))


if __name__ == "__main__":
    main()
