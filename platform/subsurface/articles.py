"""Activity articles: drafts built from the records by fixed templates, held for review, never published.

WHAT AN ARTICLE IS. A short account of one development round a property: horizontal permits filed on one pad, a pad's
horizontals completed, or the completion water the area's open permits imply. Every figure in it is a fact worked out
from the scene's records, kept with the wells it rests on and how it was worked out, and set into fixed sentences.
Nothing is written by a language model, and nothing is said that a fact does not hold. An operator appears only as
its Commission number (P-5), and only where a well's own production reports carry one; no operator, lease or well
name is stored or shown. A pad is the wells whose surface locations lie within PAD_FT of one another.

THE CHECK. Before an article can be approved its facts are worked out again from the current records, and its
sentences set again from them: a figure that no longer holds stops the approval and says which.

DUPLICATES, CORRECTIONS, REVISIONS. An article is the same story when its kind and its wells are the same (its
fingerprint). Generating again leaves an unchanged story alone; a story whose facts changed becomes a new revision
(the old one superseded) carrying the changes as its corrections; an approved story that changes goes back to draft.

NEVER PUBLISHED. Approval keeps an article inside its workspace. Nothing here publishes, sends or posts anything.

Table (created when the module is bound; additive; ROLLBACK drops it):
    subsurface_articles  one revision of one story: its kind, fingerprint, status (draft, approved, rejected,
                         superseded), headline, body (facts, sentences, wells, sources, limitations), who generated and
                         who decided it (user ids), when
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import time
from typing import Any

from . import water as W

PAD_FT = 330.0
KINDS = ("permits", "completions", "water_demand")
STATUSES = ("draft", "approved", "rejected", "superseded")
BEARINGS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")

SCHEMA = """
create table if not exists subsurface_articles (id integer primary key, workspace_id integer not null,
    pid text not null, fingerprint text not null, revision integer not null, kind text not null,
    status text not null check (status in ('draft', 'approved', 'rejected', 'superseded')),
    headline text not null, body_json text not null, facts_hash text not null, store_version text,
    created_at real not null, created_by integer, decided_by integer, decided_at real, decision_note text,
    supersedes integer, corrections_json text);
