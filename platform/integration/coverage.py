"""What this machine holds for each Texas county, told apart by kind.

Seven kinds, each with its own status: parcel maps, mineral data, clerk indexes, document images, title research,
water evidence and infrastructure data. Every figure is a count taken from a store on this machine (or a store's own
county counts), with the store and its date. A zero is an absence of records here, never a finding about the land
or its water. Nothing is fetched, and no record's content is read, only counts, dates and file names of stores, so
no answer carries a party's name.
"""
from __future__ import annotations

import csv
import glob
import gzip
import json
import os

from . import flags as F
from .sources import acre_records as REC

ROOT = REC.ROOT
CATEGORIES = ("parcel maps", "mineral data", "clerk indexes", "document images", "title research",
              "water evidence", "infrastructure data")
WATER_STORE = os.path.join(ROOT, "data", "water", "county_coverage.json")
PARCEL_INDEX = os.path.join(ROOT, "cad_local", "index")
OUTLINES = os.path.join(ROOT, "cad_local", "outlines")
# statewide layers the portal holds and reads at a tract's point: (folder, file stem, what it is)
LAYERS = (("facilities", "highways", "highways (TxDOT)"), ("facilities", "aadt", "traffic counts (TxDOT AADT)"),
          ("facilities", "interchanges", "interchanges"), ("facilities", "rail", "rail lines"),
          ("facilities", "rail_crossings", "rail crossings"), ("facilities", "freight_terminals", "freight terminals"),
          ("facilities", "airports", "public airports"), ("facilities", "bridges", "restricted bridges (NBI)"),
          ("facilities", "dams", "dams (NID)"), ("facilities", "solar_projects", "solar projects"),
          ("facilities", "wind_turbines", "wind turbines"), ("overlays", "electric_territories",
                                                              "electric retail service territories"),
          ("overlays", "ccn_water", "water CCN service areas"), ("overlays", "ccn_sewer", "sewer CCN service areas"),
          ("overlays", "pws_areas", "public water system service areas"),
          ("broadband", "fiber_blocks", "fiber-served census blocks (FCC 477)"),
          ("ercot", "queue_by_county", "ERCOT interconnection queue by county"))
LIVE_NOT_HELD = ("transmission lines and substations (HIFLD) and pipelines (RRC) are measured per parcel by the "
                 "grid pass into the statewide parcel index, which is not on this machine")
NOTE = ("every figure is counted from a store held here, with the store's date where it has one; a zero is an "
        "absence of records here, never a finding about the land or its water")

_cache: dict = {}


