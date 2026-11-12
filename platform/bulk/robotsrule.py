#!/usr/bin/env python3
"""A site's robots.txt, asked once an origin and before any page of it: the rule each crawler here keeps.

    rb = robotsrule.Robots(fetch, names)     # fetch(origin) -> (status, text), status 0 where no answer came;
                                             # names: what a robots.txt group may call this crawler
    if rb.allows(url):
        time.sleep(rb.wait(url, pause))      # the site's Crawl-delay in place of a shorter pause
        ...                                  # the request
    else:
        ...                                  # rb.why_not(url), filed under rb.finding(url); nothing is requested

WHAT THE RULE IS. A rule that is published is followed: a page it disallows is not requested, and its Crawl-delay is
kept between requests, up to MAX_DELAY_S; a site asking for longer is left for a person. No file (404 and the like)
is no rule. Where the rule cannot be known, nothing of that origin is read: a refusal of the file itself (401, 403,
407) is the site declining, and is not tried another way; a rate limit, a server error or no answer at all is this
crawler failing to reach the site, which a later run may not. The two are filed apart, because one is news of the
site and the other is not. RFC 9309 is less strict on the first, and on a rate limit: of a robots.txt answered in
the 400 range, 429 among them, it says "the crawler MAY access any resources on the server". Of one unreachable
through a server or network error it says what is done here: "the crawler MUST assume complete disallow".

HOW A FILE IS READ: RFC 9309's way, in parse() and allowed() below. A group is one or more user-agent lines and the
allow and disallow lines after them; groups that name the same crawler are read as one; a crawler no group names is
held to the "*" group; of the patterns that match an address the longest decides, and an allow decides a tie; "*"
stands for any run of characters and "$" ends a pattern; "Disallow:" with nothing after it disallows nothing; the
robots.txt itself may always be asked for. Python's own parser (urllib.robotparser), which the fee locator's first
version of this rule used on 2026-11-11, takes the first line that matches and reads "*" and "$" as themselves, so a
rule such as "Disallow: /*.pdf$" or "Disallow: /data*" bound no one. Crawl-delay is no part of the standard and is
kept all the same.

WHOSE NAME. A group binds a crawler when the group's name is found in the crawler's own, in any letter case, as the
standard has a product token found in the User-Agent header. Every name given is asked: the crawler's own, and the
library it is made of, since a site that bars python-requests by name means this crawler too. An address is read
only where every name may read it, and the longest Crawl-delay any of them is given is the one kept.

This module opens no connection. The crawler hands it the function that fetches a robots.txt, through its own session
and under its own name, so the file is asked for the way the pages will be.

REDIRECTS. Python's requests follows a redirect before the crawler sees the answer, so the rule asked of the address a
crawler starts from would say nothing of the one it ends at. guard(session, rb) holds a session's redirects to the
rule: a redirect to an address the rule does not allow is not followed, the answer that redirects is the one returned,
and barred_redirect(answer) names the address, which was never requested. A redirect the rule allows waits the target
host's Crawl-delay first. A robots.txt's own redirects are followed as they come, as the standard says a crawler should
follow them, since no rule can be asked while the file that holds it is being fetched.

HISTORY. The fee-document locator was the first to ask (2026-11-11, fetch_district_fee_docs.py); the looks of September
2026 asked no site. The rule was moved here on 2026-11-12 so that the other crawlers keep the same one, and the file
is read by the standard's rules from that day: the scheduled change check (source_check.py) the same day, and the
crawlers a person runs for district rules, management plans, permit registers and production reports after it, each
with its sessions' redirects held to the rule.
"""
from __future__ import annotations

import re
import urllib.parse as _urlp

MAX_DELAY_S = 60.0                 # a Crawl-delay is kept up to this; a site asking for longer is left for a person


def origin(url: str) -> str:
    """The scheme and host a robots.txt speaks for."""
    u = _urlp.urlparse(url)
    return f"{u.scheme}://{u.netloc}".lower()


