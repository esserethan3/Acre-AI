"""The engine sweep (2026-12-15): the readiness engine and the land score, read on records drawn with every field
present, absent, empty, nought or one, and every line they say held to two tests.

The water read printed "caps production per contiguous controlled acre (None)" of seven districts, and nobody saw it
until the read was run for every district. A line of an engine is only ever seen for the records somebody reads. This
tool reads the ones nobody does. It finds the fields the readiness engine reads in the engine's own source, so a field
read later is swept as well, and the fields of a land-score parcel in the parcel's own declaration. It draws records
from a fixed seed, so a run repeats. Every line is held to the shapes of a missing value (None, an empty pair of
brackets, a doubled space, a comma with nothing before it) and to the line linter the oilfield lens's rows are held to
(`line_lint.py`: an unfilled format, a count of one with a plural noun, a doubled word). A read that raises is a hit.

    python3 platform/qa/engine_sweep.py [--records N] [--parcels N] [--sites N] [--memos N] [--seed S]
                                        [--root CHECKOUT]
    python3 platform/qa/engine_sweep.py --self-test

It exits 1 on any hit, and the ETL suite runs the same sweeps. It reads the engines and the county spec, and writes
nothing. What it is not: a record it draws is not a real parcel, a pattern catches the defects it names and not every
awkward sentence, and a field of a new kind (a list, a flag, a name) is typed in the tables here or drawn as a number.
The first sweep, of the readiness engine, found twelve slots and five numbers. The linter then found a count of
one with a plural noun in seven lines of the two engines, and the tenure lines said "at least 0 years" of a floor
under one year. Drawing HIFLD's placeholder for a voltage then showed the power read printing it.

The verification letters (2026-12-16): `platform/portal/verify.py` drafts the requests a site sends to a utility, a
groundwater district, a water or sewer utility, a city, TxDOT and a title company. They are swept here for drawn
sites: every request's question, every line of its letter, and the one-line summary of an answer. The first sweep
found the inquiry to a district asking what is permittable "over the True", a voltage said as the float it is kept as
("345.0 kV") or as HIFLD's placeholder, and a tract with no acreage or coordinates on the record said as "about 0
acres at 0.00000, 0.00000".

The memo's own sentences (2026-12-16): `platform/portal/memo.py` writes the analysis, the problems, the diligence
list and the next actions of a site from the engine's read. They are swept on the readiness sweep's own drawn records,
in a site payload built as the portal builds it, less the lines that are the engine's and are read above. The first
sweep found the next actions saying "the nearest — kV line" of an unrecorded voltage, the placeholder and "345.0 kV",
"0 MW" and "0 acre-feet a year" of a target with no load or need, and the analysis saying "holding for at least 0
years" and a doubled space in its list of weak components.

The memos as rendered (2026-12-16): the same sweep reads the acquisition memo's markdown and the property fact memo's
line by line, less the engine's own lines. Their heads said "0.0 acres" and "0.00000, 0.00000" of a tract with no
acreage or coordinates on the record, and gave a target's load and need as whole numbers. And a scan of the source
(`nought_for_missing`) lists every f-string field of the portal's modules, the engines and the video's context
builders that prints a nought where a value is missing, `{x or 0:,.1f}`: 36 when it was written, 23 of them mended
that day.
"""
from __future__ import annotations

import argparse
import ast
import dataclasses
import glob
import os
import random
import re
import sys
from typing import Any, Iterator

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SEED = 20261215
# What a missing value looks like once it is printed.
# A space before a full stop is one; before the dots of an ellipsis it is a document's own "RULES ... Effective".
# A dash where a figure was meant, before its unit, is one too ("the nearest — kV line").
MISSING = re.compile(r"\bNone\b|\bnan\b|\binf\b|\(\s*\)|\{[a-z_.']+\}|  +| ,|,,|\( | \)|\(, | \.(?!\.)|: —|—  "
                     r"|— (?:kV|MW)\b")
# A nought that says nothing ("at least 0 years") or cannot be ("under 0 years", a line of 0 kV, a positive volume
# said as "0 acre-ft/yr").
NOUGHT = re.compile(r"\b(?:at least|under|fewer than|less than) 0\b(?![.,]\d)"
                    r"|(?<![\d.,])\b0(?:\.0+)? (?:kV|acre-ft/yr|acre-feet)\b"
                    r"|\babout 0 acres\b|(?<![\d.,-])\b0\.0{4,}\b"            # and a tract or a coordinate of nought
                    r"|(?::| load of) 0 MW\b"                                  # and a load of nought, asked for
                    r"|(?:^|· )0\.0 acres\b")                                  # and a tract of nought in a memo's head
