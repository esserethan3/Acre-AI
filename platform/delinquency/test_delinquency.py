#!/usr/bin/env python3
"""
The tax-delinquency suite.

    python3 platform/delinquency/test_delinquency.py

Every fixture is BUILT HERE, from the published layouts, never downloaded. A
suite that depends on a county's website fails when the county reorganises,
and a fixture cut from a real roll would put real owners' names in git.
"""
from __future__ import annotations
import json, os, sys, tempfile
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import adapters as A          # noqa: E402
import collect as C           # noqa: E402
import match as M             # noqa: E402
import normalize as N         # noqa: E402
import registry as R          # noqa: E402
import requests_gen as RQ     # noqa: E402
import csv as _csv               # noqa: E402
import tempfile as _tempfile     # noqa: E402

# Every directory tempfile.mkdtemp makes in this process is removed when it
# ends: the suite makes dozens per run and each was left in /tmp, and a
# session that runs the suites often filled the disk with them.
import atexit as _atexit, shutil as _shutil, tempfile as _tempfile_tracked   # noqa: E402
_TMP_DIRS: list = []
_mkdtemp_untracked = _tempfile_tracked.mkdtemp


def _mkdtemp_tracked(*a, **k):
    d = _mkdtemp_untracked(*a, **k)
    _TMP_DIRS.append(d)
    return d


_tempfile_tracked.mkdtemp = _mkdtemp_tracked
_atexit.register(lambda: [_shutil.rmtree(d, ignore_errors=True) for d in _TMP_DIRS])

_TMP = _tempfile.mkdtemp(prefix="acre-delinq-test-")


def _fee_of(path, county):
    with open(path, encoding="utf-8", newline="") as fh:
        for row in _csv.DictReader(fh):
            if row.get("county") == county:
                return row.get("fee_estimate", "")
    return None


import schema as S            # noqa: E402
import stream as ST           # noqa: E402
import validate as V          # noqa: E402

FAILED = 0


def check(cond, label):
    global FAILED
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}")
    if not cond:
        FAILED += 1


def section(t):
    print(f"\n{t}")


def note(t):
    """Visible, not a failure. For a property that cannot be MEASURED here —
    never for one that can be measured and came out wrong."""
    print(f"  [note] {t}")


# ------------------------------------------------------------------- money
section("money, at the precision a tax bill is owed in")
check(N.parse_money("$1,234.56") == Decimal("1234.56"), "a formatted dollar amount")
check(N.parse_money("(123.00)") == Decimal("-123.00") and N.parse_money("123.00-") == Decimal("-123.00"),
      "accounting negatives are CREDITS and are preserved, not clamped at zero")
check(N.parse_money("") is None and N.parse_money("N/A") is None and N.parse_money(None) is None,
      "an empty cell is None, which is not the same as $0.00 — zero reads as a paid account")
try:
    N.parse_money("about four hundred")
    ok = False
except N.MoneyParseError:
    ok = True
check(ok, "a cell that is neither empty nor a number RAISES rather than silently becoming zero")
check(N.parse_money(0.1) + N.parse_money(0.2) == Decimal("0.3"),
      "floats from a spreadsheet reader route through str() so 0.1+0.2 is 0.3, not 0.30000000000000004")
check(N.parse_implied_decimal("00000002003") == Decimal("20.03"),
      "Dallas's LEVY 00000002003 is $20.03 — read as a plain number it is a hundredfold overstatement")
check(N.parse_implied_decimal("$1,234.56") == Decimal("1234.56"),
      "...and a formatted cell in an implied-decimal column falls back rather than mis-scaling")

# -------------------------------------------------------------------- year
section("tax years")
check(N.parse_tax_year("2022 County M&O", this_year=2026) == 2022, "a year inside a longer label")
check(N.parse_tax_year("22", this_year=2026) is None,
      "a two-digit year is REFUSED — '22' is 1922 as readily as 2022 and nothing in the cell settles it")
check(N.parse_tax_year(2030, this_year=2026) is None, "a year beyond next year is not a tax year")
check(N.parse_tax_year(1974, this_year=2026) == 1974,
      "1974 IS a tax year — Dallas's cumulative roll carries live receivables that old")

# ----------------------------------------------------------------- account
section("account numbers")
check(N.normalize_account("04007-002-1920", "Bexar") == "040070021920", "Bexar's dashes are cosmetic")
check(N.normalize_account("04007-002-1920", "Kerr") == "04007-002-1920",
      "a county whose rule has NOT been read off its own file keeps its separators — stripping them could merge '12-345' with '123-45'")
check(N.looks_scientific("1.23E+10") and not N.looks_scientific("040070021920"),
      "an account that arrived as scientific notation is detectable")

# ------------------------------------------------------------------ schema
section("the wall between a record and a parcel")
rec = S.DelinquentRecord(county="Dallas", county_fips="48113", source_account_number="X1",
                         tax_year=2022, taxing_unit_name="DALLAS COUNTY", taxing_unit_type="county",
                         total_due=Decimal("100"), delinquent_status=S.STATUS_DELINQUENT,
                         owner_name="A PERSON", situs_address="1 MAIN ST",
                         legal_description="LOT 1 BLK 2", owner_mailing_address="PO BOX 1")
check(S.carries_pii(rec) == S.PII_FIELDS, "a raw record MAY carry owner identity — the matcher needs it")
check(S.carries_pii(S.summarise("p", "Dallas", "48113", [rec])) == set(),
      "a parcel summary CANNOT carry it: the type has no slot, so it is absent rather than redacted")
check(S.carries_pii(S.redact(rec)) == set(), "redact() strips every PII field")
check(S.carries_pii(ST.detail(rec)) == set(),
      "a persisted detail row is redacted too — identity has done its job by match time")

suit = S.DelinquentRecord(county="Dallas", county_fips="48113", source_account_number="X1", tax_year=2023,
                          taxing_unit_name="DALLAS ISD", delinquent_status=S.STATUS_SUIT, tax_suit_status=True)
p = S.summarise("p", "Dallas", "48113", [rec, suit])
check(p.status == S.STATUS_SUIT,
      "a parcel's standing is the WORST of its records — one unit in suit is not hidden by five current ones")
check(p.delinquent_year_count == 2 and p.oldest_delinquent_year == 2022, "years counted across units")
check("CURRENT" not in S.STATUSES,
      "there is no CURRENT status a pipeline can reach: absence from a delinquent roll does not prove taxes are paid")

hi = S.DelinquentRecord(county="D", county_fips="1", source_account_number="a", match_confidence=S.MATCH_EXACT, source_confidence=S.CONF_HIGH)
lo = S.DelinquentRecord(county="D", county_fips="1", source_account_number="a", match_confidence=S.MATCH_MEDIUM, source_confidence=S.CONF_LOW)
q = S.summarise("p", "D", "1", [hi, lo])
check(q.match_confidence == S.MATCH_MEDIUM and q.confidence == S.CONF_LOW,
      "a summary is only as good as its WEAKEST record, not its best")

# ------------------------------------------------------------------ dedupe
section("duplicates")
a = S.DelinquentRecord(county="D", county_fips="1", source_account_number="A", normalized_account_number="A",
                       tax_year=2022, taxing_unit_name="COUNTY", total_due=Decimal("1"))
b = S.DelinquentRecord(county="D", county_fips="1", source_account_number="A", normalized_account_number="A",
                       tax_year=2023, taxing_unit_name="COUNTY", total_due=Decimal("1"))
c = S.DelinquentRecord(county="D", county_fips="1", source_account_number="A", normalized_account_number="A",
                       tax_year=2022, taxing_unit_name="ISD", total_due=Decimal("1"))
dup = S.DelinquentRecord(county="D", county_fips="1", source_account_number="A", normalized_account_number="A",
                         tax_year=2022, taxing_unit_name="COUNTY", total_due=Decimal("1"))
kept, dropped = M.dedupe([a, b, c, dup])
check(len(kept) == 3 and dropped == 1,
      "one parcel over two years and two units is FOUR real rows, not one — dedupe is on county+account+year+unit+bill, never the parcel")
# THE MATCH KEY IS LOSSY AND IS NOT AN IDENTITY. Travis's key is a 9-digit
# slice of a 14-digit account, so two separate accounts on one property share
# it. Keying identity on the slice deleted $407,215.58 of real Travis debt.
s1 = S.DelinquentRecord(county="Travis", county_fips="48453", source_account_number="01028702260000",
                        normalized_account_number="102870226", tax_year=2022, taxing_unit_name="U",
                        total_due=Decimal("4625.99"))
s2 = S.DelinquentRecord(county="Travis", county_fips="48453", source_account_number="01028702260001",
                        normalized_account_number="102870226", tax_year=2022, taxing_unit_name="U",
                        total_due=Decimal("284.34"))
kept2, dropped2 = M.dedupe([s1, s2])
check(len(kept2) == 2 and dropped2 == 0 and sum(r.total_due for r in kept2) == Decimal("4910.33"),
      "two source accounts sharing one lossy match key are TWO rows — identity is the county's account, not our key")

# ----------------------------------------------------------------- parsing
section("parsing a delimited roll")
tmp = tempfile.mkdtemp()
csv_path = os.path.join(tmp, "roll.csv")
with open(csv_path, "w", encoding="utf-8") as fh:
    fh.write("ACCOUNT_NO,TAX_YEAR,ENTITY,BASE_DUE,TOTAL_DUE,OWNER_NAME\n")
    fh.write('R-1,2022,COUNTY,"$1,000.00","$1,250.00",SOMEONE\n')
    fh.write("R-2,2023,ISD,2000.00,2300.00,SOMEONE ELSE\n")
    fh.write("TRAILER,,,,,\n")
recs, rej, _exc = A.parse(csv_path, {"adapter": "csv", "rows_are_delinquent": True, "taxing_unit_type": "county"},
                    county="Test", county_fips="48001", source={"source_name": "t", "source_confidence": "HIGH"})
check(len(recs) == 2 and len(rej) == 1, "two records; the trailer line is a reject")
check("blank or trailer row" in rej[0]["reason"],
      "a row with an account and every other column empty is a trailer line, not a claim that somebody owes taxes")
check(all(r.delinquent_status == S.STATUS_DELINQUENT for r in recs), "rows_are_delinquent applies where the county says the file IS the roll")

html_path = os.path.join(tmp, "roll2.csv")
with open(html_path, "w", encoding="utf-8") as fh:
    fh.write("<!DOCTYPE html><html><body>Access denied</body></html>")
try:
    A.parse(html_path, {"adapter": "csv"}, county="Test", county_fips="48001", source={})
    ok = False
except ValueError as e:
    ok = "HTML" in str(e)
check(ok, "an HTML page served under a .csv name is REFUSED — the classic way a pipeline starts publishing nonsense")
check(C.sniff(b"<!DOCTYPE html>") == "html" and C.sniff(b"%PDF-") == "pdf" and C.sniff(b"PK\x03\x04") == "zip_or_xlsx",
      "the fetcher sniffs BYTES, never the extension")

# ------------------------------------------- inference is not establishment
section("delinquency is asserted by the source, never inferred")
unpaid = os.path.join(tmp, "unpaid.csv")
with open(unpaid, "w", encoding="utf-8") as fh:
    fh.write("ACCOUNT_NO,TAX_YEAR,ENTITY,TOTAL_DUE\nR-9,2024,COUNTY,500.00\n")
recs2, _, _ = A.parse(unpaid, {"adapter": "csv"}, county="Test", county_fips="48001", source={})
check(recs2[0].delinquent_status == S.STATUS_UNKNOWN,
      "an unpaid balance with no delinquency assertion is UNKNOWN — unpaid is not the same as legally delinquent")

# a county-documented rule, and the Dallas fixed-width shape, built from the layout
fw = os.path.join(tmp, "flat.txt")
def dallas_line(acct, year, juris, levy, due, total, suit=" ", defer=" ", inst="N"):
    ln = list(" " * 534)
    def put(start, length, val):
        v = str(val)[:length].ljust(length)
        ln[start:start + length] = list(v)
    put(0, 34, acct); put(34, 4, year); put(38, 4, juris); put(42, 34, acct)
    put(76, 11, str(levy).zfill(11)); put(100, 8, due); put(489, 11, str(total).zfill(11))
    put(121, 1, suit); put(218, 1, defer); put(488, 1, inst)
    put(204, 7, "0000000"); put(211, 7, "0000000")
    return "".join(ln)
with open(fw, "w", encoding="latin-1") as fh:
    fh.write(dallas_line("ACCT-A", "2022", "1002", 2003, "20230201", 3221) + "\n")   # past due, balance -> delinquent
    fh.write(dallas_line("ACCT-B", "2025", "1002", 5000, "20991231", 5000) + "\n")   # due date in the future
    fh.write(dallas_line("ACCT-C", "2022", "1002", 1000, "20230201", 1000, suit="J") + "\n")
    fh.write(dallas_line("ACCT-D", "2022", "1021", 1000, "20230201", 1000, defer="D") + "\n")
cfg = {"adapter": "fixed_width", "implied_decimals": 2, "delinquent_rule": "past_due_date_with_balance",
       "encoding": "latin-1", "record_length": 534,
       "flag_values": {"suit": ["A", "J", "L"], "deferred": ["D"], "installment": ["Q", "H", "D", "Y"]},
       "columns": {"account": [42, 34], "tax_year": [34, 4], "taxing_unit": [38, 4], "base_tax": [76, 11],
                   "due_date": [100, 8], "total_due": [489, 11], "suit_flag": [121, 1],
                   "deferred_flag": [218, 1], "installment_flag": [488, 1]},
       "fields": {k: k for k in ("account", "tax_year", "taxing_unit", "base_tax", "due_date",
                                 "total_due", "suit_flag", "deferred_flag", "installment_flag")}}
recs3, rej3, _ = A.parse(fw, cfg, county="Dallas", county_fips="48113", source={"source_confidence": "HIGH"})
by = {r.source_account_number: r for r in recs3}
check(by["ACCT-A"].delinquent_status == S.STATUS_DELINQUENT and by["ACCT-A"].base_tax_due == Decimal("20.03"),
      "past due date + balance is delinquent under the county's own documented rule, at $20.03 not $2,003")
check(by["ACCT-B"].delinquent_status == S.STATUS_UNKNOWN,
      "a bill whose due date has not arrived is NOT delinquent, however unpaid")
check(by["ACCT-C"].delinquent_status == S.STATUS_SUIT,
      "Dallas writes SUIT as 'A','J','L' — without the county's own value set every one of its 237,400 suit rows reads as no suit")
check(by["ACCT-D"].delinquent_status == S.STATUS_DEFERRED and by["ACCT-D"].delinquent_status != S.STATUS_DELINQUENT,
      "a Tax Code 33.06 deferral is NOT ordinary delinquency and must not be presented as distress")

# ---------------------------------------------------------------- matching
section("matching, where a false positive is worse than a miss")
keys = M.ParcelKeys("Test")
keys.by_account = {"R1": "R1", "R2": "R2"}
keys.parcel_count = 2
keys.add_text_keys("R1", situs="1 MAIN ST", legal="LOT 1")
keys.add_text_keys("R2", situs="1 MAIN ST", legal="LOT 2")        # a shared situs
check("1 MAIN ST" in keys.ambiguous["situs"] and "1 MAIN ST" not in keys.by_situs,
      "a key resolving to two parcels is dropped from the index — it must not hand one tract's debt to the other")

mk = lambda **kw: S.DelinquentRecord(county="Test", county_fips="48001", **kw)
rs = [mk(source_account_number="R1", normalized_account_number="R1", delinquent_status=S.STATUS_DELINQUENT),
      mk(source_account_number="ZZ", normalized_account_number="ZZ", legal_description="LOT 2", delinquent_status=S.STATUS_DELINQUENT),
      mk(source_account_number="YY", normalized_account_number="YY", situs_address="1 MAIN ST", delinquent_status=S.STATUS_DELINQUENT),
      mk(source_account_number="XX", normalized_account_number="XX", owner_name="A PERSON", delinquent_status=S.STATUS_DELINQUENT)]
rep = M.match_records(rs, keys)
check(rs[0].match_confidence == S.MATCH_EXACT and rs[0].parcel_id == "R1", "account match is EXACT and attaches")
check(rs[1].match_confidence == S.MATCH_HIGH and rs[1].parcel_id == "R2", "a unique legal description is HIGH and attaches")
check(rs[2].parcel_id is None and rep["ambiguous"] == 1, "an ambiguous situs attaches to NEITHER parcel and is counted")
check(rs[3].match_confidence == S.MATCH_UNMATCHED and rs[3].parcel_id is None,
      "owner name alone never attaches — a landowner holds many parcels, so the name says nothing about which one owes")

lowk = M.ParcelKeys("Test"); lowk.by_account = {"R1": "R1"}; lowk.parcel_count = 1
lowk.add_text_keys("R1", situs="9 ELM ST")
one = [mk(source_account_number="Q", normalized_account_number="Q", situs_address="9 ELM ST", delinquent_status=S.STATUS_DELINQUENT)]
M.match_records(one, lowk)
check(one[0].match_confidence == S.MATCH_MEDIUM and one[0].parcel_id is None,
      "a unique situs is recorded as MEDIUM but does NOT auto-attach — that is a deliberate per-county opt-in")
M.match_records(one, lowk, attach_below_high=True)
check(one[0].parcel_id == "R1", "...and attaches once a county is opted in on purpose")

unk = [mk(source_account_number="R1", normalized_account_number="R1", delinquent_status=S.STATUS_UNKNOWN)]
M.match_records(unk, keys)
check(M.group_by_parcel(unk) == {},
      "an UNKNOWN record establishes nothing and never reaches a parcel — absence is a county fact, not 690,295 parcel rows")

# -------------------------------------------------------------- validation
section("suspicious data is not published")
good = [mk(source_account_number="R1", tax_year=2022, taxing_unit_name="COUNTY",
           base_tax_due=Decimal("100"), total_due=Decimal("120"),
           delinquent_status=S.STATUS_DELINQUENT, match_confidence=S.MATCH_EXACT)]
qa = V.check_run("Test", good, [], {"match_rate": 1.0, "attached": 1, "unmatched": 0, "ambiguous": 0, "by_confidence": {}})
check(qa["publishable"] and not qa["findings"], "a clean run publishes")
qa = V.check_run("Test", good, [], {"match_rate": 1.0, "attached": 1, "unmatched": 0, "ambiguous": 0},
                 previous={"parsed_record_count": 42000, "sum_total_due": "120"})
check(not qa["publishable"] and any("collapsed" in f["message"] for f in qa["findings"]),
      "42,000 records last week and 1 this week is a truncated download, and it FAILS")
qa = V.check_run("Test", good, [], {"match_rate": 1.0, "attached": 1, "unmatched": 0, "ambiguous": 0},
                 previous={"parsed_record_count": 1, "sum_total_due": "1"})
check(not qa["publishable"] and any("units or column" in f["message"] for f in qa["findings"]),
      "a hundredfold jump in total balance is a units error, not collections")
qa = V.check_run("Test", good, [], {"match_rate": 0.1, "attached": 1, "unmatched": 9, "ambiguous": 0})
check(not qa["publishable"] and any("identifier" in f["message"] for f in qa["findings"]),
      "a 10% match rate means the identifier is wrong for this county and FAILS rather than attaching a few accidents")
nodel = [mk(source_account_number="R1", tax_year=2022, total_due=Decimal("5"), delinquent_status=S.STATUS_UNKNOWN)]
qa = V.check_run("Test", nodel, [], {"match_rate": 1.0, "attached": 1, "unmatched": 0, "ambiguous": 0})
check(not qa["publishable"] and any("infer debt" in f["message"] for f in qa["findings"]),
      "a run that established no delinquency FAILS rather than publishing unpaid balances as debt")
qa = V.check_run("Test", [], [], {"match_rate": 0, "attached": 0, "unmatched": 0, "ambiguous": 0})
check(not qa["publishable"], "zero records is a broken fetch, not an empty county")

# ---------------------------------------------------------------- registry
section("the registry, and what a status is allowed to claim")
seed = R.seed()
check(len(seed) == 254, "all 254 counties, seeded from county_rules.yaml so the list cannot drift")
check(R.validate(seed) == [], "a fresh seed validates clean")
bad = dict(seed)
bad["Anderson"] = dict(seed["Anderson"], research_status="CONFIRMED_DOWNLOAD")
probs = R.validate(bad)
check(any("no evidence" in p for p in probs) and any("last_verified" in p for p in probs),
      "a CONFIRMED status with no evidence and no date is REJECTED — finding a tax website is not a status")
bad["Anderson"] = dict(seed["Anderson"], research_status="CONFIRMED_DOWNLOAD",
                       evidence=[{"url": "http://x", "saw": "a delinquent roll"}], last_verified="2026-01-01",
                       delinquency_source=dict(seed["Anderson"]["delinquency_source"], source_url="http://x"))
check(not any("Anderson" in p for p in R.validate(bad)), "...and passes once it carries both")
bad["Anderson"]["update_frequency"] = "every other Tuesday"
check(any("do not invent a cadence" in p for p in R.validate(bad)), "an invented update cadence is rejected; UNKNOWN is the honest value")
bad["Anderson"]["update_frequency"] = "UNKNOWN"
bad["Anderson"]["records_request_required"] = True
check(any("already has a bulk route" in p for p in R.validate(bad)),
      "a records request is redundant where bulk already exists — but is CORRECT alongside CONFIRMED_PORTAL, which has no bulk")
port = dict(seed)
port["Andrews"] = dict(seed["Andrews"], research_status="CONFIRMED_PORTAL", records_request_required=True,
                       evidence=[{"url": "http://y", "saw": "per-account delinquent balance"}], last_verified="2026-01-01",
                       delinquency_source=dict(seed["Andrews"]["delinquency_source"], landing_page_url="http://y"))
check(not any("Andrews" in p for p in R.validate(port)), "...CONFIRMED_PORTAL plus a records request validates")

# ------------------------------------------------------------ PIA requests
section("records requests")
d = tempfile.mkdtemp()
path = RQ.generate("Testville", "48999", office="Testville County Tax Assessor-Collector", directory=d)
body = open(path, encoding="utf-8").read()
check("NOT SENT" in body, "the template says on its face that it has not been sent")
check("existing records" in body.lower() and "552.231" in body,
      "it asks for EXISTING records and names the section that lets an office refuse to build a new report")
trk = os.path.join(d, "t.csv")
RQ.track("Testville", "48999", request_file=path, path=trk)
row = list(__import__("csv").DictReader(open(trk, encoding="utf-8")))[0]
check(row["request_sent"] == "no", "request_sent is NEVER set by the generator — only a person records that")

# --------------------------------------------------------------- the fold
section("the streaming fold gives the same answer as the in-memory path")
acc = ST.Accumulator()
for r in [mk(source_account_number="R1", parcel_id="R1", tax_year=2022, taxing_unit_name="COUNTY",
             taxing_unit_type="county", total_due=Decimal("100"), delinquent_status=S.STATUS_DELINQUENT,
             match_confidence=S.MATCH_EXACT, source_confidence=S.CONF_HIGH),
          mk(source_account_number="R1", parcel_id="R1", tax_year=2023, taxing_unit_name="ISD",
             taxing_unit_type="school_district", total_due=Decimal("50"), delinquent_status=S.STATUS_SUIT,
             tax_suit_status=True, match_confidence=S.MATCH_EXACT, source_confidence=S.CONF_HIGH)]:
    acc.add(r)
folded = acc.summaries("Test", "48001", {"source_name": "t"})["R1"]
check(folded["total_amount_due"] == "150" and folded["delinquent_year_count"] == 2
      and folded["status"] == S.STATUS_SUIT and folded["has_tax_suit"] is True,
      f"the fold sums, counts and takes the worst status ({folded['status']}, ${folded['total_amount_due']})")
acc2 = ST.Accumulator()
acc2.add(mk(source_account_number="R9", parcel_id="R9", delinquent_status=S.STATUS_UNKNOWN))
check(acc2.parcels == {}, "an UNKNOWN record is not folded — it would make the parcel file 664,000 rows of nothing")

# ------------------------------------- repeating taxing-unit blocks (Cameron)
section("a repeating taxing-unit block becomes one record per unit, not one flattened number")
# A miniature of Cameron's EZ-TAX record: account, property type, tax year,
# then three 30-byte entity blocks of code / basetax due / basetax paid /
# penalty-interest balance, each amount 8 chars with two implied decimals.
CAMCFG = {"adapter": "fixed_width", "implied_decimals": 2, "record_length": 62,
          "delinquent_rule": "prior_year_with_balance", "current_tax_year": 2025,
          "total_from_parts": True, "property_type_filter": ["R"],
          "columns": {"account": [0, 6], "property_type": [6, 2], "tax_year": [8, 4]},
          "repeat_block": {"start": 12, "stride": 30, "count": 3, "anchor": "taxing_unit",
                           "fields": {"taxing_unit": [0, 6], "base_tax": [6, 8],
                                      "base_tax_paid": [14, 8], "penalty_interest": [22, 8]}},
          "fields": {"account": "account", "property_type": "property_type", "tax_year": "tax_year",
                     "taxing_unit": "taxing_unit", "base_tax": "base_tax",
                     "base_tax_paid": "base_tax_paid", "penalty_interest": "penalty_interest"}}
SRC = {"source_name": "test", "path": "cam.txt"}


def cam(acct, ptype, year, blocks):
    """One 62-byte line: blocks is [(code, due, paid, pi), ...] in cents."""
    line = f"{acct:<6}{ptype:<2}{year:<4}"
    for i in range(3):
        if i < len(blocks):
            c, due, paid, pi = blocks[i]
            line += f"{c:<6}{due:08d}{paid:08d}{pi:08d}"
        else:
            line += " " * 30
    return line


