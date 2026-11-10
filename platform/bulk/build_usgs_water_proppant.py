#!/usr/bin/env python3
"""USGS's water and proppant assessments of Texas assessment units → data/water/usgs_water_proppant.json

    python3 platform/bulk/build_usgs_water_proppant.py [--fetch]

WHAT. Building on its geology-based assessments of undiscovered, technically recoverable oil and gas, USGS estimates what
developing the rest of a continuous assessment unit would take: the water for drilling and cement, the water and the
proppant for hydraulic fracturing, and the formation water that would come up with the oil and gas, each a distribution
(F95, a 95 percent chance of at least that much, to F5, and the mean). It has done so for five units reaching Texas:

    Eagle Ford Group   four units (the Eagle Ford Marl and the Submarine Plateau-Karnes Trough, each oil and gas): the
                       2019 assessment on the 2018 petroleum assessment, Fact Sheet 2020-3037, version 1.1 of March 2022
    Haynesville        the Haynesville Sabine Uplift Continuous Gas unit of East Texas and northwest Louisiana: the 2024
                       assessment, Fact Sheet 2025-3053 (January 2026) and its data release (Gardner, 2026,
                       doi:10.5066/P1UCE8FT)

For each unit the store keeps those quantities, the inputs the fact sheet gives (water per well, the proppant-to-water
ratio, the long-term produced water ratio), the wells drilled in it in the years before the assessment, the water
produced with oil and gas and the water withdrawn and used in the unit's map area as USGS tabulates them, the undiscovered
resource with the water, proppant and formation water per unit of it, and the share of the unit's area inside Texas.

NOT ASSESSED. USGS has assessed no Permian Basin unit for water and proppant: its Permian fact sheet (2021-3053) estimates
the water used in developing the basin's continuous oil and gas from 2010 to 2019 instead. Nor the Eagle Ford's three
Cenomanian-Turonian units, where it found drilling too sparse to show a pattern. The store says so.

READ. The Eagle Ford's figures are read from the fact sheet's own text (pdftotext -layout), table by table, each unit's row
by its name; every quantity's four unit means must add to the table's total within rounding, or nothing is written. The
Haynesville's are read from the data release's results and input tables (their MD5 checked against ScienceBase's listing)
and must equal the fact sheet's table 2, which is read the same way. --fetch downloads the documents to
data/water/raw/usgs_wp/ (gitignored) under the network rule (netrule.py: a 403 or 407 is not retried), keeping each one's
sha256 and length; without --fetch the build reads those held there.

WHAT IT IS NOT. An estimate for a parcel, or a forecast: it is USGS's estimate for developing all of a unit's undiscovered,
technically recoverable oil and gas, at a rate and over years it does not forecast. Not a demand anyone has filed, a
permit or a water right. Flowback water is not assessed (USGS: too little monthly water data).
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "usgs_water_proppant.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "usgs_wp")
UA = "ACRE AI (oilfield water: USGS water and proppant assessments)"
SB_ITEM = "https://www.sciencebase.gov/catalog/item/{}?format=json"
GAL_PER_ACRE_FOOT = 325_851.4

EF_FS = ("https://pubs.usgs.gov/fs/2020/3037/fs20203037.pdf", "fs20203037.pdf",
         "Gianoutsos, N.J., Haines, S.S., Varela, B.A., and others, 2020, Assessment of water and proppant quantities "
         "associated with petroleum production from the Eagle Ford Group, Gulf Coast, Texas, 2019 (ver. 1.1, March 2022): "
         "U.S. Geological Survey Fact Sheet 2020-3037, https://doi.org/10.3133/fs20203037")
HV_FS = ("https://pubs.usgs.gov/fs/2025/3053/fs20253053.pdf", "fs20253053.pdf",
         "Gardner, R., Flaum, J.A., Haines, S.S., and others, 2026, Assessment of water and proppant quantities associated "
         "with hydrocarbon production from the Haynesville Formation within the onshore United States and State waters of "
         "the Gulf Coast Basin, 2024: U.S. Geological Survey Fact Sheet 2025-3053, https://doi.org/10.3133/fs20253053")
HV_ITEM = ("693ae3b4d4be0227fbb5809e",
           "Gardner, R., 2026, USGS National and Global Oil and Gas Assessment Project-Gulf Coast Mesozoic Province, "
           "Haynesville Formation Water and Proppant Assessment: Assessment Input Tables and Fact Sheet Data Tables: U.S. "
           "Geological Survey data release, https://doi.org/10.5066/P1UCE8FT")
HV_RESULTS = "Tbl_Results_Haynesville_Water_Proppant_Sabine_Continuous.csv"
HV_INPUTS = "Tbl_Input_Haynesville_Water_Proppant_Sabine_Continuous.csv"
PERMIAN_FS = ("https://pubs.usgs.gov/fs/2021/3053/fs20213053.pdf",
              "Valder, J.F., McShane, R.R., Thamke, J.N., and others, 2021, Estimates of water use associated with "
              "continuous oil and gas development in the Permian Basin, Texas and New Mexico, 2010-19: U.S. Geological "
              "Survey Fact Sheet 2021-3053, https://doi.org/10.3133/fs20213053")

# The Eagle Ford units the fact sheet assessed, by USGS code (the codes of data/overlays/eagleford_aus.geojson).
EF_UNITS = {"50490173": ("Eagle Ford Marl Continuous Oil", "oil"),
            "50490174": ("Eagle Ford Marl Continuous Gas", "gas"),
            "50490175": ("Submarine Plateau-Karnes Trough Continuous Oil", "oil"),
            "50490176": ("Submarine Plateau-Karnes Trough Continuous Gas", "gas")}
HV_CODE = "50490161"
QUANTITIES = (("water_drilling_mgal", "Water for drilling"), ("water_frac_mgal", "Water for hydraulic fracturing"),
              ("proppant_kton", "Proppant for hydraulic fracturing"), ("flowback_mgal", "Flowback water"),
              ("formation_water_mgal", "Produced formation water"))
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _key(name: str) -> str:
    """A unit's name for matching: letters only, lower case ('Submarine Plateau - Karnes Trough' = '...Plateau-Karnes...')."""
    return re.sub(r"[^a-z]", "", name.lower())


