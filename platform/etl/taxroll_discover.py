"""Find the roll export an appraisal district publishes, when the first sweep
found none.

    python3 platform/etl/taxroll_discover.py                 # every district with no cad_local/<County>.taxroll.json
    python3 platform/etl/taxroll_discover.py --only Hill,Bell
    python3 platform/etl/taxroll_discover.py --adopt         # write the best candidate of each county into sources.yaml

WHAT IT READS. The district's own site: its home page, then the pages whose
link text or path says downloads, data, exports, reports, GIS, public
information (BIS-built district sites keep the export under a "Data Downloads"
or "Reports" page and serve it from wp-content/uploads), at most PAGES pages
per site, one request every PAUSE seconds per host, a browser User-Agent
because the districts' WordPress hosts answer urllib's with a challenge page.
Nothing is downloaded but the pages; nothing is submitted; a site that
refuses (403, a challenge page, a reset) is recorded as refusing and left.

WHAT IT KEEPS. Every link to a file (.zip .7z .txt .csv .xlsx .xls .mdb .accdb)
with the page it was found on and a score: a name that says export, appraisal,
certified, roll, data, PACS or nal scores up; minutes, agendas, budgets, forms,
notices and maps score down. The result is data/taxroll/discovery.json — the
evidence, not a decision. --adopt turns the top candidate of each county into a
sources.yaml entry (district "auto": the importer sniffs the format and
REFUSES anything it cannot read, and the sweep refuses an export whose keys do
not match the county's parcels), so a wrong guess costs a failed sweep row,
never a wrong stamp.

TrueProdigy portals are single-page apps whose downloads sit behind the
vendor's sign-in; they are listed, not crawled. Sites the first sweep marked
unreachable from this network are tried once more and left if they still refuse.
"""
from __future__ import annotations
import argparse, html, json, os, re, subprocess, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DISTRICTS = os.path.join(ROOT, "data", "taxroll", "districts.json")
SOURCES = os.path.join(ROOT, "data", "taxroll", "sources.yaml")
OUT = os.path.join(ROOT, "data", "taxroll", "discovery.json")
CAD = os.path.join(ROOT, "cad_local")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
PAGES = 14
PAUSE = 2.0
MAX_BYTES = 3_000_000
FILE_RX = re.compile(r"\.(zip|7z|txt|csv|xlsx|xls|mdb|accdb)(\?|#|$)", re.I)
PAGE_RX = re.compile(r"download|data|export|report|gis|public[-_ ]?info|files|roll|certified|appraisal|records|resources|bulk", re.I)
UP_RX = re.compile(r"export|appraisal|certified|roll|data|pacs|\bnal\b|prop|parcel|account|owner|values?|supplement|totals", re.I)
DOWN_RX = re.compile(r"minute|agenda|budget|form|protest|notice|calendar|policy|policies|plan|manual|handbook|newsletter|press|job|employ|bid|rfp|rfq|ordinance|resolution|audit|check ?register|salary|reappraisal ?plan|\bmap\b|sketch|photo", re.I)
_HREF = re.compile(r"""href\s*=\s*["']([^"'#]+)["'][^>]*>(.*?)</a>""", re.I | re.S)
_TAG = re.compile(r"<[^>]+>")
_last: dict = {}


def _throttle(host: str) -> None:
    t = _last.get(host, 0.0)
    wait = PAUSE - (time.time() - t)
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.time()


def get(url: str, timeout: int = 40) -> tuple[int, str, str]:
    """(status, final_url, body) via curl with a browser signature; the body is capped."""
    host = urllib.parse.urlsplit(url).netloc
    _throttle(host)
    try:
        r = subprocess.run(["curl", "-sSL", "-m", str(timeout), "--max-filesize", str(MAX_BYTES), "-A", UA,
                            "-w", "\n%{http_code}\n%{url_effective}", url], capture_output=True, text=True, errors="replace")
    except Exception as e:                                                   # noqa: BLE001
        return 0, url, f"error {type(e).__name__}"
    out = r.stdout
    if "\n" not in out:
        return 0, url, out
    body, _, tail = out.rpartition("\n")
    body2, _, code = body.rpartition("\n")
    try:
        return int(code), tail.strip() or url, body2
    except ValueError:
        return 0, url, out


def links(base: str, body: str) -> list:
    out = []
    for href, text in _HREF.findall(body):
        href = html.unescape(href.strip())
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        u = urllib.parse.urljoin(base, href)
        t = re.sub(r"\s+", " ", _TAG.sub(" ", html.unescape(text))).strip()[:120]
        out.append((u, t))
    return out


AVOID_RX = re.compile(r"mineral|tnt\b|truth[-_ ]?in[-_ ]?tax|resource[-_ ]?data|shape|shp|gis|kml|geo(json|database)|layout|dictionary|codes?\b|readme|sample", re.I)


