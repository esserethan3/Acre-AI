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
import argparse, html, json, os, re, subprocess, sys, tempfile, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DISTRICTS = os.path.join(ROOT, "data", "taxroll", "districts.json")
SOURCES = os.path.join(ROOT, "data", "taxroll", "sources.yaml")
OUT = os.path.join(ROOT, "data", "taxroll", "discovery.json")
REJECTED = os.path.join(ROOT, "data", "taxroll", "not_an_export.json")
CAD = os.path.join(ROOT, "cad_local")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
PAGES = 14
PAUSE = 2.0
MAX_BYTES = 3_000_000
FILE_RX = re.compile(r"\.(zip|7z|txt|csv|xlsx|xls|mdb|accdb)(\?|#|$)", re.I)
PAGE_RX = re.compile(r"download|data|export|report|gis|public[-_ ]?info|files|roll|certified|appraisal|records|resources|bulk", re.I)
UP_RX = re.compile(r"export|appraisal|certified|roll|data|pacs|\bnal\b|prop|parcel|account|owner|values?|supplement|totals", re.I)
DOWN_RX = re.compile(r"minute|agenda|budget|form|protest|notice|calendar|policy|policies|plan|manual|handbook|newsletter|press|job|employ|bid|rfp|rfq|ordinance|resolution|audit|check ?register|salary|reappraisal ?plan|\bmap\b|sketch|photo|"
                     # THE NOISE THIS QUEUE ACTUALLY FILLED UP WITH, measured on the 24 counties that had a scoring
                     # candidate and no source entry: depreciation schedules, residential schedules, utility reports
                     # filed under HB3693, appeal-hearing databases, annual reports, tax-rate totals and — the one that
                     # gave the game away — a Medical and Dental Census. Every one is a spreadsheet a district publishes
                     # and none of them is a roll.
                     r"depreciation|schedule|utility|census|hearing|annual ?report|tax ?rates?|rate ?calculation|"
                     r"exemption ?report|partial ?exemption", re.I)

# A DELINQUENT TAX ROLL IS NOT AN APPRAISAL ROLL. Kendall publishes one, and
# the first version of ROLL_RX matched it on "tax roll" and floated it to the
# top of that county's queue. Adopting it here would have put a collector's
# delinquency file into the appraisal-roll layer, where its balances would sit
# beside appraised values as though they were the same kind of number. The two
# are separate datasets on purpose: platform/delinquency owns that file, under
# rules this layer does not apply.
# ...and a MINERAL roll is not the real-property roll either. Widening ROLL_RX
# to catch "Appraisal Data Export" also caught "Mineral Data Export", which
# AVOID_RX only scores down. Scoring down orders a queue; it does not stop an
# adoption, and a county whose only candidate is its mineral roll would have
# had that written in as its roll.
NOT_ROLL_RX = re.compile(r"delinquen|\bsuit\b|judgment|struck[-_ ]?off|in[-_ ]?trust|sale|mineral", re.I)

# THE ROLL IN THE DISTRICTS' OWN WORDS. A file has to say it is one of these
# before its vintage counts for anything — see score().
ROLL_RX = re.compile(r"certified[-_ ]?(appraisal[-_ ]?)?roll|appraisal[-_ ]?roll|tax[-_ ]?roll|property[-_ ]?listing|"
                     # "Appraisal Data Export" is what several districts call the real thing — Hill CAD's is the
                     # fixture this module has always been tested against — so the word between matters and the
                     # first version of this pattern, which demanded the two be adjacent, ranked a 2019 roll above it.
                     r"(appraisal|property)[-_ ]?(data[-_ ]?)?export|\bdata[-_ ]?export|"
                     r"appraisal[-_ ]?info|\bnal\b|\bpacs\b", re.I)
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
    roll = bool(ROLL_RX.search(both)) and not NOT_ROLL_RX.search(both)
    if roll:
        s += 6                                         # the file says what it is
    # THE VINTAGE ONLY BREAKS TIES BETWEEN ROLLS. It used to apply to anything
    # with a year in its name, and since the bonus reaches +9 it was the whole
    # score for files that carried no roll vocabulary at all: Bexar's
    # "Section 2 Medical and Dental Census 2027" scored 9 on its year alone and
    # sat at the top of that county's queue, one --adopt away from being written
    # into sources.yaml as Bexar's tax roll.
    years = [int(y) for y in re.findall(r"\b(20[12]\d)\b", both)]
    if years and roll:
        s += max(years) - 2018                         # a 2026 roll outranks a 2019 one by seven
    return s


