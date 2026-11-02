#!/usr/bin/env python3
"""
taxroll_sweep — every county in data/taxroll/sources.yaml: fetch the
district's export, read it into cad_local/<County>.taxroll.json, stamp the
county file (taxroll_bulk) and drop the download.
    python3 platform/etl/taxroll_sweep.py --all [--redo] [--only Kaufman,Hardin]
    python3 platform/etl/taxroll_sweep.py --status
A ledger (cad_local/.taxroll.json) records each county's outcome — ok with
the counts, or the reason it did not stamp (download failed, not a PACS
export, the export's ids match none of the county's keys) — so a re-run
skips what is done and retries what is not. One county at a time: the
largest exports unpack to gigabytes of text and are streamed, never
extracted. build_index --stale afterwards puts the stamps in the index.
"""
from __future__ import annotations
import argparse, hashlib, json, os, sys, time, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl")); sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import taxroll_import as ti                                          # noqa: E402
import taxroll_bulk as tb                                            # noqa: E402

CA = "/root/.ccr/ca-bundle.crt"
CAD = os.path.join(ROOT, "cad_local")
LEDGER = os.path.join(CAD, ".taxroll.json")
SOURCES = os.path.join(ROOT, "data", "taxroll", "sources.yaml")
MIN_MATCH = 0.5          # the export must hold at least this share of the county's sampled keys to be stamped


def sources() -> dict:
    import yaml
    with open(SOURCES, encoding="utf-8") as fh:
        return yaml.safe_load(fh)["counties"]


