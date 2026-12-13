#!/usr/bin/env python3
"""
build_class_vi — the Railroad Commission's Class VI carbon storage applications, and the wells, tonnage and areas of
review its notices publish:

    python3 platform/bulk/build_class_vi.py

    data/water/class_vi.json      one record per application on RRC's tracker; the noticed projects' wells placed
    data/water/raw/rrc_class_vi/  the tracker and the fact sheets as downloaded, with a manifest (not committed)

WHAT. A Class VI well injects carbon dioxide for geologic storage, in a deep saline formation below every underground
source of drinking water. The Railroad Commission has held primacy for the program in Texas since December 15, 2025
(16 TAC chapter 5, subchapter B); EPA's applications here passed to it. Its CO2 storage page posts the Class VI
Application Tracker, a PDF with its own "Last Updated" date, one row per application: the tracking number, the county
or counties, the RRC district, the formation, the number of injection wells, the injection interval (true vertical
depth), the submittal date, the application's status in RRC's words, whether it was protested, the date it was
referred to hearing and the approval date. Its notices page posts, for each project at the notice of a draft permit or
approved, a fact sheet that states each injection well's position (NAD 83), the CO2 the operator plans to inject in all
and over how many years, and the area of review: the region around the project, modelled from the CO2 plume and the
pressure front, in which the operator must find every well that penetrates the confining zone and plug or fix it.

WHY. A storage project fills the pore space of a formation that can reach under neighbouring land, and its area of
review reaches miles from its wells. In the Permian Basin the first approved project injects into the Lower San Andres,
the formation the shallow disposal wells use, and the second noticed one into the Devonian and Ellenburger below them.

KEPT: each application's tracking number, counties (and whether offshore), districts, formation, injection wells,
interval, submittal date, status as RRC writes it, protested, referred-to-hearing and approval dates, and the tracking
number of the application an amendment amends; for each noticed project, its notice status, each injection well's
position and, where the sheet gives them, its API and UIC numbers, the CO2 planned in all (million metric tons) and the
injection years, and the area of review (square miles); each document's address, length and sha256.
NOT KEPT: the operator's and the project's names, the well names (some are a surface owner's or a lease's name), the
ranch, survey, abstract, block and section a sheet names, and the docket number. Names are read in memory only, to
tell an amendment from its application.

A page with no stated length is fetched twice and the two must agree on what is taken from it; a PDF is held to its
stated length and must open as a PDF. A tracker row that does not read as one application (its tracking number, county,
wells, interval and dates), a noticed project with no tracker row, a sheet with no well position, or fewer than
MIN_APPLICATIONS rows stops the build and nothing is written. A well more than a mile outside every county its row
names is refused, an offshore one excepted. Queries follow the network rule: a 403 or 407 is refused at once and never
retried.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import countyplace                                                 # noqa: E402
import storeio                                                     # noqa: E402
from netrule import agree, retry                                   # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "class_vi.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_class_vi")
PAGE = "https://www.rrc.texas.gov/oil-and-gas/applications-and-permits/injection-storage-permits/co2-storage/"
NOTICES = PAGE + "co2-notices/"
UA = "ACRE AI (reading the Railroad Commission's open data)"
VERSION = "class-vi-1"
PRIMACY = "2025-12-15"
MIN_APPLICATIONS = 15                     # 20 on the tracker of 2026-11-05
TX = (25.8, 36.6, -106.7, -93.3)          # Texas and its state waters

# The tracker's columns, each named by its labels on the header's three lines, in the tracker's order.
COLUMNS = (
    ("tracking", ("RRC", "Tracking #")),
    ("operator", ("Operator Name",)),
    ("project", ("Project Name",)),
    ("county", ("County",)),
    ("district", ("District",)),
    ("formation", ("Formation",)),
    ("wells", ("No. of", "Inj. Wells")),
    ("interval", ("Inj. Interval", "(TVD)")),
    ("submitted", ("Submittal", "Date")),
    ("status", ("Application Status",)),
    ("protested", ("Protested",)),
    ("hearing", ("Referred to", "Hearing Date")),
    ("docket", ("Docket #",)),
    ("approved", ("Approval", "Date")),
)
_DISTRICTS = {"01", "02", "03", "04", "05", "06", "6E", "7B", "7C", "08", "8A", "09", "10"}

# What a fact sheet states, as the sheets print it.
_POS = re.compile(r"(?<![\d.])(2[5-9]|3[0-6])\.(\d{4,})\s*°?\s*(?:/|\s)\s*(-1?\d{2})\.(\d{4,})\s*°?(?![\d.])")
_API = re.compile(r"(?<![\d-])(?:42-)?(\d{3})-(\d{5})(?![\d-])")
_UIC = re.compile(r"(?<!\d)(0\d{8})(?!\d)")
_MMT = re.compile(r"(?:cumulative\s+)?total\s+of\s+(?:approximately\s+)?([\d.]+)\s+million\s+metric\s+tons", re.I)
_PERIOD = re.compile(r"over\s+(?:a|the)\s+(\d+)\s*-\s*year\s+injection\s+period", re.I)
_PER_YEAR = re.compile(r"(?:per\s+year|per\s+annum|annually)[^.]{0,60}?\bfor\s+(\d+)\s+years", re.I)
_SQMI = re.compile(r"([\d.]+)\s+square\s+miles", re.I)


# ---------------------------------------------------------------- fetching ---

def _get(url: str) -> tuple[bytes, str | None]:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
        b = r.read()
        want = r.headers.get("Content-Length")
        ctype = r.headers.get("Content-Type")
    if want is not None and len(b) != int(want):
        raise ValueError(f"{url}: {len(b):,} of {int(want):,} bytes")
    return b, ctype


def _page(url: str) -> str:
    return retry(lambda: _get(url)[0], f"RRC page {url}").decode("utf-8", "replace")


def _text(html: str) -> str:
    import html as _html                                          # noqa: PLC0415
    return " ".join(_html.unescape(re.sub(r"<[^>]+>", " ", html)).split())


def tracker_link(html: str) -> str:
    """The CO2 storage page's current tracker: the link it names "Class VI Application List"."""
    hits = [h for h, x in re.findall(r'href="([^"]+)"[^>]*>(.*?)</a>', html, flags=re.S)
            if " ".join(re.sub(r"<[^>]+>", "", x).split()).lower() == "class vi application list"]
    if len(set(hits)) != 1:
        raise RuntimeError(f"{PAGE}: {len(set(hits))} links named 'Class VI Application List'; nothing is written")
    return urllib.parse.urljoin(PAGE, hits[0])


