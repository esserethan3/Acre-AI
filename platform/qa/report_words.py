#!/usr/bin/env python3
"""The property report's words, kept and compared: every row, reason and question that it writes of thirteen made-up
tracts from the Gulf to El Paso stands in report_words.txt, with the tracts that say it. Figures, days, the tract's own
county, school districts and the lists of schools, hospitals, fire stations and airports are masked.

The report is read by people who buy land and lay out lots, and nearly every sentence hangs on a branch of its own. The
suite (platform/etl/test_etl.py) holds what the report says now against the file. Two things move a line: a change of
the code, and a refreshed register ("None within 10 miles" becomes "The nearest is …"). Read the lines that differ;
where they are right, write the file anew and let the change carry it. The figures are held by checks of their own.

    python3 platform/qa/report_words.py            # the lines that differ; exit 1 where one does
    python3 platform/qa/report_words.py --write    # the file as the report reads now

It asks no server for anything and takes about a minute.
"""
from __future__ import annotations

import contextlib
import difflib
import io
import os
import re
import sys
from collections.abc import Iterator
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for _p in ("platform/portal", "platform/etl", "platform/bulk", ""):
    if (_d := os.path.join(ROOT, _p)) not in sys.path:
        sys.path.insert(0, _d)
import landspec                                                            # noqa: E402
import pointgrid                                                           # noqa: E402
import propertyline                                                        # noqa: E402
import propertyreport                                                      # noqa: E402
import score_to_db                                                         # noqa: E402

PATH = os.path.join(HERE, "report_words.txt")
DAY = "2026-12-30"
PLACES = {                                                 # county: (lat, lon, acres), each a case of its own
    "Burnet": (30.5866, -98.0940, 640), "Dallas": (32.7767, -96.7970, 40), "Bell": (31.138, -97.699, 640),
    "Hays": (29.98, -98.0, 300), "Anderson": (31.8, -95.65, 800), "Aransas": (28.1, -97.05, 640),
    "Webb": (27.6, -99.3, 2000), "Cameron": (26.2, -97.45, 100), "Nueces": (27.75, -97.75, 200),
    "El Paso": (31.55, -106.1, 5000), "Reeves": (31.2, -103.6, 9000), "Harris": (30.05, -95.75, 12)}
STAMPS = {                                                 # what the statewide passes leave on a record, made up
    "parcel.legal_acres": 652.0, "parcel.soil_unit": "Brackett-Rock outcrop-Real complex, 8 to 30 percent slopes",
    "parcel.septic_suitability": "Very limited", "parcel.dwelling_suitability": "Somewhat limited",
    "parcel.hydrologic_group": "D", "parcel.restrictive_depth_cm": 36, "parcel.landcover_mix": "shrub 91%, pasture 9%",
    "parcel.landcover": "shrub", "parcel.bldg_count": 1, "parcel.bldg_checked_m": 800, "parcel.grid_hv_m": 4200,
    "parcel.grid_hv_kv": 138, "parcel.substation_m": 9100, "parcel.gas_pipeline_m": 0,
    "parcel.gas_pipeline_commodity": "Natural gas", "parcel.pipeline_checked_m": 40000, "parcel.fiber_m": 0,
    "parcel.fiber_provider": "Spectrum", "parcel.fiber_providers": 1, "parcel.fiber_down_mbps": 940,
    "parcel.fiber_checked_m": 3000, "parcel.stream_name": "Chalk Knob Branch", "parcel.stream_m": 420,
    "parcel.whp_class": "Low", "parcel.whp_checked": 1, "parcel.rock_formation": "Glen Rose Limestone",
    "parcel.lithology": "Limestone", "parcel.protected_area": "NONE", "parcel.sfha_fraction": 0.25,
    "parcel.flood_zones_checked": 1, "parcel.floodway_fraction": 0.0, "parcel.avg_slope_pct": 9.4,
    "parcel.land_value": 2019887.0, "parcel.improvement_value": 55302.0, "parcel.state_land_use": "D1,D2",
    "parcel.nearest_road": "FM 2657", "parcel.nearest_road_m": 120, "parcel.road_checked_m": 3000,
    "parcel.txdot_project": "NONE", "parcel.wetland_m": 90, "parcel.wetland_checked_m": 1000,
    "parcel.electric_utility": "Pedernales Electric Coop, Inc", "parcel.electric_utility_type": "cooperative"}
