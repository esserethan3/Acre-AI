"""Load OCR text of the pre-1993 books (ocr_pre1993 output) and tie each page to the tracts it describes.

    python -m pipeline.pre93_text 48317

Reads <ocr_pre1993>/<SERIES>/<SERIES>_<vol>.jsonl (from the county manifest), reloads any volume whose page
count changed, then extracts section/block/township and abstract references per page (pipeline.legal_refs)
and writes pre93_page_tract (how = 'sec_blk_twp' | 'sec_blk' | 'abstract'). Pages are full-text searchable
(pre93_page.tsv) through the app's Old records search.
"""
import glob, io, json, os, re, sys

import yaml

from .dbconn import connect
from .legal_refs import refs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

DDL = """
CREATE TABLE IF NOT EXISTS pre93_page (
    id bigserial PRIMARY KEY, county_fips char(5) NOT NULL, series text NOT NULL, volume text NOT NULL,
    pdf_page int NOT NULL, mean_conf numeric, text text NOT NULL,
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    UNIQUE (county_fips, series, volume, pdf_page));
CREATE INDEX IF NOT EXISTS pre93_page_tsv ON pre93_page USING gin (tsv);
CREATE TABLE IF NOT EXISTS pre93_page_tract (page_id bigint, tract_id bigint, how text);
CREATE INDEX IF NOT EXISTS pre93_page_tract_t ON pre93_page_tract (tract_id);
CREATE INDEX IF NOT EXISTS pre93_page_tract_p ON pre93_page_tract (page_id);
"""


def main():
    fips = sys.argv[1]
    man = yaml.safe_load(open(os.path.join(HERE, "counties", fips + ".yaml"), encoding="utf-8"))
    src = man.get("ocr_pre1993", "data/ocr_pre1993")
    src = src if os.path.isabs(src) else os.path.join(ROOT, src)
    with connect() as conn:
        conn.execute(DDL)
        tracts = conn.execute("SELECT id, upper(coalesce(block_key, '')), section, abstract_label FROM survey_tract WHERE county_fips = %s", (fips,)).fetchall()
        by_bs, by_b_s, by_abs = {}, {}, {}
        for tid, bk, sec, lbl in tracts:
            if bk and sec:
                by_bs.setdefault((bk, str(sec).upper()), []).append(tid)
                by_b_s.setdefault((re.sub(r"T\d[NS]$", "", bk), str(sec).upper()), []).append(tid)
            m = re.match(r"A-(\d+)$", lbl or "")
            if m:
                by_abs.setdefault(m.group(1), []).append(tid)
        loaded = 0
        for f in sorted(glob.glob(os.path.join(src, "*", "*.jsonl"))):
            m = re.match(r"([A-Z]+)_(\w+)\.jsonl$", os.path.basename(f))
            if not m:
                continue
            series, vol = m.group(1), m.group(2)
            pages = []
            for line in open(f, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("text"):
                    pages.append((r["page"], r.get("mean_conf"), r["text"].replace("\x00", "")))
            have = conn.execute("SELECT count(*) FROM pre93_page WHERE county_fips = %s AND series = %s AND volume = %s", (fips, series, vol)).fetchone()[0]
            if have == len({p[0] for p in pages}):
                continue
            conn.execute("DELETE FROM pre93_page_tract WHERE page_id IN (SELECT id FROM pre93_page WHERE county_fips = %s AND series = %s AND volume = %s)", (fips, series, vol))
            conn.execute("DELETE FROM pre93_page WHERE county_fips = %s AND series = %s AND volume = %s", (fips, series, vol))
            seen = set()
            with conn.cursor() as cur:
                with cur.copy("COPY pre93_page (county_fips, series, volume, pdf_page, mean_conf, text) FROM STDIN") as cp:
                    for pg, conf, text in pages:
                        if pg in seen:
                            continue
                        seen.add(pg)
                        cp.write_row((fips, series, vol, pg, conf, text))
            ids = dict(conn.execute("SELECT pdf_page, id FROM pre93_page WHERE county_fips = %s AND series = %s AND volume = %s", (fips, series, vol)).fetchall())
            links = []
            for pg, conf, text in pages:
                pid = ids.get(pg)
                if not pid:
                    continue
                s, a = refs(text)
                for bk, sec in s:
                    if "T" in bk[1:] and (bk, sec) in by_bs:
                        links += [(pid, t, "sec_blk_twp") for t in by_bs[(bk, sec)]]
                    else:
                        links += [(pid, t, "sec_blk") for t in by_b_s.get((re.sub(r"T\d[NS]$", "", bk), sec), [])]
                for ab in a:
                    links += [(pid, t, "abstract") for t in by_abs.get(ab, [])]
            if links:
                with conn.cursor() as cur:
                    with cur.copy("COPY pre93_page_tract (page_id, tract_id, how) FROM STDIN") as cp:
                        for row in set(links):
                            cp.write_row(row)
            loaded += 1
            print("%s %s: %d pages, %d tract links" % (series, vol, len(seen), len(set(links))), flush=True)
        print("volumes loaded or refreshed: %d" % loaded)


if __name__ == "__main__":
    main()
