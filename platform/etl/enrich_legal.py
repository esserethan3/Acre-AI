#!/usr/bin/env python3
"""
enrich_legal — parse LEGAL_DESC and ambiguous owner names at county scale,
regex first, Claude Batch API for the residue.

    python3 platform/etl/enrich_legal.py --county Burnet --dry-run
    python3 platform/etl/enrich_legal.py --county Burnet --submit
    python3 platform/etl/enrich_legal.py --county Burnet --collect msgbatch_...

WHY. The legal description is the only CAD column that names the PLAT a lot
came from — "KINGSLAND ESTATES UNIT 2, LOT 14, BLK 3" — and plat identity is
what the pre-1988 legacy-lot carveats in Llano and Burnet turn on: a lot in a
subdivision platted before Jan 1 1988 can take an OSSF at sizes the modern
floors forbid. 86.8% of StratMap parcels carry a LEGAL_DESC nobody parses.
Owner names get one pass too, but only the ambiguous residue: entity markers
(LLC, LTD, TRUST...) are regex work and stay regex work.

DISCIPLINE. Everything the model produces is recorded with source
"claude-batch-extraction" and its own confidence, never above 0.75 — model
output is a reading of a string, not a record check. Estate/heirs signals are
extracted honestly and feed the engine's existing SENSITIVE quarantine; they
never raise a score. Refused or unparseable items stay None — unknown widens
bands, exactly like every other connector.

COST. Descriptions are deduplicated (subdivision phrasing repeats thousands
of times) and packed ~40 per request. Batch API halves token rates; effort
"low" keeps thinking spend proportionate to an extraction task. --dry-run
prints the exact request count and a cost estimate before anything is sent.

Input : cad_local/<County>.json produced by txgio_pull.py (carries _legal/_owner)
Output: cad_local/<County>.enrichment.json — keyed by APN, join-ready
"""

from __future__ import annotations
import argparse, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

MODEL = "claude-fable-5"
BATCH_IN_PER_M, BATCH_OUT_PER_M = 5.00, 25.00     # USD, Batch API (50% of list)
CHUNK = 40                                        # legal descriptions per request

# ---------------------------------------------------------------- regex pass --

# "SUBD NAME UNIT 2, LOT 14, BLK 3" and close variants. Deliberately strict:
# anything the pattern is not SURE about falls through to the model rather
# than being half-parsed. ~60-70% of suburban-county strings clear here.
_LOT = re.compile(r"\bLOTS?\s+(\d+[A-Z]?)(?:\s*[-&,]\s*\d+[A-Z]?)*", re.I)
_BLK = re.compile(r"\b(?:BLK|BLOCK)\s+(\w{1,4})", re.I)
_ABS = re.compile(r"\b(?:ABS(?:T|TRACT)?)\s*#?\s*(\d+)", re.I)
_ACRES = re.compile(r"\b(\d+(?:\.\d+)?)\s*AC(?:RE)?S?\b", re.I)

def regex_parse(legal: str) -> dict | None:
    """Structured read of an unambiguous legal description, or None."""
    if not legal or len(legal) > 300:
        return None
    lot, blk, ab = _LOT.search(legal), _BLK.search(legal), _ABS.search(legal)
    ac = _ACRES.search(legal)
    if lot:
        # subdivision name = everything before the LOT/BLK token, cleaned
        head = legal[:min(x.start() for x in (lot, blk) if x)].strip(" ,.-")
        if len(head) >= 3:
            return {"kind": "platted_lot", "subdivision": head.title(),
                    "lot": lot.group(1), "block": blk.group(1) if blk else None,
                    "abstract": ab.group(1) if ab else None,
                    "stated_acres": float(ac.group(1)) if ac else None,
                    "_how": "regex"}
    if ab and not lot:
        return {"kind": "survey_tract", "subdivision": None, "lot": None,
                "block": None, "abstract": ab.group(1),
                "stated_acres": float(ac.group(1)) if ac else None, "_how": "regex"}
    return None

# Owner-name ambiguity worth a model call. Entity markers are already regex
# (landingest._looks_entity); these are the shapes regex CALLS WRONG.
_OWNER_AMBIG = re.compile(
    r"\bET\s?AL\b|\bESTATE\b|\bHEIRS?\b|\bTRUSTEE?S?\b|\bC/?O\b|\bLIFE\s+EST"
    r"|\bDECEASED\b|&|\bFAMILY\b|\bSURVIVOR", re.I)


