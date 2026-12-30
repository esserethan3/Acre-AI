#!/usr/bin/env python3
"""
landspec — loader, validator, and gate evaluator for county_rules.yaml

Deliberately small. Does four things:
  1. Loads the spec and reports structural health
  2. Ages every fact against its TTL and marks STALE
  3. Recomputes ready_to_score from actual provenance, not the stored flag
  4. Runs a parcel through the gates and returns a yield BOUND, never a point estimate

Design rule carried from the spec: refuse rather than guess.
"""

from __future__ import annotations
import json, re, os, sys, math, yaml
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any

# The entire "re-verify on TTL" discipline runs off this one date, so pinning it
# to a literal silently switches that discipline OFF: every fact reports age 0,
# is_stale can never return True, and recompute_readiness can never emit a STALE
# reason no matter how old the ruleset gets.
#
# It was pinned at 2026-07-21 -- the day the spec was last hand-authored, and the
# same as_of the Hays Trinity facts carry. The effect was that the moratorium
# gating all 115,534 Hays parcels (ttl_days: 30) could never expire: on
# 2026-08-18 its true age was 28 days and the engine still read it as 0.
#
# Real date by default. ACRE_TODAY pins it for tests and for reproducing a past
# run -- deliberately, and visibly, rather than by accident.
def _today() -> date:
    raw = os.environ.get("ACRE_TODAY")
    if not raw:
        return date.today()
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        raise SystemExit(f"ACRE_TODAY must be YYYY-MM-DD, got {raw!r}")


TODAY = _today()
DEFAULT_TTL = 180

# How far ahead the audit warns about BLOCKING facts nearing their TTL. Two weeks
# is roughly the turnaround on re-verifying a county ordinance by phone.
EXPIRY_WARN_DAYS = 14

# Public ownership, by name. Deliberately conservative: a false positive drops a
# real candidate, so patterns must be unambiguous. Bare "US"/"USA" is NOT here --
# it matched "US TRINITY SMITHWICK", a private partnership.
#
# This lives in the engine, not in the contact sheet that first needed it,
# because the question it answers -- can this parcel be bought at all? -- is a
# gate, and a second copy of this pattern would eventually disagree with the
# first about who owns what.
PUBLIC_OWNER = re.compile(
    r"(TEXAS PARKS|PARKS *(AND|&) *WILDLIFE|FISH *(AND|&) *WILDLIFE|UNITED STATES|"
    r"U\.S\. (FISH|FOREST|ARMY|DEPARTMENT|BUREAU)|LOWER COLORADO RIVER|\bLCRA\b|"
    r"STATE OF TEXAS|GENERAL LAND OFFICE|"
    # Both word orders. Texas CADs write the municipality LAST -- "MARBLE FALLS
    # CITY OF", "BURNET COUNTY OF" -- so a prefix-only pattern misses them
    # entirely: it let 483 city-owned and 59 county-owned Burnet parcels
    # through, which is the failure mode this gate exists to prevent.
    r"\b(CITY|TOWN|COUNTY|VILLAGE) OF\b|"
    r"SCHOOL DIST|\bISD\b|MUNICIPAL UTILITY|\bMUD\b|WATER (CONTROL|IMPROVEMENT) DIST|"
    r"CORPS OF ENGINEERS|TXDOT|DEPARTMENT OF TRANSPORT|HOUSING AUTHORITY|"
    # Statewide spellings the Burnet-built list missed (2026-10-08 statewide
    # screen): "U S A", "U S ARMY CORP OF ENGINEERS", "U S GOVERNMENT", a county
    # named without "of" ("TRAVIS COUNTY", "TRAVIS COUNTY TRUSTEE"), port,
    # transit, river and airport authorities, DART, the DFW airport's "DALLAS &
    # FT WORTH CITIES", flood-control and other special districts, and the
    # state university systems.
    r"^\s*U\.? ?S\.? ?A\.?\s*$|\bU\.? ?S\.? (ARMY|GOVERNMENT|GOVT|DEPT|POSTAL|NAVY|AIR FORCE)\b|CORPS? OF ENGINEERS|"
    r"^[A-Z .'-]+ COUNTY( TRUSTEE)?\s*$|\b(PORT|TRANSIT|RIVER|NAVIGATION|AIRPORT) AUTHORITY\b|^\s*PORT OF |"
    r"^\s*(DART|DALLAS AREA RAPID TRANSIT)\s*$|\bCITIES\s*$|"
    r"\b(FLOOD CONTROL|NAVIGATION|DRAINAGE|IRRIGATION|HOSPITAL|COLLEGE|FRESH WATER SUPPLY|SPECIAL UTILITY) DIST|"
    r"UNIVERSITY OF TEXAS|TEXAS A ?& ?M\b|TEXAS TECH UNIV|BOARD OF REGENTS|\bSTATE OF TX\b|PARKS? BOARD|PARKS (AND|&) REC)", re.I)


# ---------------------------------------------------------------- loading ----

# What the documents behind the blocking rules last answered (platform/bulk/check_county_sources.py).
CHECKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "crawl", "county_rule_checks.json")


