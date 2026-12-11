"""Tests for the full aftermarket-parts QMS modules, business rules, SPC and web UI."""

from __future__ import annotations

import io
import os
import re
import tempfile
import unittest
from urllib.parse import urlencode

from qms.core import QMSCore
from qms.database import QMSDatabase
from qms.entities.development import PPAP_ELEMENTS
from qms.records import RecordService, ValidationError, WorkflowError
from qms.registry import ENTITIES, schema_sql
from qms.rules import action_priority, supplier_score
from qms.spc import analyze


class Base(unittest.TestCase):
    def setUp(self) -> None:
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db = QMSDatabase(self.path)
        self.db.init_schema()
        self.core = QMSCore(self.db)
        self.svc = RecordService(self.core)
        self.admin = self.core.register_user("admin", "a@x.com", "Admin123!", "admin").id
        self.qe = self.core.register_user("qe", "qe@x.com", "Qe123456!", "quality_engineer", self.admin).id
        self.op = self.core.register_user("op", "op@x.com", "Op123456!", "operator", self.admin).id

    def tearDown(self) -> None:
        self.db.close()
        os.unlink(self.path)

    def c(self, key, data, user=None):
        return self.svc.create(key, data, user or self.admin)

    def product(self, **kw):
        return self.c("products", {"part_number": kw.pop("pn", "BR-1"), "name": "Rotor", "category": "brakes", **kw})

    def active_product(self):
        p = self.product()
        ppap = self.c("ppap_submissions", {"product_id": p["id"], "submission_level": "1",
                                           "reason": "new_part", "elements_complete": "psw"})
        self.svc.transition("products", p["id"], "ppap_pending", self.admin)
        self.svc.transition("ppap_submissions", ppap["id"], "submitted", self.admin)
        self.svc.transition("ppap_submissions", ppap["id"], "approved", self.admin)
        return self.svc.require("products", p["id"])


