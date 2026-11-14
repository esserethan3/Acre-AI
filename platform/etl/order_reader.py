#!/usr/bin/env python3
"""
order_reader — read a county's subdivision regulations / OSSF order with Claude,
then check every answer against the document before a human sees it.

    python3 platform/etl/order_reader.py --floor                 # dry run: what would be read, and the cost
    python3 platform/etl/order_reader.py Nueces Zavala --run     # read now, one request per document
    python3 platform/etl/order_reader.py --floor --submit        # same reads through the Batch API (half price)
    python3 platform/etl/order_reader.py --collect msgbatch_...  # fetch a batch, verify, write
    python3 platform/etl/order_reader.py --file dl/subdiv.pdf --county Taylor --run
    python3 platform/etl/order_reader.py --report                # re-verify stored reads, rewrite the review sheet

WHY. 97 counties score on the 30 TAC 285.4 state floor because nobody has read
their own instruments, and six of them have had the document sitting in
sources/ for weeks — Coleman, Newton, Nueces, Robertson, Uvalde and Zavala.
ordinance_probe.py finds documents and prints keyword sentences; it stops
there on purpose, because a keyword hit cannot tell a density divisor from a
minimum, a commercial lot from a residential one, or a draft from an adopted
order. Reading can. This does the reading, and hands a human a page number
and a checked quote instead of a sixty-page PDF.

WHAT IT WILL NOT DO: write county_rules.yaml. Every figure it produces is a
`candidate_value` with provenance status UNVERIFIED — the same place Blanco's
draft figures sat (docs/gap-closure-protocol.md, field note 4). The county
keeps scoring on the floor until a person opens the cited page, agrees, and
promotes the node by hand with the section number. A machine reading is not
a record check, so confidence is capped at 0.75 as in enrich_legal.py.

THE CHECKS, run on every answer before it is written:

  * QUOTES MUST BE IN THE DOCUMENT. The model is told to quote verbatim; the
    quote is then looked up in the document's own text layer (whitespace,
    curly quotes and hyphenated line breaks normalised, nothing else). A quote
    that is not there makes its rule UNGROUNDED and its figure is dropped.
  * THE FIGURE MUST BE IN ITS OWN QUOTE. "5 acres" read out of a sentence that
    says "one (1) acre" is dropped, however confident the model sounded.
  * SCANS ARE SAID TO BE SCANS. Four of the six archived floor documents have
    no text layer. They are sent as PDFs, which the model reads from the page
    images, but their quotes cannot be checked mechanically here; they come
    out UNCHECKED with the page to open, and at lower confidence. Drop a
    `<stem>-ocr.txt` beside the PDF and `--report` re-checks them against it.
  * BELOW THE STATE FLOOR IS A MISREAD. A county may raise 285.4's one acre
    (well + OSSF) or half acre (public water + OSSF) and may not lower it, so
    a smaller figure is flagged as a different rule read as this one.
  * DRAFTS, NOTICES AND OTHER BODIES' RULES STAY OUT. A public notice, a draft,
    TWDB model rules never adopted, or a groundwater district's well-spacing
    tract size is recorded for what it is and produces no county lot rule.

MODEL. claude-opus-5-5 at effort "high": a sixty-page order is read once, the
whole job is a few dollars, and the distinction this exists for — divisor vs.
minimum, gross vs. net — is exactly the judgement lower effort trades away.
Structured outputs pin the answer to SCHEMA below. --run streams and opts into
server-side refusal fallbacks; the Batch API rejects fallbacks, so a refused
batch item is recorded as unread, never guessed.

Output: data/order_reads/<county>/<document>.json (one per document read)
        platform/docs/order-reads.md                (the review sheet)
"""

from __future__ import annotations
import argparse, base64, glob, hashlib, json, os, re, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCES = os.path.join(ROOT, "sources")
OUT_DIR = os.path.join(ROOT, "data", "order_reads")
REPORT = os.path.join(ROOT, "platform", "docs", "order-reads.md")

MODEL = "claude-opus-5-5"
EFFORT = "high"
MAX_TOKENS = 32000
# USD per million tokens: (input, output). Batch is half of list.
PRICE = {"run": (4.00, 20.00), "batch": (2.00, 10.00)}
CONFIDENCE_CAP = 0.75                 # a reading of a document, not a record check
PDF_MAX_BYTES = 24_000_000            # 32 MB request limit, after base64's 4/3
PDF_MAX_PAGES = 600
SCAN_CHARS_PER_PAGE = 200             # below this a page is an image, not text
STATE_FLOOR = {("individual_well", "ossf_septic"): 1.0,     # 30 TAC 285.4(a)(1)
               ("public_water_ccn", "ossf_septic"): 0.5}    # 30 TAC 285.4(a)(2)
