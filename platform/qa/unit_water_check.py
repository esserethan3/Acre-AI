#!/usr/bin/env python3
"""Re-read the unit_water golden rows from USGS's two water and proppant fact sheets and its assessment units' own
shapefiles, as held, apart from build_usgs_water_proppant.py, the units' overlays and unitwater.py.

    python3 platform/qa/unit_water_check.py GOLDEN.json OUT.json [RAW_DIR]     # RAW_DIR: data/water/raw
    python3 platform/qa/unit_water_check.py --self-test

WHAT IT READS. The two fact sheets the builder downloaded (usgs_wp/fs20203037.pdf, the Eagle Ford Group's, version 1.1
of March 2022; usgs_wp/fs20253053.pdf, the Haynesville Formation's of January 2026), each held to the sha256 and size of
the store's record of its download, and USGS's own release shapefiles of the units (usgs_au/EagleFordAUs and
usgs_au/Haynesville_AUs), the .shp and .dbf of each held to the size and sha256 its overlay's meta records. The builder
reads the Eagle Ford sheet as laid-out text and the Haynesville figures from the data release's tables, and the line
finds a unit by the overlays the unit builders wrote, with shapely. This reader reads each sheet as words with their
boxes (pdftotext -bbox) and places every figure by its own table's column headings: in table 2 the four fractiles (F95,
F50, F5 and the mean) of each quantity for each unit, the units' means in each of the sheet's sections adding to the
section's printed total within rounding; in table 1 the inputs per well and each unit's produced water ratio; in table
3 the wells drilled in each year, adding to the totals row where the table prints one; in table 5 the water produced
with oil and gas and the surface water and groundwater withdrawn in each unit's map area, with the years its headings or
its note give. A table row is a label left of the columns and nothing right of it but figures, each nearest one column
and no two in one, so the text around a table is never read as a row. The sheet's title gives the year of its water and
proppant assessment, the one reference titled for an assessment of undiscovered oil and gas in the title's formation the
year of the petroleum assessment, and the series line on the first page the fact sheet's number. The units assessed are
the ones each table 2 names; each is matched by its name to one record of the release shapefiles, which this module
reads itself (polygon and polygon-Z records, X and Y alone), and a point is in a unit where even-odd ray casting over
every ring of the record, holes included, says so. A unit's share of its area in Texas is its rings' even-odd region
against the union of the Census county outlines, by area in the conterminous Albers equal-area projection (EPSG:5070),
where the builder measures on the GRS80 ellipsoid. Anything missing, doubled or out of place fails the reader: nothing
is guessed.

WRITES each golden parcel's phrases as the row phrases them: the unit, its assessment years and fact sheet (and, under
99.5%, the share of its area in Texas), the mean water for hydraulic fracturing in gallons and acre-feet with the F95
and F5, the water for drilling and cement, the proppant and the formation water, the inputs per well, the water
withdrawn and produced in the unit's map area, and the wells drilled in the last year counted; the row's own framing
words are not phrases it writes. A parcel inside no unit assessed for water and proppant is silent. No request is made:
everything is read as held.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from decimal import ROUND_HALF_UP, Decimal
from typing import Callable, NamedTuple, Sequence

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa                                                    # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw")
STORE = os.path.join(ROOT, "data", "water", "usgs_water_proppant.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
SHEETS = ("fs20203037.pdf", "fs20253053.pdf")
RELEASES = {"EagleFordAUs": "eagleford_aus.meta.json", "Haynesville_AUs": "haynesville_aus.meta.json"}
GAL_PER_ACRE_FOOT = Decimal(43_560 * 1728) / Decimal(231)    # an acre-foot's cubic feet, 1,728 cubic inches, 231 to
#                                                               the gallon
QUANTITIES = {                                                 # table 2's quantities, as a section heading or row reads
    "water_drilling": r"water for drilling(?: and cement)? \(mgal\)",
    "water_frac": r"water for hydraulic fracturing \(mgal\)",
    "proppant": r"proppant for hydraulic fracturing \((?:10 3|1,000) tons\)",
    "formation_water": r"produced formation water \(mgal\)",
    "flowback": r"flowback water \(mgal\)",
}
INPUTS = {                                                     # table 1's rows this reader reads, as each label reads
    "drill_per_well": r"(?:average )?water per well,? for drilling and cement \(mgal\)",
    "frac_per_well": r"water per well,? for hydraulic fracturing treatment \(mgal\)",
    "frac_per_treatment": r"average water per treatment for hydraulic fracturing \(mgal\)",
    "treatments_per_well": r"average number of hydraulic fracturing treatments per well",
    "proppant_ratio": r"(?:average )?proppant-to-water ratio,? for hydraulic fracturing \(lb/gal\)",
    "gas_ratio": r"average produced water-to-gas ratio \(gal/mcf\)",
    "unsuccessful": r"unsuccessful wells that are drilled and completed \(%\)",
}
RATIO_HEADING = "(bbl water per bbl oil; gal water per mcf gas)"
BUDGET = ("produced", "Surface", "Groundwater", "Agriculture", "Industrial", "Municipal", "Thermo")


class Word(NamedTuple):
    x0: float
    y0: float
    x1: float
    y1: float
    t: str


def _xc(w: Word) -> float:
    return (w.x0 + w.x1) / 2


_WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
_PAGE = re.compile(r"<page [^>]*>(.*?)</page>", re.S)
_FIG = re.compile(r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?")


def _is_fig(t: str) -> bool:
    return _FIG.fullmatch(t) is not None


def _dec(t: str) -> Decimal:
    return Decimal(t.replace(",", ""))


def _norm(name: str) -> str:
    """A unit's name compared across tables and the shapefiles: one space, none around a hyphen, no AU or AU result."""
    s = re.sub(r"\s*-\s*", "-", " ".join(name.split())).lower()
    return re.sub(r" au(?: result)?$", "", s)


def pages_words(pdf: str) -> list[list[Word]]:
    """Each page's words with their boxes, as pdftotext -bbox gives them."""
    out = subprocess.run(["pdftotext", "-bbox", pdf, "-"], capture_output=True, text=True, check=True).stdout
    return [[Word(float(a), float(b), float(c), float(d), html.unescape(t)) for a, b, c, d, t in _WORD.findall(pg)]
            for pg in _PAGE.findall(out)]


def pages_text(pdf: str) -> list[str]:
    """Each page's text in reading order, its whitespace one space."""
    out = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, check=True).stdout
    return [" ".join(p.split()) for p in out.split("\f")]


