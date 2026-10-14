#!/usr/bin/env python3
"""
lgs_htr — handwritten (and typed) index-book pages read by a vision model into index rows.
    python3 platform/etl/lgs_htr.py --county Martin --book "1 DIRECT-REVERSE (1883-1907)" --pages 1-40
    python3 platform/etl/lgs_htr.py --county Martin --book "1 DIRECT-REVERSE (1883-1907)" --all
    python3 platform/etl/lgs_htr.py --county Martin --book ... --pages 40 --model claude-haiku-5-5 --dry-run
The book's PDF is under cad_local/raw/<county>/Index Books/ (lgs_drive.py --get); pages are rendered
at 200 dpi and each is sent to the model with the ledger's own column headings and a fixed JSON
shape. The answer is written to data/records/<county>/index_books/<book>/<page>.json as it comes,
so a run resumes where it stopped, and usage (input and output tokens, seconds) is logged per page.
The readings are the county's public index and live in the repository (data/records/<county>/index_books/<book>/);
the page images stay under cad_local (gitignored).

A county's general index of deeds, direct (by grantor) or reverse (by grantee), carries per line:
the two parties, the kind of instrument, the date of the instrument, the date of filing, and the
book and page where it is recorded; a line that begins with ditto marks repeats the line above.
The model is asked for exactly those fields, with "?" where a word cannot be read and ditto
marks expanded. Nothing is corrected or guessed on top of the model's reading: a row's text is
what the model read, and a reader can open the page image beside it.

Needs ANTHROPIC_API_KEY. Without it, --dry-run renders the pages and reports the token cost
the run would take, from the images' size.
"""
from __future__ import annotations
import argparse, base64, json, os, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODEL = os.environ.get("ACRE_HTR_MODEL", "claude-sonnet-5-5")
DPI = 200

PROMPT = """This is one page of a Texas county clerk's GENERAL INDEX OF DEEDS ({side} index), a printed ledger filled in by hand or by typewriter.
Columns, left to right: {columns}.
Transcribe every ruled line that carries an entry as one JSON object with these keys:
  "grantee", "grantor", "kind", "inst_date", "file_date", "file_time", "book", "page", "remarks".
Rules:
- Keep the spelling as written. Expand ditto marks (" or ") to the value they repeat from the line above.
- Dates as written, e.g. "Mch 11 85" or "Nov 21 1885"; do not convert them.
- Where a word cannot be read, write "?" for that word; where a cell is blank, write "".
- "kind" is the kind of instrument as written (Deed, D.T., Release, W.Deed, Lease, ...).
- "book" and "page" are the record book and page the entry points to; a page like "350-1" stays as written.
- Do not add entries that are not on the page; do not omit any. Keep the page's order.
Answer with a JSON object {{"rows": [...], "notes": "<anything about the page: a heading, a crossed-out line, a section letter>"}} and nothing else."""

SIDES = {"direct": ("direct, by GRANTOR", "GRANTOR, GRANTEE, Kind of Instrument, Date of Instrument (Month Day Year), Date of Filing (Month Day Year Hour Min), Book, Page"),
         "reverse": ("reverse, by GRANTEE", "GRANTEE, GRANTOR, Kind of Instrument, Date of Instrument (Month Day Year), Date of Filing (Month Day Year Hour Min), Book, Page")}


def reading_dir(county: str, book: str) -> str:
    """Where a book's page readings live: in the repository, by county and book."""
    return os.path.join(ROOT, "data", "records", county.lower(), "index_books", re.sub(r"[^A-Za-z0-9()&.-]+", "_", book))


def book_pdf(county: str, book: str) -> str:
    d = os.path.join(ROOT, "cad_local", "raw", county.lower(), "Index Books")
    for f in os.listdir(d):
        if f.lower().startswith(book.lower()) and f.lower().endswith(".pdf"):
            return os.path.join(d, f)
    raise FileNotFoundError(f"{book}: no PDF under {d}")


def n_pages(pdf: str) -> int:
    out = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, check=True).stdout
    return int(re.search(r"Pages:\s+(\d+)", out).group(1))


def render(pdf: str, page: int, out_dir: str) -> str:
    fn = os.path.join(out_dir, f"{page:04d}.png")
    if not os.path.exists(fn):
        subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(DPI), "-gray", "-png", pdf, os.path.join(out_dir, "r")], check=True)
        src = next(os.path.join(out_dir, f) for f in os.listdir(out_dir) if f.startswith("r-") and f.endswith(".png"))
        os.replace(src, fn)
    return fn


