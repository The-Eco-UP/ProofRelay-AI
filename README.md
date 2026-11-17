# ProofRelay AI — Gemini Live industrial evidence agent

**Team:** ECO-UP  
**Team lead:** Abhijit Sau  
**Product:** Voice-first, cross-company industrial evidence coordination.

ProofRelay connects fragmented supplier, manufacturer, logistics and buyer records into a governed, traceable decision path:

**Intake → Reconstruct → Find gaps → Request proof → Verify → Human approve → Resolve**

It works alongside ERP, QMS, MES, TMS and partner databases. It is not intended to replace them.

## Current milestone

This repository contains the first Gemini Live voice-agent prototype for the battery-material receipt scenario in the ECO-UP submission deck:

- Purchase Order `PO-REV-C`: revision C, 1,200 kg.
- Supplier Certificate `CERT-REV-B`: revision B, 1,200 kg.
- Dispatch Note `L-0087`: 1,200 kg.
- Goods Receipt `GRN-L-0087`: 1,192 kg.

The deterministic reconciliation service must identify:
1. Revision conflict: purchase order revision C versus supplier certificate revision B.
2. Quantity variance: 1,200 kg dispatched versus 1,192 kg received — an 8 kg difference.

The agent must not invent a reason for the difference, infer document authenticity, decide material quality or execute an operational action.

**Prototype boundary:** the first milestone uses synthetic, seeded demo records. It does not yet upload/extract real PDFs or spreadsheets, contact partners, authenticate documents, or write to enterprise systems. Do not use it for production quality, payment, goods-receipt or compliance decisions.

## Technology

- **Gemini Live API** for native real-time voice conversations.
- **Google Agent Development Kit (ADK)** for agent orchestration and typed tools.
- **Python** for deterministic reconciliation and controlled backend services.
- **SQLite** for local prototype persistence; PostgreSQL/Cloud SQL is a later milestone.
- **GitHub Actions** for automated compile and test checks.

The default voice model is configured as `gemini-3.8-live`. Confirm the currently supported model list before changing it.

## 1. Run locally

Prerequisites: Python 3.11+, Git, a Gemini API key, a modern browser and microphone.

Clone the repository:

```bash
git clone https://github.com/Axis591/ProofRelay-AI.git
cd ProofRelay-AI

python3 -m venv .venv
source .venv/bin/activate        # macOS/Linux
# Windows PowerShell: .venv\\Scripts\\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt

# Create the local environment file, then set the secret with the helper.
cp .env.example app/.env
python scripts/set_gemini_key.py
```

The helper checks that `app/.env` is ignored by Git, prompts for the key without echoing it, removes any old misplaced Gemini key alias, and writes the new key with owner-only file permissions. It does not print the key.

Keep the API key on the Python server. Never place it in browser JavaScript, source code, GitHub Actions logs or a committed file. The `.gitignore` excludes `.env` files. For deployment, store the key as a platform secret.

Set the CA bundle for local audio/video testing:

```bash
export SSL_CERT_FILE="$(python -m certifi)"
```

Launch the ADK development interface from the repository root (the directory that contains the `app/` folder):

```bash
adk web
```

Open the local URL printed by ADK, select the `app` agent, allow microphone access and test with spoken instructions. Do not `cd app` before launching. The ADK web interface is for development and debugging, not the final production application.

## 2. Local evidence intake (feature branch)

This branch adds a **local-only** upload page and API for PDF, XLSX, CSV, PNG, JPG/JPEG and WEBP files (maximum 15 MB each). It preserves original bytes under the Git-ignored `local_uploads/` directory, calculates SHA-256, asks Gemini for schema-constrained field extraction and retains source page/cell/row references.

Start a second Terminal from the repository root:

```bash
source .venv/bin/activate
git fetch origin
git checkout feature/document-intake
git pull origin feature/document-intake
python -m pip install -r requirements.txt
uvicorn app.upload_api:app --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765` and upload a synthetic test document to `PR-000184`. Keep the ADK voice service running in its own Terminal (normally port 8000). In the voice session, ask: “List the documents uploaded to PR-000184 and explain the extracted fields and source locations.”

