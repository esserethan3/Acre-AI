#!/usr/bin/env python3
"""A groundwater district's permit register, imported as AGGREGATES ONLY
→ data/water/district_permit_registers/<slug>.json.

    python3 platform/bulk/import_district_permit_register.py --district "Post Oak Savannah GCD" \\
        --file response.xlsx --received 2026-10-15 \\
        [--sheet NAME] [--header-row N] [--unit af|gal|kgal|mg] [--request-ref PIR-...] \\
        [--map use=Use,volume="Permitted Amount (AF/yr)",county=County,aquifer=Aquifer,status=Status,used="Metered Use"]
        [--map ...,kind="Permit Type"] [--county-for-all NAME] [--aquifer-for-all NAME]

THE IMPORT PATH, BUILT BEFORE ANY REGISTER ARRIVES. Exactly one register is
held today (the Edwards Aquifer Authority's, read_eaa_permits.py), and the
locator (fetch_district_permit_registers.py) says which other districts
publish one and which will have to be asked. Whichever way a list comes —
downloaded from a district's site, or as the answer to a records request —
this is how it enters, and the rule it enters under is the EAA's:

  HOLDER NAMES, PERMIT NUMBERS AND PER-PERMIT VOLUMES ARE NEVER CARRIED.
  The register is reduced at the row it is read to counts, sums and a size
  distribution per use, county and aquifer. A per-permit volume is a
  quasi-identifier — a district's largest municipal permit IS the city — and
  the project's standing rule keeps holders out of every store, memo, index,
  tile and answer. Anyone who needs a named holder reads the district's own
  page, which is where the authoritative answer lives.

WHAT IS KEPT PER ROW: use class (as the district spells it, and a folded
class), county, aquifer, status, the year the permit ends, and the permitted
volume in acre-feet a year. WHAT IS NEVER KEPT: any column whose header names a
holder, owner, permittee, applicant, address, permit or well number, or tract;
those columns are dropped by name before a value is read, and the dropped
headers are listed in the store so the drop is auditable.

NO FIGURE GIVES ONE PERMIT BACK (2026-11-11). Menard County UWD's list, the
first register small enough to show it, would have come out with four sums
that were each one well's own volume. So:
  * a sum is carried only over three permits or more (MIN_PERMITS): for the
    register, and for each use, county, aquifer, status and end year;
  * where the groups too small to state hold fewer than three permits between
    them, the smallest stated group's sum is withheld with theirs, since the
    total less the stated sums would otherwise be theirs alone; what is
    withheld is stated once, together (sums_not_stated_apart), when it is
    three permits' or more;
  * the median is the size bin the middle permit falls in, never its volume;
    and the largest permit's share is gone, since times the total it was the
    permit. No sum over permits picked by their size takes its place: beside
    a class's own sum, the three largest permits' sum could leave one
    permit's.

A LABEL IS KEPT ONLY WHEN IT READS AS A CLASS. A use, an aquifer or a status is
kept as the district spells it when every word of it is a class word for its
field (USE_WORDS, STATUS_WORDS, and for an aquifer the words of USGS's aquifer
names in data/water/usgs_aquifer_codes.json) and it holds no digit; a county
when it is one of the 254. Any other label — a note or a name written into
the cell — is counted under "(not spelled here)" and never kept. A use is
still folded to its class from what the cell says.

THE SHEET AS IT COMES. A title may sit above the header: the header is the
first row in which a permitted-volume column is found (--header-row names it
outright). The unit is the one the volume column's header states (acre-feet,
gallons, thousands of gallons, million gallons); --unit is needed only when it
states none, and a --unit the header contradicts is refused. A column of
gallons a minute is a rate and is never a volume. A row with nothing but a
computed zero is not a row. THE SHEET'S OWN TOTAL — a row whose volume cell
adds the rows above it, or that says "total", or the last row with a volume
and nothing that names a permit — is kept apart from the permits
(sheet_total) with how many of them it adds. Where it leaves out one or two
permits, only it is carried and no sum of our own, since the difference would
be theirs; where what it leaves out cannot be told, it is not carried.

OF A DROPPED COLUMN only two things are ever looked at: whether its cell is
empty, and whether it says "total" — to tell the sheet's own total and an
empty row from a permit. No value of it is kept, printed or compared with
anything else.

PERMITTED IS NOT PUMPED. A register states what may be produced. Where the
same sheet carries a column of amounts used, metered or reported, that column
is never taken for the permitted volume: it is summed apart (reported), under
the same floor, in the unit its own header states or else as written. Where a
district publishes production in a file of its own, that is a different
importer.

A ZERO ADDS NOTHING (district-permit-register-3, 2026-11-13). A used column is
summed over its amounts above zero, and the floor of three counts those rows
alone. Central Texas GCD's permit list carries a reported amount on each of its
199 permits, 197 of them zero: over all 199 the sum would have been the other
two permits' own. The rows whose amount is zero are counted apart, and the
permits a used sum is set beside are those with both a volume and an amount
above zero.

A PERMIT'S KIND, AN END DATE CENTURIES ON, AND ONE COUNTY FOR A WHOLE LIST
(district-permit-register-4, 2026-11-13). Hemphill County UWCD's list showed
all three:
  * a list may say what kind of permit each row is (drilling, small or large
    production, export). --map kind=<column> reads it, and only so: a column
    called "Type" can as well say whether a well is new or metered, so it is
    never guessed. by_kind is under the same floor as every split, and a kind
    is kept as spelled only when every word of it is a kind word (KIND_WORDS);
  * an end date more than a century after the list was received is no
    schedule of renewals: Hemphill writes a 999-year term for the permits its
    Rule 5.119(b) says do not expire. Such a row ends under "no end in view",
    and the meta says how many rows and which years were written;
  * where a list has no county or aquifer column and the office's own words
    put every row in one county or one aquifer, --county-for-all and
    --aquifer-for-all state it; the county must be one of the 254 and the
    aquifer must read as a class, and a list with the column is refused.
And NO PERMIT IS GIVEN BACK ACROSS SPLITS. The floor holds each split apart,
but sums from two or three splits can be differenced: in Hemphill's list the
small production permits' sum, less those that end with no end in view, less
the cancelled ones, was the one expired small production permit's own
volume. Every sum the store states (the total, each split's groups and what
each holds back together, the sheet's own total, the permits beside a used
sum) is an equation over the permits' volumes; a permit's volume is given back
exactly when its unit vector lies in their row space. After the floor, the
smallest group sum that holds a permit given back is withheld, and again,
until none is (sums_withheld_across_splits counts them).

A HOLDER COLUMN SPELLED "PERMITEE", AND WHAT FOLLOWS A LIST'S TOTAL
(district-permit-register-5, 2026-11-14). Brewster County GCD's workbook showed
both:
  * its holder column is headed "Permitee". DROP takes the word with one t as
    with two, so the column is dropped by name before a value is read, as
    "Permittee" always was. Before, it was only ignored;
  * below its own total, a formula that adds the permit rows above it, the
    sheet keeps its working: a figure in gallons and the same in acre-feet.
    A total whose formula adds the rows above it closes the list, and a row
    below it that carries no label is not a permit. Such rows are counted
    (rows_below_the_sheet_total) and read no further. A row below that
    carries a use, a county, an aquifer, a status, an end date or a kind is
    still read as a permit.

CLASS WORDS, A LIST IN TWO SHEETS, GALLONS A YEAR, AND THE OIL AND GAS CLASS KEPT
(district-permit-register-6, 2026-12-12). Five lists read on 2026-12-12 showed four things:
  * class labels the word lists did not hold: Prairielands GCD's uses ("Supplying water for oil or gas
    production", "Filling a pond or other surface impoundment", "Commercial / Public Water System", "Livestock
    Watering (exempt)") and statuses ("Saved", "Transferred", "Waived"), Lone Star GCD's statuses ("Active w/
    Conditions", "Pending Approval", "Denied, Voided, or Expired") and Blanco-Pedernales GCD's aquifer "M.
    Trinity". Their words are class words now, each added after its label was read on the terminal;
  * a list kept in more than one sheet: Southwestern Travis County GCD's workbook holds its operating permits and
    its general permits a sheet each, under the same column names. --sheet may be given more than once: each sheet
    is read from its own header row, every column the store reads must be found in each (a used column in one
    alone is allowed), and the rows are one list. A sheet whose volume cells are formulas is refused there, since
    a total could not say which sheet's rows it adds;
  * a header that states its unit as "GPY", gallons per year (Blanco-Pedernales GCD's), is read as gallons;
  * where a split's small groups hold fewer than three permits between them, one stated group is held back with
    them, the one with the fewest permits. In Prairielands GCD's list that was the oil and gas class, the one a
    reader of oilfield water came for. The oil and gas class is now the last to be held back so: the smallest of
    the other stated groups goes instead, and what is protected is the same.

A DISTRICT'S PRODUCER SHEETS (--producer-sheets FILE ...). Some districts keep
the permit totals and the reported production in one workbook a year: a block
per producer, the producer's permit total beside its months, and the sheet's
own totals at the foot. Lost Pines GCD answered its records request that way on
2026-11-02 (LPGCD_WProd2021-2025.xls). Each year enters as AGGREGATES: the
sheet's own printed totals (the permits' total, acre-feet pumped, acre-feet
exported), the same sums taken over every producer row, how many producer rows
the sheet's printed pumped total adds up, and a size distribution of the permit
totals. No label is read and no producer's figure is kept; a sum over fewer
than three producer rows is not carried, since it could be one producer's.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(ROOT, "data", "water", "district_permit_registers")
AQUIFER_CODES = os.path.join(ROOT, "data", "water", "usgs_aquifer_codes.json")
MIN_PERMITS = 3                    # a sum over fewer permits than this is not carried: it could be one permit's own
HEADER_SEARCH = 25                 # a header is looked for in a sheet's first rows: a title or a blank line may sit above it
NOT_SPELLED = "(not spelled here)"
FAR_YEARS = 100                    # an end date more than this many years after the list was received is no end in view
NO_END = "no end in view"
VERSION = "district-permit-register-6"
KEEP_LAST = "oil_and_gas"          # the use class held back last where a stated group must go with the small ones

# Columns the importer will NOT read, matched on the folded header and on the header as written (so "Permit #" is
# caught, which folds to "permit"). A header naming a holder in any of these ways is dropped before its values are
# seen. Whole words where a part of a word would catch a volume: "gallons" holds "lon" and "allocation" "location".
# "Permittee" is caught spelled with one t as well (Brewster County GCD's "Permitee", 2026-11-14).
DROP = re.compile(
    r"(holder|owner|permit+ee|applicant|name|address|street|\bcity\b|\bstate\b|zip|phone|e\s*mail|contact|entity|company|"
    r"operator|lessee|customer|producer|\buser\b|organi[sz]ation|business|driller|permit\s*(?:nos?|num|number|id|#)|"
    r"well\s*(?:nos?|num|number|id|#)|\bid\b|tract|legal|abstract|survey\s*(?:no|num)|parcel|account|\blat(?:itude)?\b|"
    r"\blon(?:gitude)?\b|\blong\b(?! term)|coord|\blocation\b)", re.I)
KEEP_NAME = re.compile(r"^(?:county|aquifer|formation|use) name$")      # a label's own name column is not a holder's
# The fields this store keeps, and the header spellings that mean them (matched folded, as whole words).
FIELDS = {
    "use": ("use", "use type", "type of use", "purpose", "use class", "water use", "permitted use", "category", "well use",
            "purpose of use", "beneficial use"),
    "volume": ("permitted amount", "permitted volume", "authorized amount", "authorized volume", "annual production",
               "permitted af", "af/yr", "acre-feet", "acre feet", "amount", "volume", "gallons per year", "gal/yr",
               "permitted production", "allocation", "annual withdrawal", "water production", "gallons", "ac ft", "acft"),
    "county": ("county", "county name"),
    "aquifer": ("aquifer", "formation", "source aquifer", "aquifer name"),
    "status": ("status", "permit status", "active", "well status"),
    "term_end": ("expiration", "expires", "expiration date", "term end", "end date"),
    "kind": (),                    # read only where --map names it: a "Type" column may say something else
    "used": ("amount used", "metered", "reported production", "production reported", "reported use", "actual production",
             "actual use", "pumped", "pumpage", "water used"),
}
# A column of what was produced. "ReportedProduction_gallons_2026" (Southwestern Travis County GCD's) folds to one
# word, so the joined spelling is caught by itself; "Total Produced (gal)" is Lone Star GCD's.
USED = re.compile(r"\b(?:used|metered|reported|actual|pumped|pumpage|produced)\b|\breportedproduction\b")
PERMITTED = re.compile(r"permit|authori[sz]|approv|allocat|allow")              # a column of what may be
UNIT_TO_AF = {"af": 1.0, "gal": 1.0 / 325851.0, "kgal": 1000.0 / 325851.0, "mg": 1000000.0 / 325851.0}
_UNIT_RANK = {"af": 0, "kgal": 1, "gal": 2, "mg": 3}
# Use classes. A use that names oil and gas work is its own class, apart from the rest of industry.
USE_CLASS = [("oil_and_gas", r"\bfrac|hydraulic\s*frac|\boil\b|\bo\s*&\s*g\b|oil\s*field|"
                             r"\bgas\s*(?:well|drilling|production)|drilling\s*(?:supply|rig|water)|rig\s*supply"),
             ("municipal", r"munic|public\s*supply|public\s*water|pws|\bcity\b|utility|water\s*supply\s*corp|wsc|"
                           r"domestic\s*supply"),
             ("irrigation", r"irrig|agric|farm|crop"),
             ("industrial", r"indust|manufact|commercial|mining|oil|gas|power|steam|electric"),
             ("livestock", r"livestock|stock|cattle|ranch|dairy|poultry"),
             ("domestic", r"domestic|household|residential"),
             ("recreation", r"recreat|golf|park|amenity"),
             ("other", r".")]
BINS = [(0, 10), (10, 50), (50, 100), (100, 500), (500, 1000), (1000, 5000), (5000, 10000), (10000, float("inf"))]
# The words a label may be made of to be kept as spelled. A word that is not here is not a class word: the label is
# counted and not kept. A new class word is added here on purpose, after the label is read on the terminal.
USE_WORDS = frozenset("""irrigation irrigated agricultural agriculture ag farm farming crop crops livestock stock cattle
    dairy poultry ranching feedlot municipal public water supply pws utility domestic household residential industrial
    industry manufacturing commercial mining mine quarry sand gravel aggregate oil gas frac fracking fracturing hydraulic
    drilling rig oilfield exploration production power steam electric generation cooling recreation recreational golf
    course park amenity landscape lawn pond lake fill wildlife aquaculture fish nursery orchard vineyard winery bottling
    bottled export transport wholesale retail institutional school monitoring monitor test observation dewatering
    remediation geothermal closed loop fire protection suppression construction dust control station other unknown unstated none
    multiple mixed use uses well wells and or of for the non exempt historic new operating permit n a na
    system systems filling surface impoundment watering supplying""".split())
STATUS_WORDS = frozenset("""active inactive expired void voided pending approved denied issued renewed renewal cancelled
    canceled revoked suspended terminated withdrawn operational operating plugged capped abandoned unused open closed test
    well production permit backup standby emergency monitor monitoring confidential confidental temporary permanent new
    existing exempt non unknown unstated none other in use not drilled proposed complete completed current historic yes
    no true false n a na saved transferred waived w with conditions approval or""".split())
KIND_WORDS = frozenset("""production producing operating operation historic historical existing validation regular
    small large drilling construction export exportation transport transfer temporary emergency permit permits well wells
    general special conditional limited individual standard new renewal amendment use class
    non exempt domestic test""".split())
_AQUIFER_BASE = frozenset("""aquifer aquifers formation group member unknown unstated other none upper middle lower north
    south east west and of the undifferentiated alluvium alluvial n a na m""".split())
_TOTAL_WORD = re.compile(r"^(?:grand |sub |district )?totals?"
                         r"(?: (?:permitted|permits|volume|amount|production|af|ac ft|acre feet|gallons))?$")
_NUM = re.compile(r"^\$?\s*([0-9][0-9,]*(?:\.[0-9]*)?|\.[0-9]+)\s*"
                  r"(?:afy?|ac[\s./-]*ft\.?|acre[\s-]*f(?:ee|oo)t|gal(?:lon)?s?\.?|mg)?\s*(?:(?:/|per)\s*(?:yr|year)\.?)?$", re.I)
_aquifer_words: frozenset | None = None
_county_names: dict | None = None


def _fold(h) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(h or "").lower()).strip()


_SPELL = {f: tuple(_fold(s) for s in sps) for f, sps in FIELDS.items()}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _blank(v) -> bool:
    return v is None or str(v).strip() == ""


def _bin(lo, hi) -> str:
    return f"{lo}-{'' if hi == float('inf') else hi}"


def unit_of(header) -> str | None:
    """The unit a column's header states: af, gal, kgal or mg; "rate" for gallons a minute or a day, which is no
    annual volume; None when it states none."""
    f = _fold(header)
    if re.search(r"\b(?:gpm|gpd|mgd|cfs)\b|\bper (?:minute|min|day|month|hour)\b", f):
        return "rate"
    if re.search(r"\b(?:million gallons?|mg|mgy)\b", f):
        return "mg"
    gal = re.search(r"\bgal(?:lon)?s?\b|\bgpy\b", f)          # GPY: gallons per year
    if re.search(r"\bkgal\b", f) or (gal and re.search(r"\b(?:1000|1 000|thousands?)\b", f)):
        return "kgal"
    if gal:
        return "gal"
    if re.search(r"\bac(?:re)?s? ?(?:ft|feet|foot)\b|\bacft\b|\bafy?\b", f):
        return "af"
    return None


def _matches(folded: str, field: str) -> bool:
    return any(folded == sp or (len(sp) > 4 and re.search(rf"\b{re.escape(sp)}\b", folded)) for sp in _SPELL[field])


def _is_dropped(header) -> bool:
    f = _fold(header)
    return bool((DROP.search(f) or DROP.search(str(header).lower())) and not KEEP_NAME.match(f))


def volume_columns(header: list, taken=()) -> list:
    """The columns that could be the permitted volume, the best first: one whose header says permitted, authorized or
    approved before one that does not; acre-feet before gallons; then the sheet's own order. A column of amounts used
    is never one, nor a rate, nor a column dropped by name."""
    cands = []
    for i, h in enumerate(header):
        fh = _fold(h)
        if h in taken or _is_dropped(h) or (USED.search(fh) and not PERMITTED.search(fh)):
            continue
        u = unit_of(h)
        says = bool(PERMITTED.search(fh))
        if u == "rate" or not (_matches(fh, "volume") or (says and u)):
            continue
        cands.append(((0 if says else 1, _UNIT_RANK.get(u or "", 9), i), h))
    return [h for _, h in sorted(cands)]


def map_columns(header: list, explicit: dict | None = None) -> tuple[dict, list]:
    """(field → column, dropped columns). Explicit --map wins, matched on the header as written or folded; a column
    whose header names a holder is dropped even when --map points at it."""
    explicit = explicit or {}
    folded = {h: _fold(h) for h in header}
    dropped = [h for h in header if _is_dropped(h)]
    free = [h for h in header if h not in dropped]
    cols: dict[str, str] = {}
    for f, col in explicit.items():
        hit = next((h for h in free if h == col or folded[h] == _fold(col)), None)
        if hit is not None and f in FIELDS:
            cols[f] = hit
    if "used" not in cols:
        hit = next((h for h in free if h not in cols.values() and USED.search(folded[h]) and not PERMITTED.search(folded[h])
                    and (_matches(folded[h], "used") or unit_of(h) in UNIT_TO_AF)), None)
        if hit is not None:
            cols["used"] = hit
    if "volume" not in cols:
        cands = volume_columns(header, taken=tuple(cols.values()))
        if cands:
            cols["volume"] = cands[0]
    for f in ("use", "county", "aquifer", "status", "term_end"):
        if f not in cols:
            hit = next((h for h in free if h not in cols.values() and _matches(folded[h], f)), None)
            if hit is not None:
                cols[f] = hit
    return cols, dropped


def _unique(cells: list) -> list:
    """A header row's cells as column names: white space folded, and a blank, repeated or very long cell named by its
    place, so no two columns share a name and no sentence becomes one."""
    out: list[str] = []
    for i, c in enumerate(cells):
        h = re.sub(r"\s+", " ", str(c)).strip() if c is not None else ""
        if not h or h in out or len(h) > 80:
            h = f"(column {i + 1})"
        out.append(h)
    return out


def _letter(i: int) -> str:
    """A sheet's column letter for a 0-based column: 0 → A, 26 → AA."""
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def read_table(path: str, sheet: str | None = None, header_row: int | None = None, explicit: dict | None = None) -> dict:
    """A register's sheet: {"header", "rows" (one dict a row, by column name), "row_numbers" (each row's place on the
    sheet), "formulas" (sheet row → the formula in its volume cell, a workbook's only), "volume_letter", "header_row",
    "rows_above_the_header"}. The header is header_row when given, else the first of the sheet's first rows in which a
    permitted-volume column is found; rows with no cell filled are left out."""
    fgrid = None
    if path.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
        grid = [list(r) for r in ws.iter_rows(min_row=1, min_col=1, values_only=True)]
        wf = openpyxl.load_workbook(path, read_only=True, data_only=False)
        fs = wf[sheet] if sheet else wf[wf.sheetnames[0]]
        fgrid = [list(r) for r in fs.iter_rows(min_row=1, min_col=1, values_only=True)]
    else:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            grid = [list(r) for r in csv.reader(fh)]
    if header_row is None:
        header_row = next((i + 1 for i, r in enumerate(grid[:HEADER_SEARCH])
                           if "volume" in map_columns(_unique(r), explicit)[0]), None)
        if header_row is None:
            raise SystemExit(f"{os.path.basename(path)}: no row among the first {HEADER_SEARCH} has a permitted-volume "
                             "column; pass --header-row and --map volume=<column>")
    if not 1 <= header_row <= len(grid):
        raise SystemExit(f"--header-row {header_row}: the sheet has {len(grid)} rows")
    hi = header_row - 1
    header = _unique(grid[hi])
    vol = map_columns(header, explicit)[0].get("volume")
    rows, numbers, formulas = [], [], {}
    for j in range(hi + 1, len(grid)):
        r = grid[j]
        if all(_blank(c) for c in r):
            continue
        rows.append(dict(zip(header, list(r) + [None] * (len(header) - len(r)))))
        numbers.append(j + 1)
        if fgrid is not None and vol is not None and j < len(fgrid):
            vi = header.index(vol)
            f = fgrid[j][vi] if vi < len(fgrid[j]) else None
            if isinstance(f, str) and f.startswith("="):
                formulas[j + 1] = f
    unstored = sum(1 for row, number in zip(rows, numbers) if number in formulas and row.get(vol) is None)
    if unstored:
        raise SystemExit(f"{os.path.basename(path)}: {unstored} volume cells are formulas with no stored value, so nothing can be "
                         "read from them; open the workbook in a spreadsheet program and save it, then import that copy")
    return {"header": header, "rows": rows, "row_numbers": numbers, "formulas": formulas,
            "volume_letter": _letter(header.index(vol)) if vol is not None else None, "header_row": header_row,
            "rows_above_the_header": sum(1 for r in grid[:hi] if not all(_blank(c) for c in r))}


