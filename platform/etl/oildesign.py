"""The offset wells' completion designs around a parcel and what came of them — the `offset_design` site line, read at
render time from data/oil/wells/ (oilwells.py) and data/oil/design_read.json (build_oil_design.py).

The offsets are the horizontals within 3 mi of the centroid on their own lease (production basis "well"), with a
lateral, a FracFocus design whose job ended no more than six months before the well's first producing month (and no
later than the month after it), and twelve months of production since 2016, all twelve filed and at least nine of
them with production (the read's first-year rule: the wells it set aside are listed in it by API number, and the line
drops them and says how many). The line says how many; their lateral length,
proppant per foot and base water per foot (median and range); their first twelve months' output per 1,000 ft of lateral
(median and range); where they landed, by the formation tops filed for each and around it (landing_of); how the best
quarter of them by that output was completed, and where it landed, against the rest; and, where the
statewide model finds that design explains output beyond place, depth, vintage, parent/child status and the formation a
well landed in, how the play's output answers proppant and fluid per foot inside the range its own wells used, each
change with the band it kept over the read's refits on resampled blocks (no response is said where that band holds
zero), with the model's cross-validated skill and its range over the folds: the curves of the play's wells in one
formation where more than half of the offsets
landed in it and the read holds them (by_landing, 300 wells or more), else the play's; each play's median output for
each formation its offsets landed in; and the water the offsets made on their latest tests (water_on_test), an oil
well's barrels a barrel of oil and a gas well's a million cubic feet, beside the play's in a well's first two years
on production and after (the formation's most of the offsets landed in, where the read holds it).

WHAT IT IS NOT. An engineering design, a forecast or a recommendation: a pattern in what offset wells did and what came
of it. The landing formation is named from filed tops, not the bench within it; the rock beyond depth and place is not
in the model, and neither is the operator: a test on 2026-11-09 that gave the model the operator of each well's first month (read in memory, never kept)
found no skill on held-out blocks (R² 0.429 without it, 0.410 with it). Production is RRC's lease report for a lease with
that one well on it. A water ratio is one test day's, each well's latest: not a year's water, nor a forecast of a new
well's.
"""
from __future__ import annotations

import functools
import json
import os
import re
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oilwells                                                            # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "oil", "design_read.json")
RADIUS_MI = 3.0
FIRST_MIN = "2016-01"
MIN_OFFSETS = 4
MIN_LANDING_WELLS = 30       # a play's median by landing formation is said from this many of its wells
FIRST_YEAR_MIN_PRODUCING = 9  # a first year is read where all twelve months are filed and this many made production
PLATEAU_NOTE = 0.9


UNITS = os.path.join(ROOT, "data", "overlays", "permian_aus.geojson")
SHELF = "Permian (shelf and platform)"
_UNIT_PLAYS = (("Delaware Basin", "Permian (Delaware)"), ("Midland Basin", "Permian (Midland)"),
               ("Permian Basin Province", SHELF))


@functools.lru_cache(maxsize=1)
def _permian_units() -> tuple:
    """USGS's assessment units in UNITS, prepared for point tests, as ((play, geometry), ...): the Delaware's and the
    Midland's shale units first, then the Permian Basin Province's 2008 units, for the platform and the shelves."""
    from shapely.geometry import shape
    from shapely.prepared import prep
    with open(UNITS, encoding="utf-8") as fh:
        feats = json.load(fh).get("features") or []
    out = tuple((play, prep(shape(f["geometry"]))) for basin, play in _UNIT_PLAYS for f in feats
                if (f.get("properties") or {}).get("basin") == basin)
    if {p for p, _g in out} != {p for _b, p in _UNIT_PLAYS}:
        raise SystemExit(f"{UNITS}: the Delaware's, the Midland's or the Province's units are not all there")
    return out


def _permian(lat, lon) -> str:
    """A point in the Permian box by the units that hold it: the Delaware's or the Midland's play inside that basin's
    shale units, SHELF inside the Province's other units, else "other" (the Panhandle, which no Permian unit holds)."""
    from shapely.geometry import Point
    pt = Point(lon, lat)
    return next((p for p, g in _permian_units() if g.contains(pt)), "other")


