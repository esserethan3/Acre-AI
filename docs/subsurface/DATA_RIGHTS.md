# Data rights and privacy rules

- **Names.** No operator, lease or well name, survey name (a grantee's), party to an instrument, landowner or
  person's name is stored, shown or exported by the subsurface module. The wells store keeps none (its builder's
  rule). The Martin dossier's Commission export holds operator and lease names, and its P-16 record lists leases by
  name: the module reads only identifiers, dates, depths and acres from them (`scene._p16`), and the suite proves no
  name from that export reaches a scene, the report or an export.
- **Numbers.** An operator's Commission number (P-5) and a lease number may be kept; neither is in the wells store
  yet, so operator screening is not offered and says why.
- **Titles.** A property's title is built from its numbers (section, block, abstract, county), never from a survey's
  name.
- **Public records.** The Railroad Commission's, TWDB's and FracFocus's records are public; FracFocus's trade names,
  suppliers and ingredient lists are not kept. The map-service reads are small, robots-checked and recorded.
- **Parcel outlines** stay in the portal's cache (`cad_local/outlines`), never in git, without owner fields.
- **Documents.** The Commission's completion packets are linked for a person to open; nothing here reads them, and
  no scanned page is read by OCR.
- **Shared views** carry the camera, layers and selection in the address; they open only for a signed-in user of a
  workspace on a plan with the module, so a shared link exposes nothing to anyone else.
- **Ownership.** A well under a tract is not an interest in it; footage under a tract is not a production
  allocation; nothing here is a title opinion.
