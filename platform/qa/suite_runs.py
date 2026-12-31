#!/usr/bin/env python3
"""Run the ETL suite as several runs side by side (2026-12-31).

    python3 platform/etl/test_etl.py                                # begins them itself, where the machine has room
    ACRE_SUITE_RUNS=1 python3 platform/etl/test_etl.py              # as the one long script that it is
    python3 platform/qa/suite_runs.py --seconds OUT.json            # the suite, and each block's seconds in a file
    python3 platform/qa/suite_runs.py --cuts OUT.json               # where to cut the file, by those seconds
    python3 platform/qa/suite_runs.py --self-test

WHY. The suite is the longest step of checks.sh and of the CI job: 12.8 of 28.5 minutes on 2026-12-31, in a job that is
stopped at 30. It is one long script, and it used one of the machine's four processors.

HOW. The script is a row of blocks: a block opens with a header comment (`# ---- title`) or with a statement that prints
a title. A run takes a stretch of neighbouring blocks (CUTS) and before it, in the file's order, the earlier blocks that
the stretch needs. Which those are is read off what Python's own compiler makes of each block: the names that it reads
before it makes them, the names that it makes, fills or adds to, and the names that its functions read when they are
called. A block needs the last block before it that made a name it reads, and what that one needs in turn. Every run is
a process of its own and is the suite as it ever was: `__main__`, with the suite's path as its `__file__`.

WHAT IS PRINTED is what the one long script prints, in its order. What the earlier blocks print in a run that only needs
them is left out, since their own run prints it, but where a check fails in them or they break off. Every run's failures
count. A run that ended early, or without a word, is a failure too.

WHAT IT CANNOT SEE: that a block leaves something behind which has no name in the suite (a module's attribute set and
not put back, a variable of the environment) and that a later block of another run counts on it. Such a pair shows
itself: the check fails in the runs side by side and passes in the one long script. Mend the block that leaves it.

THE TREE IS LEFT ALONE. Two runs share it, so a block that writes a file of the tree, even one that puts it back, can
meet another run as that one reads it. A file that changed while the suite ran is therefore a failure, by its name: let
the block write into a folder of its own (tempfile).
"""
from __future__ import annotations

import __future__ as future
import ast
import builtins
import dis
import json
import marshal
import os
import re
import subprocess
import sys
import tempfile
import time
import types
from collections.abc import Iterator
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = os.path.join(os.path.dirname(HERE), "etl", "test_etl.py")
HEADER = re.compile(r"^# -{3,} (.*?)[ -]*$")
# The titles at which the second, third and fourth run begin, for two, three and four runs (--cuts makes them anew).
CUTS: dict[int, tuple[str, ...]] = {
    2: ("plugs set against the W-3's usable water (2026-11-12)",),
    3: ("round 7, step 62: the ellipsoid, and positions as their sources give them",
        "the memos' heads say what the record holds (2026-12-16)"),
    4: ("build_pws_compliance / pwscompliance: a violation is a record, an open one is a statement about the record, "
        "and every code is EPA's word",
        "plugs set against the W-3's usable water (2026-11-12)",
        "stores held packed (2026-12-25)")}
MB_A_RUN = 3000                                                     # four held 1,900 to 3,500 each, 10,800 in all
FILLS = {"append", "add", "update", "extend", "setdefault", "insert", "pop", "clear", "remove", "discard"}
AT_ONCE = {"<listcomp>", "<setcomp>", "<dictcomp>", "<genexpr>", "<lambda>"}
OPTIMIZED = 1                                                       # the flag of a function's code, not of a class's


class Piece:
    """Statements of the suite at the left margin that are run together: an import statement by itself, or a block's
    statements between two of them. A block opens with the piece that has its title."""

    def __init__(self, line: int, block: int, title: str | None = None, alone: bool = False) -> None:
        self.line, self.block, self.title, self.alone = line, block, title, alone
        self.body: list[ast.stmt] = []
        self.code: types.CodeType | None = None
        self.reads: set[str] = set()
        self.makes: set[str] = set()
        self.late: dict[str, set[str]] = {}                         # a function -> the names it reads when called
        self.needs: set[int] = set()                                # the earlier pieces, by their place, and theirs


