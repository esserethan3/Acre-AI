"""Write the Martin film's transcript and shot list from the assembled edit.

    python3 docs.py <edit json> <out dir>

<edit json> is the assembler's <basename>_edit.json (the film time of every narration line). Writes
transcript.md (the narration by chapter, with film times) and storyboard.md (the shot list: film time,
narration, what the screen shows, and the evidence each shot rests on, from SHOTS below).
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NARR = json.load(open(os.path.join(HERE, "narration.json")))
SCN = {s["id"]: s for s in NARR["scenes"]}

# (scene, line) -> (what the screen shows, the evidence behind it). A line without its own entry continues the shot before it.
SHOTS = {
    ("open", 0): ("The 1966 lease (OGL 42 pp.162-163) in the archive viewer: page image, the lines with individuals' names covered", "OGL 42 p.162 scan"),
    ("open", 1): ("Highlight on the land line, then on the royalty clause, from the scan check card", "OGL 42 p.162, checked against the scan"),
    ("open", 2): ("Same page", ""),
    ("property", 0): ("Land records: Abstract & survey search, County Martin, Abstract 346, Survey Bauer & Cockrell, Block B, Section 70 typed and run", "GLO surveys as mapped by the RRC"),
    ("property", 1): ("Result: A-346 EXACT; parcels drawn in the abstract; the tract opened; Abstracts on this tract (A-346, 97%)", "StratMap 2026 parcels; GLO/RRC survey"),
    ("property", 2): ("Research package tab: the four appraisal accounts, legal acres and 2026 market values", "StratMap Land Parcels 2026 (Martin CAD roll)"),
    ("property", 3): ("Same table and the source note: surface values, minerals appraised separately", "StratMap Land Parcels 2026"),
    ("property", 4): ("Overview tab: the map with the section, wells and laterals; the counts card (8 wells, 20 laterals)", "RRC well locations and horizontal laterals"),
    ("package", 0): ("Research package: research start and collections searched with their coverage", "scope.json"),
    ("package", 1): ("The headline: instruments from index entries naming the section", "register"),
    ("package", 2): ("The stage pipeline: indexed → pages located → read → checked → tied", "register"),
    ("package", 3): ("Kind-of-interest and part-of-section filters", "register"),
    ("package", 4): ("Gaps card", "register gaps"),
    ("package", 5): ("Gaps: the search limits, open", "scope.json search_limits; index books 10-15, 1A page images"),
    ("package", 6): ("The 1969-1992 limit highlighted", "index entry counts by book"),
    ("index", 0): ("From the register, Index p.53 line 7 opened: index book 7 DIRECT p.53, names covered; the index entries read from the page beside it", "Index Books/7 DIRECT (1948-1951).pdf p.53"),
    ("index", 1): ("Line 7 outlined on the scan (description, 960, Min. D., 10 25 48, 10 30 48, 55, 247)", "index book 7 p.53 line 7, checked against the scan"),
    ("index", 2): ("Entries card: line 7 with its check; then line 8 with its check (ditto marks; the machine's reading shown as differing)", "index book 7 p.53 lines 7-8, checked against the scan"),
    ("index", 3): ("Line 8's check row", "checks.json index:...-0053-08"),
    ("deed", 0): ("DR 55 p.247 opened in the viewer: Checked against the scan card beside the page", "DR 55 pp.247-248"),
    ("deed", 1): ("Interest conveyed clicked: the fraction line highlighted on the scan", "DR 55 p.247, checked"),
    ("deed", 2): ("Land clicked: the land lines highlighted", "DR 55 p.247, checked"),
    ("deed", 3): ("Machine transcription panel; a transcription line clicked and found on the page", "DR 55 p.247 transcription"),
    ("deed", 4): ("Acreage as stated clicked; the check card", "DR 55 p.247, checked"),
    ("deed", 5): ("Filed clicked: p.248 filing stamp highlighted; then the lease clause", "DR 55 p.248, checked"),
    ("minerals", 0): ("Register filtered to Minerals and royalty: the 1948-1950 deeds", "register"),
    ("minerals", 1): ("The DR 55 p.247 row: read, checked, tied by its own description", "register"),
    ("minerals", 2): ("Its parties column (covered) and part of the section", "register"),
    ("release", 0): ("Register filtered to Oil and gas leases: the 1948 row (OGL 15 p.154); opened", "OGL 15 p.154"),
    ("release", 1): ("Land, primary term and royalty highlighted on the scan from the check card", "OGL 15 p.154, checked"),
    ("release", 2): ("Cites / cited by card: the 1958 release cites this lease; clicked", "links: the release's citation resolved"),
    ("release", 3): ("The 1958 release (OGL 30 p.23): the citation of the 1948 lease and the land highlighted", "OGL 30 p.23, checked"),
    ("release", 4): ("The release's Cites card: volume 15 page 154 resolved to the 1948 lease", "links"),
    ("leases", 0): ("Register filtered to Oil and gas leases: the 1966 leases to Pan American", "register"),
    ("leases", 1): ("OGL 42 p.162 opened; Made highlighted", "OGL 42 p.162, checked"),
    ("leases", 2): ("Land, then Primary term highlighted (the handwritten 5)", "OGL 42 p.162, checked"),
    ("leases", 3): ("Royalty on oil highlighted", "OGL 42 p.162, checked"),
    ("leases", 4): ("Filed: p.163 stamp highlighted", "OGL 42 p.163, checked"),
    ("leases", 5): ("Same page", ""),
    ("wells", 0): ("Research package: Oil and gas context card; Lucy #1, Stone \"70\" #1 rows", "rrc.json (RRC map service, W-1), retrieved 2026-10-16"),
    ("wells", 1): ("Balcones W Unit A row (PetroLegacy, 2021, allocation)", "rrc.json"),
    ("wells", 2): ("Balcones E Unit D: its P-16 carries Grace #1 and Stone 70 #1 (highlighted)", "RRC P-16 attachments"),
    ("wells", 3): ("The card's note", "rrc.json note"),
    ("export", 0): ("Research package (ZIP) clicked and downloaded", "package.zip"),
    ("export", 1): ("The package's index.html opened from the download: findings, gaps, register; parties covered", "package.zip index.html"),
    ("export", 2): ("The lease's PDF from the package, its pages shown with names covered", "package.zip instruments/*.pdf"),
    ("close", 0): ("End card: obtained and checked, still open, not claimed", "register summary"),
    ("close", 1): ("End card", ""),
}


def mmss(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def main():
    ed = json.load(open(sys.argv[1])); out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    lines = sorted(ed["lines"], key=lambda x: x["rel"])
    seg_start = {s["scene"]: s["out"] for s in ed["segments"]}
    tr = [f"# {NARR['title']}: transcript", "", f"Running time {mmss(ed['total'])}. Narration as spoken (the captions carry the same words, with figures as figures).", ""]
    sb = [f"# {NARR['title']}: shot list", "", "Film time · narration (caption text) · what the screen shows · the evidence it rests on. Every shot is the live portal, "
          "recorded in one take with the privacy mode on; the export shots are the downloaded package opened from disk.", "",
          "| Time | Narration | On screen | Evidence |", "|---|---|---|---|"]
    last = None
    for x in lines:
        sc = SCN[x["scene"]]
        if x["scene"] != last:
            ch = sc.get("chapter")
            head = f"{ch[0]}. {ch[1]}" if ch else {"open": "Opening", "deed": "The deed (continued)"}.get(x["scene"], x["scene"])
            tr += ["", f"## {head} ({mmss(seg_start[x['scene']])})", ""]
            if ch:
                sb.append(f"| {mmss(seg_start[x['scene']])} | **{ch[0]}. {ch[1]}** (chapter title: {ch[2]}) | | |")
            last = x["scene"]
        say = sc["lines"][x["i"]]["say"]
        tr.append(f"**{mmss(x['rel'])}** {say}")
        tr.append("")
        shot, ev = SHOTS.get((x["scene"], x["i"]), ("", ""))
        sb.append(f"| {mmss(x['rel'])} | {x['cap']} | {shot} | {ev} |")
    open(os.path.join(out, "transcript.md"), "w").write("\n".join(tr).rstrip() + "\n")
    open(os.path.join(out, "storyboard.md"), "w").write("\n".join(sb) + "\n")
    print("wrote transcript.md and storyboard.md,", len(lines), "lines")


if __name__ == "__main__":
    main()
