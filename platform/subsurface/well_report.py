"""One well's report, from the scene's record of it alone: its numbers (the API number, the operator's P-5 number, the
lease's Commission id, the field number, the surface tract by section, block and abstract), its geometry class and
how its path was built, its depths, dates and completion, its production on its reporting basis, the formation tops
filed nearby and the bench it lands in (an inference), its relation to the property, where its filings are, and what
the records cannot settle. Markdown and HTML; the portal prints the HTML to PDF.

Every figure is the scene's own; a figure the records do not give reads "not on file", never nought. No operator,
lease, well or survey name is read or written: the numbers stand for them.
"""

from __future__ import annotations

import html as _html

from .protection import IS_NOT as PROTECTION_IS_NOT
from .quality import footage_basis
from .report import _fmt

CHECK_FT = 50.0  # two records of one depth further apart than this are raised as an open question
STANDING = {"now": "the number of record now", "last": "the last number of record"}


def facts(sc: dict, w: dict, *, tract: dict | None = None, operator: tuple | None = None,
          nearest_disposal_ft: float | None = None, protection: dict | None = None,
          tract_footage: list | None = None) -> dict:
    """The report's facts for well w of scene sc; the surface tract, the operator's number ((number, now or last)),
    the distance to the nearest disposal well and the protection figures (protection.for_scene's record of the well)
    come from the caller, which reads them from their own stores."""
    p = w.get("production") or {}
    mon = p.get("monthly") or {}
    leases = mon.get("leases") or []
    dep, der, rel = w.get("depths") or {}, w.get("derived") or {}, w.get("relation") or {}
    frac = (w.get("completion") or {}).get("frac") or {}
    no, how = operator or (None, None)
    ident = {
        "api": w["api"], "uid": w.get("uid"), "play": w.get("play"), "county_code": str(w.get("api8") or "")[:3],
        "operator_no": no, "operator_standing": STANDING.get(how or ""),
        "lease_ids": [L["lease"] for L in leases if L.get("lease")],
        "field_nos": sorted({str(L["field_no"]) for L in leases if L.get("field_no")}),
        "operator_history": [{"lease": L["lease"], "runs": L["operator_history"]} for L in leases
                             if len(L.get("operator_history") or []) > 1],
        "surface_tract": tract,
    }
    pos = {k: {c: (w.get(k) or {}).get(c) for c in ("lat", "lon")} if w.get(k) else None for k in ("surface", "bottom")}
    geo = {
        "class": w["class"], "class_name": w.get("class_name"), "construction": w.get("construction"), **pos,
        "total_depth_ft": dep.get("total_depth_ft"), "lateral_ft": dep.get("lateral_ft"),
        "displacement_ft": dep.get("displacement_ft"), "perf_top_md_ft": dep.get("perf_top_md_ft"),
        "perf_bottom_md_ft": dep.get("perf_bottom_md_ft"), "kickoff_tvd_ft": der.get("kickoff_tvd_ft"),
        "azimuth_true_deg": der.get("azimuth_true_deg"), "depth_reference": w.get("depth_reference"),
        "survey_on_file": w.get("survey_on_file"),
    }
    water, lat = frac.get("base_water_gal"), dep.get("lateral_ft")
    comp = {
        "frac_start": frac.get("start"), "frac_end": frac.get("end"), "tvd_ft": frac.get("tvd_ft"),
        "base_water_gal": water, "proppant_lb": frac.get("proppant_lb"),
        "water_gal_per_ft": round(water / lat) if water and lat else None,
    }
    dec = mon.get("decline") or {}
    keep = ("model", "quality", "first_year_decline", "modelled_recovery_bbl", "months_fitted", "said_as")
    prod = {
        "basis": p.get("basis"), "note": p.get("note"), "source": p.get("source"),
        "cumulative": p.get("cumulative"), "first_12_months": p.get("first_12_months"),
        "peak_month": p.get("peak_month"), "last_month": p.get("last_month"),
        "decline": {k: dec.get(k) for k in keep} if dec else None,
    }
    tracts = [{k: t.get(k) for k in ("tract", "beginning_acres", "allocated_acres")}
              for t in rel.get("p16_tracts") or []]
    return {
        "title": f"Well {w['api']}",
        "property": ((sc.get("property") or {}).get("dossier") or {}).get("title"),
        "built": sc.get("built"), "store": sc.get("store") or {},
        "identification": ident, "status": w.get("status"), "geometry": geo, "dates": w.get("dates") or {},
        "completion": comp, "landing": w.get("landing"), "tops": (w.get("formations") or {}).get("tops") or [],
        "production": prod,
        "relation": {"path_under_property_plan_ft": rel.get("path_under_property_plan_ft"),
                     "surface_on_property": rel.get("surface_on_property"), "p16_tracts": tracts},
        "parent_child": w.get("parent_child"), "nearest_disposal_ft": nearest_disposal_ft, "protection": protection,
        "tract_footage": tract_footage,
        "documents": [{k: d.get(k) for k in ("kind", "label", "url", "how")} for d in w.get("documents") or []],
        "assumptions": w.get("assumptions") or [], "limitations": w.get("limitations") or [],
        "questions": questions(w),
    }


