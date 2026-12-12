"""Transcribe handwritten Direct/Reverse General Index to Deeds pages with Claude vision.

    python -m pipeline.idx_transcribe test   DIR          read every *.jpg in DIR now (8 at a time), write DIR/out/<page>.json
    python -m pipeline.idx_transcribe submit DIR [--model]  send every *.jpg in DIR as Message Batches (half price)
    python -m pipeline.idx_transcribe collect DIR [--wait]  download finished batches into DIR/out/

Page file names are <book><view>_<pdf page>.jpg, e.g. 12D_237.jpg (D = direct/grantor index, R = reverse/grantee).
Each output row: grantor, grantee, description, acres, kind, inst_date, file_date, book, page, struck, legible.
"""
import base64, glob, json, os, re, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

from .lease_api import _user_env_key

MODEL = os.environ.get("IDX_MODEL", "claude-sonnet-5-5")
PROMPT = """This is one page of a handwritten county "General Index to Deeds" ledger (Martin County, Texas).
It is a %s index: %s
(The ledger years may be earlier than 1979; read 2-digit years in context of the book, 1883-1992.)
Transcribe EVERY handwritten entry line on the page, top to bottom. Return ONLY JSON:
{"header": "<printed title>", "printed_page": "<page number printed top right or null>",
 "rows": [{"line": <1-based line on the page>,
           "grantor": "<Surname, Given names as written; keep et al / et ux / et vir / Trustee / Estate words>",
           "grantee": "<as written>",
           "description": "<Description of land column as written, e.g. 'See Record', 'Lot 5 Blk 3 Ridgelea', 'Sec 12 Blk 35 T-1-N'>",
           "acres": "<No. of acres or Lot/Blk column, or null>",
           "kind": "<Kind of instrument as written, e.g. 'W.D.', 'O&G M.L.', 'R/W', 'Rel', 'D/T', 'Aff', 'M.D.'>",
           "inst_date": "YYYY-MM-DD (2-digit years are 19xx; use null for parts you cannot read)",
           "file_date": "YYYY-MM-DD",
           "book": "<Book column>", "page": "<Page column>",
           "struck": <true if the entry is crossed out / marked wrong page>,
           "legible": <0-1 how sure you are of this row overall>}]}
Ditto marks or blank cells that repeat the line above: copy the value from the line above.
Do not invent rows for empty ruled lines. If a value is unreadable use null.
Output valid JSON: escape any double quote inside a value as \\" (or use single quotes for nicknames). Work quickly; do not deliberate at length."""
VIEW = {"A": ("DIRECT or REVERSE (read the printed title)", "if the printed title says DIRECT, the first name columns are the GRANTOR and the next is the GRANTEE; if it says REVERSE, the first name columns are the GRANTEE and the next is the GRANTOR. Always return grantor and grantee correctly whatever the column order."),
        "D": ("DIRECT (grantor)", "the first name columns are the GRANTOR (surname, given name); the next column is the GRANTEE."),
        "R": ("REVERSE (grantee)", "the first name columns are the GRANTEE (surname, given name); the next column is the GRANTOR.")}


MAX_TOKENS = int(os.environ.get("IDX_MAX_TOKENS", "8000"))


def request_body(path):
    name = os.path.basename(path)
    tag = re.split(r"[-_]", name)[0]
    view = "R" if tag.endswith("R") else ("D" if tag.endswith("D") else "A")
    img = base64.b64encode(open(path, "rb").read()).decode()
    body_extra = {}
    if os.environ.get("IDX_THINKING", "off") == "off":          # cost control: no up-front thinking, low effort
        body_extra = {"thinking": {"type": "between_tools"}, "output_config": {"effort": os.environ.get("IDX_EFFORT", "low")}}
    return {"model": MODEL, "max_tokens": MAX_TOKENS, **body_extra, "messages": [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img}},
        {"type": "text", "text": PROMPT % VIEW[view]}]}]}


