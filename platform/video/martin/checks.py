"""Write a research package's checks and findings from what was compared on the scans.

    python3 checks.py <county> <dossier id> <checks source .json>

The source lists, per instrument (named by an index entry's id, or by a page of it), the values compared with the
page image and how each compares, and the findings the film features, each with the words to find on the page.
This turns each into the archive's doc id and the page lines that hold it (found in the page's machine
transcription by its words), and writes checks.json and findings.json into the dossier. A value that is not
found on the page is reported, not written."""
import json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "portal"))
import docarchive as A                                                   # noqa: E402
import dossier as D                                                      # noqa: E402


def norm(s):
    return re.sub(r"[^a-z0-9/]+", " ", (s or "").lower()).strip()


def lines_for(county, page_id, words):
    """The indices of the page's lines that together hold the words (in order), from the machine transcription."""
    pg = A.page(county, page_id) or {}
    L = [norm(l[5]) for l in pg.get("lines") or []]
    want = norm(words).split()
    if not want:
        return []
    for i in range(len(L)):                                             # the run of lines, from line i, whose joined text holds the words
        acc, idx = "", []
        for j in range(i, min(len(L), i + 14)):
            acc = (acc + " " + L[j]).strip(); idx.append(j)
            if " ".join(want[:3]) not in acc and j == i:
                break
            if " ".join(want) in acc:
                return idx
    return []


def doc_of(county, item):
    c = A.connect(county)
    try:
        if item.get("index_id") and item.get("page_id"):                 # the instrument that holds the checked page, whatever the index anchored
            have = [r["doc_id"] for r in c.execute("SELECT doc_id, pages FROM docs WHERE source_id = ?", (item["page_id"].split("#")[0],))
                    if item["page_id"] in json.loads(r["pages"] or "[]")]
            ix = c.execute("SELECT doc_id FROM doc_index WHERE index_id = ?", (item["index_id"],)).fetchone()
            if ix and ix["doc_id"] in have:                              # a page shared by two instruments: the one the index names
                return ix["doc_id"]
            starts = [d for d in have if json.loads(c.execute("SELECT pages FROM docs WHERE doc_id = ?", (d,)).fetchone()["pages"] or "[]")[:1] == [item["page_id"]]]
            if starts or have:
                return (starts or have)[-1]
        if item.get("index_id"):
            r = c.execute("SELECT doc_id FROM doc_index WHERE index_id = ?", (item["index_id"],)).fetchone()
            if r:
                return r["doc_id"]
        if item.get("page_id"):
            for r in c.execute("SELECT doc_id, pages FROM docs WHERE source_id = ?", (item["page_id"].split("#")[0],)):
                if item["page_id"] in json.loads(r["pages"] or "[]"):
                    return r["doc_id"]
    finally:
        c.close()
    return None


def main():
    county, did, src = sys.argv[1], sys.argv[2], sys.argv[3]
    S = json.load(open(src))
    A.build(county)
    checks, findings, problems = {}, [], []
    for inst in S["instruments"]:
        doc_id = doc_of(county, inst)
        if not doc_id:
            problems.append(f"no archive instrument for {inst.get('index_id') or inst.get('page_id')}"); continue
        items = []
        for it in inst["items"]:
            if "lines" in it or "box" in it:                            # placed by hand where the machine transcription reads the page poorly
                items.append({k: v for k, v in {**it, "lines": it.get("lines") or []}.items() if k != "find"}); continue
            ln = lines_for(county, it["page_id"], it.get("find") or it["as_on_scan"]) if it.get("page_id") else []
            if it.get("page_id") and not ln:
                problems.append(f"{doc_id}: '{(it.get('find') or it['as_on_scan'])[:50]}' not found on {it['page_id']}")
            items.append({k: v for k, v in {**it, "lines": ln}.items() if k != "find"})
        checks[doc_id] = {"by": S["by"], "at": S["at"], "note": inst.get("note", ""), "summary": inst.get("summary", ""), "items": items}
        for f in inst.get("findings") or []:
            ln = lines_for(county, f["page_id"], f.get("find") or f["quote"])
            if not ln:
                problems.append(f"{doc_id}: finding '{f['title']}' not found on {f['page_id']}")
            findings.append({**{k: v for k, v in f.items() if k != "find"}, "doc_id": doc_id, "lines": ln, "check": S["by"] + ", " + S["at"]})
    for ix in S.get("index_lines") or []:                               # a handwritten index line: compared with the page image as a whole
        checks["index:" + ix["index_id"]] = {"by": S["by"], "at": S["at"], "note": ix.get("note", ""), "items": ix["items"]}
    if S.get("privacy_boxes"):
        checks["privacy_boxes"] = S["privacy_boxes"]
    d = D.dossier_dir(county, did)
    json.dump(checks, open(os.path.join(d, "checks.json"), "w"), indent=1)
    json.dump(findings, open(os.path.join(d, "findings.json"), "w"), indent=1)
    print(f"{len(checks)} instruments checked, {len(findings)} findings")
    for p in problems:
        print("  !", p)


if __name__ == "__main__":
    main()
