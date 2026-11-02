"""TWDB GWDB well tests — what one well produced during one test →
data/water/gwdb_welltest.json.

`WellTest` is the one table in the Groundwater Database that records a
well's production: the test type, the yield in gallons per minute, the
drawdown in decimal feet below the static level and the test's length in
decimal hours, per TWDB's own column descriptions. The table already
reaches parcels through `gwdb_bulk`, which keeps the latest yield per
well; this store keeps **every** test, with the test type the stamp drops
and the reported values the stamp cannot represent.

Why the type matters. Of 7,860 rows only about a third are recorded as
`Pump`. The rest are `Jetted` and `Bailer` observations taken while
drilling, `Estimated` figures that are not measurements at all, `Other`
with a free-text description, and `Unknown`. Calling all of them a pump
test overstates every one of them, so the type travels with the number
and `Unknown` stays unknown.

Why the reported form matters. The Yield column is text. Most rows are a
plain number, but some are written "30+" — a lower bound, not a value —
and some are ranges like "15-20". Each is kept as what it is: a number,
an at-least, or a low-to-high band. None becomes a midpoint presented as
a measurement.

Specific capacity (gallons per minute per foot of drawdown) is computed
only where a `Pump` test reports both an exact yield and a positive
drawdown, because that ratio means nothing for a bailed hole or an
estimate.

County distributions cover `Pump` tests with an exact yield only, and are
published only where at least five such tests exist in that county and
aquifer. A distribution of past test observations is not a yield a new
well would make, not a sustainable rate, and not the aquifer's capacity.

Owner, driller and remarks columns are never read past the parser.
Nothing here is stamped; the store is read at render time.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import io
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_gwdb as _g                                                   # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ZIP = os.path.join(ROOT, "data", "gwdb", "raw", "GWDBDownload.zip")
OUT = os.path.join(ROOT, "data", "water", "gwdb_welltest.json")
VERSION = "gwdb-welltest-1"

# The Yield column is free text. Only unambiguous spellings are read; a
# fraction, a slash, a word or a bare "?" is dropped with its raw value
# recorded, never guessed at.
NUM = re.compile(r"^-?(?:\d{1,3}(?:,\d{3})+|\d*)(?:\.\d+)?$")
AT_LEAST = re.compile(r"^(\d+(?:\.\d+)?)\s*\+$")
APPROX = re.compile(r"^~\s*(\d+(?:\.\d+)?)$|^(\d+(?:\.\d+)?)\s*\+[/-]-?$")
RANGE = re.compile(r"^(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)$")
# A test type that is an actual pumping test. Everything else is kept and
# named, but never counted into a distribution or a specific capacity.
PUMP = "Pump"
MIN_YEAR, MAX_YEAR = 1850, _dt.date.today().year + 1
MIN_N = 5                                # below this a county quartile is noise


def _date(r: dict) -> tuple:
    """(YYYY-MM-DD or None, why it is None). A two-digit year is refused
    rather than given a century."""
    d = _g._day(r.get("WellTestDate"))
    if d:
        y = int(d[:4])
        return (d, "") if MIN_YEAR <= y <= MAX_YEAR else (None, "year out of range")
    y, m, dd = ((r.get(k, "") or "").strip() for k in ("WellTestYear", "WellTestMonth", "WellTestDay"))
    if not y.isdigit() or not int(y):
        return None, "no year"
    yi = int(y)
    if not (MIN_YEAR <= yi <= MAX_YEAR):
        return None, "year out of range"
    if m.isdigit() and dd.isdigit() and int(m) and int(dd):
        try:
            return _dt.date(yi, int(m), int(dd)).isoformat(), ""
        except ValueError:
            return f"{yi:04d}", "day out of range; year kept"
    return f"{yi:04d}", ""


def _yield(raw: str) -> tuple:
    """(gpm, form, low, high). form is 'number', 'at least', 'range' or ''."""
    s = (raw or "").strip()
    if not s:
        return None, "", None, None
    if NUM.match(s) and any(c.isdigit() for c in s):
        v = float(s.replace(",", ""))
        return (v, "number", None, None) if v > 0 else (None, "", None, None)
    m = AT_LEAST.match(s)
    if m:
        v = float(m.group(1))
        return (v, "at least", None, None) if v > 0 else (None, "", None, None)
    m = APPROX.match(s)
    if m:
        v = float(m.group(1) or m.group(2))
        return (v, "approximate", None, None) if v > 0 else (None, "", None, None)
    m = RANGE.match(s)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if 0 < lo <= hi:
            return None, "range", lo, hi
    return None, "", None, None


def _quartiles(vals: list) -> dict:
    v = sorted(vals)
    n = len(v)

    def q(p):
        i = p * (n - 1)
        lo, hi = int(i), min(int(i) + 1, n - 1)
        return round(v[lo] + (v[hi] - v[lo]) * (i - lo), 1)
    return {"n": n, "min": round(v[0], 1), "p25": q(0.25), "p50": q(0.5), "p75": q(0.75), "max": round(v[-1], 1)}


def _fp(date, gpm, dd, hours) -> str:
    """The fingerprint of one test across the four values gwdb_bulk stamps on
    a parcel. It is an exact match on four published numbers from the same
    row of the same table — never a distance, never a name."""
    def n(v):
        return "" if v is None else repr(round(float(v), 6))
    return f"{date or ''}|{n(gpm)}|{n(dd)}|{n(hours)}"


def build() -> dict:
    z = zipfile.ZipFile(ZIP)
    wells: dict = {}
    types: dict = {}
    by_county: dict = {}
    fp: dict = {}
    well_county: dict = {}
    drop = {"no yield": 0, "unparsable yield": 0, "no well": 0, "duplicate row": 0}
    refused: list = []
    dates_dropped: dict = {}
    rows = 0
    for r in _g._rows(z, "WellTest"):
        rows += 1
        well = (r.get("StateWellNumber") or "").strip()
        if not well:
            drop["no well"] += 1
            continue
        raw = (r.get("Yield") or "").strip()
        gpm, form, lo, hi = _yield(raw)
        if not raw:
            drop["no yield"] += 1
            continue
        if not form:
            drop["unparsable yield"] += 1
            refused.append(raw[:24])
            continue
        d, why = _date(r)
        if why:
            dates_dropped[why] = dates_dropped.get(why, 0) + 1
        t = (r.get("TestType") or "").strip() or "Unknown"
        types[t] = types.get(t, 0) + 1
        ddn = _g._f(r.get("Drawdown"))
        hrs = _g._f(r.get("Hours"))
        rec = {"type": t, "date": d, "form": form}
        if gpm is not None:
            rec["gpm"] = gpm
        if form == "range":
            rec["gpm_low"], rec["gpm_high"] = lo, hi
        if (r.get("TestTypeOtherDesc") or "").strip():
            rec["type_detail"] = r["TestTypeOtherDesc"].strip()[:80]
        if ddn is not None:
            rec["drawdown_ft"] = ddn
        if hrs is not None:
            rec["hours"] = hrs
        aq = (r.get("Aquifer") or "").strip()
        if aq:
            rec["aquifer"] = aq
        cty0 = (r.get("County") or "").strip()
        if cty0:
            well_county.setdefault(well, cty0)
        # specific capacity only where a pumping test reports both numbers
        if t == PUMP and form == "number" and ddn is not None and ddn > 0:
            rec["specific_capacity_gpm_ft"] = round(gpm / ddn, 3)
        # The source repeats some rows exactly; an identical test at the same
        # well is one test, not two, or a count of tests overstates the record.
        same = wells.setdefault(well, [])
        if rec in same:
            drop["duplicate row"] += 1
            continue
        same.append(rec)
        key = _fp(d, gpm, ddn, hrs)
        if key in fp and fp[key] != t:
            fp[key] = None                          # two tests share the values and disagree: say nothing
        else:
            fp.setdefault(key, t)
        if t == PUMP and form == "number":
            cty = (r.get("County") or "").strip()
            if cty:
                by_county.setdefault(cty, {}).setdefault(aq or "unstated aquifer", []).append(gpm)
    for v in wells.values():
        v.sort(key=lambda x: (x.get("date") or "", x.get("type") or ""))
    counties = {c: {a: _quartiles(v) for a, v in aqs.items() if len(v) >= MIN_N}
                for c, aqs in sorted(by_county.items())}
    counties = {c: a for c, a in counties.items() if a}
    thin = sum(1 for aqs in by_county.values() for v in aqs.values() if len(v) < MIN_N)
    meta_src = {}
    p = os.path.join(ROOT, "data", "gwdb", "gwdb.meta.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            meta_src = json.load(fh)
    doc = {
        "meta": {
            "version": VERSION,
            "built": _dt.date.today().isoformat(),
            "source": "TWDB Groundwater Database, WellTest table",
            "gwdb_vintage": (meta_src.get("vintage") or "")[:10] or None,
            "zip_sha256": meta_src.get("zip_sha256"),
            "units": {
                "gpm": "yield in gallons per minute, as the source reports it (TWDB column description)",
                "drawdown_ft": "the maximum decline of water level from the non-pumping static level, decimal feet",
                "hours": "the duration of the test, decimal hours",
                "specific_capacity_gpm_ft": "yield divided by drawdown, gallons per minute per foot — computed only "
                                            "for a Pump test reporting an exact yield and a positive drawdown",
            },
            "counts": {"rows": rows, "tests": sum(len(v) for v in wells.values()), "wells": len(wells),
                       "with_drawdown": sum(1 for v in wells.values() for t in v if "drawdown_ft" in t),
                       "with_hours": sum(1 for v in wells.values() for t in v if "hours" in t),
                       "with_specific_capacity": sum(1 for v in wells.values() for t in v
                                                     if "specific_capacity_gpm_ft" in t),
                       "counties_with_a_distribution": len(counties),
                       "wells_with_a_county": len(well_county)},
            "test_types": dict(sorted(types.items(), key=lambda kv: -kv[1])),
            "forms": {f: sum(1 for v in wells.values() for t in v if t["form"] == f)
                      for f in ("number", "at least", "approximate", "range")},
            "dropped": drop,
            "yields_refused": sorted(set(refused)),
            "dates_refused": dates_dropped,
            "distribution_rule": f"Pump tests with an exact yield only; published per county and aquifer where at "
                                 f"least {MIN_N} such tests exist ({thin} county-aquifer groups fall below that and "
                                 f"are held back rather than published thin)",
            "fingerprint": "date, yield, drawdown and hours together — the four values gwdb_bulk stamps on a parcel "
                           "— so a stamped yield can be matched back to its test type; where two tests share all "
                           "four values and disagree on type, the type is left unsaid",
            "limitations": [
                "A test yield is what one well produced during one test of a stated type and length on a date. It is "
                "not a sustained rate, not the aquifer's capacity, and not what a new well on another tract would "
                "make.",
                "Only about a third of the rows are recorded as Pump tests. Jetted and Bailer figures are taken while "
                "drilling and Estimated figures are not measurements; the type travels with every number.",
                "A yield written '30+' is a lower bound, '170+-' is approximate and '15-20' is a band. None is an "
                "exact measurement, none is averaged into one, and only exact yields enter a distribution.",
                "Specific capacity here is a single-point ratio from one test, not an aquifer transmissivity and not "
                "a well efficiency.",
                "TWDB disclaims accuracy and says most well locations are unverified; a test belongs to its well, "
                "never to a parcel.",
            ],
        },
        "wells": wells,
        "well_county": dict(sorted(well_county.items())),
        "counties": counties,
        "fingerprints": {k: v for k, v in fp.items() if v},
    }
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.parse_args(argv)
    if not os.path.exists(ZIP):
        print(f"missing {ZIP} — run build_gwdb.py first", file=sys.stderr)
        return 2
    doc = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT + ".part", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(OUT + ".part", OUT)
    m = doc["meta"]
    c = m["counts"]
    print(f"gwdb well tests: {c['tests']:,} of {c['rows']:,} rows at {c['wells']:,} wells "
          f"-> {OUT} ({os.path.getsize(OUT) / 1024:.0f} KB)")
    print("  types:", ", ".join(f"{k} {v:,}" for k, v in m["test_types"].items()))
    print("  forms:", ", ".join(f"{k} {v:,}" for k, v in m["forms"].items()), "| dropped:", m["dropped"])
    print(f"  specific capacity on {c['with_specific_capacity']:,} pump tests; "
          f"{c['counties_with_a_distribution']} counties carry a distribution")
    print("  dates refused:", m["dates_refused"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
