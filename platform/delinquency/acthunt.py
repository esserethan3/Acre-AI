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
                     r"collector|current[-_ ]?and[-_ ]?prior|struck[-_ ]?off|"
                     # The True Automation collection-transfer pair, which Taylor
                     # and Kimble both publish and which is the other family
                     # known to carry what is still owed. Taylor's own file is
                     # TaylorCAD_CollData_Delinquent_11Sep26.zip; a sibling that
                     # ships the same product without the word "delinquent" in
                     # its name would otherwise go unseen.
                     r"col{1,2}[-_ ]?dat|colldata|collection|orig(inal)?[-_ ]?tax", re.I)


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
        # CANARY. Many county sites answer 200 for every path — a catch-all
        # page, a JavaScript shell, or a themed "not found" served with the
        # wrong status. Aransas answered 200 to forty-four of the paths asked
        # for and held none of them. Recording "44 paths answered 200" as
        # evidence of anything would be a lie about that host, so ask for one
        # path that cannot exist and find out what a miss looks like here.
        canary = urljoin(root, "acre-ai-no-such-path-9f3c2b/")
        c_st, c_body, _ = get(canary)
        soft = c_st == 200
        out["tried"].append({"url": canary, "status": c_st, "canary": True})
        if soft:
            out.setdefault("soft404", []).append(root)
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


_REG = {}


def registry_roots(county: str) -> list:
    """Every official URL the registry already holds for this county. Counties
    researched before the statewide sweep are not in the leads file at all,
    and those are exactly the ones whose answers we most want to check."""
    if not _REG:
        import registry as R
        _REG.update(R.load())
    c = (_REG.get(county) or {})
    out = []
    for v in [(c.get("primary_collector") or {}).get("official_url"),
              (c.get("appraisal_district") or {}).get("official_url"),
              (c.get("delinquency_source") or {}).get("landing_page_url"),
              (c.get("delinquency_source") or {}).get("source_url")]:
        if v:
            out.append(v)
    return out


def evidence(result: dict, checked: str) -> list:
    """Turn a hunt into evidence rows. A MISS is the important case: a county
    closed on 'no page linked a file' is a weak finding, and a county closed on
    'these named paths were requested on both official hosts and every one of
    them returned 404' is a strong one. The rows name the hosts, the count, and
    the status codes actually seen, so the next reader can repeat it."""
    tried = result.get("tried") or []
    if not tried:
        return []
    hosts = sorted({urlparse(t["url"]).netloc for t in tried})
    codes = {}
    for t in tried:
        codes[t["status"]] = codes.get(t["status"], 0) + 1
    spread = ", ".join(f"{n}x HTTP {c or 'no answer'}" for c, n in
                       sorted(codes.items(), key=lambda kv: -kv[1]))
    soft = result.get("soft404") or []
    caveat = ""
    if soft:
        # Without this the row reads as though dozens of real pages were found.
        caveat = (f" {len(soft)} of these host(s) answered HTTP 200 to a path that cannot exist, so "
                  f"a 200 from them means nothing; only the content of a page counts there.")
    rows = [{
        "url": "; ".join(f"https://{h}/" for h in hosts),
        "checked": checked,
        "saw": (f"{len(tried)} bulk-data paths requested by name across {len(hosts)} official "
                f"host(s) — the landing-page and directory names the ACT publishers Dallas, "
                f"Angelina and Ector actually use — rather than only following links. Responses: "
                f"{spread}.{caveat} {len(result.get('listings') or [])} directory listing(s) "
                f"returned. Nothing was guessed by filename and no access control was touched."),
    }]
    for f in (result.get("files") or [])[:6]:
        rows.append({"url": f["url"], "checked": checked,
                     "saw": (f"found by name, not by link, on {f.get('found_on')}: HTTP "
                             f"{f.get('status')}, {f.get('bytes'):,} bytes, {f.get('type')}. "
                             f"Not yet parsed — a file is a lead until its bytes are read.")})
    return rows


HUNTS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "cad_local", "dq", "acthunt.json")


def load_hunts(path: str = HUNTS) -> dict:
    import json
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, ValueError):
        return {}


