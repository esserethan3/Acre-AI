#!/usr/bin/env python3
"""Runner parity (oilfield-water round 8, step 75): run refresh sources the way GitHub's runner does, and say what each
one's builders read, lacked and started.

    python3 platform/qa/runner_parity.py OUT.json SOURCE [SOURCE ...] [--ref HEAD] [--python PY] [--strace] [--keep]

WHY. Four of the five faults in the first scheduled runs (the check-in of 2026-11-01) came from inputs the runner
lacks: git-ignored files (the GWDB parquet, the SDR occupied-cell index), a system tool (pdftotext) and Python packages
(requests, access-parser). The runner's checkout is a fresh, sparse clone of the working branch, with no git-ignored
file in it, and its Python holds requirements.txt and nothing else. This does the same here.

HOW, per source:
  * a git worktree of REF in a temporary directory, sparse (in cone mode, as actions/checkout does it) to the folders
    oilfield-refresh.yml checks out and the files at the repository's root, so no git-ignored file is in it, as on the
    runner;
  * PY (give it a virtualenv made from requirements.txt alone, as the runner's is) runs `sh platform/refresh.sh SOURCE`
    there. Outside GitHub Actions the driver runs the builders, the derived files, the inputs check and the store
    checks, and stops before any commit or pull request; it writes the source's inputs record
    (data/water/inputs/SOURCE.json, platform/bulk/refresh_inputs.py), which is read back here;
  * each program a builder started is checked against the runner image's software list (RUNNER_PROGRAMS, from GitHub's
    published Ubuntu 24.04 image readme) and the programs refresh.sh installs there (the source's TOOLS);
  * with --strace, every process is traced for files looked for and not found under the worktree, Python's or not,
    and any the inputs record does not name is reported: the audit's blind spots.

A source PASSES when the driver exits 0, its record names no required input missing, every program it started is on
the runner or installed there, and no file it read was present without being tracked, made in the run or a declared
cache. Nothing in the main checkout is written.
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
# oilfield-refresh.yml's sparse-checkout list (on main), the paths a runner's checkout holds; the ETL suite holds the two
# alike, and every store the freshness page dates or a golden row traces inside them (2026-11-10).
WORKFLOW_PATHS = ("platform", "data/water", "data/gwdb", "data/mag", "data/pws", "data/wells", "data/overlays",
                  "data/boundaries", "data/market", "data/oil", "data/facilities")
# Programs GitHub's ubuntu-24.04 image carries, of those a builder might start: its readme's tools and its installed
# apt packages (image 20261026.354.1, read 2026-11-02). poppler-utils (pdftotext), mdbtools and strace are not among them.
RUNNER_PROGRAMS = {"sh", "bash", "dash", "env", "git", "gh", "curl", "wget", "unzip", "zip", "tar", "gzip", "bzip2", "xz",
                   "7z", "7za", "pigz", "lz4", "brotli", "jq", "sqlite3", "file", "find", "sort", "date", "mkdir", "cat",
                   "rsync", "make", "gcc", "g++", "python", "python3", "sudo", "apt-get", "dpkg", "aria2c", "parallel"}
# Looked for and not found, and not inputs: bytecode and extension probing, git's own files, and the temporary file a
# builder checks for before it writes and renames it into place.
STRACE_NOISE = re.compile(r"(__pycache__|\.pyc$|\.so$|\.cpython-|/\.git(/|$)|\.pth$|/pyvenv\.cfg$|\.egg-link$|\.tmp$|\.part$|/-$|/__init__\.py$)")


def _sha(path: str) -> str | None:
    if not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _case(source: str) -> str:
    """The source's branch of refresh.sh's case statement."""
    text = open(REFRESH, encoding="utf-8").read()
    m = re.search(rf"^\s*{re.escape(source)}\)(.*?);;", text, re.S | re.M)
    return m.group(1) if m else ""


def stores_of(source: str) -> list[str]:
    m = re.search(r'STORES="([^"]*)"', _case(source))
    return m.group(1).split() if m else []


def tools_of(source: str) -> dict[str, str]:
    m = re.search(r'TOOLS="([^"]*)"', _case(source))
    return dict(t.split(":", 1) for t in (m.group(1).split() if m else []) if ":" in t)


def strace_misses(trace_dir: str, wt: str) -> set[str]:
    """Paths under the worktree any traced process but git looked for and did not find, relative to it. git is left out:
    in a sparse checkout it looks for the files outside the cone, which no builder reads."""
    out = set()
    pat = re.compile(r'(?:openat|open|stat|newfstatat|statx|access|faccessat2?|lstat|readlink)\((?:AT_FDCWD, |\d+, )?"([^"]+)".*= -1 ENOENT')
    exe = re.compile(r'execve\("([^"]+)".*= 0')
    for f in os.listdir(trace_dir):
        with open(os.path.join(trace_dir, f), encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
        progs = [os.path.basename(m.group(1)) for m in (exe.search(x) for x in lines) if m]
        if progs and progs[-1] == "git":
            continue
        for line in lines:
            m = pat.search(line)
            if not m:
                continue
            p = m.group(1)
            a = os.path.normpath(p if os.path.isabs(p) else os.path.join(wt, p))
            if a.startswith(wt + os.sep) and not STRACE_NOISE.search(a):
                out.add(os.path.relpath(a, wt))
    return out


def run(source: str, ref: str, python: str, use_strace: bool, keep: bool, log=print) -> dict:
    tmp = tempfile.mkdtemp(prefix=f"parity-{source}-")
    wt = os.path.join(tmp, "wt")
    subprocess.run(["git", "-C", ROOT, "worktree", "add", "--no-checkout", "--detach", wt, ref], check=True, capture_output=True)
    try:
        # Cone mode, as actions/checkout's sparse-checkout uses by default: the listed folders, and every file at the
        # repository's root (landtax.py and the other root modules the rows import).
        subprocess.run(["git", "-C", wt, "sparse-checkout", "set", "--cone", *WORKFLOW_PATHS], check=True, capture_output=True)
        subprocess.run(["git", "-C", wt, "checkout", "-q", "--detach", ref], check=True, capture_output=True)
        head = subprocess.run(["git", "-C", wt, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "PYTHONPATH", "REFRESH_AUDIT_LOG")}
        env.update({"PYTHON": python, "TMPDIR": tmp})
        cmd = ["sh", "platform/refresh.sh", source]
        trace_dir = os.path.join(tmp, "trace")
        if use_strace:
            os.makedirs(trace_dir)
            cmd = ["strace", "-f", "-ff", "-qq", "-e", "trace=%file", "-e", "signal=none", "-o",
                   os.path.join(trace_dir, "t"), *cmd]
        t0 = time.time()
        p = subprocess.run(cmd, cwd=wt, env=env, capture_output=True, text=True)
        secs = round(time.time() - t0)
        rec_path = os.path.join(wt, "data", "water", "inputs", f"{source}.json")
        rec = json.load(open(rec_path, encoding="utf-8")) if os.path.exists(rec_path) else None
        tools = tools_of(source)
        progs, untracked, optional = {}, [], []
        for by, b in ((rec or {}).get("builders") or {}).items():
            for x in b.get("programs") or []:
                progs.setdefault(x["program"], set()).add(by)
            untracked += [{"builder": by, **u} for u in b.get("untracked") or []]
            optional += [{"builder": by, **o} for o in b.get("missing_optional") or []]
        off_runner = sorted(k for k in progs if k not in RUNNER_PROGRAMS and k not in tools)
        # The parity question itself: an input this machine holds that the runner's checkout lacks. Each must be declared,
        # with what its builder does without it (refresh_inputs.OPTIONAL and SOURCE_OPTIONAL).
        here_only = sorted({m["input"] for m in optional if os.path.exists(os.path.join(ROOT, m["input"]))}
                           | {m["input"] for m in (rec or {}).get("required_missing") or []
                              if os.path.exists(os.path.join(ROOT, m["input"]))})
        named = {m["input"] for by, b in ((rec or {}).get("builders") or {}).items()
                 for m in (b.get("missing_optional") or [])} | {m["input"] for m in (rec or {}).get("required_missing") or []}
        named |= {u.get("path") or u.get("folder") for u in untracked}
        made = {m.get("path") or m.get("folder") for b in ((rec or {}).get("builders") or {}).values() for m in b.get("made") or []}
        # a file the run downloaded, read and removed (TCEQ's package PDFs, whose text and digest are kept) is the run's own
        made |= {x for b in ((rec or {}).get("builders") or {}).values() for x in b.get("removed") or []}
        blind = sorted(x for x in strace_misses(trace_dir, wt) if x not in named and x not in made
                       and os.path.dirname(x) not in made and not os.path.exists(os.path.join(wt, x))) if use_strace else None
        stores = {s: {"built": os.path.exists(os.path.join(wt, s)),
                      "same_as_main_checkout": _sha(os.path.join(wt, s)) == _sha(os.path.join(ROOT, s))} for s in stores_of(source)}
        res = {"source": source, "commit": head, "exit": p.returncode, "seconds": secs, "inputs_record": rec is not None,
               "required_missing": (rec or {}).get("required_missing"), "optional_missing": optional,
               "untracked_read": untracked, "programs": {k: sorted(v) for k, v in sorted(progs.items())},
               "programs_not_on_runner": off_runner, "installed_on_runner": tools, "strace_misses_not_in_record": blind,
               "held_here_not_on_runner": here_only,
               "stores": stores, "tail": (p.stdout[-2500:] + "\n--- stderr ---\n" + p.stderr[-2500:])}
        res["passes"] = (p.returncode == 0 and rec is not None and not res["required_missing"] and not off_runner
                         and not untracked)
        if rec is not None:
            res["record"] = rec
        log(f"{source}: {'PASS' if res['passes'] else 'FAIL'}, exit {p.returncode} in {secs} s; "
            f"required missing {len(res['required_missing'] or [])}, optional missing {len(optional)}, "
            f"untracked read {len(untracked)}, programs {sorted(progs)}"
            + (f", strace-only misses {len(blind)}" if blind is not None else ""))
        return res
    finally:
        if keep:
            log(f"  kept {tmp}")
        else:
            subprocess.run(["git", "-C", ROOT, "worktree", "remove", "--force", wt], capture_output=True)
            shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("sources", nargs="+")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--python", default=sys.executable, help="the Python the builders run on: a virtualenv of requirements.txt alone")
    ap.add_argument("--strace", action="store_true", help="also trace every process for files looked for and not found")
    ap.add_argument("--keep", action="store_true", help="keep each worktree, its audit log and its traces")
    a = ap.parse_args(argv)
    res = []
    for s in a.sources:
        res.append(run(s, a.ref, a.python, a.strace, a.keep))
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    return 0 if all(r["passes"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
