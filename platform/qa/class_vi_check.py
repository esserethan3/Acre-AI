"""Re-read the carbon storage row at each golden parcel from the Railroad Commission's own Class VI documents as held
under data/water/raw/rrc_class_vi/ (git-ignored): its Class VI Application Tracker and the fact sheets its notices page
posts, each held to the length and sha256 the download's manifest records. Written apart from build_class_vi.py and
classvi.py.

THE TRACKER is read cell by cell from the word boxes pdftotext gives: a cell is one paragraph of words, set under the
column whose label lies nearest and in the row whose tracking number lies nearest. The operator, project and docket
columns are never assembled, so no name is read past its box. A row that does not read as an application (its
tracking number, county, wells, interval and submittal date) stops the reader.

A FACT SHEET gives each injection well's position (NAD 83, as a latitude and longitude pair), the CO2 planned in all
(million metric tons) and over how many years, and the area of review (square miles), each read by the words that
state it, and whether the permit is an amended one. A tracking number the sheet prints must be the one its file is
saved under; a sheet that prints none is taken as the manifest saves it, and says so.

THE RULE, as the row keeps it. A project is approved where its tracker row reads Approved with a date, and else a
draft permit noticed. An amended permit's earlier permit is the one tracker row approved before it was submitted with
the same counties, formation, interval and wells. Counties neighbour where their boundaries in
data/boundaries/tx_counties.geojson come within 100 m of each other in EPSG:3083. Within 50 mi of the centroid the row
says the nearest placed well's project and every other one within the reach; a noticed project in the parcel's county
or one that touches it whose wells all lie beyond the reach is said with its distance; and the applications the
tracker lists in those counties that no notice places are said as the tracker lists them. A withdrawn application is
said only beside others, and never makes the row speak. Writes the row's figures as the row phrases them.

    python3 platform/qa/class_vi_check.py platform/etl/golden/oilfield_parcels.json OUT.json [RAW_DIR]
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

import qa_common as qa

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_class_vi")
STORE = os.path.join(ROOT, "data", "water", "class_vi.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
REACH = 50
TOUCH_M = 100.0
# Each column by a word of its label; the names' columns are found only to be stepped over.
LABELS = (("tracking", "Tracking"), ("operator", "Operator"), ("project", "Project"), ("county", "County"),
          ("district", "District"), ("formation", "Formation"), ("wells", "Wells"), ("interval", "Interval"),
          ("submitted", "Submittal"), ("status", "Status"), ("protested", "Protested"), ("hearing", "Hearing"),
          ("docket", "Docket"), ("approved", "Approval"))
NEVER = {"operator", "project", "docket"}
EN = "–"


def held(raw: str) -> dict:
    """The manifest's files, each held to its recorded length and sha256."""
    with open(os.path.join(raw, "manifest.json"), encoding="utf-8") as fh:
        man = json.load(fh)
    for f in man["files"]:
        with open(os.path.join(raw, f["file"]), "rb") as fh:
            b = fh.read()
        if len(b) != f["bytes"] or hashlib.sha256(b).hexdigest() != f["sha256"]:
            raise SystemExit(f"{f['file']}: not the file the manifest records")
    return man


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The documents the store says it read, the tracker and each noticed project's fact sheet, each by its sha256
    and size, and the day. Of the store, only those records are read: no application and no project figure."""
    if not os.path.exists(path):
        return [], None
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    recs = [d.get("meta", {}).get("tracker")] + [p.get("fact_sheet") for p in d.get("projects") or []]
    docs = [{"name": r.get("file") or "a document", "sha256": r["sha256"], "bytes": r.get("bytes")}
            for r in recs if isinstance(r, dict) and r.get("sha256")]
    return docs, (d.get("meta", {}).get("retrieved") if docs else None)


def pdf_words(path: str) -> list[dict]:
    out = subprocess.run(["pdftotext", "-tsv", path, "-"], capture_output=True, text=True, check=True).stdout
    rows = list(csv.reader(out.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE))
    head = rows[0]
    words = []
    for r in rows[1:]:
        w: dict = dict(zip(head, r))
        if len(r) == len(head) and w["level"] == "5":
            for k in ("left", "top", "width", "height"):
                w[k] = float(w[k])
            words.append(w)
    return words


def _day(s: str) -> str | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s.strip())
    return datetime.date(int(m[3]), int(m[1]), int(m[2])).isoformat() if m else None


CENTRED = 2.0          # a cell's lines lie this near, on average, to its row's tracking number (points)


def _cell(ws: list[dict]) -> dict:
    x0, x1 = min(w["left"] for w in ws), max(w["left"] + w["width"] for w in ws)
    return {"x": (x0 + x1) / 2, "y": sum(w["top"] + w["height"] / 2 for w in ws) / len(ws), "words": ws}


def split_cell(c: dict, rows: list[float]) -> list[dict]:
    """A paragraph of words as the cells it holds. The tracker centres a wrapped cell on its row, and where two rows'
    wrapped cells stand one over the other with no more room between them than between a cell's own lines, pdftotext
    gives the two as one paragraph (the tracker of 2026-12-07: two statuses of three lines, and two of two). A
    paragraph centred on a row is that row's cell. One that is not is cut between two of its lines, at the first cut
    that leaves what is above it centred on a row, and what is below is read the same way; where no cut does, the
    paragraph stays whole, as every paragraph did before 2026-12-13."""
    def off(ws: list[dict]) -> float:
        y = sum(w["top"] + w["height"] / 2 for w in ws) / len(ws)
        return min(abs(y - r) for r in rows)
    if not rows or off(c["words"]) <= CENTRED:
        return [c]
    lines: dict = {}
    for w in c["words"]:
        lines.setdefault(round(w["top"] + w["height"] / 2, 1), []).append(w)
    ys = sorted(lines)
    for i in range(1, len(ys)):
        above = [w for y in ys[:i] for w in lines[y]]
        below = [w for y in ys[i:] for w in lines[y]]
        if off(above) <= CENTRED:
            rest = split_cell(dict(_cell(below), col=c.get("col")), rows)
            if all(off(r["words"]) <= CENTRED for r in rest):
                return [dict(_cell(above), col=c.get("col"))] + rest
    return [c]


def tracker(path: str) -> tuple[str, list[dict]]:
    """(the tracker's own last-updated date, [one dict an application])."""
    words = pdf_words(path)
    upd = [w for w in words if w["text"] == "Updated:"]
    if len(upd) != 1:
        raise SystemExit("tracker: no single 'Last Updated' line")
    i = words.index(upd[0])
    updated = _day(words[i + 1]["text"])
    if not updated:
        raise SystemExit("tracker: its 'Last Updated' line gives no date")
    pars: dict = {}
    for w in words:
        pars.setdefault((w["page_num"], w["block_num"], w["par_num"]), []).append(w)
    cells = [_cell(ws) for ws in pars.values()]
    top_row = min(c["y"] for c in cells if re.fullmatch(r"\d{5}", c["words"][0]["text"]) and len(c["words"]) == 1)
    band = [c for c in cells if upd[0]["top"] + upd[0]["height"] < c["y"] < top_row - 5]
    centre = {}
    for col, word in LABELS:
        hits = [c for c in band if word in {w["text"] for w in c["words"]}]
        if len(hits) != 1:
            raise SystemExit(f"tracker: the {col} column's label is not there once")
        centre[col] = hits[0]["x"]
    body = [c for c in cells if c["y"] > top_row - 5]
    for c in body:
        c["col"] = min(centre, key=lambda k: abs(centre[k] - c["x"]))
    heads = [c for c in body if c["col"] == "tracking" and len(c["words"]) == 1
             and re.fullmatch(r"\d{5}", c["words"][0]["text"])]
    apps = {h["words"][0]["text"]: {"_y": h["y"]} for h in heads}
    rows = [h["y"] for h in heads]
    for c in (part for c in body for part in split_cell(c, rows)):
        if c["col"] in NEVER or c["col"] == "tracking":
            continue
        h = min(heads, key=lambda h: abs(h["y"] - c["y"]))
        if abs(h["y"] - c["y"]) > 14:
            continue                                   # the page's foot, not a row's cell
        ws = sorted(c["words"], key=lambda w: (int(w["line_num"]), int(w["word_num"])))
        a = apps[h["words"][0]["text"]]
        a[c["col"]] = (a.get(c["col"], "") + " " + " ".join(w["text"] for w in ws)).strip()
    out = []
    for t, a in apps.items():
        nums = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", a.get("interval", ""))]
        county = a.get("county", "")
        names = [n.strip() for n in re.split(r",|&", re.sub(r"\(Offshore\)", "", county)) if n.strip()]
        rec = {"tracking": t, "counties": names, "offshore": "(Offshore)" in county, "formation": a.get("formation"),
               "wells": int(a["wells"]) if re.fullmatch(r"\d+", a.get("wells", "")) else None,
               "interval": nums, "submitted": _day(a.get("submitted", "")),
               "status": " ".join(a.get("status", "").split()),
               "hearing": _day(a.get("hearing", "")), "approved": _day(a.get("approved", ""))}
        if not names or not rec["formation"] or rec["wells"] is None or len(nums) != 2 or not rec["submitted"]:
            raise SystemExit(f"tracker: application {t} does not read as one")
        out.append(rec)
    return updated, out


def sheet(path: str, tracking: str) -> dict:
    flat = " ".join(subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True,
                                   check=True).stdout.split())
    printed = set(re.findall(r"(?:Tracking\s*(?:#|No\.?)|Permit Number)\s*(\d{5})\b", flat))
    if printed - {tracking}:
        raise SystemExit(f"{os.path.basename(path)}: prints a tracking number other than {tracking}")
    wells = []
    for la, lo in re.findall(r"(?<![\d.])(\d{2}\.\d{4,})\s*°?\s*/?\s*(-\d{2,3}\.\d{4,})\s*°?(?![\d.])", flat):
        p = (float(la), float(lo))
        if 25.8 <= p[0] <= 36.6 and -106.7 <= p[1] <= -93.3 and p not in wells:
            wells.append(p)
    if not wells:
        raise SystemExit(f"{os.path.basename(path)}: no injection well's position")

    def one(pattern, kind=float):
        found = {kind(v) for v in re.findall(pattern, flat, re.I)}
        return found.pop() if len(found) == 1 else None
    return {"tracking": tracking, "printed": bool(printed), "wells": wells,
            "mmt": one(r"\btotal\s+of\s+(?:approximately\s+)?([\d.]+)\s+million\s+metric\s+tons"),
            "years": one(r"\b(\d+)-year\s+injection\s+period", int),
            "aor": one(r"(\d+(?:\.\d+)?)\s+square\s+miles"),
            "amended": bool(re.search(r"\bamended\s+Class\s+VI\b", flat, re.I))}


