#!/usr/bin/env python3
"""Change check for the documents the oilfield rows were read from by hand → data/water/source_checks.json.

    python3 platform/bulk/source_check.py rulebooks     # each district's rulebook its oilfield block was read from
    python3 platform/bulk/source_check.py rrc           # the Railroad Commission's documents and pages behind the
                                                        # disposal-site screen and the Seismic Response Areas
    python3 platform/bulk/source_check.py mag           # TWDB's modeled available groundwater: the 2021 summaries
                                                        # data/mag/ was parsed from, and the next cycle's appearing

WHY. A district's oilfield answers (data/water/district_rules.yaml, the `oilfield:` blocks) and the Commission's Permian
disposal guidelines (data/water/rrc_swd_rules.yaml) were read by hand from documents whose sha256 each records. A rebuild
cannot re-read them: a changed document has to be read again by a person. This check only says which ones changed.

WHAT IT DOES. A recorded file is fetched and hashed against the sha256 recorded beside it. A recorded web page carries
no stable hash, so the check lists the documents the page links (PDF, XLSX, ZIP) and compares that list with the one the
last check saw; the first check of a page records its list. Nothing is rebuilt and no rule is changed.

WHAT IT DOES NOT DO. A document hosted on Google Drive is not fetched (the oilfield work reads nothing from Google since
2026-10-30, round 3) and is listed for a person to check instead. A host that refuses is reported with its status, never
worked around. Certificate checks stay on.

A SITE'S robots.txt IS ASKED FIRST (2026-11-12). Each host is asked for its robots.txt once a run, before any document
of it, and the rule is kept (robotsrule.py): a document it disallows is not fetched and is reported "not fetched:
robots.txt", with the hash last seen kept beside it so that a later run that may fetch it still has something to hold
it to; a Crawl-delay is kept before each request to that host. A robots.txt that cannot be reached is this run's
failure, and the document's last result stands, as for any host that does not answer. Until that day this check, which
a schedule runs, fetched every recorded document without asking.

THE MAG SET (round 6, step 55). data/mag/mag_2021.csv is parsed from TWDB's 2021 joint-planning summaries of modeled
available groundwater by county, each with its sha256 in data/mag/mag.meta.json. The check hashes each against that, and
lists the MAG documents TWDB's 2026 joint-planning page links: on 2026-10-31 they were all the 2021 cycle's (the GR21 GAM
runs and the _2021 summaries). A MAG document added there is the next cycle's MAGs appearing, the cue to rebuild data/mag/
from them (build_mag.py) and re-read the rows that read it. It runs quarterly, with the rulebooks (platform/refresh.sh).

The state file keeps each page's linked documents and the last result per source; the scheduled refresh opens a pull
request only when something changed (a hash, or a page's documents), never for the check's date alone.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import robotsrule  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RULES = os.path.join(ROOT, "data", "water", "district_rules.yaml")
SWD = os.path.join(ROOT, "data", "water", "rrc_swd_rules.yaml")
STATE = os.path.join(ROOT, "data", "water", "source_checks.json")
UA = "ACRE AI (checking the documents its oilfield rows were read from)"
# What a robots.txt group may call this check: the name it gives, and the library it is made of.
ROBOT_NAMES = (UA, "Python-urllib")
BARRED = "not fetched: robots.txt"
DRIVE = re.compile(r"^https?://(?:drive|docs)\.google\.com/", re.I)
DOC = re.compile(r"""href=["']([^"'#]+\.(?:pdf|xlsx?|zip|docx?))["']""", re.I)


def _get(url: str, tries: int = 3, timeout: int = 180) -> tuple[int, bytes]:
    last = None
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@!~*'()[]$")   # a rulebook's address can carry a space
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404, 407, 410):
                return e.code, b""                                 # a refusal is reported, never retried around
            last = e
        except OSError as e:
            last = e
        time.sleep(2 ** (i + 1))
    raise OSError(f"{url[:120]}: {last}")


def _robots_txt(origin: str) -> tuple[int, str]:
    """(status, text) of a host's robots.txt, asked once a run, in this check's own bounded loop: a refusal (401, 403,
    407) or an absence (404, 410) is its answer; a server error or no answer, after a second try, is status 0."""
    try:
        code, body = _get(origin + "/robots.txt", tries=2, timeout=60)
    except (OSError, ValueError):
        return 0, ""
    return code, body.decode("utf-8", "replace")


_ROBOTS: "robotsrule.Robots | None" = None


def _robots() -> "robotsrule.Robots":
    """The run's one record of what each host's robots.txt said."""
    global _ROBOTS
    if _ROBOTS is None:
        _ROBOTS = robotsrule.Robots(lambda o: _robots_txt(o), ROBOT_NAMES)
    return _ROBOTS


def _barred(url: str, last: str | None = None) -> dict | None:
    """None where the host's robots.txt lets this check fetch the URL, after the wait its Crawl-delay asks for. Else the
    result to report in the fetch's place: "unreachable" where the rule could not be asked for, which is this run's
    failure and leaves the last result standing; BARRED where the site's rule says no, with the hash last seen."""
    rb = _robots()
    if rb.allows(url):
        time.sleep(rb.wait(url, 0.0))
        return None
    if not rb.reached(url):
        return {"url": url, "status": "unreachable", "detail": rb.why_not(url)}
    return {"url": url, "status": BARRED, "detail": rb.why_not(url), **({"sha256_last_seen": last} if last else {})}


