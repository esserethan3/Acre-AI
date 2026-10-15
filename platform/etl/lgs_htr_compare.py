#!/usr/bin/env python3
"""
lgs_htr_compare — score model readings of index-book pages against the same pages read by hand.
    python3 platform/etl/lgs_htr_compare.py --truth data/records/martin/index_books \
        --run /tmp/pilot/claude-haiku-5-5 --run /tmp/pilot/claude-sonnet-5-5 [--pages-left 4980] [--examples out.txt]
Each run folder holds <book>/<page>.json as lgs_htr.py --out-root writes them; every page in a run is
compared with the page of the same book and number under --truth.

Rows are paired within a page: first on the record book and page they point to (the best-named row
among those with that pointer), then, for what is left, on the parties' names alone. A hand row paired
on its pointer is "pointer right"; one paired on names only has its book or page misread; an unpaired
hand row is missed and an unpaired model row is extra. Names count as right at a similarity of 0.85 or
more once case, punctuation and "?" are set aside; dates must match exactly once spacing is.
Cost uses the list prices in PRICES (USD per million input / output tokens).
"""
from __future__ import annotations
import argparse, difflib, glob, json, os, re

PRICES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50), "claude-haiku-4-5": (1.0, 5.0),
          "claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5": (2.0, 10.0)}  # platform.claude.com pricing, 2026-10-15


def nname(s: str) -> str:
    """A name for scoring: case, punctuation, "?" and "et al / et ux / et vir" set aside, words in sorted order
    (the ledgers and the readings put surname, given name and "et al" in either order)."""
    s = (s or "").lower().replace("&", "+").replace("?", "")
    s = re.sub(r"[^a-z0-9+ ]+", " ", s)
    s = re.sub(r"\bet ?(al|ux|vir)\b", " ", s)
    return " ".join(sorted(s.split()))


def ndate(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("?", "").replace("-", " ")).strip().lower()


def nptr(s: str) -> str:
    return re.sub(r"[\s?.]+", "", (s or "")).upper()


