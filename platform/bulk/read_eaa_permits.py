"""The Edwards Aquifer Authority's permit register, as aggregates only
→ data/water/eaa_permits.json.

WHY THIS EXISTS, AND A CORRECTION. A gap entry written earlier in this same
session said of the Authority's permit register that "no public register of it
has been located here". That was an assertion I had not searched for, and it was
wrong: the Authority publishes the whole register at
https://www.edwardsaquifer.org/groundwater-users/transfer-sell-lease-water-rights/permit-holders-list/
with Excel, CSV and PDF exports beside it. This reads the CSV.

WHAT THE REGISTER ANSWERS THAT THE RULES CANNOT. data/water/eaa_program.json
holds the cap -- 572,000 acre-feet a year under initial regular permits, fixed by
rule 711.164 in BOTH directions -- and therefore says that new production here is
obtained by acquiring existing rights rather than by applying for an allocation.
The obvious next question is how much of that pool is already spoken for, and
whether any of it is loose. The register answers it: when first read, on
2026-09-18, 571,599.5 acre-feet of the 572,000 were issued, and on 2026-11-07
571,299.5, so that 700.5 acre-feet, less than a fifth of one percent, separate the
register from the statutory total.

AND ONE DISTINCTION THE COLUMNS CARRY THAT A BUYER SHOULD NOT MISS. An
irrigation permit's volume is split into base and unrestricted irrigation
groundwater, and the two behave differently on a sale:

  Base irrigation groundwater "must ... pass with transfer of the ownership of
  the historically irrigated lands identified in the place of use of the permit"
  (rule 711.10(25)). It travels WITH the land.

  Unrestricted irrigation groundwater is everything else on that permit
  (711.10(197)), and § 711.95(a) lets it be made appurtenant to other land
  entirely if the Authority approves the amendment. It can be, and routinely is,
  sold away from the ground it came from.

So a tract with a history of irrigation may carry water that stays with it, or
may have had the severable share sold off years ago, and the register's own split
is what says which question to ask. Across the eight counties the split is about
18 percent base to 82 percent unrestricted.

NAMES ARE NOT READ INTO THE OUTPUT. The register is published with the holder's
name, permit number and entity number against every volume. This project's
standing rule is that owner names, mailing addresses, situs and legal
descriptions never appear in memos, artifacts, indexes, tiles, portal caches,
exports or answers, so the parser drops those four columns at the row it reads
them and the store carries counts, sums and a size distribution -- never a
holder. Anyone who needs a named holder should read the Authority's own page,
which is where the authoritative answer lives anyway.

WHAT THIS STORE IS NOT. It is not a statement that any particular tract holds a
permit: the register's place of use is not published here and would be a legal
description if it were. It is not a reading of the market -- what rights trade
for, or how often, is not in it. And the totals are the authorised volumes, not
water produced: critical-period reductions cut an authorised volume by up to 44
percent while a stage is in force, which is in eaa_program.json and not here.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, hashlib, io, json, os, re, sys, time, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
import robotsrule  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "water", "raw", "eaa")
CSV_PATH = os.path.join(RAW, "permit_csv.raw")
OUT = os.path.join(ROOT, "data", "water", "eaa_permits.json")
PROGRAM = os.path.join(ROOT, "data", "water", "eaa_program.json")
VERSION = "eaa-permits-1"

PAGE = ("https://www.edwardsaquifer.org/groundwater-users/"
        "transfer-sell-lease-water-rights/permit-holders-list/")
EXPORTS = {
    "csv": "https://www.edwardsaquifer.org/wp-content/themes/planeteriaweb/export-permit_csv.php",
    "excel": "https://www.edwardsaquifer.org/wp-content/themes/planeteriaweb/export-permit_excel.php",
    "pdf": "https://www.edwardsaquifer.org/wp-content/themes/planeteriaweb/export-permit_pdf.php",
}
UA = "acre-ai water/1.0"
# BOTH RULES, FROM 2026-11-16. The site's robots.txt is asked first (robotsrule.py) and an export it does not allow is
# not requested; the fetch itself is the network rule's (netrule.py), a 403 or 407 never tried again. Until that day
# this reader fetched with curl, asked no robots.txt and sent no name of its own.
ROBOT_NAMES = (UA, "Python-urllib")
_RULE: "robotsrule.Robots | None" = None

# The columns this parser reads. The four it does NOT read -- Permit No, Old
# Permit, Entity Name, Entity No -- are dropped at the row, not filtered later.
KEEP = ("County", "Use", "Base", "Unrestrict", "Auth Use")
AMOUNTS = ("Base", "Unrestrict", "Auth Use")

# Declared, so that a register that grows a category or a county is a failure
# here rather than a silent new bucket in the output.
USES = ("Irrigation", "Municipal", "Industrial")
COUNTIES = ("Bexar", "Medina", "Uvalde", "Comal", "Hays", "Atascosa", "Guadalupe", "Caldwell")

# Acre-feet per year. Open at the bottom, closed at the top of each band.
BANDS = ((0, 1), (1, 10), (10, 50), (50, 100), (100, 500),
         (500, 1000), (1000, 10000), (10000, None))


class RegisterNotAsDeclared(Exception):
    """The export did not arrive in the shape this parser requires."""


def _robots_txt(origin: str) -> tuple[int, str]:
    """(status, text) of a host's robots.txt, asked once a run under the network rule; status 0 where none came."""
    try:
        body = netrule.get(origin + "/robots.txt", "a robots.txt", headers={"User-Agent": UA}, timeout=60)
        return 200, body.decode("utf-8", "replace")
    except Exception as e:                                # noqa: BLE001
        c = e.__cause__
        return (c.code if isinstance(c, urllib.error.HTTPError) else 0), ""


