"""The desal_plant row re-read at each golden parcel, apart from build_desal_supply.py and desalsupply.py.

TWDB's Desalination Plants map service, read live by named fields: County, WaterSource, OperationalStatus,
TotalDissolvedSolids, PlantProduction, Latitude and Longitude (PlantName is never asked for). The read is held to the
layer's own count. Distances along the GRS80 ellipsoid, as the platform measures (qa_common.hav; round 7, step 62). The
reader writes the row's figures as the row phrases them: the nearest plant's distance, its county where it is not the
parcel's, its status and source water, and TWDB's figure.

    python3 platform/qa/desal_check.py platform/etl/golden/oilfield_parcels.json OUT.json"""
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa  # noqa: E402

LAYER = "https://services.twdb.texas.gov/arcgis/rest/services/Operational/DesalinationPlants/MapServer/0/query"
FIELDS = "County,WaterSource,OperationalStatus,TotalDissolvedSolids,PlantProduction,Latitude,Longitude"


def plants():
    count = qa.get_json(LAYER + "?" + urllib.parse.urlencode({"where": "1=1", "returnCountOnly": "true", "f": "json"}))["count"]
    d = qa.get_json(LAYER + "?" + urllib.parse.urlencode({"where": "1=1", "outFields": FIELDS, "returnGeometry": "false",
                                                          "resultRecordCount": "1000", "f": "json"}))
    feats = [f["attributes"] for f in d["features"]]
    if len(feats) != count:
        raise SystemExit(f"TWDB's layer gave {len(feats)} plants where its count says {count}")
    return [a for a in feats if a.get("Latitude") is not None and a.get("Longitude") is not None]


def phrases(lat, lon, county, ps):
    d, a = min(((qa.hav(lat, lon, float(a["Latitude"]), float(a["Longitude"])), a) for a in ps), key=lambda t: t[0])
    out = [f"lies {d:,.0f} m from the centroid" if d < 1000 else f"lies {d / qa.MILE:,.1f} mi from the centroid"]
    pc = (a.get("County") or "").strip()
    if pc and pc.upper() != (county or "").upper():
        out.append(f", in {pc} County")
    status = (a.get("OperationalStatus") or "").strip().lower()
    src = (a.get("WaterSource") or "").strip().lower()
    if status:
        out.append(f"{status}, treating {src}" if src else f"{status}, by")
        if not src:
            out.append("(TWDB gives no source water)")
    raw = a.get("PlantProduction")
    out.append(f"rated {str(raw).strip()} MGD" if raw is not None and str(raw).strip() else "TWDB publishes no figure for it")
    return out


def main():
    ps = qa.parcels(sys.argv[1])
    allp = plants()
    print(f"{len(allp)} plants read by county, source, status and figure")
    res = []
    for name, p in ps.items():
        r = p["record"]
        res.append(qa.compare(name, "desal_plant", p["lines"].get("desal_plant"),
                              phrases(r["location.lat"], r["location.lon"], r.get("parcel.county"), allp)))
    return qa.report(res, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