def play_of(field, lat, lon) -> str:
    """The play a horizontal sits in: the rule the design read was fit with. In the Permian box (west of 100.4 W and
    north of 30.6 N) by place alone, whatever its RRC field's name holds: the Delaware's or the Midland's inside that
    basin's USGS shale assessment units (UNITS), the shelf and platform's (SHELF) inside the Permian Basin Province's
    other units, else "other"; elsewhere by that name, else by place. Until 2026-11-17 the box was split at 102.75 W
    and nothing more: 6,081 horizontals on the Central Basin Platform and the shelves were the one basin's or the
    other's, their frac jobs priced at a basin's median job of some 22 million gallons where their own is 9.0, and
    so, the box having no edge to the north, were 3,055 outside every Permian unit, 3,047 of them in the Panhandle.
    Until 2026-11-17 the name was read first everywhere: 323 bores in the box whose field's
    name holds "BARNETT", north of 32 N, were the Barnett play's, the Fort Worth Basin's, with its targets and its
    curves, and 8 whose field's name holds "EAGLE" the Eagle Ford's. A name gives the Eagle Ford only where it
    states it (EAGLE FORD, EAGLEFORD, EAGLEBINE): until 2026-11-17 any name holding "EAGLE" did, and 17 bores
    outside the Eagle Ford's box had the play by such a name, 15 of them in Galveston and Chambers counties, none
    with a filing that tops the Eagle Ford."""
    f = (field or "").upper()
    if lon < -100.4 and lat > 30.6:
        return _permian(lat, lon)
    if "HAYNESVILLE" in f or (lon > -95.2 and lat > 31.0):
        return "Haynesville"
    if re.search(r"EAGLE ?FORD|EAGLEBINE", f) or (27.5 <= lat <= 30.2 and -100.6 <= lon <= -96.0):
        return "Eagle Ford"
    if "BARNETT" in f and lat > 32.0:
        return "Barnett"
    return "other"


@functools.lru_cache(maxsize=1)
def read() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    read.cache_clear()


def _boe_per_kft(w: dict) -> float | None:
    p = w.get("production") or {}
    if p.get("basis") != "well" or not p.get("m12") or not w.get("lateral_ft"):
        return None
    o, g, c, h = p["m12"]
    boe = o + c + (g + h) / 6.0
    return boe / w["lateral_ft"] * 1000 if boe > 0 else None


def first_year_boe_per_kft(w: dict) -> float | None:
    """A well's first twelve months in barrels of oil equivalent (gas at 6 mcf to the barrel) per 1,000 ft of lateral,
    where its first year is reported for the well alone and a lateral length is on file; None otherwise."""
    return _boe_per_kft(w)


def first_year_months(series: list, first: str) -> tuple[int, int] | None:
    """(months filed, months with production) among the twelve months from `first`, for one entity's months as
    oilproduction.series gives them (oldest first); None where the entity's own first producing month is not `first`.
    A month not filed is not a zero, so a year holding one is not a year's total: the design read keeps a well only
    where all twelve are filed and at least FIRST_YEAR_MIN_PRODUCING made production (build_oil_design.py)."""
    def made(r: dict) -> float:
        return sum(r.get(s) or 0 for s in ("oil", "gas", "cnd", "csg"))
    filed_rows = {r["month"]: r for r in series if r.get("state") == "filed"}
    if next((r["month"] for r in series if r.get("state") == "filed" and made(r) > 0), None) != first:
        return None
    filed = producing = 0
    y, mo = int(first[:4]), int(first[5:7])
    for _i in range(12):
        r = filed_rows.get(f"{y:04d}-{mo:02d}")
        if r is not None:
            filed += 1
            producing += made(r) > 0
        y, mo = y + (mo == 12), mo % 12 + 1
    return filed, producing


def first_year_on_file(got: tuple[int, int] | None) -> bool:
    """The first-year test, of first_year_months' answer: all twelve months filed, and production in at least
    FIRST_YEAR_MIN_PRODUCING of them. Reports are read, never output."""
    return got is not None and got[0] == 12 and got[1] >= FIRST_YEAR_MIN_PRODUCING


