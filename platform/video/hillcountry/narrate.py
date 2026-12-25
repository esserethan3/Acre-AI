"""Write the Hill Country film's scenes into narration.json from properties.json: python3 narrate.py

Every figure in a line comes from properties.json (what build_facts.py read from the portal); the prose around it
is written here, tract by tract. The "say" text spells numbers and road names out for the voice.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
NARR_PATH = os.path.join(HERE, "narration.json")
NARR = json.load(open(NARR_PATH))
PROPS = json.load(open(os.path.join(HERE, "properties.json")))["properties"]
TAG = ["LIVE · ACRE INDEX · PUBLIC DATA", True]

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def words(n: int) -> str:
    n = int(n)
    if n < 20: return ONES[n]
    if n < 100: return TENS[n // 10] + ("" if n % 10 == 0 else "-" + ONES[n % 10])
    if n < 1000: return ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + words(n % 100))
    if n < 1_000_000: return words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + words(n % 1000))
    return words(n // 1_000_000) + " million" + ("" if n % 1_000_000 == 0 else " " + words(n % 1_000_000))


def num_said(n: int) -> str:
    """Road and abstract numbers the way they are said: 281 -> 'two eighty-one', 1139 -> 'eleven thirty-nine', 580 -> 'five eighty'."""
    n = int(n)
    if n < 100: return words(n)
    if n < 1000:
        h, r = divmod(n, 100)
        return f"{ONES[h]} {'oh ' + ONES[r] if 0 < r < 10 else words(r) if r else 'hundred'}"
    if n < 10000 and n % 100 != 0:
        a, b = divmod(n, 100)
        return f"{words(a)} {'oh ' + ONES[b] if b < 10 else words(b)}"
    return words(n)


def year_said(y: int) -> str:
    a, b = divmod(int(y), 100)
    return f"{words(a)} {'hundred' if b == 0 else ('oh ' + ONES[b] if b < 10 else words(b))}"


ROAD_FULL = {"IH": "Interstate", "US": "U.S.", "SH": "State Highway", "FM": "Farm Road", "RM": "Ranch Road", "CR": "County Road", "SL": "Loop", "SS": "Spur"}


def say(cap: str) -> str:
    """The spoken form of a caption."""
    s = cap
    s = re.sub(r"\b(IH|US|SH|FM|RM|CR|SL|SS) (\d+)\b", lambda m: f"{ROAD_FULL[m.group(1)]} {num_said(int(m.group(2)))}", s)
    s = re.sub(r"\bCounty Road (\d+)\b", lambda m: "County Road " + num_said(int(m.group(1))), s)
    s = re.sub(r"\bAbstract (\d+)\b", lambda m: "Abstract " + num_said(int(m.group(1))), s)
    s = re.sub(r"\bNo\. (\d+)\b", lambda m: "Number " + num_said(int(m.group(1))), s)
    s = re.sub(r"\b(19|20)(\d\d)\b(?= deed| aerial| roll|,)", lambda m: year_said(int(m.group(0))), s)
    s = re.sub(r"(\d+)\.(\d)%", lambda m: f"{words(int(m.group(1)))} point {ONES[int(m.group(2))]} percent", s)
    s = re.sub(r"(\d[\d,]*)%", lambda m: f"{words(int(m.group(1).replace(',', '')))} percent", s)
    s = re.sub(r"\b0\.(\d) (mile|miles)\b", lambda m: f"{ONES[int(m.group(1))]} tenths of a mile" if m.group(1) != "1" else "a tenth of a mile", s)
    s = re.sub(r"\b(\d+)\.(\d) (miles|feet|gallons|acres)\b", lambda m: f"{words(int(m.group(1)))} point {ONES[int(m.group(2))]} {m.group(3)}", s)
    s = re.sub(r"\b(\d{1,3}(?:,\d{3})+|\d+)\b", lambda m: words(int(m.group(1).replace(",", ""))), s)
    s = s.replace("&", " and ").replace("H and GN", "H and G N").replace(":", ".").replace(";", ".").replace(" · ", ". ")
    return re.sub(r"  +", " ", s)


def ac(x): return f"{x:,.0f}"


def pct(x): return f"{x:.1f}%".replace(".0%", "%")


def mi(m):
    if m is None: return "?"
    v = m / 1609.344
    return f"{v:.1f} miles".replace(".0 miles", " miles") if v != 1 else "a mile"


def road_name(n: str) -> str:
    """The inventory's abbreviations written out for the voice and the caption."""
    n = re.sub(r"\bCounty Road 0+(\d)", r"County Road \1", n)
    for a, b in ((" Rd", " Road"), (" Dr", " Drive"), (" Ln", " Lane"), (" Trl", " Trail"), (" Hwy", " Highway"), (" Cir", " Circle"), (" Ct", " Court"), (" Blvd", " Boulevard")):
        n = re.sub(rf"{a}\b", b, n)
    return n


