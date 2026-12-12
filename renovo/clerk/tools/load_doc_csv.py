"""Load a county whose adapter emits one record per document with an image path (doc_csv_index, crosby_pipe)
straight into Postgres.

    python -m clerk.tools.load_doc_csv ector [--force] [--no-db]

Run from the db folder. Steps:
  1. extract   every CSV the county file lists -> JSONL (cached by file fingerprint; --force re-parses)
  2. stage     JSONL -> TSV files in schema/_clerk_load_<slug>/ (one row per instrument key; the same document
               listed in two overlapping exports is kept once, with every image path it was given)
  3. load      psql in the db container: 019_clerk_merge (replaces what this county's doc_csv_index load put in
               before), instrument_image, then the survey-tract fallbacks 050 and 064

The python -m clerk <county> load path cannot carry image paths, which is why Andrews, Howard and Winkler were
loaded with a hand-written load_<county>.sql; this does the same for any doc_csv_index county.
"""
import argparse, glob, json, os, subprocess, sys, time

from ..__main__ import do_extract
from ..core import load_config, work_dir
from ..normalize import norm_name, is_entity, classify_type

DB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCHEMA = os.path.join(DB, "schema")


def _cell(v):
    if v is None:
        return r"\N"
    if isinstance(v, bool):
        return "t" if v else "f"
    return (str(v).replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r"))


class Tsv:
    def __init__(self, folder, name):
        self.path = os.path.join(folder, name + ".tsv")
        self.fh = open(self.path, "w", encoding="utf8", newline="\n")
        self.n = 0

    def add(self, *vals):
        self.fh.write("\t".join(_cell(v) for v in vals) + "\n")
        self.n += 1

    def close(self):
        self.fh.close()


SQL = r"""-- written by clerk/tools/load_doc_csv.py for {name} ({fips})
\set ON_ERROR_STOP on
\timing on
\i /schema/049_instrument_image.sql
TRUNCATE stage_instrument, stage_party, stage_legal, stage_ref, stage_source_file, stage_probate, stage_court, stage_type_map, stage_lot, stage_idx_book, stage_idx_page, stage_page_sample;
\copy stage_instrument (county_fips, series, inst_key, inst_number, volume, page, inst_type_raw, recorded_date, instrument_date, description, adapter, source_path, source_page, confidence, flags) FROM '{d}/stage_instrument.tsv'
\copy stage_party (county_fips, series, inst_key, role, seq, name_raw, name_norm, is_entity) FROM '{d}/stage_party.tsv'
\copy stage_legal (county_fips, series, inst_key, seq, aliquot, section, block, township, survey, abstract, acres) FROM '{d}/stage_legal.tsv'
\copy stage_lot (county_fips, series, inst_key, seq, lot, part, block, subdivision, sub_key, town) FROM '{d}/stage_lot.tsv'
\copy stage_ref (county_fips, series, inst_key, ref_series, ref_volume, ref_page) FROM '{d}/stage_ref.tsv'
\copy stage_type_map (county_fips, raw, canonical, category) FROM '{d}/stage_type_map.tsv'
{extra}
-- instrument_lot.lot is NOT NULL; block-only rows are left out
DELETE FROM stage_lot WHERE lot IS NULL OR coalesce(sub_key, '') = '' OR subdivision ~ '^(BK|BLK|SEC)\b';
UPDATE stage_lot SET part = coalesce(part, false), block = coalesce(block, '') WHERE part IS NULL OR block IS NULL;
SELECT count(*) AS staged FROM stage_instrument;
\i /schema/019_clerk_merge.sql
TRUNCATE stage_image;
\copy stage_image (county_fips, series, inst_key, rel_path, pages, related_doc) FROM '{d}/stage_image.tsv'
DELETE FROM instrument_image WHERE county_fips = '{fips}';
INSERT INTO instrument_image (instrument_id, county_fips, rel_path, pages, related_doc)
SELECT i.id, '{fips}', string_agg(DISTINCT s.rel_path, '|'), max(s.pages), max(s.related_doc)
FROM stage_image s
JOIN instrument i ON i.county_fips = s.county_fips AND i.series = s.series AND i.inst_key = s.inst_key
                 AND i.adapter = '{adapter}'
GROUP BY i.id;
TRUNCATE stage_image;
\set county {fips}
\i /schema/050_legal_link_fallback.sql
\i /schema/064_legal_link_survey.sql
ANALYZE instrument; ANALYZE instrument_legal; ANALYZE instrument_image; ANALYZE instrument_party;
\echo ==== {name} ====
SELECT count(*) instruments, min(recorded_date) first_recorded, max(recorded_date) last_recorded FROM instrument WHERE county_fips = '{fips}';
SELECT count(*) with_image FROM instrument_image WHERE county_fips = '{fips}';
SELECT count(DISTINCT l.tract_id) tracts_with_docs, (SELECT count(*) FROM survey_tract WHERE county_fips = '{fips}') tracts
FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id WHERE i.county_fips = '{fips}' AND l.tract_id IS NOT NULL;
SELECT coalesce(l.match_method, '(not on a tract)') match_method, count(*) FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
WHERE i.county_fips = '{fips}' GROUP BY 1 ORDER BY 2 DESC;
SELECT category, count(*) FROM instrument WHERE county_fips = '{fips}' GROUP BY 1 ORDER BY 2 DESC;
"""


def stage(cfg, out, log=print):
    fips = cfg["county_fips"]
    os.makedirs(out, exist_ok=True)
    T = {k: Tsv(out, "stage_" + k) for k in ("instrument", "party", "legal", "lot", "ref", "type_map", "image")}
    overrides = {k.upper(): v for k, v in (cfg.get("type_overrides") or {}).items()}
    seen, seen_typed, types = {}, set(), set()
    n = dup = no_img = 0
    adapter = cfg["adapters"][0]["name"]
    files = sorted(glob.glob(os.path.join(work_dir(cfg, "extract", adapter), "*.jsonl")))
    for f in files:
        for line in open(f, encoding="utf8"):
            r = json.loads(line)
            if r.get("kind") != "instrument":
                continue
            key = (fips, r["series"], r["inst_key"])
            typ = r.get("inst_type_raw") or ""
            if key in seen and seen[key] == r.get("source_path") and (key + (typ,)) not in seen_typed:
                # a different document on the same book page in the same export (Ector's federal lien book carries
                # the lien and its release on one page): keep it under its own key. The same key in two overlapping
                # exports is the same document, even when the two exports code its type differently.
                key = (fips, r["series"], "%s#%s" % (r["inst_key"], typ or "X"))
            seen_typed.add(key + (typ,))
            img = r.get("image_rel")
            if img:
                T["image"].add(*key, img, r.get("pages"), r.get("related_doc"))
            if key in seen:
                dup += 1
                continue
            seen[key] = r.get("source_path")
            n += 1
            no_img += not img
            T["instrument"].add(*key, r.get("inst_number"), r.get("volume"), r.get("page"), r.get("inst_type_raw"),
                                r.get("recorded_date"), r.get("instrument_date"), r.get("description"), adapter,
                                r.get("source_path"), r.get("source_page"), r.get("confidence", 1.0), r.get("flags"))
            types.add(r.get("inst_type_raw") or "")
            for seq, (role, nm) in enumerate(r.get("parties", []), 1):
                T["party"].add(*key, role, seq, nm, norm_name(nm), is_entity(nm))
            for seq, l in enumerate(r.get("legals", []), 1):
                T["legal"].add(*key, seq, l.get("aliquot"), l.get("section"), l.get("block"), l.get("township"),
                               l.get("survey"), l.get("abstract"), l.get("acres"))
            for seq, l in enumerate(r.get("lots", []), 1):
                T["lot"].add(*key, seq, l["lot"], l["part"], l["block"], l["subdivision"], l["sub_key"], l["town"])
            for ser, v, p in r.get("refs", []):
                T["ref"].add(*key, ser, v, p)
    for raw in sorted(t for t in types if t):
        canon, cat = classify_type(raw, overrides)
        T["type_map"].add(fips, raw, canon, cat)
    for t in T.values():
        t.close()
    log("staged %d instruments from %d files (%d repeated in overlapping exports, kept once); %d without an image file"
        % (n, len(files), dup, no_img))
    return n


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.tools.load_doc_csv")
    ap.add_argument("county")
    ap.add_argument("--root")
    ap.add_argument("--force", action="store_true", help="re-parse every CSV")
    ap.add_argument("--no-db", action="store_true", help="write the TSVs and SQL but do not run psql")
    a = ap.parse_args()
    cfg = load_config(a.county, a.root)
    t0 = time.time()
    print("== %s (%s): %s" % (cfg["name"], cfg["county_fips"], cfg["root"]))
    if cfg.get("image_layout") == "find":
        print("indexing image files under the county folder (once per run) ...")
    do_extract(cfg, force=a.force)
    sub = "_clerk_load_" + cfg["slug"]
    out = os.path.join(SCHEMA, sub)
    if not stage(cfg, out):
        sys.exit("nothing extracted")
    sql = os.path.join(out, "load.sql")
    with open(sql, "w", encoding="utf8") as fh:
        fh.write(SQL.format(name=cfg["name"], fips=cfg["county_fips"], d="/schema/" + sub, adapter=cfg["adapters"][0]["name"],
                            # county option extra_sql: schema files run after the type map is staged (e.g. full-word types)
                            extra="\n".join("\\i /schema/" + x for x in cfg.get("extra_sql") or [])))
    print("wrote %s (%.0fs)" % (sql, time.time() - t0))
    if a.no_db:
        return
    cmd = ["docker", "compose", "exec", "-T", "db", "psql", "-U", "permian", "-d", "permian",
           "-v", "ON_ERROR_STOP=1", "-f", "/schema/%s/load.sql" % sub]
    rc = subprocess.call(cmd, cwd=DB)
    if rc:
        sys.exit("psql failed (%d)" % rc)
    print("done in %.0fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
