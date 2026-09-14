#!/usr/bin/env python3
"""
adapters — the handful of file shapes a county delinquency source actually
comes in, driven by the registry's per-county field map rather than by 254
bespoke scripts.

An adapter's job is narrow: turn one source file into DelinquentRecords with
the source's own values preserved. It does not fetch (collect.py), does not
match (match.py) and does not decide whether the numbers are plausible
(validate.py).

WHAT AN ADAPTER MAY NOT DO: infer delinquency. A record is marked DELINQUENT
only when the SOURCE says so — a delinquent-roll file whose every row is by
definition delinquent (declared in the county config as
`rows_are_delinquent: true`, which is a claim about the file that the
registry's evidence has to support), or an explicit per-row indicator column.
An unpaid balance is NOT that claim: a bill can be unpaid and not yet
delinquent, split into instalments under Tax Code 31.031, deferred under
33.06, or under protest. A row that cannot be established as delinquent
becomes STATUS_UNKNOWN and never reaches a parcel as debt.

There is deliberately no adapter that guesses its way through an unknown
site. A county whose shape is not one of these gets a config, or a records
request, or an honest BLOCKED.
"""
from __future__ import annotations
import csv, io, json, os, re
from datetime import date
from decimal import Decimal

import normalize as N
import schema as S

PARSER_VERSION = "1"


def parser_name(kind: str, county: str) -> str:
    return f"tx_{county.lower().replace(' ', '_')}_{kind}_v{PARSER_VERSION}"


# Column aliases seen on real Texas rolls, lowercase and stripped of
# separators. A county config's explicit field map always wins; this is only
# the fallback for a file whose header is already one of the common shapes.
ALIASES = {
    "account": ("account", "accountno", "accountnumber", "acct", "acctno", "taxaccount", "propertyid",
                "propid", "parcelid", "parcelnumber", "geoid", "geonumber", "rnumber", "pid", "quickrefid"),
    "property_id": ("propertyid", "propid", "geoid", "geonumber", "altid", "alternateid"),
    "tax_year": ("taxyear", "year", "levyyear", "ty"),
    "taxing_unit": ("taxingunit", "jurisdiction", "entity", "entityname", "taxunit", "unit", "jurisdictionname"),
    "base_tax": ("basetax", "basetaxdue", "taxdue", "basedue", "levy", "taxamount", "originaltax"),
    "original_levy": ("originallevy", "baselevy", "levyamount", "originalbill", "taxlevied"),
    "base_tax_paid": ("basetaxpaid", "taxpaid", "basepaid", "amountpaid", "paid"),
    "penalty": ("penalty", "penaltydue", "pen"),
    "interest": ("interest", "interestdue", "int"),
    "penalty_interest": ("penaltyinterest", "pandi", "pi", "penaltyandinterest", "penint"),
    "attorney_fee": ("attorneyfee", "attyfee", "attorneyfees", "collectionfee", "atty"),
    "other_fee": ("otherfee", "fees", "othercharges", "costs"),
    "total_due": ("totaldue", "total", "amountdue", "balancedue", "balance", "totalamountdue", "grandtotal"),
    "delinquent_flag": ("delinquent", "delinquentflag", "isdelinquent", "delinqind", "status", "delinquentindicator"),
    "deferred_flag": ("deferred", "deferral", "deferredflag", "taxdeferral"),
    "due_date": ("duedate", "datedue", "delinquencydate", "delinqdate"),
    "delinquency_date": ("delinquencydate", "delinqdate", "datedelinquent"),
    "installment_flag": ("installmentflag", "installment", "paymentagreement", "splitpmtflag"),
    "property_type": ("propertytypecode", "sptbcode", "statecode", "propertytype", "proptype"),
    "suit_flag": ("suit", "taxsuit", "lawsuit", "suitflag", "litigation", "causeno", "causenumber"),
    "owner": ("owner", "ownername", "name", "ownername1", "taxpayer", "taxpayername"),
    "mailing": ("mailingaddress", "mailaddress", "address", "owneraddress", "mailingaddr"),
    "situs": ("situs", "situsaddress", "propertyaddress", "locationaddress", "siteaddress"),
    "legal": ("legal", "legaldescription", "legaldesc", "description", "propertydescription"),
}
_TRUEISH = {"y", "yes", "t", "true", "1", "d", "delinquent", "del", "x"}

