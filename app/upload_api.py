"""Local-only FastAPI service for ProofRelay evidence intake.

Run with: uvicorn app.upload_api:app --host 127.0.0.1 --port 8765
This is a demo upload service, not a production multi-tenant endpoint.
"""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

load_dotenv(Path(__file__).resolve().parent / ".env")

from app import db
from app.document_intake import (
    MAX_UPLOAD_BYTES,
    MIME_BY_EXTENSION,
    extract_document_with_gemini,
    validate_file_signature,
    validation_issues,
)
from app.intake_page import UPLOAD_PAGE
from app.review_page import REVIEW_PAGE

app = FastAPI(
    title="ProofRelay Evidence Intake",
    version="0.2.0",
    description="Local prototype upload and Gemini extraction API; not for production data.",
)

class FieldReviewRequest(BaseModel):
    decision_status: Literal["accepted", "corrected", "rejected"]
    reviewed_value: str | None = Field(default=None, max_length=2000)
    reviewer_label: str = Field(min_length=2, max_length=80)
    rationale: str = Field(min_length=5, max_length=1000)


CASE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
ALLOWED_DECLARED_TYPES = {
    "unknown", "purchase_order", "supplier_certificate", "dispatch_note", "goods_receipt", "other"
}


def _demo_tenant_for_request(request: Request) -> str:
    if os.getenv("DEMO_MODE", "false").lower() != "true":
        raise HTTPException(
            status_code=503,
            detail="Production identity integration is not enabled. Local demo mode is required.",
        )
    if request.client is None or request.client.host not in {"127.0.0.1", "::1", "testclient"}:
        raise HTTPException(status_code=403, detail="This prototype accepts local requests only.")
    return db.DEMO_TENANT


def _upload_root() -> Path:
    root = Path(os.getenv("PROOFRELAY_UPLOAD_DIR", "./local_uploads")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


@app.get("/", response_class=HTMLResponse)
async def upload_home(request: Request) -> HTMLResponse:
    _demo_tenant_for_request(request)
    return HTMLResponse(UPLOAD_PAGE)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "ProofRelay local document intake"}


@app.get("/cases/{case_id}/documents")
async def list_documents(case_id: str, request: Request) -> dict:
    tenant_id = _demo_tenant_for_request(request)
    if not CASE_ID_PATTERN.fullmatch(case_id):
        raise HTTPException(status_code=400, detail="Invalid case ID.")
    if not db.get_case(tenant_id, case_id):
        raise HTTPException(status_code=404, detail="Case not found.")
    return {"case_id": case_id, "documents": db.get_uploaded_documents(tenant_id, case_id)}


