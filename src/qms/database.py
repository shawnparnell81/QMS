"""Persistence layer for the Automotive QMS.

Stores and retrieves domain models in a single SQLite database file.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Optional

from qms.models import (
    Audit,
    CAPA,
    Document,
    Finding,
    Nonconformance,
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
        """Create tables from the SQL schema file."""
        conn = self.connect()
        with open(schema_path, "r", encoding="utf-8") as fh:
            conn.executescript(fh.read())
        conn.commit()

    # ---- Nonconformances ---------------------------------------------------

    def add_nonconformance(self, nc: Nonconformance) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO nonconformances
            (nc_number, title, description, severity, status, opened_date,
             closed_date, responsible, product, process)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                nc.nc_number, nc.title, nc.description, nc.severity,
                nc.status, nc.opened_date, nc.closed_date, nc.responsible,
                nc.product, nc.process,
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
        )

    def list_nonconformances(self) -> list[Nonconformance]:
        conn = self.connect()
        rows = conn.execute("SELECT * FROM nonconformances ORDER BY id").fetchall()
        return [self._row_to_nc(row) for row in rows]

    def update_nonconformance_status(self, nc_id: int, status: str) -> bool:
        conn = self.connect()
        cur = conn.execute(
            "UPDATE nonconformances SET status = ? WHERE id = ?", (status, nc_id)
        )
        conn.commit()
        return cur.rowcount > 0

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
        )

    # ---- CAPAs -------------------------------------------------------------

    def add_capa(self, capa: CAPA) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO capas
            (capa_number, title, description, status, opened_date, due_date,
             closed_date, root_cause, related_nc_id, responsible)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                capa.capa_number, capa.title, capa.description, capa.status,
                capa.opened_date, capa.due_date, capa.closed_date,
                capa.root_cause, capa.related_nc_id, capa.responsible,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_capa(self, capa_id: int) -> Optional[CAPA]:
        conn = self.connect()
        row = conn.execute("SELECT * FROM capas WHERE id = ?", (capa_id,)).fetchone()
        if row is None:
            return None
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
        )

    # ---- Documents ---------------------------------------------------------

    def add_document(self, doc: Document) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO documents
            (doc_number, title, revision, status, issued_date, owner, content)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc.doc_number, doc.title, doc.revision, doc.status,
                doc.issued_date, doc.owner, doc.content,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    # ---- Audits ------------------------------------------------------------

    def add_audit(self, audit: Audit) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO audits
            (audit_number, title, audit_type, status, scope, start_date,
             end_date, auditor)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit.audit_number, audit.title, audit.audit_type, audit.status,
                audit.scope, audit.start_date, audit.end_date, audit.auditor,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    # ---- Findings ----------------------------------------------------------

    def add_finding(self, finding: Finding) -> int:
        conn = self.connect()
        cur = conn.execute(
            """
            INSERT INTO findings
            (audit_id, nc_id, description, severity, status, due_date)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                finding.audit_id, finding.nc_id, finding.description,
                finding.severity, finding.status, finding.due_date,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)
