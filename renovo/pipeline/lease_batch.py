"""Read queued leases with the Claude Message Batches API (half price; results within 24 hours).

    python -m pipeline.lease_batch 48317 submit  [--max-priority 3] [--limit N] [--chunk 2000] [--model claude-sonnet-5-5] [--dry-run]
    python -m pipeline.lease_batch 48317 status
    python -m pipeline.lease_batch 48317 collect [--wait]      (--wait polls every 5 minutes until every batch has ended)

submit   sends every lease_target row with api_status 'queued' (same prompt and model as lease_api), in batches of
         --chunk requests, records each batch in lease_api_batch and marks the leases 'batch'.
collect  downloads finished batches, writes lease_terms through lease_api.save, marks leases 'done', and puts
         expired or failed ones back to 'queued'. Then re-score with:  python -m pipeline <fips> run --from lease_verdict
"""
import argparse, json, os, sys, time, urllib.request, urllib.error

from .dbconn import connect
from .lease_api import PROMPT, save, _user_env_key, request_params

API = "https://api.anthropic.com/v1/messages/batches"
PRICE_BATCH = {"claude-sonnet-5-5": (1.00, 5.00), "claude-haiku-5-5": (0.05, 0.25), "claude-opus-5-5": (2.00, 10.00)}
DDL = """CREATE TABLE IF NOT EXISTS lease_api_batch (
    batch_id text PRIMARY KEY, county_fips text, model text, requests int, created timestamptz DEFAULT now(),
    status text, ended timestamptz, counts jsonb, collected timestamptz, input_tokens bigint, output_tokens bigint)"""


def key():
    k = os.environ.get("ANTHROPIC_API_KEY") or _user_env_key()
    if not k:
        sys.exit("Set ANTHROPIC_API_KEY first (setx ANTHROPIC_API_KEY ...).")
    return k