create index if not exists subsurface_articles_ws on subsurface_articles (workspace_id, status);
create index if not exists subsurface_articles_fp on subsurface_articles (workspace_id, fingerprint);
"""
ROLLBACK = "drop table if exists subsurface_articles;"


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


# ------------------------------------------------------------------------------------------------- the facts --
def _get(w: dict, path: str) -> Any:
    v: Any = w
    for k in path.split("."):
        if not isinstance(v, dict):
            return None
        v = v.get(k)
    return v


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _centroid(ws: list[dict]) -> tuple[float, float]:
    pts = [(w["surface"]["x"], w["surface"]["y"]) for w in ws if w.get("surface")]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else (0.0, 0.0)


def bearing(x: float, y: float) -> str:
    ang = (math.degrees(math.atan2(x, y)) + 360.0) % 360.0
    return BEARINGS[int((ang + 22.5) // 45) % 8]


def _own(w: dict) -> bool:
    return ((w.get("production") or {}).get("monthly") or {}).get("basis") == "well" or (
        (w.get("production") or {}).get("basis") == "well")


def _liquids_to_date(w: dict) -> float | None:
    c = (w.get("production") or {}).get("cumulative") or {}
    o, k = _num(c.get("oil_bbl")), _num(c.get("condensate_bbl"))
    return None if o is None and k is None else (o or 0) + (k or 0)


def compute(fact: dict, ws: list[dict], sc: dict):
    """A fact's value worked out from the wells it rests on (and, for water, the scene's comparables)."""
    how, field, r = fact["how"], fact.get("field"), fact.get("round")
    vals = [_get(w, field) for w in ws] if field else []
    if how == "count":
        return len(ws)
    if how in ("min", "max"):
        got = [v for v in vals if v is not None]
        if not got:
            return None
        v = min(got) if how == "min" else max(got)
        return round(v / r) * r if r and _num(v) is not None else v
    if how == "count_with":
        return sum(1 for v in vals if v not in (None, 0, ""))
    if how == "count_positive":
        return sum(1 for v in vals if _num(v) is not None and v > 0)
    if how == "sum":
        got = [v for v in vals if _num(v) is not None]
        return None if not got else round(sum(got) / (r or 1)) * (r or 1)
    if how == "distance_mi":
        x, y = _centroid(ws)
        return round(math.hypot(x, y) / 5280.0, 1)
    if how == "bearing":
        return bearing(*_centroid(ws))
    if how == "p5":
        p5: set = set()
        for w in ws:
            if _own(w):
                p5.update(((w.get("production") or {}).get("monthly") or {}).get("operators_now") or [])
        return sorted(p5)
    if how == "units":
        units: dict = {}
        for w in ws:
            u = (w.get("landing") or {}).get("unit") or "not read"
            units[u] = units.get(u, 0) + 1
        return dict(sorted(units.items(), key=lambda kv: (-kv[1], kv[0])))
    if how == "own_count":
        return sum(1 for w in ws if _own(w))
    if how == "own_liquids":
        liq = [v for v in (_liquids_to_date(w) for w in ws if _own(w)) if v is not None]
        return None if not liq else round(sum(liq))
    if how == "water_bbl":
        gal = [_num(((w.get("completion") or {}).get("frac") or {}).get("base_water_gal")) for w in ws]
        got = [float(g) for g in gal if g is not None]
        return None if not got else round(sum(got) / W.GAL_PER_BBL / 1000.0) * 1000
    if how == "water_estimate":
        ints = W.intensity(sc["wells"])
        if not ints.get("n"):
            return None
        tot = 0.0
        for w in ws:
            L = (w.get("derived") or {}).get("lateral_horizontal_model_ft")
            if L:
                tot += W.estimate(L, ints)[fact["case"]]["bbl"]
        return round(tot / 1000.0) * 1000 if tot else None
    if how == "comparables":
        return W.intensity(sc["wells"]).get("n") or 0
    if how == "own_first":
        got = [_get(w, "dates.first_production") for w in ws if _own(w)]
        got = [v for v in got if v]
        return min(got) if got else None
    if how == "older_permits":
        return sum(1 for w in sc["wells"] if w.get("class") == "D" and w.get("horizontal")
                   and (w.get("derived") or {}).get("lateral_horizontal_model_ft")
                   and ((w.get("dates") or {}).get("permit_issued") or "") < fact["before"])
    raise KeyError(how)


def _f(fid: str, how: str, field: str | None = None, **kw) -> dict:
    return {"id": fid, "how": how, **({"field": field} if field else {}), **kw}


SPECS = {
    "permits": [
        _f("count", "count"), _f("first", "min", "dates.permit_issued"), _f("last", "max", "dates.permit_issued"),
        _f("spudded", "count_with", "dates.spud"),
        _f("lat_min", "min", "derived.lateral_horizontal_model_ft", round=10),
        _f("lat_max", "max", "derived.lateral_horizontal_model_ft", round=10),
        _f("under", "count_positive", "relation.path_under_property_plan_ft"), _f("dist_mi", "distance_mi"),
        _f("bearing", "bearing"), _f("water_low", "water_estimate", case="low"),
        _f("water_median", "water_estimate", case="median"), _f("water_high", "water_estimate", case="high"),
        _f("comparables", "comparables"),
    ],
    "completions": [
        _f("count", "count"), _f("first", "min", "dates.completed"), _f("last", "max", "dates.completed"),
        _f("lat_min", "min", "depths.lateral_ft", round=10), _f("lat_max", "max", "depths.lateral_ft", round=10),
        _f("units", "units"), _f("p5", "p5"), _f("dist_mi", "distance_mi"), _f("bearing", "bearing"),
        _f("disclosed", "count_with", "completion.frac.base_water_gal"), _f("water_bbl", "water_bbl"),
        _f("own", "own_count"), _f("own_liquids", "own_liquids"),
        _f("first_prod", "own_first"), _f("under", "count_positive",
                                                              "relation.path_under_property_plan_ft"),
    ],
    "water_demand": [
        _f("count", "count"), _f("water_low", "water_estimate", case="low"),
        _f("water_median", "water_estimate", case="median"), _f("water_high", "water_estimate", case="high"),
        _f("comparables", "comparables"), _f("first", "min", "dates.permit_issued"),
        _f("last", "max", "dates.permit_issued"),
    ],
}


def facts_of(kind: str, ws: list[dict], sc: dict) -> dict:
    specs = SPECS[kind] + ([_f("older", "older_permits", before=live_since(sc))] if kind == "water_demand" else [])
    return {f["id"]: {**f, "value": compute(f, ws, sc)} for f in specs}


# ------------------------------------------------------------------------------------------------- the words --
def _n(v) -> str:
    return "not on file" if v is None else f"{v:,}" if isinstance(v, int) else f"{v:,.1f}" if isinstance(v, float) \
        and v % 1 else f"{int(v):,}" if isinstance(v, float) else str(v)


def _plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def _span(a, b) -> str:
    return f"on {a}" if a == b else f"between {a} and {b}"


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else "none"


def _range(lo, hi, unit: str) -> str:
    if lo is None:
        return "not on file"
    return f"{_n(lo)} {unit}" if lo == hi else f"{_n(lo)} to {_n(hi)} {unit}"


def render(kind: str, F: dict, property_title: str) -> dict:
    """The headline, the standfirst and the paragraphs, set from the facts alone."""
    v = {k: f["value"] for k, f in F.items()}
    where = (f"{_n(v.get('dist_mi'))} miles {v.get('bearing')} of the property" if v.get("dist_mi")
             else "at the property")
    if kind == "permits":
        n = v["count"]
        head = (f"{n} horizontal permits filed on one pad, {where}" if n > 1 else
                f"A horizontal permit filed {where}")
        paras = [
            f"The Commission's records hold {n} horizontal drilling {_plural(n, 'permit', 'permits')} issued "
            f"{_span(v['first'], v['last'])} on one pad, {where} ({property_title}). "
            + ("None shows a spud date yet." if not v["spudded"] else
               f"{v['spudded']} {_plural(v['spudded'], 'shows', 'show')} a spud date; none a completion."),
            f"Constructed from each permit's surface and bottom-hole locations, the "
            f"{_plural(n, 'lateral runs', 'laterals run')} {_range(v['lat_min'], v['lat_max'], 'ft')}"
            + (f"; {v['under']} of {_plural(n, 'it', 'them')} would pass under the property." if v["under"] else "."),
        ]
        if v.get("water_median"):
            paras.append(
                f"If completed at the intensity the area's {v['comparables']} disclosed completions report, "
                f"{_plural(n, 'it', 'they')} would take about {_n(v['water_median'])} barrels of water "
                f"({_n(v['water_low'])} to {_n(v['water_high'])}): an estimate, not a forecast of when or whether, "
                "nor of how much would be fresh water.")
        stand = f"Issued {_span(v['first'], v['last'])}; nothing drilled on the record yet." if not v["spudded"] else \
            f"Issued {_span(v['first'], v['last'])}."
        lim = ["A permit is not a well: it may never be drilled, and permits expire.",
               "The laterals are constructed from the permits' locations, not surveyed.",
               "The held permit record carries no operator number."]
    elif kind == "completions":
        n = v["count"]
        units = v["units"] or {}
        read = {u: c for u, c in units.items() if u != "not read"}
        lead = next(iter(read), None)
        land = (f", landing in the {lead} (inferred)" if lead and read[lead] == n else "")
        head = (f"{n} horizontals completed on one pad, {where}{land}" if n > 1 else
                f"A horizontal completed {where}{land}")
        ops = v["p5"]
        paras = [
            f"{n} horizontal {_plural(n, 'well', 'wells')} on one pad {_plural(n, 'was', 'were')} completed "
            f"{_span(v['first'], v['last'])}, {where} ({property_title})"
            + (f", under operator {_plural(len(ops), 'number', 'numbers')} {', '.join(ops)} (the Commission's P-5; "
               "a person looks the name up)." if ops else "; no operator number is carried by their own reports."),
            f"{_plural(n, 'Its lateral runs', 'Their laterals run')} {_range(v['lat_min'], v['lat_max'], 'ft')} as "
            f"filed. Read against the formation tops filed nearby, {_plural(n, 'it lands', 'they land')} in "
            + _and([f"the {u} ({c})" if u != "not read" else f"a unit not read ({c})" for u, c in units.items()])
            + ": an inference, not a log pick."
            + (f" {v['under']} {_plural(v['under'], 'passes', 'pass')} under the property." if v["under"] else ""),
        ]
        if v["disclosed"]:
            paras.append(f"FracFocus disclosures for {v['disclosed']} of them report about {_n(v['water_bbl'])} "
                         "barrels of base water in all.")
        if v["own"]:
            paras.append(f"{v['own']} {_plural(v['own'], 'reports', 'report')} production of "
                         f"{_plural(v['own'], 'its', 'their')} own from "
                         f"{v['first_prod']}: {_n(v['own_liquids'])} barrels of oil and condensate to the dump's "
                         "newest month." + ("" if v["own"] == n else
                                            f" The other {n - v['own']} {_plural(n - v['own'], 'is', 'are')} on "
                                            "leases shared with other wells, whose production is the lease's and "
                                            "is not split here."))
        elif n:
            paras.append("None reports production of its own: their leases are shared with other wells, and a lease's "
                         "production is not split here.")
        stand = f"Completed {_span(v['first'], v['last'])}."
        lim = ["Production is reported by lease; a shared lease is never split among its wells here.",
               "Landing units are inferred from formation tops filed by nearby wells.",
               "Months after the production dump's newest are not held."]
    else:
        n = v["count"]
        head = f"Open permits round the property would take about {_n(v['water_median'])} barrels of completion water"
        old = v.get("older") or 0
        paras = [
            f"{n} horizontal {_plural(n, 'permit', 'permits')} within the scene, issued "
            f"{_span(v['first'], v['last'])}, {_plural(n, 'has', 'have')} no completion on file."
            + (f" {old} older {_plural(old, 'permit', 'permits')} with nothing drilled {_plural(old, 'is', 'are')} "
               "left out: issued more than two years before the records were taken, they may well have lapsed."
               if old else ""),
            f"At the intensity the area's {v['comparables']} disclosed completions report, completing "
            f"{_plural(n, 'it', 'them')} would take about {_n(v['water_median'])} barrels of water "
            f"({_n(v['water_low'])} to {_n(v['water_high'])}).",
            "The figure is a range of demand if every permit were completed as constructed; permits lapse, and an "
            "operator may supply a job with produced or recycled water. It is not a forecast of when, or whether, "
            "water would be bought.",
        ]
        stand = "An estimate of demand from open permits, for research."
        lim = ["A permit is not a well, and the share bought as fresh water is unknown.",
               "Intensity is the comparable completions' reported base water a perforated foot."]
    return {"headline": head, "standfirst": stand, "paragraphs": paras, "limitations": lim}


# ------------------------------------------------------------------------------------------------ the stories --
def pads(ws: list[dict], radius_ft: float = PAD_FT) -> list[list[dict]]:
    """Wells grouped by surface location: single linkage within radius_ft."""
    left = [w for w in ws if w.get("surface")]
    out = []
    while left:
        grp = [left.pop(0)]
        grew = True
        while grew:
            grew = False
            for w in left[:]:
                if any(math.hypot(w["surface"]["x"] - g["surface"]["x"], w["surface"]["y"] - g["surface"]["y"])
                       <= radius_ft for g in grp):
                    grp.append(w)
                    left.remove(w)
                    grew = True
        out.append(sorted(grp, key=lambda w: w["api"]))
    return sorted(out, key=lambda g: g[0]["api"])


def _retrieved(sc: dict) -> dt.date:
    ret = ((sc.get("store") or {}).get("retrieved") or (sc.get("store") or {}).get("built") or "")[:10]
    try:
        return dt.date.fromisoformat(ret)
    except ValueError:
        return dt.date.today()


def default_since(sc: dict) -> str:
    """A year before the wells store was retrieved, as the window for what counts as new."""
    return (_retrieved(sc) - dt.timedelta(days=365)).isoformat()


def live_since(sc: dict) -> str:
    """Two years before the wells store was retrieved: an older permit with nothing drilled may well have lapsed."""
    return (_retrieved(sc) - dt.timedelta(days=730)).isoformat()


def candidates(sc: dict, since: str) -> list[dict]:
    """The stories the scene's records hold since a date: a pad's new horizontal permits, a pad's new horizontal
    completions, and the open permits' water."""
    ws = sc["wells"]
    out = []
    new_permits = [w for w in ws if w.get("class") == "D" and w.get("horizontal")
                   and ((w.get("dates") or {}).get("permit_issued") or "") >= since]
    for g in pads(new_permits):
        out.append({"kind": "permits", "wells": g})
    done = [w for w in ws if w.get("class") in ("A", "B") and w.get("horizontal")
            and ((w.get("dates") or {}).get("completed") or "") >= since]
    for g in pads(done):
        out.append({"kind": "completions", "wells": g})
    live = live_since(sc)
    open_permits = [w for w in ws if w.get("class") == "D" and w.get("horizontal")
                    and (w.get("derived") or {}).get("lateral_horizontal_model_ft")
                    and ((w.get("dates") or {}).get("permit_issued") or "") >= live]
    if open_permits:
        out.append({"kind": "water_demand", "wells": sorted(open_permits, key=lambda w: w["api"])})
    return out