@app.post("/cases/{case_id}/documents", status_code=201)
async def upload_document(
    case_id: str,
    request: Request,
    file: Annotated[UploadFile, File(...)],
    document_type: Annotated[str, Form()] = "unknown",
) -> dict:
    tenant_id = _demo_tenant_for_request(request)
    if not CASE_ID_PATTERN.fullmatch(case_id):
        raise HTTPException(status_code=400, detail="Invalid case ID.")
    if document_type not in ALLOWED_DECLARED_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported document-type hint.")
    if not db.get_case(tenant_id, case_id):
        raise HTTPException(status_code=404, detail="Case not found.")

    original_filename = Path(file.filename or "uploaded_document").name[:180]
    suffix = Path(original_filename).suffix.lower()
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 15 MB upload limit.")
    try:
        mime_type = validate_file_signature(original_filename, data)
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    sha256 = hashlib.sha256(data).hexdigest()
    document_id = uuid.uuid4().hex
    destination_dir = _upload_root() / tenant_id / case_id
    destination_dir.mkdir(parents=True, exist_ok=True)
    storage_path = destination_dir / f"{document_id}{suffix}"
    storage_path.write_bytes(data)
    storage_path.chmod(0o600)

    extraction = None
    extraction_status = "failed"
    issues: list[str] = []
    safe_error = None
    try:
        extraction = await run_in_threadpool(
            extract_document_with_gemini,
            data,
            original_filename,
            mime_type,
            document_type,
        )
        issues = validation_issues(extraction, document_type)
        extraction_status = "extracted"
    except Exception as exc:
        # Preserve original bytes for human/manual review, but do not expose provider errors
        # or document contents to the browser.
        safe_error = type(exc).__name__
        issues = ["Gemini extraction did not complete; the original file has been preserved."]

    try:
        record, duplicate = db.create_uploaded_document(
            tenant_id=tenant_id,
            case_id=case_id,
            document_id=document_id,
            original_filename=original_filename,
            mime_type=mime_type,
            size_bytes=len(data),
            sha256=sha256,
            storage_path=str(storage_path),
            declared_document_type=document_type,
            extraction_status=extraction_status,
            extracted_document=extraction.model_dump(mode="json") if extraction else None,
            validation_issues=issues,
            actor="local-demo-user",
        )
    except Exception:
        storage_path.unlink(missing_ok=True)
        raise

    if duplicate:
        storage_path.unlink(missing_ok=True)
    response = {
        "case_id": case_id,
        "document": record,
        "duplicate_upload": duplicate,
        "review_status": record["review_status"],
        "review_url": f"/cases/{case_id}/documents/{record['document_id']}/review",
        "message": (
            "Original source preserved. Gemini fields are provisional and require human review."
            if extraction
            else "Original source preserved, but Gemini extraction failed. Review the original and retry later."
        ),
    }
    if safe_error:
        response["extraction_error_type"] = safe_error
    return response


@app.get("/cases/{case_id}/documents/{document_id}/review", response_class=HTMLResponse)
async def document_review_page(case_id: str, document_id: str, request: Request) -> HTMLResponse:
    tenant_id = _demo_tenant_for_request(request)
    if not CASE_ID_PATTERN.fullmatch(case_id):
        raise HTTPException(status_code=400, detail="Invalid case ID.")
    if not db.get_document_review(tenant_id, case_id, document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    return HTMLResponse(REVIEW_PAGE)


@app.get("/cases/{case_id}/documents/{document_id}/review-data")
async def document_review_data(case_id: str, document_id: str, request: Request) -> dict:
    tenant_id = _demo_tenant_for_request(request)
    result = db.get_document_review(tenant_id, case_id, document_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return result


@app.get("/cases/{case_id}/documents/{document_id}/review-events")
async def document_review_events(case_id: str, document_id: str, request: Request) -> list[dict]:
    tenant_id = _demo_tenant_for_request(request)
    if not db.get_document_review(tenant_id, case_id, document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    return db.get_document_review_events(tenant_id, case_id, document_id)


@app.put("/cases/{case_id}/documents/{document_id}/fields/{field_key}/review")
async def review_document_field(
    case_id: str,
    document_id: str,
    field_key: str,
    payload: FieldReviewRequest,
    request: Request,
) -> dict:
    tenant_id = _demo_tenant_for_request(request)
    if not CASE_ID_PATTERN.fullmatch(case_id):
        raise HTTPException(status_code=400, detail="Invalid case ID.")
    if not db.get_document_review(tenant_id, case_id, document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        return db.review_document_field(
            tenant_id=tenant_id,
            case_id=case_id,
            document_id=document_id,
            field_key=field_key,
            decision_status=payload.decision_status,
            reviewed_value=payload.reviewed_value,
            reviewer_label=payload.reviewer_label,
            rationale=payload.rationale,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/cases/{case_id}/documents/{document_id}/download")
async def download_original(case_id: str, document_id: str, request: Request):
    from fastapi.responses import FileResponse

    tenant_id = _demo_tenant_for_request(request)
    record = db.get_uploaded_document_record(tenant_id, case_id, document_id)
    if not record:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = Path(record["storage_path"]).resolve()
    root = _upload_root() / tenant_id / case_id
    if root.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Original source file is unavailable.")
    return FileResponse(path, media_type=record["mime_type"], filename=record["original_filename"])
