"""The oilfield lens: a parcel's oilfield water rows gathered into three parts — supply, demand and disposal — each a
set of dated facts with their reach, kept out of the Readiness Water score.

    import oilfieldlens
    oilfieldlens.lens(record)      # {"parts": [...], "is_not": ...} for one site record (location.lat, location.lon,
                                   # parcel.county, parcel.gcd)

WHY IT IS SEPARATE. oilfield-water-new-sources.md ends by proposing it: the Readiness Water score is about supplying
development, so oilfield signals stay out of it and are gathered here instead. The readiness engines (readiness.py,
landscore.py) import nothing of this, and nothing here reads a score.

WHAT A FACT IS. A site line's own sentence (sitelines.LINES, so the lens and the rows never say different things), with
the reach the line measures over and the date each store under it was read (data/water/freshness.json, or an overlay's or
a rules file's own date, or the day a district's answer to a records request was received); the fact is dated by its
oldest store. A line with nothing to say is said as an absence within
its reach, never left out, and a line whose store is not built yet says so. The lens adds no figure the rows do not
carry: the only facts of its own are which groundwater district the parcel's point lies in, from TWDB's district map,
that district's own rules where the supply row is silent, its management zones and rules on curtailment and on
spacing in brief (districtoilfield.briefs), what its enabling law says of oilfield water (districtlaws.py:
wells the Railroad Commission permits, water leaving the district and the chapter's own lines on oil and gas in the
supply part, its standing before the Commission on an injection well in the disposal part),
what its own records give of what it has permitted and what was used, in the groundwater line's own words, in the
supply part (districtproduction.py: the report it publishes; permitregisters.py: the permit register its office sent;
replyproduction.py: the reports, charts, sheets and readings its office sent), and a basin label: which of USGS's
assessment units hold the point (build_permian_aus.py: the Midland and Delaware Basins' shale releases, then the
Permian Basin Province's 2008 assessment; build_eagleford_aus.py: the Eagle Ford Group), said as assessment units,
never as the basin itself.

THE PARTS.
  supply    water an oilfield draws near here and the rules on drawing it
  demand    water oilfield work takes near here
  disposal  where produced water goes near here, and what bounds putting it there

WHAT IT IS NOT. No part, fact or label promises water, a permit or a buyer, and none ranks, scores or grades the
parcel: these are facts on record with their dates and reach.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import districtlaws                                                        # noqa: E402
import districtoilfield                                                    # noqa: E402
import districtproduction                                                  # noqa: E402
import gcdnames                                                            # noqa: E402
import oilfieldsupply                                                      # noqa: E402
import permitregisters                                                     # noqa: E402
import replyproduction                                                     # noqa: E402
import sitelines                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FRESHNESS = os.path.join(ROOT, "data", "water", "freshness.json")
GCD_LAYER = os.path.join(ROOT, "data", "overlays", "gcd.geojson")
LAW_STORE = "data/water/district_enabling_laws.json"
# The district's own records of what it has permitted and what was used, as the groundwater line reads them: the report
# it publishes, the registers the districts' offices sent, and the records they sent of what was pumped or billed (the
# reports, charts and sheets a person read into one file, the meter readings imported store by store).
PRODUCTION_STORE = "data/water/district_production.json"
REGISTER_STORE = "data/water/district_permit_registers/"
REPLY_STORE = "data/water/district_reply_production.yaml"
READINGS_STORE = "data/water/district_reply_production/"
AU_LAYER = os.path.join(ROOT, "data", "overlays", "permian_aus.geojson")
EF_LAYER = os.path.join(ROOT, "data", "overlays", "eagleford_aus.geojson")
HV_LAYER = os.path.join(ROOT, "data", "overlays", "haynesville_aus.geojson")
# The releases the basin label draws on, most particular first: the two shale releases (round 4), then the Permian Basin
# Province's own 2008 assessment, then the Eagle Ford Group's (round 5, step 44), then the Haynesville Formation's
# (2026-11-09), whose conventional units lie deep under much of East, Central and South Texas, so an Eagle Ford unit
# holding the point is said first.
SHALE_BASINS = ("Midland Basin", "Delaware Basin")
BROAD = (("Permian Basin Province", "across the Permian Basin Province"),
         ("Eagle Ford", "for the Eagle Ford Group and associated Cenomanian-Turonian strata"),
         ("Haynesville", "for the Haynesville Formation"))

# (key, title, what the part is about, its rows). Each row: (site-line key, the reach the line measures over, the stores it
# reads — paths under the repository, a per-county directory named by the directory — and what its silence means).
PARTS = (
    ("supply", "Supply", "water an oilfield draws near here, and the rules on drawing it", (
        ("oilfield_supply_wells", "within 1, 2 and 5 mi of the centroid, the county, and the parcel's groundwater district",
         ("data/water/oilfield_supply_wells.json.gz", "data/water/sdr_tech/", "data/water/district_rules.yaml",
          "data/water/district_fees.json", "data/water/district_fee_schedules.json", "data/overlays/gcd.geojson"),
         "no driller's report filed for rig or fracking supply within 5 mi or naming the county, and no district register "
         "listing an oilfield use there"),
        ("brackish_band", "within 5 mi of the centroid",
         ("data/water/bracs.json", "data/water/bracs_geology.json", "data/water/bgpz.json"),
         "TWDB's BRACS database holds nothing within 5 mi"),
        ("desal_plant", "the nearest public water supply desalination plant on TWDB's map, however far",
         ("data/water/desal_supply.json",),
         "TWDB's desalination map holds no plant"),
        ("ul_water", "the University Lands section holding the centroid, or the nearest within 25 mi",
         ("data/water/university_lands_water.json", "data/overlays/university_lands.geojson"),
         "no University Lands section within 25 mi of the centroid; nearly all of its land lies in West Texas"),
    )),
    ("demand", "Demand", "water oilfield work takes near here", (
        ("frac_activity", "within 5 and 10 mi of the centroid, and the county",
         ("data/water/fracfocus_tx.json.gz",),
         "no frac job disclosed to FracFocus ended within 10 mi"),
        ("drilling_permits", "within 5 and 10 mi of the centroid, counted back from the file's date",
         ("data/water/drilling_permits.json.gz",),
         "no drilling permit of the ten years to the file's date within 10 mi"),
        ("frac_water_ahead", "within 5 and 10 mi of the centroid, the 24 months to the permit file's date",
         ("data/water/drilling_permits.json.gz", "data/water/fracfocus_tx.json.gz",
          "data/oil/wells.meta.json", "data/overlays/permian_aus.geojson"),
         "no horizontal well permitted in the 24 months to the permit file's date within 10 mi"),
        ("oilfield_demand", "the county",
         ("data/water/gw_pumpage.json", "data/water/water_use_sources.json", "data/water/swp_2027.json",
          "data/water/oilfield_supply_wells.json.gz", "data/mag/"),
         "no driller's report filed for oilfield supply names the county, so TWDB's mining water there is not read as "
         "oilfield water"),
        ("unit_water", "the USGS assessment unit holding the centroid",
         ("data/water/usgs_water_proppant.json", "data/overlays/eagleford_aus.geojson",
          "data/overlays/haynesville_aus.geojson"),
         "outside every assessment unit USGS has assessed for water and proppant: the Eagle Ford Group's four oil and "
         "gas units and the Haynesville Sabine Uplift gas unit (it has assessed none in the Permian Basin)"),
    )),
    ("disposal", "Disposal", "where produced water goes near here, and what bounds putting it there", (
        ("produced_water_tests", "within 5 and 10 mi of the centroid, each completion's latest test of the 24 months to "
         "the files' date",
         ("data/water/well_tests.json.gz",),
         "no oil or gas well test of the 24 months to the files' date within 10 mi"),
        ("disposal_wells", "within 5 mi of the centroid",
         ("data/water/disposal_wells.json", "data/water/uic_wells.json.gz", "data/water/uic_tests.json"),
         "no disposal well within 5 mi"),
        ("enhanced_recovery", "within 5 and 10 mi of the centroid, the store's twelve H-10 months",
         ("data/water/uic_wells.json.gz",),
         "no well permitted for secondary or tertiary recovery within 10 mi"),
        ("carbon_storage", "within 50 mi of the centroid, and the county and the counties that touch it",
         ("data/water/class_vi.json",),
         "no Class VI storage project on RRC's notices within 50 mi, and no application on its tracker in the "
         "county or a county that touches it but a withdrawn one"),
        ("storage_brine", "within 1 and 5 mi of the centroid",
         ("data/water/uic_wells.json.gz",),
         "no well permitted for underground storage or brine mining within 5 mi"),
        ("commercial_waste_sites", "the nearest site on RRC's map of commercial waste disposal sites, however far, and "
         "within 5 and 10 mi of the centroid, by RRC's permit type",
         ("data/water/rrc_waste_sites.json",),
         "RRC's map holds no commercial waste disposal site"),
        ("daily_injection", "within 5 mi of the centroid",
         ("data/water/texnet_injection.json.gz",),
         "no well within 5 mi reports daily injection to TexNet"),
        ("swd_screen", "the county's RRC district, the half-mile and two-mile review areas, and 25 km",
         ("data/water/rrc_swd_rules.yaml", "data/overlays/sra.geojson", "data/water/seismicity.json.gz",
          "data/water/uic_wells.json.gz", "data/water/uic_tests.json", "data/water/rrc_wellbores.json.gz"),
         "the county lies outside RRC Districts 7C, 8 and 8A, where the 2025 Permian guidelines apply"),
        ("seismic_response_area", "the Seismic Response Areas' rings, and 25 km outside them",
         ("data/overlays/sra.geojson",),
         "more than 25 km outside every Seismic Response Area"),
        ("seismicity", "within 25 km of the centroid, and M3 or more within 100 km",
         ("data/water/seismicity.json.gz",),
         "the record has no point to measure from"),
        ("shaking", "at the centroid, from the ShakeMap of every earthquake of M4 or more since 2000 that reaches Texas",
         ("data/water/shakemaps.json.gz",),
         "no ShakeMap of an earthquake of M4 or more since 2000 estimates MMI IV (light) or more at the centroid"),
        ("oil_gas_wellbores", "within ½ and 1 mi of the centroid",
         ("data/water/rrc_wellbores.json.gz",),
         "no mapped oil or gas wellbore within 1 mi"),
        ("orphan_wells", "within 1, 2 and 5 mi of the centroid, and the county",
         ("data/water/orphan_wells.json.gz", "data/water/rrc_wellbores.json.gz"),
         "no well on the Railroad Commission's orphan list within 5 mi"),
        ("usable_water_bound", "within 2 mi of the centroid",
         ("data/water/protection_depths.json.gz", "data/water/surface_casing.json.gz"),
         "no well with a protection depth in RRC's Full Wellbore file and no oil or gas well completed since 2014 with a "
         "readable surface string within 2 mi"),
        ("produced_water_chemistry", "within 10 mi of the centroid, and the county",
         ("data/water/produced_water_chem.json.gz",),
         "no produced-water sample within 10 mi and none placed in the county"),
        ("produced_water_permits", "within 50 mi of the centroid, and the county",
         ("data/water/produced_water_permits.json",),
         "no pending application to discharge treated produced water within 50 mi or in the county"),
        ("oilfield_violations", "within 2 and 5 mi of the centroid, since August 2015",
         ("data/water/rrc_violations.json.gz",),
         "no violation RRC's inspectors found at a well within 5 mi since August 2015"),
        ("h8_spills", "within 2 mi of the centroid, and the county, since 2009",
         ("data/water/h8_spills.json.gz",),
         "no H-8 loss report placed within 2 mi, and none in the county since 2009"),
        ("oilfield_water_quality", "within 2 mi (contamination cases) and 5 mi (outfalls) of the centroid",
         ("data/water/gw_contamination.json", "data/water/outfalls.json", "data/water/npdes_sics.json"),
         "no oil and gas contamination case within 2 mi and no oil and gas-coded outfall within 5 mi"),
        ("salinity_trend", "within 3 mi of the centroid",
         ("data/water/salinity_trends.json",),
         "no water well within 3 mi that TWDB sampled for chloride or dissolved solids three years apart"),
    )),
)
# What each part would hold and does not yet: said, so an absence of the source is never read as an absence of the thing.
NOT_HELD: dict = {}     # since 2026-11-08 every part holds what it names: RRC's drilling permits and spud dates (§7) last
IS_NOT = ("facts on record with their dates and reach — not water available to anyone, not a permit or the chance of one, "
          "not a buyer, a price or a contract, and no part of the Readiness Water score")


@functools.lru_cache(maxsize=1)
def _freshness() -> dict:
    """{store as freshness.json names it: the date its source was read}."""
    try:
        with open(FRESHNESS, encoding="utf-8") as fh:
            return {r["store"]: r.get("retrieved") or None for r in json.load(fh).get("stores") or []}
    except (OSError, ValueError):
        return {}


@functools.lru_cache(maxsize=64)
def _own_date(rel: str) -> str | None:
    """A store's own date where freshness.json does not list it: an overlay's .meta.json, or a rules file's as_of."""
    p = os.path.join(ROOT, rel)
    if rel.endswith(".geojson"):
        try:
            with open(p[:-len(".geojson")] + ".meta.json", encoding="utf-8") as fh:
                m = json.load(fh)
            return m.get("retrieved") or m.get("fetched") or m.get("built")
        except (OSError, ValueError):
            return None
    if rel.endswith(".yaml") and os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                hit = re.match(r"^as_of:\s*['\"]?(\d{4}-\d{2}-\d{2})", line)
                if hit:
                    return hit.group(1)
    return None