def lines(ws: Sequence[Word], tol: float = 2.5) -> list[list[Word]]:
    """Words grouped into lines by their tops, each line left to right."""
    out: list[list[Word]] = []
    for w in sorted(ws, key=lambda w: (w.y0, w.x0)):
        if out and abs(out[-1][0].y0 - w.y0) <= tol:
            out[-1].append(w)
        else:
            out.append([w])
    return [sorted(ln, key=lambda w: w.x0) for ln in out]


def _text(ln: Sequence[Word]) -> str:
    return " ".join(w.t for w in ln)


def table(pages: Sequence[Sequence[Word]], n: int) -> list[list[Word]]:
    """Table n's lines, from its heading ("Table n.") to the next table's heading or its page's end."""
    found = []
    for ws in pages:
        lns = lines(ws)
        for i, ln in enumerate(lns):
            if len(ln) > 1 and ln[0].t == "Table" and ln[1].t == f"{n}.":
                j = next((k for k in range(i + 1, len(lns)) if len(lns[k]) > 1 and lns[k][0].t == "Table"
                          and re.fullmatch(r"\d+\.", lns[k][1].t)), len(lns))
                found.append(lns[i:j])
    if len(found) != 1:
        raise ValueError(f"table {n}: {len(found)} headings, not one")
    return found[0]


def _heads(ln: Sequence[Word], names: Sequence[str]) -> list[Word] | None:
    """The words of a heading line that are the columns named, left to right, or None."""
    got = []
    for name in names:
        m = [w for w in ln if w.t == name]
        if len(m) != 1:
            return None
        got.append(m[0])
    return got if all(a.x0 < b.x0 for a, b in zip(got, got[1:])) else None


def _row(ln: Sequence[Word], cols: Sequence[Word], left: float, right: float | None = None,
         reach: float = 30.0) -> tuple[list[Word], dict[int, str]] | None:
    """A table line against its columns: its label (the words ending left of `left`) and its figures, each in the column
    whose centre is nearest; figures starting right of `right` are left out. None where a word right of the label is not
    a figure, a figure is farther than `reach` from every column, two share a column, or there is none."""
    label = [w for w in ln if w.x1 <= left]
    rest = [w for w in ln if w.x1 > left]
    if not rest or not all(_is_fig(w.t) for w in rest):
        return None
    figs: dict[int, str] = {}
    for w in rest:
        if right is not None and w.x0 > right:
            continue
        d, i = min((abs(_xc(w) - _xc(c)), i) for i, c in enumerate(cols))
        if d > reach or i in figs:
            return None
        figs[i] = w.t
    return (label, figs) if figs else None


def _header(lns: Sequence[Sequence[Word]], names: Sequence[str], what: str) -> tuple[int, list[Word]]:
    for i, ln in enumerate(lns):
        h = _heads(ln, names)
        if h is not None:
            return i, h
    raise ValueError(f"{what}: no heading line naming {' '.join(names)}")


def table2(lns: Sequence[Sequence[Word]]) -> dict[str, dict]:
    """{unit: {"name", "kind", quantity: [F95, F50, F5, mean]}} from table 2: a section heading per quantity over a row
    per unit (the Eagle Ford sheet), or a row per quantity under the one unit its "AU result" heading names."""
    hi, cols = _header(lns, ("F95", "F50", "F5", "Mean"), "table 2")
    kind_col = next((w for w in lns[hi] if w.t == "type"), None)
    single = None
    for ln in lns[:hi]:
        t = _text(ln)
        if " AU result" in t:
            single = t[:t.index(" AU result")]
    units: dict[str, dict] = {}
    totals: dict[str, Decimal] = {}
    section = None
    for ln in lns[hi + 1:]:
        t = _text(ln).lower()
        q = next((k for k, p in QUANTITIES.items() if re.fullmatch(p, t)), None)
        if q is not None:
            section = q
            continue
        r = _row(ln, cols, cols[0].x0 - 15)
        if r is None:
            continue
        label, figs = r
        name = _text(label)
        if name.lower().startswith("estimated total"):
            if section is None or set(figs) != {3} or section in totals:
                raise ValueError(f"table 2: a total out of place ({name!r} {figs})")
            totals[section] = _dec(figs[3])
            continue
        if len(figs) != 4:
            continue
        q = next((k for k, p in QUANTITIES.items() if re.fullmatch(p, name.lower())), None)
        kind = None
        if q is not None:
            if single is None:
                raise ValueError(f"table 2: a quantity's row ({name!r}) with no unit named")
            name = single
        else:
            q = section
            if q is None:
                raise ValueError(f"table 2: a unit's row ({name!r}) under no quantity")
            if (kind_col is not None and label and label[-1].t in ("Oil", "Gas")
                    and abs(label[-1].x0 - kind_col.x0) < 20):
                kind = label[-1].t.lower()
                name = _text(label[:-1])
        u = units.setdefault(_norm(name), {"name": " ".join(name.split()), "kind": kind})
        if q in u:
            raise ValueError(f"table 2: {name}'s {q} twice")
        u[q] = [_dec(figs[i]) for i in range(4)]
    need = ("water_drilling", "water_frac", "proppant", "formation_water")
    if not units or any(q not in u for u in units.values() for q in need):
        raise ValueError(f"table 2: not every unit has every quantity ({sorted(units)})")
    for q, total in totals.items():
        s = sum(u[q][3] for u in units.values())
        if abs(s - total) > Decimal(len(units)) / 2:
            raise ValueError(f"table 2: the units' {q} means add to {s}, the table's total is {total}")
    return units


def table1(lns: Sequence[Sequence[Word]], units: dict[str, dict]) -> dict[str, dict]:
    """{unit: {input: [min, mode, max, mean], "ratio_unit"}} from table 1: the inputs common to the sheet's units, and
    each unit's produced water ratio (its own row, or the one unit's water-to-gas ratio)."""
    hi, heads = _header(lns, ("Minimum", "Mode", "Maximum", "Calculated", "mean"), "table 1")
    cols = heads[:3] + [Word(heads[3].x0, heads[3].y0, heads[4].x1, heads[4].y1, "Calculated mean")]
    common: dict[str, list[Decimal]] = {}
    ratios: dict[str, list[Decimal]] = {}
    per_unit_heading = any(RATIO_HEADING in _text(ln) for ln in lns)
    for ln in lns[hi + 1:]:
        r = _row(ln, cols, cols[0].x0 - 15)
        if r is None or len(r[1]) != 4:
            continue
        label, figs = _text(r[0]), r[1]
        vals = [_dec(figs[i]) for i in range(4)]
        k = next((k for k, p in INPUTS.items() if re.fullmatch(p, label.lower())), None)
        if k is not None:
            if k in common:
                raise ValueError(f"table 1: {label!r} twice")
            common[k] = vals
        elif label.endswith(" AU") and per_unit_heading and _norm(label) in units:
            if _norm(label) in ratios:
                raise ValueError(f"table 1: {label!r} twice")
            ratios[_norm(label)] = vals
        else:
            raise ValueError(f"table 1: a row this reader does not know ({label!r})")
    out: dict[str, dict] = {}
    for key, u in units.items():
        d: dict = {k: v for k, v in common.items() if k != "gas_ratio"}
        if key in ratios:
            if u.get("kind") not in ("oil", "gas"):
                raise ValueError(f"table 1: {u['name']}'s ratio with no kind of unit to read it by")
            d["ratio"], d["ratio_unit"] = ratios[key], ("bbl/bbl" if u["kind"] == "oil" else "gal/mcf")
        elif "gas_ratio" in common and len(units) == 1:
            d["ratio"], d["ratio_unit"] = common["gas_ratio"], "gal/mcf"
        else:
            raise ValueError(f"table 1: no produced water ratio for {u['name']}")
        frac = "frac_per_well" in d or {"frac_per_treatment", "treatments_per_well"} <= set(d)
        if "proppant_ratio" not in d or not frac:
            raise ValueError(f"table 1: {u['name']}'s water and proppant inputs not all read")
        out[key] = d
    return out