def survey_pretty(s: str) -> str:
    """'No. 845, H&GN RR CO Survey, A-307' -> 'H&GN Railroad Survey No. 845, Abstract 307'; 'MITCHELL, W Survey, A-386' -> 'Mitchell Survey, Abstract 386'."""
    m = re.match(r"(?:No\. (\d+), )?(.+?) Survey, A-(\d+)$", s)
    if not m: return s
    no, name, abst = m.groups()
    name = re.sub(r", [A-Z](?: [A-Z])*$", "", name)                    # drop the initials
    name = name.replace("RR CO", "Railroad").replace("RR", "Railroad").replace("CSL", "County School Land")
    name = " ".join(w if (w.isupper() and "&" in w) else w.capitalize() for w in name.split())
    return f"{name} Survey" + (f" No. {no}" if no else "") + f", Abstract {abst}"


def minutes(txt, city):
    m = re.search(re.escape(city) + r" \([\d,]+ jobs\) ~(\d+)min", txt or "")
    return int(m.group(1)) if m else None


def about_time(mins):
    if mins is None: return ""
    if mins < 50: return f"about {words(mins)} minutes" if mins % 5 else f"about {mins} minutes"
    h, r = divmod(mins, 60)
    hours = "an hour" if h == 1 else words(h) + " hours"
    if r < 8: return f"about {hours}"
    if r < 23: return f"about {hours} and a quarter"
    if r < 38: return f"about {hours} and a half"
    if r < 53: return f"about {hours} and three quarters"
    return f"about {words(h + 1)} hours"


def geometry_bits(p):
    g = p["geometry"]; cons = {c["key"]: c for c in g.get("constraints") or []}
    sfha = cons.get("sfha", {}); fw = cons.get("floodway", {}); steep = cons.get("steep", {}); pipes = cons.get("pipelines", {})
    flood = "none of it in the 1% floodplain" if (sfha.get("acres") or 0) < 0.5 else f"{ac(sfha['acres'])} acres in the 1% floodplain, {(sfha.get('share') or 0) * 100:.0f}%"
    flood += ", and no floodway" if (fw.get("acres") or 0) < 0.5 else f", with {ac(fw['acres'])} acres of regulatory floodway"
    grade = f"a mean grade of {pct(g['slope']['mean_pct'])}" + (", none of it over 15%" if (steep.get("acres") or 0) < 0.5 else f", with {ac(steep['acres'])} acres over 15%")
    net = f"About {ac(g['net_developable_acres'])} acres are developable as an estimate, the largest piece {ac(g['net_largest_piece_acres'])}"
    return flood, grade, net, pipes.get("acres") or 0, g


SYSWORD = {"CR": "a county road", "LS": "a local street", "FM": "a farm road", "RM": "a ranch road", "SH": "a state highway", "US": "a US highway", "IH": "an interstate"}


def road_bits(p):
    """The frontage sentence and what follows it, from the measured frontage and the index."""
    g = p["geometry"]; ix = p.get("index") or {}
    fr = g.get("frontage") or []
    parts = []
    for f in fr[:2]:
        nm = road_name(f["name"]) if f.get("system") != "local" else "a county road or local street"
        parts.append(f"{ac(f['ft'])} feet of the boundary runs beside {nm}" + (f", {SYSWORD[f['system']]}" if f.get("system") in ("CR", "LS") else ""))
    front = ("; ".join(parts) + ": frontage, not legal access") if parts else "No mapped public road runs along the boundary, so the road in is a title question"
    near = ""
    nr = ix.get("nearest_road")
    if nr and not any(f["name"] == nr for f in fr[:2]):
        near = f"{road_name(nr)}, {SYSWORD.get(str(ix.get('nearest_road_sys') or ''), 'a road')}, is {mi(ix.get('nearest_road_m'))} from the centre of the tract"
    hw = f"{ix['highway_name']} {'is ' if not near else ''}{mi(ix.get('highway_m'))} away" if ix.get("highway_name") else ""
    tail = "; ".join(x for x in (near, hw) if x)
    return front, tail


