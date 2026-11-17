#!/usr/bin/env python3
"""The General Land Office's sealed-bid lease sales of state minerals: each tract's county, acres and high bid, from its
Tabulations of Bids → data/oil/glo_lease_bids.json.

    python3 platform/bulk/build_glo_lease_bids.py [--no-download]

WHAT. The School Land Board leases the minerals of state land (the Permanent School Fund's lands, and the bays, the Gulf
and riverbeds the state owns) by sealed bid, a few sales a year. The General Land Office's Past Bid Sales page links a
Tabulation of Bids for each sale: every tract offered that drew a bid, with its county and acres, and every bid, the high
one first with the lease number it was given (MF for oil and gas, GEL for geothermal: one, in El Paso County in 2022).
The page read on 2026-11-10 links ten, from 2019 to 2026-10-20. The
tabulation says it "is a preliminary listing of bids received ... and is not to be considered as an indication that all
high bids will be accepted or that awards will be made by the School Land Board."

HOW IT IS READ. The page is fetched twice and the two must agree on the tabulations it links; each PDF is kept as served
under data/water/raw/glo_lease_bids/ (git-ignored) beside a note of its URL, sha256 and dates. pdftotext -layout gives
each tract as a line opening "MGL # n" and ending with its county and acres, and then its bids. The county column spells
counties as the roster does while the legal descriptions print in capitals, so a county is matched as spelt: a name
glued to the comment before it ("DEPTHReeves") counts, two counties joined by "and" both count, and a last name the
column cut short counts only where one county begins so. A tract the column prints no acres for ("#######", an
overflowed cell in 2024) keeps its bid but no figure an acre. A tract placed in no county, or with no bid, or a
tabulation whose sale date is not one date, writes nothing.

KEPT. For each tract: the sale's date, its area number on the tabulation, its county or counties, its acres, how many
bids it drew, the high bid and that bid an acre, whether its description limits it to depths below a well already
drilled, whether it lies under a bay, a lake, the Gulf or a river rather than upland (read from its line and the
start of the next, unless the next is a bid's: a bidder's name is no tract's area), and whether its lease is
geothermal. NOT KEPT: the bidders, the
lease numbers and the legal descriptions (their surveys among them).

WHAT IT IS NOT. Preliminary high bids for state-owned minerals, not awards, not a royalty, and not what any parcel's
minerals would lease for; many state tracts are leased only below the depths of wells already drilled, and a few acres
inside a producing unit can draw a bid far above the acre rate of a whole section.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import email.utils
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402
from counties import ROSTER                                        # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "glo_lease_bids")
OUT = os.path.join(ROOT, "data", "oil", "glo_lease_bids.json")
VERSION = "glo-lease-bids-1"
PAGE = "https://www.glo.texas.gov/energy/resources/past-bid-sales"
UA = "Mozilla/5.0 (ACRE AI; lease sales)"
_CA = "/root/.ccr/ca-bundle.crt"
NAMES = sorted(ROSTER, key=len, reverse=True)
LINK = re.compile(r'href="([^"]*tabulation[^"]*\.pdf)"', re.I)
HEAD = re.compile(r"^\s*MGL\s*#\s*(\d+)\b(.*)$")
MONEY = re.compile(r"\$\s*([\d,]+\.\d\d)")
DATE = re.compile(r"TABULATION OF BIDS (?:MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY) ([A-Z]+ \d{1,2}, \d{4})")
TAIL = re.compile(r"(\d+(?:\.\d+)?|#{3,})\s*$")
# A tract under water is one whose type, printed first after its area number, names a bay, the Gulf, a lake, a river, a
# creek, a bayou, an island or the Laguna Madre; a surveyed tract is upland whatever its survey is called.
WATER = re.compile(r"\b(?:BAYS?|GULF|LAKES?|BAYOUS?|RIVERS?|CREEKS?|ISLANDS?|LAGUNA)\b", re.I)
UPLAND = re.compile(r"\s*(?:SURVEYED|PUBLIC SCHOOL LAND)\b", re.I)
# "LIMITED TO THE DEPTHS BELOW", "LIMITED TO DEPTHReeves" (glued to the county column): a depth limit, however printed
DEPTH = re.compile(r"DEPTH", re.I)
# A geothermal lease is numbered GEL (one, in El Paso County on 2022-11-02); the oil and gas leases are numbered MF
GEOTHERMAL = re.compile(r"\bGEL[\s‐-]?\d{3,}")


def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str) -> tuple[bytes, str | None]:
    """(body, the server's Last-Modified as an ISO date) under the network rule: a 403 or 407 is refused at once."""
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=180, context=_ctx()) as r:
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
        return body, day
    return netrule.retry(once, url)


