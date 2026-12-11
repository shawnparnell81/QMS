# Database

This directory contains the database schema and migration scripts for the
Automotive QMS.

- `schema.sql` — initial schema defining tables for nonconformances, CAPAs,
  documents, audits, and findings.

The application uses a single SQLite file. The schema is created automatically
via `python -m qms init-db`.