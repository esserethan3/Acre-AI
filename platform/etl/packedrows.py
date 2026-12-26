"""A store's long tables held small, and read again a few rows at a time.

WHY. Read whole, a JSON store becomes a Python object for every value in it: the
292,050 rows of the district registers, 115 MB of text, took 366 MB, and the stores
and layers behind the site lines about 4.3 GB a process, for a page that reads a few
hundred rows of them (2026-12-25).

WHAT IT DOES. load() reads a store as json.load does, but for the tables it is asked
to pack. Those are read a block at a time, about 8 KB of the filed text, and each
block is kept as that text, compressed. A row asked for is read from its block again,
so it is the same row json.load gives, its keys in the order filed and each number of
the type filed. The numbers a search needs (a row's place) are kept in arrays beside
the table.

    d = packedrows.load(PATH, "wells", at=("lat", "lon"))
    d["wells"]             Rows, a list: len(), [i], [a:b] and iteration; or Keyed, an
                           object: [k], .get(k), in, len(), .items(), .keys(), .values()
    d["wells"].at["lat"]   a numpy array, a number for each row, nan where it has none

A row is made anew when its block is read, so nothing is to be written into it: what
is kept beside a table is kept in arrays. A store that is not sound JSON is refused,
as json.load refuses it.
"""
from __future__ import annotations

import contextlib
import ctypes
import gc
import gzip
import json
import re
import zlib
from array import array
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from typing import Any

BLOCK = 8192                      # bytes of filed text a block holds, about: one is read for a row asked for
SMALL = 1024                      # the same for a table a page reads by the hundred, its blocks not compressed
WIDE = 1 << 16                    # and for a table kept only as arrays, whose text is not kept
REACH = 16                        # how many times its size a block may be looked for the quick way (_quick)
_scan = json.JSONDecoder().raw_decode                 # the value at a place, and where it ends; ValueError without one
_space: Any = re.compile(r"[ \t\n\r]*").match
_COORDINATES = re.compile(r'"coordinates"\s*:\s*\[[][0-9.,eE+\-\s]*\]')


def _open(path: str):
    return gzip.open(path, "rb") if str(path).endswith(".gz") else open(path, "rb")


def text(path: str) -> str:
    """A store's text, one character a byte (Latin-1), so that a row's place in it is the same in both and a name with
    an accent takes no more room; _read gives the bytes back before it reads them."""
    with _open(path) as fh:
        return fh.read().decode("latin-1")


def _read(s: str):
    return json.loads(s if s.isascii() else s.encode("latin-1"))


def _floats(xs):
    """Numbers as float64, nan for a missing one and for one filed as text."""
    import numpy as np
    return np.array([None if type(x) is str else x for x in xs] if str in set(map(type, xs)) else xs, dtype=np.float64)


def whole(xs, dtype):
    """A column of numbers as whole ones of that type. One that is missing, has a fraction or is beyond the type is
    refused: a cast would make some other number of it."""
    import numpy as np
    a, i = np.asarray(xs, dtype=np.float64), np.iinfo(dtype)
    if not ((a >= i.min) & (a <= i.max) & (a == np.floor(a))).all():
        raise ValueError(f"a column of whole numbers with one missing, with a fraction, or beyond {np.dtype(dtype)}")
    return a.astype(dtype)


def _skip(t: str, i: int) -> int:
    return _space(t, i).end() if t[i] in " \t\n\r" else i


def _past(t: str, i: int, c: str) -> int:
    """Past the character that has to stand next, and the space after it."""
    i = _skip(t, i)
    if t[i] != c:
        raise json.JSONDecodeError(f"Expecting '{c}'", t, i)
    return _skip(t, i + 1)


def _next(t: str, i: int, close: str) -> int:
    """Where the next value (or key) starts after one that ended at i, or the bracket that closes the whole."""
    i = _skip(t, i)
    if t[i] != close:
        i = _past(t, i, ",")
        if t[i] == close:
            raise json.JSONDecodeError("Expecting value", t, i)
    return i


def _key(t: str, i: int) -> tuple:
    """(the key at i, where its value starts)."""
    if t[i] != '"':
        raise json.JSONDecodeError("Expecting property name enclosed in double quotes", t, i)
    k, j = _scan(t, i)
    return (k if k.isascii() else _read(t[i:j])), _past(t, j, ":")


