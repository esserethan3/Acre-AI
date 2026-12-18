# Blockers

Everything that stops a feature, why, and what would unblock it. Updated 2026-12-18.

- **B1 · No PostGIS server or psycopg here.** Renovo cannot run; its reads are untested here. Unblocks with a
  machine with PostGIS and the database. *Blocked.*
- **B2 · Renovo schema 046 and 058 not imported.** Ranking, availability and legal leads fail. Unblocks with the two
  files, or rewrites of what needs them. *Blocked.*
- **B3 · Renovo `scripts/` and `ocr_pre1993/` not imported.** Statewide and lateral loaders cannot run. Unblocks
  with the two folders. *Requires additional data.*
- **B4 · Renovo's database not held (25–31 GB).** No tract, production or title data from Renovo. Unblocks with a
  dump, or a rebuild from its loaders. *Requires additional data.*
- **B5 · No tract outline cached here.** The boundary is shown as a point; the outline is drawn wherever the
  portal has cached it (the reader is built and tested). *Requires additional data.*
- **B6 · The statewide parcel index is not held.** No statewide search or scale test. Unblocks with the licensed
  index. *Requires additional data.*
- **B7 · One research dossier.** For the pilot, 24 tracts open as account properties without one; a
  dossier for each would still add a register, located instruments and a review. *In progress.*
- **B8 · The archive's licence for customers is unknown.** Document access stays with the team. Unblocks with
  Ethan's decision. *Requires external authorization.*
- **B9 · Renovo serves personal data without a sign-in.** It cannot be exposed. Unblocks with authentication in
  Renovo. *Requires external authorization.*
- **B10 · No OCR engine (its install was declined).** Unread volumes stay unread. Not pursued, as the install was
  declined. *Blocked.*
- **B11 · Agency hosts on hold, some refused.** Live layers are not fetched here. Unblocks with the network rules.
  *Blocked.*
- **B12 · The archive builds its index on first use.** 98 s for the first document opened. Unblocks with a warm-up,
  or a held index. *In progress.*
- **B13 · Renovo's homepage source is not in the import.** The website component is built to embed
  ([EMBED.md](EMBED.md)); placing it on the homepage, and switching the preview on publicly, need the site's source
  and Ethan's authorization. *Requires external authorization.*
- **B14 · Live notifications need authorization.** Every notice stays in its workspace's outbox; the webhook
  provider is built and tested against a stand-in on this machine, and sends only when
  `ACRE_INTEGRATION_NOTIFY_LIVE` is on. Unblocks with the operator's authorization, an address and a signing key.
  *Requires external authorization.*

## Notes

- **B1–B4.** The adapter is built and tested against a stand-in server; every workspace says
  `renovo: not_configured` until a real Renovo is reachable. Nothing is claimed about Renovo's answers.
- **B5.** The portal fetches outlines per site from TxGIO; this machine's network rules do not allow that
  fetch, so the safe interface is to read the outline cache when it exists.
- **B7.** A dossier for each pilot tract would still add a register, located instruments and a review; the
  account properties say so on their Title tab.
- **B12.** The portal's document archive builds its text index on first use after a start. It is the existing
  records desk's behaviour, not the integration's; a warm-up at start-up would change portal behaviour, so it is
  left for a change of its own.
