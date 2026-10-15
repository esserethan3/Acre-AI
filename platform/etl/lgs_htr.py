#!/usr/bin/env python3
"""
lgs_htr — handwritten (and typed) index-book pages read by a vision model into index rows.
    python3 platform/etl/lgs_htr.py --county Martin --book "1 DIRECT-REVERSE (1883-1907)" --pages 1-40
    python3 platform/etl/lgs_htr.py --county Martin --book "14 DIRECT (1985-1987)" --all --workers 6
    python3 platform/etl/lgs_htr.py --county Martin --book ... --pages 40 --model claude-haiku-5-5 --out-root /tmp/pilot/haiku
    python3 platform/etl/lgs_htr.py --county Martin --book ... --pages 40 --dry-run
The book's PDF is under cad_local/raw/<county>/Index Books/ (lgs_drive.py --get); pages are rendered
at 200 dpi, scaled to the largest image the model takes, and each is sent to the model with the
ledger's own column headings and a fixed JSON shape. The answer is written to
data/records/<county>/index_books/<book>/<page>.json as it comes, so a run resumes where it stopped,
and usage (input and output tokens, seconds, stop reason) is logged per page. --workers reads several
pages at once; --out-root writes the readings somewhere other than the repository, for a pilot that
lgs_htr_compare.py scores against pages already read.
The readings are the county's public index and live in the repository (data/records/<county>/index_books/<book>/);
the page images stay under cad_local (gitignored).

A county's general index of deeds, direct (by grantor) or reverse (by grantee), carries per line:
the two parties, the kind of instrument, the date of the instrument, the date of filing, and the
book and page where it is recorded; a line that begins with ditto marks repeats the line above.
The model is asked for exactly those fields, with "?" where a word cannot be read and ditto
marks expanded. Nothing is corrected or guessed on top of the model's reading: a row's text is
what the model read, and a reader can open the page image beside it.

The API key comes from ANTHROPIC_API_KEY, or from the file named by ACRE_ANTHROPIC_KEY_FILE (default
~/.config/acre/anthropic_api_key), which lives outside the repository. Without a key, --dry-run renders
the pages and estimates the tokens the run would take.
"""
from __future__ import annotations
import argparse, base64, io, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODEL = os.environ.get("ACRE_HTR_MODEL", "claude-sonnet-5-5")
KEY_FILE = os.environ.get("ACRE_ANTHROPIC_KEY_FILE", os.path.expanduser("~/.config/acre/anthropic_api_key"))
DPI = 200

PROMPT = """This is one page of a Texas county clerk's GENERAL INDEX OF DEEDS ({side} index), a printed ledger filled in by hand or by typewriter.
Columns, left to right: {columns}. Where the headings printed on the page differ, follow the page.
Transcribe every ruled line that carries an entry as one JSON object with these keys:
  "grantee", "grantor", "kind", "inst_date", "file_date", "file_time", "book", "page", "remarks".
Rules:
- Keep the spelling as written. Expand ditto marks (" or ") to the value they repeat from the line above.
- Where a party is split into SURNAME and GIVEN NAME columns, give it as "Surname, Given" (e.g. "Foster, et al, Hugh M., III").
- Dates as written, e.g. "Mch 11 85", "Nov 21 1885" or "12 15 84" (month day year); do not convert them.
- Where a word cannot be read, write "?" for that word; where a cell is blank, write "".
- "kind" is the kind of instrument as written (Deed, D.T., Release, W.D., O,G+M Lse., ...).
- "book" and "page" are the record book and page the entry points to; a page like "350-1" or a book like "MML 9" stays as written.
- A line struck through or marked "Error" is not an entry: leave it out of "rows" and say so in "notes".
- Do not add entries that are not on the page; do not omit any. Keep the page's order.
Answer with a JSON object {{"rows": [...], "notes": "<anything about the page: a heading, a crossed-out line, a section letter>"}} and nothing else."""

SIDES = {"direct": ("direct, by GRANTOR", "GRANTOR, GRANTEE, Kind of Instrument, Date of Instrument (Month Day Year), Date of Filing (Month Day Year Hour Min), Book, Page"),
         "reverse": ("reverse, by GRANTEE", "GRANTEE, GRANTOR, Kind of Instrument, Date of Instrument (Month Day Year), Date of Filing (Month Day Year Hour Min), Book, Page")}


