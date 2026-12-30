#!/usr/bin/env python3
"""
build_index — every parcel's engine fields in a Parquet index, so an
acquisition profile screens 12.1 million parcels in seconds instead of
walking 253 county files.

    python3 platform/bulk/build_index.py --county Llano
    python3 platform/bulk/build_index.py --all [--workers 2]
    python3 platform/bulk/build_index.py --stale        # only the counties whose file is newer than its index (after any pass)
    python3 platform/bulk/build_index.py --status

    cad_local/index/<County>.parquet    one file per county: apn, county, lon,
                                        lat, the ownership flags and every
                                        parcel.* field the passes stamped
    cad_local/index/.meta.json          the column set, the type rule, the
                                        counts, when each county was indexed

Why a second copy of the fields: the county files are the system of record
and stream in a gigabyte, but a screen over the state ("200-600 acres,
345 kV within 3 mi, under 5% floodplain, an interstate within 15 mi") would
walk 12 million records through Python every time. The index is columnar
and compressed, DuckDB reads only the columns a screen names, and the same
screen answers in a few seconds on one core.

Nothing licensed leaves the county file: owner names, mailing addresses,
situs and legal descriptions are not indexed. The index carries the
ownership FLAGS (entity, out-of-state, tenure years), the public-source
site fields, and of every tract of 40 acres or more the outline (`rings`,
JSON), so that a site page measures from the tract's own line on the first
look and an address leads to the tract that it stands on
(platform/portal/locate.py); no search reads that column.

Types are decided by a rule, not by the first value seen, so every county's
file has the same schema and DuckDB unions them. kind() applies three tests in
order: STRING_NAMES (identifiers and coded text that look numeric and must stay
text), then BOOL_NAMES, then NUMERIC_NAMES and the suffix rule — a field named
*_m, *_pct, *_acres, *_cm, *_af, *_per_1k, a count within ANY radius (*_1mi,
*_5km, *_25km …) or a few named ones is a double, a value that will not parse
is NULL, and everything else is a string (lists and dicts as JSON).

A FIELD THE RULE DOES NOT RECOGNISE FALLS THROUGH TO TEXT, WHICH IS THE ONE
FAILURE HERE THAT NEVER ERRORS. It renders perfectly and sorts "10" below "9":
measured on the real Llano index, a screen for "a road carrying 10,000+
vehicles a day" returned all 29,547 parcels instead of 2,067. Run
`spotcheck.py --index` after a rebuild — it reads the parquet and reports every
string column whose values are numbers, and every name in this rule that names
no field at all.

After any pass, --stale rebuilds the counties whose file is newer than their
index entry OR whose stored schema fingerprint is not the current one, so a
change to the type rule above makes every county stale rather than leaving it
indexed with types that are no longer in force; the chain's post step runs it.

A REBUILD IS ALL-OR-NOTHING PER COLUMN. DuckDB unions the county files by
widening, so while some counties carry the new type and some the old, the
statewide read takes the OLD one — a corrected type does nothing until the last
county is rebuilt. --status names the counties still on an older schema for
that reason, and it is not a cosmetic count.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, ROOT)
import cadio                                                       # noqa: E402
from landingest import outline_rings                               # noqa: E402
from stratmap_convert import OUTLINE_ACRES, thinned                # noqa: E402

INDEX = os.path.join(ROOT, "cad_local", "index")
META = os.path.join(INDEX, ".meta.json")
CHUNK = 100_000
# A radius is part of a field's name, not a spelling to be listed one at a
# time. "1mi", "500m" and "1km" were named here; "3mi", "5mi", "10mi", "5km"
# and "25km" were not, so five counts of things-within-a-radius indexed as
# TEXT, where "10" sorts below "9" and a screen returns the wrong tracts
# without erroring. This matches any radius.
RADIUS = r"\d+(?:mi|km|m|ft)"
NUMERIC_SUFFIX = re.compile(r"_(" + RADIUS + r"|m|pct|fraction|mw|kv|acres|ft|min|n|score|per_1k|years|since|retire|count|units|value|id_n|ac|deg|sqmi|vpd|mag|yr|m2|sqft|cm|af|mgl|ugl|pcil|gpm|ft_yr|hours)$")   # _hours: the groundwater evidence pass's test duration (gw_yield_hours)

# Identifiers and coded text that look numeric and must never be typed as one.
# A census GEOID or a CCN number parses as a float and renders as digits, but
# nothing screens on their magnitude, a 15-digit block id does not survive a
# float64 intact, and 0.9% of sewer CCN values are two numbers ("20049 | 20549")
# that would go NULL. parcel.school_year is here for a different reason and is
# the reason "_year" is NOT in the suffix rule above: TEA's accountability year
# is "2024-25", so the obvious generalisation would have emptied the column
# rather than typed it. The two real year fields are named below instead.
STRING_NAMES = {"parcel.tract_geoid", "parcel.fiber_block", "parcel.sewer_ccn_no", "parcel.tax_delinquent_years",   # "2018–2024" is a range, not a count
                "parcel.water_ccn_no", "parcel.school_district_no", "parcel.water_right_id",
                "parcel.district_id", "parcel.school_year",
                # The two key columns. An appraisal account number is numeric in
                # most districts and not in others ("A0479360102", "0A"), which
                # is the whole reason it is a key and not a quantity.
                "apn", "county"}
NUMERIC_NAMES = {"parcel.gross_acres", "parcel.land_value", "parcel.land_value_per_acre", "parcel.lots_1mi", "parcel.roll_new_1mi", "parcel.relief_m", "parcel.dem_res_m",
                 "parcel.deed_refs", "parcel.deed_index_rows", "parcel.deed_transfers",          # deeds_bulk's counts: references, clerk rows matched, conveyances supported
                 "parcel.tax_delinquent_base_due", "parcel.tax_delinquent_total_due",
                 "parcel.plant_since", "parcel.plant_retire",
                 # The traffic read. These were named "parcel.traffic_aadt" and
                 # "parcel.traffic_year" — names no pass has ever stamped, so
                 # the rule read as coverage while the real fields indexed as
                 # TEXT: 1.4M parcels carrying a count of vehicles a day that a
                 # numeric screen could not order. A name in this list that
                 # matches nothing is worse than an absence, because it looks
                 # like the question was already asked. spotcheck --index now
                 # fails on one.
                 "parcel.aadt", "parcel.aadt_year",
                 # "parcel.tax_rate" was named here too. It is one of four
                 # candidate keys underwrite.py READS; no pass stamps any of
                 # them, so it typed nothing. A read key is not a stamped field.
                 "parcel.school_score", "parcel.growth_score",
                 "parcel.flood_500yr_fraction", "parcel.flood_ve_fraction", "parcel.floodway_fraction", "parcel.sfha_fraction",
                 "parcel.developed_pct", "parcel.tree_pct", "parcel.fuel_high_pct", "parcel.wetland_acres",
                 "parcel.waterbody_acres", "parcel.roll_acres_prev", "parcel.roll_turnover_1mi_pct",
                 "parcel.env_sites_1km", "parcel.wetlands_500m", "parcel.area_supply_well_count", "parcel.area_well_median_depth_ft",
                 "parcel.fiber_providers",
                 "parcel.fiber_down_mbps", "parcel.fiber_up_mbps", "ownership.tenure_years",
                 "parcel.tax_savings_est", "parcel.rollback_est",
                 # The bridge read's two numbers. "_tons_us" and "_5mi" match no
                 # suffix the rule knows — "1mi" is listed, "5mi" is not — so both
                 # would index as STRINGS, where "30" sorts below "4" and a screen
                 # for "posted under 10 tons" silently returns the wrong tracts.
                 # Same defect as the well counts above, caught the same way: by
                 # typing every field a new pass stamps before the statewide run.
                 "parcel.bridge_posted_tons_us", "parcel.bridges_posted_5mi",
                 # And the crossing read's two, for the identical reason: "day"
                 # and "3mi" are not suffixes the rule knows.
                 "parcel.rail_xing_trains_day", "parcel.rail_xings_3mi",
                 # And the enforcement read's four counts. "actions",
                 # "penalties", "usd" and "nc" are none of them suffixes the rule
                 # knows; a dollar figure indexed as text makes "screen out
                 # anything over $100,000" return the wrong tracts silently.
                 "parcel.enforce_actions", "parcel.enforce_penalties",
                 "parcel.enforce_penalty_usd", "parcel.enforce_qtrs_nc",
                 # And the obstacle read's count. "5mi" is still not a suffix
                 # the rule knows — the fourth field this session to need
                 # naming for that reason.
                 "parcel.obstacles_5mi",
                 # The WHP class number. "value" IS in the suffix list, but
                 # "parcel.whp_value" ends in "_value" only by luck of naming —
                 # it is named here so the intent is explicit rather than
                 # depending on a regex that happens to match.
                 "parcel.whp_value",
                 # The well pass's two counts. Neither ends in a suffix the rule
                 # above recognises, so without naming them here they would index
                 # as STRINGS — which renders perfectly and silently breaks every
                 # numeric screen over them, because "10" < "9" as text.
                 "parcel.wells_reported", "parcel.wells_plugged",
                 # A district's creation year is a number worth screening on —
                 # "MUDs created since 2015" is a real question about where the
                 # rooftops are going — and sorts wrongly as text.
                 "parcel.district_created",
                 # A planned upgrade's in-service year. "_year" is deliberately
                 # NOT a suffix in the rule above — TEA's accountability year is
                 # "2024-25" — so the two real year fields are named here and
                 # parcel.school_year is pinned as a string.
                 "parcel.grid_upgrade_year",
                 # The count of cities whose zoning is on file: len(cities) in
                 # zoning_bulk, and a number on 947,000 parcels that indexed as
                 # text because "read" is not a unit.
                 "parcel.zoning_read",
                 # Both of these are COUNTS — len(hits) in rrc_wells_bulk — and
                 # parcel.wells_on_site was listed as a BOOLEAN, which would have
                 # collapsed "seven wells on the tract" to true and lost the
                 # number. A wrong type is not a smaller mistake than no type.
                 "parcel.wells_on_site", "parcel.wells_live_on_site",
                 # The growth pass's three raw figures. Its DERIVED fields were
                 # typed by the suffix rule (_per_1k, _sqmi, _pct) and the raw
                 # ones they are computed from were not — a county population, a
                 # tract's job count and a tract's median household income all
                 # indexed as text. "$85,000 and up" is a screen a buyer makes.
                 "parcel.county_pop_2024", "parcel.tract_jobs", "parcel.area_income",
                 "location.lon", "location.lat"}
BOOL_NAMES = {"ownership.owner_is_entity", "ownership.owner_out_of_state", "parcel.roll_new", "parcel.roll_owner_changed",
              "parcel.gw_level_same_aquifer", "parcel.gw_quality_same_aquifer", "parcel.gw_yield_at_least",   # the groundwater evidence pass
              "parcel.flood_zones_checked", "parcel.existing_well", "parcel.airport_customs", "parcel.orphan_well_near",
              "parcel.fiber_business", "parcel.lcra_wqz",
              "parcel.homestead", "parcel.tax_exempt",
              "parcel.tax_delinquent", "parcel.tax_deferred", "parcel.tax_suit",
              # NOT the same field as parcel.wells_on_site, which rrc_wells_bulk
              # stamps as a COUNT and which is typed as a number above. This one
              # is the well pass's own flag: a driller's report whose coordinate
              # falls inside the parcel-sized circle.
              "parcel.well_on_tract",
              # The districts pass's levy flag. Same defect as the well fields
              # and found the same way — by typing every field a new pass stamps
              # BEFORE the statewide run rather than after the index is built.
              "parcel.district_taxing",
              # The bridge read's name match: the posted structure carries a road
              # of the same name as this parcel's own nearest mapped road.
              "parcel.bridge_on_road",
              # The crossing read's two flags: is it a public crossing, and is
              # it on the road this parcel actually uses.
              "parcel.rail_xing_public", "parcel.rail_xing_on_road",
              # The wildfire pass's measured-absence marker.
              "parcel.whp_checked"}
KEEP_TOP = ("location.lon", "location.lat", "ownership.owner_is_entity", "ownership.owner_out_of_state", "ownership.tenure_years",
            "ownership.tenure_min_years", "ownership.tenure_max_years", "ownership.tenure_basis", "ownership.tenure_checked",
            # The develop-and-sell-lots inputs that are flags derived from the
            # licensed owner fields, never the fields themselves (strategyscore.flags),
            # so the index copy of a parcel scores exactly as the county record does.
            "ownership.owner_occupied", "ownership.owner_public", "ownership.owner_on_record",
            "rings")                                         # a large tract's outline, as outline() below gives it

# The develop-and-sell-lots score, written by --strategy-scores from
# strategyscore.develop_lots: the number the site page and the memo show, so the
# search can filter and rank on it. Null where the county was indexed without it.
import strategyscore as _ss                                         # noqa: E402
STRATEGY_FIELDS = _ss.INDEX_FIELDS
BOOL_NAMES |= {"ownership.owner_occupied", "ownership.owner_public", "ownership.owner_on_record",
               "parcel.over_trinity_or_edwards", "parcel.over_edwards_recharge", "score.dsl_gates_passed"}
NUMERIC_NAMES |= {"score.dsl", "score.dsl_lo", "score.dsl_hi", "score.dsl_unknowns"}


def kind(field: str) -> str:
    if field in STRING_NAMES:          # before every other rule: an identifier
        return "string"                # that looks like a number is still an id
    if field in BOOL_NAMES:
        return "bool"
    if field in NUMERIC_NAMES or NUMERIC_SUFFIX.search(field):
        return "double"
    return "string"


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _bool(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    s = str(v).strip().lower()
    return True if s in ("true", "yes", "1") else False if s in ("false", "no", "0", "none", "") else None


def _str(v):
    if v is None:
        return None
    if isinstance(v, (dict, list)):
        return json.dumps(v, separators=(",", ":"))
    return str(v)


def field_set() -> list:
    """Every parcel.* field the dictionary knows, plus the kept top-level ones —
    the schema is the union so every county's file has the same columns."""
    fields = set(KEEP_TOP) | set(STRATEGY_FIELDS) | set(_ss.FLAG_FIELDS)
    try:
        with open(os.path.join(ROOT, "platform", "docs", "site-fields.md"), encoding="utf-8") as fh:
            fields |= set(re.findall(r"`(parcel\.[a-z0-9_]+)`", fh.read()))
    except OSError:
        pass
    # fields the engines read that the dictionary may not carry
    for f in ("readiness.py", "industrialscore.py", "personas.py", "platform/etl/sitelines.py", "platform/etl/pricecard.py"):
        try:
            with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
                fields |= set(re.findall(r'"(parcel\.[a-z0-9_]+)"', fh.read()))
        except OSError:
            pass
    return sorted(fields)


