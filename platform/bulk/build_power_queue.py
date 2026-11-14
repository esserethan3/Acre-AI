#!/usr/bin/env python3
"""
build_power_queue — ERCOT's generation interconnection queue by county, the
layer energy_bulk.py reads locally:

    python3 platform/bulk/build_power_queue.py            # from the workbook on disk
    python3 platform/bulk/build_power_queue.py --fetch    # pull the newest GIS Report first

    data/ercot/GIS_Report_<Month><Year>.xlsx     ERCOT's monthly Generator
                                                 Interconnection Status report
                                                 (MIS report type 15933, public)
    data/ercot/queue_by_county.json              per county: the active queue's
                                                 megawatts and project count, by
                                                 fuel and by study phase, the share
                                                 with a signed interconnection
                                                 agreement, and the largest project
    data/ercot/queue_by_county.meta.json         provenance and the caveats

What the report is: every generation and storage project asking ERCOT for a
grid connection, with its county, fuel, megawatts, study phase (screening,
full interconnection study, interconnection agreement signed) and projected
commercial date. The report locates a project by its point of interconnection
— a substation or line name, not a coordinate — so this layer is by county:
what is queued in the county, not how far the nearest queued project is.
A queue is not a build: most screened projects never sign, so the sentence
separates megawatts with an agreement from megawatts asking. Large-load
(data-center) requests are a different ERCOT process and not in this report.
"""
from __future__ import annotations
import argparse, collections, datetime, glob, json, os, re, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ERCOT = os.path.join(ROOT, "data", "ercot")
OUT = os.path.join(ERCOT, "queue_by_county.json")
META = os.path.join(ERCOT, "queue_by_county.meta.json")
LISTING = "https://www.ercot.com/misapp/servlets/IceDocListJsonWS?reportTypeId=15933"
DOWNLOAD = "https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId={doc}"
UA = {"User-Agent": "Mozilla/5.0 (acre-power)"}

FUEL_GROUP = {"SOL": "solar", "SOLAR": "solar", "WIN": "wind", "WIND": "wind", "GAS": "gas", "NATURAL GAS": "gas", "NG": "gas",
              "BAT": "battery", "BATTERY": "battery", "ESS": "battery", "STORAGE": "battery", "NUC": "nuclear", "NUCLEAR": "nuclear",
              "COAL": "coal", "COA": "coal", "BIO": "biomass", "BIOMASS": "biomass", "HYD": "hydro", "HYDRO": "hydro", "OTH": "other"}
PHASE_RANK = ("screening", "full study", "agreement")


def fetch(dest_dir: str = ERCOT) -> str:
    """The newest GIS Report on ERCOT's MIS, by publish date."""
    with urllib.request.urlopen(urllib.request.Request(LISTING, headers=UA), timeout=120) as r:
        docs = json.loads(r.read())["ListDocsByRptTypeRes"]["DocumentList"]
    docs = [d["Document"] for d in docs if d["Document"].get("Extension") == "xlsx"]
    newest = max(docs, key=lambda d: d.get("PublishDate", ""))
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, newest["FriendlyName"] + ".xlsx")
    with urllib.request.urlopen(urllib.request.Request(DOWNLOAD.format(doc=newest["DocID"]), headers=UA), timeout=300) as r, open(dest, "wb") as fh:
        fh.write(r.read())
    print(f"  {os.path.basename(dest)} ({os.path.getsize(dest) / 1e6:.1f} MB, published {newest.get('PublishDate', '')[:10]})")
    return dest


def newest_report(dest_dir: str = ERCOT) -> str | None:
    files = sorted(glob.glob(os.path.join(dest_dir, "GIS_Report_*.xlsx")), key=os.path.getmtime)
    return files[-1] if files else None


TECH_GROUP = {"BA": "battery", "PV": "solar", "WT": "wind", "GT": "gas", "CC": "gas", "IC": "gas", "ST": "steam", "OT": "other"}


def fuel_group(fuel, technology) -> str:
    """ERCOT files a battery as fuel OTH with technology BA, so the technology
    code decides first and the fuel code settles the rest."""
    t = str(technology or "").strip().upper()
    f = str(fuel or "").strip().upper()
    if t in TECH_GROUP and TECH_GROUP[t] not in ("steam", "other"):
        return TECH_GROUP[t]
    if f in FUEL_GROUP and FUEL_GROUP[f] != "other":
        return FUEL_GROUP[f]
    if t == "ST" and f in ("GAS", "NG"):
        return "gas"
    return FUEL_GROUP.get(f, "other")


def phase_of(text) -> str:
    """ERCOT's GIM study phase text ("SS Completed, FIS Started, IA Not
    Signed") -> screening / full study / agreement."""
    s = str(text or "").upper()
    if "IA SIGNED" in s and "NOT SIGNED" not in s:
        return "agreement"
    if "FIS COMPLETE" in s or "FIS STARTED" in s:
        return "full study"
    return "screening"


def _rows(ws) -> list:
    """Rows of a project-details sheet from the header that carries INR and County."""
    rows = list(ws.iter_rows(values_only=True))
    hi = next((i for i, r in enumerate(rows) if r and any(c == "INR" for c in r) and any(c == "County" for c in r)), None)
    if hi is None:
        return []
    hdr = [str(c).strip() if c is not None else "" for c in rows[hi]]
    col = {name: i for i, name in enumerate(hdr)}
    out = []
    for r in rows[hi + 1:]:
        if not r or r[col["INR"]] in (None, "") or not re.match(r"^\d{2}INR", str(r[col["INR"]])):
            continue
        out.append({name: r[i] for name, i in col.items() if name})
    return out


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _date(v) -> str | None:
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.strftime("%Y-%m")
    s = str(v or "").strip()
    m = re.search(r"(20\d\d)", s)
    return f"{m.group(1)}" if m else None


