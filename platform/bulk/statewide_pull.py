#!/usr/bin/env python3
"""
statewide_pull — every Texas county's parcels from TxGIO StratMap.

    python3 platform/bulk/statewide_pull.py --all
    python3 platform/bulk/statewide_pull.py --all --skip-larger-than 800
    python3 platform/bulk/statewide_pull.py --county Donley

254 counties, ~9.4 GB of source ZIPs. Downloads one county, converts it, DELETES
the ZIP, moves on — peak disk is the JSON plus one ZIP, not the whole state.

NEVER OVERWRITES AN ENRICHED COUNTY. The fourteen counties already loaded carry
work that is not in StratMap and cannot be recovered by re-converting: corrected
Travis acreage, parcel boundaries, flood shares, slope, road distance, frontage,
jurisdiction, wells. Re-running the converter over them would silently destroy
all of it. Existing files are skipped unless --force names them explicitly.

A NOTE ON WHAT THIS BUYS. Coverage, not depth. county_rules.yaml carries
verified subdivision ordinances for 14 counties; the other 240 score on
statutory floors only and are flagged provisional. That distinction is the
product's whole argument — the same 40-acre tract yields 4 lots or 40 depending
on a county rule no vendor sells — so breadth is a reason to show the depth, not
a substitute for it.
"""

from __future__ import annotations
import argparse, os, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))

from txgio_pull import _get_json, API, _ctx, UA                   # noqa: E402
from stratmap_convert import convert                              # noqa: E402

SRC = os.path.join(ROOT, "cad_local", "src")


def catalogue() -> list[dict]:
    """Every per-county parcel file in the newest Land Parcels collection."""
    cols = [c for c in _get_json(f"{API}/collections/?search=parcel")["results"]
            if "land parcel" in (c.get("name", "").lower())]
    col = max(cols, key=lambda c: c.get("acquisition_date", ""))
    print(f"collection: {col['name']} ({col.get('acquisition_date')})")
    out, url = [], f"{API}/resources/?collection_id={col['collection_id']}"
    while url:
        d = _get_json(url)
        out += [r for r in d["results"] if "_lp.zip" in r["resource"]]
        url = d.get("next")
    return out


def county_of(res: dict) -> str:
    """StratMap names the file by FIPS; the human county name rides in
    area_type_name. Falls back to the FIPS so a record is never dropped for
    want of a label."""
    n = (res.get("area_type_name") or "").strip()
    return n.replace(" County", "").strip() or res["resource"].split("_")[-2]


def fetch(url: str, dest: str, tries: int = 3, expect: int | None = None) -> bool:
    """Download, and VERIFY it is a zip before claiming success.

    The first statewide run wrote whatever came back and let the converter
    discover the problem: five counties died on "BadZipFile: File is not a zip
    file", which is a failed or redirected download saved as if it were data —
    and the zip was then deleted in the finally block, destroying the evidence.
    A four-byte magic-number check turns that into a retryable download error.
    """
    for attempt in range(tries):
        try:
            # RESUME A TRUNCATED FILE rather than starting over. TxGIO cuts
            # Harris's 354 MB 2023 file at 345 MB three times in a row; a
            # Range request for the tail is what finishes it. A server that
            # answers 200 instead of 206 is starting over anyway, so the file
            # is rewritten from the top in that case.
            have = os.path.getsize(dest) if attempt and expect and os.path.exists(dest) else 0
            headers = {"User-Agent": UA}
            if 0 < have < (expect or 0):
                headers["Range"] = f"bytes={have}-"
                print(f"    resuming from {have:,} bytes")
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, context=_ctx(), timeout=900) as r:
                mode = "ab" if (have and r.status == 206) else "wb"
                with open(dest, mode) as fh:
                    while chunk := r.read(1 << 20):
                        fh.write(chunk)
            got = os.path.getsize(dest)
            with open(dest, "rb") as fh:
                magic_ok = fh.read(4)[:2] == b"PK"
            # Size as well as magic. A TRUNCATED zip still begins with PK, so
            # the magic check alone passed eleven half-downloaded metro
            # counties straight into the converter, which then reported
            # "BadZipFile: File is not a zip file" — a download problem wearing
            # a parsing problem's clothes.
            if magic_ok and (expect is None or got >= expect):
                return True
            why = ("not a zip" if not magic_ok
                   else f"truncated: {got:,} of {expect:,} bytes")
            print(f"    {why} (attempt {attempt + 1})")
        except Exception as e:
            print(f"    download failed (attempt {attempt + 1}): {type(e).__name__} {e}")
        time.sleep(2 * (attempt + 1))
    return False


