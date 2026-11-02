#!/usr/bin/env python3
"""release_manifest — what a meeting release was built from, as markdown on stdout.

    python3 platform/docs/meeting/release_manifest.py > platform/docs/meeting/release-manifest.data.md

The commit (and whether the tree had uncommitted changes), the parcel index (files, rows, bytes, build date),
and a SHA-256 for every store a site page reads: the overlays, the water stores, the rule files. A store that
changes changes its hash, so two packs built from the same commit and the same hashes are the same release.
Nothing here reads a credential, a user store or a report; the portal's own SQLite store is not listed."""
from __future__ import annotations
import glob, hashlib, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
STORES = ("data/overlays/*.geojson", "data/overlays/*.meta.json", "data/water/*.json", "data/water/*.json.gz",
          "data/water/*.yaml", "county_rules.yaml", "data/pws/*.json", "data/gwdb/*.meta.json",
          "data/hazards/*.json.gz", "data/incentives/*.json.gz", "data/market/*.json.gz", "data/heritage/*.json.gz")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main() -> None:
    sha = git("rev-parse", "HEAD")
    # the documented usage redirects into release-manifest.data.md, which the shell truncates before this runs:
    # that file is this script's own output, not an uncommitted change to the release
    dirty = bool(git("status", "--porcelain", "--untracked-files=no", "--", ".", ":!platform/docs/meeting/release-manifest.data.md"))
    out = [f"# Release data manifest — {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}", "",
           f"- commit: `{sha}`{' (with uncommitted changes)' if dirty else ''}",
           f"- branch: `{git('rev-parse', '--abbrev-ref', 'HEAD')}`"]
    idx = sorted(glob.glob(os.path.join(ROOT, "cad_local", "index", "*.parquet")))
    rows = None
    try:
        import duckdb
        rows = duckdb.connect().execute("select count(*) from read_parquet(?, union_by_name=true)", [idx]).fetchone()[0]
    except Exception as e:                                   # the manifest still says what it could not count
        print(f"index rows not counted: {e}", file=sys.stderr)
    built = None
    try:                                     # the index's own record of when each county was indexed (as make_fallback reads it)
        meta = json.load(open(os.path.join(ROOT, "cad_local", "index", ".meta.json")))
        built = max(str((c or {}).get("indexed") or "") for c in (meta.get("counties") or {}).values())[:16] or None
    except (OSError, ValueError):
        built = None
    # the index's own record of every county's build (minute, rows, bytes, schema): two releases with the same
    # commit and store hashes but a re-stamped county differ here, and nowhere else in this manifest
    meta_path = os.path.join(ROOT, "cad_local", "index", ".meta.json")
    meta_sha = sha256(meta_path)[:16] if os.path.exists(meta_path) else None
    size = sum(os.path.getsize(p) for p in idx)
    out += [f"- parcel index: {len(idx)} county files, {rows if rows is not None else 'not counted'} rows, "
            f"{size / 1e9:.2f} GB{f', last county indexed {built}' if built else ''}",
            f"- index build record: `cad_local/index/.meta.json` sha256 `{meta_sha or 'missing'}`", "",
            "| store | bytes | sha256 |", "|---|---:|---|"]
    seen = set()
    for pat in STORES:
        for p in sorted(glob.glob(os.path.join(ROOT, pat))):
            if p in seen:
                continue
            seen.add(p)
            out.append(f"| `{os.path.relpath(p, ROOT)}` | {os.path.getsize(p):,} | `{sha256(p)[:16]}` |")
    print("\n".join(out))


if __name__ == "__main__":
    main()
