#!/usr/bin/env python3
"""
build_flood_events — every flood, flash flood, coastal flood and storm surge event the National Weather Service recorded
in Texas from 1996 on, from NOAA NCEI's Storm Events Database bulk files:

    python3 platform/bulk/build_flood_events.py [--raw DIR] [--first-year 1996]

    data/water/flood_events.json   {"meta": …, "columns": […], "events": [[…], …]}

WHAT A ROW IS. One Storm Events record: an event a local NWS office entered in Storm Data, with its type, its begin and
end dates (the office's local standard time, as entered), the county it was filed under (or, for coastal flood and storm
surge, the forecast zone and that zone's counties), the begin and end positions the office gave, direct and indirect
deaths and injuries, property and crop damage, the flood cause and the report's source. An episode id groups the events
of one storm, so a storm that flooded six counties is six rows sharing one episode.

WHY 1996. NCEI's database holds every event type only from January 1996; before that it carries tornado, thunderstorm
wind and hail alone. A flood count reaching back to 1950 would read as no floods before 1996, so the store starts there.

WHAT IS LEFT OUT, AND WHY.
- Heavy Rain: a rainfall report, not a flood. Flooding the rain caused is filed as Flood or Flash Flood and is kept.
- Hurricane, Tropical Storm and the wind types: the water they bring ashore is filed separately as Storm Surge/Tide,
  Flood or Flash Flood, and is kept.
- The narratives and NCEI's fatality table: free text and per-person detail (age, sex, where the person was). The store
  keeps the counts of deaths and injuries, never the detail.

DAMAGE. As the office entered it ("0.00K", "1.50M", "2.5B", or blank), read to whole dollars, nominal and never adjusted
for inflation. A blank is None (not given); "0.00K" is 0 (given as none). NCEI calls these estimates, made at the time.

ZONES. Coastal Flood and Storm Surge/Tide are filed by forecast zone, and NWS has renamed and renumbered the coastal
zones since 1996 ("HARRIS" is now "Inland Harris"; zones 215, 216, 256 and 257 are gone). A zone row is placed in this
order, and the meta counts each way:
  1. the zone is in NWS's current zone-county correlation file under the same name: that zone's counties;
  2. it is there under another name, and that name's county is named in the event's zone name: that zone's counties;
  3. it is not there, and exactly one Texas county is named, as whole words, in the event's zone name: that county;
  4. otherwise no county ("COASTAL SAN PATRICO COUNTY", misspelt, stays unplaced), never placed by guess.

SOURCE CADENCE. NCEI's README: "We will update the current yearly file each month", and "updates and corrections may be
made to previous years", each shown by a new creation date in the file name. So every run reads every year's current
file, and the meta records each file's name, creation date, size and SHA-256.

Public domain (NOAA/NCEI, NOAA/NWS).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import ssl
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import agree, retry  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "flood_events.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
BASE = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
ZONE_PAGE = "https://www.weather.gov/gis/ZoneCounty"
ZONE_BASE = "https://www.weather.gov/source/gis/Shapefiles/County/"
KEEP = {"Flash Flood": "flash_flood", "Flood": "flood", "Coastal Flood": "coastal_flood",
        "Storm Surge/Tide": "storm_surge"}
COLUMNS = ["event_id", "episode_id", "type", "begin", "end", "counties", "zone", "lat", "lon", "end_lat", "end_lon",
           "deaths_direct", "deaths_indirect", "injuries_direct", "injuries_indirect", "damage_property", "damage_crops",
           "cause", "source", "place"]
FILE_RE = re.compile(r'href="(StormEvents_details-ftp_v1\.0_d(\d{4})_c(\d{8})\.csv\.gz)"')
ZONE_RE = re.compile(r'href="/source/gis/Shapefiles/County/(bp(\d{2})([a-z]{2})(\d{2})\.dbx)"')
MONTHS = {m: i for i, m in enumerate(("ja", "fe", "mr", "ap", "my", "jn", "jl", "au", "se", "oc", "no", "de"), 1)}
_CA = "/root/.ccr/ca-bundle.crt"


def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str) -> bytes:
    """One GET under the network rule; a body short of its stated length is an error, never a file."""
    def once() -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": "acre-ai-water-data/1.0"})
        with urllib.request.urlopen(req, timeout=180, context=_ctx()) as r:
            body = r.read()
            n = r.headers.get("Content-Length")
            if n is not None and int(n) != len(body):
                raise ValueError(f"{url}: {len(body):,} bytes against a stated {int(n):,}")
            return body
    return retry(once, url)


def _cached(name: str, url: str, raw: str | None) -> bytes:
    if raw:
        p = os.path.join(raw, name)
        if os.path.exists(p):
            with open(p, "rb") as fh:
                return fh.read()
    body = _get(url)
    if raw:
        os.makedirs(raw, exist_ok=True)
        with open(os.path.join(raw, name), "wb") as fh:
            fh.write(body)
    return body


def listing(first: int) -> dict[int, tuple[str, str]]:
    """Year -> (file name, creation date) for each year's current details file, read twice and required to agree."""
    def names(body: bytes):
        found: dict[int, tuple[str, str]] = {}
        for name, y, c in FILE_RE.findall(body.decode("utf-8", "replace")):
            yr = int(y)
            if yr >= first and (yr not in found or c > found[yr][1]):
                found[yr] = (name, c)
        return tuple(sorted(found.items()))
    got = dict(agree(lambda: _get(BASE), names, "NCEI Storm Events file listing"))
    last = datetime.now(timezone.utc).year
    missing = [y for y in range(first, last) if y not in got]
    if missing:
        raise RuntimeError(f"NCEI's listing has no details file for {missing}; nothing is written")
    return got


