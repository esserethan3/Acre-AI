#!/usr/bin/env python3
"""
landfeeds — the live-feed layer.

The spec (county_rules.yaml) is slow, hand-authored, primary-source truth:
ordinances, lot floors, road standards. It must stay pristine. But some inputs
change by the day — groundwater drought stages, Edwards critical-period
reductions — and the water sub-score caps its own confidence whenever it cannot
see them ("STAGE NOT POLLED").

So live feeds live in a SEPARATE overlay, not in the YAML:

    poll the sources  ->  feed_state.json  ->  merged onto the spec in memory

This keeps two things that churn at wildly different rates in two different
files, and it means a bad or stale scrape can never corrupt the curated spec.

Two parsers, the pair CONTINUE_HERE.md flagged as highest value:
  eaa_cpm_v1        Edwards Aquifer Authority critical-period stage (5 counties)
  htgcd_drought_v1  Hays Trinity drought stage + permit moratorium

Discipline, unchanged: a fetch we cannot complete or parse returns ok=False and
writes NOTHING. It never overwrites a verified value with a guess.

The sites are asked under the crawlers' network rule (THE NETWORK RULE below):
robots.txt first, and a source that refused is not asked again until a person
says so.

    python3 landfeeds.py            # poll and show readings
    python3 landfeeds.py --write    # also write feed_state.json overlay
    python3 landfeeds.py --only eaa_cpm_v1,bseacd_drought_v1 --write
                                    # poll these feeds; the others' readings stay
    python3 landfeeds.py --again    # ask again the sources that refused
"""

from __future__ import annotations
import re, html, json, os, ssl, sys, time
from dataclasses import dataclass, asdict
from datetime import date, datetime
from typing import Any
from urllib.request import build_opener, ProxyHandler, HTTPSHandler, HTTPRedirectHandler, Request
from urllib.error import URLError, HTTPError
from urllib.request import getproxies

# Anchored to this module, NOT to the working directory. As a bare relative
# path it resolved against cwd, so anything run from platform/ — which is every
# ETL entry point, per their own documented usage — looked for
# platform/feed_state.json, found nothing, and silently scored on the raw spec.
# The overlay reported "0 feeds applied" and nobody was any the wiser.
STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "feed_state.json")
_CA = "/root/.ccr/ca-bundle.crt"


# ------------------------------------------------------------ the network rule ----
#
# THE NETWORK RULE. The sites polled here are the districts' and the EAA's own,
# and they are asked the way the repository's crawlers ask them
# (platform/bulk/robotsrule.py): a site's robots.txt first, once a poll and
# before any page of it; a page it disallows, or a redirect to one, is not
# requested; its Crawl-delay is kept. A refusal -- 401, 403, 406 or 407, a
# robots.txt refused, or the 202 a bot challenge answers with -- is the site's
# word. It is recorded as one (`refused`), never retried or worked around, and
# later polls do not ask that source again until a person says to (--again).
# Until 2026-11-15 this module asked no robots.txt, and every poll asked again
# the sites that had refused the one before it. From 2026-11-16 the district
# crawlers' record of refusals (platform/bulk/refusalrecord.py) stands in front
# of the rule too: a host or an address any of them was refused is not asked,
# and a poll that writes its state (--write) puts on that record what it was
# refused. --again lifts only this state's refusals: a host that record holds
# as well stays unasked until it comes off it (refusalrecord.py --forget).
UA = "Mozilla/5.0 (landfeeds)"
# What a robots.txt group may call this poller: its own name, and its library's.
ROBOT_NAMES = (UA, "Python-urllib")
REFUSALS = (401, 403, 406, 407)
CHALLENGE = 202          # how a bot challenge answers a page (Hays Trinity's, 2026-08-27)


def _robotsrule():
    """The crawlers' rule, platform/bulk/robotsrule.py. Asked for only when a
    poll runs, so the scoring paths that import this module for its overlay put
    nothing on the import path; appended, so no module of the same name is
    shadowed."""
    bulk = os.path.join(os.path.dirname(os.path.abspath(__file__)), "platform", "bulk")
    if bulk not in sys.path:
        sys.path.append(bulk)
    import robotsrule
    return robotsrule


def _refusalrecord():
    """The district crawlers' record of refusals, platform/bulk/refusalrecord.py, asked for as the rule is."""
    _robotsrule()
    import refusalrecord
    return refusalrecord


class _HeldRedirects(HTTPRedirectHandler):
    """A page's redirects held to the rule: one to an address the site's
    robots.txt does not allow is not followed, and the answer that redirects is
    the one returned; one it allows waits the target's Crawl-delay first. A
    robots.txt's own redirects are followed as they come."""

    def __init__(self) -> None:
        super().__init__()
        self.robots: Any = None
        self.barred: str | None = None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        rb = self.robots
        if rb is not None and not rb.asking:
            if not rb.allows(newurl):
                self.barred = newurl
                return None
            time.sleep(rb.wait(newurl, 0.0))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _decoded(raw: bytes) -> str:
    # Some district sites send gzip regardless of Accept-Encoding
    # (ccgcd.org does). Un-gzipped bytes decoded with replace produce
    # mojibake that contains no words at all — every regex "fails" and
    # the reading looks like a page with nothing on it, which is the
    # dangerous kind of wrong. Sniff the magic bytes instead of
    # trusting headers.
    if raw[:2] == b"\x1f\x8b":
        import gzip as _gz
        try:
            raw = _gz.decompress(raw)
        except OSError:
            pass
    return raw.decode("utf-8", "replace")


class Net:
    """One poll's connection: a single opener (the session's proxy, TLS verified
    against its CA bundle) whose redirects are held to the rule, and the rule,
    each robots.txt asked through that opener under this poller's name."""

    def __init__(self, timeout: int = 40) -> None:
        try:
            ctx = ssl.create_default_context(cafile=_CA)
        except Exception:
            ctx = ssl.create_default_context()
        self.timeout = timeout
        self.sleep = time.sleep          # a check hands in its own, to wait for nothing
        self.held = _HeldRedirects()
        self.opener = build_opener(ProxyHandler(getproxies()), HTTPSHandler(context=ctx), self.held)
        self.robots = _refusalrecord().Held(self._robots_txt, ROBOT_NAMES, "landfeeds")
        self.held.robots = self.robots

    def _robots_txt(self, origin: str) -> tuple[int, str]:
        """(status, text) of a site's robots.txt; status 0 where no answer came."""
        try:
            req = Request(origin + "/robots.txt", headers={"User-Agent": UA})
            with self.opener.open(req, timeout=self.timeout) as r:
                return r.getcode() or 0, _decoded(r.read())
        except HTTPError as e:
            return e.code, ""
        except (URLError, TimeoutError, OSError, ValueError):
            return 0, ""

    def get(self, url: str) -> tuple[int, bytes, str | None]:
        """(status, body, barred) of one GET: barred names the address of a
        redirect the rule did not let it follow, which was never requested."""
        self.held.barred = None
        try:
            with self.opener.open(Request(url, headers={"User-Agent": UA}), timeout=self.timeout) as r:
                return r.getcode() or 0, r.read(), None
        except HTTPError as e:
            return e.code, b"", self.held.barred


