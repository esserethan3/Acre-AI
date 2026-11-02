#!/usr/bin/env python3
"""
normalize — the three value types a delinquent tax roll is made of, parsed
so that a wrong answer is impossible rather than merely unlikely.

Money is Decimal, never float. A tax balance is a legal quantity; 0.1 + 0.2
is not 0.3 in binary floating point, and a penalty-and-interest column summed
across 18,000 accounts in float drifts by cents that a county will not
recognise. Everything here returns Decimal or None.

Account numbers are the join key, and the join is where this layer either
works or silently attaches one owner's debt to another owner's land. So the
rule is: THE SOURCE VALUE IS NEVER DESTROYED. normalize_account returns a
normalised form for matching and the caller keeps the original beside it.
Normalisation is county-aware because it has to be: stripping dashes turns
Bexar's "04007-002-1920" into "040070021920", which is right, and would turn
a county whose accounts are "12-345" and "123-45" into the same string, which
is a false match on real money. A county whose rule is not known gets the
conservative treatment and says so.
"""
from __future__ import annotations
import re
from decimal import Decimal, InvalidOperation

# A tax year outside this window is a parse failure, not a tax year. The floor
# is not arbitrary: Tax Code 33.05 bars most personal-property suits after four
# years and real-property tax liens are extinguished after twenty, so a roll
# offering 1804 is reading a column that is not a year at all.
# Dallas's roll carries live receivables back to 1974 — a real property tax lien
# is not extinguished by the passage of time the way a personal-property suit is,
# so a 1970s year on a cumulative roll is data, not corruption. The floor exists
# only to catch a column that is not a year at all.
#
# IT WAS 1950, CHOSEN WHEN 1974 WAS THE OLDEST YEAR ANYBODY HAD SEEN, AND THAT
# WAS TOO HIGH. Tarrant's receivable file carries 47 rows for tax years 1939 to
# 1949, each with a balance and each with a delinquency date of 1 February in
# the following year — 1939 levied, 02/01/1940 delinquent, $5.60 still owed.
# That is the shape of a real receivable, not a misread column, and the floor
# was silently dropping the tax year off every one of them: the record still
# became DELINQUENT (the rule reads the date, not the year) but lost the year,
# so a parcel's oldest_delinquent_year could be a decade wrong.
#
# 1900 still does the job the floor exists for. A column that is not a year
# reads as 0701 (a date's first four digits), 1234, or a levy amount, and all
# of those fail either the four-digit match or this bound.
MIN_TAX_YEAR = 1900
MAX_TAX_YEAR_AHEAD = 1          # next year's roll can exist before 1 January

_MONEY_STRIP = re.compile(r"[\s$,]")
_PARENS = re.compile(r"^\((.*)\)$")
_NULLISH = {"", "-", "--", "n/a", "na", "none", "null", "nil", "not available", ".", "*"}
_SCIENTIFIC = re.compile(r"^[+-]?\d(?:\.\d+)?[eE][+-]?\d+$")


class MoneyParseError(ValueError):
    """The cell was not empty and was not a number — a parser must not guess."""


def parse_money(value, *, field: str = "amount") -> Decimal | None:
    """A money cell as Decimal, or None where the source recorded nothing.

    Accepts $1,234.56 / 1,234.56 / 1234.56 / (123.00) / 123.00- / blank / N/A.
    Parenthesised and trailing-minus forms are NEGATIVE — accounting notation
    for a credit — and a roll legitimately carries credits (an overpayment, a
    successful protest applied after billing), so they are preserved rather
    than clamped at zero. A cell that is neither empty nor parseable raises:
    a delinquent balance quietly read as 0 is the worst outcome this module
    can produce, because it looks like a paid account.
    """
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    if isinstance(value, float):
        # A float reached us from a spreadsheet reader. Route it through str()
        # so 8942.170000000001 becomes 8942.17 rather than carrying its binary
        # error into a sum of 18,000 accounts.
        return Decimal(repr(value))
    s = str(value).strip()
    if s.lower() in _NULLISH:
        return None
    neg = False
    m = _PARENS.match(s)
    if m:
        neg, s = True, m.group(1).strip()
    if s.endswith("-"):
        neg, s = True, s[:-1].strip()
    s = _MONEY_STRIP.sub("", s)
    if s.startswith("-"):
        neg, s = True, s[1:]
    if s.lower() in _NULLISH or not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise MoneyParseError(f"{field}: {value!r} is neither empty nor a number") from None
    return -d if neg else d


