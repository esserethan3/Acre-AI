"""Re-read the earthquakes row at each golden parcel from USGS ComCat, apart from the builder (round 6, step 54).

ComCat's FDSN event service is asked for every earthquake within 25 km of the centroid (1900 to the day after the row's
read date), and for those of M3 or more within 100 km; distances are measured here, along the GRS80 ellipsoid
(qa_common.hav), and each answer is held to ComCat's own count of the same query. The reader writes the row's figures as
the row phrases them — the count, how many since 2017, the largest, the latest, the count of M3 or more, and the nearest
of M3 or more — and says which the row as rendered carries. Reads time, position and magnitude only.

    python3 platform/qa/seismicity_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
import csv
import datetime as dt
import io
import re
import sys
import urllib.parse

import qa_common as qa

SERVICE = "https://earthquake.usgs.gov/fdsnws/event/1"


def events(lat: float, lon: float, km: float, until: str, minmag: float | None = None) -> list[tuple]:
    q = {"starttime": "1900-01-01", "endtime": until, "latitude": lat, "longitude": lon, "maxradiuskm": km, "eventtype": "earthquake"}
    if minmag is not None:
        q["minmagnitude"] = minmag
    body = qa.get(f"{SERVICE}/query?" + urllib.parse.urlencode({**q, "format": "csv", "orderby": "time-asc"})).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(body)))
    n = qa.get_json(f"{SERVICE}/count?" + urllib.parse.urlencode({**q, "format": "geojson"}))["count"]
    if n != len(rows):
        raise RuntimeError(f"ComCat gave {len(rows):,} events where its count says {n:,}")
    out = []
    for r in rows:
        try:
            m = float(r["mag"]) if r.get("mag") not in (None, "") else None
            out.append((qa.hav(lat, lon, float(r["latitude"]), float(r["longitude"])) / 1000, m, r["time"][:10], r["time"]))
        except (KeyError, ValueError):
            continue
    return out


def phrases(near: list[tuple], wide3: list[tuple]) -> list[str]:
    inside = [e for e in near if e[0] <= 25.0]
    out = []
    if not inside:
        out.append("no earthquake located within 25 km of the centroid")
    else:
        n, since = len(inside), sum(1 for e in inside if e[2] >= "2017-01-01")
        out.append(f"{n:,} earthquake{'s' if n != 1 else ''} located within 25 km of the centroid")
        out.append("all since 2017" if since == n else f"({since:,} since 2017")
        mags = [e for e in inside if e[1] is not None]
        big = max(mags, key=lambda e: (e[1], e[3]))                      # the largest, the latest of equals (as the row says it)
        out.append(f"the largest M{big[1]:.1f} on {big[2]}, {big[0]:.1f} km away")
        late = max(inside, key=lambda e: e[3])
        if late is not big and late[1] is not None:
            out.append(f"the latest M{late[1]:.1f} on {late[2]}")
        n3 = sum(1 for e in mags if e[1] >= 3.0)
        out.append(f"{n3:,} of M3 or more" if n3 else "none of M3 or more within 25 km")
    m3 = [e for e in wide3 if e[1] is not None and e[1] >= 3.0]
    if m3 and not (inside and len([e for e in inside if e[1] is not None and e[1] >= 3.0]) == 1 and min(m3)[0] <= 25.0
                   and max(inside, key=lambda e: (e[1] or -9))[1] >= 3.0 and len(inside) <= 3):
        c = min(m3)
        out.append(f"the nearest of M3 or more {c[0]:.1f} km away (M{c[1]:.1f}, {c[2]})")
    return out


def main() -> int:
    golden, out_path = sys.argv[1], sys.argv[2]
    results = []
    for name, p in qa.parcels(golden).items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        line = p["lines"].get("seismicity")
        m = re.search(r"read (\d{4}-\d{2}-\d{2})\)", line or "")
        until = (dt.date.fromisoformat(m.group(1)) + dt.timedelta(days=1)).isoformat() if m else dt.date.today().isoformat()
        near = events(lat, lon, 26.0, until)
        wide3 = events(lat, lon, 100.0, until, minmag=3.0)
        results.append({**qa.compare(name, "seismicity", line, phrases(near, wide3)), "until": until,
                        "events_within_26_km_asked": len(near), "m3_within_100_km": len(wide3)})
    return qa.report(results, out_path)


if __name__ == "__main__":
    sys.exit(main())
