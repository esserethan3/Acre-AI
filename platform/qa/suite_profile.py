#!/usr/bin/env python3
"""Time the ETL suite block by block, in one ordinary run of it (2026-12-13).

    python3 platform/qa/suite_profile.py OUT.json [SUITE.py]        # SUITE.py: platform/etl/test_etl.py
    python3 platform/qa/suite_profile.py --self-test

WHAT IT DOES. The suite is one long script, and its blocks open with a header comment (`# ---- title`). A copy of its
source is given one statement after each header that stands at the top level, and the copy is run as the suite
itself: as `__main__`, with the suite's own path as its `__file__` and its directory first on `sys.path`, from the
directory this was started in. Nothing a check reads is changed. A header is taken only where the tokenizer finds a
comment (not a line of a string) at the left margin, outside every bracket and every indented block, and not before
an `else`, `elif`, `except` or `finally`.

WHAT IT RECORDS, each as it happens, since the suite ends in `os._exit`:
  - each block's seconds, and the process's resident memory as it begins (/proc/self/statm);
  - each `release_stores()` call: the memory before and after, and its seconds (the name is wrapped at the first
    header after the suite defines it);
  - `json.load`'s and `packedrows.load`'s calls and seconds by file, which is where the stores are parsed (the second's
    from the first header after the suite has imported it).
OUT.json holds them: `total_s`, `exit`, `blocks` ([{line, title, seconds, rss_mb}]), `releases` ([{line, before_mb,
after_mb, seconds}]) and `loads` ([[file, calls, seconds]], the slowest first). The slowest blocks, the releases'
total and the files read most are printed to stderr as the suite ends. A run under it takes the suite's own time: the
marks cost microseconds.

It runs the whole suite, so it is not run beside `checks.sh` or another run of the suite.
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tokenize

HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = os.path.join(os.path.dirname(HERE), "etl", "test_etl.py")
HEADER = re.compile(r"^# -{3,} (.*?)[ -]*$")
NOT_BEFORE = {"else", "elif", "except", "finally"}
MARK = "_suite_profile_mark"


def headers(source: str) -> list[tuple[int, str]]:
    """(line number from 1, title) of each header comment a statement can follow: at the left margin, outside every
    bracket and indented block, and not before a clause that continues the statement above it."""
    out: list[tuple[int, str]] = []
    depth = indent = 0
    pending: list[tuple[int, str]] = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.INDENT:
            indent += 1
        elif tok.type == tokenize.DEDENT:
            indent -= 1
        elif tok.type == tokenize.OP and tok.string in "([{":
            depth += 1
        elif tok.type == tokenize.OP and tok.string in ")]}":
            depth -= 1
        if tok.type == tokenize.COMMENT:
            m = HEADER.match(tok.line.rstrip("\n")) if tok.start[1] == 0 else None
            if m and depth == 0:
                pending.append((tok.start[0], m.group(1)))    # judged by the next statement: its indent says where
            continue
        if tok.type in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
            continue
        if pending and indent == 0 and depth == (1 if tok.string in "([{" and tok.type == tokenize.OP else 0) \
                and tok.start[1] == 0 and tok.string not in NOT_BEFORE:
            out.extend(pending)
        pending = []
    return out


def marked(source: str) -> tuple[str, int]:
    """The source with a mark after each header, and how many were written."""
    lines = source.split("\n")
    heads = headers(source)
    for line, title in reversed(heads):
        lines.insert(line, f"{MARK}({line}, {title[:110]!r})")
    return "\n".join(lines), len(heads)


def _rss_mb() -> float | None:
    try:
        with open("/proc/self/statm", encoding="ascii") as fh:
            return round(int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576, 1)
    except (OSError, ValueError, IndexError):
        return None


def summary(marks: list, releases: list, loads: dict, end: float, code) -> dict:
    blocks = [{"line": ln, "title": title, "rss_mb": rss,
               "seconds": round((marks[k + 1][0] if k + 1 < len(marks) else end) - t, 3)}
              for k, (t, ln, title, rss) in enumerate(marks)]
    return {"total_s": round(end - marks[0][0], 1), "exit": code, "blocks": blocks, "releases": releases,
            "loads": sorted(([f, n, round(s, 2)] for f, (n, s) in loads.items()), key=lambda r: -r[2])}


def say(d: dict, top: int = 30) -> str:
    out = [f"the suite ran {d['total_s']:,.1f} s in {len(d['blocks'])} blocks and left with {d['exit']}"]
    rel = d["releases"]
    if rel:
        idle = sum(1 for r in rel if r["before_mb"] == r["after_mb"])
        out.append(f"release_stores(): {len(rel)} calls, {sum(r['seconds'] for r in rel):,.1f} s; {idle} of them left "
                   "the process the size they found it")
    rss = [b["rss_mb"] for b in d["blocks"] if b["rss_mb"] is not None]
    if rss:
        out.append(f"resident memory at a block's start: {max(rss):,.0f} MB at the most")
    calls = sum(r[1] for r in d["loads"])
    out.append(f"json.load and packedrows.load: {calls:,} calls, {sum(r[2] for r in d['loads']):,.1f} s")
    for b in sorted(d["blocks"], key=lambda b: -b["seconds"])[:top]:
        out.append(f"{b['seconds']:8.1f} s  line {b['line']:>6}  {b['title'][:100]}")
    for f, n, s in d["loads"][:12]:
        out.append(f"{s:8.1f} s  {n:5d} loads  {f[-90:]}")
    return "\n".join(out)


def run(out_path: str, suite: str) -> None:
    os.environ["ACRE_SUITE_RUNS"] = "1"                                   # the one long script (suite_runs.py)
    with open(suite, encoding="utf-8") as fh:
        source, n = marked(fh.read())
    code = compile(source, suite, "exec")
    marks: list = []
    releases: list = []
    loads: dict = {}
    g: dict = {"__name__": "__main__", "__file__": suite}

    def write(code_) -> None:
        d = summary(marks, releases, loads, time.perf_counter(), code_)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1)
        sys.stdout.flush()
        sys.stderr.write("\n" + say(d) + "\n")
        sys.stderr.flush()

    def mark(line: int, title: str) -> None:
        marks.append((time.perf_counter(), line, title, _rss_mb()))
        real = g.get("release_stores")
        if callable(real) and not getattr(real, "_profiled", False):
            def release(*names):
                before, t = _rss_mb(), time.perf_counter()
                got = real(*names)
                releases.append({"line": marks[-1][1], "before_mb": before, "after_mb": _rss_mb(),
                                 "seconds": round(time.perf_counter() - t, 3)})
                return got
            release._profiled = True                                       # type: ignore[attr-defined]
            g["release_stores"] = release
        packed = sys.modules.get("packedrows")
        if packed is not None and not packers:
            packers.append((packed, packed.load))
            setattr(packed, "load", timed(packed.load, str))

    real_load, real_exit = json.load, os._exit
    packers: list = []                                                     # (packedrows, its own load), once wrapped

    def name_of(fh) -> str:
        name = getattr(fh, "name", None)
        if not isinstance(name, str):
            inner = getattr(fh, "buffer", None) or getattr(fh, "fileobj", None)
            name = getattr(inner, "name", None) or getattr(getattr(inner, "fileobj", None), "name", None)
        return str(name)

    def timed(real, called):
        """A reader that keeps its calls and their seconds under the name of the file it is given."""
        def load(first, *a, **k):
            t = time.perf_counter()
            try:
                return real(first, *a, **k)
            finally:
                e = loads.setdefault(called(first), [0, 0.0])
                e[0] += 1
                e[1] += time.perf_counter() - t
        return load

    def leave(code_=0):
        write(code_)
        real_exit(code_)

    json.load, os._exit = timed(real_load, name_of), leave
    g[MARK] = mark
    sys.argv = [suite]
    sys.path.insert(0, os.path.dirname(os.path.abspath(suite)))
    marks.append((time.perf_counter(), 0, "(the top)", _rss_mb()))
    left = 0
    try:
        exec(code, g)
    except SystemExit as e:
        left = e.code
    finally:
        json.load, os._exit = real_load, real_exit
        for module, load in packers:
            setattr(module, "load", load)
    write(left)
    if left:
        raise SystemExit(left)


# ---------------------------------------------------------------- the self-test, on a suite written here

_PACKED = '''import json
def load(path, *tables):
    with open(path, encoding="utf-8") as fh:
        return json.loads(fh.read())
'''
_SUITE = '''import json, os, packedrows, sys, time
calls = []
# -------------------- the first block
def release_stores(*names):
    calls.append(names)
    return 0
x = json.load(open(os.path.join(os.path.dirname(__file__), "tiny.json")))
time.sleep(0.06)
# -------------------- the second block ----
fixture = """
# -------------------- a line of a string, not a header
"""
release_stores("a")
packedrows.load(os.path.join(os.path.dirname(__file__), "tiny2.json"), "n")
rows = [1,
# -------------------- inside a bracket
        2]
if x["n"] == 1:
    # -------------------- indented, in a block
    pass
if x["n"] == 1:
# -------------------- at the margin, yet inside a block
    pass
# -------------------- before an else
else:
    pass
def f():
    return 1
# -------------------- a header before an indented comment
    # the function above is over; this comment belongs to no block
# ---- a short header counts too
print("the made-up suite ran", len(fixture), len(rows), f(), len(calls), __name__, os.path.basename(__file__))
sys.stdout.flush()
os._exit(3 if "--fail" in os.environ.get("MADE_UP", "") else 0)
'''


def self_test(quiet: bool = False) -> int:
    fails: list[str] = []

    def ok(cond: bool, what: str, got: object = None) -> None:
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    heads = headers(_SUITE)
    ok([t for _n, t in heads] == ["the first block", "the second block", "a header before an indented comment",
                                  "a short header counts too"],
       "a header is a comment at the left margin and the top level: not a string's line, not inside a bracket or a "
       "block, not before an else", heads)
    src, n = marked(_SUITE)
    ok(n == 4 and src.count(MARK + "(") == 4 and compile(src, "made-up", "exec") is not None
       and src.split("\n")[3] == f"{MARK}(3, 'the first block')",
       "a mark is written after each such header, and the marked source compiles")
    with tempfile.TemporaryDirectory(prefix="suite_profile_") as d:
        suite, out = os.path.join(d, "made_up_suite.py"), os.path.join(d, "out.json")
        with open(suite, "w", encoding="utf-8") as fh:
            fh.write(_SUITE)
        with open(os.path.join(d, "packedrows.py"), "w", encoding="utf-8") as fh:
            fh.write(_PACKED)
        for name in ("tiny.json", "tiny2.json"):
            with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                json.dump({"n": 1}, fh)
        alone = subprocess.run([sys.executable, "-B", suite], capture_output=True, text=True, timeout=120)
        r = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), out, suite], capture_output=True,
                           text=True, timeout=120)
        got = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {}
        blocks = got.get("blocks") or []
        ok(alone.returncode == 0 and r.returncode == 0 and r.stdout == alone.stdout and got.get("exit") == 0
           and r.stdout.startswith("the made-up suite ran ")
           and r.stdout.endswith(" 2 1 1 __main__ made_up_suite.py\n"),
           "the suite prints under the marks what it prints alone, a string's lines untouched, and leaves as it would",
           r.stdout[-200:])
        ok([b["title"] for b in blocks] == ["(the top)", "the first block", "the second block",
                                            "a header before an indented comment", "a short header counts too"]
           and blocks[1]["seconds"] >= 0.06 > blocks[2]["seconds"] and blocks[1]["line"] == 3
           and abs(sum(b["seconds"] for b in blocks) - got["total_s"]) < 0.2,
           "each block's seconds are its own, and they sum to the run's", blocks)
        ok(len(got.get("releases") or []) == 1 and got["releases"][0]["line"] == 9
           and sorted((os.path.basename(f), n) for f, n, _s in got.get("loads") or []) == [
               ("tiny.json", 1), ("tiny2.json", 1)],
           "the one release and the two stores read, one of them by packedrows, are recorded, the release under its "
           "block", [got.get("releases"), got.get("loads")])
        ok("release_stores(): 1 calls" in r.stderr and "json.load and packedrows.load: 2 calls" in r.stderr,
           "the summary is printed as the suite ends, though it ends in os._exit")
        r2 = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), out, suite], capture_output=True,
                            text=True, timeout=120, env={**os.environ, "MADE_UP": "--fail"})
        ok(r2.returncode == 3 and json.load(open(out, encoding="utf-8")).get("exit") == 3,
           "a suite that leaves with a failure leaves with it here too")
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's checks "
              f"{'hold' if not fails else 'fail: ' + '; '.join(fails)}")
    return len(fails)


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    if len(argv) not in (2, 3):
        raise SystemExit((__doc__ or "").split("\n\n")[1])
    run(argv[1], argv[2] if len(argv) > 2 else SUITE)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