def schema_for(fields: list):
    import pyarrow as pa
    cols = [("county", pa.string()), ("apn", pa.string())]
    for f in fields:
        k = kind(f)
        cols.append((f, pa.float64() if k == "double" else pa.bool_() if k == "bool" else pa.string()))
    return pa.schema(cols)


def fingerprint(fields: list) -> str:
    """A short digest of the whole schema — every field and the type it was
    given. The staleness test compared MTIMES only, so a change to the type
    rule was invisible to it: every county kept the types it was built with,
    for good, and the only way to notice was to read the parquet. A county
    whose stored fingerprint differs from this one is now stale by definition."""
    body = "\n".join(f"{f}:{kind(f)}" for f in sorted(fields))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


# A PARCEL CANNOT BE A LARGE SHARE OF THE COUNTY IT SITS IN. Parcels tile a
# county, so a record claiming a quarter of its county's published area is not a
# big ranch — it is a record whose geometry is not its own.
#
# WHAT WENT WRONG. Six rows in the 12,122,481-parcel statewide index carried an
# acreage larger than their county can hold, and each one's own district record
# says so:
#
#   Dawson  6877    491,500 ac   legal "...OUT OF SW/4 144.870 ACRES"   85% of the county
#   Lynn    11411   483,438 ac   legal "PT 6, ALL 5 67 OT TAHOKA"       85%   (a town lot)
#   Frio    6072    396,854 ac   legal "FRIO --2674.2 ACRES"            54%
#   Nolan   20968   197,289 ac   legal "T&P BLK 22 SEC 062" (a section) 34%
#   Kent    4895    153,139 ac   legal "AB 139 BLK 7 SEC 57 H&GN"       26%
#   Nolan   28422   154,343 ac   legal "MEADOW ACRES BLK 1 LOT 1"       26%   (a platted lot)
#
# The buildings pass corroborates every one: Dawson 6877 carries 7,750 buildings
# (the city of Lamesa), Nolan 20968 carries 10,688 (Sweetwater), Lynn 11411
# carries 4,221 and sits in Tahoka. Whatever polygon produced those numbers, it
# was not the parcel the account describes — so the acreage derived from it is
# not this parcel's acreage either.
#
# WHY THE DENOMINATOR IS THE PUBLISHED COUNTY AREA AND NOT THE COUNTY'S OWN SUM.
# The first cut measured each parcel against the summed acreage of its county,
# and that denominator is made of the very field under suspicion: a corrupt
# parcel inflates the sum it is being judged against, and in Frio, Nolan and Kent
# it inflated it enough to hide — three of the six escaped. The county layer the
# map already ships is independent of the roll, is a published figure, and was
# measured against the Census gazetteer at better than 0.6% on every county
# checked. It cannot be moved by the data it is checking.
#
# WHERE THE THRESHOLD COMES FROM. Texas's largest LEGITIMATE parcel is a King
# Ranch tract in Kenedy County: apn 131-1300-004-01-0-0-0-00, 172,331 acres,
# 13.8% of Kenedy's published area — and the district's own legal states
# "ACRES 173277.3", which agrees with the indexed figure to half a percent. The
# other Kenedy divisions (156,063 ac, 44,059 ac) agree to five decimal places and
# to 0.6%. So a real Texas parcel reaches 13.8% of its county and no further,
# while the smallest corruption found sits at 26%. A quarter falls in that gap
# with room on both sides — and it errs toward keeping, because deleting a real
# King Ranch tract would remove exactly the parcels this product exists to find.
#
# IT IS A FLOOR, NOT A DETECTOR. A parcel wrong by 3x rather than 3,000x sails
# through, and nothing here would notice. acreage_audit.py owns the county-level
# alarm for that; this one exists to stop a single record from claiming more land
# than exists to claim.
#
# WHAT IT DOES AND DOES NOT DO. It does not clamp, scale, or read a replacement
# out of the legal description: the acreage becomes UNKNOWN, which is what the
# pipeline already means by "nobody measured this", and the count is written into
# the index metadata so a rebuild says out loud how many it refused. Guessing
# 144.870 from prose would be reading a sentence as a measurement. A parcel ACRE
# cannot size is one ACRE should decline to rank — not one it should rank on a
# number it invented.
IMPLAUSIBLE_COUNTY_SHARE = 0.25
COUNTY_LAYER = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
_ACRES: dict[str, float] | None = None
M_PER_DEG = 111_320.0
SQ_M_PER_ACRE = 4046.8564224


