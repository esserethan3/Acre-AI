#!/usr/bin/env python3
"""TCEQ's Water Districts Database, district by district, for the pilot
counties → data/water/district_registry.json: which public water systems and
which certificates each district holds, on identifiers only.

What. Each district's WDD record (www14.tceq.texas.gov/iwud, "DetailDistrict")
carries a table "Associated Public Water Systems" — PWS name, PWS ID, status,
CCN, utility name — and a table "Associated Utility Systems" — utility name,
status, CCN — beside the district's type, functions, counties (with the
primary one flagged), responsible party and activity status. That is TCEQ
stating, in its own registry, that district N operates system TXnnnnnnn
under certificate C. It is the crosswalk the boundary layers cannot give:
the PUC's CCN data carries no PWS id and SDWIS carries no CCN.

Which districts. WDD's own district list, filtered by county
("PopUpListDistricts" with a CountyCode), names every district the registry
places in that county — including one headquartered next door (Green Valley
SUD, Guadalupe) and the authorities (GBRA, the Edwards Aquifer Authority) —
with its number and activity status. The active and inactive districts on
the six pilot counties' lists are read, record by record. TCEQ's District
Count Report for each county (every district touching it, by type and
status) is read beside the lists and the store compares the two. TCEQ's
district boundary layer (data/water/water_districts.json) is kept as a
cross-check only: a registry district the layer does not carry, and a layer
number the registry does not know (a transposed digit is one way), are both
listed.

How a link is judged. On identifiers only, against what this platform holds:

    ACCEPTED    both identifiers well-formed and held — the PWS id in SDWIS's
                Texas inventory (data/pws/systems.json), the CCN in the PUC's
                water or sewer CCN layer; written into the relationship table
                as VERIFIED.
    UNRESOLVED  well-formed and not held (a PWS SDWIS no longer lists, a CCN
                the held layers do not carry), or a water system paired with
                a certificate the PUC layers hold only as SEWER — kept with
                the reason, never written as a link.
    REJECTED    an identifier missing or malformed; counted with the reason.

The district number is the registry's own identifier and is held because the
registry lists it.

A certificate is typed by the layer that holds it, never by the utility's
name: a CCN in the water layer is a water CCN, in the sewer layer a sewer
CCN. The PWS row's CCN is taken as the system's certificate only when it is a
water CCN.

What it is not. A registry row says who holds what. It is not a service
commitment, not a statement that a parcel inside the district is served, and
not the district's rates.

Usage:
  python3 platform/bulk/build_district_registry.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html as _html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter

VERSION = "district-registry-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "district_registry.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "district_registry")
DISTRICTS = os.path.join(ROOT, "data", "water", "water_districts.json")
WDD = "https://www14.tceq.texas.gov/iwud"
UA = "Mozilla/5.0 (ACRE AI; water district registry)"
PILOT = {"BEXAR": 15, "COMAL": 46, "GILLESPIE": 86, "HAYS": 105, "KENDALL": 130, "KERR": 133}
SOURCE = "TCEQ Water Districts Database, district record"


def _get(url: str, data: bytes | None = None) -> str:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read().decode("utf-8", "replace")


def _cached(name: str, url: str, download: bool, data: bytes | None = None) -> str | None:
    path = os.path.join(RAW, name)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    if not download:
        return None
    s = _get(url, data)
    os.makedirs(RAW, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(s)
    time.sleep(0.3)
    return s


def _cells(row_html: str) -> list[str]:
    return [" ".join(_html.unescape(re.sub(r"<[^>]+>", " ", x)).split()) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row_html, flags=re.S)]


def _rows(s: str) -> list[list[str]]:
    return [_cells(r) for r in re.findall(r"<tr.*?</tr>", s, flags=re.S)]


def list_match(s: str, number: str) -> dict | None:
    """The row of a ListDistricts page whose district number is `number`
    (leading zeros aside), preferring one that is not dissolved."""
    want = number.lstrip("0")
    hits = []
    for r in re.findall(r"<tr.*?</tr>", s, flags=re.S):
        c = _cells(r)
        link = re.findall(r'href="([^"]*DetailDistrict[^"]*)"', r)
        if link and len(c) >= 4 and c[2].lstrip("0") == want:
            m = re.search(r"ID=(\d+)", link[0])
            hits.append({"name": c[1], "number": c[2], "status": c[3], "wdd_id": m.group(1) if m else None, "href": _html.unescape(link[0])})
    hits.sort(key=lambda h: "DISSOLVED" in h["status"].upper())
    return hits[0] if hits else None


def parse_record(s: str) -> dict:
    """A district record page → its tables and properties."""
    rows = _rows(s)
    out = {"pws": [], "utilities": [], "counties": [], "functions": [], "props": {}}
    mode = None
    for c in rows:
        cc = [x for x in c]
        head = [x for x in cc if x]
        if head[:5] == ["PWS Name", "PWSID", "Status", "CCN", "Utility Name"]:
            mode = "pws"; continue
        if head[:3] == ["Utility Name", "Status", "CCN"]:
            mode = "utilities"; continue
        if head[:3] == ["Code", "County Name", "Primary"]:
            mode = "counties"; continue
        if head[:2] == ["Function", "Entry Date"]:
            mode = "functions"; continue
        if any("occurrences retrieved" in x.lower() or "occurrences retrieved" in x.lower() for x in head) or (head and head[0] in ("Activity", "Counties", "Functions", "Associated Utility Systems")):
            mode = None
            continue
        if mode == "pws" and len(head) >= 3:
            vals = cc[1:6] if len(cc) >= 6 else (cc + [""] * 6)[1:6]
            out["pws"].append({"pws_name": vals[0], "pwsid": vals[1], "status": vals[2], "ccn": vals[3], "utility": vals[4]})
        elif mode == "utilities" and len(head) >= 2:
            vals = [x for x in cc if x]
            out["utilities"].append({"utility": vals[0], "status": vals[1] if len(vals) > 1 else "", "ccn": vals[-1] if len(vals) > 2 else ""})
        elif mode == "counties" and len(head) >= 2:
            vals = [x for x in cc if x]
            out["counties"].append({"code": vals[0], "county": vals[1], "primary": (vals[2] if len(vals) > 2 else "") == "Y"})
        elif mode == "functions" and head:
            out["functions"].append({"function": head[0], "entered": head[1] if len(head) > 1 else None})
        if len(head) >= 2 and head[0].endswith(":") and head[0][:-1] not in out["props"]:
            out["props"][head[0][:-1]] = head[1]
    t = " ".join(_html.unescape(re.sub(r"<[^>]+>", " ", s)).split())
    m = re.search(r"District Name:\s*(.+?)\s*\((\d+)\)", t)
    out["name"], out["number"] = (m.group(1), m.group(2)) if m else (None, None)
    for lab in ("Activity Status", "Activity Reason", "Creation Date", "Last Registration Date"):
        m = re.search(re.escape(lab) + r":\s*\|?\s*([A-Z0-9/ \-]+?)\s*\|", " | ".join(" ".join(r) for r in rows))
        if m and lab not in out["props"]:
            out["props"][lab] = m.group(1).strip()
    return out


def count_report(s: str) -> dict:
    """TCEQ's District Count Report for one county: {type: {active, inactive, unknown, dissolved}}."""
    out = {}
    for c in _rows(s):
        v = [x for x in c if x]
        if len(v) == 5 and all(re.match(r"^\d+$", x) for x in v[1:]) and not v[0].startswith("Total"):
            out[v[0]] = {"active": int(v[1]), "inactive": int(v[2]), "unknown": int(v[3]), "dissolved": int(v[4])}
    return out


