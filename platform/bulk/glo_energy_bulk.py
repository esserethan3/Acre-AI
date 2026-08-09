"""
Texas GLO Energy Resources connector.

Pulls oil & gas leases, mineral leases, and related energy data from the Texas
General Land Office's public ArcGIS service. This is REAL, FREE, and no-key —
the same service confirmed working during data-source discovery.

Service:
    https://gisweb.glo.texas.gov/arcgis/rest/services/Rebuild/EnergyResources/MapServer

Notes learned the hard way (baked in so you don't have to rediscover them):
  * The browsable "Services Directory" HTML page is disabled (returns 403). That
    is normal here — the JSON query endpoints below still work fine.
  * The service caps each response at maxRecordCount = 2000 rows, so a full
    layer must be paged with resultOffset (handled below). A single un-paged
    query silently returns only the first 2000 features.
  * LAYERS below is the AUTHORITATIVE id→name map, read from the live service
    on 2026-07-24. Earlier AI-generated scripts guessed these wrong (e.g.
    calling layer 0 "Oil & Gas Leases" when layer 0 is actually the Well
    Inventory and layer 1 is Oil & Gas). If you have GeoJSON files from those
    scripts, their contents may not match their filenames — re-pull with this.

Usage (CLI):
    # All Oil & Gas leases in Burnet + Llano counties -> GeoJSON (+ CSV):
    python -m connectors.glo_energy --layer 1 --counties Burnet,Llano \
        --out oil_gas_burnet_llano.geojson --csv

    # Mineral rights (hard mineral leases + patent mineral lands):
    python -m connectors.glo_energy --layer 6  --counties Burnet,Llano --out hard_mineral.geojson
    python -m connectors.glo_energy --layer 19 --counties Burnet,Llano --out patent_mineral.geojson

Requires: pip install -r connectors/requirements.txt   (requests)
"""

from __future__ import annotations

import argparse
import csv
import json
import time

import requests

BASE_URL = (
    "https://gisweb.glo.texas.gov/arcgis/rest/services/Rebuild/EnergyResources/MapServer"
)

# Authoritative layer map (re-verified against the live service 2026-08-09 by
# reading MapServer?f=json — not transcribed from memory or from another tool).
# ★ marks the layers relevant to oil & gas leases + mineral rights.
LAYERS = {
    0:  "GLO Well Inventory",
    1:  "Oil & Gas",                       # ★ main current oil & gas leases
    3:  "Pooling Agreements",
    6:  "Hard Mineral Leases",             # ★ mineral rights (non oil/gas)
    7:  "Communitized Leases",
    8:  "ODA",
    9:  "PSA",
    10: "Lease Sale Nominated Tracts",
    11: "Historical Oil & Gas Leases",     # ★ expired/terminated O&G
    13: "Historical Pooling Agreements",
    19: "Patent Mineral Lands",            # ★ mineral ownership base
    20: "Renewable Energy Lease",
    22: "Historical Hard Mineral Leases",
    23: "Groundwater Lease",
    # Label-only layers (2, 4, 5, 12, 14, 18, 21) are omitted — they carry no
    # useful attribute data. 13 was in that omit-list until 2026-08-09 and did
    # not belong there: it is a real Feature Layer (Historical Pooling
    # Agreements) and 14 is its label. Ids 15-17 do not exist on the service at
    # all, so a gap in this map is not always an omission.
}

PAGE_SIZE = 2000  # the service's maxRecordCount


