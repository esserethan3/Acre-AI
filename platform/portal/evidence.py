"""
evidence — one record per finding, the same record on the site page, the
comparison and the memo.

A site page says many things about a parcel: that a water utility's service
area covers it, that the nearest reported well is 1,557 m away, that the roll
values the land at $1.70M, that the nearest mapped road is 370 m from the
centroid. Each of those is a FINDING, and a reader deciding what to believe
needs the same eleven things about every one of them:

    id              stable for this parcel and this finding, whatever the
                    wording or the numbers do between data releases
    claim           the sentence the product says
    value / unit    the figure the claim turns on, when there is one
    scope           what the finding is about: the parcel, a point near it,
                    the county, the district — never wider than the source
    publisher, title, url
                    who published the record and where it can be read
    dates           when the publisher dated it (where the store keeps that),
                    and when this host's copy was built
    locator         the store and the field or record the finding came from
    excerpt         the record's own words or values, not the product's
    transformations what Acre did between the record and the claim
                    (a straight-line distance, a nearest-within, a factor)
    status          reported (a record, restated) · estimate (Acre's
                    arithmetic) · confirm (an authority must answer) ·
                    conflict (two records disagree; both kept) ·
                    unavailable (the record was looked for and is not held)
    conflicts       the other record, when status is conflict
    freshness       the store's own recheck state where one is declared
    limitation      what the finding is NOT

The registry below covers the findings a decision turns on (water service,
groundwater, power, access, title, valuation, flood, incentives). A line
without a registry entry still becomes a finding — marked
"source not yet registered" rather than given a borrowed citation.
"""
from __future__ import annotations
import gzip, hashlib, json, os, re