def _ids(v) -> str:
    return re.sub(r"\s+", "", str(v or "")).upper()


def held() -> dict:
    """The identifiers this platform holds: PWS ids, water and sewer CCN numbers, district numbers."""
    def load(p):
        if not os.path.exists(p):
            return {}
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    pws = set(((load(os.path.join(ROOT, "data", "pws", "systems.json"))).get("systems") or {}).keys())
    ccn = {}
    for layer in ("ccn_water", "ccn_sewer"):
        d = load(os.path.join(ROOT, "data", "overlays", layer + ".geojson"))
        ccn[layer] = {_ids((f.get("properties") or {}).get("CCN_NO")) for f in d.get("features", [])} - {""}
        ccn[layer + "_names"] = {}
        for f in d.get("features", []):
            p = f.get("properties") or {}
            ccn[layer + "_names"].setdefault(_ids(p.get("CCN_NO")), p.get("UTILITY") or "")
    dist = set((load(DISTRICTS).get("districts") or {}).keys())
    return {"pws": pws, "ccn_water": ccn["ccn_water"], "ccn_sewer": ccn["ccn_sewer"], "district": dist,
            "names": {"ccn_water": ccn["ccn_water_names"], "ccn_sewer": ccn["ccn_sewer_names"],
                      "pws": {k: (v.get("name") or "") for k, v in ((load(os.path.join(ROOT, "data", "pws", "systems.json"))).get("systems") or {}).items()}}}


