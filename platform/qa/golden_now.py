"""The golden rows as the stores render them now, for the readers, and what a refresh moved (the catch-up merge of
2026-12-12, from the scratch helper the Tuesday merges had used and lost).

A reader holds its phrases to the row text the golden file keeps, which is the text as last written, so after a refresh
the readers are run on a copy whose `lines` hold the rows as rendered now (README, "The golden rows, re-read at
source"). This writes that copy, and beside it a report of every row that is stale, whose words moved, or that holds a
hand-checked fact its new words no longer carry: the rows to re-read, and the facts to rewrite before
`goldenparcels.py --write` will take them. It writes nothing in the repository.

    python3 platform/qa/golden_now.py COPY.json REPORT.json
    python3 platform/qa/seismicity_check.py COPY.json OUT.json        # and each stale kind's reader, on the copy
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))


def build() -> tuple[dict, dict]:
    """(the golden file with its rows as rendered now, the report)."""
    import goldenparcels as gp                                          # noqa: PLC0415
    g = gp.load()
    rendered = gp.render({n: p["record"] for n, p in g["parcels"].items()})
    chk = gp.check(rendered=rendered)
    stale = set(chk["stale"])
    rep: dict = {"stale": sorted(stale), "differs": chk["differs"], "lasting_missing": chk["lasting_missing"],
                 "not_silent": chk["not_silent"], "rows": {}}
    for name, p in g["parcels"].items():
        for k in gp.KEYS:
            where = f"{name}/{k}"
            old, new = p["lines"].get(k), rendered[name][k]
            moved = [c["text"] for c in (p.get("checked") or {}).get(k, []) if c["text"] not in (new or "")]
            if where in stale or old != new or moved:
                rep["rows"][where] = {"stale": where in stale, "words_moved": old != new, "old": old, "new": new,
                                      "facts_moved": moved,
                                      "stores_changed": [f for f, h in (p["stores"].get(k) or {}).items()
                                                         if gp.sha16(f) != h]}
            p["lines"][k] = new
    return g, rep


def summary(rep: dict) -> list[str]:
    kinds: dict = {}
    for where, r in rep["rows"].items():
        d = kinds.setdefault(where.split("/")[1], [0, 0, 0])
        d[0] += r["stale"]
        d[1] += r["words_moved"]
        d[2] += len(r["facts_moved"])
    out = [f"{len(rep['stale'])} rows stale, {len(rep['differs'])} different with their stores unchanged"]
    out += [f"  {k}: stale {a}, words moved {b}, checked facts moved {c}" for k, (a, b, c) in sorted(kinds.items())]
    return out


def main() -> int:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    g, rep = build()
    for path, doc in ((sys.argv[1], g), (sys.argv[2], rep)):
        if os.path.abspath(path).startswith(os.path.join(ROOT, "platform") + os.sep):
            sys.exit(f"{path}: the copy and the report are scratch files; write them outside platform/")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
    print("\n".join(summary(rep)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
