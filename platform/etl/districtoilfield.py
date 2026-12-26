"""What a groundwater district's own rules say about oilfield water, read at render time from the hand-encoded
`oilfield:` blocks in data/water/district_rules.yaml — the clause the oilfield supply wells line closes with.

Seven questions, each answered from the district's rules with the rule number, the words it rests on (quote) and,
where the answer carries conditions, a short note in our words:

    rig_supply_exempt                  is a well supplying a drilling rig exempt (Water Code §36.117(b)(2))
    frac_supply_requires_permit        does water for hydraulic fracturing need a permit
    production_water_requires_permit   does water used in producing an oil or gas well need a permit
    oilfield_well_registration         must such a well be registered
    meter_or_report                    must it be metered, or its production reported
    export_permit_required             does moving the water out of the district need a permit
    term_or_temporary_permit           the permit class the rules provide for short-term use, if any

    YES / NO / REQUIRED / NOT_REQUIRED  the rules answer in their own words
    CONDITIONAL                         they answer, on conditions the note gives
    WITHIN_PERMIT                       export is set inside the district's ordinary permit, not by a permit of its own
    PROHIBITED                          the rules forbid moving the water out at all (the Edwards Aquifer Authority)
    SILENT                              the rules do not address it in their own words

SILENT IS NOT NO. A question the rules do not address is SILENT: the rules say nothing either way, which is not an
exemption, and the district's board — not this line — decides an application. Where a district's rules are silent on
the rig-supply well, the statute still exempts it, and the clause says so. A question not encoded for a district is
left out of the clause altogether: unread is not silent. The candidate passages a person reads before encoding are
pulled from each rulebook by platform/bulk/read_oilfield_rules.py; each block names the document it was read from, its
hash and the date it was read. The encoding is a reading of the rules by hand, never a verification by the district.
Nothing is stamped.

WHAT A DISTRICT'S OFFICE ANSWERED. The 2026-10-31 records requests asked each district silent on frac water for its own
records on such wells. An answer that is not rule text goes in the block's `responses:` list, apart from the rule values
(records_requests/water/REPLIES.md): the date received, its kind (log_reply.py's kinds), the record it rests on (the
attachment's sha256 in reply_attachments.csv, or the Gmail message whose own text answers) and `says`, the office's own
words. The clause quotes it, dated, after the rules; it never changes a rule value, so an office saying it holds nothing
more leaves a SILENT question SILENT. Since round 10, step 88, an answer can also list the `documents` the office sent,
each with its sha256 in reply_attachments.csv and, where it carries one, the question it asks of such a well (Southeast
Texas GCD's exempt well registration form asks an oil and gas applicant "Will well be used for Fracking?"); the clause
names each document and quotes only that question.

RULES SUPERSEDED SINCE THEY WERE READ (2026-12-13). A district adopts revised rules, and until a person has read them
the block still holds what the earlier rules said. A block then carries `superseded`: the day the revised rules were
adopted, by what, where the district says so and where the revised rules are. The clause says it before any answer:
the answers are the earlier rules', and the revised rules are not yet read here. Victoria County, Texana and Calhoun
County GCDs adopted revised rules on December 1, 8 and 9, 2026. Mid-East Texas GCD's block was read from rules its
site lists as its previous ones, its current rules having taken effect on January 29, 2026: where what is known is
the day rules took effect and not the day they were adopted, the block says what the District did (`did`).

A DISSOLVED DISTRICT'S BLOCK. Starr County GCD's block is kept (its rules as amended 2020-12-17, read 2026-09-17), but
HB 5320 (2025) dissolved the district, and TCEQ's district layer carries its successor, the Starr County Drainage and
Groundwater Conservation District (SUCCEEDS on data/overlays/gcd.geojson, gcdnames.succeeded_by()). The act says nothing
of the dissolved district's rules, so they are not read as the successor's: record() finds no block for a district
gcdnames says was dissolved, and none for its successor, whose names never pair with it. A parcel still stamped with the
dissolved district's name gets no clause here; its groundwater line says the district was dissolved and who succeeded
it. render() draws any block on its own.
"""
from __future__ import annotations

import functools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcdnames                                                            # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_rules.yaml")
_CONDITIONAL = {"CONDITIONAL": "turns on conditions the rules set"}
QUESTIONS = (
    ("rig_supply_exempt", "a well supplying a drilling rig",
     {"YES": "is exempt", "NO": "is not exempt", "CONDITIONAL": "is exempt on conditions"}),
    ("frac_supply_requires_permit", "water for hydraulic fracturing",
     {"YES": "needs a permit", "NO": "needs no permit", "CONDITIONAL": "needs a permit only in the cases the rules name"}),
    ("production_water_requires_permit", "water used in producing an oil or gas well",
     {"YES": "needs a permit", "NO": "needs no permit", **_CONDITIONAL}),
    ("oilfield_well_registration", "an exempt or oilfield well",
     {"REQUIRED": "must be registered", "NOT_REQUIRED": "need not be registered"}),
    ("meter_or_report", "metering or reporting for such a well",
     {"REQUIRED": "is required", "NOT_REQUIRED": "is not required", "CONDITIONAL": "is required in the cases the rules name"}),
    ("export_permit_required", "moving the water out of the district",
     {"YES": "needs a permit", "NO": "needs no permit", "CONDITIONAL": "needs a permit, outside the cases the rules except",
      "WITHIN_PERMIT": "is set inside the district's ordinary permit, not by a permit of its own",
      "PROHIBITED": "is prohibited by the rules"}),
    ("term_or_temporary_permit", "a short-term permit class", {}),
)
WORDS = {k: label for k, label, _v in QUESTIONS}
VALUES = {k: set(v) | {"SILENT"} for k, _label, v in QUESTIONS}
STATUTE = ("for the rig-supply well the statute supplies one: Water Code §36.117(b)(2) exempts a well supplying a rig drilling "
           "an oil or gas well the Railroad Commission permits, whatever a district's rules say")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    import yaml
    with open(PATH, encoding="utf-8") as fh:              # as safe_load reads it, by libyaml in a tenth of the time
        return (yaml.load(fh, getattr(yaml, "CSafeLoader", yaml.SafeLoader)) or {}).get("districts") or {}