# ------------------------------------------------- what the server actually serves
# A NAME IS NOT A FORMAT. Every one of the five candidates this scorer ranked
# highest on 2026-09-21 named itself a roll and none was a bulk export:
#   Cochran   "2026 Certified Appraisal Roll.zip" -> one PDF, a totals report
#   Robertson "Certified Appraisal Roll.zip"      -> one 11.6 MB PDF
#   Callahan  "2025 CALLAHAN TAXROLL...zip"       -> four PDFs of the printed roll
#   Coryell   "...Certified-Roll-Report-conv.xls" -> a real .xls of 6,879 sheets,
#                                                    one per printed page, each
#                                                    repeating "County: CORYELL /
#                                                    Alpha Order / Prop ID ... Owner"
#   Kerr      "propertylisting.csv"               -> HTTP 404, a WordPress error page
# Adoption reads the first bytes, and a zip's own central directory, so a file
# has to BE an export and not merely be called one.
PRINT_SHEET_RX = re.compile(r"^page[ _-]?\d+$", re.I)
# What a roll may not be. An .xls is not refused outright: Coryell's is a print
# layout and another district's could be a real table, and only the file says which.
REFUSE_KINDS = ("not_served", "html", "pdf", "zip_pdf_only", "xls_print")


def zip_member_names(tail: bytes) -> list | None:
    """Filenames from a zip's central directory, or None if this tail does not
    hold the whole of it — a partial list must never decide anything."""
    end = tail.rfind(b"PK\x05\x06")
    if end < 0 or end + 22 > len(tail):
        return None
    want = int.from_bytes(tail[end + 10:end + 12], "little")
    names, i = [], 0
    while True:
        i = tail.find(b"PK\x01\x02", i)
        if i < 0 or i + 46 > len(tail):
            break
        n = int.from_bytes(tail[i + 28:i + 30], "little")
        names.append(tail[i + 46:i + 46 + n].decode("utf-8", "replace"))
        i += 46
    return names if len(names) == want else None


XLS_PEEK_MAX = 160 * 1024 * 1024        # Coryell's print layout is 108 MB; above this, say so instead of guessing


def _ole2_kind(url: str, size: int) -> tuple:
    """An .xls is refused only on what its own sheets say. A district could
    publish a real table this way, so the file decides — but a workbook whose
    sheets are Page 1 ... Page 6879, each repeating the printed page's header,
    is a report that went through a converter, not an export."""
    if size > XLS_PEEK_MAX:
        return "ole2", f"an Excel 97-2003 workbook of {size / 1e6:.0f} MB — too large to read here, so its shape is unchecked"
    try:
        import xlrd                                                          # noqa: PLC0415
    except ImportError:
        return "ole2", "an Excel 97-2003 workbook — no reader here, so its shape is unchecked"
    fd, tmp = tempfile.mkstemp(suffix=".xls")
    os.close(fd)
    try:
        subprocess.run(["curl", "-sSL", "-m", "600", "-A", UA, "-o", tmp, url], capture_output=True)
        names = xlrd.open_workbook(tmp, on_demand=True).sheet_names()
        pages = sum(1 for n in names if PRINT_SHEET_RX.match(n.strip()))
        if names and pages >= max(2, int(0.8 * len(names))):
            return "xls_print", f"an .xls of {len(names):,} sheets, {pages:,} named for a printed page — a report through a converter, not an export"
        return "ole2", f"an Excel 97-2003 workbook of {len(names)} sheet(s)"
    except Exception as e:                                                   # noqa: BLE001
        return "ole2", f"an Excel 97-2003 workbook this could not read ({type(e).__name__})"
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass



