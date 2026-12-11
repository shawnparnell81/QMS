"""Generic, registry-driven record service with workflow and business rules.

Every write is permission-checked (UA-04), attributed (UA-07) and appended
to the immutable audit log (UA-06) via :class:`qms.core.QMSCore`.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any, Callable, Optional

from qms.core import QMSCore, _now_iso, _today
from qms.meta import Entity, Field
from qms.registry import ENTITY_MAP, children_of, get_entity


class ValidationError(ValueError):
    """Raised when a record violates a field rule or business rule."""


class WorkflowError(ValueError):
    """Raised when a status transition is not allowed."""


# ---------------------------------------------------------------------------
# Field coercion
# ---------------------------------------------------------------------------

def _coerce(entity: Entity, f: Field, value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
    if value in (None, "") and f.kind != "bool":
        return None
    try:
        if f.kind in ("int", "fk"):
            return int(value)
        if f.kind == "real":
            return float(value)
        if f.kind == "bool":
            if isinstance(value, str):
                return 1 if value.lower() in ("1", "true", "yes", "on", "y") else 0
            return 1 if value else 0
        if f.kind == "date":
            return date.fromisoformat(str(value)[:10]).isoformat()
    except (TypeError, ValueError):
        raise ValidationError(f"{f.title}: invalid {f.kind} value {value!r}") from None
    if f.kind == "choice":
        value = str(value)
        if value not in f.choices:
            raise ValidationError(f"{f.title}: {value!r} is not one of {', '.join(f.choices)}")
    if f.kind == "multichoice":
        items = value if isinstance(value, (list, tuple)) else str(value).split(",")
        items = [i.strip() for i in items if str(i).strip()]
        bad = [i for i in items if i not in f.choices]
        if bad:
            raise ValidationError(f"{f.title}: invalid option(s) {', '.join(bad)}")
        return ",".join(i for i in f.choices if i in items)
    return str(value)


def _range(rec: dict, name: str, lo: float, hi: float) -> None:
    v = rec.get(name)
    if v is not None and not lo <= v <= hi:
        raise ValidationError(f"{name} must be between {lo:g} and {hi:g}")


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

class RecordService:
    """CRUD + workflow for every registry module."""

    def __init__(self, core: QMSCore):
        self.core = core
        self.db = core.db

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.connect()

    # ---- reads -------------------------------------------------------------

    def get(self, key: str, record_id: int) -> Optional[dict]:
        e = get_entity(key)
        row = self.conn.execute(f"SELECT * FROM {e.table} WHERE id = ?", (record_id,)).fetchone()
        return dict(row) if row else None

    def require(self, key: str, record_id: int) -> dict:
        rec = self.get(key, record_id)
        if rec is None:
            raise LookupError(f"{get_entity(key).label} #{record_id} not found")
        return rec

    def list(self, key: str, filters: Optional[dict] = None, search: Optional[str] = None,
             limit: int = 500) -> list:
        e = get_entity(key)
        where, params = [], []
        for name, value in (filters or {}).items():
            if value in (None, ""):
                continue
            if name != "status" and name not in e.field_names:
                raise ValidationError(f"Unknown filter field {name}")
            where.append(f"{name} = ?")
            params.append(value)
        if search:
            text_cols = [f.name for f in e.fields if f.kind in ("text", "longtext", "choice")]
            if text_cols:
                where.append("(" + " OR ".join(f"{c} LIKE ?" for c in text_cols) + ")")
                params += [f"%{search}%"] * len(text_cols)
        sql = f"SELECT * FROM {e.table}"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT ?"
        return [dict(r) for r in self.conn.execute(sql, params + [limit]).fetchall()]

    def children(self, key: str, record_id: int) -> dict:
        """Return ``{child_key: [records]}`` for the record (TR-03 linkage)."""
        return {c.key: self.list(c.key, {c.parent[0]: record_id}) for c in children_of(key)}

    def references_to(self, key: str, record_id: int) -> list:
        """All records in any module that link to this record (cross-traceability)."""
        out = []
        for e in ENTITY_MAP.values():
            for f in e.fields:
                if f.kind == "fk" and f.ref == key and not (e.parent and e.parent[0] == f.name):
                    for r in self.list(e.key, {f.name: record_id}):
                        out.append((e, f, r))
        return out

    def display(self, key: str, rec: Optional[dict]) -> str:
        if not rec:
            return ""
        e = get_entity(key)
        parts = []
        if e.number_field and rec.get(e.number_field):
            parts.append(str(rec[e.number_field]))
        if e.title_field and e.title_field != e.number_field and rec.get(e.title_field):
            t = str(rec[e.title_field])
            parts.append(t if len(t) <= 60 else t[:57] + "...")
        return " - ".join(parts) or f"#{rec['id']}"

    def label_for(self, key: str, record_id: Optional[int]) -> str:
        if record_id is None:
            return ""
        return self.display(key, self.get(key, record_id)) or f"#{record_id}"

    def next_number(self, key: str) -> str:
        e = get_entity(key)
        prefix = f"{e.number_prefix or e.key[:3].upper()}-{date.today().year}-"
        rows = self.conn.execute(
            f"SELECT {e.number_field} FROM {e.table} WHERE {e.number_field} LIKE ?", (prefix + "%",)
        ).fetchall()
        seq = 0
        for (num,) in rows:
            try:
                seq = max(seq, int(str(num)[len(prefix):]))
            except ValueError:
                pass
        return f"{prefix}{seq + 1:04d}"

    # ---- writes ------------------------------------------------------------

    def _clean(self, e: Entity, data: dict, creating: bool) -> dict:
        out = {}
        for name, value in data.items():
            if name in ("id", "status", "created_by", "created_at", "updated_by", "updated_at"):
                continue
            if name not in e.field_names:
                raise ValidationError(f"Unknown field for {e.label}: {name}")
            f = e.field(name)
            if f.computed:
                continue
            out[name] = _coerce(e, f, value)
        if creating:
            for f in e.fields:
                if f.computed or out.get(f.name) is not None:
                    continue
                if f.name == e.number_field and e.number_prefix:
                    out[f.name] = self.next_number(e.key)
                elif f.auto_today:
                    out[f.name] = _today()
                elif f.default is not None:
                    out[f.name] = _coerce(e, f, f.default)
        for f in e.fields:
            if f.kind == "fk" and out.get(f.name) is not None:
                if self.get(f.ref, out[f.name]) is None:
                    raise ValidationError(f"{f.title}: {ENTITY_MAP[f.ref].label} #{out[f.name]} not found")
        return out

    def _check_required(self, e: Entity, rec: dict) -> None:
        missing = [f.title for f in e.fields if f.required and not f.computed
                   and rec.get(f.name) in (None, "")]
        if missing:
            raise ValidationError(f"Required: {', '.join(missing)}")

    def create(self, key: str, data: dict, user_id: int) -> dict:
        e = get_entity(key)
        self.core.require_permission(user_id, e.perm_create)
        rec = self._clean(e, data, creating=True)
        if e.has_status:
            rec["status"] = e.initial_status
        self._check_required(e, rec)
        self._run("before_save", key, rec, None, user_id)
        now = _now_iso()
        rec.update(created_by=user_id, created_at=now, updated_by=user_id, updated_at=now)
        cols = list(rec)
        try:
            cur = self.conn.execute(
                f"INSERT INTO {e.table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                [rec[c] for c in cols],
            )
        except sqlite3.IntegrityError as exc:
            self.conn.rollback()
            raise ValidationError(f"Could not save {e.label}: {exc}") from None
        self.conn.commit()
        rec["id"] = int(cur.lastrowid)
        self.core._audit(user_id, e.table, rec["id"], "CREATE", new_values=_jsonable(rec))
        self._run("after_save", key, rec, None, user_id)
        return self.require(key, rec["id"])

    def update(self, key: str, record_id: int, data: dict, user_id: int,
               reason: Optional[str] = None) -> dict:
        e = get_entity(key)
        self.core.require_permission(user_id, e.perm_edit)
        old = self.require(key, record_id)
        if e.has_status and old["status"] in ("closed", "obsolete", "retired", "completed"):
            raise WorkflowError(f"{e.label} is {old['status']} and can no longer be edited")
        changes = self._clean(e, data, creating=False)
        changes = {k: v for k, v in changes.items() if old.get(k) != v}
        if not changes:
            return old
        merged = {**old, **changes}
        self._check_required(e, merged)
        self._run("before_save", key, merged, old, user_id)
        changes = {k: v for k, v in merged.items() if k in e.field_names and old.get(k) != v}
        self._write(e, record_id, changes, user_id, old, reason)
        new = self.require(key, record_id)
        self._run("after_save", key, new, old, user_id)
        return new

    def _write(self, e: Entity, record_id: int, changes: dict, user_id: Optional[int],
               old: dict, reason: Optional[str] = None) -> None:
        if not changes:
            return
        changes = dict(changes, updated_by=user_id, updated_at=_now_iso())
        self.conn.execute(
            f"UPDATE {e.table} SET {', '.join(f'{c} = ?' for c in changes)} WHERE id = ?",
            [*changes.values(), record_id],
        )
        self.conn.commit()
        self.core._audit(
            user_id, e.table, record_id, "UPDATE",
            old_values={k: old.get(k) for k in changes if k not in ("updated_by", "updated_at")},
            new_values={k: v for k, v in changes.items() if k not in ("updated_by", "updated_at")},
            reason=reason,
        )

    def available_transitions(self, key: str, record_id: int, user_id: Optional[int]) -> list:
        e = get_entity(key)
        rec = self.require(key, record_id)
        return [t for t in e.transitions_from(rec["status"])
                if self.core.has_permission(user_id, t.perm or e.perm_edit)]

    def transition(self, key: str, record_id: int, target: str, user_id: int,
                   reason: Optional[str] = None) -> dict:
        e = get_entity(key)
        rec = self.require(key, record_id)
        matches = [t for t in e.transitions_from(rec["status"]) if t.target == target]
        if not matches:
            raise WorkflowError(f"{e.label}: cannot move from '{rec['status']}' to '{target}'")
        t = matches[0]
        self.core.require_permission(user_id, t.perm or e.perm_edit)
        if t.reason_required and not (reason and reason.strip()):
            raise WorkflowError(f"A reason is required for: {t.label}")
        extra: dict = {}
        self._run("before_transition", key, rec, target, user_id, extra)
        changes = {"status": target, **extra}
        self._write(e, record_id, changes, user_id, rec, reason or t.label)
        new = self.require(key, record_id)
        self._run("after_transition", key, new, rec["status"], user_id)
        return new

    # ---- hook dispatch ----------------------------------------------------

    def _run(self, phase: str, key: str, *args) -> None:
        from qms import rules  # local import: rules depends on this module

        fn: Optional[Callable] = rules.HOOKS.get((phase, key))
        if fn:
            fn(self, *args)
        if phase == "before_transition":
            generic = rules.HOOKS.get((phase, "*"))
            if generic:
                generic(self, key, *args)


def _jsonable(rec: dict) -> dict:
    return json.loads(json.dumps(rec, default=str))


def add_days(iso: str, days: int) -> str:
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def add_months(iso: str, months: int) -> str:
    d = date.fromisoformat(iso)
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day).isoformat()
        except ValueError:
            continue
    raise ValueError(iso)


__all__ = ["RecordService", "ValidationError", "WorkflowError", "add_days", "add_months",
           "datetime"]
