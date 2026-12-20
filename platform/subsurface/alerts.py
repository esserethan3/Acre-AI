"""Water opportunity alerts: a supply location a person saves, and the horizontal permits filed near it since a date,
with the completion water they would take as a range and a research priority worked out from countable factors.

WHAT THE PERSON STATES (nothing here is assumed): the place (latitude and longitude) and a label; the supply it can
deliver, in barrels a day, from the owner's own figures; the farthest it would move water; the counties it serves
and the operator numbers to watch, if any; the least project demand worth a look; and the date from which permits
count as new (a year before the records were taken, unless stated).

WHAT IS READ. The wells store's horizontal permits with no completion on file, whose surface location lies within the
distance and whose permit was issued since the date; each permit's planned lateral as its locations and permitted
depth imply (trajectory.py's construction, the same as the 3D scene's planned wells); and the completion water a
lateral foot that the area's own completed horizontals report (FracFocus base water over the perforated length:
the 10th, 50th and 90th percentiles of those within the distance). The held permit record carries no operator
number, so an operator filter is said not to apply rather than applied.

THE ALERT. Its sentences say how many permits, their combined planned lateral, and the demand range, and that
freshwater requirements and timing are unverified. It is due when a permit the person has not yet acknowledged
matches and the median demand reaches the stated least demand; acknowledged permits are kept apart from new ones.

THE PRIORITY. A research priority for where to look first, from 0 to 100: a weighted sum of factors each between
nought and one, every weight stated and every factor shown. It is not a valuation, a likelihood or a forecast.
Factors that cannot be worked out from the records here (existing infrastructure, regulatory considerations) are
listed as not scored, never given a value.

NOTHING IS SENT. An alert is read in the page; notes and a follow-up status are kept with it in the workspace.

Table (created when the module is bound; additive; ROLLBACK drops it):
    subsurface_water_alerts  one saved supply location: what the person stated, the permits acknowledged, notes,
                             the follow-up status, who made it (user id), when
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import statistics
import time
from functools import lru_cache

from . import geodesy, store, trajectory, water as W

STATUSES = ("watching", "researching", "in discussion", "closed")
FRESH_DAYS = 180
WEIGHTS = {
    "permits": 0.20,  # how many new permits, against eight
    "lateral": 0.20,  # their combined planned lateral, against 80,000 ft
    "distance": 0.15,  # how near the nearest is, against the farthest the supply would move water
    "demand_vs_supply": 0.15,  # the median demand against a year of the stated supply
    "intensity_evidence": 0.10,  # how many disclosed completions the intensity rests on, against twenty
    "recent": 0.10,  # the share issued in the last 180 days of the records
    "completeness": 0.10,  # the share of permits whose lateral could be worked out
}
NOT_SCORED = {
    "existing_infrastructure": "the Commission's pipelines are listed beside the alert where an area's read reaches "
                               "the supply, not scored until a source is agreed; pits and transfer routes are not held",
    "regulatory": "the groundwater district's rules are read in the property's water read, not scored here",
}

SCHEMA = """
create table if not exists subsurface_water_alerts (id integer primary key, workspace_id integer not null,
    label text not null, lat real not null, lon real not null, supply_bpd real, max_miles real not null,
    counties_json text not null, operators_json text not null, min_demand_bbl real not null, since text,
    status text not null check (status in ('watching', 'researching', 'in discussion', 'closed')),
    acknowledged_json text not null, acknowledged_at real, notes_json text not null, created_by integer,
    created_at real not null);
create index if not exists subsurface_water_alerts_ws on subsurface_water_alerts (workspace_id, status);
"""
ROLLBACK = "drop table if exists subsurface_water_alerts;"


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


@lru_cache(maxsize=1)
def county_names() -> dict:
    """{"317": "Martin"}: the Texas county codes the API number carries, from the portal's county map."""
    p = os.path.join(store.ROOT, "platform", "app", "tx", "counties.geojson")
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {f["properties"]["fips"][2:]: f["properties"]["name"] for f in d.get("features") or []
            if (f.get("properties") or {}).get("fips")}


def default_since() -> str:
    ret = (store.as_of().get("retrieved") or store.as_of().get("built") or "")[:10]
    try:
        d = dt.date.fromisoformat(ret)
    except ValueError:
        d = dt.date.today()
    return (d - dt.timedelta(days=365)).isoformat()


