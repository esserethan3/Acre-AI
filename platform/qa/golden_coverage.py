"""Which of the golden rows' hand-checked facts the readers read again (2026-12-13).

A reader agrees where every phrase it wrote is in the row. That does not say the row's hand-checked facts were all
read again: until 2026-12-13 the usable-water rows had two readers that agreed on all eight rows and wrote 18 of
their 124 checked facts, and the other 106 had last been read by programs nobody kept. This lists, from the readers'
own results, each checked fact that lies inside no phrase a reader found in its row.

    python3 platform/qa/golden_coverage.py GOLDEN.json OUT.json [OUT.json ...] [--report REPORT.json]
    python3 platform/qa/golden_coverage.py --self-test

GOLDEN.json is the golden file, or the copy golden_now.py writes of it. Each OUT.json is a reader's result as
qa_common.report writes it: a list of {parcel, row, found, ...}. A fact is read where it lies whole inside one phrase
its row's readers found, or where each of its parts does, a fact being parted at "; " as a row joins its clauses; a
phrase the reader wrote and the row does not hold reads nothing. A row that no result names is not asked, and its
facts are counted apart. A result with no such list (a reader that prints what it measured, for a person to
compare) is named and passed over.

It reads no source and judges nothing: a fact not read is one to give its reader, or to read at source by its
reader's rule before the row is written over.
"""
from __future__ import annotations

import json
import sys
from typing import Any


def results(paths: list[str]) -> tuple[dict[tuple[str, str], list[str]], list[str]]:
    """({(parcel, row): the phrases its readers found}, the files passed over) from the readers' results."""
    found: dict[tuple[str, str], list[str]] = {}
    passed = []
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        if not (isinstance(doc, list) and all(isinstance(r, dict) and "parcel" in r and "row" in r for r in doc)):
            passed.append(path)
            continue
        for r in doc:
            found.setdefault((r["parcel"], r["row"]), []).extend(r.get("found") or [])
    return found, passed


def read_in(fact: str, phrases: list[str]) -> bool:
    """Whether a fact lies whole inside one of the phrases, or each of its parts at "; " does."""
    if any(fact in ph for ph in phrases):
        return True
    parts = fact.split("; ")
    return len(parts) > 1 and all(any(part in ph for ph in phrases) for part in parts)


def coverage(golden: dict[str, Any], found: dict[tuple[str, str], list[str]]) -> dict[str, Any]:
    """{kinds: {kind: {facts, read, not_read, rows, rows_not_asked, facts_not_asked}}, not_read: [{parcel, row,
    text}]} over the golden file's checked facts: read (read_in) by the phrases found in the row; not read, though
    the row was asked; not asked, in a row no result names."""
    kinds: dict[str, dict[str, int]] = {}
    not_read = []
    for name, p in (golden.get("parcels") or {}).items():
        for kind, facts in (p.get("checked") or {}).items():
            k = kinds.setdefault(kind, {"facts": 0, "read": 0, "not_read": 0, "rows": 0, "rows_not_asked": 0,
                                        "facts_not_asked": 0})
            if not facts:
                continue
            if (name, kind) not in found:
                k["rows_not_asked"] += 1
                k["facts_not_asked"] += len(facts)
                continue
            k["rows"] += 1
            phrases = found[(name, kind)]
            for c in facts:
                k["facts"] += 1
                if read_in(c["text"], phrases):
                    k["read"] += 1
                else:
                    k["not_read"] += 1
                    not_read.append({"parcel": name, "row": kind, "text": c["text"]})
    return {"kinds": kinds, "not_read": not_read}


