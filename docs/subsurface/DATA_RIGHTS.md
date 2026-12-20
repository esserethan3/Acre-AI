# Data rights and privacy rules

- **Names.** No operator, lease or well name, survey name (a grantee's), party to an instrument, landowner or
  person's name is stored, shown or exported by the subsurface module. The wells store keeps none (its builder's
  rule). The Martin dossier's Commission export holds operator and lease names, and its P-16 record lists leases by
  name: the module reads only identifiers, dates, depths and acres from them (`scene._p16`), and the suite proves no
  name from that export reaches a scene, the report or an export.
- **Numbers.** An operator's Commission number (P-5) and a lease number may be kept (Ethan's rule for this work),
  and are: the monthly production extract (`data/subsurface/production`) keeps lease keys and, by month, the P-5 and
  field numbers; the viewer shows them and groups by the P-5 number. The extract never splits a line's district,
  lease, operator or field name out of it, and drops the well-number column as it reads; the suite checks that no
  name from the dossier's export reaches the production figures. A person who wants a number's name looks it up in
  the Commission's organization query; nothing here does.
- **Tracts.** The tracts round a property are given by section, block and abstract number only (`api._tracts`,
  from the survey drawing the property's outline was read from); a survey's name is a grantee's and is never read.
  The inspector gives a bore's operator, lease and field by number and its surface tract by number, never a name.
- **Stories.** A story keeps views and the author's words, never a record: playing one reads every record again
  under the player's plan, and a story asked for from another workspace answers 404. Formation tops in a step are
  kept by the crosswalk's unit names, never as filed.
- **Injection wells.** The UIC store reads no operator, lease or field name, nor their numbers (its `not_read`);
  `uic.py` passes on numbers, permits, intervals and reported volumes only, and says a permit is not an injection.
- **Protection figures.** Neither store reads an operator, lease or field name; `protection.py` passes on depths,
  years, casing figures and plug depths by API number alone, and says with every answer that they are filed figures
  side by side, never a finding about a well.
- **Titles.** A property's title is built from its numbers (section, block, abstract, county), never from a survey's
  name. The county research's scope describes its search in prose that names the survey, its findings quote
  documents and its checks record who read them: the scene takes only their counts, and links the property workspace
  for the rest. The suite reads the survey's name from the dossier and checks it reaches no scene, report or export.
- **Public records.** The Railroad Commission's, TWDB's and FracFocus's records are public; FracFocus's trade names,
  suppliers and ingredient lists are not kept. The map-service reads are small, robots-checked and recorded.
- **Parcel outlines** stay in the portal's cache (`cad_local/outlines`), never in git, without owner fields.
- **Documents.** The Commission's completion packets are linked for a person to open; nothing here reads them, and
  no scanned page is read by OCR.
- **Uploaded surveys** belong to the workspace that uploaded them: they are kept in the portal's database
  (`subsurface_surveys`), never shared with another workspace, and record who uploaded and who decided by user id
  only, never a name. The uploader says where the survey came from; a survey used under a vendor's licence stays
  under that licence's terms, which is the uploader's to keep.
- **Activity articles** are drafts kept in the workspace's own table (`subsurface_articles`): built from the
  records by fixed sentences, operators as Commission numbers only, decided by an administrator (user ids only).
  Nothing publishes them: the brief keeps generated articles off any public site during development.
- **Water alerts** keep what the person states about their own supply (place, label, rate, notes) in the
  workspace's table (`subsurface_water_alerts`), with user ids only; nothing is sent from them.
- **Operators** are their six-digit Commission numbers everywhere: the statewide profiles read numbers, months and
  the bores' own figures from the held stores, and no operator, lease, field or well name is read, kept or returned;
  a filed formation name is read through the crosswalk into a unit and never kept as filed. A workspace's followed
  numbers stay in its own table (`subsurface_operator_watch`), with user ids only; nothing is sent from it.
- **Notices** are kept in the workspace's own table (`subsurface_notices`): a summary and the items (API numbers,
  lease and operator numbers, article ids) of what the records added. They leave the machine only through the
  portal's notice provider when the deployment sets one to send and switches it on, which needs the operator's
  authorization; by default nothing is sent.
- **Shared views** carry the camera, layers and selection in the address; they open only for a signed-in user of a
  workspace on a plan with the module, so a shared link exposes nothing to anyone else.
- **Ownership.** A well under a tract is not an interest in it; footage under a tract is not a production
  allocation; nothing here is a title opinion.
