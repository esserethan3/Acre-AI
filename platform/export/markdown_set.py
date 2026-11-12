#!/usr/bin/env python3
"""The repository as a set of Markdown files, for a drive that keeps documents rather than a git checkout.

    python3 platform/export/markdown_set.py OUT_DIR [--commit REV]

The set is read from one commit's objects (main by default; the working tree is not read and not touched) and written
to OUT_DIR, which must lie outside the repository. It is built beside OUT_DIR, in OUT_DIR.partial, and moved into place
only when whole, so a run that stops leaves no half set where a set was. A folder already at OUT_DIR is replaced only
when it is an earlier set (it holds 00-START-HERE.md) or is empty; anything else there is refused, never deleted.

    OUT_DIR/00-START-HERE.md        what the set is, what is not in it, and how to turn it back into files
    OUT_DIR/01-INDEX.md             every Markdown file of the set and what it holds; the repository folder by folder
    OUT_DIR/02-MANIFEST/<top>.md    every file of the repository: path, bytes, git blob id, where it is in the set
    OUT_DIR/repo-markdown/...       the repository's own Markdown files, unchanged, at their own paths
    OUT_DIR/repo-markdown.sha256    their hashes
    OUT_DIR/source/<group>-NN.md    every other text file, whole, each in a fenced block
    OUT_DIR/restore_files.py        rebuilds the files from the set and checks each against its hash
    OUT_DIR.facts.json              the counts, beside the folder

WHAT IS RENDERED. Code, configuration, letters and other text of any size; a JSON file outside data/ and sources/ of at
most 100,000 bytes; every *.meta.json. WHAT IS LISTED ONLY: the data stores (JSON, GeoJSON, JSON lines) and binary
files (PDF, gzip, images, office documents), which Markdown cannot hold usefully. A file meant to be text that is not
UTF-8 is shown as UTF-8 with its encoding recorded, and comes back in that encoding; one that holds a NUL byte is listed
as binary.

HISTORY. Written for the set of 2026-11-11 (main at a6627217), which went to Ethan's drive, and moved into the repository
on 2026-11-12 so that the set can be made again after any merge. That set's start page also said where the files it does
not hold were kept that day; the one written here says only what any set can."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CAP = 1_000_000                       # a source file closes when the next file would take it past this
TEXT = {".py", ".js", ".ts", ".css", ".html", ".htm", ".sh", ".sql", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".txt", ".csv",
        ".tsv", ".vtt", ".srt", ".kml", ".xml", ".svg", ".example", ".conf", ".lock", ".pem", ".bat", ".ps1", ".ipynb"}
JSONISH = {".json", ".geojson", ".jsonl"}
LANG = {".py": "python", ".js": "javascript", ".ts": "typescript", ".css": "css", ".html": "html", ".htm": "html", ".sh": "bash",
        ".sql": "sql", ".yml": "yaml", ".yaml": "yaml", ".toml": "toml", ".json": "json", ".geojson": "json", ".jsonl": "json",
        ".csv": "csv", ".xml": "xml", ".svg": "xml", ".kml": "xml", ".ipynb": "json", ".bat": "bat"}
TWO_LEVEL = ("platform", "data", "records_requests", "docs", ".claude")
BAD = set('<>:"|?*')
START = "00-START-HERE.md"
PARTIAL_MARK = ".markdown-set-partial"   # what makes OUT_DIR.partial this exporter's own, to be cleared on the next run


def kind(path: str, size: int) -> str:
    """md, text, data or binary: what the set does with a file."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".md":
        return "md"
    if path.endswith(".meta.json"):
        return "text"
    if ext in TEXT or ext == "":
        return "text"
    if ext in JSONISH:
        return "text" if size <= 100_000 and not path.startswith(("data/", "sources/")) else "data"
    return "binary"


def group_of(path: str) -> str:
    parts = path.split("/")
    if len(parts) == 1:
        return "root"
    if parts[0] in TWO_LEVEL and len(parts) > 2:
        return parts[0] + "/" + parts[1]
    return parts[0]