def say(cov: dict[str, Any], passed: list[str]) -> list[str]:
    """The report as lines: a kind a line where any of its rows was asked, then each fact not read."""
    out = []
    asked = {k: v for k, v in cov["kinds"].items() if v["rows"]}
    for kind in sorted(asked):
        v = asked[kind]
        rest = f"; {v['rows_not_asked']} more of its rows not asked" if v["rows_not_asked"] else ""
        out.append(f"{kind}: {v['read']} of {v['facts']} checked facts read again in {v['rows']} rows{rest}")
    for f in cov["not_read"]:
        out.append(f"  not read: {f['parcel']}/{f['row']}: {f['text']}")
    quiet = sorted(k for k, v in cov["kinds"].items() if not v["rows"] and v["facts_not_asked"])
    if quiet:
        out.append(f"not asked: {len(quiet)} kinds with checked facts and no result given ({', '.join(quiet)})")
    for path in passed:
        out.append(f"passed over, no list of rows with their phrases: {path}")
    total = sum(v["facts"] for v in asked.values())
    out.append(f"{sum(v['read'] for v in asked.values())} of {total} checked facts in the rows asked lie inside a "
               "phrase a reader found")
    return out


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "--self-test":
        return self_test()
    args = argv[1:]
    report = None
    if "--report" in args:
        i = args.index("--report")
        if i + 1 >= len(args):
            raise SystemExit("--report takes a path")
        report = args[i + 1]
        del args[i:i + 2]
    if len(args) < 2:
        raise SystemExit((__doc__ or "").split("\n\n")[2])
    with open(args[0], encoding="utf-8") as fh:
        golden = json.load(fh)
    found, passed = results(args[1:])
    cov = coverage(golden, found)
    for line in say(cov, passed):
        print(line)
    if report:
        with open(report, "w", encoding="utf-8") as fh:
            json.dump({**cov, "passed_over": passed}, fh, indent=1, ensure_ascii=False)
    return 0


def self_test(quiet: bool = False) -> int:
    """The count on a made-up golden file and results; 0 where every check holds."""
    import os
    import tempfile
    golden = {"parcels": {
        "p": {"checked": {"k": [{"text": "60 wells", "source": "s"}, {"text": "a median 1,218 ft", "source": "s"},
                                {"text": "the nearest 0.2 mi away", "source": "s"},
                                {"text": "60 wells; the nearest 0.2 mi away", "source": "s"},
                                {"text": "60 wells; 4 of them deeper", "source": "s"}],
                          "j": [{"text": "3 quakes", "source": "s"}], "empty": []}},
        "q": {"checked": {"k": [{"text": "11 wells", "source": "s"}]}}}}
    fails = []

    def ok(cond: bool, what: str, got: object = None) -> None:
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    with tempfile.TemporaryDirectory() as d:
        a, b, c = (os.path.join(d, n) for n in ("a.json", "b.json", "c.json"))
        with open(a, "w", encoding="utf-8") as fh:
            json.dump([{"parcel": "p", "row": "k", "found": ["60 wells completed 2014–2026, a median 1,218 ft"],
                        "not_found": ["the nearest 0.1 mi away"], "agrees": False}], fh)
        with open(b, "w", encoding="utf-8") as fh:
            json.dump([{"parcel": "p", "row": "k", "found": ["the nearest 0.2 mi away at 871 ft"], "agrees": True},
                       {"parcel": "q", "row": "k", "silent_as_read": True, "row_silent": True, "agrees": True}], fh)
        with open(c, "w", encoding="utf-8") as fh:
            json.dump({"p": {"n": 60, "median": 1218}}, fh)
        found, passed = results([a, c])
        cov = coverage(golden, found)
        ok(passed == [c] and cov["kinds"]["k"] == {"facts": 5, "read": 2, "not_read": 3, "rows": 1,
                                                    "rows_not_asked": 1, "facts_not_asked": 1}
           and cov["not_read"][0] == {"parcel": "p", "row": "k", "text": "the nearest 0.2 mi away"},
           "a fact is read where it lies whole inside a phrase found; a phrase the row does not hold reads nothing; "
           "a result with no rows is passed over", cov["kinds"]["k"])
        found, passed = results([a, b])
        cov = coverage(golden, found)
        ok(cov["kinds"]["k"]["read"] == 4 and cov["kinds"]["k"]["not_read"] == 2 and not passed
           and cov["not_read"] == [{"parcel": "p", "row": "k", "text": "60 wells; 4 of them deeper"},
                                   {"parcel": "q", "row": "k", "text": "11 wells"}]
           and cov["kinds"]["j"] == {"facts": 0, "read": 0, "not_read": 0, "rows": 0, "rows_not_asked": 1,
                                     "facts_not_asked": 1},
           "two readers of one row share its facts, and a fact of two clauses is read where each lies in a phrase, "
           "not where one does; a row read as silent leaves its fact not read; a kind no result names is not asked",
           cov)
        lines = say(cov, passed)
        ok(lines[0] == "k: 4 of 6 checked facts read again in 2 rows" and lines[2] == "  not read: q/k: 11 wells"
           and lines[3] == "not asked: 1 kinds with checked facts and no result given (j)"
           and lines[-1] == "4 of 6 checked facts in the rows asked lie inside a phrase a reader found",
           "the report: a kind a line, each fact not read, the kinds not asked", lines)
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's checks "
              f"{'hold' if not fails else 'fail: ' + '; '.join(fails)}")
    return len(fails)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
