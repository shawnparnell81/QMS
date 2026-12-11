-- Automotive QMS database schema
-- SQLite. Initial schema for quality management records.

PRAGMA foreign_keys = ON;

-- Users: authenticated QMS users with role-based permissions
CREATE TABLE IF NOT EXISTS users (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    username       TEXT    NOT NULL UNIQUE,
    email          TEXT    NOT NULL UNIQUE,
    password_hash  TEXT    NOT NULL,
    role           TEXT    NOT NULL CHECK (role IN ('admin','quality_manager','quality_engineer','production_supervisor','auditor','operator')),
    is_active      INTEGER NOT NULL DEFAULT 1,
    created_at     TEXT,
    created_by     INTEGER REFERENCES users(id),
    updated_at     TEXT,
    updated_by     INTEGER REFERENCES users(id)
);

-- Audit log: immutable record of create/update/delete on quality records
CREATE TABLE IF NOT EXISTS audit_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name    TEXT    NOT NULL,
    record_id     INTEGER NOT NULL,
    action        TEXT    NOT NULL CHECK (action IN ('CREATE','UPDATE','DELETE')),
    changed_by    INTEGER REFERENCES users(id),
    changed_at    TEXT    NOT NULL,
    old_values    TEXT,
    new_values    TEXT,
    reason        TEXT
);

-- Nonconformances: deviations from product/process/documentation requirements
CREATE TABLE IF NOT EXISTS nonconformances (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    nc_number      TEXT    NOT NULL UNIQUE,
    title          TEXT    NOT NULL,
    description    TEXT    NOT NULL,
    severity       TEXT    NOT NULL CHECK (severity IN ('minor','major','critical')),
    status         TEXT    NOT NULL CHECK (status IN ('open','investigation','closed')),
    opened_date    TEXT    NOT NULL,
    closed_date    TEXT,
    responsible    TEXT,
    product        TEXT,
    process        TEXT,
    created_by     INTEGER REFERENCES users(id),
    created_at     TEXT,
    updated_by     INTEGER REFERENCES users(id),
    updated_at     TEXT
);

-- Corrective and Preventive Actions (CAPA)
CREATE TABLE IF NOT EXISTS capas (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    capa_number        TEXT    NOT NULL UNIQUE,
    title              TEXT    NOT NULL,
    description        TEXT    NOT NULL,
    root_cause         TEXT,
    status             TEXT    NOT NULL CHECK (status IN ('open','in_progress','verified','closed')),
    opened_date        TEXT    NOT NULL,
    due_date           TEXT,
    closed_date        TEXT,
    related_nc_id      INTEGER REFERENCES nonconformances(id),
    responsible        TEXT,
    created_by         INTEGER REFERENCES users(id),
    created_at         TEXT,
    updated_by         INTEGER REFERENCES users(id),
    updated_at         TEXT
);

-- Controlled documents
CREATE TABLE IF NOT EXISTS documents (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_number   TEXT    NOT NULL UNIQUE,
    title        TEXT    NOT NULL,
    revision     TEXT    NOT NULL,
    status       TEXT    NOT NULL CHECK (status IN ('draft','issued','obsolete')),
    issued_date  TEXT,
    owner        TEXT,
    content      TEXT,
    created_by   INTEGER REFERENCES users(id),
    created_at   TEXT,
    updated_by   INTEGER REFERENCES users(id),
    updated_at   TEXT
);

-- Audits
CREATE TABLE IF NOT EXISTS audits (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_number TEXT    NOT NULL UNIQUE,
    title       TEXT    NOT NULL,
    scope       TEXT,
    status      TEXT    NOT NULL CHECK (status IN ('planned','in_progress','completed')),
    start_date  TEXT,
    end_date    TEXT,
    auditor     TEXT,
    audit_type  TEXT    NOT NULL CHECK (audit_type IN ('internal','supplier','customer')),
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT,
    updated_by  INTEGER REFERENCES users(id),
    updated_at  TEXT
);

-- Audit findings
CREATE TABLE IF NOT EXISTS findings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id    INTEGER NOT NULL REFERENCES audits(id),
    nc_id       INTEGER REFERENCES nonconformances(id),
    description TEXT    NOT NULL,
    severity    TEXT    NOT NULL CHECK (severity IN ('minor','major','critical')),
    status      TEXT    NOT NULL CHECK (status IN ('open','closed')),
    due_date    TEXT,
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT,
    updated_by  INTEGER REFERENCES users(id),
    updated_at  TEXT
);

-- Backfill audit columns on pre-existing tables (harmless if already present)
ALTER TABLE nonconformances ADD COLUMN created_by INTEGER REFERENCES users(id);
ALTER TABLE nonconformances ADD COLUMN created_at TEXT;
ALTER TABLE nonconformances ADD COLUMN updated_by INTEGER REFERENCES users(id);
ALTER TABLE nonconformances ADD COLUMN updated_at TEXT;

ALTER TABLE capas ADD COLUMN created_by INTEGER REFERENCES users(id);
ALTER TABLE capas ADD COLUMN created_at TEXT;
ALTER TABLE capas ADD COLUMN updated_by INTEGER REFERENCES users(id);
ALTER TABLE capas ADD COLUMN updated_at TEXT;

ALTER TABLE documents ADD COLUMN created_by INTEGER REFERENCES users(id);
ALTER TABLE documents ADD COLUMN created_at TEXT;
ALTER TABLE documents ADD COLUMN updated_by INTEGER REFERENCES users(id);
ALTER TABLE documents ADD COLUMN updated_at TEXT;

ALTER TABLE audits ADD COLUMN created_by INTEGER REFERENCES users(id);
ALTER TABLE audits ADD COLUMN created_at TEXT;
ALTER TABLE audits ADD COLUMN updated_by INTEGER REFERENCES users(id);
ALTER TABLE audits ADD COLUMN updated_at TEXT;

ALTER TABLE findings ADD COLUMN created_by INTEGER REFERENCES users(id);
ALTER TABLE findings ADD COLUMN created_at TEXT;
ALTER TABLE findings ADD COLUMN updated_by INTEGER REFERENCES users(id);
ALTER TABLE findings ADD COLUMN updated_at TEXT;

CREATE INDEX IF NOT EXISTS idx_nc_status ON nonconformances(status);
CREATE INDEX IF NOT EXISTS idx_capa_status ON capas(status);
CREATE INDEX IF NOT EXISTS idx_findings_audit ON findings(audit_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_table_record ON audit_log(table_name, record_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_changed_by ON audit_log(changed_by);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
