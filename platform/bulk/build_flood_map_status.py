#!/usr/bin/env python3
"""
build_flood_map_status — where FEMA's flood maps for Texas stand: the effective FIRM panels and their dates, and the
preliminary and pending maps FEMA has issued but not yet put into effect, from the National Flood Hazard Layer:

    python3 platform/bulk/build_flood_map_status.py

    data/water/flood_map_status.json   {"meta": …,
                                        "panel_columns": […], "panels": [{"p": […], "rings": […]}, …],
                                        "preliminary_columns": […], "preliminary": [{"p": […], "rings": […]}, …],
                                        "pending_columns": […], "pending": [{"p": […], "rings": […]}, …],
                                        "new_panel_columns": […], "new_panels": [{"p": […], "rings": […]}, …]}

WHAT IS READ, filtered to Texas maps (DFIRM ids 48…):
- the NFHL's FIRM Panels (public/NFHL layer 3): each effective panel's number, its map (DFIRM id), its type (countywide
  or community based, printed or not), its effective date and scale, and the reason FEMA gives for a panel not printed;
- the Preliminary Data Availability (PrelimPending/Prelim_NFHL layer 0): each area where FEMA has issued preliminary
  maps, with the date it issued them, and the Preliminary FIRM Panels (layer 3) issued with them;
- the Pending Data Availability (PrelimPending/Pending_NFHL layer 0): each area where final maps are pending, with the
  date they take effect, and the Pending FIRM Panels (layer 3).

A NEW PANEL. A preliminary or pending map lists every panel of its map, the unrevised ones with the date they already
took effect. A new panel is one issued with the map and not already effective under its number: for a preliminary map,
one carrying the issue date and no effective date; for a pending map, one carrying the map's effective date. Each keeps
the effective panel it would replace, where one holds its number with an earlier letter.

WHERE FEMA'S LAYERS LAG. A preliminary or pending map can stay listed after it took effect. A map is said to be in effect
when every new panel it lists is already in the effective layer under its number; the reader says nothing of it then, and
meta lists it. On 2026-11-07 the preliminary maps for Johnson County (48251C, issued 2021-09-24) and Somervell County
(48425C, 2021-10-25) were in effect since 2023-09-21, and the pending maps for Caldwell and Freestone counties (48055C,
48161C, 2026-06-10) and San Augustine County (48405C, 2026-07-21) were in effect on their dates. A preliminary map for
which FEMA has since issued pending maps of the same DFIRM is at the pending stage, and its pending maps speak for it
(Trinity's and Panola's on 2026-11-07); only an open preliminary map keeps its new panels. A preliminary map whose
panels the layer does not list is kept as no_panels while no effective panel of its DFIRM is dated after its issue, so
none of it can have taken effect (Tarrant's and Dallas's physical map revisions, issued 2020-11-13, whose maps' latest
panels date from 2019-03-21), and as unclear, and not said, once one is.

WHAT IT IS NOT. A panel says which FIRM is in effect and since when, not the flood zone on a parcel (the flood zones line
reads that). A preliminary map is FEMA's proposed revision, not final and not in effect; a pending map is final and takes
effect on its date. The NFHL holds digital maps only: a place with no panel may have paper maps, or none.

A COUNTY'S MAP. FEMA's panels lie on one statewide grid, and a panel at a county line reaches into the next county (2,851
of the 5,445 hold a point another map's panel also holds), so a panel is never placed by where it lies: each map's county
is kept, and the reader names only the parcel's county's maps.

Each map's county is the one its countywide DFIRM id names (48 and the county's FIPS code), or, for a community-based
map, the county FEMA's NFIP Community Status Book gives its community (data/water/nfip_communities.json). Positions are
the service's own, in WGS84, eight decimals (positions.keep). Counts must meet the service's own, or nothing is written.
Queries follow the network rule (arcgis_pull.query).
"""
from __future__ import annotations

