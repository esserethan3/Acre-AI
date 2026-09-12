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
import glob, gzip, json, os, sys, tempfile
from typing import Iterator

Stamp = tuple[int, int]

# COMPRESSED AT REST, SNIFFED ON READ. The twelve intake passes add about
# 1.6 KB to every one of 12 million records — the field NAMES are most of it,
# repeated on every record — and the county files outgrew the disk: 21 GB and
# heading past 30 on a machine with 4 GB left. gzip takes a county file to
# roughly an eighth of its size, so a county that no pass will write again is
# compressed in place under the SAME name, and read() and load() look at the
# first two bytes rather than the extension. A writer keeps the state it
# found: a plain county is written plain, a gzipped county is written gzipped
# — a pass run by hand on a finished county must not leave a 4.8 GB Tarrant
# on a disk with 11 GB free, which is how the box ran to 4 GB on 2026-09-07.
# The intake driver, which runs several passes on a county in one turn and
# compresses it itself when the turn is over, sets CADIO_PLAIN=1 so each pass
# writes plain and only the last step pays for the gzip. Nothing outside this
# module needs to know which state a file is in, provided it opens county
# files through load().
GZIP_MAGIC = b"\x1f\x8b"
PLAIN_ENV = "CADIO_PLAIN"


_COUNTY_NAMES: frozenset[str] | None = None


QUARANTINE = "_quarantine"


def quarantined(rec) -> bool:
    """Is this record something no pass should count as a parcel?

    Written by county_repair and by etl/stratmap_convert at ingest: a
    geometry-only shell, filed under a county that does not contain it and
    carrying no owner, no legal description, no situs, no land value and no
    district account number. build_index keeps these out of the statewide
    index, so nothing a customer sees is built from one.

    They stay in the county file, which means every pass that reads the file
    still sees them — harmless for a pass that stamps a field ONTO a record,
    and not harmless for a pass that counts a record as somebody else's
    NEIGHBOUR. Comanche's shells sit in Erath and Eastland; the real Comanche
    parcels near that line had them in their platted-lot count. Measured
    statewide: 3,074 shells are under two acres, which is the only size
    activity_bulk counts, and they inflate the lot count of 17,435 real
    parcels across 29 counties.

    One definition, here, so a pass cannot half-remember it.
    """
    return isinstance(rec, dict) and bool(rec.get(QUARANTINE))


def carries(path: str, field: str, sample: int = 40) -> bool:
    """True when this county's first records already carry `field`.

    A statewide pass is a long walk, and this session lost three of them
    part-way: a pkill took a process group, a memory cgroup killed a sweep
    beside one, and the container was reclaimed while the session idled between
    turns. Files survive all three; processes survive none. Each pass is
    per-county and idempotent, so the only cost of an interruption should be the
    county in flight — but only if a re-run can tell which counties are done.
    That is what a pass's own marker already records.

    IT SAYS THE PASS RAN, NOT THAT IT RAN WITH TODAY'S CODE. --resume is for
    continuing an interrupted run; a deliberate re-run after a change to the
    pass must not use it.
    """
    return carries_all(path, (field,), sample)


def carries_all(path: str, fields, sample: int = 40) -> bool:
    """True when the county's first records carry EVERY field in `fields`.

    ALL of them, not any, and that distinction is the whole point. The first
    version of --resume for environment_bulk keyed on parcel.env_checked_m
    alone, and every county in Texas has carried that since an older run — so
    it skipped all 253 and did none of the enforcement work the run existed to
    do. That is precisely the marker-outliving-its-layer bug this repo already
    carries an audit for, reproduced inside the resume flag written to survive
    an interruption. A pass that has grown a layer must key on the marker for
    the layer it grew.
    """
    want = tuple(fields)
    if not want:
        return True
    n = 0
    for _apn, rec in iter_records(path):
        if not isinstance(rec, dict):
            continue
        if all(rec.get(f) is not None for f in want):
            return True
        n += 1
        if n >= sample:
            break
    return False


def county_paths(cad_dir: str, county: str | None = None) -> list[str]:
    """Every cad_local file that IS a Texas county, in name order.

    WHY A POSITIVE TEST AND NOT A BLACKLIST. Twenty-nine passes each carried the
    same line: take *.json, drop anything with a dot in its stem (which sheds
    Bell.market.json and Bell.taxroll.json) and anything starting with a dot.
    That is a filter for the files we know about, and cad_local also holds files
    written by other parts of the system. lead_history.json — the monitor's own
    record — has no dot in its stem and passed all twenty-nine. Most passes then
    read it, found no coordinates and stamped nothing, which is harmless and
    invisible. build_index did not: it would have written a lead_history.parquet
    and put a phantom county in the statewide index, which is why build_index
    alone already carried a hand-added `!= "lead_history"` clause.

    A blacklist that grows by one name each time something new appears in the
    directory is the wrong shape. There are exactly 254 Texas counties and the
    list does not change, so the test is whether the stem is one of them.
    """
    global _COUNTY_NAMES
    if _COUNTY_NAMES is None:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        from build_tx_map import FIPS_NAME
        _COUNTY_NAMES = frozenset(FIPS_NAME.values())
    if county:
        return [os.path.join(cad_dir, f"{county}.json")]
    return sorted(p for p in glob.glob(os.path.join(cad_dir, "*.json"))
                  if os.path.basename(p)[:-5] in _COUNTY_NAMES)


