# Acre AI: one Martin County section, from the map to the original pages (2026-10-16)

The film follows one property in Martin County, Texas: **Section 70, Block B, Bauer & Cockrell
Survey, Abstract 346**. It goes from the land records search to:
- the property's appraisal accounts and its wells;
- the research register of every recorded instrument the county's indexes name against the section;
- the handwritten 1948 index line and the mineral deed it points to;
- a 1948 lease and the 1958 release that cites it;
- a 1966 lease to Pan American Petroleum Corporation;
- the Railroad Commission's records for the wells on and under the section;
- the exported research package, opened from disk.

Every value spoken or highlighted on a scan was compared with the page image. That comparison was
made by the assistant, not by a person. See `verification.md`.

Recorded live in the running portal in one take, at 2560×1440 (the portal at 2560×1290 over a
150 px caption band), with burned-in captions, a soft caption track and MP4 chapters. Portal
responses play at twice their real speed. Individuals' names are hidden wherever the film shows
them: blurred in the portal's lists and in the exported package, and covered by boxes on the scans.
The scan covers are automatic on every line that carries a party's name, plus hand-placed covers on
signatures, seals and names the transcription misread. Every page shown was looked at for this.
Companies, land, terms and recording data stay readable, and no individual's name is spoken. The
portal's statewide counters (the header's parcel count and the search page's coverage tiles) are
hidden in the recording to keep the film to this county. Nothing else on screen was changed.

| File | What it is |
|---|---|
| `acre-ai-martin.mp4` | The film (build output, delivered with this folder, not committed: one master at 2560×1440) |
| `../acre-ai-martin.srt`, `.vtt` | The captions |
| `transcript.md` | The narration as spoken, by chapter, with film times |
| `storyboard.md` | The shot list: film time, narration, what the screen shows, the evidence each shot rests on |
| `property.md` | Why this section; its identifiers, accounts and values; what the film does not claim |
| `register.md` | The research register as it stood when recorded, every instrument past the index, every gap |
| `verification.md` | What was compared with the scans, by whom, what is machine-read only, the errors found and fixed |
| `exports/` | The research package exactly as the film downloads it: `index.html`, `register.csv`, `findings.csv`, `gaps.csv`, `scope.json`, `railroad_commission.json` (the instrument PDFs are in the ZIP delivered with the film) |

## The chapters

CHAPTERS

## What the film does not claim

- **Ownership.** It doesn't say who owns the minerals or the surface today. A 1948 conveyance of a
  fraction shows what was conveyed then.
- **Lease status.** It doesn't say whether any lease is in force. The 1958 release shows the 1948
  lease released, as the release states. It says nothing about later leases.
- **Production and value.** It gives no production, revenue, mineral value or price. The appraisal
  values shown are the 2026 surface values on the roll.
- **Wells and interests.** It doesn't say that a well produces from any lease or interest in the
  register. The Commission's acreage designations (P-16) name wells, not owners or interests, and a
  unit's production is not one tract's.
- **Completeness.** It doesn't present the register as complete. When recorded, 23 of the 125
  instruments had been located and read, and 102 wait on volumes not yet read. Three citations are
  not located. Four search limits are stated, among them the 1969–1992 index books, which say "See
  Record" instead of describing the land. The 2022 lease amendment (OPR 856 p.740) is read, and its
  citation of the 2019 memorandum of lease (OPR 672 p.318) resolves in the portal. The film doesn't
  show that chain, and neither instrument was checked against its scan.
- **Title opinion.** It is a research register, not a title opinion.

## How it was made

```
python3 platform/video/tts.py platform/video/martin/narration.json <audio> <kokoro model dir>
ACRE_SLOW=2 ACRE_VIDEO_AUDIO=<audio> ACRE_DEMO_PASSWORD=... python3 platform/video/martin/record.py <take>
ACRE_VIDEO_AUDIO=<audio> ACRE_VIDEO_NARRATION=platform/video/martin/narration.json \
  python3 platform/video/demo/assemble.py <take> <out> acre-ai-martin main
python3 platform/video/martin/docs.py <out>/acre-ai-martin_edit.json docs/video/acre-ai-martin
```

The narration voice is Kokoro (local, open weights). No paid OCR or language-model service was
used to make the film, and no record was purchased. The archive pages were read with Tesseract on
this machine.
