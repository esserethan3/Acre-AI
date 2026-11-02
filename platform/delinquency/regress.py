#!/usr/bin/env python3
"""
regress — the production-scale golden fixtures.

The unit tests in test_delinquency.py prove the RULES on miniature records.
They cannot prove that a change to a shared function still produces the same
five hundred and thirty-eight million dollars out of Dallas's real file. That
is what this does: re-fold a stored snapshot and compare every headline figure
against a number a human checked once.

TWO COUNTIES, DELIBERATELY, because they fail in opposite ways:

  Dallas   5.2 million rows, 2.8 GB, one row per account-year-unit, an
           explicit suit column, live receivables back to 1974, and a match
           rate of 71.53% that must not quietly improve or decay. It is the
           SCALE and HISTORY test.
  Cameron  336,882 lines that expand to 1.8 million records through twenty
           repeating taxing-unit blocks, levy-minus-payment money, a current
           year the county does not call delinquent, and a 99.4% identifier
           join. It is the SEMANTICS test — every feature added for it is a
           place where a later refactor can silently change meaning rather
           than crash.

WHAT A FAILURE HERE MEANS. Not "a test broke". It means the numbers ACRE would
put in front of a buyer moved, and nobody decided that they should. Every
figure below was verified against something outside this pipeline: Dallas's
against a prior run and its own file, Cameron's against an independent script
and against the county's own published DELDUE column.

THE HONEST LIMITATION. The snapshots live under cad_local/, which git ignores
because a delinquent roll carries owner names. So on a machine without them
this reports SKIPPED — loudly, and never as a pass. Use --require on any
machine that is supposed to have the data (a nightly runner with the raw tree
mounted); there, a missing snapshot is itself a failure.
"""
from __future__ import annotations
import glob, json, os, sys
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))
EXPECTED = os.path.join(ROOT, "data", "tax_delinquency", "expected.yaml")
RAW = os.path.join(ROOT, "cad_local", "raw", "tax_delinquency")

# match_rate is the one figure that is a ratio of two integers we already
# check, so it gets a tolerance rather than exact equality — everything else
# is counted or summed and must be identical.
RATE_TOLERANCE = 0.0002


def load_expected(path: str = EXPECTED) -> dict:
    import yaml
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return (yaml.safe_load(fh) or {}).get("counties") or {}


def latest_snapshot(county: str, fips: str) -> str | None:
    """The file the last good run of THIS county actually read.

    Globbing the county's raw directory and taking the last name was fine while
    a county's directory held only its delinquency snapshots. It stops being
    fine the moment anything else lands there: building Ector's identifier
    crosswalk put the appraisal district's certified roll beside the
    unpaid-balance file, and the glob picked the roll — so the fixture would
    have folded an appraisal roll and pinned whatever came out of it.

    The ledger records the exact path of every successful run, so ask it first.
    """
    import collect as C
    led = C.read_ledger().get(county) or {}
    path = led.get("path")
    if path and os.path.exists(path):
        return path
    hits = sorted(glob.glob(os.path.join(RAW, str(fips), "*", "*")))
    return hits[-1] if hits else None


def pinned_snapshot(county: str, fips: str, fx: dict) -> str | None:
    """The file the fixture was MEASURED on, if it is still retained.

    A golden fixture pins figures read off one file; a county that publishes
    weekly (Dallas) has a newer file under the ledger within days, and folding
    that instead compares this week's roll with last week's numbers — a
    difference in the county, not in the code. So the pinned snapshot is
    folded while it is on hand, under any dated directory; only when it is
    gone does the ledger's latest stand in, and the run says which it used."""
    name = (fx or {}).get("snapshot")
    if not name:
        return None
    hits = sorted(glob.glob(os.path.join(RAW, str(fips), "*", name)))
    return hits[-1] if hits else None


class Unstreamable(RuntimeError):
    """This harness cannot fold this county, and will not guess."""