def confirmations(path: str | None = None) -> dict[str, str]:
    """{address of a document: the last day on which it was still the file that was read, and its publisher's own pages
    listed it and no document of rules that nobody has read}."""
    try:
        with open(path or CHECKS, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        return {}
    days: dict[str, str] = {}
    for e in (doc.get("publishers") or {}).values():
        for address, d in (e.get("documents") or {}).items():
            if d.get("confirmed"):
                days[address] = max(d["confirmed"], days.get(address, ""))
    return days


def load(path: str) -> dict:
    """The ruleset, each verified rule with the day its document was last `confirmed`, where it has been. The day is
    kept beside the record and not in it: the record says what somebody read and when."""
    with open(path) as fh:
        return confirm(yaml.safe_load(fh))


def confirm(spec: dict) -> dict:
    """The ruleset with those days written to its rules (load)."""
    days = confirmations()
    for where, prov in walk_provenance(spec) if days else ():
        day = days.get(prov.get("source_url") or "")
        if day and prov.get("status") == "VERIFIED" and not is_live_condition(prov, where):
            prov["confirmed"] = day
    return spec


def walk_provenance(node: Any, path: str = ""):
    """Yield (path, provenance_dict) for every provenance block in the tree."""
    if isinstance(node, dict):
        if "provenance" in node and isinstance(node["provenance"], dict):
            yield path, node["provenance"]
        for k, v in node.items():
            yield from walk_provenance(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk_provenance(v, f"{path}[{i}]")


def last_seen(prov: dict) -> date | None:
    """The day a fact's age counts from: when somebody read it, or when its document was last found unchanged on the
    publisher's page, whichever is later."""
    raw = prov.get("as_of")
    if not raw:
        return None
    days = [d if isinstance(d, date) else datetime.strptime(str(d), "%Y-%m-%d").date()
            for d in (raw, prov.get("confirmed")) if d]
    return max(days)


def read_on(prov: dict) -> str | None:
    """The day a fact was read, as a page shows it: with the later day on which its document was found unchanged."""
    day, again = prov.get("as_of"), prov.get("confirmed")
    return f"{day}, unchanged {again}" if day and again and str(again) > str(day) else day


def age_days(prov: dict) -> int | None:
    seen = last_seen(prov)
    return None if seen is None else (TODAY - seen).days


def is_stale(prov: dict) -> bool:
    a = age_days(prov)
    if a is None:
        return False
    return a > prov.get("ttl_days", DEFAULT_TTL)


# A provenance block that describes a LIVE CONDITION — today's drought stage,
# today's permit moratorium — rather than a RULE. The distinction is not
# cosmetic. Both go stale, but staleness means opposite things:
#
#   a stale RULE      -> we do not know this county's ordinance well enough
#                        to make any claim. SPEC_INCOMPLETE, correctly.
#   a stale CONDITION -> we know the rule; we have lost sight of the current
#                        reading. That is one gate going UNKNOWN, not the
#                        county's regulations becoming unknown.
#
# Conflating them cost 741 Hays leads: the Hays Trinity district put its
# drought page behind a bot challenge, the reading aged past its 30-day TTL,
# and every Hays lead came back BLOCKED with the reason "4 blocking issue(s)"
# — a buyer reading that would conclude Hays has no usable subdivision rules.
LIVE_CONDITION = "live_condition"


def is_live_condition(prov: dict, path: str = "") -> bool:
    """True for a reading of a current condition rather than a rule.

    Two ways to be one, and the first is structural: anything under a
    `live_feed` node IS a live reading by construction — that is what the node
    is for — so it needs no annotation and cannot drift out of one. Everything
    else says so explicitly with `kind: live_condition`, which is how a county
    gate whose whole subject is today's drought stage declares itself.
    """
    return prov.get("kind") == LIVE_CONDITION or ".live_feed." in path


def stale_live_conditions(county: dict) -> list[str]:
    """Paths whose LIVE reading has aged out. Not spec incompleteness — these
    starve the gate that reads them, and that gate says so per parcel."""
    return [f"{path} ({age_days(prov)}d)"
            for path, prov in walk_provenance(county)
            if is_live_condition(prov, path) and prov.get("status") == "VERIFIED"
            and is_stale(prov)]


def days_left(prov: dict) -> int | None:
    """Days until this fact passes its TTL; negative once it already has.

    The audit reported only facts that had ALREADY expired, which is the one
    moment the information is too late to act on -- a BLOCKING fact that lapses
    ends the lot count in its county the day it does. This is the same arithmetic
    read forward so it can be seen coming."""
    a = age_days(prov)
    if a is None:
        return None
    return prov.get("ttl_days", DEFAULT_TTL) - a


# ------------------------------------------------------------- validation ----

@dataclass
class Health:
    counties: int = 0
    facts: int = 0
    verified: int = 0
    unverified: int = 0
    in_flux: int = 0
    stale: list = field(default_factory=list)
    expiring: list = field(default_factory=list)
    blocking_open: list = field(default_factory=list)


def audit(spec: dict) -> Health:
    h = Health(counties=len(spec.get("counties", [])))
    for path, prov in walk_provenance(spec):
        h.facts += 1
        st = prov.get("status")
        if st == "VERIFIED":
            h.verified += 1
        elif st == "UNVERIFIED":
            h.unverified += 1
            if prov.get("severity") == "BLOCKING":
                h.blocking_open.append(path)
        elif st == "IN_FLUX":
            h.in_flux += 1
        if is_stale(prov):
            h.stale.append((path, age_days(prov), prov.get("ttl_days", DEFAULT_TTL)))
        dl = days_left(prov)
        if (dl is not None and 0 <= dl <= EXPIRY_WARN_DAYS
                and prov.get("severity") == "BLOCKING"):
            h.expiring.append((path, dl, prov.get("ttl_days", DEFAULT_TTL)))
    h.expiring.sort(key=lambda r: r[1])
    return h


def recompute_readiness(county: dict) -> tuple[bool, list[str]]:
    """Derive readiness from provenance rather than trusting the stored flag."""
    reasons = []
    for path, prov in walk_provenance(county):
        if prov.get("severity") != "BLOCKING":
            continue
        if prov.get("status") == "UNVERIFIED":
            # never verified is a spec gap whatever the fact describes
            reasons.append(f"UNVERIFIED::{path}")
        elif is_stale(prov):
            if is_live_condition(prov, path):
                continue      # -> stale_live_conditions(); starves ONE gate
            reasons.append(f"STALE::{path} ({age_days(prov)}d)")
    # An EMPTY spec is not a verified spec. recompute_readiness derives
    # readiness from the absence of blocking provenance, which is right for a
    # county that has been researched and wrong for one that has not: a county
    # with no rules has no blocking facts either, so it came back vacuously
    # READY. That mislabelled 229 statewide counties as carrying a verified
    # ordinance the moment the value screen started falling back to provisional
    # entries — and it would have suppressed the map's own "rules not verified"
    # caveat on every one of them.
    #
    # A county you cannot state a lot-size rule for is a county you cannot
    # underwrite a subdivision in, whatever its provenance tree looks like.
    if not (county.get("lot_size_rules") or []):
        reasons.append("NO_LOT_SIZE_RULES::county has no researched ordinance")

    # a null lot-size minimum is disqualifying regardless of provenance wording
    for i, rule in enumerate(county.get("lot_size_rules", []) or []):
        mla = (rule.get("min_lot_acres") or {})
        if mla.get("value") is None:
            reasons.append(f"NO_LOT_MINIMUM::lot_size_rules[{i}]")
    return (len(reasons) == 0), reasons


def lapsed(county: dict) -> dict | None:
    """The oldest reading behind a county whose rules are all on file and only too old to count lots by. None for a
    county that is ready, and for one with a rule that nobody ever verified."""
    ready, reasons = recompute_readiness(county)
    if ready or not all(r.startswith("STALE::") for r in reasons):
        return None
    return max((prov for path, prov in walk_provenance(county) if prov.get("severity") == "BLOCKING"
                and is_stale(prov) and not is_live_condition(prov, path)), key=lambda prov: age_days(prov) or 0)


# ------------------------------------------------------------------ gates ----

@dataclass
class Ownership:
    """
    Inputs for the acquisition sub-score. Every field is Optional on purpose:
    None means UNKNOWN, and unknown must reduce confidence rather than quietly
    score as a negative. This is the lesson from the unpolled-feed bug.

    Sources: county CAD (tenure, owner address, ag exemption), county clerk
    (deeds, deeds of trust, liens, probate, affidavits of heirship), tax
    assessor-collector (delinquency), MLS/IDX (listing history).
    """
    # The name as the CAD writes it. Not scored — it feeds the PUBLIC_OWNER
    # gate, which is a question about whether the parcel can be bought at all,
    # not about how attractive it is.
    owner_name: str | None = None
    # The same two facts as flags, for a reader that may not carry the name:
    # the portal index keeps no owner names (license), so it carries what the
    # gates need from one — does PUBLIC_OWNER match it, and is there a name at
    # all. None defers to owner_name. strategyscore.flags() derives both.
    owner_public: bool | None = None
    owner_on_record: bool | None = None
    tenure_years: float | None = None
    owner_occupied: bool | None = None
    owner_out_of_state: bool | None = None
    owner_is_entity: bool | None = None
    tax_delinquent_years: int | None = None
    lien_count: int | None = None
    probate_filed: bool | None = None
    heir_property_fractional: bool | None = None
    fractional_owner_count: int | None = None
    ag_exempt: bool | None = None
    rollback_years_exposure: int | None = None
    listed_last_24mo: bool | None = None
    listing_expired_unsold: bool | None = None
    deceased_owner_of_record: bool | None = None


@dataclass
class Parcel:
    county: str
    gross_acres: float
    water_strategy: str = "individual_well"     # individual_well | public_water_ccn | centralized_groundwater
    sewer_strategy: str = "ossf_septic"
    # None = not looked up: Travis's floor is then not asserted, as before, and a groundwater district's rule for
    # Trinity wells stays in force (binding_lot_rule), since a lot count may be too low but not too high.
    over_trinity_or_edwards: bool | None = None
    over_edwards_recharge: bool = False
    # TCEQ Priority Groundwater Management Area. A COUNTY-level pgma_status
    # exists in the spec, but a PGMA is sub-county geography — Wimberley is
    # inside the Hill Country PGMA and Georgetown is not — so the honest home
    # for it is the parcel, resolved from the boundary layer. Defaults False:
    # absent geography asserts nothing, it does not assert "no stress".
    in_pgma: bool = False
    sfha_fraction: float = 0.0
    # Share of the parcel in a REGULATORY FLOODWAY (floodzones_bulk). None is
    # "not measured" and passes the gate; the vet starves the gate instead.
    # Not 0.0 by default like sfha_fraction: a floodway is a building ban
    # (44 CFR 60.3(d)), and silence must not read as "none".
    floodway_fraction: float | None = None
    # Mean slope of the ground inside the parcel, per cent. Since model dsl-2
    # this is the zonal 3DEP mean over the polygon (zonal_slope_bulk); the old
    # relief / sqrt(area) grade is no longer read. None = not measured.
    avg_slope_pct: float | None = None
    slope_over15_share: float | None = None   # share of the parcel's cells steeper than 15%
    slope_method: str | None = None           # how avg_slope_pct was measured, said on every reading
    # False when FEMA has not mapped the parcel: sfha_fraction is then 0.0 by
    # default but is NOT a measurement of no floodplain.
    flood_measured: bool = True
    # PUC CCN evidence, beyond the strategy it implies: the certificate holder
    # and the share of the parcel's polygon inside its service area (None when
    # only the centroid was tested).
    water_ccn_name: str | None = None
    water_ccn_share: float | None = None
    sewer_ccn_name: str | None = None
    # SSURGO septic absorption rating of the map unit at the parcel's centroid
    # (soil_bulk): "Very limited" | "Somewhat limited" | "Not limited". None = not read.
    septic_suitability: str | None = None
    water_frontage_ft: float | None = None  # shoreline frontage on a lake/river; premium driver
    # None means NOT MEASURED, and the distinction is the whole point:
    # frontage_bulk leaves zero frontage ABSENT because it cannot tell a
    # landlocked tract from a street TxDOT does not carry. A 0.0 default made
    # the engine read that silence as a measurement of zero.
    road_frontage_ft: float | None = None
    recorded_access_easement: bool = False
    # Texas splits the surface estate from the mineral estate, and the mineral
    # estate is DOMINANT — a lessee may use as much of the surface as reasonably
    # necessary to produce. An active lease is therefore a real surface-disturbance
    # risk (pads, roads, pipelines) that a buyer cannot refuse. None = unknown.
    mineral_lease_active: bool | None = None
    # Groundwater EVIDENCE, from drillers' reports (TWDB/TDLR SDR).
    # existing_well is asymmetric on purpose: True means a supply well is on
    # record here, None means unknown. It is never set False, because the
    # report database starts in Feb 2001 — an older well simply isn't in it, so
    # absence is not proof of absence.
    existing_well: bool | None = None
    area_supply_well_count: int | None = None      # nearby wells drilled FOR WATER
    area_well_median_depth_ft: float | None = None  # how deep you must drill here
    gcd: str | None = None
    # Every district boundary at the parcel, from TCEQ's layer: parcel.gcd keeps one, the Chapter 36 district
    # where an authority such as the EAA overlaps it. None = unknown; [] = outside every district.
    gcds: list[str] | None = None
    # Inside LCRA's Water Quality Zone along the Highland Lakes, LCRA and not
    # the county permits septic systems. None = unknown; the overlay connector
    # fills it from LCRA's own polygon, and no gate reads it. LCRA's watershed
    # ordinance holds in another, larger place: platform/etl/lcra.py.
    within_lcra_water_quality_zone: bool | None = None
    # OSSF jurisdiction band around a reservoir where a river authority or
    # water district, not the county, permits the septic system — TRWD's
    # 2,000 ft around Richland-Chambers, Cedar Creek, Eagle Mountain and
    # Bridgeport, SRA's around Lake Fork, and so on. The value is the band id
    # from data/overlays/lake_bands.geojson (BAND), set by the overlay
    # connector from the parcel centroid. None = not in any band, or not
    # measured; a lot rule qualified with `lake_band:` matches only the id.
    lake_band: str | None = None
    # Where the tract lies, for the lot rules written for a part of their county (rule_holds): what the maps say of its
    # point, by places_at; an empty set where they were read and it lies in none of them. None = not looked up, and the
    # flags above speak alone.
    places: frozenset[str] | None = None
    # Appraisal-district LAND value (not total, not improvements), in dollars.
    # The land basis the financial sub-score underwrites against: a real number
    # per parcel beats one assumed county-wide rate for everybody.
    #
    # Read it as an ASSESSMENT, not a transaction. Texas is non-disclosure, so
    # this is the appraiser's opinion, and where a parcel carries an ag or
    # timber valuation the figure is productivity value and can sit an order of
    # magnitude under market. Check the source's valuation type before trusting
    # it: Burnet's Regrid `parvaltype` is FULL MARKET, only 2% of its 10+ acre
    # parcels come in under $2,000/acre, and the median is $18,472/acre — well
    # above the $7,911 flat rate this used to assume, so using it makes deals
    # look worse rather than better. Somewhere with real ag valuation would go
    # the other way, and that is the direction that loses money.
    land_value: float | None = None
    ownership: "Ownership" = field(default_factory=lambda: Ownership())
    location: object | None = None   # landlocation.LocationInputs


def attenuate(conf: float, factor: float) -> float:
    """Compose an INDEPENDENT unknown into a sub-score's confidence.

    Use this instead of `conf = min(conf, factor)`. A floor makes every unknown
    after the first one free: a parcel missing both slope and mineral status
    scored exactly as confidently as one missing slope alone, so adding a new
    input to the model changed nothing. Independent unknowns compound, so they
    multiply — two 0.8-confidence gaps leave 0.64, not 0.8.

    Only for unknowns that are genuinely independent. A penalty whose size
    already scales with the thing being measured is not one of these — keep
    using min() there so it doesn't get counted twice."""
    return conf * factor


@dataclass
class GateResult:
    gate_id: str
    passed: bool
    reason: str = ""
    curable: bool | None = None
    # The gate could not run: its input was missing or had aged out. `passed`
    # stays False so any caller that has never heard of this flag still fails
    # closed; a three-valued caller reads it and reports UNKNOWN instead of
    # asserting a block it cannot support.
    starved: bool = False


def state_floor(parcel: Parcel) -> float:
    """The floor STATE law puts under every lot. Counties may only go stricter.

    Two rules, not one. 30 TAC 285.4(a)(1) sets half an acre on a public water
    supply and one acre on a well, and that is what this returned.

    30 TAC 285.40(c)(1) is the other one: "Each lot or tract of land on the
    recharge zone on which OSSFs are to be located shall have an area of at
    least one acre (43,560 square feet) per single family dwelling." It has no
    water-source qualifier, so on the Edwards recharge zone the public-supply
    half-acre does not exist — the floor is an acre either way.

    This file has recorded that rule as prose since the beginning
    (county_rules.yaml, edwards_recharge_zone_note) and the spec's own
    engine_directive says min_lot_acres = MAX(state_floor_285_4, county_rule,
    gcd_rule, city_etj_rule). The prose was right and the function was not: it
    returned 0.5 for a public-water parcel over the recharge zone, which
    doubles the lot count on exactly the ground the state is most careful
    about.

    It matters most where there is nothing else to catch it. Where a county
    rule exists and is an acre or more, binding_lot_rule's max already covered
    this. Where the county is provisional — 234 of them — the state floor IS
    the reported ceiling, and that ceiling was twice the legal one for every
    public-water parcel over the recharge zone.

    285.40(a) scopes itself: these provisions "are not intended to be applied
    to any other areas in the State of Texas". So the bump is gated on the
    recharge-zone flag the overlay connector sets, and a parcel with no overlay
    measurement (the default, False) keeps the old arithmetic exactly.
    """
    if parcel.sewer_strategy != "ossf_septic":
        return 0.0
    base = 0.5 if parcel.water_strategy == "public_water_ccn" else 1.0
    if parcel.over_edwards_recharge:
        base = max(base, 1.0)                       # 30 TAC 285.40(c)(1)
    return base


def county_floor(county: dict, parcel: Parcel) -> tuple[float | None, str]:
    """Highest applicable county minimum, or None if unknown."""
    best, src, _ = county_floor_detail(county, parcel)
    return best, src


def county_floor_detail(county: dict, parcel: Parcel) -> tuple[float | None, str, float | None]:
    """(yield floor, source, smallest individual lot the binding rule permits).

    The two numbers differ wherever a density divisor or an averaging rule
    governs: Kendall well+OSSF yields 1 lot per 10 acres but will approve a
    3-acre lot; Medina's 3-acre average admits individual lots down to 80% of
    it. Yield math must use the first; smallest-carve feasibility the second.
    Conflating them mispriced tracts in both directions.

    A thin view over binding_lot_rule, kept at three elements because several
    callers unpack it positionally. Anything needing more of the rule should
    call binding_lot_rule directly rather than growing this tuple again.
    """
    node, src = binding_lot_rule(county, parcel)
    if node is None:
        return None, "", None
    return node["value"], src, _stated_min_lot(node)


def _stated_min_lot(mla: dict) -> float | None:
    """The smallest INDIVIDUAL lot the binding rule permits.

    For a density-encoded rule (Kendall's 10-acres-per-lot, Gillespie's
    divide-by-8) that is the stated minimum, which is smaller than the yield
    divisor; for an average-based rule (Medina) it is a fraction of the average
    (no more than 20% of lots may sit below it, and none below the fraction).
    Falls back to the divisor itself when neither is recorded.
    """
    frac = mla.get("absolute_floor_fraction")
    return mla.get("stated_min_lot_size") or (
        round(mla["value"] * frac, 2) if frac else mla["value"])


# The marks of a lot rule that is written for a part of its county. Three layers of data/overlays draw the parts:
# edwards_zones, pgma and lake_bands (places_at).
PLACE_MARKS = ("edwards_zone", "zone", "pgma", "lake_band")
_BANDS = {"TRWD_RICHLAND_CHAMBERS": "Richland-Chambers Reservoir", "TRWD_CEDAR_CREEK": "Cedar Creek Reservoir",
          "TRWD_EAGLE_MOUNTAIN": "Eagle Mountain Lake"}


def asks_where(county: dict) -> bool:
    """Do any of the county's lot rules hold in a part of it only? Six counties' do: for the others no map is read."""
    return any(r.get(k) is not None for r in county.get("lot_size_rules") or [] for k in PLACE_MARKS)


def places_at(hits) -> frozenset[str]:
    """The parts of a county that a point lies in, by the names its lot rules use. `hits(layer)` gives the properties of
    each drawing of that layer over the point (landoverlay.Overlays.hits). TCEQ's contributing zone within the
    transition zone is taken for a contributing zone; the transition zone itself is neither of the two."""
    out = {str(h["BAND"]) for h in hits("lake_bands") if h.get("BAND")}
    for h in hits("edwards_zones"):
        kind = str(h.get("TYPE") or "")
        if "Recharge" in kind:
            out.add("edwards_recharge")
        elif "Contributing" in kind:
            out.add("edwards_contributing")
    if hits("pgma"):
        out.add("pgma")
    return frozenset(out)


def places_for(county: dict, lat: float | None, lon: float | None, hits) -> frozenset[str] | None:
    """places_at a tract's point, `hits(lat, lon, layer)` answering as landoverlay.Overlays.hits does. None where
    nothing is to be looked up: no layers (hits None), a tract without a point, or a county whose rules all hold
    everywhere."""
    if hits is None or lat is None or lon is None or not asks_where(county):
        return None
    return places_at(lambda layer: hits(lat, lon, layer))


def rule_holds(rule: dict, parcel: Parcel) -> bool:
    """Does one of the county's lot rules hold at this tract? One without a mark holds in the whole county.

      edwards_zone: true | false   in TCEQ's recharge or contributing zone, or in neither (Medina's two tables)
      zone: edwards_recharge | edwards_contributing | other   (Hays' Table 10-1 prices the two zones apart)
      pgma: true                   in a priority groundwater management area (note 8 of the same table)
      lake_band: ID                in a reservoir's band, where an authority and not the county permits the septic
                                   system (TRWD's two acres on a well within 2,000 feet of Richland-Chambers). The
                                   county still approves the plat, so its unmarked rows hold there too and the
                                   stricter of them wins.

    Where the maps were read at the tract (parcel.places) they decide. Where they were not, the older flags do: a tract
    not known to lie on the recharge zone then matches Hays' contributing row and its "other" row alike, and the
    stricter wins. Until 2026-12-29 the maps were read by the vetting pass and the value screen alone, so the portal
    counted a tract in Navarro's band at one acre a lot, and one in Medina's contributing zone at three, not five."""
    here = parcel.places
    recharge = bool(parcel.over_edwards_recharge) if here is None else "edwards_recharge" in here
    contributing = here is not None and "edwards_contributing" in here
    ez = rule.get("edwards_zone")
    if ez is not None and bool(ez) != (recharge or contributing):
        return False
    zone = rule.get("zone")
    if zone is not None and (recharge or here is not None):
        if zone != ("edwards_recharge" if recharge else "edwards_contributing" if contributing else "other"):
            return False
    elif zone == "edwards_recharge":
        return False
    if rule.get("pgma") and not (parcel.in_pgma if here is None else "pgma" in here):
        return False
    band = rule.get("lake_band")
    return band is None or (band == parcel.lake_band if here is None else band in here)


def rule_place(rule: dict) -> str | None:
    """Where a rule that is written for a part of its county holds, in words; None for one that holds everywhere."""
    ez, zone, band = rule.get("edwards_zone"), rule.get("zone"), rule.get("lake_band")
    neither = "outside the Edwards Aquifer's recharge and contributing zones"
    words = []
    if ez is not None:
        words.append("over the Edwards Aquifer's recharge or contributing zone" if ez else neither)
    if zone is not None:
        words.append({"edwards_recharge": "over the Edwards Aquifer's recharge zone",
                      "edwards_contributing": "over the Edwards Aquifer's contributing zone"}.get(zone, neither))
    if rule.get("pgma"):
        words.append("in the Priority Groundwater Management Area")
    if band is not None:
        words.append(f"within 2,000 feet of {_BANDS.get(band, band)}")
    return " and ".join(words) or None


def lot_rules_at(county: dict, parcel: Parcel) -> list[dict]:
    """The rules a NEW lot is held to: the county's own, then its groundwater districts' minimum tracts for a lot's well
    (gcd_lot_rules) that reach this parcel: by the districts at the parcel where they are known, else county-wide
    (_reaches), and one for wells into the Trinity (`aquifer: trinity`) wherever the parcel is not known to lie off it.
    A district's row binds a lot platted since its `platted_since`: whether a small tract conforms as it stands is
    asked of the county's own rows alone (value_screen.py).

    The spec's directive has always been MAX(state floor, county rule, district rule, city rule), and the district's
    part had no place in the file: it counted only where a county's own well row happened to hold the district's figure
    (Bell, Hill, Parker, Kerr). Burnet, Bosque, Coryell, Brazos and Robertson did not, so 40 acres on wells were told as
    40 lots where the district lets a well be drilled on 20 or 8 of them."""
    return [*(r for r in county.get("lot_size_rules") or [] if rule_holds(r, parcel)),
            *(r for r in county.get("gcd_lot_rules") or []
              if _reaches(r.get("district") or "", parcel)
              and not (r.get("aquifer") == "trinity" and parcel.over_trinity_or_edwards is False))]


def well_minimums(county: dict, parcel: Parcel | None = None) -> list[dict]:
    """The groundwater districts' minimum tracts for a new lot's well, largest first, as rows a page can tell: those
    that reach the parcel (lot_rules_at), or all of the county's record where no parcel is given. `said` is the row in
    words. `undrawn`, part of it, is where the district asks for more than this and no layer here draws the place: the
    count cannot know it, so whoever reads the count is told."""
    rows = [r for r in (county.get("gcd_lot_rules") or [] if parcel is None else lot_rules_at(county, parcel))
            if r.get("district")]
    out = []
    for r in rows:
        m = r.get("min_lot_acres") or {}
        if m.get("value") is None:
            continue
        pv, acres, since = m.get("provenance") or {}, float(m["value"]), r.get("platted_since")
        undrawn = " ".join(str(r.get("undrawn") or "").split()) or None
        out.append({"district": r["district"], "acres": acres, "aquifer": r.get("aquifer"), "since": since,
                    "undrawn": undrawn,
                    "status": pv.get("status"), "as_of": read_on(pv), "source": pv.get("source_url"),
                    "said": (f"{acres:g} acre{'' if acres == 1 else 's'} for a well"
                             + (f" into the {str(r['aquifer']).capitalize()} Aquifer" if r.get("aquifer") else "")
                             + (f" on a lot platted since {since}" if since else " on a new lot")
                             + f" ({r['district']})" + (f"; {undrawn}" if undrawn else ""))})
    return sorted(out, key=lambda w: -w["acres"])


def binding_lot_rule(county: dict, parcel: Parcel, *, small_plat: bool = False) -> tuple[dict | None, str]:
    """(the winning min_lot_acres node, a human source label). `small_plat`: the rule of a plat of so few lots that a
    row marked `spares_plats_up_to` leaves it alone.

    One place decides WHICH rule governs a parcel. It used to be inlined in
    county_floor_detail, and every caller that needed one more field off the
    winning rule either grew the return tuple or re-ran the matching by hand —
    the second being how two copies of a selection rule drift apart.
    """
    best_node, best, src = None, None, ""
    for rule in lot_rules_at(county, parcel):
        ws = rule.get("water_source")
        if ws not in ("any", parcel.water_strategy):
            continue
        # Optional sewer qualifier. Absent means the rule applies to any sewer
        # strategy; present, it must match.
        ss = rule.get("sewer_source")
        if ss not in (None, "any", parcel.sewer_strategy):
            continue
        if small_plat and rule.get("spares_plats_up_to"):
            continue
        mla = rule.get("min_lot_acres") or {}
        val = mla.get("value")
        if val is None:
            continue
        if best is None or val > best:
            zone, ez = "", rule.get("edwards_zone")
            if ez is not None:
                zone = " Edwards zone" if ez else " outside Edwards"
            for mark in (rule.get("zone"), "pgma" if rule.get("pgma") else None, rule.get("lake_band")):
                zone += f" [{mark}]" if mark else ""
            # A COPY, carrying the one field that lives on the RULE rather than
            # on min_lot_acres. `measured_on` says whether the county's acre is
            # gross or net of roads and easements, and every caller here gets
            # the min_lot_acres node, so without this the field is unreachable
            # from the winning rule — which is why it read "gross" for Parker
            # and Collin, both of which say otherwise.
            #
            # Copied rather than mutated: the spec dict is loaded once and
            # shared, and writing into it would make the answer depend on which
            # county was scored first.
            best, src = val, f"{rule.get('district') or county['name']} {ws}{zone}"
            best_node = dict(mla)
            best_node["_measured_on"] = rule.get("measured_on") or "gross"
            best_node["_district"] = rule.get("district")      # whose rule it is, where it is not the county's
            best_node["_place"] = rule_place(rule)             # the part of the county it holds in, in words
            best_node["_spares"] = rule.get("spares_plats_up_to")
    return best_node, src


def _same_district(spec_name: str, parcel_gcd: str) -> bool:
    """Do these two spellings name the same district?

    The spec writes "Hays Trinity Groundwater Conservation District"; the TWDB
    overlay publishes "HAYS TRINITY GROUNDWATER CONSERVATION DISTRICT"; a hand-
    keyed value may be just "HTGCD". Compare on normalized text and accept an
    initialism of the full name, so all three agree. "&" reads as "and": the
    overlay writes "NECHES & TRINITY VALLEYS", Henderson's record "Neches and
    Trinity Valleys". Any other mark between letters separates words: TCEQ's
    layer writes "TRINITY-GLEN ROSE", the district and Bexar's record "Trinity
    Glen Rose", and until 2026-11-15 the hyphen was dropped, joining two words
    into one the record does not have. "NONE" (the overlay's explicit
    outside-every-district answer) matches nothing, by design.
    """
    def norm(x: str) -> str:
        return " ".join("".join(c if c.isalnum() or c.isspace() else " "
                                for c in x.upper().replace("&", " AND ")).split())
    a, b = norm(spec_name), norm(parcel_gcd)
    if not a or not b or b == "NONE":
        return bool(a) and a == b   # only literal "NONE" == "NONE" survives
    if a == b or a in b or b in a:
        return True
    initials = "".join(w[0] for w in a.split())
    return b.replace(" ", "") == initials


def _reaches(dname: str, parcel: Parcel) -> bool:
    """Does a district the county record names reach this parcel? By every district at the parcel (parcel.gcds)
    where that is known; else by the one parcel.gcd names, which misses an authority overlapping it; else yes,
    county-wide, because unknown fails closed."""
    if not dname:
        return True
    if parcel.gcds is not None:
        return any(_same_district(dname, x) for x in parcel.gcds)
    return parcel.gcd is None or _same_district(dname, parcel.gcd)


def run_gates(spec: dict, county: dict, parcel: Parcel) -> list[GateResult]:
    out: list[GateResult] = []

    # --- universal: spec completeness -------------------------------------
    # A county the caller has DELIBERATELY degraded to statutory floors is not
    # an incomplete spec, it is a known-unresearched one being scored honestly
    # and flagged provisional. Firing here would gate out every parcel in it —
    # so a half-written spec would yield nothing while a county with no spec at
    # all yields results, which is the inversion score_to_db.county_for exists
    # to prevent. Readiness itself stays strict; only this gate defers.
    ready, why = recompute_readiness(county)
    if county.get("_provisional"):
        out.append(GateResult("SPEC_INCOMPLETE", True,
                              "statutory floors only — county rules unresearched",
                              curable=True))
    else:
        out.append(GateResult("SPEC_INCOMPLETE", ready,
                              "" if ready else f"{len(why)} blocking issue(s)",
                              curable=True))

    # --- universal: GCD permit moratorium ---------------------------------
    # District-scoped when the parcel's district is actually known. A county
    # can sit under several districts (Hays: HTGCD west, BSEACD northeast, EAA
    # south), and a moratorium belongs to ONE of them — blocking an eastern
    # Hays parcel for HTGCD's emergency was the county-level approximation,
    # tolerable only while no per-parcel answer existed. The overlay connector
    # now supplies parcel.gcd from the district polygons; when it disagrees
    # with the moratorium district, the gate does not fire. When parcel.gcd is
    # None (no overlay built, no coordinates) the old county-wide behavior
    # stands, because unknown must fail closed, not open.
    moratorium = False
    groundwater = parcel.water_strategy in ("individual_well", "centralized_groundwater")
    for gcd in county.get("groundwater_districts", []) or []:
        feed = gcd.get("live_feed") or {}
        npm_node = feed.get("new_permit_moratorium") or {}
        npm = npm_node.get("value")
        # `district_name` is not universally present — some entries are
        # coverage notes — and this is now evaluated for every district, not
        # only the ones already known to declare a moratorium.
        dname = gcd.get("district_name") or ""
        reaches = _reaches(dname, parcel)
        # A reading past its TTL is not a reading. Answering "not issuing
        # permits" from a page last seen 36 days ago states as fact something
        # nobody has checked in over a month; answering "issuing permits" from
        # the same silence is worse. The gate says it does not know, and the
        # parcel carries that as an unknown rather than a verdict.
        if groundwater and reaches and is_stale(npm_node.get("provenance") or {}):
            moratorium = True
            # Carry the LAST KNOWN reading into the reason. "Unknown" alone is
            # a downgrade from the block it replaces: a district that was
            # refusing permits five weeks ago is not the same unknown as one
            # that was issuing them, and the buyer is entitled to that
            # difference while the source is unreachable.
            was = ("was refusing new permits" if npm
                   else "was issuing permits" if npm is False
                   else "never read")
            out.append(GateResult(
                "GCD_PERMIT_MORATORIUM", False,
                f"{dname or 'groundwater district'} permit status not confirmed "
                f"for {age_days(npm_node['provenance'])}d ({was} when last seen)",
                curable=True, starved=True))
            continue
        if npm and groundwater:
            if not reaches:
                out.append(GateResult(
                    "GCD_PERMIT_MORATORIUM", True,
                    f"{gcd['district_name']} moratorium does not reach this parcel "
                    f"(overlay places it in: {', '.join(parcel.gcds or []) or parcel.gcd or 'no district'})",
                    curable=True))
                continue
            moratorium = True
            out.append(GateResult("GCD_PERMIT_MORATORIUM", False,
                                  f"{gcd['district_name']} not issuing permits", curable=True))
    if not moratorium:
        out.append(GateResult("GCD_PERMIT_MORATORIUM", True))

    # --- universal: legal access ------------------------------------------
    access_ok = (parcel.road_frontage_ft or 0) > 0 or parcel.recorded_access_easement
    out.append(GateResult("NO_LEGAL_ACCESS", access_ok,
                          "" if access_ok else "landlocked", curable=True))

    # --- universal: floodplain dominance ----------------------------------
    fp_ok = parcel.sfha_fraction <= 0.60
    out.append(GateResult("FLOODPLAIN_DOMINANT", fp_ok,
                          "" if fp_ok else f"{parcel.sfha_fraction:.0%} in SFHA", curable=False))

    # --- universal: regulatory floodway ----------------------------------
    # 44 CFR 60.3(d): no fill and no structure in the floodway, so a tract
    # mostly inside one cannot be platted into lots at all. Not curable.
    fw = parcel.floodway_fraction
    fw_ok = fw is None or fw <= 0.50
    out.append(GateResult("FLOODWAY_DOMINANT", fw_ok,
                          "" if fw_ok else f"{fw:.0%} in a regulatory floodway — no fill, no structure",
                          curable=False))

    # --- universal: publicly owned, therefore not for sale ------------------
    # A high score on a parcel owned by the U.S. Fish & Wildlife Service or the
    # City of Marble Falls is not a lead, it is a defect -- six of them were
    # sitting in the Burnet top 400 at ranks near the top. Not curable: a park
    # does not become buyable because the numbers work.
    #
    # Asymmetric on purpose. A name that matches gates the parcel out; a name we
    # do not have does NOT, because "no owner recorded" is a data gap and
    # gating on it would silently delete parcels for a missing field.
    owner = parcel.ownership.owner_name
    pub = (parcel.ownership.owner_public if parcel.ownership.owner_public is not None
           else bool(owner) and bool(PUBLIC_OWNER.search(str(owner))))
    out.append(GateResult("PUBLICLY_OWNED", not pub,
                          "" if not pub else f"public owner: {owner or 'per the roll (name not indexed)'}", curable=False))

    # --- universal: the record is a stub --------------------------------------
    # A parcel row carrying neither an owner of record nor an assessed land value
    # is not a parcel we know little about -- it is a row with nothing in it. In
    # Burnet these are 1,018 records with 0.0% land-value coverage against 100.0%
    # for every other row, so they are a distinct population, not a tail.
    #
    # Scoring them is where two separate optimistic defaults compound: acquisition
    # cannot compute, and financial falls back to a density heuristic that starts
    # at 60 while measured parcels average 42. The result was that records with no
    # data outscored records with data by 1.8 points and took 33% of the top 400
    # while being 1.8% of the county.
    #
    # Refuse rather than guess. Curable, because this is a data gap: a better
    # county export makes these parcels scorable, and nothing about the land has
    # changed.
    has_data = bool(owner) or bool(parcel.ownership.owner_on_record) or bool(parcel.land_value)
    out.append(GateResult("NO_ATTRIBUTE_DATA", has_data,
                          "" if has_data else "no owner and no land value on record",
                          curable=True))

    # --- county: Travis aquifer lot floor ---------------------------------
    # Travis County Code 482.216(b): five acres a lot on wells of their own, three on a system that pumps groundwater.
    # It says nothing of water brought in, and until 2026-12-29 a tract on public water was refused under three acres.
    need = {"individual_well": 5.0, "centralized_groundwater": 3.0}.get(parcel.water_strategy)
    if county["name"] == "Travis" and parcel.over_trinity_or_edwards and need:
        ok = parcel.gross_acres >= need
        out.append(GateResult("TRAVIS_AQUIFER_LOT_FLOOR", ok,
                              "" if ok else f"needs >= {need} ac/lot", curable=True))

    # --- county: Comal WPAP + maintained access ---------------------------
    if county["name"] == "Comal":
        if parcel.over_edwards_recharge:
            out.append(GateResult("COMAL_WPAP_REQUIRED", True,
                                  "WPAP application required; final plat contingent on approval",
                                  curable=True))
        # Maintained-road access is satisfied by frontage OR a recorded easement
        # — the same definition of legal access the universal gate uses. A deep
        # connector that confirms neither (frontage 0, no easement) still blocks.
        comal_access = (parcel.road_frontage_ft or 0) > 0 or parcel.recorded_access_easement
        out.append(GateResult("COMAL_ACCESS_FROM_MAINTAINED_ROAD",
                              comal_access,
                              "" if comal_access else "no maintained road access",
                              curable=True))
    return out


def rows_here(county: dict, parcel: Parcel) -> list[str]:
    """The lot rules that hold at this tract, by their place in the record ("lot_size_rules[2]", "gcd_lot_rules[0]"): a
    page that lists the rules of a tract leaves out those written for another part of the county."""
    here = lot_rules_at(county, parcel)
    return [f"{key}[{i}]" for key in ("lot_size_rules", "gcd_lot_rules") for i, r in enumerate(county.get(key) or [])
            if any(r is x for x in here)]


def _small_plat(county: dict, parcel: Parcel, node: dict | None, usable: float, sf: float) -> dict | None:
    """What a plat of so few lots that the binding rule leaves it alone may hold: {most, acres, smallest, lots}, or None
    where the rule spares none. Hays asks six acres for each well in the management area, but not of a plat of five lots
    or fewer averaging two acres or more, which need not show its water. A tract can be cut either way, so the count is
    the larger of the two."""
    most = (node or {}).get("_spares")
    if not most:
        return None
    small, _ = binding_lot_rule(county, parcel, small_plat=True)
    acres = max((small or {}).get("value") or 0.0, sf)
    if not acres:
        return None
    return {"most": most, "acres": acres, "smallest": max(_stated_min_lot(small) or 0.0, sf) if small else sf,
            "lots": min(most, math.floor(usable / acres))}


def most_lots(yb: dict, lot_acres: float) -> int | None:
    """The most lots of this size that the rule behind a yield_bound lets one plat of the tract have, or None where only
    their area sets how many. That is so of every size from the floor up. A smaller lot is either one that a cap on the
    number of lots allows for (Kendall's three acres, one lot to every ten), or goes into a plat so small that the floor
    spares it (Hays, five lots)."""
    floor, small = yb.get("county_floor_ac"), yb.get("small_plat")
    if floor is None or lot_acres >= floor:
        return None
    return small["lots"] if small else yb.get("underwritable_lots")


def yield_bound(spec: dict, county: dict, parcel: Parcel) -> dict:
    """
    Returns a BOUND, not a point estimate.
      ceiling      = using state floor only (most optimistic; triage use only)
      underwritable = using the county rule (None if county rule unknown)
    """
    sf = state_floor(parcel)
    node, src = binding_lot_rule(county, parcel)
    cf = node["value"] if node else None
    # MAX(state, county) — the spec has said so from the beginning
    # ("min_lot_acres = MAX(state_floor_285_4, county_rule, gcd_rule,
    # city_etj_rule)") and the code took the county figure on its own. (The
    # district's part comes in by binding_lot_rule, from gcd_lot_rules.) A county
    # cannot go below state law, so this is a no-op almost everywhere; the
    # exception is the Edwards recharge zone, where 285.40(c)(1) requires an
    # acre with no water qualifier and several counties' public-water rule
    # reads 0.5. There the county number is not a lower floor, it is an
    # inapplicable one.
    district, place = (node or {}).get("_district"), (node or {}).get("_place")
    if cf is not None and sf and sf > cf:
        cf, src, district, place = sf, f"30 TAC state floor ({sf} ac) over {src} ({cf} ac)", None, None
    min_lot = _stated_min_lot(node) if node else None
    if min_lot is not None and sf and sf > min_lot:
        min_lot = sf
    # Lots sit on BUILDABLE ground. Dividing gross acreage by the county floor
    # counts lots on land inside a floodplain, which no county will plat: a
    # 218-acre Burnet lead at 47% SFHA was advertising 217 lots where 115 fit.
    # sfha_fraction defaults to 0.0, so a caller that supplies no flood
    # measurement gets exactly the old arithmetic.
    usable = parcel.gross_acres * (1.0 - min(max(parcel.sfha_fraction, 0.0), 1.0))
    ceiling = math.floor(usable / sf) if sf else None
    underwritable = math.floor(usable / cf) if cf else None
    basis_note = None
    # SPLIT BASIS. Netting the floodplain out of the DIVISOR is a proxy for the
    # physical fact that lots cannot sit in one. Where a county writes the two
    # numbers on two different bases, the proxy double-counts. Blanco's Table
    # 300.240 does exactly that: the lot-size column reads "(outside of Flood
    # Plain)" while the density column reads "Ratio of Total Acres to number of
    # lots". The county's arithmetic is then
    #     lots = min( total acres / divisor ,  non-floodplain acres / min lot )
    # and floor(usable / divisor) is below BOTH — conservative, but not either
    # rule. 60 ac at 50% flood: the county permits 6 lots, this returned 5.
    #
    # Applied ONLY where the rule declares the split. `measured_on` says of one
    # rule in five that its acre is a net one, and moves no lot count: switching
    # all of them on at once to fix one county is the mistake the reverted
    # overlay-qualifier change already made. Every rule without this field keeps
    # today's arithmetic exactly.
    if (node and cf and min_lot
            and node.get("stated_min_lot_measured_on") == "net_of_floodplain"):
        legal = math.floor(parcel.gross_acres / cf)     # the ordinance's cap
        physical = math.floor(usable / min_lot)         # what fits off the flood
        underwritable = min(legal, physical)
        basis_note = (f"density cap on total acres ({legal}) vs {min_lot} ac/lot "
                      f"outside the floodplain ({physical})")
    small = _small_plat(county, parcel, node, usable, sf)
    if small and underwritable is not None and min_lot is not None:
        underwritable, min_lot = max(underwritable, small["lots"]), min(min_lot, small["smallest"])
    # THE WATER STRATEGY IS AN ASSUMPTION, NOT A MEASUREMENT, and it moves the
    # answer by 2x. Every bulk-scored parcel in Texas is built with
    # individual_well because nothing in the parcel data says which lots are on
    # a public supply — a conservative default, since a well needs 1.0 ac under
    # 30 TAC 285.4 and a public supply 0.5.
    #
    # Conservative is not the same as stated. Hidalgo sits almost entirely on
    # municipal and irrigation-district water; its verified public-water rule
    # never fired for a single one of its 3,478 leads, and the yield those leads
    # carried was the well figure with nothing saying so. So where the county
    # ALSO has a rule for the other strategy, report what it would give. This is
    # a bound over an unmeasured input, which is what this function is for.
    alt_ws = ("public_water_ccn" if parcel.water_strategy == "individual_well"
              else "individual_well")
    alt_lots = alt_ac = alt_src = None
    try:
        alt_parcel = replace(parcel, water_strategy=alt_ws)
        alt_node, _alt_src = binding_lot_rule(county, alt_parcel)
        if alt_node and alt_node.get("value"):
            # Same MAX as above, and this is where it actually bites today:
            # every bulk parcel is scored as individual_well, so the ALTERNATIVE
            # is the public supply — and on the Edwards recharge zone a county's
            # 0.5 ac public-water rule would have this row promising twice the
            # lots state law permits, on the ground the state guards hardest.
            alt_ac = max(alt_node["value"], state_floor(alt_parcel))
            alt_small = _small_plat(county, alt_parcel, alt_node, usable, state_floor(alt_parcel))
            alt_lots = max(math.floor(usable / alt_ac), alt_small["lots"] if alt_small else 0)
            # Where the ALTERNATIVE row rests on the bare state floor rather
            # than a county instrument, say so. Mason is the case: its well row
            # is the county's own five acres, and its public-water row is
            # 285.4's half acre, which makes the popup offer ten times the lots
            # on a figure no county document supports. (Hill was the case until
            # 2026-12-29, when its own ordinance was found: one net acre.)
            alt_src = (alt_node.get("provenance") or {}).get("source_type")
    except Exception:
        alt_lots = alt_ac = alt_src = None

    # WHAT THE COUNTY MEASURES ITS ACRE ON, carried out so the map can say it.
    # Three of the last five counties read set their floor on NET land — Parker
    # excludes streams, ponds and slopes over 15%; Fort Bend excludes easements
    # and roads; Collin excludes rights of way, private roadway easements,
    # shared driveways and 285-unusable areas — and this function divides GROSS
    # acreage in every one of them. `measured_on` has been recorded on 30-odd
    # rules and read by nothing, so the optimism was real and invisible.
    #
    # It stays unmodelled: netting requires a per-parcel road-and-easement area
    # this platform does not measure, and inventing a percentage would be
    # worse than the gap. But an overstatement nobody is told about is a
    # different thing from one that is labelled, and this makes it the second.
    basis = (node or {}).get("_measured_on") or "gross"
    out = {
        "state_floor_ac": sf,
        "county_floor_ac": cf,
        "county_floor_source": src,
        "floor_district": district,          # the groundwater district whose minimum tract the floor is, or None
        "floor_place": place,                # the part of the county the floor holds in, in words, where not all of it
        "small_plat": small,                # what a plat of so few lots that the floor spares it may hold (_small_plat)
        # where a district here asks for more than the floor and no layer draws the place, in words
        "floor_undrawn": next((w["undrawn"] for w in well_minimums(county, parcel) if w["undrawn"]), None)
                         if parcel.water_strategy == "individual_well" and county.get("gcd_lot_rules") else None,
        "floor_measured_on": basis,
        "gross_basis_overstates": basis != "gross" or None,
        # What the same tract yields under the OTHER water assumption, where
        # the county has a rule for it. None means the county has no such rule,
        # not that the alternative is impossible.
        "alt_water_strategy": alt_ws if alt_lots is not None else None,
        "alt_water_floor_ac": alt_ac,
        "alt_water_lots": alt_lots,
        "alt_water_from_state_floor": (alt_src == "state_rule") or None,
        # Smallest single lot the binding rule permits — a DIFFERENT number
        # from the yield divisor wherever density caps or averaging govern
        # (Kendall: 1 lot / 10 ac but a 3-ac lot is approvable; Gillespie:
        # divide-by-8 but 6-ac stated minimum; Medina: 80% of the average).
        # The one-lot-carve product prices off this, not off county_floor_ac.
        "min_buildable_lot_ac": min_lot,
        "ceiling_lots": ceiling,
        "underwritable_lots": underwritable,
        "usable_acres": round(usable, 2),
        "note": ("county minimum unknown — ceiling only, DO NOT BID"
                 if cf is None else f"binding constraint: {src} @ {cf} ac"),
    }
    if min_lot is not None and cf is not None and min_lot < cf and not small:
        out["note"] += f"; smallest approvable single lot {min_lot} ac"
    if small:
        out["note"] += f"; a plat of up to {small['most']} lots is held to {small['acres']} ac a lot"
    if basis_note:
        out["note"] += f"; {basis_note}"
        out["basis_split"] = basis_note
    return out


# ------------------------------------------------------------------- main ----

def _feed_coverage(spec: dict) -> None:
    """Which live feeds are configured, and which are actually answering.

    A feed can fail in two ways that look identical from the spec: it can be
    polled and blocked, or never polled at all. Both leave the fact frozen at
    whatever was last hand-entered, and neither is visible from county_rules.yaml
    -- which is how the Hays Trinity moratorium went four weeks without a refresh
    while still gating 115,534 parcels. This cross-references the feeds declared
    in the spec against the readings actually in feed_state.json."""
    try:
        import landfeeds
        state = landfeeds.load_state()
        declared = {}
        for cname, dname, lf in landfeeds.feeds_in_spec(spec):
            declared.setdefault(lf["parser_id"], []).append(cname)
    except Exception as e:
        print(f"\n  live feed coverage unavailable ({e.__class__.__name__})")
        return

    readings = state.get("readings", {})
    print()
    print("=" * 66)
    print("LIVE FEED COVERAGE")
    print("=" * 66)
    if not readings:
        print("  no feed_state.json readings — run `python3 landfeeds.py --write`")
    for pid, counties in sorted(declared.items()):
        rd = readings.get(pid)
        who = ", ".join(sorted(set(counties)))
        if rd is None:
            mark, detail = "MISSING", "never polled, or the failure was discarded"
        elif rd.get("ok"):
            mark, detail = "live   ", f"as of {rd.get('as_of')}"
        else:
            mark, detail = "BLOCKED", (rd.get("note") or "")[:52]
        print(f"  [{mark}] {pid:<22} {who:<22} {detail}")
    missing = [p for p in declared if p not in readings]
    blocked = [p for p, r in readings.items() if not r.get("ok")]
    if missing or blocked:
        print(f"\n  {len(blocked)} blocked, {len(missing)} missing — these districts are")
        print("  scoring on their last hand-entered value, which cannot age out on its own.")


def main(path="county_rules.yaml"):
    spec = load(path)
    h = audit(spec)

    print("=" * 66)
    print("SPEC HEALTH")
    print("=" * 66)
    print(f"counties            {h.counties}")
    print(f"provenance blocks   {h.facts}")
    print(f"  VERIFIED          {h.verified}")
    print(f"  UNVERIFIED        {h.unverified}  (of which BLOCKING: {len(h.blocking_open)})")
    print(f"  IN_FLUX           {h.in_flux}")
    print(f"stale (past TTL)    {len(h.stale)}")
    for p, a, t in h.stale[:5]:
        print(f"    {p}  {a}d old, ttl {t}d")
    print(f"as of               {TODAY}"
          f"{'  [ACRE_TODAY override]' if os.environ.get('ACRE_TODAY') else ''}")

    if h.expiring:
        print()
        print("=" * 66)
        print(f"EXPIRING WITHIN {EXPIRY_WARN_DAYS} DAYS  (BLOCKING facts only)")
        print("=" * 66)
        print("A BLOCKING fact that lapses ends the lot count in its county on the")
        print("day it does: the vetting clears no tract there, and a tract's page")
        print("keeps a provisional score without lots. Re-verify these against the")
        print("primary source.")
        for p, dl, t in h.expiring:
            print(f"  {dl:>3}d left  (ttl {t}d)  {p}")

    _feed_coverage(spec)

    print()
    print("=" * 66)
    print("READINESS  (recomputed from provenance, not the stored flag)")
    print("=" * 66)
    for c in spec["counties"]:
        ready, why = recompute_readiness(c)
        stored = c.get("completeness", {}).get("ready_to_score")
        flag = "OK " if ready == bool(stored) else "!! "
        print(f"{flag}{c['name']:<12} derived={str(ready):<5} stored={str(stored):<5} "
              f"blockers={len(why)}")
        if why and len(why) <= 3:
            for w in why:
                print(f"      - {w}")

    print()
    print("=" * 66)
    print("GATE RUN — sample parcel, 40 ac, individual well, over Trinity")
    print("=" * 66)
    for name in ("Travis", "Comal", "Hays"):
        county = next(c for c in spec["counties"] if c["name"] == name)
        p = Parcel(county=name, gross_acres=40.0, water_strategy="individual_well",
                   over_trinity_or_edwards=True, over_edwards_recharge=(name == "Comal"),
                   road_frontage_ft=300.0, sfha_fraction=0.10)
        results = run_gates(spec, county, p)
        failed = [r for r in results if not r.passed]
        verdict = "PASS" if not failed else "EXCLUDED"
        print(f"\n{name}: {verdict}")
        for r in results:
            mark = "  ok " if r.passed else "  XX "
            extra = f" — {r.reason}" if r.reason else ""
            cure = "  [curable]" if (not r.passed and r.curable) else ""
            print(f"{mark}{r.gate_id}{extra}{cure}")
        yb = yield_bound(spec, county, p)
        print(f"  yield: ceiling={yb['ceiling_lots']} lots  "
              f"underwritable={yb['underwritable_lots']}  ({yb['note']})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "county_rules.yaml")