import texasday

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# key -> the source behind a site line. `store` is the local file the line reads
# (relative to the repository root); its build date is read from the store's own
# meta where it keeps one, else the file's date on this host, and said which.
SOURCES: dict[str, dict] = {
    "water_system": {"domain": "water", "publisher": "Texas Water Development Board (service areas); U.S. EPA SDWIS (system inventory)",
                     "title": "Public water system service areas; SDWIS Federal Reporting Services", "url": "https://www.twdb.texas.gov/mapping/gisdata.asp",
                     "store": "data/pws/systems.json", "scope": "the parcel's centroid against a mapped service-area boundary",
                     "transform": "point-in-polygon at the roll centroid; SDWIS fields restated", "limitation": "a service area is where a system says it serves, not a main at the fence, not capacity for a new subdivision"},
    "utilities": {"domain": "water", "publisher": "Public Utility Commission of Texas", "title": "Water and sewer certificates of convenience and necessity (CCN) service areas",
                  "url": "https://www.puc.texas.gov/industry/water/utilities/gis.aspx", "store": "data/overlays/ccn_water.geojson", "scope": "the parcel's centroid",
                  "transform": "point-in-polygon at the roll centroid", "limitation": "a CCN is an obligation to serve on terms, not a line at the fence or a capacity figure"},
    "groundwater": {"domain": "water", "publisher": "Texas Commission on Environmental Quality (district boundaries); Texas Water Development Board (aquifers)", "title": "Groundwater conservation districts; major and minor aquifers",
                    "url": "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/GCDs/MapServer/0", "store": "data/overlays/gcd.meta.json", "scope": "the parcel's centroid",
                    "transform": "stamped on the parcel by the designations pass: point-in-polygon at the roll centroid against TCEQ's district layer, stored unsimplified",
                    "limitation": "an aquifer mapped beneath is not water available to this parcel; the district is the one at the centroid — a parcel across a boundary may lie partly in another"},
    "groundwater_evidence": {"domain": "water", "publisher": "Texas Water Development Board", "title": "Groundwater Database (GWDB) water levels and water quality",
                             "url": "https://www.twdb.texas.gov/groundwater/data/data-well-reports.asp", "store": "data/gwdb/gwdb.meta.json", "scope": "the nearest measured well, at the distance stated",
                             "transform": "nearest well by straight line; annual medians; the aquifer compared", "limitation": "a level or sample at another well is not the parcel's water; a different aquifer is weaker evidence"},
    "drillers_reports": {"domain": "water", "publisher": "Texas Water Development Board / TDLR", "title": "Submitted Drillers Reports (SDR) database",
                         "url": "https://www.twdb.texas.gov/groundwater/data/data-well-reports.asp", "store": "data/water/sdr_tech.json", "scope": "the nearest reported well within 2 miles",
                         "transform": "nearest report by straight line", "limitation": "a level recorded while a well was drilled is not today's level, not a yield and not the aquifer's"},
    "power": {"domain": "power",
              "publisher": "HIFLD (transmission, substations, service territories); the utilities' tariffs and own "
                           "words and the Public Utility Commission's directories (who works where); U.S. EIA-860 "
                           "(generators); ERCOT (interconnection queue)",
              "title": "Electric transmission lines, substations, retail service territories; tariffs for delivery "
                       "service, lists of the areas served; Form EIA-860; GIS report",
              "url": "https://hifld-geoplatform.opendata.arcgis.com/",
              "store": None, "scope": "straight-line distance from the roll centroid",
              "transform": "nearest line and substation by straight line", "limitation": "a line or substation nearby is not capacity on it; only the utility's study says what a load can take"},
    "road": {"domain": "access", "publisher": "Texas Department of Transportation", "title": "Roadway Inventory", "url": "https://gis-txdot.opendata.arcgis.com/",
             "store": None, "scope": "centroid to the nearest mapped public road's centreline",
             "transform": "straight line centroid→centreline", "limitation": "adjacency to a mapped road is not frontage, not physical access and not recorded legal access"},
    "deeds": {"domain": "title", "publisher": "the county appraisal district's roll export (deed references it carries)", "title": "Certified appraisal roll — deed volume/page or instrument",
              "url": None, "store": None, "scope": "the account",
              "transform": "the district's reference restated; not read from the clerk's record", "limitation": "a roll's deed reference is a pointer, not the instrument; nothing here is a title search or a title opinion"},
    "floodzones": {"domain": "flood", "publisher": "FEMA", "title": "National Flood Hazard Layer (NFHL)", "url": "https://msc.fema.gov/portal/home",
                   "store": None, "scope": "the parcel-sized window at the centroid (or the drawn outline where held)",
                   "transform": "area share of each zone in the window", "limitation": "an effective map, not a study of this site; unmapped is not flood-free"},
    "severe_weather": {"domain": "hazard", "publisher": "NOAA / NWS Storm Prediction Center", "title": "Severe weather database (SVRGIS): tornado tracks, hail and damaging-wind reports",
                       "url": "https://www.spc.noaa.gov/wcm/", "store": "data/hazards/spc_severe.json.gz", "scope": "reports within 10 mi of the roll centroid (tornado tracks since 1950, hail and wind since 1996)",
                       "transform": "straight-line distance from the centroid to each report, and to each tornado's straight start-end line; counted, largest hail and highest measured gust named",
                       "limitation": "reports, not storm footprints: counts follow where people were to see the storm; no report is not no storm; history, not a damage forecast; not used in any score"},
    "hazard_index": {"domain": "hazard", "publisher": "FEMA", "title": "National Risk Index (census tracts and counties)",
                     "url": "https://hazards.fema.gov/nri/", "store": "data/hazards/nri_tx.json.gz", "scope": "the parcel's 2020 census tract (parcel.tract_geoid), else its county, as the line says",
                     "transform": "FEMA's published ratings and dollar figures restated by tract GEOID; no arithmetic",
                     "limitation": "FEMA's modelled average for the whole tract or county, for planning: not this parcel's loss, a premium or a probability; not used in any score"},
    "incentive_geography": {"domain": "incentives", "publisher": "HUD (2026 LIHTC Qualified Census Tracts and Difficult Development Areas); CDFI Fund, U.S. Treasury (NMTC Low-Income Communities); USDA Rural Development (housing-ineligible areas)",
                             "title": "LIHTC QCT/DDA 2026; NMTC 2016-2020 ACS Low-Income Communities and Distress; USDA RD SFH/MFH ineligible areas", "url": "https://www.huduser.gov/portal/datasets/qct.html",
                             "store": "data/incentives/hud_lihtc_2026_tx.json.gz", "scope": "the parcel's 2020 tract (QCT, NMTC) and a point-in-polygon test at the roll centroid (DDA)",
                             "transform": "tract GEOID membership; centroid in HUD's generalised DDA polygon and USDA's ineligible-area polygons, flagged when within 250 m of an edge",
                             "limitation": "eligible ground only — not an allocation, a credit amount or a financing commitment; a parcel across a boundary may lie partly outside; no tract is not evaluated, never not eligible"},
    "housing_market": {"domain": "market", "publisher": "U.S. Census Bureau (ACS 2020-2024 5-year); FHFA (annual House Price Index); HUD (FY2026 Fair Market Rents and Small Area FMRs)",
                       "title": "ACS table-based Summary File (B25077, B25064, B25003, B25004, B25035, B19013); FHFA HPI tract and county annual indexes; HUD FMR/SAFMR feature services",
                       "url": "https://www.census.gov/programs-surveys/acs/data/summary-file.html", "store": "data/market/acs5_2024_tx.json.gz",
                       "scope": "the parcel's 2020 census tract, else its county, as the line says",
                       "transform": "estimates and 90% margins restated; vacancy rates derived with the Census formula for proportions; FHFA index changes between years of one series",
                       "limitation": "area sample estimates for 2020-2024, an area index of conforming single-family homes and HUD payment standards (FMR/SAFMR, near the 40th percentile of recent movers' gross rents) — never this parcel's value or achievable rent; not used in scores or the price card"},
    "agriculture": {"domain": "market", "publisher": "USDA National Agricultural Statistics Service (Census of Agriculture 2022 and 2017; Cropland Data Layer county statistics via CropScape)",
                    "title": "Census of Agriculture county tables (Quick Stats bulk files); CDL county acreage by class",
                    "url": "https://www.nass.usda.gov/AgCensus/", "store": "data/market/ag_county_tx.json.gz", "scope": "the parcel's county",
                    "transform": "NASS's published county figures restated (withheld cells kept as their codes); CDL class acres grouped (developed, forest, wetlands) and shared out of the county total",
                    "limitation": "county statistics: the value of land and buildings is what operators reported, averaged over every farm — never an appraisal or comparable; the CDL is a 30 m classification, not a survey; not on the price card"},
    "cropland": {"domain": "market", "publisher": "USDA National Agricultural Statistics Service (Cropland Data Layer)",
                 "title": "Cropland Data Layer county clips (CropScape GetCDLFile), 30 m, EPSG:5070",
                 "url": "https://nassgeodata.gmu.edu/CropScape/", "store": "data/agriculture/cdl/cdl.meta.json",
                 "scope": "the pixels whose centres fall inside the parcel's drawn outline when one is cached, else the one pixel under the centroid — the line says which",
                 "transform": "the outline reprojected to CONUS Albers and burned onto the county clip (pixel centres, even-odd rings); class names from NASS's county statistics; value 0 (outside the clip) kept apart as no data",
                 "limitation": "a one-season 30 m satellite classification with NASS's published per-class accuracy — never proof of current planting, yield or agricultural-use appraisal; clips held for a few counties only; not used in any score"},
    "levees": {"domain": "hazard", "publisher": "U.S. Army Corps of Engineers (National Levee Database)", "title": "NLD leveed areas and system routes (public service)",
               "url": "https://levees.sec.usace.army.mil", "store": "data/hazards/levees_tx.json.gz", "scope": "point-in-polygon at the roll centroid; the nearest levee system within 2 mi",
               "transform": "centroid in USACE's leveed-area polygon (generalised ~10 m; within 250 m of an edge is said as near it); straight line to the system route",
               "limitation": "a leveed area is never protection certainty; FEMA's accreditation rating is about its maps, not safety; the NLD is not every levee; not used in any score"},
    "sea_level": {"domain": "hazard", "publisher": "NOAA Office for Coastal Management", "title": "Sea Level Rise Viewer data — Texas inundation vectors (0–10 ft), rasterised at 1 arc-second",
                  "url": "https://coast.noaa.gov/slrdata/", "store": "data/hazards/slr_tx.json.gz", "scope": "the ~30 m pixel under the roll centroid, in the 22 coastal counties NOAA maps",
                  "transform": "NOAA's polygons burned to a lowest-level-per-pixel grid (pixel centre inside); a mixed 3×3 neighbourhood is said as an edge",
                  "limitation": "screening data: highest-high-tide inundation with the stated rise, no storm surge, erosion, subsidence or construction; a foot of rise is not a date; not the FEMA zone; not used in any score"},
    "radon": {"domain": "hazard", "publisher": "U.S. EPA", "title": "EPA Map of Radon Zones (text version, 2025 spreadsheet), checked against EPA's ROE radon service",
              "url": "https://www.epa.gov/radon/epa-map-radon-zones", "store": "data/hazards/radon_zones_tx.json.gz", "scope": "the parcel's county",
              "transform": "the county's zone restated with EPA's legend", "limitation": "a 1993 county-level screening map; EPA says it is not for deciding whether a building needs testing — no reading for any building here"},
    "evacuation": {"domain": "access", "publisher": "Texas Department of Transportation", "title": "TxDOT Evacuation Routes (hurricane)",
                   "url": "https://gis-txdot.opendata.arcgis.com/", "store": "data/hazards/evacuation_routes_tx.json.gz", "scope": "straight line from the roll centroid; major routes within 25 mi, contraflow/EvacuLane segments within 5 mi",
                   "transform": "straight line centroid→route (generalised ~20 m)", "limitation": "a designation for evacuation traffic, not a capacity statement; contraflow and EvacuLanes exist only when activated"},
    "historic": {"domain": "heritage", "publisher": "National Park Service (Cultural Resources GIS)", "title": "National Register of Historic Places — non-sensitive locations",
                 "url": "https://mapservices.nps.gov/arcgis/rest/services/cultural_resources/nrhp_locations/MapServer", "store": "data/heritage/nrhp_tx.json.gz",
                 "scope": "the mapped boundary around the roll centroid; listed properties within 1 mi",
                 "transform": "centroid in NPS's circumscribed polygon; straight line to NPS's point per property (±12 m)",
                 "limitation": "a listing, not a determination of effect; Section 106 attaches only to a federal undertaking; restricted archaeological locations, THC designations and city landmarks are not read"},
    "mineral_sites": {"domain": "heritage", "publisher": "U.S. Geological Survey", "title": "Mineral Resources Data System (MRDS)",
                      "url": "https://mrdata.usgs.gov/mrds/", "store": "data/heritage/mrds_tx.json.gz", "scope": "records within 3 mi of the roll centroid",
                      "transform": "straight line to each record's reported position",
                      "limitation": "a historical inventory (systematic updates ceased 2011): reports of a commodity at a place, not active mines, permits, mineral rights or reserves"},
    "state_minerals": {
        "domain": "title", "publisher": "Texas General Land Office",
        "title": "Energy Resources map service: the land under the State's oil and gas leases, and the land no longer "
                 "under one",
        "url": "https://www.glo.texas.gov/land/gis-maps-and-data", "store": "data/oil/glo_state_leases.json.gz",
        "scope": "the land drawn at the roll centroid; a tract may reach past it", "value": None,
        "transform": "each lease's outline as the office draws it, to about a metre; a lease drawn in parts told once; "
                     "whose the minerals and the surface were, by the land type filed with it and the office's "
                     "legend; on Relinquishment Act land a bonus is twice the State's half where no figure an acre is "
                     "filed, the most it can have been",
        "limitation": "the office's drawing, which it says does not establish boundaries between private and public "
                      "land; only land under a lease it keeps is drawn, few that ended before 2000 and none of "
                      "University Lands, and a lease under a river, a lake, a bay or a road is not told, so silence is "
                      "no sign that the State owns nothing there; not a title opinion"},
    "state_lease_terms": {
        "domain": "market", "publisher": "Texas General Land Office",
        "title": "Energy Resources map service: the terms of the State's oil and gas leases",
        "url": "https://www.glo.texas.gov/land/gis-maps-and-data", "store": "data/oil/glo_state_leases.json.gz",
        "scope": "leases made within 10 mi in the five years to the day the map was read", "value": None,
        "transform": "each lease once, by the way to the nearest of the land drawn for it; on Relinquishment Act land "
                     "the State's half and the surface owner's together, the owner's part of a bonus taken to be as "
                     "much as the State's where no figure an acre is filed, the most it can have been",
        "limitation": "what those leases drew, not what this parcel's minerals would; a figure the office does not "
                      "give is left out, not read as nothing"},
    "pooled_units": {
        "domain": "title", "publisher": "Texas General Land Office",
        "title": "Energy Resources map service: the pooled oil and gas units the State has a part in, now and before",
        "url": "https://www.glo.texas.gov/land/gis-maps-and-data", "store": "data/oil/glo_units.json.gz",
        "scope": "the units drawn at the roll centroid and within 3 mi of it; a tract may reach past it", "value": None,
        "transform": "each unit's outline as the office draws it, to about a metre, and once by its number; strips "
                     "along one well and whole tracts pooled with no other are left out",
        "limitation": "the office's drawing: which tracts are committed to a unit its recorded designation says; a "
                      "unit with no State land, river or road in it is not on the map, so silence is no sign that the "
                      "tract is in none; not a title opinion"},
    "state_lease_bids": {
        "domain": "market", "publisher": "Texas General Land Office",
        "title": "Past Bid Sales: the Tabulations of Bids of the sealed-bid lease sales of state minerals",
        "url": "https://www.glo.texas.gov/energy/resources/past-bid-sales", "store": "data/oil/glo_lease_bids.json",
        "scope": "the sales' tracts in the parcel's county", "value": None,
        "transform": "the tracts that drew a bid, by county; the high bid over the acres the tabulation prints",
        "limitation": "preliminary high bids for state-owned minerals: not awards, not a royalty, and not what this "
                      "parcel's minerals would lease for"},
    "property_line": {
        "domain": "hazard",
        "publisher": "Texas Commission on Environmental Quality (tanks, cleanups, waste sites, contamination cases, "
                     "outfalls, supply wells, quarries); U.S. EPA (boundaries of Superfund sites); U.S. Geological "
                     "Survey (springs, cemeteries); U.S. Army Corps of Engineers (dams); FAA (towers)",
        "title": "The public registers held here, searched from the tract's own line", "url": None, "store": None,
        "scope": "the tract, by its outline or a circle of its acres, and half a mile or a mile beyond its line",
        "value": None,
        "transform": "straight line from a register's point, or from EPA's boundary of a Superfund site, to the "
                     "tract's line; a facility counted once by its number",
        "limitation": "a point can be an address, and a site its register does not place is not counted; a closed "
                      "case is not a finding of clean ground; not a Phase I"},
    "property_line_wells": {
        "domain": "hazard", "publisher": "Railroad Commission of Texas",
        "title": "Wellbores, injection and disposal wells, the orphan list and commercial waste sites, searched from "
                 "the tract's own line",
        "url": "https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/", "store": None,
        "scope": "the tract, by its outline or a circle of its acres, and half a mile beyond its line", "value": None,
        "transform": "straight line from each well's or site's point to the tract's line",
        "limitation": "a wellbore is placed where it ends; a plugging report is a report filed, not plugs found "
                      "sound; a well that no file places is not counted"},
    "tax": {"domain": "valuation", "publisher": "Texas Comptroller of Public Accounts", "title": "Property tax rates by taxing unit", "url": "https://comptroller.texas.gov/taxes/property-tax/rates/",
            "store": None, "scope": "the county and school district over the parcel", "transform": "rates summed; × assessed land value",
            "limitation": "special districts (MUD, ESD, hospital, college, water) are not counted"},
    "incentives": {"domain": "incentives", "publisher": "program statutes and the programs' own pages (see platform/docs/incentives.md)", "title": "Texas development incentive programs",
                   "url": None, "store": "data/incentives/programs.yaml", "scope": "the programs the engine models for the stated use",
                   "transform": "eligibility rules by jurisdiction and use", "limitation": "a program not modelled has not been checked; 'none valued' is not 'none exist'"},
    "desired_future_conditions": {"domain": "water", "publisher": "Texas Water Development Board (groundwater management areas' adopted DFCs)", "title": "Desired future conditions, 2021 joint planning",
                                  "url": "https://www.twdb.texas.gov/groundwater/dfc/", "store": "data/water/dfc_2021.json", "scope": "the groundwater management area and county",
                                  "transform": "restated", "limitation": "a planning target for an aquifer, not a permit or an allocation for any parcel"},
    "water_use": {"domain": "water", "publisher": "Texas Water Development Board", "title": "Water Use Survey — historical estimates", "url": "https://www.twdb.texas.gov/waterplanning/waterusesurvey/",
                  "store": "data/water/water_use.json", "scope": "the county, or the system named", "transform": "restated by year",
                  "limitation": "county use is not water available to a parcel"},
    "wastewater_capacity": {"domain": "water", "publisher": "TCEQ (discharge permits)", "title": "Wastewater outfalls and permitted flows", "url": "https://www.tceq.texas.gov/permitting/wastewater",
                            "store": None, "scope": "plants near the parcel", "transform": "nearest by straight line", "limitation": "a permitted flow is not spare capacity"},
}

