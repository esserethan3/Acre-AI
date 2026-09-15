#!/usr/bin/env python3
"""
match — connecting a county's tax records to ACRE parcels.

THE GOVERNING RULE: A FALSE MATCH IS WORSE THAN A MISSED ONE. An unmatched
record costs a lead. A wrong match tells a user that the owner of a tract owes
money they do not owe, on a page that looks authoritative. So every level
below an identifier match must be UNAMBIGUOUS to attach at all — a key that
resolves to two parcels attaches to neither — and owner-name evidence never
attaches on its own at any confidence, because a landowner holds many parcels
and the name says nothing about which one carries the debt.

The levels, strongest first:

  1  account   the normalised account equals the parcel's apn             EXACT
  2  crosswalk a county-specific id map (CAD account <-> collector account) EXACT/HIGH
  3  legal     normalised legal description, unique within the county      HIGH
  4  situs     normalised situs address, unique within the county          MEDIUM
  5  owner+    owner name AND (situs or legal) agreeing                    LOW  (never auto-attaches)
  6  spatial   a mappable coordinate inside a parcel                       reserved; not implemented,
                                                                          because no source read so far
                                                                          publishes a coordinate

Matching is a hash join over dictionaries built once per county, not a scan
per record: 18,000 records against 703,258 parcels is O(n+m), and the nested
loop that shape invites is 12 billion comparisons.
"""
from __future__ import annotations
import os
import re
from collections import defaultdict

import normalize as N
import schema as S

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INDEX_DIR = os.path.join(ROOT, "cad_local", "index")
CROSSWALK_DIR = os.path.join(ROOT, "data", "tax_delinquency", "crosswalks")
# A crosswalk BUILT FROM THE PARCEL INDEX enumerates StratMap-derived apns and
# is therefore licensed-derived data, which never enters git. Those live under
# cad_local and are searched first. The repo directory stays for the other kind
# — a mapping a county itself publishes — which is ours to commit.
DERIVED_CROSSWALK_DIR = os.path.join(ROOT, "cad_local", "crosswalks")

# What each method is worth. A method absent here cannot attach at all.
METHOD_CONFIDENCE = {
    "account": S.MATCH_EXACT,
    # The district's prop_id read out of the collector's account by a measured
    # county rule (Freestone: MVBA writes 46729000001 for prop_id 46729). The
    # rule is measured, not stated by the county, so HIGH — as Denton's
    # completed keys are.
    "account_rule": S.MATCH_HIGH,
    "crosswalk": S.MATCH_EXACT,
    "legal": S.MATCH_HIGH,
    "situs": S.MATCH_MEDIUM,
    "owner_plus": S.MATCH_LOW,
}


class ParcelKeys:
    """The county's parcels indexed by every key a tax record might carry.

    A key that resolves to MORE THAN ONE parcel is dropped from the index
    entirely rather than resolving to the first. Two tracts sharing a situs
    address (a split, a duplex, a mobile-home park) must not silently hand
    one tract's debt to the other, and "ambiguous" is a reportable outcome
    that "first hit wins" would hide.
    """

    def __init__(self, county: str):
        self.county = county
        self.by_account: dict = {}
        self.by_legal: dict = {}
        self.by_situs: dict = {}
        self.ambiguous: dict = defaultdict(set)
        self.parcel_count = 0

    @classmethod
    def from_index(cls, county: str, index_dir: str = INDEX_DIR):
        """Build from the statewide parquet index.

        The index carries apn and county and NOT owner, situs or legal — those
        were never written to it, by the same rule that keeps them out of
        memos. So levels 3-5 can only be built where a county-local crosswalk
        supplies them; the index alone supports level 1.
        """
        import duckdb
        path = os.path.join(index_dir, f"{county}.parquet")
        self = cls(county)
        if not os.path.exists(path):
            return self
        con = duckdb.connect()
        rows = con.execute(f"select apn from read_parquet(?) where apn is not null", [path]).fetchall()
        self.parcel_count = len(rows)
        for (apn,) in rows:
            k = N.normalize_account(apn, county)
            if k is None:
                continue
            if k in self.by_account and self.by_account[k] != apn:
                self.ambiguous["account"].add(k)
                self.by_account.pop(k, None)
            elif k not in self.ambiguous["account"]:
                self.by_account[k] = apn
        return self

    def add_text_keys(self, apn: str, *, legal: str | None = None, situs: str | None = None) -> None:
        for value, table, kind in ((legal, self.by_legal, "legal"), (situs, self.by_situs, "situs")):
            k = N.normalize_text(value)
            if not k:
                continue
            if k in table and table[k] != apn:
                self.ambiguous[kind].add(k)
                table.pop(k, None)
            elif k not in self.ambiguous[kind]:
                table[k] = apn


