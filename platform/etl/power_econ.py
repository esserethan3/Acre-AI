#!/usr/bin/env python3
"""
power_econ — Industrial Power Economics: what a load at this parcel would pay
for its power, and why — the ERCOT load zone it settles in and the zone's
own prices year by year, the congestion the zone is known for, the
generation mix and the plants and renewables around the site, what is
queued to connect nearby, and the annual cost of the program's load under
scenarios: each recent year's market at the zone, the same load managing
its four coincident peaks, and a renewable power purchase agreement.

    build(rec, target, A=None, P=None, plants=None, queue=None) -> dict
    facts(block) -> [str]

The prices are ERCOT's own 15-minute settlement point prices reduced per
year and zone (data/ercot/power_prices.json, built by
platform/bulk/build_power_prices.py); the mix is EIA-930's daily
generation by source for ERCOT; the retail check is EIA-861M's Texas
industrial average. The charges beside the energy — ancillary services,
the retail adder, the 4CP transmission charge, the TDSP's delivery — and
the load a use draws are assumptions in data/ercot/power_economics.yaml,
each a low and a high. The zone is assigned from the utilities that may
serve the meter and the location; the settlement point on the
interconnection agreement governs. A year's average is what that year did, not a
forecast, and every answer says which year.
"""
from __future__ import annotations
import collections, functools, json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.append(HERE)
import elecprovider                                        # noqa: E402

ASSUMPTIONS = os.path.join(ROOT, "data", "ercot", "power_economics.yaml")
PRICES = os.path.join(ROOT, "data", "ercot", "power_prices.json")
PLANTS = os.path.join(ROOT, "data", "eia", "plants_tx.geojson")
QUEUE = os.path.join(ROOT, "data", "ercot", "queue_by_county.json")
_cache: dict = {}
ZONE_HUB = {"LZ_NORTH": "HB_NORTH", "LZ_HOUSTON": "HB_HOUSTON", "LZ_SOUTH": "HB_SOUTH", "LZ_WEST": "HB_WEST", "LZ_AEN": "HB_SOUTH", "LZ_CPS": "HB_SOUTH", "LZ_LCRA": "HB_SOUTH", "LZ_RAYBN": "HB_NORTH"}
RENEWABLE = ("wind", "solar", "hydro")


def assumptions(path: str | None = None) -> dict:
    p = path or ASSUMPTIONS
    if p not in _cache:
        import yaml
        with open(p, encoding="utf-8") as fh:
            _cache[p] = yaml.safe_load(fh)
    return _cache[p]


def prices(path: str | None = None) -> dict | None:
    p = path or PRICES
    if p not in _cache:
        try:
            with open(p, encoding="utf-8") as fh:
                _cache[p] = json.load(fh)
        except (OSError, ValueError):
            _cache[p] = None
    return _cache[p]


def plants(path: str | None = None) -> list:
    p = path or PLANTS
    if p not in _cache:
        try:
            with open(p, encoding="utf-8") as fh:
                g = json.load(fh)
            out = []
            for f in g.get("features") or []:
                geom = f.get("geometry") or {}
                c = geom.get("coordinates") if geom.get("type") == "Point" else None
                if not c:
                    continue
                pr = f.get("properties") or {}
                out.append({"lon": float(c[0]), "lat": float(c[1]), "name": pr.get("NAME"), "mw": float(pr.get("MW") or 0), "tech": pr.get("TECH"), "techs": pr.get("TECHS") or {}, "ba": pr.get("BA"), "since": pr.get("SINCE"), "retire": pr.get("RETIRE"), "county": pr.get("COUNTY")})
            _cache[p] = out
        except (OSError, ValueError):
            _cache[p] = []
    return _cache[p]


def queue(path: str | None = None) -> dict:
    p = path or QUEUE
    if p not in _cache:
        try:
            with open(p, encoding="utf-8") as fh:
                _cache[p] = json.load(fh)
        except (OSError, ValueError):
            _cache[p] = {}
    return _cache[p]


