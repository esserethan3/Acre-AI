#!/usr/bin/env python3
"""
lgs_manifest — the manifest of everything a county's records vendor delivered: every file at any
depth of the shared folder, with its drive checksum, format, size and page count, read without
downloading the archive (the drive serves byte ranges, so a PDF's page tree and a TIFF's image
directories are read in place).
    export ACRE_LGS_LINK='<the share link>'
    python3 platform/etl/lgs_manifest.py --county Martin                 # list, then count pages of every file not yet counted
    python3 platform/etl/lgs_manifest.py --county Martin --summary       # the summary from the manifest as it stands
Writes data/records/<county>/manifest/files.jsonl (one line a supplied file; resumable: a file
already counted at the same size and checksum is not read again) and summary.json.

A file's source_id is a hash of its path in the delivery, so it stays put across runs; its pages are
<source_id>#p<n>, n the physical position in the file from 1 (never the page number printed on the
scan, which the transcription records separately). Files with the same size and drive checksum are
exact duplicates: each keeps its own line, with dup_of naming the first by path. Nothing is written
to the drive.
"""
from __future__ import annotations
import argparse, collections, hashlib, io, json, os, re, struct, sys, threading, time, urllib.error, urllib.request
from typing import BinaryIO
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lgs_drive import Drive  # noqa: E402

PAGED = {".pdf", ".tif", ".tiff", ".jpg", ".jpeg", ".png"}


def source_id(path: str) -> str:
    return "S" + hashlib.sha1(path.encode()).hexdigest()[:12]


class RemoteFile(io.RawIOBase):
    """A file on the drive read by byte range, in 64 KB blocks kept in memory, so a reader that
    seeks (pypdf, a TIFF walk) fetches only what it touches. The download address is the drive's
    pre-signed one; it is fetched again when it lapses."""
    BLOCK = 1 << 16

    def __init__(self, url_fn, size: int):
        self.url_fn, self.size, self.pos = url_fn, size, 0
        self.url = url_fn(); self.blocks: dict[int, bytes] = {}; self.requests = 0

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def _block(self, i: int) -> bytes:
        b = self.blocks.get(i)
        if b is None:
            lo = i * self.BLOCK; hi = min(self.size, lo + self.BLOCK) - 1
            for attempt in range(5):
                try:
                    with urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": f"bytes={lo}-{hi}"}), timeout=120) as h:
                        b = h.read()
                    break
                except urllib.error.HTTPError as e:
                    if e.code in (401, 403, 404, 410) and attempt < 4:
                        self.url = self.url_fn()               # the signed address lapsed
                    elif attempt == 4: raise
                    time.sleep(2 ** attempt)
                except Exception:
                    if attempt == 4: raise
                    time.sleep(2 ** attempt)
            self.requests += 1
            if len(self.blocks) > 256: self.blocks.clear()
            self.blocks[i] = b
        return b

    def read(self, n=-1):
        if n is None or n < 0: n = self.size - self.pos
        n = max(0, min(n, self.size - self.pos)); out = bytearray()
        while n > 0:
            i, off = divmod(self.pos, self.BLOCK)
            b = self._block(i)[off:off + n]
            if not b: break
            out += b; self.pos += len(b); n -= len(b)
        return bytes(out)

    def readinto(self, buf):
        b = self.read(len(buf)); buf[:len(b)] = b
        return len(b)


