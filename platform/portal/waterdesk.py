"""
waterdesk — the water a tract can count on: the water wells drilled around it
and what the drillers found, and the water available to it from a provider,
an aquifer and the region's plan.

WATER WELLS. TWDB's Submitted Drillers' Reports, two ways:
  locations   the TWDB WellReports map service, asked once per tract and
              cached: tracking number, proposed use, completion date, borehole
              depth, the injurious-water flag, and whether a plugging report
              exists. WellOwner, WellStreet, WellCity and WellZipCode are never
              requested (build_wells.py's rule).
  detail      data/water/sdr_tech/<county>.json.gz (build_sdr_tech.py, the
              SDR full download): the depth to water measured while the well
              was made, the yield test and its kind, the water-bearing strata
              in the driller's words, where water enters the casing.
A report is evidence that somebody drilled there for that use on that date.
It is not proof a well exists or produces today, a level taken while drilling
is not today's level, and a test yield is not a sustained rate. The digitised
record effectively starts in 2000, so a blank is silence, not absence.

AVAILABILITY. The water lines the site page already writes for the parcel
(app.site_payload → sitelines), grouped for a buyer's four questions — who
serves it, what the aquifer allows, what the region plans, what conditions
are now — with each line's own caveats kept whole. None of it is a will-serve
letter, a permit or an allocation to this tract.
"""
from __future__ import annotations
import json, math, os, re, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, "platform", "etl")):
    if p not in sys.path:
        sys.path.insert(0, p)
import landrecords                                                   # noqa: E402

WELLREPORTS = "https://services.twdb.texas.gov/arcgis/rest/services/Public/WellReports/MapServer/0/query"
FIELDS = ("WellReportTrackingNumber,WellType,ProposedUse,DateOfWellCompletion,BoreholeDepthFt,InjuriousWaterQuality,"
          "PluggingReportTrackingNumber,LatitudeDD,LongitudeDD")          # no owner, no address: never asked for
# the uses that supply water; the rest (soil borings, monitor wells, test holes, closed-loop geothermal, injection,
# de-watering) are holes drilled for another purpose and are counted apart, never as evidence of supply
SUPPLY_USES = ("Domestic", "Irrigation", "Stock", "Public Supply", "Industrial", "Rig Supply", "Fracking Supply")
TTL = 30 * 86400

GROUPS = [
    ("service", "Who serves it", ["ccn_release", "water_system", "wastewater_capacity", "pws_sources", "source_water_protection"]),
    ("groundwater", "What the aquifer allows", ["groundwater_planning", "desired_future_conditions", "aquifer_condition", "groundwater_pumpage",
                                                 "entity_pumpage", "recoverable_storage", "brackish_evidence", "brackish_band", "aquifer_geology", "groundwater_model",
                                                 "usgs_groundwater"]),
    ("plan", "What the region plans", ["water_plan", "water_planning_area", "water_use"]),
    ("now", "Conditions now", ["drought", "reservoir", "springs", "gauge", "rainfall", "evaporation"]),
]
SOURCE = {"service": "PUC CCN · TCEQ SDWIS · EPA NPDES", "groundwater": "TWDB GAM / MAG · GWDB · BRACS · USGS",
          "plan": "TWDB State Water Plan · Water Use Survey", "now": "US Drought Monitor · TWDB · USGS · PRISM"}


def _query(bbox) -> list[dict]:
    q = {"where": "1=1", "geometry": f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}", "geometryType": "esriGeometryEnvelope",
         "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": FIELDS, "returnGeometry": "false",
         "orderByFields": "ObjectId", "f": "json"}
    out, off = [], 0
    while True:
        url = WELLREPORTS + "?" + urllib.parse.urlencode(sorted({**q, "resultOffset": off, "resultRecordCount": 2000}.items()))
        hit = landrecords._read_cache("twdb", url, TTL)
        if hit is None:
            last = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": landrecords.UA})
                    with urllib.request.urlopen(req, timeout=90, context=landrecords._ctx()) as r:
                        hit = json.loads(r.read().decode("utf-8", "replace"))
                    if "error" in hit:
                        raise RuntimeError(str(hit["error"])[:200])
                    landrecords._write_cache("twdb", url, hit)
                    break
                except Exception as e:                              # noqa: BLE001
                    last, hit = e, None
                    time.sleep(2.0 * 2 ** attempt)
            if hit is None:
                raise RuntimeError(f"TWDB well reports did not answer: {last}")
        feats = hit.get("features") or []
        out += [f.get("attributes") or {} for f in feats]
        if len(feats) < 2000:
            return out
        off += 2000