def check_inputs(d: dict) -> dict:
    """What the person stated, checked; a ValueError says which and why."""
    def num(k, lo, hi, need=True):
        v = d.get(k)
        if v in (None, ""):
            if need:
                raise ValueError(f"{k} is needed")
            return None
        if isinstance(v, bool):
            raise ValueError(f"{k} is a number")
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{k} is a number") from None
        if not lo <= v <= hi:
            raise ValueError(f"{k} is from {lo:g} to {hi:g}")
        return v

    label = str(d.get("label") or "").strip()[:120]
    if not label:
        raise ValueError("label is needed: what the person calls this supply")
    lat, lon = num("lat", 25.5, 36.6), num("lon", -106.7, -93.4)
    names = county_names()
    counties = [str(c).strip().zfill(3) for c in d.get("counties") or [] if str(c).strip()]
    for c in counties:
        if names and c not in names:
            raise ValueError(f"county {c} is not a Texas county code (three digits, as in the API number)")
    ops = [str(o).strip() for o in d.get("operators") or [] if str(o).strip()]
    if any(not o.isdigit() or len(o) > 6 for o in ops):
        raise ValueError("operators are Commission operator numbers (P-5), digits only")
    since = str(d.get("since") or "") or None
    if since:
        try:
            dt.date.fromisoformat(since)
        except ValueError:
            raise ValueError("since is a date, YYYY-MM-DD") from None
    return {"label": label, "lat": lat, "lon": lon, "supply_bpd": num("supply_bpd", 1, 10_000_000, need=False),
            "max_miles": num("max_miles", 0.5, 25), "counties": counties, "operators": ops,
            "min_demand_bbl": num("min_demand_bbl", 0, 1e10, need=False) or 0.0, "since": since}


def _elev(r: dict):
    e = r.get("elev")
    v = e[0] if isinstance(e, list) and e else e
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def evaluate(a: dict, today_records: dict | None = None) -> dict:
    """The permits near a saved supply, the demand they would carry, the alert's sentences and its priority."""
    since = a.get("since") or default_since()
    frame = geodesy.Frame(round(a["lat"], 6), round(a["lon"], 6))
    miles = a["max_miles"]
    dlat = miles / 69.0
    dlon = miles / (69.0 * math.cos(math.radians(a["lat"])))
    rs = store.in_box(a["lon"] - dlon, a["lat"] - dlat, a["lon"] + dlon, a["lat"] + dlat)
    elevs = [e for e in (_elev(r) for r in rs) if e is not None]
    ground = statistics.median(elevs) if elevs else None
    names = county_names()
    permits, done = [], []
    for r in rs:
        if r.get("lat") is None or r.get("lon") is None or not r.get("horizontal"):
            continue
        x, y = frame.to_local(r["lon"], r["lat"])
        d_mi = math.hypot(x, y) / 5280.0
        if d_mi > miles:
            continue
        code = str(r["api"])[:3]
        if trajectory.drilled(r):
            f: dict = r["frac"] if isinstance(r.get("frac"), dict) else {}
            lat_ft, gal = r.get("lateral_ft"), f.get("water_gal")
            if gal and lat_ft and lat_ft >= 1000:
                done.append(gal / lat_ft)
            continue
        hz = r.get("hz_permit") if isinstance(r.get("hz_permit"), dict) else None
        issued = (hz or {}).get("issued")
        if not issued or issued < since:
            continue
        if a.get("counties") and code not in a["counties"]:
            continue
        t = trajectory.build(r, frame, ground)
        L = (t.get("derived") or {}).get("lateral_horizontal_model_ft")
        permits.append({"api": f"42-{code}-{str(r['api'])[3:]}", "issued": issued, "county": names.get(code, code),
                        "distance_mi": round(d_mi, 2), "lateral_ft": round(L) if L else None,
                        "permitted_td_ft": (hz or {}).get("permitted_td")})
    permits.sort(key=lambda p: (p["distance_mi"], p["api"]))
    ints = None
    if done:
        g = sorted(done)
        ints = {"n": len(g), "low_gal_per_ft": W._pct(g, 0.10), "median_gal_per_ft": statistics.median(g),
                "high_gal_per_ft": W._pct(g, 0.90)}
    lat_total = sum(p["lateral_ft"] or 0 for p in permits)
    with_lat = [p for p in permits if p["lateral_ft"]]
    demand = None
    if ints and with_lat:
        demand = {k: round(ints[f"{k}_gal_per_ft"] * lat_total / W.GAL_PER_BBL / 1000.0) * 1000
                  for k in ("low", "median", "high")}
    acked = set(a.get("acknowledged") or [])
    new = [p for p in permits if p["api"] not in acked]
    ret = (store.as_of().get("retrieved") or "")[:10]
    fresh_cut = (dt.date.fromisoformat(ret) - dt.timedelta(days=FRESH_DAYS)).isoformat() if ret else None
    factors = {
        "permits": min(1.0, len(new) / 8.0),
        "lateral": min(1.0, sum(p["lateral_ft"] or 0 for p in new) / 80000.0),
        "distance": max(0.0, 1.0 - (min((p["distance_mi"] for p in new), default=miles) / miles)) if new else 0.0,
        "demand_vs_supply": (min(1.0, demand["median"] / (a["supply_bpd"] * 365.0)) if demand and a.get("supply_bpd")
                             else None),
        "intensity_evidence": min(1.0, (ints or {}).get("n", 0) / 20.0),
        "recent": (sum(1 for p in new if fresh_cut and p["issued"] >= fresh_cut) / len(new)) if new else 0.0,
        "completeness": (len([p for p in new if p["lateral_ft"]]) / len(new)) if new else 0.0,
    }
    scored = {k: v for k, v in factors.items() if v is not None}
    wsum = sum(WEIGHTS[k] for k in scored)
    priority = round(100.0 * sum(WEIGHTS[k] * v for k, v in scored.items()) / wsum) if wsum else 0
    n = len(permits)
    s = "" if n == 1 else "s"
    words = [f"{n} horizontal permit{s} {'has' if n == 1 else 'have'} been filed within {miles:g} miles of "
             f"{a['label']} since {since}" + (f", {len(new)} of them new since last acknowledged" if acked else "")
             + "."]
    if n:
        words.append(f"Combined planned lateral is {lat_total:,} ft"
                     + ("" if len(with_lat) == n else f" ({n - len(with_lat)} without a lateral worked out)") + ".")
    if demand and ints:
        words.append(f"At the completion water a lateral foot the area's {ints['n']} disclosed completions report, "
                     f"completing them would take {demand['low']:,} to {demand['high']:,} barrels (median "
                     f"{demand['median']:,}).")
    elif n:
        words.append("No completed horizontal within the distance discloses its water, so no demand range is given.")
    words.append("Actual freshwater requirements and completion timing remain unverified.")
    if not new:
        due = False
    elif demand is None:
        due = not a.get("min_demand_bbl")
    else:
        due = demand["median"] >= (a.get("min_demand_bbl") or 0)
    notes = []
    try:
        from . import districts as GCD

        held = GCD.at_point(a["lat"], a["lon"])
        notes.append(f"On TCEQ's district layer the supply location lies in {' and '.join(held)}; the district's "
                     "rules are read in the property's water read, not scored here." if held else
                     "On TCEQ's district layer the supply location lies outside every groundwater district; the "
                     "Commission's and TCEQ's rules still apply, and none is scored here.")
    except (OSError, ValueError, ImportError):
        pass
    try:
        from . import pipelines as PIPE

        near = PIPE.near_point(a["lat"], a["lon"])
        if near and near["nearest"]:
            said = "; ".join(f"{c.lower()} {v['miles']:.2f} mi" + (" (a nearer one may lie past the read's edge)"
                                                                     if v["beyond_room"] else "")
                             for c, v in near["nearest"].items())
            notes.append(f"On the Commission's pipeline layer (read {near['read']}), the nearest line in service of "
                         f"each commodity to the supply location: {said}. Listed, not scored: nearness is not "
                         "capacity or a right to connect, and water lines are not on the layer.")
        elif near:
            notes.append(f"The Commission's pipeline layer, read {near['read']} round the supply location, holds no "
                         "line in service there; water lines are not on the layer.")
    except (OSError, ValueError, KeyError, ImportError):
        pass
    if a.get("operators"):
        notes.append("The held permit record carries no operator number: the operator filter cannot be applied to "
                     "permits, so it is not.")
    if not a.get("supply_bpd"):
        notes.append("No supply rate is stated: demand against supply is not scored.")
    return {
        "since": since,
        "permits": [dict(p, new=p["api"] not in acked) for p in permits],
        "count": n,
        "new": len(new),
        "lateral_ft_total": lat_total,
        "intensity": ints,
        "demand_bbl": demand,
        "message": " ".join(words),
        "due": due,
        "priority": {"score": priority,
                     "factors": {k: (None if v is None else round(v, 3)) for k, v in factors.items()},
                     "weights": WEIGHTS, "not_scored": NOT_SCORED,
                     "said_as": "a research priority for where to look first, from countable factors with stated "
                     "weights: not a valuation, a likelihood or a forecast"},
        "notes": notes,
        "records": store.as_of(),
        "is_not": "a forecast of drilling or of water purchases, a contract, or a commitment of supply; nothing is "
        "sent",
    }


