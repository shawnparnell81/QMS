"""Tests for user management, authentication, authorization, and audit trail.

Uses a temporary SQLite database per test so tests are isolated and
run without any external services.
"""

from __future__ import annotations

import os
import tempfile
import unittest

from qms.core import QMSCore, hash_password, verify_password
from qms.database import QMSDatabase


class UserAccessTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = QMSDatabase(db_path=self.tmp.name)
        self.db.init_schema()
        self.core = QMSCore(self.db)
        self.admin = self.core.register_user(
            username="admin",
            email="admin@example.com",
            password="Admin123!",
            role="admin",
            created_by=None,
        )

    def tearDown(self) -> None:
        self.db.close()
        os.unlink(self.tmp.name)

    # ---- password hashing ------------------------------------------------

    def test_password_hash_is_not_plaintext(self) -> None:
        hashed = hash_password("Secret123!")
        self.assertNotEqual(hashed, "Secret123!")
        self.assertTrue(hashed.startswith("$pbkdf2-sha256$"))
        self.assertTrue(verify_password("Secret123!", hashed))
        self.assertFalse(verify_password("Wrong!", hashed))

    def test_same_password_different_salt(self) -> None:
        h1 = hash_password("Secret123!")
        h2 = hash_password("Secret123!")
        self.assertNotEqual(h1, h2)  # random salt per hash

    # ---- user registration ----------------------------------------------

    def test_register_user(self) -> None:
        user = self.core.register_user(
            username="qengineer",
            email="qe@example.com",
            password="Qe123!",
            role="quality_engineer",
            created_by=self.admin.id,
        )
        self.assertIsNotNone(user.id)
        self.assertEqual(user.username, "qengineer")
        self.assertEqual(user.role, "quality_engineer")
        self.assertTrue(user.is_active)
        self.assertIsNotNone(user.created_at)
        self.assertEqual(user.created_by, self.admin.id)

    def test_duplicate_username_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.core.register_user(
                username="admin",
                email="other@example.com",
                password="X123!",
                role="operator",
                created_by=self.admin.id,
            )

    def test_invalid_role_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.core.register_user(
                username="bad",
                email="bad@example.com",
                password="X123!",
                role="superuser",
                created_by=self.admin.id,
            )

    # ---- authentication --------------------------------------------------

    def test_authenticate_valid(self) -> None:
        user = self.core.authenticate("admin", "Admin123!")
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "admin")

    def test_authenticate_wrong_password(self) -> None:
        user = self.core.authenticate("admin", "Wrong!")
        self.assertIsNone(user)

    def test_authenticate_inactive_user(self) -> None:
        self.core.register_user(
            username="inactive",
            email="in@example.com",
            password="I123!",
            role="operator",
            created_by=self.admin.id,
        )
        self.core.deactivate_user(user_id=2, updated_by=self.admin.id)
        self.assertIsNone(self.core.authenticate("inactive", "I123!"))

    # ---- authorization ---------------------------------------------------

    def test_has_permission_admin(self) -> None:
        self.assertTrue(self.core.has_permission(self.admin.id, "create_user"))
        self.assertTrue(self.core.has_permission(self.admin.id, "view_audit_log"))

    def test_operator_cannot_create_nc(self) -> None:
        operator = self.core.register_user(
            username="oper",
            email="oper@example.com",
            password="Op123!",
            role="operator",
            created_by=self.admin.id,
        )
        self.assertFalse(self.core.has_permission(operator.id, "create_nc"))
        with self.assertRaises(PermissionError):
            self.core.create_nonconformance(
                nc_number="NC-OP",
                title="T",
                description="d",
                severity="minor",
                user_id=operator.id,
            )

    def test_quality_engineer_can_create_nc(self) -> None:
        qe = self.core.register_user(
            username="qe",
            email="qe@example.com",
            password="Qe123!",
            role="quality_engineer",
            created_by=self.admin.id,
        )
        self.assertTrue(self.core.has_permission(qe.id, "create_nc"))
        nc = self.core.create_nonconformance(
            nc_number="NC-QE", title="T", description="d", severity="minor",
            user_id=qe.id,
        )
        self.assertIsNotNone(nc.id)

    # ---- user update / deactivation --------------------------------------

    def test_update_user_role(self) -> None:
        user = self.core.register_user(
            username="upd",
            email="upd@example.com",
            password="U123!",
            role="operator",
            created_by=self.admin.id,
        )
        updated = self.core.update_user(
            user_id=user.id, role="quality_engineer", updated_by=self.admin.id
        )
        self.assertEqual(updated.role, "quality_engineer")

    def test_deactivate_last_admin_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.core.deactivate_user(user_id=self.admin.id, updated_by=self.admin.id)

    # ---- audit trail -----------------------------------------------------

    def test_audit_log_created_on_nc_create(self) -> None:
        nc = self.core.create_nonconformance(
            nc_number="NC-AUD", title="T", description="d", severity="minor",
            user_id=self.admin.id,
        )
        logs = self.core.get_audit_log_for_record("nonconformances", nc.id)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].action, "CREATE")
        self.assertEqual(logs[0].changed_by, self.admin.id)
        self.assertIsNotNone(logs[0].changed_at)
        new_vals = logs[0].new_values
        self.assertIsNotNone(new_vals)
        self.assertIn("NC-AUD", new_vals)

    def test_audit_log_recorded_on_nc_update(self) -> None:
        nc = self.core.create_nonconformance(
            nc_number="NC-AUD2", title="Original", description="d", severity="minor",
            user_id=self.admin.id,
        )
        self.core.update_nonconformance(
            nc_id=nc.id, user_id=self.admin.id, title="Updated",
            reason="typo fix",
        )
        logs = self.core.get_audit_log_for_record("nonconformances", nc.id)
        self.assertEqual(len(logs), 2)
        self.assertEqual(logs[1].action, "UPDATE")
        self.assertEqual(logs[1].changed_by, self.admin.id)
        self.assertIsNotNone(logs[1].reason)
        self.assertIn("typo fix", logs[1].reason)

    def test_operator_cannot_view_audit_log(self) -> None:
        operator = self.core.register_user(
            username="oper2",
            email="oper2@example.com",
            password="Op123!",
            role="operator",
            created_by=self.admin.id,
        )
        self.assertFalse(self.core.has_permission(operator.id, "view_audit_log"))

    def test_record_attribution_fields(self) -> None:
        nc = self.core.create_nonconformance(
            nc_number="NC-ATTR", title="T", description="d", severity="minor",
            user_id=self.admin.id,
        )
        self.assertEqual(nc.created_by, self.admin.id)
        self.assertIsNotNone(nc.created_at)
        self.assertEqual(nc.updated_by, self.admin.id)
        self.assertIsNotNone(nc.updated_at)


if __name__ == "__main__":
    unittest.main()
