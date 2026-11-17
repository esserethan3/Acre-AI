#!/usr/bin/env python3
"""
build_oil_design — does a horizontal well's completion design explain its first year's output per foot, beyond where
and when it was drilled? And where it does, how a play's output answers proppant and fluid per foot, inside the range
its own wells used:

    python3 platform/bulk/build_oil_design.py        # needs scikit-learn (pip install scikit-learn==1.5.2), by hand

    data/oil/design_read.json   the cross-validated skill with and without design, fold by fold; per play its wells'
                                medians and, where design adds skill, its response curves to proppant and fluid per foot

THE WELLS. From data/oil/wells/ (build_oil_wells.py): horizontals on their own lease (production basis "well") whose
first producing month falls from FIRST_MIN to FIRST_MAX (twelve full months by the dump's latest), with a lateral of
3,000 to 20,000 ft and a FracFocus design (100 to 6,000 lb of proppant and 3 to 200 bbl of base water per foot) whose
job ended no more than six months before that first month and no later than the month after it: a first year begun long
after the job (a well moved to a new lease, a recompletion) or before it (a refrac) is not that design's output.
A FIRST YEAR ON FILE AS A YEAR. Of those wells, the ones whose first twelve months are all filed in the production
store (data/oil/production/, build_oil_production.py) with production in at least FIRST_YEAR_MIN_PRODUCING of them
(oildesign.first_year_months). A month not filed is not a zero, so a year holding one is not a year's total; and a well
shut in for most of its first year, moved to another lease in it or plugged in it has a first twelve months that are not
what came of its design. The rule reads reports, never output: a well that produced through the year and made little
stays. The wells set aside are counted by reason and listed by API number (meta.first_year), which is how the line
drops the same wells from a parcel's offsets without reading the production store when it renders.
TARGET. The log of the first twelve months' BOE per 1,000 ft of lateral (BOE = oil + condensate + (gas + casinghead) / 6).
FEATURES. Context: position (Texas Centric Albers, km), true vertical depth, the first producing month, the parent,
child or co-developed class, the nearest offset's spacing and the formation the well landed in (oildesign.landing_of:
the deepest of its play's target formations whose top lies at or above that depth, as the well's own filings top it,
else as the well bores within 3 km filed it). Design: proppant and fluid per foot and lateral length (logs), ceramic
and resin-coated proppant, a slickwater system, 100 mesh.
THE FIT. Gradient-boosted trees of a fixed length (CFG["max_iter"] rounds, early stopping off). scikit-learn's default
turns early stopping on above 10,000 rows and stops against a tenth of them held out by a seeded draw; each fold here
trains on about 10,000, so one well more or less switched a fold between the two rules. With it off the fit draws on no
random number: the same wells give the same model in any order and under any seed. The length was read once off the
held-out skill by rounds, which the store keeps (meta.fit.held_out_by_rounds) so each rebuild shows whether the length
still sits on its flat top.
VALIDATION. Spatial: 25 km blocks, each wholly in one of five folds, and every training well within 2 km of a test well
dropped from that fold, so no test well's pad-mate or section neighbour trains the model that scores it. A block's fold
is (its column + 2 x its row) mod 5: it depends on where the block is and on nothing else, so a block keeps its fold
whichever wells join or leave, and its four neighbours are always in other folds. The design is said to add skill only
where its mean gain in R² over the folds exceeds the folds' spread of that gain.
THE CURVES. One fit's curve moves by several points when one well leaves, because a tree's split can move with it. So a
curve here is the mean of CFG["resamples"] fits, each on the wells reweighted block by block (a block's weight in a
resample is a Poisson(1) count read off a hash of the block's grid position and the resample's number: again nothing
drawn, and a block's weight never depends on which other wells are in the set). The store keeps, beside each curve, the
change across the range the wells used (from their 10th percentile to their 90th, each a well's own value and not a
grid value, so the change does not jump when an end passes a grid value) and the 5th to 95th percentile of that change
over the resamples; the line says both, and says no response where that band holds zero.
NOT IN THE MODEL, and so in every curve: the operator (no operator is read: the standing rule), the bench within the
formation a well landed in, the rock beyond depth and place, choke and artificial-lift practice. The landing formation
is checked, where RAW_PERMITS is held, against the formation an RRC field name states (read in memory, counted, never
kept). A curve is a pattern in what was done and
what came of it, not an engineering design: it is said only inside the range a play's wells used (their 10th to 90th
percentile), and never where the design adds no skill. A play's formation holding min_play_wells of its wells gets its
own curves too, over its own wells (by_landing), which the line says where most of a parcel's offsets landed in it.
WATER ON TEST. Each well's latest test that reported production (oildesign.water_on_test): an oil well's barrels of
water a barrel of oil (its W-10), a gas well's barrels a million cubic feet (its G-10). Per play, and per landing
formation, each kind's median and quartiles in a well's first two years on production and after, from at least
MIN_WATER_WELLS tested wells (water_on_test). One test day a well, its latest: not a year's water, nor a forecast.
"""
from __future__ import annotations

