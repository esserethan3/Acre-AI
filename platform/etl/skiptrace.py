#!/usr/bin/env python3
"""
skiptrace — from an owner worth approaching to a way of reaching them, and the
evidence for each route.

    cd platform
    python3 etl/skiptrace.py --county Burnet --min-acres 500 --raw <regrid_export.geojson>
    python3 etl/skiptrace.py --county Burnet --min-acres 500 --offline     # cached registry only, no network
    python3 etl/skiptrace.py --county Burnet --min-acres 500 --portfolio Llano,Lampasas,Burnet

WHERE THIS SITS. contact_sheet answers "who is worth asking" -- it groups scored
parcels by owner and applies the gates (public owner, SENSITIVE conduct, engine
gates). This module takes that list and answers the next question: how is that
owner reached, and what proves it. It calls contact_sheet.build rather than
re-implementing the gates, because two copies of "who may be approached" would
eventually disagree, and the copy that disagreed would be the one writing the
outreach file.

WHAT IT TRACES AGAINST. The Texas Comptroller's "Active Franchise Taxpayers"
(data.texas.gov 9cir-efmm), published by the agency under Tax Code ch. 171 as
public business information. That file carries, per entity: the name and address
of record, the SOS or COA file number, the charter date, the SOS status code and
the right-to-transact-business code. The code meanings below are the agency's
own, read from the record layout attached to the dataset (Franchise Layout.docx,
retrieved 2026-09-21) -- not inferred from the values, which is why a forfeited
registered agent can be reported as such instead of as "status K".

The single most useful thing it recovers is not an address. It is that the state
records an entity's registered agent or office as forfeited, or its right to
transact business as forfeited, or the entity as dissolved. Those decide whether
there is anybody to write to at all, and whether the owner could convey if they
said yes.

WHAT IT REFUSES, and why -- each refusal is in NOT_TRACED_HERE and is printed
above every output file, because a skip tracer that silently declines half its
job is worse than one that says where it stops:

  * no phone number and no email address. Reaching those means a consumer data
    broker; this repo holds no such feed and buys none here.
  * people-search sites are not read: anti-bot controls, terms that forbid
    automated retrieval, and household data with no stated source.
  * SOSDirect is not queried. It sits behind an account. This stops at the file
    number the Comptroller publishes and leaves the lookup to a person.
  * no USPS address validation: the API needs credentials. Addresses here are
    classified BY SHAPE and never certified deliverable.
  * a natural person is never traced against the franchise registry. A person's
    name matching a business name is not the same legal person.

THE MATCH RULE, which is the whole defensibility of this module. Names are the
only join available, so the rule is built to refuse rather than to guess:

  exact             one eligible registry entity carries this exact identity key
  corroborated_zip  several do; exactly one agrees with the owner's mailing ZIP5
  corroborated_city several do; exactly one agrees with the mailing city+state
  ambiguous         several do and nothing here separates them -- NO record is
                    chosen, and the candidate count is reported instead
  none              no eligible entity carries the key
  none_person_only  the only entities under the key are filed as a natural
                    person's (estate, sole owner, individual partnership)

The identity key canonicalises entity-suffix spelling (L.L.C. / LLC, L.P. / LP,
& / AND) and nothing else. Digits keep their separators, so "BAR 9.9 LP" and
"BAR 99 LP" stay different entities. No edit distance, no token subset, no
"probably the same family" -- an owner that does not match exactly comes back
unmatched, and an ambiguous one comes back ambiguous.

OUTPUT. contacts/skiptrace/<County>_skiptrace.csv, gitignored, carrying owner
names and addresses under the source export's licence. The console line and the
JSON summary beside it carry counts only -- no name, no address -- so a run can
be reported without moving owner data anywhere it does not belong.
"""
from __future__ import annotations
import argparse, csv, gzip, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

CONTACTS = os.path.join(ROOT, "contacts", "skiptrace")
CACHE = os.path.join(CONTACTS, "franchise_cache.json.gz")
SODA = "https://data.texas.gov/resource/9cir-efmm.json"
DATASET = "data.texas.gov 9cir-efmm, Active Franchise Taxpayers"
LAYOUT = ("https://data.texas.gov/api/views/9cir-efmm/files/"
          "297f2282-33fe-4e7b-86de-10f6ae5f07e3  (Franchise Layout.docx)")
LAYOUT_READ = "2026-09-21"
ATTRIBUTION = "Texas Comptroller of Public Accounts"
UA = "Mozilla/5.0 (X11; Linux x86_64) AcreAI-research/1.0 (public business registry; contact via the repository)"
PAGE = 50000

