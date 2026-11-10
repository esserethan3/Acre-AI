#!/usr/bin/env python3
"""
taxroll_requests — the Public Information Act request for an appraisal
district whose certified roll export is not published, and the tracker that
follows it.

    python3 platform/etl/taxroll_requests.py                 # every county without an imported roll
    python3 platform/etl/taxroll_requests.py --status        # the queues, largest districts first

NOTHING HERE SENDS ANYTHING. It writes a text file per district under
records_requests/taxroll/ and a row in data/taxroll/roll_requests.csv. No
email, no form, no contact with any office — a request is sent by a person,
and `request_sent` is only ever set by a person telling us it was.

WHY THE DISTRICT AND NOT THE COLLECTOR. The delinquent roll (requests_gen) is
the tax collector's record. The appraisal roll — values, exemptions,
productivity appraisal, state category, the district's own property and
geographic identifiers — is the appraisal district's, and every district
already produces it as a file: the PACS "Appraisal Export" set, TrueProdigy's
property export, or the Real-Personal certified roll CSV that sixty-five
districts publish on their own sites. Asking for that existing export, in the
form the district's system already writes it, is a request for an existing
record under Gov't Code 552.002, not for a new report under 552.231.

WHICH QUEUE. The point is the same as in requests_gen: most districts are NOT
ready to be asked.

  READY_TO_SEND        the district's own site was read (taxroll_discover and
                       the sweep) and no roll export was found on it, or the
                       site is a script-only portal that publishes none.
  READY_TO_SEND        (also) the crawl's candidate files were reviewed — discovery.json
                       carries a `review` {at, read, verdict} — and none is an export
  NEEDS_MORE_RESEARCH  a file was found but could not be read (unknown_format,
                       keys_do_not_match, download_failed) — the right first
                       question is the file's layout, not a fresh copy — or
                       the site never answered from this environment, so a
                       published export may exist that we could not see.

A county whose roll is imported has no request. Parcel counts come from the
county files on disk, so the manifest orders the queue by what a roll would
touch.
"""
from __future__ import annotations
import argparse, csv, json, os, re
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAD = os.path.join(ROOT, "cad_local")
REQUESTS = os.path.join(ROOT, "records_requests", "taxroll")
TRACKER = os.path.join(ROOT, "data", "taxroll", "roll_requests.csv")
DISTRICTS = os.path.join(ROOT, "data", "taxroll", "districts.json")
DISCOVERY = os.path.join(ROOT, "data", "taxroll", "discovery.json")
LEDGER = os.path.join(CAD, ".taxroll.json")
REPAIR = os.path.join(CAD, "deficit_repair.json")
AUDIT = os.path.join(CAD, "county_audit.json")

QUEUES = ("READY_TO_SEND", "NEEDS_MORE_RESEARCH")
COLUMNS = ["county", "district", "site", "vendor", "parcels", "queue", "why", "request_generated", "request_file",
           "fee_estimate", "request_sent", "date_sent", "response_due_date", "response_received", "response_date",
           "file_received", "format", "status", "notes"]

TEMPLATE = """PUBLIC INFORMATION ACT REQUEST — CERTIFIED APPRAISAL ROLL EXPORT
County: {county} County, Texas
Office: {district}
{contact_line}Prepared: {today}
Prepared by ACRE AI for submission by a person. NOT SENT.

---

To the Public Information Officer, {district}:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting an electronic copy of the district's current certified
appraisal roll export for real property, in the existing native electronic
format your appraisal system already produces — for a PACS district the
"Appraisal Export" file set (APPRAISAL_INFO and its companions, with the
export layout document); for a TrueProdigy district the property roll export;
for other systems the certified roll CSV, TXT, XLSX, DBF or database extract
your office already writes for taxing units, agents and the public.

I am requesting EXISTING RECORDS. I am not asking your office to create a new
report, perform custom analysis, or answer questions about the data. If the
export exists as several files, a copy of each is sufficient, and the layout
or field list your system prints with it would be appreciated.

The appraisal records the Tax Code requires the district to keep (Section
25.02) and the roll it certifies to its taxing units (Section 26.01) are the
records asked for; where your system keeps them, please include for each
real-property account:

  - the district's Property ID (account number) and the Geographic ID /
    parcel number for the same account
  - the state category (property class) code
  - land, improvement, market and appraised values
  - exemption codes and, where kept, exemption amounts
  - productivity (agricultural, open-space, timber or wildlife) appraisal:
    the productivity value and the market value of the land so appraised
  - the residence-homestead indicator
  - the taxing units the account is in

Owner names and mailing addresses are not needed for this request; if
omitting them is simpler or cheaper for your office, please omit them.

If this export is already published as a bulk download or through a public
data portal, please simply tell me where that file is; that would fully
satisfy this request and cost your office nothing further.

If any portion of the request is withheld, please cite the specific exception
relied on. If responsive records exist only in a format that would require a
programming or manipulation charge under Section 552.231, please tell me
before incurring it, and describe what standard export formats are available
instead. If charges will exceed $40, please provide an itemized estimate
before proceeding, as provided by Section 552.2615.

Thank you for your assistance.

---
NOTES FOR THE SENDER
{notes}
"""


