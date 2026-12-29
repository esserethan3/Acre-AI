# Texas data sources — what was actually verified

A record of which endpoints answer, what each dataset contains, and which routes
are dead ends, so none of it has to be rediscovered. Everything here was
established by running against the real services; where a claim is second-hand or
untested it says so in the line itself.

**Provenance.** The feature counts and schemas below were measured on the
operator's machine against `Texas GLO Project/data/` — that tree is not in this
repo (it is 20+ GB and carries raw owner names), so a fresh clone cannot re-derive
them. They are recorded here rather than left in chat scrollback, which is where
they previously lived. Measured between June and August 2026.

---

## 1. Endpoints

| Route | State | Notes |
|---|---|---|
| `api.tnris.org/api/v1/resources/?collection_id=0fa04328-872e-481c-b453-126a74777593` | **works** | The route to StratMap parcels. Returns 254 resources — one per county. No key. |
| `data.geographic.texas.gov/<collection>/resources/<file>.zip` | **dead** | Direct construction of the download URL returns 404, or 403 once the path is right. The portal is reCAPTCHA-walled; the API above hands out working URLs instead. |
| GLO ArcGIS **Services Directory** (HTML index) | **403** | Cannot browse the service list. |
| GLO ArcGIS **layer query** endpoints | **works** | Individual `…/MapServer/<n>/query` answers normally once you know the layer number. `maxRecordCount` is 2000; page with `resultOffset`. |
| `feature.geographic.texas.gov/…/stratmap_land_parcels_48_most_recent` | **advertised, refuses** | Lists Query as supported and rejects every query op. Map tiles only. Do not build a live connector against it — see [`free-parcel-data.md`](free-parcel-data.md). |
| Census TIGERweb `State_County/MapServer/13/query` | **works** | County boundaries, no key, public domain. The GENERALIZED service, for display. What `build_tx_map.py` uses. |
| Census TIGERweb `State_County/MapServer/1/query` | **works** | The same counties at full resolution — 605,010 vertices against layer 13's 18,384. Public domain, no key. What `build_county_bounds.py` uses, because containment cannot be tested against a cartographic generalization. |

**The 2000-row cap is silent.** An unpaged GLO pull returns exactly 1000 or 2000
features and looks complete. Four of the early downloads landed on exactly 1,000
features for that reason and were mistaken for whole layers; the later `agol_v2`
pull pages properly. A round number in a feature count is a symptom, not a
coincidence.

---

## 2. GLO layer inventory (`data/agol_v2`, 28 files, all EPSG:4326)

Counts as pulled. The historical layers are larger than the active ones, which is
the normal shape of a lease archive.

| Layer | Features | Size |
|---|---:|---:|
| GLO Well Inventory | 162,899 | 66.5 MB |
| Historical Oil & Gas Leases | 12,104 | 86.3 MB |
| Oil & Gas Units (active) | 9,240 | — |
| Oil & Gas Units (inactive) | 3,169 | — |
| Oil & Gas Leases (active) | 7,386 | 65.1 MB |
| PSF Uplands | 25,253 | — |
| PSF West Texas | 7,153 | — |
| Coastal Lease Points | 9,132 | 2.3 MB |
| Pooling Agreements | 5,849 | 24.0 MB |
| Historical Pooling Agreements | 3,174 | 19.6 MB |
| Historical Hard Mineral Leases | 422 | 3.8 MB |
| Hard Mineral Leases (active) | 148 | 0.5 MB |
| Communitized Leases | 31 | 0.1 MB |
| Groundwater Leases | 6 | — |
| Oil & Gas Development Agreements (ODA) | 4 | 0.1 MB |

Plus easements, non-mineral lease structures, carbon, and label layers.

**The well inventory is the biggest thing here by an order of magnitude** and the
least like the others: it is points, not lease polygons, and its identifying
fields are `tblWI_Lease`, `tblWI_Unit`, `tblWI_API`, `tblWI_RRC_DISTLEASE`. The
`tblWI_API` column is the RRC API number, which is the join key to production
data (§5). It classifies into the `wells` theme in `build_tx_map.py`.

**Oil & Gas lease schema** (the richest, and what `MINERAL_FIELDS` is tuned for):
`LEASE_NUMBER`, `SDE_LEASE_NUMBER`, `LEASE_STATUS`, `LEASE_STATUS_DATE`,
`EFFECTIVE_DATE`, `PRIMARY_TERM_END_DATE`, `PRIMARY_TERM_YEAR`, `BONUS_AMOUNT`,
`BONUS_AMOUNT_PER_ACRE`, `ORIGINAL_GROSS_ACRES`, `ORIGINAL_NET_ACRES`,
`CURRENT_GROSS_ACRES`, `CURRENT_NET_ACRES`, `LEASE_TYPE`, `ORIGINAL_LESSEE`,
`LESSOR`, `FIELD_NAME`, `ALAMO_LEASE_ID`, `VIEWID`.

There is no shared schema across the 28 layers — several have no `COUNTY` field at
all, so "which of these touch Grimes County" is a spatial question, not an
attribute filter.

> **A caveat worth keeping.** An earlier map in this line of work drew "mineral
> rights zones" that were **randomly generated GeoJSON**, not GLO data — the API
> integration was discussed but never landed, and the map looked entirely
> convincing. Everything in `agol_v2` is real; that earlier artifact was not. If a
> layer's provenance is not written down, assume it is the second kind.

---

## 3. StratMap parcels