class _MiniPDF:
    """Just enough of a PDF reader to find the page tree's /Count by byte range: the last startxref,
    the cross-reference sections (tables or streams) back along /Prev, the catalog, the root /Pages
    node, objects inside object streams included. Scanned volumes run to 100 MB and more; this
    reads a few kilobytes of each."""
    def __init__(self, f: RemoteFile):
        import zlib
        self.f, self.zlib, self.xref = f, zlib, {}
        tail_at = max(0, f.size - 4096); f.seek(tail_at); tail = f.read(4096)
        i = tail.rfind(b"startxref")
        if i < 0: raise ValueError("no startxref")
        off = int(re.search(rb"startxref\s+(\d+)", tail[i:]).group(1))
        self.trailer, seen = {}, set()
        while off and off not in seen:
            seen.add(off); d = self._section(off)
            for k, v in d.items():
                self.trailer.setdefault(k, v)
            off = d.get("Prev")

    def _chunk(self, off: int, n: int = 8192) -> bytes:
        self.f.seek(off); return self.f.read(n)

    def _section(self, off: int) -> dict:
        head = self._chunk(off, 64)
        if head.lstrip().startswith(b"xref"):
            buf = self._chunk(off, 1 << 16); pos = buf.find(b"xref") + 4
            while True:
                m = re.compile(rb"\s*(\d+)\s+(\d+)\s*[\r\n]+").match(buf, pos)
                if not m: break
                start, cnt = int(m.group(1)), int(m.group(2)); pos = m.end()
                need = pos + cnt * 20 + 64
                while len(buf) < need and len(buf) < 50_000_000:
                    more = self._chunk(off + len(buf), max(1 << 16, need - len(buf)))
                    if not more: break                                     # the table runs to the end of the file
                    buf += more
                for j in range(cnt):
                    e = buf[pos + j * 20: pos + j * 20 + 20]
                    if e[17:18] == b"n": self.xref.setdefault(start + j, ("1", int(e[:10])))
                pos += cnt * 20
            t = buf.find(b"trailer", pos)
            return self._dict(buf[t + 7:t + 4096]) if t >= 0 else {}
        obj = self._raw_object_at(off)
        d = self._dict(obj); data = self._stream(obj, d)
        w = d["W"]; idx = d.get("Index") or [0, d["Size"]]; step = sum(w); pos = 0
        for a in range(0, len(idx), 2):
            for num in range(idx[a], idx[a] + idx[a + 1]):
                row = data[pos:pos + step]; pos += step; vals, q = [], 0
                for wi in w:
                    vals.append(int.from_bytes(row[q:q + wi], "big") if wi else 1); q += wi
                if vals[0] == 1: self.xref.setdefault(num, ("1", vals[1]))
                elif vals[0] == 2: self.xref.setdefault(num, ("2", vals[1], vals[2]))
        return d

    def _raw_object_at(self, off: int) -> bytes:
        buf = self._chunk(off, 1 << 16)
        m = re.search(rb"/Length\s+(\d+)(?!\s+\d+\s+R)", buf)
        if m and b"stream" in buf:
            st = buf.find(b"stream", buf.find(b">>")) + 6
            need = st + int(m.group(1)) + 32
            if need > len(buf): buf = self._chunk(off, need)
        return buf

    @staticmethod
    def _own_dict(b: bytes) -> bytes:
        """The object's own dictionary, << to its matching >>: what follows belongs to other objects."""
        i = b.find(b"<<")
        if i < 0: return b""
        depth, j = 0, i
        while j < len(b) - 1:
            if b[j:j + 2] == b"<<": depth += 1; j += 2; continue
            if b[j:j + 2] == b">>":
                depth -= 1; j += 2
                if depth == 0: return b[i:j]
                continue
            j += 1
        return b[i:]

    def _dict(self, b: bytes) -> dict:
        out = {}
        s = self._own_dict(b)
        for k in ("Root", "Pages", "Info"):
            m = re.search(rb"/" + k.encode() + rb"\s+(\d+)\s+\d+\s+R", s)
            if m: out[k] = int(m.group(1))
        for k in ("Prev", "Size", "Count", "N", "First", "Length"):
            m = re.search(rb"/" + k.encode() + rb"\s+(\d+)(?!\s+\d+\s+R)", s)
            if m: out[k] = int(m.group(1))
        m = re.search(rb"/W\s*\[\s*([\d\s]+)\]", s)
        if m: out["W"] = [int(x) for x in m.group(1).split()]
        m = re.search(rb"/Index\s*\[\s*([\d\s]+)\]", s)
        if m: out["Index"] = [int(x) for x in m.group(1).split()]
        m = re.search(rb"/Columns\s+(\d+)", s); out["Columns"] = int(m.group(1)) if m else None
        m = re.search(rb"/Predictor\s+(\d+)", s); out["Predictor"] = int(m.group(1)) if m else None
        out["Flate"] = b"FlateDecode" in s
        out["Type"] = (re.search(rb"/Type\s*/(\w+)", s) or [None, b""])[1].decode() if re.search(rb"/Type\s*/(\w+)", s) else ""
        return out

    def _stream(self, raw: bytes, d: dict) -> bytes:
        st = raw.find(b"stream", raw.find(b">>")) + 6
        if raw[st:st + 2] == b"\r\n": st += 2
        elif raw[st:st + 1] in (b"\n", b"\r"): st += 1
        data = raw[st:st + d.get("Length", 0)]
        if d.get("Flate"): data = self.zlib.decompress(data)
        cols = d.get("Columns")
        if d.get("Predictor") and d["Predictor"] >= 10 and cols:
            out, prev, row = bytearray(), bytearray(cols), cols + 1
            for i in range(0, len(data), row):
                ft, line = data[i], bytearray(data[i + 1:i + row])
                if ft == 2:
                    for j in range(len(line)): line[j] = (line[j] + prev[j]) & 255
                elif ft == 1:
                    for j in range(1, len(line)): line[j] = (line[j] + line[j - 1]) & 255
                out += line; prev = line
            data = bytes(out)
        return data

    def obj(self, num: int) -> bytes:
        e = self.xref.get(num)
        if e is None: raise KeyError(f"object {num} not in the cross-reference")
        if e[0] == "1":
            return self._raw_object_at(e[1])
        st_raw = self.obj(e[1]); d = self._dict(st_raw); data = self._stream(st_raw, d)
        pairs = [int(x) for x in data[:d["First"]].split()]
        offs = dict(zip(pairs[0::2], pairs[1::2]))
        nums = sorted(offs.values()); o = offs[num]
        nxt = next((x for x in nums if x > o), len(data) - d["First"])
        return data[d["First"] + o: d["First"] + nxt]

    def count(self) -> int:
        cat = self._dict(self.obj(self.trailer["Root"]))
        return self._dict(self.obj(cat["Pages"]))["Count"]