def _num(v):
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _money(v: float) -> str:
    return f"${v / 1e6:,.1f}M" if abs(v) >= 1e6 else f"${v / 1e3:,.0f}k" if abs(v) >= 1e3 else f"${v:,.0f}"


def _mi(lon1, lat1, lon2, lat2) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@functools.lru_cache(maxsize=4096)
def _knows(name: str, patterns: tuple[str, ...]) -> int | None:
    return next((k for k, p in enumerate(patterns) if re.search(p, name, re.I)), None)


def rule_for(name: str, rules: list[dict]) -> dict:
    """The first rule whose "match" knows a utility by its name, {} where none does. A search asks it of every row, and
    there are some 150 names: each is looked for once."""
    k = _knows(name, tuple(r["match"] for r in rules))
    return {} if k is None else rules[k]


def _beyond(grid: str, lon: float | None, lat: float | None) -> bool:
    """Whether a place lies on the far side of the seam between ERCOT and another grid."""
    return ((grid == "WECC" and lon is not None and lon < -105.5)
            or (grid == "SPP" and lat is not None and (lat > 34.3 or (lon is not None and lon > -95.0 and lat > 32.3)))
            or (grid == "MISO" and lon is not None and lon > -95.15))


def _zone_at(lon: float | None, lat: float | None) -> tuple[str, str]:
    """ERCOT's load zone by the place alone, and how that is said."""
    if lon is None or lat is None:
        return "LZ_NORTH", "no utility and no location; the North zone assumed"
    if lon < -100.3:
        return "LZ_WEST", "no utility matched; the location is in West Texas"
    if -96.3 <= lon <= -94.5 and 28.9 <= lat <= 30.5:
        return "LZ_HOUSTON", "no utility matched; the location is in the Houston region"
    if lat < 29.2:
        return "LZ_SOUTH", "no utility matched; the location is in South Texas"
    return "LZ_NORTH", "no utility matched; the North zone by location"


def _most(votes: collections.Counter) -> list[str]:
    return [k for k, n in votes.items() if n == max(votes.values())]