def county_acres(name: str) -> float | None:
    """A county's published area in acres, or None if the layer does not name it.

    Asked of acreage_audit, which already derives it from the county layer the
    map ships, so there is no second table of 254 numbers to drift out of step
    with the first one. None means no denominator, and no denominator means no
    evidence — a county this cannot measure has nothing refused in it.

    This reads the DISPLAY layer, and for an AREA that is fine: a 200 m
    simplification changes a county's area by a fraction of a per cent, and the
    threshold it feeds is a quarter of the county. Containment is a different
    question and needs a different layer — county_shapes, over
    data/boundaries/tx_counties.geojson. A bounding box derived from this one
    used to stand in for containment here; it reported 1,822 misfiled parcels
    where the real county line reports 15,660, and it is gone.
    """
    global _ACRES
    if _ACRES is None:
        _ACRES = {}
        try:
            import acreage_audit                              # noqa: PLC0415
            _ACRES = {c: a for c, (a, _lat) in acreage_audit.county_acres().items()}
        except (OSError, ValueError, ImportError):
            _ACRES = _ACRES or {}
            return None
    return _ACRES.get(name)


# WHEN THE SIZE IS NOT THIS PARCEL'S, NOTHING MEASURED AT THAT SIZE IS EITHER.
# The acreage is not only an output of the pipeline — it is an INPUT to four
# passes, each of which samples a circle whose radius it computes from
# parcel.gross_acres. So a wrong acreage does not sit quietly in one column; it
# decides how much ground every one of those passes looks at.
#
# Dawson 6877 is the proof. Its acreage of 491,499.962 gave the buildings pass a
# radius of 25,162 METRES, and inside a 25 km circle centred on that parcel is
# the city of Lamesa — which is why the index says 7,750 buildings, 2,183,780 m2
# of footprint and 20% developed on a tract whose deed says 144.870 acres. Those
# numbers are not a second, separate corruption. They are the first one,
# amplified by a factor of the radius.
#
# So the refusal travels with the cause. A parcel whose acreage is refused loses
# every field that was sampled over a window sized by it, because a radius
# computed from a wrong number sampled the wrong ground and nothing about the
# result describes this parcel. The fields are taken from the passes themselves
# rather than copied here: a second list is a list that drifts, and the drift
# would be silent.
from buildings_bulk import FIELDS as _BLDG                        # noqa: E402
from fuels_bulk import FIELDS as _FUEL                            # noqa: E402
from landcover_bulk import FIELDS as _COVER                       # noqa: E402
from slope_bulk import FIELDS as _SLOPE                           # noqa: E402

