#!/usr/bin/env python3
"""
build_power_prices — the prices and the mix the power economics read.
    python3 platform/bulk/build_power_prices.py --years 2022 2023 2024 2025 2026
Three public series into data/ercot/power_prices.json:
  1. ERCOT real-time settlement point prices at the load zones and hubs —
     the yearly archive of 15-minute prices (MIS report 13061,
     RTMLZHBSPP_<year>), read sheet by sheet and reduced per settlement
     point to the mean, the median, the 95th percentile, the maximum, the
     share of intervals under $0, over $100 and over $1,000, the monthly
     means and the mean by hour of the day across June–September (the
     4CP season's shape).
  2. ERCOT's generation by energy source, daily (EIA-930 via the EIA API,
     respondent ERCO) — the year's mix by fuel.
  3. Texas industrial retail electricity price, monthly (EIA-861M via the
     EIA API) — the all-in figure the market prices are checked against.
ERCOT market information is public under ERCOT's own terms; EIA data is
public domain. Nothing here is a forecast: a year's average is what that
year did, and the file says which year.
"""
from __future__ import annotations
import argparse, io, json, os, ssl, statistics, time, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "ercot", "power_prices.json")
LIST = "https://www.ercot.com/misapp/servlets/IceDocListJsonWS?reportTypeId=13061"
DL = "https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId={id}"
EIA = "https://api.eia.gov/v2"
CA = "/root/.ccr/ca-bundle.crt"
POINTS = ("LZ_AEN", "LZ_CPS", "LZ_HOUSTON", "LZ_LCRA", "LZ_NORTH", "LZ_RAYBN", "LZ_SOUTH", "LZ_WEST", "HB_HOUSTON", "HB_NORTH", "HB_SOUTH", "HB_WEST", "HB_PAN", "HB_HUBAVG", "HB_BUSAVG")
FUELS = {"NG": "gas", "WND": "wind", "SUN": "solar", "COL": "coal", "NUC": "nuclear", "BAT": "battery", "WAT": "hydro", "OTH": "other", "UES": "storage_other", "OIL": "oil"}


def _ctx():
    return ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)


def _get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-power)"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
        return r.read()


def listing() -> dict:
    d = json.loads(_get(LIST))
    return {x["Document"]["FriendlyName"]: x["Document"] for x in d["ListDocsByRptTypeRes"]["DocumentList"]}