def zone_for(rec: dict, A: dict | None = None) -> dict:
    """The grid and the load zone the meter settles in, by the utilities that may serve it (elecprovider.who) and the
    location. Where the papers do not settle on one, it is the grid and then the zone that most of them are in. A tie
    goes to the place's own side of the seam, or to the zone of the west, the coast or the south that it lies in, else
    to the cooperatives' zone, since they hold most of the land outside the towns. "sides" lists the grids of all that
    may serve it."""
    A = A or assumptions()
    lon, lat = _num(rec.get("location.lon")), _num(rec.get("location.lat"))
    w = elecprovider.who(rec)
    out = {"hub": None, "utility": elecprovider.said(w.names) or None, "note": None}
    rule = {n: rule_for(n, A.get("utility_keywords") or []) for n in (*w.names, *w.around)}
    county = f"for {w.county} County" if w.county else "here"
    names, where = next(((ns, at) for ns, at in ((w.likely, w.where), (w.names, county), (w.around, county))
                         if any(rule[n] for n in ns)), ((), ""))
    grids = {n: rule[n].get("grid") or "ERCOT" for n in names if rule[n]}
    sides = sorted({*grids.values(), *(rule[n].get("grid") or "ERCOT" for n in w.names if rule[n])})
    every = list(dict.fromkeys(map(elecprovider.spelled, names)))

    def told(held: list[str], alone: str, verb: tuple[str, str], what: str) -> str:
        """'3 of the 5 electric utilities on file for Burnet County are in it', or the only one by its name."""
        n, k = len(every), len(set(map(elecprovider.spelled, held)))
        share = f"{k} of the {n}" if k < n else "both" if n == 2 else f"all {n}"
        return (f"{every[0]} {alone}" if n == 1 else
                f"{share} electric utilities on file {where} {verb[k > 1]} {what}")

    tied = _most(collections.Counter(grids.values())) or ["ERCOT"]
    far = [g for g in tied if _beyond(g, lon, lat)]
    grid = far[0] if far else "ERCOT" if "ERCOT" in tied else tied[0]
    seam = len(tied) > 1 and lon is not None and lat is not None              # the place decided, and is said to
    asks = " — the utility that answers the capacity request says which" if len(sides) > 1 else ""
    if grid != "ERCOT":
        what = f"in {grid}, not ERCOT"
        basis = told([n for n in grids if grids[n] == grid], f"sits {what}", ("sits", "sit"), what)
        return {**out, "grid": grid, "zone": None, "note": (A.get("grids") or {}).get(grid), "sides": sides,
                "basis": basis + ("; the location is on that side of the seam" if seam else "") + asks}

    west = lon is not None and lon < -100.3              # the North zone's companies are in the West zone out there
    zones = {n: "LZ_WEST" if west and rule[n]["zone"] == "LZ_NORTH" else rule[n]["zone"]
             for n in names if grids.get(n) == "ERCOT"}
    zone, basis = _zone_at(lon, lat)
    if zones:
        level = _most(collections.Counter(zones.values()))
        if zone not in level or zone == "LZ_NORTH":
            rural = collections.Counter(z for n, z in zones.items()
                                        if z in level and elecprovider.kind(n) == "cooperative")
            zone = (_most(rural) if rural else level)[0]
        alone = {"stamp": "serves the meter", "alone": f"is the only electric utility on file {where}"}
        basis = told([n for n in zones if zones[n] == zone],
                     alone.get(w.how, f"is the likely electric utility {where}"), ("is", "are"), "in it")
        if west and any(rule[n]["zone"] == "LZ_NORTH" for n in zones if zones[n] == zone):
            basis += "; the location is west of the 100th meridian, in the West zone's territory"
    if len(sides) > 1:
        others = ([n for n in names if grids.get(n) not in (None, "ERCOT")]
                  or [n for n in w.names if rule[n].get("grid")])
        basis += (f"; {elecprovider.said(others, 'and')} {'sit' if len(others) > 1 else 'sits'} outside ERCOT"
                  + ("; near the seam, the location is on ERCOT's side" if seam else "") + asks)
    return {**out, "grid": "ERCOT", "zone": zone, "hub": ZONE_HUB.get(zone), "sides": sides,
            "basis": f"{basis} — the settlement point on the interconnection agreement governs"}


def mix_nearby(lon: float, lat: float, radius_mi: float = 50.0, pl: list | None = None) -> dict:
    """The plants within the radius by technology, and the nearest few."""
    pl = plants() if pl is None else pl
    within = []
    for p in pl:
        d = _mi(lon, lat, p["lon"], p["lat"])
        if d <= radius_mi:
            within.append(dict(p, mi=round(d, 1)))
    mw: dict = {}
    for p in within:
        for t, v in (p.get("techs") or {p.get("tech"): p["mw"]}).items():
            if t:
                mw[t] = mw.get(t, 0.0) + float(v or 0)
    tot = sum(mw.values())
    within.sort(key=lambda p: p["mi"])
    bas = sorted({p["ba"] for p in within if p.get("ba")})
    return {"radius_mi": radius_mi, "n": len(within), "mw": {k: round(v) for k, v in sorted(mw.items(), key=lambda kv: -kv[1])}, "total_mw": round(tot),
            "renewable_share": round(sum(v for k, v in mw.items() if k in RENEWABLE) / tot, 3) if tot else None,
            "nearest": [{"name": p["name"], "tech": p["tech"], "mw": round(p["mw"]), "mi": p["mi"], "since": p.get("since"), "retire": p.get("retire")} for p in within if p["mw"] >= 5][:6],
            "renewables_nearest": [{"name": p["name"], "tech": p["tech"], "mw": round(p["mw"]), "mi": p["mi"]} for p in within if p["tech"] in RENEWABLE and p["mw"] >= 5][:4], "balancing_authorities": bas}


