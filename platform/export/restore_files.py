#!/usr/bin/env python3
"""Rebuild the repository's text files from this Markdown set.

    python restore_files.py OUTPUT_FOLDER            rebuild every file into OUTPUT_FOLDER
    python restore_files.py --check                  read the set and check every file against its hash; write nothing

Run it from the folder that holds 00-START-HERE.md. It needs Python 3.8 or later and nothing else.

Two kinds of file come back:
  * the repository's own Markdown files, which sit unchanged under repo-markdown/ at their own paths;
  * every other text file (code, configuration, letters, text), each held whole inside a fenced block in one of the
    files under source/, between a line that starts "<!-- acre-file" and a line "<!-- /acre-file -->".
Each file is checked against the SHA-256 the set records for it. Data stores, PDFs and other binary files are not in
the set (02-MANIFEST lists them); they are not rebuilt here.
"""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OPEN = re.compile(rb'<!-- acre-file path="([^"]+)" bytes="(\d+)" sha256="([0-9a-f]{64})" newline="(yes|no)" '
                  rb'encoding="([a-z0-9-]+)" fence="(`+)" -->\n')
CLOSE = b"<!-- /acre-file -->\n"
BAD = set('<>:"|?*')


def sections(blob):
    """(path, bytes, sha256, the file's own bytes) for every file held in one Markdown file of source/."""
    at = 0
    while True:
        m = OPEN.search(blob, at)
        if not m:
            return
        path, size, sha, newline, enc, fence = (g.decode("ascii") if i != 0 else g.decode("utf-8") for i, g in enumerate(m.groups()))
        fence_b = fence.encode("ascii")
        first = blob.index(b"\n", m.end())                       # the end of the line that opens the fence
        assert blob[m.end():m.end() + len(fence_b)] == fence_b, f"{path}: the fence does not open where it should"
        end = blob.index(b"\n" + fence_b + b"\n", first)         # the line that closes it: the fence alone
        body = blob[first + 1:end + 1]
        assert blob[end + 1 + len(fence_b) + 1:].startswith(CLOSE), f"{path}: its closing line is missing"
        if newline == "no":                                      # the file ended without a line break; one was added
            body = body[:-1]
        if enc != "utf-8":                                       # shown as UTF-8 here; the file itself is in another encoding
            body = body.decode("utf-8").encode(enc)
        yield path, int(size), sha, body
        at = end + 1 + len(fence_b) + 1 + len(CLOSE)


def safe(path):
    parts = path.split("/")
    return (not path.startswith("/")) and all(p not in ("", ".", "..") for p in parts) and not (BAD & set(path))


def main():
    args = sys.argv[1:]
    check = args == ["--check"]
    if not check and len(args) != 1:
        raise SystemExit(__doc__)
    out = None if check else os.path.abspath(args[0])
    done = skipped = 0
    seen = set()

    def put(path, body, sha=None):
        nonlocal done, skipped
        if path in seen:
            raise SystemExit(f"{path} is held twice in the set")
        seen.add(path)
        if sha is not None and hashlib.sha256(body).hexdigest() != sha:
            raise SystemExit(f"{path}: the bytes read do not match the hash recorded for it; nothing more is written")
        if out is not None:
            if not safe(path):
                skipped += 1
                print(f"  left out, its name cannot be written on this system: {path}")
                return
            dest = os.path.join(out, *path.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as fh:
                fh.write(body)
        done += 1

    src = os.path.join(HERE, "source")
    for name in sorted(os.listdir(src)):
        if name.endswith(".md"):
            with open(os.path.join(src, name), "rb") as fh:
                for path, size, sha, body in sections(fh.read()):
                    if len(body) != size:
                        raise SystemExit(f"{path}: {len(body)} bytes read where {size} are recorded")
                    put(path, body, sha)
    hashes = {}
    with open(os.path.join(HERE, "repo-markdown.sha256"), encoding="utf-8") as fh:
        for ln in fh:
            sha, path = ln.rstrip("\n").split("  ", 1)
            hashes[path] = sha
    mirror = os.path.join(HERE, "repo-markdown")
    for path, sha in sorted(hashes.items()):
        with open(os.path.join(mirror, *path.split("/")), "rb") as fh:
            put(path, fh.read(), sha)
    what = "checked against their hashes" if check else f"written under {out}"
    print(f"{done:,} files {what}" + (f"; {skipped} left out" if skipped else ""))


if __name__ == "__main__":
    main()
