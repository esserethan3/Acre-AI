"""The integrated property report: the workspace as a document a landman, an acquisition team or an investor can
review, in Markdown, printable HTML (and PDF, printed from it by the portal's browser), a CSV of the instruments,
the places as GeoJSON and KML, and an Excel workbook of the same figures.

Every figure in it comes from the workspace, with the dates of the records it was read from. It names no party:
the instruments are listed by recording reference, date and kind. Each section says what it could not read.
"""
from __future__ import annotations

import csv
import html
import io
import json
import re

from .provenance import plural


def _n(v, fmt="{:,.1f}") -> str:
    return "unknown" if v is None else fmt.format(v)


def _lens_lines(lz: dict | None) -> list[str]:
    """The oilfield lens as the report's section: each part, each fact with its reach and when its stores were read,
    an absence as an absence, and what the lens is not."""
    if not lz:
        return []
    out = ["## Oilfield water lens", ""]
    if (lz.get("availability") or {}).get("status") not in ("available", "incomplete"):
        return out + [f"Not read: {(lz.get('availability') or {}).get('reason') or 'unavailable'}.", ""]
    out += [f"Read at the tract's centroid. District: {lz.get('district') or 'none'} ({lz.get('district_from')}).",
            ""]
    if (lz.get("basin") or {}).get("label"):
        out += [f"Basin: {lz['basin']['label']}.", ""]
    for p in lz.get("parts") or []:
        out += [f"### {p['title']}", "", p["about"][:1].upper() + p["about"][1:] + ".", ""]
        for f in p["facts"]:
            when = ("" if not f.get("read") else f" (read {f['read']})" if f["read"] == f.get("read_last")
                    else f" (read {f['read']} to {f['read_last']})")
            said = f["text"] if f.get("text") else f"nothing on record — {f.get('silence')}"
            out.append(f"- *{f['reach']}*{when}: {said}")
        out.append("")
    return out + [f"The lens is {lz.get('is_not')}.", ""]


FIGURES = (("land_cost", "Land cost", "$"), ("acquisition_total", "Acquisition total", "$"),
           ("water_development", "Water development", "$"), ("development_total", "Development total", "$"),
           ("financing", "Financing", "$"), ("total_project_cost", "Total project cost", "$"),
           ("cost_per_gross_acre", "Cost per gross acre", "$"), ("cost_per_usable_acre", "Cost per usable acre", "$"),
           ("water_cost_per_acre_foot", "Water cost per acre-foot", "$"),
           ("water_cost_per_thousand_gallons", "Water cost per 1,000 gallons", "$"),
           ("operating_total", "Operating total", "$"), ("net_cash_per_year", "Net cash a year", "$"),
           ("break_even_revenue_per_year", "Break-even revenue a year", "$"),
           ("years_to_recover", "Years to recover", "yr"), ("return_on_investment", "Return on investment", "%"),
           ("net_present_value", "Net present value", "$"), ("internal_rate_of_return", "Internal rate of return", "%"))


def _figure(v, unit: str) -> str:
    if v is None:
        return "needs an input"
    if unit == "$":
        return f"${v:,.0f}" if abs(v) >= 100 else f"${v:,.2f}"
    if unit == "%":
        return f"{v * 100:.1f}%"
    return f"{v:,.1f}"


def _feasibility_lines(fz: dict | None) -> list[str]:
    """The user's scenarios as the report's section: the inputs as entered, each figure by scenario and acreage
    measure, the sensitivity of the base scenario, and every formula used."""
    if not fz or not fz.get("scenarios"):
        return []
    ac, sc = fz["acreage"], fz["scenarios"]
    out = ["## Financial scenarios (the user's assumptions)", "", f"*{fz['never'][:1].upper() + fz['never'][1:]}.*", "",
           f"Acreage: the mapped outline's {_n(ac.get('mapped'))} ac (measured) and the roll's "
           f"{_n(ac.get('appraisal'))} ac (reported)."
           + (f" Water demand: {fz['water_demand_afy']:,.1f} acre-feet a year." if fz.get("water_demand_afy") else ""),
           "", "### Inputs", "", "| Input | " + " | ".join(s["scenario"] for s in sc) + " |",
           "|---" * (len(sc) + 1) + "|"]
    for k, meta in fz["inputs"].items():
        if any(k in s["inputs"] for s in sc):
            out.append(f"| {meta['label']} ({meta['unit']}) | "
                       + " | ".join(f"{s['inputs'][k]['value']:,.2f}".rstrip("0").rstrip(".") if k in s["inputs"]
                                    else "" for s in sc) + " |")
    cols = [(s, m) for s in sc for m in s["by_measure"]]
    out += ["", "### Results", "", "| Figure | " + " | ".join(f"{s['scenario']}, {m} acres" for s, m in cols) + " |",
            "|---" * (len(cols) + 1) + "|"]
    for key, label, unit in FIGURES:
        out.append(f"| {label} | " + " | ".join(_figure(s["by_measure"][m]["figures"].get(key), unit)
                                               for s, m in cols) + " |")
    sens = fz.get("sensitivity") or {}
    if sens.get("rows"):
        what = sens["rows"][0]["measure"].replace("_", " ")
        out += ["", f"### Sensitivity ({sens['scenario']} scenario, {sens['measure']} acres)", "",
                f"| Input moved 10% either way | Swing in the {what} |", "|---|---|"]
        out += [f"| {r['input']} | ${r['swing']:,.0f} |" for r in sens["rows"][:10]]
    return out + ["", "### Formulas", ""] + [f"- {f}" for f in fz["formulas"]] + [""]