def http(method, url, key, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.read()
        except urllib.error.HTTPError as ex:
            body_txt = ex.read().decode(errors="replace")[:500]
            if ex.code in (429, 500, 502, 503, 529) and attempt < 5:
                time.sleep(15 * (attempt + 1)); continue
            raise RuntimeError("%s %s -> %s %s" % (method, url, ex.code, body_txt))


def parse(msg):
    out = "".join(c.get("text", "") for c in msg.get("content", []) if c.get("type") == "text")
    s, e = out.find("{"), out.rfind("}")
    try:
        return json.loads(out[s:e + 1])
    except Exception:
        return salvage(out)


def salvage(out):
    """Keep every complete row object from a cut-off or slightly broken answer."""
    import re as _re
    rows = []
    for m in _re.finditer(r'\{"line"\s*:.*?\}(?=\s*,\s*\{"line"|\s*\]|\s*$)', out, _re.S):
        txt = m.group(0)
        try:
            rows.append(json.loads(txt))
        except Exception:
            try:   # an unescaped quote inside a value: escape quotes that are not next to : , { }
                rows.append(json.loads(_re.sub(r'(?<=[^:,{\s])"(?=[^:,}\]])', '\\"', txt)))
            except Exception:
                pass
    if not rows:
        raise ValueError("no rows recovered")
    return {"rows": rows, "salvaged": True}


def save(dirpath, name, msg, usage):
    os.makedirs(os.path.join(dirpath, "out"), exist_ok=True)
    try:
        d = parse(msg)
    except Exception as ex:
        d = {"error": str(ex)[:200], "raw": "".join(c.get("text", "") for c in msg.get("content", []) if c.get("type") == "text")}
    d["_usage"] = usage
    d["_page"] = name
    json.dump(d, open(os.path.join(dirpath, "out", os.path.splitext(name)[0] + ".json"), "w"), indent=1)
    return d


def test(dirpath):
    key = os.environ.get("ANTHROPIC_API_KEY") or _user_env_key()
    files = sorted(glob.glob(os.path.join(dirpath, "*.jpg")))
    def one(p):
        t = time.time()
        msg = json.loads(http("POST", "https://api.anthropic.com/v1/messages", key, request_body(p)))
        d = save(dirpath, os.path.basename(p), msg, msg.get("usage", {}))
        return os.path.basename(p), len(d.get("rows", [])), msg.get("usage", {}), round(time.time() - t)
    tin = tout = 0
    with ThreadPoolExecutor(8) as ex:
        for name, n, u, sec in ex.map(one, files):
            tin += u.get("input_tokens", 0); tout += u.get("output_tokens", 0)
            print("%-14s %3d rows  %ds  in %s out %s" % (name, n, sec, u.get("input_tokens"), u.get("output_tokens")), flush=True)
    print("total tokens in %d out %d; about $%.2f at standard Sonnet rates" % (tin, tout, tin / 1e6 * 2 + tout / 1e6 * 10))


def submit(dirpath, chunk=300):
    key = os.environ.get("ANTHROPIC_API_KEY") or _user_env_key()
    files = sorted(glob.glob(os.path.join(dirpath, "*.jpg")))
    done = set()
    for f in glob.glob(os.path.join(dirpath, "out", "*.json")):
        try:
            if "error" not in json.load(open(f)):
                done.add(os.path.splitext(os.path.basename(f))[0])
        except Exception:
            pass
    files = [f for f in files if os.path.splitext(os.path.basename(f))[0] not in done]
    ids = []
    for i in range(0, len(files), chunk):
        part = files[i:i + chunk]
        reqs = [{"custom_id": os.path.splitext(os.path.basename(p))[0].replace("(", "").replace(")", "")[:64],
                 "params": request_body(p)} for p in part]
        b = json.loads(http("POST", "https://api.anthropic.com/v1/messages/batches", key, {"requests": reqs}))
        ids.append(b["id"])
        print("submitted %s with %d pages" % (b["id"], len(part)), flush=True)
    old = json.load(open(os.path.join(dirpath, "batches.json"))) if os.path.exists(os.path.join(dirpath, "batches.json")) else []
    json.dump(old + ids, open(os.path.join(dirpath, "batches.json"), "w"))


def collect(dirpath, wait=False):
    key = os.environ.get("ANTHROPIC_API_KEY") or _user_env_key()
    ids = json.load(open(os.path.join(dirpath, "batches.json")))
    while True:
        pending = 0
        for bid in ids:
            b = json.loads(http("GET", "https://api.anthropic.com/v1/messages/batches/" + bid, key))
            if b["processing_status"] != "ended":
                pending += 1
                print(bid, b["processing_status"], b.get("request_counts"), flush=True)
                continue
            if os.path.exists(os.path.join(dirpath, "out", bid + ".collected")):
                continue
            # (a retry run's results overwrite the failed page files they replace)
            n = 0
            for line in http("GET", b["results_url"], key).decode().splitlines():
                r = json.loads(line)
                if r["result"]["type"] == "succeeded":
                    save(dirpath, r["custom_id"] + ".jpg", r["result"]["message"], r["result"]["message"].get("usage", {}))
                    n += 1
            open(os.path.join(dirpath, "out", bid + ".collected"), "w").write(str(n))
            print("%s: collected %d pages" % (bid, n), flush=True)
        if not (wait and pending):
            return
        time.sleep(300)


def resalvage(dirpath):
    """Re-parse saved failed pages (their raw text is kept) with salvage(); report how many pages still need a retry."""
    fixed = still = 0
    for f in glob.glob(os.path.join(dirpath, "out", "*.json")):
        d = json.load(open(f))
        if "error" in d and d.get("raw"):
            try:
                r = salvage(d["raw"])
                r.update(_usage=d.get("_usage"), _page=d.get("_page"), salvaged_partial=True)
                json.dump(r, open(f, "w"), indent=1)
                fixed += 1
            except Exception:
                still += 1
    print("salvaged %d pages; %d still need a retry" % (fixed, still))


if __name__ == "__main__":
    act, d = sys.argv[1], sys.argv[2]
    {"test": test, "submit": submit, "collect": lambda x: collect(x, "--wait" in sys.argv),
     "resalvage": lambda x: resalvage(x)}[act](d)
