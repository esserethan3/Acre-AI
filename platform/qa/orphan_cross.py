"""Internal checks on the built orphan store: county named vs the API's county code, distance outside the listed county,
and W-3 plugging records in the Commission's tables for the same API numbers."""
import collections, gzip, json, os, sys
from typing import cast
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import county_shapes
from build_tx_map import FIPS_NAME
d = json.load(gzip.open(os.path.join(ROOT, "data/water/orphan_wells.json.gz")))
_os = float((d.get("meta") or {}).get("position_scale") or 1e5)   # the orphan store's own unit (10^5 unless it says)
shapes = county_shapes.shapes()
key = lambda s: "".join(ch for ch in s.upper() if ch.isalpha())
names = {key(n): n for n in shapes}
by_code = {str(k)[-3:]: v for k, v in FIPS_NAME.items() if v in shapes}
agree = mism = unk = 0
outside = collections.Counter()
far = []
for a, la, lo, cty in zip(d["api"], d["lat"], d["lon"], d["county"]):
    n = names.get(key(cty or ""))
    c = by_code.get(a[:3])
    if n is None or c is None:
        unk += 1
    elif n == c:
        agree += 1
    else:
        mism += 1
    if la is None or n is None:
        continue
    m = cast(float, county_shapes.distance_m(n, lo / _os, la / _os))       # n is one of the layer's counties
    if m > 1609.344:
        outside["more than a mile outside the listed county"] += 1
        far.append((round(m / 1609.344, 1), a[:3], n))
    elif m > 0:
        outside["outside by up to a mile"] += 1
    else:
        outside["inside"] += 1
print(f"listed county vs API county code: {agree} agree, {mism} differ, {unk} not resolved")
print(dict(outside))
print("farthest:", sorted(far, reverse=True)[:8])
w = json.load(gzip.open(os.path.join(ROOT, "data/water/rrc_wellbores.json.gz")))
want = set(d["api"])
w3 = {}
for a, y in zip(w["api"], w["w3"]):
    k = f"{a:08d}" if a > 0 else None
    if k in want:
        w3[k] = max(w3.get(k, 0), y)
print(f"matched in the bottom-spot store: {len(w3)} of {len(want)}; with a W-3 plugging record: {sum(1 for v in w3.values() if v)}",
      collections.Counter(v for v in w3.values() if v).most_common(8))
