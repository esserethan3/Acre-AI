#!/usr/bin/env python3
"""
build_electric — who sells or delivers electricity where, pulled once for the
designations pass:

    python3 platform/bulk/build_electric.py            # the map, from its server; then --areas
    python3 platform/bulk/build_electric.py --areas    # asks no server: out of the papers on file

    data/overlays/electric_territories.geojson   Texas retail electric service
                                                 territories: the utility, its
                                                 kind (cooperative, municipal,
                                                 investor-owned), holding company
    data/facilities/electric_areas.json          who works in each county, by the
                                                 companies' own tariffs, the
                                                 cooperatives' own words, the State's
                                                 two directories and the map

Source: HIFLD's Electric Retail Service Territories (EIA-861 based), on the
mirror the National Broadband Availability Map hosts — HIFLD Open itself
closed in August 2025. Territories overlap where Texas dual-certificates
ground (a co-op and a wires company both certificated), and the pass keeps
both names rather than picking one. The territory is who serves the meter;
in ERCOT's competitive areas the wires company delivers and a retail
provider sells, and the popup says which kind it is.

WHAT THE MAP CANNOT SAY (2026-12-31). No area on it is a service area. Every
cooperative and company is drawn over whole counties, so up to six cover a
tract. A town's own utility is drawn over the Census Bureau's urban area of 2010
of that name (44 of 66 are that shape in nine parts of ten or more) or over the
town's limits (22): compared with cb_2018_us_ua10_500k of www2.census.gov. AEP
Texas and SWEPCO, run from outside Texas, stand in it nowhere, nor do five
cooperatives of the neighbor States that reach into Texas; Oncor lies in
counties that its tariff does not name and is missing from seven that it does;
and nine territories lie in the wrong place or are no seller's. --areas sets
that right from papers that a program may read (sources/electric). The State's
own map of the certified areas is the one that settles a tract
(https://www.puc.texas.gov/storm/map.aspx); its server declines programs, so a
person opens it.
"""
from __future__ import annotations
import collections, json, os, re, sys
import shapely
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import county_shapes                                              # noqa: E402
from build_facilities import _get, _write, _feature, OVERLAYS     # noqa: E402
from build_geology import more                                     # noqa: E402
from tx_geom import bbox                                           # noqa: E402

TERRITORIES = ("https://services3.arcgis.com/OYP7N6mAJJCyH6hd/arcgis/rest/services/"
               "Electric_Retail_Service_Territories_HIFLD/FeatureServer/0")
PAGE = 2000
NA = -999999


ACRONYMS = {"LLC", "LCRA", "AEP", "TNMP", "SPS", "CPS", "EPE", "PEC", "DBA", "USA", "TX", "NM", "LP", "LTD", "GVEC",
            "HILCO", "CTEC", "MVEC", "NTEC", "SREC", "BTU"}


def pretty(name: str | None) -> str | None:
    """'PEDERNALES ELECTRIC COOP, INC' -> 'Pedernales Electric Coop, Inc'; 'TEXAS-NEW MEXICO POWER CO'
    -> 'Texas-New Mexico Power Co'; drops the ' - (TX)' tag and a trailing period."""
    if not name:
        return None
    n = str(name).replace(" - (TX)", "").replace("(TX)", "").strip().rstrip(".")

    def cap(w: str) -> str:
        core = w.strip(",.()")
        if core.upper() in ACRONYMS:
            return w.upper()
        return "-".join(part.capitalize() for part in w.split("-"))
    return " ".join(cap(w) for w in n.split())


