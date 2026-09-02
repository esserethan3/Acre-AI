#!/usr/bin/env python3
"""
build_electric — who sells or delivers electricity where, pulled once for the
designations pass:

    python3 platform/bulk/build_electric.py

    data/overlays/electric_territories.geojson   Texas retail electric service
                                                 territories: the utility, its
                                                 kind (cooperative, municipal,
                                                 investor-owned), holding company

Source: HIFLD's Electric Retail Service Territories (EIA-861 based), on the
mirror the National Broadband Availability Map hosts — HIFLD Open itself
closed in August 2025. Territories overlap where Texas dual-certificates
ground (a co-op and a wires company both certificated), and the pass keeps
both names rather than picking one. The territory is who serves the meter;
in ERCOT's competitive areas the wires company delivers and a retail
provider sells, and the popup says which kind it is.
"""
from __future__ import annotations
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, _feature, OVERLAYS     # noqa: E402
from build_geology import more                                     # noqa: E402

TERRITORIES = ("https://services3.arcgis.com/OYP7N6mAJJCyH6hd/arcgis/rest/services/"
               "Electric_Retail_Service_Territories_HIFLD/FeatureServer/0")
PAGE = 2000
NA = -999999


ACRONYMS = {"LLC", "LCRA", "AEP", "TNMP", "SPS", "CPS", "EPE", "PEC", "DBA", "USA", "TX", "NM", "LP", "LTD", "GVEC",
            "HILCO", "CTEC", "MVEC", "NTEC", "SREC", "BTU"}


def pretty(name: str | None) -> str | None:
    """'PEDERNALES ELECTRIC COOP, INC' -> 'Pedernales Electric Coop, Inc'; 'TEXAS-NEW MEXICO POWER CO'
    -> 'Texas-New Mexico Power Co'; drops the ' - (TX)' tag and a trailing period."""
    if not name:
        return None
    n = str(name).replace(" - (TX)", "").replace("(TX)", "").strip().rstrip(".")

    def cap(w: str) -> str:
        core = w.strip(",.()")
        if core.upper() in ACRONYMS:
            return w.upper()
        return "-".join(part.capitalize() for part in w.split("-"))
    return " ".join(cap(w) for w in n.split())


def build() -> None:
    feats, offset = [], 0
    while True:
        d = _get(TERRITORIES + "/query", {
            "where": "STATE='TX'", "outFields": "NAME,TYPE,HOLDING_CO,CUSTOMERS,REGULATED,SOURCEDATE",
            "outSR": "4326", "f": "geojson", "maxAllowableOffset": "0.0005",
            "resultRecordCount": PAGE, "resultOffset": offset})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"electric territories: no features at offset {offset} — {str(d)[:120]}")
        for f in got:
            p = f.get("properties") or {}
            cust = p.get("CUSTOMERS")
            ff = _feature(f.get("geometry"), {
                "NAME": pretty(p.get("NAME")), "TYPE": (p.get("TYPE") or "").lower() or None,
                "HOLDING_CO": pretty(p.get("HOLDING_CO")),
                "CUSTOMERS": (None if cust in (None, NA) else cust),
                "REGULATED": p.get("REGULATED")}, 50.0)
            if ff:
                feats.append(ff)
        if not more(d, got):
            break
        offset += len(got)
    _write(os.path.join(OVERLAYS, "electric_territories.geojson"), feats, {
        "source": "HIFLD Electric Retail Service Territories (EIA-861), NBAM-hosted mirror — public",
        "layer": TERRITORIES, "simplified_m": 50,
        "fields": {"NAME": "the utility", "TYPE": "cooperative / municipal / investor owned / political subdivision",
                   "HOLDING_CO": "parent", "CUSTOMERS": "EIA-861 retail customers, absent for wires-only companies"},
        "note": "who serves the meter; territories overlap where Texas dual-certificates ground, and the "
                "pass keeps both. In ERCOT's competitive areas the wires company delivers and a retail "
                "provider sells."})


if __name__ == "__main__":
    print("electric service territories → local overlay")
    build()
