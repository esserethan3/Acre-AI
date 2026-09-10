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
ownership FLAGS (entity, out-of-state, tenure years) and the public-source
site fields.

Types are decided by a rule, not by the first value seen, so every county's
file has the same schema and DuckDB unions them: a field named *_m, *_pct,
*_fraction, *_mw, *_kv, *_acres, *_ft, *_min, *_n, *_score, *_1mi, *_500m,
*_1km, *_per_1k, *_years, *_since, *_retire or a few named ones is a double
(a value that will not parse is NULL); a few named flags are booleans;
everything else is a string (lists and dicts as JSON). After any pass,
--stale rebuilds the counties whose file is newer than its index entry; the
chain's post step runs it.
"""
from __future__ import annotations
import argparse, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

INDEX = os.path.join(ROOT, "cad_local", "index")
META = os.path.join(INDEX, ".meta.json")
CHUNK = 100_000
NUMERIC_SUFFIX = re.compile(r"_(m|pct|fraction|mw|kv|acres|ft|min|n|score|1mi|500m|1km|per_1k|years|since|retire|count|units|value|id_n|ac|deg|sqmi|vpd|mag|yr|m2|sqft)$")
NUMERIC_NAMES = {"parcel.gross_acres", "parcel.land_value", "parcel.land_value_per_acre", "parcel.lots_1mi", "parcel.roll_new_1mi", "parcel.relief_m", "parcel.dem_res_m",
                 "parcel.plant_since", "parcel.plant_retire", "parcel.county_growth_pct", "parcel.tract_jobs_sqmi", "parcel.tract_income",
                 "parcel.tax_rate", "parcel.traffic_aadt", "parcel.traffic_year", "parcel.school_score", "parcel.growth_score",
                 "parcel.flood_500yr_fraction", "parcel.flood_ve_fraction", "parcel.floodway_fraction", "parcel.sfha_fraction",
                 "parcel.developed_pct", "parcel.tree_pct", "parcel.fuel_burnable_pct", "parcel.fuel_high_pct", "parcel.wetland_acres",
                 "parcel.waterbody_acres", "parcel.roll_acres_prev", "parcel.roll_turnover_1mi_pct", "parcel.quake_n", "parcel.quake_max_mag",
                 "parcel.env_sites_1km", "parcel.wetlands_500m", "parcel.area_supply_well_count", "parcel.area_well_median_depth_ft",
                 "parcel.nfip_claims", "parcel.nfip_paid", "parcel.disasters_since_2015", "parcel.wind_turbines_5km", "parcel.fiber_providers",
                 "parcel.fiber_down_mbps", "parcel.fiber_up_mbps", "parcel.city_pop", "parcel.town_pop", "ownership.tenure_years",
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
                 "location.lon", "location.lat"}
BOOL_NAMES = {"ownership.owner_is_entity", "ownership.owner_out_of_state", "parcel.roll_new", "parcel.roll_owner_changed",
              "parcel.flood_zones_checked", "parcel.existing_well", "parcel.airport_customs", "parcel.orphan_well_near",
              "parcel.wells_on_site", "parcel.fiber_business", "parcel.lcra_wqz", "parcel.built_cover", "parcel.recent_buyer",
              "parcel.homestead", "parcel.tax_exempt",
              # NOT the same field as parcel.wells_on_site above, which the
              # groundwater pass stamps from the district's records. This one is
              # the well pass's own: a driller's report whose coordinate falls
              # inside the parcel-sized circle.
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
            "ownership.tenure_min_years", "ownership.tenure_max_years", "ownership.tenure_basis", "ownership.tenure_checked")


def kind(field: str) -> str:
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
    fields = set(KEEP_TOP)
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


def build_county(path: str, fields: list, out_dir: str = INDEX) -> dict:
    import pyarrow as pa, pyarrow.parquet as pq
    county = os.path.basename(path).split(".")[0]
    os.makedirs(out_dir, exist_ok=True)
    schema = schema_for(fields)
    conv = {f: (_num if kind(f) == "double" else _bool if kind(f) == "bool" else _str) for f in fields}
    dest = os.path.join(out_dir, f"{county}.parquet"); tmp = dest + ".tmp"
    writer = pq.ParquetWriter(tmp, schema, compression="zstd")
    cols: dict = {f: [] for f in fields}; apns: list = []; n = 0; bad = 0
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
        apns.append(str(apn))
        for f in fields:
            cols[f].append(conv[f](rec.get(f)))
        n += 1
        if len(apns) >= CHUNK:
            flush()
    if apns:
        flush()
    writer.close()
    os.replace(tmp, dest)
    return {"county": county, "rows": n, "skipped": bad, "bytes": os.path.getsize(dest), "indexed": time.strftime("%Y-%m-%d %H:%M")}


def is_stale(path: str, meta: dict) -> bool:
    """True when the county has no index entry or its file was written after
    the entry's 'indexed' minute (a pass stamped it since)."""
    entry = meta.get("counties", {}).get(os.path.basename(path)[:-5])
    if not entry or not entry.get("indexed"):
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
    a = ap.parse_args()
    meta = load_meta()
    if a.status:
        done = meta.get("counties", {})
        print(f"{len(done)} counties indexed, {sum(v['rows'] for v in done.values()):,} rows, {sum(v['bytes'] for v in done.values()) / 1e9:.2f} GB")
        return
    if not a.county and not a.all and not a.stale:
        ap.error("--county NAME, --all or --stale")
    fields = field_set()
    paths = cadio.county_paths(a.cad_dir, a.county)
    if a.all and not a.redo:
        paths = [p for p in paths if os.path.basename(p)[:-5] not in meta.get("counties", {})]
    if a.stale:
        paths = [p for p in paths if is_stale(p, meta)]
        if not paths:
            print("index up to date: no county file is newer than its index entry")
            return
    print(f"{len(paths)} counties, {len(fields)} fields", flush=True)
    from concurrent.futures import ProcessPoolExecutor
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=max(1, a.workers)) as ex:
        for r in ex.map(build_county, paths, [fields] * len(paths)):
            meta.setdefault("counties", {})[r["county"]] = r
            meta["fields"] = fields; meta["type_rule"] = "suffix rule in build_index.kind"
            save_meta(meta)
            print(f"{r['county']:<14} {r['rows']:>9,} rows  {r['bytes'] / 1e6:>7.1f} MB  {time.strftime('%H:%M')}", flush=True)
    done = meta["counties"]
    print(f"{len(done)} counties indexed, {sum(v['rows'] for v in done.values()):,} rows, {sum(v['bytes'] for v in done.values()) / 1e9:.2f} GB  {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
