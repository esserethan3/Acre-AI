#!/usr/bin/env python3
"""Ordinance call sheet — every blocked county, sorted by value leads, with
the office to reach and the one question that settles it.

Reads cad_local/.research_blocked.json (the ledger the research loop keeps,
gitignored) and county_rules.yaml (for the optional appendix of counties
encoded at the state floor whose county OSSF order is unread).

    python3 platform/bulk/call_sheet.py --md   > platform/docs/ordinance-call-sheet.md
    python3 platform/bulk/call_sheet.py --json > call-sheet.json
"""
import json, re, sys, os, datetime
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BLOCKED = os.path.join(ROOT, "cad_local", ".research_blocked.json")
RULES = os.path.join(ROOT, "county_rules.yaml")

PHONE = re.compile(r"(?:\(\d{3}\)\s?|\b\d{3}[-.])\d{3}[-.]\d{4}\b")
Q_SPLIT = re.compile(
    r"(ask (?:ONE|TWO|THREE) questions?:|THE ONE QUESTION(?: THAT MATTERS)?:|"
    r"One question(?: each)?:|ONE question:|The question(?: that matters)? is|"
    r"and ask (?:whether|for|if|what|how|which)|ask whether|ask for )",
    re.I,
)
WALL = re.compile(
    r"proxy|connect 502|502 on connect|unreachable|tls|does not resolve|no longer resolves|"
    r"waf|403|cloudflare|captcha|incapsula|kasada|bot filter|resets the connection|fails at connect",
    re.I,
)


def routes(entry):
    nxt = entry.get("next") or ""
    why = (entry.get("why") or "") + " " + (entry.get("pattern_note") or "")
    r = []
    if re.search(r"\b(open|fetch|browser|pull)\b", nxt, re.I) or WALL.search(why):
        r.append("Browser")
    if re.search(r"\b(call|phone)\b", nxt, re.I):
        r.append("Call")
    if re.search(r"\b(request|email|ask the county clerk|from the county clerk)\b", nxt, re.I):
        r.append("Records")
    if not r:
        r.append("Call")
    # keep the natural order: Call first when it's a call sheet
    order = {"Call": 0, "Records": 1, "Browser": 2}
    return sorted(dict.fromkeys(r), key=order.get)


def split_next(nxt, is_call_only):
    """Return (who, question) from the ledger's free-text 'next' line."""
    nxt = (nxt or "").strip()
    m = Q_SPLIT.search(nxt)
    if m:
        who = nxt[: m.start()].strip(" ,;:-")
        q = nxt[m.start():].strip()
        q = re.sub(r"^(?:and )?ask (?:ONE|TWO|THREE) questions?:\s*", "", q, flags=re.I)
        q = re.sub(r"^THE ONE QUESTION(?: THAT MATTERS)?:\s*", "", q, flags=re.I)
        q = re.sub(r"^One question(?: each)?:\s*", "", q, flags=re.I)
        q = re.sub(r"^ONE question:\s*", "", q, flags=re.I)
        q = re.sub(r"^and ask ", "ask ", q, flags=re.I)
    else:
        parts = re.split(r"(?<=[.;])\s+", nxt)
        who = parts[0] if parts else nxt
        qs = [s for s in parts[1:] if "?" in s or re.search(r"question|whether|is it measured|does the", s, re.I)]
        q = " ".join(qs) if qs else " ".join(parts[1:])
    who = re.sub(r"\s+and$", "", who.strip())
    if not re.search(r"\?|\bwhether\b|\bdoes\b|\bdo they\b|\bhas the\b|\bwhat\b|\bwhich\b|\bis it\b", q, re.I):
        q = ("Does the county's OSSF order or its ch. 232 subdivision regulations set a minimum lot area "
             "for lots on septic — above 30 TAC 285.4's acre on a well and half-acre on public water — "
             "and is it measured gross or net?" + (" (" + q + ")" if q else ""))
    if is_call_only:
        who = re.sub(r"^(?:call|contact|phone)\s+(?:the\s+)?", "", who, flags=re.I)
    return who.strip(" ,;:"), q.strip()


