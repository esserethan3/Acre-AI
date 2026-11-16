#!/usr/bin/env python3
"""The Railroad Commission's drilling permits of the last ten years, each at its surface location, from the Drilling
Permit Master → data/water/drilling_permits.json.gz.

    python3 platform/bulk/build_drilling_permits.py [--fetch] [--file PATH] [--downloaded YYYY-MM-DD]

SOURCE. RRC's "Drilling Permit Master" data set (Data Sets Available for Download, ASCII, "Monthly Available By the 7th
working day"), the drilling permit tape laid out in the Drilling Permit Master Tapes manual (OGA049, revised 2004-03-25,
sha256 dd78f01b…): one 510-byte record a filing, all of them DAPERMIT, the permit master segment (record 02), "A
DA-PERMIT-SEGMENT RECORD OCCURS FOR EACH W-1 APPLICATION APPROVED BY THE RRC". A permit's original filing carries
sequence 99 and each amendment the one before it less one (98, 97, ...), all under the permit's number. The positions
read, as the manual gives them and the file of 2026-11-07 bears out on every record:

    3-9      DA-PERMIT-NUMBER            10-11    DA-PERMIT-SEQUENCE-NUMBER     12-14    DA-PERMIT-COUNTY-CODE
    55-59    DA-PERMIT-TOTAL-DEPTH       66-67    DA-TYPE-APPLICATION ("01" drill, "07" re-enter, "09" field transfer,
                                                  "14" recompletion, "15" reclass, "05" other, since 1995)
    130-137  DA-PERMIT-ISSUED-DATE       154-161  DA-PERMIT-SPUD-DATE ("the date drilling was started")
    179-186  DA-PERMIT-EXPIRED-DATE      482      DA-DIRECTIONAL-WELL-FLAG      483      DA-SIDETRACK-WELL-FLAG
    494      DA-HORIZONTAL-WELL-FLAG     503-510  API-NUMBER (county code and unique number)

The manual for the files with latitudes and longitudes (OGA049M) prints the same segment two positions later; the data
has them where OGA049 does.

THE DOWNLOAD. --fetch downloads daf804.txt.gz through the public link the Data Sets page gives for the Drilling Permit
Master, by the same client and under the same rule as the Full Wellbore (build_protection_depths.fetch): the link's page
lists the file with its date and the file streams from the page's own form; its stated length must arrive and the gzip
stream must read to its end, or nothing replaces the last download; a 403 or 407 is never retried. A file placed by hand
under data/water/raw/rrc_permits/ (git-ignored) is read as is. A file that does not read as the manual says — a record
that is not a 510-byte DAPERMIT, or an API number or date field that is not digits — is refused with its counts.

WHAT IS KEPT, per permit issued, or with a well spudded under it, in the ten years to the file's own date: the API number;
the permit number; the original filing's issued date and type of application; the latest spud date any filing carries;
the latest filing's expiry date, total depth and its horizontal, directional and sidetrack flags; and the surface location, where the rig and the frac crew work and the water is delivered.
A horizontal or directional well's comes from layer 9 of the RRC GIS viewer ("Horiz/Dir Surface Locations", every
feature, held to the layer's own count), which maps permitted wells as well as drilled ones: its bottom spot lies a
median 1.8 mi from the pad (100 horizontal permits of 2026), so a horizontal or directional permit layer 9 does not place
is counted and not kept. Any other well sits at the surface hole the casing store holds, else at its permitted location
in layer 1 ("Well Locations", the features symbolled "Permitted Location", read whole and held to their count), else at
its bottom spot in data/water/rrc_wellbores.json.gz, which for a vertical well lies under the surface hole. A date that is
no calendar date, falls before 1900 or after the file's date (an expiry date more than five years after it) is not
read as a date and is counted. The cancellation
fields (DA-PERMIT-CANCELLED-DATE, DA-CANCELLED-FLAG) carry nothing after 2005 in the file of 2026-11-07, so no permit in
the window reads as cancelled and they are not read.

UNPLACED (drilling-permits-2). A permit of the window that no position is found for, a horizontal or directional one
layer 9 does not map or any other with no surface hole, permitted location or bottom spot, is kept apart in the
meta's `unplaced`: the store's own columns but the position. No distance can be measured to it, but a count by API
number or kind misses none: the frac-water-ahead row's play medians count the jobs on every well a horizontal
permit of the ten years names, the wells the map does not place among them.

NOT READ. The lease name, the well number, the operator's number, address and ZIP code, the survey, block and abstract,
the location's distances, the free-form explanation and the cancellation reason are stepped over: no person's or
company's name or address is read or kept.

WHAT IT IS NOT. A permit is the Commission's leave to drill, re-enter or recomplete a well: not a well drilled, not a
frac job, and not water used or bought. A spud date is when the operator reported drilling began, not completion, and a
permit can expire undrilled.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import gzip
import json
import os
import sys
import time
import urllib.parse
from collections import Counter
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_protection_depths as bpd                                      # noqa: E402  (the GoAnywhere client, layer 9)
import build_surface_casing as bsc                                         # noqa: E402  (the RRC GIS viewer's client)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "drilling_permits.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_permits")
VERSION = "drilling-permits-2"
SCALE = 10 ** 8          # degrees × 10^8, as the casing, wellbore and protection depth stores (round 9, step 80)
REC = 510
MASTER_ID = b"02"
MANUAL = {"name": "Drilling Permit Master Tapes (OGA049)", "revised": "2004-03-25",
          "url": "https://www.rrc.texas.gov/media/ezxjqdmn/oga049.pdf",
          "sha256": "dd78f01b9ddfcbc22711a98a63f6d7b6be23d7cb73020cf88b96228c303a0841"}
SOURCE_PAGE = bpd.SOURCE_PAGE
# The Drilling Permit Master link on SOURCE_PAGE, and the file on it.
LINK = "https://mft.rrc.texas.gov/link/e99fbe81-40cd-4a79-b992-9fc71d0f06d4"
FILE = "daf804.txt.gz"
LAYER1 = bsc.LAYER.rsplit("/", 1)[0] + "/1"          # "Well Locations"; layer 9 is bsc.LAYER
WINDOW_YEARS = 10
EARLIEST = "1900-01-01"
EXPIRY_AHEAD_YEARS = 5   # a permit runs two years from its issue (all but 2 of the 15,724 expiries after the file of
                         # 2026-11-07 fall two years to the day after the issue), so an expiry may lie ahead of the file's date
UNREADABLE_LIMIT = 0.01
# 1-based inclusive positions (OGA049), and nothing else in the record is read.
POS = {"permit": (3, 9), "seq": (10, 11), "county": (12, 14), "td": (55, 59), "type": (66, 67), "issued": (130, 137),
       "spud": (154, 161), "expired": (179, 186), "directional": (482, 482), "sidetrack": (483, 483), "horizontal": (494, 494), "api": (503, 510)}
DATES = ("issued", "spud", "expired")
TYPES = {"01": "drill", "05": "other", "07": "re-enter", "09": "field transfer", "14": "recompletion", "15": "reclass",
         "02": "deepen below casing", "03": "deepen within casing", "04": "plug back", "06": "amended (before 1995)",
         "08": "sidetrack", "10": "drill (before June 6, 1977)", "11": "drill (directional or sidetrack)",
         "12": "drill (horizontal)", "13": "sidetrack (horizontal)"}
HORIZONTAL, DIRECTIONAL, SIDETRACK = 1, 2, 4
PLACED = {2: "surface hole (layer 9 of the RRC GIS viewer, or the casing store's)", 1: "permitted location (layer 1)",
          0: "bottom spot (rrc_wellbores.json.gz), a vertical well's"}


def _field(rec: bytes, name: str) -> str:
    a, b = POS[name]
    return rec[a - 1:b].decode("ascii", "replace")


def _date(s: str, latest: str, counts: Counter, name: str) -> str | None:
    """CCYYMMDD as YYYY-MM-DD; None for a blank or zero field, and for one that is no calendar date or falls before 1900
    or after `latest`, the latest date the field can hold (each counted)."""
    if not s.strip("0 "):
        return None
    try:
        d = _dt.date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        counts[f"{name}_date_not_a_date"] += 1
        return None
    if not EARLIEST <= d <= latest:
        counts[f"{name}_date_out_of_range"] += 1
        return None
    return d


def filings(path: str, latest: str, counts: Counter):
    """Each filing's kept fields, as a dict, from the file; refuses a file that does not read as the manual says."""
    ahead = f"{int(latest[:4]) + EXPIRY_AHEAD_YEARS:04d}{latest[4:] if latest[5:] != '02-29' else '-02-28'}"
    with bpd._open(path) as fh:
        for line in fh:
            rec = line.rstrip(b"\r\n")
            counts["records"] += 1
            if rec[:2] != MASTER_ID or len(rec) != REC:
                counts["not_a_510_byte_permit_master"] += 1
                continue
            f: dict[str, Any] = {k: _field(rec, k) for k in POS}
            if not (f["api"].isdigit() and f["permit"].isdigit() and f["seq"].isdigit()):
                counts["api_or_permit_not_digits"] += 1
                continue
            for k in DATES:
                f[k] = _date(f[k], latest if k != "expired" else ahead, counts, k)
            f["td"] = int(f["td"]) if f["td"].isdigit() else 0
            yield f
    bad = counts["not_a_510_byte_permit_master"] + counts["api_or_permit_not_digits"]
    if not counts["records"] or bad > UNREADABLE_LIMIT * counts["records"]:
        raise SystemExit(f"{path}: {bad:,} of {counts['records']:,} records do not read as OGA049 lays out the permit master "
                         "(510 bytes, record id 02, the API number at 503-510 and the permit number at 3-9 in digits); "
                         "nothing is written")


