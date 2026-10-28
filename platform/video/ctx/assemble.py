"""Assemble the Central Texas film at 1920x1080: python3 ctx/assemble.py <take dir> <out dir> <basename> [main|short]

The demonstration film's assembler (demo/assemble.py) at 1080p: the portal frame is 1920x972 (1600x810 CSS px at 1.2x)
over a 108 px band for the captions, the chapter and what the screen shows. Everything else is the same.

ACRE_VIDEO_NARRATION names another film's narration.json (default: this folder's); its "order" gives the scenes of
each part in film order, and a scene's "band" labels the caption band when it is not a chapter.

Cuts the take into its scenes and puts them in film order (the preview, recorded last, goes first; the deep
dive is its own file), lays each narration line at its time, and writes:
  <basename>.mp4   1920x1080, 30 fps, H.264 + AAC: the portal frame (1920x972) over a 108 px band that carries
                   the burned-in captions, the chapter and whether the screen shows live data or the sample;
                   a soft caption track and MP4 chapters
  <basename>-share.mp4   the copy to send: the same picture with a stereo voice track and nothing else
  <basename>.srt / .vtt / .ass   the captions;  <basename>_chapters.txt  the chapter times
"""
import json, os, re, shutil, subprocess, sys
import numpy as np, soundfile as sf

TAKE, OUT, BASE = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
PART = sys.argv[4] if len(sys.argv) > 4 else "main"
HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.environ.get("ACRE_VIDEO_AUDIO", os.path.join(HERE, "audio"))
try:
    import imageio_ffmpeg
    FF = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:                    # the host's own ffmpeg (it needs libx264 and libass) where the wheel is not installed
    FF = shutil.which("ffmpeg") or sys.exit("no ffmpeg: pip install imageio-ffmpeg")
CRF = os.environ.get("ACRE_CRF", "18")
NARR = json.load(open(os.environ.get("ACRE_VIDEO_NARRATION", os.path.join(HERE, "narration.json"))))
ORDER = NARR["order"][PART]
SCN = {s["id"]: s for s in NARR["scenes"]}
NCH = NARR.get("chapters", 8)
os.makedirs(OUT, exist_ok=True)
fr = json.load(open(os.path.join(TAKE, "frames.json")))
tl = json.load(open(os.path.join(TAKE, "timeline.json")))
SL, t0 = fr["slow"], fr["t0"]
W, H = 1920, 972                       # the portal frame (the screencast can be a pixel wider); a 108 px band below it
scenes = {s["scene"]: s for s in tl["scenes"]}
missing = [s for s in ORDER if s not in scenes]
if missing:
    sys.exit(f"the take has no {', '.join(missing)}")

# ---------------------------------------------------------------- segments: each scene's span, in film order
frames = sorted(((f["t"] - t0) / SL, os.path.join(TAKE, "frames", f["f"])) for f in fr["frames"])
ft = [t for t, _ in frames]
segs, at = [], 0.0
for sid in ORDER:
    s = scenes[sid]
    segs.append({"scene": sid, "a": s["start"], "b": s["end"], "out": at, "chapter": s.get("chapter"), "tag": s.get("tag")})
    at += s["end"] - s["start"]
total = at

def frame_at(t):
    """The frame on screen at take time t: the last one delivered at or before it."""
    import bisect
    i = bisect.bisect_right(ft, t) - 1
    return frames[max(0, i)][1]

# ---------------------------------------------------------------- video: frames on the film clock
lst = os.path.join(OUT, "frames.ffconcat")
with open(lst, "w") as fh:
    fh.write("ffconcat version 1.0\n")
    last = None
    for sg in segs:
        pts = [(sg["a"], frame_at(sg["a"]))] + [(t, p) for t, p in frames if sg["a"] < t < sg["b"]]
        for i, (t, p) in enumerate(pts):
            nxt = pts[i + 1][0] if i + 1 < len(pts) else sg["b"]
            d = max(nxt - t, 0.001)
            fh.write(f"file '{p}'\nduration {d:.4f}\n"); last = p
    fh.write(f"file '{last}'\n")

# ---------------------------------------------------------------- audio: each line where its scene now sits
SR = 24000
mix = np.zeros(int((total + 0.5) * SR), dtype=np.float32)
lines = []
seg_of = {sg["scene"]: sg for sg in segs}
for x in tl["lines"]:
    sg = seg_of.get(x["scene"])
    if not sg:
        continue
    rel = sg["out"] + (x["rel"] - sg["a"])
    a, sr = sf.read(os.path.join(AUDIO, f"{x['scene']}_{x['i']}.wav"), dtype="float32")
    assert sr == SR
    i0 = int(rel * SR)
    mix[i0:i0 + len(a)] += a[: max(0, len(mix) - i0)]
    lines.append({**x, "rel": rel})
