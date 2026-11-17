"""Small SQLite repository for the local ProofRelay prototype.

Production should use PostgreSQL/Cloud SQL and object storage for source files.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = os.getenv("PROOFRELAY_DB_PATH", "./proofrelay.db")
DEMO_TENANT = "eco-up-demo"


def _connect() -> sqlite3.Connection:
    path = Path(DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cases (
                tenant_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                expected_quantity_kg REAL,
                PRIMARY KEY (tenant_id, case_id)
            );

            CREATE TABLE IF NOT EXISTS evidence (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                evidence_type TEXT NOT NULL,
                document_ref TEXT NOT NULL,
                revision TEXT,
                quantity_kg REAL,
                source_org TEXT NOT NULL,
                source_status TEXT NOT NULL DEFAULT 'provided_not_independently_verified',
                metadata_json TEXT NOT NULL DEFAULT '{}',
                FOREIGN KEY (tenant_id, case_id)
                    REFERENCES cases(tenant_id, case_id)
            );

            CREATE TABLE IF NOT EXISTS proof_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                recipient_org TEXT NOT NULL,
                requested_fields_json TEXT NOT NULL,
                purpose TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                created_by TEXT NOT NULL,
                FOREIGN KEY (tenant_id, case_id)
                    REFERENCES cases(tenant_id, case_id)
            );

            CREATE TABLE IF NOT EXISTS approval_packets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                proposed_action TEXT NOT NULL,
                rationale TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'awaiting_human_review',
                created_by TEXT NOT NULL,
                FOREIGN KEY (tenant_id, case_id)
                    REFERENCES cases(tenant_id, case_id)
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                actor TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS uploaded_documents (
                document_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                declared_document_type TEXT NOT NULL DEFAULT 'unknown',
                extraction_status TEXT NOT NULL,
                review_status TEXT NOT NULL DEFAULT 'needs_human_review',
                extracted_document_json TEXT,
                validation_issues_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (tenant_id, case_id, sha256),
                FOREIGN KEY (tenant_id, case_id)
                    REFERENCES cases(tenant_id, case_id)
            );

            CREATE TABLE IF NOT EXISTS document_field_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                document_id TEXT NOT NULL,
                field_key TEXT NOT NULL,
                field_label TEXT NOT NULL,
                raw_value TEXT NOT NULL,
                normalized_value TEXT,
                source_location TEXT NOT NULL,
                model_note TEXT,
                decision_status TEXT NOT NULL DEFAULT 'pending',
                reviewed_value TEXT,
                reviewer_label TEXT,
                rationale TEXT,
                reviewed_at TEXT,
                UNIQUE (tenant_id, case_id, document_id, field_key),
                FOREIGN KEY (document_id) REFERENCES uploaded_documents(document_id)
            );

            CREATE TABLE IF NOT EXISTS document_field_review_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                document_id TEXT NOT NULL,
                field_key TEXT NOT NULL,
                decision_status TEXT NOT NULL,
                original_value TEXT NOT NULL,
                reviewed_value TEXT,
                reviewer_label TEXT NOT NULL,
                rationale TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        # Seed once for the local demo. No business action is executed.
        exists = conn.execute(
            "SELECT 1 FROM cases WHERE tenant_id=? AND case_id=?",
            (DEMO_TENANT, "PR-000184"),
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO cases VALUES (?, ?, ?, ?, ?)",
                (
                    DEMO_TENANT,
                    "PR-000184",
                    "Battery material receipt — MAT-2045",
                    "open_exception",
                    1200.0,
                ),
            )
            rows = [
                ("purchase_order", "PO-REV-C", "C", 1200.0, "eco-up-buyer"),
                ("supplier_certificate", "CERT-REV-B", "B", 1200.0, "supplier-L-0087"),
                ("dispatch_note", "L-0087", None, 1200.0, "carrier-C-104"),
                ("goods_receipt", "GRN-L-0087", None, 1192.0, "eco-up-warehouse"),
            ]
            conn.executemany(
                """INSERT INTO evidence
                   (tenant_id, case_id, evidence_type, document_ref, revision,
                    quantity_kg, source_org)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(DEMO_TENANT, "PR-000184", *row) for row in rows],
            )
            conn.execute(
                """INSERT INTO audit_events
                   (tenant_id, case_id, actor, event_type, details_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    DEMO_TENANT,
                    "PR-000184",
                    "system",
                    "demo_case_seeded",
                    json.dumps({"source": "deck demonstration scenario"}),
                ),
            )


def _case_row(conn: sqlite3.Connection, tenant_id: str, case_id: str):
    return conn.execute(
        "SELECT * FROM cases WHERE tenant_id=? AND case_id=?",
        (tenant_id, case_id),
    ).fetchone()


def get_case(tenant_id: str, case_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = _case_row(conn, tenant_id, case_id)
        if not row:
            return None
        evidence = conn.execute(
            """SELECT evidence_type, document_ref, revision, quantity_kg,
                      source_org, source_status
               FROM evidence WHERE tenant_id=? AND case_id=? ORDER BY id""",
            (tenant_id, case_id),
        ).fetchall()
        return {
            "case_id": row["case_id"],
            "title": row["title"],
            "status": row["status"],
            "expected_quantity_kg": row["expected_quantity_kg"],
            "evidence": [dict(item) for item in evidence],
        }


def get_evidence(tenant_id: str, case_id: str) -> list[dict[str, Any]]:
    with _connect() as conn:
        if not _case_row(conn, tenant_id, case_id):
            raise ValueError("Case not found for the authenticated tenant.")
        rows = conn.execute(
            """SELECT evidence_type, document_ref, revision, quantity_kg,
                      source_org, source_status
               FROM evidence WHERE tenant_id=? AND case_id=? ORDER BY id""",
            (tenant_id, case_id),
        ).fetchall()
        return [dict(row) for row in rows]


def write_audit_event(
    tenant_id: str, case_id: str, actor: str, event_type: str, details: dict[str, Any]
) -> None:
    with _connect() as conn:
        if not _case_row(conn, tenant_id, case_id):
            raise ValueError("Case not found for the authenticated tenant.")
        conn.execute(
            """INSERT INTO audit_events
               (tenant_id, case_id, actor, event_type, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (tenant_id, case_id, actor, event_type, json.dumps(details)),
        )


def create_proof_request(
    tenant_id: str,
    case_id: str,
    recipient_org: str,
    requested_fields: list[str],
    purpose: str,
    expires_at: str,
    created_by: str,
) -> tuple[int, bool]:
    if not requested_fields or len(requested_fields) > 10:
        raise ValueError("Provide between 1 and 10 specific requested fields.")
    cleaned_fields = [field.strip() for field in requested_fields if field.strip()]
    if len(cleaned_fields) != len(requested_fields) or len(set(cleaned_fields)) != len(cleaned_fields):
        raise ValueError("Requested fields must be non-empty and unique.")
    if not recipient_org.strip() or not purpose.strip() or not expires_at.strip():
        raise ValueError("Recipient, purpose and expiry are required.")
    try:
        expiry = datetime.fromisoformat(expires_at)
    except ValueError as exc:
        raise ValueError("Expiry must be a valid ISO-8601 datetime.") from exc
    if expiry.tzinfo is None or expiry.utcoffset() is None:
        raise ValueError("Expiry must include a timezone offset.")
    if expiry.astimezone(timezone.utc) <= datetime.now(timezone.utc):
        raise ValueError("Expiry must be in the future.")
    with _connect() as conn:
        if not _case_row(conn, tenant_id, case_id):
            raise ValueError("Case not found for the authenticated tenant.")
        requested_fields_json = json.dumps(cleaned_fields)
        existing = conn.execute(
            """SELECT id FROM proof_requests
               WHERE tenant_id=? AND case_id=? AND recipient_org=?
                 AND requested_fields_json=? AND purpose=? AND status='draft'
               ORDER BY id DESC LIMIT 1""",
            (
                tenant_id,
                case_id,
                recipient_org.strip(),
                requested_fields_json,
                purpose.strip(),
            ),
        ).fetchone()
        if existing:
            request_id = int(existing["id"])
            conn.execute(
                """INSERT INTO audit_events
                   (tenant_id, case_id, actor, event_type, details_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    tenant_id,
                    case_id,
                    created_by,
                    "proof_request_duplicate_prevented",
                    json.dumps({"request_id": request_id, "recipient_org": recipient_org}),
                ),
            )
            return request_id, True

        cur = conn.execute(
            """INSERT INTO proof_requests
               (tenant_id, case_id, recipient_org, requested_fields_json,
                purpose, expires_at, status, created_by)
               VALUES (?, ?, ?, ?, ?, ?, 'draft', ?)""",
            (
                tenant_id,
                case_id,
                recipient_org.strip(),
                requested_fields_json,
                purpose.strip(),
                expires_at.strip(),
                created_by,
            ),
        )
        request_id = int(cur.lastrowid)
        conn.execute(
            """INSERT INTO audit_events
               (tenant_id, case_id, actor, event_type, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (
                tenant_id,
                case_id,
                created_by,
                "proof_request_drafted",
                json.dumps({"request_id": request_id, "recipient_org": recipient_org}),
            ),
        )
        return request_id, False


def create_approval_packet(
    tenant_id: str,
    case_id: str,
    proposed_action: str,
    rationale: str,
    created_by: str,
) -> int:
    if not proposed_action.strip() or not rationale.strip():
        raise ValueError("Proposed action and rationale are required.")
    with _connect() as conn:
        if not _case_row(conn, tenant_id, case_id):
            raise ValueError("Case not found for the authenticated tenant.")
        cur = conn.execute(
            """INSERT INTO approval_packets
               (tenant_id, case_id, proposed_action, rationale, status, created_by)
               VALUES (?, ?, ?, ?, 'awaiting_human_review', ?)""",
            (tenant_id, case_id, proposed_action, rationale, created_by),
        )
        packet_id = int(cur.lastrowid)
        conn.execute(
            """INSERT INTO audit_events
               (tenant_id, case_id, actor, event_type, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (
                tenant_id,
                case_id,
                created_by,
                "approval_packet_prepared",
                json.dumps({"packet_id": packet_id}),
            ),
        )
        return packet_id


def get_audit_trail(tenant_id: str, case_id: str) -> list[dict[str, Any]] | None:
    """Return audit events for a tenant-owned case; None means case not found."""
    with _connect() as conn:
        if not _case_row(conn, tenant_id, case_id):
            return None
        rows = conn.execute(
            """SELECT actor, event_type, details_json, created_at
               FROM audit_events
               WHERE tenant_id=? AND case_id=?
               ORDER BY id""",
            (tenant_id, case_id),
        ).fetchall()
        return [
            {
                "actor": row["actor"],
                "event_type": row["event_type"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]


init_db()


def _uploaded_document_public(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "document_id": row["document_id"],
        "case_id": row["case_id"],
        "original_filename": row["original_filename"],
        "mime_type": row["mime_type"],
        "size_bytes": row["size_bytes"],
        "sha256": row["sha256"],
        "declared_document_type": row["declared_document_type"],
        "extraction_status": row["extraction_status"],
        "review_status": row["review_status"],
        "extracted_document": (
            json.loads(row["extracted_document_json"])
            if row["extracted_document_json"]
            else None
        ),
        "validation_issues": json.loads(row["validation_issues_json"]),
        "created_at": row["created_at"],
    }


def create_uploaded_document(
    tenant_id: str,
    case_id: str,
    document_id: str,
    original_filename: str,
    mime_type: str,
    size_bytes: int,
    sha256: str,
    storage_path: str,
    declared_document_type: str,
    extraction_status: str,
    extracted_document: dict[str, Any] | None,
    validation_issues: list[str],
    actor: str,
) -> tuple[dict[str, Any], bool]:
    """Register a preserved upload; duplicates are idempotent within tenant and case."""
    with _connect() as conn:
        if not _case_row(conn, tenant_id, case_id):
            raise ValueError("Case not found for the authenticated tenant.")
        existing = conn.execute(
            """SELECT * FROM uploaded_documents
               WHERE tenant_id=? AND case_id=? AND sha256=?""",
            (tenant_id, case_id, sha256),
        ).fetchone()
        if existing:
            existing_id = existing["document_id"]
            # A duplicate source can be retried after a transient extraction failure.
            # Never overwrite a previously successful extraction or human review status.
            if existing["extraction_status"] == "failed" and extraction_status == "extracted":
                conn.execute(
                    """UPDATE uploaded_documents
                       SET extraction_status='extracted',
                           extracted_document_json=?,
                           validation_issues_json=?,
                           review_status='needs_human_review'
                       WHERE tenant_id=? AND case_id=? AND document_id=?""",
                    (
                        json.dumps(extracted_document) if extracted_document is not None else None,
                        json.dumps(validation_issues),
                        tenant_id,
                        case_id,
                        existing_id,
                    ),
                )
                conn.execute(
                    """INSERT INTO audit_events
                       (tenant_id, case_id, actor, event_type, details_json)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        tenant_id,
                        case_id,
                        actor,
                        "gemini_extraction_retry_completed",
                        json.dumps({"document_id": existing_id, "sha256": sha256}),
                    ),
                )
                conn.execute(
                    """DELETE FROM document_field_reviews
                       WHERE tenant_id=? AND case_id=? AND document_id=?""",
                    (tenant_id, case_id, existing_id),
                )
                if extracted_document is not None:
                    _seed_field_review_rows(conn, tenant_id, case_id, existing_id, extracted_document)
                refreshed = conn.execute(
                    "SELECT * FROM uploaded_documents WHERE document_id=? AND tenant_id=?",
                    (existing_id, tenant_id),
                ).fetchone()
                return _uploaded_document_public(refreshed), True
            return _uploaded_document_public(existing), True

        conn.execute(
            """INSERT INTO uploaded_documents
               (document_id, tenant_id, case_id, original_filename, mime_type,
                size_bytes, sha256, storage_path, declared_document_type,
                extraction_status, review_status, extracted_document_json,
                validation_issues_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'needs_human_review', ?, ?)""",
            (
                document_id,
                tenant_id,
                case_id,
                original_filename,
                mime_type,
                size_bytes,
                sha256,
                storage_path,
                declared_document_type,
                extraction_status,
                json.dumps(extracted_document) if extracted_document is not None else None,
                json.dumps(validation_issues),
            ),
        )
        conn.execute(
            """INSERT INTO audit_events
               (tenant_id, case_id, actor, event_type, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (
                tenant_id,
                case_id,
                actor,
                "source_document_uploaded",
                json.dumps(
                    {
                        "document_id": document_id,
                        "filename": original_filename,
                        "sha256": sha256,
                        "size_bytes": size_bytes,
                        "extraction_status": extraction_status,
                        "review_status": "needs_human_review",
                    }
                ),
            ),
        )
        if extraction_status == "extracted":
            event_type = "gemini_extraction_completed"
        else:
            event_type = "gemini_extraction_failed"
        conn.execute(
            """INSERT INTO audit_events
               (tenant_id, case_id, actor, event_type, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (
                tenant_id,
                case_id,
                actor,
                event_type,
                json.dumps({"document_id": document_id, "validation_issues": validation_issues}),
            ),
        )
        if extracted_document is not None:
            _seed_field_review_rows(conn, tenant_id, case_id, document_id, extracted_document)
        saved = conn.execute(
            "SELECT * FROM uploaded_documents WHERE document_id=? AND tenant_id=?",
            (document_id, tenant_id),
        ).fetchone()
        return _uploaded_document_public(saved), False


def get_uploaded_documents(tenant_id: str, case_id: str) -> list[dict[str, Any]]:
    """List intake records for a case owned by the tenant, without exposing storage paths."""
    with _connect() as conn:
        if not _case_row(conn, tenant_id, case_id):
            return []
        rows = conn.execute(
            """SELECT * FROM uploaded_documents
               WHERE tenant_id=? AND case_id=? ORDER BY created_at, document_id""",
            (tenant_id, case_id),
        ).fetchall()
        return [_uploaded_document_public(row) for row in rows]


def get_uploaded_document_record(
    tenant_id: str, case_id: str, document_id: str
) -> dict[str, Any] | None:
    """Internal lookup for a tenant-owned original file; includes its private storage path."""
    with _connect() as conn:
        row = conn.execute(
            """SELECT * FROM uploaded_documents
               WHERE tenant_id=? AND case_id=? AND document_id=?""",
            (tenant_id, case_id, document_id),
        ).fetchone()
        if not row:
            return None
        record = _uploaded_document_public(row)
        record["storage_path"] = row["storage_path"]
        return record


def _seed_field_review_rows(
    conn: sqlite3.Connection,
    tenant_id: str,
    case_id: str,
    document_id: str,
    extracted_document: dict[str, Any],
) -> None:
    """Create review rows for every primitive extraction field, retaining source locators."""
    source_fields = extracted_document.get("fields") or []
    by_key: dict[str, dict[str, Any]] = {}
    aliases = {
        "po_number": "document_reference",
        "purchase_order_number": "document_reference",
        "document_number": "document_reference",
        "quantity": "quantity_value",
        "qty": "quantity_value",
        "unit": "quantity_unit",
        "revision_number": "revision",
        "date": "document_date",
        "supplier": "supplier_name",
        "buyer": "buyer_name",
        "carrier": "carrier_name",
    }
    for item in source_fields:
        if not isinstance(item, dict):
            continue
        raw_name = str(item.get("field_name", "")).strip().lower()
        normalized_name = "_".join(raw_name.replace("-", " ").split())
        normalized_name = re.sub(r"[^a-z0-9_]+", "_", normalized_name).strip("_")
        canonical = aliases.get(normalized_name, normalized_name)
        if canonical and len(canonical) <= 80:
            by_key[canonical] = item

    primary_keys = (
        "document_type", "document_reference", "revision", "supplier_name",
        "buyer_name", "carrier_name", "material_id", "shipment_id",
        "quantity_value", "quantity_unit", "document_date",
    )
    candidates: dict[str, tuple[str, str, str | None, str | None]] = {}
    for key in primary_keys:
        value = extracted_document.get(key)
        if value is None:
            continue
        source = by_key.get(key, {})
        raw_value = str(source.get("raw_value", value))
        normalized_value = source.get("normalized_value")
        location = str(source.get("source_location") or "Not supplied by extractor — inspect original manually")
        note = source.get("note")
        candidates[key] = (raw_value, location, str(normalized_value) if normalized_value is not None else None, str(note) if note else None)

    for key, item in by_key.items():
        if key in candidates or key in primary_keys:
            continue
        raw_value = str(item.get("raw_value", ""))
        if not raw_value:
            continue
        location = str(item.get("source_location") or "Not supplied by extractor — inspect original manually")
        normalized = item.get("normalized_value")
        note = item.get("note")
        candidates[key] = (
            raw_value,
            location,
            str(normalized) if normalized is not None else None,
            str(note) if note else None,
        )

    for key, (raw_value, location, normalized, note) in candidates.items():
        label = key.replace("_", " ").title()
        conn.execute(
            """INSERT OR IGNORE INTO document_field_reviews
               (tenant_id, case_id, document_id, field_key, field_label,
                raw_value, normalized_value, source_location, model_note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (tenant_id, case_id, document_id, key, label, raw_value, normalized, location, note),
        )


def _document_field_review_public(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "field_key": row["field_key"],
        "field_label": row["field_label"],
        "raw_value": row["raw_value"],
        "normalized_value": row["normalized_value"],
        "source_location": row["source_location"],
        "model_note": row["model_note"],
        "decision_status": row["decision_status"],
        "reviewed_value": row["reviewed_value"],
        "reviewer_label": row["reviewer_label"],
        "rationale": row["rationale"],
        "reviewed_at": row["reviewed_at"],
    }


def get_document_review(
    tenant_id: str, case_id: str, document_id: str
) -> dict[str, Any] | None:
    """Return document metadata plus field-level review states for a tenant-owned upload."""
    with _connect() as conn:
        document = conn.execute(
            """SELECT * FROM uploaded_documents
               WHERE tenant_id=? AND case_id=? AND document_id=?""",
            (tenant_id, case_id, document_id),
        ).fetchone()
        if not document:
            return None
        rows = conn.execute(
            """SELECT * FROM document_field_reviews
               WHERE tenant_id=? AND case_id=? AND document_id=?
               ORDER BY id""",
            (tenant_id, case_id, document_id),
        ).fetchall()
        result = _uploaded_document_public(document)
        result["fields"] = [_document_field_review_public(row) for row in rows]
        return result


def review_document_field(
    tenant_id: str,
    case_id: str,
    document_id: str,
    field_key: str,
    decision_status: str,
    reviewed_value: str | None,
    reviewer_label: str,
    rationale: str,
) -> dict[str, Any]:
    """Record a human field decision and append an immutable review event."""
    allowed = {"accepted", "corrected", "rejected"}
    if decision_status not in allowed:
        raise ValueError("Decision must be accepted, corrected or rejected.")
    if not reviewer_label.strip() or len(reviewer_label.strip()) > 80:
        raise ValueError("Reviewer label is required and must be 80 characters or fewer.")
    if not rationale.strip() or len(rationale.strip()) < 5 or len(rationale.strip()) > 1000:
        raise ValueError("A review rationale of 5 to 1000 characters is required.")
    if decision_status == "corrected" and (reviewed_value is None or not reviewed_value.strip()):
        raise ValueError("A corrected value is required for a corrected decision.")
    with _connect() as conn:
        row = conn.execute(
            """SELECT * FROM document_field_reviews
               WHERE tenant_id=? AND case_id=? AND document_id=? AND field_key=?""",
            (tenant_id, case_id, document_id, field_key),
        ).fetchone()
        if not row:
            raise ValueError("Review field not found for this document.")
        final_value = None
        if decision_status == "accepted":
            final_value = row["raw_value"]
        elif decision_status == "corrected":
            final_value = reviewed_value.strip()
        conn.execute(
            """INSERT INTO document_field_review_events
               (tenant_id, case_id, document_id, field_key, decision_status,
                original_value, reviewed_value, reviewer_label, rationale)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                tenant_id, case_id, document_id, field_key, decision_status,
                row["raw_value"], final_value, reviewer_label.strip(), rationale.strip(),
            ),
        )
        conn.execute(
            """UPDATE document_field_reviews
               SET decision_status=?, reviewed_value=?, reviewer_label=?,
                   rationale=?, reviewed_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (
                decision_status, final_value, reviewer_label.strip(), rationale.strip(), row["id"],
            ),
        )
        statuses = conn.execute(
            """SELECT decision_status FROM document_field_reviews
               WHERE tenant_id=? AND case_id=? AND document_id=?""",
            (tenant_id, case_id, document_id),
        ).fetchall()
        values = [item["decision_status"] for item in statuses]
        if not values or any(value == "pending" for value in values):
            document_status = "review_in_progress"
        elif any(value == "rejected" for value in values):
            document_status = "fields_reviewed_with_rejections"
        else:
            document_status = "fields_reviewed_not_promoted"
        conn.execute(
            """UPDATE uploaded_documents SET review_status=?
               WHERE tenant_id=? AND case_id=? AND document_id=?""",
            (document_status, tenant_id, case_id, document_id),
        )
        conn.execute(
            """INSERT INTO audit_events
               (tenant_id, case_id, actor, event_type, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (
                tenant_id, case_id, reviewer_label.strip(), "document_field_reviewed",
                json.dumps({
                    "document_id": document_id,
                    "field_key": field_key,
                    "decision_status": decision_status,
                    "original_value": row["raw_value"],
                    "reviewed_value": final_value,
                    "rationale": rationale.strip(),
                    "reviewer_label_is_not_authenticated_identity": True,
                }),
            ),
        )
        saved = conn.execute(
            """SELECT * FROM document_field_reviews WHERE id=?""", (row["id"],)
        ).fetchone()
        result = _document_field_review_public(saved)
        result["document_review_status"] = document_status
        return result


def get_document_review_events(
    tenant_id: str, case_id: str, document_id: str
) -> list[dict[str, Any]]:
    """Return append-only field-review decisions for the document."""
    with _connect() as conn:
        rows = conn.execute(
            """SELECT field_key, decision_status, original_value, reviewed_value,
                      reviewer_label, rationale, created_at
               FROM document_field_review_events
               WHERE tenant_id=? AND case_id=? AND document_id=?
               ORDER BY id""",
            (tenant_id, case_id, document_id),
        ).fetchall()
        return [dict(row) for row in rows]


def _backfill_existing_document_reviews() -> None:
    """Seed review rows for successful uploads created before field review was introduced."""
    with _connect() as conn:
        rows = conn.execute(
            """SELECT tenant_id, case_id, document_id, extracted_document_json
               FROM uploaded_documents
               WHERE extraction_status='extracted'
                 AND extracted_document_json IS NOT NULL"""
        ).fetchall()
        for row in rows:
            count = conn.execute(
                """SELECT COUNT(*) AS count FROM document_field_reviews
                   WHERE tenant_id=? AND case_id=? AND document_id=?""",
                (row["tenant_id"], row["case_id"], row["document_id"]),
            ).fetchone()["count"]
            if int(count) == 0:
                _seed_field_review_rows(
                    conn,
                    row["tenant_id"],
                    row["case_id"],
                    row["document_id"],
                    json.loads(row["extracted_document_json"]),
                )


# Existing successful uploads are backfilled at app startup. INSERT OR IGNORE in
# _seed_field_review_rows makes this safe to run repeatedly without changing decisions.
_backfill_existing_document_reviews()
