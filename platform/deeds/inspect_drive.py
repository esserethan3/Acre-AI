"""First look at a county clerk's bulk-records drive: what is on it, and a small sample pack.

    py inspect_drive.py Martin E:\                     (Windows: the stick is drive E:)
    python3 inspect_drive.py Martin /media/drive        (Mac / Linux)

Read-only: nothing on the drive is opened for writing, renamed or moved. It writes three files
to a report folder (default: Desktop\\<county>_drive_report):

    <county>_drive_report.txt   what is on the drive, in plain words
    <county>_drive_report.json  the same, for the import and the index reader
    <county>_sample_pack.zip    the report, the first rows of every index-type file and a dozen
                                sample images spread across the years, kept under 20 MB so it
                                can be emailed or uploaded

The sample pack is what the index reader is built from, so a county's reader can be written
the day its drive arrives without the drive leaving the office. Standard library only: a
plain Python install runs it, nothing to pip-install.

Page counts are read from the image files themselves (TIFF page directories, PDF page
objects). By default a random sample of images is counted and the total is estimated from it,
so a large stick is not read end to end; --all-pages counts every image.
"""
import argparse
import csv
import io
import json
import os
import random
import re
import struct
import sys
import time
import zipfile
from xml.etree import ElementTree

IMAGE_EXT = {".tif", ".tiff", ".pdf", ".jpg", ".jpeg", ".png"}
INDEX_EXT = {".csv", ".txt", ".tsv", ".xls", ".xlsx", ".dbf", ".mdb", ".accdb", ".xml", ".json", ".dat", ".asc", ".prn"}
SOFTWARE_EXT = {".exe", ".msi", ".dll", ".jar", ".bat", ".cmd"}
SKIP_NAMES = {"System Volume Information", "$RECYCLE.BIN", ".Spotlight-V100", ".Trashes", ".fseventsd", "Thumbs.db", ".DS_Store", "desktop.ini"}
YEAR_RE = re.compile(r"(?<!\d)(1[789]\d\d|20[0-4]\d)(?!\d)")
PACK_LIMIT = 20 * 1024 * 1024
SAMPLE_IMAGES = 12
IMAGE_MAX = 2 * 1024 * 1024
PREVIEW_ROWS = 200
PAGE_SAMPLE = 2000


def slug(county):
    c = county.strip()
    if not c or not re.fullmatch(r"[A-Za-z][A-Za-z '\-]*", c):
        raise SystemExit(f"not a county name: {county!r}")
    return re.sub(r"[ '\-]+", "_", c).lower()


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n} B" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024


# ---------------------------------------------------------------- walking the drive

def walk(src):
    """Every file under src as (relative path, size, mtime); unreadable folders are listed, not fatal."""
    files, errors = [], []

    def onerror(e):
        errors.append(f"{getattr(e, 'filename', '?')}: {e.strerror if hasattr(e, 'strerror') else e}")

    for dirpath, dirnames, filenames in os.walk(src, onerror=onerror):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_NAMES)
        for f in sorted(filenames):
            if f in SKIP_NAMES:
                continue
            p = os.path.join(dirpath, f)
            try:
                if os.path.islink(p):
                    continue
                st = os.stat(p)
            except OSError as e:
                errors.append(f"{os.path.relpath(p, src)}: {e.strerror}")
                continue
            files.append((os.path.relpath(p, src), st.st_size, int(st.st_mtime)))
    return files, errors


def year_of(rel):
    m = YEAR_RE.search(rel.replace("\\", "/"))
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- page counts

def tiff_pages(path):
    """Pages in a TIFF: follow the chain of image directories (classic and BigTIFF)."""
    with open(path, "rb") as fh:
        head = fh.read(16)
        if head[:2] == b"II":
            e = "<"
        elif head[:2] == b"MM":
            e = ">"
        else:
            raise ValueError("not a TIFF")
        magic = struct.unpack(e + "H", head[2:4])[0]
        if magic == 42:
            off, cnt_fmt, ent, nxt_fmt = struct.unpack(e + "I", head[4:8])[0], "H", 12, "I"
        elif magic == 43:
            off, cnt_fmt, ent, nxt_fmt = struct.unpack(e + "Q", head[8:16])[0], "Q", 20, "Q"
        else:
            raise ValueError("not a TIFF")
        seen, pages = set(), 0
        cs, ns = struct.calcsize(cnt_fmt), struct.calcsize(nxt_fmt)
        while off and off not in seen and pages < 100000:
            seen.add(off)
            fh.seek(off)
            b = fh.read(cs)
            if len(b) < cs:
                raise ValueError("TIFF directory runs past the end of the file")
            n = struct.unpack(e + cnt_fmt, b)[0]
            fh.seek(off + cs + n * ent)
            b = fh.read(ns)
            pages += 1
            if len(b) < ns:
                break
            off = struct.unpack(e + nxt_fmt, b)[0]
        if not pages:
            raise ValueError("TIFF with no pages")
        return pages


