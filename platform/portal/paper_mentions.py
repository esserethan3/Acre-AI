"""What a rule matched in a paper, and what is asked of it in papers of several kinds (diligence.py)."""
from typing import NamedTuple

import paper_patterns as re
from denials import DENIER, NO, NOT, bounds, denied, heading, named, supposed

# a box before a line of a form, not ticked
BOX = re.compile(r"(?:[☐□\uf0a8]|\[\s?\])[^\[\]☐☒☑□■\uf0a8\uf0fd\uf0fe;.\n]{0,60}$")
MOST = 2_000                                                 # mentions of one thing that are looked at in a paper
# what stands between a line and its easement: up to 80 letters of a sentence, over the stops of "Co.", "No. 5", "Vol."
NEAR = (r"([^.\n]|(?<=\b(?:co|no|pg))\.|(?<=\b(?:inc|ltd|vol))\.|(?<=\b(?:corp|elec))\.|(?<=\b[a-z])\."
         r"|\.(?=[ ,]*(?-i:[\da-z]))){0,80}?")
# "no legal access", "does not have any known access", "without recorded access", "lack of a right of access"
NO_ACCESS = (r"(?:no|without|not have|lack(?:s|ing| of)?) (?:"
              r"(?:an?|any|the|known|apparent|visible|legal|physical|recorded|record|deeded|insurable|existing"
              r"|documented|permanent|or|and) ){0,5}(?:right of )?access"
              r"(?! easements?| roads?| restrictions?| agreements?| limitations?| controls?| points?| gates?)")
ENDED = re.compile(r"(?:(?!\b(?:not|never|but|and|will|shall|must|be|to the extent)\b)[^.;]){0,60}?\b"
                    r"(?:was|were|has|have|is|are)\s+(?:been\s+|fully\s+"
                    r"|(?:satisfied|abandoned|paid|settled) and\s+)*"
                    r"(?:released|expunged|terminated|expired|satisfied|vacated|dismissed|withdrawn|cancell?ed"
                    r"|bonded (?:around|over))\b"
                    r"(?!\s+(?:as to|in part|only|upon|when|if))"
                    r"|(?:(?!\b(?:not|never|but|and|will|shall|must|be|if|when|until)\b)[^.;]){0,60}?"
                    r"\s(?:expired\b|terminated\b(?=\s+(?:in|on|by)\b|\s*(?:[.;,]|$)))", re.I)
# an item that is struck off the commitment's list: "Item No. 1, Schedule B, is hereby deleted"
STRUCK = re.compile(r"(?:(?!\b(?:not|never|but|will|shall|must|be|may|if|when|until|upon|only|race)\b)[^;]){0,160}?\b"
                    r"(?:is|are|was|were|has been|have been) (?:(?:hereby|intentionally|now) )?(?:deleted|omitted)\b"
                    r"(?! (?:to the extent|as to|upon|if|insofar|when|once))", re.I)
REFUSED = re.compile(r"\b(?:not|never|cannot|\w+n['’]t|unable to|decline[sd]? to|refuse[sd]? to"
                      r"|denied (?:the|your|an?) (?:request|application)|insufficient|inadequate)\b"
                      r"(?! (?:exceed|more|less|greater|later|exempt))"
                      r"(?!.*\b(?:more|less|greater|later|excess) (?:than|of)\s*$)"
                      r"(?:(?!\b(?:but|however|although|except|because|since|and (?:the|it|we|a)"
                      r"|as (?:the|it|your|this))\b)[^;:,]){0,80}$", re.I)
REFUSED_AFTER = re.compile(r"(?:(?!\b(?:but|however|and)\b)[^;:,]){0,60}\b"
                            r"(?:not|never|cannot|\w+n['’]t|unavailable|denied|refused)\b"
                            r"(?! (?:exceed|more|less|later|requir|need))", re.I)
_ASIDE = re.compile(r"\b(?:other than|except(?: for)?|but)\b(?!.*\b(?:other than|except|but)\b)", re.I)


class Mention(NamedTuple):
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


def encroachments(x: Mention) -> bool | None:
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


def access(x: Mention) -> bool | None:
    """What the policy covers: "4. No right of access to and from the Land"; no access to something else."""
    if re.fullmatch(r"\W*(?:\w{1,3}\.\s+)?(?:no|lack of an?) right of access to and from the"
                    r" land\W*", x.t[x.s:x.e], re.I):
        return False
    if re.search(r"\binsures\b(?! that\b)[^.]*\b(?:insured|against|loss)\b",
                 x.t[x.s:x.e + 90].split("\n")[0], re.I):
        return False
    if re.match(r"\s+(?:(?:was|is) (?:given|provided|granted|permitted|allowed|available)\b"
                r"|to (?:\w+ ){0,3}(?:water|sewer|utilit\w+|electric\w*|gas|information|records?|files?|buildings?"
                r"|interior|roof|attic)\b)", x.tail, re.I):
        return False
    if x.what.lower() == "landlocked" and re.match(r"\W*unless\b", x.head, re.I):
        return True                                          # "unless one is obtained the tract is landlocked"
    return None