def own_first_year(api: str, first: str) -> tuple[int, int] | None:
    """(months filed, months with production) among the twelve from a well's first producing month, read from the one
    entity the production store holds for that well bore alone (oilproduction.alone_on: the only bore on file for it,
    or the one left when every other was plugged before its first month on file with production) whose own first
    producing month is that month; None where there is no such entity, or more than one. The design read's builder and
    the dossier's comparison read a first year with it. It opens the production store, which the line's own clause
    never does: the read lists the wells its rule set aside (set_aside)."""
    import oilproduction                                           # here: the line renders without the production store
    found = []
    for key in oilproduction.alone_on(api):
        got = first_year_months(oilproduction.series(key), first)
        if got is not None:
            found.append(got)
    return found[0] if len(found) == 1 else None


def set_aside(dr: dict) -> frozenset:
    """The wells the read's first-year rule set aside (API numbers): a parcel's offsets leave them out as the model did."""
    return frozenset(((dr.get("meta") or {}).get("first_year") or {}).get("set_aside_apis") or ())


def _bounds(cfg: dict) -> tuple:
    """The model's own ranges (build_oil_design.CFG as the read was fit with), so the offsets are the wells it reads."""
    return ((cfg.get("lateral_min", 3000.0), cfg.get("lateral_max", 20000.0)), tuple(cfg.get("prop_ft_bounds", (100, 6000))),
            tuple(cfg.get("fluid_ft_bounds", (3, 200))))


def _window(cfg: dict) -> tuple:
    """The months from the FracFocus job's end to the first producing month that the read was fit with: a first year
    begun long after the job (a well moved to a new lease, a recompletion) or before it (a refrac) is not that design's."""
    return tuple(cfg.get("frac_to_first_months", (-1, 6)))


def months_after_job(w: dict) -> int | None:
    """The first producing month minus the month the well's FracFocus job ended, or None without either."""
    first, end = (w.get("production") or {}).get("first") or "", str((w.get("frac") or {}).get("end") or "")
    try:
        return (int(first[:4]) * 12 + int(first[5:7])) - (int(end[:4]) * 12 + int(end[5:7]))
    except ValueError:
        return None


