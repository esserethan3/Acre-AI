"""The brackish band near a tract — TWDB's slightly saline (1,000–2,999 mg/L) and moderately saline (3,000–9,999 mg/L)
classes, where they sit by depth and in which rock — the `brackish_band` site line, read at render time.

    zones        TWDB's salinity zones by depth at BRACS wells within 5 mi (bracs.py over data/water/bracs.json): how many
                 of the wells with a zone ladder show an interval in the band, the nearest such interval with its unit,
                 and where the band's first interval tops across those wells
    measured     the nearest laboratory analysis in the band (aquifergeology.py over data/water/bracs_geology.json), with
                 its date and screened interval
    interpreted  the nearest TDS interpreted from a geophysical log in the band, with its depth, formation and method
    zone         whether the centroid lies inside a designated Brackish Groundwater Production Zone (bgpz.zones_at)

WHY. The brackish-evidence and aquifer-geology rows report the nearest record of any salinity, which reads this band as
simply worse than fresh. The band is a supply in its own right — desalination plants and industrial buyers draw on it,
and water in it sells by the barrel in the oil patch — so the question "where is it and how deep" gets its own answer.
The row says nothing about oil or gas itself, so the developer presentation keeps it (portal/present.py drops any
sentence naming an oil or gas subject).

WHAT IT IS NOT. Every figure belongs to the well named, at the distance given: not water under this parcel, not a
yield, not a supply. A log-interpreted TDS is an interpretation of a physical measurement, never a sample, and the row
says which kind each figure is. Salinity changes with depth and place. Outside the aquifers BRACS has studied the row is
silent — no evidence is not a finding.
"""
from __future__ import annotations

import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aquifergeology                                                      # noqa: E402
import bgpz                                                                # noqa: E402
import bracs                                                               # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

BAND = ("Slightly Saline", "Moderately Saline")
LOW, HIGH = 1000, 9999


def _ft(v) -> str:
    return f"{v:,.0f} ft"


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def _share(k: int, n: int, one: str, many: str) -> str:
    """'18 of 21 analyses within 5 mi fall in the band', or 'the only analysis within 5 mi' when there is one."""
    return f"the only {one} within 5 mi" if n == 1 else f"{k:,} of {n:,} {many} within 5 mi fall in the band"


def _none(n: int, one: str, many: str) -> str:
    """'none of the 21 analyses within 5 mi falls in the band', or 'the one analysis within 5 mi falls outside it'."""
    return (f"the one {one} within 5 mi falls outside the band" if n == 1
            else f"none of the {n:,} {many} within 5 mi falls in the band")


def _span(top, bottom) -> str:
    return f"{top:,.0f}–{bottom:,.0f} ft" if bottom is not None else f"below {top:,.0f} ft"


def zones(lat, lon) -> dict | None:
    """The band in TWDB's zone ladders within 5 mi: {"ladders", "band_wells", "nearest": {"m", "zone"}, "tops"}; None
    without the store or a usable point."""
    hits = bracs.nearby(lat, lon)
    if hits is None:
        return None
    ladders = [h for h in hits if h["well"].get("zones")]
    firsts = []
    for h in ladders:
        band = sorted((z for z in h["well"]["zones"] if z[2] in BAND), key=lambda z: z[0])
        if band:
            firsts.append((h, band[0]))
    return {"ladders": len(ladders), "band_wells": len(firsts),
            "nearest": {"m": firsts[0][0]["m"], "zone": firsts[0][1]} if firsts else None,
            "tops": [z[0] for _h, z in firsts]}


def analyses(lat, lon) -> dict | None:
    """The nearest measured and interpreted TDS in the band within 5 mi, and how many of each are in it."""
    hits = aquifergeology.nearby(lat, lon)
    if hits is None:
        return None
    meas = [(h, r) for h in hits for r in (h.get("measured") or []) if r.get("tds") is not None]
    calc = [(h, r) for h in hits for r in (h.get("calc_tds") or []) if r.get("tds") is not None]
    mb = [(h, r) for h, r in meas if LOW <= r["tds"] <= HIGH]
    cb = [(h, r) for h, r in calc if LOW <= r["tds"] <= HIGH]
    return {"measured": len(meas), "measured_band": len(mb), "interpreted": len(calc), "interpreted_band": len(cb),
            "nearest_measured": mb[0] if mb else None, "nearest_interpreted": cb[0] if cb else None}


