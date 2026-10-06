# The day a county's drive arrives (Windows)

What to do with a clerk's bulk-records stick or hard drive before anything else touches it.
About 15 minutes of your time; the copy runs on its own.

## Once, to set up the computer

1. Install Python (free). Open **PowerShell** and run:

   ```
   winget install -e --id Python.Python.3.12
   ```

   Close PowerShell when it finishes.
2. Put the two files `Inspect-County-Drive.bat` and `inspect_drive.py` (from
   `platform/deeds/` in the repository) together in one folder, for example
   `Documents\county_drives\tools`.

## Each drive

1. **Plug it in and note its letter** (File Explorer shows it, for example `E:`). Do not open,
   rename or delete anything on it.
2. **Inspect it.** Double-click `Inspect-County-Drive.bat`, type the county (`Martin`) and the
   letter (`E`). It only reads the drive. It takes a few minutes for a thumb drive, longer for a
   multi-terabyte disk, and puts three files in a folder on your Desktop called
   `martin_drive_report`:
   - `martin_drive_report.txt`: what is on the drive in plain words: images and pages by
     decade, the index files and their columns, any viewer program, any damaged or empty files.
   - `martin_drive_report.json`: the same for the import.
   - `martin_sample_pack.zip`: the report, the first rows of every index file and a dozen
     sample images, under 20 MB. **Send this one over** (email or upload). The county's index
     reader is built from it.
3. **Back it up.** The last lines of the inspector's window print the copy command, for example:

   ```
   robocopy "E:\" "D:\county_drives\martin" /E /COPY:DAT /DCOPY:T /R:2 /W:2 /LOG:"D:\county_drives\martin_copy.log"
   ```

   Change `D:` to your backup disk and paste it into PowerShell or Command Prompt. Thumb drives
   fail, and a county will charge again to re-cut one. The copy is what everything after this
   reads from. Put the original stick away.
4. **Check it against the quote** (the report has the numbers): the years the county promised,
   the record types, and the cut-off date. Anything missing goes back to the clerk while the
   order is fresh.

## What happens next

- The sample pack shows which export the county uses. A profile for it
  (`platform/deeds/profiles/<county>.json`, see the README there) maps its files into the common
  deed tables with `platform/deeds/index_format.py`: documents (instrument, volume/page,
  recording date, document type and class, consideration, pages, image files), parties (grantor /
  grantee), legals (subdivision, lot, block, section, township, survey, abstract, acres) and
  cross-references, with a check report of anything that does not line up.
- The backup copy is imported into the deed store (`platform/deeds/import_drive.py`, see
  `platform/docs/deploy.md`, "County deed records"), and its images go to the OCR reader
  (`platform/docs/deed-ocr-plan.md`).

## Martin County (first drive, due about Oct 7–8, 2026)

Per Melissa Rios (Sept 23): one thumb drive, all records from sovereignty through August 2026,
documents and indexes plus district court minutes and probate minutes with their indexes;
$202.17; updates $20 each, weekly or monthly. The index format, the image format and any use
restrictions were never answered in writing, so the inspector's report is the first look.
