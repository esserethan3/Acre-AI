# Data sources and how each is reached

Each record, where it comes from, how it is reached, and its state here:

- **Well locations, depths, perforations, casing, formation tops, elevations, filing dates.** RRC Full Wellbore file
  (dbf900): bulk download, held; built into `data/oil/wells`. State: held.
- **Production, monthly, by lease and gas well.** RRC Production Data Query dump: bulk download, held raw (3.7 GB);
  summaries in the store; an area's months extracted by `prodmonthly.py` into `data/subsurface/production`
  (numbers only). State: in use.
- **Horizontal drilling permits.** RRC DAF318: bulk download; in the store. State: in use.
- **Injection and disposal wells.** RRC-UIC well locations and H-10 injection monitoring (the state's open data
  portal), built by `platform/bulk/build_uic.py` into `data/water/uic_wells.json.gz`: permits, intervals, rates,
  pressures and twelve months of reports, with no name. Read round a property by `uic.py`. State: in use.
- **Protection depths and surface shoes.** The Commission's Full Wellbore file (the WBFRESH letters, each bore's
  latest W-3 and H-15), built by `platform/bulk/build_protection_depths.py` into
  `data/water/protection_depths.json.gz`, and RRC-Wellbore Casing, built by `build_surface_casing.py` into
  `data/water/surface_casing.json.gz` (wells completed since 2014, its own pick of the surface string); read by the
  ETL readers `protectiondepths.py` and `surfacecasing.py`, and set side by side at each well of a scene by
  `protection.py`. State: in use.
- **Bottom-hole spots.** RRC open data (Well Bottom Location): `data/water/rrc_wellbores.json.gz`; in the store.
  State: in use.
- **Completion water, proppant, TVD.** FracFocus registry download: bulk; in the store. State: in use.
- **Where completion water came from.** FracFocus 4.0's water-source tables, in the registry download as held in
  `data/water/fracfocus_tx.json.gz`: each category in FracFocus's own words with its percent of the job's water.
  Read by `sources.py`, and by `operators.py` for each number's bores. State: in use.
- **Oilfield supply wells, disposal reported through TexNet, wastewater outfalls and their reported discharge,
  produced-water discharge applications, University Lands' charges.** The stores the parcel site lines read
  (`oilfield_supply_wells.json.gz`, `texnet_injection.json.gz`, `outfalls.json`, `dmr_flows.json`,
  `produced_water_permits.json`, `university_lands_water.json`, all in `data/water`), through their ETL readers and
  by number only. State: in use.
- **Drawn horizontal and directional lines, surface locations with API, survey polygons.** RRC public map service:
  GET under robots.txt, an area at a time (`rrcgis.py`); `data/subsurface/rrcgis`. State: in use.
- **Appraisal parcel outlines.** TxGIO StratMap (identify): the portal's own route when a site page opens; cache not
  in git. State: none cached here.
- **Drilling permit details (W-1).** RRC `webapps2` EWA query: the records desk, one at a time with a pause. State:
  linked.
- **Completion packets: W-2, G-1, directional surveys, plats.** RRC `webapps.rrc.texas.gov`: **robots.txt bars
  automated retrieval**; a person opens them. State: linked only.
- **P-16 acreage designations.** The same completion site: read by a person for the dossier; acres only kept. State:
  acres in use.
- **W-12 inclination reports, P-12 pooling.** Completion and permit filings: not structured; behind the same site.
  State: not held.
- **Field rules.** RRC field rules lookup: not structured here. State: not held.
- **Plugging (W-3).** RRC open data, in the store: held. State: in use.
- **Underground injection (H-1, H-10).** RRC: H-15 status in the store; disposal wells in
  `data/water/disposal_wells.json`. State: partly.
- **Water wells, depths, screens, levels, tests.** TWDB Submitted Drillers Reports: bulk download, held. State: in
  use.
- **Aquifer tops.** TWDB's BRACS GIS release of 2026-10-28 (stratigraphic picks at wells whose logs TWDB read), held
  in `data/water/bracs_geology.json` by the water work and read through `platform/etl/aquifergeology.py`; interpolated
  round a scene by `aquifers.py`. No owner or remark is held. State: in use.
- **Water levels and water quality at water wells.** TWDB's Groundwater Database, Full GWDB Database Download
  (nightly; the zip of 2026-12-12, parsed by `platform/bulk/build_gwdb.py` into tables held on this machine and
  git-ignored), cut round a place into `data/subsurface/groundwater/NAME.json.gz` by `groundwater.py`, with the zip's
  hash and dates. The owner, the driller, other well numbers and the remarks are not kept. TWDB's disclaimer travels
  with it: most well locations are not verified by state staff. State: in use.
- **Groundwater district boundaries.** TCEQ's layer of the groundwater conservation districts (its map service's
  Public/GCDs, read 2026-11-06 by the water work into `data/overlays/gcd.geojson`, never simplified; the newest
  boundary change on it is of 2025-12-17). Read by `districts.py`; the lines are thinned by 50 ft for drawing only.
  State: in use.
- **Pipelines.** The Commission's public map service (RRC_Public_Viewer_Srvs), layer 13, Pipelines, read by
  `pipelines.py` on 2026-12-20 for a box three miles each way from Section 70's centre, under robots.txt, one request
  at a time: 340 lines, 301 in service and 39 abandoned. Asked for: commodity, diameter, system type, status,
  interstate, the T-4 permit and its miles, the P-5 number and the county code; never the operator's name, its
  telephone, or a system's or subsystem's name. A commodity, system type or status is kept only where every word of
  it is a known one. Held in `data/subsurface/pipelines/NAME.json.gz`. The layer holds the lines the Commission
  permits, at map scale; water lines are not on it. State: in use.
- **County research for the tract.** The Martin dossier: `data/records/martin` (read only), through
  `platform/integration`. State: in use.

Prefer the structured bulk files; read a document only where no structured source exists; never read what a site's
robots.txt or terms bar; never retry a 403 or 407. Every map-service read records its address, layers, box and time.
OCR of scanned documents is not used in this work: installing an OCR engine was declined, so a scanned survey or
plat is a document a person reads.