def notice_projects(html: str) -> tuple:
    """((permit number, notice status, English fact sheet address), ...): each project the notices page lists opens
    with a heading ending in its permit number and a "Status:" line, and its documents follow until the next heading."""
    heads = list(re.finditer(r"<h3[^>]*>(.*?)</h3>", html, flags=re.S))
    out = []
    for k, h in enumerate(heads):
        m = re.search(r"Permit\s+No\.\s*(\d{5})\s*$", " ".join(re.sub(r"<[^>]+>", " ", h.group(1)).split()))
        if not m:
            continue
        seg = html[h.end(): heads[k + 1].start() if k + 1 < len(heads) else len(html)]
        status = re.search(r'class="subHeading"[^>]*>\s*Status:\s*([^<]+)', seg)
        sheet = [x for x, t in re.findall(r'href="([^"]+)"[^>]*>(.*?)</a>', seg, flags=re.S)
                 if " ".join(re.sub(r"<[^>]+>", "", t).split()).lower() == "fact sheet - english"]
        if not status or len(set(sheet)) != 1:
            raise RuntimeError(f"{NOTICES}: permit {m.group(1)} has {len(set(sheet))} English fact sheets or no status; "
                               "nothing is written")
        out.append((m.group(1), " ".join(status.group(1).split()), urllib.parse.urljoin(NOTICES, sheet[0])))
    if not out:
        raise RuntimeError(f"{NOTICES}: no project heading with a permit number; nothing is written")
    if len({p for p, _s, _u in out}) != len(out):
        raise RuntimeError(f"{NOTICES}: a permit number under two headings; nothing is written")
    return tuple(out)


def _pdf(url: str, dest: str, name: str) -> dict:
    """The PDF at url, held to its stated length, kept as dest/name (two sheets can share a file name on RRC's site)."""
    b, ctype = retry(lambda: _get(url), f"RRC document {url}")
    if b[:5] != b"%PDF-":
        raise RuntimeError(f"{url}: not a PDF ({ctype}); nothing is written")
    path = os.path.join(dest, name)
    with open(path + ".tmp", "wb") as fh:
        fh.write(b)
    os.replace(path + ".tmp", path)
    return {"url": url, "file": name, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}


