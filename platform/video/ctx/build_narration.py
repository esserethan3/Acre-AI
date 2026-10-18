"""Write narration.json and narration_short.json for the Central Texas films from the running portal.

    ACRE_DEMO_PASSWORD=... python3 platform/video/ctx/build_narration.py [--project 1]

Every figure a caption states is read here from the portal's own responses in the presentation mode (the same ones the
screen renders), so the voice says what the screen shows. A caption keeps its numerals; speech.speak() turns it into
what the voice reads. Each line carries the screen actions that go with it (see record.py).
"""
import json, os, re, sys
import requests
from speech import speak, spell_id

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.environ.get("ACRE_PORTAL", "http://127.0.0.1:8320")
PROJECT = int(sys.argv[sys.argv.index("--project") + 1]) if "--project" in sys.argv else 1
SEL = json.load(open(os.path.join(HERE, "selection.json")))
ASK = ("residential subdivision of 500 acres or more in Erath, Comanche, Hamilton, Mills, San Saba, Brown, McCulloch, Mason, Menard, "
       "Kimble, Kerr, Kendall, Lampasas, Burnet, Blanco and Bell counties")
TYPED = "residential subdivision of 500 acres or more in Erath, Comanche, Hamilton, Mills, San Saba, Brown, McCulloch, Mason, Menard, Kimble, Kerr, Kendall, Lampasas, Burnet, Blanco and Bell counties"
RECORDED = os.environ.get("ACRE_RECORDED", "18 October 2026")

