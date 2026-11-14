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
import argparse, glob, os, re, shutil, subprocess, tempfile, urllib.error, urllib.parse, urllib.request

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0 Safari/537.36")

# A Texas county's own site, in practice, is one of these. Anything else is not
# disqualifying — plenty of counties host on a vendor domain — but it is worth
# saying out loud, because the failure mode is silent and wrong.
# A Texas county's own site, in practice. Note the bare "<name>.org" form:
# Bexar County is bexar.org, with no "county" in it at all, and the pattern
# without it classified the county's own OSSF order as a third-party host.
TX_HOST = re.compile(r"(?:^|\.)(?:[a-z]+county(?:tx|texas)?\.(?:gov|org|net|com)"
                     r"|co\.[a-z]+\.tx\.us"
                     r"|[a-z]+\.tx\.us"
                     r"|[a-z]+countytx\.org"
                     r"|(?:bexar|dallas|tarrant|harris|elpaso|hidalgo|nueces|"
                     r"webb|cameron|galveston|brazos)\.org)$", re.I)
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

# THE HOST IS NOT ENOUGH. Harrison County's "Simple Subdivision of Rural Land"
# came off cms9files.revize.com/harrison/engineering/ — a CMS vendor that hosts
# hundreds of counties in a dozen states — and read like exactly what this queue
# wants: a one-acre floor, a two-acre floor above three parcels, a net-area
# exclusion. It is Harrison County, MISSISSIPPI. The host classifier said
# "third-party host, cite the county's own URL", which was the correct signal
# and far too quiet to stop anyone.
#
# The document itself is not quiet at all. It names a Chancery Clerk and a Board
# of Supervisors, and it sends the reader to the county Zoning Department. Texas
# has no chancery courts, no county board of supervisors, and — decisively —
# Texas counties cannot zone at all. Any one of those three settles it in a
# sentence, and none of them depends on the host.
NOT_TEXAS = [
    ("Chancery Clerk", r"\bchancery\s+(?:clerk|court)\b"),
    ("Board of Supervisors", r"\bboard of supervisors\b"),
    ("county zoning", r"\bcounty\s+zoning\b|\bzoning\s+(?:department|ordinance|district)\b"),
    ("Probate Judge as county authority", r"\bprobate judge\b"),
    ("Register of Deeds", r"\bregister of deeds\b"),
    ("another state named", r"\b(?:Mississippi|Georgia|Alabama|North Carolina|"
                            r"South Carolina|Tennessee|Kentucky|Missouri|Iowa|Indiana)\b"),
]
IS_TEXAS = re.compile(r"\bcommissioners.{0,3} court\b|\bState of Texas\b|\bTexas Local "
                      r"Government Code\b|\b30 TAC\b|\bTexas Administrative Code\b|"
                      r"\bTCEQ\b|\bTexas Commission on Environmental Quality\b|"
                      r"\bCounty of [A-Z][a-z]+, Texas\b", re.I)


def jurisdiction(text: str) -> tuple[int, list[str]]:
    """(count of Texas markers, list of things Texas cannot have).

    Cheap and decisive. A Texas county subdivision ordinance cites the
    Commissioners Court, ch. 232, or 30 TAC somewhere in its first pages; zero
    Texas markers in a whole document is by itself damning.
    """
    return (len(IS_TEXAS.findall(text)),
            [label for label, pat in NOT_TEXAS if re.search(pat, text, re.I)])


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


