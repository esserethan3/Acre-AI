"""The commercial_waste_sites row re-read at each golden parcel, apart from build_rrc_waste_sites.py and wastesites.py.

RRC's GIS viewer, layer 36 ("Commercial Waste Disposal Sites"), read live: PERMIT_TYPE and the point only, by named
fields (the operator, facility-name, permit-number and URL columns are never asked for). The read is held to the layer's
own count. Distances along the GRS80 ellipsoid, as the platform measures (qa_common.hav; round 7, step 62). The reader
writes the row's figures as the row phrases them: the nearest site's distance and RRC type, the counts within 5 and 10
mi by type, and the statewide totals.

    python3 platform/qa/waste_sites_check.py platform/etl/golden/oilfield_parcels.json OUT.json"""
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa  # noqa: E402

LAYER = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/36/query"
WORDS = {"RECLAMATION_PLANT": ("reclamation plant", "reclamation plants"),
         "STATIONARY TREATMENT FACILITY": ("stationary treatment facility", "stationary treatment facilities")}


def words(kind, n=1):
    one, many = WORDS.get(kind, (f"'{kind}'", f"'{kind}' sites"))
    return one if n == 1 else many


def by_type(kinds):
    n = {}
    for k in kinds:
        n[k] = n.get(k, 0) + 1
    return ", ".join(f"{c:,} {words(k, c)}" for k, c in sorted(n.items(), key=lambda kv: (-kv[1], kv[0])))


def sites():
    count = qa.get_json(LAYER + "?" + urllib.parse.urlencode({"where": "1=1", "returnCountOnly": "true", "f": "json"}))["count"]
    d = qa.get_json(LAYER + "?" + urllib.parse.urlencode({"where": "1=1", "outFields": "PERMIT_TYPE", "returnGeometry": "true",
                                                          "outSR": "4326", "f": "json", "resultRecordCount": "1000"}))
    out = [(f["attributes"]["PERMIT_TYPE"], f["geometry"]["y"], f["geometry"]["x"]) for f in d["features"]
           if f.get("geometry") and f["attributes"].get("PERMIT_TYPE")]
    if len(d["features"]) != count:
        raise SystemExit(f"layer 36 gave {len(d['features'])} sites where its count says {count}")
    return out


def phrases(lat, lon, all_sites):
    hits = sorted(((qa.hav(lat, lon, y, x), k) for k, y, x in all_sites))
    d, k = hits[0]
    near = f"{d:,.0f} m" if d < 1000 else f"{d / qa.MILE:,.1f} mi"
    w5 = [k for m, k in hits if m < 5 * qa.MILE]
    w10 = [k for m, k in hits if m < 10 * qa.MILE]
    counts = ("none within 10 mi" if not w10 else f"none within 5 mi, {len(w10):,} within 10 mi ({by_type(w10)})" if not w5
              else f"{len(w5):,} within 5 mi and {len(w10):,} within 10 mi ({by_type(w10)})")
    return [f"lies {near} from the centroid", f"a {words(k)} by RRC's permit type", counts,
            f"the map holds {len(all_sites):,} such sites statewide ({by_type(k for k, _y, _x in all_sites)})"]


def main():
    ps = qa.parcels(sys.argv[1])
    all_sites = sites()
    print(f"{len(all_sites)} sites read by type and position")
    res = []
    for name, p in ps.items():
        r = p["record"]
        res.append(qa.compare(name, "commercial_waste_sites", p["lines"].get("commercial_waste_sites"),
                              phrases(r["location.lat"], r["location.lon"], all_sites)))
    return qa.report(res, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