import collections
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import in_texas, query                            # noqa: E402
from positions import keep                                         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "flood_map_status.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
COMMUNITIES = os.path.join(ROOT, "data", "water", "nfip_communities.json")
HAZARDS = "https://hazards.fema.gov/arcgis/rest/services"
PANELS = HAZARDS + "/public/NFHL/MapServer/3"
PRELIM_AREAS = HAZARDS + "/PrelimPending/Prelim_NFHL/MapServer/0"
PRELIM_PANELS = HAZARDS + "/PrelimPending/Prelim_NFHL/MapServer/3"
PENDING_AREAS = HAZARDS + "/PrelimPending/Pending_NFHL/MapServer/0"
PENDING_PANELS = HAZARDS + "/PrelimPending/Pending_NFHL/MapServer/3"
WHERE = "DFIRM_ID LIKE '48%'"
PANEL_FIELDS = "OBJECTID,DFIRM_ID,FIRM_PAN,PANEL_TYP,EFF_DATE,PRE_DATE,SCALE,PNP_REASON"
PANEL_TYPES = ("Countywide, Panel Printed", "Countywide, Not Printed", "Community Based, Panel Printed",
               "Community Based, Not Printed")
NO_REASON = ("", "NP", "NULL")             # FEMA's blanks and its bare code for "not printed": no reason given
PANEL_COLUMNS = ["panel", "dfirm", "type", "effective", "scale", "not_printed_reason"]
PRELIM_COLUMNS = ["dfirm", "code", "issued", "state", "new_panels", "in_effect"]
PENDING_COLUMNS = ["dfirm", "effective", "state", "new_panels"]
NEW_PANEL_COLUMNS = ["panel", "dfirm", "stage", "date", "replaces"]
NO_DATE_MS = 253_000_000_000_000          # FEMA's 9999-12-31 placeholder and anything past it
COUNTYWIDE = re.compile(r"^48(\d{3})C$")
COMMUNITY = re.compile(r"^48\d{4}$")


def _day(ms) -> str | None:
    if not isinstance(ms, (int, float)) or ms >= NO_DATE_MS:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def _clean(v) -> str | None:
    s = " ".join(str(v).split()) if v is not None else ""
    return s or None