def ledger() -> dict:
    if os.path.exists(LEDGER):
        with open(LEDGER, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def record(county: str, entry: dict) -> None:
    """Read-modify-write under a lock: batches of counties run side by side."""
    import fcntl
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with open(LEDGER + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        led = ledger()
        prev = led.get(county) or {}
        if entry.get("status") != "ok" and prev.get("status") == "ok":
            # A REFRESH THAT FAILS DOES NOT UNIMPORT THE ROLL. The county file
            # still carries the stamps of the last good import and the roll
            # file is still on disk; the ledger keeps that entry and records
            # the failed attempt beside it, so the report says "imported
            # 2026-09-07, refresh failed 2026-09-15" instead of "not imported".
            led[county] = dict(prev, refresh_failed={"at": time.strftime("%Y-%m-%d %H:%M"), "status": entry.get("status"),
                                                     "why": str(entry.get("why") or "")[:300]})
        else:
            led[county] = dict(entry, at=time.strftime("%Y-%m-%d %H:%M"))
        tmp = LEDGER + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=1, sort_keys=True)
        os.replace(tmp, LEDGER)


def curl_download(url: str, dest: str, tries: int = 3) -> bool:
    """curl with a browser signature and resume: the districts' WordPress
    hosts answer urllib's signature with a challenge page."""
    import subprocess
    for i in range(tries):
        r = subprocess.run(["curl", "-sSL", "-C", "-", "-m", "1800", "--retry", "2", "-A", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
                            "-o", dest, url], capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(dest) and os.path.getsize(dest) > 1000:
            return True
        if r.returncode == 33 and os.path.exists(dest) and os.path.getsize(dest) > 1000:   # range not supported: the file is whole
            return True
        print(f"    download failed (attempt {i + 1}): {r.stderr.strip()[:120]}", flush=True)
        time.sleep(3 * (i + 1))
    return False


def plain_download(url: str, dest: str) -> bool:
    """A text or CSV export (no zip to verify): streamed to disk with a browser signature."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128.0.0.0 Safari/537.36"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as fh:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
        return os.path.getsize(dest) > 1000
    except Exception as e:                                        # noqa: BLE001
        print(f"    download failed: {e}", flush=True)
        return False


def fingerprint(path: str) -> dict:
    """sha256 and byte count of what was actually read, taken before it is deleted.

    The sweep does not keep the district's file — 59 rolls is tens of gigabytes
    and the disk is finite. That was a reasonable call and it had a cost nobody
    priced: once the bytes are gone, no later run can prove which bytes an
    artifact came from. Matching a filename and a roll date is not the same
    claim; two downloads a fortnight apart carry the same name and the same
    printed as-of, and a district may correct a file in place without renaming
    it. So the bytes get fingerprinted on the way past, and the digest is small
    enough to keep forever.

    A district delivered as several files (Harris, Tarrant) is one manifest:
    every member name with its own digest, folded into a digest of that list,
    so adding, dropping or changing any member changes the answer.
    """
    def digest(f: str) -> tuple:
        h, n = hashlib.sha256(), 0
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk); n += len(chunk)
        return h.hexdigest(), n
    if os.path.isfile(path):
        sha, n = digest(path)
        return {"source_name": os.path.basename(path), "source_sha256": sha, "source_bytes": n}
    if not os.path.isdir(path):
        return {}
    parts = []
    for name in sorted(os.listdir(path)):
        f = os.path.join(path, name)
        if os.path.isfile(f):
            sha, n = digest(f)
            parts.append({"name": name, "sha256": sha, "bytes": n})
    if not parts:
        return {}
    roll = hashlib.sha256("\n".join(f"{q['name']} {q['sha256']} {q['bytes']}" for q in parts).encode()).hexdigest()
    return {"source_name": f"{len(parts)} file(s)", "source_sha256": roll,
            "source_bytes": sum(q["bytes"] for q in parts), "source_files": parts}


PCLOUD_API = "https://api.pcloud.com"
PCLOUD_PICK = r"(?i)CERTIFIED.*\.zip$"


def is_pcloud_share(url: str) -> bool:
    """A pCloud public-link page (u.pcloud.link/publink/show?code=…)."""
    return "pcloud.link/publink" in (url or "") and "code=" in (url or "")


def pcloud_code(url: str) -> str | None:
    import urllib.parse as up
    return (up.parse_qs(up.urlsplit(url).query).get("code") or [None])[0]


def pcloud_files(meta: dict) -> list[dict]:
    """Every file under a public link's folder tree, flattened."""
    out = []
    stack = [meta]
    while stack:
        m = stack.pop()
        if m.get("isfolder"):
            stack.extend(m.get("contents") or [])
        elif m.get("fileid"):
            out.append(m)
    return out


def pick_newest(files: list[dict], pattern: str | None) -> dict | None:
    """The newest file whose name matches the pattern (by the share's own
    modified time), or None. Nothing is guessed from a folder name."""
    import re
    from email.utils import parsedate_to_datetime
    rx = re.compile(pattern or PCLOUD_PICK)
    hits = [f for f in files if rx.search(f.get("name") or "")]
    def when(f):
        try:
            return parsedate_to_datetime(f.get("modified") or "").timestamp()
        except (TypeError, ValueError):
            return 0.0
    return max(hits, key=when) if hits else None


def pcloud_resolve(share_url: str, pattern: str | None = None) -> tuple[str | None, str]:
    """(direct download url, file name) for the newest matching file behind a
    pCloud public link, through pCloud's documented public-link API
    (showpublink, getpublinkdownload); (None, why) when nothing matches."""
    import json as _json, ssl, urllib.request
    code = pcloud_code(share_url)
    if not code:
        return None, "no code in the share link"
    ctx = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)
    def get(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "acre-taxroll-sweep"}), context=ctx, timeout=60) as r:
            return _json.load(r)
    meta = get(f"{PCLOUD_API}/showpublink?code={code}")
    if meta.get("result") != 0:
        return None, f"pCloud says {meta.get('error') or meta.get('result')}"
    f = pick_newest(pcloud_files(meta.get("metadata") or {}), pattern)
    if not f:
        return None, f"no file on the share matches {pattern or PCLOUD_PICK}"
    d = get(f"{PCLOUD_API}/getpublinkdownload?code={code}&fileid={f['fileid']}")
    if d.get("result") != 0 or not d.get("hosts"):
        return None, f"pCloud gave no download for {f['name']}: {d.get('error') or d.get('result')}"
    return "https://" + d["hosts"][0] + d["path"], f["name"]