def _check_line(c: dict) -> str:
    """A checklist item, ticked when this workspace has verified it, with its tracked state."""
    st = c.get("tracked")
    return f"- [{'x' if st == 'verified' else ' '}] {c['item']} — {c['why']}" + (f" ({st})" if st else "")


def _infra_lines(inf: dict | None) -> list[str]:
    """Infrastructure near the tract: the nearest of each kind, the counts within a radius, the territories at the
    point, and what is not held."""
    if not inf or not inf.get("nearest"):
        return []
    out = ["## Infrastructure near the tract", "", inf["note"][:1].upper() + inf["note"][1:] + ".", "",
           "| Nearest | Name | Miles | Layer retrieved |", "|---|---|---|---|"]
    for n in inf["nearest"]:
        miles = f"{n['distance_mi']:,.2f}" if n["distance_mi"] is not None else f"none within {n['within_mi']}"
        out.append(f"| {n['what']} | {n['name'] or ''} | {miles} | {n['retrieved'] or 'unknown'} |")
    out.append("")
    for w in inf["within"]:
        extra = (f" ({w['mw_ac']:,.1f} MW AC)" if w.get("mw_ac") else "") + (
            f", {w['high_hazard']} of high hazard" if w.get("high_hazard") else "")
        out.append(f"- {w['what'][:1].upper() + w['what'][1:]} within {w['radius_mi']:g} miles: {w['count']}{extra}")
    for t in inf["territories"]:
        out.append(f"- {t['what'][:1].upper() + t['what'][1:]} at the point: {', '.join(t['names']) or 'none'}")
    return out + ["", f"Not held: {inf['not_held']}.", ""]


def markdown(ws: dict) -> str:
    t, o = ws["tabs"], ws["tabs"]["overview"]
    ac, req = o["acreage"], o.get("requirement")
    L = [f"# {ws['title']}", "", f"*{ws['disclaimer']}*", "",
         f"Property id `{ws['uid']}` · {ws['county']} County · built {t['activity']['built']}", "",
         "## Records and their dates", ""]
    snap = t["activity"]["snapshot"]
    if ws.get("kind") == "account":
        L += [f"- Large-tract inventory: roll of {snap.get('inventory roll') or 'unknown'}",
              f"- The archive's document links: as of {snap.get('links') or 'not held'}",
              "- No research dossier: no register, no located instruments, no review", ""]
    else:
        L += _dossier_dates(snap)
    L += _rest(ws)
    L += _feasibility_lines((t.get("financial") or {}).get("feasibility"))
    return "\n".join(L) + "\n"


def _dossier_dates(snap: dict) -> list[str]:
    return [f"- Recorded instruments register: as of {snap.get('register') or 'unknown'}",
          f"- Index reconciliation: as of {snap.get('reconcile') or 'unknown'}",
          f"- Railroad Commission wells: retrieved {snap.get('railroad_commission') or 'unknown'}",
            f"- Appraisal roll: tax year {snap.get('roll') or 'unknown'} (surface only)", ""]


