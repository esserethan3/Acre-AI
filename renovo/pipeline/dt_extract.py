"""Read Martin's pre-1991 Deed of Trust volumes (no index exists) into instruments, from the book-OCR text.

    python -m pipeline.dt_extract test   [--vol 110] [--chunks 6]     # synchronous spot check, prints results
    python -m pipeline.dt_extract submit --vols 70-132                # Message Batches (half price)
    python -m pipeline.dt_extract collect [--wait]
    python -m pipeline.dt_extract status

Input: data/ocr_pre1993/DT/DT_<vol>.jsonl (one OCR page per line; only volumes with a .done marker).
Each request carries 4 consecutive pages plus the start of the next page; the model reports every instrument that
BEGINS on those 4 pages (type, dates, debtors, lender, trustee, amount, land, and the lien a release/assignment/
extension refers to). Output: %USERPROFILE%/Downloads/dt_extract/out/DT<vol>_p<first page>.json.
Settings: Sonnet 5.5, thinking off, effort low (DT_EFFORT), max 4000 tokens.
"""
import argparse, glob, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor

from .idx_transcribe import http
from .lease_api import _user_env_key

HERE = os.path.dirname(os.path.abspath(__file__))
OCR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "data", "ocr_pre1993", "DT")
WORK = os.environ.get("DT_WORK") or os.path.join(os.path.expanduser("~"), "Downloads", "dt_extract")
MODEL = os.environ.get("DT_MODEL", "claude-sonnet-5-5")
CHUNK = 4
PROMPT = """Below is OCR text (noisy, from scanned typewritten/printed pages) of pages %d-%d of Deed of Trust Records
Volume %s, Martin County, Texas, plus the first lines of the following page for context. Each volume holds recorded
liens and related instruments one after another; an instrument can run over several pages.

List every recorded instrument that BEGINS on pages %d-%d (not ones that only continue from an earlier page).
Return only JSON:
{"continued_from_previous": true|false,
 "instruments": [{"start_page": int,
   "type": "DEED_OF_TRUST" | "RELEASE" | "PARTIAL_RELEASE" | "TRANSFER_OF_LIEN" | "EXTENSION" | "MODIFICATION" |
           "SUBORDINATION" | "FINANCING_STATEMENT" | "MECHANICS_LIEN" | "VENDORS_LIEN" | "OTHER",
   "type_text": "the instrument's own title, short",
   "date": "YYYY-MM-DD or null (date signed)", "filed": "YYYY-MM-DD or null (clerk's filing date)",
   "debtors": ["borrower / grantor / debtor names, as written"],
   "lender": ["beneficiary / secured party / lien holder / for a release: the holder releasing"],
   "trustee": "name or null",
   "amount": number or null (principal of the note),
   "legal": "the land, short: section/block/township/survey/abstract or lot/block/addition and town; null if none",
   "acres": number or null,
   "refers_to": [{"series": "DT" | "DR", "volume": "..", "page": ".."}],
   "confidence": 0.0-1.0}]}
Names: keep the people/companies, drop "et ux"/"husband and wife". refers_to: the recording of the lien a release,
transfer, extension or modification affects, when the text cites it (Vol/Page). Use null when unreadable; never guess.

"""


def volumes(spec):
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += [str(v) for v in range(int(a), int(b or a) + 1)]
    return out


def pages(vol):
    f = os.path.join(OCR, "DT_%s.jsonl" % vol)
    if not os.path.exists(os.path.join(OCR, "DT_%s.done" % vol)):
        return None
    P = {}
    for line in open(f, encoding="utf-8"):
        j = json.loads(line)
        P[j["page"]] = re.sub(r"[ \t]+", " ", j.get("text") or "")
    return P


def body(vol, P, first):
    last = min(first + CHUNK - 1, max(P))
    txt = "".join("\n=== PAGE %d ===\n%s" % (p, P.get(p, "")[:6000]) for p in range(first, last + 1))
    if last + 1 in P:
        txt += "\n=== PAGE %d (context only) ===\n%s" % (last + 1, P[last + 1][:700])
    b = {"model": MODEL, "max_tokens": 4000, "messages": [{"role": "user", "content": PROMPT % (first, last, vol, first, last) + txt}]}
    if MODEL.startswith(("claude-sonnet-5-5", "claude-opus-5-5")):
        b["thinking"] = {"type": "between_tools"}
        b["output_config"] = {"effort": os.environ.get("DT_EFFORT", "low")}
    return b


