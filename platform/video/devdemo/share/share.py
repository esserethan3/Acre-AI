"""The film made shareable: python3 share.py <out dir> <basename> <narration.wav> <share dir> [--limit-mb 13.5]

1. One encode of the master's picture at CRF 24 with the voice from the narration track (the assembler's loudness chain,
   both channels 3 dB down), a keyframe forced at the middle of every pause between spoken lines: <out>/<basename>-send.mp4,
   the copy to send.
2. The parts for the player page: the same file cut, without encoding again, at pauses chosen so that no part passes
   the limit (an Artifact holds a file of 15 MB at most): <share dir>/v/p01.mp4 ... Each part plays on its own and
   starts on a keyframe, so a cut never falls inside a word.
3. Checks: every part under the limit, the parts' frames add up to the film's, each part opens on a keyframe."""
import bisect, json, os, re, subprocess, sys

OUT, BASE, WAV, SHARE = sys.argv[1:5]
LIMIT = float(sys.argv[sys.argv.index("--limit-mb") + 1]) * 1e6 if "--limit-mb" in sys.argv else 13.5e6
FPS = 30
master = os.path.join(OUT, BASE + ".mp4")
send = os.path.join(OUT, BASE + "-send.mp4")
edit = json.load(open(os.path.join(OUT, BASE + "_edit.json")))
total = float(edit["total"])


def run(cmd):
    subprocess.run(cmd, check=True)


def probe(args, f):
    return subprocess.run(["ffprobe", "-v", "error", *args, f], capture_output=True, text=True, check=True).stdout


# the middle of every pause between spoken lines, on a frame
lines = sorted(edit["lines"], key=lambda x: x["rel"])
pauses = []
for a, b in zip(lines, lines[1:]):
    g0, g1 = a["rel"] + a["dur"], b["rel"]
    if g1 - g0 >= 0.3:
        pauses.append(round((g0 + g1) / 2 * FPS))
force = ",".join(f"{k / FPS:.6f}" for k in pauses)

# 1. the copy to send
voice = (f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:st=0:d=0.3,afade=t=out:st={total - 1.0:.2f}:d=1.0,aresample=48000,"
         "pan=stereo|c0=0.7071*c0|c1=0.7071*c0[a]")
run(["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error", "-i", master, "-i", WAV, "-filter_complex", voice,
     "-map", "0:v:0", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-profile:v", "high", "-tune", "stillimage",
     "-pix_fmt", "yuv420p", "-r", str(FPS), "-force_key_frames", force, "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
     "-aac_is", "0", "-aac_pns", "0", "-t", f"{total:.2f}", "-sn", "-dn", "-map_chapters", "-1", "-map_metadata", "-1",
     "-movflags", "+faststart", send])

# 2. where to cut: bytes per moment from the file itself, a cut only on a pause keyframe
pk = []
for l in probe(["-show_entries", "packet=pts_time,size,flags,stream_index", "-of", "csv=p=0"], send).splitlines():
    f = l.split(",")
    if len(f) >= 4 and f[1] not in ("", "N/A"):
        pk.append((float(f[1]), int(f[2]), int(f[0]), "K" in f[3]))
pk.sort()
T = [p[0] for p in pk]
cum = [0]
for p in pk:
    cum.append(cum[-1] + p[1])
size = lambda a, b: cum[bisect.bisect_left(T, b)] - cum[bisect.bisect_left(T, a)]
keys = {round(p[0] * FPS) for p in pk if p[2] == 0 and p[3]}
cands = [k for k in pauses if k in keys]
end = round(total * FPS)
cuts, last, prev = [], 0, None
for k in cands + [end]:                                       # the film's end closes the last part
    if size(last / FPS, k / FPS) + 60e3 > LIMIT:              # 60 kB for each part's own header
        if prev is None or prev <= last:
            sys.exit(f"no pause keyframe lets a part stay under {LIMIT / 1e6} MB near {k / FPS:.1f} s")
        cuts.append(prev); last = prev
    prev = k
bounds = [0] + cuts + [end]
over = [(a / FPS, b / FPS) for a, b in zip(bounds, bounds[1:]) if size(a / FPS, b / FPS) + 60e3 > LIMIT]
if over:
    sys.exit(f"parts over the limit between pauses: {over}")

# the parts, cut from the copy to send without encoding again
vdir = os.path.join(SHARE, "v")
os.makedirs(vdir, exist_ok=True)
for f in os.listdir(vdir):
    if re.fullmatch(r"p\d\d\.mp4", f):
        os.remove(os.path.join(vdir, f))
run(["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error", "-i", send, "-map", "0", "-c", "copy", "-f", "segment",
     "-segment_times", ",".join(f"{k / FPS - 0.008:.6f}" for k in cuts), "-segment_start_number", "1", "-reset_timestamps", "1",
     "-segment_format", "mp4", "-segment_format_options", "movflags=+faststart", os.path.join(vdir, "p%02d.mp4")])

# 3. checks
parts = sorted(f for f in os.listdir(vdir) if re.fullmatch(r"p\d\d\.mp4", f))
assert len(parts) == len(cuts) + 1, (len(parts), len(cuts))
frames = 0
for i, f in enumerate(parts):
    p = os.path.join(vdir, f)
    n = int(json.loads(probe(["-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of", "json"], p))["streams"][0]["nb_frames"])
    first = probe(["-select_streams", "v:0", "-show_entries", "packet=flags", "-read_intervals", "%+#1", "-of", "csv=p=0"], p).split()[0]
    start = cuts[i - 1] if i else 0
    want = (cuts[i] if i < len(cuts) else end) - start
    assert "K" in first, f"{f} does not open on a keyframe"
    assert abs(n - want) <= 1, (f, n, want)
    assert os.path.getsize(p) < 15e6, (f, os.path.getsize(p))
    frames += n
    print(f"{f}  {start / FPS:8.2f} s  {n / FPS:7.2f} s  {os.path.getsize(p) / 1e6:5.2f} MB")
send_frames = int(json.loads(probe(["-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of", "json"], send))["streams"][0]["nb_frames"])
assert frames == send_frames, (frames, send_frames)
print(f"{len(parts)} parts, {frames} frames ({frames / FPS:.2f} s), the copy to send {os.path.getsize(send) / 1e6:.1f} MB")
