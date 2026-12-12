"""Read queued leases with the Claude API (rules engine could not settle them) and write lease_terms.

    set ANTHROPIC_API_KEY=...            (PowerShell: $env:ANTHROPIC_API_KEY = "...")
    python -m pipeline.lease_api 48317 [--limit 200] [--model claude-sonnet-5-5] [--dry-run]

Model defaults to LEASE_API_MODEL or claude-sonnet-5-5. Sends the OCR text (first 60,000 characters) and
asks for the deciding terms as JSON with a short quote for each clause it finds. --dry-run prints the
token estimate and cost basis without calling the API. Results overwrite rules readings only.
"""
import argparse, datetime, json, os, sys, time, urllib.request

from .dbconn import connect
from .lease_rules import term_end

PROMPT = """You are abstracting a Texas oil and gas lease (or memorandum, amendment or ratification) from noisy OCR text.
Return ONLY a JSON object with these keys (use null when the document does not say; do not guess):
doc_kind ("lease"|"memorandum"|"amendment"|"ratification"|"other"), lease_date (YYYY-MM-DD), lessee,
primary_term_years (number), extension_option_years (number), royalty (e.g. "1/4", "3/16", "25%"),
shut_in_clause (bool), cessation_days (number of days allowed after production stops before the lease ends),
pugh_clause (bool: true if at the end of the primary term or a continuous development program the lease terminates as to
lands outside producing/pooled units, proration units or well tracts, or a pooled unit holds only lands within it),
pugh_terms (short quote), depth_clause (bool: true if rights below/above a depth or formation are released or excluded),
depth_terms (short quote), retained_acreage (bool), continuous_development (bool), pooling_allowed (bool),
is_top_lease (bool), granted_depths (text or null), notes (one sentence on anything unusual).
OCR text:
"""


# --- cost controls (Oct 2026): send the clauses that decide the terms, not the whole lease, and skip up-front thinking.
#     LEASE_API_EXCERPT=0 sends full text; LEASE_API_EFFORT=low|medium|high; LEASE_API_THINKING=off|on.
import re as _re
_KEY = _re.compile(r"\b(term|years?|royalt\w*|one[- ]eighth|1/8|3/16|1/4|1/5|3/8|shut[- ]?in|cessation|cease[sd]?|"
                   r"pugh|release\w*|depth|below|above|stratigraph\w*|formation|feet|pool\w*|unit\w*|retain\w*|"
                   r"continuous|drilling operations|reworking|top lease|option|extend\w*|extension|habendum|"
                   r"lessee|lessor|dated|day of|paid[- ]?up|delay rental)\b", _re.I)