def blocked_rows():
    d = json.load(open(BLOCKED, encoding="utf-8"))
    rows = []
    for name, e in d.items():
        if e.get("resolved"):
            continue                    # settled from here since; the note says how
        rts = routes(e)
        who, q = split_next(e.get("next"), rts == ["Call"])
        text = " ".join(str(e.get(k) or "") for k in ("why", "next", "secondary"))
        rows.append(
            dict(
                name=name,
                leads=int(e.get("leads") or 0),
                routes=rts,
                who=who,
                question=q,
                what_to_do=(e.get("next") or "").strip(),
                known=(e.get("secondary") or "").strip(),
                why=(e.get("why") or "").strip(),
                pattern=(e.get("pattern_note") or "").strip(),
                phones=sorted(set(m.group(0) for m in PHONE.finditer(text))),
                district_item=("-" in name and not name.startswith("De ")),
            )
        )
    rows.sort(key=lambda r: (-r["leads"], r["name"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


ORDER_UNREAD = re.compile(
    r"order.*(not posted|unposted|unpublished|not online|offline|unread|not located|not reachable|not in the documentcenter|summari[sz]ed)|"
    r"(not posted|unposted|unpublished|not online|offline|unread).*order",
    re.I,
)


def appendix_rows():
    doc = yaml.safe_load(open(RULES, encoding="utf-8"))
    out = []
    for c in doc.get("counties", []):
        mats = (c.get("completeness") or {}).get("material_unverified") or []
        hits = [m for m in mats if isinstance(m, str) and ORDER_UNREAD.search(m)]
        if not hits:
            continue
        vals = {}
        for r in c.get("lot_size_rules") or []:
            vals[r.get("water_source")] = (r.get("min_lot_acres") or {}).get("value")
        out.append(
            dict(
                name=c["name"],
                well=vals.get("individual_well"),
                public=vals.get("public_water_ccn"),
                note=hits[0],
                pct=(c.get("completeness") or {}).get("pct_verified"),
            )
        )
    out.sort(key=lambda r: (r["pct"] or 0, r["name"]))
    return out


def esc(s):
    return (s or "").replace("|", "\\|").replace("\n", " ").strip()


def to_md(rows, appx):
    today = datetime.date.today().isoformat()
    total = sum(r["leads"] for r in rows)
    lines = [
        "# Ordinance call sheet",
        "",
        f"Generated {today} from the research ledger. **{len(rows)} blocked items, {total:,} value leads**, "
        "sorted by leads. Each row names who can settle it and the one question to ask; the answer either "
        "encodes the county at the state floor (30 TAC 285.4: one acre on a well, half an acre on public water) "
        "or gives the county figure. Items named `County-District` are a district rule inside an already-scored county.",
        "",
        "Route: **Call** = phone the office named; **Records** = written request to the clerk or district; "
        "**Browser** = the document is online but walled off from this environment (WAF, captcha, proxy) — "
        "a person with a normal browser can download it.",
        "",
        "| # | County / item | Leads | Route | Reach | Phone |",
        "|---:|---|---:|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['rank']} | {esc(r['name'])} | {r['leads']:,} | {' / '.join(r['routes'])} | "
            f"{esc(r['who'])[:140]} | {', '.join(r['phones'])} |"
        )
    lines += ["", "## The question for each", ""]
    for r in rows:
        lines.append(f"### {r['rank']}. {r['name']} — {r['leads']:,} leads — {' / '.join(r['routes'])}")
        lines.append("")
        if r["who"]:
            lines.append(f"**Reach:** {r['who']}" + (f" ({', '.join(r['phones'])})" if r['phones'] else ""))
            lines.append("")
        if r["question"]:
            lines.append(f"**Ask:** {r['question']}")
            lines.append("")
        lines.append(f"**Why it is blocked:** {r['why']}")
        lines.append("")
        if r["known"] and r["known"].lower() != "none used":
            lines.append(f"**Already known:** {r['known']}")
            lines.append("")
    lines += [
        "## Optional: counties that already score but depend on an order nobody has read",
        "",
        "These already score. Each rests on a county or district order that was not readable — it cannot lower "
        "the figure encoded but could raise it — and is worth a call when the phone is already in hand.",
        "",
        "| County | Well ac | Public-water ac | Verified % | Open item |",
        "|---|---:|---:|---:|---|",
    ]
    for a in appx:
        lines.append(f"| {a['name']} | {a['well']} | {a['public']} | {a['pct']} | {esc(a['note'])} |")
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    rows, appx = blocked_rows(), appendix_rows()
    if "--json" in sys.argv:
        json.dump(dict(generated=datetime.date.today().isoformat(), rows=rows, appendix=appx),
                  sys.stdout, indent=1)
    else:
        sys.stdout.write(to_md(rows, appx))
