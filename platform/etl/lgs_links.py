#!/usr/bin/env python3
"""
lgs_links — what the assembled instruments say about each other and about the land, each link with
its evidence and a status, never more than the evidence carries.
    python3 platform/etl/lgs_links.py --county Martin
Writes data/records/<county>/links/:
  xrefs.jsonl.gz    a citation in one instrument ("Volume 982, Page 99, Official Public Records",
                    "Instrument No. 243401") and where it leads:
                      resolved            the cited page is read and lies in the instrument named
                      page_not_found      the cited volume is read and no page carries that number
                      not_read_yet        a volume it may be in is delivered but not read yet
                      not_delivered       no delivered volume of that number in the series it may be in
                      other_county        the citation names another county's records
                    a citation that does not say its record series is looked for in the citing
                    instrument's own series first, then the others in turn, and "series inferred" says so
  tracts.jsonl.gz   an instrument and a tract (the property files' tracts, cad_local/property_files):
                      corroborated        its index entry's land description places it on the tract, and
                                          its own text names land the tract's surveys hold
                      candidate           one of the two places it there, the other says nothing
                      conflict            its index entry places it there; the land its text names is not
                                          the tract's (an OCR slip, several tracts, or a wrong entry)
                      names_only          only a party's name ties it to the tract: not a match
                      same_survey_only    with no index entry for it, its text names the tract's survey but
                                          not which part of it: not a tract link
  review.jsonl.gz   what a person should look at: conflicts, names-only ties, citations unresolved in
                    volumes already read, uncertain boundaries, possible unindexed instruments
  summary.json
What an instrument states, and where it leads, is not a finding of present title.
"""
from __future__ import annotations
import argparse, collections, gzip, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "portal"))
import lgs_reconcile as R  # noqa: E402

LINKS = "links-1"
SERIES_WORDS = [(re.compile(r"official\s+public", re.I), "OPR"), (re.compile(r"deed\s+of\s+trust", re.I), "DT"),
                (re.compile(r"oil\s+and\s+gas", re.I), "OGL"), (re.compile(r"\bo[il14|]{1,2}\s*&\s*gas", re.I), "OGL"),   # "Oil & Gas", read "O41 & Gas"
                (re.compile(r"mechanic", re.I), "MML"),
                (re.compile(r"probate", re.I), "PM"), (re.compile(r"plat", re.I), "PLAT"), (re.compile(r"minutes", re.I), "DCM"),
                (re.compile(r"deed", re.I), "DR")]


def docs(county: str):
    for root, _, files in os.walk(os.path.join(R.base_dir(county), "docs")):
        for f in sorted(files):
            if f.endswith(".jsonl.gz"):
                with gzip.open(os.path.join(root, f), "rt") as fh:
                    for line in fh:
                        yield json.loads(line)


def series_of_doc(d: dict, man: dict) -> str | None:
    rec = man.get(d.get("source_id") or "")
    if rec:
        return R.vol_of(rec["path"])[0]
    return R.SERIES.get((d.get("tiff_folder") or "").split("/")[0])


def volume_maps(county: str, man: dict) -> dict:
    """(series, volume) -> {printed page: page_id} for every volume read (each copy, the first holding a page kept)."""
    out: dict = {}
    for (code, vol, _copy), files in R.volume_pages(county, man).items():
        pages = R.load_volume(files); lm = R.label_map(pages)
        m = out.setdefault((code, vol), {})
        for lab, hits in lm.items():
            m.setdefault(lab, pages[hits[0][0]]["page_id"])
    return out


