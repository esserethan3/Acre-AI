#!/usr/bin/env python3
"""
discover — turn 254 counties into a ranked queue of LEADS, not 254 browsing
sessions.

THIS MODULE NEVER DECIDES ANYTHING ABOUT DELINQUENCY. It answers one question
per county — "is there something here worth a person's attention, and what
software is behind it" — and hands back a classification and a list of
candidate files. Whether a file actually contains the delinquent population,
and what its columns mean, stays a human reading of the county's own words.
That separation is the point: a crawler that guessed would reintroduce exactly
the inference this whole layer exists to refuse.

WHAT IT WILL NOT DO
  - It does not bypass anything. A 403 from an edge is recorded as BLOCKED and
    the host is dropped; there is no retry with a different user agent, no
    proxy, no session juggling. The same rule applies to a CAPTCHA or a login.
  - It does not crawl. It fetches a county's tax-office entry points and the
    links on them that look like data, two levels at most, with a hard page
    budget and a per-host delay.
  - It does not download the candidate files. It records their URLs, and where
    the server will say so cheaply, their size and content type, from a HEAD.

THE CLASSES, worst news first:
  NO_SIGNAL       reachable, nothing resembling tax data
  BLOCKED         the site refuses this environment; nothing is known
  SALE_ONLY       tax sale / struck-off / sheriff sale material only. This is
                  the tail of delinquency — a parcel can be delinquent for
                  years without reaching a sale — so it is NOT coverage, and
                  it gets its own class rather than being counted as a find.
  PORTAL_ONLY     an account-search portal, no bulk route seen
  DISCOVERY_MED   a data-ish page or a file whose name does not say delinquent
  DISCOVERY_HIGH  a downloadable file whose own name or link text says
                  delinquent / current-and-prior / tax roll data
"""
from __future__ import annotations
import heapq, html, json, os, re, ssl, sys, threading, time
import urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))
LEADS = os.path.join(ROOT, "data", "tax_delinquency", "discovery.json")
CA = "/root/.ccr/ca-bundle.crt"
UA = "acre-ai-tax-delinquency/1.0 (Texas parcel research; contact via repository)"
MIN_INTERVAL_S = 2.0
MAX_PAGES = 22                      # per county, hard
MAX_BYTES = 3_000_000
# Counties are probed CONCURRENTLY, because the two-second courtesy is owed to
# a HOST and every county is a different county's web server. Serially, 223
# counties is five and a half hours; six at a time it is under an hour, and no
# single server sees traffic any faster than before. The throttle is keyed by
# host and guarded by a lock, so two workers that do land on one host — a
# shared vendor portal, a county running its CAD on the same box — still queue.
WORKERS = 10
# TIMEOUTS ARE THE WHOLE COST OF A STATEWIDE SWEEP. Most county sites answer in
# under a second; the handful that are dead or unreachable answered nowhere and
# held a worker for 45 seconds each, which turned 223 counties into seven hours.
# A county web server that cannot respond in eighteen seconds is not a source we
# could depend on anyway, and the probe records the failure honestly either way.
# Requests are cheap and pages are what we are counting. Guessed entry paths
# mostly 404, and charging them against the page budget meant Ector spent all
# 22 on guesses and never followed a single real link off its home page — two
# "pages read" for a county with a full tax-office menu. So the two are now
# separate budgets.
MAX_REQUESTS = 32
_last: dict = {}
_last_lock = threading.Lock()

# Words that make a LINK worth following from a county or tax-office page.
#
# THE OFFICE ITSELF COMES FIRST. The original form of this pattern required the
# exact phrases "tax office" or "property tax", and so did not follow "Tax
# Assessor-Collector" — the single most important link on a Texas county home
# page, and the name the office actually goes by in statute. The cost was not
# subtle: Tyler County spent eight pages wandering its finance menu (Annual
# Financial Reports and Open Records Request BOTH matched) and reached zero
# pages about property tax, then landed in the review queue as "the tax
# office's own section was never reached". Thirty-six counties failed the same
# way. So "assessor", "collector" and a bare "tax" are first-class here.
#
# A bare "tax" also catches sales tax, hotel occupancy tax and motor-vehicle
# registration, which are not what we want. That is the right trade: following
# a wrong page costs one request against a bounded budget, and never reaching
# the tax office costs the county.
FOLLOW = re.compile(r"assessor|collector|\btaxe?s?\b|delinq|tax\s*roll|taxroll|tax\s*file|"
                    r"data\s*file|download|bulk|export|open\s*data|reports?\b|records|"
                    r"current\s*and\s*prior|weekly|monthly|tax\s*office|property\s*tax|"
                    r"tax\s*sale|struck.?off|statement", re.I)