import datetime as _dt
import glob
import gzip
import hashlib
import json
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
import oilproduction                                                                     # noqa: E402
from oildesign import (FIRST_YEAR_MIN_PRODUCING, LANDING_CLASSES, LANDING_DEPTH_AGREE,   # noqa: E402
                       LANDING_MIN_TOPS, LANDING_OWN_SLACK_FT, LANDING_RADIUS_M, MIN_WATER_WELLS, TARGETS, WATER_AGES,
                       landing_nearby, landing_of, months_after_job, own_first_year, play_of, target_of, water_band,
                       water_on_test)                                                    # — the reader's own rules

WELLS = os.path.join(ROOT, "data", "oil", "wells")
META = os.path.join(ROOT, "data", "oil", "wells.meta.json")
OUT = os.path.join(ROOT, "data", "oil", "design_read.json")
RAW_PERMITS = os.path.join(ROOT, "data", "water", "raw", "rrc_horizontal", "daf318")   # held by hand; only to check
VERSION = "design-read-4"   # 4: a first year on file as a year; folds a block keeps; a fit of fixed length; bagged curves
CFG = {"block_m": 25_000.0, "folds": 5, "first_min": "2016-01", "lateral_min": 3000.0, "lateral_max": 20000.0,
       "max_iter": 150, "learning_rate": 0.05, "max_leaf_nodes": 31, "min_samples_leaf": 40, "buffer_km": 2.0,
       "min_play_wells": 300, "prop_ft_bounds": [100, 6000], "fluid_ft_bounds": [3, 200], "frac_to_first_months": [-1, 6],
       "rounds_checked": [25, 50, 100, 150, 200, 250, 300, 400], "resamples": 50, "band": [5, 95]}
DESIGN = ["log_prop_ft", "log_fluid_ft", "log_lateral", "ceramic", "resin", "slickwater", "mesh100"]
LANDING = [f"landing: {c}" for c in LANDING_CLASSES]
CONTEXT = ["x_km", "y_km", "tvd_kft", "year", "child", "codev", "parent", "spacing_kft"] + LANDING
# An RRC field name that states the formation, for the check only: the Spraberry and Wolfbone trend areas do not.
FIELD_FORMATION = (("Wolfbone", r"WOLFBONE"), ("Wolfcamp", r"WOLFCAMP"), ("Bone Spring", r"BONE SPRING|AVALON"),
                   ("Eagle Ford", r"EAGLE ?FORD"), ("Austin Chalk", r"AUSTIN CHALK"),
                   ("below the Eagle Ford", r"\bBUDA\b|GEORGETOWN"), ("Haynesville or Bossier", r"HAYNESVILLE|BOSSIER"),
                   ("Cotton Valley", r"COTTON VALLEY"), ("Barnett", r"BARNETT"), ("Dean", r"\(DEAN\)"),
                   ("Clear Fork", r"CLEAR ?FORK|LEONARD"),
                   ("Delaware Mountain Group", r"\((?:DELAWARE|BRUSHY CANYON|CHERRY CANYON|BELL CANYON)"))
GRIDS = {"prop_ft": [500, 750, 1000, 1250, 1500, 1750, 2000, 2250, 2500, 2750, 3000, 3500],
         "fluid_ft": [10, 15, 20, 25, 30, 35, 40, 50, 60, 70, 80]}
ASIDE_NOT_FILED = "a month of the twelve not filed, or outside its reporting cycle"
ASIDE_FEW_MONTHS = f"production in fewer than {FIRST_YEAR_MIN_PRODUCING} of the twelve"
ASIDE_NO_ENTITY = "no entity of its own in the production store with that first month"


