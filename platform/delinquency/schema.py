#!/usr/bin/env python3
"""
schema — the normalised delinquent-tax record, the parcel-level summary, and
the boundary between them that owner identity may not cross.

TWO LAYERS, AND THE WALL IS STRUCTURAL.

    DelinquentRecord   one taxing unit's unpaid tax on one account for one
                       tax year. Lives only under cad_local/ (gitignored, with
                       the licensed roll data). May carry owner name, mailing
                       address, situs and legal description, because the
                       MATCHER NEEDS THEM: levels 3, 4 and 5 of the match
                       hierarchy are legal description, situs and owner.

    ParcelDelinquency  what a parcel is allowed to know. Counts, years, money,
                       status, provenance. NO OWNER FIELDS AT ALL — they are
                       not redacted here, they are absent from the type.

The wall is a type boundary rather than a redaction step because a redaction
step is something a future caller forgets. summarise() is the only way to get
from one to the other and it cannot carry a field the target has no slot for.
PII_FIELDS is named so validators can assert the absence rather than trust it.

WHY "NO DELINQUENCY FOUND" IS NOT "CURRENT". A delinquent roll lists accounts
that owe. A parcel absent from it is a parcel the roll did not list, which has
two causes that the file cannot tell apart: the taxes are paid, or the account
is not covered by this collector's roll (another taxing unit collects its own,
the account is new, the file is a partial extract). So the status vocabulary
has no CURRENT that a pipeline can reach on its own — only a source that
states an account is paid in full can produce it, and none of the bulk sources
read so far does. NO_DELINQUENCY_FOUND is the honest ceiling for negative
evidence, and UNKNOWN is what a county with no source at all produces.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict, fields as dc_fields
from decimal import Decimal
from typing import Any

# ---------------------------------------------------------------- vocabularies

# What a parcel's tax standing can be. Ordered worst-known to best-known; the
# aggregate takes the WORST standing among a parcel's records, never the best,
# for the same reason the county-rules standing does: one delinquent unit makes
# the parcel delinquent whatever the others say.
STATUS_UNKNOWN = "UNKNOWN"                          # no source covers this county, or the source cannot say
STATUS_PAID = "PAID"                                # the SOURCE states this year is settled
STATUS_NONE_FOUND = "NO_DELINQUENCY_FOUND"          # source covers it; this parcel is not on the roll
STATUS_CURRENT_BALANCE = "CURRENT_BALANCE"          # money owed for a year the county has NOT called delinquent
STATUS_DEFERRED = "DEFERRED"                        # Tax Code 33.06/33.065 deferral — collection suspended by law
STATUS_DELINQUENT = "DELINQUENT"
STATUS_SUIT = "DELINQUENT_TAX_SUIT"
STATUS_FORECLOSURE = "DELINQUENT_FORECLOSURE"
STATUS_SALE = "DELINQUENT_TAX_SALE"
# Ordered least-informative to worst; `worst_status` reports the highest.
STATUS_ORDER = [STATUS_UNKNOWN, STATUS_PAID, STATUS_NONE_FOUND, STATUS_CURRENT_BALANCE,
                STATUS_DEFERRED, STATUS_DELINQUENT, STATUS_SUIT, STATUS_FORECLOSURE, STATUS_SALE]
STATUSES = set(STATUS_ORDER)

# SEMANTIC QUARANTINE. The vocabulary above exists so that a row the source
# cannot characterise is never rounded toward debt, and so that a row it CAN
# characterise is not thrown away either.
#
# Cameron is the worked example. Its file carries 222,900 current-year rows:
# 202,014 settled and 20,886 owing. Under the old vocabulary all 222,900
# collapsed to UNKNOWN, which threw away a fact the county does publish. They
# are now PAID and CURRENT_BALANCE — true statements, made by the county,
# about a year the county has NOT called delinquent.
#
# CURRENT_BALANCE IS NOT A SOFTER DELINQUENT. It is money owed on a year whose
# delinquency the source does not assert, and it is the single most dangerous
# status in this file, because rounding it up is precisely the error the whole
# layer refuses. So:
REACHES_PARCEL = (STATUS_DEFERRED, STATUS_DELINQUENT, STATUS_SUIT,
                  STATUS_FORECLOSURE, STATUS_SALE)
# Only those reach a ParcelDelinquency. UNKNOWN, PAID, NO_DELINQUENCY_FOUND and
# CURRENT_BALANCE stay at the RECORD level, where provenance can show them,
# and never become a parcel-level claim. Keeping merely-billed rows made
# Dallas's parcel file 690,295 entries and 612 MB and filled the disk; keeping
# CURRENT_BALANCE rows would do the same to Cameron while also implying a
# standing the county never stated.

# What the source says about litigation, which is NOT the same question as
# whether a cause number exists. Dallas writes an explicit SUIT column ('A',
# 'J', 'L') and that is CONFIRMED. Cameron writes a CAUSE NUMBER on 14,709
# rows and nothing else — and Travis's own layout warns a cause number "does
# not guarantee suit has been or will be filed" — so that is POSSIBLE, and a
# POSSIBLE never produces DELINQUENT_TAX_SUIT.
SUIT_CONFIRMED = "TAX_SUIT_CONFIRMED"
SUIT_POSSIBLE = "TAX_SUIT_POSSIBLE"
SUIT_NONE = "NO_TAX_SUIT_EVIDENCE"
SUIT_UNKNOWN = "UNKNOWN"
SUIT_ORDER = [SUIT_UNKNOWN, SUIT_NONE, SUIT_POSSIBLE, SUIT_CONFIRMED]
SUIT_LEVELS = set(SUIT_ORDER)

MATCH_EXACT, MATCH_HIGH, MATCH_MEDIUM, MATCH_LOW, MATCH_UNMATCHED = "EXACT", "HIGH", "MEDIUM", "LOW", "UNMATCHED"
MATCH_LEVELS = (MATCH_EXACT, MATCH_HIGH, MATCH_MEDIUM, MATCH_LOW, MATCH_UNMATCHED)
# A match at or below this rank never attaches to a parcel automatically. Owner
# name alone is level 5 in the brief's hierarchy and lands here: a landowner
# holds many parcels, so an owner match says nothing about WHICH one owes.
NO_AUTO_ATTACH = {MATCH_LOW, MATCH_UNMATCHED}

CONF_HIGH, CONF_MEDIUM, CONF_LOW, CONF_UNKNOWN = "HIGH", "MEDIUM", "LOW", "UNKNOWN"
CONFIDENCES = (CONF_HIGH, CONF_MEDIUM, CONF_LOW, CONF_UNKNOWN)

TAXING_UNIT_TYPES = {"county", "school_district", "city", "hospital_district", "college_district",
                     "water_district", "emergency_services", "special_district", "road_district",
                     "municipal_utility_district", "other", "unknown"}

# The fields a DelinquentRecord may hold that identify a PERSON rather than a
# property. Nothing downstream of summarise() may carry them; validators assert
# it, and redact() strips them for any file that leaves the restricted tree.
PII_FIELDS = frozenset({"owner_name", "owner_mailing_address", "situs_address", "legal_description"})


@dataclass
class DelinquentRecord:
    """One taxing unit's unpaid tax, on one account, for one tax year.

    RESTRICTED. Written only under cad_local/. Do not add a writer that puts
    this type into the parquet index, a map product, a memo or an API response
    — summarise() exists for that and drops what must not travel.
    """
    # identity ------------------------------------------------------------
    county: str
    county_fips: str
    source_account_number: str                  # verbatim, never rewritten
    normalized_account_number: str | None = None
    source_property_id: str | None = None       # a second id where the county keeps two
    property_id_rule: str | None = None         # the measured county rule that read source_property_id out of the account, where one did
    tax_year: int | None = None
    taxing_unit_name: str | None = None
    taxing_unit_type: str = "unknown"
    bill_id: str | None = None                  # supplemental/amended bills split on this

    # restricted identity — matcher input only ----------------------------
    owner_name: str | None = None
    owner_mailing_address: str | None = None
    situs_address: str | None = None
    legal_description: str | None = None

    # money — Decimal or None, never float, never 0 standing in for absent --
    # THE BILL AS LEVIED, where the source publishes it separately from what
    # remains owed. Taylor's vendor layout names four money columns and splits
    # them exactly this way: base_mno/base_ins are "original Bill M&O/I&S
    # amount" while base_mno_due/base_ins_due are what is still due. Williamson
    # does the same with Tax M&O/I&S against Tax Due M&O/I&S.
    #
    # IT IS NOT PART OF ANY TOTAL AND NEVER REACHES A PARCEL. A levy is what
    # was billed, not what is owed; adding it to a balance would double the
    # debt, and reporting it as a balance would claim a paid-down bill is
    # still outstanding in full. ParcelDelinquency has no slot for it by
    # design — it exists so the distinction the county publishes survives into
    # the record layer instead of being flattened away, and so a reconciliation
    # against a county control total that totals the LEVY has something true
    # to compare against.
    original_levy: Decimal | None = None
    base_tax_due: Decimal | None = None
    penalty_due: Decimal | None = None
    interest_due: Decimal | None = None
    attorney_fee_due: Decimal | None = None
    other_fee_due: Decimal | None = None
    total_due: Decimal | None = None

    # legal standing ------------------------------------------------------
    delinquent_status: str = STATUS_UNKNOWN
    delinquency_date: str | None = None         # ISO date the source states, not one we computed
    deferred_status: bool | None = None
    abatement_status: bool | None = None
    installment_status: bool | None = None
    tax_suit_status: bool | None = None          # TRUE only where the source CONFIRMS a suit
    tax_suit_evidence: str = SUIT_UNKNOWN        # what the source actually supports
    foreclosure_status: bool | None = None
    tax_sale_status: bool | None = None
    # Where the source is a tax-sale list rather than a roll: the stage the
    # listing states, in the source's own terms (scheduled for sale on a date,
    # struck off and held for resale, listed for a future sale). Never money,
    # never identity — a phrase about the PROPERTY's place in the process.
    tax_sale_stage: str | None = None

    # provenance — every one of these is required for a record to publish ---
    source_name: str | None = None
    source_url: str | None = None
    source_file: str | None = None
    source_record_id: str | None = None
    source_date: str | None = None              # the date the SOURCE is as-of
    retrieved_at: str | None = None             # the date WE fetched it
    parser: str | None = None                   # e.g. "tx_generic_csv_v1"
    match_method: str | None = None
    match_confidence: str = MATCH_UNMATCHED
    source_confidence: str = CONF_UNKNOWN
    parcel_id: str | None = None                # the ACRE apn, once matched
    raw_record_reference: str | None = None     # path#line into the preserved raw file

    def dedupe_key(self) -> tuple:
        """The composite key a duplicate is judged on.

        THE IDENTITY IS THE SOURCE ACCOUNT, NOT THE MATCH KEY. Two rows are the
        same row only when the COUNTY says they are the same account — so this
        keys on source_account_number, verbatim. The normalised form is a key
        for FINDING a parcel and is deliberately lossy: Travis's match key is
        a 9-digit slice of a 14-digit account, so accounts ...0000 and ...0001
        share it. Keying identity on the normalised form collapsed those into
        one row and silently deleted $407,215.58 of real Travis debt — one
        parcel there carries four separate accounts totalling $51,689.
        And never the parcel id alone: one parcel legitimately carries many
        rows across taxing units, years and supplemental bills.
        """
        return (self.county_fips, self.source_account_number or self.normalized_account_number,
                self.tax_year, (self.taxing_unit_name or "").upper(), self.bill_id or "")

    def is_delinquent(self) -> bool:
        return self.delinquent_status in (STATUS_DELINQUENT, STATUS_SUIT, STATUS_FORECLOSURE, STATUS_SALE)

    def reaches_parcel(self) -> bool:
        """Whether this record may become part of a parcel-level claim. See
        REACHES_PARCEL — a billed-but-not-delinquent row does not."""
        return self.delinquent_status in REACHES_PARCEL


@dataclass
class ParcelDelinquency:
    """What one ACRE parcel is allowed to know about its tax standing.

    PUBLISHABLE. No owner name, no mailing address, no situs, no legal
    description — the type has no slot for any of them.
    """
    parcel_id: str
    county: str
    county_fips: str
    status: str = STATUS_UNKNOWN
    tax_delinquent: bool = False
    delinquent_year_count: int = 0
    oldest_delinquent_year: int | None = None
    newest_delinquent_year: int | None = None
    delinquent_taxing_unit_count: int = 0
    taxing_unit_types: list = field(default_factory=list)   # kinds, not names of people
    total_base_tax_due: Decimal | None = None
    total_penalty_interest: Decimal | None = None
    total_fees: Decimal | None = None
    total_amount_due: Decimal | None = None
    has_deferred_tax: bool = False
    has_tax_suit: bool = False                   # confirmed suits only
    tax_suit_evidence: str = SUIT_UNKNOWN        # strongest evidence among this parcel's records
    has_foreclosure: bool = False
    has_tax_sale: bool = False
    tax_sale_stage: str | None = None            # the listing's stage(s), where a sale list is the source
    record_count: int = 0
    confidence: str = CONF_UNKNOWN
    match_confidence: str = MATCH_UNMATCHED
    source_name: str | None = None
    source_url: str | None = None
    source_date: str | None = None
    retrieved_at: str | None = None
    parser: str | None = None


def worst_status(statuses) -> str:
    """The worst standing in the list — the parcel's standing.

    One taxing unit in suit makes the parcel's standing DELINQUENT_TAX_SUIT
    however current the other three are. Reporting the best row would let a
    paid county line hide an ISD foreclosure.
    """
    worst, rank = STATUS_UNKNOWN, -1
    for s in statuses:
        if s in STATUSES and STATUS_ORDER.index(s) > rank:
            worst, rank = s, STATUS_ORDER.index(s)
    return worst


def _add(a: Decimal | None, b: Decimal | None) -> Decimal | None:
    """Sum that keeps None distinct from zero. A column the county does not
    publish must not total to $0.00, which reads as 'nothing owed'."""
    if a is None:
        return b
    return a if b is None else a + b


def summarise(parcel_id: str, county: str, county_fips: str, records: list) -> ParcelDelinquency:
    """The parcel-level view of its records. THE ONLY DOOR out of the
    restricted layer: it reads DelinquentRecord and returns a type with no
    owner fields, so identity cannot leak by a caller's oversight."""
    out = ParcelDelinquency(parcel_id=parcel_id, county=county, county_fips=county_fips)
    if not records:
        return out
    delinq = [r for r in records if r.is_delinquent()]
    out.record_count = len(records)
    out.status = worst_status([r.delinquent_status for r in records])
    out.tax_delinquent = bool(delinq)
    years = sorted({r.tax_year for r in delinq if r.tax_year is not None})
    out.delinquent_year_count = len(years)
    out.oldest_delinquent_year = years[0] if years else None
    out.newest_delinquent_year = years[-1] if years else None
    out.delinquent_taxing_unit_count = len({(r.taxing_unit_name or "").upper() for r in delinq if r.taxing_unit_name})
    out.taxing_unit_types = sorted({r.taxing_unit_type for r in delinq if r.taxing_unit_type and r.taxing_unit_type != "unknown"})
    for r in delinq:
        out.total_base_tax_due = _add(out.total_base_tax_due, r.base_tax_due)
        out.total_penalty_interest = _add(out.total_penalty_interest, _add(r.penalty_due, r.interest_due))
        out.total_fees = _add(out.total_fees, _add(r.attorney_fee_due, r.other_fee_due))
        out.total_amount_due = _add(out.total_amount_due, r.total_due)
    out.has_deferred_tax = any(r.deferred_status for r in records)
    out.has_tax_suit = any(r.tax_suit_status for r in records)
    out.tax_suit_evidence = _strongest([r.tax_suit_evidence for r in records], SUIT_ORDER)
    out.has_foreclosure = any(r.foreclosure_status for r in records)
    out.has_tax_sale = any(r.tax_sale_status for r in records)
    out.tax_sale_stage = "; ".join(sorted({r.tax_sale_stage for r in records if r.tax_sale_stage})) or None
    # The parcel is only as good as its WEAKEST attaching record: a summary
    # built from one exact match and one address guess is an address guess.
    out.match_confidence = _weakest([r.match_confidence for r in records], MATCH_LEVELS)
    out.confidence = _weakest([r.source_confidence for r in records], CONFIDENCES)
    first = records[0]
    out.source_name, out.source_url = first.source_name, first.source_url
    out.source_date, out.retrieved_at, out.parser = first.source_date, first.retrieved_at, first.parser
    return out