# HOW GOOD A LINK IS, not just whether to follow it. A page budget means the
# probe reads a county's menu in SOME order, and the order was effectively
# random — links went to the front of the queue in page order, so the last
# link on the home page was read first and the crawl then burrowed depth-first
# into whatever that was. Hood County spent its budget on Open Records
# Requests and marriage licences and never opened its tax page.
#
# So a followed link is scored, and the best unread link is always next.
P_DATA = re.compile(r"delinq|tax\s*roll|taxroll|bulk|export|open\s*data|download|"
                    r"current\s*and\s*prior|prior\s*year|data\b", re.I)
P_OFFICE = re.compile(r"assessor|collector|tax\s*office|property\s*tax|\btaxe?s?\b", re.I)


def priority(label: str) -> int:
    """3 = might BE the data, 2 = the office that holds it, 1 = everything else
    the follow pattern admitted (reports, records, forms)."""
    if P_DATA.search(label):
        return 3
    if P_OFFICE.search(label):
        return 2
    return 1


# Words that make a FILE a strong lead rather than a weak one.
STRONG = re.compile(r"delinq|current.{0,4}(and|&).{0,4}prior|prior\s*year|tax\s*roll|taxroll|"
                    r"trw\b|wkldel|txtrwt", re.I)
# A tax-sale signal, and NOT a constable's office. Every Texas county has
# constables; three counties in the first ten classified as SALE_ONLY purely
# because their law-enforcement menu was reachable from the home page. A
# constable only counts when the words are actually about a sale.
SALE = re.compile(r"tax\s*sale|struck.?off|sheriff.{0,3}s?\s*sale|tax\s*foreclosure|"
                  r"constable[^|]{0,40}\bsale|trust\s*propert|govease|tax\s*resale", re.I)
FILE_EXT = re.compile(r"\.(zip|txt|csv|xlsx?|json|dat|tsv|gz|7z)(\?|$)", re.I)
ARCGIS = re.compile(r"/(rest|arcgis)/services/|/FeatureServer|/MapServer|arcgis\.com", re.I)
FTP = re.compile(r"\b(ftp|sftp)://", re.I)

# Vendor fingerprints live in ONE place — vendors.py — so the probe and the
# registry can never disagree about what "this county looks like ACT" means.
# A hit here is a HINT recorded for a person to confirm; vendors.py decides.
import vendors as _V
VENDOR_HINTS = tuple(sorted(_V.FINGERPRINTS.items()))


def _ctx():
    return ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)


def _throttle(host: str) -> None:
    while True:
        with _last_lock:
            wait = MIN_INTERVAL_S - (time.time() - _last.get(host, 0.0))
            if wait <= 0:
                _last[host] = time.time()
                return
        time.sleep(wait)


def get(u: str, timeout: int = 18) -> tuple:
    """(status, text, final_url). Status 0 means the request never landed."""
    host = urllib.parse.urlparse(u).netloc
    _throttle(host)
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
            ct = (r.headers.get("Content-Type") or "").lower()
            if "html" not in ct and "text" not in ct and "json" not in ct:
                return r.status, "", r.geturl()
            return r.status, r.read(MAX_BYTES).decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, "", u
    except Exception:                                        # noqa: BLE001
        return 0, "", u


def head(u: str, timeout: int = 12) -> dict:
    """Size and type WITHOUT downloading. A 900 MB delinquent roll should not
    be pulled by a discovery pass — the point here is to find it, not to eat
    the disk finding it."""
    host = urllib.parse.urlparse(u).netloc
    _throttle(host)
    req = urllib.request.Request(u, headers={"User-Agent": UA}, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
            return {"status": r.status, "bytes": int(r.headers.get("Content-Length") or 0),
                    "type": (r.headers.get("Content-Type") or "").split(";")[0],
                    "modified": r.headers.get("Last-Modified") or ""}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "bytes": 0, "type": "", "modified": ""}
    except Exception:                                        # noqa: BLE001
        return {"status": 0, "bytes": 0, "type": "", "modified": ""}