def _first_max(latest: str) -> str:
    """The latest first month with twelve full months reported by the dump's latest month."""
    y, m = int(latest[:4]), int(latest[5:7]) - 11
    while m <= 0:
        m, y = m + 12, y - 1
    return f"{y:04d}-{m:02d}"


def block_of(x_km: float, y_km: float) -> tuple[int, int]:
    """The 25 km block a well stands in, as (column, row) in Texas Centric Albers."""
    return int(x_km * 1000 // CFG["block_m"]), int(y_km * 1000 // CFG["block_m"])


def fold_of(block: tuple[int, int]) -> int:
    """A block's fold, from where it is and nothing else: a block keeps it whichever wells join or leave the set, and the
    four blocks beside it are always in other folds."""
    return (block[0] + 2 * block[1]) % CFG["folds"]


def block_weight(block: tuple[int, int], resample: int) -> int:
    """A block's weight in one resample: a Poisson(1) count, read off a hash of the block and the resample's number.
    Nothing is drawn, so a block's weight is the same in every build and whichever other wells are in the set."""
    u = int(hashlib.sha256(f"{resample}:{block[0]}_{block[1]}".encode()).hexdigest()[:13], 16) / 16 ** 13
    k, cum, term = 0, math.exp(-1), math.exp(-1)
    while u >= cum and k < 12:
        k += 1
        term /= k
        cum += term
    return k


def _pool_well(r: dict) -> dict | None:
    """A well bore as the landing rule reads its neighbours: its position and the tops it files for any play's target
    (the others never count), in its filings' order."""
    forms = [[nm, d] for nm, d in r.get("forms") or [] if nm and d and any(target_of(nm, pl) for pl in TARGETS)]
    return {"api": r["api"], "lat": r["lat"], "lon": r["lon"], "forms": forms} if forms else None


def rows(first_max: str) -> tuple[list, dict]:
    """The read's wells, and the wells its first-year rule set aside: {reason: [API numbers]}."""
    import numpy as np
    from pyproj import Transformer
    from sklearn.neighbors import KDTree
    to = Transformer.from_crs("EPSG:4326", "EPSG:3083", always_xy=True)
    out, wells, pool = [], [], []
    for p in sorted(glob.glob(os.path.join(WELLS, "*.json.gz"))):
        for r in json.load(gzip.open(p, "rt", encoding="utf-8"))["wells"]:
            pw = _pool_well(r)
            if pw:
                pool.append(pw)
            if not r.get("horizontal"):
                continue
            pr, f = r.get("production") or {}, r.get("frac") or {}
            if pr.get("basis") != "well" or not pr.get("m12") or not (CFG["first_min"] <= (pr.get("first") or "") <= first_max):
                continue
            L, pft, fft = r.get("lateral_ft"), r.get("proppant_lb_per_ft"), r.get("fluid_bbl_per_ft")
            if not L or not (CFG["lateral_min"] <= L <= CFG["lateral_max"]) or not pft or not fft:
                continue
            if not (CFG["prop_ft_bounds"][0] <= pft <= CFG["prop_ft_bounds"][1]
                    and CFG["fluid_ft_bounds"][0] <= fft <= CFG["fluid_ft_bounds"][1]):
                continue
            gap = months_after_job(r)
            if gap is None or not (CFG["frac_to_first_months"][0] <= gap <= CFG["frac_to_first_months"][1]):
                continue
            o, g, c, h = pr["m12"]
            boe = o + c + (g + h) / 6.0
            if boe <= 0:
                continue
            pc = r.get("parent_child") or {}
            tvd = f.get("tvd") if f.get("tvd") and 1000 < f["tvd"] < 20000 else None
            x, y = to.transform(r["lon"], r["lat"])
            types = f.get("proppant_types") or []
            first = pr["first"]
            out.append({"x_km": x / 1000, "y_km": y / 1000, "play": r.get("play") or play_of(None, r["lat"], r["lon"]),
                        "tvd_kft": tvd / 1000 if tvd else np.nan, "year": int(first[:4]) + (int(first[5:7]) - 1) / 12,
                        "child": float(pc.get("class") == "child"), "codev": float(pc.get("class") == "co-developed"),
                        "parent": float(pc.get("class") == "parent"),
                        "spacing_kft": min(pc.get("nearest_offset_ft", 5000), 5000) / 1000 if pc else np.nan,
                        "log_prop_ft": math.log(pft), "log_fluid_ft": math.log(fft), "log_lateral": math.log(L),
                        "ceramic": float("ceramic" in types), "resin": float("resin-coated" in types),
                        "slickwater": 1.0 if f.get("fluid") == "slickwater" else (0.0 if f.get("fluid") == "gel or hybrid" else np.nan),
                        "mesh100": float("100" in (f.get("mesh") or [])), "prop_ft": pft, "fluid_ft": fft,
                        "y": math.log(boe / L * 1000), "boe_per_kft": boe / L * 1000, "_water": water_on_test(r),
                        "_first": first})
            wells.append({"api": r["api"], "lat": r["lat"], "lon": r["lon"], "frac": {"tvd": f.get("tvd")},
                          "td": r.get("td"), "forms": r.get("forms") or []})
    # A first year on file as a year: the production store's own months, county by county so its reader holds few files.
    aside: dict = {ASIDE_NOT_FILED: [], ASIDE_FEW_MONTHS: [], ASIDE_NO_ENTITY: []}
    keep = []
    for i in sorted(range(len(out)), key=lambda i: wells[i]["api"]):
        got = own_first_year(wells[i]["api"], out[i]["_first"])
        if got is None:
            aside[ASIDE_NO_ENTITY].append(wells[i]["api"])
        elif got[0] < 12:
            aside[ASIDE_NOT_FILED].append(wells[i]["api"])
        elif got[1] < FIRST_YEAR_MIN_PRODUCING:
            aside[ASIDE_FEW_MONTHS].append(wells[i]["api"])
        else:
            keep.append(i)
    keep.sort()
    out, wells = [out[i] for i in keep], [wells[i] for i in keep]
    # The landing formation: the pool's tops within LANDING_RADIUS_M of each well (a planar search a little wider,
    # then the reader's own distance on the ellipsoid).
    pxy = np.array([to.transform(w["lon"], w["lat"]) for w in pool])
    tree = KDTree(pxy)
    hits = tree.query_radius(np.array([[o["x_km"] * 1000, o["y_km"] * 1000] for o in out]), r=LANDING_RADIUS_M * 1.05 + 50)
    for o, w, ix in zip(out, wells, hits):
        o["landing"] = landing_of(w, o["play"], landing_nearby(w, [pool[i] for i in ix]))
        o["_api"] = w["api"]
        for c, col in zip(LANDING_CLASSES, LANDING):
            o[col] = 1.0 if o["landing"] == c else 0.0
    return out, aside


def compare_landing(rs: list, field_of) -> dict:
    """Each well's landing against the formation its RRC field's name states (FIELD_FORMATION), read as its own play's
    target (oildesign.target_of): a Midland or Delaware well whose field's name states the Barnett is held to "below
    the Wolfcamp", the class that holds the Barnett there. A stated formation that is none of the play's targets is
    counted apart and not compared: until 2026-11-17 it was compared by its own name, and could never agree. Counts
    only; field_of gives a well's field name by its API number, read in memory."""
    import re
    named = agree = stated = outside = 0
    for r in rs:
        fld = (field_of(r["_api"]) or "").upper()
        fc = next((c for c, rx in FIELD_FORMATION if re.search(rx, fld)), None)
        if not fc or fc == "Wolfbone":
            continue
        stated += 1
        own = {c for c, _rx in TARGETS.get(r["play"], ())}
        want = target_of(fc, r["play"]) or (fc if fc in own else None)
        if want is None:
            outside += 1
            continue
        if r["landing"] in LANDING_CLASSES[:-1]:
            named += 1
            agree += r["landing"] == want
    return {"wells_whose_field_states_a_formation": stated, "of_a_formation_outside_their_plays_targets": outside,
            "named_by_tops": named, "agree": agree, "agree_share": round(agree / named, 3) if named else None}


def landing_check(rs: list, log=print) -> dict | None:
    """The landing formation against the one an RRC field name states, where RAW_PERMITS is held (compare_landing):
    counts only, the field names and API numbers read in memory and dropped."""
    if not os.path.exists(RAW_PERMITS):
        return None
    import oil_sources
    hp = oil_sources.horizontal_permits(RAW_PERMITS)
    out = compare_landing(rs, lambda a: (hp.get(a) or (None, None, None))[2])
    del hp
    log(f"  landing against the field names: {out}")
    return out


def water_table(sub: list) -> dict:
    """{kind: {age band: {n, p25, median, p75, none}}}: each kind's water ratio on the wells' latest tests (an oil
    well's barrels a barrel of oil, a gas well's a million cubic feet) by age band, where MIN_WATER_WELLS of them tested
    in it; none, how many of those tests reported no water at all (kept as reported, in the quartiles)."""
    import statistics as st
    cells: dict = {}
    for r in sub:
        if r.get("_water"):
            kind, ratio, age = r["_water"]
            cells.setdefault((kind, water_band(age)), []).append(ratio)
    out: dict = {}
    for (kind, band), v in sorted(cells.items()):
        if len(v) >= MIN_WATER_WELLS:
            q = st.quantiles(v, n=4)
            out.setdefault(kind, {})[band] = {"n": len(v), "p25": round(q[0], 2), "median": round(st.median(v), 2),
                                              "p75": round(q[2], 2), "none": sum(1 for x in v if x == 0)}
    return out


def used_range(obs: list) -> list:
    """The 10th, 50th and 90th percentile of what a group's wells used, each a well's own value."""
    obs = sorted(obs)
    return [obs[int(p * (len(obs) - 1))] for p in (0.1, 0.5, 0.9)]


def curve_record(grid: list, by_resample, obs: list, ends=None) -> dict:
    """One design variable's curve over a group of wells, from the resamples' mean log predictions at each grid value
    (by_resample: one row a resample). The curve is the resamples' mean, as a change on the lowest grid value. With
    ends, each resample's mean log prediction at the low and the high end of the range the wells used (their 10th and
    90th percentile, used_range), it keeps the change across that range and the band of that change over the
    resamples: where the band holds zero, no response is to be said. The ends are the wells' own, not grid values, so
    the change does not jump when a well joining or leaving moves an end past a grid value."""
    import numpy as np
    arr = np.asarray(by_resample, dtype=float)
    vals = arr.mean(axis=0)
    rel = [round(math.exp(v - vals[0]) - 1, 3) for v in vals]
    top = max(rel)
    raw = used_range(obs)
    q = [round(v, 1) for v in raw]
    inside = [(g, c) for g, c in zip(grid, rel) if q[0] <= g <= q[2]]
    plateau = next((g for g, c in inside if top > 0 and c >= 0.9 * max(c2 for _g2, c2 in inside)), None) if inside else None
    out = {"grid": grid, "change_vs_lowest": rel, "observed_p10_p50_p90": q,
           "reaches_90pct_of_gain_inside_range_at": plateau,
           "still_rising_at_p90": bool(inside and inside[-1][1] >= max(c for _g, c in inside))}
    if ends is not None and raw[0] < raw[2]:
        e = np.asarray(ends, dtype=float)
        d = e[:, 1] - e[:, 0]
        lo, hi = (float(np.percentile(d, p)) for p in CFG["band"])
        out["inside_range"] = {"from": q[0], "to": q[2], "change": round(math.exp(float(d.mean())) - 1, 3),
                               "band": [round(math.exp(lo) - 1, 3), round(math.exp(hi) - 1, 3)], "resamples": int(len(d))}
    return out


def _model(rounds: int):
    """Gradient-boosted trees of a fixed length. early_stopping is off: scikit-learn's default turns it on above 10,000
    rows and stops against a seeded tenth of them, and with it off the fit draws on no random number at this size.
    random_state is set all the same."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(max_iter=rounds, learning_rate=CFG["learning_rate"],
                                         max_leaf_nodes=CFG["max_leaf_nodes"], min_samples_leaf=CFG["min_samples_leaf"],
                                         early_stopping=False, random_state=0)


def _matrices(rs: list) -> tuple:
    import numpy as np
    return (np.array([[r[k] for k in CONTEXT] for r in rs], dtype=float),
            np.array([[r[k] for k in CONTEXT + DESIGN] for r in rs], dtype=float), np.array([r["y"] for r in rs]),
            np.array([[r["x_km"], r["y_km"]] for r in rs]), [block_of(r["x_km"], r["y_km"]) for r in rs])


def validate(rs: list, log=print) -> dict:
    """The held-out skill with and without design: {"folds", "cv", "design_adds_skill", "held_out_by_rounds"}. Each
    fold's models are fit once to the longest length checked and read at every length on the way, which is the fit of
    that length exactly; the fold's own figures are at CFG["max_iter"]."""
    from sklearn.metrics import mean_absolute_error, r2_score
    from sklearn.neighbors import KDTree
    import numpy as np
    X_ctx, X_all, y, xy, blocks = _matrices(rs)
    fold = np.array([fold_of(b) for b in blocks])
    checked = sorted(set(CFG["rounds_checked"]) | {CFG["max_iter"]})
    at = checked.index(CFG["max_iter"])
    folds, by_rounds = [], {"r2_context": [], "r2_context_design": []}
    for k in range(CFG["folds"]):
        tr, te = np.where(fold != k)[0], np.where(fold == k)[0]
        near = KDTree(xy[te]).query(xy[tr], k=1)[0][:, 0]
        dropped = int((near < CFG["buffer_km"]).sum())
        tr = tr[near >= CFG["buffer_km"]]
        s_ctx = list(_model(checked[-1]).fit(X_ctx[tr], y[tr]).staged_predict(X_ctx[te]))
        s_all = list(_model(checked[-1]).fit(X_all[tr], y[tr]).staged_predict(X_all[te]))
        p_ctx, p_all = s_ctx[CFG["max_iter"] - 1], s_all[CFG["max_iter"] - 1]
        by_rounds["r2_context"].append([float(r2_score(y[te], s_ctx[n - 1])) for n in checked])
        by_rounds["r2_context_design"].append([float(r2_score(y[te], s_all[n - 1])) for n in checked])
        sep = float(KDTree(xy[tr]).query(xy[te], k=1)[0].min())
        folds.append({"fold": k, "blocks": len({blocks[i] for i in te}), "n_test": int(len(te)), "n_train": int(len(tr)),
                      "train_dropped_by_buffer": dropped,
                      "min_train_test_km": round(sep, 2), "r2_context": round(float(r2_score(y[te], p_ctx)), 3),
                      "r2_context_design": round(float(r2_score(y[te], p_all)), 3),
                      "mae_context": round(float(mean_absolute_error(y[te], p_ctx)), 3),
                      "mae_context_design": round(float(mean_absolute_error(y[te], p_all)), 3)})
        log(f"  fold {k}: {folds[-1]}")
        if sep < CFG["buffer_km"]:
            raise SystemExit(f"fold {k}: a training well {sep:.2f} km from a test well, inside the {CFG['buffer_km']} km buffer")
    held = {k: [round(float(np.mean([f[i] for f in v])), 3) for i in range(len(checked))] for k, v in by_rounds.items()}
    log(f"  held-out R2 by rounds {checked}: with design {held['r2_context_design']}, without {held['r2_context']}")
    if max(held["r2_context_design"]) - held["r2_context_design"][at] > 0.01:
        raise SystemExit(f"a fit of {CFG['max_iter']} rounds is more than 0.01 of R2 below the best length checked "
                         f"({held['r2_context_design']} at {checked}): read the length again")
    gain = np.array([f["r2_context_design"] - f["r2_context"] for f in folds])
    cv = {k: [round(float(np.mean([f[k] for f in folds])), 3), round(float(np.std([f[k] for f in folds])), 3)]
          for k in ("r2_context", "r2_context_design", "mae_context", "mae_context_design")}
    cv["r2_gain_from_design"] = [round(float(gain.mean()), 3), round(float(gain.std()), 3)]
    return {"folds": folds, "cv": cv, "design_adds_skill": bool(gain.mean() > 0 and gain.mean() > gain.std()),
            "held_out_by_rounds": {"rounds": checked, **held}}


def curves(rs: list, log=print) -> dict:
    """{(play, landing formation or None): {design variable: its curve_record}} for every play, and every formation
    of a play, holding CFG["min_play_wells"] of the wells: CFG["resamples"] fits, each on the wells reweighted block by
    block (block_weight), each read as its mean log prediction over the group's wells at every grid value and at the
    two ends of the range those wells used."""
    import numpy as np
    _X_ctx, X_all, y, _xy, blocks = _matrices(rs)
    names = CONTEXT + DESIGN
    groups: dict = {}
    for pl in sorted({r["play"] for r in rs}):
        idx = np.array([i for i, r in enumerate(rs) if r["play"] == pl])
        if len(idx) >= CFG["min_play_wells"] and pl != "other":
            groups[(pl, None)] = idx
            for c in LANDING_CLASSES[:-1]:
                li = np.array([i for i in idx if rs[i]["landing"] == c])
                if len(li) >= CFG["min_play_wells"]:
                    groups[(pl, c)] = li
    means: dict = {(g, var): [] for g in groups for var in GRIDS}
    ends: dict = {(g, var): [] for g in groups for var in GRIDS}
    spans = {(g, var): used_range([rs[i][var] for i in idx]) for g, idx in groups.items() for var in GRIDS}
    for b in range(CFG["resamples"]):
        w = np.array([block_weight(bl, b) for bl in blocks], dtype=float)
        on = w > 0
        m = _model(CFG["max_iter"]).fit(X_all[on], y[on], sample_weight=w[on])
        for var, grid in GRIDS.items():
            col = names.index("log_" + var.replace("_ft", "") + "_ft")
            at_grid = []
            for gv in grid:
                Xg = X_all.copy()
                Xg[:, col] = math.log(gv)
                at_grid.append(m.predict(Xg))
            for g, idx in groups.items():
                means[(g, var)].append([float(p[idx].mean()) for p in at_grid])
                Xe, at_ends = X_all[idx].copy(), []
                for v in (spans[(g, var)][0], spans[(g, var)][2]):      # the low and the high end of what its wells used
                    Xe[:, col] = math.log(v)
                    at_ends.append(float(m.predict(Xe).mean()))
                ends[(g, var)].append(at_ends)
        if (b + 1) % 10 == 0:
            log(f"  {b + 1} of {CFG['resamples']} resamples fit")
    return {g: {var: curve_record(grid, means[(g, var)], [rs[i][var] for i in idx], ends[(g, var)])
                for var, grid in GRIDS.items()} for g, idx in groups.items()}


def build(log=print) -> dict:
    try:
        import sklearn
    except ImportError as e:
        raise SystemExit(f"build_oil_design.py needs scikit-learn (pip install scikit-learn==1.5.2): {e}")
    import statistics as st
    wm = json.load(open(META, encoding="utf-8"))
    latest = (wm.get("production") or {}).get("latest_month")
    if not latest:
        raise SystemExit(f"{META}: no latest production month")
    pm = oilproduction.meta()
    if pm.get("latest_month") != latest:
        raise SystemExit(f"the production store's latest month is {pm.get('latest_month')}, the wells store's {latest}: "
                         "the first-year rule needs the two built from one dump")
    first_max = _first_max(latest)
    rs, aside = rows(first_max)
    if len(rs) < 2000:
        raise SystemExit(f"{len(rs):,} wells qualify, fewer than 2,000: the wells store is not whole")
    n_aside = sum(len(v) for v in aside.values())
    log(f"{len(rs):,} horizontals with a design, their first month {CFG['first_min']} to {first_max}; "
        f"{n_aside:,} more set aside: " + "; ".join(f"{len(v):,} {k}" for k, v in aside.items()))
    check = landing_check(rs, log)
    val = validate(rs, log)
    folds, cv, adds = val["folds"], val["cv"], val["design_adds_skill"]
    said = curves(rs, log) if adds else {}
    plays = {}
    for pl in sorted({r["play"] for r in rs}):
        sub = [r for r in rs if r["play"] == pl]
        lands = {}
        for c in LANDING_CLASSES:
            v = [r["boe_per_kft"] for r in sub if r["landing"] == c]
            if v:
                lands[c] = {"n": len(v), "median_boe_per_kft": round(st.median(v))}
        rec = {"n": len(sub), "median_boe_per_kft": round(st.median(r["boe_per_kft"] for r in sub)),
               "landing": lands, "landing_not_named": sum(1 for r in sub if r["landing"] is None),
               "median_prop_ft": round(st.median(r["prop_ft"] for r in sub)),
               "median_fluid_ft": round(st.median(r["fluid_ft"] for r in sub), 1),
               "child_share": round(sum(r["child"] for r in sub) / len(sub), 3)}
        rec["water_on_test"] = {"all": water_table(sub),
                                "by_landing": {c: t for c in LANDING_CLASSES[:-1]
                                               for t in [water_table([r for r in sub if r["landing"] == c])] if t}}
        if (pl, None) in said:
            rec.update(said[(pl, None)])
            by = {c: {"n": sum(1 for r in sub if r["landing"] == c), **said[(pl, c)]}
                  for c in LANDING_CLASSES[:-1] if (pl, c) in said}
            if by:
                rec["by_landing"] = by
        plays[pl] = rec
    out = {"meta": {"version": VERSION, "built": _dt.date.today().isoformat(), "wells_store": wm.get("version"),
                    "production_latest_month": latest, "first_months": [CFG["first_min"], first_max],
                    "config": CFG, "sklearn": sklearn.__version__, "target": "log of the first 12 months' BOE per 1,000 ft "
                    "of lateral (BOE = oil + condensate + (gas + casinghead)/6)", "context": CONTEXT, "design": DESIGN,
                    "first_year": {"rule": "the twelve months from the well's first producing month are all filed in the "
                                           f"production store, with production in at least {FIRST_YEAR_MIN_PRODUCING} of "
                                           "them: a month not filed is not a zero, and a year mostly shut in, moved to "
                                           "another lease or plugged is not what came of the design. Reports are read, "
                                           "never output: a well that produced through the year and made little stays",
                                   "min_producing_months": FIRST_YEAR_MIN_PRODUCING,
                                   "production_store": {"built": pm.get("built"), "latest_month": pm.get("latest_month")},
                                   "set_aside": {k: len(v) for k, v in aside.items()},
                                   "set_aside_apis": sorted(a for v in aside.values() for a in v)},
                    "fit": {"rule": "gradient-boosted trees of a fixed length, early stopping off: the fit draws on no "
                                    "random number, so the same wells give the same model in any order",
                            "rounds": CFG["max_iter"],
                            "held_out_by_rounds": val["held_out_by_rounds"]},
                    "validation": "25 km blocks in Texas Centric Albers, five folds, a block's fold (its column + 2 x its "
                                  "row) mod 5 so that it keeps its fold whichever wells join or leave; training wells "
                                  "within 2 km of any test well dropped from that fold",
                    "rule": "the design adds skill where its mean R2 gain over the folds is positive and exceeds the folds' "
                            "spread of it; curves are said only then, and only inside each play's 10th to 90th percentile",
                    "curves": {"rule": f"a curve is the mean of {CFG['resamples']} fits, each on the wells reweighted block "
                                       "by block, a block's weight a Poisson(1) count read off a hash of its grid position "
                                       "and the resample's number; inside_range keeps the change from the wells' 10th "
                                       f"percentile to their 90th, and the {CFG['band'][0]}th to {CFG['band'][1]}th "
                                       "percentile of that change over the resamples: where that band holds zero, no "
                                       "response is said",
                               "resamples": CFG["resamples"], "band_percentiles": CFG["band"]},
                    "not_in_the_model": "the operator, the bench within the formation a well landed in, the rock beyond "
                                        "depth and place, choke and artificial-lift practice",
                    "landing": {"rule": "the deepest of the play's target formations whose top lies at or above the "
                                         f"job's true vertical depth, where it and RRC's total depth agree within "
                                         f"{LANDING_DEPTH_AGREE:.0%}: the well's own filed top (within "
                                         f"{LANDING_OWN_SLACK_FT} ft below it), else the median top filed by at "
                                         f"least {LANDING_MIN_TOPS} well bores within {LANDING_RADIUS_M:,.0f} m",
                                "targets": {p: [c for c, _rx in t] for p, t in TARGETS.items()},
                                "wells": {c: sum(1 for r in rs if r["landing"] == c) for c in LANDING_CLASSES},
                                "not_named": sum(1 for r in rs if r["landing"] is None),
                                "checked_against_field_names": check},
                    "water_on_test": {"rule": "each well's latest test that reported production: a W-10's water/oil "
                                              "ratio (bbl a barrel of oil), a G-10's water/gas ratio (bbl a million cubic "
                                              "feet; none from a G-10 that reported its gas alone), by the months the "
                                              "well had produced when tested",
                                      "ages": [[lo, hi, label] for lo, hi, label in WATER_AGES],
                                      "min_wells": MIN_WATER_WELLS,
                                      "tested": {k: sum(1 for r in rs if (r.get("_water") or (None,))[0] == k)
                                                 for k in ("oil", "gas")}},
                    "is_not": "an engineering design or a forecast: a pattern in what offset wells did and what came of it"},
           "n": len(rs), "folds": folds, "cv": cv, "design_adds_skill": adds, "plays": plays}
    with open(OUT + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(OUT + ".tmp", OUT)
    log(json.dumps({"cv": cv, "design_adds_skill": adds}))
    return out


if __name__ == "__main__":
    build()