# ---------------------------------------------------------------- the formation a horizontal landed in
# A well's filings record the tops of the formations its bore went through (the Full Wellbore file's formation record).
# A horizontal landed in the deepest of its play's target formations whose top lies at or above the true vertical depth
# its FracFocus job gives, which is where the lateral runs. Its own filings' top counts first; a target its filings do
# not top is read from the tops the wells around it filed (the median, from at least LANDING_MIN_TOPS of the well bores
# within LANDING_RADIUS_M), since a filing often stops at the formation above the one the well was drilled for.
# Checked on 2026-11-10 against the 7,126 of the read's wells whose RRC field name states a formation (the Spraberry and
# Wolfbone trend areas do not): 87.2% of those the rule names agree, against 79.0% from a well's own tops alone.
LANDING_RADIUS_M = 3000.0
LANDING_MIN_TOPS = 3
LANDING_OWN_SLACK_FT = 100           # a well's own top may lie this far below its depth: a top read in measured depth, or rounded
LANDING_DEPTH_AGREE = 0.10           # the job's true vertical depth and the filed total depth agree this closely
ABOVE_TARGETS = "above the play's targets"
# A filing names a formation's top many ways: "TOP OF WOLFCAMP", "T. CLEARFORK", "LOWER SPRABERRY", "3RD BONE SPRING SAND",
# "GIDDINGS (AUSTIN CHALK-3)", now and then "SPRAYBERRY". A name is read without its remarks (" - H2S"), as the formation
# in its brackets where it has them, and without a leading "top" or bench (upper, middle, lower): a bench's top lies
# inside its formation. A formation's base ("BASE DEAN", "B/WOLFCAMP") is not its top and never counts.
_BASE = re.compile(r"^(?:BASE OF |BASE/|BASE |B\. ?|B/)")
_TOP = re.compile(r"^(?:TOP OF |TOP/|TOP |T\. ?|T/|T )")
_BENCH = re.compile(r"^(?:UPPER |UPR\.? |UP\. |U\. ?|U/|U |MIDDLE |MID\.? |M\. |LOWER |LWR\.? |LO\. |L\. ?|L/|L )")
TARGETS: dict = {                    # each play's targets, shallow to deep, as the name reads once tidied (above)
    "Permian (Midland)": (
        ("San Andres", r"^SAN ANDREA?S\b"),
        ("Clear Fork", r"^(?:CLEAR ?FORK|LEONARD)"),
        ("Spraberry", r"^(?:SPRAY?BERRY|JO MILL)"),
        ("Dean", r"^DEAN\b"),
        ("Wolfcamp", r"^WOLF ?CAMP"),
        ("below the Wolfcamp", r"^(?:STRAWN|ATOKA|BARNETT?\b|WOODFORD|MISSISSIPP|CISCO|CANYON|PENNSYLVANIAN|CLINE)")),
    "Permian (Delaware)": (
        ("Delaware Mountain Group", r"^(?:BELL CANYON|CHERRY CANYON|BRUSHY CANYON|DELAWARE|FORD[- /]+DELAWARE|LAMAR)"),
        ("Bone Spring", r"^(?:AVALON|(?:1ST|2ND|3RD|FIRST|SECOND|THIRD) BONE ?SPRINGS?|BONE ?SPRINGS?)"),
        ("Wolfcamp", r"^WOLF ?CAMP"),
        ("below the Wolfcamp", r"^(?:STRAWN|ATOKA|BARNETT?\b|WOODFORD|MISSISSIPP|PENNSYLVANIAN|MORROW)")),
    "Eagle Ford": (
        ("Austin Chalk", r"^(?:HAWKVILLE )?AUSTIN CH(?:ALK|K)\b"),
        ("Eagle Ford", r"^(?:BRISCOE RANCH )?EAGLE ?FORD"),
        ("below the Eagle Ford", r"^(?:BUDA|GEORGETOWN|EDWARDS|PEARSALL|GLEN ROSE)")),
    "Haynesville": (
        ("Cotton Valley", r"^COTTON VALLEY"),
        ("Haynesville or Bossier", r"^(?:HAYNESVILL?E?|BOSSIER)")),
    "Barnett": (
        ("Barnett", r"^BARNETT?\b"),
        ("below the Barnett", r"^(?:VIOLA|ELLENBURGER)")),
}
TARGETS[SHELF] = TARGETS["Permian (Midland)"]      # the platform and the shelves, San Andres and Clear Fork among them
_TARGET_RX = {p: tuple((c, re.compile(rx)) for c, rx in t) for p, t in TARGETS.items()}
LANDING_CLASSES = tuple(sorted({c for t in TARGETS.values() for c, _rx in t})) + (ABOVE_TARGETS,)


@functools.lru_cache(maxsize=1 << 18)
def target_of(name: str, play: str) -> str | None:
    """The play's target whose top a filing's formation name gives (the name tidied as above), else None."""
    b = re.sub(r"\s*-\s.*$", "", " ".join(str(name).upper().split()))
    m = re.search(r"\(([^()]*)\)", b)
    if m and m.group(1).strip():
        b = m.group(1).strip()
    if _BASE.match(b):
        return None
    b = _BENCH.sub("", _TOP.sub("", b, count=1), count=1)
    for canon, rx in _TARGET_RX.get(play, ()):
        if rx.search(b):
            return canon
    return None


def target_tops(w: dict, play: str) -> dict:
    """{target: top ft} as a well bore's own filings give them: the shallowest top filed for each of the play's targets."""
    out: dict = {}
    for nm, d in w.get("forms") or []:
        if nm and d:
            c = target_of(nm, play)
            if c and (c not in out or d < out[c]):
                out[c] = d
    return out


def landing_depth(w: dict) -> float | None:
    """The true vertical depth a horizontal's lateral runs at: its FracFocus job's, between 1,000 and 20,000 ft, where
    RRC's total depth for the well (true vertical for a horizontal) is not on file or agrees with it within
    LANDING_DEPTH_AGREE. Where the two disagree (325 of the design read's 12,738 wells on 2026-11-10, one in Yoakum
    County at 9,175 ft by its job and 5,934 ft by its filings), which depth the lateral runs at is not known."""
    t = (w.get("frac") or {}).get("tvd")
    if not (t and 1000 < t < 20000):
        return None
    td = w.get("td")
    return None if td and abs(t / td - 1) > LANDING_DEPTH_AGREE else t


