"""Automotive Quality Management System (QMS).

A Quality Management System tailored for automotive product development,
supporting nonconformance management, corrective and preventive action (CAPA),
document control, and audit management.
"""

__version__ = "0.1.0"

from qms.models import (
    Nonconformance,
    CAPA,
    Document,
    Audit,
    Finding,
    User,
    AuditLog,
    VALID_ROLES,
    ROLE_PERMISSIONS,
)
from qms.core import QMSCore

__all__ = [
    "__version__",
    "Nonconformance",
    "CAPA",
    "Document",
    "Audit",
    "Finding",
    "User",
    "AuditLog",
    "VALID_ROLES",
    "ROLE_PERMISSIONS",
    "QMSCore",
]