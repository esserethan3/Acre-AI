#!/usr/bin/env python3
"""
gwdb_bulk — what the nearest TWDB observation wells say about the water under
a parcel: the measured depth to water and how it has moved, what a sample of
the water held, and what a tested well yielded. Nearby evidence, never a
finding about the parcel itself.

    python3 platform/bulk/gwdb_bulk.py --summarize             # per-well summaries from data/gwdb (once per download)
    python3 platform/bulk/gwdb_bulk.py --county Comanche
    python3 platform/bulk/gwdb_bulk.py --counties Comanche,Lubbock,Hays [--ledger cad_local/.gwdb_done.json]

Reads data/gwdb/*.parquet (build_gwdb.py) and writes into cad_local/<County>.json, per parcel:

    parcel.gw_checked_m        3,219 (two miles): the radius searched from the centroid, on every parcel measured
    parcel.gw_evidence         levels+quality / levels / quality / none — which kinds of observation the radius held
    parcel.gw_source_vintage   the GWDB download's own date; every gw_ field below was read from that copy
    parcel.gw_level_well_m     metres to the observation well whose water level is reported
    parcel.gw_level_well       that well's TWDB state well number (an identifier, not an owner)
    parcel.gw_level_aquifer    the aquifer TWDB assigns the well
    parcel.gw_level_same_aquifer  True when that aquifer is the parcel's mapped major aquifer; False when the
                               nearest measured well draws from a different one, which is weaker evidence
    parcel.gw_level_ft         the latest publishable depth to water at that well, feet below land surface
    parcel.gw_level_date       when it was measured
    parcel.gw_level_method     how (steel tape, transducer, recorder …)
    parcel.gw_level_trend_ft_yr  change in depth to water per year at that well — POSITIVE means the water level
                               is falling (the depth growing); fitted only where the rule below is met
    parcel.gw_level_trend_n    annual medians in the fit
    parcel.gw_level_trend_years  the span of the fit, first to last year
    parcel.gw_level_trend_from the first year in the fit
    parcel.gw_quality_well_m   metres to the sampled well whose chemistry is reported
    parcel.gw_quality_well     its state well number
    parcel.gw_quality_aquifer  the aquifer TWDB assigns it
    parcel.gw_quality_same_aquifer  as above, for the sampled well
    parcel.gw_tds_mgl / parcel.gw_tds_date          total dissolved solids, mg/L, and the sample date
    parcel.gw_chloride_mgl / parcel.gw_chloride_date  chloride, mg/L, and the sample date
    parcel.gw_nitrate_n_mgl / parcel.gw_nitrate_date  nitrate as nitrogen, mg/L (a result reported as NO3 is converted)
    parcel.gw_arsenic_ugl / parcel.gw_arsenic_date  µg/L
    parcel.gw_fluoride_mgl / parcel.gw_fluoride_date  fluoride, mg/L, and the sample date
    parcel.gw_uranium_ugl / parcel.gw_uranium_date    uranium, µg/L, and the sample date
    parcel.gw_radium_pcil / parcel.gw_radium_date   radium 226 + 228, pCi/L, or the one isotope the sample carried
    parcel.gw_radium_basis     "226+228", "226 only" or "228 only"
    parcel.gw_quality_censored analytes whose latest result was reported as "less than" a reporting limit —
                               the number stored is that limit, not a concentration
    parcel.gw_yield_well_m     metres to the nearest tested well
    parcel.gw_yield_gpm        its reported yield, gallons per minute
    parcel.gw_yield_at_least   True where the source wrote the yield with a trailing plus
    parcel.gw_yield_date / parcel.gw_yield_drawdown_ft / parcel.gw_yield_hours   the test's date, drawdown and duration

WHAT THIS IS, AND IS NOT. Every number above was measured in a well that is
not on this parcel, by an agency that says most of its well locations are
unverified. A depth to water two miles away in the same aquifer is the best
public evidence of what a driller will meet; in a different aquifer it is a
different question, and the flag says so. A chemistry result is what one
sample from one well held on one date. None of it says the parcel's own water
is present, absent, safe, unsafe or treatable; the absence of any well within
two miles is the absence of public evidence, nothing more.

THREE DEPTHS, KEPT APART. gw_level_ft is where the water STANDS in an
observation well (feet below land surface). The wells passes' well_depth_ft
and area_well_median_depth_ft are how deep drillers DRILLED. gw_yield_gpm
is what a pump test PRODUCED. They answer different
questions and are never combined here.

THE TREND RULE. A trend is fitted only at the reported well, only from
measurements TWDB marks Publishable and does not annotate as questionable,
only over the last thirty years of the record, and only where at least five
calendar years have a measurement spanning at least ten years. Each year is
reduced to its median depth first, so a recorder well logging every hour
counts no more than a well read once a year; the slope is ordinary least
squares of annual median depth on year. No rule met, no trend written.

THE CHEMISTRY RULE. For each analyte the latest result at the chosen well is
reported, from samples TWDB does not mark as insufficiently purged or
contaminated. Units are read from each row: nitrate reported as NO3 is
converted to nitrogen (× 0.2259), arsenic reported in mg/L to µg/L. A
result flagged "<" is censored — stored as the limit and named in
gw_quality_censored. Standards for comparison live in the site line, not
here: EPA's primary MCLs (arsenic 10 µg/L, nitrate 10 mg/L as N, fluoride
4.0 mg/L, uranium 30 µg/L, combined radium 5 pCi/L) and secondary standards
(TDS 500 mg/L, chloride 250 mg/L, fluoride 2.0 mg/L), read from
epa.gov/ground-water-and-drinking-water/national-primary-drinking-water-regulations
and epa.gov/sdwa/secondary-drinking-water-standards-guidance-nuisance-chemicals
on 2026-09-15; Texas adopts them at 30 TAC §290.104–.105 and §290.118.

CHOOSING THE WELL. Within the radius, wells in the parcel's mapped major
aquifer come before wells in another one, and within each a well measured
recently (a level within 15 years of the download, a sample within 25) comes
before one whose record ended long ago; nearest first inside each tier. Only
when no well in the parcel's aquifer holds the observation wanted does a well
in another aquifer serve, and the same_aquifer flag says so. Level, chemistry
and yield are chosen independently, so the three wells may differ; the dates
are always written, so an old reading is never dressed as a current one.
"""
from __future__ import annotations
import argparse, json, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