def ended(x: Mention) -> bool | None:
    """An instrument that was released, or expired; an item that was taken off the list."""
    if re.match(r"\W*(?:\w{1,4}\.\s+)?(?:intentionally |hereby )?(?:deleted|omitted)\b", x.head, re.I):
        return False
    after = x.t[x.b:x.b + 160].split("\n")[0]
    if re.search(r"\bno release\b|\bnot (?:yet )?(?:been )?released\b", after, re.I):
        return None                                          # "the lease has expired; no release of record"
    if re.match(r"[;,.] (?:it|this|which) (?:was|has been|is) (?:since )?"
                r"(?:released|terminated|abandoned|satisfied)\b",
                after, re.I):
        return False
    released = re.search(r"\ba (?:full )?release of (?:the |an? |said )?$", x.head, re.I) and re.match(
        r"[^.;,]{0,12}?\s(?:was|has been) (?:recorded|filed)\b", x.tail, re.I)
    if (ENDED.match(x.tail) or STRUCK.match(x.tail) or released) and not re.search(
            rf"\b(?:{NO}|{NOT}|until|unless|upon|if|when|once|after|whether|evidence|proof|requires?"
            rf"|request\w*)\b", x.head, re.I):
        return False
    return None


def taking(x: Mention) -> bool | None:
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


def suits(x: Mention) -> bool | None:
    """"The prevailing party in a lawsuit", "may file a lawsuit"."""
    return False if re.search(r"\b(?:prevailing party in|by|(?:may|shall|could|right to) "
                              r"(?:file|bring|commence|enforce)[\w ,]{0,40}) (?:an?|any)?\s*$",
                              x.head, re.I) else None


def wanted(x: Mention) -> bool | None:
    """A waiver, a promise to serve or a clean report that is asked for, and not given: "a surface waiver must be
    obtained", "no assurance that the District will serve the tract"."""
    if re.search(r"\b(?:requires?|obtain|request(?:ed|s)?(?: for)?|application for|seeks?|needs?|wants?|if|unless"
                 r"|until|status of|denied)\s+(?:an?|the|any|your)?\s*$",
                 x.head, re.I) or re.match(r"[^.;]{0,30}?\b(?:must|should|would|is required|to be|expired|refused"
                                           r"|(?:may be|been|was) (?:requested|sought))\b", x.tail, re.I):
        return False
    if x.key == "will_serve" and re.search(
            r"\b(?:whether|if|no (?:guarantee|assurance|commitment|representation|promise)|nothing in|doubtful)\b"
            r"[^.;:,]{0,60}$", x.head, re.I):
        return False
    return None


def given(x: Mention) -> bool:
    """Whether what counts in the buyer's favour is given."""
    return not (REFUSED.search(x.head[-160:]) or REFUSED_AFTER.match(x.tail) or denied(x.t, x.a, x.b))


def is_so(asked: dict, kind: str, key: str, pat: str, t: str, m: re.Match) -> bool:
    """Whether the paper tells what a rule matched as being so. `asked` is the table of its kind of paper: what is
    asked of a mention by its rule, and under "*" what is asked of every one first."""
    a, b = m.span()
    aside = None if "except" in pat else _ASIDE.search(m[0])
    a += aside.end() if aside else 0                         # "no easements other than a pipeline"
    s, e = bounds(t, a, b)
    x = Mention(kind, key, pat, t, a, b, s, e, m[0], t[s:a], t[b:e])
    for ask in asked.get("*", ()):
        so = ask(x)
        if so is not None:
            return so
    # a box that is not ticked; a heading, but not a form's row that is answered: "Capacity available ... No"
    if BOX.search(x.head) or not re.search(r"\b(?:none|no|zero|\d\d+)$", m[0], re.I) and heading(pat, t, a, b):
        return False
    if re.search(r"\basked?\b[^.;]*$", x.head, re.I) and re.match(
            r"[^.;?\n]*[.;?]\s+\w+(?: \w+){0,2} (?:none\b|no (?!exception|end)"
            r"|not\s*(?:[.,;]|$))", t[b:b + 200], re.I):
        return False                                         # "You asked about the moratorium. There is none."
    for ask in asked.get(key, ()):
        so = ask(x)
        if so is not None:
            return so
    d = None if key in ("no_access", "refused", "rezoning", "denied") else DENIER.search(
        re.sub(r"\bnot on (?=(?:(?:the|said|its|common|property|(?:north|south|east|west)(?:erly)?) ){0,4}"
               r"(?:line|bound))", "", x.what))
    if d and not re.search(r"[,);]|\b(?:width|location|defined|stated|specified)\b", d.string[d.end():], re.I):
        return False                                         # but "pipeline (width not stated) easement"
    return not (denied(t, a, b, key in ("ust", "landfill", "oilgas")) or named(t, a, b) or supposed(t, a, b))
