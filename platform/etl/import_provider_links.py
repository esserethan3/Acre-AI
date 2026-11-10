#!/usr/bin/env python3
"""Import a records response that states which public water system a CCN
belongs to (or which planning entity, or which wastewater permit) into
data/water/provider_links.verified.json, row by row, with accepted,
unresolved and rejected accounting — then rebuild the relationship table.

    python3 platform/etl/import_provider_links.py response.csv \\
        --source "PUCT, Public Information Act response, reference 2026-XXXX, received 2026-10-15" \\
        [--kind ccn_water<->pws] [--dry-run]
    python3 platform/bulk/build_provider_links.py        # merges the verified rows

WHAT IT ACCEPTS. A CSV or tab-delimited file with a header. Column names
are matched loosely (case and punctuation ignored) to:

    ccn_no      the CCN number         (ccn, ccn_no, ccn number, certificate)
    pwsid       the TCEQ PWS id        (pws, pwsid, pws_id, pws id, public water system id)
    rwp_id      the plan entity id     (entityrwpid, rwp_id, wug id)   — for wug<->pws / wug<->ccn_water
    permit      a wastewater permit    (npdes, permit, tpdes)           — for wastewater_permit<->pws / <->ccn_water
    name        the utility's name as the record states it (optional; recorded, never joined on)
    effective   the date the relation took effect (optional; ISO or m/d/Y)
    ended       the date it ended (optional)
    document    the record the row comes from (optional; the --source stands in when blank)

Each row is judged on IDENTIFIERS ONLY:

    ACCEPTED    both identifiers are well-formed and both are known to this
                platform — the CCN in the PUC CCN layer or register, the PWS id
                in SDWIS's Texas inventory, the entity in the 2027 workbook, the
                permit in ICIS-NPDES. Written as a VERIFIED row naming the source.
    UNRESOLVED  both identifiers are well-formed and at least one is not held
                here (a CCN granted since the layer's vintage, a system SDWIS
                lists as inactive and this platform did not pull, a permit
                outside the Texas extract). Kept in the file under
                `unresolved` with the reason, so a later refresh of the layer
                can accept it; never written as a link.
    REJECTED    an identifier is missing or malformed, or the row names a
                utility and no identifier — a name is not a link. Counted with
                the reason; nothing is inferred from it.

An accepted row that CONTRADICTS a coincident candidate (the CCN's area is
coincident with a different system's area in the held layers) is still
accepted — the record wins — and the contradiction is written on the row
as `conflicts_with_candidate`, so the builder's table shows both and a
person can see the layer disagrees with the record.

A row is never accepted twice: the file is keyed by (kind, a, b), and a
second import of the same pair replaces the earlier row and says so.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
W = os.path.join(ROOT, "data", "water")
OUT = os.path.join(W, "provider_links.verified.json")
KINDS = {"ccn_water<->pws": ("ccn_no", "pwsid"), "wug<->pws": ("rwp_id", "pwsid"), "wug<->ccn_water": ("rwp_id", "ccn_no"),
         "wastewater_permit<->pws": ("permit", "pwsid"), "wastewater_permit<->ccn_water": ("permit", "ccn_no")}
TYPES = {"ccn_no": "ccn_water", "pwsid": "pws", "rwp_id": "wug", "permit": "wastewater_permit"}
ALIASES = {"ccn_no": ("ccn", "ccn_no", "ccn number", "ccnnumber", "certificate", "certificate number", "water ccn", "ccn_number"),
           "pwsid": ("pws", "pwsid", "pws_id", "pws id", "public water system id", "pws number", "system id", "pws_number"),
           "rwp_id": ("entityrwpid", "rwp_id", "rwp id", "wug id", "wug_id", "entity id", "entity_id", "whole wug entityrwpid"),
           "permit": ("npdes", "npdes id", "permit", "permit no", "permit number", "tpdes", "tpdes permit", "npdes_id"),
           "name": ("name", "utility", "utility name", "utility_name", "system name", "pws name", "entity name"),
           "effective": ("effective", "effective date", "effective_date", "start", "start date", "granted", "date"),
           "ended": ("ended", "end date", "end_date", "expired", "cancelled", "revoked", "terminated"),
           "document": ("document", "source", "source document", "record", "reference", "docket")}
PWS_RE = re.compile(r"^TX\d{7}$")
CCN_RE = re.compile(r"^[A-Z]?\d{4,5}$")
RWP_RE = re.compile(r"^\d{1,6}$")
NPDES_RE = re.compile(r"^TX[A-Z0-9]{7}$")


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def map_columns(header: list[str]) -> dict:
    """{field: column name} for the columns the header carries."""
    got = {}
    keyed = {_key(h): h for h in header}
    for field, names in ALIASES.items():
        for n in names:
            if _key(n) in keyed:
                got[field] = keyed[_key(n)]
                break
    return got


def norm_id(field: str, v) -> str | None:
    """The identifier in the form this platform keys on, or None if malformed."""
    s = str(v or "").strip().upper()
    if not s:
        return None
    if field == "pwsid":
        s = re.sub(r"[^A-Z0-9]", "", s)
        if re.fullmatch(r"\d{7}", s):
            s = "TX" + s
        return s if PWS_RE.match(s) else None
    if field == "ccn_no":
        s = re.sub(r"[^A-Z0-9]", "", s)
        return s if CCN_RE.match(s) else None
    if field == "rwp_id":
        s = re.sub(r"\.0$", "", s)
        return s if RWP_RE.match(s) else None
    if field == "permit":
        s = re.sub(r"[^A-Z0-9]", "", s)
        return s if NPDES_RE.match(s) else None
    return s


def _date(v) -> str | None:
    s = str(v or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y%m%d", "%d-%b-%Y", "%B %d, %Y"):
        try:
            return _dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _load(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def held_identifiers() -> dict:
    """The identifiers this platform holds, by field — what an accepted row
    must be found in. A CCN counts if it is in the CCN layer or the PUC
    register; a PWS id if SDWIS's Texas inventory lists it; an entity if the
    2027 workbook carries it; a permit if ICIS-NPDES's Texas extract does."""
    ccn = set()
    for layer in ("ccn_water", "ccn_sewer"):
        d = _load(os.path.join(ROOT, "data", "overlays", layer + ".geojson")) or {}
        ccn |= {str((f.get("properties") or {}).get("CCN_NO") or "").strip().upper() for f in d.get("features", [])}
    ccn |= set(((_load(os.path.join(W, "puc_water_utilities.json")) or {}).get("utilities") or {}).keys())
    ccn.discard("")
    pws = set(((_load(os.path.join(ROOT, "data", "pws", "systems.json")) or {}).get("systems") or {}).keys())
    rwp = set(((_load(os.path.join(W, "swp_2027.json")) or {}).get("wugs") or {}).keys())
    permits = set(((_load(os.path.join(W, "npdes_permits.json")) or {}).get("permits") or {}).keys())
    return {"ccn_no": ccn, "pwsid": pws, "rwp_id": rwp, "permit": permits}


