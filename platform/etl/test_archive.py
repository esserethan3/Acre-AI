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

    # ---- the per-page TIFFs the manifest leaves uncounted are queued, and counted when read
    old_root = O.ROOT; O.ROOT = os.path.join(tmp, "qroot")
    md = os.path.join(O.ROOT, "data", "records", "q", "manifest"); os.makedirs(md)
    with open(os.path.join(md, "files.jsonl"), "w") as fh:
        fh.write(json.dumps({"source_id": "T1", "path": "Deed Trust/DT Vol 5/0001.tif", "series": "Deed Trust", "ext": ".tif", "bytes": 9,
                             "pages": None, "page_error": "deferred: a small TIFF"}) + "\n")
    q = O.queue("Q")
    check("a deferred per-page TIFF is queued", [r["source_id"] for r in q] == ["T1"] and q[0]["format"] == "tiff", q)
    with open(os.path.join(md, "counted_at_processing.jsonl"), "w") as fh:
        fh.write(json.dumps({"source_id": "T1", "pages": 1, "format": "tiff"}) + "\n")
    check("its page count, read when it was processed, joins the manifest", O.manifest("Q")[0]["pages"] == 1)
    O.ROOT = old_root

    # ---- a ruled table: its rules are erased before it is read again, a plain page is left alone
    from PIL import Image, ImageDraw
    tab = Image.new("L", (2400, 1800), 255); dr = ImageDraw.Draw(tab)
    for y in range(100, 1700, 80): dr.line([(100, y), (2300, y)], fill=0, width=3)
    for x in range(100, 2400, 300): dr.line([(x, 100), (x, 1660)], fill=0, width=3)
    check("a ruled table's rules are found and erased", O.erase_rules(tab) is not None and int((__import__("numpy").asarray(O.erase_rules(tab)) < 128).sum()) < 2000)
    check("a typed page without rules is not taken for a table", O.erase_rules(page_image("WARRANTY DEED\nThat I, John Smith").convert("L")) is None)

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
    t2 = E.extract({"lines": [("X#p1", 0, 90, "Given under my hand and seal of office this 4th day of May 1948. Jim Tom Notary Public, Martin County, Texas."),
                              ("X#p1", 1, 90, "PILED: June 25, 1948 at 9:25 A.M.")], "kind": "instrument", "pages": ["X#p1"], "start": ["X#p1", 0]})
    kinds = {f["value_iso"]: f["kind"] for f in t2["fields"] if f["key"] == "date"}
    check("a date's kind is the cue nearest it (a filing stamp after a notary's block), the reader's P for F included",
          kinds.get("1948-06-25") == "filed" and kinds.get("1948-05-04") == "acknowledged", kinds)
    mb = E.extract({"lines": [("X#p1", 0, 90, "Beginning at the SW corner; Thence N. 13° W. 3395 feet; Thence N 77 E 1311 feet; Thence S. 13° E. 3395 feet;"),
                              ("X#p1", 1, 90, "Thence S 77 W 1311 feet to the place of beginning, containing 102.2 net mineral acres")],
                    "kind": "instrument", "pages": ["X#p1"], "start": ["X#p1", 0]})
    m2 = [f for f in mb["fields"] if f["key"] == "metes_and_bounds"]
    check("a metes-and-bounds description's calls are read and its closure computed, marked historical",
          m2 and len(m2[0]["calls"]) == 4 and m2[0]["closure"] == "closes as read" and m2[0]["shape"] == "closed tract" and "not a survey" in m2[0]["note"], m2)
    check("net mineral acres are told from acres", any(f.get("acreage_kind") == "net mineral acres" for f in mb["fields"] if f["key"] == "acres_stated"))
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

    # ---- printed pages: a digit misread on a run of pages does not outvote the order of the volume
    vol = {p: {"label": str(p)} for p in range(100, 220)}
    for p in range(150, 175, 2):
        vol[p]["label"] = "4" + str(p)[1:]                                       # 152 read as 452, again and again
    vol[180]["label"] = "177"                                                    # a misread that fits between its neighbours
    vol[190]["label"] = "48"                                                     # a fragment
    lm = R.label_map(vol)
    check("a run of the same misread digit is not taken as the page", lm.get(152) and lm[152][0][0] == 152 and 452 not in lm, lm.get(452))
    check("a misread that fits the order but breaks the count is set aside", lm.get(180) and lm[180][0][0] == 180 and lm.get(177) and lm[177][0][0] == 177, (lm.get(177), lm.get(180)))
    check("a page whose count closes is numbered though its own reading is a fragment", lm.get(190) and lm[190][0][0] == 190 and "set aside" in lm[190][0][1], lm.get(190))
    check("no printed page placed at two positions", all(len(h) == 1 for h in lm.values()))

    # ---- printed pages: stray single digits read off the text do not make a page count
    vol = {p: {} for p in range(1, 533)}
    for p, lab in ((16, "5"), (65, "4"), (98, "5"), (124, "8"), (163, "163"), (226, "228"), (243, "17"), (417, "83"), (464, "3")):
        vol[p]["label"] = lab
    lm = R.label_map(vol)
    check("an index date's year is read however the index writes it",
          (R._year("02/25/1966"), R._year("1966-02-25"), R._year("2/25/66"), R._year("")) == (1966, 1966, 1966, None))
    check("an entry without a year takes its index book's years", R._years({"filed": "7 16", "index_id": "IB-6_DIRECT_(1935-1948)-0189-12"}) == (1935, 1948))
    check("a volume whose page numbers were hardly read is taken by position, and says so",
          lm.get(162) and lm[162][0][0] == 162 and "too few printed page numbers" in lm[162][0][1], lm.get(162))

    # ---- printed pages: the documents' own page numbers, restarting run after run, are not the volume's (OPR 718)
    vol = {p: {} for p in range(1, 797)}
    for start, first, n in ((115, 10, 28), (160, 10, 14)):                         # an amendment's pages 10-37, then an exhibit's 10-23
        for k in range(n):
            vol[start + k]["label"] = str(first + k)
    vol[415]["label"] = "39"                                                     # an easement exhibit's page 39
    lm = R.label_map(vol)
    lm625 = R.label_map({p: {"label": str(3500 + p // 6)} if p % 6 == 1 else {} for p in range(1, 812)})   # instrument numbers, 183503 read as 3503
    check("instrument numbers printed at the top of the pages are not taken as page numbers (OPR 625)",
          lm625.get(29) and lm625[29][0][0] == 29 and 3503 not in lm625, lm625.get(29))
    lm1021 = R.label_map({p: {"label": "15"} if p % 9 == 4 else {} for p in range(1, 810)})            # a form's "15" on every easement
    check("a number read on many pages is a form's text, not a page number (OPR 1021)",
          lm1021.get(19) and lm1021[19][0][0] == 19 and "too few printed page numbers" in lm1021[19][0][1], lm1021.get(19))
    check("numbers that restart run after run are taken as the documents' own, and the position as the page",
          lm.get(34) and lm[34][0][0] == 34 and "documents' own page numbers" in lm[34][0][1] and lm.get(48) and lm[48][0][0] == 48,
          (lm.get(34), lm.get(48)))

    # ---- printed pages: the stamp's hundreds digit misread or lost on runs of pages (OPR 202)
    vol = {p: {} for p in range(1, 789)}
    for p in range(10, 789, 12):
        vol[p]["label"] = str(p)                                                 # read right
    for p in range(110, 197, 2):
        vol[p]["label"] = "4" + str(p)[1:]                                       # 118 read as 418
    for p in range(313, 399, 5):
        vol[p]["label"] = "2" + str(p)[1:]                                       # 313 read as 213
    for p in range(593, 781, 10):
        vol[p]["label"] = str(p)[1:]                                             # 593 read as 93
    lm = R.label_map(vol)
    check("a hundreds digit misread or lost on runs of pages does not move the pages it names (OPR 202)",
          all(lm.get(p) and lm[p][0][0] == p for p in (118, 222, 313, 418, 461, 593, 770)),
          {p: lm.get(p) and lm[p][0][0] for p in (118, 222, 313, 418, 461, 593, 770)})
    check("a page read with the wrong hundreds digit says how it was taken",
          lm.get(118) and "read as 418" in lm[118][0][1] and lm.get(593) and "read as 93" in lm[593][0][1], (lm.get(118), lm.get(593)))

    # ---- printed pages: a stray number first in the chain does not shift or blank the first pages (OPR 297, 298, 299)
    vol = {p: {} for p in range(1, 803)}
    for p in range(15, 803, 4):
        vol[p]["label"] = str(p)                                                 # the volume's own numbers, page = position
    vol[9]["label"] = "7"                                                        # OPR 298: "7" read off a form's "(7/69-04)"
    lm = R.label_map(vol)
    check("a stray first number does not shift the pages counted back from it (OPR 298)",
          all(lm.get(p) and lm[p][0][0] == p for p in (1, 3, 9, 11, 13)), {p: lm.get(p) and lm[p][0][0] for p in (1, 3, 9, 11, 13)})
    vol = {p: {} for p in range(1, 803)}
    for p in range(10, 803, 3):
        vol[p]["label"] = str(p)
    vol[1]["label"] = "4"                                                        # OPR 299: "4" read on page 1
    lm = R.label_map(vol)
    check("a stray first number that does not close with the next leaves no page before it unnumbered (OPR 299)",
          all(lm.get(p) and lm[p][0][0] == p for p in range(1, 10)) and "misreading of 1" in lm[1][0][1],
          {p: lm.get(p) and lm[p][0][0] for p in range(1, 10)})
    vol = {p: {} for p in range(1, 807)}
    for p in range(117, 807, 3):
        vol[p]["label"] = str(p)
    vol[112]["label"] = "557"                                                    # OPR 297: instrument 110557's stamp, "557"
    lm = R.label_map(vol)
    check("a reading out of order with the first number read is set aside, and the page counted back (OPR 297)",
          lm.get(112) and lm[112][0][0] == 112 and "out of order" in lm[112][0][1] and [p for p, _ in lm.get(557, [])] == [557],
          (lm.get(112), lm.get(557)))
    vol = {p: {} for p in range(1, 40)}
    for p in (1, 10, 13, 16, 19):
        vol[p]["label"] = str(p + 2)                                             # pages missing from the scan: the count from
    vol[1]["label"] = "1"                                                        # page 1 does not close, and page 1 is kept
    lm = R.label_map(vol)
    check("a first number is kept where the count back from the next does not reach page 1",
          lm.get(1) and lm[1][0][0] == 1 and not any(lm.get(p) for p in range(3, 12)), {p: lm.get(p) for p in (1, 3, 11)})
    vol = {p: {} for p in range(1, 759)}
    for p in range(10, 741, 3):
        vol[p]["label"] = str(p)
    for p in (750, 754, 756, 758):
        vol[p]["label"] = str(p + 40)                                            # OPR 301: the tens digit's 5 read as 9
    lm = R.label_map(vol)
    check("a digit misread the same way on a run of pages does not outvote the count (OPR 301)",
          all(lm.get(p) and lm[p][0][0] == p for p in (741, 745, 749, 750, 758)) and 790 not in lm and "one digit differs" in lm[750][0][1],
          {p: lm.get(p) and lm[p][0][0] for p in (741, 745, 750, 758)})
    vol = {p: {} for p in range(1, 817)}
    for p in range(10, 817, 7):
        vol[p]["label"] = str(p)
    for p in (161, 163, 166, 263, 268):
        vol[p]["label"] = str(p - 10)                                            # OPR 123: the tens digit's 6 read as 5, twice over
    lm = R.label_map(vol)
    check("the same digit misread in two places of a volume is set right in both (OPR 123)",
          all(lm.get(p) and lm[p][0][0] == p for p in (161, 163, 263, 268)), {p: lm.get(p) and lm[p][0][0] for p in (161, 163, 263, 268)})
    vol = {p: {} for p in range(1, 600)}
    for p in range(10, 300, 4):
        vol[p]["label"] = str(p)
    for p in range(302, 600, 4):
        vol[p]["label"] = str(p + 30)                                            # thirty pages missing from the scan: every decade
    lm = R.label_map(vol)                                                        # shifted by a different digit, not a misread
    check("pages missing from the scan are not taken as a misread digit",
          lm.get(332) and lm[332][0][0] == 302 and lm.get(560) and lm[560][0][0] == 530 and not any("one digit differs" in h for hs in lm.values() for _, h in hs),
          (lm.get(332), lm.get(560)))
    vol = {p: {} for p in range(1, 811)}
    for p in list(range(10, 88, 1)) + list(range(131, 811, 3)):
        vol[p]["label"] = str(p)
    vol[90]["label"], vol[129]["label"] = "96", "128"                            # OPR 308: two misreads in a row
    lm = R.label_map(vol)
    check("two misreads in a row between numbers that close do not leave the pages between unnumbered (OPR 308)",
          all(lm.get(p) and lm[p][0][0] == p for p in (88, 90, 110, 129)), {p: lm.get(p) and lm[p][0][0] for p in (88, 90, 110, 129)})
    vol = {p: {} for p in range(1, 400)}
    for p in range(10, 200, 3):
        vol[p]["label"] = str(p)
    for p in (201, 202, 203):
        vol[p]["label"] = str(p + 5)                                             # five pages missing: a run that keeps its own count
    for p in range(210, 400, 3):
        vol[p]["label"] = str(p + 5)
    lm = R.label_map(vol)
    check("a run of numbers that keeps its own count is not taken for misreads",
          lm.get(206) and lm[206][0][0] == 201 and lm.get(250) and lm[250][0][0] == 245, (lm.get(206), lm.get(250)))
    vol = {p: {} for p in range(1, 811)}
    for p in range(136, 143):
        vol[p]["label"] = str(p - 126)                                           # OPR 324: a document's own pages 10-16
    vol[280]["label"], vol[281]["label"] = "29", "37"                            # and strays, before any stamp is read
    for p in range(418, 811, 2):
        vol[p]["label"] = str(p)
    lm = R.label_map(vol)
    check("a document's own page numbers before the volume's stamp is read do not set the count (OPR 324)",
          all(lm.get(p) and lm[p][0][0] == p for p in (1, 58, 126, 139, 417)) and [q for q, _ in lm.get(29, [])] == [29] and [q for q, _ in lm.get(37, [])] == [37],
          {p: lm.get(p) and lm[p][0][0] for p in (1, 58, 139, 417)})
    vol = {p: {} for p in range(1, 793)}
    for p in range(26, 135, 2):
        vol[p]["label"] = str(p - 1)                                             # OPR 335: the stamp read on 26-134 only
    vol[311]["label"] = "10"                                                     # 310 with its hundreds digit lost
    vol[335]["label"], vol[685]["label"] = "637", "1574"                         # strays off the text after the last stamp read
    lm = R.label_map(vol)
    check("stray numbers after a volume's stamp stops being read do not set the count (OPR 335)",
          all(lm.get(p - 1) and lm[p - 1][0][0] == p for p in (312, 336, 636, 792)) and 335 not in [q for q, _ in lm.get(637, [])],
          {p: [q for q, _ in lm.get(p - 1, [])] for p in (312, 336, 636, 792)})
    vol = {p: {} for p in range(1, 641)}
    for p in range(1, 628, 3):
        vol[p]["label"] = str(p)
    vol[633]["label"] = "683"                                                    # OGL 14: 633 read as 683 on the last stamp
    lm = R.label_map(vol)
    check("a misread on the last stamp read does not shift the pages after it (OGL 14)",
          all(lm.get(p) and lm[p][0][0] == p for p in (628, 633, 640)) and not lm.get(683), {p: lm.get(p) for p in (628, 633, 640)})

    # ---- the filing stamp, and instruments divided at the index's pages
    notice = [[0, 0, 9, 9, 90, "NOTICE OF CONFIDENTIALITY RIGHTS: IF YOU ARE A NATURAL PERSON, YOU MAY"],
              [0, 0, 9, 9, 90, "INSTRUMENT THAT TRANSFERS AN INTEREST IN REAL PROPERTY BEFORE IT IS"],
              [0, 0, 9, 9, 90, "FILED FOR RECORD IN THE PUBLIC RECORDS: YOUR SOCIAL SECURITY NUMBER OR"],
              [0, 0, 9, 9, 90, "recorded in Volume 982, Page 99, Official Public Records of Martin County"],
              [0, 0, 9, 9, 90, "I hereby certify that this instrument was FILED on the date stamped hereon"]]
    stamp = [[0, 0, 9, 9, 90, "Given under my hand and seal of office this the 29th day of January A.D. 1966"],
             [0, 0, 9, 9, 90, "| A.D, 19 66 aT b#30_orcLOcK Ps i."],
             [0, 0, 9, 9, 90, "© INSTRUMENT Wo.\u201d bebag ee ~. Doris Stephenson: COUNTY CLERK"],
             [0, 0, 9, 9, 90, "RELEASE ;"]]
    check("a stamp read badly is still a stamp, and the instrument after it begins at its title",
          E.stamp_lines(stamp) == {1, 2} and E._cuts({"status": "transcribed", "lines": stamp}) == [3], (E.stamp_lines(stamp), E._cuts({"status": "transcribed", "lines": stamp})))
    check("the confidentiality notice and a citation of another record are not filing stamps; the clerk's certificate is",
          E.stamp_lines(notice) == {4}, E.stamp_lines(notice))
    def vp(pos, lines, status="transcribed"):
        return {"page_id": f"V#p{pos}", "pos": pos, "status": status, "lines": [[0, i * 40, 500, 30, 90, t] for i, t in enumerate(lines)]}
    vpages = [vp(1, ["RATIFICATION OF", "DESIGNATION AND POOLING AGREEMENT", "Owners ratify"]), vp(2, ["more terms"]),
              vp(3, ["instrument was FILED and recorded", "COUNTY CLERK, MARTIN COUNTY, TEXAS"]),
              vp(4, ["RATIFICATION OF", "DESIGNATION AND POOLING AGREEMENT"]), vp(5, ["(cursive)"], "handwriting_unreadable"),
              vp(6, ["FILED FOR RECORD June 1", "RELEASE OF LIEN", "the note is paid", "FILED FOR RECORD June 3"]),
              vp(7, ["WARRANTY DEED", "That we, A. Cobb and B. Cobb", "FILED FOR RECORD"])]
    anc = [{"index_id": "243401", "inst_no": "243401", "pos": 1, "page_id": "V#p1", "status": "confirmed", "how": "position taken as the page", "type": "RATIFICATION", "grantors": ["LEAN"]},
           {"index_id": "243402", "inst_no": "243402", "pos": 4, "page_id": "V#p4", "status": "page_located", "how": "position taken as the page", "type": "RATIFICATION", "grantors": ["DOE"]},
           {"index_id": "IB-a", "inst_no": None, "pos": 6, "page_id": "V#p6", "status": "confirmed", "how": "x", "type": "Rel.", "grantors": ["Bank of Stanton"], "grantees": ["Cobb, A."]},
           {"index_id": "IB-b", "inst_no": None, "pos": 7, "page_id": "V#p7", "status": "confirmed", "how": "x", "type": "W.D.", "grantors": ["Cobb, A."], "grantees": ["Jones"]},
           {"index_id": "IB-c", "inst_no": None, "pos": 7, "page_id": "V#p7", "status": "confirmed", "how": "x", "type": "Warranty Deed", "grantors": ["Cobb, B."], "grantees": ["Jones"]}]
    sa = E.segment_anchored(vpages, anc)
    got = [(d.get("index_ids"), [p.split("#")[1] for p in d["pages"]]) for d in sa]
    check("an instrument runs from its index entry's page to the next one's, its stamp at the head of that page included; an unread page stays with it",
          got[0] == (["243401"], ["p1", "p2", "p3"]) and got[1] == (["243402"], ["p4", "p5", "p6"]) and sa[1]["unread_pages"][0]["page_id"] == "V#p5", got)
    check("on a page shared by two instruments the second begins under the first one's filing stamp",
          got[2] == (["IB-a"], ["p6"]) and sa[2]["start"] == ["V#p6", 1] and sa[2]["title"] == "RELEASE OF LIEN", (got, sa[2].get("start")))
    check("one instrument indexed under each of its parties is one instrument, not two", got[3] == (["IB-b", "IB-c"], ["p7"]), got)
    check("an anchored instrument carries the index's own entries", sa[0]["index"][0]["inst_no"] == "243401" and "index-anchored" in sa[0]["boundary_confidence"])

    # ---- links to tracts: the index entry and the instrument's own text, each counted for what it shows
    import lgs_links as K
    named = lambda t: next((code for rx, code in K.SERIES_WORDS if rx.search(t)), None)
    check("a citation of the Oil & Gas records, as written and as misread, names the lease records",
          (named("Oil & Gas records"), named("O41 & Gas records"), named("Oil and Gas Lease Records"), named("Deed Records")) == ("OGL", "OGL", "OGL", "DR"))
    pf_dir = os.path.join(tmp, "pf"); os.makedirs(pf_dir)
    sv = [{"abstract": "A-594", "abstract_no": "594", "survey": "BRISCOE CSL", "block": "", "section": "255"}]
    json.dump({"apn": "T1", "surveys": sv, "instruments": [{"inst": "100", "match": "EXACT", "match_why": "names No. 255"},
                                                           {"inst": "200", "match": "NAME ONLY", "match_why": "a party in the chain"},
                                                           {"inst": "300", "match": "EXACT", "match_why": "names No. 255"}]}, open(os.path.join(pf_dir, "T1.json"), "w"))
    K._property_files = lambda county: [os.path.join(pf_dir, "T1.json")]
    land = lambda txt: {"key": "land", "value": txt, "parsed": E.ledger_legal(txt)[0], "page_id": "X#p1", "lines": [["X#p1", 0]]}
    tdocs = [{"doc_id": "A", "index_ids": ["100"], "fields": [land("Labor 5, League 255, Briscoe County School Land, Abstract 594")]},
             {"doc_id": "B", "index_ids": ["200"], "fields": []},
             {"doc_id": "C", "index_ids": ["300"], "fields": [land("Section 12, Block 36, Township 1 South, T&P RR Co Survey")]},
             {"doc_id": "D", "index_ids": [], "fields": [land("League 255, Briscoe County School Land")]},
             {"doc_id": "F", "index_ids": [], "fields": [land("Abstract 594")]}]
    links, rq = K.tract_links("Test", tdocs, {}, [])
    st = {t["doc_id"]: t["status"] for t in links}
    check("index entry and the instrument's own text agree: corroborated", st.get("A") == "corroborated", st)
    check("a party's name alone is recorded as names only, and not queued for review", st.get("B") == "names_only" and not any(r.get("doc_id") == "B" for r in rq), st)
    check("the text naming other land than its index entry is a conflict, queued", st.get("C") == "conflict" and any(r.get("doc_id") == "C" for r in rq), st)
    check("the text alone naming the tract's league is a candidate", st.get("D") == "candidate", st)
    check("the text alone naming only the survey is not a tract link", st.get("F") == "same_survey_only", st)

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
    with gzip.open(os.path.join(rec_dir, "docs", "S", "Vfold.jsonl.gz"), "wt") as fh:      # a volume kept as a folder of page TIFFs
        d = E.extract(sa[0]); d.update({"doc_id": "Vfold:d0001", "source_id": "Vfold", "tiff_folder": "Deed Trust/DT Vol 5"})
        fh.write(json.dumps(d) + "\n")
    A._records = lambda county: rec_dir
    A.DB_DIR = os.path.join(tmp, "db")
    A.build("Test")
    r = A.search("Test", q="LEAN")
    check("an instrument is found by a party the index names, and by its instrument number",
          [x["doc_id"] for x in r["docs"]] == ["Vfold:d0001"] and [x["doc_id"] for x in A.search("Test", q="243401")["docs"]] == ["Vfold:d0001"], r["docs"])
    dv = A.doc("Test", "Vfold:d0001")
    check("a document from a folder of page TIFFs opens, with its index entry and series",
          dv and dv["series"] == "Deed Trust" and dv["index"][0]["inst_no"] == "243401" and dv["index_ids"] == ["243401"], dv and {k: dv[k] for k in ("series", "index_ids")})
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

# a big machine: readers split the queue, and a file a reader fetched is deleted once read, by whichever run reads it
tmp = tempfile.mkdtemp()
try:
    ids = [f"S{i:04x}" for i in range(400)]
    parts = [{s for s in ids if O.in_shard(s, (k, 4))} for k in range(4)]
    check("four readers' shards split the files with none left out and none read twice",
          sum(len(p) for p in parts) == len(ids) and set().union(*parts) == set(ids), [len(p) for p in parts])
    here = os.path.join(tmp, "a", "was_here.pdf"); os.makedirs(os.path.dirname(here)); open(here, "w").close()
    O.mark_fetched(here); O.mark_fetched(os.path.join(tmp, "b", "fetched.pdf"))
    check("a copy already in place is not marked for deletion; one about to be downloaded is",
          not os.path.exists(here + ".fetched") and os.path.exists(os.path.join(tmp, "b", "fetched.pdf.fetched")))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# several machines: each claims files before reading them, and none reads a file another holds
tmp = tempfile.mkdtemp()
try:
    import lgs_claims as C, datetime as _dt
    rows = [{"source_id": f"S{i}", "path": f"OPR/OPR VOL {i}.pdf", "pages": 100, "format": "pdf"} for i in range(10)]
    real_queue, real_out = O.queue, O.out_dir
    O.queue = lambda county, only=None, shard=None: [r for r in rows if not os.path.exists(os.path.join(tmp, "done", r["source_id"]))]
    O.out_dir = lambda county: os.path.join(tmp, "pages")
    a = C.claim("Test", "vm", 1, 300); b = C.claim("Test", "pc", 1, 300)
    ca = {x["source_id"] for x in json.load(open(os.path.join(C.claims_dir("Test"), "vm.json")))["files"]}
    cb = {x["source_id"] for x in json.load(open(os.path.join(C.claims_dir("Test"), "pc.json")))["files"]}
    check("two machines claim about the pages they can read, and no file twice",
          a["claimed_files"] == 3 and b["claimed_files"] == 3 and not ca & cb and b["held_by_others"] == 3, (a, b, ca, cb))
    os.makedirs(os.path.join(tmp, "done")); open(os.path.join(tmp, "done", "S0"), "w").close()
    c = json.load(open(os.path.join(C.claims_dir("Test"), "vm.json")))
    c["until"] = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(minutes=1)).isoformat(timespec="seconds")
    json.dump(c, open(os.path.join(C.claims_dir("Test"), "vm.json"), "w"))
    b2 = C.claim("Test", "pc", 1, 1000)
    cb2 = [x["source_id"] for x in json.load(open(os.path.join(C.claims_dir("Test"), "pc.json")))["files"]]
    check("a lapsed claim holds nothing: its unread files go to the next machine to claim, the read one to none",
          "S1" in cb2 and "S0" not in cb2 and b2["held_by_others"] == 0, cb2)
    late = json.load(open(os.path.join(C.claims_dir("Test"), "pc.json")))      # the same minute: vm's claim is a moment earlier
    first = dict(late, machine="vm", at=(_dt.datetime.fromisoformat(late["at"]) - _dt.timedelta(seconds=5)).isoformat(timespec="seconds"),
                 files=late["files"][:2])
    json.dump(first, open(os.path.join(C.claims_dir("Test"), "vm.json"), "w"))
    gave = C.settle("Test", "pc")
    left = [x["source_id"] for x in json.load(open(os.path.join(C.claims_dir("Test"), "pc.json")))["files"]]
    check("two claims of one file in the same minute: the later machine gives it up", gave == 2 and not set(left) & {x["source_id"] for x in first["files"]}, (gave, left))
    parts = C.split([{"source_id": "a", "pages": 900}, {"source_id": "b", "pages": 100}, {"source_id": "c", "pages": 100}, {"source_id": "d", "pages": 700}], 2)
    check("a claim is dealt to readers by pages", sorted(sum(x["pages"] for x in p) for p in parts) == [900, 900], parts)
    C.release("Test", "pc")
    check("a machine that stops gives up its claims", C.held_by_others("Test", "vm") == {})
finally:
    O.queue, O.out_dir = real_queue, real_out
    shutil.rmtree(tmp, ignore_errors=True)

print("\nall passed" if not FAILS else f"\n{len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
