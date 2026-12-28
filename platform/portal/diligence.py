"""
diligence — the Diligence Data Room's reader: a document per site, its text,
and the issues in it.

A workspace uploads the papers a deal produces — the title commitment with
its Schedule B, the survey, the Phase I, the geotechnical report, a
utility's or a district's letter, a zoning letter — and the room reads each
one for what an acquisition officer reads it for: the pipeline and
transmission easements, a mineral reservation, a lien or a lis pendens, an
encroachment, a recognised environmental condition, expansive clay, a
capacity refusal, a moratorium. Every finding carries the rule that fired,
a severity — blocking, material, minor, or good — and a short excerpt kept
in the room. The findings overlay the parcel's record so the readiness
engine states them and takes their weight; the memo lists them without
the excerpts; the team is alerted.

Text comes from a PDF (pypdf, then pdftotext), a .docx (its XML) or a text
file; a scan with no text layer reads as nothing and the room says so.
Nothing is rendered or executed; the file is bytes on disk under a safe
name, read once for its text.
"""
from __future__ import annotations
import functools, html, itertools, os, re, subprocess, zipfile
from typing import NamedTuple

from denials import (DATA, DENIER, NO, NONE, NOT, PLACED, REGISTER, SCOPE, THE, VERBS,
                     bounds, denied, heading, leads, named, prose, supposed)

KINDS = {"title": "Title commitment", "survey": "Survey", "phase1": "Phase I environmental site assessment", "geotech": "Geotechnical report",
         "utility": "Utility letter", "water": "Water or district letter", "zoning": "Zoning or entitlement letter", "appraisal": "Appraisal", "other": "Other document"}
SEVERITY = ("blocking", "material", "minor", "good")
MAX_TEXT = 2_000_000
EXCERPT = 160
READER = 2                  # raised when the reading changes: the monitor then reads the papers on file again
MOST = 2_000                # mentions of one thing that are looked at in a paper
# what stands between a line and its easement: up to 80 letters of a sentence, over the stops of "Co.", "No. 5", "Vol."
_NEAR = (r"([^.\n]|(?<=\b(?:co|no|pg))\.|(?<=\b(?:inc|ltd|vol))\.|(?<=\b(?:corp|elec))\.|(?<=\b[a-z])\."
         r"|\.(?=[ ,]*(?-i:[\da-z]))){0,80}?")
# "no legal access", "does not have any known access", "without recorded access", "lack of a right of access"
_NO_ACCESS = (r"(?:no|without|not have|lack(?:s|ing| of)?) (?:"
              r"(?:an?|any|the|known|apparent|visible|legal|physical|recorded|record|deeded|insurable|existing"
              r"|documented|permanent|or|and) ){0,5}(?:right of )?access"
              r"(?! easements?| roads?| restrictions?| agreements?| limitations?| controls?| points?| gates?)")

