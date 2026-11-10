#!/usr/bin/env python3
"""
zipremote — read one member of a zip that sits on a web server without
downloading the archive: HTTP range requests fetch the central directory, then
the member's bytes, which stream through zlib. The pattern sdwa_archive.py used
for EPA's 1.2 GB SDWA archive, made general for the appraisal districts' and
HCAD's exports (a 209 MB Real_acct_owner.zip whose deeds.txt is 23 MB inside).
    members(url)                      -> (archive bytes, [{name, method, csize, usize, off}])
    peek(url, pattern, nbytes)        -> (name, first nbytes decompressed, member)
    stream(url, pattern)              -> yields decompressed chunks, then (None, member)
    pull(url, pattern, dest)          -> (name, {compressed_bytes, bytes, lines, seconds})
    pull_columns(url, pattern, dest, delim, columns) -> meta   # a delimited member, chosen columns only
A host that does not answer a range request (dallascad.org's ViewPDFs handler)
raises NoRanges, and the caller downloads whole. The archive's length comes
from a ranged GET's Content-Range, never from HEAD, because a host may answer
HEAD with a different document altogether. Nothing here writes outside
`dest`.
"""
from __future__ import annotations
import csv, json, os, re, struct, sys, time, urllib.request, zlib

UA = "Mozilla/5.0 (X11; Linux x86_64) AcreAI-research/1.0"
CHUNK = 8 << 20


class NoRanges(RuntimeError):
    """The server ignored the Range header: the archive must be downloaded whole."""


def _get(url: str, rng: tuple | None = None, timeout: int = 180) -> tuple[bytes, int]:
    h = {"User-Agent": UA}
    if rng:
        h["Range"] = f"bytes={rng[0]}-{rng[1]}"
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.status


CONTENT_RANGE = re.compile(r"bytes\s+\d+-\d+/(\d+)", re.I)


