"""KPIs, due/overdue tracking and traceability reports."""

from __future__ import annotations

from qms.core import _today
from qms.records import RecordService, add_days
from qms.registry import get_entity
from qms.spc import analyze, parse_measurements

OPEN_EXCLUDED = ("closed", "completed", "obsolete", "retired", "cancelled", "approved",
                 "rejected", "done", "verified", "released", "inactive", "scrapped")


def _count(svc: RecordService, table: str, where: str = "1=1", params=()) -> int:
    return svc.conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", params).fetchone()[0]


def kpis(svc: RecordService) -> dict:
    today = _today()
    year_start = today[:4] + "-01-01"
    lots = svc.conn.execute(
        "SELECT COALESCE(SUM(quantity_produced),0) FROM production_lots WHERE production_date >= ?",
        (year_start,)).fetchone()[0]
    defects = svc.conn.execute(
        "SELECT COALESCE(SUM(quantity_affected),0) FROM complaints WHERE received_date >= ?",
        (year_start,)).fetchone()[0]
    closed = svc.conn.execute(
        "SELECT opened_date, closed_date FROM capas WHERE status='closed' AND closed_date IS NOT NULL").fetchall()
    from datetime import date
    days = [(date.fromisoformat(c) - date.fromisoformat(o)).days for o, c in closed if o and c]
    return {
        "as_of": today,
        "open_ncrs": _count(svc, "nonconformances", "status != 'closed'"),
        "open_critical_ncrs": _count(svc, "nonconformances", "status != 'closed' AND severity='critical'"),
        "open_capas": _count(svc, "capas", "status != 'closed'"),
        "overdue_capas": _count(svc, "capas", "status != 'closed' AND due_date < ?", (today,)),
        "avg_capa_closure_days": round(sum(days) / len(days), 1) if days else None,
        "open_complaints": _count(svc, "complaints", "status != 'closed'"),
        "complaints_ytd": _count(svc, "complaints", "received_date >= ?", (year_start,)),
        "safety_complaints_open": _count(svc, "complaints", "status != 'closed' AND safety_related=1"),
        "customer_ppm_ytd": round(defects / lots * 1e6, 1) if lots else None,
        "open_scars": _count(svc, "scars", "status != 'closed'"),
        "approved_suppliers": _count(svc, "suppliers", "status='approved'"),
        "conditional_suppliers": _count(svc, "suppliers", "status='conditional'"),
        "gauges_overdue": _count(svc, "calibration_equipment",
                                 "status='active' AND next_due_date < ?", (today,)),
        "gauges_out_of_service": _count(svc, "calibration_equipment",
                                        "status IN ('out_of_calibration','quarantined')"),
        "training_expired": _count(svc, "training_records", "expiry_date < ?", (today,)),
        "lots_on_hold": _count(svc, "production_lots", "status='quality_hold'"),
        "ppap_pending": _count(svc, "ppap_submissions", "status IN ('draft','submitted')"),
        "open_audit_findings": _count(svc, "findings", "status='open'"),
        "documents_review_due": _count(svc, "documents", "status='issued' AND review_due_date < ?", (today,)),
    }


# (entity, date field, statuses considered closed)
_DUE_SOURCES = [
    ("capas", "due_date"), ("capa_actions", "due_date"), ("complaints", "response_due"),
    ("scars", "response_due"), ("findings", "due_date"), ("review_actions", "due_date"),
    ("calibration_equipment", "next_due_date"), ("training_records", "expiry_date"),
    ("documents", "review_due_date"), ("pfmeas", "next_review_date"),
    ("apqp_projects", "target_launch_date"), ("suppliers", "certificate_expiry"),
]


def due_items(svc: RecordService, within_days: int = 30) -> list:
    """Items overdue or due within ``within_days`` (sorted by date)."""
    horizon = add_days(_today(), within_days)
    out = []
    for key, fld in _DUE_SOURCES:
        e = get_entity(key)
        sql = f"SELECT * FROM {e.table} WHERE {fld} IS NOT NULL AND {fld} <= ?"
        params = [horizon]
        if e.has_status:
            open_statuses = [s for s in e.statuses if s not in OPEN_EXCLUDED
                             or (key in ("documents", "pfmeas") and s in ("issued", "released"))
                             or (key == "suppliers" and s == "approved")]
            sql += f" AND status IN ({','.join('?' * len(open_statuses))})"
            params += open_statuses
        for r in svc.conn.execute(sql, params).fetchall():
            r = dict(r)
            out.append({"module": key, "label": e.label, "id": r["id"], "record": svc.display(key, r),
                        "field": fld, "due": r[fld], "overdue": r[fld] < _today(),
                        "status": r.get("status", "")})
    return sorted(out, key=lambda x: x["due"])


def spc_analysis(svc: RecordService, characteristic_id: int):
    char = svc.require("spc_characteristics", characteristic_id)
    rows = svc.conn.execute(
        "SELECT * FROM spc_subgroups WHERE characteristic_id = ? ORDER BY sample_time, id",
        (characteristic_id,)).fetchall()
    groups = [parse_measurements(r["measurements"]) for r in rows]
    return char, [dict(r) for r in rows], analyze(groups, char["chart_type"], char["lsl"], char["usl"])


def lot_trace(svc: RecordService, lot_id: int) -> dict:
    """Full forward/backward traceability for a production lot (TR-03, TR-04)."""
    lot = svc.require("production_lots", lot_id)
    return {
        "lot": lot,
        "product": svc.get("products", lot["product_id"]),
        "control_plan": svc.get("control_plans", lot["control_plan_id"]) if lot.get("control_plan_id") else None,
        "nonconformances": svc.list("nonconformances", {"lot_id": lot_id}),
        "complaints": svc.list("complaints", {"lot_id": lot_id}),
        "fai_reports": svc.list("fai_reports", {"lot_id": lot_id}),
        "spc_subgroups": svc.list("spc_subgroups", {"lot_id": lot_id}),
    }