def _num(s: str) -> float:
    v = float(s.replace(",", ""))
    return int(v) if v == int(v) and "." not in s else v


def _get(url: str) -> bytes:
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=180) as r:
            body = r.read()
            n = r.headers.get("Content-Length")
            if n is not None and len(body) != int(n):
                raise ValueError(f"{len(body):,} bytes of the {int(n):,} stated")
            return body
    return netrule.retry(once, url)


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fetch(raw: str = RAW) -> None:
    """The two fact sheets and the Haynesville release's two tables, each written as served."""
    os.makedirs(raw, exist_ok=True)
    for url, name, _c in (EF_FS, HV_FS):
        _write(os.path.join(raw, name), _get(url))
    item = json.loads(_get(SB_ITEM.format(HV_ITEM[0])).decode("utf-8"))
    files = {f.get("name"): f for f in item.get("files") or []}
    for name in (HV_RESULTS, HV_INPUTS):
        f = files.get(name)
        if f is None:
            raise SystemExit(f"ScienceBase item {HV_ITEM[0]} no longer lists {name}; nothing is written")
        body = _get(f.get("publishedS3Uri") or f["url"])
        want = (f.get("checksum") or {}).get("value")
        if want and hashlib.md5(body).hexdigest() != want:
            raise SystemExit(f"{name}: its MD5 is not the one ScienceBase lists; nothing is written")
        _write(os.path.join(raw, name), body)


def _write(path: str, body: bytes) -> None:
    with open(path + ".part", "wb") as fh:
        fh.write(body)
    os.replace(path + ".part", path)


def _held(raw: str, name: str) -> bytes:
    p = os.path.join(raw, name)
    if not os.path.exists(p):
        raise SystemExit(f"{name} is not held under {os.path.relpath(raw, ROOT)}; run with --fetch")
    with open(p, "rb") as fh:
        return fh.read()


