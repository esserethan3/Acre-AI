#!/usr/bin/env python3
"""
cadio — read and write cad_local county files without losing them.

    data, stamp = cadio.read(path)
    ...mutate...
    cadio.write(path, data, stamp)

Nine bulk tools do the same thing to the same files: open, parse, mutate a few
fields, write the whole thing back. Every one of them did it with a plain
open(path, "w"), and that is wrong in two ways that both fail silently.

TRUNCATE-THEN-WRITE DESTROYS THE FILE IF ANYTHING INTERRUPTS IT. open(w) empties
the file immediately, and the county files are large — 283 MB for Bexar — so the
window is seconds wide, not instants. A timeout, an OOM kill, a full disk part
way through, and a county's entire enrichment is gone. cad_local is gitignored
by license and holds 7.5 GB that took hours of someone else's map services to
build; there is no copy to restore from. So: write a sibling temp file, fsync
it, and os.replace() it into position. Replace is atomic on POSIX — a reader
sees either the old file or the new one, never a half of either, and a crash at
any point leaves the original untouched.

CONCURRENT WRITERS LOSE UPDATES WITH NO SIGN. Two tools on the same county both
read, both mutate, both write; the second wins and the first's work is gone.
This is not hypothetical — it happened here. A backfill marking 5.1M parcels as
searched ran while an overlay pass was writing aquifer names, and three counties
silently lost the marker. Nothing errored, nothing logged, and the only way to
find it was to count fields afterwards. So read() returns a stamp of what it
saw, and write() refuses if the file changed underneath it.

The stamp is (mtime_ns, size). Not a hash: hashing 283 MB to guard a write is
paying more than the write costs, and mtime plus size catches every case that
actually occurs here — a different process finishing a json.dump. It cannot
catch a write that lands in the same nanosecond at identical size, which is not
a thing two of these tools do.

REFUSING IS THE POINT. The alternative — merge, or write anyway — needs to know
which tool's field wins, and that answer lives in the tools, not here. A refused
write leaves both versions intact and costs one re-run; a silent clobber costs
whatever nobody notices.
"""

from __future__ import annotations
import json, os, tempfile

Stamp = tuple[int, int]


class Clobbered(RuntimeError):
    """Another process wrote the file between our read and our write."""


def stamp_of(path: str) -> Stamp | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def read(path: str) -> tuple[dict, Stamp | None]:
    """Parse a county file and record what we saw, for write() to check.

    The stamp is taken BEFORE the read, not after. Taken after, a write that
    lands during our own parse would be stamped as if we had read it, and the
    clobber check would pass on data we never saw.
    """
    s = stamp_of(path)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh), s


def write(path: str, data: dict, stamp: Stamp | None = None) -> None:
    """Replace a county file atomically, refusing a clobber.

    Pass the stamp from read() to enable the check; pass None only where the
    file is being created rather than updated.
    """
    if stamp is not None:
        now = stamp_of(path)
        if now is not None and now != stamp:
            raise Clobbered(
                f"{os.path.basename(path)} changed under us "
                f"(size {stamp[1]:,} -> {now[1]:,}) — another tool is writing it. "
                f"Nothing was overwritten; re-run this county when it is free.")
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".cadio-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            # Compact separators: the default ', ' and ': ' cost 6% of a county
            # file, and at 30 GB statewide that is the difference between the
            # intake passes fitting on the disk and not.
            json.dump(data, fh, separators=(",", ":"))
            fh.flush()
            # The rename is atomic, but it can still publish a file whose
            # CONTENTS the kernel has not committed. fsync before replace, or a
            # crash can leave an intact directory entry pointing at a hole.
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
