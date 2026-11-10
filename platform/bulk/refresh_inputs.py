#!/usr/bin/env python3
"""A refresh's inputs record (oilfield-water round 8, step 75): what each of a source's builders read, what it looked for
and lacked, what it wrote and which programs it started, from the audit log platform/refresh.sh keeps, into
data/water/inputs/SOURCE.json.

    python3 platform/bulk/refresh_inputs.py SOURCE LOG --stores STORE ... [--optional GLOB=WHAT ...]

WHY. Four of the five faults in the first scheduled runs (the check-in of 2026-11-01) came from inputs GitHub's runner
lacks: git-ignored files (the GWDB parquet, the SDR occupied-cell index) and a system tool (pdftotext). A builder that
looks for a file, does not find it and carries on writes a store that reads as complete. So every refresh runs its
builders under an audit hook (platform/refresh_audit/sitecustomize.py), and this records, per builder, each path under
the repository it read, classed:
  tracked    a file git tracks and the checkout holds: the checkout's own (a file a sparse checkout leaves out is
             not one: looked for, it is missing, as it is on the runner);
  made       a file the run itself wrote: a download, or a store an earlier builder made (with its sha256);
  untracked  present, untracked and never written in the run: on a runner, only a restored cache can be one (sha256);
  missing    looked for and neither found nor written in the run: on a runner it is not there either.
and each program it started, with whether it was on PATH, and each module the repository's code imported that Python
lacked. A missing path, program or module ("program: NAME", "module: NAME") that neither OPTIONAL below nor the source
(--optional) declares optional, with what its builder does then, is a required input the run lacked: this exits 2, and
refresh.sh puts the source's stores back as they were and fails the run, so nothing built without it is proposed. Each
store is named with the builders that wrote it, so a store's inputs are theirs. Code (*.py) is counted, not listed: the
commit names it.

A file the shell wrote (refresh.sh's curl downloads) raises no audit event; one changed since the run began (--since,
the epoch second refresh.sh started its builders) is classed as made. A file a restored cache put down keeps the mtime
it was saved with, so it stays untracked.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VERSION = "refresh-inputs-1"
WRITE_MODES = set("wax+")
# A folder from which a builder made, read untracked or wrote more files than this is one entry: the folder, its file
# count and a digest over its files' names and digests. The climate job reads some 2,800 GHCN station files it
# downloads, and listed one by one they made its first record 14,476 lines (round 8, step 75).
GROUP_AT = 25
# Paths any refresh may look for and lack, each with what the builder does then (and says, in its store). A source's own
# come from refresh.sh (--optional).
OPTIONAL = {
    "data/gwdb/*.parquet": ("the GWDB tables, restored on a runner from the gwdb job's cache (round 8, step 75); without "
                            "them the county coverage carries its two GWDB rows, BRACS its GWDB marks and the recorder "
                            "wells their GWDB count from the stores as built, and each store says so"),
    # The fetchers' download cache and its manifests are git-ignored, and a run holds only what its own fetchers wrote:
    # the sdr job's write under data/sdr/raw, so no data/water/raw exists in its run at all (round 8, step 75).
    "data/water/raw": ("the fetchers' download cache, git-ignored and absent from a run whose fetchers write elsewhere: "
                       "the freshness page carries each store's recorded failures from freshness.json as committed"),
    "data/water/raw/*/manifest.json": ("a fetcher's manifest, git-ignored: the freshness page carries each store's "
                                       "recorded failures from freshness.json as committed, and the coverage reads none"),
    # Declared before it exists, in every checkout: the freshness page marks it MISSING, here as anywhere.
    "data/water/reclaimed_auth.json": ("declared before TCEQ answers the reclaimed-water request: the freshness page "
                                       "marks it MISSING, as in every checkout"),
}

# Each source's own: what its builders may look for and lack, and what they do then.
SOURCE_OPTIONAL: dict[str, dict[str, str]] = {}


def _sha(path: str) -> str | None:
    """A file's sha256 (16 hex digits); a directory's, over its files' names and digests in order."""
    try:
        h = hashlib.sha256()
        if os.path.isdir(path):
            for d, dirs, files in sorted(os.walk(path)):
                dirs.sort()
                for f in sorted(files):
                    fp = os.path.join(d, f)
                    h.update(os.path.relpath(fp, path).encode() + b"\0" + (_sha(fp) or "").encode() + b"\n")
            return h.hexdigest()[:16]
        with open(path, "rb") as fh:
            for b in iter(lambda: fh.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()[:16]
    except OSError:
        return None


def _files(paths, root: str, digests: bool = True) -> list:
    """Files as recorded: each with its sha256 (or its path alone, digests=False), and a folder holding more than GROUP_AT
    of them as one entry with the count and a digest over its files' names and digests."""
    by_dir: dict = {}
    for p in sorted(paths):
        if os.path.isfile(os.path.join(root, p)):
            by_dir.setdefault(os.path.dirname(p), []).append(p)
    out = []
    for d, members in sorted(by_dir.items()):
        if len(members) > GROUP_AT:
            h = hashlib.sha256()
            for p in members:
                h.update(p.encode() + b"\0" + (_sha(os.path.join(root, p)) or "").encode() + b"\n")
            out.append({"folder": d, "files": len(members), "sha256": h.hexdigest()[:16]})
        else:
            out += [{"path": p, "sha256": _sha(os.path.join(root, p))} if digests else p for p in members]
    return out


def tracked_files(root: str = ROOT) -> set[str]:
    """The files git tracks that the checkout holds. A sparse checkout leaves folders out, the runner's among them, and
    git still lists their files, tagged S (skip-worktree) by `ls-files -t`. Counted as tracked, the oil wells store's
    wells.meta.json read as the runner's own though its checkout lacked data/oil, and only strace saw the miss
    (2026-11-10); so those are not counted, and a builder that looks for one is missing it."""
    out = subprocess.run(["git", "-C", root, "ls-files", "-z", "-t"], capture_output=True, text=True, check=True).stdout
    return {e[2:] for e in out.split("\0") if e and not e.startswith("S ")}


def read_log(log_path: str) -> list[dict]:
    recs = []
    if os.path.exists(log_path):
        with open(log_path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    recs.append(json.loads(line))
                except ValueError:
                    continue
    return recs


def _optional(path: str, optional: dict) -> str | None:
    return next((what for pat, what in optional.items() if fnmatch.fnmatch(path, pat)), None)


def summarize(recs: list[dict], root: str = ROOT, tracked: set[str] | None = None, optional: dict | None = None,
              stores: list[str] | None = None, since: float | None = None) -> dict:
    """The inputs record's body from the audit log's records (see the module's docstring for the classes)."""
    tracked = tracked_files(root) if tracked is None else tracked
    optional = {**OPTIONAL, **(optional or {})}
    rel = lambda p: os.path.relpath(p, root)                         # noqa: E731
    written = set()                                     # every path the run wrote, made or renamed into place, at any time
    for r in recs:
        if r.get("ev") == "write" or (r.get("ev") == "open" and WRITE_MODES & set(r.get("mode", ""))):
            p = rel(r["path"])
            written.add(p)
            d = os.path.dirname(p)
            while d:
                written.add(d)
                d = os.path.dirname(d)

    def made_in_run(p: str) -> bool:
        if p in written:
            return True
        try:
            return since is not None and os.path.getmtime(os.path.join(root, p)) >= since
        except OSError:
            return False

    b_of = {}
    for r in recs:
        b = b_of.setdefault(r.get("by") or "?", {"tracked": set(), "made": set(), "untracked": set(), "missing": set(),
                                                 "wrote": set(), "removed": set(), "programs": {}, "modules": set(),
                                                 "code": set()})
        ev = r.get("ev")
        if ev == "exec":
            prog = r.get("prog") or "?"
            b["programs"][prog] = b["programs"].get(prog, True) and bool(r.get("found", True))
            continue
        if ev == "import":
            if not r.get("found", False):
                b["modules"].add(r.get("module") or "?")
            continue
        if "path" not in r:
            continue
        p = rel(r["path"])
        if ev == "write":
            (b["removed"] if r.get("op") in ("os.remove", "shutil.rmtree") else b["wrote"]).add(p)
            continue
        if ev == "open" and WRITE_MODES & set(r.get("mode", "")):
            b["wrote"].add(p)
            continue
        if p.endswith((".py", ".pyc")):
            if os.path.exists(os.path.join(root, p)):
                b["code"].add(p)
            continue
        if p in tracked:
            b["tracked"].add(p)
        elif made_in_run(p):
            b["made"].add(p)
        elif r.get("exists"):
            b["untracked"].add(p)
        else:
            b["missing"].add(p)
    builders, required = {}, []
    for by, b in sorted(b_of.items()):
        # a path looked for and missing, that the run never made and that is not there now
        miss = sorted(p for p in b["missing"] if not made_in_run(p) and not os.path.exists(os.path.join(root, p)))
        opt = [{"input": p, "then": _optional(p, optional)} for p in miss if _optional(p, optional)]
        req = [p for p in miss if not _optional(p, optional)]
        progs = [{"program": k, "found": v} for k, v in sorted(b["programs"].items())]
        for kind, names in (("program", [x["program"] for x in progs if not x["found"]]), ("module", sorted(b["modules"]))):
            for n in names:
                key = f"{kind}: {n}"
                (opt.append({"input": key, "then": _optional(key, optional)}) if _optional(key, optional) else req.append(key))
        required += [{"builder": by, "input": p} for p in req]
        builders[by] = {"tracked": sorted(b["tracked"]), "made": _files(b["made"], root), "untracked": _files(b["untracked"], root),
                        "missing_optional": opt, "missing_required": req, "programs": progs,
                        "code_files_read": len(b["code"]),
                        "wrote": _files(b["wrote"], root, digests=False),
                        "removed": sorted(b["removed"])}
    st = {}
    for s in stores or []:
        by = sorted(k for k, b in b_of.items() if any(w == s or w.startswith(s.rstrip("/") + "/") for w in b["wrote"]
                                                      if os.path.isfile(os.path.join(root, w))))
        st[s] = {"written_by": by, "sha256": _sha(os.path.join(root, s))}
    return {"stores": st, "builders": builders, "required_missing": required}


def _git_head(root: str) -> str | None:
    try:
        return subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("source")
    ap.add_argument("log")
    ap.add_argument("--stores", nargs="*", default=[])
    ap.add_argument("--optional", nargs="*", default=[], metavar="GLOB=WHAT",
                    help="a path (a glob, or 'program: NAME') this source may lack, with what its builder does then")
    ap.add_argument("--since", type=float, default=None, help="the epoch second the run's builders started")
    ap.add_argument("--root", default=ROOT, help="the checkout the builders ran in (this repository)")
    ap.add_argument("--out-dir", default=None, help="where the record goes (ROOT/data/water/inputs)")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root)
    out_dir = a.out_dir or os.path.join(root, "data", "water", "inputs")
    opt = dict(SOURCE_OPTIONAL.get(a.source) or {})
    for x in a.optional:
        k, _, v = x.partition("=")
        opt[k.strip()] = v.strip() or "carried by this source's builder, which says so in its store"
    body = summarize(read_log(a.log), root=root, optional=opt, stores=a.stores, since=a.since)
    rec = {"source": a.source, "version": VERSION, "built": dt.date.today().isoformat(), "commit": _git_head(root),
           "where": "GitHub's runner" if os.environ.get("GITHUB_ACTIONS") else "by hand",
           "rule": ("each path under the repository that the source's builders read, by builder: tracked (the "
                    "checkout's own), made (written in the run), untracked (present and never written: on a runner, a "
                    "restored cache), missing (looked for and never found); each program started, and each module the "
                    "code lacked. A missing input not declared optional fails the run, and the stores are kept as they "
                    "were"), **body}
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{a.source}.json")
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
        fh.write("\n")
    os.replace(path + ".tmp", path)
    count = lambda xs: sum(x.get("files", 1) if isinstance(x, dict) else 1 for x in xs)    # noqa: E731  (a folder entry counts its files)
    n = {k: sum(count(b[k]) for b in body["builders"].values()) for k in ("tracked", "made", "untracked", "missing_optional", "missing_required")}
    print(f"{a.source}: inputs of {len(body['builders'])} builder(s): {n['tracked']} tracked, {n['made']} made in the run, "
          f"{n['untracked']} untracked, {n['missing_optional']} optional and missing, {n['missing_required']} required "
          f"and missing → {os.path.relpath(path, root)}")
    if body["required_missing"]:
        print("required inputs missing: " + "; ".join(f"{m['input']} ({m['builder']})" for m in body["required_missing"]),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
