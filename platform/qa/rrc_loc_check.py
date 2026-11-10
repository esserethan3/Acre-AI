"""The FracFocus jobs within 10 mi of a golden parcel that are placed by RRC's location for their API number (36 in round 4,
78 since round 5, step 44), checked
against RRC itself: the GIS viewer's Horiz/Dir Surface Locations (layer 9) for a horizontal or directional well, else
RRC-Well Bottom Location on the Texas Open Data Portal for a vertical one."""
import json, math, sys, time, urllib.error, urllib.parse, urllib.request
from typing import Any
from pyproj import Geod as _Geod  # distances on the GRS80 ellipsoid, as the platform measures (round 7, step 62)
_GEOD = _Geod(ellps="GRS80")
rec = json.load(open(sys.argv[1]))
UA = {"User-Agent": "ACRE AI golden check"}
def get(url) -> Any:
    """Round 6's network rule: a reset, a timeout, a 429 or a 5xx is tried three more times at most; a 403 or 407 stops
    the reader at once, never retried."""
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise SystemExit(f"refused ({e.code}), not retried: {url[:200]}")
            if (e.code != 429 and e.code < 500) or i == 3:
                raise
        except OSError:
            if i == 3:
                raise
        time.sleep(2 ** (i + 1))
def hav(a, b, c, d):
    return _GEOD.inv(b, a, d, c)[2]     # metres along the GRS80 ellipsoid
apis = sorted({a[2:10] for a in rec})
inlist = ",".join(f"'{a}'" for a in apis)
q = urllib.parse.urlencode({"where": f"API IN ({inlist})", "outFields": "API,GIS_LAT83,GIS_LONG83", "returnGeometry": "false", "f": "json"})
l9 = {f["attributes"]["API"]: (float(f["attributes"]["GIS_LAT83"]), float(f["attributes"]["GIS_LONG83"]))
      for f in get("https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/9/query?" + q).get("features", [])}
rest = [a for a in apis if a not in l9]
bot = {}
if rest:
    w = "api in (" + ",".join(f"'{a}'" for a in rest) + ")"
    for r in get("https://data.texas.gov/resource/uumf-5r4y.json?" + urllib.parse.urlencode({"$select": "api,gis_lat83,gis_long83", "$where": w, "$limit": 5000})):
        bot.setdefault(r["api"], (float(r["gis_lat83"]), float(r["gis_long83"])))
worst, n9, nb, missing = 0.0, 0, 0, []
for a10, (la, lo) in rec.items():
    a = a10[2:10]
    p = l9.get(a) or bot.get(a)
    if p is None:
        missing.append(a10); continue
    n9 += a in l9; nb += a not in l9
    worst = max(worst, hav(la, lo, p[0], p[1]))
print(f"{len(rec)} jobs: {n9} matched to layer 9's surface location, {nb} to the bottom location; not found at RRC: {missing}; "
      f"largest distance from the store's position {worst:.2f} m")