def judge(number: str, name: str, rec: dict, h: dict, url: str, read: str | None) -> list[dict]:
    """The links one district record states, each judged on identifiers."""
    out = []
    ev = {"source": SOURCE, "district": number, "url": url, "read": read}

    def link(kind, a, b, status, why=None, **extra):
        r = {"id": f"{kind}:{a['id']}:{b['id']}", "kind": kind, "a": a, "b": b, "status": status, "evidence": [dict(ev, **extra)]}
        if why:
            r["why"] = why
        out.append(r)
    dnum = number.zfill(7)
    d = {"type": "district", "id": dnum, "name": name}
    for p in rec.get("pws") or []:
        raw = _ids(p.get("pwsid"))
        pid = ("TX" + raw) if re.match(r"^\d{7}$", raw) else raw if re.match(r"^TX\d{7}$", raw) else None
        row_note = {"pws_name_as_stated": p.get("pws_name"), "pws_status_as_stated": p.get("status"), "utility_as_stated": p.get("utility")}
        if not pid:
            link("district<->pws", d, {"type": "pws", "id": raw or "?", "name": p.get("pws_name") or ""}, "REJECTED", f"malformed or missing PWS id ({p.get('pwsid')!r})", **row_note)
            continue
        b = {"type": "pws", "id": pid, "name": h["names"]["pws"].get(pid) or p.get("pws_name") or ""}
        link("district<->pws", d, b, "ACCEPTED" if pid in h["pws"] and dnum in h["district"] else "UNRESOLVED",
             None if pid in h["pws"] and dnum in h["district"] else ("PWS id not in the held SDWIS inventory" if pid not in h["pws"] else "district not in the held boundary layer"), **row_note)
        c = _ids(p.get("ccn"))
        if not c:
            continue
        if not re.match(r"^[A-Z]?\d{4,5}$", c):
            link("ccn_water<->pws", {"type": "ccn_water", "id": c, "name": ""}, b, "REJECTED", f"malformed CCN ({p.get('ccn')!r})", **row_note)
        elif c in h["ccn_water"]:
            link("ccn_water<->pws", {"type": "ccn_water", "id": c, "name": h["names"]["ccn_water"].get(c, "")}, b,
                 "ACCEPTED" if pid in h["pws"] else "UNRESOLVED", None if pid in h["pws"] else "PWS id not in the held SDWIS inventory", **row_note)
        elif c in h["ccn_sewer"]:
            link("ccn_water<->pws", {"type": "ccn_water", "id": c, "name": ""}, b, "UNRESOLVED",
                 "the PUC layers hold this CCN only as a SEWER certificate; a water system is not linked to a sewer certificate as its water CCN", **row_note)
        else:
            link("ccn_water<->pws", {"type": "ccn_water", "id": c, "name": ""}, b, "UNRESOLVED", "CCN not in either held PUC CCN layer (cancelled, transferred or newer than the layer)", **row_note)
    for u in rec.get("utilities") or []:
        c = _ids(u.get("ccn"))
        note = {"utility_as_stated": u.get("utility"), "utility_status_as_stated": u.get("status")}
        if not re.match(r"^[A-Z]?\d{4,5}$", c or ""):
            link("district<->ccn", d, {"type": "ccn", "id": c or "?", "name": ""}, "REJECTED", f"malformed or missing CCN ({u.get('ccn')!r})", **note)
            continue
        typed = [t for t in ("ccn_water", "ccn_sewer") if c in h[t]]
        if not typed:
            link("district<->ccn", d, {"type": "ccn", "id": c, "name": ""}, "UNRESOLVED", "CCN not in either held PUC CCN layer, so neither water nor sewer can be said", **note)
        for t in typed:
            link(f"district<->{t}", d, {"type": t, "id": c, "name": h["names"][t].get(c, "")},
                 "ACCEPTED" if dnum in h["district"] else "UNRESOLVED", None if dnum in h["district"] else "district not in the held boundary layer", **note)
    return out