rows = A.fixed_width_dicts(cam("R00001", "R", "2023", [("GCC", 10000, 2500, 750), ("SS", 40000, 0, 3000)]),
                           CAMCFG, 7)
check(len(rows) == 2, f"two populated blocks became two rows ({len(rows)})")
check([r["__line__"] for r in rows] == ["7.1", "7.2"],
      "each row traces to its own block, not merely to the line")
check(rows[0]["taxing_unit"] == "GCC" and rows[1]["taxing_unit"] == "SS",
      "each row keeps its own taxing unit")

recs, rej, exc = A.rows_to_records(rows, CAMCFG, county="Cameron", county_fips="48061", source=SRC)
check(len(recs) == 2 and not rej, f"both blocks parsed ({len(recs)} records, {len(rej)} rejects)")
check(recs[0].base_tax_due == Decimal("75.00"),
      f"BASETAX DUE minus BASETAX PAID is the base still owed ({recs[0].base_tax_due})")
check(recs[0].total_due == Decimal("82.50") and recs[1].total_due == Decimal("430.00"),
      f"total_from_parts sums the parts the file publishes ({recs[0].total_due}, {recs[1].total_due})")
check(sum(r.total_due for r in recs) == Decimal("512.50"),
      "the account's balance is the sum of its unit rows — there is no account total to add on top")
check(len({r.dedupe_key() for r in recs}) == 2,
      "two units on one account/year are two identities, not a collision")

section("semantic quarantine: the current year is characterised, never called delinquent")
cur, _, _ = A.rows_to_records(A.fixed_width_dicts(cam("R00002", "R", "2025", [("GCC", 50000, 0, 0)]), CAMCFG, 1),
                              CAMCFG, county="Cameron", county_fips="48061", source=SRC)
check(cur[0].delinquent_status == S.STATUS_CURRENT_BALANCE,
      f"a current-year row owing $500 is CURRENT_BALANCE, not delinquent ({cur[0].delinquent_status})")
check(not cur[0].is_delinquent() and not cur[0].reaches_parcel(),
      "CURRENT_BALANCE is neither delinquent nor allowed to reach a parcel — "
      "rounding it up is the error this whole layer refuses")
curpaid, _, _ = A.rows_to_records(A.fixed_width_dicts(cam("R00005", "R", "2025", [("GCC", 50000, 50000, 0)]), CAMCFG, 6),
                                  CAMCFG, county="Cameron", county_fips="48061", source=SRC)
check(curpaid[0].delinquent_status == S.STATUS_PAID,
      f"a current-year row settled in full is PAID, not UNKNOWN ({curpaid[0].delinquent_status})")
old, _, _ = A.rows_to_records(A.fixed_width_dicts(cam("R00002", "R", "2024", [("GCC", 50000, 0, 0)]), CAMCFG, 2),
                              CAMCFG, county="Cameron", county_fips="48061", source=SRC)
check(old[0].delinquent_status == S.STATUS_DELINQUENT and old[0].reaches_parcel(),
      f"the same balance one year earlier is delinquent and does reach a parcel ({old[0].delinquent_status})")
paid, _, _ = A.rows_to_records(A.fixed_width_dicts(cam("R00003", "R", "2024", [("GCC", 50000, 50000, 0)]), CAMCFG, 3),
                               CAMCFG, county="Cameron", county_fips="48061", source=SRC)
check(paid[0].delinquent_status == S.STATUS_PAID,
      "a prior year settled in full is PAID, not delinquent")
check(S.worst_status([S.STATUS_CURRENT_BALANCE, S.STATUS_PAID]) == S.STATUS_CURRENT_BALANCE
      and S.worst_status([S.STATUS_CURRENT_BALANCE, S.STATUS_DELINQUENT]) == S.STATUS_DELINQUENT,
      "the ordering puts CURRENT_BALANCE above PAID and below every delinquent state")

section("a cause number is evidence of a suit, not a suit")
SUITCFG = dict(CAMCFG, suit_evidence="possible",
               columns=dict(CAMCFG["columns"], suit_flag=[12, 0]))
poss = A.rows_to_records(A.fixed_width_dicts(cam("R00006", "R", "2024", [("GCC", 50000, 0, 0)]), CAMCFG, 7),
                         dict(CAMCFG, suit_evidence="possible", flag_nonempty=["suit_flag"],
                              fields=dict(CAMCFG["fields"], suit_flag="taxing_unit")),
                         county="Cameron", county_fips="48061", source=SRC)[0][0]
check(poss.tax_suit_evidence == S.SUIT_POSSIBLE and poss.tax_suit_status is False
      and poss.delinquent_status == S.STATUS_DELINQUENT,
      f"a `possible` suit signal records TAX_SUIT_POSSIBLE, leaves the boolean false, and does NOT "
      f"produce DELINQUENT_TAX_SUIT ({poss.tax_suit_evidence}/{poss.delinquent_status})")
conf = A.rows_to_records(A.fixed_width_dicts(cam("R00007", "R", "2024", [("GCC", 50000, 0, 0)]), CAMCFG, 8),
                         dict(CAMCFG, flag_nonempty=["suit_flag"],
                              fields=dict(CAMCFG["fields"], suit_flag="taxing_unit")),
                         county="Cameron", county_fips="48061", source=SRC)[0][0]
check(conf.tax_suit_evidence == S.SUIT_CONFIRMED and conf.tax_suit_status is True
      and conf.delinquent_status == S.STATUS_SUIT,
      f"the same signal declared confirmed does produce a suit ({conf.tax_suit_evidence}/{conf.delinquent_status})")
try:
    A.rows_to_records(A.fixed_width_dicts(cam("R00004", "R", "2024", [("GCC", 100, 0, 0)]), CAMCFG, 4),
                      dict(CAMCFG, current_tax_year=None), county="Cameron", county_fips="48061", source=SRC)
    check(False, "the rule refuses to run without the county's own year boundary")
except ValueError:
    check(True, "the rule refuses to run without the county's own year boundary")

section("property class excludes, and excluding is not rejecting")
mixed = []
for a, pt in (("R00010", "R"), ("P00011", "P"), ("M00012", "MH"), ("X00013", "M")):
    mixed += A.fixed_width_dicts(cam(a, pt, "2024", [("GCC", 10000, 0, 0)]), CAMCFG, 5)
recs, rej, exc = A.rows_to_records(mixed, CAMCFG, county="Cameron", county_fips="48061", source=SRC)
check(len(recs) == 1 and len(exc) == 3 and not rej,
      f"only the real-property row becomes a record ({len(recs)} records, {len(exc)} excluded, {len(rej)} rejects)")
check("not real property" in exc[0]["reason"],
      "business personal, mobile home and mineral rows are excluded by name, not counted as parse failures")

section("a line with no populated block is still seen")
none_rows = A.fixed_width_dicts(cam("R00020", "R", "2024", []), CAMCFG, 9)
check(len(none_rows) == 1 and none_rows[0]["__line__"] == "9",
      "an account/year record with no unit block yields one row, so it cannot vanish between the counts")

# ------------------------------------------------- the statewide seed
section("the Comptroller directory seed")
import directory as DIR
check(DIR.slug("El Paso") == "elpaso" and DIR.slug("Fort Bend") == "fortbend"
      and DIR.slug("Deaf Smith") == "deafsmith",
      "two-word counties run together — the hyphenated guess 404s on all eighteen")
check(DIR.slug("Dimmit") == "dimmitt", "the state's own spelling wins where it differs from the county's")
check(DIR.url("www.nuecesco.com") == "https://www.nuecesco.com" and DIR.url("") == ""
      and DIR.url("https://x.tx.us") == "https://x.tx.us",
      "a bare host is turned into a URL; nothing is invented from an empty one")
_page = ("Appraisal District Chief Appraiser: A B Phone: 1 Email: cad@x.gov Website: www.cad.org "
         "Mailing Address 1 St Active Taxing Units 100-000-00 Test County "
         "Tax Assessor/Collector Last Updated: 01/01/2026 Tax Assessor-Collector: C D Phone: 2 "
         "Email: tax@x.gov Website: www.taxoffice.org Mailing Address 2 St Collecting Unit Test County "
         "Consolidated Taxing Units Served 100-000-00 Test County 100-901-02 Test ISD Required Applications:")
_d = DIR.parse(_page)
check(_d["collector_website"] == "www.taxoffice.org" and _d["cad_website"] == "www.cad.org",
      f"each labelled field stops at the next label, colon or not ({_d['collector_website']})")
check(_d["collecting_unit"] == "Test County" and len(_d["units_served"]) == 2
      and _d["units_served"][-1]["name"] == "Test ISD",
      f"the units-served list stops at the page furniture ({_d['units_served']})")

# ------------------------------------------------- discovery ranks, never decides
section("discovery produces leads, and a tax sale is not coverage")
import discover as DSC
check(DSC.classify({"files": [{"strong": True, "status": 200}], "arcgis": [], "ftp": [],
                    "portals": [], "sale_only": [], "blocked": [], "pages_read": 3}) == "DISCOVERY_HIGH",
      "a file whose own name says delinquent is the only thing that ranks HIGH")
check(DSC.classify({"files": [], "arcgis": [], "ftp": [], "portals": [],
                    "sale_only": [{"url": "x"}], "blocked": [], "pages_read": 3}) == "SALE_ONLY",
      "tax-sale material gets its own class — it is the tail of delinquency, never the population")
check(DSC.classify({"files": [], "arcgis": [], "ftp": [], "portals": [], "sale_only": [],
                    "blocked": [{"status": 403}], "pages_read": 0}) == "BLOCKED",
      "a host that refuses us is BLOCKED, not NO_SIGNAL — we learned nothing about the county")
check(not DSC.SALE.search("Constable Precinct 2 - RUOK Program")
      and bool(DSC.SALE.search("Constable tax sale notices")),
      "a constable's office is not a tax sale; three counties misclassified before this was narrowed")
check(DSC.vendor_hints("https://juror-txparker.ejm.tylerapp.com/") == [],
      "a jury-management portal is not tax software")
check(DSC.vendor_hints("https://actweb.acttax.com/x/") == ["act"], "ACT still fingerprints")

# ------------------------------------------------- vendor families
section("a vendor family is a place to look, never a licence to parse")
import vendors as VEN
_v = VEN.blank("fam", "Fam")
_v.update(confidence="CONFIRMED", evidence=[{"url": "u", "checked": "d", "saw": "s"}],
          url_patterns=["x"], adapter_template={"adapter": "csv"})
check(any("no county's bytes have been parsed" in p for p in VEN.validate({"fam": _v})),
      "an adapter template on a family with no verified county is REJECTED — that is the mistake "
      "that publishes a neighbour's debt")
_v["verified_on"] = ["Test"]
check(VEN.validate({"fam": _v}) == [], "...and accepted once a county's real bytes have been through it")
_v["assumed_for"] = ["Test"]
check(any("exactly one level of proof" in p for p in VEN.validate({"fam": _v})),
      "a county cannot be both verified and assumed")
_v["assumed_for"] = []
_v["evidence"] = []
check(any("CONFIRMED with no evidence" in p for p in VEN.validate({"fam": _v})),
      "naming a product is a claim and needs evidence")
check(VEN.for_county("Cameron", {"fam": dict(_v, assumed_for=["Cameron"], verified_on=[])}) is None,
      "for_county never returns an ASSUMED family — a caller asking what parses a county "
      "must not be handed a guess")

# ------------------------------------------------- availability vs usefulness
section("availability is not usefulness")
_reg = {"Test": dict(R.blank("Test", "48999"), research_status="CONFIRMED_AUTOMATED",
                     last_verified="2026-01-01",
                     evidence=[{"url": "u", "checked": "2026-01-01", "saw": "a delinquent roll"}],
                     delinquency_source=dict(R.blank("Test", "48999")["delinquency_source"],
                                             source_url="https://x/roll.zip"))}
_reg["Test"]["quality"] = dict(R.blank_quality(), automation_status="AUTOMATED",
                               parcel_match_rate=0.9, semantic_confidence="HIGH",
                               current_year_policy="UNKNOWN")
check(any("current_year_policy is UNKNOWN" in p for p in R.validate(_reg)),
      "HIGH semantic confidence with an unknown current-year policy is REJECTED — Cameron's lesson, "
      "made structural")
_reg["Test"]["quality"]["current_year_policy"] = "SOURCE_IS_DELINQUENT_ONLY"
# The registry validator also asserts all 254 counties are present; a one-county
# fixture is not that, so only this county's own findings are examined.
_own = lambda reg: [p for p in R.validate(reg) if p.startswith("Test:")]
check(_own(_reg) == [], f"...and accepted once the county's own treatment of the current year is known ({_own(_reg)})")
_reg["Test"]["quality"]["automation_status"] = "NOT_BUILT"
check(any("without an AUTOMATED pipeline" in p for p in _own(_reg)),
      "a parcel_match_rate is measured by a run, never estimated")

# ------------------------------------------------- the request queues
section("a records request is prepared only where we established there is nothing to download")
import cli as CLI
_blocked = dict(R.blank("B", "48001"), research_status="BLOCKED")
_blocked["quality"] = dict(R.blank_quality(), access_status="BLOCKED")
check(CLI.request_queue(_blocked) == "DO_NOT_REQUEST_YET",
      "a county whose site refuses US is never asked for records it may already publish")
_portal = dict(R.blank("P", "48002"), research_status="RECORDS_REQUEST_REQUIRED")
_portal["quality"] = dict(R.blank_quality(), access_status="PORTAL")
check(CLI.request_queue(_portal) == "READY_TO_SEND",
      "a portal with no bulk route, read from the county's own pages, is ready to ask")
_bulk = dict(R.blank("D", "48003"), research_status="CONFIRMED_DOWNLOAD")
_bulk["quality"] = dict(R.blank_quality(), access_status="BULK_DOWNLOAD")
check(CLI.request_queue(_bulk) == "DO_NOT_REQUEST_YET", "a published file is not asked for by letter")
import requests_gen as RQ2
check(RQ2.response_due("2026-09-11") == "2026-09-25",
      f"ten business days skips weekends ({RQ2.response_due('2026-09-11')})")
check(RQ2.response_due("") == "", "an unsent request has no due date")

# A FEE IS A FEE ONLY WHEN THE COUNTY CALLS IT ONE. The queue took the first
# dollar amount in any evidence row, so three counties' annual TAX LEVIES were
# sitting in the records-request tracker as what a public information request
# would cost — Callahan $33,211,951.38, Montague $21,174,070.86, Morris
# $16,949,212.20. Whoever worked that queue would have read a county's levy as
# a price. It also missed the real whole-dollar ones.
import cli as CLI2                  # noqa: E402


def _saw(text):
    return {"evidence": [{"url": "u", "checked": "2026-09-11", "saw": text}]}


check(CLI2._fee_the_county_states(_saw(
    "footer totals 70,925 property-units, $6,892,053,942 taxable, $33,211,951.38 tax")) == "",
    "a levy total is not a fee, however many dollar signs it has")
check(CLI2._fee_the_county_states(_saw(
    "Tax_Amount positive on 49,167 rows totalling $16,949,212.20")) == "",
    "nor is a roll's billed total")
check(CLI2._fee_the_county_states(_saw(
    "the DTR file costs $73.20, is processed on request")) == "$73.20",
    "a price the county states is a fee")
check(CLI2._fee_the_county_states(_saw(
    "The Delinquent Tax Roll is available for $40, paid to Comal County")) == "$40",
    "including a whole-dollar one, and the sentence's comma is not part of it")
check(CLI2._fee_the_county_states(_saw("a $10 statutory fee")) == "$10",
      "and one the statute sets")

# A DERIVED FIELD MUST BE CORRECTABLE. Re-deriving those three as "no fee" left
# the wrong numbers in the tracker, because an empty string read as "no
# opinion, keep what is there". None means keep; "" means the caller looked.
_t = os.path.join(_TMP, "fees.csv")
RQ2.track("Testville", "48999", queue="READY_TO_SEND", fee_estimate="$999.99", path=_t)
RQ2.track("Testville", "48999", queue="READY_TO_SEND", path=_t)
check(_fee_of(_t, "Testville") == "$999.99",
      "a fee nobody re-derived survives a regeneration — it may be a person's own entry")
RQ2.track("Testville", "48999", queue="READY_TO_SEND", fee_estimate="", path=_t)
check(_fee_of(_t, "Testville") == "",
      "but a caller that looked and found none clears it, so a wrong fee can be corrected")

# ------------------------------------------------- the statewide milestone
section("the registry's own vocabulary is enforced, not decorative")
# Thirteen invalid quality values sat in the registry across five counties —
# 'DOWNLOAD' for BULK_DOWNLOAD, and invented words like 'LEVY_ONLY',
# 'SALE_TAIL_ONLY', 'COUNTY_LABELLED_DELINQUENT', 'NOT_IN_FILE' — because every
# one of them was written by hand and nothing ever failed on them. The quality
# block exists so counties can be COMPARED; a county carrying a word no other
# county can carry is not comparable, and silence about it is the bug.
_bad = R.validate(R.load())
check(not _bad, f"the committed registry validates clean ({len(_bad)} problem(s): {_bad[:3]})")
# One of those words named something the vocabulary genuinely lacked: a source
# that is the roll AS BILLED, carrying no collections position at all. It is the
# counterpart of SOURCE_IS_DELINQUENT_ONLY and it is now a word.
check("SOURCE_IS_LEVY_ONLY" in R.CURRENT_YEAR_POLICY,
      "a source that is levy-only can say so, instead of saying UNKNOWN")
check("SOURCE_IS_DELINQUENT_ONLY" in R.CURRENT_YEAR_POLICY,
      "and its counterpart still stands")


section("research completeness and machine-readable coverage are different numbers")
_m = R.milestone(R.load())
check(_m["researched"] + _m["not_researched"] == _m["counties"] == 254,
      f"every county is in exactly one bucket ({_m['researched']} + {_m['not_researched']})")
check(_m["machine_readable_counties"] >= _m["ingesting_counties"],
      "a county cannot be ingesting without being machine-readable")
check(_m["parcels_researched"] >= _m["parcels_machine_readable"] >= _m["parcels_ingesting"],
      "the parcel-weighted figures nest the same way")
# The parcel weighting is read from the parquet index, which is licensed parcel
# data and is deliberately not in the repository. Where it is absent — CI, a
# fresh clone — every parcel figure is zero, and this check FAILED there while
# passing locally, which is a test asserting about data its environment does
# not have. It refuses to claim instead, loudly: a note is visible in the run
# and is not a pass.
# A working copy can also hold a SAMPLE of the index — a few counties loaded for one piece of work — and then the
# parcel figures are real numbers that describe the sample, not the state: six counties' 1,508 parcels made
# machine-readable coverage 4.6% of "parcels" here against 28.4% statewide. The statewide index holds 253 of the
# 254 counties (parcel_counts), so anything far short of that is noted, not asserted on.
_m_indexed = sum(1 for v in R.parcel_counts().values() if v)
if not _m["parcels_measured"]:
    note("parcel weighting not measured here — the parquet index holds licensed parcel data "
         "and is not in the repository, so every parcel figure is zero. The county-weighted "
         "checks above still ran.")
elif _m_indexed < 250:
    note(f"parcel weighting not measured here — the parquet index in this working copy holds parcels for "
         f"{_m_indexed} counties ({_m['acre_parcels']:,} parcels), a sample rather than the statewide index, so "
         f"its parcel shares describe the sample. The county-weighted checks above still ran.")
else:
    # This asserted parcels_researched_pct STRICTLY ahead of research_complete_pct,
    # and it failed the moment research completeness reached 254/254 — because
    # both weightings of the SAME measurement are then 100% and equal. The
    # assertion had encoded a transient state of the project (partial coverage,
    # biggest counties first) as an invariant. What is actually invariant is
    # that the parcel weighting never LAGS the county weighting while the big
    # counties are worked first, and that still catches the regression it was
    # written for: a large county slipping back to NOT_RESEARCHED drops the
    # parcel share below the county share.
    check(_m["parcels_researched_pct"] >= _m["research_complete_pct"],
          f"the parcel weighting never lags the county weighting "
          f"({_m['research_complete_pct']:.1%} of counties, "
          f"{_m['parcels_researched_pct']:.1%} of parcels)")
    # And the point the split exists to make is still strictly true, on the
    # measurement where it is durable: 254 counties are researched and 14 are
    # machine-readable, which is 5.5% of counties and 28.4% of the parcels.
    # Quoting either of those as the other is the mistake.
    check(_m["parcels_machine_readable_pct"] > _m["machine_readable_pct"],
          f"machine-readable coverage is a different number from research, and weighs differently "
          f"again ({_m['machine_readable_pct']:.1%} of counties, "
          f"{_m['parcels_machine_readable_pct']:.1%} of parcels)")
    check(_m["research_complete_pct"] > _m["machine_readable_pct"],
          f"researched is not machine-readable ({_m['research_complete_pct']:.1%} vs "
          f"{_m['machine_readable_pct']:.1%} of counties) — one is what we have looked at, the "
          f"other is what we can load")

# ------------------------------------------------- what the classifier may claim
section("the classifier can say BLOCKED or 'nothing published', and nothing else")
import classify as CL


def _lead(**kw):
    base = {"county": "Test", "site": "https://x.tx.us", "checked": "2026-09-11",
            "classification": "NO_SIGNAL", "pages_read": 0, "tax_pages": 0, "fetched": [],
            "blocked": [], "files": [], "arcgis": [], "ftp": [], "portals": [], "sale_only": [],
            "vendor_hints": [], "notes": []}
    base.update(kw)
    return base


_p = CL.proposal(_lead(classification="DISCOVERY_HIGH", pages_read=5, tax_pages=3,
                       files=[{"url": "u", "text": "delinquent roll", "strong": True}]))
check(_p["status"] == CL.REVIEW,
      "a promising FILE is never auto-confirmed — CONFIRMED_* asserts that a source exposes "
      "delinquency, and only a person reading the county's own words establishes that")
_p = CL.proposal(_lead(classification="PORTAL_ONLY", pages_read=6, tax_pages=4,
                       portals=[{"url": "https://actweb.acttax.com/x/", "text": "Pay"}],
                       vendor_hints=["act"]))
check(_p["status"] == "RECORDS_REQUEST_REQUIRED" and _p["records_request_required"] is True,
      f"a portal with no bulk route, after a real read, is a defensible research outcome ({_p['status']})")
check(_p["quality"]["access_status"] == "PORTAL" and _p["quality"]["semantic_confidence"] == "UNKNOWN",
      "it records HOW the data is reachable and refuses to guess what the data means")
check(_p["vendor"]["key"] == "act" and _p["vendor"]["proof"] == "CONFIRMED",
      "a vendor host in the page is carried onto the county")
_p = CL.proposal(_lead(classification="BLOCKED", blocked=[{"url": "https://x.tx.us", "status": 403}]))
check(_p["status"] == "BLOCKED" and _p["records_request_required"] is False,
      "a county that refuses US gets no records request — we have not established anything is "
      "unpublished, only that we cannot look")
check("Not bypassed" in _p["evidence"][0]["saw"], "and the evidence says so on its face")
check(CL.proposal(_lead(pages_read=1, tax_pages=0))["status"] == CL.REVIEW,
      "one page is a home page, not a search")
check(CL.proposal(_lead(pages_read=5, tax_pages=0))["status"] == CL.REVIEW,
      "five pages that never reached the tax office prove nothing about the tax office")
check(CL.proposal(_lead(site=""))["status"] == CL.REVIEW,
      "a county with no collector website has not been searched at all")

section("the classifier never overwrites a person's work")
_counties = {"Test": dict(R.blank("Test", "48999"), research_status="CONFIRMED_PORTAL")}
_applied, _rev = CL.apply(_counties, {"Test": _lead(pages_read=9, tax_pages=5)}, {})
check(_applied == [] and _counties["Test"]["research_status"] == "CONFIRMED_PORTAL",
      "a county a human already classified is left exactly as it was")

section("the probe follows the office it is looking for")
# The office is the "Tax Assessor-Collector" — that is its name in statute and
# on every county home page in Texas. A follow pattern that required the exact
# words "tax office" or "property tax" missed it, and 36 counties were queued
# for human review with "the tax office's own section was never reached" while
# the probe read their Annual Financial Reports instead.
import discover as DSC              # noqa: E402
for _href, _text in [("/page/tyler.TaxAssessor", "Tax Assessor-Collector"),
                     ("/departments/tax-assessor-collector", "Tax Assessor / Collector"),
                     ("/163/Taxes", "Taxes"),
                     ("/tax", "County Tax Assessor Collector")]:
    check(bool(DSC.FOLLOW.search(f"{_href} {_text}")),
          f"a link reading {_text!r} is followed")
for _href, _text in [("/treasurer", "County Treasurer"), ("/sheriff", "Sheriff's Office"),
                     ("/jobs", "Employment Opportunities")]:
    check(not DSC.FOLLOW.search(f"{_href} {_text}"),
          f"but {_text!r} is not — widening the net is not the same as dropping it")

section("the tax-year floor catches bad columns, not old debts")
# The floor was 1950, chosen when Dallas's 1974 was the oldest year anyone had
# seen. Tarrant carries 47 receivables for 1939-1949, each with a balance and a
# delinquency date of 1 February the following year. The floor was dropping the
# year off every one: the record still became DELINQUENT (the rule reads the
# date), but a parcel's oldest_delinquent_year could come out a decade wrong.
check(N.parse_tax_year("1939", this_year=2026) == 1939,
      "a 1939 receivable keeps its year — Tarrant really does carry them")
check(N.parse_tax_year("1974", this_year=2026) == 1974, "and Dallas's 1974 still does")
for _bad in ("0701", "1234", "9999", "1899"):
    check(N.parse_tax_year(_bad, this_year=2026) is None,
          f"while {_bad!r} is still refused — the floor's actual job")
