from __future__ import annotations

import pytest

from app import db


def create_reviewable_document():
    extraction = {
        "document_type": "purchase_order",
        "document_reference": "PO-REV-C",
        "revision": "C",
        "buyer_name": "eco-up-buyer",
        "material_id": "MAT-2045",
        "quantity_value": 1200,
        "quantity_unit": "kg",
        "document_date": None,
        "fields": [
            {
                "field_name": "purchase_order_number",
                "raw_value": "PO-REV-C",
                "normalized_value": None,
                "source_location": "CSV!C2",
                "note": None,
            },
            {
                "field_name": "revision",
                "raw_value": "C",
                "normalized_value": None,
                "source_location": "CSV!C3",
                "note": None,
            },
        ],
    }
    db.create_uploaded_document(
        tenant_id=db.DEMO_TENANT,
        case_id="PR-000184",
        document_id="review-doc-1",
        original_filename="sample_purchase_order.csv",
        mime_type="text/csv",
        size_bytes=226,
        sha256="d" * 64,
        storage_path="/tmp/sample_purchase_order.csv",
        declared_document_type="purchase_order",
        extraction_status="extracted",
        extracted_document=extraction,
        validation_issues=["Gemini-extracted values require human verification."],
        actor="test-uploader",
    )


def test_extracted_fields_are_seeded_pending_with_source_locations(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "review.sqlite"))
    db.init_db()
    create_reviewable_document()

    record = db.get_document_review(db.DEMO_TENANT, "PR-000184", "review-doc-1")
    assert record is not None
    assert record["review_status"] == "needs_human_review"

    fields = {field["field_key"]: field for field in record["fields"]}
    assert fields["document_reference"]["decision_status"] == "pending"
    assert fields["document_reference"]["raw_value"] == "PO-REV-C"
    assert fields["document_reference"]["source_location"] == "CSV!C2"
    assert fields["revision"]["source_location"] == "CSV!C3"
    assert fields["material_id"]["source_location"].startswith("Not supplied")


def test_field_acceptance_and_correction_are_audited_and_do_not_promote(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "review.sqlite"))
    db.init_db()
    create_reviewable_document()

    before = db.get_evidence(db.DEMO_TENANT, "PR-000184")
    accepted = db.review_document_field(
        db.DEMO_TENANT, "PR-000184", "review-doc-1", "document_reference",
        "accepted", None, "reviewer-demo", "Matches the original CSV cell C2.",
    )
    assert accepted["decision_status"] == "accepted"
    assert accepted["reviewed_value"] == "PO-REV-C"

    corrected = db.review_document_field(
        db.DEMO_TENANT, "PR-000184", "review-doc-1", "revision",
        "corrected", "C", "reviewer-demo", "Confirmed the revision against source cell C3.",
    )
    assert corrected["decision_status"] == "corrected"
    assert corrected["reviewed_value"] == "C"

    after = db.get_evidence(db.DEMO_TENANT, "PR-000184")
    assert before == after

    events = db.get_document_review_events(db.DEMO_TENANT, "PR-000184", "review-doc-1")
    assert [event["decision_status"] for event in events] == ["accepted", "corrected"]
    audit = db.get_audit_trail(db.DEMO_TENANT, "PR-000184")
    assert sum(event["event_type"] == "document_field_reviewed" for event in audit) == 2


def test_document_review_status_only_completes_after_all_fields_reviewed(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "review.sqlite"))
    db.init_db()
    create_reviewable_document()

    record = db.get_document_review(db.DEMO_TENANT, "PR-000184", "review-doc-1")
    for field in record["fields"]:
        db.review_document_field(
            db.DEMO_TENANT, "PR-000184", "review-doc-1", field["field_key"],
            "accepted", None, "reviewer-demo", "Compared with original source.",
        )

    final = db.get_document_review(db.DEMO_TENANT, "PR-000184", "review-doc-1")
    assert final["review_status"] == "fields_reviewed_not_promoted"
    assert all(item["decision_status"] == "accepted" for item in final["fields"])
    assert len(db.get_evidence(db.DEMO_TENANT, "PR-000184")) == 4


def test_rejected_field_is_retained_in_review_record(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "review.sqlite"))
    db.init_db()
    create_reviewable_document()

    result = db.review_document_field(
        db.DEMO_TENANT, "PR-000184", "review-doc-1", "material_id",
        "rejected", None, "reviewer-demo", "The source does not support this value.",
    )
    assert result["decision_status"] == "rejected"
    record = db.get_document_review(db.DEMO_TENANT, "PR-000184", "review-doc-1")
    assert record["review_status"] == "review_in_progress"


def test_review_requires_rationale_and_valid_corrected_value(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "review.sqlite"))
    db.init_db()
    create_reviewable_document()

    with pytest.raises(ValueError, match="rationale"):
        db.review_document_field(
            db.DEMO_TENANT, "PR-000184", "review-doc-1", "revision",
            "accepted", None, "reviewer-demo", " ",
        )
    with pytest.raises(ValueError, match="corrected value"):
        db.review_document_field(
            db.DEMO_TENANT, "PR-000184", "review-doc-1", "revision",
            "corrected", " ", "reviewer-demo", "Correcting based on original.",
        )


def test_review_is_tenant_scoped(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "review.sqlite"))
    db.init_db()
    create_reviewable_document()
    assert db.get_document_review("another-tenant", "PR-000184", "review-doc-1") is None


def test_startup_backfill_restores_review_rows_for_legacy_upload(tmp_path, monkeypatch):
    import json
    import sqlite3

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "legacy-review.sqlite"))
    db.init_db()
    create_reviewable_document()

    # Simulate a document upload created by the prior version before review rows existed.
    with sqlite3.connect(db.DB_PATH) as conn:
        conn.execute(
            "DELETE FROM document_field_reviews WHERE document_id=?",
            ("review-doc-1",),
        )
    assert db.get_document_review(db.DEMO_TENANT, "PR-000184", "review-doc-1")["fields"] == []

    db._backfill_existing_document_reviews()

    record = db.get_document_review(db.DEMO_TENANT, "PR-000184", "review-doc-1")
    assert record is not None
    fields = {field["field_key"]: field for field in record["fields"]}
    assert fields["document_reference"]["raw_value"] == "PO-REV-C"
    assert fields["document_reference"]["decision_status"] == "pending"
    assert fields["revision"]["source_location"] == "CSV!C3"
