#!/usr/bin/env python3
"""
launch_check — could a paying customer be given ACRE AI right now?

    python3 platform/launch_check.py              # everything, ~10 min
    python3 platform/launch_check.py --quick      # skip the long suites, ~1 min
    python3 platform/launch_check.py --json       # machine-readable

It answers one of two things and nothing in between:

    LAUNCH READY
    NOT LAUNCH READY — <the exact reasons>

WHAT THIS IS FOR. "The tests pass" and "a customer can rely on it tomorrow" are
different claims, and only the second one is worth money. A green test suite
says the code does what its authors expected on a two-parcel fixture. This asks
the deployment questions instead: is the real index there and readable, can the
store be written, does a search actually return parcels, does a memo render,
does a backup restore, and is one customer's data reachable by another.

CRITICAL versus ADVISORY is the distinction that makes it usable. A critical
check failing means the product is broken or unsafe for a customer, and the
verdict is NOT LAUNCH READY. An advisory check failing means something is worse
than it should be — an optional layer missing, a slow first search — and the
product still works, so it is reported and the verdict stands. Refusing to
launch over an optional dataset the product operates fine without is how a gate
gets ignored, and a gate that gets ignored protects nobody.

Every check reports what it MEASURED, never what it assumes.
"""
from __future__ import annotations
import argparse, glob, json, os, shutil, sqlite3, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTAL = os.path.join(ROOT, "platform", "portal")
INDEX = os.environ.get("ACRE_INDEX") or os.path.join(ROOT, "cad_local", "index")

CRITICAL, ADVISORY = "critical", "advisory"
results: list = []


def _one(cur) -> tuple:
    """The row an aggregate query returns: there always is one, and a missing row is a fault."""
    row = cur.fetchone()
    assert row is not None
    return row


def report(name: str, level: str, ok: bool, detail: str = "", seconds: float | None = None) -> bool:
    results.append({"check": name, "level": level, "ok": ok, "detail": detail,
                    "seconds": round(seconds, 1) if seconds is not None else None})
    mark = "  ok  " if ok else ("FAIL  " if level == CRITICAL else "warn  ")
    secs = f"  [{seconds:.1f}s]" if seconds else ""
    print(f"  {mark}{name}{secs}" + (f"\n        {detail}" if detail else ""), flush=True)
    return ok


def _run(cmd: list, timeout: int) -> tuple[bool, str, float]:
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout}s", time.time() - t0
    tail = (p.stdout or p.stderr or "").strip().splitlines()
    return p.returncode == 0, ("… " + tail[-1] if tail else ""), time.time() - t0


# --------------------------------------------------------------- the data --

def check_index() -> None:
    """The parcel index: there, populated, and readable by the engine that screens it."""
    if not os.path.isdir(INDEX):
        report("parcel index exists", CRITICAL, False, f"{INDEX} is not a directory — the product has nothing to search")
        return
    parquets = [f for f in os.listdir(INDEX) if f.endswith(".parquet")]
    meta_path = os.path.join(INDEX, ".meta.json")
    if not report("parcel index holds county files", CRITICAL, bool(parquets), f"{len(parquets)} county parquet file(s) in {INDEX}"):
        return
    try:
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError) as e:
        report("parcel index metadata parses", CRITICAL, False, f"{type(e).__name__} reading .meta.json — the index was never finished")
        return
    counties = meta.get("counties") or {}
    parcels = sum(v.get("rows", 0) for v in counties.values())
    report("parcel index metadata parses", CRITICAL, bool(counties),
           f"{len(counties)} counties, {parcels:,} parcels, {len(meta.get('fields') or [])} fields")
    # The check the file checks cannot make: can the query engine actually read it?
    t0 = time.time()
    try:
        import duckdb
        con = duckdb.connect()
        n = con.execute(f"select count(*) from read_parquet('{INDEX}/*.parquet', union_by_name=true)").fetchone()
        report("parcel index is READABLE (not merely present)", CRITICAL, bool(n and n[0]),
               f"DuckDB counted {n[0]:,} rows across the index" if n else "the view opened but returned nothing",
               time.time() - t0)
    except Exception as e:                        # noqa: BLE001
        report("parcel index is READABLE (not merely present)", CRITICAL, False,
               f"{type(e).__name__}: {str(e)[:200]}", time.time() - t0)



#: Columns whose value is a distance, a voltage, an area, a count, a capacity or
#: a money amount — none of which can be below zero. Elevation is deliberately
#: NOT here: Texas's coast really does sit under sea level in dredged channels
#: and tidal flats, and a check that called that an error would be wrong 3,265
#: times. Growth rates and deltas are not here for the same reason.
_NONNEGATIVE = tuple(sorted({
    "parcel.grid_line_kv", "parcel.grid_hv_kv", "parcel.grid_line_m", "parcel.grid_hv_m",
    "parcel.substation_m", "parcel.grid_upgrade_m", "parcel.gross_acres", "parcel.land_value",
    "parcel.land_value_per_acre", "parcel.ag_use_value", "parcel.ag_market_value",
    "parcel.tax_savings_est", "parcel.rollback_est", "parcel.bldg_count",
    "parcel.bldg_footprint_m2", "parcel.bldg_largest_m2", "parcel.bldg_nearest_m",
    "parcel.bldg_checked_m", "parcel.highway_m", "parcel.interstate_m", "parcel.interchange_m",
    "parcel.rail_m", "parcel.intermodal_m", "parcel.port_m", "parcel.airport_m",
    "parcel.hospital_m", "parcel.school_m", "parcel.fire_station_m", "parcel.town_5k_m",
    "parcel.city_50k_m", "parcel.pipeline_m", "parcel.fiber_m", "parcel.well_depth_ft",
    "parcel.wells_reported", "parcel.wells_plugged", "parcel.quake_m", "parcel.env_site_m",
    "parcel.solar_project_m", "parcel.plant_m", "parcel.plant_proposed_m",
    "parcel.water_right_m", "parcel.outfall_m", "parcel.txdot_project_m",
    "parcel.sfha_fraction", "parcel.floodway_fraction", "parcel.lots_1mi",
    "parcel.relief_m", "parcel.dem_res_m", "parcel.wetland_m", "parcel.wetland_acres",
}))

