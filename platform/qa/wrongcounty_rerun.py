"""The parcel pipeline's wrong-county test (county_shapes.beyond_uncertainty) re-run over the county files in this
checkout, with county_shapes as it stood before the distance fix (22fe00e3^) and as it is now. Counts only: no record key,
owner, legal description or address is printed. Martin County is skipped (paused)."""
import glob, importlib.util, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import cadio
import county_shapes as new
import types
old = types.ModuleType("county_shapes_old")
old.__file__ = os.path.join(ROOT, "platform", "bulk", "county_shapes.py")   # its paths resolve as the real module's do
exec(compile(open(sys.argv[1]).read(), old.__file__, "exec"), old.__dict__)
assert old.shapes() and len(old.shapes()) == len(new.shapes()) == 254 and old.BAND_M == new.BAND_M
FIELDS = ("location.lon", "location.lat", "parcel.gross_acres")
tot = {"parcels": 0, "old": 0, "new": 0, "left": 0, "joined": 0, "moved_m": []}
for path in sorted(glob.glob(os.path.join(ROOT, "cad_local", "*.json"))):
    county = os.path.basename(path)[:-5]
    if county == "Martin" or county not in new.shapes():
        continue
    recs, _ = cadio.read_lite(path, FIELDS)
    n = o = w = left = joined = 0
    moved = []
    for _k, r in recs.items():
        lon, lat = r.get("location.lon"), r.get("location.lat")
        if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
            continue
        n += 1
        ac = r.get("parcel.gross_acres") if isinstance(r.get("parcel.gross_acres"), (int, float)) else None
        bo, bn = old.beyond_uncertainty(county, lon, lat, ac), new.beyond_uncertainty(county, lon, lat, ac)
        o += bo is not None
        w += bn is not None
        if bo is not None and bn is None:
            left += 1
        if bo is None and bn is not None:
            joined += 1
        if bo is not None and bn is not None and abs(bo - bn) > 1:
            moved.append(bo - bn)
    print(f"{county}: {n:,} placed parcels; outside beyond uncertainty before the fix {o:,}, after {w:,}; "
          f"no longer flagged {left:,}, newly flagged {joined:,}; still flagged with the offset changed by over 1 m {len(moved):,}"
          + (f" (by {min(moved):,.0f}–{max(moved):,.0f} m)" if moved else ""))
    for k, v in (("parcels", n), ("old", o), ("new", w), ("left", left), ("joined", joined)):
        tot[k] += v
    tot["moved_m"] += moved
print(f"all: {tot['parcels']:,} parcels; flagged before {tot['old']:,}, after {tot['new']:,}; no longer flagged {tot['left']:,}, "
      f"newly flagged {tot['joined']:,}; offset changed {len(tot['moved_m']):,}")
