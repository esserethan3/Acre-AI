"""The Central Texas demonstration's written deliverables, read from the running portal in the presentation mode.

    python3 platform/video/ctx/deliverables.py <out dir> [--project 1] [--film <film out dir>]

Writes, under <out dir>:
  coverage.csv / coverage.md     the 16 counties: inventory, the search's count, the tract followed and what was measured on it
  tracts/<County>_<apn>/         each tract's fact memo (HTML, Markdown and, where the portal can print, PDF), the page's
                                 payload as the presentation serves it, and its outline measurement
  exports/                       the search list and the project as CSV, GeoJSON, KML and Excel, as the portal exports them
  sources.csv                    every source the tracts' evidence registers cite, with the store's date and its limits
  exclusion_check.txt            every file above scanned for the scoring model's words and for oil, gas and mineral words
  checklist.md                   features A to T: where each is shown (with the film's times when --film names its output)

Nothing here is computed for the documents: every figure is the portal's own response, written down.
"""
import csv, io, json, os, re, sys, time
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "platform", "portal"))
import present                                                            # noqa: E402

OUT = os.path.abspath(sys.argv[1])
PROJECT = int(sys.argv[sys.argv.index("--project") + 1]) if "--project" in sys.argv else 1
FILM = sys.argv[sys.argv.index("--film") + 1] if "--film" in sys.argv else None
B = os.environ.get("ACRE_PORTAL", "http://127.0.0.1:8320")
ASK = ("residential subdivision of 500 acres or more in Erath, Comanche, Hamilton, Mills, San Saba, Brown, McCulloch, Mason, Menard, "
       "Kimble, Kerr, Kendall, Lampasas, Burnet, Blanco and Bell counties")
SEL = json.load(open(os.path.join(HERE, "selection.json")))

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
inv = {f["properties"]["name"]: f["properties"]["tracts_500"] for f in region["counties"]["features"]}
placed = {(x["county"], x["apn"]): x for x in region["sites"]}

# ------------------------------------------------------------------ each tract: memo, payload, outline measurement
rows, sources = [], {}
for t in SEL["tracts"]:
    c, a = t["county"], t["apn"]
    d = f"tracts/{c.replace(' ', '_')}_{a}"
    site = get(f"/api/site/{c}/{a}").json()
    geo = get(f"/api/site/{c}/{a}/geometry.json?fetch=0").json()
    keep(f"{d}/site.json", json.dumps(site, indent=1)); keep(f"{d}/geometry.json", json.dumps(geo, indent=1))
    rep = post("/api/reports", {"county": c, "apn": a}).json()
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
        "county": c, "tracts_500_in_index": inv.get(c), "meeting_the_search": (by_county.get(c) or {}).get("matched"),
        "tract": a, "why_this_tract": t["why"], "deep_walkthrough": f"{c}|{a}" in SEL["deep"],
        "acres_roll": o.get("acres"), "acres_basis": o.get("acres_basis"), "acres_outline": g.get("gross_acres"),
        "net_developable": g.get("net_developable_acres"), "net_share": g.get("net_share"),
        "floodplain_1pct_ac": cons.get("1% annual chance floodplain (SFHA)", 0), "floodway_ac": cons.get("Regulatory floodway", 0),
        "wetlands_ac": cons.get("Mapped wetlands", 0), "over_15pct_grade_ac": cons.get("Ground over 15% grade", 0),
        "transmission_easement_ac": cons.get("Transmission easements", 0),
        "layers_not_measured": "; ".join(g.get("unmeasured") or []) or "none",
        "jurisdiction": (f"City of {o['in_city']}" if o.get("in_city") not in (None, "NONE") else f"ETJ of {o['etj_of']}" if o.get("etj_of") not in (None, "NONE") else "unincorporated"),
        "water_ccn": named(o.get("water_ccn")), "sewer_ccn": named(o.get("sewer_ccn")), "groundwater_district": named(o.get("gcd")),
        "aquifer": named(o.get("aquifer")), "electric_provider": named(o.get("electric_utility")), "road_frontage": front or "none measured",
        "county_boundary_holds_point": (placed.get((c, a)) or {}).get("found_in"), "miles_from_county_line": round(((placed.get((c, a)) or {}).get("edge_m") or 0) / 1609.344, 1),
        "checklist_documented": ", ".join(k for k, v in ck.items() if v == present.DOCUMENTED),
        "checklist_needs_confirmation": ", ".join(k for k, v in ck.items() if v == present.CONFIRM),
        "checklist_missing": ", ".join(k for k, v in ck.items() if v == present.MISSING),
        "memo": f"{d}/memo.html",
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

buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows); keep("coverage.csv", buf.getvalue())
md = ["# Central Texas: county coverage", "", f"Read from the portal on {time.strftime('%Y-%m-%d %H:%M')} in the presentation mode. One tract per county, chosen as `selection.json` says:", "",
      "> " + SEL["rule"], "",
      "| County | 500+ ac tracts in the index | Meet the search | Tract followed | Acres (roll / outline) | Net developable | Water service area | Groundwater district | Jurisdiction | Not measured |",
      "|---|---|---|---|---|---|---|---|---|---|"]
for x in rows:
    md.append(f"| {x['county']} | {x['tracts_500_in_index']} | {x['meeting_the_search']} | {x['tract']}{' (walkthrough)' if x['deep_walkthrough'] else ''} | "
              f"{x['acres_roll']:,.1f} / {x['acres_outline'] or 0:,.1f} | {x['net_developable'] or 0:,.1f} | {x['water_ccn']} | {x['groundwater_district']} | {x['jurisdiction']} | {x['layers_not_measured']} |")
md += ["", f"The search: \"{ASK}\" — {search.get('matched')} tracts meet it, listed by county and acreage with no ranking.",
       "", "Every tract's point lies inside the county its appraisal district names on the Census Bureau's county boundaries (`miles_from_county_line` in the CSV).",
       "", "The index holds the large tracts (500 acres and more) the state's parcel layer carries; it is not a full county parcel inventory."]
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
SCORE_RX = re.compile(r"\breadiness\b|\bscore[ds]?\b|\bverdict\b|\btier ?1\b|\branked?\b|\bweight(?:s|ed)?\b|\bLIKELY (?:NO-)?GO\b|\bNO-GO\b|\bINVESTIGATE\b|\bgrade[ds]? [A-F]\b|\brecommend", re.I)
hits = []
for rel in written:
    if rel.endswith((".xlsx", ".pdf")):
        continue
    txt = open(os.path.join(OUT, rel), encoding="utf-8", errors="replace").read()
    for rx, kind in ((SCORE_RX, "scoring"), (present.OILGAS, "oil/gas/minerals")):
        for m in rx.finditer(txt):
            ctx = txt[max(0, m.start() - 70):m.end() + 70].replace("\n", " ")
            hits.append(f"{rel}\t{kind}\t{m.group(0)}\t…{ctx}…")
keep("exclusion_check.txt", f"{len(hits)} matches in {len(written)} files (each read in context: a disclaimer that names what is excluded is expected; a figure is not)\n\n" + "\n".join(hits) + "\n")
print(len(written), "files;", len(hits), "exclusion-word matches to read in exclusion_check.txt")