# The fields that hold money. Only these may be mapped to a LIST of columns.
#
# A COUNTY THAT PUBLISHES ONE AMOUNT IN DOCUMENTED PARTS. True Automation's
# collection exports write a bill's tax as M&O and I&S in separate columns —
# the statutory split of a single unit's rate under Tax Code 26.04, not two
# taxing units — so a unit's base still owed is base_mno_due + base_ins_due.
# Writing `base_tax: [base_mno_due, base_ins_due]` in a county's field map
# says so explicitly; the alternative is reading one half and under-reporting
# every balance in the county by whatever share is debt service.
#
# This is arithmetic the COUNTY defines, and it is confined to money on
# purpose: summing two identifier or flag columns would be meaningless, and
# allowing it anywhere would be the beginning of an expression language.
MONEY_FIELDS = ("base_tax", "base_tax_paid", "penalty", "interest", "penalty_interest",
                "attorney_fee", "other_fee", "total_due", "original_levy")

# How a county's file says "this account is delinquent". Each is a NAMED rule
# whose justification lives in the registry's evidence for that county — there
# is deliberately no expression language here, because an arbitrary expression
# is an arbitrary claim about somebody's debt.
#   rows_are_delinquent        the file IS the delinquent roll (the county says so)
#   flag_column                an explicit per-row delinquent indicator
#   past_due_date_with_balance the county documents that a DUE-DATE in the past
#                              plus a remaining balance is delinquency. Dallas
#                              states exactly this of its TRW file: "The
#                              DUE-DATE of the account will be a prior date if
#                              the account is delinquent."
#   positive_delinquent_total  the source publishes a column that IS the
#                              delinquent amount (Travis names it "Delinquent
#                              Total" and its layout defines it as "Total
#                              Delinquent for all jurisdictions for all years"),
#                              so a positive value there is the county's own
#                              assertion — distinct from an unpaid balance,
#                              which the same file reports separately as
#                              "Current Year Total".
#   prior_year_with_balance    the file is a combined roll whose CURRENT-YEAR
#                              section the county does not call delinquent and
#                              whose PRIOR-YEAR section it does. Cameron
#                              publishes exactly this and titles it "Tax
#                              Current Year and Prior Year Delinquent": every
#                              pre-current year in its file carries a balance
#                              on 100% of rows, while the current year is the
#                              whole roll, 91% of it paid. So a row is
#                              delinquent only when its tax year is strictly
#                              older than the config's declared
#                              `current_tax_year` AND something is still owed.
#                              A current-year row stays UNKNOWN even when it
#                              owes money, because the county has not called
#                              that year delinquent and this layer does not
#                              call it for them.
DELINQUENT_RULES = ("rows_are_delinquent", "flag_column", "past_due_date_with_balance",
                    "positive_delinquent_total", "prior_year_with_balance")


# The date spellings _ymd understands. A format outside this set fell through
# to the YYYYMMDD branch and nulled EVERY date in the file — and because
# past_due_date_with_balance needs a date, the run then established nothing
# delinquent and looked like a county with no delinquency rather than a typo.
# Tarrant's config said "MM/DD/YYYY", which is what its layout document calls
# the format and the obvious thing to write.
# MMDDYY is a six-digit spelling with a two-digit year. Williamson's export
# writes its deferral start, last-payment and lien dates as "01/01/18", and a
# config that declared MMDDYYYY for it would null every one of them — which,
# because a deferral is read from that date being SET, would turn 12,603
# deferred accounts into ordinary delinquencies without an error anywhere.
DATE_FORMATS = {"YYYYMMDD", "MMDDYYYY", "MMDDYY"}
DATE_ALIASES = {"MM/DD/YYYY": "MMDDYYYY", "MM-DD-YYYY": "MMDDYYYY",
                "YYYY-MM-DD": "YYYYMMDD", "YYYY/MM/DD": "YYYYMMDD"}


def date_format(cfg: dict) -> str:
    raw = str(cfg.get("date_format", "YYYYMMDD")).strip().upper()
    return DATE_ALIASES.get(raw, raw)


