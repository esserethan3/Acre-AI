"""
docs.py — the documents the film opens, as readable crops: each page rendered from its own source at a resolution the
stage can enlarge, with the passage the narration reads located on the page (the boxes go to the stage, which draws the
highlight), and the covers burned into the picture itself, so no uncovered copy reaches the film.

    python docs.py <rules dir> <sdr dir> <out dir> [--only=name,name]

Three kinds of source, kept apart on screen:
  * rule books, as their publishers post them (PDF text, so a passage is found by its own words);
  * TWDB's State of Texas Well Report, as the board's report viewer serves it (a screenshot of that viewer, already taken);
  * recorded instruments, as the county clerk's vendor delivered the scans (300 dpi images inside each volume's PDF; a
    passage is found by reading the image with tesseract, locally).

What is covered: a well owner's name and address and the driller's and apprentice's names and licence (the report);
every private party's name and address on a recorded instrument, signatures, notary blocks, a surveyor's seal and the
deputy clerk's hand. Public bodies (the City, the State) and the clerk's printed certificate stay legible.
"""
from __future__ import annotations
import json, os, re, subprocess, sys, tempfile

import pymupdf
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "platform", "portal"))
import instruments                                                           # noqa: E402

COVER = (43, 51, 56)
# The private parties' names and addresses to cover on a recorded scan are kept out of git, in cad_local (never committed):
# {"covers": {crop name: [phrase, ...]}, "look_withhold": [name, ...] (capture.js)}. A scan marked covers_local whose
# phrases are not there is not rendered at all.
COVERS_FILE = os.environ.get("ACRE_DD_COVERS") or os.path.join(ROOT, "cad_local", "devdemo_covers.json")
FONT = next((f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")
             if os.path.exists(f)), None)


def _font(px: int):
    return ImageFont.truetype(FONT, px) if FONT else ImageFont.load_default()


def cover(im: Image.Image, boxes: list, label: str = "covered") -> None:
    """Solid covers with a small label: what was there is withheld, and the picture says so."""
    d = ImageDraw.Draw(im)
    for (x0, y0, x1, y1) in boxes:
        d.rectangle([x0, y0, x1, y1], fill=COVER)
        h = y1 - y0
        if h >= 18 and x1 - x0 >= 90:
            f = _font(max(11, min(26, int(h * 0.42))))
            d.text((x0 + 8, y0 + (h - f.size) / 2 - 1), label.upper(), fill=(200, 210, 214), font=f)


# ------------------------------------------------------------------------------------------------ rule books (PDF text)
def _lines(rects: list) -> list:
    """A phrase's boxes, one per printed line: justified type sets each word of a line apart, and the film marks the line."""
    out = []
    for r in sorted(rects, key=lambda r: (r.y0, r.x0)):
        if out and abs((r.y0 + r.y1) - (out[-1].y0 + out[-1].y1)) / 2 < (r.y1 - r.y0) / 2:
            out[-1] = out[-1] | r
        else:
            out.append(pymupdf.Rect(r))
    return out


def pdf_crop(pdf: str, page: int, phrases: list[str], clip=None, dpi: int = 200, rows: list | None = None) -> tuple[Image.Image, list, dict]:
    """A page of a text PDF at dpi, cropped to clip (points; None = the text block holding the phrases, padded), and the
    box of each phrase in the crop's pixels. A phrase that is not found is an error: the film never highlights a guess."""
    doc = pymupdf.open(pdf)
    p = doc[page - 1]
    found = []
    for ph in phrases:
        rects = p.search_for(ph)
        if not rects:
            raise SystemExit(f"{os.path.basename(pdf)} p.{page}: phrase not found: {ph!r}")
        found.append((ph, rects))
    for row in rows or []:                                  # a table row: its label, carried across to the row's last column
        r = p.search_for(row["label"])[0]
        found.append((row["label"] + " (row)", [pymupdf.Rect(row.get("x0", r.x0), r.y0, row["x1"], r.y1 + row.get("dy", 0))]))
    if clip is None:
        xs = [r.x0 for _, rs in found for r in rs] + [r.x1 for _, rs in found for r in rs]
        ys = [r.y0 for _, rs in found for r in rs] + [r.y1 for _, rs in found for r in rs]
        clip = (max(0, min(xs) - 60), max(0, min(ys) - 80), min(p.rect.width, max(xs) + 60), min(p.rect.height, max(ys) + 60))
    cr = pymupdf.Rect(*clip)
    pix = p.get_pixmap(dpi=dpi, clip=cr)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    k = dpi / 72.0
    boxes = [{"phrase": ph, "rects": [[round((r.x0 - cr.x0) * k), round((r.y0 - cr.y0) * k), round((r.x1 - cr.x0) * k), round((r.y1 - cr.y0) * k)]
                                       for r in _lines(rs) if r.intersects(cr)]} for ph, rs in found]   # an occurrence outside the crop is not on screen
    for b in boxes:
        if not b["rects"]:
            raise SystemExit(f"{os.path.basename(pdf)} p.{page}: phrase outside the crop: {b['phrase']!r}")
    return im, boxes, {"page": page, "clip_pt": [round(v, 1) for v in clip], "dpi": dpi}