def _rest(ws: dict) -> list[str]:
    t, o = ws["tabs"], ws["tabs"]["overview"]
    ac, req = o["acreage"], o.get("requirement")
    L = ["## Acreage", "", "| Measure | Acres | Basis |", "|---|---:|---|",
          f"| Mapped outline | {_n(ac['mapped_acres'])} | measured (parcel layer polygon) |",
          f"| Appraisal roll | {_n(ac['appraisal_acres'])} | reported (sum of the accounts' legal acres) |",
          f"| Difference | {_n(ac['discrepancy_acres'])} ({_n(ac['discrepancy_pct'])}%) | measured |",
          f"| Drawn acres if each account were counted | {_n(ac['drawn_acres_if_each_account_were_counted'])} | "
          "not used: the accounts share one outline |", ""]
    if req:
        L += [f"**Requirement of {req['requirement_acres']} acres: {req['status'].replace('_', ' ')}.** "
              f"{req['reason'][:1].upper()}{req['reason'][1:]}.", ""]
    L += ["## Identifiers", "", "| Kind | Value | Method | Confidence | Review |", "|---|---|---|---|---|"]
    for m in ws["identity"]["crosswalk"]["matches"]:
        L.append(f"| {m['identifier']['kind']} | {m['identifier']['value']} | {m['method']} | {m['confidence']} | "
                 + ("needs review" if m["needs_review"] else ("rejected" if m["verification"] == "rejected"
                                                              else "linked")) + " |")
    L += ["", "## Water", ""]
    w = t["water"]["readiness_water"]
    if w.get("stamps"):
        L.append(f"District: {w['stamps'].get('parcel.gcd')}. Major aquifer: {w['stamps'].get('parcel.major_aquifer')}."
                 f" Read at the tract's {w.get('read_at')}.")
        L.append("")
        for kind in ("facts", "estimates", "confirm", "penalties"):
            for line in w.get(kind) or []:
                L.append(f"- *{kind}:* {line}")
    else:
        L.append("Not read: " + (w.get("availability") or {}).get("reason", ""))
    dem = t["water"].get("demand")
    if dem:
        a, p = dem["average"], dem["peak"]
        L += ["", "| Demand | gpm | gpd | bbl/day | acre-ft/yr |", "|---|---:|---:|---:|---:|",
              f"| Average | {a['gpm']:,.1f} | {a['gpd']:,.0f} | {a['bbl_per_day']:,.0f} | {a['afy']:,.1f} |",
              f"| Peak | {p['gpm']:,.1f} | {p['gpd']:,.0f} | {p['bbl_per_day']:,.0f} | {p['afy']:,.1f} |"]
        if dem.get("period"):
            L.append(f"\nOver {dem['period']['days']:g} days: {dem['period']['gallons']:,.0f} gallons "
                     f"({dem['period']['acre_feet']:,.1f} acre-feet).")
        if dem.get("wells_at_yield"):
            wy = dem["wells_at_yield"]
            L.append(f"\nAt {wy['yield_gpm']:g} gpm a well: {plural(wy['wells'], 'well')} "
                     f"({wy['basis']}; {wy['note']}).")
    L += ["", t["water"]["never"], ""] + _lens_lines(t["water"].get("oilfield_lens"))
    L += _infra_lines(t.get("infrastructure"))
    L += ["## Wells (Railroad Commission)", ""]
    if "availability" in t["minerals"]:
        L.append(f"Not in this report: {t['minerals']['availability'].get('reason', 'restricted')}.")
    else:
        L += ["| API | Where (Commission map; permit) | Horizontal | Total depth (ft) |", "|---|---|---|---:|"]
    for x in (t["minerals"].get("wells") or {}).get("wells") or []:
        where = (x.get("placement") or {}).get("say") or ("on the tract" if x["on_tract"] else "a lateral under")
        L.append(f"| {x['api10']} | {where} | {'yes' if x['horizontal'] else 'no'} | {x.get('total_depth_ft') or ''} |")
    L += ["", t["minerals"].get("note", ""), "", "## Recorded instruments", ""]
    ti = t["title"]
    if "availability" in ti:
        L += [f"Not in this report: {ti['availability'].get('reason', 'restricted')}.", "", "## Risks", ""]
        L += [f"- {r['risk']} ({r['basis']})" for r in t["risks"]["risks"]]
        L += ["", "## Due diligence checklist", ""] + [_check_line(c) for c in ws["checklist"]]
        return L
    if ti.get("source") == "links":
        tot = {s: sum(c.get(s, 0) for c in ti["counts"].values()) for s in
               ("corroborated", "candidate", "same_survey_only", "names_only", "conflict")}
        L += [f"No research dossier. The archive's links (as of {ti.get('links_as_of') or 'unknown'}) tie "
              f"{len(ti['documents'])} documents to the accounts: {tot['corroborated']} corroborated and "
              f"{tot['candidate']} candidate links. Not used: {tot['same_survey_only']} on the survey alone, "
              f"{tot['names_only']} on names alone, {tot['conflict']} in conflict. {ti.get('note') or ''}.", ""]
        for lr in ti["lease_release"]:
            L.append(f"- The lease {lr['lease']['ref']} (filed {lr['lease']['filed']}) is released by "
                     f"{lr['release']['ref']} (filed {lr['release']['filed']}), which cites it. {lr['note']}.")
        L += ["", "| Filed | Type | Reference | Link |", "|---|---|---|---|"]
        L += [f"| {d.get('filed') or ''} | {d.get('type') or ''} | {d.get('ref') or ''} | {d['link']} |"
              for d in ti["documents"][:60]]
        if len(ti["documents"]) > 60:
            L.append(f"\n{len(ti['documents']) - 60} more in the instruments CSV.")
        L += ["", "Parties are not listed in this report.", "", "## Risks", ""]
        L += [f"- {r['risk']} ({r['basis']})" for r in t["risks"]["risks"]]
        L += ["", "## Due diligence checklist", ""] + [_check_line(c) for c in ws["checklist"]]
        return L
    L += [f"{len(ti['instruments'])} instruments from {ti['index_entries']} index entries "
          f"({ti['index_entries_by_source'].get('index books', 0)} from the index books, "
          f"{ti['index_entries_by_source'].get('return logs', 0)} from the return logs).",
          f"As of {ti['register_as_of']}: {ti['then']['located']} located and read, "
          f"{ti['then']['machine_checked']} checked by an assistant against the scans (not human review).",
          f"As of {ti['reconcile_as_of']}: {ti['now']['located']} located; not located: "
          + (", ".join(ti["now"]["not_located"]) or "none") + ".", ""]
    for lr in ti["lease_release"]:
        L.append(f"- The lease {lr['lease']['ref']} (filed {lr['lease']['filed']}) is released by "
                 f"{lr['release']['ref']} (filed {lr['release']['filed']}), which cites it; the volumes are "
                 f"{lr.get('series_of_the_cited_volume') or 'of an unstated series'} records. {lr['note']}.")
    cm = ti["citations_made"]
    L += ["", "Citations the read instruments make: " + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in cm.items())
          + ".", "", "Parties are not listed in this report.", "", "## Risks", ""]
    L += [f"- {r['risk']} ({r['basis']})" for r in t["risks"]["risks"]]
    L += ["", "## Due diligence checklist", ""]
    L += [_check_line(c) for c in ws["checklist"]]
    L += ["", "## Not read here", ""]
    L += [f"- {m}" for m in o["missing"]]
    for name, av in ws["availability"].items():
        if (av or {}).get("status") not in ("available",):
            L.append(f"- {name}: {(av or {}).get('status')} — {(av or {}).get('reason', '')}")
    L += ["", "## Search limits of the indexes", ""]
    L += [f"- {s.get('years')}: {s.get('detail')}" for s in ti.get("search_limits") or []]
    return L