def landing_nearby(w: dict, wells: list) -> list:
    """[(metres, well), ...] for the well bores of wells within LANDING_RADIUS_M of w, w itself left out."""
    if not wells:
        return []
    d = pointgrid.distances_m(w["lat"], w["lon"], [x["lat"] for x in wells], [x["lon"] for x in wells])
    return [(float(di), x) for di, x in zip(d, wells) if di < LANDING_RADIUS_M and x.get("api") != w.get("api")]


def landing_of(w: dict, play: str, nearby: list) -> str | None:
    """The target formation a horizontal landed in (above), ABOVE_TARGETS where every target top known lies below its
    depth, None without a depth, in a play with no targets named, or with no target top at all."""
    tvd = landing_depth(w)
    if play not in _TARGET_RX or not tvd:
        return None
    own = target_tops(w, play)
    pooled: dict = {}
    for _d, x in nearby:
        for c, d in target_tops(x, play).items():
            if c not in own:
                pooled.setdefault(c, []).append(d)
    med = {c: st.median(v) for c, v in pooled.items() if len(v) >= LANDING_MIN_TOPS}
    cand = ([(d, c) for c, d in own.items() if d <= tvd + LANDING_OWN_SLACK_FT]
            + [(d, c) for c, d in med.items() if d <= tvd])
    if cand:
        return max(cand)[1]
    return ABOVE_TARGETS if (own or med) else None


def offsets(lat, lon, first_max: str | None = None, cfg: dict | None = None) -> list | None:
    """[(metres, well, BOE per 1,000 ft), ...] for the qualifying horizontals within 3 mi, inside the model's ranges of
    lateral, proppant and water per foot; None without the store."""
    near = oilwells.within(lat, lon, RADIUS_MI * oilwells.MILE_M)
    if near is None:
        return None
    (l0, l1), (p0, p1), (f0, f1) = _bounds(cfg or {})
    w0, w1 = _window(cfg or {})
    out = []
    for d, w in near:
        first = (w.get("production") or {}).get("first") or ""
        if not w.get("horizontal") or first < FIRST_MIN or (first_max and first > first_max):
            continue
        pft, fft, L = w.get("proppant_lb_per_ft"), w.get("fluid_bbl_per_ft"), w.get("lateral_ft")
        if not (pft and fft and L and l0 <= L <= l1 and p0 <= pft <= p1 and f0 <= fft <= f1):
            continue
        gap = months_after_job(w)
        if gap is None or not (w0 <= gap <= w1):
            continue
        b = _boe_per_kft(w)
        if b:
            out.append((d, w, b))
    return out


def offset_landings(lat, lon, offs: list) -> list:
    """Each offset's landing formation (landing_of), read from the well bores within LANDING_RADIUS_M of it: those
    lie within RADIUS_MI and LANDING_RADIUS_M of the parcel, so one read of the store serves every offset."""
    near = oilwells.within(lat, lon, RADIUS_MI * oilwells.MILE_M + LANDING_RADIUS_M) or []
    wells = [x for _d, x in near if x.get("forms")]
    return [landing_of(w, w.get("play") or play_of(None, w["lat"], w["lon"]), landing_nearby(w, wells))
            for _d, w, _b in offs]


def _the(c: str) -> str:
    return c if c.startswith(("below ", "above ")) else "the " + c


def _wells_in(c: str) -> str:
    return f"wells {c}" if c.startswith(("below ", "above ")) else f"{c} wells"


def _group(play: str, wells: str) -> str:
    """A play's wells as the line names them: the wells of no named play ("other") as lying outside the named plays."""
    return f"{wells} outside the named plays" if play == "other" else f"the {play} play's {wells}"


def _lead(lands: list) -> str | None:
    """The formation more than half of the offsets landed in, else None."""
    from collections import Counter
    c = Counter(x for x in lands if x and x != ABOVE_TARGETS)
    if not c:
        return None
    k, n = max(c.items(), key=lambda kv: (kv[1], kv[0]))
    return k if 2 * n > len(lands) else None


def _landed(lands: list) -> str:
    """'the Wolfcamp 12, the Spraberry 7 (1 not named)': where wells landed, the commonest first."""
    from collections import Counter
    c = Counter(x for x in lands if x)
    named = ", ".join(f"{_the(k)} {n}" for k, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])))
    gap = len(lands) - sum(c.values())
    return (named or "none named") + (f" ({gap} not named)" if gap and named else "")


