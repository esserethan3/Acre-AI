#!/usr/bin/env python3
"""
gate_table — every rule the engine gates on, with its citation, in one table:

    python3 platform/bulk/gate_table.py            # writes platform/docs/gates.md

Walks county_rules.yaml and lists every node that carries a `provenance`
block — the state rules, and per county the lot-size rules, groundwater
districts, live feeds and specials — with the value it governs, the
verification status, the severity, the source type, the source and the
as-of date. The summary at the top counts what is VERIFIED against what is
not, so "correct and cite every hard gate" has a number attached and a
list to work. A rule marked UNVERIFIED here is one the engine refuses to
score on; this page says which ones those are and where the document is.
"""
from __future__ import annotations
import os, sys
from collections import Counter
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
try:
    import yaml
except ImportError:
    raise SystemExit("PyYAML missing — pip install PyYAML")

import landspec  # noqa: E402

RULES = os.path.join(ROOT, "county_rules.yaml")
DEST = os.path.join(ROOT, "platform", "docs", "gates.md")


def walk(node, path: str, out: list) -> None:
    """Every dict with a provenance block, with the value beside it."""
    if isinstance(node, dict):
        prov = node.get("provenance")
        if isinstance(prov, dict):
            value = node.get("value")
            if value is None:
                for k in ("min_lot_acres", "district_name", "name", "rule", "statute"):
                    v = node.get(k)
                    if isinstance(v, dict):
                        v = v.get("value")
                    if v is not None:
                        value = v
                        break
            out.append({"path": path, "value": value, "status": prov.get("status"), "severity": prov.get("severity"),
                        "source_type": prov.get("source_type"), "source": prov.get("source_url") or prov.get("source_note") or prov.get("note", "")[:80],
                        "as_of": landspec.read_on(prov)})
        for k, v in node.items():
            if k != "provenance":
                walk(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk(v, f"{path}[{i}]", out)


def _cell(v) -> str:
    s = "" if v is None else str(v)
    return s.replace("|", "\\|").replace("\n", " ").strip()


def render() -> tuple[str, "Counter"]:
    """(page text, status counts) — no write, so a test can compare the committed
    page against what this would produce. The header carries today's date, so a
    comparison has to normalise that line rather than the whole page."""
    with open(RULES, encoding="utf-8") as fh:
        spec = yaml.safe_load(fh)
    sections = [("State rules", spec.get("state_rules") or {})]
    for c in spec.get("counties") or []:
        sections.append((f"{c.get('name')} County ({c.get('fips')})", c))
    lines = ["# Gates and their citations", "",
             f"Generated {date.today().isoformat()} from `county_rules.yaml` (spec {spec.get('spec_version')}, "
             f"{len(spec.get('counties') or [])} counties) by `platform/bulk/gate_table.py`. Every node that carries a "
             "provenance block is a row: what it governs, whether it is verified, how much it matters, and where "
             "the document is. UNVERIFIED rows are the ones the engine refuses to score on and the ones to close first.", ""]
    total = Counter()
    per = []
    body = []
    for title, node in sections:
        rows: list = []
        walk(node, "", rows)
        if not rows:
            continue
        st = Counter(r["status"] or "—" for r in rows)
        load = Counter((r["status"] or "—") for r in rows if str(r["severity"]).upper() in ("MATERIAL", "BLOCKING"))
        total.update(st)
        per.append((title, len(rows), st.get("VERIFIED", 0), sum(v for k, v in st.items() if k != "VERIFIED"),
                    sum(v for k, v in load.items() if k != "VERIFIED")))
        body += [f"## {title}", "", f"{len(rows)} cited nodes — " + ", ".join(f"{k} {v}" for k, v in sorted(st.items())), "",
                 "| governs | value | status | severity | source type | source | as of |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            src = _cell(r["source"])
            if src.startswith("http"):
                src = f"[{src[:60]}…]({src})" if len(src) > 60 else f"[{src}]({src})"
            body.append(f"| `{_cell(r['path'])}` | {_cell(r['value'])[:60]} | {_cell(r['status'])} | {_cell(r['severity'])} | "
                        f"{_cell(r['source_type'])} | {src} | {_cell(r['as_of'])} |")
        body.append("")
    lines += ["## Summary", "", "| section | cited nodes | verified | not verified | not verified and load-bearing |",
              "|---|---:|---:|---:|---:|"]
    for title, n, ok, bad, load in per:
        lines.append(f"| {title} | {n} | {ok} | {bad} | {load} |")
    lines += ["", "Totals: " + ", ".join(f"{k} {v}" for k, v in sorted(total.items())) + ".", ""]
    return "\n".join(lines + body), total


def main() -> None:
    text, total = render()
    with open(DEST, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote {DEST}: {sum(total.values())} cited nodes — " + ", ".join(f"{k} {v}" for k, v in sorted(total.items())))


if __name__ == "__main__":
    main()
