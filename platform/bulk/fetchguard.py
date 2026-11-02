#!/usr/bin/env python3
"""An HTTP 200 is not proof that a page is the page you asked for.

Two things observed in this project's own fetching, both of which hand back a
success status with a body that is not the resource:

1. A SOFT 404. TWDB serves its "Page Not Found" page with status 200:

       GET https://www3.twdb.texas.gov/apps/WaterConservation/Reports
       -> 200, 60,578 bytes,
          <title>404 Page Not Found | Texas Water Development Board</title>

   A fetcher that trusts the status stores 60 KB of navigation chrome as
   though it were the dataset. Nothing currently held here was contaminated
   this way — every one of the water stores was scanned for it — but the
   trap is live for anything written next.

2. A GATEWAY BODY. A proxy between here and the origin answers in place of
   the origin, with its own error as the payload:

       GET http://www.spcgcd.org/rules.html
       -> "upstream connect error or disconnect/reset before headers.
           retried and the latest reset reason: connection timeout"

   That is 114 bytes of proxy diagnostics, not the district's rules page.

Both are detected here rather than in each fetcher, and both are detected
CONSERVATIVELY, because a false positive throws away a real page:

  - the soft 404 is read from the <title> ALONE, never the body. A genuine
    page may link to "Page Not Found", quote a 404 in documentation, or carry
    a hidden error template it never shows; its title will not announce it.
  - the gateway body must be SHORT. Proxies answer in bytes, origins in
    kilobytes, so a long document that happens to contain the phrase is left
    alone.

This says nothing about whether the content is the RIGHT content — only that
the server did not, under a success status, hand back an error instead.
"""
from __future__ import annotations

import re

# Read from <title> only. See the module docstring for why the body is not.
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
# "404 Page Not Found", "Error 500", "403 Forbidden", "Page Not Found | Org".
TITLE_IS_ERROR = re.compile(
    r"(?:\b(?:400|401|403|404|405|408|410|429|500|502|503|504)\b[\s\-—:|]*"
    r"(?:error|not\s+found|forbidden|unavailable|bad\s+request)"
    r"|(?:error|not\s+found|forbidden|unavailable)[\s\-—:|]*"
    r"\b(?:400|401|403|404|405|408|410|429|500|502|503|504)\b"
    r"|\bpage\s+not\s+found\b"
    r"|\bsomething\s+is\s+wrong\b)", re.I)
# A proxy answering in place of the origin. Matched only on a short body.
GATEWAY = re.compile(
    r"(?:upstream\s+connect\s+error|no\s+healthy\s+upstream"
    r"|upstream\s+request\s+timeout|disconnect/reset\s+before\s+headers"
    r"|502\s+bad\s+gateway|504\s+gateway\s+time-?out)", re.I)
# Proxies answer in bytes; origins answer in kilobytes.
GATEWAY_MAX_CHARS = 2000


def error_page_reason(body: str, content_type: str = "") -> str | None:
    """Why this 2xx body is an error page, or None if it looks like a page.

    Call it only where the status already said success — it does not read the
    status, because a fetcher that has a real 404 in hand needs no help.
    """
    if not body:
        return None
    if len(body) <= GATEWAY_MAX_CHARS:
        m = GATEWAY.search(body)
        if m:
            return f"a proxy answered in place of the origin: {m.group(0).lower()}"
    if "html" in (content_type or "").lower() or "<html" in body[:2000].lower():
        t = TITLE.search(body)
        if t:
            title = re.sub(r"\s+", " ", t.group(1)).strip()
            if TITLE_IS_ERROR.search(title):
                return f"the server returned success but titled the page {title!r}"
    return None