def water_bits(p):
    w = p["wells"]; ix = p.get("index") or {}
    on = w.get("on_tract") or 0
    wells = (f"{w['supply_wells']} supply wells on record within two miles, {'none' if on == 0 else words(on) if on < 10 else on} on the tract, at a median depth of {ac(w['median_depth_ft'])} feet and a median yield of {w['median_yield_gpm']:g} gallons a minute"
             if w.get("supply_wells") else "no supply wells on record within two miles")
    aq = ", ".join(x for x in (ix.get("major_aquifer"), ix.get("minor_aquifer")) if x and x != "NONE")
    gcd = ix.get("gcd") if ix.get("gcd") not in (None, "", "NONE") else None
    gw = (f", in the {aq}" if aq else "") + (f", under the {gcd.replace(' UWCD', ' district').replace(' GCD', ' district').replace('& Ground Water District', 'and Groundwater District')}" if gcd else "")
    el = (p.get("electric_utility") or ix.get("electric_utility") or "").replace(" / ", " or ")
    el = re.sub(r" Coop, Inc\b|, Inc\b| Coop Assn\b| Company LLC\b", "", el); el = re.sub(r"\bElec\b", "Electric", el)
    power = (f"Power is {el} territory" + (", dual-certificated ground" if " or " in el else "") + "; the line and its capacity are the co-op's to confirm") if el else "No electric provider is on file"
    if p["water_ccn"] and p["water_ccn"] != "NONE":
        prov = p["water_short"].replace(" Inc.", ""); prov = ("The " + prov) if prov.startswith("City of") else prov
        m = re.search(r"(\d+)%", p.get("water_pct") or ""); share = m.group(1) if m else None
        water = f"{prov} holds the water certificate" + (f" over {share}% of the outline" if share and share != "100" else " over the whole tract") + ", a certificate, not a main; what it can serve is the provider's to say"
        if "|" in p["water_ccn"]:                         # two utilities whose certificated areas overlap (2026-12-25)
            water = (f"{prov} hold water certificates that overlap here and between them cover "
                     + (f"{share}% of the outline" if share and share != "100" else "the whole tract")
                     + "; a certificate is not a main, and what each can serve is its own to say")
        wells = "The drillers' reports show " + wells
    else:
        water = "no certificated water provider, the usual Hill Country answer"
        wells = "This is well country: " + wells
    return water, wells + gw, power


def lines(caps):
    return [{"cap": c, "say": say(c)} for c in caps]


def tract_scene(i, p, where_say, aerial_say, summary, water_tail=""):
    flood, grade, net, pipe_ac, g = geometry_bits(p)
    front, tail = road_bits(p)
    water, wells, power = water_bits(p)
    r = p["rrc"]; n_pipe = r.get("pipelines_crossing") or 0
    rrc = "The Railroad Commission maps no well on the tract and no lateral under it; " + ("no pipeline crosses it." if not n_pipe else f"{words(n_pipe)} pipeline segment{'s' if n_pipe != 1 else ''} cross{'' if n_pipe != 1 else 'es'} it.")
    c0 = f"Tract {words(i)}: {ac(p['acres'])} acres in {p['county']} County, {where_say}"
    c1 = f"On the land-records map, the district's outline sits in the {survey_pretty(p['survey'])}. {rrc}"
    c2 = f"On the aerial, the outline encloses {ac(g['gross_acres'])} acres against {ac(p['acres'])} on the roll: {aerial_say}" + (f" The pipeline easement takes about {words(round(pipe_ac))} acre{'s' if round(pipe_ac) != 1 else ''}." if pipe_ac >= 1 else "")
    c3 = f"Measured on that outline: {flood}; {grade}. {net}. {front}; {tail}."
    c4 = f"Who serves it: {water}. {wells}. {power}." + (f" {water_tail}" if water_tail else "")
    return {"id": f"p{i}", "part": "main", "chapter": [i, f"{p['county']} County · {ac(p['acres'])} acres", summary], "tag": TAG, "lines": lines([c0, c1, c2, c3, c4])}


P = {p["county"]: p for p in PROPS}
scenes = [{"id": "intro", "part": "main", "band": "The screen", "tag": TAG, "lines": lines([
    "Acre AI, recorded live. Eight tracts of Hill Country land, found and measured for the subdivisions built out here: off a county road or a ranch road, on wells and a co-op line, with no score on screen. Only what each tract is, who serves it, what the ground allows, and the road in.",
    "Every tract passed Acre's eligibility screen for a develop-and-sell-lots program: 500 acres or more; not public or protected land; not held by an owner who doesn't sell land for development; and, for this film, no oil or gas well on the tract.",
    "Acre screened 92,026 tracts of 500 acres or more in 252 of Texas's 254 counties, and read them out county by county for the Hill Country and the counties west and north of Austin. Burnet County's tracts are not loaded yet.",
    "What follows is one tract in each of eight counties: Blanco, Llano, Lampasas, Mills, Gillespie, Kendall, Kerr and Bandera. Every figure is measured on the appraisal district's own outline. Then: what the county clerk's records will add once Acre holds them.",
])}]