def http(method, url, k, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "x-api-key": k, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.read()
        except urllib.error.HTTPError as ex:
            if ex.code in (429, 500, 502, 503, 529) and attempt < 5:
                time.sleep(15 * (attempt + 1)); continue
            raise RuntimeError("%s %s -> %s %s" % (method, url, ex.code, ex.read().decode()[:400]))
        except urllib.error.URLError:
            if attempt < 5:
                time.sleep(15 * (attempt + 1)); continue
            raise


def submit(a, conn):
    rows = conn.execute("""SELECT t.instrument_id, o.text FROM lease_target t JOIN lease_ocr_text o USING (instrument_id)
                           WHERE t.county_fips = %s AND t.api_status = 'queued' AND t.priority <= %s AND t.priority >= %s
                           ORDER BY t.priority, t.recorded_date DESC LIMIT %s""", (a.fips, a.max_priority, a.min_priority, a.limit)).fetchall()
    from .lease_api import excerpt
    tin = sum(len(excerpt(t)) for _, t in rows) / 3.5 + len(rows) * 450
    pi, po = PRICE_BATCH.get(a.model, (0, 0))
    print("%d leases queued (priority <= %d); about %.1fM input tokens; estimated cost about $%.0f at batch rates (%s)" % (
        len(rows), a.max_priority, tin / 1e6, tin / 1e6 * pi + len(rows) * 600 / 1e6 * po, a.model), flush=True)
    if a.dry_run or not rows:
        return
    k = key()
    for i in range(0, len(rows), a.chunk):
        part = rows[i:i + a.chunk]
        reqs = [{"custom_id": "L%d" % iid, "params": request_params(a.model, text)} for iid, text in part]
        b = json.loads(http("POST", API, k, {"requests": reqs}))
        conn.execute("INSERT INTO lease_api_batch (batch_id, county_fips, model, requests, status) VALUES (%s,%s,%s,%s,%s)",
                     (b["id"], a.fips, a.model, len(part), b.get("processing_status")))
        conn.execute("UPDATE lease_target SET api_status = 'batch ' || %s, updated = now() WHERE instrument_id = ANY(%s)",
                     (b["id"], [iid for iid, _ in part]))
        print("submitted %s with %d leases" % (b["id"], len(part)), flush=True)


def parse(msg):
    out = "".join(c.get("text", "") for c in msg.get("content", []) if c.get("type") == "text")
    s, e = out.find("{"), out.rfind("}")
    if s < 0 or e <= s:
        raise ValueError("no JSON (stop_reason=%s)" % msg.get("stop_reason"))
    return json.loads(out[s:e + 1])


def collect(a, conn):
    k = key()
    open_batches = conn.execute("SELECT batch_id, model FROM lease_api_batch WHERE county_fips = %s AND collected IS NULL",
                                (a.fips,)).fetchall()
    pending = 0
    for bid, model in open_batches:
        b = json.loads(http("GET", "%s/%s" % (API, bid), k))
        conn.execute("UPDATE lease_api_batch SET status = %s, counts = %s, ended = %s WHERE batch_id = %s",
                     (b["processing_status"], json.dumps(b.get("request_counts")), b.get("ended_at"), bid))
        if b["processing_status"] != "ended" or not b.get("results_url"):
            pending += 1
            print("%s: %s %s" % (bid, b["processing_status"], b.get("request_counts")), flush=True)
            continue
        dates = dict(conn.execute("""SELECT t.instrument_id, i.instrument_date FROM lease_target t JOIN instrument i ON i.id = t.instrument_id
                                     WHERE t.api_status = 'batch ' || %s""", (bid,)).fetchall())
        ok = bad = tin = tout = 0
        for line in http("GET", b["results_url"], k).decode().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            iid = int(r["custom_id"][1:])
            res = r["result"]
            if res["type"] == "succeeded":
                u = res["message"].get("usage", {})
                tin += u.get("input_tokens", 0); tout += u.get("output_tokens", 0)
                try:
                    save(conn, iid, parse(res["message"]), dates.get(iid), model)
                    conn.execute("UPDATE lease_target SET api_status = 'done', updated = now() WHERE instrument_id = %s", (iid,))
                    ok += 1
                    continue
                except Exception as ex:
                    status = "error: %s" % str(ex)[:150]
            elif res["type"] in ("expired", "canceled"):
                status = "queued"          # never reached the model and was not billed: try again next submit
            else:
                status = "error: %s" % json.dumps(res.get("error"))[:150]
            conn.execute("UPDATE lease_target SET api_status = %s, updated = now() WHERE instrument_id = %s", (status, iid))
            bad += 1
        pi, po = PRICE_BATCH.get(model, (0, 0))
        conn.execute("UPDATE lease_api_batch SET collected = now(), input_tokens = %s, output_tokens = %s WHERE batch_id = %s",
                     (tin, tout, bid))
        print("%s: collected %d readings, %d not read; tokens in %d out %d; about $%.2f" % (
            bid, ok, bad, tin, tout, tin / 1e6 * pi + tout / 1e6 * po), flush=True)
    return pending


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fips")
    ap.add_argument("action", choices=["submit", "status", "collect"])
    ap.add_argument("--max-priority", type=int, default=3)
    ap.add_argument("--min-priority", type=int, default=1)
    ap.add_argument("--force-scope", action="store_true", help="ignore lease_batch_scope.txt (e.g. priority 4 = pre-1993 leases)")
    ap.add_argument("--limit", type=int, default=1000000)
    ap.add_argument("--chunk", type=int, default=2000)
    ap.add_argument("--model", default=os.environ.get("LEASE_API_MODEL", "claude-sonnet-5-5"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait", action="store_true")
    a = ap.parse_args()
    try:
        cap = int(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lease_batch_scope.txt")).read().split()[0])
    except Exception:
        cap = 2
    if a.action == "submit" and a.max_priority > cap and not a.force_scope:
        print("scope capped at priority %d (pipeline/lease_batch_scope.txt); priority 3 is read on demand" % cap)
        a.max_priority = cap
    with connect() as conn:
        conn.execute(DDL)
        if a.action == "submit":
            submit(a, conn)
        elif a.action == "status":
            for r in conn.execute("SELECT batch_id, model, requests, status, counts, created, collected FROM lease_api_batch "
                                  "WHERE county_fips = %s ORDER BY created", (a.fips,)).fetchall():
                print(*r)
            for r in conn.execute("SELECT split_part(coalesce(api_status, '-'), ' ', 1), count(*) FROM lease_target "
                                  "WHERE county_fips = %s GROUP BY 1 ORDER BY 2 DESC", (a.fips,)).fetchall():
                print(*r)
        else:
            while True:
                pending = collect(a, conn)
                if not (a.wait and pending):
                    break
                print("%s  %d batch(es) still running; checking again in 5 minutes" % (time.strftime("%H:%M"), pending), flush=True)
                time.sleep(300)


if __name__ == "__main__":
    main()
