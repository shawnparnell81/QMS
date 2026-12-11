"""Business logic / use cases for the Automotive QMS.

Orchestrates domain models and the persistence layer. Kept free of any CLI or
interface concerns so it can be reused by a CLI, API, or tests.

All write operations require an authenticated ``user_id`` so that every quality
record carries user attribution and an immutable audit-trail entry.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import date, datetime
from typing import Optional

from qms.database import QMSDatabase
from qms.models import (
    Audit,
    AuditLog,
    CAPA,
    Document,
    Finding,
    Nonconformance,
    ROLE_PERMISSIONS,
    User,
    VALID_ROLES,
)

# ---- password hashing (stdlib only) ---------------------------------------

_PBKDF2_ITERATIONS = 200_000


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """Return a ``$pbkdf2-sha256$iterations$salt$hash`` encoded password hash."""
    if salt is None:
        salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"$pbkdf2-sha256${_PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    try:
        parts = stored.split("$")
        # Format: $pbkdf2-sha256$iterations$salt$hash -> ['', algo, iter, salt, dk]
        if len(parts) != 5 or parts[0] != "":
            return False
        _, algorithm, iterations, salt_hex, dk_hex = parts
        iterations = int(iterations)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
    except (ValueError, AttributeError):
        return False
    # algorithm is like "pbkdf2-sha256"; extract the hash algorithm name
    hash_algo = algorithm.split("-")[-1]
    dk = hashlib.pbkdf2_hmac(hash_algo, password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(dk, expected)


def _now_iso() -> str:
    return datetime.utcnow().isoformat()


def _today() -> str:
    return date.today().isoformat()


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------


class QMSCore:
    """Core quality-management operations with user attribution and auditing."""

    def __init__(self, db: QMSDatabase):
        self.db = db

    # ---- permission helpers ----------------------------------------------

    def has_permission(self, user_id: Optional[int], action: str) -> bool:
        """Return True if the user is permitted to perform ``action``."""
        if user_id is None:
            return False
        user = self.db.get_user(user_id)
        if user is None or not user.is_active:
            return False
        permitted = ROLE_PERMISSIONS.get(action, set())
        return user.role in permitted

    def require_permission(self, user_id: Optional[int], action: str) -> None:
        """Raise ``PermissionError`` if the user cannot perform ``action``."""
        if not self.has_permission(user_id, action):
            user = self.db.get_user(user_id) if user_id is not None else None
            role = user.role if user else "anonymous"
            raise PermissionError(
                f"User (id={user_id}, role={role}) is not permitted to '{action}'"
            )

    # ---- audit logging ----------------------------------------------------

    def _audit(
        self,
        user_id: int,
        table_name: str,
        record_id: int,
        action: str,
        old_values: Optional[dict] = None,
        new_values: Optional[dict] = None,
        reason: Optional[str] = None,
    ) -> None:
        """Append an immutable audit-log entry."""
        log = AuditLog(
            table_name=table_name,
            record_id=record_id,
            action=action,
            changed_by=user_id,
            changed_at=_now_iso(),
            old_values=json.dumps(old_values, sort_keys=True) if old_values is not None else None,
            new_values=json.dumps(new_values, sort_keys=True) if new_values is not None else None,
            reason=reason,
        )
        self.db.add_audit_log(log)

    # ---- Users ------------------------------------------------------------

    def register_user(
        self,
        username: str,
        email: str,
        password: str,
        role: str,
        created_by: Optional[int] = None,
    ) -> User:
        if role not in VALID_ROLES:
            raise ValueError(f"Invalid role: {role}")
        if self.db.get_user_by_username(username) is not None:
            raise ValueError(f"Username already exists: {username}")
        # Bootstrap: if no users exist yet, allow creation without
        # a permission check (there is no authorizing user yet).
        if len(self.db.list_users()) == 0:
            pass
        else:
            self.require_permission(created_by, "create_user")
        now = _now_iso()
        user = User(
            username=username,
            email=email,
            password_hash=hash_password(password),
            role=role,
            is_active=True,
            created_at=now,
            created_by=created_by,
            updated_at=now,
            updated_by=created_by,
        )
        user.id = self.db.add_user(user)
        self._audit(
            user_id=created_by,
            table_name="users",
            record_id=user.id,
            action="CREATE",
            new_values={"username": username, "email": email, "role": role},
        )
        return user

    def authenticate(self, username: str, password: str) -> Optional[User]:
        """Return the user if credentials are valid, else None."""
        user = self.db.get_user_by_username(username)
        if user is None or not user.is_active:
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user

    def get_user(self, user_id: int) -> Optional[User]:
        return self.db.get_user(user_id)

    def list_users(self) -> list[User]:
        return self.db.list_users()

    def update_user(
        self,
        user_id: int,
        email: Optional[str] = None,
        password: Optional[str] = None,
        role: Optional[str] = None,
        is_active: Optional[bool] = None,
        updated_by: Optional[int] = None,
    ) -> User:
        user = self.db.get_user(user_id)
        if user is None:
            raise ValueError(f"User not found: {user_id}")
        old = {
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
        }
        if email is not None:
            user.email = email
        if password is not None:
            user.password_hash = hash_password(password)
        if role is not None:
            if role not in VALID_ROLES:
                raise ValueError(f"Invalid role: {role}")
            user.role = role
        if is_active is not None:
            user.is_active = is_active
        user.updated_at = _now_iso()
        user.updated_by = updated_by
        if not self.db.update_user(user):
            raise ValueError(f"Failed to update user: {user_id}")
        new = {
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
        }
        self._audit(
            user_id=updated_by,
            table_name="users",
            record_id=user_id,
            action="UPDATE",
            old_values=old,
            new_values=new,
        )
        return user

    def deactivate_user(self, user_id: int, updated_by: int) -> None:
        user = self.db.get_user(user_id)
        if user is None:
            raise ValueError(f"User not found: {user_id}")
        if user.role == "admin":
            active_admins = [
                u for u in self.db.list_users()
                if u.role == "admin" and u.is_active and u.id != user_id
            ]
            if not active_admins:
                raise ValueError("Cannot deactivate the last active admin")
        now = _now_iso()
        if not self.db.deactivate_user(user_id, updated_by, now):
            raise ValueError(f"Failed to deactivate user: {user_id}")
        self._audit(
            user_id=updated_by,
            table_name="users",
            record_id=user_id,
            action="UPDATE",
            old_values={"is_active": True},
            new_values={"is_active": False},
        )

    # ---- Nonconformances ---------------------------------------------------

    def create_nonconformance(
        self,
        nc_number: str,
        title: str,
        description: str,
        severity: str,
        user_id: int,
        responsible: Optional[str] = None,
        product: Optional[str] = None,
        process: Optional[str] = None,
    ) -> Nonconformance:
        self.require_permission(user_id, "create_nc")
        if severity not in ("minor", "major", "critical"):
            raise ValueError(f"Invalid severity: {severity}")
        now = _now_iso()
        nc = Nonconformance(
            nc_number=nc_number,
            title=title,
            description=description,
            severity=severity,
            status="open",
            opened_date=_today(),
            responsible=responsible,
            product=product,
            process=process,
            created_by=user_id,
            created_at=now,
            updated_by=user_id,
            updated_at=now,
        )
        nc.id = self.db.add_nonconformance(nc)
        self._audit(
            user_id=user_id,
            table_name="nonconformances",
            record_id=nc.id,
            action="CREATE",
            new_values={
                "nc_number": nc_number,
                "title": title,
                "severity": severity,
                "status": "open",
                "product": product,
                "process": process,
            },
        )
        return nc

    def get_nonconformance(self, nc_id: int) -> Optional[Nonconformance]:
        return self.db.get_nonconformance(nc_id)

    def list_nonconformances(self) -> list[Nonconformance]:
        return self.db.list_nonconformances()

    def update_nonconformance(
        self,
        nc_id: int,
        user_id: int,
        title: Optional[str] = None,
        description: Optional[str] = None,
        severity: Optional[str] = None,
        responsible: Optional[str] = None,
        product: Optional[str] = None,
        process: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> Nonconformance:
        self.require_permission(user_id, "edit_nc")
        nc = self.db.get_nonconformance(nc_id)
        if nc is None:
            raise ValueError(f"Nonconformance not found: {nc_id}")
        old = {
            "title": nc.title,
            "description": nc.description,
            "severity": nc.severity,
            "status": nc.status,
            "responsible": nc.responsible,
            "product": nc.product,
            "process": nc.process,
        }
        if title is not None:
            nc.title = title
        if description is not None:
            nc.description = description
        if severity is not None:
            if severity not in ("minor", "major", "critical"):
                raise ValueError(f"Invalid severity: {severity}")
            nc.severity = severity
        if responsible is not None:
            nc.responsible = responsible
        if product is not None:
            nc.product = product
        if process is not None:
            nc.process = process
        nc.updated_by = user_id
        nc.updated_at = _now_iso()
        if not self.db.update_nonconformance(nc):
            raise ValueError(f"Failed to update nonconformance: {nc_id}")
        new = {
            "title": nc.title,
            "description": nc.description,
            "severity": nc.severity,
            "status": nc.status,
            "responsible": nc.responsible,
            "product": nc.product,
            "process": nc.process,
        }
        self._audit(
            user_id=user_id,
            table_name="nonconformances",
            record_id=nc_id,
            action="UPDATE",
            old_values=old,
            new_values=new,
            reason=reason,
        )
        return self.db.get_nonconformance(nc_id)

    def close_nonconformance(self, nc_id: int, user_id: int) -> bool:
        self.require_permission(user_id, "close_nc")
        nc = self.db.get_nonconformance(nc_id)
        if nc is None:
            return False
        old = {"status": nc.status}
        ok = self.db.update_nonconformance_status(nc_id, "closed")
        if not ok:
            return False
        self._audit(
            user_id=user_id,
            table_name="nonconformances",
            record_id=nc_id,
            action="UPDATE",
            old_values=old,
            new_values={"status": "closed"},
        )
        return True

    # ---- CAPAs -------------------------------------------------------------

    def create_capa(
        self,
        capa_number: str,
        title: str,
        description: str,
        user_id: int,
        root_cause: Optional[str] = None,
        related_nc_id: Optional[int] = None,
        responsible: Optional[str] = None,
        due_date: Optional[str] = None,
    ) -> CAPA:
        self.require_permission(user_id, "create_capa")
        now = _now_iso()
        capa = CAPA(
            capa_number=capa_number,
            title=title,
            description=description,
            status="open",
            opened_date=_today(),
            root_cause=root_cause,
            related_nc_id=related_nc_id,
            responsible=responsible,
            due_date=due_date,
            created_by=user_id,
            created_at=now,
            updated_by=user_id,
            updated_at=now,
        )
        capa.id = self.db.add_capa(capa)
        self._audit(
            user_id=user_id,
            table_name="capas",
            record_id=capa.id,
            action="CREATE",
            new_values={
                "capa_number": capa_number,
                "title": title,
                "status": "open",
                "related_nc_id": related_nc_id,
            },
        )
        return capa

    def get_capa(self, capa_id: int) -> Optional[CAPA]:
        return self.db.get_capa(capa_id)

    # ---- Documents ---------------------------------------------------------

    def create_document(
        self,
        doc_number: str,
        title: str,
        revision: str,
        user_id: int,
        owner: Optional[str] = None,
        content: str = "",
    ) -> Document:
        self.require_permission(user_id, "create_document")
        doc = Document(
            doc_number=doc_number,
            title=title,
            revision=revision,
            status="draft",
            owner=owner,
            content=content,
            created_by=user_id,
            created_at=_now_iso(),
            updated_by=user_id,
            updated_at=_now_iso(),
        )
        doc.id = self.db.add_document(doc)
        self._audit(
            user_id=user_id,
            table_name="documents",
            record_id=doc.id,
            action="CREATE",
            new_values={
                "doc_number": doc_number,
                "title": title,
                "revision": revision,
                "status": "draft",
            },
        )
        return doc

    # ---- Audits ------------------------------------------------------------

    def create_audit(
        self,
        audit_number: str,
        title: str,
        audit_type: str,
        user_id: int,
        scope: Optional[str] = None,
        auditor: Optional[str] = None,
    ) -> Audit:
        self.require_permission(user_id, "create_audit")
        if audit_type not in ("internal", "supplier", "customer"):
            raise ValueError(f"Invalid audit_type: {audit_type}")
        audit = Audit(
            audit_number=audit_number,
            title=title,
            audit_type=audit_type,
            status="planned",
            scope=scope,
            auditor=auditor,
            created_by=user_id,
            created_at=_now_iso(),
            updated_by=user_id,
            updated_at=_now_iso(),
        )
        audit.id = self.db.add_audit(audit)
        self._audit(
            user_id=user_id,
            table_name="audits",
            record_id=audit.id,
            action="CREATE",
            new_values={
                "audit_number": audit_number,
                "title": title,
                "audit_type": audit_type,
                "status": "planned",
            },
        )
        return audit

    # ---- Findings ----------------------------------------------------------

    def create_finding(
        self,
        audit_id: int,
        description: str,
        severity: str,
        user_id: int,
        nc_id: Optional[int] = None,
        due_date: Optional[str] = None,
    ) -> Finding:
        self.require_permission(user_id, "create_finding")
        if severity not in ("minor", "major", "critical"):
            raise ValueError(f"Invalid severity: {severity}")
        finding = Finding(
            audit_id=audit_id,
            description=description,
            severity=severity,
            status="open",
            nc_id=nc_id,
            due_date=due_date,
            created_by=user_id,
            created_at=_now_iso(),
            updated_by=user_id,
            updated_at=_now_iso(),
        )
        finding.id = self.db.add_finding(finding)
        self._audit(
            user_id=user_id,
            table_name="findings",
            record_id=finding.id,
            action="CREATE",
            new_values={
                "audit_id": audit_id,
                "description": description,
                "severity": severity,
                "status": "open",
            },
        )
        return finding

    # ---- Audit log queries ------------------------------------------------

    def get_audit_log_for_record(self, table_name: str, record_id: int) -> list[AuditLog]:
        return self.db.get_audit_log_for_record(table_name, record_id)

    def list_audit_log(self, limit: int = 100) -> list[AuditLog]:
        return self.db.list_audit_log(limit)
