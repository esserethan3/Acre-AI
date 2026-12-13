"""Re-read the earthquakes row at each golden parcel from USGS ComCat, apart from the builder (round 6, step 54).

ComCat's FDSN event service is asked for every earthquake within 25 km of the centroid (1900 to the day after the row's
read date), and for those of M3 or more within 100 km; distances are measured here, along the GRS80 ellipsoid
(qa_common.hav), and each answer is held to ComCat's own count of the same query. The reader writes the row's figures as
the row phrases them — the count, how many since 2017, the largest, the latest, the count of M3 or more, and the nearest
of M3 or more — and says which the row as rendered carries. The disposal-well screen names the same count and largest,
and is held to them too (round 10, step 85). Reads time, position and magnitude only.

AS OF THE STORE'S READ (round 10, step 85). ComCat posts an event minutes to hours after its origin and revises events
long after (a 2025 event near Stanton was updated on 2026-11-03), so ComCat now is not ComCat when the store was read.
The store's meta gives `read_at`: UTC, to the second, when its first window was asked for. After its other queries the
reader asks ComCat for every event within 110 km updated since then, deleted ones included (`updatedafter`,
`includedeleted`), and reads each row as of the read:
  - an event ComCat has not updated since the read is counted as ComCat gives it now: nothing has changed it since;
  - an event updated since that the store lacks is set aside: posted after the read, or (ComCat's record can't tell the
    two apart) revised then while the store missed it, which is why each one is listed for a person to read;
  - an event updated since that the store holds is counted as the store holds it — the only record of what ComCat said
    at the read — and listed beside ComCat's record now: revised, deleted, or unchanged.
Every event set aside or taken as held is listed under `after_read`, never counted as a difference. Without a read time
in the store, or when the store on disk was read on another day than the row says, the reader counts ComCat as it is now,
to the end of the row's read day, and says so (`read_at`: null). The merge rule takes the result as it stands: a row that
agrees as of the read merges, whatever ComCat posted since.

    python3 platform/qa/seismicity_check.py platform/etl/golden/oilfield_parcels.json OUT.json [--store PATH]
    python3 platform/qa/seismicity_check.py --self-test
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import json
import os
import re
import sys
import urllib.parse
from typing import cast

import qa_common as qa

SERVICE = "https://earthquake.usgs.gov/fdsnws/event/1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
STORE = os.path.join(ROOT, "data", "water", "seismicity.json.gz")
NEAR_KM, ASK_KM, WIDE_KM, AFTER_KM = 25.0, 26.0, 100.0, 110.0   # the row's ring, the ring asked, the M3 search, the updated-since reach


def when(s: str) -> dt.datetime:
    """An ISO 8601 UTC time ('2026-11-03T17:56:12.040Z', '2026-11-03T17:50:00Z', '2026-11-03T17:50:00') as a datetime."""
    d = dt.datetime.fromisoformat(s.strip().rstrip("Z"))
    return d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d


def _event(r: dict, lat: float, lon: float, keep_unplaced: bool = False) -> dict | None:
    """One CSV row as {id, time, lat, lon, mag, updated, status, km}; None for a row without a position, unless kept (a
    deleted event in the updated-since answer may carry none)."""
    try:
        elat, elon = float(r["latitude"]), float(r["longitude"])
    except (KeyError, TypeError, ValueError):
        if not (keep_unplaced and r.get("id")):
            return None
        elat = elon = None
    try:
        mag = float(r["mag"]) if r.get("mag") not in (None, "") else None
    except ValueError:
        mag = None
    return {"id": r.get("id"), "time": r.get("time") or "", "lat": elat, "lon": elon, "mag": mag,
            "updated": r.get("updated") or "", "status": r.get("status") or "",
            "km": qa.hav(lat, lon, elat, cast(float, elon)) / 1000 if elat is not None else None}


def events(lat: float, lon: float, km: float, until: str, minmag: float | None = None,
           updated_after: str | None = None) -> list[dict]:
    q = {"starttime": "1900-01-01", "endtime": until, "latitude": lat, "longitude": lon, "maxradiuskm": km, "eventtype": "earthquake"}
    if minmag is not None:
        q["minmagnitude"] = minmag
    if updated_after is not None:
        q["updatedafter"] = updated_after
        q["includedeleted"] = "true"
    body = qa.get(f"{SERVICE}/query?" + urllib.parse.urlencode({**q, "format": "csv", "orderby": "time-asc"})).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(body)))
    n = qa.get_json(f"{SERVICE}/count?" + urllib.parse.urlencode({**q, "format": "geojson"}))["count"]
    if n != len(rows):
        raise RuntimeError(f"ComCat gave {len(rows):,} events where its count says {n:,}")
    got = (_event(r, lat, lon, keep_unplaced=updated_after is not None) for r in rows)
    return [e for e in got if e is not None]


def held_events(path: str = STORE) -> tuple[dict, dict]:
    """(the store's meta, {ComCat id: the event as the store holds it}); ({}, {}) without the store."""
    if not os.path.exists(path):
        return {}, {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh) or {}
    return d.get("meta") or {}, {e[0]: {"id": e[0], "time": e[1], "lat": e[2], "lon": e[3], "mag": e[5], "status": e[8]}
                                  for e in d.get("events") or [] if e and e[0]}


def as_of_read(now: list[dict], after: dict, held: dict, lat: float, lon: float, km: float,
               minmag: float | None = None) -> list[dict]:
    """The events within `km` (of `minmag` or more) as ComCat held them at the store's read: its events now that it has
    not updated since, and the store's own copy of each event updated since that the store holds."""
    out = [e for e in now if e["id"] not in after]
    for i in after:
        s = held.get(i)
        if s is None:
            continue
        c = {**s, "km": qa.hav(lat, lon, s["lat"], s["lon"]) / 1000, "as_held": True}
        if c["km"] <= km and (minmag is None or (c["mag"] is not None and c["mag"] >= minmag)):
            out.append(c)
    return sorted(out, key=lambda e: (e["time"][:19], e["id"] or ""))


def listing(after: dict, held: dict, lat: float, lon: float) -> list[dict]:
    """Each event ComCat updated since the read that reaches a row (within 26 km, or of M3 or more within 100 km, now or as
    held), with what ComCat gives now and what the store holds."""
    def reaches(km, mag):
        return km is not None and (km <= ASK_KM or (mag is not None and mag >= 3.0 and km <= WIDE_KM))
    out = []
    for i, e in sorted(after.items(), key=lambda t: (t[1]["time"], t[0])):
        s = held.get(i)
        if s is None and e["status"] == "deleted":
            continue                                                  # never held, and gone
        s_km = qa.hav(lat, lon, s["lat"], s["lon"]) / 1000 if s else None
        if not (reaches(e["km"], e["mag"]) or (s and reaches(s_km, s["mag"]))):
            continue
        if s is None:
            kind = "not in the store: posted (or revised) after the read, set aside"
        elif e["status"] == "deleted":
            kind = "deleted since the read: counted as held"
        elif (s["time"][:19], s["lat"], s["lon"], None if s["mag"] is None else round(s["mag"], 2)) == \
                (e["time"][:19], e["lat"], e["lon"], None if e["mag"] is None else round(e["mag"], 2)):
            kind = "updated since the read, unchanged: counted as held"
        else:
            kind = "revised since the read: counted as held"
        out.append({"id": i, "kind": kind, "origin": e["time"][:19] or (s or {}).get("time"), "updated": e["updated"],
                    "now": {"mag": e["mag"], "km": None if e["km"] is None else round(e["km"], 2), "status": e["status"]},
                    "held": None if s is None else {"mag": s["mag"], "km": round(cast(float, s_km), 2)}})
    return out


def _tuples(evs: list[dict]) -> list[tuple]:
    """(km, magnitude, date, time) as the phrase writers read them."""
    return [(e["km"], e["mag"], e["time"][:10], e["time"][:19]) for e in evs if e.get("km") is not None]


def phrases(near: list[tuple], wide3: list[tuple], county: str | None = None) -> list[str]:
    """The row's sentence as the events give it: its clauses one by one, then the sentence whole up to its source
    note (since 2026-12-13, when the count took the county the row names and one earthquake its own wording)."""
    named = county and str(county).upper() != "NONE"
    where = " of the centroid" + (f" in {str(county).strip()} County" if named else "")
    inside = [e for e in near if e[0] <= NEAR_KM]

    def mag(e: tuple) -> str:
        return f"M{e[1]:.1f}" if e[1] is not None else "magnitude not stated"

    bits = []
    big, n3 = None, 0
    if not inside:
        bits.append(f"no earthquake located within 25 km{where}")
    else:
        n, since = len(inside), sum(1 for e in inside if e[2] >= "2017-01-01")
        mags = [e for e in inside if e[1] is not None]
        big = max(mags, key=lambda e: (e[1], e[3])) if mags else None   # the largest, the latest of equals
        late = max(inside, key=lambda e: e[3])
        if n == 1:
            bits.append(f"one earthquake located within 25 km{where}: {mag(late)} on {late[2]}, {late[0]:.1f} km away")
        else:
            bits.append(f"{n:,} earthquakes located within 25 km{where}" + (
                ", all since 2017" if since == n else f" ({since:,} since 2017, when TexNet's dense network began)"))
            if big is not None:
                bits.append(f"the largest {mag(big)} on {big[2]}, {big[0]:.1f} km away")
            if late is not big:
                bits.append(f"the latest {mag(late)} on {late[2]}")
        n3 = sum(1 for e in mags if e[1] >= 3.0)
        bits.append(f"{n3:,} of M3 or more" if n3 else "none of M3 or more within 25 km")
    m3 = [e for e in wide3 if e[1] is not None and e[1] >= 3.0]
    if m3:
        c = min(m3)
        if not (n3 and big is not None and (c[1], c[3]) == (big[1], big[3])):   # the largest, said already
            bits.append(f"the nearest of M3 or more {c[0]:.1f} km away (M{c[1]:.1f}, {c[2]})")
    else:
        bits.append("none of M3 or more within 100 km")
    return bits + ["earthquakes: " + "; ".join(bits) + " (USGS ComCat"]


def swd_phrases(near: list[tuple]) -> list[str]:
    """The disposal-well screen's earthquake clause: the count within 25 km and the largest (swdscreen.py)."""
    inside = [e for e in near if e[0] <= NEAR_KM]
    if not inside:
        return ["no earthquake located within 25 km in the catalogue held"]
    s = f"{len(inside):,} earthquake{'s' if len(inside) != 1 else ''} located within 25 km"
    mags = [e for e in inside if e[1] is not None]
    if mags:
        big = max(mags, key=lambda e: (e[1], e[3]))
        s += f", the largest M{big[1]:.1f} on {big[2]}"
    return [s]


def read_rows(name: str, lat: float, lon: float, line: str | None, swd_line: str | None, near_now: list[dict],
              wide_now: list[dict], after: dict | None, held: dict, county: str | None = None) -> list[dict]:
    """The seismicity row, and the screen's clause where the screen speaks, compared as of the read (`after` None: as now)."""
    if after is not None:
        for e in near_now + wide_now:                                 # an update between the queries is after the read too
            if e["id"] not in after and e.get("after_read"):
                after[e["id"]] = e
        near = as_of_read(near_now, after, held, lat, lon, ASK_KM)
        wide3 = as_of_read(wide_now, after, held, lat, lon, WIDE_KM, 3.0)
    else:
        near, wide3 = near_now, wide_now
    out = [qa.compare(name, "seismicity", line, phrases(_tuples(near), _tuples(wide3), county))]
    if swd_line and "earthquake" in swd_line:
        out.append(qa.compare(name, "swd_screen", swd_line, swd_phrases(_tuples(near))))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("golden", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--store", default=STORE, help="the store the rows were rendered from (default: the repository's)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not (a.golden and a.out):
        ap.error("give the golden file and OUT.json, or --self-test")
    meta, held = held_events(a.store)
    results = []
    for name, p in qa.parcels(a.golden).items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        line, swd_line = p["lines"].get("seismicity"), p["lines"].get("swd_screen")
        m = re.search(r"read (\d{4}-\d{2}-\d{2})\)", line or "")
        read_day = m.group(1) if m else None
        until = (dt.date.fromisoformat(read_day) + dt.timedelta(days=1)).isoformat() if read_day else dt.date.today().isoformat()
        read_at = meta.get("read_at") if read_day and meta.get("retrieved") == read_day else None
        near_now = events(lat, lon, ASK_KM, until)
        wide_now = events(lat, lon, WIDE_KM, until, minmag=3.0)
        after = None
        if read_at:
            t = when(read_at)
            after = {e["id"]: e for e in events(lat, lon, AFTER_KM, until, updated_after=read_at)}
            for e in near_now + wide_now:
                e["after_read"] = bool(e["updated"]) and when(e["updated"]) >= t
        rows = read_rows(name, lat, lon, line, swd_line, near_now, wide_now, after, held,
                         p["record"].get("parcel.county"))
        listed = listing(after, held, lat, lon) if after is not None else []      # after read_rows, which adds to `after`
        for r in rows:
            results.append({**r, "until": until, "read_at": read_at,
                            "read_at_note": None if read_at else (
                                "no read time in the store" if not meta.get("read_at")
                                else f"the store on disk was read {meta.get('retrieved')}, the row says {read_day}: ComCat counted as it is now"),
                            "events_within_26_km_asked": len(near_now), "m3_within_100_km": len(wide_now),
                            "after_read": listed if r["row"] == "seismicity" else f"{len(listed)} listed with the seismicity row"})
    return qa.report(results, a.out)


def self_test() -> int:
    """The read-time split on made-up events, no network: a late posting, a revision and a deletion after the read leave a
    row that was right as of its read agreeing; an event the store missed before the read still differs; and without a
    read time the late posting differs, as it did at Stanton on 2026-11-03."""
    lat, lon, T = 32.0, -102.0, "2026-11-03T17:50:00Z"

    def at(i, km, mag, origin, updated, status="reviewed"):
        return {"id": i, "time": origin, "lat": lat + km / 110.9, "lon": lon, "mag": mag, "updated": updated, "status": status}

    def placed(e):
        return {**e, "km": None if e["lat"] is None else qa.hav(lat, lon, e["lat"], e["lon"]) / 1000}

    before = "2026-10-02T00:00:00.000Z"
    store = [at("a1", 10, 2.0, "2026-10-01T05:00:00", before),           # untouched since the read
             at("c1", 20, 2.5, "2026-10-20T19:45:39", before),           # revised after the read to M2.7
             at("d1", 5, 1.0, "2026-10-25T01:00:00", before),            # deleted after the read
             at("e1", 30, 2.2, "2026-10-26T01:00:00", before),           # moved 30 km to 24 km after the read
             at("w1", 60, 3.4, "2024-05-01T00:00:00", before)]           # an M3 within 100 km, untouched
    held = {e["id"]: {k: e[k] for k in ("id", "time", "lat", "lon", "mag", "status")} for e in store}
    now = [at("a1", 10, 2.0, "2026-10-01T05:00:00.000Z", before),
           at("b1", 12, 2.3, "2026-11-03T17:34:24.000Z", "2026-11-03T17:56:12.040Z"),   # posted after the read
           at("c1", 20, 2.7, "2026-10-20T19:45:39.011Z", "2026-11-03T22:46:22.780Z"),
           at("e1", 24, 2.2, "2026-10-26T01:00:00.000Z", "2026-11-04T01:00:00.000Z"),
           at("w1", 60, 3.4, "2024-05-01T00:00:00.000Z", before)]
    gone = {**at("d1", 5, None, "2026-10-25T01:00:00.000Z", "2026-11-04T02:00:00.000Z", "deleted"), "lat": None, "lon": None}
    t = when(T)
    near_now = [placed(e) for e in now if placed(e)["km"] <= ASK_KM]
    wide_now = [placed(e) for e in now if (e["mag"] or 0) >= 3.0]
    for e in near_now + wide_now:
        e["after_read"] = when(e["updated"]) >= t
    after = {e["id"]: placed(e) for e in now + [gone] if when(e["updated"]) >= t}

    store_near = [placed(e) for e in store if placed(e)["km"] <= ASK_KM]
    store_wide = [placed(e) for e in store if (e["mag"] or 0) >= 3.0]
    line = phrases(_tuples(store_near), _tuples(store_wide))[-1] + ", TexNet among its contributors, read 2026-11-03)"
    swd = "screen: " + swd_phrases(_tuples(store_near))[0] + " — the guidelines send applications to review"
    checks = []
    got = read_rows("test", lat, lon, line, swd, [dict(e) for e in near_now], [dict(e) for e in wide_now], dict(after), held)
    checks.append(("as of the read, the row agrees", all(r["agrees"] for r in got) and len(got) == 2))
    kinds = sorted(x["kind"].split(":")[0] for x in listing(after, held, lat, lon))
    checks.append(("each event updated since is listed", kinds == ["deleted since the read", "not in the store",
                                                                    "revised since the read", "revised since the read"]))
    missed = at("f1", 8, 1.5, "2026-10-28T03:00:00.000Z", before)      # the store lacks it, and ComCat had it at the read
    got2 = read_rows("test", lat, lon, line, swd, [dict(e) for e in near_now] + [{**placed(missed), "after_read": False}],
                     [dict(e) for e in wide_now], dict(after), held)
    checks.append(("an event the store missed before the read still differs", not got2[0]["agrees"]))
    got3 = read_rows("test", lat, lon, line, swd, [dict(e) for e in near_now], [dict(e) for e in wide_now], None, held)
    checks.append(("without a read time, the late posting differs", not got3[0]["agrees"]))
    ok = all(c[1] for c in checks)
    for what, passed in checks:
        print(("ok    " if passed else "FAIL  ") + what)
    print("seismicity_check self-test", "passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
