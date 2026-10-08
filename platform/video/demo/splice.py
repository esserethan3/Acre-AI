"""Replace scenes in a take: python3 splice.py <base take> <patch take> <out take> scene[,scene]

The out take is the base take with the named scenes taken from the patch take (a re-recording of just those scenes,
ACRE_ONLY=...). Frames are symlinked; the patch's clock is shifted to sit after the base take's end, and assemble.py
puts every scene in film order whatever its place on the take clock."""
import json, os, sys
base, patch, out, names = sys.argv[1], sys.argv[2], sys.argv[3], set(sys.argv[4].split(","))
fb, tb = json.load(open(f"{base}/frames.json")), json.load(open(f"{base}/timeline.json"))
fp, tp = json.load(open(f"{patch}/frames.json")), json.load(open(f"{patch}/timeline.json"))
assert fb["slow"] == fp["slow"] and fb["size"] == fp["size"], (fb["size"], fp["size"])
SL = fb["slow"]
shift = (fb["t_end"] - fb["t0"]) / SL + 30.0                 # film seconds: the patch starts after the base ends
os.makedirs(f"{out}/frames", exist_ok=True)
frames = []
for f in fb["frames"]:
    dst = f"{out}/frames/b{f['f']}"
    if not os.path.lexists(dst): os.symlink(os.path.abspath(f"{base}/frames/{f['f']}"), dst)
    frames.append({"f": "b" + f["f"], "t": f["t"]})
for f in fp["frames"]:
    dst = f"{out}/frames/p{f['f']}"
    if not os.path.lexists(dst): os.symlink(os.path.abspath(f"{patch}/frames/{f['f']}"), dst)
    frames.append({"f": "p" + f["f"], "t": fb["t0"] + ((f["t"] - fp["t0"]) / SL + shift) * SL})
pscn = {s["scene"]: s for s in tp["scenes"] if s["scene"] in names}
assert set(pscn) == names, (set(pscn), names)
scenes = [s for s in tb["scenes"] if s["scene"] not in names] + [{**s, "start": s["start"] + shift, "end": s["end"] + shift} for s in pscn.values()]
lines = [x for x in tb["lines"] if x["scene"] not in names] + [{**x, "rel": x["rel"] + shift} for x in tp["lines"] if x["scene"] in names]
json.dump({**fb, "frames": frames, "t_end": fb["t0"] + (max(s["end"] for s in scenes) + 1) * SL}, open(f"{out}/frames.json", "w"))
json.dump({"lines": lines, "scenes": scenes}, open(f"{out}/timeline.json", "w"), indent=1)
print(len(frames), "frames;", ", ".join(f"{s['scene']} {s['start']:.1f}-{s['end']:.1f}" for s in scenes))