def store_date(rel: str, district: str | None = None) -> str | None:
    """When the source under a store was read: freshness.json's retrieved date, else the store's own date; for the district
    rules file, the date the parcel's district's oilfield block was read by hand; for the registers and the records the
    districts' offices sent, the day the parcel's district's answer was received, which is what the record is as of."""
    if rel == "data/water/district_rules.yaml":
        hit = districtoilfield.record(district) if district else None
        return (hit[1].get("read_on") if hit else None)
    if rel == REGISTER_STORE:
        reg = permitregisters.store(district) if district else None
        return ((reg or {}).get("meta") or {}).get("received")
    if rel == REPLY_STORE:
        sent = replyproduction.entry(district) if district else None
        return (sent[1].get("received") if sent else None)
    if rel == READINGS_STORE:
        read = replyproduction.readings(district) if district else None
        return ((read or {}).get("meta") or {}).get("received")
    name = rel[len("data/water/"):] if rel.startswith("data/water/") else rel[len("data/"):]
    f = _freshness()
    for k in (name, name.rstrip("/") + ".json"):
        if f.get(k):
            return f[k]
    if name.endswith("/"):                                             # a per-county or per-release directory
        hits = sorted(v for k, v in f.items() if k.startswith(name) and v)
        if hits:
            return hits[0]
    return _own_date(rel)


