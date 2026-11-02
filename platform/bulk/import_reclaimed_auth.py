#!/usr/bin/env python3
"""
import_reclaimed_auth — the import path for TCEQ's answer to the Chapter 210
records request, built BEFORE the answer exists so that it drops straight in.

    python3 platform/bulk/import_reclaimed_auth.py --file response.csv --received 2026-10-14 --request-ref PIR-xxxxx
    python3 platform/bulk/import_reclaimed_auth.py --file response.xlsx --sheet Authorizations ...

platform/docs/reclaimed-water-request.md asks TCEQ for the list of granted
30 TAC Chapter 210 reclaimed-water authorisations: who is authorised, where, and
at what type or level. Nothing has been sent. This reads whatever comes back --
a CSV or a workbook, with whatever column names the agency uses -- into
data/water/reclaimed_auth.json, which reclaimedauth.py reads at render time.

COLUMNS ARE MATCHED BY MEANING, NOT POSITION, and the mapping is written into
the store's meta so a reader can see which agency column became which field.
An agency export names its columns however it names them; the importer accepts
the obvious spellings and refuses, with a list of what it saw, when it cannot
find any identifier column at all.

JOINED ON AN IDENTIFIER, NEVER A NAME.
  * A TPDES / WQ permit number or an NPDES id is normalised the way the rest of
    the estate normalises it (npdes.npdes_id) and looked up in the outfalls store
    for a point. That point is what lets the site line say "3.2 mi away".
  * A PWS id reaches a location through the service-area layer at render time.
  * A row with a provider name and neither identifier is KEPT and COUNTED as
    unlinked, and reaches no parcel. Two utilities can share a trading name.

WHAT AN AUTHORISATION IS NOT. Permission to reuse, not a volume (no Chapter 210
form states one), not a contract, not availability to any property. The store's
meta says so and the clause says so on every rendering.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
OUT = os.path.join(ROOT, "data", "water", "reclaimed_auth.json")
OUTFALLS = os.path.join(ROOT, "data", "water", "outfalls.json")

# Agency column spellings → field. Matched on a folded key (lowercase, letters
# and digits only) so "WQ Permit No." and "wq_permit_no" are the same column.
FIELDS = {
    "auth_no": ("authorizationno", "authorisationno", "authno", "authorizationnumber", "authorization", "tceqauthorization", "approvalno"),
    "permit": ("wqpermit", "wqpermitno", "tpdes", "tpdespermit", "tpdespermitno", "permit", "permitno", "permitnumber", "wq"),
    "npdes": ("npdes", "npdesid", "npdesno", "npdespermit"),
    "pwsid": ("pwsid", "pws", "pwsno", "publicwatersystemid", "waterystemid", "watersystemid", "systemid"),
    "provider": ("provider", "permittee", "entity", "entityname", "applicant", "utility", "name", "providername", "regulatedentity"),
    "type": ("type", "reclaimedwatertype", "watertype", "typeiorii", "reusetype"),
    "level": ("level", "industriallevel", "leveliorii"),
    "uses": ("approveduses", "uses", "use", "authorizeduses", "authoriseduses", "usecategory"),
    "county": ("county", "countyname"),
    "date": ("date", "approved", "approvaldate", "effectivedate", "dateapproved", "issued", "issuedate", "authorizationdate"),
    "status": ("status", "authorizationstatus", "permitstatus"),
    "form": ("form", "formno", "tceqform"),
}


def _fold(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _map_columns(header: list) -> dict:
    """{field: source column} for every field the header can supply."""
    folded = {_fold(h): h for h in header if h}
    out = {}
    for field, names in FIELDS.items():
        for n in names:
            if n in folded and folded[n] not in out.values():
                out[field] = folded[n]
                break
    return out


def _date(v) -> str | None:
    s = str(v or "").strip()
    if not s:
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()[:10]
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y%m%d", "%d-%b-%Y", "%b %d, %Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def read_rows(path: str, sheet: str | None = None) -> tuple[list, list]:
    """(header, rows-as-dicts) from a CSV or a workbook. A workbook needs
    openpyxl; the error names it rather than failing inside a library."""
    if path.lower().endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl                                              # type: ignore
        except ImportError:
            raise SystemExit("a workbook response needs openpyxl (pip install openpyxl), or export the sheet to CSV")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
        it = ws.iter_rows(values_only=True)
        header = [str(h).strip() if h is not None else "" for h in next(it)]
        rows = [dict(zip(header, r)) for r in it if any(c not in (None, "") for c in r)]
        return header, rows
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        header = [h.strip() for h in (rd.fieldnames or [])]
        rows = [{(k or "").strip(): v for k, v in r.items()} for r in rd]
    return header, rows


def outfall_points(path: str = OUTFALLS) -> dict:
    """{npdes id: (lat, lon, permit)} from the outfalls store — the first
    outfall under each permit, which is where the site line will point."""
    if not os.path.exists(path):
        return {}
    from npdes import npdes_id
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    pts = {}
    for o in d.get("outfalls") or []:
        k = npdes_id(o.get("npdes") or o.get("permit"))
        if k and k not in pts and o.get("lat") is not None and o.get("lon") is not None:
            pts[k] = (float(o["lat"]), float(o["lon"]), o.get("permit"))
    return pts


def build(header: list, rows: list, points: dict, received: str, request_ref: str | None,
          source_file: str, sha: str) -> dict:
    from npdes import npdes_id
    cols = _map_columns(header)
    if not any(f in cols for f in ("permit", "npdes", "pwsid", "auth_no")):
        raise SystemExit("no identifier column found (permit / NPDES / PWS id / authorisation no.); the response's "
                         f"columns were: {header}")
    auths, unlinked, by = [], 0, {"npdes": 0, "pwsid": 0, "both": 0}
    for r in rows:
        g = lambda f: (str(r.get(cols[f]) or "").strip() if f in cols else "")   # noqa: E731
        rec = {"auth_no": g("auth_no") or None, "provider": g("provider") or None,
               "type": g("type") or None, "level": g("level") or None, "uses": g("uses") or None,
               "county": g("county") or None, "date": _date(r.get(cols["date"])) if "date" in cols else None,
               "status": g("status") or None, "form": g("form") or None,
               "permit": g("permit") or None, "npdes": None, "pwsid": None, "lat": None, "lon": None}
        nid = npdes_id(g("npdes") or g("permit"))
        if nid:
            rec["npdes"] = nid
            p = points.get(nid)
            if p:
                rec["lat"], rec["lon"] = round(p[0], 5), round(p[1], 5)
                # The outfalls store's TPDES label is the estate's name for this
                # outfall; the response's own value, when it differs (a bare
                # NPDES number in a "permit" column), is kept beside it, not lost.
                if p[2] and p[2] != rec["permit"]:
                    if rec["permit"]:
                        rec["permit_as_received"] = rec["permit"]
                    rec["permit"] = p[2]
        pid = re.sub(r"[^0-9A-Za-z]", "", g("pwsid")).upper()
        if pid:
            rec["pwsid"] = pid[2:] if pid.startswith("TX") and len(pid) == 9 else pid
        located = rec["lat"] is not None
        if located and rec["pwsid"]:
            by["both"] += 1
        elif located:
            by["npdes"] += 1
        elif rec["pwsid"]:
            by["pwsid"] += 1
        else:
            unlinked += 1
        rec["reaches_a_parcel_by"] = ("outfall point and PWS area" if located and rec["pwsid"] else
                                     "outfall point" if located else "PWS service area" if rec["pwsid"] else "nothing — no identifier")
        auths.append(rec)
    meta = {
        "version": "reclaimed-auth-1",
        "what_this_is": "TCEQ's list of granted 30 TAC Chapter 210 reclaimed-water authorisations, as answered to the "
                        "records request in platform/docs/reclaimed-water-request.md",
        "source_file": os.path.basename(source_file), "sha256": sha,
        "received": received, "retrieved": received, "request_ref": request_ref,
        "columns_as_received": header, "column_mapping": cols,
        "rows": len(rows), "linked_by": by, "unlinked_name_only": unlinked,
        "join": "an authorisation reaches a location through the provider's TPDES/NPDES permit (a point in "
                "data/water/outfalls.json) or its PWS id (a polygon in the service-area layer); a row with a name "
                "and neither identifier is kept, counted, and matched to nothing",
        "is_not": "permission to reuse, not a volume (no Chapter 210 form states one), not a contract, and not "
                  "availability to any property",
    }
    return {"meta": meta, "authorisations": auths}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True, help="the agency's CSV or workbook")
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--received", required=True, help="the date the response arrived, YYYY-MM-DD")
    ap.add_argument("--request-ref", default=None, help="the agency's reference for the request")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    received = _date(a.received)
    if not received:
        raise SystemExit("--received must be a date, YYYY-MM-DD")
    with open(a.file, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    header, rows = read_rows(a.file, a.sheet)
    d = build(header, rows, outfall_points(), received, a.request_ref, a.file, sha)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    m = d["meta"]
    print(f"{m['rows']:,} authorisations read from {m['source_file']} (received {m['received']})")
    print(f"  mapped columns: {m['column_mapping']}")
    print(f"  reach a parcel by: {m['linked_by']}; name-only and unlinked: {m['unlinked_name_only']}")
    print(f"  wrote {a.out}")


if __name__ == "__main__":
    main()