def reading_dir(county: str, book: str, root: str | None = None) -> str:
    """Where a book's page readings live: in the repository by county and book, or under --out-root."""
    slug = re.sub(r"[^A-Za-z0-9()&.-]+", "_", book)
    return os.path.join(root, slug) if root else os.path.join(ROOT, "data", "records", county.lower(), "index_books", slug)


def api_key() -> str | None:
    if os.environ.get("ANTHROPIC_API_KEY"): return os.environ["ANTHROPIC_API_KEY"]
    if os.path.exists(KEY_FILE): return open(KEY_FILE).read().strip() or None
    return None


def max_edge(model: str) -> int:
    """The longest image side the model reads at full detail; larger images are scaled down before sending."""
    return 1568 if model.startswith(("claude-haiku-4", "claude-3")) else 2576


def book_pdf(county: str, book: str) -> str:
    d = os.path.join(ROOT, "cad_local", "raw", county.lower(), "Index Books")
    for f in os.listdir(d):
        if f.lower().startswith(book.lower()) and f.lower().endswith(".pdf"):
            return os.path.join(d, f)
    raise FileNotFoundError(f"{book}: no PDF under {d}")


def n_pages(pdf: str) -> int:
    out = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, check=True).stdout
    m = re.search(r"Pages:\s+(\d+)", out)
    if not m: raise ValueError(f"{pdf}: pdfinfo gives no page count")
    return int(m.group(1))


def render(pdf: str, page: int, out_dir: str) -> str:
    fn = os.path.join(out_dir, f"{page:04d}.png")
    if not os.path.exists(fn):
        tag = f"r{page}"
        subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(DPI), "-gray", "-png", pdf, os.path.join(out_dir, tag)], check=True)
        src = next(os.path.join(out_dir, f) for f in os.listdir(out_dir) if f.startswith(tag + "-") and f.endswith(".png"))
        os.replace(src, fn)
    return fn


