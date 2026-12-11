"""Production quality: lot traceability, FAI, SPC (TRACEABILITY.md, FAI.md, SPC.md).

Note: shipping / receiving / inventory / warehouse are out of scope. Production
lots are tracked purely for quality traceability and quality-hold status.
"""

from qms.meta import Entity, F, T, ALL, PROD, QE

ENTITIES = [
    Entity(
        key="production_lots", label="Production Lots (Traceability)", group="Production Quality",
        number_field="lot_number", number_prefix="LOT", title_field="lot_number",
        statuses=("in_process", "released", "quality_hold", "scrapped"),
        initial_status="in_process", create_roles=PROD, edit_roles=PROD,
        transitions=[
            T("in_process", "released", "Quality release", perm="approve_production_lots"),
            T(("in_process", "released"), "quality_hold", "Quality hold", reason=True),
            T("quality_hold", "released", "Release hold", perm="approve_production_lots", reason=True),
            T(("in_process", "quality_hold"), "scrapped", "Scrap", perm="approve_production_lots", reason=True),
        ],
        fields=[
            F("lot_number", required=True, list=True),
            F("product_id", "fk", ref="products", required=True, list=True),
            F("work_order", list=True),
            F("production_date", "date", auto_today=True, list=True),
            F("production_line"), F("shift"), F("operator"),
            F("quantity_produced", "int", list=True),
            F("material_lots", "longtext", help="Supplier / heat / batch lots consumed (TR-01)"),
            F("equipment_used", "longtext", help="Machines, tools, dies, gauges (TR-02)"),
            F("control_plan_id", "fk", ref="control_plans"),
            F("notes", "longtext"),
        ],
        requirements="TR-01..TR-05, PM-03",
    ),
    Entity(
        key="fai_reports", label="First Article Inspection", group="Production Quality",
        number_field="fai_number", number_prefix="FAI", title_field="fai_number",
        statuses=("open", "in_inspection", "approved", "rejected"), initial_status="open",
        create_roles=PROD,
        transitions=[
            T("open", "in_inspection", "Start inspection"),
            T("in_inspection", "approved", "Approve FAI", perm="approve_fai_reports"),
            T("in_inspection", "rejected", "Reject FAI", perm="approve_fai_reports", reason=True),
            T("rejected", "open", "Re-open for new FAI", reason=True),
        ],
        fields=[
            F("fai_number", required=True, list=True),
            F("product_id", "fk", ref="products", required=True, list=True),
            F("lot_id", "fk", ref="production_lots"),
            F("trigger", "choice", required=True, list=True, choices=(
                "new_part", "design_change", "process_change", "tooling_change",
                "supplier_change", "production_lapse", "customer_request")),
            F("drawing_revision"),
            F("inspector", list=True),
            F("inspection_date", "date"),
            F("customer_fai_required", "bool", default=False),
            F("notes", "longtext"),
        ],
        requirements="FA-01..FA-05",
    ),
    Entity(
        key="fai_characteristics", label="FAI Characteristics", group="Production Quality",
        parent=("fai_id", "fai_reports"), title_field="characteristic",
        create_roles=PROD, edit_roles=PROD,
        fields=[
            F("fai_id", "fk", ref="fai_reports", required=True),
            F("balloon_no", required=True, list=True),
            F("characteristic", required=True, list=True),
            F("nominal", "real", list=True),
            F("lsl", "real", list=True),
            F("usl", "real", list=True),
            F("measured_value", "real", list=True),
            F("attribute_result", "choice", choices=("n/a", "pass", "fail"), default="n/a",
              help="For attribute / visual characteristics"),
            F("equipment_id", "fk", ref="calibration_equipment", label="Gauge used"),
            F("result", "choice", choices=("pass", "fail"), computed=True, list=True),
        ],
        requirements="FA-02, FA-03",
    ),
    Entity(
        key="spc_characteristics", label="SPC Characteristics", group="Production Quality",
        number_field="char_code", number_prefix="SPC", title_field="name",
        statuses=("active", "inactive"), initial_status="active",
        transitions=[T("active", "inactive", "Deactivate"), T("inactive", "active", "Activate")],
        fields=[
            F("char_code", required=True, list=True),
            F("name", required=True, list=True),
            F("product_id", "fk", ref="products", required=True, list=True),
            F("control_plan_item_id", "fk", ref="control_plan_items"),
            F("chart_type", "choice", choices=("xbar_r", "i_mr"), default="xbar_r", list=True),
            F("subgroup_size", "int", default=5, help="2-10 for Xbar-R; 1 for I-MR"),
            F("nominal", "real"),
            F("lsl", "real", required=True),
            F("usl", "real", required=True),
            F("unit", default="mm"),
            F("min_cpk", "real", default=1.33, help="Required capability index"),
        ],
        requirements="SP-01..SP-06",
    ),
    Entity(
        key="spc_subgroups", label="SPC Data", group="Production Quality",
        parent=("characteristic_id", "spc_characteristics"), title_field="sample_time",
        create_roles=ALL, edit_roles=QE,
        fields=[
            F("characteristic_id", "fk", ref="spc_characteristics", required=True),
            F("sample_time", required=True, list=True, help="Date/time, e.g. 2026-12-11 08:00"),
            F("measurements", required=True, list=True, help="Comma-separated values"),
            F("lot_id", "fk", ref="production_lots"),
            F("operator", list=True),
            F("subgroup_mean", "real", computed=True, list=True),
            F("subgroup_range", "real", computed=True, list=True),
            F("comment", "longtext", label="Assignable cause / action"),
        ],
        requirements="SP-02, SP-05",
    ),
]
