"""Monthly production for an area's wells, read from the Railroad Commission's Production Data Query dump held on this
machine (data/water/raw/rrc_pdq/PDQ_DSV.zip, git-ignored) and kept small in data/subsurface/production.

    python3 platform/subsurface/prodmonthly.py --name martin-sec70 --lat 32.42992 --lon -101.890252 --miles 3

The wells store keeps each bore's production summed. This keeps the months themselves for the bores of one area:
every bore the scene builder could draw for a radius up to --miles (its candidate box, 1.6 times the radius).

The rules are the wells store's (platform/bulk/oil_sources.py), so the two agree where they overlap:
  - a month is kept only where the table flags its report as filed (PROD_REPORT_FILED_FLAG "Y"). A figure the table
    holds for a month not flagged filed is counted, never kept as production; a month after the dump's newest
    production month is the coming cycle's, not a report, and is not read;
  - volumes are oil and condensate in barrels, gas well gas and casinghead gas in thousand cubic feet, as reported.
    Texas production reports carry no water: produced water is unavailable here, never nought;
  - a lease key is "O-08-012345" (an oil lease) or "G-08-123456" (a gas well's id), six digits.

A bore's leases come from the Commission's well-completion table (OG_WELL_COMPLETION), which puts each completion on
its oil lease or gas well id. A lease with one bore on it reports that bore's production; a lease with more reports
theirs together, and its months are kept as the lease's, never split among its bores here.

Kept: lease keys; by month, as runs, the operator's Commission number (P-5) and the field number; the months.
Not kept: the district, lease, operator and field names on each line are never split out of it (the split stops at
the volumes), and the well-number column is dropped as it is read. A lease number and a P-5 number are numbers the
Commission assigns; neither is a name (docs/subsurface/DATA_RIGHTS.md).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import hashlib
import io
import json
import os
import sys
import time
import zipfile
from collections import defaultdict
from typing import Any, Iterator

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DUMP = os.path.join(ROOT, "data", "water", "raw", "rrc_pdq", "PDQ_DSV.zip")
OUT_DIR = os.path.join(ROOT, "data", "subsurface", "production")
VERSION = "subsurface-production-1"
MI_FT = 5280.0
BOX_FACTOR = 1.6  # the scene builder's candidate box (scene.build)

LC = "OG_LEASE_CYCLE_DATA_TABLE.dsv"
WC = "OG_WELL_COMPLETION_DATA_TABLE.dsv"
DR = "GP_DATE_RANGE_CYCLE_DATA_TABLE.dsv"

if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))


def lease_key(code: str, dist: str, lease: str) -> str | None:
    """The wells store's join key (oil_sources.lease_key): six digits for an oil lease and a gas well id alike."""
    code, dist, lease = code.strip(), dist.strip(), lease.strip()
    if code not in ("O", "G") or not dist or not lease.isdigit():
        return None
    return f"{code}-{dist}-{int(lease):06d}"


def _lines(z: zipfile.ZipFile, member: str) -> Iterator[str]:
    raw: Any
    with z.open(member) as raw:
        fh = io.TextIOWrapper(io.BufferedReader(raw, 1 << 22), encoding="latin-1", newline="")
        yield from fh


def _ym(s: str) -> int | None:
    s = s.strip()
    return int(s) if len(s) == 6 and s.isdigit() else None


def _vol(s: str) -> int:
    s = s.strip()
    return int(s) if s and s.lstrip("-").isdigit() else 0


def date_range(z: zipfile.ZipFile) -> dict:
    it = _lines(z, DR)
    hdr = next(it).rstrip("\r\n").split("}")
    row = next(it).rstrip("\r\n").split("}")
    d = dict(zip(hdr, row))
    return {
        "oldest_month": d.get("OLDEST_PROD_CYCLE_YEAR_MONTH"),
        "newest_month": d.get("NEWEST_PROD_CYCLE_YEAR_MONTH"),
        "extract_date": d.get("OIL_EXTRACT_DATE"),
    }


def completions(z: zipfile.ZipFile, apis: set[str]) -> tuple[dict, dict, dict]:
    """({api8: [lease keys]}, {lease key: [api8 on it]}, {api8: shut-in dates}) for the bores asked, two passes."""
    it = _lines(z, WC)
    ix = {h: i for i, h in enumerate(next(it).rstrip("\r\n").split("}"))}
    keys_of: dict = defaultdict(set)
    shut: dict = {}
    want: set = set()
    rows = []
    for line in it:
        f = line.rstrip("\r\n").split("}")
        cc, un = f[ix["API_COUNTY_CODE"]].strip(), f[ix["API_UNIQUE_NO"]].strip()
        if not (cc.isdigit() and un.isdigit()):
            continue
        api = f"{int(cc):03d}{int(un):05d}"
        k = lease_key(f[ix["OIL_GAS_CODE"]], f[ix["DISTRICT_NO"]], f[ix["LEASE_NO"]])
        if k is None:
            continue
        rows.append((k, api))
        if api in apis:
            keys_of[api].add(k)
            want.add(k)
            sd = {
                "wellbore_shut_in": f[ix["WELLBORE_SHUTIN_DT"]].strip(),
                "well_shut_in": f[ix["WELL_SHUTIN_DT"]].strip(),
                "rule_14b2_status": f[ix["WELL_14B2_STATUS_CODE"]].strip(),
            }
            sd = {a: b for a, b in sd.items() if b and b.strip("0")}
            if sd:
                shut[api] = sd
    on: dict = defaultdict(set)
    for k, api in rows:
        if k in want:
            on[k].add(api)
    return (
        {a: sorted(v) for a, v in keys_of.items()},
        {k: sorted(v) for k, v in on.items()},
        shut,
    )


