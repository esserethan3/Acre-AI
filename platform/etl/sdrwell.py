"""Technical records from TWDB's Submitted Drillers Reports, read at
render time from data/water/sdr_tech/<county>.json
(build_sdr_tech.py).

What a driller wrote on one form on one day at one well: the depth to
water measured while the well was being made, the yield the driller got
and the kind of test that produced it, and the water-bearing strata
logged with the driller's own word for the water.

The detail is sharded by county because the statewide set is 434,316
wells and a lookup should not load 76 MB to answer one question.

THE SHARDING USED TO BOUND THE ANSWER, AND THAT WAS WRONG. The lookup
loaded the parcel's own county and nothing else, so a tract near a
county line was told about a well miles away inside its county while a
nearer one sat just over the boundary. County lines are not
hydrogeology; a driller's report 400 m away is the better evidence
whichever county recorded it.

The search now covers every shard whose extent comes within the radius
of the point. A bounding-box index over the 254 shards (built once and
cached beside them) says which those are, so a lookup still loads one
or two shards rather than all of them. Where the nearest well is over
the line, the clause names the county it came from.

An SDR record is keyed by WellReportTrackingNumber. That is not a GWDB
StateWellNumber and this module never equates the two.

Nothing is stamped from here.
"""
from __future__ import annotations

import functools
import gzip
import math
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                         # noqa: E402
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


# Eight was enough when a lookup only ever touched the parcel's own county.
# A cross-county lookup asks one or two neighbours as well, and a render that
# walks a county's parcels revisits the same handful of shards constantly, so
# the cache holds enough for a boundary neighbourhood without growing unbounded.
# The reports are held packed (packedrows, 2026-12-25): 21 counties' shards held
# as objects had taken 850 MB of a portal that had answered for twelve counties.
@functools.lru_cache(maxsize=24)
def _shard(county: str):
    """(points, grid, wells) for one county, or empty where there is none."""
    name = str(county or "").strip().replace(" County", "").strip()
    if not name:
        return [], {}, packedrows.Keyed()
    path = os.path.join(SHARDS, name.replace("/", "-") + ".json.gz")
    if not os.path.exists(path):
        return [], {}, packedrows.Keyed()
    d = packedrows.load(path, "wells", {"points": {"fields": ("tn", "lat", "lon"), "at": ("lat", "lon")}})
    pts = pointgrid.Points.of(d.get("points"))
    return pts, pointgrid.grid(pts), d.get("wells") or packedrows.Keyed()


def reload() -> None:
    _index.cache_clear()
    _shard.cache_clear()


def record(county, tracking) -> dict | None:
    """One report's technical record by its WellReportTrackingNumber, from the shard of the county the report names;
    None where the shard holds no technical detail for it."""
    return (_shard(county)[2] or {}).get(str(tracking or "").strip()) or None


def records(wanted) -> list:
    """record for each (county, tracking number), in the order given. Hundreds round some places: a shard's are read
    in the order filed, so that each block of it is read once."""
    want = [(county, str(tracking or "").strip()) for county, tracking in wanted]
    held = {c: _shard(c)[2].many(t for c2, t in want if c2 == c) for c in dict.fromkeys(c for c, _t in want)}
    return [held[c].get(t) or None for c, t in want]


def meta() -> dict:
    return _index().get("meta") or {}


def county_summary(county) -> dict | None:
    name = str(county or "").strip().replace(" County", "").strip()
    return (_index().get("counties") or {}).get(name)


CELLS = os.path.join(SHARDS, "_cells.json")


def _county_name(county) -> str:
    return str(county or "").strip().replace(" County", "").strip()


