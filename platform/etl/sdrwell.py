"""Technical records from TWDB's Submitted Drillers Reports, read at
render time from data/water/sdr_tech/<county>.json
(build_sdr_tech.py).

What a driller wrote on one form on one day at one well: the depth to
water measured while the well was being made, the yield the driller got
and the kind of test that produced it, and the water-bearing strata
logged with the driller's own word for the water.

The detail is sharded by county because the statewide set is 434,316
wells; a lookup loads the one county it needs. That also bounds the
search: the nearest well this module can find is the nearest well *in
the parcel's county*, and the clause says so rather than implying a
statewide search.

An SDR record is keyed by WellReportTrackingNumber. That is not a GWDB
StateWellNumber and this module never equates the two.

Nothing is stamped from here.
"""
from __future__ import annotations

import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                          # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "sdr_tech.json")
SHARDS = os.path.join(ROOT, "data", "water", "sdr_tech")
RADIUS_M = 2 * pointgrid.MILE_M
MAX_SHOWN = 2

# Most SDR tests are not pumping tests. The gloss says what each kind is
# in the fewest words that keep it honest.
GLOSS = {
    "Pump": "a pumping test",
    "Jetted": "a figure taken while the hole was being jetted, not a pumping test",
    "Bailer": "a figure taken by bailing the hole, not a pumping test",
    "Estimated": "an estimate, not a measurement",
    "Other": "a test the report describes only in free text",
    "Unknown": "a test whose kind the report does not record",
}


@functools.lru_cache(maxsize=1)
def _index():
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=8)
def _shard(county: str):
    """(points, grid, wells) for one county, or empty where there is none."""
    name = str(county or "").strip().replace(" County", "").strip()
    if not name:
        return [], {}, {}
    path = os.path.join(SHARDS, name.replace("/", "-") + ".json")
    if not os.path.exists(path):
        return [], {}, {}
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    pts = [{"tn": p[0], "lat": p[1], "lon": p[2]} for p in d.get("points") or []]
    return pts, pointgrid.grid(pts), d.get("wells") or {}


def reload() -> None:
    _index.cache_clear()
    _shard.cache_clear()


def meta() -> dict:
    return _index().get("meta") or {}


def county_summary(county) -> dict | None:
    name = str(county or "").strip().replace(" County", "").strip()
    return (_index().get("counties") or {}).get(name)


def nearest(lat, lon, county, radius_m: float = RADIUS_M) -> tuple | None:
    """(tracking number, metres, record) for the closest reported well in
    the parcel's own county that carries a technical record."""
    pts, g, wells = _shard(county)
    if not pts:
        return None
    hits = pointgrid.within(pts, g, lat, lon, radius_m)
    for i, m in hits:
        tn = pts[i]["tn"]
        rec = wells.get(tn)
        if rec:
            return tn, m, rec
    return None


def _mi(m: float) -> str:
    return f"{m:,.0f} m" if m < 1609 else f"{m / pointgrid.MILE_M:,.1f} mi"


def _n(v, d=0) -> str:
    v = float(v)
    s = f"{v:,.0f}" if v >= 100 else f"{v:,.{d}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def level_clause(rec: dict) -> str:
    """Depth to water measured while the well was being made."""
    rows = [r for r in (rec.get("levels") or []) if "ft" in r or "artesian_gpm" in r]
    if not rows:
        return ""
    rows = sorted(rows, key=lambda r: r.get("date") or "")
    r = rows[-1]
    # 15,760 rows carry both a depth to water and an artesian flow, which
    # cannot both describe the same instant. The clause reports them as two
    # figures the form records, and does not reconcile them.
    bits = []
    if "ft" in r:
        bits.append(f"a water level of {_n(r['ft'])} ft below land surface")
    if r.get("artesian_gpm"):
        bits.append(f"an artesian flow of {_n(r['artesian_gpm'])} gpm")
    when = r.get("date")
    s = ("the report records " + " and ".join(bits)
         + (f", dated {when}" if when else ", on a date the report leaves blank"))
    meth = (r.get("method") or "").strip()
    if meth and meth.lower() != "unknown":
        s += f" ({meth.lower()})"
    if len(rows) > 1:
        s += f"; {len(rows) - 1} other level reading{'s' if len(rows) != 2 else ''} on the same report"
    return s + " — taken while the well was being made, not today's level and not the aquifer's"