# (kind, key, label, severity, pattern) — a rule fires once per document with the count of its matches and the first excerpt.
RULES: list[tuple[str, str, str, str, str]] = [
    ("title", "no_access", "no access of record — landlocked", "blocking",
     rf"\b({_NO_ACCESS}|no (recorded |record |known )?easements? (for|of|providing) access|landlocked"
     rf"|access: none)\b"),
    ("title", "lien", "a lien, judgment or lis pendens", "blocking",
     r"\b(lis pendens|judgment liens?|(federal )?tax liens?|abstracts? of judgment"
     r"|(mechanic|laborer|materialm[ae]n)['’]?s?['’]?"
     r"(?:(?:,| and| or| &|, and|, or) (?:mechanic|laborer|artisan|contractor|materialm[ae]n)['’]?s?['’]?){0,4}"
     r" liens?|deed of trust to secure)\b"),
    ("title", "pipeline_easement", "a pipeline easement", "material",
     rf"\b(pipe ?lines?|gas (?:lines?|transmission)|crude|petroleum)\b{_NEAR}\b(easements?|rights?[- ]of[- ]way)\b"
     rf"|\b(easements?|rights?[- ]of[- ]way)\b{_NEAR}\b(pipe ?lines?|gas (?:lines?|transmission))\b"
     r"|\bpurpose: (?:[\w-]+ ){0,3}pipe ?lines?\b"),
    ("title", "transmission_easement", "a transmission-line easement", "material",
     rf"\b((?<!gas )transmission|electric(al)? (line|transmission)|power lines?|oncor|aep|cps energy|centerpoint|lcra"
     rf"|electric coop)\b{_NEAR}\b(easements?|rights?[- ]of[- ]way)\b"
     rf"|\b(easements?|rights?[- ]of[- ]way)\b{_NEAR}\b((?<!gas )transmission|electric(al)? (line|transmission)"
     rf"|power lines?|oncor|aep|cps energy|centerpoint|lcra|electric coop)\b"
     r"|\bpurpose: (?:[\w-]+ ){0,3}((?<!gas )transmission|power lines?)\b"),
    ("title", "minerals", "a mineral reservation or severed mineral estate", "material",
     r"\b(mineral (reservations?|interests?|estates?|rights)"
     r"|reserv(ed?|es|ations?|ing) (of )?(all )?(the )?(oil|gas|minerals)|oil,? gas,? (and|&) (other )?minerals"
     r"|minerals were reserved|royalty interests?)\b"),
    ("title", "surface_waiver", "a surface-use waiver on the minerals", "good",
     r"\b(surface (use )?waivers?|waivers? of surface (use|rights))\b"),
    ("title", "restrictions", "restrictive covenants or deed restrictions", "material",
     r"\b(restrictive covenants?|deed restrictions?|declarations? of (covenants|restrictions)|use restrictions?)\b"),
    ("title", "og_lease", "an oil and gas lease of record", "material",
     r"\b(oil,? (and |& )?gas(,? (and |& )(other )?minerals?)? leases?|mineral leases?"
     r"|leases? (for|of) (all )?(the )?((coal|lignite|sulphur),? )*oil,? (and |& )?gas)\b"),
    ("title", "encroachment", "an encroachment", "material", r"\bencroach(es|ed|ments?|ing)?\b"),
    ("title", "easement", "a utility, drainage or access easement", "minor",
     r"\b(utility|drainage|access|roadway|water ?line|sewer|telephone|communications?) (line )?easements?\b"),
    ("survey", "encroachment", "an encroachment shown", "material", r"\bencroach(es|ed|ments?|ing)?\b"),
    ("survey", "gap", "a gap, overlap or hiatus at a boundary", "material",
     r"\b(gaps?|gores?|overlaps?|hiatus(es)?|conflicts?)\b([^.;:\n]|\.(?=\d)){0,40}?\b(in|at|with|along|between|on) "
     r"(?:(?:the|said|our|their|its|a|common|adjoining|property|(?:north|south|east|west)(?:erly)?) ){0,4}"
     r"(boundar(y|ies)|lines?|adjoiners?|deeds?|tracts?|addition|subdivision)\b"
     r"|\b(boundary|deeds?) (calls? )?(gaps?|overlaps?|conflicts?)\b"),
    ("survey", "no_access", "no access shown", "blocking", rf"\b({_NO_ACCESS})\b"),
    ("survey", "fence", "a fence off the line", "minor",
     r"\bfence([^.\n]|\.(?=\d)){0,50}\b(off|not on|outside|inside|over)( of)? "
     r"(?:(?:the|said|its|common|property|(?:north|south|east|west)(?:erly)?) ){0,4}(line|boundary)\b"),
    ("survey", "flood", "a flood zone shown", "minor",
     r"(?<!north )(?<!south )(?<!central )\bzone(?:s|\(s\))?(?: designation(?: of)?)?"        # but the State's grid's
     r"(?: [“”'‘’\x22]?(?-i:[BCDX])[“”'‘’\x22]?(?: \((?:un)?shaded\))?(?:,? and|,? or| &|,))* ?"
     r"[:(–-]? ?[“”'‘’\x22]?(?-i:AE?|AH|AO|A\d\d?|VE?)\b(?!\W{1,3}(?:agricultur|soil))"),
    ("survey", "line_crossing", "a pipeline or power line crossing shown", "minor",
     r"\b(pipelines?|power lines?|transmission lines?|overhead (electric|lines?))\b"),
    ("phase1", "rec", "a recognised environmental condition", "material",
     r"(?<!historical )(?<!historic )(?<!historically )(?<!controlled )"
     r"(\brecogni[sz]ed environmental conditions?( \((?-i:RECs?)\))?|\b(?-i:REC[sS]?)\b(?!['’]D))"),
    ("phase1", "crec", "a controlled recognised environmental condition", "material",
     r"\b(controlled recogni[sz]ed environmental conditions?( \((?-i:CRECs?)\)|\b)|controlled (?-i:RECs?)\b"
     r"|(?-i:CREC[sS]?)\b)"),
    ("phase1", "hrec", "a historical recognised environmental condition", "minor",
     r"\b(historic(?:al|ally)? recogni[sz]ed environmental conditions?( \((?-i:HRECs?)\)|\b)"
     r"|historic(?:al)? (?-i:RECs?)\b|(?-i:HREC[sS]?)\b)"),
    ("phase1", "ust", "an underground storage tank", "material",
     r"\b(underground storage tanks?|(?-i:UST[sS]?)|above[- ]?ground storage tanks?|(?-i:AST[sS]?))\b"),
    ("phase1", "landfill", "a landfill, dump or disposal area", "material",
     r"\b(landfills?|dump(ing)? (sites?|areas?)|disposal (pits?|areas?)|debris piles?)\b"),
    ("phase1", "oilgas", "oil and gas wells or pits on or near the site", "material",
     r"\b(oil (and|&|or) gas wells?|plugged wells?|abandoned wells?|tank batter(y|ies)|saltwater disposal"
     r"|mud pits?)\b"),
    ("phase1", "acm", "asbestos or lead-based paint", "minor",
     r"\b(asbestos|lead[- ]based paint|(?-i:ACM[sS]?))\b"),
    ("phase1", "clean", "no recognised environmental conditions", "good", ""),
    ("geotech", "expansive", "expansive clay — a stiffened or pier foundation", "material",
     r"(?<!non[- –])(?<!non -)(?<!low-)\b(expansive (clay|soil)s?|high(ly)? plastic(ity)? clays?"
     r"|potential vertical rise|(?-i:PVR)|shrink[- ]swell)\b"),
    ("geotech", "fill", "undocumented fill", "material",
     r"\b(undocumented fill|uncontrolled fill|fill material of unknown)\b"),
    ("geotech", "groundwater", "groundwater encountered in the borings", "minor",
     r"\bground ?water (was |were )?(encountered|observed|measured)\b"),
    ("geotech", "rock", "rock excavation", "minor",
     r"\b(rock excavation|bedrock|limestone (was )?encountered|hard rock)\b"),
    ("geotech", "piers", "drilled piers recommended", "minor",
     r"\b(drilled piers?|pier and beam|deep foundations?)\b"),
    ("utility", "refused", "capacity refused or not available", "blocking",
     r"\b(capacity (is )?(not |un)available|can(not| not|['’]t) (serve(?! as\b)|be served)"
     r"|(unable|not( be)? able) to (serve|provide ([\w-]+ )?service)|decline[sd]? to serve"
     r"|(no|insufficient|inadequate|not (enough|sufficient|adequate)|not have|lacks?)"
     r"( (the|any|enough|sufficient|adequate|available|additional|spare|excess|remaining|necessary|required)){0,3}"
     r"( (electric(al)?|transmission|distribution|system|substation|firm))? capacity"
     r"(?! (upgrades?|constraints?|limits?|limitations?|issues?|concerns?|charges?|shortfalls?|problems?"
     r"|restrictions?|shortages?|deficits?|deficienc(y|ies)|increases?|improvements?|expansions?|stud(y|ies)"
     r"|analys[ei]s|reservations?|fees?|or pressure|(is|are|was|will be|would be) (required|needed|necessary)))"
     r"(?!-))\b"),
    ("utility", "capacity", "capacity stated in megawatts", "good", r"\b\d{1,4}(\.\d+)?\s?MW\b"),
    ("utility", "in_service", "an in-service date stated", "good",
     r"\b(in[- ]service|energi[sz]ed?|energization)\b[^.\n]{0,40}\b(20\d\d|q[1-4])\b"),
    ("utility", "study", "a study or deposit required first", "minor",
     r"\b(system impact stud(y|ies)|facilities stud(y|ies)|load stud(y|ies)|study (fee|deposit)"
     r"|interconnection stud(y|ies))\b"),
    ("water", "denied", "a permit denied or a moratorium", "blocking",
     r"\b(denied(?! no\b)|moratori(?:um|ums|a)|suspended(?! solids)|cannot be permitted"
     r"|no new permits(?! ([\w ]{0,25}? )?(needed|required|necessary|requested|denied)))\b(?! in \d+: 0)"),
    ("water", "will_serve", "a will-serve commitment", "good", r"\bwill[- ]serve\b(?! (as|to)\b)"),
    ("water", "afy", "acre-feet stated", "good", r"\b\d[\d,]*(\.\d+)?\s?(acre[- –]?feet|acre[- –]?ft|AF/yr"
                                                 r"|AFY)\b"),
    ("water", "spacing", "a spacing or production limit", "minor",
     r"\b(spacing (rules?|requirements?)|production limits?|per[- ]acre (limit|allocation)|allowable production)\b"),
    ("zoning", "rezoning", "a rezoning required", "material",
     r"\b(rezon(e|ing) (is |would be |will be )?(required|necessary|needed)|not (a )?permitted use|prohibited uses?"
     r"|not permitted)\b"),
    ("zoning", "sup", "a specific use permit", "minor",
     r"\b(specific use permits?|special use permits?|conditional use permits?|(?-i:SUP|CUP))\b"),
    ("zoning", "by_right", "permitted by right", "good",
     r"\b(permitted (use )?by right|permitted use|allowed by right)\b"),
    ("zoning", "moratorium", "a moratorium", "blocking", r"\bmoratori(um|ums|a)\b"),
    ("appraisal", "value", "a value stated", "good", r"\$\s?\d[\d,]{4,}"),
]
GENERIC: list[tuple[str, str, str, str, str]] = [
    ("*", "lis_pendens", "a lis pendens or litigation", "blocking",
     r"\b(lis pendens|pending litigation|lawsuits?)\b"),
    ("*", "condemnation", "condemnation or eminent domain", "material",
     r"\b(condemnation(,? (or |and |by )?eminent domain)?|eminent domain)\b"),
]


def _sort(path: str, name: str) -> str:
    """The ending that a file's own first bytes call for; that of its name, where they say nothing."""
    with open(path, "rb") as fh:
        head = fh.read(2048)
    if b"%PDF-" in head[:1024]:
        return ".pdf"
    if head.startswith(b"PK\x03\x04"):
        return ".docx"
    ext = os.path.splitext(name or path)[1].lower()
    if re.fullmatch(r"\.\w{1,5}", ext) or b"\0" in head:
        return ext
    try:
        head[:2000].decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start < 1990:                                   # not a letter that is cut in two at the end
            return ext
    return ".txt"


def _word(xml: str) -> str:
    """The text of a Word file, a paragraph to a part of its own, an item of a list marked as one."""
    out = []
    xml = re.sub(r"</w:p>\s*(?=</w:tc>)", " ", xml).replace("</w:tr>", "</w:p>")      # a table's row is a line
    xml = re.sub(r"<w:(delText|instrText)\b[^>]*(?<!/)>.*?</w:\1>", "", xml, flags=re.S)
    for p in xml.split("</w:p>"):
        text = re.sub(r"<w:p?tab\b(?! w:val)[^>]*/>|</w:tc>", " ", p)
        text = re.sub(r"<w:noBreakHyphen\b[^>]*>", "-", text)
        text = re.sub(r"<[^>]+>", "", re.sub(r"<w:(?:br|cr)\b[^>]*>", "\n", text))
        rows = [" ".join(x.split()) for x in html.unescape(text).split("\n")]
        item = re.search(r'<w:numPr>|<w:pStyle w:val="List(?:Bullet|Number)', p)
        out.append(("• " if item else "") + "\n".join(rows))
    return "\n\n".join(out)


