"""Water Quality Portal results for the characteristics that matter to a
water screen → data/water/wqp_results.json.

The station store (build_wqp_stations.py) says what has been sampled
where and when. This says what those samples found, for a short list of
characteristics with unambiguous units:

    Total dissolved solids, Chloride, Sulfate, Nitrate (as N),
    Specific conductance, Arsenic

For each, the portal's statewide `Result` search (narrowResult profile,
zipped) is streamed to a temporary archive, summarised per station, and
the archive is deleted — the manifest keeps its bytes, sha256, row count
and fetch time so the pull is traceable and resumable.

Per station and characteristic: how many results, how many were reported
as non-detects (never counted as zero), the first and last sample dates,
the latest value with its date and sample fraction, and the median,
lowest and highest of the numeric results. Rows whose unit is not on the
characteristic's allowlist are dropped and counted, never converted by
guess; nitrate is kept only where the unit or the method specification says it is as nitrogen, so a nitrate-ion figure and one with no basis stated are both left out rather than read as nitrogen. That
allowlist also keeps solids out of the water figures: arsenic reported
in mg/kg or ug/g is a sediment or tissue concentration, and it is
dropped rather than read as a concentration in water.

A result is what one sample at one station found on one day. It is not
the water's condition today, not a standard (no drinking-water limit
applies to raw surface water), and never this parcel's water.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import io
import json
import os
import re
import statistics
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio
from netrule import Refused                                       # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "wqp_results")
MANIFEST = os.path.join(RAW, "manifest.json")
OUT = os.path.join(ROOT, "data", "water", "wqp_results.json")
URL = "https://www.waterqualitydata.us/data/Result/search"
VERSION = "wqp-results-1"

# characteristic → allowed units (lower-cased) with the factor to the stored unit
CHARS = {
    # a ton per acre-foot is a concentration (907,184.74 g in 1,233,481.84 L = 735.5 mg/L); a ton per day is a load and is not one
    "Total dissolved solids": {"unit": "mg/L", "units": {"mg/l": 1.0, "ug/l": 0.001, "g/l": 1000.0, "tons/ac ft": 735.5, "tons/acre-ft": 735.5, "tons/acre ft": 735.5}},
    "Chloride":               {"unit": "mg/L", "units": {"mg/l": 1.0, "ug/l": 0.001}},
    "Sulfate":                {"unit": "mg/L", "units": {"mg/l": 1.0, "ug/l": 0.001}},
    "Nitrate":                {"unit": "mg/L as N", "units": {"mg/l": 1.0, "mg/l as n": 1.0}, "as_n": True},
    "Specific conductance":   {"unit": "uS/cm", "units": {"us/cm": 1.0, "umho/cm": 1.0, "umhos/cm": 1.0, "usiemens/cm": 1.0}},
    "Arsenic":                {"unit": "ug/L", "units": {"ug/l": 1.0, "mg/l": 1000.0}},
}


def norm_unit(u) -> str:
    """'uS/cm @25C' → 'us/cm'; 'mg/L as N' → 'mg/l as n'. Reference temperature is a condition, not a unit."""
    u = re.sub(r"\s+", " ", str(u or "").strip().lower()).replace("\u00b5", "u")
    u = re.sub(r"\s*@\s*25\s*c\b", "", u)
    return u.strip()


def basis_of(row) -> str:
    """The stated basis of a result, from its unit and method specification ('as n', 'as no3', or '')."""
    t = (str(row.get("MethodSpecificationName") or "") + " " + str(row.get("ResultMeasure/MeasureUnitCode") or "")).lower()
    t = re.sub(r"\s+", "", t)
    if "asno3" in t or "asnitrate" in t:
        return "as no3"
    if "asn" in t:
        return "as n"
    return ""


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _manifest() -> dict:
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as fh:
            return json.load(fh)
    return {"source": URL, "characteristics": {}}


def _save_manifest(m: dict) -> None:
    os.makedirs(RAW, exist_ok=True)
    storeio.write_json(MANIFEST, m, indent=1, sort_keys=True)


class _ClientError(RuntimeError):
    """A client error but a 429: raised at once, never asked again."""


def download(char: str, path: str, tries: int = 4) -> None:
    """One characteristic's Texas results, under the network rule (netrule.py): a 403 or 407 is refused at once and never
    asked again, any other client error but a 429 raised at once; a reset, a timeout, a 429 or a server error tried again."""
    import requests
    params = {"statecode": "US:48", "characteristicName": char, "mimeType": "csv", "zip": "yes", "dataProfile": "narrowResult"}
    last: Exception | None = None
    for i in range(tries):
        try:
            with requests.get(URL, params=params, timeout=1800, stream=True, headers={"User-Agent": "acre-ai water research (python-requests)"}) as r:
                if r.status_code in (403, 407):      # the network rule (netrule.py): a refusal is never asked again
                    raise Refused(f"{URL} ({char}): {r.status_code} (not retried)")
                if r.status_code != 200 and r.status_code != 429 and r.status_code < 500:
                    raise _ClientError(f"{URL} ({char}): {r.status_code} {r.text[:200]}")
                if r.status_code != 200:
                    last = RuntimeError(f"{r.status_code} {r.text[:200]}")
                else:
                    with open(path + ".part", "wb") as fh:
                        for chunk in r.iter_content(1 << 20):
                            fh.write(chunk)
                    os.replace(path + ".part", path)
                    return
        except (Refused, _ClientError):
            raise
        except Exception as e:                       # noqa: BLE001 — a reset, a timeout, a 429 or a server error: retried, then raised
            last = e
        time.sleep(2 ** i)
    raise last if last is not None else RuntimeError(f"{URL} ({char}): asked {tries} times, no answer")


def _rows(path: str):
    """Rows of the single CSV inside the portal's zip."""
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(name) as fh:
            for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace")):
                yield r