def pdf_text(path: str) -> str:
    r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=120)
    if r.returncode:
        raise RuntimeError(f"pdftotext exited {r.returncode} on {path}")
    return r.stdout.decode("utf-8", "replace")


# ---------------------------------------------------------------- the tracker ---

def _tokens(line: str) -> list:
    """(start, end, text) for each run of text separated by two or more spaces."""
    return [(m.start(), m.end(), m.group(0)) for m in re.finditer(r"\S+(?: \S+)*", line)]


def _header(lines: list) -> tuple[int, list]:
    """(the line after the header, [(column, center)]) from the header's three lines."""
    for i, ln in enumerate(lines):
        if "Operator Name" in ln and "Application Status" in ln:
            block = lines[i - 1:i + 2]
            break
    else:
        raise RuntimeError("the tracker has no header naming 'Operator Name' and 'Application Status'")
    centers, taken = [], []
    for name, labels in COLUMNS:
        xs = []
        for lab in labels:
            for k, ln in enumerate(block):
                # A repeated label ("Date") goes to the next column naming it, and never to a "Date" that is part of
                # a label already found: until 2026-12-13 the approval column took the one inside "Hearing Date", which
                # put its centre a character and a half from the docket column's.
                pos = [m.start() for m in re.finditer(re.escape(lab), ln)
                       if not any(k == tk and a <= m.start() < z for tk, a, z in taken)]
                if pos:
                    taken.append((k, pos[0], pos[0] + len(lab)))
                    xs.append(pos[0] + len(lab) / 2)
                    break
        if not xs:
            raise RuntimeError(f"the tracker's header names no column {name!r}")
        centers.append((name, sum(xs) / len(xs)))
    if [c for c, _x in sorted(centers, key=lambda cx: cx[1])] != [c for c, _l in COLUMNS]:
        raise RuntimeError("the tracker's columns are not in the order the builder reads them")
    return i + 2, centers


def tracker_cells(text: str) -> list:
    """Each tracker row as {column: text}: a row is the line holding its tracking number, and a wrapped cell's other
    lines, printed just above or below it, go to the nearest such line.

    A LINE AS NEAR TO TWO ROWS (2026-12-13). The tracker centres a wrapped cell on its row's line, so a cell of three
    lines has one as far above the row as another is below. Such a line goes to the row that has the other: the row
    for which every cell on the line has a cell of the same column on the line mirrored through the row. Where both
    rows have it, or neither, the line is refused, as every such line was before that day. The tracker of 2026-12-07
    was the first to need it: a status of three lines, "Public Comment / Period (will expire on / 01/25/27)", begins
    two lines under the row above it."""
    lines = text.splitlines()
    end, centers = _header(lines)
    bounds = [(centers[j][1] + centers[j + 1][1]) / 2 for j in range(len(centers) - 1)]

    def col(x: float) -> str:
        for j, b in enumerate(bounds):
            if x < b:
                return centers[j][0]
        return centers[-1][0]
    skip = ("Operator Name", "Tracker", "Last Updated", "Tracking #", "Inj. Interval")
    body = [ln if ln.strip() and not re.match(r"^\s*Page \d+ of \d+\s*$", ln) and not any(s in ln for s in skip)
            else "" for ln in lines[end:]]
    keyed = []
    for k, ln in enumerate(body):
        tr = [t for s, e, t in _tokens(ln) if col((s + e) / 2) == "tracking"]
        if tr and re.fullmatch(r"\d{5}", tr[0]):
            keyed.append(k)
    if not keyed:
        raise RuntimeError("the tracker holds no row with a tracking number")
    groups: dict = {k: [] for k in keyed}
    for k, ln in enumerate(body):
        if not ln.strip():
            continue
        if k not in groups:
            if any(col((s + e) / 2) == "tracking" for s, e, _t in _tokens(ln)):
                raise RuntimeError(f"a tracking-column entry that is not a tracking number: {ln.strip()[:80]!r}")
            d = sorted((abs(k - t), t) for t in keyed)
            if len(d) > 1 and d[0][0] == d[1][0]:
                mine = {col((s + e) / 2) for s, e, _t in _tokens(ln)}
                own = [t for _far, t in d[:2] if 0 <= 2 * t - k < len(body) and 2 * t - k not in groups
                       and mine <= {col((s + e) / 2) for s, e, _t in _tokens(body[2 * t - k])}]
                if len(own) != 1:
                    raise RuntimeError(f"a line as near to two of the tracker's rows: {ln.strip()[:80]!r}")
                groups[own[0]].append(k)
            else:
                groups[d[0][1]].append(k)
        else:
            groups[k].append(k)
    out = []
    for t in keyed:
        cells: dict = {}
        for k in sorted(groups[t]):
            for s, e, tx in _tokens(body[k]):
                cells.setdefault(col((s + e) / 2), []).append(tx)
        out.append({c: " ".join(v) for c, v in cells.items()})
    return out


