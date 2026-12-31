"""The property report: one tract, everything these files say of it, in words that a person outside the trade can read.

    python3 platform/portal/propertyreport.py --county Burnet --apn 12345 --out report.html
    python3 platform/portal/propertyreport.py --county Burnet --apn 12345 --out report.md --short

    geo = propertyreport.lay(rec, "Burnet", "12345")       # the outline and the measurement the portal keeps of it
    report = propertyreport.build(rec, "Burnet", "12345", geo, (con, propertyreport.files_near(folder, rec)))
    propertyreport.html(report)
    propertyreport.markdown(report)

WHERE IT COMES FROM. On 2026-12-29 a sample was made by hand for a land developer who had never seen the platform: 18
pages on one tract, a short version first, then a section for each question a subdivision raises, each opening with what
it means. This module writes that report for any tract. The memo (memo.py) stays what it is, a record of the analysis
for a committee; the site page stays the place to work.

WHAT IT PROMISES ITS READER
  * Plain words. A section opens with "What it means", chosen by rule from the facts below it.
  * Figures from the tract's own line, over the whole tract (tractfacts.py): "72 and 28 percent" where a site line
    names the one school district at the centroid.
  * A source and the month it was read behind every row.
  * No score, no price, no owner's name. The appraisal district's values are told as what they are.
  * What is not held is named (the last section but one), never passed over in silence.
  * Nothing is left out: a site line (sitelines.LINES) that no row here tells stands in the appendix in its own words.

A row belongs to the facts it is made of. Where one is not on file, the row is not there, and `unknown` says what a
person has to ask. Nothing here reads the network or stamps a record, and no score reads this.
"""
from __future__ import annotations

import argparse
import dataclasses
import functools
import html as _h
import json
import math
import os
import re
import sys
from typing import Any, NamedTuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path += [p for p in (ROOT, os.path.join(ROOT, "platform", "etl"), os.path.join(ROOT, "platform", "bulk"), HERE)
             if p not in sys.path]
import evidence                                                            # noqa: E402
import present                                                             # noqa: E402
import propertyline                                                        # noqa: E402
import tractfacts                                                          # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402
from propertyline import FT_PER_M, Kind                                    # noqa: E402

LOT_SIZES = (0.5, 1.0, 2.0, 5.0, 10.0)                     # acres: the rows of the lot table
STREET_FT = 60.0                                           # the strip a street takes, where no county rule is read
FOOT = "Acre AI property report. Public records, not a survey, title opinion or engineering study."

# the State rules a section states in its own words, each with its passage on file; "on" is what the last page calls it
LGC, TAC = "https://tcss.legis.texas.gov/resources/LG/htm/LG.", \
    "https://www.law.cornell.edu/regulations/texas/30-Tex-Admin-Code-SS-"
RULES = {
    "platting": {"on": "When a plat is needed", "cite": "Local Government Code 232.0015", "url": LGC + "232.htm",
                 "excerpt": "sources/state/lgc-232.0015.excerpt.txt"},
    "border": {"on": "Home lots near the border", "cite": "Local Government Code ch. 232, subchapters B and G",
               "url": LGC + "232.htm",
               "excerpt": "sources/state/lgc-232.022-home-lots-near-the-border.excerpt.txt"},
    "deadline": {"on": "How fast a county must act", "cite": "Local Government Code 232.0025", "url": LGC + "232.htm",
                 "excerpt": "sources/state/lgc-232.0025.excerpt.txt"},
    "proof": {"on": "Proof of groundwater for a plat", "cite": "Local Government Code 232.0032",
              "url": LGC + "232.htm", "excerpt": "sources/state/lgc-232.0032-and-212.0101.excerpt.txt"},
    "city_proof": {"on": "Proof of groundwater for a city plat", "cite": "Local Government Code 212.0101",
                   "url": LGC + "212.htm", "excerpt": "sources/state/lgc-232.0032-and-212.0101.excerpt.txt"},
    "bond": {"on": "Bonds for roads", "cite": "Local Government Code 232.004", "url": LGC + "232.htm",
             "excerpt": "sources/state/lgc-232.004.excerpt.txt"},
    "vesting": {"on": "Which rules hold for a project", "cite": "Local Government Code ch. 245",
                "url": LGC + "245.htm", "excerpt": "sources/state/lgc-245.excerpt.txt"},
    "wells": {"on": "Wells that need no permit", "cite": "Water Code 36.117",
              "url": "https://tcss.legis.texas.gov/resources/WA/htm/WA.36.htm",
              "excerpt": "sources/state/wa-36.117-36.122-and-36.205.excerpt.txt"},
    "no_certificate": {"on": "Who can serve water without a certificate", "cite": "Water Code 13.242",
                       "url": "https://tcss.legis.texas.gov/resources/WA/htm/WA.13.htm",
                       "excerpt": "sources/state/wa-13.242-who-needs-a-certificate.excerpt.txt"},
    "harris": {"on": "Wells in the Harris-Galveston Subsidence District",
               "cite": "Special District Local Laws Code 8801.151 and 8801.152",
               "url": "https://tcss.legis.texas.gov/resources/SD/htm/SD.8801.htm",
               "excerpt": "sources/state/sd-8801.152-harris-galveston-wells.excerpt.txt"},
    "fort_bend": {"on": "Wells in the Fort Bend Subsidence District",
                  "cite": "Special District Local Laws Code 8834.201 and 8834.202",
                  "url": "https://tcss.legis.texas.gov/resources/SD/htm/SD.8834.htm",
                  "excerpt": "sources/state/sd-8834.202-fort-bend-wells.excerpt.txt"},
    "septic_lot": {"on": "Smallest lot for a septic system", "cite": "30 TAC 285.4", "url": TAC + "285-4",
                   "excerpt": "sources/state/30-tac-285.4.excerpt.txt"},
    "septic_test": {"on": "Testing a septic site", "cite": "30 TAC 285.30", "url": TAC + "285-30",
                    "excerpt": "sources/state/30-tac-285.30-site-evaluation.excerpt.txt"},
    "drainfield": {"on": "Septic drainfields", "cite": "30 TAC 285.33", "url": TAC + "285-33",
                   "excerpt": "sources/state/30-tac-285.33-drainfields.excerpt.txt"},
    "shared_wells": {"on": "What a shared water system needs", "cite": "30 TAC 290.45", "url": TAC + "290-45",
                     "excerpt": "sources/state/30-tac-290.45-system-capacity.excerpt.txt"},
    "rollback": {"on": "Taxes when farm land changes use", "cite": "Tax Code 23.55",
                 "url": "https://tcss.legis.texas.gov/resources/TX/htm/TX.23.htm",
                 "excerpt": "sources/state/tx-23.55-rollback.excerpt.txt"},
}


# ----------------------------------------------------------- what it is made of --

class Row(NamedTuple):
    item: str
    says: str
    source: str = ""


class Table(NamedTuple):
    title: str
    head: tuple
    rows: list
    note: str = ""
    mark: int | None = None                                # the row that the reader's eye should find


class Section(NamedTuple):
    title: str
    means: str
    parts: list                                            # Row, Table and str, in their order


@dataclasses.dataclass
class Report:
    title: str
    place: str
    made: str
    terms: list[str]                                       # what "the edge" and "the middle" are here
    short: str
    lots: Table | None
    helps: list[str]
    hurts: list[str]
    calls: list[tuple[str, str]]
    sections: list[Section]
    unknown: list[tuple[str, str]]
    links: list[tuple[str, str]]
    more: list[tuple[str, str]]                            # the site lines no row tells: (what it is on, the line)


# ------------------------------------------------------------------- the words --

def num(v) -> float | None:
    return propertyline._num(v)


def n(v: float) -> str:
    """'3,870.8', '1,455', '0.44'."""
    s = f"{v:,.1f}" if abs(v) >= 10 else f"{v:,.2f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def acres(v: float) -> str:
    return ("half an acre" if v == 0.5 else "a quarter of an acre" if v == 0.25 else "1 acre" if n(v) == "1" else
            f"{n(v)} acres")


def about(v: float) -> str:
    return acres(round(v) if v >= 10 else round(v, 1) if v >= 1 else round(v, 2))


def way(m: float) -> str:
    """'160 feet', '0.4 mile', '1 mile', '7.2 miles'."""
    if m * FT_PER_M < 1000:
        return f"{max(round(m * FT_PER_M, -1), 10):,.0f} feet"
    mi = f"{m / MILE_M:,.1f}".removesuffix(".0")
    return f"{mi} mile" if m / MILE_M < 1.05 else f"{mi} miles"


def pct(x: float) -> str:
    v = 100 * x
    return ("100 percent" if v >= 99.95 else "less than 0.1 percent" if v < 0.1 else
            f"{v:.1f}".removesuffix(".0") + " percent")


def miles(rows) -> str:
    """'Lago Vista (6.3), SH 71 (7.2)': names with their miles, of (name, metres)."""
    return ", ".join(f"{name} ({_mi1(m)})" for name, m in rows)


def listed(items: list[str], word: str = "and") -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} {items[-1]}" if items else ""


