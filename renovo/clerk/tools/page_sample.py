"""Sample pages from every record volume and score them typed / handwritten.

    python -m clerk.tools.page_sample martin sample [--per 6] [--budget 160]
    python -m clerk.tools.page_sample martin score  [--every 2] [--dpi 120]

`sample` copies a few evenly spaced pages of each scanned volume (qpdf, no
rendering, ~1 s a volume) into <work>/page_sample/, so scoring can run on a
faster machine than the one holding the delivery. OPR volumes are modern and
typed; one in ten is sampled to confirm it.
`score` renders each sampled page and runs tesseract over it, appending one
JSON line per page to clerk/counties/<county>/page_samples.jsonl, which the
page_class adapter loads. Both steps resume where they stopped.
"""
import argparse, io, json, os, re, subprocess, sys, time

from ..core import load_config, work_dir, county_dir

SKIP = {"IDX", "OPR_IDX", "OPR_MON", "PRB_IDX", "DCM_IDX", "UNMAPPED"}


def sample(cfg, per, budget):
    inv = json.load(open(os.path.join(work_dir(cfg), "inventory.json")))
    dest = work_dir(cfg, "page_sample")
    mpath = os.path.join(dest, "manifest.json")
    man = json.load(open(mpath)) if os.path.exists(mpath) else {}
    t0, new = time.time(), 0
    for v in sorted(inv.values(), key=lambda v: v["rel_path"]):
        if v["kind"] != "pdf" or not v["pages"] or v["series"] in SKIP:
            continue
        k = per
        if v["series"] == "OPR":
            if int(re.sub(r"\D", "", v["volume"] or "0") or 0) % 10:
                continue
            k = 2
        name = v["rel_path"].replace("/", "__")
        if name in man:
            continue
        if budget and time.time() - t0 > budget:
            break
        n = v["pages"]
        pages = sorted({max(1, min(n, round(n * (j + 0.5) / k))) for j in range(k)})
        r = subprocess.run(["qpdf", "--empty", "--pages", os.path.join(cfg["root"], v["rel_path"]),
                            ",".join(map(str, pages)), "--", os.path.join(dest, name)], capture_output=True)
        if r.returncode in (0, 3):          # 3 = warnings
            man[name] = dict(rel_path=v["rel_path"], series=v["series"], volume=v["volume"], pages=pages)
            new += 1
    json.dump(man, open(mpath, "w"))
    print("sampled %d new volumes, %d in all, in %s" % (new, len(man), dest))


def score(cfg, every, dpi, budget):
    from PIL import Image
    src = work_dir(cfg, "page_sample")
    man = json.load(open(os.path.join(src, "manifest.json")))
    out = os.path.join(county_dir(cfg), "page_samples.jsonl")
    done = set()
    if os.path.exists(out):
        for l in open(out, encoding="utf8"):
            r = json.loads(l); done.add((r["rel_path"], r["page"]))
    fo = open(out, "a", encoding="utf8")
    t0, n = time.time(), 0
    for name, m in sorted(man.items()):
        for i, page in enumerate(m["pages"], 1):
            if (m["rel_path"], page) in done or (len(m["pages"]) > 3 and (i - 1) % every):
                continue
            if budget and time.time() - t0 > budget:
                print("scored %d pages; budget reached" % n); return
            png = subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-f", str(i), "-l", str(i),
                                  os.path.join(src, name)], capture_output=True).stdout
            rec = dict(rel_path=m["rel_path"], series=m["series"], volume=m["volume"], page=page)
            if png:
                im = Image.open(io.BytesIO(png)).convert("L"); w, h = im.size
                c = im.crop((w // 10, h // 10, w - w // 10, h - h // 10))
                rec["ink"] = round(sum(c.histogram()[:110]) / (c.size[0] * c.size[1]), 4)
                tsv = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "3", "tsv"], input=png,
                                     capture_output=True).stdout.decode("utf8", "replace")
                words = good = 0; confs = []
                for ln in tsv.splitlines()[1:]:
                    f = ln.split("\t")
                    if len(f) < 12 or not f[11].strip():
                        continue
                    words += 1
                    try:
                        conf = float(f[10])
                    except ValueError:
                        continue
                    confs.append(conf)
                    if conf >= 85 and re.fullmatch(r"[A-Za-z]{3,}[.,;:]?", f[11]):
                        good += 1
                rec.update(words=words, good=good, mconf=round(sum(confs) / len(confs), 1) if confs else 0)
            else:
                rec["error"] = "render"
            fo.write(json.dumps(rec) + "\n"); fo.flush(); n += 1
    print("scored %d pages; all done" % n)


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.tools.page_sample")
    ap.add_argument("county"); ap.add_argument("step", choices=["sample", "score"])
    ap.add_argument("--root"); ap.add_argument("--per", type=int, default=6)
    ap.add_argument("--every", type=int, default=2, help="score every nth sampled page")
    ap.add_argument("--dpi", type=int, default=120); ap.add_argument("--budget", type=float)
    a = ap.parse_args()
    cfg = load_config(a.county, a.root)
    sample(cfg, a.per, a.budget) if a.step == "sample" else score(cfg, a.every, a.dpi, a.budget)


if __name__ == "__main__":
    main()
