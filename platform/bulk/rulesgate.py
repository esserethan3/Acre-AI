"""Five checks a document must pass before its numbers may enter county_rules.yaml.

WHY THIS EXISTS. Twice now the spec has been wrong about the STATUS of a
document rather than about its numbers. Blanco's lot rules sat UNVERIFIED for
weeks because the file that had been read carried DRAFT on its cover; the
adopted copy lived at a different path and its §300.180 was word-for-word the
same, so 427 value leads were gated out over a cover page. The reverse is the
dangerous one, and Zavala is the live example: the file the county currently
publishes is labelled "Public Hearing Draft", and a reader who goes straight
to the acreage table finds numbers that look exactly like adopted law.

A number read out of the wrong document is not a smaller error than a number
read wrong. Both put a figure in the spec that the county would not recognise,
and only one of them is visible later. So this module refuses to let the
reading happen implicitly: before a figure is encoded, the document must
answer all five questions below, and each answer must be evidenced by text
the document actually contains.

    0. TEXT        — is there a text layer to read at all, or is this a scan?
    1. COUNTY      — does the expected Texas county name appear, as a county?
    2. BODY        — is the issuing government body the one entitled to set
                     this rule?
    3. ADOPTED     — is this ADOPTED/APPROVED law, or a draft, proposal or
                     petition?
    4. DATE        — what adoption or amendment date does it carry?
    5. QUOTE       — is the exact sentence the figure comes from present,
                     with the page it sits on?

Checks 1-3 and 5 are BLOCKING: a failure means the document may not be
encoded. Check 4 is MATERIAL, because a genuinely adopted instrument
occasionally carries no date on its face and the county's minutes hold it
instead — that is a provenance gap to record, not grounds to reject the text.

The module deliberately takes TEXT, not a path. CI runs on a checkout with no
county documents in it, so the checks have to be exercisable from fixtures;
`from_pdf` is the optional side door that turns a file into the text and page
list the checks want, and it imports pypdf lazily so the suite never needs it.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field

# Words that mean the instrument is not yet law. "Public hearing draft" is
# Zavala's exact label; "petition" is how a district's creation reads before
# the election that creates it. Matched case-insensitively as whole words so
# that "redrafted" and "proposition" do not trip them.
DRAFT_MARKERS = ("draft", "proposed", "proposal", "petition", "for review",
                 "for discussion", "not for distribution", "preliminary",
                 "working copy", "public hearing draft")

# Words that mean it is. A county order is "adopted" or "approved"; a set of
# subdivision rules is often "approved and accepted"; a district's rules are
# "amended" on a date. Any one of these, anywhere, satisfies the positive
# half of check 3 — the negative half (no draft marker on the cover) is what
# actually does the work.
ADOPTION_MARKERS = ("adopted", "approved", "accepted", "enacted", "ordained",
                    "amended", "effective", "in effect", "duly passed")

# How much of the front of the document counts as "the cover" when the caller
# has no page list. A draft label is a cover-page fact; the body of a real set
# of subdivision rules says "draft plat" and "first draft of the engineer's
# report" freely, and Somervell's adopted rules do exactly that. Scanning the
# whole document for draft words would reject nearly every genuine instrument,
# so the cover is where a draft label is BLOCKING and the body is where it is
# advisory.
#
# A CHARACTER COUNT IS THE FALLBACK, NOT THE DEFINITION. It was the definition
# for one afternoon and the gate's own test caught it: a fixture short enough
# that its body sat inside the first 1,200 characters failed the adoption
# check on the words "draft plat", which is exactly the false rejection the
# window exists to prevent. Where pages are supplied — which is every PDF that
# goes through from_pdf — page one IS the cover and the count is not consulted.
COVER_CHARS = 1200


def _cover(text: str, pages: list[str] | None) -> str:
    return pages[0] if pages else text[:COVER_CHARS]

# The bodies that may set the rules this spec encodes, and the words that
# identify each in the document's own language.
BODIES = {
    "commissioners_court": ("commissioners court", "commissioners' court",
                            "commissioner's court", "commissioners courts",
                            "county judge"),
    "groundwater_district": ("groundwater conservation district",
                             "underground water conservation district",
                             "board of directors", "district rules"),
    "tceq": ("texas commission on environmental quality", "tceq",
             "executive director"),
    "river_authority": ("river authority",),
    "city_council": ("city council", "city commission"),
}

SEVERITY = {"county": "BLOCKING", "body": "BLOCKING", "adopted": "BLOCKING",
            "date": "MATERIAL", "quote": "BLOCKING"}

# A date on the face of an instrument, in the three shapes Texas counties
# actually print: 04/11/22, April 11, 2022, and 11 April 2022.
_MONTHS = ("january|february|march|april|may|june|july|august|september|"
           "october|november|december")
DATE_PATTERNS = (
    re.compile(r"\b(\d{1,2}/\d{1,2}/(?:\d{2}|\d{4}))\b"),
    re.compile(rf"\b((?:{_MONTHS})\s+\d{{1,2}},?\s+\d{{4}})\b", re.I),
    re.compile(rf"\b(\d{{1,2}}\s+(?:{_MONTHS})\s+\d{{4}})\b", re.I),
    re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"),
)


@dataclass
class Check:
    """One question, its answer, and the text that answers it.

    `evidence` is always a span the document actually contains — never a
    paraphrase — because the point of the gate is that a later reader can
    re-find the basis without re-reading the file.
    """
    name: str
    passed: bool
    severity: str
    detail: str
    evidence: str = ""
    page: int | None = None


@dataclass
class Report:
    county: str
    checks: list[Check] = field(default_factory=list)

    @property
    def blocking(self) -> list[Check]:
        return [c for c in self.checks if not c.passed and c.severity == "BLOCKING"]

    @property
    def material(self) -> list[Check]:
        return [c for c in self.checks if not c.passed and c.severity == "MATERIAL"]

    @property
    def ok(self) -> bool:
        """True when nothing BLOCKING failed — i.e. the figures may be encoded.

        A MATERIAL failure does not block: it is a provenance gap that must be
        written into the entry's note, and `status` says so.
        """
        return not self.blocking

    @property
    def status(self) -> str:
        """The provenance status this document earns, in the spec's vocabulary.

        VERIFIED only when every check passed. A document that is plainly
        adopted but carries no date on its face is UNVERIFIED, not VERIFIED:
        the reader can see it is law but cannot say as of when, and the spec's
        `as_of` field would otherwise be a guess.
        """
        if self.blocking:
            return "REJECTED"
        return "UNVERIFIED" if self.material else "VERIFIED"

    def render(self) -> str:
        out = [f"{self.county}: {self.status}"]
        for c in self.checks:
            mark = "ok  " if c.passed else ("FAIL" if c.severity == "BLOCKING" else "gap ")
            where = f" (p.{c.page})" if c.page else ""
            out.append(f"  [{mark}] {c.name:8} {c.detail}{where}")
            if c.evidence:
                out.append(f"           > {c.evidence}")
        return "\n".join(out)


def _norm(s: str) -> str:
    """Collapse the whitespace a PDF text layer invents.

    Extraction routinely splits words across columns and pads them with
    newlines and runs of spaces — Somervell's own rules extract as
    "T h e 1st look plat". Every comparison in this module runs on the
    normalised form so that a quote which is visually present in the document
    is not reported as missing because of the extractor's spacing.
    """
    return re.sub(r"\s+", " ", s).strip().lower()


def _despace(s: str) -> str:
    """The normalised form with ALL spaces removed.

    The last-resort comparison for check 5. A text layer that scatters spaces
    inside words ("O n - S i t e") defeats whitespace collapsing but not this;
    the cost is that it would also match across a word boundary, so it is only
    consulted after the spaced comparison has failed.
    """
    return re.sub(r"[^a-z0-9]", "", s.lower())


def check_county(text: str, county: str) -> Check:
    """Check 1 — the expected county names ITSELF in the document.

    The failure this catches is a file served from the wrong county's document
    centre, or a regional template that names its author county and not the
    one it was filed under. Requiring the phrase "<Name> County" rather than
    the bare name is what makes it a check: "Camp" and "Live Oak" and "Orange"
    are all Texas counties and all ordinary English words, and a bare-name
    match would pass on any of them by accident.
    """
    n = _norm(text)
    want = _norm(f"{county} County")
    if want in n:
        i = n.index(want)
        return Check("county", True, SEVERITY["county"],
                     f"names {county} County",
                     evidence=_excerpt(text, n, i, len(want)))
    # A district's rules name the district, not the county, and are still the
    # right document for the county the district covers. Report that
    # distinctly so the caller can decide, rather than passing it silently.
    bare = _norm(county)
    if re.search(rf"\b{re.escape(bare)}\b", n):
        return Check("county", False, SEVERITY["county"],
                     f"'{county}' appears but never as '{county} County' — "
                     f"confirm this instrument is filed under the county and "
                     f"not merely named for it")
    return Check("county", False, SEVERITY["county"],
                 f"'{county}' does not appear anywhere in the document")


def check_body(text: str, expect: str) -> Check:
    """Check 2 — the issuing body is one entitled to set this rule.

    A county's OSSF minimums come from its Commissioners Court, a district's
    production limits from its Board of Directors. A document from the wrong
    body may be perfectly genuine and still not be law for the figure being
    encoded — a city's subdivision ordinance does not govern the county's
    unincorporated acres, and reading one into a county row would apply a city
    minimum to every rural parcel in it.
    """
    words = BODIES.get(expect)
    if words is None:
        return Check("body", False, SEVERITY["body"],
                     f"unknown body '{expect}' — expected one of {sorted(BODIES)}")
    n = _norm(text)
    for w in words:
        if w in n:
            i = n.index(w)
            return Check("body", True, SEVERITY["body"], f"issued by {expect}",
                         evidence=_excerpt(text, n, i, len(w)))
    return Check("body", False, SEVERITY["body"],
                 f"no sign of {expect} — looked for {list(words)}")


def check_adopted(text: str, pages: list[str] | None = None) -> Check:
    """Check 3 — ADOPTED law, not a draft. The Zavala check.

    Two halves, and the negative one carries the weight. A draft marker on the
    cover is disqualifying: that is precisely the label Zavala's published file
    wears and precisely the label Blanco's superseded copy wore. An adoption
    marker anywhere is the positive half, and it is weak on its own — drafts
    say "proposed to be adopted" all the time — so it cannot rescue a cover
    that says DRAFT.

    A draft word deeper in the body is reported as evidence but does not fail:
    adopted subdivision rules discuss draft plats and preliminary engineering
    reports in their ordinary business, and Somervell's do.
    """
    raw = _cover(text, pages)
    cover = _norm(raw)
    # Longest marker first, so a cover that says "public hearing draft" is
    # reported as that and not as the bare "draft" it also contains. The
    # rejection is the same either way; the DETAIL is what a person reads when
    # deciding whether to go looking for an adopted copy, and "public hearing
    # draft" tells them one exists and when it will be considered.
    for m in sorted(DRAFT_MARKERS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(m)}\b", cover):
            i = cover.index(m)
            return Check("adopted", False, SEVERITY["adopted"],
                         f"cover carries '{m}' — this is not adopted law",
                         evidence=_excerpt(raw, cover, i, len(m)))
    n = _norm(text)
    for m in ADOPTION_MARKERS:
        if re.search(rf"\b{re.escape(m)}\b", n):
            i = n.index(m)
            return Check("adopted", True, SEVERITY["adopted"],
                         f"carries '{m}', no draft marker on the cover",
                         evidence=_excerpt(text, n, i, len(m)))
    return Check("adopted", False, SEVERITY["adopted"],
                 "no adoption language anywhere — nothing says this was ever "
                 "passed, and an undated unsigned text is not an instrument")


def check_date(text: str, pages: list[str] | None = None) -> Check:
    """Check 4 — an adoption or amendment date, if the document carries one.

    MATERIAL rather than BLOCKING. The dates are collected from the cover
    first, because that is where an instrument's amendment history sits and
    the LAST one there is the version in force; a date pulled from the body
    is as likely to be a plat deadline as an adoption.
    """
    cover = _cover(text, pages)
    found: list[str] = []
    for pat in DATE_PATTERNS:
        found += [m.group(1) for m in pat.finditer(cover)]
    if found:
        return Check("date", True, SEVERITY["date"],
                     f"{len(found)} date(s) on the cover; latest in reading "
                     f"order is '{found[-1]}'",
                     evidence=" | ".join(found[-6:]))
    return Check("date", False, SEVERITY["date"],
                 "no adoption or amendment date on the cover — the county's "
                 "minutes hold it; record as_of as the retrieval date and say so")


def check_quote(text: str, quote: str, pages: list[str] | None = None) -> Check:
    """Check 5 — the exact sentence the figure comes from is really there.

    This is the check that ties a number in county_rules.yaml to words a
    person can go and re-read. The spec's notes quote their instruments at
    length precisely so a later reader never has to trust the encoder; this
    makes that discipline mechanical, and it is the check that would catch a
    figure transcribed from a summary, a news article or a memory of the
    document rather than from the document.

    Reported with a page number wherever the caller supplied pages, because
    "it is in the 28-page PDF somewhere" is not provenance.
    """
    n, q = _norm(text), _norm(quote)
    if q and q in n:
        return Check("quote", True, SEVERITY["quote"], "quoted text found",
                     evidence=quote.strip(), page=_page_of(q, pages))
    dn, dq = _despace(text), _despace(quote)
    if dq and dq in dn:
        return Check("quote", True, SEVERITY["quote"],
                     "quoted text found once the extractor's spacing is "
                     "ignored — quote it in the spec as it renders, not as it "
                     "extracts", evidence=quote.strip(),
                     page=_page_of(q, pages, despaced=True))
    return Check("quote", False, SEVERITY["quote"],
                 "the quoted sentence is NOT in this document — the figure "
                 "does not come from the instrument it is being credited to")


def _page_of(nq: str, pages: list[str] | None, despaced: bool = False) -> int | None:
    if not pages:
        return None
    target = _despace(nq) if despaced else nq
    for i, p in enumerate(pages, 1):
        hay = _despace(p) if despaced else _norm(p)
        if target and target in hay:
            return i
    return None


def _excerpt(raw: str, norm: str, i: int, ln: int, pad: int = 60) -> str:
    """A window of the ORIGINAL text around a match found in the normalised copy.

    Indices differ between the two, so the window is recovered by re-finding
    the matched span in the raw text rather than by arithmetic on the
    normalised index — which would drift by exactly the whitespace that made
    normalising necessary.
    """
    frag = norm[i:i + ln]
    pat = re.compile(r"\s*".join(re.escape(ch) for ch in frag if not ch.isspace()),
                     re.I)
    m = pat.search(raw)
    if not m:
        return frag
    a, b = max(0, m.start() - pad), min(len(raw), m.end() + pad)
    return re.sub(r"\s+", " ", raw[a:b]).strip()


# Below this many extracted characters a PDF is treated as having no text
# layer at all rather than as a document that fails the checks. Zavala's
# published subdivision notice extracts to a single newline: it is a scan.
TEXT_LAYER_MIN = 200


def check_text_layer(text: str) -> Check | None:
    """Check 0 — is there any text to check?

    Added after the gate's second live case. Zavala's published subdivision
    document is an image-only scan, and every check ran against an empty
    string and reported "Zavala does not appear anywhere in the document".
    That is true and useless: it reads like a wrong-county finding when the
    real finding is that nothing has been read yet.

    A scan is not a failure of the document, it is a failure of the pipeline
    to have OCR'd it, and the two want opposite responses — one means find a
    different source, the other means run OCR and re-gate. So an empty text
    layer short-circuits with its own message and its own remedy.
    """
    if len(_norm(text)) >= TEXT_LAYER_MIN:
        return None
    return Check("text", False, "BLOCKING",
                 f"no usable text layer ({len(_norm(text))} chars) — this is "
                 f"an image-only scan. OCR it and re-run; nothing here has "
                 f"been read, which is NOT the same as failing a check")


def validate(text: str, *, county: str, body: str = "commissioners_court",
             quote: str = "", pages: list[str] | None = None) -> Report:
    """Run the checks. `Report.ok` is the permission to encode."""
    blank = check_text_layer(text)
    if blank is not None:
        return Report(county, [blank])
    return Report(county, [
        check_county(text, county),
        check_body(text, body),
        check_adopted(text, pages),
        check_date(text, pages),
        check_quote(text, quote, pages),
    ])


def from_pdf(path: str) -> tuple[str, list[str]]:
    """(full text, per-page text) — the optional side door.

    pypdf is imported here and nowhere else so the checks above stay runnable
    on a machine that has never seen a PDF library, which is what CI is.
    """
    try:
        from pypdf import PdfReader
    except ImportError as e:                                    # pragma: no cover
        raise SystemExit("from_pdf needs pypdf: pip install pypdf") from e
    pages = [(p.extract_text() or "") for p in PdfReader(path).pages]
    return "\n".join(pages), pages


def main(argv: list[str]) -> int:                               # pragma: no cover
    import argparse
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("pdf")
    ap.add_argument("--county", required=True)
    ap.add_argument("--body", default="commissioners_court", choices=sorted(BODIES))
    ap.add_argument("--quote", default="",
                    help="the exact sentence the figure is read from")
    a = ap.parse_args(argv)
    text, pages = from_pdf(a.pdf)
    rep = validate(text, county=a.county, body=a.body, quote=a.quote, pages=pages)
    print(rep.render())
    return 0 if rep.ok else 1


if __name__ == "__main__":                                      # pragma: no cover
    raise SystemExit(main(sys.argv[1:]))