def _runs(pairs: list[tuple[int, str]]) -> list[list]:
    """[(month, value)] in month order as [[from, to, value]] runs; a blank value is not a run."""
    out: list[list] = []
    for ym, v in pairs:
        if not v:
            continue
        if out and out[-1][2] == v:
            out[-1][1] = ym
        else:
            out.append([ym, ym, v])
    return out


def months(z: zipfile.ZipFile, keys: set[str], newest: int | None, log=print) -> dict:
    """{lease key: {"months": [[yyyymm, oil, gas, cond, csgd]], "unfiled_with_a_figure": [yyyymm],
    "operators": runs, "fields": runs}} for the leases asked."""
    it = _lines(z, LC)
    hdr = next(it).rstrip("\r\n").split("}")
    ix = {h: i for i, h in enumerate(hdr)}
    io_, ig, ic, ih = (ix[n] for n in ("LEASE_OIL_PROD_VOL", "LEASE_GAS_PROD_VOL", "LEASE_COND_PROD_VOL",
                                        "LEASE_CSGD_PROD_VOL"))
    iym, ifd, iop, ifl, igw = (ix[n] for n in ("CYCLE_YEAR_MONTH", "PROD_REPORT_FILED_FLAG", "OPERATOR_NO",
                                                "FIELD_NO", "GAS_WELL_NO"))
    cut = max(io_, ig, ic, ih, iym, ifd, iop, ifl) + 1  # the names come after the volumes and are never split out
    dists = {k.split("-")[1] for k in keys}
    rec: dict = {}
    ops: dict = defaultdict(list)
    fields: dict = defaultdict(list)
    n = kept = 0
    t0 = time.time()
    for line in it:
        n += 1
        if n % 10_000_000 == 0:
            log(f"    {n:,} rows read, {kept:,} kept, {time.time() - t0:.0f} s")
        p = line.split("}", 3)
        if len(p) < 4 or p[1] not in dists:
            continue
        k = lease_key(p[0], p[1], p[2])
        if k is None or k not in keys:
            continue
        f = line.split("}", cut)
        f[igw] = ""  # the well-number column is not kept
        ym = _ym(f[iym])
        if ym is None or (newest and ym > newest):
            continue
        r = rec.setdefault(k, {"months": [], "unfiled_with_a_figure": []})
        o, g, c, h = _vol(f[io_]), _vol(f[ig]), _vol(f[ic]), _vol(f[ih])
        if f[ifd].strip() != "Y":
            if o or g or c or h:
                r["unfiled_with_a_figure"].append(ym)
            continue
        r["months"].append([ym, o, g, c, h])
        ops[k].append((ym, f[iop].strip()))
        fields[k].append((ym, f[ifl].strip()))
        kept += 1
    for k, r in rec.items():
        r["months"].sort()
        r["unfiled_with_a_figure"].sort()
        r["operators"] = _runs(sorted(ops.get(k, [])))
        r["fields"] = _runs(sorted(fields.get(k, [])))
    log(f"    {n:,} rows read, {kept:,} months kept for {len(rec):,} leases, {time.time() - t0:.0f} s")
    return rec


def _sha256(path: str) -> str | None:
    note = path + ".json"
    if os.path.exists(note):
        try:
            return json.load(open(note)).get("sha256")
        except (OSError, ValueError):
            return None
    return None


def candidates(lat: float, lon: float, miles: float) -> tuple[list[dict], tuple]:
    from subsurface import geodesy, store

    frame = geodesy.Frame(round(lat, 6), round(lon, 6))
    half = miles * MI_FT * BOX_FACTOR
    lon0, lat0 = frame.to_geo(-half, -half)
    lon1, lat1 = frame.to_geo(half, half)
    return store.in_box(lon0, lat0, lon1, lat1), (lon0, lat0, lon1, lat1)


