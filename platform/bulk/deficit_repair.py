#!/usr/bin/env python3
"""
deficit_repair — add the parcels the first converter dropped, without touching
what twenty-five passes have stamped since.

    python3 platform/bulk/deficit_repair.py --county Comanche
    python3 platform/bulk/deficit_repair.py --all [--max-mb 400] [--limit 50]
    python3 platform/bulk/deficit_repair.py --status

WHAT WAS WRONG. The converter that loaded 251 of the 253 counties kept the last
source row under each key and dropped the rest silently (stratmap_convert's
docstring tells the story); Comanche's own file yields 17,173 parcels today
against the 14,329 on disk, a 16.5% deficit, and no other county's is
measurable without its source. Re-converting is not the fix: statewide_pull's
docstring says why — a county file carries flood shares, slope, footprints,
wells, roll joins and scores that are not in StratMap and would be destroyed.

WHAT THIS DOES INSTEAD. Fetches the county's archive again from TxGIO, converts
it into a SCRATCH file with the converter that counts (its ledger lands beside
the scratch file, never in production's), and then ADDS to the enriched county
file every key the scratch conversion holds that the enriched file does not.
Nothing already on disk is altered: the converter keeps the bare apn on the
same ground last-write-wins kept, so an existing parcel's identity and every
stamp on it survive, and the recovered grounds arrive as `<apn>#k` records
(plus any key the old run lost outright). A recovered record carries
parcel.repair_note and NO pass fields — the index types an absent field as
unmeasured, so the product says "not measured" about it rather than borrowing a
neighbour's numbers — until the intake chain re-stamps the county
(`intake_chain.py --counties <C> --redo <passes>`).

HARRIS, TOO, SINCE 2026-12-28. The State files that county in two shapefiles,
and until then the first alone was read, 542,330 of 1,546,774 rows. Its west
half comes the same way: `--county Harris --redo`, then the intake chain.

Both files are streamed, not loaded: one record in memory at a time. The archive
and the scratch file are deleted after the merge unless --keep. A county whose
archive, scratch file and a copy of its enriched file would not fit in the free
disk is skipped and named. Donley is not in TxGIO's collection and cannot be
repaired from here.
"""
from __future__ import annotations
import argparse, json, os, shutil, sys, tempfile, time
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
import cadio                                                    # noqa: E402
import statewide_pull as SP                                     # noqa: E402
from stratmap_convert import convert                            # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
SCRATCH = os.path.join(SP.SRC, "repair")
LEDGER = os.path.join(CAD, "deficit_repair.json")
NOTE = ("added {day} by deficit_repair from {src}: a parcel the pre-ledger converter dropped "
        "(a second ground under a shared key, a key it lost or a shapefile it did not read); carries no pass fields "
        "until the county is re-stamped")


def ledger() -> dict:
    try:
        with open(LEDGER, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"_about": "deficit_repair: per county, what the source yields today, what was on disk, what was added", "counties": {}}


def record(county: str, entry: dict) -> None:
    led = ledger()
    led["counties"][county] = dict(entry, at=time.strftime("%Y-%m-%d %H:%M"))
    tmp = LEDGER + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(led, fh, indent=1, sort_keys=True)
    os.replace(tmp, LEDGER)


def free_bytes(path: str) -> int:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize


def merge(county: str, scratch_json: str, src_name: str, cad_dir: str = CAD) -> dict:
    """Stream the enriched file to a temp copy, appending every scratch key it
    lacks. Returns the counts. Refuses a clobber the way cadio.write does."""
    path = os.path.join(cad_dir, f"{county}.json")
    stamp = cadio.stamp_of(path)
    have, fresh = set(), set()
    on_disk = 0
    d = os.path.dirname(os.path.abspath(path))
    gz = cadio._keep_gz(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".repair-", suffix=".tmp")
    note = NOTE.format(day=date.today().isoformat(), src=src_name)
    added = 0
    try:
        fh, raw = cadio._writer(fd, gz)
        with fh:
            fh.write("{")
            first = True
            for apn, rec in cadio.iter_records(path):
                have.add(apn); on_disk += 1
                fh.write(("" if first else ",") + json.dumps(apn) + ":" + json.dumps(rec, separators=(",", ":")))
                first = False
            for apn, rec in cadio.iter_records(scratch_json):
                if not isinstance(rec, dict):                   # a mark of the whole file is no parcel
                    continue
                fresh.add(apn)
                if apn in have:
                    continue
                rec["parcel.repair_note"] = note
                fh.write(("" if first else ",") + json.dumps(apn) + ":" + json.dumps(rec, separators=(",", ":")))
                first = False
                added += 1
            fh.write("}")
            fh.flush()
            os.fsync((raw or fh).fileno())
        if raw is not None:
            raw.close()
        cadio._refuse_clobber(path, stamp)
        if added:
            os.replace(tmp, path)
        tmp = None if added else tmp
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return {"on_disk_before": on_disk, "source_yields": len(fresh), "added": added,
            "still_absent": 0, "on_disk_after": on_disk + added,
            "not_in_source": on_disk - sum(1 for a in have if a in fresh)}