def run(county: str) -> dict:
    man = R.manifest(county)
    delivered = {R.vol_of(r["path"])[:2] for r in man.values()} - {(None, None)}
    vmaps = volume_maps(county, man)
    all_docs = list(docs(county))
    by_page: dict = collections.defaultdict(list); by_inst: dict = {}; by_index: dict = {}
    first: dict = {}
    for d in all_docs:
        first[d["doc_id"]] = (d.get("pages") or [None])[0]
        for p in d.get("pages") or []:
            by_page[p].append(d["doc_id"])
        for e in d.get("index") or []:
            by_index[e["index_id"]] = d["doc_id"]
            if e.get("inst_no"):
                by_inst[str(e["inst_no"])] = d["doc_id"]
    xrefs, review = [], []
    for d in all_docs:
        own = series_of_doc(d, man)
        for i, f in enumerate(d.get("fields") or []):
            if f["key"] == "reference":
                vol = str(f.get("volume") or "").lstrip("0"); pg = int(f.get("page") or 0)
                named = next((code for rx, code in SERIES_WORDS if rx.search(f.get("record_series") or "")), None)
                order = [named] if named else [c for c in dict.fromkeys([own, "OPR", "DR", "OGL", "DT"]) if c]
                x = {"from_doc": d["doc_id"], "field": i, "page_id": f.get("page_id"), "lines": f.get("lines"), "as_written": f["value"],
                     "cited": {"series": named, "volume": vol, "page": pg, "county": f.get("county")}, "kind": "volume and page"}
                if f.get("county") and f["county"].lower() != county.lower() and not R._one_edit(f["county"].lower(), county.lower()):   # "Mertin" is Martin misread
                    x["status"] = "other_county"; xrefs.append(x); continue
                hit = next(((c, vmaps[(c, vol)].get(pg)) for c in order if (c, vol) in vmaps and vmaps[(c, vol)].get(pg)), None)
                if hit:
                    tgt = hit[1]; to = sorted((t for t in by_page.get(tgt, []) if t != d["doc_id"]), key=lambda t: first.get(t) != tgt)   # the one that begins there
                    x.update({"status": "resolved", "to_page_id": tgt, "to_doc": to[0] if to else None, "series": hit[0],
                              "how": ("series as written" if named else "series not written: inferred, the first read volume of that number holding the page")})
                elif any((c, vol) in vmaps for c in order) and any((c, vol) in delivered and (c, vol) not in vmaps for c in order):
                    x.update({"status": "not_read_yet", "candidates": [c for c in order if (c, vol) in delivered and (c, vol) not in vmaps]})
                elif any((c, vol) in vmaps for c in order):
                    x["status"] = "page_not_found"
                elif any((c, vol) in delivered for c in order):
                    x.update({"status": "not_read_yet", "candidates": [c for c in order if (c, vol) in delivered]})
                else:
                    x["status"] = "not_delivered"
                xrefs.append(x)
                if x["status"] == "page_not_found":
                    review.append({"kind": "citation not found in a volume read", "doc_id": d["doc_id"], "page_id": f.get("page_id"), "detail": f["value"]})
            elif f["key"] == "instrument_number":
                no = re.sub(r"\D", "", f["value"])
                tgt = by_inst.get(no)
                x = {"from_doc": d["doc_id"], "field": i, "page_id": f.get("page_id"), "lines": f.get("lines"), "as_written": f["value"],
                     "cited": {"instrument_number": no}, "kind": "instrument number"}
                if tgt and tgt != d["doc_id"]:
                    x.update({"status": "resolved", "to_doc": tgt, "how": "the instrument number its index entry gives"})
                elif tgt == d["doc_id"]:
                    continue                                                # its own number, printed on it
                else:
                    x["status"] = "not_located"
                xrefs.append(x)
        if d.get("boundary_confidence") == "uncertain":
            review.append({"kind": "instrument boundary uncertain", "doc_id": d["doc_id"], "page_id": (d.get("pages") or [None])[0], "detail": d.get("boundary_start")})
        for s in d.get("possible_unindexed_starts") or []:
            review.append({"kind": "possible instrument without an index entry", "doc_id": d["doc_id"], "page_id": s["page_id"], "detail": s["text"]})
    out = os.path.join(R.base_dir(county), "links"); os.makedirs(out, exist_ok=True)
    if _property_files(county):
        tracts, review = tract_links(county, all_docs, by_index, review)
    else:
        # a machine without the property files (cad_local, not in the repository) keeps the tract links built where they
        # are, and their review items, rather than writing none: they are rebuilt on the next run that has the files
        tracts = _read(os.path.join(out, "tracts.jsonl.gz"))
        review += [r for r in _read(os.path.join(out, "review.jsonl.gz")) if r["kind"].startswith("tract link")]
        print("no property files here: the tract links are kept as they were built", file=sys.stderr)
    for name, rows in (("xrefs", xrefs), ("tracts", tracts), ("review", review)):
        with gzip.open(os.path.join(out, name + ".jsonl.gz.tmp"), "wt") as fh:
            for r in rows:
                fh.write(json.dumps(r, separators=(",", ":")) + "\n")
        os.replace(os.path.join(out, name + ".jsonl.gz.tmp"), os.path.join(out, name + ".jsonl.gz"))
    s = {"built": time.strftime("%Y-%m-%d %H:%M"), "links": LINKS, "documents": len(all_docs),
         "citations": dict(collections.Counter(f"{x['kind']}: {x['status']}" for x in xrefs)),
         "tract_links": dict(collections.Counter(t["status"] for t in tracts)),
         "review_queue": dict(collections.Counter(r["kind"] for r in review)),
         "tracts_considered": len(_property_files(county)), "tract_links_kept_from_last_run": not _property_files(county),
         "note": "links from the instruments read so far; a tract link is a lead with its evidence, not a title finding"}
    json.dump(s, open(os.path.join(out, "summary.json"), "w"), indent=1)
    return s


def _read(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with gzip.open(path, "rt") as fh:
        return [json.loads(line) for line in fh]


def _property_files(county: str) -> list[str]:
    d = os.path.join(ROOT, "cad_local", "property_files", county)
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".json")] if os.path.isdir(d) else []


def _placeable(u: dict) -> bool:
    """A description that could place land by itself: an abstract, a survey, or a section with block and township."""
    return bool(u["abstract"] or u["survey"] or (u["sections"] and re.search(r"\bT\d", u["block"] or "")))