def _keep_gz(path: str) -> bool:
    """Write gzipped where the file read was gzipped, unless the driver asked for plain."""
    return is_gzipped(path) and not os.environ.get(PLAIN_ENV)


def _writer(fd: int, gz: bool):
    """A text handle on the temp file, through gzip when the county stays compressed."""
    if gz:
        raw = os.fdopen(fd, "wb")
        return gzip.open(raw, "wt", encoding="utf-8", compresslevel=6), raw
    return os.fdopen(fd, "w", encoding="utf-8"), None


class Clobbered(RuntimeError):
    """Another process wrote the file between our read and our write."""


def stamp_of(path: str) -> Stamp | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def is_gzipped(path: str) -> bool:
    try:
        with open(path, "rb") as fh:
            return fh.read(2) == GZIP_MAGIC
    except OSError:
        return False


def load(path: str) -> dict:
    """Parse a county file whether it is plain or gzipped. The one call every
    reader of cad_local/<County>.json should make instead of json.load."""
    if is_gzipped(path):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read(path: str) -> tuple[dict, Stamp | None]:
    """Parse a county file and record what we saw, for write() to check.

    The stamp is taken BEFORE the read, not after. Taken after, a write that
    lands during our own parse would be stamped as if we had read it, and the
    clobber check would pass on data we never saw.
    """
    s = stamp_of(path)
    return load(path), s


def compress(path: str, level: int = 6) -> tuple[int, int]:
    """gzip a county file in place, atomically. Returns (bytes before, after).
    A no-op on a file that is already compressed."""
    if is_gzipped(path):
        n = os.path.getsize(path)
        return n, n
    before = os.path.getsize(path)
    st = os.stat(path)                      # the mtime survives: compression is not a stamp, and the index's --stale reads mtimes
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".cadio-", suffix=".gz.tmp")
    try:
        with os.fdopen(fd, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=level) as gz, \
                open(path, "rb") as src:
            while True:
                chunk = src.read(8 << 20)
                if not chunk:
                    break
                gz.write(chunk)
            gz.close()
            raw.flush()
            os.fsync(raw.fileno())
        os.replace(tmp, path)
        tmp = None
        try:
            os.utime(path, (st.st_atime, st.st_mtime))
        except OSError:
            pass
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return before, os.path.getsize(path)


def _refuse_clobber(path: str, stamp: "Stamp | None") -> None:
    """Raise if the file changed since the stamp was taken.

    CALLED TWICE PER WRITE, and the second call is the one that matters.
    Checking only before the write leaves the whole write as a blind window: a
    second pass that starts and finishes inside it is never seen, and the
    os.replace at the end then drops its fields on the floor. That window is
    0.6s for a 1.2 MB county and about 170 seconds for Harris — long enough for
    a pass run by hand to land inside it while the chain works through the
    state, which is exactly how a county ends up silently missing a layer.
    Re-checking immediately before os.replace narrows it to the stat call.
    """
    if stamp is None:
        return
    now = stamp_of(path)
    if now is not None and now != stamp:
        raise Clobbered(
            f"{os.path.basename(path)} changed under us "
            f"(size {stamp[1]:,} -> {now[1]:,}) — another tool is writing it. "
            f"Nothing was overwritten; re-run this county when it is free.")


def write(path: str, data: dict, stamp: Stamp | None = None) -> None:
    """Replace a county file atomically, refusing a clobber.

    Pass the stamp from read() to enable the check; pass None only where the
    file is being created rather than updated.
    """
    _refuse_clobber(path, stamp)
    d = os.path.dirname(os.path.abspath(path))
    gz = _keep_gz(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".cadio-", suffix=".tmp")
    try:
        fh, raw = _writer(fd, gz)
        with fh:
            # Compact separators: the default ', ' and ': ' cost 6% of a county
            # file, and at 30 GB statewide that is the difference between the
            # intake passes fitting on the disk and not.
            json.dump(data, fh, separators=(",", ":"))
            fh.flush()
            # The rename is atomic, but it can still publish a file whose
            # CONTENTS the kernel has not committed. fsync before replace, or a
            # crash can leave an intact directory entry pointing at a hole.
            os.fsync((raw or fh).fileno())
        if raw is not None:
            raw.close()
        _refuse_clobber(path, stamp)
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