PDF_PAGE = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")
PDF_COUNT = re.compile(rb"/Count\s+(\d+)")


def pdf_pages(path):
    """Pages in a PDF: page objects counted, or the page tree's /Count when they are compressed."""
    pages, count, tail = 0, 0, b""
    with open(path, "rb") as fh:
        if not fh.read(5).startswith(b"%PDF"):
            raise ValueError("not a PDF")
        fh.seek(0)
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            buf = tail + chunk
            pages += len(PDF_PAGE.findall(buf)) - len(PDF_PAGE.findall(tail))
            for m in PDF_COUNT.finditer(buf):
                count = max(count, int(m.group(1)))
            tail = buf[-64:]
    return pages or count or 1


def page_count(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".tif", ".tiff"):
        return tiff_pages(path)
    if ext == ".pdf":
        return pdf_pages(path)
    with open(path, "rb") as fh:
        if not fh.read(4):
            raise ValueError("empty image")
    return 1


# ---------------------------------------------------------------- index previews

def decode(b):
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return b.decode(enc), enc
        except UnicodeDecodeError:
            pass
    return b.decode("latin-1"), "latin-1"


def preview_text(path):
    with open(path, "rb") as fh:
        raw = fh.read(256 * 1024)
    text, enc = decode(raw)
    lines = text.splitlines()[:PREVIEW_ROWS]
    out = {"kind": "text", "encoding": enc, "rows": lines}
    sample = "\n".join(lines[:50])
    try:
        d = csv.Sniffer().sniff(sample, delimiters=",|\t;~")
        out["delimiter"] = {"\t": "TAB"}.get(d.delimiter, d.delimiter)
        first = next(csv.reader([lines[0]], d)) if lines else []
        out["columns"] = len(first)
        out["header"] = first if csv.Sniffer().has_header(sample) else None
    except (csv.Error, StopIteration):
        # rows with a varying number of fields (a legal-description table, say) defeat the
        # sniffer: take a delimiter that appears on nearly every line
        body = [l for l in lines[:100] if l.strip()]
        best = max(",|\t;~", key=lambda c: sum(c in l for l in body)) if body else None
        if best and sum(best in l for l in body) >= 0.9 * len(body):
            out["delimiter"] = {"\t": "TAB"}.get(best, best)
            out["columns"] = max(len(next(csv.reader([l], delimiter=best))) for l in body)
            out["header"] = None
        else:
            widths = {len(l) for l in lines[1:40] if l.strip()}
            out["delimiter"] = None
            out["fixed_width"] = len(widths) == 1 and bool(widths)
            out["line_length"] = sorted(widths)[:5]
    return out


def preview_dbf(path):
    """dBASE table: field names and the first records (FoxPro/Clipper exports are common)."""
    with open(path, "rb") as fh:
        h = fh.read(32)
        nrec, hlen, rlen = struct.unpack("<IHH", h[4:12])
        fields = []
        while True:
            d = fh.read(32)
            if not d or d[0] == 0x0D:
                break
            name = d[:11].split(b"\x00")[0].decode("latin-1")
            fields.append((name, chr(d[11]), d[16]))
        fh.seek(hlen)
        rows = []
        for _ in range(min(nrec, PREVIEW_ROWS)):
            r = fh.read(rlen)
            if len(r) < rlen:
                break
            pos, vals = 1, []
            for _, _, ln in fields:
                vals.append(decode(r[pos:pos + ln])[0].strip())
                pos += ln
            rows.append(vals)
    return {"kind": "dbf", "records": nrec, "header": [f[0] for f in fields],
            "field_types": {f[0]: f"{f[1]}{f[2]}" for f in fields}, "rows": rows}