check(N.parse_tax_year("22", this_year=2026) is None,
      "and a two-digit year stays refused: 22 is 1922 as readily as 2022")

section("a fingerprint that fires on a footer is worse than no fingerprint")
# BIS Consultants is a WEB DESIGN firm. Its credit line sits in the footer of
# every appraisal district site it builds, and the fingerprint matched it on
# 106 of 222 counties — making it the most common vendor hint in the entire
# sweep while saying nothing about who runs anybody's tax system. The same
# error as Parker's jury portal reading as Tyler, a hundred counties wide.
import vendors as VEN               # noqa: E402
_footer = ('<footer>© 2024 Copyright Bandera CAD - Official Site - '
           'Web Design By: <a href="https://bisconsultants.com/">BIS Consultants</a></footer>')
check("bis" not in VEN.fingerprint(_footer),
      "a web-design credit in a footer is not a tax vendor")
check("bis" in VEN.fingerprint("https://bistax.example.gov/search"),
      "the actual product path still fingerprints")
check("tyler" not in VEN.fingerprint("https://jury.tylerapp.com/parker"),
      "and the case this rhymes with stays fixed: a jury portal is not a tax vendor")

section("an unknown date format is refused, not silently treated as another one")
# _ymd understood "MMDDYYYY" and quietly treated anything else as YYYYMMDD.
# Tarrant's config said "MM/DD/YYYY" — what its own layout document calls the
# format, and the obvious thing to write — so every date in a 13.8M-record
# file parsed to None, past_due_date_with_balance established nothing, and the
# run looked like a county with no delinquency instead of a typo.
check(A.date_format({"date_format": "MM/DD/YYYY"}) == "MMDDYYYY",
      "the punctuated spelling a county's own layout uses is accepted")
check(A._ymd("07/01/2026", "MMDDYYYY") == "2026-07-01", "and it parses")
check(A._ymd("01/01/9999", "MMDDYYYY") is None, "while a null sentinel stays None")
try:
    A.check_config({"date_format": "DD.MM.YY", "fields": {}})
    check(False, "an unknown date format is refused")
except ValueError as _e:
    check("nulls every date" in str(_e),
          "an unknown date format is refused, and says what it would have cost")

section("a county's own 'we cannot tell you' sentinel outranks the rule")
# Travis publishes a delinquent file whose 1st Year Delinquent is "0000" or
# blank on 4,606 of 8,258 rows carrying $27.4M, and its layout says what that
# means: "A blank or 0 indicates either the amount due is fees only (no taxes)
# or that the account was paid off in the previous 24 hours." Fees-only is not
# delinquent tax; paid off is not delinquent at all; and the file does not say
# which of the two any row is. positive_delinquent_total would have called all
# of them DELINQUENT on the strength of a positive balance.
_cfg = {
    "delinquent_rule": "positive_delinquent_total",
    "fields": {"account": "acct", "tax_year": "first_yr", "total_due": "delq"},
    "undetermined_when": {"field": "tax_year", "values": ["", "0", "0000"],
                          "because": "the county's layout says 0000 means fees-only or paid off"},
}
_rows = [{"acct": "A1", "first_yr": "2021", "delq": "5000.00"},
         {"acct": "A2", "first_yr": "0000", "delq": "2439.93"},
         {"acct": "A3", "first_yr": "", "delq": "1658028.55"}]
_recs, _rej, _exc = A.rows_to_records(_rows, _cfg, county="Travis", county_fips="48453", source={})
_by = {r.source_account_number: r for r in _recs}
check(_rej == [], "every row still parses — a sentinel is not a reject")
check(_by["A1"].delinquent_status == S.STATUS_DELINQUENT, "a row with a real first delinquent year is delinquent")
check(_by["A2"].delinquent_status == S.STATUS_UNKNOWN
      and _by["A3"].delinquent_status == S.STATUS_UNKNOWN,
      "a sentinel row is UNKNOWN however large its balance")
check(not _by["A2"].reaches_parcel() and not _by["A3"].reaches_parcel(),
      "and so it never becomes a claim against a parcel")
check(_by["A3"].total_due == Decimal("1658028.55"),
      "the money is still recorded — the amount is not in doubt, its meaning is")

_bad = dict(_cfg, undetermined_when={"field": "tax_year", "values": ["0000"]})
try:
    A.rows_to_records(_rows, _bad, county="X", county_fips="48000", source={})
    check(False, "a sentinel with no citation is refused")
except ValueError as _e:
    check("because" in str(_e), "a sentinel with no citation is refused, and says why")
try:
    A.rows_to_records(_rows, dict(_cfg, delinquent_rule="positive_delinquent_totals"),
                      county="X", county_fips="48000", source={})
    check(False, "a mistyped delinquent_rule is refused")
except ValueError as _e:
    check("not one of" in str(_e),
          "a mistyped delinquent_rule is refused rather than silently establishing nothing")

section("a collector that refuses us does not cost us the appraisal district")
# This branch had no test, and a refactor of the probe's queue left it
# referencing a variable that no longer existed. Because it only runs when a
# county's OWN edge returns 403, every test passed and San Jacinto silently
# went from five pages read to zero. A branch that only fires on other
# people's infrastructure is exactly the branch that needs a test.
_pages = {
    "https://collector.example.gov": (403, "", "https://collector.example.gov"),
    "https://cad.example.org": (200, '<a href="/tax-roll">Delinquent Tax Roll</a>',
                                "https://cad.example.org"),
    "https://cad.example.org/tax-roll": (200, "<html>no files here</html>",
                                         "https://cad.example.org/tax-roll"),
}
_real_get = DSC.get
try:
    DSC.get = lambda u, timeout=18: _pages.get(u, (404, "", u))
    _r = DSC.probe("Test", "https://collector.example.gov", also=["https://cad.example.org"])
finally:
    DSC.get = _real_get
check(_r["pages_read"] >= 2,
      "the appraisal district is still read after the collector's edge says 403")
check(any("cad.example.org" in u for u in _r["fetched"]), "and it is the CAD that was read")
check(_r["blocked"] and _r["blocked"][0]["status"] == 403,
      "the refusal is recorded rather than retried")
check(not [u for u in _r["fetched"] if "collector.example.gov" in u],
      "no further path is tried on the host that refused — not bypassed")

section("the probe reads the tax office before the marriage licences")
# A page budget means the probe reads SOME of a county's menu. Which part was
# effectively decided by page order — links went to the front of the queue as
# they were parsed, so the crawl burrowed depth-first into whatever sat last
# on the home page. Hood County spent its budget on Open Records Requests and
# marriage licences and reached zero pages about property tax; with links
# ranked it reaches its Tax Assessor-Collector on the second fetch.
check(DSC.priority("Delinquent Tax Roll") == 3, "a link that might BE the data ranks first")
check(DSC.priority("Current and Prior Year Tax Data") == 3, "so does the product's own name")
check(DSC.priority("Tax Assessor-Collector") == 2, "the office that holds it ranks second")
check(DSC.priority("Open Records Request") == 1, "and a records menu ranks last")
check(DSC.priority("Marriage Licenses") == 1, "as does everything else the follow pattern admitted")
check(DSC.priority("Delinquent Tax Roll") > DSC.priority("Tax Assessor-Collector")
      > DSC.priority("Annual Financial Reports"),
      "the ordering is strict, which is the only property the queue actually relies on")

section("the leads file survives two sweeps running at once")
# A statewide sweep saves after every county so an interruption keeps its work.
# Done naively — dump this process's dictionary — the file becomes a
# last-writer-wins snapshot, and a second sweep deletes the first one's
# counties. That is not hypothetical: it cost this project 22 probed counties.
import discover as DSC              # noqa: E402
with tempfile.TemporaryDirectory() as _d:
    _leads = os.path.join(_d, "discovery.json")
    DSC.save({"Alpha": {"county": "Alpha"}, "Bravo": {"county": "Bravo"}}, _leads)
    # A second process that loaded the file BEFORE Alpha and Bravo landed, and
    # has since probed one county of its own.
    DSC.save({"Charlie": {"county": "Charlie"}}, _leads)
    _back = DSC.load(_leads)
    check(sorted(_back) == ["Alpha", "Bravo", "Charlie"],
          "a writer that never saw the other's counties does not delete them")
    DSC.save({"Alpha": {"county": "Alpha", "pages_read": 9}}, _leads)
    check(DSC.load(_leads)["Alpha"]["pages_read"] == 9,
          "and a county probed twice takes the newer record")
    check(not [f for f in os.listdir(_d) if f.endswith(".tmp")],
          "the write is atomic: no temp file is left behind")

section("a file is what the county calls IT, not what its directory is called")
# Two defects lived here, both of which changed county outcomes.
#
# The first: vendor download endpoints put the real filename in a query
# parameter and a meaningless verb in the path — chamberscad.org/Forms/
# ZipFileDownload?fileName=2026+Certified+Values.zip. Matching the whole URL
# let "/Forms/" satisfy ADMIN's "form", so files this module genuinely cannot
# place came back "administrative material" and closed their counties.
#
# The second: a levy or tax roll is the COLLECTOR's product. It sat in the
# appraisal pattern, which is the pattern that DISMISSES a county.
import filekind as FK               # noqa: E402
_vendor = ("https://www.chamberscad.org/Forms/ZipFileDownload?subPath=Data Records&"
           "fileName=1788984119_2026+Certified+Values.zip")
check(FK.kind(_vendor, "2026 Certified Values") == "APPRAISAL",
      "a directory called /Forms/ does not make a file administrative")
# The same vendor path with a name nothing can place: still not ADMIN, and
# still unplaceable, so its county stays in the queue.
check(FK.kind("https://www.chamberscad.org/Forms/ZipFileDownload?subPath=Data Records&"
              "fileName=1774631267_ChambersCADParcels20260327x.zip", "") == "UNKNOWN",
      "and an unplaceable file on that platform stays unplaceable, not administrative")
check(FK.kind("https://x.org/Forms/ExcelDownload?fileName=2025+Archer+CAD+Certified+"
              "Appraisal+Roll+-+Real-Personal.csv", "") == "APPRAISAL",
      "but the filename in the parameter still decides")
check(FK.kind("https://x.org/files/2025-CALLAHAN-TAXROLL_A03.zip", "") == "COLLECTION",
      "a tax roll is the collector's file, and the collector's file is never a dismissal")
check(FK.verdict([{"url": "https://x.org/2025-TAXROLL.zip", "text": ""}])[0] == "review",
      "so a county that publishes one goes to a person, not to a records request")
check(FK.kind("https://x.org/delinquent/data.zip", "") == "DELINQUENT",
      "a delinquency signal in the path still counts — that direction is never dismissed")
check(FK.verdict([{"url": "https://x.org/2025-certified-appraisal-roll.zip", "text": ""},
                  {"url": "https://x.org/2025-tax-rates.xlsx", "text": ""}])[0]
      == "no_delinquency_file",
      "a county publishing only value rolls and rate sheets has been searched")
check(FK.verdict([{"url": "https://x.org/Data.zip", "text": ""}])[0] == "review",
      "and one publishing a file called Data.zip has not")
# A bare year is not a description. The heading above it is.
check(FK.kind_of({"url": "https://x.org/f/2024.zip", "text": "2024"}) == "UNKNOWN",
      "a link labelled only '2024' cannot be placed")
check(FK.kind_of({"url": "https://x.org/f/2024.zip", "text": "2024",
                  "section": "Delinquent Tax Roll Reports"}) == "DELINQUENT",
      "the same link under the county's own heading can")
check(FK.kind_of({"url": "https://x.org/f/feb.xlsx", "text": "February",
                  "section": "Monthly Utility Reports"}) == "ADMIN",
      "and a heading settles the administrative ones too")

# What the county SAYS beats what the file is CALLED — Delta publishes
# "...APPRAISAL_ABSTRACT_SUBDV-2024-Certified-Tax-Roll.zip" under a heading
# reading "Certified Appraisal Rolls". The filename carries collector
# vocabulary; the heading is a description, and descriptions win.
check(FK.kind_of({"url": "https://x.org/APPRAISAL_ABSTRACT-2024-Certified-Tax-Roll.zip",
                  "text": "2024", "section": "Certified Appraisal Rolls"}) == "APPRAISAL",
      "the county's own heading outranks collector vocabulary in the filename")
# ...but reading the words first is only safe if it cannot dismiss delinquency.
# This exact case regressed the moment words-first was added: a file under
# /delinquent/ came back APPRAISAL because the heading placed it before the
# path was ever read.
check(FK.kind_of({"url": "https://x.org/delinquent/data.zip",
                  "text": "2024", "section": "Certified Appraisal Rolls"}) == "DELINQUENT",
      "and no heading can explain away a delinquency signal in the path")


section("an office's name and a taxing unit's name are not descriptions of a file")
# Lipscomb publishes twenty-two truth-in-taxation rate worksheets under a
# banner reading "ALL PUBLIC INFORMATION REQUESTS SHOULD BE SUBMITTED TO OUR
# COUNTY TAX ASSESSOR-COLLECTOR BY MAIL OR EMAILED". That banner placed every
# one of them as a collector product and held the county in the review queue
# on the strength of a mailing address.
_banner = ("ALL PUBLIC INFORMATION REQUESTS SHOULD BE SUBMITTED TO OUR COUNTY "
           "TAX ASSESSOR-COLLECTOR BY MAIL OR EMAILED")
check(FK.kind_of({"url": "https://x.org/u/cbobooker_city_2022.xls",
                  "text": "2022 Tax Rate Calculation Worksheet - Booker City",
                  "section": _banner}) == "ADMIN",
      "the officer's title in a page banner does not make a rate worksheet a collector file")
check(FK.kind("https://x.org/f/2023-COLLECTOR-FILE.zip", "") == "COLLECTION",
      "the collector's actual product still reads as one")
check(FK.kind_of({"url": "https://x.org/f/rates.pdf",
                  "text": "2024 Adopted Tax Rates with Collector Information"}) == "ADMIN",
      "and a rate sheet carrying the collectors' contact details is still a rate sheet")

# A label shaped "<what it is> - <whose it is>" describes on the left and names
# a taxing unit on the right. Reading the whole label placed these as mapping
# layers off "Road" and "Water District".
check(FK.kind_of({"url": "https://x.org/u/rfmfarm_market_road_2023.xls",
                  "text": "2023 Tax Rate Calculation Worksheet - Farm Market Road"}) == "ADMIN",
      "a taxing unit called Farm Market Road does not make its rate worksheet a road layer")
check(FK.kind_of({"url": "https://x.org/u/wnp.xls",
                  "text": "2023 Tax Rate Calculation Worksheet - North Plains Water District"})
      == "ADMIN", "nor does one called a Water District")
check(FK.kind_of({"url": "https://x.org/f/s.zip", "text": "Supplemental Roll #23 - 2025"})
      == "APPRAISAL", "a head that does describe still decides")
check(FK.kind_of({"url": "https://x.org/f/a.zip", "text": "2024 - Certified Appraisal Roll"})
      == "APPRAISAL", "and a head that says nothing hands back to the whole label")
check(FK.kind_of({"url": "https://x.org/f/d.zip", "text": "Delinquent Roll - Booker ISD"})
      == "DELINQUENT", "delinquency is settled before any of this and cannot be split off")

# Loving and Wilbarger publish a taxing-unit code table beside their appraisal
# rolls. It was placed only because "INFORMATION" contains "form".
check(FK.kind_of({"url": "https://x.org/Forms/ExcelDownload?fileName=Location+Code+"
                         "Jurisdiction+Information.csv",
                  "text": "Location Code Jurisdiction Information"}) == "ADMIN",
      "a taxing-unit code table is named for what it is, not for a substring of 'information'")


section("the foreclosure tail is delinquency, and it is never countywide")
# Morris publishes "Tax Sale - August 4, 2026"; San Saba six sale notices;
# Throckmorton a notice of resale. San Saba's were reading as APPRAISAL because
# "Notice_of_Sale_.pdf" matched that pattern's "notices", and Morris' was
# unplaceable. None of the three was named right.
check(FK.kind_of({"url": "https://x.org/f/1748622375_Notice_ of_ Sale_.pdf",
                  "text": "July 1, 2025  Tax Sale"}) == "SALE",
      "a tax-sale notice is not an appraisal notice")
check(FK.kind_of({"url": "https://x.org/f/august 26 tax sale list.pdf",
                  "text": "Tax Sale - August 4, 2026"}) == "SALE",
      "and a sale list is placed, not left unplaceable")
check(FK.kind_of({"url": "https://x.org/f/UPDATED-Notice-of-Resale-2024.pdf",
                  "text": "November 20, 2024"}) == "SALE",
      "a resale notice too, from the filename when the label is a date")
check(FK.kind_of({"url": "https://x.org/f/STRUCK_OFF_2025.zip", "text": ""}) == "SALE",
      "struck-off inventory is the same tail, and is no longer promised as a countywide roll")
check(FK.kind_of({"url": "https://x.org/f/trwfile.100.zip", "text": "Delinquent Tax Roll"})
      == "DELINQUENT", "while the collector's countywide roll keeps its own name")
_sale = FK.verdict([{"url": "https://x.org/f/2025-certified-appraisal-roll.zip", "text": ""},
                    {"url": "https://x.org/f/tax sale list.pdf", "text": "Tax Sale"}])
check(_sale[0] == "sale_list_only",
      "a county whose only delinquency material is a sale notice gets its own resolution")
check("never a countywide roll" in _sale[1],
      "and the reason says why that is not coverage")


section("the county's own words are recovered, never invented")
# The sweep scraped most hrefs out of page source and recorded them with a
# placeholder instead of a label, so "2025-Gaines-Real-Certified.zip" arrived
# with nothing to read. The county's page says "2025 Certified Appraisal Roll
# - Real Property Data Export Files" right next to it.
import relabel as RL                # noqa: E402
_page = ('<div><a href="/f/2025-Gaines-Real-Certified.zip">2025 Certified Appraisal Roll '
         '- Real Property Data Export Files</a>'
         '<a href="/f/icon.zip"><img src="i.png"></a>'
         '<a href="/f/late.zip">2024 DELINQUENT TAX ROLL</a></div>')
_got = RL.labels("https://gainescad.org/data-downloads/", _page)
check(_got.get("https://gainescad.org/f/2025-Gaines-Real-Certified.zip", "").startswith(
      "2025 Certified Appraisal Roll"), "an anchor's text is read off the page")
check("https://gainescad.org/f/icon.zip" not in _got,
      "an anchor holding only an image yields no label, and stays unplaceable")

_lead = {"fetched": ["https://gainescad.org/data-downloads/"],
         "files": [{"url": "https://gainescad.org/f/2025-Gaines-Real-Certified.zip",
                    "text": RL.PLACEHOLDER},
                   {"url": "https://gainescad.org/f/icon.zip", "text": RL.PLACEHOLDER},
                   {"url": "https://gainescad.org/f/never-on-any-page.zip", "text": ""}]}
check(RL.county(_lead, get=lambda u: (200, _page, u)) == 1,
      "only the file the page actually names gains words")
check(_lead["files"][1]["text"] == RL.PLACEHOLDER and _lead["files"][2]["text"] == "",
      "the other two keep what they had — a label is never invented")
check(FK.kind(_lead["files"][0]["url"], _lead["files"][0]["text"]) == "APPRAISAL",
      "and the recovered words are what place the file")


section("a bulk file is looked for where no page links it")
# Dallas, Angelina and Ector publish the same ACT product from three unrelated
# directories under three unrelated names. Eighteen of the twenty-four ACT
# counties came back "nothing published" from a link crawl, which is not the
# same finding.
import acthunt as AH                # noqa: E402
_index = ('<html><title>Index of /trw</title><a href="trwfile.752039.zip">trwfile</a>'
          '<a href="readme.pdf">readme</a></html>')
_r = AH.hunt({"site": "https://x.org/", "fetched": []},
             get=lambda u: (200, _index, u),
             head=lambda u: {"status": 200, "bytes": 91_000_000, "type": "application/zip"})
check(any(f["url"].endswith("trwfile.752039.zip") for f in _r["files"]),
      "a directory listing nobody links still names its files")
check(all(not f["url"].endswith("readme.pdf") for f in _r["files"]),
      "and the file that is not the product is not reported as one")
check(len(_r["tried"]) == len(AH.PAGES) + len(AH.DIRS) + 1,
      "every path asked for is logged — plus the canary — because the value of a miss "
      "is being able to show exactly what was asked for")
_miss = AH.hunt({"site": "https://x.org/", "fetched": []},
                get=lambda u: (404, "", u), head=lambda u: {"status": 404})
check(not _miss["files"] and all(t["status"] == 404 for t in _miss["tried"]),
      "a clean miss is a recorded result, not an absence of one")
_shut = AH.hunt({"site": "https://x.org/", "fetched": []},
                get=lambda u: (403, "", u), head=lambda u: {"status": 403})
check(not _shut["files"], "a host that refuses us is left alone, not worked around")
_soft = AH.hunt({"site": "https://x.org/", "fetched": []},
                get=lambda u: (200, "<html>welcome</html>", u), head=lambda u: {"status": 200})
check(_soft.get("soft404") == ["https://x.org/"],
      "a host that answers 200 to a path that cannot exist is caught by the canary")
check("means nothing" in AH.evidence(_soft, "2026-09-11")[0]["saw"],
      "and its 200s are not recorded as though pages were found")

_ev = AH.evidence(_miss, "2026-09-11")
check(_ev and "404" in _ev[0]["saw"] and "paths requested by name" in _ev[0]["saw"],
      "a miss becomes evidence naming the hosts, the count and the codes seen")
check(len(AH.evidence(_r, "2026-09-11")) > 1 and
      "lead until its bytes are read" in AH.evidence(_r, "2026-09-11")[1]["saw"],
      "and a hit is recorded as a lead, never as a confirmed source")
try:
    AH.hunt({"county": "Nowhere"}, get=lambda u: (200, "", u))
    check(False, "a county with no host to ask refuses instead of reporting nothing found")
except AH.NoHosts:
    check(True, "a county with no host to ask refuses instead of reporting nothing found")


# ============================================================= V2 CONVERSION
# The machinery the eight CONFIRMED_DOWNLOAD counties needed, and the rules it
# must not bend. Every fixture below is BUILT from a published layout — Taylor's
# "True Automation Collection Transfer File Layout", Williamson's "Fixed-Width
# Data Export layout", Midland's own `export_dlqatty` summary report — never cut
# from a real roll.

import reconcile as RCN         # noqa: E402
import zipfile as _zip          # noqa: E402

# --------------------------------------------------- money in documented parts
section("an amount a county publishes in parts")

# Taylor's layout splits every bill's tax into M&O and I&S — the statutory split
# of one taxing unit's rate, not two units — so a unit's balance is the sum.
_TA = {
    "adapter": "fixed_width", "encoding": "latin-1", "implied_decimals": 2,
    "date_format": "MMDDYYYY", "delinquent_rule": "past_due_date_with_balance",
    "property_type_filter": ["R"],
    "columns": {"prop_id": [0, 12], "prop_type_cd": [12, 5], "geo_id": [17, 50],
                "entity_cd": [784, 5], "entity_tax_yr": [789, 4],
                "effective_due_dt": [835, 25],
                "base_mno": [860, 16], "base_ins": [876, 16],
                "base_mno_due": [892, 16], "base_ins_due": [908, 16]},
    "fields": {"account": "geo_id", "property_id": "prop_id", "property_type": "prop_type_cd",
               "tax_year": "entity_tax_yr", "taxing_unit": "entity_cd",
               "due_date": "effective_due_dt",
               "original_levy": ["base_mno", "base_ins"],
               "base_tax": ["base_mno_due", "base_ins_due"]},
}


def _ta_line(*, prop="000000010002", ptype="R", geo="19500016800", ent="GTA", yr="2024",
             due="01312025", mno="0000000000007037", ins="0000000000000474",
             mno_due="0000000000001454", ins_due="0000000000000098", length=1457):
    """One 1,457-byte record written at the vendor's documented offsets."""
    line = [" "] * length
    def put(at, text):
        line[at:at + len(text)] = list(text)
    put(0, prop.ljust(12)); put(12, ptype.ljust(5)); put(17, geo.ljust(50))
    put(784, ent.ljust(5)); put(789, yr); put(835, due.ljust(25))
    put(860, mno); put(876, ins); put(892, mno_due); put(908, ins_due)
    return "".join(line)[:length]


_recs, _rej, _exc = A.rows_to_records(
    [A.fixed_width_dicts(_ta_line(), _TA, 0)[0]], _TA,
    county="Taylor", county_fips="48441", source={"source_name": "x"})
check(len(_recs) == 1 and not _rej, "a record written at the published offsets parses")
check(_recs[0].base_tax_due == Decimal("15.52"),
      "the balance is M&O + I&S ($14.54 + $0.98), not one half of it")
check(_recs[0].original_levy == Decimal("75.11"),
      "and the ORIGINAL levy is its own number ($70.37 + $4.74), not the balance")
check(_recs[0].total_due is None,
      "a file that publishes no total gets no total — summing the parts would invent one")
check(_recs[0].delinquent_status == S.STATUS_DELINQUENT and _recs[0].delinquency_date == "2025-01-31",
      "a due date the county documents as past, plus a balance, establishes delinquency")

_p = S.summarise("19500016800", "Taylor", "48441", _recs)
check(not hasattr(_p, "original_levy"),
      "ParcelDelinquency HAS NO SLOT for an original levy — a levy is not a debt")
check(_p.total_base_tax_due == Decimal("15.52") and _p.total_amount_due is None,
      "and the parcel's totals carry the balance only; the levy is nowhere in them")
check(S.carries_pii(_p) == set(), "the wall still holds on the new field path")

