"""Orphan-list coordinates read as NAD27 and moved to NAD83, against RRC's NAD83 bottom spots."""
import gzip, io, json, math, statistics, sys, zipfile
from typing import Any, Iterator, cast
import openpyxl
from pyproj import Transformer
t = Transformer.from_crs("EPSG:4267", "EPSG:4269", always_xy=True)
print("transform:", t.description)
z = zipfile.ZipFile(sys.argv[1])
wb = openpyxl.load_workbook(io.BytesIO(z.read([n for n in z.namelist() if n.lower().endswith(".xlsx")][0])), read_only=True, data_only=True)
ws = wb.worksheets[0]
col = lambda c: [r[0] for r in cast(Iterator[tuple[Any, ...]], ws.iter_rows(min_row=2, min_col=c, max_col=c, values_only=True))]
api, lat, lon = col(2), col(11), col(12)
o = {a: (float(y), float(x)) for a, y, x in zip(api, lat, lon) if y and x}
d = json.load(gzip.open(sys.argv[2]))
s = float((d.get("meta") or {}).get("position_scale") or 1e5)    # the wellbore store's unit: 10^8 since round 8, step 73
b = {f"{a:08d}": (y / s, x / s) for a, y, x in zip(d["api"], d["lat"], d["lon"]) if a > 0 and f"{a:08d}" in o}
def stats(conv, label):
    dist, dy, dx = [], [], []
    for a, (y2, x2) in b.items():
        y1, x1 = conv(*o[a])
        dy.append((y1 - y2) * 111320.0); dx.append((x1 - x2) * 111320.0 * math.cos(math.radians(y1)))
        dist.append(math.hypot(dy[-1], dx[-1]))
    q = lambda v, p: sorted(v)[int(p * (len(v) - 1))]
    print(f"{label}: n={len(dist)} north {statistics.median(dy):.1f} m east {statistics.median(dx):.1f} m | dist p10 {q(dist,.1):.1f} p50 {q(dist,.5):.1f} p90 {q(dist,.9):.1f} | <5 m {sum(v < 5 for v in dist)}, <10 m {sum(v < 10 for v in dist)}")
stats(lambda y, x: (y, x), "as listed")
def moved(y, x):
    X, Y = t.transform(x, y)
    return Y, X
stats(moved, "read as NAD27, moved to NAD83")
