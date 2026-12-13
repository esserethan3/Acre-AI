#!/usr/bin/env python3
"""Re-read the state_easement_rates golden rows from the General Land Office's easement application as held, apart from
build_glo_easement_rates.py and gloeasement.py.

    python3 platform/qa/glo_rates_check.py GOLDEN.json OUT.json [RAW_DIR]     # RAW_DIR: data/water/raw/glo_easements
    python3 platform/qa/glo_rates_check.py --self-test

WHAT IT READS. The renewal, amendment and assignment application as the builder downloaded it (application.pdf), held to
the sha256 and size its download note (application.json) records, and its second page alone, letter size. The builder
reads that page word by word, each word with its box (pdftotext -bbox), and places each figure by its row's line and its
column's heading. This reader reads it as laid-out text instead (pdftotext -layout), each table from its own half of the
page: the pipeline table from the left half and the power line table from the right. A row is its label and the dollar
figures on the label's line, in order. The pipeline rows are the two under "10-Year Term" and the two under "20-Year
Term", up to 13 inches and then over, each with five figures (Regions 1, 2 and 3, the damages, and the column headed
Non-State Oil & Gas); the power line rows are the four capacities in the table's order, each with four (Regions 1, 2 and
3 and the damages). The fiscal year is the one "FY" the page prints. The minimums and fees are read from each table's
paragraph by their own sentences, each once, and each table must say a rod is 16.5 feet. Anything else fails the reader:
nothing is guessed.

THE REGION. The page's regions map is an image. Region 2's counties are the ones glo_regions_check.py reads off it as
wholly inside, run as a process of its own: it fits the state's county outlines to the map, and exits 1 where its
reading and the builder's list differ or a county is split, either of which fails this reader too. A parcel's county
among them is in Region 2 and any other in Region 3; Region 1 is the Gulf, where no parcel lies.

WRITES each row's phrases as the line phrases them: the region, the fiscal year and its months (the state's fiscal year
runs September 1 to August 31), a pipeline's rates a rod for 10 and 20 years by size in the parcel's region, the damages
a rod by size (the same in both terms, or the reader fails) and the 10-year minimum, a power line's 10-year rates by
capacity with the range of its damages and its minimum, and that a rod is 16.5 ft. Since 2026-12-13 it reads the
page's notes too, that all charges are per line, per crossing, and that the base rates may rise each September 1 with
the CPI-U (each once, or the reader fails), and writes the row's sentence whole to that last note. No request is made:
the application is read as held.

THE STORE'S DOCUMENT. The download note is the fetch's own record, so a file fetched again agrees with its note
whatever it holds. The reader therefore says, before any row, whether the application held is the one the store read,
by the sha256 and size the store's meta records (it reads nothing else of the store): where it is not, a row that
differs may differ by the document.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from typing import Callable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "glo_easements")
STORE = os.path.join(ROOT, "data", "market", "glo_easement_rates.json")
REGIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "glo_regions_check.py")
PAGE = 2
WIDTH, HEIGHT = 612, 792                                                   # letter, in points
ROD = "(1 rod = 16.5 feet)"
SIZES = ('Up to 13"', '>13"')
CAPACITIES = ("<69 KV", "69-137 KV", "138 KV", ">138 KV")
CAPACITY_WORDS = ("under 69 kV", "at 69–137 kV", "at 138 kV", "above 138 kV")
_FIG = r"\$([\d,]+)"
_SHARE = re.compile(r"^  (\S.*?)\s+(\d\.\d{3})$")


def _n(s: str) -> int:
    return int(s.replace(",", ""))


def _one(pattern: str, text: str, what: str) -> tuple[int, ...]:
    """The figures of the one sentence the pattern names, or a failure."""
    found = re.findall(pattern, text)
    if len(found) != 1:
        raise ValueError(f"{what}: {len(found)} sentences, not one")
    got = found[0] if isinstance(found[0], tuple) else (found[0],)
    return tuple(_n(x) for x in got)


def _row(line: str, labels: tuple[str, ...], figures: int) -> tuple[str, list[int]] | None:
    """(label, figures) where the line is a row: a label, then exactly `figures` dollar figures and nothing else."""
    for lab in labels:
        m = re.fullmatch(r"\s*" + re.escape(lab) + r"((?:\s+\$[\d,]+)+)\s*", line)
        if m:
            got = [_n(x) for x in re.findall(_FIG, m[1])]
            if len(got) != figures:
                raise ValueError(f"the row {lab} prints {len(got)} figures, not {figures}")
            return lab, got
    return None


def _paragraph(lines: list[str]) -> str:
    """The table's paragraph, from the line after its last row to PLEASE NOTE, its words joined by single spaces."""
    out = []
    for ln in lines:
        if ln.strip().startswith("PLEASE NOTE"):
            break
        out.append(ln.strip())
    return " ".join(" ".join(out).split())