def _rng(lo_hi) -> tuple[float, float]:
    return float(lo_hi[0]), float(lo_hi[1])


def scenarios(target: dict, zone: str, P: dict | None, A: dict, use: str) -> list[dict]:
    """The annual cost of the program's load under each scenario, a low and a high each."""
    mw = _num(target.get("load_mw")) or 0.0
    if mw <= 0 or not zone:
        return []
    lf_lo, lf_hi = _rng((A.get("load_factor") or {}).get(use) or [0.5, 0.7])
    mwh_lo, mwh_hi = mw * 8760 * lf_lo, mw * 8760 * lf_hi
    anc = _rng(A["ancillary_per_mwh"]); ret = _rng(A["retail_adder_per_mwh"]); tcos = _rng(A["tcos_per_kw_yr"]); tdsp = _rng(A["tdsp_per_kw_yr"])
    avoid = _rng((A.get("cp_avoidance") or {}).get(use) or [0, 0])
    out = []

    def one(name: str, energy_lo: float, energy_hi: float, basis: str, avoid_share=(0.0, 0.0), kind="market", year=None):
        e_lo, e_hi = mwh_lo * energy_lo, mwh_hi * energy_hi
        a_lo, a_hi = mwh_lo * (anc[0] + ret[0]), mwh_hi * (anc[1] + ret[1])
        t_lo, t_hi = mw * 1000 * tcos[0] * (1 - avoid_share[1]), mw * 1000 * tcos[1] * (1 - avoid_share[0])
        d_lo, d_hi = mw * 1000 * tdsp[0], mw * 1000 * tdsp[1]
        tot_lo, tot_hi = e_lo + a_lo + t_lo + d_lo, e_hi + a_hi + t_hi + d_hi
        return {"key": name.lower().replace(" ", "_")[:40], "name": name, "kind": kind, "year": year, "basis": basis,
                "energy_per_mwh": [round(energy_lo, 2), round(energy_hi, 2)], "mwh": [round(mwh_lo), round(mwh_hi)],
                "energy": [round(e_lo), round(e_hi)], "ancillary_and_retail": [round(a_lo), round(a_hi)], "transmission_4cp": [round(t_lo), round(t_hi)], "delivery": [round(d_lo), round(d_hi)],
                "total": [round(tot_lo), round(tot_hi)], "per_mwh": [round(tot_lo / mwh_hi, 2), round(tot_hi / mwh_lo, 2)], "per_kw_yr": [round(tot_lo / (mw * 1000), 2), round(tot_hi / (mw * 1000), 2)]}
    Pd = P or {}
    years = sorted(Pd.get("prices") or {})
    zone_years = [y for y in years if zone in (Pd.get("prices") or {}).get(y, {})]
    for y in zone_years:
        z = Pd["prices"][y][zone]
        out.append(one(f"Market {y}", z["mean"], z["mean"], f"the {zone} real-time average that year, ${z['mean']:,.2f}/MWh on a flat load (95th percentile ${z['p95']:,.0f}; {z['share_gt100'] * 100:.1f}% of intervals over $100)", year=y))
    if zone_years:
        y = zone_years[-1]; z = Pd["prices"][y][zone]
        if avoid[1] > 0:
            out.append(one(f"4CP-managed on {y}", z["mean"], z["mean"], f"the same {y} market with the load dropped through the four summer coincident peaks — {avoid[0]:.0%}–{avoid[1]:.0%} of the transmission charge avoided", avoid_share=avoid, kind="managed", year=y))
        ppa = A.get("ppa") or {}
        sh = float(ppa.get("matched_share") or 0.7)
        w = _rng(ppa["wind_per_mwh"]); s = _rng(ppa["solar_per_mwh"]); firm = _rng(ppa["firming_per_mwh"])
        lo = sh * min(w[0], s[0]) + (1 - sh) * z["mean"] + firm[0]; hi = sh * max(w[1], s[1]) + (1 - sh) * z["mean"] + firm[1]
        out.append(one(f"Renewable PPA against {y}", lo, hi, f"{sh:.0%} of the energy under a Texas wind or solar PPA at ${min(w[0], s[0]):,.0f}–{max(w[1], s[1]):,.0f}/MWh plus ${firm[0]:,.0f}–{firm[1]:,.0f} of firming, the rest at the {y} market", kind="ppa", year=y))
    return out


