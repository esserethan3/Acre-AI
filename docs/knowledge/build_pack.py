#!/usr/bin/env python3
"""
build_pack — the Acre AI knowledge pack: Markdown files for a Claude Project, built from this repository.

    python3 docs/knowledge/build_pack.py --out DIR [--zip]

A Project's knowledge is a flat list of files, so the pack is two flat folders and an index:

    00-index.md   every file in the pack, its size and what it covers
    core/         the guides written by hand (docs/knowledge/guides/), the county status matrix, the records
                  campaign's quotes, the data inventory, the field dictionary and the clerk email rules: about
                  100,000 tokens, sized for a Project to read whole
    extended/     every module's own description (code-*.md), the data-source records (data-sources-meta.md)
                  and copies of the repository's method, coverage and run documents (ref-*.md): for search

What never goes in: the licensed county files under cad_local/ are not read at all (owner names, mailing
addresses, situs and legal descriptions live there); the campaign tracker is read for county, status, the quoted
price and what the clerk offers, never its notes column, and emails, phone numbers and staff names are scrubbed
from the rest; the parcel memos (platform/docs/meeting/, docs/video/*/memos) are not copied. The scan at the end
fails the build on a key, the vendor's drive link, a local user path, the private site pilot, the requester's own
mail address (known by its sha256 alone, as the ETL suite knows it), or any name the film covers withhold (read
from cad_local/devdemo_covers.json when it is present and never printed).
"""
from __future__ import annotations

import argparse, csv, glob, hashlib, json, os, re, shutil, subprocess, sys, zipfile
from collections import Counter
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
GUIDES = os.path.join(HERE, "guides")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "portal"))

# (repository path, name in the pack, folder). Copied whole, with a provenance line on top.
REFERENCE = [
    ("platform/docs/data-rights.md", "ref-data-rights.md", "extended"),
    ("platform/docs/site-fields.md", "ref-site-fields.md", "core"),
    ("README.md", "ref-readme.md", "extended"),
    ("ENGINE.md", "ref-engine.md", "extended"),
    ("ROADMAP.md", "ref-roadmap.md", "extended"),
    ("platform/README.md", "ref-platform-readme.md", "extended"),
    ("platform/RUN.md", "ref-run-commands.md", "extended"),
    ("docs/AUTONOMY.md", "ref-autonomy.md", "extended"),
    ("docs/MERGE-PLAN.md", "ref-merge-plan.md", "extended"),
    ("docs/county-call-sheet.md", "ref-county-call-sheet.md", "extended"),
    ("docs/data-licensing.md", "ref-data-licensing.md", "extended"),
    ("docs/gap-closure-protocol.md", "ref-gap-closure-protocol.md", "extended"),
    ("docs/inherited-research.md", "ref-inherited-research.md", "extended"),
    ("docs/land-records-desk-2026-10-08.md", "ref-land-records-desk-2026-10-08.md", "extended"),
    ("docs/operator-actions.md", "ref-operator-actions.md", "extended"),
    ("docs/regrid-call-playbook.md", "ref-regrid-call-playbook.md", "extended"),
    ("docs/spec-freshness.md", "ref-spec-freshness.md", "extended"),
    ("docs/statewide-develop-lots-screen-2026-10-08.md", "ref-statewide-develop-lots-screen-2026-10-08.md", "extended"),
    ("platform/docs/architecture/data-integration-standards.md", "ref-data-integration-standards.md", "extended"),
    ("platform/docs/architecture/source-catalog.md", "ref-source-catalog.md", "extended"),
    ("records_requests/deeds/EMAIL_RULES.md", "ref-clerk-email-rules.md", "core"),
    ("sources/README.md", "ref-sources-readme.md", "extended"),
    ("data/records/README.md", "ref-records-readme.md", "extended"),
    ("data/statewide/README.md", "ref-statewide-screen-data-readme.md", "extended"),
    ("platform/video/README.md", "ref-video-readme.md", "extended"),
    ("platform/video/ctx/README.md", "ref-video-ctx-readme.md", "extended"),
    ("platform/video/hcranch/README.md", "ref-video-hcranch-readme.md", "extended"),
    ("platform/video/devdemo/README.md", "ref-video-devdemo-readme.md", "extended"),
    ("platform/video/devdemo/COVERAGE.md", "ref-video-devdemo-coverage.md", "extended"),
    ("platform/video/devdemo/notes/DELIVERY_NOTE.md", "ref-video-devdemo-delivery-note.md", "extended"),
    ("platform/video/devdemo/notes/SOURCES_AND_COVERAGE.md", "ref-video-devdemo-sources-and-coverage.md", "extended"),
]
# Every platform/docs/*.md not named above goes to extended/ as ref-<name>.md.
SKIP_PLATFORM_DOCS = {"data-rights.md", "site-fields.md"}