# ------------------------------------------------------------------ fetch ----

def fetch_text(url: str, net: Net | None = None) -> tuple[str | None, str, str | None]:
    """Return (plaintext, note, refused). plaintext is None on any failure — the
    caller must treat None as UNKNOWN, never as an empty/absent stage. refused
    is the site's refusal as it answered, None where it did not refuse."""
    net = net or Net()
    rb = net.robots
    on_record = getattr(rb, "on_record", None)                 # the crawlers' record, where the rule is held to it
    answered = getattr(rb, "answered", None)
    if not rb.allows(url):
        if on_record is not None and on_record(url) is not None:   # the record keeps that refusal, in its own words,
            return None, f"not fetched: {rb.why_not(url)}", None    # and the host's rule is not asked for it
        said = rb.rule(url)
        refused = f"robots.txt HTTP {said['status']}" if said["says"] == "refused" else None
        return None, f"not fetched: {rb.why_not(url)}", refused
    net.sleep(rb.wait(url, 0.0))
    try:
        code, raw, barred = net.get(url)
    except (URLError, TimeoutError, OSError, ValueError) as e:
        return None, f"fetch failed: {e}", None
    if barred:
        said = rb.rule(barred)
        refused = f"robots.txt HTTP {said['status']}" if said["says"] == "refused" else None
        return None, f"not fetched: it redirects to {barred}, where {rb.why_not(barred)}", refused
    if answered is not None:
        answered(url, code)                                    # a refusal goes on the crawlers' record too
    if code in REFUSALS:
        return None, f"refused (HTTP {code})", f"HTTP {code}"
    body = _decoded(raw)
    if code == CHALLENGE:
        return None, f"refused (HTTP {code}, {len(body)} bytes: a challenge)", f"HTTP {code} (a challenge)"
    if code != 200:
        return None, f"HTTP {code}", None
    if len(body) < 2000:
        return None, f"HTTP {code}, {len(body)} bytes (challenge/stub?)", None
    text = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)))
    return text, f"HTTP {code}, {len(body)} bytes", None


# ---------------------------------------------------------------- reading ----

@dataclass
class FeedReading:
    parser_id: str
    ok: bool
    source_url: str
    as_of: str
    note: str = ""
    current_stage: str | None = None
    new_permit_moratorium: bool | None = None
    curtailment_pct: dict | None = None
    confidence: float = 0.0
    evidence: str = ""
    # When the DISTRICT declared this, as opposed to when we read the page.
    # Those are different dates and the gap can be years: Hill Country UWCD's
    # Stage 4 notice is live on its site today and was declared at the August 8,
    # 2023 board meeting. A stage stays in force until it is changed, so the
    # reading is still the district's current published position — but three
    # years without an update is a reason for doubt, and that doubt has to live
    # somewhere other than a human's memory.
    declared_on: str | None = None
    # The site's refusal, where it refused: {"on": the day, "answer": what it
    # answered}. A source that refused is not asked again until a person says
    # to (THE NETWORK RULE).
    refused: dict | None = None


def _declared_on(text: str) -> date | None:
    """The date the district says it declared/adopted the current stage."""
    pats = (r"(?:at (?:their|its) )?([A-Z][a-z]+ \d{1,2},? \d{4}) (?:board )?meeting",
            r"(?:declared|adopted|effective|took effect)(?:[^.]{0,40}?)"
            r"\b([A-Z][a-z]+ \d{1,2},? \d{4})")
    for pat in pats:
        m = re.search(pat, text)
        if m:
            for fmt in ("%B %d, %Y", "%B %d %Y"):
                try:
                    return datetime.strptime(m.group(1), fmt).date()
                except ValueError:
                    continue
    return None


# A drought stage is not news that goes stale in a week — Texas districts hold
# one for months or years, and a stage declared last summer and still posted is
# a stage still in force, not a neglected page. So there is exactly ONE
# threshold here, set where the currency of the page itself becomes genuinely
# doubtful rather than where the declaration merely stops being recent.
STALE_DECLARATION_DAYS = 730


def age_confidence(base: float, declared: date | None, today: date | None = None) -> float:
    """Discount a reading whose declaration is old enough to doubt the PAGE.

    One rule rather than a hand-picked number per parser, so two sources of the
    same vintage cannot end up claiming different authority. Two things it
    deliberately does not do: penalise a reading with no published declaration
    date (absence of a date is not evidence of age, and inventing one would be
    the guess this module refuses), and penalise the ordinary case of a stage
    that has simply been in force a while — which would have cut BSEACD's
    actively-maintained status page for no reason.
    """
    if declared is None:
        return base
    days = ((today or date.today()) - declared).days
    return base if days <= STALE_DECLARATION_DAYS else round(base * 0.5, 2)


# EAA San Antonio pool withdrawal-reduction schedule -> stage roman numeral.
_EAA_SA = {20: "1", 30: "2", 35: "3", 40: "4", 44: "5"}


def parse_eaa(text: str, url: str) -> FeedReading:
    today = date.today().isoformat()
    r = FeedReading("eaa_cpm_v1", False, url, today)
    m = re.search(r"San Antonio Pool.{0,240}?(\d+)% ?CURRENT REDUCTION", text, re.I)
    if not m:
        r.note = "San Antonio pool current-reduction widget not found"
        return r
    pct = int(m.group(1))
    stage = _EAA_SA.get(pct)
    if stage is None:
        # unknown percentage — nearest lower known threshold, reduced confidence
        below = [p for p in _EAA_SA if p <= pct]
        stage = _EAA_SA[max(below)] if below else "?"
        r.confidence = 0.55
        r.note = f"reduction {pct}% not on known SA schedule; mapped provisionally"
    else:
        r.confidence = 0.9
    j17 = re.search(r"J-?17.{0,60}?(\d{3}\.\d)\s*ft", text, re.I)
    r.ok = True
    r.current_stage = f"Stage {stage} CPM (San Antonio Pool)"
    r.new_permit_moratorium = False
    r.curtailment_pct = {"san_antonio_pool": pct}
    r.evidence = f"'{pct}% CURRENT REDUCTION'" + (f", J-17 10-day avg {j17.group(1)} ft" if j17 else "")
    if not r.note:
        r.note = "San Antonio pool current-status widget"
    return r


# The Authority's own schedule for the Uvalde pool (its rules' Table 1, held in data/water/eaa_program.json):
# Stages II to V cut 5, 20, 35 and 44%, at J-27 below 850, 845, 842 and 840 ft; the pool has no Stage I.
_EAA_UV = {5: "II", 20: "III", 35: "IV", 44: "V"}