def _span(dated: dict) -> dict:
    """{"read": the oldest store's date, "read_last": the newest's}: a fact is dated by its oldest store, and the span says
    when its stores were read apart."""
    ds = sorted(d for d in dated.values() if d)
    return {"read": ds[0] if ds else None, "read_last": ds[-1] if ds else None}


def _present(rel: str) -> bool:
    return os.path.exists(os.path.join(ROOT, rel))


@functools.lru_cache(maxsize=1)
def _districts():
    """[(shapely geometry, SHORTNAM)] over TWDB's groundwater conservation district map."""
    from shapely.geometry import shape
    with open(GCD_LAYER, encoding="utf-8") as fh:
        feats = json.load(fh).get("features") or []
    return [(shape(f["geometry"]), str((f.get("properties") or {}).get("SHORTNAM") or "").strip()) for f in feats]


@functools.lru_cache(maxsize=1)
def _units():
    """[(shapely geometry, properties)] over USGS's assessment units in the three overlays; [] without any layer."""
    from shapely.geometry import shape
    out = []
    for layer in (AU_LAYER, EF_LAYER, HV_LAYER):
        if os.path.exists(layer):
            with open(layer, encoding="utf-8") as fh:
                out += [(shape(f["geometry"]), f.get("properties") or {}) for f in json.load(fh).get("features") or []]
    return out