def _detail(tn: str, lat: float, lon: float, county: str):
    """The SDR technical record for one report, from whichever county shard filed it."""
    import sdrwell
    for name in sdrwell._candidates(lat, lon, 500.0, county):
        _, _, wells = sdrwell._shard(name)
        rec = wells.get(str(tn))
        if rec:
            return rec
    return None


def _level(rec) -> tuple:
    rows = [r for r in (rec or {}).get("levels") or [] if r.get("ft") is not None]
    if not rows:
        return None, None
    r = sorted(rows, key=lambda r: r.get("date") or "")[-1]
    return r["ft"], r.get("date")


def _yield(rec) -> tuple:
    """The report's first yield figure, its kind, and whether it is a pumping test with an exact number."""
    for t in (rec or {}).get("tests") or []:
        form = t.get("form") or ""
        if form == "range" and t.get("gpm_low") is not None:
            return (t["gpm_low"] + t["gpm_high"]) / 2.0, t.get("type") or "Unknown", False
        if t.get("gpm") is not None:
            return float(t["gpm"]), t.get("type") or "Unknown", t.get("type") == "Pump" and form == "number"
    return None, None, False


def _strata(rec) -> str | None:
    rows = [r for r in (rec or {}).get("strata") or [] if r.get("top_ft") is not None or r.get("water")]
    if not rows:
        return None
    bits = []
    for r in rows[:2]:
        d = (f"{r['top_ft']:,.0f}–{r['bottom_ft']:,.0f} ft" if r.get("top_ft") is not None and r.get("bottom_ft") is not None
             else f"from {r['top_ft']:,.0f} ft" if r.get("top_ft") is not None else "")
        bits.append((d + (f' "{r["water"]}"' if r.get("water") else "")).strip())
    return "; ".join(b for b in bits if b) or None


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def water_wells(county: str, apn: str, radius_mi: float = 2.0) -> dict:
    t = landrecords.tract(county, apn)
    if not t or not t.get("rings"):
        return {"wells": [], "why": "no boundary held for this tract"}
    from shapely.geometry import Point
    fr = landrecords.Frame(t["lon"], t["lat"])
    tg = fr.poly(t["rings"])
    if tg is None:
        return {"wells": [], "why": "the tract's boundary has no area"}
    rad = radius_mi * landrecords.MILE_M
    rows, others = [], {}
    for a in _query(landrecords._bbox(t["rings"], rad)):
        lat, lon = a.get("LatitudeDD"), a.get("LongitudeDD")
        if lat is None or lon is None:
            continue
        pt = Point(*fr.xy(lon, lat))
        d = 0.0 if tg.contains(pt) else tg.distance(pt)
        if d > rad:
            continue
        use = (a.get("ProposedUse") or "").strip() or "Unstated"
        if use not in SUPPLY_USES:
            others[use] = others.get(use, 0) + 1
            continue
        tn = str(a.get("WellReportTrackingNumber") or "")
        rec = _detail(tn, lat, lon, county)
        lvl, lvl_date = _level(rec)
        gpm, test, pump = _yield(rec)
        ms = a.get("DateOfWellCompletion")
        rows.append({"report": tn, "use": use, "lat": lat, "lon": lon, "on_tract": d == 0.0, "dist_m": round(d), "dist_mi": round(d / landrecords.MILE_M, 2),
                     "completed": time.strftime("%Y-%m-%d", time.gmtime(ms / 1000)) if isinstance(ms, (int, float)) else None,
                     "depth_ft": a.get("BoreholeDepthFt"), "level_ft": lvl, "level_date": lvl_date, "yield_gpm": gpm, "test": test,
                     "pump_test": pump, "strata": _strata(rec), "plugged": bool(a.get("PluggingReportTrackingNumber")),
                     "injurious": (a.get("InjuriousWaterQuality") or "").lower() == "yes", "detail": bool(rec)})
    rows.sort(key=lambda r: (not r["on_tract"], r["dist_m"]))
    by_use: dict = {}
    for r in rows:
        by_use[r["use"]] = by_use.get(r["use"], 0) + 1
    ylds = [r["yield_gpm"] for r in rows if r["yield_gpm"] is not None]
    years = sorted(int(r["completed"][:4]) for r in rows if r.get("completed"))
    summary = {"supply_wells": len(rows), "on_tract": sum(1 for r in rows if r["on_tract"]), "by_use": by_use,
               "median_depth_ft": _median([r["depth_ft"] for r in rows if r.get("depth_ft")]),
               "median_level_ft": _median([r["level_ft"] for r in rows]), "with_level": sum(1 for r in rows if r["level_ft"] is not None),
               "median_yield_gpm": _median(ylds), "with_yield": len(ylds), "max_yield_gpm": max(ylds) if ylds else None,
               "pump_tests": sum(1 for r in rows if r["pump_test"]), "plugged": sum(1 for r in rows if r["plugged"]),
               "injurious": sum(1 for r in rows if r["injurious"]), "first_year": years[0] if years else None, "last_year": years[-1] if years else None,
               "other_holes": others, "other_holes_n": sum(others.values())}
    return {"wells": rows, "summary": summary, "radius_mi": radius_mi,
            "basis": ("Supply wells only: domestic, irrigation, stock, public supply, industrial and rig supply. A driller's report says somebody "
                      "drilled there for that use on that date; the depth to water was measured while the well was made, not today, and a test "
                      "yield is what that well gave during that test, not a sustained rate or what a new well would make. The digitised record "
                      "starts about 2000, so an older well is not here: a blank is silence, not the absence of water."),
            "source": "TWDB Submitted Drillers' Reports (WellReports map service; SDR full download for levels, tests and strata)"}


