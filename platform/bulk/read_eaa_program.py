"""What actually governs groundwater in the Edwards Aquifer Authority's eight
counties, read out of the Authority's own rules → data/water/eaa_program.json.

WHY THIS EXISTS. GMA 10 declared the Edwards (Balcones Fault Zone) NON-RELEVANT
for joint planning inside the Authority, because the Authority "has a unique role
in management of the Edwards (BFZ) Aquifer and legislative exemptions from the
joint planning process". So for a tract over the Edwards in Bexar, Comal, Hays,
Medina, Uvalde, Guadalupe, Caldwell or Atascosa County there is no adopted
desired future condition to comply with -- and a gap entry written in this same
session said the Authority's programme "is held in district_rules.yaml and
district_orders.json", which OVERSTATED what was there. That file records only
that the rules set no per-acre cap for a new applicant, and says in its own words
that "that permit system has not been read in full here". This reads it.

THE THREE THINGS A READER NEEDS, and what each one is not:

  THE CAP is statutory and absolute. Rule 711.164 sets the groundwater the Board
  may permit under initial regular permits at 572,000 acre-feet a year from 1
  January 2008 -- "shall not exceed, nor be less than". It is not a cap on what
  one tract may pump and it is not an amount available: it is the size of a
  closed pool of existing rights. New production is obtained by ACQUIRING those
  rights, not by applying for an allocation, which is the single most
  consequential difference between this aquifer and a Chapter 36 district.

  CRITICAL PERIOD is a reliability fact, not a permission one. A permit holder's
  authorised volume is CUT, by a stated percentage, when springflow or an index
  well falls below a trigger -- to 44 percent at Stage V. A permitted acre-foot
  in this aquifer is therefore not an acre-foot in a drought, and anyone sizing a
  supply from a permit volume alone will oversize it.

  THE TRIGGER RULE IS ASYMMETRIC, and that asymmetry is the point: a stage
  TIGHTENS when the 10-day average of ANY one of the triggers falls below it, and
  loosens only when ALL of them are back above. Reductions arrive faster than
  they leave.

READ FROM A LAYOUT EXTRACTION, DELIBERATELY. The retained text of these rules was
extracted in reading order, and in that form Table 1's columns interleave: the
flows, the well levels, the stages and the percentages arrive as one undivided
run of values. Their order can be GUESSED -- five triggers then five stages then
five percentages -- and a guess that pairs a 44 percent cut with the wrong
trigger is exactly the kind of error nothing downstream could catch. So the
table is read from `pdftotext -layout` on the retained PDF, where the columns
stay columns, and the parser requires each row to arrive with its own fields on
one line.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, re, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PDF = os.path.join(ROOT, "data", "water", "raw", "district_rules",
                   "edwards-aquifer-authority--4b083b83.pdf")
OUT = os.path.join(ROOT, "data", "water", "eaa_program.json")
VERSION = "eaa-program-1"

AUTHORITY = "Edwards Aquifer Authority"
SOURCE_URL = "https://www.edwardsaquifer.org/wp-content/uploads/2024/07/EAA-Rules.pdf"
# The eight counties the Authority's own TWDB-approved management plan names,
# quoted and verified in data/water/gcd_plan_extent.yaml. NOT the ten a polygon
# intersect finds and not the seven TWDB's district count says.
COUNTIES = ["Bexar", "Medina", "Uvalde", "Atascosa", "Comal", "Caldwell", "Hays", "Guadalupe"]

POOLS = ("SAN ANTONIO POOL", "UVALDE POOL")
STAGES = ("I", "II", "III", "IV", "V")
# A CELL MAY CARRY A FOOTNOTE MARK, and Stage V's row carries three of them:
# "< 45/40**", "<625" with no space, and "V**". A first version required a bare
# value and silently read four stages instead of five -- silently only in the
# sense that the count check caught it, which is why the count check is there.
_CELL = r"(?:N/A|<\s*[\d/]+)\*{0,2}"
ROW = re.compile(
    r"^\s*(?P<comal>" + _CELL + r")\s+(?P<marcos>" + _CELL + r")\s+"
    r"(?P<well>" + _CELL + r")\s+(?P<stage>I{1,3}|IV|V)\*{0,2}\s+(?P<cut>N/A|\d+%)\s*$")


class RulesNotAsExpected(Exception):
    """The rules did not contain what this module says they contain."""


def layout_text(pdf: str = PDF) -> str:
    """`pdftotext -layout` on the retained rules, into a temporary file.

    The extraction is not kept: it is 470 KB of a document already on disk, and
    a second copy of the same text is a thing to go stale. What IS kept is the
    pdf's sha256, so the figures below can be tied to the bytes they came from.
    """
    if not os.path.exists(pdf):
        raise RulesNotAsExpected(
            f"{pdf} is not on disk. data/water/raw/ is gitignored, so a checkout cannot re-read the "
            f"rules; re-fetch them with fetch_district_rules.py before running this")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "eaa.txt")
        subprocess.run(["pdftotext", "-layout", pdf, out], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(out, encoding="utf-8", errors="replace") as fh:
            return fh.read()


def cap(text: str) -> dict:
    """Rule 711.164's total, with the sentence it is stated in."""
    m = re.search(r"pursuant to initial regular permits beginning\s+(?P<from>[A-Z][a-z]+ \d+, \d{4}),"
                  r"\s*shall not exceed, nor be less than,\s*(?P<af>[\d,]+)\s*acre-feet for each calendar "
                  r"year", re.sub(r"\s+", " ", text))
    if not m:
        raise RulesNotAsExpected("rule 711.164's total permitted withdrawals sentence is not in the rules")
    return {
        "acre_feet_per_year": int(m.group("af").replace(",", "")),
        "from": m.group("from"),
        "rule": "§ 711.164 Groundwater Available for Initial Regular Permits",
        "quote": m.group(0).strip(),
        "shall_not_exceed_nor_be_less_than": (
            "the rule fixes the total in both directions, which is what makes this a closed pool of "
            "rights rather than a ceiling with room under it"),
        "what_it_is_not": (
            "not a cap on what one tract may pump, and not an amount available to a new user. New "
            "production here is obtained by ACQUIRING existing permitted rights; there is no per-acre "
            "allocation to apply for, which is the difference that matters most against a Chapter 36 "
            "district."),
        "term_and_emergency_permits_sit_outside_it": (
            "§ 711.166 and § 711.168 place term and emergency permits outside this total, so the "
            "572,000 figure is not the whole of what the Authority may authorise in a year"),
    }