def basin_of(record: dict) -> dict | None:
    """The basin label: {"basin", "units", "of", "label"} — which release's assessment units hold the centroid, how many of
    them, and the sentence the lens card shows; the label says these outline assessed formations, not the basin. A shale
    release that holds the point is said first; else the Permian Basin Province's 2008 units, then the Eagle Ford's, with
    the smallest unit holding the point named by USGS's own name. None without the layers or a point."""
    lat, lon = record.get("location.lat"), record.get("location.lon")
    units = _units()
    if lat is None or lon is None or not units:
        return None
    from shapely.geometry import Point
    pt = Point(float(lon), float(lat))
    releases: dict = {}
    for _g, p in units:
        releases.setdefault(p.get("basin"), p)
    held = [(g, p) for g, p in units if g.contains(pt)]
    hits = [p for _g, p in held if p.get("basin") in SHALE_BASINS]
    basins = sorted({p.get("basin") for p in hits})
    shale = {b: p for b, p in releases.items() if b in SHALE_BASINS}
    if len(basins) == 1:
        b = basins[0]
        r = releases[b]
        n, of = len(hits), sum(1 for _g, p in units if p.get("basin") == b)
        return {"basin": b, "units": n, "of": of,
                "label": (f"inside {n} of the {of} assessment units USGS drew for the {b}'s {r.get('assessed')} "
                          f"({r.get('year')}): outlines of the formations it assessed, not the structural basin")}
    if basins:
        named = " and ".join(f"the {b}'s {p.get('assessed')} ({p.get('year')})" for b, p in sorted(shale.items()))
        return {"basin": " / ".join(basins), "units": len(hits), "of": sum(1 for _g, p in units if p.get("basin") in SHALE_BASINS),
                "label": f"inside assessment units USGS drew for {named}: outlines of assessed formations, not the basins"}
    for b, drawn in BROAD:
        mine = [(g, p) for g, p in held if p.get("basin") == b]
        if not mine:
            continue
        n = len({p.get("au_code") for _g, p in mine})
        of = len({p.get("au_code") for _g, p in units if p.get("basin") == b})
        smallest = min(mine, key=lambda gp: gp[0].area)[1].get("au_name")
        which = f"the smallest of them its {smallest} unit" if n > 1 else f"its {smallest} unit"
        return {"basin": b, "units": n, "of": of,
                "label": (f"inside {n} of the {of} assessment units USGS drew {drawn} ({releases[b].get('year')}), {which}: "
                          "outlines of the formations it assessed, not the structural basin")}
    names = [f"the {b}'s {p.get('assessed')} ({p.get('year')})" for b, p in sorted(shale.items())]
    names += [f"{drawn.split(' ', 1)[1]} ({releases[b].get('year')})" for b, drawn in BROAD if b in releases]
    named = ", ".join(names[:-1]) + f" and {names[-1]}" if len(names) > 1 else "".join(names)
    return {"basin": None, "units": 0, "of": len({p.get("au_code") for _g, p in units}),
            "label": (f"outside every assessment unit USGS drew for {named}; those outline the formations it assessed, "
                      "not the basins, so this does not place the parcel outside any basin")}


