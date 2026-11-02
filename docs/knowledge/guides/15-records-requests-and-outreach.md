# Records requests and outreach: every program, and the rules for contacting anyone

Much of what decides a Texas land deal is held by an office and not published: a county's adopted subdivision order, a
clerk's recording index, an appraisal district's roll export, a collector's delinquent roll, a groundwater district's
permit register, a utility's capacity. Acre AI's approach: **read everything that is published first**, and prepare a
precise, quote-first Public Information Act (PIA) letter only where a record is established to be unpublished. Every
letter asks for an itemised estimate before any charge over $40 (Gov't Code 552.2615). Sources: the dispatch manifests
under `records_requests/`, `records_requests/deeds/EMAIL_RULES.md`, `platform/docs/ordinance-requests.md`,
`water-coverage.md` §2, `TAX_DELINQUENCY_ARCHITECTURE.md`, `reclaimed-water-request.md`, `docs/operator-actions.md`.

## The programs

| Program | Prepared by | Where | State |
|---|---|---|---|
| **County clerk bulk real-property records** (index + images, the "backfile", and update pricing) | `platform/etl/deeds_clerk.py --requests`, `clerk_contacts.py` | `records_requests/deeds/` (one `<county>_recording_index_request.txt` per county, trackers, call logs, price sheets, forms) | **Sent** by email in late September 2026 (`clerk_emails_sent_2026-09-25.csv`, resends 2026-09-27, phone follow-ups 2026-10-01 to 10-05); replies in `clerk_replies_tracker.csv`. **Quoting phase.** Stage counts and every quote: `31-clerk-records-campaign.md` |
| **Tax delinquency rolls** | `platform/delinquency/requests_gen.py`, `requests_manifest.py` | `records_requests/<county>_delinquent_tax_roll_request.txt` (238 letters) and two CAD account-crosswalk requests (Denton, Kendall) | Manifest 2026-09-14: quote_first 215, fee_quoted 2, no_recipient 15, overtaken 1, needs_more_research 5, do_not_request_yet 2, **sent 0** |
| **Appraisal roll exports** | `platform/etl/taxroll_requests.py` | `records_requests/taxroll/` | Manifest 2026-09-15: READY_TO_SEND 112 districts (3.3 M parcels), NEEDS_MORE_RESEARCH 11; **nothing sent** |
| **Groundwater district permit registers and reported production** | `platform/bulk/prepare_district_requests.py` (template `district_permit_register_request_TEMPLATE.txt`) | `records_requests/water/districts/` (65 letters) | Manifest 2026-09-22: 64 template letters + 1 hand-written (Kinney County GCD's monitor-well levels and rain gauges), **0 sent** |
| **State water agencies** | by hand | `records_requests/water/` | TCEQ SDWIS facility capacity, TCEQ water utility database, PUCT CCN↔PWS identifiers (replacing a withdrawn TCEQ crosswalk letter); reclaimed-water (Ch. 210) authorisations prepared as a document with its import path built; **0 sent** |
| **District production fees** | `platform/bulk/district_fee_requests.py` | `data/water/district_fee_requests.json` | what still has to be asked, with the evidence that it has to be asked; prepared, awaiting a person |
| **County ordinances** (OSSF order, ch. 232 subdivision regulations) | `platform/bulk/ordinance_requests.py` | `platform/docs/ordinance-requests.md` (37 counties with 100+ value leads), `.eml` drafts to `contacts/outbox/` | **Drafted, not sent**; plus the one-office route: a single request to TCEQ's Central File Room for every authorized agent's approved OSSF order |
| **Utility capacity and will-serve** | the portal's verification workflow (`platform/portal/verify.py`) and research agent | per site | Letters written from a site's facts and tracked draft → requested → received → verified |

## Rules that never change

**From `records_requests/deeds/EMAIL_RULES.md`** (set by Ethan Esser, Seven Arrows Investments; applies to every email to
a Texas county clerk, vendor or records office — read the full file, `ref-clerk-email-rules.md`):
- **Current phase: quoting only** (as of 2026-10-05). All we need is prices and requirements. No orders, no accepted
  charges, no payment commitments unless Ethan explicitly says so.
- **Counties that have already sent a quote get no more emails.** Only counties without a quote get follow-ups, and only
  when Ethan approves the batch.
- **No redundancy**: read the whole Gmail thread and any other threads with that county, the tracker and the call logs
  first; never re-ask a question already answered (even partly); never resend the original request to anyone who has
  replied in any form ("received", "working on it", "sent to vendor"); never email the same county twice about the same
  thing; a follow-up to a county that acknowledged is a short check-in referring to their reply; use the contact, form,
  portal or vendor the county gave; **when unsure, ask Ethan instead of sending**.
- **Sending**: everything is a draft until Ethan reviews it and says to send. Do not submit external forms or portals
  without his review. Record every draft, send and reply in `clerk_replies_tracker.csv`.

**Across every program**:
- Nothing is sent, no fee accepted, no data bought and no feed licensed without a person's decision (Ethan's).
- A county or office whose website refuses Acre's automated access is a network problem on Acre's side, not proof the
  record is unpublished — those go to DO_NOT_REQUEST_YET, never straight to a letter.
- Bot challenges, captchas and login walls are never bypassed; robots rules and vendor terms are honoured (the clerk
  registry records each vendor's robots rule).
- The no-paid-API constraint stands: no purchased records, paid OCR or model APIs, or uploads of delivered archives to a
  new service without separate authorization.
- Contact details in the repository are public office contacts as the offices publish them; private people's contact
  data (skip-trace output, the CRM's contacts) stays in gitignored files or the workspace database.

## Where the tracking lives

| Program | Tracker |
|---|---|
| Clerk records | `records_requests/deeds/clerk_replies_tracker.csv`, `call_log_*.csv`, `data/deeds/clerks_verified.yaml` |
| Tax rolls | `data/taxroll/roll_requests.csv` |
| Delinquency | `data/tax_delinquency/records_requests.csv` (fee estimate, date sent, response due — ten business days as a reminder, not a legal deadline — response received, responsive records, appeal needed) |
| Water | `data/water/district_request_queue.json` |
| Ordinances | the research ledger `cad_local/.research_blocked.json`; `contacts/ordinance_sent.json` once anything is sent |
| The person-only steps from the corridor work (the Blanco call, the HTGCD re-verify, the Travis interpretation, the broker calibration packet; written 2026-08-26) | `docs/operator-actions.md` |