def _one_test(t: dict) -> str:
    form = t.get("form") or ""
    if form == "range":
        y = f"{_n(t['gpm_low'])}–{_n(t['gpm_high'])} gpm (reported as a band)"
    elif form == "reported zero":
        y = "0 gpm, which is what the report states"
    else:
        pre = {"at least": "at least ", "approximate": "about "}.get(form, "")
        y = f"{pre}{_n(t.get('gpm', 0))} gpm"
    s = y
    if t.get("drawdown_ft") is not None:
        s += f", {_n(t['drawdown_ft'])} ft drawdown"
    if t.get("hours") is not None:
        s += f" over {_n(t['hours'], 2)} h"
    kind = t.get("type") or "Unknown"
    s += f" — recorded as {kind}"
    if kind == "Other" and t.get("type_detail"):
        s += f" ({t['type_detail']})"
    elif kind != "Pump" and GLOSS.get(kind):
        s += f", {GLOSS[kind]}"
    if t.get("specific_capacity_gpm_ft") is not None:
        s += f", {t['specific_capacity_gpm_ft']:,.2f} gpm per foot of drawdown at that one test"
    return s


def test_clause(rec: dict) -> str:
    ts = rec.get("tests") or []
    if not ts:
        return ""
    shown = ts[:MAX_SHOWN]
    more = len(ts) - len(shown)
    tail = f"; {more} other test{'s' if more != 1 else ''} on the report" if more > 0 else ""
    return ("; ".join(_one_test(t) for t in shown) + tail
            + " — what that well produced during that test, not a sustained rate and not what a new well would make")


def strata_clause(rec: dict) -> str:
    """The water-bearing strata the driller logged. WaterType is free text
    and drillers write different kinds of thing in it — a judgement about
    the water ("Fresh", "Good"), or an aquifer name ("Trinity") — so the
    word is quoted and never read as a measurement or a formation call."""
    rows = [r for r in (rec.get("strata") or []) if r.get("top_ft") is not None or r.get("water")]
    if not rows:
        return ""
    bits = []
    for r in rows[:3]:
        if r.get("top_ft") is not None and r.get("bottom_ft") is not None:
            d = f"{_n(r['top_ft'])}–{_n(r['bottom_ft'])} ft"
        elif r.get("top_ft") is not None:
            d = f"from {_n(r['top_ft'])} ft"
        else:
            d = "at an unstated depth"
        bits.append(f"{d}" + (f', the driller wrote "{r["water"]}"' if r.get("water") else ""))
    more = len(rows) - len(bits)
    tail = f"; {more} more" if more > 0 else ""
    return ("water-bearing strata logged " + "; ".join(bits) + tail
            + " — the driller's own words on the form, not a measured concentration and not a formation call")


def clause(lat, lon, county) -> str | None:
    """The site line, or None where the county has no reported well within
    the radius."""
    md = meta()
    if not md:
        return None
    hit = nearest(lat, lon, county)
    if not hit:
        s = county_summary(county)
        if not s:
            return None
        return (f"no driller's report with a technical record within {RADIUS_M / pointgrid.MILE_M:,.0f} mi of the "
                f"centroid, though {s['wells']:,} reported wells in the county carry one "
                f"(TWDB Submitted Drillers Reports, read {md.get('built') or 'undated'}) — a statement about the "
                "reports on file, not about water here")
    tn, m, rec = hit
    parts = [p for p in (level_clause(rec), test_clause(rec), strata_clause(rec)) if p]
    if not parts:
        return None
    head = (f"the nearest reported well in the county is {_mi(m)} away (SDR report {tn}); there ")
    return (head + ". ".join(parts) + f" (TWDB Submitted Drillers Reports, read {md.get('built') or 'undated'}) — "
            "one driller's report on one well, never this parcel's water; the search covers the parcel's own county")