#: Every field whose value was sampled over a circle sized by parcel.gross_acres.
ACREAGE_WINDOWED: tuple[str, ...] = tuple(sorted(set(_BLDG) | set(_FUEL) | set(_COVER) | set(_SLOPE)))


def outline(rec: dict) -> list | None:
    """A large tract's outline for the index: all its rings in one list, thinned (a file made before 2026-12-30 can hold
    them in full). A smaller parcel's stays in the county's file, as does one whose acreage was refused."""
    acres = _num(rec.get("parcel.gross_acres"))
    return thinned(outline_rings(rec)) or None if acres and acres >= OUTLINE_ACRES and rec.get("rings") else None


def build_county(path: str, fields: list, out_dir: str = INDEX, strategy_scores: bool = False) -> dict:
    import pyarrow as pa, pyarrow.parquet as pq
    county = os.path.basename(path).split(".")[0]
    os.makedirs(out_dir, exist_ok=True)
    area = county_acres(county)
    acre_cap = area * IMPLAUSIBLE_COUNTY_SHARE if area else None
    schema = schema_for(fields)
    conv = {f: (_num if kind(f) == "double" else _bool if kind(f) == "bool" else _str) for f in fields}
    dest = os.path.join(out_dir, f"{county}.parquet"); tmp = dest + ".tmp"
    writer = pq.ParquetWriter(tmp, schema, compression="zstd")
    cols: dict = {f: [] for f in fields}; apns: list = []; n = 0; bad = 0; refused = 0; quarantined = 0
    scored = 0; score_errors: dict = {}
    def flush():
        table = pa.table({"county": pa.array([county] * len(apns), pa.string()), "apn": pa.array(apns, pa.string()),
                          **{f: pa.array(cols[f], schema.field(f).type) for f in fields}}, schema=schema)
        writer.write_table(table)
        for f in fields:
            cols[f].clear()
        apns.clear()
    for apn, rec in cadio.iter_records(path):
        if not isinstance(rec, dict):
            bad += 1
            continue
        # A geometry-only shell filed under a county that does not contain it.
        # county_repair (and stratmap_convert, at ingest) marks these: no owner,
        # no legal description, no situs, no land value, a bare Prop_ID rather
        # than a GEO_ID, and a centroid outside the filed county by more than
        # the boundary's measured simplification and the parcel's own
        # bounding-box slack can explain. Comanche's file carries 370, of which
        # 252 are already held properly by Eastland under Eastland's own keys.
        #
        # Kept OUT of the index rather than nulled field by field, because the
        # defect is the record's identity and not any one of its values, and
        # kept out rather than deleted: the record and its reason stay in the
        # county file, and the count is reported here.
        if rec.get("_quarantine"):
            quarantined += 1
            continue
        if acre_cap is not None:
            a = _num(rec.get("parcel.gross_acres"))
            # _acres_impossible is acres_repair's record of a value it already
            # refused at source. Without this clause the two fixes would undo
            # each other: a county repaired first arrives here with a null
            # acreage, nothing trips the cap, and the nineteen fields measured
            # at the impossible size come back into the index looking fine.
            if (a is not None and a > acre_cap) or rec.get("_acres_impossible"):
                rec = dict(rec)
                rec["parcel.gross_acres"] = None    # unknown: not clamped, not guessed
                for wf in ACREAGE_WINDOWED:         # ...and so is everything measured at that size
                    if wf in rec:
                        rec[wf] = None
                refused += 1
        if strategy_scores:
            # The derived flags always; the score only for a parcel whose acreage
            # stood (an acreage refused above leaves the score null, not guessed).
            rec = {**rec, **_ss.flags(rec)}
            if _num(rec.get("parcel.gross_acres")):
                try:
                    rec.update(_ss.index_fields(_ss.develop_lots(county, str(apn), rec)))
                    scored += 1
                except Exception as e:                              # noqa: BLE001 — counted and reported, never silent
                    k = type(e).__name__
                    score_errors[k] = score_errors.get(k, 0) + 1
        apns.append(str(apn))
        for f in fields:
            cols[f].append(conv[f](outline(rec) if f == "rings" else rec.get(f)))
        n += 1
        if len(apns) >= CHUNK:
            flush()
    if apns:
        flush()
    writer.close()
    os.replace(tmp, dest)
    out = {"county": county, "rows": n, "skipped": bad, "bytes": os.path.getsize(dest),
           "indexed": time.strftime("%Y-%m-%d %H:%M"), "schema": fingerprint(fields)}
    if refused:
        out["acreage_refused"] = refused       # said out loud, never silently dropped
    if quarantined:
        out["quarantined"] = quarantined       # likewise: absent from the index, not from the record
    if strategy_scores:
        out["strategy_scores"] = {"strategy": _ss.STRATEGY, "scored": scored, "errors": score_errors,
                                  "model_version": __import__("landscore").MODEL_VERSION}
    return out


