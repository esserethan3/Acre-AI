#!/usr/bin/env python3
"""The type check CI runs (platform/pyright.sh calls it): Pyright over every module of the program, with
pyrightconfig.json's settings, against a list of the files not yet clean that may only shrink.

    python3 -m pip install pyright==1.1.408 && sh platform/pyright.sh
    sh platform/pyright.sh --pythonpath PY    # resolve imports in PY's packages (a virtualenv with CI's, say)
    sh platform/pyright.sh --prune            # take the files now clean (or gone) off the list, and check again
    python3 platform/qa/type_ratchet.py --scope   # the files checked, one per line

WHY. Until 2026-11-10 the check named 47 files, so a type error in any other module (the oilfield package's lines, the
builders, the QA readers) reached main unseen, as the lens's did before Pyright ran on pull requests (round 10, step
87). Now every module is checked, and a new one from its first commit.

SCOPE: each .py file in platform/etl, platform/bulk, platform/portal, platform/qa and platform/qa/clock,
platform/deeds, platform/delinquency, platform/refresh_audit, platform/export (from 2026-11-12),
platform/integration and platform/integration/sources (from 2026-12-18), platform/launch_check.py and the modules
at the repository's root. Left out: platform/video, the notebooks and
the docs, which are not the program; and
platform/etl/test_etl.py, whose 34,000 lines overflow Pyright 1.1.408's stack in its code-flow analysis ("RangeError:
Maximum call stack size exceeded"), which stops the whole run. Checking a file changes nothing in it: the deed and
delinquency modules are held where they stand, those with errors on the list.

THE RULE. A file in scope and not on platform/pyright_pending.txt has no Pyright error. A file on the list still has
one: once it is clean it comes off, so the list only shrinks, and nothing goes on it. A path on the list that is gone
or out of scope stops the check too. Warnings (an import that does not resolve, which pyrightconfig.json sets to a
warning) are counted and do not fail. Pyright must be 1.1.408, the version CI pins: the list was made on it, and
another version finds other errors (1.1.414 is first on this container's PATH, so the check runs `python3 -m pyright`,
the pinned package, and never a bare `pyright`).

The errors depend on the packages imports resolve to. CI's jobs install requirements.txt and the portal stack
(tests.yml); with other packages a file can count otherwise, so the list is measured against CI's set (--pythonpath).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PENDING = "platform/pyright_pending.txt"
VERSION = "1.1.408"
FOLDERS = ("platform/etl", "platform/bulk", "platform/portal", "platform/qa", "platform/qa/clock", "platform/deeds",
           "platform/delinquency", "platform/refresh_audit", "platform/export", "platform/integration",
           "platform/integration/sources")
FILES = ("platform/launch_check.py",)
UNCHECKABLE = {"platform/etl/test_etl.py":
               "its 34,000 lines overflow Pyright 1.1.408's stack in the code-flow analysis"}


def scope(root: str = ROOT) -> list[str]:
    """The files checked, as repository paths, sorted."""
    found = {os.path.relpath(p, root) for d in FOLDERS for p in glob.glob(os.path.join(root, d, "*.py"))}
    found |= {f for f in FILES if os.path.exists(os.path.join(root, f))}
    found |= {os.path.basename(p) for p in glob.glob(os.path.join(root, "*.py"))}
    return sorted(found - set(UNCHECKABLE))


def read_pending(root: str = ROOT) -> list[str]:
    """The list's paths, in its order; a line is a path, or a comment after #."""
    path = os.path.join(root, PENDING)
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path, encoding="utf-8"):
        p = line.split("#", 1)[0].strip()
        if p:
            out.append(p)
    return out


def run_pyright(files: list[str], pythonpath: str | None, root: str = ROOT) -> dict:
    """Pyright's JSON report over files, run from root so pyrightconfig.json applies."""
    cmd = [sys.executable, "-m", "pyright", "--outputjson"]
    if pythonpath:
        cmd += ["--pythonpath", pythonpath]
    env = dict(os.environ, PYRIGHT_PYTHON_IGNORE_WARNINGS="1")
    r = subprocess.run(cmd + files, cwd=root, capture_output=True, text=True, env=env)
    try:
        report = json.loads(r.stdout)
    except ValueError:
        raise SystemExit(f"Pyright gave no report (exit {r.returncode}):\n{(r.stderr or r.stdout)[-3000:]}")
    if r.returncode not in (0, 1):
        raise SystemExit(f"Pyright stopped (exit {r.returncode}):\n{r.stderr[-3000:]}")
    return report


