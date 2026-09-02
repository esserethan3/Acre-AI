#!/usr/bin/env python3
"""
build_nfip — NFIP flood-insurance claims per census tract, Texas, from
OpenFEMA, pulled once:

    python3 platform/bulk/build_nfip.py

    data/facilities/nfip_claims.json   {tract GEOID: [claims, claims since 2015,
                                        dollars paid on buildings and contents,
                                        claims rated outside the SFHA]} for every
                                        Texas tract with a claim (393,669 claims
                                        as of the 2026 pull)

Public domain (FEMA OpenFEMA, FimaNfipClaims v2). A tract's claim count is
the empirical complement to the flood map: Houston's worst floods paid out
mostly in X zones. It is a count over the tract and its 45-year history,
never this parcel's — and a tract with no NFIP policies has no claims
however often it floods. The sentence says both.
"""
from __future__ import annotations
import json, os, ssl, sys, time, urllib.parse, urllib.request
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import FACILITIES                             # noqa: E402

API = "https://www.fema.gov/api/open/v2/FimaNfipClaims"
PAGE = 10000
SINCE = 2015
_CA = "/root/.ccr/ca-bundle.crt"


def _get(url: str, retries: int = 5) -> dict:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-nfip)"}),
                                        timeout=300, context=ctx) as r:
                return json.loads(r.read())
        except Exception as e:
            if attempt == retries - 1:
                raise SystemExit(f"OpenFEMA unreachable: {str(e)[:100]}")
            time.sleep(min(60, 5 * 2 ** attempt))
    return {}


def pull() -> dict:
    tracts: dict = {}
    skip = total = 0
    while True:
        d = _get(API + "?" + urllib.parse.urlencode({
            "$filter": "state eq 'TX'", "$select": "censusTract,yearOfLoss,amountPaidOnBuildingClaim,"
                                                   "amountPaidOnContentsClaim,floodZoneCurrent",
            "$orderby": "id", "$top": PAGE, "$skip": skip}))
        rows = d.get("FimaNfipClaims") or []
        for c in rows:
            t = (c.get("censusTract") or "").strip()
            if len(t) != 11:
                continue
            a = tracts.setdefault(t, [0, 0, 0.0, 0])
            a[0] += 1
            if (c.get("yearOfLoss") or 0) >= SINCE:
                a[1] += 1
            a[2] += float(c.get("amountPaidOnBuildingClaim") or 0) + float(c.get("amountPaidOnContentsClaim") or 0)
            z = (c.get("floodZoneCurrent") or "").strip().upper()
            if z[:1] in ("X", "B", "C"):
                a[3] += 1
        total += len(rows)
        print(f"  {total:,} claims, {len(tracts):,} tracts", flush=True)
        if len(rows) < PAGE:
            break
        skip += PAGE
    for a in tracts.values():
        a[2] = round(a[2])
    return {"claims": total, "tracts": tracts}


def main() -> None:
    print("OpenFEMA NFIP claims, Texas → data/facilities/nfip_claims.json")
    got = pull()
    dest = os.path.join(FACILITIES, "nfip_claims.json")
    os.makedirs(FACILITIES, exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"source": "FEMA OpenFEMA FimaNfipClaims v2, state TX — public domain", "api": API,
                   "retrieved": date.today().isoformat(), "claims": got["claims"], "since": SINCE,
                   "fields": ["claims", f"claims with year of loss {SINCE} or later",
                              "dollars paid on building and contents claims", "claims whose current-rated zone is X/B/C (outside the SFHA)"],
                   "note": "a tract's count over the programme's history, never this parcel's; a tract without policies has no claims however often it floods",
                   "tracts": got["tracts"]}, fh, separators=(",", ":"))
    print(f"  {os.path.basename(dest):<28} {len(got['tracts']):>6,} tracts  {os.path.getsize(dest)/1e6:.1f} MB")


if __name__ == "__main__":
    main()