def read_tables(path: str, sheets: list[str], explicit: dict | None = None) -> dict:
    """A list kept in several sheets of one workbook, as one table of read_table's shape with "sheets" (each sheet's
    rows) beside it. Each sheet is read from its own header row. Every column the store reads must be found under the
    same name in each sheet, but a used column, which one sheet alone may carry; and no sheet's volume cells may be
    formulas, since a total could not say which sheet's rows it adds."""
    parts = [read_table(path, sh, None, explicit) for sh in sheets]
    want = {f: c for f, c in map_columns(parts[0]["header"], explicit)[0].items() if f != "used"}
    header = list(parts[0]["header"])
    rows: list = []
    numbers: list[int] = []
    per_sheet: dict[str, int] = {}
    for k, (sh, t) in enumerate(zip(sheets, parts)):
        cols = map_columns(t["header"], explicit)[0]
        differ = sorted(f for f, c in want.items() if cols.get(f) != c)
        extra = sorted(f for f in cols if f != "used" and f not in want)
        if differ or extra:
            raise SystemExit(f"sheet {sh!r} does not carry the first sheet's columns under the same names "
                             f"({', '.join(differ + extra)}): a list in several sheets is read only where they agree")
        if t["formulas"]:
            raise SystemExit(f"sheet {sh!r}: {len(t['formulas'])} volume cells are formulas; a list in several "
                             "sheets is read only where no sheet totals its own rows")
        header += [h for h in t["header"] if h not in header]
        rows += t["rows"]
        numbers += [k * 1_000_000 + n for n in t["row_numbers"]]      # a row's place, apart from every other sheet's
        per_sheet[sh] = len(t["rows"])
    return {"header": header, "rows": rows, "row_numbers": numbers, "formulas": {},
            "volume_letter": parts[0]["volume_letter"], "header_row": parts[0]["header_row"],
            "rows_above_the_header": sum(t["rows_above_the_header"] for t in parts), "sheets": per_sheet}


