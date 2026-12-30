#!/usr/bin/env python3
"""
roll_diff — what changed in the appraisal roll between two StratMap vintages,
stamped on the current county file: the observed signals a non-disclosure
state gives up nowhere else.
    python3 platform/bulk/roll_diff.py --county Llano [--vintage 2024]
    python3 platform/bulk/roll_diff.py --all
Downloads the older vintage's county file from TxGIO (the same API and the
same converter as the statewide pull), converts it in a scratch directory —
never over cad_local/<County>.json — keys both rolls by APN and stamps, per
parcel on the current roll:
    parcel.roll_prev          the older vintage's date, "2024-02", on every
                              parcel the pass compared
    parcel.roll_new           True where the account is not in the older roll —
                              a split, a plat, a renumbering; False where it is
    parcel.roll_owner_changed True where the owner on the roll differs
                              materially from the older vintage (names
                              normalised: case, punctuation, ET UX / ET AL /
                              TRUSTEE / JR suffixes, word order); False where
                              the same people or entity hold it
    parcel.roll_acres_prev    the older vintage's acreage, only where it differs
                              from today's by more than 5% — a cut-off or an
                              added tract
    parcel.roll_new_1mi       accounts new since the older roll within a mile
                              (this parcel excluded) — a plat filing shows up
                              here before any house does
    parcel.roll_turnover_1mi_pct  the share of parcels within a mile, present
                              in both rolls, whose owner changed — how fast the
                              neighbourhood is trading, without a sale price
Tenure (--tenure): the same comparison against the earliest vintages the
catalogue holds, stamped as a bracket rather than a flag, so "held N+
years" is a measured floor:
    ownership.tenure_min_years   the owner of record is unchanged since this
                                 many years ago (the oldest vintage that
                                 still shows the same owner)
    ownership.tenure_max_years   the owner changed between the vintages, so
                                 the hold is shorter than this
    ownership.tenure_basis       "unchanged since 2019-03" / "changed between
                                 2019-03 and 2022-07" / "new account since 2022-07"
    ownership.tenure_checked     the vintages compared, "2019,2022"
A vintage is compared only when it holds at least a fifth of today's
parcels, by id or by centroid and acreage, and names an owner on at least
half of its own (Hood's and Roberts's files name none; Denton's 2022 file
carries no id on any row and matches by place alone). Where a vintage
matched by place and not by id, a parcel it does not hold gets no bracket
rather than "new account" — a redrawn boundary looks the same. A county no
vintage compares with has any earlier bracket taken off and the ledger says
why. The roll_* stamps from the 2024 comparison are not touched.

A county summary (parcels in each roll, new, gone, owner changes) goes to
cad_local/.roll_diff.json. The owner names themselves are compared and
discarded; nothing stamped names a person. Harris County is filed in two
shapefiles, and its county file made before 2026-12-28 holds the first alone:
mend it (deficit_repair.py --county Harris --redo) before it is compared, or
the other half of the older roll is counted as gone. An owner change is a roll fact:
a sale, a death, a deed into a trust or a corrected spelling all move it, so
the sentence says "changed hands on the roll", not "sold". The older
vintage is deleted after the diff — a second copy of every county would
not fit the disk.
"""
from __future__ import annotations
import argparse, json, math, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
import cadio                                                       # noqa: E402
from activity_bulk import counts                         # noqa: E402

SCRATCH = os.path.join(ROOT, "cad_local", "src", "roll")
LEDGER = os.path.join(ROOT, "cad_local", ".roll_diff.json")
DEFAULT_VINTAGE = 2024
ACRES_TOL = 0.05
FIELDS = ("parcel.roll_prev", "parcel.roll_new", "parcel.roll_owner_changed", "parcel.roll_acres_prev",
          "parcel.roll_new_1mi", "parcel.roll_turnover_1mi_pct")
TENURE_FIELDS = ("ownership.tenure_min_years", "ownership.tenure_max_years", "ownership.tenure_basis", "ownership.tenure_checked")
TENURE_VINTAGES = (2019, 2022)
TENURE_LEDGER = os.path.join(ROOT, "cad_local", ".tenure.json")