def year_zip(year: int, cache: str | None) -> bytes:
    p = os.path.join(cache, f"spp{year}.zip") if cache else None
    if p and os.path.exists(p):
        with open(p, "rb") as fh:
            return fh.read()
    doc = listing().get(f"RTMLZHBSPP_{year}")
    if not doc:
        raise SystemExit(f"ERCOT's archive lists no RTMLZHBSPP_{year}")
    b = _get(DL.format(id=doc["DocID"]), timeout=600)
    if p and cache:
        os.makedirs(cache, exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(b)
    return b


def reduce_year(blob: bytes) -> dict:
    """Per settlement point: the statistics of the year's 15-minute prices."""
    import openpyxl
    z = zipfile.ZipFile(io.BytesIO(blob))
    name = next(n for n in z.namelist() if n.endswith(".xlsx"))
    wb = openpyxl.load_workbook(io.BytesIO(z.read(name)), read_only=True)
    vals: dict[str, list] = {p: [] for p in POINTS}
    monthly: dict[str, list] = {p: [[] for _ in range(12)] for p in POINTS}
    hourly: dict[str, list] = {p: [[] for _ in range(24)] for p in POINTS}
    for si, sheet in enumerate(wb.sheetnames):
        ws = wb[sheet]
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0 or not row:
                continue
            p = str(row[4])
            if p not in vals:
                continue
            try:
                v = float(str(row[6])); h = int(str(row[1])); mon = int(str(row[0])[:2])
            except (TypeError, ValueError):
                continue
            vals[p].append(v); monthly[p][mon - 1].append(v)
            if 6 <= mon <= 9:
                hourly[p][(h - 1) % 24].append(v)
    out = {}
    for p, xs in vals.items():
        if not xs:
            continue
        xs.sort()
        n = len(xs)
        out[p] = {"mean": round(sum(xs) / n, 2), "p50": round(xs[n // 2], 2), "p95": round(xs[int(n * 0.95)], 2), "max": round(xs[-1], 2), "min": round(xs[0], 2),
                  "share_neg": round(sum(1 for v in xs if v < 0) / n, 4), "share_gt100": round(sum(1 for v in xs if v > 100) / n, 4), "share_gt1000": round(sum(1 for v in xs if v > 1000) / n, 4),
                  "monthly": [round(sum(m) / len(m), 2) if m else None for m in monthly[p]],
                  "summer_hourly": [round(sum(hh) / len(hh), 2) if hh else None for hh in hourly[p]], "intervals": n}
    return out


def eia_mix(year: int) -> dict:
    url = (f"{EIA}/electricity/rto/daily-fuel-type-data/data/?api_key=DEMO_KEY&frequency=daily&data[0]=value&facets[respondent][]=ERCO&facets[timezone][]=Central"
           f"&start={year}-01-01&end={year}-12-31&length=5000")
    d = json.loads(_get(url))
    rows = (d.get("response") or {}).get("data") or []
    tot: dict[str, float] = {}
    days = set()
    for r in rows:
        f = FUELS.get(r.get("fueltype"), str(r.get("fueltype")).lower())
        tot[f] = tot.get(f, 0.0) + float(r.get("value") or 0)
        days.add(r.get("period"))
    gen = {k: v for k, v in tot.items() if v > 0}
    s = sum(gen.values()) or 1.0
    return {"mwh": {k: round(v) for k, v in sorted(tot.items(), key=lambda kv: -kv[1])}, "share": {k: round(v / s, 4) for k, v in sorted(gen.items(), key=lambda kv: -kv[1])},
            "renewable_share": round((gen.get("wind", 0) + gen.get("solar", 0) + gen.get("hydro", 0)) / s, 4), "days": len(days), "rows": len(rows)}


def eia_retail(months: int = 60) -> list:
    url = (f"{EIA}/electricity/retail-sales/data/?api_key=DEMO_KEY&frequency=monthly&data[0]=price&data[1]=sales&facets[stateid][]=TX&facets[sectorid][]=IND"
           f"&sort[0][column]=period&sort[0][direction]=desc&length={months}")
    d = json.loads(_get(url))
    return [{"period": r["period"], "cents_per_kwh": float(r["price"]), "gwh": round(float(r["sales"]), 1)} for r in (d.get("response") or {}).get("data") or [] if r.get("price")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", type=int, default=[2022, 2023, 2024, 2025, 2026])
    ap.add_argument("--cache", default=None, help="a directory holding spp<year>.zip already downloaded")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    out = {"prices": {}, "mix": {}, "retail_tx_industrial": [], "meta": {}}
    if os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as fh:
            out.update(json.load(fh))
    for y in a.years:
        t = time.time()
        out["prices"][str(y)] = reduce_year(year_zip(y, a.cache))
        pts = out["prices"][str(y)]
        print(f"{y}: {len(pts)} settlement points, {pts.get('LZ_NORTH', {}).get('intervals', 0):,} intervals; LZ_NORTH mean ${pts.get('LZ_NORTH', {}).get('mean')}  LZ_WEST ${pts.get('LZ_WEST', {}).get('mean')}  ({time.time() - t:,.0f} s)")
        try:
            out["mix"][str(y)] = eia_mix(y)
            print(f"   mix: {out['mix'][str(y)]['share']}")
        except Exception as e:
            print(f"   mix not read: {e}")
    try:
        out["retail_tx_industrial"] = eia_retail()
    except Exception as e:
        print(f"retail not read: {e}")
    out["meta"] = {"prices": "ERCOT real-time settlement point prices at load zones and trading hubs, 15-minute, yearly archive (MIS report 13061, RTMLZHBSPP_<year>); ERCOT public market information under ERCOT's terms",
                   "mix": "EIA-930 daily generation by energy source, balancing authority ERCO, via the EIA API (public domain)",
                   "retail": "EIA-861M Texas industrial average retail price, monthly, via the EIA API (public domain)",
                   "retrieved": time.strftime("%Y-%m-%d"), "years": sorted(out["prices"]), "note": "a year's statistics are what that year did; the current year runs to the archive's publish date"}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    os.replace(a.out + ".tmp", a.out)
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