def read_rows(path: str, sheet: str | None = None) -> tuple[list, list]:
    """(header, rows) of a register's sheet: read_table's, for a caller that wants no more."""
    t = read_table(path, sheet)
    return t["header"], t["rows"]


def _num(v) -> float | None:
    """A volume as a number: a numeric cell, or text that is a number alone, thousands separators and a unit after it
    allowed. A date, a range or an identifier is not a number."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if v == v and abs(v) != float("inf") else None
    m = _NUM.match(str(v).strip())
    return float(m.group(1).replace(",", "")) if m else None


def _use_class(u: str) -> str:
    for cls, pat in USE_CLASS:
        if re.search(pat, u or "", re.I):
            return cls
    return "other"


def aquifer_words() -> frozenset:
    """The words an aquifer's label may be made of: those of USGS's aquifer names, held in
    data/water/usgs_aquifer_codes.json, with a few plain ones; without the store, the plain ones alone."""
    global _aquifer_words
    if _aquifer_words is None:
        words = set(_AQUIFER_BASE)
        try:
            with open(AQUIFER_CODES, encoding="utf-8") as fh:
                for n in json.load(fh)["names"].values():
                    words |= set(re.findall(r"[a-z]+", str(n).lower()))
        except (OSError, ValueError, KeyError):
            pass
        _aquifer_words = frozenset(words)
    return _aquifer_words


def _county(value: str) -> str | None:
    """One of the 254 counties as the platform spells it, or None: "MENARD COUNTY" and "Menard" are Menard."""
    global _county_names
    if _county_names is None:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from counties import ROSTER
        _county_names = {re.sub(r"[^a-z]", "", n.lower()): n for n in ROSTER}
    return _county_names.get(re.sub(r"[^a-z]", "", re.sub(r"\bco(?:unty)?\b\.?", "", value.lower())))


def label(field: str, value) -> str:
    """A cell's label as the store may keep it: "unstated" for an empty cell; the district's own spelling when it
    reads as a class (every word a class word for its field, and no digit; a county, one of the 254); else
    NOT_SPELLED."""
    s = re.sub(r"\s+", " ", str(value if value is not None else "")).strip()
    if not s:
        return "unstated"
    if field == "county":
        return _county(s) or NOT_SPELLED
    words = re.findall(r"[a-z]+", s.lower())
    allowed = {"use": USE_WORDS, "status": STATUS_WORDS, "kind": KIND_WORDS}.get(field) or aquifer_words()
    if not words or len(s) > 60 or re.search(r"\d", s) or any(w not in allowed for w in words):
        return NOT_SPELLED
    return s


def _year(v) -> str:
    """The year of a date cell, as text: a date, or text with a four-digit year in it; "unstated" otherwise."""
    if hasattr(v, "year"):
        return str(v.year)
    m = re.search(r"\b(19\d{2}|[23]\d{3})\b", str(v or ""))          # 3005, as a list may write a term of 999 years
    return m.group(1) if m else "unstated"


def _whole_column(formula) -> bool:
    """A formula that adds a table's whole column, SUM(Table1[gallons]), and not its own row's cell."""
    f = str(formula or "")
    return bool(re.search(r"\bSUM\(\s*\w+\[[^\[\]#@]+\]\s*\)", f, re.I)) and "#This Row" not in f and "@" not in f


def _given_back(rows: list[list[int]]) -> set[int]:
    """The permits whose own volume the stated sums give back. rows: each sum's membership, 1 for a permit it adds.
    A permit's volume follows from the sums exactly when its unit vector lies in their row space, which in the exact
    reduced row echelon form is a row with one entry, at that permit's column."""
    from fractions import Fraction
    m = [[Fraction(x) for x in row] for row in rows if any(row)]
    pivots: list[int] = []
    r, width = 0, len(m[0]) if m else 0
    for c in range(width):
        piv = next((i for i in range(r, len(m)) if m[i][c] != 0), None)
        if piv is None:
            continue
        m[r], m[piv] = m[piv], m[r]
        inv = 1 / m[r][c]
        m[r] = [x * inv for x in m[r]]
        for i in range(len(m)):
            if i != r and m[i][c] != 0:
                f = m[i][c]
                m[i] = [x - f * y for x, y in zip(m[i], m[r])]
        pivots.append(c)
        r += 1
        if r == len(m):
            break
    return {c for c, row in zip(pivots, m[:r]) if sum(1 for x in row if x != 0) == 1}