def _inline(s: str) -> str:
    """A line's Markdown emphasis as HTML, after escaping it: **bold**, *italic* and `code`."""
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(s))
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    return re.sub(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", r"<i>\1</i>", s)


def to_html(ws: dict) -> str:
    """Printable HTML of the report: the Markdown's content, escaped, with plain tables."""
    out = ["<!doctype html><html><head><meta charset='utf-8'><title>" + html.escape(ws["title"]) + "</title>",
           "<style>body{font:14px/1.45 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;"
           "color:#1d2a24}"
           "table{border-collapse:collapse;margin:.5rem 0}td,th{border:1px solid #c9d3cc;padding:.25rem .5rem;"
           "text-align:left}h1{font-size:1.5rem}h2{font-size:1.15rem;margin-top:1.6rem}code{background:#eef2ef}"
           "@media print{body{margin:0}}</style></head><body>"]
    table = False
    for line in markdown(ws).split("\n"):
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            if not table:
                out.append("<table>")
                table = True
                out.append("<tr>" + "".join(f"<th>{_inline(c)}</th>" for c in cells) + "</tr>")
            else:
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if table:
            out.append("</table>")
            table = False
        if line.startswith("# "):
            out.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("### "):
            out.append(f"<h3>{html.escape(line[4:])}</h3>")
        elif line.startswith("- "):
            out.append(f"<p>• {_inline(line[2:])}</p>")
        elif line.strip():
            out.append(f"<p>{_inline(line)}</p>")
    if table:
        out.append("</table>")
    out.append("</body></html>")
    return "\n".join(out)


def _instrument_rows(ws: dict) -> tuple[tuple, list[list]]:
    """The instruments' columns and rows, with no party: the CSV's and the workbook's."""
    ti = ws["tabs"]["title"]
    if ti.get("source") == "links":
        lcols = ("doc_id", "filed", "type", "series", "volume", "page", "instrument", "link", "kind")
        return lcols, [[d.get(c) for c in lcols] for d in ti.get("documents") or []]
    cols = ("ref", "filed", "type", "lane", "part_of_section", "located", "read", "machine_checked", "tied", "doc_id")
    return cols + ("index_entries",), [[i.get(c) for c in cols] + [";".join(i.get("index_entries") or [])]
                                       for i in ti.get("instruments") or []]


def instruments_csv(ws: dict) -> str:
    cols, rows = _instrument_rows(ws)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    w.writerows(rows)
    return buf.getvalue()


def geojson(ws: dict) -> str:
    feats = []
    for p in (ws["tabs"]["surface"].get("outline") or {}).get("outlines") or []:
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": p["rings"]},
                      "properties": {"kind": "parcel outline", "accounts": p["accounts"], "prop_id": p["prop_id"],
                                     "drawn_acres": p["drawn_acres"], "tax_year": p["tax_year"],
                                     "fetched": p["fetched"], "synthetic": p["synthetic"], "source": p["source"]}})
    cen = ws["tabs"]["overview"]["location"].get("centroid")
    if cen:
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [cen[1], cen[0]]},
                      "properties": {"kind": "property centroid", "uid": ws["uid"], "title": ws["title"],
                                     "note": "the outline is not held; this is its centroid"}})
    for x in (ws["tabs"]["minerals"].get("wells") or {}).get("wells") or []:
        pos = x.get("position") or {}
        if pos.get("lat") is not None:
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [pos["lon"], pos["lat"]]},
                          "properties": {"kind": "well surface", "api": x["api10"], "on_tract": x["on_tract"],
                                         "placement": (x.get("placement") or {}).get("kind"),
                                         "placement_note": (x.get("placement") or {}).get("say"),
                                         "horizontal": x["horizontal"]}})
        if pos.get("blat") is not None and pos.get("lat") is not None:
            feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [
                [pos["lon"], pos["lat"]], [pos["blon"], pos["blat"]]]},
                "properties": {"kind": "surface to bottom hole", "api": x["api10"],
                               "note": "a straight line between the two ends, not the drilled path"}})
    return json.dumps({"type": "FeatureCollection", "features": feats})