def summarise(rows, char: str) -> tuple[dict, dict]:
    """({station: summary}, counts) for one characteristic."""
    spec = CHARS[char]
    by: dict[str, dict] = {}
    n = dropped_unit = dropped_value = dropped_basis = censored = 0
    for r in rows:
        n += 1
        sid = r.get("MonitoringLocationIdentifier")
        if not sid:
            continue
        date = str(r.get("ActivityStartDate") or "")[:10]
        s = by.setdefault(sid, {"n": 0, "censored": 0, "values": [], "first": None, "last": None,
                                "latest": None, "latest_date": None, "latest_fraction": None, "fractions": {}})
        if (r.get("ResultDetectionConditionText") or "").strip():
            s["censored"] += 1
            censored += 1
            continue
        unit = norm_unit(r.get("ResultMeasure/MeasureUnitCode"))
        factor = spec["units"].get(unit)
        if factor is None:
            dropped_unit += 1
            continue
        if spec.get("as_n") and basis_of(r) != "as n":
            # nitrate as nitrate-ion, or with no basis stated at all, is a different number; neither is read as nitrogen
            dropped_basis += 1
            continue
        raw = (r.get("ResultMeasureValue") or "").strip()
        try:
            v = float(raw) * factor
        except ValueError:
            dropped_value += 1
            continue
        frac = (r.get("ResultSampleFractionText") or "unstated").strip() or "unstated"
        s["n"] += 1
        s["values"].append(v)
        s["fractions"][frac] = s["fractions"].get(frac, 0) + 1
        if date:
            s["first"] = date if s["first"] is None else min(s["first"], date)
            if s["last"] is None or date >= s["last"]:
                s["last"], s["latest"], s["latest_date"], s["latest_fraction"] = date, round(v, 4), date, frac
    out = {}
    for sid, s in by.items():
        if not s["values"]:
            if s["censored"]:
                out[sid] = {"n": 0, "censored": s["censored"], "unit": spec["unit"]}
            continue
        vs = s.pop("values")
        out[sid] = {"n": s["n"], "censored": s["censored"], "unit": spec["unit"], "first": s["first"], "last": s["last"],
                    "latest": s["latest"], "latest_date": s["latest_date"], "latest_fraction": s["latest_fraction"],
                    "median": round(statistics.median(vs), 4), "min": round(min(vs), 4), "max": round(max(vs), 4),
                    "fractions": s["fractions"]}
    return out, {"rows": n, "kept": sum(v.get("n", 0) for v in out.values()), "censored": censored,
                 "dropped_unit": dropped_unit, "dropped_basis": dropped_basis, "dropped_value": dropped_value, "stations": len(out)}


def fetch(chars=None, keep_archive: bool = False) -> dict:
    m = _manifest()
    os.makedirs(RAW, exist_ok=True)
    for char in (chars or list(CHARS)):
        if char in m["characteristics"]:
            print(f"  {char}: cached", flush=True)
            continue
        path = os.path.join(RAW, char.replace(" ", "_") + ".zip")
        print(f"  {char}: downloading…", flush=True)
        download(char, path)
        size, sha = os.path.getsize(path), _sha(path)
        summ, counts = summarise(_rows(path), char)
        with open(os.path.join(RAW, char.replace(" ", "_") + ".json"), "w", encoding="utf-8") as fh:
            json.dump(summ, fh, separators=(",", ":"))
        if not keep_archive:
            os.remove(path)                                  # the summary and the manifest carry it forward
        m["characteristics"][char] = {"bytes": size, "sha256": sha, "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                                      "archive_kept": keep_archive, **counts}
        _save_manifest(m)
        print(f"    {counts['rows']:,} rows → {counts['kept']:,} kept at {counts['stations']:,} stations "
              f"({counts['censored']:,} non-detects, {counts['dropped_unit']:,} off-unit, {counts['dropped_basis']:,} off-basis, {counts['dropped_value']:,} unreadable)", flush=True)
    return m


def build(out_path: str = OUT) -> dict:
    m = _manifest()
    stations: dict[str, dict] = {}
    for char in CHARS:
        p = os.path.join(RAW, char.replace(" ", "_") + ".json")
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fh:
            for sid, s in json.load(fh).items():
                stations.setdefault(sid, {})[char] = s
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(),
            "source": "Water Quality Portal (EPA/USGS/NWQMC) — Result search, narrowResult profile, statewide per characteristic",
            "source_url": URL, "characteristics": {c: {"unit": CHARS[c]["unit"], **{k: v for k, v in (m["characteristics"].get(c) or {}).items() if k != "archive_kept"}} for c in CHARS},
            "stations": len(stations), "results_kept": sum(v.get("n", 0) for st in stations.values() for v in st.values()),
            "note": ("what the samples found, per station and characteristic: count, non-detects (never counted as zero), first and last dates, the latest value with its date and sample fraction, "
                     "and the median, lowest and highest. Units are converted only from an explicit allowlist per characteristic; nitrate is kept only as nitrogen, and per-mass units (mg/kg, ug/g — sediment and tissue) are dropped rather than read as water concentrations. A result is what one sample at one "
                     "station found on one day — not the water's condition today, not a standard (no drinking-water limit applies to raw surface water) and never this parcel's water. "
                     "Read at render time by the water_quality_monitoring line through wqpresults.py.")}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "stations": stations}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    print(f"→ {out_path}: {len(stations):,} stations, {meta['results_kept']:,} results kept")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--chars", help="comma-separated characteristic names")
    ap.add_argument("--keep-archive", action="store_true")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch([c.strip() for c in a.chars.split(",")] if a.chars else None, a.keep_archive)
    if a.build:
        build()
    if not (a.fetch or a.build):
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
