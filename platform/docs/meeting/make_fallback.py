#!/usr/bin/env python3
"""Regenerate the meeting's fallback pack from the running portal: one acquisition memo per demonstration
property (PDF and markdown twin), the comparison memo, the demonstration search's Tier 1 as CSV and the
three properties as GeoJSON — every file dated, nothing edited by hand.

    python3 platform/portal/app.py &            # the portal must be running on 127.0.0.1:8300
    python3 platform/docs/meeting/make_fallback.py [--out platform/docs/meeting/fallback/<commit>]

Each pack goes to its own folder named for the commit it was generated from, and its README names the commit, the
index's data version and the date, so a pack in the room is never confused with an older one (the pack the
first release shipped is kept as fallback/baseline_38ba7a0/). The memos are written workspace-only: the pack
downloads them through the signed-in session, and no share link it makes opens for anyone else.

Credentials are read from cad_local/.portal_bootstrap.json (or ACRE_DEMO_EMAIL / ACRE_DEMO_PASSWORD)."""
import argparse, datetime, json, os, subprocess, sys, time, urllib.request, urllib.error, http.cookiejar

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
B = os.environ.get("ACRE_PORTAL_URL", "http://127.0.0.1:8300")
TARGET = dict(use="residential", load_mw=10, water_afy=800, acres_min=100, acres_max=600)
PROPS = [("Comal", "740306006801"), ("Comal", "740206013027"), ("Kendall", "1-0576-0003-0020")]
QUERY = "100 to 600 acres in Comal County for a master-planned residential community, outside city limits, water CCN, minimal floodplain"


def main() -> int:
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or "unknown"
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    try:
        meta = json.load(open(os.path.join(ROOT, "cad_local", "index", ".meta.json")))
        data_version = f"index built {max(str((c or {}).get('indexed') or '') for c in (meta.get('counties') or {}).values())[:10] or '?'} ({sum((c or {}).get('rows', 0) for c in (meta.get('counties') or {}).values()):,} parcels, {len(meta.get('counties') or {})} counties)"
    except (OSError, ValueError):
        data_version = "index meta not readable"
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=os.path.join(ROOT, "platform", "docs", "meeting", "fallback", sha + ("-dirty" if dirty else ""))); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    boot_path = os.path.join(ROOT, "cad_local", ".portal_bootstrap.json")
    boot = json.load(open(boot_path)) if os.path.exists(boot_path) else {}
    email = os.environ.get("ACRE_DEMO_EMAIL") or boot.get("admin"); pw = os.environ.get("ACRE_DEMO_PASSWORD") or boot.get("password")
    if not (email and pw):
        print("no credentials: set ACRE_DEMO_EMAIL and ACRE_DEMO_PASSWORD or keep cad_local/.portal_bootstrap.json", file=sys.stderr); return 2
    jar = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def call(method, path, body=None, timeout=600):
        req = urllib.request.Request(B + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers={"Content-Type": "application/json"} if body is not None else {})
        with op.open(req, timeout=timeout) as r:
            return r.read(), r.headers.get("Content-Type", "")

    call("POST", "/api/login", {"email": email, "password": pw})
    day = datetime.date.today().isoformat(); lines = []
    for co, apn in PROPS:
        t = time.time(); raw, _ = call("POST", "/api/reports", dict(TARGET, county=co, apn=apn, access="workspace")); j = json.loads(raw)
        pdf, ct = call("GET", j["url"] + ".pdf"); md, _ = call("GET", j["url"] + ".md")
        fn = os.path.join(a.out, f"{day}_memo_{co}_{apn}")
        open(fn + ".pdf", "wb").write(pdf); open(fn + ".md", "wb").write(md)
        lines.append(f"- {co} {apn}: {j['title']} (memo {j['url']}, {time.time() - t:.1f} s, PDF {'ok' if ct.startswith('application/pdf') else ct})"); print(lines[-1])
    raw, _ = call("POST", "/api/reports/compare", dict(TARGET, access="workspace", sites=[{"county": c, "apn": p} for c, p in PROPS])); j = json.loads(raw)
    pdf, _ = call("GET", j["url"] + ".pdf"); md, _ = call("GET", j["url"] + ".md")
    open(os.path.join(a.out, f"{day}_comparison_memo.pdf"), "wb").write(pdf); open(os.path.join(a.out, f"{day}_comparison_memo.md"), "wb").write(md)
    lines.append(f"- comparison memo: {j.get('sites')} sites, {j.get('likely_go')} likely go ({j['url']})"); print(lines[-1])
    csv, _ = call("POST", "/api/export", {"format": "csv", "text": QUERY}); open(os.path.join(a.out, f"{day}_search_comal_residential_tier1.csv"), "wb").write(csv)
    gj, _ = call("POST", "/api/export", {"format": "geojson", "rows": [{"county": c, "apn": p} for c, p in PROPS]}); open(os.path.join(a.out, f"{day}_three_properties.geojson"), "wb").write(gj)
    # this script takes no screenshots: the pack names a screenshots folder only when one is actually in it
    shots = (", and screenshots of the rehearsed workflow under `screenshots/`" if os.path.isdir(os.path.join(a.out, "screenshots"))
             else "; this pack holds no screenshots (the first release's are in `fallback/baseline_38ba7a0/screenshots/`)")
    with open(os.path.join(a.out, "README.md"), "w", encoding="utf-8") as fh:
        fh.write(f"# Fallback pack — commit {sha}{' (uncommitted changes present)' if dirty else ''}, {data_version}, generated {day}\n\nIf the portal cannot be opened in the room, these dated files carry the same content: one acquisition memo per demonstration property (PDF and markdown twin, scored for master-planned residential, 10 MW, 800 acre-ft/yr, 100–600 acres), the three-site comparison memo, the CSV export of the demonstration search's Tier 1, a GeoJSON of the three properties{shots}. Nothing here is edited by hand; regenerate with `python3 platform/docs/meeting/make_fallback.py` while the portal runs.\n\n" + "\n".join(lines) + "\n")
    print("written to", a.out); return 0


if __name__ == "__main__":
    sys.exit(main())