def _check_text(c: dict) -> str | None:
    d = c.get("difference_ft")
    if d is None or abs(d) < CHECK_FT:
        return None
    vals = "; ".join(f"{k.replace('_ft', '').replace('_', ' ')} {_fmt(v, 'ft')}" for k, v in c.items()
                     if k not in ("what", "difference_ft") and isinstance(v, (int, float)))
    return (f"Two records disagree on the {c.get('what')}: {vals}, {_fmt(abs(d), 'ft')} apart. The filing itself "
            "settles it.")


def questions(w: dict) -> list[str]:
    out = []
    so = w.get("survey_on_file") or {}
    if w["class"] != "A":
        if so.get("directional_survey") and not so.get("held_here"):
            out.append("A directional survey is on file at the Commission but not held here: uploaded and reviewed, "
                       "it would draw this path as surveyed (class A).")
        elif w["class"] in ("B", "C"):
            out.append("No directional survey is held for this well: its path is built from its records, and the "
                       "parts that are estimates are named.")
    out += [t for t in (_check_text(c) for c in w.get("checks") or []) if t]
    if (w.get("landing") or {}).get("near_boundary"):
        out.append("The landing lies within the formation surfaces' own error of a boundary: a log of the well, or "
                   "the operator's completion report, settles the bench.")
    if (w.get("production") or {}).get("basis") == "lease":
        out.append("Its production is reported with other bores on a shared lease: the lease's months are not this "
                   "bore's alone, and any split among them is a model.")
    out.append("Whose minerals and leases lie under its path is a records question: the instruments and a title "
               "examiner's opinion answer it; a path under land does not.")
    return out


def _cum(c: dict | None) -> str:
    if not c:
        return "not on file"
    return f"{_fmt(c.get('oil_bbl'), 'bbl oil')}, {_fmt(c.get('casinghead_mcf'), 'mcf casinghead gas')}"


def _tract(t: dict | None) -> str:
    if not t:
        return "not on a tract held here"
    return f"Section {t['section']}, Block {t['block']}, Abstract {t['abstract']} (the Commission's survey drawing)"


def _spot(p: dict | None) -> str:
    return f"{p['lat']:.6f}, {p['lon']:.6f}" if p and p.get("lat") is not None else "not on file"


def _ident(f: dict) -> list:
    i = f["identification"]
    op = f"{i['operator_no']} ({i['operator_standing']})" if i.get("operator_no") else "none on file"
    return [("API", i["api"]), ("Well id", i.get("uid") or "not on file"), ("Play", i.get("play") or "not on file"),
            ("County code", i.get("county_code") or "not on file"), ("Operator (P-5)", op),
            ("Lease (the Commission's id)", ", ".join(i["lease_ids"]) or "none on file in the monthly extract"),
            ("Field number", ", ".join(i["field_nos"]) or "none on file"),
            ("Operators of record by month (P-5)", _history(i.get("operator_history") or [])),
            ("Surface tract", _tract(i.get("surface_tract"))), ("Status", f.get("status") or "not on file")]