GWDB = os.path.join(ROOT, "data", "gwdb")
SUMMARY = os.path.join(GWDB, "well_summary.json")
LEDGER = os.path.join(ROOT, "cad_local", ".gwdb_done.json")
RADIUS_M = 3219.0            # two miles
TREND_WINDOW_Y = 30
TREND_MIN_N = 5
TREND_MIN_SPAN = 10
NO3_TO_N = 14.0067 / 62.0049
VERSION = "gwdb_bulk-1"

ANALYTES = {                 # USGS/WATSTORE parameter code → (analyte, unit the field carries, factor by reported unit)
    "70301": ("tds", "mg/L"), "70300": ("tds", "mg/L"),
    "00940": ("chloride", "mg/L"), "00941": ("chloride", "mg/L"),
    "00618": ("nitrate_n", "mg/L"), "00620": ("nitrate_n", "mg/L"), "00631": ("nitrate_n", "mg/L"),
    "71851": ("nitrate_n", "mg/L as NO3"), "71850": ("nitrate_n", "mg/L as NO3"), "71852": ("nitrate_n", "mg/L as NO3"),
    "01000": ("arsenic", "ug/L"), "01002": ("arsenic", "ug/L"),
    "00950": ("fluoride", "mg/L"), "00951": ("fluoride", "mg/L"),
    "22703": ("uranium", "ug/L"),
    "11500": ("radium", "pCi/L"), "11503": ("radium", "pCi/L"),
    "09511": ("radium226", "pCi/L"), "09503": ("radium226", "pCi/L"), "81366": ("radium228", "pCi/L"),
}
FIELD_OF = {"tds": "parcel.gw_tds_mgl", "chloride": "parcel.gw_chloride_mgl", "nitrate_n": "parcel.gw_nitrate_n_mgl",
            "arsenic": "parcel.gw_arsenic_ugl", "fluoride": "parcel.gw_fluoride_mgl", "uranium": "parcel.gw_uranium_ugl",
            "radium": "parcel.gw_radium_pcil"}
