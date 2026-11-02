#!/usr/bin/env python3
"""
deeds_history — the recorded ownership history a parcel can support from the
evidence on hand: the district's deed references (cad_local/<County>.deeds.json)
and the county clerk's index rows retrieved for them
(cad_local/<County>.instruments.json), read against the clerk's own instrument
type vocabulary (data/deeds/instrument_types.yaml).
    python3 platform/etl/deeds_history.py --county Harris
    python3 platform/etl/deeds_history.py --all
Writes cad_local/<County>.ownership.json, one record per parcel key:
    refs            how many CAD-reported references the district printed for the parcel
    refs_dated      how many carry a readable date
    linked          clerk index rows matched to the parcel, each with its evidence:
                    {file_no, file_date, type_code, class, match: "instrument_number", corroboration:
                     "legal:subdivision+block" | "legal:none-on-file" | "legal:disagrees", confidence}
    unlinked        CAD references with no clerk row retrieved yet (a count and the ids)
    events          the ownership events the LINKED rows support, oldest first:
                    {date, kind, file_no, type_code, support}
                    kind is transfer (a conveyance-class instrument), transfer_candidate (a deed-family
                    code the clerk also uses for non-conveyances), probate_claim, or encumbrance
                    (deed of trust, lien) — an encumbrance is listed for the record and is NEVER a transfer
    conveyances     how many `transfer` events the parcel carries
    reservations    passages of a read document that reserve minerals, convey water rights, or grant
                    easements or leases, with their page reference — only where a document was read
                    (none yet: images are not retrieved); never inferred
    history_note    the sentence the site line reads: what is supported, what is not
Rules that never bend:
    a match is made by the county-scoped instrument number the district printed
      and the clerk indexed, never by a name, an address or an acreage; the
      legal description on the clerk's row corroborates or contradicts it and
      the contradiction is kept
    a deed of trust, a lien, a release, an assignment, an easement or a lease
      creates no ownership event
    nothing here claims complete title, clear title or verified current
      ownership; a chain with a missing link says so
Party names on the clerk's rows stay under private keys in the instruments
store and are counted here, never copied.
"""
from __future__ import annotations
import argparse, glob, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                   # noqa: E402
from deeds_refs import iso_date                                # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
TYPES = os.path.join(ROOT, "data", "deeds", "instrument_types.yaml")
VERSION = "deeds-history-1"
TRANSFER = {"conveyance": "transfer", "conveyance_unsure": "transfer_candidate", "probate": "probate_claim",
            "deed_of_trust": "encumbrance", "lien": "encumbrance", "release": "release", "assignment": "assignment",
            "easement": "easement", "lease": "lease", "restriction": "restriction", "other": "other"}


def instrument_types(county: str) -> dict:
    import yaml
    try:
        with open(TYPES, encoding="utf-8") as fh:
            d = yaml.safe_load(fh) or {}
    except OSError:
        return {}
    return d.get(county.lower().replace(" ", "_"), {}) or {}


def classify_type(county: str, code: str | None, table: dict | None = None) -> tuple[str, str]:
    """(class, kind) for a clerk's type code; unknown codes are `other`
    and say so, never a transfer."""
    table = table if table is not None else instrument_types(county)
    c = (code or "").strip().upper()
    ent = table.get(c)
    if not ent:
        return ("unlisted", "other")
    cls = ent.get("class", "other")
    return (cls, TRANSFER.get(cls, "other"))


# ---------------------------------------------------------------- legal corroboration
_STOP = {"ADDITION", "ADDN", "SUBDIVISION", "SUB", "SEC", "SECTION", "BLK", "BLOCK", "LT", "LOT", "LTS", "TR", "TRACT", "ABST", "ABSTRACT", "OF", "THE", "AND"}
_BLOCK = re.compile(r"\b(?:BLK|BLOCK)\s*([A-Z0-9-]+)")
_LOT = re.compile(r"\b(?:LTS?|LOTS?)\s*([A-Z0-9-]+)")


def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", (s or "").upper()).strip()


def _tokens(s: str) -> set:
    return {t for t in _norm(s).split() if t not in _STOP and len(t) > 1}


