"""The Central Texas demonstration's written deliverables, read from the running portal in the presentation mode.

    python3 platform/video/ctx/deliverables.py <out dir> [--project 1] [--film <film out dir>] [--fresh]

A tract's fact memo already in the workspace is reused (--fresh writes a new one).

Writes, under <out dir>:
  coverage.csv / coverage.md     the 18 counties: inventory, the search's count, the tract followed and what was measured on it,
                                 and for a county without one, why
  tracts/<County>_<apn>/         each tract's fact memo (HTML, Markdown and, where the portal can print, PDF), the page's
                                 payload as the presentation serves it, and its outline measurement
  exports/                       the search list and the project as CSV, GeoJSON, KML and Excel, as the portal exports them
  sources.csv                    every source the tracts' evidence registers cite, with the store's date and its limits
  exclusion_check.txt            every file above scanned for the scoring model's words and for oil, gas and mineral words
  checklist.md                   features A to T: where each is shown (with the film's times when --film names its output)

Nothing here is computed for the documents: every figure is the portal's own response, written down.
"""
import csv, io, json, os, re, shutil, subprocess, sys, time
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _part in ("etl", "portal"):
    sys.path.insert(0, os.path.join(ROOT, "platform", _part))
import present                                                            # noqa: E402

OUT = os.path.abspath(sys.argv[1])
PROJECT = int(sys.argv[sys.argv.index("--project") + 1]) if "--project" in sys.argv else 1
FILM = sys.argv[sys.argv.index("--film") + 1] if "--film" in sys.argv else None
B = os.environ.get("ACRE_PORTAL", "http://127.0.0.1:8320")
SEL = json.load(open(os.path.join(HERE, "selection.json")))
MIN = SEL.get("min_acres", 2500)
ASK = (f"residential subdivision of {MIN:,} acres or more in Erath, Comanche, Hamilton, Mills, San Saba, Brown, McCulloch, Mason, Menard, "
       "Kimble, Kerr, Kendall, Lampasas, Burnet, Blanco, Bell, Llano and Gillespie counties")


def _ac1(v) -> str:
    """An acreage cell of the coverage table: to one decimal, or a dash where the portal's response holds none,
    where the outline's and the net developable figure printed 0.0 of a tract that had none."""
    return f"{v:,.1f}" if isinstance(v, (int, float)) and not isinstance(v, bool) else "—"


s = requests.Session()
r = s.post(B + "/api/login", json={"email": os.environ.get("ACRE_DEMO_EMAIL", "demo@acreai.com"), "password": os.environ["ACRE_DEMO_PASSWORD"]})
r.raise_for_status()
if r.json().get("token"):
    s.headers["Authorization"] = "Bearer " + r.json()["token"]
me = s.get(B + "/api/me").json()
assert me.get("presentation") == "developer", "the portal is not in the presentation mode (ACRE_PRESENTATION=developer)"


def get(path, **kw):
    x = s.get(B + path, timeout=900, **kw); x.raise_for_status(); return x


def post(path, body):
    x = s.post(B + path, json=body, timeout=900); x.raise_for_status(); return x


os.makedirs(os.path.join(OUT, "tracts"), exist_ok=True); os.makedirs(os.path.join(OUT, "exports"), exist_ok=True)
written = []