DATE_OF = {"tds": "parcel.gw_tds_date", "chloride": "parcel.gw_chloride_date", "nitrate_n": "parcel.gw_nitrate_date",
           "arsenic": "parcel.gw_arsenic_date", "fluoride": "parcel.gw_fluoride_date", "uranium": "parcel.gw_uranium_date",
           "radium": "parcel.gw_radium_date"}
FIELDS = ("parcel.gw_checked_m", "parcel.gw_evidence", "parcel.gw_source_vintage",
          "parcel.gw_level_well_m", "parcel.gw_level_well", "parcel.gw_level_aquifer", "parcel.gw_level_same_aquifer",
          "parcel.gw_level_ft", "parcel.gw_level_date", "parcel.gw_level_method",
          "parcel.gw_level_trend_ft_yr", "parcel.gw_level_trend_n", "parcel.gw_level_trend_years", "parcel.gw_level_trend_from",
          "parcel.gw_quality_well_m", "parcel.gw_quality_well", "parcel.gw_quality_aquifer", "parcel.gw_quality_same_aquifer",
          *FIELD_OF.values(), *DATE_OF.values(), "parcel.gw_radium_basis", "parcel.gw_quality_censored",
          "parcel.gw_yield_well_m", "parcel.gw_yield_gpm", "parcel.gw_yield_at_least", "parcel.gw_yield_date",
          "parcel.gw_yield_drawdown_ft", "parcel.gw_yield_hours")


# ---------------------------------------------------------------- aquifer names, both sides
def aquifer_keys(name) -> set:
    """The canonical aquifer keys a name stands for. The parcel side writes
    TWDB's overlay names (TRINITY, EDWARDS, EDWARDS-TRINITY, CARRIZO,
    HUECO_BOLSON …, several joined by " / "); the GWDB writes its own
    (Edwards (Balcones Fault Zone), Edwards-Trinity Plateau, Carrizo-Wilcox,
    Hueco-Mesilla Bolson, and combinations joined by "/"). Both land here."""
    out = set()
    for part in str(name or "").replace("_", " ").split("/"):
        p = part.strip().lower()
        if not p or p == "none":
            continue
        if p.startswith("edwards-trinity (high"):
            out.add("edwards_trinity_hp")
        elif p.startswith("edwards-trinity"):
            out.add("edwards_trinity")
        elif p.startswith("edwards"):
            out.add("edwards_bfz")
        elif p.startswith("carrizo"):
            out.add("carrizo_wilcox")
        elif p.startswith("hueco"):
            out.add("hueco")
        elif p.startswith("gulf coast"):
            out.add("gulf_coast")
        elif p.startswith("pecos valley"):
            out.add("pecos_valley")
        elif p.startswith("ogallala"):
            out.add("ogallala")
        elif p.startswith("seymour"):
            out.add("seymour")
        elif p.startswith("trinity"):
            out.add("trinity")
        else:
            out.add(p.replace(" ", "_"))
    return out


# ---------------------------------------------------------------- per-well summaries
def trend(years: list, depths: list) -> dict | None:
    """OLS slope of annual median depth on year, or None where the rule is not met."""
    pts = sorted(zip(years, depths))
    if len(pts) < TREND_MIN_N or pts[-1][0] - pts[0][0] < TREND_MIN_SPAN:
        return None
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    if sxx == 0:
        return None
    slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx
    return {"ft_yr": round(slope, 2), "n": n, "years": pts[-1][0] - pts[0][0], "from": pts[0][0]}


