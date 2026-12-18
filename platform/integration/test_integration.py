#!/usr/bin/env python3
"""test_integration — the integration layer between Acre AI and Renovo, on synthetic fixtures and, where the
county records are on the machine, on the Martin County pilot tract (Section 70, Block B, Abstract 346).

    python3 platform/integration/test_integration.py

The pilot's historical figures (the register of 2026-10-16) are test expectations only: the layer derives every
figure from the records, and these checks hold it to them. No party name is printed, and the checks assert that
none reaches a workspace, a report or an API answer. Synthetic names are of the "Jane Example" kind.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import http.server
import io
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "platform"))

from integration import acreage as A  # noqa: E402
from integration import entitlements as E  # noqa: E402
from integration import flags as F  # noqa: E402
from integration import identity as I  # noqa: E402
from integration import provenance as P  # noqa: E402
from integration import water_demand as W  # noqa: E402
from integration.sources import renovo as RN  # noqa: E402

_fails = 0
_passes = 0


def check(cond, msg):
    global _fails, _passes
    print(("  [PASS] " if cond else "  [FAIL] ") + msg)
    if cond:
        _passes += 1
    else:
        _fails += 1


def raises(fn, exc=Exception) -> bool:
    try:
        fn()
    except exc:
        return True
    return False


print("\nflags: everything off unless switched on")
check(not F.enabled({}) and not F.party_names({}) and F.renovo_url({}) is None,
      "with no flag set the integration, party names and the Renovo adapter are all off")
check(F.enabled({"ACRE_INTEGRATION": "on"}) and F.enabled({"ACRE_INTEGRATION": "TRUE"})
      and not F.enabled({"ACRE_INTEGRATION": "maybe"}) and not F.enabled({"ACRE_INTEGRATION": "0"}),
      "a flag is on only for 1, true, on or yes")
check(F.renovo_url({"ACRE_INTEGRATION": "1", "RENOVO_API_URL": "http://x"}) is None
      and F.renovo_url({"ACRE_INTEGRATION": "1", "ACRE_INTEGRATION_RENOVO": "1", "RENOVO_API_URL": "http://x/"})
      == "http://x"
      and F.renovo_url({"ACRE_INTEGRATION_RENOVO": "1", "RENOVO_API_URL": "http://x"}) is None,
      "the Renovo adapter needs the integration, its own flag and an address")
snap = F.snapshot({"ACRE_INTEGRATION": "1", "ACRE_INTEGRATION_RENOVO": "1", "RENOVO_API_URL": "http://secret:9/"})
check("http" not in json.dumps(snap) and snap["renovo_configured"] is True,
      "the health snapshot names flags and states, never the address")
check(raises(lambda: F.on("NOT_A_FLAG", {}), KeyError), "an unknown flag is refused")

print("\nprovenance: a value travels with its basis, and an unknown date stays unknown")
check(raises(lambda: P.evidence("x", "guessed", "s")) and P.evidence("x", "measured", "s", value=1)["value"] == 1,
      "evidence refuses a basis outside measured, reported, estimated, inferred and unverified")
check(raises(lambda: P.Availability("fine", "s")) and P.Availability("stale", "s").usable
      and not P.Availability("unavailable", "s").usable, "availability has six states, three of them usable")
import datetime as _dt  # noqa: E402
check(P.stale(None, 30) is None and P.stale("2026-01-01", 30, _dt.date(2026, 3, 1)) is True
      and P.stale("2026-02-20", 30, _dt.date(2026, 3, 1)) is False, "an undated source is neither fresh nor stale")

print("\nidentity: normalised identifiers, a canonical id, and matches that never merge on their own")
check([I.norm_abstract(v) for v in ("A-346", "Abst. 346", "Abstract No. 346", 346)] == ["346"] * 4
      and I.norm_block("Blk B") == "B" and I.norm_block("Block 35") == "35" and I.norm_section("Sec. 70") == "70"
      and I.norm_fips(317) == "48317" and I.norm_fips("48317") == "48317" and I.norm_fips("12") == "48012",
      "abstract, block, section and county are normalised from the ways the sources write them")
check(I.parse_legal("All of Section 70, Block B, Example Survey, Abstract 346") ==
      {"section": "70", "block": "B", "abstract": "346"}
      and I.parse_legal("SW/4 of Sec 70 Blk B A-346") == {"section": "70", "block": "B", "abstract": "346"}
      and "section" in I.parse_legal("Sections 69 and 70, Block B").get("ambiguous", [])
      and I.parse_legal("") == {},
      "a legal description gives the survey unit it names; two sections give neither, and say so")
u = I.survey_unit(317, "A-346", "B", 70)
check(I.property_uid(u) == "tx:48317:a346:bB:s70"
      and I.property_uid({}, county_fips=317, cad_account="00600-00070") == "tx:48317:cad:00600-00070"
      and raises(lambda: I.property_uid(I.survey_unit(317, None, "B", 70)), ValueError),
      "a canonical id needs a county and a complete survey section or an account")
check(I.compare_units(u, I.survey_unit(317, 346, "B", 70))["method"] == "survey_section"
      and I.compare_units(u, I.survey_unit(317, 346, "B", 69))["conflict"] == ["section"]
      and I.compare_units(u, I.survey_unit(317, 346, None, None))["method"] == "survey_partial",
      "two survey units agree in full, in part, or conflict")
cw = I.Crosswalk()
m1 = cw.link(I.property_uid(u), I.Identifier("api", "42-317-00001", "test"), "exact_identifier")
m2 = cw.link(I.property_uid(u), I.Identifier("cad_account", "A-1", "test"), "spatial_overlap")
m3 = cw.link(I.property_uid(u), I.Identifier("api", "42-317-00002", "test"), "exact_identifier",
             conflicts=["the permit puts it in Section 76"])
check(m1.linked and not m1.needs_review and m2.needs_review and m2.confidence == "medium" and not m2.linked
      and m3.confidence == "low" and m3.needs_review,
      "an exact identifier links; geographic overlap waits for review; any conflict lowers a match and holds it")
cw.decide(m2.id, "confirm", "Jane Example", at="2026-12-18T00:00:00+00:00")
cw.decide(m3.id, "reject", "Jane Example", at="2026-12-18T00:00:00+00:00")
check(m2.linked and m2.confidence == "high" and not m3.linked and not cw.review_queue()
      and len(cw.identifiers(I.property_uid(u))) == 2 and m2.evidence[-1]["claim"] == "reviewed: confirm",
      "a person's decision confirms or rejects a match, keeps its evidence, and empties the queue")
check(raises(lambda: I.Identifier("nickname", "x", "s")) and raises(lambda: cw.decide(m1.id, "maybe", "x")),
      "an unknown identifier kind or decision is refused")

print("\nacreage: one outline counted once, the measures kept apart, a requirement never met on a conflict")
acc = [{"account": "a", "legal_acres": 300.0, "drawn_acres": 640.0, "centroid": (31.0, -102.0)},
       {"account": "b", "legal_acres": 300.0, "drawn_acres": 640.0, "centroid": (31.0, -102.0)},
       {"account": "c", "legal_acres": None, "drawn_acres": 80.0, "centroid": (31.1, -102.0)}]
r = A.reconcile(acc)
check(r["mapped_acres"] == 720.0 and r["appraisal_acres"] == 600.0 and r["drawn_acres_if_each_account_were_counted"]
      == 1360.0 and len(r["outlines"]) == 2 and r["appraisal_accounts_missing_acres"] == ["c"]
      and any("counted once" in f for f in r["flags"]),
      "two accounts on one outline are counted once; an account without legal acres is named")
check(A.requirement(r, 700)["status"] == "unresolved" and A.requirement(r, 700)["verify_by_survey"]
      and A.requirement(r, 500)["status"] == "met" and A.requirement(r, 800)["status"] == "not_met"
      and A.requirement(r, None, 650)["status"] == "unresolved",
      "a requirement one measure meets and another fails is unresolved and asks for a survey")
check(A.requirement(A.reconcile([]), 10)["status"] == "unresolved" and raises(lambda: A.requirement(r)),
      "with no acreage known a requirement is unresolved; a requirement needs a bound")
grp = A.outlines([{"account": "x", "drawn_acres": 50.0, "centroid": None},
                  {"account": "y", "drawn_acres": 50.0, "centroid": (31.0, -102.0)}])
check(len(grp) == 1 and grp[0]["basis"] == "inferred",
      "two accounts of the same drawn acreage, one without a centroid, are grouped as inferred, not measured")

print("\nwater demand: fixed conversions, average and peak apart")
p = W.profile(1, "mgd", days=90, well_yield_gpm=250)
check(abs(p["average"]["gpm"] - 694.444) < 0.01 and abs(p["average"]["afy"] - 1120.14) < 0.01
      and abs(p["average"]["bbl_per_day"] - 23809.52) < 0.01 and abs(p["period"]["acre_feet"] - 276.20) < 0.01
      and p["wells_at_yield"]["wells"] == 3 and p["wells_at_yield"]["basis"] == "estimated",
      "1 million gallons a day is 694.4 gpm, 1,120.1 acre-ft/yr and 276.2 acre-feet over 90 days")
p2 = W.profile(500, "gpm", peak_factor=1.5, hours_per_day=12)
check(abs(p2["peak"]["gpm"] - 750.0) < 1e-6 and abs(p2["pumping_rate_gpm"] - 1500.0) < 1e-6
      and abs(W.to_gpd(1, "afy") - 892.74) < 0.01 and W.to_gpd(100, "bbl_per_day") == 4200.0,
      "a peak factor raises the peak, fewer pumping hours raise the pumping rate")
check(raises(lambda: W.to_gpd(-1, "gpd")) and raises(lambda: W.to_gpd(1, "cfs"))
      and raises(lambda: W.profile(1, "gpd", peak_factor=0.5)) and raises(lambda: W.profile(1, "gpd", days=0)),
      "a negative demand, an unknown unit, a peak under one and an empty period are refused")

print("\nentitlements: a plan names its features, and party names are in none by default")
check(E.allowed("pilot", "land") and not E.allowed("pilot", "title.parties") and not E.allowed("land", "title")
      and not any("title.parties" in v for v in E.DEFAULT.values()) and raises(lambda: E.allowed("pilot", "x"),
                                                                              KeyError),
      "the default plans keep party names out, and an unknown feature is refused")
os.environ["ACRE_ENTITLEMENTS"] = json.dumps({"pilot": ["land"]})
check(E.features("pilot") == {"land"}, "a deployment can replace the plans")
del os.environ["ACRE_ENTITLEMENTS"]

print("\nRenovo adapter: its contract on a stand-in server, and Acre still answers when Renovo does not")
FIX = {"/healthz": {"ok": True},
       "/api/tracts": [{"id": 11, "county_fips": "48317", "abstract_label": "A-346", "block": "B", "section": "70",
                        "acres": 640.0, "wells": 8, "hbp": "HELD", "opp": 41},
                       {"id": 12, "county_fips": "48317", "abstract_label": "A-346", "block": "B", "section": "71",
                        "acres": 640.0}],
       "/api/tract/11": {"id": 11, "owners": ["Jane Example", "John Example"], "mail_address": "1 Example Rd",
                         "acres": 640.0, "interests": [{"owner": "Jane Example", "nri": 0.0625}]}}
calls = {"n": 0, "fail": 0}


class Stand(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        calls["n"] += 1
        path = self.path.split("?")[0]
        if calls["fail"]:
            calls["fail"] -= 1
            self.send_response(500)
            self.end_headers()
            return
        if path not in FIX:
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps(FIX[path]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stand)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
rc = RN.RenovoClient(base, timeout=2.0)
check(rc.health().status == "available", "a Renovo that answers is available")
ft = rc.find_tract(u)
c11 = next(c for c in ft["candidates"] if c["renovo_tract"] == 11)
c12 = next(c for c in ft["candidates"] if c["renovo_tract"] == 12)
check(c11["method"] == "survey_section" and c12["method"] is None and c12["conflict"] == ["section"],
      "Renovo's tracts are compared label by label: the same section matches, another section is a conflict")
det = rc.tract_section(11, "")
check("owners" not in det["data"] and det["data"].get("owners_count") == 2 and "mail_address" not in det["data"]
      and "owner" not in det["data"]["interests"][0] and "Jane" not in json.dumps(det),
      "owners' names and addresses are removed from Renovo's answers; their count stays")
calls["fail"] = 1
check(rc.health().status == "available" and calls["fail"] == 0, "a server error is retried once")
port = srv.server_address[1]
srv.shutdown()
srv.server_close()
dead = RN.RenovoClient(f"http://127.0.0.1:{port}", timeout=0.5, retries=0, breaker_after=2, breaker_seconds=60)
a1, a2 = dead.health(), dead.health()
t0 = time.monotonic()
a3 = dead.health()
check(a1.status == "unavailable" and a2.status == "unavailable" and a3.status == "unavailable"
      and "not called again" in a3.reason and time.monotonic() - t0 < 0.1,
      "a Renovo that does not answer is unavailable, and after two failures it is not called for a while")
check(RN.RenovoClient(None).health().status == "not_configured", "with no address the adapter says not configured")
_on = {"ACRE_INTEGRATION": "on", "ACRE_INTEGRATION_RENOVO": "on", "RENOVO_API_URL": "http://renovo.internal:8000"}
check(F.renovo_web_url(dict(_on, RENOVO_WEB_URL="https://renovo.example/")) == "https://renovo.example"
      and F.renovo_web_url(_on) is None
      and F.renovo_web_url(dict(_on, RENOVO_WEB_URL="javascript:alert(1)")) is None
      and F.renovo_web_url({"ACRE_INTEGRATION": "on", "RENOVO_WEB_URL": "https://renovo.example"}) is None,
      "Renovo's address for a browser is used only with the adapter on, and only as an http or https address")
_link = "https://renovo.example/mineral/#/tract/11/overview"
_md = RN.mineral_desk("https://renovo.example", {"candidates": [dict(c11), dict(c12), {"renovo_tract": "1/../x"}]})
check([c["mineral_desk"] for c in _md["candidates"]] == [_link, None, None]
      and all(c["mineral_desk"] is None for c in RN.mineral_desk(None, {"candidates": [dict(c11)]})["candidates"]),
      "a Mineral Desk link only for a tract whose labels agree; none for a conflict, a bad id or no address")
check(RN.strip_names({"grantors": ["A"], "doc": {"parties": [1, 2], "vol": 3}}) ==
      {"grantors_count": 1, "doc": {"parties_count": 2, "vol": 3}}, "names are stripped at any depth")

# ---------------------------------------------------------------- the Martin County pilot, on the county records
MARTIN = os.path.isfile(os.path.join(ROOT, "data", "records", "martin", "dossiers", "sec70-blk-b", "scope.json"))
REGISTER = os.path.join(ROOT, "docs", "video", "acre-ai-martin", "exports", "register.csv")


GENERIC_PARTIES = {"PUBLIC", "THE PUBLIC", "UNKNOWN", "VARIOUS", "SEE RECORD"}


def party_strings() -> set[str]:
    """The register's party names, held in memory only, for the checks that none leaks; never printed. A generic
    word the register writes where a party would be ("PUBLIC") is not a name, and is left out."""
    out = set()
    with open(REGISTER, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            for col in ("grantors", "grantees"):
                for s in (row.get(col) or "").split(";"):
                    s = " ".join(s.split()).upper()
                    if len(s) >= 6 and s not in GENERIC_PARTIES and len(re.findall(r"[A-Z]{2,}", s)) >= 2:
                        out.add(s)
    return out


def leaks(names: set[str], text: str) -> list[str]:
    """The party strings found in a text as whole words (never printed: the caller counts them)."""
    up = " ".join(text.upper().split())
    return [n for n in names if re.search(r"(?<![A-Z0-9])" + re.escape(n) + r"(?![A-Z0-9])", up)]


print("\nthe county's inventory: outlines, accounts and the archive's links, without a dossier")
from integration.sources import acre_records as RECX  # noqa: E402
check(RECX.county_fips("Martin") == "48317" and RECX.county_fips("midland") == "48329"
      and RECX.county_name("48317") == "Martin" and RECX.county_fips("Nowhere") is None,
      "a county's FIPS and name come from the state's county boundaries")
_g70 = [r["account"] for r in RECX.outline_group("Martin", "00600-00070-00100-000002")]
check(_g70 == ["00600-00070-00100-000000", "00600-00070-00100-000002", "00600-00070-00100-000008"]
      and RECX.outline_group("Martin", "00600-00070-00100-000006") == []
      and len(RECX.outline_group("Martin", "00600-00069-00100-000000")) == 1,
      "the inventory draws three of Section 70's accounts on one outline and lacks the fourth; Section 69's account "
      "is alone on its own")
_ld = RECX.linked_documents("Martin", ["00600-00069-00100-000000"])
_c69 = _ld["counts"]["00600-00069-00100-000000"]
check(_ld["available"] and _c69["corroborated"] == 31 and _c69["candidate"] == 140 and len(_ld["documents"]) == 171
      and _ld["links_as_of"] == "2026-10-21" and all(d["parties"] == "withheld" for d in _ld["documents"])
      and not any(k in d for d in _ld["documents"] for k in ("grantors", "grantees", "names_on_page", "text")),
      "Section 69's account: 31 corroborated and 140 candidate documents read from the archive by kind, date and "
      "volume, with no party field and no link text; names-only links are counted, never used")

print("\nthe tract's outline, read only from the portal's cache")
from integration.sources import acre_outline as OUTL  # noqa: E402
_acc = ["00600-00070-00100-000000", "00600-00070-00100-000002", "00600-00070-00100-000006",
        "00600-00070-00100-000008"]
_tmpo = tempfile.mkdtemp(prefix="acre-outline-test-")
os.makedirs(os.path.join(_tmpo, "Martin"))
_ring = [[-101.90, 32.42], [-101.88, 32.42], [-101.88, 32.44], [-101.90, 32.44], [-101.90, 32.42]]
for _a in _acc[:2]:                     # a SYNTHETIC test outline, labelled as one: no real polygon is written here
    with open(os.path.join(_tmpo, "Martin", _a + ".json"), "w", encoding="utf-8") as _fh:
        json.dump({"prop_id": "SYNTHETIC-1", "rings": [_ring], "tax_year": "2026", "fetched": "2026-12-18",
                   "synthetic": True}, _fh)
_got = OUTL.for_accounts("Martin", _acc, root=_tmpo)
check(len(_got["outlines"]) == 1 and _got["outlines"][0]["accounts"] == _acc[:2] and _got["outlines"][0]["synthetic"]
      and (_got["outlines"][0]["drawn_acres"] or 0) > 0 and _got["availability"]["status"] == "incomplete"
      and _got["missing_accounts"] == _acc[2:],
      "a cached outline is kept once for the accounts drawn on it, the accounts without one are named, and a synthetic "
      "test outline says it is one")
_none = OUTL.for_accounts("Martin", _acc, root=tempfile.mkdtemp(prefix="acre-outline-empty-"))
check(_none["availability"]["status"] == "unavailable" and _none["outlines"] == [],
      "with no outline cached the read says so, and nothing is fetched")

if MARTIN and os.path.isfile(REGISTER):
    from integration import report as REP  # noqa: E402
    from integration import workspace as WSB  # noqa: E402
    from integration.sources import acre_records as REC  # noqa: E402

    print("\nthe Martin County pilot: Section 70, Block B, Abstract 346, read from the records")
    t0 = time.time()
    ws = WSB.build("Martin", "sec70-blk-b", min_acres=630,
                   demand={"value": 1, "unit": "mgd", "days": 90, "well_yield_gpm": 250},
                   renovo=RN.RenovoClient(None))
    built_s = time.time() - t0

    class _Answering(RN.RenovoClient):          # Renovo answering with the stand-in's two tracts, without a server
        def find_tract(self, unit: dict) -> dict:
            return {"availability": P.Availability("available", "renovo", "a stand-in").to_dict(),
                    "candidates": [dict(c11), dict(c12)]}
    _wr = WSB.build("Martin", "sec70-blk-b", min_acres=630, renovo=_Answering(None),
                    renovo_web="https://renovo.example")["tabs"]["minerals"]["renovo"]
    check([c["mineral_desk"] for c in _wr["candidates"]] == [_link, None]
          and _wr["availability"]["status"] == "available",
          "with Renovo answering, the Minerals tab lists its tracts, with a link only for the one that agrees")
    o, ti = ws["tabs"]["overview"], ws["tabs"]["title"]
    check(ws["uid"] == "tx:48317:a346:bB:s70" and o["location"]["survey_unit"] == u,
          "the tract's canonical id comes from the dossier's survey unit")
    check(o["acreage"]["mapped_acres"] == 638.1 and o["acreage"]["appraisal_acres"] == 625.0
          and o["acreage"]["discrepancy_acres"] == 13.1
          and o["acreage"]["drawn_acres_if_each_account_were_counted"] == 2552.4
          and len(ws["tabs"]["surface"]["acreage"]["outlines"]) == 1
          and len(ws["tabs"]["surface"]["acreage"]["outlines"][0]["accounts"]) == 4,
          "four accounts share one outline: 638.1 ac mapped once, 625.0 ac on the roll, 13.1 ac apart")
    from integration.sources import acre_infra as INF  # noqa: E402
    inf = ws["tabs"]["infrastructure"]
    near_ = {n["layer"]: n for n in inf["nearest"]}
    ap0 = json.load(open(os.path.join(ROOT, "data", "facilities", "airports.geojson")))["features"][0]["geometry"]
    check(near_["highways"]["name"] == "SH0137" and near_["highways"]["distance_mi"] < 1
          and near_["airports"]["name"].startswith("Stanton Municipal") and 15 < near_["airports"]["distance_mi"] < 25
          and all(n["retrieved"] for n in inf["nearest"]) and {w["layer"] for w in inf["within"]}
          == {"wind_turbines", "solar_projects", "dams", "bridges"}
          and any(t["what"] == "electric utility territory" and t["names"] for t in inf["territories"])
          and inf["availability"]["status"] == "incomplete" and "not on this machine" in inf["not_held"]
          and INF.seg_distance((0.0, 0.0), (1.0, -1.0), (1.0, 1.0)) == 1.0
          and INF.distance_mi(ap0["coordinates"][1], ap0["coordinates"][0], ap0) == 0.0,
          f"infrastructure from the held layers: {near_['highways']['name']} "
          f"{near_['highways']['distance_mi']} mi from the point, the nearest airport and rail line, counts within "
          f"a radius, the electric territory; transmission, substations and pipelines said to be not held")
    check(o["requirement"]["status"] == "unresolved" and o["requirement"]["verify_by_survey"]
          and o["requirement"]["by_measure"] == {"mapped": "meets", "appraisal": "fails"}
          and any("Order a boundary survey" in c["item"] for c in ws["checklist"]),
          "a 630-acre requirement is unresolved, never a confirmed match, and the checklist asks for a survey")
    check(any("00600-00070-00100-000006" in r["risk"] and "parcel inventory" in r["risk"]
              for r in ws["tabs"]["risks"]["risks"])
          and any("00600-00070-00100-000006" in r["risk"] and "document link" in r["risk"]
                  for r in ws["tabs"]["risks"]["risks"]),
          "the account the parcel inventory and the records' links both miss is named")
    check(len(ti["instruments"]) == 125 and ti["index_entries"] == 131
          and ti["index_entries_by_source"] == {"index books": 51, "return logs": 80}
          and ti["then"] == {"located": 23, "read": 23, "machine_checked": 4} and ti["register_as_of"] == "2026-10-16",
          "the register of 2026-10-16: 125 instruments from 131 index entries, 23 located and read, 4 machine-checked")
    check(ti["now"]["located"] == 121 and ti["now"]["not_located"] == ["DR 64 p.118", "DR 70 p.162", "DR 78 p.23",
                                                                       "DR 95 p.493"]
          and ti["reconcile_as_of"] == "2026-10-21",
          "the reconcile of 2026-10-21 locates 121 of the 125, and names the four still missing")
    check(ti["citations_made"] == {"not_delivered": 1, "not_located": 26, "not_read_yet": 30, "other_county": 2,
                                   "resolved": 64} and len(ti["unresolved_citations"]) == 57,
          "the read instruments make 123 citations: 64 resolved, 2 to another county, 57 open")
    lr = ti["lease_release"]
    check(len(lr) == 1 and lr[0]["lease"]["filed"] == "1948-10-19" and lr[0]["release"]["filed"] == "1958-10-18"
          and lr[0]["lease"]["doc_id"] == "S2b5bd41d2f0e:d0084" and lr[0]["series_of_the_cited_volume"] == "OGL"
          and lr[0]["basis"] == "unverified",
          "the 1948 oil and gas lease is tied to its 1958 release by the release's own citation, as unverified")
    wl = ws["tabs"]["minerals"]["wells"]
    check(wl["wells_on_tract"] == 8 and wl["laterals_under"] == 20 and len(wl["wells"]) == 18
          and all(w["position"] for w in wl["wells"]),
          "eight wells mapped on the tract, twenty laterals under it, every API placed from the county's store")
    xw = ws["identity"]["crosswalk"]
    conf = {m["identifier"]["value"] for m in xw["matches"] if m["identifier"]["kind"] == "api" and m["conflicts"]}
    check(conf == {"42-317-41506", "42-317-42020"} and len(xw["review_queue"]) == 16
          and all(not m["linked"] for m in xw["matches"] if m["identifier"]["kind"] == "cad_account"),
          "two wells whose permits sit in Section 76 conflict; accounts and wells wait for review, none merged")
    kinds = {}
    for wx in wl["wells"]:
        kinds.setdefault(wx["placement"]["kind"], set()).add(wx["api10"])
    gj = json.loads(REP.geojson(ws))
    drawn = {f["properties"]["api"]: f["properties"]["placement"] for f in gj["features"]
             if f["properties"].get("kind") == "well surface"}
    check(kinds.get("disputed") == {"42-317-41506", "42-317-42020", "42-317-42212", "42-317-42213", "42-317-42214"}
          and len(kinds.get("on", ())) == 6 and len(kinds.get("off", ())) == 7
          and all(drawn[a] == "disputed" for a in kinds["disputed"])
          and not any(wx["placement"]["say"] == "on the tract" for wx in wl["wells"] if wx["placement"]["kind"] != "on")
          and any("42-317-42214" in c["item"] and "drilled" in c["item"] for c in ws["checklist"]),
          "where the Commission's map and a permit disagree on a well's section, the well is disputed: never drawn "
          "or said as on the tract, and the checklist asks where it was drilled")
    _ol = ws["tabs"]["overview"]["location"]["outline"]
    _polys = [f for f in json.loads(REP.geojson(ws))["features"] if f["geometry"]["type"] == "Polygon"]
    check(_ol["availability"]["status"] in ("available", "incomplete", "unavailable")
          and len(_polys) == len(_ol["outlines"]) and all("rings" not in p for p in _ol["outlines"]),
          f"the overview says whether an outline is held ({_ol['availability']['status']} here), and the places file "
          "draws each held polygon once")
    w = ws["tabs"]["water"]["readiness_water"]
    check(w.get("stamps", {}).get("parcel.gcd") == "Permian Basin UWCD"
          and w.get("stamps", {}).get("parcel.major_aquifer") == "Ogallala" and w["read_at"] == "centroid"
          and ws["tabs"]["water"]["oilfield_water"]["route"] == "oilfield-lens",
          "the water read gives the district and aquifer at the centroid, apart from the oilfield water lens")
    check(ws["availability"]["renovo"]["status"] == "not_configured" and o["minerals"]["wells_on_tract"] == 8,
          "with Renovo not configured the workspace still builds, and says Renovo is not configured")
    names = party_strings()
    md = REP.markdown(ws)
    leaked = leaks(names, json.dumps(ws)) + leaks(names, md)
    check(names and not leaked and "grantor" not in md.lower(),
          f"none of the register's {len(names)} party names reaches the workspace or the report")
    check("Requirement of 630 acres: unresolved" in md and "| Mapped outline | 638.1 |" in md
          and REP.instruments_csv(ws).splitlines()[0].count(",") == 10 and "grantor" not in REP.instruments_csv(ws)
          and len(json.loads(REP.geojson(ws))["features"]) >= 19 and "<table>" in REP.to_html(ws),
          "the report, the CSV (no party column) and the GeoJSON are written from the workspace")
    check(built_s < 60, f"the workspace builds in {built_s:.1f} s on this machine")

    print("\nthe API: signed-in, workspace-scoped, plan-checked, and absent when the flag is off")
    try:
        from fastapi import FastAPI, HTTPException, Request
        from fastapi.testclient import TestClient
        HAVE_API = True
    except Exception:                                               # noqa: BLE001
        HAVE_API = False
    if HAVE_API:
        from integration import api as IAPI  # noqa: E402
        con = sqlite3.connect(":memory:", check_same_thread=False)
        con.row_factory = sqlite3.Row
        lock = threading.RLock()
        USERS = {"ana": {"id": 1, "workspace_id": 1, "role": "analyst", "workspace": {"plan": "pilot"}},
                 "vic": {"id": 2, "workspace_id": 1, "role": "viewer", "workspace": {"plan": "pilot"}},
                 "oth": {"id": 3, "workspace_id": 2, "role": "analyst", "workspace": {"plan": "pilot"}},
                 "land": {"id": 4, "workspace_id": 3, "role": "analyst", "workspace": {"plan": "land"}},
                 "trial": {"id": 5, "workspace_id": 4, "role": "analyst", "workspace": {"plan": "trial"}},
                 "adm": {"id": 6, "workspace_id": 1, "role": "admin",
                         "workspace": {"plan": "pilot", "slug": "acre-demo"}}}
        LOG = []

        def q(sql, args=()):
            with lock:
                return [dict(r) for r in con.execute(sql, args).fetchall()]

        def q1(sql, args=()):
            with lock:
                r = con.execute(sql, args).fetchone()
                return dict(r) if r else None

        def x(sql, args=()):
            with lock:
                cur = con.execute(sql, args)
                con.commit()
                return cur.lastrowid or 0

        KEYS = {"Bearer acre_test_ana": "ana"}            # a bearer key, as Renovo's router sends it

        def current(request: Request):
            who = request.headers.get("x-test-user") or KEYS.get(request.headers.get("authorization") or "")
            if who not in USERS:
                raise HTTPException(401, "sign in")
            return dict(USERS[who])

        def require(uu, *roles):
            if uu["role"] not in roles:
                raise HTTPException(403, "role")

        def project_for(uu, pid):
            if pid != 7 or uu["workspace_id"] != 1:
                raise HTTPException(404, "no such project")
            return {"id": 7}

        CHROME = next((c for c in (os.environ.get("ACRE_CHROME"), "/opt/pw-browsers/chromium") if c
                       and os.path.exists(c)), None)
        IAPI.bind(q=q, q1=q1, x=x, log=lambda ws_, u_, t_: LOG.append((ws_, t_)), current=current, require=require,
                  project_for=project_for, con=con, chrome=CHROME)
        appx = FastAPI()
        appx.include_router(IAPI.router)
        cl = TestClient(appx)
        H = lambda who: {"x-test-user": who}                         # noqa: E731
        uid = "tx:48317:a346:bB:s70"
        check(cl.get("/api/v1/integration/search?abstract=346").status_code == 401,
              "an unsigned request is refused")
        rs = cl.get("/api/v1/integration/search?county=Martin&abstract=346", headers=H("ana"))
        check(rs.status_code == 200 and rs.json()["results"][0]["uid"] == uid and rs.headers.get("x-correlation-id"),
              "searching Martin County for Abstract 346 finds the tract, and the answer carries a correlation id")
        ah = cl.get("/api/v1/integration/search?account=00600-00070-00100-000006", headers=H("ana")).json()["results"]
        check(len(ah) == 1 and ah[0]["method"] == "spatial_overlap" and ah[0]["confidence"] == "low"
              and ah[0]["needs_review"] and ah[0]["conflicts"]
              and cl.get("/api/v1/integration/search?county=Martin&section=71&abstract=346", headers=H("ana"))
              .json()["results"] == []
              and cl.get("/api/v1/integration/search", headers=H("ana")).status_code == 422,
              "an account finds its tract by overlap, at the crosswalk's own confidence and open for review; a "
              "conflicting section finds nothing; an empty search is refused")
        rp = cl.get(f"/api/v1/integration/property/{uid}?min_acres=630&demand=1&unit=mgd&days=90",
                    headers={**H("ana"), "x-correlation-id": "corr-1"})
        jp = rp.json()
        check(rp.status_code == 200 and jp["tabs"]["overview"]["requirement"]["status"] == "unresolved"
              and rp.headers["x-correlation-id"] == "corr-1" and jp["correlation_id"] == "corr-1"
              and abs(jp["tabs"]["water"]["demand"]["average"]["gpm"] - 694.444) < 0.01,
              "the property answers with the requirement unresolved, the demand sized, and the caller's id")
        check(cl.get("/api/v1/integration/property/tx:48317:a1:bB:s1", headers=H("ana")).status_code == 404
              and cl.get(f"/api/v1/integration/property/{uid}?unit=cfs&demand=1", headers=H("ana")).status_code
              == 422 and cl.get(f"/api/v1/integration/property/{uid}?min_acres=-5", headers=H("ana")).status_code
              == 422, "an unknown property is 404; a bad unit or a negative acreage is 422")
        jl = cl.get(f"/api/v1/integration/property/{uid}", headers=H("land")).json()
        check(jl["tabs"]["title"]["availability"]["status"] == "restricted"
              and jl["tabs"]["minerals"]["availability"]["status"] == "restricted"
              and cl.get(f"/api/v1/integration/property/{uid}/report.md", headers=H("trial")).status_code == 403,
              "a plan without title or minerals gets those tabs restricted, and one without reports gets no report")
        mid = next(m["id"] for m in jp["identity"]["crosswalk"]["matches"]
                   if m["identifier"]["value"] == "00600-00070-00100-000000")
        check(cl.post(f"/api/v1/integration/reviews/{mid}", json={"uid": uid, "decision": "confirm"},
                      headers=H("vic")).status_code == 403
              and cl.post(f"/api/v1/integration/reviews/{mid}", json={"uid": uid, "decision": "maybe"},
                          headers=H("ana")).status_code == 422
              and cl.post("/api/v1/integration/reviews/nope", json={"uid": uid, "decision": "confirm"},
                          headers=H("ana")).status_code == 404,
              "a viewer cannot decide a match; a decision is confirm or reject; an unknown match is 404")
        rr = cl.post(f"/api/v1/integration/reviews/{mid}", json={"uid": uid, "decision": "confirm", "note": "survey"},
                     headers=H("ana"))
        mine = cl.get(f"/api/v1/integration/property/{uid}", headers=H("ana")).json()
        theirs = cl.get(f"/api/v1/integration/property/{uid}", headers=H("oth")).json()
        m_mine = next(m for m in mine["identity"]["crosswalk"]["matches"] if m["id"] == mid)
        m_their = next(m for m in theirs["identity"]["crosswalk"]["matches"] if m["id"] == mid)
        check(rr.status_code == 200 and m_mine["verification"] == "confirmed" and m_mine["linked"]
              and m_their["needs_review"] and not m_their["linked"] and mid not in mine["identity"]["crosswalk"]
              ["review_queue"] and any("integration review: confirm" in t for _, t in LOG),
              "a confirmation links the account in its own workspace only, and is written to the activity log")
        sv = cl.post("/api/v1/integration/saved", json={"uid": uid, "project_id": 7, "min_acres": 630},
                     headers=H("ana"))
        check(sv.status_code == 200 and cl.post("/api/v1/integration/saved", json={"uid": uid, "project_id": 8},
                                                headers=H("ana")).status_code == 404
              and cl.post("/api/v1/integration/saved", json={"uid": uid}, headers=H("vic")).status_code == 403
              and cl.get("/api/v1/integration/saved", headers=H("oth")).json()["saved"] == []
              and cl.get("/api/v1/integration/saved", headers=H("ana")).json()["saved"][0]["requirement"]
              == {"min_acres": 630},
              "a property saves to the caller's own project only, a viewer cannot save, another workspace sees none")
        sid = sv.json()["id"]
        check(cl.delete(f"/api/v1/integration/saved/{sid}", headers=H("oth")).status_code == 404
              and cl.delete(f"/api/v1/integration/saved/{sid}", headers=H("ana")).status_code == 200,
              "a saved property is removed only from its own workspace")
        rm = cl.get(f"/api/v1/integration/property/{uid}/report.md?min_acres=630", headers=H("ana"))
        rh = cl.get(f"/api/v1/integration/property/{uid}/report.html", headers=H("ana"))
        rcsv = cl.get(f"/api/v1/integration/property/{uid}/instruments.csv", headers=H("ana"))
        rg = cl.get(f"/api/v1/integration/property/{uid}/places.geojson", headers=H("ana"))
        check(rm.status_code == rh.status_code == rcsv.status_code == rg.status_code == 200
              and "Requirement of 630 acres: unresolved" in rm.text and rg.json()["type"] == "FeatureCollection"
              and not leaks(names, rm.text + rh.text + rcsv.text + rg.text),
              "the four exports answer, and none carries a party name")
        rk = cl.get(f"/api/v1/integration/property/{uid}/places.kml", headers=H("ana"))
        rx = cl.get(f"/api/v1/integration/property/{uid}/workbook.xlsx?min_acres=630&demand=1&unit=mgd&days=90",
                    headers=H("ana"))
        rp = cl.get(f"/api/v1/integration/property/{uid}/report.pdf", headers=H("ana"))
        import openpyxl  # noqa: E402
        wbk = openpyxl.load_workbook(io.BytesIO(rx.content))
        cells = " ".join(str(c.value) for sh in wbk.worksheets for row in sh.iter_rows() for c in row
                         if c.value is not None)
        summ = {r[0].value: r[1].value for r in wbk["Summary"].iter_rows(min_row=2)}
        check(rk.status_code == 200 and "kml" in rk.headers["content-type"]
              and rk.text.count("<Placemark>") == len(rg.json()["features"])
              and rx.status_code == 200 and rx.content[:2] == b"PK"
              and wbk.sheetnames == ["Summary", "Instruments", "Wells", "Checklist", "Demand"]
              and wbk["Instruments"].max_row == len(list(csv.reader(io.StringIO(rcsv.text))))
              and summ["Mapped acres"] == 638.1 and summ["Appraisal acres"] == 625.0
              and summ["Requirement of 630 acres"] == "unresolved"
              and (rp.status_code == 200 and rp.content[:4] == b"%PDF" if CHROME else rp.status_code == 501)
              and not leaks(names, rk.text + cells)
              and REP._cell("=HYPERLINK(1)") == "'=HYPERLINK(1)" and REP._cell("-1") == "'-1" and REP._cell(5) == 5
              and REP._inline("**a** *b* `c` <d> 3 * 4") == "<b>a</b> <i>b</i> <code>c</code> &lt;d&gt; 3 * 4"
              and f"<code>{uid}</code>" in rh.text and "<i>A research workspace" in rh.text
              and all(cl.get(f"/api/v1/integration/property/{uid}/{f_}", headers=H("trial")).status_code == 403
                      for f_ in ("places.kml", "workbook.xlsx", "report.pdf")),
              "the places as KML (a placemark a feature), the workbook (summary, instruments, wells, checklist, "
              "demand) and the PDF the portal's browser prints; no party in any; no cell starts a formula; a plan "
              "without reports gets none")
        _u69 = "tx:48317:cad:00600-00069-00100-000000"
        cmp_ = cl.get(f"/api/v1/integration/compare?uid={uid}&uid={_u69}&min_acres=630", headers=H("vic")).json()
        cmr = {r_["label"]: r_["values"] for r_ in cmp_["rows"]}
        cmt = cl.get(f"/api/v1/integration/compare?uid={uid}&uid={_u69}", headers=H("trial")).json()
        check([c_["uid"] for c_ in cmp_["columns"]] == [uid, _u69] and cmr["Mapped acres"][0] == 638.1
              and cmr["Appraisal acres"][0] == 625.0 and cmr["Requirement"][0] == "630 acres: unresolved"
              and cmr["Kind"] == ["researched (a dossier)", "an appraisal account (no dossier)"]
              and cmr["Records"][0].startswith("125 instruments") and "171 documents" in cmr["Records"][1]
              and cmr["Disputed well placements"] == [5, "not known (no outline)"]
              and "score" not in json.dumps(cmp_["columns"]) and "no combined score" in cmp_["note"]
              and {r_["label"]: r_["values"] for r_ in cmt["rows"]}["Wells"] == ["restricted (not in the plan)"] * 2
              and [cl.get(f"/api/v1/integration/compare?{q_}", headers=H("ana")).status_code for q_ in (
                  f"uid={uid}", f"uid={uid}&uid={uid}", "&".join(f"uid=tx:48317:cad:x{i}" for i in range(7)),
                  f"uid={uid}&uid=tx:48317:a1:bB:s1")] == [422, 422, 422, 404],
              "two properties side by side from their own workspaces, in the order asked: the pilot's 638.1 and 625.0 "
              "acres and its unresolved requirement beside an account's; no combined score; a restricted tab stays "
              "restricted; one property, the same twice, seven, or an unknown one are refused")
        cov = cl.get("/api/v1/integration/coverage?county=Martin", headers=H("ana")).json()
        fam = cov["families"]
        mineral = {p["name"]: p["status"] for p in fam["mineral data"]["parts"]}
        check(fam["title research"]["status"] == "available" and fam["document images"]["status"] == "restricted"
              and fam["mineral data"]["status"] == "incomplete"
              and mineral["mineral ownership, leases and title (Renovo)"] == "not_configured"
              and mineral["wellbores (Railroad Commission)"] == "available",
              "coverage tells each kind apart: title research held, images for the team only, Renovo not connected "
              "while the Commission's wellbores are held")
        from integration import coverage as COVX  # noqa: E402
        from integration.sources import acre_records as RECX  # noqa: E402
        parts = {p["name"]: p for k in COVX.CATEGORIES for p in fam[k]["parts"]}
        books = len([b for b in os.listdir(os.path.join(ROOT, "data", "records", "martin", "index_books"))
                     if os.path.isdir(os.path.join(ROOT, "data", "records", "martin", "index_books", b))])
        rec = json.load(open(os.path.join(ROOT, "data", "records", "martin", "reconcile", "summary.json")))
        check(list(fam) == list(COVX.CATEGORIES) and cov["fips"] == "48317"
              and parts["county clerk index"]["books"] == books
              and parts["county clerk index"]["entries"] == rec["index_entries"]
              and parts["large-tract inventory"]["accounts"] == len(RECX.county_inventory("Martin"))
              and parts["research dossiers"]["dossiers"] == len(RECX.dossiers("martin"))
              and parts["statewide parcel index"]["status"] == "unavailable"
              and parts["page images (the county's delivery)"]["status"] == "unavailable"
              and not leaks(names, json.dumps(cov)),
              f"Martin's figures are the stores' own: {books} index books, {rec['index_entries']:,} entries, "
              f"the inventory's accounts, one dossier; no parcel index or page image on this machine; no party name")
        sw = cl.get("/api/v1/integration/coverage/statewide", headers=H("vic"))
        swj = sw.json()
        check(sw.status_code == 200 and len(swj["counties"]) == 254 and len({c["fips"] for c in swj["counties"]}) == 254
              and all(sum(swj["totals"][k].values()) == 254 for k in swj["categories"])
              and swj["totals"]["clerk indexes"].get("available") == 1
              and swj["totals"]["water evidence"].get("available", 0) > 200
              and next(c for c in swj["counties"] if c["county"] == "Martin")["status"]["clerk indexes"] == "available"
              and cl.get("/api/v1/integration/coverage?county=Nowhere", headers=H("ana")).status_code == 404
              and cl.get("/api/v1/integration/coverage?county=dewitt", headers=H("ana")).json()["county"] == "DeWitt",
              "statewide coverage lists the 254 counties once each, totals add up in every kind, a viewer may read it, "
              "a name not a county is not found, and a name in any case finds its county")
        lz = cl.get(f"/api/v1/integration/property/{uid}/oilfield-lens", headers=H("ana"))
        lzj = lz.json()
        facts = [f for p in lzj.get("parts") or [] for f in p["facts"]]
        check(lz.status_code == 200 and [p["part"] for p in lzj["parts"]] == ["supply", "demand", "disposal"]
              and lzj["district"] == "Permian Basin UWCD" and lzj["read_at"] == "centroid"
              and "no part of the Readiness Water score" in lzj["is_not"]
              and lzj["availability"]["status"] in ("available", "incomplete") and len(facts) == lzj["facts"] > 0
              and all(f.get("text") or f.get("silence") for f in facts) and all(f.get("reach") for f in facts),
              f"the oilfield lens reads at the tract's point in three parts, {lzj.get('facts')} facts each with its "
              "reach and an absence said as one, apart from the Readiness Water score")
        check(cl.get(f"/api/v1/integration/property/{uid}/oilfield-lens", headers=H("land")).status_code == 403
              and not leaks(names, json.dumps(lzj)),
              "a plan without advanced water gets no lens, and the lens carries no party name")
        md = cl.get(f"/api/v1/integration/property/{uid}/report.md", headers=H("ana")).text
        check("## Oilfield water lens" in md and "### Supply" in md and "### Disposal" in md
              and "no part of the Readiness Water score" in md
              and "## Oilfield water lens" not in cl.get(f"/api/v1/integration/property/{uid}/report.md",
                                                         headers=H("land")).text,
              "the report carries the lens for a plan with advanced water, and leaves it out otherwise")
        u69 = "tx:48317:cad:00600-00069-00100-000000"
        r69 = cl.get(f"/api/v1/integration/property/{u69}?min_acres=645", headers=H("ana"))
        j69 = r69.json()
        ac69 = j69["tabs"]["overview"]["acreage"]
        check(r69.status_code == 200 and j69["kind"] == "account" and j69["uid"] == u69
              and ac69["appraisal_acres"] == 640.0 and abs(ac69["mapped_acres"] - 650.5) < 0.1
              and j69["tabs"]["overview"]["requirement"]["status"] == "unresolved"
              and j69["tabs"]["title"]["source"] == "links" and len(j69["tabs"]["title"]["documents"]) == 171
              and j69["tabs"]["minerals"]["wells"]["wells"]
              and all(w["placement"]["kind"] == "near" for w in j69["tabs"]["minerals"]["wells"]["wells"])
              and not leaks(names, json.dumps(j69)),
              "an account with no dossier opens from the inventory and the records: 640.0 roll and 650.5 drawn "
              "acres, a 645-acre requirement unresolved, 171 linked documents, wells near the point never called on "
              "the tract, and no party name")
        red = cl.get("/api/v1/integration/property/tx:48317:cad:00600-00070-00100-000002", headers=H("ana")).json()
        s69 = cl.get("/api/v1/integration/search?county=Martin&account=00600-00069-00100-000000",
                     headers=H("ana")).json()["results"]
        check(red["uid"] == uid and s69 and s69[0]["uid"] == u69 and s69[0]["kind"] == "account"
              and s69[0]["confidence"] == "high"
              and cl.get("/api/v1/integration/property/tx:48317:cad:NO-SUCH", headers=H("ana")).status_code == 404,
              "an account a dossier holds opens the dossier's property; an inventory account is found by search; an "
              "unknown one is not found")
        md69 = cl.get(f"/api/v1/integration/property/{u69}/report.md", headers=H("ana")).text
        csv69 = cl.get(f"/api/v1/integration/property/{u69}/instruments.csv", headers=H("ana")).text
        check("No research dossier" in md69 and "| Filed | Type | Reference | Link |" in md69
              and csv69.splitlines()[0] == "doc_id,filed,type,series,volume,page,instrument,link,kind"
              and len(csv69.splitlines()) == 172 and not leaks(names, md69 + csv69),
              "the account's report and CSV list its linked documents without parties")
        pl = cl.get("/api/v1/integration/pilot", headers=H("ana")).json()
        cats = set(c for t in pl["tracts"] for c in t["categories"])
        check(len(pl["tracts"]) == 25 and pl["tracts"][0]["uid"] == uid and len({t["uid"] for t in pl["tracts"]}) == 25
              and cats >= {"researched", "adjoining", "overlapping_accounts", "conflicting_acreage", "incomplete_title",
                           "incomplete_match", "mineral_activity", "water_questions", "surface_constraints"}
              and all(t["chosen_by"] for t in pl["tracts"]),
              f"the pilot holds 25 tracts chosen by rule, the researched one first, every category of the mix covered "
              f"({pl.get('from')})")
        from integration import pilot as PILOTX  # noqa: E402
        man = PILOTX.manifest()
        if man:
            fresh = PILOTX.select("Martin")
            check(fresh["tracts"] == man["tracts"],
                  "the pilot's manifest is what the rules give from the records today (rebuild it with "
                  "python3 platform/integration/pilot.py --write)")
        sv = cl.post("/api/v1/integration/saved", json={"uid": uid, "project_id": 7, "min_acres": 630},
                     headers=H("ana")).json()
        ch = cl.get(f"/api/v1/integration/saved/{sv['id']}/changes", headers=H("ana")).json()
        snap_rows = q("select * from integ_snapshots where saved_id=?", (sv["id"],))
        orphans = q("select id from integ_snapshots where saved_id not in (select id from integ_saved)")
        check(ch["changes"] == [] and ch["since"] and len(snap_rows) == 1 and not orphans
              and not leaks(names, snap_rows[0]["snapshot_json"])
              and json.loads(snap_rows[0]["snapshot_json"])["title"]["instruments"] == 125,
              "saving a property keeps a snapshot of its records (125 instruments, no party name), and a check at once "
              "observes no change; a removed saved property leaves no snapshot behind")
        old = json.loads(snap_rows[0]["snapshot_json"])
        old["title"]["located_now"] = 120
        old["records"]["reconcile"] = "2026-10-01"
        x("update integ_snapshots set snapshot_json=? where id=?", (json.dumps(old), snap_rows[0]["id"]))
        ch2 = cl.get(f"/api/v1/integration/saved/{sv['id']}/changes", headers=H("ana")).json()
        check(sorted(c["what"] for c in ch2["changes"]) == ["records.reconcile", "title.located_now"]
              and {c["what"]: (c["before"], c["after"]) for c in ch2["changes"]}["title.located_now"] == (120, 121)
              and "nothing is sent" in ch2["note"],
              "when the records read differently from the snapshot, exactly those facts are reported, before and now, "
              "and nothing is sent")
        ack = cl.post(f"/api/v1/integration/saved/{sv['id']}/snapshot", headers=H("ana"))
        ch3 = cl.get(f"/api/v1/integration/saved/{sv['id']}/changes", headers=H("ana")).json()
        check(ack.status_code == 200 and ch3["changes"] == []
              and cl.post(f"/api/v1/integration/saved/{sv['id']}/snapshot", headers=H("vic")).status_code == 403
              and cl.get(f"/api/v1/integration/saved/{sv['id']}/changes", headers=H("oth")).status_code == 404,
              "acknowledging takes a new snapshot; a viewer cannot, and another workspace cannot see the property")
        x("delete from integ_snapshots where saved_id=?", (sv["id"],))       # as for a row saved before monitoring
        ch4 = cl.get(f"/api/v1/integration/saved/{sv['id']}/changes", headers=H("ana")).json()
        cl.post(f"/api/v1/integration/saved/{sv['id']}/snapshot", headers=H("ana"))
        ch5 = cl.get(f"/api/v1/integration/saved/{sv['id']}/changes", headers=H("ana")).json()
        check(ch4["since"] is None and ch4["changes"] == [] and "take one" in ch4["note"]
              and ch5["since"] and ch5["changes"] == [],
              "a saved property without a snapshot says so, never \"no change\"; taking one starts the watch")
        sp_url = f"/api/v1/integration/saved/{sv['id']}"
        mv2 = lambda body, who="ana": cl.patch(sp_url, json=body, headers=H(who)).status_code  # noqa: E731
        st_codes = [mv2({"stage": "bought"}), mv2({"stage": "rejected"}), mv2({"stage": "identified"}),
                    mv2({"stage": "viewed"}, "vic"), mv2({"stage": "viewed"}, "oth"),
                    mv2({"stage": "viewed", "reason": "  first look at   the records "}),
                    mv2({"stage": "closed", "reason": "the survey settled the acreage"})]
        hist_ = cl.get(f"{sp_url}/history", headers=H("vic")).json()
        listed2 = cl.get("/api/v1/integration/saved", headers=H("ana")).json()
        row2 = next(r for r in listed2["saved"] if r["id"] == sv["id"])
        portal_db = open(os.path.join(ROOT, "platform", "portal", "db.py"), encoding="utf-8").read()
        m_st = re.search(r"(?m)^STAGES = \((.*)\)$", portal_db)
        portal_stages = re.findall(r'"([a-z]+)"', m_st.group(1)) if m_st else []
        check(st_codes == [422, 422, 409, 403, 404, 200, 200]
              and row2["stage"] == "closed" and row2["stage_reason"] == "the survey settled the acreage"
              and [e["kind"] for e in hist_["events"]] == ["stage", "stage", "snapshot", "saved"]
              and hist_["events"][1]["reason"] == "first look at the records"
              and (hist_["events"][1]["from"], hist_["events"][1]["to"]) == ("identified", "viewed")
              and hist_["stage"] == "closed" and not any(e["by_you"] for e in hist_["events"])
              and [s["id"] for s in listed2["stages"]] == portal_stages == list(IAPI.STAGES)
              and cl.get(f"{sp_url}/history", headers=H("oth")).status_code == 404,
              "a saved property moves along the portal's own stages: an unknown stage, rejecting or closing without "
              "a reason, the stage it is at, a viewer and another workspace are refused; each move is kept with its "
              "reason, and its history shows the moves, the snapshot and the save, another member's to a viewer")
        sv2 = cl.post("/api/v1/integration/saved", json={"uid": uid}, headers=H("ana")).json()
        cl.patch(f"/api/v1/integration/saved/{sv2['id']}", json={"stage": "loi"}, headers=H("ana"))
        cl.delete(f"/api/v1/integration/saved/{sv2['id']}", headers=H("ana"))
        left_ = q("select id from integ_stage_moves where saved_id=?", (sv2["id"],))
        sv3 = cl.post("/api/v1/integration/saved", json={"uid": uid}, headers=H("ana")).json()
        row3 = next(r for r in cl.get("/api/v1/integration/saved", headers=H("ana")).json()["saved"]
                    if r["id"] == sv3["id"])
        h3 = cl.get(f"/api/v1/integration/saved/{sv3['id']}/history", headers=H("ana")).json()
        cl.delete(f"/api/v1/integration/saved/{sv3['id']}", headers=H("ana"))
        check(left_ == [] and row3["stage"] == "identified" and row3["stage_reason"] is None
              and [e["kind"] for e in h3["events"]] == ["snapshot", "saved"] and all(e["by_you"] for e in h3["events"]),
              "a removed saved property takes its moves with it, so a later one given its id starts at identified; "
              "the history of one's own saved property is one's own")
        hl = cl.get("/api/v1/integration/health", headers=H("ana")).json()
        check(hl["sources"]["renovo"]["status"] == "not_configured" and "flags" in hl,
              "health reports the flags and that Renovo is not configured")
        rv = cl.get("/api/v1/integration/reviews", headers=H("ana")).json()["matches"]
        check(any(m["id"] == mid and m["verification"] == "confirmed" and m["decided_by"] and m["decided_at"]
                  for m in rv)
              and sum(1 for m in rv if m["needs_review"]) == 15,
              "the review queue lists the decided match with its decision, reviewer and time, and the fifteen "
              "still waiting")
        one = cl.get(f"/api/v1/integration/reviews?uid={uid}", headers=H("ana"))
        check(one.status_code == 200 and len(one.json()["matches"]) == len(rv)
              and cl.get("/api/v1/integration/reviews?uid=tx:1:a1", headers=H("ana")).status_code == 404,
              "the queue can be asked for one property, and an unknown property is not found")

        ps = cl.get("/api/v1/integration/projects/search",
                    params={"q": "600 to 700 acres in Martin County for a 1 MGD project"}, headers=H("ana")).json()
        c = ps["counts"]
        check(c["considered"] == c["met"] + c["unresolved"] + c["not_met"] and ps["returned"] == len(ps["results"]) > 0
              and ps["results"][0]["uid"] == uid and ps["results"][0]["requirement"] == "met"
              and all(r["requirement"] in ("met", "unresolved") and r["why"] for r in ps["results"])
              and [r["requirement"] for r in ps["results"]] == sorted((r["requirement"] for r in ps["results"]),
                                                                      key=lambda s: s != "met")
              and all(r["why"][0].startswith(r["requirement"] + ":") for r in ps["results"])
              and [r["met_by_both"] for r in ps["results"]] == sorted((r["met_by_both"] for r in ps["results"]),
                                                                      reverse=True)
              and all((r.get("water") or {}).get("district") == "Permian Basin UWCD" for r in ps["results"])
              and "Martin County" in " ".join(ps["understood"]) and "order" in ps,
              f"a project in a sentence: {c['considered']} outlines held to 600-700 acres by both measures, {c['met']} "
              f"met, {c['unresolved']} unresolved, {c['not_met']} not; the researched tract first, each with why, the "
              "water need read beside the order")
        check(cl.get("/api/v1/integration/projects/search", params={"q": "600 acres"}, headers=H("ana")).status_code
              == 422
              and cl.get("/api/v1/integration/projects/search?county=Martin", headers=H("ana")).status_code == 422,
              "a project search without a county, or without an acreage, is refused with the reason")

        print("\nverification requests: a checklist item tracked from open to verified; nothing is sent")
        rq_url = f"/api/v1/integration/property/{uid}/requests"
        survey = "Order a boundary survey of the tract"
        t1 = cl.post(rq_url, params={"min_acres": 630}, json={"item": survey}, headers=H("ana"))
        rid_ = t1.json().get("id")
        mv = lambda body, who="ana": cl.patch(f"/api/v1/integration/requests/{rid_}", json=body,  # noqa: E731
                                               headers=H(who)).status_code
        codes_ = [cl.post(rq_url, params={"min_acres": 630}, json={"item": survey}, headers=H("ana")).status_code,
                  cl.post(rq_url, json={"item": "Buy the tract"}, headers=H("ana")).status_code,
                  cl.post(rq_url, json={"item": survey}, headers=H("vic")).status_code,
                  mv({"status": "verified", "source": "x"}), mv({"status": "requested", "note": "asked a surveyor"}),
                  mv({"status": "received"}), mv({"status": "verified"}),
                  mv({"status": "verified", "source": "the survey plat of 2026-12-20"}),
                  mv({"status": "requested"}, "oth"), mv({"status": "received"}, "vic")]
        listed = cl.get(rq_url, headers=H("ana")).json()["requests"]
        rmd2 = cl.get(f"/api/v1/integration/property/{uid}/report.md", params={"min_acres": 630},
                      headers=H("ana")).text
        check(t1.status_code == 200 and codes_ == [409, 422, 403, 422, 200, 200, 422, 200, 404, 403]
              and len(listed) == 1 and listed[0]["status"] == "verified" and listed[0]["note"] == "asked a surveyor"
              and listed[0]["source"] == "the survey plat of 2026-12-20"
              and f"- [x] {survey} — " in rmd2 and "(verified)" in rmd2
              and cl.get(rq_url, headers=H("oth")).json()["requests"] == [],
              "a checklist item is tracked once, moves open → requested → received → verified one step at a "
              "time, is verified only with its source, a viewer cannot move it, another workspace cannot see it, "
              "and the report ticks it")

        print("\nfeasibility: the user's scenarios through stated formulas")
        from integration import feasibility as FZ  # noqa: E402
        sc_, probs_ = FZ.parse({"base.price_per_acre": "1000", "base.well_drilling": "100000",
                                "base.contingency_pct": "10", "base.financing_rate_pct": "5", "base.hold_years": "10",
                                "base.revenue_per_year": "150000", "base.operating_per_year": "20000",
                                "base.discount_rate_pct": "8", "low.price_per_acre": "abc", "high.hold_years": "2.5",
                                "x.y": "1"})
        one = FZ.compute(sc_["base"], 638.1, 1120.0)["figures"]
        check(probs_ == ["low price per acre is not a number",
                         "high holding period is a whole number of years, at least one"]
              and one["land_cost"] == 638100.0 and one["development_total"] == 110000.0
              and one["financing"] == round((638100 + 110000) * 0.05 * 10, 4)
              and one["total_project_cost"] == round(748100 * 1.5, 4)
              and abs(one["net_present_value"] - (-1122150 + 130000 * sum(1.08 ** -t for t in range(1, 11)))) < 0.01
              and one["water_cost_per_acre_foot"] == round(110000 / 11200, 4)
              and FZ.irr(100.0, 30.0, 5) == 0.152382 and FZ.irr(100.0, 0.0, 5) is None
              and FZ.compute({}, 638.1, None)["figures"]["total_project_cost"] is None,
              "the feasibility formulas, worked by hand: land by the acre, a contingency, simple-interest financing, "
              "the cost of water per acre-foot, net present value and internal rate of return; nothing without an "
              "input")
        fq = {"min_acres": 630, "demand": 1, "unit": "mgd", "base.price_per_acre": 1000,
              "base.revenue_per_year": 150000, "base.hold_years": 10, "base.discount_rate_pct": 8,
              "base.well_drilling": 100000, "low.price_per_acre": 800}
        fr = cl.get(f"/api/v1/integration/property/{uid}/feasibility", params=fq, headers=H("vic"))
        frj = fr.json()
        base_ = next(s for s in frj["scenarios"] if s["scenario"] == "base")
        rmd = cl.get(f"/api/v1/integration/property/{uid}/report.md", params=fq, headers=H("ana")).text
        check(fr.status_code == 200 and [s["scenario"] for s in frj["scenarios"]] == ["low", "base"]
              and base_["by_measure"]["mapped"]["figures"]["land_cost"] == round(638.1 * 1000, 4)
              and base_["by_measure"]["appraisal"]["figures"]["land_cost"] == 625000.0
              and 1120 < frj["water_demand_afy"] < 1121 and frj["sensitivity"]["rows"]
              and "## Financial scenarios (the user's assumptions)" in rmd and "| Total project cost |" in rmd
              and "net present value = " in rmd
              and cl.get(f"/api/v1/integration/property/{uid}/feasibility?base.hold_years=0",
                         headers=H("ana")).status_code == 422
              and cl.get(f"/api/v1/integration/property/{uid}/feasibility", headers=H("ana")).json()["scenarios"] == [],
              "the scenarios run on both acreage measures and the stated demand, for a viewer too; the report carries "
              "them with their formulas; a bad input is refused; with no input nothing is worked out")

        print("\nthe public preview (no sign-in; counts and dates only; events, requests and analytics)")
        from integration import preview as PRV  # noqa: E402
        check(cl.get("/api/v1/integration/preview/coverage").status_code == 404
              and cl.get("/api/v1/integration/preview/check?county=Martin&abstract=346").status_code == 404,
              "the public preview answers nothing while its flag is off")
        env_was = {k: os.environ.get(k) for k in ("ACRE_INTEGRATION", "ACRE_INTEGRATION_PREVIEW",
                                                  "ACRE_PREVIEW_WORKSPACE", "ACRE_PREVIEW_ORIGINS")}
        os.environ.update({"ACRE_INTEGRATION": "on", "ACRE_INTEGRATION_PREVIEW": "on",
                           "ACRE_PREVIEW_ORIGINS": "https://www.example.com"})
        os.environ.pop("ACRE_PREVIEW_WORKSPACE", None)
        PRV._hits.clear()
        try:
            sess = "test-session-0001"
            PV = "/api/v1/integration/preview"
            pc = cl.get(f"{PV}/check", params={"county": "martin", "abstract": "346", "block": "B", "section": "70",
                                                "session": sess})
            pcj = pc.json()
            nf = cl.get(f"{PV}/check", params={"county": "Martin", "abstract": "346", "block": "B", "section": "999",
                                                "session": "test-session-0002"}).json()
            check(pc.status_code == 200 and pcj["found"] and pcj["tract"]["kind"] == "researched"
                  and pcj["county"] == "Martin" and any("125 recorded instruments" in h for h in pcj["holds"])
                  and not any(s in pc.text for s in ("638.1", "625.0", "unresolved", "doc_id", "volume"))
                  and not leaks(names, pc.text) and not nf["found"] and nf["holds"] == []
                  and nf["kinds"]["clerk indexes"] == "available"
                  and cl.get("/api/v1/integration/preview/check?county=Nowhere&abstract=1").status_code == 404
                  and cl.get("/api/v1/integration/preview/check?county=Martin").status_code == 422,
                  "check a tract: held or not, and what is held as counts, dates and public names, without a sign-in; "
                  "no acreage figure, verdict, document reference or party name")
            pf = cl.get(f"{PV}/find", params={"q": "600 to 700 acres in Martin County for a 1 MGD project",
                                               "session": sess})
            check(pf.status_code == 200 and pf.json()["counts"] == ps["counts"] and "results" not in pf.json()
                  and pc.json()["kinds"] and cl.get("/api/v1/integration/preview/find?q=%20").status_code == 422,
                  f"find land: how many tracts meet a project ({ps['counts']['met']} of {ps['counts']['considered']}), "
                  f"the same counts as signed in, and never which")
            pd = cl.get("/api/v1/integration/preview/demo").json()
            steps = " ".join(s["text"] for s in pd["steps"])
            check(len(pd["steps"]) == 6 and "638.1" in steps and "625.0" in steps and "630-acre requirement is "
                  "unresolved" in steps and "125 recorded instruments" in steps and not leaks(names, json.dumps(pd)),
                  "the Martin demonstration reads the pilot tract step by step from its records: two measures, the "
                  "630-acre requirement unresolved, the title count, no party name")
            r0 = cl.post("/api/v1/integration/preview/demo-request", json={"email": "someone@example.com"})
            os.environ["ACRE_PREVIEW_WORKSPACE"] = "1"
            r1 = cl.post("/api/v1/integration/preview/demo-request", json={"email": "not-an-address"})
            r2 = cl.post("/api/v1/integration/preview/demo-request", json={"email": "someone@example.com",
                                                                          "role": "astronaut"})
            r4 = cl.post("/api/v1/integration/preview/demo-request", json={
                "email": "someone@example.com", "role": "developer", "counties": ["Martin"], "use": "a 1 MGD project",
                "session": sess})
            r5 = cl.post("/api/v1/integration/preview/demo-request", json={"email": "other@example.com",
                                                                          "session": "test-session-0003"})
            r6 = cl.post("/api/v1/integration/preview/demo-request", json={"email": "third@example.com"})
            rows = q("select * from integ_demo_requests order by id")
            check(r0.status_code == 503 and [r1.status_code, r2.status_code] == [422, 422]
                  and r4.status_code == 200 and r4.json()["qualified"] is True and r5.json()["qualified"] is False
                  and r6.status_code == 429 and r6.headers.get("retry-after")
                  and len(rows) == 2 and rows[0]["workspace_id"] == 1 and json.loads(rows[0]["counties"]) == ["Martin"]
                  and PRV.validate_request({"email": "a@example.com", "counties": ["Atlantis"]}, {"martin"})[0] is None,
                  "a demonstration request needs the operator's workspace and an address to reply to, its role and "
                  "counties are checked, it is qualified when its session completed a search, an address gets five an "
                  "hour, and nothing is sent")
            ev = q("select kind, session, county, outcome from integ_events order by id")
            cols = [c[1] for c in con.execute("pragma table_info(integ_events)").fetchall()]
            check([(e["kind"], e["outcome"]) for e in ev]
                  == [("check", "found"), ("check", "not_found"), ("find", "met")]
                  and ev[0]["session"] == sess and ev[0]["county"] == "Martin"
                  and cols == ["id", "at", "kind", "session", "county", "outcome"],
                  "each preview search is counted with its kind, county, outcome and the visitor's session token, "
                  "and nothing else: no address, no agent, no name")
            an = cl.get("/api/v1/integration/preview/analytics", headers=H("adm")).json()
            check(an["searches"] == 3 and an["completed"] == 2 and an["completion_rate"] == 0.667
                  and an["demo_requests"] == 2 and an["qualified_requests"] == 1 and an["conversion_rate"] == 1.0
                  and cl.get("/api/v1/integration/preview/analytics", headers=H("ana")).status_code == 403
                  and cl.get("/api/v1/integration/preview/analytics", headers=H("oth")).status_code == 403
                  and cl.get("/api/v1/integration/preview/analytics").status_code == 401
                  and cl.get("/api/v1/integration/preview/requests", headers=H("adm")).json()["requests"][0]["email"]
                  == "other@example.com",
                  "search completion (2 of 3) and qualified requests (1 of 2) are measured for an admin of the "
                  "operator's workspace alone")
            co = cl.get("/api/v1/integration/preview/coverage", headers={"Origin": "https://www.example.com"})
            ce = cl.get("/api/v1/integration/preview/coverage", headers={"Origin": "https://elsewhere.example"})
            pre = cl.options("/api/v1/integration/preview/demo-request",
                             headers={"Origin": "https://www.example.com", "Access-Control-Request-Method": "POST"})
            check(co.status_code == 200 and co.headers.get("access-control-allow-origin") == "https://www.example.com"
                  and "access-control-allow-origin" not in ce.headers and pre.status_code == 204
                  and "POST" in pre.headers.get("access-control-allow-methods", "")
                  and len(co.json()["counties"]) == 254,
                  "a listed website origin may read the preview from a browser and send it a request; another may not")
            PRV._hits.clear()
            codes = [cl.get("/api/v1/integration/preview/coverage").status_code for _ in range(61)]
            t0 = 1000.0
            fake = [PRV.limited("1.2.3.4", "request", t0 + i) for i in range(6)] + [PRV.limited("1.2.3.4", "request",
                                                                                                t0 + 3601)]
            check(codes[:60] == [200] * 60 and codes[60] == 429 and fake[:5] == [0] * 5 and fake[5] > 0 and fake[6] == 0
                  and PRV.client({"x-forwarded-for": "6.6.6.6, 10.0.0.9"}, "127.0.0.1") == "10.0.0.9"
                  and PRV.session("ok-token-123") == "ok-token-123" and PRV.session("<script>") is None,
                  "an address gets sixty preview reads a minute and five requests an hour, keyed on the address the "
                  "proxy appended; a session token that is not one is dropped")
        finally:
            PRV._hits.clear()
            for k, v in env_was.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        ws_ = cl.get("/api/v1/integration/water/search?county=Martin&aquifer=edwards", headers=H("ana")).json()
        check(0 < ws_["counts"]["matched"] <= ws_["counts"]["considered"]
              and all(any("EDWARDS" in n.upper() for n in r["facts"]["major_aquifers"] + r["facts"]["minor_aquifers"])
                      for r in ws_["results"])
              and ws_["never"].startswith("Nothing here says water is available")
              and all(r["facts"]["district_rules"]["status"] for r in ws_["results"]),
              f"the water evidence search keeps the {ws_['counts']['matched']} of {ws_['counts']['considered']} Martin "
              "outlines over the Edwards-Trinity, each with its district's rules as the store reads them, and says "
              "what it is not")
        check(cl.get("/api/v1/integration/water/search?county=Martin", headers=H("land")).status_code == 403
              and cl.get("/api/v1/integration/water/search?county=Martin&rule=maybe", headers=H("ana")).status_code
              == 422 and cl.get("/api/v1/integration/water/search?county=Nowhere", headers=H("ana")).status_code == 404,
              "the water search needs advanced water, a known rule and a known county")
        SR = IAPI.SEARCH
        nr = cl.get(f"/api/v1/integration/water/near?uid={uid}&within_mi=10&demand=1&unit=mgd&days=90&yield_gpm=250"
                    "&limit=12", headers=H("vic")).json()
        _res, _dm = nr["results"], nr["demand"]
        _key = [(SR.TIERS.index(r["tier"]), r["distance_mi"]) for r in _res]
        check(len(_res) == 12 and _key == sorted(_key) and all(r["distance_mi"] <= 10 for r in _res)
              and uid not in {r["uid"] for r in _res} and nr["counts"]["matched"] >= 12
              and round(nr["need_afy"], 1) == 1120.1 and round(_dm["period"]["acre_feet"], 1) == 276.2
              and round(_dm["average"]["gpm"], 1) == 694.4 and _dm["wells_at_yield"]["wells"] == 3
              and all(r["infrastructure"]["wells_at_yield"] == 3 for r in _res)
              and [r["supply_evidence"]["read"] for r in _res] == [True] * 10 + [False] * 2
              and all(r["questions"]["district"] and r["questions"]["driller"] and r["questions"]["engineer"]
                      for r in _res)
              and "1,120.1 acre-feet a year" in _res[0]["questions"]["district"][0]
              and "276.2 acre-feet over 90 days" in _res[0]["questions"]["district"][0]
              and nr["never"].startswith("Nothing here says water is available") and nr["center"]["uid"] == uid,
              f"the supply search around the pilot tract: {nr['counts']['matched']} tracts within 10 miles; a 1 MGD "
              "need for 90 days sized (1,120.1 acre-feet a year, 276.2 in all, 3 wells at 250 gpm); aquifer, then "
              "distance; the lens for the nearest ten; questions for each; what it is not; a viewer may read it")
        _wl = cl.get("/api/v1/integration/water/near?api=42-317-41506&within_mi=5&limit=3", headers=H("ana"))
        _bad = [cl.get(f"/api/v1/integration/water/near?{q_}", headers=H(who)).status_code for q_, who in (
            (f"uid={uid}&within_mi=0", "ana"), (f"uid={uid}&within_mi=26", "ana"),
            (f"uid={uid}&api=42-317-41506", "ana"), ("api=42-317-00000", "ana"), ("api=hello", "ana"),
            ("lat=40&lon=-100", "ana"), ("lat=32.4", "ana"),
            (f"uid={uid}", "land"))]
        check(_wl.status_code == 200 and _wl.json()["center"]["api10"] == "42-317-41506"
              and all(r["distance_mi"] <= 5 for r in _wl.json()["results"])
              and _bad == [422, 422, 422, 404, 422, 422, 422, 403]
              and len(SR.counties_near(nr["center"]["point"][0], nr["center"]["point"][1], 25)) > 2,
              "the search runs around a Commission well by its API number too, reads every county a radius reaches, "
              "and refuses a radius over 25 miles, two places at once, an unknown well, a point outside Texas, and a "
              "plan without advanced water")

        print("\nsaved searches: a search kept and run again; only the tracts that entered or left are reported")
        ss_url = "/api/v1/integration/searches"
        pq_ = {"q": "600 to 700 acres in Martin County for a 1 MGD project"}
        s1 = cl.post(ss_url, json={"kind": "project", "name": "  Martin,  600 to 700 acres ", "params": pq_,
                                   "project_id": 7}, headers=H("ana"))
        sid_ = s1.json().get("id")
        row_ = q1("select * from integ_searches where id=?", (sid_,)) or {}
        got_ = json.loads(row_.get("uids_json") or "[]")
        _post = lambda body, who="ana": cl.post(ss_url, json=body, headers=H(who)).status_code  # noqa: E731
        ss_codes = [_post({"kind": "map", "name": "x", "params": {}}),
                    _post({"kind": "project", "name": "x", "params": {"qq": "1"}}),
                    _post({"kind": "project", "name": " ", "params": pq_}),
                    _post({"kind": "project", "name": "x", "params": {"q": "600 acres"}}),
                    _post({"kind": "project", "name": "x", "params": {**pq_, "min_acres": "many"}}),
                    _post({"kind": "water", "name": "x", "params": {"aquifer": "edwards"}}),
                    _post({"kind": "project", "name": "x", "params": pq_}, "vic"),
                    _post({"kind": "water", "name": "x", "params": {"county": "Martin"}}, "land"),
                    _post({"kind": "project", "name": "x", "params": pq_, "project_id": 8})]
        listed_ = cl.get(ss_url, headers=H("ana")).json()["searches"]
        sch = cl.get(f"{ss_url}/{sid_}/changes", headers=H("ana")).json()
        check(s1.status_code == 200 and s1.json()["name"] == "Martin, 600 to 700 acres"
              and s1.json()["matched"] == len(got_) == ps["counts"]["met"] + ps["counts"]["unresolved"]
              and uid in got_ and len(listed_) == 1 and listed_[0]["params"] == pq_
              and listed_[0]["matched"] == len(got_) and ss_codes == [422, 422, 422, 422, 422, 422, 403, 403, 404]
              and sch["entered"] == [] and sch["left"] == [] and sch["kept"] == len(got_)
              and sch["counts_now"] == sch["counts_then"] and "nothing is sent" in sch["note"]
              and sch["since"] == row_.get("checked_at")
              and cl.get(ss_url, headers=H("oth")).json()["searches"] == []
              and cl.get(f"{ss_url}/{sid_}/changes", headers=H("oth")).status_code == 404,
              f"a project search is kept with the {len(got_)} tracts it matches (met or unresolved), and checked "
              "again at once none entered or left; a bad kind, parameter, name or search is refused, as are a "
              "viewer, a plan without the search and another workspace's project, which cannot see it either")
        synthetic_ = "tx:48317:cad:SYNTHETIC-TEST-ONLY"
        x("update integ_searches set uids_json=? where id=?",
          (json.dumps([u_ for u_ in got_ if u_ != uid] + [synthetic_]), sid_))
        sch2 = cl.get(f"{ss_url}/{sid_}/changes", headers=H("vic")).json()
        ack_ = cl.post(f"{ss_url}/{sid_}/snapshot", headers=H("ana"))
        sch3 = cl.get(f"{ss_url}/{sid_}/changes", headers=H("ana")).json()
        check(sch2["entered"] == [uid] and sch2["left"] == [synthetic_] and sch2["kept"] == len(got_) - 1
              and ack_.status_code == 200 and ack_.json()["matched"] == len(got_)
              and sch3["entered"] == [] and sch3["left"] == [] and sch3["since"] == ack_.json()["checked_at"]
              and cl.post(f"{ss_url}/{sid_}/snapshot", headers=H("vic")).status_code == 403
              and not leaks(names, json.dumps([listed_, sch, sch2, sch3])),
              "when the kept matches differ from a new run, exactly the tract that entered and the one that left are "
              "reported, and a viewer may look; acknowledging holds the next check to now, which a viewer cannot "
              "do; no party name in any answer")
        s2_ = cl.post(ss_url, json={"kind": "water", "name": "Edwards-Trinity, Martin",
                                    "params": {"county": "Martin", "aquifer": "edwards", "brackish": ""}},
                      headers=H("ana")).json()
        s3_ = cl.post(ss_url, json={"kind": "near", "name": "Within 10 miles of the pilot tract",
                                    "params": {"uid": uid, "within_mi": "10", "demand": 1, "unit": "mgd"}},
                      headers=H("ana")).json()
        sch4 = cl.get(f"{ss_url}/{s3_['id']}/changes", headers=H("ana")).json()
        dels_ = [cl.delete(f"{ss_url}/{sid_}", headers=H(who)).status_code for who in ("vic", "oth", "ana", "ana")]
        check(s2_["matched"] == ws_["counts"]["matched"] and s2_["params"] == {"county": "Martin", "aquifer": "edwards"}
              and s3_["matched"] == nr["counts"]["matched"] and s3_["params"]["within_mi"] == 10.0
              and sch4["entered"] == [] and sch4["left"] == [] and uid not in json.loads(
                  (q1("select uids_json from integ_searches where id=?", (s3_["id"],)) or {}).get("uids_json") or "[]")
              and dels_ == [403, 404, 200, 404]
              and [s["id"] for s in cl.get(ss_url, headers=H("ana")).json()["searches"]] == [s3_["id"], s2_["id"]],
              f"the water evidence search keeps its {s2_['matched']} tracts and the supply search its "
              f"{s3_['matched']} within 10 miles (not the tract it runs around); a kept search is removed by an "
              "analyst of its workspace alone, and once")

        print("\nnotices: made only from observed changes, kept in the outbox, sent only by a live webhook")
        nt_url = "/api/v1/integration/notices"
        sw1 = cl.post(f"{nt_url}/sweep", headers=H("ana")).json()
        snap_row = q1("select * from integ_snapshots where saved_id=? order by at desc, id desc", (sv["id"],)) or {}
        old_ = json.loads(snap_row["snapshot_json"])
        old_["title"]["located_now"] = 120
        x("update integ_snapshots set snapshot_json=? where id=?", (json.dumps(old_), snap_row["id"]))
        kept_ = json.loads((q1("select uids_json from integ_searches where id=?", (s2_["id"],)) or {})["uids_json"])
        x("update integ_searches set uids_json=? where id=?", (json.dumps(kept_[1:] + [synthetic_]), s2_["id"]))
        sw2 = cl.post(f"{nt_url}/sweep", headers=H("ana")).json()
        sw3 = cl.post(f"{nt_url}/sweep", headers=H("ana")).json()
        nl = cl.get(nt_url, headers=H("vic")).json()
        n_saved = next((n for n in sw2["new"] if n["kind"] == "saved"), {})
        n_search = next((n for n in sw2["new"] if n["kind"] == "search"), {})
        check(sw1["new"] == [] and sw1["provider"] == "outbox" and sw1["checked"] == {"saved": 1, "searches": 2}
              and sorted(n["kind"] for n in sw2["new"]) == ["saved", "search"]
              and all(n["status"] == "kept in the outbox; nothing sent" for n in sw2["new"])
              and [c["what"] for c in n_saved.get("change") or []] == ["title.located_now"]
              and n_search.get("change") == {"entered": [kept_[0]], "left": [synthetic_]}
              and sw3["new"] == [] and sw3["noticed_before"] == 2
              and nl["unread"] == 2 and len(nl["notices"]) == 2 and not leaks(names, json.dumps(nl))
              and cl.post(f"{nt_url}/sweep", headers=H("vic")).status_code == 403
              and cl.get(nt_url, headers=H("oth")).json()["notices"] == [],
              "with nothing observed a check makes no notice; with a saved property's records and a kept search's "
              "matches changed, one notice each, kept in the outbox and sent nowhere; the same changes are not "
              "noticed twice; a viewer may read the notices but not check, another workspace sees none; no party name")
        hooks_ = []

        class _Hook(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                n_ = int(self.headers.get("content-length") or 0)
                hooks_.append((self.headers.get("x-acre-signature"), self.rfile.read(n_)))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass

        hook_ = http.server.HTTPServer(("127.0.0.1", 0), _Hook)
        threading.Thread(target=hook_.serve_forever, daemon=True).start()
        nenv = {"ACRE_INTEGRATION_NOTIFY": "webhook", "ACRE_INTEGRATION_NOTIFY_SECRET": "test-secret",
                "ACRE_INTEGRATION_NOTIFY_URL": f"http://127.0.0.1:{hook_.server_address[1]}/hook"}
        nwas = {k: os.environ.get(k) for k in [*nenv, "ACRE_INTEGRATION_NOTIFY_LIVE"]}
        try:
            os.environ.update(nenv)
            os.environ.pop("ACRE_INTEGRATION_NOTIFY_LIVE", None)
            old_["records"]["reconcile"] = "2026-10-01"
            x("update integ_snapshots set snapshot_json=? where id=?", (json.dumps(old_), snap_row["id"]))
            sw4 = cl.post(f"{nt_url}/sweep", headers=H("ana")).json()
            os.environ["ACRE_INTEGRATION_NOTIFY_LIVE"] = "on"
            old_["acreage"]["mapped"] = 600.0
            x("update integ_snapshots set snapshot_json=? where id=?", (json.dumps(old_), snap_row["id"]))
            sw5 = cl.post(f"{nt_url}/sweep", headers=H("ana")).json()
        finally:
            for k, v in nwas.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            hook_.shutdown()
        sig_ok = bool(hooks_) and hooks_[0][0] == "sha256=" + hmac.new(b"test-secret", hooks_[0][1],
                                                                        hashlib.sha256).hexdigest()
        nid_ = nl["notices"][0]["id"]
        rd_ = [cl.post(f"{nt_url}/{nid_}/read", headers=H(w)).status_code for w in ("vic", "oth", "ana")]
        check(sw4["provider"] == "webhook" and len(sw4["new"]) == 1
              and sw4["new"][0]["status"].startswith("not sent: live sending is off") and len(sw5["new"]) == 1
              and sw5["new"][0]["status"] == "sent: the webhook answered 200" and len(hooks_) == 1 and sig_ok
              and json.loads(hooks_[0][1])["kind"] == "saved" and not leaks(names, hooks_[0][1].decode())
              and rd_ == [403, 404, 200] and cl.get(nt_url, headers=H("ana")).json()["unread"] == 3,
              "the webhook provider records what it would send while its live switch is off, and with it on posts "
              "the notice once, signed with the key set, to the address set (a stand-in on this machine); a notice "
              "is marked read by an analyst of its workspace")

        print("\nRenovo's Surface & Water router, against the Acre integration API over HTTP")
        import importlib.util as _ilu
        import uvicorn
        _sock = socket.socket()
        _sock.bind(("127.0.0.1", 0))
        _port = _sock.getsockname()[1]
        _sock.close()
        _srv = uvicorn.Server(uvicorn.Config(appx, host="127.0.0.1", port=_port, log_level="error"))
        threading.Thread(target=_srv.run, daemon=True).start()
        for _ in range(100):
            if _srv.started:
                break
            time.sleep(0.05)
        _spec = _ilu.spec_from_file_location("renovo_acre_api", os.path.join(ROOT, "renovo", "api", "acre_api.py"))
        assert _spec is not None and _spec.loader is not None
        RA = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(RA)
        check(not RA.enabled({}) and not RA.enabled({"RENOVO_ACRE_INTEGRATION": "on", "ACRE_API_URL": "http://x"})
              and RA.enabled({"RENOVO_ACRE_INTEGRATION": "on", "ACRE_API_URL": "http://x", "ACRE_API_KEY": "k"}),
              "Renovo mounts the router only with its flag, Acre's address and a key")
        _env = {k: os.environ.get(k) for k in ("RENOVO_ACRE_INTEGRATION", "ACRE_API_URL", "ACRE_API_KEY")}
        os.environ.update({"RENOVO_ACRE_INTEGRATION": "on", "ACRE_API_URL": f"http://127.0.0.1:{_port}",
                           "ACRE_API_KEY": "acre_test_ana"})
        try:
            rapp = FastAPI()
            rapp.include_router(RA.router)
            rc = TestClient(rapp)
            st = rc.get("/api/acre/status").json()
            rt = rc.get("/api/acre/tract", params={"county_fips": "48317", "abstract": "A-346", "block": "B",
                                                   "section": "70"}).json()
            check(st["enabled"] and st["acre"]["status"] == "available" and rt["status"] == "matched"
                  and rt["match"]["uid"] == uid and rt["acreage"]["mapped_acres"] == 638.1
                  and rt["acreage"]["appraisal_acres"] == 625.0 and rt["water"]["district"] == "Permian Basin UWCD"
                  and rt["acre_page"].endswith("/property?uid=" + uid) and rt["never"].startswith("Nothing here")
                  and not leaks(names, json.dumps(rt)),
                  "the Mineral Desk's tract A-346 Blk B Sec 70 reads Acre's property over HTTP with the server's key: "
                  "matched by survey section, 638.1 and 625.0 acres, the district, a link to Acre, no party name")
            other = rc.get("/api/acre/tract", params={"county_fips": "48329", "abstract": "346", "block": "B",
                                                      "section": "70"}).json()
            check(other["status"] == "no_match"
                  and rc.get("/api/acre/tract", params={"county_fips": "9"}).status_code == 422,
                  "the same survey numbers in another county match nothing; a tract without numbers is refused")
            os.environ["ACRE_API_KEY"] = "acre_wrong_key"
            check(rc.get("/api/acre/tract", params={"county_fips": "48317", "abstract": "346", "block": "B",
                                                    "section": "70"}).status_code == 502,
                  "a key Acre refuses is said as such, never retried as if Acre were down")
            os.environ["ACRE_API_URL"] = "http://127.0.0.1:9"
            down = rc.get("/api/acre/status").json()
            check(down["enabled"] and down["acre"]["status"] == "unavailable",
                  "with Acre unreachable the router says so, and Renovo keeps answering")
        finally:
            for k, v in _env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            _srv.should_exit = True

        print("\nthe records desk's write routes need a writer (a fix this work made to the portal)")
        acc = ("import sys, json; sys.path.insert(0, %r); import app\n"
               "from fastapi.testclient import TestClient\n"
               "app.bootstrap()\n"
               "c = TestClient(app.app, raise_server_exceptions=False)\n"
               "c.post('/api/login', json={'email': 'demo@acreai.com', 'password': 'integration-test-pw'})\n"
               "rk = c.post('/api/keys', json={'scope': 'read', 'name': 'probe-r'}).json()['key']\n"
               "wk = c.post('/api/keys', json={'scope': 'write', 'name': 'probe-w'}).json()['key']\n"
               "t = '/api/records/tract/Martin/00600-00070-00100-000000'\n"
               "def codes(k):\n"
               "    h = {'Authorization': 'Bearer ' + k}\n"
               "    return [c.post('/api/records/searches', json={'name': 'x'}, headers=h).status_code,\n"
               "            c.post(t + '/notes', json={'id': 'a', 'note': 'n'}, headers=h).status_code,\n"
               "            c.post(t + '/copy-request', json={'ids': [], 'save': True}, headers=h).status_code,\n"
               "            c.post(t + '/copy-request', json={'ids': []}, headers=h).status_code]\n"
               "print(json.dumps({'read': codes(rk), 'write': codes(wk)}))\n"
               % os.path.join(ROOT, "platform", "portal"))
        envr = dict(os.environ)
        tmpr = tempfile.mkdtemp(prefix="acre-roles-")
        for k, d in (("ACRE_PORTAL_DB", "portal.sqlite"), ("ACRE_REPORTS", "reports"), ("ACRE_INDEX", "index"),
                     ("ACRE_TILES", "tiles"), ("ACRE_AERIALS", "aerials"), ("ACRE_OUTLINES", "outlines"),
                     ("ACRE_REQUEST_FILES", "requests"), ("ACRE_GEOMETRY", "geometry"), ("ACRE_CHANGES", "changes"),
                     ("ACRE_DOCS", "docs")):
            envr[k] = os.path.join(tmpr, d)
        envr.update({"ACRE_DEMO_PASSWORD": "integration-test-pw", "ACRE_INTEGRATION": "", "ACRE_INDEX_WARM": "0"})
        ro = subprocess.run([sys.executable, "-c", acc], env=envr, capture_output=True, text=True, timeout=240,
                            cwd=os.path.join(ROOT, "platform", "portal"))
        try:
            got = json.loads(ro.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            got = {"error": ro.stderr[-300:]}
        rd, wr = got.get("read") or [403] * 4, got.get("write") or [403] * 4
        check(rd[:3] == [403, 403, 403] and rd[3] not in (401, 403) and wr[0] == 200 and not {401, 403} & set(wr),
              f"a read-only key (a viewer) cannot save a records search, set a note or keep a copy request, but may "
              f"price one; a writer is not refused by role; the tract routes then stop at this throwaway portal's "
              f"empty parcel index ({got})")

        print("\nthe portal mounts the integration only when its flag is on")
        env = dict(os.environ)
        tmp = tempfile.mkdtemp(prefix="acre-integ-")
        for k, d in (("ACRE_PORTAL_DB", "portal.sqlite"), ("ACRE_REPORTS", "reports"), ("ACRE_INDEX", "index"),
                     ("ACRE_TILES", "tiles"), ("ACRE_AERIALS", "aerials"), ("ACRE_OUTLINES", "outlines"),
                     ("ACRE_REQUEST_FILES", "requests"), ("ACRE_GEOMETRY", "geometry"), ("ACRE_CHANGES", "changes"),
                     ("ACRE_DOCS", "docs")):
            env[k] = os.path.join(tmp, d)
        env["ACRE_DEMO_PASSWORD"] = "integration-test-pw"
        probe = ("import sys; sys.path.insert(0, %r); import app; ps = app.app.openapi()['paths']; "
                 "print(sum(1 for p in ps if p.startswith('/api/v1/integration')), '/property' in ps, '/preview' in ps)"
                 % os.path.join(ROOT, "platform", "portal"))
        res = {}
        for flag, prev in (("", ""), ("on", ""), ("on", "on")):
            e2 = dict(env, ACRE_INTEGRATION=flag, ACRE_INTEGRATION_PREVIEW=prev)
            out = subprocess.run([sys.executable, "-c", probe], env=e2, capture_output=True, text=True, timeout=240,
                                 cwd=os.path.join(ROOT, "platform", "portal"))
            res[flag + prev] = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr[-300:]
        check(res[""] == "0 False False" and res["on"].split()[0] != "0" and res["on"].endswith("True False")
              and res["onon"].endswith("True True"),
              f"off: {res['']!r}; on: {res['on']!r}; with the preview: {res['onon']!r} (integration routes, the "
              f"/property page, and the /preview page only with its own flag)")
        tabs = sqlite3.connect(env["ACRE_PORTAL_DB"]).execute(
            "select name from sqlite_master where name like 'integ_%' and type='table'").fetchall()
        check(sorted(t[0] for t in tabs) == ["integ_demo_requests", "integ_events", "integ_notices", "integ_requests",
                                             "integ_reviews", "integ_saved", "integ_searches", "integ_snapshots",
                                             "integ_stage_moves"],
              "with the flag on, the portal's database gains the nine integration tables and nothing else")
    else:
        print("  (the API checks need fastapi and its test client; skipped)")
else:
    print("\n(the Martin County records are not on this machine: the pilot's checks are skipped)")

print(f"\n{_passes} passed, {_fails} failed")
sys.exit(1 if _fails else 0)
