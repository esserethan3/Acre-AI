#!/usr/bin/env python3
"""
lgs_verify — how well the machine reading matches a reference reading of the same page, kept apart by
who made the reference.
    python3 platform/etl/lgs_verify.py --county Martin
Reads data/records/<county>/verification/reference_pages.jsonl (one page each: the reference lines for a
stated scope of the page, the kind of page, who read it and how: "model" for a model's reading of the
image, "human" for a person's) and human_reviews.jsonl (verdicts people gave on extracted values in the
portal), and writes accuracy.json:
    word recall   share of the reference's words found, in order, in the machine text of the page
    WER, CER      word and character error rate of the machine text over the stretch that matches the
                  reference (edit distance over the reference length)
    fields        the values the reference expects (a date, a volume and page) found among the values
                  extracted from the instrument holding the page
by page kind, and separately for each kind of reference. A comparison with a model's reading measures the
reader against another machine, not against the page: it is reported as such, never as verification.
"""
from __future__ import annotations
import argparse, collections, difflib, gzip, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9$&/]+", t.lower())


def edit(a: list | str, b: list | str) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def score(ref_lines: list[str], page_text: str) -> dict:
    ref, got = words(" ".join(ref_lines)), words(page_text)
    if not ref:
        return {}
    sm = difflib.SequenceMatcher(None, ref, got, autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size]
    matched = sum(b.size for b in blocks)
    if blocks:                                                     # the stretch of the machine text the reference covers
        lo, hi = blocks[0].b, blocks[-1].b + blocks[-1].size
        span = got[max(0, lo - blocks[0].a):min(len(got), hi + (len(ref) - blocks[-1].a - blocks[-1].size))]
    else:
        span = []
    return {"reference_words": len(ref), "word_recall": round(matched / len(ref), 3),
            "wer": round(edit(ref, span) / len(ref), 3), "cer": round(edit(" ".join(ref), " ".join(span)) / max(1, len(" ".join(ref))), 3)}


def page_record(county: str, page_id: str) -> tuple[dict | None, str | None]:
    sid = page_id.split("#")[0]
    base = os.path.join(ROOT, "data", "records", county.lower())
    for root, _, files in os.walk(os.path.join(base, "pages")):
        if sid + ".jsonl.gz" in files:
            with gzip.open(os.path.join(root, sid + ".jsonl.gz"), "rt") as fh:
                for line in fh:
                    r = json.loads(line)
                    if r["page_id"] == page_id:
                        return r, os.path.relpath(root, os.path.join(base, "pages"))
    return None, None


def doc_fields(county: str, page_id: str, series_dir: str | None) -> list[dict]:
    if not series_dir:
        return []
    p = os.path.join(ROOT, "data", "records", county.lower(), "docs", series_dir, page_id.split("#")[0] + ".jsonl.gz")
    if not os.path.exists(p):
        return []
    out = []                                                       # every instrument on the page: one may end and another begin there
    with gzip.open(p, "rt") as fh:
        for line in fh:
            d = json.loads(line)
            if page_id in (d.get("pages") or []):
                out += d.get("fields") or []
    return out


def run(county: str) -> dict:
    vdir = os.path.join(ROOT, "data", "records", county.lower(), "verification")
    refs = [json.loads(l) for l in open(os.path.join(vdir, "reference_pages.jsonl"))] if os.path.exists(os.path.join(vdir, "reference_pages.jsonl")) else []
    pages = []
    for ref in refs:
        rec, sdir = page_record(county, ref["page_id"])
        if rec is None:
            pages.append({"page_id": ref["page_id"], "page_kind": ref["page_kind"], "review_kind": ref.get("review_kind"), "status": "not read yet"}); continue
        text = rec.get("text") or "\n".join(l[5] for l in rec.get("lines") or [])
        s = score(ref["reference_lines"], text)
        fields = doc_fields(county, ref["page_id"], sdir)
        found = []
        for e in ref.get("expect_fields") or []:
            ok = any(f["key"] == e["key"] and all(str(f.get(k) or "") == str(v) for k, v in e.items() if k != "key") for f in fields)
            found.append({**e, "found": ok})
        pages.append({"page_id": ref["page_id"], "page_kind": ref["page_kind"], "review_kind": ref.get("review_kind"), "read_by": ref.get("read_by"),
                      "machine_status": rec["status"], "machine_conf": rec.get("mean_conf"), **s, "fields": found})
    by = collections.defaultdict(list)
    for p in pages:
        if "word_recall" in p:
            by[(p["review_kind"], p["machine_status"])].append(p)
    summary = {f"{k[0]} reference, pages the machine called {k[1]}": {
        "pages": len(v), "word_recall": round(sum(p["word_recall"] for p in v) / len(v), 3),
        "wer": round(sum(p["wer"] for p in v) / len(v), 3), "cer": round(sum(p["cer"] for p in v) / len(v), 3),
        "fields_found": f"{sum(f['found'] for p in v for f in p['fields'])} of {sum(len(p['fields']) for p in v)}"} for k, v in sorted(by.items())}
    hr_p = os.path.join(vdir, "human_reviews.jsonl")
    human = [json.loads(l) for l in open(hr_p)] if os.path.exists(hr_p) else []
    verdicts = collections.Counter(h.get("verdict") for h in human)
    out = {"built": time.strftime("%Y-%m-%d %H:%M"), "pages": pages, "summary": summary,
           "human_reviews": {"count": len(human), "verdicts": dict(verdicts)},
           "basis": ("Model references measure the local reader against another machine's reading of the same image; they show where the reader "
                     "fails (cursive, tables, margins), not verified accuracy. Human references and human reviews are reported apart and are the "
                     "only verification; none of the extracted values is called verified without one.")}
    json.dump(out, open(os.path.join(vdir, "accuracy.json"), "w"), indent=1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--county", required=True)
    ap.add_argument("--reviews", help="a reviews.jsonl exported from the portal (/api/archive/<county>/reviews.jsonl): kept as human_reviews.jsonl")
    a = ap.parse_args()
    if a.reviews:
        vdir = os.path.join(ROOT, "data", "records", a.county.lower(), "verification"); os.makedirs(vdir, exist_ok=True)
        rows = [json.loads(l) for l in open(a.reviews) if l.strip()]
        with open(os.path.join(vdir, "human_reviews.jsonl"), "w") as fh:
            for x in rows:
                fh.write(json.dumps({**x, "review_kind": "human"}) + "\n")
    r = run(a.county)
    print(json.dumps(r["summary"], indent=1)); print(json.dumps(r["human_reviews"]))
    for p in r["pages"]:
        print(p["page_id"], p.get("machine_status"), p.get("word_recall"), p.get("wer"), p.get("cer"), [f["found"] for f in p.get("fields", [])])


if __name__ == "__main__":
    main()
