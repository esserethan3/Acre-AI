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

    python3 landfeeds.py            # poll and show readings
    python3 landfeeds.py --write    # also write feed_state.json overlay
"""

from __future__ import annotations
import re, html, json, os, ssl, sys
from dataclasses import dataclass, asdict
from datetime import date, datetime
from urllib.request import build_opener, ProxyHandler, HTTPSHandler, Request
from urllib.error import URLError, HTTPError
from urllib.request import getproxies

# Anchored to this module, NOT to the working directory. As a bare relative
# path it resolved against cwd, so anything run from platform/ — which is every
# ETL entry point, per their own documented usage — looked for
# platform/feed_state.json, found nothing, and silently scored on the raw spec.
# The overlay reported "0 feeds applied" and nobody was any the wiser.
STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "feed_state.json")
_CA = "/root/.ccr/ca-bundle.crt"


# ------------------------------------------------------------------ fetch ----

def fetch_text(url: str, timeout: int = 40) -> tuple[str | None, str]:
    """Return (plaintext, note). plaintext is None on any failure — the caller
    must treat None as UNKNOWN, never as an empty/absent stage."""
    try:
        ctx = ssl.create_default_context(cafile=_CA)
    except Exception:
        ctx = ssl.create_default_context()
    opener = build_opener(ProxyHandler(getproxies()), HTTPSHandler(context=ctx))
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (landfeeds)"})
    try:
        with opener.open(req, timeout=timeout) as r:
            code = r.getcode()
            raw = r.read()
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
            body = raw.decode("utf-8", "replace")
    except HTTPError as e:
        return None, f"HTTP {e.code}"
    except (URLError, TimeoutError, OSError) as e:
        return None, f"fetch failed: {e}"
    if code != 200 or len(body) < 2000:
        return None, f"HTTP {code}, {len(body)} bytes (challenge/stub?)"
    text = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)))
    return text, f"HTTP {code}, {len(body)} bytes"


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
    """Blanco-Pedernales GCD. The /drought page carries a DATED press-release
    line — 'PRESS RELEASE - Drought Update 20260416 Drought Stage 2' — which is
    better sourcing than most districts manage. The page ALSO carries the full
    four-stage definitions table ('Stage 1 Stage 2 Stage 3 Stage 4 Mild
    Moderate Severe Critical'), so the regex anchors on the Drought Update line
    rather than the first 'Stage N' on the page, which would read the TABLE."""
    today = date.today().isoformat()
    r = FeedReading("bpgcd_drought_v1", False, url, today)
    m = re.search(r"Drought\s+Update\s*(\d{8})\s*.{0,40}?Drought\s+Stage\s*([0-4])", text, re.I)
    if not m:
        m2 = re.search(r"(?:currently|now|declared|remains?)\s+in\s+Drought\s+Stage\s*([0-4])", text, re.I)
        if not m2:
            r.note = "no dated Drought Update line or current-stage sentence on /drought"
            return r
        stage, upd = m2.group(1), None
        r.confidence = 0.7
        r.evidence = re.sub(r"\s+", " ", m2.group(0)).strip()
        r.note = "current-stage sentence without a date"
    else:
        upd, stage = m.group(1), m.group(2)
        r.confidence = 0.85
        r.evidence = re.sub(r"\s+", " ", m.group(0)).strip()
        r.note = f"dated district press release ({upd[:4]}-{upd[4:6]}-{upd[6:]})"
        r.as_of = f"{upd[:4]}-{upd[4:6]}-{upd[6:]}"   # the release date, not the poll date
    label = {"1": "Stage 1 (Mild Drought)", "2": "Stage 2 (Moderate Drought)",
             "3": "Stage 3 (Severe Drought)", "4": "Stage 4 (Critical Drought)"}.get(stage)
    r.ok = True
    r.current_stage = label or f"Drought Stage {stage}"
    r.new_permit_moratorium = bool(
        re.search(r"no new (well )?permits|not .{0,25}accept.{0,30}permit|moratorium", text, re.I))
    mc = re.search(r"(\d{1,3})\s*%\s*(?:\+\s*)?reduction in groundwater use", text, re.I)
    if mc:
        r.curtailment_pct = {"district_goal": int(mc.group(1))}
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


PARSERS = {"eaa_cpm_v1": parse_eaa, "htgcd_drought_v1": parse_htgcd,
           "hcuwcd_drought_v1": parse_hcuwcd,
           "bseacd_drought_v1": parse_bseacd, "ctgcd_drought_v1": parse_ctgcd,
           "cowcreek_drought_v1": parse_cowcreek, "bpgcd_drought_v1": parse_bpgcd}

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


def poll_spec(spec: dict) -> dict[str, FeedReading]:
    """Poll each DISTINCT (parser_id,url) once; key readings by parser_id."""
    seen: dict[tuple, FeedReading] = {}
    for _, _, lf in feeds_in_spec(spec):
        pid = lf["parser_id"]
        url = PARSER_URLS.get(pid) or lf.get("url", "")
        key = (pid, url)
        if key in seen:
            continue
        parser = PARSERS.get(pid)
        if not parser:
            seen[key] = FeedReading(pid, False, url, date.today().isoformat(),
                                    note="no parser registered")
            continue
        text, fnote = fetch_text(url) if url else (None, "no url")
        if text is None:
            seen[key] = FeedReading(pid, False, url, date.today().isoformat(),
                                    note=f"fetch blocked ({fnote}) — keeping verified spec value")
        else:
            rd = parser(text, url)
            rd.note = f"{rd.note} [{fnote}]"
            seen[key] = rd
    return {rd.parser_id: rd for rd in seen.values()}


def write_state(readings: dict[str, FeedReading], path: str = STATE_PATH) -> None:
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
    A parser with no prior success keeps today's failure exactly as before."""
    prior = {pid: rd for pid, rd in load_state(path).get("readings", {}).items()
             if isinstance(rd, dict) and rd.get("ok")}
    out = {}
    for pid, rd in readings.items():
        d = asdict(rd)
        if not d.get("ok") and pid in prior:
            keep = dict(prior[pid])
            keep["last_poll_failed"] = (f"{date.today().isoformat()}: "
                                        f"{d.get('note') or 'poll failed'}")
            keep["note"] = (f"{keep.get('note', '')} "
                            f"[NOT REFRESHED — reading still as of "
                            f"{keep.get('as_of')}]").strip()
            out[pid] = keep
        else:
            out[pid] = d
    payload = {"generated": datetime.now().isoformat(timespec="seconds"),
               "readings": out}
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
        # declaring the county's ordinance unknown.
        prov = {"status": "VERIFIED", "severity": "BLOCKING",
                "kind": "live_condition",
                "source_type": "primary_agency", "source_url": rd["source_url"],
                "as_of": rd["as_of"], "ttl_days": 7,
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
    spec = yaml.safe_load(open("county_rules.yaml"))
    readings = poll_spec(spec)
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
    n_ok = sum(r.ok for r in readings.values())
    print("-" * 68)
    print(f"{n_ok}/{len(readings)} feeds live.")
    if "--write" in sys.argv:
        write_state(readings)
        touched = apply_overlay(spec, load_state())
        print(f"wrote {STATE_PATH}; overlay would refresh {touched} district feed(s).")


if __name__ == "__main__":
    main()
