"""Render every narration line to wav and write durations: python3 tts.py <narration.json> <outdir> <model dir>"""
import json, sys, os
import soundfile as sf, numpy as np
from kokoro_onnx import Kokoro
spec, out, md = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)
N = json.load(open(spec))
k = Kokoro(os.path.join(md, "kokoro-v1.0.onnx"), os.path.join(md, "voices-v1.0.bin"))
res = []
for sc in N["scenes"]:
    for i, ln in enumerate(sc["lines"]):
        name = f"{sc['id']}_{i}"
        a, sr = k.create(ln["say"], voice=N["voice"], speed=N["speed"], lang="en-us")
        a = np.asarray(a, dtype=np.float32)
        # trim leading/trailing near-silence so the timeline is exact
        nz = np.where(np.abs(a) > 0.01)[0]
        if nz.size:
            a = a[max(0, nz[0] - int(0.03 * sr)): nz[-1] + int(0.08 * sr)]
        sf.write(os.path.join(out, name + ".wav"), a, sr)
        res.append({"scene": sc["id"], "i": i, "file": name + ".wav", "dur": round(len(a) / sr, 3), "sr": sr})
        print(name, res[-1]["dur"], flush=True)
json.dump(res, open(os.path.join(out, "durations.json"), "w"), indent=1)
print("total speech", round(sum(r["dur"] for r in res), 1))
