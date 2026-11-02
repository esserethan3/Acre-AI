#!/usr/bin/env python3
"""The Railroad Commission's injection-well permits and what each well reported injecting → data/water/uic_wells.json.gz.

    python3 platform/bulk/build_uic.py

WHY. The disposal-well store (disposal_wells.json) carries the API number and the mapped point and nothing else, and
its line says so. The Commission publishes the rest on the Texas Open Data Portal (data.texas.gov; the copies data.gov's
harvest lists under data.austintexas.gov only redirect there): every UIC number with its permit parameters
("RRC-UIC well location", givw-z9t4, 126,780 rows) and every monthly Form H-10 report of volume and pressure
("RRC-UIC H10 Injection Monitoring", qq2j-f2zm, 21 million rows).

WHAT IS KEPT, per UIC number: the API number (the join to the disposal store), the injection type, whether the permit is
active, the W-14 or H-1 date, the plugging and cancellation dates, the permitted maximum liquid volume (barrels a day)
and pressure (psi), the permitted injection interval (ft), the coordinates the Commission gives (NAD83), and from the
H-10 reports: whether any month marks the well commercial, how many months it reported in the window below, the
liquid barrels and the highest pressure it reported in them, and its latest reported month. The operator number, lease
name and number and the field number are not read (the contamination store's precedent: no operator is carried). Each
well's RRC district is read only to give every county its district (meta.rrc_district_by_county), which the disposal-site
screen needs to know whether the Commission's Permian guidelines reach a place.

THE WINDOW. H-10 is filed after the fact, so the newest months are incomplete when read: a month is counted complete
when its number of reporting wells reaches 95% of the same month a year earlier, and the window is the twelve months
ending with the latest complete one. The months are aggregated by the portal itself (SoQL group by UIC number), so the
21-million-row table is never downloaded. A month reported as zero is a zero (the form tells operators to report 0); a
month not reported is not counted at all.

THE TYPE CODES are RRC's own, from its UIC database manual (uia010, revised May 2024): 1 disposal into a nonproductive
zone (W-14), 2 disposal into a productive zone (H-1), 3 secondary or tertiary recovery, 4 miscellaneous types, 5
liquid storage in a salt formation, 6 gas storage in a reservoir, 7 gas storage in a salt formation. Type 8 appears in
the data and not in the manual, and is kept as an unlisted type.

WHAT IT IS NOT. Permitted is not injected, and a reported volume set against a permitted one is a ratio of a report to
a permit — never spare capacity, which depends on the formation's pressure, the operator and the Commission.

Source: Railroad Commission of Texas on the Texas Open Data Portal, https://data.texas.gov (public).
"""
from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402  (platform/bulk: round 6's network rule and completeness checks)
from positions import SCALE, Tally, keep  # noqa: E402  (round 9, step 80: the source's published precision)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "uic_wells.json.gz")
HOST = "https://data.texas.gov"
WELLS = "givw-z9t4"
H10 = "qq2j-f2zm"
PAGE = 50_000
COMPLETE = 0.95
UA = "ACRE AI (reading the Railroad Commission's published UIC data)"
TYPES = {1: "disposal into a nonproductive zone (W-14)", 2: "disposal into a productive zone (H-1)",
         3: "secondary or tertiary recovery", 4: "miscellaneous types", 5: "liquid storage in a salt formation",
         6: "gas storage in a reservoir", 7: "gas storage in a salt formation"}
WELL_FIELDS = ["uic_number", "api_no", "district_code", "uic_type_injection", "activated_flag", "w14_date", "h1_date",
               "w3_plugged_date", "permit_canceled_date", "bbl_vol_inj", "max_liq_inj_pressure", "top_inj_zone", "bot_inj_zone",
               "latitude_nad83", "longitude_nad83"]
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
NOT_READ = ["operator_number", "lease_name", "lease_number", "well_no_display", "field_number"]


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


def paged(dataset: str, params: dict, order: str) -> list:
    out, off = [], 0
    while True:
        rows = soda(dataset, {**params, "$limit": PAGE, "$offset": off, "$order": order})
        out += rows
        if len(rows) < PAGE:
            break
        off += PAGE
        time.sleep(0.5)
    netrule.counted(len(out), netrule.portal_count(soda, dataset, params), dataset)   # the portal sends no length (round 6, step 54)
    return out


def view_meta(dataset: str) -> dict:
    req = urllib.request.Request(f"{HOST}/api/views/{dataset}.json", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        v = json.loads(r.read().decode("utf-8"))
    ts = v.get("rowsUpdatedAt")
    return {"name": v.get("name"), "rows_updated": _dt.datetime.fromtimestamp(ts, _dt.timezone.utc).date().isoformat() if ts else None}


def window() -> tuple[str, str, dict]:
    """(first month, last month, {month: reporting wells}) — the twelve months ending with the latest complete one."""
    rows = soda(H10, {"$select": "formatted_date, count(*) as n", "$where": "formatted_date >= '2015-01-01T00:00:00'",
                      "$group": "formatted_date", "$order": "formatted_date", "$limit": 1000})
    n = {r["formatted_date"][:7]: int(r["n"]) for r in rows}
    months = sorted(n)
    def back(m: str, k: int) -> str:
        y, mo = int(m[:4]), int(m[5:7]) - k
        while mo < 1:
            y, mo = y - 1, mo + 12
        return f"{y:04d}-{mo:02d}"
    done = [m for m in months if back(m, 12) in n and n[m] >= COMPLETE * n[back(m, 12)]]
    if not done:
        raise SystemExit("no complete H-10 month found; nothing is written")
    last = done[-1]
    return back(last, 11), last, {m: n[m] for m in months[-30:]}


def districts_by_county(wells: list) -> tuple[dict, dict]:
    """({county: RRC district}, {county: {district: wells}} where a county's wells name more than one).

    The Commission's districts follow county lines, and its UIC records name each well's district beside an API number
    whose first three digits are the county's code — the Texas FIPS county code. The district a county's wells name
    most is the county's; a county whose wells name two is listed, not resolved."""
    with open(COUNTIES, encoding="utf-8") as fh:
        names = {f["properties"]["fips"][-3:]: f["properties"]["name"] for f in json.load(fh)["features"]}
    seen: dict = {}
    for w in wells:
        api, d = str(w.get("api_no") or "").strip(), str(w.get("district_code") or "").strip().upper()
        if len(api) != 8 or not api.isdigit() or not d:
            continue
        name = names.get(api[:3])
        if name:
            d = d.lstrip("0") or d
            seen.setdefault(name, {})[d] = seen.setdefault(name, {}).get(d, 0) + 1
    out = {c: max(v.items(), key=lambda kv: kv[1])[0] for c, v in seen.items()}
    return dict(sorted(out.items())), {c: v for c, v in sorted(seen.items()) if len(v) > 1}


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else round(f, 1)


def _day(v):
    s = str(v or "").strip()[:10]
    return s if len(s) == 10 and s[4] == "-" else None


def build(out_path: str = OUT) -> dict:
    first, last, counts = window()
    a, b = f"{first}-01T00:00:00", f"{last}-01T00:00:00"
    agg = paged(H10, {"$select": "uic_no, count(*) as months, sum(vol_liq) as bbl, max(inj_press_max) as psi, max(commercial) as com",
                      "$where": f"formatted_date >= '{a}' AND formatted_date <= '{b}'", "$group": "uic_no"}, "uic_no")
    latest = paged(H10, {"$select": "uic_no, max(formatted_date) as latest, max(commercial) as com", "$group": "uic_no"}, "uic_no")
    in_window = {r["uic_no"]: r for r in agg}
    ever = {r["uic_no"]: r for r in latest}
    wells = paged(WELLS, {"$select": ",".join(WELL_FIELDS)}, "uic_number")
    rows, sha, tally = [], hashlib.sha256(), Tally()
    for w in wells:
        u = str(w.get("uic_number") or "").strip()
        if not u:
            continue
        sha.update(json.dumps(w, sort_keys=True).encode("utf-8"))
        try:
            lat, lon = float(w.get("latitude_nad83")), float(w.get("longitude_nad83"))
            tally.add(w.get("latitude_nad83"), w.get("longitude_nad83"))
            if not (25.0 < lat < 37.0 and -107.0 < lon < -93.0):
                lat = lon = None
        except (TypeError, ValueError):
            lat = lon = None
        h, e = in_window.get(u) or {}, ever.get(u) or {}
        com = max(_num(h.get("com")) or 0, _num(e.get("com")) or 0) if (h or e) else None
        rows.append([u, str(w.get("api_no") or "").strip() or None, _num(w.get("uic_type_injection")),
                     1 if w.get("activated_flag") in (True, "true", "True", "1") else 0,
                     _day(w.get("w14_date")), _day(w.get("h1_date")), _day(w.get("w3_plugged_date")), _day(w.get("permit_canceled_date")),
                     _num(w.get("bbl_vol_inj")), _num(w.get("max_liq_inj_pressure")), _num(w.get("top_inj_zone")), _num(w.get("bot_inj_zone")),
                     keep(lat), keep(lon),
                     (1 if com else 0) if com is not None else None,
                     int(h["months"]) if h.get("months") else 0, _num(h.get("bbl")) if h else None, _num(h.get("psi")) if h else None,
                     (e.get("latest") or "")[:7] or None])
    rows.sort(key=lambda r: r[0])
    by_county, split = districts_by_county(wells)
    by_type: dict = {}
    for r in rows:
        by_type[str(r[2])] = by_type.get(str(r[2]), 0) + 1
    meta = {
        "version": "uic-wells-2",
        "positions": "latitude_nad83 and longitude_nad83 as published, to eight decimals at most (round 9, step 80; five before)",
        "decimals_published": tally.meta(),
        "source": "Railroad Commission of Texas — RRC-UIC well location (givw-z9t4) and RRC-UIC H10 Injection Monitoring (qq2j-f2zm), Texas Open Data Portal",
        "source_urls": {"wells": f"{HOST}/resource/{WELLS}.json", "h10": f"{HOST}/resource/{H10}.json"},
        "datasets": {WELLS: view_meta(WELLS), H10: view_meta(H10)},
        "retrieved": _dt.date.today().isoformat(),
        "wells_sha256": sha.hexdigest(),
        "wells": len(rows),
        "located": sum(1 for r in rows if r[12] is not None),
        "by_type": dict(sorted(by_type.items())),
        "type_codes": {str(k): v for k, v in TYPES.items()},
        "type_codes_source": "RRC UIC database manual uia010 (revised May 2024), UIC-TYPE-INJ, new types as of 06/01/95; type 8 is not listed there",
        "h10_window": {"first": first, "last": last, "rule": f"a month is complete when its reporting wells reach {COMPLETE:.0%} of the same month a year earlier; the window is the twelve months ending with the latest complete one",
                       "reporting_wells_by_month": counts},
        "reported_in_window": sum(1 for r in rows if r[15]),
        "rrc_district_by_county": by_county,
        "rrc_district_note": ("the district the county's UIC wells name most, by the API number's county code (the Texas FIPS "
                              "county code); counties whose wells name more than one are listed under rrc_district_split"),
        "rrc_district_split": split,
        "layout": ("wells: [uic no, api no (8 digits, county + unique), type code, permit active (1|0), W-14 date, H-1 date, plugged date, "
                   "canceled date, permitted max liquid bbl/day, permitted max liquid psi, permitted interval top ft, bottom ft, lat, lon "
                   "(NAD83), commercial on any H-10 (1|0|None), months reported in the window, liquid bbl reported in the window, highest "
                   "reported psi in the window, latest month reported (YYYY-MM)]"),
        "not_read": NOT_READ,
        "reported_zero": "a month reported as 0 is a reported zero; a month not reported is absent, never zero",
        "is_not": ("permitted is not injected; a reported volume against a permitted one is a ratio of a report to a permit, never spare "
                   "capacity"),
    }
    store = {"meta": meta, "wells": rows}
    raw = json.dumps(store, separators=(",", ":")).encode("utf-8")
    with gzip.open(out_path + ".tmp", "wb", compresslevel=9) as fh:
        fh.write(raw)
    os.replace(out_path + ".tmp", out_path)
    print(f"{len(rows):,} UIC wells ({meta['located']:,} located; " + ", ".join(f"type {k} {v:,}" for k, v in meta["by_type"].items())
          + f"); H-10 window {first} to {last}, {meta['reported_in_window']:,} reporting → {os.path.relpath(out_path, ROOT)} "
          f"({os.path.getsize(out_path) / 1e6:.1f} MB)")
    return store


if __name__ == "__main__":
    build()