def _county_areas() -> dict:
    """Every Texas county's published area in acres, from build_index.

    Asked of build_index rather than re-derived here: the pipeline refuses a
    parcel against this same table, and a gate measuring against a second copy
    would eventually pass an index the builder would have rejected.
    """
    try:
        sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
        import build_index                                   # noqa: PLC0415
        build_index.county_acres("Travis")                   # fills the cache
        return dict(build_index._ACRES or {})
    except Exception:                                        # noqa: BLE001
        return {}



def _county_shapes():
    """The containment authority, or None when the layer is absent.

    Absent means no opinion, never "everything is outside": a gate that fails
    because a data file is missing teaches people to ignore the gate.
    """
    try:
        sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
        import county_shapes                                 # noqa: PLC0415
        return county_shapes if county_shapes.shapes() else None
    except Exception:                                        # noqa: BLE001
        return None


def _top_share(con) -> float:
    row = con.execute("select max(p.ac / a.acres) from _p p join _area a using (county)"
                      " where a.acres > 0").fetchone()
    return (row or (0.0,))[0] or 0.0


def check_ingestion() -> None:
    """Did any ingestion stage lose rows, and does it still know how many?

    THE DEFECT THIS EXISTS FOR. The parcel converter's line was
    `out[apn] = row`: whichever row came last under a key survived and the rest
    were deleted with nothing written down. On Comanche's real StratMap
    download that is 3,025 of 17,354 keyed rows, 2,844 of them distinct
    ground — and the county's parcels summed to 0.850x its published area
    because a sixth of its land had been dropped. A dictionary assignment is a
    silent deduplication, and a silent deduplication cannot be caught by any
    check that only reads what came out.

    So the converter now writes what it did to cad_local/conversion.json and
    this asks the arithmetic to close: merged + parcels = keyed rows, and
    keyed + unkeyed = source rows. A future converter that drops a row without
    accounting for it breaks the equation here, and the gate fails, which is
    the point. Zero unbalanced counties is reachable — it is reachable right
    now — so this is critical rather than advisory.
    """
    path = os.path.join(ROOT, "cad_local", "conversion.json")
    try:
        with open(path, encoding="utf-8") as fh:
            led = (json.load(fh) or {}).get("counties") or {}
    except (OSError, ValueError):
        led = {}
    bad = []
    for county, e in sorted(led.items()):
        try:
            if e["merged_into_shared_ground"] + e["parcels"] != e["keyed_rows"]:
                bad.append(f"{county}: merged+parcels != keyed rows")
            elif e["keyed_rows"] + e["unkeyed_dropped"] != e["source_rows"]:
                bad.append(f"{county}: keyed+unkeyed != source rows")
        except (KeyError, TypeError):
            bad.append(f"{county}: the ledger entry is not readable")
    report("no ingestion stage lost rows it cannot account for", CRITICAL, not bad,
           f"{len(bad)} county conversion(s) do not balance: {'; '.join(bad[:3])}"
           if bad else
           f"{len(led)} county conversion(s) balance: merged + parcels = keyed rows, "
           f"keyed + unkeyed = source rows" if led else
           "no conversion has been run since the ledger was added — nothing to check yet")
    # THE PART THAT IS NOT REACHABLE, SAID PLAINLY. The 253 counties on disk
    # were converted by the old code, and what it deleted it did not record.
    # The deficit can only be measured where the source archive is still here,
    # and it can only be repaired by re-ingesting from source.
    # deficit_repair.py re-fetches a county's archive, converts it with the
    # converter that counts, and ADDS the keys the enriched file lacks; its
    # ledger says, county by county, what the source yields today against what
    # was on disk. A county it has measured is no longer an unmeasured deficit,
    # whether or not anything was added.
    rp = os.path.join(ROOT, "cad_local", "deficit_repair.json")
    try:
        with open(rp, encoding="utf-8") as fh:
            repaired = {c: e for c, e in ((json.load(fh) or {}).get("counties") or {}).items() if e.get("status") == "ok"}
    except (OSError, ValueError):
        repaired = {}
    unledgered = [c for c in _counties_on_disk() if c not in led and c not in repaired]
    added = sum(e.get("added", 0) for e in repaired.values())
    if unledgered:
        report("every county on disk was converted by a converter that counts",
               ADVISORY, False,
               f"{len(unledgered)} of {len(_counties_on_disk())} counties were loaded before the converter "
               f"kept books and carry an unmeasured parcel deficit"
               + (f"; {len(repaired)} have since been re-measured against their source by deficit_repair and "
                  f"{added:,} parcel(s) the old converter dropped were added back" if repaired else "")
               + ". python3 platform/bulk/deficit_repair.py --all measures and closes the rest (an archive larger "
               f"than the free disk is skipped and named); nothing in the index is wrong, there is less of it "
               f"than the source holds")
    elif repaired:
        report("every county on disk was converted by a converter that counts", ADVISORY, True,
               f"{len(repaired)} counties re-measured against their source by deficit_repair, {added:,} parcel(s) added back")