def corroborate(parcel_legal: str | None, row_legal: dict | None) -> tuple[str, list]:
    """How the clerk's legal-description fields sit against the district's
    legal text for the parcel: which fields agree, or that they disagree, or
    that nothing was on file to compare. Words only; no match is made here.
    A subdivision agrees when the clerk's name reads inside the district's
    text (HCAD prints "S S B B ADDITION" letter by letter, as the clerk does)
    or shares two real words with it; a block or lot agrees when the
    district's text names the same one after BLK/BLOCK or LT/LOT, and
    disagrees when it names a different one; a text that names no block or
    lot compares neither."""
    if not parcel_legal:
        return "legal:none-on-file", []
    if not row_legal:
        return "legal:row-has-none", []
    pn = _norm(parcel_legal); pt = _tokens(parcel_legal)
    agree, disagree = [], []
    for field, val in row_legal.items():
        vals = val if isinstance(val, list) else [val]
        for v in vals:
            vn = _norm(str(v))
            if not vn:
                continue
            name = field.replace("lbl", "").lower()
            if field in ("SubDivAdd", "Abstract", "Survey", "Section", "Unit", "Tract", "Reserve", "Misc", "Desc"):
                if (len(vn) >= 3 and vn in pn) or len(_tokens(vn) & pt) >= 2 or (len(_tokens(vn) & pt) == 1 and len(_tokens(vn)) == 1):
                    agree.append(name)
            elif field in ("Block", "Lot"):
                found = (_BLOCK if field == "Block" else _LOT).findall(pn)
                if not found:
                    continue
                if vn in found:
                    agree.append(name)
                else:
                    disagree.append(name)
    if disagree:
        return "legal:disagrees", sorted(set(disagree))
    if agree:
        return "legal:" + "+".join(sorted(set(agree))), []
    return "legal:no-common-term", []


# ---------------------------------------------------------------- build
def build(county: str, cad_dir: str = CAD) -> dict:
    refs_path = os.path.join(cad_dir, f"{county}.deeds.json")
    if not os.path.exists(refs_path):
        return {"status": "no_refs", "why": f"{county}.deeds.json is not on disk (deeds_refs first)"}
    refs, _ = cadio.read(refs_path)
    rmeta = refs.pop("_meta", {})
    inst_path = os.path.join(cad_dir, f"{county}.instruments.json")
    inst: dict = {}
    if os.path.exists(inst_path):
        inst, _ = cadio.read(inst_path)
        inst.pop("_meta", None)
    table = instrument_types(county)
    out: dict = {}
    c = {"parcels": 0, "parcels_with_refs": 0, "refs": 0, "linked_rows": 0, "parcels_linked": 0, "parcels_with_transfer": 0,
         "parcels_with_multiple_transfers": 0, "events_by_kind": {}, "corroboration": {}, "instruments_matched": 0, "instruments_held": len(inst)}
    for key, rec in refs.items():
        if key.startswith("~"):
            continue
        c["parcels"] += 1
        rlist = rec.get("refs") or []
        if not rlist:
            continue
        c["parcels_with_refs"] += 1
        c["refs"] += len(rlist)
        legal = rec.get("_legal")
        linked, unlinked, events = [], [], []
        for r in rlist:
            inst_no = r.get("instrument")
            row = inst.get(inst_no) if inst_no else None
            if row and row.get("found"):
                cls, kind = classify_type(county, row.get("type_code"), table)
                corr, dis = corroborate(legal, row.get("_legal"))
                conf = ("high" if corr.startswith("legal:") and corr not in ("legal:none-on-file", "legal:row-has-none", "legal:disagrees", "legal:no-common-term") and not dis
                        else "conflict" if corr == "legal:disagrees" or dis else "id-only")
                fd, _ = iso_date(row.get("file_date_raw") or "")
                link = {"file_no": row.get("file_no"), "file_date": fd, "file_date_raw": row.get("file_date_raw"), "type_code": row.get("type_code"),
                        "class": cls, "match": "instrument_number", "corroboration": corr, "confidence": conf,
                        "parties": {"grantors": len(row.get("_grantors") or []), "grantees": len(row.get("_grantees") or [])},
                        "cad_date": r.get("date"), "cad_date_kind": r.get("date_kind")}
                if dis:
                    link["disagrees_on"] = dis
                linked.append(link)
                c["corroboration"][corr] = c["corroboration"].get(corr, 0) + 1
                c["linked_rows"] += 1
                support = "clerk index row by instrument number" + (", legal description corroborates" if conf == "high" else ", legal description not corroborated" if conf == "id-only" else ", LEGAL DESCRIPTION DISAGREES")
                events.append({"date": fd or r.get("date"), "kind": kind, "file_no": row.get("file_no"), "type_code": row.get("type_code"), "class": cls, "support": support, "confidence": conf})
                c["events_by_kind"][kind] = c["events_by_kind"].get(kind, 0) + 1
            else:
                unlinked.append(inst_no or r.get("id_raw") or (f"vol {r.get('book')} pg {r.get('page')}" if r.get("book") else "no identifier"))
        events.sort(key=lambda e: e.get("date") or "")
        transfers = [e for e in events if e["kind"] == "transfer" and e["confidence"] != "conflict"]
        if linked:
            c["parcels_linked"] += 1
        if transfers:
            c["parcels_with_transfer"] += 1
        if len(transfers) > 1:
            c["parcels_with_multiple_transfers"] += 1
        note = history_note(len(rlist), sum(1 for r in rlist if r.get("date")), linked, events, transfers, rmeta)
        out[key] = {"refs": len(rlist), "refs_dated": sum(1 for r in rlist if r.get("date")), "linked": linked,
                    "unlinked": {"count": len(unlinked), "ids": unlinked[:12]}, "events": events, "conveyances": len(transfers),
                    "reservations": [], "history_note": note}
    c["instruments_matched"] = sum(1 for v in out.values() for l in v["linked"])
    meta = dict(c, county=county, version=VERSION, built=time.strftime("%Y-%m-%d"), refs_source=rmeta.get("source"), refs_retrieved=rmeta.get("retrieved"),
                instruments_source=(inst and next(iter(inst.values())).get("source")) or None,
                status_word="recorded ownership events supported by clerk index rows matched by instrument number; CAD references otherwise; no document read, no title claimed",
                licence="derived from public records; party names are counted, never copied")
    out["_meta"] = meta
    dest = os.path.join(cad_dir, f"{county}.ownership.json")
    cadio.write(dest, out, None)
    cadio.compress(dest)
    return {"status": "ok", **{k: c[k] for k in ("parcels", "parcels_with_refs", "refs", "linked_rows", "parcels_linked", "parcels_with_transfer", "parcels_with_multiple_transfers")},
            "events_by_kind": c["events_by_kind"], "corroboration": c["corroboration"], "bytes": os.path.getsize(dest)}


