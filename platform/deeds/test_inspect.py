#!/usr/bin/env python3
"""
The drive-inspector suite.

    python3 platform/deeds/test_inspect.py

Every "drive" is built here in a temporary directory: hand-made TIFFs (classic and BigTIFF,
both byte orders), PDFs, a dBASE table, an Excel file and delimited text, never a county's
real delivery.
"""
import json, os, shutil, struct, sys, tempfile, zipfile
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inspect_drive as D      # noqa: E402

FAILED = 0


def check(cond, label):
    global FAILED
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}")
    if not cond:
        FAILED += 1


def tiff(pages, e="<", big=False):
    """A TIFF with `pages` image directories, one dummy tag each."""
    if big:
        out = bytearray((b"II" if e == "<" else b"MM") + struct.pack(e + "HHHQ", 43, 8, 0, 16))
        for i in range(pages):
            nxt = 0 if i == pages - 1 else len(out) + 8 + 20 + 8
            out += struct.pack(e + "Q", 1) + struct.pack(e + "HHQQ", 256, 3, 1, 100) + struct.pack(e + "Q", nxt)
    else:
        out = bytearray((b"II" if e == "<" else b"MM") + struct.pack(e + "HI", 42, 8))
        for i in range(pages):
            nxt = 0 if i == pages - 1 else len(out) + 2 + 12 + 4
            out += struct.pack(e + "H", 1) + struct.pack(e + "HHII", 256, 3, 1, 100) + struct.pack(e + "I", nxt)
    return bytes(out) + bytes(500)


def dbf(fields, rows):
    rlen = 1 + sum(w for _, w in fields)
    hlen = 32 + 32 * len(fields) + 1
    out = bytearray(struct.pack("<B3BIHH20x", 3, 126, 10, 6, len(rows), hlen, rlen))
    for name, w in fields:
        out += name.encode().ljust(11, b"\0") + b"C" + bytes(4) + bytes([w, 0]) + bytes(14)
    out += b"\r"
    for r in rows:
        out += b" " + b"".join(v.encode().ljust(w)[:w] for v, (_, w) in zip(r, fields))
    return bytes(out + b"\x1a")


def xlsx(rows):
    b = __import__("io").BytesIO()
    shared = sorted({v for r in rows for v in r})
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   + "".join(f"<si><t>{escape(s)}</t></si>" for s in shared) + "</sst>")
        body = "".join("<row>" + "".join(f'<c t="s"><v>{shared.index(v)}</v></c>' for v in r) + "</row>" for r in rows)
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   f"<sheetData>{body}</sheetData></worksheet>")
    return b.getvalue()


def put(root, rel, data):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())