def links(html: str) -> list[str]:
    """The tabulations the Past Bid Sales page links, as absolute URLs, in the page's order, each once."""
    out = []
    for h in LINK.findall(html):
        u = urllib.parse.urljoin(PAGE, h)
        if u not in out:
            out.append(u)
    return out


def _name(url: str) -> str:
    return urllib.parse.unquote(url.rsplit("/", 1)[1]).replace(" ", "_")


def fetch(raw: str = RAW) -> list[dict]:
    """Every tabulation the page links, written as served beside a note of its URL, sha256, server date and read date."""
    os.makedirs(raw, exist_ok=True)
    urls = netrule.agree(lambda: links(_get(PAGE)[0].decode("utf-8", "replace")), lambda x: x, PAGE)
    if len(urls) < 5:
        raise SystemExit(f"the Past Bid Sales page links {len(urls)} tabulations, not the ten or so it has; nothing is written")
    notes = []
    for u in urls:
        body, day = _get(u)
        if not body.startswith(b"%PDF"):
            raise SystemExit(f"{u} did not answer a PDF; nothing is written")
        name = _name(u)
        with open(os.path.join(raw, name + ".part"), "wb") as fh:
            fh.write(body)
        os.replace(os.path.join(raw, name + ".part"), os.path.join(raw, name))
        note = {"name": name, "url": u, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                "last_modified": day, "retrieved": _dt.date.today().isoformat()}
        with open(os.path.join(raw, name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(note, fh, indent=1)
        notes.append(note)
    with open(os.path.join(raw, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"page": PAGE, "files": [n["name"] for n in notes]}, fh, indent=1)
    return notes


def held(raw: str = RAW) -> list[tuple[bytes, dict]]:
    """The tabulations the last fetch kept, each checked against its note."""
    p = os.path.join(raw, "index.json")
    if not os.path.exists(p):
        raise SystemExit(f"no tabulations are held under {os.path.relpath(raw, ROOT)}; run without --no-download")
    out = []
    for name in json.load(open(p, encoding="utf-8"))["files"]:
        with open(os.path.join(raw, name), "rb") as fh:
            body = fh.read()
        note = json.load(open(os.path.join(raw, name + ".json"), encoding="utf-8"))
        if hashlib.sha256(body).hexdigest() != note.get("sha256"):
            raise SystemExit(f"{name} is not the file its note records; nothing is written")
        out.append((body, note))
    return out


def text_of(pdf: bytes) -> str:
    r = subprocess.run(["pdftotext", "-layout", "-", "-"], input=pdf, capture_output=True, check=True)
    return r.stdout.decode("utf-8", errors="replace")


def counties_in(s: str) -> tuple[list[str], str | None]:
    """The counties the county column names, from the text before a tract's acres. The column spells them as the roster
    does, in capitals and small letters, while the legal descriptions print in capitals, so names are matched as spelt
    (one glued to the comment before it still counts). Only the run of names at the end, joined by "and", "&" or commas,
    is taken; a last name the column cut short counts where only one county begins so (six letters or more)."""
    s2 = re.sub(r",?\s*TX\s*$", "", s.rstrip())
    found: list[tuple[int, int, str]] = []
    for c in NAMES:
        for m in re.finditer(r"(?<![a-z])" + re.escape(c) + r"(?![a-z])", s2):
            if not any(m.start() < e and s0 < m.end() for s0, e, _ in found):
                found.append((m.start(), m.end(), c))
    found.sort()
    tail: list[tuple[int, int, str]] = []
    for st, en, c in reversed(found):
        gap = s2[en:(tail[0][0] if tail else len(s2))]
        if re.fullmatch(r"\s*(?:,|and|an|&)?\s*", gap):
            tail.insert(0, (st, en, c))
        else:
            break
    out = list(dict.fromkeys(c for _, _, c in tail))
    if out:
        return out, None
    m = re.search(r"([A-Z][a-z]{5,})$", s2)
    if m:
        cut = [c for c in NAMES if c.startswith(m.group(1)) and c != m.group(1)]
        if len(cut) == 1:
            return cut, "a name the column cut short"
    return [], None


def _place(line: str):
    m = TAIL.search(line)
    if not m:
        return None
    acres = None if m.group(1).startswith("#") else float(m.group(1))
    cs, how = counties_in(line[:m.start()])
    return (cs, acres, how) if cs else None


def parse(text: str, name: str = "the tabulation") -> dict:
    """One tabulation: its sale date and its tracts, each with what the store keeps."""
    days = set(DATE.findall(" ".join(text.split())))
    if len(days) != 1:
        raise SystemExit(f"{name}: its sale date is {sorted(days) or 'not found'}, not one date; nothing is written")
    day = _dt.datetime.strptime(next(iter(days)).title(), "%B %d, %Y").date().isoformat()
    lines = text.splitlines()
    tracts: list[dict] = []
    cur: dict | None = None
    for i, line in enumerate(lines):
        m = HEAD.match(line)
        if m:
            p, how = _place(line), None
            if p is None:                         # the tabulation wraps the county and acres onto the next line
                for nxt in lines[i + 1:i + 3]:
                    if nxt.strip() and not MONEY.search(nxt):
                        p = _place(nxt)
                        how = "the next line"
                        break
            if p is None:
                raise SystemExit(f"{name}: tract {m.group(1)} is placed in no county; nothing is written")
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            kind = m.group(2) + " " + ("" if MONEY.search(nxt) else nxt[:40])
            cur = {"sale": day, "area": int(m.group(1)), "counties": p[0], "acres": p[1],
                   "placed": p[2] or how or "its line", "bids": [], "text": line,
                   "water": bool(WATER.search(kind)) and not UPLAND.match(m.group(2)), "geothermal": False}
            tracts.append(cur)
            continue
        if cur is not None:
            amounts = MONEY.findall(line)
            if amounts:
                cur["bids"] += [float(x.replace(",", "")) for x in amounts]
                cur["geothermal"] = cur["geothermal"] or bool(GEOTHERMAL.search(line))
            elif not cur["bids"]:
                cur["text"] += " " + line
    out = []
    for t in tracts:
        if not t["bids"]:
            raise SystemExit(f"{name}: tract {t['area']} shows no bid; nothing is written")
        hi = max(t["bids"])
        out.append({"sale": t["sale"], "area": t["area"], "counties": t["counties"], "acres": t["acres"],
                    "bids": len(t["bids"]), "high_usd": hi,
                    "usd_per_acre": round(hi / t["acres"], 2) if t["acres"] else None,
                    "depth_limited": bool(DEPTH.search(t["text"])),
                    "water": t["water"], "geothermal": t["geothermal"],
                    "placed": t["placed"]})
    return {"sale": day, "tracts": out}


def build(raw: str = RAW, do_download: bool = True, out: str = OUT) -> dict:
    notes = fetch(raw) if do_download else None
    files = held(raw)
    sales, tracts, meta_files = [], [], []
    for body, note in files:
        s = parse(text_of(body), note["name"])
        sales.append({"date": s["sale"], "file": note["name"], "tracts": len(s["tracts"])})
        tracts += s["tracts"]
        meta_files.append({k: note[k] for k in ("name", "url", "sha256", "bytes", "last_modified")} | {"sale": s["sale"]})
    dates = [s["date"] for s in sales]
    if len(set(dates)) != len(dates):
        raise SystemExit(f"two tabulations give one sale date ({sorted(dates)}); nothing is written")
    sales.sort(key=lambda s: s["date"])
    tracts.sort(key=lambda t: (t["sale"], t["area"]))
    by: dict[str, int] = {}
    for t in tracts:
        for c in t["counties"]:
            by[c] = by.get(c, 0) + 1
    retrieved = min(n["retrieved"] for _, n in files)
    meta = {
        "version": VERSION,
        "source": "Texas General Land Office, Past Bid Sales: the School Land Board's sealed-bid lease sales of state "
                  "minerals, a Tabulation of Bids for each",
        "page": PAGE, "files": meta_files, "retrieved": retrieved, "built": _dt.date.today().isoformat(),
        "published": sales[-1]["date"], "sales": len(sales), "tracts": len(tracts),
        "by_county": dict(sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))),
        "kept": "each tract's sale date, area number, county or counties, acres, number of bids, high bid and that bid an "
                "acre, whether it is limited to depths below a well already drilled, and whether it lies under water",
        "not_kept": "the bidders, the lease numbers and the legal descriptions, their surveys among them",
        "the_tabulation_says": "a preliminary listing of bids received ... not to be considrered as an indication that all "
                               "high bids will be accepted or that awards will be made by the School Land Board",
        "is_not": "preliminary high bids for state-owned minerals: not awards, not a royalty, and not what any parcel's "
                  "minerals would lease for",
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".part", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "sales": sales, "tracts": tracts}, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(out + ".part", out)
    return {"meta": meta, "sales": sales, "tracts": tracts, "fetched": bool(notes)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the tabulations already held")
    a = ap.parse_args(argv)
    r = build(do_download=not a.no_download)
    m = r["meta"]
    print(f"{m['sales']} sales, {m['tracts']} tracts in {len(m['by_county'])} counties, the latest on {m['published']} → "
          f"{os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
