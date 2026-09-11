#!/usr/bin/env python3
"""
acthunt — look for a collector's bulk file where a link crawl cannot see it.

THE PROBLEM. Three counties publish the same ACT product and no two of them
publish it the same way:

    Dallas    /Assets/uploads/docs/tax/trw/trwfile.752039.zip
    Angelina  /files/pdf/tax/Delinquent/trwfile.110125.zip
    Ector     /downloads/ubf/UNPAID_BALANCE_FILE_2026-08-20-8202026.ZIP

Same 534-byte record, same SUIT and DEFERRAL codes, three unrelated
directories and three unrelated filenames. A link-following crawler finds
these only when a page happens to link them, and eighteen of the twenty-four
ACT counties came back "nothing published" from exactly that kind of crawl.
That is not the same finding as "nothing is published".

WHAT THIS DOES. Two things a link crawl does not.

  1. Asks for LANDING PAGES BY NAME. Counties use a small, stable vocabulary
     for the page that holds bulk data — tax-roll, delinquent-tax-roll,
     downloads, data, open-records, reports. A page nobody links is still a
     page, and it is still public.
  2. Asks for DIRECTORIES BY NAME. Many county servers still return an index
     listing, which names every file in the directory including the ones no
     page links. The directory names come from the three publishers above,
     not from imagination.

WHAT THIS IS NOT. It is not a scanner. The path list is short, fixed, derived
from observed publishers, and requested once per host at the crawler's normal
throttle. It guesses no filenames, follows no redirect off-host, and reads
only what a browser would be served at a public URL. Nothing here defeats an
access control, and a 401, 403 or a login page is recorded and left alone.

WHAT IT PROVES. A hit is a lead, never a status — the bytes still have to be
read before any county is called CONFIRMED. A clean miss is worth recording
too: "these twenty-two paths were requested on both official hosts and all of
them returned 404" is a far stronger basis for a records request than "no
page linked a file".
"""
from __future__ import annotations
import os, re, sys
from urllib.parse import urljoin, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Pages that hold bulk data, in the words counties actually use.
PAGES = [
    "tax-roll", "taxroll", "tax-roll.php", "tax_roll", "delinquent-tax-roll",
    "delinquent", "delinquent-taxes", "delinquent-tax", "downloads", "download",
    "data", "data-downloads", "open-records", "open-records-request", "reports",
    "tax-office/tax-roll", "departments/tax/tax-roll.php", "home/downloads",
    "tax-information", "property-tax", "bulk-data", "public-data",
]

# Directories the three known publishers keep the file in.
DIRS = [
    "trw/", "ubf/", "delinquent/", "Delinquent/", "downloads/", "downloads/ubf/",
    "files/", "data/", "tax/", "tax/trw/", "files/pdf/tax/Delinquent/",
    "Assets/uploads/docs/tax/trw/", "wp-content/uploads/", "taxroll/",
]

# What an index listing looks like when a server returns one.
INDEX = re.compile(r"index of /|<title>\s*index of|parent directory", re.I)
# Anything that could be a bulk file.
ARCHIVE = re.compile(r'href=["\']([^"\']+\.(?:zip|txt|csv|dat|exe|gz|tar|xls[xm]?))["\']', re.I)
# The product's own vocabulary, wherever it appears.
PRODUCT = re.compile(r"trwfile|unpaid[-_ ]?balance|delinq|tax[-_ ]?roll|taxroll|"
                     r"collector|current[-_ ]?and[-_ ]?prior|struck[-_ ]?off", re.I)


def _roots(lead: dict, extra=()) -> list:
    """Every official host this county is known by, as a root URL."""
    seen, out = set(), []
    for u in [lead.get("site")] + list(extra) + list(lead.get("fetched") or []):
        if not u or "//" not in u:
            continue
        p = urlparse(u)
        root = f"{p.scheme}://{p.netloc}/"
        if root not in seen:
            seen.add(root)
            out.append(root)
    return out


class NoHosts(RuntimeError):
    """This county has no official host to ask. Raised rather than returning a
    clean empty result, because an empty result reads exactly like 'we looked
    and there is nothing' — and the first run of this module reported Dallas
    and Angelina, whose files we hold in our hands, as 0 paths requested and 0
    files found. A hunt with nothing to hunt is not a finding."""


def hunt(lead: dict, get=None, head=None, extra_roots=()) -> dict:
    """{'tried': [...], 'pages': [...], 'listings': [...], 'files': [...]}.

    `tried` is the whole request log, because the value of a miss is being
    able to show exactly what was asked for."""
    import discover as DSC
    get, head = get or DSC.get, head or DSC.head
    out = {"tried": [], "pages": [], "listings": [], "files": []}
    seen_files = set()

    roots = _roots(lead, extra_roots)[:4]
    if not roots:
        raise NoHosts(f"{lead.get('county') or '?'}: no official host is known for this county, "
                      f"so nothing was asked for. Supply the collector or appraisal-district URL.")
    for root in roots:
        for path in PAGES + DIRS:
            u = urljoin(root, path)
            st, body, final = get(u)
            out["tried"].append({"url": u, "status": st})
            if st != 200 or not body:
                continue
            listing = bool(INDEX.search(body))
            hits = [urljoin(final or u, m) for m in ARCHIVE.findall(body)]
            named = [h for h in hits if PRODUCT.search(h)]
            if listing:
                out["listings"].append({"url": u, "files": len(hits)})
            if named or (listing and hits):
                out["pages"].append({"url": u, "listing": listing, "archives": len(hits)})
            for h in (named or []):
                if h in seen_files:
                    continue
                seen_files.add(h)
                meta = head(h)
                out["files"].append({"url": h, "status": meta.get("status"),
                                     "bytes": meta.get("bytes"), "type": meta.get("type"),
                                     "found_on": u})
    return out


def registry_roots(county: str) -> list:
    """Every official URL the registry already holds for this county. Counties
    researched before the statewide sweep are not in the leads file at all,
    and those are exactly the ones whose answers we most want to check."""
    import registry as R
    c = (R.load().get(county) or {})
    out = []
    for v in [(c.get("primary_collector") or {}).get("official_url"),
              (c.get("appraisal_district") or {}).get("official_url"),
              (c.get("delinquency_source") or {}).get("landing_page_url"),
              (c.get("delinquency_source") or {}).get("source_url")]:
        if v:
            out.append(v)
    return out


def main(argv: list) -> int:
    import discover as DSC
    leads = DSC.load()
    names = [a for a in argv if not a.startswith("-")]
    for n in names:
        lead = dict(leads.get(n) or {"county": n})
        lead.setdefault("county", n)
        try:
            r = hunt(lead, extra_roots=registry_roots(n))
        except NoHosts as e:
            print(f"\n===== {n}: NOT SEARCHED — {e}")
            continue
        ok = sum(1 for t in r["tried"] if t["status"] == 200)
        print(f"\n===== {n}: {len(r['tried'])} paths requested, {ok} answered 200, "
              f"{len(r['listings'])} directory listing(s), {len(r['files'])} candidate file(s)")
        for p in r["pages"]:
            print(f"   page     {p['url']}  archives={p['archives']} listing={p['listing']}")
        for f in r["files"]:
            print(f"   FILE     {f['url']}\n            {f['status']} {f['bytes']} {f['type']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
