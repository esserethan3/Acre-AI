# Data rights

What the integration may show, to whom, and what stays open for a decision. Nothing here quotes a person's name.

## Rules the integration enforces

- **Party names are withheld.** Grantors, grantees, lessors, lessees, owners, operators, lease and well names are
  never returned, printed or stored by the integration. The register's party columns, the index links' names on
  a page, the citations' as-written text, the findings' quotes and the Commission's operator, lease and well
  names are read past, not passed on. Renovo answers pass through `strip_names`, which keeps only counts. The
  suite reads the register's party strings in memory and checks that none appears in any answer or export.
- **Lease and operator numbers may be kept** (the Commission's lease and P-5 numbers); names never.
- **The public preview shows holdings, not readings.** Without a sign-in it says whether a tract is held and what
  is held for it, as counts, dates and public names; the one tract it reads in full is the Martin pilot tract.
  Its events keep no address, agent or name; only a random session token the visitor's own browser makes.
- **Account properties read no party field.** The documents an account's links point to are read from the
  archive's own files for their kind, type, filing date and volume and page only; the links' own text, the index's
  grantors and grantees and the names on a page are never read out. Links made on names alone are counted and
  never used.
- **Owner shown as "withheld."** The Ownership tab lists roll accounts, legal acres and market values; the owner
  column says `withheld`. Mineral ownership is `not determined`; current ownership is not inferred from
  historical deeds.
- **AI readings are not title evidence.** Instruments checked against scans by an assistant are marked
  `machine_checked` and `unverified`; none has been reviewed by a person. Every report says it is not a title
  opinion.
- **No paid access is bypassed.** The integration charges nothing and fetches no paid document. Renovo's paid
  download route is not called, and its free document routes are not called either.

## Open questions that need a decision

1. **The Martin County archive's licence.** The archive (scans, index books, readings) was obtained for
   research; whether its pages may be shown to customers is not documented. The Title tab links to the portal's
   records desk, which any signed-in user of the workspace can already open. Before an external customer is
   given access, the licence needs to be confirmed. Status: Requires external authorization.
2. **The records desk shows the index's parties.** The portal's existing records and archive routes return the
   clerk index's party names to a signed-in user and to bearer keys, which `platform/docs/api.md` says the API
   does not do. The integration does not widen this; closing it is planned work. Status: In progress (planned).
3. **Renovo serves personal data without a sign-in.** Owner names and mailing addresses, clerk parties, probate
   records and water-well owners are its product, served by routes with no authentication. Renovo must not be
   exposed beyond a trusted network until it has authentication. Status: Requires external authorization.
4. **Clerk bulk-data resale terms** for the counties Renovo reads are unknown (one county's terms are an
   encrypted file). Status: Requires external authorization.
5. **Record text sent to a model API.** Renovo's lease and index readers send page text and images to a paid
   model API. Any customer use needs that disclosed. Status: Requires external authorization.
6. **How long demonstration requests are kept.** A request holds the address the visitor gave to be answered,
   for the operator's workspace alone; nothing is sent. Its retention and the notice on the request form need a
   decision before the preview is switched on publicly. Status: Requires external authorization.

## The Renovo import

`renovo/ACRE_IMPORT.md` records the 90 files left out on purpose (title-report readings and previews, four
schema files, clerk test fixtures) and the reasons. This work respects those exclusions: it does not
reconstruct excluded personal information, deed readings, ownership records or title findings.

The audit found names the import sweep missed. They are listed here by place only, so they can be replaced
with stand-ins (for example `DOE JOHN`, `ACME MINERALS LTD`) once Ethan agrees; they are also in git history,
which a scrub of the working tree does not change:

- a Windows profile name in `renovo/clerk/counties/martin.yaml` (line 8);
- a first name in comments of five clerk county files (Andrews, Glasscock, Howard, Reagan, Winkler);
- real-looking parties in a docstring example, `renovo/clerk/adapters/crosby_pipe.py` (line 5);
- a surname in `renovo/schema/061_blk35_loose_hits.sql` (line 1);
- a mineral-owner entity in `renovo/README.md` (line 13).

## Sources the integration reads

| Source | Held where | Terms |
|---|---|---|
| Martin County clerk archive and readings | `data/records/martin/` | licence for display undocumented |
| Dossier register and gaps (2026-10-16) | `docs/video/acre-ai-martin/exports/` | as above |
| Large-tract inventory | `data/inventory/statewide_large_tracts.csv.gz` | built from public rolls |
| StratMap Land Parcels 2026 | read through the dossier's accounts | public (TxGIO) |
| Railroad Commission wells and permits | `data/oil/wells/`, the dossier's `rrc.json` | public records |
| District, aquifer and planning overlays | `data/overlays/` | public (TWDB and others) |
| District rules store | `data/water/district_rules.yaml` | the districts' published rules |