def coincident_candidates() -> dict:
    """{(kind, a_id): b_id} for every COINCIDENT candidate in the built
    table, to name a contradiction on an accepted row."""
    d = _load(os.path.join(W, "provider_links.json")) or {}
    out = {}
    for r in d.get("links") or []:
        if r.get("status") == "CANDIDATE" and any(e.get("shape") == "COINCIDENT" for e in r.get("evidence") or []):
            out.setdefault((r["kind"], r["a"]["id"]), []).append(r["b"]["id"])
    return out


def read_rows(path: str) -> tuple[list[dict], list[str]]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|") if sample.strip() else csv.excel
        rd = csv.DictReader(fh, dialect=dialect)
        rows = [dict(r) for r in rd]
        return rows, list(rd.fieldnames or [])


def judge(rows: list[dict], cols: dict, kind: str, held: dict, coincident: dict, source: str, names: dict) -> dict:
    fa, fb = KINDS[kind]
    accepted, unresolved, rejected = [], [], []
    reasons = {}
    for i, r in enumerate(rows, 1):
        raw_a, raw_b = r.get(cols.get(fa, ""), ""), r.get(cols.get(fb, ""), "")
        a, b = norm_id(fa, raw_a), norm_id(fb, raw_b)
        name = str(r.get(cols.get("name", ""), "") or "").strip()
        if a is None or b is None:
            why = ("row names a utility and no identifier — a name is not a link" if name and not str(raw_a).strip() and not str(raw_b).strip()
                   else f"malformed or missing {fa if a is None else fb} ({raw_a if a is None else raw_b!r})")
            rejected.append({"row": i, "why": why, "as_read": {fa: str(raw_a), fb: str(raw_b), "name": name}})
            reasons[why.split(" (")[0]] = reasons.get(why.split(" (")[0], 0) + 1
            continue
        missing = [f for f, v in ((fa, a), (fb, b)) if v not in held.get(f, set())]
        row = {"id": f"{kind}:{a}:{b}", "kind": kind,
               "a": {"type": TYPES[fa], "id": a, "name": names.get((TYPES[fa], a)) or (name if fa in ("ccn_no", "rwp_id", "permit") else "")},
               "b": {"type": TYPES[fb], "id": b, "name": names.get((TYPES[fb], b)) or (name if fb == "pwsid" else "")},
               "status": "VERIFIED", "basis": "a records response states the relation on both identifiers",
               "evidence": [{"source": source, "document": str(r.get(cols.get("document", ""), "") or "").strip() or None,
                             "effective": _date(r.get(cols.get("effective", ""), "")), "ended": _date(r.get(cols.get("ended", ""), "")),
                             "name_as_stated": name or None, "imported": _dt.date.today().isoformat(), "row": i}],
               "what_would_verify": None}
        if missing:
            row["status"] = "UNRESOLVED"
            row["why"] = f"{' and '.join(missing)} not held here — kept until a refreshed layer or inventory carries it"
            unresolved.append(row)
            continue
        others = [x for x in coincident.get((kind, a), []) if x != b]
        if others:
            row["conflicts_with_candidate"] = {"coincident_candidates_in_the_held_layers": others,
                                               "reading": "the record names a different counterpart from the one the boundaries coincide with; the record is kept and the layer's candidate stays visible"}
        accepted.append(row)
    return {"accepted": accepted, "unresolved": unresolved, "rejected": rejected, "rejected_reasons": reasons}


