#!/usr/bin/env python3
"""
build_nmtc — the CDFI Fund's New Markets Tax Credit Low-Income Community
eligibility for Texas census tracts, from the Fund's own published workbook:

    python3 platform/bulk/build_nmtc.py [--raw DIR]

    data/incentives/nmtc_lic_tx.json.gz
        {"meta": …, "tracts": {GEOID11: [lic, metro, poverty_pct, mfi_pct, unemp_ratio, severe, deep, high_migration_rural]}}

THE SOURCE. "New Markets Tax Credit 2016-2020 ACS Low-Income Communities and
Distress" (cdfifund.gov, Documents → Geographic Reports), sheet "2016-2020":
one row per 2020 census tract with the Fund's own answer to "does the tract
qualify as a Low-Income Community (poverty ≥ 20%, or median family income ≤ 80%
of the applicable benchmark, or a high-migration rural tract)", and its
severe- and deep-distress flags. This reads the Fund's answers as published —
column C for LIC and columns N–P for the distress tiers — and never recomputes
them; columns E and G are Excel formulas in the workbook and are not read.
The MFI column holds a ratio (1.04 = 104% of the benchmark) whatever its
header says, and is stored as a percentage.

WHAT IT IS NOT. LIC status makes a tract eligible ground for a qualified
low-income community investment; it is not an allocation, not a credit amount
and not a statement that a CDE would finance a project here. "NO" means the
tract does not qualify on the Fund's tract data; the targeted-populations route
and a CDE's own priorities are separate questions. "NA" in the workbook (too few
ACS observations) is kept as None, never as zero. A tract absent from the file
is not evaluated. The Fund's CIMS mapping system is the authority for an
address.

Terms: U.S. Treasury (CDFI Fund) publication; U.S. government work.
"""
from __future__ import annotations
import argparse, gzip, hashlib, io, json, os, ssl, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "incentives", "nmtc_lic_tx.json.gz")
NAME = "NMTC_LIC_Eligibility_Dataset_9_3_2026.xlsx"
URL = "https://www.cdfifund.gov/system/files?file=2026-09/" + NAME
PAGE = "https://www.cdfifund.gov/documents/geographic-reports"
_CA = "/root/.ccr/ca-bundle.crt"


def _fetch(raw: str | None) -> bytes:
    if raw and os.path.exists(os.path.join(raw, NAME)):
        with open(os.path.join(raw, NAME), "rb") as fh:
            return fh.read()
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (acre-nmtc)"}), timeout=300, context=ctx) as r:
                return r.read()
        except OSError as e:
            last = e
    raise SystemExit(f"{URL}: {last}")


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _yn(v):
    s = str(v or "").strip().upper()
    return 1 if s == "YES" else 0 if s == "NO" else None


def build(blob: bytes) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(blob), read_only=True)
    ws = wb["2016-2020"]
    head = None
    tracts: dict = {}
    for row in ws.iter_rows(values_only=True):
        if head is None:
            if row and str(row[0] or "").startswith("2020 Census Tract"):
                head = [str(c or "") for c in row]
                assert "Low-Income Community" in head[2] and "Severe Distress" in head[14] and "Deep Distress" in head[15], head
            continue
        g = str(row[0] or "").strip()
        if not g.startswith("48"):
            continue
        g = g.zfill(11)
        mfi = _num(row[5])
        tracts[g] = [_yn(row[2]), (str(row[1] or "").strip() or None), _num(row[3]), None if mfi is None else round(mfi * 100, 1),
                     _num(row[11]), _yn(row[14]), _yn(row[15]), _yn(row[13])]
    return tracts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", help="directory already holding the workbook")
    a = ap.parse_args()
    blob = _fetch(a.raw)
    tracts = build(blob)
    if len(tracts) < 6000:
        raise SystemExit(f"incomplete read ({len(tracts)} Texas tracts); the old store is kept")
    meta = {"source": "CDFI Fund (U.S. Treasury) — New Markets Tax Credit 2016-2020 ACS Low-Income Communities and Distress",
            "page": PAGE, "url": URL, "file": NAME, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
            "published": "2026-09-09 (the page's 'Updated' date); data 2016-2020 ACS; 2020 census tracts",
            "retrieved": date.today().isoformat(),
            "columns": ["lic (1 yes / 0 no, the Fund's column C)", "OMB metro/non-metro 2020", "poverty rate %", "tract MFI as % of the applicable benchmark",
                        "tract/national unemployment ratio", "severe distress (1/0)", "deep distress (1/0)", "high-migration rural county tract (1/0)"],
            "missing": "None = the workbook's NA (too few ACS observations) — never zero; a tract absent from the file is not evaluated",
            "counts": {"tracts": len(tracts), "lic": sum(1 for v in tracts.values() if v[0] == 1),
                       "severe": sum(1 for v in tracts.values() if v[5] == 1), "deep": sum(1 for v in tracts.values() if v[6] == 1)},
            "meaning": "eligible ground for a qualified low-income community investment (26 USC §45D(e)) — not an allocation, a credit amount or a CDE's commitment",
            "terms": "U.S. government work"}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump({"meta": meta, "tracts": tracts}, fh, separators=(",", ":"))
    os.replace(tmp, OUT)
    c = meta["counts"]
    print(f"NMTC LIC → {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT) / 1e6:.2f} MB): {c['tracts']:,} Texas tracts, "
          f"{c['lic']:,} Low-Income Communities ({c['severe']:,} severe distress, {c['deep']:,} deep)")


if __name__ == "__main__":
    main()
