"""The film's transcript with its times: python3 transcript.py <film out dir> <basename> <narration.json>

Reads <basename>_edit.json (the assembler's record of where every scene and narration line sits in the film) and the
narration, and writes <basename>_transcript.md: the chapters with their start times, then every line as the voice says
it (the caption text) with its time."""
import json, os, sys

OUT, BASE, NARR = sys.argv[1], sys.argv[2], json.load(open(sys.argv[3]))
e = json.load(open(os.path.join(OUT, BASE + "_edit.json")))
SCN = {s["id"]: s for s in NARR["scenes"]}
t = lambda x: f"{int(x // 60)}:{int(x % 60):02d}"
lines = sorted(e["lines"], key=lambda x: x["rel"])
md = [f"# {NARR.get('title', BASE)}: transcript", "", f"{t(e['total'])} in all. Every line as it is spoken; the captions carry the same words.", "", "## Chapters", ""]
for sg in e["segments"]:
    ch = sg.get("chapter")
    if ch:
        md.append(f"- {t(sg['out'])} — {ch[0]}. {ch[1]}")
md += ["", "## Narration", ""]
cur = None
for x in lines:
    sc = SCN.get(x["scene"], {})
    head = sc.get("chapter") or ([None, sc["band"]] if sc.get("band") else None)
    if head and x["scene"] != cur:
        md += ["", f"### {(str(head[0]) + '. ') if head[0] else ''}{head[1]}", ""]
    cur = x["scene"]
    md.append(f"**{t(x['rel'])}** {x['cap']}  ")
open(os.path.join(OUT, BASE + "_transcript.md"), "w").write("\n".join(md) + "\n")
print("wrote", os.path.join(OUT, BASE + "_transcript.md"), len(lines), "lines")