def merge(existing: dict, judged: dict, source: str, kind: str, path_in: str) -> dict:
    rows = {r["id"]: r for r in existing.get("rows") or []}
    replaced = 0
    for r in judged["accepted"]:
        if r["id"] in rows:
            replaced += 1
        rows[r["id"]] = r
    unres = {r["id"]: r for r in existing.get("unresolved") or []}
    for r in judged["unresolved"]:
        unres[r["id"]] = r
    for rid in list(unres):                                   # an accepted row settles an earlier unresolved one
        if rid in rows:
            unres.pop(rid)
    hist = list((existing.get("meta") or {}).get("imports") or [])
    hist.append({"file": os.path.basename(path_in), "kind": kind, "source": source, "on": _dt.date.today().isoformat(),
                 "accepted": len(judged["accepted"]), "unresolved": len(judged["unresolved"]), "rejected": len(judged["rejected"]),
                 "replaced_earlier_rows": replaced, "rejected_reasons": judged["rejected_reasons"]})
    return {"meta": {"version": "provider-links-verified-1", "note": "rows a records response established, on identifiers only; merged into provider_links.json by build_provider_links.py",
                     "imports": hist},
            "rows": sorted(rows.values(), key=lambda r: r["id"]), "unresolved": sorted(unres.values(), key=lambda r: r["id"]),
            "rejected_last_import": judged["rejected"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("path")
    ap.add_argument("--source", required=True, help="who answered, the reference and the date received")
    ap.add_argument("--kind", default="ccn_water<->pws", choices=sorted(KINDS))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    rows, header = read_rows(a.path)
    cols = map_columns(header)
    fa, fb = KINDS[a.kind]
    if fa not in cols or fb not in cols:
        print(f"REFUSING: the file's header {header} carries no column for {fa if fa not in cols else fb}; "
              f"accepted names: {ALIASES[fa if fa not in cols else fb]}")
        return 2
    held = held_identifiers()
    names = {}
    systems = ((_load(os.path.join(ROOT, "data", "pws", "systems.json")) or {}).get("systems") or {})
    names.update({("pws", k): v.get("name") or "" for k, v in systems.items()})
    puc = ((_load(os.path.join(W, "puc_water_utilities.json")) or {}).get("utilities") or {})
    names.update({("ccn_water", k): v.get("utility_name") or "" for k, v in puc.items()})
    judged = judge(rows, cols, a.kind, held, coincident_candidates(), a.source, names)
    print(f"{os.path.basename(a.path)}: {len(rows)} rows as {a.kind} (columns {cols}) — accepted {len(judged['accepted'])}, "
          f"unresolved {len(judged['unresolved'])}, rejected {len(judged['rejected'])} {judged['rejected_reasons']}")
    conflicts = [r for r in judged["accepted"] if r.get("conflicts_with_candidate")]
    if conflicts:
        print(f"  {len(conflicts)} accepted row(s) contradict a coincident candidate in the held layers — kept, and the contradiction is on the row")
    if a.dry_run:
        return 0
    out = merge(_load(OUT) or {}, judged, a.source, a.kind, a.path)
    with open(OUT + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(OUT + ".tmp", OUT)
    print(f"wrote {OUT}: {len(out['rows'])} verified rows, {len(out['unresolved'])} unresolved. Now run: python3 platform/bulk/build_provider_links.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
