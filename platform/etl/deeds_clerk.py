#!/usr/bin/env python3
"""
deeds_clerk — the county clerks' recording offices for all 254 counties: where
each one's real-property index and images are, how they can be reached from
here, what was actually retrieved, and what to do next.
    python3 platform/etl/deeds_clerk.py --discover                 # read each county's own site and its clerk page for a records search (data/deeds/discovery.json)
    python3 platform/etl/deeds_clerk.py --discover --again         # read again only the counties still unresearched, trying the usual forms of a county's own site (data/deeds/discovery2.json)
    python3 platform/etl/deeds_clerk.py --sites                     # the official website Wikidata states for each county's FIPS (data/deeds/county_sites.json) — an address to try, never evidence
    python3 platform/etl/deeds_clerk.py --discover --fourth        # read what is still unresearched from the sitemap the county's own site publishes (data/deeds/discovery4.json)
    python3 platform/etl/deeds_clerk.py --discover --third         # read the still-unresearched counties once more from that address (data/deeds/discovery3.json)
    python3 platform/etl/deeds_clerk.py --vendors                  # robots.txt once per vendor host behind a records-search link (data/deeds/vendor_robots.json); no search is run
    python3 platform/etl/deeds_clerk.py --registry                 # data/deeds/clerks.yaml from the discovery, the probes and data/deeds/clerks_verified.yaml
    python3 platform/etl/deeds_clerk.py --verify Harris            # one File Number lookup on the clerk's own search; records what came back
    python3 platform/etl/deeds_clerk.py --acquire Harris --limit 300 [--pause 1.5]   # index rows for CAD-referenced instruments, one lookup at a time
    python3 platform/etl/deeds_clerk.py --report                   # platform/docs/deeds-registry.md
    python3 platform/etl/deeds_clerk.py --requests                 # records_requests/deeds/<county>_recording_index_request.txt (prepared, never sent)
Access classes (clerks.yaml `access`):
    public_index_search     the clerk's own search answers an index lookup without a login (Harris, verified)
    browser_challenge       a bot-management challenge fronts every request (Travis: Cloudflare) — a person's browser, not this code
    robots_disallow         the site's robots.txt forbids automated retrieval beyond its front page (GovOS Public Search; LGS) — a person's browser, or a request to the clerk
    vendor_login            the vendor's search sits behind a login or registration — not automated here
    vendor_unverified       a records-search link was found and not yet exercised
    no_online_index         the clerk's own page was read and describes recording, and links no records search — the index is not online to be read
    unresearched            no records-search link found on the pages read; the clerk's own page is the next read
What this never does: bypass a challenge, a login, a CAPTCHA or a robots rule;
send a request; buy a copy; enumerate a whole index. An index row is fetched by
the instrument's own file number, one at a time, with a pause, from a search the
clerk publishes for that purpose. Images are not fetched here: Harris serves
them through a copy-order flow that is a person's decision.
Instrument records (cad_local/<County>.instruments.json, gitignored) hold the
clerk's index row as read: file number, file date, type code, volume/page,
grantors, grantees, legal description fields, page count, film code, the
retrieval time and the raw page's path. They are county-level records first;
matching to a parcel is deeds_history's job and never a condition of keeping them.
"""
from __future__ import annotations
import argparse, csv, html, json, os, re, sys, time, urllib.parse, urllib.request, http.cookiejar
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                   # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
RAW = os.path.join(CAD, "raw", "deeds")
DATA = os.path.join(ROOT, "data", "deeds")
DISCOVERY = os.path.join(DATA, "discovery.json")
DISCOVERY2 = os.path.join(DATA, "discovery2.json")
DISCOVERY3 = os.path.join(DATA, "discovery3.json")
DISCOVERY4 = os.path.join(DATA, "discovery4.json")
COUNTY_SITES = os.path.join(DATA, "county_sites.json")
OFFICIAL_SITES = os.path.join(DATA, "official_sites.json")
PROBE = os.path.join(DATA, "publicsearch_hosts.json")
VERIFIED = os.path.join(DATA, "clerks_verified.yaml")
REGISTRY = os.path.join(DATA, "clerks.yaml")
REPORT = os.path.join(ROOT, "platform", "docs", "deeds-registry.md")
REQUESTS = os.path.join(ROOT, "records_requests", "deeds")
# Counties where a bulk copy of the recording index is wanted whatever the online access: the
# Permian Basin list (a county whose active oil wells are mostly inside the EIA Permian outline).
BULK_TARGETS = os.path.join(ROOT, "data", "deeds", "bulk_copy_targets.txt")
COLLECTORS = os.path.join(ROOT, "data", "tax_delinquency", "collectors.csv")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
UA = "Mozilla/5.0 (X11; Linux x86_64) AcreAI-research/1.0 (county clerk records; contact via the repository)"
HARRIS_RP = "https://www.cclerk.hctx.net/applications/websearch/RP.aspx"

VENDORS = [("govos_publicsearch", r"\.publicsearch\.us", "GovOS Public Search", "robots_disallow"),
           ("kofile_texaslandrecords", r"texaslandrecords\.com", "Kofile Texas Land Records", "vendor_login"),
           ("kofile_uslandrecords", r"uslandrecords\.com", "Kofile US Land Records (i2i)", "vendor_unverified"),
           ("kofile_quicklinks", r"kofilequicklinks\.com", "Kofile QuickLinks (historical books)", "vendor_unverified"),
           ("countyfusion", r"countyfusion", "Kofile/GovOS CountyFusion", "vendor_login"),
           ("tyler_eagleweb", r"eagleweb|tylerhost\.net/web", "Tyler Eagle web (tylerhost.net)", "vendor_unverified"),
           ("fidlar_ava", r"ava\.fidlar\.com|fidlar\.com/.*Apex", "Fidlar AVA / Laredo", "vendor_unverified"),
           ("edoc", r"edoctec|edocsuite", "Edoc Technologies", "vendor_login"),
           ("lgs", r"lgsonlinesolutions\.com", "LGS Online Solutions", "robots_disallow"),
           ("texasonlinerecords", r"texasonlinerecords\.com", "Texas Online Records", "vendor_unverified"),
           ("countygovernmentrecords", r"countygovernmentrecords\.com", "County Government Records", "vendor_unverified"),
           ("county_publicaccess", r"/PublicAccess/", "county-hosted public access portal", "vendor_unverified")]
# a marriage-licence application is not a land-records search, even on a land-records vendor's host; matched by
# its address only, since a link whose text mentions marriage records often opens the same search as the deeds
# (LGS: omr.html is its online marriage application, ors.html its records search)
NOT_LAND = re.compile(r"idocket|Odyssey|JudicialOnline|BondSearch|JailingSearch|courtcalendar|criminal|/Portal/?$|mycusthelp|taxdeed|texaslawhelp|efile|Judicial"
                      r"|lgsonlinesolutions\.com/omr\.html", re.I)
HISTORICAL = re.compile(r"kofilequicklinks", re.I)
NEXT = {"public_index_search": "index rows by instrument number for the parcels' CAD-referenced instruments (deeds_clerk --acquire); the copy-order terms before any image",
        "browser_challenge": "a person's browser session, or the prepared records request for a bulk index extract",
        "robots_disallow": "the prepared records request for a bulk index extract; a person may use the site by hand",
        "vendor_login": "read the vendor's terms; register only with authorization; nothing automated",
        "vendor_unverified": "open the search by hand once, read its terms and its fields, then classify",
        "no_online_index": ("the prepared records request, addressed to the clerk: this office publishes no online index, so there is nothing here to "
                            "read and a person asking for a copy or an extract is the only route"),
        "unresearched": "read the county clerk's page on the county's own site"}


# ---------------------------------------------------------------- inputs
def counties() -> list:
    with open(COUNTIES, encoding="utf-8") as fh:
        g = json.load(fh)
    return sorted((f["properties"]["name"], f["properties"]["fips"]) for f in g["features"])


