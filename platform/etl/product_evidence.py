#!/usr/bin/env python3
"""
product_evidence — the two statistical checks the audit asked for, run over
the real statewide exports and written as one page.
    python3 platform/etl/product_evidence.py [--limit N] [--md platform/docs/product-evidence.md]
For every county with an industrial export (platform/app/leads_industrial_
<county>.geojson): the weight sensitivity of the industrial ranking — each
weight ±20%, Spearman against the baseline, share of parcels changing class,
the stable share (industrial_sensitivity.analyse). For every county with a
value screen (cad_local/<County>.value_screen.json): Moran's I of the value
ratio under two k-nearest weights with 999 permutations, and FDR-corrected
Gi* deep-discount clusters (lead_clusters.analyse). The page carries the
distributions across counties, not one county's numbers, and names the
counties where the ranking is fragile or the discounts are not clustered.
"""
from __future__ import annotations
import argparse, glob, json, os, statistics, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import industrial_sensitivity as isens                                  # noqa: E402
import leadfile                                                         # noqa: E402
import lead_clusters as lc                                              # noqa: E402
APP = os.path.join(ROOT, "platform", "app")
CAD = os.path.join(ROOT, "cad_local")


def _med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def sensitivity_all(limit: int | None = None) -> list[dict]:
    out = []
    for p in leadfile.paths(APP, "leads_industrial_")[:limit]:
        county = leadfile.key_of(p)[len("leads_industrial_"):]
        recs = isens.records_from_export(p)
        if len(recs) < 20:
            continue
        a = isens.analyse(recs)
        out.append({"county": county, "n": a["n"], "min_spearman": a["min_spearman"], "stable_pct": a["stable_pct"],
                    "max_class_changed_pct": a["max_class_changed_pct"]})
    return out


def clusters_all(limit: int | None = None) -> list[dict]:
    out = []
    for p in sorted(glob.glob(os.path.join(CAD, "*.value_screen.json")))[:limit]:
        county = os.path.basename(p)[:-len(".value_screen.json")]
        try:
            _, lons, lats, vals = lc.load_targets(county)
        except SystemExit:
            continue
        a = lc.analyse(lons, lats, vals)
        if "moran" not in a:
            out.append({"county": county, "n": a.get("n", 0), "note": a.get("note")}); continue
        out.append({"county": county, "n": a["n"], "I": a["moran"]["I"], "p": a["moran"]["p_sim"],
                    "I_alt": a["moran_alt"]["I"], "p_alt": a["moran_alt"]["p_sim"],
                    "deep_clusters": a["gi_star"]["deep_discount_clusters"], "shallow_clusters": a["gi_star"]["shallow_clusters"]})
    return out


def summarise(sens: list[dict], clus: list[dict]) -> dict:
    s = [x for x in sens]
    c = [x for x in clus if "I" in x]
    return {
        "sensitivity": {"counties": len(s), "parcels": sum(x["n"] for x in s),
                        "median_min_spearman": _med([x["min_spearman"] for x in s]),
                        "worst_min_spearman": min((x["min_spearman"] for x in s), default=None),
                        "median_stable_pct": _med([x["stable_pct"] for x in s]),
                        "median_max_class_changed_pct": _med([x["max_class_changed_pct"] for x in s]),
                        "fragile": sorted((x for x in s if x["min_spearman"] < 0.9), key=lambda x: x["min_spearman"])[:10]},
        "clusters": {"counties": len(c), "too_few": len(clus) - len(c), "targets": sum(x["n"] for x in c),
                     "median_I": _med([x["I"] for x in c]),
                     "share_clustered_both_W": (sum(1 for x in c if x["p"] < 0.05 and x["p_alt"] < 0.05) / len(c)) if c else None,
                     "share_clustered_one_W": (sum(1 for x in c if (x["p"] < 0.05) != (x["p_alt"] < 0.05)) / len(c)) if c else None,
                     "deep_clusters_total": sum(x["deep_clusters"] for x in c),
                     "not_clustered": [x["county"] for x in c if x["p"] >= 0.05 and x["p_alt"] >= 0.05][:15]},
    }


