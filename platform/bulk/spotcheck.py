#!/usr/bin/env python3
"""
spotcheck — read a handful of random parcels the way a buyer would.
    python3 platform/bulk/spotcheck.py                # 5 parcels from 5 finished counties
    python3 platform/bulk/spotcheck.py --n 8 --seed 3
    python3 platform/bulk/spotcheck.py --county Wise --n 3
    python3 platform/bulk/spotcheck.py --markers      # every absence marker vs the layer it speaks for
Picks counties whose intake ledger is complete, one random parcel with a
centroid from each, and prints explain_parcel's report — every gate, every
site line, the screen verdict — so a run's output can be eyeballed end to
end before it is called done. Reads only; writes nothing.

--markers audits the absence markers instead. A row that says "no X within
five kilometres" is making a claim about a query that ran, and it knows the
query ran because the pass wrote a marker on every parcel it touched. That
holds until a pass gains a NEW layer: the old marker is still on disk from
the last run, the new layer's fields are not, and the row reads a measured
absence out of a query nobody made. The enforcement row did exactly this on
all 254 counties. This mode reads each county and, for every marker a
siteline gates on, reports what share of parcels carry the marker against
what share carry any of the fields that row actually reports. A marker at
100% whose layer is at 0% is the signature; it exits 1 when it finds one.
A layer genuinely absent from a county looks the same, so the flag is a
question, not a verdict — but it is the question worth asking after a pass
grows.
"""
from __future__ import annotations
import argparse, os, random, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
import intake_chain as ic                                          # noqa: E402
from explain_parcel import explain                                 # noqa: E402


def finished_counties() -> list[str]:
    ledger, grid_led = ic._load(ic.LEDGER), ic._load(ic.GRID_LEDGER)
    return [c for c in ic.counties_on_disk() if not ic.wanted(c, ic.ORDER, ledger, grid_led)]


def marker_families() -> dict:
    """{marker field: (row name, the fields that row reports)} read off sitelines.

    The pairing that matters is the row's, not the pass's: environment_bulk
    writes env_checked_m and the enforce_* fields in one tuple, and it was
    the ROW pairing env_checked_m with enforce_m that made the false claim.
    """
    import inspect, re
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import sitelines
    out = {}
    for name, fn in sitelines.LINES.items():
        try:
            src = inspect.getsource(fn)
        except (OSError, TypeError):
            continue
        reads = set(re.findall(r"parcel\.[A-Za-z0-9_]+", src))
        for mk in (f for f in reads if f.endswith("_checked_m")):
            fam = tuple(sorted(f for f in reads if not f.endswith("_checked_m")))
            if fam:
                out[mk] = (name, fam)
    return out


def markers(county: str | None) -> int:
    fams = marker_families()
    counties = [county] if county else finished_counties()
    if not counties:
        raise SystemExit("no county has every pass yet")
    fields = tuple(sorted({f for mk, (_, fam) in fams.items() for f in (mk,) + fam}))
    print(f"{len(fams)} markers over {len(counties)} counties\n")
    flagged = {}
    totals = {mk: [0, 0, 0] for mk in fams}          # marker, family, parcels
    for c in counties:
        try:
            data, _ = cadio.read_lite(os.path.join(ic.CAD, f"{c}.json"), fields)
        except Exception as e:
            print(f"{c}: unreadable ({e})"); continue
        recs = [r for r in data.values() if isinstance(r, dict)]
        if not recs:
            continue
        for mk, (row, fam) in fams.items():
            n_mk = sum(1 for r in recs if r.get(mk) is not None)
            n_fam = sum(1 for r in recs if any(r.get(f) is not None for f in fam))
            t = totals[mk]
            t[0] += n_mk; t[1] += n_fam; t[2] += len(recs)
            if n_mk and not n_fam:
                flagged.setdefault(mk, []).append(c)
    print(f"{'marker':30s} {'row':12s} {'marker':>8s} {'layer':>8s}   counties with the marker and no layer")
    for mk, (row, fam) in sorted(fams.items()):
        n_mk, n_fam, n = totals[mk]
        bad = flagged.get(mk, [])
        note = f"{len(bad)}: {', '.join(bad[:4])}{' …' if len(bad) > 4 else ''}" if bad else "—"
        print(f"  {mk:28s} {row:12s} {100*n_mk/n if n else 0:7.1f}% {100*n_fam/n if n else 0:7.1f}%   {note}")
    if flagged:
        print(f"\n{sum(len(v) for v in flagged.values())} county-marker pairs carry a marker and none of "
              f"the layer it speaks for — either the layer is genuinely absent there, or the pass grew "
              f"a layer after that county was last stamped and the row is reporting an absence nobody measured")
        return 1
    print("\nevery marker is backed by the layer its row reports")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--county")
    ap.add_argument("--markers", action="store_true",
                    help="audit absence markers against the layers they speak for")
    a = ap.parse_args()
    if a.markers:
        raise SystemExit(markers(a.county))
    rnd = random.Random(a.seed)
    if a.county:
        counties = [a.county] * a.n
    else:
        done = finished_counties()
        if not done:
            raise SystemExit("no county has every pass yet")
        counties = [rnd.choice(done) for _ in range(a.n)]
        print(f"{len(done)} counties have every pass; sampling {a.n}")
    for c in counties:
        # Streamed: centroids and acreage are all the pick needs; a giant loaded whole is eight gigabytes.
        data, _ = cadio.read_lite(os.path.join(ic.CAD, f"{c}.json"), ("location.lon", "parcel.gross_acres"))
        apns = [k for k, v in data.items() if isinstance(v, dict) and v.get("location.lon") is not None
                and (v.get("parcel.gross_acres") or 0) >= 2.0]
        if not apns:
            print(f"\n{c}: no parcel with a centroid and 2+ acres"); continue
        apn = rnd.choice(apns)
        print("\n" + "=" * 100)
        print("\n".join(explain(c, apn)))


if __name__ == "__main__":
    main()
