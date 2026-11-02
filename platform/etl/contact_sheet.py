#!/usr/bin/env python3
"""
Turn scored parcels into an outreach list, grouped by OWNER rather than parcel.

    cd platform
    python3 etl/contact_sheet.py --county Burnet --min-acres 500
    python3 etl/contact_sheet.py --county Burnet --min-acres 100 --max-acres 500 --top 40

Why grouped by owner: the parcel ranking hides the thing that decides how you
spend a week. In Burnet's 500+ acre set, one LLC holds three of the top four
tracts (2,893 acres) and another holds two (2,354). Ranked by parcel that reads
as five conversations; ranked by owner it is two.

WHAT THIS DELIBERATELY EXCLUDES

  PUBLIC OWNERS. Federal, state, county, city, school district, river
  authority. Not for sale at any price, and they ranked well because the engine
  scores dirt, not availability. This is the gate the engine does not have.
  SENSITIVE CONDUCT. Probate, heirship, tax delinquency route to the conduct
  queue and never appear in a ranked buy list. Enforced upstream in landscore;
  re-checked here so a change there cannot leak into an outreach file.

WHAT IT IS NOT: a "for sale" list. Nothing in the engine knows what is on the
market -- that is the MLS gap in ENGINE.md section B. These are the owners worth
asking, not owners who are selling.

LICENSE: the output carries raw owner names and mailing addresses. Where those
came from a licensed source the file inherits those terms, is written outside
the repo by default, and is stamped with the license in a header comment. It is
for the licensee's own use -- do not forward it. See docs/data-licensing.md.
"""

from __future__ import annotations
import os, sys, csv, json, re, argparse

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

# Public ownership, by name. Deliberately conservative: a false positive drops a
# real candidate, so patterns must be unambiguous. Bare "US"/"USA" is NOT here --
# it matched "US TRINITY SMITHWICK", a private partnership.
#
# Defined in landspec now, where the PUBLICLY_OWNED gate uses it. Imported
# rather than re-declared: two copies of this pattern would drift, and the two
# places that consult it -- "do not score this" and "do not write to this" --
# must agree about who is a government.
from landspec import PUBLIC_OWNER                        # noqa: E402,F401


def _cad_load(path):
    """County files may be gzipped at rest (platform/bulk/cadio); sniff, never assume."""
    import importlib.util as _ilu, os as _os
    _spec = _ilu.spec_from_file_location(
        "cadio", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "bulk", "cadio.py"))
    _m = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_m)
    return _m.load(path)

# Owner names that are a county's way of saying "we don't have one". Grouping on
# these invents a landowner: Burnet's 86 'MULTIPLE OWNERS' parcels and 1,018
# blank ones would otherwise merge into two fictional holders, and 'MULTIPLE
# OWNERS' alone would have appeared in this sheet holding 4,076 acres.
PLACEHOLDER_OWNER = re.compile(
    r"^\s*(MULTIPLE OWNERS?|UNKNOWN|NONE|N/?A|TBD|VARIOUS|UNDETERMINED|OWNER|"
    r"NOT AVAILABLE|SEE (DEED|NOTE|FILE))\s*$", re.I)

ENTITY_SUFFIX = [
    (re.compile(r"\bL\.?L\.?C\.?\b", re.I), "LLC"),
    (re.compile(r"\bL\.?P\.?\b|LIMITED PARTNERSHIP", re.I), "LP"),
    (re.compile(r"\bINC\b|INCORPORATED|\bCORP\b", re.I), "CORP"),
    (re.compile(r"\bTRUST\b|\bTR\b|TRUSTEE", re.I), "TRUST"),
    (re.compile(r"\bLTD\b|\bCO\b|COMPANY|PARTNERS|HOLDINGS|PROPERTIES|RANCH(ES)?\b",
                re.I), "COMPANY"),
    (re.compile(r"\bCHURCH\b|MINISTRIES|FOUNDATION|ASSOCIATION|\bASSN\b", re.I), "NONPROFIT"),
]


def owner_kind(name: str | None) -> str:
    """Entity type, because the contact path differs. For an LP you want the
    general partner; for an LLC the registered agent or a manager; for an
    individual you are writing to a household, which reads differently."""
    if not name:
        return "UNKNOWN"
    for rx, label in ENTITY_SUFFIX:
        if rx.search(name):
            return label
    return "INDIVIDUAL"


