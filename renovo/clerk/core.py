"""Config, work folders and the record format every adapter emits.

Pipeline (python -m clerk <county> <stage>):

    inventory  list every file on the delivery: series, volume, pages, text layer
    extract    run each adapter over its files -> one JSONL per source file,
               cached by file fingerprint, so a rerun only does new or changed files
    load       COPY the JSONL into the stage_* tables and run 019_clerk_merge.sql

Records are plain dicts, one per JSONL line, with a "kind":

    instrument  county_fips, series, inst_key, inst_number, volume, page,
                inst_type_raw, recorded_date, instrument_date, description,
                source_path, source_page, confidence, flags,
                parties: [[role, name], ...], legals: [{...}], refs: [[ser, vol, pg]]
    probate     cause_no, name, case_type, filed_date, order_date, minutes_refs
    court       court, file_no, plaintiff, defendant, filed_date, suit_type,
                disposition, minutes_refs
    idx_book    book, views, year_from, year_to, rel_path, pages
    idx_page    rel_path, pdf_page, page_kind, view, printed_page, prefix[],
                first_name, last_name, corp, inferred, method, note
    page_sample series, volume, rel_path, pdf_page, ink, words, good_words,
                mean_conf, page_class
"""
import glob, hashlib, json, os, sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))


def load_config(county, root=None):
    path = county if county.endswith(".yaml") else os.path.join(HERE, "counties", county + ".yaml")
    with open(path, encoding="utf8") as fh:
        cfg = yaml.safe_load(fh)
    # The same config runs on Windows and in a Linux shell that sees the folder
    # under another path: --root, then CLERK_ROOT_<fips>, then the file.
    cfg["root"] = root or os.environ.get("CLERK_ROOT_" + cfg["county_fips"]) or cfg["root"]
    if not os.path.isdir(cfg["root"]):
        sys.exit("delivery folder not found: %s (pass --root)" % cfg["root"])
    cfg["slug"] = os.path.splitext(os.path.basename(path))[0]
    return cfg


def work_dir(cfg, *parts):
    """Scratch output lives outside OneDrive: writing thousands of small files
    into a synced folder is slow. CLERK_WORK overrides."""
    base = os.environ.get("CLERK_WORK") or (
        r"C:\permian_scratch\clerk" if os.name == "nt"
        else os.path.join(os.path.expanduser("~"), "scratch", "clerk"))
    d = os.path.join(base, cfg["slug"], *parts)
    os.makedirs(d, exist_ok=True)
    return d


def fingerprint(path, chunk=1 << 20):
    """Size plus a hash of the first and last megabyte. Hashing 80 GB of scans
    end to end is an hour over a synced folder; this catches a replaced or
    re-exported file in milliseconds, which is what reruns need."""
    size = os.path.getsize(path)
    h = hashlib.sha1(str(size).encode())
    with open(path, "rb") as fh:
        h.update(fh.read(chunk))
        if size > 2 * chunk:
            fh.seek(-chunk, os.SEEK_END)
            h.update(fh.read(chunk))
    return "%d:%s" % (size, h.hexdigest()[:16])


def county_dir(cfg):
    """clerk/counties/<slug>/: data made from the delivery by hand or by tools
    (index book tags, page samples), kept with the code rather than the scans."""
    return os.path.join(HERE, "counties", cfg["slug"])


def adapter_files(cfg, spec):
    out = []
    base = county_dir(cfg) if spec.get("base") == "county" else cfg["root"]
    for pat in spec["files"]:
        out += glob.glob(os.path.join(base, pat))
    out = sorted(set(out))
    if spec.get("newest_only") and out:
        out = [max(out, key=os.path.getmtime)]
    return out


def rel(cfg, path):
    ap = os.path.abspath(path)
    if ap.startswith(os.path.abspath(county_dir(cfg)) + os.sep):
        return "county:" + os.path.relpath(ap, county_dir(cfg)).replace("\\", "/")
    return os.path.relpath(path, cfg["root"]).replace("\\", "/")


class JsonlWriter:
    def __init__(self, path):
        self.tmp = path + ".part"
        self.path = path
        self.fh = open(self.tmp, "w", encoding="utf8")
        self.n = 0

    def write(self, rec):
        self.fh.write(json.dumps(rec, default=str) + "\n")
        self.n += 1

    def close(self):
        self.fh.close()
        os.replace(self.tmp, self.path)      # only a finished file counts as cached
