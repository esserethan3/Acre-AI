#!/usr/bin/env python3
"""A refusal on record: a host or an address that refused one of the district crawlers is asked by none of them again.

    rb = refusalrecord.for_session(session, names, "fetch_district_rules", sleep=time.sleep)
                                  # robotsrule's rule asked through the session, the record in front of it, and every
                                  # refusal the session is given noted; rb.allows(url) and the rest as robotsrule's
    refusalrecord.keep()          # once, in the crawler's main(): what the run was refused goes on record as it ends

WHY. Each of the crawlers a person runs for district sites (CRAWLERS below) asked every site afresh at each run, its
robots.txt first (robotsrule.py, from 2026-11-12), and nothing kept what a site had answered before. Their stores
filed nine sites as refusing them in September 2026, and the next run of any of them would have asked each of the
nine again; the live-feed poller (landfeeds.py, 2026-11-15) and the rainfall builder (build_district_rainfall.py,
2026-11-16) kept their own refusals, and the crawlers kept none. The poller and the rainfall builder read the record
too, from later the same day, in front of their own: a host one of the ten readers was refused is asked by none of
them, and each puts on it what it is refused. Each one's --again lifts only its own state's refusals: a host this
record holds as well stays unasked until it comes off it with --forget. The county-rule checker
(check_county_sources.py, 2026-12-30) is the eleventh: it asks the counties' own sites.

WHAT A REFUSAL IS. A robots.txt answered 401, 403 or 407 (robotsrule's refused), and any address answered 401, 403,
406 or 407, or 202, the answer a bot challenge gives in place of a page (landfeeds.py's REFUSALS and CHALLENGE). It is
the site's word, and is not tried again or another way. So is a page that tries out the reader's browser before it
shows anything ("Checking your browser"), whatever its status: a reader that knows one says so (Held.checked). A rate
limit, a server error, a 404 or no answer at all is no refusal: the site may be reached later, and robotsrule files a
robots.txt that cannot be reached apart from a refused one. A robots.txt that disallows a page is a rule, kept by
robotsrule at every run; nothing of it is put on record.

WHAT IS BARRED. A host that refuses its robots.txt or its home page (the path /) has refused the crawler: the host is
barred, its robots.txt with the rest, so nothing of it is asked. A refusal of any other address bars that address
alone: a document a site keeps private, or a page of a host a district's site only links to, says nothing of the rest
of the host (a Google Drive file that is not shared answers 403, and Drive holds other districts' rulebooks). A
browser check stands in front of a whole site and bars the host. A host is its name as asked, in any letter case and
on any scheme or port: www.example.org and example.org are two hosts, as a site's robots.txt sees them.

WHERE IT IS KEPT. data/crawl/site_refusals.json, in the repository: each entry the day, the answer, where it was
given and to whom, and the host's other refusals beside it. Each crawler reads it at its first request and adds what it
was refused when its run ends (keep()). A refusal given during a run bars the host or the address for the rest of that
run's rule; a finding made at the refusal says what the site answered, and one made at a later run, when nothing is
asked, says why not with the record's words. Nothing comes off the record but by a person:

    python3 platform/bulk/refusalrecord.py --list
    python3 platform/bulk/refusalrecord.py --forget HOST_OR_ADDRESS     # the next run asks it again

THE RECORD'S FIRST ENTRIES (2026-11-16) are the refusals the crawlers' stores and the poller's state file already
held, and those this repository's docs record from the trial runs of 2026-11-12 and the probes of 2026-11-15
(platform/docs/oilfield-water.md, docs/spec-freshness.md). Each is entered as it was recorded, under the host that
was asked; where the host that answered after a redirect was not recorded, the other of its two names is entered too.

This module opens no connection. It reads robotsrule's rule and holds the session a crawler hands it.
"""
from __future__ import annotations