def _rule() -> "robotsrule.Robots":
    global _RULE
    if _RULE is None:
        _RULE = robotsrule.Robots(_robots_txt, ROBOT_NAMES)
    return _RULE


def _get(url: str) -> bytes:
    """One export under both rules; an export the rule bars, or any failure, ends the run naming the address."""
    rb = _rule()
    if not rb.allows(url):
        raise SystemExit(f"{url}: not fetched: {rb.why_not(url)}")
    time.sleep(rb.wait(url, 0.0))
    try:
        return netrule.get(url, url, headers={"User-Agent": UA}, timeout=180)
    except Exception as e:                                # noqa: BLE001
        raise SystemExit(f"{url}: {e}") from e


def fetch(dest: str = CSV_PATH) -> str:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    body = _get(EXPORTS["csv"])
    with open(dest + ".tmp", "wb") as fh:
        fh.write(body)
    os.replace(dest + ".tmp", dest)
    return dest


def _amount(v: str) -> float:
    """One volume cell.

    The export writes its numbers as Excel formulas -- `="32.000"` -- so that a
    spreadsheet keeps the trailing zeros instead of reading them as text. The
    quotes are the file's, not the value's.
    """
    t = str(v or "").strip()
    m = re.fullmatch(r'="([\d,]+(?:\.\d+)?)"', t) or re.fullmatch(r"([\d,]+(?:\.\d+)?)", t)
    if not m:
        raise RegisterNotAsDeclared(f"volume cell {t!r} is not a number")
    return float(m.group(1).replace(",", ""))


def rows(path: str = CSV_PATH) -> list[dict]:
    """The register reduced to county, use and three volumes.

    The holder's name, the permit number, the old permit number and the entity
    number are read by csv and then not carried out of this function.
    """
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rdr = csv.DictReader(fh)
        missing = [c for c in KEEP if c not in (rdr.fieldnames or [])]
        if missing:
            raise RegisterNotAsDeclared(f"export is missing {missing}; it has {rdr.fieldnames}")
        out = []
        for r in rdr:
            rec = {"county": (r["County"] or "").strip(), "use": (r["Use"] or "").strip()}
            for c in AMOUNTS:
                rec[c.lower().replace(" ", "_")] = _amount(r[c])
            out.append(rec)
    if not out:
        raise RegisterNotAsDeclared("the export has no rows")
    return out