def extract_text(path: str, name: str = "") -> tuple[str, str]:
    """(text, method) from a PDF, a .docx or a text file; ('', 'none') where nothing readable."""
    try:
        ext = _sort(path, name)
        if ext in (".txt", ".md", ".csv", ".json", ".htm", ".html"):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                t = fh.read(MAX_TEXT)
            return (html.unescape(re.sub(r"<[^>]+>", " ", t)) if ext in (".htm", ".html") else t), "text"
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                return _word(z.read("word/document.xml").decode("utf-8", "replace"))[:MAX_TEXT], "docx"
        if ext == ".pdf":
            t = ""
            try:
                import pypdf
                with open(path, "rb") as fh:
                    r = pypdf.PdfReader(fh)
                    t = "\n".join((p.extract_text() or "") for p in r.pages[:400])
            except Exception:
                t = ""
            if len(t.strip()) < 50:
                try:
                    out = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=60)
                    t2 = out.stdout.decode("utf-8", "replace")
                    if len(t2.strip()) > len(t.strip()):
                        t = t2
                        return t[:MAX_TEXT], "pdftotext"
                except Exception:
                    pass
            return (t[:MAX_TEXT], "pypdf" if t.strip() else "none")
    except Exception:
        return "", "none"
    return "", "none"


def guess_kind(name: str, text: str) -> str:
    n = (name or "").lower(); t = (text or "")[:20000].lower()
    kinds = (("title", ("title commitment", "schedule b", "commitment for title")),
             ("survey", ("alta", "land title survey", "boundary survey", "surveyor")),
             ("phase1", ("phase i", "environmental site assessment", "astm e1527")),
             ("geotech", ("geotechnical", "boring log", "borings")),
             ("utility", ("hosting capacity", "interconnection", "substation", "megawatt", " mw ")),
             ("water", ("groundwater", "acre-feet", "conservation district", "will-serve", "will serve")),
             ("zoning", ("zoning", "rezoning", "land use", "specific use permit")),
             ("appraisal", ("appraisal report", "appraised value")))
    named = [k for k, words in kinds if any(w in n for w in words)]
    if not named and re.search(r"(?:this is to|hereby|undersigned) certif(?:y|ies)[^.]{0,250}\bsurvey", t):
        return "survey"                                      # which names the commitment and its Schedule B as often
    return (named + [k for k, words in kinds if sum(t.count(w) for w in words) >= 2] + ["other"])[0]


# the name of a thing in the paper's own terms, its scope or its table of what was looked for
_TERM = re.compile(r"\b(?:the terms?|terms? (?:such as|like)|(?:is|are|as) defined|definitions?|means?|purpose"
                   r"|objectives?|goal|in accordance with|to (?:identify|evaluate|assess|determine|address)"
                   r"|identif(?:ying|ication)|for the presence|potential for|acronyms?|abbreviations?|E ?1527"
                   r"|user of this|practice)\b", re.I)
_OVER = re.compile(r"(?:(?!\b(?:not|never|\w+n['’]t|until|unless|if|once|when|will|shall|may|might|can|could|would"
                   r"|should|to be)\b)[^.;]){0,60}\b(?:lifted|expired|ended|lapsed|repealed|rescinded|terminated"
                   r"|withdrawn|no longer in (?:effect|force|place))\b(?!\s*[:?]\s*no\b)", re.I)
_ENDED = re.compile(r"(?:(?!\b(?:not|never|but|and|will|shall|must|be|to the extent)\b)[^.;]){0,60}?\b"
                    r"(?:was|were|has|have|is|are)\s+(?:been\s+|fully\s+"
                    r"|(?:satisfied|abandoned|paid|settled) and\s+)*"
                    r"(?:released|expunged|terminated|expired|satisfied|vacated|dismissed|withdrawn|cancell?ed"
                    r"|bonded (?:around|over))\b"
                    r"(?!\s+(?:as to|in part|only|upon|when|if))"
                    r"|(?:(?!\b(?:not|never|but|and|will|shall|must|be|if|when|until)\b)[^.;]){0,60}?"
                    r"\s(?:expired\b|terminated\b(?=\s+(?:in|on|by)\b|\s*(?:[.;,]|$)))", re.I)
# an item that is struck off the commitment's list: "Item No. 1, Schedule B, is hereby deleted"
_STRUCK = re.compile(r"(?:(?!\b(?:not|never|but|will|shall|must|be|may|if|when|until|upon|only|race)\b)[^;]){0,160}?"
                     r"\b(?:is|are|was|were|has been|have been) (?:(?:hereby|intentionally|now) )?(?:deleted|omitted)\b"
                     r"(?! (?:to the extent|as to|upon|if|insofar|when|once))", re.I)
_REFUSED = re.compile(r"\b(?:not|never|cannot|\w+n['’]t|unable to|decline[sd]? to|refuse[sd]? to"
                      r"|denied (?:the|your|an?) (?:request|application)|insufficient|inadequate)\b"
                      r"(?! (?:exceed|more|less|greater|later|exempt))"
                      r"(?!.*\b(?:more|less|greater|later|excess) (?:than|of)\s*$)"
                      r"(?:(?!\b(?:but|however|although|except|because|since|and (?:the|it|we|a)"
                      r"|as (?:the|it|your|this))\b)[^;:,]){0,80}$", re.I)
_REFUSED_AFTER = re.compile(r"(?:(?!\b(?:but|however|and)\b)[^;:,]){0,60}\b"
                            r"(?:not|never|cannot|\w+n['’]t|unavailable|denied|refused)\b"
                            r"(?! (?:exceed|more|less|later|requir|need))", re.I)
# a figure is refused where it is not given, and not where it is not all: "40 MW is not available", "the 40 MW is not
# firm"
_NOT_GIVEN = re.compile(r"(?:(?!\b(?:but|however|and)\b)[^;:,]){0,60}\b"
                        r"(?:(?:not|never|cannot|\w+n['’]t)\s+(?:"
                        r"(?:be|been|yet|currently|now|presently|have|has)\s+)*"
                        r"(?:available|served?|provided?|supplied|supply|committed?|granted|guaranteed?|possible"
                        r"|permitted|allowed|approved|issued?|included?|assured|exist)|unavailable|denied"
                        r"|refused)\b", re.I)
_FORM = re.compile(r"following restrictive covenants? of record itemized below"
                   r"(?:\s*\((?:we|the company) must (?:either )?insert specific recording data or delete this"
                   r" exception\.?\))?[:.]*(?P<data>[\s\S]{0,400}?)(?=\n\s*\(?(?:2|3|b)[.)]|$)", re.I)
_RIGHTS = re.compile(r"rights|interest|estate|^oil", re.I)
# what goes with the land that is sold: "the mineral rights are included in the sale"
_SOLD = re.compile(r"[^.;]{0,40}?\b(?:(?:is|are|be) (?:also )?included\b"
                   r"|(?:will|shall|to) (?:also )?(?:be )?(?:includ|convey|pass|transfer|go)"
                   r"|(?:pass|go|run|convey)(?:es)? with\b|owned by (?:the )?seller)", re.I)