STATUS = ("reported", "estimate", "confirm", "conflict", "unavailable")
STATUS_LABEL = {"reported": "Reported record", "estimate": "Acre estimate", "confirm": "Needs confirmation", "conflict": "Records disagree", "unavailable": "Not held"}

_META: dict = {}


def _store_dates(rel: str | None) -> dict:
    """{built, basis} for a store: the store's own meta date where its first 64 KB carries one
    ('built', 'retrieved', 'as_of', 'generated'), else the file's date on this host, and say which.
    Cached per (path, mtime) so a report never re-reads a store."""
    if not rel:
        return {}
    p = os.path.join(ROOT, rel)
    try:
        st = os.stat(p)
    except OSError:
        return {"built": None, "basis": "store not on this host"}
    key = (p, st.st_mtime_ns)
    if key in _META:
        return _META[key]
    head = ""
    try:
        op = gzip.open if p.endswith(".gz") else open
        with op(p, "rt", encoding="utf-8", errors="replace") as fh:
            head = fh.read(65536)
    except OSError:
        pass
    m = re.search(r'"(retrieved|built|as_of|generated|asof)"\s*:\s*"(\d{4}-\d{2}-\d{2})', head)
    out = ({"built": m.group(2), "basis": f"the store's own '{m.group(1)}' date"} if m
           else {"built": texasday.day(st.st_mtime), "basis": "the file's date on this host"})
    _META[key] = out
    return out