def parse(text: str) -> list[dict]:
    """A robots.txt as its groups, in order: {"agents": the names it is for, lower case; "rules": (allow?, pattern)
    pairs as written; "crawl_delay": seconds or None}. A user-agent line after a rule starts a new group; any other
    record ends nothing; a rule before the first user-agent line binds no one; an empty pattern is no rule."""
    groups: list[dict] = []
    cur: dict | None = None
    naming = False
    for raw in text.lstrip("﻿").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key, val = key.strip().lower(), val.strip()
        if key == "user-agent":
            if cur is None or not naming:
                cur = {"agents": [], "rules": [], "crawl_delay": None}
                groups.append(cur)
            cur["agents"].append(val.lower())
            naming = True
        elif key in ("allow", "disallow"):
            naming = False
            if cur is not None and val:
                cur["rules"].append((key == "allow", val))
        elif key == "crawl-delay" and cur is not None:
            try:
                cur["crawl_delay"] = max(cur["crawl_delay"] or 0.0, float(val))
            except ValueError:
                pass
    return groups


def groups_for(groups: list[dict], name: str) -> list[dict]:
    """The groups that bind a crawler of this name: every group that names it, or, where none does, the "*" groups."""
    n = name.lower()
    own = [g for g in groups if any(a and a != "*" and a in n for a in g["agents"])]
    return own or [g for g in groups if "*" in g["agents"]]


_STAR, _DOLLAR = "\x00", "\x01"     # a "*" or "$" written as %2A or %24 is the character itself, not the sign


def _plain(s: str) -> str:
    """An address or a pattern with its percent-encoding undone, so that the two forms of one character compare equal."""
    s = re.sub(r"%2[aA]", _STAR, s)
    s = re.sub(r"%24", _DOLLAR, s)
    return _urlp.unquote(s)


def _regex(pattern: str) -> "re.Pattern":
    p = _plain(pattern)
    end = p.endswith("$")
    if end:
        p = p[:-1]
    body = ".*".join(re.escape(part) for part in p.split("*"))
    return re.compile(body.replace(re.escape(_STAR), r"\*").replace(re.escape(_DOLLAR), r"\$") + ("$" if end else ""), re.S)


def target(url: str) -> str:
    """What a pattern is matched against: the path of the address, with its query."""
    u = _urlp.urlparse(url)
    t = (u.path or "/") + (("?" + u.query) if u.query else "")
    return _plain(t).replace(_STAR, "*").replace(_DOLLAR, "$")


def allowed(groups: list[dict], name: str, url: str) -> bool:
    """Whether a robots.txt lets a crawler of this name read the address: the longest pattern that matches decides, an
    allow deciding a tie, and an address no pattern matches may be read."""
    t = target(url)
    if t == "/robots.txt":
        return True
    best_len, best_allow = -1, True
    for g in groups_for(groups, name):
        for allow, pattern in g["rules"]:
            if _regex(pattern).match(t):
                n = len(pattern.encode("utf-8"))
                if n > best_len or (n == best_len and allow):
                    best_len, best_allow = n, allow
    return best_allow


def delay(groups: list[dict], name: str) -> float | None:
    """The longest Crawl-delay the groups that bind this name ask for, or None."""
    ds = [g["crawl_delay"] for g in groups_for(groups, name) if g["crawl_delay"]]
    return max(ds) if ds else None


