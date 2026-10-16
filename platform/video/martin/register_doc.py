"""Write the research register's summary with its gaps, as it stood when the film was recorded.

    python3 register_doc.py <register json> <out .md>

<register json> is the portal's /api/records/dossier/Martin/sec70-blk-b answer. The full register, one row per
instrument, is the package's register.csv; this is the readable account of it: the scope and collections, the
stages kept apart, every instrument past the index, and every gap by kind.
"""
import collections, json, sys

STAGES = [("indexed", "indexed"), ("located", "pages located"), ("read", "read"), ("checked", "checked against the scan"),
          ("tied", "tied by its own description")]


def stage_of(r):
    return {"indexed": True, "located": r["located"]["status"] in ("confirmed", "page_located"), "read": bool(r.get("read")),
            "checked": bool(r.get("checked")), "tied": "own legal description" in (r.get("tied") or {}).get("status", "")}


def main():
    reg = json.load(open(sys.argv[1])); out = sys.argv[2]
    sc, rows = reg["scope"], reg["rows"]
    n = collections.Counter(k for r in rows for k, v in stage_of(r).items() if v)
    L = [f"# Research register: {sc['title']}", "",
         "As it stood when the film was recorded (16 October 2026). The full register, one row per instrument with its "
         "parties as indexed, its source file and PDF pages, is `exports/register.csv`; the gaps one by one are "
         "`exports/gaps.csv`. " + sc["not_a_title_opinion"], "",
         "## Where the research starts", "", sc["research_start"], "",
         "| Collection searched | Coverage |", "|---|---|"] + [f"| {c['name']} | {c['coverage']} |" for c in sc["collections"]]
    L += ["", "## The stages, kept apart", "",
          f"{reg['summary']['index_entries']} index entries name the section; they point to {len(rows)} instruments.", "",
          "| Stage | Instruments |", "|---|---|"] + [f"| {t} | {n[k]} |" for k, t in STAGES]
    L += ["", "An instrument can be indexed without its pages located, located without being read, read without its values "
          "checked against the scan, and named by the index without its own description matched yet. A referenced but "
          "unavailable instrument is still missing.", "",
          "## Every instrument past the index", "",
          "| Filed | Instrument | Recorded at | PDF pages (printed) | Part | Stage | Tie to the section | Cites / cited by |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if not stage_of(r)["located"]:
            continue
        src = r.get("source") or {}; fu = r.get("follow_ups") or {}
        pp = src.get("pdf_pages") or []
        L.append(f"| {r['filed'] or ''} | {r.get('title') or r['type']} | {(r['located'].get('series') or r['book'])} {r['volume']} p.{r['page']} | "
                 f"{src.get('path', '').split('/')[-1]} {pp[0] if pp else ''}{'–' + str(pp[-1]) if len(pp) > 1 else ''}"
                 f"{' (' + ', '.join(src.get('printed_pages') or []) + ')' if src.get('printed_pages') else ''} | {r['portion']} | {r['stage']} | "
                 f"{r['tied']['status']} | {len(fu.get('cites') or [])} / {len(fu.get('cited_by') or [])} |")
    gaps = collections.defaultdict(list)
    for g in reg["gaps"]:
        gaps[g["kind"]].append(g)
    L += ["", "## Gaps", "", "Resolving every identified reference does not prove that no unindexed, undelivered or later record exists.", ""]
    for k, gs in gaps.items():
        L += [f"### {k} ({len(gs)})", ""]
        if k == "volume not read yet":
            vols = collections.Counter(g["detail"].split(" p.")[0] for g in gs)
            L += ["Instruments indexed against the section whose volume has not been read yet, by volume:", "",
                  ", ".join(f"{v} ({c})" for v, c in sorted(vols.items(), key=lambda x: (-x[1], x[0]))), ""]
        elif k.startswith("citation"):
            L += [f"- {g['row'].strip('|').replace('|', ' ', 1).replace('|', ' p.')}: cites {('instrument number ' if str(g.get('detail')).isdigit() else '') + str(g.get('detail'))}, not found in the instruments read" for g in gs] + [""]
        else:
            L += [f"- {g.get('detail') or g['row']}" for g in gs] + [""]
    L += ["## Oil and gas context", "", f"Railroad Commission of Texas, retrieved {reg['rrc']['retrieved']}: {reg['rrc']['wells_on_tract']} wells "
          f"mapped on the section, {reg['rrc']['laterals_under']} horizontal laterals under it. {reg['rrc']['note']}", ""]
    open(out, "w").write("\n".join(L) + "\n")
    print("wrote", out, sum(1 for r in rows if stage_of(r)["located"]), "instruments past the index;", len(reg["gaps"]), "gaps")


if __name__ == "__main__":
    main()