import argparse
import atexit
import datetime as _dt
import json
import os
import sys
import urllib.parse as _urlp

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:   # appended, so no module of the same name is shadowed
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # (the poller imports this from the repository root)
import robotsrule  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "crawl", "site_refusals.json")
PAGE_REFUSALS = (401, 403, 406, 407)
CHALLENGE = 202
FORGET = "python3 platform/bulk/refusalrecord.py --forget"

# The crawlers that keep the record, and how an entry names each.
CRAWLERS = {
    "build_district_rule_docs": "the rule-document locator (build_district_rule_docs.py)",
    "fetch_district_rules": "the rules reader (fetch_district_rules.py)",
    "fetch_district_mgmt_plans": "the management-plan fetcher (fetch_district_mgmt_plans.py)",
    "fetch_district_permit_registers": "the permit-register locator (fetch_district_permit_registers.py)",
    "fetch_production_reports": "the production-report fetcher (fetch_production_reports.py)",
    "fetch_district_fee_docs": "the fee-document locator (fetch_district_fee_docs.py)",
    "read_district_fee_docs": "the fee-document reader (read_district_fee_docs.py)",
    "build_dfc_district_tracking": "the DFC tracking builder (build_dfc_district_tracking.py)",
    "build_district_rainfall": "the rainfall builder (build_district_rainfall.py)",
    "landfeeds": "the live-feed poller (landfeeds.py)",
    "check_county_sources": "the county-rule checker (check_county_sources.py)",
}

META = {
    "what": ("hosts and addresses that refused a crawler of the districts' or the counties' sites: none of the "
             "crawlers that keep this record asks them again until a person takes them off it "
             "(platform/bulk/refusalrecord.py)"),
    "a_refusal": ("a robots.txt answered 401, 403 or 407; any address answered 401, 403, 406 or 407, or 202, the "
                  "answer of a bot challenge; a page that tries out the reader's browser first"),
    "what_is_barred": ("a host, where it refused its robots.txt or its home page (the path /) or checks browsers; "
                       "otherwise the address alone (a key with a path)"),
    "crawlers": sorted(CRAWLERS),
}


def _today() -> str:
    return _dt.date.today().isoformat()


