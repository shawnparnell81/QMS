"""Business rules / cross-module workflow gates.

Hooks are registered in :data:`HOOKS` keyed by ``(phase, entity_key)``:

* ``before_save(svc, rec, old, user_id)``  - mutate ``rec`` (computed fields) or raise
* ``after_save(svc, rec, old, user_id)``
* ``before_transition(svc, rec, target, user_id, extra)`` - raise or add field updates to ``extra``
* ``after_transition(svc, rec, previous_status, user_id)``
"""

from __future__ import annotations

import json
from typing import Callable

from qms.core import _today
from qms.entities.development import PPAP_LEVEL_REQUIREMENTS
from qms.records import ValidationError, WorkflowError, add_days, add_months
from qms.registry import get_entity
from qms.spc import A2, parse_measurements

HOOKS: dict = {}


def hook(phase: str, key: str) -> Callable:
    def deco(fn: Callable) -> Callable:
        HOOKS[(phase, key)] = fn
        return fn
    return deco


def _need(rec: dict, *fields: str, action: str) -> None:
    missing = [f.replace("_", " ") for f in fields if not rec.get(f)]
    if missing:
        raise WorkflowError(f"Cannot {action}: missing {', '.join(missing)}")


def _system_status(svc, key: str, record_id: int, status: str, user_id, reason: str) -> None:
    """Status change performed automatically by a rule (still audited)."""
    rec = svc.require(key, record_id)
    if rec["status"] != status:
        svc._write(get_entity(key), record_id, {"status": status}, user_id, rec, reason)


# ---- generic ---------------------------------------------------------------

@hook("before_transition", "*")
def _generic(svc, key, rec, target, user_id, extra) -> None:
    e = get_entity(key)
    if target == "closed" and "closed_date" in e.field_names:
        extra["closed_date"] = _today()
    if rec["status"] == "closed" and target != "closed" and "closed_date" in e.field_names:
        extra["closed_date"] = None


# ---- PFMEA -----------------------------------------------------------------

def action_priority(s: int, o: int, d: int) -> str:
    """Simplified AIAG-VDA action priority (H/M/L)."""
    if s >= 9:
        if o >= 4 or (o >= 2 and d >= 5):
            return "H"
        return "M" if o >= 2 or d >= 7 else "L"
    if s >= 7:
        if o >= 6 or (o >= 4 and d >= 5):
            return "H"
        return "M" if o >= 4 or d >= 7 else "L"
    if s >= 4:
        if o >= 8 and d >= 5:
            return "H"
        return "M" if o >= 6 or (o >= 4 and d >= 7) else "L"
    return "M" if o >= 8 and d >= 7 else "L"


@hook("before_save", "pfmea_items")
def _pfmea_item(svc, rec, old, user_id) -> None:
    for n in ("severity", "occurrence", "detection"):
        v = rec.get(n)
        if v is None or not 1 <= v <= 10:
            raise ValidationError(f"{n.capitalize()} must be an integer 1-10")
    rec["rpn"] = rec["severity"] * rec["occurrence"] * rec["detection"]
    rec["action_priority"] = action_priority(rec["severity"], rec["occurrence"], rec["detection"])
    if rec["severity"] >= 9 and rec.get("classification") in (None, "none"):
        rec["classification"] = "CC"  # safety / regulatory -> critical characteristic


@hook("before_transition", "pfmeas")
def _pfmea_release(svc, rec, target, user_id, extra) -> None:
    if target != "released":
        return
    items = svc.list("pfmea_items", {"pfmea_id": rec["id"]})
    if not items:
        raise WorkflowError("Cannot release PFMEA without line items")
    open_h = [i for i in items if i["action_priority"] == "H" and not i.get("recommended_action")]
    if open_h:
        raise WorkflowError(
            f"{len(open_h)} high action-priority item(s) have no recommended action (PF-03)")


# ---- Control plans ---------------------------------------------------------

@hook("before_save", "control_plan_items")
def _cp_item(svc, rec, old, user_id) -> None:
    if rec.get("lsl") is not None and rec.get("usl") is not None and rec["lsl"] >= rec["usl"]:
        raise ValidationError("LSL must be less than USL")
    if rec.get("pfmea_item_id"):
        pi = svc.require("pfmea_items", rec["pfmea_item_id"])
        if pi["classification"] in ("SC", "CC") and rec.get("special_characteristic") in (None, "none"):
            rec["special_characteristic"] = pi["classification"]


