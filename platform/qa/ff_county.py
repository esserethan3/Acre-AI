"""FracFocus: the county each job names against the county its API number codes, and the 1,333 by county."""
import gzip, json, sys, collections
from typing import cast
sys.path.insert(0, "platform/bulk")
from build_tx_map import FIPS_NAME
import county_shapes
MILE = 1609.344
d = json.load(gzip.open("data/water/fracfocus_tx.json.gz"))
F = {f: i for i, f in enumerate(d["meta"]["fields"])}
print("FIPS_NAME sample:", list(FIPS_NAME.items())[:3])
code_name = {}
for k, v in FIPS_NAME.items():
    code = str(k)[-3:]
    code_name[code] = v
shapes = county_shapes.shapes()
named_out, api_out, differ, either, both, api_unknown = collections.Counter(), collections.Counter(), 0, 0, 0, 0
moves = collections.Counter()
rows = d["jobs"]
for r in rows:
    api10, cty, lat, lon, off = r[F["api10"]], r[F["county"]], r[F["lat"]], r[F["lon"]], r[F["off_county_mi"]]
    if lat is None or off is None:
        continue
    ac = code_name.get(str(api10)[2:5])
    if ac is None or ac not in shapes:
        api_unknown += 1
        continue
    a_off = cast(float, county_shapes.distance_m(ac, lon, lat)) / MILE       # ac is one of the layer's counties
    n_bad, a_bad = off > 1.0, a_off > 1.0
    if ac != cty:
        differ += 1
    if n_bad:
        named_out[cty] += 1
    if a_bad:
        api_out[ac] += 1
    if n_bad and a_bad: both += 1
    if n_bad or a_bad: either += 1
    moves[(n_bad, a_bad)] += 1
print("jobs tested:", sum(moves.values()), "API county unknown:", api_unknown)
print("named county differs from the API county:", differ)
print("more than a mile outside the NAMED county:", sum(named_out.values()))
print("more than a mile outside the API county:", sum(api_out.values()))
print("outside both:", both, "outside either:", either, "named only:", moves[(True, False)], "API only:", moves[(False, True)])
print("by named county (top 25):", named_out.most_common(25))
print("counties with any:", len(named_out))
json.dump({"named_out": named_out, "api_out": api_out, "moves": {str(k): v for k, v in moves.items()}, "differ": differ},
          open(sys.argv[1], "w"), indent=1)
