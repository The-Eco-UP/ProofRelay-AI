# ProofRelay architecture — aligned to the submission deck

## Product boundary

ProofRelay is a cross-company evidence coordination layer. It links authorised records across supplier, manufacturer, logistics and buyer systems without replacing ERP, QMS, MES, TMS or partner databases.

## Target architecture

```text
Internal users                         Partner users
      |                                      |
      +---------- Voice PWA / Web / API -----+
                         |
          Authentication + tenant policy
                         |
              Gemini Live API (voice)
                         |
               Google ADK orchestrator
                         |
   +---------------------+----------------------+
   |                     |                      |
Evidence intake    Evidence graph          Gap engine
(PDF/XLSX/CSV,     (entities, docs,        (missing fields,
 images, APIs)      revisions, links)       conflicts, variances)
   |                     |                      |
   +---------------------+----------------------+
                         |
        Purpose-bound partner evidence exchange
                         |
        Human approval + proof-carrying actions
                         |
          Controlled source-system write-back
                         |
             Append-only audit / provenance

Cloud SQL for PostgreSQL + private object storage
Cloud Run / Secret Manager / Cloud Logging & Trace
```

## Voice layer

- Gemini Live API supplies low-latency bidirectional speech-to-speech.
- Google ADK owns agent/tool/session orchestration and its development web client.
- The model's voice is configured through `SpeechConfig`; language behaviour must be tested with the selected Live model.
- The first milestone uses the ADK web client as a test interface. A dedicated responsive PWA/partner portal is not yet implemented.

## Capability boundaries

| Capability | Owning service | Voice model permissions |
|---|---|---|
| Evidence intake | File intake + extraction + schema validation | Explain intake and request missing information; extraction fields must be validated |
| Evidence graph | Relational/evidence graph service | Read graph and explain explicit links; no unsupported link creation |
| Identity resolution | Rules + candidate matching | Suggest candidate matches; ambiguous identities go to a person |
| Gap detection | Deterministic reconciliation | Read and explain backend gap results; no invented facts |
| Partner proof exchange | Authenticated outbox | Draft a purpose-bound request; no send in first prototype |
| Approval | Separate RBAC-protected review workflow | Prepare a packet; never approve/reject/release/pay |
| Write-back | Permission-checked connector service | Disabled until separate human approval and audit event |
| Audit | Append-only backend event writer | Read trail; never invent audit entries |

## First milestone

- One Gemini Live voice orchestrator.
- Six narrow tools: case overview, evidence graph, deterministic compare, draft proof request, approval packet and audit trail.
- SQLite local demo database seeded with `PR-000184`.
- Tenant ID and user ID come from trusted ADK session state; local-only fallback can be enabled with `DEMO_MODE=true`.
- No partner communications, external system integration or business write-back.

## Security model required before pilot

- OIDC/OAuth2 identity and role-based access control.
- Tenant identity injected by trusted authentication middleware. Never accept tenant identity from model tool arguments.
- Tenant predicate on every query and object-storage operation.
- Private source-file storage, SHA-256 checksum, immutable file version and field-level provenance.
- Purpose, requested fields, recipient and expiry on each partner evidence request.
- Explicit human approval identity, timestamp, role, rationale and source version.
- Secret Manager for credentials; never commit keys or upload them in browser code.
- Retention policy for audio, transcripts and documents; do not record Live audio unless explicitly needed and disclosed.
- Prompt-injection controls for uploaded documents, emails and partner replies.

## Production deployment target

Deploy a custom authenticated app/API and ADK agent on Google Cloud Run (or Google Agent Runtime where appropriate), connect Cloud SQL for PostgreSQL and Cloud Storage, and use Secret Manager plus Cloud Logging/Trace. Do not expose the ADK development UI as the production multi-tenant client.