def build(rec: dict, target: dict, A: dict | None = None, P: dict | None = None, pl: list | None = None, q: dict | None = None) -> dict:
    A = A or assumptions()
    P = prices() if P is None else P
    use = str(target.get("use") or "data_center")
    z = zone_for(rec, A)
    lon, lat = _num(rec.get("location.lon")), _num(rec.get("location.lat"))
    nearby = mix_nearby(lon, lat, pl=pl) if lon is not None and lat is not None else None
    county = rec.get("parcel.county")
    qc = (queue() if q is None else q).get(str(county)) if county else None
    zone = z.get("zone")
    by_year = {}
    for y, pts in sorted(((P or {}).get("prices") or {}).items()):
        if zone and zone in pts:
            zz = pts[zone]; hub = pts.get(z.get("hub") or "", {})
            by_year[y] = {"mean": zz["mean"], "p50": zz["p50"], "p95": zz["p95"], "max": zz["max"], "share_neg": zz["share_neg"], "share_gt100": zz["share_gt100"], "share_gt1000": zz["share_gt1000"],
                          "hub_mean": hub.get("mean"), "north_mean": pts.get("LZ_NORTH", {}).get("mean"), "summer_peak_mean": None, "monthly": zz.get("monthly")}
            sh = zz.get("summer_hourly") or []
            h0, h1 = A.get("peak_hours") or [14, 19]
            blk = [v for v in sh[h0:h1] if v is not None]
            if blk:
                by_year[y]["summer_peak_mean"] = round(sum(blk) / len(blk), 2)
    mix = (P or {}).get("mix") or {}
    mix_year = max(mix) if mix else None
    retail = (P or {}).get("retail_tx_industrial") or []
    r12 = [r["cents_per_kwh"] for r in retail[:12]]
    latest_year = max(by_year) if by_year else None
    scen = scenarios(target, zone, P, A, use) if zone else []
    cong = ((A.get("zones") or {}).get(zone) or {}) if zone else {}
    upgrades = {"nearest": rec.get("parcel.grid_upgrade"), "kv": rec.get("parcel.grid_upgrade_kv"), "year": rec.get("parcel.grid_upgrade_year"), "status": rec.get("parcel.grid_upgrade_status"), "m": _num(rec.get("parcel.grid_upgrade_m")), "within_10mi": rec.get("parcel.grid_upgrades_10mi"), "asof": rec.get("parcel.grid_upgrade_asof")}
    return {"use": use, "load_mw": _num(target.get("load_mw")), "grid": z.get("grid"), "zone": zone, "zone_label": cong.get("label"), "hub": z.get("hub"), "zone_basis": z.get("basis"), "grid_note": z.get("note"), "utility": z.get("utility"),
            "prices_by_year": by_year, "latest_year": latest_year, "prices_meta": ((P or {}).get("meta") or {}).get("prices"), "retrieved": ((P or {}).get("meta") or {}).get("retrieved"),
            "mix_ercot": {"year": mix_year, **(mix.get(mix_year) or {})} if mix_year else None, "mix_nearby": nearby,
            "queue": ({"county": county, **{k: qc.get(k) for k in ("queue_mw", "ia_mw", "queue_n", "ia_n", "fuel_mw", "cod_first", "cod_median", "top")}} if qc else None),
            "congestion": {"zone": zone, "note": cong.get("congestion"), "as_of": A.get("congestion_as_of"), "upgrades": upgrades} if zone else None,
            "retail_tx_industrial": {"latest": retail[0] if retail else None, "avg12_cents_per_kwh": round(sum(r12) / len(r12), 2) if r12 else None, "per_mwh": round(sum(r12) / len(r12) * 10, 1) if r12 else None},
            "scenarios": scen, "assumptions_version": A.get("version"),
            "notes": ["A year's zone average is what that year did on a flat load — not a forecast and not a quote; a retail contract, a PPA and the TDSP's tariff set the real figures, and the settlement point on the interconnection agreement sets the zone.",
                      "The transmission charge is billed on the load's share of ERCOT's four summer coincident peaks; a load that can drop through those intervals pays less, and the managed scenario says how much at typical avoidance."]}