def _history(hs: list) -> str:
    """A lease's operator numbers in the order they filed its months, each from its first month."""
    if not hs:
        return "one number throughout, or no months held"
    return "; ".join(f"{h['lease']}: " + ", ".join(f"{r[2]} from {r[0]}" for r in h["runs"]) for h in hs)


def _geometry(f: dict) -> list:
    g = f["geometry"]
    sv = g.get("survey_on_file") or {}
    if sv.get("held_here"):
        survey = "held here and reviewed"
    elif sv.get("directional_survey"):
        survey = "on file at the Commission, not held here"
    else:
        survey = "none on file"
    perf = f"{_fmt(g.get('perf_top_md_ft'), 'ft')} to {_fmt(g.get('perf_bottom_md_ft'), 'ft')}"
    return [("Class", f"{g['class']} · {g.get('class_name') or ''}"),
            ("How the path was built", g.get("construction") or "—"),
            ("Surface location", _spot(g.get("surface"))), ("Bottom-hole spot", _spot(g.get("bottom"))),
            ("Total depth", _fmt(g.get("total_depth_ft"), "ft")),
            ("Lateral (gross perforated)", _fmt(g.get("lateral_ft"), "ft")), ("Perforated, measured depth", perf),
            ("Kickoff (estimated)", _fmt(g.get("kickoff_tvd_ft"), "ft TVD")),
            ("Azimuth (true)", _fmt(g.get("azimuth_true_deg"), "°", 1)),
            ("Displacement, surface to bottom", _fmt(g.get("displacement_ft"), "ft")), ("Directional survey", survey)]


def _completion(f: dict) -> list:
    c = f["completion"]
    per = _fmt(c.get("water_gal_per_ft"), "gal")
    if c.get("water_gal_per_ft"):
        per += " (the disclosed water over the gross lateral)"
    return [("Treatment", f"{c.get('frac_start') or 'not on file'} to {c.get('frac_end') or 'not on file'}"),
            ("True vertical depth disclosed", _fmt(c.get("tvd_ft"), "ft")),
            ("Base water", _fmt(c.get("base_water_gal"), "gal")), ("Water a perforated foot", per),
            ("Proppant", _fmt(c.get("proppant_lb"), "lb"))]


def _production(f: dict) -> list:
    p = f["production"]
    dec = p.get("decline") or {}
    pk = p.get("peak_month") or {}
    fyd = dec.get("first_year_decline")
    decline = "no fit"
    if dec.get("model"):
        decline = (f"{str(dec['model']).replace('_', ' ')}, fit {dec.get('quality')}, first-year decline "
                   f"{_fmt(fyd * 100 if fyd is not None else None, '%')}, modelled recovery "
                   f"{_fmt(dec.get('modelled_recovery_bbl'), 'bbl')}: {dec.get('said_as')}")
    return [("Basis", f"{p.get('basis') or 'not on file'}: {p.get('note') or ''}"),
            ("To date", _cum(p.get("cumulative"))),
            ("First twelve months", _cum(p.get("first_12_months"))),
            ("Peak month", f"{_fmt(pk.get('oil_and_condensate_bbl'), 'bbl')} in {pk.get('month') or 'not on file'}"),
            ("Decline (modelled)", decline)]


def _formations(f: dict) -> list:
    land = f.get("landing") or {}
    first = "not read"
    if land.get("unit"):
        first = (f"{land['unit']}, {_fmt(land.get('below_top_ft'), 'ft')} below its interpolated top: "
                 f"{land.get('basis') or ''}")
    tops = [(t.get("unit") or "—", f"top at {_fmt(t.get('depth_ft'), 'ft')} ({_fmt(t.get('subsea_ft'), 'ft')} "
             "subsea), as filed") for t in f.get("tops") or []]
    return [("Landing (inferred)", first)] + tops


def _years(ys: list | None) -> str:
    if not ys:
        return "undated"
    return str(ys[0]) if ys[0] == ys[1] else f"{ys[0]}–{ys[1]}"