def _plain_day(v) -> str | None:
    """YYYY-MM-DD from an HTTP Last-Modified ("Tue, 15 Sep 2026 02:03:33 GMT") or an ISO stamp."""
    if not v:
        return None
    s = str(v).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(s).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def summarize(gwdb: str = GWDB, dest: str = SUMMARY) -> dict:
    """One record per well with a location: latest level, level trend, latest
    chemistry per analyte, latest test. Written once per download; the county
    pass reads it instead of the two million rows."""
    import duckdb
    t0 = time.time()
    meta = json.load(open(os.path.join(gwdb, "gwdb.meta.json"), encoding="utf-8"))
    vintage = _plain_day(meta.get("zip_last_modified")) or _plain_day(meta.get("retrieved")) or ""
    con = duckdb.connect()
    con.execute(f"CREATE VIEW wells AS SELECT * FROM read_parquet('{os.path.join(gwdb, 'wells.parquet')}')")
    con.execute(f"CREATE VIEW levels AS SELECT * FROM read_parquet('{os.path.join(gwdb, 'levels.parquet')}')")
    con.execute(f"CREATE VIEW quality AS SELECT * FROM read_parquet('{os.path.join(gwdb, 'quality.parquet')}')")
    con.execute(f"CREATE VIEW tests AS SELECT * FROM read_parquet('{os.path.join(gwdb, 'tests.parquet')}')")
    out: dict = {}
    for well, lat, lon, aq, cls, depth in con.execute(
            "SELECT well, lat, lon, aquifer, classification, well_depth_ft FROM wells WHERE lat IS NOT NULL AND lon IS NOT NULL "
            "AND lat BETWEEN 25 AND 37 AND lon BETWEEN -107 AND -93").fetchall():
        out[well] = {"lat": lat, "lon": lon, "aq": aq, "cls": cls, "depth": depth}
    # latest publishable level per well
    for well, date, depth, method in con.execute(
            "SELECT well, arg_max(date, date), arg_max(depth_ft, date), arg_max(method, date) FROM levels "
            "WHERE publishable AND depth_ft IS NOT NULL AND date IS NOT NULL GROUP BY well").fetchall():
        if well in out:
            out[well]["level"] = {"date": date, "ft": depth, "method": method}
    # annual medians for the trend, last thirty years of the store's record
    maxy = (con.execute("SELECT max(CAST(substr(date, 1, 4) AS INTEGER)) FROM levels WHERE date IS NOT NULL").fetchone() or (None,))[0] or 0
    rows = con.execute(
        "SELECT well, CAST(substr(date, 1, 4) AS INTEGER) AS y, median(depth_ft) FROM levels "
        "WHERE publishable AND NOT questionable AND depth_ft IS NOT NULL AND date IS NOT NULL "
        f"AND CAST(substr(date, 1, 4) AS INTEGER) >= {maxy - TREND_WINDOW_Y} GROUP BY well, y ORDER BY well, y").fetchall()
    cur, ys, ds = None, [], []
    def _flush():
        if cur in out and ys:
            t = trend(ys, ds)
            if t:
                out[cur]["trend"] = t
    for well, y, med in rows:
        if well != cur:
            _flush(); cur, ys, ds = well, [], []
        ys.append(int(y)); ds.append(float(med))
    _flush()
    # latest chemistry per analyte per well, in the field's unit
    codes = ", ".join(f"'{c}'" for c in ANALYTES)
    for well, code, date, unit, flag, value in con.execute(
            f"SELECT well, code, arg_max(date, date), arg_max(unit, date), arg_max(flag, date), arg_max(value, date) FROM quality "
            f"WHERE code IN ({codes}) AND date IS NOT NULL AND value IS NOT NULL "
            "AND (reliability IS NULL OR reliability NOT LIKE 'Sample collected from well not sufficien%') "
            "AND (flag IS NULL OR flag <> 'value affected by contamination') GROUP BY well, code").fetchall():
        if well not in out:
            continue
        analyte, unit_expected = ANALYTES[code]
        v = float(value)
        u = (unit or "").strip().lower()
        if unit_expected == "mg/L as NO3":
            v *= NO3_TO_N
        elif unit_expected == "ug/L" and u.startswith("mg"):
            v *= 1000.0
        elif unit_expected == "mg/L" and (u.startswith("ug") or u.startswith("µg")):
            v /= 1000.0
        q = out[well].setdefault("q", {})
        prev = q.get(analyte)
        if prev is None or date > prev["date"]:
            q[analyte] = {"v": round(v, 4), "date": date, "lt": (flag or "").strip() == "<", "code": code}
    # radium: the combined figure where the source gives one, else the isotopes of the latest sample
    for rec in out.values():
        q = rec.get("q")
        if not q:
            continue
        if "radium" in q:
            q["radium"]["basis"] = "226+228"
        else:
            a, b = q.get("radium226"), q.get("radium228")
            if a and b and a["date"] == b["date"]:
                q["radium"] = {"v": round(a["v"] + b["v"], 4), "date": a["date"], "lt": a["lt"] and b["lt"], "basis": "226+228", "code": a["code"] + "+" + b["code"]}
            elif a or b:
                one = a or b
                q["radium"] = dict(one, basis="226 only" if a else "228 only")
        q.pop("radium226", None); q.pop("radium228", None)
    # latest test with a yield
    for well, date, y, atleast, dd, hours in con.execute(
            "SELECT well, arg_max(date, coalesce(date, '')), arg_max(yield_gpm, coalesce(date, '')), arg_max(yield_at_least, coalesce(date, '')), "
            "arg_max(drawdown_ft, coalesce(date, '')), arg_max(hours, coalesce(date, '')) FROM tests WHERE yield_gpm IS NOT NULL GROUP BY well").fetchall():
        if well in out:
            out[well]["test"] = {"date": date, "gpm": y, "at_least": bool(atleast), "drawdown": dd, "hours": hours}
    kept = {w: r for w, r in out.items() if any(k in r for k in ("level", "q", "test"))}
    doc = {"version": VERSION, "gwdb_version": meta.get("transformation_version"), "vintage": vintage[:10], "zip_sha256": meta.get("zip_sha256"),
           "built": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), "wells_located": len(out), "wells_with_evidence": len(kept),
           "rules": {"radius_m": RADIUS_M, "trend": f"OLS of annual median depth on year; >= {TREND_MIN_N} years spanning >= {TREND_MIN_SPAN} within the last {TREND_WINDOW_Y}; publishable, unannotated readings only; positive = depth growing",
                     "recent_level_years": RECENT_LEVEL_Y, "recent_sample_years": RECENT_SAMPLE_Y, "chemistry": "latest per analyte at the chosen well; unpurged and contaminated samples excluded; < kept as the limit and flagged"},
           "with_level": sum(1 for r in kept.values() if "level" in r), "with_trend": sum(1 for r in kept.values() if "trend" in r),
           "with_quality": sum(1 for r in kept.values() if "q" in r), "with_test": sum(1 for r in kept.values() if "test" in r),
           "seconds": round(time.time() - t0), "wells": kept}
    tmp = dest + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, dest)
    return doc


