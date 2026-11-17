"""Narrow ADK tools. Tenant identity is never accepted as a model argument."""

from __future__ import annotations

import os
from typing import Any

from google.adk.tools import ToolContext

from app import db
from app.reconciliation import reconcile_case


def _identity(tool_context: ToolContext) -> tuple[str, str]:
    """Get tenant/user identity only from trusted server-populated session state."""
    state = tool_context.state
    tenant_id = state.get("tenant_id")
    user_id = state.get("user_id")

    # Local demo only. Production must set these values from verified authentication.
    if not tenant_id and os.getenv("DEMO_MODE", "false").lower() == "true":
        tenant_id = db.DEMO_TENANT
        user_id = user_id or "local-demo-user"

    if not tenant_id or not user_id:
        raise PermissionError(
            "Authenticated tenant_id and user_id are required in session state."
        )
    return str(tenant_id), str(user_id)


def get_case_overview(case_id: str, tool_context: ToolContext) -> dict[str, Any]:
    """Fetch a case and its evidence records visible to the authenticated tenant.

    Args:
        case_id: The case reference, for example PR-000184.
    """
    tenant_id, _ = _identity(tool_context)
    case = db.get_case(tenant_id, case_id)
    if not case:
        return {"error": "Case not found for the authenticated organisation."}
    return case


def get_evidence_graph(case_id: str, tool_context: ToolContext) -> dict[str, Any]:
    """Return the evidence nodes and explicitly supported relationships for a case.

    Args:
        case_id: The case reference, for example PR-000184.
    """
    tenant_id, _ = _identity(tool_context)
    case = db.get_case(tenant_id, case_id)
    if not case:
        return {"error": "Case not found for the authenticated organisation."}

    nodes = [
        {
            "node_id": item["document_ref"],
            "node_type": item["evidence_type"],
            "revision": item["revision"],
            "quantity_kg": item["quantity_kg"],
            "source_organisation": item["source_org"],
            "source_status": item["source_status"],
        }
        for item in case["evidence"]
    ]
    # Relationships are deliberately limited to explicit case-level roles. This is not
    # a claim that the parties or source documents have been independently authenticated.
    edges = [
        {"from": "case", "to": item["document_ref"], "relationship": "evidence_for_case"}
        for item in case["evidence"]
    ]
    return {
        "case_id": case_id,
        "nodes": nodes,
        "edges": edges,
        "graph_limit": "Only registered case-to-evidence links are shown in this prototype.",
    }


def compare_case_evidence(case_id: str, tool_context: ToolContext) -> dict[str, Any]:
    """Compare recorded document revisions and quantities using deterministic rules.

    This does not authenticate source documents or verify material quality.

    Args:
        case_id: The case reference, for example PR-000184.
    """
    tenant_id, user_id = _identity(tool_context)
    case = db.get_case(tenant_id, case_id)
    if not case:
        return {"error": "Case not found for the authenticated organisation."}
    result = reconcile_case(case)
    db.write_audit_event(tenant_id, case_id, user_id, "evidence_comparison_run", result)
    return result


def draft_proof_request(
    case_id: str,
    recipient_organisation: str,
    requested_fields: list[str],
    purpose: str,
    expires_at: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Create a limited, time-bound proof-request draft. Does not send it.

    Args:
        case_id: The case reference.
        recipient_organisation: The partner organisation that owns the missing evidence.
        requested_fields: Only the exact missing fields needed to resolve this case.
        purpose: A short, case-specific reason for requesting the information.
        expires_at: ISO-8601 expiry with timezone, e.g. 2026-11-20T18:00:00+05:30.
    """
    tenant_id, user_id = _identity(tool_context)
    request_id, reused = db.create_proof_request(
        tenant_id=tenant_id,
        case_id=case_id,
        recipient_org=recipient_organisation,
        requested_fields=requested_fields,
        purpose=purpose,
        expires_at=expires_at,
        created_by=user_id,
    )
    return {
        "request_id": request_id,
        "status": "existing_draft_reused" if reused else "draft",
        "recipient_organisation": recipient_organisation,
        "requested_fields": requested_fields,
        "message": (
            "An identical pending draft already exists; it was reused to prevent a duplicate. "
            "An authorised user must review and send it."
            if reused
            else "Draft created. An authorised user must review and send it."
        ),
    }


def prepare_approval_packet(
    case_id: str,
    proposed_action: str,
    rationale: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Prepare an evidence-linked packet for a human reviewer. Does not approve.

    Args:
        case_id: The case reference.
        proposed_action: A proposed next step for human consideration, not execution.
        rationale: Evidence-based reasoning with unresolved gaps and uncertainty stated.
    """
    tenant_id, user_id = _identity(tool_context)
    request_id = db.create_approval_packet(
        tenant_id=tenant_id,
        case_id=case_id,
        proposed_action=proposed_action,
        rationale=rationale,
        created_by=user_id,
    )
    return {
        "approval_packet_id": request_id,
        "status": "awaiting_human_review",
        "message": "Packet prepared. No approval or operational change has occurred.",
    }


def list_case_intake_documents(case_id: str, tool_context: ToolContext) -> dict[str, Any]:
    """List source files uploaded to the intake register for a case.

    Extracted fields are provisional and must be checked against the preserved original.
    These files are not yet added to the operational evidence graph or reconciliation.

    Args:
        case_id: The case reference, for example PR-000184.
    """
    tenant_id, _ = _identity(tool_context)
    case = db.get_case(tenant_id, case_id)
    if not case:
        return {"error": "Case not found for the authenticated organisation."}
    documents = db.get_uploaded_documents(tenant_id, case_id)
    detailed_documents = []
    for document in documents:
        review = db.get_document_review(tenant_id, case_id, document["document_id"])
        if review:
            document["field_reviews"] = review["fields"]
            document["review_status"] = review["review_status"]
        detailed_documents.append(document)
    return {
        "case_id": case_id,
        "documents": detailed_documents,
        "count": len(detailed_documents),
        "important_limit": (
            "Gemini-extracted fields remain provisional until a reviewer accepts or corrects "
            "them against the original. Even reviewed fields are not yet promoted into "
            "operational reconciliation and do not establish document authenticity."
        ),
    }


def get_audit_trail(case_id: str, tool_context: ToolContext) -> dict[str, Any]:
    """Read the audit events for a case visible to the authenticated tenant.

    Args:
        case_id: The case reference, for example PR-000184.
    """
    tenant_id, _ = _identity(tool_context)
    events = db.get_audit_trail(tenant_id, case_id)
    if events is None:
        return {"error": "Case not found for the authenticated organisation."}
    return {"case_id": case_id, "events": events}
