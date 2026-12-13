#!/usr/bin/env python3
"""TWDB lake evaporation and precipitation by one-degree quadrangle
→ data/water/evaporation.json.

What. TWDB publishes, through its Water Data for Texas application, gross
lake-surface evaporation, precipitation and net evaporation for each of
the 91 one-degree quadrangles that cover Texas, monthly from 1954 (gross
evaporation) and 1940 (precipitation) to the month the data run through
(December 2025 on the 2026-04-23 update). This builder reads the quad
list, the quad polygons and each quad's yearly series, and writes per
quad the polygon, the period of record, the mean annual gross
evaporation, precipitation and net evaporation over the complete years
both series share, and the most recent complete year's values.

What it is not. A quad mean is a one-degree average for lake surfaces,
not a measurement at a parcel or of a pond on it; it says what an open
water surface in that quad has tended to lose and receive. The site line
(evaporation.py) says so.

Source (read 2026-09-16; the application's own routes, no key):
  https://waterdatafortexas.org/lake-evaporation-rainfall/api/constants
  https://waterdatafortexas.org/lake-evaporation-rainfall/api/quad-list
  https://waterdatafortexas.org/lake-evaporation-rainfall/api/quad_polygons
  https://waterdatafortexas.org/lake-evaporation-rainfall/api/quads/{quad}/yearly

A build asks each route afresh, under the site's robots.txt and the network
rule (2026-12-13, the note at ROBOT_NAMES below); --no-download reads the
answers kept from the build before.

Usage:
  python3 platform/bulk/build_evaporation.py [--no-download] [--pause 0.3]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
import robotsrule  # noqa: E402

VERSION = "evaporation-1"
UA = "Mozilla/5.0 (ACRE AI; lake evaporation)"
# BOTH RULES, FROM 2026-12-13. The site's robots.txt is asked first, once a run (robotsrule.py), and an address it does
# not allow is not requested; its Crawl-delay, where it states one, is kept between requests. The fetch itself is the
# network rule's (netrule.py): a reset, a timeout, a rate limit or a server error is tried again three times at most, a
# 403 or 407 never. Until that day this builder asked no robots.txt, tried every failure four times, a refusal among
# them, and after a failure went on to the next quadrangle, so a store could be written with quadrangles missing and
# a server that refused was asked again at every quadrangle after. A failure now stops the build with nothing written.
ROBOT_NAMES = (UA, "Python-urllib")
_RULE: "robotsrule.Robots | None" = None
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "evaporation.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "twdb_evap")
API = "https://waterdatafortexas.org/lake-evaporation-rainfall/api"
SERIES = ("gross_evaporation", "precipitation", "net_evaporation")


def _robots_txt(origin: str) -> tuple[int, str]:
    """(status, text) of a host's robots.txt, asked once a run under the network rule; status 0 where none came."""
    try:
        body = netrule.get(origin + "/robots.txt", "a robots.txt", headers={"User-Agent": UA}, timeout=60)
        return 200, body.decode("utf-8", "replace")
    except Exception as e:                                # noqa: BLE001
        c = e.__cause__
        return (c.code if isinstance(c, urllib.error.HTTPError) else 0), ""


def _rule() -> "robotsrule.Robots":
    global _RULE
    if _RULE is None:
        _RULE = robotsrule.Robots(_robots_txt, ROBOT_NAMES)
    return _RULE


def _get(url: str, pause: float = 0.0):
    """One answer of the API under both rules, as parsed JSON; an address the rule bars, any failure, or an answer that
    is not whole JSON ends the run naming the address. The site's Crawl-delay is kept where it is longer than pause."""
    rb = _rule()
    if not rb.allows(url):
        raise SystemExit(f"{url}: not fetched: {rb.why_not(url)}")
    time.sleep(rb.wait(url, pause))
    try:
        body = netrule.get(url, url, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=120)
        return json.loads(body.decode("utf-8", "replace"))
    except Exception as e:                                # noqa: BLE001
        raise SystemExit(f"{url}: {e}") from e


def _cached(path: str, url: str, do_download: bool, pause: float = 0.0):
    """What the API answers at url. A download asks it afresh and keeps the answer in place of the one kept before:
    TWDB extends the series as months are added, so an answer kept from an earlier build is not this build's. With no
    download the answer kept is read, and None where none is."""
    if not do_download:
        if os.path.exists(path) and os.path.getsize(path) > 0:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        return None
    d = _get(url, pause)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(path + ".part", path)
    return d


def summarize(yearly: list[dict]) -> dict:
    """Mean annual values over the complete years all three series share,
    and the latest such year, from the /yearly rows (inches, annual sums)."""
    rows = []
    for r in yearly or []:
        yr = str(r.get("period") or "")[:4]
        vals = {k: r.get(k) for k in SERIES}
        if not yr.isdigit() or any(v is None for v in vals.values()):
            continue
        try:
            rows.append((int(yr), {k: float(v) for k, v in vals.items() if v is not None}))
        except (TypeError, ValueError):
            continue
    rows.sort()
    if not rows:
        return {}
    n = len(rows)
    out = {"years": n, "from": rows[0][0], "to": rows[-1][0],
           "mean": {k: round(sum(v[k] for _, v in rows) / n, 1) for k in SERIES},
           "latest": {"year": rows[-1][0], **{k: round(rows[-1][1][k], 1) for k in SERIES}}}
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True, pause: float = 0.3) -> dict:
    const = _cached(os.path.join(raw_dir, "constants.json"), API + "/constants", do_download) or {}
    quads = _cached(os.path.join(raw_dir, "quad-list.json"), API + "/quad-list", do_download) or []
    polys = _cached(os.path.join(raw_dir, "quad_polygons.json"), API + "/quad_polygons", do_download) or {}
    geom = {}
    for f in polys.get("features") or []:
        q = str((f.get("properties") or {}).get("TX_QUAD_ID") or "").strip()
        g = f.get("geometry") or {}
        if q and g.get("type") == "Polygon":
            rings = [[[round(x, 4), round(y, 4)] for x, y in ring] for ring in g.get("coordinates") or []]
            geom[q] = {"type": "Polygon", "coordinates": rings}
    recs = []
    for q in sorted(str(q) for q in quads):
        yearly = _cached(os.path.join(raw_dir, f"quad_{q}_yearly.json"), f"{API}/quads/{q}/yearly", do_download, pause)
        s = summarize(yearly or [])
        if q not in geom or not s:
            continue
        recs.append({"quad": q, "geometry": geom[q], **s})
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "api": API,
            "data_through": const.get("data_through_date"), "data_updated": const.get("data_update_on"),
            "quads_listed": len(quads), "quads_written": len(recs), "units": "inches per year; quad means over the complete years the three series share",
            "note": "a one-degree quadrangle average for lake surfaces, not a measurement at a parcel or of a pond on it"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "quads": recs}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--pause", type=float, default=0.3)
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, pause=a.pause)
    print(f"{m['quads_written']} of {m['quads_listed']} TWDB evaporation quads, data through {m['data_through']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
