"""Adopted desired future conditions that TWDB's summary PDFs never printed:
the county-scale tables inside each GMA's own 2021 explanatory report, and the
area-wide statements whose extent is a management area rather than a county.

WHY THIS EXISTS. data/water/dfc_2021.json is built from TWDB's per-GMA SUMMARY
PDFs, and those summaries print whatever scale each GMA chose to summarise at.
For GMA 8 that is the aquifer-wide scale: eight formations, eight figures, no
counties. So 79 counties that are covered by a groundwater district came out of
the summary with no adopted condition at all -- and forty-two of them are sitting
in a table headed "GMA 8 Adopted DFCs - County Scale" in GMA 8's own explanatory
report, which this project already holds.

THE TWO KINDS ARE NOT THE SAME KIND, and this module keeps them apart:

  scale "county"     a figure the GMA adopted FOR THAT COUNTY. GMA 8's Table 6
                     gives Bosque 53 feet on the Glen Rose and 189 on the Travis
                     Peak; GMA 15's Table 6 gives Fayette 44 feet. These are as
                     specific as an adopted condition gets.
  scale "area_wide"  a figure the GMA adopted for an AREA. A county under it has
                     an adopted condition, and that condition is not a county
                     number. It is never divided: a GMA-wide average apportioned
                     across the GMA's counties would be a figure this project
                     invented, indistinguishable to a reader from an adopted one.

AN EM DASH IS NOT A ZERO. GMA 8's county table uses "—" for a formation with
no adopted condition in that county, and 0 for one adopted AT zero (Taylor's
Antlers). Those are different facts and the parser keeps them different. A
negative is a third fact again: Johnson's Paluxy is -57, a water level adopted to
RISE, and Goliad's Chicot is -4. Nothing here takes an absolute value.

WHAT IS NOT DONE. A table is only read when this module DECLARES its shape --
its banner line, its columns in order, its row form and the number of rows to
expect. There is no generic table sniffer, because a sniffer that mis-aligns one
column publishes a Hosston figure as a Hensell figure and nothing downstream can
tell. Each declaration is checked against the document on every run: wrong row
count, unknown county, or a cell that is neither a number nor an em dash is a
failure, not a warning.

    reports   data/water/raw/dfc_reports/*.txt  retained text of the 41 fetched
                                                2021 joint-planning documents,
                                                with manifest.json carrying each
                                                PDF's sha256
    area-wide data/water/dfc_area_wide.yaml     curated quotes, re-found in the
                                                report before they are used
    counties  data/boundaries/tx_counties.geojson
    gma       data/overlays/gma.geojson         TWDB's own management-area
                                                boundaries, for the counties an
                                                area-wide condition reaches
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "water", "raw", "dfc_reports")
AREA_WIDE = os.path.join(ROOT, "data", "water", "dfc_area_wide.yaml")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
GMA = os.path.join(ROOT, "data", "overlays", "gma.geojson")
OUT = os.path.join(ROOT, "data", "water", "dfc_county_conditions.json")
VERSION = "dfc-county-conditions-1"

DASH = "—"          # em dash: the source's "no condition for this formation"
EN = "–"

# A county is in a GMA when this much of the COUNTY lies inside it. The floor is
# bounded from ABOVE by the data, not chosen: Williamson is 3.46% inside GMA 12
# and GMA 12's summary names Williamson, so any floor over 3.4% would drop a
# county the publisher itself places there. It is bounded from BELOW by the edge
# artifacts -- Culberson 0.08% in GMA 3, Kent 0.33% in GMA 7, Red River 0.62% in
# GMA 11 -- which are two polygons digitised from different sources disagreeing
# along a shared line. 1% sits in the gap, and every pair it admits between 0.1%
# and 1% is named in the output so the cost of the choice is visible.
MIN_COUNTY_SHARE = 0.01


class TableNotAsDeclared(Exception):
    """A declared table did not look the way this module says it looks."""


class QuoteNotInTheReport(Exception):
    """A curated quote could not be found in the report it cites."""


class StatementNotInTheSummary(Exception):
    """A curated statement is not what TWDB's adopted summary sheet prints."""


DFC = os.path.join(ROOT, "data", "water", "dfc_2021.json")


