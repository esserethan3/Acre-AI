#!/usr/bin/env python3
"""Texas NPDES/TPDES individual wastewater permits with their design flows,
from EPA ECHO's ICIS-NPDES bulk download → data/water/npdes_permits.json.

What. EPA's ECHO publishes the ICIS-NPDES tables as one zip
(npdes_downloads.zip, refreshed weekly). ICIS_PERMITS carries, per permit
version, the permit's type (NPD individual, GPC general-permit coverage…),
its status code, whether the facility is a POTW, the total design flow and
the actual average flow recorded on the permit (million gallons per day,
MGD), issue, effective and expiration dates, and the receiving water body.
This builder keeps the current version (ECHO's VERSION_NMBR 0; the newest
historical version where no 0 exists) of every Texas individual permit
(type NPD) and of any other permit that records a design flow, keyed by
the NPDES id (TX + seven digits) that TCEQ's outfall layer carries as its
NPDES number. Stormwater general-permit coverages (144,000 rows with no
flow) are left out.

What it is not. A design flow is the flow the facility was designed and
permitted for: not spare capacity, not a will-serve, not a current
measurement; the actual average flow is the figure recorded on the permit
when it was written, not this year's discharge monitoring report. Status
codes are EPA's ICIS codes and stay as codes beside their documented
meaning. The outfalls line says so.

Source (read 2026-09-16):
  https://echo.epa.gov/files/echodownloads/npdes_downloads.zip  (ICIS_PERMITS.csv; the Texas rows are kept in data/water/raw/echo/ICIS_PERMITS_TX.csv)

Usage:
  python3 platform/bulk/build_npdes_permits.py           (reads the Texas extract on hand)
  python3 platform/bulk/build_npdes_permits.py --fetch   (first cuts a new extract: ICIS_PERMITS.csv is streamed out of the
                                                          358 MB zip by HTTP range requests, platform/etl/zipremote.py, and
                                                          only its Texas rows are kept, each as served; the zip is never
                                                          downloaded. The scheduled refresh runs this, round 5, step 41)
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import io
import json
import os
import sys

VERSION = "npdes-permits-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "npdes_permits.json")
RAW_PATH = os.path.join(ROOT, "data", "water", "raw", "echo", "ICIS_PERMITS_TX.csv")
SOURCE = "https://echo.epa.gov/files/echodownloads/npdes_downloads.zip"
MEMBER = r"^ICIS_PERMITS\.csv$"
# EPA ICIS-NPDES permit status codes (ECHO data dictionary); a code not listed stays a code
STATUS_WORDS = {"EFF": "effective", "ADC": "administratively continued", "EXP": "expired", "TRM": "terminated", "PND": "pending", "RET": "retired", "NON": "not needed"}
TYPE_WORDS = {"NPD": "individual NPDES permit", "GPC": "general permit coverage", "UFT": "unpermitted facility", "IIU": "industrial user", "NGP": "general permit"}


def _f(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def _d(v):
    """MM/DD/YYYY → ISO, else None."""
    try:
        return _dt.datetime.strptime(v.strip(), "%m/%d/%Y").date().isoformat() if v and v.strip() else None
    except ValueError:
        return None


def _rank(v: int) -> tuple:
    """Version 0 (the current permit) outranks every historical version; among those, the newest wins."""
    return (v == 0, v)


def read(path: str = RAW_PATH) -> dict:
    latest: dict[str, tuple[int, dict]] = {}
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            k = r.get("EXTERNAL_PERMIT_NMBR") or ""
            if not k.startswith("TX"):
                continue
            if r.get("PERMIT_TYPE_CODE") != "NPD" and not r.get("TOTAL_DESIGN_FLOW_NMBR"):
                continue
            try:
                v = int(r.get("VERSION_NMBR") or 0)
            except ValueError:
                v = 0
            # ECHO's DMR summary page (read 2026-09-16): VERSION_NMBR 0 is the current permit; 1 is the oldest
            # version and higher numbers are later ones. Keep version 0 where the file has it, else the newest.
            if k not in latest or _rank(v) > _rank(latest[k][0]):
                latest[k] = (v, r)
    out = {}
    for k, (v, r) in latest.items():
        st, ty = r.get("PERMIT_STATUS_CODE") or "", r.get("PERMIT_TYPE_CODE") or ""
        out[k] = {"name": (r.get("PERMIT_NAME") or "").strip(), "type": ty, "type_name": TYPE_WORDS.get(ty, ty), "status": st, "status_name": STATUS_WORDS.get(st, st),
                  "potw": (r.get("FACILITY_TYPE_INDICATOR") or "") == "POTW", "major": (r.get("MAJOR_MINOR_STATUS_FLAG") or "") == "M",
                  "design_flow_mgd": _f(r.get("TOTAL_DESIGN_FLOW_NMBR")), "actual_avg_flow_mgd": _f(r.get("ACTUAL_AVERAGE_FLOW_NMBR")),
                  "issued": _d(r.get("ISSUE_DATE")), "effective": _d(r.get("EFFECTIVE_DATE")), "expires": _d(r.get("EXPIRATION_DATE")),
                  "receiving_water": (r.get("STATE_WATER_BODY_NAME") or "").strip() or None, "version": v}
    return out


def fetch(url: str = SOURCE, dest: str = RAW_PATH, stream=None) -> dict:
    """Cut the Texas extract: ICIS_PERMITS.csv streamed out of ECHO's zip, its header and every row whose
    EXTERNAL_PERMIT_NMBR starts TX written as served. A row whose quoted field runs over a line is kept whole. A member
    that ends mid-row, or holds no Texas row, leaves the extract on hand as it was."""
    if stream is None:
        sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
        import zipremote
        stream = zipremote.stream
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    buf = rec = b""
    col = member = None
    rows = kept = 0
    with open(dest + ".part", "wb") as out:
        for piece in stream(url, MEMBER):
            if isinstance(piece, tuple):
                member = piece[1]
                break
            buf += piece
            *lines, buf = buf.split(b"\n")
            for ln in lines:
                rec += ln + b"\n"
                if rec.count(b'"') % 2:          # inside a quoted field: the row goes on
                    continue
                r, rec = rec, b""
                if not r.strip():
                    continue
                if col is None:
                    r = r[3:] if r.startswith(b"\xef\xbb\xbf") else r
                    hdr = [h.strip() for h in next(csv.reader(io.StringIO(r.decode("latin-1"))))]
                    if "EXTERNAL_PERMIT_NMBR" not in hdr:
                        raise SystemExit("ICIS_PERMITS.csv has no EXTERNAL_PERMIT_NMBR column; the extract on hand is kept")
                    col = hdr.index("EXTERNAL_PERMIT_NMBR")
                    out.write(r)
                    continue
                rows += 1
                f = next(csv.reader(io.StringIO(r.decode("latin-1"))))
                if len(f) > col and f[col].startswith("TX"):
                    out.write(r)
                    kept += 1
    if (buf + rec).strip() or not kept:
        os.remove(dest + ".part")
        raise SystemExit("ICIS_PERMITS.csv " + ("ended mid-row" if (buf + rec).strip() else "held no Texas row")
                         + "; the extract on hand is kept")
    os.replace(dest + ".part", dest)
    return {"rows": rows, "texas_rows": kept, "compressed_bytes": (member or {}).get("csize")}


def build(out_path: str = OUT_PATH, raw_path: str = RAW_PATH) -> dict:
    permits = read(raw_path)
    today = _dt.date.today().isoformat()
    meta = {"version": VERSION, "retrieved": today, "source_url": SOURCE, "extract": os.path.basename(raw_path), "permits": len(permits),
            "with_design_flow": sum(1 for p in permits.values() if p["design_flow_mgd"] is not None), "potw": sum(1 for p in permits.values() if p["potw"]),
            "status_counts": {k: sum(1 for p in permits.values() if p["status"] == k) for k in sorted({p["status"] for p in permits.values()})},
            "status_words": STATUS_WORDS, "units": "million gallons per day (MGD)",
            "note": ("the current ICIS-NPDES version (VERSION_NMBR 0, else the newest historical) of every Texas individual permit and of any permit recording a design flow, keyed by NPDES id; "
                     "a design flow is what the facility was permitted for — not spare capacity, not a will-serve, not a measurement; the actual "
                     "average flow is the figure recorded on the permit when written, not a current discharge report")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "permits": permits}, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", default=RAW_PATH)
    ap.add_argument("--fetch", action="store_true", help="cut a new Texas extract from ECHO's zip first")
    a = ap.parse_args(argv)
    if a.fetch:
        f = fetch(dest=a.raw)
        print(f"ICIS_PERMITS.csv: {f['texas_rows']:,} Texas rows of {f['rows']:,} → {a.raw}")
    m = build(raw_path=a.raw)
    print(f"{m['permits']} Texas NPDES permits ({m['with_design_flow']} with a design flow, {m['potw']} POTW; status {m['status_counts']}) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
