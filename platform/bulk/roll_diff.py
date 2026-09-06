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
The roll_* stamps from the 2024 comparison are not touched.

A county summary (parcels in each roll, new, gone, owner changes) goes to
cad_local/.roll_diff.json. The owner names themselves are compared and
discarded; nothing stamped names a person. An owner change is a roll fact:
a sale, a death, a deed into a trust or a corrected spelling all move it, so
the sentence says "changed hands on the roll", not "sold". The older
vintage is deleted after the diff — a second copy of every county would
not fit the disk.
"""
from __future__ import annotations
import argparse, glob, json, math, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
import cadio                                                       # noqa: E402
from activity_bulk import counts, RADIUS_M                         # noqa: E402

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
            convert(county, zp, dest)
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
    return old, str(col.get("acquisition_date", ""))[:7]


MATCH_M = 15.0            # a parcel's centroid moves less than this between vintages of the same geometry
MATCH_ACRES = 0.05        # ... and its acreage by less than this share
PLACE_SHARE_MIN = 0.20    # a county matched by place for more than this share of its parcels was renumbered ...
AGREE_MIN = 0.50          # ... and its owners must then agree at least this often, or the vintages are not comparable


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
    tree = STRtree(shapely.points(np.asarray([v[2] for _, v in cands]) * kx, np.asarray([v[3] for _, v in cands]) * ky))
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
    by_place = match_by_place(cur, old, [apn for apn in cur if apn not in old])
    scale = by_place.pop("__scale__", 1.0)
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
    for apn, r in cur.items():
        lon, lat = r.get("location.lon"), r.get("location.lat")
        o = old.get(apn)
        if o is None and apn in by_place:
            o = old[by_place[apn]]
        is_new = o is None
        changed = (not is_new) and tokens_differ(o[0], norm_owner(r.get("_owner")))
        r["parcel.roll_prev"] = prev_label
        r["parcel.roll_new"] = is_new
        r["parcel.roll_owner_changed"] = changed
        if not is_new:
            a0, a1 = o[1], r.get("parcel.gross_acres")
            try:
                if a0 and a1 and abs(float(a1) - float(a0) * scale) / (float(a0) * scale) > ACRES_TOL:
                    r["parcel.roll_acres_prev"] = round(float(a0) * scale, 3)
            except (TypeError, ValueError):
                pass
        if lon is not None and lat is not None:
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


def tenure(path: str, vintages: tuple = TENURE_VINTAGES, dry: bool = False, keep: bool = False) -> dict:
    """Bracket every parcel's hold between the vintages: unchanged since the
    oldest → tenure_min_years; changed between two → both bounds; absent from
    every older roll → a new account, tenure_max from the newest older roll."""
    county = os.path.basename(path).split(".")[0]
    olds = []                                                    # oldest first: (label, {apn: owner tokens}, by_place)
    for v in sorted(vintages):
        try:
            old, label = older_roll(county, v, keep)
        except SystemExit as e:
            print(f"  {county}: {e}", flush=True); continue
        olds.append((v, label, old))
    if not olds:
        return {"status": "no_vintage", "why": "no older vintage would download or convert"}
    was_gz = cadio.is_gzipped(path)
    data, st = cadio.read_lite(path, ("_owner", "parcel.gross_acres", "location.lon", "location.lat"))
    cur = {k: r for k, r in data.items() if isinstance(r, dict)}
    for r in cur.values():
        for k in TENURE_FIELDS:
            r.pop(k, None)
    # match each older roll by APN, then by place for the renumbered
    matched = []
    for v, label, old in olds:
        by_place = match_by_place(cur, old, [apn for apn in cur if apn not in old]); by_place.pop("__scale__", None)
        agree = sum(1 for apn, okey in by_place.items() if not tokens_differ(old[okey][0], norm_owner(cur[apn].get("_owner"))))
        if len(by_place) / max(len(cur), 1) > PLACE_SHARE_MIN and agree / max(len(by_place), 1) < AGREE_MIN:
            print(f"  {county}: the {label} roll is renumbered and its owners do not sit on its geometries; skipped", flush=True); continue
        matched.append((label, old, by_place))
    if not matched:
        return {"status": "incomparable", "why": "no older roll is comparable"}
    n_min = n_max = n_new = 0
    for apn, r in cur.items():
        mine = norm_owner(r.get("_owner"))
        unchanged_since = None; changed_after = None; newest_seen = None
        for label, old, by_place in matched:                   # oldest first
            o = old.get(apn) or (old.get(by_place[apn]) if apn in by_place else None)
            if o is None:
                continue
            newest_seen = label
            if tokens_differ(o[0], mine):
                changed_after = label                            # the owner then was someone else
            elif unchanged_since is None:
                unchanged_since = label                          # the same owner already held it then
                break
        checked = ",".join(l[:4] for l, _, _ in matched)
        if unchanged_since:
            r["ownership.tenure_min_years"] = _years_ago(unchanged_since); r["ownership.tenure_basis"] = f"owner unchanged since the {unchanged_since} roll"
            if changed_after:
                r["ownership.tenure_max_years"] = _years_ago(changed_after); r["ownership.tenure_basis"] = f"owner changed between the {changed_after} and {unchanged_since} rolls"
            n_min += 1
        elif changed_after:
            r["ownership.tenure_max_years"] = _years_ago(changed_after); r["ownership.tenure_basis"] = f"owner changed after the {changed_after} roll"; n_max += 1
        elif newest_seen is None:
            r["ownership.tenure_max_years"] = _years_ago(matched[-1][0]); r["ownership.tenure_basis"] = f"new account since the {matched[-1][0]} roll"; n_new += 1
        r["ownership.tenure_checked"] = checked
        r.pop("_owner", None)
    summary = {"status": "ok", "vintages": [l for l, _, _ in matched], "parcels": len(cur), "unchanged": n_min, "changed": n_max, "new": n_new}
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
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
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".") and os.path.basename(p)[:-5] != "lead_history"))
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
            print(f"{c:<14} tenure {s.get('status')}  " + (f"{s['parcels']:>8,} parcels  unchanged {s['unchanged']:>7,}  changed {s['changed']:>7,}  new {s['new']:>7,}  vintages {','.join(s['vintages'])}"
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
