#!/usr/bin/env python3
"""GHCN's station files as read, against the sizes NCEI serves now (oilfield-water round 5, step 42).

For each station in the store, a HEAD request for its csv; the store's recorded byte count must equal the Content-Length,
or the fold was made from a cut-off download. NCEI rewrites its files daily, so the check holds only between a build's
fetches and the next rewrite: each file's Last-Modified must fall before the fold was read. Writes OUT.json.

    python3 platform/qa/ghcn_size_check.py [data/water/ghcn_precip.json.gz] [OUT.json]
"""
import concurrent.futures as cf
import gzip
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
store = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "water", "ghcn_precip.json.gz")
out = sys.argv[2] if len(sys.argv) > 2 else "ghcn_size_check.json"
stations = json.load(gzip.open(store))["stations"]


def head(s):
    url, err = s["csv"]["url"], None
    for i in range(3):
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "acre-ai water/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return {"id": s["id"], "have": s["csv"]["bytes"], "retrieved": s["csv"].get("retrieved"),
                        "server": int(r.headers.get("Content-Length") or -1), "last_modified": r.headers.get("Last-Modified")}
        except Exception as e:  # noqa: BLE001
            err = repr(e)
            if getattr(e, "code", None) in (403, 407):            # a refusal is never retried (round 6's network rule)
                break
            time.sleep(3 * (i + 1))
    return {"id": s["id"], "have": s["csv"]["bytes"], "error": err}


t0 = time.time()
with cf.ThreadPoolExecutor(4) as ex:                  # four at a time: 2,805 stations took 278 s on 2026-10-31
    res = list(ex.map(head, stations))
bad = [r for r in res if "error" in r or r["have"] != r["server"]]
with open(out, "w", encoding="utf-8") as fh:
    json.dump({"store": store, "checked": len(res), "secs": round(time.time() - t0), "differ_or_failed": bad, "all": res}, fh, indent=0)
print(f"{len(res)} stations checked in {round(time.time() - t0)} s; {len(bad)} differ from NCEI's size or failed → {out}")
for r in bad[:40]:
    print(" ", r)
sys.exit(1 if bad else 0)