def fid(county: str | None, apn: str | None, key: str) -> str:
    """Stable for a parcel and a finding: the same id whatever the claim's wording or numbers."""
    return "ev-" + hashlib.sha1(f"{str(county).lower()}|{apn}|{key}".encode()).hexdigest()[:10]


_NUM = re.compile(r"(-?[\d,]+(?:\.\d+)?)\s*(ft|m|mi|MW|kV|mg/L|acres?|ac|%|gpm|acre-ft/yr)\b")


def _value(text: str) -> tuple:
    """The first figure with a unit; none where that is how far the line looks ("within 5 mi"), which is no value of the
    site's."""
    m = _NUM.search(text or "")
    if not m or text[:m.start()].endswith("within "):
        return None, None
    try:
        return float(m.group(1).replace(",", "")), m.group(2)
    except ValueError:
        return None, None


def _cdl_counties() -> str:
    """The counties whose Cropland Data Layer clip is held, named for the not-evaluated record."""
    try:
        import cropland                                                   # platform/etl, on the portal's path
        names = sorted(c.get("name") for c in (cropland.meta().get("counties") or {}).values() if c.get("name"))
    except ImportError:
        names = []
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names) or "no county"


def _slr_scope(site: dict) -> bool:
    """Is the parcel in one of the coastal counties NOAA's sea-level-rise data map? Elsewhere a
    missing sea-level row is outside the mapping, not a gap, and adds no record."""
    try:
        import levees                                                     # platform/etl, on the portal's path
        return levees.slr_in_scope(site.get("county"))
    except ImportError:
        return False