def reconcile(rows: list[dict], wells: dict, leases: dict, through: str | None) -> dict:
    """The months held against the wells store's sums, for bores the store calls a well's own production from one
    lease: the oil and casinghead gas to date, through the store's own latest month."""
    lim = int(through.replace("-", "")) if through else None
    same = close = differ = 0
    worst: list = []
    for r in rows:
        p = r.get("production") or {}
        if p.get("basis") != "well" or p.get("leases") or p.get("own_from"):
            continue
        ks = wells.get(r["api"]) or []
        if len(ks) != 1 or ks[0] not in leases:
            continue
        ms = [m for m in leases[ks[0]]["months"] if lim is None or m[0] <= lim]
        held = [sum(m[i] for m in ms) for i in (1, 2, 3, 4)]
        cum = p.get("cum") or [0, 0, 0, 0]
        if held == list(cum):
            same += 1
            continue
        tot_h, tot_s = sum(held), sum(cum)
        rel = abs(tot_h - tot_s) / max(1, tot_s)
        if rel <= 0.01:
            close += 1
        else:
            differ += 1
            worst.append([r["api"], round(rel, 4)])
    worst.sort(key=lambda x: -x[1])
    return {"through": through, "same": same, "within_1_percent": close, "differ": differ, "most_apart": worst[:10]}


def build(name: str, lat: float, lon: float, miles: float, dump: str = DUMP, log=print) -> dict:
    from subsurface import store

    if not os.path.exists(dump):
        raise FileNotFoundError(f"the production dump is not held on this machine: {dump}")
    if not 0.25 <= miles <= 6:
        raise ValueError("miles is 0.25 to 6")
    t0 = time.time()
    rows, box = candidates(lat, lon, miles)
    apis = {r["api"] for r in rows}
    log(f"  {len(apis):,} bores in the candidate box")
    z = zipfile.ZipFile(dump)
    dr = date_range(z)
    newest = _ym(dr.get("newest_month") or "")
    wells, on, shut = completions(z, apis)
    keys = {k for ks in wells.values() for k in ks}
    log(f"  {len(wells):,} bores on {len(keys):,} leases in the completion table")
    leases = months(z, keys, newest, log=log)
    for k in keys:
        leases.setdefault(k, {"months": [], "unfiled_with_a_figure": [], "operators": [], "fields": []})
        leases[k]["wells"] = on.get(k, [])
    sm = store.meta().get("production") or {}
    out = {
        "meta": {
            "version": VERSION,
            "name": name,
            "built": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "center": [lon, lat],
            "miles": miles,
            "box_wgs84": [round(v, 6) for v in box],
            "source": "Railroad Commission of Texas, Production Data Query dump (PDQ_DSV.zip): "
            + ", ".join([LC, WC, DR]),
            "dump": {"sha256": _sha256(dump), **dr},
            "store": {"version": store.meta().get("version"), "production_latest_month": sm.get("latest_month")},
            "units": {"oil": "bbl", "gas": "mcf", "condensate": "bbl", "casinghead": "mcf"},
            "month_row": ["yyyymm", "oil", "gas", "condensate", "casinghead"],
            "rules": [
                "a month is kept only where its report is flagged filed; a figure for a month not flagged filed is "
                "listed under unfiled_with_a_figure and never summed",
                "a lease with one bore on it reports that bore; a lease with more reports theirs together, kept as "
                "the lease's and never split here",
                "no water: Texas production reports carry none",
            ],
            "not_kept": "district, lease, operator and field names; the well-number column",
            "counts": {
                "bores_in_box": len(apis),
                "bores_with_a_lease": len(wells),
                "leases": len(keys),
                "leases_with_months": sum(1 for v in leases.values() if v["months"]),
                "months": sum(len(v["months"]) for v in leases.values()),
            },
            "reconciled_with_store": reconcile(rows, wells, leases, sm.get("latest_month")),
            "seconds": round(time.time() - t0, 1),
        },
        "wells": {a: {"leases": ks, **({"status": shut[a]} if a in shut else {})} for a, ks in sorted(wells.items())},
        "leases": {k: leases[k] for k in sorted(leases)},
    }
    return out


def write(obj: dict, name: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{name}.json.gz")
    raw = json.dumps(obj, separators=(",", ":"), sort_keys=False).encode()
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(raw)
    os.replace(tmp, path)
    return path


_CACHE: dict = {}


def load_all() -> list[dict]:
    """Every extract held, newest build first; read once a process."""
    if "all" in _CACHE:
        return _CACHE["all"]
    out = []
    if os.path.isdir(OUT_DIR):
        for fn in sorted(os.listdir(OUT_DIR)):
            if fn.endswith(".json.gz"):
                with gzip.open(os.path.join(OUT_DIR, fn), "rt") as fh:
                    out.append(json.load(fh))
    out.sort(key=lambda d: d["meta"].get("built") or "", reverse=True)
    _CACHE["all"] = out
    return out


def for_well(api8: str) -> tuple[dict, dict] | None:
    """(the extract, the bore's entry) of the newest extract that holds the bore, or None."""
    for ex in load_all():
        w = ex["wells"].get(api8)
        if w is not None:
            return ex, w
    return None


def digest(obj: dict) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True)
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--miles", type=float, default=3.0)
    a = ap.parse_args(argv)
    obj = build(a.name, a.lat, a.lon, a.miles)
    path = write(obj, a.name)
    print(f"  wrote {os.path.relpath(path, ROOT)} ({os.path.getsize(path):,} bytes)")
    print("  " + json.dumps(obj["meta"]["counts"]))
    print("  reconciled with the store: " + json.dumps(obj["meta"]["reconciled_with_store"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