class Robots:
    """What each origin's robots.txt lets a crawler read, asked once an origin."""

    def __init__(self, fetch, names, max_delay: float = MAX_DELAY_S):
        self.fetch, self.names, self.max_delay, self.by = fetch, tuple(names), max_delay, {}
        self.asking = 0                # while a robots.txt is being fetched, its own redirects are not asked of the rule

    def rule(self, url: str) -> dict:
        o = origin(url)
        if o not in self.by:
            self.asking += 1
            try:
                status, text = self.fetch(o)
            finally:
                self.asking -= 1
            groups, wait = None, None
            if status == 200:
                groups = parse(text)
                says = "read"
                ds = [d for d in (delay(groups, n) for n in self.names) if d]
                wait = max(ds) if ds else None
            elif status in (401, 403, 407):
                says = "refused"
            elif status in (0, 429) or status >= 500:
                says = "not reached"
            else:
                says = "none published"
            self.by[o] = {"status": status, "says": says, "groups": groups, "crawl_delay": wait}
        return self.by[o]

    def allows(self, url: str) -> bool:
        if target(url) == "/robots.txt":
            return True                # the file itself may always be asked for, and asking the rule of it asks nothing
        r = self.rule(url)
        if r["says"] == "none published":
            return True
        if r["says"] in ("refused", "not reached") or (r["crawl_delay"] or 0) > self.max_delay:
            return False
        return all(allowed(r["groups"], name, url) for name in self.names)

    def wait(self, url: str, pause: float) -> float:
        return max(pause, self.rule(url)["crawl_delay"] or 0.0)

    def why_not(self, url: str) -> str:
        r = self.rule(url)
        if r["says"] == "refused":
            return f"the site refused its robots.txt (HTTP {r['status']}), so nothing of the site was read at this look"
        if r["says"] == "not reached":
            return (f"the site's robots.txt answered HTTP {r['status']}" if r["status"] else "the site's robots.txt could not be reached") \
                + ", so nothing of the site was read at this look"
        if (r["crawl_delay"] or 0) > self.max_delay:
            return f"the site's robots.txt asks crawlers to wait {r['crawl_delay']:g} seconds between requests, longer than this look waits"
        return "the site's robots.txt disallows this page to crawlers"

    def reached(self, url: str) -> bool:
        """False where the rule could not be asked for at all: this crawler's failure, and no news of the site."""
        return self.rule(url)["says"] != "not reached"

    def finding(self, url: str) -> str:
        """What a page this does not allow is filed under: unreachable is this look's failure, refused is the site's word."""
        return "SITE_REFUSED" if self.reached(url) else "SITE_UNREACHABLE"

    def record(self) -> dict:
        return {o: {k: r[k] for k in ("status", "says", "crawl_delay")} for o, r in self.by.items()}


def guard(session, robots: Robots, sleep=None):
    """Hold a requests session's redirects to the rule (REDIRECTS above), and give the session back. `sleep`, where
    given, is called with the target host's Crawl-delay before a redirect is followed."""
    plain = session.get_redirect_target

    def follow(resp):
        loc = plain(resp)
        if not loc or robots.asking:
            return loc
        to = _urlp.urljoin(resp.url, loc)
        if not robots.allows(to):
            resp.barred_redirect = to
            return None
        if sleep is not None and target(to) != "/robots.txt":
            sleep(robots.wait(to, 0.0))
        return loc

    session.get_redirect_target = follow
    return session


def for_session(session, names, timeout: float = 60.0, sleep=None, max_delay: float = MAX_DELAY_S) -> Robots:
    """The rule asked through a requests session: each robots.txt by the session's own GET, under the name the session
    gives, with the session's redirects held to the rule (guard). The session does the asking; this module still opens
    no connection. A robots.txt that does not answer is status 0."""
    def fetch(o: str) -> tuple[int, str]:
        try:
            r = session.get(o + "/robots.txt", timeout=timeout, allow_redirects=True)
            return r.status_code, (r.text if r.status_code == 200 else "")
        except Exception:                                          # noqa: BLE001
            return 0, ""

    rb = Robots(fetch, names, max_delay)
    guard(session, rb, sleep)
    return rb


def barred_redirect(resp) -> str | None:
    """The address an answer redirected to and a guarded session did not follow, the rule not allowing it; else None."""
    return getattr(resp, "barred_redirect", None)