def _date(v) -> str | None:
    """'05/23/2022' or '4/28/2026' as an ISO day; '-' or blank as None; anything else refused."""
    v = (v or "").strip()
    if v in ("", "-"):
        return None
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", v)
    if not m:
        raise RuntimeError(f"a tracker date that is not mm/dd/yyyy: {v!r}")
    return _dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()


def counties(v: str) -> tuple[list, bool]:
    """'Liberty, Hardin & Jefferson' → (['Liberty', 'Hardin', 'Jefferson'], False); 'Jefferson (Offshore)' → offshore."""
    offshore = bool(re.search(r"\(\s*offshore\s*\)", v, re.I))
    v = re.sub(r"\(\s*offshore\s*\)", "", v, flags=re.I)
    names = [" ".join(x.split()) for x in re.split(r",|&|\band\b", v) if x.strip()]
    return names, offshore


def application(cells: dict, known: set) -> dict:
    """One tracker row as the store keeps it; RuntimeError on a row that does not read as one application."""
    tr = cells.get("tracking", "")
    if not re.fullmatch(r"\d{5}", tr):
        raise RuntimeError(f"a tracking number that is not five digits: {tr!r}")
    names, offshore = counties(cells.get("county", ""))
    bad = [n for n in names if countyplace._key(n) not in known]
    if not names or bad:
        raise RuntimeError(f"{tr}: counties the boundaries do not hold: {bad or cells.get('county')!r}")
    dists = [d.strip().upper() for d in re.split(r"[/,]", cells.get("district", "")) if d.strip()]
    if not dists or any(d not in _DISTRICTS for d in dists):
        raise RuntimeError(f"{tr}: districts {cells.get('district')!r}")
    wells = cells.get("wells", "")
    if not re.fullmatch(r"\d{1,2}", wells):
        raise RuntimeError(f"{tr}: injection wells {wells!r}")
    iv = re.fullmatch(r"\s*(\d[\d,]*)\s*['’]?\s*-\s*(\d[\d,]*)\s*['’]?\s*", cells.get("interval", ""))
    if not iv:
        raise RuntimeError(f"{tr}: interval {cells.get('interval')!r}")
    top, bottom = (int(x.replace(",", "")) for x in iv.groups())
    if not 1000 <= top < bottom <= 30000:
        raise RuntimeError(f"{tr}: interval {top}-{bottom} ft")
    # "Yes (withdrawn)", on two lines, from the tracker of 2026-12-07: a protest made and then withdrawn. It is kept as
    # a protest, with the withdrawal beside it, since the application was protested and "No" would say it never was.
    prot = " ".join((cells.get("protested") or "").split())
    if prot not in ("Yes", "No", "-", "", "Yes (withdrawn)"):
        raise RuntimeError(f"{tr}: protested {prot!r}")
    status = " ".join((cells.get("status") or "").split())
    if not status:
        raise RuntimeError(f"{tr}: no status")
    return {"tracking": tr, "counties": names, "offshore": offshore, "districts": dists,
            "formation": " ".join((cells.get("formation") or "").split()) or None, "wells": int(wells),
            "interval_ft": [top, bottom], "submitted": _date(cells.get("submitted")), "status": status,
            "protested": {"Yes": True, "No": False, "Yes (withdrawn)": True}.get(prot),
            "protest_withdrawn": prot == "Yes (withdrawn)", "hearing_referred": _date(cells.get("hearing")),
            "approved": _date(cells.get("approved")), "amends": None, "neighbours": []}


