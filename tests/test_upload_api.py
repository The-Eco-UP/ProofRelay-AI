from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app import db, upload_api
from app.document_intake import DocumentExtraction, ExtractedField


def test_upload_csv_preserves_original_and_returns_provisional_extraction(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "proofrelay-test.sqlite"))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("PROOFRELAY_UPLOAD_DIR", str(tmp_path / "local_uploads"))
    db.init_db()

    def fake_extract(data, filename, mime_type, declared_type="unknown"):
        assert filename == "po.csv"
        assert mime_type == "text/csv"
        return DocumentExtraction(
            document_type="purchase_order",
            document_reference="PO-TEST-22",
            revision="C",
            quantity_value=1200,
            quantity_unit="kg",
            fields=[
                ExtractedField(
                    field_name="purchase_order_number",
                    raw_value="PO-TEST-22",
                    normalized_value=None,
                    source_location="CSV!A2",
                )
            ],
        )

    monkeypatch.setattr(upload_api, "extract_document_with_gemini", fake_extract)
    client = TestClient(upload_api.app)
    response = client.post(
        "/cases/PR-000184/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.csv", b"Field,Value\nPO Number,PO-TEST-22\n", "text/csv")},
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    document = payload["document"]
    assert document["original_filename"] == "po.csv"
    assert document["extraction_status"] == "extracted"
    assert document["review_status"] == "needs_human_review"
    assert document["extracted_document"]["document_reference"] == "PO-TEST-22"
    assert document["extracted_document"]["fields"][0]["source_location"] == "CSV!A2"

    original = db.get_uploaded_document_record(
        db.DEMO_TENANT, "PR-000184", document["document_id"]
    )
    assert original is not None
    assert original["storage_path"].endswith(".csv")
    assert Path(original["storage_path"]).read_bytes() == b"Field,Value\nPO Number,PO-TEST-22\n"


def test_upload_rejects_unknown_case(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "proofrelay-test.sqlite"))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("PROOFRELAY_UPLOAD_DIR", str(tmp_path / "uploads"))
    db.init_db()
    client = TestClient(upload_api.app)
    response = client.post(
        "/cases/DOES-NOT-EXIST/documents",
        files={"file": ("po.csv", b"PO,Revision\nPO-1,A\n", "text/csv")},
    )
    assert response.status_code == 404


def test_duplicate_upload_is_detected(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "proofrelay-test.sqlite"))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("PROOFRELAY_UPLOAD_DIR", str(tmp_path / "uploads"))
    db.init_db()

    monkeypatch.setattr(
        upload_api,
        "extract_document_with_gemini",
        lambda *args, **kwargs: DocumentExtraction(
            document_type="other",
            document_reference="SUPPORT-1",
        ),
    )
    client = TestClient(upload_api.app)
    source = b"Field,Value\nReference,SUPPORT-1\n"

    first = client.post(
        "/cases/PR-000184/documents",
        files={"file": ("support.csv", source, "text/csv")},
    )
    second = client.post(
        "/cases/PR-000184/documents",
        files={"file": ("support.csv", source, "text/csv")},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["duplicate_upload"] is False
    assert second.json()["duplicate_upload"] is True
    docs = db.get_uploaded_documents(db.DEMO_TENANT, "PR-000184")
    assert len(docs) == 1


def test_local_review_console_returns_fields_and_records_decisions(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "review-api.sqlite"))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("PROOFRELAY_UPLOAD_DIR", str(tmp_path / "uploads"))
    db.init_db()

    def fake_extract(*args, **kwargs):
        return DocumentExtraction(
            document_type="purchase_order",
            document_reference="PO-TEST-22",
            revision="C",
            buyer_name="eco-up-buyer",
            material_id="MAT-2045",
            quantity_value=1200,
            quantity_unit="kg",
            fields=[
                ExtractedField(
                    field_name="purchase_order_number",
                    raw_value="PO-TEST-22",
                    normalized_value=None,
                    source_location="CSV!B2",
                )
            ],
        )

    monkeypatch.setattr(upload_api, "extract_document_with_gemini", fake_extract)
    client = TestClient(upload_api.app)
    upload = client.post(
        "/cases/PR-000184/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.csv", b"Field,Value\\nPO,PO-TEST-22\\n", "text/csv")},
    )
    assert upload.status_code == 201
    payload = upload.json()
    document_id = payload["document"]["document_id"]
    assert payload["review_url"].endswith("/review")

    page = client.get(payload["review_url"])
    assert page.status_code == 200
    assert "Human Verification" in page.text

    review_data = client.get(
        f"/cases/PR-000184/documents/{document_id}/review-data"
    )
    assert review_data.status_code == 200
    fields = {item["field_key"]: item for item in review_data.json()["fields"]}
    assert fields["document_reference"]["source_location"] == "CSV!B2"

    decision = client.put(
        f"/cases/PR-000184/documents/{document_id}/fields/document_reference/review",
        json={
            "decision_status": "accepted",
            "reviewed_value": None,
            "reviewer_label": "demo-reviewer",
            "rationale": "Matches the value shown in CSV cell B2.",
        },
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["decision_status"] == "accepted"
    assert decision.json()["reviewed_value"] == "PO-TEST-22"
    assert decision.json()["document_review_status"] == "review_in_progress"

    history = client.get(
        f"/cases/PR-000184/documents/{document_id}/review-events"
    )
    assert history.status_code == 200
    assert len(history.json()) == 1


def test_review_api_rejects_corrected_value_without_rationale(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "review-api.sqlite"))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("PROOFRELAY_UPLOAD_DIR", str(tmp_path / "uploads"))
    db.init_db()
    document_id = "review-api-document"
    db.create_uploaded_document(
        tenant_id=db.DEMO_TENANT,
        case_id="PR-000184",
        document_id=document_id,
        original_filename="po.csv",
        mime_type="text/csv",
        size_bytes=10,
        sha256="e" * 64,
        storage_path=str(tmp_path / "po.csv"),
        declared_document_type="purchase_order",
        extraction_status="extracted",
        extracted_document={"document_type": "purchase_order", "document_reference": "PO-1"},
        validation_issues=[],
        actor="test-user",
    )
    client = TestClient(upload_api.app)
    response = client.put(
        f"/cases/PR-000184/documents/{document_id}/fields/document_reference/review",
        json={
            "decision_status": "corrected",
            "reviewed_value": "PO-2",
            "reviewer_label": "demo-reviewer",
            "rationale": " ",
        },
    )
    assert response.status_code == 422