class GloEnergyConnector:
    def __init__(self, rate_limit: float = 1.0, timeout: int = 60):
        self.rate_limit = rate_limit
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "acre-ai/0.1 (data connector)"})
        self._oid_cache: dict[int, str] = {}

    def oid_field(self, layer_id: int) -> str:
        """The layer's ObjectID field name, read from the service.

        This service does not advertise `objectIdFieldName` at all (it answers
        null), so the name has to come from the field list. Every layer checked
        uses OBJECTID, but discovering it beats hardcoding a name that a
        republish could change underneath us.
        """
        if layer_id in self._oid_cache:
            return self._oid_cache[layer_id]
        name = "OBJECTID"
        try:
            resp = self.session.get(f"{BASE_URL}/{layer_id}",
                                    params={"f": "json"}, timeout=self.timeout)
            resp.raise_for_status()
            for fld in resp.json().get("fields") or []:
                if fld.get("type") == "esriFieldTypeOID":
                    name = fld["name"]
                    break
        except Exception:
            pass                                  # fall back to the usual name
        self._oid_cache[layer_id] = name
        return name

    def count_layer(self, layer_id: int, where: str = "1=1") -> int | None:
        """How many features the service itself says match. None if it won't say."""
        try:
            resp = self.session.get(
                f"{BASE_URL}/{layer_id}/query",
                params={"where": where, "returnCountOnly": "true", "f": "json"},
                timeout=self.timeout)
            resp.raise_for_status()
            return resp.json().get("count")
        except Exception:
            return None

    def fetch_layer(self, layer_id: int, where: str = "1=1") -> list[dict]:
        """Fetch all features from a layer as GeoJSON features, paging past the cap.

        Two things here are load-bearing, both learned from the TWDB well puller
        (bulk/twdb_wells_bulk.py) losing 6 of 11,006 records in silence:

          * `orderByFields`. resultOffset paging with no sort lets the service
            return rows in whatever order it likes per request, so consecutive
            pages overlap and skip. Nothing errors; the file is just short.
          * Reconciliation against the service's own returnCountOnly, printed
            every time rather than only on mismatch. A warning you cannot
            distinguish from a warning that failed to fire is not a warning.
        """
        url = f"{BASE_URL}/{layer_id}/query"
        oid = self.oid_field(layer_id)
        expected = self.count_layer(layer_id, where)
        features: list[dict] = []
        offset = 0
        while True:
            params = {
                "where": where,
                "outFields": "*",
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "geojson",
                "orderByFields": oid,          # <- stable paging window
                "resultOffset": offset,
                "resultRecordCount": PAGE_SIZE,
            }
            resp = self.session.get(url, params=params, timeout=self.timeout)
            resp.raise_for_status()
            batch = resp.json().get("features", [])
            if not batch:
                break
            features.extend(batch)
            print(f"  layer {layer_id}: {len(features)} features so far")
            if len(batch) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
            time.sleep(self.rate_limit)

        if expected is None:
            print(f"  layer {layer_id}: pulled {len(features):,} "
                  f"(service would not report a count — UNRECONCILED)")
        else:
            pct = 100.0 * len(features) / expected if expected else 100.0
            print(f"  layer {layer_id}: pulled {len(features):,} of "
                  f"{expected:,} reported ({pct:.2f}%)")
            if len(features) != expected:
                print(f"  layer {layer_id}: WARNING — short by "
                      f"{expected - len(features):,}; do not treat this pull "
                      f"as county-complete")
        return features

    def fetch_counties(self, layer_id: int, counties: list[str]) -> list[dict]:
        """Fetch a layer filtered to one or more counties (case-insensitive)."""
        names = ", ".join("'" + c.strip().upper() + "'" for c in counties)
        where = f"UPPER(COUNTY) IN ({names})"
        return self.fetch_layer(layer_id, where=where)


def save_geojson(features: list[dict], path: str, layer_id: int) -> None:
    fc = {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {
            "source": BASE_URL,
            "layer_id": layer_id,
            "layer_name": LAYERS.get(layer_id, f"layer_{layer_id}"),
            "feature_count": len(features),
        },
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fc, f)
    print(f"Wrote {len(features):,} features -> {path}")


def save_csv(features: list[dict], path: str) -> None:
    """Flatten feature properties to CSV (for stitching to other data sources)."""
    if not features:
        return
    keys: list[str] = []
    for feat in features:
        for k in (feat.get("properties") or {}):
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        for feat in features:
            writer.writerow(feat.get("properties") or {})
    print(f"Wrote {len(features):,} rows -> {path}")


def main():
    ap = argparse.ArgumentParser(description="Download Texas GLO energy data.")
    ap.add_argument("--layer", type=int, required=True,
                    help=f"Layer id. Relevant ones: {', '.join(f'{k}={v}' for k, v in LAYERS.items())}")
    ap.add_argument("--counties", help="Comma-separated county names, e.g. Burnet,Llano. Omit for statewide.")
    ap.add_argument("--out", required=True, help="Output GeoJSON path")
    ap.add_argument("--csv", action="store_true", help="Also write a CSV of feature attributes")
    args = ap.parse_args()

    if args.layer not in LAYERS:
        print(f"Warning: layer {args.layer} isn't in the known map; continuing anyway.")

    conn = GloEnergyConnector()
    if args.counties:
        feats = conn.fetch_counties(args.layer, args.counties.split(","))
    else:
        feats = conn.fetch_layer(args.layer)

    save_geojson(feats, args.out, args.layer)
    if args.csv:
        save_csv(feats, args.out.rsplit(".", 1)[0] + ".csv")


if __name__ == "__main__":
    main()
