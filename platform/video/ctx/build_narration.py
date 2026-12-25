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
COUNTIES = "Erath, Comanche, Hamilton, Mills, San Saba, Brown, McCulloch, Mason, Menard, Kimble, Kerr, Kendall, Lampasas, Burnet, Blanco, Bell, Llano and Gillespie"
MIN = SEL.get("min_acres", 2500)
ASK = f"residential subdivision of {MIN:,} acres or more in {COUNTIES} counties"
TYPED = ASK
RECORDED = os.environ.get("ACRE_RECORDED", "18 October 2026")

s = requests.Session()
r = s.post(B + "/api/login", json={"email": os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com"), "password": os.environ["ACRE_DEMO_PASSWORD"]}); r.raise_for_status()
if r.json().get("token"):
    s.headers["Authorization"] = "Bearer " + r.json()["token"]
assert s.get(B + "/api/me").json().get("presentation") == "developer"
get = lambda p: s.get(B + p, timeout=900).json()

region = get(f"/api/present/region?project={PROJECT}")
search = s.post(B + "/api/search", json={"text": ASK}, timeout=900).json()
inv = {f["properties"]["name"]: f["properties"]["tracts_min"] for f in region["counties"]["features"]}
N_REGION, N_TRACTS = len(region["region"]), len(SEL["tracts"])
NUM = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve", 16: "sixteen", 17: "seventeen", 18: "eighteen"}
words_n = lambda n: NUM.get(n, str(n))
none_c = [c for c in region["region"] if not inv.get(c)]
og_gaps = [g["county"] for g in SEL.get("gaps", []) if g.get("kind") == "excluded subjects"]
no_gaps = [g["county"] for g in SEL.get("gaps", []) if g.get("kind") != "excluded subjects"]
closest = min(region["sites"], key=lambda x: x["edge_m"] or 1e9)
FACTS = {}


def tract(c, a):
    """The tract's page as the presentation serves it, and its measurements."""
    if (c, a) in FACTS:
        return FACTS[(c, a)]
    site = get(f"/api/site/{c}/{a}"); geo = get(f"/api/site/{c}/{a}/geometry.json?fetch=0"); aer = get(f"/api/site/{c}/{a}/aerial.json?fetch=0")
    ol = ((get(f"/api/site/{c}/{a}/outline.json") or {}).get("outline") or {}).get("properties") or {}
    ch = get(f"/api/site/{c}/{a}/changes.json")
    wat = get(f"/api/records/tract/{c}/{a}/water?radius=2")
    g = (geo or {}).get("geometry") or {}
    cons = {x["label"]: x["acres"] for x in g.get("constraints") or []}
    f = {"site": site, "o": site.get("overview") or {}, "g": g, "gf": geo.get("facts") or [], "cons": cons, "aer": (aer or {}).get("aerial") or {}, "ol": ol,
         "ch": ch, "wat": wat, "su": site.get("surroundings") or {}, "ck": {i["item"]: i for i in site.get("checklist") or []}}
    FACTS[(c, a)] = f
    return f


def n1(v):
    return f"{v:,.1f}"


def ac(v):
    return f"{v:,.0f}" if v >= 100 else f"{v:,.1f}"


def acres_on(o):
    # the roll's acreage where it records one, else the mapped polygon's, said as such: the short film said Kimble
    # County's 3,723 acres, the polygon's, as it said the roll's of the others, and a tract with none as 0 (2026-12-20)
    a = o.get("acres")
    if a is None:
        return "no acreage on record"
    return f"{ac(a)} acres " + ("on the roll" if o.get("legal_acres") is not None else "by the mapped polygon")


def lots_of(n):
    return f"{n:,} lot" + ("" if n == 1 else "s")


def acre_feet(v):
    """A volume as the page prints it, with its noun: "1 acre-foot", "about 1 acre-foot", and acre-feet for any other
    figure, "0.50" and "under 0.01" among them (2026-12-19)."""
    return f"{v} acre-foot" if str(v).split()[-1] == "1" else f"{v} acre-feet"


def zone_said(fact):
    """A figure the district sets by management zone, said as the page says it where the record does not place the
    tract in a zone, where the film would have said the lower zone's alone: Colorado County GCD's 1 acre-foot an acre
    is Management Zone 2's, and Management Zone 1 allows 10.5 as an average over three years (2026-12-19). Empty
    where the fact names no zones."""
    z = re.search(r", the figure of (.+?); in (.+?) it is ([\d.]+)((?: [^,]+)?), ((?:under )?[\d,.]+) acre-ft/yr on "
                  r"this tract, and the record does not place the tract in a zone", fact or "")
    if not z:
        return ""
    on = z.group(5) if z.group(5).startswith("under") else f"about {z.group(5)}"
    return (f", the figure of {z.group(1)}; in {z.group(2)} they allow {acre_feet(z.group(3))} an acre{z.group(4)}, "
            f"{acre_feet(on)} on this tract, and the record does not place the tract in a zone")


def wells_line(sm, radius):
    """The water desk's wells from its summary: one well said as one, with its own depth, level and yield, and a
    median the drillers' reports do not give left unsaid, where a missing depth or level stopped the build
    (2026-12-19)."""
    one = sm["supply_wells"] == 1
    med = "" if one else "median "
    said = []
    if sm.get("median_depth_ft") is not None:
        said.append(f"{med}depth {sm['median_depth_ft']:,.0f} feet")
    if sm.get("median_level_ft") is not None:
        said.append(f"water found at {'' if one else 'a median '}{sm['median_level_ft']:,.0f} feet while drilling")
    if sm.get("median_yield_gpm") is not None:
        said.append(f"{med}reported yield {sm['median_yield_gpm']:g} gallons a minute")
    return (f"{sm['supply_wells']} water {'well' if one else 'wells'} on record within {radius:g} miles"
            + (": " + ", ".join(said) if said else "") + ".")


def market_line(c, acs, hpi):
    """The Census medians as the page shows them: the census tract's where the parcel's tract is in the file and the
    county's otherwise, where every one was said as the county's; a median the Census codes at the top or bottom of
    its table in the Census's words; one it does not publish left unsaid. None where it publishes neither
    (2026-12-19). FHFA's index is said with the census tract or county it is of and its years, where it said "up 68%
    over five years" of a tract's series, and a fall as a fall, where it said up by a negative figure."""
    where = "this land's census tract" if acs.get("level") == "tract" else f"{c} County"
    value = acs.get("value_coded") or (f"${acs['median_value']:,}" if acs.get("median_value") is not None else None)
    rent = acs.get("rent_coded") or (f"${acs['median_rent']:,}" if acs.get("median_rent") is not None else None)
    said = ([f"the median home value in {where} at {value}"] if value else []) + (
        [f"the median rent{'' if value else ' in ' + where} at {rent} a month"] if rent else [])
    if not said:
        return None
    hp = hpi or {}
    chg, yr = hp.get("chg_5y"), hp.get("year")
    hwhere = "this land's census tract" if hp.get("level") == "tract" else f"{c} County"
    return (f"Market: the Census puts {' and '.join(said)}"
            + (f"; FHFA's house price index for {hwhere} {'rose' if chg >= 0 else 'fell'} {abs(chg):.0f}% from "
               f"{yr - 5} to {yr}." if chg is not None and yr else "."))


PLAN = re.compile(r"project demand of ([\d,]+) acre-ft/yr in 2030 and ([\d,]+) in 2070 against existing supply of "
                  r"([\d,]+) in 2030")


def plan_line(c, text):
    """The county's planning figures as the page's line holds them, each plan named: the 2022 State Water Plan's
    demand and existing supply, and the 2027 cycle's demand in 2030 where the line carries it. The film said "the
    State Water Plan" of the 2022 plan's figures, the 2027 cycle's held beside them: Loving County's 2030 demand is
    7,542 acre-feet in the one and 12,050 in the other (2026-12-19). None where the pattern finds no figures."""
    m = PLAN.search(text)
    if not m:
        return None
    yr = re.search(r"\(TWDB (\d{4}) State Water Plan\b", text)
    plan = f"the {yr.group(1)} State Water Plan" if yr else "the State Water Plan"
    nxt = re.search(r"; 2027 cycle \(.*?\): demand ([\d,]+) acre-ft/yr in 2030", text)
    return (f"And the region: {plan} projects {c} County's demand at {m.group(1)} acre-feet a year in 2030 and "
            f"{m.group(2)} in 2070, against {m.group(3)} of existing supply in 2030"
            + (f"; the regional plans adopted in 2026 for the 2027 plan put its 2030 demand at {nxt.group(1)}."
               if nxt else "."))


def internet_line(su):
    """The FCC's fiber as the page shows it: a provider in the census block at the land's centre said so, where a
    distance of nought was said as 0.0 miles away. None where the map names no provider (2026-12-19)."""
    fp = su.get("fiber_provider")
    if not fp:
        return None
    d = su.get("fiber_m")
    where = ("in the census block at this land's centre" if d == 0
             else f"{d / 1609.344:.1f} miles away" if d is not None else "near this land")
    return f"Internet: fiber is offered by {fp} {where}, by the FCC's map."


def tornadoes(n, ts, tf, since):
    """NOAA's tornado tracks over their own years: the count from the tornado record's start, 1950, and how many of
    them since the hail record's start, where the film said the whole count as "since 1996": Bell County's 18 tracks
    since 1950, 9 of them since 1996, were said as 18 since 1996 (2026-12-19). One said as one."""
    start = f"since {tf}" if tf else "on record"
    if not n:
        return f"no tornado {start}"
    head = f"{n} {'tornado' if n == 1 else 'tornadoes'} {start}"
    if ts is None or not tf:
        return head
    if ts == n:
        return head + (f", all since {since}" if n > 1 else f", in {since} or later")
    return head + (f", none since {since}" if ts == 0 else f", {ts} of them since {since}")


def hazards_line(c, hz):
    """FEMA's rating and NOAA's counts as the page holds them. The rating is the census tract's where the store rates
    the tract and the county's otherwise, where the film said a tract's as the county's: Lampasas County's tract was
    said as "relatively low", the county's rating being very low (2026-12-19). The hail is counted from the hail
    record's start, the tornadoes as `tornadoes` says, and a count of one is one. None where either is not held, or
    FEMA gives no rating."""
    nri, sv = hz.get("nri"), hz.get("severe")
    if not (nri and sv and nri.get("risk")):
        return None
    whose = "this land's census tract" if nri.get("level") == "tract" else f"{c} County"
    hail = sv["hail_1in"]
    said = ("no report of inch-or-larger hail" if not hail else
            f"{hail} {'report' if hail == 1 else 'reports'} of inch-or-larger hail")
    return (f"Hazards: FEMA's National Risk Index rates {whose} {nri['risk'].lower()}. Within {sv['radius_mi']} miles, "
            f"NOAA records {said} since {sv['since']}, and "
            f"{tornadoes(sv['tornado'], sv.get('tornado_since'), sv.get('tornado_from'), sv['since'])}.")


def trend_line(text):
    """The water-level trend as the page holds it, where the film said every one "across the county". A trend in the
    aquifer mapped under the land is said as that aquifer's, with the county's wells in every aquifer together beside
    it, and a median the page calls a disagreement, its middle half of wells straddling zero, is said as one: the film
    said Lampasas County's 4 Trinity wells, 2 falling and 2 rising, as the county's trend, where the county's 7 wells
    together are rising (2026-12-19). None where the page fits no trend."""
    m = re.search(r"(in the (.+?) mapped under this parcel|across the county, in every aquifer together), (\d+) "
                  r"wells? with a fitted record show that the depth to water has (GROWN|SHRUNK) by a median ([\d.]+) "
                  r"ft/yr — the level is (?:falling|rising), with (\d+) falling and (\d+) rising", text or "")
    if not m:
        return None
    n, down, v, fal, ris = int(m.group(3)), m.group(4) == "GROWN", m.group(5), m.group(6), m.group(7)
    where = (f"In the {m.group(2)} aquifer under this land" if m.group(2)
             else "Across the county, in every aquifer together")
    wells = f"{n} {'well' if n == 1 else 'wells'} with a long record"
    depth = f"the depth to water {'growing' if down else 'shrinking'} by a median {v} feet a year"
    if "rather than a trend" in text[m.end():].split(". ", 1)[0]:
        said = (f"{where}, {wells} {'puts' if n == 1 else 'put'} {depth}, but they split, {fal} falling and {ris} "
                "rising: a disagreement, not a trend.")
    else:
        said = (f"{where}, {wells} {'shows' if n == 1 else 'show'} the level {'falling' if down else 'rising'}, "
                f"{depth}; {fal} falling and {ris} rising.")
    c = re.search(r"Across every aquifer in the county together, (\d+) wells give a median ([\d.]+) ft/yr "
                  r"\((falling|rising|flat)\)", text)
    if m.group(2) and c:
        said += (f" Across every aquifer in the county, {c.group(1)} wells give a median of no change."
                 if c.group(3) == "flat" else
                 f" Across every aquifer in the county, {c.group(1)} wells give a median change of {c.group(2)} feet "
                 f"a year, {c.group(3)}.")
    return said


def outline_of(roll, gross, told):
    """The drawn outline's acreage as the net line says it: "the drawn outline's 3,737.6 acres" where the tract was
    said by another figure, Kimble County's 3,723 acres by the mapped polygon, and no line between said whose the
    second figure is, where the film said "3,714.9 of 3,737.6 acres" after it (2026-12-19); "3,737.6 acres" where a
    line said it, or where the two are one figure."""
    if told or abs((gross or 0) - (roll or 0)) < 0.05:
        return f"{n1(gross)} acres"
    return f"the drawn outline's {n1(gross)} acres"


def need_line(n):
    """How many checklist items need confirmation, one said as one and none as none, where a count of one would have
    read "1 items need confirmation" (2026-12-19)."""
    return "no item needs confirmation" if not n else f"{n} {'item needs' if n == 1 else 'items need'} confirmation"


def roll_value(e):
    """The roll's figure by its own name, as written and as said: the land value, or the appraiser's market value of
    the open-space land where the roll gives no land value, which the film would have called the land value; a
    million and more in millions, and less in dollars, where a value under $50,000 would have read "$0.0 million"
    (2026-12-19)."""
    name = ("The appraisal roll's land value" if e.get("label") == "Assessed land value"
            else "The appraisal district's market value of the open-space land")
    v = e["value"]
    if v >= 1e6:
        return f"{name}, ${v / 1e6:.1f} million", f"{name}, " + speak(f"{v / 1e6:.1f}") + " million dollars"
    return f"{name}, ${v:,.0f}", speak(f"{name}, ${v:,.0f}")


def named(v):
    return None if v in (None, "", "NONE") else v


def title(v):                                            # "KEMPNER WSC" as a name is read; "CITY OF KERRVILLE" as City of Kerrville
    def word(w, first):
        if w in ("WSC", "SUD", "UWCD", "GCD", "LLC", "TX", "ISD"):
            return w
        if not first and w.lower() in ("of", "the", "and"):
            return w.lower()
        return "-".join(p.capitalize() for p in w.split("-"))
    # two utilities whose certificated areas overlap are joined by a bar in the stamp (2026-12-25)
    return " ".join(word(w, i == 0) for i, w in enumerate(str(v).replace("|", "and").split()))


def area(v, kind=""):
    """A utility's service area as a sentence names it, or the areas of two that overlap there."""
    return f"the overlapping {kind}service areas of {title(v)}" if "|" in str(v) else f"{title(v)}'s {kind}service area"


# The water read's cap sentence, its figure an acre and the tract's volume as the page prints them: whole from one
# acre-foot up, to two decimals below it, or "under 0.01" (readiness._afy). The volume was read as a whole number
# alone, so a tract under one acre-foot got no narrated line of the cap (2026-12-19).
CAP = re.compile(r"cap production at ([\d.]+) acre-ft per contiguous acre a year — ((?:under )?[\d,.]+) acre-ft/yr")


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


def miles(m):
    v = round(m / 1609.344, 1)
    return "a mile" if v == 1.0 else f"{v:g} miles"


def join(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def parts(v):
    # the parcel's field joins what a layer places at its point: TWDB's major-aquifer map put the Edwards and the
    # Trinity under the Bell County tract, one above the other, and the field reads "Edwards / Trinity"
    return [x.strip() for x in str(v).split(" / ") if x.strip()] if named(v) else []


def aquifers_said(v):
    # said as one aquifer, "the Edwards / Trinity aquifer" read as a name close to the Edwards-Trinity's, which the
    # film says of the Gillespie County tract, and the voice, which reads " / " as "or", said "the Edwards or Trinity
    # aquifer" (2026-12-20)
    ns = parts(v)
    return f"the {join(ns)} aquifer" + ("s" if len(ns) > 1 else "") if ns else None


def districts_said(v):
    # a point inside two districts on TCEQ's layer, the Edwards Aquifer Authority's and another's, is in both
    ns = parts(v)
    return join([f"the {x}" for x in ns]) if ns else None


SITE_WAIT = "#checkCard"
AERIAL = "js:document.querySelector('#aerialCard:not([hidden])')"


# ================================================================== the full film
scenes, warm = [], []
FINE = (f"Recorded live in the Acre AI portal on {RECORDED}, in its developer presentation mode. Portal responses play at twice their "
        "real speed. Every figure is a public record or a measurement with its source; none is a score, a rank or a recommendation.")
TITLE = f"""<div class="k">ACRE <span>AI</span> · CENTRAL TEXAS</div><div class="rule" style="margin-top:26px"></div>
<h1>Land for subdivision: tracts of {MIN:,} acres and more in {words_n(N_REGION)} Central Texas counties</h1>
<div class="flow"><span>Records: all 254 counties</span><span>The region</span><span>Search</span><span>Three walkthroughs</span><span>Every county</span><span>Compare and monitor</span><span>Memos and exports</span><span>Limits</span></div>
<div class="fine">{FINE}</div>"""
scenes.append({"id": "open", "band": "Acre AI · Central Texas", "lines": [
    L("This is Acre AI, recorded live in the portal, for developers looking at land to subdivide in Central Texas.", do=[{"card": TITLE}]),
    L(f"{words_n(N_REGION).capitalize()} counties: {COUNTIES}, and tracts of {MIN:,} acres or more."),
    L("Every figure on screen is a public record or a measurement, with its source. There are no scores and no recommendations in this demonstration."),
    L("Oil, gas and mineral rights are outside its scope. Groundwater, water supply, and surface, drainage and electric easements are in it."),
    L("Where the data runs out, the screen says so, and so will we."),
]})

scenes.append({"id": "records", "chapter": [1, "County records", "All 254 Texas counties, back to sovereignty: in progress"], "tag": ["THE ACQUISITION · IN PROGRESS", True], "lines": [
    L("Before the land, the records.", do=[{"card": None}, {"go": "#/home", "wait": ".present-records"}, {"scroll": ".present-records", "off": 260}, {"hl": ".present-records"}]),
    L("Acre AI is acquiring the official public records of all 254 Texas counties, going back to sovereignty for each county."),
    L("That work is under way. Martin County's archive is already in the platform and is being read page by page, and the county clerks are in the quoting stage."),
    L("What each clerk can deliver varies, and where a county's digital records begin late, the earlier volumes take more work."),
    L(f"The {words_n(N_REGION)} counties in this film are not in the records desk yet. When the acquisition is complete, the platform will carry up-to-date official records for every county in Texas.", then=[{"at": 6, "unhl": 1}]),
]})

scenes.append({"id": "region", "chapter": [2, "The region", f"{words_n(N_REGION).capitalize()} counties on the Census Bureau's county boundaries"], "tag": ["LIVE · CENSUS TIGER · STRATMAP 2026", True], "lines": [
    L(f"This is the region: {words_n(N_REGION)} counties, drawn from the Census Bureau's county boundaries.", do=[{"go": "#/map", "wait": "#regionMap canvas"}, {"zz": 2.5}]),
    L(f"The index holds {sum(inv.values())} tracts of {MIN:,} acres or more across them, counting the appraisal district's acreage or the drawn outline, whichever is larger. {words_n(len(none_c)).capitalize()} of the counties have none.",
      then=[{"scroll": f".card|{MIN:,}+ ac tracts", "off": 120}, {"hl": f".card|{MIN:,}+ ac tracts"}]),
    L("The large tracts only: the index is not every parcel in these counties.", then=[{"at": 2, "unhl": 1}, {"top": 1}]),
    L(f"The orange points are the {words_n(N_TRACTS)} tracts this film follows, one in each county that has one.", then=[{"hl": "#regionMap"}]),
    L(f"They were chosen by facts alone: {MIN:,} acres or more, measured on their own outlines, and clear of the subjects this film leaves out. The largest that passed was kept."),
    L(f"{join(og_gaps)} have tracts that size, but each carries subjects this film leaves out, so none of them is shown."),
    L(f"{join(no_gaps)} have no tract of {MIN:,} acres in the index. They are named here, and nothing is put in their place."),
    L(f"Each point is tested against the county lines. All {words_n(N_TRACTS)} fall inside the county the appraisal district names; the closest is {miles(closest['edge_m'])} from a line.",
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
        lines.append(L("The outline is the state layer's own polygon for this account, found by its number." if f["ol"].get("matched") else
                       "The outline is matched by where it lies, not by the account number, and the page says that too."))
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
        lines.append(L(f"Needing confirmation: {semi(conf)}." if conf
                       else "Nothing on this tract needs confirmation."))
        if miss:
            lines.append(L(f"Missing: {semi(miss)}. Nobody has ordered them yet."))
    wccn, gcd, aq = named(o.get("water_ccn")), named(o.get("gcd")), named(o.get("aquifer"))
    wl = []
    if wccn:
        wl.append(f"The tract lies inside {area(wccn, 'certificated water ')}. A service area is an obligation to "
                  "serve the area, not a main at the fence or a commitment to this tract.")
    elif o.get("water_ccn") == "NONE":
        wl.append("No certificated water provider serves this ground: wells under the groundwater district's rules, or an extension a provider agrees to build.")
    if gcd or aq:
        over = f" over {aquifers_said(aq)}" if aq else ""
        wl.append(f"It sits{over}" + (("," if over else "") + f" in {districts_said(gcd)}." if gcd else "."))
    lines.append(L("Water. " + wl[0], do=[{"unhl": 1}, {"scroll": "#waterCard", "off": 70}], then=[{"hl": "#waterCard"}]))
    for x in wl[1:]:
        lines.append(L(x))
    wf = (f["site"].get("sections") or {}).get("water", {}).get("facts") or []
    cap = next((x for x in wf if "cap production" in x or "acre-ft per" in x), None)
    if cap and deep:
        m = CAP.search(cap)
        if m:
            # a figure the district counts for each aquifer layer is said so, as the page says it (McMullen GCD)
            each = " for each aquifer layer under it" if ", for each aquifer layer under the land" in cap else ""
            # a volume under one acre-foot is said as the page prints it, where the pattern read whole numbers alone
            # and the line went unsaid, and a figure of one is one acre-foot (2026-12-19)
            on = m.group(2) if m.group(2).startswith("under") else f"about {m.group(2)}"
            lines.append(L(f"The district's rules cap production at {acre_feet(m.group(1))} per contiguous acre a "
                           f"year: {acre_feet(on)} on this tract{zone_said(cap)}{each}. The page cites the rules "
                           "and their date.",
                           then=[{"hl": "#waterCard li|cap production"}]))
    if deep:
        sm = (f["wat"] or {}).get("summary") or {}
        lines.append(L("The water desk adds the drillers' reports around the tract.",
                       do=[{"unhl": 1}, {"go": f"#/records/tract/{c.replace(' ', '%20')}/{a}/water", "wait": "#wtTiles", "t": 300}, {"zz": 1.5}], then=[{"hl": "#wtTiles"}]))
        if sm.get("supply_wells"):
            lines.append(L(wells_line(sm, (f["wat"] or {}).get("radius_mi", 2)), then=[{"hl": "#wtChart"}]))
        groups = ((f["wat"] or {}).get("availability") or {}).get("groups") or []
        trend = next((i.get("text") or i["head"] for g_ in groups for i in g_["items"]
                      if "depth to water has" in i["head"]), None)
        said = trend_line(trend)
        if said:
            lines.append(L(said, then=[{"scroll": ".wt-group[data-g]|What the aquifer allows", "off": 90},
                                       {"hl": ".wt-group[data-g]|What the aquifer allows"}]))
        plan = next((i for g_ in groups for i in g_["items"] if i["head"].startswith("state water plan")), None)
        said = plan_line(c, plan.get("text") or plan["head"]) if plan else None
        if said:
            lines.append(L(said, then=[{"scroll": ".wt-group[data-g]|What the region plans", "off": 90},
                                       {"hl": ".wt-group[data-g]|What the region plans"}]))
        lines.append(L("Each line names its source and date, so it can be checked."))
    scenes.append({"id": f"{k}_water", "tag": [f"LIVE · {c.upper()} COUNTY · TWDB · PUC", True], "lines": lines})
    return f


def more(c, a, k, full=True, net=True):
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
    said = hazards_line(c, site.get("hazards") or {})
    if said:
        lines.append(L(said))
    eu = named(o.get("electric_utility"))
    euname = lambda e: re.sub(r"\bAssn\b", "Association", re.sub(r"\bElec\b", "Electric", re.sub(r"\bCoop\b", "Cooperative", e.replace(" / ", " and ").replace(", Inc", "").replace(" Inc", "").replace(" LLC", ""))))
    lines.append(L((f"Electric service: the retail territory of {euname(eu)}. Extending lines to lots is the provider's to price, under its tariff."
                    if eu else "Electric service: the provider's territory was not read for this tract."),
                   do=[{"unhl": 1}, {"scroll": "#powerCard", "off": 70}], then=[{"hl": "#powerCard"}]))
    fp = su.get("fiber_provider")
    if (full and net) or fp:
        lines.append(L(internet_line(su) or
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


def econ(c, a, k, first=True):
    f = tract(c, a); site = f["site"]; hm = site.get("housing_market") or {}; lot = site.get("lot_scenarios") or {}
    lines = []
    said = market_line(c, hm["acs"], hm.get("hpi")) if hm.get("acs") else None
    if said:
        lines.append(L(said, do=[{"unhl": 1}, {"scroll": "#marketCard", "off": 70}], then=[{"hl": "#marketCard"}]))
    av = next((e for e in (site.get("values") or {}).get("entries") or []
               if e["kind"] == "assessed" and e.get("value")), None)
    if av:
        tail = " Texas discloses no sale price, and the value ledger keeps each kind of figure apart." if first else " It is not a price."
        vc, vs = roll_value(av)
        lines.append(L(vc + ", is a value for taxation." + tail, say=vs + ", is a value for taxation." + tail,
                       then=[{"hl": "#marketCard table"}]))
    prods = lot.get("products") or []
    if prods:
        p5 = prods[0]; p10 = prods[1] if len(prods) > 1 else None
        lead = f"Lot scenarios are arithmetic on the net acres after a {p5['row_width_ft']:.0f}-foot street right-of-way" if first else "Lot scenarios on the same rule"
        lines.append(L(f"{lead}: about {lots_of(p5['lots'])} of {p5['lot_acres']:g} acres"
                       + (f" or {p10['lots']:,} of {p10['lot_acres']:g}." if p10 else "."),
                       do=[{"unhl": 1}, {"scroll": "#lotCard", "off": 70}], then=[{"hl": "#lotCard"}]))
        for x in lot.get("left_out") or []:
            m = re.match(r"([\d.]+)-acre lots are below the legal minimum ([\d.]+) ac", x)
            if m:
                lines.append(L(f"{m.group(1)}-acre lots are left out: the county's rules on file set a {m.group(2)}-acre minimum lot here, and the card says so.",
                               then=[{"hl": "#lotCard p|Left out"}]))
    if first:
        lines.append(L("The entitlement timeline lists each step, the authority that decides it, and a best, expected and difficult duration.",
                       do=[{"unhl": 1}, {"scroll": "#tlCard", "off": 70}], then=[{"hl": "#tlCard"}]))
    g = site.get("gates") or {}
    if g.get("n"):
        noun, each = ("item", "with") if g["n"] == 1 else ("items", "each with")
        lines.append(L(f"And the county's subdivision rules on file: {g['n']} cited {noun} for {c} County, "
                       f"{each} its status and date.",
                       do=[{"unhl": 1}, {"scroll": "#rulesCard", "off": 70}], then=[{"hl": "#rulesCard"}]))
    scenes.append({"id": f"{k}_econ", "tag": [f"LIVE · {c.upper()} COUNTY · ACRE ARITHMETIC", True], "lines": lines})


def desk(c, a, k):
    o = tract(c, a)["o"]; wccn = named(o.get("water_ccn"))
    first = title(str(wccn or "").split("|")[0])          # of two holders the page lists the first one's letter first
    LETTER = ((f"We draft the will-serve request to {first} and save it.", "/will-serve/i") if wccn else
              ("We draft the letter to the groundwater district and save it.", "/groundwater|district/i"))
    lines = [
        L("The land records desk opens the same tract by its original survey and abstract.", do=[{"unhl": 1}, {"go": f"#/records/tract/{c.replace(' ', '%20')}/{a}", "wait": "#ovAbs", "t": 300}, {"zz": 1.2}],
          then=[{"hl": "#ovAbs"}]),
        L(f"{c} County's clerk records are not loaded yet, and the desk says so. This is where the county acquisition lands.", then=[{"hl": "#ovDocs"}]),
        L("Back on the tract page, verification: a request to the people who can answer, drafted from the facts.",
          do=[{"unhl": 1}, {"go": site_hash(c, a), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#verifyCard .vdraft')", "t": 120}, {"scroll": "#verifyCard", "off": 70}],
          then=[{"hl": "#verifyCard"}]),
        L(LETTER[0], do=[{"click": "js:[...document.querySelectorAll('#vSugg li')].find(li => " + LETTER[1] + ".test(li.textContent))?.querySelector('.vdraft') || document.querySelector('#verifyCard .vdraft')"},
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


def sub(c, a):
    o = tract(c, a)["o"]; w = named(o.get("water_ccn"))
    return f"Account {a} · " + (f"{jur(o).split(',')[0]}" if named(o.get("etj_of")) or named(o.get("in_city"))
                                else "inside a public water service area" if w else acres_on(o))


DEEP = [d.split("|") for d in SEL["deep"]]
for i, (c, a) in enumerate(DEEP):
    k = c.lower().replace(" ", "")[:4]
    walkthrough(4 + i, c, a, f"Walkthrough: {c} County", sub(c, a))
    more(c, a, k, full=True, net=(i == 0))
    econ(c, a, k, first=(i == 0))
    if i == 0:
        desk(c, a, k); memo(c, a, k)

# ------------------------------------------------------------------ every county
tour = [t for t in SEL["tracts"] if f"{t['county']}|{t['apn']}" not in SEL["deep"]]
for j, t in enumerate(tour):
    c, a = t["county"], t["apn"]; f = tract(c, a); o, g, cons = f["o"], f["g"], f["cons"]
    warm.append(f"{c}|{a}")
    k = "t_" + c.lower().replace(" ", "")
    jt = jur(o).split(",")[0]
    roll = o.get("acres") or 0
    rs = n1(roll) if roll < MIN else ac(roll)
    on = "on the roll" if o.get("legal_acres") is not None else "by the mapped polygon; the roll records no acreage"
    lines = [L(f"{c} County: account {a}, {rs} acres {on}, {jt}.", say=f"{c} County: account {spell_id(a)}, {speak(rs)} acres {on}, {speak(jt)}.",
               do=[{"unhl": 1}, {"go": site_hash(c, a), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}, {"zz": 0.6}], then=[{"hl": ".hero"}])]
    ck = f["ck"]
    conf = [i for i, x in ck.items() if x["status"] == "needs confirmation"]
    miss = [i for i, x in ck.items() if x["status"] == "missing"]
    if ck:
        gone = "; ".join(x.lower().replace(" researched", "") for x in miss)
        lines.append(L(f"The checklist: {need_line(len(conf))}"
                       + (f"; missing: {gone}." if miss else ", and none is missing."),
                       do=[{"unhl": 1}, {"scroll": "#checkCard", "off": 70}], then=[{"hl": "#checkCard"}]))
    gap = abs((g.get("gross_acres") or 0) - roll) / (roll or 1) * 100
    told = roll < MIN <= (g.get("gross_acres") or 0) or gap >= 5
    if roll < MIN <= (g.get("gross_acres") or 0):
        lines.append(L(f"Its own drawn outline measures {n1(g['gross_acres'])} acres, which is what puts it over {MIN:,}: the page measures the outline and shows both figures.",
                       do=[{"unhl": 1}, {"scroll": "#aerialCard", "off": 70}], then=[{"hl": "#aerialCard"}]))
    elif gap >= 5:
        lines.append(L(f"The drawn outline measures {n1(g['gross_acres'])} acres, {gap:.0f}% from the roll's figure: the page measures the outline and shows both.",
                       do=[{"unhl": 1}, {"scroll": "#aerialCard", "off": 70}], then=[{"hl": "#aerialCard"}]))
    t_ = taken(cons)
    lines.append(L(f"Net developable: {n1(g['net_developable_acres'])} of {outline_of(roll, g['gross_acres'], told)}"
                   + (f", after {join(t_)}." if t_ else ", with nothing mapped against it."),
                   do=[{"unhl": 1}, {"waitjs": "document.querySelector('#geomBody table')", "t": 240}, {"scroll": "#geomCard", "off": 70}], then=[{"hl": "#geomBody table"}]))
    wccn, gcd, aq = named(o.get("water_ccn")), named(o.get("gcd")), named(o.get("aquifer"))
    w = (f"Water: inside {area(wccn)}" if wccn else "Water: no certificated provider"
         if o.get("water_ccn") == "NONE" else "Water: the service area was not read")
    w += (f"; {join(parts(gcd))}" if gcd else "") + (f", over {aquifers_said(aq)}." if aq else ".")
    fr = frontage(f["gf"])
    lines.append(L(w + (f" Frontage: {fr[0][0]} feet on {fr[0][1].strip()}." if fr else " No mapped road beside the boundary."),
                   do=[{"unhl": 1}, {"scroll": "#waterCard", "off": 70}], then=[{"hl": "#waterCard"}]))
    sw = named(o.get("sewer_ccn"))
    soil = (((f["site"].get("sections") or {}).get("development") or {}).get("lines") or {}).get("soil") or ""
    m1 = re.search(r"septic absorption field: ([A-Za-z ]+?)(?: ·|$)", soil)
    lines.append(L((f"Wastewater: inside {title(sw)}'s sewer service area." if sw else "Wastewater: no certificated sewer provider.")
                   + (f" The soil survey rates the dominant map unit {m1.group(1).strip().lower()} for septic fields." if m1 else ""),
                   do=[{"unhl": 1}, {"scroll": "#wwCard", "off": 70}], then=[{"hl": "#wwCard"}]))
    eu = named(o.get("electric_utility"))
    if eu:
        eun = re.sub(r"\bAssn\b", "Association", re.sub(r"\bElec\b", "Electric", re.sub(r"\bCoop\b", "Cooperative", eu.replace(" / ", " and ").replace(", Inc", "").replace(" Inc", "").replace(" LLC", ""))))
        lines.append(L(f"Electric service: {eun}.", do=[{"unhl": 1}, {"scroll": "#powerCard", "off": 70}], then=[{"hl": "#powerCard"}]))
    sc = {"id": k, "tag": [f"LIVE · {c.upper()} COUNTY", True], "lines": lines}
    if j == 0:
        sc["chapter"] = [4 + len(DEEP), "Every county", f"The other {words_n(len(tour))} tracts, and the counties without one"]
    scenes.append(sc)

scenes.append({"id": "gaps", "tag": ["LIVE · THE COUNTIES WITHOUT A TRACT", True], "lines": [
    L(f"That is every tract of {MIN:,} acres or more this film can show. The other {words_n(len(SEL.get('gaps', [])))} counties have none in the demonstration column.",
      do=[{"unhl": 1}, {"go": "#/map", "wait": "#regionMap canvas"}, {"zz": 1.5}, {"scroll": f".card|{MIN:,}+ ac tracts", "off": 120}], then=[{"hl": f".card|{MIN:,}+ ac tracts"}]),
    L(f"In {join(no_gaps)}, the index holds no tract that large. In {join(og_gaps)}, the tracts that large carry subjects this film leaves out."),
]})

# ------------------------------------------------------------------ compare, the project, monitoring
CMP = json.dumps([{"county": c, "apn": a} for c, a in DEEP])
scenes.append({"id": "compare", "chapter": [2 + len(DEEP) + 3, "Compare, projects and monitoring", "The same facts side by side; the tracts kept together"], "tag": ["LIVE · THE THREE WALKTHROUGHS", True], "lines": [
    L("Compare puts the same facts side by side, in the order the tracts were added. There is no ranking.",
      do=[{"unhl": 1}, {"js": f"localStorage.setItem('acre.compare', {json.dumps(CMP)})"}, {"go": "#/compare", "wait": "#view table", "t": 300}, {"zz": 1}], then=[{"hl": "#view table"}]),
    L("Net developable acres, water and sewer service, the groundwater district, frontage, and what each checklist still lacks.", then=[{"hl": "#view table tbody tr:nth-child(2)"}]),
    L(f"The {words_n(N_TRACTS)} tracts are kept together in one project, listed by county.", do=[{"unhl": 1}, {"go": f"#/project/{PROJECT}", "wait": "#presentSites", "t": 120}], then=[{"hl": "#presentSites"}]),
    L("The search is saved to the project with monitoring on. Each run keeps the list; the next one reports any tract that entered it or left it.",
      then=[{"scroll": ".card|Monitoring", "off": 90}, {"hl": ".card|Monitoring"}]),
]})
scenes.append({"id": "exports", "chapter": [3 + len(DEEP) + 3, "Memos and exports", "What leaves the portal, and what it says"], "tag": ["LIVE · FACT MEMOS · EXPORTS", True], "lines": [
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
<h1>{words_n(N_REGION).capitalize()} counties today. All 254, from sovereignty, as the records arrive.</h1>
<div class="fine">{FINE}</div>"""
scenes.append({"id": "limits", "chapter": [4 + len(DEEP) + 3, "Limits", "What the demonstration shows, and what it does not claim"], "tag": ["SUMMARY", True], "lines": [
    L("What this demonstration is: a screen of the public record, every figure with its source and date.", do=[{"unhl": 1}, {"card": LIMITS}]),
    L("What is still open on every tract: title, survey, legal access, the providers' will-serve letters, permits and the engineering studies."),
    L("What it does not claim: a score, a ranking, a recommendation, a feasibility finding or a clean title."),
]})
scenes.append({"id": "close", "band": "Close", "lines": [
    L(f"{words_n(N_REGION).capitalize()} counties today. Acre AI is acquiring the official records of all 254 Texas counties, back to sovereignty, and will carry them up to date as they arrive.", do=[{"card": END}]),
    L("Thank you for watching."),
]})

json.dump({"voice": "af_heart", "speed": 1.0, "title": f"Acre AI: land for subdivision, {MIN:,} acres and more in {words_n(N_REGION)} Central Texas counties", "chapters": 7 + len(DEEP), "warm": warm, "start": "#/home",
           "order": {"main": [x["id"] for x in scenes]}, "scenes": scenes}, open(os.path.join(HERE, "narration.json"), "w"), indent=1)
words = sum(len(l["say"].split()) for x in scenes for l in x["lines"])
print("full:", len(scenes), "scenes,", sum(len(x["lines"]) for x in scenes), "lines,", words, "words, about", round(words / 2.55 / 60, 1), "min of speech")

# ================================================================== the short film
c0, a0 = DEEP[0]
kf = tract(c0, a0); ko, kg = kf["o"], kf["g"]
k_ccn = named(ko.get("water_ccn"))
k_aq, k_gcd = aquifers_said(ko.get("aquifer")), districts_said(ko.get("gcd"))


def one_liner(c, a):
    o = tract(c, a)["o"]; w = named(o.get("water_ccn"))
    j = jur(o).split(",")[0]
    return f"{c}: {acres_on(o)}, {j}" + (f", inside {area(w, 'water ')}." if w else ".")


TOUR_S = [(t["county"], t["apn"]) for t in SEL["tracts"] if [t["county"], t["apn"]] != [c0, a0]]
TOUR_S = sorted(TOUR_S, key=lambda x: -(tract(*x)["o"].get("acres") or 0))[:4]
short = [
    {"id": "s_open", "band": "Acre AI · Central Texas", "lines": [
        L(f"Acre AI, recorded live: land for subdivision, tracts of {MIN:,} acres and more, in {words_n(N_REGION)} Central Texas counties, from the public record.", do=[{"card": TITLE}]),
        L("No scores and no recommendations: facts with their sources. Oil, gas and mineral rights are outside this film.")]},
    {"id": "s_records", "chapter": [1, "County records", "All 254 Texas counties, back to sovereignty: in progress"], "tag": ["THE ACQUISITION · IN PROGRESS", True], "lines": [
        L("Acre AI is acquiring the official public records of all 254 Texas counties, back to sovereignty for each county.",
          do=[{"card": None}, {"go": "#/home", "wait": ".present-records"}, {"scroll": ".present-records", "off": 260}, {"hl": ".present-records"}]),
        L("The work is under way: Martin County's archive is in the platform, and the clerks are in the quoting stage. When it is complete, the platform will carry up-to-date records for every county."),
        L(f"What each clerk can deliver varies, and the {words_n(N_REGION)} counties in this film are not in the records desk yet.")]},
    {"id": "s_region", "chapter": [2, "The region and the search", f"{words_n(N_REGION).capitalize()} counties; tracts of {MIN:,} acres and more"], "tag": ["LIVE · CENSUS TIGER · STRATMAP 2026", True], "lines": [
        L(f"{words_n(N_REGION).capitalize()} counties on the Census Bureau's boundaries, and {words_n(N_TRACTS)} tracts of {MIN:,} acres or more, one in each county that has one, chosen by facts alone.",
          do=[{"unhl": 1}, {"go": "#/map", "wait": "#regionMap canvas"}, {"zz": 2.5}], then=[{"hl": "#regionMap"}]),
        L(f"The other {words_n(len(SEL.get('gaps', [])))} counties have no tract that large, or only ones that carry subjects this film leaves out; the table names each.",
          then=[{"scroll": f".card|{MIN:,}+ ac tracts", "off": 120}, {"hl": f".card|{MIN:,}+ ac tracts"}]),
        L(f"Each point is tested against the county lines; all {words_n(N_TRACTS)} fall inside the county the appraisal district names.",
          then=[{"scroll": ".card|County check", "off": 120}, {"hl": ".card|County check"}]),
        L(f"Ask for a residential subdivision of {MIN:,} acres or more in those counties, and {matched:,} tracts meet it: listed by county and size, never ranked.",
          do=[{"unhl": 1}, {"go": "#/search/" + ASK.replace(" ", "%20").replace(",", "%2C"), "wait": "#factRows table", "t": 300}], then=[{"hl": ".funnel"}])]},
    {"id": "s_tract", "chapter": [3, "One tract", f"{c0} County · " + ("inside a public water service area" if k_ccn else jur(ko).split(",")[0])], "tag": [f"LIVE · {c0.upper()} COUNTY", True], "lines": [
        L(f"One of them, in {c0} County, {jur(ko).split(',')[0]}: {acres_on(ko)}, measured on its own outline.",
          do=[{"unhl": 1}, {"go": site_hash(c0, a0), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}, {"zz": 0.6}],
          then=[{"hl": ".hero"}, {"at": 4.5, "scroll": "#aerialCard", "off": 70}, {"hl": "#aerialCard"}]),
        L(f"Floodplain, wetlands, grade and corridors taken out leave {n1(kg['net_developable_acres'])} net developable acres, before setbacks or streets.",
          do=[{"unhl": 1}, {"waitjs": "document.querySelector('#geomBody table')", "t": 240}, {"scroll": "#geomCard", "off": 70}], then=[{"hl": "#geomBody table"}]),
        L(("Frontage: " + join([f"{ft} feet on {rd.strip()}" for ft, rd in (frontage(kf["gf"]) or [])[:2]]) + ", mapped beside the boundary. Legal access is the title company's question.")
          if frontage(kf["gf"]) else "No mapped public road runs beside the boundary: legal access is the title company's question.",
          then=[{"hl": "#geomBody li|road frontage"} if frontage(kf["gf"]) else {"hl": "#geomBody .t"}]),
        L("The evidence checklist says what is documented, what needs confirmation and from whom, and what is missing.", do=[{"unhl": 1}, {"scroll": "#checkCard", "off": 70}], then=[{"hl": "#checkCard"}]),
        L(((f"Water: inside {area(k_ccn)}, which is an obligation to serve the area, not a "
            "commitment to this tract" + (f"; {k_aq} underneath." if k_aq else ".")) if k_ccn else
           ("Water: no certificated provider here" + (f"; {k_aq}" if k_aq else "")
            + (f", in {k_gcd}, whose rules and drillers' reports are on the page." if k_gcd
               else "; the drillers' reports are on the page."))),
          do=[{"unhl": 1}, {"scroll": "#waterCard", "off": 70}], then=[{"hl": "#waterCard"}]),
        L("The water desk adds the drillers' reports around the tract, the aquifer's trend across the county and the State Water Plan's projections, each with its source.",
          do=[{"unhl": 1}, {"go": f"#/records/tract/{c0.replace(' ', '%20')}/{a0}/water", "wait": "#wtTiles", "t": 300}, {"zz": 1.2}], then=[{"hl": "#wtTiles"}]),
        L("Back on the page: power and internet, schools and services, market and values, lot arithmetic and the entitlement timeline.",
          do=[{"unhl": 1}, {"go": site_hash(c0, a0), "wait": SITE_WAIT, "t": 300}, {"scroll": "#powerCard", "off": 70}], then=[{"at": 3, "scroll": "#lotCard", "off": 70}, {"hl": "#lotCard"}]),
        L("And a fact memo that writes it all down, with no score and no recommendation in it.", do=[{"unhl": 1}, {"top": 1}], then=[{"hl": "#btnReport"}])]},
    {"id": "s_tour", "chapter": [4, "Every county", f"The same page for each of the {words_n(N_TRACTS)}"], "tag": ["LIVE · CENTRAL TEXAS", True], "lines":
        [L("The same page for every tract. " + one_liner(*TOUR_S[0]),
           do=[{"unhl": 1}, {"go": site_hash(*TOUR_S[0]), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}], then=[{"hl": ".hero"}])]
        + [L(one_liner(c, a), do=[{"go": site_hash(c, a), "wait": SITE_WAIT, "t": 300}, {"waitjs": "document.querySelector('#aerialCard:not([hidden])')", "t": 120}], then=[{"hl": ".hero"}]) for c, a in TOUR_S[1:]]
        + [L("Compare puts any of them side by side, fact for fact, with no ranking.", do=[{"js": f"localStorage.setItem('acre.compare', {json.dumps(CMP)})"}, {"go": "#/compare", "wait": "#view table", "t": 300}], then=[{"hl": "#view table"}]),
           L(f"And all {words_n(N_TRACTS)} side by side in one project, ready to export with a fact memo for each.", do=[{"go": f"#/project/{PROJECT}", "wait": "#presentSites", "t": 120}], then=[{"hl": "#presentSites"}])]},
    {"id": "s_close", "band": "Close", "lines": [
        L("Every figure with its source; every gap named. Title, survey, access and the providers' answers are still to come on every tract.", do=[{"unhl": 1}, {"card": LIMITS}]),
        L(f"{words_n(N_REGION).capitalize()} counties today; all 254, back to sovereignty, as the county records arrive.", do=[{"card": END}])]},
]
json.dump({"voice": "af_heart", "speed": 1.0, "title": "Acre AI: Central Texas in four minutes", "chapters": 4, "warm": [f"{c0}|{a0}"] + [f"{c}|{a}" for c, a in TOUR_S],
           "start": "#/home", "order": {"short": [x["id"] for x in short]}, "scenes": short}, open(os.path.join(HERE, "narration_short.json"), "w"), indent=1)
words = sum(len(l["say"].split()) for x in short for l in x["lines"])
print("short:", len(short), "scenes,", sum(len(x["lines"]) for x in short), "lines,", words, "words, about", round(words / 2.55 / 60, 1), "min of speech")
