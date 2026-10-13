"""Write the showcase's evidence note from properties.json: python3 evidence.py <out.md>

The tract table and the per-tract figures come from the file build_facts.py wrote from the portal; the text around
them says how the tracts were chosen and what the film does not claim.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, "properties.json")))
P = D["properties"]


def main():
    out = sys.argv[1]
    md = [f"# Acre AI showcase: evidence and selection note ({D.get('generated', '')})", "",
          "This note records what the film's figures rest on and how the eight tracts were chosen. Every figure was",
          f"read from the running portal (`{D.get('generated_from', '')}`) by `platform/video/showcase/build_facts.py` on",
          f"{D.get('generated', '')} and written to `properties.json`; the cards, the end table and this note are built",
          "from that file. The index snapshot is `cad_local/index` (92,026 parcels in 252 counties, model dsl-2 of",
          "2026-10-08 behind the screen); no score or ranking is shown in the film.", "",
          "## 1. How the tracts were chosen", "",
          "1. The statewide ask \"Texas, 500 acres or larger, develop and sell lots, show me the best\" was run on",
          "   2026-10-13: 92,026 tracts analysed, 71,745 meet the hard requirements and pass the eligibility gates,",
          "   and the portal returned its 300 highest-ranked.",
          "2. Each of the 300 was assigned to its nearest metro (straight-line distance to the city centre).",
          "3. In each of eight markets the highest-ranked tract was taken, with two judgment calls:",
          "   - **Dallas.** The screen's first tract statewide (Dallas 65003826510010000, 551 acres, Sunnyvale) is",
          "     left out: 32% of it lies in the 1% floodplain and 22% in a regulatory floodway. The south and east",
          "     Dallas tracts shown (Ellis, Hunt) are the next in their markets.",
          "   - **Houston.** The first Houston-area tract (Chambers 00022-07000-00000-220101, 740 acres) has 10% in",
          "     the floodplain, a floodway, and eight pipeline crossings taking 24 acres. The tract shown (Chambers",
          "     00023-00000-00800-350001) is the next with no floodplain; it carries four crossings taking 6 acres.",
          "   - **Fort Worth.** The first Fort Worth tract (Tarrant A 4-3, 587 acres) carries an access penalty on its",
          "     record (the nearest mapped public road is 1,129 m from its centroid); the one shown (Tarrant A 4-7B02)",
          "     is the next, with measured frontage.",
          "4. The ranking decided the order of consideration only. The film presents the tracts in a geographic",
          "   order and never states a score, a rank or the model's name.", "",
          "## 2. The eight tracts", "",
          "| # | Tract | Market | Roll acres | Outline acres | Jurisdiction | Water CCN | Sewer CCN | 1% floodplain | Floodway | Over 15% | Easements | Developable (est.) | Frontage |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, p in enumerate(P, 1):
        g = p["geometry"]; cons = {c["key"]: c for c in g["constraints"]}
        def ac(k):
            v = cons.get(k, {}).get("acres"); return "—" if v is None else f"{v:,.1f}"
        enc = ", ".join(f"{cons[k]['label'].lower()} {cons[k]['acres']:,.1f}" for k in ("pipelines", "transmission") if (cons.get(k, {}).get("acres") or 0) >= 0.5) or "none mapped"
        fr = "; ".join(f"{f['ft']:,} ft on {f['name']}" for f in g.get("frontage") or []) or ("not measured" if any("roads" in u for u in g.get("unmeasured") or []) else "none mapped")
        md.append(f"| {i} | {p['county']} {p['apn']} | {p['market']} | {p['acres']:,.1f} | {g['gross_acres']:,.1f} | {p['jurisdiction']} | {p['water_short']} ({p['water_pct'] or '—'}) | {p['sewer_short']} | "
                  f"{ac('sfha')} ({(cons.get('sfha', {}).get('share') or 0) * 100:.0f}%) | {ac('floodway')} | {ac('steep')} | {enc} | {g['net_developable_acres']:,.1f} ({(g['net_share'] or 0) * 100:.0f}%), largest piece {g['net_largest_piece_acres']:,.1f} | {fr} |")
    md += ["", "Acres on the roll are the district's legal acreage (StratMap LEGAL_AREA, 2026). Outline acres are the",
           "mapped polygon. Easements use typical grant widths (50 ft pipeline, 100 ft transmission). Developable",
           "acres are the portal's screening estimate: the outline less floodway, 1% floodplain, ground over 15%",
           "grade and easements, each acre counted once. Wetlands are not measured on this host.", "",
           "### Groundwater and drive times", "",
           "| # | Tract | Supply wells within 2 mi | On the tract | Median depth (ft) | Median yield (gpm) | Drive-time estimates |", "|---|---|---|---|---|---|---|"]
    for i, p in enumerate(P, 1):
        w = p["wells"]
        md.append(f"| {i} | {p['county']} {p['apn']} | {w.get('supply_wells') or 0} | {w.get('on_tract') or 0} | {w.get('median_depth_ft') or '—'} | {w.get('median_yield_gpm') or '—'} | {p['employment'].replace('nearest employment: ', '')} |")
    md += ["", "Wells are TWDB Submitted Drillers' Reports (supply uses only; the digitised record begins about 2000).",
           "Drive times are the portal's straight-line estimates (miles × 1.45 at 44 mph), not routed.", "",
           "### Open on every tract", ""]
    for i, p in enumerate(P, 1):
        md.append(f"- **{i}. {p['county']} {p['apn']}:** unknown inputs on the record: {', '.join(p['unknown'])}.")
    md += ["", "## 3. Sources and dates", "",
           "| Layer | Source | Date or vintage |", "|---|---|---|",
           "| Parcels, outlines, legal acres | TxGIO StratMap Land Parcels 2026; the appraisal districts' outlines | Roll 2026; outlines fetched 2026-10-08 (Travis, Comal) and 2026-10-13 (the rest) |",
           "| Flood | FEMA NFHL | Measured on the outline 2026-10-13 |",
           "| Grade | USGS 3DEP, 10 m (Horn slope) | Measured 2026-10-13 |",
           "| Pipelines, surveys | Railroad Commission of Texas public map service; GLO surveys via the RRC Surveys layer | Cached 2026-10-13 |",
           "| Transmission | HIFLD lines (Travis only; no grid cache for the other counties) | As held |",
           "| Roads and frontage | TxDOT roadway inventory and OpenStreetMap (Tarrant, Travis, Comal; no road cache for the other counties) | As held |",
           "| Water and sewer CCNs | PUC CCN service areas | As held in the index |",
           "| Water wells | TWDB Submitted Drillers' Reports | Cached 2026-10-13 |",
           "| Aerial | USDA NAIP, 0.6 m | 2022 |",
           "| Soils | USDA SSURGO, dominant component at the centroid | As held |",
           "| Employment | Census LODES | As held |", "",
           "## 4. What the film does not claim", "",
           "- **No score, rank or grade.** The tracts are presented as what they are; the screen's ranking chose the order of consideration and is not shown.",
           "- **A service area is not service.** A CCN is a duty to serve on request, not a connection, capacity or a will-serve letter. A city needs no CCN inside its own limits, so \"no certificated sewer provider\" inside a city means the city decides, not that there is no sewer.",
           "- **Developable acres are an estimate** on the mapped outline, not a survey, a delineation, a flood study or an engineering determination.",
           "- **Frontage is not access.** Where roads were not measured, access is a title question; where they were, frontage on a mapped road is still not legal access.",
           "- **Drive times are straight-line estimates.**",
           "- **Wells are context.** Depths and yields are the drillers' own reports, not a forecast of a new well.",
           "- **No prices.** Assessed values are on the portal and are not prices; the film shows none.",
           "- **One line was taken off the screen.** The portal prints the develop-and-sell-lots score in the site hero and in the land-records header. The recorder keeps the hero out of view and removes the score fragment from the records header before each records shot; the title card discloses this. Nothing else in the portal was changed.", "",
           "## 5. Limitations", "",
           "- Wetlands are not measured on this host; transmission lines only where a grid cache exists (Travis); roads only where a road cache exists (Tarrant, Travis, Comal).",
           "- Donley County is not in the state's parcel collection and Burnet's tracts are not loaded, so neither could appear.",
           "- Owner names are never shown or served; the gates read them only to exclude non-development holders."]
    open(out, "w").write("\n".join(md) + "\n")
    print("wrote", out)


main()