# ---------------------------------------------------------------- declarations
# Each entry names ONE table in ONE report and says exactly what it looks like.
# `banner` is the literal line the table prints above its header, which is what
# makes a page-break repeat of the same table findable; `rows` is the count this
# module expects to end with, and a mismatch stops the run.
TABLES = [
    {
        "key": "gma8_table6",
        "gma": 8, "file": "GMA8_DFCExpRep_2021.txt",
        "table": "Table 6",
        "banner": "GMA 8 Adopted DFCs - County Scale",
        "caption": ("GMA 8 DFCs adopted at a county scale for Northern Trinity and Woodbine "
                    "aquifers (except for Upper Trinity GCD counties, see Table 7 below for these "
                    "counties) based on total average drawdown in feet (both unconfined and "
                    "confined drawdown)."),
        "shape": "county_by_column",
        "columns": ["Woodbine", "Paluxy", "Glen Rose", "Twin Mountain",
                    "Travis Peak", "Hensell", "Hosston", "Antlers"],
        "aquifer": "Northern Trinity and Woodbine",
        "units": "feet", "measure": "total average drawdown",
        "baseline_year": 2010, "target_year": 2080,
        "period_source": "Table 3's own header in the same report states the 2010-2080 period",
        # 41, counted off the document rather than guessed: 32 rows on its first
        # page and 9 on its second. Four of them -- Bowie, Franklin, Hopkins and
        # Rains -- are em dashes all the way across, which is the table saying
        # GMA 8 adopted no Northern Trinity or Woodbine condition in those
        # counties at all. A row of nothing is still a row and still a finding.
        "rows": 41,
        "excludes": "Upper Trinity GCD counties, which Table 7 carries instead",
    },
    {
        "key": "gma8_table7",
        "gma": 8, "file": "GMA8_DFCExpRep_2021.txt",
        "table": "Table 7",
        "banner": "GMA 8 Adopted DFCs - Upper Trinity GCD by county",
        "caption": ("GMA 8 DFCs adopted at a county scale for Upper Trinity GCD counties for "
                    "Northern Trinity and Woodbine aquifers based on total average drawdown in "
                    "feet for outcrop and downdip areas."),
        "shape": "county_part_by_column",
        "columns": ["Antlers", "Paluxy", "Glen Rose", "Twin Mountain"],
        "aquifer": "Northern Trinity and Woodbine",
        "units": "feet", "measure": "total average drawdown",
        "baseline_year": 2010, "target_year": 2080,
        "period_source": "Table 3's own header in the same report states the 2010-2080 period",
        "rows": 8,
        "note": ("Upper Trinity GCD's counties are adopted SEPARATELY for the outcrop, where the "
                 "formation reaches the surface, and the downdip, where it is confined beneath "
                 "younger rock. The two are different numbers for the same county and the same "
                 "formation, and which one governs a tract depends on where the tract sits "
                 "relative to the outcrop line. Neither is the county's figure."),
    },
    {
        "key": "gma8_table9",
        "gma": 8, "file": "GMA8_DFCExpRep_2021.txt",
        "table": "Table 9",
        "banner": "County       Ellenburger-San Saba Aquifer     Hickory Aquifer         Marble Falls Aquifer",
        "caption": ("GMA 8 DFCs adopted at a county scale for the Llano Uplift Aquifers based on "
                    "total average feet of drawdown."),
        "shape": "county_by_column",
        "columns": ["Ellenburger-San Saba", "Hickory", "Marble Falls"],
        "aquifer": "Llano Uplift",
        "units": "feet", "measure": "total average drawdown",
        "baseline_year": None, "target_year": None,
        "period_source": "the table states no period; the report's Llano Uplift section is the place to read one",
        "rows": 4,
    },
]

# GMA 15's table is a third shape: county, unit, value down three columns, with
# two counties whose label sits on a line of its own between the unit rows that
# belong to it. Declared separately because the row rule is different.
GMA15 = {
    "key": "gma15_table6",
    "gma": 15, "file": "GMA15_DFCExpRep_2021.txt",
    "table": "Table 6",
    "caption": ("Adopted DFCs for each county in GMA 15 expressed as average drawdown "
                "from January 1, 2000 through December 31, 2080."),
    "aquifer": "Gulf Coast Aquifer System",
    "units": "feet", "measure": "average drawdown",
    "anchor": "Adopted DFCs for each county in GMA 15 expressed as average drawdown",
    "last": "Wharton",
    # 18 rows over 14 counties, read off the document: twelve counties with one
    # hydrogeologic unit each, Colorado with two and Goliad with four. The
    # counties are NAMED rather than counted, because counting is what let an
    # earlier version publish Colorado's figure under Jasper County and still
    # come out at 18 rows and 14 counties.
    "rows": 18,
    "counties": ["Aransas", "Bee", "Calhoun", "Colorado", "DeWitt", "Fayette", "Goliad",
                 "Jackson", "Karnes", "Lavaca", "Matagorda", "Refugio", "Victoria", "Wharton"],
    "the_report_disagrees_with_its_own_caption": (
        "The prose immediately above this table says the adopted conditions are expressed "
        "\"for each county and the entire GMA from January 1, 2020 through December 31, 2080\", "
        "and the table's own caption says \"from January 1, 2000 through December 31, 2080\". "
        "2020 and 2000. BOTH are recorded and NEITHER is corrected: which one the districts "
        "adopted is a question for GMA 15, and a sixty-year baseline read as an eighty-year one "
        "changes what every figure in the table means."),
    "gma_wide_beside_it": (
        "the same passage adopts a GMA-wide ceiling as well -- \"The DFC for GMA 15 shall not "
        "exceed an average drawdown of 13 feet for the Gulf Coast Aquifer System\" -- so a GMA 15 "
        "county carries both its own figure and a management-area ceiling."),
    "evaluation_factors": (
        "GMA 15 also adopted evaluation factors: plus or minus 3 feet for every county except "
        "Goliad, whose factors run by hydrogeologic unit (Chicot 17, Evangeline 36, Burkeville 14, "
        "Jasper 7 feet). An evaluation factor is the band within which the district treats the "
        "condition as met. It is not slack in the condition and it is not an error bar."),
}


# GMA 8's Table 8 is a fourth shape and a DIFFERENT MEASURE. Its conditions are
# acre-feet per MONTH of spring and stream flow under a repeat of the drought of
# record, not feet of drawdown, so they are read into their own rows and never
# summed with, ranked against or rendered beside the drawdown figures. A flow
# and a water level are different physical quantities and a reader who saw
# "100" beside "189" in one list would have no way to know that.
GMA8_FLOW = {
    "key": "gma8_table8",
    "gma": 8, "file": "GMA8_DFCExpRep_2021.txt",
    "table": "Table 8",
    "anchor": "Table 8. GMA 8 DFCs in acre-feet per month spring/stream flow adopted for the Edwards",
    "stop": "Table 9.",
    "caption": ("GMA 8 DFCs in acre-feet per month spring/stream flow adopted for the Edwards (BFZ) "
                "Aquifer."),
    "aquifer": "Edwards (Balcones Fault Zone)",
    "units": "acre-feet per month",
    "measure": "spring and stream flow under a repeat of the drought of record",
    "counties": ["Bell", "Travis", "Williamson"],
    "rows": 3,
    "what_a_flow_condition_is_not": (
        "a volume of water available to anybody. It is a floor on how much the aquifer keeps discharging "
        "to a creek under the worst drought on record, and it constrains pumping upgradient rather than "
        "granting anything downstream."),
}


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("’", "'")
                  .replace("“", '"').replace("”", '"')).strip()


