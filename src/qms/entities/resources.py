"""Resources: gauges & calibration, training & competence."""

from qms.meta import Entity, F, T, PROD

ENTITIES = [
    Entity(
        key="calibration_equipment", label="Gauges & Calibration", group="Resources",
        number_field="asset_tag", number_prefix="GA", title_field="description",
        statuses=("active", "out_of_calibration", "quarantined", "retired"), initial_status="active",
        transitions=[
            T(("active", "out_of_calibration"), "quarantined", "Quarantine", reason=True),
            T("quarantined", "active", "Return to service", perm="approve_calibration_equipment"),
            T(("active", "out_of_calibration", "quarantined"), "retired", "Retire",
              perm="approve_calibration_equipment", reason=True),
        ],
        fields=[
            F("asset_tag", required=True, list=True),
            F("description", required=True, list=True),
            F("equipment_type", "choice", required=True, list=True, choices=(
                "caliper", "micrometer", "height_gauge", "pin_gauge", "thread_gauge",
                "ring_gauge", "cmm", "torque_wrench", "torque_analyzer", "hardness_tester",
                "pressure_gauge", "multimeter", "scale", "fixture_gauge", "leak_tester", "other")),
            F("manufacturer"), F("serial_number"),
            F("location", list=True),
            F("resolution"),
            F("calibration_interval_days", "int", required=True, default=365),
            F("calibration_source", "choice", choices=("internal", "external_iso17025"), default="internal"),
            F("last_calibration_date", "date", computed=True),
            F("next_due_date", "date", computed=True, list=True),
        ],
        requirements="CL-01..CL-06",
    ),
    Entity(
        key="calibration_records", label="Calibration Records", group="Resources",
        parent=("equipment_id", "calibration_equipment"), title_field="calibration_date",
        fields=[
            F("equipment_id", "fk", ref="calibration_equipment", required=True, list=True),
            F("calibration_date", "date", required=True, auto_today=True, list=True),
            F("result", "choice", required=True, list=True, choices=("pass", "adjusted", "fail")),
            F("as_found", "longtext"), F("as_left", "longtext"),
            F("standard_used", required=True, help="Reference standard traceable to NIST"),
            F("certificate_number", list=True),
            F("performed_by", required=True, list=True),
            F("msa_grr_pct", "real", label="Gauge R&R %"),
            F("impact_assessment", "longtext", help="Product impact when result is fail (CL-04)"),
        ],
        requirements="CL-03..CL-05",
    ),
    Entity(
        key="training_courses", label="Training Courses", group="Resources",
        number_field="course_code", number_prefix="TRN", title_field="title",
        statuses=("active", "retired"), initial_status="active",
        transitions=[T("active", "retired", "Retire"), T("retired", "active", "Reactivate")],
        fields=[
            F("course_code", required=True, list=True),
            F("title", required=True, list=True),
            F("course_type", "choice", required=True, list=True, choices=(
                "classroom", "on_the_job", "e_learning", "certification", "special_process", "awareness")),
            F("document_id", "fk", ref="documents", label="Work instruction / procedure"),
            F("required_for", help="Roles / work stations requiring this course"),
            F("retraining_interval_months", "int", default=0, help="0 = no expiry"),
            F("description", "longtext"),
        ],
        requirements="Training TR-01..TR-07",
    ),
    Entity(
        key="training_records", label="Training Records", group="Resources",
        parent=("course_id", "training_courses"), title_field="employee_name",
        create_roles=PROD, edit_roles=PROD,
        fields=[
            F("course_id", "fk", ref="training_courses", required=True, list=True),
            F("employee_name", required=True, list=True),
            F("employee_id", list=True),
            F("completion_date", "date", required=True, auto_today=True, list=True),
            F("trainer"),
            F("score", "real"),
            F("competence_level", "choice", choices=("in_training", "competent", "trainer"),
              default="competent", list=True),
            F("effectiveness", "choice", choices=("pending", "effective", "not_effective"),
              default="pending", list=True),
            F("expiry_date", "date", computed=True, list=True),
        ],
        requirements="Training TR-03..TR-05",
    ),
]
