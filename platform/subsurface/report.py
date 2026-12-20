"""The property's subsurface report and its exports, each built from the scene alone.

Every figure in a report is the scene's own, with its basis; the open questions are the ones the scene's records
raise (two records of one well disagreeing, a well under the land the county research does not list, an account the
parcel inventory does not hold). Nothing is a title opinion, an engineering design or a reserves estimate.

Exports: the wells table (CSV), the wells' paths in three dimensions (GeoJSON, KML; heights in metres above mean sea
level, as KML's absolute altitude reads them, the GeoJSON's said so in its properties since RFC 7946 reads a height
over the ellipsoid), and each path's model points (CSV), which are construction points and never survey stations.
"""

from __future__ import annotations

import csv
import html as _html
import io
import json
import math

from . import geodesy, units

M_PER_FT = units.M_PER_FT


def _fmt(v, unit: str = "", nd: int = 0) -> str:
    if v is None:
        return "not on file"
    if isinstance(v, (int, float)):
        return f"{v:,.{nd}f}{(' ' + unit) if unit else ''}"
    return str(v)


def questions(sc: dict) -> list[str]:
    out = []
    p = sc.get("property") or {}
    for a in p.get("accounts") or []:
        if a.get("in_parcel_inventory") is False:
            out.append(
                f"Appraisal account {a['account']} is in the dossier's scope but not in the statewide parcel "
                f"inventory held here: confirm it with the appraisal district."
            )
    ac = p.get("acreage") or {}
    if ac.get("drawn_minus_roll"):
        out.append(
            f"The parcel layer draws {ac['drawn_acres_distinct'][0]:,.1f} acres and the roll's accounts total "
            f"{ac['roll_acres_total']:,.1f}: a {abs(ac['drawn_minus_roll']):,.1f}-acre difference a survey "
            f"resolves, not this report."
        )
    for b in sc.get("boundaries") or []:
        if b.get("kind") == "survey":
            out.append(
                f"The General Land Office's survey drawing holds {b['acres']:,.1f} acres: a third figure beside "
                f"the parcel layer's and the roll's."
            )
    missing = [
        w
        for w in sc["wells"]
        if not w["relation"].get("in_dossier")
        and (w["relation"].get("path_under_property_plan_ft") or 0) > 0
        and w["class"] in ("A", "B")
    ]
    if missing and p.get("dossier"):
        both = [w for w in missing if (w["relation"].get("rrc_line") or {}).get("under_property_plan_ft", 0) > 0]
        out.append(
            f"{len(missing)} drilled well{'s' if len(missing) != 1 else ''} pass under the property on the "
            f"wells store's positions ({len(both)} also on the Commission's drawn lines) that the dossier's "
            f"Commission list ({(p['dossier'].get('rrc') or {}).get('retrieved') or 'undated'}) does not name: "
            + ", ".join(w["api"] for w in missing[:10])
            + ("…" if len(missing) > 10 else "")
            + "."
        )
    odd = [
        w
        for w in sc["wells"]
        if w["relation"].get("dossier_on_tract")
        and not w["relation"].get("surface_on_property")
        and not (w["relation"].get("path_under_property_plan_ft") or 0) > 0
    ]
    if odd:
        out.append(
            "The dossier lists as on the tract " + ", ".join(w["api"] for w in odd) + ", whose surface "
            "location, bottom-hole spot and drawn line all lie off it here: ask the Commission which record "
            "the map's symbol reads."
        )
    if not sc["counts"].get("class_a"):
        out.append(
            "No directional survey is held for any well: the survey filed with each completion packet "
            "(W-2 attachments, at the Commission's completion records) would make a path class A."
        )
    near = [w for w in sc["wells"] if (w.get("landing") or {}).get("near_boundary")]
    if near:
        out.append(
            f"{len(near)} landing{'s' if len(near) != 1 else ''} lie within the formation surfaces' own error "
            f"of a boundary: a log of the well, or the operator's completion report, settles the bench."
        )
    out.append(
        "Who holds the minerals and the leases under the land is a records question: the instruments in the "
        "county research and a title examiner's opinion answer it; a well under the land does not."
    )
    return out