_CONVEYED = re.compile(r"\b(?:convey|includ|pass|transfer|own|sold|go with)\w*", re.I)
_LOW = re.compile(r"(?:(?!\b(?:reduc\w*|exceeds?|above|allowable|limit|compared|but)\b"
                  r"|\d\s*(?:to \d|-?inch|[½¼¾]))[^;]){0,60}?"
                  r"(?:[:=<≤]|\b(?:less than|under|below|up to|about|approximately|of|is|be|from|at))\s*"
                  r"(?:(?:[½¼¾]|\d/\d|0?\.\d+)\s*(?:to|-|–)\s*)?"
                  r"(?:an?|one|[½¼¾]|\d/\d|half|0?\.\d+|1(?:\.0+)?)[ -]?(?:half )?(?:an )?inch(?:es)?\b"
                  r"(?!\s*to|[^.;]*\b(?:[2-9]|1\d)[ -]?inch)", re.I)
_NOTICE = re.compile(r"may not be covered by the policy|unwilling to insure title|exclusion or exception to the "
                     r"minerals|obligation to determine the ownership", re.I)
_BLANKET = re.compile(r"all leases, grants, exceptions,? or reservations of coal, lignite, oil, gas,? and other "
                      r"minerals|there may be leases, grants, exceptions,? or reservations of mineral", re.I)
_DEFINED = re.compile(r"\s*(?:(?:is|are)\s+(?:[\w-]+\s+){0,3}?(?:presence|releases?|conditions?|terms?|C?H?RECs?"
                      r"|recogni[sz]ed|those|any)\b|means?\b|refers? to\b"
                      r"|[:—–-]\s*(?:\(\d\)\s*)?(?:the presence of"
                      r"|(?:an? )?(?:(?:previous|past) release of|recogni[sz]ed))\b)", re.I)
# "a controlled recognized environmental condition refers to a REC that ...", "ASTM defines a REC as"
_OF_TERM = re.compile(r"\W*(?:[\d.]+\s+)?(?:an?\s+)?(?:(?:astm|the (?:standard|practice))\b[^.]*\bdefines?"
                      r"|(?:(?:controlled|historical)\s+)?(?:recogni[sz]ed environmental conditions?|C?H?RECs?)"
                      r"(?:\s*\(C?H?RECs?\))?\s*(?:is|are|means?|refers? to|[:—–-]))\s*(?:an?|the)?\s*$", re.I)
_ASIDE = re.compile(r"\b(?:other than|except(?: for)?|but)\b(?!.*\b(?:other than|except|but)\b)", re.I)
_BEARS = re.compile(r"\b(?:is|are|was|were|be|as|remains?|poses?|meets? the definition of|the)\s+"
                    r"(?:(?:also|therefore|thus|likewise)\s+)?(?:an?\s+)?$", re.I)
_CONDITIONS = re.compile(r"\b(?:revealed|identified|represents?|constitutes?|considered)\b", re.I)
_HIT = re.compile(r"\b(?:one|two|three|four|five|several|\d+|it|site|property|tract)\b[^.;\n]{0,60}?\b"
                  r"(?:is|are|was|were) (?:also )?(?:listed|identified|found|mapped|shown|located|registered)\b"
                  r"|\bthere (?:is|are|was|were) (?!no\b|none\b)\w+", re.I)


@functools.lru_cache(maxsize=2)
def _databases(t: str) -> int:
    """Where a radius map report comes to say what each database holds: the last part of a Phase I's papers."""
    at = t.upper().find("\nGOVERNMENT RECORDS SEARCHED")
    return at if at >= 0 else len(t)


@functools.lru_cache(maxsize=2)
def _unmapped(t: str) -> list[tuple[int, int]]:
    """Where a radius map report lists the databases that had nothing to map."""
    return [m.span() for m in re.finditer(r"DATABASES WITH NO MAPPED SITES[\s\S]{0,30000}?"
                                          r"(?=\n\W*(?:DATABASES WITH|SURROUNDING SITES|MAPPED SITES|UNMAPPABLE"
                                          r"|ORPHAN|EXECUTIVE SUMMARY)|$)", t)]


# a table's row "B-1  25  Not encountered  Dry": what stands behind the boring's name and depth; and a dry one's cell
_BORING = re.compile(r"\b(?-i:[A-Z]{1,3})-?\d+ \d+(?:\.\d+)?((?: (?!(?-i:[A-Z]{1,3})-?\d+ \d)[^ \n]+)*)", re.I)
_DRY = re.compile(r"\b(?:dry|none|n/?e|not (?:encountered|observed))\b", re.I)


@functools.lru_cache(maxsize=2)
def _low_rise(t: str) -> bool:
    """Whether a paper gives its potential vertical rise as an inch or less, and nowhere as more or as high."""
    table = re.search(r"\b(?:PVR|vertical rise)\W*\((?:in|inches)\.?\)\n"
                      r"((?:\S+[^\n]* \d*\.?\d+(?:\n|$)){1,40})", t, re.I)
    if table:
        return max(float(row.split()[-1]) for row in table[1].split("\n") if row) <= 1
    said = [t[m.end():m.end() + 140]
            for m in itertools.islice(re.finditer(r"vertical rise|\bPVR\b", t, re.I), MOST)
            if not re.search(r"\breduc\w*[^.;]{0,30}$", t[max(0, m.start() - 60):m.start()], re.I)]
    return any(map(_LOW.match, said)) and not any(re.match(
        r"[^.;\n]{0,80}?\b(?:high|moderate|excessive|(?:[2-9]|[1-9]\d|1\.[1-9]\d*|1 ?[½¼¾])"
        r"(?:\s*(?:to|-|–)\s*[\d.]+)?[ -]?inch)",
        x, re.I) for x in said)


class _Mention(NamedTuple):
    """What a rule matched, and the sentence round it."""
    kind: str
    key: str
    pat: str
    t: str                                                   # the paper, in prose
    a: int                                                   # the thing, t[a:b], in the sentence t[s:e]
    b: int
    s: int
    e: int
    what: str                                                # all that the rule matched
    head: str                                                # what stands before it in the sentence, and behind it
    tail: str


# Each of these says of a mention that it is told as so (True), that it is not (False), or nothing (None: the sentence
# is then read as any other, by denied, named and supposed).

def _form_covenants(x: _Mention) -> bool | None:
    """The State's form of a commitment: "1. The following restrictive covenants of record itemized below": they are
    there where recording data follow, and not where the item is deleted."""
    f = _FORM.search(x.t, max(0, x.a - 80), x.b + 700)
    if not f or not f.start() <= x.a < f.end():
        return None
    data = re.split(r"\bnone of record\b", f["data"], maxsplit=1, flags=re.I)[0]
    # (but "deleted to the extent they violate 42 USC 3604(c)" deletes nothing)
    gone = re.search(r"\bdeleted\b(?! (?:to the extent|as to|upon|if|insofar))",
                     re.sub(r"[^.]*\brace\b[^.]*", "", data), re.I)
    return bool(DATA.search(data)) and not gone


def _encroachments(x: _Mention) -> bool | None:
    """The form's own exception of what a survey would show, an endorsement's name, or what a survey is to show."""
    if (re.match(r" or protrusions,? or (?:any )?overlapping", x.tail, re.I)
            or re.search(r"\bconstruction projects? on (?:any )?immediately adjoining\b[^.;]*$"
                         r"|\bany (?:and all )?matters\b[^.;]*$", x.head, re.I)
            or re.search(r"\bthe term\W+encroachments?\W+(?:includes?|means)\b", x.t[x.s:x.e], re.I)):
        return False                                         # the form, the affidavit T-47, the policy's own terms
    if x.kind == "title" and x.what.lower() == "encroachments" and re.search(
            r"\bT-19\b|minerals endorsement|\bsurvey\b[^.;]{0,60}\b(?:must |to )?show(?:ing)?\b"
            r"(?! (?:that|an?|the)\b)|\bwould be (?:disclosed|shown)\b|\bcurrent survey\b|\bmay (?:insure|be made)\b"
            r"|\bnot shown by the public records\b", x.head + x.what + x.tail, re.I):
        return False
    return None