def ckey(s: str) -> str:
    """A county name reduced to what two publishers can agree on.

    GMA 15's report writes "De Witt" and the Census writes "DeWitt". That is a
    spacing difference in the same name, not a resemblance, and this is the same
    reduction the rest of this project keys counties by. It does NOT make
    "Kleburg" into "Kleberg": letters have to match, only punctuation and spacing
    are dropped.
    """
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def county_names() -> dict:
    """{key: the Census spelling} for the 254 Texas counties."""
    with open(COUNTIES, encoding="utf-8") as fh:
        return {ckey(f["properties"]["name"]): f["properties"]["name"]
                for f in json.load(fh)["features"]}


def cell(tok: str) -> tuple:
    """One table cell as (value, how_the_source_wrote_it).

    The three cases the source actually uses are different facts and stay
    different: an em dash is NO adopted condition for that formation in that
    county, 0 is a condition adopted AT zero, and a negative is a water level
    adopted to rise. Anything else stops the run rather than being coerced.
    """
    t = tok.strip()
    if t in (DASH, EN, "-", "--"):
        return None, "no_condition_adopted_for_this_formation"
    m = re.fullmatch(r"(-?\d+)", t)
    if not m:
        raise TableNotAsDeclared(f"cell {t!r} is neither a whole number nor an em dash")
    v = int(m.group(1))
    if v < 0:
        return v, "adopted_as_a_rise_not_a_drawdown"
    if v == 0:
        return 0, "adopted_at_zero"
    return v, "adopted"


def read_lines(path: str) -> list:
    with open(path, encoding="utf-8") as fh:
        return fh.read().split("\n")


def rows_after(lines: list, banner: str, known: dict, parts: bool = False) -> list:
    """Every data row under every appearance of `banner`.

    A long table is printed once per page, banner and all, so the banner is
    searched for repeatedly and the rows are accumulated. A row ends the run when
    it stops looking like one -- the page furniture between two halves of a table
    is what that rule is for.
    """
    out, seen = [], set()
    for i, ln in enumerate(lines):
        if norm_ws(ln) != norm_ws(banner):
            continue
        for ln2 in lines[i + 1:]:
            s = ln2.rstrip()
            if not s.strip():
                continue
            toks = s.split()
            # Header rows carry no numeric or dash cell at all.
            if not any(t in (DASH, EN) or re.fullmatch(r"-?\d+", t) for t in toks):
                if len(out) > len(seen):   # already into the body -> the table ended
                    break
                continue
            name, rest = split_row(toks, known, parts)
            if name is None:
                break
            key = (name, tuple(rest))
            if key in seen:
                continue
            seen.add(key)
            out.append((name, rest, s))
    return out


def split_row(toks: list, known: dict, parts: bool) -> tuple:
    """A row's county name off the front of its cells.

    County names run to two words ("Red River", "San Saba") and Upper Trinity's
    rows carry an outcrop/downdip suffix that the text layer sometimes spaces
    away from the name ("Hood -O"). The name is taken by matching against the
    real county list rather than by counting tokens, so a table with a different
    number of columns cannot silently shift the split.
    """
    # The name can only run over LEADING tokens that are not themselves cells.
    # Keying a county by its letters alone is right for "De Witt" against
    # "DeWitt", and wrong the moment the run is allowed to swallow a cell: "Bell
    # \u2014" reduces to "bell" just as well as "Bell" does, and an earlier version
    # took the em dash as part of the name and lost a column off every row.
    lead = 0
    while lead < len(toks) and not (toks[lead] in (DASH, EN)
                                    or re.fullmatch(r"-?\d+", toks[lead])):
        lead += 1
    for take in (3, 2, 1):
        if take > min(lead, len(toks)):
            continue
        head = " ".join(toks[:take])
        suffix = None
        if parts:
            m = re.fullmatch(r"(.+?)\s*[-" + EN + DASH + r"]\s*([OD])", head)
            if not m:
                continue
            head, suffix = m.group(1).strip(), m.group(2)
        hit = known.get(ckey(head))
        if hit:
            return (hit if suffix is None else f"{hit}|{suffix}"), toks[take:]
    return None, []


def parse_table(spec: dict, known: dict) -> list:
    lines = read_lines(os.path.join(RAW, spec["file"]))
    parts = spec["shape"] == "county_part_by_column"
    rows = rows_after(lines, spec["banner"], known, parts)
    if len(rows) != spec["rows"]:
        raise TableNotAsDeclared(
            f"{spec['key']}: declared {spec['rows']} rows, found {len(rows)}: "
            f"{[r[0] for r in rows]}")
    cols = spec["columns"]
    out = []
    for name, cells, line in rows:
        if len(cells) != len(cols):
            raise TableNotAsDeclared(
                f"{spec['key']}: row {name!r} has {len(cells)} cells, declared {len(cols)}")
        county, part = (name.split("|") + [None])[:2]
        for col, tok in zip(cols, cells):
            v, how = cell(tok)
            out.append({
                "county": county,
                "part": {"O": "outcrop", "D": "downdip"}.get(part),
                "aquifer": spec["aquifer"], "formation": col,
                "value": v, "how_the_source_wrote_it": how,
                "units": spec["units"], "measure": spec["measure"],
                "baseline_year": spec["baseline_year"], "target_year": spec["target_year"],
                "scale": "county", "gma": spec["gma"],
                "table": spec["table"], "caption": spec["caption"],
                "file": spec["file"], "line": " ".join(line.split()),
            })
    return out


