#!/usr/bin/env python3
"""
build_debt — what each county government owes, and what it merely issued for
somebody else.

    python3 platform/bulk/build_debt.py
    python3 platform/bulk/build_debt.py --sleep 0.4     # gentler on the host

    data/debt/debt.json        one record per Texas county — committed, a few
                               hundred kilobytes of figures
    data/debt/debt.meta.json   the pull's own accounting, committed

Debt is a land buyer's problem because it is repaid out of an ad valorem levy on
the property. A county carrying $400 an acre of tax-supported debt is a county
whose rate has somewhere to go, and the parcel already carries the Comptroller's
current rate but has never carried what stands behind it.

THE DISTINCTION THAT MATTERS IS TAX-SUPPORTED VERSUS EVERYTHING ELSE. Only
tax-supported debt is secured by a pledge of the county's ad valorem taxing
power — it is the part a landowner there stands behind. Revenue-supported debt
is repaid out of a project's own receipts (a toll, a facility fee) or, where the
issuer is flagged CONDUIT, out of a private borrower's pocket entirely. Adding
the two would tell a buyer they are liable for debts nobody will ever bill them
for. The two are reported apart and never summed.

TWO TRAPS IN THE REGISTER, BOTH FOUND BY DISBELIEVING A RESULT.

The board's search index lists 329 issuers under COUNTY government type, and a
first pass treated each as its own entity with its own balances. It is not: the
index is a list of NAMES, and many of them resolve to the same page. "Camp
County-CONDUIT" and "Camp County" are both /local/county/543.html. So are
"Harris County", "Harris County-Toll Road", and four Harris finance
corporations — six names, one record. The first run fetched those pages once
per name and reported the same money several times over; in seven counties the
"conduit" total came out identical to the county's own total, which is what
gave it away.

WHAT THAT MEANS FOR THE FIGURES. A county's page is not the county government
alone — it is the county's whole debt-issuing family rolled into one record.
Harris's $2.70bn of revenue-supported debt is very largely the Harris County
Toll Road Authority's. That does not contaminate the number a land buyer
cares about, because the split still holds where it matters: TAX_SUPPORTED is
pledged against the ad valorem taxing power and REVENUE_SUPPORTED is not, and a
toll authority's bonds, a housing finance corporation's, and a conduit
borrower's all sit on the revenue side by construction. But it does mean
revenue_supported must never be read as "the county owes this too". The names
the board folded into each record are kept in included_issuers so a reader can
see exactly whose debt the revenue figure is.

Per county:

    tax_supported         pledged against the county's ad valorem taxing power
                          — the only figure a landowner there stands behind
    revenue_supported     repaid from project receipts (a toll, a facility fee)
                          or by a private borrower; includes the toll road
                          authorities and finance corporations the board folds
                          into this record
    total_outstanding     the two together, as the board prints it
    has_conduit_debt      the register flags this record as carrying conduit
                          debt, which sits inside revenue_supported
    issued_tax / issued_revenue
                          what was issued in the reported year — flow, not stock
    included_issuers      every name the board files against this one record

WHAT IT CANNOT SAY. This is the COUNTY government's debt alone. It is usually
the SMALLER part of what a rural Texas acre is levied for: school district debt
is normally the largest single component, and inside a MUD the district's own
bonds can dwarf both. Neither is here, and neither can be joined honestly — an
ISD's boundaries cross county lines and the board's register carries no
geography at all, so apportioning an ISD's bonds to a county would be a guess
dressed as a figure. The districts pass already stamps which MUD a parcel sits
in; joining that to this register by name is the next step and is not taken here.

Nor is a balance a rate. What a county owes says where a rate could go, not
where it will: a county can retire debt, refund it, or levy against a growing
base and never raise the rate at all.

Source: Texas Bond Review Board, data.brb.texas.gov. Public information.
"""
from __future__ import annotations
import argparse, html, json, os, re, sys, time, urllib.error, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_tx_map import FIPS_NAME                                 # noqa: E402

OUT = os.path.join(ROOT, "data", "debt")
BASE = "https://data.brb.texas.gov"
INDEX = f"{BASE}/main_search.json"
UA = {"User-Agent": "Mozilla/5.0 (acre-debt)"}

# An issuer that IS the county: exactly "<Name> County" and nothing more.
COUNTY_RE = re.compile(r"^([A-Za-z][A-Za-z .'-]*?) County$")
# The kinds the board files under a county that are NOT the county. A conduit
# is deliberately absent: it is never a separate entity, only an alias flag on
# an issuer that already has a page of its own. See the docstring.
KINDS = (("toll road", ("toll road", "-toll")),
         ("housing finance", ("housing finance",)),
         ("industrial development", ("industrial development",)),
         ("public facility", ("public facility",)),
         ("health facilities", ("health facilit",)),
         ("development authority", ("development authority",)))
CONDUIT_RE = re.compile(r"-\s*conduit\s*$", re.I)

