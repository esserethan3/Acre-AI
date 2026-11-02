"""
encumbrances — Title and Easement Intelligence: the encumbrance layer on a
parcel, from the public corridors first and the recorded documents after.

What sits on a tract before a buyer's deed does: the transmission line's
easement, the pipeline's, the regulatory floodway and the floodplain the
permit governs, the mapped wetlands, a drainage corridor along every
mapped stream, the building line off a road's right-of-way — each drawn on
the parcel's own outline from the public layers the site has already
measured (HIFLD, the RRC, FEMA, the wetlands inventory, USGS NHD, TxDOT and
OpenStreetMap) at a typical width whose basis is stated. Then the recorded
side: the data room's title commitment, read for its Schedule B — a
pipeline easement, a transmission easement, a utility or access easement,
a mineral reservation, restrictive covenants, an oil and gas lease, a lien,
no access — each matched to a mapped corridor of its kind or named as
recorded and not yet located, and each mapped corridor with no exception
read named as one to ask the title company about.

The answer is a GeoJSON layer for the map, a table, and lines the engine
and the memo carry: "encumbered ground 14.6 of 235.7 acres (6%) —
transmission 5.5, pipeline 3.5, floodway 3.0, drainage 2.6 (overlaps
counted once)". Typical widths, the district's outline and public layers:
a survey and the recorded instruments govern, and every answer says so.
"""
from __future__ import annotations
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import geometry                                                    # noqa: E402

SQM_PER_ACRE = 4046.8564224
FT_PER_M = 3.28084
DRAIN_HALF_M = 15.24        # a 50 ft drainage corridor each side of a mapped stream — a typical county drainage easement; the plat's dedication governs
SETBACK_M = 7.62            # a 25 ft building line off a road's right-of-way — a typical county or city minimum; the ordinance governs
EDGE_TOL_M = 3.0            # the boundary this close to the road centreline's nearest reach is the frontage edge
NEAR_M = 200.0              # a mapped reach this near the boundary is named even when it does not cross
KINDS = {
    "transmission": {"label": "Transmission-line easement", "colour": "#b3261e", "source": "HIFLD transmission lines; a typical easement width by voltage", "excludes": True},
    "pipeline": {"label": "Pipeline easement", "colour": "#8a5a12", "source": "Railroad Commission pipelines in service; a 50 ft easement", "excludes": True},
    "floodway": {"label": "Regulatory floodway", "colour": "#1f5560", "source": "FEMA NFHL — no fill, no structures (44 CFR 60.3(d))", "excludes": True},
    "sfha": {"label": "1% annual chance floodplain", "colour": "#1f8fd6", "source": "FEMA NFHL — fill needs a permit and a no-rise; insurance", "excludes": False},
    "wetlands": {"label": "Mapped wetland", "colour": "#1f7a4d", "source": "USFWS wetlands inventory — Section 404", "excludes": True},
    "drainage": {"label": "Drainage corridor along a mapped stream", "colour": "#4c9ac9", "source": "USGS NHD flowline; a 50 ft corridor each side, a typical county drainage easement", "excludes": True},
    "setback": {"label": "Building line off the road right-of-way", "colour": "#7a8791", "source": "TxDOT or OpenStreetMap centreline at the boundary; a typical 25 ft building line", "excludes": False},
}
RECORDED = {   # a data-room title finding → the kind it speaks to (None: the whole tract, not a corridor)
    "pipeline_easement": ("pipeline", "a pipeline easement of record"), "transmission_easement": ("transmission", "a transmission-line easement of record"),
    "easement": (None, "a utility, drainage or access easement of record"), "restrictions": (None, "restrictive covenants or deed restrictions of record"),
    "minerals": (None, "a mineral reservation or severed mineral estate"), "surface_waiver": (None, "a surface-use waiver on the minerals"),
    "og_lease": (None, "an oil and gas lease of record"), "no_access": (None, "no access of record"), "lien": (None, "a lien, judgment or lis pendens"),
    "encroachment": (None, "an encroachment noted"),
}