FAIL = [
    (re.compile(r"1drv\.ms/\w|onedrive\.live\.com/\S|sharepoint\.com/:\w:/", re.I), "a drive share link"),
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}"), "an API key"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY"), "a private key"),
    (re.compile(r"C:[/\\]Users[/\\](?!<user>)", re.I), "a local user path"),
    (re.compile(r"\bmiddens?\b|burned[- ]rock", re.I), "the private site pilot"),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# The requester's own mail address, lower-cased, by its sha256: the pack fails on it wherever it is found, as the
# ETL suite fails on it in the repository (its block "the requester's own mail address"). Never the address.
REQUESTER_SHA256 = "6bf49ca1180802a4583b975ded794bbf1191de14ee504ff285ba79f2874746d3"
PHONE = re.compile(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b")
# A staff name: after the words that introduce one ("from Amy", "attn Haylee", "cc Stacey Kemp", "Ms. Puente"), before
# the words that follow one ("Kerrie says"), or two capitalised words that are not both places, months or records-office
# words ("Anna Goodman"). Over-removal is the safe side: a phrase lost is a phrase, a name kept is a person.
NAME = r"[A-Z][A-Za-z'’\-]*[a-z](?![A-Za-z])"
INTRO = re.compile(r"\b(Ms\.|Mr\.|Mrs\.|Dr\.|[Ff]rom|[Pp]er|[Cc]ontact|[Cc]c|CC|[Aa]ttn:?|ATTN:?|[Tt]o|[Aa]sk(?: for)?|"
                   r"[Cc]all|[Cc]alled|[Ee]mailed|[Rr]ep|spoke (?:with|to)|talked to)\s+(" + NAME + r")((?:\s+" + NAME + r")?)")
SAYS = re.compile(r"\b(" + NAME + r")(\s+(?:says|said|wrote|replied|confirmed|emailed|called|is out|will))\b")
PAIR = re.compile(r"\b(" + NAME + r")\s+(" + NAME + r")")
LOCAL_PART = re.compile(r"[A-Za-z0-9._%+-]+@(?![A-Za-z0-9-]+\.[A-Za-z])")
OFFICE_WORDS = set("""Abstract Access Address Adobe Agreement All Annual Appraisal Assumed Attorney Ave Avenue Avenu Backfile
Birth Blvd Bond Book Books Box Bulk Bureau Card Cashier Check Checks Clerk Clerks Commissioners Condos Copy Copies Cost
Counts County Court Credit Csv Custom Daily Data Database Date Death Deed Deeds Deposit Digital Digitally Digitized
Discharge Disclaimer District Division Drive Dropbox Edoc Electronic Escrow Estimate Exavault Excel Exevault Express
Fedex FedEx Fidlar File Files Film Form Ftp Fund Gas General Google Grantee Grantor Granicus Harvey Highway Hurricane
Hwy Image Images Index Indexes Ins Insights Instrument Invoice Judge Judgement Judgment Kofile Land Laserfiche Lease
Leases Legal Letter Library Lien Liens Maps Marriage Microfilm Military Mineral Minerals Minutes Monarch Monday Mondays
Money Monthly Name Names Neumo No Notepad Notice Office Official Oil Online Open Order Page Payment Pdf Plat Plats
Portal Price Probate Property Public Quote Real Record Recording Records Release Releases Request Requests Research
Road Rm Room Sales Self Service Services Sftp Share Sheet Signed Sovereignty Ste St State Street Suite Survey
Technologies Tech Texas Text Thumb Tiff Titlesearcher Transfer Tuesdays Tyler Type Unit Update Updates Ups Usb Vanguard
Vital Vol Vols Volume Website Weekly Web Wire Word Yr""".split())
MONTHS = set("January February March April May June July August September October November December Jan Feb Mar Apr Jun Jul "
             "Aug Sep Sept Oct Nov Dec Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split())
_PLACE_WORDS: set[str] = set()


def place_words() -> set[str]:
    """Every word of a Texas county's or city's name, from the spec and the cities overlay."""
    if not _PLACE_WORDS:
        import yaml
        for c in yaml.safe_load(open(os.path.join(ROOT, "county_rules.yaml"), encoding="utf-8"))["counties"]:
            _PLACE_WORDS.update(c["name"].split())
        try:
            for f in json.load(open(os.path.join(ROOT, "data/overlays/cities.geojson"), encoding="utf-8"))["features"]:
                _PLACE_WORDS.update(str(f["properties"].get("NAME") or "").split())
        except (OSError, ValueError, KeyError):
            pass
    return _PLACE_WORDS


def _known(word: str) -> bool:
    return word in OFFICE_WORDS or word in MONTHS or word in place_words()


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:                                                   # noqa: BLE001 — no git: say unknown
        return ""


def md_cell(s) -> str:
    return re.sub(r"\s+", " ", str("" if s is None else s)).replace("|", "\\|").strip()


def scrub(s: str) -> str:
    s = EMAIL.sub("[email removed]", s or "")
    s = LOCAL_PART.sub("[email removed]", s)
    s = PHONE.sub("[phone removed]", s)

    def intro(m: re.Match) -> str:
        words = [m.group(2)] + m.group(3).split()
        return m.group(0) if all(_known(w) for w in words) else m.group(1) + " [name removed]"
    s = INTRO.sub(intro, s)
    s = SAYS.sub(lambda m: m.group(0) if _known(m.group(1)) else "[name removed]" + m.group(2), s)
    return PAIR.sub(lambda m: m.group(0) if _known(m.group(1)) and _known(m.group(2)) else "[name removed]", s)


def kb(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n >= 1024 else f"{n} B"


def tree_size(path: str) -> tuple[int, int]:
    n = s = 0
    for dp, _dn, fn in os.walk(path):
        for f in fn:
            try:
                s += os.path.getsize(os.path.join(dp, f)); n += 1
            except OSError:
                pass
    return n, s


# --------------------------------------------------------------------------------------------- generated: core

def county_matrix(stamp: str) -> str:
    import yaml
    import landspec
    import recordstatus
    spec = yaml.safe_load(open(os.path.join(ROOT, "county_rules.yaml"), encoding="utf-8"))
    roll = (yaml.safe_load(open(os.path.join(ROOT, "data/taxroll/sources.yaml"), encoding="utf-8")) or {}).get("counties", {})
    roll_req = {os.path.basename(f).split("_appraisal_roll_export_request")[0]
                for f in glob.glob(os.path.join(ROOT, "records_requests/taxroll/*_appraisal_roll_export_request.txt"))}
    dq = (yaml.safe_load(open(os.path.join(ROOT, "data/tax_delinquency/sources.yaml"), encoding="utf-8")) or {}).get("counties", {})
    deeds = {r["county"]: r for r in json.load(open(os.path.join(ROOT, "data/deeds/coverage.json")))["rows"]}
    water = json.load(open(os.path.join(ROOT, "data/water/county_coverage.json")))["counties"]
    tracker = {r["county"].strip(): r for r in csv.DictReader(open(os.path.join(ROOT, "records_requests/deeds/clerk_replies_tracker.csv"), encoding="utf-8"))}

    def lot(c: dict, ws: str) -> str:
        rows = [r for r in c.get("lot_size_rules") or []
                if r.get("water_source") == ws and r.get("sewer_source") == "ossf_septic"]
        by_place = sorted({r["min_lot_acres"]["value"] for r in rows}
                          if any(landspec.rule_place(r) for r in rows) else set())
        if len(by_place) > 1:
            return f"{by_place[0]:g} to {by_place[-1]:g} ac by place"
        p = landspec.Parcel(county=c["name"], gross_acres=40.0, water_strategy=ws, sewer_strategy="ossf_septic")
        yb = landspec.yield_bound(spec, c, p)
        v, src = (yb["county_floor_ac"], "") if yb.get("county_floor_ac") is not None else (yb["state_floor_ac"], " (state)")
        net = " net" if str(yb.get("floor_measured_on", "gross")) != "gross" else ""
        return f"{v:g} ac{net}{src}"

    rows, n_floor = [], 0
    for c in sorted(spec["counties"], key=lambda x: x["name"]):
        name, comp = c["name"], c.get("completeness") or {}
        floor_batch = any("ENCODED IN THE 2026-09-09" in str(x) for x in comp.get("material_unverified") or [])
        n_floor += floor_batch
        rules = "state floor, county order unread" if floor_batch else f"county instrument, {comp.get('pct_verified', '?')}% verified"
        if comp.get("blocking_unverified"):
            rules += f"; {len(comp['blocking_unverified'])} blocking open"
        key = name.lower().replace(" ", "_")
        if name in roll:
            tax = "export published"
        elif key in roll_req:
            tax = "no export found; PIA letter drafted"
        else:
            tax = "no export found"
        dl = (dq.get(name) or {}).get("research_status", "")
        dr = deeds.get(name)
        refs = f"{dr['refs']:,} refs, {dr['years']['first']}–{dr['years']['last']}" if dr else ""
        t = tracker.get(name)
        if t:
            st, s = recordstatus.stage_of(t["status"]), md_cell(t["status"])
            clerk = s if s.lower().startswith(st.split(",")[0].split(" ")[0]) else f"{st}: {s}"
        else:
            clerk = "no request on file"
        price = f"${float(t['backfile_usd']):,.0f}" if t and re.fullmatch(r"\d+(\.\d+)?", (t.get("backfile_usd") or "").strip()) else ""
        w = water.get(name) or {}
        wat = f"{w.get('gwdb_wells', 0):,} / {w.get('sdr_tech_wells', 0):,} / {w.get('pws_sources', 0):,} / {w.get('springs', 0):,}"
        rows.append(f"| {name} | {c['fips']} | {rules} | {lot(c, 'individual_well')} | {lot(c, 'public_water_ccn')} | {tax} | "
                    f"{md_cell(dl)} | {refs} | {clerk} | {price} | {wat} |")
    head = f"""# County status matrix — all 254 Texas counties, one row each

Generated {stamp} by `docs/knowledge/build_pack.py` from the repository's own registries. Each column says where it
comes from; a blank means the registry holds nothing for that county, not that the answer is "none".

- **Lot rules** — `county_rules.yaml` (the engine's ruleset). "County instrument" = read from the county's or a
  district's own order, with the share of its cited facts verified; "state floor" = one of the {n_floor} counties encoded
  at 30 TAC 285.4 on 2026-09-09 whose own order is still unread (every yield there is an upper bound).
- **Min lot, well / public water** — what the engine's `landspec.yield_bound` binds for a 40-acre tract on septic: on a
  private well, and on a public water supply (CCN). "(state)" = no county figure, the state floor governs; "net" = the
  county measures lots net of creeks and right of way; "by place" = the figure hangs on where in the county the tract
  lies (the Edwards zones, a groundwater management area, a reservoir's band). A groundwater district's own minimum
  tract for a new lot's well is counted where it is larger; a district that asks still more in a part of the county
  that no layer here draws is named in the county's record.
- **Tax roll** — `data/taxroll/sources.yaml` (an appraisal district export the sweep reads) or a drafted Public
  Information Act letter under `records_requests/taxroll/`.
- **Delinquency** — `research_status` in `data/tax_delinquency/sources.yaml` (see the delinquency guide for the scale).
- **Deed refs (CAD)** — `data/deeds/coverage.json`: deed references the appraisal district itself publishes, with the
  years they span. CAD-reported, not the clerk's record.
- **Clerk records request** — the stage `platform/portal/recordstatus.py` reads from the tracker's status (and the
  status itself) in `records_requests/deeds/clerk_replies_tracker.csv`. **Quoted** = the backfile price in the tracker.
- **Water records** — `data/water/county_coverage.json`: GWDB observation wells / drillers' reports with technical
  records (SDR) / public water system sources / USGS-listed springs held for the county.

| County | FIPS | Lot rules | Min lot, well | Min lot, public water | Tax roll | Delinquency | Deed refs (CAD) | Clerk records request | Quoted | Water records (GWDB / SDR / PWS / springs) |
|---|---|---|---|---|---|---|---|---|---|---|
"""
    return head + "\n".join(rows) + "\n"


def campaign(stamp: str) -> str:
    import recordstatus
    rows = list(csv.DictReader(open(os.path.join(ROOT, "records_requests/deeds/clerk_replies_tracker.csv"), encoding="utf-8")))
    stages = Counter(recordstatus.stage_of(r["status"]) for r in rows)
    priced = []
    for r in rows:
        v = (r.get("backfile_usd") or "").strip()
        if re.fullmatch(r"\d+(\.\d+)?", v):
            priced.append((float(v), r["county"].strip()))
    priced.sort()
    tracked = git("log", "-1", "--format=%ad", "--date=short", "--", "records_requests/deeds/clerk_replies_tracker.csv") or "unknown"
    out = [f"""# County clerk bulk-records campaign — every county's answer and quote

Generated {stamp} by `docs/knowledge/build_pack.py` from `records_requests/deeds/clerk_replies_tracker.csv`
(last changed {tracked}). The campaign asks each county clerk for a bulk copy of its real-property index and images
(the "backfile") and its price for updates. **We are in the quoting phase** — read `ref-clerk-email-rules.md` before
any email: counties that have quoted get no more emails, nothing is re-asked, everything is a draft until Ethan says
to send it, and no order or payment is made without his say-so.

This file carries the tracker's county, status, quoted price, what the county offers and its update terms. The
tracker's notes column (contacts, staff names, emails) is not copied, and emails, phone numbers and staff names are
removed from the columns that are. The stage is `platform/portal/recordstatus.py`'s conservative reading of the status.

## Where the {len(rows)} counties stand

| Stage | Counties |
|---|---:|
""" + "\n".join(f"| {s} | {stages.get(s, 0)} |" for s in recordstatus.STAGES if stages.get(s)) + f"""

{len(priced)} counties carry a numeric backfile quote: lowest ${priced[0][0]:,.2f} ({priced[0][1]}), median
${priced[len(priced) // 2][0]:,.2f}, highest ${priced[-1][0]:,.2f} ({priced[-1][1]}), all of them together
${sum(p for p, _ in priced):,.2f}. A quote is the county's own figure for the backfile; drives, postage, deposits and
update subscriptions are in the price text where the county stated them.

## Quotes, lowest first

| County | Backfile (USD) | Status |
|---|---:|---|
""" + "\n".join(f"| {c} | {p:,.2f} | {md_cell(next(r['status'] for r in rows if r['county'].strip() == c))} |" for p, c in priced) + "\n\n## County by county\n"]
    for r in sorted(rows, key=lambda x: x["county"]):
        price = (r.get("backfile_usd") or "").strip()
        out.append(f"\n### {r['county'].strip()} — {md_cell(r['status'])}\n"
                   f"- Stage: {recordstatus.stage_of(r['status'])}" + (f"; quoted ${float(price):,.2f}" if re.fullmatch(r"\d+(\.\d+)?", price) else "") + "\n"
                   + (f"- What they offer: {md_cell(scrub(r['coverage / what they said']))}\n" if r['coverage / what they said'].strip() else "")
                   + (f"- Price as stated: {md_cell(scrub(r['backfile price']))}\n" if r['backfile price'].strip() else "")
                   + (f"- Updates: {md_cell(scrub(r['updates']))}\n" if r['updates'].strip() else ""))
    return "".join(out)


def inventory(stamp: str) -> str:
    out = [f"""# Data inventory — what the repository holds, folder by folder

Generated {stamp} by `docs/knowledge/build_pack.py` from the working tree. Sizes are on disk. `cad_local/` (the county
parcel files, the statewide index and everything stamped onto them) is gitignored and lives only on the machines that
run the passes; it is described here, never read.

## Top level

| Folder | Files | Size | What it is |
|---|---:|---:|---|
"""]
    tops = [("data", "Every public dataset the passes and the site page read, plus the records work (`data/records/`)."),
            ("sources", "The governing documents behind `county_rules.yaml`: each county's orders, archived as fetched."),
            ("records_requests", "Prepared records requests and the campaigns' trackers (clerk deeds, tax rolls, delinquency, water)."),
            ("reports", "Generated reports from the passes and screens."),
            ("platform/app", "The static map: MapLibre page, dataset manifest, the committed scored datasets."),
            ("platform/docs", "Method, coverage and run documents (copied into this pack as ref-*.md)."),
            ("county_rules.yaml", "The engine's ruleset: every county's lot rules, districts, gates and the citation behind each.")]
    for path, what in tops:
        p = os.path.join(ROOT, path)
        if os.path.isdir(p):
            n, s = tree_size(p)
        elif os.path.exists(p):
            n, s = 1, os.path.getsize(p)
        else:
            continue
        out.append(f"| `{path}` | {n:,} | {s / 1e6:,.1f} MB | {what} |\n")
    out.append("| `cad_local/` | — | — | Gitignored: `<County>.json` parcel files (owner, tenure, acres, centroid and every stamped `parcel.*` field), `<County>.deeds.json`, `<County>.taxroll.json`, `<County>.delinquency.json`, `index/<County>.parquet` (the statewide index), ledgers (`.intake_done.json`) and run state. Licensed values stay here. |\n")

    out.append("\n## data/, folder by folder\n\n| Folder | Files | Size | Files in it (top level) |\n|---|---:|---:|---|\n")
    data = os.path.join(ROOT, "data")
    for d in sorted(os.listdir(data)):
        p = os.path.join(data, d)
        if not os.path.isdir(p):
            out.append(f"| `data/{d}` | 1 | {os.path.getsize(p) / 1e6:.2f} MB | (file) |\n")
            continue
        n, s = tree_size(p)
        names = sorted(os.listdir(p))
        subdirs = [x + "/" for x in names if os.path.isdir(os.path.join(p, x))]
        files = [x for x in names if not os.path.isdir(os.path.join(p, x)) and not x.endswith(".meta.json")]
        if not files and not subdirs:                                   # a folder that holds only its source records
            files = [x for x in names if x.endswith(".meta.json")]
        if d == "records":
            listing = "the Martin County delivered archive's summaries and readings (`martin/`, read-only: the Martin work is paused), and two land-desk well samples"
        else:
            shown = subdirs + files
            listing = ", ".join(f"`{x}`" for x in shown[:150]) + (f", … {len(shown) - 150} more" if len(shown) > 150 else "")
        out.append(f"| `data/{d}` | {n:,} | {s / 1e6:,.1f} MB | {listing} |\n")

    out.append("\n## sources/ — the ordinance and rule documents, by county\n\n")
    src = os.path.join(ROOT, "sources")
    counts = [(d, tree_size(os.path.join(src, d))[0]) for d in sorted(os.listdir(src)) if os.path.isdir(os.path.join(src, d))]
    out.append(f"{len(counts)} county folders, {sum(n for _, n in counts):,} documents: "
               + ", ".join(f"{d} ({n})" for d, n in counts) + ".\n")

    out.append("\n## records_requests/ — prepared requests and trackers\n\n| Folder | Files | Kinds |\n|---|---:|---|\n")
    rr = os.path.join(ROOT, "records_requests")
    per = re.compile(r"^[a-z0-9_]+?_(recording_index_request|delinquent_tax_roll_request|appraisal_roll_export_request|"
                     r"cad_account_crosswalk_request|permit_register_request|water_level_request)\.txt$")
    folders = [""] + [os.path.relpath(dp, rr) for dp, _dn, _fn in sorted(os.walk(rr)) if dp != rr]
    for d in folders:
        p = os.path.join(rr, d)
        files = [f for f in os.listdir(p) if os.path.isfile(os.path.join(p, f))]
        kinds = Counter((f"<name>_{per.match(f).group(1)}.txt" if per.match(f) else f) for f in files)
        top = ", ".join(f"`{k}`" + (f" ×{v}" if v > 1 else "") for k, v in kinds.most_common(14))
        out.append(f"| `records_requests/{d}` | {len(files)} | {top} |\n".replace("records_requests/ ", "records_requests ").replace("`records_requests/`", "`records_requests/`"))

    app = os.path.join(ROOT, "platform", "app")
    kinds = Counter(re.sub(r"_[A-Za-z0-9_]+(?=\.geojson)", "_*", f) for f in os.listdir(app) if os.path.isfile(os.path.join(app, f)))
    out.append("\n## platform/app/ — the static map\n\n" + ", ".join(f"`{k}`" + (f" ×{v}" if v > 1 else "") for k, v in sorted(kinds.items())) + ".\n")
    return "".join(out)


# ----------------------------------------------------------------------------------------- generated: extended

def data_sources_meta(stamp: str) -> str:
    out = [f"""# Data-source records — every `*.meta.json` under data/

Generated {stamp} by `docs/knowledge/build_pack.py`. Each layer the builders write keeps a sidecar saying where it came
from, when it was pulled, the vintage it represents and what it does not hold. This is every sidecar, as written. The
dataset-by-dataset terms and attribution are in `ref-data-rights.md`; the water stores' freshness is in
`ref-water-freshness.md`.
"""]
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "**", "*.meta.json"), recursive=True)):
        rel = os.path.relpath(f, ROOT)
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception as e:                                          # noqa: BLE001 — say it, do not stop
            out.append(f"\n## `{rel}`\n\nunreadable: {e}\n")
            continue
        out.append(f"\n## `{rel[:-len('.meta.json')]}`\n\n")
        order = ["source", "source_url", "url", "service", "api", "layer", "vintage", "as_of", "asof", "release", "retrieved",
                 "pulled", "built", "features", "rows", "license", "licence", "note"]
        for k in order + sorted(k for k in d if k not in order):
            if k not in d:
                continue
            v = d[k]
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            v = md_cell(v)
            if len(v) > 600:
                v = v[:600] + " …"
            out.append(f"- **{k}**: {v}\n")
    return "".join(out)