def _rng(vals, fmt) -> str:
    vals = sorted(vals)
    return f"median {fmt(st.median(vals))} ({fmt(vals[0])}–{fmt(vals[-1])})"


def _pct(v: float) -> str:
    """A change in whole percent with its sign, and a plain 0% for one that rounds to nothing."""
    return "0%" if round(v * 100) == 0 else f"{v:+.0%}"


def _curve(var: str, c: dict, unit: str) -> str | None:
    """How output per foot answers one design variable, said only inside the range the play's own wells used: the
    change across that range, with the band the change kept over the read's refits on resampled blocks. Where that
    band holds zero the fits do not agree that output moves either way, and no response is said."""
    q = c.get("observed_p10_p50_p90") or []
    if len(q) != 3:
        return None
    ir = c.get("inside_range")
    if ir:                              # the change across the wells' own range, the range the sentence has just named
        pct, (lo, hi) = ir["change"], ir["band"]
        step = (f"output per foot {_pct(pct)} across it, {_pct(lo)} to {_pct(hi)} over {ir['resamples']} refits on "
                f"resampled blocks")
        unclear = abs(pct) < 0.03 or round(lo * 100) <= 0 <= round(hi * 100)   # as the band is said, in whole percent
    else:                               # a read from before the resamples: one fit's curve, and no band to say
        inside = [(g, v) for g, v in zip(c.get("grid") or [], c.get("change_vs_lowest") or []) if q[0] <= g <= q[2]]
        if len(inside) < 2:
            return None
        (g0, v0), (g1, v1) = inside[0], inside[-1]
        pct = (1 + v1) / (1 + v0) - 1
        step = f"output per foot {_pct(pct)} from {g0:,} to {g1:,} {unit}"
        unclear = abs(pct) < 0.03
    rng = f"the {q[0]:,.0f}–{q[2]:,.0f} {unit} its wells used"
    if unclear:
        return f"no clear change in output with {var} across {rng} ({step})"
    if c.get("still_rising_at_p90"):
        return f"output still rises with {var} at the top of {rng} ({step})"
    at = c.get("reaches_90pct_of_gain_inside_range_at")
    if at:
        return f"output gains little from {var} beyond about {at:,} {unit}, inside {rng} ({step})"
    return f"output changes with {var} across {rng} ({step})"


# ---------------------------------------------------------------- the water a horizontal makes, on its latest test
# A well's latest test that reported production gives its water beside its oil (a W-10, an oil well's) or its gas (a
# G-10, a gas well's): barrels of water a barrel of oil, or a million cubic feet of gas. The read keeps each play's, and
# each landing formation's, by how long its wells had produced when they were tested, and the line says the offsets'
# own beside them. One test day a well, its latest: a ratio of that day, not of a year or of the well's life, and a well
# that files no test (an oil lease's only producing well may not) is not in it.
WATER_AGES = ((0, 24, "in their first two years on production"), (24, 10 ** 6, "after that"))
MIN_WATER_WELLS = 20         # a play's or formation's ratio in an age band is said from this many tested wells
MIN_OFFSET_TESTS = 4         # the offsets' own median from this many of their tests, of one kind
_WATER_KINDS = {"oil": ("oil wells", "bbl of water a barrel of oil", "{:,.1f}"),
                "gas": ("gas wells", "bbl of water a million cubic feet of gas", "{:,.0f}")}


def water_on_test(w: dict) -> tuple[str, float, int] | None:
    """('oil', barrels of water a barrel of oil) or ('gas', barrels a million cubic feet), with the months the well had
    produced when tested, from its latest test where that test reported production; else None."""
    t = w.get("test") or {}
    first = (w.get("production") or {}).get("first") or ""
    if t.get("state") != 0 or len(t.get("date") or "") < 7 or len(first) < 7:
        return None
    age = (int(t["date"][:4]) - int(first[:4])) * 12 + int(t["date"][5:7]) - int(first[5:7])
    if age < 0:
        return None
    if t.get("form") == "G-10" and t.get("water_gas_ratio") is not None:
        return "gas", float(t["water_gas_ratio"]), age
    if t.get("form") == "W-10" and t.get("water_oil_ratio") is not None:
        return "oil", float(t["water_oil_ratio"]), age
    return None


