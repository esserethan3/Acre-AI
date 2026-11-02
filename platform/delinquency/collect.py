#!/usr/bin/env python3
"""
collect — fetching a county's delinquency file, keeping the original forever,
and noticing when the county changes it under us.

RAW IS NEVER OVERWRITTEN. Every fetch lands in
    cad_local/raw/tax_delinquency/{county_fips}/{YYYY-MM-DD}/
under cad_local because a delinquent roll carries owner names and mailing
addresses and cad_local is the tree git is told to ignore. A second fetch on
the same day writes a second file with a counter rather than replacing the
first: comparing snapshots over time is the only way to see a parcel cure its
delinquency or a balance grow, and an overwrite destroys that permanently.

A snapshot record is written beside every attempt — success or failure — so
the pipeline is auditable: URL, timestamp, HTTP status, content type,
checksum, size, parser, and the counts the run produced.

FAILURE NEVER DELETES GOOD DATA. A county whose source 404s today keeps
yesterday's snapshot and its parcel stamps; the ledger records
latest_attempt_status=failed beside latest_successful_source_date, and the
product goes on showing the older data with its own date attached.
"""
from __future__ import annotations
import hashlib, json, os, re, ssl, time, urllib.error, urllib.request
from datetime import date, datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "cad_local", "raw", "tax_delinquency")
LEDGER = os.path.join(ROOT, "cad_local", ".delinquency.json")
INCOMING = os.path.join(ROOT, "incoming", "tax_delinquency")
CA = "/root/.ccr/ca-bundle.crt"
UA = "acre-ai-tax-delinquency/1.0 (Texas parcel research; contact via repository)"
# Polite by default. A county tax office runs one server; a bulk file is one
# request and a portal is not to be walked at speed.
MIN_INTERVAL_S = 2.0
# A host whose robots.txt states a Crawl-delay gets it, not the default.
# mvbalaw.com says 10 (read 2026-09-14); its PDFs are fetched one every ten
# seconds or slower.
HOST_INTERVAL_S = {"mvbalaw.com": 10.0, "www.mvbalaw.com": 10.0}
_last_request: dict = {}

# An HTML error page served with a .csv name is the classic silent corruption:
# the parser reads "<!DOCTYPE html>" as a header row and produces one junk
# record instead of failing. Sniffed on the BYTES, never on the extension.
HTML_SNIFF = (b"<!doctype html", b"<html", b"<head", b"<?xml")
PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"
XLSX_MAGIC = ZIP_MAGIC
XLS_MAGIC = b"\xd0\xcf\x11\xe0"


class SourceError(RuntimeError):
    """The fetch did not produce something a parser may be handed."""


def _ctx():
    return ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)


def _throttle(host: str) -> None:
    last = _last_request.get(host, 0.0)
    wait = HOST_INTERVAL_S.get(host, MIN_INTERVAL_S) - (time.time() - last)
    if wait > 0:
        time.sleep(wait)
    _last_request[host] = time.time()


def raw_dir(county_fips: str, on: str | None = None) -> str:
    return os.path.join(RAW, str(county_fips), on or date.today().isoformat())


