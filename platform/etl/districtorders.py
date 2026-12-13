"""Temporary board orders of groundwater districts, read at render time from
data/water/district_orders.json.

WHY THIS IS NOT IN district_rules.yaml. A rulebook says what the rules are. A
board order says what the board is DOING under them right now, and stops. They
have different lifetimes and different evidence, and merging them would leave a
reader unable to tell a standing limit from a three-month suspension — or worse,
leave an expired order sitting in the rules after it lapsed.

THE THING THIS EXISTS TO CATCH is a buyer sizing a well against a district's
per-acre rules while the district is not accepting the application at all. A
production limit answers "how much"; an order like this answers "can I even
apply", and the second question can be closed while the first still reads open.

STATUS IS AS READ, NEVER AS OF TODAY. These orders end on conditions — a drought
stage lifting, a rulemaking completing — that produce no further publication. So
the clause names the termination TEST and the date the document was read, and
never asserts a present state it cannot verify. Where the order carries an
outside date the clause says that too, because an outside date is the one part
of the test a reader can check against a calendar.

AN ORDER THAT HAS ENDED SAYS SO (2026-11-11). The first order recorded ended by its own first test, when the
rulemaking it waited for took effect, and the clause went on calling it in force as read. An entry now carries
`ended` and `ended_by` once a later document shows that a termination test was met, and the clause then speaks in the
past tense: what the order did while it ran, the day and the test that ended it, what is in force in its place, and
the day that ending was read. An ended order binds no applicant, and it is still said, because a reader who met it
in September should learn that it is over.

AND IT CHANGES NONE OF THE THREE QUANTITIES. Authorized production, reported
pumping and modelled planning volumes are different numbers from different
processes. An order suspending the ISSUING of authorizations moves none of them;
it moves whether a new one can be obtained.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcdnames                                                             # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_orders.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def orders_for(district) -> list:
    """Every recorded order for this district, matched on the district NAME as
    the directory spells it, under the name given or the other name TWDB's GCD
    layer gives the same district (gcdnames.py — the parcel carries the short
    one). Never a partial or fuzzy match: a district the store does not carry
    returns nothing."""
    if not _norm(district):
        return []
    orders = _load().get("orders") or []
    k = gcdnames.match(district, {o.get("district") for o in orders if o.get("district")})
    return [o for o in orders if k and o.get("district") == k]


def _ended(o: dict) -> str:
    """An order that has ended, in the past tense: what it did while it ran, the day and the test that ended it, what
    is in force in its place, and the day the ending was read."""
    cov = o.get("covered_applications") or []
    bits = [f"**{o.get('district')} board order {o.get('order_no')}** (adopted {o.get('adopted')}) ENDED on "
            f"{o.get('ended')}: {o.get('ended_by')}."]
    if cov:
        bits.append("While it ran the District did not accept or process: " + "; ".join(cov)
                    + (f" — {o['covered_where']}" if o.get("covered_where") else "") + ".")
    if o.get("what_is_in_force_now"):
        bits.append(o["what_is_in_force_now"])
    bits.append(f"It was a TEMPORARY BOARD ORDER, not a rule, and it binds no applicant now. Its ending was read on "
                f"{o.get('status_read_on')} ({o.get('ended_document_url') or o.get('source_document_url')})")
    return " ".join(b for b in bits if b)


def clause(district) -> str:
    """What a district's temporary orders mean for someone who wants a new
    permit, or '' where none is recorded. An order that has ended is said as ended."""
    out = []
    for o in orders_for(district):
        if o.get("ended"):
            out.append(_ended(o))
            continue
        term = o.get("terminates_automatically_on_the_earliest_of") or []
        # A district that posts an order on a page of its own publishes no dated notice of it: nothing is said of
        # a notice then, where "noticed None" had been waiting for the first such order (2026-12-13).
        noticed = f", noticed {o['notice_published']}" if o.get("notice_published") else ""
        bits = [f"**{o.get('district')} board order {o.get('order_no')}** "
                f"(adopted {o.get('adopted')}, effective {o.get('effective')}{noticed}): {o.get('what_it_does')}"]
        cov = o.get("covered_applications") or []
        if cov:
            # Parenthesised deliberately: written without them the conditional
            # binds the whole expression and the covered list disappears
            # whenever covered_where is absent.
            bits.append("It covers " + "; ".join(cov)
                        + (f" — {o['covered_where']}" if o.get("covered_where") else "") + ".")
        notc = o.get("not_covered") or []
        if notc:
            bits.append("It does NOT cover " + "; ".join(notc[:6])
                        + (f", and {len(notc) - 6} further categories the order lists" if len(notc) > 6 else ""))
        for c in (o.get("consequences_for_an_applicant") or []):
            bits.append(c[0].upper() + c[1:])
        if o.get("exception"):
            bits.append("Exception: " + o["exception"])
        if term:
            bits.append(("It terminates automatically on the earliest of: " + "; ".join(term)
                         + ". " + (o.get("no_automatic_renewal") or "")).strip())
        if o.get("what_the_pending_amendments_would_add"):
            bits.append("The rulemaking behind it: " + o["what_the_pending_amendments_would_add"])
        bits.append(f"This is a TEMPORARY BOARD ORDER, not a rule — {o.get('is_a_new_rule_basis')} — and it "
                    f"changes none of authorized production, reported pumping or modelled planning volumes; "
                    f"it changes whether a NEW authorization can be obtained. "
                    f"Status IN FORCE as read on {o.get('status_read_on')}, which is not a live check: the "
                    f"order can end on its own terms without further publication"
                    + (f", and its outside date is {o.get('outside_date')}" if o.get("outside_date") else "")
                    + f" ({o.get('source_document_url')})")
        out.append(" ".join(b for b in bits if b))
    return (" · ".join(out)) if out else ""