# A value printed raw: a test's answer where its subject was meant ("over the True"), and a whole number of ten or
# more said as the float it is kept as ("345.0 kV"). A feeder under 10 kV is said to a decimal on purpose.
RAW = re.compile(r"\b(?:True|False)\b|\b\d{2,}\.0 (?:kV|MW)\b")
# HIFLD writes -999999 where it records no voltage, and a reader that tests a voltage for truth prints it.
PLACEHOLDER = -999999.0
PLACEHOLDER_SAID = re.compile(r"999,?999")
FIELD = re.compile(r"""rec(?:\.get\(|\[)\s*['"]([A-Za-z_.0-9]+)['"]""")
# The readiness engine's fields that are not numbers, by kind. A field no table names is drawn as a number.
LISTS: dict[str, list[str]] = {
    "change.kinds": ["clearing", "new roof"], "diligence.blocking": ["a blocking finding"],
    "diligence.material": ["a material finding"], "diligence.good": ["a finding in favour"],
    "diligence.minor": ["a minor note"], "diligence.unread": ["scan.pdf"], "diligence.kinds": ["survey"],
    "encumbrance.kinds": ["pipeline corridor"], "encumbrance.unmatched": ["an easement"]}
FLAGS = ("change.fragile", "change.season_mismatch", "encumbrance.title_read", "ownership.owner_out_of_state",
         "ownership.owner_is_entity", "parcel.homestead", "parcel.in_military", "parcel.tax_exempt",
         "parcel.roll_owner_changed", "parcel.roll_new", "parcel.flood_zones_checked")
TEXT: dict[str, str] = {
    "change.from": "2020", "change.to": "2024", "parcel.taxroll_asof": "2026", "parcel.grid_upgrade_asof": "2026-06",
    "ownership.tenure_checked": "2019 to 2025", "ownership.tenure_basis": "deed dates",
    "geometry.largest_pad_ft": "1,200 by 1,450 ft", "geometry.taken": "floodplain and a pipeline corridor",
    "parcel.bldg_source": "ML footprints", "parcel.dwelling_limitation": "shrink-swell",
    "parcel.dwelling_suitability": "somewhat limited", "parcel.env_site_kind": "LPST",
    "parcel.env_site_name": "Example site", "parcel.fuel_group": "grass", "parcel.grid_upgrade": "Example 345 kV line",
    "parcel.intermodal": "Example terminal", "parcel.nonattainment": "Example area",
    "parcel.opportunity_zone": "tract 48027", "parcel.pipeline_commodity": "natural gas",
    "parcel.pipeline_operator": "Example Pipeline", "parcel.plant_proposed": "Example Solar",
    "parcel.protected_area": "Example Preserve", "parcel.waterbody_kind": "reservoir",
    "parcel.waterbody_name": "Example Lake", "parcel.wetland_type": "freshwater emergent wetland",
    "parcel.zoning_code": "R-1", "parcel.critical_habitat": "an example species", "parcel.edwards_zone": "recharge",
    "parcel.pgma": "Example PGMA", "parcel.exemptions": "HS"}
ALT: dict[str, list[str]] = {
    "parcel.protected_area_kind": ["fee", "easement", "designation"],
    "parcel.zoning_class": ["residential", "industrial", "other"], "parcel.in_city": ["NONE", "Temple"],
    "parcel.etj_of": ["NONE", "Temple"], "parcel.water_ccn": ["NONE", "Bell County WCID 1"],
    "parcel.gcd": ["Clearwater UWCD", "NONE", "Hill Country UWCD", "Hays Trinity GCD",
                   "Goliad County Groundwater Conservation District"],
    "parcel.major_aquifer": ["Trinity", "NONE", "Gulf Coast", "Edwards-Trinity (Plateau)",
                             "Carrizo-Wilcox / Gulf Coast"],
    "parcel.minor_aquifer": ["Marble Falls", "NONE", "Yegua-Jackson", "Ellenburger-San Saba / Hickory"],
    # counties a district's rules turn on (Middle Trinity GCD's two zones), one they do not, none, and the two with
    # rules of their own on data centers
    "parcel.county": ["Bell", "Bosque", "Coryell", "Colorado", "", "Austin", "Hood"],
    # one utility, two of a county, a town's own with a line of its own, one on neither of the State's lists, none
    "parcel.electric_utility": ["Oncor Electric Delivery", "Bartlett Electric Coop, Inc / Heart of Texas Electric Coop",
                                "City Of San Antonio / Karnes Electric Coop Inc", "City Of Livingston", "NONE", ""],
    "parcel.electric_utility_type": ["investor-owned", "cooperative", "municipal", "not available", ""],
    "parcel.special_appraisal": ["open-space", "none"],
    "parcel.lithology_class": ["limestone", "shale or clay", "evaporite"],
    "parcel.grid_upgrade_status": ["planned", "conceptual"], "parcel.stream_kind": ["intermittent", "perennial"]}