# ------------------------------------------------------------- batch build ----

SYSTEM = """You extract structured facts from Texas county appraisal records.
Answer ONLY from the text given; never guess a value the text does not state.
For each numbered LEGAL description return: kind (platted_lot | survey_tract |
condo | other), subdivision (name as written, title case, or null), lot, block,
abstract (number or null), stated_acres (number or null).
For each numbered OWNER name return: is_entity (company/org, not a person),
is_trust, multiple_parties (two or more distinct persons/parties),
estate_or_heirs_signal (estate, heirs, deceased, life-estate language).
Return JSON: {"legals": [{"i": n, ...}...], "owners": [{"i": n, ...}...]}."""


def build_requests(legals: list[str], owners: list[str]) -> list[dict]:
    reqs = []
    for start in range(0, len(legals), CHUNK):
        chunk = legals[start:start + CHUNK]
        lines = "\n".join(f"L{i}: {t}" for i, t in enumerate(chunk))
        reqs.append({
            "custom_id": f"legal-{start}",
            "params": {
                "model": MODEL, "max_tokens": 4000,
                "system": SYSTEM,
                # Fable: thinking is always on; effort scales it to the task.
                # NOTE: server-side `fallbacks` is rejected on the Batches API —
                # refusals are handled per-item at collect time instead.
                "output_config": {"effort": "low"},
                "messages": [{"role": "user",
                              "content": f"LEGAL descriptions:\n{lines}"}]}})
    for start in range(0, len(owners), CHUNK):
        chunk = owners[start:start + CHUNK]
        lines = "\n".join(f"O{i}: {t}" for i, t in enumerate(chunk))
        reqs.append({
            "custom_id": f"owner-{start}",
            "params": {
                "model": MODEL, "max_tokens": 3000,
                "system": SYSTEM,
                "output_config": {"effort": "low"},
                "messages": [{"role": "user",
                              "content": f"OWNER names:\n{lines}"}]}})
    return reqs


def _est_tokens(reqs: list[dict]) -> tuple[int, int]:
    tin = sum(len(SYSTEM) // 4 + len(r["params"]["messages"][0]["content"]) // 4
              for r in reqs)
    tout = sum(min(r["params"]["max_tokens"], 60 * CHUNK) for r in reqs) // 2
    return tin, tout


# ------------------------------------------------------------------- main ----