def slug(county: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", county.lower()).strip("_")


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def parcel_counts() -> dict[str, int]:
    """Parcels on disk per county: the repair ledger's count where a county
    was measured, the county audit's otherwise. Never the index — the index
    may be rebuilding while a request is written."""
    out: dict[str, int] = {}
    aud = _load(AUDIT, {})
    for c, e in (aud if isinstance(aud, dict) else {}).items():
        if isinstance(e, dict) and isinstance(e.get("of"), int):
            out[c] = e["of"]
    rep = _load(REPAIR, {}).get("counties") or {}
    for c, e in rep.items():
        if isinstance(e, dict) and isinstance(e.get("on_disk_after"), int):
            out[c] = e["on_disk_after"]
    return out


def district_names() -> dict[str, str]:
    """The appraisal district's name per county, from the delinquency registry
    where the research recorded it."""
    try:
        import sys
        sys.path.insert(0, os.path.join(ROOT, "platform", "delinquency"))
        import record
        cs = record.load()["counties"]
        return {c: (e.get("appraisal_district") or {}).get("name") for c, e in cs.items()
                if isinstance(e.get("appraisal_district"), dict) and (e.get("appraisal_district") or {}).get("name")}
    except Exception:                                             # noqa: BLE001 — a missing registry names the office generically
        return {}


def classify(county: str, ledger: dict, districts: dict, discovery: dict, cad_dir: str = CAD) -> tuple[str | None, str]:
    """(queue or None, why). None: nothing to ask — the roll is imported. A
    roll file on disk counts as imported even where the ledger's last word is
    a failed refresh (Williamson's portal refusing today does not unimport
    the roll read from it before)."""
    led = ledger.get(county) or {}
    if led.get("status") == "ok" or os.path.exists(os.path.join(cad_dir, f"{county}.taxroll.json")):
        return None, "roll imported"
    d = districts.get(county) or {}
    vendor = (d.get("vendor") or "").lower()
    disc = (discovery.get("counties") or discovery).get(county) or {} if isinstance(discovery, dict) else {}
    cands = disc.get("candidates") or []
    status = led.get("status")
    rv = disc.get("review")
    if rv and (cands or status == "unknown_format"):
        # The candidate files were opened (or, where the name and size leave
        # no doubt, judged by them) and none is the roll export: the
        # district publishes no export, and the request can go.
        how = "read" if rv.get("read") else "judged by file name and size"
        return "READY_TO_SEND", (f"the crawl's {len(cands)} candidate file(s) were reviewed on {rv.get('at')} ({how}): {rv.get('verdict')}"
                                 " — no roll export is published on the site")
    if status in ("unknown_format", "keys_do_not_match", "download_failed", "failed"):
        return "NEEDS_MORE_RESEARCH", (f"a file was found but the sweep could not use it ({status}: {str(led.get('why') or '')[:90]}) — "
                                       "ask first for the export's layout, then for the file")
    if vendor == "unreachable" or disc.get("refused"):
        return "NEEDS_MORE_RESEARCH", "the district's site did not answer from this environment; a published export may exist that was not seen"
    if not d.get("site"):
        return "NEEDS_MORE_RESEARCH", "no district site is recorded; find the office before asking"
    if vendor == "trueprodigy":
        return "READY_TO_SEND", "the district's site is a script-only TrueProdigy portal that publishes no bulk export; the property roll export exists in the system"
    if cands:
        return "NEEDS_MORE_RESEARCH", f"the crawl saw {len(cands)} candidate file(s) on the site that the sweep did not adopt; read them before asking"
    return "READY_TO_SEND", "the district's site was read and no roll export is published on it"


def generate(county: str, district: str, *, contact_page: str | None, why: str, directory: str = REQUESTS) -> str:
    """Write the request file and return its path. Overwrites its own previous
    version — this is a template, not a snapshot."""
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"{slug(county)}_appraisal_roll_export_request.txt")
    notes = ("- " + why + "\n"
             "- Confirm the district's public-information contact on its own site before sending.\n"
             "- Many districts sell the export for a set fee; the letter asks for the estimate first (552.2615).\n"
             "- The file, once received, goes under cad_local/src/taxroll/<County>/ and the registry entry gets\n"
             "  `file:` pointing at it; python3 platform/etl/taxroll_sweep.py --only <County> --redo reads it.")
    body = TEMPLATE.format(county=county, district=district, today=date.today().isoformat(),
                           contact_line=(f"Contact page: {contact_page}\n" if contact_page else ""), notes=notes)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


