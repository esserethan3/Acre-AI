#!/usr/bin/env python3
"""
lgs_volumes — the delivered volumes series by series: which numbers are there, which are missing from
the run, which come twice, and the years each covers, kept apart by how that is known.
    python3 platform/etl/lgs_volumes.py --county Martin
Writes data/records/<county>/manifest/volumes.json:
    delivered      volume numbers found in the series' file names (a folder of page images counts once)
    missing        numbers absent from the run between the lowest and highest delivered
    copies         volumes delivered more than once (a PDF and a TIFF, say), with the files
    years_inferred the first and last filing year of the index entries that point into the volume (the
                   return logs and the index books): an inference from the index, not read off the volume
    years_read     the first and last date the instruments read from the volume state: evidence, for the
                   volumes read so far
    index_entries  how many index entries point into it
A volume number the index cites that was not delivered is listed under cited_not_delivered.
"""
from __future__ import annotations
import argparse, collections, gzip, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lgs_reconcile as R  # noqa: E402


def _num(v: str) -> int | None:
    m = re.match(r"\d+", v or "")
    return int(m.group(0)) if m else None


def run(county: str) -> dict:
    man = R.manifest(county)
    vols: dict = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in man.values():
        code, vol, tpos = R.vol_of(r["path"])
        if code and vol:
            key = os.path.dirname(r["path"]) if tpos else r["path"]
            if key not in vols[code][vol]:
                vols[code][vol].append(key)
    rows = R.index_rows(county)
    inferred: dict = collections.defaultdict(lambda: collections.defaultdict(list))
    cited: dict = collections.defaultdict(collections.Counter); unreadable: collections.Counter = collections.Counter()
    for r in rows.values():
        vol, _ = R._ref(r)
        if not vol:
            continue
        cands = R.candidates(r)
        if not re.fullmatch(r"\d{1,4}[A-Z]?", vol):
            unreadable[cands[0]] += 1; continue                          # a volume the ledger reading left unclear ("?", "M&ML 10")
        m = re.search(r"(\d{4})$", str(r.get("file_date_raw") or "")) or re.match(r"(\d{4})-", str(r.get("file_date_raw") or ""))
        code = next((c for c in cands if vol in vols.get(c, {})), cands[0])   # the series that holds a volume of that number
        cited[code][vol] += 1
        if m and 1850 <= int(m.group(1)) <= 2030:
            inferred[code][vol].append(int(m.group(1)))
    read: dict = collections.defaultdict(dict)
    for root, _, files in os.walk(os.path.join(R.base_dir(county), "docs")):
        for f in files:
            if not f.endswith(".jsonl.gz"):
                continue
            sid = f.split(".")[0]; rec = man.get(sid)
            code, vol, _ = R.vol_of(rec["path"]) if rec else (None, None, None)
            years = []
            with gzip.open(os.path.join(root, f), "rt") as fh:
                for line in fh:
                    d = json.loads(line)
                    if not code:
                        e = (d.get("index") or [{}])[0]; code, vol = e.get("series"), e.get("volume")
                    years += [int(x["value_iso"][:4]) for x in d.get("fields") or [] if x["key"] == "date" and x.get("value_iso") and 1850 <= int(x["value_iso"][:4]) <= 2030]
            if code and vol and years:
                years.sort()
                read[code][vol] = [years[len(years) // 20], years[-1 - len(years) // 20]]     # the bulk of the dates, not a stray citation of an old one
    out: dict = {}
    for code in sorted(set(vols) | set(cited)):
        nums = sorted({n for n in (_num(v) for v in vols.get(code, {})) if n is not None})
        missing = [n for n in range(nums[0], nums[-1] + 1) if n not in nums] if nums else []
        per = {}
        for v in sorted(set(vols.get(code, {})) | set(inferred.get(code, {})), key=lambda v: (_num(v) or 0, v)):
            ys = sorted(inferred[code].get(v, []))
            per[v] = {"delivered": vols.get(code, {}).get(v, []), "index_entries": cited[code].get(v, 0),
                      "years_inferred": [ys[len(ys) // 50], ys[-1 - len(ys) // 50]] if ys else None, "years_read": read.get(code, {}).get(v)}
        out[code] = {"delivered": len(vols.get(code, {})), "range": [nums[0], nums[-1]] if nums else None, "missing": missing,
                     "copies": {v: f for v, f in vols.get(code, {}).items() if len(f) > 1},
                     "index_entries_volume_unclear": unreadable.get(code, 0),
                     "cited_not_delivered": sorted([v for v in cited.get(code, {}) if v not in vols.get(code, {}) and cited[code][v] >= 3], key=lambda v: (_num(v) or 0, v)),
                     "volumes": per}
    res = {"built": time.strftime("%Y-%m-%d %H:%M"), "series": out,
           "note": "years_inferred: from the filing dates of the index entries pointing into the volume (the middle 96%); years_read: from the dates "
                   "the instruments read from it state (the middle 90%), for volumes read so far. cited_not_delivered lists volume numbers cited by "
                   "three or more index entries."}
    json.dump(res, open(os.path.join(R.base_dir(county), "manifest", "volumes.json"), "w"), indent=1)
    return res


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--county", required=True)
    r = run(ap.parse_args().county)
    for code, s in r["series"].items():
        print(f"{code}: {s['delivered']} volumes {s['range']}, missing {s['missing'][:20]}{'…' if len(s['missing']) > 20 else ''}, "
              f"copies {len(s['copies'])}, cited not delivered {s['cited_not_delivered'][:12]}")


if __name__ == "__main__":
    main()
