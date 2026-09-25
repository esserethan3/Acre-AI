"""
clerk_contacts — a mailing list for the county clerks' recording offices: the
email address (and phone) each county publishes for its county clerk, read from
the county's own pages.

    python3 platform/etl/clerk_contacts.py            # data/deeds/clerk_contacts.csv
    python3 platform/etl/clerk_contacts.py --reviews  # re-apply data/deeds/clerk_contacts_reviewed.yaml to the CSV, no fetching

For every county in data/deeds/clerks.yaml:
    1. the clerk page the registry holds (or, where it holds none, the county
       site's own link whose text names the County Clerk);
    2. every email the page shows — mailto links, printed addresses and
       Cloudflare-protected addresses (data-cfemail), decoded;
    3. where the page shows none, up to three same-site pages it links as
       contact / staff / directory, read the same way.
Each address is scored from its own evidence: "clerk" in the address or in the
text around it, "district clerk" or another office named instead, the county's
own domain. The best is written as clerk_email with a confidence:
    clerk        the address, or the text beside it, names the county clerk
    county       a county-domain address on the clerk's page, not itself named for the clerk
    other        an address on the page with nothing tying it to the clerk
    none         no address found (the phone, if any, is still written)
data/deeds/clerks_verified.yaml wins where a clerk's own correspondence gave an
address, and data/deeds/clerk_contacts_reviewed.yaml (a hand review: a deputy's
address in the clerk's office counts) is applied last. Nothing is sent to anyone; this only reads public pages.
"""
from __future__ import annotations
import concurrent.futures as cf, csv, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REG = os.path.join(ROOT, "data", "deeds", "clerks.yaml")
VERIFIED = os.path.join(ROOT, "data", "deeds", "clerks_verified.yaml")
OUT = os.path.join(ROOT, "data", "deeds", "clerk_contacts.csv")
REVIEWED = os.path.join(ROOT, "data", "deeds", "clerk_contacts_reviewed.yaml")
LOCATED = os.path.join(ROOT, "data", "deeds", "clerk_contacts_located.csv")
OCA = os.path.join(ROOT, "data", "deeds", "oca_county_clerks_2025.json")
COLS = ["county", "fips", "clerk_email", "also_email", "confidence", "why", "oca_clerk", "oca_clerk_email", "other_emails", "phone", "mailing_address", "contact_form", "source_page", "status"]
FOOTER = re.compile(r"(Useful Links|Nondiscrimination|Disclaimer|Copyright|All rights reserved)\W*$", re.I)
UA = "Mozilla/5.0 (X11; Linux x86_64) AcreAI-research/1.0 (county clerk contact list)"

EMAIL = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")
PHONE = re.compile(r"\(?\b(\d{3})\)?[\s.\-]*(\d{3})[\s.\-]+(\d{4})\b")
JUNK = re.compile(r"\.(png|jpe?g|gif|svg|webp|css|js)$|^(webmaster|noreply|no-reply|donotreply|example|info@example|user|name|email|your)", re.I)
VENDOR = re.compile(r"(govos|tylertech|kofile|lgsonline|revize|civicplus|granicus|wix|sentry|squarespace|godaddy|example|domain|wordpress|google|facebook|pdfsearch|smartgov|ssl|w3\.org|cscglobal|simplifile|erecording|epnrecording|ereceipt|indigital|txcourts|state\.tx\.us|texas\.gov$|sos\.)", re.I)
FREEMAIL = re.compile(r"@(gmail|yahoo|hotmail|outlook|aol|att|sbcglobal|icloud|live)\.", re.I)
OTHER_LOCAL = re.compile(r"^ap@|purchas|^it@|itdept|helpdesk|support|website|collection|pastdue|gis|webmaster|animal|road|bridge|jdge|judge|tax|sheriff|treas|audit|elect|vote|dist|jp\d|justice|comm(iss)?|pct|attorney|da@|sheriff|hr@|payroll|extension|library|dps|appraisal|adult|juvenile|probation", re.I)
FORM = re.compile(r"ezFRMhead|Reason for Inquiry|Your Email<span", re.I)
ADDR = re.compile(r"((?:P\.?\s?O\.?\s?Box\s+\d+|\d{1,6}\s+[A-Za-z0-9.' ]{2,40}?(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Drive|Dr\.?|Boulevard|Blvd\.?|Highway|Hwy\.?|Lane|Ln\.?|Square|Sq\.?|Main|Plaza|Loop|Way)\b)[^|]{0,80}?,?\s*(?:TX|Texas)\.?,?\s+7\d{4}(?:-\d{4})?)")
OTHER_OFFICE = re.compile(r"district clerk|tax assessor|tax office|treasurer|auditor|sheriff|judge|commissioner|appraisal|attorney|extension|elections|justice of the peace|constable|library|emergency|911|human resources|veterans", re.I)
CLERK_TXT = re.compile(r"county\s*(?:&|and)?\s*(?:district\s*)?clerk|county-clerk|countyclerk|clerk", re.I)
CONTACT_LINK = re.compile(r"contact|staff|directory|about|personnel|employees", re.I)