def _finding(site: dict, key: str, claim: str, *, status: str = "reported", src: dict | None = None, value=None, unit=None,
             excerpt: str | None = None, locator: str | None = None, conflicts: list | None = None, extra_limit: str | None = None) -> dict:
    src = src if src is not None else SOURCES.get(key) or {}
    if value is None and unit is None and "value" not in src:              # a source may say that its line gives none:
        value, unit = _value(claim)                                       # a lease's acres or depths are not the site's
    dates = _store_dates(src.get("store"))
    lim = "; ".join(x for x in (src.get("limitation"), extra_limit) if x) or None
    return {"id": fid(site.get("county"), site.get("apn"), key), "key": key, "domain": src.get("domain") or "other",
            "claim": claim, "value": value, "unit": unit, "scope": src.get("scope"),
            "publisher": src.get("publisher") or "source not yet registered for this line (platform/docs/data-rights.md lists the layer)",
            "title": src.get("title"), "url": src.get("url"),
            "dates": {"published": None, "store_built": dates.get("built"), "basis": dates.get("basis")},
            "locator": locator or (f"{src['store']}" if src.get("store") else f"site line '{key}'"),
            "excerpt": excerpt, "transformations": src.get("transform"), "status": status,
            "conflicts": conflicts or [], "freshness": None, "limitation": lim, "registered": bool(src)}