def parse_implied_decimal(value, places: int = 2, *, field: str = "amount") -> Decimal | None:
    """A zero-padded integer whose last `places` digits are cents.

    Dallas's TRW file writes $20.03 as "00000002003". Read as an ordinary
    number that is $2,003.00 — a hundredfold overstatement of what somebody
    owes, on every row, in a file of two million. The county's own layout
    calls the field NUMERIC and its sample makes the scale unambiguous, so
    the scale is declared per county in the ingestion config and applied
    here rather than guessed from the magnitude.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() in _NULLISH:
        return None
    neg = s.startswith("-")
    s = s.lstrip("-").strip()
    # A sign written INSIDE the zero padding. Williamson's export spells -$0.01
    # as "000000-001": the field is right-justified digits and the minus takes
    # the place of a leading zero. Read literally it is not a number at all and
    # the row is rejected; read as the vendor means it, it is a one-cent credit.
    m = re.fullmatch(r"0*-(\d+)", s)
    if m:
        neg, s = True, m.group(1)
    if not s.isdigit():
        # A file that mixes a formatted amount into an implied-decimal column
        # is telling us the config is wrong; fall back rather than mis-scale.
        return parse_money(value, field=field)
    d = Decimal(s).scaleb(-int(places))
    return -d if neg else d


def parse_tax_year(value, *, this_year: int, field: str = "tax_year") -> int | None:
    """A tax year, or None where the cell held none.

    A TAX YEAR IS NOT A DATE. The roll's own column is the year the tax was
    levied for; a delinquency date, a billing date and a file-publication date
    are three other things and none of them may be substituted here. This
    accepts a bare year and a leading year inside a longer label ("2022 County
    M&O", "TY2022"), and rejects everything else rather than guessing — a
    two-digit year is refused outright because "22" is 1922 as readily as 2022
    and nothing in the cell settles it.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        y = value
    else:
        s = str(value).strip()
        if s.lower() in _NULLISH:
            return None
        m = re.search(r"(?<!\d)(\d{4})(?!\d)", s)
        if not m:
            return None
        y = int(m.group(1))
    if y < MIN_TAX_YEAR or y > this_year + MAX_TAX_YEAR_AHEAD:
        return None
    return y


def looks_scientific(value) -> bool:
    """Whether a cell arrived as 1.23E+10 — a long numeric account number that
    a spreadsheet turned into a float and back. The account is unrecoverable
    at that point (the low digits are gone), so this is a hard reject, not a
    repair: the file has to be re-read as text."""
    return bool(_SCIENTIFIC.match(str(value or "").strip()))


# How a county's account numbers are shaped. A county absent from this table
# gets CONSERVATIVE: case and outer whitespace only, which can never merge two
# distinct accounts. The entries here are the ones whose shape has actually
# been read off that county's own file, and each says where that came from.
#     strip_separators  -  . / and spaces removed (a purely cosmetic separator)
#     upper             uppercase (accounts carrying letter prefixes: R, A, U)
#     zero_pad          left-pad digits to a fixed width, for rolls that drop
#                       leading zeroes when a column passes through a number
CONSERVATIVE = {"upper": True, "strip_separators": False, "zero_pad": None}
COUNTY_ACCOUNT_RULES: dict[str, dict] = {
    # Bexar's CAD account is a formatted geo id: 05 digits - 03 - 04, dashes
    # cosmetic. Verified against cad_local/index/Bexar.parquet, whose apn column
    # carries the dashed form on all 703,258 rows.
    "Bexar": {"upper": True, "strip_separators": True, "zero_pad": None},
    # Collin's CAD account is an R-number the two offices write differently:
    # the appraisal district dashes it ("R-8753-003-0250-1") and the tax
    # office does not ("R006600N00042"). Both are 13 characters once the
    # dashes go, and stripping them lifts the match from 0 to 63.4% of the
    # county's real-property delinquent accounts. Verified against
    # cad_local/index/Collin.parquet.
    "Collin": {"upper": True, "strip_separators": True, "zero_pad": None},
    # Cameron's CAD account is 16 digits written 2-4-4-4-2 with dashes
    # ("82-9000-1000-0108-01"); the tax office writes the same 16 digits with
    # no separators. Stripping them matches 174,371 of the county's 175,338
    # ACRE parcels (99.4%). Verified against cad_local/index/Cameron.parquet.
    "Cameron": {"upper": True, "strip_separators": True, "zero_pad": None},
    # Angelina's ACT file writes the appraisal-district number as 15 bare
    # digits; ACRE's apn is the same 15 digits dashed 4-3-3-3-2. Stripping
    # separators joins 4,592 of the file's 7,305 delinquent accounts (62.9%).
    "Angelina": {"upper": True, "strip_separators": True, "zero_pad": None},
    # Tarrant's tax office writes its account as eleven zero-filled digits
    # (Rec.DAT, Master.dat and the crosswalk are keyed on that form); the
    # appraisal district — and the delinquent-tax counsel's sale list, which
    # copies it — writes the same number without the leading zeros ("41645618").
    # Zero-filling joins 400 of the list's 407 Tarrant accounts to the
    # crosswalk. ACRE's Tarrant apn is dashed text ("14437-2-1") that the pad
    # never touches, and an eleven-digit account is left as it is.
    "Tarrant": {"upper": True, "strip_separators": False, "zero_pad": 11},
    # Denton's tax office writes its account as the appraisal district's number
    # with the district's three-letter tag ("333222DEN", "13126261TAR", and a
    # split interest "123456-1DEN"); ACRE's Denton apn is the district's geo id
    # ("SL2957A-00000D-0000-0028-0000"), a different identifier system, so no
    # spelling of the account is ever an apn and the county runs crosswalk_only
    # through the master-roll crosswalk (crosswalk.build_denton). The dash in a
    # split-interest account is part of the key the master writes, so it stays.
    "Denton": {"upper": True, "strip_separators": False, "zero_pad": None},
    # THE SALE LIST'S COUNTIES. The delinquent-tax counsel's list writes the
    # collector's account as bare digits; ACRE's apn in these counties is the
    # same digits with dashes. Each rule below was measured against the
    # county's index before it was written (salelist.py's first statewide
    # read, 2026-09-14): the share of the county's live listings whose bare
    # account equals exactly one dash-stripped apn, with ambiguous keys
    # dropped. Every match is then checked against the listing's own point.
    "Galveston": {"upper": True, "strip_separators": True, "zero_pad": None},   # 165 of 173 (95%); apn 9999-9999-9999-999; 1 ambiguous key dropped
    "Liberty": {"upper": True, "strip_separators": True, "zero_pad": None},     # 82 of 113 (73%); apn 999999-999999-999
    "Val Verde": {"upper": True, "strip_separators": True, "zero_pad": None},   # 31 of 33 (94%); apn 9999-9999-9999
    "Cass": {"upper": True, "strip_separators": True, "zero_pad": None},        # 42 of 43 (98%); apn 99999-99999-99999-999999
    "Victoria": {"upper": True, "strip_separators": True, "zero_pad": None},    # 46 of 55 (84%); apn 99999-999-99999
    # Jasper's apn is twelve digits; the list writes the same number without
    # its leading zeros (ten or eleven digits). Zero-filling joins 143 of 143.
    "Jasper": {"upper": True, "strip_separators": False, "zero_pad": 12},
}


def account_rule(county: str | None) -> dict:
    return COUNTY_ACCOUNT_RULES.get(county or "", CONSERVATIVE)


def normalize_account(value, county: str | None = None) -> str | None:
    """The match key for an account number. Returns None for an empty cell.

    NEVER call this without keeping the source value: source_account_number is
    what a person checks against the county's own screen, and it is the only
    thing that can be handed back to the county when a match is disputed.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() in _NULLISH:
        return None
    rule = account_rule(county)
    if rule.get("upper"):
        s = s.upper()
    if rule.get("strip_separators"):
        s = re.sub(r"[\s\-./]", "", s)
    width = rule.get("zero_pad")
    if width and s.isdigit():
        s = s.zfill(int(width))
    return s or None


def normalize_text(value) -> str | None:
    """Collapse whitespace and case for a free-text field used in matching
    (a legal description, a situs line). Returns None for an empty cell."""
    if value is None:
        return None
    s = re.sub(r"\s+", " ", str(value)).strip().upper()
    return s or None
