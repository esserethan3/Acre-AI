#!/usr/bin/env python3
"""
build_mrds — the USGS Mineral Resources Data System (MRDS) records in Texas,
from USGS's own public download (mrdata.usgs.gov/mrds/mrds-csv.zip):

    python3 platform/bulk/build_mrds.py

    data/heritage/mrds_tx.json.gz
        {"meta": …, "sites": [[lon, lat, dep_id, name, commodities, dev_stat, oper_type, score], …]}

WHAT IT IS. A historical inventory of reports of metallic and non-metallic
mineral commodities at places: producers, past producers, prospects,
occurrences and plants — sand and gravel pits, crushed stone, clay, uranium,
sulfur, salt, copper, talc … USGS's own status note: "As of 2011, USGS has
ceased systematic updates to MRDS". A record is a report of a commodity at a
location, not an active mine, a permit, a mineral right, a reserve or a
statement about this parcel's minerals; positions and descriptions vary in
quality, and the record's "score" (A most complete … E least) is USGS's grade
of how much the report contains. Oil and gas are not here — the RRC rows carry
wells.

Terms: USGS; U.S. government work.
"""
from __future__ import annotations
import collections, csv, hashlib, io, os, sys, zipfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import restpull  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "heritage", "mrds_tx.json.gz")
URL = "https://mrdata.usgs.gov/mrds/mrds-csv.zip"
PAGE = "https://mrdata.usgs.gov/mrds/"


def main() -> None:
    raw = restpull.fetch(URL, timeout=600)
    zf = zipfile.ZipFile(io.BytesIO(raw))
    info = zf.getinfo("mrds.csv")
    sites, skipped = [], collections.Counter()
    with zf.open("mrds.csv") as fh:
        for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace")):
            if (row.get("state") or "").strip() != "Texas":
                continue
            try:
                lat, lon = float(row["latitude"]), float(row["longitude"])
            except (TypeError, ValueError):
                skipped["no position"] += 1
                continue
            if not (25.5 < lat < 36.8 and -107 < lon < -93.3):
                skipped["position outside Texas"] += 1
                continue
            comm = ", ".join(c for c in (row.get("commod1"), row.get("commod2"), row.get("commod3")) if c)
            sites.append([round(lon, 5), round(lat, 5), row.get("dep_id"), (row.get("site_name") or "").strip() or None, comm or None,
                          row.get("dev_stat") or None, row.get("oper_type") or None, row.get("score") or None])
    if len(sites) < 2000:          # 2,664 Texas rows in the 2022-08-23 file
        raise SystemExit(f"implausibly few Texas MRDS records ({len(sites)}); the old store is kept")
    meta = {"source": "USGS Mineral Resources Data System (MRDS), full CSV download", "url": URL, "page": PAGE,
            "retrieved": date.today().isoformat(), "file_date": "%04d-%02d-%02d" % info.date_time[:3],
            "sha256": hashlib.sha256(raw).hexdigest(), "status": "USGS ceased systematic updates to MRDS in 2011 (USGS's MRDS page)",
            "counts": {"sites": len(sites), "skipped": dict(skipped),
                       "by_status": dict(collections.Counter(s[5] or "Unknown" for s in sites).most_common())},
            "meaning": "reports of mineral commodities at places — not active mines, permits, rights or reserves; oil and gas are not included",
            "score": "USGS's grade of the report's completeness, A (most) to E (least)",
            "terms": "USGS; U.S. government work"}
    mb = restpull.write(OUT, {"meta": meta, "sites": sites})
    print(f"MRDS Texas → {os.path.relpath(OUT, ROOT)} ({mb:.2f} MB): {meta['counts']}")


if __name__ == "__main__":
    main()
