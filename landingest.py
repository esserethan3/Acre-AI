#!/usr/bin/env python3
"""
landingest — the connector layer.

The scoring engine (landspec + landscore) already grades a fully specified
Parcel. What it does NOT do is FIND a parcel's attributes. That is this file's
job: turn a ParcelRef (a county plus an APN or address) into a populated
Parcel + Ownership + LocationInputs, carrying per-field provenance and
confidence, by asking a set of CONNECTORS.

Design rules, carried straight from the spec's discipline:

  1. A field no connector can fill stays None. None means UNKNOWN, and unknown
     must lower confidence downstream — never quietly score as a value. This is
     the unpolled-feed lesson, enforced at the front door.
  2. Every filled field carries provenance: which connector, which source,
     as-of, and a confidence. The scorecard is only as trustworthy as this.
  3. Connectors are DECLARED before they are built. A connector whose source is
     a real feed we have not wired yet reports available() == False and raises
     NotImplementedError naming its source. That is more honest than a
     fabricated number, and it makes the backlog executable: the connectors
     that still need building are exactly the ones that are not yet available.

Run:  python3 landingest.py        # shows the connector registry + coverage
"""

from __future__ import annotations
from dataclasses import dataclass, fields as dc_fields
from typing import Any

from landspec import Parcel, Ownership
from landlocation import LocationInputs


# --------------------------------------------------------------- primitives ---

@dataclass
class FieldValue:
    """One resolved attribute, with where it came from and how much to trust it."""
    value: Any
    source: str
    as_of: str | None = None
    confidence: float = 1.0


@dataclass
class ParcelRef:
    """What you know before ingest: enough to identify the parcel."""
    county: str
    apn: str | None = None
    address: str | None = None
    lat: float | None = None
    lon: float | None = None


# dotted field names a connector may fill, validated against the dataclasses so
# a typo fails loudly instead of silently vanishing.
_TARGETS = {"parcel": {f.name for f in dc_fields(Parcel)},
            "ownership": {f.name for f in dc_fields(Ownership)},
            "location": {f.name for f in dc_fields(LocationInputs)}}


def _check(dotted: str) -> tuple[str, str]:
    ns, _, field = dotted.partition(".")
    if ns not in _TARGETS or field not in _TARGETS[ns]:
        raise KeyError(f"unknown ingest target '{dotted}'")
    return ns, field


# ---------------------------------------------------------------- connectors ---

class Connector:
    """Base connector. Subclasses fill a fixed set of dotted fields."""
    name: str = "base"
    source: str = ""
    fills: tuple[str, ...] = ()

    def available(self) -> bool:
        return True

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        raise NotImplementedError(f"{self.name}: source not wired ({self.source})")


class ManualConnector(Connector):
    """
    The connector that works today. Fills fields from a supplied dict — a JSON
    file, a CSV row, a broker's tear sheet keyed in by hand. Highest precedence,
    because an explicit human observation should override any automated guess.
    """
    name = "manual"
    source = "operator-supplied"

    def __init__(self, data: dict[str, Any], confidence: float = 0.9, as_of: str | None = None):
        self.data = data
        self.confidence = confidence
        self.as_of = as_of
        self.fills = tuple(data.keys())
        for k in self.data:
            _check(k)

    def fetch(self, ref: ParcelRef) -> dict[str, FieldValue]:
        return {k: FieldValue(v, self.source, self.as_of, self.confidence)
                for k, v in self.data.items()}


# --- declared-but-unbuilt connectors -----------------------------------------
# Each names a real, identifiable source and the fields it will fill. They are
# the connector backlog, in code. Building one = implement available()/fetch().

class FemaNfhlConnector(Connector):
    """FEMA National Flood Hazard Layer (public ArcGIS REST). Fills the SFHA
    fraction that drives the floodplain gate and the physical sub-score."""
    name = "fema_nfhl"
    source = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL"
    fills = ("parcel.sfha_fraction",)
    def available(self) -> bool: return False


class TceqCcnConnector(Connector):
    """TCEQ water/sewer CCN service-area layer. Determines whether a parcel sits
    inside a certificated water provider — the difference between public_water_ccn
    and individual_well, which moves both the water gate and the lot floor."""
    name = "tceq_ccn"
    source = "https://www.tceq.texas.gov/gis (CCN service areas)"
    fills = ("parcel.water_strategy",)
    def available(self) -> bool: return False


