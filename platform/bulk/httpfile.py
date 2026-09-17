#!/usr/bin/env python3
"""A read-only seekable file over HTTP range requests.

Why this exists: two of TWDB's GAM Properties archives are 7-zip files of
1,396 MB and 6,335 MB, and this machine has under two gigabytes of writable
disk. Nothing about those archives is unreachable — they are the same public
S3 objects every other archive in that family comes from, fetched the same way
with the same identity. What was missing was somewhere to PUT one while it is
being read.

A 7-zip archive cannot be piped: py7zr needs to seek to the end for the header
and then back to the packed streams. So instead of downloading the file and
seeking on disk, this seeks on the SERVER. Every read becomes a ranged GET,
which is an ordinary HTTP feature the host already advertises — no access
control is touched, no rate limit is evaded, and the bytes that arrive are the
same bytes a download would have written.

What makes it affordable rather than merely possible is that a 7-zip reader
walks the packed streams front to back. Reads are served out of a sliding
window that is refilled a block at a time and read AHEAD of the cursor, so a
sequential pass costs one request per block rather than one per read; a
backwards seek inside the window costs nothing, and outside it costs one
refill. Peak memory is the window, not the archive.

    with HttpFile(url) as fh:
        with py7zr.SevenZipFile(fh) as z:
            ...
"""
from __future__ import annotations

import io
import os

DEFAULT_BLOCK = 8 * 1024 * 1024      # bytes fetched per refill
DEFAULT_TIMEOUT = 120
RETRIES = 4


class RangesNotSupported(RuntimeError):
    """The server would not serve a ranged GET, so it cannot be read in place."""


class HttpFile(io.RawIOBase):
    """Seekable, read-only view of a remote file. Not thread-safe."""

    def __init__(self, url: str, session=None, user_agent: str = "",
                 block: int = DEFAULT_BLOCK, timeout: int = DEFAULT_TIMEOUT):
        # REQUESTS IS IMPORTED HERE, NOT AT THE TOP. CI installs requirements.txt
        # and requests is not in it, so a module-level import made every builder
        # that reads this file unloadable on the runner — nine green steps here
        # and a red one there, for a dependency nothing in the tested surface
        # needs. Opening a remote file needs it; importing the module, and the
        # pure arithmetic in plan(), do not.
        import requests
        super().__init__()
        self.url = url
        self.block = int(block)
        self.timeout = timeout
        self._s = session or requests.Session()
        if user_agent:
            self._s.headers["User-Agent"] = user_agent
        self._pos = 0
        self._buf = b""
        self._buf_at = 0          # file offset of self._buf[0]
        self.requests_made = 0
        self.bytes_fetched = 0
        self._size = self._probe()

    # ---- the remote end -------------------------------------------------
    def _probe(self) -> int:
        """Size of the object, and proof that it will serve ranges.

        A HEAD reporting `Accept-Ranges: bytes` is the server's own statement,
        but not every host sends it, so the check is a one-byte ranged GET:
        206 with a Content-Range names both the support and the total size.
        """
        r = self._s.get(self.url, headers={"Range": "bytes=0-0"},
                        timeout=self.timeout, stream=True)
        self.requests_made += 1
        try:
            if r.status_code != 206:
                raise RangesNotSupported(
                    f"{self.url} answered {r.status_code} to a ranged GET, not 206; "
                    "it cannot be read in place and needs disk for the whole file")
            cr = r.headers.get("Content-Range", "")
            if "/" not in cr:
                raise RangesNotSupported(f"{self.url} returned 206 without a Content-Range total")
            total = cr.rsplit("/", 1)[1].strip()
            if not total.isdigit():
                raise RangesNotSupported(f"{self.url} returned an unusable Content-Range: {cr!r}")
            return int(total)
        finally:
            r.close()

    def _fetch(self, start: int, length: int) -> bytes:
        start = max(0, start)
        end = min(self._size, start + length) - 1
        if end < start:
            return b""
        last = None
        for attempt in range(RETRIES):
            try:
                r = self._s.get(self.url, headers={"Range": f"bytes={start}-{end}"},
                                timeout=self.timeout)
                self.requests_made += 1
                if r.status_code not in (200, 206):
                    raise OSError(f"range {start}-{end} of {self.url} answered {r.status_code}")
                data = r.content
                if r.status_code == 200 and len(data) > (end - start + 1):
                    # A server that ignored the range sent the whole object;
                    # take the slice that was asked for rather than trusting it.
                    data = data[start:end + 1]
                self.bytes_fetched += len(data)
                return data
            except Exception as exc:                      # noqa: BLE001 - retried below
                last = exc
                if attempt == RETRIES - 1:
                    break
                import time
                time.sleep(2 ** attempt)
        raise OSError(f"could not read range {start}-{end} of {self.url}: {last}")

    # ---- the file interface --------------------------------------------
    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def writable(self) -> bool:
        return False

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = os.SEEK_SET) -> int:
        if whence == os.SEEK_SET:
            p = offset
        elif whence == os.SEEK_CUR:
            p = self._pos + offset
        elif whence == os.SEEK_END:
            p = self._size + offset
        else:
            raise ValueError(f"bad whence {whence}")
        if p < 0:
            raise OSError("negative seek")
        self._pos = p
        return p

    @property
    def size(self) -> int:
        return self._size

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self._size - self._pos
        n = max(0, min(n, self._size - self._pos))
        if n == 0:
            return b""
        out = bytearray()
        while n > 0:
            if not (self._buf_at <= self._pos < self._buf_at + len(self._buf)):
                want = max(self.block, n)
                self._buf = self._fetch(self._pos, want)
                self._buf_at = self._pos
                if not self._buf:
                    break
            off = self._pos - self._buf_at
            take = min(n, len(self._buf) - off)
            out += self._buf[off:off + take]
            self._pos += take
            n -= take
        return bytes(out)

    def readinto(self, b) -> int:
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)

    def readall(self) -> bytes:
        return self.read(-1)

    def close(self) -> None:
        self._buf = b""
        try:
            self._s.close()
        finally:
            super().close()


def plan(size: int, block: int = DEFAULT_BLOCK) -> tuple[int, float]:
    """(requests, peak megabytes) for one sequential pass over `size` bytes.

    Split out so the cost of reading a remote archive in place can be stated,
    and tested, without making a single request.
    """
    if size <= 0 or block <= 0:
        return (0, 0.0)
    reqs = (size + block - 1) // block
    return (int(reqs), block / 1e6)
