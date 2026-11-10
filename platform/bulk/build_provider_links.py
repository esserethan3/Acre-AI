#!/usr/bin/env python3
"""The provider relationship table → data/water/provider_links.json: every
link this platform holds between a CCN, a public water system, a 2027-plan
water user group and a wastewater permit, with the evidence for each and
its status — VERIFIED where an authoritative record states the relation,
CANDIDATE where the evidence is an overlap or a name, and UNRESOLVED where
no route exists yet.

WHY. A parcel reaches a CCN number (who is certificated to serve it), a
service-area polygon carries a PWS id (who reports serving it), a planning
boundary carries a plan entity (whose demand it is counted under) and a
wastewater permit carries a permit number. Four identifiers, four agencies,
and nothing published joins them: the PUC's CCN records carry no PWS id,
TWDB's service areas no CCN, TCEQ's Water Districts Database dropped its
CCN and rate information when the utility programmes moved to the PUC on
1 September 2014 (TCEQ's own guidance, viewplaninst.pdf), and EPA's SDWIS
carries neither a CCN nor a permit. So this table is built from what IS
held, and it says for every row how the link was made.

WHAT COUNTS AS WHAT.

  VERIFIED   an authoritative record names both identifiers: the PUC's own
             register lists its investor-owned utilities under the CCN
             number the CCN layer carries (ccn_water ↔ puc_iou); TWDB's plan
             boundaries were joined to the plan workbook on the entity's
             name and all twelve decade figures (wug ↔ plan entity, in the
             overlay's own meta); TCEQ's source inventory names TWDB's state
             well number (pws ↔ gwdb_well, in pws_source_wells.json). A
             records response imported by import_provider_links.py is
             verified too, with its source document on the row. TCEQ's Water
             Districts Database record for a district lists the public water
             systems it operates with their CCN and the district's own CCNs
             (build_district_registry.py): those rows the registry builder
             ACCEPTED on identifiers are VERIFIED here — district ↔ pws,
             ccn_water ↔ pws, district ↔ ccn_water, district ↔ ccn_sewer —
             with the district number and the record's address on the row.
             A pair a record verifies appears once: the boundary overlap for
             the same pair is added to that row as a second piece of
             evidence, not written as a second row.
  CANDIDATE  two boundaries drawn by different agencies overlap. The share
             of each polygon's area inside the other is recorded, and
             whether the two records' names agree is recorded beside it as
             a SECOND WITNESS — never as the basis. An overlap is where two
             agencies' drawings coincide; it is not a record that the system
             serves the certificate, and a name match is not one either
             (two utilities can trade under one name). Kept one-to-many:
             a CCN whose area holds three systems' areas lists all three
             with their shares, and nothing picks a winner.
  UNRESOLVED a relation with no evidence route at all. Wastewater permits
             carry a permittee name and no CCN or PWS id, so no permit is
             linked to anything here; the row kind exists so the gap is
             counted, and the meta says what would close it.

The consumer (platform/etl/providerlinks.py) says CANDIDATE in those words on
the utilities, water-system and planning-area lines and names what would
verify each candidate. Nothing here attaches an SDWIS record to a parcel.

Inputs (all already held):
  data/overlays/ccn_water.geojson       PUCT CCN water service areas (CCN_NO, UTILITY)
  data/overlays/pws_areas.geojson       TWDB PWS service areas (PWSID, NAME)
  data/overlays/wug_2027.geojson        TWDB 2027-plan WUG boundaries (RWP_ID, NAME)
  data/water/puc_water_utilities.json   PUC investor-owned register by CCN number
  data/pws/systems.json                 SDWIS system facts by PWS id
  data/water/swp_2027.json              plan entities (wugs) by RWP id
  data/water/pws_source_wells.json      the verified PWS ↔ GWDB well join (counted, not copied)
  data/water/npdes_permits.json         wastewater permits (counted as unresolved)
  data/water/provider_links.verified.json   rows imported from records responses, if any
  data/water/district_registry.json     TCEQ Water Districts Database district records, judged on identifiers

Usage:
  python3 platform/bulk/build_provider_links.py [--min-share 0.05]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
from collections import Counter, defaultdict

VERSION = "provider-links-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OV = os.path.join(ROOT, "data", "overlays")
W = os.path.join(ROOT, "data", "water")
OUT = os.path.join(W, "provider_links.json")
VERIFIED_IN = os.path.join(W, "provider_links.verified.json")
REGISTRY_IN = os.path.join(W, "district_registry.json")
MIN_SHARE = 0.05                  # an overlap under this share of BOTH polygons is a sliver, not a candidate

VERIFY_CCN_PWS = ("the utility's own statement of the PWS id it operates under the CCN (a will-serve letter or tariff names both), "
                  "the PUC's utility record for the CCN where it names the TCEQ PWS id, or TCEQ's SDWIS/State system record where it "
                  "carries the CCN — records_requests/water/ holds the prepared requests")
VERIFY_WUG_PWS = ("TWDB's planning database record for the entity naming its PWS id, or the utility's own statement; the 2027 plan "
                  "boundaries were drawn from the Water Service Boundary Viewer and the planning groups' feedback, so a near-total "
                  "overlap is expected where the entity IS the system, and still not a record that it is")
VERIFY_WUG_CCN = ("the utility's own statement, or the PUC's utility record naming the planning entity; the plan's entity is a "
                  "demand-accounting unit and the CCN a certificate, and one entity can hold several certificates or none")


def _norm(s) -> str:
    t = re.sub(r"[^A-Z0-9 ]+", " ", str(s or "").upper())
    t = re.sub(r"\b(CITY OF|TOWN OF|VILLAGE OF|THE)\b", " ", t)
    t = re.sub(r"\b(WSC|SUD|MUD|WCID|FWSD|PUD)\b", lambda m: m.group(0), t)
    return " ".join(t.split())


def names_agree(a, b) -> bool | None:
    """Whether two records' names are the same utility name after style is
    stripped ('CITY OF X' ≡ 'X'); None when either is blank. A witness, not
    a basis: two utilities can share a name."""
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return None
    return na == nb or (len(na) > 6 and (na in nb or nb in na))


def _load_json(path: str):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _geoms(path: str, id_key: str, name_key: str):
    """[(id, name, shapely geometry)] for an overlay, ONE per identifier:
    a CCN granted as several bounded areas is several polygons under one
    number (10640 SAN ANTONIO WATER SYSTEM is fourteen), and comparing each
    polygon separately listed the same pair fourteen times. The polygons
    are unioned by identifier so an overlap is measured against the whole
    certificated (or reported) area. Geometry is made valid for the area
    arithmetic (a self-touching ring throws in intersection); the overlay
    itself is never rewritten."""
    from shapely.geometry import shape
    from shapely.validation import make_valid
    from shapely.ops import unary_union
    d = _load_json(path)
    parts: dict = {}
    names: dict = {}
    for f in (d or {}).get("features", []):
        p, g = f.get("properties") or {}, f.get("geometry")
        if not g or not p.get(id_key):
            continue
        s = shape(g)
        if not s.is_valid:
            s = make_valid(s)
        k = str(p[id_key]).strip()
        parts.setdefault(k, []).append(s)
        names.setdefault(k, str(p.get(name_key) or "").strip())
    out = []
    for k, gs in parts.items():
        g = gs[0] if len(gs) == 1 else unary_union(gs)
        out.append((k, names[k], g))
    return out


def overlaps(A: list, B: list, min_share: float = MIN_SHARE) -> list[dict]:
    """Every pair (a, b) whose areas overlap by at least min_share of either
    polygon, with the share of each: [{"a": id, "b": id, "share_of_a", "share_of_b"}].
    Shares are ratios of areas computed in the layer's own degrees, which
    cancel within a pair at one latitude; they are shares, not acreages."""
    from shapely.strtree import STRtree
    tree = STRtree([g for _, _, g in B])
    out = []
    for aid, aname, ag in A:
        if ag.is_empty or ag.area <= 0:
            continue
        for j in tree.query(ag):
            bid, bname, bg = B[j]
            if bg.is_empty or bg.area <= 0 or not ag.intersects(bg):
                continue
            try:
                inter = ag.intersection(bg).area
            except Exception:                                    # noqa: BLE001  (GEOS on a bad ring)
                inter = ag.buffer(0).intersection(bg.buffer(0)).area
            sa, sb = inter / ag.area, inter / bg.area
            if sa >= min_share or sb >= min_share:
                out.append({"a": aid, "a_name": aname, "b": bid, "b_name": bname, "share_of_a": round(sa, 4), "share_of_b": round(sb, 4),
                            "mutual_share": round(min(sa, sb), 4), "shape": shape_word(sa, sb)})
    return out


def shape_word(sa: float, sb: float) -> str:
    """How two areas sit on each other, from their shares: COINCIDENT when
    each holds most of the other (the two agencies drew the same area),
    A_INSIDE_B / B_INSIDE_A when one is a small part of the other (a POA's
    certificate inside a city's reported area is enveloped, not matched),
    PARTIAL otherwise. Arithmetic on the drawings, never a finding about
    who serves."""
    if sa >= 0.8 and sb >= 0.8:
        return "COINCIDENT"
    if sa >= 0.8 and sb < 0.2:
        return "A_INSIDE_B"
    if sb >= 0.8 and sa < 0.2:
        return "B_INSIDE_A"
    return "PARTIAL"


def _row(kind: str, a: tuple, b: tuple, status: str, basis: str, evidence: list, verify: str | None, **extra) -> dict:
    r = {"id": f"{kind}:{a[1]}:{b[1]}", "kind": kind, "a": {"type": a[0], "id": a[1], "name": a[2]}, "b": {"type": b[0], "id": b[1], "name": b[2]},
         "status": status, "basis": basis, "evidence": evidence, "what_would_verify": verify}
    r.update(extra)
    return r


def build(min_share: float = MIN_SHARE, out_path: str = OUT) -> dict:
    today = _dt.date.today().isoformat()
    ccn = _geoms(os.path.join(OV, "ccn_water.geojson"), "CCN_NO", "UTILITY")
    pws = _geoms(os.path.join(OV, "pws_areas.geojson"), "PWSID", "NAME")
    wug = _geoms(os.path.join(OV, "wug_2027.geojson"), "RWP_ID", "NAME")
    ccn_meta = (_load_json(os.path.join(OV, "ccn_water.meta.json")) or {})
    pws_meta = (_load_json(os.path.join(OV, "pws_areas.meta.json")) or {})
    wug_meta = (_load_json(os.path.join(OV, "wug_2027.meta.json")) or {})
    puc = (_load_json(os.path.join(W, "puc_water_utilities.json")) or {})
    systems = ((_load_json(os.path.join(ROOT, "data", "pws", "systems.json")) or {}).get("systems") or {})
    swp = (_load_json(os.path.join(W, "swp_2027.json")) or {})
    wugs = swp.get("wugs") or {}
    wells = (_load_json(os.path.join(W, "pws_source_wells.json")) or {}).get("meta") or {}
    npdes = (_load_json(os.path.join(W, "npdes_permits.json")) or {}).get("meta") or {}
    verified_in = _load_json(VERIFIED_IN) or {"rows": []}
    rows: list[dict] = []
    ccn_names = {i: n for i, n, _ in ccn}

    # VERIFIED: the PUC register under the CCN number the CCN layer carries.
    for no, u in (puc.get("utilities") or {}).items():
        if u.get("ccn_in_water_service_area_layer"):
            rows.append(_row("ccn_water<->puc_iou", ("ccn_water", no, ccn_names.get(no, "")), ("puc_iou", no, u.get("utility_name") or ""),
                             "VERIFIED", "the PUC's own register lists the utility under this CCN number; the CCN layer carries the same number",
                             [{"source": puc.get("meta", {}).get("source"), "read": puc.get("meta", {}).get("retrieved"), "identifier": "CCN number",
                               "names_agree": names_agree(ccn_names.get(no), u.get("utility_name"))}], None,
                             rate_regulated_by=u.get("rate_regulated_by")))

    # VERIFIED, imported from records responses (import_provider_links.py).
    for r in verified_in.get("rows") or []:
        rows.append(r)
    # VERIFIED from TCEQ's district registry (build_district_registry.py): only
    # the rows it accepted on identifiers. A pair a records response already
    # verifies keeps that row and gains the registry as further evidence.
    registry = _load_json(REGISTRY_IN) or {"meta": {}, "links": []}
    by_id = {r["id"]: r for r in rows}
    n_reg = 0
    for l in registry.get("links") or []:
        if l.get("status") != "ACCEPTED":
            continue
        ev = [dict(e, identifiers=f"district {l['evidence'][0].get('district')}") for e in l.get("evidence") or []]
        if l["id"] in by_id:
            by_id[l["id"]]["evidence"] += ev
            continue
        what = {"district<->pws": "operates the public water system", "ccn_water<->pws": "operates the public water system under this water CCN",
                "district<->ccn_water": "holds this water CCN", "district<->ccn_sewer": "holds this sewer CCN"}.get(l["kind"], "is linked")
        r = _row(l["kind"], (l["a"]["type"], l["a"]["id"], l["a"].get("name") or ""), (l["b"]["type"], l["b"]["id"], l["b"].get("name") or ""),
                 "VERIFIED", f"TCEQ's Water Districts Database record for district {l['evidence'][0].get('district')} states that the district {what}",
                 ev, None)
        rows.append(r)
        by_id[r["id"]] = r
        n_reg += 1
    imported_pairs = {(r["a"]["id"], r["b"]["id"]) for r in rows if r.get("status") == "VERIFIED" and r["kind"] in ("ccn_water<->pws", "wug<->pws", "wug<->ccn_water")}

    # CANDIDATES by boundary overlap, with the name as a second witness.
    def cands(kind, A, B, atype, btype, bnames, verify):
        n = 0
        for o in overlaps(A, B, min_share):
            agree = names_agree(o["a_name"], bnames.get(o["b"], o["b_name"]))
            ev = [{"source": f"boundary overlap: {atype} layer vs {btype} layer", "computed": today,
                   "share_of_a": o["share_of_a"], "share_of_b": o["share_of_b"], "mutual_share": o["mutual_share"], "shape": o["shape"]},
                  {"source": "names on the two records", "names_agree": agree}]
            if (o["a"], o["b"]) in imported_pairs and f"{kind}:{o['a']}:{o['b']}" in by_id:
                by_id[f"{kind}:{o['a']}:{o['b']}"]["evidence"] += ev      # the record's row gains the overlap; no second row
                n += 1
                continue
            status = "VERIFIED" if (o["a"], o["b"]) in imported_pairs else "CANDIDATE"
            rows.append(_row(kind, (atype, o["a"], o["a_name"]), (btype, o["b"], bnames.get(o["b"], o["b_name"])), status,
                             "two agencies' boundaries overlap" + ("; the names agree" if agree else "; the names differ" if agree is False else ""),
                             ev, verify if status == "CANDIDATE" else None))
            n += 1
        return n
    sys_names = {k: v.get("name") or "" for k, v in systems.items()}
    wug_names = {k: v.get("name") or "" for k, v in wugs.items()}
    n_cp = cands("ccn_water<->pws", ccn, pws, "ccn_water", "pws", sys_names, VERIFY_CCN_PWS)
    n_wp = cands("wug<->pws", wug, pws, "wug", "pws", sys_names, VERIFY_WUG_PWS)
    n_wc = cands("wug<->ccn_water", wug, ccn, "wug", "ccn_water", ccn_names, VERIFY_WUG_CCN)

    # Indexes and per-identifier summaries: how many candidates each side has,
    # so a consumer can say "one candidate" and "three candidates" apart.
    by: dict = {"ccn_water": defaultdict(list), "pws": defaultdict(list), "wug": defaultdict(list), "district": defaultdict(list), "ccn_sewer": defaultdict(list)}
    for i, r in enumerate(rows):
        for side in ("a", "b"):
            t = r[side]["type"]
            if t in by:
                by[t][r[side]["id"]].append(i)
    status_counts = Counter(r["status"] for r in rows)
    kind_counts = Counter((r["kind"], r["status"]) for r in rows)
    ccn_with_pws = {r["a"]["id"] for r in rows if r["kind"] == "ccn_water<->pws"}
    pws_with_ccn = {r["b"]["id"] for r in rows if r["kind"] == "ccn_water<->pws"}
    shape_counts = Counter((r["kind"], r["evidence"][0].get("shape")) for r in rows if r["status"] == "CANDIDATE")
    agree_counts = Counter((r["kind"], next((e.get("names_agree") for e in r["evidence"] if "names_agree" in e), None)) for r in rows if r["status"] == "CANDIDATE")
    meta = {"version": VERSION, "built": today, "rows": len(rows), "by_status": dict(status_counts),
            "by_kind_and_status": {f"{k} {s}": n for (k, s), n in sorted(kind_counts.items())},
            "candidate_name_agreement": {f"{k}: names {'agree' if a else 'differ' if a is False else 'blank'}": n for (k, a), n in sorted(agree_counts.items(), key=str)},
            "candidate_shapes": {f"{k}: {sh}": n for (k, sh), n in sorted(shape_counts.items(), key=str)},
            "shape_words": {"COINCIDENT": "each area holds at least 80% of the other — two agencies drew the same area",
                            "A_INSIDE_B": "the first area lies at least 80% inside the second and is under 20% of it — enveloped, not matched",
                            "B_INSIDE_A": "the second area lies at least 80% inside the first and is under 20% of it",
                            "PARTIAL": "anything else"},
            "min_share": min_share,
            "coverage": {"ccn_numbers": len(ccn), "ccn_with_a_pws_candidate": len(ccn_with_pws), "ccn_without": len(ccn) - len(ccn_with_pws),
                         "pws_ids": len(pws), "pws_with_a_ccn_candidate": len(pws_with_ccn), "pws_without": len(pws) - len(pws_with_ccn),
                         "wug_entities": len(wug), "wug_with_a_pws_candidate": len({r["a"]["id"] for r in rows if r["kind"] == "wug<->pws"}),
                         "wug_with_a_ccn_candidate": len({r["a"]["id"] for r in rows if r["kind"] == "wug<->ccn_water"})},
            "verified_elsewhere": {"pws<->gwdb_well": {"where": "data/water/pws_source_wells.json", "basis": "TCEQ's source inventory names TWDB's state well number",
                                                       "wells_resolved": wells.get("resolved") or wells.get("wells_resolved"), "note": "counted here, held there"},
                                   "wug<->plan_entity": {"where": "data/overlays/wug_2027.meta.json", "basis": (wug_meta.get("join") or {}).get("basis"),
                                                         "matched": (wug_meta.get("join") or {}).get("matched")}},
            "unresolved": {"wastewater_permit<->provider": {"permits": npdes.get("permits"), "why": "ICIS-NPDES and TCEQ's outfalls carry a permittee NAME and no CCN or PWS id; "
                                                                                                    "a name is not a link, so no permit is attached to any provider here",
                                                              "what_would_resolve": "the permittee's own statement of its PWS id or CCN, or TCEQ's permit record naming the "
                                                                                    "district or utility number; TCEQ's Water Districts Database records name a district's PWS ids "
                                                                                    "and CCNs (build_district_registry.py) but no wastewater permit, so they do not close this"}},
            "sources": {"ccn_water": {"vintage": ccn_meta.get("vintage"), "retrieved": ccn_meta.get("retrieved")},
                        "pws_areas": {"vintage": pws_meta.get("vintage"), "retrieved": pws_meta.get("retrieved")},
                        "wug_2027": {"vintage": wug_meta.get("vintage"), "retrieved": wug_meta.get("retrieved")},
                        "puc_iou": {"retrieved": (puc.get("meta") or {}).get("retrieved")},
                        "imported_verified_rows": len(verified_in.get("rows") or []),
                        "district_registry": {"retrieved": (registry.get("meta") or {}).get("retrieved"), "districts": (registry.get("meta") or {}).get("districts"),
                                              "verified_rows_added": n_reg, "registry_links": (registry.get("meta") or {}).get("links"),
                                              "scope": "districts TCEQ's Water Districts Database places in the six pilot counties — not statewide"}},
            "custodians": {"ccn": "Public Utility Commission of Texas (since 1 September 2014; TCEQ's guidance viewplaninst.pdf: 'Information concerning CCN and rates "
                                  "information has been removed' from the former Water Utility Database, now the Water Districts Database)",
                           "pws": "TCEQ (SDWIS/State; EPA's SDWIS federal copy is what is held here)",
                           "plan_entity": "Texas Water Development Board (regional water planning database)",
                           "wastewater_permit": "TCEQ (TPDES) and EPA (ICIS-NPDES)"},
            "note": ("VERIFIED rows name an authoritative record; CANDIDATE rows are two agencies' boundaries overlapping, with the name recorded as a witness and "
                     "never as the basis; one-to-many is kept and no candidate is promoted here. Read at render time by platform/etl/providerlinks.py.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "links": rows, "by": {t: dict(m) for t, m in by.items()}}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--min-share", type=float, default=MIN_SHARE)
    a = ap.parse_args(argv)
    m = build(a.min_share)
    print(f"provider links: {m['rows']:,} rows {m['by_status']}; {m['by_kind_and_status']}")
    print(f"  coverage {m['coverage']}")
    print(f"  candidate name agreement {m['candidate_name_agreement']} → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