def district_of(record: dict) -> tuple[str | None, str]:
    """(the parcel's groundwater district or None, how that is known): the record's own stamp where it carries one —
    "NONE" once a pass checked and found none — else the point tested against TWDB's district map."""
    g = record.get("parcel.gcd")
    if isinstance(g, str) and g.strip():
        return (None if g.strip().upper() == "NONE" else g.strip()), "the parcel's own stamp"
    lat, lon = record.get("location.lat"), record.get("location.lon")
    if lat is None or lon is None:
        return None, "unknown"
    from shapely.geometry import Point
    pt = Point(float(lon), float(lat))
    names = sorted({n for geom, n in _districts() if n and geom.contains(pt)})
    return (" / ".join(names) if names else None), "TWDB's district map at the centroid"


def _row(key: str, reach: str, stores: tuple, silence: str, record: dict, district: str | None, lines: dict | None) -> dict:
    text = lines.get(key) if lines is not None else sitelines.LINES[key](record)
    dated = {s: store_date(s, district) for s in stores}
    missing = [s for s in stores if not _present(s)]
    fact = {"row": key, "reach": reach, "text": text, "stores": dated, **_span(dated)}
    if not text:
        fact["silence"] = (f"not yet held: {', '.join(os.path.basename(s.rstrip('/')) for s in missing)} is not built"
                           if missing else silence)
    return fact


