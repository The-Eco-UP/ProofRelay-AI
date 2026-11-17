# ProofRelay deck → implementation map

This file keeps engineering decisions aligned to the 12-page ECO-UP submission deck.

| Deck page | Product requirement | Implementation / planned milestone |
|---|---|---|
| 1 | ECO-UP; industrial evidence fragmentation problem | Product identity and scope in README and agent instructions |
| 2 | ProofRelay resolves fragmented records into a verified, auditable decision path; battery-material demo | Seeded `PR-000184` case; deterministic gap output; no unsupported claim of authenticity |
| 3 | Work alongside ERP/QMS; do not replace partner databases; cross-company evidence layer | Connector-first architecture; tenant-scoped case and evidence tools |
| 4 | Six capabilities: intake, evidence graph, identity reconciliation, gap engine, purpose-bound exchange, proof-carrying actions | All six defined as service boundaries; voice tools implement graph, rules, draft request and human-review packet; feature branch adds local PDF/XLSX/CSV/image intake, Gemini structured extraction, SHA-256 and source locators; human verification and cross-organisation identity remain next |
| 5 | Seven-step workflow and exception path | Agent instructions enforce intake → reconstruct → find gaps → request proof → verify → prepare approval → human-controlled resolve; uncertainty stops automation |
| 6 | Cases, Evidence Graph, Partner Requests, Approvals, Audit Trail UI | First milestone exposes voice tools for Cases, Evidence Graph, Partner Requests (draft only), Approvals (packet only) and Audit Trail; dedicated UI is later |
| 7 | Internal users, partner users, voice/web/API experience, Gemini + ADK, ingestion/graph/gap/exchange, supplier/manufacturer/logistics/standards | Target architecture document; partner portal, API and source-system adapters remain staged |
| 8 | Gemini Live API + Gen AI SDK; ADK; PostgreSQL/object store; document parsing; REST/GS1; OIDC/RBAC; Cloud Run/Secret Manager/logs | Gemini Live + ADK voice app and local FastAPI upload service; SQLite and local upload storage for prototype; Cloud SQL, Cloud Storage, production identity, malware scanning and system integrations remain later |
| 9 | Separate live voice, reasoning/tools, enterprise governance; Listen → Interpret → Retrieve → Reconcile → Request → Approve → Write + audit | Voice model uses tools; backend performs deterministic reconciliation; writes are draft-only pending human-authorised workflow |
| 10 | Prototype budget ₹85,000–₹1,30,000 | Retained as an indicative estimate from the submitted deck, not a verified quote |
| 11 | Evaluation across 3 simulated organisations and 100 seeded cases; target success metrics; no autonomous release | Acceptance targets become an evaluation plan, not achieved claims; CI currently checks the first demo rules only |
| 12 | Closing / event branding | No runtime requirement |

## Exact first-demo scenario

- Case: `PR-000184` — Battery Material Receipt.
- Purchase Order: `PO-REV-C`, revision C, 1,200 kg.
- Supplier Certificate: `CERT-REV-B`, revision B, 1,200 kg.
- Dispatch Note: `L-0087`, 1,200 kg.
- Goods Receipt: `GRN-L-0087`, 1,192 kg.

Expected output: revision conflict (C vs B) and 8 kg quantity difference (1,200 kg dispatched versus 1,192 kg received). The agent reports only deterministic findings. It does not infer cause, authenticity, quality acceptance or contractual outcome.

## Exception route is mandatory

Automation must stop and request an authorised human reviewer when identity is ambiguous, evidence is contradictory, a required record is missing, a partner does not respond, or the requested action is not covered by a permission-checked backend tool.