def pdf_pages(f: RemoteFile) -> dict:
    try:
        return {"pages": _MiniPDF(f).count(), "page_count_method": "page-tree count (cross-reference read by range)"}
    except Exception as e:                                                    # noqa: BLE001 - fall back to the full reader
        f.seek(0); fallback = f"{type(e).__name__}: {str(e)[:80]}"
    out = _pdf_pages_pypdf(f); out["mini_reader_error"] = fallback
    return out


def _pdf_pages_pypdf(f: RemoteFile) -> dict:
    import logging, pypdf
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    r = pypdf.PdfReader(f, strict=False)
    if r.is_encrypted:
        try:
            r.decrypt("")
        except Exception:
            return {"pages": None, "page_error": "encrypted"}
    info = {}
    try:
        meta = r.metadata or {}
        info = {k: str(meta.get(k))[:80] for k in ("/Producer", "/Creator", "/CreationDate") if meta.get(k)}
    except Exception:
        pass
    try:
        n = int(r.trailer["/Root"]["/Pages"]["/Count"])      # the page tree's own count: read without fetching every page object
        how = "page-tree count"
    except Exception:
        n = len(r.pages); how = "pages walked"
    return {"pages": n, "page_count_method": how, "pdf": info}


def tiff_pages(f: "RemoteFile | BinaryIO") -> dict:
    """The image directories of a TIFF, walked by range: one per page; the first one's size,
    compression and resolution kept."""
    head = f.read(16)
    if head[:2] not in (b"II", b"MM"):
        return {"pages": None, "page_error": "not a TIFF header"}
    e = "<" if head[:2] == b"II" else ">"
    magic = struct.unpack(e + "H", head[2:4])[0]
    big = magic == 43
    off = struct.unpack(e + "Q", head[8:16])[0] if big else struct.unpack(e + "I", head[4:8])[0]
    pages, first, seen = 0, {}, set()
    while off and off not in seen and pages < 100000:
        seen.add(off); f.seek(off)
        n = struct.unpack(e + ("Q" if big else "H"), f.read(8 if big else 2))[0]
        esz = 20 if big else 12
        ent = f.read(n * esz)
        if pages == 0:
            for j in range(n):
                tag, typ = struct.unpack(e + "HH", ent[j * esz:j * esz + 4])
                val = ent[j * esz + (12 if big else 8):j * esz + esz]
                v = struct.unpack(e + ("H" if typ == 3 else "I"), val[:2 if typ == 3 else 4])[0] if typ in (3, 4) else None
                if tag == 256: first["w"] = v
                elif tag == 257: first["h"] = v
                elif tag == 259: first["compression"] = v
        pages += 1
        nxt = f.read(8 if big else 4)
        off = struct.unpack(e + ("Q" if big else "I"), nxt)[0] if len(nxt) == (8 if big else 4) else 0
    return {"pages": pages, "tiff": first}


def magic_format(b: bytes) -> str:
    if b.startswith(b"%PDF"): return "pdf"
    if b[:2] in (b"II", b"MM"): return "tiff"
    if b.startswith(b"\xff\xd8"): return "jpeg"
    if b.startswith(b"\x89PNG"): return "png"
    if b.startswith(b"PK\x03\x04"): return "zip-container"            # docx, xlsx
    return "unknown:" + b[:8].hex()