def clause(lat, lon, county=None) -> str | None:
    """The brackish_band sentence, or None where no BRACS evidence of any salinity lies within 5 mi."""
    if lat is None or lon is None:
        return None
    z, a = zones(lat, lon), analyses(lat, lon)
    if not (z and z["ladders"]) and not (a and (a["measured"] or a["interpreted"])):
        return None
    cty = str(county).strip() if county and str(county).upper() != "NONE" else None
    where = f" of the centroid{' in ' + cty + ' County' if cty else ''}"
    bits = []
    if z and z["ladders"]:
        if z["band_wells"]:
            nz, m = z["nearest"]["zone"], z["nearest"]["m"]
            unit = f" ({nz[3]})" if len(nz) > 3 and nz[3] else ""
            who = ("the one BRACS well" if z["ladders"] == 1 else f"{z['band_wells']:,} of the {z['ladders']:,} BRACS wells")
            b = (f"{who} with TWDB's salinity zones by depth within 5 mi{where} show{'s' if z['band_wells'] == 1 else ''} an interval in "
                 f"the band — {'at' if z['band_wells'] == 1 else 'the nearest'} {_dist(m)}, {nz[2].lower()} {_span(nz[0], nz[1])}{unit}")
            if len(z["tops"]) > 1:
                b += (f"; across those wells the band's first interval tops at a median {_ft(statistics.median(z['tops']))} "
                      f"({_ft(min(z['tops']))} to {_ft(max(z['tops']))})")
            bits.append(b)
        else:
            bits.append(("the one BRACS well" if z["ladders"] == 1 else f"none of the {z['ladders']:,} BRACS wells")
                        + f" with TWDB's salinity zones by depth within 5 mi{where} "
                        + ("shows no interval in the band" if z["ladders"] == 1 else "shows an interval in the band"))
    if a:
        nm = a["nearest_measured"]
        if nm:
            h, r = nm
            top, bot = r.get("screen_top_ft"), r.get("screen_bot_ft")
            screen = f", screened {top:,.0f}–{bot:,.0f} ft" if top is not None and bot and bot > (top or 0) else ""
            bits.append(f"the nearest laboratory analysis in the band {_dist(h['m'])}: {r['tds']:,.0f} mg/L"
                        + (f" on {r['date']}" if r.get("date") else " (undated)") + screen
                        + f" ({_share(a['measured_band'], a['measured'], 'analysis', 'analyses')})")
        elif a["measured"]:
            bits.append(_none(a["measured"], "laboratory analysis", "laboratory analyses"))
        ni = a["nearest_interpreted"]
        if ni:
            h, r = ni
            bits.append(f"the nearest log-interpreted TDS in the band {_dist(h['m'])}: {r['tds']:,.0f} mg/L"
                        + (f" at {_ft(r['depth_ft'])}" if r.get("depth_ft") is not None else "")
                        + (f" in the {r['formation']}" if r.get("formation") else "")
                        + (f" ({r['method']})" if r.get("method") else "")
                        + f" — interpreted from a geophysical log, not a sample ({_share(a['interpreted_band'], a['interpreted'], 'interpreted figure', 'interpreted figures')})")
        elif a["interpreted"]:
            bits.append(_none(a["interpreted"], "log-interpreted figure", "log-interpreted figures"))
    zs = bgpz.zones_at(lat, lon)
    if zs:
        bits.append("the centroid lies inside the designated Brackish Groundwater Production Zone"
                    + ("s " if len(zs) > 1 else " ")
                    + "; ".join(f"{zz.get('bgpz') or zz.get('geo_unit') or 'unnamed'}"
                                + (f" ({zz['geo_unit']})" if zz.get("geo_unit") and zz.get("bgpz") else "") for zz in zs)
                    + " — a designation, not evidence that water is there and not a permit")
    if not bits:
        return None
    bm, gm = bracs.meta(), aquifergeology.meta()
    return (f"brackish band (TWDB's slightly saline {bracs.class_bounds('Slightly Saline') or '1,000–2,999 mg/L'} and moderately saline "
            f"{bracs.class_bounds('Moderately Saline') or '3,000–9,999 mg/L'} classes): " + "; ".join(bits)
            + f" (TWDB BRACS database, public release {bm.get('release') or 'undated'}; BRACS GIS release read {gm.get('retrieved') or 'undated'}) — "
            "evidence and interpretation at those wells, not water under this parcel, not a yield and not a supply; salinity changes "
            "with depth and place, and a brackish supply is a test well's and a treatment design's question")