def page(sens: list[dict], clus: list[dict], summ: dict) -> str:
    S, C = summ["sensitivity"], summ["clusters"]
    f = lambda v, d=2: ("—" if v is None else f"{v:.{d}f}")
    L = ["# Product evidence — sensitivity and clustering on the statewide exports", "",
         f"Generated {time.strftime('%Y-%m-%d')} by `platform/etl/product_evidence.py` over the exports on disk.", "",
         "## Industrial ranking: weight sensitivity", "",
         f"{S['counties']} counties, {S['parcels']:,} ranked sites. Each of the six weights perturbed ±20% (renormalised); "
         f"Spearman of the perturbed composite against the baseline, share of sites changing class, and the share never changing class.", "",
         "| across counties | value |", "|---|---:|",
         f"| median of each county's worst Spearman | {f(S['median_min_spearman'], 3)} |",
         f"| worst Spearman anywhere | {f(S['worst_min_spearman'], 3)} |",
         f"| median share of sites never changing class | {f(S['median_stable_pct'], 1)}% |",
         f"| median of each county's largest class change | {f(S['median_max_class_changed_pct'], 1)}% |", ""]
    if S["fragile"]:
        L += ["Counties whose ranking is fragile (worst Spearman under 0.90):", "",
              "| county | sites | worst Spearman | stable share | largest class change |", "|---|--:|--:|--:|--:|"]
        L += [f"| {x['county']} | {x['n']} | {x['min_spearman']:.3f} | {x['stable_pct']:.1f}% | {x['max_class_changed_pct']:.1f}% |" for x in S["fragile"]]
        L.append("")
    else:
        L += ["No county's ranking drops below a Spearman of 0.90 under any single ±20% weight change.", ""]
    L += ["## Value-lead discounts: spatial clustering", "",
          f"{C['counties']} counties with ten or more targets ({C['too_few']} with fewer, no inference), {C['targets']:,} targets. "
          "Global Moran's I of the value ratio under k-nearest weights (k=8 and an alternative k) with 999 permutations; "
          "Gi* hot and cold spots with FDR at q=0.05. A cold spot is a cluster of deep discounts — the assessment practice showing, "
          "which is why the digest counts clusters rather than trusting one deep number.", "",
          "| across counties | value |", "|---|---:|",
          f"| median Moran's I | {f(C['median_I'], 3)} |",
          f"| share of counties clustered under both weightings (p < 0.05) | {f(100 * C['share_clustered_both_W'] if C['share_clustered_both_W'] is not None else None, 0)}% |",
          f"| share clustered under one weighting only (W-sensitive) | {f(100 * C['share_clustered_one_W'] if C['share_clustered_one_W'] is not None else None, 0)}% |",
          f"| deep-discount clusters, all counties | {C['deep_clusters_total']:,} |", ""]
    if C["not_clustered"]:
        L += ["Counties whose discounts show no spatial structure under either weighting (a deep discount there is a parcel fact, not a neighbourhood's): "
              + ", ".join(C["not_clustered"]) + ("…" if len(C["not_clustered"]) >= 15 else "") + ".", ""]
    L += ["## Per county", "", "| county | sites | worst Spearman | stable | Moran's I | p | deep clusters |", "|---|--:|--:|--:|--:|--:|--:|"]
    sm = {x["county"].lower(): x for x in sens}; cm = {x["county"].lower(): x for x in clus if "I" in x}
    for key in sorted(set(sm) | set(cm)):
        s_, c_ = sm.get(key), cm.get(key)
        L.append(f"| {key.title()} | {s_['n'] if s_ else '—'} | {f(s_['min_spearman'], 3) if s_ else '—'} | {f(s_['stable_pct'], 1) + '%' if s_ else '—'} | "
                 f"{f(c_['I'], 3) if c_ else '—'} | {f(c_['p'], 3) if c_ else '—'} | {c_['deep_clusters'] if c_ else '—'} |")
    L += ["", "Caveats: the sensitivity is one weight at a time (an interaction between two weights is not tested); "
          "Moran's I is a global statistic and the MAUP applies to the county as the unit; both are descriptive of the exports on disk on the date above.", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--md", default=os.path.join(ROOT, "platform", "docs", "product-evidence.md"))
    ap.add_argument("--json")
    a = ap.parse_args()
    t0 = time.time()
    sens = sensitivity_all(a.limit); print(f"sensitivity: {len(sens)} counties ({time.time()-t0:.0f}s)", flush=True)
    clus = clusters_all(a.limit); print(f"clusters: {len(clus)} counties ({time.time()-t0:.0f}s)", flush=True)
    summ = summarise(sens, clus)
    with open(a.md, "w", encoding="utf-8") as fh:
        fh.write(page(sens, clus, summ))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"summary": summ, "sensitivity": sens, "clusters": clus}, fh, indent=1)
    S, C = summ["sensitivity"], summ["clusters"]
    print(f"wrote {a.md}: sensitivity over {S['counties']} counties (median worst Spearman {S['median_min_spearman']}), "
          f"clusters over {C['counties']} counties (median I {C['median_I']}, clustered under both W {C['share_clustered_both_W']})")


if __name__ == "__main__":
    main()