def parse_eaa_uvalde(text: str, url: str) -> FeedReading:
    """The Edwards Aquifer Authority's Uvalde pool, from the same homepage as the San Antonio pool's widget.

    parse_eaa reads the San Antonio pool and never the Uvalde pool, so until 2026-11-15 nothing read the
    Uvalde pool, and Uvalde County, which lies in it whole, took no stage. The homepage states each pool's
    position in a sentence ('Uvalde Pool is in No Stage: 0% reduction', 'San Antonio Pool is in Stage 2: 30%
    reduction') beside the widget's 'Uvalde Pool 0% CURRENT REDUCTION'. The sentence is read, and the widget's
    figure must agree with it, or nothing is read. A stage's cut must be the one the Authority's schedule gives
    it, or the reading is provisional at reduced confidence. No Stage is read as such: the pool is in no
    critical period, and no cut is claimed."""
    today = date.today().isoformat()
    r = FeedReading("eaa_uvalde_v1", False, url, today)
    said = set(re.findall(r"Uvalde\s+Pool\s+is\s+in\s+(No\s+Stage|Stage\s+(?:[1-5]|I{1,3}|IV|V))\s*:\s*(\d{1,3})\s*%\s*"
                          r"reduction", text, re.I))
    widget = set(int(p) for p in re.findall(r"Uvalde\s+Pool\s+(\d{1,3})\s*%\s*CURRENT\s+REDUCTION", text, re.I))
    if len(said) != 1:
        r.note = ("no 'Uvalde Pool is in ...: N% reduction' sentence on the homepage" if not said
                  else f"the homepage's Uvalde pool sentences disagree ({len(said)}); none is read")
        return r
    stage_words, pct_s = said.pop()
    pct = int(pct_s)
    if widget and widget != {pct}:
        r.note = f"the sentence says {pct}% and the widget {sorted(widget)}; nothing is read"
        return r
    stage_words = " ".join(stage_words.split())
    num = re.sub(r"(?i)^stage\s+", "", stage_words)
    roman = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V"}.get(num, num.upper())
    j27 = re.search(r"Uvalde\s*\(J27WL\)\s*(\d{3}\.\d)\s*10\s*DAY\s*AVERAGE", text, re.I)
    r.ok = True
    r.new_permit_moratorium = False
    if stage_words.lower() == "no stage":
        r.current_stage = "No Stage (Uvalde Pool)"
        r.confidence = 0.9 if pct == 0 else 0.55
        r.note = "Uvalde pool sentence on the homepage" + (
            "" if pct == 0 else f"; No Stage with a {pct}% cut is not on the schedule")
        if pct:
            r.curtailment_pct = {"uvalde_pool": pct}
    else:
        arabic = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5"}.get(roman, roman)
        r.current_stage = f"Stage {arabic} CPM (Uvalde Pool)"
        r.curtailment_pct = {"uvalde_pool": pct}
        if _EAA_UV.get(pct) == roman:
            r.confidence = 0.9
            r.note = "Uvalde pool sentence on the homepage"
        else:
            r.confidence = 0.55
            r.note = f"Stage {roman} at {pct}% is not on the Authority's Uvalde pool schedule; read provisionally"
    r.evidence = (f"'Uvalde Pool is in {stage_words}: {pct}% reduction'"
                  + (f", the widget's '{pct}% CURRENT REDUCTION'" if widget else "")
                  + (f", J-27 10-day avg {j27.group(1)} ft" if j27 else ""))
    return r


def parse_tgrgcd(text: str, url: str) -> FeedReading:
    """Trinity Glen Rose GCD (northern Bexar) — the stage its homepage states.

    The homepage says it twice: in a sentence, 'the Trinity Glen Rose District is still in Stage 2 of its Drought
    Management Plan', and on its dashboard, '(Drought Stage 2 ) DROUGHT STAGE'. Both are read and must name one
    stage, or nothing is read. Neither is dated, so the reading is an undated current-stage statement at 0.7, as
    Blanco-Pedernales' is. The page names no reduction for the stage and nothing of permits, so the reading claims
    no cut and no moratorium either way."""
    today = date.today().isoformat()
    r = FeedReading("tgrgcd_drought_v1", False, url, today)
    said = set(re.findall(r"Trinity\s+Glen\s+Rose\s+District\s+is\s+(?:still\s+|now\s+|currently\s+)?in\s+"
                          r"Stage\s*([1-5])\s+of\s+its\s+Drought\s+Management\s+Plan", text, re.I))
    tile = set(re.findall(r"\(\s*Drought\s+Stage\s*([1-5])\s*\)\s*DROUGHT\s+STAGE", text, re.I))
    found = said | tile
    if not said or len(found) != 1:
        r.note = ("no 'District is ... in Stage N of its Drought Management Plan' sentence on the homepage" if not said
                  else f"the homepage's sentence and dashboard name {len(found)} stages ({', '.join(sorted(found))}); "
                  "none is read")
        return r
    stage = found.pop()
    r.ok = True
    r.current_stage = f"Drought Stage {stage}"
    r.new_permit_moratorium = True if re.search(
        r"no new (well )?permits|not .{0,25}accept.{0,30}permit|moratorium", text, re.I) else None
    r.confidence = age_confidence(0.7, None)
    r.evidence = (f"'in Stage {stage} of its Drought Management Plan'"
                  + (f", the dashboard's '(Drought Stage {stage}) DROUGHT STAGE'" if tile else ""))
    r.note = "the homepage's stage sentence (undated)"
    return r


_HTGCD_STAGES = ["EXCEPTIONAL", "EMERGENCY", "CRITICAL", "ALARM",
                 "STAGE V", "STAGE IV", "STAGE III", "STAGE II", "STAGE I"]


def parse_htgcd(text: str, url: str) -> FeedReading:
    today = date.today().isoformat()
    r = FeedReading("htgcd_drought_v1", False, url, today)
    up = text.upper()
    found = next((s for s in _HTGCD_STAGES if s in up), None)
    if not found:
        r.note = "no recognizable drought-stage label on page"
        return r
    r.ok = True
    r.current_stage = found
    r.new_permit_moratorium = bool(re.search(r"no new permits|not.{0,20}accept.{0,30}permit", up, re.I))
    cur = {}
    mc = re.search(r"(\d+)%.{0,40}?(DISTRICT|CURTAIL|REDUC)", up)
    if mc:
        cur["district_wide"] = int(mc.group(1))
    r.curtailment_pct = cur or None
    r.confidence = 0.8
    r.evidence = f"stage label '{found}' present"
    return r


def parse_bseacd(text: str, url: str) -> FeedReading:
    today = date.today().isoformat()
    r = FeedReading("bseacd_drought_v1", False, url, today)
    m = re.search(r"District is in (Water Conservation|Stage\s+\d[A-Za-z ]*?Drought)", text, re.I)
    if not m:
        r.note = "current-stage sentence not found on page"
        return r
    stage = re.sub(r"\s+", " ", m.group(1)).strip()
    # Same rule as every other parser: how long ago the district declared this
    # is part of how much the reading is worth. BSEACD updates promptly, so in
    # practice this leaves 0.9 alone — which is the point of applying it here
    # too rather than only where it bites.
    declared = _declared_on(text)
    r.ok = True
    r.current_stage = stage
    r.new_permit_moratorium = False
    r.declared_on = declared.isoformat() if declared else None
    r.confidence = age_confidence(0.9, declared)
    r.evidence = (f"'District is in {stage}'"
                  + (f", effective {declared.isoformat()}" if declared else ""))
    r.note = "drought-status page"
    return r


