"""The records' document-to-account links: which appraisal accounts the county's read instruments are tied to.

data/records/<county>/links/tracts.jsonl.gz ties each read document to the accounts whose land its legal
description names. An account with no tie is one the records' indexes never reach: its instruments, if any, are
not in the research. Only counts are returned; the link's text is not.
"""
from __future__ import annotations

import gzip
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def account_links(county: str, apns: list[str]) -> dict:
    path = os.path.join(ROOT, "data", "records", str(county).lower(), "links", "tracts.jsonl.gz")
    counts = {a: 0 for a in apns}
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                o = json.loads(line)
                a = o.get("apn")
                if a in counts:
                    counts[a] += 1
    except OSError:
        return {"available": False, "links": {}}
    return {"available": True, "links": counts}