def one(county: str, src: dict, cad_dir: str = CAD, keep: bool = False,
        keys_dir: str | None = None, stamp: bool = True) -> dict:
    """cad_dir is where the artifact is WRITTEN; keys_dir is where the county's
    own parcel keys are READ from. They differ only for a measurement run
    (taxroll_recheck), which must choose the export's key column against the
    real county file while writing nowhere near production. stamp=False leaves
    the county file alone for the same reason."""
    from statewide_pull import fetch
    t0 = time.time()
    district = src.get("district", "auto")
    workdir = os.path.join(cad_dir, "src", "taxroll", county.replace(" ", "_"))
    os.makedirs(workdir, exist_ok=True)
    try:
        if district in ("hcad", "dcad", "wcad"):
            path = ti.fetch_district(district, workdir, int(src.get("year") or time.strftime("%Y")) - 1)
        elif district == "tad":
            path = workdir
            for u in (src["url"], src.get("exemptions_url")):
                if u and not fetch(u, os.path.join(workdir, u.split("/")[-1].replace("(", "_").replace(")", "_"))):
                    return {"status": "download_failed", "why": u}
        elif src.get("file") and os.path.exists(src["file"]):
            # A file already on disk (handed over by a measurement run, or
            # fetched by hand from a share the crawler cannot follow): read
            # it where it lies and leave it there.
            path = os.path.abspath(src["file"]); keep = True
        else:
            import urllib.parse as up
            src_url = src["url"]
            if is_pcloud_share(src_url):
                # A district that keeps its roll on a pCloud share (Brazoria)
                # publishes a folder, not a file: pCloud's public-link API
                # lists it and hands out a direct download for the newest
                # file the registry's `pick` pattern names.
                src_url, picked = pcloud_resolve(src_url, src.get("pick"))
                if not src_url:
                    return {"status": "download_failed", "why": f"{src['url']} — {picked}"}
            url = up.quote(src_url, safe=":/?=&%+,()")
            name = up.unquote(src_url.split("/")[-1].split("?")[0]) or "export.zip"
            if is_pcloud_share(src["url"]):
                name = picked
            # A download handler names the file in its query (Archer:
            # /Forms/ExcelDownload?subPath=Data Records&fileName=…Roll….csv); the
            # path's last segment is then the handler, not the file.
            qs = up.parse_qs(up.urlsplit(src["url"]).query)
            for k in ("fileName", "filename", "file", "name"):
                v = (qs.get(k) or [""])[0].replace("+", " ").strip()
                if v and "." in v and ("." not in name or name.lower().endswith((".ashx", ".aspx", ".asp", ".php"))):
                    name = os.path.basename(v.replace("\\", "/")); break
            path = os.path.join(workdir, name.replace(" ", "_"))
            if not path.lower().endswith((".zip", ".7z", ".txt", ".csv", ".xlsx", ".xls")):
                path += ".zip"
            if not curl_download(url, path):
                return {"status": "download_failed", "why": src["url"]}
            if path.lower().endswith(".zip") and not zipfile.is_zipfile(path):
                return {"status": "download_failed", "why": f"{src['url']} — the response is not a zip (a challenge page, or the file moved)"}
        if district == "auto":
            district = ti.sniff(path)
            if district == "nested":
                path = ti.unnest(path, workdir); district = ti.sniff(path)
            if district in ("unknown", "nested"):
                return {"status": "unknown_format", "why": "no export this reads inside (externalnal.tab, APPRAISAL_INFO.TXT, export_webprop.txt, a Property Data Export or the certified-roll CSV); an adapter is needed"}
        fp = fingerprint(path)            # taken before the finally block deletes it
        kd = keys_dir or cad_dir
        keys = ti.county_keys(county, kd)
        if district == "pacs":
            recs, meta = ti.read_pacs(path, keys, ti.county_legals(county, kd))
            meta["district"] = ti.district_label(county, meta["district"])
        elif district in ti.KEYED:
            recs, meta = ti.READERS[district](path, keys)
            meta["district"] = ti.district_label(county, meta["district"])
        else:
            recs, meta = ti.READERS[district](path)
        meta.update(fp)                   # so the ledger the import writes can name its own bytes
        share = (sum(1 for k in keys if k in recs) / len(keys)) if keys else 0.0
        if share < MIN_MATCH:
            return {"status": "keys_do_not_match", "why": f"the export's ids match {share:.0%} of the county's keys (column {meta.get('key_column')})",
                    "accounts": meta["accounts"], "district": district}
        ti.write(county, recs, meta, cad_dir)
        s = tb.run(county, cad_dir=cad_dir) if stamp else {"status": "ok", "stamped": None}
        s.update({"district": district, "key_share": round(share, 3), "accounts": meta["accounts"],
                   "roll_year": meta.get("roll_year"), "source": src["url"], "secs": round(time.time() - t0)})
        s.update(fp)
        return s
    except ti.Unreachable as e:
        return {"status": "download_failed", "why": str(e)[:300]}
    except SystemExit as e:
        return {"status": "failed", "why": str(e)[:300]}
    except Exception as e:                                        # noqa: BLE001 — one county's bad file must not stop the sweep
        return {"status": "failed", "why": f"{type(e).__name__}: {str(e)[:240]}"}
    finally:
        if not keep:
            for f in os.listdir(workdir):
                try:
                    os.remove(os.path.join(workdir, f))
                except OSError:
                    pass