# A component whose siblings are absent is still absent.
_blank = A.fixed_width_dicts(_ta_line(mno=" " * 16, ins=" " * 16), _TA, 0)[0]
_r2, _, _ = A.rows_to_records([_blank], _TA, county="Taylor", county_fips="48441",
                              source={"source_name": "x"})
check(_r2[0].original_levy is None,
      "a field whose every component is blank is None, not $0.00 — zero reads as a paid bill")

# Only money may be summed.
try:
    A.check_config(dict(_TA, fields=dict(_TA["fields"], account=["geo_id", "prop_id"])))
    _ok = False
except ValueError as e:
    _ok = "money" in str(e)
check(_ok, "adding up two identifier columns is refused — summing is arithmetic the county defined, "
           "and only about money")

# --------------------------------------------------------- malformed records
section("records that are not records")
_short = _ta_line(length=1400)
_ctr = {"lines": 0, "bad_length": 0}
check(list(ST._rows([_short], dict(_TA, record_length=1457), _ctr)) == [] and _ctr["bad_length"] == 1,
      "a wrong-length line is COUNTED as a reject, never parsed at the wrong offsets")
_ctr2 = {"lines": 0, "bad_length": 0}
check(len(list(ST._rows([_ta_line()], dict(_TA, record_length=1457), _ctr2))) == 1
      and _ctr2["bad_length"] == 0, "and a right-length line passes the same gate")

_junk = A.fixed_width_dicts(_ta_line(mno_due="000000000ABCDEF"), _TA, 0)[0]
_r3, _rej3, _ = A.rows_to_records([_junk], _TA, county="Taylor", county_fips="48441",
                                  source={"source_name": "x"})
check(not _r3 and len(_rej3) == 1,
      "a money cell that is not a number REJECTS the row rather than becoming zero")

_future = A.fixed_width_dicts(_ta_line(yr="9999"), _TA, 0)[0]
_r4, _, _ = A.rows_to_records([_future], _TA, county="Taylor", county_fips="48441",
                              source={"source_name": "x"}, this_year=2026)
check(_r4[0].tax_year is None, "a sentinel year of 9999 is not a tax year")

_baddate = A.fixed_width_dicts(_ta_line(due="13322025"), _TA, 0)[0]
_r5, _, _ = A.rows_to_records([_baddate], _TA, county="Taylor", county_fips="48441",
                              source={"source_name": "x"})
check(_r5[0].delinquency_date is None and _r5[0].delinquent_status == S.STATUS_UNKNOWN,
      "an impossible date is None, and with no date the due-date rule establishes NOTHING")

# ------------------------------------------------------- property-type gating
section("what is real property, asked before anything else")
_mineral = A.fixed_width_dicts(_ta_line(ptype="MN", geo=" " * 50), _TA, 0)[0]
_r6, _rej6, _exc6 = A.rows_to_records([_mineral], _TA, county="Taylor", county_fips="48441",
                                      source={"source_name": "x"})
check(not _r6 and not _rej6 and len(_exc6) == 1,
      "a mineral row with no geo id is EXCLUDED BY DESIGN, not counted as a parse failure — "
      "a reject rate is a statement about the parser, not about the county")
_realblank = A.fixed_width_dicts(_ta_line(ptype="R", geo=" " * 50), _TA, 0)[0]
_r7, _rej7, _ = A.rows_to_records([_realblank], _TA, county="Taylor", county_fips="48441",
                                  source={"source_name": "x"})
check(not _r7 and len(_rej7) == 1,
      "...while a REAL-property row with no account is still a reject, because that one is wrong")

# ------------------------------------------------------------- reconciliation
section("the county's own control totals")


def _ta_zip(path, lines, totals):
    with _zip.ZipFile(path, "w") as z:
        z.writestr("coll_dat.txt", "\r\n".join(lines) + "\r\n")
        z.writestr("coll_tot.txt", "\r\n".join(totals) + "\r\n")


def _ta_total(eid="000000000025", cd="GTA", yr="2024", n=2,
              mno="0000000000014074", ins="0000000000000948",
              mno_due="0000000000002908", ins_due="0000000000000196"):
    """One 98-byte totals line at the vendor's documented widths."""
    return (eid + cd.ljust(5) + str(yr).zfill(5) + str(n).zfill(12) + mno + ins + mno_due + ins_due)


_RC = dict(_TA, record_length=1457, zip_member="coll_dat.txt",
           reconcile={"kind": "true_automation_collections",
                      "data_member": "coll_dat.txt", "totals_member": "coll_tot.txt"})
_zpath = os.path.join(_TMP, "taylor.zip")
_ta_zip(_zpath, [_ta_line(), _ta_line()], [_ta_total()])
_rc = RCN.check(_zpath, _RC)
check(_rc["ok"] and _rc["keys"] == 1 and _rc["mismatched"] == 0,
      "two records sum to the totals line the county shipped beside them")

# The whole point: a config reading one byte to the left must FAIL here.
_shifted = dict(_RC, columns=dict(_RC["columns"], base_mno_due=[891, 16]))
_rc_bad = RCN.check(_zpath, _shifted)
check(not _rc_bad["ok"] and _rc_bad["mismatched"] == 1,
      "an offset off by ONE BYTE breaks the reconciliation — this is a layout proof, "
      "not a plausibility check")
check(any(f["severity"] == "FAIL" for f in V.reconciliation_findings(_rc_bad)),
      "and a broken reconciliation FAILS the run: if the offsets are wrong, every amount is")
check(V.reconciliation_findings(_rc) == [], "a clean reconciliation adds no finding at all")
check(V.reconciliation_findings(None) == [],
      "a county that ships no totals is not penalised for it")
try:
    RCN.check(_zpath, dict(_RC, reconcile={"kind": "no_such_reconciler"}))
    _ok = False
except ValueError:
    _ok = True
check(_ok, "a reconciler name this module does not implement RAISES — a typo that silently "
           "skipped the strongest check in the file is the worst kind of pass")

# Two spellings Williamson's export uses that the parser did not read.
section("Williamson's date and money spellings")
check(A._ymd("01/01/18", "MMDDYY") == "2018-01-01" and A._ymd("03/15/98", "MMDDYY") == "1998-03-15"
      and A._ymd("06/02/26", "MMDDYY") == "2026-06-02" and A._ymd("01/01/2018", "MMDDYY") is None,
      "a six-digit MM/DD/YY date reads with a century pivot, and an eight-digit one under that format is refused, not guessed")
_dfr = A.rows_to_records([{"acct": "R1", "yr": "2024", "ds": "01/01/18", "due": "0000001892", "__line__": "1"}],
                         {"adapter": "csv", "date_format": "MMDDYY", "implied_decimals": 2,
                          "fields": {"account": "acct", "tax_year": "yr", "deferred_flag": "ds", "base_tax": "due"},
                          "flag_nonempty": ["deferred_flag"], "delinquent_rule": "prior_year_with_balance",
                          "current_tax_year": 2026},
                         county="Williamson", county_fips="48491", source={"path": "x"})[0]
check(_dfr and _dfr[0].delinquent_status == S.STATUS_DEFERRED and _dfr[0].deferred_status is True,
      "a deferral start written as MM/DD/YY sets the deferral — under MMDDYYYY it was nulled and 12,603 deferred "
      "accounts would have read as plain delinquencies")
check(N.parse_implied_decimal("000000-001", 2, field="x") == Decimal("-0.01")
      and N.parse_implied_decimal("0000001892", 2, field="x") == Decimal("18.92"),
      "a sign written inside the zero padding is the vendor's negative, not a parse failure")

# Williamson's in-file totals and record count.
_W = {
    "adapter": "fixed_width", "encoding": "latin-1", "record_length": 1038,
    "record_type": {"at": 887, "data": "2"},
    "columns": {"entity": [0, 5], "prop_id": [15, 10], "tax_mno": [546, 10], "tax_ins": [556, 10]},
    "fields": {"account": "prop_id", "taxing_unit": "entity",
               "original_levy": ["tax_mno", "tax_ins"]},
    "reconcile": {"kind": "true_automation_fixed_export"},
}


def _w_line(ent="RFM", pid="R527983", mno="0000001892", ins="0000001387"):
    line = [" "] * 1038
    def put(at, t): line[at:at + len(t)] = list(t)
    put(0, ent.ljust(5)); put(15, pid.ljust(10)); put(546, mno); put(556, ins); put(887, "2")
    return "".join(line)


# The real file, not the layout: the TOTALS line ends with a lone "3" block
# (the record-type byte, written after the entities rather than at position
# 768), the count lines are padded to the data width, and a data row can carry
# a "4" at the column where the count line keeps its marker — "R527948" does.
# The first reconciler dropped 9,721 of Williamson's 105,532 rows on that byte.
_w_totals = "TOTALS " + "RFM  " + "000000000003784" + "000000000002774" + "000000000006558" + "3".ljust(50)
_w_count = ("2".ljust(10) + "2".rjust(10) + "4").ljust(1038)
_wpath = os.path.join(_TMP, "wilco.txt")
with open(_wpath, "w", encoding="latin-1") as fh:
    fh.write("\r\n".join([_w_line(pid="R527948"), _w_line(), _w_totals, _w_count]) + "\r\n")
_wrc = RCN.check(_wpath, _W)
check(_wrc["ok"], "Williamson's record-type-3 entity totals reconcile against its type-2 rows")
check(_wrc.get("stated_record_count") == 2 and _wrc.get("read_record_count") == 2,
      "and its record-type-4 line states a row count that is checked, not trusted — and a data "
      "row with a '4' where the count line keeps its marker is still a data row")
check(all(k[0] != "3" for k in (_wrc.get("detail") or []) for k in [(k.get("key"),)]) and _wrc["keys"] == 1,
      "the lone record-type byte after the entity blocks is not an entity")
with open(_wpath, "w", encoding="latin-1") as fh:
    fh.write("\r\n".join([_w_line(), _w_totals, _w_count]) + "\r\n")
check(not RCN.check(_wpath, _W)["ok"],
      "a file one record short of what its own count line claims does not reconcile")

# The export_dlqatty family ships no totals file; it ships the arithmetic.
_DQ = {"adapter": "csv", "encoding": "latin-1", "account_prefix_filter": ["R"],
       "fields": {"account": "id"},
       "reconcile": {"kind": "levy_equals_value_times_rate", "value": "txbl",
                     "rate": "rate", "tax": "tax", "min_agreement": 0.95}}
_dq = os.path.join(_TMP, "dlqatty.csv")
with open(_dq, "w", encoding="utf-8", newline="") as fh:
    w = _csv.writer(fh)
    w.writerow(["id", "txbl", "rate", "tax"])
    for _ in range(20):
        w.writerow(["R00001", "50000", "0.00341882", "170.94"])
    w.writerow(["R00002", "0", "0.00341882", "62.62"])       # value not carried forward
    w.writerow(["P00003", "50000", "0.00341882", "99999.99"])  # personal property, not ours
_dqr = RCN.check(_dq, _DQ)
check(_dqr["ok"] and _dqr["keys"] == 20 and _dqr["rows_without_a_taxable_value"] == 1,
      "the published tax recomputes from the published value and rate; rows carrying no value "
      "are reported, not failed; and a personal-property row is not ours to check")
with open(_dq, "a", encoding="utf-8", newline="") as fh:
    for _ in range(20):
        _csv.writer(fh).writerow(["R00004", "50000", "0.00341882", "17.09"])
check(not RCN.check(_dq, _DQ)["ok"],
      "and a file where half the rows do not recompute fails rather than being averaged away")

# ------------------------------------------------------------------ freshness
section("a source that has stopped moving")
from datetime import date as _date      # noqa: E402
check(V.freshness_findings("2026-09-01", 21, today=_date(2026, 9, 12)) == [],
      "a file inside its own cadence says nothing")
_f = V.freshness_findings("2026-01-01", 21, today=_date(2026, 9, 12))
check(len(_f) == 1 and _f[0]["severity"] == "WARN",
      "a file long past it WARNS — the old data is still true as of its own date")
check(V.freshness_findings(None, 21)[0]["severity"] == "WARN",
      "and a run that cannot say how old its source is is warned about too")
check(V.freshness_findings("2026-01-01", None) == [],
      "a county that has declared no cadence is not judged against one")

# --------------------------------------------------------- the latest link
section("a county whose file name carries its own date")
check(C._as_date({"d": "11", "m": "Sep", "y": "26"}) == _date(2026, 9, 11),
      "11Sep26 is 2026, not 1926 — reading it as 1926 makes the newest file the oldest")
check(C._as_date({"m": "9", "d": "8", "y": "2026"}) == _date(2026, 9, 8), "and 9-8-2026 too")
check(C._as_date({"d": "31", "m": "02", "y": "26"}) is None, "31 February is not a date")
check(C._as_date({"d": "11", "y": "26"}) is None, "a pattern missing a group yields no date")

# A county whose link carries a running number and no date (Dallas:
# trwfile.752447.zip). The highest number is the newest file; the date is
# not invented from it. A page with only date-less links under a date
# pattern chooses nothing, and a pattern with no ordering group is refused.
_page = ('<a href="/Assets/uploads/docs/tax/trw/trwfile.441510_SampleFile.zip">sample</a>'
         '<a href="https://www.dallascounty.org/Assets/uploads/docs/tax/trw/trwfile.752039.zip">old</a>'
         '<a href="https://www.dallascounty.org/Assets/uploads/docs/tax/trw/trwfile.752447.zip">CLICK HERE</a>')
_seq = C.latest_link("https://www.dallascounty.org/departments/tax/tax-roll.php",
                     r"trwfile\.(?P<n>\d+)\.zip$", html=_page)
check(_seq["ok"] and _seq["url"].endswith("trwfile.752447.zip") and _seq["sequence"] == 752447,
      "under a sequence pattern the highest number wins")
check(_seq["source_date"] is None, "and no date is invented from a sequence number")
check(_seq["candidates"] == 2, "the sample file, whose name is not a plain sequence, is not a candidate")
_dated = C.latest_link("https://x/", r"trwfile\.(?P<y>\d{4})(?P<m>\d{2})(?P<d>\d{2})\.zip", html=_page)
check(not _dated["ok"] and "readable date" in _dated["error"],
      "a date pattern over date-less links chooses nothing and says why")
_none = C.latest_link("https://x/", r"trwfile\.\d+\.zip", html=_page)
check(not _none["ok"] and "neither" in _none["error"], "a pattern with no ordering group is refused, not guessed")

# The date the county wrote INSIDE the archive. Dallas's member is
# flat404.DALLASCOUNTY.20260908.752039; that date is the run's source_date.
import zipfile as _zf                      # noqa: E402
_zp = os.path.join(_TMP, "trwfile.752447.zip")
with _zf.ZipFile(_zp, "w") as _z:
    _z.writestr("usr2/spool/act/Important_Read_Me.DALLASCOUNTY.752447", "read me")
    _z.writestr("usr2/spool/act/flat404.DALLASCOUNTY.20260908.752447", "x" * 534)
    _z.writestr("usr2/spool/act/tcs404p.DALLASCOUNTY.20260908.752447", "summary")
_md = C.member_date(_zp, r"flat404\.DALLASCOUNTY\.(?P<y>\d{4})(?P<m>\d{2})(?P<d>\d{2})")
check(_md["ok"] and _md["source_date"] == "2026-09-08" and _md["member"].endswith("20260908.752447"),
      "the source date is read from the member the county dated")
check(not C.member_date(_zp, r"nothing_like_this")["ok"], "a member pattern that matches nothing yields no date")
_plain = os.path.join(_TMP, "plain.txt")
open(_plain, "w").write("not a zip")
check(not C.member_date(_plain, r"(?P<y>\d{4})")["ok"], "a plain file has no member names to date")

# ----------------------------------------------------------- streaming shapes
section("the fold reads whatever shape the county publishes")
_c = {"lines": 0, "bad_length": 0}
check(len(list(ST.rows_of(_dq, {"adapter": "csv", "encoding": "utf-8"}, _c))) == 42
      and _c["lines"] == 42,
      "a delimited file streams row by row rather than being materialised whole")
_c2 = {"lines": 0, "bad_length": 0}
check(len(list(ST.rows_of(_zpath, dict(_TA, record_length=1457), _c2, member="coll_dat.txt"))) == 2,
      "a fixed-width member inside a zip streams without the zip ever being extracted")
try:
    list(ST.rows_of(_dq, {"adapter": "html_table"}, {"lines": 0, "bad_length": 0}))
    _ok = False
except ValueError:
    _ok = True
check(_ok, "and a shape the fold has no reader for says so instead of yielding nothing")

# ------------------------------------------------ semantics that must not move
section("what a balance is not")
_nodate = dict(_TA)
_r8, _, _ = A.rows_to_records([A.fixed_width_dicts(_ta_line(due=" " * 8), _TA, 0)[0]], _nodate,
                              county="Taylor", county_fips="48441", source={"source_name": "x"})
check(_r8[0].base_tax_due == Decimal("15.52") and _r8[0].delinquent_status == S.STATUS_UNKNOWN,
      "a nonzero balance with no county statement behind it is UNKNOWN, not DELINQUENT")
check(not _r8[0].reaches_parcel(),
      "and an UNKNOWN record reaches no parcel — the whole point of the quarantine")
_poss = dict(_TA, suit_evidence="possible", flag_nonempty=["suit_flag"],
             columns=dict(_TA["columns"], suit_num=[934, 50]),
             fields=dict(_TA["fields"], suit_flag="suit_num"))
_line = list(_ta_line()); _line[934:934 + 6] = list("C12345"); _line = "".join(_line)
_r9, _, _ = A.rows_to_records([A.fixed_width_dicts(_line, _poss, 0)[0]], _poss,
                              county="Taylor", county_fips="48441", source={"source_name": "x"})
check(_r9[0].tax_suit_evidence == S.SUIT_POSSIBLE and _r9[0].tax_suit_status is False
      and _r9[0].delinquent_status == S.STATUS_DELINQUENT,
      "a cause number alone is POSSIBLE and never becomes DELINQUENT_TAX_SUIT")

# --------------------------------------------------- the configs as shipped
section("every county config this layer ships can mean what it says")
_reg = R.load()
for _name, _c in sorted(_reg.items()):
    _ing = _c.get("ingestion") or {}
    if not _ing:
        continue
    try:
        A.check_config(_ing)
        _ok = True
    except ValueError as e:
        _ok = False
        print(f"        {_name}: {e}")
    check(_ok, f"{_name}'s ingestion config is coherent")
    _rk = (_ing.get("reconcile") or {}).get("kind")
    if _rk:
        check(_rk in RCN.RECONCILERS, f"{_name} names a reconciler that exists ({_rk})")
    _lt = _ing.get("latest") or {}
    if _lt:
        import re as _re
        def _full_date(pattern):
            g = set(_re.compile(pattern).groupindex)
            return bool(g & {"y", "yr", "year"}) and bool(g & {"m", "mon", "month"}) and bool(g & {"d", "day"})
        _groups = set(_re.compile(_lt["match"]).groupindex)
        if "n" in _groups and not (_groups & {"y", "yr", "year"}):
            # A link ordered by a running number must get its date from
            # somewhere the county wrote one — never from the number.
            check(bool(_ing.get("source_date_member")) and _full_date(_ing["source_date_member"]),
                  f"{_name}'s sequence-ordered link reads a full date from a named archive member")
        else:
            check(_full_date(_lt["match"]), f"{_name}'s latest-link pattern captures a full date")




_xd = tempfile.mkdtemp()
_xp = RQ.generate_crosswalk("Kendall", "48259", district="Kendall Appraisal District", collector="Kendall County Tax Office",
                            sample_account="12345", sample_parcel="1-0931-0284-0010", directory=_xd)
_xt = open(_xp, encoding="utf-8").read()
check(_xp.endswith("kendall_cad_account_crosswalk_request.txt") and "NOT SENT" in _xt and "Property ID" in _xt
      and "Geographic ID" in _xt and "1-0931-0284-0010" in _xt and "EXISTING RECORDS" in _xt and "Owner names" in _xt,
      "a crosswalk request asks the DISTRICT for its existing roll export's two identifiers, is marked NOT SENT, and asks for no owner data")


# ------------------------------------------------- the master roll's denominator
section("a county's master roll says which accounts could ever name a parcel")
_xw = M.Crosswalk({"00000000001": "P1"}, "EXACT", real_accounts=["00000000001", "00000000002"])
_r_map, _r_real, _r_min = (mk(source_account_number=a, tax_year=2022, taxing_unit_name="COUNTY", base_tax_due=Decimal("10"),
                              total_due=Decimal("12"), delinquent_status=S.STATUS_DELINQUENT) for a in ("00000000001", "00000000002", "00000000003"))
for _r in (_r_map, _r_real, _r_min):
    _r.normalized_account_number = _r.source_account_number
_keep, _out = M.split_by_master([_r_map, _r_real, _r_min], _xw, "Test")
check([r.source_account_number for r in _keep] == ["00000000001", "00000000002"] and [r.source_account_number for r in _out] == ["00000000003"],
      "an account in the map or on the real-property roll is kept; a mineral or personal account is EXCLUDED before matching, not left as unmatched")
_keep2, _out2 = M.split_by_master([_r_map, _r_real, _r_min], M.Crosswalk({"00000000001": "P1"}), "Test")
check(len(_keep2) == 3 and not _out2, "a crosswalk with no master roll keeps every record — nothing is excluded on a guess")
_keep3, _out3 = M.split_by_master([_r_min], None, "Test")
check(_keep3 == [_r_min] and not _out3, "...and no crosswalk at all keeps every record")
_cd = tempfile.mkdtemp()
json.dump({"county": "Zzz", "confidence": "EXACT", "map": {"00000000001": "P1"}, "real_accounts": ["00000000001", "00000000002"],
           "stats": {}}, open(os.path.join(_cd, "Zzz.json"), "w"))
_lx = M.load_crosswalk("Zzz", _cd)
check(_lx.real_accounts == frozenset({"00000000001", "00000000002"}) and _lx["00000000001"] == "P1" and _lx.confidence == "EXACT",
      "the crosswalk file carries the master roll's real accounts and the loader reads them")
check(M.load_crosswalk("Zzy", _cd).real_accounts is None, "a crosswalk written without a master roll has none")
# the collapse test compares rows READ: the run that first excludes 10 million non-parcel rows reads the same bytes
_qa = V.check_run("Test", good, [], {"match_rate": 1.0, "attached": 1, "unmatched": 0, "ambiguous": 0, "excluded_not_real_by_master": 41999},
                  previous={"parsed_record_count": 42000, "source_record_count": 42000, "sum_total_due": "120"})
check(not any("collapsed" in f["message"] for f in _qa["findings"]) and _qa["excluded_not_real_by_master"] == 41999,
      "42,000 rows read last week and 42,000 read this week is not a collapse, however many the master roll now excludes; the exclusion is on the report")
_qa = V.check_run("Test", good, [], {"match_rate": 1.0, "attached": 1, "unmatched": 0, "ambiguous": 0},
                  previous={"parsed_record_count": 42000, "source_record_count": 42000, "sum_total_due": "120"})
check(not _qa["publishable"] and any("collapsed" in f["message"] for f in _qa["findings"]),
      "...and one row read against 42,000 read last week still FAILS")


import crosswalk as XW
_tad_d = tempfile.mkdtemp(); _tad_p = os.path.join(_tad_d, "Tarrant.taxroll.json")
json.dump({"_meta": {"source": "tad.org PropertyData_2025", "source_sha256": "abc", "as_of": "2026-06-06"},
           "14437-2-1": {"acct": "00000051"}, "14437-5-1": {"acct": ["00000140", "06698913"], "accounts": 2},
           "14437-9-9": {"acct": "00000051"}, "14437-7-7": {"acct": "n/a"}}, open(_tad_p, "w"))
_tad, _tst = XW.tad_accounts(_tad_p)
check(_tad == {"00000000140": "14437-5-1", "00006698913": "14437-5-1"} and _tst["ambiguous_dropped"] == 1 and _tst["district_accounts"] == 2
      and _tst["sha256"] == "abc",
      "the district's table: accounts zero-filled to the tax office's 11 digits, a co-tenancy's two accounts both to one parcel, an account "
      "printed under two parcels names neither, a non-numeric account skipped, and the export's digest carried")
check(XW.tad_accounts(os.path.join(_tad_d, "nope.json")) == ({}, {"present": False}), "no district export on hand: an empty table that says so, never a guess")


# a total the config no longer maps is not a collapsed balance
_qa_nt = V.check_run("Test", [mk(source_account_number="R1", tax_year=2022, taxing_unit_name="COUNTY", base_tax_due=Decimal("100"),
                                total_due=None, delinquent_status=S.STATUS_DELINQUENT, match_confidence=S.MATCH_EXACT)], [],
                     {"match_rate": 1.0, "attached": 1, "unmatched": 0, "ambiguous": 0}, previous={"parsed_record_count": 1, "sum_total_due": "35882930.27"})
check(_qa_nt["publishable"] and any("not compared" in f["message"] and f["severity"] == "WARN" for f in _qa_nt["findings"]),
      "a run whose config maps no total is NOT failed against a previous run's total read under an earlier mapping — it is named and the base is compared")
# identical bytes under an earlier date are the same snapshot
_rd = tempfile.mkdtemp(); _cty = os.path.join(_rd, "48001"); os.makedirs(os.path.join(_cty, "2026-09-10"))
open(os.path.join(_cty, "2026-09-10", "roll.zip"), "wb").write(b"same bytes")
import hashlib as _hl
_hit = C._same_bytes_any_day(_cty, _hl.sha256(b"same bytes").hexdigest(), len(b"same bytes"))
check(_hit and _hit.endswith(os.path.join("2026-09-10", "roll.zip")) and C._same_bytes_any_day(_cty, "00" * 32, 10) is None,
      "a fetch whose bytes already sit under an earlier date reuses that file; different bytes do not")