def parse_ctgcd(text: str, url: str) -> FeedReading:
    """Central Texas GCD — the single countywide district governing Burnet.

    Until this existed, every well-water parcel in Burnet scored water 50: the
    unpolled-district default, base 60 less 10 for a 100% unpolled share, at
    confidence 0.45. Water carries 20% of the composite, so the heaviest
    constraint in Texas land was a constant across all 49,851 parcels and
    ranked nothing.

    The district publishes no status widget. Its drought-status link redirects
    to a JavaScript well-map, so the stage is only stated in an ANNOUNCEMENT on
    the homepage — 'District Decreases Drought Stage from 3 to 2'. Two
    consequences the confidence reflects:

      * A transition headline gives the current stage as the SECOND number,
        whichever direction it moved. Reading the first would invert the answer.
      * An announcement is not a live status. There is no publish date on the
        post, so it cannot be aged, and ENGINE.md's 12-30 hour drought TTL
        cannot be honoured against it. It is scored as evidence of the current
        stage, not proof of it — 0.7, below the 0.9 the EAA and BSEACD widgets
        earn — and the note says so rather than letting a caller assume parity.
    """
    today = date.today().isoformat()
    r = FeedReading("ctgcd_drought_v1", False, url, today)

    # A direct declaration outranks a transition headline if the district ever
    # publishes one, so try it first.
    direct = re.search(r"(?:currently|now|remains?)\s+in\s+Stage\s*([0-5])"
                       r"|District\s+is\s+in\s+Stage\s*([0-5])", text, re.I)
    trans = re.search(r"Drought\s+Stage\s+from\s*([0-5])\s*(?:\(\w+\)\s*)?to\s*([0-5])", text, re.I)

    if direct:
        stage = direct.group(1) or direct.group(2)
        r.confidence = 0.8
        r.evidence = re.sub(r"\s+", " ", direct.group(0)).strip()
        r.note = "explicit current-stage statement on the district homepage"
    elif trans:
        stage = trans.group(2)                     # destination, not origin
        r.confidence = 0.7
        r.evidence = (f"'{re.sub(r'  +', ' ', trans.group(0)).strip()}' "
                      f"(moved {trans.group(1)} -> {trans.group(2)})")
        r.note = ("stage taken from a district ANNOUNCEMENT, not a live status widget; "
                  "the post carries no publish date, so it cannot be aged against the "
                  "drought TTL — treat as evidence of the current stage, not proof")
    else:
        r.note = "no stage declaration or transition headline found on the district homepage"
        return r

    label = {"0": "No Drought", "1": "Stage 1 (Mild)", "2": "Stage 2 (Moderate)",
             "3": "Stage 3 (Severe)", "4": "Stage 4 (Critical)",
             "5": "Stage 5 (Emergency)"}.get(stage, f"Stage {stage}")
    r.ok = True
    r.current_stage = label
    r.new_permit_moratorium = bool(
        re.search(r"no new (well )?permits|not .{0,25}accept.{0,30}permit applications|"
                  r"moratorium", text, re.I))
    mc = re.search(r"(\d{1,3})\s*%.{0,40}?(reduction|curtail|cut ?back)", text, re.I)
    if mc:
        r.curtailment_pct = {"district_wide": int(mc.group(1))}
    return r


def parse_cowcreek(text: str, url: str) -> FeedReading:
    """Cow Creek GCD (Kendall). The stage lives in two places on the homepage:
    a heading ("Stage 2 Drought Restrictions") and a board-meeting announcement
    ("cautiously moved from Drought Stage 3 to Drought Stage 2"). The
    announcement's DESTINATION is authoritative when both exist — the heading
    has lagged a stage change on other districts' sites — and a transition read
    from the wrong end inverts the answer, same trap as CTGCD."""
    today = date.today().isoformat()
    r = FeedReading("cowcreek_drought_v1", False, url, today)
    trans = re.search(r"moved\s+from\s+Drought\s+Stage\s*([0-5])\s*to\s*Drought\s+Stage\s*([0-5])",
                      text, re.I)
    head = re.search(r"Stage\s*([0-5])\s*Drought\s+Restrictions", text, re.I)
    if trans:
        stage = trans.group(2)
        r.confidence = 0.75
        r.evidence = re.sub(r"\s+", " ", trans.group(0)).strip()
        r.note = "board-meeting announcement on the district homepage (no publish date)"
        if head and head.group(1) != stage:
            r.confidence = 0.6
            r.note += f"; heading disagrees (says Stage {head.group(1)}) — announcement destination kept"
    elif head:
        stage = head.group(1)
        r.confidence = 0.7
        r.evidence = re.sub(r"\s+", " ", head.group(0)).strip()
        r.note = "stage heading on the district homepage"
    else:
        r.note = "no stage heading or transition announcement found on homepage"
        return r
    r.ok = True
    r.current_stage = f"Drought Stage {stage}"
    r.new_permit_moratorium = bool(
        re.search(r"no new (well )?permits|not .{0,25}accept.{0,30}permit|moratorium", text, re.I))
    mc = re.search(r"(\d{1,3})\s*%.{0,40}?(reduction|curtail)", text, re.I)
    if mc:
        r.curtailment_pct = {"district_wide": int(mc.group(1))}
    return r