def county_list(s: str) -> tuple[list[dict], str | None]:
    """One page of WDD's district list: [{name, number, status}] and the next page's link."""
    rows = []
    for r in re.findall(r"<tr.*?</tr>", s, flags=re.S):
        c = _cells(r)
        if len(c) >= 4 and re.match(r"^\d+$", c[2] or ""):
            rows.append({"name": c[1], "number": c[2].zfill(7), "status": c[3]})
    nxt = re.findall(r'href="([^"]*Command=NEXT[^"]*)"', s)
    return rows, (_html.unescape(nxt[0]) if nxt else None)


def candidates(download: bool, problems: list) -> dict:
    """{number: {name, status, listed_in}} from WDD's district list for each pilot county."""
    out = {}
    for county, code in PILOT.items():
        url = (f"{WDD}/dist/index.cfm?fuseaction=popuplistdistricts&Command=LIST&StartName=&ID=&DistTypeCode=&CreationTypeCode="
               f"&CountyCode={code}&FinancialStatus=&ActivityStatus=&ListStart=&field=runreport.districtnumber&desc=runreport.districtid")
        n = 0
        while url and n < 20:
            try:
                s = _cached(f"county_{code}_{n}.html", url, download)
            except Exception as exc:                        # noqa: BLE001
                problems.append(f"county list {county} page {n}: {exc}"); break
            if s is None:
                problems.append(f"county list {county} page {n} not cached"); break
            rows, nxt = county_list(s)
            for r in rows:
                o = out.setdefault(r["number"], {"name": r["name"], "status": r["status"], "listed_in": []})
                o["listed_in"].append(county)
            n += 1
            url = f"{WDD}/dist/{nxt}" if nxt else None
    return out


def layer_numbers() -> dict:
    with open(DISTRICTS, encoding="utf-8") as fh:
        d = json.load(fh)["districts"]
    return {k.zfill(7): {"name": v.get("name"), "counties": sorted({str(c).upper() for c in (v.get("counties_resolved") or v.get("counties") or [])})} for k, v in d.items()}