def check(recs: list[dict]) -> dict:
    """Every invariant the register is required to satisfy, checked not assumed."""
    bad_county = sorted({r["county"] for r in recs} - set(COUNTIES))
    if bad_county:
        raise RegisterNotAsDeclared(f"county not in the Authority's eight: {bad_county}")
    bad_use = sorted({r["use"] for r in recs} - set(USES))
    if bad_use:
        raise RegisterNotAsDeclared(f"use category not declared: {bad_use}")
    # Auth Use is the sum of its two parts in the source, not a figure computed
    # here. If that ever stops holding, the columns mean something else.
    off = [r for r in recs if abs(r["base"] + r["unrestrict"] - r["auth_use"]) > 0.0005]
    if off:
        raise RegisterNotAsDeclared(f"{len(off)} rows where Base + Unrestrict != Auth Use")
    # Base irrigation groundwater exists only on an irrigation permit -- that is
    # what rule 711.10(25) defines. A municipal row with a base share would mean
    # the column is not what the rule calls it.
    stray = [r for r in recs if r["use"] != "Irrigation" and r["base"] > 0]
    if stray:
        raise RegisterNotAsDeclared(f"{len(stray)} non-irrigation rows carry base irrigation groundwater")
    return {
        "rows": len(recs),
        "base_only_on_irrigation": True,
        "auth_use_is_base_plus_unrestricted": True,
    }


def _sums(recs) -> dict:
    return {
        "permits": len(recs),
        "authorized_acre_feet_per_year": round(sum(r["auth_use"] for r in recs), 3),
        "base_irrigation_acre_feet_per_year": round(sum(r["base"] for r in recs), 3),
        "unrestricted_acre_feet_per_year": round(sum(r["unrestrict"] for r in recs), 3),
    }


def distribution(recs) -> list[dict]:
    """How the pool is split by permit size, and how concentrated it is.

    A median of thirty acre-feet against a total of more than half a million is
    the shape that matters: most permits are small, and most of the water is not
    in them.
    """
    out = []
    for lo, hi in BANDS:
        sel = [r for r in recs if r["auth_use"] >= lo and (hi is None or r["auth_use"] < hi)]
        out.append({
            "acre_feet_per_year_from": lo,
            "acre_feet_per_year_under": hi,
            "permits": len(sel),
            "authorized_acre_feet_per_year": round(sum(r["auth_use"] for r in sel), 3),
        })
    return out