def neighbours(counties: set) -> dict:
    """{county: the counties whose boundaries come within 100 m of it in EPSG:3083}, for the counties asked of."""
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform
    with open(COUNTIES, encoding="utf-8") as fh:
        g = json.load(fh)
    to = Transformer.from_crs("EPSG:4326", "EPSG:3083", always_xy=True).transform
    geo = {f["properties"]["name"]: transform(to, shape(f["geometry"])) for f in g["features"]}
    out = {}
    for c in counties:
        if c in geo:
            out[c] = {n for n, b in geo.items() if n != c and geo[c].distance(b) <= TOUCH_M}
    return out


def _status(a: dict) -> str:
    return re.sub(r"\bperdiod\b", "period", a["status"].lower())


def _counties(a: dict) -> str:
    c = a["counties"]
    names = c[0] if len(c) == 1 else ", ".join(c[:-1]) + " and " + c[-1]
    return f"{names} {'County' if len(c) == 1 else 'Counties'}" + (" (offshore)" if a["offshore"] else "")


def _depth(a: dict) -> str:
    top, bottom = a["interval"]
    return (f"{a['wells']} injection well{'s' if a['wells'] != 1 else ''} into the {a['formation']} at "
            f"{top:,}{EN}{bottom:,} ft true vertical depth")