def facts(sc: dict) -> dict:
    p = sc.get("property") or {}
    wells = sc["wells"]
    under = [w for w in wells if (w["relation"].get("path_under_property_plan_ft") or 0) > 0]
    rows = []
    for w in wells:
        prod = w.get("production") or {}
        rows.append(
            {
                "api": w["api"],
                "class": w["class"],
                "horizontal": w["horizontal"],
                "status": w["status"],
                "completed": w["dates"].get("completed"),
                "permit_issued": w["dates"].get("permit_issued"),
                "first_production": w["dates"].get("first_production"),
                "total_depth_ft": w["depths"].get("total_depth_ft"),
                "lateral_ft": w["depths"].get("lateral_ft"),
                "landing_unit": (w.get("landing") or {}).get("unit"),
                "landing_near_boundary": bool((w.get("landing") or {}).get("near_boundary")),
                "under_property_ft": w["relation"].get("path_under_property_plan_ft"),
                "surface_on_property": w["relation"].get("surface_on_property"),
                "cum_oil_bbl": (prod.get("cumulative") or {}).get("oil_bbl"),
                "cum_gas_mcf": (prod.get("cumulative") or {}).get("gas_mcf"),
                "production_basis": prod.get("basis"),
                "frac_water_gal": ((w.get("completion") or {}).get("frac") or {}).get("base_water_gal"),
            }
        )
    surf = (sc.get("formations") or {}).get("surfaces") or {}
    return {
        "title": ((p.get("dossier") or {}).get("title")) or "Subsurface scene",
        "pid": p.get("pid"),
        "built": sc["built"],
        "store": sc["store"],
        "acreage": p.get("acreage"),
        "accounts": p.get("accounts"),
        "boundaries": [
            {"kind": b["kind"], "acres": b["acres"], "source": b.get("source"), "read": b.get("read")}
            for b in sc.get("boundaries") or []
        ],
        "counts": sc["counts"],
        "under_property": len(under),
        "wells": rows,
        "formations": {
            u: {
                "picks": s["picks"],
                "mae_ft": (s.get("cross_validation") or {}).get("mae_ft"),
                "set_aside": len(s.get("set_aside") or []),
            }
            for u, s in surf.items()
        },
        "water_wells": (sc.get("water") or {}).get("count"),
        "questions": questions(sc),
        "limitations": sc.get("limitations"),
    }


