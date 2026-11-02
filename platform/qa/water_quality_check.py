"""Re-read the oilfield water quality row at each golden parcel at source, apart from the builders (round 6, step 54):

    TCEQ's Groundwater Contamination Viewer (GW_Contam_Viewer_PRD), layers 23 (active cases as of 2023) and 4 (inactive):
        the cases the Railroad Commission reported, by the county each names and within 2 mi of the centroid
    TCEQ's Wastewater Outfalls layer (OutfallsViewer_PRD/0): the outfalls within 5 mi, and those in the county
    EPA ECHO's detailed facility report for each of their NPDES permits: whether its ICIS-NPDES record carries one of the
        four oil and gas SIC codes EPA named for its review of produced-water discharges (1311, 1381, 1382, 1389)

The row is silent where neither a case nor a permit is near and the county holds none of either. Only the columns named
are asked for: no case file name, permittee or facility name is read.

    python3 platform/qa/water_quality_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
import sys
import urllib.parse

import qa_common as qa

CONTAM = "https://gisweb.tceq.texas.gov/arcgis/rest/services/GW/GW_Contam_Viewer_PRD/MapServer/{layer}/query"
OUTFALLS = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Outfalls/OutfallsViewer_PRD/MapServer/0/query"
DFR = "https://echodata.epa.gov/echo/dfr_rest_services.get_dfr?output=JSON&p_id={pid}"
OIL_GAS = {"1311", "1381", "1382", "1389"}
_sic: dict[str, bool] = {}


def arcgis(url: str, **params) -> list[dict]:
    out, off = [], 0
    while True:
        d = qa.get_json(url + "?" + urllib.parse.urlencode({**params, "resultOffset": off, "resultRecordCount": 1000, "f": "json"}))
        if "error" in d:
            raise RuntimeError(f"{url}: {d['error']}")
        page = d.get("features") or []
        out += page
        if not d.get("exceededTransferLimit") or not page:
            return out
        off += len(page)


def oil_gas(npdes: str) -> bool:
    """Whether the permit's ICIS-NPDES record carries an oil and gas SIC code (EPA ECHO's detailed facility report)."""
    pid = "TX" + npdes.strip().upper().removeprefix("TX").zfill(7)
    if pid not in _sic:
        d = qa.get_json(DFR.format(pid=pid))
        codes = {c.get("SICCode") for s in ((d.get("Results") or {}).get("SIC") or {}).get("Sources") or [] for c in s.get("SICCodes") or []
                 if c.get("SourceID") == pid and c.get("EPASystem") == "ICIS-NPDES"}
        _sic[pid] = bool(codes & OIL_GAS)
    return _sic[pid]


def phrases(lat: float, lon: float, county: str) -> list[str]:
    cases = []
    for layer in (23, 4):
        for f in arcgis(CONTAM.format(layer=layer), where="AGENCY = 'RRC'", outFields="OBJECTID,AGENCY,COUNTY,LATITUDE,LONGITUDE", returnGeometry="false"):
            a = f["attributes"]
            cases.append((str(a.get("COUNTY") or "").strip().lower(), a.get("LATITUDE"), a.get("LONGITUDE")))
    c_cty = sum(1 for c, _, _ in cases if c == county.lower())
    near_cases = [c for c in cases if c[1] is not None and qa.hav(lat, lon, float(c[1]), float(c[2])) <= 2 * qa.MILE]
    s, w, n, e = qa.box(lat, lon, 5.0)
    near_out = arcgis(OUTFALLS, where="1=1", geometry=f"{w},{s},{e},{n}", geometryType="esriGeometryEnvelope", inSR="4326",
                      spatialRel="esriSpatialRelIntersects", outFields="OBJECTID,NPDES_NUM,LAT_DD,LONG_DD", returnGeometry="false")
    near_og = {a["NPDES_NUM"] for a in (f["attributes"] for f in near_out)
               if a.get("NPDES_NUM") and a.get("LAT_DD") is not None and qa.hav(lat, lon, a["LAT_DD"], a["LONG_DD"]) <= 5 * qa.MILE and oil_gas(a["NPDES_NUM"])}
    in_cty = arcgis(OUTFALLS, where=f"COUNTY = '{county.upper()}'", outFields="OBJECTID,NPDES_NUM", returnGeometry="false")
    p_cty = sum(1 for f in in_cty if f["attributes"].get("NPDES_NUM") and oil_gas(f["attributes"]["NPDES_NUM"]))
    out = []
    if near_cases:
        out.append(f"{len(near_cases):,} groundwater contamination case{'s' if len(near_cases) != 1 else ''} the Railroad Commission reported within 2 mi")
    elif c_cty or p_cty:
        out.append(f"no groundwater contamination case the Railroad Commission reported within 2 mi of the centroid in {county} County"
                   + (f" (the county holds {c_cty:,})" if c_cty else ""))
    if near_og:
        out.append(f"{len(near_og):,} TCEQ-mapped discharge permit{'s' if len(near_og) != 1 else ''} within 5 mi whose ICIS-NPDES record carries an oil and gas industry code")
    elif c_cty or p_cty:
        out.append("no TCEQ-mapped discharge permit within 5 mi whose ICIS-NPDES record carries an oil and gas industry code"
                   + (f" (the county holds {p_cty:,} such outfall{'s' if p_cty != 1 else ''})" if p_cty else ""))
    return out


def main() -> int:
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon, cty = p["record"]["location.lat"], p["record"]["location.lon"], p["record"]["parcel.county"]
        ph = phrases(lat, lon, cty)
        results.append(qa.compare(name, "oilfield_water_quality", p["lines"].get("oilfield_water_quality"), ph, silent=not ph))
    return qa.report(results, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
