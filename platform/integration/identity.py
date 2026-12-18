"""Canonical property identity, and the crosswalk from it to every source's own identifiers.

A property is a research subject: a piece of Texas land known by one or more source identifiers, such as a survey
section (county, abstract, block, section), an appraisal account, a parcel layer's polygon id, a Renovo tract id or
Acre's (county, apn) site key. The canonical identity never replaces a source identifier: each original id is kept
as the source wrote it, with its source and date.

Records are joined only by a Match, which states its method, confidence, evidence, conflicts and whether a person
has to review it. The rules (master plan, section 5):

- An uncertain match is never merged on its own. Only an identical identifier, a complete survey-section agreement
  or a person's confirmation links without review. Everything else waits in the review queue.
- Geographic overlap is evidence of correspondence, never proof of legal identity or of ownership.
- Surface and minerals are different estates: an appraisal account is surface; a mineral interest attaches to a
  tract and is never read as part of an account.
- Several accounts may share one outline, and one account may hold several outlines: identity is many-to-many.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import re
from dataclasses import asdict, dataclass, field

KINDS = {
    "county_fips": "a county's five-digit FIPS code (48 and the county's three digits)",
    "county": "a county's name",
    "cad_account": "an appraisal district's account number, as the roll writes it",
    "parcel_id": "a parcel layer's polygon id (StratMap PROP_ID)",
    "geo_id": "a parcel layer's GEO_ID",
    "abstract": "a General Land Office abstract number within a county",
    "survey": "a survey's name as the source writes it",
    "block": "a survey block",
    "section": "a section within a block",
    "tract": "a tract or part of a section, as a legal description gives it",
    "legal_description": "a legal description, kept as text by the source that holds it",
    "instrument": "a county clerk instrument: county, series and the clerk's key",
    "volume_page": "a recording reference: series, volume and page",
    "rrc_lease": "a Railroad Commission lease: district, oil or gas, and number",
    "api": "a Railroad Commission well API number",
    "water_well": "a water well's state report or database number",
    "mineral_property": "a mineral appraisal or interest id",
    "renovo_tract": "Renovo's survey_tract id",
    "acre_site": "Acre's site key: county and appraisal number",
}

# method -> (confidence, needs review). A conflict on any field lowers a match to low and sends it to review.
METHODS = {
    "exact_identifier": ("high", False),
    "survey_section": ("high", False),
    "user_confirmed": ("high", False),
    "survey_partial": ("medium", True),
    "legal_description": ("medium", True),
    "spatial_overlap": ("medium", True),
    "account_pattern": ("low", True),
    "name_only": ("low", True),
}
VERIFICATION = ("unverified", "machine_checked", "human_reviewed", "confirmed", "rejected")


def norm_fips(value) -> str | None:
    """A Texas county FIPS as five digits: '317', 317 and '48317' all give '48317'."""
    if value is None:
        return None
    digits = re.sub(r"\D", "", str(value))
    if not digits:
        return None
    if len(digits) <= 3:
        return "48" + digits.zfill(3)
    return digits if len(digits) == 5 and digits.startswith("48") else None


def norm_abstract(value) -> str | None:
    """An abstract number without its label: 'A-346', 'Abst. 346', 'Abstract No. 346' and 346 all give '346'."""
    if value is None:
        return None
    m = re.search(r"(\d+)\s*([A-Z])?\b", str(value).upper().replace("NO.", " "))
    if not m:
        return None
    return str(int(m.group(1))) + (m.group(2) or "")


def _norm_unit(value, labels: str) -> str | None:
    if value is None:
        return None
    s = re.sub(labels, " ", str(value).upper())
    s = re.sub(r"[^A-Z0-9\-]+", " ", s).strip()
    if not s:
        return None
    s = s.split()[0]
    return str(int(s)) if s.isdigit() else s


def norm_block(value) -> str | None:
    """A block as its mark alone: 'Blk B', 'Block B' and 'b' give 'B'; 'Block 35' gives '35'."""
    return _norm_unit(value, r"\bBLOCKS?\b|\bBLKS?\b\.?|\bBK\b")


def norm_section(value) -> str | None:
    """A section as its number alone: 'Sec. 70', 'Section 70' and 70 give '70'."""
    return _norm_unit(value, r"\bSECTIONS?\b|\bSECS?\b\.?|\bSEC\.")


LEGAL_RX = {
    "section": re.compile(r"\bSEC(?:TION)?S?\.?\s*(?:NO\.?\s*)?(\d+[A-Z]?)\b", re.I),
    "block": re.compile(r"\bB(?:LOC|L)?K\.?\s*(?:NO\.?\s*)?([A-Z0-9][A-Z0-9\-]*)\b", re.I),
    "abstract": re.compile(r"\bA(?:BST(?:RACT)?)?\.?\s*(?:NO\.?\s*)?-?\s*(\d+[A-Z]?)\b", re.I),
}


def parse_legal(text: str | None) -> dict:
    """The survey unit a legal description names, as far as it names one. Parts it does not name stay absent:
    nothing is guessed. A description that names two sections or blocks gives neither, and says so."""
    out: dict = {}
    if not text:
        return out
    plural = {"section": r"\bSEC(?:TION)?S\b", "block": r"\bB(?:LOC|L)?KS\b", "abstract": r"\bABSTRACTS\b"}
    for part, rx in LEGAL_RX.items():
        found = {m.group(1).upper() for m in rx.finditer(text)}
        if re.search(plural[part], text, re.I):
            out.setdefault("ambiguous", []).append(part)
            continue
        if part == "abstract":
            found = {f for f in found if f[0].isdigit()}
        if len(found) == 1:
            value = found.pop()
            out[part] = {"section": norm_section, "block": norm_block, "abstract": norm_abstract}[part](value)
        elif len(found) > 1:
            out.setdefault("ambiguous", []).append(part)
    return out


def survey_unit(county_fips=None, abstract=None, block=None, section=None) -> dict:
    """A survey unit with each part normalised; a part not given stays None."""
    return {"county_fips": norm_fips(county_fips), "abstract": norm_abstract(abstract),
            "block": norm_block(block), "section": norm_section(section)}


def property_uid(unit: dict | None = None, *, county_fips=None, cad_account: str | None = None) -> str:
    """The canonical id of a property. A complete survey section (county, abstract, block, section) gives
    'tx:48317:a346:bB:s70'. Without one, a county and an appraisal account give 'tx:48317:cad:<account>'. Anything
    less has no canonical id, and is refused."""
    unit = unit or {}
    fips = unit.get("county_fips") or norm_fips(county_fips)
    if fips and all(unit.get(k) for k in ("abstract", "block", "section")):
        return f"tx:{fips}:a{unit['abstract']}:b{unit['block']}:s{unit['section']}"
    if fips and cad_account:
        return f"tx:{fips}:cad:{re.sub(r'[^A-Za-z0-9.-]+', '', str(cad_account))}"
    raise ValueError("a property needs a county and either a complete survey section or an appraisal account")


def compare_units(a: dict, b: dict) -> dict:
    """How two survey units agree: the parts both give and agree on, the parts both give and differ on, and the
    method a match on them would be."""
    agree, conflict = [], []
    for k in ("county_fips", "abstract", "block", "section"):
        if a.get(k) and b.get(k):
            (agree if a[k] == b[k] else conflict).append(k)
    if conflict:
        method = None
    elif len(agree) == 4:
        method = "survey_section"
    elif "county_fips" in agree and len(agree) >= 2:
        method = "survey_partial"
    else:
        method = None
    return {"agree": agree, "conflict": conflict, "method": method}


@dataclass
class Identifier:
    kind: str
    value: str
    source: str
    as_of: str | None = None

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"no such identifier kind: {self.kind}")
        self.value = str(self.value)

    def key(self) -> str:
        return f"{self.kind}:{self.value}"

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class Match:
    uid: str
    identifier: Identifier
    method: str
    evidence: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    source: str = ""
    source_date: str | None = None
    verification: str = "unverified"
    confidence: str = ""
    needs_review: bool = True
    id: str = ""

    def __post_init__(self):
        if self.method not in METHODS:
            raise ValueError(f"no such match method: {self.method}")
        if self.verification not in VERIFICATION:
            raise ValueError(f"verification is one of {VERIFICATION}")
        confidence, review = METHODS[self.method]
        if self.conflicts:
            confidence, review = "low", True
        self.confidence = self.confidence or confidence
        self.needs_review = review if self.verification not in ("confirmed", "rejected") else False
        if not self.id:
            self.id = hashlib.sha1(f"{self.uid}|{self.identifier.key()}|{self.method}".encode()).hexdigest()[:16]

    @property
    def linked(self) -> bool:
        """Whether the identifier counts as this property's: a match that needs no review, or one a person
        confirmed. A rejected match never links."""
        return self.verification != "rejected" and not self.needs_review

    def to_dict(self) -> dict:
        d = asdict(self)
        d["identifier"] = self.identifier.to_dict()
        d["linked"] = self.linked
        return d


class Crosswalk:
    """The identifiers each property is known by, and the matches that tie them to it."""

    def __init__(self):
        self.matches: dict[str, Match] = {}

    def link(self, uid: str, identifier: Identifier, method: str, *, evidence=None, conflicts=None,
             source: str = "", source_date: str | None = None, verification: str = "unverified") -> Match:
        m = Match(uid, identifier, method, list(evidence or []), list(conflicts or []), source or identifier.source,
                  source_date or identifier.as_of, verification)
        self.matches[m.id] = m
        return m

    def for_uid(self, uid: str, *, linked_only: bool = False) -> list[Match]:
        out = [m for m in self.matches.values() if m.uid == uid]
        return [m for m in out if m.linked] if linked_only else out

    def identifiers(self, uid: str, kind: str | None = None) -> list[Identifier]:
        return [m.identifier for m in self.for_uid(uid, linked_only=True) if kind is None or m.identifier.kind == kind]

    def review_queue(self) -> list[Match]:
        return sorted((m for m in self.matches.values() if m.needs_review), key=lambda m: (m.uid, m.id))

    def decide(self, match_id: str, decision: str, reviewer: str, note: str = "",
               at: str | None = None) -> Match:
        """A person's decision on a match in the queue: confirm or reject. The decision is kept on the match, with
        who and when, and the evidence stays as it was."""
        if decision not in ("confirm", "reject"):
            raise ValueError("a decision is confirm or reject")
        m = self.matches[match_id]
        m.verification = "confirmed" if decision == "confirm" else "rejected"
        m.needs_review = False
        if decision == "confirm":
            m.confidence = "high"
        m.evidence.append({"claim": f"reviewed: {decision}", "basis": "reported", "source": f"review by {reviewer}",
                           "as_of": at or _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                           **({"note": note} if note else {})})
        return m

    def to_dict(self) -> dict:
        return {"matches": [m.to_dict() for m in self.matches.values()],
                "review_queue": [m.id for m in self.review_queue()]}