def _tf_of(rings):
    x0, y0, x1, y1 = geometry.outline.bbox(rings)
    return geometry._tf((x0 + x1) / 2, (y0 + y1) / 2), ((x0 + x1) / 2, (y0 + y1) / 2)


def streams_in(bb: tuple) -> list | None:
    """[(kind, name, path)] for the NHD reaches touching the box; None when the service is out of reach."""
    try:
        import streams_bulk as S
    except ImportError:
        return None
    try:
        return S.pull(bb)
    except (SystemExit, Exception):
        return None


def items_for(g: dict, outline_rings: list, streams: list | None) -> list[dict]:
    """The mapped encumbrances on the outline, each as a polygon in lon/lat with its acres and basis."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    (fwd, inv), _ = _tf_of(outline_rings)
    parcel = geometry._apply(geometry.polygon(outline_rings), fwd)
    out: list[dict] = []

    def add(kind: str, geom, detail: str, **extra):
        if geom is None or geom.is_empty:
            return
        g2 = geom.intersection(parcel)
        if g2.is_empty or g2.area < 20:
            return
        out.append({"kind": kind, "label": KINDS[kind]["label"], "detail": detail, "acres": round(g2.area / SQM_PER_ACRE, 2), "share": round(g2.area / parcel.area, 4) if parcel.area else None,
                    "source": KINDS[kind]["source"], "excludes": KINDS[kind]["excludes"], "rings": geometry._rings_of(geometry._apply(g2.simplify(2.0), inv)), **extra})
    for c in g.get("crossings") or []:
        paths = c.get("path") or []
        if not paths:
            continue
        ln = unary_union([geometry._apply(LineString(p), fwd) for p in paths if len(p) >= 2])
        w = float(c.get("row_m") or 15.24)
        if c.get("kind") == "transmission":
            add("transmission", ln.buffer(w / 2), f"{c.get('kv') or '—'} kV, {c.get('owner') or 'HIFLD'}; {c['crossing_m'] * FT_PER_M:,.0f} ft across the tract at a {w * FT_PER_M:.0f} ft easement", length_ft=round(c["crossing_m"] * FT_PER_M), width_ft=round(w * FT_PER_M))
        else:
            add("pipeline", ln.buffer(w / 2), f"{c.get('commodity') or 'pipeline'}, {c.get('operator') or 'RRC'}{', ' + str(c['diameter_in']) + ' in' if c.get('diameter_in') else ''}; {c['crossing_m'] * FT_PER_M:,.0f} ft across the tract at a {w * FT_PER_M:.0f} ft easement", length_ft=round(c["crossing_m"] * FT_PER_M), width_ft=round(w * FT_PER_M))
    for key in ("floodway", "sfha", "wetlands"):
        c = next((x for x in g.get("constraints") or [] if x["key"] == key), None)
        if not c or not c.get("rings"):
            continue
        polys = [geometry._apply(geometry.polygon(r), fwd) for r in c["rings"] if geometry.polygon(r) is not None]
        if key == "sfha":
            fw = next((x for x in g.get("constraints") or [] if x["key"] == "floodway"), None)
            fwp = [geometry._apply(geometry.polygon(r), fwd) for r in (fw or {}).get("rings") or [] if geometry.polygon(r) is not None]
            geom = unary_union(polys).difference(unary_union(fwp)) if fwp else unary_union(polys)
            add("sfha", geom, "the 1% floodplain outside the floodway — fill needs the permit and a no-rise")
        else:
            add(key, unary_union(polys), c.get("basis") or "")
    if streams:
        for kind, name, path in streams:
            if len(path) < 2:
                continue
            ln = geometry._apply(LineString(path), fwd)
            if not ln.intersects(parcel):
                continue
            x = ln.intersection(parcel)
            add("drainage", x.buffer(DRAIN_HALF_M), f"{name or 'an unnamed reach'} ({kind}); {x.length * FT_PER_M:,.0f} ft across the tract; a 50 ft corridor each side", length_ft=round(x.length * FT_PER_M), stream=name, stream_kind=kind)
    for f in g.get("frontage") or []:
        lines = f.get("lines") or []
        if not lines:
            continue
        ln = unary_union([geometry._apply(LineString(p), fwd) for p in lines if len(p) >= 2])
        # the building line runs off the right-of-way line, which is the tract's own boundary along the road: the boundary within reach of the centreline, buffered inward
        edge = parcel.boundary.intersection(ln.buffer(ln.distance(parcel) + EDGE_TOL_M))
        strip = edge.buffer(SETBACK_M) if edge.length >= 30 else ln.buffer(SETBACK_M)
        add("setback", strip, f"{f.get('name') or 'the road'}: {f.get('ft', 0):,} ft of frontage; a 25 ft building line inside the boundary", length_ft=f.get("ft"))
    order = ["transmission", "pipeline", "floodway", "sfha", "wetlands", "drainage", "setback"]
    out.sort(key=lambda i: (order.index(i["kind"]), -i["acres"]))
    return out


def recorded_for(docs: list[dict], items: list[dict]) -> list[dict]:
    """The title commitment's exceptions matched to the mapped corridors, and the mapped corridors with no exception read."""
    out = []
    titles = [d for d in docs or [] if d.get("kind") == "title"]
    mapped = {i["kind"] for i in items}
    seen = set()
    for d in titles:
        for f in d.get("findings") or []:
            if f["key"] not in RECORDED or f["key"] in seen:
                continue
            seen.add(f["key"])
            kind, label = RECORDED[f["key"]]
            if kind is None:
                status = "recorded — on the whole tract; the survey and the instrument say where" if f["key"] in ("easement", "no_access", "encroachment") else "recorded — a condition of the tract, not a corridor"
            elif kind in mapped:
                status = f"recorded and mapped — the {KINDS[kind]['label'].lower()} drawn"
            else:
                status = "recorded, not mapped — locate it on the survey; no public corridor of that kind crosses the outline"
            out.append({"key": f["key"], "label": label, "severity": f["severity"], "count": f.get("count", 1), "status": status, "kind": kind, "document": d.get("name")})
    if titles:
        for kind in ("transmission", "pipeline"):
            if kind in mapped and not any(r["kind"] == kind for r in out):
                out.append({"key": f"unrecorded_{kind}", "label": f"{KINDS[kind]['label']} mapped, no exception read in the commitment", "severity": "material", "count": 1,
                            "status": "mapped, not read in the commitment — ask the title company for the instrument, or the line stands on a prescriptive claim", "kind": kind, "document": titles[-1].get("name")})
    return out