s = requests.Session()
r = s.post(B + "/api/login", json={"email": os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com"), "password": os.environ["ACRE_DEMO_PASSWORD"]}); r.raise_for_status()
if r.json().get("token"):
    s.headers["Authorization"] = "Bearer " + r.json()["token"]
assert s.get(B + "/api/me").json().get("presentation") == "developer"
get = lambda p: s.get(B + p, timeout=900).json()

region = get(f"/api/present/region?project={PROJECT}")
search = s.post(B + "/api/search", json={"text": ASK}, timeout=900).json()
inv = {f["properties"]["name"]: f["properties"]["tracts_500"] for f in region["counties"]["features"]}
lo_c, hi_c = min(inv, key=inv.get), max(inv, key=inv.get)
closest = min(region["sites"], key=lambda x: x["edge_m"] or 1e9)
FACTS = {}


def tract(c, a):
    """The tract's page as the presentation serves it, and its measurements."""
    if (c, a) in FACTS:
        return FACTS[(c, a)]
    site = get(f"/api/site/{c}/{a}"); geo = get(f"/api/site/{c}/{a}/geometry.json?fetch=0"); aer = get(f"/api/site/{c}/{a}/aerial.json?fetch=0")
    ch = get(f"/api/site/{c}/{a}/changes.json")
    wat = get(f"/api/records/tract/{c}/{a}/water?radius=2")
    g = (geo or {}).get("geometry") or {}
    cons = {x["label"]: x["acres"] for x in g.get("constraints") or []}
    f = {"site": site, "o": site.get("overview") or {}, "g": g, "gf": geo.get("facts") or [], "cons": cons, "aer": (aer or {}).get("aerial") or {},
         "ch": ch, "wat": wat, "su": site.get("surroundings") or {}, "ck": {i["item"]: i for i in site.get("checklist") or []}}
    FACTS[(c, a)] = f
    return f


def n1(v):
    return f"{v:,.1f}"


def ac(v):
    return f"{v:,.0f}" if v >= 100 else f"{v:,.1f}"


def named(v):
    return None if v in (None, "", "NONE") else v


def title(v):                                            # "KEMPNER WSC" as a name is read; "CITY OF KERRVILLE" as City of Kerrville
    def word(w, first):
        if w in ("WSC", "SUD", "UWCD", "GCD", "LLC", "TX", "ISD"):
            return w
        if not first and w.lower() in ("of", "the", "and"):
            return w.lower()
        return "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(word(w, i == 0) for i, w in enumerate(str(v).split()))


def L(cap, do=None, then=None, say=None):
    x = {"cap": cap, "say": say or speak(cap)}
    if do:
        x["do"] = do
    if then:
        x["then"] = then
    return x


def jur(o):
    if named(o.get("in_city")):
        return f"inside the City of {o['in_city']}"
    if named(o.get("etj_of")):
        return f"in {o['etj_of']}'s extraterritorial jurisdiction"
    return "unincorporated, outside every city's limits and ETJ"


def frontage(gf):
    f = next((x for x in gf if x.startswith("road frontage")), None)
    if not f:
        return None
    parts = re.findall(r"([\d,]+) ft on ([^,—]+?)(?:,|\s—)", f)
    return parts


def site_hash(c, a):
    return f"#/site/{c.replace(' ', '%20')}/{a}"


def taken(cons):
    keep = [("1% annual chance floodplain (SFHA)", "in the 1% annual-chance floodplain"), ("Regulatory floodway", "in a regulatory floodway"),
            ("Mapped wetlands", "of mapped wetland"), ("Ground over 15% grade", "over 15% grade"), ("Transmission easements", "under transmission-line easements")]
    return [f"{n1(cons[k])} acres {w}" for k, w in keep if cons.get(k)]


def join(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


SITE_WAIT = "#checkCard"
AERIAL = "js:document.querySelector('#aerialCard:not([hidden])')"


# ================================================================== the full film
scenes, warm = [], []
FINE = (f"Recorded live in the Acre AI portal on {RECORDED}, in its developer presentation mode. Portal responses play at twice their "
        "real speed. Every figure is a public record or a measurement with its source; none is a score, a rank or a recommendation.")
TITLE = f"""<div class="k">ACRE <span>AI</span> · CENTRAL TEXAS</div><div class="rule" style="margin-top:26px"></div>
<h1>Land for subdivision in sixteen counties, from the public record</h1>
<div class="flow"><span>Records: all 254 counties</span><span>The region</span><span>Search</span><span>Three walkthroughs</span><span>Every county</span><span>Compare and monitor</span><span>Memos and exports</span><span>Limits</span></div>
<div class="fine">{FINE}</div>"""
scenes.append({"id": "open", "band": "Acre AI · Central Texas", "lines": [
    L("This is Acre AI, recorded live in the portal, for developers looking at land to subdivide in Central Texas.", do=[{"card": TITLE}]),
    L("Sixteen counties: Erath, Comanche, Hamilton, Mills, San Saba, Brown, McCulloch, Mason, Menard, Kimble, Kerr, Kendall, Lampasas, Burnet, Blanco and Bell."),
    L("Every figure on screen is a public record or a measurement, with its source. There are no scores and no recommendations in this demonstration."),
    L("Oil, gas and mineral rights are outside its scope. Groundwater, water supply, and surface, drainage and electric easements are in it."),
    L("Where the data runs out, the screen says so, and so will we."),
]})

scenes.append({"id": "records", "chapter": [1, "County records", "All 254 Texas counties, back to sovereignty: in progress"], "tag": ["THE ACQUISITION · IN PROGRESS", True], "lines": [
    L("Before the land, the records.", do=[{"card": None}, {"go": "#/home", "wait": ".present-records"}, {"scroll": ".present-records", "off": 260}, {"hl": ".present-records"}]),
    L("Acre AI is acquiring the official public records of all 254 Texas counties, going back to sovereignty for each county."),
    L("That work is under way. Martin County's archive is already in the platform and is being read page by page, and the county clerks are in the quoting stage."),
    L("What each clerk can deliver varies, and where a county's digital records begin late, the earlier volumes take more work."),
    L("The sixteen counties in this film are not in the records desk yet. When the acquisition is complete, the platform will carry up-to-date official records for every county in Texas.", then=[{"at": 6, "unhl": 1}]),
]})

scenes.append({"id": "region", "chapter": [2, "The region", "Sixteen counties on the Census Bureau's county boundaries"], "tag": ["LIVE · CENSUS TIGER · STRATMAP 2026", True], "lines": [
    L("This is the region: sixteen counties, drawn from the Census Bureau's county boundaries.", do=[{"go": "#/map", "wait": "#regionMap canvas"}, {"zz": 2.5}]),
    L(f"The index holds each county's tracts of 500 acres or more: from {inv[lo_c]} in {lo_c} County to {inv[hi_c]} in {hi_c}.",
      then=[{"scroll": ".card|500+ ac tracts", "off": 120}, {"hl": ".card|500+ ac tracts"}]),
    L("The large tracts only: the index is not every parcel in these counties.", then=[{"at": 2, "unhl": 1}, {"top": 1}]),
    L("The orange points are the sixteen tracts this film follows, one in every county.", then=[{"hl": "#regionMap"}]),
    L("They were chosen by facts alone: 500 acres or more, measured on their own outlines, and clear of the subjects this film leaves out."),
    L("The largest that passed was kept, unless a smaller one showed a public water service area or a city's jurisdiction."),
    L(f"Each point is tested against the county lines. All sixteen fall inside the county the appraisal district names; the closest is {closest['edge_m'] / 1609.344:.1f} miles from a line.",
      then=[{"scroll": ".card|County check", "off": 120}, {"hl": ".card|County check"}]),
]})

matched = search["matched"]
scenes.append({"id": "search", "chapter": [3, "Search", "From a sentence to an inventory"], "tag": ["LIVE · THE INDEX OF LARGE TRACTS", True], "lines": [
    L("Search starts with a sentence, written the way you would ask an analyst.", do=[{"unhl": 1}, {"go": "#/home", "wait": "#homeQ"}, {"click": "#homeQ"}],
      then=[{"type": TYPED, "secs": 9.0}]),
    L("The chips show what Acre understood: the use, the acreage and each county.", do=[{"click": "#homeForm button"}, {"wait": "#factRows table", "t": 300}, {"zz": 1.0}],
      then=[{"hl": "js:document.querySelector('#view .chip.static').parentElement"}]),
    L("Two defaults apply as well: under a quarter of the tract in a regulatory floodway, and no public protected land.", then=[{"hl": ".chip.static|by default: under"}]),
    L(f"{matched:,} tracts meet that ask.", then=[{"hl": ".funnel"}]),
    L("They are listed by county and then by size. Nothing is ranked: this is an inventory of what meets the requirements, not a judgment of it."),
    L("County by county: how many tracts, their median size and the largest.", then=[{"scroll": "#whereCard", "off": 100}, {"hl": "#whereCard"}]),
    L("Each row carries its own facts: the water and sewer service areas, the jurisdiction, the groundwater district, the floodplain share, the nearest road and town.",
      then=[{"scroll": "#factRows", "off": 90}, {"hl": "#factRows"}]),
    L("A dash means the index has not measured that layer on that tract. The tract's own page measures it live."),
    L("The list exports as it stands: a spreadsheet, GeoJSON or KML.", then=[{"unhl": 1}, {"top": 1}, {"hl": "#exp"}]),
]})


# ------------------------------------------------------------------ the walkthroughs
def walkthrough(n, c, a, label, sub, deep=True):
    f = tract(c, a); o, g, cons, gf, su, ck = f["o"], f["g"], f["cons"], f["gf"], f["su"], f["ck"]
    warm.append(f"{c}|{a}")
    k = c.lower().replace(" ", "")[:4]
    lines = []
    roll, basis = o.get("acres"), ("the appraisal district's legal acreage" if o.get("legal_acres") is not None else "the mapped polygon")
    lines.append(L(f"{c} County, account {a}, {jur(o)}.", say=f"{c} County, account {spell_id(a)}, {speak(jur(o))}.",
                   do=[{"unhl": 1}, {"go": site_hash(c, a), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}, {"zz": 1.0}],
                   then=[{"hl": ".hero"}]))
    gross = g.get("gross_acres") or 0
    gap = abs(gross - roll) / roll * 100 if roll else 0
    lines.append(L(f"{ac(roll)} acres by {basis}; the drawn outline measures {n1(gross)}."
                   + (" The two agree." if gap < 2 else f" The two are {gap:.0f}% apart; the page measures the outline and shows both.")))
    aer = f["aer"]
    if aer:
        lines.append(L(f"The aerial is USDA's NAIP imagery from {aer['date'][:4]}, at {aer['gsd_m']} metres; the cyan line is the outline from the state's StratMap layer.",
                       then=[{"scroll": "#aerialCard", "off": 70}, {"hl": "#aerialCard"}]))
        lines.append(L("The outline is matched by where it lies, not by the account number, and the page says that too."))
    chf = (f["ch"] or {}).get("facts") or []
    if deep and chf:
        m = re.search(r"since NAIP (\d{4})-\d\d-\d\d → (\d{4})-\d\d-\d\d: (.+?) — ([\d.,]+) acres", chf[0])
        if m:
            lines.append(L(f"What changed compares two NAIP years on one grid, {m.group(1)} and {m.group(2)}: about {float(m.group(4).replace(',', '')):,.0f} acres changed on the tract.",
                           do=[{"waitjs": "document.querySelector('#changeBody img')", "t": 120}], then=[{"scroll": "#changeCard", "off": 70}, {"hl": "#changeCard"}]))
            lines.append(L("The count is fragile and the page says to read the photographs, not the number.", then=[{"hl": "#changeBody .t"}]))
    # usable acreage
    t_ = taken(cons)
    lines.append(L("Usable acreage is measured on the outline: FEMA's flood zones, the National Wetlands Inventory, USGS elevation at ten metres, mapped transmission corridors and roads.",
                   do=[{"waitjs": "document.querySelector('#geomBody table')", "t": 240}], then=[{"scroll": "#geomCard", "off": 70}, {"hl": "#geomCard"}]))
    if t_:
        lines.append(L(f"Of {n1(g['gross_acres'])} acres, {join(t_)}." + ("" if cons.get("Regulatory floodway") else " No regulatory floodway.")
                       + ("" if cons.get("Mapped wetlands") else " No mapped vegetated wetland."), then=[{"hl": "#geomBody table"}]))
    lines.append(L(f"That leaves {n1(g['net_developable_acres'])} net developable acres, {round(g['net_share'] * 100)}%, before setbacks, detention or streets."))
    fr = frontage(gf)
    if fr:
        lines.append(L("Frontage: " + join([f"{ft} feet on {rd.strip()}" for ft, rd in fr[:2]]) + ". Mapped centrelines beside the boundary, not proof of legal access.",
                       then=[{"hl": "#geomBody li|road frontage"}]))
    else:
        lines.append(L("No mapped public road runs beside the boundary: access is a question for the title company and the surveyor.", then=[{"hl": "#geomBody .t"}]))
    if deep:
        lines.append(L("The map shows the outline, the ground taken out in red and the developable ground in green.",
                       do=[{"waitjs": "document.querySelector('#padMap canvas')", "t": 120}], then=[{"scroll": "#padMap", "off": 110}, {"hl": "#padMap"}]))
    scenes.append({"id": f"{k}_page", "chapter": [n, label, sub], "tag": [f"LIVE · {c.upper()} COUNTY", True], "lines": lines})

    # the checklist and the water
    lines = []
    if deep:
        lines.append(L("The evidence checklist: what is documented, what needs confirmation and from whom, and what is missing. Statuses, never a grade.",
                       do=[{"unhl": 1}, {"scroll": "#checkCard", "off": 70}], then=[{"hl": "#checkCard"}]))
        docd = [i for i, x in ck.items() if x["status"] == "documented"]
        conf = [i for i, x in ck.items() if x["status"] == "needs confirmation"]
        miss = [i for i, x in ck.items() if x["status"] == "missing"]
        semi = lambda xs: "; ".join(x.lower().replace(" researched", "") for x in xs)
        lines.append(L(f"Documented here: {semi(docd)}." if docd else "Nothing on this tract is documented beyond the public layers."))
        lines.append(L(f"Needing confirmation: {semi(conf)}."))
        if miss:
            lines.append(L(f"Missing: {semi(miss)}. Nobody has ordered them yet."))
    wccn, gcd, aq = named(o.get("water_ccn")), named(o.get("gcd")), named(o.get("aquifer"))
    wl = []
    if wccn:
        wl.append(f"The tract lies inside {title(wccn)}'s certificated water service area. A service area is an obligation to serve the area, not a main at the fence or a commitment to this tract.")
    elif o.get("water_ccn") == "NONE":
        wl.append("No certificated water provider serves this ground: wells under the groundwater district's rules, or an extension a provider agrees to build.")
    if gcd or aq:
        wl.append(("It sits over the " + aq + " aquifer" if aq else "It sits") + (f", in the {gcd}." if gcd else "."))
    lines.append(L("Water. " + wl[0], do=[{"unhl": 1}, {"scroll": "#waterCard", "off": 70}], then=[{"hl": "#waterCard"}]))
    for x in wl[1:]:
        lines.append(L(x))
    wf = (f["site"].get("sections") or {}).get("water", {}).get("facts") or []
    cap = next((x for x in wf if "cap production" in x or "acre-ft per" in x), None)
    if cap and deep:
        m = re.search(r"cap production at ([\d.]+) acre-ft per contiguous acre a year — ([\d,]+) acre-ft/yr", cap)
        if m:
            lines.append(L(f"The district's rules cap production at {m.group(1)} acre-feet per contiguous acre a year: about {m.group(2)} acre-feet on this tract. The page cites the rules and their date.",
                           then=[{"hl": "#waterCard li|cap production"}]))
    if deep:
        sm = (f["wat"] or {}).get("summary") or {}
        lines.append(L("The water desk adds the drillers' reports around the tract.",
                       do=[{"unhl": 1}, {"go": f"#/records/tract/{c.replace(' ', '%20')}/{a}/water", "wait": "#wtTiles", "t": 300}, {"zz": 1.5}], then=[{"hl": "#wtTiles"}]))
        if sm.get("supply_wells"):
            lines.append(L(f"{sm['supply_wells']} water wells on record within {(f['wat'] or {}).get('radius_mi', 2):g} miles: median depth {sm['median_depth_ft']:,.0f} feet, water found at a median {sm['median_level_ft']:,.0f} feet while drilling"
                           + (f", median reported yield {sm['median_yield_gpm']:g} gallons a minute." if sm.get("median_yield_gpm") is not None else "."), then=[{"hl": "#wtChart"}]))
        groups = ((f["wat"] or {}).get("availability") or {}).get("groups") or []
        trend = next((i["head"] for g_ in groups for i in g_["items"] if "depth to water has" in i["head"]), None)
        if trend:
            m = re.search(r"(\d+) wells with a fitted record show that the depth to water has (GROWN|SHRUNK|\w+) by a median ([\d.]+) ft/yr", trend)
            if m:
                lines.append(L(f"Across the county, {m.group(1)} wells with a long record show the depth to water {m.group(2).lower()} by a median {m.group(3)} feet a year.",
                               then=[{"scroll": ".wt-group[data-g]|What the aquifer allows", "off": 90}, {"hl": ".wt-group[data-g]|What the aquifer allows"}]))
        plan = next((i["head"] for g_ in groups for i in g_["items"] if i["head"].startswith("state water plan")), None)
        if plan:
            m = re.search(r"project demand of ([\d,]+) acre-ft/yr in 2030 and ([\d,]+) in 2070 against existing supply of ([\d,]+) in 2030", plan)
            if m:
                lines.append(L(f"And the region: the State Water Plan projects {c} County's demand at {m.group(1)} acre-feet a year in 2030 and {m.group(2)} in 2070, against {m.group(3)} of existing supply in 2030.",
                               then=[{"scroll": ".wt-group[data-g]|What the region plans", "off": 90}, {"hl": ".wt-group[data-g]|What the region plans"}]))
        lines.append(L("Each line names its source and date, so it can be checked."))
    scenes.append({"id": f"{k}_water", "tag": [f"LIVE · {c.upper()} COUNTY · TWDB · PUC", True], "lines": lines})
    return f


def more(c, a, k, full=True):
    """Wastewater, soils and hazards; power, internet and access; schools and services — back on the tract page."""
    f = tract(c, a); o, su, site = f["o"], f["su"], f["site"]
    dev = (site.get("sections") or {}).get("development") or {}
    lines = []
    sw = named(o.get("sewer_ccn"))
    lines.append(L((f"Wastewater: the tract lies inside {title(sw)}'s certificated sewer service area; capacity and the route to a main still need the provider." if sw else
                    "Wastewater: no certificated sewer provider, so on-site septic under the county's rules, or a permitted package plant.")
                   if o.get("sewer_ccn") is not None else "Wastewater: the sewer service area layer was not read for this tract.",
                   do=[{"unhl": 1}, {"go": site_hash(c, a), "wait": SITE_WAIT, "t": 300}, {"zz": 0.8}, {"scroll": "#wwCard", "off": 70}], then=[{"hl": "#wwCard"}]))
    soil = (dev.get("lines") or {}).get("soil") or ""
    m1 = re.search(r"septic absorption field: ([A-Za-z ]+?)(?: ·|$)", soil); m2 = re.search(r"dwellings on slab: ([A-Za-z ]+?) \(([^)]+)\)", soil)
    if m1 and m2:
        lines.append(L(f"Soils: the soil survey rates the dominant map unit {m1.group(1).strip().lower()} for septic fields and {m2.group(1).strip().lower()} for slab foundations, for {m2.group(2)}. A rating of the map unit, not a site evaluation.",
                       then=[{"hl": "#wwCard li|SSURGO"}]))
    hz = site.get("hazards") or {}
    if hz.get("nri") and hz.get("severe"):
        sv = hz["severe"]
        lines.append(L(f"Hazards: FEMA's National Risk Index rates the county {hz['nri']['risk'].lower()}; NOAA records {sv['hail_1in']} reports of inch-or-larger hail and {sv['tornado']} tornadoes within {sv['radius_mi']} miles since {sv['since']}."))
    eu = named(o.get("electric_utility"))
    euname = lambda e: re.sub(r"\bAssn\b", "Association", re.sub(r"\bElec\b", "Electric", re.sub(r"\bCoop\b", "Cooperative", e.replace(" / ", " and ").replace(", Inc", "").replace(" Inc", "").replace(" LLC", ""))))
    lines.append(L((f"Electric service: the retail territory of {euname(eu)}. Extending lines to lots is the provider's to price, under its tariff."
                    if eu else "Electric service: the provider's territory was not read for this tract."),
                   do=[{"unhl": 1}, {"scroll": "#powerCard", "off": 70}], then=[{"hl": "#powerCard"}]))
    fp = su.get("fiber_provider")
    if full or fp:
        lines.append(L(f"Internet: fiber is offered by {fp} {su.get('fiber_m', 0) / 1609.344:.1f} miles away, by the FCC's map." if fp else
                       "Internet: the FCC broadband layer is not on this host, and the page says it was not read rather than guess."))
    if full:
        sd = named(su.get("school_district"))
        bits = []
        if sd:
            bits.append(f"the tract is in {sd}")
        if su.get("town_5k"):
            bits.append(f"{su['town_5k'].title()} is {su['town_5k_m'] / 1609.344:.1f} miles")
        if bits:
            lines.append(L("Surroundings: " + join(bits) + ", straight-line from the tract's centre.", do=[{"unhl": 1}, {"scroll": "#svcCard", "off": 70}], then=[{"hl": "#svcCard"}]))
    scenes.append({"id": f"{k}_more", "tag": [f"LIVE · {c.upper()} COUNTY", True], "lines": lines})


def econ(c, a, k):
    f = tract(c, a); site = f["site"]; hm = site.get("housing_market") or {}; lot = site.get("lot_scenarios") or {}
    lines = []
    if hm.get("acs"):
        lines.append(L(f"Market: the Census puts {c} County's median home value at ${hm['acs']['median_value']:,} and median rent at ${hm['acs']['median_rent']:,} a month"
                       + (f"; FHFA's index is up {hm['hpi']['chg_5y']:.0f}% over five years." if (hm.get("hpi") or {}).get("chg_5y") is not None else "."),
                       do=[{"unhl": 1}, {"scroll": "#marketCard", "off": 70}], then=[{"hl": "#marketCard"}]))
    av = next((e for e in (site.get("values") or {}).get("entries") or [] if e["kind"] == "assessed"), None)
    if av:
        lines.append(L(f"The appraisal roll's land value, ${av['value'] / 1e6:.1f} million, is a value for taxation. Texas discloses no sale price, and the value ledger keeps each kind of figure apart.",
                       say="The appraisal roll's land value, " + speak(f"{av['value'] / 1e6:.1f}") + " million dollars, is a value for taxation. Texas discloses no sale price, and the value ledger keeps each kind of figure apart.",
                       then=[{"hl": "#marketCard table"}]))
    prods = lot.get("products") or []
    if prods:
        p5 = prods[0]; p10 = prods[1] if len(prods) > 1 else None
        lines.append(L(f"Lot scenarios are arithmetic on the net acres after a {p5['row_width_ft']:.0f}-foot street right-of-way: about {p5['lots']} lots of {p5['lot_acres']:g} acres"
                       + (f" or {p10['lots']} of {p10['lot_acres']:g}." if p10 else "."), do=[{"unhl": 1}, {"scroll": "#lotCard", "off": 70}], then=[{"hl": "#lotCard"}]))
        if p5.get("evidence_low"):
            lines.append(L(f"Asking prices for comparable lots run from ${p5['evidence_low']:,} to ${p5['evidence_high']:,}: asking, not closed sales. How fast lots would sell is left out until a market study sets it."))
    lines.append(L("Development allowances are planning ranges from the assumptions file, line by line, for a conversation with the engineer. Not a bid.",
                   do=[{"unhl": 1}, {"scroll": "#budgetCard", "off": 70}], then=[{"hl": "#budgetCard"}]))
    lines.append(L("Where a line is sized for a different kind of project, the page says so: the transmission lines here assume one large load, and lots are served by the cooperative's distribution.",
                   then=[{"hl": "#budgetCard .warn"}]))
    lines.append(L("The entitlement timeline lists each step, the authority that decides it, and a best, expected and difficult duration.",
                   do=[{"unhl": 1}, {"scroll": "#tlCard", "off": 70}], then=[{"hl": "#tlCard"}]))
    g = site.get("gates") or {}
    if g.get("n"):
        lines.append(L(f"And the county's subdivision rules on file: {g['n']} cited items for {c} County, each with its status and date.",
                       do=[{"unhl": 1}, {"scroll": "#rulesCard", "off": 70}], then=[{"hl": "#rulesCard"}]))
    scenes.append({"id": f"{k}_econ", "tag": [f"LIVE · {c.upper()} COUNTY · ACRE ARITHMETIC", True], "lines": lines})


def desk(c, a, k):
    lines = [
        L("The land records desk opens the same tract by its original survey and abstract.", do=[{"unhl": 1}, {"go": f"#/records/tract/{c.replace(' ', '%20')}/{a}", "wait": "#ovAbs", "t": 300}, {"zz": 1.2}],
          then=[{"hl": "#ovAbs"}]),
        L(f"{c} County's clerk records are not loaded yet, and the desk says so. This is where the county acquisition lands.", then=[{"hl": "#ovDocs"}]),
        L("Back on the tract page, verification: a request to the people who can answer, drafted from the facts.",
          do=[{"unhl": 1}, {"go": site_hash(c, a), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#verifyCard .vdraft')", "t": 120}, {"scroll": "#verifyCard", "off": 70}],
          then=[{"hl": "#verifyCard"}]),
        L("We draft the letter to the groundwater district and save it.", do=[{"click": "js:[...document.querySelectorAll('#vSugg li')].find(li => /groundwater|district/i.test(li.textContent))?.querySelector('.vdraft') || document.querySelector('#verifyCard .vdraft')"},
                                                                            {"wait": "#vsave"}, {"zz": 1.5}], then=[{"at": 3.5, "click": "#vsave"}, {"zz": 1.0}]),
        L("It stays a draft. Nothing is sent from the portal, and no one has been contacted for this demonstration.", do=[{"waitjs": "document.querySelector('#vList')", "t": 60}], then=[{"hl": "#vList"}]),
        L("The data room holds the title commitment, the survey and the studies once they exist; a document added here is read for easements, reservations and conditions.",
          do=[{"unhl": 1}, {"scroll": "#roomCard", "off": 70}], then=[{"hl": "#roomCard"}]),
    ]
    scenes.append({"id": f"{k}_desk", "tag": [f"LIVE · {c.upper()} COUNTY · DRAFT ONLY", True], "lines": lines})


def memo(c, a, k):
    lines = [
        L("The fact memo writes the page down: every section with its sources, the checklist, and what is still open.",
          do=[{"unhl": 1}, {"top": 1}, {"click": "#btnReport"}, {"wait": "body h1", "t": 300}, {"zz": 1.5}]),
        L("No score, no rank and no recommendation in it. It closes by saying what it is not: a survey, a title opinion or a feasibility finding.",
          then=[{"js": "window.scrollTo({top: document.body.scrollHeight * 0.45, behavior: 'smooth'})"}, {"zz": 3}, {"js": "window.scrollTo({top: document.body.scrollHeight, behavior: 'smooth'})"},
                {"zz": 2.5}, {"goto": "/#/home", "wait": "#homeQ"}]),
    ]
    scenes.append({"id": f"{k}_memo", "tag": [f"LIVE · {c.upper()} COUNTY · FACT MEMO", True], "lines": lines})


kd = walkthrough(4, "Kendall", "1-0166-0174-0133", "Walkthrough: Kendall County", "Account 1-0166-0174-0133 · Boerne's ETJ")
more("Kendall", "1-0166-0174-0133", "kend")
econ("Kendall", "1-0166-0174-0133", "kend")
desk("Kendall", "1-0166-0174-0133", "kend")
memo("Kendall", "1-0166-0174-0133", "kend")
walkthrough(5, "Lampasas", "20598-010-000-00", "Walkthrough: Lampasas County", "Account 20598-010-000-00 · inside a public water service area")
more("Lampasas", "20598-010-000-00", "lamp", full=False)
walkthrough(6, "Bell", "115770", "Walkthrough: Bell County", "Account 115770 · Killeen's ETJ")
more("Bell", "115770", "bell", full=False)

# ------------------------------------------------------------------ every county
tour = [t for t in SEL["tracts"] if f"{t['county']}|{t['apn']}" not in SEL["deep"]]
for j, t in enumerate(tour):
    c, a = t["county"], t["apn"]; f = tract(c, a); o, g, cons = f["o"], f["g"], f["cons"]
    warm.append(f"{c}|{a}")
    k = "t_" + c.lower().replace(" ", "")
    jt = jur(o).split(",")[0]
    lines = [L(f"{c} County: account {a}, {ac(o.get('acres') or 0)} acres, {jt}.", say=f"{c} County: account {spell_id(a)}, {speak(ac(o.get('acres') or 0))} acres, {speak(jt)}.",
               do=[{"unhl": 1}, {"go": site_hash(c, a), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}, {"zz": 0.6}], then=[{"hl": ".hero"}])]
    gap = abs((g.get("gross_acres") or 0) - (o.get("acres") or 0)) / (o.get("acres") or 1) * 100
    if gap >= 5:
        lines.append(L(f"The drawn outline measures {n1(g['gross_acres'])} acres, {gap:.0f}% from the roll's figure: the page measures the outline and shows both.",
                       do=[{"unhl": 1}, {"scroll": "#aerialCard", "off": 70}], then=[{"hl": "#aerialCard"}]))
    t_ = taken(cons)
    lines.append(L(f"Net developable: {n1(g['net_developable_acres'])} of {n1(g['gross_acres'])} acres" + (f", after {join(t_)}." if t_ else ", with nothing mapped against it."),
                   do=[{"unhl": 1}, {"waitjs": "document.querySelector('#geomBody table')", "t": 240}, {"scroll": "#geomCard", "off": 70}], then=[{"hl": "#geomBody table"}]))
    wccn, gcd, aq = named(o.get("water_ccn")), named(o.get("gcd")), named(o.get("aquifer"))
    w = (f"Water: inside {title(wccn)}'s service area" if wccn else "Water: no certificated provider" if o.get("water_ccn") == "NONE" else "Water: the service area was not read")
    w += (f"; {gcd}" if gcd else "") + (f", over the {aq} aquifer." if aq else ".")
    fr = frontage(f["gf"])
    lines.append(L(w + (f" Frontage: {fr[0][0]} feet on {fr[0][1].strip()}." if fr else " No mapped road beside the boundary."),
                   do=[{"unhl": 1}, {"scroll": "#waterCard", "off": 70}], then=[{"hl": "#waterCard"}]))
    sc = {"id": k, "tag": [f"LIVE · {c.upper()} COUNTY", True], "lines": lines}
    if j == 0:
        sc["chapter"] = [7, "Every county", "One tract in each of the other thirteen"]
    scenes.append(sc)

# ------------------------------------------------------------------ compare, the project, monitoring
CMP = json.dumps([{"county": "Kendall", "apn": "1-0166-0174-0133"}, {"county": "Lampasas", "apn": "20598-010-000-00"}, {"county": "Bell", "apn": "115770"}])
scenes.append({"id": "compare", "chapter": [8, "Compare, projects and monitoring", "The same facts side by side; the tracts kept together"], "tag": ["LIVE · THE THREE WALKTHROUGHS", True], "lines": [
    L("Compare puts the same facts side by side, in the order the tracts were added. There is no ranking.",
      do=[{"unhl": 1}, {"js": f"localStorage.setItem('acre.compare', {json.dumps(CMP)})"}, {"go": "#/compare", "wait": "#view table", "t": 300}, {"zz": 1}], then=[{"hl": "#view table"}]),
    L("Net developable acres, water and sewer service, the groundwater district, frontage, and what each checklist still lacks.", then=[{"hl": "#view table tbody tr:nth-child(2)"}]),
    L("The sixteen tracts are kept together in one project, listed by county.", do=[{"unhl": 1}, {"go": f"#/project/{PROJECT}", "wait": "#presentSites", "t": 120}], then=[{"hl": "#presentSites"}]),
    L("The search is saved to the project with monitoring on. Each run keeps the list; the next one reports any tract that entered it or left it.",
      then=[{"scroll": ".card|Monitoring", "off": 90}, {"hl": ".card|Monitoring"}]),
]})
scenes.append({"id": "exports", "chapter": [9, "Memos and exports", "What leaves the portal, and what it says"], "tag": ["LIVE · FACT MEMOS · EXPORTS", True], "lines": [
    L("Every tract's fact memo is kept in the workspace, with a link that can be shared.", do=[{"unhl": 1}, {"go": "#/reports", "wait": "#view table", "t": 120}], then=[{"hl": "#view table"}]),
    L("The tracts export as a spreadsheet, GeoJSON for a GIS, or KML for Google Earth, with their facts and without any score.",
      do=[{"unhl": 1}, {"go": f"#/project/{PROJECT}", "wait": "#presentSites", "t": 120}], then=[{"hl": "#pxExp"}]),
]})
LIMITS = """<div class="k">ACRE <span>AI</span> · WHAT THIS IS, AND IS NOT</div><div class="rule" style="margin-top:22px"></div>
<h1 style="font-size:38px;margin:14px 0 18px">A screen of the public record, with every source named</h1>
<div class="cols">
 <div class="col"><b>Shown</b><ul><li>Each tract measured on the appraisal district's drawn outline against FEMA, NWI, USGS, HIFLD, TxDOT, PUC and TWDB layers.</li><li>An evidence checklist of statuses, and drafts of the letters that get answers.</li></ul></div>
 <div class="col u"><b>Still open on every tract</b><ul><li>Title, survey, legal access, will-serve letters, permits and the engineering studies.</li><li>The county's official records, until its acquisition is complete.</li></ul></div>
 <div class="col n"><b>Not claimed</b><ul><li>No score, rank or recommendation; no feasibility finding; no clean-title claim.</li><li>Oil, gas and mineral rights are outside this demonstration.</li></ul></div>
</div>"""
END = f"""<div class="k">ACRE <span>AI</span> · CENTRAL TEXAS</div><div class="rule" style="margin-top:26px"></div>
<h1>Sixteen counties today. All 254, from sovereignty, as the records arrive.</h1>
<div class="fine">{FINE}</div>"""
scenes.append({"id": "limits", "chapter": [10, "Limits", "What the demonstration shows, and what it does not claim"], "tag": ["SUMMARY", True], "lines": [
    L("What this demonstration is: a screen of the public record, every figure with its source and date.", do=[{"unhl": 1}, {"card": LIMITS}]),
    L("What is still open on every tract: title, survey, legal access, the providers' will-serve letters, permits and the engineering studies."),
    L("What it does not claim: a score, a ranking, a recommendation, a feasibility finding or a clean title."),
]})
scenes.append({"id": "close", "band": "Close", "lines": [
    L("Sixteen counties today. Acre AI is acquiring the official records of all 254 Texas counties, back to sovereignty, and will carry them up to date as they arrive.", do=[{"card": END}]),
    L("Thank you for watching."),
]})

json.dump({"voice": "af_heart", "speed": 1.0, "title": "Acre AI: land for subdivision in sixteen Central Texas counties", "chapters": 10, "warm": warm, "start": "#/home",
           "order": {"main": [x["id"] for x in scenes]}, "scenes": scenes}, open(os.path.join(HERE, "narration.json"), "w"), indent=1)
words = sum(len(l["say"].split()) for x in scenes for l in x["lines"])
print("full:", len(scenes), "scenes,", sum(len(x["lines"]) for x in scenes), "lines,", words, "words, about", round(words / 2.55 / 60, 1), "min of speech")

# ================================================================== the short film
kf = tract("Kendall", "1-0166-0174-0133"); ko, kg = kf["o"], kf["g"]
short = [
    {"id": "s_open", "band": "Acre AI · Central Texas", "lines": [
        L("Acre AI, recorded live: land for subdivision in sixteen Central Texas counties, from the public record.", do=[{"card": TITLE}]),
        L("No scores and no recommendations: facts with their sources. Oil, gas and mineral rights are outside this film.")]},
    {"id": "s_records", "chapter": [1, "County records", "All 254 Texas counties, back to sovereignty: in progress"], "tag": ["THE ACQUISITION · IN PROGRESS", True], "lines": [
        L("Acre AI is acquiring the official public records of all 254 Texas counties, back to sovereignty for each county.",
          do=[{"card": None}, {"go": "#/home", "wait": ".present-records"}, {"scroll": ".present-records", "off": 260}, {"hl": ".present-records"}]),
        L("The work is under way: Martin County's archive is in the platform, and the clerks are in the quoting stage. When it is complete, the platform will carry up-to-date records for every county."),
        L("What each clerk can deliver varies, and the sixteen counties in this film are not in the records desk yet.")]},
    {"id": "s_region", "chapter": [2, "The region and the search", "Sixteen counties; a sentence becomes an inventory"], "tag": ["LIVE · CENSUS TIGER · STRATMAP 2026", True], "lines": [
        L("Sixteen counties on the Census Bureau's boundaries, and one tract followed in each, chosen by facts alone.",
          do=[{"unhl": 1}, {"go": "#/map", "wait": "#regionMap canvas"}, {"zz": 2.5}], then=[{"hl": "#regionMap"}]),
        L(f"Each point is tested against the county lines; all sixteen fall inside the county the appraisal district names.",
          then=[{"scroll": ".card|County check", "off": 120}, {"hl": ".card|County check"}]),
        L(f"Ask for a residential subdivision of 500 acres or more in those counties, and {matched:,} tracts meet it: listed by county and size, never ranked.",
          do=[{"unhl": 1}, {"go": "#/search/" + ASK.replace(" ", "%20").replace(",", "%2C"), "wait": "#factRows table", "t": 300}], then=[{"hl": ".funnel"}])]},
    {"id": "s_tract", "chapter": [3, "One tract", "Kendall County · Boerne's ETJ"], "tag": ["LIVE · KENDALL COUNTY", True], "lines": [
        L(f"One of them, in Kendall County, in Boerne's extraterritorial jurisdiction: {ac(ko['acres'])} acres, measured on its own outline.",
          do=[{"unhl": 1}, {"go": site_hash("Kendall", "1-0166-0174-0133"), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}, {"zz": 0.6}],
          then=[{"hl": ".hero"}, {"at": 4.5, "scroll": "#aerialCard", "off": 70}, {"hl": "#aerialCard"}]),
        L(f"Floodplain, wetlands, grade and corridors taken out leave {n1(kg['net_developable_acres'])} net developable acres, before setbacks or streets.",
          do=[{"unhl": 1}, {"waitjs": "document.querySelector('#geomBody table')", "t": 240}, {"scroll": "#geomCard", "off": 70}], then=[{"hl": "#geomBody table"}]),
        L("Frontage: " + join([f"{ft} feet on {rd.strip()}" for ft, rd in (frontage(kf["gf"]) or [])[:2]]) + ", mapped beside the boundary. Legal access is the title company's question.",
          then=[{"hl": "#geomBody li|road frontage"}]),
        L("The evidence checklist says what is documented, what needs confirmation and from whom, and what is missing.", do=[{"unhl": 1}, {"scroll": "#checkCard", "off": 70}], then=[{"hl": "#checkCard"}]),
        L(f"Water: no certificated provider here; the {ko.get('aquifer')} aquifer, in the {ko.get('gcd')}, whose rules and drillers' reports are on the page.",
          do=[{"unhl": 1}, {"scroll": "#waterCard", "off": 70}], then=[{"hl": "#waterCard"}]),
        L("The water desk adds the drillers' reports around the tract, the aquifer's trend across the county and the State Water Plan's projections, each with its source.",
          do=[{"unhl": 1}, {"go": "#/records/tract/Kendall/1-0166-0174-0133/water", "wait": "#wtTiles", "t": 300}, {"zz": 1.2}], then=[{"hl": "#wtTiles"}]),
        L("Back on the page: power and internet, schools and services, market and values, lot arithmetic, development allowances and the entitlement timeline.",
          do=[{"unhl": 1}, {"go": site_hash("Kendall", "1-0166-0174-0133"), "wait": SITE_WAIT, "t": 300}, {"scroll": "#powerCard", "off": 70}], then=[{"at": 3, "scroll": "#lotCard", "off": 70}, {"hl": "#lotCard"}]),
        L("And a fact memo that writes it all down, with no score and no recommendation in it.", do=[{"unhl": 1}, {"top": 1}], then=[{"hl": "#btnReport"}])]},
    {"id": "s_tour", "chapter": [4, "Every county", "The same page for each of the sixteen"], "tag": ["LIVE · CENTRAL TEXAS", True], "lines": [
        L("The same page for every tract: Lampasas, inside a public water service area.",
          do=[{"unhl": 1}, {"go": site_hash("Lampasas", "20598-010-000-00"), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}], then=[{"hl": ".hero"}]),
        L("Bell, in Killeen's jurisdiction.", do=[{"go": site_hash("Bell", "115770"), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}], then=[{"hl": ".hero"}]),
        L("Kerr, in Kerrville's jurisdiction, with the City of Kerrville's water service.", do=[{"go": site_hash("Kerr", "0178-0147-014001"), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}], then=[{"hl": ".hero"}]),
        L("Burnet, inside Kempner's water supply corporation.", do=[{"go": site_hash("Burnet", "B0584-0000-00002-000"), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}], then=[{"hl": ".hero"}]),
        L("Compare puts any of them side by side, fact for fact, with no ranking.", do=[{"js": f"localStorage.setItem('acre.compare', {json.dumps(CMP)})"}, {"go": "#/compare", "wait": "#view table", "t": 300}], then=[{"hl": "#view table"}]),
        L("And all sixteen side by side in one project, ready to export with a fact memo for each.", do=[{"go": f"#/project/{PROJECT}", "wait": "#presentSites", "t": 120}], then=[{"hl": "#presentSites"}])]},
    {"id": "s_close", "band": "Close", "lines": [
        L("Every figure with its source; every gap named. Title, survey, access and the providers' answers are still to come on every tract.", do=[{"unhl": 1}, {"card": LIMITS}]),
        L("Sixteen counties today; all 254, back to sovereignty, as the county records arrive.", do=[{"card": END}])]},
]
json.dump({"voice": "af_heart", "speed": 1.0, "title": "Acre AI: Central Texas in four minutes", "chapters": 4, "warm": ["Kendall|1-0166-0174-0133", "Lampasas|20598-010-000-00", "Bell|115770", "Kerr|0178-0147-014001", "Burnet|B0584-0000-00002-000"],
           "start": "#/home", "order": {"short": [x["id"] for x in short]}, "scenes": short}, open(os.path.join(HERE, "narration_short.json"), "w"), indent=1)
words = sum(len(l["say"].split()) for x in short for l in x["lines"])
print("short:", len(short), "scenes,", sum(len(x["lines"]) for x in short), "lines,", words, "words, about", round(words / 2.55 / 60, 1), "min of speech")
