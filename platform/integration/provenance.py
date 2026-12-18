"""Where a finding comes from, how it is known, and whether its source can be reached.

Every value the integration layer returns travels as evidence: the claim, its basis, its source, the source's own
date and the day it was read. Five bases are kept apart and never merged (the master plan's rule that measured,
reported, estimated, inferred and unverified information stay separate):

    measured    computed here from a geometry or a record, by a stated method
    reported    a source states it (a roll, a register, an index, a permit)
    estimated   a model or rule of thumb gives it, with its assumptions
    inferred    reasoned from other findings, and not stated by any source
    unverified  read by a machine (OCR, a language model) and not checked by a person

Availability says whether a source could be read at all: a section built from an unavailable source says so, and
says why, instead of returning nothing.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import asdict, dataclass, field

BASES = ("measured", "reported", "estimated", "inferred", "unverified")
AVAILABILITY = ("available", "stale", "incomplete", "unavailable", "restricted", "not_configured")


@dataclass
class Source:
    """A dataset or service the layer reads."""
    id: str
    name: str
    publisher: str
    as_of: str | None = None          # the source's own date for its content (a roll year, an index's last entry)
    retrieved: str | None = None      # when this platform last read it
    locator: str | None = None        # a repository path or an address
    terms: str | None = None          # what the data's terms allow, in a line

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class Availability:
    status: str
    source: str
    reason: str = ""
    as_of: str | None = None
    detail: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in AVAILABILITY:
            raise ValueError(f"availability is one of {AVAILABILITY}, not {self.status!r}")

    @property
    def usable(self) -> bool:
        return self.status in ("available", "stale", "incomplete")

    def to_dict(self) -> dict:
        out: dict = {"status": self.status, "source": self.source, "reason": self.reason}
        if self.as_of:
            out["as_of"] = self.as_of
        if self.detail:
            out["detail"] = self.detail
        return out


def evidence(claim: str, basis: str, source: str, *, value=None, unit: str | None = None,
             locator: str | None = None, as_of: str | None = None, note: str | None = None) -> dict:
    """One finding with its basis and source. A basis outside BASES is refused: a value without one is not evidence."""
    if basis not in BASES:
        raise ValueError(f"basis is one of {BASES}, not {basis!r}")
    out = {"claim": claim, "basis": basis, "source": source}
    for k, v in (("value", value), ("unit", unit), ("locator", locator), ("as_of", as_of), ("note", note)):
        if v is not None:
            out[k] = v
    return out


def stale(as_of: str | None, max_age_days: int, today: _dt.date | None = None) -> bool | None:
    """Whether a source dated as_of is older than max_age_days. None when the date is not known: unknown stays
    unknown, and an undated source is not called fresh."""
    if not as_of:
        return None
    try:
        d = _dt.date.fromisoformat(str(as_of)[:10])
    except ValueError:
        return None
    return ((today or _dt.date.today()) - d).days > max_age_days


def plural(n, one: str, many: str = "") -> str:
    """'1 account', '4 accounts': a count said with its noun, never 'account(s)'."""
    return f"{n} {one if n == 1 else (many or one + 's')}"