def parse_bpgcd(text: str, url: str) -> FeedReading:
    """Blanco-Pedernales GCD. The /drought page carried a DATED press-release
    line — 'PRESS RELEASE - Drought Update 20260416 Drought Stage 2' — which is
    better sourcing than most districts manage. By 2026-11-15 it lists the
    stage's documents instead, a press release and a dated handout ('Press
    Release Drought Stage 3 (Severe).pdf', 'DROUGHT STAGE 3-Handout
    20260504.pdf'), read where every press release and handout named is one
    stage's. The page ALSO carries the full four-stage definitions table
    ('Stage 1 Stage 2 Stage 3 Stage 4 Mild Moderate Severe Critical'), so no
    regex reads the first 'Stage N' on the page, which would read the TABLE.

    The release's date is the DECLARATION's (declared_on, aged by
    age_confidence like every parser's), not the reading's. Until 2026-11-15 it
    was stamped as as_of, so a release more than 14 days old never reached a
    score, and Blanco's stage had not since April. And the goal is the stage's
    own cell of the table's goal row ('5-10%', '20%', '20-50%', '50% +'; a
    range read at its floor), not the row's first, Stage 1's, whatever the
    stage."""
    today = date.today().isoformat()
    r = FeedReading("bpgcd_drought_v1", False, url, today)
    m = re.search(r"Drought\s+Update\s*(\d{8})\s*.{0,40}?Drought\s+Stage\s*([0-4])", text, re.I)
    releases = set(re.findall(r"Press\s+Release\s+Drought\s+Stage\s*([0-4])", text, re.I))
    handouts = re.findall(r"DROUGHT\s+STAGE\s*([0-4])\s*-\s*Handout\s*(\d{8})", text, re.I)
    if m:
        upd, stage = m.group(1), m.group(2)
        base, how = 0.85, f"dated district press release ({upd[:4]}-{upd[4:6]}-{upd[6:]})"
        r.evidence = re.sub(r"\s+", " ", m.group(0)).strip()
    elif len(releases) == 1 and handouts and {s for s, _ in handouts} == releases:
        stage = next(iter(releases))
        upd = max(d for _, d in handouts)
        base = 0.7
        how = (f"the district's press release and handout for the stage, the handout dated "
               f"{upd[:4]}-{upd[4:6]}-{upd[6:]} (the titles of documents on /drought)")
        r.evidence = f"'Press Release Drought Stage {stage}', 'DROUGHT STAGE {stage}-Handout {upd}'"
    else:
        m2 = re.search(r"(?:currently|now|declared|remains?)\s+in\s+Drought\s+Stage\s*([0-4])", text, re.I)
        if not m2:
            r.note = "no dated Drought Update line, stage documents or current-stage sentence on /drought"
            return r
        stage, upd = m2.group(1), None
        base, how = 0.7, "current-stage sentence without a date"
        r.evidence = re.sub(r"\s+", " ", m2.group(0)).strip()
    declared = date(int(upd[:4]), int(upd[4:6]), int(upd[6:])) if upd else None
    r.declared_on = declared.isoformat() if declared else None
    r.confidence = age_confidence(base, declared)
    r.note = how
    label = {"1": "Stage 1 (Mild Drought)", "2": "Stage 2 (Moderate Drought)",
             "3": "Stage 3 (Severe Drought)", "4": "Stage 4 (Critical Drought)"}.get(stage)
    r.ok = True
    r.current_stage = label or f"Drought Stage {stage}"
    r.new_permit_moratorium = bool(
        re.search(r"no new (well )?permits|not .{0,25}accept.{0,30}permit|moratorium", text, re.I))
    goals = list(re.finditer(r"(\d{1,3})(?:\s*[-–]\s*\d{1,3})?\s*%\s*(?:\+\s*)?reduction in groundwater use",
                             text, re.I))
    if len(goals) == 4 and stage in ("1", "2", "3", "4"):
        g = goals[int(stage) - 1]
        r.curtailment_pct = {"district_goal": int(g.group(1))}
        r.evidence += f"; the stage's goal: '{' '.join(g.group(0).split())}'"
    return r


# HCUWCD numbers its stages 1-5 and names them; the name is what a buyer reads
# and the number is what sorts, so the reading carries both.
_HCUWCD_NAMES = {"1": "No Drought", "2": "Moderate", "3": "Severe",
                 "4": "Critical", "5": "Exceptional"}


def parse_hcuwcd(text: str, url: str) -> FeedReading:
    """Hill Country UWCD (Gillespie) — the district's Public Notices banner.

    Gillespie had NO stage at all: the district's old domain (hillcountryuwcd.org)
    is NXDOMAIN, so the feed had been "no parser registered" and every Gillespie
    parcel took the unpolled-district confidence cut.

    Two things this parser is careful about, both learned from the page itself:

    * The declaration is dated at a BOARD MEETING, and that meeting can be years
      back — a stage stays in force until changed, so the notice is still the
      district's current position, but age_confidence discounts it and the
      evidence names the date so nobody reads it as this week's news.
    * The curtailment here is RECOMMENDED, not ordered ("The District recommends
      a 20% reduction... encourages all permit holders... to comply"). Recording
      it as a mandated cut would overstate what the district has actually done,
      so it is labelled voluntary and kept out of the mandatory key the EAA and
      HTGCD parsers write.
    """
    today = date.today().isoformat()
    r = FeedReading("hcuwcd_drought_v1", False, url, today)
    m = re.search(r"Stage\s+([1-5])\s+Drought\s*[-–—]?\s*([A-Z][a-z]+)?", text)
    if not m:
        r.note = "no Stage N Drought declaration on the notices page"
        return r
    num = m.group(1)
    name = (m.group(2) or _HCUWCD_NAMES.get(num) or "").strip()
    declared = _declared_on(text)
    r.ok = True
    r.current_stage = f"Stage {num} Drought" + (f" - {name}" if name else "")
    # No moratorium language anywhere on this district's notice; say False only
    # because the notice is a full statement of the district's position, not
    # because the word is absent.
    r.new_permit_moratorium = bool(
        re.search(r"no new (well )?permits|not .{0,25}accept.{0,30}permit|moratorium",
                  text, re.I))
    vol = re.search(r"recommends?\s+an?\s+(\d{1,3})\s*%\s*reduction", text, re.I)
    if vol:
        r.curtailment_pct = {"voluntary_daily_demand": int(vol.group(1))}
    r.declared_on = declared.isoformat() if declared else None
    r.confidence = age_confidence(0.8, declared)
    r.evidence = (f"public notice '{r.current_stage}'"
                  + (f", declared {declared.isoformat()}" if declared else "")
                  + (f"; {vol.group(1)}% reduction RECOMMENDED, not ordered" if vol else ""))
    r.note = "district public-notices banner"
    return r


def parse_hgcd(text: str, url: str) -> FeedReading:
    """Headwaters GCD (Kerr) — the homepage's Special Announcement.

    Until 2026-11-15 Kerr's feed carried a url and no parser, so every Kerr
    parcel on a well was scored as one whose district was never read. The
    homepage says it in one sentence and two headings: 'Kerr County is
    Currently in Stage 3 Drought Conditions', 'STAGE 3 Goal: 30% reduction in
    water use' and 'Required Practices for Stage 3 Drought'. Three things this
    reads carefully:

    * The stage is the sentence's, and the goal is kept only where its heading
      names the same stage. A goal that names another stage is not this
      stage's goal, and is left out with a note.
    * The goal is a reduction the district requires ('Required Practices for
      Stage N'), so it is keyed `district_goal` (a required cut, as
      Blanco-Pedernales' stage goal is), not `voluntary_*`. Where the page also
      says that exempt wells are held to no percentage, the evidence says so:
      the cut then binds a permitted well, not a household well.
    * The sentence carries no date. An undated current-stage sentence is read
      at 0.7, Blanco-Pedernales' rule for one, and age_confidence leaves it
      alone (no date is not evidence of age). The district's drought page
      links the release of its downgrade to this stage, and the county record
      says when that release was dated.

    The page says nothing of permits, so the reading claims no moratorium and
    no absence of one (None, not False)."""
    today = date.today().isoformat()
    r = FeedReading("hgcd_drought_v1", False, url, today)
    found = set(re.findall(r"Currently\s+in\s+Stage\s*([1-4])\s+Drought\s+Conditions", text, re.I))
    if len(found) != 1:
        r.note = ("no 'Currently in Stage N Drought Conditions' sentence on the homepage" if not found
                  else f"the homepage's sentences name {len(found)} stages ({', '.join(sorted(found))}); none is read")
        return r
    stage = found.pop()
    r.ok = True
    r.current_stage = f"Stage {stage} Drought"
    r.new_permit_moratorium = True if re.search(
        r"no new (well )?permits|not .{0,25}accept.{0,30}permit|moratorium", text, re.I) else None
    r.confidence = age_confidence(0.7, None)
    r.evidence = f"'Currently in Stage {stage} Drought Conditions'"
    goals = {(g.group(1), int(g.group(2))) for g in re.finditer(
        r"STAGE\s*([1-4])\s+Goal:\s*(\d{1,3})\s*%\s*reduction\s+in\s+water\s+use", text, re.I)}
    required = re.search(rf"Required\s+Practices\s+for\s+Stage\s*{stage}\s+Drought", text, re.I)
    own = sorted(p for s, p in goals if s == stage)
    if len(own) == 1 and required:
        r.curtailment_pct = {"district_goal": own[0]}
        r.evidence += (f"; 'STAGE {stage} Goal: {own[0]}% reduction in water use', "
                       f"'Required Practices for Stage {stage}'")
        if re.search(r"Exempt\s+Well\s+Owners\s+are\s+not\s+restricted\s+in\s+terms\s+of\s+percentage", text, re.I):
            r.evidence += "; exempt wells held to no percentage (the page's words), so the cut binds a permitted well"
        r.note = "the homepage's Special Announcement (undated)"
    elif goals:
        r.note = (f"the homepage's Special Announcement (undated); its goal heading names "
                  f"{', '.join(f'Stage {s} at {p}%' for s, p in sorted(goals))}"
                  + ("" if required else ", without the stage's required practices") + ", so no cut is read")
    else:
        r.note = "the homepage's Special Announcement (undated); no goal heading for the stage, so no cut is read"
    return r