def build(county: str, apn: str, g: dict | None, docs: list[dict] | None, outline_rings: list | None, root: str | None = None, fetch: bool = True) -> dict | None:
    """The layer for the parcel; None without a complete measurement and an outline. The streams are fetched once and cached."""
    if not g or not g.get("complete") or not outline_rings:
        return None
    p = geometry.paths(county, apn, root)[:-5] + ".streams.json"
    streams = None
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            streams = json.load(fh).get("streams")
    elif fetch:
        x0, y0, x1, y1 = geometry.outline.bbox(outline_rings)
        streams = streams_in((x0 - 0.002, y0 - 0.002, x1 + 0.002, y1 + 0.002))
        if streams is not None:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p + ".tmp", "w", encoding="utf-8") as fh:
                json.dump({"streams": streams, "fetched": time.strftime("%Y-%m-%d")}, fh)
            os.replace(p + ".tmp", p)
    items = items_for(g, outline_rings, streams)
    rec = recorded_for(docs or [], items)
    (fwd, inv), _ = _tf_of(outline_rings)
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    parcel = geometry._apply(geometry.polygon(outline_rings), fwd)
    nearest = None
    if streams and not any(i["kind"] == "drainage" for i in items):
        best = None
        for kind, name, path in streams:
            if len(path) < 2:
                continue
            d = geometry._apply(LineString(path), fwd).distance(parcel)
            if best is None or d < best[0]:
                best = (d, kind, name)
        if best and best[0] <= NEAR_M:
            nearest = {"kind": best[1], "name": best[2] or "", "ft": round(best[0] * FT_PER_M)}
    polys = [geometry._apply(geometry.polygon(r), fwd) for i in items if i["excludes"] for r in i["rings"] if geometry.polygon(r) is not None]
    enc = unary_union(polys) if polys else None
    enc_acres = round(enc.area / SQM_PER_ACRE, 2) if enc is not None else 0.0
    by_kind: dict = {}
    for i in items:
        by_kind[i["kind"]] = round(by_kind.get(i["kind"], 0.0) + i["acres"], 2)
    return {"county": county, "apn": apn, "items": items, "recorded": rec, "by_kind": by_kind, "encumbered_acres": enc_acres,
            "encumbered_share": round(enc.area / parcel.area, 4) if enc is not None and parcel.area else 0.0, "gross_acres": round(parcel.area / SQM_PER_ACRE, 2),
            "nearest_stream": nearest, "streams_read": streams is not None, "title_read": any(d.get("kind") == "title" for d in docs or []), "built": time.strftime("%Y-%m-%d"),
            "notes": ["Typical widths on public layers and the district's outline: the recorded instruments, the survey and the jurisdiction's ordinance govern; a setback is a rule, not an easement, and the floodplain is a permit, not a bar.",
                      "The title side reads the data room's commitment for its exceptions; an exception the reader did not catch is not absent, and a corridor with no exception read is a question for the title company."]}