_VOL = re.compile(r"\b(?:VOL(?:UME)?\.?\s*|V)(\d+[A-Z]?)\b", re.I)
_PG = re.compile(r"\bP(?:G|AGE)S?\.?\s*-?\s*(\d+)(?:\s*-\s*(\d+))?\b", re.I)


def observed(path: str) -> dict:
    """What the path itself says: the series (top folder), a volume and page range in the name.
    Read from the name only; the scans' own labels are read when the pages are transcribed."""
    parts = path.split("/")
    name = parts[-1]
    o = {"series": parts[0]}
    m = _VOL.search(name) or _VOL.search("/".join(parts[1:-1]))
    if m: o["vol_from_name"] = m.group(1).upper()
    m = _PG.search(name)
    if m: o["page_from_name"] = m.group(1) + (f"-{m.group(2)}" if m.group(2) else "")
    m = re.findall(r"\b(1[89]\d\d|20\d\d)\b", path)
    if m: o["years_in_path"] = sorted(set(m))
    return o


URLS: dict = {}
SMALL_TIFF = 2_000_000           # a TIFF under this in a per-page folder is counted when it is processed (see main)


def list_all(d: Drive) -> list[dict]:
    """Every file under the share, at any depth, with the fields the manifest keeps."""
    out = []
    def walk(item_id: str, rel: str):
        for k in d.children(item_id):
            p = f"{rel}/{k['name']}" if rel else k["name"]
            if "folder" in k:
                walk(k["id"], p)
            else:
                fi = k.get("file") or {}
                URLS[source_id(p)] = k.get("@content.downloadUrl")             # signed, short-lived: kept in memory only, never written
                out.append({"source_id": source_id(p), "path": p, "name": k["name"], "ext": os.path.splitext(k["name"])[1].lower(),
                            "bytes": k.get("size"), "quickxor": (fi.get("hashes") or {}).get("quickXorHash"), "mime": fi.get("mimeType"),
                            "drive_id": k["id"], "modified": k.get("lastModifiedDateTime"), **observed(p)})
    walk(d.root()["id"], "")
    return out


def count(d: Drive, rec: dict) -> dict:
    drive_id = d.root()["parentReference"]["driveId"]
    first = [URLS.get(rec["source_id"])]
    def url():
        if first[0]:
            u, first[0] = first[0], None
            return u
        from lgs_drive import API
        return d._get(f"{API}/drives/{drive_id}/items/{rec['drive_id']}")["@content.downloadUrl"]
    out = {"counted": time.strftime("%Y-%m-%d %H:%M")}
    try:
        f = RemoteFile(url, rec["bytes"] or 0)
        out["format"] = magic_format(f.read(16)); f.seek(0)
        if out["format"] == "pdf":
            out.update(pdf_pages(f))
        elif out["format"] == "tiff":
            out.update(tiff_pages(f))
        elif out["format"] in ("jpeg", "png"):
            out["pages"] = 1
        else:
            out["pages"] = None; out["page_error"] = "not a paged image format (" + out["format"] + ")"
        out["range_requests"] = f.requests
    except Exception as e:                                                    # noqa: BLE001 - kept on the line, retried next run
        out["pages"] = None; out["page_error"] = f"{type(e).__name__}: {str(e)[:160]}"
    return out


def merge_counted(rows: list[dict], out_dir: str) -> list[dict]:
    """Page counts read when a deferred file was processed (lgs_ocr.py writes counted_at_processing.jsonl)."""
    p = os.path.join(out_dir, "counted_at_processing.jsonl"); later = {}
    if os.path.exists(p):
        for line in open(p):
            try:
                r = json.loads(line); later[r["source_id"]] = r
            except json.JSONDecodeError:
                pass
    return [{**r, "pages": later[r["source_id"]]["pages"], "counted_at_processing": True} if r.get("pages") is None and r["source_id"] in later else r
            for r in rows]