def parse_recrd(text: str, url: str) -> FeedReading:
    """Real-Edwards C&RD (Real and Edwards) — the stage in the site's header.

    Every page of recrd.org heads itself 'Current Drought Stage: Stage N'. The
    rules store calls the September reading of that header what it is, the
    district's posted status on one day and neither a rule nor a permanent
    condition, so it belongs here, read each poll. A heading on the district's
    site, undated, is read at 0.7, as Cow Creek's is. The header names no
    reduction and nothing of permits, so the reading claims no cut and no
    moratorium either way. A page whose header names two stages is read as
    none."""
    today = date.today().isoformat()
    r = FeedReading("recrd_drought_v1", False, url, today)
    found = set(re.findall(r"Current\s+Drought\s+Stage:\s*Stage\s*([0-9])\b", text, re.I))
    if len(found) != 1:
        r.note = ("no 'Current Drought Stage: Stage N' header on the page" if not found
                  else f"the page's headers name {len(found)} stages ({', '.join(sorted(found))}); none is read")
        return r
    stage = found.pop()
    r.ok = True
    r.current_stage = f"Drought Stage {stage}"
    r.new_permit_moratorium = True if re.search(
        r"no new (well )?permits|not .{0,25}accept.{0,30}permit|moratorium", text, re.I) else None
    r.confidence = age_confidence(0.7, None)
    r.evidence = f"'Current Drought Stage: Stage {stage}'"
    r.note = "the stage in the district site's header (undated)"
    return r


_CUWCD_AQUIFERS = (("edwards_bfz", "Edwards BFZ Aquifer"), ("trinity", "Trinity Aquifer"))


def parse_cuwcd(text: str, url: str) -> FeedReading:
    """Clearwater UWCD (Bell) — the homepage's Current Drought Status panel.

    Until 2026-11-15 Bell's record named no district, so a Bell parcel took the
    District from TCEQ's layer as one whose stage was never read. The panel
    states each aquifer's status in its own words, 'Edwards BFZ Aquifer: NO
    DROUGHT' and 'Trinity Aquifer: No Drought', each over the District's table
    of its stages ('Stage 1: Awareness Recommend 10% Usage Reduction' to
    'Stage 4: Critical Recommend 40% Usage Reduction') and the date its figures
    are 'As of'. Three things this reads carefully:

    * The table names every stage, so only the words after an aquifer's own
      label are its status, and each of the two aquifers must state exactly
      one. A panel missing either is read as none: a Bell parcel draws on both.
    * A stage's cut is the one the table prints beside it, and the status must
      name the stage as the table does. The District recommends the cut, so it
      is keyed `voluntary_*`; a table that said it requires one is keyed as
      required.
    * The figures are dated ('As of 11/6/2026'). The earliest date is the
      reading's, aged by age_confidence from 0.9, the poller's rate for a
      status panel (the EAA's widget).

    Only the panel is read. It says nothing of permits, so the reading claims
    no moratorium and no absence of one (None, not False), whatever else the
    homepage says."""
    today = date.today().isoformat()
    r = FeedReading("cuwcd_drought_v1", False, url, today)
    i = text.find("Current Drought Status")
    if i < 0:
        r.note = "no Current Drought Status panel on the District's homepage"
        return r
    end = text.find("Bell County Drought Status", i)
    panel = text[i:end] if end > i else text[i:i + 4000]
    table: dict[str, set[tuple[str, str, int]]] = {}
    for m in re.finditer(r"Stage\s*([1-4])\s*:\s*([A-Za-z]+)\s+(Recommend|Require)s?\s+(\d{1,2})\s*%\s+Usage\s+"
                         r"Reduction", panel, re.I):
        table.setdefault(m.group(1), set()).add((m.group(2).title(), m.group(3).lower(), int(m.group(4))))
    if any(len(v) != 1 for v in table.values()):
        r.note = "the panel's stage tables give one stage two names or cuts; nothing is read"
        return r
    said: dict[str, tuple[int, str]] = {}
    words: dict[str, str] = {}
    for key, label in _CUWCD_AQUIFERS:
        found: set[tuple[int, str]] = set()
        for m in re.finditer(label.replace(" ", r"\s+") + r"\s*:\s*(?:No\s+Drought|Stage\s*([1-4])\s*:\s*([A-Za-z]+))",
                             panel, re.I):
            found.add((0, "") if m.group(1) is None else (int(m.group(1)), m.group(2).title()))
            words.setdefault(key, " ".join(m.group(0).split()))
        if len(found) != 1:
            r.note = (f"no '{label}:' status on the panel; nothing is read" if not found
                      else f"the panel gives the {label} {len(found)} statuses; nothing is read")
            return r
        said[key] = found.pop()
    parts: list[str] = []
    cut: dict[str, int] = {}
    for key, label in sorted(_CUWCD_AQUIFERS, key=lambda kl: -said[kl[0]][0]):
        n, name = said[key]
        if n == 0:
            continue
        own = next(iter(table.get(str(n)) or {("", "", 0)}))
        if own[0] != name:
            r.note = f"the {label}'s status names Stage {n}: {name}, which the panel's table does not; nothing is read"
            return r
        parts.append(f"Stage {n}: {name} ({label})")
        cut[("voluntary_" if own[1] == "recommend" else "") + key] = own[2]
    calm = [label for key, label in _CUWCD_AQUIFERS if said[key][0] == 0]
    if not parts:
        r.current_stage = "No Drought (Edwards BFZ and Trinity aquifers)"
    else:
        r.current_stage = "; ".join(parts + [f"No Drought ({label})" for label in calm])
    r.curtailment_pct = cut or None
    dates: list[date] = []
    for m in re.finditer(r"As\s+of\s+(\d{1,2})/(\d{1,2})/(\d{4})", panel):
        try:
            dates.append(date(int(m.group(3)), int(m.group(1)), int(m.group(2))))
        except ValueError:
            pass
    declared = min(dates) if dates else None
    r.declared_on = declared.isoformat() if declared else None
    r.ok = True
    r.new_permit_moratorium = True if re.search(
        r"no new (well )?permits|not .{0,25}accept.{0,30}permit|moratorium", panel, re.I) else None
    r.confidence = age_confidence(0.9, declared)
    r.evidence = "; ".join(f"'{words[key]}'" for key, _ in _CUWCD_AQUIFERS)
    if declared:
        r.evidence += f", as of {declared.month}/{declared.day}/{declared.year}"
    r.note = "the homepage's Current Drought Status panel" + ("" if declared else " (undated)")
    return r