def one(county: str, res: dict, *, keep: bool = False, cad_dir: str = CAD) -> dict:
    path = os.path.join(cad_dir, f"{county}.json")
    if not os.path.exists(path):
        return {"status": "no_county_file", "why": "nothing enriched to add to; statewide_pull loads a county from nothing"}
    os.makedirs(SCRATCH, exist_ok=True)
    zp = os.path.join(SP.SRC, f"{county}.zip")
    size = res.get("filesize") or 0
    need = size * 4 + os.path.getsize(path) + (200 << 20)          # archive + scratch json + a copy of the enriched file + slack
    if free_bytes(cad_dir) < need:
        return {"status": "skipped_disk", "why": f"needs about {need/1e9:.1f} GB free, {free_bytes(cad_dir)/1e9:.1f} GB is", "filesize": size}
    t0 = time.time()
    fetched = False
    if not (os.path.exists(zp) and os.path.getsize(zp) >= size):
        if not SP.fetch(res["resource"], zp, expect=size):
            return {"status": "download_failed", "why": res["resource"]}
        fetched = True
    scratch = os.path.join(SCRATCH, f"{county}.json")
    try:
        convert(county, zp, dest=scratch)
        counts = merge(county, scratch, os.path.basename(res["resource"]), cad_dir)
    except Exception as e:                                          # noqa: BLE001 — one county's bad archive must not stop the sweep
        return {"status": "failed", "why": f"{type(e).__name__}: {str(e)[:240]}"}
    finally:
        if not keep:
            for f in (scratch, zp if fetched else None):
                if f and os.path.exists(f):
                    os.remove(f)
    counts.update({"status": "ok", "source": os.path.basename(res["resource"]), "secs": round(time.time() - t0)})
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--max-mb", type=float, default=None, help="skip archives larger than this")
    ap.add_argument("--limit", type=int); ap.add_argument("--keep", action="store_true")
    ap.add_argument("--redo", action="store_true", help="repair counties the ledger already has")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--cad-dir", default=CAD)
    a = ap.parse_args()
    led = ledger()["counties"]
    if a.status:
        for c, e in sorted(led.items()):
            print(f"{c:<14} {e.get('status'):<16} " + (f"on disk {e['on_disk_before']:,} -> {e['on_disk_after']:,} (+{e['added']:,}; source yields {e['source_yields']:,})" if e.get("status") == "ok" else e.get("why", "")))
        tot = sum(e.get("added", 0) for e in led.values())
        print(f"{sum(1 for e in led.values() if e.get('status') == 'ok')} counties repaired, {tot:,} parcels added")
        return
    if not a.county and not a.all:
        ap.error("--county NAME, --all or --status")
    res = SP.catalogue()
    by = {SP.county_of(r): r for r in res if SP.county_of(r).lower() not in ("texas", "statewide")}
    if a.county:
        r = by.get(a.county)
        if not r:
            sys.exit(f"{a.county}: not in TxGIO's Land Parcels collection (Donley is the known case) — cannot be repaired from here")
        todo = [(a.county, r)]
    else:
        todo = sorted(((c, r) for c, r in by.items() if os.path.exists(os.path.join(a.cad_dir, f"{c}.json"))),
                      key=lambda cr: cr[1].get("filesize") or 0)
        if a.max_mb:
            todo = [(c, r) for c, r in todo if (r.get("filesize") or 0) <= a.max_mb * 1e6]
        if not a.redo:
            todo = [(c, r) for c, r in todo if led.get(c, {}).get("status") != "ok"]
    done = 0
    for c, r in todo:
        if a.limit and done >= a.limit:
            break
        out = one(c, r, keep=a.keep, cad_dir=a.cad_dir)
        record(c, out)
        if out["status"] == "ok":
            done += 1
            print(f"{c:<14} ok   on disk {out['on_disk_before']:,} -> {out['on_disk_after']:,}  (+{out['added']:,}; the source yields {out['source_yields']:,}; {out['not_in_source']:,} on disk not in today's source)  {out['secs']}s", flush=True)
        else:
            print(f"{c:<14} {out['status']}  {out.get('why', '')}", flush=True)


if __name__ == "__main__":
    main()
