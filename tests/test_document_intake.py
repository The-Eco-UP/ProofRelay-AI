from __future__ import annotations

import io
from pathlib import Path

import pytest
from openpyxl import Workbook

from app import db
from app.document_intake import (
    DocumentExtraction,
    extract_csv_cells,
    extract_xlsx_cells,
    validate_file_signature,
    validation_issues,
)


def test_csv_extraction_preserves_cell_locations():
    data = b"PO Number,Revision,Quantity\nPO-22,C,1200 kg\n"
    text = extract_csv_cells(data)
    assert "CSV!A2 = 'PO-22'" in text
    assert "CSV!B2 = 'C'" in text
    assert "CSV!C2 = '1200 kg'" in text


def test_xlsx_extraction_preserves_sheet_cell_locations():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "PurchaseOrder"
    sheet["A1"] = "PO Number"
    sheet["B1"] = "PO-22"
    sheet["A2"] = "Revision"
    sheet["B2"] = "C"
    output = io.BytesIO()
    workbook.save(output)
    text = extract_xlsx_cells(output.getvalue())
    assert "PurchaseOrder!B1 = 'PO-22'" in text
    assert "PurchaseOrder!B2 = 'C'" in text


def test_rejects_mismatched_pdf_signature():
    with pytest.raises(ValueError, match="not a PDF"):
        validate_file_signature("supplier.pdf", b"not really a pdf")


def test_accepts_pdf_signature():
    assert validate_file_signature("supplier.pdf", b"%PDF-1.7\n") == "application/pdf"


def test_csv_signature_path_checks_utf8():
    with pytest.raises(ValueError, match="UTF-8"):
        validate_file_signature("data.csv", b"\xff\xfe\xfa")


def test_extraction_flags_missing_fields_and_human_review():
    extraction = DocumentExtraction(
        document_type="purchase_order",
        document_reference="PO-22",
        revision=None,
        quantity_value=1200,
        quantity_unit="kg",
        fields=[],
    )
    issues = validation_issues(extraction, "purchase_order")
    assert any("revision" in issue for issue in issues)
    assert any("human verification" in issue for issue in issues)


def test_uploaded_document_is_tenant_scoped_and_deduplicated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "intake.sqlite"))
    db.init_db()
    kwargs = dict(
        tenant_id=db.DEMO_TENANT,
        case_id="PR-000184",
        document_id="doc-1",
        original_filename="po.csv",
        mime_type="text/csv",
        size_bytes=12,
        sha256="a" * 64,
        storage_path=str(tmp_path / "po.csv"),
        declared_document_type="purchase_order",
        extraction_status="extracted",
        extracted_document={"document_type": "purchase_order", "document_reference": "PO-22"},
        validation_issues=["Needs human check"],
        actor="test-user",
    )
    record, duplicate = db.create_uploaded_document(**kwargs)
    assert record["document_id"] == "doc-1"
    assert not duplicate

    duplicate_kwargs = dict(kwargs)
    duplicate_kwargs["document_id"] = "doc-2"
    duplicate_record, is_duplicate = db.create_uploaded_document(**duplicate_kwargs)
    assert is_duplicate
    assert duplicate_record["document_id"] == "doc-1"

    docs = db.get_uploaded_documents(db.DEMO_TENANT, "PR-000184")
    assert len(docs) == 1
    assert db.get_uploaded_documents("other-tenant", "PR-000184") == []
    assert db.get_uploaded_document_record("other-tenant", "PR-000184", "doc-1") is None


def test_uploaded_docs_do_not_enter_operational_evidence_until_review(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "intake.sqlite"))
    db.init_db()
    before = len(db.get_evidence(db.DEMO_TENANT, "PR-000184"))
    db.create_uploaded_document(
        tenant_id=db.DEMO_TENANT,
        case_id="PR-000184",
        document_id="doc-3",
        original_filename="po.csv",
        mime_type="text/csv",
        size_bytes=12,
        sha256="b" * 64,
        storage_path=str(tmp_path / "po.csv"),
        declared_document_type="purchase_order",
        extraction_status="extracted",
        extracted_document={"document_type": "purchase_order"},
        validation_issues=[],
        actor="test-user",
    )
    after = len(db.get_evidence(db.DEMO_TENANT, "PR-000184"))
    assert before == after


def test_gemini_extraction_falls_back_on_transient_503(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app import document_intake

    calls = []

    class SimulatedUnavailable(Exception):
        code = 503

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            calls.append(model)
            if model == "gemini-3.8-flash":
                raise SimulatedUnavailable("temporary capacity issue")
            return SimpleNamespace(
                parsed=DocumentExtraction(
                    document_type="purchase_order",
                    document_reference="PO-REV-C",
                    revision="C",
                    quantity_value=1200,
                    quantity_unit="kg",
                ),
                text=None,
            )

    class FakeClient:
        models = FakeModels()

    monkeypatch.setenv("PROOFRELAY_EXTRACTION_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv("PROOFRELAY_EXTRACTION_FALLBACK_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(document_intake.genai, "Client", lambda: FakeClient())

    result = document_intake.extract_document_with_gemini(
        b"Field,Value\\nPO Number,PO-REV-C\\n",
        "purchase_order.csv",
        "text/csv",
        "purchase_order",
    )

    assert calls == ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
    assert result.document_reference == "PO-REV-C"
    assert result.revision == "C"


def test_duplicate_source_can_recover_failed_extraction(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "intake-retry.sqlite"))
    db.init_db()

    base = dict(
        tenant_id=db.DEMO_TENANT,
        case_id="PR-000184",
        document_id="doc-failed",
        original_filename="po.csv",
        mime_type="text/csv",
        size_bytes=40,
        sha256="c" * 64,
        storage_path=str(tmp_path / "po.csv"),
        declared_document_type="purchase_order",
        validation_issues=["Gemini extraction did not complete."],
        actor="test-user",
    )
    first, duplicate = db.create_uploaded_document(
        **base,
        extraction_status="failed",
        extracted_document=None,
    )
    assert not duplicate
    assert first["extraction_status"] == "failed"

    retry_base = {
        **base,
        "document_id": "doc-retry",
        "validation_issues": ["Gemini-extracted values require human verification."],
    }
    retry, duplicate = db.create_uploaded_document(
        **retry_base,
        extraction_status="extracted",
        extracted_document={
            "document_type": "purchase_order",
            "document_reference": "PO-REV-C",
            "revision": "C",
            "quantity_value": 1200,
            "quantity_unit": "kg",
        },
    )
    assert duplicate
    assert retry["document_id"] == "doc-failed"
    assert retry["extraction_status"] == "extracted"
    assert retry["review_status"] == "needs_human_review"
    assert retry["extracted_document"]["document_reference"] == "PO-REV-C"
    events = db.get_audit_trail(db.DEMO_TENANT, "PR-000184")
    assert any(event["event_type"] == "gemini_extraction_retry_completed" for event in events)