def _x(v) -> str:
    return html.escape(str(v), quote=True)


def kml(ws: dict) -> str:
    """The places file as KML, for Google Earth and the like: the same features as the GeoJSON, with the same
    notes (a centroid, not an outline; a straight line, not the drilled path)."""
    def coords(pts) -> str:
        return " ".join(f"{p[0]},{p[1]},0" for p in pts)
    marks = []
    for f in json.loads(geojson(ws))["features"]:
        g, p = f["geometry"], f["properties"]
        name = p.get("api") or p.get("title") or p.get("kind")
        desc = "\n".join(f"{k}: {', '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in p.items()
                         if v not in (None, "", []))
        if g["type"] == "Point":
            geo = f"<Point><coordinates>{coords([g['coordinates']])}</coordinates></Point>"
        elif g["type"] == "LineString":
            geo = f"<LineString><coordinates>{coords(g['coordinates'])}</coordinates></LineString>"
        else:
            rings = g["coordinates"]
            geo = ("<Polygon><outerBoundaryIs><LinearRing><coordinates>" + coords(rings[0])
                   + "</coordinates></LinearRing></outerBoundaryIs>"
                   + "".join("<innerBoundaryIs><LinearRing><coordinates>" + coords(r)
                             + "</coordinates></LinearRing></innerBoundaryIs>" for r in rings[1:]) + "</Polygon>")
        label = f"{p.get('kind')}: {name}"
        marks.append(f"<Placemark><name>{_x(label)}</name><description>{_x(desc)}</description>{geo}</Placemark>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f"<name>{_x(ws['title'])}</name><description>{_x(ws['disclaimer'])}</description>"
            + "".join(marks) + "</Document></kml>\n")


