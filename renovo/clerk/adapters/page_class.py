"""Typed / form / handwritten class for sampled pages of record volumes.

Input is the JSONL written by clerk/tools/page_sample.py (OCR statistics for a
few evenly spaced pages per volume). Tesseract reads typewriting with high
confidence and handwriting with almost none, so two numbers separate them:

    good   tokens of 3+ letters read at >= 85% confidence
    mconf  mean confidence over all tokens

    blank        under 15 tokens, or almost no ink
    typed        mconf >= 75 and (good >= 60 or good is 35%+ of tokens);
                 short typed pages (signature pages) pass on the share
    handwritten  mconf < 50 and good under 20% of tokens, or under 10 good
    form         the rest: printed forms filled in by hand, stamps, mixed pages
"""
import json, os

NAME = "page_class"


def classify(r):
    words, good, conf, ink = r.get("words", 0), r.get("good", 0), r.get("mconf", 0), r.get("ink", 0)
    share = good / words if words else 0
    if words < 15 or ink < 0.004:
        return "blank"
    if conf >= 75 and (good >= 60 or share >= 0.35):
        return "typed"
    if (conf < 50 and share < 0.2) or good < 10:
        return "handwritten"
    return "form"


def extract(path, ctx, emit):
    stats = dict(rows=0, errors=0)
    seen = set()
    for line in open(path, encoding="utf8"):
        r = json.loads(line)
        if "good" not in r:
            stats["errors"] += 1
            continue
        key = (r["rel_path"], r["page"])
        if key in seen:
            continue
        seen.add(key)
        # files without a volume in their name (indexes filed among the books) go by file name
        vol = r.get("volume") or os.path.splitext(os.path.basename(r["rel_path"]))[0]
        emit(dict(kind="page_sample", series=r["series"], volume=vol, rel_path=r["rel_path"],
                  pdf_page=r["page"], ink=r.get("ink"), words=r.get("words"), good_words=r.get("good"),
                  mean_conf=r.get("mconf"), page_class=classify(r)))
        stats["rows"] += 1
    return stats