def _string(s: dict) -> str:
    size = f"{s['size_in']:g} in" if isinstance(s.get("size_in"), (int, float)) else "size not given"
    bits = [f"{size} to {_fmt(s.get('depth_ft'), 'ft')}"]
    bits += [f"{_fmt(s[k])} {u}" for k, u in (("sacks", "sacks"),) if s.get(k) is not None]
    if isinstance(s.get("hole_in"), (int, float)):
        bits.append(f"{s['hole_in']:g} in hole")
    if s.get("cement_top_ft") is not None:
        bits.append(f"top of cement {_fmt(s['cement_top_ft'], 'ft')}")
    return ", ".join(bits)


def _plugs(plugs: list) -> str:
    def end(v):
        return "?" if v is None else f"{v:,}"
    got = [f"{end(t)}–{end(b)}" for t, b in plugs]
    return (", ".join(got[:-1]) + " and " + got[-1] if len(got) > 1 else got[0]) + " ft" if got else "none with a depth"


def _protection(f: dict) -> list:
    p = f.get("protection")
    if not p:
        return [("Records", "none of this well's protection records is held here")]
    let, sh, ag, sep, h, w3 = (p.get(k) for k in ("letter", "shoe", "against", "separation", "h15", "w3"))
    rows = [("Protection depth (its letters)", f"{let['depth_ft']:,} ft below the ground, letters of "
             f"{_years(let['years'])}" + ("; field rules apply" if let.get("field_rules") else "")
             if let else "no letter on file"),
            ("Surface shoe (the casing store)", f"{sh['depth_ft']:,} ft, completed {sh['completion_year']}" if sh else
             "not in the casing store, which holds wells completed since 2014"),
            ("Against the shoe", ag["said"] if ag else "not read: it takes both figures")]
    if p.get("dates_note"):
        rows.append(("Dates", p["dates_note"]))
    rows.append(("Casing strings, as filed", "; ".join(_string(s) for s in p.get("strings") or []) or "none on file"))
    rows.append(("H-15, the latest", f"base of usable water {h['base_ft']:,} ft; {h['said']}" if h else "none on file"))
    if w3:
        t = (f"of {w3.get('date') or 'no date'}; its usable-water depth {_fmt(w3.get('usable_water_ft'), 'ft')}; "
             f"plugs reported {_plugs(w3.get('plugs') or [])}; against its depth: {w3['against_its_depth']}")
        if w3.get("letter_depth_ft"):
            t += f"; against the letters' {w3['letter_depth_ft']:,} ft: {w3['against_the_letter']}"
        rows.append(("W-3, the latest plugging record", t))
    if sep:
        tops = ", ".join(f"{x['unit']} ({x['depth_ft']:,} ft)" for x in sep["tops_between"]) or "none mapped"
        rows.append(("Down to the completed interval", f"{sep['distance_ft']:,} ft from the protection depth to "
                     f"{sep['to']} at {sep['interval_top_tvd_ft']:,} ft TVD ({sep['how']}); interpolated tops "
                     f"between: {tops}"))
    rows.append(("What these are not", PROTECTION_IS_NOT))
    return rows


def _place(f: dict) -> list:
    r, pc = f["relation"], f.get("parent_child") or {}
    under = _fmt(r.get("path_under_property_plan_ft"), "ft") + " (on the constructed path: a research figure, " \
        "not an allocation)"
    p16 = "; ".join(f"tract {t.get('tract')}: {_fmt(t.get('allocated_acres'), 'acres', 2)} allocated"
                    for t in r.get("p16_tracts") or []) or "none on file"
    near = _fmt(f.get("nearest_disposal_ft"), "ft")
    if f.get("nearest_disposal_ft") is not None:
        near += " surface to surface"
    tf, cls = f.get("tract_footage"), (f.get("geometry") or {}).get("class")
    basis = footage_basis(cls) if cls in ("A", "B", "C", "D") else None
    by = "; ".join(f"Section {t['section']}, Block {t['block']}, Abstract {t['abstract']}: {t['plan_ft']:,} ft"
                   + (f" ({t['perforated_plan_ft']:,} ft perforated)" if t.get("perforated_plan_ft") else "")
                   for t in tf or [])
    if by:
        by += f" ({basis + '; ' if basis else ''}in plan: a research figure, not an allocation)"
    elif tf is None:
        by = "no tract outline held"
    else:
        by = basis if cls == "C" else "none: no plan length of the path crosses a tract held here"
    return [("Path under the property, in plan", under), ("Path by tract, in plan", by),
            ("Surface on the property", "yes" if r.get(
        "surface_on_property") else "no"), ("P-16 acreage tracts", p16), ("Nearest disposal well (UIC)", near),
        ("Offsets", f"{pc.get('class') or 'not read'}; nearest {_fmt(pc.get('nearest_offset_ft'), 'ft')}")]


