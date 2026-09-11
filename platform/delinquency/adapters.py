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
DELINQUENT_RULES = ("rows_are_delinquent", "flag_column", "past_due_date_with_balance",
                    "positive_delinquent_total")


# A sentinel date meaning "none". Collin's layout states it outright: "NOTE:
# 1/1/9999 indicates a blank or NULL date." Read as a real date it is a
# delinquency date eight thousand years in the future.
_NULL_DATES = {"9999-01-01", "1900-01-01", "0001-01-01"}


def _ymd(value, fmt: str = "YYYYMMDD"):
    """A date as ISO, or None. Anything not matching the declared format is
    None, never a guess — and the counties' own null sentinels are None too."""
    s = re.sub(r"[^0-9]", "", str(value or ""))
    if len(s) != 8:
        return None
    if fmt == "MMDDYYYY":
        m, d, y = s[:2], s[2:4], s[4:]
    else:
        y, m, d = s[:4], s[4:6], s[6:]
    if not ("1900" <= y <= "2999" and "01" <= m <= "12" and "01" <= d <= "31"):
        return None
    iso = f"{y}-{m}-{d}"
    return None if iso in _NULL_DATES else iso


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
    dfmt = cfg.get("date_format", "YYYYMMDD")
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
    parser = source.get("parser") or parser_name(cfg.get("adapter", "csv"), county)
    records, rejects, excluded = [], [], []

    for i, row in enumerate(rows):
        if not fmap:
            fmap = guess_map(list(row.keys()))
        def g(f):
            col = fmap.get(f)
            return row.get(col) if col else None

        acct_raw = g("account")
        if acct_raw is None or not str(acct_raw).strip():
            rejects.append({"line": i, "reason": "no account number in the mapped column"})
            continue
        if prefixes and not str(acct_raw).strip().upper().startswith(prefixes):
            # EXCLUDED BY DESIGN, NOT REJECTED. Collin's delinquent roll is 70%
            # personal-property and mineral accounts, and dropping them is the
            # point of the filter. Counting them as parse failures made the
            # reject rate 70% and failed the county's QA on a working parser.
            excluded.append({"line": i, "reason": f"account prefix not in {list(prefixes)} — not real property"})
            continue
        if N.looks_scientific(acct_raw):
            # Unrecoverable: the low-order digits are gone. The file has to be
            # re-read with the account column forced to text.
            rejects.append({"line": i, "reason": f"account arrived as scientific notation ({acct_raw!r}) — re-read the file as text"})
            continue
        places = cfg.get("implied_decimals")
        money = (lambda v, field: N.parse_implied_decimal(v, places, field=field)) if places else N.parse_money
        try:
            base = money(g("base_tax"), field="base_tax")
            pen = money(g("penalty"), field="penalty")
            inter = money(g("interest"), field="interest")
            pi = money(g("penalty_interest"), field="penalty_interest")
            atty = money(g("attorney_fee"), field="attorney_fee")
            other = money(g("other_fee"), field="other_fee")
            total = money(g("total_due"), field="total_due")
        except N.MoneyParseError as e:
            rejects.append({"line": i, "reason": str(e)})
            continue
        # A combined penalty-and-interest column stays in penalty_due with
        # interest left None rather than being split by a guess: the county
        # does not publish the split, so neither do we.
        if pi is not None and pen is None and inter is None:
            pen = pi

        # A row carrying an account and NOTHING ELSE is a blank or trailer
        # line, not a debt. Without this a file's footer row becomes a parcel
        # marked DELINQUENT with no year and no amount — a claim that someone
        # owes taxes, made out of an empty line.
        if all(v is None for v in (base, pen, inter, pi, atty, other, total)) and not any(
                str(g(f) or "").strip() for f in ("tax_year", "taxing_unit", "delinquent_flag", "deferred_flag", "suit_flag")):
            rejects.append({"line": i, "reason": "account present but every data column empty — a blank or trailer row"})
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

        # THE ONE DECISION THAT MATTERS.
        established = False
        if flag is True or (rows_are_delinquent and flag is not False):
            established = True
        elif cfg.get("delinquent_rule") == "positive_delinquent_total":
            established = total is not None and total > 0
        elif cfg.get("delinquent_rule") == "past_due_date_with_balance":
            # Only where the COUNTY documents this reading of its own file.
            due = _ymd(g("due_date"), dfmt)
            owed = total if total is not None else base
            established = bool(due and due < str(date.today()) and owed is not None and owed > 0)
            if due:
                delinquency_date = due
        if deferred:
            status = S.STATUS_DEFERRED             # a deferral is not ordinary delinquency
        elif established:
            status = S.STATUS_SUIT if suit else S.STATUS_DELINQUENT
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
            base_tax_due=base, penalty_due=pen, interest_due=inter,
            attorney_fee_due=atty, other_fee_due=other, total_due=total,
            delinquent_status=status, delinquency_date=delinquency_date,
            deferred_status=deferred, tax_suit_status=suit,
            installment_status=_set("installment_flag"),
            source_name=source.get("source_name"), source_url=source.get("source_url"),
            source_file=source.get("path"), source_record_id=str(i),
            source_date=source.get("source_date"), retrieved_at=source.get("retrieved_at"),
            parser=parser,
            source_confidence=source.get("source_confidence", S.CONF_UNKNOWN),
            raw_record_reference=f"{source.get('path')}#{i}" if source.get("path") else None,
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
        for line in fh:
            if not line.strip():
                continue
            rows.append({k: line[v[0]:v[0] + v[1]].strip() for k, v in spec.items()})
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