def links(page: str, base: str) -> list:
    out, seen = [], set()
    for m in re.finditer(r"""<a\b[^>]*href=["']([^"'#]+)["'][^>]*>(.*?)</a>""", page, re.S | re.I):
        href = urllib.parse.urljoin(base, m.group(1).strip())
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        if href.lower().startswith(("mailto:", "javascript:", "tel:")) or (href, text) in seen:
            continue
        seen.add((href, text))
        out.append({"url": href, "text": text[:120]})
    # A JS-rendered page hides its links, so anything file-shaped anywhere in
    # the source counts too: several county sites put the real download in a
    # script array and render it after load.
    for m in re.finditer(r"""["'](https?://[^"'\s]+?\.(?:zip|csv|txt|xlsx?|json|dat))["']""", page, re.I):
        if (m.group(1), "") not in seen:
            seen.add((m.group(1), ""))
            out.append({"url": m.group(1), "text": "(from page source, not a rendered link)"})
    return out


def vendor_hints(blob: str) -> list:
    return _V.fingerprint(blob)


def _entry_points(site: str) -> list:
    """A county's site plus the handful of paths these sites actually use.
    Guessed paths are cheap and a 404 costs one request; the alternative is a
    person clicking through a menu."""
    site = site.rstrip("/")
    return [site] + [site + p for p in (
        "/tax-office", "/taxoffice", "/departments/tax-office", "/tax-assessor-collector",
        "/tax-assessor", "/property-tax", "/property-taxes", "/property-tax-information",
        "/tax-office/property-tax", "/tax-office/reports", "/reports", "/reports-data",
        "/data", "/downloads", "/tax-rolls", "/tax-roll", "/delinquent-taxes",
        "/forms", "/open-records", "/public-information")]


