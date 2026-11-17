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