def preview_xlsx(path):
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        sheets = sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
        root = ElementTree.fromstring(z.read(sheets[0]))
        rows = []
        for row in root.iter("{%s}row" % ns["m"]):
            vals = []
            for c in row.findall("m:c", ns):
                v = c.find("m:v", ns)
                t = c.find("m:is/m:t", ns)
                val = v.text if v is not None else (t.text if t is not None else "")
                if c.get("t") == "s" and val:
                    val = shared[int(val)]
                vals.append(val or "")
            rows.append(vals)
            if len(rows) >= PREVIEW_ROWS:
                break
    return {"kind": "xlsx", "sheets": len(sheets), "header": rows[0] if rows else None, "rows": rows}


def preview_index(path):
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".dbf":
            return preview_dbf(path)
        if ext == ".xlsx":
            return preview_xlsx(path)
        if ext in (".mdb", ".accdb"):
            return {"kind": "access", "note": "Microsoft Access database: open it in Access (or ask the "
                    "county for a CSV export); the sample pack carries the file itself if it is small."}
        if ext == ".xls":
            return {"kind": "xls", "note": "old Excel format: open in Excel and Save As CSV, or send the file."}
        return preview_text(path)
    except Exception as e:      # a damaged or odd file is reported, never fatal
        return {"kind": "unreadable", "error": f"{type(e).__name__}: {e}"}


# ---------------------------------------------------------------- the report

def classify(rel):
    ext = os.path.splitext(rel)[1].lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in INDEX_EXT:
        return "index"
    if ext in SOFTWARE_EXT or os.path.basename(rel).lower() == "autorun.inf":
        return "software"
    return "other"


def inspect(county, src, all_pages=False, seed=7, log=print):
    if not os.path.isdir(src):
        raise SystemExit(f"no drive at {src} (on Windows, give the letter like E:\\)")
    t0 = time.time()
    log(f"reading the file list on {src} (nothing is written to it) ...")
    files, errors = walk(src)
    if not files:
        raise SystemExit(f"nothing on {src}")
    total = sum(s for _, s, _ in files)
    log(f"  {len(files):,} files, {human(total)}")

    by_ext, by_top, kinds = {}, {}, {"image": [], "index": [], "software": [], "other": []}
    for rel, size, mtime in files:
        ext = os.path.splitext(rel)[1].lower() or "(none)"
        e = by_ext.setdefault(ext, [0, 0]); e[0] += 1; e[1] += size
        top = rel.replace("\\", "/").split("/")[0] if ("/" in rel or "\\" in rel) else "(top level)"
        t = by_top.setdefault(top, [0, 0]); t[0] += 1; t[1] += size
        kinds[classify(rel)].append((rel, size, mtime))

    images = kinds["image"]
    years = {}
    for rel, size, _ in images:
        y = year_of(rel)
        k = f"{y // 10 * 10}s" if y else "no year in path"
        b = years.setdefault(k, [0, 0]); b[0] += 1; b[1] += size

    rng = random.Random(seed)
    counted = images if all_pages or len(images) <= PAGE_SAMPLE else rng.sample(images, PAGE_SAMPLE)
    log(f"counting pages in {len(counted):,} of {len(images):,} images ...")
    pages, bad, empty = 0, [], []
    for i, (rel, size, _) in enumerate(counted):
        if size == 0:
            empty.append(rel)
            continue
        try:
            pages += page_count(os.path.join(src, rel))
        except Exception as e:
            bad.append(f"{rel}: {e}")
        if i and i % 500 == 0:
            log(f"  {i:,} counted")
    ok = len(counted) - len(bad) - len(empty)
    per_image = pages / ok if ok else 0
    est_pages = round(per_image * len(images)) if counted is not images else pages
    zero = [rel for rel, size, _ in files if size == 0]

    indexes = sorted(kinds["index"], key=lambda f: -f[1])
    log(f"reading the first rows of {len(indexes):,} index-type files ...")
    previews = {rel: dict(preview_index(os.path.join(src, rel)), bytes=size) for rel, size, _ in indexes[:40]}

    dated = [y for y in (year_of(r) for r, _, _ in images) if y]
    report = {
        "county": county, "source": os.path.abspath(src), "inspected": time.strftime("%Y-%m-%d %H:%M"),
        "files": len(files), "bytes": total,
        "by_extension": {k: {"files": v[0], "bytes": v[1]} for k, v in sorted(by_ext.items(), key=lambda kv: -kv[1][1])},
        "top_folders": {k: {"files": v[0], "bytes": v[1]} for k, v in sorted(by_top.items(), key=lambda kv: -kv[1][1])},
        "images": {"files": len(images), "bytes": sum(s for _, s, _ in images),
                   "pages_counted_in": len(counted), "pages": est_pages, "pages_estimated": counted is not images,
                   "pages_per_image": round(per_image, 2), "years_in_paths": [min(dated), max(dated)] if dated else None,
                   "by_decade": {k: {"files": v[0], "bytes": v[1]} for k, v in sorted(years.items())}},
        "index_files": [{"path": r, "bytes": s} for r, s, _ in indexes[:200]],
        "index_previews": previews,
        "software": [r for r, _, _ in kinds["software"]][:50],
        "problems": {"unreadable_images": bad[:200], "empty_files": zero[:200], "unreadable_folders": errors[:200]},
        "seconds": round(time.time() - t0, 1),
    }
    return report, images