def probe(county: str, site: str, *, max_pages: int = MAX_PAGES, also: list | None = None) -> dict:
    """One county. Returns a lead record; never raises.

    `also` is a list of extra starting points tried AFTER the collector's own
    site — the appraisal district, usually. A CAD publishes the appraisal roll
    and not the collector's delinquency, so a CAD hit is never a delinquency
    source; it is read because a small county's tax office often lives on the
    CAD's site, and because a county where BOTH are silent is a much stronger
    negative than one where only the collector was checked.
    """
    out = {"county": county, "site": site, "checked": date.today().isoformat(),
           "classification": "NO_SIGNAL", "pages_read": 0, "tax_pages": 0, "fetched": [], "blocked": [],
           "files": [], "arcgis": [], "arcgis_unrelated": [], "ftp": [], "portals": [],
           "sale_only": [], "vendor_hints": [], "notes": []}
    if not site:
        out["classification"] = "NO_SIGNAL"
        out["notes"].append("no collector website in the Comptroller directory")
        return out
    # TWO QUEUES. `guesses` are the paths we invented, tried in order and only
    # when nothing better is waiting. `found` is a heap of links the county
    # actually publishes, best first — see priority(). Both roots come first so
    # the collector's menu and the appraisal district's menu compete on merit
    # rather than on which list they happened to sit in.
    seen, found, seq = set(), [], 0
    guesses = [site] + [e for e in (also or []) if e]
    guesses += _entry_points(site)[1:]
    for extra in (also or []):
        if extra:
            guesses += _entry_points(extra)[1:6]
    # EVERY STARTING HOST IS "OURS", not just the collector's. The probe used a
    # single root host, so links found on the appraisal district's site — the
    # fallback that exists precisely because a small county's tax office often
    # lives there — were classed as external and never followed. The CAD could
    # therefore only ever contribute its home page.
    def _host(u):
        return urllib.parse.urlparse(u).netloc.lower().replace("www.", "")
    root_host = _host(site)
    own_hosts = {h for h in (_host(site), *(_host(e) for e in (also or []) if e)) if h}
    depth = {u: 0 for u in guesses}
    hints, found_files, sale_hits = set(), {}, []
    bodies = set()                      # content hashes, to catch soft 404s
    requests_left = MAX_REQUESTS
    while (found or guesses) and out["pages_read"] < max_pages and requests_left > 0:
        u = heapq.heappop(found)[2] if found else guesses.pop(0)
        if u in seen:
            continue
        seen.add(u)
        st, body, final = get(u)
        requests_left -= 1
        if st in (401, 403, 407, 429):
            out["blocked"].append({"url": u, "status": st})
            # An edge that refuses one path refuses them all; stop knocking.
            if st in (403, 401) and urllib.parse.urlparse(u).netloc.lower().endswith(root_host):
                out["notes"].append(f"{urllib.parse.urlparse(u).netloc} refuses this environment "
                                    f"(HTTP {st}); not bypassed, and no further paths tried on it")
                # Drop the rest of THAT host and carry on with any others —
                # abandoning the whole county because its collector's edge said
                # no loses the appraisal district we were about to try.
                def _elsewhere(q):
                    return not urllib.parse.urlparse(q).netloc.lower().endswith(root_host)
                guesses = [q for q in guesses if _elsewhere(q)]
                found = [e for e in found if _elsewhere(e[2])]
                heapq.heapify(found)
                if not guesses and not found:
                    break
            continue
        if st != 200 or not body:
            continue
        # A site that answers 200 to every guessed path (a single-page app, or
        # a CMS with a soft 404) reported 22 "pages read" for Brazos when it
        # had served one page twenty-two times. Identical content is one page.
        digest = hash(body[:20000])
        if digest in bodies:
            continue
        bodies.add(digest)
        out["pages_read"] += 1
        # Whether we reached anything actually about property tax, which is a
        # far better gate on "we searched this county" than a raw page count:
        # a collector home page plus an appraisal-district home page is two
        # pages and no search at all.
        if re.search(r"tax|assessor|collector|propert|delinq", final, re.I) or \
                re.search(r"delinquent|tax\s*roll|property\s*tax", body[:40000], re.I):
            out["tax_pages"] = out.get("tax_pages", 0) + 1
        # The list, not just the count. A status that rests on "we read the
        # collector's site and it had no data" is only checkable if it says
        # WHICH pages were read.
        out["fetched"].append(final)
        hints |= set(vendor_hints(body))
        for a in links(body, final):
            href, text, label = a["url"], a["text"], f"{a['url']} {a['text']}"
            if ARCGIS.search(href):
                # A county's GIS portal is not a tax dataset. Survey123 forms,
                # storm-response dashboards and "GIS Internal Maps" all matched
                # before this: an ArcGIS link counts only when it names the
                # subject we are here for.
                if re.search(r"tax|parcel|delinq|propert|apprais|account|roll", label, re.I):
                    out["arcgis"].append(a)
                else:
                    out.setdefault("arcgis_unrelated", []).append(a["url"][:160])
                continue
            if FTP.search(href):
                out["ftp"].append(a)
                continue
            if FILE_EXT.search(href):
                if SALE.search(label) and not STRONG.search(label):
                    sale_hits.append(a)
                else:
                    found_files[href] = a
                continue
            h = _host(href)
            if h and h not in own_hosts:
                if any(re.search(p, href, re.I) for k, p in VENDOR_HINTS if k != "custom_arcgis"):
                    out["portals"].append(a)
                    hints |= set(vendor_hints(href))
                continue
            if SALE.search(label) and not STRONG.search(label):
                sale_hits.append(a)
            if depth.get(u, 0) < 2 and FOLLOW.search(label) and href not in seen:
                depth[href] = depth.get(u, 0) + 1
                # A link the county actually publishes outranks every path we
                # invented, and among real links the tax office outranks the
                # county clerk. seq keeps equal-priority links in page order.
                seq += 1
                heapq.heappush(found, (-priority(label), seq, href))
    for href, a in list(found_files.items())[:40]:
        a = dict(a, **head(href))
        a["strong"] = bool(STRONG.search(f"{href} {a['text']}"))
        out["files"].append(a)
    out["sale_only"] = sale_hits[:12]
    out["vendor_hints"] = sorted(hints)
    out["classification"] = classify(out)
    return out


