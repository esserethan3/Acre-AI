#!/usr/bin/env python3
"""EIA's oil and gas prices by month, for market context → data/oil/benchmark_prices.json.

    python3 platform/bulk/build_eia_prices.py [--no-download]

WHAT. The oil-and-gas roadmap's economics module names the U.S. Energy Information Administration as the source of
benchmark market context, and sets its limit: a market benchmark price is not a realized net price. This store holds
three of EIA's monthly series:

    texas_first_purchase   Texas Crude Oil First Purchase Price (Dollars per Barrel), from July 1977
    wti                    Cushing, OK WTI Spot Price FOB (Dollars per Barrel), from January 1986
    henry_hub              Henry Hub Natural Gas Spot Price (Dollars per Million Btu), from January 1997

The first is EIA's own survey of what first purchasers paid for crude oil at Texas leases (Form EIA-182); the other
two are the hub prices a Texas barrel and a Texas mcf are quoted against.

HOW IT IS READ. Each series is one page of EIA's, its monthly history table. The page's table must be titled with the
series' own words and unit; its heading row must be Year and the twelve months; each row must be a year and twelve
cells, a cell a price or empty; the years must follow one another with none missing; and the months with a price must
be one unbroken run from the series' first month to its latest, so an empty cell is only ever a month before the
series began or one not yet published. No price may be for a month that was not over on the page's own "Release
Date", which is read from its foot with the "Next Release Date". A page with no stated length is fetched twice and
the two must give the same months. Anything else stops the build with nothing written. The pages are kept as served
under data/water/raw/eia_prices/ (git-ignored) beside a note of each one's URL, sha256 and dates.

WHERE EIA GETS THE FIGURES, as its definitions pages said on 2026-11-11, kept with each series: the first purchase
price is EIA's Form EIA-182 survey; the Henry Hub spot price's source is given as "Refinitiv, an LSEG business"; the
petroleum spot prices' page names no source. EIA's Copyrights and Reuse page says its data may be used and
distributed with an acknowledgment that includes the publication date, and that resources licensed to it by private
companies may be protected. Only EIA's monthly figures are kept here, never a daily quote.

REVISIONS. EIA says a first purchase price for the current month is preliminary and the month before may be revised.
A build over an earlier store records each month whose figure changed, the figure that was and the one that is.

WHAT IT IS NOT. The hub prices are prices at a hub, Cushing in Oklahoma and the Henry Hub in Louisiana: not what any
Texas lease's oil or gas sold for, with no basis differential, gravity or quality adjustment, transport or marketing
charge, tax or royalty in them. The first purchase price is a statewide average over every grade and lease, not any
one lease's price. Gas is priced by the million Btu and RRC reports gas by the mcf; this store converts neither to
the other. Reported production times any of these is a context figure, never revenue or profit.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import email.utils
import hashlib
import html
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402
import storeio                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "eia_prices")
OUT = os.path.join(ROOT, "data", "oil", "benchmark_prices.json")
VERSION = "eia-prices-1"
UA = "Mozilla/5.0 (ACRE AI; benchmark prices)"
_CA = "/root/.ccr/ca-bundle.crt"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DEFS_READ = "2026-11-11"
# what: EIA's own words for the series, from its definitions pages (eia.gov/dnav/.../TblDefs) as read on DEFS_READ.
# figures_from: where those pages say the figures come from.
SERIES: dict[str, dict[str, str]] = {
    "texas_first_purchase": {
        "title": "Texas Crude Oil First Purchase Price", "unit": "Dollars per Barrel", "first": "1977-07",
        "page": "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=F003048__3&f=M",
        "file": "texas_first_purchase.html",
        "what": ("EIA, of a first purchase: \"An equity (not custody) transaction involving an arms-length transfer of "
                 "ownership of crude oil associated with the physical removal of the crude oil from a property (lease) "
                 "for the first time.\" \"The reported cost is the actual amount paid by the purchaser, allowing for "
                 "any adjustments (deductions or premiums) passed on to the producer or royalty owner.\" And of the "
                 "price: it \"represents the average price at the lease (or wellhead) at which domestic crude oil is "
                 "purchased\""),
        "figures_from": "EIA's own survey: Form EIA-182, \"Domestic Crude Oil First Purchase Report\" (January 1983 to date)",
        "note": ("EIA: \"Values shown for the current month are preliminary. Values shown for the previous month may be "
                 "revised to account for late submissions and corrections.\""),
    },
    "wti": {
        "title": "Cushing, OK WTI Spot Price FOB", "unit": "Dollars per Barrel", "first": "1986-01",
        "page": "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=RWTC&f=M", "file": "wti.html",
        "what": ("EIA, of West Texas Intermediate (WTI - Cushing): \"A crude stream produced in Texas and southern "
                 "Oklahoma which serves as a reference or \"marker\" for pricing a number of other crude streams and which "
                 "is traded in the domestic spot market at Cushing, Oklahoma.\" And of a spot price: \"The price for a "
                 "one-time open market transaction for immediate delivery of a specific quantity of product at a specific "
                 "location\""),
        "figures_from": "not named on EIA's definitions page for petroleum spot prices",
        "note": "",
    },
    "henry_hub": {
        "title": "Henry Hub Natural Gas Spot Price", "unit": "Dollars per Million Btu", "first": "1997-01",
        "page": "https://www.eia.gov/dnav/ng/hist/rngwhhdM.htm", "file": "henry_hub.html",
        "what": "EIA: \"Prices are based on delivery at the Henry Hub in Louisiana.\"",
        "figures_from": "EIA's definitions page: \"Spot Price: Refinitiv, an LSEG business\"",
        "note": "",
    },
}
REUSE = ("EIA's Copyrights and Reuse page, read 2026-11-11: \"U.S. government publications are in the public domain and "
         "are not subject to copyright protection. You may use and/or distribute any of our data, files, databases, "
         "reports, graphs, charts, and other information products that are on our website\", with an acknowledgment that "
         "includes the publication date; it adds that resources \"contributed or licensed by private individuals, "
         "companies, or organizations\" may be protected by copyright")
ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.I | re.S)
CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.I | re.S)


def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str) -> tuple[bytes, str | None, bool]:
    """(body, the server's Last-Modified as an ISO date, whether a length was stated) under the network rule: a 403 or
    407 is refused at once."""
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120, context=_ctx()) as r:
                body = r.read()
                n = r.headers.get("Content-Length")
                lm = r.headers.get("Last-Modified")
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise netrule.Refused(f"{url}: refused ({e.code}), not retried") from e
            raise
        if n is not None and len(body) != int(n):
            raise ValueError(f"{len(body):,} bytes of the {int(n):,} stated")
        day = email.utils.parsedate_to_datetime(lm).date().isoformat() if lm else None
        return body, day, n is not None
    return netrule.retry(once, url)


def _text(cell: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", cell)).replace("\xa0", " ")).strip()


def _us_date(s: str, what: str) -> str:
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s.strip())
    if not m:
        raise SystemExit(f"REFUSING: {what}: not a date: {s!r}")
    return _dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()


def read_page(page: str, title: str, unit: str, first: str) -> dict[str, Any]:
    """The series a history page prints: {"months": {YYYY-MM: price}, "first", "latest", "released", "next_release"}.
    Stops, writing nothing, on a page that is not the table this builder reads."""
    head = f"{title} ({unit})"
    if _text(page).count(head) < 1:
        raise SystemExit(f"REFUSING: the page is not titled {head!r}")
    months: dict[str, float] = {}
    years: list[int] = []
    seen_head = False
    for row in ROW.findall(page):
        cells = [_text(c) for c in CELL.findall(row)]
        if cells == ["Year", *MONTHS]:
            if seen_head:
                raise SystemExit(f"REFUSING: {title}: two heading rows")
            seen_head = True
            continue
        if not seen_head or len(cells) != 13 or not re.fullmatch(r"(19|20)\d\d", cells[0]):
            if seen_head and cells and re.fullmatch(r"(19|20)\d\d", cells[0]):
                raise SystemExit(f"REFUSING: {title}: the row for {cells[0]} has {len(cells) - 1} months")
            continue
        y = int(cells[0])
        if years and y != years[-1] + 1:
            raise SystemExit(f"REFUSING: {title}: {y} follows {years[-1]}")
        years.append(y)
        for i, c in enumerate(cells[1:], 1):
            if c == "":
                continue
            if not re.fullmatch(r"-?\d{1,4}(\.\d{1,3})?", c):       # a price as printed; anything else stops the build
                raise SystemExit(f"REFUSING: {title}: {y}-{i:02d} is {c!r}")
            months[f"{y}-{i:02d}"] = float(c)
    if not seen_head or not months:
        raise SystemExit(f"REFUSING: {title}: no table of years and months")
    keys = sorted(months)
    if keys[0] != first:
        raise SystemExit(f"REFUSING: {title}: the series starts {keys[0]}, not {first}")
    y, m = int(keys[0][:4]), int(keys[0][5:])
    for k in keys:                                                   # one unbroken run: no month missing inside it
        if k != f"{y}-{m:02d}":
            raise SystemExit(f"REFUSING: {title}: {y}-{m:02d} has no price and {k} has")
        y, m = y + (m == 12), m % 12 + 1
    t = _text(page)
    rel = re.search(r"(?<!Next )Release Date:\s*(\d{1,2}/\d{1,2}/\d{4})", t)
    nxt = re.search(r"Next Release Date:\s*(\d{1,2}/\d{1,2}/\d{4})", t)
    if not rel:
        raise SystemExit(f"REFUSING: {title}: no release date on the page")
    released = _us_date(rel.group(1), f"{title}: the release date")
    if keys[-1] >= released[:7]:
        raise SystemExit(f"REFUSING: {title}: a price for {keys[-1]}, a month not over on the release date {released}")
    return {"months": months, "first": keys[0], "latest": keys[-1], "released": released,
            "next_release": _us_date(nxt.group(1), f"{title}: the next release date") if nxt else None}


def fetch(raw: str = RAW, log=print) -> None:
    """Each series' page as served, into raw, with a note. A page with no stated length is fetched twice."""
    os.makedirs(raw, exist_ok=True)
    for key, s in SERIES.items():
        body, modified, stated = _get(s["page"])
        got = read_page(body.decode("utf-8", "replace"), s["title"], s["unit"], s["first"])
        if not stated:
            again = read_page(_get(s["page"])[0].decode("utf-8", "replace"), s["title"], s["unit"], s["first"])
            if again != got:
                raise SystemExit(f"REFUSING: {key}: two fetches of the page disagree; nothing written")
        with open(os.path.join(raw, s["file"]), "wb") as fh:
            fh.write(body)
        storeio.write_json(os.path.join(raw, s["file"] + ".json"),
                           {"url": s["page"], "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                            "last_modified": modified, "length_stated": stated,
                            "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
                           indent=1, sort_keys=True)
        log(f"  {key}: {len(body):,} bytes, {got['first']} to {got['latest']}, released {got['released']}")


def build(raw: str = RAW, out: str = OUT, log=print) -> dict:
    series: dict[str, Any] = {}
    fetched = []
    before = (json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {})
    revised: dict[str, list] = {}
    for key, s in SERIES.items():
        p = os.path.join(raw, s["file"])
        if not os.path.exists(p) or not os.path.exists(p + ".json"):
            raise SystemExit(f"REFUSING: {p} is not held; run without --no-download")
        note = json.load(open(p + ".json", encoding="utf-8"))
        body = open(p, "rb").read()
        if hashlib.sha256(body).hexdigest() != note["sha256"]:
            raise SystemExit(f"REFUSING: {p} is not the page its note describes")
        got = read_page(body.decode("utf-8", "replace"), s["title"], s["unit"], s["first"])
        fetched.append(note["fetched"][:10])
        was = ((before.get("series") or {}).get(key) or {}).get("months") or {}
        changes = [[m, was[m], got["months"][m]] for m in sorted(was) if m in got["months"] and was[m] != got["months"][m]]
        gone = sorted(m for m in was if m not in got["months"])
        if gone:
            raise SystemExit(f"REFUSING: {key}: the page no longer has {gone[:3]}, months the store holds")
        if changes:
            revised[key] = changes
        series[key] = {"title": s["title"], "unit": s["unit"], "page": s["page"], "page_sha256": note["sha256"],
                       "page_last_modified": note.get("last_modified"), "released": got["released"],
                       "next_release": got["next_release"], "first": got["first"], "latest": got["latest"],
                       "what": s["what"], "figures_from": s["figures_from"], **({"note": s["note"]} if s["note"] else {}),
                       "months": {k: got["months"][k] for k in sorted(got["months"])}}
        log(f"  {key}: {len(got['months']):,} months, {got['first']} to {got['latest']}, {got['months'][got['latest']]} "
            f"{s['unit'].lower()} in {got['latest']}" + (f"; {len(changes)} months revised" if changes else ""))
    published = max(v["released"] for v in series.values())
    store = {
        "meta": {
            "version": VERSION, "built": _dt.date.today().isoformat(), "retrieved": max(fetched), "published": published,
            "source": "U.S. Energy Information Administration, its monthly history pages for the three series",
            "acknowledgement": (f"Source: U.S. Energy Information Administration "
                                f"({_dt.date.fromisoformat(published).strftime('%b %Y')})"),
            "reuse": REUSE, "definitions_read": DEFS_READ,
            "a_price": ("EIA's monthly figure for the series, as its history page prints it, in the series' own unit. A "
                        "month appears once it is over"),
            "revised_from_the_store_before": ({"its_release": (before.get("meta") or {}).get("published"), "months": revised}
                                              if revised else None),
            "is_not": ("what any lease's oil or gas sold for. The two hub prices are spot prices at Cushing, Oklahoma, and "
                       "the Henry Hub in Louisiana, with no basis differential, quality or gravity adjustment, transport or "
                       "marketing charge, tax or royalty in them; the first purchase price is a statewide average over every "
                       "grade and lease. Gas is priced by the million Btu and RRC reports it by the mcf; neither is "
                       "converted here. Production times any of these is context, never revenue or profit"),
        },
        "series": series,
    }
    storeio.write_json(out, store, indent=1, sort_keys=True)
    return store


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="rebuild from the pages already held")
    ap.add_argument("--raw", default=RAW)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    if not a.no_download:
        fetch(a.raw)
    build(a.raw, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