def _deskew(png: str) -> str:
    """Rotate a page upright if tesseract's orientation detector says to.

    Collin County's OSSF Order is scanned UPSIDE DOWN — every page 180 degrees
    out. OCR'd as-is it returns fluent-looking garbage: "SHLLITIOVA ADVAMS
    F.LIS-NO GA 1TLILNA AaAddO NV" for "AN ORDER ENTITLED ON-SITE SEWAGE
    FACILITIES". That is worse than a timeout, because it is text — it flows
    into the keyword scan, matches nothing, and the report says the document
    contains no lot rule.

    Fourth thing in this file that looks like an answer, after the scan, the
    wrong state and the multipart body. Same fix each time: detect the
    condition instead of hoping it does not arise.

    --psm 0 runs orientation detection only and is fast. On failure, or with no
    Pillow to rotate with, the original path is returned unchanged and the page
    is read as it lies.
    """
    try:
        r = subprocess.run(["tesseract", png, "stdout", "--psm", "0"],
                           capture_output=True, timeout=60,   # 0 = detect only
                           env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        m = re.search(r"Rotate: (\d+)", r.stdout.decode("utf-8", "replace"))
        deg = int(m.group(1)) if m else 0
        if deg % 360 == 0:
            return png
        from PIL import Image                              # noqa: PLC0415
        dest = png.replace(".png", f".rot{deg}.png")
        Image.open(png).rotate(-deg, expand=True).save(dest)
        print(f"  {os.path.basename(png)}: rotated {deg} degrees upright")
        return dest
    except Exception:                                       # noqa: BLE001
        return png


def ocr(path: str, dpi: int = 150, max_pages: int = 120) -> str | None:
    """Rasterise and OCR a PDF that carries no text layer.

    Not the default, but not slow either once the settings are right. 150 DPI
    grayscale reads a scanned county ordinance page in under two seconds and
    comes back clean enough to quote. 200 DPI does not: on Montague's 89-page
    scan it ran EIGHT MINUTES on page one and had to be killed, and dropping to
    150 took the whole document to a few minutes. Higher resolution is not more
    accurate here — county scans are 200-300 DPI originals, so anything above
    that is interpolation, and it is interpolation tesseract's layout analysis
    has to wade through.

    Binarising instead (-mono) is fast at any DPI and produces garbage:
    "Reasonably specified description" came back as "Reasonablyspeci fied
    deacripiion". Grayscale at 150 is the setting that is both.

    OCR output is still dirtier than a text layer — "1 acre" can come back as
    "l acre" — so a keyword scan over it wants more suspicion than usual, not
    less. But the alternative is worse: Taylor County's CURRENT
    edition is a 12.9 MB ScandAll scan, and without this the county's answer is
    simply unavailable while its superseded edition reads fine.

    Whatever this returns is a lead to verify against the page image, never a
    citation. Provenance for anything found this way should say it was OCR'd.
    """
    if not shutil.which("pdftoppm") or not shutil.which("tesseract"):
        return None
    d = tempfile.mkdtemp(prefix="ocr-")
    try:
        # PREFER THE EMBEDDED IMAGES OVER RE-RENDERING THE PAGE. A scanned
        # county ordinance is usually one full-page bitonal image per page —
        # Collin's OSSF Rules are 2560x3300 CCITT G4 at 300 DPI — and
        # pdftoppm's job is then to DOWNSAMPLE a 1-bit image to 150 DPI
        # grayscale. That is exactly the operation that manufactures moire,
        # and moire is what makes tesseract's layout analysis explode: the
        # re-rendered page ran past 120 seconds, the native image OCR'd in
        # under two.
        #
        # pdfimages -png extracts the originals losslessly. Fall back to
        # rasterising only where there are no full-page images to extract —
        # a born-digital PDF with a missing text layer, or a page assembled
        # from many small images.
        subprocess.run(["pdfimages", "-png", "-f", "1", "-l", str(max_pages),
                        path, os.path.join(d, "i")],
                       capture_output=True, timeout=900)
        pages = sorted(glob.glob(os.path.join(d, "i-*.png")))
        if not pages:
            subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png",
                            "-l", str(max_pages), path, os.path.join(d, "p")],
                           check=True, capture_output=True, timeout=900)
            pages = sorted(glob.glob(os.path.join(d, "p-*.png")))
        pages = [_deskew(png) for png in pages]
        out = []
        for png in pages:
            # ONE BAD PAGE MUST NOT COST THE DOCUMENT. Montague's title page —
            # a county seal over a noisy scan — ran eight minutes and was still
            # going, while its body pages took under two seconds each. The
            # earlier shape of this loop let a single timeout escape to the
            # outer handler and return None for all 89 pages, which reads to
            # the caller as "OCR produced nothing usable" when 88 pages were
            # fine. Skip the page, mark it, keep the rest.
            try:
                # --psm 3, tesseract's own default, NOT --psm 6. psm 6 means
                # "assume a single uniform block of text", and on a page that
                # is not one — a title block, a two-column table, a signature
                # panel — its layout analysis does not degrade, it hangs.
                # Montague's front matter ran past 120 SECONDS a page under
                # psm 6 and reads in 1.7 under psm 3, with byte-identical text
                # on the body pages where both finish. Eight of the first ten
                # pages were being recorded as "OCR timed out" because of a
                # flag, not because of the scan.
                # OMP_THREAD_LIMIT=1: tesseract's OpenMP threads fight each
                # other on a loaded box — Shackelford's 65 stencil pages ran
                # past 600 SECONDS a page with the default threading and read
                # in under two seconds each with one thread. Not a tuning
                # nicety: it is the difference between a scan being readable
                # here and not.
                r = subprocess.run(["tesseract", png, "stdout", "--psm", "3"],
                                   capture_output=True, timeout=60,
                                   env={**os.environ, "OMP_THREAD_LIMIT": "1"})
                out.append(r.stdout.decode("utf-8", "replace"))
            except subprocess.TimeoutExpired:
                # In practice the pages that blow up are the ones whose
                # text is ROTATED — a signature page scanned sideways, a
                # county seal. Naming the likely cause saves the next person
                # a diagnosis.
                out.append(f"\n[page {os.path.basename(png)} skipped: OCR "
                           f"timed out — usually a rotated signature page, a "
                           f"seal, or a full-page graphic]\n")
        return "\n".join(out)
    except Exception:                                       # noqa: BLE001
        return None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _unwrap_multipart(path: str) -> str:
    """Return a path to the PDF inside a MIME multipart body, if that is what
    this is.

    Collin County's CMS answers a plain GET with Content-Type application/pdf
    and a body that begins "--4b8d3442-301c-4d4b-...", i.e. a multipart
    envelope wrapped around the file. pdftotext scans forward for %PDF and so
    reads SOME of these anyway — it read the 727 KB subdivision regulations
    fine — but not all: the 246 KB OSSF Rules defeated it, presumably because
    the trailing boundary corrupts the xref.

    So cut the envelope off rather than hoping. Find %PDF, find the last %%EOF,
    keep what is between them. Writes a sibling file and returns its path;
    returns the original path unchanged when there is nothing to unwrap, so
    every other document is untouched.
    """
    try:
        with open(path, "rb") as fh:
            body = fh.read()
    except OSError:
        return path
    if body.startswith(b"%PDF") or not body.lstrip().startswith(b"--"):
        return path
    start = body.find(b"%PDF")
    if start < 0:
        return path
    end = body.rfind(b"%%EOF")
    inner = body[start:end + 5] if end > start else body[start:]
    dest = path + ".unwrapped.pdf"
    with open(dest, "wb") as fh:
        fh.write(inner)
    print(f"  unwrapped a MIME multipart envelope: {len(body):,} bytes -> "
          f"{len(inner):,} of PDF")
    return dest