MODULE_GROUPS = [
    ("code-engine.md", "The engine (repo root) and the launch check",
     lambda p: os.path.dirname(p) == "" or p == "platform/launch_check.py"),
    ("code-bulk-builders.md", "platform/bulk: the builders (build_*.py) — each pulls one public source once into data/",
     lambda p: p.startswith("platform/bulk/build_")),
    ("code-bulk-passes.md", "platform/bulk: the stamping passes (*_bulk.py) — each writes parcel.* fields into the county files",
     lambda p: p.startswith("platform/bulk/") and p.endswith("_bulk.py")),
    ("code-bulk-tools.md", "platform/bulk: drivers, audits, screens, research and request tools",
     lambda p: p.startswith("platform/bulk/")),
    ("code-etl-records.md", "platform/etl: the records work — deed references, clerk offices, the delivered-archive (LGS) pipeline",
     lambda p: p.startswith("platform/etl/") and re.match(r"(lgs_|deeds_|clerk_)", os.path.basename(p)) is not None),
    ("code-etl.md", "platform/etl: render-time readers, exporters, the site engines and the ETL",
     lambda p: p.startswith("platform/etl/")),
    ("code-portal.md", "platform/portal: the customer portal (app.acreai.com)",
     lambda p: p.startswith("platform/portal/")),
    ("code-deeds-and-delinquency.md", "platform/deeds and platform/delinquency",
     lambda p: p.startswith(("platform/deeds/", "platform/delinquency/"))),
    ("code-video.md", "platform/video: the film pipelines",
     lambda p: p.startswith("platform/video/")),
]