def zones(raw: str | None) -> tuple[dict[int, dict], str]:
    """Texas forecast zone -> {"name", "counties": [5-digit FIPS]}, from NWS's newest zone-county correlation file."""
    page = _get(ZONE_PAGE).decode("utf-8", "replace")
    files = ZONE_RE.findall(page)
    if not files:
        raise RuntimeError("the NWS zone-county page names no correlation file; nothing is written")
    name = max(files, key=lambda f: (int(f[3]), MONTHS[f[2]], int(f[1])))[0]
    body = _cached(name, ZONE_BASE + name, raw).decode("latin-1")
    out: dict[int, dict] = {}
    for line in body.splitlines():
        p = line.split("|")
        if len(p) >= 7 and p[0] == "TX":
            z = out.setdefault(int(p[1]), {"name": p[3], "counties": []})
            if p[6] not in z["counties"]:
                z["counties"].append(p[6])
    if len(out) < 200:
        raise RuntimeError(f"{name}: {len(out)} Texas zones, far fewer than the state has; nothing is written")
    return out, name


def dollars(s: str):
    """'1.50M' -> 1500000; '0.00K' -> 0; '' -> None (not given)."""
    s = (s or "").strip().upper()
    if not s:
        return None
    mult = {"K": 1e3, "M": 1e6, "B": 1e9}.get(s[-1])
    num = s[:-1] if mult else s
    return int(round(float(num or 0) * (mult or 1)))


def _num(s: str):
    s = (s or "").strip()
    return float(s) if s else None


def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def _named(zone_name: str, county: str) -> bool:
    return re.search(r"\b" + re.escape(county.upper()) + r"\b", zone_name.upper()) is not None


def place_zone(zone_name: str, z: dict | None, counties: dict[str, str]) -> tuple[list[str], str]:
    """A zone-filed row's counties and how they were found (the ZONES rule in the docstring)."""
    if z and _norm(z["name"]) == _norm(zone_name):
        return sorted(z["counties"]), "zone_same_name"
    if z and any(_named(zone_name, counties[f]) for f in z["counties"] if f in counties):
        return sorted(z["counties"]), "zone_renamed"
    if not z:
        hits = [f for f, n in counties.items() if _named(zone_name, n)]
        if len(hits) == 1:
            return hits, "zone_gone_county_named"
    return [], "zone_unplaced"


