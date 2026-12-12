"""Chain-of-title sweep over every tract in every clerk county (Nov 2026; rebuilt from the Martin-only run of Oct 2026).

    1. Drop db/_q/chain_export.sql into db/_q (the query runner writes db/_q/chainrun/*.tsv.gz)
    2. python3 title/chain_sweep.py _q/chainrun schema/_title_load        (from the db folder)
    3. Drop schema/055_tract_chain.sql into the query runner (or psql -f) to load tract_chain + chain_gap

Uses api/title_api.build_chain unchanged, so the sweep and the app's Chain of title tab agree.

For each gap (a conveyance whose grantor received nothing earlier on this tract) it asks whether the county's
records hold an earlier deed TO that grantor (same surname and first initial; a company by its whole name) anywhere (kind
'FOUND_NO_LAND_LINK', with that deed's id: the land link is missing, not the record) or none at all ('NOT_FOUND': a real gap
in what we hold). Hand-refined tracts (tract_chain2.tsv / gap_class2.tsv) are re-applied by schema/055b_chain_overrides.sql.

Output (tab-separated, no header):
    tract_chain.tsv  tract_id, conveyances, surface_steps, surface_gaps, mineral_gaps, first_date, last_date,
                     has_patent, surface_gaps_source_found, surface_gaps_no_record, mineral_gaps_no_record, class, holders
    gap_class.tsv    tract_id, instrument_id, recorded_date, estate, kind, source_instrument_id
"""
import csv, gzip, os, sys, types, bisect
from collections import defaultdict
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
API = os.path.join(os.path.dirname(HERE), "api")


def _load_title_api():
    """Import api/title_api.py without a database or FastAPI: only its pure chain functions are used."""
    if "fastapi" not in sys.modules:
        try:
            import fastapi  # noqa: F401
        except ImportError:
            class _R:
                def __init__(self, *a, **k): pass
                def get(self, *a, **k): return lambda f: f
                post = put = get
            sys.modules["fastapi"] = types.SimpleNamespace(APIRouter=_R, HTTPException=Exception, Query=lambda *a, **k: None)
    sys.modules.setdefault("db", types.SimpleNamespace())
    sys.path.insert(0, API)
    import title_api
    return title_api


T = _load_title_api()
csv.field_size_limit(10 ** 8)


def _d(s):
    if not s or s == r"\N":
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _s(s):
    return None if s == r"\N" else s


def rows(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            yield r


_GEN = set(getattr(T, "_GENERIC", set())) - {"JR", "SR"}


def party_keys(names):
    """One key per party, the way a landman runs the index: surname + first initial for a person ('DOE J C' and
    'DOE JOHN C' both -> DOE J), the whole name for a company. Never the surname alone, which would tie every
    Doe in the county together."""
    import re
    keys = []
    for part in (names or "").split(";"):
        raw = [t for t in re.split(r"[^A-Z0-9&]+", part.upper()) if t]
        toks = [t for t in raw if t not in _GEN]
        if not toks:
            continue
        company = any(t in raw for t in ("INC", "LLC", "CO", "CORP", "LTD", "LP", "COMPANY", "TRUST", "BANK")) or "&" in raw
        if company:
            keys.append(("CO",) + tuple(sorted(toks)))
        elif len(toks) >= 2:
            keys.append((toks[0], toks[1][0]))
    return keys


def classify(n_conv, surface_gaps, no_record, has_patent):
    if n_conv == 0:
        return "NO_DEEDS"
    if surface_gaps == 0:
        return "COMPLETE_FROM_PATENT" if has_patent else "COMPLETE_NO_PATENT"
    if no_record == 0:
        return "LINKABLE"
    return "FEW_RECORD_GAPS" if no_record <= 2 else "MANY_RECORD_GAPS"


def main(src, out):
    os.makedirs(out, exist_ok=True)
    patents = {}
    for r in rows(os.path.join(src, "patent.tsv.gz")):
        patents[int(r[0])] = {"patentee": _s(r[1]), "original_grantee": _s(r[2]), "patent_date": _d(r[3])}
    tracts = [(int(r[0]), r[1]) for r in rows(os.path.join(src, "tracts.tsv.gz"))]
    docs = defaultdict(list)
    for r in rows(os.path.join(src, "docs.tsv.gz")):
        docs[int(r[0])].append({"id": int(r[1]), "recorded_date": _d(r[2]), "inst_type": r[3],
                                "grantors": _s(r[4]) or "", "grantees": _s(r[5]) or "", "county_fips": r[6]})
    # county-wide grantee index: (county, token) -> sorted [(date, id)]
    idx = defaultdict(list)
    for r in rows(os.path.join(src, "index.tsv.gz")):
        d = _d(r[2])
        if not d:
            continue
        for key in party_keys(_s(r[4])):
            idx[(r[1], key)].append((d, int(r[0])))
    for v in idx.values():
        v.sort()
    print("index tokens:", len(idx), "tracts:", len(tracts), "tracts with docs:", len(docs), flush=True)

    def source_for(county, grantors, before):
        """Latest deed in the county, before `before`, made to one of these grantors by the same full name."""
        best = None
        for key in party_keys(grantors):
            lst = idx.get((county, key))
            if not lst or not before:
                continue
            i = bisect.bisect_left(lst, (before, -1)) - 1
            if i >= 0 and (best is None or lst[i][0] > best[0]):
                best = lst[i]
        return best

    n_cls = defaultdict(int)
    with open(os.path.join(out, "tract_chain.tsv"), "w", newline="") as fc, open(os.path.join(out, "gap_class.tsv"), "w", newline="") as fg:
        wc, wg = csv.writer(fc, delimiter="\t", lineterminator="\n"), csv.writer(fg, delimiter="\t", lineterminator="\n")
        for tid, county in tracts:
            ds = docs.get(tid, [])
            pat = patents.get(tid)
            steps, holders = T.build_chain(ds, pat)
            conv = [s for s in steps if s.get("id")]
            has_patent = bool(pat) or any(s.get("inst_type") == "PATENT" for s in steps)
            sg = mg = sg_found = sg_none = mg_none = 0
            for s in steps:
                if not s.get("gap"):
                    continue
                src_ = source_for(county, s.get("grantors"), s.get("recorded_date"))
                # the app's vocabulary (title_api.chain: kind.startswith("FOUND") = probable source found)
                kind = "FOUND_NO_LAND_LINK" if src_ else "NOT_FOUND"
                if s["estate"] == "minerals":
                    mg += 1
                    mg_none += kind == "NOT_FOUND"
                else:
                    sg += 1
                    sg_found += kind != "NOT_FOUND"
                    sg_none += kind == "NOT_FOUND"
                wg.writerow([tid, s["id"], s.get("recorded_date") or "None", s["estate"], kind, src_[1] if src_ else ""])
            dates_ = [s["recorded_date"] for s in conv if s.get("recorded_date")]
            cls = classify(len(conv), sg, sg_none, has_patent)
            n_cls[cls] += 1
            wc.writerow([tid, len(conv), sum(1 for s in steps if s["estate"] == "all"), sg, mg,
                         min(dates_) if dates_ else r"\N", max(dates_) if dates_ else r"\N", "t" if has_patent else "f",
                         sg_found, sg_none, mg_none, cls, len(holders)])
    print(dict(n_cls))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
