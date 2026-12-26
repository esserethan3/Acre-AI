#!/usr/bin/env python3
"""
smoke_app — load the real map in a real browser and prove it renders.

    python3 platform/bulk/smoke_app.py

The test suites check that the app's JavaScript PARSES. Parsing is not
running: a page can parse perfectly and still show nothing because a fetch
404s, a manifest key is misspelled, or a runtime error kills boot(). Nothing
in this repo caught that class until this script, because the exports look
correct on disk either way.

So: serve platform/app on a scratch port, drive headless Chromium at it,
dump the rendered DOM, and assert what a user would actually see —

  * both manifests merged into the dataset dropdown (scored AND leads)
  * the ranked list populated with real rows
  * no dataset advertising more leads than its geojson contains
  * the LEAD POPUP actually renders every row it promises — the surface where
    the whole deal-flow product lives, and the one a --dump-dom pass never
    touches because it only appears on click. Driven over the DevTools
    protocol (node 22 has a native WebSocket; no puppeteer needed).

Chromium ships with this environment (PLAYWRIGHT_BROWSERS_PATH); if it is
absent the script says so and exits 0, because a smoke test that cannot run
must not masquerade as one that passed.

Slow (~15s) and needs a browser, so it is deliberately NOT part of
test_tx_map — run it before shipping a change to app/index.html.
"""

from __future__ import annotations
import glob, http.server, json, os, re, shutil, socketserver, subprocess
import sys, tempfile, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.path.join(ROOT, "platform", "app")
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
import leadfile                                                    # noqa: E402
PORT = 8099
BUDGET_MS = 12000

_fails: list[str] = []


def check(cond: bool, label: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'}  {label}")
    if not cond:
        _fails.append(label)


def _chromium() -> str | None:
    for pat in ("/opt/pw-browsers/chromium-*/chrome-linux/chrome",
                "/opt/pw-browsers/chromium_headless_shell-*/chrome-linux/*"):
        for p in sorted(glob.glob(pat), reverse=True):
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    return shutil.which("chromium") or shutil.which("google-chrome")


class _Threaded(socketserver.ThreadingTCPServer):
    """THREADING, and it is load-bearing rather than tidy.

    A plain TCPServer handles one CONNECTION at a time. Chromium opens several
    in parallel and HTTP/1.1 keep-alive holds the first one open, so every other
    connection starves: the page never finishes loading, a request is always
    outstanding, --virtual-time-budget therefore never expires, and the run dies
    on the 120-second subprocess timeout instead.

    It failed as an ordering-dependent flake — passing for weeks, then failing
    the day the Travis lead count changed from 9,174 to 1,237 and with it the
    set of files the page fetches. The first diagnosis (CPU contention with a
    background job) was wrong; the box was idle at load 0.94 and it still hung.
    """
    allow_reuse_address = True
    daemon_threads = True


# The page's basemap is CartoDB tiles over HTTPS. This sandbox resets outbound
# connections to them, and Chromium does not fail fast on that — it retries the
# SSL handshake per tile, which turned a 12-second virtual-time budget into a
# 268-SECOND run and blew the subprocess timeout.
#
# It surfaced as a flake and was misdiagnosed twice: first as CPU contention
# with a background job (the box was idle at load 0.94 and it still failed),
# then as a single-threaded test server starving Chromium's parallel connections
# (threading it changed nothing). The evidence that settled it was letting the
# run go to 300s — it COMPLETED at 268s with a stderr full of
# "handshake failed ... net_error -101".
#
# So: resolve every host except the local test server to NOTFOUND. A smoke test
# of our own page should not depend on a CDN being reachable, and making that
# explicit is worth more than the timeout it saves.
OFFLINE = ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]