def summarise(large: list, small: list) -> tuple[dict, dict]:
    by: collections.defaultdict = collections.defaultdict(lambda: {"mw": 0.0, "n": 0, "ia_mw": 0.0, "ia_n": 0, "fuel_mw": collections.defaultdict(float),
                                                 "phase_mw": collections.defaultdict(float), "cod": [], "top": None})
    dropped: dict = {}
    for size, rows in (("large", large), ("small", small)):
        for r in rows:
            county = str(r.get("County") or "").strip()
            if not county:
                continue
            mw = _num(r.get("Capacity (MW)"))
            if mw <= 0:
                # 80 of the report's 1,810 rows carry no positive capacity, and
                # they are two kinds of thing, neither of them queued generation:
                #   * a wind REPOWER, whose capacity column is the NET CHANGE in
                #     nameplate from replacing turbines — "Trinity Hills Wind
                #     repower", -27 MW, in Young County, with a signed agreement
                #   * a zero-capacity filing (65 of them, mostly "... SLF")
                # Summed, the first kind subtracts. Young read "2,177 MW in 8
                # projects, -27 MW with a signed agreement" on all 15,017 of its
                # parcels — a signed-agreement subtotal below zero, and a repower
                # counted as the county's eighth queued project. Neither row is
                # new capacity, so neither is counted as any; how many were left
                # out is carried into the meta rather than quietly dropped.
                dropped[county] = dropped.get(county, 0) + 1
                continue
            group = fuel_group(r.get("Fuel"), r.get("Technology"))
            ph = "agreement" if _date(r.get("IA Signed")) else phase_of(r.get("GIM Study Phase"))
            b = by[county]
            b["mw"] += mw; b["n"] += 1
            b["fuel_mw"][group] += mw
            b["phase_mw"][ph] += mw
            if ph == "agreement":
                b["ia_mw"] += mw; b["ia_n"] += 1
            cod = _date(r.get("Projected COD"))
            if cod:
                b["cod"].append(cod)
            if b["top"] is None or mw > b["top"]["mw"]:
                b["top"] = {"name": str(r.get("Project Name") or "").strip(), "fuel": group, "mw": round(mw, 1), "cod": cod,
                            "phase": ph, "size": size}
    out = {}
    for county, b in by.items():
        cods = sorted(b["cod"])
        out[county] = {"queue_mw": round(b["mw"]), "queue_n": b["n"], "ia_mw": round(b["ia_mw"]), "ia_n": b["ia_n"],
                       "fuel_mw": {k: round(v) for k, v in sorted(b["fuel_mw"].items(), key=lambda kv: -kv[1])},
                       "phase_mw": {k: round(v) for k, v in b["phase_mw"].items()},
                       "cod_first": cods[0] if cods else None, "cod_median": cods[len(cods) // 2] if cods else None,
                       "top": b["top"]}
    return out, dropped


def build(path: str | None = None) -> dict:
    import openpyxl
    path = path or newest_report()
    if not path:
        raise SystemExit("no GIS report on disk — run with --fetch")
    wb = openpyxl.load_workbook(path, read_only=True)
    large = _rows(wb["Project Details - Large Gen"]) if "Project Details - Large Gen" in wb.sheetnames else []
    small = _rows(wb["Project Details - Small Gen"]) if "Project Details - Small Gen" in wb.sheetnames else []
    summ, dropped = summarise(large, small)
    m = re.search(r"GIS_Report_([A-Za-z]+)(\d{4})", os.path.basename(path))
    as_of = f"{m.group(2)}-{datetime.datetime.strptime(m.group(1), '%B').month:02d}" if m else None
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(summ, fh, indent=1, sort_keys=True)
    meta = {"source": f"ERCOT Generator Interconnection Status (GIS) Report, {os.path.basename(path)} (MIS report type 15933)",
            "licence": "ERCOT public market information; the report's own disclaimer applies (a queue is not a commitment to build)",
            "as_of": as_of, "retrieved": datetime.date.today().isoformat(),
            "projects_large": len(large), "projects_small": len(small), "counties": len(summ),
            # a capacity-reducing amendment is a negative row in ERCOT's report; it is
            # not new generation, so it is not summed into any county's queued MW
            "dropped_nonpositive_rows": sum(dropped.values()), "dropped_by_county": dropped,
            "queue_mw_total": round(sum(v["queue_mw"] for v in summ.values())),
            "ia_mw_total": round(sum(v["ia_mw"] for v in summ.values())),
            "unit": "county; the report locates a project by its point of interconnection (a substation or line), not a coordinate",
            "not_in_it": "large-load (data-center) interconnection requests, which ERCOT tracks separately; inactive and cancelled projects"}
    with open(META, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"  {len(large):,} large + {len(small):,} small projects -> {len(summ)} counties, "
          f"{meta['queue_mw_total']:,} MW queued ({meta['ia_mw_total']:,} MW with an agreement) as of {as_of}")
    return summ


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args()
    path = fetch() if a.fetch else None
    build(path)


if __name__ == "__main__":
    main()