def _empty(county: str, note: str) -> dict:
    return {"county": county, "site": "", "checked": date.today().isoformat(),
            "classification": "NO_SIGNAL", "pages_read": 0, "tax_pages": 0, "fetched": [], "blocked": [],
            "files": [], "arcgis": [], "arcgis_unrelated": [], "ftp": [], "portals": [],
            "sale_only": [], "vendor_hints": [], "notes": [note]}


def probe_many(jobs, *, workers: int = WORKERS, on_done=None) -> dict:
    """Probe several counties at once. `jobs` is [(county, site, [fallbacks])].

    Results are handed to `on_done` AS THEY FINISH, so a sweep that is
    interrupted has already written everything it completed. Completion order
    is not submission order and nothing downstream may depend on it.
    """
    out = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(probe, c, s, also=a): c for c, s, a in jobs}
        for fut in as_completed(futures):
            county = futures[fut]
            try:
                rec = fut.result()
            except Exception as e:                            # noqa: BLE001
                # One county's exception must not end the sweep; it becomes a
                # recorded non-result that the classifier sends to review.
                rec = _empty(county, f"probe raised {type(e).__name__}: {e}")
            out[county] = rec
            if on_done:
                on_done(rec)
    return out


def classify(rec: dict) -> str:
    if rec["files"] and any(f.get("strong") and f.get("status") in (200, 0) for f in rec["files"]):
        return "DISCOVERY_HIGH"
    if rec["arcgis"] or rec["ftp"] or rec["files"]:
        return "DISCOVERY_MEDIUM"
    if rec["portals"]:
        return "PORTAL_ONLY"
    if rec["sale_only"]:
        return "SALE_ONLY"
    if rec["blocked"] and not rec["pages_read"]:
        return "BLOCKED"
    return "NO_SIGNAL"


ORDER = ("DISCOVERY_HIGH", "DISCOVERY_MEDIUM", "PORTAL_ONLY", "SALE_ONLY", "BLOCKED", "NO_SIGNAL")


def load(path: str = LEADS) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save(leads: dict, path: str = LEADS) -> None:
    """Write the leads file WITHOUT erasing anybody else's work.

    The sweep saves after every county so an interrupted run keeps what it
    found. That is right, but the naive form of it — dump this process's whole
    dictionary — makes the file a last-writer-wins snapshot, and two sweeps
    running at once silently delete each other's counties. That happened here:
    111 probed counties became 89 when the second process saved a dictionary
    it had loaded before the first one's counties existed.

    So the file on disk is the authority for counties this process has not
    probed, and this process is the authority for the ones it has. Re-read,
    union, write. A county probed twice takes the newer record.

    The rename is atomic and the temp name carries the pid, so two writers
    cannot land on one another's partial file either.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    merged = load(path)
    merged.update(leads)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, indent=1, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def summarise(rec: dict) -> str:
    bits = [f"{rec['classification']:<17} {rec['county']:<12} "
            f"pages={rec['pages_read']}/{rec.get('tax_pages', 0)}tax"]
    if rec["vendor_hints"]:
        bits.append("vendor=" + ",".join(rec["vendor_hints"]))
    strong = [f for f in rec["files"] if f.get("strong")]
    if strong:
        bits.append(f"{len(strong)} strong file(s)")
    if rec["files"]:
        bits.append(f"{len(rec['files'])} file(s)")
    if rec["arcgis"]:
        bits.append(f"{len(rec['arcgis'])} arcgis")
    if rec["blocked"]:
        bits.append(f"blocked:{rec['blocked'][0]['status']}")
    return "  ".join(bits)


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    import directory as D
    import registry as R
    names = sys.argv[1:] or R.next_counties(R.load(), 10)
    dirs, leads = D.load(), load()
    for n in names:
        site = (dirs.get(n) or {}).get("collector_website", "")
        rec = probe(n, site)
        leads[n] = rec
        print(summarise(rec), flush=True)
        save(leads)
    counts = {}
    for r in leads.values():
        counts[r["classification"]] = counts.get(r["classification"], 0) + 1
    print("\n" + "  ".join(f"{k}={counts.get(k, 0)}" for k in ORDER))