def _cell(v):
    """A workbook cell never starts a formula (= + - @, a tab or a return are quoted, as the portal's exports do),
    and a list is joined."""
    if isinstance(v, (list, tuple)):
        v = "; ".join(map(str, v))
    elif isinstance(v, dict):
        v = json.dumps(v)
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def _summary_rows(ws: dict) -> list[list]:
    t, o = ws["tabs"], ws["tabs"]["overview"]
    ac, req = o["acreage"], o.get("requirement")
    w = (t.get("water") or {}).get("readiness_water") or {}
    wells = (t.get("minerals") or {}).get("wells") or {}
    rows = [["Property", ws["title"], ""], ["Property id", ws["uid"], ""], ["County", ws["county"], ""],
            ["Built", (t.get("activity") or {}).get("built"), ""],
            ["Mapped acres", ac.get("mapped_acres"), "measured (parcel layer polygon)"],
            ["Appraisal acres", ac.get("appraisal_acres"), "reported (the accounts' legal acres)"],
            ["Difference (acres)", ac.get("discrepancy_acres"), "measured"]]
    if req:
        rows.append([f"Requirement of {req['requirement_acres']} acres", req["status"].replace("_", " "),
                     req["reason"]])
    if w.get("stamps"):
        rows += [["Groundwater district", w["stamps"].get("parcel.gcd"), "reported (TWDB's map at the point)"],
                 ["Readiness Water score", w.get("score"), "estimated (Acre's component, at the point)"]]
    if "wells_on_tract" in wells:
        rows.append(["Wells mapped on the tract", wells.get("wells_on_tract"), "reported (the Commission's map)"])
    return rows + [["Parties", "withheld", "no party is named in this workbook"],
                   ["About", ws["disclaimer"], ""], ["Water", (t.get("water") or {}).get("never"), ""]]


def workbook(ws: dict) -> bytes:
    """The report's figures as an Excel workbook: Summary, Instruments, Wells, Checklist, and Demand and
    Feasibility where they were asked for. A restricted tab gives no rows; no party is in it."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    t = ws["tabs"]
    sheets = [("Summary", ("Field", "Value", "Basis"), _summary_rows(ws)), ("Instruments", *_instrument_rows(ws))]
    wl = [] if "availability" in t["minerals"] else (t["minerals"].get("wells") or {}).get("wells") or []
    sheets.append(("Wells", ("API", "Placement", "Where (Commission map; permit)", "Horizontal", "Total depth (ft)",
                             "Completed"),
                   [[x["api10"], (x.get("placement") or {}).get("kind"), (x.get("placement") or {}).get("say"),
                     "yes" if x.get("horizontal") else "no", x.get("total_depth_ft"), x.get("completed")]
                    for x in wl]))
    sheets.append(("Checklist", ("Item", "Why", "Kind", "Tracked here"),
                   [[c["item"], c.get("why"), c.get("kind"), c.get("tracked") or ""]
                    for c in ws.get("checklist") or []]))
    dem = (t.get("water") or {}).get("demand")
    if dem:
        rows = [[k, dem[k]["gpm"], dem[k]["gpd"], dem[k]["bbl_per_day"], dem[k]["afy"]] for k in ("average", "peak")]
        if dem.get("period"):
            rows.append([f"over {dem['period']['days']:g} days", None, dem["period"]["gallons"], None,
                         dem["period"]["acre_feet"]])
        sheets.append(("Demand", ("Rate", "gpm", "gpd (gallons for a period)", "bbl/day", "acre-ft/yr (acre-ft)"),
                       rows))
    fz = (t.get("financial") or {}).get("feasibility")
    if fz and fz.get("scenarios"):
        rows = [[s["scenario"], m, label, s["by_measure"][m]["figures"].get(key), unit]
                for s in fz["scenarios"] for m in s["by_measure"] for key, label, unit in FIGURES]
        rows += [["formula", "", f, None, ""] for f in fz["formulas"]]
        sheets.append(("Feasibility", ("Scenario", "Acreage measure", "Figure", "Value", "Unit"), rows))
    wb = Workbook()
    for i, (name, cols, rows) in enumerate(sheets):
        sh = wb.active if i == 0 and wb.active is not None else wb.create_sheet()
        sh.title = name
        sh.append([_cell(c) for c in cols])
        for c in sh[1]:
            c.font = Font(bold=True)
        for r in rows:
            sh.append([_cell(v) for v in r])
        for j, col in enumerate(sh.columns, 1):
            sh.column_dimensions[get_column_letter(j)].width = min(60, max(10, *(len(str(c.value or "")) + 2
                                                                                  for c in col[:200])))
            for c in col[1:]:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        sh.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