def _last(rec: dict | None) -> str | None:
    """The hash the last result holds: the one it read, or, where the site's rule barred the fetch, the one seen before."""
    return (rec or {}).get("sha256_now") or (rec or {}).get("sha256_last_seen")


def _direct(url: str) -> str:
    """A Dropbox share's direct-download form (dl=1): the share page itself (dl=0) is HTML that differs on every load."""
    if re.match(r"^https?://(?:www\.)?dropbox\.com/", url, re.I):
        return re.sub(r"([?&])dl=0\b", r"\1dl=1", url) if "dl=0" in url else url + ("&" if "?" in url else "?") + "dl=1"
    return url


# What a document of each kind opens with. A body that does not is an error page or a cut-off transfer, never a revision.
MAGIC = {".pdf": (b"%PDF",), ".xlsx": (b"PK",), ".docx": (b"PK",), ".zip": (b"PK",),
         ".xls": (b"\xd0\xcf\x11\xe0",), ".doc": (b"\xd0\xcf\x11\xe0",)}


def _opens_as_kind(url: str, body: bytes) -> bool:
    path = urllib.parse.urlparse(url).path.lower()
    return next((body.startswith(heads) for ext, heads in MAGIC.items() if path.endswith(ext)), True)


def _again(url: str) -> bytes | None:
    """A second fetch, a few seconds on (or the host's Crawl-delay, where that is longer): None when it fails."""
    time.sleep(_robots().wait(url, 3.0))
    try:
        code, body = _get(url)
    except (OSError, ValueError):
        return None
    return body if code == 200 else None


def _file(url: str, sha: str | None, first: str | None = None) -> dict:
    """A recorded file against the sha256 recorded beside it, or, where none is, against the hash this check first saw.

    A file reads as changed only when two fetches agree on its new hash: on 2026-10-30 one district's host answered a
    7 KB body once, with HTTP 200, between two fetches of its 131 KB rulebook."""
    if DRIVE.match(url):
        return {"url": url, "status": "by hand: hosted on Google Drive, not fetched"}
    no = _barred(_direct(url), first)
    if no:
        return dict(no, url=url)
    try:
        code, body = _get(_direct(url))
    except (OSError, ValueError) as e:
        return {"url": url, "status": "unreachable", "detail": str(e)[:200]}
    if code != 200:
        return {"url": url, "status": f"refused (HTTP {code})"}
    if not _opens_as_kind(url, body):
        return {"url": url, "status": "unreachable", "detail": f"answered {len(body):,} bytes that do not open as the document"}
    now = hashlib.sha256(body).hexdigest()
    if (sha or first) and now != (sha or first):
        again = _again(_direct(url))
        if again is None or hashlib.sha256(again).hexdigest() != now:
            return {"url": url, "status": "unreachable", "detail": "read as changed once, and not on a second fetch"}
    if sha:
        return {"url": url, "status": "same" if now == sha else "changed", "sha256_now": now, "bytes": len(body)}
    if first and now != first:
        return {"url": url, "status": "changed", "against": "the hash first seen here; none is recorded beside it",
                "sha256_now": now, "bytes": len(body)}
    return {"url": url, "status": "no hash recorded", "sha256_now": now, "bytes": len(body)}


def _linked(url: str, body: bytes) -> list[str]:
    return sorted({urllib.parse.urljoin(url, h) for h in DOC.findall(body.decode("utf-8", "replace"))})


def _page(url: str, seen: list | None, only: "re.Pattern | None" = None) -> dict:
    """A page's linked documents against the list the last check saw; with `only`, just the documents whose address it
    matches."""
    def linked(body):
        return [d for d in _linked(url, body) if only is None or only.search(d)]
    no = _barred(url)
    if no:
        return dict(no, documents=seen or [])
    try:
        code, body = _get(url)
    except (OSError, ValueError) as e:
        return {"url": url, "status": "unreachable", "detail": str(e)[:200], "documents": seen or []}
    if code != 200:
        return {"url": url, "status": f"refused (HTTP {code})", "documents": seen or []}
    docs = linked(body)
    if seen is None:
        return {"url": url, "status": "first look: its documents recorded", "documents": docs}
    added, gone = sorted(set(docs) - set(seen)), sorted(set(seen) - set(docs))
    if added or gone:
        again = _again(url)
        if again is None or linked(again) != docs:
            return {"url": url, "status": "unreachable", "detail": "its documents read as changed once, and not on a second fetch",
                    "documents": seen}
    return {"url": url, "status": "changed" if (added or gone) else "same", "documents": docs, "added": added, "gone": gone}