# ------------------------------------------------------------------------------------------------ scans (tesseract)
def ocr_words(im: Image.Image) -> list[dict]:
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, "p.png")
        im.save(f)
        out = subprocess.run(["tesseract", f, "-", "--psm", "4", "tsv"], capture_output=True, text=True, timeout=600).stdout
    words = []
    for line in out.splitlines()[1:]:
        c = line.split("\t")
        if len(c) == 12 and c[11].strip() and c[10] not in ("-1",):
            words.append({"t": c[11], "x": int(c[6]), "y": int(c[7]), "w": int(c[8]), "h": int(c[9]), "conf": float(c[10]),
                          "line": (int(c[2]), int(c[3]), int(c[4]))})
    return words


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def find_all(words: list[dict], phrase: str) -> list[list[list[int]]]:
    """Every occurrence of phrase: for each, the boxes (one per line it spans) of the words that spell it, matched on
    letters and digits only, so OCR's punctuation and spacing do not matter. A phrase may start or end inside a word
    (a name inside the quotation marks and parentheses a deed sets it in)."""
    target = _norm(phrase)
    toks = [(_norm(w["t"]), w) for w in words]
    hits = []
    for i in range(len(toks)):
        if not toks[i][0]:
            continue
        acc, j = "", i
        while j < len(toks) and len(acc) < len(target) + len(toks[i][0]):
            acc += toks[j][0]
            j += 1
            if target in acc:
                break
        k = acc.find(target)
        if k >= 0 and k < len(toks[i][0]):                # the match starts inside the first word
            ws = [toks[m][1] for m in range(i, j)]
            lines: dict = {}
            for w in ws:
                lines.setdefault(w["line"], []).append(w)
            hits.append([[min(w["x"] for w in g), min(w["y"] for w in g), max(w["x"] + w["w"] for w in g), max(w["y"] + w["h"] for w in g)]
                         for g in lines.values()])
    return hits


def find_phrase(words: list[dict], phrase: str) -> list[list[int]]:
    """The first occurrence of phrase (see find_all); [] when not found."""
    h = find_all(words, phrase)
    return h[0] if h else []


