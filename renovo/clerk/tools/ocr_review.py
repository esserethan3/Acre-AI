"""Write what the OCR indexer reads from each document to a CSV, for checking against the images before loading.

    python -m clerk.tools.ocr_review loving [--out review.csv]
"""
import argparse, csv, glob, json, os

from ..core import load_config
from ..adapters import ocr_index


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.tools.ocr_review")
    ap.add_argument("county")
    ap.add_argument("--out")
    a = ap.parse_args()
    cfg = load_config(a.county)
    out = a.out or os.path.join(cfg["ocr_dir"], "review.csv")
    rows = []
    for f in sorted(glob.glob(os.path.join(cfg["ocr_dir"], "*.jsonl"))):
        ocr_index.extract(f, dict(cfg=cfg), rows.append)
    with open(out, "w", newline="", encoding="utf8") as fh:
        w = csv.writer(fh)
        w.writerow(["image", "inst_key", "recorded", "type", "vol", "page", "confidence", "grantors", "grantees",
                    "legals", "flags", "page1_start"])
        for r in rows:
            w.writerow([r["image_rel"], r["inst_key"], r["recorded_date"], r["inst_type_raw"], r["volume"], r["page"],
                        r["confidence"], " | ".join(n for role, n in r["parties"] if role == "grantor"),
                        " | ".join(n for role, n in r["parties"] if role == "grantee"),
                        " | ".join("sec %s blk %s abst %s %s" % (l.get("section"), l.get("block"), l.get("abstract"),
                                                                 l.get("survey") or "") for l in r["legals"]),
                        r["flags"], r["description"][:300]])
    n = len(rows) or 1
    has = lambda k: sum(1 for r in rows if k(r)) * 100 // n
    print("%d documents -> %s" % (len(rows), out))
    print("  type read %d%%, parties %d%%, legal %d%%, volume/page %d%%" % (
        has(lambda r: r["inst_type_raw"] != "UNKNOWN"), has(lambda r: r["parties"]), has(lambda r: r["legals"]),
        has(lambda r: r["volume"])))


if __name__ == "__main__":
    main()