def score(url: str, text: str) -> int:
    """Higher for a file named like the district's appraisal export, newest
    vintage first; lower for minerals, maps, rate data and paperwork. A score
    orders candidates; the importer's format sniff and the sweep's key match
    decide, never the score."""
    name = urllib.parse.unquote(url.rsplit("/", 1)[-1])
    both = name + " " + text
    s = 3 * len(UP_RX.findall(name)) + len(UP_RX.findall(text))
    s -= 4 * len(DOWN_RX.findall(name)) + 2 * len(DOWN_RX.findall(text))
    s -= 4 * len(AVOID_RX.findall(both))
    if name.lower().endswith(".zip"):
        s += 2
    years = [int(y) for y in re.findall(r"\b(20[12]\d)\b", both)]
    if years:
        s += max(years) - 2018                         # a 2026 file outranks a 2019 one by seven
    return s


def crawl(county: str, site: str) -> dict:
    rec = {"county": county, "site": site, "pages": [], "candidates": [], "refused": None, "checked": time.strftime("%Y-%m-%d")}
    if not site:
        rec["refused"] = "no site on record"
        return rec
    host = urllib.parse.urlsplit(site).netloc
    seen, queue = set(), [(site, 0)]
    files: dict = {}
    while queue and len(rec["pages"]) < PAGES:
        url, depth = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        code, final, body = get(url)
        rec["pages"].append({"url": url, "status": code, "bytes": len(body)})
        if code in (403, 429, 503) or (code == 0 and not body):
            if not rec["pages"][:-1]:
                rec["refused"] = f"HTTP {code} on the first request" if code else "no answer"
                return rec
            continue
        if code != 200 or "<html" not in body[:4000].lower() and "<a " not in body.lower():
            continue
        if re.search(r"just a moment|attention required|cf-challenge|captcha", body[:6000], re.I):
            rec["refused"] = "a challenge page"
            return rec
        fhost = urllib.parse.urlsplit(final).netloc
        for u, t in links(final, body):
            uh = urllib.parse.urlsplit(u).netloc
            if FILE_RX.search(u):
                if u not in files:
                    files[u] = {"url": u, "text": t, "page": url, "score": score(u, t)}
                continue
            if depth < 2 and uh in (host, fhost, "www." + host, host.replace("www.", "")) and PAGE_RX.search(u + " " + t) and u not in seen:
                queue.append((u, depth + 1))
    rec["candidates"] = sorted(files.values(), key=lambda c: -c["score"])[:25]
    return rec


def imported() -> set:
    return {f[:-13] for f in os.listdir(CAD) if f.endswith(".taxroll.json")} if os.path.isdir(CAD) else set()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="comma-separated counties")
    ap.add_argument("--include-trueprodigy", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--adopt", action="store_true", help="write each county's best candidate into sources.yaml (district auto)")
    ap.add_argument("--min-score", type=int, default=4)
    a = ap.parse_args()
    with open(DISTRICTS, encoding="utf-8") as fh:
        dist = json.load(fh)
    have = imported()
    prior = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            prior = json.load(fh).get("counties", {})
    if a.adopt:
        import yaml
        with open(SOURCES, encoding="utf-8") as fh:
            doc = yaml.safe_load(fh)
        counties = doc.setdefault("counties", {})
        n = 0
        for c, rec in sorted(prior.items()):
            if c in have or c in counties or not rec.get("candidates"):
                continue
            best = rec["candidates"][0]
            if best["score"] < a.min_score:
                continue
            counties[c] = {"district": "auto", "url": best["url"],
                           "note": f"discovered {rec.get('checked')} by taxroll_discover on {rec.get('site')} (page {best.get('page')}, link text {best.get('text')!r}, score {best['score']}); the importer sniffs the format and refuses what it cannot read"}
            n += 1
        with open(SOURCES, "w", encoding="utf-8") as fh:
            yaml.safe_dump(doc, fh, sort_keys=True, allow_unicode=True, width=120)
        print(f"adopted {n} candidate(s) into {os.path.relpath(SOURCES, ROOT)}")
        return
    todo = [c.strip() for c in a.only.split(",")] if a.only else sorted(c for c in dist if c not in have)
    if not a.include_trueprodigy and not a.only:
        todo = [c for c in todo if dist[c].get("vendor") != "trueprodigy"]
    print(f"{len(todo)} districts to read")
    results = dict(prior)
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for rec in ex.map(lambda c: crawl(c, dist[c].get("site")), todo):
            results[rec["county"]] = rec
            top = rec["candidates"][0] if rec["candidates"] else None
            print(f"{rec['county']:<14} pages {len(rec['pages']):>2}  files {len(rec['candidates']):>2}  "
                  + (f"refused: {rec['refused']}" if rec["refused"] else (f"best {top['score']:>2} {top['url'][:100]}" if top else "no file links")), flush=True)
            with open(OUT + ".tmp", "w", encoding="utf-8") as fh:
                json.dump({"_about": "taxroll_discover: every district site read for a roll export, the pages read and every file link found with its score; evidence, not a decision", "counties": results}, fh, indent=1, sort_keys=True)
            os.replace(OUT + ".tmp", OUT)


if __name__ == "__main__":
    main()