def _notes(lines: list[str]) -> str:
    """The table's notes, from PLEASE NOTE on, their words joined by single spaces."""
    for i, ln in enumerate(lines):
        if ln.strip().startswith("PLEASE NOTE"):
            return " ".join(" ".join(x.strip() for x in lines[i:]).split())
    return ""


def _said(pattern: str, text: str, what: str) -> bool:
    """True where the notes hold the one sentence the pattern names; a failure otherwise."""
    n = len(re.findall(pattern, text))
    if n != 1:
        raise ValueError(f"{what}: {n} sentences, not one")
    return True


PER_LINE = r"All charges are per line, per crossing\."
RISE = (r"Base rates may increase annually \(but not decrease\) on September 1 each year by the Consumer Price Index "
        r"for all Urban Consumers \(CPI-U\)\.")
RISE_POWER = r"Base rate may increase annually \(but not decrease\) September 1 of each year by the CPI-U\."


def pipelines(text: str) -> dict:
    """The left half: the two terms' rows by size, and the minimums and fees."""
    lines = text.split("\n")
    if text.count(ROD) != 1:
        raise ValueError("the pipeline table does not say once that a rod is 16.5 feet")
    heads = [i for i, ln in enumerate(lines) if ln.strip() in ("10-Year Term", "20-Year Term")]
    if [lines[i].strip() for i in heads] != ["10-Year Term", "20-Year Term"]:
        raise ValueError("the pipeline table's terms are not 10 and then 20 years")
    terms: dict[str, dict[str, list[int]]] = {}
    last = 0
    for k, (i, term) in enumerate(zip(heads, ("10", "20"))):
        stop = heads[k + 1] if k + 1 < len(heads) else len(lines)
        rows = []
        for j in range(i + 1, stop):
            r = _row(lines[j], SIZES, 5)
            if r:
                rows.append(r)
                last = j
        if [lab for lab, _f in rows] != list(SIZES):
            raise ValueError(f"the {term}-year term's rows are {[lab for lab, _f in rows]}, not {list(SIZES)}")
        terms[term] = {lab: f for lab, f in rows}
    para = _paragraph(lines[last + 1:])
    m10, m20 = _one(r"Minimum consideration for a 10-year pipeline contract is \$([\d,]+) and \$([\d,]+) for a "
                    r"20-year pipeline contract\.", para, "the pipeline minimums")
    notes = _notes(lines[last + 1:])
    return {"terms": terms, "minimum_10": m10, "minimum_20": m20,
            "per_line_per_crossing": _said(PER_LINE, notes, "the charges per line, per crossing"),
            "may_rise_with_cpi_u": _said(RISE, notes, "the pipeline rates' yearly rise"),
            "minimum_damages": _one(r"Minimum fee for damages on new easements is \$([\d,]+)\.", para, "damages")[0],
            "fee_per_event": _one(r"Fees are \$([\d,]+) per event of application, renewal, or amendment\.", para,
                                  "the fee")[0],
            "assignment_fee": _one(r"Assignment fees are \$([\d,]+) per assignment\.", para, "the assignment fee")[0]}


