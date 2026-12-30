"""What each surface-water right's holder REPORTED diverting, year by year,
from TCEQ's published water use data → data/water/water_rights_use.json.

AUTHORIZED IS NOT USED. The water-rights store (build_water_rights.py) holds
what each right AUTHORIZES; this holds what its holder REPORTED taking under
it, in the annual Water Use Report every holder outside a watermaster area
must file (Texas Water Code 11.031). TCEQ publishes the returns in three
workbooks -- before 1990, 1990-1999, 2000-2014 -- and nothing after 2014 in
bulk. A right authorized for 10,000 acre-feet that reported 200 in every year
it filed is a different thing from one that reported 9,800, and until now the
line could not tell them apart.

A RIGHT IS ITS INSTRUMENT AND ITS NUMBER. Permits, certificates of adjudication,
claims, certified filings and contracts are each numbered in a series of their
own, so a row belongs to the right that its type code and its number name
together (build_water_rights.key). And in the file before 1990 the number
beside a permit's row is that of its APPLICATION; the permit's own stands in
PermitNo. Until 2026-12-30 this store was kept by the bare number: 15,731
rights were told as 7,097, each the sum of up to five that share nothing but
the number. The files print the basin beside every row and the rights workbooks
print it beside every right, so the reading is checked by it: a build stops
where fewer than 98 % of the rows lie in their right's basin.

WHAT IS KEPT AND WHAT IS NOT. Per right and year: the twelve monthly diverted
amounts summed over its rows (one a use, and one a holder where it has several),
the use code, whether TCEQ RECEIVED a report that year. Per right: the series,
the latest report, the most in any year, the mean of the last five reports, and
the authorized amount from the rights store beside it. A right that TCEQ's
workbooks no longer list, most of them claims, filings and permits from before
their adjudication under another number, is counted and left out.
The holder's name columns (organisation, first, middle, last, prefix, suffix,
owner), the facility name, the application number and the free-text remarks
are dropped at the row, unread: a right is a public instrument and its holder
is on TCEQ's site, but nothing here needs a name and nothing here publishes
one.

A YEAR WITH NO REPORT IS NOT A YEAR OF NO USE. The 1990-2014 rows carry a
"report received" flag, and every row flagged "no" carries zeros -- 25,686 of
them in 2000-2014 alone, against 3 rows flagged "no" with a positive amount.
Those zeros are not measurements; they are published here as None and counted
as years with no report. Before 1990 the flag does not exist and a row whose
total is blank is treated the same way.

THE UNIT IS ACRE-FEET, FROM TCEQ'S OWN FORM. The data dictionary for these
files defines the code columns and not the amount columns, so the unit was
taken from the reporting instruments rather than assumed: TCEQ's Water Use
Report template heads every amount column "(AF)", and its instructions for
filing online say amounts may be reported in acre-feet or gallons and that
gallons are converted to acre-feet at 325,851.428571 gallons per acre-foot
(both read 2026-09-18). The reading is then checked against the rights store:
on the 2000-2014 window the median right's largest report is 23% of its
authorized acre-feet and 80% of rights stay within it. The exceptions are
published as recorded and flagged, never scaled: a power-generation right
reporting 300,000 against an authorized 1,024 is either non-consumptive
cooling water reported as diverted or a reporting error, and the clause says
which two things it could be.

WATERMASTER AREAS. TCEQ describes the files as non-watermaster areas, and the
rows are measured rather than trusted: rights the store places in the Brazos,
Concho, South Texas and Rio Grande watermaster areas do appear (the Brazos
watermaster began in 2014, so a right's area today is not its area in the
reporting year). Whatever the reason, a right in a watermaster area whose
reports are not here is recorded as having no published report, never as
unused.
"""
from __future__ import annotations
import argparse, collections, datetime as dt, json, os, sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_water_rights                                               # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "water", "raw", "water_rights_use")
OUT = os.path.join(ROOT, "data", "water", "water_rights_use.json")
RIGHTS = os.path.join(ROOT, "data", "water", "water_rights.json")
PUMPAGE = os.path.join(ROOT, "data", "water", "entity_pumpage.json")
CONNECTIONS = os.path.join(ROOT, "data", "water", "pws_connections.json")
BASE = "https://www.tceq.texas.gov/downloads/permitting/water-rights/"
PAGE = "https://www.tceq.texas.gov/permitting/water_rights/wr-permitting/wrwud"
VERSION = "wr-use-2"
FILES = (
    ("wr-water-use-data-pre1990.xlsx", "pre1990"),
    ("wr-water-use-data-1990through1999.xlsx", "1990_1999"),
    ("wr-water-use-data-2000through2014.xlsx", "2000_2014"),
)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# Column names per workbook, as the workbooks spell them; anything not named
# here is never read.
LAYOUT = {
    "pre1990": {"no": "WRNo", "permit": "PermitNo", "type": "WRType", "year": "Year",
                "use": "UseCode", "basin": "BasinCode",
                "total": "TotalAmt", "received": None,
                "months": tuple(f"{m}Amt" for m in MONTHS), "twdb": None},
    "1990_1999": {"no": "Water Right Number", "permit": None, "type": "Water Right Type",
                  "year": "Year", "use": "Use Code",
                  "basin": "River Basin", "total": None, "received": "Water Use Report Received?",
                  "months": ("Jan Diverted Amount", "Feb Diverted Amount", "March Diverted Amount", "April Diverted Amount",
                             "May Diverted Amount", "June Diverted Amount", "July Diverted Amount", "August Diverted Amount",
                             "Sept Diverted Amount", "Oct Diverted Amount", "Nov Diverted Amount", "Dec Diverted Amount"),
                  "twdb": "TWDB Acct No"},
    "2000_2014": {"no": "WRNo", "permit": None, "type": "WRType", "year": "Year",
                  "use": "UseCode", "basin": "BasinCode",
                  "total": None, "received": "WURReceived",
                  "months": tuple(f"{m}DivAmt" for m in MONTHS), "twdb": "TWDBAcctNo"},
}
# The columns that are DROPPED AT THE ROW and never read: a holder's name in
# any of its parts, the facility, the remarks, the application's number.
NEVER_READ = ("LastOrgName", "FirstName", "MiddleName", "Prefix", "Suffix", "OwnerName", "FacilityName",
              "Facility Name", "Last or Organization Name", "First Name", "Middle Name", "AppNo", "App Number",
              "WURRemarks")