def _base(a: dict, s: dict, apps: list) -> dict | None:
    if not s["amended"]:
        return None
    same = [b for b in apps if b is not a and b["approved"] and b["approved"] < a["submitted"]
            and (b["counties"], b["formation"], b["interval"], b["wells"]) ==
            (a["counties"], a["formation"], a["interval"], a["wells"])]
    return same[0] if len(same) == 1 else None


def _project(s: dict, a: dict, apps: list) -> str:
    if a["status"].lower() == "approved" and a["approved"]:
        base = _base(a, s, apps)
        stand = f"approved {a['approved']}"
        if base:
            stand += f", an amendment of the permit approved {base['approved']}"
    else:
        stand = f"a draft permit noticed; the tracker's status: {_status(a)}"
        if a["hearing"]:
            stand += f", referred to hearing {a['hearing']}"
    wells = _depth(a) + (f" ({len(s['wells'])} placed by its fact sheet)" if len(s["wells"]) != a["wells"] else "")
    figs = []
    if s["mmt"] is not None:
        figs.append(f"{s['mmt']:g} million metric tons of CO2 planned"
                    + (f" over {s['years']} years" if s["years"] else ""))
    if s["aor"] is not None:
        figs.append(f"an area of review of {s['aor']:g} sq mi")
    return f"{stand}: {wells}" + "".join(f", {f}" for f in figs)


def _tracked(a: dict) -> str:
    return f"{_counties(a)}, {_depth(a)}, submitted {a['submitted']}, {_status(a)}"