def _named(lns: Sequence[Sequence[Word]], i: int, left: float, rows: set[int]) -> str:
    """A row's name: its words left of `left` and those of the lines within 5 points of it that hold no figures."""
    near = [j for j in range(len(lns)) if j == i or (j not in rows and abs(lns[j][0].y0 - lns[i][0].y0) <= 5)]
    return " ".join(w.t for j in near for w in lns[j] if w.x1 <= left)


def table3(lns: Sequence[Sequence[Word]], units: dict[str, dict]) -> dict[str, dict[str, int]]:
    """{unit: {year: wells drilled}} from table 3, by its year columns; a row with no name is the one unit's."""
    hits = [(i, ys) for i, ln in enumerate(lns)
            if len(ys := [w for w in ln if re.fullmatch(r"(?:19|20)\d\d", w.t)]) >= 3]
    if not hits:
        raise ValueError("table 3: no line of years")
    hi, years = hits[0]
    if [int(w.t) for w in years] != list(range(int(years[0].t), int(years[0].t) + len(years))):
        raise ValueError(f"table 3: the years are not one after another ({[w.t for w in years]})")
    kind_x = next((w.x0 for ln in lns[:hi + 1] for w in ln if w.t == "type"), None)
    left, right = years[0].x0 - 15, years[-1].x1 + 15
    out: dict[str, dict[str, int]] = {}
    total = None
    for ln in lns[hi + 1:]:
        if len(ln) > 1 and _is_fig(ln[0].t) and ln[1].t == "From":
            break
        r = _row(ln, years, left, right)
        if r is None:
            continue
        label, figs = r
        if len(figs) != len(years):
            raise ValueError(f"table 3: a row without every year ({_text(ln)!r})")
        counts = {years[i].t: int(_dec(v)) for i, v in figs.items()}
        if kind_x is not None and label and label[-1].t in ("Oil", "Gas") and abs(label[-1].x0 - kind_x) < 20:
            label = label[:-1]
        name = _text(label)
        if name == "Total":
            total = counts
            continue
        key = _norm(name) if name else (next(iter(units)) if len(units) == 1 else None)
        if key not in units or key in out:
            raise ValueError(f"table 3: a row for no unit, or one twice ({name!r})")
        out[key] = counts
    if set(out) != set(units):
        raise ValueError(f"table 3: rows for {sorted(out)}, not the units {sorted(units)}")
    if total is not None:
        for y, n in total.items():
            if sum(c[y] for c in out.values()) != n:
                raise ValueError(f"table 3: the units' wells in {y} do not add to the table's total, {n}")
    return out


def table5(lns: Sequence[Sequence[Word]], units: dict[str, dict]) -> dict[str, dict]:
    """{unit: {"produced", "surface", "groundwater", "produced_years", "withdrawal_year"}} from table 5: each figure in
    the column whose heading is nearest, a unit's name around its figures' line, the years from the headings or the
    note."""
    note_end = next((i for i, ln in enumerate(lns) if _text(ln).endswith("]")), None)
    if note_end is None:
        raise ValueError("table 5: no bracketed note")
    rows: dict[int, dict[int, str]] = {}
    first = None
    cols: list[Word] = []
    for i in range(note_end + 1, len(lns)):
        ln = lns[i]
        if len(ln) > 1 and _is_fig(ln[0].t) and ln[1].t == "From":
            break
        if first is None:
            region = [w for j in range(note_end + 1, i + 1) for w in lns[j]]
            found = [[w for w in region if (w.t.startswith(b) if b == "Thermo" else w.t == b)] for b in BUDGET]
            if all(len(f) == 1 for f in found):
                cols = [f[0] for f in found]
        if not cols:
            continue
        r = _row(ln, cols, cols[0].x0 - 20, reach=40)
        if r is None or len(r[1]) < 3:
            continue
        if len(r[1]) != len(BUDGET):
            raise ValueError(f"table 5: a row without every column ({_text(ln)!r})")
        first = i if first is None else first
        rows[i] = r[1]
    if first is None:
        raise ValueError("table 5: no row of figures under its seven headings")
    head = " ".join(_text(ln) for ln in lns[:first])
    toks = [w.t for j in range(note_end + 1, first) for w in lns[j]]
    spans = {m.groups() for t in toks if (m := re.fullmatch(r"\(?(\d{4})[–-](\d{4}),?\)?", t))}
    spans |= set(re.findall(r"from (\d{4}) to (\d{4})", head))
    wyears = {m.group(1) for t in toks if (m := re.fullmatch(r"(\d{4})\)", t))}
    wyears |= set(re.findall(r"are (\d{4}) annual totals", head))
    if len(spans) != 1 or len(wyears) != 1:
        raise ValueError(f"table 5: the years of its columns not one each ({spans}, {wyears})")
    (y0, y1), = spans
    out: dict[str, dict] = {}
    for i, figs in rows.items():
        name = _named(lns, i, cols[0].x0 - 20, set(rows))
        key = _norm(name) if name else (next(iter(units)) if len(units) == 1 else None)
        if key not in units or key in out:
            raise ValueError(f"table 5: a row for no unit, or one twice ({name!r})")
        out[key] = {"produced": _dec(figs[0]), "surface": _dec(figs[1]), "groundwater": _dec(figs[2]),
                    "produced_years": f"{y0}-{y1}", "withdrawal_year": next(iter(wyears))}
    if set(out) != set(units):
        raise ValueError(f"table 5: rows for {sorted(out)}, not the units {sorted(units)}")
    return out