def module_reference(stamp: str) -> dict[str, str]:
    import ast
    paths = sorted(glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "platform", "*.py"))
                   + glob.glob(os.path.join(ROOT, "platform", "*", "*.py")) + glob.glob(os.path.join(ROOT, "platform", "video", "*", "*.py"))
                   + glob.glob(os.path.join(ROOT, "platform", "video", "*", "*", "*.py")))
    groups: dict[str, list[str]] = {name: [] for name, _t, _f in MODULE_GROUPS}
    for full in paths:
        rel = os.path.relpath(full, ROOT)
        if "__pycache__" in rel or os.path.basename(rel) == "__init__.py":
            continue
        src = open(full, encoding="utf-8", errors="replace").read()
        try:
            doc = ast.get_docstring(ast.parse(src)) or ""
        except SyntaxError:
            doc = ""
        lines = src.count("\n") + 1
        for name, _title, test in MODULE_GROUPS:
            if test(rel):
                groups[name].append(f"\n## `{rel}` ({lines:,} lines)\n\n" + (doc.strip() or "_No module description._") + "\n")
                break
    out = {}
    for name, title, _f in MODULE_GROUPS:
        out[name] = (f"# {title}\n\nGenerated {stamp} by `docs/knowledge/build_pack.py`: every module's own description (its "
                     f"docstring), as the code states it, with its length. {len(groups[name])} modules.\n" + "".join(groups[name]))
    return out