SQFT_PER_ACRE = 43_560

WATER = ["individual_well", "centralized_groundwater", "public_water_ccn",
         "surface_water", "rainwater_only", "any"]          # county_rules.schema.json
SEWER = ["ossf_septic", "public_sewer", "centralized_wwtp", "any"]
MEASURED = ["gross", "net_of_easements", "net_developable", "net_of_floodplain", "unstated"]


# ---------------------------------------------------------------- schema ----

def _obj(props: dict) -> dict:
    """Structured outputs require every object closed and every key required;
    optional values are expressed as anyOf-null instead of omission."""
    return {"type": "object", "properties": props,
            "required": list(props), "additionalProperties": False}


def _null(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


_QUOTE = _obj({"text": {"type": "string"}, "page": _null({"type": "integer"})})

SCHEMA = _obj({
    "document": _obj({
        "title": _null({"type": "string"}),
        "jurisdiction_stated": _null({"type": "string"}),
        "is_texas_county_instrument": {"type": "boolean"},
        "instrument_kind": {"enum": ["subdivision_regulations", "ossf_order",
                                     "development_rules", "groundwater_district_rules",
                                     "model_rules_template", "public_notice",
                                     "court_order_other", "other"]},
        "status": {"enum": ["adopted", "amended", "draft", "proposed",
                            "public_notice", "unknown"]},
        "adoption_date": _null({"type": "string"}),
        "latest_amendment_date": _null({"type": "string"}),
        "date_quote": _null(_QUOTE),
    }),
    "rules": {"type": "array", "items": _obj({
        "water_source": {"enum": WATER},
        "sewer_source": {"enum": SEWER},
        "overlay": _null({"type": "string"}),
        "applies_to": {"type": "string"},
        "min_lot": _null(_obj({"value": {"type": "number"},
                               "unit": {"enum": ["acres", "square_feet"]}})),
        "min_lot_measured_on": {"enum": MEASURED},
        "density_acres_per_lot": _null({"type": "number"}),
        "density_measured_on": {"enum": MEASURED},
        "defers_to_state_rule": {"type": "boolean"},
        "section": _null({"type": "string"}),
        "quotes": {"type": "array", "items": _QUOTE},
        "reading_note": {"type": "string"},
    })},
    "no_residential_lot_rule": {"type": "boolean"},
    "no_rule_explanation": _null({"type": "string"}),
    "other_constraints": {"type": "array", "items": _obj({
        "kind": {"type": "string"},
        "summary": {"type": "string"},
        "section": _null({"type": "string"}),
        "quote": _QUOTE,
    })},
    "open_questions": {"type": "array", "items": {"type": "string"}},
})

SYSTEM = """You read Texas county land-development instruments — subdivision \
regulations under Local Government Code ch. 232, OSSF orders under 30 TAC ch. 285, \
and documents that turn out to be something else — and report the rules that fix \
how small a residential lot may be. A person will check every figure you give \
against the page you cite before it is used to value land, so an honest "not \
stated" is worth more than a plausible number.

For each distinct minimum-lot rule for residential lots, report the water supply \
and sewage it applies to, the figure exactly as stated (acres or square feet — do \
not convert), what area it is measured on, and the section. Report any density cap \
("total lots shall not exceed total acres divided by six", "one dwelling per ten \
acres") separately as acres per lot: it is a different rule from the minimum, the \
two can both apply, and the cap is usually what limits yield. If the document says \
lots must meet TCEQ / 30 TAC 285 requirements without its own figure, that is \
defers_to_state_rule with no figure. Commercial, industrial and manufactured-home \
rental community lots are not residential subdivision lots; leave them out of \
rules. A groundwater district's minimum tract for a well, frontage minimums and \
similar limits go in other_constraints, not rules.

Say what the document is. A public notice announcing adoption is not the \
regulations; a draft or proposal is not adopted; TWDB model subdivision rules \
count as the county's only if the document shows the county adopted them; a \
document from another state or another body is not this county's instrument. \
Give adoption and amendment dates as printed.

Quotes are the evidence. Copy each one verbatim from the document — same words, \
same numerals, same typos — one sentence or table row, under about sixty words, \
with its page (the PDF page, or the number in the === PAGE n === marker). Every \
figure you report must appear in one of that rule's own quotes. Use only this \
document: not other counties, not general knowledge of what Texas counties \
usually require. Put anything you could not settle in open_questions."""


# ------------------------------------------------------------- documents ----

def slug_dirs(county: str) -> list[str]:
    base = county.strip().lower()
    names = {base, base.replace(" ", "-"), base.replace(" ", "_"), base.replace(" ", "")}
    return [os.path.join(SOURCES, n) for n in sorted(names)
            if os.path.isdir(os.path.join(SOURCES, n))]


def discover(county: str) -> list[str]:
    """The readable documents archived for a county. A .txt that shares its
    stem with a PDF (pypdf extraction, or '-ocr' tesseract output) is that
    PDF's text layer, not a separate document."""
    files = []
    for d in slug_dirs(county):
        files += glob.glob(os.path.join(d, "*"))
    pdf_stems = {os.path.splitext(f)[0] for f in files if f.lower().endswith(".pdf")}
    out = []
    for f in sorted(files):
        stem, ext = os.path.splitext(f)
        ext = ext.lower()
        if ext == ".pdf":
            out.append(f)
        elif ext in (".txt", ".html", ".htm"):
            if stem in pdf_stems or re.sub(r"-ocr$", "", stem) in pdf_stems:
                continue
            out.append(f)
    return out


def _pdf_pages(path: str) -> list[str] | None:
    """Per-page text layer, or None when no PDF library is installed."""
    try:
        import pymupdf                                    # type: ignore
    except ImportError:
        try:
            import fitz as pymupdf                        # type: ignore
        except ImportError:
            pymupdf = None
    if pymupdf is not None:
        with pymupdf.open(path) as doc:
            return [p.get_text() for p in doc]
    try:
        import pypdf                                      # type: ignore
    except ImportError:
        return None
    return [(p.extract_text() or "") for p in pypdf.PdfReader(path).pages]


def _strip_html(s: str) -> str:
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    return re.sub(r"<[^>]+>", " ", s)


def load_document(path: str) -> dict:
    """Everything needed to send one document and to check what comes back.

    mode 'text' sends the text layer with page markers; mode 'pdf' sends the
    file itself, which the model reads from page images — used whenever a
    fifth or more of the pages carry no text, because a text-only send would
    hide exactly the scanned pages (tables, signature pages) that hold dates."""
    with open(path, "rb") as fh:
        raw = fh.read()
    doc = {"path": os.path.relpath(path, ROOT), "abs": path,
           "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
           "pages": None, "text_pages": None, "ocr_text": None, "mode": "text",
           "skip": None}
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        pages = _pdf_pages(path)
        doc["text_pages"] = pages
        doc["pages"] = len(pages) if pages is not None else None
        ocr = os.path.splitext(path)[0] + "-ocr.txt"
        if os.path.exists(ocr):
            with open(ocr, encoding="utf-8", errors="replace") as fh:
                doc["ocr_text"] = fh.read()
        thin = (sum(1 for p in pages if len(p.strip()) < SCAN_CHARS_PER_PAGE)
                if pages is not None else None)
        if pages is None or not pages or thin is None or thin >= max(1, len(pages) // 5):
            doc["mode"] = "pdf"
        if doc["mode"] == "pdf" and (len(raw) > PDF_MAX_BYTES or (doc["pages"] or 0) > PDF_MAX_PAGES):
            doc["skip"] = (f"PDF too large for one request ({len(raw):,} bytes, "
                           f"{doc['pages']} pages) — split it; nothing is truncated")
    else:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if ext in (".html", ".htm"):
            text = _strip_html(text)
        doc["text_pages"] = text.split("\f")
        doc["pages"] = len(doc["text_pages"])
    return doc


def layer_text(doc: dict) -> str:
    """All text the quotes can be checked against: the PDF's own layer plus any OCR sidecar."""
    parts = [p for p in (doc.get("text_pages") or []) if p.strip()]
    if doc.get("ocr_text"):
        parts.append(doc["ocr_text"])
    return "\n".join(parts)


def paged_text(doc: dict) -> str:
    return "\n".join(f"=== PAGE {i} ===\n{t}" for i, t in enumerate(doc["text_pages"], 1))


# ------------------------------------------------------------- requests -----

def build_params(county: str, doc: dict, model: str = MODEL) -> dict:
    head = (f"County: {county} County, Texas. Archived file: {os.path.basename(doc['path'])}. "
            f"Read the whole document and answer in the required format.")
    if doc["mode"] == "pdf":
        with open(doc["abs"], "rb") as fh:
            b64 = base64.standard_b64encode(fh.read()).decode("ascii")
        content = [{"type": "document",
                    "source": {"type": "base64", "media_type": "application/pdf", "data": b64}},
                   {"type": "text", "text": head}]
    else:
        content = [{"type": "text", "text": f"{head}\n\n{paged_text(doc)}"}]
    return {"model": model, "max_tokens": MAX_TOKENS, "system": SYSTEM,
            "output_config": {"effort": EFFORT,
                              "format": {"type": "json_schema", "schema": SCHEMA}},
            "messages": [{"role": "user", "content": content}]}


def est_tokens(doc: dict) -> tuple[int, int]:
    """Offline estimate — no credentials needed for a dry run. A PDF page costs
    its extracted text plus an image (~1,600 tokens for a letter page); text is
    ~3.5 characters a token on the current tokenizer. Output includes thinking
    at effort high, which dominates it."""
    sys_t = len(SYSTEM) // 4 + 1200                       # prompt + schema grammar
    chars = sum(len(p) for p in doc.get("text_pages") or [])
    if doc["mode"] == "pdf":
        tin = sys_t + (doc["pages"] or max(1, doc["bytes"] // 150_000)) * 1600 + chars // 3
    else:
        tin = sys_t + int(chars / 3.5)
    return tin, 7000


def cost(tokens: tuple[int, int], how: str) -> float:
    pin, pout = PRICE[how]
    return tokens[0] / 1e6 * pin + tokens[1] / 1e6 * pout


# ---------------------------------------------------------- verification ----

_TYPO = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'",
                       "–": "-", "—": "-", " ": " ", "­": ""})


def norm(s: str) -> str:
    s = (s or "").translate(_TYPO).lower()
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)          # hyphenated line breaks
    return re.sub(r"\s+", " ", s).strip()


def _grams(tokens: list[str], n: int = 5) -> set:
    return {tuple(tokens[i:i + n]) for i in range(max(0, len(tokens) - n + 1))}


def quote_status(quote: str, layer: str, _cache: dict | None = None) -> str:
    """verbatim | near (layout/OCR noise: >=90% of 5-word runs present) |
    not_found | unchecked (no text layer to check against)."""
    if not layer.strip():
        return "unchecked"
    # Quote marks around the quote are the model's, not the document's; an
    # ellipsis marks an elision, so each side of it is checked on its own and
    # the quote is only as good as its worst segment.
    segs = [s.strip(" \"'") for s in re.split(r"\.\.\.|…", norm(quote))]
    segs = [s for s in segs if s]
    if len(segs) > 1:
        rank = {"verbatim": 0, "near": 1, "not_found": 2}
        return max((quote_status(s, layer, _cache) for s in segs), key=rank.__getitem__)
    q, t = (segs[0] if segs else ""), norm(layer)
    if not q:
        return "not_found"
    if q in t:
        return "verbatim"
    qt = re.findall(r"[a-z0-9.()$%/]+", q)
    if len(qt) < 5:
        return "not_found"
    key = id(layer)
    if _cache is not None and key in _cache:
        tg = _cache[key]
    else:
        tg = _grams(re.findall(r"[a-z0-9.()$%/]+", t))
        if _cache is not None:
            _cache[key] = tg
    qg = _grams(qt)
    return "near" if qg and len(qg & tg) / len(qg) >= 0.9 else "not_found"


_WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15,
            "twenty": 20, "half": 0.5, "one-half": 0.5, "quarter": 0.25}


