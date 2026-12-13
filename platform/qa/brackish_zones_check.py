"""The brackish_band row's salinity zones by depth, re-read at each golden parcel from TWDB's BRACS Access database, apart
from build_bracs.py (which reads the database with access_parser) and bracs.py (round 7, step 64).

mdbtools, an Access reader of its own, reads two tables by named columns: the owner, address, directions, remarks and
initials columns are never asked for.

    tblWell_Location   WELL_ID, STATE_NAME, LATDD, LONGDD
    tblWell_Geology    WELL_ID, HYDROCHEMICAL_TDS_ZONE, DEPTH_TOP, DEPTH_BOTTOM, STRATIGRAPHIC_NAME, HYDROGEOLOGIC_NAME

Each read is held to the table's own row count (mdb-count). The database comes zipped, as TWDB publishes it; it is unzipped
to a temporary folder (about 720 MB) and deleted after. Install: `apt-get install mdbtools` (1.0 here).

At each parcel, among the wells TWDB places in Texas, within 5 mi of the centroid along the GRS80 ellipsoid:
- the wells with salinity zones by depth;
- those with an interval in TWDB's band, its slightly and moderately saline classes;
- the nearest such well's first interval in the band, with the unit or units its picks name;
- the median, lowest and highest top of each such well's first interval in the band.

A well's picks are merged as the zones run: consecutive picks of one class whose depths meet or overlap make one interval.
The interval keeps its top piece's unit and, where its pieces name more than one, its bottom piece's too. A pick of class
Unknown, or with no top, is left out. The reader writes the row's figures as the row phrases them and says which the row
as rendered carries.

    python3 platform/qa/brackish_zones_check.py platform/etl/golden/oilfield_parcels.json \\
        data/water/raw/bracs/dbBracs_Public_01272025.zip OUT.json
"""
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import zipfile
from typing import cast

import qa_common as qa

STORE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water",
                     "bracs.json")
CLASSES = ("Fresh", "Slightly Saline", "Moderately Saline", "Very Saline", "Brine")
BAND = ("Slightly Saline", "Moderately Saline")
SEP = "\x1f"                    # a delimiter no name or class holds
QUERIES = {
    "tblWell_Location": ("WELL_ID", "STATE_NAME", "LATDD", "LONGDD"),
    "tblWell_Geology": ("WELL_ID", "HYDROCHEMICAL_TDS_ZONE", "DEPTH_TOP", "DEPTH_BOTTOM", "STRATIGRAPHIC_NAME", "HYDROGEOLOGIC_NAME"),
}


def read_table(db: str, table: str, cols: tuple, work: str) -> list[list[str]]:
    """The named columns of every row, held to the table's own count."""
    q = os.path.join(work, f"{table}.sql")
    out = os.path.join(work, f"{table}.txt")
    with open(q, "w", encoding="utf-8") as fh:
        fh.write(f"SELECT {', '.join(cols)} FROM {table}\ngo\n")
    subprocess.run(["mdb-sql", "-H", "-F", "-P", "-d", SEP, "-i", q, "-o", out, db], check=True)
    rows = []
    with open(out, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            f = line.split(SEP)
            if len(f) != len(cols):
                raise SystemExit(f"{table}: a row with {len(f)} fields where {len(cols)} were asked for; nothing is compared")
            rows.append(f)
    n = int(subprocess.run(["mdb-count", db, table], check=True, capture_output=True, text=True).stdout.strip())
    if n != len(rows):
        raise SystemExit(f"{table}: {len(rows):,} rows read where the table counts {n:,}; nothing is compared")
    return rows


def _int(v: str):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def merged(picks: list) -> list:
    """[[top, bottom or None, class, top unit, (bottom unit where they differ)]] in depth order."""
    picks = sorted(picks, key=lambda p: (p[0], p[1] if p[1] is not None else float("inf")))
    out, names = [], []
    for top, bottom, cls, unit in picks:
        last = out[-1] if out else None
        if last and last[2] == cls and last[1] is not None and top <= last[1]:
            last[1] = None if bottom is None else max(last[1], bottom)
            names[-1].append(unit)
        else:
            out.append([top, bottom, cls, unit])
            names.append([unit])
    for z, ns in zip(out, names):
        if len(set(ns)) > 1:
            z.append(ns[-1])
    return out


def unit_text(z: list) -> str:
    top = z[3]
    if len(z) < 5:
        return f" ({top})" if top else ""
    base = z[4]
    if top and base:
        return f" ({top} at its top and base)" if top == base else f" (from the {top} to the {base})"
    if top:
        return f" (its top in the {top})"
    return f" (its base in the {base})" if base else ""


def dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / qa.MILE:,.1f} mi"


def span(top, bottom) -> str:
    return f"{top:,.0f}–{bottom:,.0f} ft" if bottom is not None else f"below {top:,.0f} ft"