def fetch(layer: str, fields: str, page: int = 1000) -> list[dict]:
    n = int(query(layer, {"where": WHERE, "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(layer, {"where": WHERE, "outFields": fields, "returnGeometry": "true", "outSR": "4326",
                          "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": page, "f": "json"})
        got = d.get("features") or []
        if not got:
            raise RuntimeError(f"{layer}: stopped at {len(out):,} of the {n:,} it counts; nothing is written")
        out.extend(got)
    if len(out) != n:
        raise RuntimeError(f"{layer}: {len(out):,} read against the {n:,} it counts; nothing is written")
    return out


def rings(f: dict, what: str) -> list:
    rs = [[[keep(x), keep(y)] for x, y in r] for r in (f.get("geometry") or {}).get("rings") or []]
    if not rs or not all(in_texas(p[1], p[0]) for r in rs for p in r):
        raise RuntimeError(f"{what}: no area, or a vertex outside Texas; nothing is written")
    return rs


def panel_type(a: dict) -> str:
    typ = _clean(a.get("PANEL_TYP"))
    if typ not in PANEL_TYPES:
        raise RuntimeError(f"panel {a.get('FIRM_PAN')}: type {typ!r} is not one of {PANEL_TYPES}; nothing is written")
    return typ


def reason(a: dict) -> str | None:
    r = _clean(a.get("PNP_REASON"))
    return None if r is None or r.upper() in NO_REASON else r


def community_name(name) -> str | None:
    """The Community Status Book's 'EL PASO, CITY OF' as 'City of El Paso', 'LIVE OAK COUNTY' as 'Live Oak County'."""
    s = " ".join(str(name or "").split())
    m = re.match(r"^(.*), (CITY|TOWN|VILLAGE) OF$", s, flags=re.I)
    if m:
        s = f"{m.group(2)} of {m.group(1)}"

    def word(w: str) -> str:
        if w.lower() == "of":
            return "of"
        return "Mc" + w[2:].capitalize() if w.lower().startswith("mc") and len(w) > 2 else w.capitalize()
    return " ".join(word(w) for w in s.split()) or None


def map_counties(dfirms, county_names: dict, communities: dict) -> dict:
    """DFIRM id -> (county name, kind, community name): a countywide map's county from its FIPS code, a community-based
    map's county and community from the Community Status Book, the county spelled as the county boundaries spell it;
    (None, "unknown", None) for a map neither names."""
    spelled = {n.lower(): n for n in county_names.values()}
    out = {}
    for d in dfirms:
        m = COUNTYWIDE.match(d or "")
        if m:
            out[d] = (county_names.get("48" + m.group(1)), "countywide", None)
        elif COMMUNITY.match(d or ""):
            c = communities.get(d) or {}
            name = re.sub(r"\s+county$", "", " ".join(str(c.get("county") or "").split()), flags=re.I)
            out[d] = (spelled.get(name.lower()), "community", community_name(c.get("name")))
        else:
            out[d] = (None, "unknown", None)
    return out


def _load_names() -> tuple[dict, dict]:
    with open(COUNTIES, encoding="utf-8") as fh:
        names = {str(f["properties"]["fips"]).zfill(5): f["properties"]["name"] for f in json.load(fh)["features"]}
    communities = {}
    if os.path.exists(COMMUNITIES):
        with open(COMMUNITIES, encoding="utf-8") as fh:
            d = json.load(fh)
        cols = d.get("columns") or []
        communities = {cid: dict(zip(cols, row)) for cid, row in (d.get("communities") or {}).items()}
    return names, communities


def effective_panels(feats: list[dict], read_day: str):
    out, later, numbers = [], [], {}
    for f in feats:
        a = f.get("attributes") or {}
        pan = _clean(a.get("FIRM_PAN"))
        typ = panel_type(a)
        eff = _day(a.get("EFF_DATE"))
        if pan is None or eff is None:
            raise RuntimeError(f"effective panel {pan}: no number or no effective date; nothing is written")
        if pan in numbers:
            raise RuntimeError(f"effective panel {pan}: listed twice; nothing is written")
        if eff > read_day:
            later.append({"panel": pan, "effective": eff})
        numbers[pan] = eff
        out.append({"p": [pan, _clean(a.get("DFIRM_ID")), typ, eff, _clean(a.get("SCALE")), reason(a)],
                    "rings": rings(f, f"panel {pan}")})
    return out, later, numbers


def _replaces(pan: str, effective: dict) -> str | None:
    """The effective panel under the same number with an earlier letter, or None."""
    olds = [p for p in effective if p[:-1] == pan[:-1] and p[-1] < pan[-1]]
    return max(olds, key=lambda p: p[-1]) if olds else None


def preliminary(areas: list[dict], panels: list[dict], effective: dict, pending_by_dfirm: dict, latest_by_dfirm: dict):
    """(area rows, new panel rows, meta rows): each area's state is open, pending (FEMA has since issued pending maps of
    the DFIRM), in_effect (every new panel it lists is already effective), no_panels (the layer lists none, and no
    effective panel of the DFIRM is dated after the issue, so none of them has taken effect) or unclear (it lists none,
    and some panel of the DFIRM took effect after the issue)."""
    by_uid = collections.defaultdict(list)
    for f in panels:
        a = f.get("attributes") or {}
        by_uid[a.get("PRELM_UID")].append(f)
    rows, new_rows, seen = [], [], {}
    for f in areas:
        a = f.get("attributes") or {}
        dfirm, code, uid = _clean(a.get("DFIRM_ID")), _clean(a.get("PRELM_CODE")), a.get("PRELM_UID")
        issued = _day(a.get("PRELM_ISSUE_DATE"))
        if issued is None:
            raise RuntimeError(f"preliminary map {dfirm}: no issue date; nothing is written")
        new, in_effect = [], set()
        for pf in by_uid.get(uid, []):
            pa = pf.get("attributes") or {}
            panel_type(pa)
            pan = _clean(pa.get("FIRM_PAN"))
            if _day(pa.get("EFF_DATE")) is not None or _day(pa.get("PRE_DATE")) is None:
                continue                                  # an unrevised panel, issued with the map as it stands
            if pan in effective:
                in_effect.add(effective[pan])
                continue
            new.append((pan, pf))
        if not by_uid.get(uid):
            state = "unclear" if (latest_by_dfirm.get(dfirm) or "") > issued else "no_panels"
        elif not new:
            state = "in_effect"
        elif any(p["created"] and p["created"] >= issued for p in pending_by_dfirm.get(dfirm, [])):
            state = "pending"
        else:
            state = "open"
        rows.append({"p": [dfirm, code, issued, state, len(new), sorted(in_effect)[-1] if (in_effect and not new) else None],
                     "rings": rings(f, f"preliminary map {dfirm}")})
        if uid not in seen:
            seen[uid] = {"dfirm": dfirm, "code": code, "issued": issued, "state": state, "new_panels": len(new),
                         "panels_listed": len(by_uid.get(uid, [])),
                         "in_effect_since": sorted(in_effect)[-1] if (in_effect and not new) else None}
            if state == "open":                        # a map at the pending stage: its pending panels speak
                for pan, pf in new:
                    new_rows.append({"p": [pan, dfirm, "preliminary", _day((pf.get("attributes") or {}).get("PRE_DATE")),
                                           _replaces(pan, effective)], "rings": rings(pf, f"preliminary panel {pan}")})
    return rows, new_rows, list(seen.values())


def pending(areas: list[dict], panels: list[dict], effective: dict, read_day: str):
    """(area rows, new panel rows, meta rows): each area's state is pending (its date ahead of the read), in_effect (its
    date passed and every panel it lists is effective under its number) or date_passed (its date passed and the effective
    layer does not yet hold all its panels)."""
    by_uid = collections.defaultdict(list)
    for f in panels:
        a = f.get("attributes") or {}
        by_uid[a.get("PENDING_UID")].append(f)
    rows, new_rows, seen = [], [], {}
    for f in areas:
        a = f.get("attributes") or {}
        dfirm, uid = _clean(a.get("DFIRM_ID")), a.get("PENDING_UID")
        eff = _day(a.get("EFF_DATE"))
        if eff is None:
            raise RuntimeError(f"pending map {dfirm}: no effective date; nothing is written")
        new = []
        for pf in by_uid.get(uid, []):
            pa = pf.get("attributes") or {}
            panel_type(pa)
            pan = _clean(pa.get("FIRM_PAN"))
            if pan not in effective:
                new.append((pan, pf))
        if eff > read_day:
            state = "pending"
        elif not new and by_uid.get(uid):
            state = "in_effect"
        else:
            state = "date_passed"
        rows.append({"p": [dfirm, eff, state, len(new)], "rings": rings(f, f"pending map {dfirm}")})
        if uid not in seen:
            seen[uid] = {"dfirm": dfirm, "effective": eff, "created": _day(a.get("CREATE_DATE")), "state": state,
                         "new_panels": len(new), "panels_listed": len(by_uid.get(uid, []))}
            if state != "in_effect":
                for pan, pf in new:
                    new_rows.append({"p": [pan, dfirm, "pending", eff, _replaces(pan, effective)],
                                     "rings": rings(pf, f"pending panel {pan}")})
    return rows, new_rows, list(seen.values())


def build(out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    day = read_at[:10]
    names, communities = _load_names()
    pans, later, effective = effective_panels(fetch(PANELS, PANEL_FIELDS), day)
    pend_rows, pend_new, pend_meta = pending(
        fetch(PENDING_AREAS, "OBJECTID,DFIRM_ID,EFF_DATE,CREATE_DATE,PENDING_UID"),
        fetch(PENDING_PANELS, PANEL_FIELDS + ",PENDING_UID"), effective, day)
    pending_by_dfirm = collections.defaultdict(list)
    for p in pend_meta:
        if p["state"] != "in_effect":
            pending_by_dfirm[p["dfirm"]].append(p)
    latest: dict = {}
    for p in pans:
        latest[p["p"][1]] = max(latest.get(p["p"][1]) or "", p["p"][3])
    pre_rows, pre_new, pre_meta = preliminary(
        fetch(PRELIM_AREAS, "OBJECTID,DFIRM_ID,PRELM_CODE,PRELM_ISSUE_DATE,CREATE_DATE,PRELM_UID"),
        fetch(PRELIM_PANELS, PANEL_FIELDS + ",PRELM_UID"), effective, pending_by_dfirm, latest)
    dfirms = sorted({p["p"][1] for p in pans} | {p["dfirm"] for p in pre_meta} | {p["dfirm"] for p in pend_meta})
    counties = map_counties(dfirms, names, communities)
    unplaced = sorted(d for d in dfirms if not counties[d][0])
    if unplaced:
        raise RuntimeError(f"maps with no county: {unplaced}; nothing is written")
    maps = {}
    for p in pans:
        d = p["p"][1]
        m = maps.setdefault(d, {"county": counties[d][0], "kind": counties[d][1], "panels": 0, "dates": set()})
        if counties[d][2]:
            m["community"] = counties[d][2]
        m["panels"] += 1
        m["dates"].add(p["p"][3])
    for m in maps.values():
        m["dates"] = sorted(m["dates"])
    for rows in (pre_meta, pend_meta):
        for r in rows:
            r["county"] = counties[r["dfirm"]][0]
    years = collections.Counter(p["p"][3][:4] for p in pans)
    with_map = sorted({m["county"] for m in maps.values()})
    meta = {
        "source": "FEMA — the National Flood Hazard Layer's effective FIRM panels and the preliminary and pending map "
                  "areas and panels, Texas maps (DFIRM 48…)",
        "layers": {"panels": PANELS, "preliminary_areas": PRELIM_AREAS, "preliminary_panels": PRELIM_PANELS,
                   "pending_areas": PENDING_AREAS, "pending_panels": PENDING_PANELS},
        "where": WHERE, "read_at": read_at, "retrieved": day,
        "panels": len(pans), "maps": len(maps),
        "panels_by_type": dict(collections.Counter(p["p"][2] for p in pans).most_common()),
        "panels_by_effective_year": dict(sorted(years.items())),
        "panels_effective_after_the_read": later,
        "counties_with_a_digital_map": len(with_map),
        "maps_by_dfirm": maps,
        "map_counties": {d: {"county": counties[d][0], "kind": counties[d][1], "community": counties[d][2]}
                         for d in dfirms},
        "preliminary": pre_meta,
        "pending": pend_meta,
        "preliminary_in_effect": sorted(p["dfirm"] for p in pre_meta if p["state"] == "in_effect"),
        "pending_in_effect": sorted(p["dfirm"] for p in pend_meta if p["state"] == "in_effect"),
        "note": ("A panel says which FIRM is in effect and since when, not the flood zone on a parcel. A preliminary map "
                 "is FEMA's proposed revision, not final and not in effect; a pending map is final and takes effect on "
                 "its date. The NFHL holds digital maps only: a place with no panel may have paper maps, or none."),
    }
    doc = {"meta": meta, "panel_columns": PANEL_COLUMNS, "panels": sorted(pans, key=lambda p: p["p"][0]),
           "preliminary_columns": PRELIM_COLUMNS, "preliminary": pre_rows, "pending_columns": PENDING_COLUMNS,
           "pending": pend_rows, "new_panel_columns": NEW_PANEL_COLUMNS,
           "new_panels": sorted(pre_new + pend_new, key=lambda p: (p["p"][2], p["p"][0]))}
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out_path)
    return meta


if __name__ == "__main__":
    print("FEMA NFHL flood map status, Texas →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  {m['panels']:,} effective panels on {m['maps']} maps in {m['counties_with_a_digital_map']} counties; "
          f"{len(m['preliminary'])} preliminary maps ({len(m['preliminary_in_effect'])} already in effect), "
          f"{len(m['pending'])} pending ({len(m['pending_in_effect'])} already in effect)")