def rows_of(body: bytes, counties: dict[str, str], zone_map: dict[int, dict], tally: dict) -> list[list]:
    out: list[list] = []
    text = gzip.decompress(body).decode("latin-1")          # decompress checks the gzip CRC: a damaged file raises
    for r in csv.DictReader(io.StringIO(text, newline="")):
        if r["STATE_FIPS"] != "48" or r["EVENT_TYPE"] not in KEEP:
            continue
        kind = KEEP[r["EVENT_TYPE"]]
        begin = f'{r["BEGIN_YEARMONTH"][:4]}-{r["BEGIN_YEARMONTH"][4:6]}-{int(r["BEGIN_DAY"]):02d}'
        end = f'{r["END_YEARMONTH"][:4]}-{r["END_YEARMONTH"][4:6]}-{int(r["END_DAY"]):02d}'
        zone = None
        if r["CZ_TYPE"] == "C":
            fips = "48" + r["CZ_FIPS"].zfill(3)
            if fips not in counties:
                raise RuntimeError(f"event {r['EVENT_ID']}: county code {fips} is not a Texas county; nothing is written")
            cs = [fips]
        else:
            zone = f'TXZ{r["CZ_FIPS"].zfill(3)}'
            cs, how = place_zone(r["CZ_NAME"], zone_map.get(int(r["CZ_FIPS"])), counties)
            tally[how] += 1
        lat, lon = _num(r["BEGIN_LAT"]), _num(r["BEGIN_LON"])
        if lat is None or lon is None:
            tally["no_position"] += 1
        tally[kind] += 1
        out.append([int(r["EVENT_ID"]), int(r["EPISODE_ID"]), kind, begin, end, cs, zone, lat, lon,
                    _num(r["END_LAT"]), _num(r["END_LON"]),
                    int(r["DEATHS_DIRECT"] or 0), int(r["DEATHS_INDIRECT"] or 0),
                    int(r["INJURIES_DIRECT"] or 0), int(r["INJURIES_INDIRECT"] or 0),
                    dollars(r["DAMAGE_PROPERTY"]), dollars(r["DAMAGE_CROPS"]),
                    r["FLOOD_CAUSE"].strip() or None, r["SOURCE"].strip() or None, r["BEGIN_LOCATION"].strip() or None])
    return out


def build(raw: str | None = None, first: int = 1996, out_path: str = OUT) -> dict:
    with open(COUNTIES, encoding="utf-8") as fh:
        counties = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    files = listing(first)
    zone_map, zone_file = zones(raw)
    tally = {k: 0 for k in KEEP.values()} | {"no_position": 0, "zone_same_name": 0, "zone_renamed": 0,
                                             "zone_gone_county_named": 0, "zone_unplaced": 0}
    events: list[list] = []
    provenance = []
    for yr, (name, created) in sorted(files.items()):
        body = _cached(name, BASE + name, raw)
        got = rows_of(body, counties, zone_map, tally)
        events.extend(got)
        provenance.append({"year": yr, "file": name, "created": f"{created[:4]}-{created[4:6]}-{created[6:]}",
                           "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "rows": len(got)})
        print(f"  {yr}: {len(got):5d} rows  ({name})", file=sys.stderr)
    ids = [e[0] for e in events]
    if len(ids) != len(set(ids)):
        raise RuntimeError("an event id appears twice across the yearly files; nothing is written")
    events.sort(key=lambda e: (e[3], e[0]))
    meta = {
        "source": "NOAA NCEI Storm Events Database (bulk CSV details files), Texas flood events — public domain",
        "url": BASE,
        "zone_counties": f"NOAA/NWS zone-county correlation file {zone_file} ({ZONE_PAGE})",
        "event_types": {v: k for k, v in KEEP.items()},
        "period": [events[0][3], events[-1][3]] if events else None,
        "retrieved": read_at[:10],
        "read_at": read_at,
        "source_as_of": max(p["created"] for p in provenance),
        "files": provenance,
        "counts": tally | {"events": len(events), "episodes": len({e[1] for e in events})},
        "notes": [
            "1996 on: before 1996 NCEI's database holds tornado, thunderstorm wind and hail only.",
            "Dates are the office's local standard time as entered. counties: 5-digit FIPS; a county-filed event has one, "
            "a zone-filed event (coastal flood, storm surge) the zone's counties from NWS's current correlation file.",
            f"Zone rows placed: {tally['zone_same_name']} by the current zone of the same name, {tally['zone_renamed']} by "
            f"a renamed zone whose county the old name names, {tally['zone_gone_county_named']} by the one county named "
            f"in a zone since withdrawn; {tally['zone_unplaced']} unplaced, never placed by guess.",
            "Damage is as entered, in nominal dollars, never adjusted: None where not given, 0 where given as none.",
            "Heavy Rain reports, the narratives and the per-person fatality table are not kept; death and injury counts are.",
            f"{tally['no_position']} rows carry no position: counted by county, never placed on a map.",
        ],
    }
    doc = {"meta": meta, "columns": COLUMNS, "events": events}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", help="cache directory for the downloaded files (read from it when they are there)")
    ap.add_argument("--first-year", type=int, default=1996)
    a = ap.parse_args(argv)
    meta = build(a.raw, a.first_year)
    c = meta["counts"]
    print(f"{c['events']:,} events in {c['episodes']:,} episodes, {meta['period'][0]} to {meta['period'][1]}: "
          f"{c['flash_flood']:,} flash floods, {c['flood']:,} floods, {c['coastal_flood']:,} coastal floods, "
          f"{c['storm_surge']:,} storm surges; {c['no_position']:,} without a position; {c['zone_unplaced']:,} zone rows "
          f"unplaced -> {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
