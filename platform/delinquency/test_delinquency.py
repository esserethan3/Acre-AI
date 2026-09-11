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
if not _m["parcels_measured"]:
    note("parcel weighting not measured here — the parquet index holds licensed parcel data "
         "and is not in the repository, so every parcel figure is zero. The county-weighted "
         "checks above still ran.")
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


print(f"\n{FAILED} FAILED" if FAILED else "\nall tax-delinquency tests passed")
raise SystemExit(1 if FAILED else 0)
