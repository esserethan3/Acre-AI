# Data integration standards

Design standards for how data flows into Acre-AI. Distilled from the planning
white papers ("Hermes" canon). These are **target standards** — the guardrails
to build toward as connectors and ETL grow, not all implemented yet.

The guiding principle from the canon is worth keeping front and center:

> No recommendation exists without evidence. No evidence exists without provenance.

Every value we store should be traceable to a source, a fetch time, and a
method — so a score can always be explained.

---

## 1. Failure handling

Connectors will fail (portals go down, PDFs corrupt, APIs change). Classify
failures so the system responds appropriately instead of silently losing data.

| Class | Example | Response |
|-------|---------|----------|
| Transient | Timeout, rate limit (429) | Retry with backoff (see below) |
| Permanent | Endpoint 404 / retired | Alert, disable connector |
| Data quality | Wrong field count, bad schema | Quarantine payload, alert |
| Auth | Expired key/token | Alert, pause connector |
| License | Source now requires a paid license | Flag for review, disable |
| Corruption | Checksum mismatch | Re-download; if persistent, alert |

**Retry policy:** attempt 1 after ~30s, attempt 2 after ~2m, attempt 3 after
~10m (exponential backoff + jitter). After that, move the payload to a
dead-letter queue rather than dropping it.

## 2. Conflict resolution

Different sources will disagree (ownership, value, boundary, status). Resolve
deterministically and keep an audit trail:

1. **Source trust tier** — higher-trust source wins.
2. **Recency** — if same tier, newest wins.
3. **Corroboration** — if still tied, the value with more supporting evidence.
4. **Manual review** — otherwise flag for a human; keep *both* values tagged.

Record every resolution (which sources, which values, method used, who/what
resolved it, when) so decisions are reviewable.

## 3. Data retention

Raw captures accumulate; define what's kept and for how long.

| Data class | Retention | Then |
|------------|-----------|------|
| Raw API/file captures | 90–180 days | Auto-delete or archive to cold storage |
| Normalized canonical records | Indefinite | Versioned, never hard-deleted |
| Evidence / lineage | Indefinite | Never deleted |
| Audit logs | 7 years | Archive |
| AI extraction results | 90 days | Keep the citation, drop the raw output |

Legal hold overrides deletion: freeze affected data on litigation / audit /
subpoena until released.

## 4. Data sensitivity & access

Property data includes owner names and financial records — classify and gate it.

| Class | Examples | Access |
|-------|----------|--------|
| Public | FEMA zones, Census, GIS basemaps | Anyone |
| Internal | Normalized parcels, scores | All users |
| Confidential | Owner names, tax records, deeds | Analyst+ |
| Restricted | PII (SSN, DOB), financial detail | Need-to-know |

Encrypt Confidential+ at rest and in transit; mask Restricted fields by default
(show last 4 of an ID, etc.); log access to Confidential+ data.

## 5. Multi-tenancy (if/when multiple clients)

Recommended model: **shared infrastructure, isolated data** — a schema (or
row-level-security boundary) per tenant in Postgres, prefixed storage paths,
per-tenant labels for cost tracking. Not needed for a single-team MVP; noted
here so the schema doesn't have to be retrofitted later.

## 6. Connector testing

Every connector should have tests for: auth success/failure, a normal fetch, an
empty response, a partial/malformed response, rate-limit handling, timeout
handling, and **idempotency** (fetching the same data twice doesn't duplicate
rows). Prefer testing against recorded sample payloads over hitting live APIs.

## 7. Source maturity model

Track how trustworthy each source's pipeline is; let it weight confidence.

| Stage | Meaning | Confidence weight |
|-------|---------|-------------------|
| 1 — Manual | Analyst downloads/uploads by hand | ×0.5 |
| 2 — Automated | Runs on a schedule, basic error handling | ×0.8 |
| 3 — Verified | + quality gates + conflict resolution | ×1.0 |
| 4 — Certified | + SLA + redundancy + audit-ready | ×1.2 |

## 8. Event schema

If/when the system becomes event-driven, every event should carry at least:
`event_id`, `event_type`, `source_id`, `timestamp`, `correlation_id` (to link
related events across the pipeline), a pointer + hash for any payload, an
`actor`, and a `status`. Consistent envelopes make the pipeline debuggable.

---

*These are aspirational standards captured from planning. Implement them
incrementally — the MVP needs, at most, sections 1 (basic retries), 2 (a simple
"newest-from-most-trusted-source wins" rule), and 6 (tests). The rest matter as
the system scales.*