def load_summary(path: str = SUMMARY) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- the county pass
class WellIndex:
    def __init__(self, wells: dict, lat0: float):
        import numpy as np
        from scipy.spatial import cKDTree  # type: ignore[attr-defined]
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        self.ids = list(wells)
        self.recs = [wells[w] for w in self.ids]
        self.tree = cKDTree(np.array([[r["lon"] * self.kx, r["lat"] * self.ky] for r in self.recs], dtype=float)) if self.recs else None

    def within(self, lon: float, lat: float, r: float) -> list:
        """[(distance_m, well_id, record)] nearest first."""
        if self.tree is None:
            return []
        x, y = lon * self.kx, lat * self.ky
        idx = self.tree.query_ball_point([x, y], r)
        out = []
        for i in idx:
            rec = self.recs[i]
            d = math.hypot(rec["lon"] * self.kx - x, rec["lat"] * self.ky - y)
            out.append((d, self.ids[i], rec))
        out.sort(key=lambda t: t[0])
        return out


RECENT_LEVEL_Y = 15          # a level measured within this many years of the download is "recent"
RECENT_SAMPLE_Y = 25         # a chemistry sample within this many years is "recent"


def _recent(rec: dict, want: str, vintage_year: int) -> bool:
    if want == "level":
        d = rec["level"].get("date") or ""
        return d[:4].isdigit() and int(d[:4]) >= vintage_year - RECENT_LEVEL_Y
    if want == "q":
        return any((r.get("date") or "")[:4].isdigit() and int(r["date"][:4]) >= vintage_year - RECENT_SAMPLE_Y for r in rec["q"].values())
    return True