def report(dest: str) -> None:
    """platform/docs/taxroll-sweep.md: every county, what its district publishes and what the sweep did with it."""
    srcs = sources(); led = ledger()
    with open(os.path.join(ROOT, "data", "taxroll", "districts.json"), encoding="utf-8") as fh:
        dist = json.load(fh)
    rows, ok = [], 0
    for c in sorted(dist):
        d = dist[c]; e = led.get(c, {}); src = srcs.get(c)
        if e.get("status") == "ok":
            ok += 1
            what = f"**stamped** {e.get('stamped', 0):,} of {e.get('parcels', 0):,} parcels — {e.get('open_space', 0):,} open-space, {e.get('total_exempt', 0):,} totally exempt, {e.get('homestead', 0):,} homesteads ({e.get('district')}, roll {e.get('roll_year') or '—'})"
        elif e:
            what = f"{e.get('status')}: {e.get('why', '')}"
        elif src:
            what = "in sources.yaml, not yet run"
        else:
            v = d.get("vendor") or "—"
            what = {"trueprodigy": "TrueProdigy site: downloads behind the vendor's authenticated app — a manual download",
                    "unreachable": "site refuses this network — a Cloudflare challenge or a 403 on the first request (Hays, El Paso, Cameron), a reset or a dead host; a browser TLS profile cannot be presented from here, so a download from an ordinary machine"}.get(v, "no roll export found on the district's site" + (f" ({d['files_found']} other files)" if d.get("files_found") else ""))
        rows.append(f"| {c} | {d.get('site') or '—'} | {d.get('vendor') or '—'} | {what} |")
    lines = ["# The tax-roll sweep, county by county", "",
             "Generated by `platform/etl/taxroll_sweep.py --report`. Every appraisal district's website (from the Comptroller's county directory, 2026-09-07), the site vendor the crawl recognised, and what the sweep did with the roll export it found — or why it found none. A district's roll is a public record; the export is the district's own file. Owner names and addresses are read past and never written.", "",
             f"**{ok} of 254 counties carry the district's exemptions and open-space appraisal.**", "",
             "| County | District site | Vendor | Outcome |", "|---|---|---|---|", *rows, ""]
    with open(dest, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"{dest}: {ok} counties stamped")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true"); ap.add_argument("--only", help="comma-separated counties")
    ap.add_argument("--redo", action="store_true", help="re-run counties the ledger already has")
    ap.add_argument("--status", action="store_true"); ap.add_argument("--keep", action="store_true", help="keep the downloads")
    ap.add_argument("--report", nargs="?", const=os.path.join(ROOT, "platform", "docs", "taxroll-sweep.md"), help="write the county-by-county page")
    ap.add_argument("--cad-dir", default=CAD)
    a = ap.parse_args()
    srcs = sources(); led = ledger()
    if a.report:
        report(a.report); return
    if a.status:
        for c in sorted(srcs):
            e = led.get(c, {})
            detail = e.get("why") or (f"{e.get('stamped', 0):,} stamped, {e.get('open_space', 0):,} open-space" if e else "")
            print(f"{c:<14} {e.get('status', '—'):<18} {detail}")
        return
    todo = [c.strip() for c in a.only.split(",")] if a.only else sorted(srcs) if a.all else []
    if not todo:
        ap.error("--all, --only or --status")
    for c in todo:
        if c not in srcs:
            print(f"{c:<14} not in sources.yaml"); continue
        if not a.redo and led.get(c, {}).get("status") == "ok":
            continue
        r = one(c, srcs[c], a.cad_dir, a.keep); record(c, r)
        if r["status"] == "ok":
            print(f"{c:<14} ok  {r['stamped']:>9,} stamped of {r['parcels']:,}  open-space {r['open_space']:>7,}  totally exempt {r['total_exempt']:>6,}  homestead {r['homestead']:>8,}  ({r['district']}, keys {r['key_share']:.0%}, {r['secs']}s)", flush=True)
        else:
            print(f"{c:<14} {r['status']}  {r.get('why', '')}", flush=True)


if __name__ == "__main__":
    main()
