"""Compare Claude models on hand-read Martin leases (db/_q/lease_terms_eval.csv) before choosing one for lease_api.

    python -m pipeline.eval_models [--n 100] [--models claude-haiku-5-5,claude-sonnet-5-5]

Sends the same OCR text and prompt as lease_api, scores each field against the hand readings and writes
pipeline/logs/model_eval_summary.txt (plus raw answers in model_eval_<model>.jsonl). Writes nothing to lease_terms.
"""
import argparse, csv, json, os, random, re, time
from concurrent.futures import ThreadPoolExecutor

from .dbconn import connect
from .lease_api import call, _user_env_key

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, "logs")
PRICE = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00), "claude-opus-5-5": (4.00, 20.00)}  # $/M in, out


def tb(x):
    return {"t": True, "f": False, "true": True, "false": False}.get((x or "").strip().lower())


def roy(x):
    if x in (None, ""):
        return None
    s = str(x).lower().replace("th", "").strip()
    m = re.match(r"^\s*(\d+)\s*/\s*(\d+)", s)
    if m:
        return round(int(m.group(1)) / int(m.group(2)), 4)
    m = re.match(r"^\s*([\d.]+)\s*%", s)
    if m:
        return round(float(m.group(1)) / 100, 4)
    try:
        v = float(s.split()[0]); return round(v / 100 if v > 1 else v, 4)
    except Exception:
        return None


def num(x):
    try:
        return float(x)
    except Exception:
        return None


FIELDS = ["pugh_clause", "depth_clause", "shut_in_clause", "pooling_allowed", "primary_term_years", "royalty", "cessation_days", "lease_date"]


def score(truth, ans):
    out = {}
    for f in FIELDS:
        g, v = truth.get(f), ans.get(f) if isinstance(ans, dict) else None
        if f in ("pugh_clause", "depth_clause", "shut_in_clause", "pooling_allowed"):
            g = tb(g)
            if g is None:
                continue
            v = None if v is None else bool(v)
            out[f] = "unknown" if v is None else ("ok" if v == g else ("FP" if v else "FN"))
        elif f == "royalty":
            g, v = roy(g), roy(v)
            if g is None:
                continue
            out[f] = "unknown" if v is None else ("ok" if abs(g - v) < 0.002 else "bad")
        elif f == "lease_date":
            if not g:
                continue
            out[f] = "unknown" if not v else ("ok" if str(v)[:10] == g[:10] else "bad")
        else:
            g, v = num(g), num(v)
            if g is None:
                continue
            out[f] = "unknown" if v is None else ("ok" if abs(g - v) < 0.05 else "bad")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--models", default="claude-haiku-5-5,claude-sonnet-5-5")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--tag", default="", help="suffix for the output files, e.g. excerpt-low")
    a = ap.parse_args()
    key = os.environ.get("ANTHROPIC_API_KEY") or _user_env_key()
    truth = {r["instrument_id"]: r for r in csv.DictReader(open(os.path.join(os.path.dirname(HERE), "_q", "lease_terms_eval.csv"), encoding="utf-8"))
             if r["doc_kind"] == "lease"}
    with connect() as conn:
        texts = dict(conn.execute("SELECT instrument_id::text, text FROM lease_ocr_text WHERE instrument_id = ANY(%s::bigint[])",
                                  ([int(i) for i in truth],)).fetchall())
    ids = sorted(i for i in truth if texts.get(i))
    rnd = random.Random(7)
    # half the sample from leases with a hand-read Pugh or depth clause, so those fields get a fair test
    clause = [i for i in ids if tb(truth[i]["pugh_clause"]) or tb(truth[i]["depth_clause"])]
    rest = [i for i in ids if i not in set(clause)]
    sample = rnd.sample(clause, min(len(clause), a.n // 2))
    sample += rnd.sample(rest, min(len(rest), a.n - len(sample)))
    report = ["Model comparison on %d hand-read Martin leases (%s) [%s; excerpt=%s effort=%s thinking=%s]" % (
        len(sample), time.strftime("%Y-%m-%d %H:%M"), a.tag or "-", os.environ.get("LEASE_API_EXCERPT", "1"),
        os.environ.get("LEASE_API_EFFORT", "low"), os.environ.get("LEASE_API_THINKING", "off")), ""]
    for model in [m.strip() for m in a.models.split(",") if m.strip()]:
        t0 = time.time()
        def one(iid):
            try:
                ans, usage = call(model, key, texts[iid])
                return iid, ans, usage, None
            except Exception as ex:
                return iid, None, {}, str(ex)[:200]
        with ThreadPoolExecutor(a.workers) as ex:
            res = list(ex.map(one, sample))
        tin = sum(u.get("input_tokens", 0) for _, _, u, _ in res)
        tout = sum(u.get("output_tokens", 0) for _, _, u, _ in res)
        pi, po = PRICE.get(model, (0, 0))
        cost = tin / 1e6 * pi + tout / 1e6 * po
        with open(os.path.join(LOGS, "model_eval_%s%s.jsonl" % (model, ("_" + a.tag) if a.tag else "")), "w", encoding="utf-8") as fh:
            for iid, ans, u, err in res:
                fh.write(json.dumps({"instrument_id": iid, "answer": ans, "usage": u, "error": err, "score": score(truth[iid], ans or {})}) + "\n")
        tally = {}
        for iid, ans, u, err in res:
            for f, s in score(truth[iid], ans or {}).items():
                tally.setdefault(f, {}).setdefault(s, 0)
                tally[f][s] += 1
        errs = sum(1 for r in res if r[3])
        report.append("== %s   %.0fs   errors %d   tokens in %d out %d   cost about $%.2f   (per lease $%.4f)" % (
            model, time.time() - t0, errs, tin, tout, cost, cost / max(1, len(sample))))
        for f in FIELDS:
            t = tally.get(f, {})
            n = sum(t.values())
            if n:
                report.append("   %-20s ok %3d/%-3d (%3.0f%%)   %s" % (f, t.get("ok", 0), n, 100.0 * t.get("ok", 0) / n,
                              "  ".join("%s %d" % (k, v) for k, v in sorted(t.items()) if k != "ok")))
        report.append("")
    txt = "\n".join(report)
    open(os.path.join(LOGS, "model_eval_summary%s.txt" % (("_" + a.tag) if a.tag else "")), "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