def pick(cands: list, want: str, parcel_keys: set, vintage_year: int = 9999):
    """The candidate to report: in the parcel's aquifer before another one,
    and recent before old within each — a well read last in 1965 half a mile
    away is not better evidence than one read last year a mile away. Nearest
    first inside each tier. Returns (candidate, same_aquifer)."""
    holding = [c for c in cands if want in c[2]]
    if not holding:
        return None, None
    for same_wanted in (True, False):
        for recent_wanted in (True, False):
            for c in holding:
                same = bool(aquifer_keys(c[2].get("aq")) & parcel_keys)
                if same == same_wanted and _recent(c[2], want, vintage_year) == recent_wanted:
                    return c, same
    return holding[0], bool(aquifer_keys(holding[0][2].get("aq")) & parcel_keys)


def evidence_for(rec: dict, cands: list, vintage: str) -> dict:
    """The gw_ fields for one parcel from its candidate wells (nearest first)."""
    out = {"parcel.gw_checked_m": RADIUS_M, "parcel.gw_source_vintage": vintage}
    keys = aquifer_keys(rec.get("parcel.major_aquifer"))
    vy = int(vintage[:4]) if vintage[:4].isdigit() else 9999
    lv, same = pick(cands, "level", keys, vy)
    if lv:
        d, wid, w = lv
        out.update({"parcel.gw_level_well_m": round(d, 1), "parcel.gw_level_well": wid, "parcel.gw_level_aquifer": w.get("aq"),
                    "parcel.gw_level_same_aquifer": bool(same), "parcel.gw_level_ft": w["level"]["ft"],
                    "parcel.gw_level_date": w["level"]["date"], "parcel.gw_level_method": w["level"].get("method")})
        if "trend" in w:
            t = w["trend"]
            out.update({"parcel.gw_level_trend_ft_yr": t["ft_yr"], "parcel.gw_level_trend_n": t["n"],
                        "parcel.gw_level_trend_years": t["years"], "parcel.gw_level_trend_from": t["from"]})
    qw, same = pick(cands, "q", keys, vy)
    if qw:
        d, wid, w = qw
        out.update({"parcel.gw_quality_well_m": round(d, 1), "parcel.gw_quality_well": wid, "parcel.gw_quality_aquifer": w.get("aq"),
                    "parcel.gw_quality_same_aquifer": bool(same)})
        censored = []
        for analyte, r in w["q"].items():
            if analyte in FIELD_OF:
                out[FIELD_OF[analyte]] = r["v"]; out[DATE_OF[analyte]] = r["date"]
                if r.get("lt"):
                    censored.append(analyte)
                if analyte == "radium":
                    out["parcel.gw_radium_basis"] = r.get("basis")
        if censored:
            out["parcel.gw_quality_censored"] = ",".join(sorted(censored))
    tw, _ = pick(cands, "test", keys, vy)
    if tw:
        d, wid, w = tw
        t = w["test"]
        out.update({"parcel.gw_yield_well_m": round(d, 1), "parcel.gw_yield_gpm": t["gpm"], "parcel.gw_yield_at_least": bool(t.get("at_least")),
                    "parcel.gw_yield_date": t.get("date"), "parcel.gw_yield_drawdown_ft": t.get("drawdown"), "parcel.gw_yield_hours": t.get("hours")})
    kinds = ("levels" if lv else "") + ("+" if lv and qw else "") + ("quality" if qw else "")
    out["parcel.gw_evidence"] = kinds or "none"
    return out