@hook("before_transition", "control_plans")
def _cp_release(svc, rec, target, user_id, extra) -> None:
    if target != "released":
        return
    items = svc.list("control_plan_items", {"control_plan_id": rec["id"]})
    if not items:
        raise WorkflowError("Cannot release a control plan without characteristics (CP-02)")
    if rec.get("pfmea_id"):
        covered = {i["pfmea_item_id"] for i in items if i.get("pfmea_item_id")}
        risky = [p for p in svc.list("pfmea_items", {"pfmea_id": rec["pfmea_id"]})
                 if (p["classification"] in ("SC", "CC") or p["action_priority"] == "H")
                 and p["id"] not in covered]
        if risky:
            names = ", ".join(p["failure_mode"] for p in risky[:5])
            raise WorkflowError(f"High-risk PFMEA items not addressed by control plan (CP-04): {names}")


# ---- PPAP / products / APQP ------------------------------------------------

@hook("before_transition", "ppap_submissions")
def _ppap(svc, rec, target, user_id, extra) -> None:
    if target == "submitted":
        done = set(filter(None, (rec.get("elements_complete") or "").split(",")))
        missing = [e for e in PPAP_LEVEL_REQUIREMENTS[rec["submission_level"]] if e not in done]
        if missing:
            raise WorkflowError(
                f"Level {rec['submission_level']} PPAP missing elements: "
                + ", ".join(m.replace("_", " ") for m in missing))
        extra["submitted_date"] = _today()
    if target in ("approved", "interim_approval", "rejected"):
        extra["decision_date"] = _today()


@hook("after_transition", "ppap_submissions")
def _ppap_after(svc, rec, previous, user_id) -> None:
    if rec["status"] == "approved":
        product = svc.require("products", rec["product_id"])
        if product["status"] in ("development", "ppap_pending"):
            _system_status(svc, "products", product["id"], "active", user_id,
                           f"PPAP {rec['ppap_number']} approved")


def _has_approved_ppap(svc, product_id: int) -> bool:
    return any(p["status"] in ("approved", "interim_approval")
               for p in svc.list("ppap_submissions", {"product_id": product_id}))


@hook("before_transition", "products")
def _product(svc, rec, target, user_id, extra) -> None:
    if target == "active" and rec["status"] == "ppap_pending" and not _has_approved_ppap(svc, rec["id"]):
        raise WorkflowError("Product requires an approved (or interim) PPAP before release (AP-03)")


@hook("before_transition", "apqp_projects")
def _apqp(svc, rec, target, user_id, extra) -> None:
    if target == "launch_feedback" and not _has_approved_ppap(svc, rec["product_id"]):
        raise WorkflowError("Gate 4 requires an approved PPAP for the product")
    if target == "validation":
        released = [c for c in svc.list("control_plans", {"product_id": rec["product_id"]})
                    if c["status"] == "released"]
        pfmeas = [p for p in svc.list("pfmeas", {"product_id": rec["product_id"]})
                  if p["status"] == "released"]
        if not released or not pfmeas:
            raise WorkflowError("Gate 3 requires a released PFMEA and control plan for the product")


@hook("before_transition", "change_requests")
def _change(svc, rec, target, user_id, extra) -> None:
    if target == "approved":
        _need(rec, "risk_assessment", action="approve change")
    if target == "closed" and rec.get("ppap_required"):
        ppap = svc.get("ppap_submissions", rec["ppap_submission_id"]) if rec.get("ppap_submission_id") else None
        if not ppap or ppap["status"] not in ("approved", "interim_approval"):
            raise WorkflowError("Change requires an approved PPAP before closure (AP-04)")


# ---- NCR / MRB / CAPA / complaints / SCAR -----------------------------------

