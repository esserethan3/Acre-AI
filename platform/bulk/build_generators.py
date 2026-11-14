#!/usr/bin/env python3
"""
build_generators — every power plant in Texas with its capacity, fuel and
dates, the layer energy_bulk.py reads locally, from the EIA-860 annual
generator survey:

    python3 platform/bulk/build_generators.py            # from the zip on disk
    python3 platform/bulk/build_generators.py --fetch    # pull it first

    data/eia/eia860<YEAR>.zip                  EIA-860 (annual), the Plant and
                                               Generator workbooks inside it
    data/eia/plants_tx.geojson                 one point per Texas plant with a
                                               coordinate: operable nameplate MW,
                                               the technology carrying most of it,
                                               the fuel groups, the first operating
                                               year, the earliest planned retirement,
                                               and proposed MW not yet built
    data/eia/plants_tx.meta.json               provenance and the caveats

What it is: the federal survey every generator of a megawatt or more
answers, so a plant here is a plant that exists (operable) or one a utility
has told EIA it is building (proposed), with the coordinate EIA publishes.
Nameplate is the machine's rating, not what it runs at; a planned retirement
year is the owner's stated plan, which changes. A plant next door says a
transmission connection exists there — not that any of it is for sale.
"""
from __future__ import annotations
import argparse, collections, datetime, glob, io, json, os, re, urllib.request, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EIA = os.path.join(ROOT, "data", "eia")
OUT = os.path.join(EIA, "plants_tx.geojson")
META = os.path.join(EIA, "plants_tx.meta.json")
URL = "https://www.eia.gov/electricity/data/eia860/xls/eia860{year}.zip"
UA = {"User-Agent": "Mozilla/5.0 (acre-power)"}
FUEL_GROUP = {"Natural Gas": "gas", "Solar Photovoltaic": "solar", "Onshore Wind Turbine": "wind", "Batteries": "battery",
              "Conventional Steam Coal": "coal", "Nuclear": "nuclear", "Conventional Hydroelectric": "hydro",
              "Petroleum Liquids": "oil", "Landfill Gas": "biomass", "Wood/Wood Waste Biomass": "biomass",
              "Other Waste Biomass": "biomass", "Municipal Solid Waste": "biomass", "Geothermal": "geothermal"}


def fetch(year: int, dest_dir: str = EIA) -> str:
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, f"eia860{year}.zip")
    with urllib.request.urlopen(urllib.request.Request(URL.format(year=year), headers=UA), timeout=600) as r, open(dest, "wb") as fh:
        while chunk := r.read(1 << 20):
            fh.write(chunk)
    print(f"  {os.path.basename(dest)} ({os.path.getsize(dest) / 1e6:.1f} MB)")
    return dest


def newest_zip(dest_dir: str = EIA) -> str | None:
    files = sorted(glob.glob(os.path.join(dest_dir, "eia860*.zip")))
    return files[-1] if files else None


def group_of(technology: str) -> str:
    t = str(technology or "")
    if t in FUEL_GROUP:
        return FUEL_GROUP[t]
    tl = t.lower()
    for key, group in (("gas", "gas"), ("solar", "solar"), ("wind", "wind"), ("batter", "battery"), ("coal", "coal"),
                       ("nuclear", "nuclear"), ("hydro", "hydro"), ("petroleum", "oil"), ("biomass", "biomass"), ("storage", "battery")):
        if key in tl:
            return group
    return "other"