def check_config(cfg: dict) -> None:
    """Refuse a county config that cannot mean what it says. Raises ValueError.

    This list existed but nothing enforced it, so a mistyped rule name fell
    through every branch and produced a run with zero delinquent records and
    no error — the quietest possible way to publish nothing while looking
    like it worked.
    """
    fmt = date_format(cfg)
    if fmt not in DATE_FORMATS:
        raise ValueError(f"date_format {cfg.get('date_format')!r} is not one of "
                         f"{sorted(DATE_FORMATS)} (or an accepted punctuated spelling). "
                         f"An unknown format nulls every date in the file silently.")
    rule = cfg.get("delinquent_rule")
    if rule is not None and rule not in DELINQUENT_RULES:
        raise ValueError(f"delinquent_rule {rule!r} is not one of {DELINQUENT_RULES}. "
                         f"A rule this parser does not implement would silently "
                         f"establish nothing.")
    # A config with NO rule is legitimate and stays legitimate: it parses a
    # file whose semantics nobody has established, and every row comes out
    # UNKNOWN. Requiring a rule here would push a researcher to assert one they
    # do not have, which is the opposite of what this layer is for.
    for field, col in (cfg.get("fields") or {}).items():
        if not isinstance(col, (list, tuple)):
            continue
        if field not in MONEY_FIELDS:
            raise ValueError(f"{field!r} is mapped to a list of columns, but only money "
                             f"fields may be ({sorted(MONEY_FIELDS)}). Adding up an "
                             f"identifier or a flag is not arithmetic the county defined.")
        if not col or not all(isinstance(c, str) and c.strip() for c in col):
            raise ValueError(f"{field!r} maps to {col!r}; a component list must be "
                             f"non-empty column names")
    und = cfg.get("undetermined_when")
    if und is not None:
        if not isinstance(und, dict) or not und.get("field") or not und.get("values"):
            raise ValueError("undetermined_when needs `field` and `values`")
        if und["field"] not in (cfg.get("fields") or {}):
            raise ValueError(f"undetermined_when names {und['field']!r}, which this "
                             f"config does not map to a column")
        if not str(und.get("because") or "").strip():
            raise ValueError("undetermined_when needs `because` — the COUNTY'S OWN "
                             "words about what the sentinel means. Suppressing a "
                             "delinquency claim is a decision, and a decision with no "
                             "citation is indistinguishable from a bug")
    for key in ("undetermined_when", "exclude_when"):
        rule = cfg.get(key)
        if rule is None:
            continue
        if not isinstance(rule, dict) or not rule.get("field") or not rule.get("values"):
            raise ValueError(f"{key} needs `field` and `values`")
        if rule["field"] not in (cfg.get("fields") or {}):
            raise ValueError(f"{key} names {rule['field']!r}, which this config "
                             f"does not map to a column")
        if not str(rule.get("because") or "").strip():
            raise ValueError(f"{key} needs `because` — the COUNTY'S OWN words. "
                             f"Dropping or muting rows is a decision, and a decision "
                             f"with no citation is indistinguishable from a bug")


# A sentinel date meaning "none". Collin's layout states it outright: "NOTE:
# 1/1/9999 indicates a blank or NULL date." Read as a real date it is a
# delinquency date eight thousand years in the future.
_NULL_DATES = {"9999-01-01", "1900-01-01", "0001-01-01"}


def _ymd(value, fmt: str = "YYYYMMDD"):
    """A date as ISO, or None. Anything not matching the declared format is
    None, never a guess — and the counties' own null sentinels are None too."""
    s = re.sub(r"[^0-9]", "", str(value or ""))
    if fmt == "MMDDYY":
        if len(s) != 6:
            return None
        m, d, yy = s[:2], s[2:4], s[4:]
        # The century pivot: a year up to next year is this century, anything
        # later is last century. A deferral granted in 1998 is "98"; a payment
        # made this June is "26". Nothing a county writes today is in 2098.
        pivot = date.today().year % 100 + 1
        y = f"{2000 + int(yy)}" if int(yy) <= pivot else f"{1900 + int(yy)}"
    elif len(s) != 8:
        return None
    elif fmt == "MMDDYYYY":
        m, d, y = s[:2], s[2:4], s[4:]
    else:
        y, m, d = s[:4], s[4:6], s[6:]
    if not ("1900" <= y <= "2999" and "01" <= m <= "12" and "01" <= d <= "31"):
        return None
    iso = f"{y}-{m}-{d}"
    return None if iso in _NULL_DATES else iso


def fixed_width_dicts(line: str, cfg: dict, lineno) -> list:
    """One fixed-width LINE as one or more row dicts.

    A flat line is one row. A line carrying a REPEATING BLOCK becomes ONE ROW
    PER POPULATED BLOCK.

    Cameron's file (the "EZ-TAX 3.6" vendor layout, shared with other Texas
    collectors) writes one 3,082-byte record per ACCOUNT AND TAX YEAR, and
    inside it twenty fixed 118-byte taxing-unit blocks starting at offset 722
    — entity code, base tax due, base tax paid, penalty/interest balance,
    attorney-fee balance and five additional-amount balances. Six blocks is
    the commonest row; eleven is the most seen.

    Expanding those into separate records rather than summing them into one
    is what the brief means by preserving taxing-unit detail: a parcel owing
    the school district and the drainage district separately keeps both, and
    `DelinquentRecord.dedupe_key` — which already includes the taxing unit —
    can tell them apart. It is also what prevents double counting, because
    this file publishes NO account-level total to add on top of the blocks;
    the account's balance simply IS the sum of its unit rows, computed once
    by the parcel fold.

    The row's traceability stays exact: `__line__` carries "<line>.<block>",
    so a disputed figure resolves to one byte range and not merely to a line.
    """
    spec = cfg.get("columns") or {}
    base = {k: line[v[0]:v[0] + v[1]].strip() for k, v in spec.items()}
    rb = cfg.get("repeat_block")
    if not rb:
        base["__line__"] = str(lineno)
        return [base]
    start, stride = int(rb["start"]), int(rb["stride"])
    count, bspec = int(rb["count"]), dict(rb["fields"])
    # The block is present only if its ANCHOR field is non-blank. Declared per
    # county (`anchor`, defaulting to the first field) because "all-blank
    # means absent" is not safe on a block whose amounts are zero-filled.
    anchor = rb.get("anchor") or next(iter(bspec))
    out = []
    for b in range(count):
        o = start + b * stride
        cells = {k: line[o + v[0]:o + v[0] + v[1]].strip() for k, v in bspec.items()}
        if not cells.get(anchor):
            continue
        row = dict(base, **cells)
        row["__line__"] = f"{lineno}.{b + 1}"
        out.append(row)
    if not out:
        # An account/year record with no populated unit block still has to be
        # SEEN — counted, and rejected or left UNKNOWN by the ordinary rules —
        # rather than vanishing between the line count and the record count.
        base["__line__"] = str(lineno)
        out.append(base)
    return out