@hook("before_transition", "nonconformances")
def _ncr(svc, rec, target, user_id, extra) -> None:
    if target != "closed":
        return
    dispositions = svc.list("mrb_dispositions", {"nc_id": rec["id"]})
    if (rec.get("quantity_affected") or 0) > 0:
        if not dispositions:
            raise WorkflowError("NCR with affected quantity requires an MRB disposition (NC-07)")
        total = sum(d["quantity"] for d in dispositions)
        if total < rec["quantity_affected"]:
            raise WorkflowError(f"Only {total} of {rec['quantity_affected']} pieces dispositioned (NC-07)")
    for d in dispositions:
        if d["customer_approval_required"] and not d.get("customer_approval_reference"):
            raise WorkflowError("MRB disposition awaiting customer approval reference (NC-05)")
    if rec.get("customer_notification_required") and not rec.get("customer_notified_date"):
        raise WorkflowError("Customer notification date required before closure (NC-06)")
    if rec["severity"] in ("major", "critical"):
        capas = svc.list("capas", {"related_nc_id": rec["id"]})
        if not capas:
            raise WorkflowError(f"A {rec['severity']} NCR requires a linked CAPA before closure (CA-06)")


@hook("before_save", "mrb_dispositions")
def _mrb(svc, rec, old, user_id) -> None:
    if rec["quantity"] <= 0:
        raise ValidationError("Quantity must be positive")
    if rec["disposition"] in ("use_as_is", "repair"):
        rec["customer_approval_required"] = 1
    nc = svc.require("nonconformances", rec["nc_id"])
    if nc["status"] == "closed":
        raise WorkflowError("Cannot add dispositions to a closed NCR")


@hook("after_save", "mrb_dispositions")
def _mrb_after(svc, rec, old, user_id) -> None:
    nc = svc.require("nonconformances", rec["nc_id"])
    if nc["status"] == "open":
        _system_status(svc, "nonconformances", nc["id"], "investigation", user_id, "MRB disposition recorded")


@hook("before_transition", "capas")
def _capa(svc, rec, target, user_id, extra) -> None:
    if target == "verified":
        _need(rec, "root_cause", action="verify CAPA (CA-03)")
        actions = svc.list("capa_actions", {"capa_id": rec["id"]})
        if not actions:
            raise WorkflowError("CAPA requires at least one action (CA-04)")
        if any(a["status"] == "open" for a in actions):
            raise WorkflowError("All CAPA actions must be completed first (CA-04)")
    if target == "closed":
        _need(rec, "root_cause", "effectiveness_check", action="close CAPA (CA-05)")
        if any(a["status"] != "verified" for a in svc.list("capa_actions", {"capa_id": rec["id"]})):
            raise WorkflowError("All CAPA actions must be verified before closure")


@hook("before_transition", "capa_actions")
def _capa_action(svc, rec, target, user_id, extra) -> None:
    extra["completed_date"] = _today() if target in ("done", "verified") else None


@hook("before_transition", "complaints")
def _complaint(svc, rec, target, user_id, extra) -> None:
    if target == "response_sent":
        _need(rec, "response", action="send response (CC-04)")
    if target == "closed" and rec["status"] == "response_sent":
        _need(rec, "root_cause", action="close complaint (CC-03)")
        if rec["severity"] in ("major", "critical") or rec.get("safety_related"):
            _need(rec, "capa_id", action="close major/safety complaint without a CAPA")


@hook("before_save", "complaints")
def _complaint_save(svc, rec, old, user_id) -> None:
    if rec.get("complaint_type") == "safety":
        rec["safety_related"] = 1
    if rec.get("safety_related") and rec.get("severity") != "critical":
        rec["severity"] = "critical"
    if not rec.get("response_due") and rec.get("received_date"):
        days = {"critical": 1, "major": 5, "minor": 10}.get(rec.get("severity"), 10)
        rec["response_due"] = add_days(rec["received_date"], days)


@hook("before_save", "scars")
def _scar_save(svc, rec, old, user_id) -> None:
    if not rec.get("response_due") and rec.get("issued_date"):
        rec["response_due"] = add_days(rec["issued_date"], 30)


@hook("before_transition", "scars")
def _scar(svc, rec, target, user_id, extra) -> None:
    need = {"root_cause": ("containment",), "corrective_action": ("containment", "root_cause"),
            "verification": ("containment", "root_cause", "corrective_action"),
            "closed": ("containment", "root_cause", "corrective_action", "verification")}
    if target in need:
        _need(rec, *need[target], action=f"move SCAR to {target.replace('_', ' ')} (SC-02)")