def is_stale(path: str, meta: dict, schema: str | None = None) -> bool:
    """True when the county has no index entry, its file was written after the
    entry's 'indexed' minute (a pass stamped it since), or the schema it was
    built with is not the schema in force now (a field was added, or a field's
    TYPE changed — a column of numbers that used to be text does not fix itself
    when the rule is corrected)."""
    entry = meta.get("counties", {}).get(os.path.basename(path)[:-5])
    if not entry or not entry.get("indexed"):
        return True
    if schema and entry.get("schema") != schema:
        return True
    try:
        indexed = time.mktime(time.strptime(entry["indexed"], "%Y-%m-%d %H:%M")) + 60
    except ValueError:
        return True
    return os.path.getmtime(path) > indexed


def load_meta() -> dict:
    try:
        with open(META, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {"counties": {}}


def save_meta(meta: dict) -> None:
    os.makedirs(INDEX, exist_ok=True)
    with open(META + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, sort_keys=True)
    os.replace(META + ".tmp", META)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true"); ap.add_argument("--status", action="store_true")
    ap.add_argument("--stale", action="store_true", help="rebuild the counties whose file is newer than its index entry (and any not indexed)")
    ap.add_argument("--workers", type=int, default=2); ap.add_argument("--redo", action="store_true", help="rebuild counties already indexed")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--strategy-scores", action="store_true",
                    help="also score every parcel for develop-and-sell-lots (strategyscore.py) into the score.dsl* columns; ~15 ms a parcel")
    a = ap.parse_args()
    meta = load_meta()
    if a.status:
        done = meta.get("counties", {})
        print(f"{len(done)} counties indexed, {sum(v['rows'] for v in done.values()):,} rows, {sum(v['bytes'] for v in done.values()) / 1e9:.2f} GB")
        # A HALF-REBUILT INDEX READS AS THE OLD ONE. DuckDB unions the county
        # files by widening: a column that is DOUBLE in the counties already
        # rebuilt and VARCHAR in the rest resolves to VARCHAR for the whole
        # state, so a corrected type does nothing until the LAST county carries
        # it. That window is silent, so it is stated here.
        cur = fingerprint(field_set())
        old_schema = sorted(c for c, v in done.items() if v.get("schema") != cur)
        if old_schema:
            print(f"{len(old_schema)} of {len(done)} were built under an older schema — "
                  f"until every one is rebuilt, DuckDB widens each differing column back to "
                  f"VARCHAR across the whole state. Run --stale.")
            print("   " + ", ".join(old_schema[:12]) + (" …" if len(old_schema) > 12 else ""))
        else:
            print(f"every county carries the current schema {cur}")
        return
    if not a.county and not a.all and not a.stale:
        ap.error("--county NAME, --all or --stale")
    fields = field_set()
    paths = cadio.county_paths(a.cad_dir, a.county)
    if a.all and not a.redo:
        paths = [p for p in paths if os.path.basename(p)[:-5] not in meta.get("counties", {})]
    schema = fingerprint(fields)
    if a.stale:
        before = len(paths)
        paths = [p for p in paths if is_stale(p, meta, schema)]
        if not paths:
            print("index up to date: no county file is newer than its index entry, "
                  f"and all {before} carry the current schema {schema}")
            return
        if meta.get("schema") and meta["schema"] != schema:
            print(f"schema changed {meta['schema']} -> {schema}: every county is stale", flush=True)
    print(f"{len(paths)} counties, {len(fields)} fields", flush=True)
    from concurrent.futures import ProcessPoolExecutor
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=max(1, a.workers)) as ex:
        for r in ex.map(build_county, paths, [fields] * len(paths), [INDEX] * len(paths), [a.strategy_scores] * len(paths)):
            meta.setdefault("counties", {})[r["county"]] = r
            meta["fields"] = fields; meta["schema"] = schema
            meta["type_rule"] = "build_index.kind: STRING_NAMES, then BOOL_NAMES, then NUMERIC_NAMES/NUMERIC_SUFFIX"
            save_meta(meta)
            print(f"{r['county']:<14} {r['rows']:>9,} rows  {r['bytes'] / 1e6:>7.1f} MB  {time.strftime('%H:%M')}"
                  + (f"  develop-and-sell-lots scored {r['strategy_scores']['scored']:,} (errors {r['strategy_scores']['errors'] or 0})" if r.get("strategy_scores") else ""), flush=True)
    done = meta["counties"]
    print(f"{len(done)} counties indexed, {sum(v['rows'] for v in done.values()):,} rows, {sum(v['bytes'] for v in done.values()) / 1e9:.2f} GB  {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