def amendments(rows: list, cells: list) -> None:
    """An '(Amendment)' row amends the earlier row of the same project name in the same counties: its tracking number
    is kept, the names are not."""
    def key(c: dict) -> str:
        return re.sub(r"[^a-z0-9]", "", re.sub(r"\(\s*amendment\s*\)", "", c.get("project", ""), flags=re.I).lower())
    for r, c in zip(rows, cells):
        if re.search(r"\(\s*amendment\s*\)", c.get("project", ""), re.I):
            base = [r2 for r2, c2 in zip(rows, cells) if r2 is not r and key(c2) == key(c)
                    and r2["counties"] == r["counties"] and not re.search(r"amendment", c2.get("project", ""), re.I)]
            if len(base) != 1:
                raise RuntimeError(f"{r['tracking']}: an amendment with {len(base)} applications it could amend")
            r["amends"] = base[0]["tracking"]


def last_updated(text: str) -> str:
    m = re.search(r"Last Updated:\s*(\d{1,2}/\d{1,2}/\d{4})", text)
    if not m:
        raise RuntimeError("the tracker states no 'Last Updated' date; nothing is written")
    return _date(m.group(1)) or ""


# ---------------------------------------------------------------- the fact sheets ---

def sheet_wells(text: str) -> list:
    out = []
    for ln in text.splitlines():
        m = _POS.search(ln)
        if not m:
            continue
        lat, lon = float(f"{m.group(1)}.{m.group(2)}"), float(f"{m.group(3)}.{m.group(4)}")
        if not (TX[0] < lat < TX[1] and TX[2] < lon < TX[3]):
            continue
        api, uic = _API.search(ln[:m.start()]), _UIC.search(ln[:m.start()])
        out.append({"lat": lat, "lon": lon, "api": f"42-{api.group(1)}-{api.group(2)}" if api else None,
                    "uic": uic.group(1) if uic else None})
    return out


def sheet_facts(text: str) -> dict:
    flat = " ".join(text.split())
    mmt = [float(x) for x in _MMT.findall(flat)]
    yrs = [int(x) for x in _PERIOD.findall(flat)] or [int(x) for x in _PER_YEAR.findall(flat)]
    i = min([p for p in (flat.find("AoR"), flat.lower().find("area of review")) if p >= 0] or [-1])
    aor = _SQMI.search(flat, i) if i >= 0 else None
    return {"wells": sheet_wells(text), "mmt_total": mmt[0] if mmt else None,
            "injection_years": yrs[0] if yrs else None, "aor_sq_mi": float(aor.group(1)) if aor else None}


