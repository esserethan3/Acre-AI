"""Injection and disposal wells round a property, from the Commission's UIC records held in
data/water/uic_wells.json.gz (built by platform/bulk/build_uic.py from the RRC-UIC well location and H-10 injection
monitoring datasets). For each well: its UIC and API numbers, its type, its permit's dates, the permitted injection
interval, rate and pressure, and what its H-10 reports carried in the store's twelve-month window, in the scene's
frame. Numbers only: the store reads no operator, lease or field name, nor their numbers (its meta's not_read).

What it is not, said with every answer: a permitted interval, rate and pressure are a permit's, not what was
injected; a reported volume against a permitted one is a ratio of a report to a permit, never spare capacity. The
interval hangs below the scene's ground (the wells' median filed elevation), because the injection well's own ground
elevation is not held. The unit an interval's top and bottom lie in is read against the scene's interpolated
formation tops (formations.bench_at): an inference, never a log pick. Nearness proves nothing about connection, well
integrity or contamination.
"""

from __future__ import annotations

import functools
import gzip
import json
import math
import os

from . import formations as F, geodesy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = os.path.join(ROOT, "data", "water", "uic_wells.json.gz")
COLS = ("uic", "api8", "type", "active", "w14", "h1", "plugged", "canceled", "max_bbl_day", "max_psi", "top_ft",
        "bottom_ft", "lat", "lon", "commercial", "months", "bbl", "max_psi_reported", "latest")
DISPOSAL = ("1", "2")
IS_NOT = ("a permitted interval, rate and pressure are a permit's, not what was injected; a reported volume against a "
          "permitted one is a ratio of a report to a permit, never spare capacity. The interval is drawn below the "
          "scene's ground (the wells' median filed elevation): the injection well's own ground is not held. Nearness "
          "proves nothing about connection, well integrity or contamination")


@functools.lru_cache(maxsize=2)
def _store(path: str = PATH) -> tuple:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    return d["meta"], d["wells"]


def _api(a8) -> str | None:
    """An API number from the store's eight digits; five noughts after the county code are the store's blank."""
    s = "".join(ch for ch in str(a8 or "") if ch.isdigit())
    return f"42-{s[:3]}-{s[3:]}" if len(s) == 8 and int(s[3:]) > 0 else None


def _flag(v):
    return None if v is None else bool(v)


def near(lat0: float, lon0: float, half_ft: float, ground_ft: float | None = None, surfaces: dict | None = None,
         path: str = PATH) -> dict:
    """The UIC wells inside a square of half_ft each way of the frame's origin, nearest first. With the scene's
    ground and surfaces, each permitted interval's top and bottom are read against the interpolated tops."""
    meta, rows = _store(path)
    fr = geodesy.Frame(lat0, lon0)
    dlat = half_ft * 0.3048 / 110574.0 * 1.1
    dlon = half_ft * 0.3048 / (111320.0 * math.cos(math.radians(lat0))) * 1.1
    types = meta.get("type_codes") or {}
    out = []
    for r in rows:
        d = dict(zip(COLS, r))
        lat, lon = d["lat"], d["lon"]
        if lat is None or lon is None or abs(lat - lat0) > dlat or abs(lon - lon0) > dlon:
            continue
        x, y = fr.to_local(float(lon), float(lat))
        if abs(x) > half_ft or abs(y) > half_ft:
            continue
        top, bot = d["top_ft"], d["bottom_ft"]
        interval, aside = None, None
        if top is None or bot is None:
            aside = "no permitted interval on file"
        elif not 0 < top <= bot:
            aside = (f"the permitted interval is stated upside down or at nought ({top} to {bot} ft): set aside, "
                     "not drawn")
        else:
            interval = {"top_ft": top, "bottom_ft": bot}
            if ground_ft is not None and surfaces:
                interval["unit_at_top"] = F.bench_at(float(ground_ft) - top, x, y, surfaces)
                interval["unit_at_bottom"] = F.bench_at(float(ground_ft) - bot, x, y, surfaces)
        t = str(d["type"]) if d["type"] is not None else None
        out.append({
            "uic": str(d["uic"]), "api": _api(d["api8"]), "type": t, "type_label": types.get(t or ""),
            "active": _flag(d["active"]), "commercial": _flag(d["commercial"]),
            "dates": {"w14": d["w14"], "h1": d["h1"], "plugged": d["plugged"], "canceled": d["canceled"]},
            "permitted": {"max_bbl_day": d["max_bbl_day"], "max_psi": d["max_psi"]},
            "interval": interval, "interval_set_aside": aside,
            "reported": {"months": d["months"], "bbl": d["bbl"], "max_psi": d["max_psi_reported"],
                         "latest": d["latest"]},
            "lat": lat, "lon": lon, "x": round(x, 1), "y": round(y, 1), "distance_ft": round(math.hypot(x, y)),
        })
    out.sort(key=lambda w: w["distance_ft"])
    win = meta.get("h10_window") or {}
    return {
        "wells": out,
        "counts": {"wells": len(out), "with_interval": sum(1 for w in out if w["interval"]),
                   "interval_set_aside": sum(1 for w in out if w["interval_set_aside"]),
                   "disposal": sum(1 for w in out if w["type"] in DISPOSAL),
                   "recovery": sum(1 for w in out if w["type"] == "3"),
                   "other": sum(1 for w in out if w["type"] not in DISPOSAL + ("3",))},
        "window": {"first": win.get("first"), "last": win.get("last")},
        "source": "the Railroad Commission's UIC well locations and H-10 injection monitoring, as held "
                  "(data/water/uic_wells.json.gz)",
        "not_read": meta.get("not_read") or [],
        "is_not": IS_NOT,
        "unit_basis": "an interval's top and bottom read against the formation tops filed nearby, interpolated "
                      "here: an inference, not a log pick",
    }
