"""Same as pipeline.pre93_text, but without a database connection: writes COPY files and a load script into
db/_q/ (the query runner loads them). For shells that cannot reach Postgres.

    python3 -m pipeline.pre93_emit 48317 _q/tracts_48317.tsv
"""
import glob, json, os, re, sys

import yaml

from .legal_refs import refs
from .pre93_text import DDL, HERE, ROOT

fips, tract_file = sys.argv[1], sys.argv[2]
SKIPREFS = "--no-refs" in sys.argv
ONLY = sys.argv[sys.argv.index("--series") + 1] if "--series" in sys.argv else None
SUFFIX = ("_" + ONLY) if ONLY else ""
man = yaml.safe_load(open(os.path.join(HERE, "counties", fips + ".yaml"), encoding="utf-8"))
src = man.get("ocr_pre1993", "data/ocr_pre1993")
src = src if os.path.isabs(src) else os.path.join(ROOT, src)
Q = os.environ.get("EMIT_DIR") or os.path.join(os.path.dirname(HERE), "_q")
by_bs, by_b_s, by_abs = {}, {}, {}
for line in open(tract_file, encoding="utf-8"):
    tid, bk, sec, lbl = line.rstrip("\n").split("\t")
    if bk and sec and sec != "\\N":
        by_bs.setdefault((bk, sec.upper()), []).append(tid)
        by_b_s.setdefault((re.sub(r"T\d[NS]$", "", bk), sec.upper()), []).append(tid)
    m = re.match(r"A-(\d+)$", lbl)
    if m:
        by_abs.setdefault(m.group(1), []).append(tid)
esc = lambda s: s.replace("\\", "\\\\").replace("\t", " ").replace("\n", "\\n").replace("\r", " ").replace("\x00", "")
pf = open(os.path.join(Q, "pre93_pages_%s%s.tsv" % (fips, SUFFIX)), "w", encoding="utf-8")
lf = open(os.path.join(Q, "pre93_links_%s%s.tsv" % (fips, SUFFIX)), "w", encoding="utf-8")
npages = nlinks = 0
for f in sorted(glob.glob(os.path.join(src, "*", "*.jsonl"))):
    m = re.match(r"([A-Z]+)_(\w+)\.jsonl$", os.path.basename(f))
    if not m:
        continue
    series, vol = m.group(1), m.group(2)
    if ONLY and series != ONLY:
        continue
    seen = set()
    for line in open(f, encoding="utf-8"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not r.get("text") or r["page"] in seen:
            continue
        seen.add(r["page"])
        pf.write("\t".join([fips, series, vol, str(r["page"]), str(r.get("mean_conf") or "\\N"), esc(r["text"])]) + "\n")
        npages += 1
        s, a = refs(r["text"]) if not SKIPREFS else (set(), set())
        links = set()
        for bk, sec in s:
            if "T" in bk[1:] and (bk, sec) in by_bs:
                links |= {(t, "sec_blk_twp") for t in by_bs[(bk, sec)]}
            else:
                links |= {(t, "sec_blk") for t in by_b_s.get((re.sub(r"T\d[NS]$", "", bk), sec), [])}
        for ab in a:
            links |= {(t, "abstract") for t in by_abs.get(ab, [])}
        for t, how in links:
            lf.write("\t".join([series, vol, str(r["page"]), t, how]) + "\n")
            nlinks += 1
pf.close(); lf.close()
sql = DDL + """
DELETE FROM pre93_page_tract WHERE page_id IN (SELECT id FROM pre93_page WHERE county_fips = '%(f)s');
DELETE FROM pre93_page WHERE county_fips = '%(f)s';
\\copy pre93_page (county_fips, series, volume, pdf_page, mean_conf, text) FROM '/q/pre93_pages_%(f)s.tsv'
CREATE TEMP TABLE _l (series text, volume text, pdf_page int, tract_id bigint, how text);
\\copy _l FROM '/q/pre93_links_%(f)s.tsv'
INSERT INTO pre93_page_tract (page_id, tract_id, how)
SELECT p.id, l.tract_id, l.how FROM _l l JOIN pre93_page p ON p.county_fips = '%(f)s' AND p.series = l.series AND p.volume = l.volume AND p.pdf_page = l.pdf_page;
SELECT series, count(*) pages FROM pre93_page WHERE county_fips = '%(f)s' GROUP BY 1;
SELECT how, count(*), count(DISTINCT tract_id) FROM pre93_page_tract GROUP BY 1;
""" % {"f": fips}
open(os.path.join(Q, "pre93_load_%s.sql.tmp" % fips), "w").write(sql)
os.replace(os.path.join(Q, "pre93_load_%s.sql.tmp" % fips), os.path.join(Q, "pre93_load_%s.sql" % fips))
print("pages %d, links %d" % (npages, nlinks))