_STRONG = [  # (weight, pattern): the clauses that decide availability and the terms read from every lease
    (10, _re.compile(r"pugh|proration unit|production unit|pooled unit|lands? (?:not|outside)|not (?:included|within)|"
                     r"shall (?:automatically )?terminate as to|release.{0,40}(?:acre|land|depth)|"
                     r"(?:depth|feet|stratigraph\w*|formation)s?\s+below|below the (?:deepest|base|stratigraph)|"
                     r"deepest (?:producing|depth|formation)|retain\w*", _re.I)),
    (6, _re.compile(r"primary term|for a term of|years? from|habendum|as long thereafter|option to extend|extension|top lease", _re.I)),
    (5, _re.compile(r"royalt\w*|\b\d{1,2}/\d{1,2}(?:ths?)?\b|\d+(?:\.\d+)?\s*%|percent|eighths?|sixteenths?|fifths?|fourths?|sixths?|"
                    r"thirty[- ]?seconds?|market value|net proceeds|cost[- ]free|post[- ]production", _re.I)),
    (4, _re.compile(r"shut[- ]?in|cessation|cease[sd]?|continuous (?:development|operations|drilling)|reworking|ninety|sixty|120", _re.I)),
    (3, _re.compile(r"pool\w*|unitiz\w*|consolidat\w*|without (?:the )?(?:prior )?(?:written )?consent", _re.I)),
    # typed riders / exhibits that override the printed form
    (12, _re.compile(r"notwithstanding|anything (?:herein )?to the contrary|shall not (?:have the right to )?(?:pool|unitize|combine)|"
                     r"(?:no|not) (?:right|authority|power) to pool|in the event of (?:a )?conflict|addendum|exhibit\s+[\"']?a\b|rider", _re.I)),
    (2, _re.compile(r"\bdated\b|effective date|made and entered|day of\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*|"
                    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?:19|20)\d\d", _re.I)),
]


def excerpt(text, limit=16000):
    """Opening of the lease (date, parties, lessee) plus the blocks of lines that decide the terms, returned in
    document order. Each clause family gets a guaranteed share first (so royalty and pooling riders are never
    crowded out by a long Pugh exhibit), then the rest of the budget goes to the highest-scoring blocks."""
    text = text or ""
    if len(text) <= limit:
        return text
    lines = [l for l in text.replace("\f", "\n").split("\n") if l.strip()]
    blocks = [" ".join(lines[i:i + 3]) for i in range(0, len(lines), 3)]
    hits = [[len(rx.findall(b)) for _, rx in _STRONG] for b in blocks]
    keep, used = set(), [0]

    def take(j):
        if 0 <= j < len(blocks) and j not in keep and used[0] + len(blocks[j]) <= limit:
            keep.add(j); used[0] += len(blocks[j]) + 1
            return True
        return False

    for i in range(min(3, len(blocks))):            # heading: date, lessor, lessee
        take(i)
    quota = {0: 5, 1: 3, 2: 4, 3: 3, 4: 4, 5: 8, 6: 3}  # top blocks per clause family, each with the block after it
    for i in sorted((i for i in range(len(blocks)) if hits[i][5]), key=lambda i: -hits[i][5])[:quota[5]]:
        take(i); take(i + 1); take(i + 2)           # riders run long: keep two blocks after the override
    take(len(blocks) - 1); take(len(blocks) - 2)   # signature / acknowledgment (execution date)
    for k, q in quota.items():
        for i in sorted((i for i in range(len(blocks)) if hits[i][k]), key=lambda i: -hits[i][k])[:q]:
            take(i); take(i + 1)
    score = sorted(((sum(wt * h for (wt, _), h in zip(_STRONG, hits[i])), i) for i in range(len(blocks))), reverse=True)
    for w, i in score:
        if not w:
            break
        take(i)
        if w >= 10:
            take(i + 1)
    return "\n".join(blocks[i] for i in sorted(keep))


def request_params(model, text):
    # Defaults = the settings proven on the 100 hand-read leases (full text, normal thinking): the excerpt and
    # low-effort/no-thinking modes lost Pugh/depth accuracy on long negotiated leases (29 Oct test). Opt in by env.
    use_ex = os.environ.get("LEASE_API_EXCERPT", "0") != "0"
    body = {"model": model, "max_tokens": 4000,
            "messages": [{"role": "user", "content": PROMPT + (excerpt(text) if use_ex else text[:60000])}]}
    if model.startswith("claude-sonnet-5-5") or model.startswith("claude-opus-5-5"):
        if os.environ.get("LEASE_API_THINKING", "on") == "off":
            body["thinking"] = {"type": "between_tools"}
        if os.environ.get("LEASE_API_EFFORT"):
            body["output_config"] = {"effort": os.environ["LEASE_API_EFFORT"]}
    return body


def call(model, key, text):
    body = json.dumps(request_params(model, text)).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, method="POST",
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                j = json.load(r)
            out = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
            s, e = out.find("{"), out.rfind("}")
            if s < 0 or e <= s:
                if attempt < 2:          # no JSON in the answer: ask again once or twice before giving up
                    continue
                raise ValueError("no JSON (stop_reason=%s, blocks=%s): %r" % (
                    j.get("stop_reason"), [b.get("type") for b in j.get("content", [])], out[:300]))
            return json.loads(out[s:e + 1]), j.get("usage", {})
        except urllib.error.HTTPError as ex:
            if ex.code in (429, 500, 502, 503, 529):
                time.sleep(10 * (attempt + 1)); continue
            raise
    raise RuntimeError("API kept failing")


def _user_env_key():
    """Windows: read a key saved with setx from the user environment, so jobs started before setx still see it."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, "ANTHROPIC_API_KEY")[0]
    except Exception:
        return None


def save(conn, iid, r, idate, model):
    """Write one API reading into lease_terms (overwrites rules readings and earlier API readings only)."""
    ld = r.get("lease_date") or (idate.isoformat() if idate else None)
    try:
        ldd = datetime.date.fromisoformat(ld) if ld else None
    except ValueError:
        ldd, ld = None, None
    te = term_end(ldd, r.get("primary_term_years"))
    tem = term_end(ldd, (r.get("primary_term_years") or 0) + (r.get("extension_option_years") or 0)) if te else None
    conn.execute("""
        UPDATE lease_terms SET doc_kind = %s, lease_date = %s, lessee = coalesce(%s, lessee), primary_term_years = %s,
            extension_option_years = %s, royalty = %s, shut_in_clause = %s, cessation_days = %s, pugh_clause = %s, pugh_terms = %s,
            depth_clause = %s, depth_terms = %s, retained_acreage = %s, continuous_development = %s, pooling_allowed = %s,
            is_top_lease = %s, granted_depths = %s, notes = %s, confidence = 'api', term_end = %s, term_end_max = %s, source = %s
        WHERE instrument_id = %s AND (source LIKE 'rules%%' OR source LIKE 'claude-api%%')""",
        (r.get("doc_kind"), ld, r.get("lessee"), r.get("primary_term_years"), r.get("extension_option_years"), r.get("royalty"),
         r.get("shut_in_clause"), r.get("cessation_days"), r.get("pugh_clause"), (r.get("pugh_terms") or "")[:1000] or None,
         r.get("depth_clause"), (r.get("depth_terms") or "")[:1000] or None, r.get("retained_acreage"), r.get("continuous_development"),
         r.get("pooling_allowed"), bool(r.get("is_top_lease")), r.get("granted_depths"), (r.get("notes") or "")[:1000] or None,
         te, tem or te, "claude-api " + model, iid))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fips")
    ap.add_argument("--limit", type=int, default=100000)
    ap.add_argument("--model", default=os.environ.get("LEASE_API_MODEL", "claude-sonnet-5-5"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-priority", type=int, default=None,
                    help="1 = newest leases per tract only, 3 = whole queue (default: lease_api_scope.txt, else 1)")
    a = ap.parse_args()
    if a.max_priority is None:
        try:
            a.max_priority = int(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lease_api_scope.txt")).read().split()[0])
        except Exception:
            a.max_priority = 1
    key = os.environ.get("ANTHROPIC_API_KEY") or _user_env_key()
    print("scope: priority <= %d" % a.max_priority)
    with connect() as conn:
        rows = conn.execute("""SELECT t.instrument_id, o.text, i.instrument_date FROM lease_target t
                               JOIN lease_ocr_text o ON o.instrument_id = t.instrument_id JOIN instrument i ON i.id = t.instrument_id
                               WHERE t.county_fips = %s AND t.api_status = 'queued' AND t.priority <= %s ORDER BY t.priority, t.recorded_date DESC LIMIT %s""",
                            (a.fips, a.max_priority, a.limit)).fetchall()
        chars = sum(min(len(r[1]), 60000) for r in rows)
        print("%d leases queued; about %.1fM input tokens" % (len(rows), chars / 4 / 1e6))
        if a.dry_run:
            return
        if not key:
            sys.exit("Set ANTHROPIC_API_KEY first.")
        done = 0
        for iid, text, idate in rows:
            try:
                r, usage = call(a.model, key, text)
            except Exception as ex:
                conn.execute("UPDATE lease_target SET api_status = %s WHERE instrument_id = %s", ("error: %s" % str(ex)[:150], iid))
                continue
            save(conn, iid, r, idate, a.model)
            conn.execute("UPDATE lease_target SET api_status = 'done', updated = now() WHERE instrument_id = %s", (iid,))
            done += 1
            if done % 25 == 0:
                print("%d done" % done, flush=True)
        print("API read %d leases" % done)


if __name__ == "__main__":
    main()
