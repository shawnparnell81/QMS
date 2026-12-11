"""Command-line interface for the Automotive QMS."""

from __future__ import annotations

import argparse
import getpass
import sys
from typing import Optional, Sequence

from qms.core import QMSCore, hash_password
from qms.database import QMSDatabase


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qms", description="Automotive Quality Management System"
    )
    parser.add_argument(
        "--db-path", default="qms.db", help="Path to the SQLite database file"
    )
    sub = parser.add_subparsers(dest="command")

    # ---- Database ---------------------------------------------------------
    sub.add_parser("init-db", help="initialize the database schema")

    # ---- Users ------------------------------------------------------------
    p_add_user = sub.add_parser("add-user", help="create a QMS user")
    p_add_user.add_argument("--username", required=True)
    p_add_user.add_argument("--email", required=True)
    p_add_user.add_argument("--password", required=False)
    p_add_user.add_argument(
        "--role",
        choices=[
            "admin",
            "quality_manager",
            "quality_engineer",
            "production_supervisor",
            "auditor",
            "operator",
        ],
        required=True,
    )
    p_add_user.add_argument("--created-by", type=int, required=False, default=None)

    p_list_users = sub.add_parser("list-users", help="list QMS users")
    p_list_users.add_argument("--user", type=int, required=True)

    p_deactivate = sub.add_parser("deactivate-user", help="deactivate a user")
    p_deactivate.add_argument("--user-id", type=int, required=True)
    p_deactivate.add_argument("--updated-by", type=int, required=True)

    p_login = sub.add_parser("login", help="verify user credentials")
    p_login.add_argument("--username", required=True)

    # ---- Nonconformances --------------------------------------------------
    p_nc = sub.add_parser("new-nc", help="create a nonconformance")
    p_nc.add_argument("--number", required=True)
    p_nc.add_argument("--title", required=True)
    p_nc.add_argument("--description", required=True)
    p_nc.add_argument("--severity", choices=["minor", "major", "critical"], required=True)
    p_nc.add_argument("--responsible")
    p_nc.add_argument("--product")
    p_nc.add_argument("--process")
    p_nc.add_argument("--user", type=int, required=True)

    p_close = sub.add_parser("close-nc", help="close a nonconformance by id")
    p_close.add_argument("--id", type=int, required=True)
    p_close.add_argument("--user", type=int, required=True)

    sub.add_parser("list-nc", help="list nonconformances")

    # ---- CAPAs ------------------------------------------------------------
    p_capa = sub.add_parser("new-capa", help="create a CAPA")
    p_capa.add_argument("--number", required=True)
    p_capa.add_argument("--title", required=True)
    p_capa.add_argument("--description", required=True)
    p_capa.add_argument("--related-nc", type=int)
    p_capa.add_argument("--responsible")
    p_capa.add_argument("--user", type=int, required=True)

    # ---- Documents --------------------------------------------------------
    p_doc = sub.add_parser("new-doc", help="create a controlled document")
    p_doc.add_argument("--number", required=True)
    p_doc.add_argument("--title", required=True)
    p_doc.add_argument("--revision", required=True)
    p_doc.add_argument("--owner")
    p_doc.add_argument("--user", type=int, required=True)

    # ---- Audits -----------------------------------------------------------
    p_audit = sub.add_parser("new-audit", help="create an audit")
    p_audit.add_argument("--number", required=True)
    p_audit.add_argument("--title", required=True)
    p_audit.add_argument(
        "--type", choices=["internal", "supplier", "customer"], required=True
    )
    p_audit.add_argument("--auditor")
    p_audit.add_argument("--user", type=int, required=True)

    # ---- Findings ---------------------------------------------------------
    p_finding = sub.add_parser("new-finding", help="create an audit finding")
    p_finding.add_argument("--audit-id", type=int, required=True)
    p_finding.add_argument("--description", required=True)
    p_finding.add_argument("--severity", choices=["minor", "major", "critical"], required=True)
    p_finding.add_argument("--nc-id", type=int)
    p_finding.add_argument("--user", type=int, required=True)

    # ---- Audit log --------------------------------------------------------
    p_audit_log = sub.add_parser("audit-log", help="view audit log entries")
    p_audit_log.add_argument("--user", type=int, required=True)
    p_audit_log.add_argument("--limit", type=int, default=50)

    return parser


