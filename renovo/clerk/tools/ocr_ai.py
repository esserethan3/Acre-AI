"""Second read of OCR'd clerk documents by Claude Haiku: parties, document type, legal description.

For counties indexed from images (Loving). The OCR indexer's own party reads are trusted only for labelled
"Grantor:/Grantee:" blocks and lease openings (about 1 document in 10); this reads the rest. Results go to the
county's ai_dir as JSONL keyed by image path, and the ocr_index adapter uses them on the next load.

    python -m clerk.tools.ocr_ai loving --sample 600            # trial: 600 documents across all years, ~$0.10
    python -m clerk.tools.ocr_ai loving --all --batch           # everything through the Batch API (half price)
    python -m clerk.tools.ocr_ai loving --report                # coverage of what has been read so far

Needs ANTHROPIC_API_KEY in the environment (set in .env). Spends API credit: every run prints the tokens used and
what they cost. Resumable: documents already read are skipped.
"""
import argparse, collections, glob, json, os, random, re, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

from ..core import load_config
from ..adapters import ocr_index

MODEL = "claude-haiku-5-5"
PRICE_IN, PRICE_OUT = 0.10, 0.50          # USD per million tokens, standard; the Batch API is half
API = "https://api.anthropic.com/v1"

SYSTEM = """You index recorded documents for a Texas county clerk. You get OCR text (often noisy) of the first pages \
of one recorded instrument from Loving County, Texas. Return one JSON object and nothing else:
{"doc_type": "...", "grantors": ["..."], "grantees": ["..."], "legals": [{"section": "", "block": "", "survey": "", \
"abstract": "", "aliquot": "", "acres": ""}], "volume": "", "page": ""}
- doc_type: the instrument's title in capitals as written (e.g. "OIL, GAS AND MINERAL LEASE", "ASSIGNMENT OF OIL AND \
GAS LEASE", "MINERAL DEED", "RELEASE OF OIL AND GAS LEASE", "RIGHT OF WAY EASEMENT"), or "" if not identifiable.
- grantors: every party conveying, leasing, assigning, releasing or ratifying (lessor, assignor, grantor, mortgagor). \
grantees: every party receiving (lessee, assignee, grantee, beneficiary). Names only, as written: no addresses, no \
"a Texas corporation", no capacities like "as Trustee" unless part of the name (keep "X Trust", "Estate of X"). \
Split "John Doe and wife, Jane Doe" into two names. Fix an OCR misreading only when certain. If the text does not \
name a party, leave the list empty. Never invent a name.
- legals: each tract described: section, block, survey (e.g. "PSL", "T&P RR CO", "H&GN RR CO", "W&NW RR CO", \
"UNIVERSITY LANDS"), abstract number, aliquot part (e.g. "NW/4"), acres. Empty list if none.
- volume / page: the recording reference stamped on the document, if any.
"""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def _key():
    k = os.environ.get("ANTHROPIC_API_KEY")
    if not k:
        sys.exit("ANTHROPIC_API_KEY is not set (it lives in .env)")
    return k