def read(path: str, latest: str, since: str) -> tuple[dict, Counter]:
    """({permit number: the permit's kept fields}, counts) for the permits issued, or with a well spudded, on or
    after `since`."""
    counts: Counter = Counter()
    by: dict[str, list] = {}
    for f in filings(path, latest, counts):
        by.setdefault(f["permit"], []).append(f)
    counts["permit_numbers"] = len(by)
    out = {}
    for p, fs in by.items():
        fs.sort(key=lambda f: f["seq"], reverse=True)                   # 99, the original filing, first
        if len({f["api"] for f in fs}) > 1:
            counts["permits_whose_filings_name_two_apis"] += 1
        orig, last = fs[0], fs[-1]
        if orig["seq"] != "99":
            counts["permits_with_no_filing_99"] += 1
        if sum(f["seq"] == orig["seq"] for f in fs) > 1:
            counts["permits_with_two_filings_of_one_sequence"] += 1
            orig = min((f for f in fs if f["seq"] == orig["seq"]), key=lambda f: f["issued"] or "9")
        issued = orig["issued"] or min((f["issued"] for f in fs if f["issued"]), default=None)
        spud = max((f["spud"] for f in fs if f["spud"]), default=None)
        if not ((issued and issued >= since) or (spud and spud >= since)):
            continue
        hd = ((HORIZONTAL if last["horizontal"] == "Y" else 0) | (DIRECTIONAL if last["directional"] == "Y" else 0)
              | (SIDETRACK if last["sidetrack"] == "Y" else 0))
        if any(f["horizontal"] == "Y" for f in fs) and not hd & HORIZONTAL:
            counts["horizontal_on_an_earlier_filing_only"] += 1
        out[p] = {"api": orig["api"], "permit": int(p), "issued": issued, "type": orig["type"], "spud": spud,
                  "expired": last["expired"], "td": last["td"], "hd": hd, "filings": len(fs)}
    counts["permits_in_the_window"] = len(out)
    return out, counts