DICTS: dict[str, dict[str, Any]] = {
    "confirmed.power": {"mw": 150.0, "station": "Example", "authority": "Example TSP", "date": "2026-09-01",
                        "note": "a note", "in_service": "2028"},
    "confirmed.water": {"afy": 400.0, "source": "Example utility", "authority": "Example", "date": "2026-09-01",
                        "note": "a note"}}
INTS: dict[str, list[int]] = {"geometry.net_pieces": [1, 2], "geometry.pads": [1, 3], "diligence.docs": [1, 4]}
# A land-score parcel's fields that take one of a few words: the words the engines compare them to, and one other.
PARCEL_TEXT: dict[str, tuple[str, ...]] = {
    "water_strategy": ("individual_well", "public_water_ccn", "centralized_groundwater"),
    "sewer_strategy": ("ossf_septic", "public_sewer"),
    "septic_suitability": ("Very limited", "Somewhat limited", "Not limited", ""),
    "slope_method": ("zonal 3DEP mean over the polygon", "")}
# The districts a drawn land-score parcel may lie in: real ones, and one no store knows.
DISTRICTS = ("Clearwater UWCD", "Hays Trinity GCD", "Hill Country UWCD", "Barton Springs/Edwards Aquifer CD", "Example")
# What a drawn site's overview may hold, for the verification letters: each field as recorded, absent, nought, or a
# source's mark for none. The district is drawn from the rules store.
OVERVIEW: dict[str, list[Any]] = {
    "acres": [423.0, 0.4, 1.0, 0, None], "lat": [30.1, None], "lon": [-97.9, None],
    "aquifer": ["Trinity", "Carrizo-Wilcox / Gulf Coast", "NONE", "", None],
    "water_ccn": ["EXAMPLE WSC", "NONE", None], "sewer_ccn": ["EXAMPLE MUD", "NONE", None],
    "in_city": ["TEMPLE", "NONE", None], "etj_of": ["TEMPLE", "NONE", None],
    "electric_utility": ["Example Electric Cooperative", "", None], "substation_m": [3000.0, 0.0, None],
    "electric_utilities": [["Example Electric Cooperative"], [], None], "electric_map": ["https://example.org", None],
    "highway_m": [300.0, 900.0, None], "grid_hv_kv": [345.0, 138.0, 34.5, 0, PLACEHOLDER, None]}
# What a drawn site's memo is written with, beside the engine's read: where its offer stands, how many of the county's
# rule nodes are verified, and what the card could not measure. And the one field of a record the memo's sentences
# read that the engine does not.
ACQUISITIONS: list[dict[str, Any]] = [
    {}, {"accepted": {"price": 1250000.0, "date": "2026-11-02"}},
    {"their_last": {"price": 1400000.0, "date": "2026-11-20", "round": 2}, "gap_pct": 0.167,
     "our_last": {"price": 1200000.0, "date": "2026-11-10", "round": 1, "status": "countered", "kind": "loi"}},
    {"our_last": {"price": 1200000.0, "date": "2026-11-10", "round": 1, "status": "sent", "kind": "loi"}},
    {"next_due": {"title": "Feasibility period ends", "date": "2027-01-15"}, "overdue": 1},
    {"next_due": {"title": "Feasibility period ends", "date": "2027-01-15"}, "overdue": 3}]
GATES: list[dict[str, Any]] = [
    {}, {"n": 1, "unverified": 1}, {"n": 12, "unverified": 1}, {"n": 12, "unverified": 3}, {"n": 12, "unverified": 0},
    {"n": 0, "note": "no encoded county rules for Example County yet — the lot-yield engine does not score here"}]
MEMO_ONLY: dict[str, list[Any]] = {
    "parcel.sewer_ccn": ["Example MUD", "NONE", None], "location.lat": [30.1, None], "location.lon": [-97.9, None],
    "parcel.acquisition_acres": [423.0, 0.04, None],
    "parcel.acquisition_acres_basis": ["district legal acreage", None]}
# The modules whose source is scanned for a nought printed where a value is missing.
SCANNED = ("*.py", "platform/portal/*.py", "platform/video/ctx/*.py")
# What a rendered memo puts before a line of the engine's: the tier's word, a list's number or its dash.
_LEAD = re.compile(r"^(?:- (?:FACT|ESTIMATE|CONFIRM|AGAINST) |\d+\. |- )")