NOT_TRACED_HERE = {
    "phone and email": "not produced. A number or an address means a consumer data broker "
                       "(ENGINE.md names BatchData and PropStream for this); no such feed is held here and none is bought.",
    "people-search sites": "not read. Anti-bot controls, terms that forbid automated retrieval, "
                           "and household data with no stated source.",
    "SOSDirect": "not queried -- it sits behind an account. This stops at the file number the "
                 "Comptroller publishes and leaves the lookup to a person.",
    "USPS address validation": "not called; the API needs credentials. Addresses here are classified "
                               "by shape and are never certified deliverable.",
    "a natural person": "never traced against the franchise registry. A person's name matching a "
                        "business name is not the same legal person.",
}

# ------------------------------------------------------------------ the agency's own code tables --
# From the record layout attached to the dataset (see LAYOUT). Two strings are
# repaired from the .docx text extraction and nothing else: "&amp;" -> "&", and
# a run split that produced "B ANK" -> "BANK".
SOS_STATUS = {
    "A": "Active", "B": "Consolidated", "C": "Converted", "D": "Dissolved", "E": "Expired",
    "F": "Forfeited Franchise Tax", "G": "Miscellaneous", "I": "Closed by FDIC",
    "J": "State Charter Pulled", "K": "Forfeited Registered Agent", "L": "Forfeited Registered Office",
    "M": "Merger", "N": "Forfeited Hot Check", "P": "Forfeited Court Order", "R": "Reinstated",
    "T": "Terminated", "W": "Withdrawn", "Y": "Dead at Conversion 69", "Z": "Dead at Conversion 83",
}
RIGHT_TO_TRANSACT = {
    "A": "Active", "D": "Active - Eligible for Termination/Withdrawal", "N": "Forfeited",
    "I": "Franchise Tax Involuntarily Ended", "U": "Franchise Tax Not Established",
    "": "Franchise Tax Ended",
}
RECORD_TYPE = {
    "U": "Secretary of State (SOS) File Number",
    "V": "SOS Certificate of Authority (COA) File Number",
    "X": "Comptroller Assigned File Number",
}
ORG_TYPE = {
    "AB": "TEXAS BUSINESS ASSOC", "AC": "FRGN BUSINESS ASSOC", "AF": "FOREIGN PROFESSIONAL ASSOCIATION",
    "AP": "TEXAS PROFESSIONAL ASSOCIATION", "AR": "OTHER ASSOCIATION", "C": "CORPORATION",
    "CF": "FOREIGN PROFIT CORPORATION", "CI": "FOREIGN LMTD LIAB CO - OOS",
    "CL": "TEXAS LIMITED LIABILITY COMPANY", "CM": "FOREIGN NON-PROFIT CORP - OOS",
    "CN": "TEXAS NON-PROFIT CORPORATION", "CP": "TEXAS PROFESSIONAL CORPORATION",
    "CR": "TEXAS INSURANCE CORPORATION", "CS": "FOREIGN INSURANCE CORP - OOS",
    "CT": "TEXAS PROFIT CORPORATION", "CU": "FOREIGN PROFESSIONAL CORPORATION",
    "CW": "TEXAS RAILROAD CORPORATION", "CX": "FOREIGN RAILROAD CORPORATION",
    "DC": "REGISTERED DATA CENTER", "ES": "ESTATE",
    "FA": "FINANCIAL INSTITUTION - STATE SAVINGS & LOAN - OOS",
    "FB": "FINANCIAL INSTITUTION - STATE SAVINGS BANK - TX",
    "FC": "FINANCIAL INSTITUTION - FEDERAL CREDIT UNION",
    "FD": "FINANCIAL INSTITUTION - STATE SAVINGS & LOAN - TX",
    "FE": "FINANCIAL INSTITUTION - FEDERAL SAVINGS & LOAN-TX",
    "FF": "FINANCIAL INSTITUTION - FEDERAL BANK - TX",
    "FG": "FINANCIAL INSTITUTION - FEDERAL SAVINGS BANK - TX",
    "FH": "FINANCIAL INSTITUTION - STATE SAVINGS BANK - OOS",
    "FI": "FINANCIAL INSTITUTION - STATE CREDIT UNION - TX",
    "FJ": "FINANCIAL INSTITUTION - FEDERAL BANK - OOS",
    "FK": "FINANCIAL INSTITUTION - FEDERAL SAVINGS BANK - OOS",
    "FL": "FINANCIAL INSTITUTION - STATE LIMITED BANK ASSOC",
    "FM": "FINANCIAL INSTITUTION - TRUST COMPANY",
    "FN": "FINANCIAL INSTITUTION - FEDERAL SAVINGS & LOAN-OOS",
    "FO": "FINANCIAL INSTITUTION - STATE BANK - OOS", "FP": "FINANCIAL INSTITUTION",
    "FR": "FINANCIAL INSTITUTION - FOREIGN COUNTRY BANK",
    "FS": "FINANCIAL INSTITUTION - STATE BANK - TX",
    "FT": "FINANCIAL INSTITUTION - STATE CREDIT UNION - OOS",
    "GC": "CITY", "GD": "FEDERAL AGENCY", "GF": "STATE AGENCY - OOS", "GJ": "JUNIOR COLLEGE",
    "GL": "LOCAL OFFICIAL", "GM": "MASS TRANSIT", "GO": "COUNTY", "GP": "SPECIAL PURPOSE DISTRICT",
    "GR": "RAPID TRANSIT", "GS": "SCHOOL DISTRICT", "GT": "STATE AGENCY - TX",
    "GU": "STATE COLLEGE/UNIVERSITY", "GY": "COMMUNITY COLLEGE",
    "HF": "FRGN HOLDING COMPANY", "HS": "HISTORIC STRUCTURE", "IS": "INDIVIDUAL - SOLE OWNER",
    "J": "JOINT VENTURE", "L": "LIMITED (LIABILITY) COMPANY", "M": "LIMITED (LIABILITY) PARTNERSHIP",
    "O": "OTHER", "P": "GENERAL PARTNERSHIP", "PB": "BUS GENERAL PRTNSHP",
    "PF": "FRGN LIMITED PRTNSHP", "PI": "IND GENERAL PRTNSHP", "PL": "TX LIMITED PRTNSHP",
    "PO": "OIL & GAS SPECIAL", "PV": "TEXAS JOINT VENTURE", "PW": "FRGN JOINT VENTURE",
    "PX": "TX LLP REGISTRATION", "PY": "FRGN LLP REGISTRATION", "PZ": "IND SUCCESSOR PRTSHP",
    "S": "SOLE PROPRIETORSHIP", "SF": "FRGN JOINT STOCK CO", "ST": "TEXAS JOINT STOCK CO",
    "TF": "FOREIGN BUSINESS TRUST", "TH": "TX RL EST INV TRST",
    "TI": "FOREIGN REAL ESTATE INVESTMENT TRUST", "TR": "TRUST",
    "UF": "UNKNOWN - FRANCHISE", "UK": "UNKNOWN",
}

