"""Clerk records pipeline.

    python -m clerk martin inventory  [--budget 900]
    python -m clerk martin extract    [--adapter opr_text_index] [--force]
    python -m clerk martin load       [--adapter ...] [--emit-dir DIR]
    python -m clerk martin all

Run from the db folder. --root points at the delivery when it is mounted
somewhere other than the path in the county file. --emit-dir writes COPY files
and a _load.sql for psql instead of connecting (no psycopg needed).
"""
import argparse, glob, json, os, re, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "load"))

from . import inventory
from .adapters import REGISTRY
from .core import load_config, work_dir, fingerprint, adapter_files, rel, JsonlWriter
from .normalize import norm_name, is_entity, classify_type

SCHEMA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema")


def do_extract(cfg, only=None, force=False, budget=None, log=print):
    t0 = time.time()
    for spec in cfg["adapters"]:
        if only and spec["name"] != only:
            continue
        mod = REGISTRY[spec["name"]]
        out = work_dir(cfg, "extract", spec["name"])
        files = adapter_files(cfg, spec)
        keep = set()
        tot = dict(files=0, cached=0, records=0, unparsed=0)
        for path in files:
            fp = fingerprint(path).replace(":", "_")
            dest = os.path.join(out, fp + ".jsonl")
            keep.add(os.path.basename(dest))
            if os.path.exists(dest) and not force:
                tot["cached"] += 1
                continue
            if budget and time.time() - t0 > budget:
                log("  budget reached; rerun to continue")
                return False
            ctx = dict(county_fips=cfg["county_fips"], series=spec.get("series"),
                       rel_path=rel(cfg, path), cfg=cfg)
            w = JsonlWriter(dest)
            stats = mod.extract(path, ctx, lambda r: w.write(dict(r, source_path=ctx["rel_path"])))
            w.close()
            tot["files"] += 1
            tot["records"] += w.n
            tot["unparsed"] += stats.get("unparsed", 0)
            log("  %-60s %6d records %s" % (ctx["rel_path"][-60:], w.n,
                ("unparsed %d e.g. %r" % (stats["unparsed"], stats["examples"][:1]))
                if stats.get("unparsed") else ""))
        # a source file that disappeared or changed leaves a stale cache file
        for old in glob.glob(os.path.join(out, "*.jsonl")):
            if os.path.basename(old) not in keep:
                os.remove(old)
        log("%s: %d files parsed, %d cached, %d records, %d unparsed lines"
            % (spec["name"], tot["files"], tot["cached"], tot["records"], tot["unparsed"]))
    return True


def _date(v):
    return v or None