def host(url: str) -> str:
    """The host an address names, in lower case, without scheme or port."""
    try:
        return (_urlp.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def address(url: str) -> str:
    """An address without its scheme or fragment: the host, the path and the query."""
    p = _urlp.urlsplit(url)
    return host(url) + (p.path or "/") + (f"?{p.query}" if p.query else "")


def where(url: str) -> str:
    """Where on its host a refusal was given: its robots.txt or its home page, which bar the host, or this address."""
    path = _urlp.urlsplit(url).path or "/"
    return {"/robots.txt": "its robots.txt", "/": "its home page"}.get(path, "this address")


def why(key: str, entry: dict) -> str:
    """The reason a finding carries for an address on record."""
    return (f"not asked: {key} answered {entry.get('answer')} at {entry.get('at')} to {entry.get('to')} on "
            f"{entry.get('on')}, and a site or an address that refused is not asked again until a person takes it "
            f"off the record ({FORGET} {key})")


class Record:
    """The record as one run reads it: the entries held when the run began, and those it adds."""

    def __init__(self, path: str | None = None):
        self.path = path or PATH
        self.held: dict[str, dict] = {}
        try:
            with open(self.path, encoding="utf-8") as fh:
                self.held = dict((json.load(fh) or {}).get("refused") or {})
        except FileNotFoundError:
            pass
        self.new: dict[str, dict] = {}

    def on_record(self, url: str) -> tuple[str, dict] | None:
        """(key, entry) of the refusal that bars an address: its host's, else its own; None where there is none."""
        for k in (host(url), address(url)):
            if k and k in self.held:
                return k, self.held[k]
        return None

    def note(self, key: str, entry: dict) -> None:
        if key not in self.held and key not in self.new:
            self.new[key] = entry

    def save(self) -> int:
        """Add this run's refusals to the file, each under a key the file does not hold yet; the number added."""
        if not self.new:
            return 0
        try:
            with open(self.path, encoding="utf-8") as fh:
                doc = json.load(fh) or {}
        except FileNotFoundError:
            doc = {}
        refused = dict(doc.get("refused") or {})
        added = [k for k in self.new if k not in refused]
        refused.update({k: self.new[k] for k in added})
        doc = {"meta": dict(doc.get("meta") or META, updated=_today()), "refused": dict(sorted(refused.items()))}
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        os.replace(self.path + ".tmp", self.path)
        self.held.update(self.new)
        self.new.clear()
        return len(added)


_RECORD: Record | None = None


def record() -> Record:
    """The record this process reads, loaded once from PATH."""
    global _RECORD
    if _RECORD is None or _RECORD.path != PATH:
        _RECORD = Record(PATH)
    return _RECORD


def save() -> int:
    """Write what this process was refused, if anything; the number of entries added."""
    if _RECORD is None:
        return 0
    n = _RECORD.save()
    if n:
        print(f"{n} refusal(s) put on record in {os.path.relpath(_RECORD.path, ROOT)}", flush=True)
    return n


_KEPT = False


def keep() -> None:
    """From a crawler's main(): put on record, as the process ends, what this run was refused. A crawler's functions
    called from anywhere else (the test suite) note refusals for their own rule and write nothing."""
    global _KEPT
    if not _KEPT:
        atexit.register(save)
        _KEPT = True


class Held(robotsrule.Robots):
    """robotsrule's rule with the record in front of it: a host or an address on record, or refused to this rule, is
    not allowed and is not asked, its robots.txt among them, and the reason is the record's."""

    def __init__(self, fetch, names, by: str, max_delay: float = robotsrule.MAX_DELAY_S,
                 refusals: Record | None = None):
        super().__init__(fetch, names, max_delay)
        self.crawler = CRAWLERS.get(by, by)
        self.refusals = refusals if refusals is not None else record()
        self.noted: dict[str, dict] = {}          # what this rule was refused, by key

    def barred(self, url: str, whole_host: bool = False) -> tuple[str, dict] | None:
        """(key, entry) of the refusal that bars an address, on record or noted by this rule; with whole_host, only a
        refusal of the address's whole host."""
        for k in (host(url),) if whole_host else (host(url), address(url)):
            if k and k in self.refusals.held:
                return k, self.refusals.held[k]
            if k and k in self.noted:
                return k, self.noted[k]
        return None

    def on_record(self, url: str) -> tuple[str, dict] | None:
        """(key, entry) of a refusal the record held when this run began that bars the address; else None."""
        return self.refusals.on_record(url)

    def answered(self, url: str, status) -> None:
        """What an address answered this rule's crawler, where it is a refusal: noted, under its host where the address
        is the host's robots.txt or its home page, and under the address alone otherwise."""
        h = host(url)
        if not h or status not in PAGE_REFUSALS and status != CHALLENGE:
            return
        at = where(url)
        key = h if at != "this address" else address(url)
        if self.barred(url, whole_host=key == h) is not None:
            return
        answer = f"HTTP {status}" + (" (a challenge)" if status == CHALLENGE else "")
        self.noted[key] = {"on": _today(), "answer": answer, "at": at, "url": url, "to": self.crawler}
        self.refusals.note(key, self.noted[key])

    def checked(self, url: str) -> None:
        """An address answered with a page that tries out the reader's browser first: the site's no to a program,
        whatever its status, and one that stands in front of all its pages. The host is barred."""
        h = host(url)
        if h and self.barred(url, whole_host=True) is None:
            self.noted[h] = {"on": _today(), "answer": "a browser check", "at": where(url), "url": url,
                             "to": self.crawler}
            self.refusals.note(h, self.noted[h])

    def rule(self, url: str) -> dict:
        o = robotsrule.origin(url)
        if o not in self.by:
            got = self.barred(o, whole_host=True)
            if got is not None:                  # the host refused: its robots.txt is not asked
                self.by[o] = {"status": None, "says": "refused", "groups": None, "crawl_delay": None,
                              "on_record": got[0]}
                return self.by[o]
            r = super().rule(url)
            self.answered(o + "/robots.txt", r["status"])
            if r["says"] != "refused" and self.barred(o, whole_host=True) is not None:
                r["says"] = "refused"            # a robots.txt answered 406, or a challenge's 202, is the site's no too
            return r
        return self.by[o]

    def allows(self, url: str) -> bool:
        got = self.barred(url)
        if got is None:
            return super().allows(url)
        if got[0] == host(url):
            self.rule(url)                       # the host filed as not asked: nothing is requested for it
        return False

    def why_not(self, url: str) -> str:
        """The record's words for an address on record, or refused this run where robotsrule's own say nothing of it; a
        robots.txt refused this run (401, 403, 407) keeps robotsrule's, which say what the site answered."""
        got = self.barred(url)
        if got is not None and (self.on_record(url) is not None or self.rule(url)["says"] != "refused"):
            return why(*got)
        return super().why_not(url)

    def reached(self, url: str) -> bool:
        return True if self.barred(url) is not None else super().reached(url)

    def record(self) -> dict:
        rec = super().record()
        for o, r in self.by.items():
            if "on_record" in r:
                rec[o].update(asked=False, on_record=r["on_record"])
        return rec


def watch(session, rule: Held):
    """Hold a requests session's answers to the record: each refusal it is given is noted at the address that gave it
    (a response hook, so a redirect's every step is seen). A session without hooks is left as it is."""
    hooks = getattr(session, "hooks", None)
    if not isinstance(hooks, dict) or not isinstance(hooks.get("response"), list):
        return session

    def hook(resp, *_a, **_k):
        rule.answered(str(getattr(resp, "url", "") or ""), getattr(resp, "status_code", None))
        return None

    hooks["response"].append(hook)
    return session


def for_session(session, names, by: str, timeout: float = 60.0, sleep=None,
                max_delay: float = robotsrule.MAX_DELAY_S) -> Held:
    """robotsrule.for_session with the record in front of the rule: each robots.txt by the session's own GET, the
    session's redirects held to the rule (robotsrule.guard), and its refusals noted (watch)."""
    def fetch(o: str) -> tuple[int, str]:
        try:
            r = session.get(o + "/robots.txt", timeout=timeout, allow_redirects=True)
            return r.status_code, (r.text if r.status_code == 200 else "")
        except Exception:                                          # noqa: BLE001
            return 0, ""

    rb = Held(fetch, names, by, max_delay)
    robotsrule.guard(session, rb, sleep)
    watch(session, rb)
    return rb


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--list", action="store_true", help="print the record")
    ap.add_argument("--forget", metavar="HOST_OR_ADDRESS", help="take an entry off the record")
    a = ap.parse_args(argv)
    try:
        with open(PATH, encoding="utf-8") as fh:
            doc = json.load(fh) or {}
    except FileNotFoundError:
        doc = {}
    refused = dict(doc.get("refused") or {})
    if a.forget:
        h, sep, rest = a.forget.strip().partition("/")
        key = h.lower() + sep + rest                         # a host in any case; a path as it was recorded
        if key not in refused:
            print(f"{key} is not on record", file=sys.stderr)
            return 1
        e = refused.pop(key)
        doc = {"meta": dict(doc.get("meta") or META, updated=_today()), "refused": refused}
        with open(PATH + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        os.replace(PATH + ".tmp", PATH)
        print(f"{key} taken off the record (it answered {e.get('answer')} on {e.get('on')}): the next run asks it")
        return 0
    for k, e in refused.items():
        print(f"{k}: {e.get('answer')} at {e.get('at')}, {e.get('on')}, to {e.get('to')}"
              + (f"; {len(e['also'])} other refusal(s)" if e.get("also") else ""))
    print(f"{len(refused)} on record")
    return 0


if __name__ == "__main__":
    sys.exit(main())
