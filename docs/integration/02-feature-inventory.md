# 02 — Feature inventory

What each product does today, and whether it works on this machine. "Works here" means it was run, not that a
file exists. Statuses for the integrated features are in [FEATURE_MATRIX.md](FEATURE_MATRIX.md).

## Search and discovery

- **Acre** — plain-English project search (`criteria.py`: rule-based parse to SQL, the readiness funnel),
  personas (data center, residential, industrial), county and statewide screens. Works here only against the
  test fixtures: the statewide parcel index is not on this machine.
- **Renovo** — tract search by county and text (`/api/tracts`), owner search, ranking (v3 ranking returns an
  empty list without schema 046). Does not run here.
- **Integration** — property search by county, abstract, block, section or appraisal account over the
  properties researched in the county records (`/api/v1/integration/search`). Works here.

## Surface and development

- **Acre** — the site page: readiness and verdict, six components, gates, hazards, outline and pads, concept,
  encumbrances, aerial change, power, incentives, timeline, feasibility, budget and residual, price card.
  Floodplain, wetlands, slope and road frontage are read live per site.
- **Renovo** — CAD values and surface owners per tract; no development analysis.
- **Integration** — the Surface & Development tab: acreage reconciliation, requirement check, the overlays read
  at the tract's point, and a list of what is read live elsewhere.

## Water

- **Acre** — the Readiness Water component (district, aquifer, CCN, district rules and thresholds), the oilfield
  water lens (produced water, disposal, brackish), the district rules store and tables, the water records desk.
- **Renovo** — water wells (SDR and GWDB), permits, an injection and disposal reading from lease names.
- **Integration** — the Water Intelligence tab: the Readiness Water component at the tract's point, a demand
  sized in every unit with a stated peak and wells at a stated yield, and the oilfield lens marked
  `not_configured` until it is joined. Never a statement of availability, yield, right or permit.

## Minerals and production

- **Acre** — RRC wells, drilling permits and laterals per county (`data/oil/wells/*.json.gz`), the dossier's
  wells file, the oilfield dossier and lens.
- **Renovo** — wells with production (36 months from PDQ), permits and pads, laterals, HBP status, opportunity
  scores, lease terms and gaps, pay zones and depth. Needs its database.
- **Integration** — the Minerals & Production tab: the dossier's wells by API with positions, each well's
  placement by the Commission's map and by its permit (disagreements flagged), and Renovo's sections when a
  Renovo API is configured (name fields stripped).

## Ownership, title and documents

- **Acre** — the land records desk: index-book readings, document archive full text, citations between
  instruments, reconciliation of index entries to documents, research dossiers with a register and runsheet.
- **Renovo** — clerk instruments and parties, title chains, chain packages, lease-to-release links, legal leads.
- **Integration** — the Ownership tab (roll accounts with owners withheld) and the Title & Documents tab: the
  register as of its date and as of the later reconciliation, the lease-to-release relationship, unresolved
  citations, citations to other counties, index search limits, and links into the records desk.

## Assembly, financial, monitoring, reports

- **Acre** — parcel assembly over StratMap polygons (`assembly.py`, `/api/assemble`); budgets, residual land
  value, underwriting (IRR, NPV, sensitivity); saved searches, alerts, watches, digests and signed webhooks
  (`monitor.py`); memos, packets, PDFs, share links, CSV, GeoJSON, KML and XLSX exports.
- **Renovo** — chain package PDF, owner CSV export, a cart and credits.
- **Integration** — the Parcel Assembly and Infrastructure tabs say why they are unavailable here; Financial
  Analysis shows the roll's reported value and the assumptions a user must supply; Activity & Monitoring shows the
  records' dates; Reports exports Markdown, HTML, an instruments CSV without parties, and a places GeoJSON.
  Saving to a project and review decisions are stored per workspace.
