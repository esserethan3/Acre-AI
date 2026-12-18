"""How long the integration's routes take, against a running portal: the first answer and the later ones.

    ACRE_DEMO_PASSWORD=... python3 platform/integration/timing.py http://127.0.0.1:8311 [--runs 5] [--json OUT]

Signs in as the demo admin (or INTEG_EMAIL), asks each route once cold and then --runs more times, and prints the
first answer's time, the median and the slowest of the rest. Read-only: it saves nothing and changes nothing. A
measurement on one machine with the data held here, not a statement about any other deployment.
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request

UID = "tx:48317:a346:bB:s70"
ACCOUNT_UID = "tx:48317:cad:00600-00069-00100-000000"
ROUTES = (
    ("coverage, statewide", "/coverage/statewide"),
    ("coverage, one county", "/coverage?county=Martin"),
    ("property: the pilot tract", f"/property/{UID}?min_acres=630&demand=1&unit=mgd&days=90&yield_gpm=250"),
    ("property: an account without a dossier", f"/property/{ACCOUNT_UID}?min_acres=645"),
    ("oilfield water lens", f"/property/{UID}/oilfield-lens"),
    ("report (HTML)", f"/property/{UID}/report.html?min_acres=630"),
    ("project search in a sentence", "/projects/search?" + urllib.parse.urlencode(
        {"q": "600 to 700 acres in Martin County for a 1 MGD project"})),
    ("water evidence search", "/water/search?county=Martin&aquifer=Edwards"),
    ("the 25-tract pilot", "/pilot?county=Martin"),
    ("review queue", "/reviews"),
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="How long the integration's routes take, against a running portal.")
    ap.add_argument("base")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    pw = os.environ.get("ACRE_DEMO_PASSWORD")
    if not pw:
        print("set ACRE_DEMO_PASSWORD to the portal's demo password", file=sys.stderr)
        return 2
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    body = json.dumps({"email": os.environ.get("INTEG_EMAIL", "demo@acreai.com"), "password": pw}).encode()
    req = urllib.request.Request(a.base.rstrip("/") + "/api/login", data=body,
                                 headers={"Content-Type": "application/json"})
    op.open(req, timeout=30).read()
    rows = []
    for name, path in ROUTES:
        url = a.base.rstrip("/") + "/api/v1/integration" + path
        times, status = [], None
        for _ in range(1 + max(0, a.runs)):
            t0 = time.perf_counter()
            with op.open(url, timeout=300) as r:
                r.read()
                status = r.status
            times.append(time.perf_counter() - t0)
        rest = times[1:] or times
        rows.append({"route": name, "status": status, "first_s": round(times[0], 3),
                     "median_s": round(statistics.median(rest), 3), "slowest_s": round(max(rest), 3)})
    w = max(len(r["route"]) for r in rows)
    print(f"{'route':{w}}  status   first  median  slowest  (seconds; {a.runs} runs after the first)")
    for r in rows:
        print(f"{r['route']:{w}}  {r['status']:>6}  {r['first_s']:6.3f}  {r['median_s']:6.3f}  {r['slowest_s']:7.3f}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"base": "local portal", "runs": a.runs, "rows": rows}, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