def build() -> None:
    feats, offset = [], 0
    while True:
        d = _get(TERRITORIES + "/query", {
            "where": "STATE='TX'", "outFields": "NAME,TYPE,HOLDING_CO,CUSTOMERS,REGULATED,SOURCEDATE",
            "outSR": "4326", "f": "geojson", "maxAllowableOffset": "0.0005",
            "resultRecordCount": PAGE, "resultOffset": offset})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"electric territories: no features at offset {offset} — {str(d)[:120]}")
        for f in got:
            p = f.get("properties") or {}
            cust = p.get("CUSTOMERS")
            ff = _feature(f.get("geometry"), {
                "NAME": pretty(p.get("NAME")), "TYPE": (p.get("TYPE") or "").lower() or None,
                "HOLDING_CO": pretty(p.get("HOLDING_CO")),
                "CUSTOMERS": (None if cust in (None, NA) else cust),
                "REGULATED": p.get("REGULATED")}, 50.0)
            if ff:
                feats.append(ff)
        if not more(d, got):
            break
        offset += len(got)
    _write(os.path.join(OVERLAYS, "electric_territories.geojson"), feats, {
        "source": "HIFLD Electric Retail Service Territories (EIA-861), NBAM-hosted mirror — public",
        "layer": TERRITORIES, "simplified_m": 50,
        "fields": {"NAME": "the utility", "TYPE": "cooperative / municipal / investor owned / political subdivision",
                   "HOLDING_CO": "parent", "CUSTOMERS": "EIA-861 retail customers, absent for wires-only companies"},
        "note": "who serves the meter; territories overlap where Texas dual-certificates ground, and the "
                "pass keeps both. In ERCOT's competitive areas the wires company delivers and a retail "
                "provider sells."})


# ---- who works where, by their own words -------------------------------------------------------------------------
MAP = os.path.join(OVERLAYS, "electric_territories.geojson")
AREAS = os.path.join(ROOT, "data", "facilities", "electric_areas.json")
PAPERS = os.path.join(ROOT, "sources", "electric")
STATE_MAP = "https://www.puc.texas.gov/storm/map.aspx"

# Territories that the map does not draw where the utility sells: --areas takes them off it and keeps their record.
OFF_THE_MAP = {
    "City Of Bryan": "drawn in Zavala County, 246 miles from Bryan",
    "City Of New Braunfels": "drawn in Bowie County, 341 miles from New Braunfels",
    "Brownsville Public Utilities Board": "drawn in Tennessee",
    "Panola-Harrison Elec Coop, Inc": "drawn in Louisiana, without its two counties in Texas",
    "City Of Bartlett": "a town's own utility, drawn over the whole of Bell and Williamson counties",
    "City Of Brownfield": "a town's own utility, drawn over the whole of Terry County",
    "City Of Hempstead": "a town's own utility, drawn over the whole of Waller County",
    "Sam Rayburn Municipal Pwr Agny": "supplies towns' utilities, and is in neither of the State's directories",
    "South Texas Electric Coop, Inc": "supplies cooperatives, and is not in the State's directory of them"}
OFF_COUNTY = {"Lyntegar Electric Coop, Inc": "Anderson"}     # Andrews is meant, and is drawn too
AREA_NOTE = ("No area here is a service area: a cooperative or a company is drawn over whole counties, and a town's "
             "own utility over the Census Bureau's urban area of 2010 of that name (44) or over the town's limits "
             "(22).")

# The companies whose tariff is on file, under the names that the rules on grids and load zones know them by.
TARIFFS = {"oncor": "Oncor Electric Delivery Company LLC", "centerpoint": "Centerpoint Energy",
           "tnmp": "Texas-New Mexico Power Co", "swepco": "Southwestern Electric Power Co",
           "aep-texas": "AEP Texas Central"}                 # and AEP Texas North, from its section 2.3 on
# The utilities that name their counties themselves, and what stands round the counties of Texas in their words.
OWN_WORDS = {
    "harmon": ("Harmon Electric Assn, Inc", r"in Oklahoma and (.+) counties in Texas"),
    "southwest-rural": ("Southwest Rural Electric Assn, Inc", r"Texas Counties: (.+)"),
    "southwest-arkansas": ("Southwest Arkansas Electric Coop Corp", r"in Arkansas (.+) counties in Texas"),
    "panola-harrison": ("Panola-Harrison Elec Coop, Inc", r"We serve (.+) counties in Texas"),
    "lea-county": ("Lea County Electric Coop, Inc", r"in NM and (.+) in TX"),
    "farmers-new-mexico": ("Farmers Electric Coop, Inc Of New Mexico",
                           r"portions of (.+) counties along the Texas border"),
    "cps-energy": ("City Of San Antonio", r"service area \(.+?\) includes (.+)"),
    "austin-energy": ("Austin Energy", r"service area (.+)"),
    "bryan-texas-utilities": ("City Of Bryan", r"Service Area: (.+)")}
