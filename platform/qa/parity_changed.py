#!/usr/bin/env python3
"""Runner parity for the refresh sources a change reaches (oilfield-water round 9, step 82).

    python3 platform/qa/parity_changed.py [--base REF] [--list] [--all [--only SOURCES]] [--out FILE] [--self-test]

WHY. Round 8, step 75 found that a builder could work on this machine and fail on GitHub's runner (a git-ignored input,
a program or a package the runner lacks). Its parity test (platform/qa/runner_parity.py) catches that, but only when
someone runs it. Round 9 decided it runs, before the push, for the sources a change reaches whenever a builder, a module
a builder imports, the refresh driver or requirements.txt changes, and in full once a month. checks.sh calls this; a
change that reaches no builder returns at once, so a data-only merge stays fast.

WHAT CHANGED: the files that differ between BASE and the working tree, committed or not, and the files not yet
tracked. BASE is the branch's upstream (the last push), else origin/main.
WHICH SOURCES: each source's builders, as platform/refresh.sh's case names them, and every module of platform/bulk,
platform/etl or platform/qa those builders import, followed import by import. requirements.txt, platform/refresh.sh,
platform/refresh_audit/ and platform/bulk/refresh_inputs.py reach every source.
THE RUN: runner_parity.run() for each source reached, on a commit of the working tree made in a scratch index (the
branch, its index and the working tree are untouched), with a virtualenv of requirements.txt alone kept in
~/.cache/acre-parity-venv (remade when requirements.txt changes), and strace when it is installed.
--list prints the sources reached and exits; --all runs every source (the monthly run).
--all --only a,b,c runs those sources and no other, whatever is kept: the monthly run in a month when some sources'
hosts are not to be asked (a hold, a site that is down, a host that does not answer from this machine). The record of
the run names each source left out and why (2026-12-13).
PASSES ARE KEPT: a source that passes is recorded in ~/.cache/acre-parity-passes.json with a hash of every file its run
depends on (its builders and the modules they import, the derived step's, requirements.txt, the driver and its audit),
and a later run skips a source whose files hash the same, saying so: checks.sh before each push need not repeat a
47-minute run for builders that have not changed since they passed. --all runs every source whatever is kept, and
--seed FILE keeps the passes in a results file written by an earlier run, hashed at the commit that run tested.
A SOURCE THAT DID NOT ANSWER is run once more, after the others: a run that failed because its own server timed out,
dropped the connection or answered 502, 503 or 504 (unanswered() reads its log), so a server's few minutes down do not
cost the whole checks run (2026-11-10: TCEQ's plan-review report timed out, and answered five minutes later). A source
a server refused (403 or 407) is never run again, and one that failed on anything the parity check measures fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REFRESH = os.path.join(ROOT, "platform", "refresh.sh")
EVERY_SOURCE = ("requirements.txt", "platform/refresh.sh", "platform/refresh_audit/", "platform/bulk/refresh_inputs.py")
MODULE_DIRS = ("platform/bulk", "platform/etl", "platform/qa")
VENV = os.path.join(os.path.expanduser("~"), ".cache", "acre-parity-venv")
PASSES = os.path.join(os.path.expanduser("~"), ".cache", "acre-parity-passes.json")
DERIVED_PROBE = "earthquakes"         # a quick source, run to exercise a change that reaches only the derived step
# What a run's log says when the source's own server did not answer, and when a server refused: a refusal is never retried.
NO_ANSWER = re.compile(r"timed out|Connection (?:reset|refused|aborted)|Remote end closed|RemoteDisconnected|"
                       r"IncompleteRead|Temporary failure in name resolution|Name or service not known|"
                       r"HTTP Error 50[234]\b|\b50[234] (?:Bad Gateway|Service (?:Temporarily )?Unavailable|Gateway Time-?out)", re.I)
REFUSED = re.compile(r"refused \((?:403|407)\)|HTTP Error 40[37]\b|\b40[37] (?:Forbidden|Proxy Authentication)", re.I)
IMPORT = re.compile(r"^\s*(?:from\s+([A-Za-z_]\w*)\s+import|import\s+([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*))", re.M)


def _git(*a: str, env: dict | None = None) -> str:
    return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, check=True, env=env).stdout.strip()


def cases(text: str | None = None) -> dict[str, set[str]]:
    """{source: the files its case in refresh.sh names}, and under "" the files named outside any case (the derived
    step, which every source runs)."""
    text = text if text is not None else open(REFRESH, encoding="utf-8").read()
    out: dict[str, set[str]] = {"": set()}
    cur = ""
    for line in text.splitlines():
        m = re.match(r"^\s*([a-z][a-z0-9-]*)\)\s", line + " ")
        if m and cur == "":
            cur = m.group(1)
            out.setdefault(cur, set())
        out[cur].update(re.findall(r"platform/(?:bulk|etl|qa)/\w+\.py", line))
        if cur and ";;" in line:
            cur = ""
    return out


def imports(path: str, seen: set[str] | None = None) -> set[str]:
    """The repository modules a file imports, followed import by import (paths relative to the root)."""
    seen = set() if seen is None else seen
    if path in seen or not os.path.exists(os.path.join(ROOT, path)):
        return seen
    seen.add(path)
    text = open(os.path.join(ROOT, path), encoding="utf-8", errors="replace").read()
    names = set()
    for a, b in IMPORT.findall(text):
        names.update(n.strip() for n in ((a,) if a else b.split(",")) if n.strip())
    for n in names:
        for d in MODULE_DIRS:
            p = f"{d}/{n}.py"
            if os.path.exists(os.path.join(ROOT, p)):
                imports(p, seen)
    return seen


def reach(changed: set[str], text: str | None = None) -> list[str]:
    """The sources the changed files reach. A change that reaches only the derived step, which every source runs alike,
    runs one source to exercise it (DERIVED_PROBE); a source whose own builders it reaches runs as well."""
    cs = cases(text)
    srcs = sorted(s for s in cs if s)
    if any(c == e or (e.endswith("/") and c.startswith(e)) for c in changed for e in EVERY_SOURCE):
        return srcs
    out = {s for s in srcs if cs[s] and changed & set().union(*(imports(f) for f in cs[s]))}
    shared = set().union(*(imports(f) for f in cs.get("", set())))
    if changed & shared and not out:
        out.add(DERIVED_PROBE if DERIVED_PROBE in srcs else srcs[0])
    return sorted(out)


def run_files(source: str, text: str | None = None) -> list[str]:
    """Every file a source's parity run depends on: its builders and the derived step's, with the modules they import,
    and the files that reach every source (the driver's audit folder file by file)."""
    cs = cases(text)
    files: set[str] = set()
    for f in cs.get(source, set()) | cs.get("", set()):
        files |= imports(f)
    for e in EVERY_SOURCE:
        if e.endswith("/"):
            files |= {x for x in _git("ls-files", e).splitlines() if x}
        else:
            files.add(e)
    return sorted(files)


def run_key(source: str, text: str | None = None, read=None) -> str:
    """A hash of every file run_files() names, as read() gives it (the working tree by default)."""
    read = read or (lambda rel: open(os.path.join(ROOT, rel), "rb").read())
    h = hashlib.sha256(source.encode())
    for rel in run_files(source, text):
        h.update(b"\0" + rel.encode() + b"\0")
        try:
            h.update(read(rel))
        except (OSError, subprocess.CalledProcessError):
            h.update(b"(absent)")
    return h.hexdigest()


def _passes() -> dict:
    try:
        with open(PASSES, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _keep_pass(source: str, key: str, commit: str) -> None:
    kept = _passes()
    kept[source] = {"key": key, "commit": commit, "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    os.makedirs(os.path.dirname(PASSES), exist_ok=True)
    with open(PASSES, "w", encoding="utf-8") as fh:
        json.dump(kept, fh, indent=1)


def seed(results_path: str) -> int:
    """Keep the passes in an earlier run's results file, each hashed at the commit that run tested."""
    n = 0
    for r in json.load(open(results_path, encoding="utf-8")):
        if r.get("passes") and r.get("commit"):
            at = r["commit"]
            _keep_pass(r["source"], run_key(r["source"], read=lambda rel: subprocess.run(
                ["git", "-C", ROOT, "show", f"{at}:{rel}"], capture_output=True, check=True).stdout), at)
            n += 1
    print(f"runner parity: kept {n} pass(es) from {results_path}")
    return 0


def changed_files(base: str | None) -> tuple[str, set[str]]:
    """(the base, the files differing from it in the working tree, and the untracked ones)."""
    if not base:
        try:
            base = _git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
        except subprocess.CalledProcessError:
            base = "origin/main"
    mb = _git("merge-base", "HEAD", base)
    files = set(filter(None, _git("diff", "--name-only", mb).splitlines()))
    files |= set(filter(None, _git("ls-files", "--others", "--exclude-standard").splitlines()))
    return base, files


def working_tree_commit() -> str:
    """A commit of the working tree as it stands, tracked and untracked files alike (ignored ones excepted), made in a
    scratch index: HEAD, the index and the files are untouched."""
    fd, idx = tempfile.mkstemp(prefix="parity-index-")
    os.close(fd)
    try:
        env = dict(os.environ, GIT_INDEX_FILE=idx)
        _git("read-tree", "HEAD", env=env)
        _git("add", "-A", env=env)
        tree = _git("write-tree", env=env)
        return _git("commit-tree", tree, "-p", "HEAD", "-m", "runner parity: the working tree")
    finally:
        os.unlink(idx)


def venv_python() -> str:
    """A virtualenv of requirements.txt alone, as the runner's; remade when requirements.txt changes."""
    req = os.path.join(ROOT, "requirements.txt")
    digest = hashlib.sha256(open(req, "rb").read()).hexdigest()
    marker = os.path.join(VENV, "requirements.sha256")
    py = os.path.join(VENV, "bin", "python")
    if not (os.path.exists(py) and os.path.exists(marker) and open(marker).read().strip() == digest):
        subprocess.run([sys.executable, "-m", "venv", "--clear", VENV], check=True)
        subprocess.run([py, "-m", "pip", "install", "-q", "-r", req], check=True)
        with open(marker, "w") as fh:
            fh.write(digest)
    return py


def unanswered(r: dict) -> str | None:
    """What a failed run's log shows when the source's own server did not answer (a timeout, a dropped connection, a
    502, 503 or 504), so one more run may pass; None when the run passed, when no such words are in its log, and when a
    server refused it (a 403 or 407 is never asked again)."""
    if r.get("passes"):
        return None
    tail = r.get("tail") or ""
    if REFUSED.search(tail):
        return None
    m = NO_ANSWER.search(tail)
    return m.group(0) if m else None


def self_test() -> int:
    text = ("case \"$SOURCE\" in\n  rrc)  build() { $PY platform/bulk/build_uic.py; } ;;\n"
            "  sdr)  build() { $PY platform/bulk/build_oilfield_supply_wells.py; } ;;\nesac\n"
            "$PY platform/bulk/water_freshness.py\n")
    ok = cases(text)["rrc"] == {"platform/bulk/build_uic.py"}
    ok = ok and reach({"platform/bulk/build_uic.py"}, text) == ["rrc"]
    ok = ok and reach({"platform/bulk/positions.py"}, text) == ["rrc", "sdr"]        # both builders import it
    ok = ok and reach({"requirements.txt"}, text) == ["rrc", "sdr"]
    ok = ok and reach({"data/water/uic_wells.json.gz", "platform/docs/oilfield-water.md"}, text) == []
    ok = ok and reach({"platform/bulk/water_freshness.py"}, text) == ["rrc"]   # the derived step alone: one source exercises it
    # a kept pass holds while the source's files are the ones it passed with, and not once one of them changes
    files = {"platform/bulk/build_uic.py": b"a", "platform/bulk/water_freshness.py": b"b"}
    k1 = run_key("rrc", text, read=lambda rel: files.get(rel, b""))
    files["platform/bulk/build_oilfield_supply_wells.py"] = b"c"                 # another source's builder
    k2 = run_key("rrc", text, read=lambda rel: files.get(rel, b""))
    files["platform/bulk/build_uic.py"] = b"a2"                                  # its own builder
    k3 = run_key("rrc", text, read=lambda rel: files.get(rel, b""))
    ok = ok and k1 == k2 != k3 and "requirements.txt" in run_files("rrc", text)
    # a run whose server did not answer is run again; a refusal, a pass and any other failure are not
    ok = ok and unanswered({"passes": False, "tail": "pending report failed: The read operation timed out."}) == "timed out"
    ok = ok and unanswered({"passes": False, "tail": "HTTP Error 503: Service Temporarily Unavailable"}) == "HTTP Error 503"
    ok = ok and unanswered({"passes": False, "tail": "https://x: refused (403), not retried"}) is None
    ok = ok and unanswered({"passes": False, "tail": "timed out; then HTTP Error 407: Proxy Authentication"}) is None
    ok = ok and unanswered({"passes": True, "tail": "timed out"}) is None
    ok = ok and unanswered({"passes": False, "tail": "KeyError: 'csg_depth'"}) is None
    print("parity_changed self-test", "passed" if ok else "FAILED")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--base")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--only", metavar="SOURCES", help="with --all: these sources and no other, comma-separated")
    ap.add_argument("--out", default=os.path.join(tempfile.gettempdir(), "parity_changed.json"))
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--seed", metavar="RESULTS", help="keep the passes in an earlier run's results file")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.seed:
        return seed(a.seed)
    if a.only and not a.all:
        print("runner parity: --only is for the monthly run, with --all")
        return 2
    if a.all:
        base, sources = "(all)", sorted(s for s in cases() if s)
        if a.only:
            want = [s.strip() for s in a.only.split(",") if s.strip()]
            unknown = sorted(set(want) - set(sources))
            if unknown or not want:
                print(f"runner parity: --only names no source of platform/refresh.sh: {unknown or a.only!r}")
                return 2
            base, sources = "(all, of those named)", [s for s in sources if s in want]
    else:
        base, files = changed_files(a.base)
        sources = reach(files)
    if not sources:
        print(f"runner parity: no builder, builder module, refresh driver or requirements change since {base}; nothing to run")
        return 0
    print(f"runner parity: {len(sources)} source(s) reached since {base}: {', '.join(sources)}")
    if a.list:
        return 0
    kept, keys = _passes(), {s: run_key(s) for s in sources}
    same = [] if a.all else [s for s in sources if (kept.get(s) or {}).get("key") == keys[s]]
    for s in same:
        print(f"runner parity: {s} passed on {kept[s]['when']} at {kept[s]['commit'][:12]} with these same files; not run again")
    sources = [s for s in sources if s not in same]
    if not sources:
        return 0
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import runner_parity                                                   # noqa: E402  (platform/qa)
    ref, py, use_strace = working_tree_commit(), venv_python(), shutil.which("strace") is not None
    res = []
    for s in sources:
        res.append(runner_parity.run(s, ref, py, use_strace, False))
        if res[-1]["passes"]:
            _keep_pass(s, keys[s], ref)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    again = []
    for i, r in enumerate(res):
        why = unanswered(r)
        if not why:
            continue
        print(f"runner parity: {r['source']} failed when its source did not answer ({why}); run once more, after the others")
        r2 = runner_parity.run(r["source"], ref, py, use_strace, False)
        r2["first_run"] = {"exit": r.get("exit"), "seconds": r.get("seconds"), "did_not_answer": why}
        res[i] = r2
        again.append(r["source"])
        if r2["passes"]:
            _keep_pass(r["source"], keys[r["source"]], ref)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    bad = [r["source"] for r in res if not r["passes"]]
    print(f"runner parity: {len(res) - len(bad)} of {len(res)} passed"
          + (f" ({', '.join(again)} run twice, its source not answering the first time)" if again else "")
          + (f"; FAILED: {', '.join(bad)} (see {a.out})" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
