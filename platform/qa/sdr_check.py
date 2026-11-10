"""The SDR technical figures re-read at source at each golden parcel, written apart from build_sdr_tech.py and
oilfieldsupply.py. The reports: TWDB Public/WellReports, ProposedUse Rig Supply or Fracking Supply, within 5 mi (distance
measured here; envelope query). The figures: WellLevels.txt and WellTest.txt of the SDRDownload.zip read today, streamed
(WellData, which carries names, is never opened). Per report, the latest-dated depth to water; per test, its type and
yield, a yield read as one figure (a plain number, '~n', 'n+-', 'n+', zero) or a band ('a-b'). No name is read."""
import csv, io, json, math, statistics, sys, time, urllib.parse, urllib.request, zipfile, re
from pyproj import Geod as _Geod  # distances on the GRS80 ellipsoid, as the platform measures (round 7, step 62)
_GEOD = _Geod(ellps="GRS80")

MILE = 1609.344
LAYER = "https://services.twdb.texas.gov/arcgis/rest/services/Public/WellReports/MapServer/0/query"


def get(url):
    for i in range(4):                  # three retries at most; a 403 or 407 is never retried (round 6's network rule)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ACRE AI golden check"}), timeout=300) as r:
                return json.loads(r.read().decode())
        except OSError as e:
            if getattr(e, "code", None) in (403, 407):
                raise SystemExit(f"refused ({getattr(e, 'code', None)}), not retried: {url[:200]}")
            print("retry", e, file=sys.stderr); time.sleep(2 ** (i + 1))
    raise SystemExit("no answer")


def hav(a, b, c, d):
    return _GEOD.inv(b, a, d, c)[2]     # metres along the GRS80 ellipsoid


def reports(lat, lon):
    dlat = 5.2 * MILE / 111_320.0
    dlon = dlat / math.cos(math.radians(lat))
    out, off = {}, 0
    while True:
        q = {"where": "ProposedUse IN ('Rig Supply','Fracking Supply')", "geometry": f"{lon - dlon},{lat - dlat},{lon + dlon},{lat + dlat}",
             "geometryType": "esriGeometryEnvelope", "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
             "outFields": "ObjectId,WellReportTrackingNumber,ProposedUse,LatitudeDD,LongitudeDD", "returnGeometry": "false",
             "orderByFields": "ObjectId", "resultOffset": off, "resultRecordCount": 1000, "f": "json"}
        d = get(LAYER + "?" + urllib.parse.urlencode(q))
        if "error" in d:
            raise SystemExit(d["error"])
        feats = d.get("features") or []
        for f in feats:
            a = f["attributes"]
            try:
                m = hav(lat, lon, float(a["LatitudeDD"]), float(a["LongitudeDD"]))
            except (TypeError, ValueError):
                continue
            if m < 5 * MILE:
                out[str(a["WellReportTrackingNumber"]).strip()] = (a["ProposedUse"], m)
        if not d.get("exceededTransferLimit") or not feats:
            return out
        off += len(feats)


def rows(z, member):
    with z.open(member) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter="|")


ONE = re.compile(r"^\s*(?:~\s*)?(\d[\d,]*(?:\.\d+)?)\s*(?:\+\s*/?\s*-?|\+)?\s*$")
BAND = re.compile(r"^\s*(\d[\d,]*(?:\.\d+)?)\s*(?:-|to|–)\s*(\d[\d,]*(?:\.\d+)?)\s*$", re.I)


def main():
    z = zipfile.ZipFile(sys.argv[2])
    parcels = json.load(open(sys.argv[1]))["parcels"]
    near = {n: reports(p["record"]["location.lat"], p["record"]["location.lon"]) for n, p in parcels.items()}
    want = set().union(*[set(v) for v in near.values()])
    levels, tests = {}, {}
    for r in rows(z, "SDRDownload/WellLevels.txt"):
        tn = (r.get("WellReportTrackingNumber") or "").strip()
        if tn in want:
            levels.setdefault(tn, []).append((r.get("MeasurementDate") or "", r.get("Measurement") or ""))
    for r in rows(z, "SDRDownload/WellTest.txt"):
        tn = (r.get("WellReportTrackingNumber") or "").strip()
        if tn in want:
            tests.setdefault(tn, []).append(((r.get("TestType") or "").strip() or "Unknown", (r.get("Yield") or "").strip()))
    out = {}
    for name, near_ in near.items():
        lv, gpm, kinds, bands, other = [], [], {}, 0, []
        for tn in near_:
            ok = []
            for date, v in levels.get(tn, []):
                try:
                    ok.append((date, float(v.replace(",", ""))))
                except ValueError:
                    pass
            if ok:
                lv.append(sorted(ok)[-1][1])
            for kind, y in tests.get(tn, []):
                if not y:
                    continue                      # a test that states no yield is not a yield figure
                kinds[kind] = kinds.get(kind, 0) + 1
                m1, m2 = ONE.match(y), BAND.match(y)
                if m1:
                    gpm.append(float(m1.group(1).replace(",", "")))
                elif m2:
                    bands += 1
                elif y:
                    other.append(y[:12])
        res = {"reports": len(near_), "with_tech": sum(1 for tn in near_ if tn in levels or tn in tests), "levels": len(lv),
               "median_level": statistics.median(lv) if lv else None, "tests": sum(kinds.values()), "kinds": kinds,
               "median_gpm": statistics.median(gpm) if gpm else None, "bands": bands, "unread_yields": other[:10]}
        out[name] = res
        print(name, json.dumps(res))
    json.dump(out, open(sys.argv[3], "w"), indent=1)


main()