def neighbours(path: str = countyplace.COUNTIES) -> dict:
    """{county key: [the counties that touch it, by name]} from the county boundaries, measured in EPSG:3083 with a
    100 m tolerance so a sliver between two digitised edges does not part neighbours."""
    from pyproj import Transformer                                  # noqa: PLC0415
    from shapely.geometry import shape                              # noqa: PLC0415
    from shapely.ops import transform                               # noqa: PLC0415
    to_m = Transformer.from_crs(4326, 3083, always_xy=True).transform
    with open(path, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    geo = {}
    for f in feats:
        p = f.get("properties") or {}
        n = p.get("NAME") or p.get("name")
        if n:
            geo[n] = transform(to_m, shape(f["geometry"]))
    out = {}
    for n, g in geo.items():
        b = g.buffer(100.0)
        out[countyplace._key(n)] = sorted(m for m, h in geo.items() if m != n and b.intersects(h))
    return out


# ---------------------------------------------------------------- the build ---

def build() -> dict:
    os.makedirs(RAW, exist_ok=True)
    link = agree(lambda: _page(PAGE), tracker_link, "RRC's CO2 storage page's tracker link")
    projects = agree(lambda: _page(NOTICES), notice_projects, "RRC's CO2 storage notices")
    docs = {"tracker": _pdf(link, RAW, "tracker.pdf")}
    text = pdf_text(os.path.join(RAW, docs["tracker"]["file"]))
    updated = last_updated(text)
    cells = tracker_cells(text)
    off = countyplace.miles_outside()
    with open(countyplace.COUNTIES, encoding="utf-8") as fh:
        gj = json.load(fh)
    known = {countyplace._key((f.get("properties") or {}).get("NAME") or (f.get("properties") or {}).get("name"))
             for f in gj["features"]}
    apps = [application(c, known) for c in cells]
    amendments(apps, cells)
    nb = neighbours()
    for a in apps:
        own = {countyplace._key(c) for c in a["counties"]}
        a["neighbours"] = sorted({m for c in a["counties"] for m in nb.get(countyplace._key(c), [])
                                  if countyplace._key(m) not in own})
    if len({a["tracking"] for a in apps}) != len(apps):
        raise RuntimeError("a tracking number on two of the tracker's rows; nothing is written")
    if len(apps) < MIN_APPLICATIONS:
        raise RuntimeError(f"the tracker holds {len(apps)} applications, fewer than {MIN_APPLICATIONS}; nothing is written")
    by_tr = {a["tracking"]: a for a in apps}
    noticed = []
    for permit, status, url in projects:
        app = by_tr.get(permit)
        if app is None:
            raise RuntimeError(f"permit {permit} is noticed but not on the tracker of {updated}; nothing is written")
        d = _pdf(url, RAW, f"fact_sheet_{permit}.pdf")
        f = sheet_facts(pdf_text(os.path.join(RAW, d["file"])))
        if not f["wells"]:
            raise RuntimeError(f"permit {permit}'s fact sheet states no well position; nothing is written")
        for w in f["wells"]:
            miles = [off(c, w["lat"], w["lon"]) for c in app["counties"]]
            held = [m for m in miles if m is not None]
            if not app["offshore"] and (not held or min(held) > countyplace.CONFLICT_MI):
                raise RuntimeError(f"permit {permit}: a well at {w['lat']}, {w['lon']} lies more than "
                                   f"{countyplace.CONFLICT_MI} mi outside {app['counties']}; nothing is written")
        noticed.append({"tracking": permit, "notice_status": status, "wells": f["wells"], "mmt_total": f["mmt_total"],
                        "injection_years": f["injection_years"], "aor_sq_mi": f["aor_sq_mi"], "fact_sheet": d})
    with open(os.path.join(RAW, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"page": PAGE, "notices": NOTICES,
                   "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "files": [docs["tracker"]] + [p["fact_sheet"] for p in noticed]}, fh, indent=1)
    by_status: dict = {}
    for a in apps:
        by_status[a["status"]] = by_status.get(a["status"], 0) + 1
    return {
        "meta": {
            "version": VERSION,
            "retrieved": _dt.date.today().isoformat(),
            "published": updated,
            "source": PAGE,
            "notices": NOTICES,
            "source_name": "Railroad Commission of Texas, Class VI Application Tracker and Notices for CO2 Geologic Storage",
            "primacy": PRIMACY,
            "rule": "16 TAC chapter 5, subchapter B (Geologic Storage and Associated Injection of Anthropogenic Carbon)",
            "tracker": docs["tracker"],
            "applications": len(apps),
            "by_status": dict(sorted(by_status.items(), key=lambda kv: (-kv[1], kv[0]))),
            "noticed_projects": len(noticed),
            "noticed_wells": sum(len(p["wells"]) for p in noticed),
            "counties_with_an_application": len({c for a in apps for c in a["counties"]}),
            "kept": "each application's tracking number, counties and the counties that touch them, districts, "
                    "formation, injection wells, interval, submittal date, status in RRC's words, protested, "
                    "referred-to-hearing and approval dates and what an amendment amends; for each noticed project its notice status, each injection well's position "
                    "and API and UIC numbers where the sheet gives them, the CO2 planned in all and the injection years, "
                    "and the area of review; each document's address, length and sha256",
            "not_kept": "the operator's and the project's names, the well names (some are a surface owner's or a "
                        "lease's name), the ranch, survey, abstract, block and section a sheet names, and the docket "
                        "number",
            "note": "an application is not a permit and a permit is not injection; the tonnage is what the operator "
                    "plans, and the area of review is the operator's modelled reach for finding and fixing wells, "
                    "re-evaluated every five years: not a plume boundary, an easement or a finding about any tract in "
                    "it. A tracker-only application has no position here, and is said by its county alone",
        },
        "applications": apps,
        "projects": noticed,
    }


def main() -> int:
    store = build()
    storeio.write_json(OUT_PATH, store)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['applications']} applications on the tracker of {m['published']} ({m['by_status']}), "
          f"{m['noticed_projects']} noticed projects with {m['noticed_wells']} wells placed, "
          f"{m['counties_with_an_application']} counties")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