def layer1_permitted() -> tuple[dict, dict]:
    """({api8: (lat, lon)}, what was read): every well layer 1 of the RRC GIS viewer symbols "Permitted Location"
    (SYMNUM 2), read whole and held to the layer's own count of them."""
    from netrule import counted                                         # noqa: E402
    layer = LAYER1
    count = int(bsc._get(f"{layer}/query?where=SYMNUM%3D2&returnCountOnly=true&f=json", timeout=120).get("count") or 0)
    pts: dict = {}
    off = read_n = 0
    while True:
        q = urllib.parse.urlencode({"where": "SYMNUM=2", "outFields": "API,GIS_LAT83,GIS_LONG83", "returnGeometry": "false",
                                    "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 1000, "f": "json"})
        feats = bsc._get(f"{layer}/query?{q}", timeout=180).get("features") or []
        read_n += len(feats)
        for ft in feats:
            a = ft.get("attributes") or {}
            api, la, lo = bsc._api(a.get("API")), bsc._num(a.get("GIS_LAT83")), bsc._num(a.get("GIS_LONG83"))
            if api and la and lo and 25.5 <= la <= 36.8 and -106.9 <= lo <= -93.3:
                pts.setdefault(f"{api:08d}", (la, lo))
        if len(feats) < 1000:
            break
        off += 1000
        time.sleep(0.3)
    counted(read_n, count, f"{layer} (Well Locations, SYMNUM 2: Permitted Location)")
    return pts, {"url": layer, "where": "SYMNUM=2 (Permitted Location)", "features": count, "wells": len(pts),
                 "read": _dt.date.today().isoformat()}


def place(permits: dict, surface: dict, permitted: dict, bottom: dict) -> tuple[list, Counter]:
    """[(permit, lat, lon, placed)] and counts: a horizontal or directional permit at its surface hole or not at all; any
    other at its surface hole, else its permitted location, else its bottom spot."""
    out, c = [], Counter()
    for p in sorted(permits, key=int):
        v = permits[p]
        api = v["api"]
        if api in surface:
            (la, lo), how = surface[api], 2
        elif v["hd"] & (HORIZONTAL | DIRECTIONAL):
            c["unplaced_horizontal_or_directional_with_no_surface_hole"] += 1
            continue
        elif api in permitted:
            (la, lo), how = permitted[api], 1
        elif api in bottom:
            (la, lo), how = bottom[api], 0
        else:
            c["unplaced_no_position"] += 1
            continue
        c[f"placed_at_{['bottom_spot', 'permitted_location', 'surface_hole'][how]}"] += 1
        out.append((p, la, lo, how))
    return out, c


UNPLACED_RULE = ("the permits of the window with no position, kept so a count by API number or kind misses none: a "
                 "horizontal or directional permit layer 9 does not map, and any other with no surface hole, permitted "
                 "location or bottom spot; the store's own columns, without lat, lon and placed")


def unplaced(permits: dict, placed: list) -> dict:
    """The permits place() found no position for, in the store's own columns but the position, by permit number."""
    held = {p[0] for p in placed}
    cols: dict = {k: [] for k in ("api", "permit", "issued", "type", "spud", "expired", "hd", "td")}
    for p in sorted((p for p in permits if p not in held), key=int):
        v = permits[p]
        cols["api"].append(int(v["api"]))
        cols["permit"].append(v["permit"])
        for k in ("issued", "spud", "expired"):
            cols[k].append(int(v[k].replace("-", "")) if v[k] else 0)
        cols["type"].append(v["type"])
        cols["hd"].append(v["hd"])
        cols["td"].append(v["td"])
    return {"rule": UNPLACED_RULE, **cols}


def build(path: str, downloaded: str | None = None, layers: tuple | None = None) -> dict:
    """The store from the file; layers is ((layer 9 points, what was read), (layer 1 permitted points, what was read)),
    read here when not given."""
    side = bpd._sidecar(path)
    got = (downloaded or (side.get("downloaded") or "")[:10]
           or _dt.datetime.fromtimestamp(os.path.getmtime(path), _dt.timezone.utc).date().isoformat())
    listed = str(side.get("listed_modified") or "")[:10]
    asof = listed if listed and listed <= got else got                  # the file's own date, else the download's
    since = f"{int(asof[:4]) - WINDOW_YEARS:04d}{asof[4:] if asof[5:] != '02-29' else '-02-28'}"
    permits, counts = read(path, got, since)
    (holes, l9), (permitted, l1) = layers if layers is not None else (bpd.layer9(), layer1_permitted())
    surface, bottom = bpd.positions(holes)
    placed, pc = place(permits, surface, permitted, bottom)
    counts.update(pc)
    cols: dict = {k: [] for k in ("api", "permit", "lat", "lon", "placed", "issued", "type", "spud", "expired", "hd",
                                  "td")}
    for p, la, lo, how in placed:
        v = permits[p]
        cols["api"].append(int(v["api"]))
        cols["permit"].append(v["permit"])
        cols["lat"].append(round(la * SCALE))
        cols["lon"].append(round(lo * SCALE))
        cols["placed"].append(how)
        for k in ("issued", "spud", "expired"):
            cols[k].append(int(v[k].replace("-", "")) if v[k] else 0)
        cols["type"].append(v["type"])
        cols["hd"].append(v["hd"])
        cols["td"].append(v["td"])
    counts["placed"] = len(cols["api"])
    iss = sorted(d for d in cols["issued"] if d)
    meta = {
        "version": VERSION,
        "source": "Railroad Commission of Texas: the Drilling Permit Master (daf804), its permit master segment, permit by "
                  "permit",
        "source_page": SOURCE_PAGE, "manual": MANUAL,
        "file": {"name": os.path.basename(path), "bytes": os.path.getsize(path), "sha256": bpd._sha(path),
                 **({k: side[k] for k in ("link", "listed_modified", "downloaded") if side.get(k)})},
        "retrieved": got, "built": _dt.date.today().isoformat(),
        **({"published": listed} if listed and listed <= got else {}),
        "as_of": asof,
        "window": {"from": since, "to": asof, "rule": f"a permit issued, or with a well spudded under it, in the "
                   f"{WINDOW_YEARS} years to the file's own date"},
        "issued_dates": [_iso(iss[0]), _iso(iss[-1])] if iss else None,
        "counts": dict(counts),
        "surface_holes": l9, "permitted_locations": l1,
        "dates_read": {"from": EARLIEST, "to": got, "expiry_to": f"{int(got[:4]) + EXPIRY_AHEAD_YEARS:04d}{got[4:]}"},
        "position_scale": SCALE,
        "types": TYPES, "hd_bits": {"horizontal": HORIZONTAL, "directional": DIRECTIONAL, "sidetrack": SIDETRACK},
        "placed_codes": PLACED,
        "layout": ("columns, one row per permit: api (8-digit), permit (RRC's permit number), lat and lon (NAD83 degrees × "
                   "position_scale), placed (2 surface hole, 1 permitted location, 0 a vertical well's bottom spot), "
                   "issued (the original filing's, YYYYMMDD), type (its type of application), spud (the latest spud "
                   "date any filing carries, 0 for none), expired (the latest filing's), hd (bits: 1 horizontal, 2 directional, 4 sidetrack, as the latest filing has "
                   "them), td (the latest filing's total depth, ft)"),
        "not_read": ("the lease name, the well number, the operator's number, address and ZIP code, the survey, block and "
                     "abstract, the location's distances, the free-form explanation, and the cancellation fields, which "
                     "carry nothing after 2005"),
        "is_not": ("the Commission's leave to drill, re-enter or recomplete a well: not a well drilled, not a frac job, not "
                   "water used or bought; a spud date is drilling begun as reported, not completion"),
        "unplaced": unplaced(permits, placed),
    }
    return {"meta": meta, **cols}


def _iso(d: int) -> str:
    s = f"{d:08d}"
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def fetch(dest: str = RAW, opener=None) -> str:
    """This month's file through LINK, by the Full Wellbore's client (build_protection_depths.fetch)."""
    return bpd.fetch(dest, opener=opener, name=FILE, link=LINK, what="RRC Drilling Permit Master")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true", help=f"download this month's {FILE} through RRC's public link first")
    ap.add_argument("--file", help="the Drilling Permit Master download (default: the newest file under data/water/raw/rrc_permits/)")
    ap.add_argument("--downloaded", help="the date it was downloaded, YYYY-MM-DD (default: its note, else its modification date)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    if a.fetch:
        a.file = fetch()
    path = a.file or max((f for f in glob.glob(os.path.join(RAW, "*")) if not f.endswith((".json", ".part"))),
                         key=os.path.getmtime, default=None)
    if not path or not os.path.exists(path):
        print(f"no Drilling Permit Master file under {os.path.relpath(RAW, ROOT)}/: download it from {SOURCE_PAGE} "
              "(Drilling Permit Master, ASCII) and place it there")
        return 1
    doc = build(path, a.downloaded)
    tmp = a.out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, a.out)
    c, m = doc["meta"]["counts"], doc["meta"]
    print(f"{c.get('records', 0):,} filings, {c.get('permit_numbers', 0):,} permits; {c['permits_in_the_window']:,} in the "
          f"window from {m['window']['from']}, {c['placed']:,} placed → {os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