def _rows(f: dict) -> list:
    dates = [(k.replace("_", " ").capitalize(), v or "not on file") for k, v in f["dates"].items()]
    return [("Identification", _ident(f)), ("Geometry", _geometry(f)), ("Dates", dates),
            ("Completion (FracFocus disclosure)", _completion(f)),
            ("Production, on its reporting basis", _production(f)), ("Formations", _formations(f)),
            ("Groundwater protection, as filed", _protection(f)), ("The property and round it", _place(f))]


FOOT = ("Research and screening only: not a title opinion, an engineering design, a reserves estimate or "
        "anti-collision analysis. Operator, lease and well names are not shown; the numbers stand for them.")


def markdown(f: dict) -> str:
    to = (f.get("store") or {}).get("production_latest_month")
    L = [f"# {f['title']}", "", f"{f.get('property') or ''} · built {f.get('built')} · production to {to}", ""]
    for head, rows in _rows(f):
        L += [f"## {head}", ""] + [f"- **{k}:** {v}" for k, v in rows] + [""]
    if f["documents"]:
        L += ["## Where its filings are", ""]
        L += [f"- {d['label']}: {d['url']} ({d.get('how') or ''})" for d in f["documents"]] + [""]
    L += ["## Open questions", ""] + [f"- {q}" for q in f["questions"]] + [""]
    for head, items in (("Assumptions", f["assumptions"]), ("Limitations", f["limitations"])):
        if items:
            L += [f"## {head}", ""] + [f"- {a}" for a in items] + [""]
    return "\n".join(L + [f"_{FOOT}_", ""])


CSS = """body{font:14px/1.5 "IBM Plex Sans",system-ui,sans-serif;color:#1d232b;max-width:980px;margin:32px auto;
padding:0 20px} h1{font-size:22px;margin:0 0 4px} h2{font-size:16px;margin:26px 0 8px;border-bottom:1px solid #d5dae0;
padding-bottom:4px} .meta,.note{color:#5b6672;font-size:12.5px} dt{color:#5b6672} dd{margin:0}
dl{display:grid;grid-template-columns:minmax(160px,max-content) 1fr;gap:3px 16px;margin:0}"""


def html(f: dict) -> str:
    e = _html.escape
    secs = "".join(f"<h2>{e(h)}</h2><dl>" + "".join(f"<dt>{e(k)}</dt><dd>{e(str(v))}</dd>" for k, v in rows)
                   + "</dl>" for h, rows in _rows(f))
    docs = "".join(f"<li><a href=\"{e(d['url'] or '')}\" rel=noopener>{e(d['label'] or '')}</a> "
                   f"<span class=note>{e(d.get('how') or '')}</span></li>" for d in f["documents"]) or "<li>none</li>"
    lists = "".join(f"<h2>{h}</h2><ul>" + "".join(f"<li>{e(a)}</li>" for a in items) + "</ul>"
                    for h, items in (("Open questions", f["questions"]), ("Assumptions", f["assumptions"]),
                                     ("Limitations", f["limitations"])) if items)
    to = (f.get("store") or {}).get("production_latest_month")
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8><title>{e(f['title'])}: the well report</title>"
            f"<style>{CSS}</style></head><body><h1>{e(f['title'])}</h1><div class=meta>{e(f.get('property') or '')}"
            f" · built {e(str(f.get('built')))} · production to {e(str(to))}</div>{secs}"
            f"<h2>Where its filings are</h2><ul>{docs}</ul>{lists}<p class=note>{e(FOOT)}</p></body></html>")
