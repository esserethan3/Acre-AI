"""Our FracFocus jobs against USGS's Permian release (Ball and others, 2020), Texas, by well (10-digit API) and year.
USGS kept every disclosure with a volume and gives one row per well and year with the mean volume; this store keeps one
row per well and job dates, copies settled. Internal check; nothing written to the repository."""
import collections, csv, gzip, json, statistics, sys
usgs = [r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8-sig", newline="")) if r["State"].lower() == "texas"]
d = json.load(gzip.open(sys.argv[2], "rt", encoding="utf-8"))
F = d["meta"]["fields"]
jobs = [dict(zip(F, r)) for r in d["jobs"]]
counties = {r["County"].strip().lower().replace(" ", "") for r in usgs}
ck = lambda c: str(c or "").strip().lower().replace(" ", "").replace("county", "")
U = collections.defaultdict(list)
for r in usgs:
    U[(r["APINumber"][:10], int(r["Year"]))].append(float(r["MeanBaseWaterVolume"]))
for basis in ("job_start", "job_end"):
    O = collections.defaultdict(list)
    for j in jobs:
        y = int(str(j[basis] or j["job_end"])[:4])
        if 2009 <= y <= 2019 and ck(j["county"]) in counties:
            O[(str(j["api10"]), y)].append(j)
    ow = {k: v for k, v in O.items() if any(x["water_gal"] for x in v)}
    both = set(U) & set(ow)
    only_u, only_o = set(U) - set(ow), set(ow) - set(U)
    print(f"\n[{basis} year] USGS well-years {len(U):,}; ours with a volume {len(ow):,} (all {len(O):,}); in both {len(both):,}; "
          f"USGS only {len(only_u):,}; ours only {len(only_o):,}")
    # USGS-only: are they in ours under the other year, or with no volume, or not at all?
    ours_any = {k for k in O}
    novol = sum(1 for k in only_u if k in ours_any)
    api_any = {a for a, _y in O} | {str(j["api10"]) for j in jobs}
    print(f"  USGS only: {novol:,} are ours with no volume stated; {sum(1 for k in only_u if k not in ours_any and k[0] in api_any):,} "
          f"are wells we hold in another year or county; {sum(1 for k in only_u if k[0] not in api_any):,} wells we do not hold")
    one = [k for k in both if len(ow[k]) == 1 and len(U[k]) == 1]
    same = sum(1 for k in one if abs((ow[k][0]["water_gal"] or 0) - U[k][0]) <= max(1.0, 0.005 * U[k][0]))
    print(f"  one job and one USGS row: {len(one):,}; volume the same (within 0.5%) {same:,}; differs {len(one) - same:,}")
    multi = [k for k in both if len(ow[k]) > 1]
    mean_match = sum(1 for k in multi if abs(statistics.mean(x["water_gal"] for x in ow[k] if x["water_gal"]) - U[k][0]) <= max(1.0, 0.005 * U[k][0]))
    print(f"  well-years where we hold two or more jobs: {len(multi):,}; USGS's one row equals the mean of ours: {mean_match:,}")
    diff = [k for k in one if abs((ow[k][0]["water_gal"] or 0) - U[k][0]) > max(1.0, 0.005 * U[k][0])]
    copies = sum(1 for k in diff if (ow[k][0]["copies"] or 1) > 1)
    conflict = sum(1 for k in diff if ow[k][0]["volume_conflict"])
    print(f"  of the differing: {copies:,} are jobs disclosed more than once, {conflict:,} with copies that disagree on volume")
    if diff:
        ratios = sorted((ow[k][0]["water_gal"] or 0) / U[k][0] for k in diff if U[k][0])
        print(f"  ours/USGS on the differing: median {statistics.median(ratios):.3f}, p10 {ratios[len(ratios)//10]:.3f}, p90 {ratios[9*len(ratios)//10]:.3f}")