def _title(sc: dict) -> str:
    p = sc.get("property") or {}
    return (p.get("dossier") or {}).get("title") or p.get("title") or "the property"


def fingerprint(kind: str, apis: list[str]) -> str:
    return hashlib.sha1((kind + "|" + ",".join(sorted(apis))).encode()).hexdigest()[:16]


def facts_hash(F: dict) -> str:
    return hashlib.sha1(json.dumps({k: f["value"] for k, f in F.items()}, sort_keys=True).encode()).hexdigest()[:16]


def build(sc: dict, cand: dict, pid: str) -> dict:
    kind, ws = cand["kind"], cand["wells"]
    F = facts_of(kind, ws, sc)
    title = _title(sc)
    words = render(kind, F, title)
    apis = [w["api"] for w in ws]
    docs = []
    for d in (ws[0].get("documents") or []) if ws else []:
        docs.append({"label": d.get("label"), "url": d.get("url"), "how": "search each well's API number"
                     if str(d.get("how") or "").startswith("search API") else d.get("how")})
    dates = sorted({v for f in F.values() for v in [f["value"]] if isinstance(v, str) and v[:2] in ("19", "20")})
    return {
        "kind": kind,
        "fingerprint": fingerprint(kind, apis),
        **words,
        "facts": F,
        "facts_hash": facts_hash(F),
        "wells": apis,
        "event_dates": dates,
        "location": {"county": (sc.get("property") or {}).get("county"), "from_property_mi": F.get("dist_mi", {})
                     .get("value"), "bearing": F.get("bearing", {}).get("value")},
        "sources": docs,
        "scene_link": f"/subsurface?pid={pid}",
        "store": (sc.get("store") or {}).get("store"),
        "is_not": "a draft from the records for review: not published, not a forecast, not investment advice",
    }