def numbers_in(text: str) -> set[float]:
    t = norm(text)
    out = {float(m.replace(",", "")) for m in re.findall(r"\d[\d,]*(?:\.\d+)?|\.\d+", t)
           if m.replace(",", "").replace(".", "", 1).isdigit()}
    out |= {float(v) for w, v in _WORDNUM.items() if re.search(rf"\b{re.escape(w)}\b", t)}
    if "½" in text:
        out.add(0.5)
    return out


def grounded(value: float | None, quotes: list[dict]) -> bool:
    if value is None:
        return True
    have = set()
    for q in quotes:
        have |= numbers_in(q.get("text", ""))
    return any(abs(value - h) < 1e-9 for h in have)


def to_acres(min_lot: dict | None) -> float | None:
    if not min_lot:
        return None
    v = float(min_lot["value"])
    return round(v / SQFT_PER_ACRE, 4) if min_lot["unit"] == "square_feet" else v


NOT_COUNTY_LAW = {"groundwater_district_rules", "public_notice", "model_rules_template"}
NOT_ADOPTED = {"draft", "proposed", "public_notice"}


def verify(read: dict, doc: dict) -> dict:
    """Check a model answer against its document. Pure: takes the parsed answer
    and the loaded document, returns findings, rewrites nothing in the answer."""
    layer = layer_text(doc)
    cache: dict = {}
    d = read.get("document") or {}
    doc_flags = []
    if not d.get("is_texas_county_instrument"):
        doc_flags.append("NOT A TEXAS COUNTY INSTRUMENT, by the document's own account")
    if d.get("instrument_kind") in NOT_COUNTY_LAW:
        doc_flags.append(f"{d.get('instrument_kind')}: not this county's adopted lot rule")
    if d.get("status") in NOT_ADOPTED:
        doc_flags.append(f"status {d.get('status')}: never promote")
    if d.get("status") == "unknown":
        doc_flags.append("adoption not shown in the document: find the adopting order")
    dq = d.get("date_quote")
    date_status = quote_status(dq["text"], layer, cache) if dq else None

    rules = []
    for r in read.get("rules") or []:
        qs = [{**q, "status": quote_status(q.get("text", ""), layer, cache)}
              for q in r.get("quotes") or []]
        flags = []
        stated = r["min_lot"]["value"] if r.get("min_lot") else None
        dens = r.get("density_acres_per_lot")
        if not qs:
            flags.append("NO QUOTE: nothing to check the rule against")
        if any(q["status"] == "not_found" for q in qs):
            flags.append("QUOTE NOT IN DOCUMENT")
        if not grounded(stated, qs):
            flags.append(f"FIGURE {stated} NOT IN ITS OWN QUOTES")
        if not grounded(dens, qs):
            flags.append(f"DENSITY {dens} NOT IN ITS OWN QUOTES")
        acres = to_acres(r.get("min_lot"))
        floor = STATE_FLOOR.get((r.get("water_source"), r.get("sewer_source")))
        for label, v in (("minimum", acres), ("density", dens)):
            if v is not None and floor is not None and v < floor - 1e-9:
                flags.append(f"{label} {v} ac is BELOW the 30 TAC 285.4 floor of {floor} ac "
                             f"for this water/sewer pair: a different rule, or a misread")
        ungrounded = any(f.startswith(("QUOTE NOT", "FIGURE", "DENSITY", "NO QUOTE")) for f in flags)
        checked = [q["status"] for q in qs]
        if ungrounded:
            conf = 0.0
        elif checked and all(s in ("verbatim", "near") for s in checked):
            conf = CONFIDENCE_CAP
        else:
            conf = 0.5                                   # scan: read, not checkable here
        rules.append({"flags": flags, "quotes": qs, "min_lot_acres": acres,
                      "grounded": not ungrounded, "confidence": conf})
    return {"document_flags": doc_flags, "date_quote_status": date_status,
            "rules": rules, "text_layer_chars": len(layer),
            "checked_against": ("pdf text layer" + (" + OCR sidecar" if doc.get("ocr_text") else ""))
                               if layer.strip() else "nothing (scan, no text layer)"}