def _text(pdf: bytes) -> str:
    r = subprocess.run(["pdftotext", "-layout", "-", "-"], input=pdf, capture_output=True, check=True)
    return r.stdout.decode("utf-8", errors="replace")


def _block(text: str, start: str, end: str) -> list[str]:
    i = text.index(start)
    j = text.index(end, i + len(start))
    return text[i:j].splitlines()


def _rows(lines: list[str], names: list[str]) -> dict[str, list[str]]:
    """{unit name: the numbers on its row} in a table block, a row found by the unit's name. A name the layout wraps over
    two lines ('Submarine Plateau-Karnes Trough' above its numbers, 'Continuous Oil' below) is put back together."""
    want = {_key(n): n for n in names}
    out: dict[str, list[str]] = {}
    text_before = ""
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            continue
        m = NUM.search(s)
        label = (s[:m.start()] if m else s).strip()
        nums = NUM.findall(s[m.start():]) if m else []
        cand = [label]
        if nums and label in ("", "Oil", "Gas"):
            nxt = next((x.strip() for x in lines[i + 1:i + 3] if x.strip()), "")
            cand = [f"{text_before} {nxt}", text_before]
        for c in cand:
            k = _key(re.sub(r"\b(?:AU|Oil|Gas)$", "", c.strip()).strip())
            hit = next((n for kk, n in want.items() if kk and (k == kk or k == _key(n + " AU"))), None)
            if hit is None:
                k2 = _key(c)
                hit = next((n for kk, n in want.items() if k2.startswith(kk)), None)
            if hit and nums and hit not in out:
                out[hit] = nums
                break
        if not nums:
            text_before = s
    return out