def _quick(t: str, a: int, keyed: bool, size: int) -> int | None:
    """Where a block that starts at a may end: after the first value past size at which as many brackets have closed as
    opened, or for a table of single values at the first comma past size. None near the table's end, or where none is
    found in REACH times size: a bracket alone in a name can hide it. A bracket or a comma inside a name can put it
    wrong as well, and the text up to there is then not sound JSON."""
    o = t[_key(t, a)[1] if keyed else a]
    if o not in "[{":
        p = t.find(",", a + size)
        return p if p > 0 else None
    c = "]" if o == "[" else "}"
    p = t.find(c, a + size)
    deep = t.count(o, a, p) - t.count(c, a, p) - 1 if p > 0 else -1
    while p > 0 and deep >= 0:                        # under nought: the table itself has closed
        if not deep and t.startswith(",", _space(t, p + 1).end()):
            return p + 1
        if p - a > REACH * size:
            return None
        q = t.find(c, p + 1)
        deep += t.count(o, p, q) - 1
        p = q
    return None


def _slow(t: str, a: int, keyed: bool, size: int) -> int:
    """The same, value by value: right wherever it stands."""
    i = a
    while True:
        _v, e = _scan(t, _key(t, i)[1] if keyed else i)
        n = _skip(t, e)
        if e - a >= size or t[n] != ",":
            return e
        i = _skip(t, n + 1)


class _Held:
    """The text of a table's values in blocks, and the last one read."""
    marks = "[]"

    def __init__(self, plain: bool = False, fields=()):
        self._blocks: list[bytes] = []
        self._plain, self._fields, self._n = plain, tuple(fields), 0
        self._last: tuple = (-1, None)
        self.at: dict = {}                            # {field: an array of each value's own, nan where it has none}
        self.box: Any = None                          # west, south, east, north: an array of each, nan with no corner

    def _named(self, got) -> Any:
        f = self._fields
        if not f:
            return got
        return {k: dict(zip(f, v)) for k, v in got.items()} if type(got) is dict else [dict(zip(f, v)) for v in got]

    def _values(self, b: int) -> Any:
        last = self._last
        if last[0] != b:                              # one tuple put in place whole: two threads can ask at once
            s = self._blocks[b]
            last = (b, self._named(json.loads(s if self._plain else zlib.decompress(s))))
            self._last = last
        return last[1]

    def add(self, s: str, got) -> None:
        """Takes a block: its text, and its values as read from it."""
        b = s.encode("latin-1")
        self._blocks.append(b if self._plain else zlib.compress(b, 1))
        self._n += len(got)

    def __len__(self) -> int:
        return self._n


class Rows(_Held, Sequence):
    """A list held as text."""

    def __init__(self, plain: bool = False, fields=()):
        super().__init__(plain, fields)
        self._first = array("I")                      # the number of the first value in each block

    def add(self, s: str, got) -> None:
        self._first.append(self._n)
        super().add(s, got)

    def _value(self, i: int):
        b = bisect_right(self._first, i) - 1
        return self._values(b)[i - self._first[b]]

    def __getitem__(self, i) -> Any:
        if isinstance(i, slice):
            a, z, step = i.indices(self._n)
            if step != 1:
                return [self._value(j) for j in range(a, z, step)]
            out: list = []
            while a < z:                              # block by block
                b = bisect_right(self._first, a) - 1
                got = self._values(b)[a - self._first[b]:z - self._first[b]]
                out += got
                a += len(got)
            return out
        n = i + self._n if i < 0 else i
        if not 0 <= n < self._n:
            raise IndexError(i)
        return self._value(n)

    def __iter__(self):
        for b in range(len(self._blocks)):
            yield from self._values(b)

    def __eq__(self, other) -> bool:
        """As a list: the same rows in the same order."""
        return isinstance(other, (Rows, list)) and len(self) == len(other) and all(a == b for a, b in zip(self, other))


class Keyed(_Held, Mapping):
    """An object held as text, its keys as they are. A key filed again in a later block is refused, where json.load
    would keep the last: what is kept beside the table has a place for each."""
    marks = "{}"

    def __init__(self, plain: bool = False, fields=()):
        super().__init__(plain, fields)
        self._where: dict[str, int] = {}              # the block each key's value stands in, in the order filed

    def add(self, s: str, got) -> None:
        self._where.update(dict.fromkeys(got, len(self._blocks)))
        super().add(s, got)
        if len(self._where) != self._n:
            raise ValueError("a key stands twice")

    def __getitem__(self, k) -> Any:
        return self._values(self._where[k])[k]

    def many(self, keys) -> dict:
        """{key: its value} for those of the keys that stand here, each block read once."""
        at = {k: self._where[k] for k in keys if k in self._where}
        return {k: self._values(b)[k] for k, b in sorted(at.items(), key=lambda t: t[1])}

    def __contains__(self, k) -> bool:
        return k in self._where

    def __iter__(self):
        return iter(self._where)

    def items(self):
        for b in range(len(self._blocks)):
            yield from self._values(b).items()

    def values(self):
        return (v for _k, v in self.items())