def slug(group: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", group).strip("-").lower() or "root"


def n(x: int) -> str:
    return f"{x:,}"


def mb(x: int) -> str:
    return f"{x / 1e6:,.1f} MB" if x >= 100_000 else f"{x / 1e3:,.1f} KB"


def git(repo: str, *args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", repo, *args], input=data, check=True, capture_output=True).stdout


def read_commit(repo: str, rev: str) -> tuple[dict, list, dict]:
    """The commit (its id, time, subject, and the repository's name where its origin gives one), every file in it as
    (path, bytes, blob id, mode), and the bytes of each file the set renders."""
    full = git(repo, "rev-parse", rev + "^{commit}").decode().strip()
    when = git(repo, "show", "-s", "--format=%cI", full).decode().strip()
    subject = git(repo, "show", "-s", "--format=%s", full).decode().strip()
    try:
        origin = git(repo, "remote", "get-url", "origin").decode().strip()
    except subprocess.CalledProcessError:
        origin = ""
    m = re.search(r"github\.com[:/]+([^/]+/[^/]+?)(?:\.git)?/?$", origin)
    name = m.group(1) if m else os.path.basename(os.path.abspath(repo))
    files = []
    for ln in git(repo, "ls-tree", "-r", "-l", "-z", full).split(b"\0"):
        if not ln:
            continue
        meta, path = ln.split(b"\t", 1)
        mode, typ, sha, size = meta.split()
        if typ == b"blob":
            files.append((path.decode("utf-8"), int(size), sha.decode(), mode.decode()))
    files.sort()
    odd = [p for p, *_ in files if '"' in p or "\n" in p]
    if odd:
        raise SystemExit(f"a path holds a quotation mark or a line break, which the set cannot name: {odd[:3]}")
    wanted = [f for f in files if kind(f[0], f[1]) in ("md", "text")]
    proc = git(repo, "cat-file", "--batch", data="".join(f[2] + "\n" for f in wanted).encode())
    blobs: dict[str, bytes] = {}
    at = 0
    for path, size, sha, _mode in wanted:
        nl = proc.index(b"\n", at)
        head = proc[at:nl].split()
        if head[0].decode() != sha or int(head[2]) != size:
            raise SystemExit(f"{path}: git gave {head!r} for blob {sha}")
        blobs[path] = proc[nl + 1:nl + 1 + size]
        at = nl + 1 + size + 1
    return {"commit": full, "when": when, "subject": subject, "name": name}, files, blobs


def _decoded(raw: bytes) -> tuple[str, str]:
    """(text, encoding): UTF-8 where it is, else the first of cp1252 and latin-1 that gives the bytes back exactly."""
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    for enc in ("cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            if text.encode(enc) == raw:
                return text, enc
        except UnicodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def section(path: str, raw: bytes) -> tuple[bytes, str]:
    """One file's section of a source file: its heading, its line of facts, and the file whole inside a fence longer
    than any run of backticks in it, between the two marker lines restore_files.py reads. And the encoding it is in."""
    text, enc = _decoded(raw)
    shown = text.encode("utf-8")
    newline = "yes" if shown.endswith(b"\n") else "no"
    if newline == "no":
        shown += b"\n"
    runs = re.findall(rb"`+", shown)
    fence = "`" * max(3, max((len(r) for r in runs), default=0) + 1)
    lang = LANG.get(os.path.splitext(path)[1].lower(), "text")
    lines = shown.count(b"\n")
    head = (f"## `{path}`\n\n{n(len(raw))} bytes · {n(lines)} lines"
            + (f" · stored as {enc}, shown here as UTF-8" if enc != "utf-8" else "")
            + (" · the file ends without a line break" if newline == "no" else "") + "\n\n"
            + f'<!-- acre-file path="{path}" bytes="{len(raw)}" sha256="{hashlib.sha256(raw).hexdigest()}" newline="{newline}" '
              f'encoding="{enc}" fence="{fence}" -->\n{fence}{lang}\n')
    return head.encode("utf-8") + shown + f"{fence}\n<!-- /acre-file -->\n\n".encode(), enc


def _refuse_out(out: str, repo: str) -> None:
    o, r = os.path.realpath(out), os.path.realpath(repo)
    if o == r or o.startswith(r + os.sep) or r.startswith(o + os.sep):
        raise SystemExit(f"REFUSING: {out} is inside the repository, or holds it; the set is written outside it")
    if os.path.lexists(out):
        if not os.path.isdir(out) or os.path.islink(out):
            raise SystemExit(f"REFUSING: {out} is there and is not a folder")
        if os.listdir(out) and not os.path.exists(os.path.join(out, START)):
            raise SystemExit(f"REFUSING: {out} holds files and is not an earlier set (no {START}); nothing is deleted")
    part = out + ".partial"
    if os.path.lexists(part) and not (os.path.isdir(part) and not os.path.islink(part)
                                      and (not os.listdir(part) or os.path.exists(os.path.join(part, PARTIAL_MARK)))):
        raise SystemExit(f"REFUSING: {part} is there and is not a set this exporter left half made; nothing is deleted")


def export(repo: str, rev: str, out: str) -> dict:
    """Write the set for one commit to out, and return its facts."""
    _refuse_out(out, repo)
    c, files, blobs = read_commit(repo, rev)
    final, out = out, out + ".partial"
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, "source"))
    os.makedirs(os.path.join(out, "02-MANIFEST"))
    open(os.path.join(out, PARTIAL_MARK), "w").close()
    facts = _write(out, c, files, blobs)
    os.remove(os.path.join(out, PARTIAL_MARK))
    if os.path.exists(final):
        shutil.rmtree(final)
    os.replace(out, final)
    with open(final.rstrip("/" + os.sep) + ".facts.json", "w", encoding="utf-8") as fh:
        json.dump(facts, fh, indent=1)
    return facts


def _write(out: str, c: dict, files: list, blobs: dict) -> dict:
    """The set's files, written into out; its facts returned."""
    full, when, name = c["commit"], c["when"], c["name"]
    where: dict[str, str] = {}                          # path -> where it is in the set, or why it is not
    nul: list[str] = []

    # the repository's own Markdown files, unchanged
    md_hash = []
    for path, size, _sha, _mode in files:
        if kind(path, size) != "md":
            continue
        if BAD & set(path):
            where[path] = "not in this set (its name cannot be written on every system)"
            continue
        dest = os.path.join(out, "repo-markdown", *path.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(blobs[path])
        md_hash.append((hashlib.sha256(blobs[path]).hexdigest(), path))
        where[path] = "repo-markdown/" + path
    with open(os.path.join(out, "repo-markdown.sha256"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join(f"{h}  {p}\n" for h, p in md_hash))

    # every other text file, whole, in fenced blocks, grouped by folder into files of about CAP bytes
    by_group: dict[str, list] = collections.OrderedDict()
    other_enc = []
    for path, size, _sha, _mode in files:
        if kind(path, size) != "text":
            continue
        raw = blobs[path]
        if b"\0" in raw:
            where[path] = "not in this set (binary)"
            nul.append(path)
            continue
        sec, enc = section(path, raw)
        if enc != "utf-8":
            other_enc.append([path, enc])
        by_group.setdefault(group_of(path), []).append((path, size, sec))
    bundles = []                                        # (file name, group, [(path, size)], bytes)
    for g, items in by_group.items():
        parts, cur, cur_bytes = [], [], 0
        for item in items:
            if cur and cur_bytes + len(item[2]) > CAP:
                parts.append(cur)
                cur, cur_bytes = [], 0
            cur.append(item)
            cur_bytes += len(item[2])
        if cur:
            parts.append(cur)
        for i, part in enumerate(parts, 1):
            fname = f"{slug(g)}-{i:02d}.md"
            label = "the repository's top folder" if g == "root" else f"`{g}/`"
            head = (f"# {name} source: {g if g != 'root' else 'top folder'}" + (f" (part {i} of {len(parts)})" if len(parts) > 1 else "")
                    + f"\n\nFiles of {label}, each whole and unchanged inside a fenced block. From `{name}` at `{full[:8]}` "
                    f"({when[:10]}). `restore_files.py` rebuilds them and checks each against its hash.\n\n"
                    f"## Files in this part ({len(part)})\n\n" + "".join(f"- `{p}` ({n(s)} bytes)\n" for p, s, _ in part) + "\n---\n\n")
            body = head.encode("utf-8") + b"".join(sec for _, _, sec in part)
            with open(os.path.join(out, "source", fname), "wb") as fh:
                fh.write(body)
            for p, _s, _x in part:
                where[p] = "source/" + fname
            bundles.append((fname, g, [(p, s) for p, s, _ in part], len(body)))
    for path, size, _sha, _mode in files:
        if path not in where:
            where[path] = "not in this set (" + ("data store" if kind(path, size) == "data" else "binary") + ")"

    # the manifest, one file for each top folder
    tops: dict[str, list] = collections.OrderedDict()
    for f in files:
        tops.setdefault(f[0].split("/")[0] if "/" in f[0] else "(top folder)", []).append(f)
    man_files = []
    for top, rows in tops.items():
        fname = f"{slug(top) if top != '(top folder)' else 'top-folder'}.md"
        inset = sum(1 for r in rows if not where[r[0]].startswith("not in"))
        txt = (f"# Manifest: {top}\n\n{n(len(rows))} files, {mb(sum(r[1] for r in rows))}; {n(inset)} of them are whole in this "
               f"set. From `{name}` at `{full[:8]}`. The id is the file's git blob id (`git hash-object FILE` prints it).\n\n"
               "| path | bytes | git blob id | in this set |\n|---|---:|---|---|\n"
               + "".join(f"| `{p}` | {n(s)} | `{sha}` | {where[p]} |\n" for p, s, sha, _ in rows))
        with open(os.path.join(out, "02-MANIFEST", fname), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(txt)
        man_files.append((fname, top, len(rows), sum(r[1] for r in rows), inset))

    # the index
    dirs: dict[str, list] = collections.OrderedDict()
    for p, s, _sha, _mode in files:
        parts = p.split("/")
        key = "(top folder)" if len(parts) == 1 else (parts[0] + "/" + parts[1] if len(parts) > 2 and parts[0] in TWO_LEVEL else parts[0])
        d = dirs.setdefault(key, [0, 0, 0, 0])
        d[0] += 1
        d[1] += s
        if not where[p].startswith("not in"):
            d[2] += 1
            d[3] += s
    in_set = [f for f in files if not where[f[0]].startswith("not in")]
    out_set = [f for f in files if where[f[0]].startswith("not in")]
    idx = (f"# Index\n\nThe repository `{name}` at `{full[:8]}` ({when[:10]}): {n(len(files))} files, "
           f"{mb(sum(f[1] for f in files))}. {n(len(in_set))} of them ({mb(sum(f[1] for f in in_set))}) are whole in this set; the "
           f"other {n(len(out_set))} ({mb(sum(f[1] for f in out_set))}) are data stores and binary files, listed in `02-MANIFEST/`.\n\n"
           "## The repository, folder by folder\n\n| folder | files | size | whole in this set | their size |\n|---|---:|---:|---:|---:|\n"
           + "".join(f"| `{k}` | {n(v[0])} | {mb(v[1])} | {n(v[2])} | {mb(v[3])} |\n" for k, v in dirs.items())
           + f"\n## The repository's own Markdown files ({n(len(md_hash))})\n\nUnchanged, under `repo-markdown/` at their own paths.\n\n"
           "| folder | files |\n|---|---:|\n"
           + "".join(f"| `repo-markdown/{k}` | {n(v)} |\n"
                     for k, v in sorted(collections.Counter(os.path.dirname(p) or "." for _, p in md_hash).items()))
           + f"\n## The source files ({n(len(bundles))} Markdown files holding {n(sum(len(b[2]) for b in bundles))} files)\n\n"
           "| Markdown file | holds | files | size |\n|---|---|---:|---:|\n"
           + "".join(f"| `source/{fname}` | " + ("the top folder" if g == "root" else f"`{g}/`")
                     + (f": `{items[0][0]}`" + (f" to `{items[-1][0]}`" if len(items) > 1 else "")) + f" | {n(len(items))} | {mb(size)} |\n"
                     for fname, g, items, size in bundles)
           + "\n## The manifest\n\n| Markdown file | folder | files | size | whole in this set |\n|---|---|---:|---:|---:|\n"
           + "".join(f"| `02-MANIFEST/{fname}` | `{top}` | {n(c_)} | {mb(b)} | {n(i)} |\n" for fname, top, c_, b, i in man_files))
    with open(os.path.join(out, "01-INDEX.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(idx)

    data = [f for f in out_set if "data store" in where[f[0]]]
    binary = [f for f in out_set if "data store" not in where[f[0]]]
    n_src = sum(len(b[2]) for b in bundles)
    start = (f"# {name} as Markdown: start here\n\n"
             f"This folder is the repository `{name}` written out as Markdown files, so that it can be kept on any drive and "
             f"read without GitHub. It was made from commit `{full[:8]}` of {when[:10]} (\"{c['subject']}\").\n\n"
             "## What is here\n\n| Where | What | How much |\n|---|---|---|\n"
             f"| `repo-markdown/` | the repository's own Markdown documents, unchanged, at their own paths | {n(len(md_hash))} files |\n"
             f"| `source/` | every other text file, whole: the code, the configuration, the letters and the text. Each file sits in "
             f"a fenced block under a heading that gives its path | {n(n_src)} files inside {n(len(bundles))} Markdown files |\n"
             "| `01-INDEX.md` | which Markdown file holds what, and the repository folder by folder | |\n"
             f"| `02-MANIFEST/` | every file of the repository, one table for each top folder: its path, size and git id, and where "
             f"it is in this set | {n(len(files))} rows |\n"
             f"| `restore_files.py` | turns the set back into the {n(len(in_set))} files, each checked against its hash | |\n\n"
             "## What is not here\n\n"
             f"The other {n(len(out_set))} files ({mb(sum(f[1] for f in out_set))}) are not text, and Markdown cannot hold them "
             f"usefully: {n(len(data))} data stores (JSON and GeoJSON, {mb(sum(f[1] for f in data))}) and {n(len(binary))} binary "
             f"files (compressed stores, PDFs, images, office documents; {mb(sum(f[1] for f in binary))}). `02-MANIFEST/` lists "
             "each with its size and git id; the files themselves are in the repository.\n\n"
             "## Turning it back into files\n\n"
             "With Python 3.8 or later, from this folder:\n\n"
             "    python restore_files.py --check            reads the set and checks every file against its hash\n"
             "    python restore_files.py OUTPUT_FOLDER      writes every file it holds under OUTPUT_FOLDER\n\n"
             "## Where to start reading\n\n"
             "`repo-markdown/README.md`, then `repo-markdown/platform/README.md` and `repo-markdown/platform/RUN.md`.\n")
    with open(os.path.join(out, START), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(start)
    shutil.copy(os.path.join(HERE, "restore_files.py"), os.path.join(out, "restore_files.py"))
    facts = {"commit": full, "when": when, "subject": c["subject"], "name": name, "files": len(files),
             "bytes": sum(f[1] for f in files), "in_set": len(in_set), "in_set_bytes": sum(f[1] for f in in_set),
             "md": len(md_hash), "source_files": n_src, "bundles": len(bundles),
             "largest_bundle": max((b[3] for b in bundles), default=0), "data": len(data), "binary": len(binary),
             "other_encoding": other_enc, "nul": sorted(nul), "manifest_files": len(man_files)}
    return facts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", help="the folder to write the set to, outside the repository")
    ap.add_argument("--commit", default="main", help="the commit to export (default: main)")
    ap.add_argument("--repo", default=ROOT, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    f = export(a.repo, a.commit, os.path.abspath(a.out))
    print(f"{n(f['files'])} files at {f['commit'][:8]}: {n(f['in_set'])} whole in the set ({n(f['md'])} Markdown as they are, "
          f"{n(f['source_files'])} in {f['bundles']} source files), {n(f['files'] - f['in_set'])} listed only; "
          f"{len(f['other_encoding'])} not UTF-8, {len(f['nul'])} with a NUL byte → {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
