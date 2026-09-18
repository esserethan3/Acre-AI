#!/usr/bin/env python3
"""
deeds_clerk — the county clerks' recording offices for all 254 counties: where
each one's real-property index and images are, how they can be reached from
here, what was actually retrieved, and what to do next.
    python3 platform/etl/deeds_clerk.py --discover                 # read each county's own site and its clerk page for a records search (data/deeds/discovery.json)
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
PROBE = os.path.join(DATA, "publicsearch_hosts.json")
VERIFIED = os.path.join(DATA, "clerks_verified.yaml")
REGISTRY = os.path.join(DATA, "clerks.yaml")
REPORT = os.path.join(ROOT, "platform", "docs", "deeds-registry.md")
REQUESTS = os.path.join(ROOT, "records_requests", "deeds")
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
NOT_LAND = re.compile(r"idocket|Odyssey|JudicialOnline|BondSearch|JailingSearch|courtcalendar|criminal|/Portal/?$|mycusthelp|taxdeed|texaslawhelp|efile|Judicial", re.I)
HISTORICAL = re.compile(r"kofilequicklinks", re.I)
NEXT = {"public_index_search": "index rows by instrument number for the parcels' CAD-referenced instruments (deeds_clerk --acquire); the copy-order terms before any image",
        "browser_challenge": "a person's browser session, or the prepared records request for a bulk index extract",
        "robots_disallow": "the prepared records request for a bulk index extract; a person may use the site by hand",
        "vendor_login": "read the vendor's terms; register only with authorization; nothing automated",
        "vendor_unverified": "open the search by hand once, read its terms and its fields, then classify",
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


# ---------------------------------------------------------------- the registry
def classify(county: str, disc: dict | None, probe_hosts: dict, verified: dict) -> dict:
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
    entry.setdefault("next_action", NEXT.get(entry["access"], NEXT["unresearched"]))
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
    verified = load_yaml(VERIFIED).get("counties", {})
    sites = county_sites()
    out = {"_about": ("Every Texas county's clerk recording office as reachable from here: the official source, the search portal or vendor, "
                      "how it can be accessed, what the index and images cover, fees and restrictions where read, the last successful "
                      "retrieval and the next action. Generated by platform/etl/deeds_clerk.py --registry from data/deeds/discovery.json, "
                      "data/deeds/publicsearch_hosts.json and the hand-verified facts in data/deeds/clerks_verified.yaml; edit the verified "
                      "file, not this one. Nothing here is a purchase, a login or a message sent."),
           "generated": time.strftime("%Y-%m-%d"), "access_classes": {k: v for k, v in NEXT.items()}, "counties": {}}
    for county, fips in counties():
        e = classify(county, disc.get(county), probe, verified)
        e = {"fips": fips, "official_source": f"{county} County Clerk (Local Government Code 192.001: the recorder of real-property instruments)",
             "county_site": e.pop("county_site", None) or sites.get(county) or None, **e}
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

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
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

If any part of the index is withheld, please identify the exception relied on.
Please treat this as a request for records already held; questions about
format can be answered by describing what your system exports.

Thank you,

[name]
[organisation]
[email] · [telephone]
"""


def requests(dest_dir: str = REQUESTS) -> list:
    reg = load_yaml(REGISTRY)
    os.makedirs(dest_dir, exist_ok=True)
    written = []
    today = time.strftime("%Y-%m-%d")
    for c, e in reg.get("counties", {}).items():
        if e.get("access") not in ("browser_challenge", "robots_disallow", "vendor_login"):
            continue
        p = os.path.join(dest_dir, f"{c.lower().replace(' ', '_')}_recording_index_request.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(REQUEST.format(county=c, site=e.get("county_site") or "—", search=e.get("search_url") or "—", access=e.get("access"), today=today))
        written.append((c, e.get("access"), p))
    man = [f"# Recording-index requests — dispatch manifest", "",
           f"Generated {today} by `platform/etl/deeds_clerk.py --requests`. Nothing here has been sent; a person sends a request and records the reply in `data/deeds/clerks_verified.yaml`. A request is prepared only where the clerk's index cannot be retrieved from here by automated means the site permits: a bot challenge, a robots rule, or a vendor login.", "",
           "| County | Why | Request |", "|---|---|---|"]
    for c, a, p in written:
        man.append(f"| {c} | {a} | `{os.path.relpath(p, ROOT)}` |")
    with open(os.path.join(dest_dir, "DISPATCH_MANIFEST.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(man) + "\n")
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--discover", action="store_true")
    ap.add_argument("--registry", action="store_true")
    ap.add_argument("--verify")
    ap.add_argument("--acquire")
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--pause", type=float, default=1.5)
    ap.add_argument("--retry-missing", action="store_true", help="look up again the instruments an earlier run recorded as not found")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--requests", action="store_true")
    a = ap.parse_args()
    if a.discover:
        d = discover(); print(len(d["counties"]), "counties read")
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