def build(download: bool = True, out_path: str = OUT) -> dict:
    h = held()
    problems: list = []
    listed = candidates(download, problems)
    cand = {k: v for k, v in listed.items() if v["status"] in ("A", "I")}
    layer = layer_numbers()
    h["district"] = set(listed)
    stamp = os.path.join(RAW, "_retrieved.json")
    if download and not os.path.exists(stamp):
        os.makedirs(RAW, exist_ok=True)
        with open(stamp, "w", encoding="utf-8") as fh:
            json.dump({"retrieved": _dt.date.today().isoformat()}, fh)
    read = None
    if os.path.exists(stamp):
        with open(stamp, encoding="utf-8") as fh:
            read = json.load(fh).get("retrieved")
    districts, links, outside = {}, [], []
    for num, c in sorted(cand.items()):
        lurl = f"{WDD}/dist/index.cfm?fuseaction=ListDistricts&COMMAND=LIST&ListStart={num.lstrip('0') or num}"
        try:
            s = _cached(f"list_{num}.html", lurl, download)
        except Exception as exc:                            # noqa: BLE001
            problems.append(f"{num}: list failed: {exc}"); continue
        if s is None:
            problems.append(f"{num}: list not cached"); continue
        m = list_match(s, num)
        if not m or not m.get("wdd_id"):
            problems.append(f"{num} {c['name']}: the list names it but no record answers under the number"); continue
        rurl = f"{WDD}/dist/{m['href']}" if not m["href"].startswith("http") else m["href"]
        try:
            r = _cached(f"district_{num}.html", rurl, download)
        except Exception as exc:                            # noqa: BLE001
            problems.append(f"{num}: record failed: {exc}"); continue
        if r is None or "WDD Runtime Error" in r:
            problems.append(f"{num}: record not read"); continue
        rec = parse_record(r)
        counties = [x["county"] for x in rec["counties"]]
        pilot_here = sorted(set(counties) & set(PILOT))
        if not pilot_here:
            outside.append(num)
            continue
        canon = f"{WDD}/dist/index.cfm?fuseaction=DetailDistrict&ID={m['wdd_id']}&command=list"
        districts[num] = {"number": num, "wdd_id": m["wdd_id"], "name": rec.get("name") or m["name"], "wdd_status": m["status"],
                          "type": rec["props"].get("District Type"), "primary_county": rec["props"].get("Primary County"),
                          "counties": counties, "pilot_counties": pilot_here,
                          "functions": [f["function"] for f in rec["functions"]], "activity_status": rec["props"].get("Activity Status"),
                          "responsible_party": rec["props"].get("Organization"), "creation_type": rec["props"].get("Creation Type"),
                          "regulated_entity": rec["props"].get("CR Regulated Entity Number"),
                          "pws": rec["pws"], "utilities": rec["utilities"], "url": canon,
                          "listed_in": c["listed_in"], "list_status": c["status"],
                          "in_boundary_layer": num in layer}
        links += judge(num, districts[num]["name"], rec, h, canon, read)
    reports = {}
    for county, code in PILOT.items():
        try:
            s = _cached(f"count_{code}.html", f"{WDD}/reports/index.cfm", download,
                        data=f"CountyCode={code}&primaryCountyFlag=N&runreport=Run+District+Count+Report&fuseaction=runCountDistricts".encode())
        except Exception as exc:                            # noqa: BLE001
            problems.append(f"count report {county}: {exc}"); s = None
        reports[county] = count_report(s) if s else None
    coverage = {}
    for county in PILOT:
        mine = [d for d in districts.values() if county in d["counties"]]
        by_type = {}
        for d in mine:
            t = (d.get("type") or "?").upper()
            st = (d.get("wdd_status") or "").upper()
            k = "active" if st == "ACTIVE" else "inactive" if st == "INACTIVE" else "other"
            by_type.setdefault(t, {"active": 0, "inactive": 0, "other": 0})[k] += 1
        rep = reports.get(county) or {}
        short = {}
        for t, v in rep.items():
            got = by_type.get(t.upper(), {})
            miss = (v["active"] + v["inactive"]) - (got.get("active", 0) + got.get("inactive", 0))
            if miss > 0:
                short[t] = miss
        coverage[county] = {"count_report": rep, "records_read": by_type, "active_or_inactive_in_report": sum(v["active"] + v["inactive"] for v in rep.values()),
                            "active_or_inactive_listed": sum(1 for v in cand.values() if county in v["listed_in"]),
                            "active_or_inactive_read": sum(v.get("active", 0) + v.get("inactive", 0) for v in by_type.values()),
                            "shortfall_by_type": short}
    st = Counter((l["kind"], l["status"]) for l in links)
    files = sorted(f for f in os.listdir(RAW) if not f.startswith("_")) if os.path.isdir(RAW) else []
    dig = hashlib.sha256()
    for f in files:
        with open(os.path.join(RAW, f), "rb") as fh:
            dig.update(f.encode() + fh.read())
    layer_pilot = {k for k, v in layer.items() if set(v["counties"]) & set(PILOT)}
    cross = {"registry_districts_not_in_boundary_layer": sorted(f"{k} {v['name']}" for k, v in cand.items() if k not in layer),
             "boundary_layer_pilot_numbers_not_in_registry_lists": sorted(f"{k} {layer[k]['name']}" for k in layer_pilot if k not in listed)}
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "retrieved": read, "source": SOURCE + "s (DetailDistrict pages), the county district lists and the District Count Report",
            "source_url": f"{WDD}/index.cfm", "pilot_counties": sorted(PILOT), "listed": len(listed),
            "listed_by_status": dict(Counter(v["status"] for v in listed.values())), "active_or_inactive_listed": len(cand),
            "records_with_no_pilot_county": len(outside), "districts": len(districts), "boundary_layer_cross_check": cross,
            "districts_with_a_pws": sum(1 for d in districts.values() if d["pws"]), "districts_with_a_ccn": sum(1 for d in districts.values() if d["utilities"]),
            "links": {f"{k} {s}": n for (k, s), n in sorted(st.items())}, "coverage": coverage, "problems": problems,
            "raw_files": len(files), "raw_sha256": dig.hexdigest(),
            "judged_on": "identifiers only: the PWS id against SDWIS's Texas inventory, the CCN against the PUC's water and sewer CCN layers (which also type it), the district number against TCEQ's boundary layer",
            "not": "who holds what, as TCEQ records it — not a service commitment, not that a parcel inside a district is served, and not the district's rates"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "districts": districts, "links": links}, fh, indent=1, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(download=not a.no_download)
    print(f"district registry: {m['districts']} districts read of {m['active_or_inactive_listed']} active or inactive listed in the pilot counties, links {m['links']} → {OUT}")
    for p in m["problems"][:20]:
        print("  " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