def defects(line: str) -> list[tuple[str, str]]:
    """(what, the text around it) for each defect a line shows: a missing value's shape, or a pattern of the linter."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import line_lint
    out: list[tuple[str, str]] = []
    m = MISSING.search(line)
    if m:
        out.append(("a missing value", line[max(0, m.start() - 80):m.end() + 80]))
    m = NOUGHT.search(line)
    if m:
        out.append(("a nought that says nothing", line[max(0, m.start() - 80):m.end() + 80]))
    m = PLACEHOLDER_SAID.search(line)
    if m:
        out.append(("a placeholder said as a value", line[max(0, m.start() - 80):m.end() + 80]))
    m = RAW.search(line)
    if m:
        out.append(("a value printed raw", line[max(0, m.start() - 80):m.end() + 80]))
    return out + line_lint.lint(line)


def _engines(root: str) -> None:
    if root not in sys.path:
        sys.path.insert(0, root)


def readiness_fields(root: str = ROOT) -> list[str]:
    """Every field of a record the readiness engine's source reads, and the electric utility's two, which
    elecprovider.py reads for it."""
    with open(os.path.join(root, "readiness.py"), encoding="utf-8") as fh:
        return sorted(set(FIELD.findall(fh.read())) | {"parcel.electric_utility", "parcel.electric_utility_type"})


def _kinds(key: str, demo: dict[str, Any]) -> list[Any]:
    """The values a field of the readiness engine is drawn from, by its kind."""
    if key in LISTS:
        return [LISTS[key], []]
    if key in FLAGS:
        return [True, False]
    if key in DICTS:
        return [DICTS[key], {}]
    if key in INTS:
        return list(INTS[key])
    if key in ALT:
        return list(ALT[key])
    if key in TEXT:
        return [TEXT[key], ""]
    v = demo.get(key)
    if isinstance(v, bool):
        return [True, False]
    if isinstance(v, str):
        return [v, ""]
    sentinel = [PLACEHOLDER] if key.endswith("_kv") else []                 # a voltage may be the source's placeholder
    if isinstance(v, (int, float)):
        return [v, 0, 1, v * 0.01, v * 10] + sentinel
    return [12.0, 0, 1, 0.3, 4000.0] + sentinel


def _draws(root: str) -> tuple[list[str], dict[str, list[Any]]]:
    """The fields the readiness engine reads, and what each is drawn from."""
    _engines(root)
    import readiness
    keys = readiness_fields(root)
    values = {k: _kinds(k, readiness.DEMO) for k in keys}
    if "parcel.gcd" in values:
        # every district of the rules store, with no district and one no store knows, so that each branch of the
        # water read's production rule is reached, on tracts of one acre as of thousands
        values["parcel.gcd"] = sorted(readiness.district_rules()) + ["NONE", "Example GCD"]
    return keys, values


def _drawn(records: int, seed: int, root: str) -> Iterator[tuple[dict[str, Any], str]]:
    """The drawn records, each with the target use it is read against: the same for every sweep of one seed."""
    _engines(root)
    import readiness
    keys, values = _draws(root)
    uses = list(readiness.TARGETS)
    rng = random.Random(seed)
    for i in range(records):
        share = rng.choice((0.5, 0.75, 0.9, 1.0))
        rec: dict[str, Any] = {k: rng.choice(values[k]) for k in keys if rng.random() < share}
        if rng.random() < 0.15:
            for k in rng.sample(keys, min(12, len(keys))):
                rec[k] = None
        yield rec, uses[i % len(uses)]


def sweep_readiness(records: int = 1200, seed: int = SEED, root: str = ROOT) -> dict[str, Any]:
    """The readiness engine on drawn records, against each target use in turn: its fields, how many lines it said, and
    every hit as (what, the text around it)."""
    _engines(root)
    import readiness
    keys, values = _draws(root)
    hits: list[tuple[str, str]] = []
    said = 0
    for rec, use in _drawn(records, seed, root):
        try:
            r = readiness.readiness(dict(rec), use)
            text = readiness.readiness_text(r)
        except Exception as e:                                              # noqa: BLE001  a read that raises is a hit
            hits.append(("raises", f"{type(e).__name__}: {e}"[:200]))
            continue
        for kind in ("facts", "estimates", "confirm", "penalties", "reasons"):
            for line in r.get(kind) or []:
                said += 1
                hits += defects(str(line))
        if re.search(r"\bNone\b|\bnan\b", text):
            hits.append(("a missing value", "the text of a read"))
        # the text's own line of the target, which no list above holds: it said "0 MW · 0 acre-ft/yr" of a land
        # investment (2026-12-19)
        hits += defects(text.split("\n")[1])
    return {"fields": len(keys), "records": records, "lines": said, "hits": hits,
            "districts": len(values.get("parcel.gcd") or [])}


def _options(f: dataclasses.Field[Any]) -> list[Any]:
    """The values a field of a land-score parcel is drawn from, by its declared type. A field that is never absent
    (its type names no None) draws no None."""
    t = str(f.type)
    if "bool" in t:
        out: list[Any] = [None, True, False]
    elif "float" in t:
        out = [None, 0, 0.3, 1, 1.0, 2, 12.0, 400.0]
    elif "int" in t:
        out = [None, 0, 1, 2, 7]
    elif "list" in t:
        out = [None, [], ["Example"]]
    elif "str" in t:
        out = [None] + list(PARCEL_TEXT.get(f.name, ("", "Example")))
    else:
        out = [None]
    return out if "None" in t else ([x for x in out if x is not None] or out)


def _strings(result: dict[str, Any]) -> list[str]:
    """Every sentence a land-score result says: drivers, penalties, the words of its evidence rows, its gates."""
    out: list[str] = []
    for sub in result["subscores"].values():
        out += [str(s) for s in list(sub.drivers) + list(sub.penalties)]
        for e in sub.evidence or []:
            out += [str(e[part]) for part in ("item", "source", "treatment") if e.get(part)]
            if isinstance(e.get("value"), str):
                out.append(e["value"])
    out += [str(g[1]) for g in result.get("blocking_gates") or []]
    out += [str(e["treatment"]) for e in result.get("missing_data") or [] if e.get("treatment")]
    return out


def sweep_landscore(parcels: int = 1500, seed: int = SEED, root: str = ROOT) -> dict[str, Any]:
    """The land score on drawn parcels, in counties of the spec, under each strategy in turn."""
    _engines(root)
    import landscore
    from landlocation import JOB_CENTERS, LocationInputs
    from landspec import Ownership, Parcel, load
    spec = load(os.path.join(root, "county_rules.yaml"))
    counties = spec["counties"]
    strategies = list(landscore.STRATEGIES)
    # The counties where the development test runs to its sell-out rows, found by one plain tract in each: a draw
    # over all 254 would seldom reach those lines.
    priced = []
    for c in counties:
        probe = Parcel(county=c["name"], gross_acres=6.0, land_value=120000.0, road_frontage_ft=600.0,
                       over_trinity_or_edwards=True)
        try:
            rows = landscore.score(spec, c, probe, strategies[0])["subscores"]["financial"].evidence or []
        except Exception:                                                   # noqa: BLE001  the sweep itself will say
            rows = []
        if any("sell-out" in str(e.get("item")) for e in rows):
            priced.append(c)
    priced = priced or counties
    pf = [(f, _options(f)) for f in dataclasses.fields(Parcel)]
    of = [(f, _options(f)) for f in dataclasses.fields(Ownership)]
    rng = random.Random(seed)
    hits: list[tuple[str, str]] = []
    said = 0

    def pick(opts: list[Any], share: float) -> Any:
        return rng.choice(opts) if rng.random() < share else None

    for i in range(parcels):
        county = rng.choice(priced if rng.random() < 0.35 else counties)
        share = rng.choice((0.4, 0.7, 0.9, 1.0))
        own = Ownership(**{f.name: (rng.choice(o) if rng.random() < share or "None" not in str(f.type) else None)
                           for f, o in of})
        kw: dict[str, Any] = {}
        for f, o in pf:
            kw[f.name] = rng.choice(o) if rng.random() < share or "None" not in str(f.type) else None
        kw["county"], kw["ownership"] = county["name"], own
        kw["location"] = None if rng.random() < 0.2 else LocationInputs(
            lat=pick([30.2, 31.1, 29.5, 0], share), lon=pick([-97.7, -98.4, -99.9, 0], share),
            isochrone_minutes=pick([{next(iter(JOB_CENTERS)): 35.0}, dict.fromkeys(JOB_CENTERS, 60.0), {}], share),
            school_district=pick(["Example ISD", ""], share),
            school_rating=pick(["A", "C", "F", "", "Not Rated"], share),
            broadband_100_20_available=pick([True, False], share), on_growth_corridor=pick([True, False], share),
            frontage_road_class=pick(["state_highway", "fm_road", "county_road", ""], share),
            median_home_value=pick([0, 250000.0, 900000.0], share))
        # A tract of a size and a land value its pro forma takes, most of the time: the cost stack declines a land
        # value outside $500 to $250,000 an acre, and a draw of unrelated numbers seldom falls inside.
        if rng.random() < 0.8:
            kw["gross_acres"] = rng.choice((0.3, 1.0, 2.0, 6.0, 12.0, 40.0, 400.0))
        if kw["gross_acres"] and rng.random() < 0.6:
            kw["land_value"] = kw["gross_acres"] * rng.choice((2000.0, 20000.0, 60000.0))
        if rng.random() < 0.6:
            kw["gcds"] = rng.sample(DISTRICTS, rng.choice((1, 2)))
        if rng.random() < 0.6:
            kw["gcd"] = rng.choice(DISTRICTS)
        try:
            result = landscore.score(spec, county, Parcel(**kw), strategies[i % len(strategies)])
        except Exception as e:                                              # noqa: BLE001  a score that raises is a hit
            hits.append(("raises", f"{type(e).__name__}: {e}"[:200]))
            continue
        for line in _strings(result):
            said += 1
            hits += defects(line)
    return {"fields": len(pf) + len(of), "parcels": parcels, "lines": said, "hits": hits}


def overview_fields(root: str = ROOT) -> dict[str, str]:
    """The fields of a record the portal's site payload carries in its overview, by the overview's own keys: read from
    the payload's source, so a memo swept here is written from the fields the portal gives it."""
    with open(os.path.join(root, "platform", "portal", "app.py"), encoding="utf-8") as fh:
        src = fh.read()
    a = src.index("    overview = {\n")
    src = src[a:src.index("\n    }\n", a)]
    found = dict(re.findall(r'"(\w+)": rec\.get\("([\w.]+)"\)', src))
    if "**elecprovider.overview(rec)" in src:               # what one module reads out of the utility's stamp
        import elecprovider
        found.update(dict.fromkeys(elecprovider.overview({}), "parcel.electric_utility"))
    return found


