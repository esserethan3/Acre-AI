"""OCR the first pages of every document image under a county folder, for counties that came without an index.

    python -m clerk.tools.ocr_pages loving [--pages 2] [--workers 96] [--limit 200]

Writes one JSONL per recording year to <out>/<year>.jsonl (out = the county file's ocr_dir), one line per image:
    {"rel": "1800-2026ima/1961-09-13/1961-7624.tif", "frames": 7, "text": ["page 1 text", "page 2 text"]}
Resumable: images already in an output file are skipped, so stop it any time and run it again.
Uses the tesseract command (Ubuntu: apt install tesseract-ocr). Images are read with Pillow.
"""
import argparse, collections, io, json, os, re, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed

from ..core import load_config

EXT = (".tif", ".tiff", ".pdf", ".jpg", ".jpeg", ".png")


def _ocr_one(args):
    root, rel, pages = args
    from PIL import Image
    out = dict(rel=rel, frames=None, text=[])
    try:
        im = Image.open(os.path.join(root, rel))
        out["frames"] = getattr(im, "n_frames", 1)
        for i in range(min(pages, out["frames"])):
            im.seek(i)
            g = im.convert("L")
            if g.width > 2600:                      # 300 dpi letter/legal is plenty; bigger scans only slow tesseract
                g = g.resize((2550, int(g.height * 2550 / g.width)))
            buf = io.BytesIO()
            g.save(buf, format="PNG")
            r = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "3", "-l", "eng"], input=buf.getvalue(),
                               capture_output=True, timeout=180, env=dict(os.environ, OMP_THREAD_LIMIT="1"))
            out["text"].append(r.stdout.decode("utf-8", "replace"))
    except Exception as e:                           # a damaged image should not stop the run
        out["error"] = "%s: %s" % (type(e).__name__, e)
    return out


def _year(rel):
    m = re.search(r"(?:^|/)(1[89]\d\d|20\d\d)-\d\d-\d\d/", rel) or re.search(r"(?:^|/)(1[89]\d\d|20\d\d)-", rel)
    return m.group(1) if m else "unknown"


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.tools.ocr_pages")
    ap.add_argument("county")
    ap.add_argument("--root")
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) * 3 // 4))
    ap.add_argument("--limit", type=int, help="stop after this many new images (a trial run)")
    a = ap.parse_args()
    cfg = load_config(a.county, a.root)
    root, out = cfg["root"], cfg["ocr_dir"]
    os.makedirs(out, exist_ok=True)
    if subprocess.run(["which", "tesseract"], capture_output=True).returncode:
        sys.exit("tesseract is not installed (Ubuntu: sudo apt install tesseract-ocr)")
    done = set()
    for f in os.listdir(out):
        if f.endswith(".jsonl"):
            for line in open(os.path.join(out, f), encoding="utf8"):
                try:
                    done.add(json.loads(line)["rel"])
                except (ValueError, KeyError):
                    pass
    todo = []
    for dp, _, files in os.walk(root):
        for fn in sorted(files):
            if fn.lower().endswith(EXT) and not fn.startswith("._"):
                rel = os.path.relpath(os.path.join(dp, fn), root).replace("\\", "/")
                if rel not in done:
                    todo.append(rel)
    todo.sort()
    if a.limit:
        step = max(1, len(todo) // a.limit)          # a trial spreads over the whole span, old to new
        todo = todo[::step][:a.limit]
    print("%s: %d images already read, %d to read with %d workers" % (cfg["name"], len(done), len(todo), a.workers),
          flush=True)
    fhs = {}
    t0, n, errs = time.time(), 0, 0
    with ProcessPoolExecutor(a.workers) as ex:
        futs = [ex.submit(_ocr_one, (root, rel, a.pages)) for rel in todo]
        for fut in as_completed(futs):
            r = fut.result()
            y = _year(r["rel"])
            if y not in fhs:
                fhs[y] = open(os.path.join(out, y + ".jsonl"), "a", encoding="utf8")
            fhs[y].write(json.dumps(r) + "\n")
            n += 1
            errs += "error" in r
            if n % 500 == 0:
                for fh in fhs.values():
                    fh.flush()
                rate = n / (time.time() - t0)
                print("  %7d / %d  %.1f docs/s  about %.0f min left  (%d unreadable)"
                      % (n, len(todo), rate, (len(todo) - n) / rate / 60, errs), flush=True)
    for fh in fhs.values():
        fh.close()
    print("done: %d images in %.0f min, %d unreadable" % (n, (time.time() - t0) / 60, errs))


if __name__ == "__main__":
    main()