def parse_prose_table(spec: dict, known: dict) -> list:
    """A county table whose DFC is a SENTENCE, wrapped over several lines.

    The text layer prints each county's condition as a small paragraph with the
    county's name at the start of the line it happens to fall on -- the middle
    one here -- so a county claims the unclaimed lines before it and the lines
    after it up to the next county, the same rule GMA 15's table needs. The
    figure is then read out of the sentence and the sentence is kept whole
    beside it, because the number alone loses "in Salado Creek" and "during a
    repeat of the drought of record", which are most of what it means.
    """
    lines = read_lines(os.path.join(RAW, spec["file"]))
    start = end = None
    for i, ln in enumerate(lines):
        if start is None and spec["anchor"] in norm_ws(ln):
            for j in range(i + 1, min(i + 8, len(lines))):
                if lines[j].split() == ["County", "DFC"]:
                    start = j + 1
                    break
        elif start is not None and norm_ws(ln).startswith(spec["stop"]):
            end = i
            break
    if start is None or end is None:
        raise TableNotAsDeclared(f"{spec['key']}: could not find the table body under {spec['anchor']!r}")

    body = [ln for ln in lines[start:end] if ln.strip()]
    at = {}
    for i, ln in enumerate(body):
        toks = ln.split()
        for take in (3, 2, 1):
            if take >= len(toks):
                continue
            hit = known.get(ckey(" ".join(toks[:take])))
            if hit:
                at[i] = (hit, " ".join(toks[take:]))
                break
    if sorted(n for n, _ in at.values()) != sorted(spec["counties"]):
        raise TableNotAsDeclared(f"{spec['key']}: declared counties {sorted(spec['counties'])}, found "
                                 f"{sorted(n for n, _ in at.values())}")
    # WHERE ONE COUNTY'S SENTENCE ENDS IS DECIDED BY THE SENTENCE, NOT BY THE
    # LAYOUT. A first version ran each block from the previous county label to
    # the next, and every row came out carrying the first line of the row below
    # it -- Bell's condition ended "...drought of record Maintain at least 42
    # acre-feet per month of aggregated". The figures were right and the
    # sentences were wrong, which is the worse half to get wrong, because the
    # sentence is where "in Salado Creek" and "during a repeat of the drought of
    # record" live. A block now grows outward from its label and stops at the
    # line that would give it a SECOND figure, so the invariant that each
    # condition states one quantity is what draws the boundary. Every line of the
    # body must end up claimed exactly once, and that is asserted.
    marks = sorted(at)
    taken = set(marks)
    recs = []
    FIG = re.compile(r"at least\s+[\d,]+\s+acre-feet per month", re.I)
    for i in marks:
        county, own = at[i]
        lo = hi = i
        parts = [own]
        for step, edge in ((-1, -1), (1, len(body))):
            j = i + step
            while j != edge:
                if j in taken:
                    break
                trial = ([body[j]] + parts) if step < 0 else (parts + [body[j]])
                if len(FIG.findall(norm_ws(" ".join(trial)))) > 1:
                    break
                parts = trial
                taken.add(j)
                lo, hi = min(lo, j), max(hi, j)
                j += step
        text = norm_ws(" ".join(parts))
        m = re.search(r"at least\s+([\d,]+)\s+acre-feet per month", text, re.I)
        if not m:
            raise TableNotAsDeclared(f"{spec['key']}: no acre-feet per month figure for {county}: {text!r}")
        if len(FIG.findall(text)) != 1:
            raise TableNotAsDeclared(f"{spec['key']}: {county}'s condition states "
                                     f"{len(FIG.findall(text))} figures, not one: {text!r}")
        feature = re.search(r"\bin ([A-Z][A-Za-z]* (?:Creek|River|Springs?))\b", text)
        recs.append({
            "county": county, "part": None,
            "aquifer": spec["aquifer"], "formation": None,
            "value": int(m.group(1).replace(",", "")),
            "how_the_source_wrote_it": "adopted",
            "units": spec["units"], "measure": spec["measure"],
            "statement": text,
            "named_feature": feature.group(1) if feature else None,
            "aggregated_across_the_county": feature is None,
            "baseline_year": None, "target_year": None,
            "scale": "county", "gma": spec["gma"],
            "table": spec["table"], "caption": spec["caption"],
            "file": spec["file"], "line": text,
        })
    if len(recs) != spec["rows"]:
        raise TableNotAsDeclared(f"{spec['key']}: declared {spec['rows']} rows, found {len(recs)}")
    if len(taken) != len(body):
        raise TableNotAsDeclared(
            f"{spec['key']}: {len(body) - len(taken)} lines of the table belong to no county: "
            f"{[body[j].strip() for j in range(len(body)) if j not in taken]}")
    return recs