class RegistryTests(Base):
    def test_all_modules_have_tables(self):
        tables = {r[0] for r in self.db.connect().execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for e in ENTITIES:
            self.assertIn(e.table, tables)
        self.assertIn("CREATE TABLE IF NOT EXISTS scars", schema_sql())

    def test_out_of_scope_modules_absent(self):
        keys = " ".join(e.key for e in ENTITIES)
        for word in ("shipping", "shipment", "receiving", "inventory", "warehouse"):
            self.assertNotIn(word, keys)

    def test_init_schema_idempotent(self):
        self.db.init_schema()
        self.db.init_schema()


class RecordTests(Base):
    def test_autonumber_and_audit(self):
        cus = self.c("customers", {"name": "Acme", "customer_type": "fleet"})
        self.assertRegex(cus["customer_code"], r"^CUS-\d{4}-0001$")
        self.assertEqual(cus["status"], "active")
        log = self.core.get_audit_log_for_record("customers", cus["id"])
        self.assertEqual(log[0].action, "CREATE")
        self.assertEqual(log[0].changed_by, self.admin)

    def test_validation(self):
        with self.assertRaises(ValidationError):
            self.c("customers", {"name": "X", "customer_type": "bogus"})
        with self.assertRaises(ValidationError):
            self.c("customers", {"customer_type": "fleet"})
        with self.assertRaises(ValidationError):
            self.c("products", {"part_number": "P", "name": "n", "category": "brakes", "customer_id": 999})
        with self.assertRaises(ValidationError):
            self.c("customers", {"name": "X", "customer_type": "fleet", "not_a_field": 1})

    def test_permissions(self):
        with self.assertRaises(PermissionError):
            self.c("products", {"part_number": "P", "name": "n", "category": "brakes"}, self.op)
        p = self.product()
        self.svc.transition("products", p["id"], "ppap_pending", self.qe)
        with self.assertRaises(PermissionError):  # release requires quality manager
            self.svc.transition("products", p["id"], "active", self.qe)

    def test_update_audited_with_old_values(self):
        p = self.product()
        self.svc.update("products", p["id"], {"name": "Rotor v2"}, self.qe, "typo")
        upd = [l for l in self.core.get_audit_log_for_record("products", p["id"]) if l.action == "UPDATE"][-1]
        self.assertIn("Rotor", upd.old_values)
        self.assertIn("Rotor v2", upd.new_values)
        self.assertEqual(upd.reason, "typo")

    def test_invalid_transition_and_reason(self):
        p = self.product()
        with self.assertRaises(WorkflowError):
            self.svc.transition("products", p["id"], "on_hold", self.admin)
        with self.assertRaises(WorkflowError):
            self.svc.transition("products", p["id"], "obsolete", self.admin)  # reason required
        self.svc.transition("products", p["id"], "obsolete", self.admin, "superseded")
        with self.assertRaises(WorkflowError):  # obsolete records are locked
            self.svc.update("products", p["id"], {"name": "x"}, self.admin)

    def test_legacy_core_records_visible(self):
        nc = self.core.create_nonconformance("NC-1", "t", "d", "minor", self.admin)
        self.assertEqual(self.svc.require("nonconformances", nc.id)["nc_number"], "NC-1")


class RuleTests(Base):
    def test_ppap_gates_product_release(self):
        p = self.product()
        self.svc.transition("products", p["id"], "ppap_pending", self.admin)
        with self.assertRaises(WorkflowError):
            self.svc.transition("products", p["id"], "active", self.admin)
        ppap = self.c("ppap_submissions", {"product_id": p["id"], "submission_level": "3",
                                           "reason": "new_part", "elements_complete": "psw,pfmea"})
        with self.assertRaises(WorkflowError):
            self.svc.transition("ppap_submissions", ppap["id"], "submitted", self.admin)
        self.svc.update("ppap_submissions", ppap["id"], {"elements_complete": ",".join(PPAP_ELEMENTS)}, self.admin)
        self.svc.transition("ppap_submissions", ppap["id"], "submitted", self.admin)
        self.svc.transition("ppap_submissions", ppap["id"], "approved", self.admin)
        self.assertEqual(self.svc.require("products", p["id"])["status"], "active")

    def test_pfmea_rpn_ap_and_release(self):
        pf = self.c("pfmeas", {"title": "t", "product_id": self.product()["id"]})
        item = self.c("pfmea_items", {"pfmea_id": pf["id"], "process_step": "OP10", "failure_mode": "crack",
                                      "effect": "loss of braking", "cause": "c", "severity": 10, "occurrence": 5, "detection": 6})
        self.assertEqual(item["rpn"], 300)
        self.assertEqual(item["action_priority"], "H")
        self.assertEqual(item["classification"], "CC")
        with self.assertRaises(ValidationError):
            self.c("pfmea_items", {"pfmea_id": pf["id"], "process_step": "x", "failure_mode": "x", "effect": "x",
                                   "cause": "x", "severity": 11, "occurrence": 1, "detection": 1})
        self.svc.transition("pfmeas", pf["id"], "in_review", self.admin)
        with self.assertRaises(WorkflowError):  # H item lacks recommended action
            self.svc.transition("pfmeas", pf["id"], "released", self.admin)
        self.svc.update("pfmea_items", item["id"], {"recommended_action": "add NDT"}, self.admin)
        self.svc.transition("pfmeas", pf["id"], "released", self.admin)
        self.assertEqual(action_priority(2, 2, 2), "L")

    def test_control_plan_must_cover_special_characteristics(self):
        p = self.product()
        pf = self.c("pfmeas", {"title": "t", "product_id": p["id"]})
        item = self.c("pfmea_items", {"pfmea_id": pf["id"], "process_step": "OP10", "failure_mode": "thin",
                                      "effect": "e", "cause": "c", "severity": 7, "occurrence": 2, "detection": 2,
                                      "classification": "SC"})
        cp = self.c("control_plans", {"title": "cp", "product_id": p["id"], "pfmea_id": pf["id"]})
        self.svc.transition("control_plans", cp["id"], "in_review", self.admin)
        with self.assertRaises(WorkflowError):  # no items
            self.svc.transition("control_plans", cp["id"], "released", self.admin)
        row = {"control_plan_id": cp["id"], "operation_no": "10", "process_step": "turn", "characteristic": "OD",
               "specification": "x", "measurement_method": "cal", "sample_size": "5", "frequency": "1/h", "reaction_plan": "stop"}
        self.c("control_plan_items", row)
        with self.assertRaises(WorkflowError):  # SC item not covered
            self.svc.transition("control_plans", cp["id"], "released", self.admin)
        ci = self.c("control_plan_items", {**row, "characteristic": "thk", "pfmea_item_id": item["id"]})
        self.assertEqual(ci["special_characteristic"], "SC")
        self.svc.transition("control_plans", cp["id"], "released", self.admin)

    def test_ncr_closure_requires_mrb_and_capa(self):
        nc = self.c("nonconformances", {"title": "t", "description": "d", "severity": "major", "quantity_affected": 10})
        self.assertRegex(nc["nc_number"], r"^NCR-")
        with self.assertRaises(WorkflowError):
            self.svc.transition("nonconformances", nc["id"], "closed", self.admin)
        mrb = self.c("mrb_dispositions", {"nc_id": nc["id"], "disposition": "use_as_is", "quantity": 10, "justification": "j"})
        self.assertEqual(mrb["customer_approval_required"], 1)
        self.assertEqual(self.svc.require("nonconformances", nc["id"])["status"], "investigation")
        with self.assertRaises(WorkflowError):  # customer approval reference missing
            self.svc.transition("nonconformances", nc["id"], "closed", self.admin)
        self.svc.update("mrb_dispositions", mrb["id"], {"customer_approval_reference": "DEV-1"}, self.admin)
        with self.assertRaises(WorkflowError):  # major requires CAPA
            self.svc.transition("nonconformances", nc["id"], "closed", self.admin)
        self.c("capas", {"title": "c", "description": "d", "related_nc_id": nc["id"]})
        closed = self.svc.transition("nonconformances", nc["id"], "closed", self.admin)
        self.assertIsNotNone(closed["closed_date"])

    def test_capa_8d_flow(self):
        capa = self.c("capas", {"title": "c", "description": "d"})
        self.svc.transition("capas", capa["id"], "in_progress", self.admin)
        with self.assertRaises(WorkflowError):
            self.svc.transition("capas", capa["id"], "verified", self.admin)
        self.svc.update("capas", capa["id"], {"root_cause": "rc"}, self.admin)
        act = self.c("capa_actions", {"capa_id": capa["id"], "action_type": "corrective", "description": "x", "owner": "me"})
        with self.assertRaises(WorkflowError):
            self.svc.transition("capas", capa["id"], "verified", self.admin)
        self.svc.transition("capa_actions", act["id"], "done", self.admin)
        self.svc.transition("capas", capa["id"], "verified", self.admin)
        with self.assertRaises(WorkflowError):
            self.svc.transition("capas", capa["id"], "closed", self.admin)
        self.svc.update("capas", capa["id"], {"effectiveness_check": "no recurrence 3 months"}, self.admin)
        self.svc.transition("capa_actions", act["id"], "verified", self.admin)
        self.assertEqual(self.svc.transition("capas", capa["id"], "closed", self.admin)["status"], "closed")

    def test_complaint_safety_escalation_and_due(self):
        cus = self.c("customers", {"name": "A", "customer_type": "retail_chain"})
        cc = self.c("complaints", {"title": "t", "customer_id": cus["id"], "complaint_type": "safety",
                                   "severity": "minor", "description": "d", "received_date": "2026-01-10"})
        self.assertEqual(cc["severity"], "critical")
        self.assertEqual(cc["safety_related"], 1)
        self.assertEqual(cc["response_due"], "2026-01-11")
        self.svc.transition("complaints", cc["id"], "evaluation", self.admin)
        with self.assertRaises(WorkflowError):
            self.svc.transition("complaints", cc["id"], "response_sent", self.admin)

    def test_scar_stage_gates(self):
        sup = self.c("suppliers", {"name": "S", "commodity": "castings"})
        scar = self.c("scars", {"supplier_id": sup["id"], "title": "t", "problem_description": "p"})
        self.assertIsNotNone(scar["response_due"])
        self.svc.transition("scars", scar["id"], "containment", self.admin)
        with self.assertRaises(WorkflowError):
            self.svc.transition("scars", scar["id"], "root_cause", self.admin)

    def test_supplier_scorecard_and_downgrade(self):
        self.assertEqual(supplier_score(0, 100, 10, 0), (100.0, "A"))
        sup = self.c("suppliers", {"name": "S", "commodity": "c", "certification": "iso_9001"})
        self.svc.transition("suppliers", sup["id"], "approved", self.admin)
        ev = self.c("supplier_evaluations", {"supplier_id": sup["id"], "period": "Q1", "quality_ppm": 5000,
                                             "delivery_performance_pct": 60, "responsiveness": 2})
        self.assertEqual(ev["rating"], "D")
        self.assertEqual(self.svc.require("suppliers", sup["id"])["status"], "conditional")
        lab = self.c("suppliers", {"name": "L", "commodity": "cal", "supplier_type": "calibration_lab"})
        with self.assertRaises(WorkflowError):
            self.svc.transition("suppliers", lab["id"], "approved", self.admin)

    def test_calibration_updates_gauge_and_blocks_use(self):
        g = self.c("calibration_equipment", {"description": "cal", "equipment_type": "caliper", "calibration_interval_days": 30})
        self.c("calibration_records", {"equipment_id": g["id"], "result": "pass", "standard_used": "GB",
                                       "performed_by": "x", "calibration_date": "2026-01-01"})
        self.assertEqual(self.svc.require("calibration_equipment", g["id"])["next_due_date"], "2026-01-31")
        with self.assertRaises(ValidationError):
            self.c("calibration_records", {"equipment_id": g["id"], "result": "fail", "standard_used": "GB", "performed_by": "x"})
        self.c("calibration_records", {"equipment_id": g["id"], "result": "fail", "standard_used": "GB",
                                       "performed_by": "x", "impact_assessment": "recall check"})
        self.assertEqual(self.svc.require("calibration_equipment", g["id"])["status"], "out_of_calibration")
        fai = self.c("fai_reports", {"product_id": self.product()["id"], "trigger": "new_part"})
        with self.assertRaises(WorkflowError):
            self.c("fai_characteristics", {"fai_id": fai["id"], "balloon_no": "1", "characteristic": "x",
                                           "equipment_id": g["id"], "measured_value": 1})

    def test_fai_and_lot_release(self):
        p = self.active_product()
        lot = self.c("production_lots", {"product_id": p["id"], "quantity_produced": 100})
        with self.assertRaises(WorkflowError):  # no approved FAI
            self.svc.transition("production_lots", lot["id"], "released", self.admin)
        fai = self.c("fai_reports", {"product_id": p["id"], "trigger": "new_part"})
        self.svc.transition("fai_reports", fai["id"], "in_inspection", self.admin)
        ch = self.c("fai_characteristics", {"fai_id": fai["id"], "balloon_no": "1", "characteristic": "OD",
                                            "lsl": 9.9, "usl": 10.1, "measured_value": 10.3})
        self.assertEqual(ch["result"], "fail")
        with self.assertRaises(WorkflowError):
            self.svc.transition("fai_reports", fai["id"], "approved", self.admin)
        self.svc.update("fai_characteristics", ch["id"], {"measured_value": 10.0}, self.admin)
        self.svc.transition("fai_reports", fai["id"], "approved", self.admin)
        nc = self.c("nonconformances", {"title": "t", "description": "d", "severity": "minor", "lot_id": lot["id"]})
        with self.assertRaises(WorkflowError):  # open NCR on lot
            self.svc.transition("production_lots", lot["id"], "released", self.admin)
        self.svc.transition("nonconformances", nc["id"], "closed", self.admin)
        self.svc.transition("production_lots", lot["id"], "released", self.admin)

    def test_spc_subgroup_and_auto_ncr(self):
        ch = self.c("spc_characteristics", {"name": "thk", "product_id": self.product()["id"], "subgroup_size": 3,
                                            "lsl": 9.0, "usl": 11.0})
        with self.assertRaises(ValidationError):
            self.c("spc_subgroups", {"characteristic_id": ch["id"], "sample_time": "t", "measurements": "10,10"}, self.op)
        sg = self.c("spc_subgroups", {"characteristic_id": ch["id"], "sample_time": "t", "measurements": "10, 10.2, 9.8"}, self.op)
        self.assertAlmostEqual(sg["subgroup_range"], 0.4)
        self.c("spc_subgroups", {"characteristic_id": ch["id"], "sample_time": "t2", "measurements": "10, 12, 10"}, self.op)
        ncs = self.svc.list("nonconformances", {"source": "spc"})
        self.assertEqual(len(ncs), 1)

    def test_spc_math(self):
        groups = [[10.0, 10.1, 9.9, 10.0, 10.05]] * 4 + [[10.02, 9.98, 10.0, 10.1, 9.95]] * 4
        res = analyze(groups, "xbar_r", 9.5, 10.5)
        self.assertIsNotNone(res.ucl)
        self.assertGreater(res.cpk, 1.33)
        self.assertTrue(res.in_control)
        res = analyze([[10.0]] * 3 + [[10.01], [9.99]] * 5 + [[13.0]], "i_mr", 9, 11)
        self.assertTrue(any("Rule 1" in r for _, r in res.violations))
        self.assertEqual(res.out_of_spec, 1)

    def test_training_expiry_and_document_revision(self):
        course = self.c("training_courses", {"title": "t", "course_type": "classroom", "retraining_interval_months": 12})
        tr = self.c("training_records", {"course_id": course["id"], "employee_name": "P", "completion_date": "2026-01-31"})
        self.assertEqual(tr["expiry_date"], "2027-01-31")
        doc = self.c("documents", {"doc_number": "QP-1", "title": "t", "revision": "A"})
        doc = self.svc.transition("documents", doc["id"], "issued", self.admin)
        self.assertEqual(doc["approved_by"], self.admin)
        self.assertIsNotNone(doc["review_due_date"])
        doc = self.svc.transition("documents", doc["id"], "draft", self.admin, "update")
        self.assertEqual(doc["revision"], "B")

    def test_audit_finding_and_management_review(self):
        aud = self.c("audits", {"title": "LPA", "audit_type": "internal"})
        self.svc.transition("audits", aud["id"], "in_progress", self.admin)
        with self.assertRaises(WorkflowError):
            self.svc.transition("audits", aud["id"], "completed", self.admin)
        f = self.c("findings", {"audit_id": aud["id"], "description": "d", "severity": "major"})
        with self.assertRaises(WorkflowError):
            self.svc.transition("findings", f["id"], "closed", self.admin)
        mr = self.c("management_reviews", {"review_date": "2026-12-01"})
        mr = self.svc.transition("management_reviews", mr["id"], "held", self.admin)
        self.assertIn("open_ncrs", mr["kpi_snapshot"])
        with self.assertRaises(WorkflowError):
            self.svc.transition("management_reviews", mr["id"], "closed", self.admin)


class SeedAndWebTests(Base):
    def test_seed_and_web_pages(self):
        from qms.seed import seed_demo
        from qms.web import QMSWebApp

        self.db.close()
        os.unlink(self.path)
        db = QMSDatabase(self.path)
        db.init_schema()
        seed_demo(QMSCore(db))
        db.close()
        app = QMSWebApp(self.path)

        def call(method, path, data=None, cookie=""):
            body = urlencode(data or {}, doseq=True).encode()
            path, _, qs = path.partition("?")
            env = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": qs, "HTTP_COOKIE": cookie,
                   "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body)}
            out = {}
            html = b"".join(app(env, lambda s, h: out.update(status=s, headers=dict(h)))).decode()
            return out["status"], out["headers"], html

        self.assertTrue(call("GET", "/")[0].startswith("303"))
        st, hd, _ = call("POST", "/login", {"username": "qmanager", "password": "ChangeMe123!"})
        cookie = hd["Set-Cookie"].split(";")[0]
        for e in ENTITIES:
            st, _, html = call("GET", f"/m/{e.key}", cookie=cookie)
            self.assertTrue(st.startswith("200"), e.key)
        for p in ("/", "/due", "/audit-log", "/users", "/m/spc_characteristics/1/chart",
                  "/m/production_lots/1/trace", "/m/products/1", "/m/capas/1", "/m/products/new"):
            st, _, html = call("GET", p, cookie=cookie)
            self.assertTrue(st.startswith("200"), p)
        self.assertTrue(call("POST", "/m/capas/1/transition", {"target": "in_progress"}, cookie)[0].startswith("403"))
        csrf = re.search(r'name="csrf" value="([^"]+)"', call("GET", "/m/capas/1", cookie=cookie)[2]).group(1)
        st, hd, _ = call("POST", "/m/capas/1/transition", {"target": "in_progress", "csrf": csrf}, cookie)
        self.assertTrue(st.startswith("303"))
        self.assertEqual(self.svc.require("capas", 1)["status"], "in_progress")


if __name__ == "__main__":
    unittest.main()
