#!/usr/bin/env python3
"""
deeds_coverage — what the deed-records work actually holds, counted against
the parcel inventory, county by county:
    python3 platform/etl/deeds_coverage.py            # writes platform/docs/deeds-coverage.md
Seven counts, each with its denominator stated, none inferred:
    counties researched            entries in data/deeds/clerks.yaml not `unresearched`
    counties with records ingested counties whose CAD-reported references were written (cad_local/<County>.deeds.json)
    parcels with CAD deed refs     parcels in the county file the district printed a reference for
    parcels linked to index rows   parcels with at least one clerk index row matched by instrument number
    documents retrieved            clerk index rows held (index-only; images: none)
    documents read                 document images read by OCR with page evidence (none yet)
    parcels with multiple supported transfers   parcels whose matched rows support two or more conveyances
The denominator for every parcel count is the county file's record count,
and the statewide line sums the counties that have a county file at all.
"""
from __future__ import annotations
import glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                   # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
DEST = os.path.join(ROOT, "platform", "docs", "deeds-coverage.md")
LEDGER = os.path.join(CAD, ".deeds.json")


def counts(cad_dir: str = CAD) -> dict:
    import yaml
    reg = {}
    try:
        with open(os.path.join(ROOT, "data", "deeds", "clerks.yaml"), encoding="utf-8") as fh:
            reg = (yaml.safe_load(fh) or {}).get("counties", {})
    except OSError:
        pass
    led = {}
    try:
        with open(LEDGER, encoding="utf-8") as fh:
            led = json.load(fh)
    except (OSError, ValueError):
        pass
    rows = []
    for p in sorted(glob.glob(os.path.join(cad_dir, "*.deeds.json"))):
        county = os.path.basename(p)[:-len(".deeds.json")]
        d, _ = cadio.read(p)
        m = d.pop("_meta", {})
        inv = m.get("parcel_inventory") or 0
        with_refs = sum(1 for k, r in d.items() if not k.startswith("~") and r.get("refs"))
        refs = sum(len(r.get("refs") or []) for k, r in d.items() if not k.startswith("~"))
        h = {}
        hp = os.path.join(cad_dir, f"{county}.ownership.json")
        if os.path.exists(hp):
            hd, _ = cadio.read(hp); h = hd.get("_meta", {})
        inst = {}
        ip = os.path.join(cad_dir, f"{county}.instruments.json")
        if os.path.exists(ip):
            idata, _ = cadio.read(ip); inst = idata.get("_meta", {})
        rows.append({"county": county, "format": m.get("format"), "parcel_inventory": inv, "parcels_with_refs": with_refs, "refs": refs,
                     "id_kinds": m.get("id_kinds") or {}, "date_kinds": m.get("date_kinds") or {}, "years": m.get("years") or {},
                     "parcels_linked": h.get("parcels_linked", 0), "linked_rows": h.get("linked_rows", 0),
                     "parcels_with_transfer": h.get("parcels_with_transfer", 0), "parcels_multi": h.get("parcels_with_multiple_transfers", 0),
                     "documents_retrieved": inst.get("found", 0), "documents_looked_up": inst.get("records", 0), "documents_read": 0,
                     "retrieved": (m.get("retrieved") or "")[:10], "source": m.get("source")})
    try:
        with open(os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson"), encoding="utf-8") as fh:
            texas = {f["properties"]["name"] for f in json.load(fh)["features"]}
    except (OSError, ValueError):
        texas = set()
    county_files = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(cad_dir, "*.json"))
                          if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")
                          and (not texas or os.path.basename(p)[:-5] in texas))
    idx_meta = {}
    try:
        with open(os.path.join(cad_dir, "index", ".meta.json"), encoding="utf-8") as fh:
            idx_meta = json.load(fh)
    except (OSError, ValueError):
        pass
    total_parcels = sum((v.get("records") or v.get("rows") or 0) for v in (idx_meta.get("counties") or {}).values()) if idx_meta else 0
    n_index_counties = len(idx_meta.get("counties") or {}) if idx_meta else 0
    n_counties_files = len(county_files)
    researched = sum(1 for e in reg.values() if e.get("access") not in (None, "unresearched"))
    blocked = {}
    for e in reg.values():
        blocked[e.get("access", "unresearched")] = blocked.get(e.get("access", "unresearched"), 0) + 1
    return {"generated": time.strftime("%Y-%m-%d"), "counties_in_registry": len(reg), "counties_researched": researched, "access_classes": blocked,
            "counties_ingested": len(rows), "counties_not_ingested": {c: e.get("why") or e.get("status") for c, e in led.items() if e.get("status") != "ok"},
            "parcels_in_local_index": total_parcels, "counties_in_local_index": n_index_counties, "counties_with_a_county_file": n_counties_files, "rows": rows,
            "totals": {"parcel_inventory_of_ingested": sum(r["parcel_inventory"] for r in rows), "parcels_with_refs": sum(r["parcels_with_refs"] for r in rows),
                       "refs": sum(r["refs"] for r in rows), "parcels_linked": sum(r["parcels_linked"] for r in rows),
                       "linked_rows": sum(r["linked_rows"] for r in rows), "parcels_with_transfer": sum(r["parcels_with_transfer"] for r in rows),
                       "parcels_multi": sum(r["parcels_multi"] for r in rows), "documents_retrieved": sum(r["documents_retrieved"] for r in rows),
                       "documents_looked_up": sum(r["documents_looked_up"] for r in rows), "documents_read": 0}}


