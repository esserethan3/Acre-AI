#!/usr/bin/env python3
"""
build_grid_upgrades — the grid that is being built: ERCOT's Transmission
Project and Information Tracking (TPIT) report, every planned and future
project at 60 kV and above with a material effect on power flow, placed at
the substations it connects.

    python3 platform/bulk/build_grid_upgrades.py            # → data/ercot/grid_upgrades.geojson (+ .meta.json)
    python3 platform/bulk/build_grid_upgrades.py --refresh  # re-download the report

TPIT is public on ERCOT's planning page as one spreadsheet, updated by the
transmission service providers around March, June, September and December.
Each project names its terminals ("Terminal from", "Terminal to") by
substation name, not coordinates, so the layer geocodes them against the
HIFLD substations the grid pass cached per county (cad_local/.grid_*.json)
and EIA-860 plants (many terminals are plant switchyards: W A Parish, T H
Wharton). A terminal that matches nothing — Oncor's numeric station ids, a
substation not yet built — is counted in the meta file and left out; the
layer says what it could place, not what ERCOT plans.

Nothing here is capacity for a site. A planned 345 kV line a mile away is
a fact about where the TSP is investing and when; whether it adds a bay for
a new load is the TSP's answer.
"""
from __future__ import annotations
import argparse, collections, glob, json, os, re, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
URL = "https://www.ercot.com/files/docs/2022/03/02/ERCOT-July-Ad-Hoc-TPIT-No-Cost-071326-UPDATE.xlsx"   # ERCOT keeps the path and replaces the file
XLSX = os.path.join(ROOT, "data", "ercot", "tpit.xlsx")
OUT = os.path.join(ROOT, "data", "ercot", "grid_upgrades.geojson")
META = os.path.join(ROOT, "data", "ercot", "grid_upgrades.meta.json")
PLANTS = os.path.join(ROOT, "data", "eia", "plants_tx.geojson")
STOP = {"SUBSTATION", "SUB", "SWITCHING", "SWITCH", "STATION", "SW", "SS", "TAP", "KV", "THE", "NEW", "SUBS", "SWITCHYARD", "YARD", "POI"}


def norm(name) -> str:
    n = str(name or "").upper().replace("_X000D_", " ")
    n = re.sub(r"\(.*?\)", " ", n)
    n = re.sub(r"[^A-Z0-9 ]+", " ", n)
    return "".join(t for t in n.split() if t not in STOP)


