"""Adapters: each reads one side's records and returns canonical shapes with their provenance and availability.

acre_records   Acre's county clerk research: the dossiers, the register export, the index links and citations
               under data/records/<county>, and the Railroad Commission wells of a county's store.
acre_land      Acre's land side: the statewide overlays and the water read at a point.
renovo         Renovo's API, over HTTP, when it is configured and answering; unavailable otherwise.
"""