ROUND_ITS_TOWN = {"new-braunfels-utilities": "City Of New Braunfels"}     # 161 square miles, the town 46
# Whose customers choose the company that sells to them: the wires companies in ERCOT, and the two that have opened
# their own area to it (puc-retail-choice).
CHOICE = {*TARIFFS.values(), "AEP Texas North", "City Of Lubbock", "Nueces Electric Cooperative"} - {TARIFFS["swepco"]}
# The directory's names that do not begin with the town's, and those that are no town's utility.
TOWN_OF = {"CPS ENERGY": "San Antonio", "BTU RURAL ELECTRIC DIVISION": "Bryan"}
NO_TOWN = {"TEXAS MUNICIPAL POWER AGENCY", "TEXAS PUBLIC POWER ASSOCIATION", "WEST TEXAS MUNICIPAL POWER AGENCY"}
MAP_NAME = {"Austin": "Austin Energy", "Kerrville": "Kerrville Public Utility Board",
            "Brownsville": "Brownsville Public Utilities Board", "Kirbyville": "Kirbyville Light & Power Co",
            "Weatherford": "Weatherford Mun Utility System"}
# What people call them, where the State's directory writes it otherwise or does not hold them.
CALLED = {"City Of San Antonio": "CPS Energy", "City Of Bryan": "Bryan Texas Utilities",
          "City Of Lubbock": "Lubbock Power & Light", "City Of Greenville": "GEUS (Greenville)",
          "City Of Hempstead": "Hempstead Electric Department", "City Of Livingston": "City of Livingston",
          "City Of Crosbyton": "City of Crosbyton", "HILCO Electric Cooperative, Inc": "HILCO Electric Cooperative",
          "Denton County Elec Coop, Inc": "CoServ", "Mid-South Electric Coop Assn": "Mid-South Synergy",
          "Oncor Electric Delivery Company LLC": "Oncor", "Centerpoint Energy": "CenterPoint Energy",
          "Texas-New Mexico Power Co": "Texas-New Mexico Power", "Southwestern Electric Power Co": "SWEPCO",
          "AEP Texas Central": "AEP Texas", "AEP Texas North": "AEP Texas", "Entergy Texas Inc": "Entergy Texas",
          "El Paso Electric Co": "El Paso Electric",
          "Southwestern Public Service Co": "Xcel Energy (Southwestern Public Service)"}
# Towns and a county that a tariff writes otherwise than the maps.
WRITTEN = {"Cashion Community": "Cashion", "Edgecliff Village": "Edgecliff", "Gun Barrell City": "Gun Barrel City",
           "Sansom Park Village": "Sansom Park", "Bunker Hill": "Bunker Hill Village", "Meadows": "Meadows Place",
           "Hunters Creek": "Hunters Creek Village", "Jamaica Beach Village": "Jamaica Beach",
           "Surfside Beach Village": "Surfside Beach", "Raines": "Rains"}
NO_LIST = re.compile(r":|_{9}|^----|shall cover|AREAS|COMPANY|, LLC$|^\s*All comm"
                     r"|^\*+ ?(Located|Relinq|AEP|Orig|Ceded)")


def _paper(name: str) -> tuple[dict, str]:
    """A paper on file: what it is, where and when it was read, and its passages."""
    path = os.path.join(PAPERS, name + ".excerpt.txt")
    with open(path, encoding="utf-8") as fh:
        head, _, body = fh.read().split("\n\n", 1)[1].partition("\n\n")
    row = dict(re.findall(r"(?ms)^(\w[\w ]+?):\s+(.+?)(?=\n\w|\Z)", head))
    return ({"title": " ".join(row["Document"].split()), "url": row["Served at"], "read": row["Read on"][:10],
             "sha256": row["sha256"][:64], "on_file": os.path.relpath(path, ROOT)}, body)


