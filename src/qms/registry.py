"""Registry of all QMS modules plus permission and schema generation.

Each :class:`~qms.meta.Entity` drives database DDL, generic validation and
persistence (:mod:`qms.records`) and the web UI (:mod:`qms.web`).
"""

from __future__ import annotations

from qms.entities import ALL_ENTITIES
from qms.meta import AUD, QE, QM, Entity, Field
from qms.models import ROLE_PERMISSIONS

ENTITIES: list = list(ALL_ENTITIES)
ENTITY_MAP: dict = {e.key: e for e in ENTITIES}
GROUPS: list = list(dict.fromkeys(e.group for e in ENTITIES))


def get_entity(key: str) -> Entity:
    try:
        return ENTITY_MAP[key]
    except KeyError:
        raise KeyError(f"Unknown QMS module: {key}") from None


def children_of(key: str) -> list:
    return [e for e in ENTITIES if e.parent and e.parent[1] == key]


def _validate_registry() -> None:
    for e in ENTITIES:
        for f in e.fields:
            if f.kind == "fk" and f.ref not in ENTITY_MAP:
                raise ValueError(f"{e.key}.{f.name} references unknown module {f.ref}")
        for t in e.transitions:
            for s in t.sources + (t.target,):
                if s not in e.statuses:
                    raise ValueError(f"{e.key}: transition uses unknown status {s}")


def _register_permissions() -> None:
    """Extend the global role-permission matrix (UA-05) with module permissions."""
    ROLE_PERMISSIONS.setdefault("edit_document", set(QE))
    ROLE_PERMISSIONS.setdefault("edit_capa", set(QE))
    ROLE_PERMISSIONS.setdefault("edit_audit", set(AUD))
    ROLE_PERMISSIONS.setdefault("edit_finding", set(AUD))
    ROLE_PERMISSIONS.setdefault("view_records", set(QE) | {"production_supervisor", "auditor", "operator"})
    for e in ENTITIES:
        ROLE_PERMISSIONS.setdefault(e.perm_create, set(e.create_roles))
        ROLE_PERMISSIONS.setdefault(e.perm_edit, set(e.edit_roles))
        for t in e.transitions:
            if t.perm:
                ROLE_PERMISSIONS.setdefault(t.perm, set(QM))


_validate_registry()
_register_permissions()

_SQL_TYPES = {"int": "INTEGER", "bool": "INTEGER", "fk": "INTEGER", "real": "REAL"}


def _column_sql(f: Field) -> str:
    sql = f"{f.name} {_SQL_TYPES.get(f.kind, 'TEXT')}"
    if f.kind == "fk":
        sql += f" REFERENCES {ENTITY_MAP[f.ref].table}(id)"
    return sql


def schema_statements() -> list:
    """SQL statements creating module tables / extending legacy tables."""
    out = []
    for e in ENTITIES:
        if e.legacy:
            out += [f"ALTER TABLE {e.table} ADD COLUMN {_column_sql(f)}"
                    for f in e.fields if not f.legacy]
            continue
        cols = ["id INTEGER PRIMARY KEY AUTOINCREMENT"]
        for f in e.fields:
            col = _column_sql(f)
            if f.required and not f.computed:
                col += " NOT NULL"
            if f.name == e.number_field:
                col += " UNIQUE"
            cols.append(col)
        if e.has_status:
            allowed = ",".join(f"'{s}'" for s in e.statuses)
            cols.append(f"status TEXT NOT NULL CHECK (status IN ({allowed}))")
        cols += ["created_by INTEGER REFERENCES users(id)", "created_at TEXT",
                 "updated_by INTEGER REFERENCES users(id)", "updated_at TEXT"]
        out.append(f"CREATE TABLE IF NOT EXISTS {e.table} (\n    " + ",\n    ".join(cols) + "\n)")
        if e.parent:
            out.append(f"CREATE INDEX IF NOT EXISTS idx_{e.table}_{e.parent[0]} ON {e.table}({e.parent[0]})")
        if e.has_status:
            out.append(f"CREATE INDEX IF NOT EXISTS idx_{e.table}_status ON {e.table}(status)")
    return out


def schema_sql() -> str:
    return ";\n\n".join(schema_statements()) + ";\n"