# what a figure of each kind of the ledger (values.py) is not; the platform's own are its arithmetic
VALUE_LIMITS = {"assessed": "a value for taxation, not a price", "asking": "an asking price, not a sale",
                "transaction": "a closed sale as its source reports it; how far another parcel compares is a judgement"}


def findings(site: dict, outline: dict | None = None) -> list[dict]:
    """Every finding on the site page as an evidence record, the decision-relevant domains first.
    `outline` is the cached TxGIO parcel outline (outline.cached), when one is held."""
    o = site.get("overview") or {}
    lines = site.get("lines") or {}
    out: list[dict] = []
    for key, text in lines.items():
        if not text:
            continue
        st = "reported"
        if key == "road" and "unverified" in text:
            st = "confirm"
        out.append(_finding(site, key, text, status=st))
    # water service: the CCN and the service area are two records; when one says a provider and the
    # other none, both are kept and the finding says they disagree
    ccn, svc = o.get("water_ccn"), (lines.get("water_system") or "")
    # three states: never read (None) is not evaluated, read and empty (NONE) is none, else a holder
    ccn_unread = ccn is None or str(ccn).strip() == ""
    ccn_none = not ccn_unread and str(ccn).upper() in ("NONE", "NULL")
    if ccn_unread:
        out.append(_finding(site, "water_service", "water CCN not evaluated for this parcel — the CCN pass has not reached it", status="unavailable",
                            src=dict(SOURCES["utilities"], limitation="not evaluated is not \"no provider\": run the CCN pass or ask the PUC")))
    elif ccn_none and "inside the mapped service area" in svc:
        out.append(_finding(site, "water_service_agreement", "no water CCN at the centroid, but the centroid lies inside a public water system's mapped service area",
                            status="conflict", src={"domain": "water", "scope": "the parcel's centroid", "publisher": "PUC (CCN) and TWDB (service areas)",
                                                    "limitation": "which record governs service is the provider's answer, not the map's"},
                            conflicts=[{"record": "PUC CCN", "says": "none"}, {"record": "TWDB service area", "says": svc[:160]}]))
    elif ccn_none:
        out.append(_finding(site, "water_service", "no certificated water provider (CCN) at the parcel", status="unavailable",
                            src=dict(SOURCES["utilities"], limitation="no CCN on the map is not proof no provider will serve; a well or an extension agreement is the route to price")))
    # groundwater district: never read is its own record, so a parcel the designations pass has not
    # reached never reads as one found outside every district
    if o.get("gcd") is None or str(o.get("gcd")).strip() == "":
        out.append(_finding(site, "groundwater_district", "groundwater district not evaluated for this parcel — the designations pass has not reached it",
                            status="unavailable", src=dict(SOURCES["groundwater"], limitation="not evaluated is not \"no district\": the district, if any, permits wells here")))
    # hazard context: a line that did not render is "not evaluated", never a clean record
    if not lines.get("severe_weather"):
        out.append(_finding(site, "severe_weather", "severe-weather history not evaluated for this parcel (the SPC store is not on this host, or the centroid is missing)",
                            status="unavailable"))
    if not lines.get("hazard_index"):
        out.append(_finding(site, "hazard_index", "FEMA National Risk Index not evaluated for this parcel (the NRI store is not on this host, or neither tract nor county matched)",
                            status="unavailable"))
    if not lines.get("incentive_geography"):
        out.append(_finding(site, "incentive_geography", "LIHTC, NMTC and USDA RD program geography not evaluated for this parcel (the stores are not on this host)",
                            status="unavailable"))
    if not lines.get("sea_level") and _slr_scope(site):
        out.append(_finding(site, "sea_level", "NOAA sea-level-rise inundation not evaluated for this coastal parcel (the store is not on this host, or the centroid is missing)",
                            status="unavailable"))
    for key, what in (("levees", "USACE National Levee Database"), ("radon", "EPA radon zone"), ("evacuation", "TxDOT hurricane evacuation routes"),
                      ("historic", "National Register of Historic Places"), ("mineral_sites", "USGS mineral-site records"),
                      ("agriculture", "USDA agriculture statistics for the county")):
        if not lines.get(key):
            out.append(_finding(site, key, f"{what} not evaluated for this parcel (the store is not on this host, the centroid is missing, or the county did not match)",
                                status="unavailable"))
    if not lines.get("cropland"):
        out.append(_finding(site, "cropland", f"USDA Cropland Data Layer at the parcel not evaluated — county clips are held for {_cdl_counties()} only",
                            status="unavailable"))
    if not lines.get("housing_market"):
        out.append(_finding(site, "housing_market", "ACS and FHFA housing figures not evaluated for this parcel (the stores are not on this host, or neither tract nor county matched)",
                            status="unavailable"))
    # acreage: the roll against the drawn outline, when both are held
    ol = outline or {}
    ga, ra = ol.get("drawn_acres") or ol.get("gis_acres"), o.get("acres")
    legal = ol.get("legal_acres")
    if legal and ra and abs(legal - ra) / max(ra, 1e-9) > 0.05:
        out.append(_finding(site, "acreage.legal", f"the parcel layer's legal acreage {legal:,.1f} ac against the roll's {ra:,.1f} ac ({abs(legal - ra) / ra:.0%} apart)",
                            status="conflict", value=legal, unit="acres",
                            src={"domain": "title", "publisher": "TxGIO StratMap parcel layer (the district's legal acreage field); appraisal roll", "scope": "the account",
                                 "limitation": "neither is a survey; the deed's own description and a survey settle it"},
                            conflicts=[{"record": "legal acreage (parcel layer)", "says": f"{legal:,.1f} ac"}, {"record": "appraisal roll", "says": f"{ra:,.1f} ac"}]))
    if ga and ra:
        gap = abs(ga - ra) / max(ra, 1e-9)
        out.append(_finding(site, "acreage", f"roll acreage {ra:,.1f} ac; the drawn outline measures {ga:,.1f} ac ({gap:.0%} apart)",
                            status="conflict" if gap > 0.05 else "reported", value=ra, unit="acres",
                            src={"domain": "title", "publisher": "appraisal roll; TxGIO StratMap parcel outline", "scope": "the account",
                                 "limitation": "neither is a survey; a gap over 5% is a question for the title company and a surveyor"},
                            conflicts=[{"record": "appraisal roll", "says": f"{ra:,.1f} ac"}, {"record": "TxGIO outline", "says": f"{ga:,.1f} ac"}] if gap > 0.05 else []))
    else:
        # ONE OF THE TWO IS MISSING (2026-12-16). This said "roll acreage 0.0 ac; no drawn outline held to check it
        # against" of an account with no acreage on the roll, and said it of one whose outline is held, too.
        roll = {"domain": "title", "publisher": "appraisal roll", "scope": "the account",
                "limitation": "a roll acreage is the district's, not a survey"}
        if ra:
            out.append(_finding(site, "acreage",
                                f"roll acreage {ra:,.1f} ac; no drawn outline held to check it against",
                                status="unavailable", value=ra, unit="acres", src=roll))
        elif ga:
            out.append(_finding(site, "acreage", f"no acreage on the roll; the drawn outline measures {ga:,.1f} ac",
                                status="reported", value=ga, unit="acres",
                                src={"domain": "title", "publisher": "TxGIO StratMap parcel outline",
                                     "scope": "the account",
                                     "limitation": "an outline's area is not a survey, and the roll holds no acreage "
                                                   "beside it"}))
        else:
            out.append(_finding(site, "acreage", "no acreage on the roll, and no drawn outline held",
                                status="unavailable", unit="acres", src=roll))
    # title: the roll's deed reference, or its absence — never a title opinion
    if not lines.get("deeds"):
        out.append(_finding(site, "deeds", "no deed reference held for this account; the county clerk's index was not read", status="unavailable",
                            extra_limit="title, easements and access are the title company's; the clerk's record is the source"))
    # valuation: every value on the card with its kind — assessed, asking, closed, modeled
    for i, e in enumerate((site.get("values") or {}).get("entries") or []):
        kind = e.get("kind") or "value"
        out.append(_finding(site, f"value.{kind}.{i}", f"{e.get('label')}: ${e.get('value'):,.0f}" + (f" (${e['per_acre']:,.0f}/ac)" if e.get("per_acre") is not None else ""),
                            status="estimate" if kind == "modeled" else "reported", value=e.get("value"), unit="USD",
                            src={"domain": "valuation", "publisher": e.get("source"), "scope": "the parcel", "transform": e.get("basis"),
                                 "limitation": VALUE_LIMITS.get(kind, "Acre's arithmetic on stated assumptions")},
                            excerpt=e.get("basis"), locator="the price card"))
    order = {"water": 0, "power": 1, "access": 2, "title": 3, "valuation": 4, "flood": 5, "hazard": 6, "heritage": 7, "incentives": 8, "market": 9}
    out.sort(key=lambda f: (order.get(f["domain"], 10), STATUS.index(f["status"]) if f["status"] in STATUS else 9))
    return out


def summary(fs: list[dict], hidden: int = 0) -> dict:
    """Counts by status, and the share of findings whose source is registered; `hidden` is how many more a presentation
    does not show (present.listed)."""
    n = {s: 0 for s in STATUS}
    for f in fs:
        n[f["status"]] = n.get(f["status"], 0) + 1
    reg = sum(1 for f in fs if f["registered"])
    return {"n": len(fs), "by_status": n, "registered": reg, **({"not_shown": hidden} if hidden else {})}
