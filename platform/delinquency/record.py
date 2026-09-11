#!/usr/bin/env python3
"""
record — write one county's research outcome into sources.yaml, safely.

WHY THIS EXISTS. Research outcomes were being spliced into sources.yaml as
text, and twice in one session that put a bare apostrophe inside a
single-quoted YAML scalar and broke the file, and once it applied an edit to
the wrong county because two counties had a byte-identical block and
str.replace took the first. Both are the same mistake: editing a structured
document as a string.

So this loads the document, changes the one county, and dumps it back. A
round-trip was verified to be semantically identical to the file on disk
before this was written, and sort_keys=False keeps every key in the order the
file already had.

WHAT A RECORD MUST CARRY. The registry is an audit trail, not a status board.
Every terminal status has to leave behind enough for someone else to check the
call without repeating the research: the official URLs, what the source
actually says in its own words, the date it was read, the collector and
appraisal district, the files or endpoints examined, and the reason the status
is what it is. `evidence` is therefore required for every status this writes,
and the tool refuses without it.
"""
from __future__ import annotations
import os, sys
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))
SOURCES = os.path.join(ROOT, "data", "tax_delinquency", "sources.yaml")

TERMINAL = {"CONFIRMED_AUTOMATED", "CONFIRMED_DOWNLOAD", "CONFIRMED_API", "CONFIRMED_PORTAL",
            "PARTIAL", "RECORDS_REQUEST_REQUIRED", "BLOCKED"}


def load(path: str = SOURCES) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def save(doc: dict, path: str = SOURCES) -> None:
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=100,
                       default_flow_style=False)
    os.replace(tmp, path)


def add_evidence(doc: dict, county: str, rows: list, *, checked: str = "") -> int:
    """Append evidence to a county WITHOUT touching its status.

    A second search that finds nothing is not a new status; it is a stronger
    version of the finding already recorded. Eighteen ACT counties were closed
    on "no page linked a file", and asking for the same counties' bulk paths by
    name either finds a file — in which case the status is wrong and a person
    must look — or makes the original finding much harder to argue with. Either
    way the county's own record has to show what was asked for.

    Returns how many rows were added. Rows already present are not duplicated,
    so this is safe to re-run."""
    c = doc["counties"][county]
    for r in rows:
        for k in ("url", "checked", "saw"):
            if not str(r.get(k) or "").strip():
                raise ValueError(f"{county}: every evidence row needs url, checked and saw; "
                                 f"missing {k!r} in {r!r}")
    have = {(e.get("url"), e.get("saw")) for e in (c.get("evidence") or [])}
    fresh = [r for r in rows if (r["url"], r["saw"]) not in have]
    if not fresh:
        return 0
    c["evidence"] = (c.get("evidence") or []) + fresh
    if checked:
        c["last_verified"] = checked
    return len(fresh)


def apply(doc: dict, county: str, *, status: str, evidence: list, notes: str = "",
          source=None, ingestion=None, quality=None, vendor=None,
          public_access: str = "", automation_notes: str = "",
          records_request_required=None, confidence: str = "", checked: str = "") -> dict:
    """Set one county's terminal research outcome. Returns the county dict."""
    if status not in TERMINAL:
        raise ValueError(f"{status!r} is not a terminal research status: {sorted(TERMINAL)}")
    if not evidence:
        raise ValueError(f"{county}: a status with no evidence is not a research outcome. "
                         f"Record the URL, what it said, and the date it was read.")
    for e in evidence:
        for k in ("url", "checked", "saw"):
            if not str(e.get(k) or "").strip():
                raise ValueError(f"{county}: every evidence row needs url, checked and saw; "
                                 f"missing {k!r} in {e!r}")
    c = doc["counties"][county]
    c["research_status"] = status
    c["evidence"] = evidence
    c["last_verified"] = checked or evidence[-1]["checked"]
    if notes:
        c["notes"] = notes
    if public_access:
        c["public_access"] = public_access
    if automation_notes:
        c["automation_notes"] = automation_notes
    if confidence:
        c["confidence"] = confidence
    if records_request_required is not None:
        c["records_request_required"] = bool(records_request_required)
    if source:
        c["delinquency_source"] = {**(c.get("delinquency_source") or {}), **source}
    if ingestion is not None:
        c["ingestion"] = ingestion
    if quality:
        import registry as R
        c["quality"] = {**R.blank_quality(), **quality}
    if vendor:
        c["vendor"] = vendor
    return c