def report_text(r):
    im = r["images"]
    L = [f"{r['county']} County drive report ({r['inspected']})", f"source: {r['source']}", "",
         f"{r['files']:,} files, {human(r['bytes'])}", ""]
    L.append("IMAGES")
    est = "about " if im["pages_estimated"] else ""
    L.append(f"  {im['files']:,} image files, {human(im['bytes'])}, {est}{im['pages']:,} pages "
             f"({im['pages_per_image']} per file; counted in {im['pages_counted_in']:,} files)")
    if im["years_in_paths"]:
        L.append(f"  years named in folder/file names: {im['years_in_paths'][0]} to {im['years_in_paths'][1]}")
    for k, v in im["by_decade"].items():
        L.append(f"    {k:>16}: {v['files']:>9,} files  {human(v['bytes'])}")
    L += ["", "INDEX-TYPE FILES (largest first)"]
    if not r["index_files"]:
        L.append("  none found: the index may be inside a database or viewer program; check SOFTWARE below")
    for f in r["index_files"][:25]:
        p = r["index_previews"].get(f["path"], {})
        desc = p.get("kind", "")
        if p.get("kind") == "text":
            desc = (f"text, {p.get('encoding')}, " + (f"delimiter '{p['delimiter']}', {p.get('columns')} columns"
                    if p.get("delimiter") else ("fixed-width" if p.get("fixed_width") else "no clear delimiter")))
        elif p.get("kind") == "dbf":
            desc = f"dBASE table, {p['records']:,} records, {len(p['header'])} fields"
        elif p.get("kind") == "xlsx":
            desc = f"Excel, {p['sheets']} sheet(s)"
        elif p.get("note") or p.get("error"):
            desc = p.get("note") or p.get("error")
        L.append(f"  {f['path']}  ({human(f['bytes'])})  {desc}")
        if p.get("header"):
            L.append(f"      columns: {', '.join(str(h) for h in p['header'][:30])}")
    if r["software"]:
        L += ["", "SOFTWARE ON THE DRIVE (a bundled viewer usually means the index is in its own database)"]
        L += [f"  {s}" for s in r["software"][:15]]
    L += ["", "LARGEST FOLDERS"]
    for k, v in list(r["top_folders"].items())[:15]:
        L.append(f"  {k}: {v['files']:,} files, {human(v['bytes'])}")
    L += ["", "FILE TYPES"]
    for k, v in list(r["by_extension"].items())[:15]:
        L.append(f"  {k}: {v['files']:,} files, {human(v['bytes'])}")
    pr = r["problems"]
    L += ["", "PROBLEMS"]
    if not any(pr.values()):
        L.append("  none found")
    for label, key in (("unreadable images", "unreadable_images"), ("empty (0-byte) files", "empty_files"),
                       ("folders that could not be read", "unreadable_folders")):
        if pr[key]:
            L.append(f"  {len(pr[key])} {label}, e.g. {pr[key][0]}")
    return "\n".join(L) + "\n"