def candidates(county: str, read: dict, ver: dict, doc: dict, meta: dict) -> list[dict]:
    """county_rules.yaml-shaped lot_size_rules rows, every one UNVERIFIED with
    the figure in candidate_value. Only grounded rules from a document that is
    the county's own adopted (or unknown-status) instrument produce a row."""
    d = read.get("document") or {}
    if d.get("instrument_kind") in NOT_COUNTY_LAW or d.get("status") in NOT_ADOPTED \
            or not d.get("is_texas_county_instrument"):
        return []
    rows = []
    for r, v in zip(read.get("rules") or [], ver["rules"]):
        if not v["grounded"] or r.get("defers_to_state_rule"):
            continue
        acres, dens = v["min_lot_acres"], r.get("density_acres_per_lot")
        governs = [x for x in (acres, dens) if x is not None]
        if not governs:
            continue
        pages = sorted({q["page"] for q in v["quotes"] if q.get("page")})
        checked = sorted({q["status"] for q in v["quotes"]})
        measured = r["min_lot_measured_on"] if r["min_lot_measured_on"] in (
            "gross", "net_of_easements", "net_developable") else "gross"
        node = {"candidate_value": max(governs), "unit": "acres"}
        if acres is not None:
            node["stated_min_lot_size"] = acres
            node["stated_min_lot_measured_on"] = r["min_lot_measured_on"]
        if dens is not None:
            node["max_density_divisor"] = dens
        node["provenance"] = {
            "status": "UNVERIFIED", "severity": "MATERIAL",
            "source_type": "primary_ordinance", "source_file": doc["path"],
            "section": r.get("section"), "pages": pages,
            "as_of": meta["read_on"], "confidence": v["confidence"],
            "note": (f"MACHINE READ by order_reader ({meta['model_served']}) on {meta['read_on']}; "
                     f"quotes {', '.join(checked) or 'none'} against {ver['checked_against']}. "
                     f"Open page(s) {pages or '?'} and confirm the figure, the water/sewer pairing "
                     f"and what it is measured on before promoting to VERIFIED. "
                     + ("Density divisor governs yield. " if dens is not None and dens >= (acres or 0) else "")
                     + (r.get("reading_note") or "")),
        }
        rows.append({"water_source": r["water_source"], "sewer_source": r["sewer_source"],
                     "measured_on": measured, "overlay": r.get("overlay"),
                     "min_lot_acres": node})
    return rows


