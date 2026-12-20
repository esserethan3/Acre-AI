"""Where completion water comes from: what FracFocus 4.0 disclosures file about it, the planned demand set out in
that mix as an estimate, and the water sources held round a scene, each kind kept apart (brief section 18).

FILED. FracFocus 4.0 added a water-source table to a disclosure: each category in FracFocus's own words
("Produced Water", "Groundwater, < 1000TDS" and the rest) with its percent of the job's water, as filed
(data/water/fracfocus_tx.json.gz, its "sources"). Read here for every job within NEAR_MI of the scene's centre and
for every job in the scene's county, by the year the job ended: the jobs with base water reported, how many file a
table, and each category's share of the base water those tables cover, weighted by each job's water. A job that
files no table is counted apart: its water's source is unknown, never taken as fresh water. A table that does not
total 100% is kept as filed; what it leaves out is shown as not stated. The table has no category for recycled
water, so none is separated here.

ESTIMATED. The planned demand within NEAR_MI of the centre (the water alerts' construction: horizontal permits with
no completion on file, at the area's reported water a perforated foot) set out in the shares the county's tables
report for the newest full year: an illustration of that mix, labelled so, beside the share of that year's jobs
that filed no table. Not a forecast of what an operator will use or buy, and not a demand for fresh water.

ROUND THE SCENE, each kind apart and by number only (never a holder's, permittee's or applicant's name), from the
stores the parcel site lines read (platform/etl):

    operator numbers   the numbers on the county's bores (the operator store's map of each bore to the number it is
                       on now, or was last), by what their bores' FracFocus tables file: numbers only, never a name
    supply wells       TWDB drillers' reports filed for rig supply and fracking supply within 5 mi (oilfieldsupply)
    produced water     disposal wells within 5 mi reporting daily injection to the Commission through TexNet: what
                       was disposed of nearby, never water on offer (texnetinjection)
    reclaimed water    TCEQ-mapped permitted wastewater outfalls within OUTFALL_MI and what each reported discharging
                       (EPA ECHO discharge monitoring reports): a discharge, not a supply; no register of Chapter 210
                       reuse authorisations is held (outfalls, dmrflow)
    applications       pending applications to discharge treated produced water within 50 mi (producedwaterpermits)
    a published charge University Lands' Rate and Damage Schedule for water from its own land (ulwater)
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import math
import os
import sys
import threading

from . import alerts as AL, geodesy, units

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ETL = os.path.join(os.path.dirname(HERE), "etl")
FF_PATH = os.path.join(ROOT, "data", "water", "fracfocus_tx.json.gz")
NEAR_MI = 6.0
TOP_OPERATORS = 15
OUTFALL_MI = 25.0
MI_FT = 5280.0
M_PER_MI = 1609.344
GAL_PER_BBL = units.GAL_PER_BBL
FRESH_MARK = "< 1000TDS"
NOT_STATED = "not stated in the table"
CSV_COLS = ("scope", "year", "jobs_with_water", "with_table", "base_water_gal", "table_gal", "category", "pct",
            "gal")
IS_NOT = ("Filed shares are what the disclosures that carry a table say of their own jobs; a job with no table is "
          "unknown, not fresh. The split of planned demand is an illustration in the newest full year's filed mix, "
          "not a forecast. The sources round the property are records of what was drilled, disposed of, discharged "
          "or applied for: none is a supply, a price paid, a contract or water available to anyone")

_FF: dict | None = None
_FF_LOCK = threading.Lock()
_CACHE: dict = {}
_LOCK = threading.Lock()


def _ff() -> dict:
    """The FracFocus store's jobs that report base water, cut to what this module reads: (county, year, lat, lon,
    gallons, sources or None, API number of ten digits)."""
    global _FF
    with _FF_LOCK:
        if _FF is None:
            with gzip.open(FF_PATH, "rt", encoding="utf-8") as fh:
                d = json.load(fh)
            ix = {f: i for i, f in enumerate(d["meta"]["fields"])}
            jobs = []
            for j in d["jobs"]:
                gal = j[ix["water_gal"]]
                end = str(j[ix["job_end"]] or j[ix["job_start"]] or "")
                if not gal or gal <= 0 or len(end) < 4 or not end[:4].isdigit():
                    continue
                jobs.append((j[ix["county"]], int(end[:4]), j[ix["lat"]], j[ix["lon"]], float(gal),
                             j[ix["sources"]] or None, str(j[ix["api10"]] or "")))
            m = d["meta"]
            _FF = {"jobs": jobs, "meta": {"as_of": m.get("as_of"), "retrieved": m.get("retrieved"),
                                          "credit": m.get("credit"), "sources_rule": m.get("sources_rule")}}
    return _FF


def mix(jobs: list) -> dict:
    """The filed source shares over jobs: each category's share of the base water the tables cover."""
    tabled = [j for j in jobs if j[5]]
    gal_t = sum(j[4] for j in tabled)
    cats: dict[str, float] = {}
    short = 0.0
    over = 0
    for j in tabled:
        total = 0.0
        for cat, pct in j[5]:
            if pct is None:
                continue
            total += float(pct)
            cats[str(cat)] = cats.get(str(cat), 0.0) + j[4] * float(pct) / 100.0
        if total < 99.5:
            short += j[4] * (100.0 - total) / 100.0
        elif total > 100.5:
            over += 1
    if short:
        cats[NOT_STATED] = short
    shares = [{"category": k, "pct": round(100.0 * v / gal_t, 1), "gal": round(v)}
              for k, v in sorted(cats.items(), key=lambda kv: (kv[0] == NOT_STATED, -kv[1]))] if gal_t else []
    return {"jobs": len(jobs), "with_table": len(tabled), "base_water_gal": round(sum(j[4] for j in jobs)),
            "table_gal": round(gal_t), "shares": shares, "tables_over_100": over}