def _consistent(u: dict, keys: list) -> bool:
    """The description names one of the tract's sections, in its block where it names one."""
    return any(sec and sec in u["sections"] and (not u["block"] or not blk or u["block"].split()[0] == blk.split()[0]) for _, _, sec, blk, _ in keys)


def tract_links(county: str, all_docs: list[dict], by_index: dict, review: list) -> tuple[list, list]:
    """Each instrument's tracts: from its index entry (the property file's match) and from the land its own text names."""
    import instruments as I
    by_inst: dict = collections.defaultdict(list); tract_surveys: dict = {}
    for p in _property_files(county):
        pf = json.load(open(p)); apn = pf.get("apn")
        tract_surveys[apn] = pf.get("surveys") or []
        for r in pf.get("instruments") or []:
            if r.get("inst") and r.get("match"):
                by_inst[r["inst"]].append((apn, r["match"], r.get("match_why")))
    keys = {apn: I._survey_keys(sv) for apn, sv in tract_surveys.items() if sv}
    # the tracts a description could name, found by abstract, survey or section and block, before the matcher is asked
    by_abs: dict = collections.defaultdict(set); by_sur: dict = collections.defaultdict(set); by_secblk: dict = collections.defaultdict(set)
    for apn, k in keys.items():
        for ab, sv, sec, blk, _ in k:
            if ab: by_abs[ab].add(apn)
            if sv: by_sur[sv.replace(" ", "")[:4]].add(apn)
            if sec: by_secblk[(sec, (blk.split() or [""])[0])].add(apn)
    out = []
    for d in all_docs:
        lands = [f for f in d.get("fields") or [] if f["key"] == "land" and f.get("parsed")]
        text_hits: dict = {}
        for f in lands:                                                        # the land the instrument's own text names
            row = {"legal": f["parsed"], "legal_raw": f["value"]}
            u = I._unit(f["parsed"])
            cands = set(by_abs.get(u["abstract"], ())) | set(by_sur.get(u["survey"].replace(" ", "")[:4], ()) if u["survey"] else set())
            for sec in u["sections"]:
                cands |= by_secblk.get((sec, (u["block"].split() or [""])[0]), set())
            for apn in sorted(cands):
                m = I.match(dict(row), tract_surveys[apn], set(), keys[apn])
                if m["label"] in ("EXACT", "ABSTRACT"):
                    level = "section" if m["label"] == "EXACT" else "survey"
                    cur = text_hits.get(apn)
                    if cur is None or (level == "section" and cur["level"] == "survey"):
                        text_hits[apn] = {"page_id": f.get("page_id"), "lines": f.get("lines"), "as_written": f["value"][:200], "why": m["why"], "level": level}
        placeable = [f for f in lands if _placeable(I._unit(f["parsed"]))]
        idx_hits: dict = {}
        for iid in d.get("index_ids") or []:
            for apn, label, why in by_inst.get(iid, []):
                idx_hits.setdefault(apn, (label, why, iid))
        for apn in sorted(set(text_hits) | set(idx_hits)):
            ix, tx = idx_hits.get(apn), text_hits.get(apn)
            if ix and ix[0] == "NAME ONLY" and not tx:
                status = "names_only"
            elif ix and ix[0] in ("EXACT", "ABSTRACT") and tx:
                status = "corroborated"
            elif ix and ix[0] in ("EXACT", "ABSTRACT") and placeable and not any(_consistent(I._unit(f["parsed"]), keys.get(apn, [])) for f in lands):
                status = "conflict"                                         # its text names land that can be placed, and none of it is this tract
            elif not ix and tx and tx["level"] == "survey":
                status = "same_survey_only"                                 # its text names the survey, not which part: not a tract link
            else:
                status = "candidate"
            if status == "candidate" and ix and not tx and lands:
                cons = next((f for f in lands if _consistent(I._unit(f["parsed"]), keys.get(apn, []))), None)
                if cons:
                    tx = {"page_id": cons.get("page_id"), "lines": cons.get("lines"), "as_written": cons["value"][:200],
                          "why": "its text names the tract's section and block, without the survey or township that would place it", "level": "consistent"}
            e = {"doc_id": d["doc_id"], "apn": apn, "status": status,
                 "index": {"index_id": ix[2], "match": ix[0], "why": ix[1]} if ix else None,
                 "text": tx, "text_lands": len(lands)}
            out.append(e)
            if status == "conflict":                                       # a names-only tie is recorded, not queued: names alone place nothing
                review.append({"kind": "tract link: " + status.replace("_", " "), "doc_id": d["doc_id"], "apn": apn,
                               "page_id": (tx or {}).get("page_id") or (d.get("pages") or [None])[0], "detail": (ix or ("", "", ""))[1]})
    return out, review


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--county", required=True)
    print(json.dumps(run(ap.parse_args().county), indent=1))


if __name__ == "__main__":
    main()
