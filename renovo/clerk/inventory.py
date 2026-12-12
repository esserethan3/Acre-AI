"""Inventory a clerk delivery: one row per file with series, volume, pages and
whether the PDF has a text layer. Resumable -- results are cached by path, size
and modified time, so a second run only opens new or changed files, and
--budget stops a long first run cleanly to be continued later.
"""
import json, os, re, subprocess, time, collections

from .core import fingerprint, work_dir

KEEP = {".pdf", ".xlsx", ".xls", ".docx", ".doc", ".csv", ".txt"}


def _pdf_info(path, check_text=True):
    pages, has_text = None, None
    try:
        out = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60).stdout
        m = re.search(r"^Pages:\s+(\d+)", out, re.M)
        pages = int(m.group(1)) if m else None
        if not check_text:
            return pages, None
        # text layer: a scanned page yields almost nothing from pdftotext
        txt = subprocess.run(["pdftotext", "-l", "2", path, "-"], capture_output=True,
                             text=True, timeout=60).stdout
        has_text = len(re.sub(r"\s", "", txt)) > 200
    except (subprocess.SubprocessError, OSError):
        pass
    return pages, has_text


def run(cfg, budget=None, log=print):
    cache_path = os.path.join(work_dir(cfg), "inventory.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    folders = {v["folder"]: (code, v) for code, v in cfg["series"].items()}
    vol_rx = {code: re.compile(v["volume"]) for code, v in cfg["series"].items() if v.get("volume")}
    offsets = cfg.get("page_offsets", {})
    vzero = cfg.get("verified_zero", {})
    t0 = time.time()
    skipped = collections.Counter()
    done = stopped = 0
    for dirpath, _, files in os.walk(cfg["root"]):
        top = os.path.relpath(dirpath, cfg["root"]).replace("\\", "/").split("/")[0]
        code, spec = folders.get(top, (None, None))
        for fn in sorted(files):
            ext = os.path.splitext(fn)[1].lower()
            if ext not in KEEP:
                skipped[ext or "(none)"] += 1          # TIFF duplicates, Thumbs.db
                continue
            path = os.path.join(dirpath, fn)
            relp = os.path.relpath(path, cfg["root"]).replace("\\", "/")
            st = os.stat(path)
            key = "%s|%d|%d" % (relp, st.st_size, int(st.st_mtime))
            if relp in cache and cache[relp].get("_key") == key:
                continue
            if budget and time.time() - t0 > budget:
                stopped += 1
                continue
            rec = dict(_key=key, series=code or "UNMAPPED", rel_path=relp,
                       bytes=st.st_size, kind=ext.lstrip("."), pages=None,
                       has_text=None, volume=None, page_offset=0, offset_verified=False)
            if code in vol_rx:
                m = vol_rx[code].search(fn)
                if m:
                    vol = m.group(1).lstrip("0") or "0"
                    rec["volume"] = vol
                    o = offsets.get(code, {}).get(vol)
                    if o:
                        rec["page_offset"], rec["offset_verified"] = o["offset"], o.get("verified", False)
                    elif vol in vzero.get(code, []):
                        rec["offset_verified"] = True
            if ext == ".pdf":
                # scanned record books are known to be images; only the index
                # folders need the (slow, over a synced folder) text check
                rec["pages"], rec["has_text"] = _pdf_info(
                    path, check_text=(spec or {}).get("kind") != "images")
            rec["fingerprint"] = fingerprint(path)
            cache[relp] = rec
            done += 1
            if done % 50 == 0:
                json.dump(cache, open(cache_path, "w"))
                log("  %d files inventoried..." % done)
    json.dump(cache, open(cache_path, "w"))
    by = collections.defaultdict(lambda: [0, 0, 0])
    for r in cache.values():
        b = by[r["series"]]
        b[0] += 1; b[1] += r["pages"] or 0; b[2] += bool(r["has_text"])
    log("inventory: %d files cached (%d new this run)%s" % (
        len(cache), done, ", %d left for the next run" % stopped if stopped else ""))
    for s in sorted(by):
        log("  %-8s %5d files %8d pages  %4d with text" % (s, *by[s]))
    if skipped:
        log("  not inventoried (by extension): " + ", ".join("%s %d" % kv for kv in skipped.most_common()))
    return cache, stopped