# -------------------------------------------------------------- results ----

def finish(county: str, doc: dict, msg: dict) -> dict:
    """Turn one API result into the stored record. `msg` is a plain dict:
    stop_reason, model, text, usage — built the same way by --run and --collect."""
    meta = {"read_on": date.today().isoformat(), "model_requested": msg.get("model_requested", MODEL),
            "model_served": msg.get("model") or MODEL, "stop_reason": msg.get("stop_reason"),
            "usage": msg.get("usage")}
    rec = {"county": county, "document": {k: doc[k] for k in ("path", "sha256", "bytes", "pages", "mode")},
           "meta": meta, "read": None, "verification": None, "candidates": [], "unread_reason": None}
    if msg.get("stop_reason") == "refusal":
        rec["unread_reason"] = "refused (no fallback on the Batch API) — retry with --run"
    elif msg.get("stop_reason") == "max_tokens":
        rec["unread_reason"] = f"output truncated at max_tokens={MAX_TOKENS}"
    else:
        try:
            rec["read"] = json.loads(msg.get("text") or "")
        except ValueError:
            rec["unread_reason"] = "answer was not valid JSON"
    if rec["read"] is not None:
        rec["verification"] = verify(rec["read"], doc)
        rec["candidates"] = candidates(county, rec["read"], rec["verification"], doc, meta)
    return rec


