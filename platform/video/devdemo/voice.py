#!/usr/bin/env python3
"""Render the narration with Kokoro, one wav a line: python3 voice.py <narration.json> <audio dir> <model dir>

The same as ../tts.py (leading and trailing near-silence trimmed, durations.json in the form timeline.py and the
assembler read), except that a line whose spoken text, voice and speed are unchanged keeps its earlier wav: a wording
fix re-voices only the lines it touched. Each voiced line is kept under the hash of those three (<audio dir>/cache/), so a
line that moves to another place in the script still finds its own audio, never a neighbour's.
"""
import hashlib, json, os, shutil, sys

import numpy as np
import soundfile as sf

spec, out, md = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)
N = json.load(open(spec))
cache = os.path.join(out, "cache")
os.makedirs(cache, exist_ok=True)
kokoro = None
res, made, kept = [], 0, 0
for sc in N["scenes"]:
    for i, ln in enumerate(sc["lines"]):
        name = f"{sc['id']}_{i}"
        key = hashlib.sha1(f"{N['voice']}|{N['speed']}|{ln['say']}".encode()).hexdigest()
        path, kept_wav = os.path.join(out, name + ".wav"), os.path.join(cache, key + ".wav")
        if os.path.exists(kept_wav):
            shutil.copy(kept_wav, path)
            a, sr = sf.read(path, dtype="float32")
            kept += 1
        else:
            if kokoro is None:
                from kokoro_onnx import Kokoro
                kokoro = Kokoro(os.path.join(md, "kokoro-v1.0.onnx"), os.path.join(md, "voices-v1.0.bin"))
            a, sr = kokoro.create(ln["say"], voice=N["voice"], speed=N["speed"], lang="en-us")
            a = np.asarray(a, dtype=np.float32)
            nz = np.where(np.abs(a) > 0.01)[0]                 # trim leading/trailing near-silence so the timeline is exact
            if nz.size:
                a = a[max(0, nz[0] - int(0.03 * sr)): nz[-1] + int(0.08 * sr)]
            sf.write(kept_wav, a, sr)
            shutil.copy(kept_wav, path)
            made += 1
            print(name, round(len(a) / sr, 3), flush=True)
        res.append({"scene": sc["id"], "i": i, "file": name + ".wav", "dur": round(len(a) / sr, 3), "sr": sr})
json.dump(res, open(os.path.join(out, "durations.json"), "w"), indent=1)
print(f"{made} lines voiced, {kept} kept; total speech {sum(r['dur'] for r in res) / 60:.1f} min")