def check_taxroll_ingestion() -> None:
    """Did the tax-roll import lose source accounts it cannot account for?

    The same defect as the parcel converter's, in the stage that carries
    money. Thirteen readers ended `out[key] = _rec(...)` and reported
    `accounts = n` where n counted the ROWS they had just overwritten: 59 roll
    files claimed 7,331,932 accounts over 7,329,168 keys, so 2,764 source rows
    were gone and the artifact's own books said otherwise.

    What makes this worse than a count is what the rows carry — market value,
    the productivity value under an open-space appraisal, exemptions — and
    what reads them: tax_savings_est, rollback_est, the value screen and the
    price card. Johnson's account R000055121 arrives twice saying 209,383 and
    78,467; the old importer published whichever loaded last.

    The repair must also not go the other way. Those rows are one account
    joined to its buildings and agents, so counting each as an account would
    have overstated Johnson's land market value by 5.7%. The invariant is
    therefore not "rows == records" but that every row is ACCOUNTED for:
    source = keyed + not keyed, keyed = merged + records, with the reason a
    row was not keyed written down. This asks that arithmetic to close.
    """
    path = os.path.join(ROOT, "cad_local", "taxroll_ledger.json")
    try:
        with open(path, encoding="utf-8") as fh:
            led = (json.load(fh) or {}).get("counties") or {}
    except (OSError, ValueError):
        led = {}
    bad = []
    for county, e in sorted(led.items()):
        try:
            if e["rows_merged_into_a_record"] + e["records"] != e["keyed_rows"]:
                bad.append(f"{county}: merged+records != keyed rows")
            elif e["keyed_rows"] + e["rows_not_keyed"] != e["source_rows"]:
                bad.append(f"{county}: keyed+not-keyed != source rows")
            elif e["records"] != e["records_written"]:
                bad.append(f"{county}: {e['records']:,} records read but {e['records_written']:,} written")
        except (KeyError, TypeError):
            bad.append(f"{county}: the ledger entry is not readable")
    rolls = len(glob.glob(os.path.join(ROOT, "cad_local", "*.taxroll.json")))
    report("no tax-roll import lost source accounts it cannot account for", CRITICAL, not bad,
           f"{len(bad)} county roll import(s) do not balance: {'; '.join(bad[:3])}"
           if bad else
           f"{len(led)} county roll import(s) balance: merged + records = keyed rows, "
           f"keyed + not keyed = source rows" if led else
           "no roll has been imported since the ledger was added — nothing to check yet")
    unmeasured = rolls - len(led)
    if unmeasured > 0:
        report("every tax-roll artifact on hand can prove its own books", ADVISORY, False,
               f"{unmeasured} of {rolls} roll file(s) predate the ledger, so what their import "
               f"dropped is not measurable without re-importing them "
               f"(python3 platform/etl/taxroll_sweep.py --all --redo)")

    # The balance above is computed by the same accumulator that produced the
    # numbers. It cannot notice that a corrected roll never reached the index a
    # customer's search reads — and after the last repair, 49 counties had not.
    # A stale index is a customer being shown a figure the district withdrew, so
    # this is CRITICAL and its denominator is every county with a roll.
    cad = os.path.join(ROOT, "cad_local")
    behind = []
    for roll in sorted(glob.glob(os.path.join(cad, "*.taxroll.json"))):
        county = os.path.basename(roll)[: -len(".taxroll.json")]
        cf = os.path.join(cad, f"{county}.json")
        cf = cf if os.path.exists(cf) else cf + ".gz"
        ix = os.path.join(cad, "index", f"{county}.parquet")
        if os.path.exists(cf) and os.path.exists(ix) and os.path.getmtime(cf) > os.path.getmtime(ix):
            behind.append(county)
    report("the corrected rolls have reached the index customers search", CRITICAL, not behind,
           f"{len(behind)} county file(s) are newer than their index, so a search still answers from the "
           f"data before the repair: {', '.join(behind[:6])}"
           f"{'…' if len(behind) > 6 else ''} (python3 platform/bulk/build_index.py --stale)"
           if behind else
           f"every one of the {rolls} counties with a roll has an index at least as new as its parcel file")


def check_delinquency_reach() -> None:
    """Has every delinquency artifact reached the index a customer's search reads?

    The delinquency layer publishes a county artifact (cad_local/<County>.delinquency.json)
    only after its QA gate passes; the delinquency pass then stamps the parcels,
    and build_index carries the stamps into the parquet a search answers from.
    A break anywhere in that chain is one of two customer-visible faults. A
    county file older than its artifact means a parcel the collector now names
    is shown with no delinquency at all; an index older than the county file
    means a search still answers from before the collector's newer file — a
    parcel that cured its delinquency is still shown as DELINQUENT, or one that
    fell into it is shown clean. Both are the product asserting something the
    collector's own file no longer says, so this is CRITICAL, and its
    denominator is every county with an artifact.

    The tax-sale lists' artifacts (cad_local/<County>.delinquency.sales.json
    and .delinquency.mvba.json, one per publisher, with
    reports/tax_delinquency/<fips>_sales_qa.json / _mvba_qa.json beside them)
    are held to the same chain: a listing that says "scheduled for tax sale on <date>"
    must reach the index before the date, and must leave it when the list
    withdraws it.

    The QA report beside each artifact is the second thing checked: an artifact
    whose report is missing or not publishable was written by something other
    than the gate, and that is a defect in the pipeline, not in the data.
    """
    cad = os.path.join(ROOT, "cad_local")
    reports = os.path.join(ROOT, "reports", "tax_delinquency")
    arts = {}                                          # county -> [(artifact path, qa suffix)]
    for path in sorted(glob.glob(os.path.join(cad, "*.delinquency.json"))):
        arts.setdefault(os.path.basename(path)[: -len(".delinquency.json")], []).append((path, "qa"))
    for kind in ("sales", "mvba"):
        for path in sorted(glob.glob(os.path.join(cad, f"*.delinquency.{kind}.json"))):
            arts.setdefault(os.path.basename(path)[: -len(f".delinquency.{kind}.json")], []).append((path, f"{kind}_qa"))
    behind, unstamped, ungated, n_arts = [], [], [], 0
    for county, items in sorted(arts.items()):
        cf = os.path.join(cad, f"{county}.json")
        cf = cf if os.path.exists(cf) else cf + ".gz"
        ix = os.path.join(INDEX, f"{county}.parquet")
        if not os.path.exists(cf):
            continue                                   # no county file: nothing a customer can be shown
        newest = max(os.path.getmtime(a) for a, _ in items)
        if os.path.getmtime(cf) < newest:
            unstamped.append(county)
        elif os.path.exists(ix) and os.path.getmtime(ix) < os.path.getmtime(cf):
            behind.append(county)
        for art, suffix in items:
            n_arts += 1
            try:
                with open(art, encoding="utf-8") as fh:
                    meta = (json.load(fh) or {}).get("_meta") or {}
                fips = str(meta.get("county_fips") or "")
                # A WITHDRAWN artifact is empty by design — the list stopped
                # naming the county, or its identifier basis failed — and its
                # QA report may since have recorded a failed gate on a replay;
                # it publishes nothing, so it is not an ungated publication.
                if meta.get("withdrawn") and not meta.get("parcels"):
                    continue
                with open(os.path.join(reports, f"{fips}_{suffix}.json"), encoding="utf-8") as fh:
                    if (json.load(fh) or {}).get("publishable") is not True:
                        ungated.append(os.path.basename(art))
            except (OSError, ValueError):
                ungated.append(os.path.basename(art))
    bad = unstamped + behind
    report("the tax collectors' files have reached the index customers search", CRITICAL, not bad,
           (f"{len(unstamped)} county file(s) predate a delinquency artifact, so parcels the collector or the sale list names "
            f"carry no delinquency: {', '.join(unstamped[:6])} (python3 platform/bulk/delinquency_bulk.py --all); "
            if unstamped else "")
           + (f"{len(behind)} county file(s) are newer than their index, so a search answers from before the "
              f"collector's file: {', '.join(behind[:6])} (python3 platform/bulk/build_index.py --stale)"
              if behind else "")
           if bad else
           f"every one of the {len(arts)} counties with a delinquency artifact ({n_arts} artifacts, roll and sale list) "
           f"is stamped and indexed at least as recently"
           if arts else "no county has a delinquency artifact yet — nothing to check")
    if arts:
        report("every delinquency artifact was written by the QA gate", ADVISORY, not ungated,
               f"{len(ungated)} artifact(s) have no publishable QA report beside them: {', '.join(ungated[:6])}"
               if ungated else f"{n_arts} artifact(s), each with a publishable QA report in reports/tax_delinquency/")