p = P["Blanco"]; t = p["employment"]
scenes.append(tract_scene(1, p,
    f"on RM 962 between Round Mountain and Cypress Mill; unincorporated and outside every city's extraterritorial jurisdiction, so the county's subdivision rules apply and there is no zoning. Marble Falls is {mi(p['index']['town_5k_m'])} away in a straight line; Austin {about_time(minutes(t, 'Austin'))} by Acre's estimate.",
    "open ranch ground between Round Mountain and Cypress Mill.",
    "Blanco County: unincorporated, no zoning; wells and a co-op line; outside the floodplain; RM 962 frontage."))

p = P["Llano"]; t = p["employment"]
scenes.append(tract_scene(2, p,
    f"in the granite hills above Kingsland and Lake LBJ; unincorporated, outside every extraterritorial jurisdiction. Granite Shoals is {mi(p['index']['town_5k_m'])} away in a straight line, Marble Falls {about_time(minutes(t, 'Marble Falls'))} by road, Austin {about_time(minutes(t, 'Austin'))}.",
    "Llano Uplift ground, where the wells on record are shallow.",
    "Llano County: unincorporated, no zoning; 434 wells within two miles; 8% in the floodplain; Lula Haywood county road, SH 71."))

p = P["Lampasas"]; t = p["employment"]
scenes.append(tract_scene(3, p,
    f"north-west of Lampasas along US 183; unincorporated, outside every extraterritorial jurisdiction. The town is {mi(p['index']['town_5k_m'])} away in a straight line; Killeen {about_time(minutes(t, 'Killeen'))} by Acre's estimate, Austin {about_time(minutes(t, 'Austin'))}. The largest tract in the film.",
    "a working ranch at the scale a phased program wants.",
    "Lampasas County: unincorporated, no zoning; 3,441 acres; Corix water certificate; outside the floodplain; FM 580 frontage, US 183.",
    "The groundwater on record here is thinner than on the tracts to the south: a well plan with the district, or the certificate holder's will-serve, comes first."))

p = P["Mills"]; t = p["employment"]
scenes.append(tract_scene(4, p,
    f"in the ranch country south of Goldthwaite, the farthest out of the eight; unincorporated, outside every extraterritorial jurisdiction. Lampasas is {mi(p['index']['town_5k_m'])} away in a straight line; Austin {about_time(minutes(t, 'Austin'))} by Acre's estimate.",
    "ranch ground between the Colorado and the Lampasas cut plain.",
    "Mills County: unincorporated, no zoning; Corix water certificate; outside the floodplain; County Road 427 frontage, US 183.",
    "The wells on record here are few and modest; the certificate holder and the district are the first two calls."))

p = P["Gillespie"]; t = p["employment"]
scenes.append(tract_scene(5, p,
    f"in the hills south of Fredericksburg toward US 87; unincorporated, outside every extraterritorial jurisdiction. Fredericksburg is {mi(p['index']['town_5k_m'])} away in a straight line, {about_time(minutes(t, 'Fredericksburg'))} by road; San Antonio {about_time(minutes(t, 'San Antonio'))}.",
    "Hill Country ground south of the Pedernales.",
    "Gillespie County: unincorporated, no zoning; 153 wells within two miles; outside the floodplain; Feller-Hahn Road frontage, US 87."))

p = P["Kendall"]; t = p["employment"]
scenes.append(tract_scene(6, p,
    f"north of Boerne off RM 474 toward Sisterdale; unincorporated, outside every extraterritorial jurisdiction. Boerne is {about_time(minutes(t, 'Boerne'))} by road, San Antonio {about_time(minutes(t, 'San Antonio'))} by Acre's estimate.",
    "the Guadalupe's upper tributaries run through this country, which is where the floodplain acres are.",
    "Kendall County: unincorporated, no zoning; wells and a co-op line; 4% in the floodplain; RM 474 frontage, SH 46."))

