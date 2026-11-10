"""The directory of Texas groundwater authorities, from TWDB's own district
pages — every district's website, its enabling and amending legislation, and
every management plan TWDB holds, with the approval dates TWDB records.

Source: the three "Groundwater Conservation District Information" pages the
TWDB publishes at /groundwater/conservation_districts/gcdinfo1-3.asp (A-G,
H-N, O-Z and Subsidence Districts). Each district is one accordion block
carrying a District Website link, a Legislation list and a Management Plans
list. The last page also carries an "Other Districts" heading for the three
authorities that are not groundwater conservation districts — the Edwards
Aquifer Authority and the two subsidence districts.

What this is for: rules research has to start at the district's own site, and
nothing in the parcel data holds one — the GCD overlay's GCD_HOME_1 column was
empty for all 101 features of TWDB's 2019 file (TCEQ's layer, read since
2026-11-06, fills most of it, and is not checked here). This store supplies the entry point, the enabling
act and the management-plan history so the rules backlog can name a document
to read for every authority in the state.

What this is NOT: a rule. Nothing here states a production limit, a spacing
distance, a permit threshold or a fee. A management plan is not the district's
rules, and TWDB's page is a directory, not a rules compilation. Values enter
data/water/district_rules.yaml only after the district's own rule text is read.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html
import json
import os
import re
from urllib.parse import urljoin as _urljoin
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio
from build_gcd_counties import norm as _gc_norm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "gcd_directory.json")
OVERLAY = os.path.join(ROOT, "data", "overlays", "gcd.geojson")
GCD_COUNTIES = os.path.join(ROOT, "data", "water", "gcd_counties.json")
COUNTIES_NOTE = ("`overlay.counties` is gcd_counties.json's verdict for the district: the counties its own mapped "
                 "boundary covers where the overlap reaches 0.5% of the district's area, or 5 km2 where the district's "
                 "enabling law or TCEQ's own county count leaves room for the county (build_gcd_counties.py), the "
                 "touches under that floor and the edges set aside listed as boundary_slivers. It is a boundary fact, "
                 "not a statement about where the district's rules apply.")
BASE = "https://www.twdb.texas.gov"
PAGES = {"A-G": "/groundwater/conservation_districts/gcdinfo1.asp",
         "H-N": "/groundwater/conservation_districts/gcdinfo2.asp",
         "O-Z and Subsidence Districts": "/groundwater/conservation_districts/gcdinfo3.asp"}
VERSION = "gcd-directory-1"
OTHER = "Other Districts"


def _text(frag: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", frag))).strip()


def _abs(u: str) -> str:
    """Absolutise a link from one of TWDB's district pages.

    A leading slash is not the only relative form TWDB uses. San Patricio
    County GCD's four newest management plans are linked as
    "../docs/GCD/spcgcd/...", and storing that verbatim produced a URL nothing
    could fetch — the plan reader raised MissingSchema on it and reported the
    district as unfetchable when the file was there all along. The three
    district pages share one directory, so joining against it resolves every
    relative form TWDB writes, and an absolute URL passes through untouched.
    """
    u = html.unescape(u.strip())
    if not u or u.startswith(("http://", "https://", "mailto:", "#")):
        return u
    return _urljoin(BASE + PAGES["A-G"], u)


def _links(frag: str) -> list[tuple[str, str]]:
    return [(_abs(u), _text(n)) for u, n in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', frag, re.S)]


def _sub_group(content: str, label: str) -> str:
    """The items under a `class="sub-group"` heading whose text starts with label.

    MOST BLOCKS NEST THEIR ITEMS IN A <ul>; STERLING'S DOES NOT. TWDB's own page
    writes Sterling County UWCD's Management Plans as bare <li> items directly
    under the sub-group heading, with no inner list at all, and an earlier
    version of this function required the <ul>. It found nothing, and the
    district came out with an empty plan list while TWDB was listing seven plans
    including a 2023 one approved on 08/07/2023. A malformed block in the source
    is not the same as an absent one, and the difference was invisible: nothing
    failed, the count was simply zero.

    So the span is taken from the heading to the NEXT sub-group heading or the
    end of the block, and the inner <ul> is used when there is one. Both shapes
    then read the same, and neither can silently return nothing.
    """
    for m in re.finditer(r'<li class="sub-group">\s*([^<]*)(.*?)'
                         r'(?=<li class="sub-group">|\Z)', content, re.S):
        if not m.group(1).strip().lower().startswith(label.lower()):
            continue
        span = m.group(2)
        inner = re.search(r"<ul>(.*?)</ul>", span, re.S)
        return inner.group(1) if inner else span
    return ""


def _items(frag: str) -> list[str]:
    return re.findall(r"<li[^>]*>(.*?)</li>", frag, re.S)


def parse_page(text: str, page: str) -> list[dict]:
    """One dict per accordion block, in page order, `other` set after the heading."""
    out, other = [], False
    for m in re.finditer(r'<h2[^>]*>(.*?)</h2>|<div class="accordion--title">(.*?)</div>\s*'
                         r'<div class="accordion--content">(.*?)</div>', text, re.S):
        if m.group(1) is not None:
            if _text(m.group(1)).lower().startswith(OTHER.lower()):
                other = True
            continue
        name, content = _text(m.group(2)), m.group(3)
        site = [u for u, n in _links(content) if n.lower().startswith("district website")]
        contact = [u for u, n in _links(content) if n.lower().startswith("contact information")]
        fm = re.search(r"\(\s*formerly\s+([^)]+)\)", _text(content), re.I)
        formerly = [fm.group(1).strip()] if fm else []
        laws = []
        for li in _items(_sub_group(content, "Legislation")):
            t = _text(li)
            if not t:
                continue
            ls = _links(li)
            laws.append({"citation": t, "url": ls[0][0] if ls else ""})
        plans = []
        for li in _items(_sub_group(content, "Management Plan")):
            t = _text(li)
            if not t:
                continue
            ls = _links(li)
            y = re.match(r"(\d{4})\s*Plan", t)
            d = re.search(r"Date (Approved|Due):\s*([\d/]+)", t)
            plans.append({"year": int(y.group(1)) if y else None,
                          "state": (d.group(1).lower() if d else "unstated"),
                          "date": d.group(2) if d else "",
                          "url": ls[0][0] if ls else "",
                          "text": t})
        out.append({"name": name, "formerly": formerly[0].strip("()") if formerly else "",
                    "website": site[0] if site else "", "contact_list": contact[0] if contact else "",
                    "kind": "other groundwater authority" if other else "groundwater conservation district",
                    "legislation": laws, "management_plans": plans,
                    "twdb_page": BASE + PAGES[page], "twdb_page_group": page})
    return out


def _norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    s = re.sub(r"\bground water\b", "groundwater", s)
    for long, short in (("underground water conservation district", "uwcd"),
                        ("groundwater conservation district", "gcd"),
                        ("water conservation district", "wcd"),
                        ("conservation district", "cd"),
                        ("subsidence district", "sd"),
                        ("groundwater district", "gwd"),
                        ("authority", "auth"), ("county", "co"), ("number", "no"),
                        ("and", ""), ("the", "")):
        s = s.replace(long, short)
    return re.sub(r"\s+", "", s)


def _tokens(s: str) -> frozenset:
    drop = {"county", "conservation", "district", "the", "and", "of", "no", "number", "water"}
    return frozenset(t for t in re.sub(r"[^a-z0-9]", " ", (s or "").lower()).split() if t and t not in drop)


def _subset_match(name: str, candidates: dict) -> dict | None:
    """One candidate whose distinctive words nest inside this name's, or the reverse.

    TWDB writes "Harris-Galveston Subsidence District" where the boundary file
    writes "Harris-Galveston Coastal Subsidence District". A nesting of the
    distinctive words with a single candidate is a defensible identification;
    two candidates nesting equally well is not, and is left unmatched.
    """
    mine = _tokens(name)
    if len(mine) < 2:
        return None
    hits = [v for k, v in candidates.items() if mine and (_tokens(k) <= mine or mine <= _tokens(k)) and len(_tokens(k)) >= 2]
    uniq = {id(h): h for h in hits}
    return next(iter(uniq.values())) if len(uniq) == 1 else None


def _overlay() -> list[dict]:
    if not os.path.exists(OVERLAY):
        return []
    with open(OVERLAY, encoding="utf-8") as fh:
        return json.load(fh)["features"]


def _counties_by_verdict(path: str | None = None) -> dict:
    """district (its legal name normalised as build_gcd_counties.norm does) → the counties gcd_counties.json counts.

    A district's counties are decided once, in build_gcd_counties.py: its own mapped boundary intersected with the
    county lines, a county counted where the overlap reaches 0.5% of the district's area or 5 km2, every touch under
    that floor kept apart as a sliver. This directory used to intersect again with a floor of about a tenth of a square
    mile, which an edge digitised twice clears easily: on 2026-11-10 it held 515 district-county pairs where the rule
    holds 223, Upper Trinity GCD in nine counties its boundary only grazes. So the directory takes the verdict, and the
    touches the verdict rejects are its boundary_slivers.
    """
    path = path or GCD_COUNTIES
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        ds = json.load(fh).get("districts") or {}
    return {k: {"counties": sorted(v.get("counties") or []), "boundary_slivers": sorted(v.get("slivers_rejected") or [])}
            for k, v in ds.items()}


def build(pages: dict | None = None, out_path: str = OUT) -> dict:
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "acre-ai water research (python-requests)"
    districts: list[dict] = []
    fetched = {}
    for group, path in (pages or PAGES).items():
        r = s.get(BASE + path, timeout=90)
        r.raise_for_status()
        fetched[group] = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        got = parse_page(r.text, group)
        if not got:
            raise RuntimeError(f"{path}: no district blocks parsed — the page's markup has moved")
        districts += got
        print(f"  {group}: {len(got)} districts", flush=True)

    feats = _overlay()
    by_norm, by_name = {}, {}
    for f in feats:
        p = f["properties"]
        # the row's names, and any it had on the file the layer replaced (build_gcd_overlay.py's FORMER_NAMES), so a
        # TWDB page still printing an earlier name finds its district; a SUCCEEDS name never does
        for k in (p.get("SHORTNAM"), p.get("DISTNAME"), *(p.get("FORMER_NAMES") or [])):
            if k:
                by_norm.setdefault(_norm(k), p)
                by_name.setdefault(k, p)
    cover = _counties_by_verdict()
    matched = set()
    for d in districts:
        p = (by_norm.get(_norm(d["name"])) or by_norm.get(_norm(d["formerly"]))
             or _subset_match(d["name"], by_name) or _subset_match(d["formerly"], by_name))
        if p:
            matched.add(p["SHORTNAM"])
            c = cover.get(_gc_norm(p.get("DISTNAME") or ""))
            if c is None:
                raise RuntimeError(f"gcd_counties.json has no verdict for {p.get('DISTNAME')!r}: rebuild it from the same "
                                   "overlay (build_gcd_counties.py) before the directory; nothing is written")
            d["overlay"] = {"short_name": p["SHORTNAM"], "legal_name": p.get("DISTNAME"),
                            "gwpacode": p.get("GWPACODE"), "district_number": p.get("DIST_NUM"),
                            "tceq_registry": p.get("TCEQ_REGIS"), "enabling_act": p.get("ENABLACT"),
                            "established": p.get("EST_DATE"), "square_miles": round(p.get("SQMILES") or 0, 1),
                            "counties": c.get("counties", []), "boundary_slivers": c.get("boundary_slivers", [])}
            if isinstance(p.get("SUCCEEDS"), dict):
                d["overlay"]["succeeds"] = p["SUCCEEDS"]
        else:
            d["overlay"] = None
    unmapped = sorted({f["properties"]["SHORTNAM"] for f in feats} - matched)

    rules_path = os.path.join(ROOT, "data", "water", "district_rules.yaml")
    rules: dict = {}
    if os.path.exists(rules_path):
        import yaml
        rules = (yaml.safe_load(open(rules_path, encoding="utf-8")) or {}).get("districts") or {}
    rule_norm = {_norm(k): k for k in rules}
    for d in districts:
        key = rule_norm.get(_norm(d["name"])) or rule_norm.get(_norm((d.get("overlay") or {}).get("short_name") or ""))
        d["rules_status"] = (rules[key].get("status") if key else "NOT_RESEARCHED")
        d["rules_key"] = key or ""
        _predecessor(d, rules, rule_norm)

    districts.sort(key=lambda d: (d["kind"] != "groundwater conservation district", d["name"]))
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(),
            "source": "Texas Water Development Board — Groundwater Conservation District Information",
            "source_urls": {g: BASE + p for g, p in (pages or PAGES).items()}, "fetched": fetched,
            "districts": len(districts),
            "conservation_districts": sum(1 for d in districts if d["kind"] == "groundwater conservation district"),
            "other_authorities": sum(1 for d in districts if d["kind"] != "groundwater conservation district"),
            "with_website": sum(1 for d in districts if d["website"]),
            "matched_to_overlay": len(matched),
            "overlay_features": len(feats),
            "overlay_unmatched": unmapped,
            "rules_held": sum(1 for d in districts
                              if d["rules_status"] not in ("NOT_RESEARCHED", "SOURCE_INCOMPLETE")),
            "rules_source_incomplete": sum(1 for d in districts
                                           if d["rules_status"] == "SOURCE_INCOMPLETE"),
            "counties_note": COUNTIES_NOTE,
            "note": ("A directory, not a rules compilation. Websites, enabling acts and management plans only; no "
                     "production limit, spacing distance, permit threshold or fee is stated here. A management plan is "
                     "not a district's rules.")}
    storeio.write_json(out_path, {"meta": meta, "districts": districts}, indent=1, sort_keys=True)
    print(f"→ {out_path}: {meta['districts']} authorities "
          f"({meta['conservation_districts']} GCDs + {meta['other_authorities']} other), "
          f"{meta['with_website']} with a website, {meta['matched_to_overlay']}/{meta['overlay_features']} matched to the "
          f"boundary overlay, rules held for {meta['rules_held']}")
    if unmapped:
        print(f"  overlay features with no TWDB page entry: {', '.join(unmapped)}")
    return meta


def _predecessor(d: dict, rules: dict, rule_norm: dict) -> None:
    """A district an enabling act created in place of another (the overlay's SUCCEEDS, build_gcd_overlay.py) keeps
    the rules read under the dissolved district's name as its PREDECESSOR'S: predecessor_rules_key and its status,
    beside a rules_status of its own that stays NOT_RESEARCHED until the successor's own rules are read. The rule is
    held, and not by an authority that no longer exists."""
    d.pop("predecessor_rules_key", None)
    d.pop("predecessor_rules_status", None)
    sc = (d.get("overlay") or {}).get("succeeds")
    if d.get("rules_key") or not isinstance(sc, dict):
        return
    for n in sc.get("names") or []:
        k = rule_norm.get(_norm(n))
        if k:
            d["predecessor_rules_key"], d["predecessor_rules_status"] = k, rules[k].get("status")
            return


def restamp(out_path: str = OUT) -> dict:
    """Re-read district_rules.yaml and refresh only rules_status / rules_key.

    The full build fetches TWDB's own pages. Encoding a district's rules changes
    nothing on TWDB's side, so rebuilding over the network to pick up a status
    is wasted traffic — and skipping it leaves the directory, and every document
    generated from it, reporting a district as NOT_RESEARCHED after its rules
    have been read. That silent staleness is what this exists to remove: it
    touches the two rules fields and the count derived from them, and leaves
    every fetched fact exactly as the last build left it.
    """
    import yaml
    with open(out_path, encoding="utf-8") as fh:
        doc = json.load(fh)
    rules = (yaml.safe_load(open(os.path.join(ROOT, "data", "water", "district_rules.yaml"),
                                 encoding="utf-8")) or {}).get("districts") or {}
    rule_norm = {_norm(k): k for k in rules}
    moved = []
    for d in doc["districts"]:
        key = (rule_norm.get(_norm(d["name"]))
               or rule_norm.get(_norm((d.get("overlay") or {}).get("short_name") or "")))
        was = d.get("rules_status")
        now = rules[key].get("status") if key else "NOT_RESEARCHED"
        if now != was:
            moved.append(f"{d['name']}: {was} → {now}")
        d["rules_status"], d["rules_key"] = now, key or ""
        _predecessor(d, rules, rule_norm)
    # SOURCE_INCOMPLETE means a document was read and could not answer the
    # question. Counting it as held would inflate coverage with a district whose
    # rules nobody has actually got hold of.
    _open = {"NOT_RESEARCHED", "SOURCE_INCOMPLETE"}
    doc["meta"]["rules_held"] = sum(1 for d in doc["districts"] if d["rules_status"] not in _open)
    doc["meta"]["rules_source_incomplete"] = sum(1 for d in doc["districts"]
                                                 if d["rules_status"] == "SOURCE_INCOMPLETE")
    doc["meta"]["rules_restamped"] = _dt.date.today().isoformat()
    # A rule encoded under a name the directory does not carry would otherwise
    # be silently held by nobody.
    used = ({d["rules_key"] for d in doc["districts"] if d["rules_key"]}
            | {d["predecessor_rules_key"] for d in doc["districts"] if d.get("predecessor_rules_key")})
    orphans = sorted(set(rules) - used)
    doc["meta"]["rules_matching_no_authority"] = orphans
    storeio.write_json(out_path, doc, indent=1, sort_keys=True)
    print(f"→ {out_path}: rules held for {doc['meta']['rules_held']} of {len(doc['districts'])} authorities"
          + (f" ({doc['meta']['rules_source_incomplete']} read but incomplete)"
             if doc["meta"]["rules_source_incomplete"] else "")
          + (f", {len(moved)} changed" if moved else ", none changed"))
    for m in moved:
        print(f"    {m}")
    if orphans:
        print(f"  encoded under a name no authority carries: {', '.join(orphans)}")
    return doc["meta"]


def recount(out_path: str = OUT, verdict: str | None = None) -> dict:
    """Refresh only overlay.counties and overlay.boundary_slivers from gcd_counties.json, fetching nothing.

    The counties are the boundary file's, not TWDB's pages', so a change to the rule or to the boundaries needs no
    network; every other fact stays as the last build left it. Refuses when an authority matched to the overlay has no
    verdict, which means gcd_counties.json was built from another overlay.
    """
    with open(out_path, encoding="utf-8") as fh:
        doc = json.load(fh)
    cover = _counties_by_verdict(verdict)
    if not cover:
        raise SystemExit(f"{verdict or os.path.relpath(GCD_COUNTIES, ROOT)} is missing or empty; nothing is written")
    moved, pairs_before, pairs_after = [], 0, 0
    for d in doc["districts"]:
        o = d.get("overlay")
        if not o:
            continue
        c = cover.get(_gc_norm(o.get("legal_name") or ""))
        if c is None:
            raise SystemExit(f"gcd_counties.json has no verdict for {o.get('legal_name')!r}; nothing is written")
        was = list(o.get("counties") or [])
        pairs_before += len(was)
        pairs_after += len(c["counties"])
        if was != c["counties"]:
            moved.append(f"{d['name']}: {', '.join(sorted(set(was) - set(c['counties']))) or '-'} out"
                         + (f", {', '.join(sorted(set(c['counties']) - set(was)))} in" if set(c["counties"]) - set(was) else ""))
        o["counties"], o["boundary_slivers"] = c["counties"], c["boundary_slivers"]
    doc["meta"]["counties_note"] = COUNTIES_NOTE
    doc["meta"]["counties_recounted"] = _dt.date.today().isoformat()
    storeio.write_json(out_path, doc, indent=1, sort_keys=True)
    print(f"→ {out_path}: district-county pairs {pairs_before} → {pairs_after}; {len(moved)} authorities changed")
    for m in moved:
        print(f"    {m}")
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--restamp", action="store_true",
                    help="refresh rules_status from district_rules.yaml without fetching anything")
    ap.add_argument("--recount", action="store_true",
                    help="refresh each authority's counties from gcd_counties.json without fetching anything")
    a = ap.parse_args(argv)
    if a.build:
        build()
    elif a.restamp:
        restamp()
    elif a.recount:
        recount()
    else:
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