# ------------------------------------------------------------ the seven counts
section("seven counts, kept apart: no stage is inferred from the one before it")
import tempfile as _tf
_td = _tf.mkdtemp()
_cad, _rep, _ix = (os.path.join(_td, d) for d in ("cad_local", "reports", "index"))
for _d in (_cad, _rep):
    os.makedirs(_d)
_reg = R.seed()
def _conf(name, status, **ing):
    _reg[name] = dict(_reg[name], research_status=status, evidence=[{"url": "http://x", "saw": "a delinquent roll"}],
                      last_verified="2026-09-01", ingestion=ing or None)
_conf("Anderson", "CONFIRMED_AUTOMATED", max_age_days=60)          # bytes, QA, reconciled, published, in the index
_conf("Andrews", "CONFIRMED_DOWNLOAD")                              # bytes on hand, never parsed
_conf("Angelina", "CONFIRMED_PORTAL")                               # a route, nothing acquired
_conf("Archer", "CONFIRMED_AUTOMATED", max_age_days=30)            # ingested and STALE
_reg["Armstrong"] = dict(_reg["Armstrong"], research_status="RECORDS_REQUEST_REQUIRED", records_request_required=True,
                         evidence=[{"url": "http://x", "saw": "nothing electronic"}], last_verified="2026-09-01")
_fips = {n: _reg[n]["county_fips"] for n in ("Anderson", "Andrews", "Archer")}
_led = {"Anderson": {"latest_successful_at": "2026-09-10T00:00:00+00:00", "latest_attempt_status": "ok"},
        "Archer": {"latest_successful_at": "2026-07-01T00:00:00+00:00", "latest_attempt_status": "failed", "latest_attempt_error": "HTTP 503"}}
os.makedirs(os.path.join(_cad, "raw", "tax_delinquency", _fips["Andrews"], "2026-09-01"))
open(os.path.join(_cad, "raw", "tax_delinquency", _fips["Andrews"], "2026-09-01", "roll.zip"), "w").write("x")
json.dump({"parsed_record_count": 10, "attached": 8, "publishable": True, "source_date": "2026-09-08", "checked_at": "2026-09-14",
           "reconciliation": {"ok": True, "kind": "t"}}, open(os.path.join(_rep, f"{_fips['Anderson']}_qa.json"), "w"))
json.dump({"parsed_record_count": 10, "attached": 8, "publishable": True, "source_date": "2026-07-01", "checked_at": "2026-09-14",
           "reconciliation": None}, open(os.path.join(_rep, f"{_fips['Archer']}_qa.json"), "w"))
from datetime import date as _pcdate
_today = _pcdate(2026, 9, 14)
pc = R.pipeline_counts(_reg, cad_dir=_cad, reports_dir=_rep, index_dir=_ix, ledger=_led, today=_today)
c = pc["counts"]
check(c["researched"] == 5 and c["acquisition_verified"] == 4 and c["acquired"] == 3 and c["ingested"] == 2
      and c["reconciled"] == 1 and c["linkage_verified"] == 2 and c["available_in_acre"] == 0 and c["waiting"] == 2,
      f"5 researched, 4 with a verified route, 3 with bytes, 2 ingested, 1 reconciled, 2 linked, 0 in ACRE, 2 waiting — {c}")
check(pc["measured"]["available_in_acre"] is False and pc["measured"]["acquired"] is True,
      "with no index on disk the ACRE count is reported as NOT MEASURED, never as zero counties")
b = pc["by_county"]
check(b["Angelina"]["acquisition_verified"] and not b["Angelina"]["acquired"],
      "a per-account portal is a verified route and NOT acquired data")
check(b["Andrews"]["acquired"] and not b["Andrews"]["ingested"],
      "retained bytes under raw/<fips>/ count as acquired without a ledger entry, and are not ingested until a QA report exists")
check(b["Archer"]["ingested"] and b["Archer"]["linkage_verified"] and not b["Archer"]["reconciled"]
      and b["Archer"]["waiting"] and "75 days old against a 30-day limit" in b["Archer"]["waiting_why"]
      and "last fetch failed" in b["Archer"]["waiting_why"],
      "a county can be ingested, linked, unreconciled AND waiting at once: staleness and a failed fetch are named, not folded into status")
check(b["Archer"]["freshness"] == {"source_date": "2026-07-01", "days_old": 75, "max_age_days": 30, "stale": True,
                                    "last_fetch": "2026-07-01T00:00:00+00:00", "last_attempt": "failed", "qa_checked_at": "2026-09-14"},
      "freshness travels beside status with the source date, its age, the limit and the last fetch")
check(b["Armstrong"]["waiting"] and "records request" in b["Armstrong"]["waiting_why"] and not b["Armstrong"]["acquisition_verified"],
      "RECORDS_REQUEST_REQUIRED is waiting and has no verified acquisition route")
check(b["Anderson"]["freshness"]["stale"] is False and not b["Anderson"]["waiting"], "a 6-day-old file under a 60-day limit is fresh and not waiting")
# the chain to the customer: artifact -> county file -> index, in that order of age, and the stamp actually in the index
_art = os.path.join(_cad, "Anderson.delinquency.json"); _cf = os.path.join(_cad, "Anderson.json"); _ixf = os.path.join(_ix, "Anderson.parquet")
json.dump({"_meta": {"county_fips": _fips["Anderson"]}, "parcels": {}}, open(_art, "w"))
ok, why = R.available_in_acre("Anderson", _cad, _ix)
check(not ok and "no county file" in why, "no county file: not available, and the reason says which link is missing")
open(_cf, "w").write("{}"); os.utime(_cf, (1_000, 1_000)); os.utime(_art, (2_000, 2_000))
ok, why = R.available_in_acre("Anderson", _cad, _ix)
check(not ok and "no index" in why, "no index: not available")
os.makedirs(_ix)
import duckdb as _dk
_dk.connect().execute(f"copy (select 'A1' as apn, cast(null as varchar) as \"{R.DELINQUENCY_INDEX_COLUMN}\") to '{_ixf}' (format parquet)")
os.utime(_ixf, (3_000, 3_000))
ok, why = R.available_in_acre("Anderson", _cad, _ix)
check(not ok and "predates the artifact" in why and "delinquency_bulk" in why,
      "county file older than the artifact: the pass has not run, and the remedy is named")
os.utime(_cf, (2_500, 2_500)); os.utime(_ixf, (2_400, 2_400))
ok, why = R.available_in_acre("Anderson", _cad, _ix)
check(not ok and "index predates the county file" in why and "--stale" in why,
      "index older than the county file: a search answers from before the stamp, and the remedy is named")
os.utime(_ixf, (3_000, 3_000))
ok, why = R.available_in_acre("Anderson", _cad, _ix)
check(not ok and "every parcel is null" in why, "ages in order but no parcel stamped in the index: still not available")
_dk.connect().execute(f"copy (select 'A1' as apn, 'Anderson County Tax Office, file of 2026-09-08' as \"{R.DELINQUENCY_INDEX_COLUMN}\") to '{_ixf}' (format parquet)")
os.utime(_ixf, (3_000, 3_000))
ok, why = R.available_in_acre("Anderson", _cad, _ix)
check(ok and "1 parcels carry" in why, "artifact, then county file, then index, and the stamp in the index: available in ACRE")
pc = R.pipeline_counts(_reg, cad_dir=_cad, reports_dir=_rep, index_dir=_ix, ledger=_led, today=_today)
check(pc["counts"]["available_in_acre"] == 1 and pc["measured"]["available_in_acre"] is True,
      "...and the statewide count is now 1, measured")
check(set(R.STAGES) == set(R.STAGE_MEANS) and all(R.STAGE_MEANS[k] for k in R.STAGES), "every stage says what it means")

# ------------------------------------------------------- the tax-sale list
section("the tax-sale list is a signal about the parcels it names, never a roll")
import salelist as SLS
import validate as V2
import duckdb as _dk2
_sd = _tf.mkdtemp()
_scad, _srep, _six = (os.path.join(_sd, d) for d in ("cad_local", "reports", "index"))
for _d in (_scad, _srep, _six):
    os.makedirs(_d)
_sreg = R.seed()
_sreg["Anderson"] = dict(_sreg["Anderson"], research_status="RECORDS_REQUEST_REQUIRED", records_request_required=True,
                         evidence=[{"url": "http://x", "saw": "nothing electronic"}], last_verified="2026-09-01",
                         account_identifier="the collector's account is the appraisal district's geo id, the same key ACRE's apn carries")
_sfips = _sreg["Anderson"]["county_fips"]
# a county index: six parcels with centroids; the apn IS the collector's account here
_pts = {"A1": (31.60, -95.85), "A2": (31.61, -95.86), "A3": (31.62, -95.87), "A4": (31.63, -95.88), "A5": (31.64, -95.89), "A6": (31.90, -95.50)}
_pts.update({f"A{i}": (31.65 + i * 0.01, -95.80) for i in range(7, 31)})     # 24 more parcels for the partial-coverage case
_dk2.connect().execute("copy (select * from (values " + ", ".join(f"('{k}', {la}, {lo})" for k, (la, lo) in _pts.items())
                       + ') t(apn, "location.lat", "location.lon")) to \'' + os.path.join(_six, "Anderson.parquet") + "' (format parquet)")
def _row(uid, acct, kind="SALE", status="Scheduled for Auction", lat=None, lon=None, when="2026-10-06T10:00:00", county="ANDERSON COUNTY"):
    return {"uid": uid, "state": "TX", "county": county, "cause_nbr": f"C-{uid}", "sale_type": kind, "status": status,
            "account_nbr": acct, "sale_date": when if kind in ("SALE", "RESALE") else None, "minimum_bid": "609.56", "value": "3584.00",
            "geometry": {"type": "Point", "coordinates": [lon, lat]} if lat is not None else None}
_src = {"source_name": SLS.SOURCE_NAME, "source_url": "https://taxsales.lgbs.com/api/property_sales/?area=TX", "source_date": "2026-09-14",
        "retrieved_at": "2026-09-14T15:00:00+00:00", "sha256": "abc", "path": "/raw/lgbs/2026-09-14", "parser": SLS.PARSER}
_rows = [_row(1, "A1", lat=31.60, lon=-95.85),
         _row(2, "A2", "STRUCK OFF", "Available for Future Sale", lat=31.61, lon=-95.86),
         _row(3, "A3", "FUTURE SALE", "Available for Future Sale", lat=31.62, lon=-95.87),
         _row(4, "A4", "RESALE", "Scheduled for Online Auction", lat=31.63, lon=-95.88),
         _row(5, "A5", "SALE", "Cancelled", lat=31.64, lon=-95.89),
         _row(6, "A6", "SALE", "Sold", lat=31.90, lon=-95.50),
         _row(7, "", "SALE", "Scheduled for Auction"),
         _row(8, "Z9", "SALE", "Scheduled for Auction", lat=31.60, lon=-95.85)]
_recs, _rej, _exc, _points = SLS.records_for("Anderson", _sfips, _rows, _src)
check(len(_recs) == 5 and len(_rej) == 1 and dict(_exc) == {"status:Cancelled": 1, "status:Sold": 1},
      f"live listings become records; Cancelled and Sold are EXCLUDED (the source characterised them), a blank account is REJECTED — {dict(_exc)}")
_by = {r.source_account_number: r for r in _recs}
check(_by["A1"].delinquent_status == S.STATUS_SALE and _by["A2"].delinquent_status == S.STATUS_SALE
      and _by["A4"].delinquent_status == S.STATUS_SALE and _by["A3"].delinquent_status == S.STATUS_SUIT,
      "scheduled, struck off and resale are DELINQUENT_TAX_SALE; a future sale with no date is DELINQUENT_TAX_SUIT, not a sale")
check(all(r.tax_suit_status is True and r.tax_suit_evidence == S.SUIT_CONFIRMED for r in _recs)
      and _by["A1"].tax_sale_status is True and _by["A1"].foreclosure_status is True
      and _by["A3"].tax_sale_status is None and _by["A3"].foreclosure_status is None,
      "the suit is CONFIRMED on every listing (the firm that filed it publishes the list); sale and foreclosure are stated only where a sale is")
check(all(r.tax_year is None and r.base_tax_due is None and r.total_due is None and r.original_levy is None for r in _recs),
      "no money and no tax year: a minimum bid is the officer's estimate, not a debt the collector states")
check(all(r.situs_address is None and r.owner_name is None and r.legal_description is None for r in _recs),
      "the listing's address never enters the record — it is not needed for a level-1 or level-2 match")
check(_by["A1"].tax_sale_stage == "scheduled for tax sale on 2026-10-06"
      and _by["A4"].tax_sale_stage == "struck off at an earlier tax sale; scheduled for online resale on 2026-10-06"
      and _by["A2"].tax_sale_stage.startswith("struck off to the taxing units") and "no sale date set" in _by["A3"].tax_sale_stage,
      "the stage is the source's own vocabulary: the date and 'online' where a sale is scheduled, held in trust where struck off")
check(len(_points) == 5 and _points["uid:1"] == (31.60, -95.85), "each record's point is kept beside it, keyed by the listing's id")
check(S.summarise("A1", "Anderson", _sfips, [_by["A1"], _by["A3"]]).tax_sale_stage
      == "in the delinquent-tax counsel's inventory for a future tax sale; no sale date set; scheduled for tax sale on 2026-10-06"
      and S.summarise("A1", "Anderson", _sfips, [_by["A1"], _by["A3"]]).status == S.STATUS_SALE
      and not S.carries_pii(S.summarise("A1", "Anderson", _sfips, [_by["A1"]])),
      "a parcel with two listings carries both stages and the worse status; the summary carries no identity")
check(N.normalize_account("4160-0001-0002-000", "Galveston") == "416000010002000" and N.normalize_account("416000010002000", "Galveston") == "416000010002000"
      and N.normalize_account("1234567890", "Jasper") == "001234567890" and N.normalize_account("123456789012", "Jasper") == "123456789012"
      and N.normalize_account("41645618", "Tarrant") == "00041645618" and N.normalize_account("14437-2-1", "Tarrant") == "14437-2-1",
      "the sale list's counties join through measured rules: dashes stripped where the apn is the same digits dashed, zeros filled where the list drops them, and a dashed apn untouched")
check(SLS.canon_county("DE WITT COUNTY", SLS.county_lookup(_sreg)) == "DeWitt"
      and SLS.canon_county("Jim Wells County", SLS.county_lookup(_sreg)) == "Jim Wells"
      and SLS.canon_county("PHILADELPHIA COUNTY", SLS.county_lookup(_sreg)) is None,
      "county names resolve with or without spaces; a county not in the registry is not guessed")
_bytx, _unpl = SLS.split_by_county([_row(1, "A1"), dict(_row(2, "A2"), state="PA", county="PHILADELPHIA COUNTY"), _row(3, "A3", county="NOWHERE COUNTY")], _sreg)
check(set(_bytx) == {"Anderson"} and len(_unpl) == 1, "out-of-state rows are dropped and unplaceable Texas rows are counted, not guessed")

# proximity corroboration: a coincidence of digits lands far from the listing's point
_keys = M.ParcelKeys.from_index("Anderson", _six)
_r2, _, _, _p2 = SLS.records_for("Anderson", _sfips, [_row(1, "A1", lat=31.60, lon=-95.85), _row(6, "A6", lat=31.60, lon=-95.85)], _src)
_rep2 = M.match_records(_r2, _keys)
_geo = SLS.geo_check(_r2, _p2, SLS.centroids("Anderson", ["A1", "A6"], _six), _rep2)
check({k: v for k, v in _geo.items() if k != "means"} == {"tolerance_m": SLS.GEO_TOLERANCE_M, "agrees": 1, "conflicts": 1, "unverifiable": 0, "agreement": 0.5}
      and "corroborat" in _geo["means"] and "never makes one" in _geo["means"] and _rep2["attached"] == 1 and _rep2["unmatched"] == 1 and _rep2["match_rate"] == 0.5
      and _rep2["by_confidence"] == {"EXACT": 1, "UNMATCHED": 1},
      "a listing whose point is 45 km from the matched parcel is detached as a coincidence and the match report says so")
_a6 = [r for r in _r2 if r.source_account_number == "A6"][0]
check(_a6.parcel_id is None and _a6.match_confidence == S.MATCH_UNMATCHED and _a6.match_method == "account:geo_conflict",
      "the detached record keeps the method it matched by, flagged, so a person can see why it is not attached")
check(SLS.haversine_m(31.60, -95.85, 31.60, -95.85) == 0 and 1_500 < SLS.haversine_m(31.60, -95.85, 31.6135, -95.85) < 1_520,
      "the distance is metres on the sphere: 0.0135° of latitude is about 1.5 km")

# the whole county, through the gate, to its own artifact (the blank-account
# row is left out: one reject in six is 17%, and the roll's reject-rate check
# rightly refuses that — the real list has no blank accounts)
_rows_ok = [r for r in _rows if r["account_nbr"]]
_sum = SLS.run_county("Anderson", _sreg["Anderson"], _rows_ok, _src, index_dir=_six, cad_dir=_scad, reports_dir=_srep, ledger=False)
check(_sum["publishable"] and _sum["attached"] == 4 and _sum["parcels"] == 4 and _sum["records"] == 5 and _sum["unmatched"] == 1
      and _sum["geo"]["agrees"] == 4 and _sum["geo"]["conflicts"] == 0,
      f"four listings attach on their own parcels; the coincidence without a point (Z9) stays unmatched — {_sum}")
_sart = os.path.join(_scad, "Anderson.delinquency.sales.json")
check(os.path.exists(_sart) and not os.path.exists(os.path.join(_scad, "Anderson.delinquency.json"))
      and os.path.exists(os.path.join(_srep, f"{_sfips}_sales_qa.json")) and not os.path.exists(os.path.join(_srep, f"{_sfips}_qa.json")),
      "the sale list writes its OWN artifact and QA file and never the roll's")
_sdoc = json.load(open(_sart))
check(_sdoc["_meta"]["kind"] == "sales" and _sdoc["_meta"]["partial_signal"] is True and set(_sdoc["parcels"]) == {"A1", "A2", "A3", "A4"}
      and _sdoc["parcels"]["A3"]["status"] == "DELINQUENT_TAX_SUIT" and _sdoc["parcels"]["A1"]["tax_sale_stage"] == "scheduled for tax sale on 2026-10-06"
      and _sdoc["parcels"]["A1"]["total_base_tax_due"] is None and _sdoc["parcels"]["A1"]["has_tax_suit"] is True
      and not any(S.carries_pii(p) for p in _sdoc["parcels"].values()),
      "the artifact is labelled a partial signal, names the four parcels with their stages, and carries no money and no identity")
_sqa = json.load(open(os.path.join(_srep, f"{_sfips}_sales_qa.json")))
check(_sqa["kind"] == "sale_list" and _sqa["partial_signal"] is True and _sqa["listings"] == 7 and _sqa["excluded"] == {"status:Cancelled": 1, "status:Sold": 1}
      and _sqa["by_sale_type"] == {"SALE": 4, "STRUCK OFF": 1, "FUTURE SALE": 1, "RESALE": 1} and _sqa["geo"]["agreement"] == 1.0
      and _sqa["parcels_named"] == 4 and "account" not in json.dumps(_sqa["excluded"]) and "A1" not in json.dumps(_sqa),
      "the QA report counts listings by kind and status and carries no account number")
check(not any(f["severity"] == "FAIL" for f in _sqa["findings"]) and _sqa["min_tax_year"] is None and _sqa["sum_base_tax"] == "0",
      "no tax year and no money are not failures for a sale list — the gate was told what kind of source this is")

# the identifier gate's cases
_none = SLS.run_county("Anderson", _sreg["Anderson"], [_row(1, "Q1", lat=31.6, lon=-95.85), _row(2, "Q2", lat=31.6, lon=-95.85)], _src,
                       index_dir=_six, cad_dir=_scad, reports_dir=_srep, ledger=False, dry=True)
check(not _none["publishable"] and _none["attached"] == 0, "no listing matched: nothing is published")
_far = [_row(i, f"A{i}", lat=31.9, lon=-95.5) for i in (1, 2, 3, 4)] + [_row(5, "A5", lat=31.64, lon=-95.89)]
_farsum = SLS.run_county("Anderson", _sreg["Anderson"], _far, _src, index_dir=_six, cad_dir=_scad, reports_dir=_srep, ledger=False, dry=True)
check(not _farsum["publishable"] and _farsum["geo"]["agreement"] == 0.2,
      "four of five matches sit 45 km from their listing's point: the identifier is not the apn and the county is not published")
_nopts = SLS.run_county("Anderson", _sreg["Anderson"], [_row(1, "A1"), _row(2, "A2")], _src, index_dir=_six, cad_dir=_scad, reports_dir=_srep, ledger=False, dry=True)
check(not _nopts["publishable"] and _nopts["attached"] == 2 and _nopts["geo"]["agreement"] is None,
      "two matches and no point to check them against: too few to tell coincidence from identity, not published")
# a county whose ACRE index carries only part of the roll: the points establish the identifier and the floor becomes a warning
_many = [_row(i, f"A{i}", lat=_pts[f"A{i}"][0], lon=_pts[f"A{i}"][1]) for i in range(7, 31)] \
        + [_row(100 + i, f"NOTINACRE{i}", lat=31.6, lon=-95.85) for i in range(40)]
_partial = SLS.run_county("Anderson", _sreg["Anderson"], _many, _src, index_dir=_six, cad_dir=_scad, reports_dir=_srep, ledger=False, dry=True)
check(_partial["publishable"] and _partial["match_rate"] < 0.5 and _partial["geo"]["agrees"] >= SLS.MIN_CORROBORATED_FOR_FLOOR_WAIVER,
      f"24 point-verified matches establish the identifier; 40 accounts the index does not carry make the floor a WARNING, not a verdict — {_partial['match_rate']:.0%}")
_few = [_row(i, f"A{i}", lat=_pts[f"A{i}"][0], lon=_pts[f"A{i}"][1]) for i in (1, 2, 3)] + [_row(100 + i, f"NOTINACRE{i}", lat=31.6, lon=-95.85) for i in range(10)]
_fewsum = SLS.run_county("Anderson", _sreg["Anderson"], _few, _src, index_dir=_six, cad_dir=_scad, reports_dir=_srep, ledger=False, dry=True)
check(not _fewsum["publishable"] and _fewsum["geo"]["agreement"] == 1.0,
      "three verified matches below the floor are too few to carry the identifier on their own: not published")
# the gate's flags
_qa_roll = V2.check_run("Anderson", _recs[:1], [], {"match_rate": 1.0, "attached": 1, "unmatched": 0, "records": 1, "by_confidence": {}})
_qa_sale = V2.check_run("Anderson", _recs[:1], [], {"match_rate": 1.0, "attached": 1, "unmatched": 0, "records": 1, "by_confidence": {}},
                        require_year=False, require_money=False, kind="sale_list")
check(not _qa_roll["publishable"] and any("tax year" in f["message"] for f in _qa_roll["findings"]) and any("money" in f["message"] for f in _qa_roll["findings"])
      and _qa_sale["publishable"] and _qa_sale["kind"] == "sale_list" and _qa_roll["kind"] == "delinquent_roll",
      "the same record fails the gate as a roll (no year, no money) and passes it as a sale list — the caller says what the source is")
_qa_floor = V2.check_run("Anderson", _recs[:2], [], {"match_rate": 0.1, "attached": 1, "unmatched": 9, "records": 10, "by_confidence": {}},
                         require_year=False, require_money=False, min_match_rate=None)
check(_qa_floor["publishable"], "min_match_rate=None leaves the identifier judgement to a caller with better evidence")

# withdrawal: the list stopped naming the county
_w = SLS.withdraw("Anderson", _sreg["Anderson"], _src, cad_dir=_scad, reports_dir=_srep, ledger=False)
_wdoc = json.load(open(_sart))
check(_w["withdrawn"] and _wdoc["parcels"] == {} and _wdoc["_meta"]["withdrawn"] is True
      and json.load(open(os.path.join(_srep, f"{_sfips}_sales_qa.json")))["parsed_record_count"] == 0,
      "a county the list no longer names gets an EMPTY artifact so its stamps clear, and a QA file that says the listings were withdrawn")

# the count is kept apart from the seven
SLS.run_county("Anderson", _sreg["Anderson"], _rows_ok, _src, index_dir=_six, cad_dir=_scad, reports_dir=_srep, ledger=False)
open(os.path.join(_scad, "Anderson.json"), "w").write("{}")
_pc2 = R.pipeline_counts(_sreg, cad_dir=_scad, reports_dir=_srep, index_dir=_six, ledger={}, today=_today)
_b2 = _pc2["by_county"]["Anderson"]
check(_pc2["sale_list"]["counties"] == 1 and _pc2["sale_list"]["parcels_named"] == 4 and _b2[R.SALE_STAGE]
      and not _b2["ingested"] and not _b2["acquired"] and not _b2["linkage_verified"] and not _b2["available_in_acre"]
      and _pc2["counts"]["ingested"] == 0 and _b2["waiting"],
      "a county the sale list reaches is counted on the sale-list line and in NONE of the seven; it is still awaiting its records")
check(not _b2[R.SALE_IN_ACRE] and "predates" in _b2["sale_list_why"] or "null" in _b2["sale_list_why"] or "built before" in _b2["sale_list_why"],
      f"the sale signal is not in ACRE until the stage is in the index — {_b2['sale_list_why']}")