def _access(x: _Mention) -> bool | None:
    """What the policy covers: "4. No right of access to and from the Land"; no access to something else."""
    if re.fullmatch(r"\W*(?:\w{1,3}\.\s+)?(?:no|lack of an?) right of access to and from the"
                    r" land\W*", x.t[x.s:x.e], re.I):
        return False
    if re.search(r"\binsures\b(?! that\b)[^.]*\b(?:insured|against|loss)\b", x.t[x.s:x.e + 90], re.I):
        return False
    if re.match(r"\s+(?:(?:was|is) (?:given|provided|granted|permitted|allowed|available)\b"
                r"|to (?:\w+ ){0,3}(?:water|sewer|utilit\w+|electric\w*|gas|information|records?|files?|buildings?"
                r"|interior|roof|attic)\b)", x.tail, re.I):
        return False
    if x.what.lower() == "landlocked" and re.match(r"\W*unless\b", x.head, re.I):
        return True                                          # "unless one is obtained the tract is landlocked"
    return None


def _minerals(x: _Mention) -> bool | None:
    """The form's notice on minerals and its exception of them by rote; minerals that go with the land sold."""
    if _NOTICE.search(x.t[x.s:x.e]) or any(
            m.start() <= x.a < m.end() for m in _BLANKET.finditer(x.t, max(0, x.a - 120), x.b + 40)):
        return False
    if re.search(r"\bno (?:[\w-]+ )?severance of (?:the |any )?$", x.head, re.I) or x.what[:3].lower() == "oil" and (
            re.search(r"\bleases? (?:for|of|covering) (?:all )?(?:the )?"
                      r"(?:(?:coal|lignite|sulphur),? )*$", x.head, re.I)):
        return False                                         # "no severance of the mineral estate"; a lease of them
    if re.match(r"[^.;]*\bwithout (?:any )?(?:exception or )?reservations?\b(?! of)", x.tail, re.I):
        return False
    if re.match(r"\s*(?:(?:owned|held) by (?:the )?(?:seller|grantor)|to be conveyed)\W+"
                r"(?:0 ?%|0(?:\.0+)? percent|none|zero)|\W+none (?:is |are )?"
                r"(?:owned|held|conveyed|to be conveyed)\b", x.tail, re.I):
        return True                                          # "mineral estate owned by seller: 0%"
    if re.search(r"\b(?:conveys?|sells?|sold)\b(?:(?!\bexcept)[^.;])*\b(?:together with|including)\s+"
                 r"(?:all\s+|of\s+|the\s+)*$",
                 x.head, re.I):
        return False                                         # "conveys the property, together with all oil and gas"
    if _RIGHTS.search(x.what) and (_CONVEYED.search(x.tail[:60]) or _CONVEYED.search(x.head[-60:])
                                   or re.search(r"\bwithout\s+(?:the\s+)?$", x.head, re.I)):
        near = x.head[-70:] + " " + x.tail[:60]              # a sale without the minerals is what is looked for
        return not _SOLD.match(x.tail) or bool(
            re.search(rf"\b(?:{NOT}|no|without|reserv\w*|retain\w*|except\w*|exclud\w*)\b", near, re.I))
    return None


def _term(x: _Mention) -> bool | None:
    """What "recognised environmental condition" means, or what the assessment was for."""
    asked = re.search(r"\b(?:identify(?:ing)?|identification of|regarding|with respect to|likelihood of|existence of"
                      r"|other than|include|classified as)\s+(?:any )?(?:C?H?RECs?,? (?:and |or )?)*$", x.head, re.I)
    means = _OF_TERM.match(x.head) or (
        re.fullmatch(r"\W*(?:[\d.]+\s+)?(?:an?)?\s*", x.head, re.I) and _DEFINED.match(x.tail))
    where = not x.head.strip() and re.match(r" are (?:discussed|described|listed|presented|summarized)"
                                            r" in\b", x.tail, re.I)
    named_so = _TERM.search(x.head + " " + x.tail[:60])
    more = re.search(r"\b(?:additional|other|further)\s+$", x.head, re.I) and re.match(
        r" (?:could|may|might)\b", x.tail, re.I)
    if asked or means or where or more or named_so and not _CONDITIONS.search(x.head) and not _BEARS.search(x.head):
        return False
    return None


def _database(x: _Mention) -> bool | None:
    """A register's name: "the UST database was reviewed"."""
    if re.match(r"(?:/\w+)?\)?(?:,?\s+(?:(?:and|or|and/or)\s+)?(?-i:[A-Z]{2,5})s?)*\s+"
                r"(?:databases?|lists?|inventor(?:y|ies)|registr(?:y|ies)|program)\b"
                r"(?![^.;]*\s(?:yes|[1-9]\d?)\s*$)", x.tail, re.I) and (
            not re.search(r"(?<!not )\b(?:listed|identified|included|registered|appears?)\s+(?:on|in)\s+(?:the\s+)?"
                          r"(?:\w+\s+){0,2}$", x.head, re.I)):
        return False
    return None


def _register(x: _Mention) -> bool | None:
    """A register's own account of what it lists; what was looked for, and not said to be found."""
    t, s, e = x.t, x.s, x.e
    if x.a > _databases(t) or any(a <= x.a < b for a, b in _unmapped(t)):
        return False
    if REGISTER.search(t[s:e]) and not (
            PLACED.search(t[s:e]) or THE.search(x.head) or _HIT.search(t[e:e + 300].split("\n")[0])):
        return False
    if (re.search(r"\b(?:(?:reviewed|searched|inspected|examined|checked) for"
                  r"|to (?:identify|evaluate|assess|determine"
                  r"|locate))\b[^;]*$", x.head, re.I) and not THE.search(x.head)
            and not re.search(r"\b(?:found|observed|identified|located|shown?)\b", x.tail, re.I)):
        return False
    return None


def _asbestos(x: _Mention) -> bool | None:
    """Outside the assessment's scope, as it mostly is, and not told as seen; or not sampled."""
    if re.search(rf"\b(?:{NO}|{NOT})\b[^.;]*\b(?:sampl|test|survey|analy[sz]|assess|evaluat)\w* (?:for|of)\s+"
                 rf"(?:\w+\s+){{0,2}}$",
                 x.head, re.I):
        return False
    if not re.search(r"\w", x.head + x.tail) and re.match(            # "Asbestos", and under it "Not sampled."
            r"[\W\d]*(?:(?:was|were|is|are) )?not (?:sampled|assessed|surveyed|tested|evaluated|included)\b",
            x.t[x.b:x.b + 60], re.I):
        return False
    if (SCOPE.search(x.head + " " + x.tail) or leads(x.t, x.a, x.s, x.e, SCOPE)) and not re.search(
            r"\b(?:observed|found|identified|detected|contains?|presumed|present|left in place|siding|tiles?"
            r"|insulation|abatement)\b", x.head[-60:] + x.what + x.tail[:60], re.I):
        return False
    return None


def _ended(x: _Mention) -> bool | None:
    """An instrument that was released, or expired; an item that was taken off the list."""
    if re.match(r"\W*(?:\w{1,4}\.\s+)?(?:intentionally |hereby )?(?:deleted|omitted)\b", x.head, re.I):
        return False
    after = x.t[x.b:x.b + 160]
    if re.search(r"\bno release\b|\bnot (?:yet )?(?:been )?released\b", after, re.I):
        return None                                          # "the lease has expired; no release of record"
    if re.match(r"[;,.] (?:it|this|which) (?:was|has been|is) (?:since )?"
                r"(?:released|terminated|abandoned|satisfied)\b",
                after, re.I):
        return False
    released = re.search(r"\ba (?:full )?release of (?:the |an? |said )?$", x.head, re.I) and re.match(
        r"[^.;,]{0,12}?\s(?:was|has been) (?:recorded|filed)\b", x.tail, re.I)
    if (_ENDED.match(x.tail) or _STRUCK.match(x.tail) or released) and not re.search(
            rf"\b(?:{NO}|{NOT}|until|unless|upon|if|when|once|after|whether|evidence|proof|requires?"
            rf"|request\w*)\b", x.head, re.I):
        return False
    return None


