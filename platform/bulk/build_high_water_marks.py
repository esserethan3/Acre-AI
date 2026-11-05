#!/usr/bin/env python3
"""
build_high_water_marks — every high-water mark USGS has surveyed in Texas after a flood or storm, from the Short-Term
Network (STN) data services USGS's Flood Event Viewer reads:

    python3 platform/bulk/build_high_water_marks.py [--raw DIR]

    data/water/high_water_marks.json   {"meta": …, "events": {id: {"name", "start", "end"}}, "columns": […], "marks": [[…], …]}

WHAT A ROW IS. One high-water mark: a point where a USGS crew found the flood's highest water (a debris line, a seed or
mud line, a stain) and surveyed it, with its flood event, its position as filed (NAD83), the water's elevation in feet
on the vertical datum filed (NAVD88 nearly always), the height of the water above the ground there where the crew
measured it, the crew's quality class and uncertainty, the mark's type, its environment (riverine or coastal), whether
it is a still-water mark, the waterbody and the county.

HOW THE TEXAS MARKS ARE FOUND. STN has no state query that answers without a key, so every event's marks are read
(events/{id}/hwms/, which names each mark's state and county) and the Texas ones kept; for each event holding any,
the raw mark table (hwms/?event={id}) supplies the elevation, height and uncertainty, joined by mark id. A mark the
two tables do not both hold stops the build.

WHAT IS LEFT OUT, AND WHY. The names of the crew members who flagged, surveyed and approved each mark, and the
free-text notes and descriptions, which name people and places on private property. The mark itself is kept.

An elevation is the water's, on the filed datum: never compared here with a parcel's ground, which a site line can do
only where the mark's own height above the ground was measured.

Public domain (USGS). The service, read time and per-event counts go in the meta.
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import retry  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "high_water_marks.json")
API = "https://api.waterdata.usgs.gov/stnservices/"
COLUMNS = ["id", "event_id", "lat", "lon", "county", "waterbody", "type", "quality", "environment", "elev_ft", "datum",
           "height_above_ground_ft", "uncertainty_ft", "stillwater", "flagged", "surveyed"]
_CA = "/root/.ccr/ca-bundle.crt"
PAUSE = 0.25


def _get_json(path: str, raw: str | None, none_is_empty: bool = False):
    name = path.strip("/").replace("/", "_").replace("?", "_").replace("=", "_") + ".json"
    if raw and os.path.exists(os.path.join(raw, name)):
        with open(os.path.join(raw, name), encoding="utf-8") as fh:
            return json.load(fh)

    def once():
        ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
        req = urllib.request.Request(API + path, headers={"User-Agent": "acre-ai-water-data/1.0", "Accept": "application/json"})
        try:
            r = urllib.request.urlopen(req, timeout=180, context=ctx)
        except urllib.error.HTTPError as e:
            if e.code == 404 and none_is_empty:        # an event with no marks has no mark list: an answer, not a fault
                return []
            raise
        with r:
            body = r.read()
            n = r.headers.get("Content-Length")
            if n is not None and int(n) != len(body):
                raise ValueError(f"{path}: {len(body):,} bytes against a stated {int(n):,}")
            return json.loads(body)
    answer = retry(once, API + path)
    time.sleep(PAUSE)
    if raw:                                         # the cache is written whole or not at all
        os.makedirs(raw, exist_ok=True)
        target = os.path.join(raw, name)
        with open(target + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(answer, fh)
        os.replace(target + ".tmp", target)
    return answer


def _f(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def _day(v):
    return str(v)[:10] if v else None


def county_name(v) -> str | None:
    s = str(v or "").strip()
    return s[:-7].strip() if s.lower().endswith(" county") else (s or None)


def join(event_id: int, rich: list[dict], raw: list[dict]) -> list[list]:
    """The Texas marks of one event, rich (state, county, names of things) joined to raw (elevation, height) by id."""
    by_id = {r["id"]: r for r in raw}
    out = []
    for m in rich:
        if m.get("stateName") != "Texas":
            continue
        r = by_id.get(m["id"])
        if r is None:
            raise RuntimeError(f"event {event_id}: mark {m['id']} is in the event's mark list but not its mark table; "
                               "nothing is written")
        out.append([m["id"], event_id, _f(m.get("latitude_dd")), _f(m.get("longitude_dd")), county_name(m.get("countyName")),
                    (m.get("waterbody") or "").strip() or None, m.get("hwmTypeName") or None, m.get("hwmQualityName") or None,
                    m.get("environment") or None, _f(r.get("elev_ft")), m.get("verticalDatumName") or None,
                    _f(r.get("height_above_ground")), _f(r.get("uncertainty")), bool(r.get("stillwater")),
                    _day(r.get("flag_date")), _day(r.get("survey_date"))])
    return out


def build(raw: str | None = None, out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    events = _get_json("events/", raw)
    if len(events) < 300:
        raise RuntimeError(f"STN lists {len(events)} events, fewer than it held in 2026 (334); nothing is written")
    marks: list[list] = []
    held: dict[str, dict] = {}
    unreadable: list[dict] = []
    for ev in sorted(events, key=lambda e: e["id"]):
        try:
            rich = _get_json(f"events/{ev['id']}/hwms/", raw, none_is_empty=True)
        except RuntimeError as e:
            # A mark list the service cannot serve (2016 Aug LA Flood answers 500 every time): the event's site list
            # names each site's state, and only an event with no Texas site may be passed over. Any Texas site stops it.
            sites = _get_json(f"events/{ev['id']}/sites/", raw, none_is_empty=True)
            if any(st.get("state") == "TX" for st in sites):
                raise RuntimeError(f"event {ev['id']} has Texas sites and its mark list cannot be read: {e}") from e
            unreadable.append({"event": ev["id"], "name": ev.get("name"), "sites": len(sites), "texas_sites": 0})
            continue
        if not any(m.get("stateName") == "Texas" for m in rich):
            continue
        rows = join(ev["id"], rich, _get_json(f"hwms/?event={ev['id']}", raw))
        marks.extend(rows)
        held[str(ev["id"])] = {"name": ev.get("name"), "start": _day(ev.get("start_date")), "end": _day(ev.get("end_date")),
                               "marks": len(rows)}
        print(f"  {ev['id']:4d} {ev.get('name')}: {len(rows):,} Texas marks", file=sys.stderr)
    marks.sort(key=lambda m: (m[1], m[0]))
    meta = {
        "source": "USGS Short-Term Network (STN) data services — Texas high-water marks, public domain",
        "url": API,
        "retrieved": read_at[:10],
        "read_at": read_at,
        "events_listed": len(events),
        "mark_lists_unreadable_no_texas_site": unreadable,
        "counts": {"marks": len(marks), "events": len(held),
                   "with_height_above_ground": sum(1 for m in marks if m[11] is not None),
                   "with_elevation": sum(1 for m in marks if m[9] is not None),
                   "without_position": sum(1 for m in marks if m[2] is None or m[3] is None)},
        "notes": [
            "Every STN event's marks are read and the Texas ones kept; the raw table supplies elevation, height and "
            "uncertainty, joined by mark id.",
            "Elevations are the water's, in feet, on the datum filed with each mark (datum column).",
            "The crew members' names and the free-text notes and descriptions are not kept.",
        ],
    }
    doc = {"meta": meta, "events": held, "columns": COLUMNS, "marks": marks}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", help="cache directory for the service's answers (read from it when they are there)")
    a = ap.parse_args(argv)
    m = build(a.raw)
    c = m["counts"]
    print(f"{c['marks']:,} Texas high-water marks from {c['events']} events ({c['with_height_above_ground']:,} with a height "
          f"above the ground) -> {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