def tally(report: dict, root: str = ROOT) -> tuple[dict[str, list[str]], int]:
    """Each file's error lines (path:line:col - error: message (rule)) and the count of warnings."""
    errors: dict[str, list[str]] = {}
    warnings = 0
    for g in report.get("generalDiagnostics", []):
        if g.get("severity") == "warning":
            warnings += 1
        if g.get("severity") != "error":
            continue
        path = os.path.relpath(g["file"], root)
        start = (g.get("range") or {}).get("start") or {}
        rule = f" ({g['rule']})" if g.get("rule") else ""
        errors.setdefault(path, []).append(f"{path}:{start.get('line', 0) + 1}:{start.get('character', 0) + 1} - "
                                           f"error: {g.get('message', '').splitlines()[0]}{rule}")
    return errors, warnings


def judge(files: list[str], pending: list[str], errors: dict[str, list[str]]) -> list[str]:
    """What stops the check, one line each; nothing when the rule holds."""
    bad = []
    in_scope, listed = set(files), set(pending)
    for p in sorted({p for p in pending if pending.count(p) > 1}):
        bad.append(f"{p}: on {PENDING} more than once")
    for p in sorted(listed - in_scope):
        gone = not os.path.exists(os.path.join(ROOT, p))
        why = UNCHECKABLE.get(p) or ("gone" if gone else "out of the check's scope")
        bad.append(f"{p}: on {PENDING} but not checked ({why}); take it off")
    for p in sorted((listed & in_scope) - set(errors)):
        bad.append(f"{p}: clean now; take it off {PENDING} (sh platform/pyright.sh --prune)")
    for p in sorted(set(errors) - listed):
        bad.extend(errors[p])
    return bad


def prune(pending: list[str], files: list[str], errors: dict[str, list[str]], root: str = ROOT) -> list[str]:
    """Rewrite the list without the files that are clean, gone or out of scope, keeping its comments; returns the
    paths taken off."""
    keep = {p for p in pending if p in set(files) and p in errors}
    path = os.path.join(root, PENDING)
    lines, off = [], []
    for line in open(path, encoding="utf-8"):
        p = line.split("#", 1)[0].strip()
        if p and p not in keep:
            off.append(p)
            continue
        lines.append(line)
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)
    return off


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--pythonpath", help="the Python whose packages imports resolve to (Pyright's --pythonpath)")
    ap.add_argument("--prune", action="store_true", help="take the clean or gone files off the list, then check")
    ap.add_argument("--scope", action="store_true", help="print the files checked and stop")
    a = ap.parse_args(argv)
    files = scope()
    if a.scope:
        print("\n".join(files))
        return 0
    report = run_pyright(files, a.pythonpath)
    if report.get("version") != VERSION:
        print(f"Pyright {report.get('version')} ran; the check and its list are for {VERSION}, the version CI pins "
              f"(python3 -m pip install pyright=={VERSION})")
        return 1
    errors, warnings = tally(report)
    pending = read_pending()
    if a.prune:
        for p in prune(pending, files, errors):
            print(f"off {PENDING}: {p}")
        pending = read_pending()
    bad = judge(files, pending, errors)
    on_list = sum(len(v) for p, v in errors.items() if p in set(pending))
    held = set(pending) & set(files)
    es, ws = "s" if on_list != 1 else "", "s" if warnings != 1 else ""
    print(f"Pyright {VERSION} over {len(files)} files: {len(files) - len(held)} held clean, {len(held)} on {PENDING} "
          f"with {on_list:,} error{es} among them; {warnings} warning{ws}")
    if bad:
        print("\n".join(bad))
        print(f"{len(bad)} problem{'s' if len(bad) != 1 else ''}: the type check fails")
        return 1
    print("the type check passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