def concentration(recs) -> dict:
    vals = sorted((r["auth_use"] for r in recs), reverse=True)
    total = sum(vals)
    top1pct = max(1, round(len(vals) * 0.01))
    return {
        "largest_permit_acre_feet_per_year": round(vals[0], 3),
        "median_permit_acre_feet_per_year": round(vals[len(vals) // 2], 3),
        "share_held_by_the_largest_10_permits": round(sum(vals[:10]) / total, 4),
        "share_held_by_the_largest_1_percent": round(sum(vals[:top1pct]) / total, 4),
        "what_this_is_not": ("a statement about any holder. The volumes are sorted and summed; no "
                            "identity is read out of this file."),
    }


def build(path: str = CSV_PATH, out: str = OUT) -> dict:
    recs = rows(path)
    checks = check(recs)
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()

    by_county = {}
    for county in sorted({r["county"] for r in recs}):
        sel = [r for r in recs if r["county"] == county]
        entry = _sums(sel)
        entry["by_use"] = {u: _sums([r for r in sel if r["use"] == u])
                           for u in USES if any(r["use"] == u for r in sel)}
        by_county[county] = entry

    totals = _sums(recs)
    cap = None
    if os.path.exists(PROGRAM):
        with open(PROGRAM, encoding="utf-8") as fh:
            cap = json.load(fh).get("cap", {}).get("acre_feet_per_year")

    against_cap = None
    if cap:
        against_cap = {
            "cap_acre_feet_per_year": cap,
            "cap_rule": "§ 711.164, initial regular permits, from January 1, 2008",
            "register_total_acre_feet_per_year": totals["authorized_acre_feet_per_year"],
            "difference_acre_feet_per_year": round(cap - totals["authorized_acre_feet_per_year"], 3),
            "share_of_the_cap_issued": round(totals["authorized_acre_feet_per_year"] / cap, 6),
            "what_the_comparison_establishes": (
                "that the pool is, to within a few hundred acre-feet, fully issued. It does not "
                "establish that the remainder is available: the rule fixes the total in both "
                "directions and the Authority's own processes govern what happens to any shortfall."),
            "what_the_register_does_not_say": (
                "which permit categories it lists. § 711.164's total applies to INITIAL REGULAR "
                "permits alone, and § 711.166 and § 711.168 put term and emergency permits outside "
                "it. The register's columns are initial-regular-permit concepts -- base and "
                "unrestricted irrigation groundwater are defined only for initial regular permits -- "
                "and the total lands just under that cap, which is consistent with a list of initial "
                "regular permits. The page itself does not say so, and this store does not claim it."),
        }

    rec = {
        "meta": {
            "version": VERSION,
            "built": dt.date.today().isoformat(),
            "authority": "Edwards Aquifer Authority",
            "source": "Permit Holders List",
            "source_page": PAGE,
            "source_export": EXPORTS["csv"],
            "other_exports": {k: v for k, v in EXPORTS.items() if k != "csv"},
            "csv_sha256": sha,
            "counties_in_the_register": sorted({r["county"] for r in recs}),
            "counties_in_the_authority_with_no_permits_listed": [
                c for c in COUNTIES if c not in {r["county"] for r in recs}],
            "names_are_not_retained": (
                "The register is published with a holder name, permit number and entity number on "
                "every row. None of the four identifying columns is carried out of the parser: this "
                "store holds counts, sums and a size distribution only. Owner names, mailing "
                "addresses, situs and legal descriptions do not appear in this project's artifacts."),
            "checks": checks,
        },
        "totals": totals,
        "against_the_statutory_cap": against_cap,
        "by_county": by_county,
        "by_use": {u: _sums([r for r in recs if r["use"] == u])
                   for u in USES if any(r["use"] == u for r in recs)},
        "the_irrigation_split": {
            "base_irrigation_groundwater": (
                "rule 711.10(25): the portion which \"must, under § 1.34(d) of the Act, be used in "
                "accordance with the original initial regular permit and must pass with transfer of "
                "the ownership of the historically irrigated lands identified in the place of use of "
                "the permit\". It travels with the land."),
            "unrestricted_irrigation_groundwater": (
                "rule 711.10(197): \"the groundwater withdrawal amount for an initial regular permit "
                "for irrigation purposes which is not base irrigation groundwater\". Under § 711.95(a) "
                "it may be made appurtenant to land other than the historically irrigated land if the "
                "Authority approves the amendment -- so it can be sold away from the ground it came "
                "from."),
            "allocation": (
                "§ 711.95(b) and (c): each is allocated to the historically irrigated land pro rata at "
                "not more than 1.0 acre-feet per acre per year, with stated exceptions that allow more."),
            "why_a_buyer_needs_the_distinction": (
                "a tract with a history of irrigation may carry water that stays with it, or may have "
                "had the severable share sold off years ago. This store gives the shape of the split "
                "across the register; only the Authority's own record answers it for one tract."),
            "share_of_the_register_that_is_base": round(
                totals["base_irrigation_acre_feet_per_year"]
                / totals["authorized_acre_feet_per_year"], 4),
        },
        "size_distribution": distribution(recs),
        "concentration": concentration(recs),
        "limitations": [
            "Authorised volumes, not production. A critical-period stage cuts an authorised volume by "
            "a stated percentage while it is in force; that rule is in data/water/eaa_program.json.",
            "No place of use. The register's place of use is not read here and would be a legal "
            "description if it were, so nothing in this store attaches a permit to a tract.",
            "No market. What rights trade for, how often, and to whom is not in this file.",
            "A county total is not an amount a new user could obtain. The pool is closed and issued; "
            "acquiring from it is a transaction, not an application.",
        ],
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    t = rec["totals"]
    print(f"EAA permit register: {t['permits']:,} permits, "
          f"{t['authorized_acre_feet_per_year']:,.1f} acre-feet/year authorised "
          f"({t['base_irrigation_acre_feet_per_year']:,.1f} base, "
          f"{t['unrestricted_acre_feet_per_year']:,.1f} unrestricted) across "
          f"{len(by_county)} counties → {out}")
    if against_cap:
        print(f"  against the {against_cap['cap_acre_feet_per_year']:,} acre-foot cap: "
              f"{against_cap['difference_acre_feet_per_year']:,.1f} acre-feet apart "
              f"({against_cap['share_of_the_cap_issued']:.4%} issued)")
    return rec["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="the Edwards Aquifer Authority's permit register, in aggregate")
    ap.add_argument("--fetch", action="store_true", help="re-download the CSV export first")
    ap.add_argument("--csv", default=CSV_PATH)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.fetch:
        fetch(a.csv)
    build(a.csv, a.out)


if __name__ == "__main__":
    main()