def _lists(text: str) -> tuple[list[str], list[str]]:
    """The counties that a tariff lists, and the towns and places, out of lists that are printed in columns."""
    found: dict[str, list[str]] = {"counties": [], "places": []}; now = ""
    for ln in text.splitlines():
        if re.search(r"(?i)\bcounties\b", ln):
            now = "both" if "Municipalities" in ln else "counties"
        elif NO_LIST.search(ln) or not ln.strip() or "SERVICE IS PROVIDED" in ln:
            continue
        elif re.search(r"(?i)\b(cities|communities)\b", ln):
            now = "places"
        elif now:
            row = [re.sub(r"^\*+ |\s*\*+$", "", c) for c in re.split(r"\s{2,}", ln.strip())]
            if now == "both" and len(ln) - len(ln.lstrip()) < 26:      # the counties first, the towns beside them
                found["counties"].append(row.pop(0))
            found["counties" if now == "counties" else "places"] += row
    real = {n.replace(" ", ""): n for n in county_shapes.shapes()}
    counties = [real.get(WRITTEN.get(c, re.sub(r" Co\.$", "", c)).replace(" ", "")) for c in found["counties"]]
    if None in counties or not counties or not found["places"]:
        raise SystemExit(f"a county that is none, or no list, in {text[:80]!r}")
    return sorted({c for c in counties if c}), found["places"]


def _letters(name: str) -> str:
    return re.sub(r"[^a-z(]", "", name.lower())


def _town(place: str, limits: dict[str, str], listed: list[str]) -> str | None:
    """The town with limits that a tariff's place is, if it is one, whatever the blanks and marks in its name. Of two
    towns of one name ('Lakeside (Tarrant)') it is the one in a county that the tariff lists."""
    t = WRITTEN.get(place, place)
    for a, b in ((r", Village of$", ""), (r" Co\.\)$", ")"), (r"^Mt\. ", "Mount "), (r"^St\. ", "Saint ")):
        t = re.sub(a, b, t)
    keys = [t, *(f"{t} ({c})" for c in listed), t.partition(" (")[0]]
    return next((limits[k] for k in map(_letters, keys) if k in limits), None)


def _whole_counties(feats: list[dict]) -> dict[str, set[str]]:
    """{county: the names whose territory holds 95 of 100 places of a net laid over it}."""
    out, k = {}, 9; drawn = [(f["properties"]["NAME"], shapely.geometry.shape(f["geometry"])) for f in feats]
    for _, g in drawn:
        shapely.prepare(g)
    for name, c in county_shapes.shapes().items():
        net = [(c.minx + (i + 0.5) / k * (c.maxx - c.minx), c.miny + (j + 0.5) / k * (c.maxy - c.miny))
               for i in range(k) for j in range(k)]
        xs, ys = zip(*((x, y) for x, y in net if c.contains(x, y)))
        out[name] = {n for n, g in drawn if shapely.contains_xy(g, xs, ys).sum() >= 0.95 * len(xs)}
    return out


def _without(geom: dict, others: list) -> dict:
    """A town utility's area on the map without the pieces that lie for the most part in other towns that have a utility
    of their own: the Census counts New Braunfels to San Antonio's urban area."""
    if geom["type"] == "Polygon":
        return geom
    whole = [shapely.make_valid(shapely.Polygon(p[0], p[1:])) for p in geom["coordinates"]]
    within = lambda g: sum(g.intersection(o).area for o in others if g.intersects(o))
    return {**geom, "coordinates": [p for p, g in zip(geom["coordinates"], whole) if within(g) < 0.5 * g.area]}


def _lies_in(geom: dict) -> list[str]:
    """The counties that hold at least one in a hundred of a shape's corners."""
    pieces = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    n = collections.Counter(county_shapes.county_of(x, y) for p in pieces for x, y in p[0])
    return sorted(c for c, k in n.items() if c and k >= 0.01 * n.total())


