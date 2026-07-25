"""
FEMA National Flood Hazard Layer (NFHL) connector.

Looks up the FEMA flood zone for a coordinate. This is a REAL, FREE, public
API — no key required — which is why it's a good first enrichment source for
the zero-cost MVP.

Service (ArcGIS REST):
    https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer

IMPORTANT — verify before trusting results:
  * The flood-hazard polygons live on a specific numbered layer of that
    MapServer. Layer numbering has changed across FEMA releases, so confirm
    the current one by opening the service URL in a browser and finding the
    layer named "Flood Hazard Zones" (S_Fld_Haz_Ar). It is set below as
    FLOOD_ZONE_LAYER and is easy to change.
  * Coordinates are (longitude, latitude) in WGS84 (EPSG:4326).

Usage:
    from connectors.fema_flood import FemaFloodConnector
    fema = FemaFloodConnector()
    print(fema.zone_for_point(lat=30.2672, lng=-97.7431))  # downtown Austin
"""

from __future__ import annotations

import requests

# Confirm this against the live service (see module docstring).
FLOOD_ZONE_LAYER = 28

BASE_URL = (
    "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer"
)


class FemaFloodConnector:
    def __init__(self, layer: int = FLOOD_ZONE_LAYER, timeout: int = 30):
        self.layer = layer
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "acre-ai/0.1 (data connector)"})

    def zone_for_point(self, lat: float, lng: float) -> dict:
        """Return the flood zone at a single point.

        Result is a small dict, e.g.:
            {"flood_zone": "AE", "zone_subtype": "...", "bfe": 512.0}
        or {"flood_zone": None} when the point isn't in a mapped hazard area.
        """
        params = {
            "geometry": f"{lng},{lat}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "FLD_ZONE,ZONE_SUBTY,STATIC_BFE",
            "returnGeometry": "false",
            "f": "json",
        }
        resp = self.session.get(
            f"{BASE_URL}/{self.layer}/query", params=params, timeout=self.timeout
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
        if not features:
            return {"flood_zone": None, "zone_subtype": None, "bfe": None}

        attrs = features[0].get("attributes", {})
        bfe = attrs.get("STATIC_BFE")
        # FEMA uses -9999 as a "no base flood elevation" sentinel.
        if bfe in (-9999, "-9999"):
            bfe = None
        return {
            "flood_zone": attrs.get("FLD_ZONE"),
            "zone_subtype": attrs.get("ZONE_SUBTY"),
            "bfe": bfe,
        }


if __name__ == "__main__":
    # Quick manual check.
    c = FemaFloodConnector()
    print(c.zone_for_point(lat=30.2672, lng=-97.7431))