# ---- Suppliers -------------------------------------------------------------

def supplier_score(ppm: float, delivery_pct: float, responsiveness: int, scars: int):
    """Weighted score: quality 50 %, delivery 30 %, responsiveness 20 %, minus SCAR penalty."""
    quality = max(0.0, 100.0 - ppm / 10.0)  # 0 ppm = 100, >=1000 ppm = 0
    score = 0.5 * quality + 0.3 * delivery_pct + 0.2 * responsiveness * 10 - 5 * scars
    score = round(max(0.0, min(100.0, score)), 1)
    rating = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D"
    return score, rating


@hook("before_save", "supplier_evaluations")
def _supplier_eval(svc, rec, old, user_id) -> None:
    if rec["quality_ppm"] < 0:
        raise ValidationError("PPM cannot be negative")
    if not 0 <= rec["delivery_performance_pct"] <= 100:
        raise ValidationError("Delivery performance must be 0-100")
    if not 1 <= rec["responsiveness"] <= 10:
        raise ValidationError("Responsiveness must be 1-10")
    rec["scar_count"] = len(svc.list("scars", {"supplier_id": rec["supplier_id"]}))
    rec["score"], rec["rating"] = supplier_score(
        rec["quality_ppm"], rec["delivery_performance_pct"], rec["responsiveness"], rec["scar_count"])


@hook("after_save", "supplier_evaluations")
def _supplier_eval_after(svc, rec, old, user_id) -> None:
    sup = svc.require("suppliers", rec["supplier_id"])
    if rec["rating"] == "D" and sup["status"] == "approved":
        _system_status(svc, "suppliers", sup["id"], "conditional", user_id,
                       f"Scorecard {rec['period']} rated D (SQ-04)")


@hook("before_transition", "suppliers")
def _supplier(svc, rec, target, user_id, extra) -> None:
    if target == "approved" and rec.get("supplier_type") != "calibration_lab":
        if rec.get("certification") in (None, "none") and rec.get("risk_level") == "high":
            raise WorkflowError("High-risk supplier without certification cannot be fully approved (SQ-02)")
    if target == "approved" and rec.get("supplier_type") in ("calibration_lab", "test_lab"):
        if rec.get("certification") != "iso_17025":
            raise WorkflowError("Laboratories must be ISO/IEC 17025 accredited")



# ---- Production lots / FAI ---------------------------------------------------

@hook("before_save", "production_lots")
def _lot(svc, rec, old, user_id) -> None:
    if old is None:
        product = svc.require("products", rec["product_id"])
        if product["status"] in ("on_hold", "obsolete"):
            raise WorkflowError(f"Product is {product['status']}; production lots cannot be created (PM-03)")


@hook("before_transition", "production_lots")
def _lot_release(svc, rec, target, user_id, extra) -> None:
    if target != "released":
        return
    product = svc.require("products", rec["product_id"])
    if product["status"] != "active":
        raise WorkflowError(f"Product status is '{product['status']}'; only active (PPAP-approved) parts can be released")
    open_ncs = [n for n in svc.list("nonconformances", {"lot_id": rec["id"]}) if n["status"] != "closed"]
    if open_ncs:
        raise WorkflowError(f"Lot has {len(open_ncs)} open NCR(s)")
    if rec["status"] == "in_process":
        fais = svc.list("fai_reports", {"product_id": rec["product_id"]})
        if not any(f["status"] == "approved" for f in fais):
            raise WorkflowError("Product has no approved First Article Inspection (FA-04)")


@hook("before_save", "fai_characteristics")
def _fai_char(svc, rec, old, user_id) -> None:
    fai = svc.require("fai_reports", rec["fai_id"])
    if fai["status"] in ("approved", "rejected"):
        raise WorkflowError(f"FAI is {fai['status']}; results are locked")
    if rec.get("equipment_id"):
        _gauge_usable(svc, rec["equipment_id"])
    lsl, usl, val = rec.get("lsl"), rec.get("usl"), rec.get("measured_value")
    if val is not None and (lsl is not None or usl is not None):
        ok = (lsl is None or val >= lsl) and (usl is None or val <= usl)
        rec["result"] = "pass" if ok else "fail"
    elif rec.get("attribute_result") in ("pass", "fail"):
        rec["result"] = rec["attribute_result"]
    else:
        rec["result"] = None


