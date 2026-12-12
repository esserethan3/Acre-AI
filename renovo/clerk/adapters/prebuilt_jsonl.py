"""Instrument records already built by a county-specific tool (clerk.tools.sterling_ocr), one JSON object per line
in the shape the other adapters emit. The adapter passes them through unchanged."""
import json

NAME = "prebuilt_jsonl"


def extract(path, ctx, emit):
    stats = dict(rows=0, unparsed=0, skipped=0, examples=[])
    for n, line in enumerate(open(path, encoding="utf8"), 1):
        line = line.strip()
        if not line:
            continue
        stats["rows"] += 1
        try:
            r = json.loads(line)
        except ValueError:
            stats["unparsed"] += 1
            continue
        if r.get("kind") != "instrument" or not r.get("inst_key"):
            stats["skipped"] += 1
            continue
        r.setdefault("source_page", n)
        emit(r)
    return stats
