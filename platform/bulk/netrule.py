"""Round 6's network rule, and the second completeness check for a download with no stated length (round 6, step 54).

THE RULE. A reset (a connection cut, or a body cut short mid-transfer: http.client's IncompleteRead, which OpenFEMA's
chunked answers raise), a timeout, a rate limit (429) or a server error is tried again, three more times at most. A 403
or 407 is a refusal: raised at once, never retried and never worked around. Any other answer outside 200 is raised at
once.

WHY A SECOND CHECK. A body short of its stated Content-Length is caught (round 5, step 42). But the Texas Open Data Portal
and USGS's ComCat send their answers chunked, with no length (measured 2026-10-31). A dropped connection still raises, but
a stream the server ends early and cleanly does not, and a CSV cut at a line, or a portal page cut short, reads as whole:
fewer rows, nothing said. So the rows read are held to the count the source itself publishes for the same query — the
portal's count(*), or count(distinct key) for a grouped query, and ComCat's count method — and a small index page with
neither a length nor a count is fetched twice, the two required to agree on what the builder takes from it.

ONE FETCH FOR A BUILDER THAT HAS NONE OF ITS OWN (2026-11-11). get() is one GET's body under the rule and download() a
large body streamed to a file under it, each held to the Content-Length the server states. The scheduled tceq refresh of
2026-11-10 stopped on one refused connection because its builder called urlopen once; ten scheduled builders did. They
call these now, and the ETL suite holds every builder platform/refresh.sh runs to the rule.
"""
from __future__ import annotations

import http.client
import os
import time
import urllib.error
import urllib.request

RETRIES = 3


class Refused(RuntimeError):
    """A 403 or 407: never retried, never worked around."""


def retry(fetch, what: str, tries: int = RETRIES + 1, pause: float = 2.0):
    """fetch() under the rule: a refusal or a client error is raised at once, anything else tried again (three retries)."""
    last: Exception | None = None
    for i in range(tries):
        try:
            return fetch()
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise Refused(f"{what}: {e.code} {e.reason} (not retried)") from e
            if e.code != 429 and e.code < 500:
                raise RuntimeError(f"{what}: {e.code} {e.reason}") from e
            last = e
        except (OSError, ValueError, http.client.HTTPException) as e:   # a reset, a timeout, a short, cut or unparseable body
            last = e
        if i + 1 < tries:
            time.sleep(pause * 2 ** i)
    raise RuntimeError(f"{what}: {last}")


def _open(url: str, headers: dict | None, timeout: float, context):
    req = urllib.request.Request(url, headers=headers or {})
    return urllib.request.urlopen(req, timeout=timeout) if context is None else urllib.request.urlopen(req, timeout=timeout, context=context)


def get(url: str, what: str, *, headers: dict | None = None, timeout: float = 120, pause: float = 2.0, context=None) -> bytes:
    """One GET's body under the rule: a refused or reset connection, a timeout, a rate limit or a server error is tried
    again, three more times at most; a 403 or 407 is raised at once; any other client error is raised at once; and a body
    short of the Content-Length the server states is a cut download, tried again. `what` names the fetch in an error."""
    def once() -> bytes:
        with _open(url, headers, timeout, context) as r:
            body = r.read()
            n = r.headers.get("Content-Length")
        if n is not None and len(body) != int(n):
            raise ValueError(f"{len(body):,} bytes of the {int(n):,} stated")
        return body
    return retry(once, what, pause=pause)


def download(url: str, dest: str, what: str, *, headers: dict | None = None, timeout: float = 600, pause: float = 2.0,
             context=None, chunk: int = 1 << 20) -> dict:
    """A large body streamed to dest under the rule: written beside dest and moved into place only when whole, so a cut
    or failed download never replaces the file that was there. Returns the response's headers the callers read
    ({"Last-Modified": ..., "Content-Length": ...}, None where the server gave none) and the bytes written."""
    tmp = dest + ".tmp"

    def once() -> dict:
        got = 0
        with _open(url, headers, timeout, context) as r, open(tmp, "wb") as fh:
            n = r.headers.get("Content-Length")
            modified = r.headers.get("Last-Modified")
            while True:
                b = r.read(chunk)
                if not b:
                    break
                fh.write(b)
                got += len(b)
        if n is not None and got != int(n):
            raise ValueError(f"{got:,} bytes of the {int(n):,} stated")
        return {"Last-Modified": modified, "Content-Length": n, "bytes": got}
    try:
        info = retry(once, what, pause=pause)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    os.replace(tmp, dest)
    return info


def counted(read: int, published: int, what: str) -> None:
    """The rows read must be the rows the source counts for the same query."""
    if read != published:
        raise RuntimeError(f"{what}: {read:,} rows read against the {published:,} the source counts for the same query — "
                           "the download was cut short or the source changed while it was read; nothing is written")


def agree(fetch, key, what: str):
    """Two fetches of a page with no stated length must agree on key(body), what the builder takes from it."""
    a, b = key(fetch()), key(fetch())
    if a != b:
        raise RuntimeError(f"{what}: two fetches disagree on what this build reads from it; nothing is written")
    return a


def portal_count(soda, dataset: str, params: dict) -> int:
    """The Texas Open Data Portal's own count of what a paged query selects: count(*), or for a grouped query its distinct
    group keys, and one more where some rows carry no key (a group by returns those as a group of their own)."""
    where = params.get("$where")
    key = params.get("$group")
    if not key:
        return int(soda(dataset, {"$select": "count(*) as n", **({"$where": where} if where else {})})[0]["n"])
    n = int(soda(dataset, {"$select": f"count(distinct {key}) as n", **({"$where": where} if where else {})})[0]["n"])
    nulls = int(soda(dataset, {"$select": "count(*) as n", "$where": f"({where}) AND {key} IS NULL" if where else f"{key} IS NULL"})[0]["n"])
    return n + (1 if nulls else 0)