def sim(a: str, b: str) -> float:
    a, b = nname(a), nname(b)
    if not a and not b: return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def pair(hand: list[dict], model: list[dict]) -> tuple[list[tuple[dict, dict, bool]], list[dict], list[dict]]:
    left = list(range(len(model))); pairs = []; unpaired = []
    for h in hand:
        key = (nptr(h.get("book")), nptr(h.get("page")))
        cands = [i for i in left if (nptr(model[i].get("book")), nptr(model[i].get("page"))) == key]
        if cands:
            i = max(cands, key=lambda i: sim(h.get("grantor"), model[i].get("grantor")) + sim(h.get("grantee"), model[i].get("grantee")))
            left.remove(i); pairs.append((h, model[i], True))
        else:
            unpaired.append(h)
    missed = []
    for h in unpaired:
        best, score = None, 0.0
        for i in left:
            s = (sim(h.get("grantor"), model[i].get("grantor")) + sim(h.get("grantee"), model[i].get("grantee"))) / 2
            if s > score: best, score = i, s
        if best is not None and score >= 0.75:
            left.remove(best); pairs.append((h, model[best], False))
        else:
            missed.append(h)
    return pairs, missed, [model[i] for i in left]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--truth", required=True); ap.add_argument("--run", action="append", required=True)
    ap.add_argument("--pages-left", type=int, default=0, help="pages still to read, for the projected cost")
    ap.add_argument("--examples", default=None, help="write the misread rows here, for a person to look at")
    a = ap.parse_args()
    ex_lines: list[str] = []
    print(f"{'run':<34}{'pages':>6}{'hand':>6}{'model':>6}{'ptr ok':>8}{'grantor':>9}{'grantee':>9}{'dates':>7}{'all ok':>8}{'missed':>8}{'extra':>7}{'$/page':>9}{'s/page':>8}{'projected':>11}")
    for run in a.run:
        files = sorted(glob.glob(os.path.join(run, "*", "*.json")))
        n = dict(pages=0, hand=0, model=0, ptr=0, pairs=0, grantor=0, grantee=0, dates=0, full=0, missed=0, extra=0, tin=0, tout=0, secs=0.0)
        model_id = None
        for f in files:
            book, page = os.path.basename(os.path.dirname(f)), os.path.basename(f)
            tf = os.path.join(a.truth, book, page)
            if not os.path.exists(tf): continue
            got, want = json.load(open(f)), json.load(open(tf))
            model_id = got.get("model", model_id); u = got.get("usage", {})
            n["tin"] += u.get("input_tokens", 0); n["tout"] += u.get("output_tokens", 0); n["secs"] += u.get("seconds", 0)
            pairs, missed, extra = pair(want["rows"], got["rows"])
            n["pages"] += 1; n["hand"] += len(want["rows"]); n["model"] += len(got["rows"])
            n["missed"] += len(missed); n["extra"] += len(extra); n["pairs"] += len(pairs)
            for h, m, ptr_ok in pairs:
                g_ok = sim(h.get("grantor"), m.get("grantor")) >= 0.85; e_ok = sim(h.get("grantee"), m.get("grantee")) >= 0.85
                d_ok = ndate(h.get("inst_date")) == ndate(m.get("inst_date")) and ndate(h.get("file_date")) == ndate(m.get("file_date"))
                n["ptr"] += ptr_ok; n["grantor"] += g_ok; n["grantee"] += e_ok; n["dates"] += d_ok; n["full"] += ptr_ok and g_ok and e_ok and d_ok
                if not (ptr_ok and g_ok and e_ok and d_ok):
                    ex_lines.append(f"[{os.path.basename(run)}] {book} p{page[:4]}\n  hand : {h.get('grantor')} | {h.get('grantee')} | {h.get('inst_date')} | {h.get('file_date')} | {h.get('book')}/{h.get('page')}"
                                    f"\n  model: {m.get('grantor')} | {m.get('grantee')} | {m.get('inst_date')} | {m.get('file_date')} | {m.get('book')}/{m.get('page')}")
            for h in missed: ex_lines.append(f"[{os.path.basename(run)}] {book} p{page[:4]} MISSED: {h.get('grantor')} | {h.get('grantee')} | {h.get('book')}/{h.get('page')}")
            for m in extra: ex_lines.append(f"[{os.path.basename(run)}] {book} p{page[:4]} EXTRA: {m.get('grantor')} | {m.get('grantee')} | {m.get('book')}/{m.get('page')}")
        if not n["pages"]:
            print(f"{os.path.basename(run):<34} no pages to compare"); continue
        pin, pout = PRICES.get(model_id or "", (0.0, 0.0))
        per_page = (n["tin"] * pin + n["tout"] * pout) / 1e6 / n["pages"]
        pct = lambda k, d: f"{100 * n[k] / max(1, n[d]):.0f}%"
        print(f"{os.path.basename(run):<34}{n['pages']:>6}{n['hand']:>6}{n['model']:>6}{pct('ptr', 'hand'):>8}{pct('grantor', 'pairs'):>9}{pct('grantee', 'pairs'):>9}"
              f"{pct('dates', 'pairs'):>7}{pct('full', 'hand'):>8}{n['missed']:>8}{n['extra']:>7}{'$%.4f' % per_page:>9}{n['secs'] / n['pages']:>8.0f}"
              f"{('$%.0f' % (per_page * a.pages_left)) if a.pages_left else '':>11}")
    print("ptr ok and all ok are shares of the hand rows; grantor, grantee and dates are shares of the paired rows.")
    if a.examples:
        with open(a.examples, "w") as fh: fh.write("\n".join(ex_lines) + "\n")
        print(f"{len(ex_lines)} misread, missed or extra rows written to {a.examples}")


if __name__ == "__main__":
    main()