# Organisational types the state files under a natural person. A registry row of
# one of these kinds is never used as a match: the name on it is a person's (or
# a decedent's), and joining an owner to it would be tracing a person through a
# business registry, which is the one thing this module will not do.
NATURAL_PERSON_ORG = {"ES", "IS", "S", "PI", "PZ"}

# Government filers. Not a substitute for the PUBLIC_OWNER name gate upstream --
# it is a second, independent reading of the same question, and a match here on
# an owner that got past that gate is worth saying out loud.
GOVERNMENT_ORG = {k for k in ORG_TYPE if k.startswith("G")}

# Statuses that mean the entity is not standing under this name any more. Title
# in such a name is a deed question (who succeeded it), not a registry one.
NOT_STANDING = {"B", "C", "D", "E", "J", "M", "T", "W", "Y", "Z"}
# The state itself saying the agent/office route is closed.
AGENT_FORFEITED = {"K", "L"}


# ------------------------------------------------------------------------------ identity key --
# Suffix spellings, canonicalised before anything else is stripped. The order
# matters only in that the longer forms are tried first; each pattern requires a
# word boundary at the start and refuses a following letter, so "LLP" is never
# read as an "LP" and "INCORPORATED" is not clipped to "INC" mid-word.
_SUFFIX = [
    (re.compile(r"\bL\s*\.?\s*L\s*\.?\s*C\s*\.?(?![A-Z0-9])", re.I), " LLC "),
    (re.compile(r"\bL\s*\.?\s*L\s*\.?\s*P\s*\.?(?![A-Z0-9])", re.I), " LLP "),
    (re.compile(r"\bL\s*\.?\s*P\s*\.?(?![A-Z0-9])", re.I), " LP "),
    (re.compile(r"\bL\s*\.?\s*T\s*\.?\s*D\s*\.?(?![A-Z0-9])", re.I), " LTD "),
    (re.compile(r"\bINC\s*\.?(?![A-Z0-9])", re.I), " INC "),
    (re.compile(r"\bCORP\s*\.?(?![A-Z0-9])", re.I), " CORP "),
    (re.compile(r"\bCO\s*\.(?![A-Z0-9])", re.I), " CO "),
]