# ----------------------------------------------------------------------------------------------------- store --
def row_to_alert(row: dict) -> dict:
    return {"id": row["id"], "label": row["label"], "lat": row["lat"], "lon": row["lon"],
            "supply_bpd": row["supply_bpd"], "max_miles": row["max_miles"],
            "counties": json.loads(row["counties_json"]), "operators": json.loads(row["operators_json"]),
            "min_demand_bbl": row["min_demand_bbl"], "since": row["since"], "status": row["status"],
            "acknowledged": json.loads(row["acknowledged_json"]), "acknowledged_at": row["acknowledged_at"],
            "notes": json.loads(row["notes_json"]), "created_at": row["created_at"], "created_by": row["created_by"]}


def save(x, *, workspace_id: int, user_id, a: dict) -> int:
    return x("insert into subsurface_water_alerts (workspace_id, label, lat, lon, supply_bpd, max_miles, "
             "counties_json, operators_json, min_demand_bbl, since, status, acknowledged_json, notes_json, "
             "created_by, created_at) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'watching', '[]', '[]', ?, ?)",
             (workspace_id, a["label"], a["lat"], a["lon"], a["supply_bpd"], a["max_miles"],
              json.dumps(a["counties"]), json.dumps(a["operators"]), a["min_demand_bbl"], a["since"], user_id,
              time.time()))