def facts(b: dict | None) -> list[str]:
    if not b:
        return []
    out = []
    if b.get("grid") and b["grid"] != "ERCOT":
        out.append(f"outside ERCOT: {b.get('grid_note') or b['grid']} ({b.get('zone_basis')})")
        return out
    by = b.get("prices_by_year") or {}
    ly = b.get("latest_year")
    if ly and by.get(ly):
        z = by[ly]
        yrs = sorted(by)
        series = ", ".join(f"{y} ${by[y]['mean']:,.0f}" for y in yrs)
        out.append(f"{b.get('zone_label') or b.get('zone')} ({b.get('zone')}, {b.get('zone_basis')}): real-time average {series} per MWh" + (f" — {ly}'s 95th percentile ${z['p95']:,.0f}, {z['share_gt100'] * 100:.1f}% of intervals over $100, {z['share_gt1000'] * 100:.2f}% over $1,000, {z['share_neg'] * 100:.1f}% under $0" if z.get("p95") is not None else ""))
        if z.get("north_mean") is not None and b.get("zone") != "LZ_NORTH":
            d = z["mean"] - z["north_mean"]
            out.append(f"{ly}: the zone settled {'$' + format(abs(d), ',.2f') + ('/MWh above' if d > 0 else '/MWh below')} the North zone" + (" — a discount worth having on a flat load" if d < -2 else " — a premium on the same energy" if d > 2 else " — in line with the North"))
        if z.get("summer_peak_mean") and z.get("mean"):
            out.append(f"{ly} summer afternoons (hour-ending 15–19, June–September) averaged ${z['summer_peak_mean']:,.0f}/MWh against the year's ${z['mean']:,.0f} — a load that can drop those hours buys cheaper energy and avoids the 4CP transmission charge")
    else:
        out.append("no zone prices on file — run platform/bulk/build_power_prices.py to read ERCOT's archive")
    sc = b.get("scenarios") or []
    base = next((s for s in sc if s["kind"] == "market" and s.get("year") == ly), None)
    if base:
        out.append(f"{b.get('load_mw'):,.0f} MW at this site on the {ly} market: about {_money(base['total'][0])}–{_money(base['total'][1])} a year all-in (${base['per_mwh'][0]:,.0f}–{base['per_mwh'][1]:,.0f}/MWh; energy {_money(base['energy'][0])}–{_money(base['energy'][1])}, 4CP transmission {_money(base['transmission_4cp'][0])}–{_money(base['transmission_4cp'][1])}, delivery {_money(base['delivery'][0])}–{_money(base['delivery'][1])})")
        man = next((s for s in sc if s["kind"] == "managed"), None); ppa = next((s for s in sc if s["kind"] == "ppa"), None)
        bits = []
        if man:
            bits.append(f"4CP-managed {_money(man['total'][0])}–{_money(man['total'][1])}")
        if ppa:
            bits.append(f"renewable PPA {_money(ppa['total'][0])}–{_money(ppa['total'][1])}")
        if bits:
            out.append("the alternatives: " + "; ".join(bits) + " a year — the market years above say how wide the swing between a cheap year and a tight one runs")
    rt = b.get("retail_tx_industrial") or {}
    if rt.get("avg12_cents_per_kwh"):
        out.append(f"the Texas industrial retail average over the last twelve months on file: {rt['avg12_cents_per_kwh']:.2f} ¢/kWh (${rt['per_mwh']:,.0f}/MWh all-in, EIA-861M) — the figure a smaller customer's bill runs at")
    mx = b.get("mix_ercot")
    if mx and mx.get("share"):
        top = ", ".join(f"{k} {v * 100:.0f}%" for k, v in sorted(mx["share"].items(), key=lambda kv: -kv[1]) if v >= 0.01)
        out.append(f"ERCOT's {mx['year']} generation: {top} — {mx.get('renewable_share', 0) * 100:.0f}% wind, solar and hydro (EIA-930)")
    nb = b.get("mix_nearby")
    if nb and nb.get("n"):
        top = ", ".join(f"{k} {v:,.0f} MW" for k, v in list(nb["mw"].items())[:4])
        nr = nb["nearest"][0] if nb.get("nearest") else None
        out.append(f"within {nb['radius_mi']:.0f} miles: {nb['n']} plants, {nb['total_mw']:,.0f} MW — {top}; {nb['renewable_share'] * 100:.0f}% wind, solar and hydro" + (f"; the nearest is {nr['name']} ({nr['tech']}, {nr['mw']:,.0f} MW, {nr['mi']:.1f} mi)" if nr else "")
                   + (f"; renewables nearest: " + ", ".join(f"{r['name']} ({r['tech']}, {r['mw']:,.0f} MW, {r['mi']:.0f} mi)" for r in nb["renewables_nearest"][:2]) if nb.get("renewables_nearest") else ""))
    elif nb:
        out.append(f"no operating plant within {nb['radius_mi']:.0f} miles (EIA-860)")
    qc = b.get("queue")
    if qc and qc.get("queue_mw"):
        fm = ", ".join(f"{k} {v:,.0f}" for k, v in sorted((qc.get("fuel_mw") or {}).items(), key=lambda kv: -kv[1])[:4])
        out.append(f"queued to connect in {qc['county']} County: {qc['queue_mw']:,.0f} MW in {qc['queue_n']} projects ({fm}), {qc['ia_mw']:,.0f} MW with a signed agreement, first COD {qc.get('cod_first')} — a queue is a request, not a build")
    cg = b.get("congestion")
    if cg and cg.get("note"):
        out.append(f"congestion ({cg['zone']}, as of {cg['as_of']}): {cg['note']}")
        up = cg.get("upgrades") or {}
        if up.get("nearest"):
            out.append(f"the nearest planned transmission project: {up['nearest']}" + (f", {up['m'] / 1609.34:,.1f} mi" if up.get("m") else "") + (f"; {up['within_10mi']} project terminals within 10 mi" if up.get("within_10mi") else "") + f" (ERCOT TPIT{', ' + str(up['asof']) if up.get('asof') else ''})")
    return out


def summary(b: dict | None) -> dict | None:
    """The row for a comparison: the zone, the latest year's mean, the base scenario's all-in figures."""
    if not b:
        return None
    ly = b.get("latest_year"); by = b.get("prices_by_year") or {}
    base = next((s for s in b.get("scenarios") or [] if s["kind"] == "market" and s.get("year") == ly), None)
    return {"grid": b.get("grid"), "zone": b.get("zone"), "latest_year": ly, "mean": (by.get(ly) or {}).get("mean") if ly else None, "p95": (by.get(ly) or {}).get("p95") if ly else None,
            "annual_total": base["total"] if base else None, "per_mwh": base["per_mwh"] if base else None, "renewable_share_nearby": (b.get("mix_nearby") or {}).get("renewable_share"), "queue_mw": (b.get("queue") or {}).get("queue_mw")}