def _unique(path: str) -> str:
    """A path that does not exist yet. Snapshots are immutable."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{stem}.{n}{ext}"):
        n += 1
    return f"{stem}.{n}{ext}"


def sniff(blob: bytes) -> str:
    head = blob[:1024].lstrip()[:64].lower()
    if any(head.startswith(m) for m in HTML_SNIFF):
        return "html"
    if blob.startswith(PDF_MAGIC):
        return "pdf"
    if blob.startswith(XLS_MAGIC):
        return "xls"
    if blob.startswith(ZIP_MAGIC):
        return "zip_or_xlsx"
    return "text"


def fetch(url: str, county_fips: str, *, filename: str | None = None, expect: str | None = None,
          timeout: int = 300, tries: int = 3) -> dict:
    """Fetch a source into an immutable dated snapshot; return its record.

    `expect` is the shape the registry says this source has ("text", "zip_or_xlsx",
    "pdf", "xls"). When the bytes disagree, the fetch FAILS rather than handing
    a parser something it will misread — an HTML challenge page saved as
    delinquent.csv is the single most common way a pipeline like this starts
    publishing nonsense.
    """
    host = url.split("/")[2] if "://" in url else url
    rec = {"county_fips": str(county_fips), "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "http_status": None, "content_type": None, "bytes": 0, "sha256": None, "path": None,
           "detected": None, "ok": False, "error": None}
    last: Exception | None = None
    for attempt in range(tries):
        try:
            _throttle(host)
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
                blob = r.read()
                rec["http_status"] = r.status
                rec["content_type"] = r.headers.get("Content-Type")
            break
        except urllib.error.HTTPError as e:
            rec["http_status"] = e.code
            last = e
            if e.code in (400, 401, 403, 404, 410):     # a permanent answer; retrying is rude and pointless
                rec["error"] = f"HTTP {e.code}"
                return rec
            time.sleep(2 ** attempt)
        except Exception as e:                           # noqa: BLE001 — transport of any kind, back off and retry
            last = e
            time.sleep(2 ** attempt)
    else:
        rec["error"] = f"{type(last).__name__}: {last}"
        return rec

    rec["bytes"] = len(blob)
    rec["sha256"] = hashlib.sha256(blob).hexdigest()
    rec["detected"] = sniff(blob)
    if not blob:
        rec["error"] = "empty response"
        return rec
    if expect and rec["detected"] != expect:
        rec["error"] = (f"expected {expect}, got {rec['detected']} — refusing to hand this to a parser"
                        + (" (an HTML page served under a data URL)" if rec["detected"] == "html" else ""))
        return rec
    d = raw_dir(county_fips)
    os.makedirs(d, exist_ok=True)
    name = snapshot_name(url, filename)
    # Immutability means never OVERWRITING a snapshot, not writing the same
    # bytes twice. Three re-runs of Dallas on one day wrote 830 MB of identical
    # zip, and three DAYS of it wrote the same 276 MB under three dates. If a
    # snapshot under any date already has this checksum, that IS this
    # snapshot: the county has not republished, and the ledger records today's
    # fetch against the file it already holds.
    existing = _same_bytes(d, rec["sha256"], len(blob)) or _same_bytes_any_day(os.path.dirname(d), rec["sha256"], len(blob))
    if existing:
        rec["path"], rec["ok"], rec["reused"] = existing, True, True
        return rec
    path = _unique(os.path.join(d, name))
    with open(path, "wb") as fh:
        fh.write(blob)
    rec["path"], rec["ok"] = path, True
    return rec


# A download handler names the file in its query, not its path. Denton serves
# Download.ashx?file=TaxRoll_V1_20260908_085155.zip; saving that under the
# path's last segment writes every week's archive as "Download.ashx", which
# the archive manifest, the regress fixture and a person reading the directory
# all then fail to tell apart. The query's file name is the county's name for
# the file, and it is used when the path names a handler (or nothing).
_HANDLER_EXT = (".ashx", ".aspx", ".asp", ".php", ".cgi", ".do", ".jsp", ".pl")
_QUERY_FILE_KEYS = ("file", "filename", "fname", "name", "f")


def snapshot_name(url: str, filename: str | None = None) -> str:
    """The file name a snapshot is saved under."""
    import urllib.parse
    if filename:
        return filename
    path, _, query = url.partition("?")
    last = path.rsplit("/", 1)[-1]
    if query and (not last or "." not in last or last.lower().endswith(_HANDLER_EXT)):
        qs = urllib.parse.parse_qs(query)
        for k in _QUERY_FILE_KEYS:
            v = os.path.basename((qs.get(k) or [""])[0].replace("\\", "/")).strip()
            if v and "." in v and not v.startswith("."):
                return v
    return last or "download"


def _same_bytes_any_day(county_dir: str, sha: str, size: int) -> str | None:
    """The same file under an earlier dated directory of this county."""
    if not os.path.isdir(county_dir):
        return None
    for day in sorted(os.listdir(county_dir), reverse=True):
        p = _same_bytes(os.path.join(county_dir, day), sha, size)
        if p:
            return p
    return None


def _same_bytes(directory: str, sha: str, size: int) -> str | None:
    """A file already in this directory with the same size and checksum."""
    for f in sorted(os.listdir(directory)) if os.path.isdir(directory) else []:
        p = os.path.join(directory, f)
        if not os.path.isfile(p) or os.path.getsize(p) != size:
            continue
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() == sha:
            return p
    return None


# ---------------------------------------------------------------- latest link

# A county whose file name carries its own date. Taylor publishes
# TaylorCAD_CollData_Delinquent_11Sep26.zip weekly and keeps four vintages;
# Williamson publishes .../Current-Year-and-Prior-Taxes-Due-zip-9-8-2026.
# A registry that hardcodes one of those URLs is stale the week after it is
# written, and — worse — keeps fetching an OLD file successfully, so nothing
# fails and the product quietly ages. So the county config names the LANDING
# PAGE and a pattern with date groups, and this resolves the newest.
#
# THE DATE IS READ, NOT ASSUMED. Picking "the first link on the page" would
# depend on the county's ordering; parsing the date the county put in the file
# name makes the choice explicit and gives the run its true source_date at the
# same time — the field that was previously a string typed into the config by
# hand and could not follow a weekly file.
_MONTHS = {m: i + 1 for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}
_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.I)


def _as_date(g: dict) -> date | None:
    """The date a link pattern captured, or None when it cannot be read.

    A two-digit year is this century: these are file names a county wrote in
    the 2020s, and reading 26 as 1926 would make the newest file the oldest.
    """
    y = g.get("y") or g.get("yr") or g.get("year")
    m = g.get("m") or g.get("mon") or g.get("month")
    d = g.get("d") or g.get("day")
    if not (y and m and d):
        return None
    y = int(y)
    y = 2000 + y if y < 100 else y
    m = _MONTHS.get(str(m)[:3].lower()) if not str(m).isdigit() else int(m)
    if not m:
        return None
    try:
        return date(y, m, int(d))
    except ValueError:
        return None


def latest_link(page_url: str, pattern: str, *, timeout: int = 120, html: str | None = None,
                member: str | None = None, probe=None) -> dict:
    """The newest file linked from a landing page.

    `pattern` is a regex matched against each href, carrying EITHER named
    date groups (y/m/d, or year/month/day) — the newest date wins and
    becomes the run's source_date — OR a named sequence group `n`, for a
    county whose file name carries a running number and no date (Dallas
    publishes trwfile.752447.zip, then a higher number the next week). Under
    a sequence the highest number wins and source_date stays None: the
    number is an ordering, not a date, and the date is read from inside the
    file by member_date() when the county writes one there. A pattern with
    neither kind of group cannot choose and says so.

    `member` settles a TIE. Denton publishes its delinquent roll and its full
    roll on one page under one name pattern and one date
    (TaxRoll_V1_20260908_085155.zip and _084508.zip), and only what is inside
    tells them apart: the delinquent archive opens on AM/AR/AS/TU, the full
    roll on MM/MR/MS/TU. `member` is a regex the FIRST member's name must
    match, read from the archive's first local header by a ranged GET of
    4 KB (first_member) — no archive is downloaded to choose. Among the links
    tied on the newest date exactly one must pass; none or several is an
    error, and the caller falls back to its pinned URL and says so. `probe`
    lets a test stand in for first_member.

    `html` lets a test hand in a page instead of fetching one.
    """
    import urllib.parse
    out = {"url": None, "source_date": None, "sequence": None, "candidates": 0, "ok": False, "error": None,
           "member": None, "tied": 0}
    rx = re.compile(pattern)
    by_date = any(k in rx.groupindex for k in ("y", "yr", "year"))
    by_seq = "n" in rx.groupindex
    if not by_date and not by_seq:
        out["error"] = "the pattern carries neither a date group (y/m/d) nor a sequence group (n) — nothing to order by"
        return out
    if html is None:
        host = page_url.split("/")[2] if "://" in page_url else page_url
        try:
            _throttle(host)
            req = urllib.request.Request(page_url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
                html = r.read().decode("utf-8", "replace")
        except Exception as e:                                   # noqa: BLE001 — the caller falls back to the pinned URL and says so
            out["error"] = f"{type(e).__name__}: {e}"
            return out
    best: tuple | None = None
    tied: list = []
    seen = set()
    for href in _HREF.findall(html):
        href = href.replace("&amp;", "&")
        if href in seen:
            continue
        seen.add(href)
        m = rx.search(href)
        if not m:
            continue
        out["candidates"] += 1
        if by_date:
            when = _as_date(m.groupdict())
        else:
            try:
                when = int(m.group("n"))
            except (TypeError, ValueError):
                when = None
        if when is None:
            continue
        # A county that writes literal spaces in its own hrefs. Sabine links
        # "DELINQUENT ROLL 07-27-2026.xlsx" unencoded; handing that to urlopen
        # raises InvalidURL on the control character rather than fetching. The
        # safe set keeps % so an already-encoded href is not encoded twice.
        url = urllib.parse.quote(urllib.parse.urljoin(page_url, href),
                                 safe="%:/?#[]@!$&'()*+,;=~")
        if best is None or when > best[0]:
            best = (when, url)
            tied = [url]
        elif when == best[0] and url not in tied:
            tied.append(url)
    if best is None:
        out["error"] = (f"no link on {page_url} matched the pattern with a readable {'date' if by_date else 'sequence number'} "
                        f"({out['candidates']} matched the pattern itself)")
        return out
    out["tied"] = len(tied)
    if member:
        rx_m = re.compile(member)
        look = probe or first_member
        passed, opened = [], []
        for u in tied:
            got = look(u)
            name = (got or {}).get("member")
            opened.append(f"{u.rsplit('/', 1)[-1]} -> {name or (got or {}).get('error')}")
            if name and rx_m.search(name):
                passed.append((u, name))
        if len(passed) != 1:
            out["error"] = (f"{len(passed)} of the {len(tied)} newest link(s) open on a member matching {member!r} "
                            f"(need exactly one): " + "; ".join(opened))
            return out
        best = (best[0], passed[0][0])
        out["member"] = passed[0][1]
    out["url"], out["ok"] = best[1], True
    if by_date:
        out["source_date"] = best[0].isoformat()
    else:
        out["sequence"] = best[0]
    return out


def zip_first_member(head: bytes) -> str | None:
    """The name in a zip's first local file header, or None when `head` does
    not begin with one. Thirty bytes of header, then the name."""
    if len(head) < 30 or head[:4] != b"PK\x03\x04":
        return None
    n = int.from_bytes(head[26:28], "little")
    if n == 0 or len(head) < 30 + n:
        return None
    raw = head[30:30 + n]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def first_member(url: str, *, timeout: int = 60, span: int = 4096) -> dict:
    """The name of the first member of the zip at `url`, read by a ranged GET
    of its first bytes. A server that ignores the Range header answers 200
    with the whole file; only `span` bytes are read before the connection is
    closed, so the cost is the same either way. Nothing is saved."""
    out = {"url": url, "member": None, "status": None, "bytes": 0, "error": None}
    host = url.split("/")[2] if "://" in url else url
    try:
        _throttle(host)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", "Range": f"bytes=0-{span - 1}"})
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
            out["status"] = r.status
            head = r.read(span)
    except Exception as e:                                       # noqa: BLE001 — the caller reports and falls back
        out["error"] = f"{type(e).__name__}: {e}"
        return out
    out["bytes"] = len(head)
    out["member"] = zip_first_member(head)
    if out["member"] is None:
        out["error"] = "the first bytes are not a zip local file header"
    return out


def member_date(path: str, pattern: str) -> dict:
    """The date a county wrote into an archive member's name.

    Dallas's weekly zip is trwfile.<sequence>.zip on the outside and carries
    flat404.DALLASCOUNTY.20260908.<sequence> inside — the county's own
    as-of date, in the county's own hand. `pattern` is a regex with named
    date groups matched against each member name; the newest readable date
    wins. A plain (non-zip) file, or a zip whose members carry no readable
    date, yields None and the reason — the run then keeps whatever
    source_date it already had, and the freshness check says it is unread.
    """
    import zipfile
    out = {"source_date": None, "member": None, "candidates": 0, "ok": False, "error": None}
    if not zipfile.is_zipfile(path):
        out["error"] = "not a zip archive — no member names to read a date from"
        return out
    rx = re.compile(pattern)
    best: tuple | None = None
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            m = rx.search(name)
            if not m:
                continue
            out["candidates"] += 1
            when = _as_date(m.groupdict())
            if when is None:
                continue
            if best is None or when > best[0]:
                best = (when, name)
    if best is None:
        out["error"] = f"no member name matched the pattern with a readable date ({out['candidates']} matched the pattern itself)"
        return out
    out["source_date"], out["member"], out["ok"] = best[0].isoformat(), best[1], True
    return out


def snapshots(county_fips: str) -> list:
    """Every snapshot held for a county, oldest first — the history that makes
    'this parcel cured its delinquency' answerable later."""
    base = os.path.join(RAW, str(county_fips))
    if not os.path.isdir(base):
        return []
    return sorted(os.path.join(base, d) for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))


def read_ledger() -> dict:
    if os.path.exists(LEDGER):
        with open(LEDGER, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def record_run(county: str, entry: dict) -> dict:
    """Merge one run's outcome into the ledger under a lock.

    A FAILED RUN NEVER CLEARS THE LAST GOOD ONE. latest_successful_* is only
    written by a run that succeeded; a failure writes latest_attempt_* beside
    it and leaves the rest, so the product keeps serving the last good data
    with its true date rather than going blank.
    """
    import fcntl
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with open(LEDGER + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        led = read_ledger()
        cur = dict(led.get(county) or {})
        cur["latest_attempt_at"] = entry.get("retrieved_at") or datetime.now(timezone.utc).isoformat(timespec="seconds")
        cur["latest_attempt_status"] = "ok" if entry.get("ok") else "failed"
        cur["latest_attempt_error"] = entry.get("error")
        if entry.get("ok"):
            for k in ("source_url", "source_date", "sha256", "bytes", "path", "parser",
                      "records_ingested", "records_rejected", "records_matched", "records_unmatched"):
                if entry.get(k) is not None:
                    cur["latest_successful_" + k if k in ("source_url", "source_date") else k] = entry[k]
            cur["latest_successful_at"] = cur["latest_attempt_at"]
        led[county] = cur
        tmp = LEDGER + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=1, sort_keys=True)
        os.replace(tmp, LEDGER)
        return cur


def incoming_files(county: str) -> list:
    """Files a person dropped in incoming/tax_delinquency/<County>/ — how a
    records-request response enters the system without new code."""
    d = os.path.join(INCOMING, county)
    if not os.path.isdir(d):
        return []
    return sorted(os.path.join(d, f) for f in os.listdir(d) if not f.startswith("."))


def adopt_incoming(county: str, county_fips: str) -> list:
    """Copy dropped files into today's immutable snapshot and return their
    records. The drop folder stays as the person left it."""
    import shutil
    out = []
    for src in incoming_files(county):
        with open(src, "rb") as fh:
            blob = fh.read()
        d = raw_dir(county_fips)
        os.makedirs(d, exist_ok=True)
        dest = _unique(os.path.join(d, os.path.basename(src)))
        shutil.copy2(src, dest)
        out.append({"county_fips": str(county_fips), "source_url": None, "source_name": "records request response",
                    "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "http_status": None,
                    "content_type": None, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
                    "path": dest, "detected": sniff(blob), "ok": True, "error": None})
    return out