def _moratorium(x: _Mention) -> bool | None:
    """One that was rejected, repealed or has ended. (The rule matches a permit denied as well.)"""
    if "moratori" not in x.what.lower():
        return None
    if re.match(r"[^.;]{0,60}\b(?:(?:but|and)\s+(?:was\s+)?(?:not|never)\s+(?:adopted|enacted|imposed)|rejected"
                r"|allowed to lapse|failed)\b", x.tail, re.I):
        return False
    if re.search(r"(?<!not )(?<!yet )(?<!never )\b(?:lifted|repealed|ended|rescinded|terminated|rejected|withdrew"
                 r"|against(?! \w+ing)|declined to (?:adopt|impose)"
                 r"|(?:voted|agreed) to (?:lift|repeal|end|rescind))\s+(?:(?:an?|the|its|any)\s+)?"
                 r"(?:[\w-]+\s+){0,2}$", x.head, re.I) and not (
            re.search(r"\b(?:until|unless|if|may|might|asked|request\w*|petition\w*)\b", x.head, re.I)):
        return False                                         # "the Board repealed its moratorium"
    if re.search(r"\boutside (?:of )?(?:the |any )?$", x.head, re.I) and not DENIER.search(x.head) or (
            re.search(r"\blet (?:the|its|that) $", x.head, re.I)
            and re.match(r" (?:lapse|expire|end)\b", x.tail, re.I)):
        return False
    till = "until|unless|before|if" + ("" if re.match(r"\s+(?:was|had)\b", x.tail) else "|once|when|after")
    if _OVER.match(x.tail) and not re.search(rf"\b(?:{till})\b[^.;,]{{0,30}}$", x.head, re.I):
        return False
    return None


def _clay(x: _Mention) -> bool | None:
    """Clay that swells little: "low plasticity", a potential vertical rise of an inch or less."""
    if re.search(r"\b(?:low|negligible|slight|minimal)\s+$", x.head, re.I) or re.match(
            r"[^.;]{0,40}?(?:\b(?:is|to be|are)|:)\s+(?:essentially |considered |very )?"
            r"(?:low|negligible|nil|zero|0(?!\.)|slight|minimal)\b"
            r"(?!\s+to\s+(?:moderate|medium|high))", x.tail, re.I):
        return False
    if re.fullmatch(r"[\W\d]*", x.head + x.tail) and _low_rise(x.t):
        return False                                         # "Expansive Soils", over a rise of an inch or less
    if re.search(r"rise|PVR", x.what, re.I) and (
            _LOW.match(x.tail) and not re.search(r"\breduc\w*[^.;]{0,30}$", x.head, re.I)
            or not re.search(r"\d\s*(?:inch|to\b|[½¼¾\"–]|in\.)", x.tail[:80]) and _low_rise(x.t)):
        return False
    return None


def _borings(x: _Mention) -> bool | None:
    """"Groundwater encountered: dry"; "rather than drilled piers"."""
    if x.key == "groundwater":
        if re.match(r"[^.;,]{0,40}?(?:[:=]\s*dry\b|\bin none of\b)", x.tail, re.I):
            return False
        # a table's column "Groundwater observed (ft)" over nothing but "Dry" and "Not encountered"
        head = re.match(r"[^.;\n]{0,40}?\((?:ft|feet)\.?\)", x.tail, re.I)
        rows = _BORING.findall(x.t, x.b, x.b + 1500) if head else []
        return False if rows and all(_DRY.search(row) and not re.search(r"\d", row) for row in rows) else None
    return False if re.search(r"\b(?:rather than|instead of|in lieu of|before (?:encountering|reaching))\s+"
                              r"(?:\w+\s+){0,2}$",
                              x.head, re.I) else None


def _outside(x: _Mention) -> bool | None:
    """A flood zone that the tract lies outside of."""
    return False if not DENIER.search(x.head) and re.search(
        r"\b(?:outside|out of|removed\b[^.;]{0,40}\bfrom)(?: of)?(?: the (?:limits|boundar\w+) of)?(?: the| a| any)?"
        r"(?: zones? \S+ (?:and|or))? $", x.head, re.I) else None


def _taking(x: _Mention) -> bool | None:
    """A contract's clause on condemnation: its heading, what follows if there is one, "the proceedings"."""
    head, tail = x.head, x.tail
    if x.e - x.s < 30 and not head.strip() and not tail.strip():
        return False
    if (re.search(r"\brights of $|\bnational security power,? or $", head, re.I) and "exercised" not in head
            or x.kind == "appraisal" and re.search(r"\b(?:definition|consideration)\b", head, re.I)):
        return False                                         # what the policy leaves out; what a value is not
    after = (re.match(r"[^.;,]*? (?:will|may)\b|", tail) or [""])[0] if head[-2:] == ", " else ""
    if re.match(r"\s*if\b(?![^;]*,[^;,]*\b(?:may|will|shall|can|intends? to)\b[^;,]*$)", head + after, re.I):
        return False
    if re.fullmatch(r"(?:[\W\d]|\b(?:section|article|paragraph|casualty|risk|of|loss|damage|destruction|taking"
                    r"|condemnation|and|or)\b)*", head, re.I) and re.match(
            r"\s*(?:and eminent domain|proceedings?)?\s*(?:$|[:.–—-]"
            r"(?!\s*yes|(?:(?!\b(?:if|should|event|shall|may|no|not|none|any)\b)[^.;])*\b"
            r"(?:has|have|is|are|was|were)\s+(?:being |recently )?"
            r"(?:beg[au]n|received(?! no\b)|tak(?:en|ing)|acquir(?:ed|ing)|pending|filed)\b))", tail, re.I):
        return False
    if re.search(r"\b(?:the|such|said|all)\s+$", head, re.I) and not re.match(r"[^.;]{0,60}\b(?:was|were|is|are|has"
                                                                              r"|have)\b", tail, re.I):
        earlier = list(re.compile(x.pat, re.I).finditer(x.t, max(0, x.a - 900), x.a))[-9:]
        if any(supposed(x.t, *m.span()) for m in earlier):
            return False                                     # "if condemnation is begun, Buyer may defend the ..."
    return None


def _lines_shown(x: _Mention) -> bool | None:
    """A surveyor's words that pipelines were not looked for, or that a line lies beside the tract."""
    if re.match(r"(?: lines?)? (?:lies?|is|are|runs?) (?:located |situated )?(?:[\w.]+ feet )?"
                r"(?:(?:north|south|east|west)(?:erly)?|outside) of (?:the|this) (?:subject )?"
                r"(?:tract|property|site|land)\b|[^.;]{0,30}\b(?:but|and) (?:is |are |do |does )?not "
                r"(?:on|within|across|cross|enter) (?:the|this) (?:subject )?"
                r"(?:tract|property|site|land)\b", x.tail, re.I):
        return False
    return False if x.what.lower() == "pipelines" and "cross" not in x.tail and re.search(
        r"\b(?:does not address|no (?:statement|excavations?)|not furnished|may exist|existence"
        r"|utilities shown, including)\b[^;]*$",
        x.head, re.I) else None


def _permit(x: _Mention) -> bool | None:
    """A permit that is not there and is called for: "lacks a specific use permit, which is required"."""
    if re.search(r"\b(?:which|that) is required\b|\bin violation\b"
                 r"|\b(?:until|before|unless) (?:one|it|the permit) (?:is|has)\b", x.tail, re.I) and (
            re.search(rf"\b(?:{NO})\b", x.head, re.I)):
        return True
    return None


def _study(x: _Mention) -> bool | None:
    """A study that is still to be made: "No study has been performed; one must be completed before service"."""
    return True if re.search(r"\b(?:has|have) (?:yet )?been (?:performed|completed|made|conducted|done"
                             r"|started)\b", x.tail, re.I) and (
        re.match(r"[;.,] ?(?:one|it|this|a study) (?:must|shall|will|is required"
                 r"|needs)\b", x.t[x.e:x.e + 60], re.I)) else None