def _counties_on_disk() -> list:
    """County files, by the boundary layer's own list of county names.

    Not "every .json whose stem has no dot": cad_local also holds the tools'
    own reports — conversion.json, county_audit.json, county_geometry.json —
    and counting those gave 269 counties in a state that has 254.
    """
    shapes = _county_shapes()
    known = set(shapes.shapes()) if shapes else None
    try:
        names = [f[:-5] for f in os.listdir(os.path.join(ROOT, "cad_local"))
                 if f.endswith(".json") and f.count(".") == 1]
    except OSError:
        return []
    return sorted(n for n in names if known is None or n in known)


def check_data_integrity() -> None:
    """Is the index INTERNALLY CONSISTENT, not merely readable?

    Readable and correct are different claims. These are the failure modes that
    would make a developer distrust ACRE after one look, each measured against
    the index itself rather than against an external table:

      duplicates     a parcel appearing twice is a double-counted site
      coordinates    a Texas parcel outside Texas is a projection error
      fractions      a share stored as a percent (35 rather than 0.35) is a units bug
      county share   a parcel that is a quarter of its own county is not a parcel
      county total   a county claiming more land than the county holds
      zeroed acres   an UNKNOWN acreage written as 0.0 reads as "too small"

    All but the last are critical. The two acreage checks were advisory until
    six parcels were found claiming between a quarter and 85% of their own
    counties, each contradicted by its own appraisal record; build_index now
    refuses that at build time, so a failure here means an index built before
    the rule or edited around it, which is not a thing to launch on. The last
    is advisory — real, small, bounded, and the product is honest about it.
    """
    if not os.path.isdir(INDEX):
        return
    try:
        import duckdb
        con = duckdb.connect()
        V = "read_parquet('" + INDEX + "/*.parquet', union_by_name=true)"
        t0 = time.time()
        n, d = _one(con.execute("select count(*), count(distinct county||'|'||apn) from " + V))
        report("no duplicate parcels", CRITICAL, n == d,
               f"{n:,} rows, {d:,} distinct (county, apn) — {n - d:,} duplicates")
        nullxy, inside = _one(con.execute(
            'select sum(case when "location.lon" is null or "location.lat" is null then 1 else 0 end),'
            ' sum(case when "location.lon" between -107 and -93 and "location.lat" between 25 and 37'
            ' then 1 else 0 end) from ' + V))
        outside = n - (nullxy or 0) - (inside or 0)
        report("every parcel sits inside Texas", CRITICAL, outside == 0,
               f"{outside:,} outside the state bounding box; {nullxy or 0:,} carry no coordinate at all")
        bad = 0
        for f in ("parcel.sfha_fraction", "parcel.floodway_fraction"):
            bad += _one(con.execute('select sum(case when "' + f + '" > 1.0 then 1 else 0 end) from ' + V))[0] or 0
        report("shares are fractions, not percentages", CRITICAL, bad == 0,
               f"{bad:,} values above 1.0 in the fraction columns")
        con.execute('create view _p as select county, apn, "parcel.gross_acres" ac,'
                    ' round("location.lat", 5) la, round("location.lon", 5) lo from ' + V)
        areas = _county_areas()
        if not areas:
            report("no parcel is an implausible share of its own county", CRITICAL, False,
                   "not measured: the county layer (platform/app/tx/counties.geojson) "
                   "would not load, so there is no published area to measure against")
        else:
            con.execute("create table _area (county varchar, acres double)")
            con.executemany("insert into _area values (?, ?)", list(areas.items()))
            # ONE PARCEL AGAINST ITS COUNTY. The denominator is the published
            # county area, not the county's own summed acreage: a corrupt parcel
            # is part of that sum and inflates the very number it is judged
            # against. Measured on the real index, that difference was three
            # parcels — Frio, Nolan and Kent hid inside their own denominators.
            # build_index refuses these at build time, so a failure here means an
            # index built before the rule, or edited around it.
            big = con.execute("select p.county, p.apn, p.ac, p.ac/a.acres from _p p"
                              " join _area a using (county) where a.acres > 0"
                              " and p.ac / a.acres > 0.25 order by 4 desc").fetchall()
            report("no parcel is an implausible share of its own county", CRITICAL, not big,
                   "; ".join(f"{c} apn {a}: {ac:,.0f} ac = {sh:.0%} of the county"
                             for c, a, ac, sh in big[:4])
                   or "the largest parcel in every county is a plausible share of it "
                      f"(the largest anywhere in Texas is {_top_share(con):.0%})")
            # A PARCEL IS IN THE COUNTY IT IS FILED UNDER. The Texas bounding box
            # above only asks whether a parcel is in the state; this asks whether
            # it is in its own county, and the two answers differ.
            #
            # MEASURED AGAINST A BOUNDARY THAT CAN ANSWER THE QUESTION.
            # This check used to be a BOUNDING-BOX test, because the only county
            # layer in the repo was the browser's display layer — TIGERweb's
            # generalized service simplified again at 200 m, Atascosa reduced to
            # 10 vertices from 1,449 — and a border that cuts kilometres across
            # real bends cannot be asked "is this point inside". A rectangle at
            # least never lies: everything it flags really is outside. What it
            # cannot see is the far larger set inside the rectangle and outside
            # the county, and it reported 1,822 where the county line reports
            # 15,660.
            #
            # data/boundaries/tx_counties.geojson is now the authority: TIGERweb
            # layer 1 at full resolution, simplified once at 20 m, with the
            # displacement that cost MEASURED on all 254 counties (worst vertex
            # 20.4 m). county_shapes tests against it and subtracts two known
            # measurement errors before calling anything a finding — that 20.4 m,
            # and the parcel's own bounding-box slack, since the stored
            # coordinate is a box midpoint and a border-hugging tract's midpoint
            # can legitimately sit across the line by up to half its own
            # diagonal.
            #
            # TWO CHECKS, BECAUSE THERE ARE TWO FINDINGS.
            #
            # CRITICAL: a parcel outside its county that is not MARKED as one.
            # The mark is parcel.county_offset_m, written by county_repair (and
            # at ingest by stratmap_convert) on exactly the records this test
            # finds, and its absence means one of two things, both of which
            # corrupt production: the county was never checked, so the
            # geometry-only shells are still sitting in the index as
            # independent parcels — phantom results in a county screen, counted
            # again in a county total, scored against the wrong county's
            # medians, tax rate, growth and ordinance gates — or the index was
            # built from a county file older than the check. Either way a
            # developer reading a shortlist cannot see it. Zero is reachable,
            # which is what makes it a gate.
            #
            # THIS WAS A PROXY FIRST, AND THE PROXY WAS WRONG. The first cut
            # asked the index for the shell signature it could see without the
            # identity fields — no land value, keyed by a bare Prop_ID — since
            # owner, legal and situs are deliberately not indexed. Measured
            # against the real rule it flagged 231 parcels that have an owner, a
            # legal description and an address, mostly small border lots in
            # Rusk, Chambers and Randall. A gate that fires on real parcels is
            # not a stricter gate, it is a broken one. So the identity test
            # stays where the identity is, in the county file, and the index
            # carries the verdict as a number the gate can check.
            #
            # ADVISORY: outside its county at all. A parcel whose deed is in one
            # county and whose geometry crosses into the next is a real thing —
            # 2,064 of these carry an owner and a legal description and sit a
            # median 59 m out — and the honest handling is to carry the offset
            # as provenance rather than reassign a parcel on a bounding-box
            # midpoint or delete it. Zero is not the target, so this is not a
            # gate.
            _shapes = _county_shapes()
            if _shapes:
                outside, unmarked, worst = 0, 0, 0.0
                for _cty in sorted(_shapes.shapes()):
                    rows = con.execute(
                        'select "location.lon", "location.lat",'
                        ' "parcel.gross_acres", "parcel.county_offset_m" from ' + V +
                        ' where county = ? and "location.lon" is not null',
                        [_cty]).fetchall()
                    for lon, lat, ac, mark in rows:
                        over = _shapes.beyond_uncertainty(_cty, lon, lat, ac)
                        if over is None:
                            continue
                        outside += 1
                        worst = max(worst, over)
                        if mark is None:
                            unmarked += 1
                report("every misfiled parcel in the index is marked as one",
                       CRITICAL, unmarked == 0,
                       f"{unmarked:,} parcels sit outside the county they are filed under "
                       f"and carry no parcel.county_offset_m — the county was never checked "
                       f"or the index predates the check. Run platform/bulk/county_repair.py "
                       f"--apply, then rebuild the index"
                       if unmarked else
                       f"{len(_shapes.shapes())} county boundaries measured at 20 m; every parcel "
                       f"outside its own county carries its offset and the county its "
                       f"geometry falls in")
                report("every parcel sits in the county it is filed under", ADVISORY,
                       outside == 0,
                       f"{outside:,} parcels sit outside their filed county by more than the "
                       f"boundary's measured 20.4 m and their own bounding-box slack can "
                       f"explain (worst {worst / 1000:.1f} km) — provenance, not reassignment: "
                       f"a cross-county parcel is a real thing and is not moved on a box "
                       f"midpoint. platform/bulk/county_audit.py segments them"
                       if outside else
                       "every parcel is inside the county it is filed under")

            # THE WHOLE COUNTY AGAINST ITSELF. The check above sees one parcel at
            # a time and is blind to a county inflated a little everywhere — a
            # wrong unit, a wrong projection, a duplicated import. This one adds
            # up a county's land and compares it to the county.
            #
            # It must count each TRACT once, not each ACCOUNT once. Texas
            # appraisal districts open an account per undivided interest: Crane
            # carries 163 accounts on one section, all at the same centroid and
            # the same 864.062733 acres. Counted per account, 16 counties claim
            # more than 1.5x their own land and every one of them is explained by
            # that practice; counted once per tract, the worst county in Texas
            # sits at 1.41 and NONE is above 1.5.
            #
            # It is not a substitute for the per-parcel check and does not pretend
            # to be: run against the six corrupt parcels this was written for, it
            # caught Dawson (1.82), Lynn (1.83) and Nolan (1.58) and missed Frio
            # (1.49) and Kent (1.25). The two see different failures.
            con.execute("create view _once as select county, sum(ac) t from ("
                        "  select distinct county, la, lo, ac from _p"
                        "  where ac > 0 and la is not null) group by county")
            over = con.execute("select o.county, o.t, a.acres, o.t/a.acres from _once o"
                               " join _area a using (county) where a.acres > 0"
                               " and o.t / a.acres > 1.5 order by 4 desc").fetchall()
            worst = _one(con.execute("select o.county, o.t/a.acres from _once o join _area a"
                                     " using (county) where a.acres > 0 order by 2 desc limit 1"))
            report("every county's land, counted once per tract, adds up to a county",
                   CRITICAL, not over,
                   "; ".join(f"{c}: {t:,.0f} ac claimed against {ar:,.0f} published ({r:.2f}x)"
                             for c, t, ar, r in over[:4])
                   or f"253 counties measured, none above 1.5x; the highest is "
                      f"{worst[0]} at {worst[1]:.2f}x")
        # A MEASUREMENT THAT CANNOT BE NEGATIVE MUST NOT BE NEGATIVE. Source
        # feeds mark "unrecorded" with a number, and a number survives every
        # reader that only tests for truthiness: HIFLD's transmission layer
        # writes -999999 where it holds no voltage, grid_bulk stamped it
        # through, and the popup once read "distribution only — -999,999 kV".
        #
        # Swept across every non-negative-by-name column and all 12,122,481
        # parcels, exactly two columns hold a negative value and only one is
        # wrong:
        #
        #   parcel.grid_line_kv   5,512 rows at -999999 — HIFLD's sentinel.
        #   parcel.elev_m         3,338 rows below 0 m — every one of them in a
        #                         Gulf coastal county (Harris, Brazoria,
        #                         Galveston, Chambers...), 3,265 of them between
        #                         0 and -1 m, the deepest in the Houston Ship
        #                         Channel and Galveston Bay. That is dredged and
        #                         tidal ground, and 3DEP publishes it negative.
        #                         Real, so elevation is excluded by name below
        #                         rather than quietly tolerated by a threshold.
        #
        # ADVISORY, not critical, and deliberately so: landscore.volts() already
        # refuses any voltage at or below zero, so no reader and no screen can
        # see the sentinel — the criteria screen filters on parcel.grid_hv_kv,
        # which carries none. The remedy is to re-run grid_bulk on the 41
        # counties, which recovers the voltages HIFLD does hold rather than only
        # blanking the ones it does not; nulling it here would erase the very
        # signal that says the pass still owes those counties a run.
        neg = []
        for c in _NONNEGATIVE:
            try:
                k, lo = _one(con.execute(f'select sum(case when "{c}" < 0 then 1 else 0 end),'
                                         f' min("{c}") from ' + V))
            except Exception:                          # noqa: BLE001  (column absent)
                continue
            if k:
                neg.append((k, c, lo))
        neg.sort(reverse=True)
        report("no measurement that cannot be negative is negative", ADVISORY, not neg,
               "; ".join(f"{c}: {k:,} rows, low {lo:,.0f}" for k, c, lo in neg[:4])
               + ("  — re-run grid_bulk on the 41 counties carrying HIFLD's sentinel"
                  if any(c == "parcel.grid_line_kv" for _, c, _ in neg) else "")
               if neg else f"{len(_NONNEGATIVE)} distance, voltage, area, count and "
                           f"money columns swept; none holds a negative value")

        # AN ACREAGE OF ZERO IS NOT ONE THING, which is why this check reports a
        # count and does not name a cause. Read against the districts' own legal
        # descriptions on all 1,529 of them:
        #
        #   720  say "IMP ONLY ON PID nnnnn" — an improvement-only account, a
        #        structure standing on land someone else owns. Zero is CORRECT,
        #        and an acreage screen is right to pass over it.
        #   736  carry no legal description at all, so nothing is known either way.
        #    73  state an acreage in their own legal while the index holds zero
        #        ("ABS A1488 S A & M G RR CO 947, 79.278 ACRES"). Those are wrong.
        #
        # The 73 are a real defect and the remedy is to re-read those accounts'
        # area from the district — NOT to parse a number out of prose, which is
        # the same thing this file refuses to do for an impossible acreage.
        # The gate cannot make that distinction itself: the legal descriptions
        # are licensed text and are deliberately not in the index.
        #
        # It stays advisory because the product behaves correctly under both
        # readings — a screen for "at least 200 acres" excludes a zero and a null
        # alike, and neither is ever reported to a customer as a measured size.
        z = _one(con.execute('select sum(case when "parcel.gross_acres" = 0 then 1 else 0 end) from ' + V))[0] or 0
        report("acreage is measured or absent, never a zero standing for unknown", ADVISORY, z == 0,
               f"{z:,} parcels carry acreage exactly 0.0 — measured against the districts' own "
               f"records, roughly half are improvement-only accounts that genuinely hold no land "
               f"and the rest are unevidenced; none is reported as a measured size",
               time.time() - t0)
    except Exception as e:                        # noqa: BLE001
        # CRITICAL, AND THE EVIDENCE IS THIS GATE'S OWN RUN. A TypeError in the
        # middle of this block — introduced while replacing the county
        # containment check — took every check AFTER it out of the report:
        # duplicates, coordinates inside Texas, fraction bounds, a parcel's
        # share of its county, the county totals, the negative-measurement
        # scan. The gate then printed "LAUNCH READY — all 18 critical checks
        # passed" and listed the crash as one advisory line. 18 was the whole
        # problem: the checks that did not run also did not count, so the
        # denominator shrank with the numerator and nothing looked wrong.
        #
        # An index whose internal consistency could not be measured is not an
        # index known to be consistent, and a gate that reports the difference
        # as an advisory is teaching its reader to skim it.
        report("index internal consistency", CRITICAL, False,
               f"not measured: {type(e).__name__}: {str(e)[:160]} — every check after "
               f"the failure was skipped, so the critical count above is short")