def power_lines(text: str) -> dict:
    """The right half: the four capacities' rows, and the minimum."""
    lines = text.split("\n")
    if text.count(ROD) != 1 or sum(1 for ln in lines if ln.strip() == "10-Year Term") != 1:
        raise ValueError("the power line table does not say once that a rod is 16.5 feet over one 10-year term")
    rows, last = [], 0
    for j, ln in enumerate(lines):
        r = _row(ln, (">138 KV", "69-137 KV", "<69 KV", "138 KV"), 4)
        if r:
            rows.append(r)
            last = j
    if [lab for lab, _f in rows] != list(CAPACITIES):
        raise ValueError(f"the power line rows are {[lab for lab, _f in rows]}, not {list(CAPACITIES)}")
    para = _paragraph(lines[last + 1:])
    return {"capacities": {lab: f for lab, f in rows},
            "may_rise_with_cpi_u": _said(RISE_POWER, _notes(lines[last + 1:]), "the power line rates' yearly rise"),
            "minimum_10": _one(r"Minimum consideration for a 10-year electric easement is \$([\d,]+)\.", para,
                               "the power line minimum")[0],
            "minimum_damages": _one(r"Minimum fee for damages on new easements is \$([\d,]+)\.", para, "damages")[0]}


def fiscal_year(text: str) -> int:
    years = set(re.findall(r"\bFY (\d{4})\b", text))
    if len(years) != 1:
        raise ValueError(f"the page prints {len(years)} fiscal years, not one")
    return int(years.pop())


def region2(stdout: str, code: int) -> set[str]:
    """Region 2's counties from glo_regions_check.py's output: those it prints wholly inside, none split."""
    if code != 0:
        raise ValueError("the regions check failed: " + " | ".join(stdout.strip().split("\n")[-3:]))
    whole, split = set(), set()
    for ln in stdout.split("\n"):
        m = _SHARE.match(ln)
        if m:
            (whole if float(m[2]) > 0.99 else split).add(m[1])
    summary = [ln for ln in stdout.split("\n") if ln.startswith("Region 2 on the map: ")]
    if split or not whole or len(summary) != 1 or not summary[0].startswith(f"Region 2 on the map: {len(whole)} "
                                                                            "counties wholly inside, 0 split"):
        raise ValueError(f"the regions check read {len(whole)} counties wholly inside and {len(split)} split")
    return whole