def _json(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def counties() -> list[dict]:
    """The 254 counties, by name, with their FIPS, from the state's county boundaries."""
    if "counties" not in _cache:
        d = _json(REC.BOUNDARIES, {}) or {}
        out = [{"county": str(f["properties"]["name"]), "fips": str(f["properties"]["fips"]).zfill(5)}
               for f in d.get("features", []) if f.get("properties", {}).get("name")]
        _cache["counties"] = sorted(out, key=lambda c: c["county"].lower())
    return _cache["counties"]


def _inventory_counts() -> dict:
    if "inventory" not in _cache:
        n: dict = {}
        try:
            with gzip.open(REC.INVENTORY, "rt", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    c = r["county"].strip().lower()
                    n[c] = n.get(c, 0) + 1
        except OSError:
            pass
        _cache["inventory"] = n
    return _cache["inventory"]


def _water() -> dict:
    if "water" not in _cache:
        d = _json(WATER_STORE, {}) or {}
        _cache["water"] = {"meta": d.get("meta") or {},
                           "counties": {str(k).lower(): v for k, v in (d.get("counties") or {}).items()}}
    return _cache["water"]


def _layers() -> list[dict]:
    if "layers" not in _cache:
        out = []
        for folder, stem, what in LAYERS:
            meta = _json(os.path.join(ROOT, "data", folder, f"{stem}.meta.json"))
            if meta is None:
                continue
            out.append({"layer": what, "retrieved": meta.get("retrieved"), "as_of": meta.get("as_of"),
                        "store": f"data/{folder}/{stem}"})
        _cache["layers"] = out
    return _cache["layers"]


def _outline_count(county: str) -> int:
    d = os.path.join(os.environ.get("ACRE_OUTLINES") or OUTLINES, county)
    return len(glob.glob(os.path.join(d, "*.json"))) if os.path.isdir(d) else 0


def plural(n: int, one: str, many: str = "") -> str:
    """'1 index book', '25 index books', '17,626 wellbores': a count with its noun, thousands marked."""
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _part(name: str, status: str, detail: str, **figures) -> dict:
    return {"name": name, "status": status, "detail": detail, **{k: v for k, v in figures.items() if v is not None}}


def _status(parts: list[dict]) -> str:
    """A kind is available when every part is, unavailable when none is, and incomplete between; a part held only
    for the team makes the kind restricted unless another part is available."""
    st = [p["status"] for p in parts]
    if all(s == "available" for s in st):
        return "available"
    if "available" in st:
        return "incomplete"
    if "restricted" in st:
        return "restricted"
    if st and all(s == "not_configured" for s in st):
        return "not_configured"
    return "unavailable"


def _parcel(c: str) -> list[dict]:
    inv = _inventory_counts().get(c, 0)
    outl = _outline_count(c)
    index = os.path.isdir(PARCEL_INDEX) and bool(glob.glob(os.path.join(PARCEL_INDEX, "*.parquet")))
    return [_part("statewide parcel index", "available" if index else "unavailable",
                  "the scored parcel index" if index else "the statewide parcel index is not on this machine"),
            _part("large-tract inventory", "available" if inv else "unavailable",
                  f"{plural(inv, 'large-tract account')} with roll and drawn acres and a point" if inv
                  else "no large-tract account in the inventory", accounts=inv),
            _part("parcel outlines", "available" if outl else "unavailable",
                  f"{plural(outl, 'outline')} cached by the portal" if outl
                  else "none cached; the portal fetches an outline from TxGIO when a site page opens", outlines=outl)]


def _mineral(c: str) -> list[dict]:
    w = _water()["counties"].get(c) or {}
    bores, fracs = w.get("rrc_wellbores"), w.get("frac_jobs")
    renovo = "available" if F.renovo_url() else "not_configured"
    return [_part("mineral ownership, leases and title (Renovo)", renovo,
                  "Renovo's API is configured; what it holds is read per tract" if renovo == "available"
                  else "Renovo is not connected to this machine"),
            _part("wellbores (Railroad Commission)", "available" if bores else "unavailable",
                  f"{plural(bores or 0, 'wellbore')} and {plural(fracs or 0, 'frac job')} counted in the county",
                  wellbores=bores, frac_jobs=fracs, as_of=_water()["meta"].get("built"))]


def _clerk(c: str) -> list[dict]:
    books = os.path.join(REC.RECORDS, c, "index_books")
    n = len([b for b in os.listdir(books) if os.path.isdir(os.path.join(books, b))]) if os.path.isdir(books) else 0
    rec = _json(os.path.join(REC.RECORDS, c, "reconcile", "summary.json"), {}) or {}
    if not n:
        return [_part("county clerk index", "unavailable", "no clerk index is held on this machine")]
    return [_part("county clerk index", "available",
                  f"{plural(n, 'index book')} read; {rec.get('index_entries', 0):,} index entries reconciled",
                  books=n, entries=rec.get("index_entries"), as_of=str(rec.get("built") or "")[:10] or None)]


def _images(c: str) -> list[dict]:
    man = _json(os.path.join(REC.RECORDS, c, "manifest", "summary.json"), {}) or {}
    tot = man.get("total") or {}
    if not tot:
        return [_part("page images", "unavailable", "no county delivery is held on this machine")]
    docs = os.path.join(REC.RECORDS, c, "docs")
    series = len(man.get("by_series") or {})
    read = len([s for s in os.listdir(docs) if os.path.isdir(os.path.join(docs, s))]) if os.path.isdir(docs) else 0
    return [_part("page images (the county's delivery)", "unavailable",
                  f"the delivery's manifest lists {tot.get('files', 0):,} files in {plural(series, 'series', 'series')}"
                  f"; the images are not on this machine", files=tot.get("files"), series=series,
                  as_of=str(man.get("built") or "")[:10] or None),
            _part("page readings and instruments (the archive)", "restricted",
                  f"readings of {plural(read, 'series', 'series')} held for team research; showing them to "
                  f"customers awaits the archive's licence", series_read=read)]


def _title(c: str) -> list[dict]:
    dos = REC.dossiers(c)
    links = _json(os.path.join(REC.RECORDS, c, "links", "summary.json"), {}) or {}
    tl = links.get("tract_links") or {}
    used = sum(tl.get(k, 0) for k in REC.USED_LINKS)
    return [_part("research dossiers", "available" if dos else "unavailable",
                  plural(len(dos), "research dossier") if dos else "no research dossier for the county",
                  dossiers=len(dos)),
            _part("document-to-account links", "available" if used else "unavailable",
                  f"{used:,} corroborated or candidate links from {links.get('documents', 0):,} documents read"
                  if used else "no document is linked to an account here", links=used or None,
                  as_of=str(links.get("built") or "")[:10] or None)]


def _water_parts(c: str) -> list[dict]:
    wat = _water()
    w = wat["counties"].get(c)
    if w is None:
        return [_part("water evidence by county", "unavailable", "the county is not in the water coverage store")]
    held = sum(1 for v in w.values() if isinstance(v, (int, float)) and v)
    total = len(wat["meta"].get("datasets") or w)
    return [_part("water evidence by county", "available" if held else "unavailable",
                  f"{held} of {total} water datasets hold records for the county; groundwater wells "
                  f"{w.get('gwdb_wells', 0):,}, drillers' reports {w.get('sdr_tech_wells', 0):,}",
                  datasets_with_records=held, datasets=total, gwdb_wells=w.get("gwdb_wells"),
                  driller_reports=w.get("sdr_tech_wells"), as_of=wat["meta"].get("built")),
            _part("statewide by construction", "available",
                  "; ".join(wat["meta"].get("statewide_by_construction") or []) or "none listed")]


def _infrastructure(c: str) -> list[dict]:
    ly = _layers()
    return [_part("statewide layers read at a tract's point", "available" if ly else "unavailable",
                  f"{plural(len(ly), 'layer')} held: " + ", ".join(x["layer"] for x in ly), layers=ly),
            _part("transmission, substations and pipelines", "unavailable", LIVE_NOT_HELD)]


PARTS = {"parcel maps": _parcel, "mineral data": _mineral, "clerk indexes": _clerk, "document images": _images,
         "title research": _title, "water evidence": _water_parts, "infrastructure data": _infrastructure}


def county(name: str) -> dict | None:
    """One county's seven kinds, each with its status and the parts it is made of; None for a name that is not a
    Texas county."""
    hit = next((x for x in counties() if x["county"].lower() == str(name or "").strip().lower()), None)
    if hit is None:
        return None
    c = hit["county"].lower()
    cats = {}
    for k in CATEGORIES:
        parts = PARTS[k](c)
        cats[k] = {"status": _status(parts), "parts": parts,
                   "detail": "; ".join(p["detail"] for p in parts if p["status"] != "unavailable")
                   or parts[0]["detail"]}
    return {"county": hit["county"], "fips": hit["fips"], "categories": cats, "note": NOTE}


def statewide() -> dict:
    """Every county with each kind's status, and how many counties hold each kind at each status."""
    if "statewide" not in _cache:
        rows, totals = [], {k: {} for k in CATEGORIES}
        for x in counties():
            one = county(x["county"]) or {}
            st = {k: one["categories"][k]["status"] for k in CATEGORIES}
            for k, s in st.items():
                totals[k][s] = totals[k].get(s, 0) + 1
            rows.append({"county": x["county"], "fips": x["fips"], "status": st})
        _cache["statewide"] = {"categories": list(CATEGORIES), "counties": rows, "totals": totals, "note": NOTE,
                               "water_store_built": _water()["meta"].get("built")}
    return _cache["statewide"]
