"""Demo data for an aftermarket brake / suspension parts manufacturer."""

from __future__ import annotations

import random

from qms.core import QMSCore, _today
from qms.records import RecordService, add_days

DEMO_PASSWORD = "ChangeMe123!"


def seed_demo(core: QMSCore) -> dict:
    if core.list_users():
        raise ValueError("Database already has users; seed-demo only runs on an empty database")
    svc = RecordService(core)
    admin = core.register_user("admin", "admin@example.com", DEMO_PASSWORD, "admin")
    users = {"admin": admin}
    for name, role in (("qmanager", "quality_manager"), ("qengineer", "quality_engineer"),
                       ("supervisor", "production_supervisor"), ("auditor", "auditor"), ("operator", "operator")):
        users[name] = core.register_user(name, f"{name}@example.com", DEMO_PASSWORD, role, admin.id)
    qm, qe = users["qmanager"].id, users["qengineer"].id
    c = lambda k, d, u=qe: svc.create(k, d, u)  # noqa: E731
    t = lambda k, r, s, u=qm, reason=None: svc.transition(k, r["id"], s, u, reason)  # noqa: E731

    cust = c("customers", {"name": "National Auto Parts Distributors", "customer_type": "program_distributor",
                           "customer_specific_requirements": "Level 3 PPAP; 24h notification of suspect product."})
    c("customers", {"name": "QuickLube Fleet Services", "customer_type": "fleet"})
    rotor = c("products", {"part_number": "BR-31245", "name": "Front Brake Rotor, Vented 320mm", "category": "brakes",
                           "customer_id": cust["id"], "material": "G3000 grey iron", "safety_critical": 1,
                           "oe_cross_reference": "OE 40206-XXXX", "vehicle_application": "2015-2022 midsize pickup",
                           "regulatory_requirements": "FMVSS 135 (system), SAE J431"})
    arm = c("products", {"part_number": "SU-88710", "name": "Lower Control Arm w/ Ball Joint",
                         "category": "suspension_steering", "customer_id": cust["id"], "safety_critical": 1})
    sup = c("suppliers", {"name": "Midwest Foundry Inc.", "commodity": "grey iron castings",
                          "supplier_type": "material", "certification": "iatf_16949", "risk_level": "medium",
                          "certificate_expiry": add_days(_today(), 20)})
    t("suppliers", sup, "approved")
    lab = c("suppliers", {"name": "Precision Cal Labs", "commodity": "calibration", "supplier_type": "calibration_lab",
                          "certification": "iso_17025", "risk_level": "low"})
    t("suppliers", lab, "approved")
    c("supplier_evaluations", {"supplier_id": sup["id"], "period": "2026-Q3", "quality_ppm": 120,
                               "delivery_performance_pct": 96, "responsiveness": 8})

    gauge = c("calibration_equipment", {"description": "Digital caliper 0-300mm", "equipment_type": "caliper",
                                        "location": "Machining cell 2", "calibration_interval_days": 365})
    c("calibration_records", {"equipment_id": gauge["id"], "result": "pass", "standard_used": "Gauge block set GB-01",
                              "performed_by": "Precision Cal Labs", "certificate_number": "PCL-7781", "msa_grr_pct": 8.5})
    old = c("calibration_equipment", {"description": "Torque wrench 20-100 Nm", "equipment_type": "torque_wrench",
                                      "location": "Assembly", "calibration_interval_days": 180})
    c("calibration_records", {"equipment_id": old["id"], "result": "pass", "standard_used": "Torque analyzer TA-1",
                              "performed_by": "J. Smith", "calibration_date": add_days(_today(), -190)})

    pf = c("pfmeas", {"title": "Rotor machining & balancing", "product_id": rotor["id"],
                      "team": "QE, Manufacturing Eng, Production", "next_review_date": add_days(_today(), 300)})
    pi1 = c("pfmea_items", {"pfmea_id": pf["id"], "process_step": "OP20 Finish turn braking surface",
                            "failure_mode": "Rotor thickness variation (DTV) too high", "effect": "Brake pulsation, customer complaint",
                            "severity": 7, "cause": "Worn insert / chuck runout", "occurrence": 4,
                            "detection": 5, "classification": "SC", "recommended_action": "Add in-process DTV gauge",
                            "prevention_controls": "Insert change every 500 pcs"})
    pi2 = c("pfmea_items", {"pfmea_id": pf["id"], "process_step": "OP30 Balance", "failure_mode": "Minimum thickness under spec",
                            "effect": "Reduced braking performance / cracking", "severity": 9, "cause": "Over-machining",
                            "occurrence": 2, "detection": 3, "recommended_action": "100% thickness check with go/no-go"})
    t("pfmeas", pf, "in_review", qe)
    t("pfmeas", pf, "released")
    cp = c("control_plans", {"title": "BR-31245 Production control plan", "product_id": rotor["id"], "pfmea_id": pf["id"]})
    c("control_plan_items", {"control_plan_id": cp["id"], "operation_no": "20", "process_step": "Finish turn",
                             "characteristic": "Rotor thickness", "specification": "28.00 +/-0.05 mm", "lsl": 27.95,
                             "usl": 28.05, "measurement_method": "Digital caliper", "equipment_id": gauge["id"],
                             "sample_size": "5", "frequency": "Hourly", "control_method": "SPC X-bar/R",
                             "reaction_plan": "Stop, contain since last good check, notify QE, open NCR",
                             "pfmea_item_id": pi1["id"]})
    c("control_plan_items", {"control_plan_id": cp["id"], "operation_no": "30", "process_step": "Balance",
                             "characteristic": "Minimum thickness", "specification": ">= 26.0 mm",
                             "measurement_method": "Go/no-go", "sample_size": "100%", "frequency": "Each part",
                             "reaction_plan": "Scrap part, check machine offset", "pfmea_item_id": pi2["id"]})
    t("control_plans", cp, "in_review", qe)
    t("control_plans", cp, "released")

    apqp = c("apqp_projects", {"title": "BR-31245 launch", "product_id": rotor["id"], "customer_id": cust["id"],
                               "project_lead": "QE Team", "target_launch_date": add_days(_today(), 45)})
    from qms.entities.development import PPAP_ELEMENTS
    ppap = c("ppap_submissions", {"product_id": rotor["id"], "apqp_project_id": apqp["id"], "customer_id": cust["id"],
                                  "submission_level": "3", "reason": "new_part", "elements_complete": ",".join(PPAP_ELEMENTS)})
    t("products", rotor, "ppap_pending", qe)
    t("ppap_submissions", ppap, "submitted", qe)
    t("ppap_submissions", ppap, "approved")
    for s in ("product_design", "process_design", "validation", "launch_feedback"):
        t("apqp_projects", apqp, s, qe)

    lot = svc.create("production_lots", {"product_id": rotor["id"], "work_order": "WO-5521", "production_line": "Line 2",
                                         "shift": "1", "quantity_produced": 1200, "control_plan_id": cp["id"],
                                         "material_lots": "Midwest Foundry heat H-22871", "equipment_used": "Lathe L-04, caliper GA"},
                     users["supervisor"].id)
    fai = c("fai_reports", {"product_id": rotor["id"], "lot_id": lot["id"], "trigger": "new_part", "inspector": "QE Team"})
    t("fai_reports", fai, "in_inspection", qe)
    for b, ch, nom, lo, hi, val in (("1", "Rotor thickness", 28, 27.95, 28.05, 28.01), ("2", "Outer diameter", 320, 319.8, 320.2, 320.05),
                                    ("3", "Lateral runout", 0, None, 0.05, 0.02)):
        c("fai_characteristics", {"fai_id": fai["id"], "balloon_no": b, "characteristic": ch, "nominal": nom,
                                  "lsl": lo, "usl": hi, "measured_value": val, "equipment_id": gauge["id"]})
    t("fai_reports", fai, "approved")
    t("production_lots", lot, "released")

    spc = c("spc_characteristics", {"name": "Rotor thickness OP20", "product_id": rotor["id"], "chart_type": "xbar_r",
                                    "subgroup_size": 5, "nominal": 28.0, "lsl": 27.95, "usl": 28.05, "unit": "mm"})
    rnd = random.Random(42)
    for i in range(20):
        vals = ", ".join(f"{rnd.gauss(28.002, 0.008):.4f}" for _ in range(5))
        svc.create("spc_subgroups", {"characteristic_id": spc["id"], "sample_time": f"{add_days(_today(), -20 + i)} 08:00",
                                     "measurements": vals, "lot_id": lot["id"], "operator": "operator"}, users["operator"].id)

    comp = svc.create("complaints", {"title": "Brake pulsation after 3,000 miles", "customer_id": cust["id"],
                                     "product_id": rotor["id"], "lot_id": lot["id"], "complaint_type": "warranty_claim",
                                     "severity": "major", "quantity_affected": 3, "vehicle_info": "2019 midsize pickup, 3,100 mi",
                                     "description": "Three warranty returns for pedal pulsation."}, qe)
    t("complaints", comp, "evaluation", qe)
    nc = c("nonconformances", {"title": "Rotor DTV above limit on returned parts", "description": "Returned rotors measured 0.03mm DTV (limit 0.015).",
                               "severity": "major", "source": "customer", "product_id": rotor["id"], "lot_id": lot["id"],
                               "quantity_affected": 3, "containment": "Sorted 400 pcs in finished goods area, 0 found."})
    capa = c("capas", {"title": "Reduce rotor DTV - chuck runout", "description": "Customer returns for pulsation",
                       "source": "complaint", "related_nc_id": nc["id"], "responsible": "QE Team",
                       "due_date": add_days(_today(), 30), "team": "QE, ME, Production"})
    c("capa_actions", {"capa_id": capa["id"], "action_type": "corrective", "description": "Install chuck runout check at changeover",
                       "owner": "ME", "due_date": add_days(_today(), 14)})
    svc.update("complaints", comp["id"], {"nc_id": nc["id"], "capa_id": capa["id"]}, qe)
    c("scars", {"supplier_id": sup["id"], "title": "Casting porosity on braking surface",
                "problem_description": "Porosity found at OP20 on 12 castings from heat H-22871", "nc_id": nc["id"]})

    for num, title, typ in (("QM-001", "Quality Manual", "quality_manual"), ("QP-830", "Control of Nonconforming Product", "procedure"),
                            ("WI-OP20", "OP20 Rotor finish turning", "work_instruction")):
        d = c("documents", {"doc_number": num, "title": title, "doc_type": typ, "owner": "Quality"})
        t("documents", d, "issued")
    course = c("training_courses", {"title": "OP20 Rotor turning - operator certification", "course_type": "on_the_job",
                                    "retraining_interval_months": 12, "required_for": "Line 2 operators"})
    c("training_records", {"course_id": course["id"], "employee_name": "Pat Operator", "employee_id": "E1001",
                           "trainer": "Lead hand", "score": 95})
    aud = svc.create("audits", {"title": "Layered process audit - Line 2", "audit_type": "internal",
                                "audit_category": "layered_process", "auditor": "auditor",
                                "standard_clauses": "IATF 16949 9.2.2.3", "planned_date": _today()}, users["auditor"].id)
    svc.create("findings", {"audit_id": aud["id"], "description": "Reaction plan not posted at OP20", "severity": "minor",
                            "clause": "8.5.1.1", "due_date": add_days(_today(), 10)}, users["auditor"].id)
    c("management_reviews", {"review_date": add_days(_today(), 21), "chairperson": "Plant Manager"}, qm)
    c("change_requests", {"title": "Change rotor coating to Geomet", "product_id": rotor["id"], "change_type": "material",
                          "description": "Switch from black e-coat to zinc flake coating", "ppap_required": 1,
                          "customer_notification_required": 1})
    return {n: u.id for n, u in users.items()}