_ixp = os.path.join(_six, "Anderson.parquet")
_dk2.connect().execute(f"copy (select 'A1' as apn, 31.6 as \"location.lat\", -95.85 as \"location.lon\", 'scheduled for tax sale on 2026-10-06' as \"{R.SALE_INDEX_COLUMN}\") to '{_ixp}' (format parquet)")
os.utime(_sart, (1_000, 1_000)); os.utime(os.path.join(_scad, "Anderson.json"), (2_000, 2_000)); os.utime(_ixp, (3_000, 3_000))
_pc3 = R.pipeline_counts(_sreg, cad_dir=_scad, reports_dir=_srep, index_dir=_six, ledger={}, today=_today)
check(_pc3["by_county"]["Anderson"][R.SALE_IN_ACRE] and _pc3["sale_list"]["in_acre"] == 1 and _pc3["counts"]["available_in_acre"] == 0,
      "with the stage in the index in the right order of age the signal is in ACRE — and 'results available in ACRE' for the roll is still zero")
check(set(R.SALE_MEANS) == {R.SALE_STAGE, R.SALE_IN_ACRE} and R.SALE_STAGE not in R.STAGES, "the sale-list line says what it means and is not one of the seven")

# --------------------------------------- the statewide read is verified first
section("the statewide read is verified before anything is believed; a replay keeps its own date")
import collect as C2, hashlib as _hl
# the seven-counts check above replaced the fixture index with a one-parcel parquet; put the thirty parcels back
_dk2.connect().execute("copy (select * from (values " + ", ".join(f"('{k}', {la}, {lo})" for k, (la, lo) in _pts.items())
                       + ') t(apn, "location.lat", "location.lon")) to \'' + os.path.join(_six, "Anderson.parquet") + "' (format parquet)")
_rawd = _tf.mkdtemp(); _RAW_WAS, _LEDGER_WAS = C2.RAW, C2.LEDGER
C2.RAW = _rawd; C2.LEDGER = os.path.join(_rawd, ".ledger.json")
_pgn = [0]
def _pager(spec, total):
    """A page fetcher in C.fetch's shape. spec: list of (results, has_next); one page per call, in order."""
    calls = []
    def fetch(url, key, *, filename=None, expect=None):
        i = len(calls); calls.append(url)
        if i >= len(spec):
            return {"ok": False, "error": "asked for a page that does not exist", "http_status": 404}
        results, nxt = spec[i]
        if results is None:
            return {"ok": False, "error": "HTTP 503", "http_status": 503}
        d = os.path.join(_rawd, "pages"); os.makedirs(d, exist_ok=True)
        _pgn[0] += 1
        path = os.path.join(d, f"p{_pgn[0]}.json")
        blob = json.dumps({"count": total, "next": "http://x/next" if nxt else None, "results": results}).encode()
        open(path, "wb").write(blob)
        return {"ok": True, "path": path, "sha256": _hl.sha256(blob).hexdigest(), "bytes": len(blob)}
    fetch.calls = calls
    return fetch
def _L(uid, acct="A1", county="ANDERSON COUNTY", **kw):
    r = _row(uid, acct, lat=_pts.get(acct, (31.6, -95.85))[0], lon=_pts.get(acct, (31.6, -95.85))[1], county=county); r.update(kw); return r
_good = [([_L(1, "A1"), _L(2, "A2")], True), ([_L(3, "A3"), _L(4, "A4")], True), ([_L(5, "A5")], False)]
_snap = SLS.fetch_statewide(fetch=_pager(_good, 5))
check(_snap["ok"] and _snap["complete"] and _snap["fresh"] and len(_snap["rows"]) == 5 and _snap["problems"] == []
      and os.path.exists(_snap["manifest"]) and json.load(open(_snap["manifest"]))["complete"] is True
      and json.load(open(_snap["manifest"]))["unique_ids"] == 5 and _snap["source_date"] == _snap["retrieved_at"][:10],
      "a read that ends on a page with no next, totals what the API reports and carries unique ids is complete, and its manifest says so")
_bad = SLS.fetch_statewide(fetch=_pager(_good, 6))
check(not _bad["ok"] and not _bad["complete"] and any("total of 6" in p for p in _bad["problems"])
      and json.load(open(_bad["manifest"]))["complete"] is False,
      "five listings against a reported total of six: not accepted, and the manifest records the shortfall")
_short = SLS.fetch_statewide(fetch=_pager(_good, 5), max_pages=2)
check(not _short["ok"] and any("still points to a next page" in p for p in _short["problems"]),
      "a read that hits the page limit with a next page still pending is incomplete, never accepted as the whole list")
_rep = SLS.fetch_statewide(fetch=_pager([([_L(1, "A1")], True), ([_L(1, "A1")], True), ([_L(2, "A2")], False)], 3))
check(not _rep["ok"] and any("byte-identical" in p for p in _rep["problems"]) and any("more than one page" in p for p in _rep["problems"]),
      "a page that repeats, and a listing id seen twice, are both malformed reads")
_empty = SLS.fetch_statewide(fetch=_pager([([_L(1, "A1")], True), ([], True), ([_L(2, "A2")], False)], 2))
check(not _empty["ok"] and any("empty page" in p for p in _empty["problems"]),
      "an empty page before the last is malformed — the read stops there and is not accepted")
_fail = SLS.fetch_statewide(fetch=_pager([([_L(1, "A1")], True), (None, True)], 2))
check(not _fail["ok"] and any("HTTP 503" in p for p in _fail["problems"]) and os.path.exists(_fail["manifest"]),
      "a page the server refuses fails the whole read, with the manifest written all the same")

# a failed or incomplete read touches nothing: artifact, QA and dates stand; the ledger records the attempt
_wd = _tf.mkdtemp(); _wcad, _wrep = os.path.join(_wd, "cad"), os.path.join(_wd, "rep"); os.makedirs(_wcad); os.makedirs(_wrep)
_wreg = {"Anderson": _sreg["Anderson"], "Andrews": dict(_sreg["Andrews"], account_identifier="the CAD geo id")}
_ok = SLS.run_all(registry=_wreg, index_dir=_six, cad_dir=_wcad, reports_dir=_wrep, ledger=True, fetch=_pager(_good, 5))
_wart = os.path.join(_wcad, "Anderson.delinquency.sales.json")
check(_ok["ok"] and _ok["complete"] and os.path.exists(_wart) and json.load(open(_wart))["_meta"]["parcels"] == 5
      and json.load(open(C2.LEDGER))["Linebarger:TX"]["latest_attempt_status"] == "ok",
      "a complete fresh read publishes the county and records the statewide success")
_before = (open(_wart, "rb").read(), os.path.getmtime(_wart), open(os.path.join(_wrep, f"{_sfips}_sales_qa.json"), "rb").read())
os.utime(_wart, (1_000, 1_000))
_no = SLS.run_all(registry=_wreg, index_dir=_six, cad_dir=_wcad, reports_dir=_wrep, ledger=True, fetch=_pager(_good, 6))
_led = json.load(open(C2.LEDGER))["Linebarger:TX"]
check(not _no["ok"] and open(_wart, "rb").read() == _before[0] and os.path.getmtime(_wart) == 1_000
      and open(os.path.join(_wrep, f"{_sfips}_sales_qa.json"), "rb").read() == _before[2]
      and _led["latest_attempt_status"] == "failed" and "total of 6" in _led["latest_attempt_error"]
      and _led["latest_successful_source_date"] == _ok["source_date"] and "Anderson:sales" in json.load(open(C2.LEDGER)),
      "an incomplete read publishes nothing, withdraws nothing, refreshes no date, and the ledger keeps the last success beside the failed attempt")
_pc4 = R.pipeline_counts(_wreg, cad_dir=_wcad, reports_dir=_wrep, index_dir=_six, ledger=json.load(open(C2.LEDGER)), today=_today)
check(_pc4["sale_list"]["last_fetch"]["last_attempt"] == "failed" and "total of 6" in _pc4["sale_list"]["last_fetch"]["error"]
      and _pc4["sale_list"]["last_fetch"]["source_date"] == _ok["source_date"],
      "the seven-counts payload exposes the failed statewide read beside the last complete one")

# a replay from the manifest keeps the original read's date and never withdraws
_man = json.load(open(_ok["manifest"])); _man["retrieved_at"] = "2026-08-01T12:00:00+00:00"; _man["source_date"] = "2026-08-01"
_manp = os.path.join(_rawd, "old-manifest.json"); json.dump(_man, open(_manp, "w"))
json.dump({"_meta": {"county": "Andrews", "county_fips": _sreg["Andrews"]["county_fips"], "kind": "sales", "parcels": 1}, "parcels": {"Z1": {"status": "DELINQUENT_TAX_SALE"}}},
          open(os.path.join(_wcad, "Andrews.delinquency.sales.json"), "w"))
_rp = SLS.run_all(registry=_wreg, index_dir=_six, cad_dir=_wcad, reports_dir=_wrep, ledger=True, from_manifest=_manp)
_m = json.load(open(_wart))["_meta"]
check(_rp["ok"] and not _rp["fresh"] and _m["source_date"] == "2026-08-01" and _m["retrieved_at"] == "2026-08-01T12:00:00+00:00"
      and _m["replayed_at"] and _m["replayed_at"][:4] != "2026-08" and _m["manifest"] == _manp
      and json.load(open(os.path.join(_wcad, "Andrews.delinquency.sales.json")))["_meta"].get("withdrawn") is None
      and json.load(open(C2.LEDGER))["Linebarger:TX"]["latest_successful_at"] == _ok["retrieved_at"],
      "a replay carries the snapshot's own date as the evidence date, records the replay separately, withdraws nothing, and does not pose as a new statewide read")
_wq = json.load(open(os.path.join(_wrep, f"{_sfips}_sales_qa.json")))
check(_wq["snapshot"]["replayed_at"] and _wq["source_date"] == "2026-08-01" and _wq["identifier_basis"] == "registry",
      "the QA report says the run was a replay of a dated snapshot and names the identifier basis")
# an incomplete manifest replays nothing
_man2 = dict(_man, complete=False, problems=["short"]); _manp2 = os.path.join(_rawd, "bad-manifest.json"); json.dump(_man2, open(_manp2, "w"))
check(not SLS.run_all(registry=_wreg, index_dir=_six, cad_dir=_wcad, reports_dir=_wrep, ledger=False, from_manifest=_manp2)["ok"],
      "a manifest that describes an incomplete read cannot be replayed into a publication")
# a fresh complete read that no longer names a county withdraws it; a county failing on its identifier basis is withdrawn too
_fresh = SLS.run_all(registry=_wreg, index_dir=_six, cad_dir=_wcad, reports_dir=_wrep, ledger=False, fetch=_pager(_good, 5))
_aw = json.load(open(os.path.join(_wcad, "Andrews.delinquency.sales.json")))["_meta"]
check(_aw.get("withdrawn") is True and "names no property" in _aw["withdrawn_because"],
      "on a fresh, complete read the county the list no longer names is withdrawn, with the reason")
_wreg2 = {"Anderson": {k: v for k, v in _sreg["Anderson"].items() if k != "account_identifier"}}
_two = [([_L(1, "A1"), _L(2, "A2")], False)]
_bf = SLS.run_all(registry=_wreg2, index_dir=_six, cad_dir=_wcad, reports_dir=_wrep, ledger=False, fetch=_pager(_two, 2))
_bm = json.load(open(_wart))["_meta"]
check(not _bf["counties"]["Anderson"]["publishable"] and _bf["counties"]["Anderson"]["identifier_basis"] == "default"
      and _bm.get("withdrawn") is True and "identifier basis" in _bm["withdrawn_because"],
      "with no rule, crosswalk or registry statement, two corroborated matches do not establish the namespace: not published, and the earlier artifact is withdrawn with that reason")
_bf2 = SLS.run_all(registry=_wreg2, index_dir=_six, cad_dir=_wcad, reports_dir=_wrep, ledger=False, fetch=_pager([([_L(i, f"A{i}") for i in (1, 2, 3, 4, 5)], False)], 5))
check(_bf2["counties"]["Anderson"]["publishable"] and json.load(open(_wart))["_meta"]["identifier_basis"] == "default"
      and json.load(open(os.path.join(_wrep, f"{_sfips}_sales_qa.json")))["identifier_basis_text"].startswith("verbatim equality"),
      "five corroborated matches establish the verbatim basis and the QA says that is all it rests on")
C2.RAW, C2.LEDGER = _RAW_WAS, _LEDGER_WAS

# ------------------------------------------- the golden fixture folds the file it pinned
section("a golden fixture folds the snapshot it was measured on while that file is retained")
import regress as RG                       # noqa: E402
_rg_raw = os.path.join(_TMP, "rg_raw"); _RG0 = RG.RAW; RG.RAW = _rg_raw
try:
    for d, f in (("2026-09-11", "trwfile.752039.zip"), ("2026-09-14", "trwfile.752447.zip")):
        os.makedirs(os.path.join(_rg_raw, "48113", d), exist_ok=True)
        open(os.path.join(_rg_raw, "48113", d, f), "w").write("x")
    check(RG.pinned_snapshot("Dallas", "48113", {"snapshot": "trwfile.752039.zip"}).endswith("2026-09-11/trwfile.752039.zip"),
          "the pinned file is found under its dated directory even when a newer file exists")
    check(RG.pinned_snapshot("Dallas", "48113", {"snapshot": "trwfile.700000.zip"}) is None, "a pinned file no longer on hand yields None, so the latest stands in and is named")
    check(RG.pinned_snapshot("Dallas", "48113", {}) is None, "a fixture that pins no file names none")
finally:
    RG.RAW = _RG0

# ------------------------------------------ an identical artifact is not rewritten
section("a replay of the same evidence leaves the artifact, and its mtime, alone")
import aggregate as AG                     # noqa: E402
_ua_dir = os.path.join(_TMP, "unchanged"); os.makedirs(_ua_dir, exist_ok=True)
_ua_pay = {"_meta": {"county": "Fixture", "county_fips": "48999", "kind": "sales", "source_date": "2026-09-14",
                     "retrieved_at": "2026-09-14T18:13:17+00:00", "built": "2026-09-14", "replayed_at": None, "parcels": 1, "records": 1},
           "parcels": {"A-1": {"parcel_id": "A-1", "county": "Fixture", "county_fips": "48999", "status": "DELINQUENT_TAX_SALE"}}}
_ua_p, _ = AG.write("Fixture", _ua_pay, [], cad_dir=_ua_dir, kind="sales")
os.utime(_ua_p, (1_600_000_000, 1_600_000_000))
_ua_again = json.loads(json.dumps(_ua_pay)); _ua_again["_meta"]["built"] = "2026-09-15"; _ua_again["_meta"]["replayed_at"] = "2026-09-15T01:00:00+00:00"
AG.write("Fixture", _ua_again, [], cad_dir=_ua_dir, kind="sales")
check(os.path.getmtime(_ua_p) == 1_600_000_000, "the same parcels under a new built date and replay time are not rewritten")
_ua_new = json.loads(json.dumps(_ua_pay)); _ua_new["parcels"]["A-2"] = dict(_ua_pay["parcels"]["A-1"], parcel_id="A-2")
AG.write("Fixture", _ua_new, [], cad_dir=_ua_dir, kind="sales")
check(os.path.getmtime(_ua_p) != 1_600_000_000 and "A-2" in json.load(open(_ua_p))["parcels"], "a new parcel is a new artifact and is written")
_ua_src = json.loads(json.dumps(_ua_new)); _ua_src["_meta"]["source_date"] = "2026-09-21"
os.utime(_ua_p, (1_600_000_000, 1_600_000_000))
AG.write("Fixture", _ua_src, [], cad_dir=_ua_dir, kind="sales")
check(os.path.getmtime(_ua_p) != 1_600_000_000, "the same parcels from a NEWER read are a new artifact — the date is evidence, not noise")

# ------------------------------------ a crosswalk from the district's own roll export
section("the appraisal district's roll export states the prop_id beside the geo_id")
import crosswalk as XW                     # noqa: E402
check(XW.taxroll_keys("000000138001") == ["000000138001", "138001"], "a padded account is keyed as printed and short")
check(XW.taxroll_keys("R000042781") == ["R000042781", "R42781"], "a lettered prefix keeps its letter and loses its zeros")
check(XW.taxroll_keys("15501-00004-0421") == ["15501-00004-0421"], "a dashed key is not a number and is left alone")
check(XW.taxroll_keys("") == [] and XW.taxroll_keys(None) == [], "an empty account yields no key")
check(XW.account_spellings("000012659") == ["000012659", "12659", "R000012659", "R12659"]
      and XW.account_spellings("R000042781") == ["R000042781", "R42781"] and XW.account_spellings("15501-00004-0421") == ["15501-00004-0421"],
      "an all-digit account also answers to its R-prefixed forms; a lettered or dashed one does not")
check(XW.geo_spellings("00008-06000-00200-000000") == ["00008-06000-00200-000000", "000080600000200000000", "80600000200000000", "00008.06000.00200.000000"]
      and XW.geo_spellings("") == [],
      "a geo id answers as printed, without dashes, without dashes and leading zeros, and dotted")
_trp = os.path.join(_TMP, "Fixture.taxroll.json")
with open(_trp, "w", encoding="utf-8") as fh:
    json.dump({"_meta": {"source": "2026-CERTIFIED.zip", "as_of": "2026-08-05", "licence": "public record"},
               "parcels": {"A-1": {"acct": "000000138001"},            # one account, one parcel
                           "A-2": {"acct": ["000000138002", "000000138003"]},   # two accounts, one parcel
                           "A-3": {"acct": "000000138009"},            # apn not in the index -> dropped
                           "A-4": {"acct": "000000138004"},            # the same account on A-5 -> ambiguous, dropped
                           "A-5": {"acct": "000000138004"},
                           "A-6": {}}}, fh)                             # no account at all
_m, _st, _ex = XW.build_from_taxroll("Fixture", {"A-1", "A-2", "A-4", "A-5", "A-6"}, path=_trp)
check(_m.get("138001") == "A-1" and _m.get("000000138001") == "A-1", "both spellings of the account name the parcel")
check(_m.get("138002") == "A-2" and _m.get("138003") == "A-2", "a parcel under two accounts is reached by either")
check("138009" not in _m, "an account whose parcel ACRE does not carry is not mapped")
check("138004" not in _m and "000000138004" not in _m and _st["ambiguous_account"] >= 1,
      "an account printed against two parcels joins neither")
check(_st["taxroll_parcels"] == 6 and _st["with_account"] == 5 and _st["apn_not_an_acre_parcel"] == 1,
      "the accounting names every row: 6 parcels, 5 with an account, 1 not an ACRE parcel")
check(_ex["defines_roll_reach"] is False, "a crosswalk from the district's export never defines the roll's reach")
_xw = M.Crosswalk(_m, "EXACT", defines_roll_reach=_ex["defines_roll_reach"], method=XW.TAXROLL_METHOD)
check(_xw.defines_roll_reach is False and "prop_id" in (_xw.method or ""), "the loaded crosswalk carries the flag and the method")
check(M.Crosswalk({"x": "y"}).defines_roll_reach is True, "a crosswalk that says nothing defines the roll's reach, as before")
_basis, _btxt = SLS.identifier_basis("Fixture", {}, _xw)
check(_basis == "crosswalk" and "prop_id" in _btxt, "the sale list's identifier basis names the crosswalk's method")

# The district's geo id in every spelling a sale list writes, and the apn's own
# spellings where the apn IS the geo id. Fixture G-* are geo-id apns (Franklin,
# Goliad style); P-* are prop_id apns whose export carries a geo id (DeWitt style).
check(XW.looks_like_geo("1001-000044-005004") and XW.looks_like_geo("02512.00000.00006") and not XW.looks_like_geo("13014") and not XW.looks_like_geo(""),
      "a dashed or dotted identifier is a geo id; a bare number is not")
check(XW.geo_short_form("32500-00003-00020-000000") == ("32500-00003-00020", True)
      and XW.geo_short_form("32500-00003-00020-000010") == ("32500-00003-00020", False)
      and XW.geo_short_form("1001-000044-005004") == (None, False) and XW.geo_short_form("13014") == (None, False),
      "the short form drops the final group and names the parcel only where that group is all zeros")
_trp2 = os.path.join(_TMP, "Fixture2.taxroll.json")
with open(_trp2, "w", encoding="utf-8") as fh:
    json.dump({"_meta": {"source": "2026-CERTIFIED.csv", "as_of": "2026-08-05", "licence": "public record"},
               "parcels": {"1001-000044-005004": {"acct": "1"},                        # Goliad: apn is the geo id
                           "02512-00000-00006-000000": {"acct": "2"},                 # Franklin: parent tract, alone
                           "02512-00000-00007-000000": {"acct": "3"},                 # a parent WITH a child under it
                           "02512-00000-00007-000010": {"acct": "4"},                 # the child: blocks the short form
                           "02512-00000-00008-000020": {"acct": "5"},                 # a lone non-zero suffix: no short form
                           "10": {"acct": "10", "geo_id": "00150-00055-00100-000000"},  # DeWitt: prop_id apn, geo id beside it
                           "11": {"acct": "11", "geo_id": "00150-00055-00100-000030"}}}, fh)
_m2, _st2, _ex2 = XW.build_from_taxroll("Fixture2", {"1001-000044-005004", "02512-00000-00006-000000", "02512-00000-00007-000000",
                                                     "02512-00000-00007-000010", "02512-00000-00008-000020", "10", "11"}, path=_trp2)
check(_m2.get("1001000044005004") == "1001-000044-005004" and _m2.get("1001.000044.005004") == "1001-000044-005004"
      and "1001-000044-005004" not in _m2,
      "a geo-id apn is reached without its dashes and with dots, and is not mapped to itself")
check(_m2.get("02512-00000-00006") == "02512-00000-00006-000000" and _m2.get("025120000000006") == "02512-00000-00006-000000",
      "a parent tract alone under its prefix is reached by the three-group form, dashed or not")
check("02512-00000-00007" not in _m2 and "025120000000007" not in _m2,
      "a prefix shared by a parent and its child reaches neither — ambiguous, not the parent by default")
check("02512-00000-00008" not in _m2 and _m2.get("025120000000008000020") == "02512-00000-00008-000020",
      "a lone non-zero suffix has no short form; its full geo id still answers")
check(_m2.get("00150-00055-00100-000000") == "10" and _m2.get("001500005500100000000") == "10" and _m2.get("1500005500100000000") == "10"
      and _m2.get("00150-00055-00100-000030") == "11" and _m2.get("001500005500100000030") == "11"
      and "00150-00055-00100" not in _m2 and "001500005500100" not in _m2,
      "a prop_id apn with a geo id beside it answers to the geo id's spellings; the short form its child shares reaches neither")
check(_st2.get("short_form_keys") == 3 and _st2["with_geo_id"] == 2 and "final group" in _ex2["keys"],
      "the accounting counts the short forms (three parents) and the geo ids (two), and the key text says the rule")

# The listing's side: a number padded with zeros is the same number.
check(M.account_forms("0019082") == ["0019082", "19082"] and M.account_forms("R00123") == ["R00123", "R123"]
      and M.account_forms("01112-00000-00043") == ["01112-00000-00043"] and M.account_forms(None) == [],
      "a listing account answers as printed and without its leading zeros; a dashed id only as printed")
check(M.crosswalk_hit({"19082": "G-1"}, "0019082") == ("19082", "G-1") and M.crosswalk_hit({"0019082": "G-1"}, "0019082") == ("0019082", "G-1")
      and M.crosswalk_hit({"0019082": "G-1", "19082": "G-2"}, "0019082") == (None, None) and M.crosswalk_hit({"x": "y"}, "") == (None, None),
      "the crosswalk answers either spelling, and two spellings naming different parcels is no answer")
_mk = M.ParcelKeys("Marion"); _mk.by_account = {"00001-00001-00000-000000": "00001-00001-00000-000000"}; _mk.parcel_count = 1
_mxw = M.Crosswalk({"19082": "00001-00001-00000-000000"}, "EXACT", defines_roll_reach=False, method=XW.TAXROLL_METHOD,
                   confidence_by_key={"19082": "HIGH"})
_mrec = S.DelinquentRecord(county="Marion", county_fips="48315", source_account_number="0019082",
                            normalized_account_number=N.normalize_account("0019082", "Marion"), source_property_id=None)
_mrep = M.match_records([_mrec], _mk, crosswalk=_mxw)
check(_mrep["attached"] == 1 and _mrec.parcel_id == "00001-00001-00000-000000" and _mrec.match_method == "crosswalk"
      and _mrec.match_confidence == "HIGH",
      "a zero-padded listing reaches the parcel through the crosswalk, at the strength the crosswalk states for the key it hit")

# --------------------------------- a second publisher's sheets, under their own kind
section("MVBA's bid sheets: read, verified, matched on the district's crosswalk, never a balance")
import mvba as MV                          # noqa: E402
import hashlib                             # noqa: E402
# A stacked bid sheet in the layout the firm prints (two tracts, the second
# under two accounts, the style and description written past). Names and
# legals here are invented.
_sheet = """
                                   DELINQUENT TAX SALE - FIXTURE COUNTY, TEXAS
                                       October 6, 2026 at 10:00am
                       PROPERTIES TO BE SOLD ON OCTOBER 6, 2026:
                                                    PROPERTY DESCRIPTION, APPROXIMATE
TRACT   SUIT #                 STYLE                                                                  MIN BID
                                                                    ADDRESS, ACCT #
                                                    Lot 1, Block 2, Nowhere Addition, Fixture County,
                     Fixture County v Nobody                     Texas (Volume 1, Page 1), Account #000000138001
   1    TX-1                                                     Judgment Through Tax Year: 2025              $4,000.00
                                                              Approximate Address: 1 Main St
                                                    Lots 3 and 4, Somewhere Addition, Fixture County, Texas
                     Fixture County v Nobody Else              (Volume 2, Page 2), Account #138002/138003
   2    TX-2                                                                                                  $10,000.00
                                                                 Judgment Through Tax Year: 2024
"""
_ls, _pr, _hd = MV.parse_document(_sheet)
check(_pr == [] and _hd["sale_date"] == "2026-10-06", "a well-formed sheet parses clean and states its sale date")
check([x["tract"] for x in _ls] == [1, 2] and _ls[0]["accounts"] == ["000000138001"] and _ls[1]["accounts"] == ["138002", "138003"],
      "tracts are numbered in order; a slash-joined pair is two accounts")