# what a roll appends to a name without the ownership changing
_SUFFIX = re.compile(r"\b(ET\s*UX|ET\s*AL|ETAL|ETUX|ET\s*VIR|AND\s+WIFE|&\s*WIFE|AND\s+HUSBAND|&\s*HUSBAND|TRUSTEES?|TRS?|"
                     r"JR|SR|II|III|IV|LIVING\s+TRUST|REV(OCABLE)?\s+TRUST|FAMILY\s+TRUST|TRUST|ESTATE\s+OF|EST\s+OF|"
                     r"C/O|%|ATTN)\b")
_PUNCT = re.compile(r"[^A-Z0-9 ]+")


def norm_owner(name) -> frozenset:
    """The name as a set of tokens with the roll's decorations removed, so
    'SMITH JOHN & MARY', 'SMITH, JOHN ET UX' and 'JOHN SMITH TRUSTEE' agree."""
    s = _PUNCT.sub(" ", str(name or "").upper().replace("&", " "))
    s = _SUFFIX.sub(" ", s)
    return frozenset(t for t in s.split() if len(t) > 1 or t.isdigit())


def tokens_differ(ta: frozenset, tb: frozenset) -> bool:
    """Materially different owners: the normalised token sets share less than
    half of the larger one. Empty on either side is unknown, not a change."""
    if not ta or not tb:
        return False
    return len(ta & tb) / max(len(ta), len(tb)) < 0.5


def owner_changed(a, b) -> bool:
    return tokens_differ(norm_owner(a), norm_owner(b))


def _get_json_retry(url: str, tries: int = 5) -> dict:
    """The TxGIO API resets connections under a chain's worth of calls; wait and ask again."""
    from txgio_pull import _get_json
    for attempt in range(tries):
        try:
            return _get_json(url)
        except Exception as e:                                          # URLError, ConnectionResetError, HTTPError 5xx
            if attempt == tries - 1:
                raise SystemExit(f"TxGIO API would not answer {url.split('?')[0]}: {type(e).__name__} {e}")
            time.sleep(3 * 2 ** attempt)
    return {}


def catalogue(vintage: int) -> dict:
    """The vintage's collection and its county files, listed once per
    process and kept under the scratch directory so a chain's worth of
    counties asks the API once instead of 253 times."""
    from txgio_pull import API
    os.makedirs(SCRATCH, exist_ok=True)
    cache = os.path.join(SCRATCH, f"catalogue.{vintage}.json")
    if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < 7 * 86400:
        with open(cache, encoding="utf-8") as fh:
            return json.load(fh)
    cols = [c for c in _get_json_retry(f"{API}/collections/?search=parcel")["results"]
            if "land parcel" in (c.get("name", "").lower()) and str(c.get("acquisition_date", "")).startswith(str(vintage))]
    if not cols:
        raise SystemExit(f"no StratMap Land Parcels collection for {vintage}")
    col, out, url = cols[0], [], f"{API}/resources/?collection_id={cols[0]['collection_id']}"
    while url:
        d = _get_json_retry(url)
        out += [r for r in d["results"] if "_lp.zip" in r["resource"]]
        url = d.get("next")
    cat = {"collection": col, "resources": out}
    with open(cache, "w", encoding="utf-8") as fh:
        json.dump(cat, fh)
    return cat


def collection_for(vintage: int) -> dict:
    return catalogue(vintage)["collection"]


def resource_for(county: str, col: dict) -> dict:
    cat = catalogue(int(str(col.get("acquisition_date", ""))[:4]))
    for r in cat["resources"]:
        if (r.get("area_type_name") or "").strip().lower() == county.lower():
            return r
    raise SystemExit(f"{county}: not in the {col.get('acquisition_date', '')[:7]} Land Parcels collection")