def held(raw: str) -> tuple[str, dict]:
    """The application as held, to the sha256 and size of its download note."""
    with open(os.path.join(raw, "application.json"), encoding="utf-8") as fh:
        note = json.load(fh)
    path = os.path.join(raw, "application.pdf")
    with open(path, "rb") as fh:
        body = fh.read()
    if hashlib.sha256(body).hexdigest() != note["sha256"] or len(body) != int(note["bytes"]):
        raise SystemExit("the application is not the one its download note records")
    return path, note


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The document the store says it read, by its sha256 and size, and the day: of the store, its meta alone."""
    meta = qa.store_meta(path)
    if not meta:
        return [], None
    return [{"name": "application.pdf", "sha256": meta["sha256"], "bytes": meta["bytes"]}], meta.get("retrieved")


def page_text(pdf: str, x: int = 0, w: int = WIDTH) -> str:
    size = subprocess.run(["pdfinfo", "-f", str(PAGE), "-l", str(PAGE), pdf], capture_output=True, text=True,
                          check=True).stdout
    if not re.search(rf"Page\s+{PAGE} size:\s+{WIDTH} x {HEIGHT} pts", size):
        raise SystemExit("the application's second page is not letter size")
    return subprocess.run(["pdftotext", "-layout", "-f", str(PAGE), "-l", str(PAGE), "-x", str(x), "-y", "0", "-W",
                           str(w), "-H", str(HEIGHT), pdf, "-"], capture_output=True, text=True, check=True).stdout


def schedule(pdf: str) -> dict:
    half = WIDTH // 2
    return {"fiscal_year": fiscal_year(page_text(pdf)), "pipelines": pipelines(page_text(pdf, 0, half)),
            "power_lines": power_lines(page_text(pdf, half, WIDTH - half))}


def phrases(county: str | None, sch: dict, reg2: set[str]) -> list[str]:
    """The row's phrases for a parcel in the county, as the line phrases them; [] where the county is not known."""
    if not county:
        return []
    name = county.strip()
    if name.lower().endswith(" county"):
        name = name[:-len(" county")].strip()
    col = 1 if name in reg2 else 2                                         # Region 2's or Region 3's column
    n2 = len(reg2)
    where = (f"Region 2, the bays and the {n2} coastal counties, {name} among them" if col == 1
             else f"Region 3, all of Texas but the Gulf and Region 2's bays and {n2} coastal counties")
    fy = sch["fiscal_year"]
    p, w = sch["pipelines"], sch["power_lines"]
    t10, t20 = p["terms"]["10"], p["terms"]["20"]
    small, big = SIZES
    if t10[small][3] != t20[small][3] or t10[big][3] != t20[big][3]:
        raise ValueError("the two terms print different damages for a size")
    rates = [w["capacities"][c][col] for c in CAPACITIES]
    dmg = sorted(w["capacities"][c][3] for c in CAPACITIES)
    pipe = [f"an oil or gas pipeline up to 13 inches, ${t10[small][col]:,} a rod for a 10-year term or "
            f"${t20[small][col]:,} for 20 years, and over 13 inches ${t10[big][col]:,} or ${t20[big][col]:,}",
            f"with damages of ${t10[small][3]:,} a rod (${t10[big][3]:,} over 13 inches) on a new easement",
            f"and at least ${p['minimum_10']:,} for a 10-year contract"]
    power = [f"a power line, ${rates[0]:,} a rod {CAPACITY_WORDS[0]} for a 10-year term, "
             + ", ".join(f"${r:,} {wd}" for r, wd in zip(rates[1:-1], CAPACITY_WORDS[1:-1]))
             + f" and ${rates[-1]:,} {CAPACITY_WORDS[-1]}",
             f"with damages of ${dmg[0]:,} to ${dmg[-1]:,} a rod on a new easement, and at least ${w['minimum_10']:,}"]
    out = [f"in {where}", f"for fiscal year {fy} (September {fy - 1} to August {fy})"] + pipe + power
    out.append("A rod is 16.5 ft")
    # The sentence whole, to its last note, where the page's own notes were read for it (2026-12-13).
    if p.get("per_line_per_crossing") and p.get("may_rise_with_cpi_u") and w.get("may_rise_with_cpi_u"):
        out.append(f"The General Land Office's schedule for a right-of-way across state land in {where}, as its "
                   f"easement application prints it for fiscal year {fy} (September {fy - 1} to August {fy}): "
                   f"{', '.join(pipe)}; {', '.join(power)}. A rod is 16.5 ft, the charges are per line, per crossing, "
                   "and the base rates may rise each September 1 with the CPI-U")
    return out


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    golden, out_path = argv[1], argv[2]
    raw = argv[3] if len(argv) > 3 else RAW
    pdf, note = held(raw)
    sch = schedule(pdf)
    r = subprocess.run([sys.executable, "-B", REGIONS, pdf], capture_output=True, text=True)
    reg2 = region2(r.stdout, r.returncode)
    fit = next((ln for ln in r.stdout.split("\n") if ln.startswith("fit: ")), "fit: not printed")
    print(f"the application of {note['last_modified']} as held ({note['bytes']} bytes, "
          f"sha256 {note['sha256'][:16]}…), read {note['retrieved']}: fiscal year {sch['fiscal_year']}; "
          f"Region 2 on its map, {len(reg2)} counties wholly inside ({fit})")
    print("it is " + qa.same_documents([dict(note, name="application.pdf")], *store_read())[1])
    results = []
    for name, p in qa.parcels(golden).items():
        got = phrases(p["record"].get("parcel.county"), sch, reg2)
        results.append(qa.compare(name, "state_easement_rates", p["lines"].get("state_easement_rates"), got,
                                  silent=not got))
    return qa.report(results, out_path)


# ---------------------------------------------------------------- the self-test, on the page's text as laid out

