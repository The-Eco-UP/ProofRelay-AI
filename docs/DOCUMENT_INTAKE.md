# ProofRelay Milestone 2 — Evidence intake

## What this branch adds

- Local-only upload page and FastAPI endpoint.
- Accepted formats: PDF, XLSX, CSV, PNG, JPG/JPEG and WEBP.
- 15 MB per-file limit, basic file-signature checks, bounded PDF/sheet/CSV parsing.
- Original file preservation in `local_uploads/`, generated storage names, owner-only file permissions and SHA-256 checksums.
- Gemini structured extraction using a Pydantic schema and a separate extraction model (default `gemini-3.8-flash`).
- Field-level source locators: PDF page, spreadsheet sheet/cell, CSV row/column, or image region.
- Deterministic missing-field/declared-type checks.
- Tenant-scoped upload register and audit events.
- Duplicate-file detection by SHA-256 within the same tenant and case.
- ADK voice tool to list intake records and extracted provisional fields.

## Start both local services

Keep the existing ADK voice service running in one Terminal window. Open a second Terminal window and run:

```bash
cd ~/ProofRelay-AI-local
source .venv/bin/activate
git fetch origin
git checkout feature/document-intake
git pull origin feature/document-intake
python -m pip install -r requirements.txt
uvicorn app.upload_api:app --host 127.0.0.1 --port 8765
```

Open the upload page at:

`http://127.0.0.1:8765`

The ADK voice interface remains at the local URL started by `adk web` (normally `http://127.0.0.1:8000`).

Upload a test document to case `PR-000184`. Use the seeded values only for a synthetic test:
- PO-REV-C, revision C, 1,200 kg.
- CERT-REV-B, revision B, 1,200 kg.
- Dispatch note L-0087, 1,200 kg.
- Goods receipt GRN-L-0087, 1,192 kg.

## Retry after a temporary Gemini 5xx error\n\nIf an upload returns `extraction_status: failed` with `ServerError` / HTTP 503, the original file remains registered and preserved. Update to the latest branch containing model failover, restart the upload server, and upload the **same file again**. The primary extraction model is `gemini-3.8-flash`; on 500/502/503/504 it tries `gemini-3.5-flash-lite`. If the retry succeeds, the existing document record is updated rather than creating a second record. Review status stays `needs_human_review`.\n\nA 503 indicates temporary service unavailability/capacity, not a reason to keep changing API keys. If both models are unavailable, wait briefly and retry with exponential backoff; do not upload repeatedly in a rapid loop.\n\n## Voice test after upload

In the ADK voice session, say:

> ProofRelay, list the documents uploaded to case PR-000184. Tell me their extraction status and read the extracted fields with their source locations. Do not treat them as verified evidence.

The agent calls `list_case_intake_documents`. It must state that every Gemini-extracted field is provisional and requires human review.

## Data and safety boundaries

- **Local demo only:** the upload service accepts requests from loopback only and uses the single seeded demo tenant when `DEMO_MODE=true`.
- It does not accept a tenant ID from the browser or voice model.
- Production authentication, organisation membership, RBAC, rate limiting, malware scanning, Cloud Storage, data-retention enforcement and deployment controls are not implemented.
- Use synthetic or explicitly approved test documents only. File content is sent to the Gemini Developer API for extraction. Review applicable organisational data-handling requirements before sending commercial, personal or confidential documents.
- Original files are preserved locally; the application never overwrites the uploaded bytes.
- SHA-256 supports integrity comparison and duplicate detection; it does **not** prove authenticity or issuer identity.
- Gemini output is provisional. Every upload has `needs_human_review` status, even if no missing-field warning is found.
- Uploaded files are kept in `local_uploads/` and ignored by Git.
- Uploaded files do not enter the operational `evidence` table and do not affect the reconciliation engine. A later human-verification workflow must promote accepted fields explicitly.
- Scanned/mixed PDFs are passed to Gemini as PDF content when a page has no extractable text. If extraction fails, the original remains preserved for manual review.

## Extraction status

- `extracted`: Gemini returned schema-valid structured output. This is not acceptance.
- `failed`: source retained; Gemini extraction did not complete. The response reveals only the exception type, not document content.
- `needs_human_review`: all intake records, including successful extractions, await human review.

## Next increment

1. Authenticated review UI with side-by-side source document and extracted fields.
2. Field-level accept/correct/reject with reviewer identity, timestamp and rationale.
3. Only accepted fields can enter the evidence graph.
4. Extend extraction evaluation across multiple realistic document layouts and 100 seeded cases.


## Milestone 3 — Human verification console (feature branch)

After a successful upload, the JSON response contains `review_url`; open it to review the extracted fields. The page is also available at:

`/cases/{case_id}/documents/{document_id}/review`

The review console displays document metadata, a link to the preserved original, extracted values, source locators and model notes. For each field, a reviewer can:

- **Accept** the extracted raw value.
- **Correct** it by entering a replacement value.
- **Reject** it as unsupported or incorrect.

Every decision requires a reviewer label and a rationale. Decisions are stored in the current field state and an append-only review event table; they also produce case audit events. Field review remains separate from operational evidence.

Review statuses:
- `needs_human_review`: no decisions recorded yet.
- `review_in_progress`: at least one field is pending.
- `fields_reviewed_with_rejections`: all fields have a decision and at least one was rejected.
- `fields_reviewed_not_promoted`: all fields were accepted or corrected. This does not mean the document issuer/authenticity is verified.

**Prototype security limitation:** the review console is local-loopback-only. The reviewer label is self-entered and is not a verified login or electronic signature. Do not expose this endpoint to the internet or treat it as a production authorisation control.

**No automatic promotion:** even when all extracted fields have been accepted/corrected, they are not inserted into the operational evidence table. Controlled promotion with role-based authorisation and source provenance is the next milestone.
