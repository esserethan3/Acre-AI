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
import html, json, os, re, ssl, sys, time
import urllib.error, urllib.parse, urllib.request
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
_last: dict = {}

# Words that make a LINK worth following from a tax-office page.
FOLLOW = re.compile(r"delinq|tax\s*roll|taxroll|tax\s*file|data\s*file|download|bulk|export|"
                    r"open\s*data|reports?\b|records|current\s*and\s*prior|weekly|monthly|"
                    r"tax\s*office|property\s*tax|tax\s*sale|struck.?off|statement", re.I)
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
    wait = MIN_INTERVAL_S - (time.time() - _last.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.time()


def get(u: str, timeout: int = 45) -> tuple:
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


def head(u: str, timeout: int = 25) -> dict:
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


def probe(county: str, site: str, *, max_pages: int = MAX_PAGES) -> dict:
    """One county. Returns a lead record; never raises."""
    out = {"county": county, "site": site, "checked": date.today().isoformat(),
           "classification": "NO_SIGNAL", "pages_read": 0, "blocked": [], "files": [],
           "arcgis": [], "arcgis_unrelated": [], "ftp": [], "portals": [], "sale_only": [],
           "vendor_hints": [], "notes": []}
    if not site:
        out["classification"] = "NO_SIGNAL"
        out["notes"].append("no collector website in the Comptroller directory")
        return out
    queue, seen, budget = list(_entry_points(site)), set(), max_pages
    root_host = urllib.parse.urlparse(site).netloc.lower().replace("www.", "")
    depth = {u: 0 for u in queue}
    hints, found_files, sale_hits = set(), {}, []
    while queue and budget > 0:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        st, body, final = get(u)
        budget -= 1
        if st in (401, 403, 407, 429):
            out["blocked"].append({"url": u, "status": st})
            # An edge that refuses one path refuses them all; stop knocking.
            if st in (403, 401) and urllib.parse.urlparse(u).netloc.lower().endswith(root_host):
                out["notes"].append(f"host refuses this environment (HTTP {st}); not bypassed, "
                                    f"and no further paths tried")
                break
            continue
        if st != 200 or not body:
            continue
        out["pages_read"] += 1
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
            h = urllib.parse.urlparse(href).netloc.lower().replace("www.", "")
            if h and h != root_host:
                if any(re.search(p, href, re.I) for k, p in VENDOR_HINTS if k != "custom_arcgis"):
                    out["portals"].append(a)
                    hints |= set(vendor_hints(href))
                continue
            if SALE.search(label) and not STRONG.search(label):
                sale_hits.append(a)
            if depth.get(u, 0) < 1 and FOLLOW.search(label) and href not in seen:
                depth[href] = depth.get(u, 0) + 1
                queue.append(href)
    for href, a in list(found_files.items())[:40]:
        a = dict(a, **head(href))
        a["strong"] = bool(STRONG.search(f"{href} {a['text']}"))
        out["files"].append(a)
    out["sale_only"] = sale_hits[:12]
    out["vendor_hints"] = sorted(hints)
    out["classification"] = classify(out)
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
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(leads, fh, indent=1, sort_keys=True)
        fh.write("\n")


def summarise(rec: dict) -> str:
    bits = [f"{rec['classification']:<17} {rec['county']:<12} pages={rec['pages_read']}"]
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