def do_load(cfg, only=None, emit_dir=None, log=print):
    from common import Sink, connect
    fips = cfg["county_fips"]
    S = dict(
        src=Sink("stage_source_file", ["county_fips", "series", "rel_path", "fingerprint", "bytes",
                 "pages", "has_text", "volume", "kind", "page_offset", "offset_verified"], emit_dir),
        ins=Sink("stage_instrument", ["county_fips", "series", "inst_key", "inst_number", "volume",
                 "page", "inst_type_raw", "recorded_date", "instrument_date", "description",
                 "adapter", "source_path", "source_page", "confidence", "flags"], emit_dir),
        par=Sink("stage_party", ["county_fips", "series", "inst_key", "role", "seq", "name_raw",
                 "name_norm", "is_entity"], emit_dir),
        leg=Sink("stage_legal", ["county_fips", "series", "inst_key", "seq", "aliquot", "section",
                 "block", "township", "survey", "abstract", "acres"], emit_dir),
        ref=Sink("stage_ref", ["county_fips", "series", "inst_key", "ref_series", "ref_volume",
                 "ref_page"], emit_dir),
        prb=Sink("stage_probate", ["county_fips", "cause_no", "name", "name_norm", "case_type",
                 "filed_date", "order_date", "minutes_refs", "adapter"], emit_dir),
        crt=Sink("stage_court", ["county_fips", "court", "file_no", "plaintiff", "defendant",
                 "filed_date", "suit_type", "disposition", "minutes_refs", "adapter"], emit_dir),
        lot=Sink("stage_lot", ["county_fips", "series", "inst_key", "seq", "lot", "part", "block",
                 "subdivision", "sub_key", "town"], emit_dir),
        typ=Sink("stage_type_map", ["county_fips", "raw", "canonical", "category"], emit_dir),
        ibk=Sink("stage_idx_book", ["county_fips", "book", "views", "year_from", "year_to", "rel_path",
                 "pages", "separate_firms"], emit_dir),
        ipg=Sink("stage_idx_page", ["county_fips", "rel_path", "pdf_page", "kind", "view", "printed_page",
                 "prefix", "first_name", "last_name", "corp", "inferred", "method", "note"], emit_dir),
        psm=Sink("stage_page_sample", ["county_fips", "series", "volume", "rel_path", "pdf_page", "ink",
                 "words", "good_words", "mean_conf", "page_class"], emit_dir),
    )
    inv_path = os.path.join(work_dir(cfg), "inventory.json")
    if os.path.exists(inv_path):
        for r in json.load(open(inv_path)).values():
            S["src"].add(fips, r["series"], r["rel_path"], r["fingerprint"], r["bytes"], r["pages"],
                         r["has_text"], r["volume"], r["kind"], r["page_offset"], r["offset_verified"])
    else:
        log("  (no inventory yet: instruments load without file links)")
    overrides = {k.upper(): v for k, v in (cfg.get("type_overrides") or {}).items()}
    types = set()
    truncate = ("TRUNCATE stage_instrument, stage_party, stage_legal, stage_ref, "
                "stage_source_file, stage_probate, stage_court, stage_type_map, stage_lot, "
                "stage_idx_book, stage_idx_page, stage_page_sample;")
    with connect(emit_dir) as conn:
        # a failed earlier run can leave rows in the stage; start clean
        if emit_dir:
            with open(os.path.join(emit_dir, "_load.sql"), "w", encoding="utf8") as fh:
                fh.write("\\set ON_ERROR_STOP on\n" + truncate + "\n")
        else:
            conn.execute(truncate)
        for spec in cfg["adapters"]:
            if only and spec["name"] != only:
                continue
            name = spec["name"]
            n = 0
            for f in sorted(glob.glob(os.path.join(work_dir(cfg, "extract", name), "*.jsonl"))):
                for line in open(f, encoding="utf8"):
                    r = json.loads(line)
                    n += 1
                    k = r["kind"]
                    if k == "instrument":
                        key = (fips, r["series"], r["inst_key"])
                        S["ins"].add(*key, r.get("inst_number"), r.get("volume"), r.get("page"),
                                     r.get("inst_type_raw"), _date(r.get("recorded_date")),
                                     _date(r.get("instrument_date")), r.get("description"), name,
                                     r.get("source_path"), r.get("source_page"),
                                     r.get("confidence", 1.0), r.get("flags"))
                        types.add(r.get("inst_type_raw") or "")
                        for seq, (role, nm) in enumerate(r.get("parties", []), 1):
                            S["par"].add(*key, role, seq, nm, norm_name(nm), is_entity(nm))
                        for seq, l in enumerate(r.get("legals", []), 1):
                            S["leg"].add(*key, seq, l.get("aliquot"), l.get("section"), l.get("block"),
                                         l.get("township"), l.get("survey"), l.get("abstract"), l.get("acres"))
                        for ser, v, p in r.get("refs", []):
                            S["ref"].add(*key, ser, v, p)
                        for seq, l in enumerate(r.get("lots", []), 1):
                            S["lot"].add(*key, seq, l["lot"], l["part"], l["block"], l["subdivision"],
                                         l["sub_key"], l["town"])
                    elif k == "probate":
                        S["prb"].add(fips, r["cause_no"], r["name"], norm_name(r["name"]), r.get("case_type"),
                                     _date(r.get("filed_date")), _date(r.get("order_date")),
                                     r.get("minutes_refs"), name)
                    elif k == "idx_book":
                        S["ibk"].add(fips, r["book"], r["views"], r.get("year_from"), r.get("year_to"),
                                     r["rel_path"], r.get("pages"), bool(r.get("separate_firms")))
                    elif k == "idx_page":
                        pre = r.get("prefix")
                        S["ipg"].add(fips, r["rel_path"], r["pdf_page"], r["page_kind"], r.get("view"),
                                     r.get("printed_page"),
                                     "{%s}" % ",".join('"%s"' % p for p in pre) if pre else None,
                                     r.get("first_name"), r.get("last_name"), bool(r.get("corp")),
                                     bool(r.get("inferred")), r.get("method"), r.get("note"))
                    elif k == "page_sample":
                        S["psm"].add(fips, r["series"], r["volume"], r["rel_path"], r["pdf_page"], r.get("ink"),
                                     r.get("words"), r.get("good_words"), r.get("mean_conf"), r["page_class"])
                    elif k == "court":
                        S["crt"].add(fips, r["court"], r["file_no"], r.get("plaintiff") or "",
                                     r.get("defendant") or "", _date(r.get("filed_date")),
                                     r.get("suit_type"), r.get("disposition"), r.get("minutes_refs"), name)
                    if sum(s.n for s in S.values()) > 200000:      # keep memory flat
                        for s in S.values():
                            s.flush(conn); s.n = 0
            log("  %s: %d records staged" % (name, n))
        for raw in sorted(t for t in types if t):
            canon, cat = classify_type(raw, overrides)
            S["typ"].add(fips, raw, canon, cat)
        for s in S.values():
            s.flush(conn)
        merge = os.path.join(SCHEMA, "019_clerk_merge.sql")
        if emit_dir:
            # psql may see these files under another path. When the emit folder
            # sits inside db/schema, the Docker container sees it under /schema
            # (docker-compose mounts ./schema there), so write container paths.
            sql_path = os.path.join(emit_dir, "_load.sql")
            body = open(sql_path, encoding="utf8").read()
            rel = os.path.relpath(os.path.abspath(emit_dir), SCHEMA).replace("\\", "/")
            if not rel.startswith(".."):
                base = "/schema/" + rel
                body = re.sub(r"FROM '([a-z_]+\.tsv)'", lambda m: "FROM '%s/%s'" % (base, m.group(1)), body)
                # 018 is idempotent; including it means a fresh database works too
                body = ("\\i '/schema/018_clerk.sql'\n\\i '/schema/021_clerk_lots.sql'\n"
                        "\\i '/schema/022_index_books.sql'\n" + body +
                        "\\i '/schema/019_clerk_merge.sql'\n\\i '/schema/023_index_merge.sql'\n")
                hint = ("docker compose exec -T db psql -U permian -d permian -f %s/_load.sql"
                        % base)
            else:
                body += "\\i '%s'\n\\i '%s'\n" % (merge.replace("\\", "/"),
                                                os.path.join(SCHEMA, "023_index_merge.sql").replace("\\", "/"))
                hint = "psql -f _load.sql  (run from %s)" % emit_dir
            open(sql_path, "w", encoding="utf8").write(body)
            log("wrote COPY files to %s\nload them with:\n    %s" % (emit_dir, hint))
        else:
            with conn.cursor() as cur:
                for f in (merge, os.path.join(SCHEMA, "023_index_merge.sql")):
                    cur.execute("\n".join(l for l in open(f, encoding="utf8") if not l.lstrip().startswith("\\")))
            conn.commit()
            log("merged into canonical tables")


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk")
    ap.add_argument("county")
    ap.add_argument("stage", choices=["inventory", "extract", "load", "all"])
    ap.add_argument("--root")
    ap.add_argument("--adapter")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--budget", type=float, help="seconds; stop cleanly and resume next run")
    ap.add_argument("--emit-dir")
    a = ap.parse_args()
    cfg = load_config(a.county, a.root)
    if a.stage in ("inventory", "all"):
        _, left = inventory.run(cfg, a.budget)
        if left and a.stage == "all":
            sys.exit("inventory not finished; rerun")
    if a.stage in ("extract", "all"):
        if not do_extract(cfg, a.adapter, a.force, a.budget):
            sys.exit(0)
    if a.stage in ("load", "all"):
        do_load(cfg, a.adapter, a.emit_dir)


if __name__ == "__main__":
    main()