PARSERS = {"eaa_cpm_v1": parse_eaa, "eaa_uvalde_v1": parse_eaa_uvalde, "htgcd_drought_v1": parse_htgcd,
           "tgrgcd_drought_v1": parse_tgrgcd,
           "hcuwcd_drought_v1": parse_hcuwcd,
           "bseacd_drought_v1": parse_bseacd, "ctgcd_drought_v1": parse_ctgcd,
           "cowcreek_drought_v1": parse_cowcreek, "bpgcd_drought_v1": parse_bpgcd,
           "hgcd_drought_v1": parse_hgcd, "recrd_drought_v1": parse_recrd, "cuwcd_drought_v1": parse_cuwcd}

# Some feeds live on a specific page, not the district's spec `url` homepage (where
# the stage is only revealed by client-side JS). Override the fetch URL by parser.
PARSER_URLS = {"bseacd_drought_v1": "https://bseacd.org/drought-status/",
               # hillcountryuwcd.org is NXDOMAIN; the district is at hcuwcd.org
               # and states its stage in the homepage public-notices banner
               "hcuwcd_drought_v1": "https://hcuwcd.org/",
               # the BPGCD homepage only links the stage; the /drought page states it
               "bpgcd_drought_v1": "https://www.blancogroundwatertx.gov/drought"}


# ------------------------------------------------------------------ spec io ----

def feeds_in_spec(spec: dict):
    """Yield (district_dict, live_feed_dict) for every district carrying a feed."""
    for c in spec.get("counties", []):
        for g in c.get("groundwater_districts", []) or []:
            lf = g.get("live_feed")
            if isinstance(lf, dict) and lf.get("parser_id"):
                yield c["name"], g["district_name"], lf


def refused_sources(state: dict | None) -> dict[str, dict]:
    """The sources a state records as refused, by parser_id: their refusal."""
    return {pid: rd["refused"] for pid, rd in ((state or {}).get("readings") or {}).items()
            if isinstance(rd, dict) and isinstance(rd.get("refused"), dict)}


def poll_spec(spec: dict, prior: dict | None = None, only: set[str] | None = None,
              again: bool = False, net: Net | None = None) -> dict[str, FeedReading]:
    """Poll each DISTINCT (parser_id,url) once; key readings by parser_id.

    Under THE NETWORK RULE. `prior` is the state the last poll wrote: a source
    it records as refused is not asked unless `again`, and is left out of the
    result, as is every feed `only` (where given) does not name, so that
    write_state keeps their records as they were."""
    held = refused_sources(prior)
    seen: dict[tuple, FeedReading] = {}
    for _, _, lf in feeds_in_spec(spec):
        pid = lf["parser_id"]
        url = PARSER_URLS.get(pid) or lf.get("url", "")
        key = (pid, url)
        if key in seen or (only is not None and pid not in only) or (pid in held and not again):
            continue
        parser = PARSERS.get(pid)
        if not parser:
            seen[key] = FeedReading(pid, False, url, date.today().isoformat(),
                                    note="no parser registered")
            continue
        if url:
            net = net or Net()
            text, fnote, refused = fetch_text(url, net)
        else:
            text, fnote, refused = None, "no url", None
        if text is None:
            seen[key] = FeedReading(pid, False, url, date.today().isoformat(),
                                    note=f"fetch blocked ({fnote}) — keeping verified spec value",
                                    refused={"on": date.today().isoformat(), "answer": refused} if refused else None)
        else:
            rd = parser(text, url)
            rd.note = f"{rd.note} [{fnote}]"
            seen[key] = rd
    return {rd.parser_id: rd for rd in seen.values()}


def write_state(readings: dict[str, FeedReading], path: str = STATE_PATH,
                keep=(), robots: dict | None = None) -> None:
    """Persist EVERY reading, including the failures.

    This used to filter on `rd.ok`, which threw away the one record that says a
    source has stopped answering. poll_spec already builds a proper failure
    reading -- "fetch blocked (HTTP 202, 190 bytes (challenge/stub?))" -- and it
    was constructed and then dropped on write, so a district behind a bot
    challenge simply vanished from the file. An absent parser_id is
    indistinguishable from one that was never configured, and that is exactly
    how htgcd_drought_v1 (Hays Trinity) went unnoticed while the moratorium it
    should have been refreshing -- the fact gating 115,534 parcels -- sat frozen
    at a hand-entered value for four weeks.

    Writing failures is safe because apply_overlay independently skips any
    reading without ok=True, so a stored failure can never reach a score. It is
    a record that the source was tried and did not answer, which is a different
    statement from silence.

    But a failure must not DELETE the last good reading either, which is what
    replacing the whole map did. Cow Creek answered "Drought Stage 2" one
    morning and 403'd that afternoon; the good reading vanished and Kendall fell
    back to a hand-entered spec value with no record that a real one had existed
    hours earlier. A stage read three days ago is still a stage read three days
    ago. So a failed poll CARRIES FORWARD the prior good reading with its
    ORIGINAL as_of — never restamped, or it would be immortal — plus a note and
    `last_poll_failed` saying the refresh did not happen. It then ages out on
    its own through apply_overlay's freshness window instead of disappearing.
    A parser with no prior success keeps today's failure exactly as before.

    A refusal travels with the reading it leaves standing: the carried-forward
    reading takes the failure's `refused` (None where the failure was no
    refusal), so the next poll knows not to ask. And a poll that did not take a
    feed -- one `--only` left out, or a refused source not asked again -- leaves
    it out of `readings`; its record, where `keep` names it, is written as it
    was, so a partial poll never drops a reading it did not take. `robots` is
    what each site's robots.txt said at this poll, kept beside the readings
    with the day it was asked; a site this poll did not ask keeps its entry."""
    prior_state = load_state(path)
    prior_all = {pid: rd for pid, rd in (prior_state.get("readings") or {}).items()
                 if isinstance(rd, dict)}
    prior = {pid: rd for pid, rd in prior_all.items() if rd.get("ok")}
    new = {}
    for pid, rd in readings.items():
        d = asdict(rd)
        if not d.get("ok") and pid in prior:
            kept = dict(prior[pid])
            kept["last_poll_failed"] = (f"{date.today().isoformat()}: "
                                        f"{d.get('note') or 'poll failed'}")
            kept["note"] = (f"{kept.get('note', '')} "
                            f"[NOT REFRESHED — reading still as of "
                            f"{kept.get('as_of')}]").strip()
            kept["refused"] = d.get("refused")
            new[pid] = kept
        else:
            new[pid] = d
    keep = set(keep)
    out = {pid: new[pid] if pid in new else prior_all[pid]
           for pid in dict.fromkeys([*prior_all, *new]) if pid in new or pid in keep}
    payload: dict[str, Any] = {"generated": datetime.now().isoformat(timespec="seconds"),
                               "readings": out}
    said = dict(prior_state.get("robots") or {})
    said.update({o: {**r, "asked_on": date.today().isoformat()} for o, r in (robots or {}).items()})
    if said:
        payload["robots"] = said
    with open(path, "w") as fh:
        json.dump(payload, fh, indent=2)