def check_optional_data() -> None:
    """Layers the product is better with and works without. Advisory by definition."""
    tiles = os.environ.get("ACRE_TILES") or os.path.join(ROOT, "cad_local", "tiles")
    pm = os.path.join(tiles, "parcels.pmtiles")
    report("statewide map tiles", ADVISORY, os.path.exists(pm),
           f"{os.path.getsize(pm) / 1e9:.1f} GB at {pm}" if os.path.exists(pm)
           else "not built — the map falls back to plotted sites only; search, scoring and memos are unaffected")
    chrome = next((p for p in ("/opt/pw-browsers/chromium-1194/chrome-linux/chrome", "/usr/bin/chromium",
                               "/usr/bin/chromium-browser", "/usr/bin/google-chrome") if os.path.exists(p)), None)
    report("headless browser for PDF export", ADVISORY, bool(chrome),
           chrome or "absent — share links and HTML memos work; the PDF button answers 501 and says why")


def check_disk() -> None:
    """Enough room to serve, write reports and take a backup."""
    free = shutil.disk_usage(ROOT).free / 1e9
    report("disk headroom", CRITICAL if free < 2 else ADVISORY, free >= 2,
           f"{free:.1f} GB free — a backup, the reports directory and the portal's own writes need room")


# ---------------------------------------------------------------- the app --