def requests_for(vol):
    P = pages(vol)
    if not P:
        return []
    return [("DT%s_p%04d" % (vol, f), body(vol, P, f)) for f in range(min(P), max(P) + 1, CHUNK)]


def parse(msg):
    out = "".join(c.get("text", "") for c in msg.get("content", []) if c.get("type") == "text")
    s, e = out.find("{"), out.rfind("}")
    try:
        return json.loads(out[s:e + 1])
    except Exception as ex:
        return {"error": str(ex)[:200], "raw": out}


def save(cid, msg):
    os.makedirs(os.path.join(WORK, "out"), exist_ok=True)
    d = parse(msg)
    d["_usage"] = msg.get("usage", {})
    json.dump(d, open(os.path.join(WORK, "out", cid + ".json"), "w"), indent=1)
    return d


def key():
    return os.environ.get("ANTHROPIC_API_KEY") or _user_env_key()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["test", "submit", "collect", "status"])
    ap.add_argument("--vol", default="110")
    ap.add_argument("--vols", default="70-132")
    ap.add_argument("--chunks", type=int, default=6)
    ap.add_argument("--start", type=int, default=161, help="first page of the test window")
    ap.add_argument("--wait", action="store_true")
    a = ap.parse_args()
    os.makedirs(WORK, exist_ok=True)
    if a.action == "test":
        reqs = [r for r in requests_for(a.vol) if int(r[0].rsplit("_p", 1)[1]) >= a.start][:a.chunks]
        k = key()
        def one(r):
            msg = json.loads(http("POST", "https://api.anthropic.com/v1/messages", k, r[1]))
            return r[0], save(r[0], msg), msg.get("usage", {})
        tin = tout = 0
        with ThreadPoolExecutor(6) as ex:
            for cid, d, u in ex.map(one, reqs):
                tin += u.get("input_tokens", 0); tout += u.get("output_tokens", 0)
                print("\n==", cid, "in", u.get("input_tokens"), "out", u.get("output_tokens"))
                for i in d.get("instruments", []):
                    print("  p%-4s %-16s %s | %s -> %s | $%s | %s | refs %s" % (i.get("start_page"), i.get("type"), i.get("filed") or i.get("date"),
                          "; ".join(i.get("debtors") or [])[:40], "; ".join(i.get("lender") or [])[:30], i.get("amount"), (i.get("legal") or "")[:60], i.get("refers_to")))
                if "error" in d:
                    print("  ERROR", d["error"])
        n = sum(len(requests_for(v)) for v in volumes(a.vols))
        per = (tin / 1e6 * 1 + tout / 1e6 * 5) / max(1, len(reqs))
        print("\n%d requests in DT %s: about $%.0f at batch rates" % (n, a.vols, n * per))
    elif a.action == "submit":
        done = {os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(WORK, "out", "*.json"))
                if "error" not in open(f).read(200)}
        k, ids = key(), []
        reqs = [r for v in volumes(a.vols) for r in requests_for(v) if r[0] not in done]
        for i in range(0, len(reqs), 2000):
            part = reqs[i:i + 2000]
            b = json.loads(http("POST", "https://api.anthropic.com/v1/messages/batches", k,
                                {"requests": [{"custom_id": c, "params": p} for c, p in part]}))
            ids.append(b["id"]); print("submitted", b["id"], len(part), flush=True)
        f = os.path.join(WORK, "batches.json")
        json.dump((json.load(open(f)) if os.path.exists(f) else []) + ids, open(f, "w"))
    else:
        k = key(); f = os.path.join(WORK, "batches.json")
        ids = json.load(open(f)) if os.path.exists(f) else []
        while True:
            pending = 0
            for bid in ids:
                b = json.loads(http("GET", "https://api.anthropic.com/v1/messages/batches/" + bid, k))
                mark = os.path.join(WORK, "out", bid + ".collected")
                if b["processing_status"] != "ended":
                    pending += 1; print(bid, b["processing_status"], b.get("request_counts"), flush=True); continue
                if a.action == "status" or os.path.exists(mark):
                    continue
                n = 0
                for line in http("GET", b["results_url"], k).decode().splitlines():
                    r = json.loads(line)
                    if r["result"]["type"] == "succeeded":
                        save(r["custom_id"], r["result"]["message"]); n += 1
                open(mark, "w").write(str(n)); print(bid, "collected", n, flush=True)
            if a.action == "status" or not (a.wait and pending):
                return
            time.sleep(300)


if __name__ == "__main__":
    main()