def _prompt_password() -> str:
    return getpass.getpass("Password: ")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    db = QMSDatabase(db_path=args.db_path)
    try:
        core = QMSCore(db)

        # ---- init-db ------------------------------------------------------
        if args.command == "init-db":
            db.init_schema()
            print(f"Database initialized at {db.db_path}")
            return 0

        # ---- add-user -----------------------------------------------------
        if args.command == "add-user":
            password = args.password or _prompt_password()
            user = core.register_user(
                username=args.username,
                email=args.email,
                password=password,
                role=args.role,
                created_by=args.created_by,
            )
            print(f"Created user #{user.id} ({user.username}, role={user.role})")
            return 0

        # ---- list-users ---------------------------------------------------
        if args.command == "list-users":
            core.require_permission(args.user, "read_users")
            for u in core.list_users():
                print(f"#{u.id} [{u.username}] {u.email} ({u.role}, active={u.is_active})")
            return 0

        # ---- deactivate-user ----------------------------------------------
        if args.command == "deactivate-user":
            core.require_permission(args.updated_by, "create_user")
            core.deactivate_user(user_id=args.user_id, updated_by=args.updated_by)
            print(f"Deactivated user #{args.user_id}")
            return 0

        # ---- login --------------------------------------------------------
        if args.command == "login":
            password = _prompt_password()
            user = core.authenticate(args.username, password)
            if user is None:
                print("Authentication failed.")
                return 1
            print(f"Authenticated as #{user.id} ({user.username}, role={user.role})")
            return 0

        # ---- new-nc -------------------------------------------------------
        if args.command == "new-nc":
            nc = core.create_nonconformance(
                nc_number=args.number,
                title=args.title,
                description=args.description,
                severity=args.severity,
                user_id=args.user,
                responsible=args.responsible,
                product=args.product,
                process=args.process,
            )
            print(f"Created nonconformance #{nc.id} ({nc.nc_number}) by user {args.user}")
            return 0

        # ---- close-nc -----------------------------------------------------
        if args.command == "close-nc":
            ok = core.close_nonconformance(nc_id=args.id, user_id=args.user)
            print(f"Nonconformance #{args.id} closed: {ok}")
            return 0

        # ---- list-nc ------------------------------------------------------
        if args.command == "list-nc":
            for nc in core.list_nonconformances():
                print(
                    f"#{nc.id} [{nc.nc_number}] {nc.title} "
                    f"({nc.severity}, {nc.status}, created_by={nc.created_by})"
                )
            return 0

        # ---- new-capa -----------------------------------------------------
        if args.command == "new-capa":
            capa = core.create_capa(
                capa_number=args.number,
                title=args.title,
                description=args.description,
                user_id=args.user,
                related_nc_id=args.related_nc,
                responsible=args.responsible,
            )
            print(f"Created CAPA #{capa.id} ({capa.capa_number}) by user {args.user}")
            return 0

        # ---- new-doc ------------------------------------------------------
        if args.command == "new-doc":
            doc = core.create_document(
                doc_number=args.number,
                title=args.title,
                revision=args.revision,
                user_id=args.user,
                owner=args.owner,
            )
            print(f"Created document #{doc.id} ({doc.doc_number} rev {doc.revision})")
            return 0

        # ---- new-audit ----------------------------------------------------
        if args.command == "new-audit":
            audit = core.create_audit(
                audit_number=args.number,
                title=args.title,
                audit_type=args.type,
                user_id=args.user,
                auditor=args.auditor,
            )
            print(f"Created audit #{audit.id} ({audit.audit_number})")
            return 0

        # ---- new-finding --------------------------------------------------
        if args.command == "new-finding":
            finding = core.create_finding(
                audit_id=args.audit_id,
                description=args.description,
                severity=args.severity,
                user_id=args.user,
                nc_id=args.nc_id,
            )
            print(f"Created finding #{finding.id} on audit {args.audit_id}")
            return 0

        # ---- audit-log ----------------------------------------------------
        if args.command == "audit-log":
            core.require_permission(args.user, "view_audit_log")
            for entry in core.list_audit_log(limit=args.limit):
                print(
                    f"#{entry.id} [{entry.action}] {entry.table_name} "
                    f"id={entry.record_id} by user {entry.changed_by} at {entry.changed_at}"
                )
            return 0

        parser.print_help()
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
