#!/usr/bin/env python3
"""
lgs_ocr — every page of a county's delivered archive through a recorded processing route, file by
file from the manifest (lgs_manifest.py), with a durable result per page and a checkpoint that a
restart resumes from.
    export ACRE_LGS_LINK='<the share link>'
    python3 platform/etl/lgs_ocr.py --county Martin --run --hours 1.8        # process queued files until the time is up
    python3 platform/etl/lgs_ocr.py --county Martin --run --only "Deed Records/DR VOL 1.pdf"
    python3 platform/etl/lgs_ocr.py --county Martin --status                 # the queue and the page states, from the results on disk

A page's route, in order: its native image (a PDF page's own scan, extracted as stored, or a TIFF
frame) is hashed, so the same scan delivered twice (a volume's PDF and its TIFF set) is read once
and every occurrence is linked to that reading; the image's ink is measured, so a page is called
blank from the image, never from an empty reading; tesseract reads it at 300 dpi (words, lines with
boxes, confidences); a page read poorly is checked for rotation and read again turned; the reading
is classed:
    transcribed            typed or printed text read with good confidence (machine reading, not reviewed)
    partial                some text read well, some not (a stamp, a signature block, mixed hands)
    handwriting_unreadable cursive that the local reader cannot read: the machine text is kept, marked
                           unreliable, and the page goes to the transcription queue
    image_mostly           a drawing (a plat, a map) or a page with little text: kept for visual review
    blank                  the image has (almost) no ink
    duplicate              the same scan as a page already read: the result is the other page's
    failed                 the page could not be decoded or read: the error is kept and the page retried
Results go to data/records/<county>/pages/<series>/<source_id>.jsonl.gz (one line a page) once a whole
file is done; pages finished before an interruption wait in cad_local/ocr_work/<source_id>.partial.jsonl
and are not read again. A cached copy of a source file is deleted once its results are written (the
delivery itself is untouched, on the drive). Nothing is uploaded anywhere.
"""
from __future__ import annotations
import argparse, collections, csv, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PIPELINE = "pages-2"                                            # pages-2: the ruled-table retry
DPI = 300
SERIES_ORDER = ["Official Public Records", "OGL Records", "Deed Records", "Deed Trust", "Mechanics Lein", "Federal Tax Lein", "State Tax Lein",
                "Abstract of Judgement", "ACL", "Plats Vol 1-5", "Field Notes", "District Court Minutes", "Probate Minutes", "Index Books",
                "OPR Index", "Updated OPR Indexes"]            # PDFs before the TIFF sets that repeat them, so a repeat is found, not read twice


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")


def out_dir(county: str) -> str:
    return os.path.join(ROOT, "data", "records", county.lower(), "pages")


def work_dir() -> str:
    return os.environ.get("ACRE_OCR_WORK") or os.path.join(ROOT, "cad_local", "ocr_work")


def result_path(county: str, rec: dict) -> str:
    return os.path.join(out_dir(county), slug(rec["series"]), rec["source_id"] + ".jsonl.gz")


def engine() -> str:
    v = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.split("\n")[0].strip()
    return f"{v} (eng, LSTM, psm 3, {DPI} dpi)"


# ------------------------------------------------------------------ images --
def pdf_image_list(path: str) -> dict:
    """Per page: the scans stored on it (pdfimages -list)."""
    out = collections.defaultdict(list)
    txt = subprocess.run(["pdfimages", "-list", path], capture_output=True, text=True).stdout.splitlines()[2:]
    for line in txt:
        p = line.split()
        if len(p) >= 14 and p[2] == "image":
            out[int(p[0])].append({"w": int(p[3]), "h": int(p[4]), "color": p[5], "bpc": int(p[7]), "enc": p[8], "xppi": p[12], "yppi": p[13]})
    return out