# ------------------------------------------------------------------------------------------------- the build

def sanitize(text: str) -> str:
    return re.sub(r"(C:[/\\]Users[/\\])[^/\\]+", r"\1<user>", text, flags=re.I)


def private_names() -> list[str]:
    """The names the film's covers withhold. One of them is also a county's name, and a county's name is everywhere
    in this pack for the county's sake: those are left out of the check, which then looks for the rest as words."""
    p = os.path.join(ROOT, "cad_local", "devdemo_covers.json")
    if not os.path.exists(p):
        return []
    import yaml
    counties = {c["name"].lower() for c in yaml.safe_load(open(os.path.join(ROOT, "county_rules.yaml"), encoding="utf-8"))["counties"]}
    d = json.load(open(p, encoding="utf-8"))
    names = list(d.get("look_withhold") or [])
    for v in (d.get("covers") or {}).values():
        names += [x.strip(" ,.;") for x in v]
    return [n for n in names if len(n) >= 4 and n.lower() not in counties]


def scan(out: str) -> list[str]:
    problems, emails, phones = [], Counter(), 0
    names = private_names()
    for f in sorted(glob.glob(os.path.join(out, "**", "*.md"), recursive=True)):
        text = open(f, encoding="utf-8").read()
        rel = os.path.relpath(f, out)
        for rx, what in FAIL:
            for m in rx.finditer(text):
                problems.append(f"{rel}: {what} at character {m.start()}")
        hits = sum(1 for n in names if re.search(r"(?<![A-Za-z])" + re.escape(n) + r"(?![A-Za-z])", text, re.I))
        if hits:
            problems.append(f"{rel}: {hits} withheld name(s)")
        for m in EMAIL.finditer(text):
            if hashlib.sha256(m.group(0).lower().encode()).hexdigest() == REQUESTER_SHA256:
                problems.append(f"{rel}: the requester's own mail address at character {m.start()}")
                continue
            emails[m.group(0).split("@")[1].lower()] += 1
        phones += len(PHONE.findall(text))
    print(f"scan: {len(names)} withheld names checked; public office contacts in the copied documents: "
          f"{sum(emails.values())} email addresses ({len(emails)} domains), {phones} phone numbers")
    return problems