def keep(rel, data, mode="w"):
    p = os.path.join(OUT, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
        fh.write(data)
    written.append(rel)


# ------------------------------------------------------------------ the region and the search
region = get(f"/api/present/region?project={PROJECT}").json()
search = post("/api/search", {"text": ASK}).json()
where = post("/api/search/counties", {"text": ASK}).json()
by_county = {c["county"]: c for c in where["counties"]}
inv = {f["properties"]["name"]: f["properties"]["tracts_min"] for f in region["counties"]["features"]}
placed = {(x["county"], x["apn"]): x for x in region["sites"]}

# ------------------------------------------------------------------ each tract: memo, payload, outline measurement
rows, sources = [], {}
# where each county's own example starts in each film
EDITS = {}
if FILM:
    for fn in sorted(os.listdir(FILM)):
        if fn.endswith("_edit.json"):
            EDITS["short" if fn.endswith("-short_edit.json") else "full"] = json.load(open(os.path.join(FILM, fn)))


WALK = {d.split("|")[0]: d.split("|")[0].lower().replace(" ", "")[:4] + "_" for d in SEL["deep"]}


def _about(x: dict, county: str) -> bool:
    """A line about this county's own example: its tour scene or walkthrough in the full film, or a line of the short's
    tract and tour that names it (a cooperative named after a county is not the county)."""
    sc = x["scene"]
    if sc == "t_" + county.lower().replace(" ", "") or sc.startswith(WALK.get(county, "\0")):
        return True
    named = bool(re.search(rf"\b{re.escape(county)}\b(?! County Elec)", x["cap"]))
    if county in GAPS:                                          # a county without a tract: where the film names it and says why
        return sc in ("gaps", "region", "s_region") and named
    return sc in ("s_tract", "s_tour") and named


def film_times(county: str) -> str:
    out = []
    for name, e in sorted(EDITS.items()):
        hit = next((x["rel"] for x in sorted(e["lines"], key=lambda x: x["rel"]) if _about(x, county)), None)
        out.append(f"{name} {int(hit // 60)}:{int(hit % 60):02d}" if hit is not None else f"{name} (region map only)")
    return "; ".join(out)


GAPS = {g["county"]: g for g in SEL.get("gaps", [])}
for t in SEL["tracts"]:
    c, a = t["county"], t["apn"]
    d = f"tracts/{c.replace(' ', '_')}_{a}"
    site = get(f"/api/site/{c}/{a}").json()
    geo = get(f"/api/site/{c}/{a}/geometry.json?fetch=0").json()
    keep(f"{d}/site.json", json.dumps(site, indent=1)); keep(f"{d}/geometry.json", json.dumps(geo, indent=1))
    have = next((x for x in get("/api/reports").json()["reports"] if x["county"] == c and x["apn"] == a and (x.get("title") or "").endswith("property fact memo")), None)
    rep = {"url": f"/r/{have['token']}", "pdf": get("/api/reports").json().get("pdf")} if have and "--fresh" not in sys.argv else post("/api/reports", {"county": c, "apn": a}).json()
    keep(f"{d}/memo.html", get(rep["url"]).text)
    keep(f"{d}/memo.md", get(rep["url"] + ".md").text)
    if rep.get("pdf"):
        try:
            keep(f"{d}/memo.pdf", get(rep["url"] + ".pdf").content, "wb")
        except requests.HTTPError:
            pass
    o = site.get("overview") or {}; g = (geo or {}).get("geometry") or {}
    cons = {x["label"]: x["acres"] for x in g.get("constraints") or []}
    front = next((f for f in (geo.get("facts") or []) if f.startswith("road frontage")), "")
    ck = {i["item"]: i["status"] for i in site.get("checklist") or []}
    named = lambda v: "not read" if v is None else ("none" if str(v).upper() == "NONE" else v)
    rows.append({
        "county": c, "tracts_in_index": inv.get(c), "meeting_the_search": (by_county.get(c) or {}).get("matched"),
        "tract": a, "why_this_tract": t.get("why_public") or t["why"], "deep_walkthrough": f"{c}|{a}" in SEL["deep"],
        "acres_roll": o.get("acres"), "acres_basis": o.get("acres_basis"), "acres_outline": g.get("gross_acres"),
        "net_developable": g.get("net_developable_acres"), "net_share": g.get("net_share"),
        "floodplain_1pct_ac": cons.get("1% annual chance floodplain (SFHA)", 0), "floodway_ac": cons.get("Regulatory floodway", 0),
        "wetlands_ac": cons.get("Mapped wetlands", 0), "over_15pct_grade_ac": cons.get("Ground over 15% grade", 0),
        "transmission_easement_ac": cons.get("Transmission easements", 0),
        "layers_not_measured": "; ".join(g.get("unmeasured") or []) or "none",
        "jurisdiction": (f"City of {o['in_city']}" if o.get("in_city") not in (None, "NONE") else f"ETJ of {o['etj_of']}" if o.get("etj_of") not in (None, "NONE") else "unincorporated"),
        # two holders of areas that overlap are said as both: a bar would also break the table's row (2026-12-25)
        "water_ccn": (named(o.get("water_ccn")) or "").replace(" | ", " and ") or None,
        "sewer_ccn": (named(o.get("sewer_ccn")) or "").replace(" | ", " and ") or None,
        "groundwater_district": named(o.get("gcd")),
        "aquifer": named(o.get("aquifer")), "electric_provider": named(o.get("electric_utility")), "road_frontage": front or "none measured",
        "county_boundary_holds_point": (placed.get((c, a)) or {}).get("found_in"), "miles_from_county_line": round(((placed.get((c, a)) or {}).get("edge_m") or 0) / 1609.344, 1),
        "checklist_documented": ", ".join(k for k, v in ck.items() if v == present.DOCUMENTED),
        "checklist_needs_confirmation": ", ".join(k for k, v in ck.items() if v == present.CONFIRM),
        "checklist_missing": ", ".join(k for k, v in ck.items() if v == present.MISSING),
        "memo": f"{d}/memo.html", "in_the_films": film_times(c),
    })
    for f in site.get("evidence") or []:
        k = (f.get("publisher") or "—", f.get("title") or "—")
        e = sources.setdefault(k, {"publisher": k[0], "title": k[1], "url": f.get("url") or "", "store_built": (f.get("dates") or {}).get("store_built") or "",
                                   "limitation": f.get("limitation") or "", "domains": set(), "tracts": set()})
        e["domains"].add(f.get("domain") or "other"); e["tracts"].add(f"{c} {a}")
    for lay in ("FEMA National Flood Hazard Layer", "USFWS National Wetlands Inventory (map service)", "USGS 3DEP 10 m elevation", "HIFLD transmission lines",
                "TxDOT Roadway Inventory and OpenStreetMap roads", "TxGIO StratMap parcel outlines", "USDA NAIP aerial imagery"):
        e = sources.setdefault((lay, "the outline measurement"), {"publisher": lay, "title": "the outline measurement", "url": "", "store_built": g.get("measured") or "",
                                                                    "limitation": "a screening layer, not a survey, delineation, flood study or title search", "domains": {"geometry"}, "tracts": set()})
        e["tracts"].add(f"{c} {a}")
    print(c, a, "memo", rep["url"], flush=True)

for c in region["region"]:                                     # the counties without a tract, each with its reason
    if c in GAPS:
        rows.append({"county": c, "tracts_in_index": inv.get(c), "meeting_the_search": (by_county.get(c) or {}).get("matched") or 0, "tract": "none",
                     "why_this_tract": GAPS[c].get("why_public") or GAPS[c]["why"], "why_none_kind": GAPS[c].get("kind"), "in_the_films": film_times(c)})
rows.sort(key=lambda x: region["region"].index(x["county"]) if x["county"] in region["region"] else 99)
fields = list(dict.fromkeys(k for x in rows for k in x))
buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=fields, restval=""); w.writeheader(); w.writerows(rows); keep("coverage.csv", buf.getvalue())
md = ["# Central Texas: county coverage", "", f"Read from the portal on {time.strftime('%Y-%m-%d %H:%M')} in the presentation mode. One tract per county, chosen as `selection.json` says:", "",
      "> " + SEL.get("rule_public", SEL["rule"]), "",
      f"| County | {MIN:,}+ ac tracts in the index | Meet the search | Tract followed | Acres (roll / outline) | Net developable | Water service area | Groundwater district | Jurisdiction | Not measured | In the films |",
      "|---|---|---|---|---|---|---|---|---|---|---|"]
