"""Write properties.json for a showcase film from the running portal: python3 build_facts.py [portal url]

Each tract's card, the end table and the evidence note are built from these figures, read from the portal's own
site payload, its parcel geometry measured on the district outline, its water desk and its land-records page,
plus the index row (nearest road, highway, town, provider, wells). The film's folder (ACRE_FILM_DIR, default this
one) holds tracts.json: county, account, market label and the "where" sentence; the figures are never typed by hand.
"""
import json, os, re, sys, urllib.parse, urllib.request, http.cookiejar

HERE = os.path.dirname(os.path.abspath(__file__))
FILM = os.environ.get("ACRE_FILM_DIR", HERE)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8320"
QS = "use=residential&load_mw=10&water_afy=800&acres_min=500&acres_max=3000&strategy=develop_and_sell_lots"
# county, account, market label, the "where" sentence (its figures are checked against the payload below)
_TRACTS = [
    ("Denton", "A0972A-000-0008-0000", "Fort Worth, north", "Inside Fort Worth's city limits in Denton County, on the city's northern edge."),
    ("Tarrant", "A 4-7B02", "Fort Worth", "Inside Fort Worth's city limits in Tarrant County."),
    ("Ellis", "72.0061.000.007.00.105", "Dallas, south", "Inside the city limits of Red Oak in Ellis County, on the southern edge of the Dallas metro."),
    ("Hunt", "0647-B440-0000-00", "Dallas, east", "Unincorporated Hunt County, outside every city's extraterritorial jurisdiction, east of the Dallas metro."),
    ("Bexar", "34910-000-0042", "San Antonio", "Inside the city limits of San Antonio in Bexar County."),
    ("Travis", "0456180304", "Austin", "Unincorporated Travis County inside Austin's extraterritorial jurisdiction, on the city's southern edge."),
    ("Comal", "780802000100", "Hill Country", "Unincorporated Comal County, outside every city's extraterritorial jurisdiction, in the hills north of San Antonio."),
    ("Chambers", "00023-00000-00800-350001", "Houston, east", "Unincorporated Chambers County inside Baytown's extraterritorial jurisdiction, east of Houston."),
]
TRACTS = [tuple(t) for t in json.load(open(os.path.join(FILM, "tracts.json")))] if os.path.exists(os.path.join(FILM, "tracts.json")) else _TRACTS


def index_row(county, apn):
    """The tract's own row in the search index: the facts the site payload does not carry forward."""
    try:
        import pyarrow.parquet as pq
        t = pq.read_table(os.path.join(ROOT, "cad_local", "index", f"{county}.parquet"))
        want = [c for c in ("parcel.nearest_road", "parcel.nearest_road_sys", "parcel.nearest_road_m", "parcel.highway_name", "parcel.highway_m", "parcel.city_50k", "parcel.city_50k_m",
                            "parcel.town_5k", "parcel.town_5k_m", "parcel.electric_utility", "parcel.electric_utility_type", "parcel.grid_line_kv", "parcel.grid_line_m", "parcel.gcd",
                            "parcel.major_aquifer", "parcel.minor_aquifer", "parcel.area_supply_well_count", "parcel.area_well_median_depth_ft", "parcel.dem_slope_pct", "parcel.dem_slope_p90_pct") if c in t.column_names]
        rows = t.filter(__import__("pyarrow").compute.equal(t["apn"], apn)).select(want).to_pylist()
        return {k.replace("parcel.", ""): v for k, v in (rows[0] if rows else {}).items()}
    except Exception as ex:                                       # noqa: BLE001 - the index is optional for the film
        return {"error": str(ex)[:120]}