def phrases(lat: float, lon: float, county: str, updated: str, apps: list, sheets: dict, nb: dict) -> list[str]:
    by = {a["tracking"]: a for a in apps}
    placed = sorted((min(qa.hav(lat, lon, la, lo) for la, lo in s["wells"]) / qa.MILE, t) for t, s in sheets.items())
    near = [(mi, t) for mi, t in placed if mi <= REACH]
    touching = nb.get(county, set())
    own = [a for a in apps if county in a["counties"]]
    nbr = [a for a in apps if a not in own and touching & set(a["counties"])]
    far = [(mi, t) for mi, t in placed if mi > REACH and by[t] in own + nbr]
    if not near and not any(a["status"].lower() != "withdrawn" for a in own + nbr):
        return []
    said = {t for _, t in near + far}
    said |= {b["tracking"] for t in list(said) if (b := _base(by[t], sheets[t], apps))}
    out = []
    if near:
        mi, t = near[0]
        out.append("the nearest injection well of a storage project the Railroad Commission has noticed or approved "
                   f"lies {mi:.1f} mi from the centroid, in {_counties(by[t])} {chr(0x2014)} "
                   + _project(sheets[t], by[t], apps))
        if near[1:]:
            out.append(f"{len(near) - 1} more within {REACH} mi: " + "; ".join(
                f"{_counties(by[t2])}, {mi2:.1f} mi ({_project(sheets[t2], by[t2], apps)})" for mi2, t2 in near[1:]))
    else:
        out.append("no storage project the Railroad Commission has noticed or approved has a well within "
                   f"{REACH} mi of the centroid")
    if far:
        out.append(f"{len(far)} noticed beyond {REACH} mi in {county} County or a county that touches it: " + "; ".join(
            f"{_counties(by[t2])}, {mi2:.1f} mi ({_project(sheets[t2], by[t2], apps)})" for mi2, t2 in far))
    cname = f"{county} County"
    own_left = [a for a in own if a["tracking"] not in said]
    nbr_left = [a for a in nbr if a["tracking"] not in said]
    lister = "the tracker" if near else f"its Class VI tracker of {updated}"
    if own_left:
        more = "more " if len(own_left) < len(own) else ""
        many = "s" if len(own_left) != 1 else ""
        out.append(f"{lister} lists {len(own_left)} {more}application{many} in {cname}, not noticed, so placed by no "
                   "fact sheet: " + "; ".join(_tracked(a) for a in own_left))
    elif own:
        out.append(f"{lister} lists no other application in {cname}")
    else:
        out.append(f"{lister} lists no application in {cname}")
    if nbr_left:
        out.append(f"{len(nbr_left)} in a neighbouring county, not noticed, so placed by no fact sheet: "
                   + "; ".join(_tracked(a) for a in nbr_left))
    else:
        out.append("none in a neighbouring county but those already said" if nbr else "none in a neighbouring county")
    out.append(f"RRC Class VI Application Tracker, last updated {updated}")
    return out


def main() -> int:
    golden, out_path = sys.argv[1], sys.argv[2]
    raw = sys.argv[3] if len(sys.argv) > 3 else RAW
    man = held(raw)
    print("the documents held are " + qa.same_documents(
        [{"name": f["file"], "sha256": f["sha256"], "bytes": f["bytes"]} for f in man["files"]], *store_read())[1])
    files = {f["file"] for f in man["files"]}
    if "tracker.pdf" not in files:
        raise SystemExit("the manifest holds no tracker")
    updated, apps = tracker(os.path.join(raw, "tracker.pdf"))
    by = {a["tracking"]: a for a in apps}
    sheets = {}
    for f in sorted(files):
        m = re.fullmatch(r"fact_sheet_(\d{5})\.pdf", f)
        if m:
            if m[1] not in by:
                raise SystemExit(f"{f}: no tracker row {m[1]}")
            sheets[m[1]] = sheet(os.path.join(raw, f), m[1])
    ps = qa.parcels(golden)
    nb = neighbours({p["record"]["parcel.county"] for p in ps.values()})
    print(f"tracker of {updated}: {len(apps)} applications; {len(sheets)} fact sheets placing "
          f"{sum(len(s['wells']) for s in sheets.values())} wells"
          + "".join(f"; {t}'s sheet prints no tracking number, taken as the manifest saves it"
                    for t, s in sorted(sheets.items()) if not s["printed"]))
    results = []
    for name, p in ps.items():
        r = p["record"]
        got = phrases(r["location.lat"], r["location.lon"], r["parcel.county"], updated, apps, sheets, nb)
        line = p["lines"].get("carbon_storage")
        results.append(qa.compare(name, "carbon_storage", line, got, silent=not got))
    return qa.report(results, out_path)


if __name__ == "__main__":
    raise SystemExit(main())
