#!/usr/bin/env python3
"""
build_land_values — USDA's annual Land Values summary for Texas, pulled once:

    python3 platform/bulk/build_land_values.py

    data/facilities/land_values.json   Texas farm real estate, cropland and
                                       pasture value per acre, this year and
                                       last, from NASS's August release

A state average of agricultural land is not a development comp; it is the
floor a raw tract trades at as dirt, and the one public land price series
that exists for a non-disclosure state. The price card uses it as context,
never as the comparable. Public domain (USDA NASS).
"""
from __future__ import annotations
import json, os, re, ssl, sys, urllib.request
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import FACILITIES                             # noqa: E402

PAGE = "https://usda.library.cornell.edu/publication/agricultural-land-values"
_CA = "/root/.ccr/ca-bundle.crt"
SERIES = ("Farm Real Estate", "Cropland", "Pasture")


def _get(u: str) -> bytes:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=120, context=ctx) as r:
        return r.read()


def latest_txt() -> tuple[str, str]:
    """(release date, URL of the text file) of the newest release."""
    html = _get(PAGE).decode("utf-8", "replace")
    rel = sorted(set(re.findall(r"/publication/agricultural-land-values/(\d{4}-\d{2}-\d{2})", html)))
    if not rel:
        raise SystemExit("USDA land values: no release found on the publication page")
    page = _get(f"{PAGE}/{rel[-1]}").decode("utf-8", "replace")
    m = re.search(r'href="(/sites/default/release-files/\d+/land\d+\.txt)"', page)
    if not m:
        raise SystemExit(f"USDA land values: no text file on the {rel[-1]} release page")
    return rel[-1], "https://usda.library.cornell.edu" + m.group(1)


def parse_texas(txt: str) -> dict:
    """{series: {year: $/acre}} for Texas from the state tables: the Texas row
    of each 'Value per Acre' table, its year columns from the table header."""
    out: dict = {}
    lines = txt.splitlines()
    section = None
    years: list = []
    for line in lines:
        s = line.strip()
        for name in SERIES:
            if re.match(rf"^{name}\b.*(Value per Acre|Average Value per Acre)", s, re.I) or re.match(rf"^{name} Average Value per Acre", s, re.I):
                section = name
        if section and re.search(r"\b(20\d\d)\b.*\b(20\d\d)\b", s) and "dollars" in s.lower() + " ":
            years = re.findall(r"\b(20\d\d)\b", s)
        if section and re.match(r"^Texas\b", s):
            nums = [float(x.replace(",", "")) for x in re.findall(r"[\d,]+(?:\.\d+)?", s[5:]) if x.replace(",", "").replace(".", "").isdigit()]
            vals = [n for n in nums if n >= 100]
            if vals:
                yrs = years[-len(vals):] if len(years) >= len(vals) else [str(date.today().year - len(vals) + 1 + i) for i in range(len(vals))]
                out.setdefault(section, {})
                for y, v in zip(yrs, vals):
                    out[section][y] = v
                section = None
    return out


def main() -> None:
    print("USDA NASS Land Values summary, Texas → data/facilities/land_values.json")
    rel, url = latest_txt()
    txt = _get(url).decode("utf-8", "replace")
    tx = parse_texas(txt)
    if not tx:
        raise SystemExit("USDA land values: the Texas rows were not found — the table layout changed; fix parse_texas")
    dest = os.path.join(FACILITIES, "land_values.json")
    os.makedirs(FACILITIES, exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"source": "USDA NASS, Land Values Summary — public domain", "release": rel, "url": url,
                   "retrieved": date.today().isoformat(), "state": "Texas", "unit": "dollars per acre, state average",
                   "note": "agricultural land, a floor for raw dirt and not a development comp",
                   "texas": tx}, fh, indent=1, sort_keys=True)
    print(f"  release {rel}: " + "; ".join(f"{k} " + ", ".join(f"{y} ${v:,.0f}" for y, v in sorted(d.items())) for k, d in tx.items()))


if __name__ == "__main__":
    main()