class _Column:
    """A number for each value, or a box, gathered as the blocks are read and made into an array by the ten thousand:
    done for every block's thirty or so, the same work took a tenth of a page's first answer."""
    MANY = 1 << 14

    def __init__(self):
        self._new: list = []
        self._done: list = []

    def add(self, xs: list) -> None:
        self._new += xs
        if len(self._new) >= self.MANY:
            self._take()

    def _take(self) -> None:
        self._done.append(_floats(self._new))
        self._new = []

    def array(self):
        import numpy as np
        if self._new or not self._done:
            self._take()
        return np.concatenate(self._done)


def _corners(v, corners) -> tuple:
    """(west, south, east, north) of a value's corners, nan where it has none."""
    pts = list(corners(v))
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return (min(xs), min(ys), max(xs), max(ys)) if pts else (None,) * 4


def _pack(t: str, i: int, at=(), each=None, plain: bool = False, fields=(), columns: int = 0, numbers: bool = False,
          kept: bool = True, corners=None) -> tuple:
    """(the table that opens at i, held; where it ends)."""
    keyed = t[i] == "{"
    out = (Keyed if keyed else Rows)(plain, fields)
    size = WIDE if columns or numbers or not kept else SMALL if plain else BLOCK
    beside = {f: _Column() for f in at}
    boxes = _Column()
    parts: list = []
    a = _skip(t, i + 1)
    while t[a] != out.marks[1]:
        got, e = None, _quick(t, a, keyed, size)
        if e is not None:
            try:
                got = _read(out.marks[0] + t[a:e] + out.marks[1])
            except ValueError:
                e = None
        if e is None:
            e = _slow(t, a, keyed, size)
            got = _read(out.marks[0] + t[a:e] + out.marks[1])
        if columns or numbers:
            parts.append(_floats(got))
        else:
            if kept:
                out.add(out.marks[0] + t[a:e] + out.marks[1], got)
            got = out._named(got)
            for f, xs in beside.items():
                xs.add([v.get(f) if type(v) is dict else v and v[f] for v in (got.values() if keyed else got)])
            if corners is not None:
                boxes.add([_corners(v, corners) for v in (got.values() if keyed else got)])
            if each is not None:
                each(got)
        a = _next(t, e, out.marks[1])
    if columns or numbers or beside or corners is not None:
        import numpy as np
        if numbers:
            return (np.concatenate(parts) if parts else np.zeros(0)), a + 1
        if columns:
            if any(x.ndim != 2 or x.shape[1] < columns for x in parts):
                raise ValueError(f"a row with fewer than {columns} numbers")
            return ([np.concatenate([x[:, c] for x in parts]) if parts else np.zeros(0) for c in range(columns)]), a + 1
        out.at = {f: xs.array() for f, xs in beside.items()}
        if corners is not None:
            out.box = boxes.array().reshape(-1, 4).T
    return out, a + 1


def _names(t: str, root: dict, fields):
    """The names of a table's places: as given, or as the store lists them at the path given, read by now where they
    stand before the table and else from the whole."""
    if not isinstance(fields, str):
        return fields
    first, *more = fields.split("/")
    v: Any = root if first in root else _read(t)
    for k in (first, *more):
        v = (v or {}).get(k)
    return v or ()


def _value(t: str, i: int, here: tuple, want: dict, root: dict | None = None) -> tuple:
    """(the value that opens at i, where it ends): packed where its keys so far are a table's, read otherwise. No
    closure over the text: one that called itself would keep all of it until the next garbage collection."""
    ws = {w: o for w, o in want.items() if len(w) >= len(here) and all(a in ("*", b) for a, b in zip(w, here))}
    for w, o in ws.items():
        if here and len(w) == len(here):
            if t[i] in "[{":
                return _pack(t, i, **{**o, "fields": _names(t, root or {}, o.get("fields", ()))})
            if t.startswith("null", i):
                return _pack("[]", 0, **{**o, "fields": ()})[0], i + 4
    if not ws or t[i] != "{":
        v, e = _scan(t, i)
        return (v if t[i:e].isascii() else _read(t[i:e])), e
    out: dict = {}
    root = out if root is None else root
    i = _skip(t, i + 1)
    while t[i] != "}":
        k, a = _key(t, i)
        out[k], e = _value(t, a, here + (k,), want, root)
        i = _next(t, e, "}")
    return out, i + 1


