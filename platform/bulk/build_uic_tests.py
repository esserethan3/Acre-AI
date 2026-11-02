#!/usr/bin/env python3
"""The pressure tests disposal and injection wells have filed with the Railroad Commission → data/water/uic_tests.json.

    python3 platform/bulk/build_uic_tests.py

WHAT THE SOURCES ARE. Two Railroad Commission tables on the Texas Open Data Portal, keyed by UIC number — the same
number the UIC well records carry (build_uic.py), so a test joins to a mapped well:

    qxfy-wcfs   RRC-UIC Bottom Hole Pressure Test Results — "all bottom-hole pressure (BHP) reports received by UIC":
                the date conducted, the pressure (psia), the depth, the gradient (psi/ft) and the formation tested
    h54t-xnbi   RRC-UIC Step Rate Test Results — "all step-rate test (SRT) reports received by UIC": the date, whether
                the Commission marked it satisfactory, the perforated interval, the formation, the instantaneous shut-in
                pressure, the formation fracture (parting) pressure and the fracture gradient

WHY. The Commission's 2025 Permian review sets a new disposal well's daily volume from the reservoir pressure at its
location and its surface pressure from the fracture gradients of the zones around it; these are the measurements its
neighbours have filed. The free-text comments on a step-rate test are not read.

WHAT A TEST IS NOT. A pressure measured at one well on one date: not the pressure under any other place, and not a
permit condition. Source: Railroad Commission of Texas, https://data.texas.gov (no login).
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402  (platform/bulk: round 6's network rule and completeness checks)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "uic_tests.json")
HOST = "https://data.texas.gov"
BHP, SRT = "qxfy-wcfs", "h54t-xnbi"
UA = "ACRE AI (reading the Railroad Commission's open data)"


def soda(dataset: str, params: dict, tries: int = 5) -> list:
    url = f"{HOST}/resource/{dataset}.json?" + urllib.parse.urlencode(params)

    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read().decode("utf-8"))
    try:                                                     # a refusal is never retried (round 6's network rule)
        return netrule.retry(once, f"the portal ({dataset})", tries=min(tries, netrule.RETRIES + 1))
    except netrule.Refused:
        raise
    except RuntimeError as e:
        raise SystemExit(f"the portal did not answer {url[:200]}: {e}") from e


def view_meta(dataset: str) -> dict:
    req = urllib.request.Request(f"{HOST}/api/views/{dataset}.json", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        v = json.loads(r.read().decode("utf-8"))
    ts = v.get("rowsUpdatedAt")
    return {"name": v.get("name"), "rows_updated": _dt.datetime.fromtimestamp(ts, _dt.timezone.utc).date().isoformat() if ts else None}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def build(out_path: str = OUT) -> dict:
    sha = hashlib.sha256()
    bhp = soda(BHP, {"$limit": 50000, "$order": "report_id"})
    srt = soda(SRT, {"$select": "report_id,uic_no,test_date,satisfactory_test,top_perf_ft,bottom_perf_ft,formation_tested,"
                                "isip_psig,formation_frac_press_psig,fracture_gradient_psi_ft", "$limit": 50000, "$order": "report_id"})
    if len(bhp) >= 50000 or len(srt) >= 50000:
        raise SystemExit("a table reached one page; page it. Nothing is written")
    netrule.counted(len(bhp), netrule.portal_count(soda, BHP, {}), BHP)          # the portal sends no length (round 6, step 54)
    netrule.counted(len(srt), netrule.portal_count(soda, SRT, {}), SRT)
    for rows in (bhp, srt):
        sha.update(json.dumps(rows, sort_keys=True).encode("utf-8"))
    wells: dict = {}
    for r in bhp:
        u = str(r.get("uic_no") or "").strip()
        if not u:
            continue
        wells.setdefault(u, {"bhp": [], "srt": []})["bhp"].append(
            [str(r.get("report_conducted_date") or "")[:10] or None, _num(r.get("bhp_psia")), _num(r.get("test_depth_ft")),
             _num(r.get("gradient_psi_ft")), (r.get("tested_formation") or "").strip() or None])
    for r in srt:
        u = str(r.get("uic_no") or "").strip()
        if not u:
            continue
        sat = r.get("satisfactory_test")
        wells.setdefault(u, {"bhp": [], "srt": []})["srt"].append(
            [str(r.get("test_date") or "")[:10] or None, None if sat is None else int(float(sat)),
             _num(r.get("top_perf_ft")), _num(r.get("bottom_perf_ft")), (r.get("formation_tested") or "").strip() or None,
             _num(r.get("isip_psig")), _num(r.get("formation_frac_press_psig")), _num(r.get("fracture_gradient_psi_ft"))])
    for w in wells.values():
        w["bhp"].sort(key=lambda t: t[0] or "")
        w["srt"].sort(key=lambda t: t[0] or "")
    meta = {
        "version": "uic-tests-1",
        "source": "Railroad Commission of Texas on the Texas Open Data Portal: RRC-UIC Bottom Hole Pressure Test Results and RRC-UIC Step Rate Test Results",
        "datasets": {BHP: view_meta(BHP), SRT: view_meta(SRT)},
        "retrieved": _dt.date.today().isoformat(),
        "pull_sha256": sha.hexdigest(),
        "bhp_reports": len(bhp),
        "srt_reports": len(srt),
        "wells": len(wells),
        "layout": ("wells: {uic no: {bhp: [[date conducted, psia, test depth ft, gradient psi/ft, formation]], srt: [[test date, "
                   "satisfactory (1 | 0 | null), top perf ft, bottom perf ft, formation, ISIP psig, formation fracture pressure "
                   "psig, fracture gradient psi/ft]]}}, oldest first"),
        "not_read": "the step-rate tests' free-text comments",
        "is_not": "a pressure measured at one well on one date: not the pressure under any other place, and not a permit condition",
    }
    store = {"meta": meta, "wells": dict(sorted(wells.items()))}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=0, separators=(",", ":"), ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    print(f"{len(bhp):,} bottom-hole pressure and {len(srt):,} step-rate reports for {len(wells):,} UIC numbers "
          f"→ {os.path.relpath(out_path, ROOT)} ({os.path.getsize(out_path) / 1e3:.0f} kB)")
    return store


if __name__ == "__main__":
    sys.exit(0 if build() else 1)