def render(c: dict) -> str:
    t = c["totals"]
    inv = c["parcels_in_local_index"]; nidx = c["counties_in_local_index"]
    def pct(a, b):
        return f"{a / b:.1%}" if b else "—"
    L = ["# Deed records — coverage, counted", "",
         f"Generated {c['generated']} by `platform/etl/deeds_coverage.py`. Every count names its denominator. A CAD-reported reference is what the appraisal district printed beside the account; a linked row is the county clerk's own index entry matched by the county-scoped instrument number; a supported transfer is a conveyance-class instrument on a linked row. No document image has been read, and nothing here is a title opinion.", "",
         "| Count | Value | Denominator |", "|---|---:|---|",
         f"| Counties researched (clerk registry) | {c['counties_researched']} | {c['counties_in_registry']} counties in `data/deeds/clerks.yaml` |",
         f"| Counties with CAD deed references ingested | {c['counties_ingested']} | {c['counties_with_a_county_file']} counties with a parcel file on this box (254 in Texas) |",
         f"| Parcels with CAD deed references | {t['parcels_with_refs']:,} | {t['parcel_inventory_of_ingested']:,} parcels in the ingested counties' files ({pct(t['parcels_with_refs'], t['parcel_inventory_of_ingested'])}); {inv:,} parcels in this box's index, {nidx} counties ({pct(t['parcels_with_refs'], inv)}) |",
         f"| Parcels linked to at least one clerk index row | {t['parcels_linked']:,} | {t['parcels_with_refs']:,} parcels with references ({pct(t['parcels_linked'], t['parcels_with_refs'])}); {inv:,} in this box's index ({pct(t['parcels_linked'], inv)}) |",
         f"| Documents retrieved (clerk index rows, index only) | {t['documents_retrieved']:,} | {t['documents_looked_up']:,} instruments looked up; {t['refs']:,} CAD references held |",
         f"| Documents read (image OCR with page evidence) | {t['documents_read']:,} | {t['documents_retrieved']:,} retrieved — no image has been retrieved or read |",
         f"| Parcels with two or more supported transfers | {t['parcels_multi']:,} | {t['parcels_linked']:,} linked parcels; {inv:,} in this box's index |",
         "", "Access classes across the registry: " + ", ".join(f"{k} {v}" for k, v in sorted(c["access_classes"].items(), key=lambda kv: -kv[1])) + ".", "",
         "## County by county", "",
         "| County | Format | Parcels in file | With CAD refs | Refs | Id kinds | Date kinds | Years | Linked parcels | Index rows | Transfers supported | Multi | Retrieved |",
         "|---|---|---:|---:|---:|---|---|---|---:|---:|---:|---:|---|"]
    for r in sorted(c["rows"], key=lambda r: -r["parcels_with_refs"]):
        ik = ", ".join(f"{k} {v:,}" for k, v in sorted(r["id_kinds"].items(), key=lambda kv: -kv[1]))
        dk = ", ".join(f"{k.replace('cad_', '')} {v:,}" for k, v in sorted(r["date_kinds"].items(), key=lambda kv: -kv[1]))
        y = r["years"]; ys = f"{y.get('first')}–{y.get('last')}" if y.get("first") else "—"
        L.append(f"| {r['county']} | {r['format']} | {r['parcel_inventory']:,} | {r['parcels_with_refs']:,} ({pct(r['parcels_with_refs'], r['parcel_inventory'])}) | {r['refs']:,} | {ik} | {dk} | {ys} | {r['parcels_linked']:,} | {r['linked_rows']:,} | {r['parcels_with_transfer']:,} | {r['parcels_multi']:,} | {r['retrieved']} |")
    if c["counties_not_ingested"]:
        L += ["", "## Counties tried and not written", "", "| County | Why |", "|---|---|"]
        for k, v in sorted(c["counties_not_ingested"].items()):
            L.append(f"| {k} | {v} |")
    return "\n".join(L) + "\n"


def main() -> None:
    c = counts()
    with open(DEST, "w", encoding="utf-8") as fh:
        fh.write(render(c))
    with open(os.path.join(ROOT, "data", "deeds", "coverage.json"), "w", encoding="utf-8") as fh:
        json.dump({k: v for k, v in c.items() if k != "rows"} | {"rows": [{k: v for k, v in r.items() if k != "source"} for r in c["rows"]]}, fh, indent=1, sort_keys=True)
    print(DEST, json.dumps(c["totals"]))


if __name__ == "__main__":
    main()