def load_state(path: str = STATE_PATH) -> dict:
    """The overlay state, or an empty one. NEVER raises.

    It used to catch only FileNotFoundError, so a truncated or zero-byte
    feed_state.json — a poll killed mid-write, a fresh temp file — raised
    JSONDecodeError out of every caller. Scoring must degrade to "no live
    readings", which is a state the whole module already handles, rather than
    stop because a cache file is malformed.
    """
    try:
        with open(path) as fh:
            state = json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {"readings": {}}
    return state if isinstance(state, dict) else {"readings": {}}


def load_live(path: str = "county_rules.yaml", quiet: bool = False) -> dict:
    """Load the spec WITH live drought/CPM readings merged in.

    Every scoring path should use this rather than landspec.load. Until it
    existed, apply_overlay was called only by build_scorecards.py, score_parcel.py
    and this module's own CLI -- never by score_to_db, export_scored or
    contact_sheet. The three paths that score parcels at volume read the raw
    spec, where every drought stage is null, so the live feed system had never
    reached a scored parcel: not the Central Texas GCD parser, and not the EAA,
    Hays Trinity and Barton Springs parsers that had been live for months.

    Applying it moves 7 of 8 corridor counties, and not all upward -- Travis
    falls 50 -> 40 because its polled district is worse than the unpolled
    default assumed. That is the point: the default is a guess, the feed is a
    reading.

    Falls back to the raw spec when no state file exists or every reading is
    stale, which is correct (never score on a stale drought stage) but must be
    visible, hence the note."""
    from landspec import load as _load
    spec = _load(path)
    try:
        n = apply_overlay(spec, load_state())
    except Exception as e:
        if not quiet:
            print(f"  live feeds unavailable ({e}); scoring on the raw spec", file=sys.stderr)
        return spec
    if not quiet:
        print(f"  live drought overlay: {n} district feed(s) applied"
              if n else "  live drought overlay: no fresh readings — "
                        "run `python3 landfeeds.py --write` to refresh",
              file=sys.stderr)
    return spec


def apply_overlay(spec: dict, state: dict | None = None, max_age_days: int = 14) -> int:
    """Merge fresh live readings onto the in-memory spec. Returns districts touched.
    Never writes a stale reading; never clears an existing value."""
    state = state or load_state()
    updated = 0
    for _, _, lf in feeds_in_spec(spec):
        rd = state.get("readings", {}).get(lf["parser_id"])
        if not rd or not rd.get("ok"):
            continue
        try:
            age = (date.today() - date.fromisoformat(rd["as_of"])).days
        except Exception:
            age = 0
        if age > max_age_days:
            continue
        # Carry the PARSER's confidence onto the spec. Without it every reading
        # looked equally solid: a stage lifted from an undated announcement
        # (ctgcd, 0.7) landed with the same authority as the EAA's live
        # current-reduction widget (0.9), and score_water then emitted
        # confidence 1.00 for both. How well a source is read is part of what
        # the reading says, so it travels with it.
        # kind travels with the reading: this is a CONDITION, not a rule, so
        # when it later ages out it starves the moratorium gate rather than
        # declaring the county's ordinance unknown. Its TTL is the window a reading is applied in, so no reading
        # applied here is past its TTL: it was 7 days against a window of 14, and from a reading's eighth day the
        # moratorium gate went unknown on a reading the overlay still applied.
        prov = {"status": "VERIFIED", "severity": "BLOCKING",
                "kind": "live_condition",
                "source_type": "primary_agency", "source_url": rd["source_url"],
                "as_of": rd["as_of"], "ttl_days": max_age_days,
                "feed_confidence": rd.get("confidence"),
                "note": f"live overlay ({rd['parser_id']}): {rd.get('evidence','')}"}
        if rd.get("current_stage") is not None:
            lf["current_stage"] = {"value": rd["current_stage"], "provenance": prov}
        if rd.get("new_permit_moratorium") is not None:
            lf["new_permit_moratorium"] = {"value": rd["new_permit_moratorium"], "provenance": prov}
        if rd.get("curtailment_pct"):
            lf["curtailment_pct"] = {"value": rd["curtailment_pct"], "provenance": prov}
        updated += 1
    return updated


# --------------------------------------------------------------------- cli ----

def main() -> None:
    import yaml
    args = sys.argv[1:]
    only = None
    for i, a in enumerate(args):
        if a.startswith("--only="):
            only = {p for p in a.split("=", 1)[1].split(",") if p}
        elif a == "--only" and i + 1 < len(args):
            only = {p for p in args[i + 1].split(",") if p}
    again = "--again" in args
    if "--write" in args:
        _refusalrecord().keep()        # a poll that writes its state puts on the crawlers' record what it was refused
    spec = yaml.safe_load(open("county_rules.yaml"))
    declared = {lf["parser_id"] for _, _, lf in feeds_in_spec(spec)}
    if only is not None and not only <= declared:
        raise SystemExit(f"--only names no feed in the spec: {', '.join(sorted(only - declared))}")
    prior = load_state()
    net = Net()
    readings = poll_spec(spec, prior, only, again, net)
    print("=" * 68)
    print("LIVE FEED POLL")
    print("=" * 68)
    for pid, rd in readings.items():
        mark = "OK " if rd.ok else "-- "
        print(f"[{mark}] {pid}")
        print(f"       {rd.source_url}")
        if rd.ok:
            print(f"       stage={rd.current_stage!r}  moratorium={rd.new_permit_moratorium}"
                  f"  curtail={rd.curtailment_pct}  conf={rd.confidence}")
            print(f"       evidence: {rd.evidence}")
        print(f"       note: {rd.note}")
        if rd.refused:
            print(f"       refused: {rd.refused['answer']} -- not asked again until --again")
    for pid, ref in sorted(refused_sources(prior).items()):
        if pid not in readings and (only is None or pid in only):
            print(f"[-- ] {pid}")
            print(f"       not asked: the source refused on {ref.get('on')} ({ref.get('answer')}); --again asks it")
    n_ok = sum(r.ok for r in readings.values())
    print("-" * 68)
    print(f"{n_ok}/{len(readings)} feeds live.")
    if "--write" in args:
        write_state(readings, keep=declared, robots=net.robots.record())
        touched = apply_overlay(spec, load_state())
        print(f"wrote {STATE_PATH}; overlay would refresh {touched} district feed(s).")


if __name__ == "__main__":
    main()