def fetch(url: str, timeout: int = 25) -> tuple[str, str]:
    last = None
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.geturl(), r.read(800000).decode("utf-8", "replace")
        except urllib.error.HTTPError:
            raise
        except Exception as ex:          # a timeout or a dropped connection is tried once more
            last = ex
            time.sleep(2)
    raise last


def cf_decode(hexs: str) -> str:
    key = int(hexs[:2], 16)
    return "".join(chr(int(hexs[i:i + 2], 16) ^ key) for i in range(2, len(hexs), 2))


def text_of(page: str) -> str:
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.I | re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def links(base: str, page: str) -> list:
    out = []
    for m in re.finditer(r'<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.I | re.S):
        href = html.unescape(m.group(1).strip())
        if href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        out.append((urllib.parse.urljoin(base, href), re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()))
    return out


def host(u: str) -> str:
    h = (urllib.parse.urlparse(u or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def emails_on(page: str) -> list:
    """(email, context) for every address the page shows, context being the
    visible text around it."""
    found = []
    for m in re.finditer(r'data-cfemail="([0-9a-fA-F]+)"', page):
        try:
            e = cf_decode(m.group(1))
            if EMAIL.fullmatch(e):
                found.append((e, m.start()))
        except ValueError:
            pass
    for m in re.finditer(r'href=["\']mailto:([^"\'?]+)', page, re.I):
        e = urllib.parse.unquote(html.unescape(m.group(1))).strip()
        if EMAIL.fullmatch(e):
            found.append((e, m.start()))
    for m in EMAIL.finditer(html.unescape(page)):
        found.append((m.group(0), m.start()))
    out, seen = [], set()
    flat = html.unescape(page)
    for e, pos in found:
        k = e.lower().strip(".")
        if k in seen or JUNK.search(k) or VENDOR.search(k.split("@", 1)[1]):
            continue
        seen.add(k)
        ctx = text_of(flat[max(0, pos - 600): pos + 400])[-400:]
        out.append((k, ctx))
    return out


def score(email: str, ctx: str, county_hosts: set) -> tuple[int, str]:
    local, dom = email.split("@", 1)
    s, why = 0, []
    dom_county = any(dom == h or dom.endswith("." + h) or h.endswith("." + dom) for h in county_hosts if h)
    if dom_county or re.search(r"\.tx\.us$|\.gov$", dom):
        s += 2; why.append("county domain")
    if re.search(r"clerk", local, re.I) and not re.search(r"dist", local, re.I):
        s += 5; why.append("address names the clerk")
    elif re.search(r"dist.*clerk|dc@|districtclerk", local, re.I):
        s -= 4; why.append("address names the district clerk")
    elif OTHER_LOCAL.search(local + "@"):
        s -= 3; why.append("address names another office")
    if FREEMAIL.search(email):
        s -= 1; why.append("personal mail service")
    near = ctx[-220:]
    if FOOTER.search(ctx[-90:].split("<a")[0].strip() or ctx[-90:]):
        return s - 6, "; ".join(why + ["a site-footer address"])
    if re.search(r"county\s*clerk|county\s*(?:&|and)\s*district\s*clerk", near, re.I):
        s += 3; why.append("text beside it names the county clerk")
    elif OTHER_OFFICE.search(near) and not CLERK_TXT.search(near):
        s -= 3; why.append("text beside it names another office")
    return s, "; ".join(why)


def phones_on(txt: str) -> list:
    out = []
    for m in PHONE.finditer(txt):
        a, b, c = m.groups()
        if a[0] in "01":
            continue
        ctx = txt[max(0, m.start() - 60): m.start()].lower()
        if "fax" in ctx[-20:]:
            continue
        p = f"({a}) {b}-{c}"
        if p not in out:
            out.append(p)
    return out


HUB = re.compile(r"department|offices|elected|officials|government|directory|county services|services", re.I)
GUESS = ("county-clerk", "countyclerk", "departments/county-clerk", "government/county-clerk", "county-clerk/", "cc")


def _clerk_link(final: str, page: str, site_dom: str) -> tuple[str | None, str | None]:
    best = None
    for u, t in links(final, page):
        if not host(u).endswith(site_dom) or re.search(r"facebook|twitter|instagram|youtube|linkedin", host(u)):
            continue
        if re.search(r"county\s*clerk", t, re.I) or re.search(r"county[._-]?clerk", u, re.I):
            if not re.search(r"district", t, re.I):
                return u, None
            best = best or u
    return None, best


def find_clerk_page(site: str) -> str | None:
    """The county site's own link to its County Clerk: on the home page, else
    one step into the site's departments / offices / officials pages, else a
    common path that answers with a page naming the county clerk."""
    try:
        final, page = fetch(site)
    except Exception:
        return None
    site_dom = ".".join(host(final).split(".")[-2:])
    hit, fallback = _clerk_link(final, page, site_dom)
    if hit:
        return hit
    hubs = []
    for u, t in links(final, page):
        if HUB.search(t) and host(u).endswith(site_dom) and u not in hubs:
            hubs.append(u)
    for u in hubs[:5]:
        try:
            f2, p2 = fetch(u)
        except Exception:
            continue
        hit, fb = _clerk_link(f2, p2, site_dom)
        if hit:
            return hit
        fallback = fallback or fb
    root = f"{urllib.parse.urlparse(final).scheme}://{urllib.parse.urlparse(final).netloc}/"
    for g in GUESS:
        try:
            f3, p3 = fetch(root + g)
        except Exception:
            continue
        if re.search(r"county\s*clerk", text_of(p3)[:4000], re.I):
            return f3
    return fallback


def one(county: str, e: dict) -> dict:
    row = {"county": county, "fips": e.get("fips", ""), "clerk_email": "", "also_email": "", "confidence": "none", "why": "",
           "other_emails": "", "phone": "", "mailing_address": "", "contact_form": "", "source_page": "", "status": ""}
    hosts = {host(e.get("county_site")), host(e.get("official_site")), host(e.get("clerk_page"))}
    page_url = e.get("clerk_page")
    if not page_url:
        tried = []
        for s in (e.get("official_site"), e.get("county_site")):
            if not s:
                continue
            u = urllib.parse.urlparse(s)
            for cand in (f"{u.scheme}://{u.netloc}/", s):
                # a tax-office host is skipped when the county's own site is known
                tax_host = bool(re.search(r"tax", u.netloc, re.I))
                if cand in tried or (tax_host and e.get("official_site") and s != e.get("official_site")):
                    continue
                tried.append(cand)
                page_url = find_clerk_page(cand)
                if page_url:
                    break
            if page_url:
                break
    if not page_url:
        row["status"] = "no clerk page found on the county's site"
        return row
    pages = [page_url]
    cands, phones, read = [], [], []
    for i, u in enumerate(pages):
        try:
            final, page = fetch(u)
        except Exception as ex:
            if i == 0:
                row["status"] = f"clerk page did not load ({type(ex).__name__})"
                row["source_page"] = u
            continue
        read.append(final)
        hosts.add(host(final))
        cands += [(em, ctx, final, i) for em, ctx in emails_on(page)]
        if i == 0:
            txt = text_of(page)
            phones = phones_on(txt)
            k = txt.lower().find("county clerk")
            m = ADDR.search(txt[k:] if k >= 0 else txt) or ADDR.search(txt)
            row["mailing_address"] = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
            row["contact_form"] = final if FORM.search(page) else ""
            if not cands:
                extra = [lu for lu, t in links(final, page) if CONTACT_LINK.search(t) and host(lu) == host(final)]
                for lu in extra[:3]:
                    if lu not in pages:
                        pages.append(lu)
        if cands and i >= 1:
            break
    row["source_page"] = read[0] if read else page_url
    row["phone"] = phones[0] if phones else ""
    if not cands:
        row["status"] = row["status"] or ("contact form only — the clerk page publishes no address" if row.get("contact_form") else "no email on the clerk page or its contact pages")
        return row
    def graded(em, ctx, src, i):
        s, why = score(em, ctx, hosts)
        named = "names the clerk" in why or "names the county clerk" in why
        if named and "district" not in why and s >= 3:
            conf = "clerk"
        elif s >= 2 and i == 0 and "another office" not in why:
            conf = "county"          # a county address on the clerk's own page, not itself named for the clerk
        else:
            conf = "other"
        if i > 0:
            why = (why + "; " if why else "") + "on a linked contact page"
        return {"clerk": 2, "county": 1, "other": 0}[conf], s, conf, why, em, src
    scored = sorted((graded(*c) for c in cands), key=lambda x: (-x[0], -x[1]))
    rank, s, conf, why, em, src = scored[0]
    row["other_emails"] = " ".join(x[4] for x in scored[1:6])
    if conf == "other":
        # nothing ties any address to the clerk: none is offered as the clerk's
        row["other_emails"] = " ".join(x[4] for x in scored[:6])
        row["status"] = "addresses found, none tied to the clerk — check by hand"
        return row
    row["clerk_email"], row["why"], row["source_page"], row["confidence"] = em, why, src, conf
    row["status"] = "found"
    return row


def main() -> None:
    reg = yaml.safe_load(open(REG, encoding="utf-8"))["counties"]
    ver = (yaml.safe_load(open(VERIFIED, encoding="utf-8")) or {}).get("counties", {})
    rows = {}
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(one, c, e): c for c, e in reg.items()}
        for f in cf.as_completed(futs):
            c = futs[f]
            try:
                rows[c] = f.result()
            except Exception as err:
                rows[c] = {"county": c, "fips": reg[c].get("fips", ""), "clerk_email": "", "confidence": "none", "why": "",
                           "other_emails": "", "phone": "", "source_page": reg[c].get("clerk_page") or "", "status": f"error {type(err).__name__}"}
    # a second, unhurried pass over the counties whose pages did not answer the first time
    for c in sorted(rows):
        if rows[c]["status"].startswith(("clerk page did not load", "no clerk page", "error")):
            time.sleep(1)
            try:
                again = one(c, reg[c])
            except Exception:
                continue
            if again["clerk_email"] or again["phone"] or again["contact_form"] or not again["status"].startswith(rows[c]["status"][:15]):
                rows[c] = again
    for c, v in ver.items():
        m = EMAIL.search(" ".join(str(x) for x in (v.get("contact"), v.get("clerk_email")) if x))
        if m and c in rows:
            r = rows[c]
            if r["clerk_email"] and r["clerk_email"] != m.group(0).lower():
                r["other_emails"] = (r["clerk_email"] + " " + r["other_emails"]).strip()
            r.update(clerk_email=m.group(0).lower(), confidence="clerk", why="given in the clerk's own correspondence (clerks_verified.yaml)", status="found")
    apply_reviews(rows)
    fill_gaps(rows)
    write(rows)
    from collections import Counter
    print(Counter(r["confidence"] for r in rows.values()), f"{time.time() - t0:.0f}s", OUT)


def apply_reviews(rows: dict) -> None:
    """The hand review, applied last: `use` writes the reviewed addresses (the
    first as clerk_email, the rest as also_email); `reject` clears a pick the
    reviewer found is not the clerk's office and keeps it among other_emails."""
    try:
        rev = (yaml.safe_load(open(REVIEWED, encoding="utf-8")) or {}).get("counties", {})
    except OSError:
        return
    for c, d in rev.items():
        r = rows.get(c)
        if not r:
            continue
        if d.get("use"):
            use = [u.lower() for u in d["use"]]
            if r.get("clerk_email") and r["clerk_email"] not in use:
                r["other_emails"] = (r["clerk_email"] + " " + r.get("other_emails", "")).strip()
            r.update(clerk_email=use[0], also_email=" ".join(use[1:]), confidence="reviewed",
                     why=f"hand review: {d.get('note', '')}", status="found")
        elif d.get("reject") and r.get("clerk_email", "").lower() == str(d["reject"]).lower():
            r["other_emails"] = (r["clerk_email"] + " " + r.get("other_emails", "")).strip()
            r.update(clerk_email="", also_email="", confidence="none", why=f"hand review: {d.get('note', '')}",
                     status="address found was not the clerk's office — locate by hand")


def fill_gaps(rows: dict) -> None:
    """Every county carries the 2025 OCA directory's clerk and clerk email beside
    the page pick. A county whose own page yielded no address takes, in order,
    the address located by hand (data/deeds/clerk_contacts_located.csv, main
    sheet) and then the OCA directory's clerk email (or office email)."""
    try:
        oca = json.load(open(OCA, encoding="utf-8")).get("counties", {})
    except (OSError, ValueError):
        oca = {}
    located = {}
    try:
        with open(LOCATED, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["sheet"] == "main" and EMAIL.fullmatch(r["email"].strip()):
                    located.setdefault(r["county"], r)
    except OSError:
        pass
    for c, r in rows.items():
        o = oca.get(c) or {}
        r["oca_clerk"], r["oca_clerk_email"] = o.get("clerk", ""), o.get("clerk_email") or o.get("office_email", "")
        if r.get("clerk_email"):
            continue
        if c in located:
            L = located[c]
            r.update(clerk_email=L["email"].strip().lower(), confidence="located",
                     why=f"located by hand: {L['role'] or 'clerk office'} ({L['source_type']}{', ' + L['source_date'] if L['source_date'] else ''})",
                     source_page=L["source_url"] or r.get("source_page", ""), status="found")
        elif r["oca_clerk_email"]:
            r.update(clerk_email=r["oca_clerk_email"], confidence="state directory",
                     why=f"2025 OCA county clerk directory: {r['oca_clerk'] or 'the clerk'} (p{o.get('page', '')}, dated {o.get('date', '')})",
                     source_page=f"https://www.txcourts.gov/media/1460591/2025-county-clerk-offices.pdf#page={o.get('page', '')}", status="found")


def write(rows: dict) -> None:
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        for c in sorted(rows):
            w.writerow({k: rows[c].get(k, "") for k in COLS})


if __name__ == "__main__":
    if "--reviews" in sys.argv:
        with open(OUT, encoding="utf-8") as fh:
            held = {r["county"]: r for r in csv.DictReader(fh)}
        apply_reviews(held)
        fill_gaps(held)
        write(held)
        from collections import Counter
        print(Counter(r["confidence"] for r in held.values()), OUT)
    else:
        main()