def availability(lines: dict, rec: dict) -> dict:
    """The site page's water lines, grouped, each cut to its first sentence for the card with the whole line kept."""
    groups = []
    for key, title, names in GROUPS:
        items = []
        for n in names:
            v = (lines or {}).get(n)
            if not v:
                continue
            text = re.sub(r"\*\*", "", str(v))
            head = re.split(r"\s+—\s+|(?<=[a-z0-9\)]\.)\s+(?=[A-Z])", text, maxsplit=1)[0]   # the claim, before its caveat
            # but not without a caveat that takes the claim back: where the aquifer condition calls its median the
            # middle of a disagreement, the card's closed head said "4 wells with a fitted record show that the depth
            # to water has GROWN by a median 0.03 ft/yr" of wells 2 falling and 2 rising. It says they disagree, early
            # enough to stand in the 200 characters the card shows (2026-12-19)
            if "rather than a trend" in text and "rather than a trend" not in head:
                head = re.sub(r" show that the depth to water has (GROWN|SHRUNK) by a median ",
                              r" disagree, and their median, the depth to water \1 by ", head)
                head += ", is the middle of a disagreement rather than a trend"
            items.append({"key": n, "head": head[:420] + ("…" if len(head) > 420 else ""), "text": text})
        if items:
            groups.append({"key": key, "title": title, "source": SOURCE[key], "items": items})
    provider = {"water_ccn": rec.get("parcel.water_ccn"), "water_ccn_share": rec.get("parcel.water_ccn_share"),
                "sewer_ccn": rec.get("parcel.sewer_ccn"), "sewer_ccn_share": rec.get("parcel.sewer_ccn_share"),
                "existing_well": rec.get("parcel.existing_well"), "area_supply_well_count": rec.get("parcel.area_supply_well_count"),
                "area_well_median_depth_ft": rec.get("parcel.area_well_median_depth_ft")}
    return {"groups": groups, "provider": provider,
            "note": "Public records about the area, the county and the region. None is a will-serve letter, a permit or water allocated to this tract."}