def _req(method, url, body=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={
        "x-api-key": _key(), "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                raw = resp.read()
                return raw if url.endswith("/results") else json.loads(raw)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 529) and attempt < 5:
                time.sleep(2 ** attempt * 3)
                continue
            raise RuntimeError("API %s: %s" % (e.code, e.read()[:300].decode("utf8", "replace")))
        except (urllib.error.URLError, TimeoutError):
            if attempt < 5:
                time.sleep(2 ** attempt * 3)
                continue
            raise


def _params(text):
    t = re.sub(r"[ \t]+", " ", text)
    t = re.sub(r"\n{3,}", "\n\n", t)[:5000]
    # Haiku 5.5 thinks by default and thinking counts against max_tokens: with a small cap a reply could end
    # before the JSON (38% of the first trial). Copying names off a page needs no thinking.
    return {"model": MODEL, "max_tokens": 1200, "thinking": {"type": "disabled"}, "system": SYSTEM,
            "messages": [{"role": "user", "content": "OCR text:\n\n" + t}]}


def _parse(msg):
    txt = "".join(b.get("text", "") for b in msg.get("content", []) if b.get("type") == "text")
    m = re.search(r"\{.*\}", txt, re.S)
    try:
        out = json.loads(m.group(0)) if m else None
    except ValueError:
        out = None
    u = dict(msg.get("usage", {}))
    if out is None:
        u["error"] = "unparsed (stop_reason %s): %s" % (msg.get("stop_reason"), txt[:120].replace("\n", " "))
    return out, u


def documents(cfg):
    for f in sorted(glob.glob(os.path.join(cfg["ocr_dir"], "*.jsonl"))):
        for line in open(f, encoding="utf8"):
            r = json.loads(line)
            pages = r.get("text") or []
            if pages and any(p.strip() for p in pages):
                yield r["rel"], "\n\n--- page 2 ---\n\n".join(pages[:2])


def done_rels(ai_dir):
    s = set()
    for _, info in pending_batches(ai_dir):
        s.update(info["ids"].values())
    for f in glob.glob(os.path.join(ai_dir, "*.jsonl")):
        for line in open(f, encoding="utf8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("rel") and not r.get("error"):      # failed reads are tried again on the next run
                s.add(r["rel"])
    return s


def cost(usage_in, usage_out, batch):
    f = 0.5 if batch else 1.0
    return (usage_in * PRICE_IN + usage_out * PRICE_OUT) / 1e6 * f


def run_direct(todo, out_path, workers=8):
    tin = tout = n = bad = 0
    with open(out_path, "a", encoding="utf8") as fh, ThreadPoolExecutor(workers) as ex:
        def one(item):
            rel, text = item
            try:
                return rel, _parse(_req("POST", API + "/messages", _params(text)))
            except Exception as e:  # noqa: BLE001
                return rel, (None, {"error": str(e)[:200]})
        for rel, (res, usage) in ex.map(one, todo):
            n += 1
            tin += usage.get("input_tokens", 0)
            tout += usage.get("output_tokens", 0)
            if res is None:
                bad += 1
                fh.write(json.dumps(dict(rel=rel, error=usage.get("error", "unparsed"))) + "\n")
                if bad <= 3:
                    log("  failed %s: %s" % (rel[-30:], usage.get("error", "")[:160]))
            else:
                fh.write(json.dumps(dict(res, rel=rel, model=MODEL)) + "\n")
            if n % 100 == 0:
                log("  %d/%d read, %d failed, $%.2f so far" % (n, len(todo), bad, cost(tin, tout, False)))
    return n, bad, tin, tout


CHUNK = 12000          # documents per batch: keeps each request well under the API's 256 MB limit


def pending_batches(ai_dir):
    for f in sorted(glob.glob(os.path.join(ai_dir, "batch_*.json"))):
        if not os.path.exists(f + ".done"):
            yield f, json.load(open(f))


def run_batch(todo, out_path, ai_dir):
    tin = tout = n = bad = 0
    # batches submitted by an earlier run that stopped before collecting them
    for f, info in pending_batches(ai_dir):
        log("collecting earlier batch %s" % info["batch"])
        r = _collect(info["batch"], info["ids"], out_path)
        open(f + ".done", "w").write("collected\n")
        n, bad, tin, tout = n + r[0], bad + r[1], tin + r[2], tout + r[3]
    for start in range(0, len(todo), CHUNK):
        chunk = todo[start:start + CHUNK]
        tag = time.strftime("%H%M%S")
        ids = {"d%s%06d" % (tag, i): rel for i, (rel, _) in enumerate(chunk)}
        body = {"requests": [{"custom_id": cid, "params": _params(t)} for cid, (_, t) in zip(ids, chunk)]}
        b = _req("POST", API + "/messages/batches", body, timeout=900)
        f = os.path.join(ai_dir, "batch_%s.json" % b["id"])
        json.dump(dict(batch=b["id"], ids=ids), open(f, "w"))
        log("batch %s: %d documents submitted (%d of %d)" % (b["id"], len(chunk), start + len(chunk), len(todo)))
        r = _collect(b["id"], ids, out_path)
        open(f + ".done", "w").write("collected\n")
        n, bad, tin, tout = n + r[0], bad + r[1], tin + r[2], tout + r[3]
        log("  so far: %d read, %d failed, $%.2f" % (n, bad, cost(tin, tout, True)))
    return n, bad, tin, tout


def _collect(batch_id, ids, out_path):
    tin = tout = n = bad = 0
    b = _req("GET", API + "/messages/batches/" + batch_id)
    if True:
        while b.get("processing_status") != "ended":
            time.sleep(90)
            b = _req("GET", API + "/messages/batches/" + b["id"])
            c = b.get("request_counts", {})
            log("  %s: processing %s, done %s, errored %s" % (b["id"], c.get("processing"), c.get("succeeded"), c.get("errored")))
        raw = _req("GET", b["results_url"], timeout=600) if b.get("results_url") else b""
        with open(out_path, "a", encoding="utf8") as fh:
            for line in raw.decode("utf8").splitlines():
                r = json.loads(line)
                rel = ids.get(r["custom_id"])
                n += 1
                if r["result"]["type"] != "succeeded":
                    bad += 1
                    fh.write(json.dumps(dict(rel=rel, error=r["result"]["type"])) + "\n")
                    continue
                res, usage = _parse(r["result"]["message"])
                tin += usage.get("input_tokens", 0)
                tout += usage.get("output_tokens", 0)
                if res is None:
                    bad += 1
                    fh.write(json.dumps(dict(rel=rel, error=usage.get("error", "unparsed"))) + "\n")
                else:
                    fh.write(json.dumps(dict(res, rel=rel, model=MODEL)) + "\n")
    return n, bad, tin, tout


def compare(cfg, ai_dir, k=15):
    """Side by side: what OCR alone trusted vs. what the second read found."""
    ai = {}
    for f in glob.glob(os.path.join(ai_dir, "*.jsonl")):
        for line in open(f, encoding="utf8"):
            r = json.loads(line)
            if not r.get("error"):
                ai[r["rel"]] = r
    base = []
    for f in sorted(glob.glob(os.path.join(cfg["ocr_dir"], "*.jsonl"))):
        ocr_index.extract(f, dict(cfg={}), lambda r: base.append(r) if r["image_rel"] in ai else None)
    if not base:
        return
    n = len(base)
    had = sum(1 for r in base if r["parties"])
    got = sum(1 for r in base if ai[r["image_rel"]].get("grantors") or ai[r["image_rel"]].get("grantees"))
    both = sum(1 for r in base if ai[r["image_rel"]].get("grantors") and ai[r["image_rel"]].get("grantees"))
    leg0 = sum(1 for r in base if r["legals"])
    leg1 = sum(1 for r in base if r["legals"] or ai[r["image_rel"]].get("legals"))
    print("\n%d documents read twice:" % n)
    print("  with parties   OCR alone %3d%%   with second read %3d%%   (both sides named %d%%)" % (
        100 * had // n, 100 * got // n, 100 * both // n))
    print("  with a tract   OCR alone %3d%%   with second read %3d%%" % (100 * leg0 // n, 100 * leg1 // n))
    print("\nSamples (check a few against the images):")
    random.seed(1)
    for r in random.sample(base, min(k, n)):
        a = ai[r["image_rel"]]
        print("  %-34s %s" % (r["image_rel"][-34:], (a.get("doc_type") or "")[:40]))
        print("      grantors: %s" % "; ".join(a.get("grantors") or [])[:150])
        print("      grantees: %s" % "; ".join(a.get("grantees") or [])[:150])
        if a.get("legals"):
            l = a["legals"][0]
            print("      legal:    sec %s blk %s %s abst %s (%d tract%s)" % (l.get("section"), l.get("block"), l.get("survey"),
                                                                       l.get("abstract"), len(a["legals"]), "" if len(a["legals"]) == 1 else "s"))


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.tools.ocr_ai")
    ap.add_argument("county")
    ap.add_argument("--sample", type=int)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out-name", default="trial.jsonl", help="file for --sample results")
    a = ap.parse_args()
    cfg = load_config(a.county)
    ai_dir = cfg.get("ai_dir") or os.path.join(cfg["ocr_dir"], "ai")
    os.makedirs(ai_dir, exist_ok=True)
    if a.report:
        compare(cfg, ai_dir)
        return
    done = done_rels(ai_dir)
    docs = [d for d in documents(cfg) if d[0] not in done]
    if a.sample:
        random.seed(20261119)
        todo = random.sample(docs, min(a.sample, len(docs)))
        out = os.path.join(ai_dir, a.out_name)
    elif a.all:
        todo = docs
        out = os.path.join(ai_dir, "all.jsonl")
    else:
        sys.exit("say --sample N, --all [--batch] or --report")
    log("%d documents to read with %s (%d already read)%s" % (len(todo), MODEL, len(done), " via the Batch API" if a.batch else ""))
    n, bad, tin, tout = (run_batch(todo, out, ai_dir) if a.batch else run_direct(todo, out, a.workers))
    c = cost(tin, tout, a.batch)
    log("read %d, failed %d; %d input + %d output tokens = $%.2f" % (n, bad, tin, tout, c))
    if n and not a.all:
        rest = len(docs) - n
        per = c / n
        print("Projected for the remaining %d documents: about $%.0f standard, $%.0f with --batch" % (rest, per * rest, per * rest / 2))
    compare(cfg, ai_dir)
    if n and bad > 0.1 * n:
        sys.exit("more than 10%% of reads failed (%d of %d): stopping here" % (bad, n))


if __name__ == "__main__":
    main()
