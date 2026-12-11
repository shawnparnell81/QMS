# User Access & Audit Trail Requirements

## Purpose

Defines requirements for user management, authentication, authorization, and auditability across the Automotive Aftermarket Manufacturing QMS. This module is foundational: every quality record must maintain user attribution and an auditable change history.

This is a production-grade access control module, not a generic document-management feature.

## Scope

Applies to all quality records in the QMS: nonconformances, CAPAs, documents, audits, findings, and any future quality record types.

## Users and Roles

### UA-01 User Model
Each user shall have:
- Unique username
- Email address
- Password hash (never plaintext)
- Role (defines permissions)
- Active/inactive status
- Created-at timestamp and created-by user
- Updated-at timestamp and updated-by user

### UA-02 Roles
Defined roles:
- `admin` — full system access, user management, audit log viewing
- `quality_manager` — create/close NCs, CAPAs, documents; view audit log
- `quality_engineer` — create/edit NCs, CAPAs, findings; view audit log
- `production_supervisor` — create NCs, view CAPAs and documents
- `auditor` — create audits and findings; view NCs and CAPAs
- `operator` — read-only access to quality records

### UA-03 Authentication
Users shall authenticate via username and password. Passwords shall be hashed using a salted, industry-standard algorithm (bcrypt). Failed login attempts shall not reveal whether the username exists.

## Authorization

### UA-04 Permission Enforcement
Every write operation on a quality record shall be authorized against the authenticated user's role. Read access shall be role-appropriate. Unauthorized operations shall raise a clear error and shall not modify data.

### UA-05 Role Permissions Matrix

| Action | Admin | Quality Manager | Quality Engineer | Production Supervisor | Auditor | Operator |
|---|---|---|---|---|---|---|
| Create user | Y | - | - | - | - | - |
| Read users | Y | Y | - | - | - | - |
| Create NC | Y | Y | Y | Y | - | - |
| Edit NC | Y | Y | Y | - | - | - |
| Close NC | Y | Y | Y | - | - | - |
| Create CAPA | Y | Y | Y | - | Y | - |
| Close CAPA | Y | Y | Y | - | - | - |
| Create Document | Y | Y | Y | - | - | - |
| Issue/Obsolete Document | Y | Y | - | - | - | - |
| Create Audit | Y | Y | Y | - | Y | - |
| Create Finding | Y | Y | Y | - | Y | - |
| View audit log | Y | Y | Y | - | - | - |

## Audit Trail

### UA-06 Audit Log
Every create, update, and delete on a quality record shall be recorded in an audit log with:
- Table name and record ID
- Action (CREATE / UPDATE / DELETE)
- Changed-by user ID
- Changed-at timestamp (UTC ISO-8601)
- Old values (JSON) and new values (JSON)
- Optional reason/comment

### UA-07 Record Attribution
All quality record tables shall carry:
- `created_by` (user ID, FK to users)
- `created_at` (timestamp)
- `updated_by` (user ID, FK to users)
- `updated_at` (timestamp)

These fields shall be populated automatically on create and update; callers shall not supply them directly.

### UA-08 Immutability
Audit log entries shall not be editable or deletable by any role, including admin.

## Traceability

### UA-09 Cross-Record Traceability
Users, audit log entries, and quality records shall be linkable: given a quality record, one shall be able to retrieve its creation user, its last modifier, and its full change history.

## Security

### UA-10 Password Storage
Passwords shall be stored only as salted hashes. The application shall never store, log, or transmit plaintext passwords.

### UA-11 Session / Context
The authenticated user context shall be passed explicitly to core operations (not read from global state) so that audit attribution is deterministic and testable.

## Out of Scope

- UI screens (this module defines backend, database, validation, permissions, workflows)
- OAuth / SSO / LDAP
- Password reset / MFA (future phase)

## Validation Requirements

- Username: required, unique, 3–64 characters, alphanumeric plus `_` and `-`
- Email: required, unique, valid format
- Password: required, minimum 8 characters
- Role: must be one of the defined roles
- User cannot be deactivated if they are the last active admin
- Audit log reason: optional, max 1000 characters