class Crosswalk(dict):
    """A crosswalk and the strength of the evidence that built it.

    NOT EVERY CROSSWALK IS EXACT. Ector's is: the appraisal district publishes
    the collector's account and the parcel's GIS id in the same row, so the two
    identifiers are STATED to be the same property. Bell's is not: BellCAD's
    export carries no parcel key at all, and the join runs through a legal
    description that names one account on one side and one parcel on the other.
    That is the same evidence as match level 3, and level 3 is HIGH.

    Both attach — the product behaves identically — but a summary that says
    EXACT is making a claim about where the join came from, and for a
    text-matched county that claim would be false.
    """

    def __init__(self, mapping=None, confidence: str = S.MATCH_EXACT, real_accounts=None,
                 *, defines_roll_reach: bool = True, method: str | None = None, confidence_by_key=None):
        super().__init__(mapping or {})
        self.confidence = confidence if confidence in S.MATCH_LEVELS else S.MATCH_EXACT
        # ONE FILE, TWO STRENGTHS. Denton's master roll writes some geo ids in
        # full and cuts most at 25 characters; a full key is the county's own
        # statement (EXACT) and a completed one is a measured rule (HIGH). A
        # crosswalk may therefore carry a per-key strength, and confidence_of()
        # answers for one key. Keys not listed take the crosswalk's own.
        self.confidence_by_key = {k: v for k, v in (confidence_by_key or {}).items() if v in S.MATCH_LEVELS}
        # The county's master roll, where the crosswalk's builder read one: the
        # accounts it calls REAL property. None where no builder says so.
        self.real_accounts = frozenset(real_accounts) if real_accounts else None
        # Whether this crosswalk is the set of parcels the county's delinquent
        # ROLL could have named. True for a bridge the roll itself runs through
        # (Tarrant, Ector, Bell, Kendall); False for one built from the
        # district's roll export to resolve a sale list's prop_ids in a county
        # whose roll, if any, keys on the apn — that crosswalk must not narrow
        # the roll's "checked" stamps (delinquency_bulk.checkable).
        self.defines_roll_reach = bool(defines_roll_reach)
        self.method = method

    def confidence_of(self, account) -> str:
        """The strength of this crosswalk's statement about one account."""
        return self.confidence_by_key.get(account, self.confidence)