# TCEQ's data dictionary for the water use files (read 2026-09-18).
USE_CODES = {"1": "municipal/domestic", "2": "industrial", "3": "irrigation", "4": "mining", "5": "hydroelectric",
             "6": "navigation", "7": "recreation", "8": "other", "9": "recharge", "11": "domestic and livestock only",
             "13": "storage"}
# Its type codes as the rights workbooks name the instruments, and its basin codes. A row of type 4 (returned or
# withdrawn) or 5 (dismissed or rejected) is an application that became no right.
INSTRUMENTS = {"1": "WRPERM", "2": "CL", "3": "CF", "6": "ADJ", "8": "WRTP", "9": "WSC"}
BASINS = dict(enumerate((
    "Canadian", "Red", "Sulphur", "Cypress", "Sabine", "Neches", "Neches-Trinity", "Trinity", "Trinity-San Jacinto",
    "San Jacinto", "San Jacinto-Brazos", "Brazos", "Brazos-Colorado", "Colorado", "Colorado-Lavaca", "Lavaca",
    "Lavaca-Guadalupe", "Guadalupe", "San Antonio", "San Antonio-Nueces", "Nueces", "Nueces-Rio Grande", "Rio Grande"),
                        1))
SAME_BASIN = 0.98
LAST_N = 5
OVER = 2.0      # reported more than twice the authorized diversion is flagged, never scaled
# THE AUTHORIZED AMOUNT IS TODAY'S. A right adjudicated in the 1970s or amended
# since may have reported, in 1962, against terms that no longer exist, so the
# comparison with the rights store is made on the recent window only; the
# older reports are published as the record they are and compared with nothing.
RECENT_FROM = 2000


class SourceNotAsDeclared(Exception):
    pass


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _year(v):
    try:
        y = int(str(v).strip()[:4])
        return y if 1900 < y < 2100 else None
    except ValueError:
        return None