def _strongest(values, order) -> str:
    """The strongest value present, by the order given (weakest first). Used
    for suit evidence, where one confirmed suit among four rows is the answer
    — the opposite of the match-confidence rule, where the weakest wins."""
    rank = -1
    for v in values:
        if v in order:
            rank = max(rank, order.index(v))
    return order[rank] if rank >= 0 else order[0]


def _weakest(values, order) -> str:
    """The weakest value present, by the order given (strongest first)."""
    rank = -1
    for v in values:
        if v in order:
            rank = max(rank, order.index(v))
    return order[rank] if rank >= 0 else order[-1]


def redact(record) -> dict:
    """A DelinquentRecord as a dict with every PII field removed and Decimals
    as strings. What a QA export, a bug report or a shared sample may contain."""
    d = asdict(record) if not isinstance(record, dict) else dict(record)
    for k in PII_FIELDS:
        d.pop(k, None)
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in d.items()}


def carries_pii(payload) -> set:
    """Which PII field names appear in a payload — for validators that must
    ASSERT the wall rather than assume it."""
    if hasattr(payload, "__dataclass_fields__"):
        payload = asdict(payload)
    if isinstance(payload, dict):
        return {k for k in payload if k in PII_FIELDS}
    return set()


PUBLISHABLE_FIELDS = tuple(f.name for f in dc_fields(ParcelDelinquency))
