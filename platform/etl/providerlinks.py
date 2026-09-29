"""What links a CCN, a public water system and a 2027-plan water user group
to each other, read at render time from data/water/provider_links.json
(build_provider_links.py), and said on the utilities, water-system and
planning-area lines in the words the evidence earns.

A VERIFIED row names the authoritative record that states the relation. A
CANDIDATE row is two agencies' boundaries overlapping — the share of each
inside the other and the shape of the overlap are carried, and whether the
two records' names agree is carried beside them as a witness, never as the
basis. The clause says "candidate, unverified" in those words, ranks the
candidates by how much of each area the other holds, calls an enveloped
area enveloped, and names what would verify the link. Nothing here attaches
a system's record to a parcel through a candidate.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "provider_links.json")
SHAPE_WORDS = {"COINCIDENT": "the two areas are coincident", "A_INSIDE_B": "the first lies almost wholly inside the second, which is far larger",
               "B_INSIDE_A": "the second lies almost wholly inside the first, which is far larger", "PARTIAL": "the two areas overlap in part"}


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "links": [], "by": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def has_store() -> bool:
    return bool(_load().get("links"))


def links_for(kind: str, ident) -> list[dict]:
    """Every row whose a- or b-side is (kind, ident)."""
    if ident is None:
        return []
    d = _load()
    idx = ((d.get("by") or {}).get(kind) or {}).get(str(ident).strip()) or []
    rows = d.get("links") or []
    return [rows[i] for i in idx if i < len(rows)]


def _other(row: dict, kind: str, ident: str) -> dict:
    return row["b"] if row["a"]["type"] == kind and row["a"]["id"] == ident else row["a"]


def _ev(row: dict, key: str, default=None):
    for e in row.get("evidence") or []:
        if key in e:
            return e[key]
    return default


def candidates(kind: str, ident, other_type: str) -> list[dict]:
    """The other side's records linked to (kind, ident), VERIFIED first, then
    by mutual share: [{"id", "name", "status", "shape", "share_here",
    "share_there", "mutual_share", "names_agree", "verify", "source"}]."""
    ident = str(ident).strip() if ident is not None else None
    out = []
    for r in links_for(kind, ident):
        o = _other(r, kind, ident)
        if o["type"] != other_type:
            continue
        this_is_a = r["a"]["type"] == kind and r["a"]["id"] == ident
        sa, sb = _ev(r, "share_of_a"), _ev(r, "share_of_b")
        shape = _ev(r, "shape")
        if shape and not this_is_a:
            shape = {"A_INSIDE_B": "B_INSIDE_A", "B_INSIDE_A": "A_INSIDE_B"}.get(shape, shape)
        out.append({"id": o["id"], "name": o.get("name") or "", "status": r.get("status"), "shape": shape,
                    "share_here": sa if this_is_a else sb, "share_there": sb if this_is_a else sa,
                    "mutual_share": _ev(r, "mutual_share"), "names_agree": _ev(r, "names_agree"),
                    "verify": r.get("what_would_verify"), "source": next((e.get("source") for e in r.get("evidence") or [] if e.get("source")), None),
                    "document": _ev(r, "document")})
    out.sort(key=lambda c: (c["status"] != "VERIFIED", -(c["mutual_share"] or 0.0), c["id"]))
    return out


def _pct(v) -> str:
    if v is None:
        return "?"
    x = 100.0 * float(v)
    if 0 < x < 0.1:
        return "under 0.1%"
    return f"{x:.1f}%" if x < 1 else f"{x:.0f}%"


def _cand_text(c: dict, this_word: str, other_word: str) -> str:
    if c["status"] == "VERIFIED":
        return f"{c['id']} {c['name']} — VERIFIED by {c.get('document') or c.get('source') or 'a records response'}"
    shape = SHAPE_WORDS.get(c["shape"] or "", "the two areas overlap")
    shape = shape.replace("the first", f"the {this_word}").replace("the second", f"the {other_word}")
    agree = "names agree" if c["names_agree"] else "names differ" if c["names_agree"] is False else "a name is blank"
    return f"{c['id']} {c['name']} ({shape}: {_pct(c['share_here'])} of the {this_word} inside the {other_word}, {_pct(c['share_there'])} the other way; {agree})"


def _clause(kind: str, ident, other_type: str, this_word: str, other_word: str, plural: str, n: int = 3) -> str:
    if not has_store() or ident is None or not str(ident).strip():
        return ""
    cs = candidates(kind, ident, other_type)
    m = meta()
    vint = (m.get("sources") or {}).get("pws_areas", {}).get("retrieved") or m.get("built") or "undated"
    if not cs:
        return (f"; no {other_word}'s area overlaps this {this_word}'s area in the held layers (provider links built {m.get('built') or 'undated'}, "
                f"TWDB service areas read {vint}) — no candidate, and no published crosswalk")
    ver = [c for c in cs if c["status"] == "VERIFIED"]
    cand = [c for c in cs if c["status"] != "VERIFIED"]
    parts = []
    if ver:
        parts.append(f"{plural} linked by record: " + "; ".join(_cand_text(c, this_word, other_word) for c in ver[:n]))
    if cand:
        parts.append(f"candidate {plural} by boundary overlap: " + "; ".join(_cand_text(c, this_word, other_word) for c in cand[:n])
                     + (f"; {len(cand) - n} more not listed" if len(cand) > n else "")
                     + " — candidates, unverified: an overlap of two agencies' drawings is not a record that the one serves the other, and a name match is not one either"
                     + (f"; verified by {cand[0]['verify']}" if cand[0].get("verify") else ""))
    return "; " + "; ".join(parts) + f" (provider links built {m.get('built') or 'undated'})"


def ccn_pws_clause(ccn_no) -> str:
    """For the utilities line: the water systems whose reported service area
    overlaps this CCN's certificated area."""
    return _clause("ccn_water", ccn_no, "pws", "CCN area", "system's area", "water systems")


def pws_ccn_clause(pwsid) -> str:
    """For the water-system line: the CCNs whose certificated area overlaps
    this system's reported service area."""
    return _clause("pws", pwsid, "ccn_water", "system's area", "CCN area", "water CCNs")


def wug_clause(rwp_id) -> str:
    """For the planning-area line: the water systems and CCNs whose areas
    overlap this planning entity's boundary."""
    a = _clause("wug", rwp_id, "pws", "planning boundary", "system's area", "water systems")
    b = _clause("wug", rwp_id, "ccn_water", "planning boundary", "CCN area", "water CCNs")
    return a + b