def read_workbook(path: str, key: str) -> tuple[list[dict], dict]:
    """Rows of one workbook, projected to the named columns only."""
    lay = LAYOUT[key]
    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = [str(c).strip() if c is not None else "" for c in next(it)]
    ix = {h: i for i, h in enumerate(header)}
    need = [lay["no"], lay["type"], lay["year"], lay["use"], lay["basin"]] + list(lay["months"])
    need += [c for c in (lay["permit"], lay["total"], lay["received"], lay["twdb"]) if c]
    missing = [c for c in need if c not in ix]
    if missing:
        raise SourceNotAsDeclared(f"{os.path.basename(path)}: columns missing {missing}; header is {header}")
    rows, n, unusable, no_right = [], 0, 0, 0
    for r in it:
        n += 1
        no, yr = r[ix[lay["no"]]], _year(r[ix[lay["year"]]])
        if no is None or yr is None:
            unusable += 1
            continue
        kind = str(r[ix[lay["type"]]] or "").strip()
        if lay["permit"] and kind == "1":
            no = r[ix[lay["permit"]]]                   # (an application's row: the permit that came of it, or none)
        if kind not in INSTRUMENTS or not str(no or "").strip(" 0"):
            no_right += 1
            continue
        months = [_num(r[ix[c]]) for c in lay["months"]]
        total = _num(r[ix[lay["total"]]]) if lay["total"] else None
        if total is None and any(m is not None for m in months):
            total = sum(m or 0.0 for m in months)
        if lay["received"]:
            received = str(r[ix[lay["received"]]] or "").strip().lower() == "yes"
        else:
            received = total is not None
        rows.append({
            "right": build_water_rights.key(INSTRUMENTS[kind], no), "kind": INSTRUMENTS[kind], "year": yr,
            "use": str(r[ix[lay["use"]]] or "").strip().split(" ")[0],
            "basin": BASINS.get(int(_num(r[ix[lay["basin"]]]) or 0)),
            "diverted": (total if received else None), "received": received,
            "twdb": (str(r[ix[lay["twdb"]]]).strip() if lay["twdb"] and r[ix[lay["twdb"]]] else None),
        })
    dropped = [c for c in NEVER_READ if c in ix]
    return rows, {"file": os.path.basename(path), "rows": n, "unusable_rows": unusable, "rows_of_no_right": no_right,
                  "columns_never_read": dropped, "sha256": _sha(path), "bytes": os.path.getsize(path)}