def save_hunts(new: dict, path: str = HUNTS) -> None:
    """Merge and rename into place, for the same reason the leads file does: a
    long hunt that is interrupted must keep the counties it finished, and two
    processes must not delete each other's work. The request log is the point
    of the file — a county's status will cite what was asked for."""
    import json
    os.makedirs(os.path.dirname(path), exist_ok=True)
    merged = load_hunts(path)
    merged.update(new)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, indent=1, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def _one(n: str, lead: dict, roots: list) -> tuple:
    try:
        return n, hunt(lead, extra_roots=roots), None
    except NoHosts as e:
        return n, None, str(e)
    except Exception as e:                                   # noqa: BLE001
        # One county's exception must not end a statewide hunt, and it must not
        # look like a clean miss either.
        return n, None, f"{type(e).__name__}: {e}"


def _drain(stream, total: int):
    """Save and yield each county as it lands."""
    import datetime
    for n, r, err in stream:
        if r is not None:
            r["county"], r["checked"] = n, datetime.date.today().isoformat()
            save_hunts({n: r})
        yield n, r, err


def main(argv: list) -> int:
    import datetime
    from concurrent.futures import ThreadPoolExecutor
    import discover as DSC
    leads = DSC.load()
    names = [a for a in argv if not a.startswith("-")]
    jobs = 1
    for a in argv:
        if a.startswith("--jobs"):
            jobs = int(a.split("=")[1]) if "=" in a else 6
    # The throttle is per host and different counties are different hosts, so
    # running several at once is no faster against any one server.
    work = []
    for n in names:
        lead = dict(leads.get(n) or {"county": n})
        lead.setdefault("county", n)
        work.append((n, lead, registry_roots(n)))
    # Saved as each county finishes, not at the end: a statewide hunt takes
    # hours and an interruption must keep the counties it completed.
    if jobs > 1:
        from concurrent.futures import as_completed
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futs = [pool.submit(_one, *a) for a in work]
            stream = (f.result() for f in as_completed(futs))
            results = list(_drain(stream, len(work)))
    else:
        results = list(_drain((_one(*a) for a in work), len(work)))
    for n, r, err in results:
        if err:
            print(f"\n===== {n}: NOT SEARCHED — {err}")
            sys.stdout.flush()
            continue
        ok = sum(1 for t in r["tried"] if t["status"] == 200)
        print(f"\n===== {n}: {len(r['tried'])} paths requested, {ok} answered 200, "
              f"{len(r['listings'])} directory listing(s), {len(r['files'])} candidate file(s)")
        for p in r["pages"]:
            print(f"   page     {p['url']}  archives={p['archives']} listing={p['listing']}")
        for f in r["files"]:
            print(f"   FILE     {f['url']}\n            {f['status']} {f['bytes']} {f['type']}")
        sys.stdout.flush()
    return 0


def record(names=None) -> int:
    """Write every stored hunt into the registry as evidence.

    A hunt never sets a status. A county whose hunt found a candidate file is
    REPORTED, loudly, because if it already reads RECORDS_REQUEST_REQUIRED then
    that status is wrong and a person has to open the file. A county whose hunt
    found nothing gets a row saying exactly what was asked for, which is what
    turns "no page linked a file" into a finding somebody can defend."""
    import record as REC
    doc = REC.load()
    hunts = load_hunts()
    added, flagged = 0, []
    for n, r in sorted(hunts.items()):
        if names and n not in names:
            continue
        if n not in doc["counties"]:
            print(f"{n:<16} not in the registry — skipped")
            continue
        rows = evidence(r, r.get("checked") or "")
        if not rows:
            continue
        got = REC.add_evidence(doc, n, rows, checked=r.get("checked") or "")
        added += got
        if r.get("files"):
            st = doc["counties"][n].get("research_status")
            flagged.append((n, st, len(r["files"])))
    REC.save(doc)
    print(f"{added} evidence row(s) added across {len(hunts)} hunted counties")
    if flagged:
        print("\nCANDIDATE FILES FOUND — these need a person to open the bytes:")
        for n, st, k in flagged:
            mark = "  <- status says nothing is published" if st == "RECORDS_REQUEST_REQUIRED" else ""
            print(f"   {n:<16} {st:<26} {k} file(s){mark}")
    return 0


if __name__ == "__main__":
    if "--record" in sys.argv:
        raise SystemExit(record([a for a in sys.argv[1:] if not a.startswith("-")] or None))
    raise SystemExit(main(sys.argv[1:]))