def normalize_owner(name: str | None) -> str:
    """Group key. Collapses whitespace, punctuation and case so 'BAR 9.9, L.P.'
    and 'BAR 9.9 LP' land together. Deliberately does NOT try to merge
    differently-named affiliates — guessing that two LLCs share a principal is
    exactly the kind of inference that should be a human's call."""
    if not name:
        return ""
    return re.sub(r"[^A-Z0-9 ]", "", str(name).upper()).strip()


def load_raw(raw_path: str) -> dict:
    """The source export keyed by every identifier a record can be found under.

    Lives here rather than inside build() because skiptrace reads the same
    export for the same reason -- the mailing address is in the export and not
    in the converted county file -- and a second copy of this loop would
    eventually disagree with this one about which key a parcel answers to.
    """
    raw: dict = {}
    if not raw_path:
        return raw
    with open(raw_path) as fh:
        for f in json.load(fh).get("features", []):
            p = f.get("properties") or {}
            for k in (p.get("parcelnumb"), p.get("ll_uuid")):
                if k and str(k).strip() and str(k) not in raw:
                    raw[str(k)] = p
    return raw


def mail_parts(props: dict) -> dict:
    """The mailing address in its components. The joined string below is for
    reading; a matcher needs the ZIP and the city on their own, and splitting
    the joined form back apart would invent structure the export already has."""
    z = str(props.get("mail_zip") or "").strip()
    return {"street": str(props.get("mailadd") or "").strip(),
            "city": str(props.get("mail_city") or "").strip(),
            "state": str(props.get("mail_state2") or "").strip().upper(),
            "zip5": z[:5] if z[:5].isdigit() else ""}


def mailing(props: dict) -> str:
    parts = [props.get("mailadd"), props.get("mail_city"),
             " ".join(x for x in (props.get("mail_state2"), props.get("mail_zip")) if x)]
    return ", ".join(str(p).strip() for p in parts if p)


FIELDS = ["rank", "owner", "kind", "parcels", "total_acres", "best_score", "band",
          "largest_parcel_acres", "mailing_address", "out_of_state", "held_years",
          "situs_sample", "apns", "flags"]


def build(county: str, min_acres: float, max_acres: float | None, top: int,
          strategy: str, cad_dir: str, raw_path: str | None) -> tuple[list[dict], dict]:
    from load_cad_local import record_to_row, COLUMNS
    from landfeeds import load_live
    import score_to_db as s2d

    spec = load_live(os.path.join(cad_dir, "..", "county_rules.yaml"))
    data = _cad_load(os.path.join(cad_dir, f"{county}.json"))   # plain or gzipped at rest
    lic = data.get("_license", "public_record")

    # Mailing addresses live in the source export, not the converted file, so
    # they are read from the raw export when one is supplied.
    raw = load_raw(raw_path) if raw_path else {}

    drops: dict = {"public owner": 0, "conduct quarantine": 0, "gate": 0, "no score": 0}
    groups: dict = {}
    for apn, rec in data.items():
        if not isinstance(rec, dict):
            continue
        acres = rec.get("parcel.gross_acres") or 0
        if acres < min_acres or (max_acres and acres > max_acres):
            continue
        owner = rec.get("_owner")
        if owner and PUBLIC_OWNER.search(str(owner)):
            drops["public owner"] += 1
            continue
        row = dict(zip(COLUMNS, record_to_row(county, apn, rec)))
        if row["lon"] is None:
            continue
        sc = s2d.score_row(spec, row, strategy)
        if sc.get("conduct") == "SENSITIVE":
            drops["conduct quarantine"] += 1
            continue
        if not sc.get("gates_passed"):
            drops["gate"] += 1
            continue
        if sc.get("score") is None:
            drops["no score"] += 1
            continue

        # A placeholder or blank name identifies nothing, so each such parcel
        # stands alone under a key of its own. Better a row saying "owner not
        # named in the county record, check the deed" than a phantom holder.
        if not owner or PLACEHOLDER_OWNER.match(str(owner)):
            key = f"__unnamed__{apn}"
            owner = f"(owner not named in county record — APN {apn})"
        else:
            key = normalize_owner(owner)
        g = groups.setdefault(key, {"owner": owner, "parcels": [], "best": -1.0,
                                    "band": None, "acres": 0.0, "largest": 0.0})
        g["parcels"].append(apn)
        g["acres"] += acres
        g["largest"] = max(g["largest"], acres)
        if sc["score"] > g["best"]:
            g["best"] = sc["score"]
            g["band"] = (sc["band_lo"], sc["band_hi"])
            g["rec"], g["apn"] = rec, apn

    out = []
    for g in sorted(groups.values(), key=lambda x: -x["best"])[:top]:
        rec, apn = g["rec"], g["apn"]
        props = raw.get(apn) or raw.get(str(apn).split("#")[0]) or {}
        oos = rec.get("ownership.owner_out_of_state")
        flags = []
        if not props.get("mailadd"):
            flags.append("no mailing address")
        if owner_kind(g["owner"]) in ("LP", "LLC"):
            flags.append("find GP/registered agent")
        if owner_kind(g["owner"]) == "INDIVIDUAL":
            flags.append("household, not a business")
        if str(g["owner"]).startswith("(owner not named"):
            flags.append("pull the deed at the county clerk")
        out.append({
            "rank": len(out) + 1,
            "owner": g["owner"],
            "kind": owner_kind(g["owner"]),
            "parcels": len(g["parcels"]),
            "total_acres": round(g["acres"]),
            "best_score": round(g["best"], 1),
            "band": f"{g['band'][0]:.0f}-{g['band'][1]:.0f}" if g["band"][0] is not None else "",
            "largest_parcel_acres": round(g["largest"]),
            "mailing_address": mailing(props),
            "out_of_state": "" if oos is None else ("YES" if oos else "no"),
            "held_years": rec.get("ownership.tenure_years") or "",
            "situs_sample": props.get("address") or "",
            "apns": " ".join(g["parcels"][:8]),
            "flags": "; ".join(flags),
        })
    return out, {"drops": drops, "license": lic, "groups": len(groups)}