for x in rows:
    if x["tract"] == "none":
        md.append(f"| {x['county']} | {x['tracts_in_index']} | {x['meeting_the_search']} | none: {x['why_this_tract']} | — | — | — | — | — | — | {x['in_the_films']} |")
        continue
    walk = " (walkthrough)" if x["deep_walkthrough"] else ""
    md.append(f"| {x['county']} | {x['tracts_in_index']} | {x['meeting_the_search']} | {x['tract']}{walk} | "
              f"{_ac1(x['acres_roll'])} / {_ac1(x['acres_outline'])} | {_ac1(x['net_developable'])} | "
              f"{x['water_ccn']} | {x['groundwater_district']} | {x['jurisdiction']} | {x['layers_not_measured']} | "
              f"{x['in_the_films']} |")
md += ["", f"The search: \"{ASK}\" — {search.get('matched')} tracts meet it, listed by county and acreage with no ranking.",
       "", "Every tract's point lies inside the county its appraisal district names on the Census Bureau's county boundaries (`miles_from_county_line` in the CSV).",
       "", f"The index holds the large tracts (500 acres and more) the state's parcel layer carries; this demonstration takes those of {MIN:,} acres or more by the roll's acreage or the tract's own drawn outline (an outline more than half again the roll's figure is not counted). It is not a full county parcel inventory.",
       "", "A county without a tract is named with its reason and nothing is put in its place. 'Subjects this demonstration leaves out' are the oil, gas and mineral subjects excluded from it.",
       "", "In the films: where the county's own example starts. Every county is also named and drawn on the regional map in both films' region chapter."]
