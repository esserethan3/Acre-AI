"""Re-read the brackish band row's laboratory and log-interpreted figures at each golden parcel from TWDB's BRACS GIS
release, apart from the builders (round 6, step 54).

    BRACS_well_locations              each BRACS well's position (BRACS_ID, LATDD, LONGDD; the owner column is not read)
    BRACS_measured_water_quality      laboratory analyses: the date, the screened interval and TDS
    BRACS_water_quality_calculations  TDS interpreted from geophysical logs: depth, formation, method and TDS

Within 5 mi of the centroid, by each well's position: how many analyses and interpreted figures there are, how many fall
in TWDB's 1,000–9,999 mg/L band, and the nearest in the band. The row's other part, TWDB's salinity zones by depth, comes
from the BRACS Access database's tblWell_Geology, which brackish_zones_check.py reads through mdbtools (round 7, step 64).

    python3 platform/qa/brackish_check.py platform/etl/golden/oilfield_parcels.json data/water/raw/bracs_gis OUT.json
"""
import io
import os
import sys
import zipfile
from typing import cast

import shapefile

import qa_common as qa

LOW, HIGH = 1000, 9999


def layer(folder: str, name: str, cols: tuple) -> list[dict]:
    z = zipfile.ZipFile(os.path.join(folder, f"{name}.zip"))
    dbf = next(n for n in z.namelist() if n.lower().endswith(".dbf"))
    r = shapefile.Reader(dbf=io.BytesIO(z.read(dbf)))
    names = [f[0] for f in r.fields[1:]]
    ix = [names.index(c) for c in cols]
    return [dict(zip(cols, (rec[i] for i in ix))) for rec in r.iterRecords() if rec is not None]   # None only with deleted_as_None


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / qa.MILE:,.1f} mi"


def share(k: int, n: int, one: str, many: str) -> str:
    return f"the only {one} within 5 mi" if n == 1 else f"{k:,} of {n:,} {many} within 5 mi fall in the band"


def none(n: int, one: str, many: str) -> str:
    return f"the one {one} within 5 mi falls outside the band" if n == 1 else f"none of the {n:,} {many} within 5 mi falls in the band"


def main() -> int:
    folder = sys.argv[2]
    wells = {r["BRACS_ID"]: (num(r["LATDD"]), num(r["LONGDD"])) for r in layer(folder, "BRACS_well_locations", ("BRACS_ID", "LATDD", "LONGDD"))}
    meas, calc = {}, {}
    for r in layer(folder, "BRACS_measured_water_quality", ("BRACS_ID", "yy_date", "mm_date", "dd_date", "SCREEN_TOP", "SCREEN_BOT", "TDS_mgL")):
        meas.setdefault(r["BRACS_ID"], []).append(r)
    for r in layer(folder, "BRACS_water_quality_calculations", ("BRACS_ID", "FORMATION", "DEPTH_FT", "TDS_METHOD", "TDS")):
        calc.setdefault(r["BRACS_ID"], []).append(r)
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        near = sorted((qa.hav(lat, lon, la, cast(float, lo)), i) for i, (la, lo) in wells.items() if la is not None and abs(la - lat) < 0.1 and abs(lo - lon) < 0.1)
        near = [(d, i) for d, i in near if d <= 5 * qa.MILE]
        m_all = [(d, r) for d, i in near for r in meas.get(i, []) if num(r["TDS_mgL"]) is not None]
        c_all = [(d, r) for d, i in near for r in calc.get(i, []) if num(r["TDS"]) is not None]
        m_band = [(d, r) for d, r in m_all if LOW <= cast(float, num(r["TDS_mgL"])) <= HIGH]
        c_band = [(d, r) for d, r in c_all if LOW <= cast(float, num(r["TDS"])) <= HIGH]
        ph = []
        if m_band:
            d, r = m_band[0]
            y, mo, dd = (int(num(r[k]) or 0) for k in ("yy_date", "mm_date", "dd_date"))
            when = f" on {y:04d}-{mo:02d}-{dd:02d}" if y and mo and dd else " (undated)"
            top, bot = num(r["SCREEN_TOP"]), num(r["SCREEN_BOT"])
            screen = f", screened {top:,.0f}–{bot:,.0f} ft" if top is not None and bot and bot > (top or 0) else ""
            ph.append(f"the nearest laboratory analysis in the band {dist(d)}: {num(r['TDS_mgL']):,.0f} mg/L{when}{screen} "
                      f"({share(len(m_band), len(m_all), 'analysis', 'analyses')})")
        elif m_all:
            ph.append(none(len(m_all), "laboratory analysis", "laboratory analyses"))
        if c_band:
            d, r = c_band[0]
            dep = num(r["DEPTH_FT"])
            ph.append(f"the nearest log-interpreted TDS in the band {dist(d)}: {num(r['TDS']):,.0f} mg/L" + (f" at {dep:,.0f} ft" if dep is not None else "")
                      + (f" in the {r['FORMATION'].strip()}" if (r["FORMATION"] or "").strip() else "") + (f" ({r['TDS_METHOD'].strip()})" if (r["TDS_METHOD"] or "").strip() else "")
                      + f" — interpreted from a geophysical log, not a sample ({share(len(c_band), len(c_all), 'interpreted figure', 'interpreted figures')})")
        elif c_all:
            ph.append(none(len(c_all), "log-interpreted figure", "log-interpreted figures"))
        line = p["lines"].get("brackish_band")
        res = qa.compare(name, "brackish_band", line, ph) if ph else {"parcel": name, "row": "brackish_band", "agrees": True,
                                                                      "note": "no laboratory or interpreted figure within 5 mi; the zone part is not re-read here"}
        results.append({**res, "zones": "not re-read here (BRACS Access database)"})
    return qa.report(results, sys.argv[3])


if __name__ == "__main__":
    sys.exit(main())
