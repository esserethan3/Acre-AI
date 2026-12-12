"""Read the recorded documents behind a title report's open items with the Claude API (Nov 2026).

    python -m pipeline.title_doc_read title/report/v3_targets.json --dry-run      fetch the pages, count them, estimate the cost; no API call
    python -m pipeline.title_doc_read title/report/v3_targets.json                read every target not yet read
    python -m pipeline.title_doc_read title/report/v3_targets.json --only A-776 --model claude-opus-5-5 --redo

Each target names a cite ("OPR 454/60", "DR 4/516-519", "DR 6/577 PROBATE") or "tract_mineral_deeds" (every mineral
or royalty deed indexed to the tract). The pages come from the running app (http://localhost:8000): the instrument's
recorded pages, or the volume scan when no instrument is indexed. The whole document goes to the model as a PDF with
the questions of every open item that cites it, and the answer is stored as JSON in title_doc_reading (and
title/report/v3_readings/). Readings are research notes for the title examiner, not conclusions.
The API key is read from ANTHROPIC_API_KEY on this machine; it is never written anywhere.
"""
import argparse, base64, datetime, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

from .dbconn import connect
from .lease_api import _user_env_key

APP = os.environ.get("APP_URL", "http://localhost:8000")
PRICE = {"claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}  # $/M tokens, estimate
TOK_PER_PAGE = 2500
MAX_PAGES = 80
DDL = """CREATE TABLE IF NOT EXISTS title_doc_reading (
    id serial PRIMARY KEY, tract_id bigint, abstract_label text, items int[], instrument_id bigint, cite text,
    questions text, model text, pages int, reading jsonb, input_tokens int, output_tokens int, cost_usd numeric,
    created timestamptz DEFAULT now())"""

PROMPT = """You are a title abstractor reading a recorded instrument from the Martin County, Texas records for a title report.
The report covers: {lands}.
Read the whole document (it may be typed, handwritten or a poor scan). The PDF may end with the start of the next recorded
instrument or begin mid-way through the previous one: read only the instrument the questions are about. Report only what the document says; do not draw legal
conclusions. Where the document is silent or illegible, use null and say so in notes. Quote exactly, with the PDF page number.

Questions for this document:
{questions}

Return ONLY a JSON object with these keys:
doc_type (as the document calls itself), execution_date (YYYY-MM-DD or null), recording_note (book/page or instrument no. stamped on it, or null),
grantors (list of names as written), grantees (list),
lands (list of {{description (quote), section, block, township, aliquot (e.g. "N/2", "SE/4", "all"), acres}}),
estate (one of "fee", "surface only", "minerals", "royalty", "leasehold", "lien", "probate", "unit/pooling", "other"),
interest_conveyed ({{fraction_as_written, of_what (e.g. "of the minerals", "of the royalty", "of production"), quote, page}} or null),
reservations (list of {{what, fraction_as_written, fixed_or_floating ("fixed"|"floating"|"unclear"|null, as the words read), reserved_to, quote, page}}),
exceptions_to_prior (list of {{what, quote, page}}),
executive_right ({{held_by, quote, page}} or null),
depth_or_interval ({{top, bottom, quote, page}} or null),
unit ({{name, lands_pooled (list), effective_date, interval_top, interval_bottom, quote, page}} or null),
probate ({{decedent, cause_no, devisees_of_these_lands (list), estate_closed (true|false|null), quote, page}} or null),
lien ({{lender, amount, maturity, released_here (bool)}} or null),
recited_prior_instruments (list of cites or descriptions the document refers to),
answers (list of {{question_no, answer, confidence ("high"|"medium"|"low"), quotes (list of {{text, page}})}}),
legibility ("good"|"fair"|"poor"), notes (one or two sentences)."""


def api_key():
    k = os.environ.get("ANTHROPIC_API_KEY") or _user_env_key()
    if not k:
        sys.exit("Set ANTHROPIC_API_KEY first (setx ANTHROPIC_API_KEY ...).")
    return k


def parse_cite(c):
    m = re.match(r"^\s*([A-Z]+)\s+(\d+[A-Z]?)/(\d+)(?:-(\d+))?\s*(.*)$", c)
    if not m:
        raise ValueError("bad cite %r" % c)
    return m.group(1), m.group(2), int(m.group(3)), int(m.group(4)) if m.group(4) else None, m.group(5).strip() or None


def resolve(cur, tract, cite):
    """-> list of (instrument_id or None, cite label, pdf url)."""
    if cite == "tract_mineral_deeds":
        cur.execute("""SELECT DISTINCT i.id, i.series, i.volume, i.page, i.recorded_date FROM instrument i
                       JOIN instrument_legal l ON l.instrument_id = i.id
                       WHERE l.tract_id = %s AND i.inst_type = 'MINERAL_ROYALTY_DEED' ORDER BY i.recorded_date""", (tract["tract_id"],))
        return [(r[0], "%s %s/%s" % (r[1], r[2], r[3]), "%s/api/instrument/%d/document.pdf" % (APP, r[0])) for r in cur.fetchall()]
    ser, vol, pg, to, hint = parse_cite(cite)
    cur.execute("""SELECT id, inst_type_raw FROM instrument WHERE county_fips = '48317' AND series = %s AND volume = %s AND page = %s
                   ORDER BY recorded_date""", (ser, vol, str(pg)))
    rows = cur.fetchall()
    if hint:
        rows = [r for r in rows if hint.upper() in (r[1] or "").upper()] or rows
    if rows and not to:
        r = rows[0]
        return [(r[0], "%s %s/%s" % (ser, vol, pg), "%s/api/instrument/%d/document.pdf" % (APP, r[0]))]
    n = (to - pg + 1) if to else 4
    q = urllib.parse.urlencode({"series": ser, "volume": vol, "page": pg, "count": min(n, 12), "county": "48317"})
    return [(rows[0][0] if rows else None, "%s %s/%s%s" % (ser, vol, pg, "-%d" % to if to else ""), "%s/api/records/book.pdf?%s" % (APP, q))]


def fetch(url):
    with urllib.request.urlopen(url, timeout=300) as r:
        return r.read()


def pdf_pages(b):
    try:
        from pypdf import PdfReader
        import io
        return len(PdfReader(io.BytesIO(b)).pages)
    except Exception:
        return max(1, b.count(b"/Type /Page") - b.count(b"/Type /Pages"))


def trim_pdf(b, n):
    from pypdf import PdfReader, PdfWriter
    import io
    rd, w = PdfReader(io.BytesIO(b)), PdfWriter()
    for i in range(min(n, len(rd.pages))):
        w.add_page(rd.pages[i])
    out = io.BytesIO(); w.write(out)
    return out.getvalue()


def call(model, key, pdf, prompt):
    body = {"model": model, "max_tokens": 8000,
            "messages": [{"role": "user", "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(pdf).decode()}},
                {"type": "text", "text": prompt}]}]}
    data = json.dumps(body).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=data, method="POST",
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                j = json.load(r)
            out = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
            s, e = out.find("{"), out.rfind("}")
            if s < 0 or e <= s:
                if attempt < 2:
                    continue
                raise ValueError("no JSON in the answer (stop_reason=%s)" % j.get("stop_reason"))
            return json.loads(out[s:e + 1]), j.get("usage", {})
        except urllib.error.HTTPError as ex:
            if ex.code in (429, 500, 502, 503, 529) and attempt < 4:
                time.sleep(15 * (attempt + 1)); continue
            raise RuntimeError("API error %s: %s" % (ex.code, ex.read().decode()[:300]))
    raise RuntimeError("API kept failing")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--model", default=os.environ.get("TITLE_API_MODEL", "claude-opus-5-5"))
    ap.add_argument("--redo", action="store_true", help="read again even if already read with this model")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(a.targets))
    outdir = os.path.join(here, "v3_readings"); os.makedirs(outdir, exist_ok=True)
    spec = json.load(open(a.targets, encoding="utf-8"))
    conn = connect(); cur = conn.cursor(); cur.execute(DDL)
    # one job per document: merge the questions of every item that cites it
    jobs = {}
    for t in spec["tracts"]:
        if a.only and a.only != t["ab"]:
            continue
        for tg in t["targets"]:
            for c in tg["cites"]:
                for iid, label, url in resolve(cur, t, c):
                    k = (t["ab"], label)
                    j = jobs.setdefault(k, {"tract": t, "label": label, "iid": iid, "url": url, "items": [], "qs": []})
                    if tg["item"] not in j["items"]:
                        j["items"].append(tg["item"])
                    if tg["question"] not in j["qs"]:
                        j["qs"].append(tg["question"])
    pin, pout = PRICE.get(a.model, (4.0, 20.0))
    print("%d documents to read with %s" % (len(jobs), a.model))
    key = None if a.dry_run else api_key()
    tot_pages = tot_cost = 0.0; done = skipped = failed = 0
    for n, (k, j) in enumerate(sorted(jobs.items()), 1):
        if a.limit and done >= a.limit:
            break
        if not a.redo:
            cur.execute("SELECT 1 FROM title_doc_reading WHERE abstract_label = %s AND cite = %s AND model = %s AND reading IS NOT NULL", (k[0], j["label"], a.model))
            if cur.fetchone():
                skipped += 1; continue
        try:
            pdf = fetch(j["url"])
        except Exception as e:
            print("  [%d] %s %s: pages not available (%s)" % (n, k[0], j["label"], e)); failed += 1; continue
        pages = pdf_pages(pdf)
        # the app cuts at 12 pages by default; long instruments (PSAs, probates) need the rest, and one-page cuts of
        # old deed records often miss the continuation page
        if "/document.pdf" in j["url"] and (pages >= 12 or (pages < 3 and j["label"].split()[0] in ("DR", "DT", "MISC"))):
            try:
                pdf = fetch(j["url"] + "?pages=" + ("40" if pages >= 12 else "3")); pages = pdf_pages(pdf)
            except Exception:
                pass
        if pages > MAX_PAGES:
            pdf = trim_pdf(pdf, MAX_PAGES); pages = MAX_PAGES
        est_in = pages * TOK_PER_PAGE + 1500
        est = est_in / 1e6 * pin + 2500 / 1e6 * pout
        tot_pages += pages
        if a.dry_run:
            tot_cost += est
            print("  [%d] %s %-16s items %-8s %3d pages  ~$%.3f" % (n, k[0], j["label"], ",".join(map(str, j["items"])), pages, est))
            continue
        qs = "\n".join("%d. %s" % (i + 1, q) for i, q in enumerate(j["qs"]))
        try:
            reading, usage = call(a.model, key, pdf, PROMPT.format(lands=j["tract"]["lands"], questions=qs))
        except Exception as e:
            print("  [%d] %s %s: FAILED %s" % (n, k[0], j["label"], e)); failed += 1; continue
        ti, to = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        cost = ti / 1e6 * pin + to / 1e6 * pout; tot_cost += cost; done += 1
        cur.execute("""INSERT INTO title_doc_reading (tract_id, abstract_label, items, instrument_id, cite, questions, model, pages, reading,
                       input_tokens, output_tokens, cost_usd) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (j["tract"]["tract_id"], k[0], j["items"], j["iid"], j["label"], qs, a.model, pages, json.dumps(reading), ti, to, round(cost, 4)))
        fn = re.sub(r"[^A-Za-z0-9]+", "_", "%s_%s" % (k[0], j["label"])).strip("_") + ".json"
        json.dump({"cite": j["label"], "tract": k[0], "items": j["items"], "questions": j["qs"], "model": a.model, "pages": pages,
                   "reading": reading}, open(os.path.join(outdir, fn), "w", encoding="utf-8"), indent=1)
        print("  [%d] %s %-16s %3d pages  $%.3f  %s" % (n, k[0], j["label"], pages, cost, (reading.get("doc_type") or "")[:40]))
    print("%s: %d read, %d already read, %d failed; %d pages; %s $%.2f" % (
        "DRY RUN" if a.dry_run else "Done", done, skipped, failed, tot_pages, "estimated" if a.dry_run else "spent", tot_cost))


if __name__ == "__main__":
    main()