peak = float(np.max(np.abs(mix))) or 1.0
mix = mix * (0.89 / peak)
wav = os.path.join(OUT, "narration.wav")
sf.write(wav, mix, SR)

# ---------------------------------------------------------------- captions: cues of one or two lines, timed by length
def chunks(text, limit=112):
    out, cur = [], ""
    for c in re.split(r"(?<=[.,:;])\s+", text):
        if len(c) > limit:
            if cur:
                out.append(cur); cur = ""
            words, n = c.split(), -(-len(c) // limit)
            target, part, parts = len(c) / n, "", []
            for w in words:
                if part and len(part) + 1 + len(w) > target * 1.1 and len(parts) < n - 1:
                    parts.append(part); part = w
                else:
                    part = (part + " " + w).strip()
            out += parts + [part]
        elif cur and len(cur) + 1 + len(c) > limit:
            out.append(cur); cur = c
        else:
            cur = (cur + " " + c).strip()
    if cur:
        out.append(cur)
    merged = []
    for c in out:
        if merged and (len(c) < 34 or len(merged[-1]) < 34) and len(merged[-1]) + 1 + len(c) <= limit + 12:
            merged[-1] += " " + c
        else:
            merged.append(c)
    return merged

cues = []
for x in sorted(lines, key=lambda y: y["rel"]):
    parts = chunks(x["cap"])
    n = sum(len(p) for p in parts)
    t = x["rel"]
    for p in parts:
        d = x["dur"] * len(p) / n
        cues.append((t, t + d, p)); t += d
cues2 = []
for i, (a, b, p) in enumerate(cues):
    nxt = cues[i + 1][0] if i + 1 < len(cues) else total
    cues2.append((a, min(nxt - 0.05, b + 0.6) if nxt - b < 1.2 else b + 0.3, p))

def ts(t, sep):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d}{sep}{int(round((s - int(s)) * 1000)):03d}"