def fetch(refresh: bool = False) -> str:
    if os.path.exists(XLSX) and not refresh:
        return XLSX
    os.makedirs(os.path.dirname(XLSX), exist_ok=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (Acre AI; public data pull)"})
    with urllib.request.urlopen(req, timeout=120) as r, open(XLSX + ".tmp", "wb") as fh:
        fh.write(r.read())
    os.replace(XLSX + ".tmp", XLSX)
    return XLSX


def substations() -> dict:
    """normalised name -> (lon, lat, name) from the grid pass's county caches and EIA plants."""
    seen, out = set(), {}
    for p in glob.glob(os.path.join(ROOT, "cad_local", ".grid_*.json")):
        try:
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        for s in d.get("subs", []):
            a, g = s.get("attributes") or {}, s.get("geometry") or {}
            oid = a.get("OBJECTID")
            if oid in seen or g.get("x") is None:
                continue
            seen.add(oid)
            k = norm(a.get("NAME"))
            if k and not k.startswith("TAP") and not k.isdigit():
                out.setdefault(k, (g["x"], g["y"], a.get("NAME")))
    if os.path.exists(PLANTS):
        with open(PLANTS, encoding="utf-8") as fh:
            for f in json.load(fh).get("features", []):
                k = norm((f.get("properties") or {}).get("NAME"))
                c = (f.get("geometry") or {}).get("coordinates")
                if k and c and k not in out:
                    out[k] = (c[0], c[1], (f.get("properties") or {}).get("NAME"))
    return out


def place(term: str, subs: dict, prefix: dict) -> tuple | None:
    k = norm(term)
    if not k or k.isdigit():
        return None
    if k in subs:
        return subs[k]
    cands = prefix.get(k[:6]) or []
    exact = [c for c in cands if c.startswith(k) or k.startswith(c)]
    if len(exact) == 1:
        return subs[exact[0]]
    return None


def build(refresh: bool = False) -> dict:
    import openpyxl
    path = fetch(refresh)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheets = [n for n in wb.sheetnames if n.startswith(("FutureTPIT", "PlannedTPIT"))]
    m = re.search(r"(\d{2})(\d{2})(\d{2})", sheets[0]) if sheets else None
    asof = f"20{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else time.strftime("%Y-%m-%d")
    subs = substations()
    prefix: dict = collections.defaultdict(list)
    for k in subs:
        prefix[k[:6]].append(k)
    feats, unmatched, n_proj, n_placed = [], collections.Counter(), 0, 0
    for sheet in sheets:
        ws = wb[sheet]
        rows = ws.iter_rows(min_row=2, values_only=True)
        hdr = [str(h or "") for h in next(rows)]

        def col(start: str) -> int:
            j = next((j for j, h in enumerate(hdr) if h.startswith(start)), None)
            if j is None:
                raise RuntimeError(f"{sheet}: no column headed {start!r}; nothing is written")
            return j
        c_id, c_title, c_desc, c_from, c_to = col("ERCOT Project"), col("Project Title"), col("Project Description"), col('Terminal "from'), col('Terminal "to')
        c_status, c_owner, c_date, c_kv, c_new, c_rebuilt = col("Transmission Status"), col("Transmission Owner (text"), col("Projected In-Service"), col("Service Level"), col("Trans Circuit Miles New"), col("Trans Circuit Miles Rebuilt")
        for r in rows:
            if not r or r[c_id] is None:
                continue
            n_proj += 1
            kv = r[c_kv]
            try:
                # A cell that is no number raises, and the voltage is left unknown.
                kv = float(kv)  # pyright: ignore[reportArgumentType]
            except (TypeError, ValueError):
                kv = None
            date = r[c_date]
            year = int(str(date)[:4]) if date and str(date)[:4].isdigit() else None
            status = str(r[c_status] or "Planned").strip()
            placed = False
            for ci in (c_from, c_to):
                raw = r[ci]
                if not raw:
                    continue
                for part in re.split(r"[,;/]|\bAND\b", str(raw).upper()):
                    hit = place(part, subs, prefix)
                    if hit is None:
                        if norm(part) and not norm(part).isdigit():
                            unmatched[norm(part)] += 1
                        continue
                    placed = True
                    feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(hit[0], 6), round(hit[1], 6)]},
                                  "properties": {"project": str(r[c_id]), "title": str(r[c_title] or "")[:120], "description": str(r[c_desc] or "")[:240],
                                                 "terminal": hit[2], "status": status, "owner": str(r[c_owner] or ""), "kv": kv, "year": year,
                                                 "miles_new": r[c_new], "miles_rebuilt": r[c_rebuilt], "sheet": "future" if sheet.startswith("Future") else "planned"}})
            n_placed += placed
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh)
    meta = {"source": URL, "asof": asof, "built": time.strftime("%Y-%m-%d"), "projects": n_proj, "projects_placed": n_placed, "terminals_placed": len(feats),
            "substations_known": len(subs), "unmatched_terminals": len(unmatched), "unmatched_top": unmatched.most_common(40),
            "note": "ERCOT TPIT: planned and future transmission projects 60 kV and above, placed at HIFLD substations and EIA-860 plants by terminal name; a terminal that matches nothing is counted here and left out"}
    with open(META, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    return meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    m = build(a.refresh)
    print(f"TPIT {m['asof']}: {m['projects']:,} projects, {m['projects_placed']:,} placed at {m['terminals_placed']:,} terminals; {m['unmatched_terminals']:,} terminal names unmatched → {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
