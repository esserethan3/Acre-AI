#!/usr/bin/env python3
"""
ordinance_probe — find a county's lot-size sentence without reading the county.

    python3 platform/bulk/ordinance_probe.py Taylor
    python3 platform/bulk/ordinance_probe.py Taylor --url https://.../subdiv.pdf
    python3 platform/bulk/ordinance_probe.py --selftest

WHY. 237 counties are still on statutory floors, and the work per county is the
same five steps every time: find the county's real domain, find the subdivision
regulations on it, download the PDF, convert it, and read the four sentences out
of sixty pages that carry a lot-size rule. Only the last of those needs
judgement. The first four are mechanical and they are where the time goes.

WHAT THIS DOES NOT DO. It does not decide anything. It prints candidate
documents and the sentences in them that mention a lot area, with enough
context to read, and stops. Encoding a rule from a machine's keyword hit is
exactly how a county's density divisor gets mistaken for its minimum lot, or
how a commercial-lot figure gets written into the residential rule, or how a
superseded edition gets cited as current. A human reads the output.

THREE TRAPS IT IS BUILT AROUND, all of which have already cost time here:

  * NAME COLLISIONS. Harris, Cherokee, Cameron, Montgomery and Jasper are also
    counties in Georgia, North Carolina and elsewhere, and general search puts
    those first — Cherokee County GA publishes an OSSF lot-size table that
    looks exactly like what this is hunting. So every candidate host is scored
    for being a Texas county domain, and anything else is flagged, not hidden.

  * SUPERSEDED EDITIONS. Search returns Kerr's 2007 regulations over its 2022
    ones and Montgomery's 1984 over its 2023. So every candidate is scanned for
    adoption and amendment dates and they are printed beside it; the newest is
    not assumed to be the one search ranked first.

  * THE DENSITY DIVISOR. "One lot per ten acres" and "minimum lot size three
    acres" are different rules that can both be true in the same county
    (Kendall is exactly that), and a keyword scan that reports only the first
    will get the yield wrong by a factor of three. Both patterns are matched
    and labelled separately.
"""

from __future__ import annotations
import argparse, glob, os, re, shutil, subprocess, sys, tempfile, urllib.parse, urllib.request

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0 Safari/537.36")

# A Texas county's own site, in practice, is one of these. Anything else is not
# disqualifying — plenty of counties host on a vendor domain — but it is worth
# saying out loud, because the failure mode is silent and wrong.
TX_HOST = re.compile(r"(?:^|\.)(?:[a-z]+county(?:tx|texas)?\.(?:gov|org|net|com)"
                     r"|co\.[a-z]+\.tx\.us"
                     r"|[a-z]+\.tx\.us"
                     r"|[a-z]+countytx\.org)$", re.I)
FOREIGN = re.compile(r"\.(?:ga|nc|sc|al|ok|ar|tn|ky)\.(?:gov|us)$|countyga\.|"
                     r"-nc\.gov|countync\.", re.I)