def eagle_ford(text: str) -> dict:
    names = [n for n, _t in EF_UNITS.values()]
    # Table 2: the four quantities, each unit's F95, F50, F5 and mean, and the table's total of the means.
    t2 = _block(text, "Table 2.", "Table 3.")
    q: dict = {n: {} for n in names}
    totals: dict = {}
    sec = None
    for i, ln in enumerate(t2):
        s = ln.strip()
        head = next((k for k, h in QUANTITIES if s.startswith(h)), None)
        if head:
            sec = head
            continue
        if sec is None:
            continue
        if s.startswith("Estimated total requirement/production"):
            nums = NUM.findall(s)
            if nums:
                totals[sec] = _num(nums[-1])
            continue
        m = re.match(r"^(.*?Continuous (?:Oil|Gas))\s+(?:Oil|Gas)\s+(.*)$", s)
        if m:
            name = next((n for n in names if _key(n) == _key(m.group(1))), None)
            nums = NUM.findall(m.group(2))
            if name and len(nums) == 4:
                q[name][sec] = [_num(x) for x in nums]
    for k, _h in QUANTITIES:
        if k == "flowback_mgal":
            continue
        got = [q[n].get(k) for n in names]
        if any(g is None for g in got):
            raise SystemExit(f"Fact Sheet 2020-3037 table 2: {k} not read for every unit ({got}); nothing is written")
        s = sum(g[3] for g in got)
        if k not in totals or abs(s - totals[k]) > 4:
            raise SystemExit(f"Fact Sheet 2020-3037 table 2: the units' {k} means add to {s:,}, not the table's total "
                             f"{totals.get(k)}; nothing is written")
    # Table 1: the inputs common to every unit, and each unit's long-term produced water ratio.
    t1 = _block(text, "Table 1.", "Table 2.")
    common = {}
    for ln in t1:
        s = " ".join(ln.split())
        for key, lead in (("drill_water_per_well_mgal", "Water per well, for drilling and cement (Mgal)"),
                          ("frac_water_per_well_mgal", "Water per well, for hydraulic fracturing treatment (Mgal)"),
                          ("proppant_lb_per_gal", "Proppant-to-water ratio, for hydraulic fracturing (lb/gal)")):
            if s.startswith(lead):
                nums = NUM.findall(s[len(lead):])
                if len(nums) == 4:
                    common[key] = {"min": _num(nums[0]), "mode": _num(nums[1]), "max": _num(nums[2]), "mean": _num(nums[3])}
    ratio = {n: v for n, v in _rows(t1, names).items() if len(v) == 4}
    # Table 3: wells drilled each year, 2013 to 2017.
    wells = {n: v[:5] for n, v in _rows(_block(text, "Table 3.", "Table 4."), names).items()}
    # Table 5: water produced with oil and gas, withdrawn and used in each unit's map area.
    budget = {n: v for n, v in _rows(_block(text, "Table 5.", "Table 6."), names).items() if len(v) == 7}
    # Tables 6 and 7: the undiscovered resource and the water, proppant and formation water per unit of it.
    per = {}
    for lead, stop in (("Table 6.", "Table 7."), ("Table 7.", "Acknowledgments")):
        per.update({n: v for n, v in _rows(_block(text, lead, stop), names).items() if len(v) >= 4})
    missing = [n for n in names if n not in ratio or n not in wells or n not in budget or n not in per]
    if len(common) != 3 or missing:
        raise SystemExit(f"Fact Sheet 2020-3037: inputs {sorted(common)}, rows missing for {missing}; nothing is written")
    units = {}
    for code, (name, kind) in EF_UNITS.items():
        r, w, b, p = ratio[name], wells[name], budget[name], per[name]
        units[code] = {
            "name": name, "kind": kind, "group": "Eagle Ford Group", "overlay": "overlays/eagleford_aus.geojson",
            "petroleum_assessment": 2018, "water_assessment": 2019, "document": "Fact Sheet 2020-3037",
            **{k: q[name][k] for k, _h in QUANTITIES if k != "flowback_mgal"},
            "flowback": "insufficient data to determine (USGS)",
            "inputs": {**common, "produced_water_ratio": {"min": _num(r[0]), "mode": _num(r[1]), "max": _num(r[2]),
                                                          "mean": _num(r[3])},
                       "produced_water_ratio_unit": "bbl water per bbl oil" if kind == "oil" else "gal water per mcf gas"},
            "wells_drilled": dict(zip(("2013", "2014", "2015", "2016", "2017"), (_num(x) for x in w))),
            "budget": {"produced_water_mgal_per_year": _num(b[0]), "produced_water_years": "2013-2017",
                       "surface_water_withdrawal_mgal": _num(b[1]), "groundwater_withdrawal_mgal": _num(b[2]),
                       "use_mgal": {"agriculture": _num(b[3]), "industrial": _num(b[4]), "municipal": _num(b[5]),
                                    "thermoelectric": _num(b[6])},
                       "withdrawal_year": 2015},
            "per_resource": {"undiscovered_mean": _num(p[0]), "unit": "mmbo" if kind == "oil" else "bcfg",
                             "water_mgal_per": _num(p[1]), "proppant_kton_per": _num(p[2]),
                             "formation_water_mgal_per": _num(p[3])},
        }
    return units


def _csv(body: bytes) -> list[dict]:
    rows = list(csv.reader(io.StringIO(body.decode("utf-8-sig", errors="replace"))))
    return [dict(zip([h.strip() for h in rows[0]], r)) for r in rows[1:] if r]