def served_kind(url: str) -> tuple:
    """(kind, why) read from what the host serves, never from the file's name."""
    host = urllib.parse.urlsplit(url).netloc
    _throttle(host)
    r = subprocess.run(["curl", "-sSL", "-m", "90", "-o", "/dev/null", "-A", UA,
                        "-w", "%{http_code} %{content_type} %{size_download}", url], capture_output=True, text=True)
    bits = (r.stdout or "").split()
    code = bits[0] if bits else "0"
    size = int(bits[-1]) if bits and bits[-1].isdigit() else 0
    if code != "200":
        return "not_served", f"the host answered {code}"
    head = subprocess.run(["curl", "-sSL", "-m", "90", "-A", UA, "-r", "0-4095", "--output", "-", url],
                          capture_output=True).stdout or b""
    if head[:4] == b"%PDF":
        return "pdf", "a PDF — the printed roll, not an export"
    if head.lstrip()[:1] == b"<" or b"<!doctype html" in head[:200].lower():
        return "html", "the host served a web page, not a file"
    if head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return _ole2_kind(url, size)
    if head[:2] == b"PK":
        tail = subprocess.run(["curl", "-sSL", "-m", "120", "-A", UA, "-r", f"{max(0, size - 262144)}-", "--output", "-", url],
                              capture_output=True).stdout or b""
        names = zip_member_names(tail)
        if names is None:
            return "zip", "a zip whose central directory this could not read whole"
        if names and all(n.lower().endswith(".pdf") for n in names):
            return "zip_pdf_only", f"a zip of {len(names)} PDF(s) — the printed roll, not an export"
        return "zip", f"a zip of {len(names)} member(s)"
    return "text", "plain text"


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
    ap.add_argument("--rescore", action="store_true", help="recompute every stored candidate's score from the url and link text already recorded, and rewrite discovery.json; fetches nothing")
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
        skipped: list = []
        for c, rec in sorted(prior.items()):
            if c in have or c in counties or not rec.get("candidates"):
                continue
            best = rec["candidates"][0]
            if best["score"] < a.min_score:
                continue
            # A SCORE ORDERS CANDIDATES; IT MAY NOT PROMOTE ONE. This module's own
            # docstring has always said the importer's format sniff and the sweep's
            # key match decide — but --adopt wrote whatever cleared --min-score into
            # sources.yaml as a county's roll. On the queue as it stood, that was a
            # depreciation table for Colorado, a residential schedule for McMullen
            # and a Medical and Dental Census for Bexar. Adoption now needs the file
            # to say what it is.
            _b = urllib.parse.unquote(best["url"]) + " " + (best.get("text") or "")
            if not ROLL_RX.search(_b) or NOT_ROLL_RX.search(_b):
                skipped.append((c, best["score"], "nothing in its name or link text says it is a roll"))
                continue
            kind, why = served_kind(best["url"])
            if kind in REFUSE_KINDS:
                skipped.append((c, best["score"], why))
                continue
            counties[c] = {"district": "auto", "url": best["url"],
                           "note": f"discovered {rec.get('checked')} by taxroll_discover on {rec.get('site')} (page {best.get('page')}, link text {best.get('text')!r}, score {best['score']}); the importer sniffs the format and refuses what it cannot read"}
            n += 1
        with open(SOURCES, "w", encoding="utf-8") as fh:
            yaml.safe_dump(doc, fh, sort_keys=True, allow_unicode=True, width=120)
        print(f"adopted {n} candidate(s) into {os.path.relpath(SOURCES, ROOT)}")
        for c, sc, t in skipped:
            print(f"  not adopted: {c:<14} score {sc:>2}  {t}")
        if skipped:
            with open(REJECTED, "w", encoding="utf-8") as fh:
                json.dump({"_about": ("Candidates that named themselves a roll and were refused adoption after the file itself was read. "
                                      "A score orders candidates and a name suggests one; what the host serves decides. Nothing here says "
                                      "the county publishes no roll — only that THIS file is not a bulk export."),
                           "checked": time.strftime("%Y-%m-%d"),
                           "counties": {c: {"score": sc, "why": t} for c, sc, t in sorted(skipped)}}, fh, indent=1, sort_keys=True)
            print(f"  -> {os.path.relpath(REJECTED, ROOT)}")
        return
    if a.rescore:
        moved = 0
        for c, rec in prior.items():
            for cand in rec.get("candidates") or []:
                new = score(cand["url"], cand.get("text") or "")
                if new != cand.get("score"):
                    cand["score"] = new
                    moved += 1
            rec["candidates"] = sorted(rec.get("candidates") or [], key=lambda x: -x["score"])
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump({"_about": "taxroll_discover: every district site read for a roll export, the pages read and every file link found with its score; evidence, not a decision",
                       "counties": prior}, fh, indent=1, sort_keys=True)
        print(f"rescored {moved} candidate(s) across {len(prior)} counties; nothing was fetched")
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
