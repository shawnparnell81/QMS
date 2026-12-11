"""Metadata primitives used to declare QMS modules (see :mod:`qms.registry`)."""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from typing import Optional

# Role groups -----------------------------------------------------------------
QM = frozenset({"admin", "quality_manager"})
QE = QM | {"quality_engineer"}
PROD = QE | {"production_supervisor"}
AUD = QE | {"auditor"}
ALL = PROD | {"auditor", "operator"}

SEVERITY = ("minor", "major", "critical")
SPECIAL_CHAR = ("none", "SC", "CC")

FIELD_KINDS = ("text", "longtext", "int", "real", "date", "bool", "choice", "multichoice", "fk")


@dataclass(frozen=True)
class Field:
    """A data field on a quality record."""

    name: str
    kind: str = "text"
    label: Optional[str] = None
    required: bool = False
    choices: tuple = ()
    ref: Optional[str] = None  # target entity key for ``fk`` fields
    default: object = None
    computed: bool = False  # set by business rules only, never by user input
    legacy: bool = False  # column already defined in database/schema.sql
    auto_today: bool = False  # defaults to today's date on create
    list: bool = False  # shown in list views
    help: Optional[str] = None

    @property
    def title(self) -> str:
        if self.label:
            return self.label
        name = self.name[:-3] if self.kind == "fk" and self.name.endswith("_id") else self.name
        return name.replace("_", " ").capitalize()


@dataclass(frozen=True)
class Transition:
    """A permitted workflow status change."""

    sources: tuple
    target: str
    label: str
    perm: Optional[str] = None  # defaults to the entity edit permission
    reason_required: bool = False


@dataclass
class Entity:
    """A QMS module / record type."""

    key: str
    label: str
    group: str
    fields: list
    table: Optional[str] = None
    number_field: Optional[str] = None
    number_prefix: Optional[str] = None
    title_field: Optional[str] = None
    statuses: tuple = ()
    initial_status: Optional[str] = None
    transitions: list = dc_field(default_factory=list)
    parent: Optional[tuple] = None  # (fk field, parent entity key)
    create_roles: frozenset = QE
    edit_roles: frozenset = QE
    perm_create: Optional[str] = None
    perm_edit: Optional[str] = None
    legacy: bool = False  # base table defined in database/schema.sql
    requirements: str = ""

    def __post_init__(self) -> None:
        self.table = self.table or self.key
        self.perm_create = self.perm_create or f"create_{self.key}"
        self.perm_edit = self.perm_edit or f"edit_{self.key}"
        for f in self.fields:
            if f.kind not in FIELD_KINDS:
                raise ValueError(f"{self.key}.{f.name}: bad kind {f.kind}")

    def field(self, name: str) -> Field:
        for f in self.fields:
            if f.name == name:
                return f
        raise KeyError(f"{self.key} has no field {name}")

    @property
    def field_names(self) -> list:
        return [f.name for f in self.fields]

    @property
    def has_status(self) -> bool:
        return bool(self.statuses)

    def transitions_from(self, status: str) -> list:
        return [t for t in self.transitions if status in t.sources]


def F(name: str, kind: str = "text", **kw) -> Field:
    return Field(name, kind, **kw)


def T(sources, target: str, label: str, perm: Optional[str] = None, reason: bool = False) -> Transition:
    if isinstance(sources, str):
        sources = (sources,)
    return Transition(tuple(sources), target, label, perm, reason)


def review_cycle(prefix: str) -> list:
    """Standard draft -> review -> released -> obsolete workflow."""
    approve = f"approve_{prefix}"
    return [
        T("draft", "in_review", "Submit for review"),
        T("in_review", "released", "Approve & release", perm=approve),
        T("in_review", "draft", "Return to draft", reason=True),
        T("released", "draft", "Revise", reason=True),
        T("released", "obsolete", "Obsolete", perm=approve, reason=True),
    ]
