from app import db
from app.reconciliation import reconcile_case


def test_seed_case_flags_revision_and_quantity_variance():
    case = db.get_case(db.DEMO_TENANT, "PR-000184")
    assert case is not None
    result = reconcile_case(case)
    kinds = {gap["gap_type"] for gap in result["gaps"]}
    assert "revision_conflict" in kinds
    assert "quantity_variance" in kinds

    revision_gap = next(g for g in result["gaps"] if g["gap_type"] == "revision_conflict")
    assert revision_gap["purchase_order_revision"] == "C"
    assert revision_gap["supplier_certificate_revision"] == "B"

    quantity_gap = next(g for g in result["gaps"] if g["gap_type"] == "quantity_variance")
    assert quantity_gap["dispatch_quantity_kg"] == 1200.0
    assert quantity_gap["received_quantity_kg"] == 1192.0
    assert quantity_gap["variance_kg"] == 8.0


def test_unknown_tenant_cannot_read_demo_case():
    assert db.get_case("unrelated-tenant", "PR-000184") is None


def test_demo_audit_trail_is_available_only_for_owner():
    events = db.get_audit_trail(db.DEMO_TENANT, "PR-000184")
    assert events
    assert events[0]["event_type"] == "demo_case_seeded"
    assert db.get_audit_trail("unrelated-tenant", "PR-000184") is None


def test_proof_request_requires_timezone_aware_expiry():
    try:
        db.create_proof_request(
            tenant_id=db.DEMO_TENANT,
            case_id="PR-000184",
            recipient_org="supplier-L-0087",
            requested_fields=["current_certificate_revision"],
            purpose="Resolve certificate revision conflict",
            expires_at="2030-11-20T18:00:00",
            created_by="test-user",
        )
    except ValueError as exc:
        assert "timezone" in str(exc).lower()
    else:
        raise AssertionError("Naive expiry timestamp should be rejected")


def test_reconciliation_reports_missing_required_evidence():
    case = {
        "case_id": "PR-MISSING",
        "evidence": [
            {
                "evidence_type": "purchase_order",
                "document_ref": "PO-1",
                "revision": "A",
                "quantity_kg": 100.0,
            }
        ],
    }
    result = reconcile_case(case)
    missing = {
        gap["evidence_type"]
        for gap in result["gaps"]
        if gap["gap_type"] == "missing_evidence"
    }
    assert missing == {"supplier_certificate", "dispatch_note", "goods_receipt"}


def test_proof_request_draft_is_created_without_external_send():
    request_id, reused = db.create_proof_request(
        tenant_id=db.DEMO_TENANT,
        case_id="PR-000184",
        recipient_org="supplier-L-0087",
        requested_fields=["current_certificate_revision"],
        purpose="Resolve the PO/certificate revision conflict",
        expires_at="2030-11-20T18:00:00+05:30",
        created_by="test-user",
    )
    assert isinstance(request_id, int)
    assert not reused
    events = db.get_audit_trail(db.DEMO_TENANT, "PR-000184")
    assert any(event["event_type"] == "proof_request_drafted" for event in events)

def test_duplicate_pending_proof_request_reuses_existing_draft():
    first, first_reused = db.create_proof_request(
        tenant_id=db.DEMO_TENANT,
        case_id="PR-000184",
        recipient_org="supplier-L-0087",
        requested_fields=["current_certificate_revision", "supporting_certificate"],
        purpose="Resolve the PO/certificate revision conflict",
        expires_at="2030-11-20T18:00:00+05:30",
        created_by="test-user",
    )
    second, second_reused = db.create_proof_request(
        tenant_id=db.DEMO_TENANT,
        case_id="PR-000184",
        recipient_org="supplier-L-0087",
        requested_fields=["current_certificate_revision", "supporting_certificate"],
        purpose="Resolve the PO/certificate revision conflict",
        expires_at="2030-11-21T18:00:00+05:30",
        created_by="test-user",
    )
    assert first == second
    assert not first_reused
    assert second_reused
    events = db.get_audit_trail(db.DEMO_TENANT, "PR-000184")
    assert any(event["event_type"] == "proof_request_duplicate_prevented" for event in events)