def parse_gma15(spec: dict, known: dict) -> list:
    """GMA 15's Table 6: county, hydrogeologic unit, value.

    Two counties -- Colorado and Goliad -- have several units, and the text layer
    puts the county's name on a line of its own with its unit rows both ABOVE and
    BELOW it. So a bare county label claims the unlabelled unit rows on either
    side of it, up to the next labelled row.

    A UNIT OF THE GULF COAST AQUIFER IS ALSO THE NAME OF A TEXAS COUNTY, and the
    first version of this function published Colorado County's 25 feet as Jasper
    County's. The Gulf Coast Aquifer System's units are Chicot, Evangeline,
    Burkeville and JASPER, and Jasper County is a real county 200 miles east in
    GMA 14. A name match made the join and the row counts still came out right,
    which is why this function now requires a labelled row to carry BOTH a county
    name AND a non-empty unit after it: "Jasper 25" has no unit left over, so it
    is a unit row, not a county row. The expected county set is declared and
    asserted for the same reason -- counting rows proved nothing.
    """
    lines = read_lines(os.path.join(RAW, spec["file"]))
    # ANCHOR ON THE TABLE'S OWN HEADER, not on its first county. A first draft
    # started at the first line beginning "Aransas " and landed in the report's
    # total-estimated-recoverable-storage table, which also starts at Aransas and
    # carries seven numeric columns. The caption appears twice -- once in the list
    # of tables, once over the table -- so the header row is what distinguishes
    # them.
    start = end = None
    for i, ln in enumerate(lines):
        if spec["anchor"] not in norm_ws(ln):
            continue
        for j in range(i + 1, min(i + 8, len(lines))):
            if lines[j].split() == ["County", "Aquifer", "DFC"]:
                start = j + 1
                break
        if start is not None:
            break
    if start is not None:
        for i in range(start, len(lines)):
            if ckey(lines[i].strip().split()[0] if lines[i].split() else "") and \
               lines[i].strip().startswith(spec["last"] + " "):
                end = i
                break
    if start is None or end is None:
        raise TableNotAsDeclared(f"{spec['key']}: could not find the table body under "
                                 f"{spec['anchor']!r}")

    parsed = []          # (county-or-None, unit, value, line)
    labels = []          # (index into parsed, county) for bare label lines
    for ln in lines[start:end + 1]:
        t = ln.strip()
        if not t:
            continue
        m = re.fullmatch(r"(.+?)\s+(-?\d+)", t)
        if not m:
            hit = known.get(ckey(t))
            if hit:
                labels.append((len(parsed), hit))
                continue
            raise TableNotAsDeclared(f"{spec['key']}: line {t!r} is neither a row nor a county")
        head, val = m.group(1).strip(), int(m.group(2))
        county, unit = None, head
        toks = head.split()
        for take in (3, 2, 1):
            if take >= len(toks):        # a county name must leave a unit behind it
                continue
            hit = known.get(ckey(" ".join(toks[:take])))
            if hit:
                county, unit = hit, " ".join(toks[take:]).strip()
                break
        parsed.append([county, unit, val, " ".join(t.split())])

    # Each bare label claims the unlabelled rows immediately before and after it.
    for at, county in labels:
        k = at - 1
        while k >= 0 and parsed[k][0] is None:
            parsed[k][0] = county
            k -= 1
        k = at
        while k < len(parsed) and parsed[k][0] is None:
            parsed[k][0] = county
            k += 1
    orphan = [p for p in parsed if p[0] is None]
    if orphan:
        raise TableNotAsDeclared(f"{spec['key']}: {len(orphan)} rows claimed by no county: "
                                 f"{[o[3] for o in orphan]}")
    if len(parsed) != spec["rows"]:
        raise TableNotAsDeclared(f"{spec['key']}: declared {spec['rows']} rows, found {len(parsed)}")
    got = sorted({p[0] for p in parsed})
    if got != sorted(spec["counties"]):
        raise TableNotAsDeclared(f"{spec['key']}: declared counties {sorted(spec['counties'])}, "
                                 f"found {got}")
    recs = []
    for county, unit, val, line in parsed:
        v, how = cell(str(val))
        recs.append({
            "county": county, "part": None,
            "aquifer": spec["aquifer"], "formation": unit,
            "value": v, "how_the_source_wrote_it": how,
            "units": spec["units"], "measure": spec["measure"],
            "baseline_year": None, "target_year": 2080,
            "baseline_is_disputed_in_the_report": spec["the_report_disagrees_with_its_own_caption"],
            "scale": "county", "gma": spec["gma"],
            "table": spec["table"], "caption": spec["caption"],
            "file": spec["file"], "line": line,
        })
    return recs


# ------------------------------------------------------------------- area-wide
def gma_counties() -> tuple:
    """Which counties each management area reaches, from TWDB's own boundary.

    Returns (per-GMA county shares, the pairs the floor admits only narrowly).
    GMA boundaries do NOT follow county lines -- 37 counties sit in more than one
    -- so a share is carried with every pair and a county reached in part is
    recorded as reached in part.
    """
    from shapely.geometry import shape
    from shapely.prepared import prep
    with open(COUNTIES, encoding="utf-8") as fh:
        cs = []
        for f in json.load(fh)["features"]:
            g = shape(f["geometry"])
            if not g.is_valid:
                g = g.buffer(0)
            cs.append((f["properties"]["name"], g, prep(g)))
    with open(GMA, encoding="utf-8") as fh:
        gs = {}
        for f in json.load(fh)["features"]:
            g = shape(f["geometry"])
            if not g.is_valid:
                g = g.buffer(0)
            gs[int(f["properties"]["GMAnum"])] = g
    out, narrow = {}, []
    for n, g in sorted(gs.items()):
        hits = []
        for cn, cg, cp in cs:
            if not cp.intersects(g):
                continue
            it = cg.intersection(g)
            if it.is_empty or not cg.area:
                continue
            share = it.area / cg.area
            if share >= MIN_COUNTY_SHARE:
                hits.append({"county": cn, "share_of_county": round(share, 4)})
            elif share >= 0.001:
                narrow.append({"county": cn, "gma": n, "share_of_county": round(share, 4)})
        out[n] = sorted(hits, key=lambda h: -h["share_of_county"])
    return out, narrow