def _sheet_rows(wb, sheet: str, header_row: int = 2) -> list:
    ws = wb[sheet]
    rows = list(ws.iter_rows(values_only=True))
    hdr = [str(c).strip() if c is not None else "" for c in rows[header_row - 1]]
    col = {name: i for i, name in enumerate(hdr) if name}
    return [{name: r[i] for name, i in col.items()} for r in rows[header_row:] if r and any(c is not None for c in r)]


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def build(zip_path: str | None = None) -> dict:
    import openpyxl
    zip_path = zip_path or newest_zip()
    if not zip_path:
        raise SystemExit("no EIA-860 zip on disk — run with --fetch")
    z = zipfile.ZipFile(zip_path)
    plant_file = next(n for n in z.namelist() if n.startswith("2___Plant"))
    gen_file = next(n for n in z.namelist() if n.startswith("3_1_Generator"))
    ym = re.search(r"Y(\d{4})", plant_file)
    if ym is None:
        raise RuntimeError(f"{plant_file}: EIA's plant file names no year; nothing is written")
    year = ym.group(1)
    wbp = openpyxl.load_workbook(io.BytesIO(z.read(plant_file)), read_only=True)
    plants = {r["Plant Code"]: r for r in _sheet_rows(wbp, wbp.sheetnames[0]) if r.get("State") == "TX"}
    wbg = openpyxl.load_workbook(io.BytesIO(z.read(gen_file)), read_only=True)
    agg: collections.defaultdict = collections.defaultdict(lambda: {"mw": 0.0, "tech_mw": collections.defaultdict(float), "op_years": [], "retire": [],
                                                 "proposed_mw": 0.0, "proposed_tech": collections.defaultdict(float), "n": 0})
    for r in _sheet_rows(wbg, "Operable"):
        if r.get("State") != "TX":
            continue
        a = agg[r["Plant Code"]]
        mw = _num(r.get("Nameplate Capacity (MW)")) or 0.0
        a["mw"] += mw; a["n"] += 1
        a["tech_mw"][group_of(r.get("Technology"))] += mw
        y = _int(r.get("Operating Year"))
        if y:
            a["op_years"].append(y)
        ry = _int(r.get("Planned Retirement Year"))
        if ry:
            a["retire"].append(ry)
    if "Proposed" in wbg.sheetnames:
        for r in _sheet_rows(wbg, "Proposed"):
            if r.get("State") != "TX":
                continue
            a = agg[r["Plant Code"]]
            mw = _num(r.get("Nameplate Capacity (MW)")) or 0.0
            a["proposed_mw"] += mw
            a["proposed_tech"][group_of(r.get("Technology"))] += mw
    feats, skipped = [], 0
    for code, a in agg.items():
        p = plants.get(code)
        lat, lon = (_num(p.get("Latitude")), _num(p.get("Longitude"))) if p else (None, None)
        if p is None or lat is None or lon is None or not (25 < lat < 37 and -107 < lon < -93):
            skipped += 1
            continue
        techs = sorted(a["tech_mw"].items(), key=lambda kv: -kv[1])
        props = {"CODE": code, "NAME": str(p.get("Plant Name") or "").strip(), "COUNTY": str(p.get("County") or "").strip(),
                 "MW": round(a["mw"], 1), "N": a["n"], "TECH": techs[0][0] if techs and techs[0][1] > 0 else None,
                 "TECHS": {k: round(v, 1) for k, v in techs if v > 0},
                 "SINCE": min(a["op_years"]) if a["op_years"] else None,
                 "RETIRE": min(a["retire"]) if a["retire"] else None,
                 "PROPOSED_MW": round(a["proposed_mw"], 1) if a["proposed_mw"] else None,
                 "PROPOSED_TECH": (sorted(a["proposed_tech"].items(), key=lambda kv: -kv[1])[0][0] if a["proposed_tech"] else None),
                 "BA": str(p.get("Balancing Authority Code") or "").strip() or None}
        feats.append({"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": [round(lon, 5), round(lat, 5)]}})
    os.makedirs(EIA, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    total = sum(f["properties"]["MW"] for f in feats)
    meta = {"source": f"EIA-860 {year} (Plant and Generator schedules), U.S. Energy Information Administration",
            "licence": "public domain (U.S. federal government work)", "as_of": f"{year}-12-31",
            "retrieved": datetime.date.today().isoformat(), "plants": len(feats), "operable_mw": round(total),
            "proposed_mw": round(sum(f["properties"]["PROPOSED_MW"] or 0 for f in feats)), "skipped_no_coordinate": skipped,
            "unit": "one point per plant at EIA's coordinate; nameplate megawatts, not output; a planned retirement is the owner's stated plan",
            "not_in_it": "generators under 1 MW; anything filed after the survey year"}
    with open(META, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"  {len(feats):,} Texas plants, {total:,.0f} MW operable, {meta['proposed_mw']:,} MW proposed ({skipped} without a coordinate) -> {os.path.relpath(OUT, ROOT)}")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", type=int, metavar="YEAR", help="download this survey year's zip first")
    a = ap.parse_args()
    build(fetch(a.fetch) if a.fetch else None)


if __name__ == "__main__":
    main()