SMALL = ("none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def few(k: int) -> str:
    """'two', '15', 'none': a count that stands alone."""
    return SMALL[k] if 0 <= k < len(SMALL) else f"{k:,}"


def some(k: int, one: str, many: str | None = None) -> str:
    """'one parcel', '70 parcels', 'no parcels'."""
    return f"{few(k) if k else 'no'} {one if k == 1 else many or one + 's'}"


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def feet(k: float) -> str:
    """'one foot', '10 feet'."""
    return "one foot" if k == 1 else f"{k:g} feet"


MONTHS = ("Jan.", "Feb.", "March", "April", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec.")


def month(day) -> str:
    """'Nov. 2026' of '2026-11-07'."""
    m = re.match(r"(\d{4})-?(\d{2})", str(day or ""))
    return f"{MONTHS[int(m.group(2)) - 1]} {m.group(1)}" if m else ""


def date(day) -> str:
    """'Nov. 7, 2026'."""
    m = re.match(r"(\d{4})-?(\d{2})-?(\d{2})", str(day or ""))
    return f"{MONTHS[int(m.group(2)) - 1]} {int(m.group(3))}, {m.group(1)}" if m else str(day or "")


@functools.lru_cache(maxsize=None)
def _built(rel: str) -> str | None:
    """The day a store says of itself that it was read; None where it says none (a file's own date on this host is that
    of its copying)."""
    d = evidence._store_dates(rel)
    return d["built"] if str(d.get("basis") or "").startswith("the store's own") else None


def src(who: str, rel: str | None = None, day=None) -> str:
    """'TCEQ, read Nov. 2026'."""
    m = month(day or (_built(rel) if rel else None))
    return f"{who}, read {m}" if m else who


def layer(name: str) -> str:
    return f"data/overlays/{name}.meta.json"


def facility(name: str) -> str:
    return f"data/facilities/{name}.meta.json"


# -------------------------------------------------------------------- one tract --

class Facts:
    """One tract as the sections read it, and what they leave for the first page and the last."""

    def __init__(self, rec: dict, county: str, apn: str, geo: dict | None, index, today: str):
        self.rec = {**rec, "parcel.county": rec.get("parcel.county") or county}
        self.county, self.apn, self.today = county, str(apn), today
        t = propertyline.tract(self.rec)
        if t is None:
            raise ValueError("no position is on file for this tract, so nothing around it can be measured")
        self.t: dict = t
        self.geo = geo if geo and geo.get("net_developable_acres") is not None else None
        self.index = index
        self.helps: list[tuple[int, str]] = []
        self.hurts: list[tuple[int, str]] = []
        self.calls: list[tuple[int, str, str]] = []
        self.unknown: list[tuple[str, str]] = []
        self.links: dict[str, str] = {}
        self.limits: dict[str, None] = {}                  # 'water', 'septic', 'slope': the short version's own words
        self.adds: dict[str, None] = {}                    # 'long road frontage': what the tract has going for it
        self.full: list[tuple[str, str]] = []              # passages a row shortened, whole in the appendix
        self.told: set[str] = set()                        # the site lines whose facts a row tells
        self.roll = num(self.rec.get("parcel.legal_acres")) or None
        self.acres = (num(self.rec.get("parcel.acquisition_acres")) or num(self.rec.get("parcel.gross_acres"))
                      or t["drawn"] or 0.0)
        self.cities = self.areas("cities", 25, "NAME")
        self.in_city = [a for a in self.cities if a.share >= 0.001]
        self.city_share = sum(a.share for a in self.in_city)
        self.town: str | None = self.in_city[0].p["NAME"] if self.in_city and self.in_city[0].share > 0.5 else None
        self.water = [a for a in self.areas("ccn_water", 1, "CCN_NO")]
        self.sewer = [a for a in self.areas("ccn_sewer", 1, "CCN_NO")]
        self.districts = [a for a in self.areas("gcd", 0, "SHORTNAM") if a.share >= 0.001]
        import landspec
        import score_to_db
        import strategyscore
        self.spec = strategyscore._spec()
        self.cty, self.provisional = score_to_db.county_for(self.spec, county)
        self.parcel = score_to_db.build_parcel(strategyscore.row_of(county, self.apn, self.rec))
        self.lapsed = landspec.read_on(self.cty["_lapsed"]) if self.cty.get("_lapsed") else None
        self.basis = _basis(self.cty, self.provisional)
        self.platting: dict = self.cty.get("platting") or {}
        self.road: str | None = None                       # the road it fronts longest (the_roads)
        self.typical: float | None = None                  # gallons a minute of a typical well nearby (the_wells)
        self.lots: Lots = lots(self)

    def areas(self, name: str, miles: float = 0.0, key: str | None = None) -> list[tractfacts.Area]:
        return tractfacts.areas(self.t, name, miles, key)

    def v(self, field: str) -> str | None:
        """A stamped name, None where none is on file or the pass looked and found none ("NONE")."""
        v = self.rec.get("parcel." + field)
        return str(v) if v not in (None, "", "NONE") else None

    def looked(self, field: str) -> bool:
        return self.rec.get("parcel." + field) is not None

    def num(self, field: str) -> float | None:
        return num(self.rec.get("parcel." + field))

    def near(self, key: str, miles: float) -> tuple[list, list] | None:
        """A register's rows on the tract and beside it (propertyline.py), None where the register is not held."""
        found = propertyline.search(self.t, (Kind(key, "", "", miles),))
        return (found[0]["on"], found[0]["near"]) if found else None

    @functools.cached_property
    def district(self) -> tractfacts.Area | None:
        """The live water district (a MUD and its like) that covers half of the tract or more."""
        return next((a for a in self.areas("water_districts", 5, "DISTRICT_ID") if a.share >= 0.5
                     and a.p.get("TYPE") in ("MUD", "SUD", "FWSD") and a.p.get("STATUS") == "A"), None)

    @functools.cached_property
    def system(self) -> tractfacts.Area | None:
        """The public water system whose mapped service area covers half of the tract or more."""
        return next((a for a in self.areas("pws_areas", 1, "PWSID") if a.share >= 0.5), None)

    @functools.cached_property
    def serves(self) -> str | None:
        """Who can serve water here without a certificate, the one with lines on the map first."""
        return who(self.system) if self.system else self.town or (self.district.p["NAME"] if self.district else None)

    @functools.cached_property
    def edwards(self) -> tuple[dict, dict, float] | None:
        """The State's plan for work over the Edwards Aquifer: the record as edwardsplan.py reads it, its answer, and
        the share of the tract in that zone. By the tract's own line, for a record's stamp is the zone at its center:
        80 percent of one real tract lies in the recharge zone, and its center outside it."""
        import edwardsplan
        zones = [a for a in self.areas("edwards_zones", 0, "TYPE") if a.share >= 0.02]
        for word in ("Recharge", "Contributing"):          # (the stricter rules first)
            for a in zones:
                rec = {**self.rec, "parcel.edwards_zone": a.p["TYPE"]}
                if word in str(a.p["TYPE"]) and (e := edwardsplan.at(rec)):
                    return rec, e, a.share
        return None

    def tell(self, *lines: str) -> None:
        self.told.update(lines)

    def helped(self, weight: int, text: str) -> None:
        self.helps.append((weight, text))

    def hurt(self, weight: int, text: str) -> None:
        self.hurts.append((weight, text))

    def call(self, order: int, who: str, what: str) -> None:
        self.calls.append((order, who, what))

    def ask(self, what: str, why: str) -> None:
        self.unknown.append((what, why))

    def link(self, what: str, url: str | None) -> None:
        if url:
            self.links.setdefault(what, url)

    def law(self, key: str) -> str:
        """The rule as a source column names it, its address kept for the last page."""
        self.link(f"{RULES[key]['on']}, {RULES[key]['cite']}", RULES[key]["url"])
        return RULES[key]["cite"]

    def terms(self) -> list[str]:
        """What the distances of this report run from."""
        if self.t["basis"] == "outline":
            return ["Distances are straight lines. “The edge” is the property line, and “the middle” is "
                    "the center of the tract."]
        if self.t["basis"] == "circle":
            return ["We don't hold this tract's boundary. “The edge” is the edge of a circle of its acres around "
                    "the middle, so distances are rough. They are straight lines."]
        return ["We hold only a map point for this tract and no acreage. Distances are straight lines from that point, "
                "so “the edge” and “the middle” are the same place here."]


# ---------------------------------------------------------- how many lots fit on it --

class Lots(NamedTuple):
    held: str | None                                       # why no count is made, in words
    net: float                                             # the acres counted on
    measured: bool                                         # whether they were measured inside the line
    well: float | None                                     # the smallest lot with a well and a septic system of its own
    public: float | None                                   # and with public water and a septic system
    district: str | None                                   # the groundwater district whose figure the first is
    county_well: float | None                              # what the county itself asks for a lot with a well
    read: str | None                                       # the day the county's rules were read, None where never
    rows: list                                             # (acres, lots, miles of street, what the rules say)


WELL, PUBLIC = "individual_well", "public_water_ccn"


def _basis(cty: dict, provisional: bool) -> str:
    """What a county's lot sizes stand on here: 'read' (the county's own papers), 'reported' (a study that read them) or
    'state' (the State's minimums, since nobody has read the county's own)."""
    kinds = {((r.get("min_lot_acres") or {}).get("provenance") or {}).get("source_type")
             for r in cty.get("lot_size_rules") or []}
    if provisional or not kinds:
        return "state"
    if "research_report" in kinds:
        return "reported"
    own = (cty.get("platting") or {}).get("document_title") or kinds & {"primary_ordinance", "primary_agency"}
    return "read" if own else "state"


def lots(f: Facts) -> Lots:
    """The lot counts of the first page. The minimums are the engine's own (landspec.yield_bound), the arithmetic the
    portal's (present._lots_on): this only puts them in words."""
    import landspec
    spec, cty, parcel, lapsed = f.spec, f.cty, f.parcel, f.lapsed
    flood = f.num("sfha_fraction") or 0.0
    whole = f.t["drawn"] or f.acres
    net = float(f.geo["net_developable_acres"]) if f.geo else whole * (1 - min(max(flood, 0.0), 1.0))
    own = [r for r in landspec.lot_rules_at(cty, parcel) if not r.get("district")
           and r.get("water_source") in ("any", WELL) and r.get("sewer_source") in (None, "any", "ossf_septic")
           and (r.get("min_lot_acres") or {}).get("value") is not None]
    county_well = max((float(r["min_lot_acres"]["value"]) for r in own), default=None)
    read = max((str(landspec.read_on((r.get("min_lot_acres") or {}).get("provenance") or {}) or "")
                for r in cty.get("lot_size_rules") or []), default="") if f.basis == "read" else None
    yb = {w: landspec.yield_bound(spec, cty, dataclasses.replace(parcel, water_strategy=w,
                                                                 sewer_strategy="ossf_septic"))
          for w in (WELL, PUBLIC)}
    floor = {w: max(y["county_floor_ac"] or 0.0, y["state_floor_ac"]) for w, y in yb.items()}
    least = {w: max(y["min_buildable_lot_ac"] or floor[w], y["state_floor_ac"]) for w, y in yb.items()}
    held = None
    if f.city_share > 0.5:
        names = [a.p["NAME"] for a in f.in_city]
        held = (f"{listed(names)} {'decides' if len(names) == 1 else 'decide'} how small a lot can be, and we don't "
                f"hold {'its' if len(names) == 1 else 'their'} rules")
    elif lapsed:
        held = f"we last read {f.county} County's lot rules on {date(lapsed)}, too long ago to count lots by them"
    district = yb[WELL]["floor_district"]
    served = [a for a in f.water if a.share >= 0.02]
    bring = (f"{who(served[0])} has the duty to serve "
             f"{'all' if served[0].share > 0.999 else pct(served[0].share)} of the tract." if served
             else "No company has to bring it.")
    rows = []
    for size in LOT_SIZES if not held else ():
        path = WELL if size >= least[WELL] else PUBLIC if size >= least[PUBLIC] else None
        if path is None:
            continue
        most = landspec.most_lots(yb[path], size)
        got = present._lots_on(net, size, STREET_FT, most)
        if got is None:
            continue
        if path == PUBLIC:
            says = ("The county says yes with a well and septic. The groundwater district says no. "
                    "With public water it works." if district and county_well is not None and size >= county_well else
                    f"Only with public water. {bring}")
        else:
            says = {"read": "Meets the rules with a well and septic on every lot.",
                    "reported": f"Meets the minimum that a study gives for {f.county} County, "
                                "whose rules we haven't read.",
                    "state": f"Meets the State's minimum. We haven't read {f.county} County's own."}[f.basis]
        if most is not None:
            says += f" The rules cap how many lots one plat can have: {most:,}."
        if size == LOT_SIZES[-1] and not held:
            says += " Lots over 10 acres with no new road need no plat at all."
        # the street that these lots take: the count itself sets more ground aside, the street of the lots before it
        street = got["street_centreline_lf"] if got["lots"] == most else got["lots"] * 180.0 * math.sqrt(size)
        rows.append((size, got["lots"], street / 5280, says))
    return Lots(held, net, f.geo is not None, floor[WELL], floor[PUBLIC], district, county_well, read, rows)


def who(a: tractfacts.Area) -> str:
    """A utility's or a system's name as a sentence writes it: the maps write capitals."""
    return spell(str(a.p.get("UTILITY") or a.p.get("NAME") or "a company"))


KEEP = {"WSC", "SUD", "MUD", "WCID", "FWSD", "LLC", "ISD", "UD", "PUD", "LCRA", "GCD", "LP", "II", "III", "IV",
        "MHP", "RV", "HOA", "POA", "DART", "UPRR", "BNSF", "NTTA"}
LITTLE = {"OF", "THE", "AND", "AT", "IN", "ON", "FOR"}
SHORT = {"AL", "CO", "CT", "CY", "DE", "DR", "DU", "ED", "EL", "FE", "FT", "HI", "JO", "JR", "LA", "LN", "MR", "MT",
         "NO", "RD", "ST"}                                  # (no initials)


def spell(name: str) -> str:
    """'City of Quitman' of 'CITY OF QUITMAN': a register's capitals as a sentence writes them, its short names as they
    stand."""
    words = re.sub(r"\bCO\b\.?(?= (?:MUD|WCID|FWSD|SUD|UD)\b)", "COUNTY", name).split()
    if not name.isupper():
        return " ".join(words)
    return " ".join(w.lower() if w in LITTLE and i or re.fullmatch(r"\d+(?:ST|ND|RD|TH)", w) else
                    "Mud" if w == "MUD" and words[i + 1:i + 2] in (["CREEK"], ["BRANCH"], ["SLOUGH"], ["BAYOU"]) else
                    w if w.strip(",.") in KEEP
                    or re.fullmatch(r"[A-Z]{1,2}\.?|\S*\d\S*", w) and w not in LITTLE | SHORT
                    else "-".join(x[:1] + x[1:].lower() for x in w.split("-")) for i, w in enumerate(words))


# ------------------------------------------------------- the sections, one by one --

class Parts(list):
    """A section's parts as it is written: a row without words is no row."""

    def row(self, item: str, says: str | None, source: str = "") -> None:
        if says:
            self.append(Row(item, cap(says), source))


SURVEY = "Neither one is a survey."
STATE_CODES = {"A": "homes", "B": "apartments", "C": "vacant lots", "D1": "open-space land taxed on what it can grow",
               "D2": "farm and ranch buildings on open-space land",
               "E": "rural land not taxed as open space, and its buildings",
               "F": "business property", "G": "oil, gas and minerals", "J": "utilities", "L": "business equipment",
               "M": "mobile homes", "O": "lots a developer still holds", "X": "property that pays no tax"}


def _side(f: Facts) -> str:
    """'southeast Burnet County': the third of the county's box that the middle lies in."""
    import county_shapes
    c = county_shapes.shapes().get(f.county)
    if c is None or not f.t["lat"]:
        return f"{f.county} County"
    ns = (f.t["lat"] - c.miny) / (c.maxy - c.miny)
    ew = (f.t["lon"] - c.minx) / (c.maxx - c.minx)
    word = (("north" if ns > 2 / 3 else "south" if ns < 1 / 3 else "")
            + ("east" if ew > 2 / 3 else "west" if ew < 1 / 3 else ""))
    return f"{word or 'central'} {f.county} County"


def _rank(f: Facts) -> int | None:
    """Where the tract stands among the county's by its acres, None without the index."""
    if not f.index or not f.index[1]:
        return None
    con, files = f.index
    mine = [p for p in files if os.path.splitext(os.path.basename(p))[0].lower() == f.county.lower()]
    if not mine or not f.num("gross_acres"):
        return None
    return 1 + int(con.execute('select count(*) from read_parquet(?) where "parcel.gross_acres" > ? and apn <> ?',
                               (mine[0], f.num("gross_acres"), f.apn)).fetchone()[0])


def the_tract(f: Facts) -> Section:
    p, t = Parts(), f.t
    year = f" {t['year']}" if t.get("year") else ""
    drawn = t["drawn"] if t["basis"] == "outline" else None
    roll = src(f"State parcel files,{year}" if year else "State parcel files")
    size = f"{acres(f.roll)} on the{year} tax roll." if f.roll else ""
    if drawn:
        size += f" {n(drawn)} acres measured on the county's drawn outline"
        size += f", {pct(abs(drawn - f.roll) / f.roll)} apart. {SURVEY}" if f.roll else ". That is not a survey."
    elif not f.roll and f.acres:
        size = f"{n(f.acres)} acres on the State's parcel files. That is not a survey."
    p.row("Size", size.strip() or None, roll + ("; our measurement" if drawn else ""))
    if drawn:
        pieces = len(getattr(t["shape"], "geoms", [t["shape"]]))
        p.row("Shape", f"{cap(some(pieces, 'piece'))}. The boundary runs {way(t['shape'].length)}.", "Same")
        if f.roll and abs(drawn - f.roll) > 0.05 * f.roll:
            f.hurt(4, f"The tax roll says {acres(f.roll)} and the county's map draws {n(drawn)}. Get a survey before "
                      "you agree on a price per acre.")
    p.row("County account", f"{f.apn} at the {f.county} County appraisal district.", "Same" if size or drawn else roll)
    west = f"{t['lon']:.4f}".replace("-", "−")
    near = [a for a in f.cities if a.share < 0.001]
    far = f.areas("cities", 100, "NAME")
    p.row("Where", f"{_side(f)}. Center point {t['lat']:.4f}, {west}.", "Same")
    towns = near[:6]
    for people in (50_000, 250_000):                       # and the nearest city of size, where none of the six is one
        big = next((a for a in far if (num(a.p.get("POP2020")) or 0) >= people), None)
        if big and big.p["NAME"] not in {a.p["NAME"] for a in towns + f.in_city}:
            towns.append(big)
    if not near:                                           # the nearest there is, whatever its size
        first = [a for a in far if a.share < 0.001][:1]
        towns = first + [a for a in towns if a not in first]
    if not near and not f.in_city:
        f.hurt(4, "No town within 25 miles.")
    p.row("Nearest towns", ("" if near else "No other within 25 miles. " if f.in_city else "None within 25 miles. ")
          + f"Miles from the edge of the tract to the city limit: {miles((a.p['NAME'], a.m) for a in towns)}."
          if towns else None, src("TxDOT city limits", layer("cities")))
    p.row("City rules", _city_rules(f), "Same; widest ETJ the law allows")
    built = f.num("improvement_value")
    count, reach = f.num("bldg_count"), f.num("bldg_checked_m")
    on = []
    if built is not None:
        on.append(f"The tax roll carries ${built:,.0f} of improvements." if built else
                  "The tax roll carries no improvements.")
    if reach is not None:
        on.append(f"Maps drawn from aerial photos show {some(int(count), 'building')} within "
                  f"{way(reach)} of the middle."
                  if count else f"Maps drawn from aerial photos show no building within {way(reach)} of the middle.")
        f.tell("structures")
    p.row("What is on it", " ".join(on) or None, "; ".join(x for x in (
        f"{t['year']} tax roll" if built is not None and t.get("year") else "Tax roll" if built is not None else "",
        "Overture Maps" if reach is not None else "") if x))
    cover = f.v("landcover_mix") or f.v("landcover")
    p.row("What grows on it", re.sub(r"(\d)%", r"\1 percent", f"{cover}. Read from satellite pictures of 2021.")
          if cover else None,
          "National Land Cover Database")
    if cover:
        f.tell("landcover")
    f.tell("city")
    rank = _rank(f)
    place = {1: "The largest", 2: "The second-largest", 3: "The third-largest", 4: "The fourth-largest"}.get(rank or 0)
    means = (f"{place} single tract in {f.county} County's parcel files." if place else
             f"One of the {10 if rank <= 10 else 25} largest tracts in {f.county} County's parcel files."
             if rank and rank <= 25 else
             f"A tract of about {about(f.acres)}." if f.acres else "We hold a map point for this tract and no acreage.")
    if f.acres >= 1000:
        means += " It has room to build in phases."
    return Section("The tract", means, p)


def _planners(names: list[str]) -> str:
    return f"{listed(names)} planning {'office' if len(names) == 1 else 'offices'}"


def _city_rules(f: Facts) -> str:
    import city_bulk
    names = [a.p["NAME"] for a in f.in_city]
    reach = [(a, city_bulk.etj_radius_m(num(a.p.get("POP2022")) or num(a.p.get("POP2020"))))
             for a in f.cities if a.p["NAME"] not in names]
    may = [a for a, r in reach if a.m <= r]
    county = "The county's subdivision, septic and floodplain rules apply."
    if f.city_share > 0.995:
        f.hurt(6, f"Inside {listed(names)}: the city's zoning and its own subdivision rules apply. We don't hold them.")
        f.call(2, _planners(names),
               "What is this land zoned? What would the city want before it lets you split it, and does its "
               "water and sewer reach here?")
        return f"Inside {listed(names)}. " + ("The city's zoning and its subdivision rules apply. Ask its "
                                              "planning office for both."
                                              if len(names) == 1 else
                                              "Each city's own zoning and subdivision rules apply on its part. "
                                              "Ask their planning offices.")
    if names:
        f.hurt(6, f"{cap(pct(f.city_share))} of the tract lies inside {listed(names)}, so part of "
                  "it is under city zoning.")
        f.call(2, _planners(names),
               "Which part of this land is inside the city, and how is it zoned? Who reviews one plat "
               "that crosses the city limit?")
        return (f"{cap(pct(f.city_share))} of the tract lies inside {listed(names)}, where the city's zoning and "
                f"subdivision rules apply. {county[:-1]} on the rest.")
    if may:
        s = listed([a.p["NAME"] for a in may], "or")
        f.hurt(4, f"Part of it may lie in the outer area (ETJ) of {s}, where the city can review a plat.")
        f.call(3, f"{s} planning office",
               "Does your outer area (ETJ) reach this land? Do you review the plat, or does the county, or both?")
        return ("Outside every city limit, so there is no city zoning. "
                f"{listed([a.p['NAME'] + ' (' + way(a.m) + ')' for a in may])} "
                f"{'is' if len(may) == 1 else 'are'} close enough that a city that size may control platting on "
                f"part of it (its ETJ). Ask the city. {county}")
    f.helped(8, "Outside every city, so no city zoning or city platting.")
    return ("None. The tract is outside every city limit and outside the area around a city where that city can "
            f"control platting (the ETJ). There is no city zoning. {county}")


INCHES = 0.3937


def the_ground(f: Facts) -> Section:
    p, g = Parts(), f.geo
    net = whole = None
    if g:
        whole, net = float(g["gross_acres"]), float(g["net_developable_acres"])
        by = {c["key"]: c for c in g.get("constraints") or []}
        # what the measurement could not read, each with its reason: "flood (FEMA's NFHL service did not answer)"
        missed = {str(x).split(" (")[0]: str(x).split(" (", 1)[-1].rstrip(")") for x in g.get("unmeasured") or []}

        def took(key: str) -> float:
            return float((by.get(key) or {}).get("acres") or 0)
        flood, floodway, guess = took("sfha"), took("floodway"), took("ble1")
        if "flood" not in missed:
            p.row("Floodplain", (f"{n(flood)} acres in FEMA's 100-year floodplain." if flood else
                                 "None of it lies in FEMA's 100-year floodplain.")
                  + (f" {n(floodway)} acres of that are floodway, where nothing can be built." if floodway else
                     " No floodway is mapped on the tract." if flood else ""), _panel(f))
            if flood / whole < 0.05:
                f.helped(6, f"Only {n(flood)} acres of floodplain." if flood else "No mapped floodplain.")
            elif flood / whole > 0.15:
                f.limits["the floodplain"] = None
                f.hurt(7, f"{cap(pct(flood / whole))} of it is in the 100-year floodplain.")
        else:
            p.row("Floodplain", (f"{n(flood)} acres in FEMA's 100-year floodplain where FEMA has mapped it. " if flood
                                 else "")
                  + f"Not fully measured: {missed['flood']}.", _panel(f))
            f.ask("How much of the tract floods",
                  "FEMA's map does not answer it for all of the tract. The county's floodplain office and "
                  "an engineer's study can.")
            if guess:
                p.row("Flood estimate",
                      f"FEMA's own estimate puts {n(guess)} acres under water in a 100-year flood. It is a "
                      "study and not a flood map.", "FEMA Base Level Engineering")
        if "wetlands" not in missed:
            wet = took("wetlands")
            p.row("Wetlands", f"{n(wet)} acres mapped from aerial photos. That is not a field study." if wet else
                  "None mapped on the tract. The map was drawn from aerial photos and is not a field study.",
                  "National Wetlands Inventory")
        if "slope" not in missed:
            steep = took("steep")
            p.row("Steep ground", f"{n(steep)} acres steeper than 15 percent." if steep else
                  "No ground steeper than 15 percent.", "USGS elevation data")
            if steep / whole > 0.25:
                f.limits["slope"] = None
                f.hurt(7, f"{cap(_part(steep / whole))} the ground is steeper than 15 percent.")
            elif steep / whole < 0.05:
                f.helped(5, "Almost no steep ground.")
        for key, item, what in (("transmission", "Power line easements", "a mapped transmission line easement"),
                                ("pipelines", "Pipeline easements", "a mapped pipeline easement")):
            if key not in missed:
                p.row(item, f"{n(took(key))} acres lie under {what}." if took(key) else
                      f"None of the tract lies under {what}.", "Transmission and pipeline maps, with usual widths")
        for key, what in (("wetlands", "wetland"), ("slope", "steep ground"), ("transmission", "power line easements"),
                          ("pipelines", "pipeline easements")):
            if key in missed:
                f.ask(f"How much of the tract is {what}",
                      "The map for it could not be read when the tract was measured. Measure it "
                      "again on the tract's page.")
        p.row("Usable acres",
              f"{n(net)} acres, {pct(net / whole)} of the tract. Some of the areas above overlap, so they don't "
              "add up to the difference.", "Our measurement")
        f.tell("wetlands", "terrain")
    else:
        square = "in a square of the tract's acres around its middle"
        share, checked = f.num("sfha_fraction"), f.looked("sfha_fraction")
        if checked and share is not None:
            p.row("Floodplain", (f"FEMA's 100-year floodplain covers about {pct(share)} {square}." if share > 0 else
                                 f"FEMA maps no 100-year floodplain {square}.")
                  + " The tract's own line was not measured yet.",
                  _panel(f))
            f.helped(6, "No mapped floodplain around its middle.") if share == 0 else None
            if share > 0.15:
                f.limits["the floodplain"] = None
                f.hurt(7, f"About {pct(share)} of it is in the 100-year floodplain.")
        wet = f.num("wetland_m")
        if wet is not None or f.num("wetland_checked_m"):
            far = f.num("wetland_checked_m") or 0
            p.row("Wetlands", f"The nearest mapped wetland is {way(wet)} from the middle." if wet else
                  "The middle of the tract lies in a mapped wetland." if wet == 0 else
                  f"None mapped within {way(far)} of the middle.", "National Wetlands Inventory")
            f.tell("wetlands")
        slope, high = f.num("avg_slope_pct") or f.num("dem_slope_pct"), f.num("dem_slope_p90_pct")
        if slope is not None:
            p.row("Slope", f"{n(slope)} percent on average {square}"
                  + (f"; a tenth of it is steeper than {n(high)} percent." if high else "."), "USGS elevation data")
            f.tell("terrain")
        f.ask("How much of the tract is floodplain, wetland or steep ground",
              "Nobody has had this tract measured inside its own line yet. The program can do that on the tract's "
              "page.")
    soil, depth = f.v("soil_unit"), f.num("restrictive_depth_cm")
    if soil:
        import soilwater
        bits = [f"{soil}."]
        sept, slab = f.v("septic_suitability"), f.v("dwelling_suitability")
        if sept and slab and sept.lower() == slab.lower():
            bits.append(f"Rated “{sept.lower()}” for septic drainfields and for houses on slabs.")
        else:
            bits += [f"Rated “{x.lower()}” for {w}."
                     for x, w in ((sept, "septic drainfields"), (slab, "houses on slabs")) if x]
        if depth is not None:
            bits.append(f"A hard layer starts about {depth * INCHES:.0f} inches down.")
        runoff = {"A": "The soil soaks up rain fast", "B": "The soil soaks up rain fairly well",
                  "C": "The soil soaks up rain slowly",
                  "D": "The soil soaks up little rain"}.get((f.v("hydrologic_group") or "")[:1])
        if runoff:
            bits.append(f"{runoff} (runoff group {f.v('hydrologic_group')}).")
        u = soilwater.unit(f.county, soil, f.v("soil_mukey")) or {}
        if u:
            wt = num(u.get("wt_min_cm"))
            bits.append(f"In a wet season groundwater can stand {wt * INCHES:.0f} inches down." if wt is not None else
                        "No shallow water table is recorded.")
        p.row("Soil", " ".join(bits), "USDA soil survey, read at the middle of the tract")
        f.tell("soil")
        if depth is not None and depth * INCHES < 42:
            f.hurt(6, f"A hard layer at about {depth * INCHES:.0f} inches. An ordinary septic drainfield "
                      "needs 42 inches of soil.")
    else:
        f.ask("What the soil is like",
              "The soil survey isn't loaded for this tract. The county's soil survey is free online, and holes "
              "in the ground settle it.")
    faults = tractfacts.lines(f.t, "faults", 25, lambda _p: "fault")
    rock = [x for x in (f.v("rock_formation"), f.v("lithology")) if x]
    kind = f" ({rock[1].lower()})" if len(rock) > 1 else ""
    said = f"The map shows {rock[0]}{kind} at the surface. " if rock else ""
    said += (f"The nearest mapped fault is {way(faults['fault'])} from the edge." if faults.get("fault") else
             "A mapped fault crosses the tract." if "fault" in faults else
             "No mapped fault within 25 miles of the edge.")
    if f.v("collapse_structure"):
        said += (f" A {str(f.v('collapse_structure')).lower()} is mapped here: ask a geotechnical engineer "
                 "before you place houses.")
        f.hurt(6, "A sinkhole or collapse area is mapped on it.")
    p.row("Rock and faults", said, "Geologic Atlas of Texas")
    if not f.v("quake"):
        f.tell("geology")
    if net is not None and whole:
        s = net / whole
        most = max(((float(c.get("added_acres") or 0), c["key"])
                    for c in g.get("constraints") or [] if c.get("excluded", True)),
                   default=(0, ""))[1] if g else ""
        word = {"steep": "Slope", "sfha": "Floodplain", "ble1": "Floodplain", "floodway": "The floodway",
                "wetlands": "Wetland", "transmission": "A power line", "pipelines": "A pipeline"}.get(most)
        means = (f"{cap(_part(s))} the tract is left after the floodplain, wetlands and steep slopes come out."
                 if s < 0.97 else "Nearly all of the tract can be built on.")
        means += f" {word} takes most of it." if word and s < 0.9 else ""
    else:
        means = "This is a first look at the ground around the middle. The usable acres still have to be measured."
    if depth is not None and depth * INCHES < 24:
        means += " Rock or hard ground sits close to the surface, which matters for roads, slabs and septic."
    return Section("Ground you can build on", means, p)


def _part(x: float) -> str:
    """'half', 'about a third of', '62 percent of': a share before a noun."""
    for v, w in ((0.25, "about a quarter of"), (1 / 3, "about a third of"), (0.5, "about half of"),
                 (2 / 3, "about two thirds of"), (0.75, "about three quarters of")):
        if abs(x - v) < 0.02:
            return w
    return f"{pct(x) if x < 0.1 else f'{100 * x:.0f} percent'} of"


def _panel(f: Facts) -> str:
    """Which FEMA map is in effect at the middle, for the source column."""
    import flood_map_status
    at = flood_map_status.effective_at(f.t["lat"], f.t["lon"], f.county) if flood_map_status.meta() else []
    return (f"FEMA flood map in effect since {date(at[0]['effective'])}, panel {at[0]['panel']}" if at
            and at[0].get("effective")
            else "FEMA flood map")


WATER = {"public_water_ccn": "public water", "individual_well": "a well",
         "centralized_groundwater": "a shared well system", "any": "any water source"}
SEWER = {"ossf_septic": "a septic system", "public_sewer": "a sewer line", "any": "any sewer"}


def _county_lots(f: Facts) -> str:
    """'Half an acre with public water and a septic system. 1 acre with a well and a septic system.'"""
    said: dict[str, None] = {}
    for r in present.lot_rules(f.cty, None, None):
        size = num(r.get("min_lot_acres"))
        if size is None:
            continue
        s = f"{cap(acres(size))} with {WATER.get(r['water'], r['water'])} and {SEWER.get(r['sewer'], r['sewer'])}"
        on = str(r.get("measured") or "").replace("net of ", "not counting ")
        said[s + (f", {r['place']}" if r.get("place") else "") + (f" ({on})" if on else "") + "."] = None
    return " ".join(said)


def _value(node) -> Any:
    return node.get("value") if isinstance(node, dict) else None


def _bond(b: dict) -> tuple[str, str | None]:
    """What the county asks for the roads until they are built, and after."""
    first = f"{cap(str(b['amount']))}." if b.get("amount") else "The county sets the amount."
    kinds = [str(x) for x in b.get("instruments") or []]
    if kinds:
        first += f" It takes a {listed(kinds, 'or')}."
    if num(b.get("construction_term_months")):
        first += f" Everything has to be built within {some(int(b['construction_term_months']), 'month')}."
    elif b.get("construction_deadline"):
        first += f" Time to build: {str(b['construction_deadline']).rstrip('.').lower()}."
    keep, term = num(b.get("maintenance_bond_pct")), num(b.get("maintenance_term_months"))
    after = (f"{keep:.0f} percent of the cost" if keep else str(b.get("maintenance_bond") or "").rstrip("."))
    if after and term:
        after += f", for {some(int(term), 'month')} after the county accepts the work"
    return first, (after + ".") if after else None


# Subchapter B holds in a county any part of which lies within 50 miles of an international border (232.022(a)), by the
# platform's own county drawings (the farthest in is Sutton at 44 miles, the nearest out Frio at 53) ...
BORDER = frozenset({
    "Brewster", "Brooks", "Cameron", "Crockett", "Culberson", "Dimmit", "Duval", "Edwards", "El Paso", "Hidalgo",
    "Hudspeth", "Jeff Davis", "Jim Hogg", "Kenedy", "Kinney", "La Salle", "Maverick", "Pecos", "Presidio", "Starr",
    "Sutton", "Terrell", "Uvalde", "Val Verde", "Webb", "Willacy", "Zapata", "Zavala"})
# ... or one within 100 miles that holds most of the area of a city of more than 250,000: Nueces, with Corpus Christi
BORDER_CITY = {"Nueces": "Corpus Christi"}


def _border(f: Facts) -> tuple[str, str, str, str] | None:
    """Where the State's own platting rules near the border hold: why, for what land, but for which, and from which
    lot on.
    Subchapter G stands in for B in the one county that borders both Mexico and the Gulf (232.022(a-1), 232.202)."""
    if f.county == "Cameron":
        return ("borders both Mexico and the Gulf", "subdivisions", "unless every lot is 5 acres or more",
                "One lot under 5 acres")
    why = ("lies within 50 miles of Mexico" if f.county in BORDER else
           f"lies within 100 miles of Mexico and holds most of {BORDER_CITY[f.county]}"
           if f.county in BORDER_CITY else None)
    return (why, "home lots", "unless every lot is over 10 acres", "One lot of 5 acres or less") if why else None


def _title(papers: str | None) -> str | None:
    """The rule book's name out of the record's list of papers: the first one's, with its days in words and without our
    own remarks on the file. None where the record names none."""
    outside = r"(?![^()]*\))"                               # not between two brackets
    first = re.sub(r"\(([^()]*)\([^()]*\)([^()]*)\)", r"(\1\2)", str(papers or "").strip())
    first = re.split(r"(?:;| —)" + outside, first)[0]
    first = re.split(r"(?:,| \+)\s(?:with|including|as (?:further )?amended|adopted as|served|Registration)\b"
                     + outside, first)[0].strip(" .")

    def days(m: re.Match) -> str:
        """Of a bracket, what was adopted or amended, and when."""
        out: list[str] = []
        for x in re.split(r"[;,]\s", m.group(1)):
            told = re.match(r"(?:as )?(?:adopted|approved|revised|rev\.|amended|effective|signed|passed|"
                            r"last amended)\b", x)
            if (told and not re.search(r"\bscan|served|\bfile\b|posted|legible", x)
                    or out and re.fullmatch(r"(?:and )?[\d-]{4,10}(?: and [\d-]{10})?", x)):
                out.append(x)
        return f" ({', '.join(out)})" if out else ""
    first = re.sub(r"\s*\(([^()]*)\)", days, first).replace("OSSF", "Septic").replace("rev. ", "revised ")
    return re.sub(r"(?<![\d-])(?:19|20)\d\d-\d\d-\d\d(?![\d-])", lambda m: date(m.group()), first) or None


def _in_a_city(f: Facts) -> Section:
    """Land that lies in a city whole: the city approves the plat, and no city's own rules are held here."""
    p, names = Parts(), [a.p["NAME"] for a in f.in_city]
    p.row("Who approves it",
          f"The planning {'office' if len(names) == 1 else 'offices'} of {listed(names)}, and not {f.county} County. A "
          "city has its own zoning, its own subdivision rules and its own fees. We don't hold them.",
          src("TxDOT city limits", layer("cities")))
    p.row("Rules that apply to you",
          "The rules in force on the day you file your first application, for the whole project.", f.law("vesting"))
    p.row("Groundwater proof",
          "If the lots use groundwater, the plat needs a statement from a licensed engineer or geoscientist that there "
          "is enough. The city can waive it in some cases, such as ten lots or fewer.", f.law("city_proof"))
    f.ask("What the city asks of a subdivision", "The tract is inside a city, and we don't hold cities' own rules.")
    return Section("Getting a subdivision approved",
                   "The city approves the plat and not the county. Call its planning office before anything else, "
                   "because the zoning decides how many homes can go here.", p)


def the_approval(f: Facts) -> Section:
    if f.city_share > 0.995:
        return _in_a_city(f)
    p, pl = Parts(), f.platting
    county, office = f"{f.county} County", f"{f.county} County's subdivision office"
    title = _title(pl.get("document_title"))
    book = src(f"{county} rules", day=f.lots.read)
    f.link(f"{county} subdivision rules", pl.get("regulations_url"))
    if f.basis == "read":
        p.row("The county's rules", (f"{title}." if title else f"We have read how small {county} lets a lot be.")
              + (f" We last read them on {date(f.lots.read)}." if f.lots.read else "")
              + (" We haven't seen a subdivision rule book for this county, so ask whether there is one."
                 if title and not re.search(r"subdivi|\bplat|develop|infrastructure", str(pl["document_title"]), re.I)
                 else ""), book)
    else:
        p.row("The county's rules", f"We haven't read {county}'s subdivision rules. " + (
            "The lot sizes here come from a study that did. " if f.basis == "reported" else "")
              + "Ask the county for its rule book, its fees and its road standards.", "Our record of county rules")
        f.ask(f"{county}'s own subdivision rules", "We haven't read them yet. This report gives the State's rules" + (
            " and what a study says of the county's lot sizes." if f.basis == "reported" else " alone."))
    if _value(pl.get("amendment_in_progress")) is True:
        p.row("New rules coming",
              "The county is rewriting its subdivision rules. Ask when the new ones take effect.", book)
        f.hurt(5, "The county is rewriting its subdivision rules.")
    border = _border(f)
    if border:
        why, land, but, one = border
        p.row("Rules near the border",
              f"{county} {why}, so State law has its own rules for {land} here, {but}. {one} is enough to need a "
              "plat. An engineer certifies that the water and sewer meet the State's model rules, and what they "
              "cost. Both have to be built, or a bond or cash put up, before the final plat. No lot can be sold "
              "before the court approves the plat. The State's other plat rules below are written for land "
              "elsewhere, so ask which ones the county uses.", f.law("border"))
        f.hurt(6, "Near the border, so State law asks more of small home lots.")
    names = listed([a.p["NAME"] for a in f.in_city])
    if names:
        p.row("Inside the city",
              f"{cap(pct(f.city_share))} of the tract lies inside {names}, and there the city approves the plat. The "
              "county's rules here are for the rest.", src("TxDOT city limits", layer("cities")))
        f.ask("What the city asks of a subdivision",
              "Part of the tract is inside a city, and we don't hold cities' own rules.")
    first = _value(pl.get("preliminary_plan_required"))
    p.row("Preliminary plat", "The county hears a preliminary plat before the final one." if first is True else
          "The county doesn't require a preliminary plat before the final one." if first is False else None, book)
    p.row("How fast the county must act",
          "10 business days to tell you what is missing. Then 30 days to approve a complete application, approve it "
          "with conditions, or turn it down. If it misses the 30 days, the plat counts as approved.",
          f.law("deadline"))
    p.row("Rules that apply to you",
          "The rules in force on the day you file your first application, for the whole project.",
          f.law("vesting"))
    p.row("When no plat is needed",
          "You lay out no road, and one of these is true: every lot is over ten acres, the land stays in farm or ranch "
          "use, or you split it in four or fewer parts for close family.", f.law("platting"))
    if f.basis != "state":
        p.row("Smallest lot, county", _county_lots(f) or None, book if f.basis == "read" else "A study of county rules")
    wide = num(_value(pl.get("road_frontage_min_ft")))
    p.row("Frontage", f"Every lot needs {wide:.0f} feet on a road or street." if wide else None, book)
    tests = _value(pl.get("water_availability_testing_requirement"))
    p.row("Groundwater proof",
          "If the lots use groundwater, the plat needs a statement from a licensed engineer or geoscientist that there "
          "is enough. The county can waive it in some cases, such as ten lots or fewer.", f.law("proof"))
    p.row("Test wells", str(tests).strip() if tests else None, book)
    signs = _value(pl.get("groundwater_district_approval"))
    p.row("Water district signs", str(signs).strip() if signs else None, book)
    p.row("Without a plat", "No septic permit and no development permit for land in a subdivision that isn't recorded."
          if _value(pl.get("enforcement_hook")) else None, book)
    if f.cty.get("fiscal_surety"):
        one, two = _bond(f.cty["fiscal_surety"])
        p.row("Completion bond", one, book)
        p.row("Upkeep bond", two, book)
    else:
        p.row("Completion bond",
              "A county can ask for a bond, cash or a letter of credit for the roads, streets and drainage, up to what "
              "they cost. Ask what this one wants.", f.law("bond"))
    table = _roads(f)
    if table:
        p.append(table)
    f.call(4, office, "Can we meet about this land before we draw anything? What do you want for roads and drainage, "
                      "what do you charge, and are your rules about to change?")
    means = (f"Commissioners Court approves the plat{f', and {names} on the land inside the city' if names else ''}. "
             "Roads and drainage will cost far more than the fees.")
    if signs:
        means += " The groundwater district has to sign too when lots use wells."
    if border:
        means += " This close to the border the State asks more of small home lots."
    return Section("Getting a subdivision approved", means, p)


def _roads(f: Facts) -> Table | None:
    """The county's street classes where its record holds them as figures."""
    rows = []
    for c in (f.cty.get("road_standards") or {}).get("classes") or []:
        cells = [num(c.get(k)) for k in ("min_row_ft", "min_roadbed_ft", "min_pavement_width_ft", "max_grade_pct")]
        if cells[0]:
            rows.append((cap(str(c.get("class"))), *(f"{x:g} {u}" if x else "not given"
                                                    for x, u in zip(cells, ("ft", "ft", "ft", "percent")))))
    if not rows:
        return None
    return Table("Road standards", ("Street", "Right-of-way", "Roadway", "Paving", "Steepest grade"), rows,
                 "The smallest the county takes for each kind of street.")


def the_overlay(f: Facts) -> Section | None:
    """The permit of a river authority or of the State's Edwards program, which stands beside the county's plat."""
    import edwardsplan
    import lcra
    p, means, title = Parts(), [], []
    r = lcra.at(f.rec)
    if r and r["ordinance"]:
        law, row, step = "LCRA watershed ordinance, Jan. 1, 2022", lcra.row(f.rec), lcra.step(f.rec)
        assert row and step                                # (both answer wherever the ordinance does)
        f.link("LCRA watershed ordinance, manual and fees",
               "https://www.lcra.org/water/permits-contracts/watershed-management-ordinance/")
        title.append("The river authority's watershed permit")
        means.append("This is a second approval on top of the county's, and it is easy to miss. The Lower Colorado "
                     "River Authority (LCRA) protects the lakes. Keep the hard surface low and you skip the costly "
                     "water-quality basins and pay a far smaller fee.")
        p.row("Does it reach this tract?", {
            "holds": f"Yes, by our map: the land drains to {r['lake']}. LCRA's own map settles it.",
            "edge": "Ask. The edge of the watershed it covers runs through the tract or beside it. "
                    "LCRA's own map settles it.",
            "ask": f"Ask. The land drains to {r['lake']}, and the ordinance covers a part of Llano County that "
                   "only LCRA's own map shows."}[r["ordinance"]]
              + (f" Inside {r['city']} the city may give the permit instead." if r["city"] else ""), law)
        p.row("What triggers it",
              f"More than {lcra.COVER_SQFT:,} square feet of roof, paving and other hard surface, or more than one "
              "acre of ground disturbed. A new road would do it.", law)
        p.row("First step", "A meeting with LCRA before you apply. It is required for homes on more than "
                            f"{lcra.MEETING_ACRES} acres.", law)
        p.row("The low-density way",
              f"Hard surface covers no more than {lcra.LIGHT_COVER} percent of the site, and rain runs off in sheets "
              "over grass. Then no basins are needed.", law)
        off = lcra.BUFFER.get(r["county"], lcra.BUFFER_ELSEWHERE).replace(" ft ", " feet ")
        p.row("Creeks", f"Nothing built within {off}.", "LCRA technical manual")
        p.row("How long", f"Up to {lcra.DAYS['complete']} days to say whether the application is complete, then up to "
                          f"{lcra.DAYS['review']} to review it, or {lcra.DAYS['light']} the low-density way. A round "
                          f"of corrections adds up to {lcra.DAYS['again']} more.", law)
        one = min(f.acres, 100.0)
        p.row("Fee", f"For {'a 100-acre phase' if f.acres > 100 else 'the whole tract'}: ${lcra.fee(one, False):,.0f}, "
                     f"or ${lcra.fee(one, True):,.0f} the low-density way.",
              "LCRA fee schedule, Jan. 1, 2022; our arithmetic")
        f.hurt(6, "A second permit, from the river authority, on top of the county's plat.")
        f.call(3, "The river authority (LCRA)",
               "Does your watershed ordinance cover all of this tract? Can we use the low-density standards? "
               "Would you sell water here?")
    if f.edwards:
        rec, e, share = f.edwards
        step = edwardsplan.step(rec, homes=True)
        assert step
        rule = "30 TAC ch. 213"
        f.link("State Edwards Aquifer rules, 30 TAC 213", edwardsplan.PAPERS["approval"]["url"])
        f.link("TCEQ's Edwards Aquifer review", edwardsplan.PAPERS["review"]["url"])
        title.append("The State's Edwards Aquifer plan")
        means.append("The State has to approve a plan for the runoff before any ground is broken here, because the "
                     "land feeds the Edwards Aquifer.")
        p.row("Why here", f"{cap(_all(share))} the tract lies in the aquifer's {e['zone']} zone.",
              src("TCEQ zone map", layer("edwards_zones")))
        p.row("How long", f"Plan on about {step['months'][1]:.0f} months: {edwardsplan.DAYS['complete']} days to say "
                          f"whether the application is complete and {edwardsplan.DAYS['review']} more to review it.",
              rule)
        if e["acres"]:
            p.row("Fee", f"${edwardsplan.fee(e['acres'], True):,} for homes on this many acres.", "TCEQ fee form 0574")
        if e["zone"] == "recharge":
            p.row("Geology", "A geologist has to look the ground over for caves and sinkholes, and the "
                             "report goes in with the plan."
                  if edwardsplan._geologist(e, True) else None, rule)
        p.row("The plat waits", step["plat_basis"] and step["plat_basis"] + ".", f"{f.county} County subdivision rules")
        f.hurt(6, f"{'It' if share >= 0.995 else 'Part of it'} lies in the Edwards Aquifer's {e['zone']} zone, where "
                  "the State has to approve a plan before ground is broken.")
        f.call(3, "TCEQ's Edwards Aquifer program",
               "What plan does this project need, and what do you want to see for the runoff?")
    return Section(" and ".join([title[0], *(x[0].lower() + x[1:] for x in title[1:])]),
                   " ".join(means), p) if title else None


# 18 inches of trench and 24 of good soil under it (285.33(b)(1))
DRAINFIELD_IN = 42


def _held(certificates: list[tractfacts.Area]) -> tuple[list[tractfacts.Area], float]:
    """The certificates that hold a part of the tract, and how much of it they hold together."""
    held = [a for a in certificates if a.share >= 0.001]
    return held, min(1.0, sum(a.share for a in held))


def _holders(held: list[tractfacts.Area]) -> str:
    return listed([f"{who(a)} holds the certificate (CCN {a.p['CCN_NO']}) for {_all(a.share)} the tract"
                   for a in held[:3]])


def _edge(held: list[tractfacts.Area]) -> str:
    """', except X over 0.3 percent at the edge (CCN 1)': who holds a sliver of the tract has to serve none of it."""
    said = listed([f"{who(a)} over {pct(a.share)} at the edge (CCN {a.p['CCN_NO']})" for a in held[:2]])
    return f", except {said}" if held else ""


def the_septic(f: Facts) -> Section:
    import lcra
    p = Parts()
    county = f"{f.county} County"
    who_ = lcra.septic(f.rec)
    p.row("Who issues permits", {None: f"{county}, or the office it names for it." if f.city_share <= 0.995 else
                                 "The city or the county, whichever the State has named for this "
                                 "land. Ask the city first.",
                                 "LCRA": "The river authority (LCRA) and not the county, because the land "
                                         "lies along one of its lakes."}
          .get(who_, f"{who_}."), "LCRA zone map" if who_ else "State septic rules, 30 TAC ch. 285")
    held, all_ = _held(f.sewer)
    maps = src("State utility maps (PUC)", layer("ccn_sewer"))
    if all_ >= 0.02:
        p.row("Sewer", f"{_holders(held)}. {'They have' if len(held) > 1 else 'It has'} the duty to serve there. Ask "
                       "what a line to the land would cost, and who pays."
              + ("" if all_ >= 0.995 else " Nobody has the duty to serve the rest."), maps)
        f.helped(8 if held[0].share >= 0.5 else 4,
                 f"{who(held[0])} has the duty to provide sewer service to {_all(held[0].share)} it.")
        f.call(3, who(held[0]),
               "How far is your nearest sewer main, does it have room for these homes, and who pays for the line?")
    elif f.town or f.district:
        whose = f.town or (f.district.p["NAME"] if f.district else "")
        p.row("Sewer", f"No company holds a certificate here{_edge(held)}, and a "
                       f"{'city' if f.town else 'water district'} doesn't need one. Ask {whose} whether it has a sewer "
                       "near the land.", maps + "; " + f.law("no_certificate"))
    else:
        p.row("Sewer", f"No company holds the right or duty to provide sewer service here{_edge(held)}."
              + (f" The nearest that does, {who(f.sewer[0])}, starts {way(f.sewer[0].m)} away."
                 if f.sewer and not held else ""), maps)
        f.hurt(3, "No sewer service.")
    p.row("Smallest lot, State", "Half an acre with public water, one acre with a well.", f.law("septic_lot"))
    depth = f.num("restrictive_depth_cm")
    rock = depth * INCHES if depth is not None else None
    p.row("Ordinary drainfield",
          f"The trench is at least 18 inches deep with 24 inches of good soil under it. That is {DRAINFIELD_IN} inches."
          + (f" The soil survey shows a hard layer at about {rock:.0f}." if rock is not None else
                                        " The soil survey records no hard layer here." if f.v("soil_unit") else ""),
          f.law("drainfield") + ("; USDA soil survey" if f.v("soil_unit") else ""))
    p.row("Low-pressure drainfield",
          "Trenches 18 inches to 3 feet deep with one foot of good soil below.", f.law("drainfield"))
    p.row("Drip", "Needs six inches of soil between the drip line and solid rock.", f.law("drainfield"))
    p.row("Spray", "Allowed on ground of 15 percent slope or less, and on steeper ground only if it is landscaped and "
                   "terraced. The water must be treated and disinfected.", f.law("drainfield"))
    p.row("Testing each lot",
          "Two soil borings or backhoe pits, read by a licensed site evaluator or engineer.", f.law("septic_test"))
    f.call(6, "A licensed septic site evaluator",
           "Dig a few holes on the flat ground, the slopes and near the creeks. What kind of system fits each?")
    rated = (f.v("septic_suitability") or "").lower()
    if (rock is not None and rock < DRAINFIELD_IN) or rated.startswith("very"):
        f.limits["septic"] = None
    if rock is not None and rock < DRAINFIELD_IN:
        more = DRAINFIELD_IN / max(rock, 1)
        means = "Plan on treated systems with spray or drip on most lots. An ordinary drainfield needs " + (
            f"about {round(more)} times the soil depth the survey shows here." if more >= 1.75 else
            "more soil than the survey shows here.")
    elif rated.startswith("very"):
        means = ("The soil survey rates this soil very limited for ordinary drainfields. Expect "
                 "dearer systems on many lots.")
    elif rated:
        means = "Ordinary drainfields may work on much of it."
    else:
        means = "Nobody can say which systems fit until holes are dug."
    return Section("Septic rules", means + " Dig test holes early, because soil changes from lot to lot.", p)


def _all(share: float) -> str:
    """'all of', '71.5 percent of'."""
    return "all of" if share >= 0.995 else f"{pct(share)} of"


def _gma(f: Facts) -> list[str]:
    return [str(a.p["GMAnum"]) for a in f.areas("gma", 0, "GMAnum") if a.share >= 0.001]


def _rule(text) -> str:
    """A passage of the district's record as a sentence of its own."""
    return cap(_plain(text)) + "."


def the_water_rules(f: Facts) -> Section:
    import districtfees
    import districtlaws
    import dfc
    import gcdnames
    import landspec
    import readiness
    p, county = Parts(), f"{f.county} County"
    rules, wells = readiness.district_rules(), landspec.well_minimums(f.cty, f.parcel)
    named = []
    for a in f.districts:
        name = gcdnames.spelled(a.p.get("DISTNAME") or a.p["SHORTNAM"])
        named.append(name)
        d = rules.get(gcdnames.match(a.p["SHORTNAM"], rules) or "") or {}
        book = src("District rules", day=d.get("read_on") or d.get("as_of"))
        f.link(name, a.p.get("GCD_HOME_1") or d.get("source_url"))
        p.row("Who makes the rules",
              f"The {name} covers {_all(a.share)} the tract.", src("TWDB district map", layer("gcd")))
        for w in wells:
            if gcdnames.match(w["district"], [name, a.p["SHORTNAM"]]):
                aq = {"trinity": "a Trinity well"}.get(str(w.get("aquifer")),
                                                       f"a well in the {str(w['aquifer']).title()}"
                                                       if w.get("aquifer") else "a well")
                p.row("Smallest lot for a well", f"{cap(acres(w['acres']))} for {aq}"
                      + (f" if the lot was platted after {date(w['since'])}" if w.get("since") else "") + "."
                      + (f" {_rule(w['undrawn'])}" if w.get("undrawn") else ""), book)
        gpd, gpm = num(d.get("exempt_gpd")), num(d.get("exempt_gpm"))
        most = f"{gpd:,.0f} gallons a day" if gpd else f"{gpm:g} gallons a minute" if gpm else None
        own = OWN_LAW.get(name)
        if own:
            p.row("House well", own.house, f.law(own.law) if own.law else book)
            p.row("A shared well", own.shared, f.law(own.law) if own.law else book)
        else:
            p.row("House well on a large lot",
                  f"On more than 10 acres, no permit if it can't make more than {most or '25,000 gallons a day'}. The "
                  "district can still ask you to register it and to keep its spacing. A well that supplies a "
                  "subdivision with a plat doesn't get this exemption by State law.",
                  f"{book}; {f.law('wells')}" if d else f.law("wells"))
        for key, item, frame in (("spacing_in_brief", "Distance from wells and lines", ""),
                                 ("zones_in_brief", "Special zones", "The district has special zones: "),
                                 ("curtailment_in_brief", "In a shortage", "")):
            b = d.get(key) or {}
            if not b.get("says"):
                continue
            said, cut = _brief(b["says"])
            if num(b.get("line_ft")) and b.get("line_for"):
                line = f"At least {n(b['line_ft'])} feet from your property line for {b['line_for']}."
                said = line if len(said) < 100 else f"{line} {_sets(said)}."
            else:
                said = (frame + said if frame else _sets(said)) + "."
            ask, _dash, why = str(b.get("ask") or "").partition(" — ")
            p.row(item, said + (f" Ask {'' if re.match('wh|how', ask) else 'for '}{_plain(ask)}." if ask else "")
                  + (f" {_rule(why)}" if why else ""), book)
            if cut:
                f.full.append((f"{name}: {item.lower()}", _rule(b["says"])))
        big = [x for x in d.get("application_thresholds") or [] if x.get("asks")]
        if big:
            x = big[0]
            p.row("Bigger wells",
                  f"{'Above' if x.get('reached_when') == 'above' else 'From'} {n(float(x['volume']))} "
                  f"{UNITS.get(str(x.get('unit')), str(x.get('unit')))}, the district wants {_plain(x['asks'])}.", book)
        cap_ = num(d.get("production_limit_afy_per_acre"))
        p.row("Most it allows",
              f"{n(cap_)} acre-feet of water a year for each acre you control. That is a ceiling and not a promise. An "
              "acre-foot is 325,851 gallons." if cap_ else None, book)
        law, fees = districtlaws.clause(a.p["SHORTNAM"]), districtfees.clause(a.p["SHORTNAM"])
        p.row("Its fees", _fees(fees) if fees else None, "The district's fee schedule")
        if fees:
            f.full.append((f"{name}: fees", _rule(fees)))
        tax = re.search(r"property tax at most (.+?) per \$100", law or "")
        p.row("Its tax", f"By law it can tax at most {tax.group(1).replace('¢', ' cents')} per $100 of value." if tax
              else None,
              "Special District Local Laws Code")
        if not d:
            f.ask(f"The rules of the {name}",
                  "We don't hold them. Ask the district what it wants for a well on each lot.")
        f.call(2, name, own.ask if own else
               "Would you sign a plat here with a well on each lot? What size lot and what test wells do you "
               "want? What are your fees?")
    if not f.districts:
        p.row("Who makes the rules",
              "No groundwater district covers the tract. No district permit, spacing rule or "
              "limit applies to a well here.", src("TWDB district map", layer("gcd")))
        f.helped(3, "No groundwater district, so no district rule on wells.")
    pgma = [a for a in f.areas("pgma", 0, "PGMA_NAME") if a.share >= 0.001]
    p.row("State water-shortage area",
          f"Yes. {_all(pgma[0].share).capitalize()} the tract lies in the "
          f"{gcdnames.pgma_name(pgma[0].p['PGMA_NAME'])}, where the State expects water shortages."
          + (" The county may ask for proof of water with the plat." if f.city_share <= 0.995 else "") if pgma else
          "No. The tract is outside every Priority Groundwater Management Area.",
          src("TCEQ", layer("pgma")) + ("; Water Code 35.019" if pgma else ""))
    if pgma:
        f.hurt(6,
               "The State lists it as an area where groundwater runs short (a Priority Groundwater Management Area).")
    gma = _gma(f)
    if gma:
        plan = dfc.for_parcel(f.county, " / ".join(gma), f.v("gcd")) or {}
        mine = [x for x in plan.get("county") or [] if x.get("parsed", {}).get("feet")]
        want = {a.lower() for a in (*_aquifer_shares(f), *_aquifer_shares(f, "minor_aquifers", "AQU_NAME"))}
        near = [x for x in mine if any(w in str(x.get("aquifer")).lower() for w in want)]
        said = [f"{x['aquifer']} {some(int(round(x['parsed']['feet'])), 'foot', 'feet')} by "
                f"{x['parsed'].get('target_year') or 'the plan year'}"
                for x in near[:3] if x["parsed"].get("feet_kind") == "drawdown"]
        p.row("Who plans the aquifer", f"Groundwater Management Area {listed(gma)}."
              + (f" Its plan accepts that water levels in {county} fall by an average of: {'; '.join(said)}." if said
                 else ""),
              "Texas Water Development Board (TWDB), 2021 plans")
    lot = f.lots
    if lot.district and lot.well and lot.county_well and lot.well > lot.county_well:
        means = ("The groundwater district decides the lot count here. A new lot with its own well has to be "
                 f"{acres(lot.well)}, and the county asks {acres(lot.county_well)}.")
        f.hurt(8, f"The groundwater district wants {acres(lot.well)} for each lot with its own well.")
    elif lot.district and lot.well:
        means = f"The groundwater district asks for {acres(lot.well)} for each lot with its own well."
    elif f.districts:
        means = (OWN_LAW[named[0]].means if all(x in OWN_LAW for x in named) else
                 "A groundwater district registers wells here and can limit them. Meet it before you draw lots.")
    else:
        means = "No local district regulates wells here. The plat still needs proof that there is enough groundwater."
    f.tell("groundwater")
    return Section("Groundwater rules", means, p)


def _fees(said: str) -> str:
    """What a district's schedule charges for water (districtfees.clause), without its penalties and our notes on how it
    was read."""
    said = re.sub(r"\. (?:Separately, .*?not the price of permitted water|A rate the schedule "
                  r"prints as .*? takes effect)",
                  "", said)
    said = said.split(" — the figures as the schedule prints them")[0].replace(
        ", which the passage does not separate", "")
    for was, now in ((r"^district fee schedule(?:,|(?= with))", "Its schedule,"), (r" on production\b", " for pumping"),
                     (r" on export\b", " for taking it out of the district"),
                     (r" on water taken out\b", " for water taken out"), (r"\$(?=\.\d)", "$0"),
                     (r"(?<=\d) – (?=\d)", " to "), (r"\b1000 gal(?:lons|s?\.)", "1,000 gallons"),
                     (r"\bthousand gallons", "1,000 gallons"), (r"\bacre foot\b", "acre-foot"),
                     (r"(?<=\d)%", " percent"),
                     (r">(?=\d)", "over "), (r", (\$[\d.]+ per )", r" and \1")):
        said = re.sub(was, now, said)
    return said + ". What a well pays depends on its permit and on how much it pumps."


class Own(NamedTuple):
    house: str                                             # which house well needs no permit
    shared: str                                            # what holds for a well that serves more than a house
    law: str | None                                        # its key in RULES, None where the district's rules say it
    ask: str
    means: str


_SINKS = ("A subsidence district limits wells here, because heavy pumping makes the ground sink. Ask it about a shared "
          "well before you draw lots.")
_ASK_SINKS = ("What permit does a shared well for these homes need, how much may it pump, and what do you charge? Do "
              "you ask new homes here to use river or lake water?")
# The districts that Water Code chapter 36 does not rule: both subsidence districts' laws say so (8801.102, 8834.006),
# and the Edwards Aquifer Authority has an act of its own.
OWN_LAW = {
    "Harris-Galveston Subsidence District": Own(
        "No permit if the well serves only one house and its casing is under five inches wide.",
        "Takes a permit. On a platted lot that no water utility serves, the district has to give one for a new well.",
        "harris", _ASK_SINKS, _SINKS),
    "Fort Bend Subsidence District": Own(
        "No permit if the well serves only one house and its casing is no more than five inches wide inside.",
        "Takes a permit. On a platted lot that no water utility serves, the district has to give one for a new well.",
        "fort_bend", _ASK_SINKS, _SINKS),
    "Edwards Aquifer Authority": Own(
        "In the Edwards Aquifer, no permit if the well is only for a home or livestock, can't make more than 25,000 "
        "gallons a day and doesn't serve a subdivision that needs a plat. The owner has to register it.",
        "Pumping from the Edwards is capped by law. A new well for a subdivision needs pumping rights "
        "that somebody already holds.",
        None, "What permit and pumping rights would Edwards wells for these homes need, and "
              "what do the rights cost now?",
        "The Edwards Aquifer Authority controls wells in that aquifer here. A new subdivision well needs pumping "
        "rights from somebody who holds them, so price those early."),
}


def _sets(said: str) -> str:
    """A clause of a rule as a sentence: 'by drought stage; in Stage 1 …' names no doer."""
    if re.match(r"by [^,;:]+;", said):
        return f"The cuts go {said}"
    return cap(re.sub(r"^(by [^,;:]+), (a minimum )", r"\1, the district sets \2", said))


UNITS = {"afy": "acre-feet a year", "gal_per_year": "gallons a year", "gal_per_day": "gallons a day",
         "afy_per_acre": "acre-feet a year for each acre"}
CITED = re.compile(r"\s*\((?:[^()]|\([^()]*\))*"
                   r"(?:\b(?:Rules?|Sections?|Chapters?|Appendix|Table|Figures?|Article|TAC)\b|§)"
                   r"(?:[^()]|\([^()]*\))*\)")


def _brief(text, least: int = 60) -> tuple[str, bool]:
    """The first clauses of a rule without its section numbers, `least` characters of them or more, and whether
    anything was left out."""
    said = CITED.sub("", _plain(text))
    depth = 0
    for i, c in enumerate(said):
        depth += (c == "(") - (c == ")")
        stop = c == ";" or (c == "." and said[i - 1:i].islower() and re.match(r"\. [A-Z]", said[i:i + 3]))
        if stop and not depth and i >= least:
            return said[:i].strip(), True
    return said, said != _plain(text)


def _plain(text) -> str:
    """A clause of the record as a reader's sentence ends with it: no stop, no dash, days in words."""
    said = str(text or "").strip().rstrip(".").replace(" — ", ", ")
    return re.sub(r"\b20\d\d-\d\d-\d\d\b", lambda m: date(m.group(0)), said)


def _aquifer_name(raw) -> str:
    """'EDWARDS-TRINITY (HIGH PLAINS)' as a sentence writes it."""
    return re.sub(r"[A-Za-z]+", lambda m: m.group(0).capitalize(), " ".join(str(raw or "").replace("_", " ").split()))


# names that the State's maps and its pumping tables shorten, by the aquifer's full name
SHORT_FOR = {"Carrizo": "Carrizo-Wilcox", "Edwards": "Edwards (Balcones Fault Zone)",
             "Edwards-Bfz": "Edwards (Balcones Fault Zone)", "Edwards-Trinity": "Edwards-Trinity (Plateau)",
             "Edwards-Trinity-Plateau": "Edwards-Trinity (Plateau)",
             "Edwards-Trinity-High Plains": "Edwards-Trinity (High Plains)", "Hueco Bolson": "Hueco-Mesilla Bolson",
             "Pecos": "Pecos Valley", "Yegua Jackson": "Yegua-Jackson"}


def _aquifer(raw) -> str:
    return SHORT_FOR.get(_aquifer_name(raw), _aquifer_name(raw))


def _aquifer_shares(f: Facts, name: str = "aquifers", key: str = "AQ_NAME") -> dict[str, tuple[float, float]]:
    """{'Trinity': (share of the tract over it, share where it comes to the surface)}."""
    out: dict[str, tuple[float, float]] = {}
    for a in f.areas(name, 0):
        nm = _aquifer_name(a.p.get(key))
        all_, top = out.get(nm, (0.0, 0.0))
        out[nm] = (all_ + a.share, top + (a.share if str(a.p.get("AQUIFER")) == "1" else 0.0))
    return {k: v for k, v in out.items() if v[0] >= 0.001}


def _aquifers(shares: dict[str, tuple[float, float]]) -> str:
    bits = []
    for nm, (all_, top) in sorted(shares.items(), key=lambda x: -x[1][0]):
        where = ("at the surface" if top >= 0.995 * all_ else "below other rock" if top < 0.001 else
                 f"at the surface on {pct(top)}")
        bits.append(f"{_aquifer(nm)} under {'all' if all_ >= 0.995 else pct(all_)} of it, {where}.")
    return " ".join(bits)


def _r(v: float) -> str:
    """A well's figure as drillers give it: whole from ten on, one decimal under."""
    return f"{v:,.0f}" if v >= 9.95 else f"{v:.1f}".removesuffix(".0")


def _middle(sp, unit: str = "") -> str:
    """'392 ft (middle half 242 to 470)', of few wells their range."""
    if sp is None:
        return "not told"
    if sp.n < 5:
        return f"{_r(sp.half)}{unit}" + (f" ({_r(sp.low)} to {_r(sp.high)})" if sp.n > 1 and sp.low != sp.high else "")
    return f"{_r(sp.half)}{unit} (middle half {_r(sp.q1)} to {_r(sp.q3)})"


def the_wells(f: Facts) -> Section:
    import aquifercondition
    import gwpumpage
    import mag
    import ters
    p, w = Parts(), tractfacts.wells(f.t, f.county)
    county = f"{f.county} County"
    major, minor = _aquifer_shares(f), _aquifer_shares(f, "minor_aquifers", "AQU_NAME")
    names = " / ".join([*major, *minor])
    typical = None
    if w:
        rows, far = [], w["bands"][-1]
        for b in w["bands"]:
            if not b["reports"] and b["miles"] == 0:
                continue
            reach = {0.5: "half a mile", 1.0: "a mile"}.get(b["miles"]) or some(int(b["miles"]), "mile")
            rows.append((f"Within {reach}" if b["miles"] else
                         "At the point" if f.t["basis"] == "point" else "On the tract",
                         f"{b['reports']:,}", f"{b['tested']:,}", _middle(b["depth_ft"], " ft"),
                         _middle(b["gpm"], " gallons a minute")))
        p.append(Table("What drillers reported to the State", ("Distance from the edge", "Wells reported", "Tested",
                                                               "Typical depth of those", "Typical yield"), rows,
                       "Typical means half are lower and half are higher. Most of these yields are the driller's short "
                       "test or estimate. A long pumping test can come out lower."
                       + (" Drillers report monitoring wells and soil borings too, so the first count holds wells "
                          "that never supplied water." if far["tested"] < far["reports"] / 2 else "")))
        band = next((b for b in w["bands"][1:] if b["tested"] >= 5), far)
        typical = band["gpm"].half if band["gpm"] else None
        read = src("State drillers' reports", day=w.get("read")) + "; our count from the edge"
        wet = far["water_ft"]
        p.row("Water level",
              f"In the {few(wet.n)} tested wells within 2 miles that report it, water typically stands "
              f"{n(wet.half)} feet down."
              if wet and wet.n >= 3 else
              "Fewer than three of the tested wells within 2 miles report how far down the water stands."
              if far["tested"] else None, read)
        p.row("Dry holes", f"{cap(some(far['dry'], 'well'))} within 2 miles {'was' if far['dry'] == 1 else 'were'} "
                           "reported as making no water." if far["dry"] else
              "No well within 2 miles was reported as making no water." if far["tested"] else None, read)
        m = w["middle"]
        if m and m["m"] is not None and m["m"] < f.t["reach_m"] + MILE_M:
            p.row("The tested well nearest the middle",
                  f"{n(m['depth_ft'])} feet deep, {way(m['m'])} from the middle. It made "
                  f"{n(m['gpm'])} gallons a minute.",
                  f"State report {m['tracking']}")
    else:
        p.row("Wells drilled nearby", "No driller's report to the State lies within 2 miles.",
              "State drillers' reports")
        f.ask("How deep a well has to go and what it makes",
              "No well report lies within 2 miles. A test well answers it.")
    got = f.near("supply", 5)
    if got:
        on, near = got
        live = [(m_, r) for m_, r in [(0.0, r) for r in on] + near if r.get("status") != "A"]
        said = f"{cap(some(len(live), 'public supply well'))} within 5 miles of the edge." if live else \
            "None within 5 miles of the edge."
        if live and live[0][0] <= 0:
            said += " One stands on the tract."
        elif live:
            said += f" The nearest is {way(live[0][0])} away."
        close = bool(live) and live[0][0] <= propertyline.WELL_EASEMENT_M
        p.row("Public supply wells", said + (" The State wants 150 feet of protected ground around such a well, with "
                                             "no septic drainfield inside." if close else ""),
              src("TCEQ", "data/water/pws_source_wells.json") + (f"; {propertyline.RULES['supply']['cite']}" if close
                                                                 else ""))
        f.link(f"The ground around a public supply well, {propertyline.RULES['supply']['cite']}",
               propertyline.RULES["supply"]["url"]) if close else None
    p.row("Aquifer under the tract", " ".join(x for x in (_aquifers(major), _aquifers(minor)) if x) or
          "The State maps no major or minor aquifer here. Wells may still find water in smaller layers.",
          src("TWDB aquifer maps", layer("aquifers")))
    c = aquifercondition.summary(f.county, names) if names else aquifercondition.summary(f.county)
    if c:
        aq = (c.get("aquifer") or {}).get("trend") or {}
        t, whose = ((aq, f"{c['aquifer_name']} wells") if aq.get("enough_wells") else
                    (c.get("county_trend") or {}, "wells"))
        v = num(t.get("median_depth_change_ft_yr"))
        if v is not None and (t.get("wells") or 0) >= 3:
            falls = v > 0
            same = t["wells_falling" if falls else "wells_rising"] / max(1, t["wells_falling"] + t["wells_rising"])
            mixed = same < 0.6 and abs(v) >= 0.1
            p.row("Is the level dropping?", ("It is mixed. " if mixed else "Yes. " if v >= 0.1 else
                                             "Hardly. " if v > 0 else "No. ")
                  + f"In {few(t['wells'])} measured {whose} in the county the depth to water "
                    f"{'grows' if falls else 'shrinks'} by a typical {n(abs(v))} {'foot' if abs(v) < 1.05 else 'feet'} "
                    f"a year. {cap(some(t['wells_falling'], 'well'))} {'is' if t['wells_falling'] == 1 else 'are'} "
                    f"falling and {few(t['wells_rising'])} {'is' if t['wells_rising'] == 1 else 'are'} rising.",
                  "TWDB well measurements")
            if v >= 1 and not mixed:
                f.hurt(5, f"Water levels in the county's {whose} are dropping about {n(v)} feet a year.")
        else:
            p.row("Is the level dropping?", "Not known. Fewer than three wells in the county have been measured often "
                                            "enough to tell.", "TWDB well measurements")
        f.tell("aquifer_condition")
    g = gwpumpage.summary(f.county, names or None)
    if g and g.get("total"):
        mine = [(mag.keys(_aquifer(r[0])), _aquifer(r[0]), r[1]) for r in g["rows"] if r[3]]
        # the planning number that stands beside is for the same water, and some aquifers the State plans together
        plan = next((a for a in (mag.summary(f.county) or {}).get("aquifers") or []
                     if a.get("first_af") and mine and set(a["keys"]) & set(mine[0][0])), None)
        of = sum(af for keys, _nm, af in mine if set(plan["keys"]) & set(keys)) if plan else mine[0][2] if mine else 0
        said = (f"{county} pumped {g['total']:,} acre-feet of groundwater in {g['year']}"
                + (f", {of:,} of it from the {plan['group'] if plan else mine[0][1]}" if mine else "") + "."
                + (" The State's planning number for "
                   f"{'those aquifers' if ' and ' in plan['group'] else 'that aquifer'} is {plan['first_af']:,} a "
                   "year." if plan else ""))
        p.row("How much is pumped", said, "TWDB")
    held = [x for x in ters.for_county(f.county)
            if ters.aquifer_keys(x["aquifer"]) & ters.aquifer_keys(names)] if names else []
    if held:
        x = held[0]
        p.row("Water in storage",
              f"About {_big(x['total_af'])} acre-feet in the county's {x['aquifer']}, of which {_big(x['p25_af'])} to "
              f"{_big(x['p75_af'])} could be recovered. This is not a yearly supply.",
              f"TWDB, {str(x.get('report_date') or '')[:4]}".rstrip(", "))
        f.tell("recoverable_storage")
    got = f.near("contamination", 10)
    if got is not None:
        first = 0.0 if got[0] else got[1][0][0] if got[1] else None
        p.row("Groundwater contamination", "An open case on the State's list lies on the tract." if first == 0 else
              f"The nearest open case on the State's list is {way(first)} from the edge." if first else
              "No open case on the State's list within 10 miles of the edge.",
              src("TCEQ joint groundwater report", "data/water/gw_contamination.json"))
        if first is not None and first < 0.5 * MILE_M:
            f.hurt(7, "An open groundwater contamination case "
                      f"{'on the tract' if first == 0 else way(first) + ' from the edge'}.")
    f.typical = typical
    on = next((b for b in (w or {}).get("bands", []) if b["miles"] == 0 and b["gpm"]), None)
    if typical is None:
        means = ("Too few wells nearby were tested to say what a well here would make. Drill a test well before "
                 "you count on groundwater.")
    else:
        means = (f"Wells {_reach_words(band['miles'])} typically make about {_gpm(typical)} gallons a minute"
                 + (f", and the ones tested on the tract made {_gpm(on['gpm'].low)} to {_gpm(on['gpm'].high)}" if on
                    and on["gpm"].n > 1 else "")
                 + ". " + ("That is little even for one house." if typical < 2 else
                           "That runs a house with a storage tank. It won't run a neighborhood without a lot of wells."
                           if typical < 25 else "That is plenty for a house, and a shared system needs fewer wells."))
        if typical < 5:
            f.hurt(7, f"Weak wells: the ones tested nearby typically make {_gpm(typical)} gallons a minute.")
        elif typical >= 25:
            f.helped(7, f"Strong wells: the ones tested nearby typically make {_gpm(typical)} gallons a minute.")
    return Section("Wells nearby and the aquifer", means, p)


def _reach_words(miles: float) -> str:
    return "within half a mile" if miles == 0.5 else "within a mile" if miles == 1 else f"within {miles:g} miles"


def _gpm(v: float) -> str:
    """'168', '7.5': a well's yield as one tells it."""
    return f"{v:,.0f}" if v >= 10 else n(round(v, 1))


def _big(v: float) -> str:
    """'11 million', '750,000'."""
    return f"{v / 1e6:.1f}".removesuffix(".0") + " million" if v >= 1e6 else f"{v:,.0f}"


UTILITY_DISTRICTS = {"MUD": "municipal utility district (MUD)", "WCID": "water control district (WCID)",
                     "SUD": "special utility district (SUD)", "FWSD": "fresh water supply district (FWSD)",
                     "MMD": "municipal management district (MMD)"}
# 30 TAC 290.45(b)(1)(C) and (D): systems on wells, 50 homes and more
PER_HOME_GPM, PER_HOME_GAL, SHARED_FROM = 0.6, 200, 50
# what a water right is for, in the State's words and in a reader's
RIGHT_FOR = {"agriculture": "farming", "agriculture - irrigation": "irrigation", "mariculture": "fish farming",
             "agriculture - aquaculture": "fish farming", "agriculture - stockraising": "livestock",
             "agriculture - wildlife management": "wildlife", "game preserves": "wildlife", "public parks": "parks",
             "domestic and livestock": "homes; livestock", "municipal/domestic": "towns; homes",
             "industrial": "industry", "industrial - power generation": "power plants", "hydroelectric": "hydropower",
             "instream": "the stream itself", "recharge": "refilling an aquifer", "other": "other uses"}


def the_supply(f: Facts) -> Section:
    import waterplan
    import waterrights
    import wateruse
    p, county = Parts(), f"{f.county} County"
    maps = src("State utility maps (PUC)", layer("ccn_water"))
    (held, all_), near = _held(f.water), [a for a in f.water if a.share < 0.001]
    # where nobody holds a certificate: a city and a water district serve without one, and some have lines here already
    here = f.serves if all_ < 0.02 else None
    if all_ >= 0.02:
        first = held[0]
        p.row("Who has to serve this land",
              f"{_holders(held)}. A certificate is the right and the duty to serve. It doesn't mean a pipe is there."
              + ("" if all_ >= 0.995 else " Nobody has the duty to serve the rest."), maps)
        f.helped(8 if all_ >= 0.5 else 4,
                 f"{who(first)} has the duty to provide public water to {_all(first.share)} it.")
        f.call(2, who(first),
               "How far is your nearest main, how many homes can you serve now, and who pays for the line?")
    else:
        p.row("Who has to serve this land", ("Nobody. " if not here else "")
              + f"No water company holds a certificate (CCN) here{_edge(held)}." + (
                  "" if not here else
                  f" But the State's map shows the {re.sub(r' System$', '', here)} system serving "
                  f"{_all(f.system.share)} the tract. A city or a water district doesn't need a certificate."
                  if f.system else
                  f" A {'city' if f.town else 'water district'} doesn't need one, so ask {here} whether "
                  "its main reaches the land."), maps + (f"; {f.law('no_certificate')}" if here else ""))
        if f.system:
            f.helped(6, f"By the State's map, {here} already serves {_all(f.system.share)} it with water.")
        if here and (f.system or not f.town):
            f.call(2, here, "Does your water main reach this land, how many homes can you serve now, "
                            "and who pays for the line?")
        if here:
            f.ask("Whether water and sewer pipes reach the land",
                  f"The maps show who can serve it and not where the pipes lie. Ask {here}.")
        if not here:
            f.hurt(6, "No water company has the duty to serve this land.")
            if f.typical is None or f.typical < 25:
                f.limits["water"] = None
    by = [f"{who(a)} (CCN {a.p['CCN_NO']}) " + ("borders the tract" if a.m < TOUCH_M else f"starts {way(a.m)} away")
          for a in near[:3]]
    seen = {_core(who(a)) for a in f.water}
    systems = [a for a in f.areas("pws_areas", 1, "PWSID") if _core(who(a)) not in seen and a != f.system]
    by += [f"the {re.sub(r' System$', '', who(a))} system "
           + ("reaches into the tract" if a.share >= 0.001 else
              "touches it" if a.m < TOUCH_M else f"serves homes {way(a.m)} away") for a in systems[:3]]
    p.row("Neighbors with water", f"{'; '.join(by)}. Ask what they have to spare." if by else
          f"{'No other' if here or all_ >= 0.02 else 'None'} within a mile of the edge on the State's maps.",
          maps + "; TWDB service maps")
    if by and all_ < 0.5 and not here:
        first_ = who((near or systems)[0])
        f.call(3, first_, "Do you have water to spare, would you extend your lines to this land, "
                          "and what would that cost?")
    mud = [a for a in f.areas("water_districts", 5, "DISTRICT_ID") if a.p.get("TYPE") in UTILITY_DISTRICTS]
    on, live = [a for a in mud if a.share >= 0.001], [a for a in mud if a.share < 0.001 and a.p.get("STATUS") == "A"]
    idle = [a for a in mud if a.share < 0.001 and a.p.get("STATUS") != "A"]
    said = (" ".join(f"{a.p['NAME']}, a {UTILITY_DISTRICTS[a.p['TYPE']]}, covers {_all(a.share)} the "
                     f"tract{'' if a.p.get('STATUS') == 'A' else ' and is listed as inactive'}." for a in on[:3])
            or "None covers the tract.")
    if on:
        said += f" Ask what {'it supplies' if len(on) == 1 else 'each supplies'} here and what its tax is."
    if live:
        said += (f" The nearest {'other ' if on else ''}active one is "
                 f"{way(live[0].m) if live[0].m >= TOUCH_M else 'right'} "
                 f"{'from' if live[0].m >= TOUCH_M else 'at'} the edge.")
    if idle:
        said += (f" {cap(some(len(idle), 'district'))} within 5 miles "
                 f"{'is' if len(idle) == 1 else 'are'} listed as inactive.")
    p.row("Utility districts (MUDs)", said + (
        "" if on else " A developer can ask the State to form one. It sells bonds to pay for water, sewer and drainage "
                      "and repays them with a property tax."),
          src("TCEQ district map", layer("water_districts")))
    if on:
        f.hurt(4, f"{on[0].p['NAME']} can tax this land.") if on[0].p.get("STATUS") == "A" else None
    rural, whole = waterplan.county_other(f.county), waterplan.cycle(f.county)
    said = ""
    if rural and rural.get("demand", {}).get("2030") is not None:
        has, wants = rural["existing_supply"].get("2030"), f"{rural['demand']['2030']:,.0f}"
        lack, late = rural["need"].get("2030"), rural["need"].get("2080")
        said = (f"Rural {county} has {has:,.0f} acre-feet a year against a need of {wants} in 2030" if has is not None
                else f"Rural {county} needs {wants} acre-feet a year in 2030")
        said += (f", so it runs {lack:,.0f} short." if lack else f", and runs {late:,.0f} short by 2080." if late else
                 "." if lack is None or late is None else ", and the plan shows no shortage through 2080.")
    if whole and whole.get("need"):
        a, b = whole["need"].get("2030") or 0, whole["need"].get("2080") or 0
        said += (f" Across the county, the users who run short lack {a:,.0f} in 2030 and {b:,.0f} in 2080."
                 if a or b else
                 " No user in the county runs short in the plan.")
    p.row("Is the area short of water?", said.strip() or None, "2027 State Water Plan data")
    if rural and (rural["need"].get("2030") or 0) >= 0.05 * (rural["demand"].get("2030") or 0) > 0:
        f.hurt(4, f"The State's plan has rural {county} short of water by 2030.")
    right = tractfacts.places(f.t, "tceq_water_rights", 25)
    if right:
        m, row = right[0]
        e = waterrights.describe(row["NAME"]).get("entry") or {}
        what = (f" It lets its holder keep {n(float(e['storage_af']))} acre-feet in a lake"
                if num(e.get("storage_af")) else "")
        uses = listed(list(dict.fromkeys(x for u in e.get("uses") or []
                                         for x in RIGHT_FOR.get(str(u).lower(), str(u).lower()).split("; "))))
        what += (f" for {uses}" if what else f" It is for {uses}") if uses else ""
        p.row("River and lake rights",
              f"The nearest one on the map is {'on the tract' if m <= 0 else way(m) + ' from the edge'}."
              + (f"{what}." if what else "") + " Pumping from a creek, river or lake takes a right from the State.",
              src("TCEQ", "data/water/water_rights.json"))
    else:
        p.row("River and lake rights",
              "None on the map within 25 miles of the edge. Pumping from a creek, river or lake takes a right from the "
              "State.", src("TCEQ", "data/water/water_rights.json"))
    master = [a for a in f.areas("watermaster", 0) if a.share >= 0.001]
    p.row("Watermaster",
          f"Yes. The State's {_place(master[0].p)} watermaster meters and polices river water here." if master else
          "None. No State watermaster runs river water here.", src("TCEQ", layer("watermaster")))
    got = f.near("springs", 10)
    if got:
        first = 0.0 if got[0] else got[1][0][0] if got[1] else None
        p.row("Springs", "One is registered on the tract." if len(got[0]) == 1 else
              f"{cap(some(len(got[0]), 'spring'))} are registered on the tract." if got[0] else
              f"The nearest registered spring is {way(first)} from the edge." if first is not None else
              "None is registered within 10 miles of the edge.", src("USGS", "data/water/springs.json"))
        if got[0]:
            f.helped(3, "A registered spring on the tract.")
    use = (wateruse.sources(f.county) or {})
    year = max((y for y in use if y.isdigit()), default=None)
    if year:
        rows = [v for v in use[year].values() if isinstance(v, list)]
        total, wells_, lakes, again = (sum(r[i] for r in rows) for i in range(4))
        if total:
            parts = sorted(((lakes, "from rivers and lakes"), (wells_, "from wells"), (again, "reused")), reverse=True)
            split = listed([f"{x / total * 100:.0f} percent {w}" for x, w in parts if x / total >= 0.005])
            p.row("Water used in the county", f"{total:,.0f} acre-feet in {year}: {split}.", "TWDB")
    table = []
    for size, homes, _road, _says in f.lots.rows:
        if homes >= SHARED_FROM and size <= 2:
            need = homes * PER_HOME_GPM
            table.append((f"{homes:,}", acres(size), f"{need:,.0f} gallons a minute",
                          f"about {max(2 if homes > 250 else 1, math.ceil(need / f.typical)):,}"
                          if f.typical else "not known",
                          f"{homes * PER_HOME_GAL:,} gallons"))
    if table:
        p.append(Table("What a shared system on wells needs before the State approves it",
                       ("Homes", "Lot size", "Wells must make",
                        f"Wells needed at {_r(f.typical)} gallons a minute each" if f.typical else
                        "Wells needed", "Storage"), table,
                       "The State asks for 0.6 gallon a minute and 200 gallons of storage for each home, and at least "
                       f"two wells once there are more than 250 homes. {f.law('shared_wells')}; our arithmetic."))
    lot = f.lots
    if all_ >= 0.5:
        means = (f"{who(held[0])} has the duty to bring water to {'this land' if all_ >= 0.995 else 'most of it'}. Ask "
                 "what it costs to get a main here, and how many homes it can take now.")
    elif here:
        means = (f"Ask {here} for water first. Find out whether a main reaches the land, what it would cost, and how "
                 "many homes it can take now.")
    elif all_ >= 0.02:
        means = (f"{listed([who(a) for a in held[:3]])} {'has' if len(held) == 1 else 'have'} to bring water to "
                 f"{pct(all_)} of the land, and nobody to the rest. "
                 + (f"Ask {f.serves} about that part." if f.serves and _core(f.serves) not in seen else
                    "There the choices are a well on each lot, your own system, or a nearby one that extends its "
                    "lines."))
    elif lot.well and lot.public and lot.well > lot.public:
        means = (f"Lots under {acres(lot.well)} need a public water supply, and nobody has to bring one. The choices "
                 "are to build your own system or to get a nearby one to extend its lines.")
    else:
        means = ("Nobody has to bring public water here. The choices are a well on each lot, your own system, or a "
                 "nearby one that extends its lines.")
    return Section("Water company or shared system", means, p)


TOUCH_M = tractfacts.TOUCH_FT / FT_PER_M


def _core(name: str) -> str:
    """A utility's name without the words that one register writes and another leaves out."""
    return " ".join(w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in {
        "wsc", "water", "system", "supply", "corp", "corporation", "inc", "llc", "lp", "co", "company", "utility",
        "utilities", "the", "special", "sud", "mud", "city", "of", "district", "texas"})


def _place(p: dict) -> str:
    """The name a layer gives an area, whatever it calls the field."""
    return next((str(p[k]).strip().title() for k in ("NAME", "WM_AREA", "AREA", "WATERMASTER", "name") if p.get(k)), "")


GRIDS = {"ERCOT": "ERCOT, the grid that serves most of Texas.", "SPP": "The Southwest Power Pool (SPP), and not ERCOT.",
         "MISO": "The Midcontinent grid (MISO), and not ERCOT.", "WECC": "The Western grid, and not ERCOT."}


def the_power(f: Facts) -> Section:
    import elecprovider
    import largeload
    p = Parts()
    cities = "|".join(a.p["NAME"] for a in f.in_city)
    near = tuple(a.p["NAME"] for a in f.areas("electric_territories", 0, "NAME")
                 if a.share >= 0.001 and elecprovider.drawn(a.p["NAME"]))
    file = elecprovider.on_file(f.county, cities, near)
    # each under the name that people use, and none twice: AEP Texas is two on the lists of the grid's rules
    towns = {elecprovider.spelled(n): n for n in file.names if n in file.likely or n not in file.county}
    rest = {elecprovider.spelled(n): n for n in file.names if elecprovider.spelled(n) not in towns}
    every = {**towns, **rest}; one = next(iter(every)) if len(every) == 1 else None

    def named(name: str) -> str:
        c = num((elecprovider.read(name) or {}).get("retail_customers"))
        return elecprovider.spelled(name) + (f" ({c:,.0f} customers)" if c and c > 0 else "")
    lists = [n for n in towns.values() if not elecprovider.town_of(n)]
    each = {0: "lists", 1: "lists", 2: "both list"}.get(len(lists), "list")
    told = [f"{t} has an electric utility of its own, {named(n)}." if (t := elecprovider.town_of(n)) else
            f"{listed([named(x) for x in lists])} {each} {file.town} among the towns "
            f"{'they serve' if len(lists) > 1 else 'it serves'}." for n in towns.values() if n not in lists[1:]]
    if one:
        told.append(f"{'It' if told else named(every[one])} is the only electric utility on file across {f.county} "
                    "County.")
    elif rest:
        told.append(f"{cap(few(len(rest)))} {'other ' if towns else ''}electric "
                    f"{'utility works' if len(rest) == 1 else 'utilities work'} across {f.county} County: "
                    f"{listed([named(n) for n in rest.values()])}.")
    more = [t for t in elecprovider.own_towns(f.county) if t not in map(elecprovider.town_of, towns.values())]
    if more:
        told.append(f"The {'city' if len(more) == 1 else 'cities'} of {listed(more)} "
                    f"{'has its' if len(more) == 1 else 'have their'} own.")
    if not one:
        told.append("The Public Utility Commission's online map shows which one holds the land.")
        f.link("Map of electric service areas, Public Utility Commission of Texas", elecprovider.state_map())
    drew = src("Federal utility territory map", layer("electric_territories"))
    p.row("Who serves it", " ".join(told),
          src("The utilities' own lists of the places they serve", day=elecprovider.read_on())
          + f"; {drew[0].lower()}{drew[1:]}")
    ask = "What does it cost to bring power to these lots, which substation would feed them, and does it have room?"
    first = one or (elecprovider.spelled(file.likely[0]) if len(file.likely) == 1 else None)
    if first:
        f.call(4, first, "Is this land yours to serve? " + ask)
    else:
        f.call(4, "The electric utility", "The Public Utility Commission's online map shows whose land this is to "
                                          "serve. Ask that utility: " + ask[0].lower() + ask[1:])
    if one:
        f.helped(3, f"{one} is the only electric utility on file across the county.")
    else:
        f.ask("Whose power lines reach the land",
              "More than one utility works around here. The Public Utility Commission of Texas keeps the exact lines "
              "on a map that anyone can open.")
    hv, kv, sub = f.num("grid_hv_m"), f.num("grid_hv_kv"), f.num("substation_m")
    if hv is not None:
        p.row("Big power lines", f"The nearest {f'{kv:.0f}-kilovolt ' if kv else ''}line is {way(hv)} from the middle"
              + (f" and the nearest substation {way(sub)}" if sub is not None else "")
              + ". Lines that size feed substations. They don't feed houses.", "Federal and open line maps")
    for c in _crossed(f, "transmission"):
        p.row("A line across the tract", c, "Federal and open line maps; our measurement")
    g = largeload.grid({**f.rec, "parcel.electric_utility": f.rec.get("parcel.electric_utility") or "NONE",
                        "parcel.in_city": cities or "NONE"})
    p.row("Which grid", GRIDS.get(str(g.get("grid"))) if not g.get("open") else
          "The record doesn't settle it: the utilities here can be on either of two grids. Ask the "
          "one that serves the land.", "Public Utility Commission of Texas")
    turbines, solar = tractfacts.places(f.t, "wind_turbines", 60), tractfacts.places(f.t, "solar_projects", 60)
    said = (f"The nearest wind turbine is {way(turbines[0][0])} from the edge." if turbines and turbines[0][0] > 0 else
            f"{cap(some(sum(m <= 0 for m, _ in turbines), 'wind turbine'))} on the tract." if turbines else
            "No wind turbine within 60 miles.")
    if solar:
        mw = num(solar[0][1].get("MW_AC"))
        said += (f" The nearest solar plant is {way(solar[0][0])} away" if solar[0][0] > 0 else
                 " A solar plant is on the tract") + (f" ({n(mw)} megawatts)" if mw else "") + "."
    else:
        said += " No solar plant within 60 miles."
    p.row("Wind and solar", said, "USGS and Berkeley Lab")
    if turbines and turbines[0][0] < 2 * MILE_M:
        f.hurt(5, "Wind turbines "
               + ("on the tract." if turbines[0][0] <= 0 else f"{way(turbines[0][0])} from the edge."))
    means = (f"{first} is the {'only utility on file across this county' if one else 'likely utility here'}, so call "
             "it first. Ask whether the land is its to serve, and then what the lines cost." if first else
             "Look up early whose land this is to serve. That one utility sets what the lines cost and how long they "
             "take.")
    return Section("Electric service", means, p)


def _crossed(f: Facts, kind: str) -> list[str]:
    """What crosses the tract, measured inside its line: 'A 138-kilovolt line crosses for 2,310 feet …'."""
    out = []
    for c in (f.geo or {}).get("crossings") or []:
        if not str(c.get("kind") or "").startswith(kind):
            continue
        ft, row, d = num(c.get("crossing_m")), num(c.get("row_acres")), num(c.get("diameter_in"))
        if kind == "transmission":
            what = f"A {num(c['kv']):.0f}-kilovolt line" if num(c.get("kv")) else "A power line"
        else:
            holds = str(c.get("commodity") or "").lower().strip()
            what = f"A {f'{d:g}-inch ' if d else ''}{holds} pipeline".replace("  ", " ")
        out.append(f"{what} crosses it" + (f" for {ft * FT_PER_M:,.0f} feet" if ft else "")
                   + (f". Its strip takes about {n(row)} acres" if row else "") + ". No house can stand in it.")
    return out


def the_pipes(f: Facts) -> Section:
    p = Parts()
    rrc = "Railroad Commission of Texas"
    crossed = _crossed(f, "pipeline")
    for c in crossed:
        p.row("A pipeline across the tract", c, f"{rrc}; our measurement")
    gas, what, looked = f.num("gas_pipeline_m"), f.v("gas_pipeline_commodity"), f.num("pipeline_checked_m")
    if gas is not None:
        p.row("Natural gas",
              f"The nearest {str(what).lower() if what else 'gas'} pipeline is {way(gas)} from the middle. Ask the gas "
              "company whether anyone would extend a line to homes. A big pipeline is not a tap.",
              f"{rrc} pipeline map")
    elif looked is not None:
        p.row("Natural gas",
              f"No gas pipeline within {way(looked)} of the middle. Plan on propane or all-electric homes.",
              f"{rrc} pipeline map")
    elif not crossed:
        f.ask("Gas and oil pipelines",
              "The State's pipeline map isn't loaded for this tract. It is free on the Railroad Commission's website.")
    old = f.near("wellbores", 0.5)
    if old is not None:
        on, by = len(old[0]), len(old[1])
        p.row("Old oil and gas wells", (f"The State has {some(on, 'record')} of a well hole on the tract and {few(by)} "
                                        "more within half a mile. Find each one before you draw lots, because a house "
                                        "can't stand on an old well." if on else
                                        f"None on the tract. The State has {some(by, 'record')} of a well "
                                        "hole within half a mile." if by else
                                        "The State has no record of one on the tract or within half a mile."),
              f"{rrc} well records")
        if on:
            f.hurt(6, f"{cap(some(on, 'oil or gas well hole'))} on the tract, by the State's records.")
    for key, item, far, one, where in (("orphans", "Orphaned wells", 20, "orphaned well",
                                        "data/water/orphan_wells.json.gz"),
                                         ("injection", "Injection and disposal wells", 15, "injection or disposal well",
                                          "data/water/uic_wells.json.gz"),
                                         ("oil_waste", "Oilfield waste sites", 40, "commercial oilfield waste site",
                                          "data/water/rrc_waste_sites.json")):
        got = f.near(key, far)
        if got is None:
            continue
        on, by = got
        p.row(item, (f"{cap(some(len(on), one))} on the tract." if on else "None on the tract." if by else
                     f"None on the tract or within {far} miles of it.")
              + (f" The nearest {'other ' if on else ''}one is {way(by[0][0])} from the edge." if by else ""),
              src(rrc, where))
        if on:
            f.hurt(8, f"{cap(some(len(on), one))} on the tract.")
        elif by and by[0][0] < MILE_M / 2 and key != "injection":
            f.hurt(5, f"{cap(_an(one))} {way(by[0][0])} from the edge.")
    p.row("Minerals", "Who owns them is a title question. It isn't on any public map.", "Title company")
    means = ("A pipeline crosses the tract. Lay the lots out around its strip, and read its easement." if crossed else
             "No pipeline we measured crosses the tract, so none limits your layout." if f.geo and not any(
                 "pipeline" in str(x) for x in f.geo.get("unmeasured") or []) else
             "Check for pipelines before you draw lots.")
    if old and old[0]:
        means += " Old oil or gas wells limit where houses can go."
    return Section("Gas lines, oil lines and oil and gas", means, p)


def _an(s: str) -> str:
    return ("an " if s[:1].lower() in "aeiou" else "a ") + s


def the_internet(f: Facts) -> Section:
    p = Parts()
    m, looked = f.num("fiber_m"), f.num("fiber_checked_m")
    book = "FCC broadband filing, June 2021"
    if m is not None:
        name, more, down = f.v("fiber_provider") or "A company", f.num("fiber_providers"), f.num("fiber_down_mbps")
        others = f" and {some(int(more) - 1, 'other company', 'other companies')}" if more and more > 1 else ""
        fast = f", up to {down:,.0f} megabits a second" if down else ""
        p.row("Fiber", f"{name}{others} reported fiber in the block around the middle{fast}. One connected house is "
                       "enough for a block to count." if m <= 0
              else f"None reported around the middle. The nearest block with fiber is {way(m)} "
                   f"away ({name}{others}{fast}).", book)
        if m <= 0:
            f.helped(4, "A company reports fiber in this block.")
        elif m > 5 * MILE_M:
            f.hurt(3, f"The nearest reported fiber is {way(m)} away.")
        f.tell("fiber")
    elif looked is not None:
        p.row("Fiber", f"No company reports fiber within {way(looked)} of the middle.", book)
        f.hurt(3, f"No fiber reported within {way(looked)}.")
        f.tell("fiber")
    else:
        p.row("Fiber", "The federal broadband file isn't loaded for this tract, so we have nothing to report.",
              "FCC broadband map, not loaded")
        f.ask("Internet by address",
              "The federal broadband file isn't loaded for this tract. The FCC's map shows it address by address.")
    return Section("Internet", "Ask before you promise it to buyers.", p)


HWY = {"IH": "I-{}", "US": "US {}", "SH": "SH {}", "SL": "Loop {}", "LP": "Loop {}", "SS": "Spur {}",
       "TL": "toll road {}", "BI": "Business I-{}", "BU": "Business US {}", "BS": "Business SH {}",
       "BF": "Business FM {}", "FM": "FM {}", "RM": "RM {}", "FS": "FM {} Spur", "RS": "RM {} Spur", "UP": "US {} Spur",
       "UA": "US {} Alternate", "PR": "Park Road {}", "RE": "Recreational Road {}", "RR": "Ranch Road {}",
       "CR": "County Road {}"}
ROUTE = re.compile(r"([A-Z]{2})\s*0*(\d+)\s*([A-Z]*)")


def _route(m: re.Match[str]) -> str:
    kind, number, letter = m.groups()
    return HWY.get(kind, f"{kind} {{}}").format(number + letter)


def _highway(p: dict) -> str | None:
    """'I-35', 'US 281', 'Loop 7', 'toll road 183A' of the State's 'IH0035', 'TL0183A'."""
    m = ROUTE.fullmatch(str(p.get("HWY") or "").strip())
    return _route(m) if m and m[1] != "BF" else None


BUSY = 1000                                                 # vehicles a day: below it, growth is no traffic to speak of


def the_roads(f: Facts) -> Section:
    import levees
    import low_water_crossings
    import numpy as np
    import sitelines
    p, front = Parts(), (f.geo or {}).get("frontage") or []
    share = num((f.geo or {}).get("frontage_share"))
    total = 0.0
    if front:
        named: dict[str, float] = {}
        for x in front:
            nm = str(x.get("name") or sitelines.ROAD_SYS.get(str(x.get("system") or "")) or "an unnamed road")
            named[nm] = named.get(nm, 0.0) + (num(x.get("ft")) or 0.0)
        total = sum(named.values())
        top = sorted(named.items(), key=lambda x: -x[1])
        f.road = top[0][0] if re.search(r"\d", top[0][0]) else None
        p.row("Frontage", "; ".join(f"{nm}: {ft:,.0f} feet" for nm, ft in top[:6]) + "."
              + (f" Together {total:,.0f} feet" + (f", {_part(share)} the boundary." if share else ".")
                 if len(top) > 1 else ""),
              "Mapped roads within 20 meters of the line; our measurement")
        if total >= 1000:
            f.adds["long road frontage" if total >= 5280 else "road frontage"] = None
            f.helped(6, f"Long frontage: {total:,.0f} feet on {some(len(top), 'public road')}.")
    elif f.geo and not any("road" in str(x) for x in f.geo.get("unmeasured") or []):
        p.row("Frontage", "None on a mapped public road. Ask the title company how the land is reached.",
              "TxDOT road map; our measurement")
        f.limits["access"] = None
        f.hurt(9, "No frontage on a mapped public road.")
        f.call(2, "A title company",
               "How is this land legally reached? Is there an easement, and is it wide enough for a public street?")
    else:
        m, looked = f.num("nearest_road_m"), f.num("road_checked_m")
        nm = f.v("nearest_road") or sitelines.ROAD_SYS.get(str(f.v("nearest_road_sys") or "")) or "a mapped road"
        p.row("Nearest road", f"{nm}, {way(m)} from the middle. Frontage isn't measured yet." if m is not None else
              f"No mapped public road within {way(looked)} of the middle. It may have no legal access."
              if looked is not None else None,
              "TxDOT road map")
        if m is None and looked is not None:
            f.hurt(9, "No mapped public road near it.")
        if m is None and looked is None:
            f.ask("Road frontage", "The road map isn't loaded for this tract.")
    p.row("Driveways and entrances",
          "The State's highway department (TxDOT) issues the permits on State roads: FM, RM, SH and US. The county or "
          "city does it for its own.", "TxDOT; the county")
    roads = tractfacts.lines(f.t, "highways", 30, _highway)
    top_ = list(roads.items())[:6]
    if top_:
        exits = tractfacts.places(f.t, "interchanges", 40)
        far = next((x for x in roads.items() if x[0].startswith("I-") and x not in top_), None)
        p.row("Main highways", f"Miles from the edge: {miles(top_ + ([far] if far else []))}."
              + (f" The nearest freeway exit is {way(exits[0][0]) + ' away' if exits[0][0] > 0 else 'on the tract'}."
                 if exits else " No freeway exit within 40 miles."),
              src("TxDOT", facility("highways")) + "; OpenStreetMap")
        if roads[top_[0][0]] < 1 * MILE_M:
            f.helped(4, f"{top_[0][0]} is {way(top_[0][1]) + ' away' if top_[0][1] > TOUCH_M else 'at its edge'}.")
    bridges = [(m, b) for m, b in tractfacts.places(f.t, "bridges", 8) if b.get("CLOSED") or b.get("POSTED")
               or (num(b.get("CLEARANCE_FT")) or 99) < 14]
    p.row("Weak or low bridges",
          f"{cap(some(len(bridges), 'bridge'))} within 8 miles {'is' if len(bridges) == 1 else 'are'} closed, posted "
          f"with a load limit or low. {'It' if len(bridges) == 1 else 'The nearest'} is "
          f"{way(bridges[0][0]) + ' from the edge' if bridges[0][0] > 0 else 'on the tract'}"
          + (f", over {_crosses(bridges[0][1]['CROSSES'])}" if bridges[0][1].get("CROSSES") else "")
          + ". Check the route for trucks." if bridges else "None closed, load-posted or low "
                                                            "within 8 miles of the edge.",
          "National Bridge Inventory")
    lat, lon, reach = f.t["lat"], f.t["lon"], f.t["reach_m"]
    wet = [c for c in low_water_crossings.near(lat, lon, reach + 3 * MILE_M) if c.get("lat") and c.get("lon")]
    held = propertyline.Held(np.array([c["lat"] for c in wet]), np.array([c["lon"] for c in wet]), wet.__getitem__)
    by = propertyline._points(f.t, held, 3 * MILE_M)
    p.row("Low-water crossings",
          f"{cap(some(len(by), 'low-water crossing'))} within 3 miles of the edge. "
          + ("It is " if len(by) == 1 else "The nearest is ")
          + ("on the tract" if by[0][0] <= 0 else way(by[0][0]) + " away")
          + (". It floods in hard rain." if len(by) == 1 else ". They flood in hard rain.") if by else
          "None is mapped within 3 miles of the edge.", "Regional flood plans, 2023")
    used = {"main line": "main line", "branch line": "branch line"}
    rail = tractfacts.lines(f.t, "rail", 30, lambda q: used.get(str(q.get("CLASS"))))
    xing = tractfacts.places(f.t, "rail_crossings", 30)
    if rail:
        kind, m = next(iter(rail.items()))
        p.row("Railroad", f"A {kind} "
              + ("crosses or touches the tract." if m <= TOUCH_M else f"runs {way(m)} from the edge.")
              + (f" The nearest road crossing is {way(xing[0][0])} away." if xing else ""),
              "Federal Railroad Administration")
        if m < 0.25 * MILE_M:
            f.hurt(5, "A railroad crosses it or runs along its edge." if m <= TOUCH_M else
                   f"A railroad {way(m)} from the edge.")
    else:
        p.row("Railroad", "None in use within 30 miles of the edge.", "Federal Railroad Administration")
    air = [(m, a) for m, a in tractfacts.places(f.t, "airports", 30)][:4]
    p.row("Airports", f"Miles from the edge: {miles((_airport(a), m) for m, a in air)}." if air else
          "None open to the public within 30 miles.",
          "TxDOT")
    out = levees.evacuation_near(lat, lon) or {}
    near = out.get("nearest")
    p.row("Evacuation route",
          f"The nearest hurricane evacuation route is {way(near[1])} from the middle." if near else None,
          "TxDOT")
    job = f.num("txdot_project_m")
    if job is not None:
        p.row("Planned highway work", f"{f.v('txdot_project') or 'A TxDOT project'}, {way(job)} from the middle.",
              "TxDOT project list")
        f.tell("project")
    else:
        f.ask("Planned highway work",
              "TxDOT's project list isn't loaded for this tract. TxDOT's Project Tracker shows it on a map.")
    counts = tractfacts.traffic(f.t)[:6]
    if not counts:
        p.row("Vehicles a day", "The State counts traffic on no road within 10 miles of the edge.",
              src("TxDOT", facility("aadt")))
    else:
        year = int(counts[0]["year"] or 0)
        head = ("Counting spot", "Miles from the edge", *(str(year - b) for b in (19, 10, 5)), str(year))
        p.append(Table("Vehicles a day", head, [(cap(_road(c["road"])), _mi1(c["m"]), *(
            f"{c['before'][b]:,}" if c["before"][b] else "not counted" for b in (19, 10, 5)),
                                                 f"{c['now']:,}") for c in counts],
            f"TxDOT yearly counts. {src('The file was', facility('aadt')).replace(', read', ' read')}."))
        c = counts[0]
        was = c["before"][10]
        if was and c["m"] < 2 * MILE_M and c["now"] >= 1.5 * was and c["now"] >= BUSY:
            f.adds["growing traffic beside it"] = None
            f.helped(5, f"Traffic on {_road(c['road'])} grew from {was:,} to {c['now']:,} vehicles a day in ten years.")
    means = (f"The tract has {total:,.0f} feet on public roads." if total else
             "Check how the land is reached before anything else." if
             f.geo else "We haven't measured the frontage yet.")
    means += " Frontage on a map is not proof of legal access, so have the title company confirm it."
    return Section("Roads and traffic", means, p)


def _mi1(m: float) -> str:
    return "0" if m < TOUCH_M else "under 0.1" if m < 0.05 * MILE_M else f"{m / MILE_M:.1f}"


def _road(name) -> str:
    """'RM 1174' of 'RM1174', 'W 34th' of 'W 34TH', and 'a local road' of the count file's '-', 'FC 0' and '257508'."""
    s = str(name or "").strip()
    m = ROUTE.fullmatch(s)
    if not re.search(r"[A-Za-z]", s) or m and m[2] == "0":
        return "a toll road" if m and m[1] == "TL" else "a local road"
    return _route(m) if m else spell(s)


# what a bridge stands over where the register gives it no name, and the register's short words
NAMELESS = {"arroyo", "bayou", "branch", "canal", "channel", "control", "creek", "ditch", "drain", "drainage", "draw",
            "flood", "floodway", "gully", "irrigation", "lateral", "local", "railroad", "relief", "river", "road",
            "slough", "storm", "stream", "street", "unnamed", "wash"}
WATERS = {"BYU": "BAYOU", "CK": "CREEK", "CR": "CREEK", "CRK": "CREEK", "BR": "BRANCH", "FK": "FORK", "RV": "RIVER",
          "RI": "RIVER", "HCFCD": "FLOOD CONTROL"}


def _crosses(raw) -> str:
    """'a drainage ditch' of 'DRAINAGE DITCH', 'Keegans Bayou' of 'KEEGANS BYU', 'the Leon River', 'I-30 US 67'."""
    s = re.sub(r"\bIH ?(?=\d)", "I-", re.sub(r"\bCR (?=\d)", "COUNTY ROAD ", str(raw)))
    s = spell(" ".join(WATERS.get(w.strip(".,"), w) for w in s.split()))
    if set(s.lower().split()) <= NAMELESS:
        return s.lower() if s.endswith(("Drainage", "Relief", "Control")) else _an(s.lower())
    return ("the " if s.endswith("River") else "") + s


def _airport(a: dict) -> str:
    return re.sub(r"\s+(Municipal|Regional|County)?\s*Airport$", "",
                  " ".join(str(a.get("NAME") or a.get("FAA") or "an airport").split()))


CLASSES = ("Under 1 acre", "1 to 2", "2 to 5", "5 to 10", "10 to 50", "50 to 200", "200 and up")


def next_door(f: Facts) -> Section:
    import sitelines
    p, means = Parts(), "Drive the fence before you buy. Maps miss what a neighbor built last year."
    if f.index:
        con, files = f.index
        rows, outlined = tractfacts.parcels(con, files, f.t, 1.0, f.apn)
        got = tractfacts.neighbours(f.t, rows)
        table = [(f"Within {'a quarter mile' if b['miles'] == 0.25 else 'a mile'}",
                  f"{b['n']:,}", *(f"{k:,}" for k in b["by_size"]),
                  acres(round(b["half_under"], 1)) if b["half_under"] is not None else "none") for b in got["bands"]]
        p.append(Table("The parcels around it, by size in acres",
                       ("Distance from the edge", "Parcels", *CLASSES, "Half are under"), table,
                       "Parcels of 40 acres and more count by their own boundary, smaller ones by their middle."
                       if outlined else
                       "Each parcel counts by its middle."))
        by = got["touching"]
        if by:
            p.row("Touching the tract",
                  f"{cap(some(len(by), 'parcel'))} of 40 acres or more {'comes' if len(by) == 1 else 'come'} within "
                  f"100 feet. The largest is {acres(round(by[0], 1))}.", "State parcel files; our count")
        near = got["bands"][-1]
        if near["n"] >= 20 and near["half_under"] < 10:
            means = ("The land has already been cut up around this tract: half the parcels within a mile are under "
                     f"{acres(round(near['half_under'], 1))}. That shows what size has been cut here.")
            f.helped(6, f"Small lots already surround it. Half the {near['n']:,} parcels within a mile are under "
                        f"{acres(round(near['half_under'], 1))}.")
        elif near["n"] and near["half_under"] >= 50:
            means = ("This is still large-acreage country: half the parcels within a mile are over "
                     + acres(round(near["half_under"])) + ".")
            f.hurt(3, "Few small lots nearby yet. Half the parcels within a mile are over "
                      f"{acres(round(near['half_under']))}.")
    else:
        f.ask("The size of the parcels next door", "This report was made without the statewide parcel list.")
    name, kind, m = f.v("protected_area"), f.v("protected_area_kind"), f.num("protected_area_m")
    if name:
        said = {"fee": f"The middle of the tract lies inside {name}, which is public land. Check that this "
                       "land is for sale at all.",
                "easement": f"The middle of the tract lies under a conservation easement ({name}). Its limits on "
                            "building stay with the land.",
                "designation": f"The middle of the tract lies inside {name}, a managed area.",
                "proclamation": f"The tract lies inside the outer boundary of {name}. Private land "
                                "inside it stays private."}.get(str(kind))
        p.row("Parks, refuges and easements", said or (f"{name} is {way(m)} from the middle." if m is not None
                                                       else f"The middle lies inside {name}."),
              "USGS Protected Areas Database")
        if kind in ("fee", "easement"):
            f.hurt(10, f"{'Public land' if kind == 'fee' else 'A conservation easement'} covers "
                       "the middle of the tract.")
        f.tell("protected")
    elif f.looked("protected_area"):
        p.row("Parks, refuges and easements", "None on the map at the middle of the tract.",
              "USGS Protected Areas Database")
    else:
        f.ask("Parks, refuges and conservation easements next door",
              "The federal map of protected land isn't loaded for this tract.")
    bases = [a for a in f.areas("military", 10, "NAME")]
    if bases:
        base = bases[0]
        p.row("Military bases",
              f"{base.p['NAME']} covers {_all(base.share)} the tract. Check that this land is for sale at all."
              if base.share >= 0.02 else
              f"{base.p['NAME']} {'touches the tract' if base.m <= 0 else 'is ' + way(base.m) + ' from the edge'}. Ask "
              "about noise and flight paths.",
              "Federal map of military land")
        if base.m < 2 * MILE_M:
            f.hurt(10 if base.share >= 0.02 else 4,
                   f"{base.p['NAME']} covers {_all(base.share)} it." if base.share >= 0.02 else
                   f"{base.p['NAME']} {'touches it' if base.m <= 0 else 'is ' + way(base.m) + ' away'}.")
    got_ = f.near("towers", 5)
    if got_:
        on, by_ = got_
        tall = lambda r: f"{r['ft']:,.0f} feet" if num(r.get("ft")) else "height not given"
        said = (f"One stands on the tract ({tall(on[0])})." if len(on) == 1 else
                f"{cap(some(len(on), 'tower'))} on the tract, the tallest "
                f"{max(num(r.get('ft')) or 0 for r in on):,.0f} feet." if on else "")
        said += " Ask for its lease and its easements." if on else ""
        said += (f" {'Others stand' if on else 'The nearest stand'} "
                 + listed([f"{way(m_)} away ({tall(r)})" for m_, r in by_[:3]]) + "." if len(by_) > 1
                 else f" {'Another stands' if on else 'The nearest stands'} {way(by_[0][0])} away ({tall(by_[0][1])})."
                 if by_ else "")
        p.row("Towers", said.strip() or "None listed within 5 miles of the edge.",
              src("FAA obstacle file", facility("obstacles")))
    air = tractfacts.places(f.t, "airports", 30)
    ft, _why = sitelines.faa_notice_height_ft(air[0][0] if air else None)
    close = (f"{_airport(air[0][1])} airport "
             f"{'lies on the tract' if air[0][0] <= 0 else 'is ' + way(air[0][0]) + ' away'}" if air else "")
    p.row("Height limit",
          f"{cap(close)}. This close, almost any building needs a notice to the FAA first." if ft < 35 else
          f"Anything taller than about {ft:,.0f} feet needs a notice to the FAA.", "14 CFR 77.9")
    if ft < 60:
        f.hurt(5 if ft < 35 else 4,
               f"{cap(close)}, so {'almost any building' if ft < 35 else f'anything over {ft:,.0f} feet'} "
               "needs a notice to the FAA.")
    got_ = f.near("quarries", 10)
    if got_:
        on, by_ = got_
        if on or by_:
            m_, r = (0.0, on[0]) if on else by_[0]
            stuff = listed([str(x) for x in r.get("materials") or [] if x != "other"][:3])
            size = num(r.get("acres_disturbed"))
            p.row("Quarries", f"The nearest active one is {'on the tract' if m_ <= 0 else way(m_) + ' from the edge'}"
                  + (f": {', '.join(x for x in (stuff, acres(round(size, 1)) if size else '') if x)}"
                     if stuff or size else "") + ".",
                  src("TCEQ quarry register", "data/water/apo_sites.json"))
            if m_ < MILE_M:
                f.hurt(6, f"An active quarry {'on the tract' if m_ <= 0 else way(m_) + ' from the edge'}. Expect "
                          "trucks, dust and blasting.")
        else:
            p.row("Quarries", "No active one within 10 miles of the edge.",
                  src("TCEQ quarry register", "data/water/apo_sites.json"))
    return Section("Next door", means, p)


# words of the federal list that are no proper names: it writes 'Whooping crane' beside 'Texas fatmucket'
LIVING = set("amphipod beetle bracted bushy butterfly cuckoo diamond diminutive false fatmucket foxglove fountain "
             "gladecress gypsum harvestman hornshell leopard meshweaver minnow mucket orb peppered pigtoe piping "
             "plover prostrate rabbitsfoot salamander sharpnose shiner silvery smalleye southwestern springsnail "
             "tryonia whooping yellow-billed".split())


def _species(name) -> str:
    """'the whooping crane' of 'Whooping crane', 'the Pecos sunflower' of 'Pecos (=puzzle, =paradox) sunflower'."""
    words = re.sub(r"\(=[^)]*\)|\[no common name\]", "", str(name)).split()
    said = " ".join(w.lower() if w.lower() in LIVING else w for w in words)
    return f"a {said} without a common name" if str(name).startswith("[") else f"the {said}"


def the_wild(f: Facts) -> Section:
    import edwardsplan
    import heritage
    p, marks = Parts(), []
    fws = src("U.S. Fish and Wildlife Service", layer("critical_habitat"))
    live = f.areas("critical_habitat", 5, "SPECIES")
    on, by = [a for a in live if a.share >= 0.001], [a for a in live if a.share < 0.001]
    names = listed([_species(a.p["SPECIES"]) for a in on[:4]])
    p.row("Mapped critical habitat", (f"{cap(_all(min(1.0, max(a.share for a in on))))} the tract is critical habitat "
                                      f"for {names}. A project that needs any federal permit has to clear it with the "
                                      "Fish and Wildlife Service first." if on else
                                      f"None on the tract. The nearest is {way(by[0].m)} away, "
                                      f"for {_species(by[0].p['SPECIES'])}." if by and by[0].m >= TOUCH_M else
                                      f"It touches the edge of the tract, for {_species(by[0].p['SPECIES'])}."
                                      if by else
                                      "None on the tract or within 5 miles of it."), fws)
    p.row("Protected animals and plants",
          "Our maps don't show where they live outside mapped habitat. Clearing the habitat of a listed species can "
          "take a federal permit. A biologist's survey shows whether there is any.", "Endangered Species Act")
    f.call(1, "A wildlife biologist",
           "Does any protected animal or plant live on the tract, and where? This can change the whole plan, so do it "
           "before you pay an engineer.") if on or (by and by[0].m < MILE_M) else \
        f.ask("Protected animals and plants", "A biologist's survey answers it.")
    if on:
        f.hurt(9, f"Critical habitat for {names} on the tract.")
    wet = _taken(f, "wetlands")
    if wet is not None:
        p.row("Wetlands", f"{acres(round(wet, 1))} mapped. Filling any of it can take an Army Corps permit."
              if wet >= 0.05 else
              "None mapped on the tract.", "National Wetlands Inventory")
    elif f.num("wetland_m") is not None:
        p.row("Wetlands", f"The nearest mapped one is {way(f.num('wetland_m') or 0)} from the middle. Filling any can "
                          "take an Army Corps permit.",
              "National Wetlands Inventory")
    old = heritage.nrhp_near(f.t["lat"], f.t["lon"])
    if old is not None:
        k, near = len(old["inside"]) + len(old["edge"]), len(old["near"])
        p.row("Historic places", ("The middle of the tract lies in or at the edge of a place on the National Register."
                                  if k else
                                  f"{cap(some(near, 'place'))} on the National Register within a mile of the middle."
                                  if near else
                                  "None on the National Register within a mile of the middle.")
              + " Archeological sites are kept off the public map.", "National Park Service")
        if k:
            f.hurt(4, "A place on the National Register of Historic Places at the middle of the tract.")
            marks.append("The land touches a place on the National Register. Ask the Texas Historical Commission what "
                         "that means for your plans.")
    got = f.near("cemetery", 2)
    if got:
        on_, by_ = got
        first = 0.0 if on_ else by_[0][0] if by_ else None
        law = propertyline.RULES["cemetery"]
        close = first is not None and first < 0.25 * MILE_M
        p.row("Cemeteries", (f"{'One is' if len(on_) == 1 else cap(few(len(on_))) + ' are'} mapped on the tract. "
                             "Graves keep their ground, and families keep the right to reach them." if on_ else
                             f"One is mapped {way(first)} outside the edge." if first is not None else
                             "None is mapped on the tract or within 2 miles of it.")
              + (" Map points are rough, so have the surveyor find its real edge." if close else ""),
              "USGS place names" + (f"; {law['cite']}" if on_ else ""))
        if on_:
            f.link(f"Cemeteries, {law['cite']}", law["url"])
            f.hurt(6, "A cemetery is mapped on the tract.")
            marks.append("A cemetery is mapped on the tract. Have the surveyor mark it before anyone draws lots.")
    zones = [a for a in f.areas("edwards_zones", 0, "TYPE") if a.share >= 0.001]
    p.row("Edwards Aquifer rules",
          " ".join(f"{cap(_all(a.share))} the tract lies in the {_zone(a.p['TYPE'])}." for a in zones)
          + (" See the State's Edwards plan above." if f.edwards else
             f" The State's rules for it name eight counties, and {f.county} isn't one of them."
             if f.county not in edwardsplan.COUNTIES else
             " There the State's rules are for tanks and not for houses."
             if all(str(a.p["TYPE"]) == "Edwards Aquifer Transition Zone" for a in zones) else "") if zones else
          "Do not apply. The tract is outside every Edwards zone.",
          src("TCEQ", layer("edwards_zones")))
    means = ("Check this before you spend on engineering. One protected species can move a road or a whole phase."
             if on else
             f"{' '.join(marks)} The maps are thin, so walk the land with someone who knows." if marks else
             "Nothing here is mapped as a stop sign, but the maps are thin. Walk the land with someone who knows.")
    return Section("Wildlife, wetlands and history", means, p)


def _zone(kind) -> str:
    """'aquifer's recharge zone' of 'Edwards Aquifer Recharge Zone'."""
    said = str(kind or "Edwards zone").replace("Edwards Aquifer", "aquifer's")
    for word in ("Zone", "Recharge", "Contributing", "Transition", "Within The", "Within the"):
        said = said.replace(word, word.lower())
    return said


# geometry.py's word for a layer that did not answer, by the constraint's key
UNMEASURED = {"sfha": "flood (", "steep": "slope"}


def _taken(f: Facts, key: str) -> float | None:
    """The acres of one constraint measured inside the line, 0 where it was measured and holds none, None unmeasured."""
    if not f.geo or any(str(x).startswith(UNMEASURED.get(key, key)) for x in f.geo.get("unmeasured") or []):
        return None
    return sum(num(c.get("acres")) or 0.0 for c in f.geo.get("constraints") or [] if c.get("key") == key)


def _school(name) -> str:
    said = str(name or "")
    for word, short in (("Consolidated Independent School District", "CISD"), ("Independent School District", "ISD"),
                        ("Common School District", "CSD")):
        said = said.replace(word, short)
    return said.strip()


@functools.lru_cache(maxsize=1)
def _ratings() -> tuple[dict, str]:
    path = os.path.join(ROOT, "data", "facilities", "tea_accountability.json")
    if not os.path.exists(path):
        return {}, ""
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    return d.get("districts") or {}, str(d.get("_year") or "")


def _districts(f: Facts) -> list[tractfacts.Area]:
    return [a for a in f.areas("school_districts", 0, "GEOID") if a.share >= 0.001]


def the_services(f: Facts) -> Section:
    p, held = Parts(), _districts(f)
    whole = max(1.0, sum(a.share for a in held))           # (two drawings can overlap along their line)
    p.row("School districts" if len(held) > 1 else "School district",
          listed([f"{_school(a.p['NAME'])} {'covers the whole tract' if a.share >= 0.995 else pct(a.share / whole)}"
                  for a in held]) + "." if held else None,
          "Census district maps")
    table, year = _ratings()
    said, silent = [], []
    for a in held:
        rows = table.get(str(a.p.get("KEY") or "")) or []
        here = [r for r in rows if len(rows) == 1 or str(r.get("county")).upper() == f.county.upper()]
        mine = here[0] if here else None
        if mine and mine.get("overall_rating"):
            score, kids = num(mine.get("overall_score")), num(mine.get("students"))
            said.append(f"{_school(a.p['NAME'])}: {mine['overall_rating']}"
                        + (f", {score:.0f} out of 100" if score is not None else "")
                        + (f", {kids:,.0f} students" if kids else "") + ".")
        else:
            silent.append(_school(a.p["NAME"]))
    if silent:
        said.append(f"We find no rating for {listed(silent, 'or')} in the State's file.")
    p.row("Ratings", " ".join(said) or None, f"Texas Education Agency, {year}")
    for kind, item in (("school", "Nearest schools"), ("fire", "Fire stations"), ("hospital", "Hospitals")):
        got = tractfacts.places(f.t, "structures", 40, kind)[:3]
        extra = " The federal map can miss volunteer stations." if kind == "fire" else ""
        p.row(item, f"Miles from the edge: {miles((_place_name(q), m) for m, q in got)}.{extra}" if got else
              f"None on the federal map within 40 miles.{extra}", src("USGS", facility("structures")))
        for what, far, weight, called in (("fire", 10, 3, "fire station on the map"), ("hospital", 30, 2, "hospital")):
            if kind == what and not got:
                f.hurt(weight, f"No {called} within 40 miles.")
            elif kind == what and got[0][0] > far * MILE_M:
                f.hurt(weight, f"The nearest {called} is {way(got[0][0])} away.")
    f.ask("Which emergency services district covers it",
          "It isn't on our map. The county can say, and some counties want its signature on the plat.")
    f.tell("schools", "services")
    fire = tractfacts.places(f.t, "structures", 40, "fire")
    means = (f"{cap(few(len(held)))} school districts split the tract, so lots across the line will pay different "
             "taxes and go to different schools. " if
             len(held) > 1 else "")
    means += ("Fire response is a long drive." if fire and fire[0][0] > 5 * MILE_M else
              "A fire station is close." if fire and fire[0][0] < 3 * MILE_M else
              "Ask buyers' questions first: schools, fire and ambulance.")
    return Section("Schools and services", means, p)


def _place_name(q: dict) -> str:
    """'Spicewood Elementary' of 'Spicewood Elementary School'."""
    return re.sub(r"\s+(School|Fire Department|Volunteer Fire Department)$",
                  "", str(q.get("NAME") or "unnamed").strip())


@functools.lru_cache(maxsize=1)
def _permits() -> dict:
    path = os.path.join(ROOT, "data", "facilities", "permits.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return {str(r.get("name") or "").removesuffix(" County").lower(): r
                for r in (json.load(fh).get("counties") or {}).values()}


def the_taxes(f: Facts) -> Section:
    import landtax
    import market
    import programgeo
    p, county, held = Parts(), f"{f.county} County", _districts(f)
    town = f.in_city[0].p["NAME"] if f.in_city and f.in_city[0].share >= 0.995 else None
    said, year, lost = [], None, []
    for a in held[:3]:
        name = _school(a.p["NAME"])
        r = landtax.rates_for(f.county, town, name) or {}
        year = r.get("year") or year
        both = bool(r.get("county") and r.get("isd"))          # (a rate of 0 in the State's table is one not given)
        lost += [x for x, rate in ((county, r.get("county")), (name, r.get("isd"))) if not rate and x not in lost]
        if said and r.get("isd"):
            said.append(f"In the {name} part the school rate is {r['isd']:.4f}.")
        elif not said and (r.get("county") or r.get("isd")):
            units = [f"{x} {rate:.4f}" for x, rate in ((county, r.get("county")), (name, r.get("isd"))) if rate]
            units += [f"the city of {town} {r['city']:.4f}"] if r.get("city") is not None else []
            said.append(f"Per $100 of value in {year}: {' plus '.join(units)}"
                        + (f", {r['total']:.2f} percent together." if both else "."))
    for a in f.in_city if said else []:
        name = a.p["NAME"]
        rate = (landtax.rates_for(f.county, name) or {}).get("city")
        if rate is None:
            lost.append(name)
        elif name != town:
            said.append(f"The part inside {name} pays the city's {rate:.4f} on top.")
    if lost and year:
        said.append(f"We find no rate for {listed(lost, 'or')} in the State's table. The appraisal district can give "
                    "it.")
    p.row("Tax rate",
          " ".join([*said, "Emergency, hospital, water and other districts come on top."]) if said else None,
          f"Texas Comptroller, {year} rates")
    land, built = f.num("land_value"), f.num("improvement_value")
    p.row("On the tax roll", (f"Land ${land:,.0f}" + (f", improvements ${built:,.0f}" if built else "")
                              + ". These are the appraisal district's figures for taxes. They are not a price.")
          if land else None, "Tax roll")
    codes = [c for c in dict.fromkeys(re.split(r"[,;/ ]+", str(f.v("state_land_use") or "").upper())) if c]
    words = [f"{c}, {STATE_CODES[c if c in STATE_CODES else c[:1]]}" for c in codes if c in STATE_CODES
             or c[:1] in STATE_CODES]
    farm = any(c in ("D1", "D2") for c in codes)
    p.row("Land use on the roll", f"State code {'; '.join(words)}."
          + (" Confirm the land's status with the appraisal district." if farm else "") if words else None, "Tax roll")
    p.row("Rollback tax",
          "When open-space land changes use, the owner owes the tax that was saved in each of the last three years, "
          "only on the part that changes. It becomes a lien on that land.", f.law("rollback"))
    if farm or not words:
        f.hurt(2, "If it is taxed as open space, turning it into lots brings a bill for three years of saved taxes.")
    zone = [a for a in f.areas("opportunity_zones", 0) if a.share >= 0.001]
    acs = market.acs_for(f.v("tract_geoid"), f.county)
    if acs:
        cell = lambda k: (acs["row"].get(k) or [None])[0]
        lived, own, worth, built_, pay = (num(cell(k)) for k in ("B25003_001", "B25003_002", "B25077_001", "B25035_001",
                                                                 "B19013_001"))
        where = "Homes in the county" if acs["level"] == "county" else "Homes in this census tract"
        bits = [f"{lived:,.0f} lived in" + (f", {own / lived * 100:.0f} percent by their owners" if own else "") + "."
                if lived else "",
                f"Half are worth more than ${worth:,.0f}." if worth and worth < 2_000_000 else "",
                f"Half were built after {built_:.0f}." if built_ else "",
                f"The typical household earns ${pay:,.0f} a year." if pay and pay < 250_001 else ""]
        p.row(where, " ".join(b for b in bits if b), "U.S. Census, 2020 to 2024")
    h = market.hpi_for(f.v("tract_geoid"), f.county) or {}
    series, last = {int(y): v for y, v in (h.get("county_series") or {}).items() if v}, h.get("last_year")
    if last and series.get(last):
        chg = [(b, (series[last] / series[last - b] - 1) * 100) for b in (1, 5, 10) if series.get(last - b)]
        p.row("House prices in the county",
              f"{cap(listed([f'{_updown(v)} since {last - b}' for b, v in chg]))}, as of {last}." if chg else None,
              "Federal Housing Finance Agency")
    else:
        p.row("House prices in the county", "The federal house price index has no figure for this county.",
              "Federal Housing Finance Agency")
    houses = (_permits().get(f.county.lower()) or {}).get("single_family") or {}
    new = {y: v for y, v in houses.items() if v is not None}
    p.row("New houses permitted",
          f"{', '.join(f'{v:,} in {y}' for y, v in sorted(new.items()))}, whole county." if new else
          "No place in the county reports building permits to the Census, so new houses aren't counted there.",
          "Census Building Permits Survey")
    farms = ((market.ag_for(f.county) or {}).get("census") or {}).get("2022") or {}
    if num((farms.get("farms") or [None])[0]) and num((farms.get("acres") or [None])[0]):
        p.row("Farms in the county",
              f"{farms['farms'][0]:,.0f} farms and ranches on {farms['acres'][0]:,.0f} acres in 2022.",
              "USDA Census of Agriculture")
    usda = programgeo.usda_at(f.t["lat"], f.t["lon"])
    p.row("Rural home loans", None if usda is None else "This area is too built up for USDA rural housing loans."
          if usda.get("in") else
          "The area is eligible for USDA rural housing programs."
          + (" The line is close, so check the address." if usda.get("near") else ""), "USDA")
    p.row("Tax-credit areas",
          f"{cap(_all(zone[0].share))} the tract is a federal Opportunity Zone." if zone
          else "None. It is not an Opportunity Zone.",
          src("U.S. Treasury", layer("opportunity_zones")))
    if zone:
        f.helped(3, "In a federal Opportunity Zone." if zone[0].share >= 0.995 else
                 f"{cap(pct(zone[0].share))} of it is in a federal Opportunity Zone.")
    f.tell("tax", "incentives")
    means = ("The land is probably taxed as open space now. When you turn it into lots, the county collects three "
             "years of the taxes that were saved." if farm else
             "Check how the land is taxed now. Open-space land that becomes lots owes three years of saved taxes.")
    return Section("Taxes and market", means, p)


def _updown(v: float) -> str:
    return f"{'up' if v >= 0 else 'down'} {abs(v):.1f} percent"


HAZARD_CLASS = {"High": "high", "Significant": "significant", "Low": "low"}


def the_storms(f: Facts) -> Section:
    import designstorm
    import flashflood
    import flood_events
    import impaired
    import levees
    import nidams
    import nfip_communities
    p, county, la, lo = Parts(), f"{f.county} County", f.t["lat"], f.t["lon"]
    creek, m = f.v("stream_name"), f.num("stream_m")
    basins = [str(a.p["SUBBASIN"]) for a in f.areas("huc8", 0, "SUBBASIN") if a.share >= 0.05 and a.p.get("SUBBASIN")]
    said = f"The nearest creek on the map is {creek}, {way(m)} from the middle. " if creek and m is not None else ""
    said += (f"The land drains through the {listed(basins[:3])} watershed{'s' if len(basins) > 1 else ''}." if basins
             else "")
    p.row("Drainage", said.strip() or None, "USGS")
    d = designstorm.depths(la, lo) or {}
    p.row("Design storms, 24 hours",
          f"10-year {d['10yr']:.1f} inches, 25-year {d['25yr']:.1f}, 100-year {d['100yr']:.1f}. Engineers size "
          "ditches, culverts and ponds for these." if d.get("100yr") else None, "NOAA Atlas 14")
    close = flood_events.near(la, lo)
    if close:
        last = max(close, key=lambda e: str(e["begin"]))
        dead = sum(int(e.get("deaths_direct") or 0) + int(e.get("deaths_indirect") or 0) for e in close)
        p.row("Floods nearby", f"{cap(some(len(close), 'flood report'))} within 2 miles of the middle since 1996"
              + (f", with {some(dead, 'death')}" if dead else "")
              + f". {'It' if len(close) == 1 else 'The latest'} was on {date(last['begin'])}.",
              "NOAA Storm Events")
        if dead:
            f.hurt(5, f"A flood within 2 miles of the middle killed {some(dead, 'person', 'people')}.")
    whole = flood_events.county_summary(f.county)
    if whole and whole.get("events"):
        p.row("County record",
              f"{some(whole['events'], 'flood event')} in {some(whole['episodes'], 'storm')} since 1996"
              + (f", with {some(whole['deaths'], 'death')}" if whole.get("deaths") else "") + "."
              + (f" The latest was on {date(whole['latest']['begin'])}." if whole.get("latest") else ""),
              "NOAA Storm Events")
    c = flashflood.cell(la, lo)
    p.row("Flash-flood index",
          f"{c['ffhi']:.2f} on a scale of 0 to 1, the State's {c['class']} class."
          if c and c.get("ffhi") is not None else None,
          "TWDB, provisional")
    if c and str(c.get("class")) in ("high", "very high"):
        f.hurt(4, f"The State rates flash-flood hazard {c['class']} here.")
    whose = f.in_city[0].p["NAME"] if f.city_share > 0.5 else county
    key = ((nfip_communities.city(whose) or {}).get("cid") if f.city_share > 0.5 else
           (nfip_communities.county(f.county) or (None,))[0])
    # (FEMA's book lists every community that takes part: who is not in it, does not)
    if key:
        com = nfip_communities.community(key) or {}
        joined = str(com.get("joined") or "")[:4]
        rating, off = num(com.get("crs_class")), num(com.get("sfha_discount_pct"))
        p.row("Flood insurance", (f"{whose} has been in the federal flood insurance program since {joined}." if joined
                                  else
                                  f"{whose} is in the federal flood insurance program.") + (
            f" Its rating is {rating:.0f}, which " + (f"takes {off:.0f} percent off in the floodplain." if off
                                                      else "gives no discount.") if rating else
            " It has no rating, so buyers get no discount.") if com.get("participating") else
            f"{whose} is not in the federal flood insurance program. Buyers can't get federal flood insurance, and "
            "lenders may refuse land in the floodplain.", src("FEMA", "data/water/nfip_communities.json"))
        if not com.get("participating"):
            f.hurt(6, f"{whose} is not in the federal flood insurance program.")
    else:
        f.ask("Whether federal flood insurance is sold here",
              "FEMA's list doesn't tell us. Ask the city's or the county's floodplain office.")
    p.row("Building in the floodplain",
          f"Takes a floodplain permit from the {'city' if f.city_share > 0.5 else 'county'} before you start.",
          "44 CFR 60.3")
    got = f.near("dams", 8)
    if got:
        on, by = got
        rows = [(0.0, r) for r in on] + by
        if rows:
            m_, r = rows[0]
            if on:                                         # (of several on the land, the one that would do most harm)
                r = min(on, key=lambda q: ("High", "Significant", "Low").index(q["hazard"])
                        if q.get("hazard") in ("High", "Significant", "Low") else 9)
            at = nidams.stream(r.get("river"))
            says = f"{cap(some(len(rows), 'dam'))} within 8 miles"
            if on:
                says += (", on the tract" if len(rows) == 1 else
                         f", {'all' if len(on) == len(rows) else few(len(on))} of them on the tract")
                says += ". The riskiest is" if len(on) > 1 else "," if at else ""
            else:
                says += f". {'It' if len(rows) == 1 else 'The nearest'} is {way(m_)} from the edge"
            says += f" {at}" if at else ""
            facts = [f"{num(r['height_ft']):.0f} feet high" if num(r.get("height_ft")) else "",
                     f"{HAZARD_CLASS[r['hazard']]} hazard" if r.get("hazard") in HAZARD_CLASS else ""]
            said = ", ".join(x for x in facts if x)
            says += (f" {said}." if len(on) > 1 and not at else f" ({said}).") if said else "."
            worst = next(((x, q) for x, q in rows if q.get("hazard") == "High"), None)
            if worst and worst[1] is not r:
                says += (" The nearest one rated high hazard, where a failure would likely kill, "
                         f"is {way(worst[0])} away.")
            p.row("Dams", says + " Check whether the land is below one.",
                  src("National Inventory of Dams", "data/water/nid_dams.json"))
            if worst and worst[0] < 2 * MILE_M:
                f.hurt(4, f"A high-hazard dam {'on the tract' if worst[0] <= 0 else way(worst[0]) + ' from the edge'}.")
        else:
            p.row("Dams", "None within 8 miles of the edge.",
                  src("National Inventory of Dams", "data/water/nid_dams.json"))
    lev = levees.levee_at(la, lo)
    if lev is not None:
        p.row("Levees", "The middle of the tract lies behind a levee. Ask who keeps it up and what FEMA says of it."
              if lev.get("in") else
              "A levee stands at the middle of the tract." if lev.get("edge") else
              f"The nearest one is {way(lev['nearest'][1])} from the middle." if lev.get("nearest") else
              "None within 2 miles of the middle.",
              "Army Corps of Engineers")
        if lev.get("in"):
            f.hurt(5, "The middle of the tract lies behind a levee.")
    bad = impaired.nearest(la, lo)
    water = re.sub(r"\s*/\s*", "/", str(bad["segment"]["name"])).rstrip(".") if bad else ""
    p.row("Polluted streams",
          f"On the State's list of polluted waters: {water}, {'at' if bad['m'] <= 0 else way(bad['m']) + ' from'} the "
          "middle." if bad else "None on the State's list within 6 miles of the middle.", "TCEQ, 2026")
    rise = levees.slr_at(la, lo, f.county) if levees.slr_in_scope(f.county) else None
    if rise:
        p.row("Sea level", "The middle of the tract goes under water at high tide once the sea rises "
                           f"{feet(rise['connected'])}." if rise.get("connected") else
              "The middle of the tract stays dry with 10 feet of sea level rise.", "NOAA")
        if rise.get("connected"):
            f.hurt(5, "The middle of the tract is under water at high tide with "
                      f"{feet(rise['connected'])} of sea level rise.")
    took = _taken(f, "sfha")
    f.tell("design_storm", "levees", "sea_level", "flash_flood_risk")
    return Section("Flooding and storm water", (
        "Little of the tract is in the floodplain, but storms still have to be planned for. " if took is not None
                                                and f.geo and took < 0.05 * f.geo["gross_acres"] else
        "Read this with the floodplain figures above. ") + "Size the drainage for a big storm and keep "
                                                           "houses well above the creeks.", p)


def the_weather(f: Facts) -> Section:
    import drought
    import droughthistory
    import evaporation
    import hazards
    import prismnormals
    import reservoirs
    import seismicity
    p, county, la, lo = Parts(), f"{f.county} County", f.t["lat"], f.t["lon"]
    rain = prismnormals.at(la, lo)
    if rain:
        wet = sorted(sorted(range(12), key=lambda i: -rain["months_mm"][i])[:3])
        names = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December")
        p.row("Rain", f"About {rain['annual_in']:.0f} inches in a normal year. The wettest months are "
                      f"{listed([names[i] for i in wet])}.",
              "PRISM")
        f.tell("rainfall")
    pan = evaporation.quad_at(la, lo)
    p.row("Evaporation", f"A pond loses about {pan['mean']['gross_evaporation']:.0f} inches a year." if pan else None,
          "TWDB")
    f.tell("evaporation") if pan else None
    past, now = droughthistory.record(f.county), drought.status(f.county)
    said = ""
    if past:
        said = ("Half the county or more has been in at least moderate drought in "
                f"{past['full']['share_at_or_worse']['D1'] * 100:.0f} percent of the weeks since 2000.")
    if now:
        dry, bad = now["cumulative"].get("D0") or 0, now["cumulative"].get("D1") or 0
        said += (f" On {date(now['valid_start'])}, " + (f"{bad:.0f} percent of the county was in drought." if bad >= 0.5
                                                        else
                                                        f"{dry:.0f} percent of the county was abnormally dry "
                                                        "and none was in drought." if dry >= 0.5 else
                                                        "none of the county was in drought."))
    p.row("Drought", said.strip() or None, "U.S. Drought Monitor")
    lake = reservoirs.nearest(la, lo)
    if lake:
        r = lake["reservoir"]
        full = num(r.get("percent_full"))
        p.row("Nearest lake",
              f"{r['full_name']}, {way(lake['m'])} from the middle"
              + (f", {'less than 1' if full < 1 else f'{full:.0f}'} percent full on {date(r['timestamp'])}"
                 if full is not None else "")
              + ".", "TWDB")
    else:
        p.row("Nearest lake", "None of the water-supply lakes that the State measures lies within "
                              f"{reservoirs.RADIUS_M / MILE_M:.0f} miles of the middle.", "TWDB")
    sky = hazards.severe_near(la, lo)
    if sky:
        big = sky.get("hail_max")
        p.row("Hail", f"{cap(some(sky['hail_n'], 'report'))} within 10 miles of the middle since 1996."
              + (f" The largest stone was {n(float(big[0]))} inches." if big else ""), "NOAA")
        t = sky.get("tornado_nearest") or {}
        p.row("Wind and tornadoes",
              f"{cap(some(sky['wind_n'], 'damaging-wind report'))} since 1996 and "
              f"{some(sky['tornado_n'], 'tornado track')} since 1950, all within 10 miles of the middle."
              + (f" The closest passed {way(t['m'])} from it in {str(t['date'])[:4]}." if t.get("m") else ""),
              "NOAA")
        f.tell("severe_weather")
    fire = f.v("whp_class")
    p.row("Wildfire", f"Federal rating at the middle: {fire.lower()}." if fire else None, "U.S. Forest Service, 2023")
    if fire and fire.lower() in ("high", "very high"):
        f.hurt(4, f"Wildfire hazard is rated {fire.lower()} at the middle of the tract.")
    risk, plan = hazards.nri_for(f.v("tract_geoid"), f.county), []
    if risk and risk["row"].get("RISK_RATNG"):
        row, top = risk["row"], hazards.nri_hazards(risk["row"])
        whose, among = (("The county", "counties") if risk["level"] == "county" else
                        ("This census tract", "census tracts"))
        p.row("All natural hazards together",
              f"{whose} rates “{str(row['RISK_RATNG']).lower()}” among all U.S. {among}, at "
              f"{float(row['RISK_SCORE']):.0f} out of 100 on the federal index." + (
                  f" {cap(listed([x[0] for x in top[:5]]))} {'rates' if len(top) == 1 else 'rate'} high." if top
                                                               else ""),
              "FEMA National Risk Index")
        f.tell("hazard_index")
        plan = [PLAN_FOR.get(x[0].lower(), x[0].lower()) for x in top[:3]]
    shook = seismicity.nearby(la, lo)
    if shook is not None:
        k, big = shook["n"], shook.get("largest")
        p.row("Earthquakes",
              f"{cap(some(k, 'earthquake'))} on file within 15 miles of the middle"
              + (f", the largest of magnitude {big[0]['mag']:.1f}" if k and big else "")
              + ".", src("USGS", "data/water/seismicity.json.gz"))
        if k and big and big[0]["mag"] >= 4:
            f.hurt(4, f"Earthquakes up to magnitude {big[0]['mag']:.1f} within 15 miles.")
    rad = hazards.radon_for(f.county)
    zones = {1: "High zone. Plan for radon vents under slabs.", 2: "Middle zone.", 3: "Low zone."}
    p.row("Radon", zones.get(rad["zone"]) if rad else None, "EPA")
    f.tell("radon") if rad else None
    air = [a for a in f.areas("nonattainment", 0) if a.share >= 0.001]
    p.row("Air rules", "The tract lies in a federal nonattainment area for "
                       f"{listed(list(dict.fromkeys(_pollutant(a.p['POLLUTANT']) for a in air)))}. That mostly touches "
                       "large plants, not homes." if air else "The area meets every federal air standard.",
          src("EPA", layer("nonattainment")))
    f.tell("air")
    return Section("Weather, fire and earthquakes",
                   "Wildfire is the one to plan for: wide roads, two ways out, and brush cleared around houses."
                   if fire and fire.lower() in ("high", "very high") else
                   f"Plan for {listed(plan)}. The federal index rates {'them' if len(plan) > 1 else 'that'} high here."
                   if plan else
                   "Expect hail, dry spells and brush to clear around houses."
                   + (" The federal index rates no hazard high here." if risk else ""), p)


# the federal index's names of hazards as a sentence writes them
PLAN_FOR = {"heat wave": "heat waves", "cold wave": "cold waves", "tornado": "tornadoes", "hurricane": "hurricanes",
            "inland flooding": "flooding", "strong wind": "strong winds", "winter weather": "winter weather",
            "ice storm": "ice storms", "earthquake": "earthquakes", "landslide": "landslides"}


def _pollutant(name) -> str:
    """'8-hour ozone', 'dust (PM-10)'."""
    said = str(name)
    return f"dust ({said})" if said.startswith("PM") else said.lower()


def the_dirt(f: Facts) -> Section:
    p = Parts()
    rows = (("registered", "Fuel tanks", "registered tank site", 8, "data/facilities/tceq_sites.meta.json", 5),
            ("tanks", "Leaking tanks", "reported tank leak", 10, "data/water/lpst_sites.json", 7),
            ("cleanup", "Voluntary cleanups", "cleanup site", 10, "data/water/remediation_sites.json", 6),
            ("corrective", "Industrial cleanups", "corrective-action site", 15, "data/water/remediation_sites.json", 7),
            ("superfund", "Superfund sites", "Superfund site", 25, "data/facilities/tceq_sites.meta.json", 8),
            ("waste", "Landfills and waste plants", "landfill or waste facility", 40,
             "data/facilities/tceq_sites.meta.json", 7),
            ("outfalls", "Wastewater outfalls", "permitted wastewater outfall", 10, "data/water/outfalls.json", 4))
    clear, seen = [], []
    for key, item, one, far, where, weight in rows:
        got = f.near(key, far)
        if got is None:
            continue
        on, by = got
        says = (f"{cap(some(len(on), one))} on the tract." if on else "")
        says += (f" The nearest {'other ' if on else ''}one is {way(by[0][0])} from the edge." if by else
                 f" {'No other' if on else 'None'} within {far} miles of the edge.")
        if key == "registered":
            says += " The State's map leaves out tank sites it has no position for, so ask locally too."
        # (a Superfund site is measured to the boundary that EPA draws, where that is nearer than TCEQ's point)
        p.row(item, says.strip(), src("EPA and TCEQ" if key == "superfund" else "TCEQ", where))
        first = 0.0 if on else by[0][0] if by else None
        if first is not None and first < MILE_M / 2:
            f.hurt(weight, f"{cap(_an(one)) if len(on) < 2 else cap(some(len(on), one))} "
                           f"{'on the tract' if on else way(first) + ' from the edge'}.")
            seen.append(one)
        elif key != "outfalls":
            clear.append((one, MILE_M * far if first is None else first))
    kinds = {one for one, _m in clear}
    if {"reported tank leak", "cleanup site", "corrective-action site", "Superfund site",
        "landfill or waste facility"} <= kinds:
        least = min(10, int(min(m for _one, m in clear) / MILE_M))
        what = "tank site, " if "registered tank site" in kinds else ""
        if least >= 1:
            f.helped(5, f"No {what}leaking tank, cleanup site or landfill on the State's lists "
                        f"within {some(least, 'mile')}.")
    f.call(8, "An environmental firm",
           "Would you do a Phase I on this land? Look first at "
           + (listed(["the " + x for x in dict.fromkeys(seen)]) if seen else "old dumps, tanks and stock pens") + ".")
    means = (f"{cap(some(len(seen), 'thing'))} near the fence {'needs' if len(seen) == 1 else 'need'} a look: "
             f"{listed(list(dict.fromkeys(_an(x) for x in seen)))}. " if seen else
             "Nothing listed is close by. ")
    f.tell("property_line")
    return Section("Contamination and unwanted neighbors",
                   means + "This is a first look and not an environmental study. A lender will want a Phase I.", p)


# --------------------------------------------------------------------- the report --

ORDER = ("the_tract", "the_ground", "the_approval", "the_overlay", "the_septic", "the_water_rules", "the_wells",
         "the_supply", "the_power", "the_pipes", "the_internet", "the_roads", "next_door", "the_wild", "the_services",
         "the_taxes", "the_storms", "the_weather", "the_dirt")
SHOWN = 6                                                  # what helps and what hurts: the weightiest six of each


def _weightiest(said: list[tuple[int, str]]) -> list[str]:
    return list(dict.fromkeys(text for _w, text in sorted(said, key=lambda x: -x[0])))[:SHOWN]


def _short(f: Facts) -> str:
    """The first page's three sentences: how big and where, what the rules allow, what stands in the way of more."""
    lot = f.lots
    kind = listed([w for w, on in (("big", f.acres >= 1000), ("steep", "slope" in f.limits),
                                   ("low", "the floodplain" in f.limits)) if on])
    where = ("inside " + listed([a.p["NAME"] for a in f.in_city]) if f.city_share > 0.995 else
             "partly inside " + listed([a.p["NAME"] for a in f.in_city])
             if f.in_city else "outside every city")
    out = [f"{cap(_an(f'{kind} tract'.strip()))} in {_side(f)}, {where}"
           + (f", with {listed(list(f.adds))}" if f.adds else "") + "."]
    if f.limits:
        held = listed(list(f.limits))
        out.append(f"City zoning applies{'' if f.city_share > 0.995 else ' to that part'}, and so do limits of the "
                   f"land: {held}." if f.in_city else
                   f"Zoning doesn't limit it. {cap(held)} {'does' if len(f.limits) == 1 else 'do'}.")
    own = [(size, k) for size, k, _road, says in lot.rows if says.startswith("Meets")]
    if lot.held:
        out.append(f"We give no lot count, because {lot.held}.")
    elif own and own[0][1]:
        size, k = own[0]
        out.append("With a well and septic on every lot, "
                   f"{'the State allows' if f.basis == 'state' else 'the rules allow'} lots of {acres(size)} or "
                   f"more{', by a study we have,' if f.basis == 'reported' else ','} and about {k:,} of those "
                   f"fit{'' if lot.measured else ' if every acre can be used'}.")
        if lot.public and lot.well and lot.public < lot.well:
            served = [a for a in f.water if a.share >= 0.02]
            out.append("Anything smaller needs a public water supply" + (
                f", and {who(served[0])} has the duty to bring "
                f"it{'' if served[0].share >= 0.995 else ' to ' + pct(served[0].share) + ' of the tract'}."
                if served else f", and {f.serves} is the one to ask." if f.serves else
                ", and no company has the duty to bring one."))
        if f.basis != "read":
            out.append(f"We haven't read {f.county} County's own rules, which may ask for more.")
    return " ".join(out)


def _lot_table(f: Facts) -> Table | None:
    lot = f.lots
    rows = [(cap(acres(size)), f"{k:,}",
             f"{road:,.0f}" if road >= 0.95 else f"{road:.1f}", says) for size, k, road, says in lot.rows if k]
    if not rows:
        return None
    own = next((i for i, (_s, k, _r, says) in enumerate(x for x in lot.rows if x[1]) if says.startswith("Meets")), None)
    net = f"{n(lot.net)} usable acres" if lot.measured else f"{n(lot.net)} acres"
    note = (f"How we count: {net}, less a {STREET_FT:.0f}-foot strip for streets, divided by the lot size. This is "
            "arithmetic and not a layout. ")
    note += ("Steep ground can sit inside a bigger lot, so a drawn plan may do better on the large sizes. "
             if lot.measured else
             "Nobody has measured the floodplain, wetlands and steep ground inside its line yet, so the "
             "real numbers will be lower. ")
    return Table("", ("Lot size", "Lots that fit", "Miles of new road", "What the rules say"), rows,
                 note + "Road miles are a rule of thumb, about 255 feet for each two-acre lot.", own)


def _calls(f: Facts) -> list[tuple[str, str]]:
    """Who to call, the cheap calls that can stop the deal first; one office is one row, with all its questions."""
    f.call(9, "A title company and a surveyor",
           "Is there legal access from each road? What easements, leases, mineral rights and restrictions are "
           "recorded?")
    one: dict[str, list[str]] = {}
    for _order, whom, what in sorted(f.calls, key=lambda x: x[0]):
        said = one.setdefault(whom, [])
        if what not in said:
            said.append(what)
    return [(whom, " ".join(said)) for whom, said in one.items()]


def _unknown(f: Facts) -> list[tuple[str, str]]:
    first = [("Whether it is for sale, or at what price", "We don't know. This report leaves prices out on purpose."),
             ("Title, easements, minerals and a boundary survey", "A title company and a surveyor answer these."),
             ("Whether a well on this land will make enough water",
              "A test well answers it. Neighbors' wells only give you the odds."),
             ("What kind of septic system each lot can have", "Holes in the ground answer it."),
             ("Whether the utilities will serve it, and for how much", "Each one tells you in a letter.")]
    return list(dict((*first, *f.unknown)).items())


def _more(f: Facts) -> list[tuple[str, str]]:
    """The passages that a row above shortened, and every line the platform holds on this tract that no row tells whole,
    in its own words."""
    import sitelines
    out = list(f.full)
    for key, line in sitelines.LINES.items():
        said = line(f.rec) if key not in f.told else None
        said = present.line(key, said) if said and present.ON else present.unscored(said or "")
        if said:
            out.append((key.replace("_", " "), said.replace("**", "")))
    return out


def build(rec: dict, county: str, apn: str, geo: dict | None = None, index=None, today: str | None = None,
          more: bool = True) -> Report:
    """The report of one tract. `rec`: its record with its outline (geometry.rings, or rings and parcel.part_rings).
    `geo`: its acreage as measured inside its line (geometry.py), where a person has had it measured. `index`: (a DuckDB
    connection, the statewide index's files of the counties within a mile), for the parcels around it. `more=False`
    leaves the appendix out. ValueError where the tract has no position."""
    import datetime as dt
    day = today or os.environ.get("ACRE_TODAY") or dt.date.today().isoformat()
    f = Facts(rec, county, apn, geo, index, day)
    sections = [s for s in (globals()[name](f) for name in ORDER) if s and s.parts]
    size = f"About {about(f.acres)}" if f.acres else "A tract"
    size += f" on {f.road}" if f.road else ""
    return Report("Property report",
                  f"{size} in {_side(f)}, Texas", date(day), f.terms(), _short(f), _lot_table(f),
                  _weightiest(f.helps), _weightiest(f.hurts),
                  _calls(f), sections, _unknown(f), list(f.links.items()), _more(f) if more else [])


# ------------------------------------------------------------------- as a page --

CSS = """
@page { size: Letter; margin: 0.65in 0.7in 0.75in;
  @bottom-left { content: "FOOT"; font: 7.5pt "Helvetica Neue", Arial, sans-serif; color: #46534b; }
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 7.5pt "Helvetica Neue", Arial, sans-serif;
    color: #46534b; } }
* { box-sizing: border-box; }
body { margin: 0; background: #fff; color: #16201a;
  font: 15px/1.5 Inter, "IBM Plex Sans", -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif; }
.page { max-width: 860px; margin: 0 auto; padding: 34px max(20px, env(safe-area-inset-right)) 60px
  max(20px, env(safe-area-inset-left)); }
b { font-weight: 600; } p { margin: 0 0 8px; } a { color: #1f5a3c; }
h1 { font-size: 34px; line-height: 1.12; letter-spacing: -0.015em; margin: 0 0 4px; }
.sub { font-size: 18px; margin: 0 0 2px; } .by, .note { color: #46534b; } .by { margin: 0 0 12px; }
.note { margin: 0 0 16px; }
h2 { font-size: 21px; line-height: 1.25; margin: 0 0 6px; padding-top: 9px; border-top: 2px solid #16201a; }
h2 span { color: #1f5a3c; display: inline-block; min-width: 30px; padding-right: 10px;
  font-variant-numeric: tabular-nums; }
h3 { font-size: 15px; margin: 14px 0 4px; } .cols h3 { color: #1f5a3c; margin: 0 0 4px; }
section { margin: 28px 0 0; } .top, .cap { break-inside: avoid; break-after: avoid; } .short { font-size: 17px; }
.small { font-size: 13px; color: #46534b; margin: 6px 0 10px; }
.wide { overflow-x: auto; } table { width: 100%; border-collapse: collapse; margin: 0 0 4px; }
thead { display: table-header-group; } tr { break-inside: avoid; }
th, td { text-align: left; vertical-align: top; font-weight: 400; padding: 5px 14px 5px 0;
  border-bottom: 1px solid #c3cbc6; }
th:last-child, td:last-child { padding-right: 0; } tbody th { font-weight: 600; }
thead th { font-weight: 600; font-size: 13px; color: #46534b; border-bottom: 1.5px solid #16201a;
  vertical-align: bottom; }
.rec { table-layout: fixed; } .rec th:first-child { width: 21%; } .rec th:nth-child(3) { width: 23%; }
.rec td:last-child { font-size: 13px; color: #46534b; } .two { table-layout: fixed; } .two th { width: 38%; }
.grid { font-variant-numeric: tabular-nums; } .grid tbody th { white-space: nowrap; }
.mark th, .mark td { font-weight: 600; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin: 14px 0 0; }
ul { margin: 0; padding: 0; list-style: none; } li { padding: 4px 0; border-bottom: 1px solid #c3cbc6; }
.links td { overflow-wrap: anywhere; } .full { font-size: 12px; line-height: 1.45; } .full th { width: 21%; }
@media (max-width: 640px) { .cols { grid-template-columns: 1fr; } h1 { font-size: 28px; }
  .rec thead, .two thead { display: none; }
  .rec tr, .rec th, .rec td, .two tr, .two th, .two td { display: block; width: auto !important; border: 0;
    padding: 0; }
  .rec tr, .two tr { border-bottom: 1px solid #c3cbc6; padding: 7px 0; } }
@media print { body { font-size: 9.4pt; line-height: 1.42; } .page { max-width: none; padding: 0; }
  a { color: inherit; text-decoration: none; }
  h1 { font-size: 23pt; } .sub { font-size: 11.4pt; } h2 { font-size: 14pt; } h3 { font-size: 10pt; }
  .short { font-size: 10.2pt; } .small, thead th, .rec td:last-child { font-size: 8.3pt; } section { margin-top: 17pt; }
  th, td { padding: 3pt 9pt 3pt 0; } li { padding: 2.6pt 0; } .full { font-size: 7.6pt; } .wide { overflow: visible; } }
""".replace("FOOT", FOOT)


def _e(text) -> str:
    return _h.escape(str(text), quote=False)


def _grid(t: Table) -> str:
    head = "".join(f"<th scope='col'>{_e(x)}</th>" for x in t.head)
    rows = "".join(f"<tr{' class=mark' if i == t.mark else ''}><th scope='row'>{_e(r[0])}</th>"
                   + "".join(f"<td>{_e(x)}</td>" for x in r[1:]) + "</tr>" for i, r in enumerate(t.rows))
    return ((f"<h3 class='cap'>{_e(t.title)}</h3>" if t.title else "")
            + f"<div class='wide'><table class='grid'><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>"
            + (f"<p class='small'>{_e(t.note)}</p>" if t.note else ""))


def _two(rows: list, head: tuple = (), cls: str = "two") -> str:
    top = "<thead><tr>" + "".join(f"<th scope='col'>{_e(x)}</th>" for x in head) + "</tr></thead>" if head else ""
    return (f"<table class='{cls}'>{top}<tbody>"
            + "".join(f"<tr><th scope='row'>{_e(a)}</th><td>{_e(b)}</td></tr>" for a, b in rows) + "</tbody></table>")


def _parts(parts: list) -> str:
    """A section's parts, the rows that follow each other as one table."""
    out, rows = [], []

    def close() -> None:
        if rows:
            out.append("<table class='rec'><thead><tr><th scope='col'>Item</th><th scope='col'>What the record "
                       "shows</th><th scope='col'>Source</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")
            rows.clear()
    for x in parts:
        if isinstance(x, Row):
            rows.append(f"<tr><th scope='row'>{_e(x.item)}</th><td>{_e(x.says)}</td><td>{_e(x.source)}</td></tr>")
        else:
            close()
            out.append(_grid(x) if isinstance(x, Table) else f"<p>{_e(x)}</p>")
    close()
    return "".join(out)


CALLS_LEAD = "The first calls are the cheap ones that can stop the deal."
UNKNOWN_LEAD = "Public records take you this far. These answers come from people."
LINKS_TAIL = ("Other figures come from the public files named beside them. Acre AI keeps the date it read each one. "
              "Rules change, so check with the office before you rely on a number.")
FULL_LEAD = ("You don't need this part to understand the report. It holds the program's own notes on this land, one "
             "for each public record it reads, with the detail that the pages above leave out. Distances here run from "
             "the center of the tract and not from the edge.")


def html(r: Report) -> str:
    def part(k: int | None, title: str, lead: str, body: str, cls: str = "") -> str:
        return (f"<section{f' class={cls}' if cls else ''}><div "
                f"class='top'><h2>{f'<span>{k}</span>' if k else ''}{_e(title)}</h2>"
                + (f"<p>{lead}</p>" if lead else "") + f"</div>{body}</section>")

    def told(xs: list[str]) -> str:
        return "<ul>" + "".join(f"<li>{_e(x)}</li>" for x in xs) + "</ul>"
    first = f"<p class='short'>{_e(r.short)}</p>" + (_grid(r.lots) if r.lots else "")
    if r.helps or r.hurts:
        first += "<div class='cols'>" + "".join(f"<div><h3>{t}</h3>{told(xs)}</div>" for t, xs in (
            ("What helps", r.helps), ("What hurts", r.hurts)) if xs) + "</div>"
    body = [part(None, "The short version", "", first),
            part(None, "Who to call, in this order", _e(CALLS_LEAD), _two(
                [(f"{i}. {a}", b) for i, (a, b) in enumerate(r.calls, 1)], ("Who", "What to ask")))]
    k = 0
    for k, x in enumerate(r.sections, 1):
        body.append(part(k, x.title, f"<b>What it means.</b> {_e(x.means)}", _parts(x.parts)))
    body.append(part(k + 1, "What this report can't tell you", _e(UNKNOWN_LEAD), _two(r.unknown)))
    links = "".join(f"<tr><th scope='row'>{_e(a)}</th><td><a "
                    f"href='{_h.escape(u)}'>{_e(re.sub(r'^https?://(www[.])?', '', u))}</a></td></tr>"
                    for a, u in r.links)
    body.append(part(k + 2, "Where to read the rules yourself", "", (
        f"<table class='two links'><tbody>{links}</tbody></table>" if links else "")
                     + f"<p class='small'>{_e(LINKS_TAIL)}</p>"))
    if r.more:
        body.append(part(None, "The full record, line by line", _e(FULL_LEAD), _two(r.more, (), "two full")))
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
            "content='width=device-width,initial-scale=1,viewport-fit=cover'><meta name='robots' "
            f"content='noindex'><title>{_e(r.title)}: {_e(r.place)}</title><style>{CSS}</style></head><body><main "
            f"class='page'><h1>{_e(r.title)}</h1><p class='sub'>{_e(r.place)}</p><p class='by'>Prepared by Acre AI "
            f"from public records, {_e(r.made)}</p><p "
            f"class='note'>{_e(' '.join(r.terms))}</p>{''.join(body)}</main></body></html>")


def markdown(r: Report) -> str:
    def cell(x) -> str:
        return str(x).replace("|", "\\|").replace("\n", " ")

    def grid(head: tuple, rows: list) -> str:
        return "\n".join("| " + " | ".join(cell(x) for x in row) + " |" for row in (head, ("---",) * len(head), *rows))
    out = [f"# {r.title}", r.place, f"Prepared by Acre AI from public records, {r.made}", " ".join(r.terms),
           "## The short version", r.short]
    if r.lots:
        out += [grid(r.lots.head, r.lots.rows), r.lots.note]
    for title, xs in (("What helps", r.helps), ("What hurts", r.hurts)):
        out += [f"### {title}", "\n".join(f"- {x}" for x in xs)] if xs else []
    out += ["## Who to call, in this order", CALLS_LEAD,
            "\n".join(f"{i}. **{a}** {b}" for i, (a, b) in enumerate(r.calls, 1))]
    k = 0
    for k, x in enumerate(r.sections, 1):
        out += [f"## {k}. {x.title}", f"**What it means.** {x.means}"]
        rows = []
        for y in [*x.parts, None]:
            if isinstance(y, Row):
                rows.append(tuple(y))
                continue
            if rows:
                out.append(grid(("Item", "What the record shows", "Source"), rows))
                rows = []
            if isinstance(y, Table):
                out += [f"### {y.title}"] if y.title else []
                out += [grid(y.head, y.rows), y.note]
            elif y:
                out.append(y)
    out += [f"## {k + 1}. What this report can't tell you", UNKNOWN_LEAD, grid(("What", "Who can say"), r.unknown),
            f"## {k + 2}. Where to read the rules yourself", "\n".join(f"- {a}: {u}" for a, u in r.links), LINKS_TAIL]
    if r.more:
        out += ["## The full record, line by line", FULL_LEAD, grid(("On", "The line"), r.more)]
    return "\n\n".join(x for x in [*out, FOOT] if x) + "\n"


# ------------------------------------------------------------- from the index --

def lay(rec: dict, county: str, apn: str) -> dict | None:
    """The tract's outline as the portal fetched it, laid over its record, and its acreage as measured inside its line,
    None where nobody has had it measured."""
    import geometry
    import outline
    rec.update(outline.own(outline.cached(county, apn), rec))
    return geometry.cached(county, apn)


def files_near(folder: str, rec: dict, miles: float = 1.0) -> list[str]:
    """The statewide index's file of each county that comes so near to the tract's line."""
    t = propertyline.tract(rec)
    files = [os.path.join(folder, county + ".parquet") for county in (tractfacts.counties(t, miles) if t else [])]
    return [p for p in files if os.path.exists(p)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The property report of one tract of the statewide "
                                             "index, from public records.")
    ap.add_argument("--county", required=True)
    ap.add_argument("--apn", required=True, help="the county's account number, as the index holds it")
    ap.add_argument("--index", default=os.path.join(ROOT, "cad_local", "index"), help="the statewide index's folder")
    ap.add_argument("--out", default="property-report.html", help="the file to write: .html, or .md for Markdown")
    ap.add_argument("--short", action="store_true", help="leave out the full record, line by line, at the end")
    a = ap.parse_args(argv)
    import criteria
    import duckdb
    held = next((n for n in (sorted(os.listdir(a.index)) if os.path.isdir(a.index) else [])
                 if n.lower() == a.county.strip().lower() + ".parquet"), None)
    if held is None:
        print(f"{a.index} holds no file for {a.county} County", file=sys.stderr)
        return 1
    county, con = held.removesuffix(".parquet"), duckdb.connect()
    cur = con.execute("select * from read_parquet(?) where apn = ?", (os.path.join(a.index, held), a.apn))
    names, row = [d[0] for d in cur.description], cur.fetchone()
    if row is None:
        print(f"{county} County's file holds no account {a.apn}", file=sys.stderr)
        return 1
    rec = {**criteria.decoded(dict(zip(names, row))), "parcel.county": county}
    try:
        r = build(rec, county, a.apn, lay(rec, county, a.apn), (con, files_near(a.index, rec)), more=not a.short)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(markdown(r) if a.out.lower().endswith(".md") else html(r))
    print(f"{a.out}: {r.place}, {len(r.sections)} sections, {os.path.getsize(a.out):,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
