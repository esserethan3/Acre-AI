#!/usr/bin/env python3
"""
build_spc_severe — NOAA Storm Prediction Center severe-weather reports around
Texas (tornado tracks 1950 on, hail and damaging-wind reports 1955 on), pulled
once from SPC's own database files:

    python3 platform/bulk/build_spc_severe.py [--raw DIR]

    data/hazards/spc_severe.json.gz   {"meta": …, "tornado": [[slat, slon, elat, elon, yr, mo, dy, mag, len_mi, wid_yd, inj, fat], …],
                                       "hail": [[lat, lon, yr, mo, dy, size_in], …],
                                       "wind": [[lat, lon, yr, mo, dy, speed_kt, measured], …]}

WHY SPC AND ONLY SPC. The SPC files are the canonical, quality-controlled
tornado, hail and wind record (the "SVRGIS" database); NCEI's Storm Events
database carries overlapping reports of the same storms with different
positions and wording. Reading both would count one storm twice, so this reads
SPC alone and says so.

WHAT A ROW IS. A hail or wind row is one report: a position where hail of the
stated size (inches) or a gust of the stated speed (knots) was observed or
estimated, not the storm's footprint. `measured` is 1 where SPC's magnitude
type says the gust was measured (MG, MS), 0 where estimated (EG, ES), None where
the file does not say (older reports). A tornado row is SPC's whole-track
record (segment 1): start and end points, F/EF rating (-9 = unrated, kept as
None), length in miles and width in yards; a track with no end point keeps its
start only. Rows are selected by POSITION inside a box around Texas plus a
margin, not by the state column, because a tornado that began in Oklahoma is
filed under OK and can still cross a Texas parcel.

WHAT IS LEFT OUT, AND WHY. SPC's loss fields change units across eras
(categories before 1996, dollars after) and are dropped rather than
misread. A report with no position (0.0, 0.0) is dropped and counted in the
meta. Positions are as SPC publishes them (two decimals, about a kilometre);
older reports are known to be less precise, which the report line says.

Public domain (NOAA/NWS). Provenance, file checksums and the observation
period go in the meta.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, io, json, os, ssl, sys, urllib.request, zipfile
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "hazards", "spc_severe.json.gz")
BASE = "https://www.spc.noaa.gov/wcm/data/"
FILES = {"tornado": "1950-2025_actual_tornadoes.csv", "hail": "1955-2025_hail.csv.zip", "wind": "1955-2025_wind.csv.zip"}
PAGE = "https://www.spc.noaa.gov/wcm/"
# Texas spans 25.84-36.50 N, 93.51-106.65 W; a 0.5 degree margin keeps reports and tracks just over the line
BOX = (25.3, -107.2, 37.0, -93.0)
_CA = "/root/.ccr/ca-bundle.crt"


def _fetch(name: str, raw: str | None) -> bytes:
    if raw and os.path.exists(os.path.join(raw, name)):
        with open(os.path.join(raw, name), "rb") as fh:
            return fh.read()
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + name, headers={"User-Agent": "Mozilla/5.0 (acre-spc)"}),
                                        timeout=300, context=ctx) as r:
                return r.read()
        except OSError as e:                                    # bounded retry; the caller keeps the old store on failure
            last = e
    raise SystemExit(f"{name}: {last}")


def _rows(name: str, blob: bytes):
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            inner = [n for n in z.namelist() if n.endswith(".csv")][0]
            text = z.read(inner).decode("utf-8", "replace")
    else:
        text = blob.decode("utf-8", "replace")
    return csv.DictReader(io.StringIO(text))


def _in_box(lat: float, lon: float) -> bool:
    return BOX[0] <= lat <= BOX[2] and BOX[1] <= lon <= BOX[3]


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def build(raw: str | None = None) -> dict:
    out = {"tornado": [], "hail": [], "wind": []}
    meta = {"source": "NOAA/NWS Storm Prediction Center severe weather database (SVRGIS) — public domain",
            "page": PAGE, "files": {}, "retrieved": date.today().isoformat(), "box": BOX,
            "units": {"hail": "inches (hail diameter)", "wind": "knots (gust)", "tornado_len": "miles", "tornado_wid": "yards",
                      "tornado_mag": "F scale to Jan 2007, EF scale after; None = unrated (-9)"},
            "dropped_no_position": {}, "periods": {}}
    for kind, name in FILES.items():
        blob = _fetch(name, raw)
        meta["files"][kind] = {"name": name, "url": BASE + name, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest()}
        nopos = 0
        yrs = []
        for r in _rows(name, blob):
            slat, slon = _f(r.get("slat")), _f(r.get("slon"))
            if not slat or not slon:
                nopos += 1
                continue
            yr, mo, dy = int(r["yr"]), int(r["mo"]), int(r["dy"])
            mag = _f(r.get("mag"))
            if kind == "tornado":
                if str(r.get("sg")) not in ("1",):                # whole-track records only
                    continue
                elat, elon = _f(r.get("elat")), _f(r.get("elon"))
                if not elat or not elon:
                    elat, elon = None, None
                if not (_in_box(slat, slon) or (elat and elon and _in_box(elat, elon))):
                    continue
                out["tornado"].append([round(slat, 3), round(slon, 3), elat and round(elat, 3), elon and round(elon, 3),
                                       yr, mo, dy, None if mag is None or mag < 0 else int(mag),
                                       _f(r.get("len")), _f(r.get("wid")), int(r.get("inj") or 0), int(r.get("fat") or 0)])
            else:
                if not _in_box(slat, slon):
                    continue
                if kind == "hail":
                    out["hail"].append([round(slat, 3), round(slon, 3), yr, mo, dy, mag if mag and mag > 0 else None])
                else:
                    mt = (r.get("mt") or "").strip().upper()
                    measured = 1 if mt in ("MG", "MS") else 0 if mt in ("EG", "ES") else None
                    out["wind"].append([round(slat, 3), round(slon, 3), yr, mo, dy, mag if mag and mag > 0 else None, measured])
            yrs.append(yr)
        meta["dropped_no_position"][kind] = nopos
        meta["periods"][kind] = [min(yrs), max(yrs)] if yrs else None
        meta.setdefault("counts", {})[kind] = len(out[kind])
    return {"meta": meta, **out}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", help="directory already holding the SPC files (read instead of fetching)")
    a = ap.parse_args()
    doc = build(a.raw)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, OUT)                                         # the old store stays until the new one is whole
    m = doc["meta"]
    print(f"SPC severe → {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT) / 1e6:.1f} MB): "
          + ", ".join(f"{k} {m['counts'][k]:,} ({m['periods'][k][0]}–{m['periods'][k][1]})" for k in FILES)
          + f"; dropped without a position {m['dropped_no_position']}")


if __name__ == "__main__":
    main()