def area_wide(path: str = AREA_WIDE, verify: bool = True) -> list:
    """The curated area-wide statements, each re-found in its report first.

    A quote that appears SEVERAL times is accepted here, unlike in the district
    plan-extent loader, and the difference is deliberate rather than a relaxation:
    there the quote's job was to identify WHICH counties a name refers to, so a
    second occurrence could be about a different district and the curator could
    have read the wrong one. Here the quote IS the adopted statement, matched
    exactly, so repeated occurrences are the report restating its own condition
    in its summary, its body and its resolution. The count is published anyway.
    """
    import yaml
    with open(path, encoding="utf-8") as fh:
        spec = yaml.safe_load(fh) or {}

    # THE STATEMENT AND THE EXTENT COME FROM DIFFERENT DOCUMENTS, so they are
    # checked against different documents. Where an entry sets
    # statement_from_store, its quote is what TWDB's ADOPTED SUMMARY SHEET
    # prints, and it is verified against data/water/dfc_2021.json rather than
    # against the report -- the reports wrap those sentences across lines and
    # hyphenate them, so re-finding them in the report text would fail for a
    # typesetting reason and say nothing about whether the statement is right.
    # The extent quote is always checked against the report, because the extent
    # is the claim the report is being cited for.
    adopted = {}
    if os.path.exists(DFC):
        with open(DFC, encoding="utf-8") as fh:
            for r in json.load(fh).get("records") or []:
                if r.get("statement"):
                    adopted.setdefault((r.get("gma"), norm_ws(r.get("aquifer"))), set()).add(
                        norm_ws(r["statement"]))

    out, cache = [], {}
    for key, e in spec.items():
        rec = dict(e)
        rec["key"] = key
        rec["quote_checked"] = False
        rec["quote_occurrences"] = None
        if e.get("statement_from_store"):
            have = adopted.get((e["gma"], norm_ws(e["aquifer"])))
            if adopted and (not have or norm_ws(e["quote"]) not in have):
                raise StatementNotInTheSummary(
                    f"{key}: TWDB's adopted summary for GMA {e['gma']} does not print this statement "
                    f"for {e['aquifer']}. Either the sheet was reparsed or the statement was mistyped; "
                    f"both mean the figure below rests on nothing")
            rec["statement_checked_against"] = "TWDB's adopted per-GMA summary (data/water/dfc_2021.json)"
        f = os.path.join(RAW, e["file"])
        if verify and os.path.exists(f):
            if f not in cache:
                cache[f] = norm_ws(open(f, encoding="utf-8").read())
            text = cache[f]
            for field in ("quote", "counties_quote", "not_reached_quote"):
                q = e.get(field)
                if not q or (field == "quote" and e.get("statement_from_store")):
                    continue
                n = text.count(norm_ws(q))
                if n == 0:
                    raise QuoteNotInTheReport(f"{key}.{field}: not in {e['file']}")
                if field == "quote":
                    rec["quote_occurrences"] = n
            rec["quote_checked"] = True
        elif verify:
            rec["quote_not_checked_because"] = (
                f"{e['file']} is not on disk. The report texts live under data/water/raw/, "
                f"which is gitignored, so a checkout cannot re-find a quote. This is a missing "
                f"CHECK, not a failed one.")
        out.append(rec)
    return out


def non_relevant_by_district(cross: str | None = None) -> tuple:
    """Non-relevant designations whose Location names a DISTRICT, given counties.

    A management area may declare part of a relevant aquifer NON-RELEVANT for
    joint planning, and then no desired future condition is adopted for it. That
    is a real finding about a tract -- there is nothing to comply with, and the
    reason is on the record -- but the site line only ever showed it when the
    designation's Location named the COUNTY. GMA 10's says "Edwards Aquifer
    Authority", and the answer it carries is the one a reader over the Edwards in
    Bexar County most needs: the Authority "has a unique role in management of
    the Edwards (BFZ) Aquifer and legislative exemptions from the joint planning
    process".

    THE RULE IS NARROW ON PURPOSE. A Location is split on semicolons and a part
    is accepted only when the WHOLE part normalises to a district this project
    can already resolve -- one whose polygon intersect and TWDB's own county
    count agree, or whose own approved management plan names its counties. No
    substring matching, because "Hill County UWCD" inside a longer phrase is not
    a statement that the phrase is about that district.

    AND A LOCATION THAT BEGINS "Outside of" IS REFUSED OUTRIGHT. There the named
    districts are exactly where the designation does NOT apply, so resolving
    their counties would attach the finding to the counties it excludes -- the
    one error in this whole area that would invert a fact rather than blur it.
    """
    import build_gcd_counties as g
    with open(g.OUT, encoding="utf-8") as fh:
        ds = json.load(fh)["districts"]
    plans = g.plan_extent()
    with open(DFC, encoding="utf-8") as fh:
        recs = json.load(fh)["records"]
    rows, refused = [], []
    for r in recs:
        if r.get("table") != "non_relevant":
            continue
        loc = (r.get("location") or "").strip()
        if not loc:
            continue
        if re.match(r"(?i)\s*outside\s+of\b", loc):
            refused.append({"gma": r.get("gma"), "aquifer": r.get("aquifer"), "location": loc,
                            "refused_because": ("the Location says OUTSIDE of these districts, so their "
                                                "counties are where the designation does not apply")})
            continue
        for part in [p.strip() for p in loc.split(";")]:
            key = g.norm(part)
            d = ds.get(key)
            p = plans.get(key)
            if d and d.get("agrees_with_twdb") and d.get("counties"):
                cs, how = d["counties"], (f"{d['name']}'s own published boundary intersected with county "
                                          f"boundaries; TWDB's own count for it "
                                          f"({d['twdb_county_count']}) agrees")
            elif p:
                cs, how = p["counties"], (f"quoted from {p['district']}'s own TWDB-approved management "
                                          f"plan ({p['plan_year']}): \u201c{p['quote']}\u201d")
            else:
                continue
            for c in cs:
                rows.append({"county": c, "gma": r.get("gma"), "aquifer": r.get("aquifer"),
                             "authority": part, "how_the_counties_were_resolved": how,
                             "justification": r.get("justification"),
                             "location_as_printed": loc, "page": r.get("page"), "file": r.get("file")})
    return rows, refused


