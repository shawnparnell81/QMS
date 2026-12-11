"""Domain data models for the Automotive QMS.

These are plain dataclasses with no persistence dependencies, keeping the
domain layer independent of the database implementation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Audit attribution fields shared by all quality records
# ---------------------------------------------------------------------------

@dataclass
class AuditAttributes:
    """User attribution and revision timestamps for quality records."""

    created_by: Optional[int] = None
    created_at: Optional[str] = None
    updated_by: Optional[int] = None
    updated_at: Optional[str] = None


# ---------------------------------------------------------------------------
# Quality records
# ---------------------------------------------------------------------------

@dataclass
class Nonconformance:
    """A deviation from product, process, or documentation requirements."""

    nc_number: str
    title: str
    description: str
    severity: str  # 'minor' | 'major' | 'critical'
    status: str = "open"  # 'open' | 'investigation' | 'closed'
    opened_date: str = ""
    closed_date: Optional[str] = None
    responsible: Optional[str] = None
    product: Optional[str] = None
    process: Optional[str] = None
    id: Optional[int] = None
    # Audit attribution
    created_by: Optional[int] = None
    created_at: Optional[str] = None
    updated_by: Optional[int] = None
    updated_at: Optional[str] = None


@dataclass
class CAPA:
    """Corrective and Preventive Action."""

    capa_number: str
    title: str
    description: str
    status: str = "open"  # 'open' | 'in_progress' | 'verified' | 'closed'
    opened_date: str = ""
    due_date: Optional[str] = None
    closed_date: Optional[str] = None
    root_cause: Optional[str] = None
    related_nc_id: Optional[int] = None
    responsible: Optional[str] = None
    id: Optional[int] = None
    # Audit attribution
    created_by: Optional[int] = None
    created_at: Optional[str] = None
    updated_by: Optional[int] = None
    updated_at: Optional[str] = None

@dataclass
class Document:
    """A controlled quality document."""

    doc_number: str
    title: str
    revision: str
    status: str = "draft"  # 'draft' | 'issued' | 'obsolete'
    issued_date: Optional[str] = None
    owner: Optional[str] = None
    content: str = ""
    id: Optional[int] = None
    # Audit attribution
    created_by: Optional[int] = None
    created_at: Optional[str] = None
    updated_by: Optional[int] = None
    updated_at: Optional[str] = None


@dataclass
class Audit:
    """An internal, supplier, or customer audit."""

    audit_number: str
    title: str
    audit_type: str  # 'internal' | 'supplier' | 'customer'
    status: str = "planned"  # 'planned' | 'in_progress' | 'completed'
    scope: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    auditor: Optional[str] = None
    id: Optional[int] = None
    # Audit attribution
    created_by: Optional[int] = None
    created_at: Optional[str] = None
    updated_by: Optional[int] = None
    updated_at: Optional[str] = None


@dataclass
class Finding:
    """An audit finding, optionally linked to a nonconformance."""

    audit_id: int
    description: str
    severity: str  # 'minor' | 'major' | 'critical'
    status: str = "open"  # 'open' | 'closed'
    due_date: Optional[str] = None
    nc_id: Optional[int] = None
    id: Optional[int] = None
    # Audit attribution
    created_by: Optional[int] = None
    created_at: Optional[str] = None
    updated_by: Optional[int] = None
    updated_at: Optional[str] = None


# ---------------------------------------------------------------------------
# User access and audit trail
# ---------------------------------------------------------------------------

@dataclass
class User:
    """An authenticated QMS user with a role-based permission set."""

    username: str
    email: str
    password_hash: str
    role: str  # admin | quality_manager | quality_engineer | production_supervisor | auditor | operator
    is_active: bool = True
    created_at: Optional[str] = None
    created_by: Optional[int] = None
    updated_at: Optional[str] = None
    updated_by: Optional[int] = None
    id: Optional[int] = None


@dataclass
class AuditLog:
    """Immutable audit record of a create/update/delete on a quality record."""

    table_name: str
    record_id: int
    action: str  # 'CREATE' | 'UPDATE' | 'DELETE'
    changed_by: int
    changed_at: Optional[str] = None
    old_values: Optional[str] = None  # JSON
    new_values: Optional[str] = None  # JSON
    reason: Optional[str] = None
    id: Optional[int] = None


# ---------------------------------------------------------------------------
# Role-based permission matrix
# ---------------------------------------------------------------------------

VALID_ROLES = (
    "admin",
    "quality_manager",
    "quality_engineer",
    "production_supervisor",
    "auditor",
    "operator",
)

# action -> set of roles permitted to perform it
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "create_user": {"admin"},
    "read_users": {"admin", "quality_manager"},
    "create_nc": {"admin", "quality_manager", "quality_engineer", "production_supervisor"},
    "edit_nc": {"admin", "quality_manager", "quality_engineer"},
    "close_nc": {"admin", "quality_manager", "quality_engineer"},
    "create_capa": {"admin", "quality_manager", "quality_engineer", "auditor"},
    "close_capa": {"admin", "quality_manager", "quality_engineer"},
    "create_document": {"admin", "quality_manager", "quality_engineer"},
    "issue_obsolete_document": {"admin", "quality_manager"},
    "create_audit": {"admin", "quality_manager", "quality_engineer", "auditor"},
    "create_finding": {"admin", "quality_manager", "quality_engineer", "auditor"},
    "view_audit_log": {"admin", "quality_manager", "quality_engineer"},
}