def nought_for_missing(root: str = ROOT, patterns: tuple[str, ...] = SCANNED) -> dict[str, list[tuple[int, str]]]:
    """The f-string fields that print a nought where a value is missing, `{x or 0:,.1f}`, in the modules scanned: by
    module, (the line its string begins on, the field). A field may be right to (a count that can be nought): the
    scan lists, and the suite holds the list to what was looked at. patterns are the globs scanned:
    the portal's modules, the engines and the video's context builders unless others are given (the ETL readers,
    platform/etl/*.py, since 2026-12-19)."""
    out: dict[str, list[tuple[int, str]]] = {}
    for pattern in patterns:
        for path in sorted(glob.glob(os.path.join(root, pattern))):
            name = os.path.relpath(path, root)
            if os.path.basename(path).startswith(("test_", "smoke_")):
                continue
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if not isinstance(node, ast.JoinedStr):
                    continue
                for v in node.values:
                    if (isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.BoolOp)
                            and isinstance(v.value.op, ast.Or) and isinstance(v.value.values[-1], ast.Constant)
                            and v.value.values[-1].value in (0, 0.0)):
                        out.setdefault(name, []).append((node.lineno, ast.unparse(v.value)))
    return out


def sweep_memo(records: int = 600, seed: int = SEED, root: str = ROOT) -> dict[str, Any]:
    """The memos as rendered, on the readiness sweep's drawn records: the acquisition memo's markdown, which carries
    the analysis, the problems, the diligence list and the next actions, and the property fact memo's, of a site
    payload built as the portal builds it. A line that is the engine's own is the readiness sweep's to read. Every
    hit as (what, the text around it)."""
    _engines(root)
    portal = os.path.join(root, "platform", "portal")
    if portal not in sys.path:
        sys.path.insert(0, portal)
    import criteria
    import memo
    import readiness
    fields = overview_fields(root)
    import elecprovider
    rng = random.Random(seed + 1)                           # what is drawn beside a record, apart from its own draw
    workspace = {"name": "Example workspace"}
    hits: list[tuple[str, str]] = []
    said = 0
    for rec, use in _drawn(records, seed, root):
        for k, options in MEMO_ONLY.items():
            rec[k] = rng.choice(options)
        r = readiness.readiness(dict(rec), use)
        overview = dict({k: rec.get(f) for k, f in fields.items()}, acres=criteria.acres_of(rec),
                        **elecprovider.overview(rec))
        site = {"county": "Example", "apn": "R000", "overview": overview,
                "sections": {k: dict(r["detail"][k], lines={}) for k in memo.COMPONENTS},
                "target": r["target"], "readiness": r["readiness"], "verdict": r["verdict"], "reasons": r["reasons"],
                "coverage": r["coverage"], "weights": r["weights"], "success_probability": r["success_probability"],
                "confirm": r["confirm"], "penalties": r["penalties"], "decisive": r.get("decisive") or [],
                "order": r.get("order") or [], "gates": rng.choice(GATES),
                "card": rng.choice([{}, {"not_measured": ["wetlands"]}]), "acquisition": rng.choice(ACQUISITIONS)}
        own = set(r["confirm"]) | set(r["penalties"])
        for c in r["detail"].values():
            for kind in ("facts", "estimates", "confirm", "penalties"):
                own |= set(c.get(kind) or [])
        try:
            site["analysis"] = memo.analysis(site)
            lines = [_LEAD.sub("", x.strip()) for fn in (memo.markdown, memo.facts_markdown)
                     for x in fn(dict(site), workspace).split("\n")]
        except Exception as e:                                          # noqa: BLE001  a memo that raises is a hit
            hits.append(("raises", f"{type(e).__name__}: {e}"[:200]))
            continue
        for line in lines:
            if line and line not in own:
                said += 1
                hits += defects(line)
    return {"records": records, "lines": said, "hits": hits, "overview": len(fields)}


