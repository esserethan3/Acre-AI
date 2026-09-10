#!/usr/bin/env python3
"""
spotcheck — read a handful of random parcels the way a buyer would.
    python3 platform/bulk/spotcheck.py                # 5 parcels from 5 finished counties
    python3 platform/bulk/spotcheck.py --n 8 --seed 3
    python3 platform/bulk/spotcheck.py --county Wise --n 3
    python3 platform/bulk/spotcheck.py --markers      # every absence marker vs the layer it speaks for
    python3 platform/bulk/spotcheck.py --redaction    # no real owner or legal description reaches a memo
    python3 platform/bulk/spotcheck.py --prose        # every sentence the product shows, scanned for defects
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

--redaction checks the memo against the REAL owner name, legal description
and situs address of the parcel it was written for. The suite already tests
this, but with a fixture owner called JANE Q PUBLIC — and a fixture cannot
tell you whether a real district's legal description survives a real
rendering. Reading it out of cad_local can.

--prose renders every sentence the product shows a buyer — the 34 site rows,
the memo, the readiness components, the persona line, the price card — over
real parcels and scans them for the defects a fixture cannot produce. This
found, in one night: a parcel the roll records as 0.014 acres reading "0 acres
on the roll"; a gas pipeline 0.2 m from the centroid reading "0 m"; a hospital
fifty metres away reading "0 mi"; "`ossf_program` = None" in ninety of 180
memos; "1 lots under 2 ac"; and NBI's own "BNSF RR  SW 1ST  NW 1ST" reading as
ACRE's formatting.

THE DETECTOR IS THE PART THAT NEEDS THE CARE. Three of its first nine classes
were its own false positives, and each is now written into the pattern rather
than left for the next reader to rediscover: a run of spaces matches markdown
list indentation unless the line is stripped first; "\b0 acres" matches inside
"5.0 acres" and "\b0 mi" inside "50 mi", so a digit or a decimal point before
the zero disqualifies it; and "\b1 acres" matches inside "18.1 acres" for the
same reason. A sweep that cries wolf is a sweep nobody runs twice.
"""
from __future__ import annotations
import argparse, os, random, re, sys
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


SENSITIVE = ("_owner", "_legal", "_situs")
_WORD = re.compile(r"[A-Za-z]{6,}")


def redaction(county: str | None, per_county: int, seed: int) -> int:
    """Render real memos and look for the parcel's own owner, legal and situs text.

    A distinctive word appearing in a memo is not proof by itself, and saying
    so honestly is what makes the check usable rather than a wall of noise.
    Three things explain a word innocently, and each is subtracted:

      the record's own public fields — La Salle parcels sit in COTULLA, on
      TRAVIS street, over the CARRIZO-Wilcox, and a situs address is a street
      in a town, so those words reach the memo from the city, road and aquifer
      fields it is entitled to print;

      the memo's own vocabulary — SURVEY, SUBDIVISION, DEVELOPMENT, Section
      and INTERSTATE are words a legal description and a memo template both
      use, which a control memo rendered for a DIFFERENT parcel in the same
      county cancels without a hand-kept stopword list;

      and the county's own name — Austin County legal descriptions say AUSTIN
      and so does any memo that names the market.

    What survives all three is a word that reached this memo from this
    parcel's owner, legal description or situs and from nowhere else.
    """
    counties = [county] if county else finished_counties() or ic.counties_on_disk()
    rnd = random.Random(seed)
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import site_memo as sm
    leaks, n, read = [], 0, 0
    for c in counties:
        try:
            # The whole record, not read_lite's projection: the memo reads
            # every field, and the point is to check what a real one renders.
            data, _ = cadio.read(os.path.join(ic.CAD, f"{c}.json"))
        except Exception as e:
            print(f"{c}: unreadable ({type(e).__name__} {e})")
            continue
        cand = [(k, v) for k, v in data.items() if isinstance(v, dict)
                and v.get("location.lon") is not None
                and any(v.get(s) for s in SENSITIVE)]
        if len(cand) < 2:
            continue
        read += 1
        gates = sm.gates_for(c)
        picks = rnd.sample(cand, min(per_county + 1, len(cand)))
        c_apn, c_rec = picks[0]
        control = sm.memo(c, c_apn, c_rec, None, None, gates).upper()
        for apn, rec in picks[1:]:
            n += 1
            try:
                text = sm.memo(c, apn, rec, None, None, gates).upper()
            except Exception as e:
                leaks.append((c, "RAISED", f"{type(e).__name__} {e}"))
                continue
            public = " ".join(str(v) for k, v in rec.items()
                              if k not in SENSITIVE and isinstance(v, (str, int, float))).upper()
            for s in SENSITIVE:
                for t in _WORD.findall(str(rec.get(s) or "")):
                    T = t.upper()
                    if T in text and T not in public and T not in control and T != c.upper():
                        leaks.append((c, s, t))
    print(f"{n} parcels across {read} counties, each memo checked against the parcel's own "
          f"owner, legal description and situs")
    # A privacy check that read nothing and reported "clean" is the worst
    # possible outcome: it looks like assurance and carries none.
    if not n:
        print("NO PARCEL WAS READ — this proves nothing; check that cad_local holds "
              "the county and that its records carry _owner/_legal/_situs")
        return 1
    if leaks:
        print(f"\n{len(leaks)} findings:")
        for x in leaks[:20]:
            print(f"   {x[0]}  {x[1]}  {x[2]}")
        return 1
    print("nothing from _owner, _legal or _situs reaches a memo that the record's own "
          "public fields, the memo's boilerplate or the county's name do not explain")
    return 0