def entity_key(name: str | None) -> str:
    """The identity two records must share before they may be called the same entity.

    Canonicalises entity-suffix spelling and the ampersand, and nothing else.
    Everything non-alphanumeric becomes a space rather than vanishing, so digits
    keep their separators: "BAR 9.9 LP" keys to "BAR 9 9 LP" and stays distinct
    from "BAR 99 LP". That is deliberate -- collapsing them would silently merge
    two entities, and no evidence here could ever separate them again.
    """
    if not name:
        return ""
    t = str(name).upper()
    t = re.sub(r"\s*&\s*", " AND ", t)
    for rx, rep in _SUFFIX:
        t = rx.sub(rep, t)
    t = re.sub(r"[^A-Z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# Conduct this module will not trace. Narrower than enrich_legal's
# estate_or_heirs_signal on one point, deliberately: a TRUSTEE is not here. A
# trust is an ordinary way to hold Texas land and is reachable through its
# trustee; an estate, an heirship, a life estate or a guardianship is somebody's
# death or incapacity, and those route to the conduct queue, never to outreach.
SENSITIVE_OWNER = re.compile(
    r"\bESTATE\b|\bHEIRS?\b|\bDEC'?D\b|\bDECEASED\b|LIFE\s+EST|\bEXECUT(OR|RIX)\b|"
    r"\bADMINISTRAT(OR|RIX)\b|\bGUARDIAN\b|\bCONSERVATOR\b|\bA\s?MINOR\b", re.I)


# ------------------------------------------------------------------------------ the address --
_PO_BOX = re.compile(r"\b(P\s*\.?\s*O\s*\.?\s*BOX|POST\s+OFFICE\s+BOX|\bPOB\b|DRAWER)\b", re.I)
_RURAL = re.compile(r"\b(R\s*\.?\s*R\s*\.?\s*\d|RURAL\s+ROUTE|H\s*\.?\s*C\s*\.?\s*\d|"
                    r"STAR\s+ROUTE|\bSTAR\s+RT\b)\b", re.I)
_CARE_OF = re.compile(r"(^|\s)(C\s*[/\\]?\s*O|ATTN|ATTENTION|IN\s+CARE\s+OF)\b[\s.:]", re.I)
_HAS_NUMBER = re.compile(r"\d")


def is_care_of(addr: str | None) -> bool:
    """Mail addressed in somebody else's care. Not a defect -- it is a fact about
    who opens the envelope, and it changes what the first letter should say."""
    return bool(addr) and bool(_CARE_OF.search(str(addr)))


def address_class(addr: str | None) -> str:
    """The SHAPE of a mailing address. Never a deliverability claim: no address
    here has been validated against the USPS, and a well-formed address can be
    years out of date."""
    t = (addr or "").strip()
    if not t:
        return "none"
    if _PO_BOX.search(t):
        return "po_box"
    if _RURAL.search(t):
        return "rural_route"
    if _HAS_NUMBER.search(t):
        return "street"
    return "unnumbered"


def address_key(street: str | None, zip5: str | None) -> str:
    """Grouping key for "is this the same envelope going to the same desk".
    Street plus ZIP5 only: city spellings vary and the ZIP already carries the
    place. Empty when there is no street, so blanks never group together."""
    s = re.sub(r"[^A-Z0-9]+", " ", str(street or "").upper()).strip()
    return f"{s}|{(zip5 or '')[:5]}" if s else ""


# ------------------------------------------------------------------------------ the registry --
def _get(url: str, tries: int = 4, timeout: int = 180) -> bytes:
    """One request with capped backoff. The proxy in front of this box resets a
    long transfer often enough that a single attempt is not a measurement."""
    last: Exception | None = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:                                  # noqa: BLE001 - retried, then raised
            last = e
            if i < tries - 1:
                time.sleep(2 ** i)
    raise RuntimeError(f"registry fetch failed after {tries} tries: {last}")


SELECT = ("taxpayer_name,taxpayer_address,taxpayer_city,taxpayer_state,taxpayer_zip,"
          "taxpayer_county_code,taxpayer_organizational_type,record_type_code,"
          "secretary_of_state_sos_or_coa_file_number,sos_charter_date,sos_status_code,"
          "right_to_transact_business_code")


def _slim(r: dict) -> dict:
    """One registry row, trimmed to what a trace uses and stripped of the padding
    the file carries (codes arrive as 'A ' as often as 'A')."""
    z = str(r.get("taxpayer_zip") or "").strip()
    return {
        "name": str(r.get("taxpayer_name") or "").strip(),
        "street": str(r.get("taxpayer_address") or "").strip(),
        "city": str(r.get("taxpayer_city") or "").strip(),
        "state": str(r.get("taxpayer_state") or "").strip().upper(),
        "zip": z[:5],
        "county_code": str(r.get("taxpayer_county_code") or "").strip(),
        "org": str(r.get("taxpayer_organizational_type") or "").strip().upper(),
        "rec_type": str(r.get("record_type_code") or "").strip().upper(),
        "file_no": str(r.get("secretary_of_state_sos_or_coa_file_number") or "").strip(),
        "charter": str(r.get("sos_charter_date") or "")[:10],
        "sos": str(r.get("sos_status_code") or "").strip().upper(),
        "rtb": str(r.get("right_to_transact_business_code") or "").strip().upper(),
    }


def sweep(keys: set, pages: int | None = None, log=print) -> dict:
    """Walk the whole registry once and keep only the rows whose identity key is
    wanted. The file is ~3.5M rows; a name-by-name query would be 3.5M/n requests
    and a full local copy would be ~110 MB of business names and addresses this
    repo has no reason to hold. So it streams, matches, and discards."""
    hits: dict = {}
    seen = 0
    off = 0
    while True:
        if pages is not None and off // PAGE >= pages:
            break
        url = f"{SODA}?$select={SELECT}&$order=taxpayer_number&$limit={PAGE}&$offset={off}"
        rows = json.loads(_get(url))
        if not rows:
            break
        seen += len(rows)
        for r in rows:
            k = entity_key(r.get("taxpayer_name"))
            if k and k in keys:
                hits.setdefault(k, []).append(_slim(r))
        off += len(rows)
        if log:
            log(f"    registry {seen:,} rows read, {sum(len(v) for v in hits.values()):,} kept")
        if len(rows) < PAGE:
            break
    return {"hits": hits, "rows_read": seen}


def load_cache() -> dict:
    if not os.path.exists(CACHE):
        return {"asked": [], "hits": {}, "rows_read": 0, "swept": None}
    with gzip.open(CACHE, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def save_cache(c: dict) -> None:
    os.makedirs(CONTACTS, exist_ok=True)
    with gzip.open(CACHE, "wt", encoding="utf-8") as fh:
        json.dump(c, fh)


def registry_for(keys: set, offline: bool = False, pages: int | None = None, log=print) -> tuple[dict, dict]:
    """Rows for the wanted keys, from cache where the key has been asked before.

    The cache records what was ASKED, not only what was found: a key that was
    swept and matched nothing is a measured absence, and re-sweeping 3.5M rows to
    learn the same nothing again would be the expensive way to get no new
    information."""
    c = load_cache()
    asked = set(c.get("asked") or [])
    want = {k for k in keys if k and k not in asked}
    meta = {"cached_keys": len(asked), "asked_now": len(want), "rows_read": 0,
            "swept": c.get("swept"), "offline": offline}
    if want and not offline:
        if log:
            log(f"  {len(want):,} owner identities not yet asked of the registry — sweeping it once")
        got = sweep(want, pages=pages, log=log)
        for k, v in got["hits"].items():
            c.setdefault("hits", {})[k] = v
        c["asked"] = sorted(asked | want)
        c["rows_read"] = got["rows_read"]
        c["swept"] = time.strftime("%Y-%m-%d %H:%M")
        c["_source"] = DATASET
        c["_layout"] = LAYOUT
        save_cache(c)
        meta["rows_read"] = got["rows_read"]
        meta["swept"] = c["swept"]
    elif want and offline:
        meta["not_asked_offline"] = len(want)
    asked_now = set(c.get("asked") or [])
    meta["asked_keys"] = asked_now
    return {k: c.get("hits", {}).get(k, []) for k in keys}, meta


# ------------------------------------------------------------------------------ the match --
def eligible(row: dict) -> bool:
    return row.get("org", "") not in NATURAL_PERSON_ORG


def match_one(rows: list, zip5: str = "", city: str = "", state: str = "") -> tuple:
    """(record | None, basis, candidates). Refuses rather than ranks.

    A name that several entities answer to is not evidence about any one of them,
    so the only thing that promotes such a name to a match is a SECOND agreeing
    field -- the owner's own mailing ZIP, or failing that the city and state --
    singling exactly one out. Two candidates in the same ZIP stay ambiguous.
    """
    if not rows:
        return None, "none", 0
    cands = [r for r in rows if eligible(r)]
    if not cands:
        return None, "none_person_only", len(rows)
    if len(cands) == 1:
        return cands[0], "exact", 1
    if zip5:
        z = [r for r in cands if r.get("zip") and r["zip"] == zip5[:5]]
        if len(z) == 1:
            return z[0], "corroborated_zip", len(cands)
    if city and state:
        ck = re.sub(r"[^A-Z]+", "", city.upper())
        c = [r for r in cands if re.sub(r"[^A-Z]+", "", (r.get("city") or "").upper()) == ck
             and (r.get("state") or "") == state.upper()]
        if len(c) == 1:
            return c[0], "corroborated_city", len(cands)
    return None, "ambiguous", len(cands)


# ------------------------------------------------------------------------------ the read --
def reach_read(rec: dict | None, basis: str, candidates: int) -> tuple[str, str, str]:
    """(read, why, next step). Every branch names the code it read and what the
    Comptroller's layout says that code means, so the read can be checked against
    the source rather than believed."""
    if basis == "not_asked":
        return ("REGISTRY_NOT_ASKED",
                "the registry has not been swept for this identity — running offline, or the sweep "
                "was cut short. This is an absence of measurement, not an absence of record",
                "re-run without --offline to ask the registry for this identity")
    if basis == "none":
        return ("NO_REGISTRY_RECORD",
                "no entity of this exact identity is in the Comptroller's ACTIVE franchise file — "
                "which is not the same as not existing: an entity dissolved long ago, never liable "
                "for franchise tax, or holding under a differently-spelled name would also be absent",
                "the recorded deed names the grantee — read the instrument rather than the registry")
    if basis == "none_person_only":
        return ("NOT_TRACED_PERSON",
                f"the only {candidates} active franchise record(s) under this identity are filed under a "
                "natural person's organisational type (estate / sole owner / individual partnership)",
                "not traced here; a person is not traced through a business registry")
    if basis == "ambiguous":
        return ("AMBIGUOUS_IDENTITY",
                f"{candidates} active franchise entities carry this exact identity and neither the "
                "mailing ZIP nor the city separates them",
                "the SOS file number on the recorded deed separates them; a name will not")
    assert rec is not None
    sos, rtb, rt = rec.get("sos", ""), rec.get("rtb", ""), rec.get("rec_type", "")
    sos_s = SOS_STATUS.get(sos, f"code {sos or 'blank'} — not in the published layout")
    rtb_s = RIGHT_TO_TRANSACT.get(rtb, f"code {rtb} — not in the published layout")
    if rec.get("org") in GOVERNMENT_ORG:
        return ("PUBLIC_ENTITY",
                f"the registry files this owner as {ORG_TYPE[rec['org']]} — a government filer",
                "not an acquisition target; the public-owner gate should be reading this name too")
    if sos in AGENT_FORFEITED:
        return ("AGENT_PATH_CLOSED",
                f"SOS status {sos} — {sos_s}. The state itself records the agent route as forfeited",
                "there is no agent of record to write to; reach the members through the last "
                "recorded instrument, and expect the registered office mail to bounce")
    if sos in NOT_STANDING:
        return ("ENTITY_NOT_STANDING",
                f"SOS status {sos} — {sos_s}",
                "title stands in a name the state no longer carries as standing — who succeeded it "
                "is a deed question; do not write to the entity as though it were there")
    if rtb in ("N", "I") or sos == "F":
        return ("RIGHT_TO_TRANSACT_FORFEITED",
                f"right to transact {rtb or 'blank'} — {rtb_s}; SOS status {sos or 'blank'} — {sos_s}",
                "an entity in forfeiture cannot convey until it is reinstated — raise it before an "
                "offer and confirm who is authorised to sign")
    if rt == "X" or not rec.get("file_no"):
        return ("NO_SOS_FILE_NUMBER",
                f"record type {rt or 'blank'} — {RECORD_TYPE.get(rt, 'not in the published layout')}; "
                "the layout states the SOS/COA field is blank for a Comptroller-assigned number",
                "no file number to look up; the address of record is the only registry route")
    return ("AGENT_ON_FILE",
            f"right to transact {rtb or 'blank'} — {rtb_s}; SOS status {sos or 'blank'} — {sos_s}; "
            f"{RECORD_TYPE.get(rt, 'file number')} {rec['file_no']}",
            f"a person looks up file number {rec['file_no']} at the Secretary of State for the "
            "registered agent and office — that search needs an account and is not run from here")


# ------------------------------------------------------------------------------ portfolio --
def portfolio(counties: list, cad_dir: str, keys: set, log=print) -> dict:
    """Where else in the counties we hold does this same identity appear.

    Two things come out of it. A holder of eight tracts across three counties is
    one conversation, not eight. And a second county's roll carries a second
    mailing address for the same identity -- when they disagree, at least one is
    stale, and the roll that was refreshed most recently is the better bet."""
    import cadio                                                        # noqa: PLC0415 - heavy, and only this path needs it
    out: dict = {}
    for c in counties:
        p = os.path.join(cad_dir, f"{c}.json")
        if not os.path.exists(p):
            if log:
                log(f"    portfolio: no county file for {c}")
            continue
        n = 0
        for apn, rec in cadio.iter_records(p):
            if not isinstance(rec, dict):
                continue
            k = entity_key(rec.get("_owner"))
            if not k or k not in keys:
                continue
            e = out.setdefault(k, {"counties": set(), "parcels": 0, "acres": 0.0})
            e["counties"].add(c)
            e["parcels"] += 1
            e["acres"] += rec.get("parcel.gross_acres") or 0
            n += 1
        if log:
            log(f"    portfolio: {c} — {n:,} parcels under a traced identity")
    return {k: {"counties": sorted(v["counties"]), "parcels": v["parcels"],
                "acres": round(v["acres"])} for k, v in out.items()}


# ------------------------------------------------------------------------------ the trace --
FIELDS = ["rank", "owner", "kind", "parcels", "total_acres", "best_score", "read", "why", "next_step",
          "registry_match", "candidates", "legal_form", "sos_file_number", "record_type",
          "sos_status", "right_to_transact", "charter_date", "registry_name", "registry_address",
          "registry_city", "registry_state", "registry_zip", "comptroller_county_code",
          "mailing_address", "address_class", "care_of", "address_shared_with",
          "portfolio_counties", "portfolio_parcels", "portfolio_acres", "flags"]

SHARED_AT = 3          # distinct owners at one address before it reads as a desk, not a household


def trace(county: str, min_acres: float, max_acres: float | None, top: int, strategy: str,
          cad_dir: str, raw_path: str | None, offline: bool = False,
          portfolio_counties: list | None = None, pages: int | None = None, log=print) -> tuple:
    import contact_sheet as cs                                          # noqa: PLC0415 - pulls the engine; only this path needs it

    rows, meta = cs.build(county, min_acres, max_acres, top, strategy, cad_dir, raw_path)
    raw = cs.load_raw(raw_path) if raw_path else {}

    # The owner side first, so the registry is asked once for the whole sheet.
    prepared = []
    for r in rows:
        owner = r["owner"]
        apn = (r.get("apns") or "").split(" ")[0]
        props = raw.get(apn) or raw.get(apn.split("#")[0]) or {}
        mp = cs.mail_parts(props) if props else {"street": "", "city": "", "state": "", "zip5": ""}
        kind = r.get("kind") or cs.owner_kind(owner)
        key = entity_key(owner)
        skip = None
        if str(owner).startswith("(owner not named"):
            skip = ("NO_OWNER_NAMED", "the county record names no owner for this account",
                    "the recorded deed names the grantee — read the instrument")
        elif SENSITIVE_OWNER.search(str(owner)):
            skip = ("EXCLUDED_SENSITIVE", "the owner name carries estate, heirship, life-estate or "
                    "guardianship language", "routes to the conduct queue, never to outreach")
        elif kind == "INDIVIDUAL":
            skip = ("NOT_TRACED_PERSON", "an individual owner is not traced against a business registry",
                    "a household is reached at the address the county holds, or not at all from here")
        prepared.append({"row": r, "owner": owner, "kind": kind, "key": key, "mail": mp, "skip": skip})

    keys = {p["key"] for p in prepared if p["skip"] is None and p["key"]}
    reg, rmeta = registry_for(keys, offline=offline, pages=pages, log=log)
    asked = rmeta.pop("asked_keys", set())
    rmeta["identities_unasked"] = len([k for k in keys if k not in asked])

    port = {}
    if portfolio_counties:
        port = portfolio(portfolio_counties, cad_dir, keys, log=log)

    # Shared mailing addresses, counted across the sheet AND the registry
    # addresses it resolved to: one agent's office holding six owners is the same
    # fact whichever of the two files it shows up in.
    shared: dict = {}
    resolved = []
    for p in prepared:
        rec, basis, cands = (None, "skipped", 0)
        if p["skip"] is None:
            # An identity the sweep never reached is UNKNOWN, not absent. Offline
            # with a cold cache would otherwise report every owner as "no registry
            # record", which is a measurement nobody made.
            if p["key"] not in asked:
                rec, basis, cands = (None, "not_asked", 0)
            else:
                rec, basis, cands = match_one(reg.get(p["key"], []), p["mail"]["zip5"],
                                              p["mail"]["city"], p["mail"]["state"])
        p["rec"], p["basis"], p["cands"] = rec, basis, cands
        for ak in (address_key(p["mail"]["street"], p["mail"]["zip5"]),
                   address_key((rec or {}).get("street"), (rec or {}).get("zip"))):
            if ak:
                shared.setdefault(ak, set()).add(p["key"] or p["owner"])
        resolved.append(p)

    out = []
    counts: dict = {"reads": {}, "match": {}, "address_class": {}}
    for i, p in enumerate(resolved, 1):
        rec, r = p["rec"], p["row"]
        if p["skip"]:
            read, why, nxt = p["skip"]
        else:
            read, why, nxt = reach_read(rec, p["basis"], p["cands"])
        mp = p["mail"]
        akeys = [k for k in (address_key(mp["street"], mp["zip5"]),
                             address_key((rec or {}).get("street"), (rec or {}).get("zip"))) if k]
        share = max((len(shared[k]) for k in akeys), default=0)
        pf = port.get(p["key"], {})
        flags = list(filter(None, [
            (r.get("flags") or None),
            "registry address is shared" if share >= SHARED_AT else None,
            "no mailing address in the export" if not mp["street"] and not rec else None,
            "out of state" if (r.get("out_of_state") == "YES") else None,
        ]))
        acls = address_class(mp["street"] or (rec or {}).get("street"))
        counts["reads"][read] = counts["reads"].get(read, 0) + 1
        counts["match"][p["basis"]] = counts["match"].get(p["basis"], 0) + 1
        counts["address_class"][acls] = counts["address_class"].get(acls, 0) + 1
        out.append({
            "rank": i, "owner": p["owner"], "kind": p["kind"], "parcels": r.get("parcels"),
            "total_acres": r.get("total_acres"), "best_score": r.get("best_score"),
            "read": read, "why": why, "next_step": nxt,
            "registry_match": p["basis"], "candidates": p["cands"],
            "legal_form": ORG_TYPE.get((rec or {}).get("org", ""), "") if rec else "",
            "sos_file_number": (rec or {}).get("file_no", ""),
            "record_type": RECORD_TYPE.get((rec or {}).get("rec_type", ""), "") if rec else "",
            "sos_status": f"{rec['sos']} — {SOS_STATUS.get(rec['sos'], 'not in the published layout')}" if rec else "",
            "right_to_transact": f"{rec['rtb'] or 'blank'} — {RIGHT_TO_TRANSACT.get(rec['rtb'], 'not in the published layout')}" if rec else "",
            "charter_date": (rec or {}).get("charter", ""),
            "registry_name": (rec or {}).get("name", ""),
            "registry_address": (rec or {}).get("street", ""),
            "registry_city": (rec or {}).get("city", ""),
            "registry_state": (rec or {}).get("state", ""),
            "registry_zip": (rec or {}).get("zip", ""),
            "comptroller_county_code": (rec or {}).get("county_code", ""),
            "mailing_address": r.get("mailing_address", ""),
            "address_class": acls, "care_of": "yes" if is_care_of(mp["street"] or (rec or {}).get("street")) else "",
            "address_shared_with": share if share >= SHARED_AT else "",
            "portfolio_counties": " ".join(pf.get("counties", [])),
            "portfolio_parcels": pf.get("parcels", ""), "portfolio_acres": pf.get("acres", ""),
            "flags": "; ".join(flags),
        })
    counts["owners"] = len(out)
    counts["identities_asked"] = len(keys)
    counts["registry"] = rmeta
    counts["contact_sheet"] = meta
    return out, counts


HEADER = [
    "# Acre-AI skip trace — {county} County, {floor:g}+ acres. One row per OWNER.",
    "# SOURCE LICENCE: {lic} — for the licensee's own use; do not forward. docs/data-licensing.md",
    "# Registry: " + DATASET + " (" + ATTRIBUTION + "), public business information under Tax Code ch. 171.",
    "# Code meanings are the agency's own, from its record layout read {read}: " + LAYOUT,
    "# An address here is classified BY SHAPE. Nothing in this file has been validated as deliverable.",
]


def write_csv(path: str, rows: list, county: str, floor: float, lic: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        for line in HEADER:
            fh.write(line.format(county=county, floor=floor, lic=lic, read=LAYOUT_READ) + "\n")
        for k, v in NOT_TRACED_HERE.items():
            fh.write(f"# NOT TRACED — {k}: {v}\n")
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description="Skip trace the owners on a contact sheet, with evidence.")
    ap.add_argument("--county", required=True)
    ap.add_argument("--min-acres", type=float, default=0)
    ap.add_argument("--max-acres", type=float)
    ap.add_argument("--top", type=int, default=25, help="number of OWNERS (not parcels)")
    ap.add_argument("--strategy", default="develop_and_sell_lots")
    ap.add_argument("--raw", help="the source export, for the owners' mailing addresses")
    ap.add_argument("--offline", action="store_true", help="trace from the cached registry only; fetch nothing")
    ap.add_argument("--pages", type=int, help="stop the registry sweep after N pages (a smoke run, not a trace)")
    ap.add_argument("--portfolio", help="comma-separated counties to count this owner's other holdings in")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--out", help="CSV path (default: contacts/skiptrace/<county>_skiptrace.csv, gitignored)")
    a = ap.parse_args()

    pc = [c.strip() for c in (a.portfolio or "").split(",") if c.strip()]
    rows, counts = trace(a.county, a.min_acres, a.max_acres, a.top, a.strategy,
                         os.path.abspath(a.cad_dir), a.raw, offline=a.offline,
                         portfolio_counties=pc, pages=a.pages)
    if not rows:
        sys.exit("no owners matched — check the acreage filter and that the county is loaded")

    lic = counts["contact_sheet"].get("license", "public_record")
    out = os.path.abspath(a.out or os.path.join(CONTACTS, f"{a.county}_skiptrace.csv"))
    write_csv(out, rows, a.county, a.min_acres, lic)
    with open(os.path.splitext(out)[0] + ".json", "w", encoding="utf-8") as fh:
        json.dump({"_source": DATASET, "_layout": LAYOUT, "_layout_read": LAYOUT_READ,
                   "_note": "counts only — no owner name and no address is written here",
                   "county": a.county, "min_acres": a.min_acres, "counts": counts}, fh, indent=1)

    print(f"{len(rows)} owners traced -> {out}")
    print("  reads:      " + ", ".join(f"{k} x{v}" for k, v in sorted(counts["reads"].items(), key=lambda x: -x[1])))
    print("  match:      " + ", ".join(f"{k} x{v}" for k, v in sorted(counts["match"].items(), key=lambda x: -x[1])))
    print("  addresses:  " + ", ".join(f"{k} x{v}" for k, v in sorted(counts["address_class"].items(), key=lambda x: -x[1])))
    r = counts["registry"]
    print(f"  registry:   {counts['identities_asked']:,} identities wanted, {r['cached_keys']:,} already in the cache, "
          f"{r['rows_read']:,} rows read this run, {r.get('identities_unasked', 0):,} still unasked"
          + (" (offline)" if r.get("offline") else ""))
    if lic != "public_record":
        print(f"  LICENSED ({lic}): carries raw owner values — do not send this file to a third party.")


if __name__ == "__main__":
    main()