def native_image(path: str, fmt: str, pos: int, tmp: str, imgs: list | None):
    """The page as scanned. A PDF page holding one scan gives that scan, extracted as stored; any other
    PDF page (several images, vector content) is rendered at 300 dpi."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    if fmt == "pdf":
        if imgs and len(imgs) == 1:
            base = os.path.join(tmp, f"n{pos}")
            subprocess.run(["pdfimages", "-f", str(pos), "-l", str(pos), "-png", path, base], check=True, capture_output=True, timeout=300)
            fn = next(os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith(f"n{pos}-") and f.endswith(".png"))
            im = Image.open(fn); im.load(); os.remove(fn)
            try:
                dpi = float(imgs[0]["xppi"])
            except ValueError:
                dpi = 300.0
            return im, dpi, "native scan"
        base = os.path.join(tmp, f"r{pos}")
        subprocess.run(["pdftoppm", "-f", str(pos), "-l", str(pos), "-r", str(DPI), "-gray", "-png", path, base], check=True, capture_output=True, timeout=300)
        fn = next(os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith(f"r{pos}-") and f.endswith(".png"))
        im = Image.open(fn); im.load(); os.remove(fn)
        return im, float(DPI), "rendered (page is not a single scan)"
    im = Image.open(path)
    im.seek(pos - 1); im.load()
    dpi = (im.info.get("dpi") or (300, 300))[0] or 300
    return im.copy(), float(dpi), "native scan"


def image_hash(im) -> str:
    return hashlib.sha1(f"{im.mode}{im.size}".encode() + im.tobytes()).hexdigest()


def to_ocr(im, dpi: float):
    """Gray at 300 dpi, the resolution tesseract is tuned for."""
    from PIL import Image
    g = im.convert("L")
    if dpi and abs(dpi - DPI) > 10:
        s = DPI / dpi
        g = g.resize((max(1, round(g.width * s)), max(1, round(g.height * s))), Image.Resampling.LANCZOS)
    return g


def ink(g) -> float:
    """Share of dark pixels, on a small copy: the image test for a blank page."""
    small = g.resize((max(1, g.width // 8), max(1, g.height // 8)))
    h = small.histogram()
    return round(sum(h[:128]) / max(1, small.width * small.height), 4)


# ------------------------------------------------------------------- reading --
def tesseract(png: str, base: str, psm: int = 3) -> dict:
    subprocess.run(["tesseract", png, base, "-l", "eng", "--psm", str(psm), "tsv"], check=True, capture_output=True, timeout=600,
                   env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    lines: dict = collections.OrderedDict(); words = []
    with open(base + ".tsv") as fh:
        for r in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
            t = (r.get("text") or "").strip()
            if r["level"] != "5" or not t:
                continue
            c = float(r["conf"]); x, y, w, h = (int(r[k]) for k in ("left", "top", "width", "height"))
            words.append(c)
            k = (r["block_num"], r["par_num"], r["line_num"])
            L = lines.setdefault(k, {"x": x, "y": y, "x2": x + w, "y2": y + h, "t": [], "c": []})
            L["x"] = min(L["x"], x); L["y"] = min(L["y"], y); L["x2"] = max(L["x2"], x + w); L["y2"] = max(L["y2"], y + h)
            L["t"].append(t); L["c"].append(c)
    os.remove(base + ".tsv")
    out_lines = [[L["x"], L["y"], L["x2"] - L["x"], L["y2"] - L["y"], round(sum(L["c"]) / len(L["c"])), " ".join(L["t"])] for L in lines.values()]
    good = [c for c in words if c >= 0]
    return {"lines": out_lines, "words": len(words), "mean_conf": round(sum(good) / len(good), 1) if good else 0.0,
            "low_conf_share": round(sum(1 for c in good if c < 60) / len(good), 3) if good else 1.0}


def osd_rotation(png: str) -> tuple[int, float]:
    r = subprocess.run(["tesseract", png, "-", "--psm", "0"], capture_output=True, text=True, timeout=120, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    m = re.search(r"Rotate: (\d+)", r.stdout); c = re.search(r"Orientation confidence: ([\d.]+)", r.stdout)
    return (int(m.group(1)) if m else 0), (float(c.group(1)) if c else 0.0)


def classify(rd: dict, ink_share: float) -> str:
    if ink_share < 0.004 and rd["words"] < 5:
        return "blank"
    if rd["words"] >= 25 and rd["mean_conf"] >= 70 and rd["low_conf_share"] <= 0.30:
        return "transcribed"
    if rd["words"] < 25 and ink_share >= 0.02:
        return "image_mostly"
    if rd["mean_conf"] < 50 and rd["low_conf_share"] >= 0.55:
        return "handwriting_unreadable"
    return "partial"


_LABEL = re.compile(r"^\s*(?:page\s*)?(\d{1,5})\s*$", re.I)


def printed_label(lines: list, height: int) -> dict | None:
    """A page number printed in the top or bottom margin, read from the OCR lines: kept apart from the
    page's position in the file, never assumed equal to it."""
    for x, y, w, h, c, t in lines:
        if (y < height * 0.07 or y > height * 0.94) and c >= 60:
            m = _LABEL.match(t)
            if m:
                return {"label": m.group(1), "where": "top margin" if y < height * 0.07 else "bottom margin", "conf": c}
    for x, y, w, h, c, t in lines[:3]:
        m = re.match(r"^\s*(\d{1,5})\b", t)
        if m and y < height * 0.07 and c >= 60:
            return {"label": m.group(1), "where": "start of the first line", "conf": c}
    return None