def county_sites() -> dict:
    out = {}
    with open(COLLECTORS, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            out[r["county"]] = r["collector_website"].strip()
    return out


def load_yaml(path: str) -> dict:
    import yaml
    try:
        with open(path, encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    except OSError:
        return {}


def dump_yaml(path: str, data) -> None:
    import yaml
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True, width=140)
    os.replace(tmp, path)


# ---------------------------------------------------------------- discovery (one read of each county's site and clerk page)
WORDS = re.compile(r"record(s)? search|official (public )?records|real property|deed|land records|public records|document search|records inquiry|online records|property records|search records", re.I)
CLERK = re.compile(r"county clerk|clerk", re.I)


def _fetch(url: str, timeout: int = 25) -> tuple[str, int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.geturl(), r.status, r.read(600000).decode("utf-8", "replace")


def _links(base: str, page: str) -> list:
    out = []
    for m in re.finditer(r'<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.I | re.S):
        href = html.unescape(m.group(1).strip())
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        if href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        out.append((urllib.parse.urljoin(base, href), text))
    return out


def vendor_of(href: str):
    href = unwrap(href)
    for key, pat, label, access in VENDORS:
        if re.search(pat, href, re.I):
            return key
    return None


def discover_one(county: str, site: str) -> dict:
    rec = {"county": county, "site": site, "fetched": time.strftime("%Y-%m-%d"), "site_status": None, "clerk_page": None,
           "clerk_page_status": None, "candidates": [], "error": None}
    if not site:
        rec["error"] = "no county website in the directory"; return rec
    try:
        base, st, page = _fetch(site); rec["site_status"] = st; rec["site_final"] = base
    except Exception as e:                                        # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {str(e)[:120]}"; return rec
    ls = _links(base, page)

    def harvest(src, ls, depth):
        for href, text in ls:
            v = vendor_of(href)
            if v or WORDS.search(text) or WORDS.search(href):
                rec["candidates"].append({"page": src, "href": href, "text": text[:120], "vendor": v, "depth": depth})
    harvest(base, ls, 0)
    clerk = [(h, t) for h, t in ls if CLERK.search(t) or re.search(r"clerk", h, re.I)]
    clerk = [(h, t) for h, t in clerk if not re.search(r"district clerk|district-clerk|districtclerk", t + h, re.I)] or clerk
    if clerk:
        h, t = clerk[0]
        rec["clerk_page"] = h; rec["clerk_link_text"] = t[:120]
        time.sleep(0.6)
        try:
            b2, st2, p2 = _fetch(h); rec["clerk_page_status"] = st2; rec["clerk_page_final"] = b2
            harvest(b2, _links(b2, p2), 1)
        except Exception as e:                                    # noqa: BLE001
            rec["clerk_page_status"] = f"{type(e).__name__}: {str(e)[:100]}"
    seen, out = set(), []
    for c in rec["candidates"]:
        if c["href"] not in seen:
            seen.add(c["href"]); out.append(c)
    rec["candidates"] = out[:40]
    return rec


def discover(workers: int = 6) -> dict:
    import concurrent.futures
    sites = county_sites()
    jobs = [(c, sites.get(c, "")) for c, _ in counties()]
    t = time.time(); res = []
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for rec in ex.map(lambda j: discover_one(*j), jobs):
            res.append(rec); print(rec["county"], rec["site_status"], len(rec["candidates"]), flush=True)
    out = {"_about": ("County clerk records-search discovery: one fetch of each county's own website (data/tax_delinquency/collectors.csv), one fetch of the "
                      "page it links as the county clerk's, and every link on those pages that names a records search or a known vendor host. "
                      "Evidence for data/deeds/clerks.yaml; nothing was submitted, no account was created."),
           "user_agent": UA, "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t), "counties": res}
    os.makedirs(DATA, exist_ok=True)
    with open(DISCOVERY, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    return out


# ---------------------------------------------------------------- second read (only the counties the first read left unresearched)
# The first discovery starts from the county website the tax-collector
# directory lists, which for many small counties is the tax office's own
# domain and carries no link to the clerk at all. This pass tries the forms a
# Texas county site usually takes, follows more than one clerk link, and — for
# the clerks that publish no search — records what their page does say, so the
# county can be classed on evidence instead of left blank.
SLUG = re.compile(r"[^a-z]")
# Many county sites list the clerk one page in, under a departments or elected-officials
# index rather than on the front page, so one such page is opened when the front page
# names no clerk.
DEPARTMENTS = re.compile(r"department|elected official|county offices?|county government|directory|our county", re.I)
RECORDING_WORDS = re.compile(r"record(?:s|ing)\b|deed|land records|real property|official public record", re.I)
# "records" on its own is not enough to say a page describes real-property recording —
# a clerk records births and marriages too. One of these words has to be there.
RECORDING_STRONG = re.compile(r"recording|deed|land records|real property|official public record", re.I)

# What is left to do when a pass read the county's own pages and found no link
# to the clerk. Keyed by the pass, because the passes differ in what they ruled
# out and a reader acts on this sentence.
NO_CLERK_LINK = {
    "second read": ("find the county's own website by hand — the directory's address is the tax office's, and none of the usual forms "
                    "of a county domain carried a link to the clerk"),
    "third read":  ("open the county's own site by hand — the address Wikidata states for it was read and carried no link to the clerk"),
    "fourth read": ("open the county's own site by hand — its own address was read, and so was the sitemap that site publishes, and "
                    "neither carried a link to the clerk; a person's browser, or the prepared records request addressed to the clerk"),
}
# A county page whose links have been rewritten by an email-protection service
# points at the wrapper, not at the clerk's vendor; the real target is the u= parameter.
PROOFPOINT = re.compile(r"^https?://urldefense\.proofpoint\.com/v2/url\?u=([^&]+)", re.I)


def unwrap(href: str) -> str:
    """The real destination of a link a mail-protection service rewrote."""
    m = PROOFPOINT.search(href or "")
    if not m:
        return href
    raw = urllib.parse.unquote(m.group(1)).replace("-3A", ":").replace("_", "/").replace("-2D", "-").replace("-3F", "?").replace("-3D", "=").replace("-26", "&")
    return raw if raw.startswith("http") else href
REFUSALS = re.compile(r"HTTPError: HTTP Error (401|403|429)|cf-mitigated|challenge", re.I)
CARRIED = "carried forward, not asked again: "
# A TRANSIENT QUERY PARAMETER IS NOT PART OF AN ADDRESS. WordPress appends
# ?doing_wp_cron=<epoch> on a redirect to fire its own scheduler; following that
# redirect and storing the final URL publishes today's timestamp as the county's
# website, which will never mean anything again and makes the record
# unreproducible. Only parameters named here are stripped — this is a list of
# known scheduler artefacts, never a general URL rewriter, because a query
# string is usually load-bearing.
TRANSIENT_PARAMS = ("doing_wp_cron",)


def carried(prior: str) -> str:
    """The carry-forward note, applied ONCE however many passes carry it.

    Each read used to wrap the previous read's error in its own prefix, so a
    refusal carried through four passes read "carried forward, not asked again:
    carried forward, not asked again: carried forward, not asked again:
    HTTPError ...". The prefix is a fact about this record, not a counter of how
    often it was copied, and it grew without bound."""
    t = (prior or "").strip()
    while t.startswith(CARRIED):
        t = t[len(CARRIED):].lstrip()
    return f"{CARRIED}{t}" if t else t


def clean_site(url: str | None) -> str | None:
    """An address with its transient scheduler parameters removed."""
    if not url:
        return url
    head, sep, query = url.partition("?")
    if not sep:
        return url
    keep = [p for p in query.split("&") if p.split("=", 1)[0] not in TRANSIENT_PARAMS]
    return head + ("?" + "&".join(keep) if keep else "")




def _clerk_links(ls: list) -> list:
    """The county clerk's links among a page's links, with the district clerk's
    (a different office, court papers not land records) put aside."""
    clerk = [(h, t) for h, t in ls if CLERK.search(t) or re.search(r"clerk", h, re.I)]
    kept = [(h, t) for h, t in clerk if not re.search(r"district clerk|district-clerk|districtclerk", t + h, re.I)]
    return kept or clerk


def alt_sites(county: str, already: str | None) -> list:
    """The forms a Texas county's own website usually takes. Tried in order,
    one request each, and only the ones not already read."""
    g = SLUG.sub("", county.lower())
    out = [f"https://www.co.{g}.tx.us", f"https://www.{g}county.org", f"https://www.{g}countytx.gov",
           f"https://www.{g}countytexas.gov", f"https://www.{g}county.com"]
    seen = {(already or "").rstrip("/")}
    return [u for u in out if u.rstrip("/") not in seen]


def discover_again_one(county: str, first: dict) -> dict:
    """One county read a second time. A host that refused the first read is
    not asked again — the refusal is carried forward as the record."""
    rec = {"county": county, "fetched": time.strftime("%Y-%m-%d"), "candidates": [], "clerk_pages": [],
           "tried": [], "second_pass": True, "error": None}
    prior = first.get("error") or ""
    if REFUSALS.search(prior):
        rec["error"] = carried(prior)
        return rec
    starts = []
    if first.get("site_final") or first.get("site"):
        starts.append(first.get("site_final") or first["site"])
    starts += alt_sites(county, first.get("site_final") or first.get("site"))

    def harvest(src, ls, depth):
        for href, text in ls:
            v = vendor_of(href)
            if v or WORDS.search(text) or WORDS.search(href):
                rec["candidates"].append({"page": src, "href": href, "text": text[:120], "vendor": v, "depth": depth})

    for site in starts[:6]:
        try:
            base, st, page = _fetch(site)
        except Exception as e:                                    # noqa: BLE001
            rec["tried"].append({"url": site, "result": f"{type(e).__name__}: {str(e)[:80]}"}); continue
        rec["tried"].append({"url": site, "result": st, "final": base})
        rec.setdefault("site", site); rec.setdefault("site_final", base); rec.setdefault("site_status", st)
        ls = _links(base, page)
        harvest(base, ls, 0)
        clerk = _clerk_links(ls)
        if not clerk:
            dept = next(((h, t) for h, t in ls if DEPARTMENTS.search(t)), None)
            if dept:
                time.sleep(0.5)
                try:
                    b3, st3, p3 = _fetch(dept[0])
                    rec["tried"].append({"url": dept[0], "result": st3, "via": "departments page"})
                    l3 = _links(b3, p3)
                    harvest(b3, l3, 1)
                    clerk = _clerk_links(l3)
                except Exception as e:                            # noqa: BLE001
                    rec["tried"].append({"url": dept[0], "result": f"{type(e).__name__}: {str(e)[:80]}", "via": "departments page"})
        for h, t in clerk[:3]:
            if any(cp["href"] == h for cp in rec["clerk_pages"]):
                continue
            time.sleep(0.6)
            page2 = {"href": h, "text": t[:120], "status": None, "words": None}
            try:
                b2, st2, p2 = _fetch(h)
                page2["status"], page2["final"] = st2, b2
                body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", p2))
                page2["words"] = sorted({w.lower() for w in RECORDING_WORDS.findall(body)})[:8]
                page2["names_recording"] = bool(RECORDING_WORDS.search(body))
                harvest(b2, _links(b2, p2), 1)
            except Exception as e:                                # noqa: BLE001
                page2["status"] = f"{type(e).__name__}: {str(e)[:80]}"
            rec["clerk_pages"].append(page2)
        if rec["candidates"] or rec["clerk_pages"]:
            break
        time.sleep(0.4)
    seen, out = set(), []
    for c in rec["candidates"]:
        if c["href"] not in seen:
            seen.add(c["href"]); out.append(c)
    rec["candidates"] = out[:40]
    named = [cp for cp in rec["clerk_pages"] if cp.get("names_recording")]
    rec["clerk_page"] = (named[0] if named else rec["clerk_pages"][0])["href"] if rec["clerk_pages"] else None
    rec["clerk_page_final"] = (named[0] if named else rec["clerk_pages"][0]).get("final") if rec["clerk_pages"] else None
    rec["clerk_page_status"] = (named[0] if named else rec["clerk_pages"][0]).get("status") if rec["clerk_pages"] else None
    rec["clerk_names_recording"] = bool(named)
    return rec


def discover_again(only: list | None = None, workers: int = 6) -> dict:
    """Every county the registry still classes `unresearched`, read again."""
    import concurrent.futures
    first = {}
    try:
        with open(DISCOVERY, encoding="utf-8") as fh:
            first = {c["county"]: c for c in json.load(fh)["counties"]}
    except (OSError, ValueError):
        pass
    reg = load_yaml(REGISTRY).get("counties", {})
    want = only or [c for c, e in reg.items() if (e or {}).get("access") == "unresearched"]
    t = time.time(); res = []
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for rec in ex.map(lambda c: discover_again_one(c, first.get(c, {})), want):
            res.append(rec)
            print(f"{rec['county']:16s} {str(rec.get('site_status')):5s} clerk_pages {len(rec['clerk_pages'])} candidates {len(rec['candidates'])}"
                  f"{' REFUSED' if rec.get('error') else ''}", flush=True)
    out = {"_about": ("Second read of the counties the first discovery left unresearched: the county website the tax-collector directory lists is "
                      "often the tax office's own domain with no link to the clerk, so the usual forms of a Texas county's own site are tried too, "
                      "more than one clerk link is followed, and each clerk page's own words are recorded. A host that refused the first read is "
                      "carried forward, not asked again. Nothing was submitted, no account was created."),
           "user_agent": UA, "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t),
           "counties": sorted(res, key=lambda r: r["county"])}
    os.makedirs(DATA, exist_ok=True)
    with open(DISCOVERY2, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    return out


# ---------------------------------------------------------------- the third read: the county's own address
# Most of the counties still unresearched carry the same next_action: "find
# the county's own website by hand". The registry's county_site comes from the
# tax-collector directory, and for a small county that address is the tax
# office's own domain, which links nothing. Wikidata states an official
# website for 253 of the 254 counties, joined here on the FIPS code the
# registry already carries and NEVER on the county's name.
#
# A crowd-maintained link is a lead, not evidence. Nothing is recorded because
# Wikidata says it: the address is only where the same second-read machinery
# starts looking, and what goes into the registry is still what the county's
# own pages were read to say.
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
WIKIDATA_QUERY = """SELECT ?cLabel ?fips ?site WHERE {
  ?c wdt:P31/wdt:P279* wd:Q47168 ; wdt:P131 wd:Q1439 ; wdt:P882 ?fips .
  OPTIONAL { ?c wdt:P856 ?site }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}"""


def fetch_county_sites() -> dict:
    """Wikidata's official-website statement for every Texas county, keyed by
    FIPS. Written to data/deeds/county_sites.json with its provenance and its
    licence; the file says in its own text that it is an address to try."""
    import urllib.parse as up
    url = f"{WIKIDATA_SPARQL}?format=json&query={up.quote(WIKIDATA_QUERY)}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as r:
        rows = json.loads(r.read().decode("utf-8"))["results"]["bindings"]
    sites = {}
    for x in rows:
        f = x["fips"]["value"]
        if x.get("site") and f not in sites:
            sites[f] = {"name": x["cLabel"]["value"], "site": x["site"]["value"]}
    out = {"_about": ("The official website Wikidata states for each Texas county, keyed by the FIPS code — the join is the code, never the name. "
                      "This is an ADDRESS TO TRY, not evidence of anything: it is a crowd-maintained statement, and nothing reaches the clerk "
                      "registry because it appears here. What the third read records is what the county's own pages were read to say."),
           "source": "Wikidata Query Service (P856 official website, P882 FIPS 6-4, of every county of Texas)",
           "licence": "CC0 1.0 (Wikidata's data licence)", "query": WIKIDATA_QUERY,
           "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "counties": sites}
    os.makedirs(DATA, exist_ok=True)
    with open(COUNTY_SITES, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    return out


def county_site_leads() -> dict:
    """{fips: url} from the committed crosswalk, or {} when it is not there."""
    try:
        with open(COUNTY_SITES, encoding="utf-8") as fh:
            return {f: v["site"] for f, v in (json.load(fh).get("counties") or {}).items() if v.get("site")}
    except (OSError, ValueError, KeyError):
        return {}


def discover_third(only: list | None = None, workers: int = 6) -> dict:
    """Every county still unresearched, read once more from the address the
    crosswalk gives for its FIPS. A host that refused the second read is
    carried forward and not asked a third time."""
    import concurrent.futures
    leads = county_site_leads()
    second = {}
    try:
        with open(DISCOVERY2, encoding="utf-8") as fh:
            second = {c["county"]: c for c in json.load(fh)["counties"]}
    except (OSError, ValueError):
        pass
    reg = load_yaml(REGISTRY).get("counties", {})
    want = only or [c for c, e in reg.items() if (e or {}).get("access") == "unresearched"]
    jobs = []
    for c in want:
        fips = (reg.get(c) or {}).get("fips")
        lead = leads.get(fips)
        if not lead:
            continue
        prior = second.get(c, {})
        jobs.append((c, {"site": lead, "error": prior.get("error")}))
    t = time.time(); res = []
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for rec in ex.map(lambda j: dict(discover_again_one(j[0], j[1]), third_pass=True, lead=j[1]["site"]), jobs):
            res.append(rec)
            print(f"{rec['county']:16s} {str(rec.get('site_status')):5s} clerk_pages {len(rec['clerk_pages'])} candidates {len(rec['candidates'])}"
                  f"{' REFUSED' if rec.get('error') else ''}", flush=True)
    out = {"_about": ("Third read of the counties still unresearched, started from the address Wikidata states for the county's FIPS rather than the "
                      "tax-collector directory's, which for a small county is usually the tax office's own domain. The address is a lead; what is "
                      "recorded is what the county's own pages were read to say. A host that refused the second read was not asked again. "
                      "Nothing was submitted, no account was created."),
           "user_agent": UA, "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t),
           "skipped_no_lead": sorted(set(want) - {r["county"] for r in res}),
           "counties": sorted(res, key=lambda r: r["county"])}
    os.makedirs(DATA, exist_ok=True)
    with open(DISCOVERY3, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    return out


# ---------------------------------------------------------------- the fourth read: the site's own index of itself
# Sixteen of the counties still unresearched after the third read have a clerk
# page THAT WAS READ and says nothing about real-property recording, and eleven
# have no clerk page a crawl of the home page and a departments page could
# reach. A Texas county clerk is the recorder of real-property instruments by
# statute, so neither of those is plausibly an office that does not record; both
# are navigation.
#
# A site that publishes a sitemap is publishing its own index of itself, and
# declaring it in robots.txt is an invitation to read it. Measured on
# 2026-09-19: of the 30 still unresearched, 14 declare a sitemap in robots.txt
# and TEN name a County Clerk page the third read never reached — most of them
# CivicPlus sites whose department pages hang off numeric ids
# (/181/County-Clerk) that no link on the pages walked pointed at.
#
# Nothing here guesses a URL: the only pages fetched are ones the county's own
# sitemap lists, and only those whose path names a county clerk.
SITEMAP_DECL = re.compile(r"(?im)^\s*sitemap:\s*(\S+)")
SITEMAP_CLERK = re.compile(r"county[-_ .]?clerk|clerk[-_ .]?of[-_ .]?court|countyclerk", re.I)
SITEMAP_FALLBACKS = ("sitemap.xml", "sitemap.aspx")


def sitemap_urls(site: str, rec: dict) -> list:
    """The clerk pages the county's own sitemap names. robots.txt is read first
    because a Sitemap: line is the site saying where its index is; only when it
    declares none are the two conventional paths tried."""
    base = site.rstrip("/") + "/"
    maps = []
    try:
        _, st, body = _fetch(urllib.parse.urljoin(base, "robots.txt"), timeout=20)
        rec["tried"].append({"url": "robots.txt", "result": st, "via": "sitemap declaration"})
        maps = [urllib.parse.urljoin(base, m) for m in SITEMAP_DECL.findall(body)][:2]
        rec["sitemap_declared"] = bool(maps)
    except Exception as e:                                        # noqa: BLE001
        rec["tried"].append({"url": "robots.txt", "result": f"{type(e).__name__}: {str(e)[:60]}"})
    for path in SITEMAP_FALLBACKS:
        if maps:
            break
        maps = [urllib.parse.urljoin(base, path)]
        rec.setdefault("sitemap_declared", False)
    out: list = []
    for m in maps[:2]:
        try:
            _, st, body = _fetch(m, timeout=30)
            rec["tried"].append({"url": m, "result": st, "via": "sitemap"})
            for u in re.findall(r"https?://[^\s<>\"']+", body):
                if SITEMAP_CLERK.search(u) and u not in out:
                    out.append(u)
        except Exception as e:                                    # noqa: BLE001
            rec["tried"].append({"url": m, "result": f"{type(e).__name__}: {str(e)[:60]}", "via": "sitemap"})
    return out[:3]


def discover_fourth_one(county: str, site: str, prior_error: str | None = None) -> dict:
    """One county read from its own sitemap. A host that refused an earlier
    read is carried forward and not asked again."""
    rec = {"county": county, "fetched": time.strftime("%Y-%m-%d"), "candidates": [], "clerk_pages": [],
           "tried": [], "fourth_pass": True, "site": site, "error": None}
    if prior_error and REFUSALS.search(prior_error):
        rec["error"] = carried(prior_error)
        return rec
    for h in sitemap_urls(site, rec):
        time.sleep(0.6)
        page = {"href": h, "text": "named by the county's own sitemap", "status": None, "words": None}
        try:
            b2, st2, p2 = _fetch(h)
            page["status"], page["final"] = st2, b2
            body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", p2))
            page["words"] = sorted({w.lower() for w in RECORDING_WORDS.findall(body)})[:8]
            page["names_recording"] = bool(RECORDING_WORDS.search(body))
            for href, text in _links(b2, p2):
                v = vendor_of(href)
                if v or WORDS.search(text) or WORDS.search(href):
                    rec["candidates"].append({"page": b2, "href": href, "text": text[:120], "vendor": v, "depth": 1})
        except Exception as e:                                    # noqa: BLE001
            page["status"] = f"{type(e).__name__}: {str(e)[:80]}"
        rec["clerk_pages"].append(page)
    seen, out = set(), []
    for c in rec["candidates"]:
        if c["href"] not in seen:
            seen.add(c["href"]); out.append(c)
    rec["candidates"] = out[:40]
    named = [cp for cp in rec["clerk_pages"] if cp.get("names_recording")]
    pick = (named[0] if named else rec["clerk_pages"][0]) if rec["clerk_pages"] else None
    rec["clerk_page"] = pick["href"] if pick else None
    rec["clerk_page_final"] = pick.get("final") if pick else None
    rec["clerk_page_status"] = pick.get("status") if pick else None
    rec["clerk_names_recording"] = bool(named)
    rec["site_final"] = site
    return rec


def discover_fourth(only: list | None = None, workers: int = 6) -> dict:
    """Every county still unresearched, read from the sitemap its own site
    publishes."""
    import concurrent.futures
    reg = load_yaml(REGISTRY).get("counties", {})
    want = only or [c for c, e in reg.items() if (e or {}).get("access") == "unresearched"]
    prior = {}
    for path in (DISCOVERY3, DISCOVERY2):
        try:
            with open(path, encoding="utf-8") as fh:
                for c in json.load(fh)["counties"]:
                    prior.setdefault(c["county"], c.get("error"))
        except (OSError, ValueError):
            pass
    jobs = [(c, (reg.get(c) or {}).get("county_site")) for c in want if (reg.get(c) or {}).get("county_site")]
    t = time.time(); res = []
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for rec in ex.map(lambda j: discover_fourth_one(j[0], j[1], prior.get(j[0])), jobs):
            res.append(rec)
            print(f"{rec['county']:16s} clerk_pages {len(rec['clerk_pages'])} candidates {len(rec['candidates'])}"
                  f"{' sitemap declared' if rec.get('sitemap_declared') else ''}"
                  f"{' REFUSED' if rec.get('error') else ''}", flush=True)
    out = {"_about": ("Fourth read of the counties still unresearched, from the sitemap the county's own site publishes — read from its "
                      "robots.txt Sitemap: line where one is declared, and from the two conventional paths otherwise. Only pages the "
                      "sitemap itself lists are fetched, and only those whose path names a county clerk: no URL is guessed. A host that "
                      "refused an earlier read was not asked again. Nothing was submitted, no account was created."),
           "user_agent": UA, "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t),
           "skipped_no_site": sorted(set(want) - {r["county"] for r in res}),
           "counties": sorted(res, key=lambda r: r["county"])}
    os.makedirs(DATA, exist_ok=True)
    with open(DISCOVERY4, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    return out


# ---------------------------------------------------------------- what each vendor's robots rule permits
# A records-search link found on a county page says nothing about whether this
# code may read the search. robots.txt does, and it is the one file on a host
# published to be read by an automated client, so it is the one file fetched
# here — once per host, never the search itself. A host whose rule forbids
# retrieval moves its counties to robots_disallow with the rule quoted; a host
# whose rule permits it leaves them vendor_unverified, because permission is
# not the same as having read the vendor's terms or seen its fields.
VENDOR_ROBOTS = os.path.join(DATA, "vendor_robots.json")


def robots_rules(text: str, agent: str = "*") -> dict:
    """The Disallow and Allow lines that apply to `agent` in a robots.txt, and
    whether they forbid everything. A group's lines apply to the agents named
    immediately above it; the wildcard group applies when no group names us."""
    groups, agents, lines = [], [], []
    for raw in text.splitlines():
        ln = raw.split("#")[0].strip()
        if not ln or ":" not in ln:
            continue
        field, _, value = ln.partition(":")
        field, value = field.strip().lower(), value.strip()
        if field == "user-agent":
            if lines:
                groups.append((agents, lines)); agents, lines = [], []
            agents.append(value.lower())
        elif field in ("disallow", "allow"):
            lines.append((field, value))
    if agents or lines:
        groups.append((agents, lines))
    mine = [ls for ags, ls in groups if any(a == agent.lower() for a in ags)]
    if not mine:
        mine = [ls for ags, ls in groups if "*" in ags]
    flat = [x for ls in mine for x in ls]
    disallow = [v for f, v in flat if f == "disallow" and v]
    allow = [v for f, v in flat if f == "allow"]
    return {"disallow": disallow, "allow": allow,
            "forbids_everything": "/" in disallow and not any(a not in ("", "/$") for a in allow),
            "group": ("named" if agent != "*" and any(any(a == agent.lower() for a in ags) for ags, _ in groups)
                      else "wildcard" if any("*" in ags for ags, _ in groups) else "none")}


def _robots_match(pattern: str, path: str) -> int:
    """The length of `pattern` if it matches `path` under the robots rules
    (`*` any run, `$` end of path), else -1. Length is what decides between a
    Disallow and an Allow that both match."""
    if pattern == "":
        return -1
    rx = "".join(".*" if ch == "*" else "$" if ch == "$" and pattern.endswith("$") and i == len(pattern) - 1 else re.escape(ch)
                 for i, ch in enumerate(pattern))
    return len(pattern) if re.match(rx, path) else -1


def path_allowed(rules: dict, path: str) -> bool:
    """Whether a robots group allows `path`: the longest matching rule wins,
    and an Allow of equal length beats a Disallow, as the convention has it."""
    d = max((_robots_match(p, path) for p in rules.get("disallow", [])), default=-1)
    a = max((_robots_match(p, path) for p in rules.get("allow", [])), default=-1)
    return a >= d


# robots_disallow is in this list deliberately. A county is in that class
# BECAUSE its host's rule was read, so leaving it out would stop the host being
# re-derived, drop its record from the file on the next run, and quietly move
# the county back to vendor_unverified — the class loosening itself because the
# evidence for it went missing. Measured on 2026-09-19: five counties (Atascosa,
# Cass, Coke, Gregg, Limestone) did exactly that.
VENDOR_CLASSES = ("vendor_unverified", "vendor_login", "robots_disallow")


def vendor_hosts(reg: dict) -> dict:
    """{host: [counties]} for every search link the registry holds under a
    vendor class — the hosts whose rules decide what may be read."""
    out: dict = {}
    for c, e in reg.get("counties", {}).items():
        if e.get("access") not in VENDOR_CLASSES or not e.get("search_url"):
            continue
        host = urllib.parse.urlparse(e["search_url"]).netloc.lower()
        if host:
            out.setdefault(host, []).append(c)
    return {h: sorted(cs) for h, cs in sorted(out.items())}


def probe_vendors(workers: int = 4) -> dict:
    """One request per host, and only for a host whose rule is not already
    recorded: a host read successfully before is carried forward with the date
    it was read, because re-asking it would be probing the same refusal again
    and losing the answer costs a county its class."""
    reg = load_yaml(REGISTRY)
    hosts = vendor_hosts(reg)
    kept = {h["host"]: h for h in (vendor_robots().get("hosts") or []) if not h.get("error") and h.get("rules")}
    import concurrent.futures

    def one(host: str) -> dict:
        rec = {"host": host, "counties": hosts[host], "checked": time.strftime("%Y-%m-%d"), "status": None, "rules": None, "error": None}
        try:
            _, st, text = _fetch(f"https://{host}/robots.txt", timeout=20)
            rec["status"] = st
            rec["rules"] = robots_rules(text, UA.split("/")[0])
            rec["robots_bytes"] = len(text)
            rec["sample"] = [ln.strip() for ln in text.splitlines() if ln.strip()][:12]
        except Exception as e:                                    # noqa: BLE001
            rec["error"] = f"{type(e).__name__}: {str(e)[:120]}"
        return rec

    t = time.time()
    res = [dict(kept[h], counties=hosts[h], carried_forward=True) for h in hosts if h in kept]
    for h in kept:                                    # a host no county links any more keeps its record rather than vanishing
        if h not in hosts:
            res.append(dict(kept[h], carried_forward=True, counties_now=[]))
    ask = [h for h in hosts if h not in kept]
    print(f"{len(res)} host rules carried forward, {len(ask)} to read", flush=True)
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for rec in ex.map(one, ask):
            res.append(rec)
            r = rec.get("rules") or {}
            print(f"{rec['host']:46s} {str(rec.get('status')):5s} "
                  f"{'FORBIDS ALL' if r.get('forbids_everything') else 'permits' if rec.get('rules') else (rec.get('error') or '')[:40]} "
                  f"({len(rec['counties'])} counties)", flush=True)
    out = {"_about": ("robots.txt read once for each host behind a records-search link the registry holds under a vendor class. Nothing else on these "
                      "hosts was fetched: no search was run, no account was created, no rule was bypassed. A host whose rule forbids everything moves "
                      "its counties to robots_disallow; a host whose rule permits retrieval leaves them vendor_unverified, since a robots rule is not "
                      "the vendor's terms of use. A host whose rule was already read is carried forward with the date it was read rather than "
                      "asked again: re-asking is probing the same refusal, and losing the answer would move its counties back out of the class "
                      "the answer put them in."),
           "user_agent": UA, "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t),
           "hosts": sorted(res, key=lambda r: r["host"])}
    with open(VENDOR_ROBOTS, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    return out


def vendor_robots() -> dict:
    try:
        with open(VENDOR_ROBOTS, encoding="utf-8") as fh:
            return {r["host"]: r for r in json.load(fh)["hosts"]}
    except (OSError, ValueError, KeyError):
        return {}


# ------------------------------------------- the county's own site, confirmed
# TWO DIFFERENT THINGS WERE SHARING ONE FIELD. `county_site` is the address
# this code STARTED from, and for many counties that came from the
# tax-collector directory, which for a small county is the tax office's own
# domain: hctax.net for Harris, galcotax.com for Galveston,
# tax-office.traviscountytx.gov for Travis. As provenance that is exactly
# right. As an answer to "the county's website" it is wrong, and that is the
# question the prepared records request asks when it prints a County site line
# above an address to the COUNTY CLERK.
#
# Measured on 2026-09-19: 38 of 254 registry addresses are on a different host
# from the one Wikidata states for the county's FIPS, and 15 of those are
# plainly a tax or appraisal domain.
#
# The fix is not to swap in Wikidata's address, which would put an unread lead
# into a published field. It is READ once, and accepted only if it resolves and
# its own page names the county. A lead that does not answer, or answers with a
# page that never names the county, is recorded as unconfirmed and the registry
# keeps saying what it said before.
OFFICIAL_MIN_STATUS = 200


# A TAX OFFICE'S PAGE NAMES THE COUNTY TOO. "Harris County Tax Office" contains
# "Harris County", so naming the county is not enough to show an address is the
# COUNTY's. What separates them is how the page and its address describe
# themselves: hctax.net titled "Harris County Tax Office", hilltax.org titled
# "Hill County Tax Office", archercountytax.org titled "Property Search". Read
# on 2026-09-19 across the 38 addresses that differ from their county's stated
# one; the seven that are the county's own site title themselves "<County>
# County, Texas" or the like and carry no tax word in host or title.
#
# This is a test on the address and on the page's own title, not proof. It only
# decides whether to PREFER the county's stated address, which must still answer
# and name the county itself before it is used, so a false positive costs
# nothing worse than publishing the county's own .gov address.
OFFICE_HOST = re.compile(r"tax|appraisal|assessor|collector", re.I)
OFFICE_TITLE = re.compile(r"\btax\b|tax\s*office|assessor|collector|appraisal\s*district", re.I)


def _title(body: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip() if m else ""


def _office_host(url: str | None) -> bool:
    """The ADDRESS itself says which office it is — hctax.net,
    tax-office.traviscountytx.gov, archercountytax.org. This needs no fetch, so
    it is the same answer on every run."""
    return bool(OFFICE_HOST.search(re.sub(r"^https?://(www\.)?", "", url or "").split("/")[0]))


def _is_office_site(url: str, body: str) -> bool:
    return _office_host(url) or bool(OFFICE_TITLE.search(_title(body)))


def _names_county(county: str, body: str) -> bool:
    """The page names the county — "Travis County", not merely "travis"
    somewhere in a URL or a script."""
    text = re.sub(r"<[^>]+>", " ", body)
    return re.search(rf"\b{re.escape(county)}\s+County\b", text, re.I) is not None


def _reads_as_county(county: str, url: str | None) -> dict:
    """Read one address once and say what it answered."""
    out = {"url": url, "final": None, "status": None, "names_county": False,
           "office_host": _office_host(url), "answered": False, "why": None}
    if not url:
        out["why"] = "no address"
        return out
    final = status = body = None
    for i in range(2):                      # one retry: a reset decided a published address on the first run
        try:
            final, status, body = _fetch(url)
            break
        except Exception as e:                                   # noqa: BLE001
            out["why"] = f"{type(e).__name__}: {str(e)[:120]}"
            if i:
                return out
            time.sleep(1.5)
    out["answered"] = True
    out["why"] = None
    out["final"], out["status"] = clean_site(final), status
    if status != OFFICIAL_MIN_STATUS:
        out["why"] = f"answered {status}"
        return out
    out["title"] = _title(body)[:120]
    out["office_site"] = _is_office_site(url, body)
    out["names_county"] = _names_county(county, body) and not out["office_site"]
    if out["office_site"]:
        out["why"] = f"answers as an office of the county rather than the county: {out['title'] or 'no title'}"
    elif not out["names_county"]:
        out["why"] = "the page that answered never names the county"
    return out


def confirm_official_one(county: str, lead: str, read_from: str | None) -> dict:
    """BOTH addresses are read, because the question is which one is the
    county's — not whether the lead resolves.

    The address the registry already carries is the one this code classified
    the county from, so it wins whenever reading it shows it IS the county's
    own site. The lead replaces it only where the address in hand answers as
    something else (a tax office) or does not answer at all. That keeps the
    swap to the cases that are actually wrong instead of churning every county
    whose two addresses merely differ."""
    rec = {"county": county, "lead": lead, "read_from": read_from, "fetched": time.strftime("%Y-%m-%d"),
           "lead_read": _reads_as_county(county, lead), "read_from_read": _reads_as_county(county, read_from),
           "confirmed": False, "why": None}
    # ONLY POSITIVE EVIDENCE MAY REPLACE AN ADDRESS. An earlier version replaced
    # whenever the address in hand failed to answer, so a connection reset on one
    # run swapped Blanco, Coleman and Lamar — three county .gov addresses that
    # are perfectly correct — for a different county address. A failed fetch is
    # UNKNOWN, not wrong. What counts as evidence that the address in hand is an
    # office rather than the county is either its own hostname (which needs no
    # fetch and so reads the same every run) or a page it actually served whose
    # title says so.
    rf = rec["read_from_read"]
    is_office = rf["office_host"] or (rf["answered"] and rf.get("office_site"))
    if not is_office:
        rec["why"] = ("the address already in hand answers and names the county, so it stands" if rf["names_county"] else
                      f"nothing shows the address in hand is not the county's ({rf['why'] or 'it answered as the county'}), so it stands")
        return rec
    if not rec["lead_read"]["names_county"]:
        rec["why"] = f"the address in hand is an office of the county, but the county's stated address did not answer as the county ({rec['lead_read']['why']})"
        return rec
    rec["confirmed"] = True
    rec["final"] = rec["lead_read"]["final"] or lead
    rec["status"] = rec["lead_read"]["status"]
    return rec


def confirm_official_sites(only: list | None = None, workers: int = 6) -> dict:
    """Read the Wikidata address for every county whose registry address is on
    a different host, and record whether it answers as that county's site."""
    import concurrent.futures
    leads = county_site_leads()
    reg = load_yaml(REGISTRY).get("counties", {})

    def host(u: str | None) -> str:
        return re.sub(r"^https?://(www\.)?", "", u or "").split("/")[0].lower()

    jobs = []
    for c, e in reg.items():
        if only and c not in only:
            continue
        lead = leads.get((e or {}).get("fips"))
        if lead and host(lead) != host((e or {}).get("county_site")):
            jobs.append((c, lead, (e or {}).get("county_site")))
    # A CONFIRMATION ALREADY EARNED IS NOT RE-EARNED EACH RUN. The lead has to
    # answer for a county to be confirmed, so a re-run on a day the county's
    # server is slow would quietly drop the correction and put the tax office's
    # address back — the same shape of defect as the access class that was
    # loosening itself because its evidence went missing on rewrite.
    prior = {c: r for c, r in official_sites().items() if r.get("confirmed")}
    t = time.time(); res = []
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for rec in ex.map(lambda j: confirm_official_one(*j), sorted(jobs)):
            if not rec["confirmed"] and rec["county"] in prior:
                rec = dict(prior[rec["county"]], carried_forward=True, rechecked=rec["fetched"], recheck_why=rec["why"])
            res.append(rec)
            print(f"{rec['county']:16s} {'REPLACED by ' + str(rec.get('final')) if rec['confirmed'] else (rec['why'] or '')[:74]}", flush=True)
    out = {"_about": ("The county's own official website, for the counties whose registry address is on a different host. The registry's "
                      "county_site is the address this code started from, which for many counties is the tax office's domain; this file "
                      "records what the address Wikidata states for the county's FIPS actually answered. An address is confirmed only "
                      "because it resolved and its own page names the county, never because Wikidata states it. Nothing was submitted."),
           "user_agent": UA, "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t),
           "counties": sorted(res, key=lambda r: r["county"])}
    os.makedirs(DATA, exist_ok=True)
    with open(OFFICIAL_SITES, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    print(f"  {sum(1 for r in res if r['confirmed'])} of {len(res)} confirmed", flush=True)
    return out


def official_sites() -> dict:
    try:
        with open(OFFICIAL_SITES, encoding="utf-8") as fh:
            return {c["county"]: c for c in json.load(fh)["counties"]}
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- the registry
def merge_read(entry: dict, rec: dict, word: str) -> dict:
    """A re-read's record merged into a county still classed unresearched: a
    clerk page that describes recording and links no search is a finding — the
    index is not online — and a host that refused is recorded as refusing.
    `word` names which pass this was, so the note says what was actually done."""
    # THE ADDRESS A PASS WAS HANDED IS NOT A FINDING. `site` is whatever the
    # caller passed in — for the fourth read that is the registry's own
    # county_site, so taking it here overwrote an address an earlier pass had
    # actually reached with the stale one it started from. Galveston is the case
    # that showed it: the third read asked https://www.galvestoncountytx.gov/
    # (Wikidata's address for its FIPS) and was refused, and the fourth read put
    # the tax-collector directory's https://www.galcotax.com back — which is the
    # TAX OFFICE, and which the prepared records request then printed as the
    # county's site while addressing the county clerk. Only an address this code
    # reached (`site_final`) or one it actually asked (`lead`) may overwrite.
    reached = clean_site(rec.get("site_final") or rec.get("lead"))
    entry["county_site"] = reached or entry.get("county_site")
    entry["clerk_page"] = clean_site(rec.get("clerk_page_final") or rec.get("clerk_page")) or entry.get("clerk_page")
    cands = [dict(c, vendor=vendor_of(c["href"])) for c in rec.get("candidates", [])
             if not NOT_LAND.search(c["href"]) and not NOT_LAND.search(c.get("text") or "")]
    land = [c for c in cands if c.get("vendor") or WORDS.search(c.get("text") or "") or WORDS.search(c["href"])]
    land.sort(key=lambda c: (0 if c.get("vendor") and not HISTORICAL.search(c["href"]) else 1 if c.get("vendor") else 2, c.get("depth", 0)))
    for c in land[:6]:
        entry["evidence"].append({"page": c["page"], "href": c["href"], "text": c.get("text") or ""})
    pick = next((c for c in land if c.get("vendor") and not HISTORICAL.search(c["href"])), None) or (land[0] if land else None)
    if pick:
        v = pick.get("vendor")
        if v:
            key, pat, label, access = next(x for x in VENDORS if x[0] == v)
            entry["provider"], entry["access"] = label, access
        else:
            entry["provider"] = "county-published records search (provider not recognised)"
            entry["access"] = "vendor_unverified"
        entry["search_url"] = unwrap(pick["href"])
    elif rec.get("error"):
        entry["site_note"] = carried(rec["error"])
        entry["next_action"] = ("the county site refused this code and was not asked again; a person's browser, or the prepared records request "
                                "addressed to the clerk")
    else:
        strong = [cp for cp in rec.get("clerk_pages", []) if RECORDING_STRONG.search(" ".join(cp.get("words") or []))]
        if strong:
            entry["access"] = "no_online_index"
            page = strong[0]
            aside = len(rec.get("candidates", [])) - len(land)
            entry["evidence"].append({"page": page.get("final") or page["href"], "href": page["href"],
                                      "text": (f"clerk page read {rec['fetched']}: names {', '.join(page.get('words') or [])}, and no link on the pages read "
                                               f"is a real-property records search"
                                               + (f" ({aside} set aside as court, judicial or public-information links)" if aside > 0 else ""))})
        elif rec.get("clerk_pages"):
            cp = rec["clerk_pages"][0]
            entry["site_note"] = (f"{word} {rec['fetched']}: the clerk's page was read ({cp.get('final') or cp['href']}) and neither links a records "
                                  f"search nor names real-property recording — it names only {', '.join(cp.get('words') or []) or 'none of the words looked for'}")
            entry["next_action"] = (f"open the clerk's page by hand: this code has read it as far as the {word} and it says nothing about real-property "
                                    "recording, which is more likely a page a person has to navigate than an office that does not record")
        else:
            tried = ", ".join(f"{t['url']} -> {t['result']}" for t in rec.get("tried", [])[:5])
            if tried:
                entry["site_note"] = f"{word} {rec['fetched']}: no clerk page found ({tried})"
                # EACH PASS SAYS WHAT IT DID. This used to name the third read
                # and otherwise fall through to the second read's sentence, so
                # the fourth read overwrote the third's finding with "the
                # directory's address is the tax office's" — for counties whose
                # recorded address is their own county domain, which the third
                # read had already fixed. A later pass is strictly more
                # thorough, so its sentence subsumes the earlier one.
                entry["next_action"] = NO_CLERK_LINK.get(word, NO_CLERK_LINK["second read"])
    return entry


def classify(county: str, disc: dict | None, probe_hosts: dict, verified: dict, again: dict | None = None, robots: dict | None = None,
             third: dict | None = None, fourth: dict | None = None) -> dict:
    """One county's registry entry from the evidence on hand. The verified
    file wins on every field it states; the rest is what the pages showed."""
    entry = {"provider": None, "search_url": None, "access": "unresearched", "evidence": []}
    if disc:
        entry["county_site"] = disc.get("site_final") or disc.get("site") or None
        entry["clerk_page"] = disc.get("clerk_page_final") or disc.get("clerk_page") or None
        if disc.get("error"):
            entry["site_note"] = disc["error"]
        cands = [dict(c, vendor=vendor_of(c["href"])) for c in disc.get("candidates", [])
                 if not NOT_LAND.search(c["href"]) and not NOT_LAND.search(c.get("text") or "")]
        land = [c for c in cands if c.get("vendor") or WORDS.search(c.get("text") or "") or WORDS.search(c["href"])]
        land.sort(key=lambda c: (0 if c.get("vendor") and not HISTORICAL.search(c["href"]) else 1 if c.get("vendor") else 2, c.get("depth", 0)))
        for c in land[:6]:
            entry["evidence"].append({"page": c["page"], "href": c["href"], "text": c.get("text") or ""})
        pick = next((c for c in land if c.get("vendor") and not HISTORICAL.search(c["href"])), None) or (land[0] if land else None)
        if pick:
            v = pick.get("vendor")
            if v:
                key, pat, label, access = next(x for x in VENDORS if x[0] == v)
                entry["provider"], entry["access"] = label, access
            else:
                entry["provider"] = "county-published records search (provider not recognised)"
                entry["access"] = "vendor_unverified"
            entry["search_url"] = pick["href"]
    for _rec, _word in ((again, "second read"), (third, "third read"), (fourth, "fourth read")):
        if _rec and entry["access"] == "unresearched":
            merge_read(entry, _rec, _word)
    if county in probe_hosts:
        h = probe_hosts[county]
        entry["provider"] = "GovOS Public Search"
        entry["search_url"] = f"https://{h['host']}/"
        entry["access"] = "robots_disallow"
        entry["evidence"].insert(0, {"page": "data/deeds/publicsearch_hosts.json", "href": f"https://{h['host']}/",
                                     "text": "host resolves and answers 200; robots.txt: Allow /$ Disallow / (checked 2026-09-18 on bexar, dallas, tarrant)"})
    v = verified.get(county) or {}
    for k, val in v.items():
        if k == "evidence":
            entry["evidence"] = list(val) + entry["evidence"]
        else:
            entry[k] = val
    if robots:
        # After the verified merge, so a link stated by hand is read against its host's
        # rule too. apply_robots touches only the two vendor classes and can only make
        # the class stricter, so a hand-verified open or challenged county is untouched.
        apply_robots(entry, robots)
    entry.setdefault("next_action", NEXT.get(entry["access"], NEXT["unresearched"]))
    return entry


def apply_robots(entry: dict, robots: dict) -> dict:
    """What the host's own robots rule says about this county's link, recorded
    as evidence — and, where the rule reaches the link, the class it forces.
    A host with no robots.txt states no rule, which is not the same as the
    vendor's terms having been read."""
    if not entry.get("search_url") or entry.get("access") not in ("vendor_unverified", "vendor_login"):
        return entry
    u = urllib.parse.urlparse(entry["search_url"])
    rec = robots.get(u.netloc.lower())
    r = (rec or {}).get("rules")
    if r:
        here = (u.path or "/") + (f"?{u.query}" if u.query else "")
        ok = path_allowed(r, here)
        rule = "; ".join(f"Disallow: {d}" for d in r["disallow"][:4]) or "no Disallow line"
        entry["evidence"].append({"page": f"https://{rec['host']}/robots.txt", "href": f"https://{rec['host']}/robots.txt",
                                  "text": f"robots.txt read {rec['checked']} ({r['group']} group): {rule} — "
                                          + ("forbids everything" if r["forbids_everything"]
                                             else f"forbids this link's own path ({here})" if not ok
                                             else f"does not forbid this link's own path ({here})")})
        if r["forbids_everything"] or not ok:
            entry["access"] = "robots_disallow"
            entry["next_action"] = NEXT["robots_disallow"]
        else:
            entry["next_action"] = ("the host's robots rule does not forbid retrieval; what remains is the vendor's own terms of use and its "
                                    "search fields, read by hand once, before anything is fetched from it")
    elif rec and rec.get("error"):
        missing = "404" in (rec.get("error") or "")
        entry["evidence"].append({"page": f"https://{rec['host']}/robots.txt", "href": f"https://{rec['host']}/robots.txt",
                                  "text": (f"no robots.txt published (checked {rec['checked']}, 404), so the host states no crawl rule"
                                           if missing else f"robots.txt could not be read {rec['checked']}: {rec['error']} — read as unknown, not as permission")})
        if missing:
            entry["next_action"] = ("the host publishes no robots rule, so nothing there forbids retrieval; what remains is the vendor's own terms "
                                    "of use and its search fields, read by hand once, before anything is fetched from it")
    return entry


def registry() -> dict:
    disc = {}
    try:
        with open(DISCOVERY, encoding="utf-8") as fh:
            disc = {c["county"]: c for c in json.load(fh)["counties"]}
    except (OSError, ValueError):
        pass
    probe = {}
    try:
        with open(PROBE, encoding="utf-8") as fh:
            probe = json.load(fh).get("hosts", {})
    except (OSError, ValueError):
        pass
    again = {}
    try:
        with open(DISCOVERY2, encoding="utf-8") as fh:
            again = {c["county"]: c for c in json.load(fh)["counties"]}
    except (OSError, ValueError):
        pass
    third = {}
    try:
        with open(DISCOVERY3, encoding="utf-8") as fh:
            third = {c["county"]: c for c in json.load(fh)["counties"]}
    except (OSError, ValueError):
        pass
    fourth = {}
    try:
        with open(DISCOVERY4, encoding="utf-8") as fh:
            fourth = {c["county"]: c for c in json.load(fh)["counties"]}
    except (OSError, ValueError):
        pass
    robots = vendor_robots()
    verified = load_yaml(VERIFIED).get("counties", {})
    sites = county_sites()
    official = official_sites()
    out = {"_about": ("Every Texas county's clerk recording office as reachable from here: the official source, the search portal or vendor, "
                      "how it can be accessed, what the index and images cover, fees and restrictions where read, the last successful "
                      "retrieval and the next action. Generated by platform/etl/deeds_clerk.py --registry from data/deeds/discovery.json, "
                      "data/deeds/discovery2.json (the second read of the counties the first left unresearched), data/deeds/discovery3.json (a third read of those still unresearched, started from the address data/deeds/county_sites.json gives for the county's FIPS), data/deeds/discovery4.json (a fourth read, from the sitemap the county's own site publishes), data/deeds/publicsearch_hosts.json, data/deeds/vendor_robots.json (what each vendor host's robots rule permits) and the "
                      "hand-verified facts in data/deeds/clerks_verified.yaml; edit the verified "
                      "file, not this one. Nothing here is a purchase, a login or a message sent."),
           "generated": time.strftime("%Y-%m-%d"), "access_classes": {k: v for k, v in NEXT.items()}, "counties": {}}
    for county, fips in counties():
        e = classify(county, disc.get(county), probe, verified, again.get(county), robots, third.get(county), fourth.get(county))
        read_from = e.pop("county_site", None) or sites.get(county) or None
        e = {"fips": fips, "official_source": f"{county} County Clerk (Local Government Code 192.001: the recorder of real-property instruments)",
             "county_site": read_from, **e}
        o = official.get(county)
        if o and o.get("confirmed"):
            e["official_site"] = o.get("final") or o.get("lead")
            e.setdefault("evidence", []).append(
                {"page": e["official_site"], "href": e["official_site"],
                 "text": (f"the county's own website, read {o['fetched']}: answered {o['status']} and the page names {county} County. "
                          f"county_site above is the address this code started from"
                          + (" (the tax office's domain)" if e["official_site"] != read_from else ""))})
        out["counties"][county] = e
    dump_yaml(REGISTRY, out)
    return out


# ---------------------------------------------------------------- Harris: the clerk's own search, one file number at a time
def _hidden(page: str) -> dict:
    return {m.group(1): html.unescape(m.group(2)) for m in re.finditer(r'<input type="hidden" name="([^"]+)"[^>]*value="([^"]*)"', page)}


class HarrisSearch:
    """The Harris County Clerk's real-property search (cclerk.hctx.net,
    ASP.NET WebForms). One GET for the form, then one POST per lookup; no
    login, no cookie beyond the session the site sets itself. robots.txt
    (read 2026-09-18) disallows /Forms/ only."""

    def __init__(self, pause: float = 1.5):
        self.cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.pause = pause
        self.form = None
        self.last = 0.0

    def _get(self):
        page = self.op.open(urllib.request.Request(HARRIS_RP, headers={"User-Agent": UA}), timeout=60).read().decode("utf-8", "replace")
        self.form = {k: "" for k in re.findall(r'name="(ctl00\$ContentPlaceHolder1\$txt[^"]+)"', page)}
        self.hidden = _hidden(page)
        return page

    def lookup(self, file_no: str | None = None, film_code: str | None = None) -> tuple[str, list]:
        """One lookup = a fresh GET of the search form, then the POST. The
        results page is a DIFFERENT form (its inputs are txtFN, txtDateN …,
        not txtFileNo, txtFrom …), so a POST built from the previous response
        submits empty criteria and returns nothing: measured on 2026-09-18,
        the first lookup of a session hit and every later one returned zero
        rows until this was changed."""
        wait = self.pause - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        self._get()
        form = dict(self.hidden); form.update(self.form)
        if file_no:
            form["ctl00$ContentPlaceHolder1$txtFileNo"] = file_no
        if film_code:
            form["ctl00$ContentPlaceHolder1$txtFilmCd"] = film_code
        form["ctl00$ContentPlaceHolder1$btnSearch"] = "Search"
        data = urllib.parse.urlencode(form).encode()
        r = self.op.open(urllib.request.Request(HARRIS_RP, data=data, headers={"User-Agent": UA, "Referer": HARRIS_RP}), timeout=90)
        self.last = time.time()
        body = r.read().decode("utf-8", "replace")
        self.hidden = _hidden(body) or self.hidden
        return body, parse_harris(body)


def _spans(block: str, prefix: str) -> dict:
    out = {}
    for m in re.finditer(r'<span id="' + re.escape(prefix) + r'(\w+?)">(.*?)</span>', block, re.S):
        out[m.group(1)] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
    return out


def parse_harris(body: str) -> list:
    """Every result row on the page: the spans the ListView prints for row N."""
    rows = []
    ids = sorted({int(m) for m in re.findall(r'ListView1_ctrl(\d+)_lblFileNo"', body)})
    for n in ids:
        pre = f"ctl00_ContentPlaceHolder1_ListView1_ctrl{n}_"
        start = body.find(f'{pre}lblFileNo"')
        end = body.find(f'ctl00_ContentPlaceHolder1_ListView1_ctrl{n + 1}_lblFileNo"')
        block = body[max(0, start - 200):end if end > 0 else len(body)]
        top = _spans(block, pre)
        row = {"file_no": top.get("lblFileNo"), "file_date": top.get("lblFileDate"), "volume": top.get("lblVolNo") or None,
               "page": top.get("lblPageNo") or None, "pages": top.get("lblPgs") or None, "film_code": top.get("lblFilmCode") or top.get("lblFilmCd") or None}
        m = re.search(r'lnkdetailtest"[^>]*>(.*?)</a>', block, re.S)
        row["type"] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip() if m else None
        row["grantors"], row["grantees"] = [], []
        for m in re.finditer(r'<b>(Grantor|Grantee|Trustee)</b>\s*:\s*</td>\s*<td[^>]*>\s*<span id="' + re.escape(pre) + r'lvOR_ctrl\d+_lblNames">(.*?)</span>', block, re.S):
            name = re.sub(r"\s+", " ", html.unescape(m.group(2))).strip()
            {"Grantor": row["grantors"], "Grantee": row["grantees"]}.get(m.group(1), row.setdefault("trustees", [])).append(name)
        legal = {}
        for m in re.finditer(re.escape(pre) + r'lvLegal_ctrl(\d+)_lbl(\w+)">(.*?)</span>', block, re.S):
            k = m.group(2); v = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(3)))).strip()
            if v and k not in ("Desc", "BlockTop", "LotTop", "SecTop", "AbstTop"):
                legal.setdefault(k, []).append(v)
        row["legal"] = {k: (v if len(v) > 1 else v[0]) for k, v in legal.items()}
        rows.append(row)
    return rows


def store_path(county: str) -> str:
    return os.path.join(CAD, f"{county}.instruments.json")


def load_store(county: str) -> tuple[dict, tuple | None]:
    p = store_path(county)
    if os.path.exists(p):
        return cadio.read(p)
    return {"_meta": {"county": county, "records": 0}}, None


def verify_harris(file_no: str = "RP-2019-264879") -> dict:
    s = HarrisSearch()
    body, rows = s.lookup(file_no=file_no)
    ok = any(r.get("file_no") == file_no for r in rows)
    return {"county": "Harris", "checked": time.strftime("%Y-%m-%d"), "search_url": HARRIS_RP, "file_no": file_no, "rows": len(rows),
            "found": ok, "fields_read": sorted(k for k in (rows[0] if rows else {}) if rows and rows[0].get(k) not in (None, [], {})),
            "bytes": len(body)}


def acquire_harris(limit: int = 300, pause: float = 1.5, film: int = 2, cad_dir: str = CAD, retry_missing: bool = False) -> dict:
    """Index rows for the instruments HCAD references on parcels the county
    file carries, newest first, skipping ones already held. Raw pages go to
    cad_local/raw/deeds/harris/index/; parsed rows to Harris.instruments.json."""
    refs_path = os.path.join(cad_dir, "Harris.deeds.json")
    data, _ = cadio.read(refs_path)
    store, st = load_store("Harris")
    if retry_missing:
        for k in [k for k, v in store.items() if not k.startswith("_") and v.get("found") is False]:
            del store[k]
    want, films = [], []
    for key, rec in data.items():
        if key.startswith(("~", "_")):
            continue
        for r in rec.get("refs", []):
            if r.get("instrument") and r["instrument"] not in store:
                want.append((r.get("date") or "", r["instrument"], key))
            elif r.get("id_kind") == "film_code" and len(films) < 50:
                films.append((r.get("date") or "", r["id_raw"], key))
    want.sort(reverse=True)
    seen = set(); queue = []
    for d, inst, key in want:
        if inst not in seen:
            seen.add(inst); queue.append((inst, key, d))
        if len(queue) >= limit:
            break
    rawdir = os.path.join(RAW, "harris", "index"); os.makedirs(rawdir, exist_ok=True)
    s = HarrisSearch(pause=pause)
    got, empty, errors, t0 = 0, 0, [], time.time()
    log = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "queued": len(queue), "pause_seconds": pause}
    for inst, key, d in queue:
        try:
            body, rows = s.lookup(file_no=inst)
        except Exception as e:                                    # noqa: BLE001
            errors.append(f"{inst}: {type(e).__name__}: {str(e)[:80]}")
            if len(errors) >= 5:
                break
            continue
        with open(os.path.join(rawdir, re.sub(r"[^A-Za-z0-9_-]", "_", inst) + ".html"), "w", encoding="utf-8") as fh:
            fh.write(body)
        hit = [r for r in rows if r.get("file_no") == inst]
        if not hit:
            empty += 1
            store[inst] = {"county": "Harris", "source": "cclerk.hctx.net real-property search", "looked_up": inst, "found": False,
                           "rows_on_page": len(rows), "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                           "raw": f"raw/deeds/harris/index/{inst}.html", "index_only": True}
            continue
        r = hit[0]
        store[inst] = {"county": "Harris", "source": "cclerk.hctx.net real-property search", "found": True, "index_only": True,
                       "file_no": r["file_no"], "file_date_raw": r["file_date"], "type_code": r["type"], "volume": r["volume"], "page": r["page"],
                       "pages": r["pages"], "film_code": r["film_code"], "_grantors": r["grantors"], "_grantees": r["grantees"],
                       "_trustees": r.get("trustees") or None, "_legal": r["legal"], "other_rows_on_page": len(rows) - 1,
                       "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "raw": f"raw/deeds/harris/index/{inst}.html",
                       "cad_ref_parcel": key}
        got += 1
    # the film-code rule: does the clerk's Film Code field answer HCAD's seven-character clerk_id
    film_checks = []
    for d, code, key in films[:film]:
        try:
            body, rows = s.lookup(film_code=code)
            film_checks.append({"film_code": code, "rows": len(rows), "file_no": rows[0]["file_no"] if rows else None, "type": rows[0]["type"] if rows else None,
                                "film_code_on_row": rows[0].get("film_code") if rows else None})
            if rows and rows[0].get("file_no"):
                fn = rows[0]["file_no"]
                store.setdefault(fn, {"county": "Harris", "source": "cclerk.hctx.net real-property search (film code lookup)", "found": True, "index_only": True,
                                      "file_no": fn, "file_date_raw": rows[0]["file_date"], "type_code": rows[0]["type"], "volume": rows[0]["volume"],
                                      "page": rows[0]["page"], "pages": rows[0]["pages"], "film_code": rows[0]["film_code"] or code, "_grantors": rows[0]["grantors"],
                                      "_grantees": rows[0]["grantees"], "_legal": rows[0]["legal"], "looked_up_film_code": code,
                                      "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "cad_ref_parcel": key})
        except Exception as e:                                    # noqa: BLE001
            film_checks.append({"film_code": code, "error": f"{type(e).__name__}: {str(e)[:80]}"})
    meta = store.get("_meta", {})
    meta.update({"county": "Harris", "source": HARRIS_RP, "records": sum(1 for k in store if not k.startswith("_")),
                 "found": sum(1 for k, v in store.items() if not k.startswith("_") and v.get("found")),
                 "not_found": sum(1 for k, v in store.items() if not k.startswith("_") and v.get("found") is False),
                 "index_only": True, "images": "not retrieved: the clerk serves copies through a copy-order flow that is a person's decision",
                 "last_run": dict(log, got=got, empty=empty, errors=errors, film_checks=film_checks, seconds=round(time.time() - t0)),
                 "licence": ("public record: the county clerk's real-property index (Local Government Code 191, 192; Property Code 11, 13); "
                             "parties and legal descriptions are held under private keys and never rendered")})
    store["_meta"] = meta
    cadio.write(store_path("Harris"), store, st)
    return meta["last_run"] | {"records": meta["records"], "found": meta["found"], "not_found": meta["not_found"]}


# ---------------------------------------------------------------- report and requests
def report(dest: str = REPORT) -> str:
    reg = load_yaml(REGISTRY)
    cs = reg.get("counties", {})
    by = {}
    for c, e in cs.items():
        by.setdefault(e.get("access", "unresearched"), []).append(c)
    lines = ["# County clerk recording offices — the registry, county by county", "",
             "Generated by `platform/etl/deeds_clerk.py --report` from `data/deeds/clerks.yaml`. Every county's clerk is the official recorder of real-property instruments; the table says where each one's index can be searched, how it can be reached from here, what was actually retrieved, and the next action. Nothing here is a purchase, a login, or a message sent; a records request is prepared under `records_requests/deeds/` and sent only by a person.", "",
             "| Access class | Counties | What it means |", "|---|---:|---|"]
    for k, why in NEXT.items():
        lines.append(f"| {k} | {len(by.get(k, []))} | {why} |")
    lines += ["", "| County | Provider / search | Access | Index from | Images | Last retrieval | Next action |", "|---|---|---|---|---|---|---|"]
    for c, e in cs.items():
        prov = e.get("provider") or "—"
        url = e.get("search_url")
        prov = f"[{prov}]({url})" if url else prov
        lines.append(f"| {c} | {prov} | {e.get('access')} | {e.get('index_from') or '—'} | {e.get('images') or '—'} | {e.get('last_successful_retrieval') or '—'} | {e.get('next_action') or ''} |")
    txt = "\n".join(lines) + "\n"
    with open(dest, "w", encoding="utf-8") as fh:
        fh.write(txt)
    return dest


REQUEST = """PUBLIC INFORMATION ACT REQUEST — REAL PROPERTY RECORDS INDEX (BULK EXTRACT)
County: {county} County, Texas
Office: {county} County Clerk
County site: {site}
Records search reachable from here: {search} ({access})
Prepared: {today}
Prepared by ACRE AI for submission by a person. NOT SENT.

---

To the Public Information Officer, {county} County Clerk:

First, a simpler question: if your office already sells a copy of its
recorded documents and indexes — on a thumb drive or other media — together
with periodic updates (weekly or monthly), please send the price, what the copy
contains (years covered, index file format, image format) and how updates are
delivered. I may prefer to buy that product, and if so this request can be
set aside.

Otherwise, under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting an electronic copy of the county clerk's real property records
INDEX in the native electronic form your recording system already produces —
the grantor/grantee index of Official Public Records (Local Government Code
193.003 and Property Code 11.004), as a delimited text, CSV or database
extract, for the years the index exists electronically.

For each recorded instrument, where your system keeps it, the index row:
  - the instrument (file/document) number, and the volume and page where used
  - the recording (file) date and time
  - the instrument type code and its description
  - the grantor and grantee names as indexed
  - the legal description fields as indexed (subdivision, abstract, survey,
    lot, block, section, tract, acreage, condominium unit)
  - the number of pages, and any related-document references the index holds

I am requesting EXISTING RECORDS in the form they are kept; I am not asking
your office to create a new report or to image documents. If the index is
published in bulk under a data-sales or subscription agreement, please send
that agreement and its fee schedule so it can be reviewed before any purchase
— this request is for the public index, and a quotation of any charge under
Section 552.261 is requested before work is done that would incur one.

On charges: Local Government Code 118.011(e), as amended in 2025 (SB 1547),
provides that a non-paper copy of a record the clerk maintains, including real
property records, is charged under Government Code 552.231 and 552.262. Please
send the written itemized estimate described in Government Code 552.2615
before any work is done; if the document images can be copied in their native
format as well, please quote them as a separate line.

If any part of the index is withheld, please identify the exception relied on.
Please treat this as a request for records already held; questions about
format can be answered by describing what your system exports.

Thank you,

[name]
[organisation]
[email] · [telephone]
"""


def bulk_targets(path: str = BULK_TARGETS) -> set:
    """County names, one per line; blank lines and # comments ignored. No file, no targets."""
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as fh:
        return {ln.split("#")[0].strip() for ln in fh if ln.split("#")[0].strip()}


def _same_but_date(path: str, text: str) -> bool:
    """True when the letter on disk differs from `text` only in its Prepared date, so a re-run
    does not re-date every letter already drafted."""
    if not os.path.exists(path):
        return False
    with open(path, encoding="utf-8") as fh:
        old = fh.read()
    strip = lambda t: re.sub(r"^Prepared: .*$", "", t, count=1, flags=re.M)
    return strip(old) == strip(text)


def requests(dest_dir: str = REQUESTS) -> list:
    reg = load_yaml(REGISTRY)
    os.makedirs(dest_dir, exist_ok=True)
    written = []
    today = time.strftime("%Y-%m-%d")
    bulk = bulk_targets()
    for c, e in reg.get("counties", {}).items():
        why = e.get("access")
        if why not in ("browser_challenge", "robots_disallow", "vendor_login", "no_online_index"):
            if c not in bulk:
                continue
            why = f"bulk copy wanted ({why})"
        p = os.path.join(dest_dir, f"{c.lower().replace(' ', '_')}_recording_index_request.txt")
        text = REQUEST.format(county=c, site=e.get("official_site") or e.get("county_site") or "—", search=e.get("search_url") or "—", access=e.get("access"), today=today)
        if not _same_but_date(p, text):
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text)
        written.append((c, why, p))
    man = [f"# Recording-index requests — dispatch manifest", "",
           f"Generated {today} by `platform/etl/deeds_clerk.py --requests`. Nothing here has been sent; a person sends a request and records the reply in `data/deeds/clerks_verified.yaml`. A request is prepared only where the clerk's index cannot be retrieved from here by automated means the site permits: a bot challenge, a robots rule, a vendor login, or an office that publishes no online index at all. A county named in `data/deeds/bulk_copy_targets.txt` gets one too, whatever its access, because a bulk copy of its index is wanted.", "",
           "| County | Why | Request |", "|---|---|---|"]
    for c, a, p in written:
        man.append(f"| {c} | {a} | `{os.path.relpath(p, ROOT)}` |")
    with open(os.path.join(dest_dir, "DISPATCH_MANIFEST.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(man) + "\n")
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--discover", action="store_true")
    ap.add_argument("--again", action="store_true", help="read again only the counties the registry still classes unresearched (data/deeds/discovery2.json)")
    ap.add_argument("--fourth", action="store_true", help="read the still-unresearched counties from the sitemap their own site publishes (data/deeds/discovery4.json)")
    ap.add_argument("--third", action="store_true", help="read the still-unresearched counties once more, starting from the address data/deeds/county_sites.json gives for their FIPS (data/deeds/discovery3.json)")
    ap.add_argument("--sites", action="store_true", help="refresh data/deeds/county_sites.json from the Wikidata Query Service (an address to try, joined on FIPS)")
    ap.add_argument("--official", action="store_true", help="read the county's own address where the registry's is on another host, and record whether it answers as that county (data/deeds/official_sites.json)")
    ap.add_argument("--only", help="comma-separated counties for --again or --third")
    ap.add_argument("--vendors", action="store_true", help="read robots.txt once for every vendor host in the registry (data/deeds/vendor_robots.json)")
    ap.add_argument("--registry", action="store_true")
    ap.add_argument("--verify")
    ap.add_argument("--acquire")
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--pause", type=float, default=1.5)
    ap.add_argument("--retry-missing", action="store_true", help="look up again the instruments an earlier run recorded as not found")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--requests", action="store_true")
    a = ap.parse_args()
    only = [c.strip() for c in a.only.split(",")] if a.only else None
    if a.again:
        d = discover_again(only)
        print(len(d["counties"]), "counties read again;",
              sum(1 for c in d["counties"] if c["candidates"]), "with a records-search link,",
              sum(1 for c in d["counties"] if c.get("clerk_names_recording") and not c["candidates"]), "whose clerk page names recording and links none,",
              sum(1 for c in d["counties"] if c.get("error")), "carried forward as refused")
    elif a.discover and a.fourth:
        d = discover_fourth(only)
        print(len(d["counties"]), "counties read a fourth time;",
              sum(1 for c in d["counties"] if c["candidates"]), "with a records-search link,",
              sum(1 for c in d["counties"] if c.get("clerk_names_recording") and not c["candidates"]), "whose clerk page names recording and links none,",
              sum(1 for c in d["counties"] if c.get("sitemap_declared")), "whose robots.txt declared the sitemap,",
              sum(1 for c in d["counties"] if c.get("error")), "carried forward as refused")
    elif a.discover and a.third:
        d = discover_third(only)
        print(len(d["counties"]), "counties read a third time;",
              sum(1 for c in d["counties"] if c["candidates"]), "with a records-search link,",
              sum(1 for c in d["counties"] if c.get("clerk_names_recording") and not c["candidates"]), "whose clerk page names recording and links none,",
              sum(1 for c in d["counties"] if c.get("error")), "carried forward as refused;",
              len(d["skipped_no_lead"]), "with no address in the crosswalk")
    elif a.discover:
        d = discover(); print(len(d["counties"]), "counties read")
    if a.sites:
        cs = fetch_county_sites()
        print(len(cs["counties"]), "counties with an official-website statement ->", COUNTY_SITES)
    if a.official:
        o = confirm_official_sites(only=only)
        print(sum(1 for r in o["counties"] if r["confirmed"]), "of", len(o["counties"]), "county addresses confirmed ->", OFFICIAL_SITES)
    if a.vendors:
        v = probe_vendors()
        forb = sum(1 for h in v["hosts"] if (h.get("rules") or {}).get("forbids_everything"))
        print(len(v["hosts"]), "vendor hosts read;", forb, "forbid everything;",
              sum(1 for h in v["hosts"] if h.get("error")), "could not be read")
    if a.registry:
        r = registry()
        from collections import Counter
        print(Counter(e["access"] for e in r["counties"].values()))
    if a.verify:
        if a.verify != "Harris":
            raise SystemExit("only Harris has a verified automated lookup; other counties are classified from their pages")
        print(json.dumps(verify_harris(), indent=1))
    if a.acquire:
        if a.acquire != "Harris":
            raise SystemExit("only Harris has an acquisition path here")
        print(json.dumps(acquire_harris(a.limit, a.pause, retry_missing=a.retry_missing), indent=1)[:3000])
    if a.report:
        print(report())
    if a.requests:
        w = requests(); print(len(w), "requests prepared (not sent)")


if __name__ == "__main__":
    main()