def lens(record: dict, lines: dict | None = None) -> dict:
    """The three parts for one site record. lines: the rows already rendered for it ({key: sentence}, a silent row left
    out), as the portal's site payload holds them; without it the rows are rendered here. Pure apart from reading the
    stores the rows read and TWDB's district map."""
    rec = dict(record or {})
    district, known_by = district_of(rec)
    parts = []
    for key, title, about, rows in PARTS:
        facts = [_row(k, reach, stores, silence, rec, district, lines) for k, reach, stores, silence in rows]
        if key == "supply":
            facts += _district_facts(facts[0], rec, district, known_by)
        if key in ("supply", "disposal"):
            facts += _law_facts(key, district, known_by)
        if key == "supply":
            facts += _record_facts(rec, district, known_by)
        parts.append({"part": key, "title": title, "about": about, "facts": facts, "not_held": list(NOT_HELD.get(key, ()))})
    return {"parts": parts, "district": district, "district_from": known_by, "basin": basin_of(rec), "is_not": IS_NOT}


def _district_facts(supply: dict, rec: dict, district: str | None, known_by: str) -> list[dict]:
    """The district facts the supply row carries only when it speaks: which district the parcel lies in, its export charge
    and its own rules on oilfield water."""
    gcd_read = store_date("data/overlays/gcd.geojson")
    if district is None:
        if known_by == "unknown":
            return []
        where = ("the parcel's own record places it" if known_by == "the parcel's own stamp"
                 else "the centroid lies")
        dated = {"data/overlays/gcd.geojson": gcd_read}
        return [{"row": "groundwater_district", "reach": "the parcel's point", "stores": dated, **_span(dated),
                 "text": (f"no groundwater conservation district: {where} outside every district on TWDB's district map, so "
                          "no district's rules or fees reach a well here (the rule of capture)")}]
    brief = _brief_facts(district, known_by)
    if supply.get("text") and known_by == "the parcel's own stamp":
        return brief                         # the supply row already says the district's oilfield rules, and not these
    out = []
    exp = oilfieldsupply.export_clause(district)
    own = districtoilfield.clause(district)
    rules_read = store_date("data/water/district_rules.yaml", district)
    dated = {"data/water/district_rules.yaml": rules_read, "data/overlays/gcd.geojson": gcd_read}
    for text in (exp, own):
        if text:
            out.append({"row": "groundwater_district", "reach": f"{district}, the parcel's groundwater district ({known_by})",
                        "text": text, "stores": dated, **_span(dated)})
    return out + brief


