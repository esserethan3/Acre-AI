#!/usr/bin/env python3
"""A district's own groundwater-quality monitoring network, sampled by the
District and published as a public layer → data/water/district_water_quality.json

    python3 platform/bulk/build_district_water_quality.py [--only pgcd]

Panhandle GCD's Public Map feature service (the same public service its
observation-well network was read from) carries a "District Water Quality
Monitoring Network" layer: 305 wells the District samples on a two-year
cycle, with nitrate, fluoride, chloride, iron, sulfate and total dissolved
solids for the 2021–2022, 2023–2024 and 2025–2026 rounds, the District's own
groundwater-quality index (GWQI) word for the latest round, the monitoring
code (WQ1 / WQ2) and the last field-visit date. Well numbers are TWDB state
well numbers with the leading zero dropped (zero-padded here to seven).

The layer states no unit. The six constituents are the ones TWDB's GWDB and
the District's own reports give in milligrams per litre, and the values sit
in that range (TDS in the hundreds to low thousands; nitrate as a few mg/L);
the store records the unit as IMPLIED, not stated. A printed 0 (iron, most
often) may be a non-detect or a zero and is kept as printed with that note; a
blank cell is no sample in that round, never a zero. A round is a two-year
window: the sample's own date is not on the layer beyond the last visit.

WHAT IT IS NOT. One sample per well per round, at the District's wells — not
the water under any parcel, not a drinking-water finding (no standard is
applied here; the GWQI is the District's own word), and never a supply.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from statistics import median

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "district_water_quality.json")
UA = "acre-ai water research (urllib; district water-quality networks)"
PGCD = "https://services6.arcgis.com/ChPzgnxamp2bOR3G/arcgis/rest/services/Panhandle_GCD_Public_Map_08_12_2026_v2_WFL1/FeatureServer"
CONSTITUENTS = {"Nitrate": "nitrate", "Fluoride": "fluoride", "Chloride": "chloride", "Iron": "iron", "Sulfate": "sulfate", "TDS": "tds"}
ROUNDS = {"F2021_2022": "2021-2022", "F2023_2024": "2023-2024", "F2025_2026": "2025-2026"}
SOURCES = {"pgcd": {"district": "Panhandle Groundwater Conservation District", "layer": f"{PGCD}/65",
                    "published_as": "Panhandle GCD Public Map (public feature service, layer 'District Water Quality Monitoring Network')"}}


def _get(url: str, params: dict | None = None, tries: int = 5) -> dict:
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def _num(v):
    if v in (None, "", " "):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def pgcd(spec: dict) -> tuple[list[dict], dict]:
    layer = spec["layer"]
    info = _get(layer, {"f": "json"})
    expected = _get(f"{layer}/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    page = min(int(info.get("maxRecordCount") or 1000), 2000)
    off, feats = 0, []
    while True:
        d = _get(f"{layer}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": 4326, "resultOffset": off, "resultRecordCount": page, "f": "json"})
        if "error" in d:
            raise SystemExit(f"{layer}: {d['error']}")
        got = d.get("features") or []
        feats.extend(got)
        if len(got) < page and not d.get("exceededTransferLimit"):
            break
        off += len(got)
        time.sleep(0.4)
    if len(feats) != expected:
        raise SystemExit(f"{layer}: service counts {expected}, {len(feats)} rows read — refused")
    rows, zeros, samples = [], Counter(), Counter()
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        n = a.get("Well_Number")
        swn = str(int(n)).zfill(7) if n else None
        rounds = {}
        for src, label in ROUNDS.items():
            vals = {}
            for c, key in CONSTITUENTS.items():
                v = _num(a.get(f"{src}_{c}"))
                if v is None:
                    continue
                vals[f"{key}_mg_l"] = v
                if v == 0:
                    zeros[key] += 1
            if vals:
                rounds[label] = vals
                samples[label] += 1
        visit = a.get("Last_Field_Visit_Date")
        rows.append({"district": spec["district"], "state_well_number": swn,
                     "lat": round(g["y"], 6) if g.get("y") is not None else _num(a.get("Well_Latitude")),
                     "lon": round(g["x"], 6) if g.get("x") is not None else _num(a.get("Well_Longitude")),
                     "monitoring_code": a.get("Well_Monitoring_Code_Code"), "aquifer": (a.get("Well_Aquifer") or "").replace(" Formation", "").replace(" Group", "") or None,
                     "aquifer_as_printed": a.get("Well_Aquifer"), "county": a.get("Well_County"), "rounds": rounds,
                     "gwqi_2025_2026": a.get("F2025_2026_GWQI"),
                     "last_field_visit": _dt.datetime.fromtimestamp(visit / 1000, _dt.timezone.utc).date().isoformat() if visit else None})
    edit = (info.get("editingInfo") or {}).get("dataLastEditDate")
    meta = {"district": spec["district"], "layer": layer, "published_as": spec["published_as"], "service_count": expected, "wells": len(rows),
            "rounds": list(ROUNDS.values()), "constituents": list(CONSTITUENTS.values()), "wells_sampled_by_round": dict(samples),
            "printed_zeros_by_constituent": dict(zeros.most_common()),
            "unit": "IMPLIED mg/L — the layer states no unit; these six constituents are the ones TWDB's GWDB and the District's reports give in milligrams per litre and the values sit in that range",
            "gwqi": "the District's own groundwater-quality index word for the 2025–2026 round (Excellent / Good / Poor / Very Poor / Unsuitable, or Undetermined where not yet sampled); its scale is the District's and no drinking-water standard is applied here",
            "well_numbers": "TWDB state well numbers served with the leading zero dropped, zero-padded to seven here",
            "data_last_edited": _dt.datetime.fromtimestamp(edit / 1000, _dt.timezone.utc).date().isoformat() if edit else None,
            "dropped_fields": ["OBJECTID"], "retrieved": _dt.date.today().isoformat()}
    return rows, meta


READERS = {"pgcd": pgcd}


def rollups(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        for scope, key in (("county", r.get("county")), ("aquifer", r.get("aquifer"))):
            if key:
                groups.setdefault((r["district"], scope, key), []).append(r)
    out = []
    for (d, scope, key), ws in groups.items():
        latest = [w["rounds"]["2025-2026"] for w in ws if "2025-2026" in w["rounds"]]
        tds = [x["tds_mg_l"] for x in latest if x.get("tds_mg_l") is not None]
        no3 = [x["nitrate_mg_l"] for x in latest if x.get("nitrate_mg_l") is not None]
        out.append({"district": d, "scope": scope, "name": key, "wells": len(ws), "wells_sampled_2025_2026": len(latest),
                    "median_tds_mg_l_2025_2026": round(median(tds), 0) if tds else None, "wells_tds_over_1000_2025_2026": sum(1 for v in tds if v > 1000),
                    "median_nitrate_mg_l_2025_2026": round(median(no3), 2) if no3 else None, "wells_nitrate_over_10_2025_2026": sum(1 for v in no3 if v > 10),
                    "gwqi_2025_2026": dict(Counter(w.get("gwqi_2025_2026") or "(blank)" for w in ws).most_common())})
    out.sort(key=lambda g: (g["district"], g["scope"], g["name"]))
    return out


def build(only: str | None = None) -> dict:
    held_rows, held_sources = [], {}
    if only and os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            prev = json.load(fh)
        held_rows = [r for r in prev.get("wells") or [] if r["district"] != SOURCES[only]["district"]]
        held_sources = {k: v for k, v in (prev.get("meta") or {}).get("sources", {}).items() if k != only}
    rows, sources = list(held_rows), dict(held_sources)
    for key, spec in SOURCES.items():
        if only and key != only:
            continue
        got, m = READERS[key](spec)
        rows.extend(got)
        sources[key] = m
        print(f"{spec['district']}: {len(got)} wells (service count {m['service_count']}), sampled by round {m['wells_sampled_by_round']}", flush=True)
    rows.sort(key=lambda r: (r["district"], r.get("county") or "", r.get("state_well_number") or ""))
    roll = rollups(rows)
    return {"meta": {"version": "district-water-quality-1", "built": _dt.date.today().isoformat(), "retrieved": _dt.date.today().isoformat(),
                     "districts": sorted({r["district"] for r in rows}), "wells": len(rows),
                     "samples": sum(len(r["rounds"]) for r in rows), "rollups": len(roll), "sources": sources,
                     "is_not": "one sample per well per two-year round at the District's own monitoring wells — not the water under any parcel, not a drinking-water finding (no standard is applied here; the GWQI is the District's own word) and never a supply; a blank round is no sample, never a zero",
                     "retention": "the layer carries no owner, address or permit field; the service OBJECTID is dropped; state well numbers are TWDB's public keys",
                     "access": "a public feature service read without login; rows checked against the service's own count; a refresh of one district keeps the others"},
            "wells": rows, "rollups": roll}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(SOURCES))
    a = ap.parse_args(argv)
    doc = build(a.only)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, OUT)
    print(f"wrote {OUT}: {doc['meta']['wells']} wells, {doc['meta']['samples']} well-rounds, {doc['meta']['rollups']} roll-ups")
    return 0


if __name__ == "__main__":
    sys.exit(main())