def to_text(path: str) -> str | None:
    """PDF or HTML to text, decided by what the parsers can actually do.

    TRY THE PDF PARSER FIRST AND JUDGE BY THE RESULT, rather than sniffing the
    first bytes. Collin County's server answers with a MIME multipart body —
    Content-Type application/pdf, but the bytes begin "--4aafd8" — and both
    naive rules get it wrong in opposite directions. Reading the magic number
    says "not a PDF" and refuses a document pdftotext handles perfectly
    (it scans forward for the header). Falling through to the HTML branch,
    which is what this used to do, strips tags from binary and returns 347,000
    characters of mojibake; the report then said "NO LOT-AREA LANGUAGE FOUND
    ... the county may set no minimum", which is the same sentence it prints
    for a county that genuinely sets none.

    Third failure that looks like an answer, after the scan and the wrong
    state. The jurisdiction check caught this one by accident — zero Texas
    markers in a document titled COLLIN COUNTY SUBDIVISION REGULATIONS — and
    an accident is not a mechanism.

    -layout because column layout carries meaning: Wilson's lot rule is a
    two-column table, and without it the public-water and well figures
    interleave into one unreadable line.
    """
    path = _unwrap_multipart(path)
    out = path + ".txt"
    try:
        subprocess.run(["pdftotext", "-layout", path, out],
                       check=True, capture_output=True, timeout=180)
        with open(out, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if len(text.strip()) >= 200:
            return text
    except Exception:                                       # noqa: BLE001
        text = ""

    with open(path, "rb") as fh:
        head = fh.read(2048)
    # A GENUINE PDF THAT YIELDED LITTLE TEXT IS A SCAN, NOT AN UNREADABLE FILE,
    # and the caller's density check says so and offers --ocr. Returning None
    # here instead would print "neither a readable PDF nor an HTML page" for
    # Collin's OSSF Rules, which is both wrong and unactionable — it is a
    # perfectly good PDF of photographs of pages.
    if head.startswith(b"%PDF"):
        return text
    if not (b"<html" in head.lower() or b"<!doctype" in head.lower()
            or b"<body" in head.lower()):
        # Not a PDF and not markup. Refusing beats guessing: a multipart or
        # error body run through a tag-stripper produces text, and text
        # produces a confident wrong answer.
        print(f"  NEITHER A READABLE PDF NOR AN HTML PAGE — the body starts "
              f"{head[:24]!r}. Refusing to tag-strip it: binary read as text "
              f"yields a confident 'no rule found'.")
        return None
    with open(path, encoding="utf-8", errors="replace") as fh:
        s_ = fh.read()
    s_ = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s_, flags=re.S | re.I)
    return re.sub(r"<[^>]+>", " ", s_)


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
    print(f"\n{'=' * 78}\n{url}")
    # A LOCAL PATH IS A VALID CANDIDATE. Some county servers cannot be fetched
    # from here at all — Collin's answers a plain urllib GET with a MIME
    # multipart body, Johnson's returns 403 to everything — and the useful
    # move is to pull the file with curl or a browser and read it with the same
    # scan. Telling someone to "fetch it with curl and pass the local file"
    # while offering no way to pass one is just a dead end with instructions.
    if os.path.exists(url):
        dest, n, code = url, os.path.getsize(url), 200
        print(f"  local file, {n:,} bytes — provenance is whatever you know "
              f"about where it came from, so cite the county's URL, not this path")
    else:
        print(f"  host: {host_verdict(url)}")
        dest = os.path.join(workdir, re.sub(r"\W+", "_", url)[-80:] or "doc")
        code, n = fetch(url, dest)
    if not n:
        print(f"  FETCH FAILED (HTTP {code or 'no response'}) — "
              f"record it in cad_local/.research_blocked.json rather than "
              f"losing the attempt")
        return
    if not os.path.exists(url):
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
    tx, foreign = jurisdiction(text)
    # WEIGHT THE SIGNALS, or the alarm stops meaning anything. Wise County's
    # own Development Rules — 162 Texas markers, amended February 2025 — tripped
    # this because they use the word "zoning" while discussing cities. Shouting
    # WRONG STATE at a genuine county document is how a warning gets ignored on
    # the day it is right.
    #
    # DECISIVE terms are the ones Texas cannot have under any reading: a
    # chancery clerk, a county board of supervisors, a probate judge as the
    # county authority, a register of deeds. Those shout regardless. So does
    # zero Texas markers, which is what caught Harrison County Mississippi.
    # Everything else is a note.
    decisive = [f for f in foreign if f in ("Chancery Clerk", "Board of Supervisors",
                                            "Probate Judge as county authority",
                                            "Register of Deeds")]
    if decisive or tx == 0:
        print(f"\n  *** WRONG STATE? *** {tx} Texas marker(s) in this document"
              + (f"; it contains: {', '.join(foreign)}" if foreign else ""))
        print("  Texas has no chancery courts and no county board of "
              "supervisors, and Texas counties cannot zone. Confirm the "
              "jurisdiction before reading a number off this.\n")
    elif foreign:
        print(f"  (note: {tx} Texas markers, but the text also mentions "
              f"{', '.join(foreign)} — probably fine, worth a glance)")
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

    # The document that nearly got encoded as a Texas county's rule.
    ms = ("A subdivision of land does not occur until a deed or subdivision plat "
          "is recorded at the Chancery Clerk's Office. Permission will need to be "
          "granted by the Harrison County Board of Supervisors. It is to the "
          "advantage of the person subdividing to check with the Harrison County "
          "Zoning Department.")
    tx_n, foreign = jurisdiction(ms)
    check(tx_n == 0 and len(foreign) >= 3,
          "Harrison County MISSISSIPPI is caught by its own words — chancery "
          "clerk, board of supervisors, county zoning — with no Texas marker; "
          "the host said only 'third-party', which was far too quiet")
    tx_doc = ("These rules are adopted by the Commissioners Court of Parker "
              "County, Texas under Chapter 232 of the Texas Local Government "
              "Code, and lots shall meet 30 TAC 285.4.")
    tx_n2, foreign2 = jurisdiction(tx_doc)
    check(tx_n2 >= 3 and not foreign2,
          "...and a real Texas ordinance shows several Texas markers and none "
          "of the impossible ones")
    # The signals are not equal, and treating them as equal cost a false alarm
    # on Wise County's own Development Rules — 162 Texas markers, tripped by
    # the word "zoning". A warning that shouts at genuine documents is one
    # people learn to skip on the day it is right.
    _weak = jurisdiction(tx_doc + " see the city zoning ordinance for details")
    check(_weak[0] >= 3 and _weak[1] == ["county zoning"],
          "'zoning' in a document full of Texas markers is reported as a note, "
          "not as WRONG STATE — the caller weights decisive terms differently")
    _hard = jurisdiction(tx_doc + " filed with the Chancery Clerk")
    check("Chancery Clerk" in _hard[1],
          "...but a chancery clerk is decisive no matter how Texan the rest "
          "of the document looks")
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