def stamp(path: str, summary: dict) -> dict:
    data, st = cadio.read_lite(path, ("location.lat", "location.lon", "parcel.major_aquifer") + FIELDS)
    lats = [r["location.lat"] for r in data.values() if isinstance(r, dict) and r.get("location.lat") is not None]
    lons = [r["location.lon"] for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not lats:
        raise SystemExit(f"{os.path.basename(path)}: no coordinates")
    pad = RADIUS_M / 100000.0
    box = (min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad)
    wells = {w: r for w, r in summary["wells"].items() if box[0] <= r["lon"] <= box[2] and box[1] <= r["lat"] <= box[3]}
    idx = WellIndex(wells, (box[1] + box[3]) / 2)
    vintage = summary.get("vintage") or ""
    n = nl = nq = nt = same = 0
    for rec in data.values():
        if not isinstance(rec, dict):
            continue
        for f in FIELDS:
            rec.pop(f, None)
        la, lo = rec.get("location.lat"), rec.get("location.lon")
        if la is None or lo is None:
            continue
        n += 1
        ev = evidence_for(rec, idx.within(lo, la, RADIUS_M), vintage)
        rec.update(ev)
        nl += "parcel.gw_level_ft" in ev; nq += "parcel.gw_quality_well" in ev; nt += "parcel.gw_yield_gpm" in ev
        same += bool(ev.get("parcel.gw_level_same_aquifer"))
    cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": n, "wells_in_box": len(wells), "with_level": nl, "level_same_aquifer": same, "with_quality": nq, "with_yield": nt,
            "vintage": vintage, "version": VERSION}


def run(county: str, cad_dir: str, summary: dict, ledger_path: str | None) -> dict:
    path = os.path.join(cad_dir, f"{county}.json")
    if not os.path.exists(path):
        res = {"status": "no_file"}
    else:
        t0 = time.time()
        res = stamp(path, summary)
        res["status"] = "evidence" if (res["with_level"] or res["with_quality"]) else "no_evidence_within_radius"
        res["seconds"] = round(time.time() - t0)
    if ledger_path:
        led = json.load(open(ledger_path, encoding="utf-8")) if os.path.exists(ledger_path) else {}
        led[county] = dict(res, at=time.strftime("%Y-%m-%d %H:%M"))
        tmp = ledger_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=1, sort_keys=True)
        os.replace(tmp, ledger_path)
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description="TWDB observation-well evidence per parcel")
    ap.add_argument("--county"); ap.add_argument("--counties", help="comma-separated; resumable through the ledger")
    ap.add_argument("--summarize", action="store_true", help="(re)build data/gwdb/well_summary.json from the store")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--ledger", default=LEDGER, help="progress ledger for --counties; --county alone writes it too")
    ap.add_argument("--redo", action="store_true", help="with --counties: re-stamp counties the ledger already has")
    a = ap.parse_args()
    if a.summarize or not os.path.exists(SUMMARY):
        doc = summarize()
        print(f"well_summary.json: {doc['wells_with_evidence']:,} wells with evidence of {doc['wells_located']:,} located — "
              f"levels {doc['with_level']:,}, trends {doc['with_trend']:,}, chemistry {doc['with_quality']:,}, tests {doc['with_test']:,} "
              f"(vintage {doc['vintage']}, {doc['seconds']}s)", flush=True)
        if not (a.county or a.counties):
            return
    summary = load_summary()
    names = [a.county] if a.county else [c.strip() for c in (a.counties or "").split(",") if c.strip()]
    led = json.load(open(a.ledger, encoding="utf-8")) if os.path.exists(a.ledger) else {}
    for c in names:
        if a.counties and not a.redo and (led.get(c) or {}).get("status") in ("evidence", "no_evidence_within_radius"):
            print(f"{c}: already stamped ({led[c]['at']}), skipped", flush=True); continue
        r = run(c, a.cad_dir, summary, a.ledger)
        print(f"{c:<14} {r['status']:<26} parcels {r.get('parcels', 0):>9,}  level {r.get('with_level', 0):>9,} "
              f"(same aquifer {r.get('level_same_aquifer', 0):,})  chemistry {r.get('with_quality', 0):>9,}  yield {r.get('with_yield', 0):>7,}  "
              f"wells in box {r.get('wells_in_box', 0):,}  {r.get('seconds', 0)}s", flush=True)


if __name__ == "__main__":
    main()