def _spacing(x: _Mention) -> bool | None:
    """A well that the rules do not bind."""
    return False if re.search(r"\bexempt(?:ed)? from (?:the |any |all )?(?:\w+['’]?s? )?$", x.head, re.I) else None


def _suits(x: _Mention) -> bool | None:
    """"The prevailing party in a lawsuit", "may file a lawsuit"."""
    return False if re.search(r"\b(?:prevailing party in|by|(?:may|shall|could|right to) "
                              r"(?:file|bring|commence|enforce)[\w ,]{0,40}) (?:an?|any)?\s*$",
                              x.head, re.I) else None


# what else is asked of a mention, by its rule
_ASKED = {"restrictions": (_form_covenants, _ended), "encroachment": (_encroachments,), "minerals": (_minerals, _ended),
          "no_access": (_access,), "sup": (_permit,), "study": (_study,), "spacing": (_spacing,),
          "rec": (_term, _database), "crec": (_term, _database), "hrec": (_term, _database),
          "ust": (_database, _register), "landfill": (_database, _register), "oilgas": (_database, _register),
          "acm": (_database, _asbestos), "lien": (_ended,), "og_lease": (_ended,), "pipeline_easement": (_ended,),
          "transmission_easement": (_ended,), "easement": (_ended,), "lis_pendens": (_ended, _suits),
          "moratorium": (_moratorium,), "denied": (_moratorium,), "expansive": (_clay,), "piers": (_borings,),
          "groundwater": (_borings,), "rock": (_borings,), "flood": (_outside,), "condemnation": (_taking,),
          "line_crossing": (_lines_shown,)}


def _legend(x: _Mention) -> bool:
    """A line of a survey's legend: "OHE = OVERHEAD ELECTRIC", "-G- GAS LINE", "PL  PIPELINE"."""
    m = re.fullmatch(r"\W*(?:legend:?\s*)?(?P<short>(?-i:[A-Z][A-Z/.&]{0,5}))\s*"
                     r"(?P<sign>[=:–—-]*)\s*", x.head, re.I)
    if not m or re.search(rf"\d|\b(?:{VERBS})\b", x.tail, re.I):
        return False
    letters = iter(x.what.upper())                           # does the abbreviation stand for the thing?
    return bool(m["sign"]) or m["short"][0] == x.what[0].upper() and all(
        c in letters for c in m["short"] if c.isalpha())


def _wanted(x: _Mention) -> bool:
    """Whether a waiver or a promise to serve is asked for, and not given: "a surface waiver must be obtained"."""
    if re.search(r"\b(?:requires?|obtain|request(?:ed|s)?(?: for)?|application for|seeks?|needs?|if|unless|until"
                 r"|status of|denied)\s+(?:an?|the|any|your)?\s*$",
                 x.head, re.I) or re.match(r"[^.;]{0,30}?\b(?:must|should|would|is required|to be|expired|refused"
                                           r"|(?:may be|been|was) (?:requested|sought))\b", x.tail, re.I):
        return True
    # "no assurance that the District will serve the tract"
    return x.key == "will_serve" and bool(re.search(
        r"\b(?:whether|if|no (?:guarantee|assurance|commitment|representation|promise)|nothing in"
        r"|doubtful)\b[^.;:,]{0,60}$",
        x.head, re.I))


def _given(x: _Mention) -> bool:
    """Whether what counts in the buyer's favour is given."""
    figure = x.key in ("afy", "capacity")
    if x.key == "in_service" and re.search(r"\b(?:until|before)\b", x.what, re.I) and (
            not re.search(r"\bno\s+$", x.head, re.I) or re.match(r" can be (?:promised|guaranteed"
                                                                 r"|given)\b", x.tail, re.I)):
        return True                                          # "not in service until 2030"
    if figure and re.search(r"\b(?:excess of|above|over|more than|beyond|exceed\w*)\s*$", x.head, re.I):
        # "production above 1,200 acre-feet is not allowed"; but not "a study is required for any load above 75 MW"
        return bool(re.search(rf"\b(?:{NOT}|no)\b", x.head + x.tail, re.I)) or not re.search(
            r"\b(?:loads?|customers?|projects?|requests?|demands?|facilit\w+)\s+(?:\w+\s+)?\w+\s*$", x.head, re.I)
    if x.key == "capacity" and re.match(r" (?:or (?:more|greater|larger|above)"
                                        r"|and (?:above|over|larger|greater))\b", x.tail, re.I) and (
            re.search(r"\b(?:loads?|customers?|projects?|requests?|demands?|facilit\w+)\b"
                      r"(?: \w+){0,3} $", x.head, re.I)):
        return False                                         # "loads of 75 MW or more require a study"
    if x.key == "by_right" and re.search(r"\b(?:whether|if|unclear)\b[^.;,]{0,60}$", x.head, re.I):
        return False
    if x.key == "surface_waiver" and (_ENDED.match(x.tail) or re.search(r"\bsilent (?:as to|on|about)\s+"
                                                                        r"(?:\w+\s+)?$", x.head, re.I)):
        return False
    after = _NOT_GIVEN if figure else _REFUSED_AFTER
    return x.key == "value" or not (_REFUSED.search(x.head[-160:]) or after.match(x.tail) or denied(x.t, x.a, x.b))


def _is_so(kind: str, key: str, sev: str, pat: str, t: str, m: re.Match) -> bool:
    """Whether the paper tells what a rule matched as being so."""
    a, b = m.span()
    aside = None if "except" in pat else _ASIDE.search(m[0])
    a += aside.end() if aside else 0                         # "no easements other than a pipeline"
    s, e = bounds(t, a, b)
    x = _Mention(kind, key, pat, t, a, b, s, e, m[0], t[s:a], t[b:e])
    if re.search(r"(?:[☐□\uf0a8]|\[\s?\])[^\[\]☐☒☑□■\uf0a8\uf0fd\uf0fe;.\n]{0,60}$", x.head):
        return False                                         # a box that is not ticked
    if kind == "survey" and _legend(x):
        return False
    if heading(pat, t, a, b):
        return False
    if re.search(r"\basked?\b[^.;]*$", x.head, re.I) and re.match(
            r"[^.;?\n]*[.;?]\s+\w+(?: \w+){0,2} (?:none\b|no (?!exception|end)"
            r"|not\s*(?:[.,;]|$))", t[b:b + 200], re.I):
        return False                                         # "You asked about the moratorium. There is none."
    if key in ("surface_waiver", "will_serve") and _wanted(x):
        return False
    if sev == "good":
        return _given(x)
    for asked in _ASKED.get(key, ()):
        so = asked(x)
        if so is not None:
            return so
    d = None if key in ("no_access", "refused", "rezoning", "denied") else DENIER.search(
        re.sub(r"\bnot on (?=(?:(?:the|said|its|common|property|(?:north|south|east|west)(?:erly)?) ){0,4}"
               r"(?:line|bound))", "",
               x.what))
    if d and not re.search(r"[,);]|\b(?:width|location|defined|stated|specified)\b", d.string[d.end():], re.I):
        return False                                         # but "pipeline (width not stated) easement"
    return not (denied(t, a, b, key in ("ust", "landfill", "oilgas")) or named(t, a, b) or supposed(t, a, b))


def _mentions(kind: str, key: str, sev: str, pat: str, t: str) -> tuple[list[re.Match], list[re.Match]]:
    """What a rule matches in a paper: told as so, and not."""
    rule, at = re.compile(pat, re.I), 0
    so: list[re.Match] = []; not_so: list[re.Match] = []
    for _ in range(MOST):
        m = rule.search(t, at)
        if not m:
            break
        at = m.end()
        if _is_so(kind, key, sev, pat, t, m):
            so.append(m); continue
        not_so.append(m)
        # "no easement was found; the pipeline easement": a match over two things, the second still to be read
        cut = re.search(r"[;,]|\b(?:and|n?or|but|save|except)\b", m[0], re.I) if "{0,80}" in pat else None
        at = m.start() + cut.end() if cut else at
    return so, not_so


