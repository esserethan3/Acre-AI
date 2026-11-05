#!/usr/bin/env python3
"""
build_nfip_communities — every Texas community's standing in the National Flood Insurance Program, from FEMA's NFIP
Community Status Book on OpenFEMA, with the census codes that tie each community to a county or a city:

    python3 platform/bulk/build_nfip_communities.py [--raw DIR]

    data/water/nfip_communities.json   {"meta": …, "columns": […], "communities": {CID: […]},
                                        "counties": {county FIPS: CID}, "places": {census place GEOID: CID},
                                        "cities": {TxDOT city name: {"cid", "how"}}}

WHAT A ROW IS. One NFIP community (a CID): the local government FEMA lists with authority over land use in an area. In
Texas a county's community answers for the county outside the cities, and a city that is its own community answers for
its limits. Each row: whether it participates, in the Regular or the Emergency Program and since when, its first flood
hazard boundary map and first flood insurance rate map, the map in effect now and FEMA's note on it, its Community Rating
System class and the premium discounts that class gives inside and outside the Special Flood Hazard Area, and whether
FEMA has sanctioned it (suspended, withdrawn, or a flood-prone community that never joined), with the date. Beside it,
the community's newest FEMA hazard mitigation plan from OpenFEMA's HazardMitigationPlanStatuses: its title and type, the
community's status in it, and the dates FEMA found it approvable, approved it and lets it expire (five years on).
And for each county, FEMA's residential NFIP take-up (NfipResidentialPenetrationRates): the residential policy contracts
in force and the residential structures, in the county's Special Flood Hazard Area and county-wide.

WHICH COMMUNITY HOLDS A PARCEL. The status book names communities, not places. FEMA's NFIP Community Layer
(Comprehensive, "as of December 2024", which FEMA says is a reference, not authoritative) ties each CID to a census code:
a county FIPS for a county's community, a census place GEOID for a city's. The TxDOT city-limits layer the platform
reads (data/overlays/cities.geojson, whose names parcel.in_city carries) is matched to those places by its FIPS field,
then, where that code is not the census place's, by name. The rule each city took is kept as `how`.

A COMMUNITY THE BOOK DOES NOT LIST. The book lists every participating community and every non-participating one FEMA
has sanctioned. Thirty counties' own communities, and some cities, have a CID in the layer and no row in the book: they
have not joined, and FEMA has not identified them as flood-prone. The line says so and draws no further conclusion.

DATES. The book writes its program, map and sanction dates as MM/DD/YY with a code after some. A two-digit year of 68 or
more is 19YY and below 68 is 20YY: the NFIP began in 1968, and the book holds map dates up to 2027. A code this file
does not know stops the build.

Public domain (FEMA OpenFEMA, NfipCommunityStatusBook v1 and NfipCommunityLayerComprehensive v1). The read time, the
rows' own refresh dates and the counts go in the meta.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import counted, retry  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "nfip_communities.json")
CITIES = os.path.join(ROOT, "data", "overlays", "cities.geojson")
API = "https://www.fema.gov/api/open/v1/"
BOOK = "NfipCommunityStatusBook"
LAYER = "NfipCommunityLayerComprehensive"
PLANS = "HazardMitigationPlanStatuses"
PLAN_FIELDS = ("planId", "communityIdNumber", "planTitle", "planType", "planStatus", "jurisdictionStatus", "apaDate",
               "planApprovalDate", "planExpirationDate", "jurisdictionApprovalDate", "adoptionDate")
PLAN_COLUMNS = ["plan_id", "title", "type", "status", "apa", "approved", "expires", "adopted"]
TAKEUP = "NfipResidentialPenetrationRates"
TAKEUP_COLUMNS = ["insured_sfha", "structures_sfha", "insured", "structures", "as_of"]
LAYER_FIELDS = ("id", "communityIdNumber", "stateCode", "countyCode", "censusGeoid", "county", "communityName",
                "communityNameShort", "layerTypeCode")
PAGE = 1000
_CA = "/root/.ccr/ca-bundle.crt"

COLUMNS = ["name", "county", "kind", "participating", "program", "joined", "first_fhbm", "first_firm", "map_date",
           "map_note", "crs_class", "crs_since", "crs_entered", "sfha_discount_pct", "non_sfha_discount_pct",
           "sanction", "sanction_date", "sanction_kind", "tribal"]

# The book's codes after a current-map date, as FEMA's data dictionary gives them.
MAP_NOTES = {
    "": None,
    "M": "no elevation determined — all Zone A, C and X",
    "L": "original FIRM by letter — all Zone A, C and X",
    "NSFHA": "no Special Flood Hazard Area — all Zone C",
    ">": "the current map's date is after the date of this report",
    "E": "entry in the Emergency Program",
    "N/A": "not applicable at this time",
    "S": "suspended community",
    "W": "withdrawn community",
}
SANCTION_KINDS = {"": None, "S": "suspended", "W": "withdrawn"}
# TxDOT names whose FIPS is not the census place's and whose name differs from FEMA's, checked by hand against both
# tables on 2026-11-05.
ALIASES = {"Spring Valley": ("SPRING VALLEY VILLAGE", "Harris")}


def _ctx():
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get_json(url: str) -> dict:
    def once() -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": "acre-ai-water-data/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=180, context=_ctx()) as r:
            body = r.read()
            n = r.headers.get("Content-Length")
            if n is not None and int(n) != len(body):
                raise ValueError(f"{url}: {len(body):,} bytes against a stated {int(n):,}")
            return json.loads(body)
    return retry(once, url)


def _cached(name: str, url: str, raw: str | None) -> dict:
    if raw and os.path.exists(os.path.join(raw, name)):
        with open(os.path.join(raw, name), encoding="utf-8") as fh:
            return json.load(fh)
    answer = _get_json(url)
    if raw:                                             # the cache is written whole or not at all
        os.makedirs(raw, exist_ok=True)
        target = os.path.join(raw, name)
        with open(target + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(answer, fh)
        os.replace(target + ".tmp", target)
    return answer


def read_all(dataset: str, flt: str, order: str, select: tuple[str, ...] | None, raw: str | None) -> list[dict]:
    """Every row of one OpenFEMA query, a page at a time; the rows read must be the rows OpenFEMA counts."""
    rows: list[dict] = []
    total = None
    while total is None or len(rows) < total:
        q = {"$filter": flt, "$orderby": order, "$top": str(PAGE), "$skip": str(len(rows)),
             "$inlinecount": "allpages", "$format": "json"}
        if select:
            q["$select"] = ",".join(select)
        url = API + dataset + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)
        d = _cached(f"{dataset}_{len(rows)}.json", url, raw)
        page = d.get(dataset) or []
        total = int((d.get("metadata") or {}).get("count") or 0)
        if not page:
            break
        rows.extend(page)
    counted(len(rows), total or 0, f"OpenFEMA {dataset} ({flt})")
    return rows


def coded_date(v) -> tuple[str | None, str]:
    """'05/01/92' -> ('1992-05-01', ''); '01/04/01(E)' -> ('2001-01-04', 'E'); 'NSFHA' -> (None, 'NSFHA')."""
    s = str(v or "").strip()
    m = re.match(r"^(\d\d)/(\d\d)/(\d\d)\s*(.*)$", s)
    if not m:
        return None, s.strip("() ")
    mm, dd, yy, rest = m.groups()
    year = (1900 if int(yy) >= 68 else 2000) + int(yy)
    return f"{year:04d}-{mm}-{dd}", rest.strip().strip("()").strip()


def _day(v) -> str | None:
    return str(v)[:10] if v else None


def _pct(v) -> int | None:
    s = str(v or "").strip().rstrip("%")
    return int(s) if s.isdigit() else None


def kind_of(name: str) -> str:
    n = (name or "").upper().rstrip(" *")
    if re.search(r"\b(M\.?U\.?D|L\.?I\.?D|W\.?C\.?\s?&?\s?I\.?D|DISTRICT)\b", n):
        return "other"                                  # a municipal utility, levee, or water control district
    if n.endswith(" COUNTY") or "*" in (name or ""):
        return "county"
    if re.search(r"\b(CITY|TOWN|VILLAGE)\b", n):
        return "city"
    return "other"                                      # a tribe, or a name the book gives no type


def row(r: dict) -> list:
    """One status-book row as the store keeps it; an unknown code stops the build."""
    joined, prog_code = coded_date(r.get("regularEmergencyProgramDate"))
    if prog_code not in ("", "E"):
        raise RuntimeError(f"{r['communityIdNumber']}: program date code {prog_code!r} is not one FEMA documents")
    map_date, map_code = coded_date(r.get("currentlyEffectiveMapDate"))
    if map_code not in MAP_NOTES:
        raise RuntimeError(f"{r['communityIdNumber']}: map date code {map_code!r} is not one FEMA documents")
    sanction_date, s_code = coded_date(r.get("sanctionDate"))
    if s_code not in SANCTION_KINDS:
        raise RuntimeError(f"{r['communityIdNumber']}: sanction code {s_code!r} is not one FEMA documents")
    participating = bool(r.get("participatingInNFIP"))
    if participating and not joined:
        raise RuntimeError(f"{r['communityIdNumber']}: participating with no program date")
    cls = str(r.get("classRating") or "")
    name = re.sub(r"\s*\*\s*$", "", str(r.get("communityName") or "")).strip()
    return [name, (r.get("county") or "").strip() or None, kind_of(r.get("communityName") or ""), participating,
            ("emergency" if prog_code == "E" else "regular") if participating else None, joined,
            _day(r.get("initialFloodHazardBoundaryMap")), _day(r.get("initialFloodInsuranceRateMap")), map_date,
            map_code or None, int(cls) if cls.isdigit() else None, _day(r.get("classRatingEffectiveDate")),
            _day(r.get("originalEntryDate")), _pct(r.get("sfhaDiscount")), _pct(r.get("nonSfhaDiscount")),
            bool(r.get("sanction")), sanction_date, SANCTION_KINDS[s_code], bool(r.get("tribal"))]


def latest_plans(rows: list[dict]) -> dict[str, list]:
    """CID -> its newest hazard mitigation plan (the highest plan id, FEMA's number for each new or updated version):
    [plan_id, title, type, the community's status in it, approvable-pending-adoption date, FEMA's approval, expiry,
    the community's adoption]. Rows with no CID (school districts, utilities) are not kept."""
    best: dict[str, dict] = {}
    for r in rows:
        cid = str(r.get("communityIdNumber") or "")
        if not cid:
            continue
        if cid not in best or int(r.get("planId") or 0) > int(best[cid].get("planId") or 0):
            best[cid] = r
    return {cid: [int(r.get("planId") or 0), (r.get("planTitle") or "").strip() or None, r.get("planType") or None,
                  r.get("jurisdictionStatus") or r.get("planStatus") or None, _day(r.get("apaDate")),
                  _day(r.get("planApprovalDate")), _day(r.get("planExpirationDate")), _day(r.get("adoptionDate"))]
            for cid, r in sorted(best.items())}


def takeup(rows: list[dict]) -> dict[str, list]:
    """County FIPS -> [residential policy contracts in force in the SFHA, residential structures in the SFHA, contracts
    in force county-wide, residential structures county-wide, FEMA's as-of date]. FEMA's own rates are these quotients."""
    out: dict[str, list] = {}
    for r in rows:
        f = str(r.get("fipsCode") or "")
        if not re.fullmatch(r"48\d{3}", f):
            continue                                    # a row with no county code (FEMA's "Unknown Counties")
        if f in out:
            raise RuntimeError(f"county {f} appears twice in FEMA's penetration rates; nothing is written")
        out[f] = [r.get("resContractsInForceSfha"), r.get("totalResStructuresSfha"), r.get("resContractsInForce"),
                  r.get("totalResStructures"), _day(r.get("asOfDate"))]
    return dict(sorted(out.items()))


def norm_name(s) -> str:
    s = str(s or "").upper().replace("’", "'")
    s = re.sub(r",?\s*(CITY|TOWN|VILLAGE)\s+OF\s*$", "", s)
    s = re.sub(r"^(CITY|TOWN|VILLAGE)\s+OF\s+", "", s)
    s = re.sub(r"\bST\.?\s", "SAINT ", s)
    s = re.sub(r"\bMT\.?\s", "MOUNT ", s)
    s = re.sub(r"\bFT\.?\s", "FORT ", s)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def match_cities(features: list[dict], layer: list[dict], book: dict[str, list]) -> dict[str, dict]:
    """Each TxDOT city name -> {"cid", "how"}: by census code, else by the layer's name (in the named county), else by
    the status book's name (a community newer than the layer), else none."""
    places: dict[str, set] = {}
    by_name: dict[tuple[str, str], set] = {}
    for r in layer:
        if r.get("layerTypeCode") not in ("Place", "Place (multi-county)"):
            continue
        places.setdefault(str(r.get("censusGeoid")), set()).add(r.get("communityIdNumber"))
        if r.get("communityIdNumber"):
            key = (norm_name(r.get("communityNameShort") or r.get("communityName")), str(r.get("county") or "").upper())
            by_name.setdefault(key, set()).add(r["communityIdNumber"])
    names: dict[str, set] = {}
    for (n, _c), cids in by_name.items():
        names.setdefault(n, set()).update(cids)
    in_book: dict[str, set] = {}
    for cid, r in book.items():
        if r[2] == "city":
            in_book.setdefault(norm_name(r[0]), set()).add(cid)
    out: dict[str, dict] = {}
    for f in features:
        p = f.get("properties") or {}
        nm, fips = p.get("NAME"), str(p.get("FIPS") or "")
        if not nm:
            continue
        if nm in out:
            raise RuntimeError(f"TxDOT city name {nm!r} appears twice; parcel.in_city could not tell them apart")
        cids = places.get(fips)
        bare = re.sub(r"\s*\(.+\)$", "", nm)
        later = in_book.get(norm_name(bare), set())
        if cids:
            cid = next(iter(cids)) if len(cids) == 1 else None
            if len(cids) > 1:
                raise RuntimeError(f"census place {fips} ({nm}) ties to more than one community: {sorted(map(str, cids))}")
            if cid is None and len(later) == 1:
                out[nm] = {"cid": next(iter(later)), "how": "book name"}
            else:
                out[nm] = {"cid": cid, "how": "census code" if cid else "census code, no community"}
            continue
        m = re.match(r"^(.*?)\s*\((.+)\)$", nm)            # "Lakeside (San Patricio)": TxDOT names the county
        if nm in ALIASES:
            alias, county = ALIASES[nm]
            hit = by_name.get((norm_name(alias), county.upper()), set())
        elif m:
            hit = by_name.get((norm_name(m.group(1)), m.group(2).upper()), set())
        else:
            hit = names.get(norm_name(nm), set())
        if len(hit) == 1:
            out[nm] = {"cid": next(iter(hit)), "how": "name"}
        elif len(hit) > 1:
            out[nm] = {"cid": None, "how": "name, ambiguous"}
        elif len(later) == 1:
            out[nm] = {"cid": next(iter(later)), "how": "book name"}
        else:
            out[nm] = {"cid": None, "how": "no match"}
    return out


def build(raw: str | None = None, out_path: str = OUT, cities_path: str = CITIES) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    book_rows = read_all(BOOK, "state eq 'TX'", "communityIdNumber", None, raw)
    if len(book_rows) < 1300:
        raise RuntimeError(f"the status book lists {len(book_rows)} Texas communities, fewer than in 2026 (1,399); "
                           "nothing is written")
    communities: dict[str, list] = {}
    for r in book_rows:
        cid = str(r.get("communityIdNumber") or "")
        if not re.fullmatch(r"48\d{4}", cid):
            raise RuntimeError(f"status book row with CID {cid!r} is not a Texas community id; nothing is written")
        if cid in communities:
            raise RuntimeError(f"CID {cid} appears twice in the status book; nothing is written")
        communities[cid] = row(r)
    layer = read_all(LAYER, "stateCode eq '48'", "id", LAYER_FIELDS, raw)
    counties: dict[str, str] = {}
    for r in layer:
        if r.get("layerTypeCode") == "County":
            f = str(r.get("censusGeoid") or "")
            if not re.fullmatch(r"48\d{3}", f) or not r.get("communityIdNumber") or f in counties:
                raise RuntimeError(f"community layer county row {r.get('id')} ({f}) is not one county with one CID")
            counties[f] = r["communityIdNumber"]
    if len(counties) != 254:
        raise RuntimeError(f"the community layer ties {len(counties)} Texas counties to a CID, not 254; nothing is written")
    places = {str(r["censusGeoid"]): r["communityIdNumber"] for r in layer
              if r.get("layerTypeCode") in ("Place", "Place (multi-county)") and r.get("communityIdNumber")}
    no_cid = sorted({str(r["censusGeoid"]) for r in layer
                     if r.get("layerTypeCode") in ("Place", "Place (multi-county)") and not r.get("communityIdNumber")})
    plan_rows = read_all(PLANS, "stateAbbreviation eq 'TX'", "planId", PLAN_FIELDS, raw)
    takeup_rows = read_all(TAKEUP, "state eq 'Texas'", "fipsCode", None, raw)
    rates = takeup(takeup_rows)
    if len(rates) != 254:
        raise RuntimeError(f"FEMA's penetration rates hold {len(rates)} Texas counties, not 254; nothing is written")
    plans = latest_plans(plan_rows)
    with open(cities_path, encoding="utf-8") as fh:
        city_features = json.load(fh)["features"]
    cities = match_cities(city_features, layer, communities)
    hows: dict[str, int] = {}
    for v in cities.values():
        hows[v["how"]] = hows.get(v["how"], 0) + 1
    absent_counties = sorted(f for f, c in counties.items() if c not in communities)
    refreshed = sorted(str(r.get("lastRefresh") or "")[:10] for r in book_rows if r.get("lastRefresh"))
    meta = {
        "source": "FEMA OpenFEMA — NFIP Community Status Book (NfipCommunityStatusBook v1) and NFIP Community Layer "
                  "Comprehensive (NfipCommunityLayerComprehensive v1), public domain",
        "url": API + BOOK,
        "layer_url": API + LAYER,
        "plans_url": API + PLANS,
        "takeup_url": API + TAKEUP,
        "layer_as_of": "December 2024 (FEMA: no updates planned; a reference, not authoritative)",
        "cities_layer": os.path.relpath(cities_path, ROOT),
        "retrieved": read_at[:10],
        "read_at": read_at,
        "source_as_of": refreshed[-1] if refreshed else None,
        "rows_refreshed": [refreshed[0], refreshed[-1]] if refreshed else None,
        "counts": {
            "communities": len(communities),
            "participating": sum(1 for c in communities.values() if c[3]),
            "emergency_program": sum(1 for c in communities.values() if c[4] == "emergency"),
            "not_participating": sum(1 for c in communities.values() if not c[3]),
            "crs_classed": sum(1 for c in communities.values() if c[10] is not None),
            "county_communities_in_book": sum(1 for c in counties.values() if c in communities),
            "county_communities_not_in_book": len(absent_counties),
            "cities": len(cities),
            "cities_by_rule": dict(sorted(hows.items())),
            "plan_rows": len(plan_rows),
            "communities_with_a_plan": len(plans),
            "communities_with_an_approved_plan": sum(1 for p in plans.values() if p[3] == "Approved"),
        },
        "county_communities_not_in_book": absent_counties,
        "places_without_community": no_cid,
        "notes": [
            "A community's standing is the community's, never a parcel's flood zone: the flood zone is FEMA's map, read "
            "on the flood zones line.",
            "A county's community answers for the county outside the cities; a city that is its own community answers "
            "for its limits.",
            "Dates written MM/DD/YY in the book are read with years 68-99 as 19YY and 00-67 as 20YY.",
            "Discounts are the book's percentages for the community's CRS class, inside and outside the Special Flood "
            "Hazard Area.",
        ],
    }
    doc = {"meta": meta, "columns": COLUMNS, "communities": communities, "counties": counties, "places": places,
           "cities": cities, "plan_columns": PLAN_COLUMNS, "plans": plans, "takeup_columns": TAKEUP_COLUMNS,
           "takeup": rates}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", help="cache directory for OpenFEMA's pages (read from it when they are there)")
    a = ap.parse_args(argv)
    m = build(a.raw)
    c = m["counts"]
    print(f"{c['communities']:,} Texas NFIP communities ({c['participating']:,} participating, {c['not_participating']} "
          f"not, {c['crs_classed']} with a CRS class); {c['county_communities_not_in_book']} county communities not in "
          f"the book; {c['cities']:,} TxDOT cities {c['cities_by_rule']} -> {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