@hook("before_transition", "fai_reports")
def _fai(svc, rec, target, user_id, extra) -> None:
    if target == "in_inspection" and not rec.get("inspection_date"):
        extra["inspection_date"] = _today()
    if target == "approved":
        chars = svc.list("fai_characteristics", {"fai_id": rec["id"]})
        if not chars:
            raise WorkflowError("FAI has no characteristics recorded (FA-02)")
        if any(c["result"] is None for c in chars):
            raise WorkflowError("All FAI characteristics need a result")
        failed = [c["balloon_no"] for c in chars if c["result"] == "fail"]
        if failed:
            raise WorkflowError(f"FAI cannot be approved; failed balloon(s): {', '.join(failed)}")


# ---- SPC -------------------------------------------------------------------

@hook("before_save", "spc_characteristics")
def _spc_char(svc, rec, old, user_id) -> None:
    if rec["lsl"] >= rec["usl"]:
        raise ValidationError("LSL must be less than USL")
    n = rec.get("subgroup_size") or 1
    if rec.get("chart_type") == "i_mr":
        rec["subgroup_size"] = 1
    elif n not in A2:
        raise ValidationError("Xbar-R subgroup size must be 2-10")


@hook("before_save", "spc_subgroups")
def _spc_subgroup(svc, rec, old, user_id) -> None:
    char = svc.require("spc_characteristics", rec["characteristic_id"])
    if char["status"] != "active":
        raise WorkflowError("SPC characteristic is inactive")
    try:
        values = parse_measurements(rec["measurements"])
    except ValueError:
        raise ValidationError("Measurements must be numbers separated by commas") from None
    expected = char["subgroup_size"] or 1
    if len(values) != expected:
        raise ValidationError(f"Expected {expected} measurement(s), got {len(values)}")
    rec["measurements"] = ", ".join(f"{v:g}" for v in values)
    rec["subgroup_mean"] = round(sum(values) / len(values), 6)
    rec["subgroup_range"] = round(max(values) - min(values), 6)


@hook("after_save", "spc_subgroups")
def _spc_after(svc, rec, old, user_id) -> None:
    """SP-06: out-of-spec readings automatically raise an NCR."""
    if old is not None:
        return
    char = svc.require("spc_characteristics", rec["characteristic_id"])
    values = parse_measurements(rec["measurements"])
    bad = [v for v in values if v < char["lsl"] or v > char["usl"]]
    if not bad:
        return
    nc = svc.create("nonconformances", {
        "title": f"SPC out-of-spec: {char['char_code']} {char['name']}",
        "description": (f"Subgroup at {rec['sample_time']} has {len(bad)} value(s) outside "
                        f"[{char['lsl']}, {char['usl']}] {char['unit']}: {', '.join(f'{v:g}' for v in bad)}"),
        "severity": "major", "source": "spc", "product_id": char["product_id"],
        "lot_id": rec.get("lot_id"), "quantity_affected": len(bad),
    }, _actor(svc, user_id, "create_nc"))
    svc.core._audit(user_id, "spc_subgroups", rec["id"], "UPDATE",
                    new_values={"auto_ncr": nc["nc_number"]}, reason="Out-of-spec reaction plan")


def _actor(svc, user_id, perm):
    """System actions on behalf of operators use the first admin if the user lacks permission."""
    if svc.core.has_permission(user_id, perm):
        return user_id
    row = svc.conn.execute(
        "SELECT id FROM users WHERE role = 'admin' AND is_active = 1 ORDER BY id LIMIT 1").fetchone()
    return row[0] if row else user_id


# ---- Calibration -------------------------------------------------------------

def _gauge_usable(svc, equipment_id: int) -> None:
    g = svc.require("calibration_equipment", equipment_id)
    if g["status"] != "active":
        raise WorkflowError(f"Gauge {g['asset_tag']} is {g['status']} and cannot be used (CL-04)")
    if g.get("next_due_date") and g["next_due_date"] < _today():
        raise WorkflowError(f"Gauge {g['asset_tag']} calibration expired on {g['next_due_date']} (CL-02)")