def history_note(n_refs: int, n_dated: int, linked: list, events: list, transfers: list, rmeta: dict) -> str:
    src = rmeta.get("format") or "the district"
    if not linked:
        return (f"{n_refs} CAD-reported deed reference{'s' if n_refs != 1 else ''} from {src}, none yet checked against the county clerk's index; "
                f"no recorded transfer is asserted")
    bits = [f"{len(linked)} of {n_refs} CAD-reported references matched to the clerk's index by instrument number"]
    if transfers:
        bits.append(f"{len(transfers)} recorded conveyance{'s' if len(transfers) != 1 else ''} supported ({', '.join(e['date'] or '?' for e in transfers)})")
    enc = [e for e in events if e["kind"] == "encumbrance"]
    if enc:
        bits.append(f"{len(enc)} deed-of-trust/lien instrument{'s' if len(enc) != 1 else ''} on the record — not a transfer")
    cand = [e for e in events if e["kind"] == "transfer_candidate"]
    if cand:
        bits.append(f"{len(cand)} deed-family instrument{'s' if len(cand) != 1 else ''} whose class the type code does not settle")
    conf = [e for e in events if e["confidence"] == "conflict"]
    if conf:
        bits.append(f"{len(conf)} row{'s' if len(conf) != 1 else ''} whose legal description disagrees with the parcel's — kept, not counted")
    if len(linked) < n_refs:
        bits.append(f"{n_refs - len(linked)} reference{'s' if n_refs - len(linked) != 1 else ''} unchecked")
    bits.append("no document image read; nothing here is a title opinion or a statement of current ownership")
    return "; ".join(bits)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    counties = [a.county] if a.county else [os.path.basename(p)[:-len(".deeds.json")] for p in sorted(glob.glob(os.path.join(CAD, "*.deeds.json")))] if a.all else []
    if not counties:
        ap.error("--county or --all")
    for c in counties:
        r = build(c)
        print(c, json.dumps(r, sort_keys=True)[:500], flush=True)


if __name__ == "__main__":
    main()
