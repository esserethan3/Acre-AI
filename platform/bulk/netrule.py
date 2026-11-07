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
"""
from __future__ import annotations

import http.client
import time
import urllib.error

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