def _printed(stmt: ast.stmt) -> str | None:
    """The title that a statement prints: print("…") of one text that is not indented. None for another statement."""
    call = stmt.value if isinstance(stmt, ast.Expr) else None
    if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "print"
            and len(call.args) == 1 and isinstance(call.args[0], ast.Constant)
            and isinstance(call.args[0].value, str)):
        text = call.args[0].value.strip("\n")
        if text and not text.startswith(" "):
            return text.split("\n")[0]
    return None


def _outside(body: list[ast.stmt]) -> Iterator[ast.AST]:
    """Every node of the statements that is not inside a function or a class."""
    todo: list[ast.AST] = list(body)
    while todo:
        n = todo.pop()
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            yield n
            todo.extend(ast.iter_child_nodes(n))


def _filled(body: list[ast.stmt]) -> set[str]:
    """The names whose value is filled or added to where it stands: x["a"] = 1, x.append(…), x["a"].update(…)."""
    out: set[str] = set()
    for n in _outside(body):
        at = n.value if isinstance(n, ast.Subscript) and not isinstance(n.ctx, ast.Load) else (
            n.func.value if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in FILLS
            else None)
        while isinstance(at, ast.Subscript):
            at = at.value
        if isinstance(at, ast.Name):
            out.add(at.id)
    return out


def _folders(body: list[ast.stmt], known: set[str]) -> set[str]:
    """The names given to a folder that the suite makes for itself, or to a path in one: x = mkdtemp(), join(x, "a")."""
    out: set[str] = set()
    for n in sorted((n for n in _outside(body) if isinstance(n, ast.Assign)), key=lambda n: n.lineno):
        of = [n.value] if not isinstance(n.value, ast.Tuple) else n.value.elts
        for v in of:
            call = getattr(v.func, "attr", getattr(v.func, "id", "")) if isinstance(v, ast.Call) else ""
            if call in ("mkdtemp", "mkstemp") or (
                    (call == "join" or isinstance(v, (ast.Name, ast.JoinedStr, ast.BinOp)))
                    and any(isinstance(x, ast.Name) and x.id in known | out for x in ast.walk(v))):
                out |= {x.id for target in n.targets for x in ast.walk(target) if isinstance(x, ast.Name)}
    return out


def _called(code: types.CodeType) -> set[str]:
    """The names of the suite that a function reads when it is called, and those of the functions inside it."""
    out = {i.argval for i in dis.get_instructions(code) if i.opname in ("LOAD_GLOBAL", "LOAD_NAME")}
    for inner in code.co_consts:
        if isinstance(inner, types.CodeType):
            out |= _called(inner)
    return out


def _names(b: Piece) -> None:
    """The names that a piece reads before it makes them, those it makes, and those its functions read when called."""
    assert b.code is not None
    held: set[str] = set()                                          # what the lambdas read that no name holds yet
    for i in dis.get_instructions(b.code):
        if i.opname == "LOAD_NAME":
            if i.argval not in b.makes:
                b.reads.add(i.argval)
        elif i.opname == "STORE_NAME":
            b.makes.add(i.argval)
            if held:
                b.late.setdefault(i.argval, set()).update(held)
                held = set()
        elif i.opname == "LOAD_CONST" and isinstance(i.argval, types.CodeType):
            inner = _called(i.argval)
            if i.argval.co_name in AT_ONCE or not i.argval.co_flags & OPTIMIZED:
                b.reads |= inner - b.makes
            if i.argval.co_name == "<lambda>":
                held |= inner
            elif i.argval.co_name not in AT_ONCE:
                b.late.setdefault(i.argval.co_name, set()).update(inner)


def pieces(source: str) -> list[Piece]:
    """The suite's statements at the left margin in pieces, in the file's order."""
    lines = source.split("\n")
    out = [Piece(1, 0, "(the top)")]
    end = 0
    for stmt in ast.parse(source).body:
        heads = [m.group(1) for ln in lines[end:stmt.lineno - 1] if (m := HEADER.match(ln))]
        title = heads[-1] if heads else _printed(stmt)
        alone = isinstance(stmt, (ast.Import, ast.ImportFrom))
        if title is not None:
            out.append(Piece(stmt.lineno, out[-1].block + 1, title, alone))
        elif alone != out[-1].alone or alone:
            out.append(Piece(stmt.lineno, out[-1].block, None, alone))
        out[-1].body.append(stmt)
        end = stmt.end_lineno or stmt.lineno
    return out