def front(texts: Sequence[str]) -> dict[str, str]:
    """The sheet's number, the year of its water and proppant assessment (its title) and of the petroleum assessment it
    builds on (the one reference titled for an assessment of undiscovered oil and gas in the title's formation)."""
    first = texts[0]
    sheets = re.findall(r"Fact Sheet (\d{4})[–-](\d{4})", first)
    title = re.search(r"Assessment of Water and Proppant Quantities .*?from the (.+?(?:Group|Formation))\b"
                      r".*?, (\d{4})\b", first)
    if len(set(sheets)) != 1 or title is None:
        raise ValueError(f"the first page: its series line or title not read ({sheets}, {bool(title)})")
    refs = re.findall(r"Assessment of undiscovered oil and gas resources (?:in|of) the "
                      r"((?:(?!Assessment of ).){1,300}?), (\d{4}): U\.S\. Geological Survey Fact Sheet",
                      " ".join(texts))
    years = {y for subject, y in refs if title.group(1) in subject}
    if len(years) != 1:
        raise ValueError(f"the references: {len(years)} petroleum assessments of the {title.group(1)}, not one")
    a, b = sheets[0]
    return {"series": f"Fact Sheet {a}-{b}", "water_year": title.group(2), "petroleum_year": next(iter(years))}


def read_sheet(pages: Sequence[Sequence[Word]], texts: Sequence[str]) -> dict[str, dict]:
    """{unit: everything the row says of it} from one fact sheet's words and text."""
    units = table2(table(pages, 2))
    inputs, wells = table1(table(pages, 1), units), table3(table(pages, 3), units)
    budget = table5(table(pages, 5), units)
    f = front(texts)
    for key, u in units.items():
        u.update(f, inputs=inputs[key], wells=wells[key], budget=budget[key])
    return units


# ---------------------------------------------------------------- the units' outlines, read from the release shapefiles

def dbf(path: str) -> list[dict[str, str] | None]:
    """A dBase table's records (None for one marked deleted), each field's text stripped."""
    with open(path, "rb") as fh:
        b = fh.read()
    n, hlen, rlen = struct.unpack("<IHH", b[4:12])
    fields, off = [], 32
    while b[off] != 0x0D:
        fields.append((b[off:off + 11].split(b"\0")[0].decode("ascii"), b[off + 16]))
        off += 32
    out: list[dict[str, str] | None] = []
    for i in range(n):
        r = b[hlen + i * rlen:hlen + (i + 1) * rlen]
        if r[:1] == b"*":
            out.append(None)
            continue
        pos, vals = 1, {}
        for name, width in fields:
            vals[name] = r[pos:pos + width].decode("latin-1").strip()
            pos += width
        out.append(vals)
    return out