def ringed(v: dict) -> list:
    """The corners of a value's rings: load's corners, for a value filed with its outline alone."""
    return [q for ring in v.get("rings") or [] for q in ring]


def boxed(v: dict) -> list:
    """The two corners of the bbox a value is filed with: load's corners, for one that has it."""
    b = v.get("bbox")
    return [b[:2], b[2:]] if b else []


def _none(rows, option: str) -> list:
    """What a search finds in a table the store does not have. One with rows read without that option is refused: it
    cannot be searched, and an empty answer would say that nothing lies there."""
    if rows:
        raise ValueError(f"a table searched by its {option} and read without them")
    return []


def touching(rows, west: float, south: float, east: float, north: float) -> list:
    """Which of a list's values, by number and in order, lie in a box (load's corners) that meets this one; [] for a
    table the store does not have (None, or an empty one in its place)."""
    if getattr(rows, "box", None) is None:
        return _none(rows, "corners")
    w, s, e, n = rows.box
    return ((w <= east) & (e >= west) & (s <= north) & (n >= south)).nonzero()[0].tolist()


def close(rows, lat: float, lon: float, dlat: float, dlon: float) -> list:
    """The same for a list's values whose own lat and lon (load's at) lie no more than so many degrees off."""
    if not getattr(rows, "at", None):
        return _none(rows, "places")
    return ((abs(rows.at["lat"] - lat) <= dlat) & (abs(rows.at["lon"] - lon) <= dlon)).nonzero()[0].tolist()


def properties(path: str) -> list:
    """The properties of every feature of a GeoJSON file, in the order filed; its coordinates are left out before it is
    read, for they are nearly all of it. A name cannot be taken for one: a quotation mark inside it stands behind a
    stroke."""
    fc = _read(_COORDINATES.sub('"coordinates":null', text(path)))
    return [f.get("properties") or {} for f in (fc or {}).get("features") or []]


def head(path: str, key: str = "meta"):
    """The value a store gives for a key, read from the top of the file where it stands first, else from the whole."""
    with _open(path) as fh:
        t = fh.read(1 << 20).decode("latin-1")
    try:
        k, i = _key(t, _past(t, 0, "{"))
        if k == key:
            _v, e = _scan(t, i)
            return _read(t[i:e])
    except (IndexError, ValueError):
        pass
    return load(path).get(key)


@contextlib.contextmanager
def steady():
    """For a process that reads many stores in a row, as the portal does when it starts. Python's cycle collector is
    held off meanwhile: each time enough new objects have come it walks every one held, and it finds nothing to free
    among them (3 of the 20 seconds the 143 site lines take a fresh process, 2026-12-26). What is held at the end is
    set aside from it for good, so that no later request stops a second for the same walk, and the memory the reading
    alone used goes back to the system."""
    on = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        gc.collect()
        gc.freeze()
        if on:
            gc.enable()
        try:
            ctypes.CDLL(None).malloc_trim(0)
        except (AttributeError, OSError, TypeError):
            pass                                  # a system without it (Windows) keeps the memory for its own next use


def load(path: str, *tables, **options):
    """The store at path as json.load gives it, but for the tables named, which come as Rows or Keyed, and an empty
    one for a table filed as null; {} for a store that holds nothing. A table inside another object is named with its
    keys joined by "/", a "*" for any key ("cycles/*"); a table with options of its own as {name: {option: value}}.
    The options:

    at       the numbers kept in arrays beside the table, by field (its .at), nan where a value has none
    each     called with every block of the table's values as it is read, a list or an object of them
    corners  gives a value's corners, [x, y] each: the box they lie in is kept beside the table (its .box; touching)
    plain    small blocks of the text as it is: larger, and quicker for a table a page reads by the hundred
    fields   for a table whose values are lists: the names of their places, and each comes as an object of them; or
             where the store itself lists the names ("meta/fields")
    kept     False for a table only at and each read: its text is not held, and it comes empty
    numbers  for a list of numbers: it comes as one array, nan for null
    columns  for a list of lists of numbers: how many each has, and the table comes as that many arrays, nan for null"""
    want: dict = {}
    for x in tables:
        want.update({tuple(k.split("/")): o for k, o in ({x: options} if isinstance(x, str) else x).items()})
    t = text(path)
    try:
        v, end = _value(t, _skip(t, 0), (), want)
    except IndexError:
        raise ValueError(f"{path} ends before its JSON does") from None
    if _space(t, end).end() != len(t):
        raise json.JSONDecodeError("Extra data", t, end)
    return v or {}