def _cell(v: str):
    """A trigger cell as the table prints it, or None where it prints N/A.

    The footnote marks are dropped from the VALUE and the value is kept as text
    rather than turned into a number: "< 45/40" is two thresholds on two
    different rolling averages, and making it a float would have to pick one.
    """
    v = v.replace("*", "").strip()
    return None if v == "N/A" else re.sub(r"<\s*", "<", v)


def critical_period(text: str) -> dict:
    """Table 1, both pools, from the layout extraction and never by column order."""
    lines = text.split("\n")
    where = [i for i, ln in enumerate(lines)
             if "Critical Period Triggers, Stages, and Withdrawal Reductions" in ln
             and "....." not in ln]
    if not where:
        raise RulesNotAsExpected("Table 1 is not in the rules")
    pools: dict = {}
    pool = None
    for ln in lines[where[-1]:]:
        flat = re.sub(r"\s+", " ", ln).strip()
        for p in POOLS:
            if flat == p or flat.endswith(p):
                pool = p
        m = ROW.match(ln)
        if m and pool:
            g = m.groupdict()
            pools.setdefault(pool, []).append({
                "stage": g["stage"],
                "comal_springs_cfs_below": _cell(g["comal"]),
                "san_marcos_springs_cfs_below": _cell(g["marcos"]),
                "index_well_ft_msl_below": _cell(g["well"]),
                "withdrawal_reduction": None if g["cut"] == "N/A" else g["cut"],
                "line": flat,
            })
        if flat.startswith("CHAPTER 717"):
            break
    for p in POOLS:
        got = [r["stage"] for r in pools.get(p, [])]
        if got != list(STAGES):
            raise RulesNotAsExpected(f"{p}: read stages {got}, expected {list(STAGES)}")
    m = re.search(r"A change to a critical period stage with higher withdrawal reduction percentages,"
                  r"(.{0,700}?)are all above the same stage trigger level\.", re.sub(r"\s+", " ", text))
    return {
        "pools": pools,
        "index_wells": {"SAN ANTONIO POOL": "J-17", "UVALDE POOL": "J-27"},
        "trigger_rule_quote": re.sub(r"\s+", " ", m.group(0)).strip() if m else None,
        "the_rule_is_asymmetric": (
            "a stage TIGHTENS when the 10-day average of ANY ONE trigger -- Comal springflow, San Marcos "
            "springflow, or the index well -- falls below it, and loosens only when ALL of them are back "
            "above the same stage's level. Reductions arrive faster than they leave, and a supply sized "
            "on an average year will meet them sooner than a symmetric reading suggests."),
        "what_a_reduction_is": (
            "a percentage cut to a PERMIT HOLDER'S authorised annual volume while the stage is in force, "
            "not a cut to what the aquifer holds and not a restriction on exempt wells. A permitted "
            "acre-foot in this aquifer is not an acre-foot in a drought."),
        "stage_v_trigger_is_two_averages": (
            "Stage V is entered on springflow either under 45 cfs on a ten-day rolling average or under "
            "40 cfs on a three-day one, and expires only on a ten-day average of 45 cfs or more"),
    }


def build(out: str = OUT) -> dict:
    text = layout_text()
    sha = hashlib.sha256(open(PDF, "rb").read()).hexdigest()
    rec = {
        "meta": {
            "version": VERSION,
            "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
            "authority": AUTHORITY,
            "source": "Edwards Aquifer Authority Rules",
            "source_url": SOURCE_URL,
            "pdf_sha256": sha,
            "counties": COUNTIES,
            "counties_basis": ("the Authority's own TWDB-approved management plan, quoted and re-verified "
                               "in data/water/gcd_plan_extent.yaml"),
            "why_this_is_not_a_desired_future_condition": (
                "GMA 10 declared the Edwards (BFZ) non-relevant for joint planning inside the Authority, "
                "so no desired future condition was adopted for it. What governs instead is this "
                "programme. No adopted condition is not the same as no rules."),
            "read_from_a_layout_extraction": (
                "Table 1 is read from `pdftotext -layout` on the retained PDF. In the reading-order "
                "extraction this project already held, the table's columns interleave into one undivided "
                "run of values whose order can only be GUESSED, and a guess that pairs the 44 percent cut "
                "with the wrong trigger is an error nothing downstream could catch."),
        },
        "cap": cap(text),
        "critical_period": critical_period(text),
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    cp = rec["critical_period"]["pools"]
    print(f"{AUTHORITY}: cap {rec['cap']['acre_feet_per_year']:,} acre-feet/year from "
          f"{rec['cap']['from']}; critical period "
          + "; ".join(f"{p} {len(v)} stages to "
                      f"{[r['withdrawal_reduction'] for r in v][-1]}" for p, v in cp.items())
          + f" → {out}")
    return rec["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="the Edwards Aquifer Authority's cap and critical period")
    ap.add_argument("--out", default=OUT)
    ap.parse_args()
    build()


if __name__ == "__main__":
    main()
