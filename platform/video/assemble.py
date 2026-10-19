"""Assemble the walkthrough: python3 assemble.py <take dir> <out dir> <basename>

Writes <basename>.mp4 (1920x1080, 30 fps, H.264 + AAC, burned-in captions and a soft caption track),
<basename>-share.mp4 (the copy to send: the same picture with a stereo voice track and nothing else),
<basename>.srt and <basename>.vtt.
"""
import json, os, re, subprocess, sys
import numpy as np, soundfile as sf
import imageio_ffmpeg

TAKE, OUT, BASE = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.environ.get("ACRE_VIDEO_AUDIO", os.path.join(HERE, "audio"))
FF = imageio_ffmpeg.get_ffmpeg_exe()
os.makedirs(OUT, exist_ok=True)
fr = json.load(open(os.path.join(TAKE, "frames.json")))
tl = json.load(open(os.path.join(TAKE, "timeline.json")))
SL, t0 = fr["slow"], fr["t0"]
total = (fr["t_end"] - t0) / SL

# ---------------------------------------------------------------- video: frames on the output clock
frames = [(max(0.0, (f["t"] - t0) / SL), os.path.join(TAKE, "frames", f["f"])) for f in fr["frames"]]
frames.sort()
lst = os.path.join(OUT, "frames.ffconcat")
with open(lst, "w") as fh:
    fh.write("ffconcat version 1.0\n")
    first = True
    for i, (t, path) in enumerate(frames):
        start = 0.0 if first else t
        nxt = frames[i + 1][0] if i + 1 < len(frames) else total
        d = max(nxt - start, 0.001)
        fh.write(f"file '{path}'\nduration {d:.4f}\n")
        first = False
    fh.write(f"file '{frames[-1][1]}'\n")

# ---------------------------------------------------------------- audio: each line at its time
SR = 24000
mix = np.zeros(int((total + 0.5) * SR), dtype=np.float32)
for x in tl:
    a, sr = sf.read(os.path.join(AUDIO, f"{x['scene']}_{x['i']}.wav"), dtype="float32")
    assert sr == SR
    i0 = int(x["rel"] * SR)
    mix[i0:i0 + len(a)] += a[: max(0, len(mix) - i0)]
peak = float(np.max(np.abs(mix))) or 1.0
mix = mix * (0.89 / peak)
wav = os.path.join(OUT, "narration.wav")
sf.write(wav, mix, SR)

# ---------------------------------------------------------------- captions: chunks of a line, timed by length
def chunks(text, limit=80):
    """Split a line into cues of at most two caption lines, breaking at clause punctuation where possible."""
    out, cur = [], ""
    for c in re.split(r"(?<=[.,:;])\s+", text):
        if len(c) > limit:                       # a long clause: split it into balanced parts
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
    merged = []                                  # fold a short stub into its neighbour when the pair still fits two lines
    for c in out:
        if merged and (len(c) < 30 or len(merged[-1]) < 30) and len(merged[-1]) + 1 + len(c) <= 90:
            merged[-1] += " " + c
        else:
            merged.append(c)
    return merged

cues = []
for x in tl:
    parts = chunks(x["cap"])
    n = sum(len(p) for p in parts)
    t = x["rel"]
    for p in parts:
        d = x["dur"] * len(p) / n
        cues.append((t, t + d, p)); t += d
# hold each cue until the next one starts if the gap is short, so captions do not flicker
cues2 = []
for i, (a, b, p) in enumerate(cues):
    nxt = cues[i + 1][0] if i + 1 < len(cues) else total
    cues2.append((a, min(nxt - 0.05, b + 0.6) if nxt - b < 1.2 else b + 0.3, p))

def ts(t, sep):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d}{sep}{int(round((s - int(s)) * 1000)):03d}"

srt = os.path.join(OUT, BASE + ".srt"); vtt = os.path.join(OUT, BASE + ".vtt")
with open(srt, "w") as fh:
    for i, (a, b, p) in enumerate(cues2, 1):
        fh.write(f"{i}\n{ts(a, ',')} --> {ts(b, ',')}\n{p}\n\n")
with open(vtt, "w") as fh:
    fh.write("WEBVTT\n\n")
    for i, (a, b, p) in enumerate(cues2, 1):
        fh.write(f"{i}\n{ts(a, '.')} --> {ts(b, '.')}\n{p}\n\n")

# ---------------------------------------------------------------- encode
style = ("FontName=Liberation Sans,FontSize=13,Bold=0,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101820,"
         "BackColour=&H33101820,BorderStyle=3,Outline=6,Shadow=0,MarginV=16,MarginL=56,MarginR=56,Alignment=2,WrapStyle=0")
srt_esc = srt.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
vf = (f"scale=1920:1080:flags=lanczos,setsar=1,fps=30,format=yuv420p,"
      f"fade=t=in:st=0:d=0.6,fade=t=out:st={total - 1.2:.2f}:d=1.2,"
      f"subtitles='{srt_esc}':force_style='{style}'")
mp4 = os.path.join(OUT, BASE + ".mp4")
cmd = [FF, "-y", "-hide_banner", "-loglevel", "error", "-safe", "0", "-f", "concat", "-i", lst, "-i", wav, "-i", srt,
       "-filter_complex", f"[0:v]{vf}[v];[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:st=0:d=0.3,afade=t=out:st={total - 1.0:.2f}:d=1.0,aresample=48000[a]",
       "-map", "[v]", "-map", "[a]", "-map", "2:s",
       "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30",
       "-c:a", "aac", "-b:a", "160k", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
       "-t", f"{total:.2f}", "-movflags", "+faststart", mp4]
subprocess.run(cmd, check=True)
# The copy to send: picture and a stereo voice track only. Phone and in-app players have played the master (a mono
# track beside the caption and chapter streams) with no sound; the captions are burned into the picture.
share = os.path.join(OUT, BASE + "-share.mp4")
subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", mp4, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                "-af", "pan=stereo|c0=c0|c1=c0", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                "-sn", "-dn", "-map_chapters", "-1", "-map_metadata", "-1", "-movflags", "+faststart", share], check=True)
print("wrote", mp4, "and", share, round(total, 1), "s;", len(cues2), "caption cues")