# Each pattern is anchored against the false positive that first fooled it.
# (?<![\d.,]) keeps "0 acres" out of "5.0 acres" and "0 mi" out of "50 mi";
# (?<![\d.]) keeps "1 acres" out of "18.1 acres"; the space check runs on a
# stripped line, because markdown list indentation is not a defect.
PROSE_CHECKS = (
    (re.compile(r"(?<![\d.,])0 (acres?|mi|km|m|ft|MW|kV|af|acre-ft)\b"),
     "a quantity rounded to zero"),
    (re.compile(r"\bNone\b"), "a Python literal"),
    (re.compile(r"\bnan\b|\bNaN\b|\binf\b"), "nan or inf"),
    (re.compile(r"(?<![\d.])1 (acres|miles|feet|years|days|lots|parcels|penalties|actions|quarters)\b"),
     "one of something, pluralised"),
    (re.compile(r"  +"), "a run of spaces from the source"),
    (re.compile(r"·\s*·|·\s*$|—\s*—"), "an empty separator"),
    (re.compile(r"\bundefined\b|\bnull\b", re.I), "a JavaScript placeholder"),
    (re.compile(r"\{|\}"), "an unformatted brace"),
)


def _surfaces(county: str, apn: str, rec: dict, gates: list) -> list:
    """(where, sentence) for everything this parcel would show a buyer."""
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import sitelines, site_memo, personas
    sys.path.insert(0, ROOT)
    import readiness as rdy
    out = []
    for name, fn in sitelines.LINES.items():
        try:
            v = fn(rec)
        except Exception as e:
            out.append((f"row:{name}", f"RAISED {type(e).__name__} {e}"))
            continue
        if v:
            out.append((f"row:{name}", v))
    try:
        for line in site_memo.memo(county, apn, rec, None, None, gates).splitlines():
            if line.strip():
                out.append(("memo", line.lstrip()))
    except Exception as e:
        out.append(("memo", f"RAISED {type(e).__name__} {e}"))
    for use in ("data_center", "industrial"):
        try:
            r = rdy.readiness(rec, use)
        except Exception as e:
            out.append((f"readiness:{use}", f"RAISED {type(e).__name__} {e}"))
            continue
        for k, c in r["components"].items():
            if k.startswith("_") or not isinstance(c, dict):
                continue
            for key in ("facts", "estimates", "penalties", "confirm"):
                for line in c.get(key) or []:
                    out.append((f"readiness:{use}.{k}", str(line)))
    try:
        pl = personas.fit_line(personas.fits(rec))
        if pl:
            out.append(("personas", pl))
    except Exception as e:
        out.append(("personas", f"RAISED {type(e).__name__} {e}"))
    return out


def prose(county: str | None, per_county: int, seed: int) -> int:
    counties = [county] if county else finished_counties() or ic.counties_on_disk()
    rnd = random.Random(seed)
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import site_memo as sm
    hits, examples, n, read = {}, {}, 0, 0
    for c in counties:
        try:
            data, _ = cadio.read(os.path.join(ic.CAD, f"{c}.json"))
        except Exception as e:
            print(f"{c}: unreadable ({type(e).__name__} {e})")
            continue
        cand = [(k, v) for k, v in data.items()
                if isinstance(v, dict) and v.get("location.lon") is not None]
        if not cand:
            continue
        read += 1
        gates = sm.gates_for(c)
        for apn, rec in rnd.sample(cand, min(per_county, len(cand))):
            n += 1
            for where, text in _surfaces(c, apn, rec, gates):
                if text.startswith("RAISED"):
                    hits["a renderer that raised"] = hits.get("a renderer that raised", 0) + 1
                    examples.setdefault("a renderer that raised", (where, text))
                    continue
                for rx, why in PROSE_CHECKS:
                    if rx.search(text):
                        hits[why] = hits.get(why, 0) + 1
                        examples.setdefault(why, (where, text[:130]))
    print(f"{n} parcels across {read} counties, every sentence each would show")
    if not n:
        print("NO PARCEL WAS READ — this proves nothing")
        return 1
    if not hits:
        print("no defect found in any of them")
        return 0
    print()
    for why, c in sorted(hits.items(), key=lambda kv: -kv[1]):
        where, ex = examples[why]
        print(f"  {c:6d}  {why}")
        print(f"          {where}: {ex!r}")
    return 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--county")
    ap.add_argument("--markers", action="store_true",
                    help="audit absence markers against the layers they speak for")
    ap.add_argument("--redaction", action="store_true",
                    help="check memos against the real owner, legal and situs values")
    ap.add_argument("--prose", action="store_true",
                    help="scan every sentence the product shows for defects")
    a = ap.parse_args()
    if a.markers:
        raise SystemExit(markers(a.county))
    if a.redaction:
        raise SystemExit(redaction(a.county, a.n, a.seed))
    if a.prose:
        raise SystemExit(prose(a.county, a.n, a.seed))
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
