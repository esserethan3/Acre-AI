"""What six bulk passes stamp on a parcel, measured at a bare point from the same layers by the same rules.

    import pointsite
    rec, stores = pointsite.fields(31.95, -101.95)     # ({"parcel.rail_m": ..., ...}, {layer: the date it was read})

A dossier has a point, the mean of its wells' surface points, and no parcel. The power, rail, traffic, highway and
bridges site lines read fields the bulk passes stamp on a parcel's record, so at a bare point they said nothing. This
gives the same fields at a point, from the layers the repository holds:

    parcel.rail_m, parcel.rail_class, parcel.rail_owner, parcel.rail_line
        the nearest ACTIVE rail line within facilities_bulk.FAR_M, by facilities_bulk's own segments and index
        (data/facilities/rail.geojson: FRA/BTS North American Rail Network lines, Texas)
    parcel.in_military
        the installation the point is inside, or "NONE": what tells the rail line the layer was searched, so that no
        line within reach is said as an absence and not left as silence (data/overlays/military.geojson)
    parcel.electric_utility, parcel.electric_utility_type
        who serves the meter, by designations_bulk's own rule: both names where two territories are certificated
        (data/overlays/electric_territories.geojson: HIFLD's retail service territories, from EIA-861)
    parcel.aadt_checked_m, parcel.aadt, parcel.aadt_year, parcel.aadt_road, parcel.aadt_m, parcel.aadt_*yr_pct
        TxDOT's annual count at the nearest station within traffic_bulk.FAR_M, with the changes traffic_bulk keeps, by
        its own rule; past that reach the checked distance alone, which the traffic line says as traffic unmeasured
        (data/facilities/aadt.geojson: TxDOT's annual count stations)
    parcel.highway_checked_m, parcel.highway_m, parcel.highway_name, parcel.interstate_m
        the nearest on-system highway and the nearest interstate within highway_bulk.FAR_M, by highway_bulk's own index
        and its own name for the highway; with neither in reach the checked distance alone, which the highway line
        says as none within reach (data/facilities/highways.geojson: TxDOT's Roadway Inventory, build_highways.py)
    parcel.interchange_m, parcel.interchange
        the nearest freeway exit within that reach, labelled as highway_bulk labels it
        (data/facilities/interchanges.geojson: OpenStreetMap motorway_junction nodes)
    parcel.bridge_checked_m, parcel.bridge_posted*, parcel.bridges_posted_5mi, parcel.bridge_low_clear*
        the nearest posted or closed structure and the nearest with a coded clearance within services_bulk.BRIDGE_M,
        with what services_bulk carries beside each; with neither in reach the checked distance alone, which the
        bridges line says as none within five miles (data/facilities/bridges.geojson: FHWA's National Bridge Inventory)

A POINT IS BOXED BY ITS OWN REACH. The passes box a whole county with reach / 100000 degrees, which is generous to a
county and short around one point to the east and west. Here the box is the reach in degrees at the point's latitude,
so the nearest highway is the nearest within the reach in every direction. A parcel's own figure can differ where the
pass's county box stopped short of a nearer highway across the county line; the point's is the one measured whole.

WHAT IS NOT MEASURED HERE: the distance to a transmission line or a substation. The pass that stamps those (grid_bulk)
reads two live services county by county and keeps no statewide layer, so there is nothing held to measure a point
against; the power line gives the utility alone. Nor the nearest power plant or the ERCOT queue (their layers are built,
not held), nor whether the point's own road carries a posted bridge: that match needs the name of a parcel's nearest
mapped road, and a point has none. A count station is on a road, so the traffic row names a counted road near the
point; the highway row is the distance to a state highway's centreline. Neither is a route.

A DISTANCE TO A LINE IS NOT SERVICE, at a point as on a parcel: the sentences are the site lines' own and say so.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _p in (ROOT, os.path.join(ROOT, "platform", "bulk")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

RAIL = "data/facilities/rail.geojson"
MILITARY = "data/overlays/military.geojson"
ELECTRIC = "data/overlays/electric_territories.geojson"
TRAFFIC = "data/facilities/aadt.geojson"
HIGHWAYS = "data/facilities/highways.geojson"
EXITS = "data/facilities/interchanges.geojson"
BRIDGES = "data/facilities/bridges.geojson"
# the layers each site line's fields are read from
LAYERS_OF = {"rail": (RAIL, MILITARY), "power": (ELECTRIC,), "traffic": (TRAFFIC,), "highway": (HIGHWAYS, EXITS),
             "bridges": (BRIDGES,)}
BRIDGE_KINDS = ("bridge_posted", "bridge_lowclear")              # services_bulk's two kinds of the bridges layer


def _reach_deg(far_m: float, lat: float) -> float:
    """A reach in metres as degrees of longitude at this latitude, the wider of the two axes: a box this far around a
    point holds everything within the reach. The passes box a whole county with reach / 100000, which around one point
    falls short to the east and west: 0.4 degrees of longitude is 37.8 km at 32 degrees north, not 40."""
    return far_m / (111320.0 * math.cos(math.radians(lat)))


def _read_date(rel: str) -> str | None:
    """The day a layer was read, from the meta file beside it."""
    try:
        with open(os.path.join(ROOT, os.path.splitext(rel)[0] + ".meta.json"), encoding="utf-8") as fh:
            m = json.load(fh)
    except (OSError, ValueError):
        return None
    return m.get("retrieved") or m.get("built")


def _features(rel: str) -> list:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return json.load(fh).get("features", [])


@functools.lru_cache(maxsize=1)
def _rail() -> list:
    return _features(RAIL)


@functools.lru_cache(maxsize=1)
def _stations() -> list:
    return _features(TRAFFIC)


@functools.lru_cache(maxsize=1)
def _highways() -> list:
    return _features(HIGHWAYS)


@functools.lru_cache(maxsize=1)
def _exits() -> list:
    return _features(EXITS)


@functools.lru_cache(maxsize=1)
def _bridges() -> dict:
    by: dict = {}
    for f in _features(BRIDGES):
        by.setdefault((f.get("properties") or {}).get("KIND"), []).append(f)
    return by


@functools.lru_cache(maxsize=1)
def _overlays():
    from landoverlay import Overlays
    return Overlays(os.path.join(ROOT, "data", "overlays"))


def reload() -> None:
    for cached in (_rail, _stations, _highways, _exits, _bridges, _overlays):
        cached.cache_clear()


def held() -> dict[str, bool]:
    """Which of the seven layers are on disk."""
    return {rel: os.path.exists(os.path.join(ROOT, rel)) for rel in (RAIL, MILITARY, ELECTRIC, TRAFFIC, HIGHWAYS, EXITS, BRIDGES)}


def _points_near(feats: list, lat: float, lon: float, far_m: float) -> list:
    """The point features inside the box a reach makes around a point."""
    px, py = _reach_deg(far_m, lat), far_m / 110540.0
    out = []
    for f in feats:
        x, y = ((f.get("geometry") or {}).get("coordinates") or (None, None))[:2]
        if x is not None and y is not None and abs(x - lon) <= px and abs(y - lat) <= py:
            out.append(f)
    return out


def _runs(path: list, box: tuple):
    """The stretches of a line whose pieces touch a box: a highway crosses the state, and a point needs the part near it."""
    x0, y0, x1, y1 = box
    run: list = []
    for a, b in zip(path, path[1:]):
        if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
            if len(run) >= 2:
                yield run
            run = []
        else:
            if not run:
                run = [a]
            run.append(b)
    if len(run) >= 2:
        yield run


def highway_segments(feats: list, lat: float, lon: float, far_m: float) -> list:
    """[(HSYS, HWY, path)] of the held highways' lines within a reach of a point, as highway_bulk.Index takes them."""
    px, py = _reach_deg(far_m, lat), far_m / 110540.0
    box = (lon - px, lat - py, lon + px, lat + py)
    out = []
    for f in feats:
        b = f.get("bbox")
        if b and (b[2] < box[0] or b[0] > box[2] or b[3] < box[1] or b[1] > box[3]):
            continue
        p = f.get("properties") or {}
        g = f.get("geometry") or {}
        lines = [g["coordinates"]] if g.get("type") == "LineString" else g.get("coordinates", []) if g.get("type") == "MultiLineString" else []
        for line in lines:
            for run in _runs(line, box):
                out.append((str(p.get("HSYS") or ""), str(p.get("HWY") or ""), run))
    return out