def gas_alone(w: dict) -> bool:
    """A latest test that reported production as its gas alone, a G-10 with neither condensate nor water: it gives
    no ratio (the store keeps none), and the line counts it apart."""
    t = w.get("test") or {}
    return (t.get("form") == "G-10" and t.get("state") == 0 and bool(t.get("gas_mcfd")) and not t.get("water_bpd")
            and not t.get("oil_bpd"))


def water_band(age: int) -> str:
    return next(label for lo, hi, label in WATER_AGES if lo <= age < hi)


def water_phrase(ws: list, play: str, pr: dict, lead: str | None) -> str | None:
    """What the offsets made in water on their latest tests: each kind's median where MIN_OFFSET_TESTS of them tested as
    that kind, beside the play's by age (the formation's most of the offsets landed in, where the read holds that kind
    for it, else the play's); and how many tested as gas wells reporting their gas alone, where MIN_OFFSET_TESTS did."""
    got = [x for x in (water_on_test(w) for w in ws) if x]
    wt = pr.get("water_on_test") or {}
    by = ((wt.get("by_landing") or {}).get(lead) or {}) if lead else {}
    bits = []
    for kind, (wells, unit, fmt) in _WATER_KINDS.items():
        mine = [r for k, r, _a in got if k == kind]
        if len(mine) < MIN_OFFSET_TESTS:
            continue
        none = sum(1 for r in mine if r == 0)       # a test that reported no water at all, kept as reported
        s = (f"{len(mine)} of them tested as {wells}" + (f" ({none} reporting no water)" if none else "")
             + f", a median {fmt.format(st.median(mine))} {unit}")
        bands, who = ((by[kind], _group(play, _wells_in(lead))) if lead and by.get(kind)
                      else ((wt.get("all") or {}).get(kind), _group(play, wells)))
        said = [f"{fmt.format(v['median'])} {label} ({v['n']:,} wells)" for _lo, _hi, label in WATER_AGES
                for v in [(bands or {}).get(label)] if v]
        if said:
            s += f" ({who}: " + ", ".join(said) + ")"
        bits.append(s)
    alone = sum(1 for w in ws if gas_alone(w))
    if alone >= MIN_OFFSET_TESTS:
        bits.append(f"{alone} of them tested as gas wells reporting their gas alone, no condensate or water, which gives "
                    f"no ratio")
    return ("water on the offsets' latest tests: " + "; ".join(bits)) if bits else None