def scan_page(county: str, book: str, vol: str, page: int, dpi: int = 300) -> Image.Image:
    src = instruments.volume_path(county, book, vol)
    off = instruments.volume_offset(county, book, vol)
    doc = pymupdf.open(src)
    pix = doc[page - 1 + off].get_pixmap(dpi=dpi)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def scan_doc(spec: dict, out_dir: str) -> dict:
    im = scan_page(spec["county"], spec["book"], spec["vol"], spec["page"])
    words = ocr_words(im)
    covers = []
    phrases = spec.get("cover_phrases") or []
    if spec.get("covers_local"):
        local = (json.load(open(COVERS_FILE)).get("covers") or {}) if os.path.exists(COVERS_FILE) else {}
        if spec["name"] not in local:
            raise SystemExit(f"{spec['name']}: its cover phrases are not in {COVERS_FILE}; an uncovered scan is never rendered")
        phrases = phrases + local[spec["name"]]
    for ph in phrases:                                       # every occurrence on the page is covered
        occ = find_all(words, ph)
        if not occ:
            raise SystemExit(f"{spec['name']}: cover phrase not found: {ph!r}")
        covers += [[x0 - 10, y0 - 8, x1 + 10, y1 + 8] for bx in occ for x0, y0, x1, y1 in bx]
    regions = []
    for frac in spec.get("cover_regions") or []:            # placed by eye on the scan (a signature, a seal), as page fractions
        W, H = im.size
        regions.append([int(frac[0] * W), int(frac[1] * H), int(frac[2] * W), int(frac[3] * H)])
    hl = []
    for ph in spec.get("highlight") or []:
        bx = find_phrase(words, ph)
        if not bx:
            raise SystemExit(f"{spec['name']}: highlight phrase not found: {ph!r}")
        hl.append({"phrase": ph, "rects": bx})
    W, H = im.size
    for i, frac in enumerate(spec.get("highlight_regions") or []):  # handwritten entries tesseract cannot spell, placed by eye
        hl.append({"phrase": f"region {i + 1}", "rects": [[int(frac[0] * W), int(frac[1] * H), int(frac[2] * W), int(frac[3] * H)]]})
    W0, H0 = im.size
    covers_frac = [[round(c[0] / W0, 4), round(c[1] / H0, 4), round(c[2] / W0, 4), round(c[3] / H0, 4)] for c in covers + regions]
    cover(im, covers, spec.get("cover_label", "name covered"))
    cover(im, regions, spec.get("region_label", spec.get("cover_label", "name covered")))   # a signature is labelled as one
    covers = covers + regions
    if spec.get("crop"):
        W, H = im.size
        c = spec["crop"]
        box = (int(c[0] * W), int(c[1] * H), int(c[2] * W), int(c[3] * H))
        im = im.crop(box)
        hl = [{"phrase": h["phrase"], "rects": [[r[0] - box[0], r[1] - box[1], r[2] - box[0], r[3] - box[1]] for r in h["rects"]]} for h in hl]
    f = os.path.join(out_dir, spec["name"] + ".jpg")
    im.save(f, quality=90)
    # the covers as fractions of the whole page, so a screen showing the same page (the records desk's reader) is covered alike
    return {"file": os.path.basename(f), "size": im.size, "highlights": hl, "covers": len(covers), "covers_frac": covers_frac,
            "source": spec["source"], "kind": "scan", "page_ref": spec.get("page_ref"), "volume_page": spec["page"]}


def main(rules_dir: str, sdr_dir: str, out_dir: str, only: set | None = None) -> None:
    os.makedirs(out_dir, exist_ok=True)
    spec = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs.json")))
    if only:                                                 # a partial run keeps the other documents' entries
        spec = {k: [d for d in v if d["name"] in only] for k, v in spec.items()}
    meta_file = os.path.join(out_dir, "docs.meta.json")
    out = json.load(open(meta_file)) if only and os.path.exists(meta_file) else {}
    for d in spec["pdf"]:
        im, boxes, meta = pdf_crop(os.path.join(rules_dir, d["pdf"]), d["page"], d["highlight"], d.get("clip"), rows=d.get("rows"))
        f = os.path.join(out_dir, d["name"] + ".jpg")
        im.save(f, quality=92)
        out[d["name"]] = {"file": os.path.basename(f), "size": im.size, "highlights": boxes, "source": d["source"], "kind": "publication",
                          "page_ref": d.get("page_ref"), **meta}
        print(d["name"], im.size, len(boxes))
    for d in spec["report"]:
        im = Image.open(os.path.join(sdr_dir, d["file"])).convert("RGB")
        cover(im, d["covers"], d.get("cover_label", "covered"))
        im = im.crop(tuple(d["crop"]))
        f = os.path.join(out_dir, d["name"] + ".jpg")
        im.save(f, quality=92)
        hl = [{"phrase": h["phrase"], "rects": [[r[0] - d["crop"][0], r[1] - d["crop"][1], r[2] - d["crop"][0], r[3] - d["crop"][1]] for r in h["rects"]]}
              for h in d.get("highlight") or []]
        out[d["name"]] = {"file": os.path.basename(f), "size": im.size, "highlights": hl, "source": d["source"], "kind": "report", "page_ref": d.get("page_ref")}
        print(d["name"], im.size)
    for d in spec["scan"]:
        out[d["name"]] = scan_doc(d, out_dir)
        print(d["name"], out[d["name"]]["size"], len(out[d["name"]]["highlights"]), "highlights,", out[d["name"]]["covers"], "covers")
    json.dump(out, open(meta_file, "w"), indent=1)


if __name__ == "__main__":
    only = next((set(a[7:].split(",")) for a in sys.argv if a.startswith("--only=")), None)
    main(*sys.argv[1:4], only=only)
