"""
knowledge — the ACRE Proprietary Knowledge Network: everything a workspace
learns by working its sites — the utility's, the district's, the CCN
holder's, the city's and TxDOT's answers, the lookups verified with their
sources, the offers accepted and refused and the prices they settled at,
the reasons sites were rejected or closed, how long each stage and each
deliverable took, and what the data room's documents turned up — kept as
structured entries and read back as intelligence: by authority (what Oncor
has answered, in how many days, at what megawatts), by county (what land
has settled at, how long a deal takes, why deals die) and for one parcel
(what the network already knows about the utility, the district and the
county this tract sits in).

Two views. The workspace's own view carries its entries with the parcel
each came from. The pooled view — open to the workspaces that share into
it, and built only from them — carries county and authority aggregates:
counts, medians and ranges at three entries or more, never a parcel, a
workspace, a name, a reason's text or the price of one deal. Nothing here
reads an owner: the entries are the platform's own records of what was
asked, answered, offered and decided.
"""
from __future__ import annotations
import json, os, statistics, sys

_ETL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "etl")
if _ETL not in sys.path:                                  # this module is loaded by itself too, without app.py's path
    sys.path.append(_ETL)
import ccnprovider                                        # noqa: E402
import elecprovider                                       # noqa: E402
import present                                            # noqa: E402
import texasday                                           # noqa: E402

KINDS = {"utility_response": "Utility capacity response", "district_response": "Groundwater district response", "will_serve": "Water will-serve", "sewer_will_serve": "Sewer will-serve",
         "zoning": "Zoning and entitlement answer", "access": "TxDOT access answer", "title": "Title commitment read", "research": "Verified lookup", "offer": "Offer decided",
         "outcome": "Site outcome", "price": "Market fact", "duration": "Duration measured", "finding": "Document finding"}
REQUEST_KIND = {"power": "utility_response", "water": "district_response", "water_ccn": "will_serve", "sewer": "sewer_will_serve", "zoning": "zoning", "access": "access", "title": "title"}
POOL_MIN = 3
STAGE_ORDER = ("identified", "viewed", "contacted", "interested", "loi", "diligence", "rejected", "closed")


def _n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _loads(s):
    try:
        return json.loads(s) if s else None
    except (TypeError, json.JSONDecodeError):
        return None


def _day(ts) -> str | None:
    return texasday.day(ts) if ts else None