_LEFT = '''                                          Miscellaneous Easem
      General Land Office Rates for Oil & Gas Related Pipelines
             All rates based on price per rod (1 rod = 16.5 feet)
                              10-Year Term
    Size      Region 1 Region 2 Region 3 Damages
 Up to 13"        $19         $35           $28           $25           $174
    >13"          $50         $82           $66           $33           $174
                              20-Year Term
 Up to 13"        $26         $47           $37           $25           $238
    >13"          $69         $111          $90           $33           $238
Minimum consideration for a 10-year pipeline contract is $899 and $1,799
for a 20-year pipeline contract. Minimum fee for damages on new
easements is $200. Fees are $350 per event of application, renewal, or
amendment. Assignment fees are $350 per assignment. See notes below.
PLEASE NOTE:
1. All charges are per line, per crossing.
5. Base rates may increase annually (but not decrease) on September 1 each year
   by the Consumer Price Index for all Urban Consumers (CPI-U).
'''
_RIGHT = '''         General Land Office Rates for Electric Power Lines
            All rates based on price per rod (1 rod = 16.5 feet)
                            10-Year Term
              Region 1          Region 2      Region 3
     <69 KV           $21          $35           $28               $14
   69-137 KV          $35          $49           $42               $21
     138 KV           $63          $77           $70               $24
    >138 KV           $91         $104           $98               $28
  Minimum consideration for a 10-year electric easement is $1,350.
  Minimum fee for damages on new easements is $200. Fees are $350 per
  event of application, renewal, or amendment. Assignment fees are $350
  per easement. See notes below.
  PLEASE NOTE:
  4. Base rate may increase annually (but not decrease) September 1 of
     each year by the CPI-U.
'''
_REGIONS = ("fit: 97.1% of the state's outline falls on a dark pixel of the map\n  Aransas        1.000\n"
            "  Kenedy         1.000\n  Nueces         1.000\n"
            "Region 2 on the map: 3 counties wholly inside, 0 split; the builder names 3: the same\n")


def _raises(f: Callable[[], object]) -> bool:
    try:
        f()
    except ValueError:
        return True
    return False


def self_test(quiet: bool = False) -> int:
    """The two tables, the minimums, the fiscal year, the regions check's output and the row's phrases on the page's
    text written here; 0 where all hold, a check that raises counting as one that fails."""
    fails: list[str] = []

    def ok(cond: bool, what: str, got: object = None) -> None:
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    try:
        _self_checks(ok)
    except Exception as e:                                                 # noqa: BLE001
        fails.append(f"a check raised {type(e).__name__}: {e}")
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's checks "
              f"{'hold' if not fails else 'fail: ' + '; '.join(fails)}")
    return len(fails)