def _plain(name: str) -> str:
    """A cooperative's name without what the map and the State's directory write each in their way."""
    name = name.lower()
    for short, long in (("assn", "association"), ("coop", "cooperative"), ("elec", "electric")):
        name = re.sub(rf"\b{short}\b", long, name)
    return re.sub(r"\b(inc|corp|services?|of texas)\b|[^a-z]", "", name)


def _titled(name: str) -> str:
    """A name out of the State's directories as people write it: 'Bastrop Power and Light', 'City of San Saba'."""
    name = re.sub(r"^(.+?)( CITY GOVERNMENT| CITY OF)$", r"CITY OF \1", re.sub(r" (INC|CORP)\b", "", name))
    return " ".join(w.lower() if w in ("AND", "OF") else "-".join(x.capitalize() for x in w.split("-"))
                    for w in name.split())


def areas() -> tuple[dict, dict, dict]:
    """AREAS made anew from the papers on file, the map and the towns' limits, with the map and its meta as they then
    stand: without what it draws wrong. Writes nothing."""
    with open(MAP, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    with open(MAP[:-len(".geojson")] + ".meta.json", encoding="utf-8") as fh:
        meta = json.load(fh)
    with open(os.path.join(OVERLAYS, "cities.geojson"), encoding="utf-8") as fh:
        limits = {f["properties"]["NAME"]: f["geometry"] for f in json.load(fh)["features"]}
    town = {n.lower(): n for n in limits}; spelt = {_letters(n): n for n in limits}
    off = meta.setdefault("off_the_map", {}); kept = []
    for f in feats:
        p, g = f["properties"], f["geometry"]
        if p["NAME"] in OFF_THE_MAP:
            off[p["NAME"]] = {**p, "why": OFF_THE_MAP[p["NAME"]]}
            continue
        if p["NAME"] in OFF_COUNTY and g["type"] == "MultiPolygon":
            far = county_shapes.shapes()[OFF_COUNTY[p["NAME"]]]
            mid = lambda ring: [(min(v) + max(v)) / 2 for v in zip(*ring)]
            g["coordinates"] = [q for q in g["coordinates"] if not far.contains(*mid(q[0]))]
            f["bbox"] = [round(v, 5) for v in bbox(g) or ()]
        kept.append(f)
    meta.update(features=len(kept), areas=AREA_NOTE)
    whole = _whole_counties(kept); wide = set().union(*whole.values())
    papers, names, towns = {}, {}, collections.defaultdict(list)
    counties: dict[str, set[str]] = {c: set() for c in whole}

    # the towns' own utilities, by the State's directory of them, and one that the map alone knows
    papers["cities"], body = _paper("puc-municipal-utilities")
    for ln in filter(None, body.splitlines()):
        name = re.sub(r" \(.+\)$", "", ln)
        if name in NO_TOWN:
            continue
        t = TOWN_OF.get(name) or max((n for k, n in town.items() if (name.lower() + " ").startswith(k + " ")), key=len)
        raw = MAP_NAME.get(t, f"City Of {t}")
        names[raw] = {"said": CALLED.get(raw) or _titled(name), "type": "municipal"}; towns[t].append(raw)
    for raw in sorted({f["properties"]["NAME"] for f in kept} - wide - set(names)):
        t = town[raw.removeprefix("City Of ").lower()]
        names[raw] = {"said": CALLED[raw], "type": None}; towns[t].append(raw)
    own = {held[0]: t for t, held in towns.items()}
    shape = {raw: shapely.make_valid(shapely.geometry.shape(limits[t])) for raw, t in own.items()}
    for f in kept:
        if (raw := f["properties"]["NAME"]) in own:
            f["geometry"] = _without(f["geometry"], [g for r, g in shape.items() if r != raw])
            f["bbox"] = [round(v, 5) for v in bbox(f["geometry"]) or ()]

    # the cooperatives, by the counties that they report to the federal survey or name themselves
    papers["cooperatives"], body = _paper("puc-electric-cooperatives")
    directory = {_plain(name): name for name in (re.sub(r" \(.+\)$", "", ln) for ln in body.splitlines()) if name}
    for key, (raw, where) in OWN_WORDS.items():
        papers[key], body = _paper(key + "-service-area")
        told = re.search(where, " ".join(body.split()))       # (all names at once: Deaf Smith holds a Smith)
        served = re.findall(rf"\b({'|'.join(counties)})\b", told.group(1) if told else "")
        if len(served) < 2:
            raise SystemExit(f"{raw}: no counties in its own words")
        for c in served:
            counties[c].add(raw)
        if raw not in names:
            names[raw] = {"said": _titled(directory[_plain(raw)]), "type": "cooperative"}
    for raw in sorted(wide):
        known = directory.get(_plain(raw))
        names[raw] = {"said": CALLED.get(raw) or _titled(known or raw),
                      "type": "cooperative" if known else "investor owned"}
        if raw not in TARIFFS.values():
            for c in (c for c, held in whole.items() if raw in held):
                counties[c].add(raw)
    for key, raw in ROUND_ITS_TOWN.items():
        papers[key], _ = _paper(key + "-service-area")
        for c in _lies_in(limits[next(t for t, held in towns.items() if raw in held)]):
            counties[c].add(raw)

    # the companies, by the counties and the towns that their tariffs list
    for key, raw in TARIFFS.items():
        papers[key], body = _paper(key + "-tariff-areas")
        central, _, north = body.partition("2.3 AREAS PREVIOUSLY SERVED BY")
        for raw, text in ((raw, central), *([("AEP Texas North", north)] if north else [])):
            names[raw] = {"said": CALLED[raw], "type": "investor owned"}
            listed, places = _lists(text)
            for c in listed:
                counties[c].add(raw)
            for t in sorted({t for t in (_town(x, spelt, listed) for x in places) if t}):
                towns[t].append(raw)

    papers["entergy"], body = _paper("entergy-texas-service-area")       # (its page lists them on a picture)
    told, n = re.search(r"power to (\d+) counties", " ".join(body.split())), sum(
        "Entergy Texas Inc" in held for held in counties.values())
    if not told or int(told.group(1)) != n:
        raise SystemExit(f"Entergy Texas does not count the {n} counties that the map draws it over")
    papers["choice"], _ = _paper("puc-retail-choice")
    for raw in CHOICE:
        names[raw]["choice"] = True
    papers["state_map"], _ = _paper("puc-service-area-map")

    def order(raw: str) -> tuple:
        kind = names[raw]["type"] or "municipal"
        return ("municipal", "cooperative", "investor owned").index(kind), names[raw]["said"], raw
    return {
        "what": "who sells or delivers electricity in each county and town of Texas, by the papers named here",
        "made_by": "platform/bulk/build_electric.py --areas", "state_map": STATE_MAP,
        "map": {"file": os.path.relpath(MAP, ROOT), "read": meta["retrieved"]}, "papers": papers,
        "utilities": {raw: names[raw] for raw in sorted(names)},
        "counties": {c: sorted(held, key=order) for c, held in sorted(counties.items())},
        "towns": {t: held for t, held in sorted(towns.items())},
        "own": {t: _lies_in(limits[t]) for t in sorted(own.values())},
        "lines": {f["properties"]["NAME"]: _lies_in(f["geometry"]) for f in kept
                  if f["properties"]["NAME"] not in wide}}, {"type": "FeatureCollection", "features": kept}, meta


def write_areas() -> None:
    d, drawn, meta = areas()
    with open(MAP, "w", encoding="utf-8") as fh:
        json.dump(drawn, fh, separators=(",", ":"))
    with open(MAP[:-len(".geojson")] + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    with open(AREAS, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print(f"  electric_areas.json  {len(d['utilities'])} utilities, {len(d['counties'])} counties, "
          f"{len(d['towns'])} towns; {len(d['own'])} towns with a utility of their own, {len(d['lines'])} of them on "
          "the map")


if __name__ == "__main__":
    if "--areas" not in sys.argv[1:]:
        print("electric service territories → local overlay")
        build()
    write_areas()