def fetch_text(url: str, dest: str, tries: int = 3, header_has: str = ",") -> bool:
    """Download a CSV or text export, and VERIFY it is one before claiming success.

    `fetch` insists on a zip: that is right for TxGIO and the district
    archives, and wrong for a Socrata portal (Williamson's data.wcad.org),
    whose exports are plain CSV — the sweep's first refresh of Williamson
    failed three times with "not a zip" on a file that was fine. The check
    here is the CSV's own: the first line carries the delimiter (or the
    header text the caller names) and is not an HTML challenge page.
    """
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, context=_ctx(), timeout=900) as r:
                with open(dest, "wb") as fh:
                    while chunk := r.read(1 << 20):
                        fh.write(chunk)
            with open(dest, "rb") as fh:
                head = fh.read(4096).decode("utf-8", "replace")
            first = head.split("\n", 1)[0].lstrip("\ufeff")
            if head.lstrip()[:1] != "<" and header_has in first and os.path.getsize(dest) > 1000:
                return True
            print(f"    not a text export (attempt {attempt + 1}): {first[:80]!r}")
        except Exception as e:
            print(f"    download failed (attempt {attempt + 1}): {type(e).__name__} {e}")
        time.sleep(2 * (attempt + 1))
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    # A gap found by counties.py is one county, not the state. Without this the
    # only way to fetch it was --all, which walks the whole catalogue to skip
    # 253 files it already has — so the recorded fix for Donley ("re-run
    # statewide_pull for Donley") was not a command anyone could type.
    ap.add_argument("--county", help="pull one county by name, e.g. Donley")
    ap.add_argument("--skip-larger-than", type=float, default=None,
                    help="skip counties whose ZIP exceeds this many MB")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()
    if not args.all and not args.county:
        sys.exit("--all or --county NAME")

    os.makedirs(SRC, exist_ok=True)
    res = catalogue()
    if args.county:
        want = args.county.replace(" County", "").strip().lower()
        res = [r for r in res if county_of(r).lower() == want]
        if not res:
            # Two different failures wear the same shape, and telling them apart
            # is the whole point: a typo is the caller's to fix, while a real
            # Texas county absent from TxGIO's collection is not fixable by
            # re-running this tool at all. Donley is the second kind — absent
            # from every Land Parcels vintage from 2019 to 2025-06-01.
            #
            # The district's own site was read on 2026-09-19 and is not the
            # other half of the answer either: donleycad.org's Data Records
            # page publishes certified roll PDFs and spreadsheets, mineral roll
            # zips, tax rates, annual reports and truth-in-taxation worksheets,
            # and no parcel shapefile; it links no GIS service, no interactive
            # map and no ArcGIS endpoint. Its roll IS reachable (8,578
            # accounts), which is why the tax-roll sweep records
            # keys_do_not_match at 0% — there are no county keys to match, not
            # a spelling that a crosswalk could reconcile. What is left is a
            # records request to the district, which is a person's step.
            import counties as _cty
            known = {c.lower() for c in _cty.ROSTER}
            if want in known:
                sys.exit(f"{args.county} is a Texas county but TxGIO's Land Parcels "
                         f"collection does not carry it, so no re-run of this tool "
                         f"can fetch it — the parcels have to come from the county's "
                         f"own appraisal district")
            sys.exit(f"{args.county} is not a Texas county name — check the spelling "
                     f"against platform/bulk/counties.py's roster")
    res.sort(key=lambda r: r.get("filesize") or 0)     # small counties first
    print(f"{len(res)} counties, "
          f"{sum(x.get('filesize') or 0 for x in res)/1e9:.1f} GB total\n")

    done = skipped = failed = 0
    for i, r in enumerate(res, 1):
        if args.limit and done >= args.limit:
            break
        county = county_of(r)
        mb = (r.get("filesize") or 0) / 1e6
        # The collection carries a STATEWIDE file alongside the 254 counties,
        # and area_type_name calls it "Texas". It is every county again in one
        # 2.8 GB archive: converting it duplicates the entire load and it is
        # what exhausted memory on the first run.
        if county.lower() in ("texas", "statewide"):
            skipped += 1
            continue
        dest_json = os.path.join(args.cad_dir, f"{county}.json")
        if os.path.exists(dest_json):
            skipped += 1
            continue                       # enriched county — never clobber
        if args.skip_larger_than and mb > args.skip_larger_than:
            print(f"[{i:>3}/{len(res)}] {county:<18} {mb:>7.0f} MB  SKIPPED (too large)")
            skipped += 1
            continue
        zp = os.path.join(SRC, f"{county}.zip")
        t0 = time.time()
        if not fetch(r["resource"], zp, expect=r.get("filesize")):
            failed += 1
            continue
        try:
            convert(county, zp)
            done += 1
            print(f"[{i:>3}/{len(res)}] {county:<18} {mb:>7.0f} MB  "
                  f"{time.time()-t0:>5.0f}s  ok", flush=True)
        except Exception as e:
            failed += 1
            print(f"[{i:>3}/{len(res)}] {county:<18} convert failed: "
                  f"{type(e).__name__} {e}", flush=True)
        finally:
            # the ZIP is the bulk of the disk cost and is re-downloadable
            try:
                os.remove(zp)
            except OSError:
                pass

    print(f"\nconverted {done}, skipped {skipped} (already present or too large), "
          f"failed {failed}")


if __name__ == "__main__":
    main()
