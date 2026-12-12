"""The hand-checked facts a refresh moved: where each now stands in its row, and the rewrite, with a dated note of the
re-read, that `goldenparcels.py --write` asks for first (the catch-up merge of 2026-12-12).

`goldenparcels.py --write` refuses while a fact checked by hand is no longer in its row. After the row is re-read at
its source and agrees, the fact is rewritten as the row words it now, and what was read goes at the end of its
`source`, dated. Two steps, each on the copy `golden_now.py` writes:

    python3 platform/qa/golden_moved.py candidates COPY.json CANDIDATES.json
        each moved fact with the same span of the row as rendered now, found by aligning the old row with the new one
        token by token (a number is one token); "new" is null where the span has no plain counterpart. A candidate is a
        proposal for a person to read against the reader's result, never a finding.
    python3 platform/qa/golden_moved.py apply MOVES.json COPY.json [--dry]
        MOVES.json: [{"parcel", "kind", "old", "new", "note"}]. Refused, with nothing written, unless every old fact is
        held exactly once, every new fact is in its row as rendered now, and afterwards no checked fact of any row is
        missing from its row. Then the golden file is written as goldenparcels.py writes it, and --write can run.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
GOLDEN = os.path.join(ROOT, "platform", "etl", "golden", "oilfield_parcels.json")
TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?|[^\W\d]+|\s+|.", re.S)


def _load(path: str):                  # a golden file or its copy (a dict), or a list of moves
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def tokens(s: str) -> tuple[list[str], list[int]]:
    """(the tokens, each one's start with the text's length last)."""
    out, pos = [], []
    for m in TOKEN.finditer(s):
        out.append(m.group(0))
        pos.append(m.start())
    return out, pos + [len(s)]


def remap(old: str, new: str, i: int, j: int) -> str | None:
    """The span of `new` that stands where old[i:j] stood, or None where its ends do not align."""
    a, pa = tokens(old)
    b, pb = tokens(new)
    if i not in pa or j not in pa:
        return None
    ti, tj = pa.index(i), pa.index(j)
    start = end = None
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            if i1 <= ti < i2 and start is None:
                start = j1 + (ti - i1)
            if i1 < tj <= i2:
                end = j1 + (tj - i1)
        else:
            if ti == i1 and start is None:
                start = j1
            if tj == i2 and i2 > i1:
                end = j2
    if start is None or end is None or start >= end:
        return None
    return new[pb[start]:pb[end]]


def candidates(golden: dict, now: dict) -> list[dict]:
    out = []
    for name, p in golden["parcels"].items():
        for k, facts in (p.get("checked") or {}).items():
            old, new = p["lines"].get(k) or "", now["parcels"][name]["lines"].get(k) or ""
            for c in facts:
                t = c["text"]
                if t in new:
                    continue
                i = old.find(t)
                cand = remap(old, new, i, i + len(t)) if i >= 0 else None
                out.append({"parcel": name, "kind": k, "old": t, "new": cand if cand and cand in new else None})
    return out


def apply(golden: dict, moves: list[dict], now: dict) -> tuple[list[str], list[str]]:
    """(the moves refused, the checked facts still missing from their rows); the golden dict is changed in place."""
    bad = []
    for m in moves:
        p = golden["parcels"][m["parcel"]]
        row = now["parcels"][m["parcel"]]["lines"].get(m["kind"]) or ""
        held = [c for c in (p.get("checked") or {}).get(m["kind"], []) if c["text"] == m["old"]]
        if len(held) != 1:
            bad.append(f"{m['parcel']}/{m['kind']}: the old fact is held {len(held)} times: {m['old'][:70]}")
        elif not m.get("new") or m["new"] not in row:
            bad.append(f"{m['parcel']}/{m['kind']}: the new fact is not in the row as rendered now: "
                       f"{str(m.get('new'))[:80]}")
        elif not (m.get("note") or "").strip():
            bad.append(f"{m['parcel']}/{m['kind']}: no note of the re-read: {m['new'][:70]}")
        else:
            held[0]["text"] = m["new"]
            held[0]["source"] = held[0]["source"].rstrip() + " " + m["note"].strip()
    left = []
    for name, p in golden["parcels"].items():
        for k, facts in (p.get("checked") or {}).items():
            row = now["parcels"][name]["lines"].get(k) or ""
            left += [f"{name}/{k}: {c['text'][:90]}" for c in facts if c["text"] not in row]
    return bad, left


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) == 3 and a[0] == "candidates":
        out = candidates(_load(GOLDEN), _load(a[1]))
        with open(a[2], "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        print(f"{len(out)} moved facts, {sum(1 for x in out if x['new'])} with a candidate → {a[2]}")
        return 0
    if len(a) in (3, 4) and a[0] == "apply" and (len(a) == 3 or a[3] == "--dry"):
        golden = _load(GOLDEN)
        bad, left = apply(golden, _load(a[1]), _load(a[2]))
        for b in bad:
            print("REFUSED:", b)
        for x in left:
            print("still not in its row:", x)
        print(f"{len(bad)} refused, {len(left)} checked facts still missing from their rows")
        if bad or left or len(a) == 4:
            return 1 if (bad or left) else 0
        with open(GOLDEN, "w", encoding="utf-8") as fh:
            json.dump(golden, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        print(f"wrote {os.path.relpath(GOLDEN, ROOT)}: now goldenparcels.py --write, then --check")
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