_HASHDB = None


def _known(h: str) -> str | None:
    """The page already read with this scan, from the hash store the parent keeps (read-only here)."""
    global _HASHDB
    db = os.path.join(work_dir(), "hashes.sqlite")
    if not os.path.exists(db):
        return None
    if _HASHDB is None:
        import sqlite3
        _HASHDB = sqlite3.connect(f"file:{db}?mode=ro", uri=True, check_same_thread=False, timeout=30)
    try:
        r = _HASHDB.execute("SELECT page_id FROM h WHERE hash = ?", (h,)).fetchone()
    except Exception:                                                            # noqa: BLE001 - a store being written: read the page
        return None
    return r[0] if r else None


class HashStore:
    """img_hash -> page_id for every page read (not itself a duplicate), in cad_local/ocr_work/hashes.sqlite:
    the workers look a scan up before reading it; the parent adds each page as it is read."""
    def __init__(self, county: str):
        import sqlite3
        os.makedirs(work_dir(), exist_ok=True)
        self.db = sqlite3.connect(os.path.join(work_dir(), "hashes.sqlite"), timeout=120)   # several readers may share it
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS h (hash TEXT PRIMARY KEY, page_id TEXT)")
        if not self.db.execute("SELECT 1 FROM h LIMIT 1").fetchone():
            for hsh, pid in known_hashes(county).items():
                self.db.execute("INSERT OR IGNORE INTO h VALUES (?, ?)", (hsh, pid))
        self.db.commit()

    def get(self, h: str) -> str | None:
        r = self.db.execute("SELECT page_id FROM h WHERE hash = ?", (h,)).fetchone()
        return r[0] if r else None

    def add(self, h: str, page_id: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO h VALUES (?, ?)", (h, page_id)); self.db.commit()

    def __len__(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM h").fetchone()[0]


def text_layer(path: str, pos: int) -> dict | None:
    """A PDF page's own text (a born-digital print, not a scan): the words exactly as stored, with their
    line boxes in 300-dpi pixels. None when the page carries no text."""
    r = subprocess.run(["pdftotext", "-f", str(pos), "-l", str(pos), "-bbox-layout", path, "-"], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return None
    import html
    k = DPI / 72.0
    pm = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', r.stdout)
    words = []
    for m in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', r.stdout, re.S):
        x0, y0, x1, y1 = (float(m.group(i)) * k for i in range(1, 5))
        words.append((x0, y0, x1, y1, html.unescape(m.group(5))))
    rows: list[list] = []                                                  # printed reports are tables: a line is a row across the columns
    for wd in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        cy = (wd[1] + wd[3]) / 2
        if rows and abs(rows[-1][0] - cy) <= max(4.0, (wd[3] - wd[1]) * 0.4):
            rows[-1][1].append(wd)
        else:
            rows.append([cy, [wd]])
    lines = []
    for _, ws in rows:
        ws.sort(key=lambda w: w[0])
        x0, y0 = min(w[0] for w in ws), min(w[1] for w in ws); x1, y1 = max(w[2] for w in ws), max(w[3] for w in ws)
        lines.append([round(x0), round(y0), round(x1 - x0), round(y1 - y0), 100, " ".join(w[4] for w in ws)])
    if sum(len(l[5]) for l in lines) < 40:
        return None
    w, h = (round(float(pm.group(1)) * k), round(float(pm.group(2)) * k)) if pm else (0, 0)
    return {"lines": lines, "w": w, "h": h, "words": sum(len(l[5].split()) for l in lines)}


def erase_rules(g, min_run: int = 100):
    """The page with its long horizontal and vertical rules turned white, or None when it has few (not a table
    or ruled form). A rule is a dark run of a third of an inch or more at 300 dpi."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    a = np.asarray(g); dark = a < 128
    h = np.asarray(ndimage.binary_opening(dark, structure=np.ones((1, min_run), bool)), dtype=bool)
    v = np.asarray(ndimage.binary_opening(dark, structure=np.ones((min_run, 1), bool)), dtype=bool)
    rows = int((h.sum(axis=1) > min_run).sum()); cols = int((v.sum(axis=0) > min_run).sum())
    if rows < 8 or cols < 6:
        return None
    mask = np.asarray(ndimage.binary_dilation(np.logical_or(h, v), iterations=1), dtype=bool)
    b = a.copy(); b[mask] = 255
    return Image.fromarray(b)


def confident_words(rd: dict) -> int:
    return sum(len(l[5].split()) for l in rd.get("lines") or [] if l[4] >= 60)


def process_page(args: tuple) -> dict:
    path, fmt, pos, imgs, page_id = args[:5]
    t0 = time.time()
    rec = {"page_id": page_id, "pos": pos, "pipeline": PIPELINE, "processed": time.strftime("%Y-%m-%dT%H:%M:%S")}
    tmp = tempfile.mkdtemp(prefix="pg", dir=work_dir())
    try:
        if fmt == "pdf" and not imgs:
            tl = text_layer(path, pos)                                       # a printed report, not a scan: its own text is exact
            if tl:
                txt = "\n".join(l[5] for l in tl["lines"])
                rec.update({"img_hash": "text:" + hashlib.sha1(txt.encode()).hexdigest(), "w": tl["w"], "h": tl["h"], "ocr_w": tl["w"], "ocr_h": tl["h"],
                            "image_from": "embedded text layer", "words": tl["words"], "mean_conf": 100.0, "low_conf_share": 0.0, "lines": tl["lines"],
                            "status": "transcribed", "text": txt, "text_source": "the PDF's own text layer (exact, no OCR)", "rotated": 0})
                lab = printed_label(tl["lines"], tl["h"] or 3300)
                if lab: rec["printed_label"] = lab
                seen = _known(rec["img_hash"])
                if seen and seen != page_id:
                    rec = {k: rec[k] for k in ("page_id", "pos", "pipeline", "processed", "img_hash", "image_from")}
                    rec.update({"status": "duplicate", "duplicate_of": seen})
                rec["ms"] = int((time.time() - t0) * 1000)
                return rec
        im, dpi, how = native_image(path, fmt, pos, tmp, imgs)
        rec.update({"img_hash": image_hash(im), "w": im.width, "h": im.height, "dpi": dpi, "mode": im.mode, "image_from": how})
        seen = _known(rec["img_hash"])
        if seen and seen != page_id:
            rec.update({"status": "duplicate", "duplicate_of": seen, "ms": int((time.time() - t0) * 1000)})
            return rec
        g = to_ocr(im, dpi); del im
        rec["ink"] = ink(g)
        png = os.path.join(tmp, "p.png"); g.save(png)
        rd = tesseract(png, os.path.join(tmp, "o"))
        rot = 0
        if rd["mean_conf"] < 60 and rec["ink"] >= 0.004:
            r, conf = osd_rotation(png)
            if r and conf >= 2.0:
                g2 = g.rotate(-r, expand=True); g2.save(png)
                rd2 = tesseract(png, os.path.join(tmp, "o"))
                if rd2["mean_conf"] > rd["mean_conf"] + 5:
                    rd, rot = rd2, r; g = g2
        first = classify(rd, rec["ink"])
        if first == "partial" or (first == "handwriting_unreadable" and rd["mean_conf"] >= 45):
            ge = erase_rules(g)                                                   # a table or ruled form: its rules break the lines of text
            if ge is not None:
                ge.save(png); rd3 = tesseract(png, os.path.join(tmp, "o"))
                if confident_words(rd3) > 1.2 * confident_words(rd) + 5:
                    rd = rd3; rec["method"] = "ruling lines erased before reading (a table or ruled form)"
        rec.update({"rotated": rot, "words": rd["words"], "mean_conf": rd["mean_conf"], "low_conf_share": rd["low_conf_share"],
                    "lines": rd["lines"], "ocr_w": g.width, "ocr_h": g.height})
        rec["status"] = classify(rd, rec["ink"])
        lab = printed_label(rd["lines"], g.height)
        if lab: rec["printed_label"] = lab
        rec["text"] = "\n".join(l[5] for l in rd["lines"])
        if rec["status"] == "handwriting_unreadable":
            rec["text_reliability"] = "unreliable: cursive read by a typed-text engine; kept for search hints only, not a transcription"
    except Exception as e:                                                        # noqa: BLE001 - the page is kept, marked, retried
        rec.update({"status": "failed", "error": f"{type(e).__name__}: {str(e)[:300]}"})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rec["ms"] = int((time.time() - t0) * 1000)
    return rec


# ------------------------------------------------------------------- queue --
def page_text(r: dict) -> str:
    """A stored page's text: its lines joined (the text is not stored twice)."""
    return r.get("text") or "\n".join(l[5] for l in r.get("lines") or [])


EXT_FORMAT = {".pdf": "pdf", ".tif": "tiff", ".tiff": "tiff", ".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png"}


def manifest(county: str) -> list[dict]:
    """The manifest's rows, with the page counts read at processing merged in; a row not counted yet
    takes its format from its name (its page count stays unknown)."""
    p = os.path.join(ROOT, "data", "records", county.lower(), "manifest", "files.jsonl")
    rows = [json.loads(l) for l in open(p)]
    later = {}
    if os.path.exists(counted_path(county)):
        for line in open(counted_path(county)):
            try:
                r = json.loads(line); later[r["source_id"]] = r
            except json.JSONDecodeError:
                pass
    for r in rows:
        if r.get("pages") is None and r["source_id"] in later:
            r.update({"pages": later[r["source_id"]]["pages"], "format": later[r["source_id"]]["format"], "counted_at_processing": True})
            r.pop("page_error", None)
        if not r.get("format"):
            r["format"] = EXT_FORMAT.get(str(r.get("ext", "")).lower())
            if r["format"]: r["format_from"] = "file name (not counted yet)"
        if r.get("pages") is None and r["format"] and os.path.exists(result_path(county, r)):   # read whole, its count since lost
            with gzip.open(result_path(county, r), "rt") as fh:
                r["pages"] = sum(1 for _ in fh)
            r["counted_at_processing"] = True; r.pop("page_error", None)
    return rows


def known_hashes(county: str) -> dict:
    """img_hash -> page_id for every page already read (not itself a duplicate)."""
    out = {}
    base = out_dir(county)
    for root, _, files in os.walk(base):
        for f in files:
            if f.endswith(".jsonl.gz"):
                with gzip.open(os.path.join(root, f), "rt") as fh:
                    for line in fh:
                        r = json.loads(line)
                        if r.get("img_hash") and r.get("status") not in ("duplicate", "failed"):
                            out.setdefault(r["img_hash"], r["page_id"])
    return out


def in_shard(source_id: str, shard: tuple[int, int] | None) -> bool:
    """Several readers on one machine split the queue: reader k of n takes the files whose id falls to it."""
    import zlib
    return shard is None or zlib.crc32(source_id.encode()) % shard[1] == shard[0]


def queue(county: str, only: list[str] | None = None, shard: tuple[int, int] | None = None) -> list[dict]:
    man = manifest(county)
    # a file whose pages the manifest has not counted yet is counted when it is downloaded to be read
    rows = [r for r in man if r.get("format") in ("pdf", "tiff", "jpeg", "png") and not str(r.get("page_error", "")).startswith("deferred")]
    # the small per-page TIFFs wait until every PDF of their series is read, so that where a TIFF repeats a PDF page
    # the PDF's reading is the one kept and the TIFF page is recorded as its duplicate
    waiting = {r["series"] for r in man if r.get("format") == "pdf" and not os.path.exists(result_path(county, r))}
    rows += [{**r, "format": "tiff"} for r in man
             if r.get("pages") is None and str(r.get("page_error", "")).startswith("deferred") and r["series"] not in waiting]
    if only:
        rows = [r for r in rows if r["path"] in only]
    rank = {s: i for i, s in enumerate(SERIES_ORDER)}
    started = {f.split(".")[0] for f in os.listdir(work_dir()) if f.endswith(".partial.jsonl")} if os.path.isdir(work_dir()) else set()
    first = priority(county)
    # files on the priority list first (a property being researched), in its order; then files begun; then the series
    rows.sort(key=lambda r: (first.get(r["source_id"], len(first)), r["source_id"] not in started, rank.get(r["series"], 99), r["format"] != "pdf", r["path"]))
    return [r for r in rows if not os.path.exists(result_path(county, r)) and in_shard(r["source_id"], shard)]


def priority(county: str) -> dict:
    """source_id -> place, from data/records/<county>/manifest/priority.txt (one source id a line, # for notes): the
    volumes a property being researched needs, read before the rest of the queue by every machine."""
    p = os.path.join(ROOT, "data", "records", county.lower(), "manifest", "priority.txt")
    if not os.path.exists(p):
        return {}
    ids = [ln.split("#")[0].strip() for ln in open(p)]
    return {sid: i for i, sid in enumerate(x for x in ids if x)}


def counted_path(county: str) -> str:
    """Page counts read at processing (the deferred small TIFFs), merged into the manifest summary."""
    return os.path.join(ROOT, "data", "records", county.lower(), "manifest", "counted_at_processing.jsonl")


def mark_fetched(local: str) -> None:
    """A file this reader downloads (in its turn or ahead of it) is marked <file>.fetched before the download starts, so
    that it is deleted once read even by a later run (a reading cut off at a round's end, a copy fetched ahead), while
    a copy that was here before any reader stays in place."""
    os.makedirs(os.path.dirname(local), exist_ok=True)
    if not os.path.exists(local):
        open(local + ".fetched", "w").close()


def free_gb(path: str) -> float:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e9


def process_file(county: str, rec: dict, drive, workers: int, known, keep: bool, deadline: float) -> str:
    """known is the HashStore (or a dict, in tests)."""
    os.makedirs(work_dir(), exist_ok=True)
    dest = result_path(county, rec)
    if rec.get("dup_of"):
        canon = next((r for r in manifest(county) if r["source_id"] == rec["dup_of"]), None)
        if canon and os.path.exists(result_path(county, canon)):
            with gzip.open(result_path(county, canon), "rt") as fh:
                n_canon = sum(1 for _ in fh)                                # the same bytes: the same pages
            lines = [{"page_id": f"{rec['source_id']}#p{n}", "pos": n, "status": "duplicate", "duplicate_of": f"{canon['source_id']}#p{n}",
                      "pipeline": PIPELINE, "why": "the same file (size and drive checksum) as " + canon["path"]} for n in range(1, n_canon + 1)]
            if rec.get("pages") is None:
                with open(counted_path(county), "a") as cf:
                    cf.write(json.dumps({"source_id": rec["source_id"], "pages": n_canon, "format": rec["format"], "counted": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                         "how": "the same file as " + canon["source_id"]}) + "\n")
            write_result(dest, lines); return "duplicate file"
    need = (rec["bytes"] or 0) / 1e9 + 1.5
    if free_gb(work_dir()) < need:
        raise SystemExit(f"stopping: {free_gb(work_dir()):.1f} GB free, {need:.1f} GB needed for {rec['path']}")
    local = os.path.join(drive.raw, rec["path"])
    mark_fetched(local)
    pinned = not os.path.exists(local + ".fetched")                 # a copy that was here before any reader is left in place
    node = {"id": rec["drive_id"], "size": rec["bytes"]}
    local = drive.download(node, rec["path"])
    partial = os.path.join(work_dir(), rec["source_id"] + ".partial.jsonl")
    done = {}
    if os.path.exists(partial):
        for line in open(partial):
            try:
                r = json.loads(line); done[r["pos"]] = r
            except json.JSONDecodeError:
                pass                                                 # a torn last line from an interruption: that page is read again
    fmt = rec["format"]
    if rec.get("pages") is None:                                    # not counted by the manifest: counted now, from the downloaded copy, and kept
        if fmt == "pdf":
            info = subprocess.run(["pdfinfo", local], capture_output=True, text=True, timeout=300).stdout
            m = re.search(r"^Pages:\s+(\d+)", info, re.M); rec["pages"] = int(m.group(1)) if m else None; how = "pdfinfo on the downloaded file"
        elif fmt == "tiff":
            from lgs_manifest import tiff_pages
            with open(local, "rb") as tf:
                rec["pages"] = tiff_pages(tf)["pages"]
            how = "image directories in the downloaded file"
        else:
            rec["pages"] = 1; how = "a single image"
        if not rec["pages"]:
            raise RuntimeError(f"no pages readable in {rec['path']}")
        with open(counted_path(county), "a") as cf:
            cf.write(json.dumps({"source_id": rec["source_id"], "pages": rec["pages"], "format": fmt, "counted": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                 "how": how}) + "\n")
    imgs = pdf_image_list(local) if fmt == "pdf" else {}
    todo = [n for n in range(1, rec["pages"] + 1) if n not in done or done[n].get("status") == "failed" and done[n].get("tries", 1) < 3]
    with open(partial, "a") as fh, ProcessPoolExecutor(max_workers=workers) as ex:
        args = [(local, fmt, n, imgs.get(n), f"{rec['source_id']}#p{n}") for n in todo]
        for r in ex.map(process_page, args, chunksize=1):
            if r["status"] == "failed":
                r["tries"] = done.get(r["pos"], {}).get("tries", 0) + 1
            h = r.get("img_hash")
            if h and r["status"] not in ("duplicate", "failed"):
                prior = known.get(h)
                if prior and prior != r["page_id"]:                       # the same scan read twice in one run (in parallel): keep the first reading
                    r = {k: r[k] for k in ("page_id", "pos", "pipeline", "processed", "img_hash", "w", "h", "dpi", "mode", "image_from", "ms") if k in r}
                    r.update({"status": "duplicate", "duplicate_of": prior})
                elif hasattr(known, "add"):
                    known.add(h, r["page_id"])
                else:
                    known[h] = r["page_id"]
            done[r["pos"]] = r
            fh.write(json.dumps(r) + "\n"); fh.flush()
            if time.time() > deadline:
                break
    if len(done) < rec["pages"] or any(done[n]["status"] == "failed" and done[n].get("tries", 1) < 3 for n in done):
        return f"{len(done)}/{rec['pages']} pages, continuing next run"
    write_result(dest, [done[n] for n in sorted(done)])
    os.remove(partial)
    if not keep and not pinned:
        os.remove(local); os.remove(local + ".fetched")
    return "done"


def write_result(dest: str, lines: list[dict]) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".tmp"
    with gzip.open(tmp, "wt") as fh:
        for r in lines:
            if r.get("lines") and "text" in r:
                r = {k: v for k, v in r.items() if k != "text"}           # the text is the lines joined: stored once
            fh.write(json.dumps(r, separators=(",", ":")) + "\n")
    os.replace(tmp, dest)


def status(county: str) -> dict:
    files = manifest(county); by = collections.defaultdict(collections.Counter)
    for rec in files:
        s = by[rec["series"]]
        s["files"] += 1
        if rec.get("format") not in ("pdf", "tiff", "jpeg", "png"):
            s["files_not_paged"] += 1; continue
        if rec.get("pages") is None:
            s["paged_files_unknown_count"] += 1; continue
        s["page_occurrences"] += rec["pages"]
        p = result_path(county, rec)
        if os.path.exists(p):
            s["files_done"] += 1
            with gzip.open(p, "rt") as fh:
                for line in fh:
                    s["pages " + json.loads(line)["status"]] += 1
        else:
            part = os.path.join(work_dir(), rec["source_id"] + ".partial.jsonl")
            n = sum(1 for _ in open(part)) if os.path.exists(part) else 0
            s["pages in progress"] += n; s["pages awaiting"] += rec["pages"] - n
    tot = collections.Counter()
    for v in by.values(): tot.update(v)
    return {"pipeline": PIPELINE, "built": time.strftime("%Y-%m-%d %H:%M"), "by_series": {k: dict(v) for k, v in sorted(by.items())}, "total": dict(tot)}


def reread(county: str, drive, statuses: tuple = ("partial",), limit: int = 500, workers: int = 4) -> dict:
    """Read again, with the current pipeline, pages an older pipeline left in the given states: each page is
    taken out of its volume on the share by byte range (no whole-volume download), read, and its record
    replaced in the result file; the reading it replaces is kept on it as "supersedes"."""
    from lgs_drive import API
    from lgs_manifest import RemoteFile
    from lgs_pageimg import PagePDF
    man = {r["source_id"]: r for r in manifest(county)}
    drive_id = drive.root()["parentReference"]["driveId"]
    todo = []
    for root, _, files in os.walk(out_dir(county)):
        for f in sorted(files):
            if f.endswith(".jsonl.gz"):
                path = os.path.join(root, f)
                with gzip.open(path, "rt") as fh:
                    for line in fh:
                        r = json.loads(line)
                        if r.get("status") in statuses and r.get("pipeline") != PIPELINE and man.get(f.split(".")[0], {}).get("format") == "pdf":
                            todo.append((path, r))
    todo = todo[:limit]; done: dict = collections.defaultdict(dict); tally = collections.Counter()
    work = os.path.join(work_dir(), "reread"); os.makedirs(work, exist_ok=True)
    jobs = []
    for path, r in todo:
        sid, n = r["page_id"].split("#p"); rec = man[sid]
        url = lambda rec=rec: drive._get(f"{API}/drives/{drive_id}/items/{rec['drive_id']}")["@content.downloadUrl"]
        one = os.path.join(work, f"{sid}_{n}.pdf")
        try:
            open(one, "wb").write(PagePDF(RemoteFile(url, rec["bytes"])).one_page_pdf(int(n)))
        except Exception as e:                                                    # noqa: BLE001 - left as it was
            tally["could not be taken out of its volume"] += 1; print(r["page_id"], type(e).__name__, e, flush=True); continue
        jobs.append((path, r, one))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        outs = ex.map(process_page, [(one, "pdf", 1, pdf_image_list(one).get(1), r["page_id"]) for _, r, one in jobs], chunksize=1)
        for (path, r, one), new in zip(jobs, outs):
            os.remove(one)
            new["pos"] = r["pos"]
            if r.get("printed_label") and not new.get("printed_label"):
                new["printed_label"] = r["printed_label"]
            new["supersedes"] = {k: r.get(k) for k in ("pipeline", "processed", "status", "words", "mean_conf")}
            done[path][r["page_id"]] = new
            tally[f"{r['status']} -> {new['status']}"] += 1
    for path, repl in done.items():
        with gzip.open(path, "rt") as fh:
            rows = [json.loads(l) for l in fh]
        write_result(path, [repl.get(x["page_id"], x) for x in rows])
    return dict(tally)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--link", default=os.environ.get("ACRE_LGS_LINK"))
    ap.add_argument("--run", action="store_true"); ap.add_argument("--status", action="store_true")
    ap.add_argument("--only", action="append"); ap.add_argument("--series", action="append")
    ap.add_argument("--workers", type=int, default=4); ap.add_argument("--hours", type=float, default=1.8)
    ap.add_argument("--keep", action="store_true", help="keep the cached source copies after reading")
    ap.add_argument("--max-files", type=int)
    ap.add_argument("--reread", type=int, metavar="N", help="read again up to N partial pages an older pipeline left")
    ap.add_argument("--shard", help="k/n: this reader takes its share of the queue, so n readers can run on one machine")
    ap.add_argument("--prefetch", action="store_true", help="download the next file while this one is read")
    ap.add_argument("--ids", help="a file of source ids, one a line: read only these (the files this machine claimed, lgs_claims.py)")
    a = ap.parse_args()
    if a.status:
        s = status(a.county); os.makedirs(out_dir(a.county), exist_ok=True)
        json.dump(s, open(os.path.join(out_dir(a.county), "_status.json"), "w"), indent=1); print(json.dumps(s["total"], indent=1)); return
    if a.reread:
        from lgs_drive import Drive
        print(json.dumps(reread(a.county, Drive(a.link, a.county), limit=a.reread, workers=a.workers), indent=1)); return
    if not a.run:
        ap.error("--run, --status or --reread")
    from lgs_drive import Drive
    drive = Drive(a.link, a.county)
    shard = tuple(int(x) for x in a.shard.split("/")) if a.shard else None
    q = queue(a.county, a.only, shard)                                    # type: ignore[arg-type]
    if a.series:
        q = [r for r in q if r["series"] in a.series]
    if a.ids:
        mine = set(open(a.ids).read().split())
        q = [r for r in q if r["source_id"] in mine]
    if a.max_files:
        q = q[:a.max_files]
    deadline = time.time() + a.hours * 3600
    known = HashStore(a.county)
    log_path = os.path.join(out_dir(a.county), "_runs.jsonl"); os.makedirs(out_dir(a.county), exist_ok=True)
    print(f"{len(q):,} files queued{f' (reader {a.shard})' if shard else ''}; {len(known):,} page images already read; engine {engine()}", flush=True)
    import threading
    ahead: threading.Thread | None = None
    def fetch(r: dict) -> None:                                           # the next file downloads while this one is read
        try:
            if r.get("dup_of") or free_gb(work_dir()) < (r["bytes"] or 0) / 1e9 + 3:
                return
            mark_fetched(os.path.join(drive.raw, r["path"]))
            drive.download({"id": r["drive_id"], "size": r["bytes"]}, r["path"])
        except Exception:                                                  # noqa: BLE001 - it is fetched again in its turn
            pass
    for i, rec in enumerate(q):
        if time.time() > deadline:
            break
        if ahead is not None:
            ahead.join()
        if a.prefetch and i + 1 < len(q):
            ahead = threading.Thread(target=fetch, args=(q[i + 1],), daemon=True); ahead.start()
        t0 = time.time()
        try:
            res = process_file(a.county, rec, drive, a.workers, known, a.keep, deadline)
        except SystemExit:
            raise
        except Exception as e:                                                    # noqa: BLE001 - the file stays queued
            res = f"error: {type(e).__name__}: {str(e)[:200]}"
        entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "path": rec["path"], "source_id": rec["source_id"], "pages": rec["pages"],
                 "result": res, "seconds": round(time.time() - t0), "pipeline": PIPELINE, "engine": engine(), "workers": a.workers}
        with open(log_path, "a") as fh:
            fh.write(json.dumps(entry) + "\n")
        print(json.dumps(entry), flush=True)


if __name__ == "__main__":
    main()
