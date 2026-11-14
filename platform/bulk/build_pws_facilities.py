"""What each public water system actually OPERATES — wells, intakes, plants,
storage — who it buys from, and what it treats for → data/pws/facilities.json.

WHY THIS EXISTS. A service-area polygon says where a utility is allowed to
serve. It says nothing about whether the utility could serve a new load, and
this project's own coverage note has said so for months while holding nothing
better. TCEQ's Drinking Water Viewer, which carries the design capacities, is a
reCAPTCHA-gated application with no bulk export, and this project does not
bypass access controls — that blocker stands and is recorded. What is open is
EPA's SDWIS federal reporting through Envirofacts, and its WATER_SYSTEM_FACILITY
table gives the INVENTORY: how many wells a system has, how many are permanent
rather than emergency, whether it draws groundwater or surface water, whether it
treats, and — the part that is easy to miss and changes the question entirely —
whether it produces at all or simply buys from someone else.

WHAT A FACILITY COUNT IS NOT. It is not capacity. SDWIS carries no design flow,
no gallons per minute, no million gallons a day, and nothing here invents one:
six wells could be six hundred gallons a minute or six thousand. A system with
many wells is a system with many wells. The clause says that in those words,
because "adequate water supply" is exactly the sentence a reader wants and
nothing in this dataset supports it.

WHAT A SYSTEM TREATS FOR is evidence about the water THAT UTILITY draws. A
system running iron removal and softening is saying something real about its own
sources. It is never a measurement of the water under a particular tract, and
the clause says so. The objectives are split: iron, manganese, hardness,
inorganics, organics, radionuclides and taste-and-odour are installed because
something is in the water; disinfection, its by-products, de-chlorination and
corrosion control are run whatever the source.

THE PURCHASER FINDING. A system whose only source facility is a consecutive
connection produces no water of its own; its ability to serve a new customer is
its SELLER's question, and SDWIS names the seller. For a tract at the edge of
such a system that is the single most useful thing in this file, because it
redirects the enquiry to the utility that would actually have to supply it.

CODES ARE DECODED FROM EPA'S OWN REFERENCE TABLE, not from memory. SDWA's
published SDWA_REF_CODE_VALUES.csv is read for FACILITY_TYPE_CODE,
WATER_TYPE_CODE and AVAILABILITY_CODE, and the build fails if a code this file
relies on is missing from it. That table ships inside a 424 MB national
download, so it is fetched with three HTTP range requests against the zip's own
central directory rather than by pulling the whole archive onto a disk that does
not have room for it.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, json, os, struct, subprocess, sys, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "water", "raw", "sdwis")
OUT = os.path.join(ROOT, "data", "pws", "facilities.json")
SYSTEMS = os.path.join(ROOT, "data", "pws", "systems.json")
PWS_COUNTY = os.path.join(ROOT, "data", "pws", "pws.json")
VERSION = "pws-facilities-1"

EF = "https://data.epa.gov/efservice/SDWIS"
REF_ZIP = "https://echo.epa.gov/files/echodownloads/SDWA_latest_downloads.zip"
REF_MEMBER = "sdwa_ref_code_values.csv"
PAGE = 10000

# The code families this file reads. Declared so that a source that stops
# publishing one is a failure here rather than a silently empty column.
CODE_TYPES = ("FACILITY_TYPE_CODE", "WATER_TYPE_CODE", "AVAILABILITY_CODE",
              "SERVICE_AREA_TYPE_CODE", "TREATMENT_OBJECTIVE_CODE", "TREATMENT_PROCESS_CODE")
# Objectives that say something about the RAW WATER a utility draws, as against
# the ones every system runs whatever its source. Disinfection (D), its
# by-products (B), de-chlorination (E) and corrosion control (C) are about the
# distribution system and the disinfectant; the rest are installed because
# something is in the water.
RAW_WATER_OBJECTIVES = ("F", "M", "S", "I", "O", "R", "T")
# Facility types that are a system PRODUCING or IMPORTING water, as against
# moving or storing it. WL/SP/IN/IG/RS/SI/CS/RC are where water enters the
# system; CC is where it enters having been bought from another system.
SOURCE_LIKE = ("WL", "SP", "IN", "IG", "RS", "SI", "CS", "RC", "NN", "NP")
PURCHASE = "CC"


class SourceNotAsDeclared(Exception):
    """The source did not arrive in the shape this parser requires."""


def _curl(url: str, rng: str | None = None) -> bytes:
    cmd = ["curl", "-sS", "--max-time", "300"]
    if rng:
        cmd += ["-r", rng]
    cmd.append(url)
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def ref_codes(dest: str | None = None) -> dict:
    """EPA's own code decodes, pulled out of the national zip by range request.

    Three requests: the tail (to find the end-of-central-directory record), the
    central directory, and the one member's compressed bytes. The archive is 424
    MB and the member is 126 KB; downloading the archive to read the member would
    not fit on this disk and would not be a better answer if it did.
    """
    dest = dest or os.path.join(RAW, REF_MEMBER)
    if not os.path.exists(dest):
        info = subprocess.run(["curl", "-sSI", "--max-time", "120", REF_ZIP],
                              capture_output=True, check=True).stdout.decode("latin-1")
        size = next((int(l.split(":")[1]) for l in info.splitlines()
                     if l.lower().startswith("content-length:")), None)
        if not size:
            raise SourceNotAsDeclared("the reference archive did not report its length")
        tail = _curl(REF_ZIP, f"{size - 65536}-{size - 1}")
        i = tail.rfind(b"PK\x05\x06")
        if i < 0:
            raise SourceNotAsDeclared("no end-of-central-directory record in the archive tail")
        cd_size, cd_off = struct.unpack("<II", tail[i + 12:i + 20])
        cd = _curl(REF_ZIP, f"{cd_off}-{cd_off + cd_size - 1}")
        p, hit = 0, None
        while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
            meth = struct.unpack("<H", cd[p + 10:p + 12])[0]
            csz, usz = struct.unpack("<II", cd[p + 20:p + 28])
            nlen, elen, clen = struct.unpack("<HHH", cd[p + 28:p + 34])
            lho = struct.unpack("<I", cd[p + 42:p + 46])[0]
            name = cd[p + 46:p + 46 + nlen].decode("latin-1")
            if name.lower().endswith(REF_MEMBER):
                hit = (name, meth, csz, lho)
            p += 46 + nlen + elen + clen
        if not hit:
            raise SourceNotAsDeclared(f"{REF_MEMBER} is not in the archive any more")
        _name, meth, csz, lho = hit
        lh = _curl(REF_ZIP, f"{lho}-{lho + 29}")
        nlen, elen = struct.unpack("<HH", lh[26:30])
        start = lho + 30 + nlen + elen
        blob = _curl(REF_ZIP, f"{start}-{start + csz - 1}")
        data = zlib.decompress(blob, -15) if meth == 8 else blob
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(data)

    out = {t: {} for t in CODE_TYPES}
    with open(dest, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            t = r["VALUE_TYPE"]
            if t in out:
                out[t][r["VALUE_CODE"].strip()] = r["VALUE_DESCRIPTION"].strip()
    for t in CODE_TYPES:
        if not out[t]:
            raise SourceNotAsDeclared(f"{t} has no values in EPA's reference table")
    missing = [c for c in SOURCE_LIKE + (PURCHASE,) if c not in out["FACILITY_TYPE_CODE"]]
    if missing:
        raise SourceNotAsDeclared(f"facility types this file relies on are gone: {missing}")
    return out


def pull(table: str, cache: str, force: bool = False,
         where: str = "PRIMACY_AGENCY_CODE/TX") -> list[dict]:
    """Every Texas row of one Envirofacts table, paged, cached as JSON lines.

    PRIMACY_AGENCY_CODE, not STATE_CODE. A first probe filtered on STATE_CODE and
    got Alabama back with a 200: the column is not a filter on this table and
    Envirofacts answered with unfiltered rows rather than an error, which is the
    kind of wrong answer that looks like a right one.

    TREATMENT carries no primacy column at all and does the same thing, so it is
    filtered on PWSID/BEGINNING/TX instead. That is exact rather than
    approximate here, and the build checks it rather than trusting it: all
    16,594 systems in the Texas inventory have a pwsid beginning "TX", so the
    prefix selects the primacy set and nothing else.
    """
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, cache)
    if os.path.exists(path) and not force:
        with open(path, encoding="utf-8") as fh:
            return [json.loads(l) for l in fh if l.strip()]
    base = f"{EF}/{table}/{where}"
    total = json.loads(_curl(f"{base}/COUNT/JSON"))[0]["TOTALQUERYRESULTS"]
    rows, start = [], 0
    while start < total:
        end = min(start + PAGE, total) - 1
        page = json.loads(_curl(f"{base}/ROWS/{start}:{end}/JSON"))
        if not page:
            raise SourceNotAsDeclared(f"{table} returned nothing at rows {start}:{end}")
        rows.extend(page)
        start = end + 1
        print(f"  {table} {len(rows):,}/{total:,}", file=sys.stderr)
    if len(rows) != total:
        raise SourceNotAsDeclared(f"{table}: asked for {total:,} rows, assembled {len(rows):,}")
    if rows and "primacy_agency_code" in rows[0]:
        off = [r for r in rows if (r.get("primacy_agency_code") or "").upper() != "TX"]
    else:
        off = [r for r in rows if not str(r.get("pwsid") or "").upper().startswith("TX")]
    if off:
        raise SourceNotAsDeclared(f"{table}: {len(off)} rows are not Texas rows")
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    return rows


def _systems() -> dict:
    """pwsid → the inventory row this project already holds.

    systems.json is keyed BY pwsid with a dict per system; an earlier version of
    this function treated it as a list of column-ordered rows, indexed into the
    pwsid string instead, and produced an "active systems" set of nothing at all
    while reporting a number as though it had counted something.
    """
    with open(SYSTEMS, encoding="utf-8") as fh:
        return json.load(fh)["systems"]


def counties(force: bool = False) -> dict:
    """pwsid → the counties SDWIS itself says the system serves.

    From GEOGRAPHIC_AREA, the same table the county rollup in pws.json came
    from, and NOT from matching utility names to anything. A system serving
    several counties is counted in each. The county_served cell is a
    comma-joined list in one string, which is the source's own encoding.
    """
    rows = pull("GEOGRAPHIC_AREA", "geographic_area_tx.jsonl", force)
    out = collections.defaultdict(set)
    for r in rows:
        pid, cs = r.get("pwsid"), (r.get("county_served") or "").strip()
        if not pid or not cs:
            continue
        for c in cs.split(","):
            c = c.strip()
            if c:
                out[pid].add(c)
    return {k: sorted(v) for k, v in out.items()}


def summarise(facilities, areas, treatments=()) -> dict:
    """One record per system: what it operates, what it draws, who it buys from,
    and what it treats for."""
    by: collections.defaultdict = collections.defaultdict(lambda: {
        "active": collections.Counter(), "inactive": collections.Counter(),
        "source_water": collections.Counter(), "source_availability": collections.Counter(),
        "sellers": set(), "treats_a_source": False})
    for r in facilities:
        pid = r.get("pwsid")
        if not pid:
            continue
        e = by[pid]
        t = (r.get("facility_type_code") or "").strip().upper() or "??"
        active = (r.get("facility_activity_code") or "").strip().upper() == "A"
        e["active" if active else "inactive"][t] += 1
        if not active:
            continue
        if (r.get("is_source_ind") or "").strip().upper() == "Y":
            w = (r.get("water_type_code") or "").strip().upper()
            if w:
                e["source_water"][w] += 1
            a = (r.get("availability_code") or "").strip().upper()
            e["source_availability"][a or "U"] += 1
            if (r.get("is_source_treated_ind") or "").strip().upper() == "Y":
                e["treats_a_source"] = True
        if t == PURCHASE and r.get("seller_pwsid"):
            e["sellers"].add(r["seller_pwsid"].strip())

    # WHAT A SYSTEM TREATS FOR is evidence about the water THAT UTILITY draws.
    # It is never a measurement of the water under any particular tract, and the
    # clause says so rather than letting a reader take it for one.
    treats = collections.defaultdict(collections.Counter)
    for r in treatments:
        pid, obj = r.get("pwsid"), (r.get("treatment_objective_code") or "").strip().upper()
        if pid and obj:
            treats[pid][obj] += 1

    served = collections.defaultdict(set)
    for r in areas:
        c = (r.get("service_area_type_code") or "").strip().upper()
        if r.get("pwsid") and c:
            served[r["pwsid"]].add(c)

    out = {}
    for pid, e in by.items():
        act = e["active"]
        own = sum(act[t] for t in SOURCE_LIKE)
        out[pid] = {
            "facilities_active": sum(act.values()),
            "facilities_inactive": sum(e["inactive"].values()),
            "by_type_active": {k: v for k, v in sorted(act.items())},
            "wells_active": act.get("WL", 0),
            "intakes_active": act.get("IN", 0),
            "springs_active": act.get("SP", 0),
            "storage_active": act.get("ST", 0),
            "treatment_plants_active": act.get("TP", 0),
            "own_source_facilities_active": own,
            "purchase_connections_active": act.get(PURCHASE, 0),
            "produces_its_own_water": own > 0,
            "buys_water": act.get(PURCHASE, 0) > 0,
            "buys_only": own == 0 and act.get(PURCHASE, 0) > 0,
            "source_water_types": dict(sorted(e["source_water"].items())),
            "source_availability": dict(sorted(e["source_availability"].items())),
            "sellers": sorted(e["sellers"]),
            "treats_a_source": e["treats_a_source"],
            "service_area_types": sorted(served.get(pid, ())),
            "treatment_objectives": dict(sorted(treats.get(pid, {}).items())),
            "treats_a_raw_water_constituent": any(
                o in RAW_WATER_OBJECTIVES for o in treats.get(pid, ())),
        }
    for pid, cs in served.items():
        if pid not in out:
            out[pid] = {"facilities_active": 0, "facilities_inactive": 0, "by_type_active": {},
                        "wells_active": 0, "intakes_active": 0, "springs_active": 0,
                        "storage_active": 0, "treatment_plants_active": 0,
                        "own_source_facilities_active": 0, "purchase_connections_active": 0,
                        "produces_its_own_water": False, "buys_water": False, "buys_only": False,
                        "source_water_types": {}, "source_availability": {}, "sellers": [],
                        "treats_a_source": False, "service_area_types": sorted(cs),
                        "treatment_objectives": dict(sorted(treats.get(pid, {}).items())),
                        "treats_a_raw_water_constituent": any(
                            o in RAW_WATER_OBJECTIVES for o in treats.get(pid, ()))}
    return out


def build(out_path: str = OUT, force: bool = False) -> dict:
    codes = ref_codes()
    facilities = pull("WATER_SYSTEM_FACILITY", "water_system_facility_tx.jsonl", force)
    areas = pull("SERVICE_AREA", "service_area_tx.jsonl", force)
    treatments = pull("TREATMENT", "treatment_tx.jsonl", force, where="PWSID/BEGINNING/TX")
    per = summarise(facilities, areas, treatments)

    unknown = sorted({t for rec in per.values() for t in rec["by_type_active"]
                      if t not in codes["FACILITY_TYPE_CODE"]})
    if unknown:
        raise SourceNotAsDeclared(f"facility type codes EPA's reference table does not define: {unknown}")
    unknown_obj = sorted({o for rec in per.values() for o in rec["treatment_objectives"]
                          if o not in codes["TREATMENT_OBJECTIVE_CODE"]})
    if unknown_obj:
        raise SourceNotAsDeclared(
            f"treatment objective codes EPA's reference table does not define: {unknown_obj}")
    stray_raw = [o for o in RAW_WATER_OBJECTIVES if o not in codes["TREATMENT_OBJECTIVE_CODE"]]
    if stray_raw:
        raise SourceNotAsDeclared(f"raw-water objectives this file names are gone: {stray_raw}")

    sysrows = _systems()
    served_by = counties(force)
    active_sys = {k for k, v in sysrows.items()
                  if str(v.get("activity") or "").strip().upper() == "A"}
    if not active_sys:
        raise SourceNotAsDeclared("no active system in the inventory — the activity field moved")
    by_county: collections.defaultdict = collections.defaultdict(lambda: {
        "systems": 0, "systems_producing_their_own_water": 0, "systems_that_only_buy": 0,
        "wells_active": 0, "intakes_active": 0, "treatment_plants_active": 0,
        "systems_with_a_treatment_record": 0, "systems_treating_a_raw_water_constituent": 0,
        "raw_water_objectives": collections.Counter()})
    for pid, rec in per.items():
        if pid not in active_sys:
            continue
        for county in served_by.get(pid, ()):
            c = by_county[county]
            c["systems"] += 1
            c["systems_producing_their_own_water"] += 1 if rec["produces_its_own_water"] else 0
            c["systems_that_only_buy"] += 1 if rec["buys_only"] else 0
            for k in ("wells_active", "intakes_active", "treatment_plants_active"):
                c[k] += rec[k]
            c["systems_with_a_treatment_record"] += 1 if rec["treatment_objectives"] else 0
            c["systems_treating_a_raw_water_constituent"] += 1 if rec["treats_a_raw_water_constituent"] else 0
            for o in rec["treatment_objectives"]:
                if o in RAW_WATER_OBJECTIVES:
                    c["raw_water_objectives"][o] += 1

    rec = {
        "meta": {
            "version": VERSION,
            "built": dt.date.today().isoformat(),
            "source": "EPA SDWIS federal reporting via Envirofacts",
            "tables": {
                "facilities": f"{EF}/WATER_SYSTEM_FACILITY/PRIMACY_AGENCY_CODE/TX",
                "service_areas": f"{EF}/SERVICE_AREA/PRIMACY_AGENCY_CODE/TX",
            },
            "code_decodes": REF_ZIP + " → SDWA_REF_CODE_VALUES.csv (read by HTTP range request)",
            "counties_from": (
                f"{EF}/GEOGRAPHIC_AREA/PRIMACY_AGENCY_CODE/TX — SDWIS's own county_served, never a match "
                f"on utility names. The RULE is that a system serving several counties is counted in each. "
                f"What that rule costs is MEASURED rather than assumed, and today it costs nothing: the "
                f"multi-county figure in the counts beside this says how many active systems SDWIS gives "
                f"more than one county, and while it is zero the county totals do sum to the state count."),
            "counts": {
                "facility_rows": len(facilities),
                "service_area_rows": len(areas),
                "treatment_rows": len(treatments),
                "systems_with_a_treatment_record": sum(
                    1 for k, r in per.items() if k in active_sys and r["treatment_objectives"]),
                "active_systems_treating_a_raw_water_constituent": sum(
                    1 for k, r in per.items() if k in active_sys and r["treats_a_raw_water_constituent"]),
                "systems_with_a_record": len(per),
                "systems_active_in_the_inventory": len(active_sys),
                "counties_with_a_system": len(by_county),
                "systems_with_a_county_in_geographic_area": len(served_by),
                "active_systems_serving_more_than_one_county": sum(
                    1 for pid in active_sys if len(served_by.get(pid, ())) > 1),
                "active_systems_with_no_county_in_geographic_area": sum(
                    1 for pid in active_sys if not served_by.get(pid)),
            },
            "a_facility_count_is_not_a_capacity": (
                "SDWIS carries no design flow — no gallons per minute, no million gallons a day — so "
                "nothing here states what a system could deliver. A system with six wells has six wells. "
                "The capacities sit in TCEQ's Drinking Water Viewer, which is a reCAPTCHA-gated "
                "application with no bulk export; that blocker is recorded and not worked around."),
            "what_a_treatment_record_is_evidence_of": (
                "what THAT UTILITY does to the water IT draws, and nothing else. A system running iron "
                "removal and softening is telling you something about its own sources; it is not a "
                "measurement of the water under any particular tract, and this project never reads it as "
                "one. The raw-water objectives counted separately are the ones a utility installs because "
                "something is in the water — iron, manganese, hardness, inorganics, organics, "
                "radionuclides, taste and odour — as against disinfection, its by-products, "
                "de-chlorination and corrosion control, which every system runs whatever its source."),
            "what_active_means": (
                "facility_activity_code 'A'. Inactive facilities are counted separately rather than "
                "dropped, because a system that has retired half its wells is a finding of its own."),
            "codes": {t: codes[t] for t in CODE_TYPES},
        },
        "systems": per,
        "by_county": dict(sorted(by_county.items())),
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    wells = sum(r["wells_active"] for r in per.values())
    buys = sum(1 for k, r in per.items() if k in active_sys and r["buys_only"])
    print(f"PWS facilities: {len(facilities):,} facility rows and {len(treatments):,} treatment rows "
          f"over {len(per):,} systems; "
          f"{wells:,} active wells; {buys:,} active systems produce nothing of their own and "
          f"only buy; {len(by_county)} counties → {out_path}")
    return rec["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="what each public water system operates, from SDWIS")
    ap.add_argument("--force", action="store_true", help="re-pull even if the cached rows exist")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    build(a.out, a.force)


if __name__ == "__main__":
    main()