def read(source: str, path: str) -> list[Piece]:
    """The suite's pieces, each compiled, with the earlier ones that it needs: the last that made or filled a name it
    reads, or that a function it may call reads; the last that used a folder of the suite's own that it uses; the
    pieces of its own block before it but the imports; and what those need."""
    out = pieces(source)
    maker: dict[str, int] = {}
    late: dict[str, set[str]] = {}
    folders: set[str] = set()
    modules: set[str] = set()                                       # os.remove(…) adds nothing to os
    known = set(dir(builtins))
    for k, b in enumerate(out):
        b.code = compile(ast.Module(body=b.body, type_ignores=[]), path, "exec",
                         flags=future.annotations.compiler_flag, dont_inherit=True)
        _names(b)
        todo = list(b.reads - known) + [x for names in b.late.values() for x in names - b.makes - known]
        folders |= _folders(b.body, folders)
        modules -= b.makes
        modules |= {(a.asname or a.name).split(".")[0] for n in _outside(b.body) if isinstance(n, ast.Import)
                    for a in n.names}
        b.makes |= (_filled(b.body) - modules) | (b.reads & folders)
        seen: set[str] = set()
        while todo:
            x = todo.pop()
            if x in seen:
                continue
            seen.add(x)
            if x in maker:
                b.needs |= {maker[x]} | out[maker[x]].needs
            todo += [y for y in late.get(x, ()) if y not in b.makes]
        if not b.alone:
            for i in range(k - 1, -1, -1):
                if out[i].block != b.block:
                    break
                if not out[i].alone:
                    b.needs |= {i} | out[i].needs
        for x in b.makes:                                           # a function added to is still the function it was
            maker[x], late[x] = k, b.late.get(x, late.get(x, set()) if x in b.reads else set()) - known
    return out


# ---------------------------------------------------------------- one run

