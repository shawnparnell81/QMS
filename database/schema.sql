-- Automotive QMS database schema
-- SQLite. Initial schema for quality management records.

PRAGMA foreign_keys = ON;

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
    process        TEXT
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
    responsible        TEXT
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
    content      TEXT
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
    audit_type  TEXT    NOT NULL CHECK (audit_type IN ('internal','supplier','customer'))
);

-- Audit findings
CREATE TABLE IF NOT EXISTS findings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id    INTEGER NOT NULL REFERENCES audits(id),
    nc_id       INTEGER REFERENCES nonconformances(id),
    description TEXT    NOT NULL,
    severity    TEXT    NOT NULL CHECK (severity IN ('minor','major','critical')),
    status      TEXT    NOT NULL CHECK (status IN ('open','closed')),
    due_date    TEXT
);

CREATE INDEX IF NOT EXISTS idx_nc_status ON nonconformances(status);
CREATE INDEX IF NOT EXISTS idx_capa_status ON capas(status);
CREATE INDEX IF NOT EXISTS idx_findings_audit ON findings(audit_id);