def build(out: str = OUT) -> dict:
    known = county_names()
    rows = []
    for spec in TABLES:
        rows.extend(parse_table(spec, known))
    rows.extend(parse_gma15(GMA15, known))
    rows.extend(parse_prose_table(GMA8_FLOW, known))

    with open(os.path.join(RAW, "manifest.json"), encoding="utf-8") as fh:
        man = json.load(fh)["documents"]
    by_text = {v.get("text"): {"pdf": k, "sha256": v.get("sha256"), "url": v.get("url"),
                               "pages": v.get("pages"), "fetched": v.get("fetched")}
               for k, v in man.items() if v.get("text")}
    for r in rows:
        r["report"] = by_text.get(r["file"], {})

    aw = area_wide()
    shares, narrow = gma_counties()
    area_rows = []
    for e in aw:
        basis = e.get("counties_basis")
        if basis == "named_in_the_report":
            cs = [{"county": c, "share_of_county": None} for c in e.get("counties") or []]
        elif basis == "gma_boundary_intersect_minus_named_exclusions":
            # The condition states its own exclusions -- "Outside of Uvalde and
            # Bexar Counties" -- so the counties it reaches are the management
            # area's, less the ones it names. The exclusions are taken from the
            # sentence, never inferred, and a name that is not a county of that
            # area stops the run rather than being dropped quietly.
            drop = {ckey(c) for c in e.get("counties_excluded") or []}
            have = {ckey(h["county"]) for h in shares.get(e["gma"]) or []}
            missing = sorted(c for c in (e.get("counties_excluded") or []) if ckey(c) not in have)
            if missing:
                raise TableNotAsDeclared(
                    f"{e['key']}: excludes {missing}, which the boundary intersect does not place in "
                    f"GMA {e['gma']} at all")
            cs = [h for h in (shares.get(e["gma"]) or []) if ckey(h["county"]) not in drop]
        else:
            cs = shares.get(e["gma"]) or []
        for c in cs:
            area_rows.append({
                "county": c["county"], "share_of_county_in_the_gma": c.get("share_of_county"),
                "aquifer": e["aquifer"], "formation": None,
                "statement": e["quote"], "reading": e.get("reading"),
                "extent": e["extent"], "extent_wording": e["extent_wording"],
                "scale": "area_wide", "gma": e["gma"],
                "counties_basis": e.get("counties_basis"),
                "quote_checked": e.get("quote_checked"),
                "quote_occurrences": e.get("quote_occurrences"),
                "file": e["file"], "report": by_text.get(e["file"], {}),
                "superseded": e.get("superseded"),
                "limitation_the_report_states": e.get("limitation_the_report_states"),
                "adopted": e.get("adopted"),
                "counties_quote": e.get("counties_quote"),
                "counties_reading": e.get("counties_reading"),
                "counties_excluded": e.get("counties_excluded"),
                "not_in_the_summary_sheet": e.get("not_in_the_summary_sheet"),
                "statement_checked_against": e.get("statement_checked_against"),
                "boundary_change": e.get("boundary_change"),
            })
    not_reached = []
    for e in aw:
        for c, why in (e.get("counties_the_condition_does_not_reach") or {}).items():
            not_reached.append({"county": c, "gma": e["gma"], "aquifer": e["aquifer"],
                                "not_bound_because": why,
                                "quote": e.get("not_reached_quote"),
                                "reading": e.get("not_reached_reading")})

    nr_rows, nr_refused = non_relevant_by_district()

    BLANK = {"county_scale": [], "area_wide": [], "not_bound": [], "non_relevant_via_district": []}
    counties: dict = {}

    def slot(name: str) -> dict:
        return counties.setdefault(name, {k: list(v) for k, v in BLANK.items()})

    for r in rows:
        slot(r["county"])["county_scale"].append(r)
    for r in area_rows:
        slot(r["county"])["area_wide"].append(r)
    for r in not_reached:
        slot(r["county"])["not_bound"].append(r)
    for r in nr_rows:
        slot(r["county"])["non_relevant_via_district"].append(r)

    meta = {
        "version": VERSION,
        "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "cycle": "2021 joint planning",
        "what_this_is": (
            "adopted desired future conditions read out of the GMAs' own explanatory reports, "
            "for counties TWDB's per-GMA summary PDF did not name. The summary prints whatever "
            "scale each management area chose to summarise at; the report underneath it often "
            "prints a finer one."),
        "county_scale_rows": len(rows),
        "county_scale_counties": len({r["county"] for r in rows}),
        "area_wide_rows": len(area_rows),
        "area_wide_counties": len({r["county"] for r in area_rows}),
        "counties": len(counties),
        "tables_read": [{"key": s["key"], "gma": s["gma"], "table": s["table"],
                         "caption": s["caption"], "file": s["file"], "rows": s["rows"]}
                        for s in TABLES] + [
                        {"key": GMA15["key"], "gma": 15, "table": GMA15["table"],
                         "caption": GMA15["caption"], "file": GMA15["file"],
                         "rows": GMA15["rows"]},
                        {"key": GMA8_FLOW["key"], "gma": 8, "table": GMA8_FLOW["table"],
                         "caption": GMA8_FLOW["caption"], "file": GMA8_FLOW["file"],
                         "rows": GMA8_FLOW["rows"]}],
        "a_flow_is_not_a_drawdown": (
            "GMA 8's Table 8 adopts conditions in ACRE-FEET PER MONTH of spring and stream flow under a "
            "repeat of the drought of record, for Bell, Travis and Williamson. Those rows carry units of "
            "acre-feet per month and are never summed with, ranked against or rendered beside the feet of "
            "drawdown the other tables give: a flow and a water level are different physical quantities and "
            "a reader seeing 100 beside 189 in one list could not tell. " + GMA8_FLOW["what_a_flow_condition_is_not"]),
        "a_county_figure_and_an_area_figure_are_not_the_same_claim": (
            "county_scale rows are figures a management area adopted FOR THAT COUNTY. area_wide "
            "rows are one figure adopted for a whole area, attached to each county the area "
            "reaches and NEVER divided among them. An area-wide average apportioned across "
            "counties would be a number this project invented, and a reader could not tell it "
            "from an adopted one."),
        "an_em_dash_is_not_a_zero": (
            "GMA 8's county table writes an em dash where no condition was adopted for that "
            "formation in that county, 0 where one was adopted at zero, and a negative where the "
            "water level is adopted to RISE. Three different facts, kept apart: value is null for "
            "the first, 0 for the second, negative for the third, and how_the_source_wrote_it "
            "says which."),
        "what_an_adopted_condition_is_not": (
            "a desired future condition is the aquifer state a management area's districts agreed "
            "to manage toward over decades, expressed as an average over an area. It is not a "
            "permit, not a yield, not a guarantee, and not a prediction for any one tract. An "
            "average drawdown of 189 feet in a county does not mean a well on a given parcel will "
            "see 189 feet, and a condition met area-wide can be missed badly in one place."),
        "outcrop_and_downdip": GMA8_NOTE,
        "gma_15_baseline": GMA15["the_report_disagrees_with_its_own_caption"],
        "gma_15_gma_wide_ceiling": GMA15["gma_wide_beside_it"],
        "gma_15_evaluation_factors": GMA15["evaluation_factors"],
        "counties_an_area_wide_condition_does_not_reach": not_reached,
        "non_relevant_designations_naming_a_district": {
            "rows": len(nr_rows),
            "counties": len({r["county"] for r in nr_rows}),
            "what_this_is": (
                "a management area may declare part of a relevant aquifer NON-RELEVANT for joint "
                "planning, and then no desired future condition is adopted for it. Where the "
                "designation's Location names a DISTRICT rather than a county, nothing reached the "
                "county before. GMA 10's Edwards (BFZ) designation names the Edwards Aquifer "
                "Authority, and its justification is the answer a reader over the Edwards in Bexar "
                "County most needs."),
            "a_location_that_says_outside_is_refused": (
                "where a Location begins \u201cOutside of\u201d, the districts it names are exactly "
                "where the designation does NOT apply. Resolving their counties would attach the "
                "finding to the counties it excludes, which would invert a fact rather than blur it."),
            "refused": nr_refused,
        },
        "how_an_area_wide_conditions_counties_were_found": (
            f"from the report's own list of counties where it gives one, and otherwise by "
            f"intersecting TWDB's published management-area boundary with county boundaries, "
            f"keeping a county where at least {MIN_COUNTY_SHARE:.0%} of the COUNTY lies inside. "
            f"GMA boundaries do not follow county lines -- 37 Texas counties sit in more than one "
            f"management area -- so each pair carries the share and a county reached in part is a "
            f"county reached in part."),
        "the_floor_is_bounded_by_the_data_not_chosen": (
            "the 151 county-to-management-area pairs that the adopted summaries THEMSELVES assert "
            "are an independent control on this intersect, and all 151 survive the floor. They "
            "also bound it from above: Williamson is 3.46% inside GMA 12 and GMA 12's summary "
            "names Williamson, so a floor above 3.4% would drop a pair the publisher asserts. "
            "Below the floor sit the edge artifacts two differently-digitised polygons produce "
            "along a shared line, and the pairs between 0.1% and 1% are listed here rather than "
            "silently dropped."),
        "pairs_the_floor_rejected_narrowly": narrow,
        "sources": {
            "reports": "data/water/raw/dfc_reports (2021 joint-planning documents, gitignored)",
            "area_wide": "data/water/dfc_area_wide.yaml",
            "gma_boundaries": "TWDB Groundwater Management Areas (data/overlays/gma.geojson)",
            "counties": "US Census TIGER county boundaries (data/boundaries/tx_counties.geojson)",
        },
        "area_wide_statements": [
            {k: v for k, v in e.items() if k not in ("counties",)} for e in aw],
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "counties": counties}, fh, indent=1)
    print(f"{meta['county_scale_rows']} county-scale rows over {meta['county_scale_counties']} "
          f"counties; {meta['area_wide_rows']} area-wide rows over "
          f"{meta['area_wide_counties']} counties → {out}")
    for t in meta["tables_read"]:
        print(f"    {t['file']} {t['table']}: {t['rows']} rows")
    for n in not_reached:
        print(f"    NOT BOUND {n['county']} (GMA {n['gma']}): {n['not_bound_because']}")
    return meta


GMA8_NOTE = (
    "Upper Trinity GCD's four counties -- Hood, Montague, Parker and Wise -- carry two adopted "
    "figures for the same formation, one for the OUTCROP where it reaches the surface and one for "
    "the DOWNDIP where it is confined beneath younger rock. Which governs a tract depends on which "
    "side of the outcrop line the tract sits, so neither is the county's number and this store "
    "publishes both with the part named.")


def main() -> None:
    ap = argparse.ArgumentParser(description="county-scale and area-wide adopted DFCs from the "
                                             "GMAs' own explanatory reports")
    ap.add_argument("--out", default=OUT)
    ap.parse_args()
    build()


if __name__ == "__main__":
    main()
