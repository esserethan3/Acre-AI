# County index profiles

One JSON file per county tells `platform/deeds/index_format.py` where the county's index files
are on its drive and which column is which. A new county is a new profile, written from the
drive's sample pack (`inspect_drive.py`); no code changes.

```json
{
  "county": "Cass",
  "documents": {"file": "*DOCUMENT.TXT", "format": "delimited", "delimiter": "|", "header": false,
                "columns": ["instrument", "_", "recorded", "doc_type", "..."]},
  "grantors":  {"file": "...", "columns": ["instrument", "_", "seq", "last", "first"]},
  "grantees":  {"file": "...", "columns": ["..."]},
  "legals":    {"file": "...", "columns": ["..."], "kind_column": "kind", "by_kind": {"SURVEY": ["..."]}},
  "xrefs":     {"file": "...", "columns": ["instrument", "ref_volume", "ref_page", "_", "ref_instrument"]},
  "images":    {"extensions": [".tif"], "instrument_regex": "^(?P<instrument>\\d+)(?:_\\d{4})?$"}
}
```

- `file`: a glob matched against each file's path under the delivery (or its bare name), case-insensitive.
- `format`: `delimited` (with `delimiter`, `TAB` for tabs, and `encoding` if not UTF-8/cp1252),
  `fixed` (with `widths`: `[name, first column, last column]`, 1-based, as county layouts print
  them), `dbf`, or `xlsx` (with `sheet`, default 1).
- Columns are named by position (`columns`) or, when the file has a header row, renamed from the
  county's names (`rename`). `_` marks a column not used yet.
- Document columns: `instrument`, `book_type`, `volume`, `page`, `recorded`, `instrument_date`,
  `doc_type` (a code) or `doc_desc` (words), `remarks` (the clerk's free-text comment, where the
  index has one), `consideration`, `pages`. The code, the description, the remarks and the legal
  description feed the `water` facet (see `WATER_RULES` in `index_format.py`); the check report's
  `water_codes` lists the county's own codes that flagged so a profile author can confirm them.
- Parties come either as separate `grantors`/`grantees` sections or one `parties` section with a
  `role` column and a `role_map` (for example `{"OR": "grantor", "EE": "grantee"}`). Names are
  `name`, or `last` and `first`.
- Legals: `kind`, `subdivision`, `lot`, `block`, `section`, `township`, `survey`, `abstract`,
  `acres`, `text`. When a county's legal rows change layout by type, `kind_column` and `by_kind`
  give one column list per type. Whatever is only in `text` is parsed out of it.
- Images: by default an image file's name (minus `_0001`-style page suffixes) is its instrument
  number; `instrument_regex` (with a named group `instrument`) covers anything else.
