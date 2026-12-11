"""Persistence layer for the Automotive QMS.

Stores and retrieves domain models in a single SQLite database file.
"""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Optional

from qms.models import (
    Audit,
    AuditLog,
    CAPA,
    Document,
    Finding,
    Nonconformance,
    User,
)

SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "database", "schema.sql")


class QMSDatabase:
    """SQLite-backed repository for QMS records."""

    def __init__(self, db_path: str = "qms.db"):
        self.db_path = db_path
        self.conn: Optional[sqlite3.Connection] = None

    def connect(self) -> sqlite3.Connection:
        if self.conn is None:
            self.conn = sqlite3.connect(self.db_path)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys = ON")
        return self.conn

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def __enter__(self) -> "QMSDatabase":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def init_schema(self, schema_path: str = SCHEMA_PATH) -> None:
        """Create tables from the SQL schema file.

        Statements are executed individually so that ``ALTER TABLE ADD COLUMN``
        backfill statements (harmless no-ops on fresh databases) do not abort
        the entire schema initialization when a column already exists.
        """
        conn = self.connect()
        with open(schema_path, "r", encoding="utf-8") as fh:
            script = fh.read()
        for statement in script.split(";"):
            statement = statement.strip()
            if not statement:
                continue
            try:
                conn.execute(statement)
            except sqlite3.OperationalError:
                # Duplicate column / already-exists errors are expected when
                # backfilling audit columns on a database that already has them.
                conn.rollback()
        # Registry-managed QMS modules (tables + legacy-table extensions).
        from qms.registry import schema_statements

        for statement in schema_statements():
            try:
                conn.execute(statement)
            except sqlite3.OperationalError:
                conn.rollback()
        conn.commit()

    # ---- helpers -----------------------------------------------------------

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> User:
        return User(
            id=row["id"],
            username=row["username"],
            email=row["email"],
            password_hash=row["password_hash"],
            role=row["role"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            created_by=row["created_by"],
            updated_at=row["updated_at"],
            updated_by=row["updated_by"],
        )

    @staticmethod
    def _row_to_nc(row: sqlite3.Row) -> Nonconformance:
        return Nonconformance(
            id=row["id"],
            nc_number=row["nc_number"],
            title=row["title"],
            description=row["description"],
            severity=row["severity"],
            status=row["status"],
            opened_date=row["opened_date"],
            closed_date=row["closed_date"],
            responsible=row["responsible"],
            product=row["product"],
            process=row["process"],
            created_by=row["created_by"],
            created_at=row["created_at"],
            updated_by=row["updated_by"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_capa(row: sqlite3.Row) -> CAPA:
        return CAPA(
            id=row["id"],
            capa_number=row["capa_number"],
            title=row["title"],
            description=row["description"],
            status=row["status"],
            opened_date=row["opened_date"],
            due_date=row["due_date"],
            closed_date=row["closed_date"],
            root_cause=row["root_cause"],
            related_nc_id=row["related_nc_id"],
            responsible=row["responsible"],
            created_by=row["created_by"],
            created_at=row["created_at"],
            updated_by=row["updated_by"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_document(row: sqlite3.Row) -> Document:
        return Document(
            id=row["id"],
            doc_number=row["doc_number"],
            title=row["title"],
            revision=row["revision"],
            status=row["status"],
            issued_date=row["issued_date"],
            owner=row["owner"],
            content=row["content"],
            created_by=row["created_by"],
            created_at=row["created_at"],
            updated_by=row["updated_by"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_audit(row: sqlite3.Row) -> Audit:
        return Audit(
            id=row["id"],
            audit_number=row["audit_number"],
            title=row["title"],
            audit_type=row["audit_type"],
            status=row["status"],
            scope=row["scope"],
            start_date=row["start_date"],
            end_date=row["end_date"],
            auditor=row["auditor"],
            created_by=row["created_by"],
            created_at=row["created_at"],
            updated_by=row["updated_by"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_finding(row: sqlite3.Row) -> Finding:
        return Finding(
            id=row["id"],
            audit_id=row["audit_id"],
            nc_id=row["nc_id"],
            description=row["description"],
            severity=row["severity"],
            status=row["status"],
            due_date=row["due_date"],
            created_by=row["created_by"],
            created_at=row["created_at"],
            updated_by=row["updated_by"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_audit_log(row: sqlite3.Row) -> AuditLog:
        return AuditLog(
            id=row["id"],
            table_name=row["table_name"],
            record_id=row["record_id"],
            action=row["action"],
            changed_by=row["changed_by"],
            changed_at=row["changed_at"],
            old_values=row["old_values"],
            new_values=row["new_values"],
            reason=row["reason"],
        )

    # ---- Users -------------------------------------------------------------

    def add_user(self, user: User) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO users
            (username, email, password_hash, role, is_active, created_at,
             created_by, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user.username, user.email, user.password_hash, user.role,
                int(user.is_active), user.created_at, user.created_by,
                user.updated_at, user.updated_by,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_user(self, user_id: int) -> Optional[User]:
        conn = self.connect()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            return None
        return self._row_to_user(row)

    def get_user_by_username(self, username: str) -> Optional[User]:
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_user(row)

    def list_users(self) -> list[User]:
        conn = self.connect()
        rows = conn.execute("SELECT * FROM users ORDER BY username").fetchall()
        return [self._row_to_user(row) for row in rows]

    def update_user(self, user: User) -> bool:
        conn = self.connect()
        cur = conn.execute(
            """
            UPDATE users
            SET email = ?, password_hash = ?, role = ?, is_active = ?,
                updated_at = ?, updated_by = ?
            WHERE id = ?
            """,
            (
                user.email, user.password_hash, user.role, int(user.is_active),
                user.updated_at, user.updated_by, user.id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0

    def deactivate_user(self, user_id: int, updated_by: int, updated_at: str) -> bool:
        conn = self.connect()
        cur = conn.execute(
            """
            UPDATE users
            SET is_active = 0, updated_at = ?, updated_by = ?
            WHERE id = ?
            """,
            (updated_at, updated_by, user_id),
        )
        conn.commit()
        return cur.rowcount > 0

    # ---- Audit log ---------------------------------------------------------

    def add_audit_log(self, log: AuditLog) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO audit_log
            (table_name, record_id, action, changed_by, changed_at,
             old_values, new_values, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                log.table_name, log.record_id, log.action, log.changed_by,
                log.changed_at, log.old_values, log.new_values, log.reason,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_audit_log_for_record(self, table_name: str, record_id: int) -> list[AuditLog]:
        conn = self.connect()
        rows = conn.execute(
            """
            SELECT * FROM audit_log
            WHERE table_name = ? AND record_id = ?
            ORDER BY id
            """,
            (table_name, record_id),
        ).fetchall()
        return [self._row_to_audit_log(row) for row in rows]

    def list_audit_log(self, limit: int = 100) -> list[AuditLog]:
        conn = self.connect()
        rows = conn.execute(
            """
            SELECT * FROM audit_log
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [self._row_to_audit_log(row) for row in rows]

    # ---- Nonconformances ---------------------------------------------------

    def add_nonconformance(self, nc: Nonconformance) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO nonconformances
            (nc_number, title, description, severity, status, opened_date,
             closed_date, responsible, product, process,
             created_by, created_at, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                nc.nc_number, nc.title, nc.description, nc.severity,
                nc.status, nc.opened_date, nc.closed_date, nc.responsible,
                nc.product, nc.process, nc.created_by, nc.created_at,
                nc.updated_by, nc.updated_at,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_nonconformance(self, nc_id: int) -> Optional[Nonconformance]:
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM nonconformances WHERE id = ?", (nc_id,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_nc(row)

    def list_nonconformances(self) -> list[Nonconformance]:
        conn = self.connect()
        rows = conn.execute("SELECT * FROM nonconformances ORDER BY id").fetchall()
        return [self._row_to_nc(row) for row in rows]

    def update_nonconformance(self, nc: Nonconformance) -> bool:
        conn = self.connect()
        cur = conn.execute(
            """
            UPDATE nonconformances
            SET title = ?, description = ?, severity = ?, status = ?,
                opened_date = ?, closed_date = ?, responsible = ?,
                product = ?, process = ?, updated_by = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                nc.title, nc.description, nc.severity, nc.status,
                nc.opened_date, nc.closed_date, nc.responsible,
                nc.product, nc.process, nc.updated_by, nc.updated_at,
                nc.id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0

    def update_nonconformance_status(self, nc_id: int, status: str) -> bool:
        conn = self.connect()
        cur = conn.execute(
            "UPDATE nonconformances SET status = ? WHERE id = ?", (status, nc_id)
        )
        conn.commit()
        return cur.rowcount > 0

    # ---- CAPAs -------------------------------------------------------------

    def add_capa(self, capa: CAPA) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO capas
            (capa_number, title, description, status, opened_date, due_date,
             closed_date, root_cause, related_nc_id, responsible,
             created_by, created_at, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                capa.capa_number, capa.title, capa.description, capa.status,
                capa.opened_date, capa.due_date, capa.closed_date,
                capa.root_cause, capa.related_nc_id, capa.responsible,
                capa.created_by, capa.created_at, capa.updated_by,
                capa.updated_at,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_capa(self, capa_id: int) -> Optional[CAPA]:
        conn = self.connect()
        row = conn.execute("SELECT * FROM capas WHERE id = ?", (capa_id,)).fetchone()
        if row is None:
            return None
        return self._row_to_capa(row)

    def update_capa(self, capa: CAPA) -> bool:
        conn = self.connect()
        cur = conn.execute(
            """
            UPDATE capas
            SET title = ?, description = ?, status = ?, root_cause = ?,
                due_date = ?, closed_date = ?, related_nc_id = ?,
                responsible = ?, updated_by = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                capa.title, capa.description, capa.status, capa.root_cause,
                capa.due_date, capa.closed_date, capa.related_nc_id,
                capa.responsible, capa.updated_by, capa.updated_at, capa.id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0

    # ---- Documents ---------------------------------------------------------

    def add_document(self, doc: Document) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO documents
            (doc_number, title, revision, status, issued_date, owner, content,
             created_by, created_at, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc.doc_number, doc.title, doc.revision, doc.status,
                doc.issued_date, doc.owner, doc.content,
                doc.created_by, doc.created_at, doc.updated_by, doc.updated_at,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_document(self, doc_id: int) -> Optional[Document]:
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_document(row)

    def update_document(self, doc: Document) -> bool:
        conn = self.connect()
        cur = conn.execute(
            """
            UPDATE documents
            SET title = ?, revision = ?, status = ?, issued_date = ?,
                owner = ?, content = ?, updated_by = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                doc.title, doc.revision, doc.status, doc.issued_date,
                doc.owner, doc.content, doc.updated_by, doc.updated_at,
                doc.id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0

    # ---- Audits ------------------------------------------------------------

    def add_audit(self, audit: Audit) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO audits
            (audit_number, title, audit_type, status, scope, start_date,
             end_date, auditor, created_by, created_at, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit.audit_number, audit.title, audit.audit_type, audit.status,
                audit.scope, audit.start_date, audit.end_date, audit.auditor,
                audit.created_by, audit.created_at, audit.updated_by,
                audit.updated_at,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_audit(self, audit_id: int) -> Optional[Audit]:
        conn = self.connect()
        row = conn.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
        if row is None:
            return None
        return self._row_to_audit(row)

    def update_audit(self, audit: Audit) -> bool:
        conn = self.connect()
        cur = conn.execute(
            """
            UPDATE audits
            SET title = ?, audit_type = ?, status = ?, scope = ?,
                start_date = ?, end_date = ?, auditor = ?,
                updated_by = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                audit.title, audit.audit_type, audit.status, audit.scope,
                audit.start_date, audit.end_date, audit.auditor,
                audit.updated_by, audit.updated_at, audit.id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0

    # ---- Findings ----------------------------------------------------------

    def add_finding(self, finding: Finding) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO findings
            (audit_id, nc_id, description, severity, status, due_date,
             created_by, created_at, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                finding.audit_id, finding.nc_id, finding.description,
                finding.severity, finding.status, finding.due_date,
                finding.created_by, finding.created_at, finding.updated_by,
                finding.updated_at,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_finding(self, finding_id: int) -> Optional[Finding]:
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM findings WHERE id = ?", (finding_id,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_finding(row)

    def update_finding(self, finding: Finding) -> bool:
        conn = self.connect()
        cur = conn.execute(
            """
            UPDATE findings
            SET description = ?, severity = ?, status = ?, due_date = ?,
                nc_id = ?, updated_by = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                finding.description, finding.severity, finding.status,
                finding.due_date, finding.nc_id, finding.updated_by,
                finding.updated_at, finding.id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0
