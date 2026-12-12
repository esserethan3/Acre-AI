"""Reading sheets for tagging handwritten index books by letter group.

    python -m clerk.tools.index_sheets martin tiles   [--budget 150]
    python -m clerk.tools.index_sheets martin sheets  [--step 2]

`tiles` renders each page of every book in `index_books` at 40 dpi and keeps a
strip of it: the header centre (Direct / Reverse) over the left 30% of the
page (surname column, thumb tabs, typed page number). `sheets` lays the strips
out 16 to an image with large page labels. A person, or a vision model, looks
at each sheet and writes one CSV row per page in the format that
clerk/adapters/index_book_reads.py reads (see its docstring); nothing is
transcribed. Books holding one view need only every other page (--step 2);
books with Direct and Reverse bound together alternate page by page and are
tagged on every page.
"""
import argparse, os, subprocess, time

from ..core import load_config, work_dir

TW, TH, HH = 220, 760, 44


def _key(label):
    return label.replace(" ", "_").replace("&", "+")


def _tile(src, dst):
    from PIL import Image
    im = Image.open(src).convert("L"); w, h = im.size
    hd = im.crop((int(w * .28), 0, int(w * .80), int(h * .07))).resize((TW, HH))
    col = im.crop((0, 0, int(w * .30), h)).resize((TW, TH))
    t = Image.new("L", (TW, HH + TH + 2), 255); t.paste(hd, (0, 0)); t.paste(col, (0, HH + 2))
    t.save(dst, optimize=True)


def tiles(cfg, budget):
    t0 = time.time()
    for label, spec in cfg["index_books"].items():
        src = os.path.join(cfg["root"], spec["file"])
        tmp, td = work_dir(cfg, "idx_r40", _key(label)), work_dir(cfg, "idx_tiles", _key(label))
        out = subprocess.run(["pdfinfo", src], capture_output=True, text=True).stdout
        n = int(next(l.split()[-1] for l in out.splitlines() if l.startswith("Pages:")))
        while True:
            have = {int(f[2:6]) for f in os.listdir(td) if f.startswith("t-")}
            miss = [i for i in range(1, n + 1) if i not in have]
            if not miss:
                break
            if budget and time.time() - t0 > budget:
                print("budget reached; rerun to continue"); return
            a = miss[0]
            subprocess.run(["pdftoppm", "-r", "40", "-gray", "-png", "-f", str(a), "-l", str(min(n, a + 24)),
                            src, os.path.join(tmp, "p")], stderr=subprocess.DEVNULL)
            for f in os.listdir(tmp):
                if f.startswith("p-"):
                    try:
                        _tile(os.path.join(tmp, f), os.path.join(td, "t-%04d.png" % int(f[2:-4])))
                    except Exception:
                        pass
                    os.remove(os.path.join(tmp, f))       # page images are large; keep only the strip
    print("all tiles rendered in", work_dir(cfg, "idx_tiles"))


def sheets(cfg, step):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(size=15)
    out = work_dir(cfg, "idx_sheets")
    for label, spec in cfg["index_books"].items():
        td = work_dir(cfg, "idx_tiles", _key(label))
        st = 1 if spec.get("views") == "DR" else step
        sel = sorted(p for p in (int(f[2:6]) for f in os.listdir(td) if f.startswith("t-")) if (p - 1) % st == 0)
        for s in range(0, len(sel), 16):
            chunk = sel[s:s + 16]
            ims = [Image.open(os.path.join(td, "t-%04d.png" % p)) for p in chunk]
            rows = (len(chunk) + 7) // 8
            sh = Image.new("L", (8 * (TW + 8), rows * (HH + TH + 24)), 255); d = ImageDraw.Draw(sh)
            for k, (p, t) in enumerate(zip(chunk, ims)):
                x, y = (k % 8) * (TW + 8), (k // 8) * (HH + TH + 24)
                d.rectangle((x, y, x + TW, y + 19), fill=0); d.text((x + 6, y + 1), "PDF p.%d" % p, fill=255, font=font)
                sh.paste(t, (x, y + 21))
            sh.save(os.path.join(out, "%s__%04d-%04d.png" % (_key(label), chunk[0], chunk[-1])), optimize=True)
    print("sheets written to", out)


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.tools.index_sheets")
    ap.add_argument("county"); ap.add_argument("step", choices=["tiles", "sheets"])
    ap.add_argument("--root"); ap.add_argument("--budget", type=float); ap.add_argument("--step", type=int, default=2)
    a = ap.parse_args()
    cfg = load_config(a.county, a.root)
    tiles(cfg, a.budget) if a.step == "tiles" else sheets(cfg, a.step)


if __name__ == "__main__":
    main()