# The page renders its figures as alternating label/value divs inside two
# columns — Debt Outstanding and Debt Issued. Parsing the labels rather than
# position means a reordered page yields nothing rather than the wrong number.
LABEL_RE = re.compile(r'daag-(title|subhead|label|value)"[^>]*>(.*?)</div>', re.S)
MONEY_RE = re.compile(r"^\$?(-?[\d,]+)(?:\.\d+)?$")


def _get(url: str, tries: int = 4, sleep: float = 0.0) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as fh:
                out = fh.read().decode("utf-8", "replace")
            if sleep:
                time.sleep(sleep)
            return out
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise RuntimeError(f"{url}: {e}") from e
            time.sleep(min(2 ** i, 8))
    return ""


def _money(s: str) -> int | None:
    m = MONEY_RE.match(html.unescape(re.sub(r"<[^>]+>", "", s)).strip())
    return int(m.group(1).replace(",", "")) if m else None


def parse(page: str) -> dict:
    """The two summary blocks, read by their own labels.

    Returns whatever it found and nothing it did not: a page whose markup has
    moved yields an empty dict, and the caller counts that as unparsed rather
    than writing zeros. A zero and a silence are different facts about a county
    and only one of them is true here.
    """
    out: dict = {}
    section = None
    for kind, raw in LABEL_RE.findall(page):
        txt = html.unescape(re.sub(r"<[^>]+>", " ", raw)).strip()
        if kind == "title":
            t = re.sub(r"\s+", " ", txt).lower()
            section = ("outstanding" if "outstanding" in t
                       else "issued" if "issued" in t else None)
        elif kind == "subhead":
            m = re.search(r"(\d{4})", txt)
            if m:
                out["fiscal_year"] = int(m.group(1))
        elif kind == "label":
            out["_label"] = txt.rstrip(":").strip().lower()
        elif kind == "value" and section and out.get("_label"):
            v = _money(raw)
            if v is not None:
                key = out.pop("_label").replace(" ", "_").replace("-", "_")
                out[f"{section}_{key}"] = v
    out.pop("_label", None)
    return out


def kind_of(name: str) -> str:
    low = name.lower()
    for label, needles in KINDS:
        if any(n in low for n in needles):
            return label
    return "other"


