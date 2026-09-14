#!/usr/bin/env python3
"""
requests_manifest — the dispatch manifest for the prepared records requests.

    python3 platform/delinquency/cli.py requests --manifest
    -> records_requests/DISPATCH_MANIFEST.md

NOTHING HERE SENDS ANYTHING. The manifest is what a person reads before
deciding to send: every prepared request, who it goes to, what the county has
said it charges, what ACRE would gain, and the ones that cannot go yet — no
recipient on file, a bulk route found since the request was written, more
research needed, or a county whose records we have not established are
unpublished. Every letter already asks for an itemised estimate before any
charge over $40 (Gov't Code 552.2615), so every request is quote-first.
"""
from __future__ import annotations
import csv, os, sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))
TRACKER = os.path.join(ROOT, "data", "tax_delinquency", "records_requests.csv")
OUT = os.path.join(ROOT, "records_requests", "DISPATCH_MANIFEST.md")
BULK = {"CONFIRMED_AUTOMATED", "CONFIRMED_DOWNLOAD", "CONFIRMED_API"}


def rows(path: str = TRACKER) -> list:
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def classify(r: dict, county: dict, parcels: int, sales_qa: dict | None) -> dict:
    """One request, sorted into the bin a person needs it in."""
    status = county.get("research_status")
    recipient = (r.get("office") or "").strip() or (r.get("contact_page") or "").strip()
    fee = (r.get("fee_estimate") or "").strip()
    sale = sales_qa or {}
    sale_parcels = sale.get("parcels_named") if sale.get("publishable") else None
    if (r.get("request_sent") or "").lower() == "yes":
        b = "sent"
    elif r.get("queue") == "DO_NOT_REQUEST_YET":
        b = "do_not_request_yet"
    elif r.get("queue") == "NEEDS_MORE_RESEARCH":
        b = "needs_more_research"
    elif status in BULK:
        b = "overtaken"
    elif not recipient:
        b = "no_recipient"
    elif fee:
        b = "fee_quoted"
    else:
        b = "quote_first"
    return {"county": r["county"], "fips": r["county_fips"], "bin": b, "office": (r.get("office") or "").strip() or "—",
            "contact": (r.get("contact_page") or "").strip() or "—", "fee": fee or "not stated by the county; the letter asks for an estimate",
            "parcels": parcels, "file": os.path.relpath(r["request_file"], ROOT) if r.get("request_file") else "—",
            "status": status, "sale_parcels": sale_parcels,
            "unlocks": (f"the collector's delinquent roll for {parcels:,} ACRE parcels" if parcels else "the collector's delinquent roll")
                       + (f"; today only the sale list reaches {sale_parcels} parcels here" if sale_parcels else "")}


def build(registry: dict, parcel_counts: dict, reports_dir: str, out: str = OUT, today: str | None = None) -> str:
    import json
    today = today or date.today().isoformat()
    items = []
    for r in rows():
        c = registry.get(r["county"]) or {}
        sq = None
        try:
            with open(os.path.join(reports_dir, f"{r['county_fips']}_sales_qa.json"), encoding="utf-8") as fh:
                sq = json.load(fh)
        except (OSError, ValueError):
            sq = None
        items.append(classify(r, c, parcel_counts.get(r["county"], 0), sq))
    bins = {}
    for it in items:
        bins.setdefault(it["bin"], []).append(it)
    for b in bins:
        bins[b].sort(key=lambda x: (-x["parcels"], x["county"]))
    L = [f"# Records requests — dispatch manifest ({today})\n",
         "**Nothing on this page has been sent.** Sending, accepting a fee, buying data or licensing a feed is a decision "
         "a person makes; this manifest is what they read first. Every letter asks for an itemised estimate before any charge "
         "over $40 (Gov't Code 552.2615) and offers the file in whatever electronic form the office already keeps, so every "
         "request is quote-first: nothing is owed on sending.\n",
         "| Bin | Requests | ACRE parcels | Meaning |", "|---|---:|---:|---|"]
    meaning = {"quote_first": "ready: a recipient is on file, no fee has been quoted, the letter asks for the estimate first",
               "fee_quoted": "ready: the county has already stated a fee — sending accepts nothing, but the reply will invoice it",
               "no_recipient": "NOT ready: no office and no contact page on file — the recipient must be looked up before this can go",
               "overtaken": "do not send the roll request: a bulk route was found since it was written (the crosswalk request, where one exists, still stands)",
               "needs_more_research": "not ready: a plausible public route is not exhausted",
               "do_not_request_yet": "not ready: we have not established the records are unpublished (BLOCKED at source is our network problem, not theirs)",
               "sent": "already sent — awaiting a response"}
    order = ["quote_first", "fee_quoted", "no_recipient", "overtaken", "needs_more_research", "do_not_request_yet", "sent"]
    for b in order:
        its = bins.get(b, [])
        L.append(f"| {b} | {len(its)} | {sum(i['parcels'] for i in its):,} | {meaning[b]} |")
    L.append("")
    for b in order:
        its = bins.get(b, [])
        if not its:
            continue
        L.append(f"## {b} ({len(its)})\n")
        L.append("| County | FIPS | Recipient | Contact page | Fee | ACRE parcels | Unlocks | Letter |")
        L.append("|---|---|---|---|---|---:|---|---|")
        for i in its:
            L.append(f"| {i['county']} | {i['fips']} | {i['office']} | {i['contact']} | {i['fee']} | {i['parcels']:,} | {i['unlocks']} | `{i['file']}` |")
        L.append("")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    return out