def side_of(page_png: str, default: str) -> str:
    """Direct or reverse, from the printed heading when tesseract can read it; else the book's default."""
    try:
        txt = subprocess.run(["tesseract", page_png, "-", "--psm", "6"], capture_output=True, text=True, timeout=120).stdout[:400].upper()
        if "REVERSE" in txt: return "reverse"
        if "DIRECT" in txt: return "direct"
    except Exception:
        pass
    return default


def ask(client, model: str, png: str, side: str) -> tuple[dict, dict]:
    with open(png, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode()
    label, columns = SIDES[side]
    t0 = time.time()
    msg = client.messages.create(model=model, max_tokens=8000, temperature=0,
                                 messages=[{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
                                                                         {"type": "text", "text": PROMPT.format(side=label, columns=columns)}]}])
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    data = json.loads(m.group(0)) if m else {"rows": [], "notes": "no JSON in the answer", "raw": text[:2000]}
    usage = {"model": model, "input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens, "seconds": round(time.time() - t0, 1)}
    return data, usage


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--book", required=True)
    ap.add_argument("--pages", help="e.g. 1-40 or 7,9,12"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--model", default=MODEL); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--side", default=None, help="direct or reverse when the heading cannot be read")
    ap.add_argument("--record-book", default=None, help="the record book the index points into: DR (deed records, the default) or OPR (the 1991-1992 book)")
    a = ap.parse_args()
    pdf = book_pdf(a.county, a.book); total = n_pages(pdf)
    slug = re.sub(r"[^A-Za-z0-9()&.-]+", "_", a.book)
    img_dir = os.path.join(ROOT, "cad_local", "raw", a.county.lower(), "indexbooks", slug); os.makedirs(img_dir, exist_ok=True)
    out_dir = reading_dir(a.county, a.book); os.makedirs(out_dir, exist_ok=True)
    record_book = "OPR" if a.record_book is None and re.search(r"\(1A\)", a.book) else (a.record_book or "DR")
    if a.all: pages = list(range(1, total + 1))
    elif a.pages:
        pages = []
        for part in a.pages.split(","):
            if "-" in part: x, y = part.split("-"); pages += list(range(int(x), int(y) + 1))
            else: pages.append(int(part))
    else: sys.exit("--pages or --all")
    default_side = a.side or ("reverse" if "REVERSE" in a.book.upper() and "DIRECT" not in a.book.upper() else "direct")
    client = None
    if not a.dry_run:
        if not os.environ.get("ANTHROPIC_API_KEY"): sys.exit("ANTHROPIC_API_KEY is not set: the vision model cannot be asked (use --dry-run to size the job)")
        import anthropic
        client = anthropic.Anthropic()
    done = 0; tok_in = tok_out = 0; px = 0
    for p in pages:
        fn = os.path.join(out_dir, f"{p:04d}.json")
        if os.path.exists(fn):
            done += 1; continue
        png = render(pdf, p, img_dir)
        side = side_of(png, default_side)
        if a.dry_run:
            px += os.path.getsize(png); continue
        data, usage = ask(client, a.model, png, side)
        rec = {"county": a.county, "book": a.book, "page": p, "side": side, "record_book": record_book, "model": a.model, "rows": data.get("rows", []), "notes": data.get("notes", ""), "usage": usage, "read": time.strftime("%Y-%m-%d %H:%M")}
        if "raw" in data: rec["raw"] = data["raw"]
        json.dump(rec, open(fn, "w"), indent=1)
        tok_in += usage["input_tokens"]; tok_out += usage["output_tokens"]; done += 1
        print(f"{a.book} p{p} ({side}): {len(rec['rows'])} rows, {usage['input_tokens']}+{usage['output_tokens']} tokens, {usage['seconds']}s", flush=True)
    if a.dry_run:
        # a 200 dpi ledger page is roughly 1,600 image tokens at the model's scaling, plus the prompt; the answer about 60 tokens a row
        print(f"{len(pages)} pages rendered under {img_dir}; about {len(pages) * 1700:,} input and {len(pages) * 2800:,} output tokens if every page is read")
    else:
        print(f"{done} pages done; this run {tok_in:,} input + {tok_out:,} output tokens")


if __name__ == "__main__":
    main()
