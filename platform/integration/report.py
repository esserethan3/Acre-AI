"""The integrated property report: the workspace as a document a landman, an acquisition team or an investor can
review, in Markdown, printable HTML, a CSV of the instruments and GeoJSON of the places.

Every figure in it comes from the workspace, with the dates of the records it was read from. It names no party:
the instruments are listed by recording reference, date and kind. Each section says what it could not read.
"""
from __future__ import annotations

import csv
import html
import io
import json

from .provenance import plural


def _n(v, fmt="{:,.1f}") -> str:
    return "unknown" if v is None else fmt.format(v)


def markdown(ws: dict) -> str:
    t, o = ws["tabs"], ws["tabs"]["overview"]
    ac, req = o["acreage"], o.get("requirement")
    L = [f"# {ws['title']}", "", f"*{ws['disclaimer']}*", "",
         f"Property id `{ws['uid']}` · {ws['county']} County · built {t['activity']['built']}", "",
         "## Records and their dates", ""]
    snap = t["activity"]["snapshot"]
    L += [f"- Recorded instruments register: as of {snap.get('register') or 'unknown'}",
          f"- Index reconciliation: as of {snap.get('reconcile') or 'unknown'}",
          f"- Railroad Commission wells: retrieved {snap.get('railroad_commission') or 'unknown'}",
          f"- Appraisal roll: tax year {snap.get('roll') or 'unknown'} (surface only)", ""]
    L += ["## Acreage", "", "| Measure | Acres | Basis |", "|---|---:|---|",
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
    L += ["", t["water"]["never"], "", "## Wells (Railroad Commission)", ""]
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
        L += ["", "## Due diligence checklist", ""] + [f"- [ ] {c['item']} — {c['why']}" for c in ws["checklist"]]
        return "\n".join(L) + "\n"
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
    L += [f"- [ ] {c['item']} — {c['why']}" for c in ws["checklist"]]
    L += ["", "## Not read here", ""]
    L += [f"- {m}" for m in o["missing"]]
    for name, av in ws["availability"].items():
        if (av or {}).get("status") not in ("available",):
            L.append(f"- {name}: {(av or {}).get('status')} — {(av or {}).get('reason', '')}")
    L += ["", "## Search limits of the indexes", ""]
    L += [f"- {s.get('years')}: {s.get('detail')}" for s in ti.get("search_limits") or []]
    return "\n".join(L) + "\n"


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
                out.append("<tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in cells) + "</tr>")
            else:
                out.append("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in cells) + "</tr>")
            continue
        if table:
            out.append("</table>")
            table = False
        if line.startswith("# "):
            out.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("- "):
            out.append(f"<p>• {html.escape(line[2:])}</p>")
        elif line.strip():
            out.append(f"<p>{html.escape(line)}</p>")
    if table:
        out.append("</table>")
    out.append("</body></html>")
    return "\n".join(out)


def instruments_csv(ws: dict) -> str:
    cols = ("ref", "filed", "type", "lane", "part_of_section", "located", "read", "machine_checked", "tied", "doc_id")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols + ("index_entries",))
    for i in ws["tabs"]["title"].get("instruments") or []:
        w.writerow([i.get(c) for c in cols] + [";".join(i.get("index_entries") or [])])
    return buf.getvalue()


def geojson(ws: dict) -> str:
    feats = []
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
