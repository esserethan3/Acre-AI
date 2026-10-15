#!/usr/bin/env python3
"""Checks for the delivered-archive pipeline: page counting by range, page extraction, the page route
(duplicates, blank by image, resuming after an interruption), instrument boundaries, printed-page
mapping, field and clause extraction, index reconciliation and the archive search.
    python3 platform/etl/test_archive.py"""
from __future__ import annotations
import gzip, io, json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "portal"))
FAILS = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILS.append(name)


class LocalFile(io.FileIO):
    def __init__(self, p):
        super().__init__(p, "rb"); self.size = os.path.getsize(p); self.requests = 0


def page_image(text: str, w=1275, h=1650):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("L", (w, h), 255); d = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("DejaVuSans.ttf", 34)
    except OSError:
        f = ImageFont.load_default()
    for i, line in enumerate(text.split("\n")):
        d.text((90, 90 + i * 52), line, fill=0, font=f)
    return im


tmp = tempfile.mkdtemp(prefix="arch_test")
try:
    import lgs_manifest as M, lgs_pageimg as G, lgs_ocr as O, lgs_extract as E, lgs_reconcile as R

    # ---- page counting by range, and one page taken out of a volume
    pages = [page_image(f"{n}\nWARRANTY DEED\nKnow all men by these presents, page {n}.") for n in (1, 2, 3)]
    pdf = os.path.join(tmp, "vol.pdf")
    pages[0].save(pdf, save_all=True, append_images=pages[1:], resolution=150)
    check("page tree count read by range", M._MiniPDF(LocalFile(pdf)).count() == 3)
    one = G.PagePDF(LocalFile(pdf)).one_page_pdf(2)
    open(os.path.join(tmp, "one.pdf"), "wb").write(one)
    check("one page taken out is a one-page PDF", M._MiniPDF(LocalFile(os.path.join(tmp, "one.pdf"))).count() == 1)
    import subprocess
    from PIL import Image, ImageChops
    subprocess.run(["pdftoppm", "-r", "40", "-gray", "-png", "-singlefile", os.path.join(tmp, "one.pdf"), os.path.join(tmp, "a")], check=True)
    subprocess.run(["pdftoppm", "-f", "2", "-l", "2", "-r", "40", "-gray", "-png", "-singlefile", pdf, os.path.join(tmp, "b")], check=True)
    a, b = Image.open(os.path.join(tmp, "a.png")), Image.open(os.path.join(tmp, "b.png"))
    check("the page taken out renders as the page in the volume", a.size == b.size and not ImageChops.difference(a, b).getbbox())

    # ---- the page route: classes, duplicates, blank by image, resuming
    check("classify: typed", O.classify({"words": 300, "mean_conf": 90, "low_conf_share": 0.1}, 0.05) == "transcribed")
    check("classify: cursive", O.classify({"words": 150, "mean_conf": 31, "low_conf_share": 0.88}, 0.09) == "handwriting_unreadable")
    check("classify: blank needs an empty image, not just no words", O.classify({"words": 0, "mean_conf": 0, "low_conf_share": 1}, 0.001) == "blank"
          and O.classify({"words": 0, "mean_conf": 0, "low_conf_share": 1}, 0.05) == "image_mostly")
    check("printed label kept apart from the position", (O.printed_label([[100, 40, 60, 30, 92, "197"]], 3300) or {}).get("label") == "197")
    os.environ["ACRE_OCR_WORK"] = os.path.join(tmp, "work"); os.makedirs(os.environ["ACRE_OCR_WORK"], exist_ok=True)
    dup = [page_image("RELEASE OF LIEN\nThe same scan twice."), page_image("RELEASE OF LIEN\nThe same scan twice."), Image.new("L", (1275, 1650), 255)]
    vol2 = os.path.join(tmp, "vol2.pdf"); dup[0].save(vol2, save_all=True, append_images=dup[1:], resolution=150)
    county_dir = os.path.join(tmp, "records")
    O.out_dir = lambda county: os.path.join(county_dir, "pages")
    O.known_hashes = lambda county: {}
    class FakeDrive:
        raw = tmp
        def download(self, node, rel): return os.path.join(tmp, rel)
    rec = {"source_id": "Stest", "path": "vol2.pdf", "series": "Test Series", "format": "pdf", "pages": 3, "bytes": os.path.getsize(vol2), "drive_id": None}
    import time
    calls = []
    real = O.process_page
    def counted(args):
        calls.append(args[2]); return real(args)
    O.process_page = counted
    store = O.HashStore("Test")
    res1 = O.process_file("Test", rec, FakeDrive(), 1, store, True, time.time() - 1)       # the time is already up: one page, then stop
    check("an interrupted file is not written as done", not os.path.exists(O.result_path("Test", rec)) and "continuing" in res1, res1)
    first = list(calls)
    res2 = O.process_file("Test", rec, FakeDrive(), 1, store, True, time.time() + 600)
    check("a restart reads only the pages not yet read", res2 == "done" and not set(first) & set(calls[len(first):]), (first, calls))
    rows = [json.loads(l) for l in gzip.open(O.result_path("Test", rec), "rt")]
    check("every page accounted for, in order", [r["pos"] for r in rows] == [1, 2, 3])
    check("the second, identical scan is a duplicate of the first", rows[1]["status"] == "duplicate" and rows[1]["duplicate_of"] == rows[0]["page_id"], rows[1])
    check("the white page is blank by its image", rows[2]["status"] == "blank" and rows[2]["ink"] < 0.004, rows[2])
    O.process_page = real

    # ---- instrument boundaries
    def pg(pid, lines, status="transcribed"):
        return {"page_id": pid, "status": status, "lines": [[0, i * 40, 500, 30, 90, t] for i, t in enumerate(lines)]}
    seq = [pg("S1#p1", ["WARRANTY DEED", "That I, John Smith, grant to Mary Jones", "for the sum of Ten Dollars ($10.00)"]),
           pg("S1#p2", ["the land described", "FILED FOR RECORD March 3, 1950", "OIL, GAS AND MINERAL LEASE", "made this 1st day of June, 1951"]),
           pg("S1#p3", ["(cursive)"], "handwriting_unreadable"), pg("S1#p4", [], "duplicate"),
           pg("S1#p5", ["more of the lease", "royalty of one-eighth (1/8) of the oil", "RECORDED: June 9, 1951"])]
    segs = E.segment(seq)
    kinds = [(s["kind"], s.get("title")) for s in segs]
    check("two instruments; the duplicate page left with the page it repeats", kinds == [("instrument", "WARRANTY DEED"), ("instrument", "OIL, GAS AND MINERAL LEASE")], kinds)
    check("an instrument keeps every page it spans, an unreadable page inside it marked", segs[1]["pages"] == ["S1#p2", "S1#p3", "S1#p5"]
          and segs[1]["unread_pages"][0]["page_id"] == "S1#p3", segs[1])
    check("a deed closed by its stamp is stamp-closed", segs[0]["boundary_confidence"] == "stamp-closed")
    d = E.extract(segs[1])
    roy = [c for c in d["clauses"] if c["type"] == "royalty"]
    check("royalty clause kept with its fraction as written and its page", roy and "1/8" in roy[0]["fractions_as_written"] and roy[0]["page_id"] == "S1#p5", roy)
    dd = E.extract(segs[0])
    cons = [f for f in dd["fields"] if f["key"] == "consideration_stated"]
    check("consideration kept as written, said not to be a sale price", cons and "$10.00" in cons[0]["value"] and "not a sale price" in cons[0]["note"], cons)
    dates = {f["kind"]: f.get("value_iso") for f in dd["fields"] if f["key"] == "date"}
    check("a filing date is a filing date", dates.get("filed") == "1950-03-03", dates)
    t = E.extract({"lines": [("X#p1", 0, 90, "recorded in Volume 42, Page 119 of the Deed Records of Martin County, 160 acres, more or less")],
                   "kind": "instrument", "pages": ["X#p1"], "start": ["X#p1", 0]})
    ref = [f for f in t["fields"] if f["key"] == "reference"]
    check("a reference to another record, with its series", ref and ref[0]["volume"] == "42" and ref[0]["page"] == "119" and "Deed" in (ref[0]["record_series"] or ""), ref)
    check("stated acreage is labelled as stated", any(f["key"] == "acres_stated" and f["basis"] == "stated in the instrument" for f in t["fields"]))

    # ---- printed pages: neighbours outvote a misread number
    vol = {p: {"label": str(p + 2)} for p in range(1, 30)}
    vol[15]["label"] = "417"                                                     # a misread
    del vol[20]["label"]                                                         # not read at all
    lm = R.label_map(vol)
    check("a misread page number is replaced by its neighbours' offset", lm.get(17) and lm[17][0][0] == 15 and 417 not in lm, lm.get(17))
    check("a page with no number read takes its neighbours' offset", lm.get(22) and lm[22][0][0] == 20)
    check("the volume's own page 210 is not assumed to be file page 210", all(p != lab for lab, hits in lm.items() for p, _ in hits))
    check("candidate series follow the instrument's kind", R.candidates({"book": "DR", "type_code": "Oil Lse"})[0] == "OGL"
          and R.candidates({"book": "DR", "type_code": "D/T"})[0] == "DT" and R.candidates({"book": "OPR"}) == ["OPR"])

    # ---- the archive: build from the results, search, coverage, a document with no tract
    import docarchive as A
    rec_dir = os.path.join(tmp, "archive_records", "test")
    os.makedirs(os.path.join(rec_dir, "manifest")); os.makedirs(os.path.join(rec_dir, "pages", "S")); os.makedirs(os.path.join(rec_dir, "docs", "S"))
    with open(os.path.join(rec_dir, "manifest", "files.jsonl"), "w") as fh:
        fh.write(json.dumps({"source_id": "S1", "path": "Deed Records/DR Vol 9.pdf", "series": "Deed Records", "name": "DR Vol 9.pdf", "format": "pdf", "bytes": 1, "pages": 5}) + "\n")
        fh.write(json.dumps({"source_id": "S2", "path": "Deed Records/DR Vol 10.pdf", "series": "Deed Records", "name": "DR Vol 10.pdf", "format": "pdf", "bytes": 1, "pages": None, "page_error": "x"}) + "\n")
    with gzip.open(os.path.join(rec_dir, "pages", "S", "S1.jsonl.gz"), "wt") as fh:
        for r in seq:
            fh.write(json.dumps({**r, "pos": int(r["page_id"].split("p")[-1]), "text": "\n".join(l[5] for l in r["lines"])}) + "\n")
    with gzip.open(os.path.join(rec_dir, "docs", "S", "S1.jsonl.gz"), "wt") as fh:
        for k, s in enumerate(segs, 1):
            d = E.extract(s) if s["kind"] == "instrument" else s
            d.update({"doc_id": f"S1:d{k:04d}", "source_id": "S1"})
            fh.write(json.dumps(d) + "\n")
    A._records = lambda county: rec_dir
    A.DB_DIR = os.path.join(tmp, "db")
    A.build("Test")
    r = A.search("Test", q="royalty")
    check("full-text search finds the lease by a word in its clause", [x["title"] for x in r["docs"]] == ["OIL, GAS AND MINERAL LEASE"], r["docs"])
    check("the search states its coverage, and a file of unknown pages stops a claim of completeness",
          r["coverage"]["paged_files_unknown_count"] == 1 and r["coverage"]["complete"] is False, r["coverage"])
    dd = A.doc("Test", "S1:d0001")
    check("a document opens with its fields and pages though it matches no tract", dd and dd["fields"] and dd["page_info"][0]["page_id"] == "S1#p1")
    check("a page not read yet says so", A.page("Test", "S2#p3")["status"] == "awaiting processing")
    csv_text = A.export_doc_csv("Test", "S1:d0001")
    check("the export carries each value's page", "S1#p1" in csv_text and "machine, not reviewed" in csv_text)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\nall passed" if not FAILS else f"\n{len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
