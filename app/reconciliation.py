"""Deterministic rules for the first ProofRelay demo scenario."""

from __future__ import annotations

from typing import Any


def reconcile_case(case: dict[str, Any]) -> dict[str, Any]:
    evidence = case.get("evidence", [])
    by_type = {item["evidence_type"]: item for item in evidence}
    gaps: list[dict[str, Any]] = []

    required = ["purchase_order", "supplier_certificate", "dispatch_note", "goods_receipt"]
    for evidence_type in required:
        if evidence_type not in by_type:
            gaps.append(
                {
                    "gap_type": "missing_evidence",
                    "evidence_type": evidence_type,
                    "severity": "high",
                }
            )

    po = by_type.get("purchase_order")
    cert = by_type.get("supplier_certificate")
    if po and cert and po.get("revision") and cert.get("revision"):
        if po["revision"].strip().upper() != cert["revision"].strip().upper():
            gaps.append(
                {
                    "gap_type": "revision_conflict",
                    "documents": [po["document_ref"], cert["document_ref"]],
                    "purchase_order_revision": po["revision"],
                    "supplier_certificate_revision": cert["revision"],
                    "severity": "high",
                }
            )

    dispatch = by_type.get("dispatch_note")
    receipt = by_type.get("goods_receipt")
    if dispatch and receipt:
        dispatched = dispatch.get("quantity_kg")
        received = receipt.get("quantity_kg")
        if dispatched is not None and received is not None:
            delta = round(float(dispatched) - float(received), 3)
            if abs(delta) > 0.001:
                gaps.append(
                    {
                        "gap_type": "quantity_variance",
                        "dispatch_quantity_kg": dispatched,
                        "received_quantity_kg": received,
                        "variance_kg": delta,
                        "severity": "medium" if abs(delta) <= 10 else "high",
                    }
                )

    return {
        "case_id": case.get("case_id"),
        "result": "evidence_gaps_detected" if gaps else "no_rule_based_gaps_detected",
        "gaps": gaps,
        "important_limit": (
            "This is a deterministic comparison of recorded fields. It does not prove "
            "document authenticity, material quality, contractual acceptance or legal compliance."
        ),
    }