def _serve() -> socketserver.TCPServer:
    def handler(*a, **k):
        return http.server.SimpleHTTPRequestHandler(*a, directory=APP, **k)
    srv = _Threaded(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _stop(srv: socketserver.TCPServer) -> None:
    """shutdown() only stops serve_forever; the socket stays BOUND until
    server_close(). Without this the second pass cannot bind the port."""
    srv.shutdown()
    srv.server_close()


_CDP_JS = r"""
const [,, wsUrl, expr] = process.argv;
const ws = new WebSocket(wsUrl);
let id = 0;
ws.onopen = () => ws.send(JSON.stringify({ id: ++id, method: "Runtime.evaluate",
  params: { expression: expr, returnByValue: true, awaitPromise: true } }));
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id !== 1) return;
  const r = m.result;
  if (r && r.exceptionDetails) {
    process.stderr.write("EXCEPTION: " + (r.exceptionDetails.exception?.description
                                          || r.exceptionDetails.text) + "\n", () => {
      ws.close();
      process.exitCode = 2;
    });
    return;
  }
  // console.log to a PIPE is async; process.exit() here truncates it and the
  // caller reads an empty stdout with returncode 0. Close the socket, set the
  // code, and let node exit on its own once the write has flushed.
  process.stdout.write(JSON.stringify(r?.result?.value ?? null) + "\n", () => {
    ws.close();
    process.exitCode = 0;
  });
};
ws.onerror = (e) => { console.error("WS ERROR " + e.message); process.exit(3); };
// unref: the watchdog must not keep the loop alive after a clean answer,
const t = setTimeout(() => { console.error("TIMEOUT"); process.exit(4); }, 30000);
t.unref();
"""

# One synthetic lead carrying every row the popup can show, so a row that
# stops rendering fails here instead of on someone's screen.
_LEAD = {
    "habitat": "designated critical habitat: Fountain darter (final) — ESA Section 7 consultation with a federal nexus (a 404 permit, federal money), Section 9 take rules without one; time and survey cost, not a bar — USFWS",
    "groundwater": "no groundwater district at the parcel's centroid — wells under the rule of capture, no permit · Ellenburger-San Saba aquifer — TWDB and TCEQ boundaries; yield is a driller's question",
    "protected": "Inks Lake State Park (state park) 640 m away — public land next door — PAD-US",
    "floodzones": "no floodway, velocity or 0.2% zone on the parcel — FEMA NFHL, inside FEMA's mapped area",
    "tax": "1.58% — Llano County 0.2595 + Llano ISD 0.7843 + Llano (city) 0.5387 (2025, per $100) · ≈ $1,240/yr on the assessed land value — MUD, ESD, hospital, college and water districts not counted",
    "traffic": "RM 1431 4,900 vehicles/day (2025) · station 780 m away · +12% over 5 yr — TxDOT annual count at the nearest station, not this frontage",
    "air": "in attainment for every NAAQS — EPA Green Book; no nonattainment NSR offsets here",
    "incentives": "Opportunity Zone (rural) — 2018 designation of the census tract; capital-gains deferral for a qualified opportunity fund investing here, not a grant",
    "geology": "Valley Spring Gneiss (Precambrian) · Gneiss, schist, and granite · mapped fault 410 m — aseismic; a grading and groundwater fact — Geologic Atlas of Texas 1:250,000, not a boring log",
    "rank": 1, "score": 88, "apn": "SMOKE-1", "acres": 12.5, "vpa": 1234,
    "land_val": 15425, "discount": "88% under neighborhood",
    "area_rank": "top 9% value area", "comps": 44, "play": "subdivide by right",
    "lots": 6, "basis_per_lot": 2570, "legal": "OAK HILLS", "vet": "CLEAR",
    "vet_pending": "unchecked: no legal access", "district": "Cow Creek",
    "pgma": "Hill Country — designated groundwater stress",
    "tcad": "vacant, land basis alone clears the bar (ratio 0.41)",
    "cluster": "7 leads in this subdivision — 61.2 ac combined",
    "held": "31 yrs", "flags": "AG-VALUED?, Edwards recharge zone",
    "terrain": "21% slope — steep (earthwork)",
    "flood": "42% in FEMA floodplain",
    "access": "2.9 km to nearest mapped road — access unverified",
    "buyers": "residential developer fit 71/100 on 88% of the criteria · unmeasured: school district rating, nearby subdivision activity",
    "price": "acquisition $27,204 (appraisal roll) · comparable implied $96,000 · spread +$68,796 (+253%) — evidence: roll only; "
             "the appraisal roll only — Texas is a non-disclosure state, no sale price is public; a licensed comps feed is what "
             "turns this into a bid figure",
    "notes": "no mapped public road within a kilometre of the centroid — very probably landlocked",
    "stale": "Hays Trinity GCD permit status not confirmed for 36d "
             "(was refusing new permits when last seen)",
    # the intake passes, as sitelines renders them
    "utilities": "water: KINGSLAND WSC CCN · sewer: none certificated — a CCN is "
                 "an obligation to serve, not a main at the fence",
    "road": "County Road 309 2.9 km — centroid to centreline, not frontage; legal access unverified",
    "services": "hospital Baylor Scott & White Marble Falls 14 mi · fire/EMS station 3.2 mi · school Packsaddle "
                "Elementary 2.1 mi — USGS structures points, straight-line miles, not drive time",
    "landcover": "shrub/scrub 62%, grassland/herbaceous 30%, developed 5% — NLCD 2021, 30 m pixels over a "
                 "parcel-sized window at the centroid, not a survey",
    "wetlands": "freshwater emergent wetland (PEM1C, 3.4 ac) 289 m — USFWS NWI, an inventory drawn from imagery, "
                "not a jurisdictional determination; fill in a water of the US needs a Section 404 permit",
    "streams": "Sandy Creek (intermittent) 140 m · nearest perennial water Llano River 1.8 mi — NHD centreline, "
               "not a survey; a creek is a floodplain and a drainage setback as much as an amenity",
    "highway": "SH 29 1.2 mi · interstate 38.0 mi — centreline distance, not an interchange",
    "city": "ETJ of Kingsland (0.4 mi from its limits) — city platting, no zoning (LGC 212)",
    "soil": "Brackett-Rock outcrop complex · septic absorption field: Very limited · "
            "hydrologic group D — SSURGO dominant component, not a site evaluation",
    "project": "SH 71 · Widen Non-Freeway · Construction begins within 4 years · "
               "let 2028-05 · $22.1M — 3.4 mi away",
    "growth": "county +12.3% 2020–24 (26,410 people) · 85 jobs/sq mi in the tract · "
              "growth 61/100 — Census PEP and LODES, not a demand forecast",
    "rail": "no active rail line within 25 mi",
    "airport": "Llano Municipal Airport (AQO) 9.8 mi — no runway length on this layer",
    "environment": "open groundwater contamination case (KINGSLAND CLEANERS) 640 m · 1 listed "
                   "site(s) within 1 km · wastewater outfall (KINGSLAND MUD) 2.1 mi — a plant, "
                   "not a sewer tap — TCEQ registries, not a Phase I",
    "schools": "Llano ISD rated B (84/100) · campuses: 2 A, 3 B — TEA 2024-25 accountability; "
               "district line, not an attendance zone",
}
_MUST_SHOW = ["88% under", "top 9%", "subdivide by right", "gates clear",
              "unchecked", "Cow Creek", "Hill Country", "land basis alone",
              "7 leads in this subdivision", "31 yrs", "AG-VALUED?",
              "$1,234/ac", "$15,425", "6 @ $2,570/lot", "SMOKE-1",
              "steep (earthwork)", "42% in FEMA floodplain",
              "2.9 km to nearest mapped road",
              "not confirmed for 36d",
              "KINGSLAND WSC CCN", "SH 29 1.2 mi", "ETJ of Kingsland",
              "Very limited", "SH 71", "+12.3%", "no active rail line",
              "Llano Municipal Airport", "KINGSLAND CLEANERS", "not a Phase I",
              "Llano ISD rated B"]

# Product #2's popup, which shares the renderer and almost none of the fields.
# The energy sub-scores are prefixed e_ at export precisely so they cannot be
# painted with the land engine's meanings — `water` is a constraint in one and
# an asset in the other — and that separation is only real if something checks
# that the right bars appear.
_ENERGY_LEAD = {
    "rank": 1, "angle": "NEAR-DEAD", "score": 58.4, "band_lo": 46.2, "band_hi": 70.6,
    "apn": "SMOKE-E1", "acres": 150.64, "play": "Spraberry, Wolfcamp - Midland",
    "pay": "800–925 ft across 2 bench(es)",
    "why": "a plugged or dry well within 400 m of the centroid — someone drilled "
           "here and stopped. NOT a lapsed-lease finding",
    "wells": "plugged oil well 120 m away — surface facts, not a minerals answer",
    "aquifer": "Pecos Valley — extent only, no yield or water-right claim",
    "district": "Reeves County Groundwater Conservation District — permit required to pump",
    "land_val": 89920, "legal": "SEC: 10, BLK: 37-T5S",
    "confidence": "72% — scored on 4 of 5: resource, proven, availability, liability",
    "flags": "private mineral severance UNKNOWN — no free layer carries it",
    "takeaway": "natural gas line 333 m away, 36\" nearest — proximity, not "
                "contracted capacity",
    "disposal": "disposal well 210 m — distance only, no capacity or headroom "
                "is published",
    "cleanup": "OPEN operator cleanup site 150 m away — a live remediation "
               "obligation",
    "cotenancy": "12 accounts share this tract under 9 owners — acreage shown is "
                 "the WHOLE tract, not this account's share. Undivided interests, "
                 "not proof of severance",
    "e_resource": 69.6, "e_proven": 41.0, "e_availability": 50.0,
    "e_scale": 64.5, "e_takeaway": 75.0, "e_liability": 50.0,
}
_ENERGY_MUST_SHOW = ["NEAR-DEAD", "800–925 ft", "Spraberry", "SMOKE-E1",
                     "NOT a lapsed-lease finding", "Pecos Valley",
                     "permit required to pump", "plugged oil well 120 m",
                     "severance UNKNOWN", "scored on 4 of 5",
                     "natural gas line 333 m", "no capacity or headroom",
                     "OPEN operator cleanup site 150 m", "12 accounts share this tract",
                     "not proof of severance",
                     # the energy bars, by their four-letter labels
                     "reso", "prov", "avai", "scal", "take", "liab"]


# Product #3's popup. Three engines share this renderer and no sub-score keys:
# `water` means opposite things in two of them, so energy exports e_ and solar
# exports s_, and only one bar set may appear at a time.
_SOLAR_LEAD = {
    "rank": 1, "angle": "UTILITY", "score": 81.7, "band_lo": 58.0, "band_hi": 100.0,
    "apn": "SMOKE-S1", "acres": 737.02, "mw": "~98 MW at 7.5 acres/MW",
    "why": "large enough for a utility-scale array on this parcel alone",
    "grid": "138 kV line 1,041 m away — proximity, not a queue position",
    "substation": "1.4 km to FORT LANCASTER",
    "cotenancy": "4 accounts share this tract — every undivided interest is "
                 "another signature. (The mineral product reads this the other "
                 "way round.)",
    "legal": "ABST 589 BLK 1 SEC 44 I&GN RY CO",
    "confidence": "47% — scored on 2 of 4: interconnect, assembly",
    "flags": "ERCOT queue, hosting capacity and spare bay are NOT measured",
    "s_interconnect": 85.0, "s_assembly": 75.0,
}
_SOLAR_MUST_SHOW = ["UTILITY", "~98 MW", "138 kV line 1,041 m", "FORT LANCASTER",
                    "ERCOT queue", "other way round", "SMOKE-S1",
                    "inte", "asse"]

# Product #4's popup: the site card. Its sub-scores are i_-prefixed; `cost`
# and `buildable` exist in the solar set too and must not paint as solar.
_INDUSTRIAL_LEAD = {
    "habitat": "designated critical habitat: Texas hornshell (proposed) — ESA Section 7 consultation with a federal nexus (a 404 permit, federal money), Section 9 take rules without one; time and survey cost, not a bar — USFWS",
    "groundwater": "Upper Trinity GCD permits wells · Trinity aquifer — TWDB and TCEQ boundaries; yield is a driller's question",
    "protected": "under Hill Country Conservancy easement (conservation easement) — private ground whose development right was sold; the buyer inherits the restriction — PAD-US",
    "floodzones": "regulatory floodway on 8% — no fill, no structure there (44 CFR 60.3(d)) · 0.2% annual chance zone on 31% — insurance and freeboard, not a building ban — FEMA NFHL, inside FEMA's mapped area",
    "tax": "1.11% — Wise County 0.2175 + Decatur ISD 0.8968 (2025, per $100) · ≈ $7,450/yr on the assessed land value — MUD, ESD, hospital, college and water districts not counted",
    "traffic": "US 287 18,400 vehicles/day (2025) · station 1,200 m away · +21% over 5 yr — TxDOT annual count at the nearest station, not this frontage",
    "air": "Dallas-Fort Worth — 8-hour ozone (2015 NAAQS), Serious nonattainment — a new major source needs emission offsets and LAER; a permitting cost set by the project's own emissions, not a prohibition",
    "incentives": "Opportunity Zone (rural) — 2018 designation of the census tract; capital-gains deferral for a qualified opportunity fund investing here, not a grant",
    "geology": "Grayson Marl (Cretaceous) · Marl and limestone — Geologic Atlas of Texas 1:250,000, not a boring log",
    "rank": 1, "angle": "SITE", "score": 74.8, "band_lo": 55.2, "band_hi": 94.4,
    "apn": "SMOKE-I1", "acres": 49.6,
    "why": "25–100 acres — a single-user plant, a mid-box distribution building",
    "flood": "unmeasured — FEMA pass not run on this parcel",
    "acq_est": "$668,796 — CAD assessed land value — not asking, not market",
    "entitled_est": "$4.5M — ASSUMED: 50 ac × $75,000/ac (SITE) × 1.2 (state highway "
                    "within 2 km, water and sewer CCN). An expert prior, not a comp",
    "power": "345-kV transmission 0.2 mi · substation 4.3 mi — proximity, not hosting capacity",
    "utilities": "water: CITY OF CHICO CCN · sewer: CITY OF CHICO CCN — a CCN is an "
                 "obligation to serve, not a main at the fence",
    "road": "SH 101 (state highway) 187 m — centroid to centreline, not frontage; legal access unverified",
    "services": "hospital Wise Health System 9 mi · fire/EMS station 1.4 mi · school Chico Elementary 0.8 mi · "
                "Chico Cemetery 310 m — the public has a right of access to a cemetery across private land "
                "(Health & Safety Code 711.041) — USGS structures points, straight-line miles, not drive time",
    "landcover": "pasture/hay 71%, developed 18%, deciduous forest 8% — NLCD 2021, 30 m pixels over a "
                 "parcel-sized window at the centroid, not a survey",
    "wetlands": "no mapped vegetated wetland within 1 km; ponds and streams are on their own row — USFWS NWI, "
                "an inventory drawn from imagery, not a jurisdictional determination; fill in a water of the US "
                "needs a Section 404 permit",
    "streams": "unnamed ephemeral stream 610 m · no perennial stream within 5 km — NHD centreline, not a survey; "
               "a creek is a floodplain and a drainage setback as much as an amenity",
    "highway": "SH 101 187 m · no interstate within 25 mi — centreline distance, not an interchange",
    "rail": "BNSF main line (WICHITA FALLS) 0.6 mi — a spur is a switch agreement, not a distance",
    "zoning": "Chico zoning I-1 — Light Industrial (industrial) — the ordinance governs; the class is a reading aid",
    "confidence": "56% — scored on 4 of 6: freight, power, utilities, cost",
    "buyers": "data-center developer: not a fit — 100+ acres · residential developer fit 64/100 on 90% of the criteria · "
              "unmeasured: nearby subdivision activity · industrial developer fit 88/100 on 100% of the criteria",
    "price": "acquisition $1.13M (appraisal roll) — evidence: roll only; the appraisal roll only — Texas is a non-disclosure "
             "state, no sale price is public; a licensed comps feed is what turns this into a bid figure",
    "flags": "NOT measured: rail, hosting capacity, utility capacity at the fence, zoning",
    "i_freight": 60.0, "i_power": 75.4, "i_utilities": 95.0, "i_cost": 70.0,
}
_INDUSTRIAL_MUST_SHOW = ["SITE", "SMOKE-I1", "ASSUMED", "$668,796", "not asking",
                         "345-kV transmission", "CITY OF CHICO CCN", "SH 101 187 m",
                         "BNSF main line", "Chico zoning I-1", "NOT measured: rail", "scored on 4 of 6",
                         "frei", "powe", "util", "cost"]


def _popup_checks(chrome: str) -> None:
    """Render real popups over CDP. Skips (loudly) without a node runtime."""
    node = shutil.which("node") or shutil.which("nodejs")
    if not node:
        print("  --    no node runtime; popup rendering not checked")
        return
    port = PORT + 1
    srv = _serve()
    proc = None
    js_path = None
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
            # flush before node reads it: an unflushed handle means node runs an
            # EMPTY file, exits 0, prints nothing, and every check reads None
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as jsf:
                jsf.write(_CDP_JS)
                jsf.flush()
                js_path = jsf.name
            proc = subprocess.Popen(
                [chrome, "--headless", "--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage",
                 "--enable-unsafe-swiftshader", f"--user-data-dir={prof}",
                 *OFFLINE,
                 f"--remote-debugging-port={port}",
                 f"http://127.0.0.1:{PORT}/index.html"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            ws = _wait_for_target(port)
            if not ws:
                check(False, "the debug target came up so popups can be rendered")
                return

            def ev(expr: str):
                r = subprocess.run([node, js_path, ws, expr],
                                   capture_output=True, text=True, timeout=60)
                if r.returncode != 0:
                    return None, (r.stderr or "").strip().splitlines()[:1]
                return json.loads(r.stdout or "null"), None

            # The debug target exists before the page's script has run. Poll for
            # the function itself rather than sleeping and hoping.
            import time as _t
            ready, last = False, ("never ran", None)
            for _ in range(40):
                got, _e = ev("typeof openPopup === 'function' && "
                             "Array.isArray(DATASETS) && DATASETS.length > 0")
                last = (got, _e)
                if got is True:
                    ready = True
                    break
                _t.sleep(0.5)
            check(ready, "the app finished booting inside the browser"
                         + ("" if ready else f" (last saw {last[0]!r} {last[1]})"))
            if not ready:
                return

            body, err = ev("(() => { openPopup([-98.5,30.2], " + json.dumps(_LEAD) +
                           "); const e = document.querySelector('.maplibregl-popup-content');"
                           " return e ? e.innerText.replace(/\\s+/g,' ') : 'NO POPUP'; })()")
            check(body is not None and body != "NO POPUP",
                  f"the lead popup renders{'' if body else f' — {err}'}")
            for token in _MUST_SHOW:
                check(bool(body) and token in body, f"popup shows {token!r}")

            # a lead has no owner BY DESIGN; the heading must name the parcel,
            # not report a failed lookup
            head, _ = ev("(() => { openPopup([-98.5,30.2], " + json.dumps(_LEAD) +
                         "); return document.querySelector('.pop h3').innerText; })()")
            check(bool(head) and "OAK HILLS" in head and "UNKNOWN" not in head,
                  f"a lead's heading names the parcel, not 'owner unknown' ({head})")

            ebody, eerr = ev("(() => { openPopup([-102.1,32.0], " + json.dumps(_ENERGY_LEAD) +
                             "); const e = document.querySelector('.maplibregl-popup-content');"
                             " return e ? e.innerText.replace(/\\s+/g,' ') : 'NO POPUP'; })()")
            check(ebody is not None and ebody != "NO POPUP",
                  f"the energy popup renders{'' if ebody else f' — {eerr}'}")
            for token in _ENERGY_MUST_SHOW:
                check(bool(ebody) and token in ebody, f"energy popup shows {token!r}")
            # The two engines' sub-scores must not appear together: `water`
            # means opposite things in each, and a bar labelled "wate" next to
            # "reso" would be the land engine's number under the energy one's
            # heading. The energy set replaces, never joins.
            check(bool(ebody) and "phys" not in ebody and "enti" not in ebody,
                  "the energy popup shows NO land-engine sub-score bars")

            sbody, serr = ev("(() => { openPopup([-101.5,30.7], " + json.dumps(_SOLAR_LEAD) +
                             "); const e = document.querySelector('.maplibregl-popup-content');"
                             " return e ? e.innerText.replace(/\\s+/g,' ') : 'NO POPUP'; })()")
            check(sbody is not None and sbody != "NO POPUP",
                  f"the solar popup renders{'' if sbody else f' — {serr}'}")
            for token in _SOLAR_MUST_SHOW:
                check(bool(sbody) and token in sbody, f"solar popup shows {token!r}")
            check(bool(sbody) and "reso" not in sbody and "liab" not in sbody
                  and "phys" not in sbody,
                  "the solar popup shows NEITHER the energy nor the land engine's bars")

            ibody, ierr = ev("(() => { openPopup([-97.4,33.27], " + json.dumps(_INDUSTRIAL_LEAD) +
                             "); const e = document.querySelector('.maplibregl-popup-content');"
                             " return e ? e.innerText.replace(/\\s+/g,' ') : 'NO POPUP'; })()")
            check(ibody is not None and ibody != "NO POPUP",
                  f"the industrial popup renders{'' if ibody else f' — {ierr}'}")
            for token in _INDUSTRIAL_MUST_SHOW:
                check(bool(ibody) and token in ibody, f"industrial popup shows {token!r}")
            # "enti" is out: the card's own "entitled value" row contains it.
            check(bool(ibody) and "reso" not in ibody and "avai" not in ibody
                  and "phys" not in ibody and "liab" not in ibody,
                  "the industrial popup shows only its own bars")

            # A compact export (etl/leadfile.py) opened the way a user opens
            # one: chosen, fetched, gunzipped and expanded by the page — then
            # compared with what the Python reader makes of the same file.
            lpath = os.path.join(APP, "leads.json")
            v2 = []
            if os.path.exists(lpath):
                # a county with no leads exports an empty file: it proves the read
                # but has no first feature to compare, so the smallest non-empty one
                with open(lpath, encoding="utf-8") as fh:
                    v2 = [e for e in json.load(fh) if (e.get("file") or "").endswith(leadfile.V2)
                          and os.path.exists(os.path.join(APP, e["file"])) and (e.get("count") or 0) > 0]
            if not v2:
                print("  --    no compact lead export on disk; the browser's read of one not checked")
            else:
                e = min(v2, key=lambda e: e.get("count") or 0)
                want = leadfile.load(os.path.join(APP, e["file"]))["features"]
                got, gerr = ev("(async () => { await show(" + json.dumps(e["key"]) + "); return {n: features.length,"
                               " first: features[0] ? features[0].properties : null}; })()")
                check(bool(got) and got["n"] == len(want),
                      f"the compact export {e['file']} opens in the browser with all {len(want)} features"
                      + ("" if got else f" — {gerr}"))
                check(bool(got) and bool(want) and got["first"] == want[0]["properties"],
                      "...and its first feature's properties equal the Python reader's, key for key")
    finally:
        if proc:
            proc.terminate()
        # delete=False was needed so node could open it by name; nothing else
        # cleans it up, and one stray file per run adds up
        if js_path:
            try:
                os.unlink(js_path)
            except OSError:
                pass
        _stop(srv)


def _wait_for_target(port: int, tries: int = 40) -> str | None:
    import time, urllib.request
    for _ in range(tries):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2) as r:
                for t in json.load(r):
                    if t.get("type") == "page" and "index.html" in (t.get("url") or ""):
                        return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.5)
    return None


def _dom(chrome: str) -> str | None:
    """The rendered DOM, over CDP rather than --dump-dom.

    --dump-dom finishes when the virtual-time budget expires, and that budget
    does not advance while a network fetch is outstanding. The page's basemap is
    CartoDB tiles, this sandbox cannot reach them, and MapLibre retries a failed
    tile — so there was ALWAYS a fetch outstanding and a 12-second budget took
    268 seconds to finish, blowing the 120-second timeout.

    Blackholing DNS did not help: the retries are what matters, not the failure
    mode. So stop waiting for the network to go quiet and ask the page directly,
    polling for the app's own boot signal the way the popup checks already do.
    Faster, hermetic, and it tests the thing we actually care about — that our
    DOM rendered — rather than whether a CDN is reachable.
    """
    node = shutil.which("node") or shutil.which("nodejs")
    if not node:
        print("  --    no node runtime; falling back to --dump-dom")
        srv = _serve()
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
                r = subprocess.run(
                    [chrome, "--headless", "--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage",
                     "--enable-unsafe-swiftshader", f"--user-data-dir={prof}", *OFFLINE,
                     f"--virtual-time-budget={BUDGET_MS}", "--dump-dom",
                     f"http://127.0.0.1:{PORT}/index.html"],
                    capture_output=True, text=True, timeout=300)
            return r.stdout
        except subprocess.TimeoutExpired:
            return None
        finally:
            _stop(srv)

    port = PORT + 2
    srv, proc, js_path = _serve(), None, None
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as jsf:
                jsf.write(_CDP_JS)
                jsf.flush()
                js_path = jsf.name
            errf = open(os.path.join(prof, "chrome.stderr"), "w+")
            proc = subprocess.Popen(
                [chrome, "--headless", "--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage",
                 "--enable-unsafe-swiftshader", f"--user-data-dir={prof}", *OFFLINE,
                 f"--remote-debugging-port={port}",
                 f"http://127.0.0.1:{PORT}/index.html"],
                stdout=subprocess.DEVNULL, stderr=errf)
            ws = _wait_for_target(port, tries=120)      # a minute: a cold Chromium on a loaded CI runner took longer than twenty seconds once
            if not ws:
                # say why, so the next flake is a diagnosis rather than a retry: Chromium's own last lines
                errf.flush(); errf.seek(0)
                tail = [ln.rstrip() for ln in errf.read().splitlines() if ln.strip()][-4:]
                print(f"  --    no debug target on :{port} after a minute (chromium {'exited ' + str(proc.poll()) if proc.poll() is not None else 'still running'})"
                      + "".join(f"\n         {ln[:160]}" for ln in tail))
                return None

            def ev(expr):
                r = subprocess.run([node, js_path, ws, expr],
                                   capture_output=True, text=True, timeout=60)
                return json.loads(r.stdout or "null") if r.returncode == 0 else None

            # The dropdown fills when datasets.json lands; the ranked list fills
            # when the first dataset's geojson lands, a second fetch later. A
            # DOM read between the two showed a dropdown and an empty list once
            # in ten CI runs, so wait for a list row too — and if the list
            # never fills, hand back the DOM anyway so the row check can say so.
            dom = None
            for _ in range(160):          # 80 s: a cold Chromium on a shared CI runner takes longer than 20
                if ev("Array.isArray(DATASETS) && DATASETS.length > 0 && "
                      "document.querySelectorAll('option').length > 0") is True:
                    dom = ev("document.documentElement.outerHTML")
                    if ev("document.querySelectorAll('.item').length > 0") is True:
                        return ev("document.documentElement.outerHTML")
                time.sleep(0.5)
            return dom
    finally:
        if proc:
            proc.terminate()
        if js_path:
            try:
                os.unlink(js_path)
            except OSError:
                pass
        _stop(srv)


def main() -> None:
    chrome = _chromium()
    if not chrome:
        print("skip: no Chromium available to render the app")
        return
    dom = None
    for attempt in range(3):              # a headless Chromium that failed to attach once usually attaches next time
        dom = _dom(chrome)
        if dom is not None:
            break
        print(f"  --    render attempt {attempt + 1} of 3 produced no DOM; retrying")
        time.sleep(3)                     # let the runner's orphaned Chromium processes go before the next launch
    if dom is None:
        print("app smoke")
        check(False, "the page could be rendered at all")
        print(f"\n{len(_fails)} FAILED")
        sys.exit(1)

    print("app smoke")
    check(len(dom) > 5000, f"the page rendered ({len(dom):,} bytes of DOM)")
    # NOTE: option tags share lines, so count MATCHES, never lines. Counting
    # lines here reported 8 datasets where 29 had rendered.
    opts = re.findall(r'<option value="([^"]+)"[^>]*>([^<]*)', dom)
    keys = {k for k, _ in opts}

    for man, kind in (("datasets.json", "scored"), ("leads.json", "leads")):
        path = os.path.join(APP, man)
        if not os.path.exists(path):
            print(f"  --    {man} absent, nothing to merge")
            continue
        with open(path, encoding="utf-8") as fh:
            entries = json.load(fh)
        missing = [e["key"] for e in entries if e["key"] not in keys]
        check(not missing,
              f"every {kind} dataset reached the dropdown "
              f"({len(entries)} in {man}; missing: {missing[:3]})")

    rows = len(re.findall(r'class="item"', dom))
    check(rows > 0, f"the ranked list rendered {rows} rows")

    # a label that overstates its own layer is how a demo dies on stage
    over = []
    for key, label in opts:
        m = re.search(r"\((\d[\d,]*)\)\s*$", label)
        if not m:
            continue
        claimed = int(m.group(1).replace(",", ""))
        # either lead format (etl/leadfile.py), or a scored layer
        p = leadfile.path_for(APP, key) or leadfile.path_for(APP, f"scored_{key}")
        if p:
            actual = len(leadfile.load(p).get("features", []))
            if claimed > actual:
                over.append(f"{key}: says {claimed}, has {actual}")
    check(not over, f"no dataset advertises more than it holds ({over[:2]})")

    # A manifest entry that names its file must name one that is there — a
    # compact export swapped in without its entry, or the reverse, is a 404
    # on stage.
    lpath = os.path.join(APP, "leads.json")
    if os.path.exists(lpath):
        with open(lpath, encoding="utf-8") as fh:
            named = [e for e in json.load(fh) if e.get("file")]
        gone = [e["file"] for e in named if not os.path.exists(os.path.join(APP, e["file"]))]
        check(not gone, f"every lead entry's named file exists ({len(named)} named; missing {gone[:3]})")

    _popup_checks(chrome)

    print()
    if _fails:
        print(f"{len(_fails)} FAILED")
        sys.exit(1)
    print("app smoke passed")


if __name__ == "__main__":
    main()
