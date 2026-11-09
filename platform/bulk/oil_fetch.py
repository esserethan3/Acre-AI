"""One file from an RRC GoAnywhere public link (mft.rrc.texas.gov/link/...), the way build_protection_depths.py fetches the
Full Wellbore file: read the link's page, find the file's row, post the page's form for it.

    oil_fetch.fetch(link, name, dest)  -> the path written

Under the network rule: a reset, a timeout or a short body is tried again (netrule.retry), a 403 or 407 never. The body
must come with the file's own name and at its stated length, and a .zip's central directory must read, or nothing
replaces the last download. Writes <name>.json beside it: the link, what the page listed, the bytes and the sha256,
which build_oil_wells.py holds the file to.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import http.cookiejar
import json
import os
import sys
import urllib.parse
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_protection_depths import FORM, UA, _listed, listing       # noqa: E402
from netrule import retry                                            # noqa: E402


def fetch(link: str, name: str, dest: str) -> str:
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, name)
    part = out + ".part"

    def once():
        with op.open(urllib.request.Request(link, headers={"User-Agent": UA}), timeout=120) as r:
            page = r.read().decode("utf-8", "replace")
        vs, rows = listing(page)
        if not vs or name not in rows:
            raise RuntimeError(f"{link}: the page lists no {name} (it lists {sorted(rows)[:20]}); nothing is downloaded")
        row, modified, size = rows[name]
        form = urllib.parse.urlencode({"fileList": "fileList", "fileList_SUBMIT": "1", "fileTable_selection": "",
                                       "javax.faces.ViewState": vs, row: row}).encode()
        req = urllib.request.Request(FORM, data=form, headers={"User-Agent": UA, "Referer": link,
                                                               "Content-Type": "application/x-www-form-urlencoded"})
        n, h = 0, hashlib.sha256()
        with op.open(req, timeout=3600) as r:
            if name not in (r.headers.get("Content-Disposition") or ""):
                raise RuntimeError(f"the form answered {r.headers.get('Content-Type')!r}, not {name}; nothing is downloaded")
            want = r.headers.get("Content-Length")
            with open(part, "wb") as fh:
                for chunk in iter(lambda: r.read(1 << 20), b""):
                    fh.write(chunk)
                    h.update(chunk)
                    n += len(chunk)
        if want is not None and n != int(want):
            raise ValueError(f"{name}: {n:,} of the {int(want):,} bytes stated")
        return modified, size, n, h.hexdigest()

    try:
        modified, size, n, sha = retry(once, f"RRC {name} ({link})")
        members = None
        if name.lower().endswith(".zip"):
            with zipfile.ZipFile(part) as z:
                members = [(i.filename, i.file_size) for i in z.infolist()]
    except BaseException:
        if os.path.exists(part):
            os.remove(part)
        raise
    os.replace(part, out)
    note = {"link": link, "name": name, "listed_modified": _listed(modified) or modified, "listed_size": size,
            "bytes": n, "sha256": sha, "members": members,
            "downloaded": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    with open(out + ".json", "w", encoding="utf-8") as fh:
        json.dump(note, fh, indent=1)
    return out