def _clear(pat: str, t: str, m: re.Match) -> bool:
    """Whether a mention that is not so says that there are no recognised environmental conditions."""
    if _concluded(t, m):
        return True
    under = re.sub(r"^\W*\n", "", t[m.end():m.end() + 80]).split("\n")[0]
    return heading(pat, t, *m.span()) == "none" and bool(NONE.match(under))


def _quoted(t: str, m: re.Match) -> str:
    """The words of a finding with some before and after, from its sentence's beginning where that is near."""
    a, b = m.span()
    s = bounds(t, a, b)[0]
    top = max(s, a - 60)
    if top > s:                                              # (whole words at both ends)
        top = t.find(" ", top, a) + 1 or top
    end = min(b + 100, max(b, top + EXCERPT))
    if end < len(t):
        end = max(t.rfind(" ", b, end), t.rfind("\n", b, end), b)
    return " ".join(t[top:end].split())[:EXCERPT]


# a sentence that needs none beside it to say that a thing is not so
_SETTLED = re.compile(rf"{DENIER.pattern}|\b(?:none|deleted|omitted|released|expired|terminated|if any)\b", re.I)


def _in_its_words(t: str, m: re.Match) -> str:
    """What a paper says of a thing that it names and that is no finding: the sentence, with the words over the list
    where it is a list's item, and with what follows where nothing in it denies the thing ("Landfills", and "None
    observed" on the next line)."""
    a, b = m.span()
    s, e = bounds(t, a, b)
    over = leads(t, a, s, e) or leads(t, a, s, e, SCOPE)
    if not (over or _SETTLED.search(t[s:e])):                # "Landfills", and on the next line "None observed"
        no = _SETTLED.search(t, e, b + 130)
        e = bounds(t, *no.span())[1] if no else len(t)
    top, end = max(s, a - 170), min(e + 1, b + 130)
    if top > s:                                              # of a long sentence whole words, and those that deny it
        top = t.find(" ", top, a) + 1 or top
        no = [d for d in DENIER.finditer(t, s, a) if d.start() < top]
        if no and not over and not DENIER.search(t[top:a]):
            over = t[max(s, t.rfind(" ", s, max(s, no[-1].start() - 50)) + 1):t.find(" ", no[-1].end() + 25, a)]
    if end == b + 130:
        end = max(t.rfind(" ", b, end), b)
    said = " ".join(re.sub(r"^\W+", "", t[top:end]).split())
    if over and over not in t[top:end]:
        said = f"{' '.join(over[-160:].split())} … {said}"
    return said[:3 * EXCERPT]


def read(kind: str, text: str) -> tuple[list[dict], list[dict]]:
    """What a paper of this kind says of the things the room looks for, by its rules and the generic ones: the
    findings, one a rule with its count and first excerpt; and what is named in it and is no finding, since the paper
    says that it is not so, or only names it. The second is for a person to look over: a rule about words can be
    wrong."""
    t = prose(text or "")
    if not t.strip():
        return [], []
    out: list[dict] = []; passed: list[dict] = []; clear = False
    for k, key, label, sev, pat in RULES + GENERIC:
        if k not in ("*", kind) or not pat:
            continue
        so, not_so = _mentions(kind, key, sev, pat, t)
        clear = clear or key == "rec" and any(_clear(pat, t, m) for m in not_so)
        row = {"key": key, "label": label, "severity": sev}
        if so:
            out.append({**row, "count": len(so), "excerpt": _quoted(t, so[0])})
        elif not_so:
            passed.append({**row, "count": len(not_so), "excerpt": _in_its_words(t, not_so[0])})
    if clear and not any(f["key"] in ("rec", "crec") for f in out):
        out += [{"key": key, "label": label, "severity": sev, "count": 1, "excerpt": ""}
                for k, key, label, sev, pat in RULES if key == "clean"]
    order = {s: i for i, s in enumerate(SEVERITY)}
    for rows in (out, passed):
        rows.sort(key=lambda f: (order.get(f["severity"], 9), -f["count"]))
    return out, passed


def findings(kind: str, text: str) -> list[dict]:
    """What the room finds in a paper: the first half of `read`."""
    return read(kind, text)[0]


# "no other conditions", "is not a REC", "cannot guarantee", "the seller stated", "the 2015 report": not this
# assessment's own conclusion
_NOT_CLEAN = re.compile(r"\b(?:(?:constitutes?|represents?|considered|meet|(?:is|are) not|cannot|no longer"
                        r"|guarantee\w*|warrants?|warrant(?:y|ies)|certainty)\b"
                        r"|no[tr]?\s+(?:an?\s+)?(?:(?:other|additional|further|new)\s+[^,.;]{0,20})?$(?<!\bno )"
                        r"|(?:user|owner|seller|occupant|tenant)s?\b[^,.;]{0,60}$"
                        r"|(?:previous|prior|earlier|(?:19|20)\d\d)\b[^,.;]{0,30}\b"
                        r"(?:report|assessment|ESA)s?\b[^.;]{0,60}$)|^\W*the (?:report|ESA) ", re.I)


def _concluded(t: str, m: re.Match) -> bool:
    """Whether a denial of recognised environmental conditions is the assessment's own ("revealed no …")."""
    a, b = m.span()
    s, e = bounds(t, a, b)
    return denied(t, a, b) and not (_NOT_CLEAN.search(re.split(r",\s+(?:and|but)\s", t[s:a])[-1]) or re.match(
        r"[^.;]{0,60}?\b(?:cannot|could not|(?:in|by) (?:the|an?) "
        r"(?:previous|prior|earlier|(?:19|20)\d\d))\b", t[b:e], re.I))


def summary(fs: list[dict], hidden: int = 0) -> dict:
    """The findings by severity, and in a line; `hidden` counts the ones a presentation does not show (present.room)."""
    c = {s: sum(1 for f in fs if f["severity"] == s) for s in SEVERITY}
    bits = [f"{c[s]} {s}" for s in ("blocking", "material", "minor") if c[s]]
    if c["good"]:
        bits.append(f"{c['good']} in the buyer's favour")
    if hidden:
        bits.append(f"{hidden} not shown in this presentation")
    return {**c, "line": ", ".join(bits) if bits else "nothing the reader flags"}


def overlay(docs: list[dict]) -> dict:
    """What the readiness engine reads: the findings across the room by severity, deduplicated by label."""
    if not docs:
        return {}
    out: dict = {"diligence.docs": len(docs), "diligence.kinds": sorted({d.get("kind") or "other" for d in docs})}
    for sev in SEVERITY:
        labels: list[str] = []
        for d in docs:
            for f in d.get("findings") or []:
                if f["severity"] == sev and f["label"] not in labels:
                    labels.append(f"{f['label']} ({KINDS.get(d.get('kind') or 'other', 'document')})")
        out[f"diligence.{sev}"] = labels
    out["diligence.unread"] = [d.get("name") for d in docs if (d.get("text_chars") or 0) < 50]
    return out


def lines(docs: list[dict]) -> list[str]:
    """For the memo: each document's kind, date and its findings' labels — never an excerpt."""
    out = []
    for d in docs:
        fs = d.get("findings") or []
        s = summary(fs, d.get("not_shown") or 0)
        line = f"{KINDS.get(d.get('kind') or 'other', 'document')} ({d.get('uploaded_on') or ''}): {s['line']}"
        if fs:
            line += " — " + "; ".join(f"{f['label']}" + (f" ×{f['count']}" if f["count"] > 1 else "") for f in fs[:8])
        if (d.get("text_chars") or 0) < 50:
            line += " — no text layer read; a scan needs OCR before the room can read it"
        out.append(line)
    return out
