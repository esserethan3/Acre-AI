"""The industry (SIC) codes EPA's ICIS-NPDES records for Texas discharge permits → data/water/npdes_sics.json.

    python3 platform/bulk/build_npdes_sics.py

WHY. The produced-water question for a discharge permit is first an industry question: EPA named four SIC codes when
it reviewed produced-water discharges from the oil and gas sector — 1311 crude petroleum and natural gas, 1381 drilling
oil and gas wells, 1382 oil and gas field exploration services, 1389 oil and gas field services not elsewhere
classified. The permit store (npdes_permits.json, build_npdes_permits.py) keeps ICIS_PERMITS and no SIC code, and the
outfall store (outfalls.json) carries TCEQ's numbers and no industry. ECHO's same zip carries the SIC table
(NPDES_SICS.csv, 3.7 MB of a 358 MB archive), read here by HTTP range requests without downloading the archive
(platform/etl/zipremote.py).

WHAT IS KEPT. Every Texas row (NPDES id starting TX): the permit's SIC codes with EPA's description and whether each
is the primary code. The permittee is not in this table and nothing else is read. A code is what the permit record
classes the facility as; it is not a finding that the facility discharges produced water, and an oil and gas code on a
permit says nothing about the volume or quality of anything it discharges.

Source: EPA ECHO, ICIS-NPDES downloads, https://echo.epa.gov/files/echodownloads/npdes_downloads.zip (public domain).
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
from collections import Counter
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "etl"))
import zipremote                                                            # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "npdes_sics.json")
SOURCE = "https://echo.epa.gov/files/echodownloads/npdes_downloads.zip"
MEMBER = r"^NPDES_SICS\.csv$"
OIL_GAS = {"1311": "crude petroleum and natural gas", "1381": "drilling oil and gas wells",
           "1382": "oil and gas field exploration services", "1389": "oil and gas field services, n.e.c."}


def rows(url: str = SOURCE):
    """(npdes id, sic, description, primary flag) for every Texas row, streamed."""
    buf, hdr = b"", None
    for piece in zipremote.stream(url, MEMBER):
        if isinstance(piece, tuple):
            break
        buf += piece
        *lines, buf = buf.split(b"\n")
        for ln in lines:
            s = ln.decode("latin-1").rstrip("\r")
            if not s.strip():
                continue
            f = next(csv.reader(io.StringIO(s)))
            if hdr is None:
                hdr = [h.strip().lstrip("﻿") for h in f]
                continue
            r = dict(zip(hdr, f))
            pid = (r.get("NPDES_ID") or "").strip()
            if pid.startswith("TX"):
                yield pid, (r.get("SIC_CODE") or "").strip(), (r.get("SIC_DESC") or "").strip(), (r.get("PRIMARY_INDICATOR_FLAG") or "").strip()
    if buf.strip():
        raise SystemExit("the SIC table ended mid-row; the old store is kept")


def wanted() -> set:
    """The permits a site line can reach: the ones the permit store keeps (individual permits and any with a design
    flow) and the ones TCEQ's outfall layer maps, whose NPDES number it prints without the TX prefix."""
    want: set = set()
    for name, key in (("npdes_permits.json", "permits"), ("outfalls.json", "outfalls")):
        p = os.path.join(ROOT, "data", "water", name)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh).get(key) or {}
        for k in (d if isinstance(d, dict) else [x.get("npdes") for x in d]):
            s = "".join(ch for ch in str(k or "") if ch.isalnum()).upper()
            if s:
                want.add(s if s.startswith("TX") else "TX" + s.zfill(7))
    return want


def build(out_path: str = OUT) -> dict:
    keep = wanted()
    permits: dict = {}
    every: Counter = Counter()
    og_any: set = set()
    for pid, sic, desc, flag in rows():
        if not sic:
            continue
        every[sic] += 1
        if sic in OIL_GAS:
            og_any.add(pid)
        if pid in keep or sic in OIL_GAS:
            permits.setdefault(pid, []).append([sic, desc, flag == "Y"])
    by_sic = Counter(s for v in permits.values() for s, _d, _p in v)
    og = {pid: [s for s, _d, _p in v if s in OIL_GAS] for pid, v in permits.items()}
    og = {k: v for k, v in og.items() if v}
    meta = {
        "version": "npdes-sics-1",
        "retrieved": date.today().isoformat(),
        "source_url": SOURCE,
        "extract": "NPDES_SICS.csv (Texas rows: NPDES id starting TX)",
        "permits": len(permits),
        "rows": sum(len(v) for v in permits.values()),
        "kept": ("the permits a site line can reach (npdes_permits.json and the NPDES numbers TCEQ's outfall layer maps) "
                 "and every Texas permit carrying an oil and gas code; the rest of the Texas table (stormwater and other "
                 "general-permit coverages) is counted, not kept"),
        "texas_rows_read": sum(every.values()),
        "oil_and_gas_codes": OIL_GAS,
        "oil_and_gas_permits": len(og),
        "oil_and_gas_permits_texas": len(og_any),
        "oil_and_gas_by_code": {s: by_sic.get(s, 0) for s in OIL_GAS},
        "layout": "permits: {npdes id: [[sic, EPA's description, primary code (true | false)], ...]}",
        "note": ("the SIC codes the ICIS-NPDES record classes each Texas permit under; the four oil and gas codes are the "
                 "ones EPA named for its review of produced-water discharges. A code is the record's classification of "
                 "the facility, not a finding that it discharges produced water, and says nothing of volume or quality"),
    }
    store = {"meta": meta, "permits": dict(sorted(permits.items()))}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(store, fh, separators=(",", ":"))
    os.replace(tmp, out_path)
    print(f"{len(permits):,} Texas permits with a SIC code ({meta['rows']:,} rows); {len(og):,} carry an oil and gas code "
          f"({', '.join(f'{s} {n:,}' for s, n in meta['oil_and_gas_by_code'].items())}) → "
          f"{os.path.relpath(out_path, ROOT)} ({os.path.getsize(out_path) / 1e6:.1f} MB)")
    return store


if __name__ == "__main__":
    build()