check(_ls[0]["judgment_year"] == 2025 and _ls[1]["judgment_year"] == 2024 and _ls[0]["min_bid_stated"] and _ls[0]["suit"] == "TX-1",
      "the judgment year, the suit and the presence of a minimum bid are read")

# A sheet whose account is the district prop_id followed by a fixed run of
# digits (Freestone: 46729000001 for 46729) — cut only where the registry
# says so, attached at HIGH under its own method name.
check(MV.account_form({}) == (None, 0) and MV.account_form({"sale_list": {"mvba_account_form": {"prop_id_then_digits": "x"}}}) == (None, 0),
      "without a registry statement no account is cut")
_ff = {"sale_list": {"mvba_account_form": {"prop_id_then_digits": 6, "measured": "23 of 23 on the 2026-10-06 sheet"}}}
_ftxt, _fd = MV.account_form(_ff)
check(_fd == 6 and "prop_id followed by 6 digits" in _ftxt and "23 of 23" in _ftxt, "the rule names its digits and its measurement")
_frows = [{"uid": "u1", "account_nbr": "46729000001"}, {"uid": "u2", "account_nbr": "8.16"}, {"uid": "u3", "account_nbr": "00616-00020-00000-000000"}]
_frec, _frej, _fex, _fpts = MV.records_for("Freestone", "48161", _frows, {"registry_cfg": _ff, "source_date": "2026-09-14"})
check(_frec[0].source_property_id == "46729" and _frec[0].property_id_rule and _frec[0].source_account_number == "46729000001"
      and _frec[1].source_property_id is None and _frec[2].source_property_id is None,
      "the prop_id is read out of a digit account longer than the run; a decimal or a geo id is left alone; the account itself is never rewritten")
_frec2, *_ = MV.records_for("Freestone", "48161", _frows, {"source_date": "2026-09-14"})
check(all(r.source_property_id is None for r in _frec2), "the same rows without the registry statement carry no property id")
_fk = M.ParcelKeys("Freestone"); _fk.by_account = {"46729": "46729", "680": "680"}; _fk.parcel_count = 2
_frep = M.match_records(_frec, _fk)
check(_frep["attached"] == 1 and _frec[0].parcel_id == "46729" and _frec[0].match_method == "account_rule" and _frec[0].match_confidence == "HIGH"
      and _frep["by_method"].get("account_rule") == 1,
      "a rule-read prop_id attaches at HIGH under account_rule — never EXACT, which the county did not state")
_fb, _fbt = SLS.identifier_basis("Freestone", _ff, None)
check(_fb == "rule" and "prop_id followed by 6 digits" in _fbt and "23 of 23" in _fbt, "the identifier basis names the registry's rule and its measurement")
_gap = _sheet.replace("   2    TX-2", "   3    TX-3")
check("without a gap" in " ".join(MV.parse_document(_gap)[1]), "a sheet whose tracts skip a number is not accepted")
_noacct = _sheet.replace("Account #138002/138003", "")
check(any("tract 2 names no account" in x for x in MV.parse_document(_noacct)[1]), "a tract with no account number is a problem, not a silent miss")
_nodate = _sheet.replace("PROPERTIES TO BE SOLD ON OCTOBER 6, 2026:", "PROPERTIES TO BE SOLD:").replace("October 6, 2026 at 10:00am", "")
check(any("no sale date" in x for x in MV.parse_document(_nodate)[1]), "a sheet that states no sale date is not accepted")
# The wide layout, the word Account at a line's end and its number two lines
# later, after the bid and the style — and a number split across lines.
_wide = """
                       PROPERTIES TO BE SOLD ON OCTOBER 6, 2026:
TRACT   SUIT #               STYLE                       PROPERTY DESCRIPTION, APPROXIMATE ADDRESS, ACCT #           MIN BID
   1    T1-23     Fixture ISD v Nobody              Lot 1, Somewhere, Fixture County, Texas (V1/P1), Account #150074      $3,127.05
   2    T2-23                                        Lot 2, Somewhere, Fixture County, Texas (V1/P1), Account          $2,907.56
                  Fixture ISD v Nobody Else                              #00583-
                                                                          00039-04000-000000 Bid in Trust 10/7/2025
"""
_wl, _wp, _wh = MV.parse_document(_wide)
check(_wp == [] and _wl[0]["accounts"] == ["150074"] and _wl[1]["accounts"] == ["00583-00039-04000-000000"],
      "an account printed after the bid, or split across lines, is still one number")
check(_wl[1]["struck_off"] == "2025-10-07" and "resale" in MV.stage_text(_wl[1], "2026-10-06") and "2025-10-07" in MV.stage_text(_wl[1], "2026-10-06"),
      "a tract marked Bid in Trust is a resale of county-held land, said so with both dates")
check(MV.stage_text(_wl[0], "2026-10-06") == "scheduled for tax sale on 2026-10-06", "a first sale is scheduled on the sheet's date")
# The in-trust tables: Runnels' one-line rows, Bandera's PID# rows with Gift land excluded.
_run = """RUNNELS IN-TRUST PROPERTY
Cause #     Styling                       Tax Account     Legal Description                     Market Value   Struck off Date   Vol Page
  4945      The County vs. Nobody et al     R11676         a tract, Runnels County, Texas          $320.00        4-Apr-23        532/103
"""
_rl, _rp, _rh = MV.parse_document(_run)
check(_rp == [] and _rl[0]["accounts"] == ["R11676"] and _rl[0]["struck_off"] == "2023-04-04" and _rh["in_trust"],
      "an in-trust table row yields the account and the struck-off date")
check("held in trust" in MV.stage_text(_rl[0], None) and "2023-04-04" in MV.stage_text(_rl[0], None), "and its stage says held in trust, with the date")
_ban = """                         Land held in trust by Fixture County and School
Subdivision Name        Section Blk               Lots                              PID#            Value       Court Cost   Suit #
Avalon                     B     61B               1                               180286       $    9,030.00     N/A         Gift
Hilltop Subdivision                                      203                       147650       $   17,100.00                   23-012
Spring Creek Ranch            2                       152 (part)                   148424       $   15,230.00     $897.75       22-131
Avalon Ranch Medina Lake      A     135         Lots 13-14, 0.103 Acre             173949       $    7,380.00        N/A         N/A
"""
_bl, _bp, _bh = MV.parse_document(_ban)
check(_bp == [] and [x["accounts"][0] for x in _bl] == ["147650", "148424"] and _bh["excluded"] == {"suit:Gift": 1, "suit:N/A": 1},
      "gifted and N/A land is excluded, not evidence; suited rows are listings")
check(MV.parse_document("some information sheet")[1], "a document that is neither a sheet nor a table is a problem")
# Pages: county links only, the sale date from the heading, information sheets skipped.
_page = ('<h2>October Tax Sales (Tuesday, October 6, 2026)</h2>'
         '<a href="https://mvbalaw.com/wp-content/TaxUploads/1026_Fixture.pdf">Fixture County</a>'
         '<a href="https://www.mvbataxsales.com/auction/x/">Burnet County (MVBA Online Auction)</a>'
         '<a href="https://mvbalaw.com/wp-content/TaxUploads/FixtureSaleInfo.pdf">Fixture County Sale Information</a>')
_lk, _sd = MV.page_links(_page, "month")
check(_sd == "2026-10-06" and [x["county_text"] for x in _lk] == ["Fixture"], "the page yields the county PDFs and the heading's sale date")
# Records: no money, no year, suit confirmed, the stage in words; no point.
_rows = MV.rows_for("Fixture", {"Fixture": {"accepted": True, "page": "month", "sale_date": "2026-10-06", "url": "u", "sha256": "s", "path": "p",
                                            "listings": _ls}})
check(len(_rows) == 3 and {r["account_nbr"] for r in _rows} == {"000000138001", "138002", "138003"}, "one row per tract and account")
_recs, _rej, _exc, _pts = MV.records_for("Fixture", "48999", _rows, {"source_date": "2026-09-14", "retrieved_at": "2026-09-14T00:00:00+00:00"})
check(len(_recs) == 3 and all(r.total_due is None and r.tax_year is None for r in _recs), "a minimum bid is never a balance and the judgment year is not a tax year")
check(all(r.delinquent_status == S.STATUS_SALE and r.tax_suit_evidence == S.SUIT_CONFIRMED and r.tax_sale_status for r in _recs)
      and _recs[0].tax_sale_stage == "scheduled for tax sale on 2026-10-06", "every record is a scheduled sale under a confirmed suit")
check(_pts == {} and all(getattr(r, f, None) in (None, "", [], {}) for r in _recs for f in S.PII_FIELDS),
      "no point, and no name, legal or address reaches a record")
# The read: a failed document is not accepted and withdraws nothing; a
# complete read is; a replay keeps its date.
_mvraw = os.path.join(_TMP, "mvba_raw"); os.makedirs(_mvraw, exist_ok=True)
_docs_pdf = {"https://mvbalaw.com/wp-content/TaxUploads/1026_Fixture.pdf": _sheet,
             "https://mvbalaw.com/wp-content/TaxUploads/1026_Broken.pdf": _gap}
_tpage = '<h2>Trust Properties</h2>'
_mpage = (_page + '<a href="https://mvbalaw.com/wp-content/TaxUploads/1026_Broken.pdf">Broken County</a>')
def _mvfetch(url, key, *, filename=None, expect=None):
    body = {MV.PAGES["month"]: _mpage, MV.PAGES["trust"]: _tpage}.get(url) or _docs_pdf.get(url)
    if body is None:
        return {"ok": False, "error": "HTTP 404"}
    pth = os.path.join(_mvraw, filename or "x")
    with open(pth, "w", encoding="utf-8") as fh:
        fh.write(body)
    return {"ok": True, "path": pth, "sha256": hashlib.sha256(body.encode()).hexdigest(), "bytes": len(body)}
_reg_fx = {"Fixture": {"county_fips": "48999"}, "Broken": {"county_fips": "48998"}}
_C2RAW, _C2LED = C.RAW, C.LEDGER
C.RAW, C.LEDGER = _mvraw, os.path.join(_mvraw, "ledger.json")
try:
    _snap = MV.fetch_statewide(fetch=_mvfetch, text_of=lambda p: open(p, encoding="utf-8").read(), registry=_reg_fx)
    check(_snap["ok"] and _snap["complete"] is False and _snap["docs"]["Fixture"]["accepted"] and not _snap["docs"]["Broken"]["accepted"],
          "a read with one broken county document is not complete; the good county is accepted, the broken one is not")
    check(os.path.exists(_snap["manifest"]) and "Broken" in json.load(open(_snap["manifest"]))["docs"], "the manifest records the failed document")
    _docs_pdf["https://mvbalaw.com/wp-content/TaxUploads/1026_Broken.pdf"] = _sheet
    _snap2 = MV.fetch_statewide(fetch=_mvfetch, text_of=lambda p: open(p, encoding="utf-8").read(), registry=_reg_fx)
    check(_snap2["complete"] is True and _snap2["fresh"], "every document accepted makes the read complete")
    _rep = MV.fetch_statewide(from_manifest=_snap2["manifest"], text_of=lambda p: open(p, encoding="utf-8").read(), registry=_reg_fx)
    check(_rep["fresh"] is False and _rep["retrieved_at"] == _snap2["retrieved_at"] and len(_rep["docs"]["Fixture"]["listings"]) == 2,
          "a replay keeps the original read's date and re-reads the retained documents")
    def _pfetch(url, key, *, filename=None, expect=None):
        return {"ok": False, "error": "HTTP 503"}
    _bad = MV.fetch_statewide(fetch=_pfetch, registry=_reg_fx)
    check(not _bad["ok"] and not _bad["complete"], "neither page fetching is a read nobody may act on")
finally:
    C.RAW, C.LEDGER = _C2RAW, _C2LED
check(C.HOST_INTERVAL_S.get("mvbalaw.com") == 10.0, "the firm's stated crawl delay of ten seconds is honoured")

# ------------------------------------------- the third publisher: PBFCM's county sale sheets under measured rules
section("PBFCM's county sale sheets: a third provider, read only under a county's measured account rule")
import pbfcm as PB                         # noqa: E402
from datetime import date as _pbdate       # noqa: E402
# A Houston-office sheet in the layout the firm prints: the notice, then the
# labelled table with the 13-digit account at the row's end. Names and legals
# here are invented; the amounts are not balances.
_pbsheet = """
                 FIXTURE COUNTY PCT 1 TAX SALE OCTOBER 6TH, 2026
                        LOCATION: Fixture City Hall
1) Tax foreclosure sales are conducted by the Sheriff or Constable of the county.
        Cause No:                              LEGAL DESCRIPTION
      District Court:     Style of Suit:          (AS APPRAISAL DISTRICT):   Adjudged     Estimated    HCAD Account #
     Judgment Date:                                                            Value:      Minimum:
        202476163
 1.                Nobody v Fixture           LT 14 BLK 12 NOWHERE ADDN      $811,250.00   $60,791.28      0551790000014
    133RD DISTRICT COURT
        202476164
 2.                Nobody Else v Fixture      LT 2 BLK 3 SOMEWHERE ADDN      $101,000.00    $9,100.00      0551790000015
"""
_rule13 = {"form": "hcad13", "regex": r"\b\d{13}\b", "measured": "2 of 2 on the fixture"}

# Waller prints the geo id without its dashes in parentheses under the legal
# description; Mitchell breaks the geo id over two lines in one column. A
# rule with one group takes that group; a rule with several takes them joined.
_pbwaller = """
              FIXTURE COUNTY TAX SALE OCTOBER 6TH, 2026, AT 10:00 A.M.
  1) All sales are without warranty of any kind.
  2) Taxes may be due beyond what is listed in the minimum bid amounts.
                                                                     Minimum
 1       2023-06-9429      LOT 1, BLOCK 2, FIXTURE ADDITION          R20034         $23,491.92
         (Volume 1, Page 2)   (712300005009000)
 2       2023-08-9443      LOT 9, FIXTURE ADDITION                   R25658         $6,514.59
                            (455200000244000)
"""
_rulew = {"form": "geo_id_dashless", "regex": r"(?<=\()\d{15}(?=\))", "dashes": [6, 9, 12], "measured": "2 of 2 on the fixture"}
_pwl, _pwp, _pwh = PB.parse_document(_pbwaller, _rulew)
check(_pwp == [] and [x["accounts"] for x in _pwl] == [["712300005009000"], ["455200000244000"]] and _pwh["min_bids"] == 2,
      f"a parenthesised dashless geo id is the token, the R-number beside it is not: {_pwp} {_pwl}")
check(PB.restore_dashes("712300005009000", _rulew["dashes"]) == "712300-005-009-000", "the Waller dashes come back at 6, 9 and 12")
_pbmitch = """
                         FIXTURE COUNTY TAX SALE OCTOBER 6TH, 2026
  1) Tax foreclosure sales are conducted by the Sheriff.
  Cause No.    Legal Description                  Minimum Bid    Account No.
  18102/       LOT 2 BLOCK 1380, FIXTURE,          $18,700.00     00326-00010-          (Bidder
  16912        ADDN 10                                            00090-000000          note)
  18154        LOT 5 BLOCK 134, FIXTURE ADDN       $10,700.00     01000-00134-
               VOL 842 PG 738                                     00005-000000
"""
_rulem = {"form": "geo_id_two_lines", "regex": r"(\d{5}-\d{5}-)[^\n]*\n[^\n]*?(\d{5}-\d{6})", "measured": "2 of 2 on the fixture"}
_pml, _pmp, _pmh = PB.parse_document(_pbmitch, _rulem)
check(_pmp == [] and [x["accounts"] for x in _pml] == [["00326-00010-00090-000000"], ["01000-00134-00005-000000"]],
      f"a geo id broken over two lines is read back as one key: {_pmp} {_pml}")
_rulej = {"form": "geo_id_dashed_for_dotted", "regex": r"\b(\d{3})-(\d{4})-(\d{5})\b", "join_with": ".", "measured": "1 of 1 on the fixture"}
check([x["accounts"] for x in PB.parse_document("FIXTURE COUNTY TAX SALE OCTOBER 6TH, 2026\nCause No.\n 1  T202100351  LOT 1  126-2800-11140  $1,000.00\n", _rulej)[0]] == [["126.2800.11140"]],
      "a rule's join_with puts the district's own separator between the groups")

# A replay parses a retained sheet under the county's CURRENT rule: a sheet
# fetched before its county had a rule (not accepted then) is read now.
with _tempfile.TemporaryDirectory() as _rd:
    _rp = os.path.join(_rd, "10-2026fixturetaxsale.pdf")
    with open(_rp, "w", encoding="utf-8") as _fh:
        _fh.write(_pbsheet)
    _rman = os.path.join(_rd, "manifest.json")
    with open(_rman, "w", encoding="utf-8") as _fh:
        json.dump({"complete": True, "retrieved_at": "2026-09-16T00:46:30+00:00", "source_date": "2026-09-16", "sha256": "x", "pages": {},
                   "docs": {"Fixture|fixture": {"accepted": False, "path": _rp, "county": "Fixture", "name": "fixture", "file_month": "2026-10",
                                                "problems": ["no measured account rule for this county's sheet in the registry (sale_list.pbfcm_account_form)"]}}}, _fh)
    _rs = PB.fetch_statewide(from_manifest=_rman, text_of=lambda p: open(p, encoding="utf-8").read(),
                             registry={"Fixture": {"county_fips": "48999", "sale_list": {"pbfcm_account_form": _rule13}}})
    _rdoc = _rs["docs"]["Fixture|fixture"]
    check(_rdoc["accepted"] is True and _rdoc["problems"] == [] and [x["accounts"] for x in _rdoc["listings"]] == [["0551790000014"], ["0551790000015"]],
          f"a replay reads a retained sheet under the rule the county has now, not the one it had when fetched: {_rdoc.get('problems')}")

# A county with a rule but no parcel index fails the gate for THAT reason,
# not for an identifier that "does not line up": nothing could attach.
with _tempfile.TemporaryDirectory() as _nd:
    _nrows = PB.rows_for("Fixture", {"Fixture|fixturepct1": {"accepted": True, "name": "fixturepct1", "sale_date": "2026-10-06", "url": "u", "sha256": "s", "path": "p",
                                                             "min_bids": 4, "listings": [{"n": 1, "accounts": ["0551790000014"]}, {"n": 2, "accounts": ["0551790000015"]}]}})
    _nres = SLS.run_county("Fixture", {"county_fips": "48999", "sale_list": {"pbfcm_account_form": _rule13}}, _nrows,
                          {"source_date": "2026-09-16", "retrieved_at": "2026-09-16T00:00:00+00:00", "manifest": None},
                          index_dir=os.path.join(_nd, "index"), cad_dir=_nd, reports_dir=os.path.join(_nd, "reports"), ledger=False, provider=PB.PBFCM)
    _nqa = json.load(open(os.path.join(_nd, "reports", "48999_pbfcm_qa.json"), encoding="utf-8")) if os.path.exists(os.path.join(_nd, "reports", "48999_pbfcm_qa.json")) else (_nres.get("qa") or _nres)
    _nmsg = " ".join(f.get("message", "") for f in (_nqa.get("findings") or []))
    check("no parcel index yet" in _nmsg and "does not line up" not in _nmsg and not _nqa.get("publishable"),
          f"a county without an index fails the gate for the missing index, not for its identifier: {_nmsg[:160]}")

# Every PBFCM rule the real registry carries is well formed: the regex
# compiles, the measurement that established it is dated and reasoned, dash
# positions are integers and a join separator is a string. A rule that fails
# here would silently make sheet_rule() return None and the county read as
# "no rule" on the next real run.
_live_pb = {c: e for c, e in R.load().items() if ((e.get("sale_list") or {}).get("pbfcm_account_form"))}
_pb_bad = []
for _c, _e in sorted(_live_pb.items()):
    _f = _e["sale_list"]["pbfcm_account_form"]
    if PB.sheet_rule(_e) is None:
        _pb_bad.append(f"{_c}: sheet_rule refuses it")
    for _k in ("form", "regex", "measured", "measured_on", "because"):
        if not str(_f.get(_k) or "").strip():
            _pb_bad.append(f"{_c}: no {_k}")
    if any(not isinstance(x, int) for x in (_f.get("dashes") or [])):
        _pb_bad.append(f"{_c}: dashes are not integers")
    if "join_with" in _f and not isinstance(_f["join_with"], str):
        _pb_bad.append(f"{_c}: join_with is not a string")
check(len(_live_pb) >= 10 and not _pb_bad, f"every registry PBFCM rule ({len(_live_pb)} counties) compiles and carries its measurement: {_pb_bad}")
_pbl, _pbp, _pbh = PB.parse_document(_pbsheet, _rule13)
check(_pbp == [] and _pbh["sale_date"] == "2026-10-06" and _pbh["min_bids"] == 4 and [x["accounts"] for x in _pbl] == [["0551790000014"], ["0551790000015"]],
      f"a labelled sheet yields its accounts in order, its title date and its minimum-bid count: {_pbp} {_pbh}")
check(PB.parse_document(_pbsheet, None)[1] == ["no measured account rule for this county's sheet in the registry (sale_list.pbfcm_account_form)"],
      "without a measured rule nothing is read and the reason is stated")
check("no account token under the county's rule" in " ".join(PB.parse_document(_pbsheet, {"form": "x", "regex": r"\bZZZ\d{3}\b", "measured": "m"})[1]),
      "a rule that finds nothing is a problem, not an empty acceptance")
_notice = "FIXTURE COUNTY TAX SALE OCTOBER 6, 2026\n1) Terms only. Cause No: none listed 0551790000014\n"
check("a notice without a list" in " ".join(PB.parse_document(_notice, _rule13)[1]), "a notice with no minimum-bid amounts is not a list")
check(PB.parse_document("Terms of sale\nnothing dated", _rule13)[1][0] == "the sheet states no sale date in its title", "an undated sheet is a problem")
check(PB.restore_dashes("L100000002001700", (5, 7, 10, 14)) == "L1000-00-002-0017-00" and PB.restore_dashes("X", ()) == "X", "dashes are restored where the rule says")
# The page: in-window sales only, precinct and district names resolved, unknown names reported once.
_reg_pb = {"Fixture": {"county_fips": "48999", "sale_list": {"pbfcm_account_form": _rule13}},
           "Jasper": {"county_fips": "48241"}, "Fort Bend": {"county_fips": "48157"}, "Broken": {"county_fips": "48998"}}
_pbpage = ('<a href="docs/taxdocs/sales/10-2026fixturepct1taxsale.pdf">Fixture Pct 1</a>'
           '<a href="docs/taxdocs/sales/10-2026kirbyvilletaxsale.pdf">Kirbyville</a>'
           '<a href="docs/taxdocs/sales/11-2026fortbendtaxsale.pdf">Fort Bend</a>'
           '<a href="docs/taxdocs/sales/01-2024fixturetaxsale.pdf">old</a>'
           '<a href="docs/taxdocs/sales/10-2026brokentaxsale.pdf">Broken</a>'
           '<a href="docs/taxdocs/sales/10-2026nowheretaxsale.pdf">Nowhere</a>'
           '<a href="docs/taxdocs/sales/03-17-2025lulingmanufacturedhomesale.pdf">Luling</a>')
_pblinks, _pbprob = PB.page_links(_pbpage, _reg_pb, today=_pbdate(2026, 9, 16))
check([(l["county"], l["name"], l["year"], l["month"]) for l in _pblinks] == [("Broken", "broken", 2026, 10), ("Fixture", "fixturepct1", 2026, 10), ("Fort Bend", "fortbend", 2026, 11), ("Jasper", "kirbyville", 2026, 10)]
      and _pbprob == ["the page links 'nowhere' for 10-2026, which is not a Texas county this registry knows"],
      f"the page yields in-window tax sales with their counties resolved; a past sale and a manufactured-home sale are skipped; an unknown name is a problem: {_pblinks} {_pbprob}")
# Records: no money, no year, suit confirmed, the stage in words, no point, no PII; Hidalgo's dashes restored as a property id.
_pbrows = PB.rows_for("Fixture", {"Fixture|fixturepct1": {"accepted": True, "name": "fixturepct1", "sale_date": "2026-10-06", "url": "u", "sha256": "s", "path": "p", "min_bids": 4, "listings": _pbl}})
check(len(_pbrows) == 2 and {r["account_nbr"] for r in _pbrows} == {"0551790000014", "0551790000015"}, "one row per document and account")
_pbrecs, _pbrej, _pbexc, _pbpts = PB.records_for("Fixture", "48999", _pbrows, {"source_date": "2026-09-16", "retrieved_at": "2026-09-16T00:00:00+00:00", "registry_cfg": _reg_pb["Fixture"]})
check(len(_pbrecs) == 2 and all(r.total_due is None and r.tax_year is None and r.source_property_id is None for r in _pbrecs), "a minimum bid is never a balance; no year is asserted")
check(all(r.delinquent_status == S.STATUS_SALE and r.tax_suit_evidence == S.SUIT_CONFIRMED and r.tax_sale_status for r in _pbrecs)
      and _pbrecs[0].tax_sale_stage == "scheduled for tax sale on 2026-10-06", "every record is a scheduled sale under a confirmed suit")
