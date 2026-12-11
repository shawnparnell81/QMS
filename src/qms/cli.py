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

    # ---- Full QMS (registry-driven modules) -------------------------------
    p_serve = sub.add_parser("serve", help="run the web user interface")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)

    sub.add_parser("seed-demo", help="load demo data into an empty database")
    sub.add_parser("modules", help="list all QMS modules")

    p_list = sub.add_parser("list", help="list records of a module")
    p_list.add_argument("module")
    p_list.add_argument("--status")
    p_list.add_argument("--search")

    p_show = sub.add_parser("show", help="show a record as JSON")
    p_show.add_argument("module")
    p_show.add_argument("id", type=int)

    p_create = sub.add_parser("create", help="create a record: create MODULE field=value ...")
    p_create.add_argument("module")
    p_create.add_argument("fields", nargs="*", metavar="field=value")
    p_create.add_argument("--user", type=int, required=True)

    p_update = sub.add_parser("update", help="update a record: update MODULE ID field=value ...")
    p_update.add_argument("module")
    p_update.add_argument("id", type=int)
    p_update.add_argument("fields", nargs="+", metavar="field=value")
    p_update.add_argument("--user", type=int, required=True)
    p_update.add_argument("--reason")

    p_tr = sub.add_parser("transition", help="change workflow status of a record")
    p_tr.add_argument("module")
    p_tr.add_argument("id", type=int)
    p_tr.add_argument("status")
    p_tr.add_argument("--user", type=int, required=True)
    p_tr.add_argument("--reason")

    sub.add_parser("kpis", help="print quality KPIs")
    p_due = sub.add_parser("due", help="list overdue / upcoming items")
    p_due.add_argument("--days", type=int, default=30)
    p_spc = sub.add_parser("spc", help="SPC analysis for a characteristic")
    p_spc.add_argument("id", type=int)
    sub.add_parser("schema", help="print generated SQL for QMS modules")

    return parser


def _parse_pairs(pairs) -> dict:
    out = {}
    for p in pairs:
        if "=" not in p:
            raise ValueError(f"Expected field=value, got {p!r}")
        k, v = p.split("=", 1)
        out[k.strip()] = v
    return out


def _run_module_command(args, core: QMSCore) -> Optional[int]:
    """Handle registry-driven commands; return None if not handled."""
    import json

    from qms.records import RecordService
    from qms.registry import ENTITIES, get_entity
    from qms import reports

    svc = RecordService(core)
    cmd = args.command
    if cmd == "modules":
        for e in ENTITIES:
            parent = f" (child of {e.parent[1]})" if e.parent else ""
            statuses = " | ".join(e.statuses) if e.statuses else "-"
            print(f"{e.key:24} {e.label}{parent}  [{statuses}]")
        return 0
    if cmd == "list":
        e = get_entity(args.module)
        for r in svc.list(args.module, {"status": args.status} if e.has_status else {}, args.search):
            print(f"#{r['id']:<5} {svc.display(args.module, r):60} {r.get('status', '')}")
        return 0
    if cmd == "show":
        print(json.dumps(svc.require(args.module, args.id), indent=2, default=str))
        return 0
    if cmd == "create":
        r = svc.create(args.module, _parse_pairs(args.fields), args.user)
        print(f"Created {args.module} #{r['id']} ({svc.display(args.module, r)})")
        return 0
    if cmd == "update":
        svc.update(args.module, args.id, _parse_pairs(args.fields), args.user, args.reason)
        print(f"Updated {args.module} #{args.id}")
        return 0
    if cmd == "transition":
        r = svc.transition(args.module, args.id, args.status, args.user, args.reason)
        print(f"{args.module} #{args.id} is now {r['status']}")
        return 0
    if cmd == "kpis":
        for k, v in reports.kpis(svc).items():
            print(f"{k:28} {v}")
        return 0
    if cmd == "due":
        for d in reports.due_items(svc, args.days):
            flag = "OVERDUE" if d["overdue"] else "due    "
            print(f"{flag} {d['due']}  {d['label']:32} {d['record']}  ({d['field']})")
        return 0
    if cmd == "spc":
        char, rows, res = reports.spc_analysis(svc, args.id)
        print(f"{char['char_code']} {char['name']}  subgroups={len(rows)}")
        for k in ("center", "ucl", "lcl", "r_bar", "cp", "cpk", "pp", "ppk", "out_of_spec"):
            print(f"  {k:12} {getattr(res, k)}")
        print(f"  in_control   {res.in_control}")
        for i, rule in res.violations:
            print(f"  point {i + 1}: {rule}")
        return 0
    if cmd == "schema":
        from qms.registry import schema_sql
        print(schema_sql())
        return 0
    return None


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

        if args.command == "serve":
            db.close()
            from qms.web import serve

            serve(args.db_path, args.host, args.port)
            return 0

        if args.command == "seed-demo":
            from qms.seed import DEMO_PASSWORD, seed_demo

            db.init_schema()
            ids = seed_demo(core)
            print("Demo data loaded. Users (password: %s):" % DEMO_PASSWORD)
            for name, uid in ids.items():
                print(f"  #{uid} {name}")
            return 0

        try:
            handled = _run_module_command(args, core)
        except (ValueError, LookupError, PermissionError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        if handled is not None:
            return handled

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