def older_roll(county: str, vintage: int, keep: bool = False) -> tuple[dict, str]:
    """APN -> (owner token set, acres, lon, lat) for the older vintage, read
    once through the converter into a scratch file that is then deleted."""
    from statewide_pull import fetch
    from stratmap_convert import convert
    col = collection_for(vintage)
    res = resource_for(county, col)
    os.makedirs(SCRATCH, exist_ok=True)
    zp = os.path.join(SCRATCH, f"{county}.{vintage}.zip")
    dest = os.path.join(SCRATCH, f"{county}.{vintage}.json")
    if not os.path.exists(dest):
        if not fetch(res["resource"], zp, expect=res.get("filesize")):
            raise SystemExit(f"{county}: the {vintage} file would not download")
        try:
            convert(county, zp, dest, keep_unkeyed=True, outlines=False)
        except Exception as e:                                  # noqa: BLE001 — a corrupt shapefile at the source
            # Harris's 2024 file is truncated inside the zip (a record the
            # reader cannot unpack); the vintage before it reads, and a diff
            # against it is worth more than no diff, so one step back is
            # tried before giving up. The row says which vintage it compared.
            if os.path.exists(dest):
                os.remove(dest)
            if vintage - 1 >= 2019:
                print(f"  {county}: the {vintage} file will not convert ({type(e).__name__}: {str(e)[:80]}) — comparing with {vintage - 1}", flush=True)
                if os.path.exists(zp):
                    os.remove(zp)
                return older_roll(county, vintage - 1, keep)
            raise SystemExit(f"{county}: the {vintage} file will not convert ({type(e).__name__})")
        finally:
            if os.path.exists(zp):
                os.remove(zp)
    old = {}
    try:
        for apn, r in cadio.iter_records(dest):
            if isinstance(r, dict):
                old[apn] = (norm_owner(r.get("_owner")), r.get("parcel.gross_acres"), r.get("location.lon"), r.get("location.lat"))
    finally:
        if not keep and os.path.exists(dest):
            os.remove(dest)
    if not old:
        # A vintage that converts to nothing is no vintage: compared as one it
        # reads as every parcel being new, which is what nine counties carried
        # for a day (Denton, Harris, Williamson, Castro, Crosby, Hood, Motley,
        # Roberts, Tyler) before the converter learned their id fields.
        if os.path.exists(dest):
            os.remove(dest)
        raise SystemExit(f"{county}: the {vintage} file converted to no parcels")
    return old, str(col.get("acquisition_date", ""))[:7]


MATCH_M = 15.0            # a parcel's centroid moves less than this between vintages of the same geometry
MATCH_ACRES = 0.05        # ... and its acreage by less than this share
PLACE_SHARE_MIN = 0.20    # a county matched by place for more than this share of its parcels was renumbered ...
AGREE_MIN = 0.50          # ... and its owners must then agree at least this often, or the vintages are not comparable
COMPARABLE_MIN = 0.20     # an older roll must hold at least this share of today's parcels, by id or by place, to be compared at all
OWNERS_MIN = 0.50         # ... and name an owner on at least this share of its own parcels: Hood's 2019 file names none


def overlap(cur: dict, old: dict, by_place: dict) -> float:
    """The share of today's parcels the older roll holds, by key or by place.
    A roll that holds almost none of them is a different county, a different
    numbering with its geometries elsewhere, or a file that converted to
    nothing — and comparing it would stamp every parcel as a new account."""
    if not cur:
        return 0.0
    return sum(1 for apn in cur if apn in old or apn in by_place) / len(cur)