def build(sleep: float) -> dict:
    idx = json.loads(_get(INDEX))["data"]
    counties = [r for r in idx if r.get("government_type") == "COUNTY"]
    canon = {n.lower().replace(" ", ""): n for n in FIPS_NAME.values()}

    def resolve(issuer: str) -> str | None:
        m = COUNTY_RE.match(CONDUIT_RE.sub("", issuer).strip())
        if m:
            return canon.get(m.group(1).lower().replace(" ", ""))
        # a related entity: take the LONGEST county name the string starts with,
        # so "Fort Bend County Toll Road Authority" resolves to Fort Bend rather
        # than to a shorter accidental prefix
        low = issuer.lower().replace(" ", "")
        best = None
        for k, v in canon.items():
            if low.startswith(k) and (best is None or len(k) > len(best[0])):
                best = (k, v)
        return best[1] if best else None

    # EVERY ISSUER THAT SHARES A URL IS ONE ISSUER. Names are gathered per page
    # first and the page is fetched once; an alias contributes its flag, not a
    # second set of figures. Doing this after the fetch would still have been
    # correct and would have cost 75 needless requests to somebody's server.
    pages: dict[str, dict] = {}
    unresolved = []
    for r in counties:
        county = resolve(r["issuer_name"])
        if county is None:
            unresolved.append(r["issuer_name"])
            continue
        p = pages.setdefault(BASE + r["url"], {"names": [], "county": county})
        p["names"].append(r["issuer_name"])
        # a page reached under two counties' names is a real ambiguity; keep the
        # first and record nothing silently
        p["county"] = p["county"] or county

    acc = {n: {"tax_supported": None, "revenue_supported": None,
               "total_outstanding": None, "issued_tax": None,
               "issued_revenue": None, "fiscal_year": None,
               "has_conduit_debt": False, "included_issuers": []}
           for n in FIPS_NAME.values()}
    unparsed, fetched = [], 0

    for i, (url, p) in enumerate(sorted(pages.items()), 1):
        names, county = p["names"], p["county"]
        try:
            page = _get(url, sleep=sleep)
        except RuntimeError as e:
            unparsed.append(f"{names[0]}: {e}")
            continue
        fetched += 1
        d = parse(page)
        if not d:
            unparsed.append(names[0])
            continue
        a = acc[county]
        tax = d.get("outstanding_tax_supported")
        rev = d.get("outstanding_revenue_supported")
        tot = d.get("outstanding_total_outstanding")
        # Every name on this page belongs to this one record. There is no
        # "related entity" to add: the board has already added them, and the
        # only honest thing left to do is say whose money is in the total.
        a.update(tax_supported=tax, revenue_supported=rev,
                 total_outstanding=tot, fiscal_year=d.get("fiscal_year"),
                 issued_tax=d.get("issued_tax_supported"),
                 issued_revenue=d.get("issued_revenue_supported"),
                 has_conduit_debt=any(CONDUIT_RE.search(n) for n in names),
                 included_issuers=sorted(names))
        if i % 40 == 0:
            print(f"  {i}/{len(pages)} pages", flush=True)

    counted = sum(1 for v in acc.values() if v["total_outstanding"] is not None)
    meta = {
        "source": "Texas Bond Review Board data center",
        "source_url": BASE + "/",
        "retrieved": date.today().isoformat(),
        "county_issuers_listed": len(counties),
        "distinct_issuer_pages": len(pages),
        "issuer_pages_fetched": fetched,
        "counties_with_their_own_figure": counted,
        "counties_without": sorted(n for n, v in acc.items()
                                   if v["total_outstanding"] is None),
        "issuers_unresolved": unresolved,
        "issuers_unparsed": unparsed,
        "aggregation_note":
            "A county's page is not the county government alone: the board "
            "rolls the county and every issuer it files alongside it — toll "
            "road authorities, housing finance, health facilities, industrial "
            "development and public facility corporations — into ONE record "
            "reached by several names. Harris is six names on one page and its "
            "revenue-supported balance is very largely the Harris County Toll "
            "Road Authority's. The tax-supported / revenue-supported split "
            "still separates what the taxing power backs from what it does "
            "not, which is the distinction that matters; included_issuers "
            "names whose debt is in each record so revenue_supported is never "
            "read as 'the county owes this too'.",
        "conduit_note":
            "A CONDUIT issuance is debt sold through a county on behalf of a "
            "private borrower: the borrower repays it, the county pledges "
            "nothing, and no taxpayer there is liable for a cent. The board's "
            "register marks such an issuer with a '-CONDUIT' suffix that "
            "resolves to the SAME page as the issuer itself — it is a search "
            "alias, not a second entity, and a first pass here read it as one "
            "and double-counted. has_conduit_debt is therefore a flag on the "
            "county, and the money it refers to already sits inside "
            "revenue_supported. It is never added to tax_supported.",
        "scope_note":
            "This is the COUNTY GOVERNMENT's debt alone, and it is usually the "
            "smaller part of what a rural acre is levied for. School district "
            "debt is normally the largest single component and a MUD's bonds "
            "can dwarf both; neither is included. Neither can be joined "
            "honestly either — an ISD crosses county lines and the board's "
            "register carries no geography — so apportioning them would be a "
            "guess dressed as a figure.",
        "reading_note":
            "A balance is not a rate. What a county owes says where a rate "
            "could go, not where it will: a county can retire debt, refund it, "
            "or levy against a growing base and never raise the rate at all. "
            "Only tax_supported is secured by the taxing power; "
            "revenue_supported is repaid from a project's own receipts or by a "
            "private borrower, and summing the two would tell a buyer they "
            "stand behind debts nobody will bill them for.",
    }
    return {"meta": meta, "counties": acc}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[1])
    ap.add_argument("--sleep", type=float, default=0.15,
                    help="pause between issuer pages (default 0.15s)")
    a = ap.parse_args(argv)
    doc = build(a.sleep)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "debt.json"), "w", encoding="utf-8") as fh:
        json.dump(doc["counties"], fh, indent=1, sort_keys=True)
    with open(os.path.join(OUT, "debt.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(doc["meta"], fh, indent=1, sort_keys=True)

    m, cs = doc["meta"], doc["counties"]
    print(f"  {m['county_issuers_listed']:,} issuer names collapse to "
          f"{m['distinct_issuer_pages']:,} pages; {m['issuer_pages_fetched']:,} read; "
          f"{m['counties_with_their_own_figure']} counties carry their own figure")
    worst = sorted(((n, v) for n, v in cs.items() if v["tax_supported"]),
                   key=lambda kv: -(kv[1]["tax_supported"] or 0))[:8]
    print(f"  {'county':14}{'tax-supported':>16}{'revenue':>15}{'conduit?':>10}  names")
    for n, v in worst:
        print(f"  {n:14}{v['tax_supported']:>16,}{(v['revenue_supported'] or 0):>15,}"
              f"{('yes' if v['has_conduit_debt'] else '-'):>10}  {len(v['included_issuers'])}")
    _c = [n for n, v in cs.items() if v["has_conduit_debt"]]
    print(f"  {len(_c)} counties flagged as carrying conduit debt inside their "
          f"revenue-supported balance: {_c[:8]}")
    if m["issuers_unresolved"]:
        print(f"  unresolved issuers: {m['issuers_unresolved'][:6]}")
    if m["issuers_unparsed"]:
        print(f"  unparsed: {len(m['issuers_unparsed'])} — {m['issuers_unparsed'][:3]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