def sweep_letters(sites: int = 1500, seed: int = SEED, root: str = ROOT) -> dict[str, Any]:
    """The verification letters for drawn sites, against each target use with its load and its need as given, nought
    or under one: every request's question, every line of its letter (and of a letter of each kind drafted by hand),
    and the one-line summary of an answer. Every hit as (what, the text around it)."""
    _engines(root)
    portal = os.path.join(root, "platform", "portal")
    if portal not in sys.path:
        sys.path.insert(0, portal)
    import readiness
    import verify
    values: dict[str, list[Any]] = dict(OVERVIEW, gcd=sorted(readiness.district_rules()) + ["NONE", None])
    uses = list(readiness.TARGETS)
    rng = random.Random(seed)
    hits: list[tuple[str, str]] = []
    said = letters = 0
    for i in range(sites):
        use = uses[i % len(uses)]
        target: dict[str, Any] = dict(readiness.TARGETS[use], use=use)
        if rng.random() < 0.5:
            target["load_mw"] = rng.choice([0.0, 0.5, 7.5, 150.0])
            target["water_afy"] = rng.choice([0.0, 0.001, 0.4, 1.0, 1500.0])
        if rng.random() < 0.1:                                              # a target a caller built by hand
            target = {"label": target["label"]} if rng.random() < 0.5 else {}
        site = {"county": "Example", "apn": "R000", "target": target,
                "overview": {k: rng.choice(v) for k, v in values.items() if rng.random() < 0.85}}
        texts: list[str] = []
        try:
            for req in verify.plan(site):
                letters += 1
                texts += [req["question"]] + req["body"].split("\n")
            for kind in verify.KINDS:                                       # a request of any kind, drafted by hand
                texts += verify.letter(kind, site, "the authority", "a question").split("\n")
            for kind, result in (("power", {"mw": rng.choice([150.0, 7.5, 0.5])}),
                                 (rng.choice(["water", "water_ccn"]), {"afy": rng.choice([1200.0, 0.4, 0.0])})):
                texts.append(verify.summary({"kind": kind, "status": "verified", "authority": "Example",
                                             "result": result}))
        except Exception as e:                                          # noqa: BLE001  a letter that raises is a hit
            hits.append(("raises", f"{type(e).__name__}: {e}"[:200]))
            continue
        for line in texts:
            if line.strip():
                said += 1
                hits += defects(line.strip())
    return {"sites": sites, "letters": letters, "lines": said, "hits": hits}