def haynesville(results: bytes, inputs: bytes, fs_text: str) -> dict:
    res = _csv(results)
    rows = [r for r in res if r.get("AssessmentUnitNumber") == HV_CODE]
    if len(rows) != 1:
        raise SystemExit(f"{HV_RESULTS}: expected one row for unit {HV_CODE}, found {len(rows)}; nothing is written")
    r = rows[0]
    g = lambda k: _num(r[k].replace(",", "")) if r.get(k) not in (None, "") else None   # noqa: E731
    four = lambda stem: [g(stem + s) for s in ("F95", "F50", "F5", "Mean")]               # noqa: E731
    q = {"water_drilling_mgal": four("WaterForDrilling&Cement"), "water_frac_mgal": four("WaterForHydraulicFracturing"),
         "proppant_kton": four("ProppantForHydraulicFracturing"), "formation_water_mgal": four("ProducedFormationWater")}
    # The fact sheet's table 2 must say the same.
    t2 = _block(fs_text, "Table 2.", "Table 3.")
    lead = {"water_drilling_mgal": "Water for drilling and cement (Mgal)", "water_frac_mgal": "Water for hydraulic fracturing (Mgal)",
            "proppant_kton": "Proppant for hydraulic fracturing (1,000 tons)", "formation_water_mgal": "Produced formation water (Mgal)"}
    for k, ld in lead.items():
        line = next((" ".join(x.split()) for x in t2 if " ".join(x.split()).startswith(ld)), None)
        nums = [_num(x) for x in NUM.findall(line[len(ld):])] if line else []
        if nums != q[k]:
            raise SystemExit(f"Haynesville {k}: the data release says {q[k]}, the fact sheet's table 2 {nums}; nothing is written")
    # The inputs, read by position: the header repeats a name where it means the calculated mean.
    rows_in = list(csv.reader(io.StringIO(inputs.decode("utf-8-sig", errors="replace"))))
    vals = next((x for x in rows_in[1:] if x and x[0] == HV_CODE), None)
    if vals is None or len(vals) != 3 + 6 * 4:
        raise SystemExit(f"{HV_INPUTS}: no row of 27 columns for unit {HV_CODE}; nothing is written")
    groups = [vals[3 + 4 * i:7 + 4 * i] for i in range(6)]
    mk = lambda v: {"min": _num(v[0]), "mode": _num(v[1]), "max": _num(v[2]), "mean": _num(v[3])}   # noqa: E731
    inputs_d = {"unsuccessful_wells_pct": mk(groups[0]), "drill_water_per_well_mgal": mk(groups[1]),
                "frac_water_per_treatment_mgal": mk(groups[2]), "treatments_per_well": mk(groups[3]),
                "proppant_lb_per_gal": mk(groups[4]), "produced_water_ratio": mk(groups[5]),
                "produced_water_ratio_unit": "gal water per mcf gas"}
    return {HV_CODE: {
        "name": r.get("AssessmentUnitName"), "kind": "gas", "group": "Haynesville Formation",
        "overlay": "overlays/haynesville_aus.geojson", "petroleum_assessment": 2024, "water_assessment": 2024,
        "document": "Fact Sheet 2025-3053", **q, "flowback": "insufficient data to determine (USGS)",
        "inputs": inputs_d,
        "wells_drilled": {y: g(f"NumberOfWells{y}") for y in ("2019", "2020", "2021", "2022", "2023")},
        "budget": {"produced_water_mgal_per_year": g("ProducedWater2019_2023"), "produced_water_years": "2019-2023",
                   "surface_water_withdrawal_mgal": g("SurfaceWaterWithdrawl2015"),
                   "groundwater_withdrawal_mgal": g("GroundWaterWithdrawl2015"),
                   "use_mgal": {"agriculture": g("AgricultureWater2025"), "industrial": g("IndustrialWater2025"),
                                "municipal": g("MunicipalWater2025"), "thermoelectric": g("Thermo-electricWater2025")},
                   "withdrawal_year": 2015,
                   "note": "the data release names its use columns 2025; the fact sheet's table 5 gives withdrawals and "
                           "use as 2015 annual totals from Dieter and others (2018), USGS's 2015 compilation"},
        "per_resource": {"undiscovered_mean": g("TotalUndiscoveredGasMean"), "unit": "bcfg",
                         "water_mgal_per": g("WaterReqPerUnitGasMean"), "proppant_kton_per": g("PropReqPerUnitGasMean"),
                         "formation_water_mgal_per": g("TotalFormationWaterPerUnitGasMean")},
    }}