def _across_splits(out: dict, dims: dict, keys: list[dict], rownos: list[int], used: list[bool],
                   sheet_rows: set | None) -> int:
    """Withhold group sums, the smallest first, until no permit's volume follows from the store's sums taken together:
    the total, each split's stated groups and what each holds back together, the sheet's own total and the permits
    beside a used sum. keys: each permit's group in every split; rownos: each permit's row on the sheet; used: whether
    it carries a used amount above zero; sheet_rows: the rows the sheet's own total adds (None: every permit). Returns
    how many group sums were withheld; where no group sum is left to withhold, the totals go, the used permits' sum
    first."""
    n = len(keys)

    def sums() -> list[list[int]]:
        e = []
        if out["totals"]["permitted_af_per_year"] is not None:
            e.append([1] * n)
        for dim in dims:
            st = out.get(dim)
            if not st:
                continue
            for k, g in st.items():
                if "permitted_af_per_year" in g:
                    e.append([1 if p[dim] == k else 0 for p in keys])
            ap = out["sums_not_stated_apart"].get(dim)
            if ap and ap.get("permitted_af_per_year") is not None:
                held = {k for k, g in st.items() if g["permits"] and "permitted_af_per_year" not in g}
                e.append([1 if p[dim] in held else 0 for p in keys])
        stt = out.get("sheet_total")
        if stt and stt.get("permitted_af_per_year") is not None:
            e.append([1 if (sheet_rows is None or r in sheet_rows) else 0 for r in rownos])
        rep = out.get("reported") or {}
        if rep.get("permitted_af_per_year_over_the_same_permits") is not None:
            e.append([1 if u else 0 for u in used])
        return e

    why = "withheld: with the store's other sums it would give one permit's volume back"
    withheld = 0
    while n:
        back = _given_back(sums())
        if not back:
            break
        cands = sorted((k == KEEP_LAST, g["permits"], i, dim, k)
                       for i, dim in enumerate(dims) for k, g in (out.get(dim) or {}).items()
                       if "permitted_af_per_year" in g and any(keys[j][dim] == k for j in back))
        if not cands:
            rep, stt = out.get("reported") or {}, out.get("sheet_total") or {}
            if rep.get("permitted_af_per_year_over_the_same_permits") is not None:
                rep.pop("permitted_af_per_year_over_the_same_permits")
                rep.pop("permits_with_both", None)
                rep["why_no_permitted_sum"] = why
            elif stt.get("permitted_af_per_year") is not None:
                stt.pop("permitted_af_per_year")
                stt["carried"], stt["why"] = False, why
            else:
                out["totals"]["permitted_af_per_year"] = out["totals"]["mean_permit_af"] = None
                out["totals"]["why_no_sum"] = why
            continue
        _, _, _, dim, k = cands[0]
        st = out[dim]
        st[k].pop("permitted_af_per_year")
        withheld += 1
        held = [kk for kk, g in st.items() if g["permits"] and "permitted_af_per_year" not in g]
        if len(held) == 1:                      # a group held back alone would be stated by what is held back together
            rest = sorted((kk == KEEP_LAST, g["permits"], kk) for kk, g in st.items() if "permitted_af_per_year" in g)
            if rest:
                st[rest[0][2]].pop("permitted_af_per_year")
                withheld += 1
                held.append(rest[0][2])
        ap = {"groups": len(held), "permits": sum(st[kk]["permits"] for kk in held)}
        if ap["permits"] >= MIN_PERMITS:
            ap["permitted_af_per_year"] = round(sum(dims[dim][kk]["af"] for kk in held), 3)
        out["sums_not_stated_apart"][dim] = ap
    return withheld


