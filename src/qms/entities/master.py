"""Master data: customers and products (PRODUCT-MASTER.md)."""

from qms.meta import Entity, F, T, QM

PRODUCT_CATEGORIES = (
    "brakes", "suspension_steering", "engine", "exhaust", "fuel_system", "cooling",
    "electrical", "lighting", "body_exterior", "interior", "wheels", "drivetrain",
    "filters", "performance", "accessories", "other",
)

ENTITIES = [
    Entity(
        key="customers", label="Customers", group="Master Data",
        number_field="customer_code", number_prefix="CUS", title_field="name",
        statuses=("active", "inactive"), initial_status="active",
        transitions=[T("active", "inactive", "Deactivate", reason=True),
                     T("inactive", "active", "Reactivate")],
        fields=[
            F("customer_code", required=True, list=True),
            F("name", required=True, list=True),
            F("customer_type", "choice", required=True, list=True, choices=(
                "oem", "program_distributor", "retail_chain", "ecommerce",
                "installer_shop", "fleet", "private_label", "other")),
            F("contact_name"), F("contact_email"), F("phone"),
            F("ppap_level_default", "choice", choices=("1", "2", "3", "4", "5"), default="3"),
            F("customer_specific_requirements", "longtext", help="CSRs to flow into planning (PM-04)"),
        ],
        requirements="PM-04",
    ),
    Entity(
        key="products", label="Products / Parts", group="Master Data",
        number_field="part_number", title_field="name",
        statuses=("development", "ppap_pending", "active", "on_hold", "obsolete"),
        initial_status="development",
        transitions=[
            T("development", "ppap_pending", "Submit for PPAP"),
            T("ppap_pending", "active", "Release to production", perm="approve_products"),
            T("active", "on_hold", "Place on quality hold", reason=True),
            T("on_hold", "active", "Release hold", perm="approve_products", reason=True),
            T(("development", "ppap_pending", "active", "on_hold"), "obsolete", "Obsolete",
              perm="approve_products", reason=True),
        ],
        fields=[
            F("part_number", required=True, list=True),
            F("name", required=True, list=True),
            F("revision", required=True, default="A", list=True),
            F("category", "choice", required=True, choices=PRODUCT_CATEGORIES, list=True),
            F("customer_id", "fk", ref="customers", label="Primary customer"),
            F("drawing_number"), F("material"),
            F("vehicle_application", "longtext", help="Make / model / year fitment coverage"),
            F("oe_cross_reference", help="OE part numbers this part replaces"),
            F("safety_critical", "bool", default=False, list=True),
            F("regulatory_requirements", help="e.g. FMVSS 135, DOT/SAE J, CARB EO, ECE"),
            F("customer_specific_requirements", "longtext"),
        ],
        requirements="PM-01..PM-04",
    ),
]

_ = QM