class CountyCadConnector(Connector):
    """County Central Appraisal District parcel + owner records. The workhorse:
    acreage, road frontage from geometry, ag exemption, owner address (absentee /
    out-of-state), and deed-date tenure. Per-county endpoint; no single API."""
    name = "county_cad"
    source = "per-county CAD / GIS (e.g. Comal, Travis, Hays CAD parcel layers)"
    fills = ("parcel.gross_acres", "parcel.road_frontage_ft",
             "ownership.tenure_years", "ownership.owner_occupied",
             "ownership.owner_out_of_state", "ownership.owner_is_entity",
             "ownership.ag_exempt", "location.lat", "location.lon")
    def available(self) -> bool: return False


class CountyClerkConnector(Connector):
    """County Clerk official public records: liens, probate filings, affidavits
    of heirship, deceased owner of record. Feeds the SENSITIVE conduct band —
    handled under the conduct rules in landscore, never blended silently."""
    name = "county_clerk"
    source = "per-county Clerk official public records search"
    fills = ("ownership.lien_count", "ownership.probate_filed",
             "ownership.heir_property_fractional", "ownership.fractional_owner_count",
             "ownership.deceased_owner_of_record")
    def available(self) -> bool: return False


class TaxCollectorConnector(Connector):
    """County tax assessor-collector delinquency records."""
    name = "tax_collector"
    source = "per-county tax assessor-collector"
    fills = ("ownership.tax_delinquent_years",)
    def available(self) -> bool: return False


# Registry, in precedence order. Manual is inserted ahead of these at assemble
# time so a human observation always wins a tie.
DECLARED = [FemaNfhlConnector(), TceqCcnConnector(), CountyCadConnector(),
            CountyClerkConnector(), TaxCollectorConnector()]


# ---------------------------------------------------------------- assembly ---

@dataclass
class Assembled:
    parcel: Parcel
    provenance: dict[str, FieldValue]
    unresolved: list[str]           # declared-but-unavailable fields, still None
    coverage: float                 # share of attempted fields that resolved


def assemble(ref: ParcelRef, connectors: list[Connector]) -> Assembled:
    """
    Run connectors in order; first non-None value for a field wins and records
    its provenance. Unknown fields are left None on purpose.
    """
    resolved: dict[str, FieldValue] = {}
    attempted: set[str] = set()
    unresolved: list[str] = []

    for conn in connectors:
        attempted.update(conn.fills)
        if not conn.available():
            unresolved.extend(f for f in conn.fills if f not in resolved)
            continue
        for key, fv in conn.fetch(ref).items():
            _check(key)
            if key not in resolved and fv.value is not None:
                resolved[key] = fv

    buckets: dict[str, dict[str, Any]] = {"parcel": {}, "ownership": {}, "location": {}}
    for key, fv in resolved.items():
        ns, field = _check(key)
        buckets[ns][field] = fv.value

    loc = LocationInputs(**buckets["location"]) if buckets["location"] else None
    own = Ownership(**buckets["ownership"])
    parcel = Parcel(county=ref.county, gross_acres=buckets["parcel"].pop("gross_acres", 0.0),
                    ownership=own, location=loc, **buckets["parcel"])

    attempted.discard("")  # guard
    coverage = len(resolved) / len(attempted) if attempted else 0.0
    unresolved = sorted(set(unresolved) - set(resolved))
    return Assembled(parcel, resolved, unresolved, round(coverage, 2))


def registry_report() -> str:
    lines = ["CONNECTOR REGISTRY", "=" * 60]
    for c in DECLARED:
        state = "LIVE " if c.available() else "backlog"
        lines.append(f"  [{state}] {c.name:<14} -> {', '.join(c.fills)}")
        lines.append(f"            {c.source}")
    live = sum(c.available() for c in DECLARED)
    lines.append("-" * 60)
    lines.append(f"  {live} live / {len(DECLARED)} declared. "
                 f"ManualConnector always available for hand-keyed input.")
    return "\n".join(lines)


if __name__ == "__main__":
    print(registry_report())