# Lot-area rules. Kept as separate patterns because they are separate rules and
# reporting one as the other is the whole risk.
PATTERNS = [
    # The trigger list is deliberately wide. Counties write the same rule as
    # "shall have a minimum lot size of", "must contain an area of not less
    # than", and "No lot shall be less than" — dropping any phrasing loses the
    # rule silently, and a false positive costs one line of a human's reading.
    ("MIN LOT",
     re.compile(r"(?:minimum|not less than|less than|at least|"
                r"shall (?:be|contain|have)|must (?:be|contain|have))"
                r"[^.]{0,120}?"
                r"\b(\d+(?:[.,]\d+)?|one|two|three|four|five|ten|one[- ]half)\b"
                r"[^.]{0,40}?\b(?:acres?|square feet|sq\.? ?ft)\b", re.I)),
    ("DENSITY",
     re.compile(r"\bone\s+\(?1?\)?\s*lot\s+per\b[^.]{0,60}|"
                r"\blots?\s+per\s+\w+\s+acres?\b|"
                r"\bdivid\w+\s+by\s+\w+\b[^.]{0,40}\bacres?\b|"
                r"\bratio of total acres\b[^.]{0,60}", re.I)),
    ("WATER SPLIT",
     re.compile(r"\b(?:public water (?:supply|system)|individual well|groundwater "
                r"under that land|not served by a public water)\b[^.]{0,200}", re.I)),
    ("285.4",
     re.compile(r"\b(?:30\s*TAC|Texas Administrative Code)[^.]{0,60}\b285(?:\.\d+)?\b"
                r"|\bChapter\s*285\b[^.]{0,80}", re.I)),
    # Net-area clauses decide whether the acre is measured on the deed or on
    # the buildable ground, which changes the yield without changing the
    # number. Parker writes "will not be used", Johnson writes "shall be
    # enlarged"; match the verbs, not one county's phrasing.
    ("NET AREA",
     re.compile(r"(?:(?:shall|will|may|are|is) not be (?:used|counted|included)"
                r"|excluded from|shall be enlarged"
                r"|outside (?:the area of )?(?:a |the )?flood"
                r"|not be used in determining)[^.]{0,180}", re.I)),
]
DATES = re.compile(r"\b(?:adopted|amended|effective|revised|approved)\b[^.\n]{0,60}"
                   r"\b(?:19|20)\d{2}\b", re.I)


def host_of(url: str) -> str:
    return (urllib.parse.urlparse(url).hostname or "").lower()


def host_verdict(url: str) -> str:
    """Say what kind of host this is. Never silently drop a candidate."""
    h = host_of(url)
    if FOREIGN.search(h):
        return "NOT TEXAS — another state's county of the same name"
    if TX_HOST.search(h):
        return "county domain"
    if h.endswith(".tx.us") or h.endswith(".texas.gov") or h.endswith(".state.tx.us"):
        return "Texas government domain"
    return "third-party host — the text may be genuine, cite the county's own URL"


def fetch(url: str, dest: str) -> tuple[int, int]:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/pdf,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=90) as fh:
            body = fh.read()
            code = fh.status
    except urllib.error.HTTPError as e:
        return e.code, 0
    except Exception:                                       # noqa: BLE001
        return 0, 0
    with open(dest, "wb") as fh:
        fh.write(body)
    return code, len(body)