def phrases(near: list, county: str | None) -> list[str]:
    """The row's zone figures, as the row phrases them, from [(metres, merged zones)] nearest first."""
    if not near:
        return []
    where = f" of the centroid{' in ' + county + ' County' if county else ''}"
    firsts = [(m, sorted((z for z in zs if z[2] in BAND), key=lambda z: z[0])[0]) for m, zs in near if any(z[2] in BAND for z in zs)]
    if not firsts:
        if len(near) == 1:
            return [f"the one BRACS well with TWDB's salinity zones by depth within 5 mi{where} shows no interval in the band"]
        return [f"none of the {len(near):,} BRACS wells with TWDB's salinity zones by depth within 5 mi{where} shows an interval in the band"]
    m, z = firsts[0]
    who = "the one BRACS well" if len(near) == 1 else f"{len(firsts):,} of the {len(near):,} BRACS wells"
    out = [f"{who} with TWDB's salinity zones by depth within 5 mi{where} show{'s' if len(firsts) == 1 else ''} an interval in the band — "
           f"{'at' if len(firsts) == 1 else 'the nearest'} {dist(m)}, {z[2].lower()} {span(z[0], z[1])}{unit_text(z)}"]
    tops = [z[0] for _m, z in firsts]
    if len(tops) > 1:
        out.append(f"across those wells the band's first interval tops at a median {statistics.median(tops):,.0f} ft "
                   f"({min(tops):,.0f} ft to {max(tops):,.0f} ft)")
    return out


def database_said(zpath: str, meta: dict | None) -> tuple[bool, str]:
    """Whether the database held is the file the store names, and the words that say so (2026-12-13). TWDB names
    each release of the database for its day, so the name tells one release from the next; the store's meta records
    no hash of it, and nothing else of the store is read."""
    name = os.path.basename(zpath)
    if not meta or not meta.get("source_url"):
        return False, f"the database held is {name}, held to no store: none names a database"
    named = str(meta["source_url"]).rsplit("/", 1)[-1]
    if name == named:
        return True, f"the database held is {name}, the file the store names (TWDB's release of {meta.get('release')})"
    return False, (f"the database held is {name}: NOT the file the store names ({named}). A row that differs may "
                   "differ by the release")


def main() -> int:
    golden, zpath, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    print(database_said(zpath, qa.store_meta(STORE))[1])
    work = tempfile.mkdtemp(prefix="bracs_zones_")
    try:
        with zipfile.ZipFile(zpath) as z:
            name = next(n for n in z.namelist() if n.lower().endswith((".accdb", ".mdb")))
            need = z.getinfo(name).file_size
            if shutil.disk_usage(work).free < need + 200 * 2 ** 20:
                raise SystemExit(f"{need / 2 ** 20:,.0f} MB is needed to unzip {name}; free some disk first")
            db = z.extract(name, work)
        loc = read_table(db, "tblWell_Location", QUERIES["tblWell_Location"], work)
        geo = read_table(db, "tblWell_Geology", QUERIES["tblWell_Geology"], work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    wells = {}
    for wid, state, lat, lon in loc:
        try:
            if state.strip().lower() == "texas":
                wells[int(wid)] = (float(lat), float(lon))
        except ValueError:
            continue
    picks: dict[int, list] = {}
    for wid, cls, top, bottom, strat, hydro in geo:
        w, t = _int(wid), _int(top)
        if w not in wells or cls.strip() not in CLASSES or t is None:
            continue
        picks.setdefault(cast(int, w), []).append((t, _int(bottom), cls.strip(), (hydro.strip() or strat.strip() or None)))
    zones = {w: merged(p) for w, p in picks.items()}
    print(f"{len(loc):,} well rows ({len(wells):,} in Texas), {len(geo):,} geology rows, {len(zones):,} wells with zones")
    results = []
    for name, p in qa.parcels(golden).items():
        rec = p["record"]
        la, lo = rec["location.lat"], rec["location.lon"]
        near = sorted((qa.hav(la, lo, *wells[w]), zs) for w, zs in zones.items()
                      if abs(wells[w][0] - la) < 0.08 and qa.hav(la, lo, *wells[w]) < 5 * qa.MILE)
        line = p["lines"].get("brackish_band")
        ph = phrases(near, rec.get("parcel.county"))
        if ph:
            results.append({**qa.compare(name, "brackish_band", line, ph), "wells_with_zones": len(near)})
        else:                                   # no ladder within 5 mi: the row must say nothing of zones
            ok = "salinity zones by depth" not in (line or "")
            results.append({"parcel": name, "row": "brackish_band", "wells_with_zones": 0, "agrees": ok,
                            "found": [] if ok else ["the row speaks of zones where none lie within 5 mi"]})
    return qa.report(results, out_path)


if __name__ == "__main__":
    sys.exit(main())