def _median(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def _by_count(said: dict[str, int]) -> list[tuple[str, int]]:
    return sorted(said.items(), key=lambda kv: -kv[1])


def _rng(xs: list) -> list | None:
    xs = [x for x in xs if x is not None]
    return [round(min(xs), 1), round(max(xs), 1)] if xs else None


# ------------------------------------------------------------------ entries --

def entries(q, ws_id: int) -> list[dict]:
    """Every structured thing the workspace has learned, from its own tables.
    `q(sql, args)` returns rows as dicts."""
    import verify
    out: list[dict] = []
    for r in q("select * from requests where workspace_id=? and status='verified'", (ws_id,)):
        res = verify.structured(r["kind"], _loads(r.get("result_json"))) or {}
        days = round((r["response_at"] - r["sent_at"]) / 86400, 1) if r.get("response_at") and r.get("sent_at") else None
        out.append({"kind": REQUEST_KIND.get(r["kind"], r["kind"]), "county": r["county"], "apn": r["apn"],
                    "authority": ccnprovider.said(r.get("authority"), "or"),      # one of two holders answered
                    "when": _day(r.get("response_at") or r.get("updated")),
                    "days": days, "fields": {k: v for k, v in res.items() if v not in (None, "")}, "source": "verification request"})
    for r in q("select * from research where workspace_id=? and status='verified'", (ws_id,)):
        out.append({"kind": "research", "county": r["county"], "apn": r["apn"], "authority": r.get("authority") or "", "when": _day(r.get("verified_at") or r.get("updated")), "days": None,
                    "fields": {"component": r.get("component"), "question": r.get("question"), "answer": r.get("answer"), "source": r.get("source")}, "source": "research plan"})
    for o in q("select * from offers where workspace_id=? and status in ('accepted','rejected','expired')", (ws_id,)):
        per = round(o["price"] / o["acres"]) if o.get("acres") and o.get("price") else None
        days = round(((o.get("responded_at") or o.get("updated") or 0) - (o.get("sent_at") or o.get("created") or 0)) / 86400, 1) if o.get("sent_at") or o.get("created") else None
        out.append({"kind": "offer", "county": o["county"], "apn": o["apn"], "authority": "", "when": _day(o.get("responded_at") or o.get("updated")), "days": days,
                    "fields": {"letter": o["kind"], "direction": o["direction"], "status": o["status"], "price": o["price"], "per_acre": per, "acres": o.get("acres")}, "source": "acquisition CRM"})
    sites = q("select s.*, p.use as project_use from sites s left join projects p on p.id=s.project_id where s.workspace_id=?", (ws_id,))
    for s in sites:
        if s.get("stage") in ("rejected", "closed"):
            out.append({"kind": "outcome", "county": s["county"], "apn": s["apn"], "authority": "", "when": _day(s.get("stage_at")), "days": round((s["stage_at"] - s["added"]) / 86400, 1) if s.get("stage_at") and s.get("added") else None,
                        "fields": {"stage": s["stage"], "reason": s.get("stage_reason"), "use": s.get("project_use"), "readiness": s.get("readiness"), "verdict": s.get("verdict")}, "source": "pipeline"})
        ev = q("select at, text from site_events where site_id=? and kind='stage' order by at", (s["id"],))
        marks = [(s.get("added") or 0, "identified")]
        for e in ev:
            t = str(e.get("text") or "")
            if " → " in t:
                marks.append((e["at"], t.split(" → ", 1)[1].split(":")[0].strip()))
        for (t0, st), (t1, nxt) in zip(marks, marks[1:]):
            if t0 and t1 and t1 >= t0 and st in STAGE_ORDER and nxt in STAGE_ORDER:
                out.append({"kind": "duration", "county": s["county"], "apn": s["apn"], "authority": "", "when": _day(t1), "days": round((t1 - t0) / 86400, 1),
                            "fields": {"what": f"stage {st}", "from": st, "to": nxt, "use": s.get("project_use")}, "source": "pipeline"})
    for m in q("select * from market_facts where workspace_id=?", (ws_id,)):
        out.append({"kind": "price", "county": m["county"], "apn": m["apn"], "authority": m.get("source") or "", "when": m.get("date") or _day(m.get("created")), "days": None,
                    "fields": {"kind": m["kind"], "price": m["price"], "per_acre": m.get("per_acre"), "acres": m.get("acres"), "licence": m.get("licence")}, "source": "market feed"})
    for d in q("select * from documents where workspace_id=?", (ws_id,)):
        fs = _loads(d.get("findings_json")) or []
        out.append({"kind": "finding", "county": d["county"], "apn": d["apn"], "authority": "", "when": _day(d.get("uploaded")), "days": None,
                    "fields": {"document": d["kind"], "findings": [f.get("label") for f in fs if f.get("label")], "severities": [f.get("severity") for f in fs if f.get("severity")]}, "source": "data room"})
    for t in q("select * from tasks where workspace_id=? and done_at is not null and kind in ('title','survey','feasibility','closing','earnest','send')", (ws_id,)):
        out.append({"kind": "duration", "county": t["county"], "apn": t["apn"], "authority": "", "when": _day(t["done_at"]), "days": round((t["done_at"] - t["created"]) / 86400, 1),
                    "fields": {"what": f"task {t['kind']}", "from": t["kind"], "to": "done"}, "source": "tasks"})
    return out


# ---------------------------------------------------------------- aggregate --

def aggregate(ents: list[dict], pooled: bool = False) -> dict:
    """By authority and by county. The pooled form keeps counts, medians and
    ranges at POOL_MIN entries or more and drops every parcel, reason and text.
    (2026-12-28: what a person had typed for a year in service, a zoning process or a permit went out pooled too, and
    a range, a median or a count of one entry or two, which is another customer's own.)"""
    def told(xs: list, of):
        """A median or a range; in the pooled form of POOL_MIN figures or more."""
        return None if pooled and sum(x is not None for x in xs) < POOL_MIN else of(xs)

    def count(n: int) -> int | None:
        """A count; in the pooled form none under POOL_MIN, and none is not nought."""
        return None if pooled and n < POOL_MIN else n

    def typed(xs: set) -> list:
        return [] if pooled else sorted(xs)[:6]

    auth: dict[str, dict] = {}
    for e in ents:
        if e["kind"] not in ("utility_response", "district_response", "will_serve", "sewer_will_serve", "zoning", "access", "title") or not e.get("authority"):
            continue
        a = auth.setdefault(e["authority"], {"authority": e["authority"], "kind": e["kind"], "n": 0, "days": [], "counties": {}, "mw": [], "afy": [], "stations": set(), "in_service": set(), "processes": set(), "permits": set(), "gpd": [], "last": None})
        a["n"] += 1; a["days"].append(e.get("days")); a["counties"][e["county"]] = a["counties"].get(e["county"], 0) + 1; a["last"] = max(a["last"] or "", e.get("when") or "")
        f = e.get("fields") or {}
        if _n(f.get("mw")) is not None: a["mw"].append(_n(f.get("mw")))
        if _n(f.get("afy")) is not None: a["afy"].append(_n(f.get("afy")))
        if _n(f.get("gpd")) is not None: a["gpd"].append(_n(f.get("gpd")))
        for k, s in (("station", "stations"), ("in_service", "in_service"), ("process", "processes"), ("zoning", "processes"), ("kind", "permits"), ("permit", "permits")):
            if f.get(k):
                a[s].add(str(f[k]))
    by_auth = {}
    for k, a in auth.items():
        if pooled and a["n"] < POOL_MIN:
            continue
        by_auth[k] = {"authority": k, "kind": a["kind"], "label": KINDS.get(a["kind"], a["kind"]), "n": a["n"],
                      "median_days": told(a["days"], _median), "days_range": told(a["days"], _rng),
                      "counties": sorted(c for c, n in a["counties"].items() if count(n)),
                      "mw": told(a["mw"], _rng), "afy": told(a["afy"], _rng),
                      "gpd": told(a["gpd"], _rng), "stations": typed(a["stations"]),
                      "in_service": typed(a["in_service"]), "processes": typed(a["processes"]),
                      "permits": typed(a["permits"]), "last": None if pooled else a["last"]}
    cty: dict[str, dict] = {}
    for e in ents:
        c = cty.setdefault(e["county"], {"county": e["county"], "n": 0, "responses": 0, "prices": {}, "offers": {"accepted": [], "refused": 0, "days": []}, "outcomes": {"closed": 0, "rejected": 0, "reasons": {}, "days_to_decision": []},
                                         "durations": {}, "findings": {}, "research": 0, "apns": set()})
        c["n"] += 1; c["apns"].add(e["apn"]); f = e.get("fields") or {}
        if e["kind"] in ("utility_response", "district_response", "will_serve", "sewer_will_serve", "zoning", "access", "title"):
            c["responses"] += 1
        elif e["kind"] == "price" and _n(f.get("per_acre")) is not None:
            c["prices"].setdefault(f.get("kind") or "fact", []).append(_n(f.get("per_acre")))
        elif e["kind"] == "offer":
            if f.get("status") == "accepted" and _n(f.get("per_acre")) is not None:
                c["offers"]["accepted"].append(_n(f.get("per_acre")))
            elif f.get("status") in ("rejected", "expired"):
                c["offers"]["refused"] += 1
            if e.get("days") is not None:
                c["offers"]["days"].append(e["days"])
        elif e["kind"] == "outcome":
            c["outcomes"][f.get("stage")] = c["outcomes"].get(f.get("stage"), 0) + 1
            if f.get("reason"):
                key = str(f["reason"]).strip()[:80]
                c["outcomes"]["reasons"][key] = c["outcomes"]["reasons"].get(key, 0) + 1
            if e.get("days") is not None:
                c["outcomes"]["days_to_decision"].append(e["days"])
        elif e["kind"] == "duration":
            c["durations"].setdefault(f.get("what") or "?", []).append(e.get("days"))
        elif e["kind"] == "finding":
            for lab in f.get("findings") or []:
                c["findings"][lab] = c["findings"].get(lab, 0) + 1
        elif e["kind"] == "research":
            c["research"] += 1
    by_cty = {}
    for k, c in cty.items():
        if pooled and c["n"] < POOL_MIN:
            continue
        prices = {pk: {"n": len(v), "median_per_acre": _median(v), "range_per_acre": _rng(v)} for pk, v in c["prices"].items() if not pooled or len(v) >= POOL_MIN}
        acc = c["offers"]["accepted"]
        why = [] if pooled else present.commonest(_by_count(c["outcomes"]["reasons"]), 5)
        by_cty[k] = {"county": k, "n": c["n"], "parcels": len(c["apns"]) if not pooled else None,
                     "responses": count(c["responses"]), "research": count(c["research"]), "prices": prices,
                     "offers": {"accepted": count(len(acc)), "refused": count(c["offers"]["refused"]),
                                "median_accepted_per_acre": told(acc, _median), "accepted_range": told(acc, _rng),
                                "median_days": told(c["offers"]["days"], _median)},
                     "outcomes": {"closed": count(c["outcomes"].get("closed", 0)),
                                  "rejected": count(c["outcomes"].get("rejected", 0)),
                                  "median_days_to_decision": told(c["outcomes"]["days_to_decision"], _median),
                                  "reasons": why},
                     "durations": {w: {"n": len(v), "median_days": _median(v), "range_days": _rng(v)} for w, v in c["durations"].items() if not pooled or len(v) >= POOL_MIN},
                     "findings": present.commonest([(lab, n) for lab, n in _by_count(c["findings"])
                                                    if not pooled or n >= POOL_MIN], 8)}
    kinds = {}
    for e in ents:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    return {"by_authority": by_auth, "by_county": by_cty, "n": len(ents),
            "kinds": {k: n for k, n in kinds.items() if count(n)}, "pooled": pooled, "pool_min": POOL_MIN if pooled else None}


# ----------------------------------------------------------------- for a site --

def _matches(name: str | None, authority: str) -> bool:
    if not name or str(name).upper() in ("NONE", "NULL"):
        return False
    parts = [p.strip().lower() for p in str(name).replace("/", "|").split("|") if p.strip()]
    a = authority.lower()
    return any(p and (p in a or a in p) for p in parts)


def for_site(agg: dict, overview: dict, county: str, pooled: dict | None = None) -> dict:
    """What the network knows that bears on this parcel: the authorities that
    serve it and the county it sits in — from the workspace's own entries and,
    where the workspace shares, the pooled aggregates beside them."""
    o = overview or {}
    power = o.get("electric_utilities") or []              # each as the maps write it, and as people call it
    names = [("utility", "|".join([*power, *map(elecprovider.spelled, power)]) or o.get("electric_utility")),
             ("district", o.get("gcd")), ("water", o.get("water_ccn")), ("sewer", o.get("sewer_ccn")),
             ("city", f"City of {str(o.get('in_city')).title()}" if o.get("in_city") and str(o["in_city"]).upper() != "NONE" else None),
             ("city", f"City of {str(o.get('etj_of')).title()}" if o.get("etj_of") and str(o["etj_of"]).upper() != "NONE" else None)]
    auths = []
    for role, nm in names:
        for a in (agg.get("by_authority") or {}).values():
            if _matches(nm, a["authority"]):
                auths.append({"role": role, **a, "pooled": False})
        for a in ((pooled or {}).get("by_authority") or {}).values():
            if _matches(nm, a["authority"]) and not any(x["authority"] == a["authority"] and not x["pooled"] for x in auths):
                auths.append({"role": role, **a, "pooled": True})
    c = (agg.get("by_county") or {}).get(county)
    cp = ((pooled or {}).get("by_county") or {}).get(county)
    n = sum(a["n"] for a in auths) + (c["n"] if c else 0)
    return {"n": n, "authorities": auths, "county": c, "county_pooled": cp, "shares": pooled is not None}


def facts(kn: dict | None) -> list[str]:
    if not kn:
        return []
    out = []
    for a in kn.get("authorities") or []:
        line = f"{a['authority']} has answered {a['n']} {a['label'].lower()}{'s' if a['n'] != 1 else ''}"
        if a.get("median_days") is not None:
            line += f" in a median {a['median_days']:.0f} days"
        if a.get("mw"):
            line += f", {a['mw'][0]:,.0f}–{a['mw'][1]:,.0f} MW confirmed" if a["mw"][0] != a["mw"][1] else f", {a['mw'][0]:,.0f} MW confirmed"
        if a.get("afy"):
            line += f", {a['afy'][0]:,.0f}–{a['afy'][1]:,.0f} AF/yr" if a["afy"][0] != a["afy"][1] else f", {a['afy'][0]:,.0f} AF/yr"
        if a.get("in_service"):
            line += f", in service {', '.join(a['in_service'][:3])}"
        if a.get("processes"):
            line += f" ({'; '.join(a['processes'][:3])})"
        out.append(line + (" — the pooled network, not this workspace" if a.get("pooled") else " — this workspace's own file") + ".")
    c = kn.get("county")
    if c:
        bits = []
        if c["offers"]["accepted"]:
            bits.append(f"{c['offers']['accepted']} offer(s) accepted at a median {c['offers']['median_accepted_per_acre']:,.0f} an acre" if c["offers"].get("median_accepted_per_acre") else f"{c['offers']['accepted']} offer(s) accepted")
        if c["offers"]["refused"]:
            bits.append(f"{c['offers']['refused']} refused")
        for pk, p in (c.get("prices") or {}).items():
            if p.get("median_per_acre"):
                bits.append(f"{p['n']} {pk} fact(s) at a median ${p['median_per_acre']:,.0f} an acre")
        oc = c["outcomes"]; why = present.named(oc.get("reasons") or [])
        if oc["closed"] or oc["rejected"]:
            bits.append(f"{oc['closed']} site(s) closed and {oc['rejected']} rejected" + (f" (median {oc['median_days_to_decision']:.0f} days to the decision)" if oc.get("median_days_to_decision") is not None else "")
                        + (f"; the reasons: {'; '.join(r for r, _ in why[:3])}" if why else ""))
        for w, d in list((c.get("durations") or {}).items())[:3]:
            bits.append(f"{w} ran a median {d['median_days']:.0f} days (n={d['n']})")
        if found := present.named(c.get("findings") or []):
            bits.append("documents turned up " + ", ".join(f"{lab} ×{n}" for lab, n in found[:3]))
        if bits:
            out.append(f"{c['county']} County on this workspace's file: " + "; ".join(bits) + ".")
    cp = kn.get("county_pooled")
    if cp:
        bits = []
        if cp["offers"].get("median_accepted_per_acre"):
            bits.append(f"offers accepted at a median ${cp['offers']['median_accepted_per_acre']:,.0f} an acre (n={cp['offers']['accepted']})")
        if ends := [f"{cp['outcomes'][k]} {k}" for k in ("closed", "rejected") if cp["outcomes"][k]]:
            bits.append(" and ".join(ends) + " across the network")
        for w, d in list((cp.get("durations") or {}).items())[:2]:
            bits.append(f"{w} a median {d['median_days']:.0f} days (n={d['n']})")
        if bits:
            out.append(f"{cp['county']} County across the pooled network: " + "; ".join(bits) + ".")
    return out


def summary(kn: dict | None) -> str | None:
    if not kn or not kn.get("n"):
        return None
    return f"{kn['n']} entr{'y' if kn['n'] == 1 else 'ies'} bear on this parcel — {len(kn.get('authorities') or [])} authorit{'y' if len(kn.get('authorities') or []) == 1 else 'ies'} on file"


def flat(ents: list[dict]) -> list[dict]:
    """The entries as flat rows for a CSV or a JSON export."""
    rows = []
    for e in ents:
        row = {"kind": e["kind"], "label": KINDS.get(e["kind"], e["kind"]), "county": e["county"], "apn": e["apn"], "authority": e.get("authority") or "", "when": e.get("when") or "", "days": e.get("days"), "source": e.get("source") or ""}
        for k, v in (e.get("fields") or {}).items():
            row[f"f_{k}"] = "; ".join(str(x) for x in v) if isinstance(v, list) else v
        rows.append(row)
    return rows