@functools.lru_cache(maxsize=1)
def _cells() -> dict:
    """{"row,col": [county, ...]} — which shards actually have a well in each
    0.1-degree cell, built once and cached beside the shards.

    A BOUNDING BOX WAS THE OBVIOUS INDEX AND IT DOES NOT WORK HERE. These
    shards are not spatially compact: the median shard spans 1.69 by 1.90
    degrees against a Texas county's half-degree, and the widest — Moore —
    spans 6.3 by 7.85. Not one of the 680,653 points lies outside Texas, so
    this is not a handful of bad coordinates to filter out; the shard a report
    is filed under simply does not bound where the well is. A box index over
    them offered 34 candidate counties for a point in Llano and made a lookup
    slower than the whole-state scan it was meant to avoid.

    Occupied cells are exact where a box is not: a shard is a candidate only if
    it has a well in a cell the search actually touches.
    """
    if os.path.exists(CELLS):
        try:
            with open(CELLS, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            pass                                   # rebuild below
    out: dict = {}
    if not os.path.isdir(SHARDS):
        return out
    for fn in sorted(os.listdir(SHARDS)):
        if not fn.endswith(".json.gz"):
            continue
        name = fn[: -len(".json.gz")]
        try:
            with gzip.open(os.path.join(SHARDS, fn), "rt", encoding="utf-8") as fh:
                pts = (json.load(fh) or {}).get("points") or []
        except (OSError, ValueError):
            continue
        seen = set()
        for p in pts:
            try:
                key = f"{int(math.floor(p[1] / pointgrid.CELL))},{int(math.floor(p[2] / pointgrid.CELL))}"
            except (TypeError, ValueError, IndexError):
                continue
            if key not in seen:
                seen.add(key)
                out.setdefault(key, []).append(name)
    try:
        with open(CELLS, "w", encoding="utf-8") as fh:
            json.dump(out, fh, separators=(",", ":"))
    except OSError:
        pass                                       # a read-only tree still works
    return out


def _candidates(lat, lon, radius_m: float, county=None) -> list:
    """Every shard with a well in a cell this search touches, the parcel's own
    county first so a tie goes to it."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    cells = _cells()
    # Only the cells a circle of radius_m can reach: a row span in latitude
    # degrees, a column span widened by 1/cos(lat). A wider box (it was ±2
    # cells, ~55 km, for a 2-mile search) pulled in every shard with one
    # mislocated well nearby — 18 counties' files for one Comal parcel.
    lat_deg = radius_m / 110_000.0                 # under a degree's true length: errs wide
    lon_deg = lat_deg / max(math.cos(math.radians(la)), 0.1)
    r_lo, r_hi = int(math.floor((la - lat_deg) / pointgrid.CELL)), int(math.floor((la + lat_deg) / pointgrid.CELL))
    c_lo, c_hi = int(math.floor((lo - lon_deg) / pointgrid.CELL)), int(math.floor((lo + lon_deg) / pointgrid.CELL))
    names = set()
    for r in range(r_lo, r_hi + 1):
        for c in range(c_lo, c_hi + 1):
            names.update(cells.get(f"{r},{c}") or ())
    own = _county_name(county)
    if own:
        names.add(own)                             # always ask the parcel's own county
    return sorted(names, key=lambda n: (n != own, n))


def nearest(lat, lon, county, radius_m: float = RADIUS_M) -> tuple | None:
    """(tracking number, metres, record) for the closest reported well with a
    technical record, in ANY county whose shard reaches this point.

    A fourth element carries the county the well was found in, so the caller
    can say when the evidence came from over the line.
    """
    best = None
    for name in _candidates(lat, lon, radius_m, county):
        pts, g, wells = _shard(name)
        if not pts:
            continue
        for i, m in pointgrid.within(pts, g, lat, lon, radius_m):
            if best is not None and m >= best[1]:
                break                              # hits are nearest-first
            rec = wells.get(pts[i]["tn"])
            if rec:
                best = (pts[i]["tn"], m, rec, name)
                break
    return best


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


def screen_clause(rec: dict) -> str:
    """The intervals the casing table marks as screen or perforation — where
    water enters the well. A casing row whose type the report leaves blank
    is not counted either way."""
    scr = rec.get("screened") or []
    if not scr:
        cas = rec.get("casing") or []
        typed = [c for c in cas if (c.get("kind") or "").strip()]
        if cas and not typed:
            return ("the report gives casing but states no casing type on any run, so where water enters is not "
                    "recorded")
        return ""
    spans = []
    for top, bot, kind in scr[:3]:
        spans.append(f"{_n(top)}–{_n(bot)} ft" if bot is not None else f"from {_n(top)} ft")
    more = len(scr) - len(spans)
    return ("water enters through " + ", ".join(spans) + (f" and {more} more run{'s' if more != 1 else ''}" if more else "")
            + f" ({scr[0][2].lower()})")


# build_sdr_tech.lithology keeps 60 characters of each interval description and counts the ones it trims
DESC_KEPT = 60


def _desc(d: str) -> str:
    """A driller's description as the store keeps it, a trimmed one marked: one of the full 60 characters may
    run on in TWDB's file, so it ends in an ellipsis, and the space or comma the cut left is dropped."""
    s = d.rstrip(" ,;:")
    return s + "…" if len(d) >= DESC_KEPT else s


def log_clause(rec: dict) -> str:
    """The driller's own interval descriptions."""
    rows = [r for r in (rec.get("lithology") or []) if r.get("desc")]
    if not rows:
        return ""
    shown = rows[:6]
    depths = [r["bottom_ft"] for r in rows if r.get("bottom_ft") is not None]
    depths += [r["top_ft"] for r in rows if r.get("top_ft") is not None]
    deepest = max(depths) if depths else None
    bits = []
    for r in shown:
        if r.get("top_ft") is not None and r.get("bottom_ft") is not None:
            bits.append(f"{_n(r['top_ft'])}–{_n(r['bottom_ft'])} ft {_desc(r['desc'])}")
        else:
            bits.append(_desc(r["desc"]))
    more = len(rows) - len(shown)
    # Many logs carry the depths inside the description text and leave the
    # depth columns blank; then there is no bottom to name and none is
    # invented.
    tail = ""
    if more:
        tail = f"; {more} more interval{'s' if more != 1 else ''}"
        if deepest:
            tail += f" to {_n(deepest)} ft"
    return ("the driller logged " + "; ".join(bits) + tail
            + " — one driller's description of one hole, not the aquifer's extent or what lies under this parcel")


def injurious_clause(rec: dict) -> str:
    """What the report flags as harmful in the water, natural or man-made."""
    rows = rec.get("injurious") or []
    if not rows:
        return ""
    bits = []
    for r in rows[:3]:
        what = r.get("man_made") or r.get("natural") or ""
        detail = r.get("man_made_detail") or r.get("natural_detail") or ""
        src = "man-made" if r.get("man_made") else "naturally occurring"
        where = ""
        if r.get("top_ft") is not None and r.get("bottom_ft") is not None:
            where = f" between {_n(r['top_ft'])} and {_n(r['bottom_ft'])} ft"
        elif r.get("top_ft") is not None:
            where = f" from {_n(r['top_ft'])} ft"
        bits.append(f"{what}{' (' + detail + ')' if detail and what.lower() == 'other' else ''}, {src}{where}")
    return ("the driller flagged injurious water: " + "; ".join(bits)
            + " — what one report recorded at that well, on the form's own list, never a measured concentration and "
              "never a finding about this parcel")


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
                f"centroid in any county, though {s['wells']:,} reported wells in the parcel's own county carry one "
                f"(TWDB Submitted Drillers Reports, read {md.get('built') or 'undated'}) — a statement about the "
                "reports on file, not about water here")
    tn, m, rec, found_in = hit
    parts = [p for p in (level_clause(rec), test_clause(rec), screen_clause(rec), strata_clause(rec),
                         injurious_clause(rec), log_clause(rec)) if p]
    if not parts:
        return None
    own = _county_name(county)
    # A well over the county line is the better evidence when it is nearer, and
    # the reader is told which county recorded it rather than left to assume.
    where = (f"in {found_in} County, over the line from {own}," if own and found_in and found_in != own
             else "in the county")
    head = (f"the nearest reported well {where} is {_mi(m)} away (SDR report {tn}); there ")
    return (head + ". ".join(parts) + f" (TWDB Submitted Drillers Reports, read {md.get('built') or 'undated'}) — "
            "one driller's report on one well, never this parcel's water; the search covers every county "
            f"within {RADIUS_M / pointgrid.MILE_M:,.0f} mi of the centroid, not just the parcel's own")