def ocr(path: str, dpi: int = 200, max_pages: int = 80) -> str | None:
    """Rasterise and OCR a PDF that carries no text layer.

    Not the default. OCR is slow (a minute a page at usable quality) and its
    output is dirty — "1 acre" comes back as "l acre" often enough that a
    keyword scan over OCR text must be read by a human with more suspicion than
    usual, not less. But the alternative is worse: Taylor County's CURRENT
    edition is a 12.9 MB ScandAll scan, and without this the county's answer is
    simply unavailable while its superseded edition reads fine.

    Whatever this returns is a lead to verify against the page image, never a
    citation. Provenance for anything found this way should say it was OCR'd.
    """
    if not shutil.which("pdftoppm") or not shutil.which("tesseract"):
        return None
    d = tempfile.mkdtemp(prefix="ocr-")
    try:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png",
                        "-l", str(max_pages), path, os.path.join(d, "p")],
                       check=True, capture_output=True, timeout=900)
        out = []
        for png in sorted(glob.glob(os.path.join(d, "p-*.png"))):
            r = subprocess.run(["tesseract", png, "stdout", "--psm", "6"],
                               capture_output=True, timeout=180)
            out.append(r.stdout.decode("utf-8", "replace"))
        return "\n".join(out)
    except Exception:                                       # noqa: BLE001
        return None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def to_text(path: str) -> str | None:
    """PDF or HTML to text. pdftotext -layout, because column layout carries
    meaning in these documents — a lot-size table read without it interleaves
    the public-water and well columns into one unreadable line."""
    with open(path, "rb") as fh:
        head = fh.read(5)
    if head.startswith(b"%PDF"):
        out = path + ".txt"
        try:
            subprocess.run(["pdftotext", "-layout", path, out],
                           check=True, capture_output=True, timeout=180)
        except Exception:                                   # noqa: BLE001
            return None
        with open(out, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    with open(path, encoding="utf-8", errors="replace") as fh:
        s = fh.read()
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    return re.sub(r"<[^>]+>", " ", s)


# How many of each label are worth printing. MIN LOT, DENSITY and NET AREA are
# the answer; WATER SPLIT and 285.4 are context that a subdivision document
# generates by the dozen — the Chapter 230 groundwater-availability appendix
# alone produced eight WATER SPLIT hits in Parker and pushed the net-area
# exclusion off the end of the report. Capping is not hiding: the count of what
# was suppressed is printed, and the full text is left on disk.
CAP = {"MIN LOT": 12, "DENSITY": 8, "NET AREA": 6, "WATER SPLIT": 3, "285.4": 3}
ORDER = ["MIN LOT", "DENSITY", "NET AREA", "285.4", "WATER SPLIT"]


def hits(text: str, window: int = 240) -> list[tuple[str, str]]:
    """Every lot-rule sentence, labelled by which rule it looks like.

    Deduplicated on the matched span, not on the window, so two different rules
    a paragraph apart both survive while the same sentence found twice does not.
    Returned in ORDER, so the labels that carry the answer are read first.
    """
    seen, by_label = set(), {}
    for label, pat in PATTERNS:
        for m in pat.finditer(text):
            key = (label, re.sub(r"\s+", " ", m.group(0)).strip().lower()[:120])
            if key in seen:
                continue
            seen.add(key)
            a, b = max(0, m.start() - window // 3), min(len(text), m.end() + window)
            ctx = re.sub(r"\s+", " ", text[a:b]).strip()
            by_label.setdefault(label, []).append((label, ctx))
    out = []
    for label in ORDER:
        rows = by_label.get(label, [])
        out.extend(rows[:CAP.get(label, 6)])
        if len(rows) > CAP.get(label, 6):
            out.append((label, f"[{len(rows) - CAP.get(label, 6)} more {label} "
                               f"match(es) not shown — see the text on disk]"))
    return out


def editions(text: str) -> list[str]:
    seen, out = set(), []
    for m in DATES.finditer(text[:6000]):
        t = re.sub(r"\s+", " ", m.group(0)).strip()
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:12]


def probe(url: str, county: str, workdir: str, max_hits: int = 14,
          use_ocr: bool = False) -> None:
    print(f"\n{'=' * 78}\n{url}\n  host: {host_verdict(url)}")
    dest = os.path.join(workdir, re.sub(r"\W+", "_", url)[-80:] or "doc")
    code, n = fetch(url, dest)
    if not n:
        print(f"  FETCH FAILED (HTTP {code or 'no response'}) — "
              f"record it in cad_local/.research_blocked.json rather than "
              f"losing the attempt")
        return
    print(f"  HTTP {code}, {n:,} bytes")
    text = to_text(dest)
    if not text:
        print("  could not convert to text at all")
        return
    # NO TEXT AND NO MATCH ARE DIFFERENT ANSWERS. Taylor County's current
    # edition is a 12.9 MB scan: pdftotext returned 55 characters, and the
    # report below would have said "no lot-area language found — the county may
    # set no minimum", which is a conclusion drawn from a document nobody read.
    # A page of real text runs hundreds of characters; a scan runs a handful
    # per megabyte.
    if len(text.strip()) < 400 or len(text) / max(n, 1) < 0.002:
        print(f"  ONLY {len(text.strip()):,} CHARS FROM {n:,} BYTES — this is a "
              f"SCANNED IMAGE with no text layer, not a document that says "
              f"nothing.")
        if not use_ocr:
            print("  Do NOT record 'no minimum' from this. Re-run with --ocr, "
                  "or log it in cad_local/.research_blocked.json.")
            return
        print("  --ocr: rasterising and reading it. Slow, and the text will be "
              "dirty — treat every hit as a lead to check against the page "
              "image, not as a citation.")
        text = ocr(dest)
        if not text or len(text.strip()) < 400:
            print("  OCR produced nothing usable either.")
            return
        print(f"  {len(text):,} chars from OCR")
    print(f"  {len(text):,} chars of text")
    eds = editions(text)
    if eds:
        print(f"  dates on the front matter: {'; '.join(eds)}")
        print("    ^ check this against every OTHER edition search returns "
              "before citing it")
    found = hits(text)
    if not found:
        print("  NO LOT-AREA LANGUAGE FOUND. That is a finding, not a failure: "
              "the county may set no minimum, or the rule may live in a "
              "separate OSSF order.")
        return
    print(f"  {len(found)} candidate sentence(s):")
    for label, ctx in found[:max_hits]:
        print(f"\n  [{label}] {ctx}")
    if len(found) > max_hits:
        print(f"\n  ...{len(found) - max_hits} more; open the text at {dest}.txt")
    print(f"\n  text kept at: {dest}.txt")


def selftest() -> int:
    fails = []

    def check(cond, msg):
        print(f"  {'ok  ' if cond else 'FAIL'}  {msg}")
        if not cond:
            fails.append(msg)

    check(host_verdict("https://www.parkercountytx.gov/x.pdf") == "county domain",
          "a Texas county domain is recognised")
    check(host_verdict("http://co.kerr.tx.us/x.pdf") == "county domain",
          "so is the old co.<name>.tx.us form")
    check("NOT TEXAS" in host_verdict("https://www.harriscountyga.gov/x.pdf"),
          "Harris County GEORGIA is called out, not quietly accepted — it "
          "publishes lot-size tables that look exactly like the target")
    check("third-party" in host_verdict("https://files.realstack.com/x.pdf"),
          "a mirror is usable but says so, so the county's URL gets cited")

    # The rule that must not be collapsed: a density divisor and a minimum lot
    # are different numbers and Kendall has both.
    kendall = ("The maximum density shall be one lot per ten (10) acres. "
               "No lot shall be less than three (3) acres in area.")
    labs = {l for l, _ in hits(kendall)}
    check("DENSITY" in labs and "MIN LOT" in labs,
          "one lot per ten acres and a three-acre minimum are reported as two "
          "rules, not one")

    parker = ("All subdivision lots that are un-sewered shall contain a minimum "
              "of 1 acre or 43,560 square feet. For purposes of lot size; "
              "running streams and their channels, ponds, and slopes of more "
              "than 15% will not be used in determining lot size.")
    labs = {l for l, _ in hits(parker)}
    check("MIN LOT" in labs and "NET AREA" in labs,
          "Parker's net-area exclusion is surfaced beside its one-acre floor — "
          "reporting the acre alone overstates the yield")

    johnson = ("lots for which the source of water supply intended for the "
               "subdivision is groundwater under that land shall have a minimum "
               "lot size of two (2) acres")
    check("WATER SPLIT" in {l for l, _ in hits(johnson)},
          "a rule keyed on the water source is flagged as one — the split is "
          "what doubles or halves the answer")

    check(hits("The county maintains 1,400 miles of road.") == [],
          "a number of miles is not a lot size")
    check(editions("ADOPTED: DECEMBER 18, 2018 EFFECTIVE: JANUARY 1, 2019"),
          "front-matter dates are pulled so a superseded edition is visible")
    print()
    if fails:
        print(f"{len(fails)} FAILED")
        return 1
    print("all ordinance_probe tests passed")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("county", nargs="?", help="county name, for the report header")
    ap.add_argument("--url", action="append", default=[],
                    help="candidate document URL; repeatable")
    ap.add_argument("--ocr", action="store_true",
                    help="OCR a document with no text layer (slow, dirty output)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.url:
        ap.error("give at least one --url (search is a human step: a query that "
                 "returns another state's county of the same name is the "
                 "failure this tool cannot detect for you)")
    work = tempfile.mkdtemp(prefix="ordprobe-")
    print(f"{args.county or 'county'} — {len(args.url)} candidate document(s)")
    for u in args.url:
        probe(u, args.county or "", work, use_ocr=args.ocr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