def sample_images(images, n=SAMPLE_IMAGES, seed=7):
    """A dozen images spread across the decades, each under 2 MB."""
    rng = random.Random(seed)
    buckets = {}
    for f in images:
        if 0 < f[1] <= IMAGE_MAX:
            y = year_of(f[0])
            buckets.setdefault(y // 10 if y else None, []).append(f)
    picks, keys = [], sorted(buckets, key=lambda k: (k is None, k or 0))
    while len(picks) < n and any(buckets.values()):
        for k in keys:
            if buckets[k] and len(picks) < n:
                picks.append(buckets[k].pop(rng.randrange(len(buckets[k]))))
    return picks


def write_pack(report, images, src, out_dir, log=print):
    os.makedirs(out_dir, exist_ok=True)
    s = slug(report["county"])
    txt = report_text(report)
    paths = {k: os.path.join(out_dir, f"{s}_{k}") for k in ("drive_report.txt", "drive_report.json", "sample_pack.zip")}
    with open(paths["drive_report.txt"], "w", encoding="utf-8") as fh:
        fh.write(txt)
    with open(paths["drive_report.json"], "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    used = 0
    with zipfile.ZipFile(paths["sample_pack.zip"], "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("drive_report.txt", txt)
        z.writestr("drive_report.json", json.dumps(report, indent=1))
        manifest = io.StringIO()
        w = csv.writer(manifest)
        w.writerow(["path", "bytes"])
        for f in report["index_files"]:
            w.writerow([f["path"], f["bytes"]])
        z.writestr("index_files.csv", manifest.getvalue())
        used = sum(i.compress_size for i in z.infolist())
        for f in report["index_files"][:40]:
            rel, size = f["path"], f["bytes"]
            arc = "index/" + rel.replace("\\", "/")
            p = os.path.join(src, rel)
            if size <= 3 * 1024 * 1024 and used + size < PACK_LIMIT * 0.6:
                z.write(p, arc)                          # small index files go in whole
            else:
                with open(p, "rb") as fh:                # big ones: the first 256 KB
                    z.writestr(arc + ".head", fh.read(256 * 1024))
            used = sum(i.compress_size for i in z.infolist())
        for rel, size, _ in sample_images(images):
            if used + size > PACK_LIMIT:
                break
            z.write(os.path.join(src, rel), "images/" + rel.replace("\\", "/"))
            used = sum(i.compress_size for i in z.infolist())
    log(f"sample pack: {paths['sample_pack.zip']} ({human(os.path.getsize(paths['sample_pack.zip']))})")
    return paths


def default_out(county):
    home = os.path.expanduser("~")
    for desk in (os.path.join(home, "OneDrive", "Desktop"), os.path.join(home, "Desktop")):
        if os.path.isdir(desk):
            return os.path.join(desk, f"{slug(county)}_drive_report")
    return os.path.join(home, f"{slug(county)}_drive_report")


def backup_hint(src, county):
    s = slug(county)
    if os.name == "nt":
        return (f'robocopy "{os.path.abspath(src).rstrip(chr(92))}\\" "D:\\county_drives\\{s}" /E /COPY:DAT /DCOPY:T /R:2 /W:2 '
                f'/LOG:"D:\\county_drives\\{s}_copy.log"   (change D: to the backup disk)')
    return f'rsync -a --info=progress2 "{os.path.abspath(src)}/" "/path/to/backup/{s}/"'


def drive_path(s, nt=os.name == "nt"):
    """'E', 'E:', 'E:\\' or 'E:"' (a quoted path ending in a backslash, as cmd passes it) -> 'E:\\'."""
    s = s.strip().strip('"')
    if nt and re.fullmatch(r"[A-Za-z]:?\\?", s):
        return s[0].upper() + ":\\"
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("county", help='county name, e.g. "Martin"')
    ap.add_argument("source", help=r"the drive, e.g. E:\ on Windows")
    ap.add_argument("--out", help="report folder (default: Desktop\\<county>_drive_report)")
    ap.add_argument("--all-pages", action="store_true", help="count pages in every image, not a sample")
    a = ap.parse_args(argv)
    slug(a.county)
    out = os.path.abspath(a.out or default_out(a.county))
    src = os.path.abspath(drive_path(a.source))
    if os.path.commonpath([out, src]) == src:
        raise SystemExit("the report folder must not be on the drive itself")
    report, images = inspect(a.county, src, all_pages=a.all_pages)
    paths = write_pack(report, images, src, out)
    print()
    print(report_text(report))
    print(f"report: {paths['drive_report.txt']}")
    print(f"send this file: {paths['sample_pack.zip']}")
    print()
    print("Back the drive up before anything else (thumb drives fail):")
    print("  " + backup_hint(src, a.county))
    return 0


if __name__ == "__main__":
    sys.exit(main())
