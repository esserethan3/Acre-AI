# incoming/tax_delinquency/&lt;County&gt;/

Where a county's response to a public-information request goes before it is
imported. **Everything else in this directory is gitignored** — a delinquent
tax roll carries owner names, mailing addresses, situs and legal descriptions,
and none of that belongs in a repository.

## Adding a file a county sent you

1. **Drop it in.** Make the folder if it isn't there. Keep the county's own
   file name — it is part of the provenance.

   ```
   incoming/tax_delinquency/Kerr/delinquent_roll_2026.csv
   ```

   Any format is fine: CSV, TXT, XLSX, DBF, a fixed-width extract, a zip.

2. **Adopt it into an immutable snapshot.**

   ```bash
   python3 platform/delinquency/cli.py import --county Kerr
   ```

   This copies the file to `cad_local/raw/tax_delinquency/<fips>/<today>/`,
   records its checksum and size, and leaves your original where you put it.
   Snapshots are never overwritten, so you can drop a newer file later and
   still compare the two.

3. **Describe the file's columns** in that county's row in
   `data/tax_delinquency/sources.yaml`, under `ingestion:`. Minimum:

   ```yaml
   ingestion:
     adapter: csv            # or fixed_width, excel, json, arcgis, html_table
     rows_are_delinquent: true    # ONLY if the county says the file IS its delinquent roll
     taxing_unit_type: county
     fields:
       account: ACCOUNT_NO
       tax_year: TAX_YEAR
       taxing_unit: ENTITY
       base_tax: BASE_DUE
       total_due: TOTAL_DUE
   ```

   For a fixed-width file give `columns: {name: [start, length]}` with
   **0-based** starts (published layouts are usually 1-based — subtract one).
   If amounts are zero-padded integers with the cents implied, set
   `implied_decimals: 2`; getting this wrong overstates every balance a
   hundredfold.

   Set `flag_values` wherever the county uses codes of its own, e.g.
   `flag_values: {suit: [A, J, L], deferred: [D]}`.

4. **Run it.**

   ```bash
   python3 platform/delinquency/cli.py update --county Kerr --dry-run
   python3 platform/delinquency/cli.py update --county Kerr
   ```

   The dry run reports what it would write without writing it. The real run
   stops at validation if the result looks wrong, and leaves any previous
   data untouched.

5. **Update the county's registry row** — status, confidence, evidence, and
   `last_verified` — then regenerate the tracker:

   ```bash
   python3 platform/delinquency/cli.py coverage
   ```

6. **Record what actually happened** in
   `data/tax_delinquency/records_requests.csv`: set `request_sent`,
   `date_sent`, `response_received` and `file_received` yourself. Nothing in
   the pipeline sets those — it has no way to know, and guessing would put a
   false record of correspondence with a government office into the repo.

## If the file is a scan or an image PDF

Mark the county's `machine_readability` low and prefer asking the office again
for a structured electronic copy. Text pulled off a bad scan is worse than no
data, because it looks like data.