MEASURED = "measured"                                      # the sample tract of December 29, inside its own line
SAMPLE = ("Burnet", 30.5866, -98.0940, 3870.834)


def _taken(key: str, acres: float) -> dict:
    return {"key": key, "label": key, "acres": acres, "added_acres": acres, "share": acres / 3870.8}


GEO = {                                                    # (what platform/portal/geometry.py answers of it)
    "gross_acres": 3870.8, "net_developable_acres": 1934.9, "net_share": 0.49987, "unmeasured": [],
    "constraints": [_taken("sfha", 31.2), _taken("wetlands", 6.0), _taken("steep", 1913.0), _taken("transmission", 0.0),
                    _taken("pipelines", 0.0)],
    "crossings": [], "frontage": [{"system": "FM", "name": "RM 1174", "ft": 13503.0, "m": 4115.7}],
    "frontage_m": 4115.7, "frontage_share": 0.13, "net_pieces": 9, "net_largest_piece_acres": 900.0}


def square(lat: float, lon: float, acres: float, **more) -> dict:
    """A record with a square outline of so many acres about a place."""
    kx, ky = pointgrid.local_m_per_deg(lat)
    h = (acres * propertyline.SQM_PER_ACRE) ** 0.5 / 2
    ring = [[lon + x / kx, lat + y / ky] for x, y in ((-h, -h), (-h, h), (h, h), (h, -h), (-h, -h))]
    return {"location.lat": lat, "location.lon": lon, "parcel.gross_acres": float(acres), "rings": [ring], **more}


@contextlib.contextmanager
def on_the_day() -> Iterator[None]:
    """The county rules as old as they were on DAY: a county whose reading has lapsed since then moves no word."""
    with mock.patch.object(landspec, "TODAY", landspec.date.fromisoformat(DAY)), \
            mock.patch.dict((score_to_db.county_for.__defaults__ or ({},))[0], clear=True):
        yield


def record(county: str, **more) -> dict:
    """The made-up record of one of PLACES. Three carry the passes' stamps; Webb's soil is deep, and its runoff group
    is left open."""
    rec = square(*PLACES[county], **(STAMPS if county in ("Burnet", "Webb", "Aransas") else {}), **more)
    return rec | ({"parcel.hydrologic_group": None, "parcel.restrictive_depth_cm": 150} if county == "Webb" else {})


def said(r: propertyreport.Report) -> Iterator[tuple[str, str]]:
    """Every text of a report with its place in it, but for the full record at its end (the site lines' own words)."""
    yield "The short version", r.short
    yield from (("What helps", x) for x in r.helps)
    yield from (("What hurts", x) for x in r.hurts)
    for t in [r.lots] if r.lots else []:
        yield from (("Lots", " | ".join(map(str, row))) for row in [t.head, *t.rows])
        yield "Lots", t.note
    yield from ((f"Call: {who}", what) for who, what in r.calls)
    for s in r.sections:
        yield s.title, s.means
        for x in s.parts:
            if isinstance(x, propertyreport.Row):
                yield f"{s.title} / {x.item}", f"{x.says} [{x.source}]"
            elif isinstance(x, propertyreport.Table):
                yield from ((f"{s.title} / {x.title}", " | ".join(map(str, row))) for row in [x.head, *x.rows])
                yield f"{s.title} / {x.title}", x.note
            else:
                yield s.title, str(x)
    yield from ((f"Not known: {a}", b) for a, b in r.unknown)
    yield from ((f"Rule: {a}", b) for a, b in r.links)
    yield from (("The full record", a) for a, _line in r.more)