def play(plan: str) -> None:
    """One run, in a process of its own: the earlier blocks it needs, then its stretch; its figures in a file."""
    with open(plan, "rb") as fh:
        run = marshal.load(fh)
    suite = run["suite"]
    began = time.perf_counter()
    main = types.ModuleType("__main__")
    main.__file__ = suite
    kept = sys.modules["__main__"]                                  # so that this module's own names live on
    sys.modules["__main__"] = main
    sys.argv = [suite]
    sys.path[0] = os.path.dirname(suite)
    if run["first"]:                                                # the folders that the blocks before put there
        sys.path += [os.path.join(os.path.dirname(HERE), x) for x in ("bulk", "portal", "qa")]
    space = main.__dict__
    timed: list[list] = []
    at: dict[str, Any] = {"place": None, "in_range": False}
    real_exit = os._exit

    def close(code: Any) -> None:
        sys.stdout.flush()
        sys.stderr.flush()
        with open("/proc/self/status", encoding="ascii") as fh:
            peak = next((int(ln.split()[1]) // 1024 for ln in fh if ln.startswith("VmHWM")), 0)
        with open(run["result"], "w", encoding="utf-8") as fh:
            json.dump({"exit": code, "fails": space.get("_fails"), "seconds": round(time.perf_counter() - began, 1),
                       "peak_mb": peak, "last": at["place"], "blocks": timed}, fh)

    def leave(code: int = 0) -> None:
        if os.getpid() == pid:
            timed.append([at["place"], round(time.perf_counter() - at["since"], 3)])
            close(code)
        real_exit(code)

    pid = os.getpid()
    os._exit = leave                                                # type: ignore[assignment]
    out = os.open(run["said"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    before = os.open(run["before"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    os.dup2(before, 1)
    os.dup2(before, 2)
    left: Any = 0
    try:
        for place, code in run["blocks"]:
            if place >= run["first"] and not at["in_range"]:
                at["in_range"] = True
                sys.stdout.flush()
                sys.stderr.flush()
                os.dup2(out, 1)
                os.dup2(out, 2)
            at["place"], at["since"] = place, time.perf_counter()
            exec(code, space)
            timed.append([place, round(time.perf_counter() - at["since"], 3)])
    except SystemExit as e:
        left = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
    except BaseException:
        import traceback
        traceback.print_exc()
        left = 1
    import atexit
    atexit._run_exitfuncs()
    if not left and space.get("_fails"):
        print(f"{len(space['_fails'])} FAILED")
        left = 1
    close(left)
    del kept
    real_exit(left)


# ---------------------------------------------------------------- the runs side by side

def runs_here() -> int:
    """How many runs this machine has room for: ACRE_SUITE_RUNS where it is set, else at most four, one a processor,
    each with MB_A_RUN of free memory; one where the memory cannot be read."""
    said = os.environ.get("ACRE_SUITE_RUNS", "")
    if said.isdigit() and int(said) > 0:
        return int(said)
    try:
        with open("/proc/meminfo", encoding="ascii") as fh:
            free = next(int(ln.split()[1]) // 1024 for ln in fh if ln.startswith("MemAvailable"))
        return max(1, min(4, len(os.sched_getaffinity(0)), free // MB_A_RUN))
    except (OSError, ValueError, StopIteration, AttributeError):
        return 1


def stretches(row: list[Piece], n: int) -> list[tuple[int, int]]:
    """The first and the last piece, plus one, of each of n runs: cut at CUTS, or into equal numbers of blocks where a
    title of it is not found once."""
    opens = [k for k, b in enumerate(row) if b.title is not None]
    titles = [row[k].title for k in opens]
    cut = CUTS.get(n, ())
    if len(cut) == n - 1 and all(titles.count(t) == 1 for t in cut):
        at = [opens[titles.index(t)] for t in cut]
    else:
        at = [opens[min(round(k * len(opens) / n), len(opens) - 1)] for k in range(1, n)]
    ends = [0, *at, len(row)]
    return list(zip(ends, ends[1:])) if ends == sorted(set(ends)) else [(0, len(row))]


def misnamed(titles: list[str | None], cuts_at: dict[int, tuple[str, ...]]) -> list[str]:
    """What is wrong with the titles in CUTS: each is to be the title of one block."""
    return [f"CUTS names a block of which the suite has {titles.count(t)}, not one: {t!r}. Cut the file anew "
            "(--seconds, then --cuts)" for cut in cuts_at.values() for t in cut if titles.count(t) != 1]


def cuts(seconds: list[float], needs: list[set[int]], opens: list[int], n: int) -> list[tuple[int, float]]:
    """Where to cut a row of pieces into n runs so that the longest takes as little as it can, at the pieces that open a
    block: each run's first piece and its seconds, those of the earlier pieces that it needs with them."""
    ends = [*opens[1:], len(seconds)]

    def reach(cap: float) -> list[tuple[int, float]] | None:
        out, k = [], 0
        for _run in range(n):
            taken: set[int] = set()
            first, total = k, 0.0
            while k < len(opens):
                more = set(range(opens[k], ends[k])).union(*(needs[i] for i in range(opens[k], ends[k]))) - taken
                cost = sum(seconds[i] for i in more)
                if total + cost > cap:
                    break
                taken |= more
                total += cost
                k += 1
            out.append((opens[first] if first < len(opens) else len(seconds), total))
        return out if k == len(opens) else None

    low, high = 0.0, sum(seconds) + 1.0
    for _step in range(30):
        mid = (low + high) / 2
        low, high = (low, mid) if reach(mid) else (mid, high)
    return reach(high) or []


def changed(root: str, since: float) -> list[str]:
    """What has changed under a folder since a moment, by path: the files, and the folders without a module in which a
    file was made or removed. (Beside a module Python itself makes a folder, for the module's compiled form.)"""
    out = []
    for at, folders, files in os.walk(root):
        folders[:] = [x for x in folders if x not in (".git", "__pycache__")]
        if not any(x.endswith(".py") for x in files) and os.stat(at).st_ctime > since:
            out.append(os.path.relpath(at, root) + os.sep)
        for x in files:
            try:
                if os.lstat(os.path.join(at, x)).st_ctime > since:
                    out.append(os.path.relpath(os.path.join(at, x), root))
            except FileNotFoundError:
                continue
    return sorted(out)


def side_by_side(suite: str, n: int, show: Any = None) -> dict:
    """Runs the suite in n runs; prints what they print, in the file's order; returns the figures of each and "exit"."""
    show = show or (lambda text: (sys.stdout.write(text), sys.stdout.flush()))
    since, root = time.time(), os.path.dirname(suite)
    if suite == SUITE:
        root = os.path.dirname(os.path.dirname(HERE))
    with open(suite, encoding="utf-8") as fh:
        row = read(fh.read(), suite)
    parts = stretches(row, n)
    wrong = misnamed([b.title for b in row], CUTS if suite == SUITE else {})
    with tempfile.TemporaryDirectory(prefix="suite_runs_") as d:
        runs = []
        for k, (a, b) in enumerate(parts):
            wanted = sorted(set(range(a, b)).union(*(row[i].needs for i in range(a, b))))
            run = {"suite": suite, "first": a, "end": b, "blocks": [(i, row[i].code) for i in wanted],
                   **{w: os.path.join(d, f"{w}{k}") for w in ("plan", "said", "before", "result")}}
            with open(run["plan"], "wb") as fh:
                marshal.dump(run, fh)
            runs.append({**run, "blocks": wanted})
        for b_ in row:
            b_.code, b_.body = None, []
        flags = ["-B"] if sys.flags.dont_write_bytecode else []
        going = [subprocess.Popen([sys.executable, *flags, os.path.abspath(__file__), "--play", run["plan"]],
                                  env={**os.environ, "ACRE_SUITE_RUNS": "1"}) for run in runs]
        done = []
        try:
            for k, (run, p) in enumerate(zip(runs, going)):
                at = 0
                while True:
                    ended = p.poll() is not None
                    if os.path.exists(run["said"]):
                        with open(run["said"], encoding="utf-8", errors="replace", newline="") as fh:
                            fh.seek(at)
                            text = fh.read()
                            at = fh.tell()
                        if text:
                            show(text)
                    if ended:
                        break
                    time.sleep(0.2)
                got: dict = {}
                if os.path.exists(run["result"]):
                    with open(run["result"], encoding="utf-8") as fh:
                        got = json.load(fh)
                early = [x for x in got.get("fails") or []]
                title = str(row[run["first"]].title)
                here = f"run {k + 1} of {len(runs)}, from line {row[run['first']].line:,} ({title[:60]})"
                if p.returncode or not got or got["exit"] or got["last"] != run["blocks"][-1]:
                    wrong.append(f"{here}: it left with {p.returncode}, in the block at line "
                                 f"{row[got['last']].line if got.get('last') is not None else 0:,}; {len(early)} "
                                 f"checks failed")
                    if got.get("last") is None or got["last"] < run["first"] or early:
                        with open(run["before"], encoding="utf-8", errors="replace") as fh:
                            show(f"\nwhat the earlier blocks said that the {here} needs:\n{fh.read()[-20000:]}\n")
                a, b = run["first"], run["end"]
                done.append({"run": k + 1, "line": row[a].line, "title": title, "range": [a, b],
                             "own": sum(1 for piece in row[a:b] if piece.title is not None),
                             "earlier": len({row[i].block for i in run["blocks"] if i < a and not row[i].alone}),
                             **got})
        finally:
            for p in going:
                if p.poll() is None:
                    p.kill()
    for path in changed(root, since):
        wrong.append(f"{path} changed in the tree while the suite ran: where a block writes there, let it write into a "
                     "folder of its own, since another run may be reading it")
    return {"runs": done, "wrong": wrong, "pieces": [[b.line, b.title, sorted(b.needs)] for b in row],
            "exit": 1 if wrong else 0}


def start(suite: str) -> None:
    """Called by the suite as it begins: runs it side by side and leaves with the result, or returns where the machine
    has room for one run alone, and the suite goes on as the one long script that it is."""
    n = runs_here()
    if n < 2:
        return
    t = time.perf_counter()
    got = side_by_side(os.path.abspath(suite), n)
    print(f"\nthe suite in {len(got['runs'])} runs side by side, {time.perf_counter() - t:,.0f} s "
          "(platform/qa/suite_runs.py; ACRE_SUITE_RUNS=1 runs it as one):")
    for r in got["runs"]:
        print(f"  run {r['run']}, from line {r['line']:>6} ({r['title'][:60]}): {r['own']} blocks and {r['earlier']} "
              f"earlier ones it needs, {r.get('seconds', 0):,.0f} s, {r.get('peak_mb', 0):,} MB")
    for w in got["wrong"]:
        print("FAILED: " + w)
    sys.stdout.flush()
    raise SystemExit(got["exit"])


# ---------------------------------------------------------------- the self-test, on a suite written here

_SUITE = '''"""A made-up suite."""
from __future__ import annotations
import os, sys
_fails = []
def check(ok, what):
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}")
    if not ok:
        _fails.append(what)
print("\\nthe first block")
_rec = {"a": 1}
_led = lambda: _step(_rec)
def _step(r):
    return r["a"] * _by
_by = 2
check(_led() == 2, "a block uses what it made")
# -------------------- the second block ----
import tempfile as _tf
_dir = _tf.mkdtemp()
_text = """
# -------------------- a line of a string
print("a line of a string")
"""
print("  an indented line opens no block")
check(len(_text) > 60, "a title inside a string opens no block")
# -------------------- the third block
_rec["b"] = 5
_by = 10
import colorsys as _cs
_at = os.path.join(_dir, "kept.txt")
with open(_at, "w") as _fh:
    _fh.write("kept")
class _Box:
    size = _by
check([_by for _x in (1,)] == [_Box.size] == [10], "a class and a list read a name at once")
print("the fourth block")
check(_led() == 10 and _rec == {"a": 1, "b": 5}, "a function reads names as they last stood, a record as last filled")
check(__name__ == "__main__" and os.path.basename(sys.argv[0]) == os.path.basename(__file__), "it is the suite itself")
# -------------------- the fifth block
if "five" in os.environ.get("MADE_UP", ""):
    sys.exit("the fifth block breaks off")
os.environ["LEFT_BEHIND"] = "1"
# -------------------- the sixth block
check("LEFT_BEHIND" in os.environ, "what a block leaves behind without a name is not seen")
_odd = _text[:1]
check("six" not in os.environ.get("MADE_UP", ""), "the sixth block")
# -------------------- the seventh block
check(_odd == chr(10), "a block's needs are those of what it needs, too")
check(os.listdir(_dir) == ["kept.txt"], "a file that a block left in the suite's own folder is there")
# -------------------- the eighth block
check(_cs.rgb_to_hls(0, 0, 0) == (0, 0, 0), "an earlier block's import is had without the block")
if "seven" in os.environ.get("MADE_UP", ""):
    os.kill(os.getpid(), 9)
if "eight" in os.environ.get("MADE_UP", ""):
    _beside = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kept", "beside.txt")
    open(_beside, "w").close()
    os.remove(_beside)
# -------------------- the last gate
if _fails:
    print(f"{len(_fails)} FAILED")
    sys.exit(1)
print("all passed, to the end of the file")
sys.stdout.flush()
os._exit(0)
'''


# A few blocks, a "|" between them, and what the last needs of those before it, counted from 1.
_NEEDS: list[tuple[str, str, list[int]]] = [
    ("a name", "x = 1 | y = 1 | x", [1]),
    ("a name's last value", "x = 1 | x = 2 | x", [2]),
    ("a record filled", "x = {} | x['a'] = 1 | x['a'] | x", [1, 2]),
    ("a list added to", "x = [] | x.append(1) | x.count(1) | x", [1, 2]),
    ("a list in a list added to", "x = [[]] | x[0].append(1) | x", [1, 2]),
    ("a list that a function would add to", "x = [] | def f():\n    x.append(1) | x", [1]),
    ("what a function reads", "x = 1 | def f():\n    return x | x = 2 | f()", [1, 2, 3]),
    ("what a function's own function reads",
     "def f():\n    def g():\n        return x\n    return g() | x = 2 | f()", [1, 2]),
    ("what a lambda reads", "f = lambda: x | x = 2 | f()", [1, 2]),
    ("what a function that a function calls reads",
     "def g():\n    return x | def f():\n    return g() | x = 2 | f()", [1, 2, 3]),
    ("nothing for a function that reads what its block makes", "x = 1 | def f():\n    return x\nx = 5\nf()", []),
    ("a name that a class reads before the block makes it", "x = 1 | class A:\n    y = x\nx = 5", [1]),
    ("a name that a row reads before the block makes it", "x = 1 | [x for _ in (1,)]\nx = 5", [1]),
    ("what a function in a record reads, once the record is filled",
     "r = {'a': lambda: x} | r['b'] = 1 | x = 2 | r['a']()", [1, 2, 3]),
    ("nothing for the function that a name once held", "f = lambda: x | f = 1 | x = 2 | f", [2]),
    ("nothing but the import for a module", "import os.path | os.remove('a') | os", []),
    ("nothing but the import for a module by another name", "import os as x | x.remove('a') | x", []),
    ("a list under a module's name", "import os as x | x = [] | x.append(1) | x", [2, 3]),
    ("a file in a folder of the suite's own",
     "import tempfile as t | d = t.mkdtemp() | p = join(d, 'a') | open(p, 'w') | open(p)", [2, 3, 4]),
    ("a file in such a folder, by its path",
     "import tempfile as t | a, d = 1, t.mkdtemp() | p = f'{d}/a' | open(p, 'w') | p", [2, 3, 4]),
    ("a file of the suite's own", "import tempfile as t | fd, p = t.mkstemp() | open(p, 'w') | open(p)", [2, 3]),
    ("nothing more for what is told of a folder",
     "import tempfile as t | d = t.mkdtemp() | n = count(d) | show(n) | n", [2, 3]),
    ("nothing more for a file elsewhere", "q = 'a' | p = join(q, 'b') | open(p, 'w') | open(p)", [1, 2])]


def self_test(quiet: bool = False) -> int:
    fails: list[str] = []

    def ok(cond: bool, what: str, got: object = None) -> None:
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    with tempfile.TemporaryDirectory(prefix="suite_runs_test_") as d:
        suite = os.path.join(d, "made_up_suite.py")

        def ran(n: int, how: str = "", text: str = _SUITE, at: tuple[str, ...] = ()) -> tuple[dict, str]:
            with open(suite, "w", encoding="utf-8") as fh:
                fh.write(text)
            said: list[str] = []
            os.environ["MADE_UP"] = how
            was, CUTS[n] = CUTS.get(n), at
            try:
                return side_by_side(suite, n, said.append), "".join(said)
            finally:
                CUTS.pop(n) if was is None else CUTS.update({n: was})
                del os.environ["MADE_UP"]

        row = read(_SUITE, suite)
        needs = [sorted({row[i].block for b in row if b.block == k for i in b.needs if not row[i].alone} - {k})
                 for k in range(row[-1].block + 1)]
        ok([b.title for b in row if b.title] == [
            "(the top)", *(f"the {x} block" for x in "first second third fourth fifth sixth seventh eighth".split()),
            "the last gate", "all passed, to the end of the file"],
           "a header comment or a title that is printed opens a block, a string's line or an indented one does not",
           [b.title for b in row if b.title])
        ok(needs == [[], [0], [0], [0, 1, 2], [0, 1, 3], [], [0, 2], [0, 1, 2, 3, 6], [0], [0], []],
           "a block needs the last one that made or filled a name it reads, itself or by a function, or that used a "
           "folder it uses, and what that one needs; an import alone where it needs no more", needs)
        for what, text, want in _NEEDS:
            made = read("\n".join(f"# --- {k}\n{x}" for k, x in enumerate(text.split(" | "))), suite)
            here = made[-1].block
            got = sorted({made[i].block for b in made if b.block == here for i in b.needs if not made[i].alone}
                         - {here})
            ok(got == want, f"a block needs {what}: {want}", got)
        ok([sorted(b.needs) for b in read("a = 1\nimport os\nimport sys\nb = 2", suite)] == [[], [], [], [0]],
           "a part of a block needs its block's parts before it, but the imports")
        ok([b.title for b in pieces("log('a')\nprint('a', 'b')\nprint(3)\nprint(a)\nprint('  a')\nprint('')\n"
                                    "print('\\na\\nb')\nx = 1  # --- b\n# --- c\n# --- d ---\nx = 2")] == [
            "(the top)", "a", "d"], "only a text at the left margin is a title, by its first line")
        ok(len(misnamed(["a", "b", "b", None], {2: ("a",), 3: ("b", "c")})) == 2 and misnamed(["a"], {2: ("a",)}) == [],
           "a cut whose title no block has, or two have, is said")
        was, CUTS[2] = CUTS.get(2), ("no such block",)
        opens = [k for k, b in enumerate(row) if b.title]
        ok([len(stretches(row, n)) for n in (1, 2, 5)] == [1, 2, 5] and stretches(row, 2)[1][0] in opens[4:7]
           and stretches(row, 90) == [(0, len(row))],
           "without a cut the row is cut into equal numbers of blocks", stretches(row, 2))
        CUTS.pop(2) if was is None else CUTS.update({2: was})
        cost, need = [1.0, 5.0, 1.0, 1.0, 4.0], [set(), {0}, {0}, {0}, {0, 1}]
        ok([cuts(cost, need, x, 2) for x in ([0, 1, 2, 3, 4], [0, 1, 2, 4], [0, 3])]
           == [[(0, 8.0), (4, 10.0)], [(0, 8.0), (4, 10.0)], [(0, 7.0), (3, 11.0)]],
           "the row is cut where the longest run is shortest, at a block's beginning, the pieces it needs counted",
           [cuts(cost, need, x, 2) for x in ([0, 1, 2, 3, 4], [0, 1, 2, 4], [0, 3])])
        ok([round(s, 6) for _a, s in cuts([1.0, 2.0], [set(), set()], [0, 1], 3)] == [1.0, 2.0, 0.0],
           "a run more than there are blocks has nothing to do")
        was = os.environ.pop("ACRE_SUITE_RUNS", None)
        here = runs_here()
        os.environ["ACRE_SUITE_RUNS"] = "3"
        ok(1 <= here <= 4 and runs_here() == 3, "at most four runs, or as many as ACRE_SUITE_RUNS says",
           (here, runs_here()))
        del os.environ["ACRE_SUITE_RUNS"]
        if was is not None:
            os.environ["ACRE_SUITE_RUNS"] = was
        one, said = ran(1)
        whole = subprocess.run([sys.executable, "-B", suite], capture_output=True, text=True, timeout=120)
        ok(one["exit"] == 0 and said.endswith("to the end of the file\n") and said.count("[PASS]") == 10
           and whole.stdout == said, "one run prints what the suite prints", (said[-300:], whole.stdout[-300:]))
        two, both = ran(3, at=("the third block", "the fifth block"))
        ok(two["exit"] == 0 and both == said and [r["earlier"] for r in two["runs"]] == [0, 3, 4]
           and [r["own"] for r in two["runs"]] == [3, 2, 6],
           "three runs print the same, in its order, and the blocks that a run only needs are not printed twice",
           (both, two["runs"]))
        apart, text = ran(2, at=("the sixth block",))
        ok(apart["exit"] == 1 and text.count("[FAIL]") == 1 and "checks failed" in apart["wrong"][0],
           "what a block leaves behind without a name is missed by a later run, and the check there says so", apart)
        for how, at, want in (("six", ("the seventh block",), 2), ("seven", ("the sixth block",), 1),
                              ("five", ("the sixth block",), 2)):
            bad, text = ran(2, how, at=at)
            ok(bad["exit"] == 1 and len(bad["wrong"]) == want,
               f"a fault in the {how} is a failure of every run it is in", (bad["wrong"], text[-400:]))
        since = time.time()
        time.sleep(0.05)                                            # a file's time can be some milliseconds behind
        kept = os.path.join(d, "kept")
        for name in ("__pycache__", ".git"):
            os.makedirs(os.path.join(kept, name))
        for name in ("a.txt", "__pycache__/a.pyc", ".git/a"):
            open(os.path.join(kept, name), "w").close()
        ok(changed(d, since) == ["kept/", "kept/a.txt"] and changed(d, time.time() + 1) == [],
           "what changed in a folder since a moment is named, but for what Python and git keep there",
           changed(d, since))
        bad, text = ran(2, "eight", at=("the fourth block",))
        ok(bad["exit"] == 1 and [w.split(" ")[:5] for w in bad["wrong"]] == [["kept/", "changed", "in", "the", "tree"]]
           and "[FAIL]" not in text,
           "a block that writes in the tree is a failure, though it takes its file away again",
           (bad["wrong"], text[-300:]))
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's checks "
              f"{'hold' if not fails else 'fail: ' + '; '.join(fails)}")
    return len(fails)


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    if argv[1:2] == ["--play"]:
        play(argv[2])
    if argv[1:2] == ["--seconds"] and len(argv) == 3:
        got = side_by_side(SUITE, runs_here())
        of = {k: s for r in got["runs"] for k, s in r.get("blocks", []) if r["range"][0] <= k < r["range"][1]}
        with open(argv[2], "w", encoding="utf-8") as fh:
            json.dump([[line, title, of.get(k, 0.0), needs]
                       for k, (line, title, needs) in enumerate(got["pieces"])], fh)
        for w in got["wrong"]:
            print("FAILED: " + w)
        return got["exit"]
    if argv[1:2] == ["--cuts"] and len(argv) == 3:
        with open(argv[2], encoding="utf-8") as fh:
            row = json.load(fh)
        opens = [k for k, b in enumerate(row) if b[1] is not None]
        for n in (2, 3, 4):
            at = cuts([b[2] for b in row], [set(b[3]) for b in row], opens, n)
            print(f"{n} runs, {', '.join(f'{s:.0f}' for _a, s in at)} s: {tuple(row[a][1] for a, _s in at[1:])!r}")
        return 0
    raise SystemExit((__doc__ or "").split("\n\n")[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