def side_of(page_png: str, default: str, mixed: bool) -> str:
    """Direct or reverse. A book that is all one side is that side; a DIRECT-REVERSE book reads the printed
    heading in the top strip of the page with tesseract, and falls back to the book's default."""
    if not mixed: return default
    try:
        from PIL import Image
        im = Image.open(page_png).convert("L")
        top = im.crop((0, 0, im.width, im.height // 8))
        strip = page_png[:-4] + ".head.png"; top.save(strip)
        txt = subprocess.run(["tesseract", strip, "-", "--psm", "6"], capture_output=True, text=True, timeout=60).stdout.upper()
        os.remove(strip)
        if "REVERSE" in txt: return "reverse"
        if "DIRECT" in txt: return "direct"
    except Exception:
        pass
    return default


def image_b64(png: str, edge: int) -> tuple[str, str]:
    """The page as the model will see it: grayscale, longest side at most `edge`, under the API's 5 MB an image."""
    from PIL import Image
    im = Image.open(png).convert("L")
    s = edge / max(im.size)
    if s < 1: im = im.resize((round(im.width * s), round(im.height * s)), Image.Resampling.LANCZOS)
    buf = io.BytesIO(); im.save(buf, "PNG", optimize=True)
    if buf.tell() > 3_700_000:
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=88)
        return base64.b64encode(buf.getvalue()).decode(), "image/jpeg"
    return base64.b64encode(buf.getvalue()).decode(), "image/png"


def ask(client, model: str, png: str, side: str, effort: str | None) -> tuple[dict, dict]:
    b64, media = image_b64(png, max_edge(model))
    label, columns = SIDES[side]
    extra = {"output_config": {"effort": effort}} if effort else {}
    t0 = time.time()
    msg = client.messages.create(model=model, max_tokens=16000,
                                 messages=[{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": media, "data": b64}},
                                                                         {"type": "text", "text": PROMPT.format(side=label, columns=columns)}]}], **extra)
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        data = None
    if data is None: data = {"rows": [], "notes": "no JSON in the answer", "raw": text[:2000]}
    usage = {"model": model, "effort": effort, "input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens,
             "seconds": round(time.time() - t0, 1), "stop_reason": msg.stop_reason}
    return data, usage


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--book", required=True)
    ap.add_argument("--pages", help="e.g. 1-40 or 7,9,12"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--model", default=MODEL); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--side", default=None, help="direct or reverse when the heading cannot be read")
    ap.add_argument("--effort", default=None, help="output_config effort (low, medium, high) for models that take it; omitted, the model's default")
    ap.add_argument("--workers", type=int, default=1, help="pages read at once")
    ap.add_argument("--out-root", default=None, help="write readings under this folder (<out-root>/<book>/<page>.json) instead of the repository")
    ap.add_argument("--record-book", default=None, help="the record book the index points into: DR (deed records, the default) or OPR (the 1991-1992 book)")
    a = ap.parse_args()
    pdf = book_pdf(a.county, a.book); total = n_pages(pdf)
    slug = re.sub(r"[^A-Za-z0-9()&.-]+", "_", a.book)
    img_dir = os.path.join(ROOT, "cad_local", "raw", a.county.lower(), "indexbooks", slug); os.makedirs(img_dir, exist_ok=True)
    out_dir = reading_dir(a.county, a.book, a.out_root); os.makedirs(out_dir, exist_ok=True)
    record_book = "OPR" if a.record_book is None and re.search(r"\(1A\)", a.book) else (a.record_book or "DR")
    if a.all: pages = list(range(1, total + 1))
    elif a.pages:
        pages = []
        for part in a.pages.split(","):
            if "-" in part: x, y = part.split("-"); pages += list(range(int(x), int(y) + 1))
            else: pages.append(int(part))
    else: sys.exit("--pages or --all")
    default_side = a.side or ("reverse" if "REVERSE" in a.book.upper() and "DIRECT" not in a.book.upper() else "direct")
    mixed = a.side is None and "DIRECT" in a.book.upper() and "REVERSE" in a.book.upper()
    todo = [p for p in pages if not os.path.exists(os.path.join(out_dir, f"{p:04d}.json"))]
    if a.dry_run:
        for p in todo: render(pdf, p, img_dir)
        image_tokens = 1600 if max_edge(a.model) <= 1568 else 4800
        # the image at the model's largest size plus the prompt; the answer about 90 tokens a row, ~30 rows a page
        print(f"{len(todo)} pages to read ({len(pages) - len(todo)} already done), rendered under {img_dir}; "
              f"about {len(todo) * (image_tokens + 600):,} input and {len(todo) * 2800:,} output tokens")
        return
    key = api_key()
    if not key: sys.exit(f"no API key: set ANTHROPIC_API_KEY or put the key in {KEY_FILE} (use --dry-run to size the job)")
    import anthropic
    client = anthropic.Anthropic(api_key=key, max_retries=6)
    lock = threading.Lock(); tot = {"pages": 0, "rows": 0, "in": 0, "out": 0, "errors": 0}

    def one(p: int) -> None:
        fn = os.path.join(out_dir, f"{p:04d}.json")
        try:
            png = render(pdf, p, img_dir)
            side = side_of(png, default_side, mixed)
            data, usage = ask(client, a.model, png, side, a.effort)
        except Exception as e:  # one page failing leaves it unwritten for the next run
            with lock:
                tot["errors"] += 1; print(f"{a.book} p{p}: {type(e).__name__}: {str(e)[:300]}", flush=True)
            return
        rec = {"county": a.county, "book": a.book, "page": p, "side": side, "record_book": record_book, "model": a.model,
               "read_by": f"{a.model} via lgs_htr.py; '?' marks a word not read with confidence",
               "rows": data.get("rows", []), "notes": data.get("notes", ""), "usage": usage, "read": time.strftime("%Y-%m-%d %H:%M")}
        if "raw" in data: rec["raw"] = data["raw"]
        with open(fn + ".tmp", "w") as fh: json.dump(rec, fh, indent=1)
        os.replace(fn + ".tmp", fn)
        with lock:
            tot["pages"] += 1; tot["rows"] += len(rec["rows"]); tot["in"] += usage["input_tokens"]; tot["out"] += usage["output_tokens"]
            print(f"{a.book} p{p} ({side}): {len(rec['rows'])} rows, {usage['input_tokens']}+{usage['output_tokens']} tokens, "
                  f"{usage['seconds']}s, {usage['stop_reason']}", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:
        list(ex.map(one, todo))
    print(f"{a.book}: {tot['pages']} pages read this run ({len(pages) - len(todo)} were already done), {tot['rows']:,} rows, "
          f"{tot['in']:,} input + {tot['out']:,} output tokens, {tot['errors']} pages failed", flush=True)


if __name__ == "__main__":
    main()
