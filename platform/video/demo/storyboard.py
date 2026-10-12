"""Write the timestamped storyboard and shot list: python3 storyboard.py <main _edit.json> <deep _edit.json> <out.md>

Each scene's start comes from the assembled film. Its narration comes from narration.json. Its shots are the
portal actions record.py performs and what each one shows.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NARR = json.load(open(os.path.join(HERE, "narration.json")))
SCN = {s["id"]: s for s in NARR["scenes"]}

SHOTS = {
    "preview": [
        ("Title card", "The flow: find land, understand constraints, compare, investigate records, decide, hand off. The recording date and speed are disclosed"),
        ("Compare page (`#/compare`, tray: Travis 0456180304, Comal 780802000100, Travis 0456080104); highlight the Gates row, then the Comal wastewater cell", "passed / passed / blocked: the owner is a non-development holder (waste or landfill); no sewer CCN · septic Very limited"),
        ("Anchor site page, deductions list; highlight 'service-area overlap only'", "water: service-area overlap only: no will-serve letter, capacity or line-extension cost on record"),
        ("Tasks page (`#/tasks`); highlight the task", "Send the will-serve requests …, due 2026-10-15, site Travis 0456180304, project Hill Country lots — Q4 2026"),
        ("Title card returns", "The cut into chapter 1"),
    ],
    "ask": [
        ("Home → click the search box, type the ask, press Enter", "AI Search runs. Chips: 500+ acres · region: Hill Country (16 counties) · strategy: develop and sell lots (ranked by its score) · use"),
        ("Highlight the chips; point at the region, then at 'ranked by its score'", "What the ask was read as: no score floor"),
        ("Highlight the funnel", "92,026 analysed · 3,010 meet the hard requirements · 3,010 ranked by the develop-and-sell-lots score · Tier 1: 25"),
        ("Highlight the header '92,026 parcels · 252 counties'; audit callout", "92,026 tracts of 500+ acres in 252 counties (TxGIO StratMap 2026); Donley (not in TxGIO's collection) and Burnet (roll not loaded) not covered"),
    ],
    "hill": [
        ("Scroll to Tier 1; highlight row 1, then row 2", "#1 Travis 0456180304, 1,012 ac, 66.7, range 49.1–84.3 · dsl-2, gates passed; #2 Comal 780802000100, 1,515 ac, 66.6, range 48.4–84.9"),
        ("Highlight row 1's gates and version; scroll to 'Qualified, next 75'", "Every row: score, range, model version, financial evidence, GATES PASSED; the next 75 qualified tracts follow the 25"),
    ],
    "whynot": [
        ("Open 'The edge of the ask'; highlight the acreage row and the nearest", "503 short on acreage, 218 within 25%, median miss 161.25 acres; nearest Uvalde A0766-0006-00 (0.19 acres short)"),
        ("Highlight 'passes the develop-and-sell-lots gates'", "193 parcels fail only a gate"),
        ("Open 'Why not this parcel?'; type Travis / 0456080104; Ask", "Travis County 0456080104, 1,107.5 acres, 4 of 5 hard requirements met; gates: not met"),
        ("Click 'Site Intelligence →'", "Hero: 65.0, BLOCKED BY A GATE"),
        ("Scroll to the Develop and sell lots card; highlight 'Blocked:'", "Blocked: the owner is a non-development holder (waste or landfill)"),
    ],
    "scenario": [
        ("Back to the search; open Scenario; Acres min 1000; Compare", "Meet the hard requirements 3,010 → 231 (−2,779); Tier 1 25 → 25; Leave Tier 1 (18), led by Travis 0464080504 (64.6, 840 ac); 7 of the base Tier 1 stay"),
        ("Acres min back to 500; Flood % 5; Compare", "Meet the hard requirements 3,010 → 2,946 (−64); Leave Tier 1 (14) opens with Travis 0456180304 (66.7) and Comal 780802000100 (66.6); 11 stay"),
    ],
    "anchor": [
        ("'Show on map'; frame Tier 1; fly to #1; click its point; popup", "Every ranked tract drawn and labelled by rank and score, the best in darker markers (Travis, Hays, Comal, Medina); the popup's 'Open site →'"),
        ("Open the site page; highlight the hero", "Travis 0456180304 · 1,012.2 acres (district legal) · Austin ETJ · 66.7 · range 49.1–84.3 · gates passed · readiness 54"),
        ("Scroll to the aerial", "NAIP 2022-06-08 with the district outline (cyan)"),
        ("Parcel geometry: highlight floodway, 1% floodplain, >15% grade, pipelines in turn", "0.0 / 87.8 (87.8 added) / 3.8 (2.9 added) / 5.3 (5.2 added) acres"),
        ("Highlight the 'Added' column, then 'Net developable', then the wetlands line", "915.7 net developable (estimate), 95.9 out; wetlands not measured on this host"),
        ("Highlight the frontage line", "road frontage 1,254 ft on SH 45; not a survey of access"),
        ("Back to the top → 'Land records' → overview map", "Survey A-218 (red), the tract (teal), RRC pipelines (purple), I-35 and SH 45 on the USGS imagery"),
    ],
    "water": [
        ("Water tab; highlight the tiles", "Creedmoor Maha WSC 100% · City of Austin 98% · 13 supply wells (3 on the tract) · 120 ft · 520 ft · 20 gpm"),
        ("Open 'water system' under Who serves it", "The centroid lies inside TX2270008 Creedmoor Maha WSC, boundary updated 2024-07-01"),
        ("Highlight the availability note", "None is a will-serve letter, a permit or water allocated to this tract"),
        ("Open 'wastewater capacity'", "Largest treatment works within 10 mi: Kyle (NPDES TX0119466), 9.5 mi"),
        ("Scroll to the wells table; box the three on-tract rows", "128977, 135225, 136837: 2007–08, 520/600/600 ft, water at 39/141/141 ft, 5/8/7 gpm (estimated)"),
        ("Highlight 'What backs this view'", "Levels taken while drilling; test yields are not sustained rates; the record starts about 2000"),
        ("'Site page →'; Verification card; 'Draft the letter' on Water will-serve; the letter; Save the draft", "A draft to Creedmoor-Maha WSC: will-serve for about 800 acre-ft/yr, connection point, fees"),
        ("'Draft the letter' on Sewer will-serve; Save", "Two drafts listed under Verification"),
    ],
    "score": [
        ("Develop and sell lots card; highlight the components table", "water 85 (0.60), physical 86 (0.85), entitlement 65 (1.00), financial 25 (0.30), location 73 (0.39), acquisition 30 (0.38)"),
        ("Highlight the financial row, the Financial label, then the 'county minimum unknown' deduction", "NO PRO FORMA RAN … 25 HELD AS A PLACEHOLDER; NOT A FINDING"),
        ("Open 'How the range is computed'", "The heuristic formula, not a statistical interval"),
        ("Open 'Every input'; highlight the unknown rows", "6 unknown: confirmed service, utility capacity, line-extension cost, active mineral lease and two more"),
        ("Back to the hero; highlight readiness", "Acre readiness 54 · INVESTIGATE"),
        ("Highlight the card title", "The other three strategies are engine-only (said, not shown)"),
    ],
    "compare": [
        ("'Compare Sites' → compare page; highlight the score row", "66.7 / 66.6 / 65.0 with ranges"),
        ("Highlight anchor cells: Water, Wastewater, 1% floodplain, Open questions", "CCN overlap, not confirmed service · City of Austin sewer CCN · 8.7% · will-serve letter · utility capacity · line-extension cost · mineral lease"),
        ("Highlight the Comal wastewater cell", "no sewer CCN · septic Very limited (soil survey)"),
        ("Highlight the Gates cell for Travis 0456080104, then its floodplain cell", "blocked: the owner is a non-development holder (waste or landfill) · unknown"),
        ("Highlight the Open questions row", "What would change each call"),
    ],
    "recreal": [
        ("Land records overview for the anchor; highlight A-218", "A-218 EXACT, 99% of the tract, No. 536 H M Dowman Survey, 997.7 ac inside"),
        ("Highlight the EXACT basis", "EXACT: the appraisal district's own legal description names this abstract or section"),
        ("Highlight the counts, then the clerk notice", "0 documents · 1 well on the tract · 24 mapped pipeline segments · no clerk records for Travis County yet"),
    ],
    "recsample": [
        ("Full-screen SAMPLE INSTRUMENT SET card", "Real: tract, survey, RRC wells. Sample: all 14 instruments, fictitious and watermarked"),
        ("Midland Documents tab → 'Show the sample instrument set'", "The sample banner; 14 instruments with match labels"),
        ("Analysis tab; highlight the flag", "Minerals reserved in the 1974 deed (#1): 1/2 of the oil, gas and other minerals"),
        ("Documents → Preview #1", "Page image with highlights; field 'Mineral reservation: 1/2 of the oil, gas and other minerals', 96.2%"),
        ("Back; highlight #14", "Road and surface use easement, 2016, Example Family Partners → Demo Operating LLC, EXACT"),
        ("Preview #9 (2010 lease); highlight 'Needs a human look'", "Handwriting in the margin, read at 80%; a reference to Vol 2950 Pg 210 not in the set"),
        ("Tick #1, #9, #14 → Build copy request", "Copy request — draft: the pages at the clerk's page rate; nothing ordered"),
        ("Runsheet tab; type a note on #1; Export to Excel", "Note saved; runsheet-Midland-00004110.013.1000-SAMPLE.xlsx downloaded"),
        ("Open the downloaded file", "Row 2: 'SAMPLE INSTRUMENTS — fictitious parties, shown to demonstrate the desk; not this tract's record'; row #1 with its effect on title and the note in 'Your notes'"),
    ],
    "handoff": [
        ("Search results; tick #1 and #2; 'Add to a project'; new project 'Hill Country lots — Q4 2026'", "Toast: 2 added"),
        ("'Save search'; name; project; Monitor ticked; Save", "Saved into the project, monitored"),
        ("Open row #1; 'Add a note'; type the decision; Add note", "The note listed on the parcel"),
        ("Acquisition card: Deadlines; type the task; due 2026-10-15; Add", "The task listed with its date"),
        ("'Generate Report' → memo page; scroll to Next steps", "Acquisition memo: screening result, 66.7, components, deductions, Next steps 1–6"),
        ("Project page", "Board: 2 identified · Saved searches: monitored · Deadlines: the task · Reports: the memo"),
        ("Reports → PDF (download) → open the file", "The downloaded PDF: page 1 (screening result, score, components, deductions, next steps)"),
    ],
    "close": [
        ("End card", "What the team knows · What remains unverified · The next decision · roadmap · data credits"),
    ],
    "deep": [
        ("Midland Section 13 overview; highlight the map, then the counts", "32 wells on the tract, 597 within 2 mi, 25 pipeline segments, 1 lateral"),
        ("Pay zones & wells tab; highlight the heat table", "Completions by reservoir and year: Spraberry and Strawn on the tract, 2011–2013"),
        ("Highlight Spraberry, then Strawn", "Spraberry 31 on the tract / 563 offset; Strawn 31 / 346"),
        ("Scroll to 'Wells on this tract'", "Operator, lease, status, completion date and reservoirs per well"),
        ("Highlight the note under 'By reservoir'", "Wells say nothing about who owns the minerals"),
    ],
}


def mmss(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def main():
    main_e, deep_e, out = sys.argv[1:4]
    md = ["# Acre AI demonstration: narration, timestamped storyboard and shot list", "",
          "This file is generated by `platform/video/demo/storyboard.py` from the assembled film.",
          "Times are in the edited film; the preview was recorded last and placed first.",
          "Every shot is a real interaction with the running portal. Its text is the result the",
          "portal showed in the recording.", ""]
    for title, path in (("Main film", main_e), ("Optional deep dive", deep_e)):
        e = json.load(open(path))
        md += [f"## {title} ({mmss(e['total'])})", ""]
        for sg in e["segments"]:
            sid = sg["scene"]; s = SCN[sid]; ch = s.get("chapter")
            head = f"{ch[0]}. {ch[1]}" if ch else {"preview": "Preview", "hill": "1 (cont.) The ranking", "scenario": "2 (cont.) Scenario",
                                                    "recsample": "7 (cont.) The labelled sample", "close": "Close"}.get(sid, sid)
            md += [f"### {mmss(sg['out'])} · {head}", ""]
            if s.get("tag"):
                md += [f"Status band: **{s['tag'][0]}**", ""]
            md += ["| Time | Narration |", "|---|---|"]
            for ln in [x for x in e["lines"] if x["scene"] == sid]:
                md.append(f"| {mmss(ln['rel'])} | {ln['cap']} |")
            md += ["", "| Portal action | Visible result |", "|---|---|"]
            md += [f"| {a} | {b} |" for a, b in SHOTS.get(sid, [])]
            md.append("")
    open(out, "w").write("\n".join(md))
    print("wrote", out)


main()