def build(directory: str = REQUESTS, tracker: str = TRACKER, cad_dir: str = CAD) -> list[dict]:
    """Every county without an imported roll: a request file and a tracker
    row. Rows a person has marked sent keep their sent columns."""
    ledger = _load(os.path.join(cad_dir, ".taxroll.json"), {})
    districts = _load(DISTRICTS, {})
    discovery = _load(DISCOVERY, {})
    counts = parcel_counts()
    names = district_names()
    old: dict[str, dict] = {}
    if os.path.exists(tracker):
        with open(tracker, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                old[r["county"]] = r
    rows = []
    for county in sorted(districts):
        queue, why = classify(county, ledger, districts, discovery, cad_dir)
        if not queue:
            continue
        d = districts[county]
        name = d.get("name") or names.get(county) or f"{county} County Appraisal District"
        path = generate(county, name, contact_page=d.get("site"), why=why, directory=directory)
        prev = old.get(county, {})
        row = {c: prev.get(c, "") for c in COLUMNS}
        row.update({"county": county, "district": name, "site": d.get("site") or "", "vendor": d.get("vendor") or "",
                    "parcels": counts.get(county, ""), "queue": queue, "why": why,
                    "request_generated": date.today().isoformat(), "request_file": os.path.relpath(path, ROOT)})
        for k, dflt in (("request_sent", "no"), ("response_received", "no"), ("file_received", "no"), ("status", "GENERATED")):
            row[k] = row[k] or dflt
        rows.append(row)
    rows.sort(key=lambda r: -(r["parcels"] or 0))
    os.makedirs(os.path.dirname(tracker), exist_ok=True)
    with open(tracker, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader(); w.writerows(rows)
    manifest(rows, directory)
    return rows


def manifest(rows: list[dict], directory: str = REQUESTS) -> str:
    path = os.path.join(directory, "DISPATCH_MANIFEST.md")
    ready = [r for r in rows if r["queue"] == "READY_TO_SEND"]
    more = [r for r in rows if r["queue"] == "NEEDS_MORE_RESEARCH"]
    lines = ["# Appraisal roll export requests — dispatch manifest", "",
             f"Generated {date.today().isoformat()} by `platform/etl/taxroll_requests.py`. Nothing here has been sent; a person sends a "
             "request and records it in `data/taxroll/roll_requests.csv`. A county whose roll is already imported has no request.", "",
             f"- READY_TO_SEND: {len(ready)} districts, {sum(int(r['parcels'] or 0) for r in ready):,} parcels",
             f"- NEEDS_MORE_RESEARCH: {len(more)} districts, {sum(int(r['parcels'] or 0) for r in more):,} parcels", ""]
    for title, rs in (("READY_TO_SEND", ready), ("NEEDS_MORE_RESEARCH", more)):
        lines += [f"## {title}", "", "| County | District | Parcels | Why | Request |", "|---|---|---:|---|---|"]
        for r in rs:
            lines.append(f"| {r['county']} | {r['district']} | {int(r['parcels'] or 0):,} | {r['why']} | `{r['request_file']}` |")
        lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--out", default=REQUESTS); ap.add_argument("--tracker", default=TRACKER)
    a = ap.parse_args()
    if a.status:
        rows = []
        if os.path.exists(a.tracker):
            with open(a.tracker, encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
        for q in QUEUES:
            rs = [r for r in rows if r["queue"] == q]
            print(f"{q:<20} {len(rs):>4} districts  {sum(int(r['parcels'] or 0) for r in rs):>10,} parcels")
        for r in rows[:15]:
            print(f"  {r['county']:<14} {int(r['parcels'] or 0):>9,}  {r['queue']:<20} {r['why'][:80]}")
        return 0
    rows = build(a.out, a.tracker)
    print(f"{len(rows)} requests written under {os.path.relpath(a.out, ROOT)}; tracker {os.path.relpath(a.tracker, ROOT)}; nothing sent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
