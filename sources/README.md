# Primary-source archive

One directory per county: the governing ordinance PDFs exactly as retrieved,
plus a `.txt` text-layer extraction of each (pypdf; `-ocr.txt` marks tesseract
output for image-only exhibits). Required by `docs/gap-closure-protocol.md`:
county websites reorganize — two counties (Blanco, Llano) migrated domains
between the July and August 2026 research passes alone — and when the
`source_url` fields in `county_rules.yaml` rot, these files are what stands
between the spec and re-doing the research.

Every file here is a public record (county ordinance, TCEQ order, agency page).
Retrieval details per file: `research_log.csv` at the repo root; the spec's
provenance blocks cite into these documents by section.