def load_crosswalk(county: str, directory: str = CROSSWALK_DIR) -> Crosswalk:
    """A county's collector-account -> CAD-account map, when one has been
    established. Empty where none exists — never a guess."""
    import json
    for d in (DERIVED_CROSSWALK_DIR, directory):
        path = os.path.join(d, f"{county}.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
            return Crosswalk(doc.get("map") or {}, doc.get("confidence") or S.MATCH_EXACT,
                             real_accounts=doc.get("real_accounts"),
                             defines_roll_reach=doc.get("defines_roll_reach", True), method=doc.get("method"),
                             confidence_by_key=doc.get("map_confidence"))
    return Crosswalk()


def split_by_master(records: list, crosswalk, county: str) -> tuple[list, list]:
    """Where the crosswalk carries the county's master roll, a record whose
    account that roll does not call real property is EXCLUDED before matching
    and returned in the second list, so it is counted and never reported as an
    unmatched parcel. Tarrant's Rec.DAT names 1.86 million personal, mineral
    and VIT accounts that could never name a parcel; a match rate that counts
    them as unmatched reads 27.7% where the real-property figure is the one
    the gate should judge. Without a master roll every record is kept."""
    real = getattr(crosswalk, "real_accounts", None)
    if not real:
        return records, []
    keep, out = [], []
    for r in records:
        acct = r.normalized_account_number or N.normalize_account(r.source_account_number, county)
        if acct and (acct in crosswalk or acct in real):
            keep.append(r)
        else:
            out.append(r)
    return keep, out


def account_forms(acct) -> list:
    """A listing's account as printed and, for a number, without its leading
    zeros: Marion's sale list pads the prop_id to seven digits (0019082 for
    the district's 19082). Nothing else — a dashed or dotted id is left as
    written, and the crosswalk carries the district's other spellings."""
    s = str(acct or "").strip().upper()
    if not s:
        return []
    out = [s]
    m = re.match(r"^([A-Z]*)0*(\d+)$", s)
    if m:
        short = f"{m.group(1)}{int(m.group(2))}"
        if short != s:
            out.append(short)
    return out


def crosswalk_hit(crosswalk, acct) -> tuple:
    """(key, apn) for a listing account the crosswalk answers, trying the
    account as printed and then without its leading zeros. Two spellings
    naming DIFFERENT parcels is not an answer — (None, None), like a key the
    crosswalk does not hold."""
    if not acct or not crosswalk:
        return None, None
    hits = {}
    for k in account_forms(acct):
        if k in crosswalk:
            hits.setdefault(crosswalk[k], k)
    if len(hits) != 1:
        return None, None
    (apn, key), = hits.items()
    return key, apn


def match_records(records: list, keys: ParcelKeys, *, crosswalk: dict | None = None,
                  attach_below_high: bool = False, crosswalk_only: bool = False) -> dict:
    """Attach records to parcels. Mutates parcel_id / match_method /
    match_confidence on each record and returns the match report.

    `attach_below_high` is off by default: MEDIUM (situs) and LOW (owner)
    evidence is RECORDED on the record but parcel_id is left unset, so a
    person can review the candidates without the product asserting them.
    Turning it on is a deliberate act, per county, after the county's address
    quality has been looked at.
    """
    crosswalk = crosswalk or {}
    report = {"records": len(records), "parcels_in_county": keys.parcel_count,
              "by_method": defaultdict(int), "by_confidence": defaultdict(int),
              "ambiguous": 0, "unmatched": 0, "attached": 0}

    cw_conf = getattr(crosswalk, "confidence", S.MATCH_EXACT)

    for r in records:
        apn = method = None
        acct = r.normalized_account_number or N.normalize_account(r.source_account_number, keys.county)

        # A COUNTY WHOSE ACCOUNT IS NOT A PARCEL KEY AT ALL.
        #
        # Bell's collector writes a PACS prop_id (453860); ACRE's Bell apn is
        # the appraisal district's 10-digit geo id (0382801010). They are
        # different identifier systems, so any equality between them is a
        # coincidence of digits — and 144 of Bell's 8,307 real-property
        # accounts do coincidentally equal an apn. Left to the ordinary rules
        # those 144 attached at level 1 and were labelled EXACT: 144 parcels
        # told they owe somebody else's money, with the strongest confidence
        # this layer can print.
        #
        # So a county may declare that identifier evidence comes only from its
        # crosswalk. It is a claim about the county's identifier systems, made
        # in its config with its measurement behind it, not a threshold.
        cw_key = None
        if crosswalk_only:
            cw_key, cw_apn = crosswalk_hit(crosswalk, acct)
            if cw_key:
                cw = N.normalize_account(cw_apn, keys.county)
                if cw and cw in keys.by_account:
                    apn, method = keys.by_account[cw], "crosswalk"
        elif acct and acct in keys.by_account:
            apn, method = keys.by_account[acct], "account"
        else:
            cw_key, cw_apn = crosswalk_hit(crosswalk, acct)
            if cw_key:
                cw = N.normalize_account(cw_apn, keys.county)
                if cw and cw in keys.by_account:
                    apn, method = keys.by_account[cw], "crosswalk"
        if apn is None and r.source_property_id and not crosswalk_only:
            pid = N.normalize_account(r.source_property_id, keys.county)
            if pid and pid in keys.by_account:
                apn, method = keys.by_account[pid], ("account_rule" if r.property_id_rule else "account")
        if apn is None and r.legal_description:
            k = N.normalize_text(r.legal_description)
            if k in keys.ambiguous["legal"]:
                report["ambiguous"] += 1
            elif k in keys.by_legal:
                apn, method = keys.by_legal[k], "legal"
        if apn is None and r.situs_address:
            k = N.normalize_text(r.situs_address)
            if k in keys.ambiguous["situs"]:
                report["ambiguous"] += 1
            elif k in keys.by_situs:
                apn, method = keys.by_situs[k], "situs"
        # Level 5 needs owner AND a property key agreeing. Owner name alone is
        # not a level at all here: it identifies a person, not a parcel.
        if apn is None and r.owner_name and (r.situs_address or r.legal_description):
            k = N.normalize_text(r.situs_address) or N.normalize_text(r.legal_description)
            cand = keys.by_situs.get(k) or keys.by_legal.get(k)
            if cand:
                apn, method = cand, "owner_plus"

        if method is None:
            r.match_method, r.match_confidence, r.parcel_id = None, S.MATCH_UNMATCHED, None
            report["unmatched"] += 1
            report["by_confidence"][S.MATCH_UNMATCHED] += 1
            continue

        # A crosswalk carries its OWN declared strength; every other method's
        # strength is a property of the method.
        if method == "crosswalk":
            conf = crosswalk.confidence_of(cw_key or acct) if hasattr(crosswalk, "confidence_of") else cw_conf
        else:
            conf = METHOD_CONFIDENCE[method]
        r.match_method, r.match_confidence = method, conf
        report["by_method"][method] += 1
        report["by_confidence"][conf] += 1
        # THE ATTACH GATE. Below HIGH the evidence is recorded and the record
        # stays detached, so nothing the product shows rests on an address
        # guess unless someone turned that on for this county on purpose.
        if conf in (S.MATCH_EXACT, S.MATCH_HIGH) or (attach_below_high and conf not in S.NO_AUTO_ATTACH):
            r.parcel_id = apn
            report["attached"] += 1
        else:
            r.parcel_id = None

    report["by_method"] = dict(report["by_method"])
    report["by_confidence"] = dict(report["by_confidence"])
    report["match_rate"] = round(report["attached"] / report["records"], 4) if report["records"] else 0.0
    return report


def group_by_parcel(records: list) -> dict:
    """Attached records, grouped for summarise(). Detached records are simply
    absent — they are not evidence about any parcel."""
    out = defaultdict(list)
    for r in records:
        # An UNKNOWN-status record establishes nothing about the parcel; see
        # stream.Accumulator.add. Absence of delinquency is a county-level
        # fact carried by the registry, not a row written against every parcel.
        if r.parcel_id and r.delinquent_status != S.STATUS_UNKNOWN:
            out[r.parcel_id].append(r)
    return dict(out)


def dedupe(records: list) -> tuple:
    """Collapse rows that are the same row. Returns (kept, dropped_count).

    The key is county+account+year+unit+bill, never the parcel: a parcel with
    four taxing units over five years legitimately has twenty rows, and a
    parcel-keyed dedupe would delete nineteen of them along with their money.
    """
    seen, kept, dropped = {}, [], 0
    for r in records:
        k = r.dedupe_key()
        if k in seen:
            dropped += 1
            # Keep the row carrying more information rather than the first seen.
            if (r.total_due is not None) and (seen[k].total_due is None):
                kept[kept.index(seen[k])] = r
                seen[k] = r
            continue
        seen[k] = r
        kept.append(r)
    return kept, dropped
