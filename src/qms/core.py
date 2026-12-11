"""Business logic / use cases for the Automotive QMS.

Orchestrates domain models and the persistence layer. Kept free of any CLI or
interface concerns so it can be reused by a CLI, API, or tests.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from qms.database import QMSDatabase
from qms.models import (
    Audit,
    CAPA,
    Document,
    Finding,
    Nonconformance,
)


def _today() -> str:
    return date.today().isoformat()


class QMSCore:
    """Core quality-management operations."""

    def __init__(self, db: QMSDatabase):
        self.db = db

    # ---- Nonconformances ---------------------------------------------------

    def create_nonconformance(
        self,
        nc_number: str,
        title: str,
        description: str,
        severity: str,
        responsible: Optional[str] = None,
        product: Optional[str] = None,
        process: Optional[str] = None,
    ) -> Nonconformance:
        if severity not in ("minor", "major", "critical"):
            raise ValueError(f"Invalid severity: {severity}")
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
        )
        nc.id = self.db.add_nonconformance(nc)
        return nc

    def get_nonconformance(self, nc_id: int) -> Optional[Nonconformance]:
        return self.db.get_nonconformance(nc_id)

    def list_nonconformances(self) -> list[Nonconformance]:
        return self.db.list_nonconformances()

    def close_nonconformance(self, nc_id: int) -> bool:
        return self.db.update_nonconformance_status(nc_id, "closed")

    # ---- CAPAs -------------------------------------------------------------

    def create_capa(
        self,
        capa_number: str,
        title: str,
        description: str,
        root_cause: Optional[str] = None,
        related_nc_id: Optional[int] = None,
        responsible: Optional[str] = None,
        due_date: Optional[str] = None,
    ) -> CAPA:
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
        )
        capa.id = self.db.add_capa(capa)
        return capa

    def get_capa(self, capa_id: int) -> Optional[CAPA]:
        return self.db.get_capa(capa_id)

    # ---- Documents ---------------------------------------------------------

    def create_document(
        self,
        doc_number: str,
        title: str,
        revision: str,
        owner: Optional[str] = None,
        content: str = "",
    ) -> Document:
        doc = Document(
            doc_number=doc_number,
            title=title,
            revision=revision,
            status="draft",
            owner=owner,
            content=content,
        )
        doc.id = self.db.add_document(doc)
        return doc

    # ---- Audits ------------------------------------------------------------

    def create_audit(
        self,
        audit_number: str,
        title: str,
        audit_type: str,
        scope: Optional[str] = None,
        auditor: Optional[str] = None,
    ) -> Audit:
        if audit_type not in ("internal", "supplier", "customer"):
            raise ValueError(f"Invalid audit_type: {audit_type}")
        audit = Audit(
            audit_number=audit_number,
            title=title,
            audit_type=audit_type,
            status="planned",
            scope=scope,
            auditor=auditor,
        )
        audit.id = self.db.add_audit(audit)
        return audit

    # ---- Findings ----------------------------------------------------------

    def create_finding(
        self,
        audit_id: int,
        description: str,
        severity: str,
        nc_id: Optional[int] = None,
        due_date: Optional[str] = None,
    ) -> Finding:
        if severity not in ("minor", "major", "critical"):
            raise ValueError(f"Invalid severity: {severity}")
        finding = Finding(
            audit_id=audit_id,
            description=description,
            severity=severity,
            status="open",
            nc_id=nc_id,
            due_date=due_date,
        )
        finding.id = self.db.add_finding(finding)
        return finding