def self_test(quiet: bool = False) -> int:
    """The tests each kind of defect is told by, on made-up lines."""
    bad = ["main line () 1.1 mi (FRA)", "planned transmission: None, 2.0 mi away", "a  pipeline crosses within 60 m",
           "Temple (, 1,020 MW) 5.6 mi away", "(ERCOT GIS report )", "held at least 1 years — deed dates",
           "1 supply wells with a recorded depth", "1 accounts new within a mile", "× 1 lots; 1 phases of 18 months",
           "held at least 0 years — StratMap vintages", "held under 0 years — deed dates (StratMap rolls)",
           "nearest line is -999,999 kV 0.6 mi away — a distribution feeder",
           "the nearest line is 0 kV — a new tap or substation at transmission voltage is likely",
           "rules cap production at 0.5 acre-ft per contiguous acre a year — 0 acre-ft/yr on this tract's 1 acre",
           "800 acre-ft/yr on 1 acres is 800.00 acre-ft an acre", "a rule that ends with a space .",
           "whether about 1,500 acre-feet a year is permittable on 423 acres over the True: permit class",
           "the nearest substation and along the nearest 345.0 kV line", "a new load of 150.0 MW at the nearest",
           "appraisal account R000, about 0 acres at 0.00000, 0.00000",
           "whether about 0 acre-feet a year is permittable on this tract",
           "150 MW, target energisation year, the nearest — kV line",
           "Open the load-interconnection conversation with the transmission service provider: 0 MW, target",
           "the hosting capacity available for a new load of 0 MW at the nearest substation",
           "Water scores 87/100 against 0 acre-feet a year.", "The weak component is water,  transportation.",
           "The owner of record is an entity holding for at least 0 years.",
           "**ACRE SCORE 57/100 — INVESTIGATE** · 0.0 acres · target data center, 150 MW, 1,500 acre-ft/yr",
           "0.0 acres — mapped polygon · 0.00000, 0.00000", "target land investment, 0 MW, 0 acre-ft/yr"]
    good = ["main line (BNSF) 1.1 mi (FRA)", "planned transmission, 2.0 mi away (ERCOT TPIT 2026-06)",
            "a pipeline (operator unknown) crosses within 60 m — an easement on the plat (RRC)",
            "held at least 1 year — deed dates (StratMap rolls)", "1 supply well with a recorded depth",
            "11 supply wells with a recorded depth", "1 account new within a mile since the earlier roll",
            "inside the city limits of Temple, zoned R-1 (residential)", "no mapped wetland within 500 m (NWI)",
            "the rolls can show under a year of holding — deed dates (StratMap rolls)", "under 0.5 acre of wetland",
            "0 accounts new within a mile since the earlier roll (StratMap vintages, not sales)",
            "nearest line 0.6 mi away, voltage unknown", "a 150 MW load wants 345 kV; the nearest line is 138 kV",
            "cap production at 0.5 acre-ft per contiguous acre a year — 0.50 acre-ft/yr on this tract's 1 acre",
            "at most 10 acre-ft/yr allowed on 20 acres against 800 needed",
            "the document's cover reads \"RULES ... Effective November 18, 2025\", as of 2025-11-18",
            "Hudspeth County UWCD No. 1 permits wells here (TWDB district boundaries)",
            "whether about 1,500 acre-feet a year is permittable on 423 acres over the Trinity aquifer: permit class",
            "along the nearest 345 kV line", "nearest line is 7.0 kV 0.6 mi away — a distribution feeder",
            "appraisal account R000, about 0.40 acres at 30.10000, -97.90000", "capacity for 7.5 MW at the nearest",
            "about 0.40 acre-feet of water a year",
            "150 MW, target energisation year, the nearest 345 kV line", "the nearest transmission line",
            "substation 1.8 mi away (HIFLD); 0 MW in the county with a signed ERCOT interconnection agreement",
            "Example Solar (0 MW proposed) 2.0 mi away (EIA-860)", "Water scores 87/100. Trinity aquifer",
            "The weak components are water, transportation and commercial.",
            "The owner of record is an entity (the rolls can show under a year of holding).",
            "**ACRE SCORE 57/100 — INVESTIGATE** · 0.04 acres · target data center, 150 MW, 1,500 acre-ft/yr",
            "acreage not on the record · coordinates not on the record", "target land investment",
            "0.00 acres is under the 100-acre floor — an assemblage", "20.0 acres · 30.10000, -97.90000"]
    fails = [f"not told: {x}" for x in bad if not defects(x)]
    fails += [f"told of a clean line: {x}" for x in good if defects(x)]
    if not quiet:
        print("engine_sweep self-test " + ("passed" if not fails else "FAILED: " + "; ".join(fails)))
    return len(fails)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--records", type=int, default=1200)
    ap.add_argument("--parcels", type=int, default=1500)
    ap.add_argument("--sites", type=int, default=1500)
    ap.add_argument("--memos", type=int, default=600)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return 1 if self_test() else 0
    rd = sweep_readiness(a.records, a.seed, a.root)
    ls = sweep_landscore(a.parcels, a.seed, a.root)
    lt = sweep_letters(a.sites, a.seed, a.root)
    mm = sweep_memo(a.memos, a.seed, a.root)
    print(f"readiness engine: {rd['fields']} fields, {rd['records']:,} records, {rd['lines']:,} lines, "
          f"{len(rd['hits'])} hits")
    print(f"land score: {ls['fields']} fields, {ls['parcels']:,} parcels, {ls['lines']:,} lines, "
          f"{len(ls['hits'])} hits")
    print(f"verification letters: {lt['sites']:,} sites, {lt['letters']:,} letters, {lt['lines']:,} lines, "
          f"{len(lt['hits'])} hits")
    print(f"memos as rendered: {mm['records']:,} records, {mm['lines']:,} lines, {len(mm['hits'])} hits")
    scan = nought_for_missing(a.root)
    print(f"a nought printed for a missing value: {sum(len(v) for v in scan.values())} fields of the source in "
          f"{len(scan)} modules ({', '.join(f'{os.path.basename(k)} {len(v)}' for k, v in sorted(scan.items()))})")
    seen: set[tuple[str, str]] = set()
    for what, text in rd["hits"] + ls["hits"] + lt["hits"] + mm["hits"]:
        shape = (what, re.sub(r"[\d,.]+", "#", text)[:70])
        if shape not in seen:
            seen.add(shape)
            print(f"  {what}: …{text}…")
    return 1 if rd["hits"] or ls["hits"] or lt["hits"] or mm["hits"] else 0


if __name__ == "__main__":
    sys.exit(main())