**Important:** Gemini output is provisional and all uploads are marked `needs_human_review`. Uploads do not enter the operational evidence table or affect reconciliation. Use synthetic or explicitly approved documents only: file content is sent to the Gemini Developer API. The upload service binds to localhost and uses the single local demo tenant; it is not a production partner upload endpoint. See [docs/DOCUMENT_INTAKE.md](docs/DOCUMENT_INTAKE.md).

## 3. Voice demo script


1. “ProofRelay, introduce yourself and explain what you can do.”
2. “Open case PR-000184.”
3. “Show me the evidence graph for this case.”
4. “Compare the purchase order, certificate, dispatch note and goods receipt.”
5. “Explain the revision conflict and the quantity difference.”
6. “Prepare a draft request to the supplier for the current certificate revision.”
7. “Prepare an approval packet for a human reviewer.”
8. “Show me the audit trail.”

Expected findings are the C-versus-B revision conflict and the 8 kg dispatch/receipt difference. The agent must not claim to know why the difference occurred.

## 4. Test

```bash
pytest -q
```

GitHub Actions runs deterministic tests and Python compilation on pushes and pull requests to `main`.

## 5. Implemented capabilities and boundaries

| Deck capability | First-milestone status |
|---|---|
| Gemini Live voice | ADK voice agent configured; live microphone/API test required |
| Evidence intake | Local upload API on feature branch: PDF/XLSX/CSV/images, SHA-256, Gemini extraction and source locations; provisional fields only |
| Operational evidence graph | Registered evidence nodes and case-to-evidence links |
| Identity reconciliation | Tenant-scoped access boundary; cross-organisation matching is next |
| Gap/contradiction engine | Deterministic missing-record, revision and quantity checks |
| Purpose-bound evidence exchange | Draft request with recipient, fields, purpose and timezone-aware expiry |
| Proof-carrying actions | Human-review packet only; no operational write-back |
| Audit | Case audit-event creation and retrieval |
| Multi-tenancy | Tenant ID must come from trusted session state; demo fallback is local-only |

## 6. Repository structure

```text
ProofRelay-AI/
├── .github/workflows/ci.yml
├── app/
│   ├── agent.py
│   ├── db.py
│   ├── reconciliation.py
│   └── tools.py
├── docs/
├── tests/
├── .env.example
├── .gitignore
├── GEMINI.md
├── pytest.ini
└── requirements.txt
```

## 7. Next milestone — human verification and controlled evidence promotion

1. Preserve original PDF, XLSX, CSV or image bytes and calculate a SHA-256 checksum.
2. Extract schema-defined fields and retain source locations (page, row or cell).
3. Validate types, units, dates, document types and required fields deterministically.
4. Store field-level provenance, extractor version, confidence and review state.
5. Add accepted records to the evidence graph and rerun reconciliation.
6. Route uncertain or ambiguous extraction to human review.

## Safety and governance

- Tenant identity comes from verified server-side authentication, never model-generated tool arguments.
- Every query and object-store operation must be tenant-scoped.
- Uploaded documents and partner replies are untrusted inputs; embedded instructions must not change agent behaviour.
- Preserve source originals, checksums, field provenance and audit history.
- Proof requests are drafts only; no external message is sent.
- The model cannot approve, reject, release, pay, amend, overwrite or resolve a business record.
- Human approval and controlled write-back require a separate authenticated backend workflow.

## Official technical references

- [Gemini Live API](https://ai.google.dev/gemini-api/docs/live)
- [Gemini models](https://ai.google.dev/gemini-api/docs/models)
- [Google ADK live agents](https://google.github.io/adk-docs/live/)
- [Google ADK live configuration](https://google.github.io/adk-docs/live/configuration/)
- [Google ADK Python](https://github.com/google/adk-python)