def fresh_pct(m: dict) -> float | None:
    """The share the tables class as under 1,000 mg/L TDS (groundwater, surface water or other, as filed)."""
    if not m.get("table_gal"):
        return None
    return round(100.0 * sum(s["gal"] for s in m["shares"] if FRESH_MARK in s["category"]) / m["table_gal"], 1)


def _compass(x: float, y: float) -> str:
    a = math.degrees(math.atan2(x, y)) % 360.0
    return ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((a + 22.5) // 45) % 8]


def filed(sc: dict) -> dict:
    """The filed mix by year for the scene's county, and for the jobs within NEAR_MI of its centre."""
    ff = _ff()
    county = (sc.get("property") or {}).get("county")
    fr = sc["frame"]
    frame = geodesy.Frame(fr["lat0"], fr["lon0"])
    dlat = NEAR_MI / 69.0
    dlon = NEAR_MI / (69.0 * math.cos(math.radians(fr["lat0"])))
    near = []
    for j in ff["jobs"]:
        if j[2] is None or j[3] is None or abs(j[2] - fr["lat0"]) > dlat or abs(j[3] - fr["lon0"]) > dlon:
            continue
        x, y = frame.to_local(j[3], j[2])
        if math.hypot(x, y) <= NEAR_MI * MI_FT:
            near.append(j)
    in_county = [j for j in ff["jobs"] if county and j[0] == county]
    first = min((j[1] for j in in_county if j[5]), default=None)
    as_of = str(ff["meta"].get("as_of") or "")
    full = int(as_of[:4]) - 1 if as_of[:4].isdigit() else None
    years = sorted({j[1] for j in in_county if first is not None and j[1] >= first}, reverse=True)
    by_year = [dict(mix([j for j in in_county if j[1] == y]), year=y, full=bool(full and y <= full))
               for y in years]
    near_years = sorted({j[1] for j in near if first is not None and j[1] >= first}, reverse=True)
    return {
        "county": county, "near_mi": NEAR_MI, "as_of": as_of, "newest_full_year": full, "first_table_year": first,
        "county_by_year": by_year,
        "near_all": mix([j for j in near if first is not None and j[1] >= first]),
        "near_by_year": [dict(mix([j for j in near if j[1] == y]), year=y, full=bool(full and y <= full))
                         for y in near_years],
        "source": ("FracFocus Chemical Disclosure Registry, its 4.0 water-source tables, as held in "
                   "data/water/fracfocus_tx.json.gz, retrieved " + str(ff["meta"].get("retrieved") or "")),
        "rule": ff["meta"].get("sources_rule"),
    }


def planned_split(sc: dict, f: dict) -> dict:
    """The planned demand within NEAR_MI set out in the newest full year's filed county mix: an illustration."""
    fr = sc["frame"]
    ev = AL.evaluate(AL.check_inputs({"label": "the property", "lat": fr["lat0"], "lon": fr["lon0"],
                                      "max_miles": NEAR_MI}))
    dem = ev.get("demand_bbl")
    year = next((r for r in f["county_by_year"] if r["year"] == f["newest_full_year"]), None)
    out = {"permits": ev["count"], "since": ev["since"], "demand_bbl": dem, "year": f["newest_full_year"],
           "said_as": "Estimated: the planned demand in the shares that year's filed tables report; not a forecast"}
    if not dem or not year or not year["with_table"]:
        out["why"] = ("no planned demand within the radius" if not dem else
                      "no filed table in the county for the newest full year")
        out["rows"] = []
        return out
    tg = year["table_gal"]
    out["rows"] = [{"category": s["category"], "pct": s["pct"],
                    **{k: round(dem[k] * s["gal"] / tg) for k in ("low", "median", "high")}}
                   for s in year["shares"]]
    fresh = sum(s["gal"] for s in year["shares"] if FRESH_MARK in s["category"]) / tg
    out["fresh_pct"] = fresh_pct(year)
    out["fresh_bbl"] = {k: round(dem[k] * fresh) for k in ("low", "median", "high")}
    out["year_jobs"] = year["jobs"]
    out["year_with_table"] = year["with_table"]
    out["unknown_jobs_pct"] = round(100.0 * (year["jobs"] - year["with_table"]) / year["jobs"], 1)
    return out


def county_operators(sc: dict, f: dict, top: int = TOP_OPERATORS) -> dict:
    """The operator numbers on the county's bores with FracFocus jobs since the county's first filed table, by what
    those jobs' tables file. A job goes with the number its bore is on now, or was on last; a number may not have
    completed a bore it operates now. Numbers only."""
    from . import operators as OP

    p = sc.get("property") or {}
    fips, county = str(p.get("fips") or ""), p.get("county")
    first = f.get("first_table_year")
    if not (len(fips) == 5 and fips.startswith("48") and county and first):
        return {"held": False, "why": "no county with a filed table is on file for this place"}
    cc = fips[2:]
    bm = OP.bores(cc)
    now, last = bm.get("now") or {}, bm.get("last") or {}
    if not (now or last):
        return {"held": False, "why": "the operator store holds no bores for the county"}
    by: dict[str, list] = {}
    unmatched = 0
    for j in _ff()["jobs"]:
        if j[0] != county or j[1] < first or len(j[6]) != 10:
            continue
        no = now.get(j[6][2:]) or last.get(j[6][2:])
        if not no:
            unmatched += 1
            continue
        by.setdefault(no, []).append(j)
    rows = []
    for no, js in by.items():
        m = mix(js)
        share = {s["category"]: s["pct"] for s in m["shares"]}
        try:
            act, known = ((OP.profile(no).get("counties") or {}).get(cc) or {}).get("bores_active"), True
        except LookupError:
            act, known = None, False
        rows.append({"operator": no, "in_index": known, "jobs": m["jobs"], "with_table": m["with_table"],
                     "table_gal": m["table_gal"],
                     "produced_pct": share.get("Produced Water", 0.0) if m["with_table"] else None,
                     "fresh_pct": fresh_pct(m), "shares": m["shares"], "active_bores_in_county": act})
    rows.sort(key=lambda r: (-r["table_gal"], -r["jobs"], r["operator"]))
    return {"held": True, "county": county, "since": first, "operators": len(rows),
            "with_table": sum(1 for r in rows if r["with_table"]), "jobs_unmatched": unmatched,
            "rows": rows[:top],
            "basis": "The jobs on the bores each number is on now, or was on last, in the operator store; each "
                     "table weighed by its job's water",
            "is_not": "A number may not have completed a bore it operates now, and a share is what its jobs' "
                      "tables filed: not what it will use or buy, and not a contract or a customer. Numbers only"}


def _etl():
    if ETL not in sys.path:
        sys.path.append(ETL)
    import dmrflow as DM
    import oilfieldsupply as OS
    import outfalls as OF
    import producedwaterpermits as PW
    import texnetinjection as TX
    import ulwater as UL

    return OS, TX, OF, DM, PW, UL


def _mi(m: float | None) -> float | None:
    return None if m is None else round(m / M_PER_MI, 2)


def round_scene(sc: dict) -> dict:
    """The water sources held round the scene's centre, each kind apart, by number only."""
    fr = sc["frame"]
    lat, lon = fr["lat0"], fr["lon0"]
    frame = geodesy.Frame(lat, lon)
    OS, TX, OF, DM, PW, UL = _etl()
    out: dict = {}
    n = OS.nearby(lat, lon)
    out["supply_wells"] = None if not (n and n.get("n")) else {
        "within_mi": _mi(n["searched_m"]), "reports": n["n"],
        "rig_supply": (n.get("by_use") or {}).get("rig", 0), "fracking_supply": (n.get("by_use") or {}).get("frac", 0),
        "within_1mi": n.get("within_1mi"), "within_2mi": n.get("within_2mi"),
        "nearest_mi": _mi((n.get("nearest") or {}).get("m")), "first_year": n.get("first_year"),
        "last_year": n.get("last_year"), "median_depth_ft": n.get("median_depth_ft"), "plugged": n.get("plugged"),
        "levels": n.get("levels"), "median_level_ft": n.get("median_level_ft"), "tests": n.get("tests"),
        "median_gpm": n.get("median_gpm"),
        "source": "TWDB Submitted Drillers' Reports, proposed use Rig Supply and Fracking Supply, read "
                  + str(OS.meta().get("retrieved") or ""),
        "is_not": "A driller's report says someone drilled for that use on that date: not a well producing today, "
                  "a sale, a contract or water available; a test yield is what a hole gave during its test"}
    t = TX.nearby(lat, lon)
    tm = TX.meta() or {}
    after = (tm.get("after_window") or {}).get("by_month") or []
    out["produced_water"] = None if not (t and t.get("n")) else {
        "within_mi": 5.0, "wells": t["n"], "reported": t["reported"], "with_volume": t["injected"],
        "bbl": round(t["bbl"]), "window": tm.get("window"),
        "months_since": [{"month": a.get("month"), "bbl": round(v), "wells_in_pct": round(100 * a["share"])}
                         for a, v in zip(after, t.get("so_far") or []) if a.get("share") is not None],
        "source": "TexNet Injection Volume Reporting Tool, read " + str(tm.get("retrieved") or ""),
        "is_not": "What operators reported injecting, which TexNet does not verify: produced water disposed of "
                  "nearby, not water on offer, a capacity or a permit; a well missing from TexNet is not a well "
                  "that does not inject"}
    rows = []
    for o, m in OF.within_radius(lat, lon, OUTFALL_MI * M_PER_MI):
        x, y = frame.to_local(o["lon"], o["lat"])
        f = DM.flows(o.get("npdes"), o.get("outfall")) or {}
        avg, mx = f.get("avg") or {}, f.get("max") or {}
        mgd = avg.get("mean_mgd")
        rows.append({"permit": o.get("permit"), "outfall": o.get("outfall"), "npdes": o.get("npdes"),
                     "distance_mi": _mi(m), "bearing": _compass(x, y), "fiscal_year": f.get("headline_fiscal_year"),
                     "periods": avg.get("periods"), "mean_mgd": mgd,
                     "mean_bbl_per_day": None if mgd is None else round(mgd * 1e6 / GAL_PER_BBL),
                     "low_mgd": avg.get("low_mgd"), "high_mgd": avg.get("high_mgd"),
                     "highest_max_mgd": mx.get("highest_mgd")})
    out["reclaimed_water"] = {
        "within_mi": OUTFALL_MI, "outfalls": rows,
        "with_reported_flow": sum(1 for r in rows if r["mean_mgd"] is not None),
        "source": "TCEQ's mapped permitted outfalls, read " + str(OF.meta().get("retrieved") or "")
                  + "; EPA ECHO discharge monitoring reports, read " + str(DM.meta().get("retrieved") or ""),
        "is_not": "A reported discharge is what a permittee told its regulator: not plant capacity, spare capacity, "
                  "a will-serve or water anyone has agreed to supply; no register of Chapter 210 reuse "
                  "authorisations is held, so none is shown"}
    apps = []
    for item in PW.nearby(lat, lon):
        no, p, m = item[0], item[1], item[-1]
        apps.append({"authorization": no, "county": p.get("county"), "distance_mi": _mi(m),
                     "first_notice": p.get("first_notice"), "second_notice": p.get("second_notice"),
                     "public_meeting": p.get("public_meeting")})
    out["discharge_applications"] = {
        "within_mi": round(PW.RADIUS_M / M_PER_MI), "applications": apps,
        "source": "TCEQ's pending TPDES applications, confirmed from each application's own notice package",
        "is_not": "An application is not a permit and a pending permit is not a discharge"}
    u = UL.near(lat, lon)
    d = UL._load()
    if u and d.get("rates"):
        p = u.get("inside") or u.get("nearest") or {}
        out["published_charge"] = {
            "block": p.get("BLOCK"), "section": p.get("SECTION"), "county": p.get("COUNTY"),
            "inside": bool(u.get("inside")), "distance_mi": None if u.get("inside") else _mi(p.get("distance_m")),
            "sections_within_25mi": u.get("within"),
            "charges": UL.charges(d["rates"], (d.get("meta") or {}).get("published")),
            "is_not": "University Lands' charges for its own land: not a market price, not what water from this "
                      "property would fetch, and not what any other owner charges"}
    else:
        out["published_charge"] = None
    return out


def for_scene(sc: dict) -> dict:
    key = (sc["property"]["pid"], sc.get("built"))
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
    f = filed(sc)
    d = {"filed": f, "planned": planned_split(sc, f), "operators": county_operators(sc, f),
         "round": round_scene(sc), "is_not": IS_NOT}
    with _LOCK:
        _CACHE[key] = d
    return d


def csv_text(d: dict) -> str:
    """The filed mix only (reported): a row per scope, year and category."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLS)
    f = d["filed"]
    scopes = [("county", r) for r in f["county_by_year"]] + [(f"within {f['near_mi']:g} mi", r)
                                                             for r in f["near_by_year"]]
    for scope, r in scopes:
        if not r["shares"]:
            w.writerow([scope, r["year"], r["jobs"], r["with_table"], r["base_water_gal"], r["table_gal"], "", "",
                        ""])
        for s in r["shares"]:
            w.writerow([scope, r["year"], r["jobs"], r["with_table"], r["base_water_gal"], r["table_gal"],
                        s["category"], s["pct"], s["gal"]])
    return buf.getvalue()