def unit_by_number(cur: dict, old: dict) -> tuple[float, int]:
    """(How many of today's acres one of the older roll's is, by the parcels that both hold under one number; how many
    those are.) An older roll is measured on its outlines since 2026-12-28, and a county file made before holds the
    State's own figure: square metres in one county, square feet or the Mercator plane's acres in another. Taken for
    acres, every parcel of such a county "had other acres". 1 where the two are within MATCH_ACRES of each other at
    the middle."""
    both = ((old[apn][1], r.get("parcel.gross_acres")) for apn, r in cur.items() if apn in old)
    ratios = sorted(a1 / a0 for a0, a1 in both if isinstance(a0, (int, float)) and isinstance(a1, (int, float))
                    and a0 > 0 and a1 > 0)
    middle = ratios[len(ratios) // 2] if len(ratios) >= 3 else 1.0
    return (middle if abs(middle - 1.0) > MATCH_ACRES else 1.0), len(ratios)


def match_by_place(cur: dict, old: dict, unmatched: list) -> dict:
    """APN (current) -> APN (older) for current parcels whose key is not in
    the older roll but whose centroid and acreage are: the same parcel under
    a new number. Loving's 2025 roll lost its geo-ids and is keyed by property
    number, its 2024 roll by geo-id — nothing matches by key and everything
    matches by place. A one-to-one assignment, nearest first."""
    import math, numpy as np, shapely
    from shapely import STRtree
    cands = [(k, v) for k, v in old.items() if v[2] is not None and v[3] is not None]
    if not cands or not unmatched:
        return {}
    lat0 = sum(v[3] for _, v in cands) / len(cands)
    kx, ky = 111320.0 * math.cos(math.radians(lat0)), 110540.0
    tree = STRtree(np.asarray(shapely.points(np.asarray([v[2] for _, v in cands]) * kx,
                                             np.asarray([v[3] for _, v in cands]) * ky)))
    pts = [(apn, cur[apn]) for apn in unmatched if cur[apn].get("location.lon") is not None and cur[apn].get("location.lat") is not None]
    if not pts:
        return {}
    q = shapely.points(np.asarray([r["location.lon"] for _, r in pts]) * kx, np.asarray([r["location.lat"] for _, r in pts]) * ky)
    idx, dist = tree.query_nearest(q, max_distance=MATCH_M, return_distance=True, all_matches=False)
    pairs = sorted(zip(dist.tolist(), idx[0].tolist(), idx[1].tolist()))
    # The two vintages need not share an acreage unit: Travis's 2024 file
    # carries a planar figure 14.4x the ground acreage the enriched file was
    # corrected to. The county's median ratio over the centroid matches is
    # the unit; a pair is the same parcel when its ratio sits within 5% of it.
    ratios, tight = [], []
    for d, qi, ci in pairs:
        a0, a1 = cands[ci][1][1], pts[qi][1].get("parcel.gross_acres")
        try:
            if a0 and a1 and float(a0) > 0:
                ratios.append(float(a1) / float(a0))
                if d <= 1.0:                       # the same geometry, redrawn nowhere: the unit and nothing else
                    tight.append(ratios[-1])
        except (TypeError, ValueError):
            pass
    src = tight if len(tight) >= 3 or not ratios else ratios
    scale = sorted(src)[len(src) // 2] if src else 1.0
    out, taken = {}, set()
    for d, qi, ci in pairs:
        apn, r = pts[qi]
        okey, ov = cands[ci]
        if okey in taken or apn in out:
            continue
        a0, a1 = ov[1], r.get("parcel.gross_acres")
        try:
            if a0 and a1 and abs(float(a1) - float(a0) * scale) / (float(a0) * scale) > MATCH_ACRES:
                continue
        except (TypeError, ValueError):
            continue
        out[apn] = okey; taken.add(okey)
    out["__scale__"] = scale
    return out


def diff(cur: dict, old: dict, prev_label: str) -> tuple[dict, dict]:
    """Per-APN stamps for the current roll against the older one, and the
    county summary. `cur` is APN -> record with _owner, acres, lon, lat."""
    lons, lats, new_mask, both_mask, chg_mask, keys = [], [], [], [], [], []
    named = sum(1 for o in old.values() if o[0]) / max(len(old), 1)
    if named < OWNERS_MIN:
        return cur, {"prev": prev_label, "parcels_prev": len(old), "parcels": len(cur), "new": 0, "gone": 0, "renumbered": 0,
                     "owner_changed": 0, "status": "incomparable",
                     "why": f"the older roll names an owner on {named:.0%} of its parcels; nothing to compare"}
    by_place = match_by_place(cur, old, [apn for apn in cur if apn not in old])
    scale = by_place.pop("__scale__", 1.0)
    unit, held = unit_by_number(cur, old)
    if held > len(by_place):                                   # what most of the county says
        scale = unit
    if abs(scale - 1.0) > MATCH_ACRES:
        print(f"  acreage unit differs between vintages: the older file's figure is {1 / scale:.2f}x today's; scaled before comparing", flush=True)
    matched_old = set(by_place.values())
    # A renumbered county keeps most of its owners: when the parcels matched
    # by place disagree on the owner more often than not, the older file's
    # attributes do not sit on its geometries (Panola's 2024 file: 768 of
    # 13,485 co-located parcels agree) and no owner comparison is honest.
    agree = sum(1 for apn, okey in by_place.items() if not tokens_differ(old[okey][0], norm_owner(cur[apn].get("_owner"))))
    place_share = len(by_place) / max(len(cur), 1)
    agree_share = agree / max(len(by_place), 1)
    if place_share > PLACE_SHARE_MIN and agree_share < AGREE_MIN:
        summary = {"prev": prev_label, "parcels_prev": len(old), "parcels": len(cur), "new": 0, "gone": 0,
                   "renumbered": len(by_place), "owner_changed": 0, "status": "incomparable",
                   "why": f"{agree:,} of {len(by_place):,} parcels matched by place agree on the owner ({agree_share:.0%}); "
                          "the older file's attributes do not sit on its geometries"}
        return cur, summary
    held = overlap(cur, old, by_place)
    if held < COMPARABLE_MIN:
        summary = {"prev": prev_label, "parcels_prev": len(old), "parcels": len(cur), "new": 0, "gone": 0,
                   "renumbered": len(by_place), "owner_changed": 0, "status": "incomparable",
                   "why": f"the older roll holds {held:.0%} of today's parcels by id or place; nothing to compare"}
        return cur, summary
    for apn, r in cur.items():
        lon, lat = r.get("location.lon"), r.get("location.lat")
        o = old.get(apn)
        if o is None and apn in by_place:
            o = old[by_place[apn]]
        is_new = o is None
        changed = o is not None and tokens_differ(o[0], norm_owner(r.get("_owner")))
        r["parcel.roll_prev"] = prev_label
        r["parcel.roll_new"] = is_new
        r["parcel.roll_owner_changed"] = changed
        if o is not None:
            a0, a1 = o[1], r.get("parcel.gross_acres")
            try:
                if a0 and a1 and abs(float(a1) - float(a0) * scale) / (float(a0) * scale) > ACRES_TOL:
                    r["parcel.roll_acres_prev"] = round(float(a0) * scale, 3)
            except (TypeError, ValueError):
                pass
        # Same exposure as activity_bulk's lot count, same exclusion: a
        # quarantined shell is a geometry-only record on the wrong side of a
        # county line, and counting it as a neighbour puts phantom accounts in
        # a real parcel's within-a-mile roll movement.
        if lon is not None and lat is not None and not cadio.quarantined(r):
            lons.append(lon); lats.append(lat); keys.append(apn)
            new_mask.append(is_new); both_mask.append(not is_new); chg_mask.append(changed)
    if lons:
        lat0 = sum(lats) / len(lats)
        new_1mi, _ = counts(lons, lats, new_mask, new_mask, lat0)
        both_1mi, chg_1mi = counts(lons, lats, both_mask, chg_mask, lat0)
        for i, apn in enumerate(keys):
            cur[apn]["parcel.roll_new_1mi"] = int(new_1mi[i])
            if both_1mi[i] > 0:
                cur[apn]["parcel.roll_turnover_1mi_pct"] = round(100.0 * float(chg_1mi[i]) / float(both_1mi[i]), 1)
    gone = len(set(old) - set(cur) - matched_old)
    summary = {"prev": prev_label, "parcels_prev": len(old), "parcels": len(cur),
               "new": sum(1 for r in cur.values() if r.get("parcel.roll_new")), "gone": gone,
               "renumbered": len(by_place), "place_agree_pct": round(100.0 * agree_share, 1) if by_place else None,
               "owner_changed": sum(1 for r in cur.values() if r.get("parcel.roll_owner_changed")), "status": "ok"}
    return cur, summary


def run(path: str, vintage: int = DEFAULT_VINTAGE, dry: bool = False, keep: bool = False) -> dict:
    county = os.path.basename(path).split(".")[0]
    old, prev_label = older_roll(county, vintage, keep)
    was_gz = cadio.is_gzipped(path)
    data, st = cadio.read_lite(path, ("_owner", "parcel.gross_acres", "location.lon", "location.lat"))
    cur = {k: r for k, r in data.items() if isinstance(r, dict)}
    for r in cur.values():
        for k in FIELDS:
            r.pop(k, None)
    cur, summary = diff(cur, old, prev_label)
    for r in cur.values():
        r.pop("_owner", None)                                  # compared, never re-stamped
    if summary.get("status") == "incomparable":
        print(f"  {county}: not stamped — {summary['why']}", flush=True)
        for r in cur.values():
            for k in FIELDS:
                r.pop(k, None)
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
        if was_gz:                                              # the stamp writes plain; a giant left plain is 3 GB of disk
            cadio.compress(path)
        led = {}
        if os.path.exists(LEDGER):
            with open(LEDGER, encoding="utf-8") as fh:
                led = json.load(fh)
        led[county] = dict(summary, stamped=time.strftime("%Y-%m-%d"))
        with open(LEDGER, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=1, sort_keys=True)
    return summary


def _years_ago(label: str) -> float:
    """"2019-03" -> years between that month and now."""
    y, m = int(label[:4]), int(label[5:7] or 1)
    now = time.localtime()
    return round((now.tm_year + (now.tm_mon - 0.5) / 12.0) - (y + (m - 0.5) / 12.0), 1)


def bracket(cur: dict, matched: list) -> dict:
    """Stamp every parcel's bracket from the matched older rolls — oldest
    first, each (label, old, by_place, by_id) — and count the outcomes.
    A parcel that no older roll holds is a new account only where the rolls
    share ids; where a roll matched by place alone, an unmatched parcel is as
    likely a redrawn boundary as a new account and gets no bracket. An older
    roll that holds the parcel but names no owner says nothing about it."""
    n_min = n_max = n_new = n_none = 0
    keyed = any(m[3] for m in matched)
    checked = ",".join(m[0][:4] for m in matched)
    newest = matched[-1][0]
    for apn, r in cur.items():
        mine = norm_owner(r.get("_owner"))
        unchanged_since = None; changed_after = None; newest_seen = None
        for label, old, by_place, _ in matched:                # oldest first
            o = old.get(apn) or (old.get(by_place[apn]) if apn in by_place else None)
            if o is None:
                continue
            newest_seen = label
            if not o[0]:
                continue                                         # held then, by nobody the roll names
            if tokens_differ(o[0], mine):
                changed_after = label                            # the owner then was someone else
            elif unchanged_since is None:
                unchanged_since = label                          # the same owner already held it then
                break
        if unchanged_since:
            r["ownership.tenure_min_years"] = _years_ago(unchanged_since); r["ownership.tenure_basis"] = f"owner unchanged since the {unchanged_since} roll"
            if changed_after:
                r["ownership.tenure_max_years"] = _years_ago(changed_after); r["ownership.tenure_basis"] = f"owner changed between the {changed_after} and {unchanged_since} rolls"
            n_min += 1
        elif changed_after:
            r["ownership.tenure_max_years"] = _years_ago(changed_after); r["ownership.tenure_basis"] = f"owner changed after the {changed_after} roll"; n_max += 1
        elif newest_seen is None and keyed:
            r["ownership.tenure_max_years"] = _years_ago(newest); r["ownership.tenure_basis"] = f"new account since the {newest} roll"; n_new += 1
        else:
            n_none += 1
        r["ownership.tenure_checked"] = checked
        r.pop("_owner", None)
    return {"unchanged": n_min, "changed": n_max, "new": n_new, "unbracketed": n_none}


FALLBACK_YEARS = 2        # a vintage that will not compare is stood in for by the next year's, up to this many years on


def candidate_years(vintage: int, vintages: tuple) -> list:
    """The requested vintage, then the years after it that stay short of the
    next requested one and within FALLBACK_YEARS: Harris's 2019 file will
    not convert and its 2022 file names no owner, so 2021 and 2023 stand in."""
    later = [v for v in sorted(vintages) if v > vintage]
    stop = min(later[0] if later else vintage + FALLBACK_YEARS + 1, vintage + FALLBACK_YEARS + 1)
    return list(range(vintage, stop))


def comparable(county: str, cur: dict, old: dict, label: str):
    """The (by_place, by_id) match of an older roll against today's, or None
    with the reason printed when the roll cannot be compared."""
    named = sum(1 for o in old.values() if o[0]) / max(len(old), 1)
    if named < OWNERS_MIN:
        print(f"  {county}: the {label} roll names an owner on {named:.0%} of its parcels; skipped", flush=True); return None
    by_place = match_by_place(cur, old, [apn for apn in cur if apn not in old]); by_place.pop("__scale__", None)
    agree = sum(1 for apn, okey in by_place.items() if not tokens_differ(old[okey][0], norm_owner(cur[apn].get("_owner"))))
    if len(by_place) / max(len(cur), 1) > PLACE_SHARE_MIN and agree / max(len(by_place), 1) < AGREE_MIN:
        print(f"  {county}: the {label} roll is renumbered and its owners do not sit on its geometries; skipped", flush=True); return None
    held = overlap(cur, old, by_place)
    if held < COMPARABLE_MIN:
        print(f"  {county}: the {label} roll holds {held:.0%} of today's parcels by id or place; skipped", flush=True); return None
    by_id = sum(1 for apn in cur if apn in old) / max(len(cur), 1) >= COMPARABLE_MIN
    if not by_id:
        print(f"  {county}: {len(by_place):,} of {len(cur):,} parcels matched the {label} roll by place, not by id — "
              "a parcel in neither is left without a bracket, not called new", flush=True)
    return by_place, by_id


def tenure(path: str, vintages: tuple = TENURE_VINTAGES, dry: bool = False, keep: bool = False) -> dict:
    """Bracket every parcel's hold between the vintages: unchanged since the
    oldest → tenure_min_years; changed between two → both bounds; absent from
    every older roll where the rolls share ids → a new account, tenure_max
    from the newest older roll. Each requested vintage is the first year from
    candidate_years() that downloads, converts and compares."""
    county = os.path.basename(path).split(".")[0]
    was_gz = cadio.is_gzipped(path)
    data, st = cadio.read_lite(path, ("_owner", "parcel.gross_acres", "location.lon", "location.lat"))
    cur = {k: r for k, r in data.items() if isinstance(r, dict)}
    for r in cur.values():
        for k in TENURE_FIELDS:
            r.pop(k, None)
    matched, loaded = [], 0                                      # oldest first: (label, old, by_place, by_id)
    for v in sorted(vintages):
        for year in candidate_years(v, vintages):
            try:
                old, label = older_roll(county, year, keep)
            except SystemExit as e:
                print(f"  {county}: {e}", flush=True); continue
            loaded += 1
            if any(label == m[0] for m in matched):
                break                                            # older_roll stepped back onto a vintage already compared
            found = comparable(county, cur, old, label)
            if found is None:
                continue
            matched.append((label, old) + found)
            break
    if not loaded:
        return {"status": "no_vintage", "why": "no older vintage would download or convert"}
    if matched:
        counts = bracket(cur, matched)
        summary = dict({"status": "ok", "vintages": [m[0] for m in matched], "parcels": len(cur)}, **counts)
    else:
        # Nothing compares: whatever an earlier comparison stamped comes off
        # (Hood carried "new account since the 2019-03 roll" on 27,526 parcels
        # from a vintage that names no owner) and the ledger says why, so
        # --skip-done does not ask again.
        for r in cur.values():
            r.pop("_owner", None)
        summary = {"status": "incomparable", "why": "no older roll is comparable", "parcels": len(cur)}
    if not dry:
        cadio.stamp(path, data, st, drop=TENURE_FIELDS)
        if was_gz:
            cadio.compress(path)
        led = {}
        if os.path.exists(TENURE_LEDGER):
            with open(TENURE_LEDGER, encoding="utf-8") as fh:
                led = json.load(fh)
        led[county] = dict(summary, stamped=time.strftime("%Y-%m-%d"))
        with open(TENURE_LEDGER, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=1, sort_keys=True)
    return summary


def recount(path: str, dry: bool = False) -> dict:
    """Re-derive the within-a-mile roll fields from what is already stamped.

    The per-record facts — parcel.roll_new and parcel.roll_owner_changed — were
    settled when the older roll was compared, and they do not change. Only the
    NEIGHBOUR arithmetic over them was wrong, because it counted quarantined
    shells as neighbours (county_repair marks those: geometry-only records
    filed under a county that does not contain them, clustered just across the
    line where the real border parcels are).

    So this recomputes the two aggregates locally from the stamped flags with
    the shells left out, and needs no network: a full re-run would re-download
    and re-convert a StratMap vintage per county to re-derive facts that are
    already on disk and already correct.
    """
    lite, st = cadio.read_lite(path, ("location.lon", "location.lat", "parcel.roll_new",
                                      "parcel.roll_owner_changed", "parcel.roll_prev",
                                      cadio.QUARANTINE))
    keys, lons, lats, new_mask, both_mask, chg_mask = [], [], [], [], [], []
    shells = 0
    for apn, r in lite.items():
        if cadio.quarantined(r):
            shells += 1
            continue
        if r.get("parcel.roll_prev") is None:
            continue                  # never diffed: nothing to recount
        lon, lat = r.get("location.lon"), r.get("location.lat")
        if lon is None or lat is None:
            continue
        is_new = bool(r.get("parcel.roll_new"))
        keys.append(apn); lons.append(lon); lats.append(lat)
        new_mask.append(is_new); both_mask.append(not is_new)
        chg_mask.append(bool(r.get("parcel.roll_owner_changed")))
    if not keys:
        return {"parcels": 0, "shells": shells, "status": "nothing diffed"}
    lat0 = sum(lats) / len(lats)
    new_1mi, _ = counts(lons, lats, new_mask, new_mask, lat0)
    both_1mi, chg_1mi = counts(lons, lats, both_mask, chg_mask, lat0)
    updates = {}
    for i, apn in enumerate(keys):
        u: dict = {"parcel.roll_new_1mi": int(new_1mi[i])}
        if both_1mi[i] > 0:
            u["parcel.roll_turnover_1mi_pct"] = round(100.0 * float(chg_1mi[i]) / float(both_1mi[i]), 1)
        updates[apn] = u
    if not dry:
        # drop= clears both fields from EVERY record first, so a shell that
        # used to carry a count stops carrying one.
        cadio.stamp(path, updates, st, drop=("parcel.roll_new_1mi",
                                             "parcel.roll_turnover_1mi_pct"))
    return {"parcels": len(keys), "shells": shells, "status": "ok"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--recount", action="store_true",
                    help="re-derive the within-a-mile fields from the stamped flags, "
                         "excluding quarantined shells; no download")
    ap.add_argument("--tenure", action="store_true", help=f"the tenure bracket against the {TENURE_VINTAGES} vintages instead of the roll diff")
    ap.add_argument("--counties", help="comma-separated list (with --tenure or the roll diff)")
    ap.add_argument("--skip-done", action="store_true", help="with --tenure: skip counties already in the tenure ledger")
    ap.add_argument("--vintage", type=int, default=DEFAULT_VINTAGE, help="the older StratMap year to compare against")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep", action="store_true", help="keep the converted older roll under cad_local/src/roll/")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all and not a.counties:
        ap.error("--county NAME, --counties A,B or --all")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             [os.path.join(a.cad_dir, f"{c.strip()}.json") for c in a.counties.split(",") if c.strip()] if a.counties else
             cadio.county_paths(a.cad_dir))
    if a.recount:
        for p in paths:
            c = os.path.basename(p)[:-5]
            try:
                s = recount(p, dry=a.dry_run)
            except (OSError, ValueError, cadio.Clobbered) as e:
                print(f"{c:<14} {e}"); continue
            print(f"{c:<14} recounted {s['parcels']:>8,} parcels, "
                  f"{s['shells']:>5,} shells left out  ({s['status']})", flush=True)
        return
    if a.tenure:
        done = {}
        if a.skip_done and os.path.exists(TENURE_LEDGER):
            with open(TENURE_LEDGER, encoding="utf-8") as fh:
                done = json.load(fh)
        for p in paths:
            c = os.path.basename(p)[:-5]
            if c in done:
                continue
            t0 = time.time()
            s = tenure(p, dry=a.dry_run, keep=a.keep)
            print(f"{c:<14} tenure {s.get('status')}  " + (f"{s['parcels']:>8,} parcels  unchanged {s['unchanged']:>7,}  changed {s['changed']:>7,}  new {s['new']:>7,}  no bracket {s.get('unbracketed', 0):>7,}  vintages {','.join(s['vintages'])}"
                                                          if s.get("status") == "ok" else s.get("why", "")) + f"  ({time.time() - t0:.0f}s)", flush=True)
        return
    for p in paths:
        t0 = time.time()
        try:
            s = run(p, a.vintage, a.dry_run, a.keep)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        print(f"{os.path.basename(p)[:-5]:<14} {s['parcels_prev']:>8,} -> {s['parcels']:>8,} parcels since {s['prev']}  "
              f"{s['new']:>7,} new  {s['gone']:>6,} gone  {s['renumbered']:>6,} renumbered  {s['owner_changed']:>7,} changed hands on the roll  {time.time() - t0:.0f}s",
              flush=True)


if __name__ == "__main__":
    main()