check(_pbpts == {} and all(getattr(r, f, None) in (None, "", [], {}) for r in _pbrecs for f in S.PII_FIELDS), "no point, and no name, legal or address reaches a record")
_hidcfg = {"county_fips": "48215", "sale_list": {"pbfcm_account_form": {"form": "geo_id_dashless", "regex": r"\b[A-Z]\d{15}\b", "dashes": [5, 7, 10, 14], "measured": "8 of 8"}}}
_hidrec = PB.records_for("Hidalgo", "48215", [{"uid": "u", "account_nbr": "L100000002001700", "sale_date": "2026-10-06"}], {"registry_cfg": _hidcfg})[0][0]
check(_hidrec.source_property_id == "L1000-00-002-0017-00" and "geo_id_dashless" in (_hidrec.property_id_rule or ""), "a dashless geo id is carried restored, under the rule's name")
check(PB.records_for("Broken", "48998", _pbrows, {"registry_cfg": {}})[1][0]["reason"] == "no measured PBFCM account rule for this county in the registry", "no rule, no record")
# The read: a county without a rule is fetched and not accepted; a read with one unaccepted document is not complete; a replay keeps its date.
_pbraw = os.path.join(_TMP, "pbfcm_raw"); os.makedirs(_pbraw, exist_ok=True)
_pbdocs = {"https://www.pbfcm.com/docs/taxdocs/sales/10-2026fixturepct1taxsale.pdf": _pbsheet,
           "https://www.pbfcm.com/docs/taxdocs/sales/10-2026brokentaxsale.pdf": _pbsheet.replace("FIXTURE COUNTY PCT 1", "BROKEN COUNTY")}
_pbpage2 = ('<a href="docs/taxdocs/sales/10-2026fixturepct1taxsale.pdf">Fixture Pct 1</a>'                       # the read: only counties the fixture registry knows
            '<a href="docs/taxdocs/sales/10-2026brokentaxsale.pdf">Broken</a>'
            '<a href="docs/taxdocs/sales/01-2024fixturetaxsale.pdf">old</a>')
def _pbfetch(url, key, *, filename=None, expect=None):
    body = _pbpage2 if url == PB.PAGE else _pbdocs.get(url)
    if body is None:
        return {"ok": False, "error": "HTTP 404"}
    pth = os.path.join(_pbraw, filename or "x")
    with open(pth, "w", encoding="utf-8") as fh:
        fh.write(body)
    return {"ok": True, "path": pth, "sha256": hashlib.sha256(body.encode()).hexdigest(), "bytes": len(body)}
_reg_pb2 = {"Fixture": _reg_pb["Fixture"], "Broken": _reg_pb["Broken"]}
_C3RAW, _C3LED = C.RAW, C.LEDGER
C.RAW, C.LEDGER = _pbraw, os.path.join(_pbraw, "ledger.json")
try:
    _pbsnap = PB.fetch_statewide(fetch=_pbfetch, text_of=lambda p: open(p, encoding="utf-8").read(), registry=_reg_pb2, today=_pbdate(2026, 9, 16))
    check(_pbsnap["ok"] and _pbsnap["complete"] is False and _pbsnap["docs"]["Fixture|fixturepct1"]["accepted"]
          and not _pbsnap["docs"]["Broken|broken"]["accepted"] and "no measured account rule" in _pbsnap["docs"]["Broken|broken"]["problems"][0],
          "the county with a measured rule is accepted; the county without one is fetched, retained and not accepted; the read is not complete")
    check(os.path.exists(_pbsnap["manifest"]) and "Broken|broken" in json.load(open(_pbsnap["manifest"]))["docs"], "the manifest records the unaccepted document")
    _reg_pb2["Broken"] = {"county_fips": "48998", "sale_list": {"pbfcm_account_form": _rule13}}
    _pbsnap2 = PB.fetch_statewide(fetch=_pbfetch, text_of=lambda p: open(p, encoding="utf-8").read(), registry=_reg_pb2, today=_pbdate(2026, 9, 16))
    check(_pbsnap2["complete"] is True and _pbsnap2["fresh"], "every in-window document accepted makes the read complete")
    _pbrep = PB.fetch_statewide(from_manifest=_pbsnap2["manifest"], text_of=lambda p: open(p, encoding="utf-8").read(), registry=_reg_pb2)
    check(_pbrep["fresh"] is False and _pbrep["retrieved_at"] == _pbsnap2["retrieved_at"] and len(_pbrep["docs"]["Fixture|fixturepct1"]["listings"]) == 2,
          "a replay keeps the original read's date and re-reads the retained documents")
    _pbbad = PB.fetch_statewide(fetch=lambda url, key, *, filename=None, expect=None: {"ok": False, "error": "HTTP 503"}, registry=_reg_pb2)
    check(not _pbbad["ok"] and not _pbbad["complete"], "the page not fetching is a read nobody may act on")
finally:
    C.RAW, C.LEDGER = _C3RAW, _C3LED
check(C.HOST_INTERVAL_S.get("pbfcm.com") == 10.0, "the firm's host is read at ten-second intervals")

# ------------------------------------------- the county's own control totals, three more vendors
section("three more counties' own control totals: ACT's TRW summary, Tarrant's Stats.txt, Collin's AS member")
import reconcile as RC2, zipfile as _zf
_rd = _tf.mkdtemp()
def _fw(fields):
    """A 534-byte ACT line from a few named slices."""
    line = [" "] * 534
    for start, width, val in fields:
        v = str(val).rjust(width, "0") if str(val).isdigit() else str(val).ljust(width)
        line[start:start + width] = list(v[:width])
    return "".join(line)
_act_cfg = {"adapter": "fixed_width", "record_length": 534, "encoding": "latin-1", "implied_decimals": 2,
            "columns": {"tax_year": [34, 4], "taxing_unit": [38, 4], "levy": [76, 11], "levy_balance": [110, 11]},
            "fields": {"tax_year": "tax_year", "taxing_unit": "taxing_unit", "original_levy": "levy", "base_tax": "levy_balance"},
            "reconcile": {"kind": "act_trw_summary"}}
_rows = [_fw([(34, 4, "2024"), (38, 4, "0010"), (76, 11, 123456), (110, 11, 100000)]),
         _fw([(34, 4, "2024"), (38, 4, "0010"), (76, 11, 50), (110, 11, 50)]),
         _fw([(34, 4, "2023"), (38, 4, "0020"), (76, 11, 99), (110, 11, 1)])]
_summary = ("Date:01/01/2026        TAX COLLECTION SYSTEM  -  TEST\n  JR     Year          Count                   Levy               Levy Due\n"
            "0010     2024              2               1,235.06               1,000.50\n \nTotals For 0010            2               1,235.06               1,000.50\n"
            "0020     2023              1                    .99                    .01\n \nFinal Totals               3               1,236.05               1,000.51\n")
_actzip = os.path.join(_rd, "trw.zip")
with _zf.ZipFile(_actzip, "w") as z:
    z.writestr("usr2/spool/act/flat404.TEST.20260101.1", "\n".join(_rows) + "\n")
    z.writestr("usr2/spool/act/tcs404p.TEST.20260101.1", _summary)
_r = RC2.check(_actzip, _act_cfg)
check(_r["ok"] and _r["keys"] == 2 and _r["mismatched"] == 0 and _r["final_totals"]["data"] == [3, "1236.05", "1000.51"]
      and "Final Totals do too" in _r["note"],
      "ACT's summary reconciles per jurisdiction and year on count, levy and levy due — implied decimals honoured — and the Final Totals line as well")
with _zf.ZipFile(_actzip, "w") as z:
    z.writestr("usr2/spool/act/flat404.TEST.20260101.1", "\n".join(_rows[:2]) + "\n")
    z.writestr("usr2/spool/act/tcs404p.TEST.20260101.1", _summary)
_r = RC2.check(_actzip, _act_cfg)
check(not _r["ok"] and _r["mismatched"] == 1 and any(d["key"] == "0020/2023" for d in _r["detail"]) and "differ from the data read" in _r["note"],
      "a row the file lost against its own summary is a mismatch named by jurisdiction and year, and the Final Totals disagree")
with _zf.ZipFile(_actzip, "w") as z:
    z.writestr("usr2/spool/act/flat404.TEST.20260101.1", "\n".join(_rows) + "\n")
check(RC2.check(_actzip, _act_cfg)["available"] is False, "a zip without the summary member reports the control as unavailable, never as passed")
# Tarrant's Stats.txt
_tar_cfg = {"record_length": 267, "encoding": "latin-1", "columns": {"amount_due": [78, 12]}, "fields": {"base_tax": "amount_due"},
            "reconcile": {"kind": "tarrant_stats", "stats_member": "Stats.txt", "data_member": "Rec.DAT"}}
def _tl(due):
    line = [" "] * 267; line[78:90] = list(f"{due:012.2f}"); return "".join(line)
_tarzip = os.path.join(_rd, "tar.zip")
with _zf.ZipFile(_tarzip, "w") as z:
    z.writestr("Rec.DAT", "\n".join([_tl(10.5), _tl(0), _tl(2331.59)]) + "\n")
    z.writestr("Stats.txt", "Account Totals For        : TaxRoll\nTotal Master Records      : 5\nTotal Receivable Records  : 3\nTotal Amount Due          : $2,342.09\n")
_r = RC2.check(_tarzip, _tar_cfg)
check(_r["ok"] and _r["control_total"] == "2342.09" and "3 receivable records" in _r["note"],
      "Tarrant's Stats.txt reconciles the receivable record count and the total amount due over every roll code")
with _zf.ZipFile(_tarzip, "w") as z:
    z.writestr("Rec.DAT", "\n".join([_tl(10.5), _tl(0)]) + "\n")
    z.writestr("Stats.txt", "Total Receivable Records  : 3\nTotal Amount Due          : $2,342.09\n")
_r = RC2.check(_tarzip, _tar_cfg)
check(not _r["ok"] and {d["field"] for d in _r["detail"]} == {"records", "amount_due"}, "a short Rec.DAT fails both the count and the total")
with _zf.ZipFile(_tarzip, "w") as z:
    z.writestr("Rec.DAT", "\n".join([_tl(10.5), _tl(0), _tl(2331.59)]) + "\n")
    z.writestr("Stats.txt", "Total Receivable Records  : 3\nTotal Amount Due          : $2,300.00\n")
_r = RC2.check(_tarzip, _tar_cfg)
_f = V2.reconciliation_findings(_r)
check(not _r["ok"] and _r.get("partial") is True and "NOT reconciled" in _r["note"] and "42.09" in _r["note"]
      and _f[0]["severity"] == "WARN" and "reconcile only in part" in _f[0]["message"],
      "a count that reconciles beside a total that does not is reported as partial: ok stays False with the exact difference, and the gate warns instead of refusing")
# Collin's AS member
_col_cfg = {"record_length": 224, "encoding": "latin-1", "columns": {"tax_year": [30, 4], "amount_due": [75, 12]},
            "fields": {"tax_year": "tax_year", "base_tax": "amount_due"}, "reconcile": {"kind": "collin_as_summary"}}
def _cl(year, due):
    line = [" "] * 224; line[30:34] = list(year); line[75:87] = list(f"{due:012.2f}"); return "".join(line)
_colzip = os.path.join(_rd, "col.zip")
with _zf.ZipFile(_colzip, "w") as z:
    z.writestr("AR091226.DAT", "\n".join([_cl("2024", 23.14), _cl("2024", 1.86), _cl("2016", 5)]) + "\n")
    z.writestr("AS091226.DAT", "Year\tCount\tAmountDue\n2016\t1\t5.00\n2024\t2\t25.00\nALL\t3\t30.00\n")
_r = RC2.check(_colzip, _col_cfg)
check(_r["ok"] and _r["keys"] == 2 and _r["final_totals"]["data"] == [3, "30.00"] and "ALL line does too" in _r["note"],
      "Collin's AS member reconciles per tax year and on its ALL line")
with _zf.ZipFile(_colzip, "w") as z:
    z.writestr("AR091226.DAT", "\n".join([_cl("2024", 23.14), _cl("2024", 1.86), _cl("2016", 5)]) + "\n")
    z.writestr("AS091226.DAT", "Year\tCount\tAmountDue\n2016\t1\t5.00\n2024\t2\t25.01\nALL\t3\t30.01\n")
_r = RC2.check(_colzip, _col_cfg)
check(not _r["ok"] and _r["detail"][0]["key"] == "2024" and _r["detail"][0]["field"] == "amount_due", "a cent's disagreement in one year is a mismatch, not a rounding")
check(all(k in RC2.RECONCILERS for k in ("act_trw_summary", "tarrant_stats", "collin_as_summary")), "the three kinds are dispatchable by name from a county's config")

print(f"\n{FAILED} FAILED" if FAILED else "\nall tax-delinquency tests passed")
raise SystemExit(1 if FAILED else 0)


# ------------------------------------------------- Denton's master-roll bridge
section("Denton's master roll: a cut geo id is completed only where the index holds one parcel under it")
import zipfile as _dzf                       # noqa: E402


def _mm_line(acct, roll, key, sptb="001"):
    line = acct.ljust(30) + sptb + roll + " " * 124 + "000000.000000" + key.ljust(30)
    return (line + " " * (950 - len(line)))[:950] + "\r\n"


_den_apns = {"SL2957A-00000D-0000-0028-0000", "SD5194A-000000N-0000-0020-0000", "SC0032A-000009-0000-0000-0002",
             "SC0032A-000009-0000-0000-0003", "SJ0188A-000002-0000-0004-000R", "A0734A-000-0009-0000",
             "X0001A-00000A-0000-0001-0000"}
_den_dir = tempfile.mkdtemp()
_den_zip = os.path.join(_den_dir, "TaxRoll_V1_20260908_084508.zip")
with _dzf.ZipFile(_den_zip, "w") as _z:
    _z.writestr("MM090826.DAT", "".join([
        _mm_line("1DEN", "001", "SL2957A-00000D-0000-0028-"),      # a 29-char id cut after its dash: completed
        _mm_line("2DEN", "001", "SD5194A-000000N-0000-0020"),      # a 30-char id cut before its last group: completed
        _mm_line("3DEN", "001", "SC0032A-000009-0000-0000-"),      # siblings under the prefix: ambiguous, dropped
        _mm_line("4DEN", "001", "SJ0188A-000002-0000-0004-"),      # the only parcel ends in 000R: left unmatched
        _mm_line("5DEN", "001", "A0734A-000-0009-0000"),           # written in full, 20 chars: verbatim
        _mm_line("6DEN", "001", "X0001A-00000A-0000-0001-0000"),   # written in full, 29 chars: verbatim, and the held-out check
        _mm_line("7TAR", "001", "SL2957A-00000D-0000-0028-"),      # Tarrant CAD's real property: outside the county
        _mm_line("8DEN", "002", "SL2957A-00000D-0000-0028-"),      # personal property on a lot: not real
        _mm_line("9DEN", "001", "ZZ9999A-000000-0000-0001-"),      # no parcel under the prefix
        _mm_line("10-1DEN", "001", "A0734A-000-0009-0000"),        # a split interest on 5DEN's parcel: many-to-one, counted
        _mm_line("11DEN", "001", ""),
    ]))
    _z.writestr("MR090826.DAT", "")
    _z.writestr("MS090826.DAT", "Year\tCount\tAmountDue\r\n")
    _z.writestr("TU090826.DAT", "")
_dm, _ds, _dx = XW.build_denton(_den_zip, _den_apns)
check(_dm == {"1DEN": "SL2957A-00000D-0000-0028-0000", "2DEN": "SD5194A-000000N-0000-0020-0000",
              "5DEN": "A0734A-000-0009-0000", "6DEN": "X0001A-00000A-0000-0001-0000", "10-1DEN": "A0734A-000-0009-0000"},
      "the two cut spellings complete to the one parcel under them, full-length keys join verbatim; siblings, "
      "other endings, foreign districts, personal property and unknown prefixes do not join")
check(_ds["ambiguous_prefix"] == 1 and _ds["prefix_other_suffix"] == 1 and _ds["no_parcel_under_prefix"] == 1
      and _ds["empty_key"] == 1 and _ds["key_collisions"] == 1 and _ds["distinct_parcels"] == 4
      and _ds["matched_zero_completed_dash"] == 1 and _ds["matched_zero_completed_group"] == 1 and _ds["matched_verbatim"] == 3,
      "every refusal is counted by its reason, and a split interest is many-to-one rather than a collision to resolve")
check(_ds["real_property_other_district"] == 1 and "7TAR" not in _dx["real_accounts"] and "8DEN" not in _dx["real_accounts"]
      and set(_dx["real_accounts"]) == {"1DEN", "2DEN", "3DEN", "4DEN", "5DEN", "6DEN", "9DEN", "10-1DEN", "11DEN"},
      "real_accounts is the master's real property with the Denton tag; another district's real property and "
      "Denton's personal property are outside it")
check(_ds["rule_validation"] == {"tested": 1, "right": 1, "abstained": 0, "wrong": 0},
      "a key the county wrote in full, cut to the field's width, comes back as itself")
check(_dx["map_confidence"] == {"5DEN": S.MATCH_EXACT, "6DEN": S.MATCH_EXACT, "10-1DEN": S.MATCH_EXACT},
      "a key the county wrote in full is EXACT; a completed one takes the crosswalk's HIGH")
_dpre = XW.denton_prefixes(_den_apns)
check(XW.denton_complete("SL2957A-00000D-0000-0028-", _den_apns, _dpre) == ("SL2957A-00000D-0000-0028-0000", "zero_completed_dash")
      and XW.denton_complete("SD5194A-000000N-0000-0020", _den_apns, _dpre)[1] == "zero_completed_group"
      and XW.denton_complete("SL2957A-00000D-0000-002", _den_apns, _dpre) == (None, "unmatched_key_form")
      and XW.denton_complete("sl2957a-00000d-0000-0028-0000".upper(), _den_apns, _dpre) == ("SL2957A-00000D-0000-0028-0000", "verbatim"),
      "only a key of exactly the field's width is treated as cut; any other length joins verbatim or not at all")
_den_zip2 = os.path.join(_den_dir, "TaxRoll_V1_20260908_085155.zip")
with _dzf.ZipFile(_den_zip2, "w") as _z:
    _z.writestr("AM090826.DAT", _mm_line("1DEN", "001", "SL2957A-00000D-0000-0028-"))
try:
    XW.build_denton(_den_zip2, _den_apns)
    _refused = False
except SystemExit as e:
    _refused = "MM" in str(e)
check(_refused, "the builder refuses the delinquent archive: its master lists only debtors and cannot define the roll's reach")
_den_out_dir, XW.OUT_DIR = XW.OUT_DIR, _den_dir
try:
    _den_xw_path = XW.write("DentonTest", _dm, source="test", method="test", stats=_ds, confidence=S.MATCH_HIGH, because="test", extra=_dx)
finally:
    XW.OUT_DIR = _den_out_dir
_den_xw = M.load_crosswalk("DentonTest", directory=_den_dir)
check(_den_xw.confidence == S.MATCH_HIGH and _den_xw.confidence_of("1DEN") == S.MATCH_HIGH
      and _den_xw.confidence_of("5DEN") == S.MATCH_EXACT and _den_xw.confidence_of("nope") == S.MATCH_HIGH
      and set(_den_xw.real_accounts) == set(_dx["real_accounts"]) and _den_xw.defines_roll_reach,
      "the written crosswalk carries the per-key strength, the roll's reach, and answers confidence_of per key")
_dk = M.ParcelKeys("Denton")
_dk.by_account = {a: a for a in _den_apns}
_dk.parcel_count = len(_den_apns)
_drecs = [mk(source_account_number=a, normalized_account_number=a, delinquent_status=S.STATUS_DELINQUENT)
          for a in ("1DEN", "5DEN", "3DEN", "SL2957A-00000D-0000-0028-0000")]
_drecs, _dnot = M.split_by_master(_drecs, _den_xw, "Denton")
_drep = M.match_records(_drecs, _dk, crosswalk=_den_xw, crosswalk_only=True)
check(len(_dnot) == 1 and _dnot[0].source_account_number == "SL2957A-00000D-0000-0028-0000"
      and _drep["by_confidence"].get(S.MATCH_HIGH) == 1 and _drep["by_confidence"].get(S.MATCH_EXACT) == 1
      and _drecs[0].parcel_id == "SL2957A-00000D-0000-0028-0000" and _drecs[0].match_confidence == S.MATCH_HIGH
      and _drecs[1].parcel_id == "A0734A-000-0009-0000" and _drecs[1].match_confidence == S.MATCH_EXACT
      and _drecs[2].parcel_id is None and _drep["unmatched"] == 1,
      "a completed key attaches at HIGH and a full one at EXACT; an ambiguous account stays unmatched; "
      "an apn written as an account is not on the master and is excluded, never matched by coincidence")

# ------------------------------------------- the newest link, when two tie
section("a tie between same-date links is settled by what the archives open on")
_tie_page = ('<a href="Download.ashx?file=TaxRoll_V1_20260908_085155.zip">x</a> '
             '<a href="Download.ashx?file=TaxRoll_V1_20260908_084508.zip">y</a> '
             '<a href="Download.ashx?file=TaxRoll_V1_20260901_085155.zip">old</a>')
_tie_pat = r"TaxRoll_V1_(?P<y>\d{4})(?P<m>\d{2})(?P<d>\d{2})_\d{6}\.zip"
_tie_pg = "https://apps.dentoncounty.gov/website/taxfiles/"
_probed = []


def _probe_ok(u):
    _probed.append(u)
    return {"member": "AM090826.DAT" if "085155" in u else "MM090826.DAT"}


_tie = C.latest_link(_tie_pg, _tie_pat, html=_tie_page, member=r"^A[MRS]\d{6}\.DAT$", probe=_probe_ok)
check(_tie["ok"] and _tie["url"].endswith("085155.zip") and _tie["tied"] == 2 and _tie["member"] == "AM090826.DAT"
      and _tie["source_date"] == "2026-09-08" and len(_probed) == 2 and not any("20260901" in u for u in _probed),
      "the newest date's two links are both probed, the older one is not, and the one opening on an A-member wins")
_tie2 = C.latest_link(_tie_pg, _tie_pat, html=_tie_page, member=r"^A[MRS]\d{6}\.DAT$", probe=lambda u: {"member": "MM090826.DAT"})
_tie3 = C.latest_link(_tie_pg, _tie_pat, html=_tie_page, member=r"^A[MRS]\d{6}\.DAT$", probe=lambda u: {"member": "AM090826.DAT"})
_tie4 = C.latest_link(_tie_pg, _tie_pat, html=_tie_page, member=r"^A[MRS]\d{6}\.DAT$", probe=lambda u: {"member": None, "error": "HTTP 503"})
check(not _tie2["ok"] and "0 of the 2" in _tie2["error"] and not _tie3["ok"] and "2 of the 2" in _tie3["error"]
      and not _tie4["ok"] and "HTTP 503" in _tie4["error"],
      "no link opening on the wanted member, or two, or a probe that fails, is an error the caller falls back from — never a guess")
_tie5 = C.latest_link(_tie_pg, _tie_pat, html=_tie_page)
check(_tie5["ok"] and _tie5["tied"] == 2 and _tie5["url"].endswith("085155.zip") and _tie5["member"] is None,
      "without a member rule the first of the tied links stands, as before, and the tie is reported")
_hb = open(_den_zip, "rb").read(64)
check(C.zip_first_member(_hb) == "MM090826.DAT" and C.zip_first_member(b"<html>not a zip") is None
      and C.zip_first_member(_hb[:20]) is None and C.zip_first_member(b"") is None,
      "the first member's name is read from the first local header; anything else is None")
check(C.snapshot_name("https://apps.dentoncounty.gov/website/taxfiles/Download.ashx?file=TaxRoll_V1_20260908_085155.zip") == "TaxRoll_V1_20260908_085155.zip"
      and C.snapshot_name("https://www.dallascounty.org/Assets/uploads/docs/tax/trw/trwfile.752447.zip") == "trwfile.752447.zip"
      and C.snapshot_name("https://x/y/roll.csv?download=1&file=other.zip") == "roll.csv"
      and C.snapshot_name("https://x/y/") == "download" and C.snapshot_name("https://x/y/?f=../a.zip") == "a.zip"
      and C.snapshot_name("https://x/go.php", "given.zip") == "given.zip" and C.snapshot_name("https://x/go.php?x=1") == "go.php",
      "a handler URL's snapshot takes the county's file name from its query; a real file name in the path keeps it")
with _dzf.ZipFile(_den_zip) as _z:
    check(ST.zip_member(_z, pattern=r"^MM\d+\.DAT$") == "MM090826.DAT" and ST.zip_member(_z) == "MM090826.DAT"
          and ST.zip_member(_z, member="MS090826.DAT") == "MS090826.DAT",
          "a member is chosen by name, else by the one pattern match, else by size")
    _zm_bad = []
    for _pat in (r"^AR\d+\.DAT$", r"\.DAT$"):
        try:
            ST.zip_member(_z, pattern=_pat)
            _zm_bad.append(False)
        except ValueError as e:
            _zm_bad.append("exactly one" in str(e))
    try:
        ST.zip_member(_z, member="nope.DAT")
        _zm_bad.append(False)
    except ValueError as e:
        _zm_bad.append("no member" in str(e))
    check(all(_zm_bad) and len(_zm_bad) == 3,
          "a pattern matching nothing or several members, or a named member that is absent, is an error and never the largest member")
_zm_lines = list(ST.iter_lines(_den_zip, member_pattern=r"^MS\d+\.DAT$"))
check(_zm_lines == ["Year\tCount\tAmountDue"], "iter_lines reads the member the pattern names")
for _name, _c in sorted(R.load().items()):
    _ing = _c.get("ingestion") or {}
    for _k in ("zip_member_pattern",):
        if _ing.get(_k):
            import re as _re2
            _re2.compile(_ing[_k])
            check(True, f"{_name}'s {_k} compiles")
    if (_ing.get("latest") or {}).get("member"):
        import re as _re3
        _re3.compile(_ing["latest"]["member"])
        check(bool((_ing.get("latest") or {}).get("because")), f"{_name}'s latest-link member rule says why")
