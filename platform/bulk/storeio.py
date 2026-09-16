"""Publish a data store by replacing it, never by truncating it.

`open(path, "w")` empties the file before the first byte of the new content is
written. A build that dies in between — a source that stops mid-stream, a
parser that raises on the last county, a machine that runs out of disk — then
leaves nothing where a good dataset used to be. That is the opposite of the
rule these stores are kept under: a failed update must leave the last valid
dataset in place.

So every publication here writes a sibling `.part` file, flushes it to the
filesystem, and `os.replace()`s it into position. Replace is atomic on POSIX:
a reader either sees the whole old file or the whole new one, and a crash
before the replace leaves the old file untouched with a `.part` beside it that
the next run overwrites.

Manifests deserve this more than the stores do. A manifest is the only record
of which raw files were fetched, with what bytes and what checksum; losing it
does not cost one build, it costs the ability to tell whether the files on
disk are the ones the source served.
"""
from __future__ import annotations

import json
import os

SUFFIX = ".part"


def write_text(path: str, text: str, encoding: str = "utf-8") -> str:
    """Write `text` to `path` through a .part file. Returns the path."""
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + SUFFIX
    with open(tmp, "w", encoding=encoding) as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    return path


def write_json(path: str, obj, **dump) -> str:
    """Serialise `obj` to `path` through a .part file.

    `dump` goes to json.dump unchanged; the compact separators the stores use
    are the default because a store that omits them doubles in size by
    accident. Serialisation happens before the file is touched, so an object
    json cannot encode raises without disturbing what is already on disk.
    """
    dump.setdefault("separators", (",", ":"))
    return write_text(path, json.dumps(obj, **dump))