def title_of(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="the folder to write (replaced if it exists)")
    ap.add_argument("--zip", action="store_true", help="also write <out>.zip")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    if os.path.exists(out):
        shutil.rmtree(out)
    core, ext = os.path.join(out, "core"), os.path.join(out, "extended")
    os.makedirs(core); os.makedirs(ext)
    stamp = date.today().isoformat()
    commit = git("rev-parse", "--short", "HEAD") or "unknown"
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "unknown"

    def write(folder: str, name: str, text: str) -> None:
        open(os.path.join(folder, name), "w", encoding="utf-8").write(sanitize(text))

    for f in sorted(glob.glob(os.path.join(GUIDES, "*.md"))):
        write(core, os.path.basename(f), open(f, encoding="utf-8").read())
    write(core, "30-county-status-matrix.md", county_matrix(stamp))
    write(core, "31-clerk-records-campaign.md", campaign(stamp))
    write(core, "32-data-inventory.md", inventory(stamp))
    write(ext, "data-sources-meta.md", data_sources_meta(stamp))
    for name, text in module_reference(stamp).items():
        write(ext, name, text)

    refs = list(REFERENCE)
    named = {src for src, _n, _t in REFERENCE}
    for f in sorted(glob.glob(os.path.join(ROOT, "platform", "docs", "*.md"))):
        rel = os.path.relpath(f, ROOT)
        if rel not in named and os.path.basename(f) not in SKIP_PLATFORM_DOCS:
            refs.append((rel, "ref-" + os.path.basename(f).lower().replace("_", "-"), "extended"))
    for src, name, folder in refs:
        p = os.path.join(ROOT, src)
        if not os.path.exists(p):
            print(f"missing, skipped: {src}")
            continue
        body = open(p, encoding="utf-8").read()
        write(core if folder == "core" else ext, name,
              f"> Copied from `{src}` in the Acre-AI repository ({branch} at {commit}, {stamp}). Dates inside are the "
              f"document's own.\n\n" + body)

    # the index, last, so it can list everything
    entries = {"core": [], "extended": []}
    for folder in ("core", "extended"):
        for f in sorted(os.listdir(os.path.join(out, folder))):
            text = open(os.path.join(out, folder, f), encoding="utf-8").read()
            entries[folder].append((f, len(text.encode()), title_of(text)))
    total = {k: sum(s for _f, s, _t in v) for k, v in entries.items()}
    idx = [f"""# Acre AI knowledge pack — index

Built {stamp} from the Acre-AI repository ({branch} at {commit}) by `docs/knowledge/build_pack.py`.
Start with `01-start-here.md`.

- **core/** — {len(entries['core'])} files, {kb(total['core'])} (about {total['core'] // 4:,} tokens): upload all of these to the Project.
- **extended/** — {len(entries['extended'])} files, {kb(total['extended'])} (about {total['extended'] // 4:,} tokens): the code's own
  descriptions and the repository's documents, for questions the guides do not answer. Add them all, or the ones a
  piece of work needs.

## core/

| File | Size | Title |
|---|---:|---|
""" + "\n".join(f"| `{f}` | {kb(s)} | {md_cell(t)} |" for f, s, t in entries["core"]) + """

## extended/

| File | Size | Title |
|---|---:|---|
""" + "\n".join(f"| `{f}` | {kb(s)} | {md_cell(t)} |" for f, s, t in entries["extended"]) + "\n"]
    write(out, "00-index.md", "".join(idx))

    problems = scan(out)
    if problems:
        print("REFUSED — the pack holds what it must not:\n  " + "\n  ".join(problems[:40]))
        return 1
    if a.zip:
        z = out.rstrip("/") + ".zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(glob.glob(os.path.join(out, "**", "*.md"), recursive=True)):
                zf.write(f, os.path.join(os.path.basename(out), os.path.relpath(f, out)))
        print(f"zip: {z} ({os.path.getsize(z) / 1e6:.1f} MB)")
    print(f"core {len(entries['core'])} files {kb(total['core'])}; extended {len(entries['extended'])} files {kb(total['extended'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
