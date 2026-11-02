#!/usr/bin/env python3
"""Lay the narration on the film clock: python3 timeline.py <narration.json> <audio dir> <film.json> <take dir>

Each line starts after the one before it has been spoken plus a gap; a scene opens with a lead (longer where a chapter
opens on a lower third) and closes with a tail. A few lines wait a little longer, so a picture that changes as they
begin (the ground classes, a driller's log card) has settled before the voice describes it. Writes <take>/timeline.json
in the form the films' assembler reads: scenes with start, end, chapter and tag; lines with their scene, index, start
(rel), duration and caption.
"""
import json, os, sys

LEAD, LEAD_CHAPTER, LEAD_CARD, GAP, TAIL, TAIL_CARD = 0.7, 4.0, 1.0, 0.45, 0.8, 1.4
narr = json.load(open(sys.argv[1]))
durs = {(d["scene"], d["i"]): d["dur"] for d in json.load(open(os.path.join(sys.argv[2], "durations.json")))}
film = json.load(open(sys.argv[3]))
take = sys.argv[4]
os.makedirs(take, exist_ok=True)
t = 0.0
scenes, lines = [], []
for sc in narr["scenes"]:
    sid = sc["id"]
    spec = film["scenes"][sid]
    kind = spec["kind"]
    lead = LEAD_CARD if kind == "card" else LEAD_CHAPTER if kind == "fly" else 1.2 if kind == "search" else LEAD
    pre = {}
    if kind == "land":
        pre[spec["switch2d"]] = 0.5
    if kind == "water":
        pre[spec["markAt"]] = 0.4
        for k in spec.get("logCues", []):
            pre[k] = 0.55
    start = t
    at = start + lead
    for i, ln in enumerate(sc["lines"]):
        if i:
            at += GAP
        at += pre.get(i, 0.0)
        d = durs[(sid, i)]
        lines.append({"scene": sid, "i": i, "rel": round(at, 3), "dur": d, "cap": ln["cap"]})
        at += d
    end = at + (TAIL_CARD if kind == "card" else TAIL)
    if kind == "fly":
        end = max(end, start + 11.0)                   # the flyover needs its time whatever the voice says
    if sid == "close":
        end += 2.0
    scenes.append({"scene": sid, "start": round(start, 3), "end": round(end, 3), "chapter": sc.get("chapter"), "tag": sc.get("tag"), "kind": kind})
    t = end
json.dump({"scenes": scenes, "lines": lines, "total": round(t, 3)}, open(os.path.join(take, "timeline.json"), "w"), indent=1)
print(f"{len(scenes)} scenes, {len(lines)} lines, {t / 60:.2f} min")
