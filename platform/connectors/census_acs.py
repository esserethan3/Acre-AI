"""
U.S. Census connector — geocoding + ACS demographics.

Two REAL, FREE, public APIs (no key required for light use; an optional key
raises rate limits). Good zero-cost enrichment for the MVP.

  1. Census Geocoder — turn a coordinate into its census tract:
       https://geocoding.geo.census.gov/geocoder/geographies/coordinates
  2. ACS 5-year Data API — demographics for that tract:
       https://api.census.gov/data/acs/acs5

Note on the ACS variable codes below: these are stable, documented codes
(e.g. B19013_001E = median household income). If Census retires a vintage,
the endpoint year in ACS_YEAR may need bumping. See:
    https://api.census.gov/data/2022/acs/acs5/variables.html

Usage:
    from connectors.census_acs import CensusConnector
    c = CensusConnector()  # or CensusConnector(api_key="...")
    tract = c.tract_for_point(lat=30.2672, lng=-97.7431)
    demo = c.demographics_for_tract(**tract)
"""

from __future__ import annotations

from typing import Optional

import requests

ACS_YEAR = 2022

GEOCODER_URL = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
ACS_URL = f"https://api.census.gov/data/{ACS_YEAR}/acs/acs5"

# The handful of ACS fields most relevant to land/market context.
ACS_VARIABLES = {
    "B01001_001E": "total_population",
    "B19013_001E": "median_household_income",
    "B25077_001E": "median_home_value",
    "B25001_001E": "total_housing_units",
    "B25035_001E": "median_year_structure_built",
}


class CensusConnector:
    def __init__(self, api_key: Optional[str] = None, timeout: int = 30):
        self.api_key = api_key
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "acre-ai/0.1 (data connector)"})

    def tract_for_point(self, lat: float, lng: float) -> dict:
        """Return {'state': FIPS, 'county': FIPS, 'tract': code} for a point."""
        params = {
            "x": lng,
            "y": lat,
            "benchmark": "Public_AR_Current",
            "vintage": "Current_Current",
            "format": "json",
        }
        resp = self.session.get(GEOCODER_URL, params=params, timeout=self.timeout)
        resp.raise_for_status()
        geos = resp.json().get("result", {}).get("geographies", {})
        tracts = geos.get("Census Tracts", [])
        if not tracts:
            return {"state": None, "county": None, "tract": None}
        t = tracts[0]
        return {"state": t.get("STATE"), "county": t.get("COUNTY"), "tract": t.get("TRACT")}

    def demographics_for_tract(
        self, state: str, county: str, tract: str
    ) -> dict:
        """Return the ACS variables in ACS_VARIABLES for one tract."""
        if not all([state, county, tract]):
            return {}
        params = {
            "get": ",".join(ACS_VARIABLES.keys()),
            "for": f"tract:{tract}",
            "in": f"state:{state} county:{county}",
        }
        if self.api_key:
            params["key"] = self.api_key
        resp = self.session.get(ACS_URL, params=params, timeout=self.timeout)
        resp.raise_for_status()
        rows = resp.json()
        if len(rows) < 2:
            return {}
        header, values = rows[0], rows[1]
        raw = dict(zip(header, values))
        return {label: _to_number(raw.get(code)) for code, label in ACS_VARIABLES.items()}


def _to_number(value):
    """Census returns numbers as strings and negatives as 'no data' sentinels."""
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return None if num < 0 else num


if __name__ == "__main__":
    c = CensusConnector()
    where = c.tract_for_point(lat=30.2672, lng=-97.7431)
    print("tract:", where)
    print("demographics:", c.demographics_for_tract(**where))