def _sha(path: str) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(out_path: str = OUT) -> dict:
    with open(RIGHTS, encoding="utf-8") as fh:
        store = json.load(fh)
    rights = store.get("rights") or {}
    allrows, files = [], []
    for fname, key in FILES:
        path = os.path.join(RAW, fname)
        if not os.path.exists(path):
            raise SourceNotAsDeclared(f"{path} is not on disk; fetch it from {BASE}{fname}")
        rows, meta = read_workbook(path, key)
        allrows.extend(rows)
        files.append(meta)
    flagged_no_positive = sum(1 for r in allrows if not r["received"] and r["diverted"])
    unlisted = {r["right"]: r["kind"] for r in allrows if r["right"] not in rights}
    listed = [r for r in allrows if r["right"] in rights]
    # THE JOIN IS CHECKED BY THE BASIN that either file prints for itself.
    placed = [r["basin"] == rights[r["right"]]["basin"] for r in listed
              if r["basin"] and rights[r["right"]].get("basin")]
    if sum(placed) < SAME_BASIN * len(placed):
        raise SourceNotAsDeclared(f"only {sum(placed):,} of {len(placed):,} rows lie in the basin of the right "
                                  "they were read under: the type or number columns no longer mean what LAYOUT says")
    by_right: dict[str, dict[int, dict]] = collections.defaultdict(dict)
    uses: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    twdb: dict[str, str] = {}
    for r in listed:
        if r["use"]:
            uses[r["right"]][r["use"]] += 1
        if r["twdb"]:
            twdb[r["right"]] = r["twdb"]
        cur = by_right[r["right"]].get(r["year"])
        if cur is None:
            by_right[r["right"]][r["year"]] = {"diverted": r["diverted"], "received": r["received"]}
        else:
            if r["diverted"] is not None:
                cur["diverted"] = (cur["diverted"] or 0.0) + r["diverted"]
            cur["received"] = cur["received"] or r["received"]

    per: dict[str, dict] = {}
    for no, years in by_right.items():
        series = {str(y): (round(v["diverted"], 3) if v["diverted"] is not None else None) for y, v in sorted(years.items())}
        reported = [(y, v["diverted"]) for y, v in sorted(years.items()) if v["diverted"] is not None]
        auth = rights[no].get("divert_af")
        rec: dict = {
            "uses_reported": {USE_CODES.get(k, f"code {k}"): n for k, n in uses[no].most_common()},
            "years_on_file": len(years),
            "years_with_a_report": len(reported),
            "years_without_a_report": len(years) - len(reported),
            "first_year_on_file": min(years), "last_year_on_file": max(years),
            "annual_diverted_af": series,
            "authorized_af": auth,
            "wm_area": rights[no].get("wm_area"),
            "twdb_account_no": twdb.get(no),
            # TCEQ's own link to the TWDB water use survey entity. The workbook
            # stored the account number as a number and dropped its leading
            # zeros; TWDB survey numbers are seven digits, so the digits are
            # restored and the match against TWDB's own tables is MEASURED in
            # the meta rather than assumed. No name is matched anywhere.
            "twdb_survey_no": (twdb[no].zfill(7) if twdb.get(no) and twdb[no].isdigit() and len(twdb[no]) <= 7 else None),
        }
        if reported:
            ly, lv = reported[-1]
            my, mv = max(reported, key=lambda t: t[1])
            last5 = [v for _y, v in reported[-LAST_N:]]
            rec["latest_report"] = {"year": ly, "diverted_af": round(lv, 3)}
            rec["max_report"] = {"year": my, "diverted_af": round(mv, 3)}
            rec["mean_of_last_reports"] = {"n": len(last5), "diverted_af": round(sum(last5) / len(last5), 3),
                                           "from": reported[-len(last5)][0], "to": ly}
            rec["reports_with_zero_diversion"] = sum(1 for _y, v in reported if v == 0)
            recent = [(y, v) for y, v in reported if y >= RECENT_FROM]
            rec["recent_reports"] = len(recent)
            if recent:
                ry, rv = max(recent, key=lambda t: t[1])
                rec["max_recent_report"] = {"year": ry, "diverted_af": round(rv, 3), "window_from": RECENT_FROM}
                if auth:
                    rec["share_of_authorized"] = {"window_from": RECENT_FROM, "latest": round(lv / auth, 4),
                                                  "max_recent": round(rv / auth, 4),
                                                  "mean_of_last_reports": round(rec["mean_of_last_reports"]["diverted_af"] / auth, 4)}
                    rec["reported_over_twice_authorized"] = rv > OVER * auth
        per[no] = rec

    n_rights = len(per)
    with_rep = [r for r in per.values() if r.get("latest_report")]
    # THE CROSSWALK IS MEASURED against the two TWDB-keyed stores this project
    # already holds; a survey number neither knows is kept as the identifier
    # TCEQ recorded and joined to nothing.
    surveys = {r["twdb_survey_no"] for r in per.values() if r.get("twdb_survey_no")}
    pump_keys, xw_keys = set(), set()
    if os.path.exists(PUMPAGE):
        with open(PUMPAGE, encoding="utf-8") as fh:
            pump_keys = set(map(str, (json.load(fh).get("entities") or {}).keys()))
    if os.path.exists(CONNECTIONS):
        with open(CONNECTIONS, encoding="utf-8") as fh:
            xw_keys = set(((json.load(fh).get("crosswalk") or {}).get("survey_no_to_pwsid") or {}).keys())
    crosswalk = {"rights_with_a_twdb_account_no": sum(1 for r in per.values() if r.get("twdb_account_no")),
                 "distinct_survey_numbers": len(surveys),
                 "survey_numbers_in_entity_pumpage": len(surveys & pump_keys) if pump_keys else None,
                 "survey_numbers_in_the_survey_to_pws_crosswalk": len(surveys & xw_keys) if xw_keys else None,
                 "note": "TWDBAcctNo is TCEQ's own column on the return, the TWDB water use survey account of the "
                         "holder; the workbook's numeric column dropped leading zeros and the seven digits are restored. "
                         "Matches are counted against TWDB's own tables, never made by name"}
    recent = [r for r in with_rep if r.get("recent_reports")]
    over = [r for r in recent if r.get("reported_over_twice_authorized")]
    shares = sorted(r["share_of_authorized"]["max_recent"] for r in recent if r.get("share_of_authorized"))
    out = {
        "meta": {
            "version": VERSION, "built": dt.date.today().isoformat(),
            "retrieved": dt.date.fromtimestamp(os.path.getmtime(os.path.join(RAW, FILES[0][0]))).isoformat(),
            "source": "TCEQ Water Rights and Water Use Data — water use data files (pre-1990, 1990–1999, 2000–2014)",
            "source_page": PAGE, "source_base": BASE, "files": files,
            "dictionary": BASE + "wr-water-use-data-dictionary.pdf",
            "unit": "acre-feet per year: TCEQ's Water Use Report template heads every amount column '(AF)' and its online "
                    "filing instructions convert gallons to acre-feet at 325,851.428571 gal/AF (both read 2026-09-18); the "
                    "data dictionary defines the codes and not the unit, and the reading is checked against the rights store "
                    "(see counts)",
            "unit_sources": [BASE + "forms/wur-all-uses-template.xlsx",
                             BASE + "forms/instructions-for-filling-out-wur-forms-online.pdf"],
            "use_codes": USE_CODES,
            "crosswalk": crosswalk,
            "counts": {
                "rows": sum(f["rows"] for f in files), "rows_of_a_right": len(allrows),
                "rows_of_the_rights_here": len(listed),
                "rights": n_rights,
                "rights_no_longer_listed": dict(collections.Counter(unlisted.values()).most_common()),
                "rows_with_a_basin_from_both": len(placed), "rows_in_their_rights_basin": sum(placed),
                "rights_with_at_least_one_report": len(with_rep),
                "right_years_on_file": sum(r["years_on_file"] for r in per.values()),
                "right_years_with_a_report": sum(r["years_with_a_report"] for r in per.values()),
                "right_years_without_a_report": sum(r["years_without_a_report"] for r in per.values()),
                "rows_flagged_not_received_but_positive": flagged_no_positive,
                "rights_with_a_report_since_recent": len(recent),
                "recent_window_from": RECENT_FROM,
                "rights_reporting_over_twice_authorized_since_recent": len(over),
                "share_of_authorized_max_recent_median": round(shares[len(shares) // 2], 3) if shares else None,
                "share_of_authorized_max_recent_within_1": round(sum(1 for s in shares if s <= 1.0) / len(shares), 3) if shares else None,
                "share_of_authorized_max_recent_within_1_2": round(sum(1 for s in shares if s <= 1.2) / len(shares), 3) if shares else None,
                "rights_by_wm_area": dict(collections.Counter(
                    r["wm_area"] or "not stated" for r in per.values()).most_common()),
                "years_from": min(r["first_year_on_file"] for r in per.values()),
                "years_to": max(r["last_year_on_file"] for r in per.values()),
                "rights_in_store_with_no_use_row": len(rights) - n_rights,
            },
            "what_this_is_evidence_of": (
                "what a right's holder reported diverting, year by year, in the annual return TCEQ requires; "
                "beside the authorized amount it says how much of a right has actually been exercised on the record"),
            "what_this_is_not": (
                "a measurement, an entitlement, or a statement about today. It is self-reported, it ends in 2014, a "
                "year with no report received is a year with no report and never a year of no use, and a right's "
                "reported use confers nothing on any parcel"),
            "over_note": (
                "a right reporting more than twice its authorized diversion is published as recorded and flagged: it is "
                "either a non-consumptive right (cooling water reported as diverted against a consumptive authorization) "
                "or a reporting error, and nothing here decides which"),
            "key": "a right's instrument and number, as in water_rights.json (P a permit, C a certificate of "
                   "adjudication); a permit's rows before 1990 by their PermitNo, since WRNo is the application's "
                   "number there. Rights that TCEQ's workbooks no longer list are counted by instrument (TCEQ's "
                   "codes) and left out",
            "withheld": "the holder's name in every column that carries one, the facility name, the application number and "
                        "the remarks are dropped at the row and never read",
        },
        "rights": dict(sorted(per.items(), key=lambda kv: (len(kv[0]), kv[0]))),
    }
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, out_path)
    return out["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="reported diversions per surface-water right, from TCEQ's water use data files")
    ap.add_argument("--out", default=OUT, help=argparse.SUPPRESS)
    a = ap.parse_args()
    c = build(a.out)["counts"]
    print(f"→ {a.out}: {c['rights']:,} rights of the rights store "
          f"({sum(c['rights_no_longer_listed'].values()):,} more no longer listed), {c['rows']:,} rows, "
          f"{c['rows_in_their_rights_basin']:,} of {c['rows_with_a_basin_from_both']:,} in their right's basin, "
          f"{c['years_from']}–{c['years_to']}; right-years with a report {c['right_years_with_a_report']:,}, without "
          f"{c['right_years_without_a_report']:,}; since {c['recent_window_from']}: {c['rights_with_a_report_since_recent']:,} rights reporting, "
          f"{c['rights_reporting_over_twice_authorized_since_recent']} over twice authorized, max-share median "
          f"{c['share_of_authorized_max_recent_median']}, within authorized {c['share_of_authorized_max_recent_within_1']}")


if __name__ == "__main__":
    main()