_NUMBER = re.compile(r"\d(?:[\d,.]*\d)?|\b(?:one|two|three|four|five|six|seven|eight|nine)\b", re.I)
_DATE = re.compile(rf"(?:{'|'.join(re.escape(m) for m in propertyreport.MONTHS)}) #(?:, #)?")
_NAMES = re.compile(r"(?<=: )[^,:]+(?= \((?:under )?#\))|(?<=\), )[^,:]+(?= \((?:under )?#\))")
NAMED = ("Nearest schools", "Hospitals", "Fire stations", "Airports")


def masked(text: str, place: str = "", county: str = "") -> str:
    """A text without its figures, its days and the names that a register alone answers for: '# acres on the # tax
    roll', 'ITS County pumped # acre-feet'."""
    s = _DATE.sub("DAY", _NUMBER.sub("#", text.replace(f"{county} County", "ITS County") if county else text))
    s = re.sub(r"(?:[A-Z][\w-]*\.? )+C?ISD\b", "ITS ISD", s)
    if place.endswith(NAMED):
        s = _NAMES.sub("A PLACE", s)
    if place.endswith("Vehicles a day"):                   # (a street, but not 'RM #' or 'A local road')
        s = re.sub(r"^(?!Counting|TxDOT|A local|A toll)[^#|]+(?= \|)", "A STREET", s)
    return " ".join(s.split())


def lines(reports: dict[str, propertyreport.Report]) -> list[str]:
    """The file's lines: each place in a report once, and under it each thing said there with the tracts that say it."""
    places: dict[str, dict[str, list[str]]] = {}
    for name, r in reports.items():
        own = SAMPLE[0] if name == MEASURED else name
        for place, text in said(r):
            if text:
                texts = places.setdefault(place.replace(f"{own} County", "ITS County"), {})
                at = texts.setdefault(masked(text, place, own), [])
                at += [name] if name not in at else []
    out = []
    for place, texts in places.items():
        out += [f"## {place}", *(f"{'all' if len(names) == len(reports) else ', '.join(names)}: {text}"
                                 for text, names in texts.items())]
    return out


def differ(now: list[str], path: str = PATH) -> list[str]:
    """The lines that only the file has ('- …') and that only the reports say ('+ …'), each after its place. A row
    that has moved is told as both."""
    with open(path, encoding="utf-8") as f:
        kept = [x for x in f.read().split("\n") if x and not x.startswith("# ")]
    was, new = [], []
    for xs, out in ((kept, was), (now, new)):
        at = ""
        for x in xs:
            at = x[3:] if x.startswith("## ") else at
            out.append(f"{at} | {x}" if x != f"## {at}" else x)
    out = []
    for tag, i, j, m, n in difflib.SequenceMatcher(None, was, new, autojunk=False).get_opcodes():
        out += [*(f"- {x}" for x in was[i:j]), *(f"+ {x}" for x in new[m:n])] if tag != "equal" else []
    return out


def reports() -> dict[str, propertyreport.Report]:
    with on_the_day(), contextlib.redirect_stdout(io.StringIO()):
        out = {c: propertyreport.build(record(c), c, "R-1", today=DAY, more=c == "Burnet") for c in PLACES}
        out[MEASURED] = propertyreport.build(square(*SAMPLE[1:]), SAMPLE[0], "R-1", GEO, today=DAY, more=False)
    return out


HEAD = ("# What the property report says of thirteen made-up tracts, its figures and days masked. Written by\n"
        "# platform/qa/report_words.py --write, whose head tells when; held by platform/etl/test_etl.py.\n")


def main(argv: list[str]) -> int:
    now = lines(reports())
    if "--write" in argv:
        with open(PATH, "w", encoding="utf-8") as f:
            f.write(HEAD + "\n".join(now) + "\n")
        print(f"{len(now)} lines written to {os.path.relpath(PATH, ROOT)}")
        return 0
    off = differ(now)
    print("\n".join(off) or f"as kept: {len(now)} lines")
    return 1 if off else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