def main():
    ap = argparse.ArgumentParser(description="Owner-grouped outreach sheet from scored parcels.")
    ap.add_argument("--county", required=True)
    ap.add_argument("--min-acres", type=float, default=0)
    ap.add_argument("--max-acres", type=float)
    ap.add_argument("--top", type=int, default=25, help="number of OWNERS (not parcels)")
    ap.add_argument("--strategy", default="develop_and_sell_lots")
    ap.add_argument("--raw", help="the source Regrid export, for mailing addresses")
    ap.add_argument("--cad-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    ap.add_argument("--out", help="CSV path (default: ./contacts/<county>_contacts.csv, gitignored)")
    args = ap.parse_args()

    cad_dir = os.path.abspath(args.cad_dir)
    rows, meta = build(args.county, args.min_acres, args.max_acres, args.top,
                       args.strategy, cad_dir, args.raw)
    if not rows:
        sys.exit("no owners matched — check the acreage filter and that the county is loaded")

    out = os.path.abspath(args.out or os.path.join(
        os.path.dirname(__file__), "..", "..", "contacts", f"{args.county}_contacts.csv"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="") as fh:
        fh.write(f"# Acre-AI outreach sheet — {args.county} County, "
                 f"{args.min_acres:g}+ acres, ranked by best parcel score\n")
        fh.write(f"# SOURCE LICENSE: {meta['license']} — "
                 f"for the licensee's own use; do not forward. docs/data-licensing.md\n")
        fh.write("# NOT a for-sale list. These are owners worth asking, not owners who are selling.\n")
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    print(f"{len(rows)} owners -> {out}")
    print(f"  {meta['groups']:,} distinct owners matched the filter")
    print(f"  excluded: " + ", ".join(f"{k} x{v}" for k, v in meta["drops"].items() if v))
    if meta["license"] != "public_record":
        print(f"  LICENSED ({meta['license']}): contains raw owner values — "
              f"do not send this file to a third party.")
    multi = [r for r in rows if r["parcels"] > 1]
    if multi:
        print("\n  owners holding more than one tract (one call, several parcels):")
        for r in multi[:6]:
            print(f"    {r['owner'][:34]:<34} {r['parcels']:>2} parcels  {r['total_acres']:>7,} ac")


if __name__ == "__main__":
    main()