tmp = tempfile.mkdtemp()
try:
    print("page counts")
    put(tmp, "t/a.tif", tiff(3))
    put(tmp, "t/b.tif", tiff(2, ">"))
    put(tmp, "t/c.tif", tiff(4, "<", big=True))
    put(tmp, "t/d.tif", tiff(1, ">", big=True))
    check([D.tiff_pages(os.path.join(tmp, "t", f)) for f in "abcd" for f in [f + ".tif"]] == [3, 2, 4, 1],
          "TIFF pages are read from the directory chain: little/big-endian, classic and BigTIFF")
    loop = bytearray(tiff(2))
    struct.pack_into("<I", loop, 8 + 2 + 12, 8)            # the 1st directory points back at itself
    put(tmp, "t/loop.tif", bytes(loop))
    check(D.tiff_pages(os.path.join(tmp, "t", "loop.tif")) == 1, "a TIFF whose directories loop is not read forever")
    pdf = b"%PDF-1.4\n" + b"".join(b"%d 0 obj <</Type /Page /Parent 1 0 R>> endobj\n" % i for i in range(5)) + b"1 0 obj <</Type /Pages /Count 5>> endobj\n"
    put(tmp, "t/p.pdf", pdf)
    put(tmp, "t/q.pdf", b"%PDF-1.5\n" + b"x" * (3 << 20) + b"<</Type/Pages/Count 12>>")
    check(D.pdf_pages(os.path.join(tmp, "t", "p.pdf")) == 5, "PDF pages are counted from page objects, not the /Pages tree")
    check(D.pdf_pages(os.path.join(tmp, "t", "q.pdf")) == 12, "a PDF with compressed page objects falls back to the tree's /Count")
    put(tmp, "t/bad.tif", b"not a tiff at all")
    try:
        D.page_count(os.path.join(tmp, "t", "bad.tif"))
        check(False, "a damaged TIFF is reported as damaged")
    except ValueError:
        check(True, "a damaged TIFF is reported as damaged")

    print("drive paths")
    check(all(D.drive_path(s, nt=True) == "E:\\" for s in ("E", "e:", "E:\\", 'E:"', ' "E:\\" ')),
          "on Windows a bare letter, 'E:' and cmd's mangled 'E:\"' all mean the root of E:")
    check(D.drive_path("/media/drive", nt=False) == "/media/drive" and D.drive_path("E", nt=False) == "E",
          "elsewhere a path is left alone")

    print("a whole drive")
    drive = os.path.join(tmp, "drive")
    for y, n in ((1901, 3), (1955, 2), (1987, 4), (2012, 5)):
        for i in range(n):
            put(drive, f"Images/{y}/RP{y}-{i}.tif", tiff(2 if y < 1950 else 1))
    put(drive, "Images/2012/RP-scan.pdf", pdf)
    put(drive, "Images/2013/broken.tif", b"garbage")
    put(drive, "Images/2013/empty.tif", b"")
    put(drive, "Index/OPR_INDEX.TXT", "INSTNUM|VOL|PAGE|RECDATE|DOCTYPE|GRANTOR|GRANTEE|LEGAL\n"
        + "".join(f"2012{i:05d}|1{i}|{i}|01/0{i % 9 + 1}/2012|WD|SMITH JOHN|DOE JANE|SEC 12 BLK 37 T-1-N T&P RR CO\n" for i in range(300)))
    put(drive, "Index/names.dbf", dbf([("INSTNUM", 10), ("NAME", 20), ("PARTY", 2)], [("1955-00001", "SMITH JOHN", "OR"), ("1955-00002", "DOE JANE", "EE")]))
    put(drive, "Index/legal.xlsx", xlsx([["INSTNUM", "SECTION", "BLOCK", "SURVEY"], ["1987-1", "12", "37", "T&P RR CO"]]))
    put(drive, "Index/legal_by_type.txt", "2026004996|0|1|SUBDIVISION||HOWE'S FIRST ADDITION\r\n2026004999|0|1|SURVEY|A WILLIAMS\r\n"
        "2026005000|0|1|FREEFORM\r\n" * 3)
    put(drive, "Index/big_history.txt", "A" * (4 << 20))
    put(drive, "Viewer/Laredo.exe", b"MZ")
    put(drive, "System Volume Information/junk", b"x")
    os.chmod(drive, 0o755)
    before = {os.path.join(d, f): os.stat(os.path.join(d, f)).st_mtime for d, _, fs in os.walk(drive) for f in fs}
    quiet = lambda *a, **k: None

    r, images = D.inspect("Martin", drive, all_pages=True, log=quiet)
    im = r["images"]
    check(r["files"] == 23 and len(images) == 17, f"every file is listed but the OS's own folders ({r['files']} files, {len(images)} images)")
    check(im["pages"] == 3 * 2 + 2 + 4 + 5 + 5 and not im["pages_estimated"],
          f"--all-pages counts every page of every image ({im['pages']})")
    check(im["years_in_paths"] == [1901, 2013] and im["by_decade"]["1900s"]["files"] == 3, "images are grouped by the decade named in their path")
    check(len(r["problems"]["unreadable_images"]) == 1 and "broken.tif" in r["problems"]["unreadable_images"][0]
          and r["problems"]["empty_files"] == ["Images/2013/empty.tif"], "a damaged image and an empty file are both named as problems")
    check(r["software"] == ["Viewer/Laredo.exe"], "a bundled viewer program is flagged")
    pv = r["index_previews"]
    t = pv["Index/OPR_INDEX.TXT"]
    check(t["delimiter"] == "|" and t["columns"] == 8 and t["header"][:3] == ["INSTNUM", "VOL", "PAGE"] and len(t["rows"]) == D.PREVIEW_ROWS,
          "a pipe-delimited index: its delimiter, header and first 200 rows")
    v = pv["Index/legal_by_type.txt"]
    check(v["delimiter"] == "|" and v["columns"] == 6, "rows with a varying number of fields still show their delimiter (Cass's legal table)")
    d = pv["Index/names.dbf"]
    check(d["header"] == ["INSTNUM", "NAME", "PARTY"] and d["records"] == 2 and d["rows"][0] == ["1955-00001", "SMITH JOHN", "OR"],
          "a dBASE index: field names and records")
    x = pv["Index/legal.xlsx"]
    check(x["header"] == ["INSTNUM", "SECTION", "BLOCK", "SURVEY"] and x["rows"][1][3] == "T&P RR CO", "an Excel index: header and rows")

    r2, _ = D.inspect("Martin", drive, log=quiet)
    check(r2["images"]["pages"] == im["pages"], "a drive smaller than the sample is counted in full without --all-pages")
    D.PAGE_SAMPLE, saved = 6, D.PAGE_SAMPLE
    r3, _ = D.inspect("Martin", drive, log=quiet)
    D.PAGE_SAMPLE = saved
    check(r3["images"]["pages_estimated"] and r3["images"]["pages_counted_in"] == 6 and r3["images"]["pages"] > 0,
          f"a large drive is sampled and the page total estimated (about {r3['images']['pages']})")

    print("sample pack")
    out = os.path.join(tmp, "report")
    paths = D.write_pack(r, images, drive, out, log=quiet)
    z = zipfile.ZipFile(paths["sample_pack.zip"])
    names = z.namelist()
    check({"drive_report.txt", "drive_report.json", "index_files.csv", "index/Index/OPR_INDEX.TXT", "index/Index/names.dbf"} <= set(names),
          "the pack carries the report and the small index files whole")
    check("index/Index/big_history.txt.head" in names and len(z.read("index/Index/big_history.txt.head")) == 256 * 1024,
          "a big index file goes in as its first 256 KB")
    imgs = [n for n in names if n.startswith("images/")]
    decades = {n.split("/")[2][:3] for n in imgs}
    check(len(imgs) == D.SAMPLE_IMAGES and {"190", "195", "198", "201"} <= decades,
          f"a dozen sample images, spread across every decade ({sorted(decades)})")
    check(os.path.getsize(paths["sample_pack.zip"]) < D.PACK_LIMIT, "the pack stays under 20 MB")
    txt = open(paths["drive_report.txt"], encoding="utf-8").read()
    check("Martin County drive report" in txt and "delimiter '|', 8 columns" in txt and "Laredo.exe" in txt and "1 unreadable images" in txt,
          "the plain-words report names the index, the viewer and the problems")
    check(json.load(open(paths["drive_report.json"]))["images"]["files"] == 17, "the JSON report matches")
    after = {os.path.join(dd, f): os.stat(os.path.join(dd, f)).st_mtime for dd, _, fs in os.walk(drive) for f in fs}
    check(after == before, "nothing on the drive was added, removed or touched")

    print("guards")
    try:
        D.main(["Martin", drive, "--out", os.path.join(drive, "rep")])
        check(False, "a report folder on the drive itself is refused")
    except SystemExit as e:
        check("must not be on the drive" in str(e), "a report folder on the drive itself is refused")
    for bad in (["../x", drive], ["Martin", os.path.join(tmp, "nope")]):
        try:
            D.main(bad + ["--out", out])
            check(False, f"refused: {bad[0]}")
        except SystemExit:
            check(True, f"refused: {'a county name with a path in it' if bad[0] != 'Martin' else 'a drive that is not there'}")
    bat = open(os.path.join(HERE, "Inspect-County-Drive.bat"), "rb").read()
    check(b"\r\n" in bat and b"\n" not in bat.replace(b"\r\n", b"") and b"inspect_drive.py" in bat,
          "the Windows launcher has Windows line endings and runs the inspector")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{'all passed' if not FAILED else f'{FAILED} FAILED'}")
sys.exit(1 if FAILED else 0)