def summary(e: dict) -> dict:
    return {k: v for k, v in e.items() if k != "items"} | {"items": [{k: v for k, v in i.items() if k != "rings"} for i in e.get("items") or []]}


def features(e: dict) -> dict:
    return {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {k: v for k, v in i.items() if k != "rings"} | {"colour": KINDS[i["kind"]]["colour"]},
                                                        "geometry": {"type": "MultiPolygon", "coordinates": i["rings"]}} for i in e.get("items") or []]}


def facts(e: dict) -> list[str]:
    if not e:
        return []
    out = []
    bk = e.get("by_kind") or {}
    parts = ", ".join(f"{KINDS[k]['label'].lower()} {v:,.1f}" for k, v in bk.items() if KINDS[k]["excludes"] and v)
    out.append(f"encumbered ground {e['encumbered_acres']:,.1f} of {e['gross_acres']:,.1f} acres ({e['encumbered_share'] * 100:.0f}%)" + (f" — {parts} (overlaps counted once)" if parts else " — no mapped corridor, floodway or wetland on the outline"))
    if bk.get("sfha"):
        out.append(f"{bk['sfha']:,.1f} acres more in the 1% floodplain outside the floodway — a permit and a no-rise, not a bar")
    if bk.get("setback"):
        out.append(f"{bk['setback']:,.1f} acres inside a typical 25 ft building line along the road frontage")
    if not e.get("streams_read"):
        out.append("streams not read on this look (the NHD service did not answer) — no drainage corridor drawn")
    ns = e.get("nearest_stream")
    if ns:
        out.append(f"no mapped stream crosses the tract; the nearest, {ns.get('name') or 'an unnamed reach'} ({ns.get('kind')}), runs {ns['ft']:,} ft off the boundary — a riparian line is a survey question, and a navigable stream's bed is the State's")
    for r in e.get("recorded") or []:
        out.append(f"title: {r['label']} — {r['status']}")
    return out


def overlay(e: dict | None) -> dict:
    if not e:
        return {}
    unmatched = [r["label"] for r in e.get("recorded") or [] if "not mapped" in r["status"] or "not read" in r["status"]]
    return {"encumbrance.acres": e.get("encumbered_acres"), "encumbrance.share": e.get("encumbered_share"),
            "encumbrance.kinds": [KINDS[k]["label"].lower() for k, v in (e.get("by_kind") or {}).items() if v and KINDS[k]["excludes"]],
            "encumbrance.unmatched": unmatched, "encumbrance.title_read": bool(e.get("title_read"))}