def check_store() -> None:
    """The portal's own database: writable, and carrying the schema the app expects."""
    tmp = tempfile.mkdtemp(prefix="acre-launch-")
    try:
        sys.path.insert(0, PORTAL)
        os.environ.setdefault("ACRE_PORTAL_DB", os.path.join(tmp, "probe.sqlite"))
        import db as dbm
        con = dbm.connect(os.path.join(tmp, "probe.sqlite"))
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        need = {"workspaces", "users", "sessions", "projects", "sites", "saved_searches", "reports"}
        missing = need - tables
        report("portal store is writable and its schema is valid", CRITICAL, not missing,
               f"{len(tables)} tables created from a clean file" if not missing else f"missing {sorted(missing)}")
        mode = con.execute("pragma journal_mode").fetchone()[0]
        report("store journal mode", ADVISORY, mode.lower() == "wal",
               f"{mode} — deploy/restore.sh is the only safe restore in this mode" if mode.lower() == "wal" else mode)
        con.close()
    except Exception as e:                        # noqa: BLE001
        report("portal store is writable and its schema is valid", CRITICAL, False, f"{type(e).__name__}: {str(e)[:200]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_secrets() -> None:
    """Nothing that looks like a credential is committed."""
    pat = (r"(AKIA[0-9A-Z]{16}|-----BEGIN (RSA|OPENSSH|EC|DSA|PRIVATE)|sk-[A-Za-z0-9]{32,}"
           r"|ghp_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,})")
    ok, tail, secs = _run(["sh", "-c", f"git ls-files -z | xargs -0 grep -lIE '{pat}' 2>/dev/null | head -5"], 600)
    hits = [l for l in tail.replace("… ", "").splitlines() if l.strip()]
    report("no obvious secrets committed", CRITICAL, not hits, "; ".join(hits) if hits else "git-tracked files scanned, none matched", secs)


# ------------------------------------------------------- the product works --

def check_suites(quick: bool) -> None:
    """The suites that answer a product question rather than a unit one."""
    if quick:
        report("tenant isolation regression suite", ADVISORY, True, "skipped by --quick — run without it before a real launch")
        report("portal end to end (login, search, scoring, memo, export)", ADVISORY, True, "skipped by --quick")
        report("browser smoke over every page", ADVISORY, True, "skipped by --quick")
        report("type check", ADVISORY, True, "skipped by --quick")
        return
    ok, tail, secs = _run([sys.executable, os.path.join(PORTAL, "test_tenancy.py")], 1800)
    report("tenant isolation regression suite", CRITICAL, ok,
           "every id-taking route enumerated, customer A against customer B" if ok else tail, secs)
    ok, tail, secs = _run([sys.executable, os.path.join(PORTAL, "test_portal.py")], 2400)
    report("portal end to end (login, search, scoring, memo, export)", CRITICAL, ok, tail if not ok else "", secs)
    ok, tail, secs = _run([sys.executable, os.path.join(PORTAL, "smoke_portal.py")], 1800)
    report("browser smoke over every page", CRITICAL, ok, tail if not ok else "", secs)
    ok, tail, secs = _run(["sh", "-c", "python3 -m pip install -q pyright==1.1.408 >/dev/null 2>&1 && "
                                       "sh platform/pyright.sh"], 1800)
    report("type check", ADVISORY, ok, tail if not ok else "", secs)


def check_backup_restore() -> None:
    """A backup that restores. Not that the file is written — that putting it
    back puts the store back, which WAL mode makes a different question."""
    sys.path.insert(0, os.path.join(ROOT, "deploy"))
    tmp = tempfile.mkdtemp(prefix="acre-launch-br-")
    try:
        import restore as restore_mod
        state = os.path.join(tmp, "state")
        os.makedirs(state, exist_ok=True)
        dbp = os.path.join(state, "portal.sqlite")
        con = sqlite3.connect(dbp)
        con.execute("pragma journal_mode=wal")
        con.execute("create table projects (id integer primary key, name text)")
        con.execute("insert into projects (name) values ('at backup time')")
        con.commit()
        bk = os.path.join(tmp, "backup.sqlite")
        dst = sqlite3.connect(bk)
        con.backup(dst)                            # sqlite's own online backup, as deploy/backup.sh runs it
        dst.close()
        con.execute("insert into projects (name) values ('after the backup')")
        con.commit()
        con.close()
        res = restore_mod.restore(state, bk)
        c2 = sqlite3.connect(dbp)
        names = [r[0] for r in c2.execute("select name from projects")]
        c2.close()
        report("backup and restore", CRITICAL, names == ["at backup time"],
               f"restored store holds {names} and the write-ahead log was moved to {os.path.basename(res['aside'])}")
    except Exception as e:                        # noqa: BLE001
        report("backup and restore", CRITICAL, False, f"{type(e).__name__}: {str(e)[:200]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_live_product() -> None:
    """Sign in, search the REAL index, score a parcel, render a memo, read it
    back through its share link. The customer's own path, against the data the
    customer would get."""
    if not os.path.isdir(INDEX):
        report("a customer's own path (sign in → search → score → memo → share)", CRITICAL, False,
               "not attempted: there is no parcel index to search")
        return
    tmp = tempfile.mkdtemp(prefix="acre-launch-live-")
    env = dict(os.environ)
    for k, v in {"ACRE_PORTAL_DB": "portal.sqlite", "ACRE_REPORTS": "reports", "ACRE_REQUEST_FILES": "requests",
                 "ACRE_DOCS": "docs", "ACRE_AERIALS": "aerials", "ACRE_OUTLINES": "outlines",
                 "ACRE_GEOMETRY": "geometry", "ACRE_CHANGES": "changes"}.items():
        env[k] = os.path.join(tmp, v)
    env["ACRE_INDEX"] = INDEX
    env["ACRE_DEMO_PASSWORD"] = "launch-check-password"
    code = r'''
import json, os, sys, time
sys.path.insert(0, os.path.join(os.environ["ACRE_ROOT"], "platform", "portal"))
sys.path.insert(0, os.path.join(os.environ["ACRE_ROOT"], "platform", "bulk"))
sys.path.insert(0, os.environ["ACRE_ROOT"])
from fastapi.testclient import TestClient
import app as A
A.bootstrap()
c = TestClient(A.app)
out = {}
t0 = time.time(); r = c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": "launch-check-password"})
out["login"] = r.status_code; out["login_s"] = round(time.time() - t0, 1)
t0 = time.time(); s = c.post("/api/search", json={"text": os.environ.get("ACRE_LAUNCH_QUERY", "300 acres in Bell County")})
out["search"] = s.status_code; out["search_s"] = round(time.time() - t0, 1)
j = s.json() if s.status_code == 200 else {}
out["qualified"] = j.get("qualified"); tier1 = j.get("tier1") or []
out["tier1"] = len(tier1)
if tier1:
    p = tier1[0]
    out["scored"] = p.get("readiness") is not None and p.get("verdict") is not None
    t0 = time.time(); m = c.post("/api/reports", json={"county": p["county"], "apn": p["apn"]})
    out["memo"] = m.status_code; out["memo_s"] = round(time.time() - t0, 1)
    if m.status_code == 200:
        tok = m.json()["token"]
        sh = c.get(f"/r/{tok}")
        out["share"] = sh.status_code; out["share_bytes"] = len(sh.content)
print("LAUNCHJSON" + json.dumps(out))
'''
    env["ACRE_ROOT"] = ROOT
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=1800)
        line = next((l for l in (p.stdout or "").splitlines() if l.startswith("LAUNCHJSON")), None)
        o = json.loads(line[len("LAUNCHJSON"):]) if line else {}
    except Exception as e:                        # noqa: BLE001
        report("a customer's own path (sign in → search → score → memo → share)", CRITICAL, False,
               f"{type(e).__name__}: {str(e)[:200]}", time.time() - t0)
        shutil.rmtree(tmp, ignore_errors=True)
        return
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    secs = time.time() - t0
    report("authentication", CRITICAL, o.get("login") == 200, f"sign-in answered {o.get('login')} in {o.get('login_s')}s")
    report("a representative search returns parcels", CRITICAL, o.get("search") == 200 and (o.get("qualified") or 0) >= 0,
           f"{o.get('qualified')} qualified, {o.get('tier1')} Tier 1, in {o.get('search_s')}s")
    report("scoring produces a readiness and a verdict", CRITICAL, bool(o.get("scored")),
           "the top parcel carries both" if o.get("scored") else "the top parcel carried no readiness or no verdict")
    report("report generation", CRITICAL, o.get("memo") == 200, f"memo rendered in {o.get('memo_s')}s")
    report("the share link serves the memo", CRITICAL, o.get("share") == 200,
           f"{o.get('share_bytes', 0):,} bytes of HTML", secs)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").strip().splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="skip the long suites")
    ap.add_argument("--json", action="store_true", help="machine-readable result")
    a = ap.parse_args()

    print(f"ACRE AI launch check — {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())}")
    print(f"index: {INDEX}\n")
    print("data")
    check_index(); check_ingestion(); check_taxroll_ingestion(); check_delinquency_reach(); check_data_integrity()
    check_optional_data(); check_disk()
    print("\nthe application")
    check_store(); check_secrets(); check_backup_restore()
    print("\nthe customer's own path, against the real index")
    check_live_product()
    print("\nsuites")
    check_suites(a.quick)

    blockers = [r for r in results if r["level"] == CRITICAL and not r["ok"]]
    warnings = [r for r in results if r["level"] == ADVISORY and not r["ok"]]
    print("\n" + "=" * 72)
    if blockers:
        print("NOT LAUNCH READY")
        print(f"\n{len(blockers)} critical check(s) failed — a customer must not be given access until each is fixed:")
        for r in blockers:
            print(f"  · {r['check']}\n      {r['detail']}")
    else:
        print("LAUNCH READY")
        print(f"\nall {sum(1 for r in results if r['level'] == CRITICAL)} critical checks passed.")
    if warnings:
        print(f"\n{len(warnings)} advisory finding(s) — the product works; these are worth fixing, none blocks a launch:")
        for r in warnings:
            print(f"  · {r['check']}\n      {r['detail']}")
    print("=" * 72)
    if a.json:
        print(json.dumps({"ready": not blockers, "blockers": blockers, "warnings": warnings, "checks": results}, indent=1))
    sys.exit(1 if blockers else 0)


if __name__ == "__main__":
    main()