def _self_checks(ok: Callable[..., None]) -> None:
    p, w = pipelines(_LEFT), power_lines(_RIGHT)
    ok(p["terms"] == {"10": {'Up to 13"': [19, 35, 28, 25, 174], '>13"': [50, 82, 66, 33, 174]},
                      "20": {'Up to 13"': [26, 47, 37, 25, 238], '>13"': [69, 111, 90, 33, 238]}},
       "the pipeline rows by term and size, five figures each", p["terms"])
    ok((p["minimum_10"], p["minimum_20"], p["minimum_damages"], p["fee_per_event"], p["assignment_fee"])
       == (899, 1799, 200, 350, 350), "the pipeline minimums and fees, each from its own sentence")
    ok(w["capacities"] == {"<69 KV": [21, 35, 28, 14], "69-137 KV": [35, 49, 42, 21], "138 KV": [63, 77, 70, 24],
                           ">138 KV": [91, 104, 98, 28]}, "the power line rows by capacity", w["capacities"])
    ok((w["minimum_10"], w["minimum_damages"]) == (1350, 200), "the power line's minimum and damages")
    ok(fiscal_year("x\n   FY 2027\n y") == 2027 and _raises(lambda: fiscal_year("FY 2026 and FY 2027"))
       and _raises(lambda: fiscal_year("no year")), "one fiscal year, or a failure")
    ok(_raises(lambda: pipelines(_LEFT.replace("   $174\n    >13\"", "\n    >13\"", 1))),
       "a pipeline row with four figures fails")
    ok(_raises(lambda: pipelines(_LEFT.replace("20-Year Term", "25-Year Term"))), "a term not 20 years fails")
    ok(_raises(lambda: pipelines(_LEFT.replace(" and $1,799", ""))), "a minimum sentence not as printed fails")
    ok(_raises(lambda: power_lines(_RIGHT.replace("   69-137 KV", "   69-138 KV"))), "a capacity not printed fails")
    ok(_raises(lambda: power_lines(_RIGHT.replace("(1 rod = 16.5 feet)", "(1 rod = 16 feet)"))),
       "a rod not 16.5 feet fails")
    reg = region2(_REGIONS, 0)
    ok(reg == {"Aransas", "Kenedy", "Nueces"}, "Region 2's counties as the regions check prints them", reg)
    ok(_raises(lambda: region2(_REGIONS, 1))
       and _raises(lambda: region2(_REGIONS.replace("  Nueces         1.000\n",
                                                    "  Nueces         1.000\n  Refugio        0.500\n"), 0))
       and _raises(lambda: region2(_REGIONS.replace("  Nueces         1.000\n", "  Nueces         0.700\n"), 0)),
       "the regions check failing, or a county split, fails")
    sch = {"fiscal_year": 2027, "pipelines": p, "power_lines": w}
    got = phrases("Reeves County", sch, reg)
    want = ["in Region 3, all of Texas but the Gulf and Region 2's bays and 3 coastal counties",
            "for fiscal year 2027 (September 2026 to August 2027)",
            "an oil or gas pipeline up to 13 inches, $28 a rod for a 10-year term or $37 for 20 years, and over 13 "
            "inches $66 or $90",
            "with damages of $25 a rod ($33 over 13 inches) on a new easement",
            "and at least $899 for a 10-year contract",
            "a power line, $28 a rod under 69 kV for a 10-year term, $42 at 69–137 kV, $70 at 138 kV and $98 above "
            "138 kV",
            "with damages of $14 to $28 a rod on a new easement, and at least $1,350",
            "A rod is 16.5 ft"]
    ok(got[:8] == want, "a Region 3 parcel's phrases, Region 3's column", got)
    ok(len(got) == 9 and got[8].startswith("The General Land Office's schedule for a right-of-way across state land in "
                                           "Region 3, all of Texas but the Gulf and Region 2's bays and 3 coastal "
                                           "counties, as its easement application prints it for fiscal year 2027 "
                                           "(September 2026 to August 2027): an oil or gas pipeline up to 13 inches, ")
       and got[8].endswith(", and at least $1,350. A rod is 16.5 ft, the charges are per line, per crossing, and the "
                           "base rates may rise each September 1 with the CPI-U")
       and all(x in got[8] for x in want[2:]),
       "the sentence whole, to its last note, where the page's notes say the charges are per line and may rise",
       got[-1])
    ok(_raises(lambda: pipelines(_LEFT.replace("per line, per crossing", "per crossing")))
       and _raises(lambda: pipelines(_LEFT.replace("(CPI-U)", "(CPI)")))
       and _raises(lambda: power_lines(_RIGHT.replace("by the CPI-U", "by an index"))),
       "a page whose notes do not say so fails")
    got2 = phrases("Nueces", sch, reg)
    ok(got2[0] == "in Region 2, the bays and the 3 coastal counties, Nueces among them"
       and "$35 a rod for a 10-year term or $47 for 20 years, and over 13 inches $82 or $111" in got2[2]
       and got2[5].startswith("a power line, $35 a rod under 69 kV"), "a Region 2 parcel's phrases, Region 2's column",
       got2)
    ok(phrases(None, sch, reg) == [] and phrases("", sch, reg) == [], "no county, no phrase")
    bad = {"fiscal_year": 2027, "pipelines": {**p, "terms": {"10": p["terms"]["10"], "20": {
        'Up to 13"': [26, 47, 37, 26, 238], '>13"': [69, 111, 90, 33, 238]}}}, "power_lines": w}
    ok(_raises(lambda: phrases("Reeves", bad, reg)), "damages that differ between the terms fail")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