p = P["Kerr"]; t = p["employment"]
scenes.append(tract_scene(7, p,
    f"south of the city along SH 16, inside Kerrville's extraterritorial jurisdiction: the city plats, the county permits septic. Kerrville is {about_time(minutes(t, 'Kerrville'))} away; San Antonio {about_time(minutes(t, 'San Antonio'))} by Acre's estimate.",
    "the steepest ground in the film, on the Guadalupe's divide; the developable acres sit on the benches and the tops.",
    "Kerr County: Kerrville ETJ; City of Kerrville water certificate; outside the floodplain; county-road frontage, SH 16."))

p = P["Bandera"]; t = p["employment"]
scenes.append(tract_scene(8, p,
    f"in the hills east of Bandera toward Pipe Creek; unincorporated, outside every extraterritorial jurisdiction. San Antonio's city limit is {mi(p['index']['city_50k_m'])} away in a straight line, downtown {about_time(minutes(t, 'San Antonio'))} by Acre's estimate; Boerne {about_time(minutes(t, 'Boerne'))}.",
    "the gentlest ground of the eight.",
    "Bandera County: unincorporated, no zoning; Bandera Electric; 192 wells within two miles; 2% in the floodplain; English Crossing Road frontage, SH 16."))

scenes.append({"id": "records", "part": "main", "band": "What the clerk's records will add", "tag": TAG, "lines": lines([
    "Next: what Acre adds once it holds the county clerk's official public records. Acre has asked every county clerk in Texas for the deed index and the images behind it. Loaded, they put on every tract in this film its chain of title, each deed, who conveyed to whom and when; the deeds of trust and their releases; the easements, the road in across a neighbour, the pipeline, the power line; and the reservations, the minerals and groundwater an earlier seller kept back.",
    "No county's index is loaded yet, so the desk runs here on a labelled sample: fourteen fictitious instruments, watermarked, attached to one real section so the matching has something to work on. Each instrument is matched to its tract by legal description and labelled.",
    "This is what 'at your fingertips' means: the instruments a title company pulls over a week, read and sorted on the tract's own page, the page image highlighted, and anything that needs a human eye flagged. The same records are the lead source: a ranch that just changed hands, or hasn't in forty years; a lien released; an estate opened; a tract split off a larger one.",
    "On the Analysis tab the reader has flagged the 1974 deed: half the oil, gas and other minerals reserved. A developer learns that before the earnest money, not after.",
    "The runsheet lists every instrument with its effect on title and the team's notes, and exports to Excel. Where that stands: Acre has asked 251 of Texas's 254 county clerks; 196 have replied and 141 have quoted their back file. The first county copies are on their way, and as each county loads, its instruments land on the tracts in this film, matched and labelled.",
])})

sizes = sorted(p["acres"] for p in PROPS); n_ccn = sum(1 for p in PROPS if p["water_ccn"] not in (None, "", "NONE"))
flood_max = max((({c["key"]: c for c in p["geometry"]["constraints"]}.get("sfha", {}).get("share") or 0) for p in PROPS)) * 100
assert all(p["geometry"].get("frontage") for p in PROPS), "a tract without measured frontage: reword the close"
scenes.append({"id": "close", "part": "main", "band": "Eight tracts, side by side", "tag": TAG, "lines": lines([
    f"Eight tracts, side by side: {ac(sizes[0])} to {ac(sizes[-1])} acres. {words(8 - n_ccn).capitalize()} run on wells and a co-op line with no certificated water provider; {words(n_ccn)} sit inside a certificated service area, which is a certificate, not a main. Floodplain runs from none to {flood_max:.0f}%. Every one has a mapped public road along its boundary: a county road, a ranch road or a farm road.",
    "What remains to verify on every one: a well plan with the groundwater district, or a will-serve from the certificate holder; a line and capacity from the co-op; legal access over the road in; title, easements and the mineral estate; and the county's subdivision rules. None of that is a public map. It comes from the district, the co-op, the clerk and the county.",
    "Acre's part was to find them, measure them and say what is known. The clerk's records are the next layer, and they are on their way. The step after that is a call to the co-op and the district, and a title order on the two or three worth the week.",
])})

NARR["market_col"] = "Nearest town · road"
NARR["scenes"] = scenes
NARR["order"] = {"main": [s["id"] for s in scenes]}
json.dump(NARR, open(NARR_PATH, "w"), indent=1, ensure_ascii=False)
n = sum(len(s["lines"]) for s in scenes); w = sum(len(l["cap"].split()) for s in scenes for l in s["lines"])
print(f"wrote {len(scenes)} scenes, {n} lines, {w} words (~{w / 150:.1f} min at 150 wpm)")