def out_path(county: str, doc_path: str) -> str:
    stem = os.path.splitext(os.path.basename(doc_path))[0]
    return os.path.join(OUT_DIR, county.lower().replace(" ", "-"), stem + ".json")


def write_record(rec: dict) -> str:
    p = out_path(rec["county"], rec["document"]["path"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    return p


def _msg_dict(m, requested: str) -> dict:
    text = "".join(b.text for b in m.content if b.type == "text")
    u = m.usage
    return {"stop_reason": m.stop_reason, "model": m.model, "model_requested": requested,
            "text": text, "usage": {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens}}


# ---------------------------------------------------------------- report ----

def report(records: list[dict]) -> str:
    L = ["# Order reads — machine readings awaiting a human",
         "",
         "Generated by `platform/etl/order_reader.py --report`. Nothing here is in "
         "`county_rules.yaml`. Each row is a model's reading of an archived county "
         "document, with its quotes checked against the document's text layer. To "
         "promote one: open the cited page, confirm the figure, the water/sewer "
         "pairing and the measurement basis, then write it into the county's "
         "`lot_size_rules` by hand as VERIFIED with the section number.",
         "",
         "Quote checks: **verbatim** / **near** (found, layout or OCR noise) / "
         "**unchecked** (scan, no text layer here; add `<stem>-ocr.txt` and re-run "
         "`--report`) / **not_found** (the rule is dropped).",
         ""]
    for rec in sorted(records, key=lambda r: (r["county"], r["document"]["path"])):
        d = (rec.get("read") or {}).get("document") or {}
        L.append(f"## {rec['county']} — `{rec['document']['path']}`")
        L.append("")
        if rec.get("unread_reason"):
            L += [f"**UNREAD:** {rec['unread_reason']}", ""]
            continue
        ver = rec["verification"]
        L.append(f"- **What it is:** {d.get('instrument_kind')}, status {d.get('status')}; "
                 f"{d.get('title') or 'untitled'} ({d.get('jurisdiction_stated') or 'jurisdiction not stated'})")
        L.append(f"- **Dates:** adopted {d.get('adoption_date') or '—'}, last amended "
                 f"{d.get('latest_amendment_date') or '—'}"
                 + (f" (date quote {ver['date_quote_status']})" if ver.get("date_quote_status") else ""))
        L.append(f"- **Read by** {rec['meta']['model_served']} on {rec['meta']['read_on']}, "
                 f"sent as {rec['document']['mode']}; quotes checked against {ver['checked_against']}")
        for f in ver["document_flags"]:
            L.append(f"- ⚠ {f}")
        rules = rec["read"].get("rules") or []
        if rules:
            L += ["", "| water | sewer | minimum | density (ac/lot) | measured | section | pages | quotes | conf | flags |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
            for r, v in zip(rules, ver["rules"]):
                ml = r.get("min_lot")
                mls = (f"{ml['value']:g} {'ac' if ml['unit'] == 'acres' else 'sq ft'}" if ml
                       else ("state rule" if r.get("defers_to_state_rule") else "—"))
                pages = ",".join(str(q["page"]) for q in v["quotes"] if q.get("page")) or "?"
                qs = ",".join(sorted({q["status"] for q in v["quotes"]})) or "none"
                L.append(f"| {r['water_source']} | {r['sewer_source']} | {mls} | "
                         f"{r.get('density_acres_per_lot') if r.get('density_acres_per_lot') is not None else '—'} | "
                         f"{r['min_lot_measured_on']} | {r.get('section') or '?'} | {pages} | {qs} | "
                         f"{v['confidence']:.2f} | {'; '.join(v['flags']) or ''} |")
            for r in rules:
                for q in r.get("quotes") or []:
                    L.append(f"  > p.{q.get('page') or '?'}: \"{q['text']}\"")
        elif rec["read"].get("no_residential_lot_rule"):
            L += ["", f"No residential lot rule: {rec['read'].get('no_rule_explanation') or '—'}"]
        for c in rec["read"].get("other_constraints") or []:
            L.append(f"- other: **{c['kind']}** — {c['summary']} ({c.get('section') or '?'}, p.{c['quote'].get('page') or '?'})")
        for q in rec["read"].get("open_questions") or []:
            L.append(f"- open: {q}")
        L.append(f"- **Candidate rows:** {len(rec['candidates'])}")
        L.append("")
    return "\n".join(L).rstrip() + "\n"


def stored_records() -> list[dict]:
    recs = []
    for p in sorted(glob.glob(os.path.join(OUT_DIR, "*", "*.json"))):
        with open(p, encoding="utf-8") as fh:
            recs.append(json.load(fh))
    return recs


# ------------------------------------------------------------------ main ----

def floor_counties() -> list[str]:
    """Counties still on the assumed state floor: their own instrument unread."""
    sys.path.insert(0, ROOT)
    from landspec import load                                         # noqa: E402
    out = []
    for c in load(os.path.join(ROOT, "county_rules.yaml"))["counties"]:
        read = ((c.get("platting") or {}).get("county_instrument_read") or {}).get("value")
        assumed = any(((r.get("min_lot_acres") or {}).get("provenance") or {}).get("floor_basis") == "assumed"
                      for r in c.get("lot_size_rules") or [])
        if read is False or assumed:
            out.append(c["name"])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("counties", nargs="*")
    ap.add_argument("--floor", action="store_true", help="every state-floor county with archived documents")
    ap.add_argument("--file", action="append", default=[], help="read this file (needs one --county)")
    ap.add_argument("--county", help="county for --file")
    ap.add_argument("--model", default=MODEL)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--run", action="store_true", help="read now, streaming, one request per document")
    g.add_argument("--submit", action="store_true", help="read through the Batch API")
    g.add_argument("--collect", metavar="BATCH_ID")
    g.add_argument("--report", action="store_true", help="re-verify stored reads, rewrite the review sheet")
    args = ap.parse_args()

    if args.report:
        recs = []
        for rec in stored_records():
            full = os.path.join(ROOT, rec["document"]["path"])
            if rec.get("read") is not None and os.path.exists(full):
                doc = load_document(full)
                rec["verification"] = verify(rec["read"], doc)
                rec["candidates"] = candidates(rec["county"], rec["read"], rec["verification"], doc, rec["meta"])
                write_record(rec)
            recs.append(rec)
        with open(REPORT, "w", encoding="utf-8") as fh:
            fh.write(report(recs))
        print(f"re-verified {len(recs)} read(s) -> {os.path.relpath(REPORT, ROOT)}")
        return 0

    if args.collect:
        return collect(args.collect)

    jobs: list[tuple[str, str]] = []
    if args.file:
        if not args.county:
            ap.error("--file needs --county")
        jobs += [(args.county, os.path.abspath(f)) for f in args.file]
    counties = list(args.counties)
    if args.floor:
        counties += [c for c in floor_counties() if discover(c)]
    for c in counties:
        found = discover(c)
        if not found:
            print(f"{c}: nothing archived under sources/ — run ordinance_probe.py first, then --file")
        jobs += [(c, f) for f in found]
    if not jobs:
        ap.error("nothing to read: name counties, --floor, or --file")

    docs, total = [], {"run": 0.0, "batch": 0.0}
    print(f"{'county':<12} {'mode':<5} {'pages':>5} {'text chars':>10} {'~in tok':>8}  document")
    for county, path in jobs:
        doc = load_document(path)
        t = est_tokens(doc)
        chars = sum(len(p) for p in doc.get("text_pages") or [])
        print(f"{county:<12} {doc['mode']:<5} {doc['pages'] or '?':>5} {chars:>10,} {t[0]:>8,}  "
              f"{doc['path']}" + (f"   SKIPPED: {doc['skip']}" if doc["skip"] else "")
              + ("   (+OCR sidecar)" if doc.get("ocr_text") else ""))
        if doc["skip"]:
            continue
        docs.append((county, doc))
        for how in total:
            total[how] += cost(t, how)
    print(f"\n{len(docs)} document(s). Estimated cost at {args.model}, effort {EFFORT}: "
          f"${total['run']:.2f} with --run, ${total['batch']:.2f} with --submit (batch).")
    scans = [d for _, d in docs if d["mode"] == "pdf" and not layer_text(d).strip()]
    if scans:
        print(f"{len(scans)} are scans with no text layer: they will be read, but their quotes "
              f"come back UNCHECKED until an -ocr.txt sits beside them.")
    if not (args.run or args.submit):
        print("dry run — nothing sent. Add --run or --submit.")
        return 0

    import anthropic                                                     # noqa: E402
    client = anthropic.Anthropic()

    if args.submit:
        reqs, index = [], {}
        for i, (county, doc) in enumerate(docs):
            cid = f"r{i}-{re.sub(r'[^A-Za-z0-9]', '', county)}"[:64]
            index[cid] = {"county": county, "path": doc["path"], "sha256": doc["sha256"]}
            reqs.append({"custom_id": cid, "params": build_params(county, doc, args.model)})
        batch = client.messages.batches.create(requests=reqs)
        os.makedirs(os.path.join(OUT_DIR, "_batches"), exist_ok=True)
        with open(os.path.join(OUT_DIR, "_batches", f"{batch.id}.json"), "w", encoding="utf-8") as fh:
            json.dump({"batch_id": batch.id, "model": args.model, "index": index}, fh, indent=1)
        print(f"submitted {batch.id} ({len(reqs)} requests). Collect with:\n"
              f"  python3 platform/etl/order_reader.py --collect {batch.id}")
        return 0

    for county, doc in docs:
        params = build_params(county, doc, args.model)
        try:
            # Refusal fallbacks: routed by refusal category server-side.
            with client.beta.messages.stream(**params, betas=["server-side-fallback-2026-07-01"],
                                             fallbacks="default") as stream:
                m = stream.get_final_message()
        except anthropic.APIStatusError as e:
            print(f"  {county} {doc['path']}: API error {e.status_code} — {e.message}")
            continue
        except anthropic.APIConnectionError as e:
            print(f"  {county} {doc['path']}: connection error — {e}")
            continue
        rec = finish(county, doc, _msg_dict(m, args.model))
        print(f"  {county}: {os.path.relpath(write_record(rec), ROOT)} — "
              f"{rec['unread_reason'] or str(len(rec['candidates'])) + ' candidate row(s)'}")
    with open(REPORT, "w", encoding="utf-8") as fh:
        fh.write(report(stored_records()))
    print(f"review sheet -> {os.path.relpath(REPORT, ROOT)}")
    return 0


def collect(batch_id: str) -> int:
    import anthropic                                                     # noqa: E402
    client = anthropic.Anthropic()
    with open(os.path.join(OUT_DIR, "_batches", f"{batch_id}.json"), encoding="utf-8") as fh:
        side = json.load(fh)
    b = client.messages.batches.retrieve(batch_id)
    if b.processing_status != "ended":
        print(f"batch {batch_id} still {b.processing_status}; try again later")
        return 0
    for res in client.messages.batches.results(batch_id):
        job = side["index"].get(res.custom_id)
        if job is None:
            continue
        doc = load_document(os.path.join(ROOT, job["path"]))
        if doc["sha256"] != job["sha256"]:
            print(f"  {job['path']} changed since submit — its read is discarded; re-run it")
            continue
        if res.result.type != "succeeded":
            msg = {"stop_reason": f"batch_{res.result.type}", "model_requested": side["model"]}
            rec = finish(job["county"], doc, msg)
            rec["unread_reason"] = f"batch item {res.result.type} — resubmit"
        else:
            rec = finish(job["county"], doc, _msg_dict(res.result.message, side["model"]))
        print(f"  {job['county']}: {os.path.relpath(write_record(rec), ROOT)} — "
              f"{rec['unread_reason'] or str(len(rec['candidates'])) + ' candidate row(s)'}")
    with open(REPORT, "w", encoding="utf-8") as fh:
        fh.write(report(stored_records()))
    print(f"review sheet -> {os.path.relpath(REPORT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
