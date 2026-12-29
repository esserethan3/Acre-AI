#!/usr/bin/env python3
"""
txgio_pull — download a county's parcels from the TxGIO DataHub, straight into
the engine's bring-your-own CAD path.

This is the automation behind the free ownership layer. TxGIO (formerly TNRIS)
publishes StratMap "Land Parcels" as one free archive a county — owner, mailing
state, values, legal description and the outline, in the common CAD schema. The
live service is query-disabled, but the bulk download is wide open (it's what the
official Go downloader pulls). This replicates that: two API calls, then the
conversion that platform/bulk/statewide_pull.py runs over the whole State
(platform/etl/stratmap_convert.py). What this adds to it is `--year`, an older
edition of one county.

    python3 txgio_pull.py Comal            # -> cad_local/Comal.json
    python3 txgio_pull.py Llano --year 2025

Result is keyed by APN in the dotted cad_local format, so LocalCadConnector uses
it immediately — no license, for any Texas county.

ONE CONVERTER. Until 2026-12-28 this read the File Geodatabase in the archive
through fiona, in a way of its own: acres from the State's own area field, right
only where that field is; coordinates left on the Mercator plane in 51 counties;
and a refusal wherever two rows share a number, which is nearly everywhere.
"""

from __future__ import annotations
import argparse, json, os, ssl, sys, tempfile, urllib.request

API = "https://api.tnris.org/api/v1"
_CA = "/root/.ccr/ca-bundle.crt"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

# corridor counties + Llano (Kingsland). Extend freely — any TX county has a FIPS.
FIPS = {"Travis": "48453", "Hays": "48209", "Comal": "48091", "Kendall": "48259",
        "Blanco": "48031", "Burnet": "48053", "Gillespie": "48171", "Bandera": "48019",
        "Real": "48385", "Medina": "48325", "Atascosa": "48013", "Williamson": "48491",
        "Guadalupe": "48187", "Llano": "48299"}


def _ctx():
    try:
        return ssl.create_default_context(cafile=_CA)
    except Exception:
        return ssl.create_default_context()


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return json.loads(urllib.request.urlopen(req, context=_ctx(), timeout=60).read())


def find_resource(fips: str, year: int | None) -> str:
    """Two API calls: newest 'Land Parcels' collection, then this county's file."""
    cols = _get_json(f"{API}/collections/?search=parcel")["results"]
    cols = [c for c in cols if "land parcel" in (c.get("name", "").lower())]
    if year:
        cols = [c for c in cols if str(year) in str(c.get("acquisition_date", ""))] or cols
    col = max(cols, key=lambda c: c.get("acquisition_date", ""))
    cid = col["collection_id"]
    print(f"collection: {col['name']} ({col.get('acquisition_date')})  {cid}")
    url = f"{API}/resources/?collection_id={cid}"
    while url:
        d = _get_json(url)
        for r in d["results"]:
            if f"_{fips}_lp.zip" in r["resource"]:
                return r["resource"]
        url = d.get("next")
    raise SystemExit(f"no parcel file for FIPS {fips} in this collection")


def download(url: str, dest: str):
    print(f"downloading {url.split('/')[-1]} ...")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, context=_ctx(), timeout=1200) as r, open(dest, "wb") as fh:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)


def main():
    ap = argparse.ArgumentParser(description="Pull a county's TxGIO StratMap parcels into cad_local/.")
    ap.add_argument("county")
    ap.add_argument("--year", type=int, default=None, help="StratMap vintage (default: newest)")
    args = ap.parse_args()
    county = args.county.title()
    fips = FIPS.get(county)
    if not fips:
        raise SystemExit(f"add {county} to the FIPS map first")

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "platform", "etl"))
    from stratmap_convert import convert
    url = find_resource(fips, args.year)
    os.makedirs("cad_local", exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        zpath = os.path.join(tmp, os.path.basename(url))
        download(url, zpath)
        convert(county, zpath, os.path.join("cad_local", f"{county}.json"))
    print("LocalCadConnector will now score any of these by APN.")


if __name__ == "__main__":
    main()