def markdown(sc: dict) -> str:
    f = facts(sc)
    L = [
        f"# {f['title']}",
        "",
        f"Subsurface intelligence report, built {f['built']} from the wells store "
        f"{f['store'].get('store')} (production to {f['store'].get('production_latest_month')}).",
        "",
    ]
    ac = f.get("acreage") or {}
    L += ["## The land", ""]
    for b in f["boundaries"]:
        L.append(
            f"- {b['kind'].title()} polygon: {b['acres']:,.1f} acres ({b['source']}, read {b.get('read') or 'undated'})"
        )
    if ac.get("roll_acres_total") is not None:
        L.append(
            f"- Appraisal roll: {ac['roll_acres_total']:,.2f} acres over {ac['roll_accounts']} accounts; the parcel "
            f"layer draws {', '.join(f'{v:,.1f}' for v in ac.get('drawn_acres_distinct') or [])} acres"
        )
    c = f["counts"]
    L += [
        "",
        "## The wells",
        "",
        f"{c['wells']} well bores within {sc['radius_mi']:g} miles: {c['horizontal']} horizontal; "
        f"{f['under_property']} with a path under the property; {c['surface_on_property']} with a surface location "
        f"on it. By geometry class: " + ", ".join(f"{k} {v}" for k, v in sorted(c["by_class"].items())) + ".",
        "",
        "| API | Class | Status | Completed | Lateral ft | Landing | Under ft | Cum oil bbl | Basis |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(f["wells"], key=lambda r: -(r["under_property_ft"] or 0))[:60]:
        L.append(
            f"| {r['api']} | {r['class']} | {r['status']} | {r['completed'] or '—'} | {_fmt(r['lateral_ft'])} | "
            f"{(r['landing_unit'] or '—') + (' (near a boundary)' if r['landing_near_boundary'] else '')} | "
            f"{_fmt(r['under_property_ft'])} | {_fmt(r['cum_oil_bbl'])} | {r['production_basis'] or '—'} |"
        )
    L += ["", "## The formations", "", "Tops as operators filed them, interpolated where enough picks lie:", ""]
    for u, s in f["formations"].items():
        L.append(
            f"- {u}: {s['picks']} picks, leave-one-out mean error {_fmt(s['mae_ft'], 'ft')}, "
            f"{s['set_aside']} set aside"
        )
    L += ["", "## Open questions", ""] + [f"- {q}" for q in f["questions"]]
    L += ["", "## Limitations", ""] + [f"- {q}" for q in f["limitations"] or []]
    L += [
        "",
        "_Research and screening only: not a title opinion, an engineering design, a reserves estimate or "
        "anti-collision analysis._",
        "",
    ]
    return "\n".join(L)


def html(sc: dict) -> str:
    f = facts(sc)
    e = _html.escape
    rows = "".join(
        f"<tr><td>{e(r['api'])}</td><td class=c{e(r['class'])}>{e(r['class'])}</td><td>{e(r['status'])}</td>"
        f"<td>{e(r['completed'] or '—')}</td><td class=n>{e(_fmt(r['lateral_ft']))}</td>"
        f"<td>{e((r['landing_unit'] or '—') + (' *' if r['landing_near_boundary'] else ''))}</td>"
        f"<td class=n>{e(_fmt(r['under_property_ft']))}</td><td class=n>{e(_fmt(r['cum_oil_bbl']))}</td>"
        f"<td>{e(r['production_basis'] or '—')}</td></tr>"
        for r in sorted(f["wells"], key=lambda r: -(r["under_property_ft"] or 0))
    )
    lands = "".join(
        f"<li>{e(b['kind'].title())} polygon: <b>{b['acres']:,.1f} acres</b> — {e(b['source'] or '')}</li>"
        for b in f["boundaries"]
    )
    ac = f.get("acreage") or {}
    if ac.get("roll_acres_total") is not None:
        lands += (
            f"<li>Appraisal roll: <b>{ac['roll_acres_total']:,.2f} acres</b> over {ac['roll_accounts']} accounts; "
            f"parcel layer drawing {e(', '.join(f'{v:,.1f}' for v in ac.get('drawn_acres_distinct') or []))} acres</li>"
        )
    forms = "".join(
        f"<li>{e(u)}: {s['picks']} picks, leave-one-out mean error {e(_fmt(s['mae_ft'], 'ft'))}</li>"
        for u, s in f["formations"].items()
    )
    qs = "".join(f"<li>{e(q)}</li>" for q in f["questions"])
    lim = "".join(f"<li>{e(q)}</li>" for q in f["limitations"] or [])
    c = f["counts"]
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<title>{e(f["title"])} — subsurface report</title>
<style>
body{{font:14px/1.5 "IBM Plex Sans",system-ui,sans-serif;color:#1d232b;
max-width:1100px;margin:32px auto;padding:0 20px}}
h1{{font-size:22px;margin:0 0 4px}}
h2{{font-size:16px;margin:28px 0 8px;border-bottom:1px solid #d5dae0;padding-bottom:4px}}
.meta{{color:#5b6672;font-size:12.5px}} table{{border-collapse:collapse;width:100%;font-size:12.5px}}
th,td{{border-bottom:1px solid #e3e7eb;padding:4px 6px;text-align:left}} th{{background:#f3f5f7}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}} .cA{{color:#0a7d33}} .cB{{color:#9a6a00}}
.cC{{color:#7a7a7a}} .cD{{color:#6040b0}} .note{{color:#5b6672;font-size:12px}}
</style></head><body>
<h1>{e(f["title"])}</h1>
<div class=meta>Subsurface intelligence report · built {e(f["built"])} ·
wells store {e(str(f["store"].get("store")))},
production to {e(str(f["store"].get("production_latest_month")))}</div>
<h2>The land</h2><ul>{lands}</ul>
<h2>The wells</h2>
<p>{c["wells"]} well bores within {sc["radius_mi"]:g} miles: {c["horizontal"]} horizontal; {f["under_property"]} with a
path under the property; {c["surface_on_property"]} with a surface location on it. Geometry classes:
{e(", ".join(f"{k} {v}" for k, v in sorted(c["by_class"].items())))}
(A surveyed, B approximate, C limited, D planned).</p>
<table><tr><th>API</th><th>Class</th><th>Status</th><th>Completed</th><th>Lateral ft</th><th>Landing</th>
<th>Under property ft</th><th>Cum oil bbl</th><th>Production basis</th></tr>{rows}</table>
<p class=note>* within the formation surfaces' own error of a boundary. Footage under the property is measured on the
constructed path in plan: a research figure, not a production allocation.</p>
<h2>The formations</h2><ul>{forms}</ul>
<h2>Open questions</h2><ul>{qs}</ul>
<h2>Limitations</h2><ul>{lim}</ul>
<p class=note>Research and screening only: not a title opinion, an engineering design, a reserves estimate or
anti-collision analysis. Operator, lease and well names are not shown.</p>
</body></html>"""


def wells_csv(sc: dict) -> str:
    f = facts(sc)
    buf = io.StringIO()
    cols = list(f["wells"][0].keys()) if f["wells"] else ["api"]
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for r in f["wells"]:
        w.writerow(r)
    return buf.getvalue()


def _geo(frame: geodesy.Frame, p) -> list[float]:
    lon, lat = frame.to_geo(p[0], p[1])
    return [round(lon, 7), round(lat, 7), round(p[2] * M_PER_FT, 2)]


def _frame(sc: dict) -> geodesy.Frame:
    return geodesy.Frame(sc["frame"]["lat0"], sc["frame"]["lon0"])


def geojson(sc: dict) -> dict:
    fr = _frame(sc)
    feats = []
    for b in sc.get("boundaries") or []:
        feats.append(
            {
                "type": "Feature",
                "properties": {"kind": f"{b['kind']} polygon", "acres": b["acres"], "source": b.get("source")},
                "geometry": {"type": "Polygon", "coordinates": b["rings_wgs84"]},
            }
        )
    for w in sc["wells"]:
        props = {
            "api": w["api"],
            "class": w["class"],
            "construction": w["construction"],
            "status": w["status"],
            "z": "metres above mean sea level (not the ellipsoid height RFC 7946 describes)",
        }
        if len(w["path"]) >= 2:
            geom = {"type": "LineString", "coordinates": [_geo(fr, p) for p in w["path"]]}
        elif w.get("surface"):
            geom = {"type": "Point", "coordinates": [w["surface"]["lon"], w["surface"]["lat"]]}
        else:
            continue
        feats.append({"type": "Feature", "properties": props, "geometry": geom})
    return {
        "type": "FeatureCollection",
        "features": feats,
        "properties": {"built": sc["built"], "classes": "A surveyed, B approximate, C limited, D planned"},
    }


def kml(sc: dict) -> str:
    fr = _frame(sc)
    e = _html.escape
    style = {"A": "ff33aa33", "B": "ff00b4ff", "C": "ff999999", "D": "ffcc66aa"}
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
        "<name>Subsurface scene</name>",
    ]
    for k, c in style.items():
        out.append(f'<Style id="c{k}"><LineStyle><color>{c}</color><width>2</width></LineStyle></Style>')
    for b in sc.get("boundaries") or []:
        ring = " ".join(f"{x},{y},0" for x, y in b["rings_wgs84"][0])
        out.append(
            f"<Placemark><name>{e(b['kind'])} polygon, {b['acres']:,.1f} ac</name><Polygon><outerBoundaryIs>"
            f"<LinearRing><coordinates>{ring}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>"
        )
    for w in sc["wells"]:
        if len(w["path"]) < 2:
            continue
        coords = " ".join(",".join(str(v) for v in _geo(fr, p)) for p in w["path"])
        out.append(
            f"<Placemark><name>{e(w['api'])} ({w['class']})</name><styleUrl>#c{w['class']}</styleUrl>"
            f"<description>{e(w['construction'])}; {e(w['status'])}</description><LineString>"
            f"<altitudeMode>absolute</altitudeMode><coordinates>{coords}</coordinates></LineString></Placemark>"
        )
    out.append("</Document></kml>")
    return "\n".join(out)


def points_csv(sc: dict) -> str:
    """Each path's model points: construction vertices, never survey stations."""
    fr = _frame(sc)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["api", "class", "point", "md_model_ft", "x_ft", "y_ft", "elevation_ft", "lon", "lat", "basis"])
    for wl in sc["wells"]:
        for k, p in enumerate(wl["path"]):
            lon, lat = fr.to_geo(p[0], p[1])
            md = wl["md"][k] if k < len(wl["md"]) else None
            w.writerow(
                [
                    wl["api"],
                    wl["class"],
                    k,
                    md,
                    round(p[0], 2),
                    round(p[1], 2),
                    round(p[2], 2),
                    round(lon, 7),
                    round(lat, 7),
                    "model point of the constructed path, not a survey station"
                    if wl["class"] != "A"
                    else "survey-derived",
                ]
            )
    return buf.getvalue()
