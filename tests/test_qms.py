"""Test suite for the Automotive QMS.

Uses a temporary SQLite database per test so tests are isolated and
run without any external services.
"""

from __future__ import annotations

import os
import tempfile
import unittest

from qms.core import QMSCore
from qms.database import QMSDatabase


class QMSCoreTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = QMSDatabase(db_path=self.tmp.name)
        self.db.init_schema()
        self.core = QMSCore(self.db)
        # Bootstrap an admin user to perform write operations
        self.admin = self.core.register_user(
            username="admin",
            email="admin@example.com",
            password="Secret123!",
            role="admin",
            created_by=None,
        )

    def tearDown(self) -> None:
        self.db.close()
        os.unlink(self.tmp.name)

    # ---- Nonconformances -------------------------------------------------

    def test_create_and_get_nonconformance(self) -> None:
        nc = self.core.create_nonconformance(
            nc_number="NC-001",
            title="Brake torque out of tolerance",
            description="Measured torque 12 Nm, spec 10 +/- 1 Nm.",
            severity="major",
            user_id=self.admin.id,
            responsible="J. Doe",
            product="Brake assembly",
            process="Assembly",
        )
        self.assertIsNotNone(nc.id)
        self.assertEqual(nc.nc_number, "NC-001")
        self.assertEqual(nc.severity, "major")
        self.assertEqual(nc.status, "open")
        self.assertEqual(nc.created_by, self.admin.id)
        self.assertIsNotNone(nc.created_at)

        fetched = self.core.get_nonconformance(nc.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.nc_number, "NC-001")
        self.assertEqual(fetched.description, nc.description)
        self.assertEqual(fetched.created_by, self.admin.id)

    def test_list_nonconformances(self) -> None:
        self.core.create_nonconformance(
            nc_number="NC-001", title="One", description="d", severity="minor",
            user_id=self.admin.id,
        )
        self.core.create_nonconformance(
            nc_number="NC-002", title="Two", description="d", severity="critical",
            user_id=self.admin.id,
        )
        ncs = self.core.list_nonconformances()
        self.assertEqual(len(ncs), 2)

    def test_close_nonconformance(self) -> None:
        nc = self.core.create_nonconformance(
            nc_number="NC-003", title="Three", description="d", severity="minor",
            user_id=self.admin.id,
        )
        self.assertTrue(self.core.close_nonconformance(nc.id, self.admin.id))
        fetched = self.core.get_nonconformance(nc.id)
        self.assertEqual(fetched.status, "closed")

    def test_close_missing_nonconformance_returns_false(self) -> None:
        self.assertFalse(self.core.close_nonconformance(99999, self.admin.id))

    def test_invalid_severity_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.core.create_nonconformance(
                nc_number="NC-X", title="T", description="d", severity="extreme",
                user_id=self.admin.id,
            )

    def test_permission_denied_for_operator(self) -> None:
        operator = self.core.register_user(
            username="oper",
            email="oper@example.com",
            password="Secret123!",
            role="operator",
            created_by=self.admin.id,
        )
        with self.assertRaises(PermissionError):
            self.core.create_nonconformance(
                nc_number="NC-OP", title="T", description="d", severity="minor",
                user_id=operator.id,
            )

    # ---- CAPAs -----------------------------------------------------------

    def test_create_capa(self) -> None:
        nc = self.core.create_nonconformance(
            nc_number="NC-004", title="Four", description="d", severity="minor",
            user_id=self.admin.id,
        )
        capa = self.core.create_capa(
            capa_number="CAPA-001",
            title="Investigate gauge",
            description="Gauge calibration drift.",
            user_id=self.admin.id,
            related_nc_id=nc.id,
            responsible="G. Smith",
        )
        self.assertIsNotNone(capa.id)
        self.assertEqual(capa.status, "open")
        self.assertEqual(capa.related_nc_id, nc.id)
        self.assertEqual(capa.created_by, self.admin.id)

        fetched = self.core.get_capa(capa.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.capa_number, "CAPA-001")

    # ---- Documents -------------------------------------------------------

    def test_create_document(self) -> None:
        doc = self.core.create_document(
            doc_number="DOC-001",
            title="Quality Manual",
            revision="A",
            user_id=self.admin.id,
            owner="QA Manager",
            content="Manual content",
        )
        self.assertIsNotNone(doc.id)
        self.assertEqual(doc.status, "draft")
        self.assertEqual(doc.revision, "A")
        self.assertEqual(doc.created_by, self.admin.id)

    # ---- Audits ----------------------------------------------------------

    def test_create_audit(self) -> None:
        audit = self.core.create_audit(
            audit_number="AUD-001",
            title="Supplier audit",
            audit_type="supplier",
            user_id=self.admin.id,
            auditor="A. Auditor",
        )
        self.assertIsNotNone(audit.id)
        self.assertEqual(audit.status, "planned")
        self.assertEqual(audit.audit_type, "supplier")

    def test_invalid_audit_type_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.core.create_audit(
                audit_number="AUD-X", title="T", audit_type="external",
                user_id=self.admin.id,
            )

    # ---- Findings --------------------------------------------------------

    def test_create_finding(self) -> None:
        audit = self.core.create_audit(
            audit_number="AUD-002", title="Internal audit", audit_type="internal",
            user_id=self.admin.id,
        )
        nc = self.core.create_nonconformance(
            nc_number="NC-005", title="Five", description="d", severity="major",
            user_id=self.admin.id,
        )
        finding = self.core.create_finding(
            audit_id=audit.id,
            description="Missing record retention evidence.",
            severity="major",
            user_id=self.admin.id,
            nc_id=nc.id,
        )
        self.assertIsNotNone(finding.id)
        self.assertEqual(finding.audit_id, audit.id)
        self.assertEqual(finding.nc_id, nc.id)
        self.assertEqual(finding.status, "open")


if __name__ == "__main__":
    unittest.main()
