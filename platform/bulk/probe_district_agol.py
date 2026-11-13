#!/usr/bin/env python3
"""What each groundwater authority publishes on ArcGIS Online, without login —
a search of the public item catalogue for every district by its own name, and
a read of the fields of every public feature service found, looking for a
water-level, production or permit record → data/water/district_agol_probe.json

    python3 platform/bulk/probe_district_agol.py [--district NAME] [--limit N]

WHY. Two districts' water-level networks and two subsidence districts' well
registers were found not on the districts' websites but on ArcGIS Online,
behind map applications the sites embed. The websites were crawled once for
documents; the catalogue had not been searched. This asks the public search
API for items whose title, tags or owner name the district, keeps the public
feature services and CSV items, reads each service's layer fields, and
classifies what the fields say the layer carries:

  WATER_LEVELS     a depth-to-water / water-level field, or year columns
  PRODUCTION       a pumped / production / metered-volume field
  PERMITS          a permit-number, permitted-volume or permittee field
  WELLS_ONLY       well points with construction fields and none of the above
  OTHER            boundaries, rainfall, reference layers

A classification is a reading of field NAMES: it says a layer may carry the
record, not that the record is complete, current or the district's own.
Nothing is downloaded beyond the layer description and one count. Items owned
by third parties (a county, a consultant, a student) are listed by the kind of
account they sit in, so they read as not the district's own publication. An
account's user name is never stored: it can be a person's name or e-mail
address. What is kept is whether the name carries the district's own words, and
the organisation (the domain) of a user name that is an e-mail address.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIRECTORY = os.path.join(ROOT, "data", "water", "gcd_directory.json")
OUT = os.path.join(ROOT, "data", "water", "district_agol_probe.json")
UA = "acre-ai water research (urllib; ArcGIS Online public catalogue)"
SEARCH = "https://www.arcgis.com/sharing/rest/search"
KEEP_TYPES = ("Feature Service", "Map Service", "CSV", "Image Service")
LEVEL = re.compile(r"(depth.?to.?water|water.?level|dtw[_\b\d]|static.?level|saturated|drawdown|^wl[_\d]|measur)", re.I)
YEARCOL = re.compile(r"^(?:dtw_?|wl_?|f)?(19|20)\d{2}$", re.I)
PROD = re.compile(r"(pump|produc|metered|withdraw|gallons|acre.?f|af_|usage|use_?\d{4}|reported)", re.I)
PERMIT = re.compile(r"(permit|allocat|authoriz|permittee|holder)", re.I)
WELL = re.compile(r"(well|depth|screen|casing|drill|aquifer|owner)", re.I)
SKIP_OWNERS = re.compile(r"(esri|twdb|tceq|usgs|txdot|tnris|txgio)", re.I)
EMAIL = re.compile(r"^[^@\s]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})(?:_\S*)?$")
STOP = ("groundwater", "conservation", "district", "water", "underground", "county", "authority", "river", "gcd", "uwcd")


def _get(url: str, params: dict | None = None, tries: int = 3) -> dict:
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    return {"error": str(last)[:200]}


def _short(d: dict) -> str:
    s = (d.get("overlay") or {}).get("short_name") or d["name"]
    return s


def district_words(d: dict) -> tuple[list[str], str]:
    """The district's distinctive words, and its short name without the GCD or UWCD, which an item's title, tags or
    owner must carry to be kept (a search for "Bee GCD" also finds bees, and "Mesa" finds Colorado)."""
    words = [w.lower() for w in re.sub(r"[^A-Za-z ]", " ", _short(d)).split() if len(w) > 3 and w.lower() not in STOP]
    phrase = re.sub(r"\s+", " ", re.sub(r"\b(GCD|UWCD|Groundwater Conservation District|Underground Water Conservation District)\b",
                                        "", _short(d), flags=re.I)).strip().lower()
    return words, phrase


def owner_fields(owner: str | None, words: list[str], phrase: str) -> dict:
    """Whose account an item sits in, without the account's user name, which can be a person's name or e-mail address:
    whether the name carries the district's own words, and the organisation (the domain) of a name that is an e-mail
    address."""
    o = (owner or "").lower()
    names = bool(o) and (any(w in o for w in words) if words else bool(phrase) and phrase in o)
    m = EMAIL.match(owner or "")
    org = m.group(1).lower() if m else None
    kind = ("an account whose name carries the district's" if names else f"an account at {org}" if org else "another account")
    return {"owner_names_the_district": names, "owner_organisation": org, "owner_kind": kind}


def _queries(d: dict) -> list[str]:
    name = d["name"]
    short = _short(d)
    # Unquoted: the catalogue's phrase search misses "Panhandle GCD Public Map" for "Panhandle GCD" in quotes.
    qs = [short]
    if short != name:
        qs.append(name)
    # The acronym the district itself tends to use, with the word that keeps it in the domain.
    acro = "".join(w[0] for w in re.sub(r"[^A-Za-z ]", " ", short).split() if w[0].isupper())
    if 3 <= len(acro) <= 6 and acro not in short.split():
        qs.append(f"{acro} groundwater")
    return qs


def classify(fields: list[str]) -> str:
    names = [f for f in fields]
    if any(LEVEL.search(f) for f in names) or sum(1 for f in names if YEARCOL.match(f)) >= 3:
        return "WATER_LEVELS"
    if any(PROD.search(f) for f in names):
        return "PRODUCTION"
    if any(PERMIT.search(f) for f in names):
        return "PERMITS"
    if sum(1 for f in names if WELL.search(f)) >= 2:
        return "WELLS_ONLY"
    return "OTHER"


def describe(item: dict) -> list[dict]:
    """Every layer of a service: name, geometry, count, fields, and the class the fields suggest."""
    url = item.get("url")
    out = []
    if item["type"] == "CSV":
        return [{"layer": None, "name": item["title"], "kind": "csv item", "class": "CSV_ITEM", "fields": []}]
    if not url:
        return out
    svc = _get(url, {"f": "json"})
    if "error" in svc:
        return [{"layer": None, "name": item["title"], "kind": "unreadable", "class": "UNREADABLE", "fields": [], "error": svc["error"]}]
    for lyr in (svc.get("layers") or []) + (svc.get("tables") or []):
        L = _get(f"{url}/{lyr['id']}", {"f": "json"})
        fields = [f["name"] for f in (L.get("fields") or [])]
        cnt = _get(f"{url}/{lyr['id']}/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count")
        out.append({"layer": lyr["id"], "name": L.get("name") or lyr.get("name"), "kind": L.get("geometryType") or "table",
                    "count": cnt, "fields": fields[:60], "class": classify(fields),
                    "last_edit": _dt.datetime.fromtimestamp((L.get("editingInfo") or {}).get("dataLastEditDate", 0) / 1000, _dt.timezone.utc).date().isoformat()
                    if (L.get("editingInfo") or {}).get("dataLastEditDate") else None})
        time.sleep(0.2)
    return out


TX = (-107.0, 25.6, -93.3, 36.7)  # west, south, east, north — an item whose extent misses Texas is not a Texas district's


def _in_texas(extent) -> bool | None:
    """None when the catalogue gives no extent (a CSV item, a table); False when the box misses Texas."""
    try:
        (w, s), (e, n) = extent
        return not (e < TX[0] or w > TX[2] or n < TX[1] or s > TX[3])
    except (TypeError, ValueError):
        return None


def probe(d: dict, pause: float, known: dict | None = None) -> dict:
    seen, items = set(), []
    for q in _queries(d):
        r = _get(SEARCH, {"q": q, "f": "json", "num": 50, "sortField": "modified", "sortOrder": "desc"})
        for it in r.get("results") or []:
            if it["id"] in seen or it.get("access") != "public" or it["type"] not in KEEP_TYPES:
                continue
            seen.add(it["id"])
            items.append({"id": it["id"], "title": it["title"], "type": it["type"], "owner": it.get("owner"), "url": it.get("url"),
                          "modified": _dt.datetime.fromtimestamp(it["modified"] / 1000, _dt.timezone.utc).date().isoformat() if it.get("modified") else None,
                          "tags": (it.get("tags") or [])[:8], "query": q, "in_texas": _in_texas(it.get("extent"))})
        time.sleep(pause)
    # Keep the items whose title or tags name the district (a search for "Bee GCD" also finds bees, and "Mesa" finds
    # Colorado): the district's distinctive words, or its whole short name where it has none; and the item's own extent
    # must touch Texas where the catalogue states one.
    words, phrase = district_words(d)
    kept = []
    for it in items:
        hay = (it["title"] + " " + " ".join(it["tags"]) + " " + (it["owner"] or "")).lower()
        named = any(w in hay for w in words) if words else (phrase and phrase in hay)
        if not named or it["in_texas"] is False:
            continue
        if SKIP_OWNERS.search(it["owner"] or ""):
            continue
        held_layers = (known or {}).get(it["id"])
        if held_layers:
            # A held description is reused, its class re-judged from the stored field names under the current rules.
            for L in held_layers:
                if L.get("fields"):
                    L["class"] = classify(L["fields"])
        it["layers"] = held_layers or describe(it)
        it.update(owner_fields(it.pop("owner"), words, phrase))       # the user name is matched on, never kept
        kept.append(it)
    classes = sorted({L["class"] for it in kept for L in it["layers"]})
    return {"district": d["name"], "queries": _queries(d), "items_seen": len(items), "items_kept": len(kept),
            "classes": classes, "items": kept, "read_on": _dt.date.today().isoformat()}


def main(argv=None) -> int:
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--district")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--pause", type=float, default=0.4)
    ap.add_argument("--out", default=OUT, help="write the store here (a scratch path while a run is in progress)")
    ap.add_argument("--redo", action="store_true", help="re-probe districts already probed today")
    a = ap.parse_args(argv)
    OUT = a.out
    with open(DIRECTORY, encoding="utf-8") as fh:
        ds = json.load(fh)["districts"]
    if a.district:
        ds = [d for d in ds if a.district.lower() in d["name"].lower()]
    if a.limit:
        ds = ds[:a.limit]
    held = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            held = {r["district"]: r for r in json.load(fh).get("districts") or []}
    today = _dt.date.today().isoformat()
    for i, d in enumerate(ds, 1):
        if not a.redo and (held.get(d["name"]) or {}).get("read_on") == today:
            continue  # resumable: a district probed today is not asked again
        known = {it["id"]: it["layers"] for r in held.values() for it in r.get("items") or [] if it.get("layers")}
        r = probe(d, a.pause, known)
        held[d["name"]] = r
        print(f"[{i}/{len(ds)}] {d['name'][:48]:<48} seen={r['items_seen']:<3} kept={r['items_kept']:<3} {','.join(r['classes'])}", flush=True)
        _write(held)
    _write(held)
    return 0


def _write(held: dict) -> None:
    from collections import Counter
    rows = sorted(held.values(), key=lambda r: r["district"])
    by = Counter(c for r in rows for c in r["classes"])
    doc = {"meta": {"version": "district-agol-probe-1", "built": _dt.date.today().isoformat(), "districts": len(rows),
                    "districts_with_a_kept_item": sum(1 for r in rows if r["items_kept"]),
                    "layer_classes": dict(sorted(by.items())),
                    "what_a_class_is": "a reading of field names on a public layer: it says the layer MAY carry that record, not that it is complete, "
                                       "current or the district's own; whose account an item sits in is listed, never its user name, so a "
                                       "third party's republication is visible as such",
                    "no_user_names": "an account's user name is not stored: it can be a person's name or e-mail address; each "
                                     "item keeps whether the name carries the district's own words and the domain of a user "
                                     "name that is an e-mail address",
                    "access": "the public search API and public service descriptions, read without login; one count per layer, no rows"},
           "districts": rows}
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, OUT)


if __name__ == "__main__":
    sys.exit(main())