def clause(lat, lon) -> str | None:
    """The offset_design line, or None without the stores, a point or MIN_OFFSETS qualifying offsets."""
    dr = read()
    first_max = ((dr.get("meta") or {}).get("first_months") or [None, None])[1]
    offs = offsets(lat, lon, first_max, (dr.get("meta") or {}).get("config"))
    if not offs:
        return None
    aside = set_aside(dr)
    n_aside = sum(1 for _d, w, _b in offs if w.get("api") in aside)
    offs = [o for o in offs if o[1].get("api") not in aside]
    if len(offs) < MIN_OFFSETS:
        return None
    ws = [w for _d, w, _b in offs]
    out = [b for _d, _w, b in offs]
    n = len(offs)
    lands = offset_landings(lat, lon, offs)
    land_of = {id(w): x for w, x in zip(ws, lands)}
    w1 = _window((dr.get("meta") or {}).get("config") or {})[1]
    fy = (dr.get("meta") or {}).get("first_year") or {}
    year = ("" if not fy else f", all twelve filed and at least {fy.get('min_producing_months', FIRST_YEAR_MIN_PRODUCING)} "
            "of them with production" + ("" if not n_aside else f"; {n_aside} more set aside by that test"))
    head = (f"offset completions (the {n} horizontals within {RADIUS_MI:g} mi on their own lease with a FracFocus design "
            f"in the model's ranges, first producing within {w1} months of that job, and twelve months of production "
            f"since {FIRST_MIN[:4]}{year}): lateral "
            f"{_rng([w['lateral_ft'] for w in ws], lambda v: f'{v:,.0f} ft')}, proppant "
            f"{_rng([w['proppant_lb_per_ft'] for w in ws], lambda v: f'{v:,.0f} lb/ft')}, base water "
            f"{_rng([w['fluid_bbl_per_ft'] for w in ws], lambda v: f'{v:,.0f} bbl/ft')}; first 12 months "
            f"{_rng(out, lambda v: f'{v:,.0f} BOE')} per 1,000 ft of lateral; where they landed, by the formation tops "
            f"filed for each well and around it: {_landed(lands)}")
    parts = [head]
    if n >= 8:
        # The top quarter, to the nearest well: 10 of 39, 7 of 29, 5 of 19. (Cutting at sorted(out)[int(0.75 * (n - 1))]
        # and keeping every well at or above it took 11 of 39 and 6 of 19, up to a third.)
        k = int(n / 4 + 0.5)
        ranked = sorted(offs, key=lambda t: (-t[2], t[0], t[1].get("api") or ""))
        top, rest = [w for _d, w, _b in ranked[:k]], [w for _d, w, _b in ranked[k:]]
        if top and rest:
            parts.append(f"the best quarter by that output ({len(top)} wells; {_landed([land_of[id(w)] for w in top])}) used a median "
                         f"{st.median(w['proppant_lb_per_ft'] for w in top):,.0f} lb/ft of proppant and "
                         f"{st.median(w['fluid_bbl_per_ft'] for w in top):,.0f} bbl/ft of water, the rest "
                         f"{st.median(w['proppant_lb_per_ft'] for w in rest):,.0f} and "
                         f"{st.median(w['fluid_bbl_per_ft'] for w in rest):,.0f}")
    play = ws[0].get("play") or play_of(None, ws[0]["lat"], ws[0]["lon"])
    pr = (dr.get("plays") or {}).get(play) or {}
    cv = dr.get("cv") or {}
    lead = _lead(lands)
    by = (pr.get("by_landing") or {}).get(lead) if lead else None
    src = by or pr                     # the curves of the formation most offsets landed in, where the read has them
    if dr and dr.get("design_adds_skill") and src.get("prop_ft"):
        curves = [c for c in (_curve("proppant", src["prop_ft"], "lb/ft"), _curve("water", src.get("fluid_ft") or {}, "bbl/ft")) if c]
        fr = [f["r2_context_design"] for f in dr.get("folds") or [] if f.get("r2_context_design") is not None]
        skill = (f"the statewide model explains {cv['r2_context_design'][0]:.0%} of the variation in output per foot "
                 f"with design and {cv['r2_context'][0]:.0%} without it, on wells it was not fit to (25 km blocks, "
                 f"{dr['meta']['config']['folds']} folds"
                 + (f", {min(fr):.0%} to {max(fr):.0%} with design from fold to fold" if fr else "")
                 + ")") if cv.get("r2_context_design") else ""
        who = (f"the {play} play's {by['n']:,} {_wells_in(lead)}" if by and lead else f"the {play} play's {pr['n']:,} such wells")
        if curves:
            parts.append(f"across {who}, " + "; ".join(curves) + (f" — {skill}" if skill else ""))
    elif dr and not dr.get("design_adds_skill"):
        parts.append("the statewide model finds no output that design explains beyond place, depth, vintage and the "
                     "formation a well landed in, so no response to design is said")
    pl_lands = pr.get("landing") or {}
    mine = [k for k in dict.fromkeys(x for x in lands if x) if (pl_lands.get(k) or {}).get("n", 0) >= MIN_LANDING_WELLS]
    if mine:
        parts.append(f"the {play} play's wells by where they landed, first 12 months per 1,000 ft of lateral: "
                     + ", ".join(f"{_the(k)} median {pl_lands[k]['median_boe_per_kft']:,} BOE ({pl_lands[k]['n']:,} wells)"
                                for k in mine))
    water = water_phrase(ws, play, pr, lead)
    if water:
        parts.append(water)
    return (" — ".join(parts) + " — a pattern in what offset wells did and what came of it, not an engineering design or "
            "a forecast: the landing formation is named from filed tops, not the bench within it, and the rock beyond depth "
            "and place is not in it, nor is the operator"
            + ("; a water ratio is one test day's, each well's latest" if water else ""))