def texas_share(units: dict) -> None:
    """Each unit's share of its area inside Texas (the Census county outlines), equal-area."""
    from pyproj import Geod
    from shapely.geometry import shape
    from shapely.ops import unary_union
    geod = Geod(ellps="GRS80")
    with open(os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson"), encoding="utf-8") as fh:
        tx = unary_union([shape(f["geometry"]) for f in json.load(fh)["features"]]).buffer(0)
    for code, u in units.items():
        with open(os.path.join(ROOT, "data", u["overlay"]), encoding="utf-8") as fh:
            feats = [f for f in json.load(fh)["features"] if f["properties"].get("au_code") == code]
        if len(feats) != 1:
            raise SystemExit(f"{u['overlay']}: {len(feats)} outlines for unit {code}; nothing is written")
        g = shape(feats[0]["geometry"]).buffer(0)
        whole = abs(geod.geometry_area_perimeter(g)[0])
        inside = abs(geod.geometry_area_perimeter(g.intersection(tx))[0])
        u["area_km2"] = round(whole / 1e6)
        u["texas_share"] = round(inside / whole, 3)


def build(raw: str = RAW, out: str = OUT) -> dict:
    ef_pdf, hv_pdf = _held(raw, EF_FS[1]), _held(raw, HV_FS[1])
    res, inp = _held(raw, HV_RESULTS), _held(raw, HV_INPUTS)
    units = {**eagle_ford(_text(ef_pdf)), **haynesville(res, inp, _text(hv_pdf))}
    texas_share(units)
    docs = [{"name": EF_FS[1], "url": EF_FS[0], "citation": EF_FS[2], "bytes": len(ef_pdf), "sha256": _sha(ef_pdf)},
            {"name": HV_FS[1], "url": HV_FS[0], "citation": HV_FS[2], "bytes": len(hv_pdf), "sha256": _sha(hv_pdf)},
            {"name": HV_RESULTS, "url": f"https://www.sciencebase.gov/catalog/item/{HV_ITEM[0]}", "citation": HV_ITEM[1],
             "bytes": len(res), "sha256": _sha(res)},
            {"name": HV_INPUTS, "url": f"https://www.sciencebase.gov/catalog/item/{HV_ITEM[0]}", "citation": HV_ITEM[1],
             "bytes": len(inp), "sha256": _sha(inp)}]
    today = _dt.date.today().isoformat()
    meta = {
        "version": "usgs-water-proppant-1", "built": today, "retrieved": today,
        "published": "2026-01-09",
        "published_note": "the newest of the documents: the Haynesville data release of 2026-01-09 (its fact sheet is "
                          "dated January 2026); the Eagle Ford fact sheet is version 1.1 of March 2022",
        "documents": docs,
        "quantities": "each a list [F95, F50, F5, mean]: F95 a 95 percent chance of at least that amount, F5 a 5 percent "
                      "chance; water in million gallons (Mgal), proppant in thousands of tons",
        "not_assessed": ("USGS has assessed no Permian Basin unit for water and proppant; its Permian fact sheet "
                         f"(2021-3053, {PERMIAN_FS[0]}) estimates the water used to develop the basin's continuous oil "
                         "and gas each year from 2010 to 2019 instead. Nor the Eagle Ford's three Cenomanian-Turonian "
                         "units, where USGS found drilling too sparse to show a pattern"),
        "is_not": ("USGS's estimate for developing all of a unit's undiscovered, technically recoverable oil and gas, at a "
                   "rate and over years it does not forecast: not a parcel's water, a demand anyone has filed, a permit "
                   "or a water right"),
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "units": dict(sorted(units.items()))}, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(out + ".tmp", out)
    return {"meta": meta, "units": units}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true", help="download the fact sheets and the data release's tables first")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch()
    d = build()
    for code, u in sorted(d["units"].items()):
        print(f"{code} {u['name']}: frac water mean {u['water_frac_mgal'][3]:,} Mgal, proppant {u['proppant_kton'][3]:,} "
              f"thousand tons, {u['texas_share']:.0%} in Texas")
    print(f"→ {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
