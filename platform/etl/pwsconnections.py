"""Who a public water system ALREADY SERVES, and the identifier bridge that came
with it, read at render time from data/water/pws_connections.json.

A service-area polygon says where a utility may serve. A facility inventory says
what it operates. This says what it has actually been doing: metered connections
and metered volume split by customer class — single-family, multi-family,
commercial, INDUSTRIAL, institutional, agriculture and reuse — per system per
year, from TWDB's own categorical report.

WHY THE INDUSTRIAL COLUMN IS THE ONE TO READ. A utility that already meters
industrial customers and bills industrial volume has served an industrial load
before; a utility whose metered volume is entirely single-family has not. That is
not a capacity and not a commitment, and the clause says so — but it is a
materially different starting point for the conversation, and it is the first
thing in this project that distinguishes the two.

AND THE CROSSWALK. TWDB's water use survey is keyed by survey number and
everything from EPA and TCEQ by the PWS id, and the two had never been joined
here because joining them on utility names would attach one utility's water to
another's parcels. This report carries both identifiers on the same row, so the
join is TWDB's own. No name is matched.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_connections.json")

# The classes worth naming in a sentence, in the order a reader wants them.
NAMED = (("industrial", "industrial"), ("commercial", "commercial"),
         ("institutional", "institutional"), ("agriculture", "agricultural"),
         ("reuse", "reuse"), ("multi_family", "multi-family"),
         ("single_family", "single-family"))


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def system(pwsid) -> dict | None:
    return (_load().get("systems") or {}).get(str(pwsid or "").strip().upper())


def pwsid_for_survey(survey_no) -> str | None:
    """The PWS id TWDB itself puts on the same row as this survey number.

    Returns None for a survey number the report does not carry — which is the
    right answer for a manufacturing or mining self-supplier, because it is not
    a public water system and has no PWS id to find.
    """
    xw = (_load().get("crosswalk") or {}).get("survey_no_to_pwsid") or {}
    return xw.get(re.sub(r"\D", "", str(survey_no or "")))


def survey_for_pwsid(pwsid) -> str | None:
    xw = (_load().get("crosswalk") or {}).get("pwsid_to_survey_no") or {}
    return xw.get(str(pwsid or "").strip().upper())


def _gal(n) -> str:
    if n is None:
        return ""
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f} billion gallons"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.0f} million gallons"
    return f"{n:,.0f} gallons"


def clause(pwsid) -> str:
    """What this system metered, by customer class, in its latest reported year."""
    rec = system(pwsid)
    if not rec:
        return ""
    conn = rec.get("connections") or {}
    vol = rec.get("volume_gallons") or {}
    year = rec.get("year")
    total = rec.get("total_metered_connections")
    bits = []
    for key, word in NAMED:
        c, v = conn.get(key), vol.get(key)
        if not c and not v:
            continue
        piece = f"{c:,} {word}" if c else f"{word}"
        if v:
            piece += f" ({_gal(v)})"
        bits.append(piece)
    if not bits:
        return ""
    out = (f"; in {year} it reported {total:,} metered connections to TWDB"
           if total else f"; in {year} it reported to TWDB")
    out += " — " + ", ".join(bits)
    if rec.get("serves_industrial"):
        out += (". IT ALREADY METERS INDUSTRIAL CUSTOMERS, which is a different starting point from a "
                "utility that has only ever served houses — though it is still not a capacity and still "
                "not a commitment to serve anyone new")
    else:
        out += (". NO INDUSTRIAL CONNECTION is on its categorical report, so an industrial load here "
                "would be a first for this utility as TWDB records it")
    return out


def crosswalk_note() -> str:
    """How the identifier bridge was made, for anywhere that shows a joined figure."""
    c = ((_load().get("crosswalk") or {}).get("counts") or {})
    if not c:
        return ""
    return (f"survey number and PWS id are joined from TWDB's own report, which carries both on one row "
            f"({c.get('pairs_whose_pwsid_is_in_the_sdwis_inventory', 0):,} one-to-one pairs, "
            f"{c.get('survey_numbers_with_more_than_one_pws', 0)} survey numbers and "
            f"{c.get('pws_with_more_than_one_survey_number', 0)} PWS codes held back as conflicts); no "
            f"utility name is matched to any other")
