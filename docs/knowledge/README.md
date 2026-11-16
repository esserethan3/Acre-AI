# The Acre AI knowledge pack

Markdown files that explain the whole program — the data, every pipeline, the engines, the portal, the records work,
the rules — in a form a Claude Project (or any reader) can take in without the repository.

```bash
python3 docs/knowledge/build_pack.py --out /path/to/acre-ai-knowledge-pack --zip
```

The build writes a flat pack (Projects hold a flat list of files):

| Folder | What | Where it comes from |
|---|---|---|
| `00-index.md` | every file, its size and title | generated |
| `core/01-…20-*.md` | the guides: overview, company, architecture, engine, county rules, parcels, passes, data layers, water, site engines, portal, leads, land records, tax roll and delinquency, requests, films, operations, rules, status, glossary | written by hand in `guides/`, from the repository's docs and code |
| `core/30-county-status-matrix.md` | all 254 counties, one row each: lot rules, the binding min lot on a well and on public water, tax roll, delinquency, deed references, clerk request stage and quote, water records | generated from `county_rules.yaml` (through `landspec.yield_bound`), `data/taxroll`, `data/tax_delinquency`, `data/deeds/coverage.json`, `data/water/county_coverage.json`, the clerk tracker |
| `core/31-clerk-records-campaign.md` | every county's answer and quote in the clerk bulk-records campaign | generated from `records_requests/deeds/clerk_replies_tracker.csv` (county, status, offer, price, updates — never the notes column; emails, phone numbers and staff names scrubbed) |
| `core/32-data-inventory.md` | the repository's data, folder by folder | generated from the working tree (`cad_local/` described, never read) |
| `core/ref-site-fields.md`, `core/ref-clerk-email-rules.md` | the field dictionary and the clerk email rules | copied |
| `extended/code-*.md` | every Python module's docstring, grouped by area | generated |
| `extended/data-sources-meta.md` | every `data/**/*.meta.json` source record | generated |
| `extended/ref-*.md` | the repository's method, coverage and run documents (`platform/docs/*.md` and the named root and `docs/` files) | copied, with a provenance line on top |

**Kept out**: the licensed county files (`cad_local/` — owner names, mailing addresses, situs, legal descriptions), the
campaign tracker's notes column, the parcel memos (`platform/docs/meeting/`, `docs/video/*/memos`), keys, the vendor's
drive link, local user paths, the private site pilot, the requester's own mail address, and the names the film
covers withhold. The scan at the end of the
build fails on any of them (the withheld-name check reads `cad_local/devdemo_covers.json` when it is present and never
prints a name). Public office contacts that the copied documents carry (county offices on the ordinance call sheet,
vendors' published addresses) are counted and reported.

Update a guide in `guides/` when the thing it describes changes; everything else regenerates from the repository on the
next build. Numbers in the guides carry the dates of the documents they come from.