def reload() -> None:
    _load.cache_clear()


def blocks() -> dict:
    """{the rules file's name for the district: its oilfield block} for every district with one encoded."""
    return {k: v["oilfield"] for k, v in _load().items() if isinstance(v, dict) and isinstance(v.get("oilfield"), dict)}


def record(district) -> tuple[str, dict] | None:
    """(the rules file's name for the district, its oilfield block), or None where none is encoded or the district was
    dissolved (gcdnames.succeeded_by): a dissolved district's rules are not the rules of the land it covered."""
    ds = blocks()
    k = gcdnames.match(district, ds) if ds else None
    if not k or gcdnames.succeeded_by(district) or gcdnames.succeeded_by(k):
        return None
    return k, ds[k]


def briefs(district) -> list[str]:
    """The district's management zones, its rules on curtailment and its rules on spacing, each in the one sentence its
    entry holds it in (zones_in_brief, curtailment_in_brief, spacing_in_brief), framed as the water read frames them;
    [] where the entry holds none, or the district was dissolved (gcdnames.succeeded_by)."""
    ds = _load()
    k = gcdnames.match(district, ds) if ds else None
    if not k or gcdnames.succeeded_by(district) or gcdnames.succeeded_by(k):
        return []
    e = ds[k] if isinstance(ds[k], dict) else {}
    framed = (("zones_in_brief", "management zones"), ("curtailment_in_brief", "rules on curtailment"),
              ("spacing_in_brief", "rules on spacing"))
    return [f"{k}'s {what}: {e[field]['says']}" for field, what in framed
            if isinstance(e.get(field), dict) and e[field].get("says")]


def responses(o: dict) -> list[dict]:
    """The block's answers from the district's office, oldest first: each with received, kind, record and says."""
    rs = o.get("responses") if isinstance(o, dict) else None
    return sorted((r for r in (rs or []) if isinstance(r, dict) and r.get("says") and r.get("received")),
                  key=lambda r: str(r["received"]))


def clause(district) -> str:
    """"<district>'s own rules on oilfield water (...): ...; the board decides each application" or ''. Where the
    district's office has answered the records request, its answer is quoted, dated, before the board's part."""
    hit = record(district)
    return render(*hit) if hit else ""


def render(name: str, o: dict) -> str:
    """The clause for one block under the rules file's name for its district, or '' where it answers nothing."""
    said, silent = [], []
    for key, label, verbs in QUESTIONS:
        a = o.get(key)
        if not isinstance(a, dict):
            continue
        v = str(a.get("value") or "").upper()
        if v == "SILENT":
            silent.append(key)
            continue
        rule = f" ({a['rule']})" if a.get("rule") else ""
        note = f" — {a['note']}" if a.get("note") else ""
        if key == "term_or_temporary_permit":
            said.append(f"short-term permits: {a.get('value')}{rule}")
        elif v in verbs:
            said.append(f"{label} {verbs[v]}{rule}{note}")
    if not said and not silent:
        return ""
    sup = o.get("superseded")
    on = sup.get("on") if isinstance(sup, dict) else None
    did = (sup.get("did") if isinstance(sup, dict) else None) or "adopted revised rules on"
    later = (f". The District {did} {on}, which superseded these and are not yet read here, so what follows is what "
             "the earlier rules said") if on else ""
    s = (f"{name}'s own rules on oilfield water ({o.get('read_from') or 'the district rules'}, read by hand "
         f"{o.get('read_on') or 'undated'}{later}): " + "; ".join(said))
    if silent:
        s += (("; " if said else "") + "silent on " + ", ".join(WORDS[k] for k in silent)
              + " — the rules say nothing either way, which is not an exemption")
        if "rig_supply_exempt" in silent:
            s += f" ({STATUTE})"
    for i, r in enumerate(responses(o)):
        s += (f"; {'asked for its records on such wells, ' if i == 0 else 'then '}the District's office answered on {r['received']}: "
              f"\u201c{str(r['says']).strip().rstrip('.')}\u201d" + _documents(r))
    return s + "; the board decides each application"


def _documents(r: dict) -> str:
    """', with N documents: <name>, whose <where> asks "<question>"; ...' for the documents an answer sent (round 10, step 88):
    each named as the office sent it, with the question or words it carries on such a well, never more of it."""
    docs = [d for d in (r.get("documents") or []) if isinstance(d, dict) and d.get("name")]
    if not docs:
        return ""
    words = {1: "one document", 2: "two documents", 3: "three documents", 4: "four documents"}.get(len(docs), f"{len(docs)} documents")
    said = [d["name"] + (f", whose {d['where']} asks \u201c{d['asks']}\u201d" if d.get("asks") and d.get("where")
                         else f", which asks \u201c{d['asks']}\u201d" if d.get("asks") else "") for d in docs]
    return f", with {words}: " + (said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1])