def _floor(groups: dict, own_sums: bool) -> tuple[dict, dict | None]:
    """One dimension's groups under the floor. groups: label → {"rows", "permits", "af"}. Returns (label → {"rows",
    "permits"} with "permitted_af_per_year" where it may be stated, what is not stated apart or None). A group of one
    or two permits states no sum; where such groups hold fewer than three permits between them, the stated group with
    the fewest permits states none either, so that the total less the stated sums is never one or two permits'. The
    oil and gas class is the last to go so (KEEP_LAST): the smallest of the others is held back in its place."""
    held = {k for k, g in groups.items() if 0 < g["permits"] < MIN_PERMITS}
    if held and sum(groups[k]["permits"] for k in held) < MIN_PERMITS:
        rest = sorted((k for k, g in groups.items() if g["permits"] >= MIN_PERMITS),
                      key=lambda k: (k == KEEP_LAST, groups[k]["permits"], k))
        if rest:
            held.add(rest[0])
    out = {}
    for k in sorted(groups):
        g = groups[k]
        out[k] = {"rows": g["rows"], "permits": g["permits"]}
        if own_sums and g["permits"] >= MIN_PERMITS and k not in held:
            out[k]["permitted_af_per_year"] = round(g["af"], 3)
    if not held:
        return out, None
    apart = {"groups": len(held), "permits": sum(groups[k]["permits"] for k in held)}
    if own_sums and apart["permits"] >= MIN_PERMITS:
        apart["permitted_af_per_year"] = round(sum(groups[k]["af"] for k in held), 3)
    return out, apart