def summarize(rows: list[dict]) -> dict:
    by = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        s = by[r["series"]]
        s["files"] += 1; s["bytes"] += r["bytes"] or 0
        if r.get("dup_of"): s["exact_duplicate_files"] += 1
        if r.get("pages") is not None:
            s["files_counted"] += 1; s["page_occurrences"] += r["pages"]
            if not r.get("dup_of"): s["unique_pages"] += r["pages"]
        elif r["ext"] in PAGED:
            s["paged_files_unknown_count"] += 1
        else:
            s["unpaged_files"] += 1
        s["ext " + r["ext"]] += 1
    tot = collections.Counter()
    for s in by.values(): tot.update(s)
    return {"built": time.strftime("%Y-%m-%d %H:%M"), "by_series": {k: dict(v) for k, v in sorted(by.items())}, "total": dict(tot),
            "notes": ["page_occurrences counts every supplied file's pages; unique_pages leaves out files that are exact duplicates "
                      "(same size and drive checksum) of an earlier path", "a paged file whose count could not be read is counted under "
                      "paged_files_unknown_count, and while any remain no claim of complete page coverage is made"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--link", default=os.environ.get("ACRE_LGS_LINK"))
    ap.add_argument("--workers", type=int, default=12); ap.add_argument("--summary", action="store_true")
    ap.add_argument("--relist", action="store_true", help="list the drive again even when a manifest exists")
    ap.add_argument("--all-tiffs", action="store_true", help="count the small per-page TIFFs remotely too")
    ap.add_argument("--minutes", type=float, help="stop after this long, saving what is counted (the rest is counted next time)")
    a = ap.parse_args()
    out_dir = os.path.join(ROOT, "data", "records", a.county.lower(), "manifest"); os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "files.jsonl")
    old = {r["path"]: r for r in map(json.loads, open(path))} if os.path.exists(path) else {}
    if a.summary:
        json.dump(summarize(merge_counted(list(old.values()), out_dir)), open(os.path.join(out_dir, "summary.json"), "w"), indent=1); return
    d = Drive(a.link, a.county)
    if old and not a.relist:
        rows = list(old.values())
    else:
        t0 = time.time(); listed = list_all(d)
        print(f"listed {len(listed):,} files in {time.time() - t0:.0f}s", flush=True)
        rows = []
        for r in listed:
            prev = old.get(r["path"])
            if prev and prev.get("bytes") == r["bytes"] and prev.get("quickxor") == r["quickxor"]:
                r = {**prev, **{k: r[k] for k in ("drive_id", "modified")}}
            rows.append(r)
    first: dict = {}
    for r in sorted(rows, key=lambda r: r["path"]):
        key = (r["bytes"], r.get("quickxor"))
        if r.get("quickxor") and key in first: r["dup_of"] = first[key]
        else: r.pop("dup_of", None); first.setdefault(key, r["source_id"])
    deferred = 0
    for r in rows:
        if r["ext"] in (".tif", ".tiff") and (r["bytes"] or 0) < SMALL_TIFF and "counted" not in r and not a.all_tiffs:
            r["pages"] = None; r["page_error"] = "deferred: a small TIFF in a per-page folder, counted when the file is processed"; deferred += 1
    with open(path + ".tmp", "w") as fh:                                         # the listing kept before any counting, so a restart need not list again
        for r in sorted(rows, key=lambda r: r["path"]): fh.write(json.dumps(r, sort_keys=True) + "\n")
    os.replace(path + ".tmp", path)
    todo = [r for r in rows if ("counted" not in r or (r.get("pages") is None and r["ext"] in PAGED)) and not str(r.get("page_error", "")).startswith("deferred")]
    print(f"{deferred:,} small TIFFs deferred to processing", flush=True)
    print(f"{len(rows):,} files; {len(todo):,} to count", flush=True)
    lock = threading.Lock(); done = 0; t0 = time.time()
    def save():
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            for r in sorted(rows, key=lambda r: r["path"]): fh.write(json.dumps(r, sort_keys=True) + "\n")
        os.replace(tmp, path)
    deadline = t0 + a.minutes * 60 if a.minutes else None
    ex = ThreadPoolExecutor(max_workers=a.workers)
    futs = {ex.submit(count, d, r): r for r in todo}
    try:
        for fu in as_completed(futs):
            r = futs[fu]; r.update(fu.result())
            with lock:
                done += 1
                if done % 100 == 0 or done == len(todo):
                    save(); print(f"{done:,}/{len(todo):,} counted, {time.time() - t0:.0f}s", flush=True)
            if deadline and time.time() > deadline:                   # a bounded slice: stop cleanly, the rest is counted next time
                print(f"time is up: {done:,}/{len(todo):,} counted this run", flush=True)
                break
    finally:
        ex.shutdown(wait=True, cancel_futures=True)
        for fu, r in futs.items():
            if fu.done() and not fu.cancelled() and fu.exception() is None and "counted" not in r:
                r.update(fu.result())
    save()
    s = summarize(merge_counted(rows, out_dir)); json.dump(s, open(os.path.join(out_dir, "summary.json"), "w"), indent=1)
    print(json.dumps(s["total"]), flush=True)


if __name__ == "__main__":
    main()