# STREAMING FOR THE GIANTS. json.load turns Bexar's 3.1 GB of text into eight
# gigabytes of dicts, and the box kills a process at about that size: Bexar's
# soil and designations passes and Dallas's soil pass all died there, alone.
# A pass that needs only centroids and acreage can instead walk the file one
# record at a time — the top level is one object, apn -> record, and each
# record decodes on its own with raw_decode — keep the handful of fields it
# reads, compute, and then stream the file a second time, stamping its fields
# into each record on the way to a temp file that replaces the original. Peak
# memory is one chunk of text plus the light records: under a gigabyte for
# Bexar. Plain or gzipped input, plain output, the same bytes json.dump with
# compact separators would have written.
_CHUNK = 32 << 20
_DEC = json.JSONDecoder()


def _open_text(path: str):
    if is_gzipped(path):
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def iter_records(path: str) -> Iterator[tuple[str, object]]:
    """Yield (apn, record) from a county file without loading it whole."""
    with _open_text(path) as fh:
        buf, pos = fh.read(_CHUNK), 0
        buf = buf.lstrip()
        if not buf.startswith("{"):
            raise ValueError(f"{os.path.basename(path)}: a county file is one JSON object")
        pos = 1
        while True:
            # skip whitespace and separators between members
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if pos >= len(buf):
                more = fh.read(_CHUNK)
                if not more:
                    return
                buf, pos = buf[pos:] + more, 0
                continue
            if buf[pos] == "}":
                return
            try:
                key, end = _DEC.raw_decode(buf, pos)
                colon = end
                while buf[colon] in " \t\r\n":
                    colon += 1
                if buf[colon] != ":":
                    raise ValueError(f"{os.path.basename(path)}: expected ':' after a key")
                vpos = colon + 1
                while buf[vpos] in " \t\r\n":
                    vpos += 1
                value, end = _DEC.raw_decode(buf, vpos)
            except (json.JSONDecodeError, IndexError):
                more = fh.read(_CHUNK)
                if not more:
                    raise ValueError(f"{os.path.basename(path)}: truncated county file") from None
                buf, pos = buf[pos:] + more, 0
                continue
            yield key, value
            pos = end


def read_lite(path: str, fields: tuple) -> tuple[dict, Stamp | None]:
    """{apn: {field: value for the fields present}} for every record, and the
    stamp for stamp() to check — a county in a few hundred megabytes rather
    than eight gigabytes. Records that are not objects are skipped."""
    st = stamp_of(path)
    out = {}
    for apn, rec in iter_records(path):
        if isinstance(rec, dict):
            out[apn] = {f: rec[f] for f in fields if f in rec}
    return out, st


def stamp(path: str, updates: dict, stamp: Stamp | None = None, drop: tuple = (),
          add: dict | None = None) -> int:
    """Stream the county file through a temp file, dropping `drop` from every
    record and laying updates[apn] over it, then replace the original
    atomically (clobber-checked like write()). Returns the records written.

    `add` appends records the file does not have, after the ones it does. It
    exists for parcel_recover, which puts back the parcels the old converter's
    `out[apn] = row` deleted: a giant county cannot be loaded whole to append
    to it — Bexar is eight gigabytes in memory — and a key already present is
    never touched, so recovering is purely additive. A key in both `add` and
    the file is ignored from `add`; the file's record wins, because it carries
    everything the intake passes have measured since."""
    _refuse_clobber(path, stamp)
    d = os.path.dirname(os.path.abspath(path))
    gz = _keep_gz(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".cadio-", suffix=".tmp")
    n = 0
    try:
        fh, raw = _writer(fd, gz)
        with fh:
            fh.write("{")
            first = True
            seen: set = set()
            for apn, rec in iter_records(path):
                if isinstance(rec, dict):
                    for k in drop:
                        rec.pop(k, None)
                    u = updates.get(apn)
                    if u:
                        rec.update(u)
                if not first:
                    fh.write(",")
                first = False
                fh.write(json.dumps(apn))
                fh.write(":")
                fh.write(json.dumps(rec, separators=(",", ":")))
                seen.add(apn)
                n += 1
            for apn, rec in (add or {}).items():
                if apn in seen:
                    continue
                if not first:
                    fh.write(",")
                first = False
                fh.write(json.dumps(apn))
                fh.write(":")
                fh.write(json.dumps(rec, separators=(",", ":")))
                n += 1
            fh.write("}")
            fh.flush()
            os.fsync((raw or fh).fileno())
        if raw is not None:
            raw.close()
        _refuse_clobber(path, stamp)
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return n