def load_county(county: str) -> dict:
    path = os.path.join(ROOT, "cad_local", f"{county}.json")
    with open(path, encoding="utf-8") as fh:
        return {k: v for k, v in json.load(fh).items() if not k.startswith("_")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--collect", metavar="BATCH_ID")
    args = ap.parse_args()

    data = load_county(args.county)
    legal_by_apn = {a: (r.get("_legal") or "").strip()
                    for a, r in data.items() if isinstance(r, dict)}
    owner_by_apn = {a: (r.get("_owner") or "").strip()
                    for a, r in data.items() if isinstance(r, dict)}

    # dedupe + regex-first
    uniq_legals = sorted({t for t in legal_by_apn.values() if t})
    regexed = {t: regex_parse(t) for t in uniq_legals}
    residue_legals = [t for t, r in regexed.items() if r is None]
    uniq_owners = sorted({t for t in owner_by_apn.values()
                          if t and _OWNER_AMBIG.search(t)})

    print(f"{args.county}: {len(data):,} parcels")
    print(f"  legal strings   {len(uniq_legals):,} unique "
          f"({len(legal_by_apn) - len([v for v in legal_by_apn.values() if v]):,} parcels have none)")
    print(f"  regex resolved  {len(uniq_legals) - len(residue_legals):,} "
          f"-> model residue {len(residue_legals):,}")
    print(f"  ambiguous owners {len(uniq_owners):,}")

    reqs = build_requests(residue_legals, uniq_owners)
    tin, tout = _est_tokens(reqs)
    cost = tin / 1e6 * BATCH_IN_PER_M + tout / 1e6 * BATCH_OUT_PER_M
    print(f"  batch requests  {len(reqs):,}  (~{tin:,} in / ~{tout:,} out tokens)")
    print(f"  est. batch cost ${cost:,.2f}  ({MODEL}, 50% batch rates, effort low)")

    if args.dry_run or not (args.submit or args.collect):
        out = _write_output(args.county, legal_by_apn, owner_by_apn, regexed, {}, {})
        print(f"  dry run: wrote regex-only enrichment -> {out}")
        return

    import anthropic
    client = anthropic.Anthropic()

    if args.submit:
        batch = client.messages.batches.create(requests=reqs)
        print(f"submitted {batch.id} ({len(reqs)} requests). Collect with:\n"
              f"  python3 platform/etl/enrich_legal.py --county {args.county} --collect {batch.id}")
        # the residue lists must be identical at collect time — persist them
        side = os.path.join(ROOT, "cad_local", f"{args.county}.batchmeta.json")
        with open(side, "w", encoding="utf-8") as fh:
            json.dump({"batch_id": batch.id, "residue_legals": residue_legals,
                       "owners": uniq_owners}, fh)
        return

    side = os.path.join(ROOT, "cad_local", f"{args.county}.batchmeta.json")
    with open(side, encoding="utf-8") as fh:
        meta = json.load(fh)
    residue_legals, uniq_owners = meta["residue_legals"], meta["owners"]

    b = client.messages.batches.retrieve(args.collect)
    if b.processing_status != "ended":
        print(f"batch {args.collect} still {b.processing_status}; try again later")
        return
    model_legals, model_owners = {}, {}
    refused = 0
    for res in client.messages.batches.results(args.collect):
        if res.result.type != "succeeded":
            refused += 1
            continue
        msg = res.result.message
        if msg.stop_reason == "refusal":       # no fallbacks on Batch API
            refused += 1
            continue
        text = next((blk.text for blk in msg.content if blk.type == "text"), "")
        try:
            payload = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        except Exception:
            refused += 1
            continue
        kind, start = res.custom_id.split("-")
        start = int(start)
        src = residue_legals if kind == "legal" else uniq_owners
        for row in payload.get("legals" if kind == "legal" else "owners", []):
            i = row.pop("i", None)
            if i is None or start + i >= len(src):
                continue
            row["_how"] = "model"
            (model_legals if kind == "legal" else model_owners)[src[start + i]] = row
    if refused:
        print(f"  {refused} request(s) errored/refused/unparseable — their items stay unknown")
    out = _write_output(args.county, legal_by_apn, owner_by_apn,
                        {t: regex_parse(t) for t in sorted({v for v in legal_by_apn.values() if v})},
                        model_legals, model_owners)
    print(f"wrote {out}")


def _write_output(county, legal_by_apn, owner_by_apn, regexed, model_legals, model_owners) -> str:
    from datetime import date
    recs = {}
    for apn, t in legal_by_apn.items():
        parsed = (regexed.get(t) or model_legals.get(t)) if t else None
        oname = owner_by_apn.get(apn, "")
        oclass = model_owners.get(oname)
        if not parsed and not oclass:
            continue
        rec = {}
        if parsed:
            how = parsed.get("_how", "regex")
            rec["legal"] = {k: v for k, v in parsed.items() if not k.startswith("_")}
            rec["legal"]["source"] = ("regex" if how == "regex" else "claude-batch-extraction")
            rec["legal"]["confidence"] = 0.9 if how == "regex" else 0.75
        if oclass:
            rec["owner_class"] = {k: v for k, v in oclass.items() if not k.startswith("_")}
            rec["owner_class"]["source"] = "claude-batch-extraction"
            rec["owner_class"]["confidence"] = 0.7
        recs[apn] = rec
    out = os.path.join(ROOT, "cad_local", f"{county}.enrichment.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"_generated": date.today().isoformat(),
                   "_note": ("Derived from LEGAL_DESC/OWNER_NAME strings. Model output is a "
                             "reading of a string, capped at 0.75 confidence. "
                             "estate_or_heirs_signal feeds the SENSITIVE conduct quarantine "
                             "and never raises a score."),
                   "parcels": recs}, fh, indent=1)
    return out


if __name__ == "__main__":
    main()