def check(sc: dict, body: dict, pid: str) -> dict:
    """The article's facts worked out again from the current records; its sentences set again from them."""
    by = {w["api"]: w for w in sc["wells"]}
    missing = [a for a in body["wells"] if a not in by]
    if missing:
        return {"ok": False, "why": f"{len(missing)} of its wells are no longer in the scene", "differs": []}
    ws = [by[a] for a in body["wells"]]
    F = facts_of(body["kind"], ws, sc)
    differs = [{"fact": k, "was": body["facts"][k]["value"], "now": f["value"]} for k, f in F.items()
               if body["facts"].get(k, {}).get("value") != f["value"]]
    words = render(body["kind"], F, _title(sc))
    same_words = all(words[k] == body[k] for k in ("headline", "standfirst", "paragraphs"))
    return {"ok": not differs and same_words, "differs": differs, "sentences_hold": same_words,
            "facts_checked": len(F)}


# ----------------------------------------------------------------------------------------------------- store --
def generate(sc: dict, pid: str, since: str, q, q1, x, *, workspace_id: int, user_id) -> dict:
    """Drafts for the scene's stories: new ones inserted, changed ones revised, unchanged ones left alone."""
    made, revised, same = [], [], []
    for cand in candidates(sc, since):
        body = build(sc, cand, pid)
        cur = q1("select * from subsurface_articles where workspace_id=? and fingerprint=? and status!='superseded' "
                 "order by revision desc limit 1", (workspace_id, body["fingerprint"]))
        if cur and cur["facts_hash"] == body["facts_hash"]:
            same.append(cur["id"])
            continue
        corrections = None
        rev = 1
        if cur:
            old = json.loads(cur["body_json"])
            corrections = [{"fact": k, "was": old["facts"].get(k, {}).get("value"), "now": f["value"]}
                           for k, f in body["facts"].items() if old["facts"].get(k, {}).get("value") != f["value"]]
            rev = cur["revision"] + 1
            x("update subsurface_articles set status='superseded' where id=? and workspace_id=?",
              (cur["id"], workspace_id))
        aid = x("insert into subsurface_articles (workspace_id, pid, fingerprint, revision, kind, status, headline, "
                "body_json, facts_hash, store_version, created_at, created_by, supersedes, corrections_json) values "
                "(?, ?, ?, ?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?, ?)",
                (workspace_id, pid, body["fingerprint"], rev, body["kind"], body["headline"], json.dumps(body),
                 body["facts_hash"], body["store"], time.time(), user_id, cur["id"] if cur else None,
                 json.dumps(corrections) if corrections is not None else None))
        (revised if cur else made).append(aid)
    return {"since": since, "created": made, "revised": revised, "unchanged": same}


def summary(row: dict) -> dict:
    b = json.loads(row["body_json"])
    return {
        "id": row["id"],
        "kind": row["kind"],
        "status": row["status"],
        "revision": row["revision"],
        "headline": row["headline"],
        "standfirst": b.get("standfirst"),
        "wells": len(b.get("wells") or []),
        "event_dates": b.get("event_dates"),
        "created_at": row["created_at"],
        "decided_at": row["decided_at"],
        "decision_note": row["decision_note"],
        "corrections": json.loads(row["corrections_json"]) if row["corrections_json"] else None,
        "pid": row["pid"],
    }