@hook("before_save", "calibration_equipment")
def _gauge(svc, rec, old, user_id) -> None:
    if rec["calibration_interval_days"] <= 0:
        raise ValidationError("Calibration interval must be positive")
    if rec.get("last_calibration_date"):
        rec["next_due_date"] = add_days(rec["last_calibration_date"], rec["calibration_interval_days"])


@hook("before_save", "calibration_records")
def _cal_record(svc, rec, old, user_id) -> None:
    if rec["result"] == "fail" and not rec.get("impact_assessment"):
        raise ValidationError("Failed calibration requires a product impact assessment (CL-04)")
    if rec.get("msa_grr_pct") is not None and not 0 <= rec["msa_grr_pct"] <= 100:
        raise ValidationError("Gauge R&R % must be 0-100")


@hook("after_save", "calibration_records")
def _cal_after(svc, rec, old, user_id) -> None:
    e = get_entity("calibration_equipment")
    g = svc.require("calibration_equipment", rec["equipment_id"])
    latest = max(r["calibration_date"] for r in svc.list("calibration_records", {"equipment_id": g["id"]}))
    changes = {}
    if latest == rec["calibration_date"]:
        changes["last_calibration_date"] = latest
        changes["next_due_date"] = add_days(latest, g["calibration_interval_days"])
        if rec["result"] == "fail":
            changes["status"] = "out_of_calibration"
        elif g["status"] == "out_of_calibration":
            changes["status"] = "active"
    changes = {k: v for k, v in changes.items() if g.get(k) != v}
    svc._write(e, g["id"], changes, user_id, g, "Calibration record " + rec["calibration_date"])


# ---- Training ----------------------------------------------------------------

@hook("before_save", "training_records")
def _training(svc, rec, old, user_id) -> None:
    course = svc.require("training_courses", rec["course_id"])
    if old is None and course["status"] != "active":
        raise WorkflowError("Course is retired")
    months = course.get("retraining_interval_months") or 0
    rec["expiry_date"] = add_months(rec["completion_date"], months) if months > 0 else None
    if rec.get("score") is not None and not 0 <= rec["score"] <= 100:
        raise ValidationError("Score must be 0-100")


# ---- Documents / audits / management review ------------------------------------

@hook("before_transition", "documents")
def _document(svc, rec, target, user_id, extra) -> None:
    if target == "issued":
        extra["issued_date"] = _today()
        extra["approved_by"] = user_id
        if not rec.get("review_due_date"):
            extra["review_due_date"] = add_months(_today(), 24)  # DC-03 periodic review
    if target == "draft" and rec["status"] == "issued":
        extra["revision"] = _next_revision(rec["revision"])
        extra["approved_by"] = None


def _next_revision(rev: str) -> str:
    rev = (rev or "A").strip()
    if rev.isdigit():
        return str(int(rev) + 1)
    if len(rev) == 1 and rev.isalpha() and rev.upper() != "Z":
        return chr(ord(rev.upper()) + 1)
    return rev + ".1"


@hook("before_transition", "audits")
def _audit(svc, rec, target, user_id, extra) -> None:
    if target == "in_progress":
        extra["start_date"] = _today()
    if target == "completed":
        _need(rec, "summary", action="complete audit (AU-06)")
        extra["end_date"] = _today()


@hook("before_transition", "findings")
def _finding(svc, rec, target, user_id, extra) -> None:
    if target == "closed" and rec["severity"] in ("major", "critical"):
        capa = svc.get("capas", rec["capa_id"]) if rec.get("capa_id") else None
        if not capa or capa["status"] not in ("verified", "closed"):
            raise WorkflowError("Major/critical finding requires a verified CAPA before closure (AU-05)")


@hook("before_transition", "management_reviews")
def _mr(svc, rec, target, user_id, extra) -> None:
    if target == "held":
        from qms.reports import kpis
        extra["kpi_snapshot"] = json.dumps(kpis(svc), indent=1)
    if target == "closed":
        _need(rec, "decisions", action="close management review (MR-03)")
        if any(a["status"] == "open" for a in svc.list("review_actions", {"review_id": rec["id"]})):
            raise WorkflowError("All management review actions must be completed")