def fields(lat: float, lon: float) -> tuple[dict, dict]:
    """(the fields, {layer: the date it was read}) at a point. A layer that is not on disk gives no field and is not
    among the stores: its line then says nothing, as at a parcel the pass never reached."""
    import designations_bulk
    import facilities_bulk
    from highway_bulk import Index
    rec: dict = {}
    stores: dict = {}
    have = held()
    if have[RAIL]:
        stores[RAIL] = _read_date(RAIL)
        segs = facilities_bulk.rail_segments(_rail(), (lon, lat, lon, lat), _reach_deg(facilities_bulk.FAR_M, lat))
        hit = Index(segs, lat).nearest_many([lon], [lat])[0] if segs else None
        if hit is not None and hit[0] <= facilities_bulk.FAR_M:
            d, _net, tag = hit
            owner, subdiv, cls = (tag.split("|") + ["", "", ""])[:3]
            rec["parcel.rail_m"] = round(d, 1)
            if cls:
                rec["parcel.rail_class"] = cls
            if owner:
                rec["parcel.rail_owner"] = owner
            if subdiv:
                rec["parcel.rail_line"] = subdiv
    ov = _overlays()
    if have[MILITARY] and have[RAIL]:
        stores[MILITARY] = _read_date(MILITARY)
        names = [h.get("NAME") for h in ov.hits(lat, lon, "military") if h.get("NAME")]
        rec["parcel.in_military"] = names[0] if names else "NONE"
    if have[ELECTRIC]:
        stores[ELECTRIC] = _read_date(ELECTRIC)
        u, kind = designations_bulk.utility(ov.hits(lat, lon, "electric_territories"))
        rec["parcel.electric_utility"] = u
        if kind:
            rec["parcel.electric_utility_type"] = kind
    if have[TRAFFIC]:
        import traffic_bulk
        stores[TRAFFIC] = _read_date(TRAFFIC)
        near = _points_near(_stations(), lat, lon, traffic_bulk.FAR_M)
        h = facilities_bulk.Points(near, lat).nearest_many([lon], [lat])[0] if near else None
        rec["parcel.aadt_checked_m"] = traffic_bulk.FAR_M
        if h is not None and h[0] <= traffic_bulk.FAR_M and h[1].get("AADT") is not None:
            d, p = h
            rec["parcel.aadt"] = p["AADT"]
            if p.get("YEAR"):
                rec["parcel.aadt_year"] = p["YEAR"]
            if p.get("ROAD"):
                rec["parcel.aadt_road"] = p["ROAD"]
            rec["parcel.aadt_m"] = round(d, 1)
            longest = None
            for prop, field, years in traffic_bulk.SPANS:
                g = traffic_bulk.growth_pct(p.get("AADT"), p.get(prop))
                if g is not None:
                    rec[field] = g
                    longest = years
            if longest:
                rec["parcel.aadt_trend_yr"] = longest
    if have[HIGHWAYS]:
        import highway_bulk
        from environment_bulk import Points
        stores[HIGHWAYS] = _read_date(HIGHWAYS)
        far = highway_bulk.FAR_M
        segs = highway_segments(_highways(), lat, lon, far)
        hit = Index(segs, lat).nearest_many([lon], [lat])[0] if segs else None
        rec["parcel.highway_checked_m"] = far
        if hit is not None:
            # as the pass stamps it: the highway and its name, and the interstate only beside a highway
            d, hsys, hwy = hit
            rec["parcel.highway_m"] = round(d, 1)
            rec["parcel.highway_name"] = highway_bulk.pretty(hwy, hsys)
            ih = [s for s in segs if s[0] == "IH"]
            hit_ih = Index(ih, lat).nearest_many([lon], [lat])[0] if ih else None
            if hit_ih is not None:
                rec["parcel.interstate_m"] = round(hit_ih[0], 1)
        if have[EXITS]:
            stores[EXITS] = _read_date(EXITS)
            near = _points_near(_exits(), lat, lon, far)
            x = Points(near, lat).query([lon], [lat], far)[0] if near else None
            if x is not None and x[0] is not None:
                rec["parcel.interchange_m"] = round(x[0], 1)
                rec["parcel.interchange"] = highway_bulk.exit_label(x[1])
    if have[BRIDGES]:
        import services_bulk
        from environment_bulk import Points
        stores[BRIDGES] = _read_date(BRIDGES)
        rec["parcel.bridge_checked_m"] = services_bulk.BRIDGE_M
        for kind in BRIDGE_KINDS:
            far = services_bulk.RADIUS[kind]
            near = _points_near(_bridges().get(kind, []), lat, lon, far)
            b = Points(near, lat).query([lon], [lat], far, count_within=services_bulk.COUNT.get(kind, (None,))[0])[0] if near else None
            if b is None or b[0] is None:
                continue
            d, props, cnt = b
            key = services_bulk.KEY[kind]
            rec[f"parcel.{key}_m"] = round(d, 1)
            if kind in services_bulk.COUNT and cnt:
                rec[services_bulk.COUNT[kind][1]] = int(cnt)
            rec[f"parcel.{key}"] = props.get("NAME") or f"unnamed {kind}"
            for prop, field in services_bulk.EXTRA.get(kind, {}).items():
                if props.get(prop) is not None:
                    rec[field] = props[prop]
    return rec, stores