def shp(path: str) -> list[list[list[tuple[float, float]]]]:
    """A polygon or polygon-Z shapefile's records, each a list of rings of (x, y); a null record has none."""
    with open(path, "rb") as fh:
        b = fh.read()
    if struct.unpack(">i", b[:4])[0] != 9994 or struct.unpack("<i", b[32:36])[0] not in (5, 15):
        raise ValueError(f"{os.path.basename(path)}: not a polygon shapefile")
    out, pos = [], 100
    while pos < len(b):
        clen = struct.unpack(">i", b[pos + 4:pos + 8])[0] * 2
        body = b[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        kind = struct.unpack("<i", body[:4])[0]
        if kind == 0:
            out.append([])
            continue
        if kind not in (5, 15):
            raise ValueError(f"{os.path.basename(path)}: a record of shape type {kind}")
        nparts, npts = struct.unpack("<ii", body[36:44])
        parts = list(struct.unpack(f"<{nparts}i", body[44:44 + 4 * nparts])) + [npts]
        xy = struct.unpack(f"<{2 * npts}d", body[44 + 4 * nparts:44 + 4 * nparts + 16 * npts])
        pts = list(zip(xy[0::2], xy[1::2]))
        out.append([pts[parts[k]:parts[k + 1]] for k in range(nparts)])
    return out


def release(base: str) -> dict[str, tuple[str, str, list[list[tuple[float, float]]]]]:
    """{normalised name: (code, name, rings)} for each record of a release shapefile."""
    recs, rows = shp(base + ".shp"), dbf(base + ".dbf")
    if len(recs) != len(rows):
        raise ValueError(f"{os.path.basename(base)}: {len(recs)} shapes, {len(rows)} records")
    out: dict[str, tuple[str, str, list[list[tuple[float, float]]]]] = {}
    for rings, row in zip(recs, rows):
        if row is None:
            continue
        name = " ".join(row["ASSESSNAME"].split())
        if _norm(name) in out:
            raise ValueError(f"{os.path.basename(base)}: {name} twice")
        out[_norm(name)] = (row["ASSESSCODE"], name, rings)
    return out


def inside(x: float, y: float, rings: Sequence[Sequence[tuple[float, float]]]) -> bool:
    """Even-odd ray casting over every ring, holes included."""
    c = False
    for ring in rings:
        j = len(ring) - 1
        for i in range(len(ring)):
            (xi, yi), (xj, yj) = ring[i], ring[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                c = not c
            j = i
    return c


def texas_share(rings: Sequence[Sequence[tuple[float, float]]], counties: str | None = None) -> Decimal:
    """The share of the rings' even-odd region inside the union of the Census county outlines, by area in EPSG:5070."""
    counties = counties or COUNTIES
    from pyproj import Transformer
    from shapely.geometry import Polygon, shape
    from shapely.ops import transform, unary_union
    region = None
    for ring in rings:
        p = Polygon(ring).buffer(0)
        region = p if region is None else region.symmetric_difference(p)
    if region is None or region.is_empty:
        raise ValueError("a unit with no area")
    with open(counties, encoding="utf-8") as fh:
        tx = unary_union([shape(f["geometry"]) for f in json.load(fh)["features"]]).buffer(0)
    to = Transformer.from_crs("EPSG:4269", "EPSG:5070", always_xy=True).transform
    return Decimal(transform(to, region.intersection(tx)).area) / Decimal(transform(to, region).area)


def assessed(sheets: Sequence[dict[str, dict]], outlines: Sequence[dict]) -> list[dict]:
    """Each sheet's units, each with the code and rings of the one shapefile record its name matches."""
    out = []
    for units in sheets:
        for key, u in units.items():
            hits = [o[key] for o in outlines if key in o]
            if len(hits) != 1:
                raise ValueError(f"{u['name']}: {len(hits)} records of that name in the release shapefiles, not one")
            out.append({**u, "code": hits[0][0], "rings": hits[0][2]})
    return out


# ---------------------------------------------------------------- the row's phrases

def _round(v: Decimal, places: int) -> Decimal:
    return v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def gal(mgal: Decimal) -> str:
    """Million gallons as the row says them: whole billions from 100,000, tenths of a billion from 1,000, else
    millions."""
    if mgal >= 100_000:
        return f"{_round(mgal / 1000, 0):,} billion"
    if mgal >= 1000:
        return f"{_round(mgal / 1000, 1):,} billion"
    return f"{_round(mgal, 0):,} million"


def acre_feet(mgal: Decimal) -> str:
    af = mgal * 1_000_000 / GAL_PER_ACRE_FOOT
    if af >= 1_000_000:
        return f"{_round(af / 1_000_000, 2)} million acre-feet"
    return f"{_round(af / 1000, 0) * 1000:,} acre-feet"


def tons(kton: Decimal) -> str:
    return f"{_round(kton / 1000, 1):,} million tons" if kton >= 1000 else f"{_round(kton, 0):,} thousand tons"


def _as_printed(v: Decimal) -> str:
    s = format(v, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def phrases(u: dict, share: Decimal | None = None) -> list[str]:
    """One unit's phrases, as the row gives them; `share` is its area's share in Texas."""
    fr, dr, pr, fw = u["water_frac"], u["water_drilling"], u["proppant"], u["formation_water"]
    inp, b, w = u["inputs"], u["budget"], u["wells"]
    out = [f"the {u['name']} unit (USGS's {u['water_year']} water and proppant assessment, on its "
           f"{u['petroleum_year']} assessment of the unit's undiscovered oil and gas; {u['series']})"]
    if share is not None and share < Decimal("0.995"):
        out.append(f"{_round(share * 100, 0)}% of the unit's area lies in Texas, and the estimate is for the whole "
                   "unit")
    out.append(f"{gal(fr[3])} gallons of water for hydraulic fracturing, about {acre_feet(fr[3])} (the mean; a 95 "
               f"percent chance of at least {gal(fr[0])} and a 5 percent chance of at least {gal(fr[2])})")
    out += [f"{gal(dr[3])} for drilling and cement", f"{tons(pr[3])} of proppant",
            f"{gal(fw[3])} gallons of formation water brought up with the oil and gas"]
    if "frac_per_well" in inp:
        out.append(f"a mean {_as_printed(inp['frac_per_well'][3])} million gallons of fracturing water a well")
    else:
        tr = inp["treatments_per_well"][3]
        out.append(f"a mean {_as_printed(inp['frac_per_treatment'][3])} million gallons of fracturing water a "
                   "treatment, " + ("about one treatment a well" if tr < Decimal("1.05")
                                   else f"{_as_printed(tr)} treatments a well"))
    out.append(f"{_as_printed(inp['proppant_ratio'][3])} lb of proppant to the gallon")
    r = _as_printed(inp["ratio"][3])
    out.append(f"{r} bbl of water for each bbl of oil over a well's life" if inp["ratio_unit"] == "bbl/bbl"
               else f"{r} gal of water for each mcf of gas over a well's life")
    out.append(f"for scale, {gal(b['groundwater'])} gallons of groundwater and {gal(b['surface'])} of surface water "
               f"were withdrawn in the unit's map area in {b['withdrawal_year']}, and {gal(b['produced'])} gallons a "
               f"year came up there with oil and gas from every formation ({b['produced_years']})")
    last = max(w)
    out.append(f"{w[last]:,} wells were drilled in the unit in {last}")
    return out


# ---------------------------------------------------------------- held as recorded

def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def held(raw: str) -> tuple[dict[str, str], dict[str, str]]:
    """({sheet: path}, {release: base path}), each file its recorded size and sha256 (a prefix where one is
    recorded)."""
    with open(STORE, encoding="utf-8") as fh:
        docs = {d["name"]: d for d in (json.load(fh).get("meta") or {}).get("documents") or []}
    sheets = {}
    for name in SHEETS:
        p, d = os.path.join(raw, "usgs_wp", name), docs.get(name) or {}
        if not os.path.exists(p) or os.path.getsize(p) != d.get("bytes") or _sha(p) != d.get("sha256"):
            raise ValueError(f"{name}: not the file the store records downloading")
        sheets[name] = p
    bases = {}
    for base, meta in RELEASES.items():
        with open(os.path.join(ROOT, "data", "overlays", meta), encoding="utf-8") as fh:
            files = (json.load(fh).get("files") or {}).get(base) or {}
        for ext in (".shp", ".dbf"):
            p, rec = os.path.join(raw, "usgs_au", base + ext), files.get(ext) or {}
            if (not os.path.exists(p) or os.path.getsize(p) != rec.get("bytes") or not rec.get("sha256")
                    or not _sha(p).startswith(rec["sha256"])):
                raise ValueError(f"{base}{ext}: not the file the overlay's meta records")
        bases[base] = os.path.join(raw, "usgs_au", base)
    return sheets, bases


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    golden, out_path = argv[1], argv[2]
    raw = argv[3] if len(argv) > 3 else RAW
    sheets, bases = held(raw)
    read = [read_sheet(pages_words(p), pages_text(p)) for p in sheets.values()]
    outlines = [release(b) for b in bases.values()]
    units = assessed(read, outlines)
    for name, sh in zip(sheets, read):
        u0 = next(iter(sh.values()))
        print(f"{name} as held ({u0['series']}, the {u0['water_year']} assessment on the {u0['petroleum_year']} "
              f"petroleum assessment): {len(sh)} unit{'s' * (len(sh) > 1)} read from tables 1, 2, 3 and 5")
    print(f"the units' outlines from {', '.join(f'{b} ({len(o)} records)' for b, o in zip(bases, outlines))} as held; "
          f"assessed: {', '.join(u['code'] for u in units)}")
    shares: dict[str, Decimal] = {}
    results = []
    for name, p in qa.parcels(golden).items():
        lat, lon = p["record"].get("location.lat"), p["record"].get("location.lon")
        hits = [u for u in units if lat is not None and lon is not None and inside(float(lon), float(lat), u["rings"])]
        got = []
        for u in hits:
            if u["code"] not in shares:
                shares[u["code"]] = texas_share(u["rings"])
            got += phrases(u, shares[u["code"]])
        results.append(qa.compare(name, "unit_water", p["lines"].get("unit_water"), got, silent=not got))
    return qa.report(results, out_path)


# ---------------------------------------------------------------- the self-test, on word boxes and files written here

def _ln(y: float, *items: tuple[float, str]) -> list[Word]:
    out = []
    for x, text in items:
        for t in text.split():
            out.append(Word(x, y, x + 4.0 * len(t), y + 8, t))
            x += 4.0 * len(t) + 3
    return out


_C4 = (335.0, 401.0, 467.0, 530.0)
_C1 = (351.0, 411.0, 470.0, 535.0)


def _fig4(y: float, label: str, kind: str | None, figs: Sequence[str]) -> list[Word]:
    items = [(38.0, label)] + ([(266.0, kind)] if kind else []) + [(x, f) for x, f in zip(_C4, figs) if f]
    return _ln(y, *items)


def _t2_eagle(total_drill: str = "14,722") -> list[Word]:
    ws = _ln(30, (36, "Table 2. Assessment results"))
    ws += _ln(45, (36, "[F95 represents a chance. Mgal, million gallons]"))
    ws += _ln(60, (265, "type"), (335, "F95"), (401, "F50"), (467, "F5"), (530, "Mean"))
    y = 72.0
    rows = (("Water for drilling (Mgal)", ("7,702", "10,223", "13,431", "10,341"), ("2,870", "4,325", "6,084", "4,381"),
             total_drill),
            ("Water for hydraulic fracturing (Mgal)", ("336,183", "433,166", "562,896", "439,320"),
             ("123,990", "184,168", "254,640", "186,035"), "625,355"),
            ("Proppant for hydraulic fracturing (10 3 tons)", ("208,984", "270,412", "353,906", "274,580"),
             ("77,089", "114,906", "159,960", "116,274"), "390,854"),
            ("Produced formation water (Mgal)", ("71,838", "124,057", "206,891", "129,629"),
             ("18,346", "35,304", "62,090", "37,084"), "166,713"))
    for head, oil, gas, total in rows:
        ws += _ln(y, (250, head))
        ws += _fig4(y + 12, "Eagle Ford Marl Continuous Oil", "Oil", oil)
        ws += _fig4(y + 24, "Eagle Ford Marl Continuous Gas", "Gas", gas)
        ws += _fig4(y + 36, "Estimated total requirement/production", None, ("", "", "", total))
        y += 50
    ws += _ln(y, (250, "Flowback water (Mgal)")) + _ln(y + 12, (38, "Eagle Ford Marl Continuous Oil"), (266, "Oil"),
                                                       (394, "Insufficient data to determine"))
    ws += _ln(y + 30, (36, "Shown in table 2. The 12.6 million 1.25 pounds"), (300, "and 4 more 2018 years"))
    return ws


def _t1_eagle() -> list[Word]:
    ws = _ln(30, (36, "Table 1. Selected input values"))
    ws += _ln(45, (104, "Assessment input values common among all AUs"), (344, "Minimum"), (409, "Mode"),
              (461, "Maximum"), (514, "Calculated mean"))
    for y, label, figs in (
            (58, "Water per well, for drilling and cement (Mgal)", ("0.2", "0.3", "0.4", "0.3")),
            (70, "Water per well, for hydraulic fracturing treatment (Mgal)", ("10.0", "12.0", "16.0", "12.6")),
            (82, "Proppant-to-water ratio, for hydraulic fracturing (lb/gal)", ("1.15", "1.25", "1.35", "1.25"))):
        ws += _ln(y, (38, label), *zip(_C1, figs))
    ws += _ln(94, (38, "Fraction of flowback water (%)"), (406, "Insufficient data to determine"))
    ws += _ln(106, (106, "Assessment units (AUs)"), (344, "Minimum"), (409, "Mode"), (461, "Maximum"),
              (514, "Calculated mean"))
    ws += _ln(118, (120, "Long-term produced water ratio inputs " + RATIO_HEADING))
    ws += _ln(130, (38, "Eagle Ford Marl Continuous Oil AU"), *zip(_C1, ("0.3", "0.6", "0.9", "0.6")))
    ws += _ln(142, (38, "Eagle Ford Marl Continuous Gas AU"), *zip(_C1, ("0.42", "1.05", "1.68", "1.05")))
    return ws


def _t3_eagle(total_2017: str = "1,170") -> list[Word]:
    ws = _ln(30, (36, "Table 3. Historical number of wells"))
    ws += _ln(45, (241, "type"))
    ws += _ln(58, (281, "2015"), (314, "2016"), (347, "2017"), (449, "Total required"))
    ws += _ln(70, (38, "Eagle Ford Marl Continuous Oil"), (243, "Oil"), (280, "1,998"), (313, "1,090"), (346, "1,038"),
              (468, "130"), (535, "79"))
    ws += _ln(82, (38, "Eagle Ford Marl Continuous Gas"), (242, "Gas"), (286, "120"), (319, "105"), (352, "132"),
              (468, "130"), (535, "79"))
    ws += _ln(94, (38, "Total"), (280, "2,118"), (313, "1,195"), (346, total_2017))
    ws += _ln(110, (44, "1 From a database (2018)."))
    return ws


def _t5_eagle() -> list[Word]:
    ws = _ln(30, (36, "Table 5. Water quantities")) + _ln(42, (36, "[Mgal, million gallons]"))
    ws += _ln(55, (150, "Oil/gas total produced water 1"), (466, "Water use 2"))
    ws += _ln(60, (283, "Surface water 2"), (341, "Groundwater 2"))
    ws += _ln(66, (183, "(mean annual production,"), (453, "(annual total, 2015)"))
    ws += _ln(74, (171, "2013–2017, total"), (288, "Withdrawal"), (344, "Withdrawal"), (539, "Thermo-"))
    ws += _ln(80, (396, "Agriculture"), (445, "Industrial"), (490, "Municipal"))
    ws += _ln(86, (288, "2015)"), (344, "2015)"))
    cols = (212.0, 298.0, 353.0, 404.0, 450.0, 496.0, 545.0)
    ws += _ln(100, (38, "Eagle Ford Marl Continuous Oil"),
              *zip(cols, ("10,046", "15,262", "63,850", "44,527", "15,853", "16,978", "1,753")))
    ws += _ln(110, (38, "Eagle Ford Marl"))
    ws += _ln(114.5, *zip(cols, ("1,704", "18,458", "11,184", "10,409", "5,401", "9,502", "4,330")))
    ws += _ln(119, (47, "Continuous Gas"))
    ws += _ln(135, (44, "1 From a database (2018)."))
    return ws


def _hayn_pages() -> list[list[Word]]:
    p1 = _ln(30, (36, "Table 1. Selected input values"))
    p1 += _ln(45, (49, "Assessment input values"), (355, "Minimum"), (408, "Mode"), (447, "Maximum"),
              (504, "Calculated mean"))
    c = (369.0, 411.0, 457.0, 527.0)
    for y, label, figs in (
            (58, "Average water per well for drilling and cement (Mgal)", ("0.155", "0.165", "0.175", "0.165")),
            (70, "Average water per treatment for hydraulic fracturing (Mgal)", ("20", "25", "30", "25")),
            (82, "Average number of hydraulic fracturing treatments per well", ("1.0", "1.0", "1.01", "1.003")),
            (94, "Average proppant-to-water ratio for hydraulic fracturing (lb/gal)", ("0.9", "1.05", "1.2", "1.05")),
                           (106, "Average produced water-to-gas ratio (gal/mcf)", ("0.8", "1.2", "2.0", "1.33"))):
        p1 += _ln(y, (40, label), *zip(c, figs))
    p1 += _ln(140, (36, "Table 2. Assessment results"))
    p1 += _ln(160, (88, "Haynesville Sabine Uplift Continuous Gas AU result"), (408, "Water for drilling (Mgal)"))
    p1 += _ln(172, (354, "F95"), (418, "F50"), (480, "F5"), (534, "Mean"))
    c2 = (348.0, 410.0, 472.0, 531.0)
    for y, label, figs in (
            (184, "Water for drilling and cement (Mgal)", ("552", "1,750", "2,999", "1,761")),
            (196, "Water for hydraulic fracturing (Mgal)", ("83,522", "265,100", "456,493", "267,059")),
            (208, "Proppant for hydraulic fracturing (1,000 tons)", ("43,576", "138,744", "241,474", "140,208")),
                           (220, "Produced formation water (Mgal)", ("14,926", "48,400", "92,014", "50,282"))):
        p1 += _ln(y, (40, label), *zip(c2, figs))
    p2 = _ln(30, (36, "Table 3. Historical number of wells"))
    p2 += _ln(50, (57, "2021"), (115, "2022"), (173, "2023"), (335, "Total required"))
    p2 += _ln(62, (58, "486"), (116, "684"), (174, "503"), (353, "252"), (440, "47"))
    p2 += _ln(80, (48, "1 From a database (2024)."))
    p2 += _ln(100, (36, "Table 5. Water quantities"))
    p2 += _ln(112, (36, "[Oil and gas total produced water is the mean annual production total from 2019 to 2023 "
                        "for all"))
    p2 += _ln(122, (36, "water withdrawal, and water use are 2015 annual totals. Mgal, million gallons]"))
    p2 += _ln(140, (41, "total produced"), (109, "Surface water 2"), (180, "Groundwater 2 withdrawal"))
    p2 += _ln(150, (299, "Agriculture"), (369, "Industrial"), (432, "Municipal"), (489, "Thermoelectric (Mgal)"))
    p2 += _ln(165, *zip((58.0, 122.0, 213.0, 308.0, 375.0, 440.0, 515.0),
                        ("9,817", "296,526", "33,143", "13,502", "28,875", "37,617", "249,675")))
    p2 += _ln(180, (44, "1 From a database (2024)."))
    return [p1, p2]


_FRONT = ["Assessment of Water and Proppant Quantities Associated with Petroleum Production from the Eagle Ford "
          "Group, Gulf Coast, Texas, 2019 Building on an assessment (2018) ... U.S. Geological Survey Fact Sheet "
          "2020–3037 ver 1.1",
          "References Cited Assessment of undiscovered oil and gas resources in the Eagle Ford Group and associated "
          "strata, U.S. Gulf Coast, Texas, 2018: U.S. Geological Survey Fact Sheet 2018–3033, 4 p. Assessment "
          "of undiscovered oil and gas resources in the Bakken Formation, 2016: U.S. Geological Survey Fact "
          "Sheet 2017–3044"]


def _shapefile(base: str, kind: int,
               records: Sequence[tuple[str, str, Sequence[Sequence[tuple[float, float]]]]]) -> None:
    """A polygon (5) or polygon-Z (15) shapefile with ASSESSCODE and ASSESSNAME, written for the self-test."""
    body = b""
    for n, (_c, _name, rings) in enumerate(records, 1):
        pts = [p for r in rings for p in r]
        parts, k = [], 0
        for r in rings:
            parts.append(k)
            k += len(r)
        c = struct.pack("<i4d2i", kind, 0, 0, 0, 0, len(rings), len(pts))
        c += struct.pack(f"<{len(parts)}i", *parts) + struct.pack(f"<{2 * len(pts)}d", *[v for p in pts for v in p])
        if kind == 15:
            c += struct.pack(f"<{2 + len(pts)}d", 0, 0, *[0.0] * len(pts))
        body += struct.pack(">2i", n, len(c) // 2) + c
    head = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, (100 + len(body)) // 2)
    head += struct.pack("<2i4d4d", 1000, kind, *[0.0] * 8)
    with open(base + ".shp", "wb") as fh:
        fh.write(head + body)
    fields = (("ASSESSCODE", 8), ("ASSESSNAME", 120))
    rlen = 1 + sum(w for _f, w in fields)
    hdr = struct.pack("<B3BIHH20x", 3, 26, 11, 17, len(records), 32 + 32 * len(fields) + 1, rlen)
    for f, w in fields:
        hdr += f.encode().ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([w, 0]) + b"\0" * 14
    rows = b"".join(b" " + code.encode().ljust(8) + name.encode().ljust(120) for code, name, _r in records)
    with open(base + ".dbf", "wb") as fh:
        fh.write(hdr + b"\r" + rows + b"\x1a")


def _raises(f: Callable[[], object]) -> bool:
    try:
        f()
    except ValueError:
        return True
    return False


def self_test(quiet: bool = False) -> int:
    """Each table, the front matter, the shapefiles and the row's phrases on word boxes and files written here; 0 where
    all hold, a check that raises counting as one that fails."""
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
    D = Decimal
    t2 = table2(lines(_t2_eagle()))
    oil, gas = "eagle ford marl continuous oil", "eagle ford marl continuous gas"
    ok(sorted(t2) == [gas, oil] and t2[oil]["kind"] == "oil" and t2[gas]["kind"] == "gas"
       and t2[oil]["water_frac"] == [D(336183), D(433166), D(562896), D(439320)]
       and t2[gas]["proppant"][3] == D(116274),
       "table 2 by its sections: each unit's four fractiles of each quantity, its kind from the type column", t2)
    ok(_raises(lambda: table2(lines(_t2_eagle("14,822")))),
       "table 2: units' means not adding to the section's total fail")
    pages = _hayn_pages()
    h2 = table2(table(pages, 2))
    hay = "haynesville sabine uplift continuous gas"
    ok(list(h2) == [hay] and h2[hay]["name"] == "Haynesville Sabine Uplift Continuous Gas"
       and h2[hay]["water_drilling"] == [D(552), D(1750), D(2999), D(1761)] and h2[hay]["proppant"][3] == D(140208),
       "table 2 by its rows: the one unit its AU result heading names, each quantity's row", h2)
    t1 = table1(lines(_t1_eagle()), t2)
    ok(t1[oil]["frac_per_well"][3] == D("12.6") and t1[oil]["proppant_ratio"][3] == D("1.25")
       and t1[oil]["ratio"][3] == D("0.6") and t1[oil]["ratio_unit"] == "bbl/bbl"
       and t1[gas]["ratio"][3] == D("1.05") and t1[gas]["ratio_unit"] == "gal/mcf",
       "table 1: the inputs common to the units, and each unit's ratio in its kind's unit", t1)
    h1 = table1(table(pages, 1), h2)
    ok(h1[hay]["frac_per_treatment"][3] == D(25) and h1[hay]["treatments_per_well"][3] == D("1.003")
       and h1[hay]["ratio"][3] == D("1.33") and h1[hay]["ratio_unit"] == "gal/mcf",
       "table 1 of one unit: water a treatment, treatments a well, its water-to-gas ratio", h1)
    t3 = table3(lines(_t3_eagle()), t2)
    ok(t3 == {oil: {"2015": 1998, "2016": 1090, "2017": 1038}, gas: {"2015": 120, "2016": 105, "2017": 132}},
       "table 3: each unit's wells by its year columns, the hypothetical columns beside them left out", t3)
    ok(_raises(lambda: table3(lines(_t3_eagle("1,171")), t2)), "table 3: wells not adding to its totals row fail")
    ok(table3(table(pages, 3), h2) == {hay: {"2021": 486, "2022": 684, "2023": 503}},
       "table 3: a row with no name is the one unit's")
    t5 = table5(lines(_t5_eagle()), t2)
    ok(t5[gas] == {"produced": D(1704), "surface": D(18458), "groundwater": D(11184), "produced_years": "2013-2017",
                   "withdrawal_year": "2015"} and t5[oil]["groundwater"] == D(63850),
       "table 5: a name wrapped around its figures' line, each figure under its heading, the headings' years", t5)
    h5 = table5(table(pages, 5), h2)
    ok(h5[hay]["surface"] == D(296526) and h5[hay]["produced_years"] == "2019-2023"
       and h5[hay]["withdrawal_year"] == "2015",
       "table 5 of one unit: the years its note gives", h5)
    f = front(_FRONT)
    ok(f == {"series": "Fact Sheet 2020-3037", "water_year": "2019", "petroleum_year": "2018"},
       "the series line, the title's year, and the year of the one petroleum assessment of the title's formation", f)
    ok(_raises(lambda: front([_FRONT[0], _FRONT[1].replace("Texas, 2018:", "Texas, 2018. ")])),
       "no petroleum assessment of the formation among the references fails")
    with tempfile.TemporaryDirectory() as d:
        sq = [(0.0, 0.0), (0.0, 4.0), (4.0, 4.0), (4.0, 0.0), (0.0, 0.0)]
        hole = [(1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (1.0, 2.0), (1.0, 1.0)]
        far = [(10.0, 10.0), (10.0, 11.0), (11.0, 11.0), (11.0, 10.0), (10.0, 10.0)]
        _shapefile(os.path.join(d, "a"), 5, [("50490173", "Eagle Ford Marl Continuous Oil", [sq, hole]),
                                             ("50490174", "Eagle Ford Marl Continuous Gas", [far])])
        _shapefile(os.path.join(d, "b"), 15, [("50490161", "Haynesville Sabine Uplift Continuous Gas", [far])])
        a, b = release(os.path.join(d, "a")), release(os.path.join(d, "b"))
        ok(sorted(a) == [gas, oil] and a[oil][0] == "50490173" and b[hay][0] == "50490161" and len(b[hay][2][0]) == 5,
           "the release shapefiles read here, polygon and polygon-Z, each record's code and name",
           (sorted(a), b[hay][0]))
        rings = a[oil][2]
        ok(inside(3.0, 3.0, rings) and not inside(1.5, 1.5, rings) and not inside(5.0, 1.0, rings),
           "even-odd ray casting: inside the ring, not in its hole, not outside it")
        units = assessed([{**t2}], [a])
        ok(sorted(u["code"] for u in units) == ["50490173", "50490174"],
           "each unit matched by its name to its one record", [u["code"] for u in units])
        ok(_raises(lambda: assessed([h2], [a])), "a unit no release shapefile names fails")
    u = {**t2[oil], "inputs": t1[oil], "wells": t3[oil], "budget": t5[oil], **f}
    ok(phrases(u, D(1)) == [
        "the Eagle Ford Marl Continuous Oil unit (USGS's 2019 water and proppant assessment, on its 2018 assessment of "
        "the unit's undiscovered oil and gas; Fact Sheet 2020-3037)",
        "439 billion gallons of water for hydraulic fracturing, about 1.35 million acre-feet (the mean; a 95 percent "
        "chance of at least 336 billion and a 5 percent chance of at least 563 billion)",
        "10.3 billion for drilling and cement", "274.6 million tons of proppant",
        "130 billion gallons of formation water brought up with the oil and gas",
        "a mean 12.6 million gallons of fracturing water a well", "1.25 lb of proppant to the gallon",
        "0.6 bbl of water for each bbl of oil over a well's life",
        "for scale, 63.9 billion gallons of groundwater and 15.3 billion of surface water were withdrawn in the unit's "
        "map area in 2015, and 10.0 billion gallons a year came up there with oil and gas from every formation "
        "(2013-2017)", "1,038 wells were drilled in the unit in 2017"],
       "an oil unit's phrases, as the row phrases them", phrases(u, D(1)))
    hv = {**h2[hay], "inputs": h1[hay], "wells": {"2023": 503}, "budget": h5[hay], "series": "Fact Sheet 2025-3053",
          "water_year": "2024", "petroleum_year": "2024"}
    p = phrases(hv, D("0.602"))
    ok(p[1] == "60% of the unit's area lies in Texas, and the estimate is for the whole unit"
       and p[2].startswith("267 billion gallons of water for hydraulic fracturing, about 820,000 acre-feet")
       and "a mean 25 million gallons of fracturing water a treatment, about one treatment a well" in p
       and "1.33 gal of water for each mcf of gas over a well's life" in p,
       "a unit partly outside Texas: its share, acre-feet under a million, water a treatment, a gas ratio", p)
    ok([gal(D(999)), gal(D(1000)), gal(D(99_999)), gal(D(100_000)), tons(D(999)), tons(D(140_208))]
       == ["999 million", "1.0 billion", "100.0 billion", "100 billion", "999 thousand tons", "140.2 million tons"]
       and phrases({**hv, "inputs": {**h1[hay], "treatments_per_well": [D(1), D(2), D(2), D("1.5")]}}, D(1))[5]
       .endswith("a treatment, 1.5 treatments a well"), "the row's own scales: millions, tenths of a billion, billions")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