# District documents the oilfield rows lean on that no rulebook block records: TWDB's district map, the 2019-11 edition
# that was behind data/overlays/gcd.geojson until 2026-11-06, watched so that a new edition is noticed (round 4, step 31).
# The overlay is TCEQ's own layer now (build_gcd_overlay.py, re-read on freshness.yaml's schedule); a new TWDB edition
# is still worth a look, as TWDB republishes TCEQ's boundaries.
WATCH = {"TWDB groundwater conservation district shapefiles": ("https://www.twdb.texas.gov/mapping/gisdata/doc/GCD_Shapefiles.zip",
                                                              "2026-09-23")}


def rulebooks(state: dict) -> dict:
    with open(RULES, encoding="utf-8") as fh:
        d = yaml.safe_load(fh)
    prev = (state.get("rulebooks") or {})
    out = {}
    for name, rec in sorted((d.get("districts") or {}).items()):
        block = (rec or {}).get("oilfield") if isinstance(rec, dict) else None
        if not isinstance(block, dict) or not block.get("source_url"):
            continue
        out[name] = {**_file(block["source_url"], block.get("source_sha256"), _last(prev.get(name))),
                     "read_on": str(block.get("read_on") or "")}
    for name, (url, read_on) in WATCH.items():
        out[name] = {**_file(url, None, _last(prev.get(name))), "read_on": read_on}
    return out


def rrc(state: dict) -> dict:
    with open(SWD, encoding="utf-8") as fh:
        d = yaml.safe_load(fh)
    prev = (state.get("rrc") or {})
    out = {}
    for key, doc in sorted((d.get("documents") or {}).items()):
        url = (doc or {}).get("url")
        if not url:
            continue
        if url.rstrip("/").lower().endswith((".pdf", ".xlsx", ".xls", ".zip", ".docx", ".doc")):
            out[key] = _file(url, doc.get("sha256"), _last(prev.get(key)))
        else:
            out[key] = _page(url, (prev.get(key) or {}).get("documents"))
    return out


MAG_META = os.path.join(ROOT, "data", "mag", "mag.meta.json")
MAG_PAGE = "https://www.twdb.texas.gov/groundwater/dfc/2026jointplanning.asp"
MAG_DOC = re.compile(r"(?i)MAG")          # the GAM runs' MAG reports and the summaries by county and by district


def mag(state: dict) -> dict:
    """The 2021 summaries data/mag/ was parsed from, against their recorded hashes; and the MAG documents the 2026
    joint-planning page links, against the list the last check saw."""
    with open(MAG_META, encoding="utf-8") as fh:
        m = json.load(fh)
    prev = (state.get("mag") or {})
    key = "TWDB 2026 joint planning: the MAG documents it links"
    out = {key: _page(MAG_PAGE, (prev.get(key) or {}).get("documents"), only=MAG_DOC)}
    for gma, g in sorted((m.get("gmas") or {}).items(), key=lambda kv: int(kv[0])):
        if g.get("mag_file"):
            name = f"GMA {gma}: {g['mag_file']}"
            out[name] = _file(m["source_base"] + g["mag_file"], g.get("mag_sha256"), _last(prev.get(name)))
    return out


def changed(report: dict) -> list[str]:
    return [k for k, v in report.items() if v.get("status") == "changed"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("which", choices=("rulebooks", "rrc", "mag"))
    ap.add_argument("--state", default=STATE)
    a = ap.parse_args(argv)
    state = {}
    if os.path.exists(a.state):
        with open(a.state, encoding="utf-8") as fh:
            state = json.load(fh)
    report = {"rulebooks": rulebooks, "rrc": rrc, "mag": mag}[a.which](state)
    prev = state.get(a.which) or {}
    for k, v in report.items():
        if v["status"] == "unreachable" and k in prev:
            print(f"  unreachable this time, its last result kept: {k} ({v.get('detail', '')})")
            report[k] = prev[k]                 # a host that did not answer once is not a change in the document
    before = json.dumps(prev, sort_keys=True)
    state[a.which] = report
    # Written only when a result moved, so a quiet month leaves the file, and the repository, alone. The date is
    # therefore when this part last changed, not when it was last checked: the workflow's runs say that.
    if json.dumps(report, sort_keys=True) != before:
        state.setdefault("changed_on", {})[a.which] = _dt.date.today().isoformat()
        state.pop("checked", None)
        with open(a.state + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=1, sort_keys=True)
            fh.write("\n")
        os.replace(a.state + ".tmp", a.state)
    tally: dict = {}
    for v in report.values():
        tally[v["status"]] = tally.get(v["status"], 0) + 1
    print(f"{a.which}: {len(report)} sources — {tally}")
    for k in changed(report):
        print(f"  changed: {k} ({report[k]['url']})")
    for k, v in report.items():
        if v["status"].startswith(("by hand", "refused", "unreachable", "no hash", "not fetched")):
            print(f"  {v['status']}: {k}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