def _key(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").lower())


def guess_map(header: list) -> dict:
    """Map a header row onto our field names by alias. Only ever a fallback —
    a county config's explicit map is authoritative, because two columns can
    both look like 'total' and only the county's own documentation says which
    is the one that is owed."""
    keys = {_key(h): h for h in header}
    out = {}
    for field, names in ALIASES.items():
        for n in names:
            if n in keys:
                out[field] = keys[n]
                break
    return out


def _flag(value, true_values=None) -> bool | None:
    """Whether a source's flag cell is set.

    `true_values` is REQUIRED wherever a county uses codes of its own. Dallas
    writes its SUIT column as 'A', 'J' or 'L' — none of which is truthy to any
    general rule — so without the county's own value set every one of its
    237,400 tax-suit rows read as "no suit", which is the most consequential
    kind of silent miss this pipeline can produce: a parcel in litigation
    presented as merely behind.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() in ("n/a", "na", "none", "-"):
        return None
    if true_values is not None:
        return s.upper() in {str(v).upper() for v in true_values}
    return s.lower() in _TRUEISH or ("delinq" in s.lower())


def load_units(county: str, root: str | None = None) -> dict:
    """A county's taxing-unit code map, where its own documentation publishes
    one. {} otherwise — a bare code is honest; an invented name is not."""
    import os
    root = root or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(root, "data", "tax_delinquency", "units", f"{county}.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh).get("units") or {}


def _unit_name(code, units: dict, default):
    c = str(code or "").strip()
    if not c:
        return default
    u = units.get(c)
    return u["name"] if u else c            # the bare code, never an invented name


def _unit_type(code, units: dict, default: str) -> str:
    u = units.get(str(code or "").strip())
    return u["type"] if u else default


def rows_to_records(rows, cfg: dict, *, county: str, county_fips: str, source: dict,
                    this_year: int | None = None) -> tuple:
    """Normalised records from an iterable of dict rows. Returns (records, rejects).

    A REJECT IS NOT A SILENT DROP. Every row that cannot become a record comes
    back with the reason, and validate.py refuses to publish a run whose
    reject rate crosses a threshold — a parser reading the wrong column
    produces rejects by the thousand, and that must stop the run, not thin it.
    """
    check_config(cfg)
    exc = cfg.get("exclude_when") or {}
    this_year = this_year or date.today().year
    fmap = dict(cfg.get("fields") or {})
    rows_are_delinquent = bool(cfg.get("rows_are_delinquent"))
    unit_default = cfg.get("taxing_unit_name")
    unit_type = cfg.get("taxing_unit_type", "unknown")
    units = load_units(county) if cfg.get("unit_code_map") else {}
    flagv = cfg.get("flag_values") or {}
    # Fields where ANY non-empty value sets the flag — a judgment date, a
    # bankruptcy number. Declared per county so a date column is never treated
    # as truthy by accident.
    nonempty = set(cfg.get("flag_nonempty") or ())
    dfmt = date_format(cfg)
    # A documented slice of the source account used as the MATCH key. Travis
    # writes a 14-digit account that is "0" + a 9-digit property id + a 4-digit
    # sequence; ACRE's Travis apn is that 9-digit id. The slice is declared per
    # county from its own layout, never inferred, and source_account_number
    # still keeps the full 14 characters.
    aslice = cfg.get("account_slice")
    # Keep only accounts whose first character marks the property type we want.
    # Collin prefixes real property with R, personal with P and mineral with M;
    # P and M match zero ACRE parcels, which is the point — a business's
    # personal-property debt must never attach to a land parcel.
    prefixes = tuple(cfg.get("account_prefix_filter") or ())
    # The same exclusion where the county codes property class in its OWN
    # column instead of in the account number. Cameron's PROPERTY TYPE is R
    # real, P business personal, MH mobile home, M mineral and SPE special
    # inventory; only R may reach a land parcel. A mobile home is excluded
    # with the rest: it is taxed as personalty and its debt belongs to the
    # home, not to the tract it stands on.
    ptypes = {str(v).strip().upper() for v in (cfg.get("property_type_filter") or ())}
    parser = source.get("parser") or parser_name(cfg.get("adapter", "csv"), county)
    records, rejects, excluded = [], [], []

    for i, row in enumerate(rows):
        if not fmap:
            fmap = guess_map(list(row.keys()))
        # Where a line expanded into several rows (a repeating taxing-unit
        # block), the record's id is "<line>.<block>" and not the position in
        # this chunk — the point of the reference is that it resolves to a
        # byte range in the delivered file.
        rid = str(row.get("__line__", i))
        def g(f):
            col = fmap.get(f)
            if isinstance(col, (list, tuple)):
                # A component list is money and is read by `money_of`. Returning
                # one of the parts here would silently halve the amount.
                return None
            return row.get(col) if col else None

        def raw_parts(f):
            """The raw cells behind a money field: one, or the county's own
            documented components."""
            col = fmap.get(f)
            if col is None:
                return []
            if isinstance(col, (list, tuple)):
                return [row.get(c) for c in col]
            return [row.get(col)]

        # WHAT KIND OF PROPERTY THIS IS, ASKED BEFORE ANYTHING ELSE. Whether a
        # row is real property does not depend on whether its account column is
        # populated, and asking in the other order turned 236 of Taylor's
        # mineral and personal rows — which have no geo id because they are not
        # land — into "parse failures". A reject rate is a statement about the
        # parser; filling it with rows the config deliberately drops makes it
        # one about the county instead.
        if ptypes:
            pt = str(g("property_type") or "").strip().upper()
            if pt not in ptypes:
                excluded.append({"line": rid, "reason": f"property type {pt or '(blank)'!r} not in {sorted(ptypes)} — not real property"})
                continue
        acct_raw = g("account")
        if acct_raw is None or not str(acct_raw).strip():
            rejects.append({"line": rid, "reason": "no account number in the mapped column"})
            continue
        if prefixes and not str(acct_raw).strip().upper().startswith(prefixes):
            # EXCLUDED BY DESIGN, NOT REJECTED. Collin's delinquent roll is 70%
            # personal-property and mineral accounts, and dropping them is the
            # point of the filter. Counting them as parse failures made the
            # reject rate 70% and failed the county's QA on a working parser.
            excluded.append({"line": rid, "reason": f"account prefix not in {list(prefixes)} — not real property"})
            continue
        if exc:
            # A ROW THAT IS NOT THIS COUNTY'S PROPERTY. Tarrant collects for
            # slices of five neighbouring counties and stamps each such
            # receivable with an Overlap County Code (DC/EC/JC/PC/WC); 96,397
            # of its 13.8M records are other counties' parcels. Attaching them
            # to a Tarrant parcel would be a false match at scale, so they are
            # EXCLUDED BY DESIGN rather than rejected — the parser read them
            # correctly, they simply are not ours.
            val = str(g(exc["field"]) or "").strip()
            if val in {str(v) for v in exc["values"]}:
                excluded.append({"line": rid,
                                 "reason": f"{exc['field']}={val!r} — {exc.get('because') or 'excluded by config'}"})
                continue
        if N.looks_scientific(acct_raw):
            # Unrecoverable: the low-order digits are gone. The file has to be
            # re-read with the account column forced to text.
            rejects.append({"line": rid, "reason": f"account arrived as scientific notation ({acct_raw!r}) — re-read the file as text"})
            continue
        places = cfg.get("implied_decimals")
        money = (lambda v, field: N.parse_implied_decimal(v, places, field=field)) if places else N.parse_money

        def money_of(f):
            """One money field, summed over the county's documented components.

            None stays None: a field whose every component is absent is absent,
            not zero. A field with SOME components present totals the ones that
            are, because a blank I&S column on a unit with no debt service is a
            real zero and not a missing measurement."""
            vals = [money(v, field=f) for v in raw_parts(f)]
            got = [v for v in vals if v is not None]
            return sum(got, Decimal(0)) if got else None

        try:
            base = money_of("base_tax")
            pen = money_of("penalty")
            inter = money_of("interest")
            pi = money_of("penalty_interest")
            atty = money_of("attorney_fee")
            other = money_of("other_fee")
            total = money_of("total_due")
            paid = money_of("base_tax_paid")
            levy = money_of("original_levy")
        except N.MoneyParseError as e:
            rejects.append({"line": rid, "reason": str(e)})
            continue
        # A combined penalty-and-interest column stays in penalty_due with
        # interest left None rather than being split by a guess: the county
        # does not publish the split, so neither do we.
        if pi is not None and pen is None and inter is None:
            pen = pi
        # A source that publishes LEVY and PAID instead of a base BALANCE.
        # Cameron's layout names its per-entity columns "BASETAX DUE" and
        # "BASETAX PAID" while every other money column in the same block is
        # already headed BALANCE, so the base still owed is the subtraction
        # the layout itself sets up — arithmetic the county defines, not an
        # inference about anyone's standing. An overpayment stays negative
        # rather than being clamped to zero: a credit is a real fact about an
        # account and `parse_money` deliberately preserves it.
        if paid is not None:
            base = (base if base is not None else Decimal(0)) - paid
        # Some counties publish the parts and no total. Summing them is only
        # ever done when the config SAYS the file has no total column, because
        # adding a published total to the parts that make it up is exactly the
        # double count this layer exists to avoid.
        if total is None and cfg.get("total_from_parts"):
            parts = [v for v in (base, pen, inter, atty, other) if v is not None]
            total = sum(parts, Decimal(0)) if parts else None

        # A row carrying an account and NOTHING ELSE is a blank or trailer
        # line, not a debt. Without this a file's footer row becomes a parcel
        # marked DELINQUENT with no year and no amount — a claim that someone
        # owes taxes, made out of an empty line.
        if all(v is None for v in (base, pen, inter, pi, atty, other, total, paid, levy)) and not any(
                str(g(f) or "").strip() for f in ("tax_year", "taxing_unit", "delinquent_flag", "deferred_flag", "suit_flag")):
            rejects.append({"line": rid, "reason": "account present but every data column empty — a blank or trailer row"})
            continue

        year = N.parse_tax_year(g("tax_year"), this_year=this_year)
        delinquency_date = _ymd(g("delinquency_date"), dfmt)
        def _set(f):
            if f not in nonempty:
                return _flag(g(f), flagv.get(f.replace("_flag", "")))
            raw = str(g(f) or "").strip()
            if not raw:
                return False
            # A column whose "empty" is a sentinel date is empty, not set.
            return False if _ymd(raw, dfmt) is None and re.fullmatch(r"[\d/\-]{8,10}", raw) else True
        flag = _set("delinquent_flag")
        deferred = _set("deferred_flag")
        suit = _set("suit_flag")

        # A COUNTY'S OWN "WE CANNOT TELL YOU" SENTINEL, declared in config.
        #
        # Travis publishes a delinquent file whose 1st Year Delinquent is
        # "0000" or blank on 4,606 of 8,258 rows carrying $27.4M, and its own
        # layout says what that means: "A blank or 0 indicates either the
        # amount due is fees only (no taxes) or that the account was paid off
        # in the previous 24 hours." Fees-only is not delinquent tax, and paid
        # off is not delinquent at all — but the file does not say which of the
        # two a given row is, so neither reading is available to us.
        #
        # The rule below would otherwise call every one of those rows
        # DELINQUENT on the strength of a positive balance, which is the exact
        # inference this layer exists to refuse. A sentinel row is UNKNOWN: not
        # delinquent, and not cleared either.
        und = cfg.get("undetermined_when") or {}
        undetermined = False
        if und:
            raw = str(g(und["field"]) or "").strip()
            undetermined = raw in {str(v) for v in und["values"]}

        # THE ONE DECISION THAT MATTERS.
        established = False
        # ...and a second, much smaller one: whether the source says ENOUGH
        # about a non-delinquent row to characterise it at all. Only a rule
        # that has read the county's own split between delinquent and current
        # may set this; everything else leaves the row UNKNOWN.
        characterised = False
        if flag is True or (rows_are_delinquent and flag is not False):
            established = True
        elif cfg.get("delinquent_rule") == "positive_delinquent_total":
            established = total is not None and total > 0
        elif cfg.get("delinquent_rule") == "prior_year_with_balance":
            # Only the county's PRIOR-YEAR section is the county calling a
            # debt delinquent; its current-year section is the whole roll.
            cy = cfg.get("current_tax_year")
            if cy is None:
                raise ValueError("prior_year_with_balance needs `current_tax_year` — "
                                 "the boundary is the county's, not this parser's")
            owed = total if total is not None else base
            established = bool(year is not None and year < int(cy) and owed is not None and owed > 0)
            # The county publishes the current year in the same file and its
            # own summary separates the two (Cameron's DELDUE vs CURDUE), so a
            # current-year row is characterisable: owing, or settled.
            characterised = year is not None and not established
        elif cfg.get("delinquent_rule") == "past_due_date_with_balance":
            # Only where the COUNTY documents this reading of its own file.
            due = _ymd(g("due_date"), dfmt)
            owed = total if total is not None else base
            established = bool(due and due < str(date.today()) and owed is not None and owed > 0)
            if due:
                delinquency_date = due
        if undetermined:
            # Whatever the rule concluded, the county has told us it cannot be
            # concluded. UNKNOWN is the honest answer and the only safe one.
            established = characterised = False

        # WHAT THE SOURCE SUPPORTS ABOUT LITIGATION, which is not the same as
        # whether a suit exists. A county declares `suit_evidence: possible`
        # when its only signal is a cause number — Cameron writes one on
        # 14,709 rows, its JUDGEMENT DATE is empty on every row, and Travis's
        # layout warns a cause number "does not guarantee suit has been or
        # will be filed". POSSIBLE never becomes DELINQUENT_TAX_SUIT.
        level = str(cfg.get("suit_evidence", "confirmed")).lower()
        if suit is None:
            suit_evidence = S.SUIT_UNKNOWN
        elif not suit:
            suit_evidence = S.SUIT_NONE
        else:
            suit_evidence = S.SUIT_POSSIBLE if level == "possible" else S.SUIT_CONFIRMED
        confirmed_suit = suit_evidence == S.SUIT_CONFIRMED
        # The boolean stays the CONFIRMED-only answer: None where the source is
        # silent, False where it says no, True only where it actually confirms.
        suit_flag_out = None if suit is None else (confirmed_suit if suit else False)

        if deferred:
            status = S.STATUS_DEFERRED             # a deferral is not ordinary delinquency
        elif established:
            status = S.STATUS_SUIT if confirmed_suit else S.STATUS_DELINQUENT
        elif characterised:
            # The source CAN speak about this row, it just does not call it
            # delinquent. Saying so beats collapsing it to UNKNOWN, and saying
            # so is not the same as saying it is owed delinquently: see
            # schema.REACHES_PARCEL — neither of these becomes a parcel claim.
            owed = total if total is not None else base
            status = S.STATUS_CURRENT_BALANCE if (owed is not None and owed > 0) else S.STATUS_PAID
        else:
            status = S.STATUS_UNKNOWN              # unpaid is not the same as delinquent

        records.append(S.DelinquentRecord(
            county=county, county_fips=county_fips,
            source_account_number=str(acct_raw).strip(),
            normalized_account_number=N.normalize_account(
                str(acct_raw).strip()[aslice[0]:aslice[0] + aslice[1]] if aslice else acct_raw, county),
            source_property_id=(str(g("property_id")).strip() if g("property_id") else None),
            tax_year=year,
            taxing_unit_name=_unit_name(g("taxing_unit"), units, unit_default),
            taxing_unit_type=_unit_type(g("taxing_unit"), units, unit_type),
            bill_id=(str(row.get(cfg.get("bill_id_field"))).strip() if cfg.get("bill_id_field") and row.get(cfg["bill_id_field"]) else None),
            owner_name=N.normalize_text(g("owner")),
            owner_mailing_address=N.normalize_text(g("mailing")),
            situs_address=N.normalize_text(g("situs")),
            legal_description=N.normalize_text(g("legal")),
            original_levy=levy,
            base_tax_due=base, penalty_due=pen, interest_due=inter,
            attorney_fee_due=atty, other_fee_due=other, total_due=total,
            delinquent_status=status, delinquency_date=delinquency_date,
            deferred_status=deferred, tax_suit_status=suit_flag_out,
            tax_suit_evidence=suit_evidence,
            installment_status=_set("installment_flag"),
            source_name=source.get("source_name"), source_url=source.get("source_url"),
            source_file=source.get("path"), source_record_id=str(i),
            source_date=source.get("source_date"), retrieved_at=source.get("retrieved_at"),
            parser=parser,
            source_confidence=source.get("source_confidence", S.CONF_UNKNOWN),
            raw_record_reference=f"{source.get('path')}#{rid}" if source.get("path") else None,
        ))
    return records, rejects, excluded


# ------------------------------------------------------------------ adapters

def from_csv(path: str, cfg: dict, **kw) -> tuple:
    """Delimited text. EVERY CELL IS READ AS A STRING — csv does that natively,
    and it is why a CSV route is preferred over a spreadsheet one: nothing can
    turn an account number into a float on the way in."""
    enc = cfg.get("encoding", "utf-8-sig")
    delim = cfg.get("delimiter", ",")
    with open(path, encoding=enc, errors="replace", newline="") as fh:
        head = fh.read(4096)
        if head.lstrip()[:64].lower().startswith(("<!doctype html", "<html")):
            raise ValueError("this file is HTML, not delimited text")
        fh.seek(0)
        rows = list(csv.DictReader(fh, delimiter=delim))
    return rows_to_records(rows, cfg, source=dict(kw.pop("source", {}), path=path), **kw)


def from_fixed_width(path: str, cfg: dict, **kw) -> tuple:
    """Fixed-width text, from `columns: {name: [start, length]}` (0-based).
    Leading zeroes survive because nothing is ever converted to a number."""
    spec = cfg.get("columns") or {}
    if not spec:
        raise ValueError("a fixed-width source needs a `columns` map of name -> [start, length]")
    rows = []
    with open(path, encoding=cfg.get("encoding", "utf-8"), errors="replace") as fh:
        for n, line in enumerate(fh):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            rows.extend(fixed_width_dicts(line, cfg, n))
    return rows_to_records(rows, cfg, source=dict(kw.pop("source", {}), path=path), **kw)


def from_excel(path: str, cfg: dict, **kw) -> tuple:
    """A workbook, with EVERY CELL FORCED TO TEXT.

    openpyxl in read_only mode still hands back what the sheet stored, and a
    long account number stored as a number is already 1.23E+10 in the file —
    that row is rejected upstream rather than repaired, because the digits are
    genuinely gone and no amount of formatting recovers them."""
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ValueError("openpyxl is not installed; convert the workbook to CSV or add the optional dependency") from None
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[cfg["sheet"]] if cfg.get("sheet") else wb[wb.sheetnames[0]]
    it = ws.iter_rows(values_only=True)
    header = [str(c) if c is not None else "" for c in next(it, [])]
    skip = int(cfg.get("skip_rows", 0))
    for _ in range(skip):
        next(it, None)
    rows = [dict(zip(header, ["" if c is None else str(c) for c in r])) for r in it if any(c is not None for c in r)]
    wb.close()
    return rows_to_records(rows, cfg, source=dict(kw.pop("source", {}), path=path), **kw)


def from_json(path: str, cfg: dict, **kw) -> tuple:
    """A JSON API response. `records_path` is a dotted path to the list."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    node = doc
    for part in (cfg.get("records_path") or "").split("."):
        if part:
            node = node.get(part) if isinstance(node, dict) else None
    rows = node if isinstance(node, list) else (doc if isinstance(doc, list) else [])
    rows = [r if isinstance(r, dict) else {} for r in rows]
    return rows_to_records(rows, cfg, source=dict(kw.pop("source", {}), path=path), **kw)


def from_arcgis(path: str, cfg: dict, **kw) -> tuple:
    """An ArcGIS query response — `features[].attributes` is the row."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    rows = [(f.get("attributes") or {}) for f in (doc.get("features") or [])]
    return rows_to_records(rows, cfg, source=dict(kw.pop("source", {}), path=path), **kw)


def from_html_table(path: str, cfg: dict, **kw) -> tuple:
    """One <table> from a government page — the table INDEX must be given in
    the config (`table_index`), never guessed, because a page's first table is
    as often the navigation as the data."""
    from html.parser import HTMLParser

    class T(HTMLParser):
        def __init__(self):
            super().__init__(); self.tables, self.cur, self.row, self.cell, self.inc = [], None, None, None, False
        def handle_starttag(self, tag, attrs):
            if tag == "table": self.cur = []
            elif tag == "tr" and self.cur is not None: self.row = []
            elif tag in ("td", "th") and self.row is not None: self.cell, self.inc = [], True
        def handle_endtag(self, tag):
            if tag == "table" and self.cur is not None: self.tables.append(self.cur); self.cur = None
            elif tag == "tr" and self.row is not None and self.cur is not None: self.cur.append(self.row); self.row = None
            elif tag in ("td", "th") and self.cell is not None and self.row is not None:
                self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip()); self.cell, self.inc = None, False
        def handle_data(self, d):
            if self.inc and self.cell is not None: self.cell.append(d)

    with open(path, encoding=cfg.get("encoding", "utf-8"), errors="replace") as fh:
        p = T(); p.feed(fh.read())
    idx = cfg.get("table_index")
    if idx is None:
        raise ValueError("an HTML source needs an explicit `table_index` — the first table on a page is usually navigation")
    tbl = p.tables[int(idx)]
    header, body = tbl[0], tbl[1 + int(cfg.get("skip_rows", 0)):]
    rows = [dict(zip(header, r)) for r in body if len(r) >= len(header) // 2]
    return rows_to_records(rows, cfg, source=dict(kw.pop("source", {}), path=path), **kw)


ADAPTERS = {"csv": from_csv, "fixed_width": from_fixed_width, "excel": from_excel,
            "json": from_json, "arcgis": from_arcgis, "html_table": from_html_table}


def parse(path: str, cfg: dict, **kw) -> tuple:
    kind = cfg.get("adapter", "csv")
    if kind not in ADAPTERS:
        raise ValueError(f"no adapter named {kind!r}; have {sorted(ADAPTERS)}")
    return ADAPTERS[kind](path, cfg, **kw)