keep("coverage.md", "\n".join(md) + "\n")

buf = io.StringIO(); w = csv.writer(buf); w.writerow(["publisher", "title", "url", "store_built", "limitation", "domains", "tracts"])
for e in sorted(sources.values(), key=lambda e: (e["publisher"], e["title"])):
    w.writerow([e["publisher"], e["title"], e["url"], e["store_built"], e["limitation"], ", ".join(sorted(e["domains"])), len(e["tracts"])])
keep("sources.csv", buf.getvalue())

# ------------------------------------------------------------------ exports, as the portal writes them
for fmt in ("csv", "geojson", "kml", "xlsx"):
    keep(f"exports/search.{fmt}", s.post(B + "/api/export", json={"format": fmt, "text": ASK, "all": True}, timeout=900).content, "wb")
    keep(f"exports/project.{fmt}", s.post(B + "/api/export", json={"format": fmt, "project_id": PROJECT}, timeout=900).content, "wb")

# ------------------------------------------------------------------ the exclusion check: every text file written above
SCORE_RX = re.compile(r"\breadiness\b|\bscore[ds]?\b|\bverdict\b|\btier ?1\b|\branked?\b|\bweight(?:s|ed)?\b|\bLIKELY (?:NO-)?GO\b|\bNO-GO\b|\bINVESTIGATE\b|\bgrade[ds]? [A-F]\b|\brecommend|\bresidual\b|\brequired[_ ]price\b|\bIRR\b|\bNPV\b|\bequity multiple\b|\bleaderboard\b|\bpencils?\b|\bTOP OF MARKET\b", re.I)
hits = []
for rel in written:
    if rel.endswith(".xlsx"):                                                    # every cell, every sheet
        import openpyxl
        wb = openpyxl.load_workbook(os.path.join(OUT, rel), read_only=True)
        txt = "\n".join("\t".join(str(v) for v in row if v is not None) for ws in wb.worksheets for row in ws.iter_rows(values_only=True))
    elif rel.endswith(".pdf"):                                                   # the printed memo's text, where pdftotext is on the host
        r = subprocess.run(["pdftotext", "-layout", os.path.join(OUT, rel), "-"], capture_output=True, text=True) if shutil.which("pdftotext") else None
        if not r or r.returncode:
            continue
        txt = re.sub(r"\s+", " ", r.stdout)                                     # a phrase the layout wrapped reads as one
    else:
        txt = open(os.path.join(OUT, rel), encoding="utf-8", errors="replace").read()
    txt = re.sub(r"<style>.*?</style>", "", txt, flags=re.S)                  # a stylesheet's class names are not content
    txt = re.sub(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+", "", txt)             # nor is an embedded image's encoding
    txt = re.sub(r"recommended (?:water management )?(?:strateg\w+|projects?)", "[State Water Plan term]", txt)   # the State Water Plan's own term
    for rx, kind in ((SCORE_RX, "scoring"), (present.OILGAS, "oil/gas/minerals")):
        for m in rx.finditer(txt):
            ctx = txt[max(0, m.start() - 70):m.end() + 70].replace("\n", " ")
            hits.append(f"{rel}\t{kind}\t{m.group(0)}\t…{ctx}…")
keep("exclusion_check.txt", f"{len(hits)} matches in {len(written)} files (each read in context: a disclaimer that names what is excluded is expected; a figure is not)\n\n" + "\n".join(hits) + "\n")
print(len(written), "files;", len(hits), "exclusion-word matches to read in exclusion_check.txt")

# ------------------------------------------------------------------ features A to T: where each is shown
FEATURES = [
    ("A", "Search, location, parcel identity", ["search", "region", "lamp_page", "s_region", "s_tract"], "shown", "a sentence search over the index of large tracts; each tract's account, acreage basis, coordinates and county check"),
    ("B", "Aerial and satellite imagery", ["lamp_page", "s_tract"], "shown", "USDA NAIP aerials (0.6 m) with the StratMap outline; two NAIP years compared for change"),
    ("C", "Elevation, LiDAR, slope", ["lamp_page"], "partly", "USGS 3DEP 10 m elevation and slope on the outline; no LiDAR point cloud is held on this host"),
    ("D", "Usable acreage", ["lamp_page", "t_mason", "s_tract"], "shown", "net developable acres after floodway, floodplain, wetlands, ground over 15% and corridors, measured on the outline"),
    ("E", "Flooding, drainage, wetlands", ["lamp_page"], "shown", "FEMA NFHL zones and the National Wetlands Inventory on the outline; no drainage study (said on screen)"),
    ("F", "Public water", ["lamp_water", "bell_water", "s_tract"], "shown", "PUC water service areas (CCN), named; not a commitment to serve (said on screen)"),
    ("G", "Groundwater and wells", ["lamp_water"], "shown", "aquifer, groundwater district and its production rule; TWDB drillers' reports within 2 miles; the county's water-level trend"),
    ("H", "Regional water supply", ["lamp_water"], "shown", "State Water Plan demand and existing supply for the county, 2030 and 2070"),
    ("I", "Wastewater and septic", ["lamp_more"], "shown", "sewer service area; septic and slab ratings of the soil map unit"),
    ("J", "Power and internet", ["lamp_more"], "partly", "electric provider territory and transmission distance; the FCC broadband layer is not on this host, and the page says so"),
    ("K", "Transportation and access", ["lamp_page", "lamp_more"], "shown", "road frontage on the outline, highway and interstate distances; legal access left to title (said on screen)"),
    ("L", "Schools, services, surroundings", ["lamp_more"], "shown", "school district, nearest hospital and fire station from the HIFLD layers (their vintage is not checked here; a newer hospital may be missing), towns, county population change; TEA letter ratings left out with the scores"),
    ("M", "Soils, environment, hazards", ["lamp_more"], "shown", "SSURGO ratings, FEMA National Risk Index, NOAA severe-weather reports, EPA radon zone"),
    ("N", "Jurisdiction and evidence checklist", ["lamp_water", "bell_water", "gill_water", "s_tract"], "shown", "city limits / ETJ / county; checklist of statuses with the authority that answers each"),
    ("O", "Market and taxes", ["lamp_econ"], "partly", "Census home values and rents, FHFA prices, USDA farmland values, the roll's assessed value, kept apart in a value ledger; tax rates, exemptions and housing or infrastructure programs are not shown"),
    ("P", "Scenarios and economics without scoring", ["lamp_econ"], "shown", "lot arithmetic on the measured net developable acres (a lot size under the county's minimum left out, with the reason), entitlement timeline; no dollar ranges (no development allowances, no asking-price bands), no verdict, no required price, no sell-out pace, no IRR or residual"),
    ("Q", "Land records and data room", ["lamp_desk"], "partly", "the records desk by survey and abstract; the eighteen counties' clerk records are not loaded yet (the acquisition is in progress); the data room is empty until documents exist"),
    ("R", "Verification workflow (draft only)", ["lamp_desk"], "shown", "a will-serve request to the water service area's holder drafted and saved as a draft; nothing sent, no one contacted"),
    ("S", "Compare, projects, monitoring", ["compare", "s_tour"], "shown", "compare side by side with no ranking; the seven tracts in one project; a saved search monitoring the unranked list"),
    ("T", "Reports and exports", ["lamp_memo", "exports", "search", "s_tract"], "shown", "the fact memo (HTML, Markdown, PDF where the host prints); CSV, GeoJSON, KML and Excel exports"),
]
times = {}
if FILM:
    for fn in os.listdir(FILM):
        if fn.endswith("_edit.json"):
            e = json.load(open(os.path.join(FILM, fn)))
            for sg in e["segments"]:
                times.setdefault(fn[:-10], {})[sg["scene"]] = sg["out"]
md = ["# Features A to T", "", "Where each feature appears, and whether it is shown in full, in part (with what is missing), or not available.", ""]
films = sorted(times)
md.append("| | Feature | Status | What is shown | Scenes" + "".join(f" | {f}" for f in films) + " |")
md.append("|---|---|---|---|---" + "|---" * len(films) + "|")
fmt_t = lambda t: f"{int(t // 60)}:{int(t % 60):02d}"
for k_, name, scs, status, what in FEATURES:
    cells = ["; ".join(fmt_t(times[f][sc]) for sc in scs if sc in times[f]) or "—" for f in films]
    md.append(f"| {k_} | {name} | {status} | {what} | {', '.join(scs)}" + "".join(f" | {c}" for c in cells) + " |")
keep("checklist.md", "\n".join(md) + "\n")