def build(district: str, header: list, rows: list, received: str, request_ref: str | None, source_file: str,
          sha: str, unit: str | None = None, explicit_map: dict | None = None, source_url: str | None = None, *,
          sheet: dict | None = None, county_for_all: str | None = None, aquifer_for_all: str | None = None) -> dict:
    """The store for one register. header and rows as read_table gives them; sheet, read_table's other facts (row
    numbers, the volume cells' formulas, the header's row), is what lets a workbook's own total say which rows it
    adds. unit is needed only when the volume column's header states none. county_for_all and aquifer_for_all are the
    county and aquifer the office's own words put the whole list in, where the list has no such column."""
    cols, dropped = map_columns(header, explicit_map)
    if county_for_all is not None:
        if "county" in cols:
            raise SystemExit(f"the list has a county column ({cols['county']!r}); --county-for-all is for a list without one")
        if _county(county_for_all) is None:
            raise SystemExit(f"--county-for-all {county_for_all!r} is not one of Texas's 254 counties")
        county_for_all = _county(county_for_all)
    if aquifer_for_all is not None:
        if "aquifer" in cols:
            raise SystemExit(f"the list has an aquifer column ({cols['aquifer']!r}); --aquifer-for-all is for a list without one")
        if label("aquifer", aquifer_for_all) != re.sub(r"\s+", " ", aquifer_for_all).strip():
            raise SystemExit(f"--aquifer-for-all {aquifer_for_all!r} does not read as an aquifer")
        aquifer_for_all = re.sub(r"\s+", " ", aquifer_for_all).strip()
    for_all = {"county": county_for_all, "aquifer": aquifer_for_all}
    far_after = int(received[:4]) + FAR_YEARS
    far_years: list[int] = []
    if "volume" not in cols:
        raise SystemExit(f"no permitted-volume column found (columns were {header}); pass --map volume=<column>")
    vol = cols["volume"]
    stated = unit_of(vol)
    if stated == "rate":
        raise SystemExit(f"the column {vol!r} is a rate, not an annual volume")
    if unit and stated and unit != stated:
        raise SystemExit(f"the volume column's header ({vol!r}) states {stated} and --unit says {unit}")
    unit_from = "the volume column's header" if stated else "--unit"
    unit = stated or unit
    if unit is None:
        raise SystemExit(f"the volume column's header ({vol!r}) states no unit; pass --unit")
    if unit not in UNIT_TO_AF:
        raise SystemExit(f"--unit {unit}: not one of {sorted(UNIT_TO_AF)}")
    factor = UNIT_TO_AF[unit]
    sheet = sheet or {}
    numbers = sheet.get("row_numbers") or list(range(2, len(rows) + 2))
    formulas = sheet.get("formulas") or {}
    letter = sheet.get("volume_letter")
    labels = [cols[f] for f in ("use", "county", "aquifer", "status", "term_end", "kind") if f in cols]
    naming = dropped + labels

    def names_nothing(r: dict) -> bool:
        return all(_blank(r.get(h)) for h in naming)

    def says_total(r: dict) -> bool:
        """The word "total" is all that names the row: a note that begins with it, beside a holder, is a permit's."""
        said = [r.get(h) for h in naming if not _blank(r.get(h))]
        return bool(said) and all(isinstance(c, str) and _TOTAL_WORD.match(_fold(c)) for c in said)

    def adds(i: int) -> set[int] | None:
        """The sheet rows the volume cell of row i adds, when it is a formula over other rows of its own column."""
        f = formulas.get(numbers[i])
        if not f or not letter:
            return None
        refs = _refs(f.replace("$", ""), letter) - {numbers[i]}          # K$2:K$45 is K2:K45
        return refs if len(refs) >= 2 else None

    some_name = bool(naming) and any(not names_nothing(r) for r in rows)
    read = [_num(r.get(vol)) for r in rows]
    last_vol = max((i for i, v in enumerate(read) if v is not None), default=None)
    above = max((v for v in read[:last_vol] if v is not None), default=None) if last_vol else None
    permit_rows, totals_at, empty = [], [], 0
    for i, r in enumerate(rows):
        v = read[i]
        f = formulas.get(numbers[i])
        if v is not None and (adds(i) is not None or (f and _whole_column(f)) or says_total(r)
                              or (i == last_vol and above is not None and v >= above and some_name and names_nothing(r))):
            totals_at.append(i)
        elif (v is None or v == 0) and all(_blank(r.get(h)) for h in header if h != vol):
            empty += 1                                    # nothing but a computed zero: not a row
        else:
            permit_rows.append(i)
    if len(totals_at) > max(3, len(rows) // 5):
        raise SystemExit(f"{len(totals_at)} of {len(rows)} rows read as the sheet's own totals: the volume column looks like "
                         "running sums, not permits; pass --map volume=<column>")
    # A total whose formula adds the rows above it closes the list. A row below it that carries no label (no use, county,
    # aquifer, status, end date or kind) is the sheet's notes or working, not a permit: Brewster County GCD's workbook
    # converts a figure in gallons to acre-feet there (2026-11-14). It is counted, and read no further.
    closing = [i for i in totals_at if (refs := adds(i)) and max(refs) < numbers[i]]
    below: list[int] = []
    if closing:
        below = [i for i in permit_rows if i > closing[-1] and all(_blank(rows[i].get(h)) for h in labels)]
        gone = set(below)
        permit_rows = [i for i in permit_rows if i not in gone]

    dims = {"by_use": {}, "by_county": {}, "by_aquifer": {}, "by_status": {}, "by_kind": {}, "by_year_the_permit_ends": {}}
    field_of = {"by_use": "use", "by_county": "county", "by_aquifer": "aquifer", "by_status": "status", "by_kind": "kind",
                "by_year_the_permit_ends": "term_end"}
    uses_as_spelled: dict[str, str] = {}
    not_spelled = {f: {"labels": set(), "rows": 0} for f in ("use", "county", "aquifer", "status", "kind")}
    bins = {_bin(lo, hi): 0 for lo, hi in BINS}
    vols: list[float] = []
    by_row: dict[int, float] = {}
    permit_keys: list[dict] = []                          # each permit's group in every split, for the check across them
    permit_rowno: list[int] = []
    permit_used: list[bool] = []
    sheet_rows: set | None = None
    unread = zero = 0
    used_n = used_above = used_both = 0
    used_sum = used_permitted = 0.0

    def key_of(dim: str, r: dict) -> str:
        f = field_of[dim]
        if f not in cols:
            return for_all.get(f) or "unstated"
        raw = r.get(cols[f])
        if f == "term_end":
            y = _year(raw)
            if y.isdigit() and int(y) > far_after:
                far_years.append(int(y))
                return NO_END
            return y
        if f == "use":
            if _blank(raw):
                return "unstated"
            lab = label("use", raw)
            cls = _use_class(str(raw))
            if lab == NOT_SPELLED:
                not_spelled["use"]["labels"].add(_fold(raw))
                not_spelled["use"]["rows"] += 1
            else:
                uses_as_spelled.setdefault(lab, cls)
            return cls
        lab = label(f, raw)
        if lab == NOT_SPELLED:
            not_spelled[f]["labels"].add(_fold(raw))
            not_spelled[f]["rows"] += 1
        return lab

    for i in permit_rows:
        r = rows[i]
        v = read[i]
        af = None
        if v is None or v < 0:
            unread += 1
        elif v == 0:
            zero += 1
        else:
            af = v * factor
            vols.append(af)
            by_row[numbers[i]] = af
            for lo, hi in BINS:
                if lo <= af < hi:
                    bins[_bin(lo, hi)] += 1
                    break
        keys = {dim: key_of(dim, r) for dim in dims}
        for dim, groups in dims.items():
            g = groups.setdefault(keys[dim], {"rows": 0, "permits": 0, "af": 0.0})
            g["rows"] += 1
            if af is not None:
                g["permits"] += 1
                g["af"] += af
        with_used = False
        if "used" in cols:
            u = _num(r.get(cols["used"]))
            if u is not None and u >= 0:
                used_n += 1
                if u > 0:                                 # a zero adds nothing: the floor counts the amounts above it
                    used_above += 1
                    used_sum += u
                    if af is not None:
                        used_both += 1
                        used_permitted += af
                        with_used = True
        if af is not None:
            permit_keys.append(keys)
            permit_rowno.append(numbers[i])
            permit_used.append(with_used)

    n = len(vols)
    vols.sort()
    total = round(sum(vols), 3)
    # the sheet's own total: the last row kept apart, and how many permits it adds
    sheet_total = None
    own_sums = n >= MIN_PERMITS
    if totals_at:
        i = totals_at[-1]
        printed = round((read[i] or 0.0) * factor, 3)
        refs = adds(i)
        if refs is not None:
            k = sum(1 for row in by_row if row in refs)
            how = "the cell's own formula"
            sheet_rows = set(refs)
        elif abs(printed - total) <= max(0.51, 0.0005 * total):
            k, how = n, "the sum of every permit's volume, which it equals"
        else:
            k, how = None, "not told: it is not a formula over rows, and it is not the sum of every permit's volume"
        sheet_total = {"adds": f"{k} of {n} permits with a volume" if k is not None else None, "told_by": how,
                       "other_total_rows_left": len(totals_at) - 1}
        if k is None:
            sheet_total["carried"] = False
            sheet_total["why"] = ("which permits it leaves out cannot be told, so its difference from the sum of every permit "
                                  "could be one permit's volume")
        elif k < MIN_PERMITS:
            sheet_total["carried"] = False
            sheet_total["why"] = "it adds fewer than three permits"
        else:
            sheet_total["carried"] = True
            sheet_total["permitted_af_per_year"] = printed
            if 0 < n - k < MIN_PERMITS:
                own_sums = False                          # the difference would be one or two permits' own
                sheet_total["only_total_carried"] = ("it leaves out one or two permits, so no sum over every permit is carried: "
                                                     "the difference would be theirs")
    stated, apart = {}, {}
    for dim, groups in dims.items():
        if field_of[dim] not in cols and not for_all.get(field_of[dim]):
            stated[dim] = None                            # the sheet has no column for it
            continue
        stated[dim], a = _floor(groups, own_sums)
        if a:
            apart[dim] = a
    mid = vols[n // 2] if vols else None
    totals = {"rows": len(permit_rows), "permits": n,
              "permitted_af_per_year": total if own_sums else None,
              "mean_permit_af": round(total / n, 3) if own_sums else None,
              "median_permit_bin_af": None if mid is None else next((_bin(lo, hi) for lo, hi in BINS if lo <= mid < hi), None),
              "no_share_of_the_largest": "no largest permit's share and no sum over permits picked by size: times the total, or "
                                         "beside a class's own sum, each could give one permit's volume"}
    if not own_sums:
        totals["why_no_sum"] = ("fewer than three permits carry a volume" if n < MIN_PERMITS
                                else "the sheet's own total leaves out one or two permits")
    out = {"meta": {
        "version": VERSION, "district": district, "received": received, "retrieved": received,
        "request_ref": request_ref, "source_file": os.path.basename(source_file), "source_sha256": sha,
        "source_url": source_url, "imported": _dt.date.today().isoformat(),
        "unit_as_received": unit, "unit_from": unit_from, "columns_read": cols, "columns_dropped_by_name": dropped,
        "columns_ignored": [h for h in header if h not in cols.values() and h not in dropped],
        "header_row": sheet.get("header_row", 1), "rows_above_the_header": sheet.get("rows_above_the_header", 0),
        "rows": len(permit_rows), "permits_counted": n, "rows_without_a_readable_volume": unread,
        "rows_with_a_zero_volume": zero, "rows_left_out_as_empty": empty, "total_rows_kept_apart": len(totals_at),
        "rows_below_the_sheet_total": len(below),
        "min_permits_for_a_sum": MIN_PERMITS,
        "labels_not_spelled": {f: {"labels": len(v["labels"]), "rows": v["rows"]} for f, v in not_spelled.items() if v["rows"]},
        "what_is_not_here": "no holder, permit number, well number, address, tract or per-permit volume — dropped at the row; "
                            "no sum over fewer than three permits, no median volume and no largest permit's share, since each "
                            "would be a permit's own figure; no sum that, with the store's others, gives one permit's volume "
                            "back; no label that does not read as a class; and nothing about what was PUMPED beyond a used "
                            "column's own sum, kept apart: a register states what may be produced",
        "is_not": "not a statement that any tract holds a permit, not water available to a parcel, not actual production",
    }, "totals": totals, "sheet_total": sheet_total,
        "by_use": stated["by_use"], "uses_as_spelled_by_the_district": dict(sorted(uses_as_spelled.items())),
        "by_county": stated["by_county"], "by_aquifer": stated["by_aquifer"], "by_status": stated["by_status"],
        "by_kind": stated["by_kind"], "by_year_the_permit_ends": stated["by_year_the_permit_ends"],
        "sums_not_stated_apart": apart, "size_distribution_af": bins}
    if far_years:
        out["meta"]["end_dates_far_off"] = {
            "after_year": far_after, "rows": len(far_years),
            "years_as_written": f"{min(far_years)} to {max(far_years)}" if min(far_years) != max(far_years) else str(far_years[0]),
            "read_as": f"{NO_END}: a date more than {FAR_YEARS} years after the list was received is no schedule of renewals"}
    if sheet.get("sheets"):
        out["meta"]["sheets_read_as_one_list"] = sheet["sheets"]
    for f, v in for_all.items():
        if v:
            out["meta"][f"{f}_for_the_whole_list"] = {
                f: v, "from": f"--{f}-for-all: the office's own word that every row is in it, the list having no {f} column"}
    # a second column of the same volume in another unit: how many rows agree
    other, other_unit = None, ""
    for h in volume_columns(header, taken=tuple(cols.values())):
        u = unit_of(h)
        if u is not None and u in UNIT_TO_AF:
            other, other_unit = h, u
            break
    if other is not None:
        f2 = UNIT_TO_AF[other_unit]
        pairs = [(by_row[numbers[i]], _num(rows[i].get(other))) for i in permit_rows if numbers[i] in by_row]
        both = [(a, b * f2) for a, b in pairs if b is not None]
        out["meta"]["second_volume_column"] = {
            "column": other, "unit": other_unit,
            "agrees_on": f"{sum(1 for a, b in both if abs(a - b) <= max(0.01, 0.002 * a))} of {len(both)} permits with both"}
    if "used" in cols:
        uu = unit_of(cols["used"])
        uu = uu if uu in UNIT_TO_AF else None
        rep = {"column": cols["used"], "rows_with_an_amount": used_n, "rows_with_an_amount_above_zero": used_above,
               "unit": uu or "not stated by the column's header",
               "is": "what the sheet says was used, metered or reported, beside what its permits allow; not every permit "
                     "carries one. Summed over the amounts above zero, and set beside the permitted volume of the permits "
                     "with both: a zero adds nothing to a sum, so the floor counts the rows above it"}
        if used_above < MIN_PERMITS:
            rep["why_no_sum"] = ("fewer than three rows carry an amount above zero: the sum would be one or two permits' "
                                 "own")
        else:
            rep["sum_as_written"] = round(used_sum, 3)
            if uu:
                rep["reported_af"] = round(used_sum * UNIT_TO_AF[uu], 3)
            if own_sums and used_both >= MIN_PERMITS and (n - used_both == 0 or n - used_both >= MIN_PERMITS):
                rep["permits_with_both"] = used_both
                rep["permitted_af_per_year_over_the_same_permits"] = round(used_permitted, 3)
        out["reported"] = rep
    out["meta"]["sums_withheld_across_splits"] = _across_splits(out, dims, permit_keys, permit_rowno, permit_used, sheet_rows)
    return out


# ---------------------------------------------------------------- a district's producer sheets, one workbook a year
AF_GAL = 325851.0
MIN_ROWS = 3                       # a sum over fewer producer rows than this is not carried: it could be one producer's
_UNITS = re.compile(r"gal\.?/1000", re.I)
_LABELS = {"permitted": "operating permit total af", "pumped": "acre ft. pumped ytd", "exported": "acre ft. exported ytd",
           "share": "ytd pumping % of permited total"}


def _xlsx(path: str) -> str:
    """An .xls workbook converted to .xlsx by LibreOffice in a fresh temporary folder (openpyxl reads only .xlsx)."""
    if not path.lower().endswith(".xls"):
        return path
    import shutil
    import subprocess
    import tempfile
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise SystemExit(f"{path}: an .xls workbook needs LibreOffice (soffice) to convert it; or save it as .xlsx first")
    out = tempfile.mkdtemp(prefix="producer_sheet_")
    subprocess.run([soffice, "--headless", "--norestore", "--convert-to", "xlsx", "--outdir", out, os.path.abspath(path)],
                   check=True, capture_output=True, timeout=300, cwd=out)
    conv = os.path.join(out, os.path.splitext(os.path.basename(path))[0] + ".xlsx")
    if not os.path.exists(conv):
        raise SystemExit(f"{path}: LibreOffice did not convert it")
    return conv


def _n(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _refs(formula, col: str) -> set[int]:
    """The rows of column col a formula adds: O6+O9 and O6:O9 alike."""
    f = str(formula or "")
    rows = {int(x) for x in re.findall(rf"(?<![A-Z]){col}(\d+)", f)}
    for a, b in re.findall(rf"(?<![A-Z]){col}(\d+):{col}(\d+)", f):
        rows |= set(range(int(a), int(b) + 1))
    return rows


def producer_year(rows: list[list], formulas: dict | None = None) -> dict:
    """One year's aggregates from a producer sheet's cell values (rows, first row = sheet row 1) and, where the workbook
    keeps them, its formulas ({"O59": "=SUM(O6+O9)", ...}). Layout (Lost Pines GCD's): a title naming the year; a header
    row whose third cell is January; per producer a label row (never read) and a units row: col A the permit total in
    acre-feet a year, col B 'Gal./1000', C-N the months and O the year in thousands of gallons, P the year in acre-feet;
    at the foot the sheet's own totals beside their labels."""
    rows = [list(r) + [None] * max(0, 19 - len(r)) for r in rows]
    title = next((str(c) for r in rows[:4] for c in r if isinstance(c, str) and re.search(r"\b(19|20)\d{2}\b", c)), "")
    named = re.search(r"\b((?:19|20)\d{2})\b", title)
    year = int(named.group(1)) if named else None
    hdr = next((i for i, r in enumerate(rows) if isinstance(r[2], str) and r[2].strip().lower() == "january"), None)
    if hdr is None or year is None:
        raise SystemExit("not a producer sheet: no title naming the year, or no header row with the months")
    units = [i for i, r in enumerate(rows) if i > hdr and isinstance(r[1], str) and _UNITS.fullmatch(r[1].strip())]
    if not units:
        raise SystemExit("not a producer sheet: no producer row with its 'Gal./1000' unit")
    printed, where = {}, {}
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            lab = re.sub(r"\s+", " ", c.strip().lower()) if isinstance(c, str) else ""
            for k, want in _LABELS.items():
                if lab != want or k in printed:
                    continue
                if k == "permitted":
                    v, at = (_n(rows[i + 1][j]), (i + 1, j)) if i + 1 < len(rows) else (None, None)
                elif k == "share":
                    v, at = (_n(r[j - 1]), (i, j - 1)) if j else (None, None)
                else:
                    at = next(((i, x) for x in range(j + 1, len(r)) if _n(r[x]) is not None), None)
                    v = _n(r[at[1]]) if at else None
                if v is not None:
                    printed[k], where[k] = v, at
    ok = {"months_sum_to_year": 0, "year_converts_to_acre_feet": 0, "share_of_permit_matches": 0}
    permits, af_all, months = [], 0.0, [0.0] * 12
    for i in units:
        r = rows[i]
        permit, ytd, af = _n(r[0]), _n(r[14]), _n(r[15])
        ms = [_n(x) or 0.0 for x in r[2:14]]
        months = [a + b for a, b in zip(months, ms)]
        ok["months_sum_to_year"] += ytd is not None and abs(sum(ms) - ytd) <= max(1.0, 0.001 * abs(ytd))
        ok["year_converts_to_acre_feet"] += ytd is not None and af is not None and abs(ytd * 1000 / AF_GAL - af) <= max(0.05, 0.002 * abs(af))
        pct = _n(r[17])
        ok["share_of_permit_matches"] += bool(permit and af is not None and pct is not None and abs(af / permit - pct) <= 0.002)
        if permit:
            permits.append(permit)
        af_all += af or 0.0
    bins = {f"{lo}-{'' if hi == float('inf') else hi}": 0 for lo, hi in BINS}
    for v in permits:
        for lo, hi in BINS:
            if lo <= v < hi:
                bins[f"{lo}-{'' if hi == float('inf') else hi}"] += 1
                break
    y = {"year": year, "title": re.sub(r"\s+", " ", title).strip(), "producer_rows": len(units),
         "producer_rows_with_a_permit_total": len(permits), "months_with_production": sum(1 for m in months if m > 0),
         "printed": {"permitted_af_per_year": printed.get("permitted"), "pumped_af": printed.get("pumped"),
                     "exported_af": printed.get("exported"), "pumped_share_of_permitted": printed.get("share")},
         "from_every_producer_row": {"permitted_af_per_year": round(sum(permits), 3)},
         "checks": {k: f"{v} of {len(units)}" for k, v in ok.items()},
         "size_distribution_of_permit_totals_af": bins}
    if len(units) >= MIN_ROWS:
        y["from_every_producer_row"]["pumped_af"] = round(af_all, 3)
    f = formulas or {}
    pc = where.get("pumped")
    src = re.search(r"O(\d+)", str(f.get(f"O{pc[0] + 1}") or "")) if pc and pc[1] == 14 else None
    summed = _refs(f.get(f"O{src.group(1)}"), "O") if src else set()
    if summed:
        left = [i for i in units if i + 1 not in summed]
        y["printed_pumped_total_adds"] = f"{len(units) - len(left)} of {len(units)} producer rows"
        y["producer_rows_left_out_of_printed_pumped_total"] = len(left)
        if len(units) - len(left) < MIN_ROWS or 0 < len(left) < MIN_ROWS:
            y["from_every_producer_row"].pop("pumped_af", None)     # the difference would be fewer than three producers' sum
        pt = where.get("permitted")
        psum = _refs(f.get(f"A{pt[0] + 1}"), "A") if pt else set()
        if psum:
            y["printed_permit_total_adds"] = f"{sum(1 for i in units if i + 1 in psum and _n(rows[i][0]))} of {len(permits)} permit totals"
    else:
        y["printed_pumped_total_adds"] = "not checked: the workbook keeps no formula for it"
    return y


def read_producer_sheet(path: str) -> dict:
    """One workbook's year (producer_year), read twice: its cached values and its formulas."""
    import openpyxl
    p = _xlsx(path)
    vals = [list(r) for r in openpyxl.load_workbook(p, read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True)]
    fws = openpyxl.load_workbook(p, data_only=False).worksheets[0]
    forms = {c.coordinate: c.value for r in fws.iter_rows() for c in r if isinstance(c.value, str) and c.value.startswith("=")}
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    return {**producer_year(vals, forms), "source_file": os.path.basename(path), "source_sha256": sha}


def build_producer_sheets(district: str, years: list[dict], received: str, request_ref: str | None) -> dict:
    return {"meta": {
        "version": "district-producer-sheets-1", "district": district, "received": received, "retrieved": received,
        "request_ref": request_ref,
        "imported": _dt.date.today().isoformat(), "years": sorted(y["year"] for y in years),
        "layout": "one workbook a year: per producer its permit total (acre-feet a year) beside its monthly production "
                  "(thousands of gallons) and the year in acre-feet, and the sheet's own totals at the foot",
        "units": "acre-feet; the sheets' months are thousands of gallons, converted at 325,851 gallons an acre-foot as the "
                 "sheets themselves convert",
        "kept_apart": ["the sheet's printed totals vs the same sums over every producer row (they differ where the printed "
                       "pumped total leaves rows out; printed_pumped_total_adds says how many it adds)",
                       "permitted (what the permits allow) vs pumped (what the producers reported) vs exported (the part "
                       "the sheet counts as moved out of the District)"],
        "what_is_not_here": "no holder, permit number, well or per-producer figure — no label is read, and a sum over fewer "
                            "than three producer rows is not carried; exempt wells' use is not on the sheets",
        "is_not": "not any parcel's share, not water available to a buyer, not sustainable yield; a permitted volume is not a "
                  "pumped one, and pumping under the permitted total is a fact about permits and reports, not unused water",
    }, "years": {str(y["year"]): y for y in sorted(years, key=lambda y: y["year"])}}

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="a district's permit register, imported as aggregates only")
    ap.add_argument("--district", required=True)
    ap.add_argument("--file", help="a permit register (CSV or XLSX)")
    ap.add_argument("--producer-sheets", nargs="+", metavar="FILE",
                    help="instead of --file: a district's producer sheets, one workbook a year (.xls or .xlsx)")
    ap.add_argument("--sheet", action="append",
                    help="the sheet to read; more than once for a list kept in several sheets under the same columns")
    ap.add_argument("--header-row", type=int,
                    help="the header's row on the sheet, where it is not the first row with a permitted-volume column")
    ap.add_argument("--received", required=True, help="YYYY-MM-DD the list was received or downloaded")
    ap.add_argument("--request-ref")
    ap.add_argument("--source-url")
    ap.add_argument("--unit", choices=sorted(UNIT_TO_AF), help="the volume's unit, where the column's header states none")
    ap.add_argument("--map", help="field=Column,field=Column for use, volume, county, aquifer, status, term_end, used, kind")
    ap.add_argument("--county-for-all", help="the one county the office's own words put every row in, where the list has no "
                                             "county column")
    ap.add_argument("--aquifer-for-all", help="the one aquifer the office's own words put every row in, where the list has "
                                              "no aquifer column")
    ap.add_argument("--show-unspelled", action="store_true",
                    help="print, on the terminal only, the labels the store does not keep as spelled")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.received):
        raise SystemExit("--received must be YYYY-MM-DD")
    if a.producer_sheets:
        ys = [read_producer_sheet(f) for f in a.producer_sheets]
        if len({y["year"] for y in ys}) != len(ys):
            raise SystemExit("two workbooks name the same year")
        d = build_producer_sheets(a.district, ys, a.received, a.request_ref)
        out = a.out or os.path.join(OUT_DIR, _slug(a.district) + ".json")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1)
        for y in d["years"].values():
            pr = y["printed"]
            print(f"{y['year']}: {y['producer_rows']} producer rows; printed: permits {pr['permitted_af_per_year']:,.0f} af/yr, "
                  f"pumped {pr['pumped_af']:,.1f} af, exported {pr['exported_af']:,.1f} af; the printed pumped total adds "
                  f"{y['printed_pumped_total_adds']}")
        print(f"wrote {out}")
        return 0
    if not a.file:
        raise SystemExit("--file or --producer-sheets is needed")
    explicit = dict(kv.split("=", 1) for kv in a.map.split(",")) if a.map else {}
    sheets: list = a.sheet or [None]
    if len(sheets) > 1 and (a.header_row is not None or not a.file.lower().endswith((".xlsx", ".xlsm"))):
        raise SystemExit("--sheet more than once is for a workbook, each sheet read from the header row found in it")
    if len(sheets) == 1:
        t = read_table(a.file, sheets[0], a.header_row, explicit)
    else:
        t = read_tables(a.file, [str(sh) for sh in sheets], explicit)
    with open(a.file, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    d = build(a.district, t["header"], t["rows"], a.received, a.request_ref, a.file, sha, a.unit, explicit, a.source_url,
              sheet=t, county_for_all=a.county_for_all, aquifer_for_all=a.aquifer_for_all)
    out = a.out or os.path.join(OUT_DIR, _slug(a.district) + ".json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    m, tt, st = d["meta"], d["totals"], d["sheet_total"]
    total = f"no sum ({tt.get('why_no_sum')})" if tt["permitted_af_per_year"] is None else f"{tt['permitted_af_per_year']:,.0f} af/yr"
    print(f"{a.district}: {tt['rows']:,} rows, {tt['permits']:,} permits with a volume, {total}; header at row "
          f"{m['header_row']}, unit {m['unit_as_received']} from {m['unit_from']}; dropped by name: {m['columns_dropped_by_name']}")
    if st:
        said = f"{st['permitted_af_per_year']:,.0f} af/yr" if st["carried"] else f"not carried ({st['why']})"
        print(f"  the sheet's own total: {said}; adds {st['adds']}, told by {st['told_by']}")
    for f, v in m["labels_not_spelled"].items():
        print(f"  {f}: {v['labels']} label(s) on {v['rows']} row(s) not kept as spelled")
    if m.get("end_dates_far_off"):
        fo = m["end_dates_far_off"]
        print(f"  end dates after {fo['after_year']}: {fo['rows']} row(s), {fo['years_as_written']} as written, read as {NO_END!r}")
    rp = d.get("reported")
    if rp:
        said = f"sum {rp['sum_as_written']:,.3f} as written" if "sum_as_written" in rp else f"no sum ({rp['why_no_sum']})"
        print(f"  used column {rp['column']!r}: {rp['rows_with_an_amount']:,} rows with an amount, "
              f"{rp['rows_with_an_amount_above_zero']:,} above zero; {said}")
    if a.show_unspelled:
        cols = m["columns_read"]
        for f in ("use", "county", "aquifer", "status", "kind"):
            if f in cols:
                seen = sorted({_fold(r.get(cols[f])) for r in t["rows"] if label(f, r.get(cols[f])) == NOT_SPELLED})
                if seen:
                    print(f"  {f}, on the terminal only: {seen}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