def _brief_facts(district: str, known_by: str) -> list[dict]:
    """The district's management zones and its rules on curtailment and on spacing, as its entry holds them in brief
    (2026-12-19): the rules on drawing water a well here is held to beside its oilfield rules, which zone decides what,
    how a permit's volume can be cut or new permits halted, and how far a well stands from the property lines and from
    other wells. One fact each, for each district the point lies in, dated as the district's other rules are, beside
    TWDB's district map. The water read says the same sentences."""
    out = []
    for name in district.split(" / "):
        dated = {"data/water/district_rules.yaml": store_date("data/water/district_rules.yaml", name),
                 "data/overlays/gcd.geojson": store_date("data/overlays/gcd.geojson")}
        reach = f"{name}, the parcel's groundwater district ({known_by})"
        for text in districtoilfield.briefs(name):
            out.append({"row": "district_rules_in_brief", "reach": reach, "text": text, "stores": dated,
                        **_span(dated)})
    return out


def _law_facts(part: str, district: str | None, known_by: str) -> list[dict]:
    """What the district's enabling law says of oilfield water, as a fact of the district in the part it bears on: one
    fact for each district the parcel lies in whose chapter says anything of the kind. A chapter's silence is not said,
    and a district with no chapter in the code gets no fact: chapter 36 of the Water Code governs there, and it is not
    read here."""
    out = []
    for name in (district.split(" / ") if district else ()):
        law = districtlaws.oilfield(name)
        said = (law or {}).get(part) or []
        if not law or not said:
            continue
        dated = {LAW_STORE: store_date(LAW_STORE), "data/overlays/gcd.geojson": store_date("data/overlays/gcd.geojson")}
        out.append({"row": "district_enabling_law", "reach": f"{name}, the parcel's groundwater district ({known_by})",
                    "text": (f"its enabling law (Special District Local Laws Code ch. {law['chapter']}): "
                             + "; ".join(said) + " — the chapter as the code prints it, beside chapter 36 of the "
                             "Water Code; not the district's rules, and not a permit"),
                    "stores": dated, **_span(dated)})
    return out


def _record_facts(rec: dict, district: str | None, known_by: str) -> list[dict]:
    """What the district's own records give of what it has permitted and what was used: the groundwater line's own
    clauses for the report it publishes, the permit register its office sent and the records of what was pumped or
    billed that its office sent, a fact each, in the line's order, each dated by its store beside TWDB's district map.
    One set for each district the parcel lies in; none for a district an enabling act replaced, whose line says the
    dissolved district's records are not its successor's, and none for a district with no record held. Each clause says
    in its own words what it is not: a district-wide figure for a past year, not this parcel's water."""
    out = []
    for name in (district.split(" / ") if district else ()):
        if gcdnames.succeeded_by(name):
            continue
        said = ((districtproduction.clause(name, rec.get("parcel.county")).lstrip("; "), PRODUCTION_STORE),
                (permitregisters.clause(name), REGISTER_STORE),
                (replyproduction.clause(name, rec.get("parcel.county")),
                 REPLY_STORE if replyproduction.entry(name) else READINGS_STORE))
        for text, store in said:
            if not text:
                continue
            dated = {store: store_date(store, name), "data/overlays/gcd.geojson": store_date("data/overlays/gcd.geojson")}
            out.append({"row": "district_water_records", "reach": f"{name}, the parcel's groundwater district ({known_by})",
                        "text": text, "stores": dated, **_span(dated)})
    return out


def text_lines(lz: dict) -> list[str]:
    """The lens as plain lines for a memo: each part, its facts with reach and date, its absences and what is not held."""
    out = []
    for p in lz.get("parts") or []:
        out.append(f"{p['title']} — {p['about']}")
        for f in p["facts"]:
            when = ("" if not f.get("read") else f" (read {f['read']})" if f["read"] == f.get("read_last")
                    else f" (read {f['read']} to {f['read_last']})")
            out.append(f"  · {f['reach']}{when}: " + (f["text"] if f.get("text") else f"nothing on record — {f['silence']}"))
        out += [f"  · {n}" for n in p.get("not_held") or []]
    out.append(f"The lens is {lz.get('is_not') or IS_NOT}.")
    return out
