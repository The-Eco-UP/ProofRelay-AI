# ProofRelay implementation roadmap

## Stage 0 — Repository and voice foundation (current)

- Dedicated GitHub repository and pull-request workflow.
- Gemini Live speech-to-speech model behind Google ADK.
- Voice configuration, spoken workflow instructions and session tooling.
- Synthetic battery-material case `PR-000184`.
- Evidence graph view, deterministic revision/quantity checks, draft request, approval packet and audit read.
- Local SQLite only; no real partner data or outbound actions.

**Exit criteria:** user can speak with the assistant, interrupt it, complete the scripted case flow and receive the exact two seeded gaps. CI tests pass.

## Stage 1 — Evidence intake

- Upload PDF, XLSX, CSV, images and API payloads.
- Preserve original file bytes and calculate a SHA-256 checksum in private object storage.
- Parse digital PDF, Excel and CSV with format-specific parsers.
- Use Gemini structured extraction to return schema-defined fields and source locations; route scanned/layout-heavy files to OCR/Document AI as appropriate.
- Validate units, numeric formats, dates, document types and required fields deterministically.
- Save field-level provenance: source ID, page/row/cell, extractor/model version, confidence and review state.
- Human review for low confidence, missing critical values or ambiguous extraction.

**Exit criteria:** fixtures for PO, certificate, dispatch note and goods receipt can be ingested without overwriting originals; every accepted field can be traced to a source location.

## Stage 1B — Human verification and controlled evidence promotion\n\n- Side-by-side reviewer screen linking each extracted field to its source location.\n- Accept/correct/reject workflow with reviewer identity, role, timestamp and rationale.\n- Keep rejected/uncertain fields out of operational evidence.\n- Only accepted fields enter the evidence graph and deterministic reconciliation.\n\n**Exit criteria:** an audit-backed reviewer action promotes only accepted source-backed fields.\n\n## Stage 2 — Operational evidence graph and identity reconciliation

- PostgreSQL schema for organisations, parties, products/materials, orders, certificates, shipments, dispatches, receipts and evidence relationships.
- Stable organisation and entity identifiers; support GS1/EPCIS and standards mappings where applicable.
- Candidate matching with explicit confidence and reason codes.
- No automatic merge when identity is ambiguous.

**Exit criteria:** three simulated organisations can exchange a case without tenant leakage; ambiguous supplier, material or shipment IDs reliably go to review.

## Stage 3 — Purpose-bound evidence exchange

- Partner portal identity and scoped permissions.
- Proof-request outbox with recipient, named fields, purpose, expiry and case reference.
- Partner response upload, source attribution and replay protection.
- Email/webhook connectors as optional notification channels only after approval.

**Exit criteria:** request lifecycle is traceable; expired or out-of-scope access is rejected; no cross-tenant reads.

## Stage 4 — Verification and human approval

- Source verification integrations where available (issuer checks, signatures, certificates, API status).
- Independent rules for source provenance, revision, quantity/date checks and quality criteria.
- Review screen: evidence sources, values, gaps, confidence, uncertainty, recommended next step.
- Explicit reviewer identity, RBAC, reason code and second-person review for high-risk actions.
- Idempotent approval/write-back workflow with audit event.

**Exit criteria:** no autonomous consequential action; approved action is executed only by a separate permission-checked service.

## Stage 5 — Enterprise deployment

- Cloud Run or Google Agent Runtime deployment; Cloud SQL PostgreSQL; private Cloud Storage.
- OIDC/OAuth2, tenant isolation, RBAC, Secret Manager, quotas and rate limits.
- Cloud Logging/Trace/Monitoring and alerts.
- Data retention, audio/transcript privacy and deletion controls.
- Load, security, failover and recovery testing.

## Evaluation plan from the deck

The deck proposes three simulated organisations and 100 seeded cases. Treat its thresholds as targets to measure, not current results:

- Seeded-gap recall target: at least 95%.
- High-confidence match precision target: at least 95%.
- Approval coverage target: 100% of consequential actions.
- Autonomous release target: 0%.

Add cases for missing documents, multiple revisions, quantity/date differences, duplicate IDs, ambiguous suppliers, stale source records, no partner response, malformed files and prompt injection in document content. These targets are evaluation goals, not achieved results.