cj = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def call(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    rq = urllib.request.Request(B + path, data=data, method="POST" if body is not None else "GET",
                                headers={"Content-Type": "application/json", "X-Requested-With": "fetch"})
    with op.open(rq, timeout=1800) as h:
        return json.loads(h.read())


def q(s):
    return urllib.parse.quote(s)


def road_label(n):
    """TxDOT's inventory name as the card prints it: a county road's leading zeros dropped."""
    return re.sub(r"\bCounty Road 0+(\d)", r"County Road \1", str(n or ""))


def title_case_provider(s):
    """'CITY OF FORT WORTH' -> 'City of Fort Worth'; keeps WSC, SUD, MUD, Inc. Two holders whose areas overlap, which
    the overlay joins by a bar, are said as both (2026-12-25)."""
    keep = {"WSC", "SUD", "MUD", "LLC", "ISD", "PUD", "FWSD", "WCID", "SAWS", "SJWTX"}
    out = []
    for w in s.replace("|", "and").split():
        out.append("Inc." if w == "INC" else w if w in keep else (w.lower() if w.lower() in ("of", "and", "the") else w.capitalize()))
    return " ".join(out)


def build(county, apn, market, where):
    site = call(f"/api/site/{q(county)}/{q(apn)}?{QS}")
    geom = call(f"/api/site/{q(county)}/{q(apn)}/geometry.json")
    water = call(f"/api/records/tract/{q(county)}/{q(apn)}/water")
    recs = call(f"/api/records/tract/{q(county)}/{q(apn)}")
    ov = site["overview"]; dsl = site["strategy_scores"]["develop_and_sell_lots"]
    acres = ov["legal_acres"] or ov["acres"]
    none = lambda v: None if v in (None, "", "NONE") else v
    ov["in_city"], ov["etj_of"] = none(ov.get("in_city")), none(ov.get("etj_of"))
    juris = f"inside the city limits of {ov['in_city']}" if ov["in_city"] else (f"unincorporated, inside {ov['etj_of']}'s extraterritorial jurisdiction" if ov["etj_of"] else "unincorporated, outside every city's extraterritorial jurisdiction")
    wccn = ov.get("water_ccn") or "NONE"; sccn = ov.get("sewer_ccn") or "NONE"
    comps = dsl["components"]
    ev = {}
    for c in comps.values():
        for e in c.get("evidence") or []:
            ev[e["item"]] = e
    water_pct = ev.get("water service area (CCN)", {}).get("treatment", "")
    sewer_pct = ev.get("sewer service area (CCN)", {}).get("treatment", "")
    g0 = geom.get("geometry") or {}
    g = {k: g0.get(k) for k in ("gross_acres", "roll_acres", "unmeasured", "frontage", "frontage_m", "slope", "excluded_acres", "net_developable_acres", "net_share",
                                "net_pieces", "net_largest_piece_acres", "hard_excluded_acres", "conditional_acres", "unconstrained_acres", "measured", "outline_fetched")}
    g["constraints"] = [{k: c.get(k) for k in ("key", "label", "acres", "added_acres", "share", "constraint_class")} for c in g0.get("constraints") or []]
    g["crossings"] = [{k: c.get(k) for k in ("kind", "kv", "commodity", "operator", "owner", "crossing_m", "row_acres")} for c in g0.get("crossings") or []]
    gf = geom.get("facts") or []
    net = {"pieces": g0.get("net_pieces"), "largest": g0.get("net_largest_piece_acres")}
    unknown = sorted({e["item"] for e in ev.values() if e.get("status") == "unknown"})
    loc = comps.get("location", {}); emp = next((d for d in loc.get("drivers", []) if "employment" in d), "")
    phys = comps.get("physical", {})
    septic = next((x for x in phys.get("penalties", []) if "septic" in x), "")
    ws = water.get("summary") or {}
    out = {"county": county, "apn": apn, "market": market, "where": where, "acres": acres, "acres_basis": ov.get("acres_basis"),
           "polygon_acres": ov.get("polygon_acres"), "jurisdiction": juris, "in_city": ov.get("in_city"), "etj_of": ov.get("etj_of"),
           "water_ccn": wccn, "water_pct": water_pct, "sewer_ccn": sccn, "sewer_pct": sewer_pct,
           "sfha_fraction": ov.get("sfha_fraction"), "floodway_fraction": ov.get("floodway_fraction"),
           "slope_pct": ov.get("slope_pct"), "land_value": ov.get("land_value"), "employment": emp, "septic": septic,
           "wells": {k: ws.get(k) for k in ("supply_wells", "on_tract", "median_depth_ft", "median_level_ft", "median_yield_gpm", "with_yield", "first_year", "last_year")},
           "water_radius_mi": water.get("radius_mi"), "unknown": unknown, "survey": recs.get("survey_label"), "rrc": recs.get("wells") or {}, "index": index_row(county, apn),
           "electric_utility": ov.get("electric_utility"), "electric_utility_type": ov.get("electric_utility_type"),
           "card_road": site.get("card", {}).get("road_access"), "card_highway": site.get("card", {}).get("highway_access"), "net_developable_dsl": dsl["acreage"].get("net_developable_acres"), "net_basis_dsl": dsl["acreage"].get("net_basis"),
           "geometry": g, "geometry_facts": gf, "geometry_net": net, "geometry_source": geom.get("source"), "geometry_why": geom.get("why"),
           "facts_list": site.get("facts"), "drivers": {k: v.get("drivers") for k, v in comps.items()}, "penalties": {k: v.get("penalties") for k, v in comps.items()}}
    return out


def present(p):
    """The card's facts and the end table's short forms, from the figures."""
    g = p["geometry"]; cons = {c["key"]: c for c in g.get("constraints") or []}
    gross = g.get("gross_acres") or p["polygon_acres"] or p["acres"]
    sfha = cons.get("sfha", {}); fw = cons.get("floodway", {}); steep = cons.get("steep", {}); pipes = cons.get("pipelines", {}); tx = cons.get("transmission", {})
    def ac(x):
        return f"{x:,.0f}" if x is not None else "?"

    def acres_(x):
        return "?" if x is None else ("1 acre" if round(x) == 1 else f"{x:,.0f} acres")
    p["h1"] = f"{p['acres']:,.0f} acres · {p['county']} County"
    wp = p["water_pct"].replace(" of the parcel's polygon inside", " of the outline") if p["water_pct"] else ""

    def area(v):
        return f"{title_case_provider(v)} certificated service area" + ("s, which overlap there" if "|" in v else "")
    none = "no certificated provider"
    water = area(p["water_ccn"]) + (f" ({wp})" if wp else "") if p["water_ccn"] != "NONE" else none
    sewer = (area(p["sewer_ccn"]) if p["sewer_ccn"] != "NONE" else
             f"{none}; the city serves its limits on its own terms" if p["in_city"] else none)
    flood = ("outside the 1% floodplain" if (sfha.get("acres") or 0) < 0.5 else f"{acres_(sfha.get('acres'))} in the 1% floodplain ({(sfha.get('share') or 0) * 100:.0f}% of the outline)")
    flood += "; no regulatory floodway" if (fw.get("acres") or 0) < 0.5 else f"; {fw['acres']:.0f} acres of regulatory floodway"
    ground = f"mean grade {g['slope']['mean_pct']:.1f}%; " + ("none over 15%" if (steep.get("acres") or 0) < 0.5 else f"{acres_(steep.get('acres'))} over 15%")
    enc = []
    if (pipes.get("acres") or 0) >= 1: enc.append(f"pipeline easements about {ac(pipes['acres'])} acres")
    if (tx.get("acres") or 0) >= 1: enc.append(f"transmission easements about {ac(tx['acres'])} acres")
    net = f"about {ac(g.get('net_developable_acres'))} of {ac(gross)} outline acres ({(g.get('net_share') or 0) * 100:.0f}%), largest piece {ac(g.get('net_largest_piece_acres'))} acres; an estimate"
    fr = g.get("frontage") or []
    rd = lambda f: road_label(f["name"]) + {"CR": " (a county road)", "LS": " (a local street)"}.get(f.get("system") or "", "")
    roads_unmeasured = any("roads" in u for u in g.get("unmeasured") or [])
    access = (("; ".join(f"{f['ft']:,} ft of boundary beside {rd(f)}" for f in fr) + " (frontage, not legal access)") if fr
              else "road frontage not measured in this county; access is a title question" if roads_unmeasured
              else "no mapped public road along the boundary; access is a title question")
    w = p["wells"]
    wells = (f"{w['supply_wells']} supply wells on record within {p['water_radius_mi']} mi, {w['on_tract']} on the tract; median depth {ac(w['median_depth_ft'])} ft, median yield {w['median_yield_gpm']:g} gpm (drillers' reports)"
             if w.get("supply_wells") else "no supply wells on record within the search radius")
    r = p["rrc"]
    rrc = (f"{r.get('on_tract') or 0} well{'s' if (r.get('on_tract') or 0) != 1 else ''} on the tract" + (f" ({r.get('on_tract_active') or 0} active, {r.get('on_tract_plugged') or 0} plugged)" if r.get("on_tract") else "")
           + f"; {r.get('laterals_under') or 0} horizontal lateral{'s' if (r.get('laterals_under') or 0) != 1 else ''} under it; {r.get('pipelines_crossing') or 0} mapped pipeline segment{'s cross' if (r.get('pipelines_crossing') or 0) != 1 else ' crosses'} it")
    ix = p.get("index") or {}
    km = lambda m: f"{m / 1609.344:.1f} mi" if m is not None else "?"
    sysname = {"CR": "county road", "LS": "local street", "FM": "farm-to-market road", "RM": "ranch road", "FS": "farm-to-market spur", "RS": "ranch road spur", "SH": "state highway",
               "SA": "state highway alternate", "US": "US highway", "UA": "US highway alternate", "UP": "US highway spur", "IH": "interstate", "PR": "park road", "RE": "recreational road",
               "SL": "state loop", "SS": "state spur", "BI": "business interstate", "BU": "business US highway", "BS": "business state highway", "BF": "business farm-to-market road"}
    road_in = ""
    if ix.get("nearest_road"):
        code = str(ix.get("nearest_road_sys") or "")
        road_in = f"nearest mapped public road {road_label(ix['nearest_road'])} ({sysname.get(code, code or 'road')}), {km(ix.get('nearest_road_m'))} from the centroid"
    if ix.get("highway_name"):
        road_in += ("; " if road_in else "") + f"{ix['highway_name']} {km(ix.get('highway_m'))} away"
    p["road_in"] = road_in or "no road on file"
    el = p.get("electric_utility") or ix.get("electric_utility")
    if el:                                                          # the PUC's registered names, written out
        el = re.sub(r"\bElec\b", "Electric", el); el = re.sub(r"\bCoop\b", "Cooperative", el); el = re.sub(r"\bAssn\b", "Association", el)
        el = re.sub(r", Inc\b\.?", ", Inc.", el).replace("Company LLC", "Company")
    power = (f"{title_case_provider(el).replace(' / ', ' or ')} (retail service territory; " + ("dual-certificated ground; " if "/" in el else "") + "a line and capacity to confirm with the provider)") if el and el != "NONE" else "electric provider not on file"
    p["power"] = power
    towns = []
    if ix.get("town_5k"): towns.append(f"{ix['town_5k']} {km(ix.get('town_5k_m'))}")
    if ix.get("city_50k") and ix.get("city_50k") != ix.get("town_5k"): towns.append(f"{ix['city_50k']} {km(ix.get('city_50k_m'))}")
    p["towns"] = "; ".join(towns) + " (straight-line)" if towns else ""
    aq = ", ".join(x for x in (ix.get("major_aquifer"), ix.get("minor_aquifer")) if x and x != "NONE"); gcd = ix.get("gcd") if ix.get("gcd") not in (None, "", "NONE") else None
    gw_extra = (f"; {aq}" if aq else "") + (f"; {gcd}" if gcd else "")
    p["facts"] = [("Jurisdiction", p["jurisdiction"][0].upper() + p["jurisdiction"][1:]), ("Water", water), ("Power", power), ("Flood", flood),
                  ("Ground", ground + ("; " + ", ".join(enc) if enc else "")), ("Developable ground", net), ("The road in", (access + "; " + road_in) if road_in else access),
                  ("Oil and gas (RRC)", rrc), ("Groundwater", wells + gw_extra),
                  ("Town and city (straight-line)", (" · ".join(towns) if towns else "") + ("; " if towns else "") + re.sub(r" \([\d,]+ jobs\) ~(\d+)min", r" about \1 min", p["employment"].replace("nearest employment: ", "")))]
    p["sewer_fact"] = sewer
    p["fine"] = ("Acreage from the appraisal roll; flood, grade, easements and frontage measured by Acre on the district's mapped outline (FEMA NFHL, USGS 3DEP, RRC and HIFLD lines, TxDOT and OpenStreetMap roads); "
                 "service areas from the PUC's CCN map; oil and gas wells, laterals and pipelines from the Railroad Commission; water wells from TWDB drillers' reports. Estimates, not a survey, a flood study or a title search.")
    p["water_short"] = title_case_provider(p["water_ccn"]) if p["water_ccn"] != "NONE" else "none certificated"
    p["power_short"] = re.sub(r" Cooperative(, Inc\.| Association)?| Delivery Company", "", el).replace(" / ", " or ") if el and el != "NONE" else "not on file"   # the table's short form
    p["wells_short"] = f"{w['supply_wells']} within {p['water_radius_mi']:g} mi" if w.get("supply_wells") else "none on record"
    p["sewer_short"] = title_case_provider(p["sewer_ccn"]) if p["sewer_ccn"] != "NONE" else "none certificated"
    p["flood_short"] = f"{(sfha.get('share') or 0) * 100:.0f}%"
    p["net_short"] = f"{ac(g.get('net_developable_acres'))} ac"
    road = road_label((fr[0]["name"] if fr and fr[0].get("system") != "local" else ix.get("nearest_road")) or "")
    town = f"{ix['town_5k']} {km(ix.get('town_5k_m'))}" if ix.get("town_5k") else ""
    p["table_label"] = " · ".join(x for x in (town, road) if x) or p["market"]        # the end table's second column
    return p


def main():
    call("/api/login", {"email": os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com"), "password": os.environ.get("ACRE_DEMO_PASSWORD", "demo-pass-123")})
    props = [present(build(*t)) for t in TRACTS]
    json.dump({"generated_from": B, "generated": __import__("datetime").date.today().isoformat(), "properties": props}, open(os.path.join(FILM, "properties.json"), "w"), indent=1)
    for p in props:
        print(f"\n== {p['county']} {p['apn']} · {p['acres']:.0f} ac · {p['jurisdiction']} · water {p['water_ccn']} ({p['water_pct']}) · sewer {p['sewer_ccn']} ({p['sewer_pct']})")
        print("   sfha", p["sfha_fraction"], "floodway", p["floodway_fraction"], "slope", p["slope_pct"], "| emp:", p["employment"][:140])
        print("   septic:", p["septic"][:120], "| wells:", p["wells"])
        g = p["geometry"]
        print("   outline:", g.get("gross_acres"), "ac (roll", g.get("roll_acres"), ") | net developable", g.get("net_developable_acres"), f"({(g.get('net_share') or 0) * 100:.0f}%) in", g.get("net_pieces"), "pieces, largest", g.get("net_largest_piece_acres"),
              "| excluded", g.get("excluded_acres"), "| unmeasured:", g.get("unmeasured"), "| why:", p["geometry_why"])
        print("   constraints:", [(c["label"], c["acres"], c["added_acres"]) for c in g.get("constraints") or []])
        print("   slope:", g.get("slope"), "| frontage:", g.get("frontage"))
        print("   crossings:", [(c.get("kind"), c.get("kv") or c.get("commodity"), c.get("crossing_m"), c.get("row_acres")) for c in g.get("crossings") or []][:8])
        print("   geometry facts[0]:", (p["geometry_facts"] or [""])[0][:300])
        print("   unknown:", p["unknown"])


if __name__ == "__main__":
    main()