def measure(county: str, fips: str, ing: dict, snapshot: str) -> dict:
    """Fold the snapshot and return the figures a fixture pins."""
    import adapters as A, match as M, stream as ST
    keys = M.ParcelKeys.from_index(county)
    src = {"source_name": county, "parser": A.parser_name(ing.get("adapter", "fixed_width"), county)}
    if not ing.get("stream"):
        # A NON-STREAMING COUNTY MUST BE FOLDED THE WAY THE PIPELINE FOLDS IT.
        # ST.fold walks a file line by line, which is right for Dallas's and
        # Cameron's fixed-width streams and wrong for a CSV: pointed at Travis
        # it rejected all 8,259 lines and wrote a fixture claiming zero records
        # and zero parcels — a "golden" file that pinned the harness's own
        # failure and would have passed for ever after.
        raise Unstreamable(
            f"{county} is configured stream: false, and this harness only folds "
            f"streaming sources. Pinning it would pin the harness, not the county.")
    acc, rep, cnt = ST.fold(snapshot, ing, county=county, county_fips=fips, source=src, keys=keys,
                            crosswalk=M.load_crosswalk(county), member=ing.get("zip_member"),
                            records_out=None, progress=None)
    years = sorted(cnt["years"])
    return {
        "input_lines": cnt["lines"],
        "bad_length_lines": cnt["bad_length"],
        "parsed_records": rep["records"],
        "rejected": cnt["rejects"],
        "excluded_not_real_property": cnt["excluded"],
        "attached": rep["attached"],
        "match_rate": rep["match_rate"],
        "parcels": len(acc.parcels),
        "delinquent_records": cnt["delinquent"],
        "deferred_records": cnt["deferred"],
        "paid_records": cnt.get("paid", 0),
        "current_balance_records": cnt.get("current_balance", 0),
        "unknown_records": cnt["unknown"],
        "min_tax_year": years[0] if years else None,
        "max_tax_year": years[-1] if years else None,
        "sum_base_tax": str(cnt["sum_base"]),
        "sum_total_due": str(cnt["sum_total"]),
    }


def compare(expected: dict, got: dict) -> list:
    """Every difference, in the order the fixture lists them."""
    out = []
    for k, want in expected.items():
        have = got.get(k)
        if k == "match_rate":
            if have is None or abs(float(have) - float(want)) > RATE_TOLERANCE:
                out.append((k, want, have))
            continue
        if k.startswith("sum_"):
            if have is None or Decimal(str(have)) != Decimal(str(want)):
                out.append((k, want, have))
            continue
        if have != want:
            out.append((k, want, have))
    return out


def run(names=None, *, require: bool = False, update: bool = False) -> int:
    import registry as R
    fixtures = load_expected()
    counties = R.load()
    names = names or sorted(fixtures)
    failed = skipped = passed = 0
    for name in names:
        fx = fixtures.get(name)
        if not fx and update:
            fx = fixtures.setdefault(name, {})      # --update may create a fixture
        if not fx and not update:
            print(f"  {name}: no fixture — nothing pinned")
            continue
        cfg = counties.get(name) or {}
        ing = cfg.get("ingestion")
        fips = cfg.get("county_fips")
        snap = (pinned_snapshot(name, fips, fx) or latest_snapshot(name, fips)) if fips else None
        if snap and fx.get("snapshot") and os.path.basename(snap) != fx["snapshot"] and not update:
            print(f"  {name}: the pinned snapshot {fx['snapshot']} is no longer on hand; folding {os.path.basename(snap)} "
                  f"(the ledger's latest) — a difference below may be the county's new file, not the code")
        if not ing or not snap:
            why = "no ingestion config" if not ing else f"no snapshot under cad_local/raw/tax_delinquency/{fips}/"
            print(f"  {name}: SKIPPED — {why}")
            skipped += 1
            continue
        try:
            got = measure(name, fips, ing, snap)
        except Unstreamable as e:
            # Counted as a skip, never as a pass, and --require still turns it
            # into a failure — so an unfoldable county is visible rather than
            # quietly absent from the regression.
            print(f"  {name}: SKIPPED — {e}")
            skipped += 1
            continue
        if update:
            fx["expected"] = got
            fx["snapshot"] = os.path.basename(snap)
            print(f"  {name}: fixture rewritten from this run")
            continue
        diffs = compare(fx.get("expected") or {}, got)
        if diffs:
            failed += 1
            print(f"  {name}: FAILED on {len(diffs)} figure(s) — snapshot {os.path.basename(snap)}")
            for k, want, have in diffs:
                print(f"      {k}: expected {want!r}, got {have!r}")
        else:
            passed += 1
            print(f"  {name}: PASSED — {got['parsed_records']:,} records, {got['parcels']:,} parcels, "
                  f"${Decimal(got['sum_total_due']):,.2f}")
    if update:
        _write(fixtures)
        return 0
    print(f"\n{passed} passed, {failed} failed, {skipped} skipped")
    if skipped and require:
        print("--require was given and a fixture could not run: treating the skip as a failure, because "
              "a fixture that never runs proves nothing")
        return 1
    if skipped:
        print("NOTE: skipped fixtures prove NOTHING. The raw snapshots are gitignored (they carry owner "
              "names), so this only guards a machine that holds them.")
    return 1 if failed else 0


def _write(fixtures: dict, path: str = EXPECTED) -> None:
    import yaml
    doc = {"_about": (
        "Production-scale golden fixtures. Each figure was verified once against something outside this "
        "pipeline and is now pinned: a change that moves one is a change to what ACRE tells a buyer, and "
        "has to be a decision rather than a side effect. Regenerate ONLY with regress.py --update, and "
        "only when you can say in the commit message why each number moved."),
        "counties": fixtures}
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(doc, fh, sort_keys=False, width=100, allow_unicode=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sys.exit(run(args or None,
                 require="--require" in sys.argv,
                 update="--update" in sys.argv))