**Statewide, as merged:** 13,342,667 parcels from 252 county ZIPs, 41 columns,
11.2 GB as GeoPackage / 5.9 GB as CSV. 253 of 254 counties downloaded (9.18 GB of
ZIPs); **Delta County (48119) failed** on repeated connection resets and a 403, and
the run was continued deliberately without it. `stratmap25-landparcels_48_lp.zip`
is the statewide index, contains no shapefile, and is correctly skipped.

**The 41 columns:** `Prop_ID`, `GEO_ID`, `OWNER_NAME`, `NAME_CARE`, `LEGAL_AREA`,
`LGL_AREA_U`, `GIS_AREA`, `GIS_AREA_U`, `LEGAL_DESC`, `STAT_LAND_`, `LOC_LAND_U`,
`LAND_VALUE`, `IMP_VALUE`, `MKT_VALUE`, `SITUS_ADDR`, `SITUS_NUM`, `SITUS_STRE`,
`SITUS_ST_1`, `SITUS_ST_2`, `SITUS_CITY`, `SITUS_STAT`, `SITUS_ZIP`, `MAIL_ADDR`,
`MAIL_LINE1`, `MAIL_LINE2`, `MAIL_CITY`, `MAIL_STAT`, `MAIL_ZIP`, `SOURCE`,
`DATE_ACQ`, `FIPS`, `COUNTY`, `TAX_YEAR`, `YEAR_BUILT`, `OBJECTID`, `OBJECTID_1`,
`source_zip`, `source_file`, `Shape_Leng`, `Shape_Area`, `geometry`.

**Measured fill rates** — this is the part that decides which field to trust:

| Column | Fill | |
|---|---:|---|
| `COUNTY`, `FIPS` | 100% | join keys |
| `MKT_VALUE`, `LAND_VALUE`, `GIS_AREA` | 100% | filled, not right: [`GIS_AREA` is in another unit than it says, or wreckage, in 33 counties of the 2026 files](free-parcel-data.md) |
| `SITUS_ADDR` | 99.2% | **use this for address** |
| `OWNER_NAME` | 97.0% | |
| `LEGAL_DESC` | 86.8% | |
| `GEO_ID` | 71.7% | **not a primary key — use `Prop_ID`** |
| `YEAR_BUILT` | 44.5% | improved parcels only |
| `SITUS_STRE` | 7.4% | effectively empty; the trap sitting next to `SITUS_ADDR` |

**Two parcel schemas exist downstream and both are live inputs.** A county sliced
straight out of the GeoPackage keeps the state's names above. A county that came
through an earlier six-column export carries `id, owner, acres, address, fips,
county` instead. This is not cosmetic: code that names only `GIS_AREA` cannot
match the second kind at all, and a minimum-acres filter written that way empties
the map instead of filtering it, with nothing logged to say why. `build_tx_map.py`
detects which spelling each county carries and records it in the manifest as
`acre_field` / `owner_field`; the viewer resolves by alias. Anything new that
reads parcels should do the same rather than pick one.

**Licence.** Parcel outputs carry raw owner names, inherit StratMap/TxGIO terms,
and are gitignored. See [`../../docs/data-licensing.md`](../../docs/data-licensing.md).

---

## 4. Environment walls

Hit more than once each. All of these are properties of the machine, not bugs.

- **GDAL has no wheels on Python 3.14.** `pip install fiona` fails on
  `A GDAL API version must be specified`; geopandas follows it down. `pyogrio`
  (0.13.0) works and is what carved the GeoPackage. `build_tx_map.py` and
  `tx_geom.py` are pure stdlib on purpose.
- **`pyogrio.list_layers()` returns a numpy array**, so `if not layers` raises
  `ValueError: truth value of an array with more than one element is ambiguous`.
  Use `len(layers) > 0`. This one bit twice.
- **A cp1252 console kills emoji in logging** (`UnicodeEncodeError`). Run
  `python -X utf8`, or set `PYTHONIOENCODING=utf-8`. Nothing here prints emoji.
- **PowerShell is not bash.** `&&` is not a statement separator, and `r"..."` is
  not a raw string — pasting Python paths into the shell produces
  `CommandNotFoundException` on a path that looks correct.
- **`file://` blocks `fetch`.** Double-clicking an HTML file gives a viewer that
  can load nothing. Serve it: `python3 -m http.server -d platform/app 8080`.
- **The basemap CDN can be unreachable**, and MapLibre's `load` event waits on it.
  See [`texas-map.md`](texas-map.md) — two separate rendering failures came from
  this and both are pinned by tests.

---

## 5. Railroad Commission — an unverified lead

The RRC publishes oil and gas **production**, which is the missing half of the
picture: GLO says a tract is leased, RRC says whether anything is coming out of
it. Not built, and none of the following has been run against the live service —
it is written down as a starting point, not as fact.

- Downloads: `rrc.texas.gov/resource-center/research/data-sets-available-for-download/`
- Bulk: anonymous FTP at `ftpe.rrc.texas.gov` — **untested**
- Expected fields: `API_NO`, `LEASE_NO`, `DISTRICT_NO`, `COUNTY_NO`, `OPERATOR_NO`,
  `OIL_BBL`, `GAS_MCF`, `WATER_BBL`, `PROD_DATE`
- Format is often DBF, encoding `latin-1`, files in the GB range, monthly updates,
  **2–3 month reporting lag** — so it is a trend signal, never a current one
- Districts 1–10 (with 7B/7C and 8A); the Hill Country counties this engine scores
  are not the productive ones, so this matters more for statewide coverage than
  for the current shortlist
- `API_NO` joins to `tblWI_API` in the GLO well inventory (§2)

Related roadmap item: privately severed minerals (county clerk), which is the
other thing a "no GLO lease" result fails to tell you.