def size(url: str) -> int:
    """The archive's length, taken from a one-byte ranged GET's Content-Range
    rather than from HEAD. A host can answer HEAD with something else
    entirely — Collin's file server returns a 7 KB HTML page to HEAD and the
    zip to GET — and a length taken from that truncates the archive to the
    wrong size, so the tail read lands inside the file and the zip reads as
    "not a zip". The same request also proves the server honours a range, so
    a host that ignores one is caught here rather than three requests later.
    HEAD is the fallback for a server that answers 206 without saying the
    total."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        st, cr = r.status, r.headers.get("Content-Range")
        r.read(1)
    if st != 206:
        raise NoRanges(f"{url}: range request answered {st}")
    m = CONTENT_RANGE.search(cr or "")
    if m:
        return int(m.group(1))
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        n = r.headers.get("Content-Length")
    if not n:
        raise NoRanges(f"{url}: the server answered 206 without a Content-Range total and HEAD carries no Content-Length")
    return int(n)


def members(url: str) -> tuple[int, list]:
    n = size(url)
    tail, st = _get(url, (max(0, n - 65536), n - 1))
    if st != 206:
        raise NoRanges(f"{url}: range request answered {st}")
    i = tail.rfind(b"PK\x05\x06")
    if i < 0:
        raise ValueError(f"{url}: no end-of-central-directory record — not a zip")
    cnt, cdsize, cdoff = struct.unpack("<HII", tail[i + 10:i + 20])
    if 0xFFFFFFFF in (cdoff, cdsize):
        j = tail.rfind(b"PK\x06\x06")
        cnt, cdsize, cdoff = struct.unpack("<QQQ", tail[j + 32:j + 56])
    cd, _ = _get(url, (cdoff, cdoff + cdsize - 1))
    out, p = [], 0
    while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
        method = struct.unpack("<H", cd[p + 10:p + 12])[0]
        csize, usize = struct.unpack("<II", cd[p + 20:p + 28])
        nlen, elen, clen = struct.unpack("<HHH", cd[p + 28:p + 34])
        off = struct.unpack("<I", cd[p + 42:p + 46])[0]
        name = cd[p + 46:p + 46 + nlen].decode("cp437", "replace")
        extra = cd[p + 46 + nlen:p + 46 + nlen + elen]
        if 0xFFFFFFFF in (csize, usize, off):                     # zip64 sizes live in the extra field
            q = 0
            while q + 4 <= len(extra):
                hid, hl = struct.unpack("<HH", extra[q:q + 4]); q += 4
                if hid == 1:
                    vals = list(struct.unpack("<" + "Q" * (hl // 8), extra[q:q + hl]))
                    if usize == 0xFFFFFFFF: usize = vals.pop(0)
                    if csize == 0xFFFFFFFF: csize = vals.pop(0)
                    if off == 0xFFFFFFFF: off = vals.pop(0)
                q += hl
        out.append({"name": name, "method": method, "csize": csize, "usize": usize, "off": off})
        p += 46 + nlen + elen + clen
    return n, out


def find(url: str, pattern: str) -> dict:
    n, ms = members(url)
    m = next((m for m in ms if re.search(pattern, m["name"], re.I)), None)
    if not m:
        raise KeyError(f"{pattern!r} not in {url}: {[x['name'] for x in ms][:30]}")
    lh, _ = _get(url, (m["off"], m["off"] + 29))
    nlen, elen = struct.unpack("<HH", lh[26:30])
    m["data_off"] = m["off"] + 30 + nlen + elen
    m["archive_bytes"] = n
    return m


def peek(url: str, pattern: str, nbytes: int = 65536) -> tuple[str, bytes, dict]:
    m = find(url, pattern)
    need = min(m["csize"], max(4096, nbytes * 2 if m["method"] == 8 else nbytes))
    raw, _ = _get(url, (m["data_off"], m["data_off"] + need - 1))
    if m["method"] == 0:
        return m["name"], raw[:nbytes], m
    return m["name"], zlib.decompressobj(-15).decompress(raw, nbytes), m


def stream(url: str, pattern: str, chunk: int = CHUNK):
    m = find(url, pattern)
    d = zlib.decompressobj(-15) if m["method"] == 8 else None
    pos, end = m["data_off"], m["data_off"] + m["csize"]
    while pos < end:
        raw, _ = _get(url, (pos, min(end, pos + chunk) - 1)); pos += len(raw)
        yield d.decompress(raw) if d else raw
    if d:
        yield d.flush()
    yield (None, m)


def pull(url: str, pattern: str, dest: str) -> tuple[str, dict]:
    t = time.time(); got = lines = 0; m = None
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    with open(dest + ".part", "wb") as fh:
        for piece in stream(url, pattern):
            if isinstance(piece, tuple):
                m = piece[1]; break
            fh.write(piece); got += len(piece); lines += piece.count(b"\n")
    os.replace(dest + ".part", dest)
    assert m is not None                          # stream() ends with its member's record
    return m["name"], {"compressed_bytes": m["csize"], "bytes": got, "lines": lines, "seconds": round(time.time() - t, 1)}


def pull_columns(url: str, pattern: str, dest: str, delim: str, columns: list, encoding: str = "latin-1") -> dict:
    """Stream a delimited member and write only `columns`, tab-separated, to
    `dest` — the whole file, which may carry names and addresses this never
    keeps, is not written anywhere. `delim` is a character or "csv" for a
    quoted comma file. The .meta.json beside dest says what was kept."""
    t = time.time(); buf = b""; hdr = None; ix: list = []; rows = bad = streamed = 0; m = None
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)

    def split(s: str) -> list:
        return next(csv.reader([s])) if delim == "csv" else s.split(delim)

    with open(dest + ".part", "w", encoding="utf-8", newline="") as out:
        w = csv.writer(out, delimiter="\t", lineterminator="\n")
        for piece in stream(url, pattern):
            if isinstance(piece, tuple):
                m = piece[1]; break
            streamed += len(piece); buf += piece
            *lines, buf = buf.split(b"\n")
            for ln in lines:
                s = ln.decode(encoding).rstrip("\r")
                if not s.strip():
                    continue
                f = split(s)
                if hdr is None:
                    hdr = [h.strip().lstrip("﻿").lstrip("ï»¿") for h in f]
                    ix = []
                    for c in columns:
                        if c not in hdr:
                            raise KeyError(f"column {c!r} not in {m['name'] if m else pattern}: {hdr[:40]}")
                        ix.append(hdr.index(c))
                    w.writerow(columns); continue
                if len(f) < max(ix) + 1:
                    bad += 1; continue
                w.writerow([f[i] for i in ix]); rows += 1
        if buf.strip() and hdr:
            f = split(buf.decode(encoding).rstrip("\r"))
            if len(f) >= max(ix) + 1:
                w.writerow([f[i] for i in ix]); rows += 1
    os.replace(dest + ".part", dest)
    meta = {"source": url, "member": m["name"] if m else None, "compressed_bytes": m["csize"] if m else None,
            "bytes_streamed": streamed, "rows": rows, "short_rows_skipped": bad, "kept_columns": columns,
            "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t, 1)}
    with open(dest + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    return meta


if __name__ == "__main__":
    u, pat = sys.argv[1], sys.argv[2]
    name, head, m = peek(u, pat, int(sys.argv[3]) if len(sys.argv) > 3 else 4096)
    print(name, m["csize"], m["usize"])
    sys.stdout.write(head.decode("latin-1")[:3000])