def ats(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"

srt = os.path.join(OUT, BASE + ".srt"); vtt = os.path.join(OUT, BASE + ".vtt"); ass = os.path.join(OUT, BASE + ".ass")
with open(srt, "w") as fh:
    for i, (a, b, p) in enumerate(cues2, 1):
        fh.write(f"{i}\n{ts(a, ',')} --> {ts(b, ',')}\n{p}\n\n")
with open(vtt, "w") as fh:
    fh.write("WEBVTT\n\n")
    for i, (a, b, p) in enumerate(cues2, 1):
        fh.write(f"{i}\n{ts(a, '.')} --> {ts(b, '.')}\n{p}\n\n")

# the band: the chapter on the left, what the screen shows (live data or the sample) on the right, the caption below
LIVE, SAMPLE, MUTE = "&H00B0E07F", "&H00808AFF", "&H00ADA48F"
head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Liberation Sans,29,&H00FFFFFF,&H00FFFFFF,&H00101820,&H00101820,0,0,0,0,100,100,0,0,1,0,0,2,112,112,15,1
Style: Lab,Liberation Sans,15,{MUTE},{MUTE},&H00000000,&H00000000,1,0,0,0,100,100,1.5,0,1,0,0,7,0,0,0,1
Style: Tag,Liberation Mono,14,{LIVE},{LIVE},&H00000000,&H00000000,1,0,0,0,100,100,1,0,1,0,0,9,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
ev = []
chapter_now = None
chap_rows = []
for sg in segs:
    a, b = sg["out"], sg["out"] + (sg["b"] - sg["a"])
    ch = sg["chapter"]
    if ch:
        chapter_now = ch
        chap_rows.append((a, ch))
    elif sg["scene"] in ("preview",):
        chapter_now = None
        chap_rows.append((a, ["", "Preview: the outcome first", ""]))
    elif SCN.get(sg["scene"], {}).get("band"):                       # a scene outside the chapters names its own band label
        chapter_now = ["", SCN[sg["scene"]]["band"], ""]
        chap_rows.append((a, chapter_now))
    if chapter_now:
        n = f"{chapter_now[0]:02d} / {NCH:02d}  ·  " if isinstance(chapter_now[0], int) else (f"DEEP DIVE {chapter_now[0]}  ·  " if chapter_now[0] else "")
        ev.append(f"Dialogue: 0,{ats(a)},{ats(b)},Lab,,0,0,0,,{{\\pos(33,{H + 13})}}{(n + chapter_now[1]).upper()}")
    elif sg["scene"] == "preview":
        ev.append(f"Dialogue: 0,{ats(a)},{ats(b)},Lab,,0,0,0,,{{\\pos(33,{H + 13})}}PREVIEW · THE OUTCOME FIRST")
    tag = sg["tag"]
    if tag:
        col = LIVE if tag[1] else SAMPLE
        ev.append(f"Dialogue: 0,{ats(a)},{ats(b)},Tag,,0,0,0,,{{\\pos(1887,{H + 13})\\c{col}}}● {tag[0]}")
for a, b, p in cues2:
    ev.append(f"Dialogue: 1,{ats(a)},{ats(b)},Cap,,0,0,0,,{p}")
open(ass, "w").write(head + "\n".join(ev) + "\n")

meta = os.path.join(OUT, "chapters.ffmeta")
with open(meta, "w") as fh:
    fh.write(";FFMETADATA1\n")
    for i, (a, ch) in enumerate(chap_rows):
        b = chap_rows[i + 1][0] if i + 1 < len(chap_rows) else total
        title = (f"{ch[0]}. " if ch[0] else "") + ch[1]
        fh.write(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={int(a * 1000)}\nEND={int(b * 1000)}\ntitle={title}\n")
with open(os.path.join(OUT, BASE + "_chapters.txt"), "w") as fh:
    for a, ch in chap_rows:
        fh.write(f"{int(a // 60)}:{a % 60:04.1f}  {(str(ch[0]) + '. ') if ch[0] else ''}{ch[1]}\n")

# ---------------------------------------------------------------- encode
ass_esc = ass.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
vf = (f"scale={W}:{H}:flags=lanczos,setsar=1,fps=30,pad=1920:1080:0:0:color=0x0a1116,"
      f"drawbox=x=0:y={H}:w=1920:h=2:color=0x22333c:t=fill,format=yuv420p,"
      f"fade=t=in:st=0:d=0.6,fade=t=out:st={total - 1.2:.2f}:d=1.2,"
      f"subtitles='{ass_esc}'")
mp4 = os.path.join(OUT, BASE + ".mp4")
json.dump({"total": total, "segments": segs, "lines": [{k: v for k, v in x.items()} for x in lines]}, open(os.path.join(OUT, BASE + "_edit.json"), "w"), indent=1)
# Two passes: the picture first (the concat list through the filter chain into H.264), then the mux with the
# narration, the caption track and the chapters, copying the picture. One pass that did both was killed for
# memory on a 19-minute film; the picture pass alone holds about 1 GB.
video_only = os.path.join(OUT, BASE + "_video.mp4")
cmd1 = [FF, "-y", "-hide_banner", "-loglevel", "error", "-safe", "0", "-f", "concat", "-i", lst,
        "-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]",
        "-c:v", "libx264", "-preset", "slow", "-crf", CRF, "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30", "-tune", "stillimage",
        "-t", f"{total:.2f}", video_only]
subprocess.run(cmd1, check=True)
cmd2 = [FF, "-y", "-hide_banner", "-loglevel", "error", "-i", video_only, "-i", wav, "-i", srt, "-i", meta,
        "-filter_complex", f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:st=0:d=0.3,afade=t=out:st={total - 1.0:.2f}:d=1.0,aresample=48000[a]",
        "-map", "0:v", "-map", "[a]", "-map", "2:s", "-map_metadata", "3", "-map_chapters", "3",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
        "-t", f"{total:.2f}", "-movflags", "+faststart", mp4]
subprocess.run(cmd2, check=True)
os.remove(video_only)
# The copy to send: picture and a stereo voice track only. Phone and in-app players have played the master (a mono
# track beside the caption and chapter streams) with no sound; the captions are burned into the picture. The voice goes
# to both channels 3 dB down, so the stereo copy measures the master's -16 LUFS and keeps its peak headroom (at full
# level in both it measured -13 LUFS and peaked at -0.6 dBTP after the AAC encode). Intensity stereo and noise
# substitution are off: on a voice that is the same in both channels they put a +1.6 dB spike in one channel only.
share = os.path.join(OUT, BASE + "-share.mp4")
subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", mp4, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                "-af", "pan=stereo|c0=0.7071*c0|c1=0.7071*c0", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-aac_is", "0", "-aac_pns", "0",
                "-sn", "-dn", "-map_chapters", "-1", "-map_metadata", "-1", "-movflags", "+faststart", share], check=True)
print("wrote", mp4, "and", share, round(total, 1), "s;", len(cues2), "caption cues;", len(chap_rows), "chapters")
