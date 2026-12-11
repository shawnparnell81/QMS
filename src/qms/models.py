"""Domain data models for the Automotive QMS.

These are plain dataclasses with no persistence dependencies, keeping the
domain layer independent of the database implementation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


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