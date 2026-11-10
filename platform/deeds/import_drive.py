"""Copy a county's bulk real-property delivery (index + images, off the drive the clerk mails
back) into the deed-records store, one county per directory.

    python3 platform/deeds/import_drive.py Loving /media/drive                 # copy
    python3 platform/deeds/import_drive.py Loving /media/drive --plan          # size it, copy nothing
    python3 platform/deeds/import_drive.py Loving /media/drive --label 2026-11-update

In the container (deploy/docker-compose.yml, profile "tools") the drive is mounted read-only at
/drive and the store at /deeds:

    DEED_DRIVE=/media/drive docker compose -f deploy/docker-compose.yml --env-file deploy/.env \
        run --rm deeds-import Loving

Layout: $ACRE_DEEDS/<county>/<label>/ holds the delivery as it came off the drive (default
label "backfile"; a later monthly disc gets its own label), with manifest.csv (every file, its
size and mtime) and summary.json (bytes, file counts, the index files and image types found)
beside it. Nothing is renamed or converted: the clerk's index is read later, county by county.

The store is the expensive part of this — Harris alone is about 10 TB of images — so the copy
sizes itself first and refuses to start if the disk under $ACRE_DEEDS cannot take the whole
delivery plus a 2% margin. A re-run resumes: a file already in place with the same size and
mtime is skipped, and each file is written under a .part name and renamed only once complete,
so an interrupted copy never leaves a short file that looks finished.
"""
import argparse
import csv
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DEFAULT_STORE = os.path.join(ROOT, "cad_local", "deeds")
MARGIN = 0.02

IMAGE_EXT = {".tif", ".tiff", ".pdf", ".jpg", ".jpeg", ".png"}
INDEX_EXT = {".csv", ".txt", ".xls", ".xlsx", ".dbf", ".mdb", ".accdb", ".xml", ".json", ".dat"}
SKIP_NAMES = {"System Volume Information", "$RECYCLE.BIN", ".Spotlight-V100", ".Trashes", ".fseventsd", "Thumbs.db", ".DS_Store"}


def slug(county):
    """'San Patricio' -> 'san_patricio'. Letters, spaces, hyphens and apostrophes only."""
    c = county.strip()
    if not c or not re.fullmatch(r"[A-Za-z][A-Za-z '\-]*", c):
        raise ValueError(f"not a county name: {county!r}")
    return re.sub(r"[ '\-]+", "_", c).lower()


def walk(src):
    """Every file under src as (relative path, size, mtime), skipping the OS's own folders."""
    out = []
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_NAMES)
        for f in sorted(filenames):
            if f in SKIP_NAMES or f.endswith(".part"):
                continue
            p = os.path.join(dirpath, f)
            if os.path.islink(p):
                continue
            st = os.stat(p)
            out.append((os.path.relpath(p, src), st.st_size, int(st.st_mtime)))
    return out


def in_place(path, size, mtime):
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return False
    return st.st_size == size and int(st.st_mtime) == mtime


def plan(src, dest):
    """What a copy of src into dest would need: the files still to copy and their bytes."""
    files = walk(src)
    todo = [(rel, size, mtime) for rel, size, mtime in files if not in_place(os.path.join(dest, rel), size, mtime)]
    return files, todo, sum(s for _, s, _ in todo)


def free_bytes(path):
    """Free space on the disk that will hold path (its nearest existing parent)."""
    p = os.path.abspath(path)
    while not os.path.exists(p):
        p = os.path.dirname(p)
    return shutil.disk_usage(p).free


def summarize(files):
    kinds = {"image": 0, "index": 0, "other": 0}
    by_ext = {}
    index_files = []
    for rel, size, _ in files:
        ext = os.path.splitext(rel)[1].lower()
        by_ext[ext or "(none)"] = by_ext.get(ext or "(none)", 0) + 1
        if ext in IMAGE_EXT:
            kinds["image"] += 1
        elif ext in INDEX_EXT:
            kinds["index"] += 1
            index_files.append({"path": rel, "bytes": size})
        else:
            kinds["other"] += 1
    index_files.sort(key=lambda f: -f["bytes"])
    return {"files": len(files), "bytes": sum(s for _, s, _ in files), "kinds": kinds,
            "extensions": dict(sorted(by_ext.items(), key=lambda kv: -kv[1])), "index_files": index_files[:50]}


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:,.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024


def copy(src, dest, todo, log=print):
    done = 0
    total = sum(s for _, s, _ in todo)
    t0 = last = time.time()
    for rel, size, mtime in todo:
        target = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        part = target + ".part"
        shutil.copyfile(os.path.join(src, rel), part)
        os.utime(part, (mtime, mtime))
        os.replace(part, target)
        done += size
        if time.time() - last > 30:
            last = time.time()
            rate = done / max(last - t0, 1)
            log(f"  {human(done)} of {human(total)} ({100 * done / max(total, 1):.0f}%), {human(rate)}/s")
    return done


def write_manifest(dest, files):
    with open(os.path.join(dest, "manifest.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "bytes", "mtime"])
        w.writerows(files)


def run(county, src, store, label="backfile", dry=False, log=print):
    if not os.path.isdir(src):
        raise SystemExit(f"no drive at {src}")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", label):
        raise SystemExit(f"label must be letters, digits, dots, dashes or underscores: {label!r}")
    dest = os.path.join(store, slug(county), label)
    files, todo, need = plan(src, dest)
    if not files:
        raise SystemExit(f"nothing to copy: {src} is empty")
    free = free_bytes(store)
    log(f"{county}: {len(files):,} files, {human(sum(s for _, s, _ in files))} on the drive; "
        f"{len(todo):,} files / {human(need)} still to copy into {dest}")
    log(f"free on the store's disk: {human(free)}")
    if need * (1 + MARGIN) > free:
        raise SystemExit(f"not enough space: {human(need)} to copy (+2% margin) but {human(free)} free under {store}. "
                         f"Point ACRE_DEEDS at a bigger disk (deploy/.env) and run again.")
    if dry:
        log("plan only: nothing copied")
        return {"county": county, "dest": dest, "need": need, "free": free, "copied": 0}
    os.makedirs(dest, exist_ok=True)
    copied = copy(src, dest, todo, log=log)
    write_manifest(dest, files)
    s = summarize(files)
    s.update({"county": county, "label": label, "source": os.path.abspath(src),
              "imported": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "copied_this_run": copied})
    with open(os.path.join(dest, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(s, fh, indent=1)
    log(f"done: {human(copied)} copied; {s['kinds']['image']:,} images, {s['kinds']['index']:,} index-type files "
        f"(largest: {', '.join(f['path'] for f in s['index_files'][:3]) or 'none found'})")
    return {"county": county, "dest": dest, "need": need, "free": free, "copied": copied, "summary": s}


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("county", help='county name, e.g. "Loving" or "San Patricio"')
    ap.add_argument("source", nargs="?", default="/drive", help="the mounted drive (default /drive, the container's mount)")
    ap.add_argument("--label", default="backfile", help='this delivery\'s folder name (default "backfile")')
    ap.add_argument("--plan", action="store_true", help="size the copy and check the space; copy nothing")
    a = ap.parse_args(argv)
    run(a.county, a.source, os.environ.get("ACRE_DEEDS", DEFAULT_STORE), label=a.label, dry=a.plan)


if __name__ == "__main__":
    sys.exit(main())
