"""Build the player page: python3 build_page.py <share dir> <out dir of the film> [--poster <take dir> <seconds>] [--test]
Reads the parts in <share dir>/v (their real durations, by ffprobe), the chapters and the spoken lines of the film, and
writes <share dir>/index.html from the page.template.html beside this script. --poster composes <share dir>/poster.jpg
from the recorded frame at that time over the film's own empty caption band (a frame of the film without a caption)."""
import bisect, json, os, re, subprocess, sys

share, out = sys.argv[1], sys.argv[2]
if "--poster" in sys.argv:
    from PIL import Image, ImageDraw
    take, at = sys.argv[sys.argv.index("--poster") + 1], float(sys.argv[sys.argv.index("--poster") + 2])
    fr = json.load(open(os.path.join(take, "frames.json")))["frames"]
    f = fr[max(0, bisect.bisect_right([x["t"] for x in fr], at) - 1)]["f"]
    im = Image.open(os.path.join(take, "frames", f)).convert("RGB")
    assert im.size == (1920, 972), im.size                    # the recorded frame itself, never one scaled up
    poster = Image.new("RGB", (1920, 1080), (0x0a, 0x11, 0x16))
    poster.paste(im, (0, 0))
    ImageDraw.Draw(poster).rectangle([0, 972, 1919, 973], fill=(0x22, 0x33, 0x3c))
    poster.save(os.path.join(share, "poster.jpg"), quality=86, optimize=True, progressive=True)
base = os.path.join(out, "acre-ai-developer-demonstration")
SUBS = {0: ("Opening", "The question the film answers"),
        1: ("The property", "Which tract, and what the record says"),
        2: ("The land", "What the ground allows, and what takes it away"),
        3: ("Access", "Mapped roads, frontage, and what a map does not prove"),
        4: ("Recorded documents", "A separate example, where the clerk's records are in hand"),
        5: ("Water", "Wells on record, the aquifers, the district's rules and the plat requirement"),
        6: ("Wastewater", "Sewer service, septic rules and soils"),
        7: ("Power and services", "A mapped territory is not a commitment to serve"),
        8: ("What could be built", "Preliminary scenario yield: arithmetic, not an approved plan"),
        9: ("Comparison", "Four more tracts, the same facts side by side, no ranking"),
        10: ("Records coverage", "Coverage now, then the plan"),
        11: ("The handoff", "The memo, its sources and the follow-up list")}


def vdur(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames,r_frame_rate",
                        "-of", "json", f], capture_output=True, text=True, check=True)
    s = json.loads(r.stdout)["streams"][0]
    num, den = map(int, s["r_frame_rate"].split("/"))
    return int(s["nb_frames"]) * den / num                   # frames are what the picture shows: count them


parts, t = [], 0.0
for f in sorted(os.listdir(os.path.join(share, "v"))):
    if not re.fullmatch(r"p\d\d\.mp4", f):
        continue
    d = vdur(os.path.join(share, "v", f))
    parts.append({"src": f"v/{f}", "t": round(t, 4), "d": round(d, 4)})
    t += d
total = round(t, 4)

chapters = []
for l in open(base + "_chapters.txt", encoding="utf-8"):
    m = re.match(r"(\d+):([\d.]+)\s+(?:(\d+)\.\s+)?(.+)", l.strip())
    if not m:
        continue
    n = int(m.group(3)) if m.group(3) else 0
    title, sub = SUBS[n]
    assert n == 0 or m.group(4).strip() == title, (n, m.group(4), title)
    chapters.append({"n": n, "t": round(int(m.group(1)) * 60 + float(m.group(2)), 3),
                     "label": f"{n}. {title}" if n else title, "short": title, "sub": sub})
lines = [{"t": round(x["rel"], 3), "text": x["cap"]} for x in sorted(json.load(open(base + "_edit.json"))["lines"], key=lambda x: x["rel"])]

if "--test" in sys.argv:                                      # a short sample: keep what falls inside it
    chapters = [c for c in chapters if c["t"] < total] or chapters[:1]
    lines = [x for x in lines if x["t"] < total]
data = {"parts": parts, "total": total, "chapters": chapters, "lines": lines}
tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.template.html"), encoding="utf-8").read()   # the one template, beside this script
blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
html = tpl.replace("__DATA__", blob)
if "--test" not in sys.argv:
    mins = int(total // 60)
    html = html.replace("Play · 33 min", f"Play · {mins} min").replace("33 min ·", f"{mins} min ·").replace("/ 33:36", f"/ {mins}:{int(total % 60):02d}")
open(os.path.join(share, "index.html"), "w", encoding="utf-8").write(html)
print(f"{len(parts)} parts, {total:.2f} s; {len(chapters)} chapters; {len(lines)} lines; page {len(html.encode()) / 1024:.0f} KB")
